import argparse
import hashlib
import gzip
import json
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from .fit_context import document
from proviso_app.context_rank import lexical,source_links,enumeration_links
from proviso_app.calibrated_rank import generic_features,query_features,tree_scores

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--generic",action="store_true");args=parser.parse_args()
    data=json.loads(Path('data/contract-nli/train.json').read_text())
    split=json.loads(Path('study2/split.json').read_text())
    cache=json.load(gzip.open('study2/train-scores.json.gz','rt'))
    dense={r['id']:r for r in cache['records']}
    assert len(dense)==len(data['documents'])
    basic=[];struct=[];target=[];weights=[]
    oof=None if args.generic else np.load('study2/oof.npz')
    ids=set(split['fit'])
    hidden=sorted(data['labels'],key=lambda k:hashlib.sha256(('unseen-task:'+k).encode()).hexdigest())[:4]
    if args.generic: Path('study2/unseen_tasks.json').write_text(json.dumps(hidden))
    for d in data['documents']:
        did=d['id']
        if did not in ids:continue
        doc=document(d);spans=doc.spans
        edges=source_links(doc)+enumeration_links(spans)
        rec=dense[did]
        if oof is not None:
            own=oof[f'{did}_own'];window=oof[f'{did}_window']
        for j,(key,label) in enumerate(data['labels'].items()):
            if args.generic and key in hidden: continue
            bm=lexical(spans,label['hypothesis'])
            if args.generic:
                pool,x,xg=generic_features(rec['scores'][j],bm,rec['costs'],edges)
            else:
                pool,x,xg=query_features(own[:,j],window[:,j],rec['scores'][j],bm,rec['costs'],edges)
            gold=set(d['annotation_sets'][0]['annotations'][key]['spans'])
            basic.extend(x);struct.extend(xg);target.extend(int(i in gold) for i in pool)
            weights.extend(1/max(1,len(gold)) if i in gold else .15 for i in pool)
    for name,rows in [('plain',basic),('graph',struct)]:
        x=np.array(rows)
        fit=HistGradientBoostingClassifier(learning_rate=.07,max_iter=100,max_leaf_nodes=15,min_samples_leaf=40,
                                           l2_regularization=3,early_stopping=False,random_state=7)
        fit.fit(x,target,sample_weight=weights)
        # Export plain numeric thresholds, leaf values and child indices. No pickle deserialization.
        trees=[]
        for (pred,) in fit._predictors:
            tree=[]
            for node in pred.nodes:
                if node['is_leaf']:tree.append([1,float(node['value'])])
                else:tree.append([0,int(node['feature_idx']),float(node['num_threshold']),int(node['left']),int(node['right'])])
            trees.append(tree)
        if args.generic: name='generic_'+name
        model=dict(bias=float(fit._baseline_prediction[0,0]),trees=trees)
        sample=x[::53]
        np.testing.assert_allclose(tree_scores(sample,model),fit.decision_function(sample),atol=1e-9)
        Path('study2',f'trees_{name}.json').write_text(json.dumps(model,separators=(',',':')))
        print(name,x.shape,'portable scorer verified',flush=True)

if __name__=='__main__':main()
