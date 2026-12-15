"""Replay fixed rankings with actual SelfGraph writes and per-query Bolt traversal."""
import argparse
import asyncio
import gzip
import hashlib
import json
from pathlib import Path
from time import perf_counter

from selfgraph import SelfGraph
from proviso_app import decision, semantic, server
from proviso_app.validated_retrieval import compare


async def main():
    p=argparse.ArgumentParser()
    p.add_argument('--data',required=True,type=Path)
    p.add_argument('--limit',type=int,default=0)
    args=p.parse_args()
    raw=(args.data/'dev.json').read_bytes()
    cache=json.load(gzip.open('study/dev-scores.json.gz','rt'))
    assert hashlib.sha256(raw).hexdigest()==cache['sha256']
    docs={d['id']:d for d in json.loads(raw)['documents']}
    expected={(r['doc'],r['hypothesis']):r['selected'] for r in json.load(gzip.open('study/validation.rows.gz','rt'))}
    output=[]
    try:
        for rec in cache['records'][:args.limit or None]:
            d=docs[rec['id']]
            doc=server.Document('dev:'+str(d['id']),d['file_name'],d['text'],tuple(map(tuple,d['spans'])),'ContractNLI dev')
            nodes,edges=semantic.build_graph(doc)
            t=perf_counter()
            await decision.ensure_semantic_index(doc,nodes,edges)
            index_s=perf_counter()-t
            async with SelfGraph(store=server.graph_store(),extraction='regex') as graph:
                for key,scores in zip(cache['labels'],rec['scores'],strict=True):
                    results={}
                    timings={}
                    order=(False,True) if len(output)%2==0 else (True,False)
                    for batched in order:
                        t=perf_counter()
                        results[batched]=await compare(graph,doc,nodes,scores,rec['costs'],batched=batched)
                        timings[batched]=(perf_counter()-t)*1000
                    if results[False]!=results[True]:
                        raise RuntimeError("Batched traversal changed edges, selections, or paths")
                    v,g,seeds,paths,_=results[True]
                    ms=timings[True]
                    agreed=(v==expected[d['id'],key]['vector'] and g==expected[d['id'],key]['siblings'])
                    output.append(dict(doc=d['id'],hypothesis=key,vector=v,selected=g,paths=paths,ms=ms,separate_reads_ms=timings[False],index_s=index_s,agree=agreed))
                    if not agreed: raise RuntimeError('Store result disagrees with frozen replay')
            print('Live verified:',d['id'],len(output),'queries',flush=True)
    finally:
        Path('study/live-paired.json').write_text(json.dumps(output))


if __name__=='__main__':
    asyncio.run(main())
