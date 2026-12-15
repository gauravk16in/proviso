# Benchmark report

The original official-test answer sample tied at 77.50% across all three arms. This report records the original terminal runs. The later grouped training-partition holdout has a separate protocol and results. [Grouped holdout](HOLDOUT_REVIEW.md) The package can replay the measurements from the original frozen retrieval trace and, for answer metrics, the original SQLite checkpoint. These numbers are not produced by the synthetic UI demo.

## Official test retrieval

[Stanford ContractNLI](https://stanfordnlp.github.io/contract-nli/), Koreeda and Manning ([Findings of EMNLP 2021](https://aclanthology.org/2021.findings-emnlp.164/)): 123 test NDAs × 17 hypotheses = 2,091 document–hypothesis pairs. No Gemini calls in retrieval.

| Method | Evidence recall@5 | All gold spans found@5 | Multi-span recall@5 |
|---|---:|---:|---:|
| Vector | 51.43% | 35.27% | 36.62% |
| Forward-neighbor control | 48.46% | 34.01% | 35.52% |
| Adjacent-neighbors control | 46.08% | 33.59% | 33.99% |
| Proviso | 51.45% | 35.44% | 36.65% |

Recall is the mean fraction of gold spans retrieved per question. The first two metrics use the 1,188 evidence-bearing questions and first annotation set, excluding 903 without annotated evidence. Multi-span recall uses only evidence-bearing questions with more than one gold span. The graph changed 38 top-five sets; recall improved on two questions and worsened on one. Search-only means were 0.045 ms vector and 8.196 ms Proviso including graph traversal and reranking. These exclude embedding, prompting and inference.

## Paired answer sample

80 random official test questions (seed 42). All arms used Gemini 3.5 Flash-Lite and the same instructions and temperature. Retrieval arms used up to five spans and a 512-token evidence cap, in document order. The full-context arm was not capped.

| Metric | Vector RAG | Proviso | Full context |
|---|---:|---:|---:|
| Label accuracy | 77.50% (62/80) | 77.50% (62/80) | 77.50% (62/80) |
| Gold evidence recall in input | 57.74% | 57.74% | 100% |
| Gold evidence recall in citations | 54.30% | 54.30% | 70.68% |
| Citations restricted to supplied IDs | 100% | 100% | 100% |
| Mean input tokens | 361.2 | 361.2 | 3,063.4 |
| Generation API latency, mean / median | 2.76 / 1.33 s | 2.76 / 1.33 s | 3.27 / 1.50 s |
| Estimated uncached inference cost per question | USD 0.000257 | USD 0.000257 | USD 0.001087 |

Vector and Proviso had identical budgeted evidence on all 80 questions and shared cached completions for identical prompts. Both retrieval methods used 88.2% fewer input tokens and about 76.4% lower estimated inference cost than full context. Full context returned more gold citations. Valid IDs do not imply correct explanations or complete evidence, and an empty citation list can pass ID validation. Cost uses USD 0.30/M input and USD 2.50/M output including thinking, not the actual free-tier bill. Latency measures successful generation only; excludes encoding, token counting, failed attempts, retry and pacing. Cache hits retain original API times. Neither is end-to-end cost or latency.

## 38-question graph diagnostic

Defined by changes in top-five **sets**, without reading gold labels. A change in the uncapped top five is not necessarily a change in the budgeted prompt. No completed diagnostic was established. When available, report paired coverage, changed budgeted sets, graph-only and vector-only correct counts, and citation recall. Do not mix this diagnostic into the random sample or tune on it.

## Graph integration

The original local code passed contract text and a deterministic legal span/edge extractor to SelfGraph and used its HydraDB store over Bolt. Historical test preparation logged 10,061 entities, 3,255 relationships and graph paths on 68/2,091 questions. The frozen graph arm starts from BGE-small-en-v1.5 vector rankings and expands the top two seeds one hop via `HAS_SUBCLAUSE` (alpha 0.75). It rejects truncated traversals and out-of-document targets. The workspace's Explore setting and synthetic UI fixture are not this benchmark. A fresh live HydraDB/SelfGraph run against the original volume was not possible in the handoff environment.

## Re-run modes

1. **Saved scoring:** Run `make -f /path/to/overlay/Makefile.proviso eval` in your original checkout. Needs `data/contract-nli/test.json` and `runs/test_retrieval.json`. With `runs/test_answer_cache.sqlite3`, rebuilds answer aggregates from a read-only snapshot. `eval-saved` requires all 80 questions, paired across all three arms. The original evaluator validates its manifest if present and writes only into a disposable copy; new aggregate reports go to `runs/proviso_eval_*/`.
2. **From documents:** In a separate checkout with the original dependencies, verified matching graph/index or fresh isolated HydraDB storage, and BGE weights, run `python -u experiments/prepare_benchmark.py --split test`. Then run the offline target on that trace. Original snapshots and fresh runs must not share a manifest or cache.
3. **Live answers:** Only after verifying a private replacement key and remaining free quota, run `make -f /path/to/overlay/Makefile.proviso eval-diagnostic-live LIVE=1 FREE_TIER_CONFIRMED=1 MAX_CALLS=20`. The cap is an example and counts token-count requests and retries. The wrapper cannot itself prove quota. Never run concurrently with another benchmark process. `eval-sample-live` targets the 80-question sample. Keep live runs disabled if quota is unknown.

**Next test:** Use a new held-out corpus with material rule/exception relationships to compare matched evidence budgets and measure whether reviewers verify an answer more efficiently without missing conditions. Do not optimize against the official test output.
