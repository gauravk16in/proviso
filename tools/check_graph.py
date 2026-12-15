"""Check the existing dev graph against the local extractor; read-only, no model calls."""
import argparse
import asyncio
from pathlib import Path
import sys

async def check(root, requested):
    sys.path.insert(0, str(root))
    try:
        from proviso_app import server as s
        from experiments.legal_edges_v2 import extract_edges

        docs, _ = s.dataset()
        for doc in docs.values():
            if requested is not None and doc.id != f"dev:{requested}":
                continue
            if not (expected := set(map(tuple, extract_edges(doc.spans)))):
                continue
            await s.ensure_index(doc)
            seeds = sorted({start for start, _, _ in expected})
            observed = set(await s.graph_paths(doc, seeds, s.TYPES))
            missing, extra = expected - observed, observed - expected
            print(f"{doc.id}: SelfGraph/HydraDB read returned {len(observed)} relation(s); "
                  f"extractor expects {len(expected)}. Missing: {len(missing)}. Extra: {len(extra)}.")
            if missing or extra:
                raise SystemExit(1)
            print("PASS: matching typed local edges and original span IDs. "
                  "This does not verify embeddings, Gemini or the full answer path.")
            return
        print("No eligible development document with typed extractor edges.")
    except Exception as exc:
        print(f"Graph smoke stopped ({type(exc).__name__}). "
              "Check the project path, dev data/index, SelfGraph SDK and local HydraDB service.")
    raise SystemExit(1)

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("--doc", type=int, help="Existing indexed development ContractNLI document ID")
    a = p.parse_args()
    asyncio.run(check(a.root.resolve(), a.doc))
