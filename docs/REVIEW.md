# Earlier offline release review

For subsequent live execution, the corrected SelfGraph entity identifiers, and held-out development results, see [Retrieval study](RETRIEVAL_STUDY.md). This page records the earlier release.

The original live inspection returned HTTP 503 because SelfGraph was absent. The release retains this explicit failure and adds an opt-in offline Decision Desk. Both modes extract text and offsets deterministically and share two-hop traversal, ranking propagation and selection limits (15 neighbor lookups, eight complete spans, 6,500 formatted characters). Live mode uses BGE embeddings and SelfGraph's insert and neighbors APIs against HydraDB. Demo mode reads the extractor's adjacency list and ranks lexical overlap. Node count and path count indicate what was inspected, not coverage of contractual requirements.

The headless Chromium test used the real page, JavaScript and FastAPI server. For the source-code scenario it found eight source spans and 15 paths, including §2.2 to §5.1. For the Common Paper representative-disclosure scenario it found eight source spans and one path and located the need-to-know wording. Every returned node matched its exact source slice and every displayed path/source button focused a row containing that text. An unsupported instruction cleared prior evidence. The eleven original tests passed with simulated services. These are functional checks, not accuracy measurements.

The browser renders evidence as text and binds the server to loopback. Uploaded documents persist under workspace/contracts. Inspection never calls Gemini. Demo startup rejects --gemini. Optional live assessment validates returned quotes against selected evidence. Exact quotations cannot validate the relevance of selected text, a complete statement of conditions, or legal correctness. Use public samples for demonstrations.

Unverified here: live Bolt persistence/traversal, BGE model rankings, Gemini response quality, official scoring on archived inputs, and an executed NDA with a populated cover page. The computer lacked Docker, its socket, the original persistent store, model environment and benchmark snapshots. No new test data labels were consulted. No new paid cost, official accuracy, or speed advantage is claimed. For historical scope and sources see BENCHMARK.md.

Public sample bytes retain Common Paper attribution and CC BY 4.0 notice. SHA-256: 51accb97035821280371ff3088871e3866927ef0ce60e64ed5244883f11b6cfe.
