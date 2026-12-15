"""Bundled matter documents with explicit identities and revision metadata."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from typing import TYPE_CHECKING

from fastapi import HTTPException

from .semantic import build_graph

if TYPE_CHECKING:
    from .server import Document

NDA_MATTER = "consultant-disclosure"
NDA_BEFORE = "demo:consultant-nda"
NDA_AFTER = "matter:consultant-nda-v2"
ATLAS_MATTER = "project-atlas"
ATLAS_DELETE = "matter:atlas-deletion"
ATLAS_EXTENDED = "matter:atlas-extended-deletion"
ATLAS_RETAIN = "matter:atlas-archive"


@dataclass(frozen=True)
class SourceVersion:
    document: Document
    matter: str
    revision: str

    @property
    def sha256(self):
        return sha256(self.document.text.encode("utf-8")).hexdigest()

    def identity(self):
        return {
            "id": self.document.id, "title": self.document.title, "matter": self.matter,
            "revision": self.revision, "sha256": self.sha256,
        }


def illustrative(ident, title, text, matter, revision):
    from .server import Document, segment_text

    document = Document(ident, title, text, tuple(segment_text(text)), "Illustrative matter")
    return SourceVersion(document, matter, revision)


@lru_cache(maxsize=1)
def fixtures():
    from .server import sample_document

    before = sample_document()
    revised = (
        '1. Definitions\n'
        '“Confidential Information” means non-public commercial and technical information disclosed under this Agreement.\n'
        '2. Disclosure\n'
        '2.1 The Recipient shall not disclose Confidential Information to third parties except as expressly permitted under Section 2.2.\n'
        '2.2 The Recipient may disclose Confidential Information to professional consultants, subject to Section 6.\n'
        '3. Permitted use\n'
        'The Recipient shall use Confidential Information solely to evaluate the proposed transaction.\n'
        '4. Disclosure records\n'
        '4.1 The Recipient must record the consultant and the scope of each disclosure in the project register.\n'
        '5. Restricted material\n'
        '5.1 Notwithstanding Section 2.2, the Recipient shall not disclose source code to any consultant unless the Discloser gives prior written consent and separately approves the consultant’s access in the project register.\n'
        '6. Safeguards\n'
        '6.1 Each consultant must have a legitimate need to know the information for the proposed transaction.\n'
        '6.2 Before any disclosure, the Recipient must obtain a written confidentiality undertaking from the consultant, subject to Section 5.\n'
    )
    deletion = (
        '1. Processing scope\n'
        '1.1 This schedule covers the Project Atlas customer export records handled by Nova Services for Northwind.\n'
        '2. Post-termination deletion\n'
        '2.1 Subject to Section 1.1, Nova Services must delete all covered export records by the end of calendar day {days} after termination, except as provided in Section 2.2.\n'
        '2.2 If Northwind has directed Nova Services in writing under this schedule to retain those records, the deletion deadline does not apply to those records.\n'
    )
    archive = (
        '1. Archive scope\n'
        '1.1 This schedule covers the Project Atlas customer export records archived by Nova Services for Northwind.\n'
        '3. Post-termination retention\n'
        '3.1 Subject to Section 1.1, Nova Services must keep a recoverable copy of the covered export records through the end of calendar day 365 after termination, except as provided in Section 3.2.\n'
        '3.2 The retention duty excludes records that were never delivered to the Project Atlas archive.\n'
    )
    return {
        NDA_BEFORE: SourceVersion(before, NDA_MATTER, "1"),
        NDA_AFTER: illustrative(NDA_AFTER, "Consultant disclosure NDA · Revision 2", revised, NDA_MATTER, "2"),
        ATLAS_DELETE: illustrative(ATLAS_DELETE, "Atlas deletion schedule · 30 days", deletion.format(days=30), ATLAS_MATTER, "1"),
        ATLAS_EXTENDED: illustrative(ATLAS_EXTENDED, "Atlas extended deletion schedule · 400 days",
                                     deletion.format(days=400), ATLAS_MATTER, "1"),
        ATLAS_RETAIN: illustrative(ATLAS_RETAIN, "Atlas archive retention schedule · 365 days", archive, ATLAS_MATTER, "1"),
    }


def source_version(ident):
    source = fixtures().get(ident)
    if source is None:
        raise HTTPException(404, "Select a bundled matter document.")
    return source


def exact_evidence(source, node):
    document = source.document
    if document.text[node.start:node.end] != node.text:
        raise RuntimeError("Matter evidence differs from its source range.")
    return {"document": source.identity(), "node": node.public()}


def fixture_evidence(source, key):
    nodes, _ = build_graph(source.document)
    node = nodes.get(key)
    if node is None:
        raise HTTPException(404, "The cited passage is unavailable in this document revision.")
    return exact_evidence(source, node)
