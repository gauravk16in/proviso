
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
    (ROOT / "runs/dev_graph_index_v2.json").read_text()
)

documents = {
    str(doc["id"]): doc
    for doc in data["documents"]
}

TYPES = [
    "HAS_LIST_ITEM",
    "HAS_SUBCLAUSE",
    "REFERENCES",
    "USES_DEFINITION"
]

ALPHAS = [0.25, 0.50, 0.75, 1.0]

K = 5


# Step 1: Collect graph candidates from HydraDB

async def collect_paths():

    store = HydraDBStore(
        "bolt://127.0.0.1:7687",
        auth=("neo4j", token)
    )

    cache = {}
    results = []

    async with SelfGraph(
        store=store,
        extraction="regex"
    ) as graph:

        for index, row in enumerate(rankings, 1):

            doc_id = str(row["document_id"])
            seeds = row["ranking"][:2]

            paths = set()

            prefix = f"span:v2-dev-{doc_id}-"

            for seed in seeds:

                node_id = prefix + str(seed)

                if node_id not in cache:

                    near = await graph.neighbors(
                        node_id,
                        depth=1,
                        direction="out",
                        types=TYPES,
                        limit=len(row["ranking"])
                    )

                    if near.truncated:
                        raise RuntimeError(
                            f"Incomplete traversal: {node_id}"
                        )

                    edges = set()

                    for relation in near.relations:

                        if relation.from_entity != node_id:
                            continue

                        target = relation.to_entity

                        if not target.startswith(prefix):
                            raise RuntimeError(
                                "Cross-document contamination"
                            )

                        span_id = int(target[len(prefix):])

                        edges.add(
                            (seed, relation.type, span_id)
                        )

                    cache[node_id] = edges

                paths.update(cache[node_id])

            results.append({
                "document_id": doc_id,
                "hypothesis_id": row["hypothesis_id"],
                "paths": sorted(paths)
            })

            if index % 100 == 0 or index == len(rankings):

                print(
                    f"Processed {index}/{len(rankings)} questions",
                    flush=True
                )

    print("Unique database lookups:", len(cache))

    print("Questions with graph paths:", sum(
        bool(row["paths"]) for row in results
    ))

    return results


# Step 2: Graph-aware reranking

def rerank(row, paths, allowed_types, alpha):

    scores = row["scores"]
    adjusted = scores.copy()

    for seed, relation, target in paths:

        if relation not in allowed_types:
            continue

        boost = alpha * max(
            0, scores[seed] - scores[target]
        )

        adjusted[target] = max(
            adjusted[target],
            scores[target] + boost
        )

    return sorted(
        row["ranking"],
        key=lambda i: adjusted[i],
        reverse=True
    )[:K]


# Step 3: Evaluate one configuration

def evaluate(name, allowed_types, alpha, lookup):

    recalls = []
    all_found = []
    multi_recalls = []

    improved = 0
    worsened = 0

    for row in rankings:

        doc_id = str(row["document_id"])
        key = row["hypothesis_id"]

        paths = lookup[(doc_id, key)]

        selected = rerank(
            row, paths, allowed_types, alpha
        )

        # Gold answers are used only for evaluation

        annotation = documents[doc_id][
            "annotation_sets"
        ][0]["annotations"][key]

        gold = set(annotation["spans"])

        if not gold:
            continue

        recall = len(gold & set(selected)) / len(gold)

        baseline = len(
            gold & set(row["ranking"][:K])
        ) / len(gold)

        recalls.append(recall)
        all_found.append(gold.issubset(selected))

        if len(gold) > 1:
            multi_recalls.append(recall)

        improved += recall > baseline
        worsened += recall < baseline

    return {
        "name": name,
        "types": list(allowed_types),
        "alpha": alpha,
        "recall": sum(recalls) / len(recalls),
        "all_found": sum(all_found) / len(all_found),
        "multi_recall": sum(multi_recalls) / len(multi_recalls),
        "improved": improved,
        "worsened": worsened
    }


# Step 4: Run all experiments

async def main():

    missing = set(documents) - set(checkpoint)

    if missing:
        raise RuntimeError(
            f"Index incomplete: {len(missing)} contracts missing"
        )

    print("===== PROVISO V2 EVALUATION =====")
    print("Contracts:", len(documents))
    print("Questions:", len(rankings))

    print("\n===== COLLECTING GRAPH PATHS =====")

    paths = await collect_paths()

    path_file = ROOT / "runs/dev_graph_paths_v2.json"

    path_file.write_text(json.dumps(paths, indent=2))

    lookup = {
        (row["document_id"], row["hypothesis_id"]):
            row["paths"]
        for row in paths
    }

    baseline = evaluate("Vector", [], 0, lookup)

    summaries = [baseline]

    configurations = [
        (relation, [relation])
        for relation in TYPES
    ]

    configurations.append(("ALL", TYPES))

    # Test each relationship independently
    for name, types in configurations:

        for alpha in ALPHAS:

            summary = evaluate(
                name, types, alpha, lookup
            )

            summaries.append(summary)

    print("\n===== RELATIONSHIP ABLATION =====")
    print("Fixed alpha: 0.50\n")

    print(f"{'Method':<20} {'Recall':>9} {'All found':>10} {'Multi':>9}")
    print("-" * 52)

    for s in summaries:

        if s["alpha"] in [0, 0.5]:

            print(
                f"{s['name']:<20} "
                f"{s['recall']:>9.2%} "
                f"{s['all_found']:>10.2%} "
                f"{s['multi_recall']:>9.2%}"
            )

    best = max(
        summaries,
        key=lambda s: (
            s["recall"],
            s["all_found"],
            -s["alpha"]
        )
    )

    print("\n===== BEST DEV CONFIGURATION =====")

    print("Method:", best["name"])
    print("Alpha:", best["alpha"])
    print(f"Evidence recall: {best['recall']:.2%}")
    print(f"All evidence found: {best['all_found']:.2%}")
    print(f"Multi-span recall: {best['multi_recall']:.2%}")

    gain = best["recall"] - baseline["recall"]

    print(f"Gain over vector: {gain * 100:+.2f} pp")

    print("Questions improved:", best["improved"])
    print("Questions worsened:", best["worsened"])

    output = ROOT / "runs/dev_graph_eval_v2.json"

    output.write_text(json.dumps({
        "baseline": baseline,
        "configurations": summaries,
        "best": best
    }, indent=2))

    print("\n===== EVALUATION COMPLETE =====")
    print("Graph paths saved:", path_file.name)
    print("Results saved:", output.name)


if __name__ == "__main__":
    asyncio.run(main())
