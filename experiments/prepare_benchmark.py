
import asyncio
import argparse
import json
import time

from pathlib import Path
from sentence_transformers import SentenceTransformer
from selfgraph import SelfGraph, HydraDBStore, Extraction

from legal_edges_v2 import extract_edges


ROOT = Path(__file__).resolve().parent.parent

ALPHA = 0.75
RELATION = "HAS_SUBCLAUSE"

TOKEN = (
    ROOT / ".hydradb/auth-token"
).read_text().strip()


def save_json(path, data):

    path.parent.mkdir(exist_ok=True)

    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2))
    temp.replace(path)


class LegalExtractor:

    def __init__(self, contracts, split):

        self.contracts = contracts
        self.split = split

    async def extract(self, document):

        doc_id = str(document.metadata["document_id"])
        contract = self.contracts[doc_id]

        if document.text != contract["text"]:
            raise RuntimeError("Unexpected document chunk")

        spans = [
            document.text[start:end]
            for start, end in contract["spans"]
        ]

        entities = []

        for i, span in enumerate(spans):

            start, end = contract["spans"][i]

            entities.append({
                "id": f"span:v2-{self.split}-{doc_id}-{i}",
                "type": "Span",
                "name": (
                    f"V2 {self.split.title()} "
                    f"Contract {doc_id} Span {i}"
                ),
                "properties": {
                    "document_id": doc_id,
                    "span_id": i,
                    "text": span,
                    "start": start,
                    "end": end,
                    "version": "v2"
                }
            })

        relations = [
            {
                "from_entity": entities[source]["id"],
                "type": relation,
                "to_entity": entities[target]["id"]
            }
            for source, relation, target
            in extract_edges(spans)
        ]

        return Extraction.model_validate({
            "entities": entities,
            "relations": relations
        })


async def main(split):

    data = json.loads(
        (ROOT / f"data/contract-nli/{split}.json").read_text()
    )

    # Keep gold annotations out of retrieval
    contracts = {
        str(doc["id"]): {
            "text": doc["text"],
            "spans": doc["spans"]
        }
        for doc in data["documents"]
    }

    keys = list(data["labels"])

    checkpoint = (
        ROOT / f"runs/{split}_graph_index_v2.json"
    )

    completed = (
        json.loads(checkpoint.read_text())
        if checkpoint.exists()
        else {}
    )

    print("===== BENCHMARK PREPARATION =====")
    print("Split:", split)
    print("Contracts:", len(contracts))
    print("Questions:", len(contracts) * len(keys))

    store = HydraDBStore(
        "bolt://127.0.0.1:7687",
        auth=("neo4j", TOKEN)
    )

    extractor = LegalExtractor(contracts, split)

    async with SelfGraph(
        store=store,
        extractor=extractor
    ) as graph:

        # Phase 1: Index contracts

        print("\n===== INDEXING CONTRACTS =====")

        index_start = time.perf_counter()

        for index, (doc_id, contract) in enumerate(
            contracts.items(), 1
        ):

            if doc_id in completed:
                continue

            result = await graph.insert.text(
                contract["text"],
                source_id=f"contractnli-{split}-v2-{doc_id}",
                metadata={"document_id": doc_id}
            )

            expected_ids = {
                f"span:v2-{split}-{doc_id}-{i}"
                for i in range(len(contract["spans"]))
            }

            actual_ids = {
                entity.id for entity in result.entities
            }

            if expected_ids != actual_ids:
                raise RuntimeError(
                    f"Entity mismatch in contract {doc_id}"
                )

            completed[doc_id] = {
                "entities": len(result.entities),
                "relationships": len(result.relations)
            }

            save_json(checkpoint, completed)

            print(
                f"[{index}/{len(contracts)}] "
                f"Contract {doc_id} | "
                f"{len(result.entities)} nodes | "
                f"{len(result.relations)} edges",
                flush=True
            )

        print(
            f"Index session: "
            f"{time.perf_counter() - index_start:.2f}s"
        )

        # Phase 2: Load embedding model

        print("\n===== LOADING EMBEDDING MODEL =====")

        model = SentenceTransformer(
            "BAAI/bge-small-en-v1.5",
            device="cpu"
        )

        queries = [
            "Represent this sentence for searching "
            "relevant passages: "
            + data["labels"][key]["hypothesis"]
            for key in keys
        ]

        query_vectors = model.encode(
            queries,
            normalize_embeddings=True
        )

        results = []
        changed = 0
        questions_with_paths = 0

        # Phase 3: Retrieve evidence

        print("\n===== RETRIEVING EVIDENCE =====")

        for index, (doc_id, contract) in enumerate(
            contracts.items(), 1
        ):

            spans = [
                contract["text"][start:end]
                for start, end in contract["spans"]
            ]

            embeddings = model.encode(
                spans,
                normalize_embeddings=True,
                show_progress_bar=False
            )

            for q, key in enumerate(keys):

                # Vector baseline

                start = time.perf_counter()

                scores = (
                    embeddings @ query_vectors[q]
                ).tolist()

                ranked = sorted(
                    range(len(scores)),
                    key=lambda i: scores[i],
                    reverse=True
                )

                vector_ms = (
                    time.perf_counter() - start
                ) * 1000

                # Graph retrieval

                start = time.perf_counter()

                seeds = ranked[:2]
                adjusted = scores.copy()
                paths = set()

                prefix = f"span:v2-{split}-{doc_id}-"

                for seed in seeds:

                    node_id = prefix + str(seed)

                    near = await graph.neighbors(
                        node_id,
                        depth=1,
                        direction="out",
                        types=[RELATION],
                        limit=len(spans)
                    )

                    if near.truncated:
                        raise RuntimeError(
                            f"Truncated traversal: {node_id}"
                        )

                    for edge in near.relations:

                        if edge.from_entity != node_id:
                            continue

                        target_id = edge.to_entity

                        if not target_id.startswith(prefix):
                            raise RuntimeError(
                                "Cross-document contamination"
                            )

                        target = int(
                            target_id[len(prefix):]
                        )

                        if not 0 <= target < len(spans):
                            raise RuntimeError(
                                "Invalid target span"
                            )

                        paths.add(
                            (seed, edge.type, target)
                        )

                        boost = ALPHA * max(
                            0, scores[seed] - scores[target]
                        )

                        adjusted[target] = max(
                            adjusted[target],
                            scores[target] + boost
                        )

                graph_ranked = sorted(
                    ranked,
                    key=lambda i: adjusted[i],
                    reverse=True
                )

                graph_ms = (
                    time.perf_counter() - start
                ) * 1000

                if paths:
                    questions_with_paths += 1

                if set(ranked[:5]) != set(graph_ranked[:5]):
                    changed += 1

                results.append({
                    "document_id": doc_id,
                    "hypothesis_id": key,
                    "ranking": ranked,
                    "graph_ranking": graph_ranked,
                    "scores": scores,
                    "graph_paths": sorted(paths),
                    "vector_search_ms": vector_ms,
                    "graph_extra_ms": graph_ms
                })

            print(
                f"[{index}/{len(contracts)}] "
                f"Prepared {len(results)} questions",
                flush=True
            )

        output = ROOT / f"runs/{split}_retrieval.json"

        save_json(output, results)

        # Phase 4: Report preparation statistics

        print("\n===== PREPARATION SUMMARY =====")

        print("Contracts:", len(contracts))

        print("Entities:", sum(
            x["entities"] for x in completed.values()
        ))

        print("Relationships:", sum(
            x["relationships"] for x in completed.values()
        ))

        print("Questions prepared:", len(results))
        print("Questions with graph paths:", questions_with_paths)
        print("Questions changed by graph:", changed)

        print(f"Avg vector search: {sum(
            r['vector_search_ms'] for r in results
        ) / len(results):.3f} ms")

        print(f"Avg additional graph latency: {sum(
            r['graph_extra_ms'] for r in results
        ) / len(results):.3f} ms")

        print("Gold annotations accessed: No")
        print("Results saved:", output)
        print("===== PREPARATION COMPLETE =====")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--split",
        choices=["dev", "test"],
        required=True
    )

    args = parser.parse_args()

    asyncio.run(main(args.split))
