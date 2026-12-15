"""Evaluate product decision retrieval on development data only. No Gemini.
Run from the project root: python -m experiments.eval_decision_dev --limit-docs 5
This deliberately uses a separate budget and report from the frozen test study.
"""
import argparse
import asyncio
import json
import os
import statistics
from pathlib import Path
from proviso_app import server as s, decision as d

ROOT=Path(__file__).resolve().parent.parent

async def main(limit):
    if os.environ.get("PROVISO_DEMO") == "1":
        raise RuntimeError("Product evaluation requires the live HydraDB and BGE backend.")
    data=json.loads((ROOT/'data/contract-nli/dev.json').read_text())
    docs=data['documents'][:limit] if limit else data['documents']
    rows=[]
    print('===== PRODUCT DECISION RETRIEVAL | DEVELOPMENT ONLY =====',flush=True)
    print(f'Documents: {len(docs)} | Budget: {d.MAX_SPANS} spans / {d.MAX_CHARS} context characters',flush=True)
    for index,doc in enumerate(docs,1):
        for key,info in data['labels'].items():
            result=await d.trace(d.ActionRequest(document_id=f"dev:{doc['id']}",action=info['hypothesis']))
            # Gold is used exclusively after retrieval.
            gold=set(doc['annotation_sets'][0]['annotations'][key]['spans'])
            def metrics(ids):
                return {'recall':len(gold&set(ids))/len(gold) if gold else None,
                        'all_found':gold.issubset(ids) if gold else None}
            rows.append({'document_id':doc['id'],'hypothesis_id':key,'gold_spans':sorted(gold),
                         'vector':metrics(result['vector']),'proviso':metrics(result['selected']),
                         'vector_ids':result['vector'],'proviso_ids':result['selected'],
                         'paths':len(result['paths']),'changed':set(result['vector'])!=set(result['selected']),
                         'graph_ms':result['graph_ms'],'truncated':result['truncated']})
        print(f'[{index}/{len(docs)}] Contract {doc["id"]} | {len(rows)} questions',flush=True)
    evidence=[r for r in rows if r['gold_spans']]
    if not evidence: raise RuntimeError('No annotated evidence in selected documents')
    methods={m:{'evidence_recall':statistics.mean(r[m]['recall'] for r in evidence),
                'all_evidence_found':statistics.mean(r[m]['all_found'] for r in evidence)} for m in ('vector','proviso')}
    summary={'version':'decision-v1','split':'dev','documents':len(docs),'questions':len(rows),
             'with_evidence':len(evidence),'budget':{'spans':d.MAX_SPANS,'characters':d.MAX_CHARS},
             'methods':methods,'changed':sum(r['changed'] for r in rows),'with_paths':sum(bool(r['paths']) for r in rows),
             'improved':sum(r['proviso']['recall']>r['vector']['recall'] for r in evidence),
             'worsened':sum(r['proviso']['recall']<r['vector']['recall'] for r in evidence),
             'mean_graph_ms':statistics.mean(r['graph_ms'] for r in rows),'truncated':sum(r['truncated'] for r in rows)}
    print('\n===== PRODUCT RESULTS =====')
    for name,m in methods.items(): print(f'{name:>8} | Recall {m["evidence_recall"]:.2%} | All found {m["all_evidence_found"]:.2%}')
    print(f'Changed source sets: {summary["changed"]} | With paths: {summary["with_paths"]}')
    print(f'Improved: {summary["improved"]} | Worsened: {summary["worsened"]}')
    print('No Gemini requests. Development results only; not an independent test.')
    out=ROOT/'runs'/f'product_decision_dev_{len(docs)}.json';out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({'summary':summary,'rows':rows},indent=2));print('Saved:',out)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--limit-docs',type=int,default=0)
    args=p.parse_args()
    if args.limit_docs<0: p.error('--limit-docs must be nonnegative')
    asyncio.run(main(args.limit_docs))
