"""Fixed-question review over a live source graph and training-only learned weights."""
from dataclasses import replace
from functools import lru_cache
import json
from pathlib import Path
from .context_rank import (enumeration_links,expand,feature_blocks,hybrid,lexical,order,
                           predict,protected_bundle,select,source_links)
from .calibrated_rank import query_features,tree_scores,load_trees
from . import semantic

STUDY=Path(__file__).resolve().parent.parent/'study2'

@lru_cache(maxsize=1)
def question_bank():
    return json.loads((STUDY/'questions.json').read_text())

def question_key(text):
    normalized=' '.join(text.casefold().split())
    return next((k for k,v in question_bank().items() if ' '.join(v.casefold().split())==normalized),None)

@lru_cache(maxsize=1)
def release():
    return json.loads((STUDY/'release.json').read_text())

@lru_cache(maxsize=4)
def text_logits(spans):
    blocks=feature_blocks(spans,[])
    return predict(blocks,'own'),predict(blocks,'window')

def prepare(doc,key,scores):
    spans=tuple(doc.spans)
    own,window=text_logits(spans)
    j=list(question_bank()).index(key)
    bm=lexical(spans,question_bank()[key])
    if release()['sparse_only']:
        import numpy as np
        scores=np.zeros(len(spans))
    base=hybrid(own[:,j],scores,bm)
    return order(base)[:20],own[:,j],window[:,j],scores,bm

def prepared_graph(doc,nodes,edges):
    # The prefix digest includes this distinct version, preserving earlier graphs.
    stored=replace(doc,id='review-context-v1:'+doc.id)
    root_nodes={f's{i}':nodes[f's{i}'] for i in range(len(doc.offsets))}
    links=set(source_links(doc,(nodes,edges))+enumeration_links(doc.spans))
    stored_edges=[(f's{a}',r,f's{b}') for a,r,b in sorted(links)]
    return stored,root_nodes,stored_edges

async def read_links(store,doc,pool):
    prefix=semantic.prefix(doc)
    sources={prefix+f's{i}':i for i in pool}
    limit=1+len(pool)*len(doc.offsets)*24
    rows=await store.store.match_edges(store.namespace,from_label='Entity',to_label='Entity',
                                      from_in=list(sources),current_only=True,limit=limit)
    if len(rows)>=limit: raise RuntimeError('Review graph response was truncated')
    from .context_rank import REL_CHANNEL
    edges=[]
    for row in rows:
        source,target,relation=row['from_id'],row['to_id'],row['type']
        if source not in sources or not target.startswith(prefix+'s'):
            raise RuntimeError('Review graph endpoint does not belong to the current document')
        suffix=target[len(prefix)+1:]
        if not suffix.isdigit() or int(suffix)>=len(doc.offsets) or relation not in {*REL_CHANNEL,'ENUM_NEXT','ENUM_PREVIOUS'}:
            raise RuntimeError('Unexpected review graph endpoint or relation')
        edges.append((sources[source],relation,int(suffix)))
    return sorted(set(edges))

def matched_selection(kind,prepared,costs,edges,question):
    pool,own,window,bge,bm=prepared
    if kind.startswith('calibrated_'):
        _,basic,struct=query_features(own,window,bge,bm,costs,edges,pool=pool)
        name=kind.split('_')[-1]
        scores=tree_scores(struct if name=='graph' else basic,load_trees(name))
        ranked=[pool[i] for i in order(scores)]
    else:
        scores=hybrid(window,bge,bm)
        if kind=='window_neighbor':
            ranked=expand(scores,pool,[],question)
        elif kind in ('augmented','peer_graph'):
            usable=edges if kind=='peer_graph' else [(a,r,b) for a,r,b in edges if not r.startswith('ENUM_')]
            ranked=expand(scores,pool,usable,question)
        elif kind=='window_bundle':
            sorted_pool=sorted(pool,key=lambda i:-scores[i])
            ranked=protected_bundle(scores,sorted_pool,[(a,r,b) for a,r,b in edges if not r.startswith('ENUM_')],question)
        else: raise ValueError('Unsupported frozen review ranking')
    return select(ranked,costs)

def trace_selection(prepared,costs,edges,question,enable_graph):
    settings=release()
    control=matched_selection(settings['control'],prepared,costs,edges,question)
    selected=matched_selection(settings['candidate'],prepared,costs,edges,question) if enable_graph else control
    visible=set(selected)
    paths=[[(f's{a}',r,f's{b}')] for a,r,b in edges if a in visible and b in visible]
    return control,selected,paths

def generic_prepare(doc,question,scores):
    from .context_rank import unit
    bm=lexical(doc.spans,question)
    pool=order(.75*unit(scores)+.25*unit(bm))[:20]
    return pool,scores,bm

def generic_selection(prepared,costs,edges,question,enable_graph):
    from .calibrated_rank import generic_rank
    from .context_rank import unit
    pool,bge,bm=prepared
    family=release()['generic_family']
    if family=='calibrated':
        control=generic_rank(bge,bm,costs,edges,'plain')
        chosen=generic_rank(bge,bm,costs,edges,'graph') if enable_graph else control
    else:
        scores=.75*unit(bge)+.25*unit(bm)
        control=select(expand(scores,pool,[],question),costs)
        chosen=select(expand(scores,pool,[(a,r,b) for a,r,b in edges if not r.startswith('ENUM_')],question),costs) if enable_graph else control
    paths=[[(f's{a}',r,f's{b}')] for a,r,b in edges if a in chosen and b in chosen]
    return control,chosen,paths
