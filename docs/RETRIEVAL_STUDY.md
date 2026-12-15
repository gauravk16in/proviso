# Live graph retrieval study

The earlier official experiment found almost identical relevant evidence with BGE and one-hop subclause expansion. Vector recall was 51.43%, frozen Proviso recall was 51.45%, and all 80 sampled answer prompts used the same budgeted evidence in both arms. We therefore measured changes to the actual evidence sent downstream before considering generation. [Recovered benchmark record](BENCHMARK.md)

## Run it

Use a fresh extracted directory and Python 3.12. The first command group replays the frozen evidence comparison from included public development data and saved rank scores. It needs neither a model download nor a database.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r proviso_app/requirements.txt numpy
make eval-dev
```

For the real product, install the study dependencies and fetch the verified public BGE model. With Docker running and local port 7687 free:

```sh
python -m pip install -r requirements-study.txt
python tools/fetch_study_model.py
python tools/run_study_db.py proviso_app --study-model model
```

Open http://127.0.0.1:8765. Search the library for **dev:10**, open the contract, and inspect **Some obligations of Agreement may survive termination of Agreement.** Click the parent and child source buttons. To reproduce graph timing and evidence equality for all queries:

```sh
python tools/run_study_db.py experiments.live_study --data data/contract-nli
```

The Docker wrapper starts a uniquely named temporary database and removes it on exit. If 7687 already serves a suitable disposable HydraDB, set PROVISO_DB_TOKEN_FILE to its local token file and directly run `python -m proviso_app --study-model model` or `make eval-live-dev`. The verified run here used the Linux AMD64 graph-node binary and libraries from the pinned image in a temporary directory. We tested the native binary and Bolt protocol. The Docker wrapper itself was not run on this machine. The local profile uses no LLM or cloud service. The separate optional historical Gemini workflow is outside this study. [HydraDB](https://github.com/hydra-db/hydradb) · [SelfGraph 0.3.0](https://pypi.org/project/selfgraph/0.3.0/)

## Protocol

The Stanford archive was pinned to commit eced6528dd3c1d14d73f9a87df8f7bdbc03126f9. We extracted only train/dev JSON and their license and terms. Across all 423 train and 61 dev documents there were zero exact text-hash duplicates between splits. We did not audit near-duplicate templates. We selected the first 80 training documents by ascending SHA-256 of the decimal document ID, iterated there, and froze the candidate before scoring any dev annotations. All 17 hypotheses were evaluated per document. The project had historic development exposure, so this is validation of this iteration, not a previously unseen external corpus. We did not extract or score the official test split. [ContractNLI source and paper](https://stanfordnlp.github.io/contract-nli/) · [Pinned archive](https://raw.githubusercontent.com/stanfordnlp/contract-nli/eced6528dd3c1d14d73f9a87df8f7bdbc03126f9/resources/contract-nli.zip)

All arms rank the same document spans from the same cached quantized BGE-small-en-v1.5 scores, normalized CLS embeddings, CPU inference and original query instruction. Each arm sees the same top 20 candidates and can choose up to five whole spans with 512 formatted BGE WordPieces total, skipping spans that would overflow. This tokenizer differs from the historical Gemini context budget. The graph extractor consumes contract text and offsets only. Retrieval has no access to gold spans. Scoring uses the first annotation set after selection. Mean recall and all-gold rates use evidence-bearing questions. Multi-span recall requires two or more annotated spans. The 17 hypotheses repeat across documents. Error intervals resample documents, retaining their questions, 5,000 times with seed 42. They are conditional on these hypotheses and the corpus. [Public quantized encoder](https://huggingface.co/Xenova/bge-small-en-v1.5/tree/ea104dacec62c0de699686887e3f920caeb4f3e3)

## Training decisions

| Fixed training sample, 1,360 questions (807 with evidence) | Recall | All gold | Multi-span recall | Improved / worsened versus vector |
|---|---:|---:|---:|---:|
| BGE vector | 54.87% | 41.39% | 37.10% | — |
| Adjacent-span control | 54.01% | 41.76% | 37.63% | 50 / 52 |
| Recovered frozen subclause rule, matched budget | 54.87% | 41.39% | 37.09% | 0 / 1 |
| Cycle 1, broad typed links | 54.59% | 42.01% | 37.80% | 26 / 22 |
| Cycle 2, child to parent | 55.31% | 42.38% | 38.50% | 13 / 3 |
| Cycle 3, two children corroborate one parent | 55.39% | 42.38% | 38.16% | 9 / 0 |

Cycle 1 promoted linked targets of three high-ranked seeds. Among changed, evidence-bearing cases, promoted outgoing list items appeared in ten improvements and ten regressions; definition links appeared in five and eight. A child-to-parent edge appeared in 13 improvements and four regressions. Relations can co-occur in one case. Cycle 2 restricted propagation to the parent direction. Cycle 3 required two distinct children in the top ten to identify the same parent. That reduced the number of changed sets from 60 to 28. We chose it on training outcomes and froze its weights, candidate budget and promotion rule. The graph can supply context for elliptical list items, but promoting a generic introduction can also evict a decisive clause. [Freeze record](../study/FREEZE.md)

## Full development validation

| 1,037 questions, 614 with evidence, 341 multi-span | Recall | All gold | Multi-span recall | Changed sets | Improved / worsened |
|---|---:|---:|---:|---:|---:|
| BGE vector | 51.42% | 36.16% | 35.41% | — | — |
| Adjacent-span control | 51.54% | 37.30% | 36.49% | 761 | 48 / 44 |
| Recovered frozen subclause rule, matched budget | 51.70% | 36.48% | 35.31% | 14 | 2 / 1 |
| Broad typed links | 51.99% | 37.46% | 37.02% | 303 | 31 / 20 |
| Child to parent | 51.89% | 37.30% | 36.55% | 39 | 9 / 2 |
| Frozen corroborated parent | 51.85% | 37.13% | 36.47% | 27 | 8 / 1 |

The primary paired recall difference was +0.43 percentage points, interval −0.15 to +1.09. It missed the predeclared promotion threshold. We kept it opt-in and did not pick a different winner from development results. Six of eight improvements came from hypotheses nda-12 and nda-13. On NDA 16, nda-8, promoting the general exception introduction (span 19) displaced the only gold span, the subpoena-notice clause (24). This is a material failure even though mean recall rose. No parameters changed after the development read. Model answer quality, LLM latency and cost were not measured. This result does not justify spending Gemini quota or reopening the official test set. [Validation results](../study/validation.json)

## Reproduction details

The study folder contains all sampled score matrices, per-question span costs, selections, gold span IDs, separate timing samples, split hashes and summaries. To regenerate the training experiments, from the application root:

```sh
python -m experiments.study_retrieval train --data data/contract-nli --run repeat1 --methods vector adjacent frozen typed
python -m experiments.study_retrieval train --data data/contract-nli --run repeat2 --methods vector parent
python -m experiments.study_retrieval train --data data/contract-nli --run repeat3 --methods vector parent siblings
```

To rebuild the score cache in a separate extraction, run `python -m experiments.encode_study train --limit 80 --data data/contract-nli --model model`, then the same command with `dev` and without `--limit 80`. Scores are reproducible within the pinned runtime and batching choices; CPU instructions and quantization can affect ties on other computers. The browser scores a single fresh action, whereas the evaluator encodes the fixed query list in batches. Test the live browser with `python -m pip install playwright`, `python -m playwright install chromium`, then `python tools/run_study_db.py experiments.smoke_live_browser`. Set CHROME_PATH to use an installed Chromium. The separate historical `make eval` needs the archived official test trace and test JSON.

## Live engineering findings

The original application's semantic entity prefix failed the real SDK type check. The corrected prefix begins with legalclause: and includes a versioned document digest plus node ID. SelfGraph now verifies inserted entity and relation sets; HydraDB returns typed edges scoped to that document. On dev:10 the real Chromium interaction returned five sources and a clickable source path. All displayed nodes matched original character offsets. A second unrelated instruction yielded candidate text, cleared the prior result, and produced no authorization. The product makes no unconstrained action classification in this mode.


The primary graph arm was replayed twice on a real local HydraDB v0.5.0 Linux AMD64 binary (image manifest 9d946e9ff1cb…, build commit 58390740c6d7…) with SelfGraph 0.3.0 and Neo4j Python driver 6.4.1. The first run issued ten one-hop neighbor reads per question. All 1,037 selections matched the frozen replay. The next run paired that method with one scoped, typed, current-edge store query using the same ten seed IDs. Execution order alternated by question, with no application adjacency cache. Every source-to-parent edge, ranking, source set and displayed path matched. The batched implementation is enabled for the opt-in mode.

| Local graph lookup and selection, 1,037 queries | Mean | Median | P95 |
|---|---:|---:|---:|
| Separate one-hop reads | 61.23 ms | 51.84 ms | 115.62 ms |
| Batched one-hop read | 5.75 ms | 4.78 ms | 12.21 ms |

These clocks include both selection lists and graph reads, excluding document insertion, BGE encoding, UI and generation. The batched median is 10.84 times faster than the separate-read graph implementation. Vector-only selection from the same cached scores averaged 0.048 ms in the original validation pass. The comparison shows a graph implementation speedup, not a latency win over vector-only search. The paired run spent 33.29 seconds inserting and checking 61 graphs. Both live passes verified each query's selection against the precomputed candidate. Controls other than the primary graph arm were evaluated from local adjacency or span positions. [Paired raw observations](../study/live-paired.json)

For the tested native Linux AMD64 launch, set PROVISO_NATIVE_HYDRA to a directory containing usr/local/bin/graph-node from the pinned image and the matching libgraphblas.so.7 and libcypher-parser.so.8 shared libraries at its root. Use `python tools/run_native_study_db.py proviso_app --study-model model` or `python tools/run_native_study_db.py experiments.live_study --data data/contract-nli`. It starts loopback listeners with a fresh temporary token and storage, disables usage reporting, waits for readiness, runs the requested Python module and stops the database. Use an isolated host with free ports 7687, 7688, 8443, 8444 and 9090.
