import asyncio
import json
import re
from pathlib import Path

from selfgraph import SelfGraph, HydraDBStore, Extraction

ROOT = Path(__file__).resolve().parent.parent

token = (ROOT / ".hydradb/auth-token").read_text().strip()

with open(ROOT / "data/contract-nli/train.json") as f:
    data = json.load(f)

contract = data["documents"][0]

class LegalExtractor:

    async def extract(self, document):

        doc_id = contract["id"]

        spans = [
            document.text[start:end]
            for start, end in contract["spans"]
        ]

        entities = []
        relations = []

        for i, span in enumerate(spans):
            start, end = contract["spans"][i]

            entities.append({
                "id": f"span:train-{doc_id}-{i}",
                "type": "Span",
                "name": f"Contract {doc_id} Span {i}",
                "properties": {
                    "document_id": doc_id,
                    "span_id": i,
                    "text": span,
                    "start": start,
                    "end": end
                }
            })

        pattern = re.compile(r"^\([a-zA-Z0-9]+\)\s*")
        parent = None

        for i, span in enumerate(spans):
            text = span.strip()

            if pattern.match(text):

                if parent is not None:
                    relations.append({
                        "from_entity": entities[parent]["id"],
                        "type": "HAS_LIST_ITEM",
                        "to_entity": entities[i]["id"]
                    })

            elif text.endswith(":"):
                parent = i

            else:
                parent = None

        return Extraction.model_validate({
            "entities": entities,
            "relations": relations
        })
        
async def main():

    store = HydraDBStore(
        "bolt://127.0.0.1:7687",
        auth=("neo4j", token)
    )

    async with SelfGraph(
        store=store,
        extractor=LegalExtractor()
    ) as graph:

        print("===== BUILDING LEGAL GRAPH =====", flush=True)

        result = await graph.insert.text(
            contract["text"],
            source_id=f"contractnli-train-{contract['id']}"
        )

        print("Entities returned:", len(result.entities))
        print("Relationships returned:", len(result.relations))

        print("\n===== RELATIONSHIPS =====")

        for r in result.relations:
            print(
                f"{r.from_entity} "
                f"--[{r.type}]--> "
                f"{r.to_entity}"
            )

        print("\n===== GRAPH TRAVERSAL =====")

        near = await graph.neighbors(
            "span:train-34-39",
            depth=1,
            direction="out",
            types=["HAS_LIST_ITEM"]
        )

        print("Starting node: Span 39")

        for neighbor in near.neighbors:
            entity = neighbor.entity

            print(f"\nConnected to: Span {entity.properties['span_id']}")
            print("Distance:", neighbor.distance, "hop")
            print("Evidence:", entity.properties["text"])

        print("\n===== COMPLETE =====")


if __name__ == "__main__":
    asyncio.run(main())