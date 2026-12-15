# Proviso

**Proviso helps reviewers check a planned action against a nondisclosure agreement (NDA), one cited clause at a time.**

[Quickstart](#quickstart) · [Walkthrough](#review-a-disclosure) · [Architecture](#architecture) · [Test results](#test-results) · [Retrieval study](#does-the-graph-help) · [1.15 release notes](docs/CHAT_RELEASE.md)

A team wants to share source code with a consultant. A search for *consultant* finds §3 of the sample NDA, which permits disclosure. The requirement for **prior written consent** is one section away, in §4(c).

Proviso follows those references in chat. Open a citation to verify the wording, compare the agreement with team policy, then export your decision with the original evidence.

![The sample NDA restricts disclosure in §2. Section 3 permits professional consultants only when all of §4 holds — need for the permitted purpose, a signed confidentiality undertaking and prior written consent.](docs/images/clause-map.png)

**Proviso Chat 1.15 is a staging candidate.** The local preview retrieves and quotes evidence without an API key. A reviewer still needs to establish the facts and decide whether the conditions are met.

## Quickstart

Use Python 3.11 or 3.12. The repository includes the compiled interface. The local demo runs without Node.js, Docker, HydraDB or a model service.

```bash
git clone https://github.com/gauravk16in/proviso.git
cd proviso
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-hosted-chat.txt
python -m proviso_app --demo
```

Leave the server running and open **[http://127.0.0.1:8765/?view=chat](http://127.0.0.1:8765/?view=chat)**. The `?view=chat` parameter opens the upload workflow. The root URL opens the earlier Ask examples.

On Windows PowerShell, create the environment with `py -3.12 -m venv .venv` and activate it with `.\.venv\Scripts\Activate.ps1`.

## Review a disclosure

1. Choose **Attach document** and select [A-base-nda.txt](verification/ask-qa/fixtures/A-base-nda.txt) from `verification/ask-qa/fixtures/`. The first upload starts a private matter automatically.
2. Ask **Can we share with a consultant?** Look for the restriction in §2, the exception in §3 and all three conditions in §4. Expand **Clause links** to follow the references.
3. Open citation **3**. Check the highlighted text against §4(a)–(c), including who must give consent. Press **Esc** to return to the citation.

![Proviso Chat displaying the three cited provisions alongside revision 1 of the sample NDA, with all three conditions highlighted in the source drawer.](docs/images/chat-evidence.png)

### Take the review further

| What you want to check | What to do in Chat |
| --- | --- |
| Does our team require another approval? | In **Documents**, choose **Attach team policy** and select [C-team-playbook.txt](verification/ask-qa/fixtures/C-team-playbook.txt). Ask *What should I do before sharing source code?* Internal security approval appears under **Team policy**. The NDA still requires the discloser’s consent. |
| Which draft am I reviewing? | Choose **Upload new revision** and switch versions in **Documents**. Each earlier citation stays tied to its original revision and page. |
| Did an amendment change the rule? | Choose **Attach amendment**, select one amendment and set a review date. The app compares explicit numbered changes. The [Cedar Consulting example](verification/ask-qa/fixtures/B-amendment.txt) exposes a known gap around §4(c) and Schedule A. |
| How do I record my judgment? | Choose **Review findings**, select a finding, confirm, correct or reject it, and **Save decision**. Reopen it under **Documents → Saved reviews** to see the original finding and decision history. |
| What can another reviewer verify? | **Export report** downloads printable HTML with the question, revisions, findings, reviewer notes and quoted passages. Excerpts work offline. Opening a source in Proviso requires access to that revision. |

| Cited answer | Reviewer correction | Exported report |
| :---: | :---: | :---: |
| [![Chat showing three inline citations on a phone-sized screen](docs/images/chat-mobile.png)](docs/images/chat-mobile.png) | [![A reviewer records why contractual consent and security approval must be checked separately](docs/images/review-mobile.png)](docs/images/review-mobile.png) | [![HTML report including the two document revisions and the saved correction](docs/images/report-mobile.png)](docs/images/report-mobile.png) |

*Captured in Chromium at 390 px using the fictional NDA and team policy. Select any image to enlarge it.*

<details>
<summary><strong>Supported documents and local storage</strong></summary>

Upload a searchable PDF, UTF-8 TXT or Markdown file. Each file can contain up to 120,000 extracted characters and 800 text spans. The upload limit is 5 MiB per file and 100 pages per PDF. Image-only PDFs need OCR first.

Demo access follows the current browser profile. Clearing its session cookie can remove access to saved matters. Originals and extracted text stay in `workspace/private-matters/matters.sqlite3` by default. Set `PROVISO_MATTERS_DB` to choose another path. Exported reports contain the quoted text and reviewer notes.

</details>

## Architecture

![Chat exchanges files and questions with FastAPI, which checks access to SQLite-backed revisions. A shared retrieval step selects evidence for local extraction or a validated hosted draft. Both lead to human review and export.](docs/images/architecture.png)

1. **Scope the request.** FastAPI checks access to the matter and each selected revision. Uploads preserve the original bytes, SHA-256 digest, page text and character offsets. An invalid first upload leaves no empty matter. [Document and access routes](proviso_app/private_matters.py)
2. **Find the rule and its qualifications.** A clause number or question topic identifies candidate provisions. The retriever follows explicit references, list items, subclauses and definitions for up to three rounds. It flags unresolved references, duplicate numbers and incomplete coverage. [NDA retrieval](proviso_app/nda_ask.py) · [Typed links](experiments/legal_edges_v2.py) · [Amendments](proviso_app/nda_amendment.py)
3. **Keep the evidence auditable.** The reader checks the cited text against its stored offsets before highlighting it. Saving a correction preserves the original finding and appends a reviewer decision. [Source reader](proviso_app/static/source-passage.js) · [Review and report logic](proviso_app/private_review.py)

### Operating modes

| Mode | Entry point | Processing and access |
| --- | --- | --- |
| Local preview | `python -m proviso_app --demo` → [Chat](http://127.0.0.1:8765/?view=chat) | Browser-scoped documents and local quoted evidence. |
| Supervised pilot | Provision accounts, then run `python -m proviso_app --pilot` | Owners grant and revoke reviewer access. Reviewers can inspect evidence, annotate findings and export reports. [Pilot setup](docs/PILOT.md) |
| Hosted staging | Configured HTTPS origin at `/` | Named accounts and server-side Gemini drafting when evidence is available. [Configuration and release gates](docs/CHAT_RELEASE.md#signed-in-https-staging) |

In hosted staging, the server sends the question, up to four earlier questions, retrieval limitations and up to 24,000 characters of selected evidence. Gemini has no tools. The server validates the response schema, citation IDs and contract-versus-policy labels. A reviewer must still check whether the cited words support the claim. Hosted tests used a mock provider. Live Gemini quality, deployed access controls and independent legal review remain open. [Draft validation](proviso_app/chat_model.py)

## Test results

**23 automated tests passed** on the 1.15 application. Chromium checks passed at **1440 px and 390 px**. The separate synthetic suite recorded **8 passes and 7 blocked cases** across 15 scenarios.

| Check | Verified behavior |
| --- | --- |
| [Application tests](proviso_app/tests/) | Upload rollback, revision boundaries, reviewer access, citation validation, provider timeout, retry and cancellation. |
| [Chat](experiments/smoke_chat_release.py) and [PDF evidence](experiments/smoke_uploaded_ask.py) | Recovery after an invalid upload, exact multi-line highlights, page-two exceptions and keyboard return. |
| [Amendments](experiments/smoke_amendment_ask.py) and [reports](experiments/smoke_review_reports.py) | Dated section replacement, ambiguous changes, saved corrections and links from an exported report back to the cited page. |
| [Account isolation](experiments/smoke_pilot.py) | Reviewer access and revocation, isolation between accounts and deletion of dependent review records. |

### What the synthetic cases reveal

The replay checked **101 citation occurrences** against the stored document identity, revision digest, page, text and offsets. Correctly locating a quote and applying it to a factual scenario are separate checks.

| Cases | Result | Behavior |
| --- | --- | --- |
| T01–T02 | Pass | Source code falls within §1. The disclosure answer retrieves the §2 → §3 → §4 chain. |
| T03–T05 | Blocked | The answer finds §4 but cannot reliably apply the consultant facts supplied in the question. |
| T06–T07 | Pass | The answer identifies no payment obligation and a two-year survival period. |
| T08–T10 | Blocked | The date and named-consultant exception to §4(c) remain unresolved. |
| T11–T13 | Pass | The selected policy has separate citations. A missing §4 is flagged. |
| T14 | Blocked | The API rejects multiple amendments with HTTP 422. |
| T15 | Pass | Another account’s document, source, original and question endpoints all return 404. |

The runner exits successfully when it reproduces the expected blocked states. Check the per-case status. [Recorded requests and evidence](verification/chat-release/T01-T15-chat-traces.json) · [Release test register](docs/CHAT_RELEASE.md#test-register)

<details>
<summary><strong>Reproduce the checks</strong></summary>

Run these commands from the project root with the quickstart environment active. The browser checks start their own local servers. Set `CHROME_PATH` to an existing Chromium executable to skip the browser download.

```bash
python -m pip install pytest playwright
python -m playwright install chromium
python -m pytest -q proviso_app/tests
python -m experiments.smoke_chat_release
python -m experiments.verify_ask_fixtures --chat --output /tmp/proviso-chat-cases.json
make smoke-uploaded-ask smoke-amendment-ask smoke-review-reports smoke-pilot
```

The last command requires Make. See the [Makefile](Makefile) for equivalent Python commands. The [staging harness](experiments/measure_chat_staging.py) uses a simulated provider to exercise concurrency limits.

</details>

## Does the graph help?

An incomplete exception can change a review. We measured how often the retriever returned **every annotated passage** for a question. Adding typed graph features to the matched text ranker recovered the complete evidence for **14 more questions** overall.

| Grouped ContractNLI holdout | Text ranker | Same ranker + graph |
| --- | ---: | ---: |
| All required evidence retrieved | 957 / 1,114 (85.91%) | **971 / 1,114 (87.16%)** |
| Mean evidence recall at five passages | 93.69% | **94.34%** |
| Recall on 575 multi-passage questions | 89.16% | **90.09%** |

The study held out 106 NDAs from the ContractNLI **training split**, keeping near-duplicates together in 101 groups. Of 1,802 questions, 1,114 had annotated evidence. Both rankers used the same 20 candidates, five-passage limit and 512-WordPiece budget. The paired 95% interval for the recall gain was **+0.168 to +1.208 percentage points**. [Study design](study2/DESIGN.md) · [Frozen results](study2/final_holdout.json)

In a separate eight-case development audit, the text ranker retrieved both the permission and its qualification in 8/8 cases. The graph ranker did so in 7/8. On NDA 16 it retained the permission and dropped a confidentiality requirement. [Case analysis](docs/PRODUCT_REVIEW.md#matched-development-audit)

These figures measure retrieval in the research pipeline. Uploaded Chat uses local clause links. A separate live replay through SelfGraph and HydraDB reproduced the frozen graph ranker’s selections on all 1,802 questions. Gemini answer accuracy remains unmeasured for this release. [Live replay data](study2/final_holdout-live.json)

<details>
<summary><strong>Replay the frozen comparison</strong></summary>

Use a separate Python 3.12 environment. This command checks the frozen inputs and uses cached scores and weights. Choose a fresh output name to preserve earlier runs.

```bash
python3.12 -m venv .venv-study
source .venv-study/bin/activate
python -m pip install -r requirements-review.txt
python -m experiments.final_review holdout readme_replay
```

Inspect `study2/readme_replay.json` and `study2/readme_replay.rows.gz`. The live graph path has a separate setup. [Holdout protocol](docs/HOLDOUT_REVIEW.md) · [HydraDB and SelfGraph](docs/INTEGRATION.md) · [Historical answer evaluation](docs/BENCHMARK.md)

</details>

## Explore the project

- **Illustrative workflows.** The local [What-if simulator](http://127.0.0.1:8765/?view=what-if) evaluates four facts against a bundled NDA. [Replay a receipt](docs/WHAT_IF.md), [edit a playbook](docs/PLAYBOOK.md) or [compare the Atlas deletion and retention schedules](docs/MATTER_REVIEW.md). These examples rely on reviewed fixture rules.
- **Development.** Start with the [code map](agent.md#code-map). To rebuild the chat interface after editing TypeScript or CSS, run `npm --prefix frontend ci` followed by `npm --prefix frontend run build`. [Publisher components](docs/21ST-PUBLISHER.md) · [Third-party notices](frontend/THIRD-PARTY-NOTICES.txt)
- **Research data.** [ContractNLI](https://stanfordnlp.github.io/contract-nli/) by Koreeda and Manning, dataset by Hitachi America, Ltd., distributed under [CC BY 4.0](data/contract-nli/LICENSE). [Dataset terms](data/contract-nli/TERMS) · [Common Paper Mutual NDA](https://commonpaper.com/standards/mutual-nda/1.0/)
