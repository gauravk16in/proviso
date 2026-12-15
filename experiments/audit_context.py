"""Compare per-question predictions with grouped uncertainty after scoring."""
import argparse
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import numpy as np
from .evaluate_context import summarize

def audit(rows,control,candidate,groups):
    report=summarize(rows,[control,candidate],groups,control)
    paired=defaultdict(lambda:np.zeros(6))
    for r in rows:
        gold=set(r['gold'])
        if not gold: continue
        key=groups.get(str(r['doc']),str(r['doc']))
        left=len(gold & set(r['selected'][control]))/len(gold)
        right=len(gold & set(r['selected'][candidate]))/len(gold)
        paired[key]+=np.array([right-left,1,int(right==1)-int(left==1),1,(right-left) if len(gold)>1 else 0,int(len(gold)>1)])
    observations=np.array(list(paired.values()))
    draws=np.random.default_rng(42).integers(len(observations),size=(5000,len(observations)))
    sums=observations[draws].sum(axis=1)
    report['paired_delta_ci95']={name:np.quantile(sums[:,i]/sums[:,i+1],[.025,.975]).tolist()
                                 for name,i in [('recall',0),('all_gold',2),('multi',4)]}
    changes=Counter()
    by_key=defaultdict(lambda:[0,0,0])
    failures=[]
    for r in rows:
        a=set(r['selected'][control]);b=set(r['selected'][candidate]);gold=set(r['gold'])
        if a!=b:changes['all_changed']+=1
        if not gold:continue
        delta=len(gold&b)-len(gold&a)
        kind='improved' if delta>0 else 'worsened' if delta<0 else 'same'
        changes[kind]+=1
        by_key[r['key']][{'improved':0,'worsened':1,'same':2}[kind]]+=1
        if delta<0:failures.append(dict(doc=r['doc'],question=r['key'],lost=sorted((a-b)&gold),added=sorted(b-a)))
    report['changes']=dict(changes);report['by_question']=dict(by_key)
    report['failures']=failures
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('run');p.add_argument('control');p.add_argument('candidate');p.add_argument('--dev',action='store_true')
    args=p.parse_args()
    rows=json.load(gzip.open(f'study2/{args.run}.rows.gz'))
    groups={} if args.dev else json.loads(Path('study2/split.json').read_text())['groups']
    report=audit(rows,args.control,args.candidate,groups)
    Path(f'study2/{args.run}-audit.json').write_text(json.dumps(report,indent=2))
    print(json.dumps({k:report[k] for k in ['changes','methods']},indent=2))
