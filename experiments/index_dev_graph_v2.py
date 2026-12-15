
import asyncio
import json
import time
import argparse
from pathlib import Path
from collections import Counter

from selfgraph import SelfGraph, HydraDBStore, Extraction
from legal_edges_v2 import extract_edges


ROOT = Path(__file__).resolve().parent.parent

token = (ROOT / ".hydradb/auth-token").read_text().strip()

data = json.loads(
    (ROOT / "data/contract-nli/dev.json").read_text()
)

contracts = {
    str(doc["id"]): {
        "text": doc["text"],
        "spans": doc["spans"]
    }
    for doc in data["documents"]
}


class LegalExtractorV2:

    async def extract(self, document):

        doc_id = str(document.metadata["document_id"])

        contract = contracts[doc_id]

        entities = []

        spans = [
            document.text[start:end]
            for start, end in contract["spans"]
        ]

        for i, span in enumerate(spans):

            start, end = contract["spans"][i]

            entities.append({
                "id": f"span:v2-dev-{doc_id}-{i}",
                "type": "Span",
                "name": f"V2 Dev Contract {doc_id} Span {i}",
                "properties": {
                    "document_id": doc_id,
                    "span_id": i,
                    "text": span,
                    "start": start,
                    "end": end,
                    "version": "v2"
                }
            })

        relations = []

        for source, relation, target in extract_edges(spans):

            relations.append({
                "from_entity": entities[source]["id"],
                "type": relation,
                "to_entity": entities[target]["id"]
            })

        return Extraction.model_validate({
            "entities": entities,
            "relations": relations
        })


async def main(limit):

    store = HydraDBStore(
        "bolt://127.0.0.1:7687",
        auth=("neo4j", token)
    )

    checkpoint = ROOT / "runs/dev_graph_index_v2.json"

    checkpoint.parent.mkdir(exist_ok=True)

    completed = (
        json.loads(checkpoint.read_text())
        if checkpoint.exists()
        else {}
    )

    selected = list(contracts.items())[:limit]

    started = time.perf_counter()

    print("===== PROVISO V2 INDEX =====")
    print("Contracts selected:", len(selected))

    async with SelfGraph(
        store=store,
        extractor=LegalExtractorV2()
    ) as graph:

        for i, (doc_id, contract) in enumerate(selected, 1):

            if doc_id in completed:

                print(f"[{i}/{len(selected)}] Contract {doc_id} | Skipped")

                continue

            start = time.perf_counter()

            result = await graph.insert.text(
                contract["text"],
                source_id=f"contractnli-dev-v2-{doc_id}",
                metadata={"document_id": doc_id}
            )

            expected_ids = {
                f"span:v2-dev-{doc_id}-{j}"
                for j in range(len(contract["spans"]))
            }

            actual_ids = {
                entity.id for entity in result.entities
            }

            if expected_ids != actual_ids:
                raise RuntimeError(
                    f"Unexpected entity IDs in contract {doc_id}"
                )

            counts = Counter(
                r.type for r in result.relations
            )

            elapsed = time.perf_counter() - start

            completed[doc_id] = {
                "entities": len(result.entities),
                "relationships": len(result.relations),
                "types": dict(counts),
                "seconds": elapsed
            }

            temp = checkpoint.with_suffix(".tmp")
            temp.write_text(json.dumps(completed, indent=2))
            temp.replace(checkpoint)

            print(f"\n[{i}/{len(selected)}] Contract {doc_id}")

            print("  Entities:", len(result.entities))
            print("  Relationships:", len(result.relations))

            for relation, count in sorted(counts.items()):
                print(f"    {relation:<20} {count}")

            print(f"  Time: {elapsed:.2f}s", flush=True)

    totals = Counter()

    for info in completed.values():
        totals.update(info["types"])

    print("\n===== V2 GRAPH SUMMARY =====")

    print("Indexed contracts:", len(completed))

    print("Entities:", sum(
        x["entities"] for x in completed.values()
    ))

    print("Relationships:", sum(totals.values()))

    print("Contracts with edges:", sum(
        x["relationships"] > 0
        for x in completed.values()
    ))

    print("\n===== RELATIONSHIP BREAKDOWN =====")

    for relation, count in sorted(totals.items()):
        print(f"{relation:<20} {count}")

    print(f"\nSession time: {time.perf_counter() - started:.2f}s")
    print("Checkpoint:", checkpoint.name)


if __name__ == "__main__":

    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=3)

    args = parser.parse_args()

    asyncio.run(main(args.limit))
