# Proviso — Decision Desk

Product upgrade for the existing `~/proviso` project. The existing ContractNLI data,
HydraDB store, evaluation scripts and `runs/` artifacts are not replaced. This ZIP
updates `proviso_app/` and adds a development-only evaluator and optional Makefile.

## Start

1. Stop the old workspace server with Ctrl+C. Keep HydraDB running.
2. Extract this ZIP into the existing Proviso root (the directory containing
   `.venv/`, `.hydradb/`, `experiments/`, `data/` and `runs/`).
3. In a terminal:

```sh
cd ~/proviso
source .venv/bin/activate
python -m pip install -r proviso_app/requirements.txt
python -m proviso_app
```

Open http://127.0.0.1:8765. The existing virtual environment must already have
SelfGraph, sentence-transformers, google-genai and the tested HydraDB connection.
The app connects to `bolt://127.0.0.1:7687` using `.hydradb/auth-token`.
It binds only to localhost. No Gemini calls are made in default mode.

## Product demo

The app opens an explicitly illustrative NDA with an actual text-derived permission
in Section 2.2, safeguards in Section 4, and a source-code override in Section 5.1.
Choose an action preset or type your own intended action, then **Inspect action**.
The engine creates a separate legal graph, embeds the question, traverses the live
HydraDB graph and shows exact source spans, dependency paths and the vector comparison.
Click any source or path node to read its original contract text. Clause inventory
cards also jump to matching source text. The sample is synthetic and is not benchmark
evidence. For a real-document demo, select a ContractNLI development NDA or upload a
text-based PDF, TXT or Markdown document. Uploaded text stays on the local machine
unless you explicitly request Gemini reasoning.

To enable a provisional legal assessment, stop the app and run:

```sh
python -m proviso_app --gemini
```

Paste your current API key privately into the hidden terminal prompt. Click **Assess
with Gemini** after inspection. Only selected excerpts, the scenario and textual
relationship metadata are sent. The engine makes one generation call per uncached
assessment, rate-limits request starts to 6.1 seconds within the app process, and
validates all quoted evidence against the exact selected source spans before displaying
an assessment. It does not coordinate quotas with other processes. Stop other Gemini
jobs and check your free-tier allowance. Failed API calls can be retried manually;
credentials are never stored in app files. The in-memory cache lasts until server
restart. An unchecked or checked review box is only a local reading aid, not proof a
condition is satisfied.

## Architecture

- `proviso_app/semantic.py`: rule-based semantic-textual extractor. Every graph node
  retains source character offsets, a span ID and exact text. It recognizes modal
  cues, definitions, inline qualifiers, numbered/list structures and explicit references.
  A `notwithstanding Section X` cue creates an override-reference edge and a reverse
  discoverability edge. Ambiguous duplicate section numbers are ignored. These are
  heuristic textual relationships, not a full legal ontology or verified interpretation.
- `proviso_app/decision.py`: versioned, document-specific graph namespace. SelfGraph
  inserts nodes and typed edges into HydraDB; IDs and relationship sets are checked.
  BGE ranks spans, and live outgoing traversal follows up to two hops (maximum 15
  neighbor queries). Two high-ranked anchors are retained when they fit; a bounded
  dependency bundle includes intermediate sources and explicitly connected conditions
  when they fit. Remaining candidates compete with vector matches. Both product
  methods share a maximum of 8 complete spans and 6,500 formatted context characters
  (not an exact token cap). Paths shown come from actual traversal results, not the
  extractor's local edge list. This policy can omit relevant conditions, particularly
  in deeply nested, unusually formatted or long agreements.
- `proviso_app/server.py`: document library, upload, local viewer and prior research
  comparison. The previous one-hop `Frozen` and `Explore` research modes remain
  separate from Decision Desk. Aggregate benchmark JSON is read-only.
- `proviso_app/static/`: compiled TypeScript frontend; no Node build is needed to run.

## Evaluate the new product strategy without Gemini

```sh
python -u -m experiments.eval_decision_dev --limit-docs 5
```

This uses the first five development documents and every hypothesis for those documents,
with identical per-method evidence budgets. To evaluate all 61 development documents,
omit `--limit-docs`. No test labels or LLM calls are used during retrieval; gold evidence
is accessed only after retrieval for scoring. The report is saved separately as
`runs/product_decision_dev_<number of documents>.json`.

The original official test benchmark remains unchanged: vector recall 51.43%, original
Proviso 51.45%; 80-question random answer sample 77.50% for each method. Those are
results of the older frozen retrieval configuration, NOT the new Decision Desk.
The new architecture has not been evaluated on actual ContractNLI data in this build.
Do not claim that it beats RAG until independently measured. Do not tune against the
already-inspected official test results. The sample walkthrough is illustrative.

Optional `make -f Makefile.proviso run`, `make -f Makefile.proviso eval` (existing
frozen retrieval and saved report), `make -f Makefile.proviso eval-product` (new dev
retrieval) and `make -f Makefile.proviso test`. The optional file avoids overwriting
an existing project Makefile; merge targets into that Makefile if desired.

## Verification and limitations

The offline Python suite and strict TypeScript build passed. Browser interaction was
smoke-tested with the real UI and FastAPI test-client bridge, a synthetic in-memory
graph store, deterministic synthetic scores and a mocked Gemini assessment. No live
HydraDB, BGE inference or Gemini calls were available in this build environment. The
first real end-to-end integration check must run on your machine. If an entity or
relationship set differs from the extractor output, the semantic path fails explicitly
instead of presenting a fake graph. The sample should remain labelled illustrative.
The local regex parser may misclassify modal language; multi-hop limits and incomplete
text extraction may miss obligations. Scanned or encrypted PDFs are unsupported.
Quoted text verification confirms that a quotation exists, not that the conclusion
is legally correct. The app is a research prototype, not legal advice.
