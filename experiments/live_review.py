"""Run the frozen question bank on a fresh graph and compare store and replay results."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from time import perf_counter
import numpy as np
from selfgraph import SelfGraph
from proviso_app import decision,review_mode as review,semantic,server

async def run(args):
    split='dev' if args.partition=='dev' else 'train'
    corpus=json.loads(Path('data/contract-nli',split+'.json').read_text())
    cache=json.load(gzip.open(('study2/' if split=='train' else 'study/')+split+'-scores.json.gz'))
    bank=review.question_bank()
    assert list(bank)==cache['labels']
    summary=review.release()
    ranked=json.load(gzip.open('study2/'+args.expected+'.rows.gz'))
    expected={(r['doc'],r['key']):r for r in ranked}
    docs={d['id']:d for d in corpus['documents']}
    report=[]
    for rec in cache['records']:
        if (rec['id'],next(iter(bank))) not in expected:continue
        d=docs[rec['id']]
        doc=server.Document(split+':'+str(d['id']),d['file_name'],d['text'],tuple(map(tuple,d['spans'])),'public')
        n,e=semantic.build_graph(doc)
        stored,nodes,edges=review.prepared_graph(doc,n,e)
        start=perf_counter()
        await decision.ensure_semantic_index(stored,nodes,edges)
        index_s=perf_counter()-start
        reference=defaultdict(set)
        for a,r,b in edges:reference[int(a[1:])].add((r,int(b[1:])))
        async with SelfGraph(store=server.graph_store(),extraction='regex') as graph:
            for j,(k,q) in enumerate(bank.items()):
                prep=review.prepare(doc,k,rec['scores'][j])
                t=perf_counter()
                links=await review.read_links(graph,stored,prep[0])
                ms=(perf_counter()-t)*1000
                assert set(links)=={(a,r,b) for a in prep[0] for r,b in reference[a]}
                t=perf_counter()
                control,selected,paths=review.trace_selection(prep,rec['costs'],links,q,True)
                rerank_ms=(perf_counter()-t)*1000
                row=expected[d['id'],k]['selected']
                assert control==row[summary['control']] and selected==row[summary['candidate']],(d['id'],k)
                report.append(dict(doc=d['id'],key=k,lookup_ms=ms,rerank_ms=rerank_ms,index_s=index_s,edges=len(links),paths=len(paths)))
        print('Live matched',d['id'],len(report),flush=True)
    assert len(report)==len(expected)
    Path('study2',args.expected+'-live.json').write_text(json.dumps(report))
    print('Queries',len(report),'median/p95 lookup ms',np.percentile([r['lookup_ms'] for r in report],[50,95]))

if __name__=='__main__':
    import asyncio
    p=argparse.ArgumentParser();p.add_argument('partition',choices=['discovery','holdout','dev']);p.add_argument('expected')
    asyncio.run(run(p.parse_args()))
