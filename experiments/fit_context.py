"""Fit review-question classifiers exclusively on the frozen fitting documents."""
import argparse
import json
from pathlib import Path
import numpy as np
from scipy import sparse
from sklearn.linear_model import LogisticRegression
from proviso_app.context_rank import FEATURES,feature_blocks,design,source_links
from proviso_app.server import Document

def document(d):
    return Document('train:'+str(d['id']),d['file_name'],d['text'],tuple(map(tuple,d['spans'])),'public')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('kinds',nargs='*',default=list(FEATURES),choices=list(FEATURES))
    args=parser.parse_args()
    ds=json.loads(Path('data/contract-nli/train.json').read_text())
    ids=set(json.loads(Path('study2/split.json').read_text())['fit'])
    labels=list(ds['labels'])
    selected=[d for d in ds['documents'] if d['id'] in ids]
    for kind in args.kinds:
        matrices=[];ys=[]
        for d in selected:
            doc=document(d)
            blocks=feature_blocks(doc.spans,source_links(doc))
            matrices.append(design(blocks,kind))
            target=np.zeros((len(doc.offsets),len(labels)),dtype='int8')
            ann=d['annotation_sets'][0]['annotations']
            for j,k in enumerate(labels):target[ann[k]['spans'],j]=1
            ys.append(target)
        x=sparse.vstack(matrices,format='csr');y=np.vstack(ys)
        coef=[]
        intercept=[]
        for j,k in enumerate(labels):
            model=LogisticRegression(C=2.0,solver='liblinear',class_weight='balanced',max_iter=200,random_state=7)
            model.fit(x,y[:,j])
            coef.append(model.coef_[0].astype('float32'))
            intercept.append(model.intercept_[0])
        np.savez_compressed(Path('study2')/(kind+'.npz'),coef=np.asarray(coef),intercept=intercept,labels=labels)
        print(kind,x.shape,flush=True)

if __name__=='__main__': main()
