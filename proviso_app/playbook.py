"""Local, append-only team policy for the illustrative consultant NDA."""
from contextlib import closing, contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

router = APIRouter(prefix="/api/playbook")
TEMPLATE = "consultant-disclosure.v1"
POLICY_SCHEMA = "proviso.decision-receipt.v2"
POLICY_RELEASE = "1.2.0"

Rule = Literal["disclosure", "missing_safeguard", "source_code"]
Action = Literal["requirement", "fallback", "escalation", "off"]

SCOPES = {
    "disclosure": "For every consultant disclosure",
    "missing_safeguard": "When need to know or the undertaking is unconfirmed",
    "source_code": "When the material includes source code",
}


class Preference(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Action
    guidance: str = Field(max_length=240)

    @model_validator(mode="after")
    def require_guidance(self):
        if self.action != "off" and not self.guidance:
            raise ValueError("Active preferences need guidance.")
        return self


class PlaybookEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_revision: int = Field(strict=True, ge=1)
    base_snapshot_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    rules: dict[Rule, Preference] = Field(min_length=len(SCOPES), max_length=len(SCOPES))


DEFAULT_RULES = {
    "disclosure": {
        "action": "requirement",
        "guidance": "Record the purpose and recipient in the matter file before sharing.",
    },
    "missing_safeguard": {
        "action": "fallback",
        "guidance": "Prepare an internal summary while the safeguard is being confirmed.",
    },
    "source_code": {
        "action": "escalation",
        "guidance": "Ask the security lead to review the proposed source-code disclosure.",
    },
}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def snapshot(revision, rules):
    content = {"template": TEMPLATE, "revision": revision, "rules": rules}
    return {**content, "snapshot_id": sha256(canonical(content).encode("utf-8")).hexdigest()}


def database_path():
    default = Path(__file__).resolve().parent.parent / "workspace" / "playbooks.sqlite3"
    return Path(os.environ.get("PROVISO_PLAYBOOK_DB", default))


@contextmanager
def store():
    path = database_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=5)) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS playbook_revisions ("
                "revision INTEGER PRIMARY KEY, rules TEXT NOT NULL, snapshot_id TEXT NOT NULL)"
            )
            if db.execute("SELECT 1 FROM playbook_revisions WHERE revision = 1").fetchone() is None:
                with db:
                    initial = snapshot(1, DEFAULT_RULES)
                    db.execute(
                        "INSERT OR IGNORE INTO playbook_revisions VALUES (?, ?, ?)",
                        (1, canonical(DEFAULT_RULES), initial["snapshot_id"]),
                    )
            yield db
    except (OSError, sqlite3.Error) as exc:
        raise HTTPException(503, "Local playbook storage is unavailable.") from exc


def checked_snapshot(row):
    revision, rules, digest = row
    try:
        result = snapshot(revision, json.loads(rules))
    except ValueError as exc:
        raise HTTPException(503, "The saved playbook could not be read.") from exc
    if result["snapshot_id"] != digest:
        raise HTTPException(503, "The saved playbook failed its integrity check.")
    return result


def latest(db):
    return checked_snapshot(db.execute(
        "SELECT revision, rules, snapshot_id FROM playbook_revisions ORDER BY revision DESC LIMIT 1"
    ).fetchone())


def active_snapshot():
    with store() as db:
        return latest(db)


def archived_snapshot(revision, digest):
    unavailable = "This playbook revision is unavailable on this installation. Replay it where that revision is saved."
    if type(revision) is not int or not 1 <= revision < 2**63 or not isinstance(digest, str) or len(digest) != 64:
        raise HTTPException(409, unavailable)
    with store() as db:
        row = db.execute(
            "SELECT revision, rules, snapshot_id FROM playbook_revisions WHERE revision = ?", (revision,)
        ).fetchone()
        if row is None or row[2] != digest:
            raise HTTPException(409, unavailable)
        return checked_snapshot(row)


def read_only_snapshot(revision=None, digest=None):
    path = database_path()
    unavailable = "This playbook revision is unavailable on this installation. Replay it where that revision is saved."
    if revision is not None and (type(revision) is not int or not 1 <= revision < 2**63):
        raise HTTPException(409, unavailable)
    try:
        if not path.exists():
            result = snapshot(1, DEFAULT_RULES)
        else:
            uri = path.resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=5)) as db:
                if revision is None:
                    result = latest(db)
                else:
                    row = db.execute(
                        "SELECT revision, rules, snapshot_id FROM playbook_revisions WHERE revision = ?", (revision,)
                    ).fetchone()
                    if row is None:
                        raise HTTPException(409, unavailable)
                    result = checked_snapshot(row)
    except (OSError, sqlite3.Error) as exc:
        raise HTTPException(503, "Local playbook storage is unavailable.") from exc
    if revision is not None and (result["revision"], result["snapshot_id"]) != (revision, digest):
        raise HTTPException(409, unavailable)
    return result


def outcome(facts, pinned):
    rules = pinned["rules"]
    applies = {
        "disclosure": True,
        "missing_safeguard": facts.need_to_know != "true" or facts.undertaking_signed != "true",
        "source_code": facts.includes_source_code == "true",
    }
    active = [
        {"rule": key, "scope": SCOPES[key], **rules[key]}
        for key, matched in applies.items() if matched and rules[key]["action"] != "off"
    ]
    return {"snapshot": pinned, "findings": active}


@router.get("")
def read_playbook():
    return {"snapshot": active_snapshot(), "scopes": SCOPES}


@router.put("")
def save_playbook(edit: PlaybookEdit):
    rules = {key: value.model_dump() for key, value in edit.rules.items()}
    with store() as db, db:
        db.execute("BEGIN IMMEDIATE")
        current = latest(db)
        if (edit.base_revision, edit.base_snapshot_id) != (current["revision"], current["snapshot_id"]):
            raise HTTPException(409, "This playbook was edited in another window. Reopen the editor to review the saved revision.")
        if rules == current["rules"]:
            return {"snapshot": current, "scopes": SCOPES}
        saved = snapshot(current["revision"] + 1, rules)
        db.execute(
            "INSERT INTO playbook_revisions VALUES (?, ?, ?)",
            (saved["revision"], canonical(rules), saved["snapshot_id"]),
        )
    return {"snapshot": saved, "scopes": SCOPES}
