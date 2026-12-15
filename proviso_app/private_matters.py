"""Browser-scoped local matters, original files and immutable source revisions."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Annotated
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Path as RoutePath, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from starlette.concurrency import run_in_threadpool

from . import chat_runtime, pilot_accounts, private_review
from .nda_amendment import compare
from .nda_ask import PROMPTS, clauses, review, words
from .server import MAX_UPLOAD, ROOT, segment_text, upload_pages

POLICY_QUESTION = re.compile(r"\b(?:policy|policies|playbook)\b", re.I)

router = APIRouter(prefix="/api/private")
COOKIE = "proviso_matter_session"
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
SCHEMA = """
CREATE TABLE IF NOT EXISTS matters (
    id TEXT PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS matters_owner ON matters(owner);
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY, matter_id TEXT NOT NULL REFERENCES matters(id),
    initial_digest TEXT NOT NULL, UNIQUE(matter_id, initial_digest)
);
CREATE TABLE IF NOT EXISTS versions (
    document_id TEXT NOT NULL REFERENCES documents(id), revision INTEGER NOT NULL,
    digest TEXT NOT NULL, name TEXT NOT NULL, original BLOB NOT NULL, pages TEXT NOT NULL,
    PRIMARY KEY(document_id, revision), UNIQUE(document_id, digest)
);
"""


@contextmanager
def database(*, write=False):
    directory = "pilot" if pilot_accounts.active() else "private-matters"
    path = Path(os.environ.get("PROVISO_MATTERS_DB", str(ROOT / "workspace" / directory / "matters.sqlite3")))
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    connection = sqlite3.connect(path)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA secure_delete = ON")
        connection.executescript(SCHEMA + private_review.SCHEMA + pilot_accounts.SCHEMA)
        if write:
            connection.execute("BEGIN IMMEDIATE")
        with connection:
            yield connection
    finally:
        connection.close()


@router.post("/session", status_code=204)
def session(request: Request):
    response = Response(status_code=204)
    if not pilot_accounts.active() and not TOKEN.fullmatch(request.cookies.get(COOKIE, "")):
        response.set_cookie(
            COOKIE, secrets.token_urlsafe(32), max_age=365 * 24 * 60 * 60, httponly=True,
            samesite="strict", secure=request.url.scheme == "https", path="/api/private",
        )
    return response


def browser_owner(request: Request):
    if pilot_accounts.active():
        token = request.cookies.get(pilot_accounts.COOKIE, "")
        if not TOKEN.fullmatch(token):
            return None
        with database() as connection:
            row = connection.execute(
                """SELECT a.username FROM pilot_sessions s JOIN pilot_accounts a ON a.username=s.username
                   WHERE s.fingerprint=? AND s.expires>? AND a.enabled=1""",
                (pilot_accounts.fingerprint(token), int(time.time())),
            ).fetchone()
        return "account:" + row["username"] if row else None
    token = request.cookies.get(COOKIE, "")
    if TOKEN.fullmatch(token):
        return hashlib.sha256(token.encode()).hexdigest()
    return None


def owner(request: Request):
    identity = browser_owner(request)
    if identity is None:
        raise HTTPException(401, "Sign in to access pilot matters." if pilot_accounts.active() else "Open the private matters workspace first.")
    return identity


Owner = Annotated[str, Depends(owner)]


class Login(BaseModel):
    username: str = Field(pattern=pilot_accounts.USERNAME)
    password: str = Field(min_length=1, max_length=128)


class ReviewerInput(BaseModel):
    username: str = Field(pattern=pilot_accounts.USERNAME)


@router.get("/account")
def account_status(request: Request):
    identity = browser_owner(request) if pilot_accounts.active() else None
    return {"pilot": pilot_accounts.active(), "username": identity.removeprefix("account:") if identity else None}


@router.post("/account/login", status_code=204)
def login(data: Login, request: Request):
    if not pilot_accounts.active():
        raise HTTPException(404, "Pilot mode is disabled.")
    with pilot_accounts.login_lock:
        now = int(time.time())
        attempts = pilot_accounts.login_attempts
        while attempts and attempts[0] <= now - 60:
            attempts.popleft()
        if len(attempts) >= 12:
            raise HTTPException(429, "Too many sign-in attempts. Try again in a minute.", headers={"Retry-After": "60"})
        attempts.append(now)
        with database() as connection:
            account = connection.execute("SELECT * FROM pilot_accounts WHERE username=?", (data.username,)).fetchone()
        if not pilot_accounts.authenticate(account, data.password):
            raise HTTPException(401, "Incorrect username or password.")
        token = secrets.token_urlsafe(32)
        with database(write=True) as connection:
            connection.execute("DELETE FROM pilot_sessions WHERE expires<=? OR fingerprint=?",
                               (now, pilot_accounts.fingerprint(request.cookies.get(pilot_accounts.COOKIE, ""))))
            connection.execute("INSERT INTO pilot_sessions VALUES (?, ?, ?)",
                               (pilot_accounts.fingerprint(token), data.username, now + pilot_accounts.SESSION_SECONDS))
    response = Response(status_code=204)
    response.set_cookie(pilot_accounts.COOKIE, token, max_age=pilot_accounts.SESSION_SECONDS, httponly=True,
                        samesite="strict", secure=request.url.scheme == "https", path="/api/private")
    return response


@router.post("/account/logout", status_code=204)
def logout(request: Request):
    token = request.cookies.get(pilot_accounts.COOKIE, "")
    if pilot_accounts.active() and TOKEN.fullmatch(token):
        with database(write=True) as connection:
            connection.execute("DELETE FROM pilot_sessions WHERE fingerprint=?", (pilot_accounts.fingerprint(token),))
    response = Response(status_code=204)
    response.delete_cookie(pilot_accounts.COOKIE, path="/api/private")
    return response


@router.get("/ask-documents")
def ask_documents(request: Request):
    current_owner = browser_owner(request)
    if current_owner is None:
        return []
    with database() as connection:
        rows = connection.execute(
            """SELECT m.id AS matter_id, m.name AS matter_name, v.document_id, v.revision, v.name, v.digest
               FROM matters m JOIN documents d ON d.matter_id = m.id
               JOIN versions v ON v.document_id = d.id
               WHERE (m.owner = ? OR EXISTS (SELECT 1 FROM matter_reviewers r
                       WHERE r.matter_id=m.id AND 'account:' || r.username=?))
               ORDER BY m.name COLLATE NOCASE, m.id, d.rowid DESC, v.revision DESC""",
            (current_owner, current_owner),
        )
        return [dict(row) for row in rows]


class MatterInput(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def matter_row(connection, matter_id, current_owner, *, manage=False):
    row = connection.execute(
        """SELECT m.id, m.name, CASE WHEN m.owner=? THEN 'owner' ELSE 'reviewer' END AS access
           FROM matters m WHERE m.id=? AND (m.owner=? OR EXISTS (
               SELECT 1 FROM matter_reviewers r WHERE r.matter_id=m.id AND 'account:' || r.username=?
           ))""", (current_owner, matter_id, current_owner, current_owner),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Matter not found.")
    if manage and row["access"] != "owner":
        raise HTTPException(403, "Only the matter owner can manage documents and access.")
    return row


@router.get("/matters")
def list_matters(current_owner: Owner):
    with database() as connection:
        return [dict(row) for row in connection.execute(
            """SELECT m.id, m.name FROM matters m WHERE m.owner=? OR EXISTS (
                SELECT 1 FROM matter_reviewers r WHERE r.matter_id=m.id AND 'account:' || r.username=?
            ) ORDER BY m.name COLLATE NOCASE,m.id""", (current_owner, current_owner),
        )]


@router.get("/matters/{matter_id}/reviewers")
def list_reviewers(matter_id: UUID, current_owner: Owner):
    with database() as connection:
        matter_row(connection, str(matter_id), current_owner, manage=True)
        return [row["username"] for row in connection.execute(
            "SELECT username FROM matter_reviewers WHERE matter_id=? ORDER BY username", (str(matter_id),),
        )]


@router.post("/matters/{matter_id}/reviewers", status_code=204)
def grant_reviewer(matter_id: UUID, current_owner: Owner, data: ReviewerInput):
    if not pilot_accounts.active():
        raise HTTPException(404, "Pilot mode is disabled.")
    with database(write=True) as connection:
        matter_row(connection, str(matter_id), current_owner, manage=True)
        if not connection.execute("SELECT 1 FROM pilot_accounts WHERE username=? AND enabled=1", (data.username,)).fetchone():
            raise HTTPException(404, "Active pilot account not found.")
        if "account:" + data.username == current_owner:
            raise HTTPException(400, "The matter owner already has access.")
        connection.execute("INSERT OR IGNORE INTO matter_reviewers VALUES (?, ?)", (str(matter_id), data.username))
    return Response(status_code=204)


@router.delete("/matters/{matter_id}/reviewers/{username}", status_code=204)
def revoke_reviewer(matter_id: UUID, username: str, current_owner: Owner):
    if not pilot_accounts.active():
        raise HTTPException(404, "Pilot mode is disabled.")
    with database(write=True) as connection:
        matter_row(connection, str(matter_id), current_owner, manage=True)
        connection.execute("DELETE FROM matter_reviewers WHERE matter_id=? AND username=?", (str(matter_id), username))
    return Response(status_code=204)


@router.post("/matters", status_code=201)
def create_matter(data: MatterInput, current_owner: Owner):
    matter_id = str(uuid4())
    with database(write=True) as connection:
        connection.execute("INSERT INTO matters VALUES (?, ?, ?)", (matter_id, current_owner, data.name))
    return {"id": matter_id, "name": data.name}


@router.get("/matters/{matter_id}")
def read_matter(matter_id: UUID, current_owner: Owner):
    with database() as connection:
        matter = dict(matter_row(connection, str(matter_id), current_owner))
        matter["versions"] = [dict(row) for row in connection.execute(
            """SELECT v.document_id, v.revision, v.name, v.digest
               FROM documents d JOIN versions v ON d.id = v.document_id
               WHERE d.matter_id = ? ORDER BY d.rowid DESC, v.revision DESC""",
            (str(matter_id),),
        )]
        return matter


def extract_pages(name, body):
    try:
        pages = upload_pages(name, body)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Could not read the file. Check that it is a valid document.") from exc
    is_pdf = Path(name).suffix.lower() == ".pdf"
    result = []
    characters = 0
    span_count = 0
    for number, raw in enumerate(pages, 1):
        text = raw.replace("\r\n", "\n").replace("\r", "\n").strip()
        characters += len(text)
        if characters > 120_000:
            raise ValueError("Contract must be under 120,000 extracted characters.")
        offsets = segment_text(text)
        span_count += len(offsets)
        result.append({"number": number, "text": text, "offsets": offsets})
    if characters < 30 or not span_count:
        raise ValueError("No usable text found. A scanned PDF needs OCR before upload.")
    if span_count > 800:
        raise ValueError("Contract must yield at most 800 text spans.")
    return {"pdf": is_pdf, "pages": result}


def save_version(matter_id, current_owner, document_id, name, original, *, new_chat=False):
    try:
        pages = extract_pages(name, original)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    digest = hashlib.sha256(original).hexdigest()
    with database(write=True) as connection:
        if new_chat:
            connection.execute("INSERT INTO matters VALUES (?, ?, ?)", (matter_id, current_owner, name[:100]))
        else:
            matter_row(connection, matter_id, current_owner, manage=True)
        if document_id is None:
            row = connection.execute(
                "SELECT id FROM documents WHERE matter_id = ? AND initial_digest = ?",
                (matter_id, digest),
            ).fetchone()
            if row:
                document_id = row["id"]
            else:
                document_id = str(uuid4())
                connection.execute("INSERT INTO documents VALUES (?, ?, ?)", (document_id, matter_id, digest))
        elif not connection.execute(
            "SELECT 1 FROM documents WHERE id = ? AND matter_id = ?", (document_id, matter_id),
        ).fetchone():
            raise HTTPException(404, "Document not found.")
        existing = connection.execute(
            "SELECT revision, name FROM versions WHERE document_id = ? AND digest = ?", (document_id, digest),
        ).fetchone()
        if existing:
            return {"document_id": document_id, "digest": digest, **dict(existing)}
        revision = connection.execute(
            "SELECT COALESCE(MAX(revision), 0) + 1 FROM versions WHERE document_id = ?", (document_id,),
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO versions VALUES (?, ?, ?, ?, ?, ?)",
            (document_id, revision, digest, name, original, json.dumps(pages, ensure_ascii=False)),
        )
        return {"document_id": document_id, "revision": revision, "name": name, "digest": digest}


async def document_bytes(request, name):
    if request.headers.get("content-type", "").split(";")[0] != "application/octet-stream":
        raise HTTPException(415, "Upload raw file bytes.")
    filename = Path(name.replace("\\", "/")).name.strip()
    if not filename or len(filename) > 160 or any(ord(char) < 32 for char in filename):
        raise HTTPException(400, "Choose a file with a name of at most 160 characters.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_UPLOAD:
            raise HTTPException(413, "Upload must be at most 5 MB.")
        body.extend(chunk)
    return filename, bytes(body)


@router.post("/chat/documents")
async def upload_chat(current_owner: Owner, request: Request, name: str):
    filename, body = await document_bytes(request, name)
    matter_id = str(uuid4())
    result = await run_in_threadpool(save_version, matter_id, current_owner, None, filename, body, new_chat=True)
    return {"matter_id": matter_id, "matter_name": filename[:100], **result}


@router.post("/matters/{matter_id}/documents")
async def upload(matter_id: UUID, current_owner: Owner, request: Request, name: str, document_id: UUID | None = None):
    matter_id = str(matter_id)
    with database() as connection:
        matter_row(connection, matter_id, current_owner, manage=True)
    filename, body = await document_bytes(request, name)
    return await run_in_threadpool(
        save_version, matter_id, current_owner, str(document_id) if document_id else None, filename, body,
    )


@router.delete("/matters/{matter_id}/documents/{document_id}", status_code=204)
def delete_document(matter_id: UUID, document_id: UUID, current_owner: Owner):
    with database(write=True) as connection:
        matter, document = str(matter_id), str(document_id)
        matter_row(connection, matter, current_owner, manage=True)
        if not connection.execute("SELECT 1 FROM documents WHERE id=? AND matter_id=?", (document, matter)).fetchone():
            raise HTTPException(404, "Document not found.")
        review_ids = connection.execute(
            """SELECT id FROM private_reviews WHERE matter_id=? AND
                (json_extract(snapshot,'$.selection.document_id')=? OR
                 json_extract(snapshot,'$.selection.amendment.document_id')=? OR
                 json_extract(snapshot,'$.selection.policy.document_id')=?)""",
            (matter, document, document, document),
        ).fetchall()
        connection.executemany("DELETE FROM private_review_events WHERE review_id=?", review_ids)
        connection.executemany("DELETE FROM private_reviews WHERE id=?", review_ids)
        connection.execute(
            """DELETE FROM pending_chat_reviews WHERE matter_id=? AND
               (json_extract(snapshot,'$.selection.document_id')=? OR
                json_extract(snapshot,'$.selection.amendment.document_id')=? OR
                json_extract(snapshot,'$.selection.policy.document_id')=?)""",
            (matter, document, document, document),
        )
        connection.execute("DELETE FROM versions WHERE document_id=?", (document,))
        connection.execute("DELETE FROM documents WHERE id=?", (document,))
    return Response(status_code=204)


def read_version(matter_id, document_id, revision, current_owner, *, original=False):
    column = "v.original" if original else "v.pages"
    with database() as connection:
        row = connection.execute(
            f"""SELECT v.document_id, v.revision, v.digest, v.name, {column}
                FROM versions v JOIN documents d ON v.document_id = d.id
                JOIN matters m ON d.matter_id = m.id
                WHERE m.id = ? AND d.id = ? AND v.revision = ?
                AND (m.owner = ? OR EXISTS (SELECT 1 FROM matter_reviewers r
                    WHERE r.matter_id=m.id AND 'account:' || r.username=?))""",
            (str(matter_id), str(document_id), revision, current_owner, current_owner),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "Document revision not found.")
    return dict(row)


VERSION_PATH = "/matters/{matter_id}/documents/{document_id}/versions/{revision}"


@router.get(VERSION_PATH)
def version(matter_id: UUID, document_id: UUID, revision: int, current_owner: Owner):
    data = read_version(matter_id, document_id, revision, current_owner)
    source = json.loads(data.pop("pages"))
    data["pdf"] = source["pdf"]
    data["pages"] = []
    for page in source["pages"]:
        text = page["text"]
        data["pages"].append({
            "number": page["number"],
            "spans": [
                {"id": index, "start": start, "end": end, "text": text[start:end]}
                for index, (start, end) in enumerate(page["offsets"])
            ],
        })
    return data


class AmendmentSelection(BaseModel):
    document_id: UUID
    revision: int


class AskInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]
    previous_question: Annotated[str, StringConstraints(max_length=1200)] = ""
    amendment: AmendmentSelection | None = None
    review_on: date | None = None
    policy: AmendmentSelection | None = None
    earlier_questions: list[Annotated[str, StringConstraints(max_length=1200)]] = Field(default_factory=list, max_length=4)
    chat: bool = False


def review_snapshot(matter_id, document_id, revision, current_owner, data):
    source = version(matter_id, document_id, revision, current_owner)
    documents = {"NDA": ask_identity(source)}
    if data.amendment:
        if data.amendment.document_id == document_id:
            raise HTTPException(400, "Choose a separate amendment document from this matter.")
        amendment = version(matter_id, data.amendment.document_id, data.amendment.revision, current_owner)
        documents["Amendment"] = ask_identity(amendment)
        result = compare(source, amendment, data.message, data.previous_question, data.review_on, documents["Amendment"])
    else:
        result = review(source["pages"], data.message, data.previous_question, include_links=data.chat)
    if data.policy:
        if data.policy.document_id in {document_id, data.amendment.document_id if data.amendment else None}:
            raise HTTPException(400, "Choose a separate document for team policy.")
        policy = version(matter_id, data.policy.document_id, data.policy.revision, current_owner)
        documents["Team policy"] = ask_identity(policy)
        if result["groups"] or POLICY_QUESTION.search(data.message):
            query = words(data.message)
            items = sorted(clauses(policy["pages"]), key=lambda item: -len(query & words(item.text)))
            budget = 12
            for item in items[:4]:
                if len(item.spans) > budget:
                    continue
                result["groups"].append({
                    "label": "Team policy", "section": item.number, "document": documents["Team policy"],
                    "passages": list(item.spans), "policy": True,
                })
                budget -= len(item.spans)
            if any(group.get("policy") for group in result["groups"]):
                result["limitations"].append("The selected team policy is separate from the contract and cannot amend it.")
                if all(group.get("policy") for group in result["groups"]):
                    result["summary"] = "The selected team policy contains the following wording. Contractual permission remains unresolved."
    return {
        "matter_id": str(matter_id),
        "question": data.message,
        "previous_question": data.previous_question,
        **({"earlier_questions": data.earlier_questions} if data.earlier_questions else {}),
        "selection": {
            "document_id": str(document_id),
            "revision": revision,
            "amendment": data.amendment.model_dump(mode="json") if data.amendment else None,
            "review_on": data.review_on.isoformat() if data.review_on else None,
            **({"policy": data.policy.model_dump(mode="json")} if data.policy else {}),
        },
        "documents": documents,
        "answer": {
            "kind": "uploaded_review",
            "document": documents["NDA"],
            **result,
            "suggestions": PROMPTS if not result["groups"] else [],
        },
    }


@router.post(VERSION_PATH + "/ask")
async def ask_document(matter_id: UUID, document_id: UUID, revision: int, current_owner: Owner, data: AskInput, request: Request):
    snapshot = await run_in_threadpool(review_snapshot, matter_id, document_id, revision, current_owner, data)
    if chat_runtime.hosted():
        from .chat_model import ground
        grounded = await ground(request, current_owner, snapshot)
        if grounded:
            await run_in_threadpool(stage_grounded_review, matter_id, current_owner, snapshot, grounded)
    return {**snapshot["answer"], "review_id": private_review.fingerprint(snapshot)}


def require_review_sources(connection, matter_id, current_owner, snapshot):
    matter_row(connection, str(matter_id), current_owner)
    for document in snapshot["documents"].values():
        if not connection.execute(
            """SELECT 1 FROM documents d JOIN versions v ON d.id=v.document_id
               WHERE d.id=? AND d.matter_id=? AND v.revision=? AND v.digest=?""",
            (document["id"], str(matter_id), document["revision"], document["sha256"]),
        ).fetchone():
            raise HTTPException(404, "A source revision for this review is unavailable.")


def stage_grounded_review(matter_id, current_owner, snapshot, grounded):
    evidence_id = private_review.fingerprint(snapshot)
    snapshot["answer"]["grounded"] = grounded
    snapshot["model"] = chat_runtime.model()
    with database(write=True) as connection:
        require_review_sources(connection, matter_id, current_owner, snapshot)
        now = int(time.time())
        connection.execute("DELETE FROM pending_chat_reviews WHERE expires<=?", (now,))
        connection.execute(
            """INSERT INTO pending_chat_reviews VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(id, owner) DO UPDATE SET expires=excluded.expires""",
            (private_review.fingerprint(snapshot), current_owner, str(matter_id), evidence_id,
             private_review.encode(snapshot), now + 1800),
        )


ReviewId = Annotated[str, RoutePath(pattern=r"^[0-9a-f]{64}$")]
REVIEW_PATH = "/matters/{matter_id}/reviews"


class SaveReview(AskInput):
    review_id: str = Field(pattern=r"^[0-9a-f]{64}$")


def review_state(connection, matter_id, review_id, current_owner):
    matter_row(connection, str(matter_id), current_owner)
    record = connection.execute(
        "SELECT * FROM private_reviews WHERE matter_id = ? AND id = ?", (str(matter_id), review_id),
    ).fetchone()
    if record is None:
        raise HTTPException(404, "Saved review not found.")
    snapshot = json.loads(record["snapshot"])
    sources, refs = private_review.source_index(snapshot["answer"])
    history = []
    for row in connection.execute(
        """SELECT e.finding, e.revision, e.disposition, e.note, e.citations, e.recorded_at, a.username AS actor
           FROM private_review_events e LEFT JOIN private_review_actors a USING (review_id,finding,revision)
           WHERE e.review_id = ? ORDER BY e.finding, e.revision""", (review_id,),
    ):
        entry = dict(row)
        entry["citations"] = json.loads(entry["citations"])
        if entry["actor"] is None:
            del entry["actor"]
        history.append(entry)
    return {
        "id": review_id, "created_at": record["created_at"], "snapshot": snapshot,
        "sources": sources, "finding_citations": refs, "history": history,
    }


@router.post(VERSION_PATH + "/reviews")
def save_review(matter_id: UUID, document_id: UUID, revision: int, current_owner: Owner, data: SaveReview):
    snapshot = review_snapshot(matter_id, document_id, revision, current_owner, data)
    digest = private_review.fingerprint(snapshot)
    with database(write=True) as connection:
        require_review_sources(connection, matter_id, current_owner, snapshot)
        if digest != data.review_id:
            pending = connection.execute(
                """SELECT snapshot FROM pending_chat_reviews
                   WHERE owner=? AND matter_id=? AND id=? AND evidence_id=? AND expires>?""",
                (current_owner, str(matter_id), data.review_id, digest, int(time.time())),
            ).fetchone()
            if not pending:
                raise HTTPException(409, "The original finding has changed or expired. Run the question again before saving.")
            snapshot = json.loads(pending["snapshot"])
            digest = data.review_id
        connection.execute(
            "INSERT INTO private_reviews VALUES (?, ?, ?, ?) ON CONFLICT(id) DO NOTHING",
            (digest, str(matter_id), private_review.encode(snapshot), private_review.now()),
        )
        return review_state(connection, matter_id, digest, current_owner)


@router.get(REVIEW_PATH)
def saved_reviews(matter_id: UUID, current_owner: Owner):
    with database() as connection:
        matter_row(connection, str(matter_id), current_owner)
        records = connection.execute(
            """SELECT id, snapshot, created_at FROM private_reviews WHERE matter_id = ?
               ORDER BY created_at DESC, id""", (str(matter_id),),
        )
        entries = []
        for row in records:
            snapshot = json.loads(row["snapshot"])
            entries.append({
                "id": row["id"], "question": snapshot["question"], "created_at": row["created_at"],
                "document_title": snapshot["documents"]["NDA"]["title"],
                "document_revision": snapshot["documents"]["NDA"]["revision"],
            })
        return entries


@router.get(REVIEW_PATH + "/{review_id}")
def read_review(matter_id: UUID, review_id: ReviewId, current_owner: Owner):
    with database() as connection:
        return review_state(connection, matter_id, review_id, current_owner)


@router.put(REVIEW_PATH + "/{review_id}/findings/{finding}")
def save_change(matter_id: UUID, review_id: ReviewId, finding: int, current_owner: Owner, change: private_review.ReviewChange):
    with database(write=True) as connection:
        state = review_state(connection, matter_id, review_id, current_owner)
        if not 0 <= finding < len(state["finding_citations"]):
            raise HTTPException(404, "Finding not found in this saved review.")
        if any(not 1 <= ref <= len(state["sources"]) for ref in change.citations):
            raise HTTPException(422, "Choose citations from this saved review.")
        latest = next((entry for entry in reversed(state["history"]) if entry["finding"] == finding), None)
        revision = latest["revision"] if latest else 0
        citations = sorted(change.citations)
        actor = current_owner.removeprefix("account:") if current_owner.startswith("account:") else None
        if revision != change.expected_revision:
            if (latest and revision == change.expected_revision + 1 and latest["disposition"] == change.disposition
                    and latest["note"] == change.note and latest["citations"] == citations and latest.get("actor") == actor):
                return state
            raise HTTPException(409, "This finding was updated. Reload the saved review before editing.")
        if (latest and latest["disposition"] == change.disposition and latest["note"] == change.note
                and latest["citations"] == citations and latest.get("actor") == actor):
            return state
        connection.execute(
            "INSERT INTO private_review_events VALUES (?, ?, ?, ?, ?, ?, ?)",
            (review_id, finding, revision + 1, change.disposition, change.note,
             json.dumps(citations), private_review.now()),
        )
        if actor:
            connection.execute("INSERT INTO private_review_actors VALUES (?, ?, ?, ?)",
                               (review_id, finding, revision + 1, actor))
        return review_state(connection, matter_id, review_id, current_owner)


@router.get(REVIEW_PATH + "/{review_id}/report")
def export_report(matter_id: UUID, review_id: ReviewId, current_owner: Owner, request: Request):
    state = read_review(matter_id, review_id, current_owner)
    return Response(
        private_review.report_html(state, str(request.base_url), chat=chat_runtime.hosted() or request.query_params.get("view") == "chat"), media_type="text/html",
        headers={
            "Content-Disposition": f'attachment; filename="proviso-review-{review_id[:12]}.html"',
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
        },
    )


def ask_identity(source):
    return {
        "id": source["document_id"], "title": source["name"],
        "revision": str(source["revision"]), "sha256": source["digest"], "pdf": source["pdf"],
    }


SourceKey = Annotated[str, RoutePath(pattern=r"^(?:first|p[1-9][0-9]{0,2}s[0-9]{1,3})$")]


@router.get(VERSION_PATH + "/source/{key}")
def ask_source(matter_id: UUID, document_id: UUID, revision: int, current_owner: Owner, key: SourceKey):
    source = version(matter_id, document_id, revision, current_owner)
    for page in source["pages"]:
        for span in page["spans"]:
            span_key = f"p{page['number']}s{span['id']}"
            if key in {"first", span_key}:
                return {
                    "evidence": {
                        "document": ask_identity(source),
                        "node": {**span, "key": span_key, "span_id": span["id"], "page": page["number"]},
                    },
                    "spans": page["spans"],
                    "page": page["number"] if source["pdf"] else None,
                }
    raise HTTPException(404, "Cited passage not found.")


@router.get(VERSION_PATH + "/original")
def original(matter_id: UUID, document_id: UUID, revision: int, current_owner: Owner):
    data = read_version(matter_id, document_id, revision, current_owner, original=True)
    filename = quote(data["name"], safe="")
    return Response(
        data["original"], media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )
