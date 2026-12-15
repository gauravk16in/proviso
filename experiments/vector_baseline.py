import json
from pathlib import Path
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent.parent

with open(ROOT / "data/contract-nli/train.json") as f:
    data = json.load(f)

document = data["documents"][0]

spans = [
    document["text"][start:end]
    for start, end in document["spans"]
]

print("===== DOCUMENT =====")
print("Document ID:", document["id"])
print("Total spans:", len(spans))

print("\nLoading embedding model...", flush=True)

model = SentenceTransformer(
    "BAAI/bge-small-en-v1.5",
    device="cpu"
)

print("\nGenerating embeddings...", flush=True)

embeddings = model.encode(
    spans,
    normalize_embeddings=True,
    show_progress_bar=True
)

print("\n===== EMBEDDINGS =====")
print("Total vectors:", embeddings.shape[0])
print("Dimensions:", embeddings.shape[1])
print("Matrix shape:", embeddings.shape)

print("\n===== SAMPLE VECTOR =====")
print(embeddings[0][:5].round(4))

hypothesis = (
    "Receiving Party shall destroy or return some "
    "Confidential Information upon the termination "
    "of Agreement."
)

query_vector = model.encode(
    "Represent this sentence for searching relevant passages: "
    + hypothesis,
    normalize_embeddings=True
)

scores = embeddings @ query_vector

# Rank spans from highest to lowest similarity
ranked_ids = scores.argsort()[::-1]

top_k = 5
retrieved = ranked_ids[:top_k]

print("\n===== HYPOTHESIS =====")
print(hypothesis)

print("\n===== TOP 5 RETRIEVED SPANS =====")

for rank, span_id in enumerate(retrieved, start=1):
    print(f"\n#{rank} | Span {span_id}")
    print(f"Similarity: {scores[span_id]:.4f}")
    print(spans[span_id])
    
# Ground truth: used only for evaluation
gold = {39, 40}

retrieved_ids = set(retrieved.tolist())

found = gold & retrieved_ids
missing = gold - retrieved_ids

recall = len(found) / len(gold)

print("\n===== EVALUATION =====")
print("Gold evidence:", sorted(gold))
print("Retrieved spans:", retrieved.tolist())
print("Found evidence:", sorted(found))
print("Missing evidence:", sorted(missing))
print(f"Evidence recall@5: {recall:.0%}")
print("All evidence found:", gold.issubset(retrieved_ids))

print("\n===== GOLD EVIDENCE RANKS =====")

for span_id in sorted(gold):
    rank = ranked_ids.tolist().index(span_id) + 1

    print(
        f"Span {span_id} | "
        f"Rank: {rank}/{len(spans)} | "
        f"Similarity: {scores[span_id]:.4f}"
    )
# Start with the two highest-ranked vector results
seeds = ranked_ids[:2].tolist()

# Collect their immediate neighbors
neighbors = set()

for seed in seeds:
    for neighbor in [seed - 1, seed + 1]:
        if 0 <= neighbor < len(spans):
            if neighbor not in seeds:
                neighbors.add(neighbor)

# Rank neighboring candidates by similarity
neighbors = sorted(
    neighbors,
    key=lambda i: (-float(scores[i]), i)
)

# Maintain the same top-5 retrieval budget
expanded = (seeds + neighbors)[:5]

# Fill any remaining slots
for span_id in ranked_ids.tolist():
    if len(expanded) == 5:
        break

    if span_id not in expanded:
        expanded.append(span_id)

expanded_recall = len(gold & set(expanded)) / len(gold)

print("\n===== NEIGHBOR EXPANSION =====")
print("Seed spans:", seeds)
print("Retrieved spans:", expanded)
print("Found evidence:", sorted(gold & set(expanded)))
print("Missing evidence:", sorted(gold - set(expanded)))
print(f"Evidence recall@5: {expanded_recall:.0%}")