"""Allowlisted, local conversational routes for the bundled Proviso workflows."""
from __future__ import annotations

import os
import re
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from . import playbook
from .conflict_review import ConflictFacts, assess_conflict, schedules
from .decision import ensure_semantic_index
from .matter_fixtures import ATLAS_DELETE, ATLAS_RETAIN, NDA_AFTER, NDA_BEFORE, fixture_evidence, source_version
from .semantic import build_graph
from .simulator import Facts, evaluate, verify_receipt, with_playbook
from .version_review import compare_versions

router = APIRouter(prefix="/api/ask")
DELETE_QUESTION = "Can I delete these records now?"
ENDED_QUESTION = "What if the retention period has ended?"
WHAT_IF_QUESTION = "Can I disclose source code to a consultant?"
VERSIONS_QUESTION = "Compare the NDA revisions"
POLICY_QUESTION = "What does our playbook say?"
Timing = Literal["entered_date", "after_retention"]


class AtlasTurn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    matter: Literal["atlas"]
    message: str = Field(max_length=1200)
    facts: ConflictFacts
    operation: Literal["question", "recalculate"] = "question"
    prior_check: bool = Field(default=False, strict=True)
    timing: Timing = "entered_date"


class ConsultantTurn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    matter: Literal["consultant"]
    message: str = Field(max_length=1200)
    facts: Facts
    operation: Literal["question", "recalculate"] = "question"


class AtlasSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    matter: Literal["atlas"]
    deletion_document: Literal["matter:atlas-deletion", "matter:atlas-extended-deletion"]
    retention_document: Literal["matter:atlas-archive"]


class ConsultantSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    matter: Literal["consultant"]


class SourceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    selection: Annotated[AtlasSelection | ConsultantSelection, Field(discriminator="matter")]
    document_id: str = Field(max_length=80)
    key: str = Field(pattern=r"^s[0-9]+(?:q[0-9]+)?$", max_length=24)


class ConflictCard(BaseModel):
    kind: Literal["conflict"] = "conflict"
    facts: ConflictFacts
    timing: Timing
    result: dict


class WhatIfCard(BaseModel):
    kind: Literal["what_if"] = "what_if"
    focus: Literal["contract", "policy"] = "contract"
    result: dict


class VersionsCard(BaseModel):
    kind: Literal["versions"] = "versions"
    result: dict


class Clarification(BaseModel):
    kind: Literal["clarification"] = "clarification"
    text: str
    suggestions: list[str]


Card = Annotated[ConflictCard | WhatIfCard | VersionsCard | Clarification, Field(discriminator="kind")]


def clean(text):
    return " ".join(re.sub(r"[^\w\s]", " ", text.casefold()).split())


def allowed_documents(selection):
    if selection.matter == "atlas":
        return (selection.deletion_document, selection.retention_document)
    return (NDA_BEFORE, NDA_AFTER)


@router.get("/context")
def context():
    atlas = ConflictFacts(
        deletion_document=ATLAS_DELETE, retention_document=ATLAS_RETAIN,
        same_party="true", same_records="true", written_hold="false",
        termination_on="2027-01-01", planned_on="2027-01-15",
    )
    consultant = Facts(
        need_to_know="true", undertaking_signed="true",
        includes_source_code="true", prior_written_consent="unknown",
    )
    return {
        "demo": os.getenv("PROVISO_DEMO") == "1",
        "atlas": {"title": "Project Atlas", "example_facts": atlas, "documents": schedules()["documents"],
                  "prompts": [DELETE_QUESTION]},
        "consultant": {"title": "Consultant NDA", "example_facts": consultant,
                       "documents": [source_version(ident).identity() for ident in (NDA_BEFORE, NDA_AFTER)],
                       "prompts": [WHAT_IF_QUESTION, VERSIONS_QUESTION, POLICY_QUESTION]},
    }


@router.post("/turn", response_model=Card)
async def ask(turn: Annotated[AtlasTurn | ConsultantTurn, Field(discriminator="matter")]):
    prompt = clean(turn.message)
    if turn.matter == "atlas":
        base = prompt in {clean(DELETE_QUESTION), "can i delete the records", "check the atlas schedules"}
        ended = prompt in {clean(ENDED_QUESTION), "what if retention has ended", "what if the retention period is over",
                           "what if i delete after retention ends"}
        if ended and not turn.prior_check:
            return Clarification(text="Start with a deletion check so the follow-up has a pair of schedules to use.",
                                 suggestions=[DELETE_QUESTION])
        if not (base or ended or turn.operation == "recalculate"):
            return Clarification(
                text="I can check the selected Atlas schedules or model deletion after retention. Use the fact controls to specify a different date or scope.",
                suggestions=[DELETE_QUESTION, ENDED_QUESTION] if turn.prior_check else [DELETE_QUESTION],
            )
        timing = "after_retention" if ended else ("entered_date" if base and turn.operation == "question" else turn.timing)
        result = await assess_conflict(turn.facts, prepare=False, after_retention=timing == "after_retention")
        return ConflictCard(facts=turn.facts, timing=timing, result=result)
    if prompt in {clean(VERSIONS_QUESTION), "compare revisions", "what changed in the nda"} and turn.operation == "question":
        return VersionsCard(result=compare_versions())
    policy = prompt in {clean(POLICY_QUESTION), "show the playbook", "show the playbook outcome"}
    what_if = prompt in {clean(WHAT_IF_QUESTION), "run what if", "can i disclose to a consultant"}
    consent = {
        "what if we have written consent": "true",
        "what if we have no written consent": "false",
        "what if written consent is unknown": "unknown",
    }.get(prompt)
    if policy or what_if or consent or turn.operation == "recalculate":
        facts = turn.facts if consent is None else turn.facts.model_copy(update={"prior_written_consent": consent})
        result = await evaluate(facts, prepare=False)
        try:
            pinned = await run_in_threadpool(playbook.read_only_snapshot)
        except HTTPException as exc:
            if exc.status_code != 503:
                raise
            return WhatIfCard(result={**result, "policy_error": exc.detail})
        return WhatIfCard(focus="policy" if policy else "contract", result=with_playbook(result, facts, pinned))
    return Clarification(
        text="This thread supports the illustrative NDA’s disclosure What-if, team playbook, and revision comparison.",
        suggestions=[WHAT_IF_QUESTION, POLICY_QUESTION, VERSIONS_QUESTION],
    )


@router.post("/source")
def open_source(request: SourceRequest):
    if request.document_id not in allowed_documents(request.selection):
        raise HTTPException(403, "Choose a source from the matter documents selected in this turn.")
    version = source_version(request.document_id)
    doc = version.document
    return {
        "evidence": fixture_evidence(version, request.key),
        "spans": [{"id": i, "text": doc.text[a:b], "start": a, "end": b} for i, (a, b) in enumerate(doc.offsets)],
    }


@router.post("/prepare")
async def prepare_sources(selection: Annotated[AtlasSelection | ConsultantSelection, Field(discriminator="matter")]):
    if os.getenv("PROVISO_DEMO") == "1":
        return {"mode": "Illustrative in-memory graph"}
    for ident in allowed_documents(selection):
        source = source_version(ident)
        nodes, edges = build_graph(source.document)
        try:
            await ensure_semantic_index(source.document, nodes, edges)
        except Exception as exc:
            raise HTTPException(503, "Could not prepare the selected fixture graph. Check the local HydraDB connection.") from exc
    return {"mode": "Live HydraDB via SelfGraph"}


@router.post("/receipt", response_model=WhatIfCard)
async def open_receipt(request: Request):
    result = await verify_receipt(request, prepare=False, policy_reader=playbook.read_only_snapshot)
    return WhatIfCard(result=result)
