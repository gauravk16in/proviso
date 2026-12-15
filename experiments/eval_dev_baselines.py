import json
from pathlib import Path
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent.parent

with open(ROOT / "data/contract-nli/dev.json") as f:
    data = json.load(f)

documents = data["documents"]
labels = data["labels"]

keys = list(labels)

print("===== PROVISO DEV BENCHMARK =====")
print("Contracts:", len(documents))
print("Hypotheses:", len(keys))
print("Total examples:", len(documents) * len(keys))

print("\nLoading embedding model...", flush=True)

model = SentenceTransformer(
    "BAAI/bge-small-en-v1.5",
    device="cpu"
)

queries = [
    "Represent this sentence for searching relevant passages: "
    + labels[key]["hypothesis"]
    for key in keys
]

query_vectors = model.encode(
    queries,
    normalize_embeddings=True
)

K = 5


def complete_budget(candidates, ranked, total):

    selected = []

    for span_id in candidates + ranked:

        if 0 <= span_id < total:

            if span_id not in selected:
                selected.append(span_id)

        if len(selected) == K:
            break

    return selected


def retrieve_baselines(scores):

    ranked = scores.argsort()[::-1].tolist()
    seeds = ranked[:2]

    # Standard vector retrieval
    vector = ranked[:K]

    # Forward-neighbor retrieval
    forward = complete_budget(
        seeds + [i + 1 for i in seeds],
        ranked,
        len(scores)
    )

    # Similarity-ranked neighbor retrieval
    neighbors = set()

    for seed in seeds:
        for i in [seed - 1, seed + 1]:

            if 0 <= i < len(scores) and i not in seeds:
                neighbors.add(i)

    neighbors = sorted(
        neighbors,
        key=lambda i: (-float(scores[i]), i)
    )

    expanded = complete_budget(
        seeds + neighbors,
        ranked,
        len(scores)
    )

    return ranked, {
        "Vector": vector,
        "Forward": forward,
        "Neighbors": expanded
    }
    
metrics = {
    name: []
    for name in ["Vector", "Forward", "Neighbors"]
}

rankings = []

evaluated = 0
multi_span = 0
no_evidence = 0

print("\n===== EVALUATING CONTRACTS =====", flush=True)

for index, document in enumerate(documents, start=1):

    spans = [
        document["text"][start:end]
        for start, end in document["spans"]
    ]

    embeddings = model.encode(
        spans,
        normalize_embeddings=True,
        show_progress_bar=False
    )

    annotations = document["annotation_sets"][0]["annotations"]

    for q, key in enumerate(keys):

        scores = embeddings @ query_vectors[q]

        ranked, retrieved = retrieve_baselines(scores)

        rankings.append({
            "document_id": document["id"],
            "hypothesis_id": key,
            "ranking": ranked,
            "scores": scores.tolist(),
            "retrieved": retrieved
        })

        # Gold evidence is used ONLY for evaluation
        gold = set(annotations[key]["spans"])

        if not gold:
            no_evidence += 1
            continue

        evaluated += 1

        if len(gold) > 1:
            multi_span += 1

        for name, selected in retrieved.items():

            found = gold & set(selected)

            metrics[name].append({
                "recall": len(found) / len(gold),
                "all_found": gold.issubset(selected),
                "multi_span": len(gold) > 1
            })

    if index % 10 == 0 or index == len(documents):
        print(
            f"Processed {index}/{len(documents)} contracts",
            flush=True
        )
        
print("\n===== BENCHMARK SUMMARY =====")
print("Total questions:", len(rankings))
print("Questions with evidence:", evaluated)
print("Questions without evidence:", no_evidence)
print("Multi-span questions:", multi_span)

print("\n===== RETRIEVAL RESULTS =====")

for name, rows in metrics.items():

    if not rows:
        continue

    recall = sum(r["recall"] for r in rows) / len(rows)

    all_found = sum(
        r["all_found"] for r in rows
    ) / len(rows)

    multi = [r for r in rows if r["multi_span"]]

    multi_recall = (
        sum(r["recall"] for r in multi) / len(multi)
        if multi else 0
    )

    print(f"\n{name}")
    print(f"Evidence recall@5:    {recall:.2%}")
    print(f"All evidence found:  {all_found:.2%}")
    print(f"Multi-span recall:   {multi_recall:.2%}")


output = ROOT / "runs/dev_rankings.json"
output.parent.mkdir(exist_ok=True)

output.write_text(
    json.dumps(rankings, indent=2),
    encoding="utf-8"
)

print("\nRankings saved:", output)
print("\n===== EVALUATION COMPLETE =====")