
import asyncio
import json
from pathlib import Path

from selfgraph import SelfGraph, HydraDBStore

ROOT = Path(__file__).resolve().parent.parent

token = (ROOT / ".hydradb/auth-token").read_text().strip()

data = json.loads(
    (ROOT / "data/contract-nli/dev.json").read_text()
)

rankings = json.loads(
    (ROOT / "runs/dev_rankings.json").read_text()
)

checkpoint = json.loads(
    (ROOT / "runs/dev_graph_index_v1.json").read_text()
)

documents = {
    str(doc["id"]): doc
    for doc in data["documents"]
}

K = 5


def complete_budget(candidates, ranked):

    selected = []

    for span_id in candidates + ranked:
        if span_id not in selected:
            selected.append(span_id)

        if len(selected) == K:
            break

    return selected


async def main():

    missing = set(documents) - set(checkpoint)

    if missing:
        raise RuntimeError(
            f"Contracts not indexed: {sorted(missing)}"
        )

    store = HydraDBStore(
        "bolt://127.0.0.1:7687",
        auth=("neo4j", token)
    )

    methods = ["Vector", "Forward", "Neighbors", "Proviso"]

    metrics = {name: [] for name in methods}

    # Cache previously retrieved graph neighbors
    cache = {}

    results = []
    changed = 0

    print("===== PROVISO GRAPH BENCHMARK =====")
    print("Contracts:", len(documents))
    print("Questions:", len(rankings))

    print("\n===== RETRIEVING EVIDENCE =====")

    async with SelfGraph(
        store=store,
        extraction="regex"
    ) as graph:

        for index, row in enumerate(rankings, start=1):

            doc_id = str(row["document_id"])
            key = row["hypothesis_id"]

            ranked = row["ranking"]
            scores = row["scores"]
            seeds = ranked[:2]

            candidates = set()
            paths = []

            for seed in seeds:

                node_id = f"span:dev-{doc_id}-{seed}"

                if node_id not in cache:

                    near = await graph.neighbors(
                        node_id,
                        depth=1,
                        direction="out",
                        types=["HAS_LIST_ITEM"]
                    )

                    targets = []

                    for neighbor in near.neighbors:

                        props = neighbor.entity.properties

                        if str(props["document_id"]) != doc_id:
                            raise RuntimeError(
                                "Cross-document contamination"
                            )

                        targets.append(int(props["span_id"]))

                    cache[node_id] = targets

                for target in cache[node_id]:

                    if target not in seeds:
                        candidates.add(target)
                        paths.append([seed, target])

            candidates = sorted(
                candidates,
                key=lambda i: (-scores[i], i)
            )

            graph_results = complete_budget(
                seeds + candidates,
                ranked
            )

            retrieved = {
                **row["retrieved"],
                "Proviso": graph_results
            }

            if set(graph_results) != set(retrieved["Vector"]):
                changed += 1

            results.append({
                "document_id": doc_id,
                "hypothesis_id": key,
                "retrieved": retrieved,
                "graph_paths": [
                    path for path in paths
                    if path[1] in graph_results
                ]
            })

            # Gold evidence is used only for evaluation
            document = documents[doc_id]

            annotation = document[
                "annotation_sets"
            ][0]["annotations"][key]

            gold = set(annotation["spans"])

            if gold:

                for name, selected in retrieved.items():

                    metrics[name].append({
                        "recall": len(
                            gold & set(selected)
                        ) / len(gold),

                        "all_found": gold.issubset(selected),

                        "multi_span": len(gold) > 1
                    })

            if index % 100 == 0 or index == len(rankings):
                print(
                    f"Processed {index}/{len(rankings)} questions",
                    flush=True
                )

    print("\n===== BENCHMARK RESULTS =====")

    for name, rows in metrics.items():

        recall = sum(
            r["recall"] for r in rows
        ) / len(rows)

        all_found = sum(
            r["all_found"] for r in rows
        ) / len(rows)

        multi = [r for r in rows if r["multi_span"]]

        multi_recall = sum(
            r["recall"] for r in multi
        ) / len(multi)

        print(f"\n{name}")
        print(f"Evidence recall@5:    {recall:.2%}")
        print(f"All evidence found:  {all_found:.2%}")
        print(f"Multi-span recall:   {multi_recall:.2%}")

    print("\n===== GRAPH DIAGNOSTICS =====")

    with_edges = sum(
        info["relationships"] > 0
        for info in checkpoint.values()
    )

    print("Contracts with relationships:", with_edges)
    print("Unique graph lookups:", len(cache))
    print("Questions changed by graph:", changed)

    output = ROOT / "runs/dev_graph_eval_v1.json"

    output.write_text(json.dumps(results, indent=2))

    print("\nResults saved:", output)
    print("===== EVALUATION COMPLETE =====")


if __name__ == "__main__":
    asyncio.run(main())
