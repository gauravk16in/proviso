import asyncio
import json
from pathlib import Path

from sentence_transformers import SentenceTransformer
from selfgraph import SelfGraph, HydraDBStore

ROOT = Path(__file__).resolve().parent.parent

token = (ROOT / ".hydradb/auth-token").read_text().strip()

with open(ROOT / "data/contract-nli/train.json") as f:
    data = json.load(f)

document = data["documents"][0]

spans = [
    document["text"][start:end]
    for start, end in document["spans"]
]

hypothesis = (
    "Receiving Party shall destroy or return some "
    "Confidential Information upon the termination "
    "of Agreement."
)

print("===== PROVISO HYBRID RETRIEVAL =====")
print("Document:", document["id"])

model = SentenceTransformer(
    "BAAI/bge-small-en-v1.5",
    device="cpu"
)

embeddings = model.encode(
    spans,
    normalize_embeddings=True
)

query = model.encode(
    "Represent this sentence for searching relevant passages: "
    + hypothesis,
    normalize_embeddings=True
)

scores = embeddings @ query
ranked = scores.argsort()[::-1].tolist()

seeds = ranked[:2]
vector_results = ranked[:5]

print("\nVector seeds:", seeds)

async def retrieve_graph():

    store = HydraDBStore(
        "bolt://127.0.0.1:7687",
        auth=("neo4j", token)
    )

    candidates = set()
    paths = {}

    async with SelfGraph(
        store=store,
        extraction="regex"
    ) as graph:

        print("\n===== GRAPH TRAVERSAL =====")

        for seed in seeds:

            node_id = (
                f"span:train-{document['id']}-{seed}"
            )

            result = await graph.neighbors(
                node_id,
                depth=1,
                direction="out",
                types=["HAS_LIST_ITEM"]
            )

            for neighbor in result.neighbors:

                span_id = int(
                    neighbor.entity.properties["span_id"]
                )

                if span_id not in seeds:
                    candidates.add(span_id)
                    paths.setdefault(span_id, []).append(seed)

                    print(
                        f"Span {seed} "
                        f"--[HAS_LIST_ITEM]--> "
                        f"Span {span_id}"
                    )

    candidates = sorted(
        candidates,
        key=lambda i: (-float(scores[i]), i)
    )

    return candidates, paths


def complete_budget(candidates, k=5):

    selected = []

    for span_id in candidates + ranked:

        if 0 <= span_id < len(spans):

            if span_id not in selected:
                selected.append(span_id)

        if len(selected) == k:
            break

    return selected


graph_candidates, paths = asyncio.run(retrieve_graph())

graph_results = complete_budget(
    seeds + graph_candidates
)

forward_results = complete_budget(
    seeds + [seed + 1 for seed in seeds]
)

# Gold annotations are accessed only for evaluation
gold = {39, 40}


def evaluate(name, retrieved):

    found = gold & set(retrieved)
    missing = gold - set(retrieved)

    print(f"\n===== {name} =====")
    print("Retrieved:", retrieved)
    print("Found:", sorted(found))
    print("Missing:", sorted(missing))
    print(f"Evidence recall: {len(found) / len(gold):.0%}")
    print("All evidence found:", gold.issubset(retrieved))


evaluate("VECTOR RETRIEVAL", vector_results)
evaluate("FORWARD NEIGHBOR", forward_results)
evaluate("PROVISO GRAPH RETRIEVAL", graph_results)

print("\n===== RETRIEVED GRAPH PATHS =====")

for span_id in graph_results:
    for source in paths.get(span_id, []):
        print(f"Span {source} --[HAS_LIST_ITEM]--> Span {span_id}")