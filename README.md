# Proviso Decision Desk

## Chat release candidate

[Proviso Chat 1.15](docs/CHAT_RELEASE.md) puts attachments, version selection, amendments,
policy, evidence and reviews in one conversation. The guide lists supported workflows,
staging configuration, live-release blockers, and the test register.

## Supervised pilot

For the signed-in local workspace, provision named accounts and start with
`python -m proviso_app --pilot`. The [pilot guide](docs/PILOT.md) includes exact
commands, the reviewer walkthrough, and document-deletion behavior. See the
[pilot retrieval results](evaluation/README.md) and [public release preparation](docs/PUBLIC_RELEASE.md).

## Ask fixture checks

See [the Ask test register](verification/ask-qa/Proviso-Ask-QA-1.13.md) for the
four fictional documents, T01–T15 findings, and replay steps. These checks cover
the local pilot build and the illustrative Ask interface.

## Review findings and export a report

Run an uploaded NDA or amendment question, then choose **Review findings** below
the answer. Select the summary or a finding, enter a confirmation, correction,
or rejection, and optionally select the result citations for that decision.
Proviso keeps the original finding and records each saved decision with its
time and revision. Return to it from **Saved reviews** in the same private matter.

Choose **Export report** under the answer to download a printable HTML file.
It includes the question, document revisions, original findings, current and
earlier decisions, and exact source excerpts. The excerpts are readable offline.
**Open exact source in Proviso** opens the cited revision and passage while the
local app is running and the browser profile has access to that matter. The
report contains the quoted contract text and reviewer notes.

Run `make smoke-review-reports` to exercise review, reopen, export, and source
navigation in Chromium.

## Compare an NDA with an amendment

Upload the NDA and amendment as separate documents in the same **Private matters**
workspace. Open the NDA revision and select **Ask about this revision**. Choose
**Compare amendment**, select the amendment revision, and optionally enter a review
date. Then ask your question in the existing composer.

The review links explicit replacements, additions, and deletions to numbered
sections of the selected NDA. It cites the old and new wording and any effective-date
passage used to assess timing. Ask flags missing or duplicate targets, ambiguous
changes, and effective dates contingent on conditions such as signature.

A comparison uses one NDA revision and one amendment revision. Choosing a different
pair or date starts a new thread. Follow a citation to open the exact extracted
passage from its document and PDF page. The comparison uses the text on this
machine and leaves applicability open when the evidence is incomplete.

Run `make smoke-amendment-ask` for the desktop and mobile comparison walkthrough.

## Ask about an uploaded NDA

Launch `python -m proviso_app --demo`, then open **Workspace menu → Private matters**.
Create a matter and upload a text-based PDF, UTF-8 TXT, or Markdown document.
Open a passage to highlight its exact wording. PDF passages show their original page
number. The browser address can reopen the cited revision and passage after a reload.
Choose **New revision** under **Save as** to attach updated bytes to an existing document.
Use **Download original** to retrieve the file for the revision on screen.

Select **Ask about this revision** to open that file in the existing Proviso chat.
You can also choose a private revision in Ask’s matter selector. Ask retrieves
governing wording and related conditions, exceptions and definitions from the
selected revision. Numbered citations reopen the exact extracted passage and
identify the version and PDF page. Try asking when an NDA permits disclosure,
which information is excluded, whether confidentiality survives termination,
what use is permitted, or what must be returned or destroyed. Questions can
also name a numbered clause.

This is a local, extractive review using text matching and clause relationships.
It shows passages and flags unresolved references or missing coverage.
It does not infer whether you meet a condition or determine whether the
agreement is enforceable. It does not send uploads or questions to a model.

The preview is loopback-only. A persistent cookie in the current browser profile
controls access. Clearing that cookie removes the browser's access to its matters.
The originals and extracted text are stored on the machine in
`workspace/private-matters/matters.sqlite3`. Set `PROVISO_MATTERS_DB` for an isolated run.
Scanned PDFs need OCR before upload. The bundled illustrative matters are also available in Ask.

Run `make test`, `make smoke-private-matters` and `make smoke-uploaded-ask` to verify the workflow.
The browser checks use Playwright and Chromium. Set `CHROME_PATH` to use a local Chromium executable.

To replay the public Common Paper PDF check, download the
[combined cover page and standard terms](https://commonpaper.com/wp-content/uploads/2021/12/Mutual-NDA-public-2page.pdf)
and run `python -m experiments.smoke_uploaded_ask --common-paper-pdf /path/to/file.pdf`.
The contractor question should return the full Section 2 evidence, with a single
citation that highlights all cited lines on the same page.


Describe a planned disclosure. Read the provision, the language that qualifies it, and its safeguards. Each citation opens the exact wording in the contract pane. **Back to review** returns to the citation you opened. The app includes an illustrative NDA and an unsigned public standard. [Common Paper Mutual NDA](https://github.com/CommonPaper/Mutual-NDA/blob/main/Mutual-NDA.md)

## Start with Proviso Ask

Run `python -m proviso_app --demo` and open [Proviso Ask](http://127.0.0.1:8765/). Choose an illustrative matter, use a starter question, and open any numbered citation in the exact source reader. Ask mounts the original DHxWhy cited-chat component. [Publisher provenance](docs/21ST-PUBLISHER.md) The Atlas example starts with stated fictional dates and scope facts. Change them under **Consequences and facts**, or choose **Start from unknown facts** under **Selected documents** in the workspace menu. The full app is available through [Review workspace](http://127.0.0.1:8765/?view=review). [Supported questions, live graph preparation and reproducible checks](docs/ASK.md)

## Try What-if

Start the offline demo below and open [What-if](http://127.0.0.1:8765/?view=what-if). The simulator uses the bundled **illustrative consultant NDA**. Set each circumstance to **True**, **False**, or **Unknown**. Change prior written consent while source code is included to see how §5.1 changes the outcome. Open a citation to highlight the exact contract wording.

**Export receipt** saves the facts, assumptions, source versions and outcome as JSON. **Replay receipt** rechecks the same result against the current release and source, including the exact citations. Try [the bundled example receipt](examples/illustrative-disclosure.receipt.json). [Rule scope, live launch, and verification](docs/WHAT_IF.md)

## Edit the NDA playbook

Under **Team policy** in What-if, choose **Edit playbook** to set a requirement, fallback, or escalation. The contract findings and team guidance appear in separate panels. New receipts pin the saved playbook revision and the earlier contract-only receipts still replay. [Playbook setup and verification](docs/PLAYBOOK.md)

## Review an illustrative matter

Start the offline demo and open [Matter review](http://127.0.0.1:8765/?view=matter). Compare two NDA revisions, keep optional local notes on exact citations, and check whether selected Project Atlas schedules impose incompatible deletion and retention requirements. The fixture matters have reviewed clause mappings and limited, explicit decision rules. [Setup, walkthrough, and verification](docs/MATTER_REVIEW.md)

## Start the offline demo

From the extracted folder, use Python 3.11 or 3.12:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r proviso_app/requirements.txt
python -m proviso_app --demo
```

Open http://127.0.0.1:8765 for Ask, or choose **Review workspace** from the workspace menu for Clause Review. Dependency installation needs internet. The Decision Desk demo itself runs on loopback using lexical overlap and an in-memory graph constructed from the selected document. Use the Workbench for review and the Evaluation tab for the grouped holdout.

## Ninety-second walkthrough

1. On the illustrative NDA, choose **Inspect action**. Read §2.2, the §5.1 override and the prior written consent wording under **Clauses to review**. Select its citation to highlight the exact words, then **Back to review**. Section 4 contains the need-to-know and written undertaking safeguards.
2. Open **Follow the evidence** and choose a source in the **qualified by override** path. The illustrative scenario leaves consent unestablished.
3. Select **Common Paper Mutual NDA v1.0**, enter “Disclose confidential information to employees and contractors” and inspect. Open the representative-disclosure exception. Read its need-to-know criteria and protections for representatives. The standard terms incorporate a cover page. [Version and attribution](https://commonpaper.com/standards/mutual-nda/1.0/)
4. In offline mode enter “Authorize lunar teleportation.” The app clears prior evidence and reports no matching terms. A live free-form lookup can return similarity-ranked candidates with zero paths. Verify applicability and the facts of the proposed action.

## Live graph

For a fresh local Docker volume and token in this isolated folder follow the container commands in [Integration](docs/INTEGRATION.md). Install the original project's tested SelfGraph and sentence-transformers versions in an isolated environment, or use its existing environment to launch this extracted copy. The graph client reads .hydradb/auth-token here, and uses Bolt on localhost:7687. Inspecting writes document-specific entities and relations, so use a disposable graph. Check readiness, SDK import and availability of BAAI/bge-small-en-v1.5 weights. Launch with `python -m proviso_app`. A successful inspection should say **Live HydraDB via SelfGraph**. Missing services fail explicitly. Exact historical package and image pins were unavailable. [SelfGraph](https://github.com/hydra-db/selfgraph) · [HydraDB](https://github.com/hydra-db/hydradb)

## Verification and evaluation

Install optional test dependencies with `python -m pip install pytest httpx playwright`; then `python -m playwright install chromium`, `make test`, and `make smoke-product`. Set CHROME_PATH to a compatible local Chromium executable if needed. The browser walkthrough starts a loopback server and exercises both NDAs, exact source highlights, citation return, abstention and the Evaluation tab.

`make eval` runs the recovered offline official scorer. Supply data/contract-nli/test.json and runs/test_retrieval.json from the same frozen run. Supply the archived answer cache and manifest for paired answer accuracy, cost estimates and generation latency. No historic inputs are bundled. The wrapper uses a temporary staging directory. See [benchmark protocol and historical results](docs/BENCHMARK.md). For the updated architecture place Stanford dev.json in data/contract-nli/, configure the isolated live graph and run `make eval-product` (five dev documents). Use a fresh folder for each run. [Stanford ContractNLI](https://stanfordnlp.github.io/contract-nli/)

Read [technical review](docs/REVIEW.md), [pilot plan](docs/GO_TO_MARKET.md), and [submission draft](docs/SUBMISSION.md). PROVISO_DECISION_README.md records the incoming upgrade's architecture and original verification. Follow this README for the isolated release.

## Measured retrieval

On a grouped ContractNLI training-partition holdout of 106 NDAs and 1,802 queries, evidence recall@5 rose from **93.6852%** with a matched text ranker to **94.3449%** with typed graph features. The paired 95% gain interval was **+0.168 to +1.208 percentage points**. These results measure retrieval. The official-test answer sample is a separate historical study. [Reproduction and scope](docs/HOLDOUT_REVIEW.md)

The development rule-and-qualification audit scored **8/8** for the matched text ranker and **7/8** with graph features. On the broader development slice, all-gold retrieval moved from **38/61** to **40/61**. Run `make eval-clause-pairs`. [Technical notes and comparable builds](docs/PRODUCT_REVIEW.md)
