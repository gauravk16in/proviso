"""Local-only FastAPI application. No benchmark files are written by this app."""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import re
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import chat_runtime

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"
UPLOADS = ROOT / "workspace" / "contracts"
MODEL = "gemini-3.5-flash-lite"
TYPES = ["HAS_LIST_ITEM", "HAS_SUBCLAUSE", "REFERENCES", "USES_DEFINITION"]
MODES = {"frozen": (["HAS_SUBCLAUSE"], .75), "explore": (TYPES, .50)}
K = 5
MAX_UPLOAD = 5 * 1024 * 1024
PROMPT = """You are a contract natural language inference system.
Evaluate the hypothesis using only the supplied contract text.
Entailment: the evidence supports the hypothesis.
Contradiction: the evidence contradicts the hypothesis.
NotMentioned: the evidence establishes neither.
Consider all relevant conditions, exceptions and qualifications.
Cite all supplied spans necessary to justify your answer.
Never invent evidence or legal facts. Keep your explanation concise."""


@dataclass(frozen=True)
class Document:
    id: str
    title: str
    text: str
    offsets: tuple[tuple[int, int], ...]
    source: str

    @property
    def spans(self):
        return [self.text[a:b] for a, b in self.offsets]

    @property
    def prefix(self):
        kind, ident = self.id.split(":", 1)
        return f"span:v2-dev-{ident}-" if kind == "dev" else f"span:workspace-{ident}-"

    def summary(self):
        return {"id": self.id, "title": self.title, "source": self.source,
                "span_count": len(self.offsets), "characters": len(self.text)}


@lru_cache(maxsize=1)
def dataset():
    p = ROOT / "data" / "contract-nli" / "dev.json"
    if not p.exists():
        return {}, []
    raw = json.loads(p.read_text(encoding="utf-8"))
    docs = {}
    for d in raw["documents"]:
        ident = f"dev:{d['id']}"
        docs[ident] = Document(ident, d.get("file_name") or f"Contract {d['id']}",
                               d["text"], tuple(tuple(x) for x in d["spans"]), "ContractNLI dev")
    # Only documents and hypothesis text are kept; no gold labels are used.
    return docs, [v["hypothesis"] for v in raw["labels"].values()]


def uploaded_documents():
    docs = {}
    for p in sorted(UPLOADS.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        ident = f"upload:{p.stem}"
        docs[ident] = Document(ident, d["title"], d["text"],
                               tuple(tuple(x) for x in d["offsets"]), "Local upload")
    return docs


def sample_document():
    text = (
        '1. Definitions\n'
        '“Confidential Information” means non-public commercial and technical information disclosed under this Agreement.\n'
        '2. Disclosure\n'
        '2.1 The Recipient shall not disclose Confidential Information to third parties except as expressly permitted under Section 2.2.\n'
        '2.2 The Recipient may disclose Confidential Information to professional consultants, subject to Section 4.\n'
        '3. Permitted use\n'
        'The Recipient shall use Confidential Information solely to evaluate the proposed transaction.\n'
        '4. Safeguards\n'
        '4.1 Each consultant must have a legitimate need to know the information for the proposed transaction.\n'
        '4.2 Before any disclosure, the Recipient must obtain a written confidentiality undertaking from the consultant, subject to Section 5.\n'
        '5. Restricted material\n'
        '5.1 Notwithstanding Section 2.2, the Recipient shall not disclose source code to any consultant unless the Discloser gives prior written consent.\n'
        '6. Return and destruction\n'
        'Upon termination, the Recipient shall return or destroy Confidential Information, except for copies required by applicable retention law.'
    )
    return Document('demo:consultant-nda','Consultant disclosure NDA (illustrative)',text,tuple(segment_text(text)),'Illustrative sample')


def catalog():
    sample = sample_document()
    public = {}
    path = ROOT / "CommonPaper-Mutual-NDA.md"
    if path.is_file():
        text = path.read_text(encoding="utf-8")
        doc = Document("public:common-paper", "Common Paper Mutual NDA v1.0",
                       text, tuple(segment_text(text)), "Public standard terms · unsigned")
        public[doc.id] = doc
    return {sample.id:sample, **public, **dataset()[0], **uploaded_documents()}


def get_doc(ident):
    if ident.startswith("matter:"):
        from .matter_fixtures import source_version
        return source_version(ident).document
    d = catalog().get(ident)
    if d is None:
        raise HTTPException(404, "Contract not found")
    return d


def segment_text(text: str):
    """Conservative line/paragraph segmentation with exact Python offsets.
    For large paragraphs split on sentence boundaries, then bounded chunks.
    This is not the official ContractNLI segmentation.
    """
    offsets = []
    for block in re.finditer(r"[^\n]+", text):
        a, b = block.span()
        if not text[a:b].strip():
            continue
        cursor = a
        # Keep numbered short clauses together. Split long lines at sentences.
        boundaries = [a + m.end() for m in re.finditer(r"[.!?](?=\s+[A-Z])", text[a:b])] if b-a > 700 else []
        for end in boundaries + [b]:
            while end-cursor > 1400:
                cut = text.rfind(" ", cursor+700, cursor+1400)
                cut = cut if cut > cursor else cursor+1400
                offsets.append((cursor, cut)); cursor = cut
            if end > cursor and text[cursor:end].strip():
                offsets.append((cursor, end))
            cursor = end
    return offsets


def upload_pages(name, body):
    suffix = Path(name).suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(body))
        if reader.is_encrypted:
            raise ValueError("Password-protected PDFs are not supported.")
        if len(reader.pages) > 100:
            raise ValueError("PDF must be at most 100 pages.")
        return [page.extract_text() or "" for page in reader.pages]
    if suffix in {".txt", ".md"}:
        return [body.decode("utf-8-sig")]
    raise ValueError("Choose a text-based PDF, UTF-8 TXT, or Markdown file.")


def parse_upload(name, body):
    text = "\n\n".join(upload_pages(name, body))
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(text) < 30:
        raise ValueError("No usable text found. Scanned PDFs need OCR before upload.")
    if len(text) > 120_000:
        raise ValueError("Contract must be under 120,000 extracted characters.")
    offsets = segment_text(text)
    if not offsets or len(offsets) > 800:
        raise ValueError("Contract must yield between 1 and 800 text spans.")
    return text, offsets


class WorkspaceExtractor:
    def __init__(self, doc):
        self.doc = doc

    async def extract(self, document):
        from selfgraph import Extraction
        from experiments.legal_edges_v2 import extract_edges
        d = self.doc
        if document.text != d.text:
            raise RuntimeError("SelfGraph changed/chunked the input text; cannot safely map offsets.")
        entities = [{"id": d.prefix+str(i), "type": "Span",
                     "name": f"Workspace {d.id} Span {i}",
                     "properties": {"document_id": d.id, "span_id": i, "text": d.text[a:b],
                                    "start": a, "end": b, "version": "workspace"}}
                    for i, (a, b) in enumerate(d.offsets)]
        relations = [{"from_entity": entities[s]["id"], "type": t, "to_entity": entities[e]["id"]}
                     for s, t, e in extract_edges(d.spans)]
        return Extraction.model_validate({"entities": entities, "relations": relations})


def graph_store():
    from selfgraph import HydraDBStore
    token_path = Path(os.environ.get("PROVISO_DB_TOKEN_FILE", ROOT / ".hydradb" / "auth-token"))
    token = token_path.read_text().strip()
    return HydraDBStore("bolt://127.0.0.1:7687", auth=("neo4j", token))


_upload_lock = asyncio.Lock()


async def ensure_index(doc):
    if doc.source == "ContractNLI dev":
        # Never re-index or mutate the existing development graph.
        checkpoint = ROOT / "runs" / "dev_graph_index_v2.json"
        if not checkpoint.exists() or doc.id.split(":", 1)[1] not in json.loads(checkpoint.read_text()):
            raise RuntimeError("Development V2 graph is missing; run experiments/index_dev_graph_v2.py --limit 61.")
        return
    from selfgraph import SelfGraph
    marker = UPLOADS / (doc.id.split(":", 1)[1] + ".indexed")
    async with _upload_lock:
        UPLOADS.mkdir(parents=True, exist_ok=True)
        if marker.exists():
            return
        async with SelfGraph(store=graph_store(), extractor=WorkspaceExtractor(doc)) as graph:
            result = await graph.insert.text(doc.text, source_id="proviso-"+doc.id,
                                             metadata={"document_id": doc.id})
            if {e.id for e in result.entities} != {doc.prefix+str(i) for i in range(len(doc.offsets))}:
                raise RuntimeError("Uploaded graph entity IDs did not match expected spans.")
        marker.write_text("indexed\n")


_model = None
_embeddings = OrderedDict()
_model_lock = threading.Lock()


def score_spans(doc, question):
    global _model
    from sentence_transformers import SentenceTransformer
    with _model_lock:
        if _model is None:
            _model = SentenceTransformer("BAAI/bge-small-en-v1.5", device="cpu")
        if doc.id not in _embeddings:
            _embeddings[doc.id] = _model.encode(doc.spans, normalize_embeddings=True, show_progress_bar=False)
            if len(_embeddings) > 8:
                _embeddings.popitem(last=False)
        _embeddings.move_to_end(doc.id)
        query = _model.encode("Represent this sentence for searching relevant passages: " + question,
                              normalize_embeddings=True, show_progress_bar=False)
        return (_embeddings[doc.id] @ query).tolist()


async def graph_paths(doc, seeds, allowed):
    from selfgraph import SelfGraph
    paths = set()
    async with SelfGraph(store=graph_store(), extraction="regex") as graph:
        for seed in seeds:
            node = doc.prefix + str(seed)
            near = await graph.neighbors(node, depth=1, direction="out", types=allowed,
                                         limit=len(doc.offsets))
            if near.truncated:
                raise RuntimeError("HydraDB traversal was truncated; refusing incomplete graph.")
            for edge in near.relations:
                if edge.from_entity != node or edge.type not in allowed:
                    continue
                if not edge.to_entity.startswith(doc.prefix):
                    raise RuntimeError("Cross-document relationship detected.")
                target = int(edge.to_entity[len(doc.prefix):])
                if not 0 <= target < len(doc.offsets):
                    raise RuntimeError("Invalid span ID returned from graph.")
                paths.add((seed, edge.type, target))
    return sorted(paths)


def rerank(scores, paths, alpha):
    ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    adjusted = scores.copy()
    for source, kind, target in paths:
        adjusted[target] = max(adjusted[target], scores[target] + alpha * max(0, scores[source]-scores[target]))
    graph = sorted(ranked, key=lambda i: adjusted[i], reverse=True)
    return ranked, graph, adjusted


TRACES = OrderedDict()
_ANSWER_CACHE = OrderedDict()
_answer_lock = asyncio.Lock()
_last_api = 0.0


def remember(store, key, val, limit=64):
    store[key] = val
    store.move_to_end(key)
    if len(store) > limit:
        store.popitem(last=False)


class TraceRequest(BaseModel):
    document_id: str
    question: str = Field(min_length=3, max_length=1200)
    mode: Literal["frozen", "explore"] = "frozen"


class AnswerRequest(BaseModel):
    trace_id: str
    method: Literal["Vector", "Proviso", "Both"] = "Both"


class LegalAnswer(BaseModel):
    label: Literal["Entailment", "Contradiction", "NotMentioned"]
    evidence_ids: list[int]
    explanation: str


def format_context(doc, ids):
    return "\n\n".join(f"[Span {i}]\n{doc.spans[i]}" for i in sorted(ids))


def gemini_enabled():
    return os.getenv("PROVISO_ENABLE_GEMINI") == "1" and bool(os.getenv("GEMINI_API_KEY"))


def generate(question, context):
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"],
        http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)))
    config = types.GenerateContentConfig(system_instruction=PROMPT, temperature=0,
        max_output_tokens=768, thinking_config=types.ThinkingConfig(thinking_level="minimal"),
        response_mime_type="application/json", response_json_schema=LegalAnswer.model_json_schema())
    start = time.perf_counter()
    try:
        response = client.models.generate_content(model=MODEL,
            contents=f"Hypothesis:\n{question}\n\nContract evidence:\n{context}", config=config)
        answer = LegalAnswer.model_validate_json(response.text)
        usage = response.usage_metadata
        inp = usage.prompt_token_count or 0
        out = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
        return {"label": answer.label, "citations": answer.evidence_ids, "explanation": answer.explanation,
                "input_tokens": inp, "output_tokens": out, "api_latency_s": time.perf_counter()-start,
                "estimated_cost_usd": (inp*.30 + out*2.50)/1_000_000}
    finally:
        client.close()


async def answer_one(doc, question, ids):
    global _last_api
    context = format_context(doc, ids)
    key = hashlib.sha256((MODEL+PROMPT+question+context).encode()).hexdigest()
    async with _answer_lock:
        if key in _ANSWER_CACHE:
            return {**_ANSWER_CACHE[key], "cached": True}
        await asyncio.sleep(max(0, 6.1-(time.monotonic()-_last_api)))
        _last_api = time.monotonic()
        ans = await asyncio.to_thread(generate, question, context)
        remember(_ANSWER_CACHE, key, ans, 128)
        return {**ans, "cached": False}


app = FastAPI(title="Proviso workspace", docs_url=None, redoc_url=None)


@app.middleware("http")
async def local_origin(request: Request, call_next):
    path = request.url.path
    origin = request.headers.get("origin")
    request_origin = str(request.base_url).rstrip("/")
    if chat_runtime.hosted():
        if not chat_runtime.configured():
            return JSONResponse({"detail": "Chat staging is not configured."}, status_code=503)
        if request_origin != chat_runtime.configured_origin() or (origin and origin != request_origin):
            return JSONResponse({"detail": "Open the configured HTTPS origin."}, status_code=403)
        chat_assets = {"/static/ask.js", "/static/ask.css", "/static/ask-publisher.css", "/static/ask.js.LEGAL.txt"}
        if not (path in {"/", "/api/ask/context"} or path in chat_assets or path.startswith("/api/private/")):
            return JSONResponse({"detail": "This page is unavailable in Proviso Chat."}, status_code=404)
    else:
        if request.url.hostname not in {"127.0.0.1", "localhost", "testserver"}:
            return JSONResponse({"detail": "Local workspace only"}, status_code=403)
        if origin and origin not in {request_origin, "http://testserver"}:
            return JSONResponse({"detail": "Cross-origin request blocked"}, status_code=403)
        if os.getenv("PROVISO_PILOT") == "1" and path.startswith("/api/"):
            if not (path.startswith("/api/private/") or path == "/api/ask/context"):
                return JSONResponse({"detail": "Use the signed-in document review."}, status_code=404)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if chat_runtime.hosted() and not path.endswith("/report"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/")
async def index(request: Request):
    view = request.query_params.get("view")
    if chat_runtime.hosted() or view == "chat":
        mode = "hosted" if chat_runtime.hosted() else "preview"
        return HTMLResponse((STATIC / "ask.html").read_text().replace("<body>", f'<body data-chat="{mode}">', 1))
    if view == "contracts" or (os.getenv("PROVISO_PILOT") == "1" and view in {"review", "what-if", "matter"}):
        return FileResponse(STATIC / "contracts.html")
    if view in {"review", "what-if", "matter"} or os.getenv("PROVISO_DEFAULT_VIEW") == "review":
        return FileResponse(STATIC / "index.html")
    return FileResponse(STATIC / "ask.html")


@app.get("/api/config")
async def config():
    review=[]
    if os.getenv("PROVISO_REVIEW_MODE")=="1":
        from .review_mode import question_bank
        review=list(question_bank().values())
    return {"review_questions":review,"demo": os.getenv("PROVISO_DEMO") == "1", "gemini_enabled": gemini_enabled(), "model": MODEL, "hypotheses": dataset()[1]}


@app.get("/api/documents")
async def documents():
    return [d.summary() for d in catalog().values()]


@app.get("/api/document/{ident}")
async def document(ident: str):
    d = get_doc(ident)
    return {**d.summary(), "text": d.text,
            "spans": [{"id": i, "text": d.text[a:b], "start": a, "end": b}
                      for i, (a, b) in enumerate(d.offsets)]}


@app.post("/api/upload")
async def upload(request: Request, name: str):
    if request.headers.get("content-type", "").split(";")[0] != "application/octet-stream":
        raise HTTPException(415, "Upload raw file bytes")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_UPLOAD:
            raise HTTPException(413, "Upload must be under 5 MB")
    try:
        text, offsets = await asyncio.to_thread(parse_upload, name, bytes(body))
    except Exception as exc:
        raise HTTPException(400, f"Could not extract contract: {exc}") from None
    ident = hashlib.sha256(text.encode()).hexdigest()[:24]
    UPLOADS.mkdir(parents=True, exist_ok=True)
    path = UPLOADS / (ident+".json")
    if not path.exists():
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps({"title": Path(name).name[:160], "text": text, "offsets": offsets}), encoding="utf-8")
        temp.replace(path)
    return get_doc("upload:"+ident).summary()


@app.post("/api/trace")
async def trace(req: TraceRequest):
    doc = get_doc(req.document_id)
    question = req.question.strip()
    if len(question) < 3:
        raise HTTPException(400, "Enter a substantive question or hypothesis.")
    allowed, alpha = MODES[req.mode]
    try:
        await ensure_index(doc)
        start = time.perf_counter()
        scores = await asyncio.to_thread(score_spans, doc, question)
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        vector_ms = (time.perf_counter()-start)*1000
        start = time.perf_counter()
        paths = await graph_paths(doc, ranked[:2], allowed)
        ranked, graph, adjusted = rerank(scores, paths, alpha)
        graph_ms = (time.perf_counter()-start)*1000
    except Exception as exc:
        raise HTTPException(503, f"Local retrieval unavailable: {str(exc)[:350]}. Check HydraDB and the Python environment.") from None
    tid = uuid.uuid4().hex
    result = {"trace_id": tid, "document_id": doc.id, "question": question, "mode": req.mode,
              "alpha": alpha, "types": allowed, "seeds": ranked[:2],
              "vector": ranked[:K], "proviso": graph[:K], "paths": [list(p) for p in paths],
              "scores": scores, "adjusted": adjusted, "vector_ms": vector_ms, "graph_ms": graph_ms,
              "changed": set(ranked[:K]) != set(graph[:K]), "graph_source": "Live HydraDB via SelfGraph"}
    remember(TRACES, tid, (doc, result))
    return result


@app.post("/api/answer")
async def answer(req: AnswerRequest):
    if not gemini_enabled():
        raise HTTPException(403, "Gemini disabled. Stop the benchmark before launching with --gemini.")
    if req.trace_id not in TRACES:
        raise HTTPException(404, "Trace expired. Trace evidence again.")
    doc, r = TRACES[req.trace_id]
    methods = ["Vector", "Proviso"] if req.method == "Both" else [req.method]
    results = {}
    errors = {}
    for method in methods:
        selected = r["vector" if method == "Vector" else "proviso"]
        try:
            ans = await answer_one(doc, r["question"], selected)
            results[method] = {**ans, "selected": selected,
                "valid_citations": set(ans["citations"]).issubset(selected)}
        except Exception as exc:
            # Do not reveal an API credential even if an SDK error contains it.
            msg = str(exc).replace(os.getenv("GEMINI_API_KEY", "") or "__no_key__", "[redacted]")
            errors[method] = f"Gemini request failed: {msg[:280]}"
            break
    return {"results": results, "errors": errors, "model": MODEL}


@app.get("/api/benchmark")
async def benchmark():
    # Aggregate reports only, not test answers or annotations.
    result = {}
    reports = {
        "holdout": ROOT / "study2" / "final_holdout.json",
        "retrieval": ROOT / "runs" / "test_retrieval_metrics.json",
        "sample": ROOT / "runs" / "test_answer_sample_report.json",
        "diagnostic": ROOT / "runs" / "test_answer_diagnostic_report.json",
    }
    for label, path in reports.items():
        try:
            report = json.loads(path.read_text())
            if label == "holdout":
                primary = report["primary"]
                result[label] = {
                    key: primary[key] for key in ("documents", "questions", "evidence")
                }
                result[label]["scores"] = {
                    arm: {metric: primary["methods"][arm][metric] for metric in ("recall", "all_gold")}
                    for arm in ("calibrated_plain", "calibrated_graph")
                }
                result[label]["recall_ci"] = primary["paired_delta_ci95"]["recall"]
            else:
                result[label] = report
        except (OSError, json.JSONDecodeError, KeyError):
            pass  # Reports can be absent, or a benchmark may be writing one.
    return result


from .decision import router as decision_router
app.include_router(decision_router)

from .simulator import router as simulator_router
app.include_router(simulator_router)

from .playbook import router as playbook_router
app.include_router(playbook_router)

from .version_review import router as version_router
app.include_router(version_router)

from .reviewer_feedback import router as feedback_router
app.include_router(feedback_router)

from .conflict_review import router as conflict_router
app.include_router(conflict_router)

from .ask import router as ask_router
app.include_router(ask_router)

from .private_matters import router as private_matters_router
app.include_router(private_matters_router)

app.mount("/static", StaticFiles(directory=STATIC), name="static")
