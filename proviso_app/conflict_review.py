"""Source-linked applicability and timing for the illustrative Atlas matter."""
from datetime import date, timedelta
import os
import re
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from .decision import ensure_semantic_index, neighbor_reader
from .matter_fixtures import (
    ATLAS_DELETE, ATLAS_EXTENDED, ATLAS_MATTER, ATLAS_RETAIN, exact_evidence, source_version,
)
from .semantic import NUMBER, build_graph
from .simulator import Fact

router = APIRouter(prefix="/api/matter")

DELETION = {
    "kind": "deletion", "rule": "2.1", "scope": "1.1", "exception": "2.2",
    "period_pattern": r"by the end of calendar day (\d+) after termination",
}
RETENTION = {
    "kind": "retention", "rule": "3.1", "scope": "1.1", "exception": "3.2",
    "period_pattern": r"through the end of calendar day (\d+) after termination",
}
PROFILES = {ATLAS_DELETE: DELETION, ATLAS_EXTENDED: DELETION, ATLAS_RETAIN: RETENTION}

QUESTIONS = {
    "same_party": "Do both selected schedules bind Nova Services for this matter?",
    "same_records": "Do they cover the same customer export records delivered to the Atlas archive?",
    "written_hold": "Has Northwind directed Nova Services in writing to retain these records under the deletion schedule?",
    "termination_on": "What termination date applies under both schedules?",
}


class ConflictFacts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    deletion_document: Literal["matter:atlas-deletion", "matter:atlas-extended-deletion"]
    retention_document: Literal["matter:atlas-archive"]
    same_party: Fact
    same_records: Fact
    written_hold: Fact
    termination_on: date | None = None
    planned_on: date | None = None


@router.get("/conflict-documents")
def schedules():
    return {
        "matter": ATLAS_MATTER,
        "documents": [
            {**source_version(ident).identity(), "kind": profile["kind"]} for ident, profile in PROFILES.items()
        ],
        "questions": QUESTIONS,
    }


async def read_schedule(ident, *, prepare=True):
    source = source_version(ident)
    profile = PROFILES[ident]
    nodes, edges = build_graph(source.document)
    clauses = {
        match.group(1): node for node in nodes.values()
        if node.key == f"s{node.span_id}" and (match := NUMBER.match(node.text))
    }
    try:
        rule = clauses[profile["rule"]]
        links = [
            ("SUBJECT_TO", clauses[profile["scope"]]),
            ("EXCEPTION_REF", clauses[profile["exception"]]),
        ]
        periods = re.findall(profile["period_pattern"], rule.text)
        if len(periods) != 1:
            raise RuntimeError("Could not verify the modeled calendar period.")
        demo = os.getenv("PROVISO_DEMO") == "1"
        if not demo and prepare:
            await ensure_semantic_index(source.document, nodes, edges)
        async with neighbor_reader(source.document, nodes, edges if demo else None) as read:
            found, truncated = await read(rule.key)
            if truncated or any((relation, target.key) not in found for relation, target in links):
                raise RuntimeError("Required schedule dependency is missing.")
    except Exception as exc:
        raise HTTPException(
            503, "The selected obligation’s scope or exception could not be verified in the clause graph."
        ) from exc
    return {
        "document": source.identity(), "kind": profile["kind"], "days": int(periods[0]),
        "obligation": exact_evidence(source, rule),
        "dependencies": [
            {"relationship": relation, "evidence": exact_evidence(source, target)} for relation, target in links
        ],
        "graph_source": "Illustrative in-memory graph" if demo else "Live HydraDB via SelfGraph",
    }


def dates_for(facts, deletion_days, retention_days):
    if not facts.termination_on:
        return None, None
    try:
        return (facts.termination_on + timedelta(days=deletion_days),
                facts.termination_on + timedelta(days=retention_days))
    except OverflowError as exc:
        raise HTTPException(422, "Enter a termination date that allows the full calendar period.") from exc


@router.post("/conflicts")
async def conflicts(facts: ConflictFacts):
    return await assess_conflict(facts)


async def assess_conflict(facts: ConflictFacts, *, prepare=True, after_retention=False):
    deletion = await read_schedule(facts.deletion_document, prepare=prepare)
    retention = await read_schedule(facts.retention_document, prepare=prepare)
    if deletion["document"]["matter"] != retention["document"]["matter"]:
        raise HTTPException(422, "Choose two schedules from the same illustrative matter.")
    deadline, through = dates_for(facts, deletion["days"], retention["days"])
    missing = []
    for key, question in QUESTIONS.items():
        if getattr(facts, key) in ("unknown", None):
            missing.append({"field": key, "question": question})

    exclusions = []
    if facts.same_party == "false":
        exclusions.append("The same party does not owe both modeled duties on the stated facts.")
    if facts.same_records == "false":
        exclusions.append("The stated facts do not place the same archived records under both duties.")
    if facts.written_hold == "true":
        exclusions.append("The deletion schedule’s written-instruction exception removes the deletion deadline for these records.")

    implications = list(exclusions)
    timing_known = deadline is not None and through is not None
    if exclusions:
        status = "no_conflict"
        summary = "The cited duties do not impose incompatible requirements on the stated facts."
    elif missing:
        status = "possible_conflict"
        summary = "The duties may apply to the same party and records. Confirm the missing facts before relying on either deadline."
    elif timing_known and deadline > through:
        status = "no_conflict"
        summary = "The selected schedules leave time to delete the records after retention ends and before the deletion deadline."
    else:
        status = "incompatible"
        summary = "The cited deletion deadline falls before the last day on which the same records must be retained."

    planned = facts.planned_on
    action = None
    if after_retention:
        planned = None
        if through is not None:
            try:
                planned = through + timedelta(days=1)
            except OverflowError as exc:
                raise HTTPException(422, "Enter an earlier termination date for this timing hypothetical.") from exc
        if planned is None or exclusions or missing:
            action = {
                "date": planned.isoformat() if planned else None,
                "headline": "After retention ends",
                "detail": "Confirm the missing facts and scope before applying this timing assumption to the selected records."
                          if missing else "On these scope facts the schedules do not impose both duties on the same records.",
            }

    if timing_known and not exclusions and not missing:
        if status == "incompatible":
            implications.append(
                f"Deleting by {deadline.isoformat()} would remove the required copy while retention is still in force."
            )
            implications.append(
                f"Keeping the required copy through {through.isoformat()} would miss the deletion deadline."
            )
        elif status == "no_conflict":
            first_open = through + timedelta(days=1)
            implications.append(f"The modeled deletion window is {first_open.isoformat()} through {deadline.isoformat()}.")
        if planned:
            if planned < facts.termination_on:
                headline = "Before termination"
                detail = "The proposed deletion predates termination. These post-termination clauses leave that date unassessed."
            elif planned <= through:
                headline = "Retention still applies"
                detail = "On the proposed date, deleting the required copy would conflict with the cited retention duty."
            elif planned > deadline:
                headline = "Retention ended · deletion deadline missed"
                detail = (f"The retention period has ended on this assumed date. The cited deletion deadline was "
                          f"{deadline.isoformat()}, so deleting then would still miss it.")
            else:
                headline = "Within the modeled deletion window"
                detail = "The proposed date falls within the modeled deletion window."
            action = {"date": planned.isoformat(), "headline": headline, "detail": detail}
            implications.append(detail)
    return {
        "status": status, "summary": summary, "missing": missing, "implications": implications,
        "deletion_due": deadline.isoformat() if deadline else None,
        "retain_through": through.isoformat() if through else None,
        "schedules": [deletion, retention], "proposed_action": action,
    }
