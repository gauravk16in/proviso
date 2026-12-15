# Proviso: Graph evidence on a grouped holdout

**Scope:** Retrieval, not answer accuracy. This is a 106-document (101 near-duplicate groups), 1,802-query holdout within the public ContractNLI training split. Recall averages over the 1,114 evidence-bearing queries; 575 are multi-span. The official test was not used. See `study2/DESIGN.md` for partitioning, labels, controls and tuning cycles and `study2/freeze.json` for frozen configuration and input hashes.

| Comparison | Recall@5: control → graph | Paired 95% gain (percentage points) |
| --- | --- | --- |
| Standard NDA review, matched trained control | 93.69% → 94.34% | +0.17 to +1.21 |
| Generic ranking, matched trained control | 64.73% → 66.30% | +0.37 to +2.84 |
| Generic ranking, four question types withheld from fitting | 60.98% → 64.05% | +1.30 to +4.83 |
| Unsupervised hybrid, adjacent spans vs typed graph links | 61.21% → 62.25% | +0.30 to +1.82 |

Standard review found every gold span on 85.91% → 87.16% of evidence-bearing questions; multi-span recall rose from 89.16% to 90.09%. The graph helped 28 and hurt 12. Pure BGE was 54.93% on the same document holdout; most of the gap to 94.34% comes from task-specific training, not the graph. These results do not establish open-ended legal competence. No LLM generation, paid calls, or new cost/answer-latency measurements were made. Generic ranking remains an experiment; the product does not switch arbitrary free-form questions to the trained standard-question ranker.

## Run

Use Python 3.12. From the extracted project directory:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-review.txt
make eval-holdout
```

This reruns ranking using stored BGE scores and frozen learned weights, not fresh model training. Raw outputs are `study2/final_holdout.json` and `study2/final_holdout.rows.gz`.

For the live standard-review app (Docker running, port 7687 free):

```bash
python tools/fetch_study_model.py
python tools/run_study_db.py proviso_app --review-model model --review-graph
```

Open http://127.0.0.1:8765, select **Common Paper Mutual NDA**, select a **Standard review question**, then **Inspect action**. Source cards and path nodes jump to exact quoted spans. In the native Linux HydraDB browser check, the standard-question flow returned five sources and two paths; editing to a free-form question left the trained mode. Gemini remains off. The Docker wrapper was not separately verified on macOS.

Demo-only launch remains `python -m proviso_app --demo`. For previous study numbers and the earlier live lookup optimization see `docs/RETRIEVAL_STUDY.md`. Do not present those timings as end-to-end latency for this new ranker.

Dataset attribution: [ContractNLI](https://stanfordnlp.github.io/contract-nli/), Koreeda and Manning; dataset by Hitachi America, Ltd., CC BY 4.0. The original license and terms are included in `data/contract-nli/`. This package keeps the upstream train and dev corpus files unchanged and ships derived split and retrieval outputs separately.

Live parity: a fresh native HydraDB instance queried through SelfGraph reproduced the frozen standard-ranker selections and document graph reads on all 1,802 holdout queries. Median lookup plus reranking was 21.96 ms with cached BGE scores, excluding ingestion, embeddings and generation. Per-query timing is in `study2/final_holdout-live.json`.
