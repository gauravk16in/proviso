"""Out-of-group text scores for training a second-stage reranker without in-sample logits."""
import hashlib
import json
from pathlib import Path
import numpy as np
from scipy import sparse
from sklearn.linear_model import LogisticRegression
from .fit_context import document
from proviso_app.context_rank import design,feature_blocks

def main():
    split=json.loads(Path('study2/split.json').read_text())
    corpus=json.loads(Path('data/contract-nli/train.json').read_text())
    labels=list(corpus['labels'])
    docs=[d for d in corpus['documents'] if d['id'] in set(split['fit'])]
    by_fold={}
    output={}
    for d in docs:
        doc=document(d)
        blocks=feature_blocks(doc.spans,[])
        y=np.zeros((len(doc.spans),len(labels)),dtype=np.int8)
        for j,k in enumerate(labels): y[d['annotation_sets'][0]['annotations'][k]['spans'],j]=1
        group=split['groups'][str(d['id'])]
        fold=int(hashlib.sha256(('fold:'+str(group)).encode()).hexdigest(),16)%3
        by_fold[d['id']]=(fold,design(blocks,'own'),design(blocks,'window'),y)
    for f in range(3):
        tr=[v for v in by_fold.values() if v[0]!=f]
        valid=[(k,v) for k,v in by_fold.items() if v[0]==f]
        y=np.vstack([v[3] for v in tr])
        for index,kind in [(1,'own'),(2,'window')]:
            X=sparse.vstack([v[index] for v in tr],format='csr')
            V=sparse.vstack([v[index] for _,v in valid],format='csr')
            preds=[]
            for j in range(len(labels)):
                m=LogisticRegression(C=2,class_weight='balanced',solver='liblinear',max_iter=200,random_state=7)
                m.fit(X,y[:,j]);preds.append(m.decision_function(V))
            pred=np.array(preds,dtype=np.float32).T
            pos=0
            for k,v in valid:
                n=v[index].shape[0]
                output[f'{k}_{kind}']=pred[pos:pos+n];pos+=n
        print('cross-fit fold',f,'verified groups',len(valid),flush=True)
    np.savez_compressed('study2/oof.npz',**output)

if __name__=='__main__':main()
