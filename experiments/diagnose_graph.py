
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

data = json.loads(
    (ROOT / "data/contract-nli/dev.json").read_text()
)

results = json.loads(
    (ROOT / "runs/dev_graph_eval_v1.json").read_text()
)

documents = {
    str(doc["id"]): doc
    for doc in data["documents"]
}

helped = []
hurt = []
unchanged = 0

for row in results:

    doc = documents[str(row["document_id"])]
    key = row["hypothesis_id"]

    annotation = doc["annotation_sets"][0]["annotations"][key]

    gold = set(annotation["spans"])

    if not gold:
        continue

    vector = set(row["retrieved"]["Vector"])
    graph = set(row["retrieved"]["Proviso"])

    vector_recall = len(gold & vector) / len(gold)
    graph_recall = len(gold & graph) / len(gold)

    example = {
        "document": doc["id"],
        "hypothesis": data["labels"][key]["hypothesis"],
        "gold": sorted(gold),
        "added": sorted((graph - vector) & gold),
        "lost": sorted((vector - graph) & gold),
        "vector_recall": vector_recall,
        "graph_recall": graph_recall,
        "paths": row["graph_paths"]
    }

    if graph_recall > vector_recall:
        helped.append(example)

    elif graph_recall < vector_recall:
        hurt.append(example)

    else:
        unchanged += 1


print("===== PROVISO ERROR ANALYSIS =====")
print("Questions improved:", len(helped))
print("Questions worsened:", len(hurt))
print("Questions unchanged:", unchanged)


def show_examples(title, examples):

    print(f"\n===== {title} =====")

    for example in examples[:3]:

        print("\nContract:", example["document"])
        print("Hypothesis:", example["hypothesis"])
        print("Gold evidence:", example["gold"])
        print("Gold spans recovered:", example["added"])
        print("Gold spans lost:", example["lost"])

        print(
            f"Recall: "
            f"{example['vector_recall']:.0%} -> "
            f"{example['graph_recall']:.0%}"
        )

        print("Graph paths:")

        for source, target in example["paths"]:
            print(f"  Span {source} -> Span {target}")


show_examples("WHERE GRAPH HELPED", helped)
show_examples("WHERE GRAPH HURT", hurt)
