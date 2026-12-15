import asyncio
import json
import re
import time
import argparse
from pathlib import Path

from selfgraph import SelfGraph, HydraDBStore, Extraction

ROOT = Path(__file__).resolve().parent.parent

token = (ROOT / ".hydradb/auth-token").read_text().strip()

with open(ROOT / "data/contract-nli/dev.json") as f:
    data = json.load(f)

contracts = {
    str(doc["id"]): {
        "text": doc["text"],
        "spans": doc["spans"]
    }
    for doc in data["documents"]
}
class LegalExtractor:

    async def extract(self, document):

        doc_id = str(document.metadata["document_id"])

        contract = contracts[doc_id]

        entities = []
        relations = []

        for i, (start, end) in enumerate(contract["spans"]):

            entities.append({
                "id": f"span:dev-{doc_id}-{i}",
                "type": "Span",
                "name": f"Dev Contract {doc_id} Span {i}",
                "properties": {
                    "document_id": doc_id,
                    "span_id": i,
                    "text": document.text[start:end],
                    "start": start,
                    "end": end
                }
            })

        pattern = re.compile(r"^\([a-zA-Z0-9]+\)\s*")
        parent = None

        for i, entity in enumerate(entities):

            text = entity["properties"]["text"].strip()

            if pattern.match(text):

                if parent is not None:
                    relations.append({
                        "from_entity": entities[parent]["id"],
                        "type": "HAS_LIST_ITEM",
                        "to_entity": entity["id"]
                    })

            elif text.endswith(":"):
                parent = i

            else:
                parent = None

        return Extraction.model_validate({
            "entities": entities,
            "relations": relations
        })
async def main(limit):

    store = HydraDBStore(
        "bolt://127.0.0.1:7687",
        auth=("neo4j", token)
    )

    checkpoint = ROOT / "runs/dev_graph_index_v1.json"
    checkpoint.parent.mkdir(exist_ok=True)

    completed = (
        json.loads(checkpoint.read_text())
        if checkpoint.exists()
        else {}
    )

    selected = list(contracts.items())[:limit]

    print("\n===== PROVISO GRAPH INDEX =====")
    print("Contracts selected:", len(selected))
    print("Previously indexed:", len(completed))

    started = time.perf_counter()

    async with SelfGraph(
        store=store,
        extractor=LegalExtractor()
    ) as graph:

        for i, (doc_id, contract) in enumerate(
            selected, start=1
        ):

            if doc_id in completed:
                print(f"[{i}/{len(selected)}] Contract {doc_id} | Skipped")
                continue

            print(
                f"\n[{i}/{len(selected)}] Indexing contract {doc_id}...",
                flush=True
            )

            start_time = time.perf_counter()

            result = await graph.insert.text(
                contract["text"],
                source_id=f"contractnli-dev-{doc_id}",
                metadata={"document_id": doc_id}
            )

            elapsed = time.perf_counter() - start_time

            if len(result.entities) != len(contract["spans"]):
                raise RuntimeError(
                    f"Unexpected entity count for {doc_id}"
                )

            completed[doc_id] = {
                "entities": len(result.entities),
                "relationships": len(result.relations),
                "seconds": elapsed
            }

            temp = checkpoint.with_suffix(".tmp")
            temp.write_text(json.dumps(completed, indent=2))
            temp.replace(checkpoint)

            print("  Entities:", len(result.entities))
            print("  Relationships:", len(result.relations))
            print(f"  Indexing time: {elapsed:.2f}s")

    print("\n===== INDEX SUMMARY =====")

    print("Indexed contracts:", len(completed))
    print("Total entities:", sum(
        x["entities"] for x in completed.values()
    ))
    print("Total relationships:", sum(
        x["relationships"] for x in completed.values()
    ))

    print(f"Session time: {time.perf_counter() - started:.2f}s")
    print("Checkpoint:", checkpoint)


if __name__ == "__main__":

    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()

    asyncio.run(main(args.limit))