# Product review and evidence audit

A reviewer inspecting disclosure sees the permission, the linked override, the written-consent exception and the relevant safeguards. The cards quote the source. Clicking a card highlights the exact source range, including the exception within its parent clause. **Back to review** restores focus to the citation. The app keeps the full evidence list and graph paths below the review. For a free-form query with zero paths, the result is labelled **Candidate sources**.

## Browser verification

- **Illustrative NDA, offline.** Section 2.2 links to §5.1. The written-consent citation highlights just the corresponding words. The view also surfaces §4.1 need to know and §4.2 written undertaking.
- **Common Paper, offline and live.** The offline query surfaced the representative-disclosure exception with its need-to-know language. The standard live query used a fresh native HydraDB instance, SelfGraph 0.3.0 and local BGE. It returned five spans and two paths. Gemini was disabled. The unrelated live free-form query produced similarity-ranked candidates and zero paths.
- **Evaluation.** The app reads the aggregate grouped holdout from the bundled report. It displays evidence recall and complete evidence separately.

## Matched development audit

Run `make eval-clause-pairs` after installing `requirements-review.txt`. Both trained arms use the same cached BGE input scores, candidates, five-span limit and 512 WordPiece budget. The graph arm adds typed graph features. The corpus is the public ContractNLI development split. We manually matched the provision and its qualification in eight examples using the source and the original gold span labels before reading the arm selections. The eight examples include disclosure and retention. They are an exploratory convenience sample. The broader cohort includes every entailed multi-span question in the same three ContractNLI question types. Its existing labels identify relevant spans without assigning legal roles.

| Development measure | Pure BGE | Matched text ranker | Text ranker + graph |
| --- | ---: | ---: | ---: |
| Both clauses in the manually reviewed pair | 0/8 | 8/8 | 7/8 |
| All upstream gold spans in the wider multi-span cohort | 5/61 | 38/61 | 40/61 |

On development NDA 16, graph reranking kept the permission and dropped the requirement for an effective confidentiality obligation. The broader cohort had three graph-only completions and one text-only completion. The pair result does not support promoting graph reranking for every action. Keep text and graph evidence visible and evaluate every material qualifier, including missing conditions, in a larger independently annotated sample. Per-case results are in `study2/clause_pairs_dev.json`. These are separate from the [frozen grouped holdout](HOLDOUT_REVIEW.md).

## Comparable HydraDB projects

- **Elenchos** ranks passages inside publisher and date constraints and lets users inspect the path. On its own news split, complete evidence@10 was 43.0% versus 33.3% for BM25 and 29.4% for vector search with the same publisher/date filter. Its authors explain that the operative edges came from metadata and that simpler keyed joins could retrieve the same candidate sets. The strongest baseline matters more than the gap to plain BGE. [Elenchos repository and benchmark](https://github.com/0xNexuz/elenchos#result)
- **Kaya** links an answer to SEC filing pages and measures whether all required hops are present. Its published results show 35.1% hop-complete recall@6 against 26.4% for metadata-filtered hybrid RAG. Median graph retrieval was 8.77 seconds versus about 19 ms for hybrid retrieval, a consequential cost of the added coverage. Proviso applies clickable provenance and complete-evidence measurement to NDA review. [Kaya repository and benchmark](https://github.com/toufiqfarhan0/kaya)

These projects report different corpora, task definitions and budgets. Their scores cannot rank the projects against each other.
