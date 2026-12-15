"""Exact-source comparison and receipt impact for the illustrative NDA pair."""
import re

from fastapi import APIRouter, Request

from .matter_fixtures import NDA_AFTER, NDA_BEFORE, exact_evidence, source_version
from .semantic import NUMBER, build_graph
from .simulator import replay

router = APIRouter(prefix="/api/matter")
NUMBERING = re.compile(r"^\s*\d+(?:\.\d+)*(?:\.\s+|\s+)")


def span_map(source):
    nodes, _ = build_graph(source.document)
    return {match.group(1): node for node in nodes.values() if node.key == f"s{node.span_id}"
            and (match := NUMBER.match(node.text))}


@router.get("/versions")
def compare_versions():
    before, after = source_version(NDA_BEFORE), source_version(NDA_AFTER)
    old, new = span_map(before), span_map(after)
    old_nodes, _ = build_graph(before.document)
    # This mapping is reviewed for this specific pair. Shared words alone do
    # not establish that clauses in arbitrary contracts are the same provision.
    pairs = (
        ("Consultant permission", old["2.2"], new["2.2"]),
        ("Source-code override", old["5.1"], new["5.1"]),
        ("Need to know", old["4.1"], new["6.1"]),
        ("Written undertaking", old["4.2"], new["6.2"]),
        ("Disclosure register", None, new["4.1"]),
        ("Return or destruction", old_nodes["s13"], None),
    )
    changes = []
    for title, left, right in pairs:
        if left is None:
            kind = "added"
        elif right is None:
            kind = "removed"
        elif NUMBERING.sub("", left.text) != NUMBERING.sub("", right.text):
            kind = "modified"
        else:
            kind = "moved"
        changes.append({
            "title": title, "kind": kind,
            "before": exact_evidence(before, left) if left else None,
            "after": exact_evidence(after, right) if right else None,
        })
    return {"before": before.identity(), "after": after.identity(), "changes": changes, "impacts": [
        {"decision": "Consultant disclosure", "status": "Affected",
         "detail": "The permission now points to §6. The same two safeguards moved, and §4.1 adds a disclosure record."},
        {"decision": "Consultant disclosure involving source code", "status": "Requires new facts",
         "detail": "The written consent exception now also requires a separate project-register approval for the consultant’s access."},
        {"decision": "Return or destruction at termination", "status": "Outside the simulator",
         "detail": "The earlier return-or-destruction clause was removed from the illustrative revision."},
    ]}


@router.post("/version-impact")
async def receipt_impact(request: Request):
    verified = await replay(request)
    receipt = verified["receipt"]
    facts = receipt["facts"]
    if facts["includes_source_code"] == "true":
        implication = "Confirm separate project-register approval for the consultant’s access. The earlier consent fact does not establish that approval."
    elif facts["includes_source_code"] == "unknown":
        implication = "Confirm whether the disclosure includes source code. If it does, confirm the new project-register approval."
    else:
        implication = "The revised source-code override is outside the stated scope. Review the new disclosure-record requirement."
    return {
        "receipt_id": receipt["receipt_id"], "previous_outcome": receipt["result"]["status"],
        "previous_revision": "1", "next_revision": "2", "facts": facts,
        "assessment": "Revision 2 needs a separate review",
        "detail": implication,
    }
