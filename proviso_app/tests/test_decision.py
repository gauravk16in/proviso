"""Semantic graph and product integration tests with an in-memory test store.
The fake store tests the actual application traversal; it is not HydraDB.
"""
import asyncio
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from proviso_app import server as s, decision as d, semantic as sg


def test_source_grounding_and_override():
    doc=s.sample_document()
    nodes,edges=sg.build_graph(doc)
    assert all(doc.text[n.start:n.end]==n.text for n in nodes.values())
    assert nodes['s4'].role=='Permission'
    assert nodes['s3'].role=='Prohibition'
    assert ('s4','SUBJECT_TO','s7') in edges
    assert ('s7','HAS_SUBCLAUSE','s8') in edges
    assert ('s7','HAS_SUBCLAUSE','s9') in edges
    assert ('s11','OVERRIDES_REFERENCE','s4') in edges
    assert ('s4','HAS_OVERRIDE','s11') in edges
    assert any(t=='HAS_EXCEPTION' and a=='s11' for a,t,b in edges)
    assert any(t=='USES_DEFINITION' for a,t,b in edges)


def test_no_unfounded_ref_on_duplicate_number():
    text='1. One\n1. Another\n2. The Recipient may share material subject to Section 1.'
    doc=s.Document('fake:1','ambiguous',text,tuple(s.segment_text(text)),'test')
    nodes,edges=sg.build_graph(doc)
    assert not any(t=='SUBJECT_TO' for a,t,b in edges)
    assert all(doc.text[n.start:n.end]==n.text for n in nodes.values())


class MemoryGraph:
    edges=[]
    nodes={}
    calls=[]
    def __init__(self,**kwargs): self.extractor=kwargs.get('extractor')
    async def __aenter__(self): return self
    async def __aexit__(self,*args): pass
    @property
    def insert(self): return self
    async def text(self,text,**kwargs):
        result=await self.extractor.extract(SimpleNamespace(text=text))
        MemoryGraph.nodes={e.id:e for e in result.entities}
        MemoryGraph.edges=result.relations
        return result
    async def neighbors(self,node_id,depth,direction,types,limit):
        assert depth==1 and direction=='out'
        self.calls.append(node_id)
        return SimpleNamespace(truncated=False,relations=[r for r in self.edges if r.from_entity==node_id and r.type in types])


class FakeExtraction:
    @staticmethod
    def model_validate(x):
        return SimpleNamespace(entities=[SimpleNamespace(**e) for e in x['entities']],relations=[SimpleNamespace(**r) for r in x['relations']])


@pytest.fixture
def mockdb(monkeypatch,tmp_path):
    monkeypatch.setitem(sys.modules,'selfgraph',SimpleNamespace(SelfGraph=MemoryGraph,Extraction=FakeExtraction))
    monkeypatch.setattr(s,'graph_store',lambda:None)
    monkeypatch.setattr(s,'ROOT',tmp_path);monkeypatch.setattr(s,'UPLOADS',tmp_path/'uploads')
    monkeypatch.setenv('PROVISO_ENABLE_GEMINI','0')
    # Seed a permission but make its safeguard and override lexically weak.
    def scores(doc,question):
        return [.3,.45,.5,.72,.96,.3,.75,.12,.15,.14,.1,.18,.3,.55][:len(doc.offsets)]
    monkeypatch.setattr(s,'score_spans',scores)
    MemoryGraph.calls=[];MemoryGraph.nodes={};MemoryGraph.edges=[];d.INDEXED.clear();d.TRACE_STORE.clear();d.DECISION_CACHE.clear();s.dataset.cache_clear()
    yield TestClient(s.app)
    d.INDEXED.clear();d.TRACE_STORE.clear();d.DECISION_CACHE.clear();s.dataset.cache_clear()


def test_live_traversal_path_and_citations(mockdb):
    c=mockdb
    assert c.get('/api/intelligence/demo:consultant-nda').status_code==200
    r=c.post('/api/decision/trace',json={'document_id':'demo:consultant-nda','action':'Share technical material with a consultant'})
    assert r.status_code==200,r.text
    a=r.json()
    assert {4,7,8,9,11}.issubset(a['selected']),a['selected']
    assert any(len(p)==2 for p in a['paths']),a
    assert len(MemoryGraph.calls)<=d.MAX_LOOKUPS and a['lookups']==len(MemoryGraph.calls)
    assert len(a['selected'])<=d.MAX_SPANS
    assert all(n['text']==s.sample_document().text[n['start']:n['end']] for n in a['nodes'].values())
    assert any('s7' in k for k in MemoryGraph.calls)
    assert c.post('/api/decision/assess',json={'trace_id':a['trace_id']}).status_code==403


def test_quote_validation():
    doc=s.sample_document()
    good=d.Assessment(status='Conditional',summary='Permission depends on safeguards.',evidence=[{'span_id':4,'quote':'subject to Section 4'}],findings=[{'kind':'Condition','text':'Need to know','evidence':[{'span_id':8,'quote':'legitimate need to know'}]}],missing_information=[])
    assert d.validate_assessment(good,doc,[4,8])['status']=='Conditional'
    with pytest.raises(ValueError): d.validate_assessment(good,doc,[4])
    good.findings[0].evidence[0].quote='invented quotation'
    with pytest.raises(ValueError): d.validate_assessment(good,doc,[4,8])


def test_assessment_route_validates_and_caches(mockdb,monkeypatch):
    c=mockdb
    trace=c.post('/api/decision/trace',json={'document_id':'demo:consultant-nda','action':'Can I share technical material with a consultant?'}).json()
    monkeypatch.setenv('PROVISO_ENABLE_GEMINI','1');monkeypatch.setenv('GEMINI_API_KEY','mock-only')
    good=d.Assessment(status='Conditional',summary='Subject to safeguards.',evidence=[{'span_id':4,'quote':'subject to Section 4'}],findings=[{'kind':'Condition','text':'Consult safeguards','evidence':[{'span_id':4,'quote':'subject to Section 4'}]}],missing_information=['Whether safeguards are met.'])
    count=[]
    def generate(*args):
        count.append(1);return good,{'input_tokens':20,'output_tokens':20,'api_latency_s':.1,'estimated_cost_usd':.0001}
    monkeypatch.setattr(d,'generate_assessment',generate);monkeypatch.setattr(s,'_last_api',0)
    req={'trace_id':trace['trace_id']}
    a=c.post('/api/decision/assess',json=req)
    assert a.status_code==200,a.text
    assert a.json()['quotes_verified']
    assert c.post('/api/decision/assess',json=req).json()['cached'] and len(count)==1
    d.DECISION_CACHE.clear();monkeypatch.setattr(s,'_last_api',0)
    good.evidence[0].quote='made up'
    assert c.post('/api/decision/assess',json=req).status_code==422
