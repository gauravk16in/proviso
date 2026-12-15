
import asyncio
import logging
from pathlib import Path
from selfgraph import SelfGraph, HydraDBStore

logging.basicConfig(level=logging.INFO)

# Locate project root and read authentication token
ROOT = Path(__file__).resolve().parent.parent
token = (ROOT / ".hydradb/auth-token").read_text().strip()


async def main():

    print("[1] Initializing HydraDB store...", flush=True)

    store = HydraDBStore(
        "bolt://127.0.0.1:7687",
        auth=("neo4j", token)
    )

    print("[2] Initializing SelfGraph...", flush=True)

    async with SelfGraph(
        store=store,
        extraction="regex"
    ) as graph:

        print("[3] Connected successfully!", flush=True)

        text = """
        Section 4 prohibits disclosure except as stated in Section 9.
        Section 9 permits disclosure when required by law.
        """

        print("[4] Extracting knowledge graph...", flush=True)

        result = await graph.insert.text(
            text,
            source_id="demo-nda-001"
        )

        print("[5] Extraction complete!", flush=True)

        
        print("\n--- ENTITIES ---")
        for entity in result.entities:
            print(entity.name, "| Type:", entity.type)
        
        print("\n--- RELATIONSHIPS ---")
        for relation in result.relations:
            print(
        relation.from_entity,
        "--[" + relation.type + "]-->",
        relation.to_entity
                )
        

        print("\n--- WARNINGS ---")
        print(result.warnings)

        print("\n--- SUMMARY ---")
        print("Total entities:", len(result.entities))
        print("Total relationships:", len(result.relations))

    print("\n[6] Finished successfully!")


if __name__ == "__main__":
    asyncio.run(main())
