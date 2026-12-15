"""Reproducible what-if decisions for the illustrative consultant NDA."""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import json
import os
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from starlette.concurrency import run_in_threadpool

from . import playbook, semantic
from .decision import ensure_semantic_index, neighbor_reader
from .playbook import canonical

router = APIRouter(prefix="/api/what-if")

RELEASE = "1.1.0"
SCHEMA = "proviso.decision-receipt.v1"
ACTION = "Disclose confidential information to a professional external consultant"
ASSUMPTION = (
    "The illustrative NDA is in effect. The recipient is a professional external consultant "
    "and the disclosure is solely to evaluate the proposed transaction."
)
DOCUMENT_SHA256 = "8e680ac0361e5152442807d84c412d70d27623f97f469359e79fd7ae8636074e"
SOURCE_KEYS = ("s4", "s6", "s7", "s8", "s9", "s11", "s11q1")
LINKS = (
    ("s4", "SUBJECT_TO", "s7"),
    ("s7", "HAS_SUBCLAUSE", "s8"),
    ("s7", "HAS_SUBCLAUSE", "s9"),
    ("s4", "HAS_OVERRIDE", "s11"),
    ("s11", "HAS_EXCEPTION", "s11q1"),
)

Fact = Literal["true", "false", "unknown"]


class Facts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    need_to_know: Fact
    undertaking_signed: Fact
    includes_source_code: Fact
    prior_written_consent: Fact


def condition(fact, label, citation, when_false, when_unknown):
    messages = {
        "true": ("met", label + " confirmed."),
        "false": ("blocked", when_false),
        "unknown": ("unknown", when_unknown),
    }
    state, detail = messages[fact]
    return {"label": label, "state": state, "detail": detail, "citations": [citation]}


def findings(facts):
    need = condition(
        facts.need_to_know, "Legitimate need to know", "s8",
        "The consultant lacks the need to know required by the cited safeguard.",
        "Confirm that the consultant needs the information for the proposed transaction.",
    )
    undertaking = condition(
        facts.undertaking_signed, "Written confidentiality undertaking", "s9",
        "The cited safeguard requires a written undertaking before disclosure.",
        "Confirm that the consultant signed the written undertaking before disclosure.",
    )
    if facts.includes_source_code == "false":
        consent = {
            "label": "Prior written consent", "state": "inapplicable",
            "detail": "The source-code restriction is outside the stated disclosure scope.",
            "citations": ["s11"],
        }
    elif facts.includes_source_code == "unknown":
        consent = {
            "label": "Source-code restriction", "state": "unknown",
            "detail": "Confirm whether the material includes source code. If it does, prior written consent from the discloser is required.",
            "citations": ["s11", "s11q1"],
        }
    else:
        consent = condition(
            facts.prior_written_consent, "Prior written consent", "s11q1",
            "The cited override bars source-code disclosure on these facts. Proceeding would conflict with §5.1.",
            "Confirm prior written consent from the discloser before sharing source code.",
        )
        consent["citations"].insert(0, "s11")
    return [need, undertaking, consent]


async def verified_evidence(*, prepare=True):
    from .server import sample_document

    doc = sample_document()
    if sha256(doc.text.encode("utf-8")).hexdigest() != DOCUMENT_SHA256:
        raise HTTPException(409, "The illustrative NDA differs from the version reviewed for this simulator.")

    nodes, edges = semantic.build_graph(doc)
    public = {}
    for key in SOURCE_KEYS:
        node = nodes.get(key)
        if node is None or doc.text[node.start:node.end] != node.text:
            raise HTTPException(409, "A required exact source is unavailable. Use the matching Proviso release.")
        public[key] = node.public()

    required = defaultdict(set)
    for start, relation, target in LINKS:
        required[start].add((relation, target))

    demo = os.getenv("PROVISO_DEMO") == "1"
    try:
        if not demo and prepare:
            await ensure_semantic_index(doc, nodes, edges)
        async with neighbor_reader(doc, nodes, edges if demo else None) as read:
            for start, expected in required.items():
                actual, truncated = await read(start)
                if truncated or not expected.issubset(actual):
                    raise RuntimeError("Required dependency lookup incomplete")
    except Exception as exc:
        raise HTTPException(
            503, "Required clause links could not be verified. Check local HydraDB or open the illustrative offline demo."
        ) from exc
    return doc, public, "Illustrative in-memory graph" if demo else "Live HydraDB via SelfGraph"


async def evaluate(facts, *, prepare=True):
    doc, evidence, graph_source = await verified_evidence(prepare=prepare)
    rules = findings(facts)
    states = {item["state"] for item in rules}
    if "blocked" in states:
        status = "blocked"
        consequence = "Proceeding on these facts would conflict with the cited condition or override. Review the items marked outstanding."
    elif "unknown" in states:
        status = "unknown"
        consequence = "More facts are needed to determine whether the cited conditions are satisfied."
    else:
        status = "met"
        consequence = "The cited conditions are satisfied on the stated facts and assumptions."
    payload = {
        "schema": SCHEMA,
        "software_release": RELEASE,
        "document": {"id": doc.id, "title": doc.title, "sha256": DOCUMENT_SHA256},
        "action": ACTION,
        "assumptions": [{"text": ASSUMPTION, "citations": ["s6"]}],
        "facts": facts.model_dump(),
        "result": {
            "status": status, "consequence": consequence, "anchor": "s4",
            "findings": rules, "exact_evidence": evidence, "dependencies": [list(edge) for edge in LINKS],
        },
    }
    receipt_id = sha256(canonical(payload).encode("utf-8")).hexdigest()
    return {"receipt": {**payload, "receipt_id": receipt_id}, "graph_source": graph_source}


def with_playbook(result, facts, pinned):
    payload = {key: value for key, value in result["receipt"].items() if key != "receipt_id"}
    payload.update(
        schema=playbook.POLICY_SCHEMA,
        software_release=playbook.POLICY_RELEASE,
        team_policy=playbook.outcome(facts, pinned),
    )
    receipt_id = sha256(canonical(payload).encode("utf-8")).hexdigest()
    return {**result, "receipt": {**payload, "receipt_id": receipt_id}}


@router.post("/evaluate")
async def simulate(facts: Facts, include_playbook: bool = False):
    result = await evaluate(facts)
    if not include_playbook:
        return result
    try:
        pinned = await run_in_threadpool(playbook.active_snapshot)
    except HTTPException as exc:
        if exc.status_code != 503:
            raise
        return {**result, "policy_error": exc.detail}
    return with_playbook(result, facts, pinned)


@router.post("/replay")
async def replay(request: Request):
    return await verify_receipt(request)


async def verify_receipt(request: Request, *, prepare=True, policy_reader=playbook.archived_snapshot):
    chunks = bytearray()
    async for chunk in request.stream():
        if len(chunks) + len(chunk) > 32 * 1024:
            raise HTTPException(413, "The decision receipt must be 32 KB or smaller.")
        chunks.extend(chunk)
    try:
        supplied = json.loads(chunks)
        if not isinstance(supplied, dict):
            raise ValueError
        facts = Facts.model_validate(supplied["facts"])
    except (ValueError, KeyError, RecursionError) as exc:
        raise HTTPException(422, "Choose a Proviso decision receipt in JSON format.") from exc
    release = (supplied.get("schema"), supplied.get("software_release"))
    policy_release = (playbook.POLICY_SCHEMA, playbook.POLICY_RELEASE)
    if release not in ((SCHEMA, RELEASE), policy_release):
        raise HTTPException(409, "This receipt needs its matching Proviso release.")
    document = supplied.get("document")
    if not isinstance(document, dict) or document.get("sha256") != DOCUMENT_SHA256:
        raise HTTPException(409, "The receipt is for a different document version.")
    pinned = None
    if release == policy_release:
        policy = supplied.get("team_policy")
        reference = policy.get("snapshot") if isinstance(policy, dict) else None
        if not isinstance(reference, dict) or type(reference.get("revision")) is not int:
            raise HTTPException(409, "The receipt does not identify its saved playbook revision.")
        pinned = await run_in_threadpool(
            policy_reader, reference.get("revision"), reference.get("snapshot_id")
        )
    verified = await evaluate(facts, prepare=prepare)
    if pinned is not None:
        verified = with_playbook(verified, facts, pinned)
    try:
        matches = canonical(supplied) == canonical(verified["receipt"])
    except RecursionError:
        matches = False
    if not matches:
        raise HTTPException(409, "Receipt replay did not match. Check the facts, outcome, and source version.")
    return verified
