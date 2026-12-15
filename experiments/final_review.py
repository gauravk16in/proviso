"""Run the predeclared primary comparison and strongest non-graph challenger together."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
from .evaluate_context import evaluate
from .audit_context import audit

def run(partition,name):
    root=Path('study2')
    freeze=json.loads((root/'freeze.json').read_text())
    for path,expected in freeze['sha256'].items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=expected:raise RuntimeError('Frozen source changed: '+path)
    candidate,control=freeze['candidate'],freeze['control']
    sparse=freeze['sparse_only']
    strongest=freeze['strongest_control']
    methods={False:['own','bge','bm25','unsupervised_hybrid','unsup_neighbor','unsup_graph','generic_plain','generic_graph'],True:['own']}
    methods[sparse].extend([control,candidate])
    methods[strongest['sparse_only']].append(strongest['method'])
    merged={}
    for sparse_only,arms in methods.items():
        rows,_,split=evaluate(partition,list(dict.fromkeys(arms)),sparse_only)
        for r in rows:
            key=r['doc'],r['key']
            dst=merged.setdefault(key,{**r,'selected':{}})
            for arm,selected in r['selected'].items():
                dst['selected'][('sparse_' if sparse_only else 'dense_')+arm]=selected
            if sparse_only==sparse:
                dst['selected'][candidate]=r['selected'][candidate]
                dst['selected'][control]=r['selected'][control]
    rows=list(merged.values())
    groups=split['groups'] if partition!='dev' else {}
    def comparison(a,b):return audit(rows,a,b,groups)
    challenger=('sparse_' if strongest['sparse_only'] else 'dense_')+strongest['method']
    result={'partition':partition,'primary':comparison(control,candidate),'strongest_control':comparison(challenger,candidate),
            'versus_bge':comparison('dense_bge',candidate),'unsupervised_graph':comparison('dense_unsup_neighbor','dense_unsup_graph'),
            'versus_bm25':comparison('dense_bm25',candidate)}
    hidden=set(json.loads((root/'unseen_tasks.json').read_text()))
    withheld=[r for r in rows if r['key'] in hidden]
    result['generic_graph']=comparison('dense_generic_plain','dense_generic_graph')
    result['generic_vs_unsup']=comparison('dense_unsup_neighbor','dense_generic_graph')
    result['generic_unseen_tasks_graph']=audit(withheld,'dense_generic_plain','dense_generic_graph',groups)
    result['generic_unseen_tasks_vs_bge']=audit(withheld,'dense_bge','dense_generic_graph',groups)
    (root/(name+'.json')).write_text(json.dumps(result,indent=2))
    with gzip.open(root/(name+'.rows.gz'),'wt') as f:json.dump(rows,f)
    for k,r in result.items():
        if isinstance(r,dict):
            print(k,r['methods'],r['paired_delta_ci95'],flush=True)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('partition',choices=['holdout','dev']);p.add_argument('name')
    args=p.parse_args();run(args.partition,args.name)
