"""Retrieval features from contract text and typed links. No training labels at inference."""
from collections import Counter,defaultdict
from functools import lru_cache
from pathlib import Path
import re

import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import HashingVectorizer
from . import semantic

WIDTH=32768
HASH=HashingVectorizer(n_features=WIDTH, alternate_sign=False,ngram_range=(1,2),dtype=np.float32)
CHANNELS=('previous','next','parent','child','continuation','reference','definition','condition')
FEATURES={'own':(), 'window':CHANNELS[:2], 'graph':CHANNELS[2:], 'combined':CHANNELS}
LIST=re.compile(r'^\s*(?:\([a-z0-9ivx]{1,4}\)|[a-z0-9]{1,2}[.)])\s+',re.I)
STOP_END=re.compile(r'[.;:!?]["”\')\]]?\s*$')
OPEN_END=re.compile(r'\b(?:the|of|to|and|or|a|an|by|as|which|that|including|its|their|shall|be|not|is|are|other|any|such)\s*$',re.I)
REL_CHANNEL={'PART_OF':'parent','HAS_SUBCLAUSE':'child','HAS_LIST_ITEM':'child',
             'HAS_CONDITION':'condition','HAS_EXCEPTION':'condition','SUBJECT_TO':'condition',
             'EXCEPTION_REF':'condition','OVERRIDES_REFERENCE':'condition','HAS_OVERRIDE':'condition',
             'REFERENCES':'reference','USES_DEFINITION':'definition','CONTINUES_FRAGMENT':'continuation',
             'CONTINUED_FROM':'continuation','LIST_INTRO':'parent','INTRODUCES_ITEM':'child'}

def source_links(doc, parsed=None):
    nodes,edges=parsed if parsed is not None else semantic.build_graph(doc)
    result=set()
    for a,r,b in edges:
        i,j=nodes[a].span_id,nodes[b].span_id
        if i!=j and r in REL_CHANNEL: result.add((i,r,j))
    spans=doc.spans
    intro=None
    for i,s in enumerate(spans):
        if i:
            left=spans[i-1].rstrip()
            gap=doc.text[doc.offsets[i-1][1]:doc.offsets[i][0]]
            if (not gap.strip() and len(gap)<12 and left and not STOP_END.search(left)
                and not LIST.match(s) and (OPEN_END.search(left) or re.match(r'^\s*[a-z]',s))):
                result.update(((i-1,'CONTINUES_FRAGMENT',i),(i,'CONTINUED_FROM',i-1)))
        if intro is not None and LIST.match(s) and i-intro<=15:
            result.update(((intro,'INTRODUCES_ITEM',i),(i,'LIST_INTRO',intro)))
        else:
            intro=None
        if s.rstrip().endswith(':'): intro=i
    return sorted(result)

def feature_blocks(spans,edges):
    own=HASH.transform(spans).tocsr()
    n=len(spans)
    groups=defaultdict(set)
    for i in range(1,n):
        groups['previous',i].add(i-1)
        groups['next',i-1].add(i)
    for i,r,j in edges:
        if r in REL_CHANNEL: groups[REL_CHANNEL[r],i].add(j)
    blocks={'own':own}
    for c in CHANNELS:
        row=[];col=[];value=[]
        for i in range(n):
            neighbors=sorted(groups.get((c,i),()))
            for j in neighbors:
                row.append(i);col.append(j);value.append(1/len(neighbors))
        adjacency=sparse.csr_matrix((np.asarray(value,dtype=np.float32),(row,col)),shape=(n,n))
        blocks[c]=adjacency@own
    return blocks

def design(blocks,kind):
    return sparse.hstack([blocks[k] for k in ('own',)+FEATURES[kind]],format='csr')

def select(order,costs):
    chosen=[]
    available=512
    for i in order:
        if costs[i]<=available:
            chosen.append(int(i));available-=costs[i]
            if len(chosen)==5: break
    return chosen

def unit(scores):
    scores=np.asarray(scores)
    return (scores-scores.mean())/(scores.std()+1e-6)

@lru_cache(maxsize=8)
def lexical_index(spans):
    index=defaultdict(list)
    lengths=[]
    for i,span in enumerate(spans):
        words=re.findall(r'[a-z0-9]+',span.lower())
        lengths.append(len(words))
        for word,count in Counter(words).items():index[word].append((i,count))
    length=np.array(lengths)
    return index,1.2*(.25+.75*length/(length.mean()+1e-6))

def lexical(spans,question):
    index,normalizer=lexical_index(tuple(spans))
    result=np.zeros(len(spans))
    for term in sorted(set(re.findall(r'[a-z0-9]+',question.lower()))):
        matches=index.get(term)
        if not matches: continue
        ids,tf=np.asarray(matches).T
        idf=np.log1p((len(spans)-len(ids)+.5)/(len(ids)+.5))
        result[ids]+=idf*tf*2.2/(tf+normalizer[ids])
    return result

def order(scores):
    return np.argsort(-np.asarray(scores),kind='stable').tolist()

def hybrid(logits,bge,bm25):
    return .60*unit(logits)+.30*unit(bge)+.10*unit(bm25)

def protected_bundle(scores,candidates,edges,question):
    """Preserve the top three anchors; use typed dependencies for remaining slots."""
    adjusted=np.asarray(scores).copy()
    words=set(re.findall(r'\w+',question.lower()))
    conditional=bool(words & {'unless','except','only','after','upon','termination','retain'})
    for source,r,target in edges:
        if source not in candidates[:3] or target not in candidates: continue
        channel='enum' if r in ('ENUM_NEXT','ENUM_PREVIOUS') else REL_CHANNEL.get(r,'peer')
        weight={'enum':.70,'peer':.40,'parent':.50,'child':.40,'continuation':.85,'reference':.55,
                'definition':.40,'condition':.80 if conditional else .45}[channel]
        adjusted[target]=max(adjusted[target],scores[target]+weight*max(0,scores[source]-scores[target]))
    return candidates[:3]+sorted(candidates[3:],key=lambda i:-adjusted[i])

@lru_cache(maxsize=4)
def weights(kind):
    with np.load(Path(__file__).resolve().parent.parent/'study2'/(kind+'.npz'),allow_pickle=False) as data:
        return {key:data[key] for key in data.files}

def predict(blocks,kind):
    model=weights(kind)
    return np.asarray(design(blocks,kind)@model['coef'].T)+model['intercept']

ENUM=re.compile(r'^\s*(?:\(([a-z0-9]{1,3})\)|([a-z0-9]{1,3})[.)]\s+|([-•▪])\s+)',re.I)

def enumeration_links(spans):
    """Connect adjacent items only when their sequence or common bullet is explicit."""
    result=[]
    for i in range(1,len(spans)):
        left=ENUM.match(spans[i-1]);right=ENUM.match(spans[i])
        if not left or not right: continue
        a,b=left.group(1) or left.group(2),right.group(1) or right.group(2)
        paired=left.group(3) is not None and left.group(3)==right.group(3)
        if a and b:
            if a.isdigit() and b.isdigit(): paired=int(b)==int(a)+1
            elif len(a)==len(b)==1: paired=ord(b.lower())==ord(a.lower())+1
        if paired:
            result.extend(((i-1,'ENUM_NEXT',i),(i,'ENUM_PREVIOUS',i-1)))
    return result

def expand(scores,pool,edges,question,*,neighbors=True):
    anchors=sorted(pool,key=lambda i:-scores[i])
    ordinary=[(a,'ADJACENT',b) for a in anchors[:3] for b in (a-1,a+1) if b in pool] if neighbors else []
    return protected_bundle(scores,anchors,ordinary+list(edges),question)
