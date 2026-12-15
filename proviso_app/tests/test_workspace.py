"""Offline tests: no HydraDB, embedding model, or Gemini network requests."""
import json
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from proviso_app import server as s


@pytest.fixture
def fixture(monkeypatch, tmp_path):
    text = ('1. Definitions\n“Confidential Information” means all non-public information.\n'
            '2. Disclosure obligations\n2.1 The Recipient may share information with its employees.\n'
            '2.2 Professional advisers may receive information subject to confidentiality.\n'
            '3. Return of Information\n3.1 Return or destroy information at termination.')
    dataset = tmp_path/'data'/'contract-nli'; dataset.mkdir(parents=True)
    (dataset/'dev.json').write_text(json.dumps({'documents':[{'id':7,'text':text,'file_name':'Example NDA.txt','spans':s.segment_text(text),'annotation_sets':[{'annotations':{'x':{'choice':'Contradiction','spans':[6]}}}]}], 'labels':{'x':{'hypothesis':'Confidential information may be shared with employees.'}}}))
    (tmp_path/'runs').mkdir()
    monkeypatch.setattr(s,'ROOT',tmp_path); monkeypatch.setattr(s,'UPLOADS',tmp_path/'workspace'/'contracts')
    s.dataset.cache_clear(); s.TRACES.clear(); s._ANSWER_CACHE.clear()
    monkeypatch.setattr(s,'ensure_index',AsyncMock())
    monkeypatch.setattr(s,'score_spans',lambda doc,question:[.60,.20,.92,.91,.50,.77,.75][:len(doc.offsets)])
    monkeypatch.setattr(s,'graph_paths',AsyncMock(return_value=[(2,'HAS_SUBCLAUSE',4)]))
    monkeypatch.setenv('PROVISO_ENABLE_GEMINI','0')
    yield TestClient(s.app)
    s.dataset.cache_clear(); s.TRACES.clear()


def test_rerank():
    scores=[.92,.91,.77,.75,.73,.50]
    rank, graph, adjusted=s.rerank(scores,[(0,'HAS_SUBCLAUSE',5)],.75)
    assert rank[:5]==[0,1,2,3,4]
    assert graph[:5]==[0,1,5,2,3]
    assert adjusted[5]==pytest.approx(.815)
    assert scores[5]==.50


def test_offsets():
    text='1. Terms\n\nConfidential information means private material.\n'+('long clause '*300)
    offsets=s.segment_text(text)
    assert all(0<=a<b<=len(text) and b-a<=1400 for a,b in offsets)
    assert all(offsets[i][1]<=offsets[i+1][0] for i in range(len(offsets)-1))
    assert text[offsets[0][0]:offsets[0][1]]=='1. Terms'


def test_offline_routes(fixture):
    c=fixture
    assert c.get('/').status_code==200
    assert c.get('/static/app.js').status_code==200
    assert c.get('/api/config').json()['gemini_enabled'] is False
    assert len(c.get('/api/documents').json())==2
    doc=c.get('/api/document/dev:7').json()
    assert 'annotation_sets' not in doc
    assert all(doc['text'][x['start']:x['end']]==x['text'] for x in doc['spans'])
    t=c.post('/api/trace',json={'document_id':'dev:7','question':'May information be shared?','mode':'frozen'})
    assert t.status_code==200,t.text
    r=t.json(); assert r['paths']==[[2,'HAS_SUBCLAUSE',4]] and r['changed']
    assert c.post('/api/answer',json={'trace_id':r['trace_id']}).status_code==403
    assert c.get('/api/benchmark').json()=={}
    assert c.post('/api/trace',headers={'Origin':'https://example.com'},json={}).status_code==403


def test_upload(fixture):
    c=fixture
    body=b'1. Confidential Information\nThe parties agree to protect all confidential information.'
    r=c.post('/api/upload?name=test.txt',content=body,headers={'Content-Type':'application/octet-stream'})
    assert r.status_code==200,r.text
    d=c.get('/api/document/'+r.json()['id']).json()
    assert d['source']=='Local upload' and d['text']==body.decode()
    assert len(c.get('/api/documents').json())==3
    assert c.post('/api/upload?name=test.exe',content=body,headers={'Content-Type':'application/octet-stream'}).status_code==400


def test_mock_answer(fixture,monkeypatch):
    c=fixture
    r=c.post('/api/trace',json={'document_id':'dev:7','question':'May information be shared?'}).json()
    monkeypatch.setenv('PROVISO_ENABLE_GEMINI','1');monkeypatch.setenv('GEMINI_API_KEY','mock-not-a-real-key')
    monkeypatch.setattr(s,'answer_one',AsyncMock(return_value={'label':'Entailment','citations':[2,999], 'explanation':'Synthetic test.', 'input_tokens':100,'output_tokens':10,'api_latency_s':1.0,'estimated_cost_usd':.000055,'cached':False}))
    ans=c.post('/api/answer',json={'trace_id':r['trace_id'],'method':'Both'}).json()
    assert set(ans['results'])=={'Vector','Proviso'}
    assert not ans['results']['Vector']['valid_citations']


def test_pdf_upload_parser():
    import io
    pytest.importorskip('reportlab')
    from reportlab.pdfgen import canvas
    stream = io.BytesIO()
    pdf = canvas.Canvas(stream)
    pdf.drawString(60, 750, 'Confidential information shall be protected by the receiving party.')
    pdf.save()
    text, offsets = s.parse_upload('example.pdf', stream.getvalue())
    assert 'Confidential information' in text and offsets
