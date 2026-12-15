
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

data = json.loads(
    (ROOT / "data/contract-nli/dev.json").read_text()
)

rankings = json.loads(
    (ROOT / "runs/dev_rankings.json").read_text()
)

graph_results = json.loads(
    (ROOT / "runs/dev_graph_eval_v1.json").read_text()
)

documents = {
    str(doc["id"]): doc
    for doc in data["documents"]
}

graph_lookup = {
    (str(row["document_id"]), row["hypothesis_id"]):
        row["graph_paths"]
    for row in graph_results
}

ALPHAS = [0, 0.25, 0.50, 0.75, 0.90, 1.0]
K = 5


def rerank(scores, ranked, paths, alpha):

    adjusted = scores.copy()

    for seed, target in paths:

        boost = alpha * max(
            0, scores[seed] - scores[target]
        )

        adjusted[target] = max(
            adjusted[target],
            scores[target] + boost
        )

    # Stable ranking preserves the original order on ties
    return sorted(
        ranked,
        key=lambda i: adjusted[i],
        reverse=True
    )[:K]


print("===== PROVISO RANKING EXPERIMENT =====")
print("Questions:", len(rankings))
print("Configurations:", len(ALPHAS))

summaries = []

for alpha in ALPHAS:

    recalls = []
    all_found = []
    multi_recalls = []

    improved = 0
    worsened = 0

    for row in rankings:

        doc_id = str(row["document_id"])
        key = row["hypothesis_id"]

        paths = graph_lookup[(doc_id, key)]

        selected = rerank(
            row["scores"],
            row["ranking"],
            paths,
            alpha
        )

        # Gold annotations: evaluation only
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

        if recall > baseline:
            improved += 1
        elif recall < baseline:
            worsened += 1

    summary = {
        "alpha": alpha,
        "recall": sum(recalls) / len(recalls),
        "all_found": sum(all_found) / len(all_found),
        "multi_recall": sum(multi_recalls) / len(multi_recalls),
        "improved": improved,
        "worsened": worsened
    }

    summaries.append(summary)

    print(f"\nAlpha: {alpha:.2f}")
    print(f"  Evidence recall:   {summary['recall']:.2%}")
    print(f"  All evidence:      {summary['all_found']:.2%}")
    print(f"  Multi-span recall: {summary['multi_recall']:.2%}")
    print(f"  Improved:          {improved}")
    print(f"  Worsened:          {worsened}")


best = max(
    summaries,
    key=lambda x: (
        x["recall"],
        x["all_found"],
        -x["alpha"]
    )
)

print("\n===== BEST DEV CONFIGURATION =====")
print(f"Alpha: {best['alpha']:.2f}")
print(f"Evidence recall: {best['recall']:.2%}")
print(f"Multi-span recall: {best['multi_recall']:.2%}")

gain = best["recall"] - summaries[0]["recall"]

print(f"Gain over vector: {gain * 100:+.2f} pp")

output = ROOT / "runs/graph_ranking_sweep.json"

output.write_text(json.dumps({
    "configurations": summaries,
    "best": best
}, indent=2))

print("\nResults saved:", output.name)
