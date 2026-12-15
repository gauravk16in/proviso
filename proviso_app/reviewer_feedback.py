"""Local opt-in annotations bound to a specific source revision and excerpt."""
from contextlib import closing, contextmanager
from hashlib import sha256
import os
from pathlib import Path
import sqlite3
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .matter_fixtures import exact_evidence, fixture_evidence, fixtures, source_version
from .playbook import canonical
from .semantic import build_graph

router = APIRouter(prefix="/api/matter")


class LocalConsent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = Field(strict=True)


class EvidenceReference(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    revision_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Annotation(EvidenceReference):
    disposition: Literal["accept", "correct", "reject"]
    note: str = Field(max_length=320)

    @model_validator(mode="after")
    def check_note(self):
        if self.disposition in ("correct", "reject") and not self.note:
            raise ValueError("Add a reason for a correction or rejection.")
        return self


@contextmanager
def storage():
    default = Path(__file__).resolve().parent.parent / "workspace" / "reviewer-feedback.sqlite3"
    path = Path(os.environ.get("PROVISO_FEEDBACK_DB", default))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=5)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS feedback_consent (
                    id INTEGER PRIMARY KEY CHECK (id = 1), enabled INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS feedback_notes (
                    doc_id TEXT NOT NULL, revision_sha256 TEXT NOT NULL, node_key TEXT NOT NULL,
                    evidence_sha256 TEXT NOT NULL, disposition TEXT NOT NULL, note TEXT NOT NULL,
                    PRIMARY KEY (doc_id, revision_sha256, node_key, evidence_sha256)
                );
            """)
            yield db
    except (OSError, sqlite3.Error) as exc:
        raise HTTPException(503, "Local reviewer-note storage is unavailable.") from exc


def enabled(db):
    row = db.execute("SELECT enabled FROM feedback_consent WHERE id = 1").fetchone()
    return bool(row and row[0])


def fingerprint(node):
    exact_range = {key: node[key] for key in ("start", "end", "text")}
    return sha256(canonical(exact_range).encode("utf-8")).hexdigest()


def verified_key(document_id, node_key, reference):
    source = source_version(document_id)
    proof = fixture_evidence(source, node_key)
    exact = fingerprint(proof["node"])
    if reference.revision_sha256 != source.sha256 or reference.evidence_sha256 != exact:
        raise HTTPException(409, "The source revision or excerpt changed. Reopen the citation before editing its note.")
    return document_id, source.sha256, node_key, exact


@router.get("/feedback-documents")
def feedback_documents():
    return [source.identity() for source in fixtures().values()]


@router.get("/feedback/{document_id}")
def review_state(document_id: str):
    source = source_version(document_id)
    nodes, _ = build_graph(source.document)
    with storage() as db:
        opted_in = enabled(db)
        notes = {
            (key, digest): {"disposition": disposition, "note": note}
            for key, digest, disposition, note in db.execute(
                "SELECT node_key, evidence_sha256, disposition, note FROM feedback_notes "
                "WHERE doc_id = ? AND revision_sha256 = ?", (document_id, source.sha256)
            )
        }
    excerpts = []
    for node in nodes.values():
        proof = exact_evidence(source, node)
        digest = fingerprint(proof["node"])
        excerpts.append({
            **proof, "evidence_sha256": digest, "annotation": notes.get((node.key, digest)),
        })
    return {"document": source.identity(), "opted_in": opted_in, "excerpts": excerpts}


@router.put("/feedback-consent")
def change_consent(preference: LocalConsent):
    with storage() as db, db:
        db.execute(
            "INSERT INTO feedback_consent VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET enabled = excluded.enabled",
            (int(preference.enabled),),
        )
    return {"opted_in": preference.enabled}


@router.put("/feedback/{document_id}/{node_key}")
def save_annotation(document_id: str, node_key: str, annotation: Annotation):
    key = verified_key(document_id, node_key, annotation)
    with storage() as db, db:
        db.execute("BEGIN IMMEDIATE")
        if not enabled(db):
            raise HTTPException(403, "Turn on local reviewer notes before saving.")
        db.execute(
            "INSERT INTO feedback_notes VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(doc_id, revision_sha256, node_key, evidence_sha256) "
            "DO UPDATE SET disposition = excluded.disposition, note = excluded.note",
            (*key, annotation.disposition, annotation.note),
        )
    return {"disposition": annotation.disposition, "note": annotation.note}


@router.delete("/feedback/{document_id}/{node_key}")
def remove_annotation(document_id: str, node_key: str, reference: EvidenceReference):
    key = verified_key(document_id, node_key, reference)
    with storage() as db, db:
        db.execute(
            "DELETE FROM feedback_notes WHERE doc_id = ? AND revision_sha256 = ? AND node_key = ? AND evidence_sha256 = ?",
            key,
        )
    return {"removed": True}
