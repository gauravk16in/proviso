"""One split at a time. Compare candidate sets before revealing annotations."""
import argparse
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import numpy as np
from .fit_context import document
from proviso_app.context_rank import (REL_CHANNEL,enumeration_links,expand,feature_blocks,hybrid,lexical,order,
                                     predict,protected_bundle,select,source_links,unit)

ALL=['bge','bm25','unsupervised_hybrid','own','adjacent','bundle','typed','combined','window_neighbor','window_bundle','combined_bundle','augmented','peer_graph','unsup_neighbor','unsup_graph','calibrated_plain','calibrated_graph','generic_plain','generic_graph']

def evaluate(split,methods,sparse_only=False):
    partition=json.loads(Path('study2/split.json').read_text())
    corpus_split='dev' if split=='dev' else 'train'
    corpus=json.loads(Path('data/contract-nli',corpus_split+'.json').read_text())
    ids=set(partition[split]) if split!='dev' else {d['id'] for d in corpus['documents']}
    with gzip.open(('study2/' if corpus_split=='train' else 'study/')+corpus_split+'-scores.json.gz','rt') as f: cache=json.load(f)
    data={r['id']:r for r in cache['records']}
    assert ids.issubset(data),'Complete score cache required'
    import hashlib
    assert cache['sha256']==hashlib.sha256(Path('data/contract-nli',corpus_split+'.json').read_bytes()).hexdigest()
    labels=list(corpus['labels'])
    assert cache['labels']==labels
    rows=[]; edge_counts=Counter()
    for d in corpus['documents']:
        if d['id'] not in ids: continue
        doc=document(d); spans=doc.spans
        edges=source_links(doc)
        edge_counts.update(r for _,r,_ in edges)
        features=feature_blocks(spans,edges)
        logits={k:predict(features,k) for m,k in [('own','own'),('adjacent','window'),('typed','graph'),('combined','combined')] if m in methods or k=='own' or (k=='window' and any(x.startswith(('window_','calibrated_')) or x in ('augmented','peer_graph') for x in methods)) or (k=='combined' and 'combined_bundle' in methods)}
        rec=data[d['id']]
        if sparse_only:
            rec={**rec,'scores':[np.zeros(len(spans))]*len(labels)}
        for j,k in enumerate(labels):
            question=corpus['labels'][k]['hypothesis']
            bge=np.asarray(rec['scores'][j]);bm=lexical(spans,question)
            own=hybrid(logits['own'][:,j],bge,bm)
            pool=order(own)[:20]
            choices={}
            calibrated=None
            for method in methods:
                if method in ('bge','bm25','unsupervised_hybrid'):
                    scores={'bge':bge,'bm25':bm,'unsupervised_hybrid':.75*unit(bge)+.25*unit(bm)}[method]
                    ranked=order(scores)[:20]
                elif method.startswith('generic_'):
                    from proviso_app.calibrated_rank import generic_rank
                    choices[method]=generic_rank(bge,bm,rec['costs'],edges+enumeration_links(spans),method.split('_')[-1])
                    continue
                elif method.startswith('calibrated_'):
                    from proviso_app.calibrated_rank import load_trees,query_features,tree_scores
                    if calibrated is None:
                        calibrated=query_features(logits['own'][:,j],logits['window'][:,j],bge,bm,rec['costs'],
                                                  edges+enumeration_links(spans),pool=pool)
                    _,plain,struct=calibrated
                    kind=method.split('_')[-1]
                    reranked=tree_scores(plain if kind=='plain' else struct,load_trees(kind))
                    ranked=[pool[ix] for ix in order(reranked)]
                elif method in ('unsup_neighbor','unsup_graph'):
                    scores=.75*unit(bge)+.25*unit(bm)
                    candidates=order(scores)[:20]
                    ranked=expand(scores,candidates,edges if method=='unsup_graph' else [],question)
                elif method in ('augmented','peer_graph'):
                    scores=hybrid(logits['window'][:,j],bge,bm)
                    extra=enumeration_links(spans) if method=='peer_graph' else []
                    ranked=expand(scores,pool,edges+extra,question)
                elif method in ('window_neighbor','window_bundle','combined_bundle'):
                    kind='combined' if method=='combined_bundle' else 'window'
                    scores=hybrid(logits[kind][:,j],bge,bm)
                    anchors=sorted(pool,key=lambda i:-scores[i])
                    if method=='window_neighbor':
                        ordinary=[(a,'HAS_SUBCLAUSE',b) for a in anchors[:3] for b in (a-1,a+1) if b in pool]
                        ranked=protected_bundle(scores,anchors,ordinary,question)
                    else:
                        ranked=protected_bundle(scores,anchors,edges,question)
                elif method=='bundle':
                    ranked=protected_bundle(own,pool,edges,question)
                else:
                    kind={'adjacent':'window','typed':'graph'}.get(method,method)
                    scores=hybrid(logits[kind][:,j],bge,bm)
                    ranked=sorted(pool,key=lambda i:-scores[i])
                choices[method]=select(ranked,rec['costs'])
            gold=set(d['annotation_sets'][0]['annotations'][k]['spans'])
            anchor=set(choices['own'])
            reachable={b for a,_,b in edges if a in anchor}
            physical={b for a in anchor for b in (a-1,a+1) if 0<=b<len(spans)}
            missing=gold-anchor
            # Label-aware diagnostics only, calculated after all selections.
            # Maximum gold count under the actual cap comes from cheapest gold spans.
            def oracle(candidates):
                return len(select(sorted(gold & set(candidates),key=lambda i:rec['costs'][i]),rec['costs']))
            rows.append(dict(doc=d['id'],key=k,gold=sorted(gold),selected=choices,
                oracle_pool=oracle(pool),oracle_all=oracle(range(len(spans))),missing=len(missing),
                edge_recoverable=len(missing&reachable),window_recoverable=len(missing&physical),
                reachable_in_pool=len(missing&reachable&set(pool)),edge_types=dict(Counter(r for a,r,b in edges if a in anchor and b in missing))))
    return rows,edge_counts,partition

def summarize(rows,methods,groups,control):
    evidence=[r for r in rows if r['gold']]
    multi=[r for r in evidence if len(r['gold'])>1]
    def recall(r,m):return len(set(r['gold'])&set(r['selected'][m]))/len(r['gold'])
    summary={}
    for m in methods:
        clusters=defaultdict(list)
        for r in evidence:
            clusters[groups.get(str(r['doc']),str(r['doc']))].append(recall(r,m)-recall(r,control))
        pair=np.asarray([(sum(v),len(v)) for v in clusters.values()])
        sample=pair[np.random.default_rng(42).integers(len(pair),size=(5000,len(pair)))].sum(axis=1)
        delta=[recall(r,m)-recall(r,control) for r in evidence]
        summary[m]=dict(recall=np.mean([recall(r,m) for r in evidence]),all_gold=np.mean([recall(r,m)==1 for r in evidence]),
                        multi=np.mean([recall(r,m) for r in multi]),improved=sum(x>0 for x in delta),worsened=sum(x<0 for x in delta),
                        delta_ci=np.quantile(sample[:,0]/sample[:,1],[.025,.975]).tolist())
    return dict(questions=len(rows),evidence=len(evidence),multi=len(multi),documents=len({r['doc'] for r in rows}),
                pool_oracle=np.mean([r['oracle_pool']/len(r['gold']) for r in evidence]),all_oracle=np.mean([r['oracle_all']/len(r['gold']) for r in evidence]),
                missing=sum(r['missing'] for r in rows),edge_recoverable=sum(r['edge_recoverable'] for r in rows),
                window_recoverable=sum(r['window_recoverable'] for r in rows),reachable_in_pool=sum(r['reachable_in_pool'] for r in rows),control=control,methods=summary)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('split',choices=['fit','discovery','holdout','dev'])
    p.add_argument('name')
    p.add_argument('--methods',nargs='+',choices=ALL,default=ALL)
    p.add_argument('--control',choices=ALL,default='own')
    p.add_argument('--sparse-only',action='store_true')
    args=p.parse_args()
    rows,edges,partition=evaluate(args.split,args.methods,args.sparse_only)
    report=summarize(rows,args.methods,{} if args.split=='dev' else partition['groups'],args.control)
    report['edges']=dict(edges)
    report['sparse_only']=args.sparse_only
    destination=Path('study2')/args.name
    destination.with_suffix('.json').write_text(json.dumps(report,indent=2))
    with gzip.open(destination.with_suffix('.rows.gz'),'wt') as f:json.dump(rows,f)
    print(json.dumps(report,indent=2),flush=True)

if __name__=='__main__':main()
