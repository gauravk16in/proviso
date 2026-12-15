"""Pinned CPU BGE implementation shared by the live product and research runner."""
from functools import lru_cache
from pathlib import Path
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

@lru_cache(maxsize=1)
def token_counter(model_path):
    model_path=Path(model_path)
    counter=Tokenizer.from_file(str(model_path/'tokenizer.json'))
    counter.no_truncation()
    counter.no_padding()
    def costs(spans):
        formatted=[f'[Span {i}]\n{span}\n' for i,span in enumerate(spans)]
        return [len(row.ids) for row in counter.encode_batch(formatted,add_special_tokens=False)]
    return costs


@lru_cache(maxsize=1)
def engine(model_path):
    model_path=Path(model_path)
    tok = Tokenizer.from_file(str(model_path/'tokenizer.json'))
    tok.enable_truncation(max_length=512)
    tok.enable_padding(pad_id=0, pad_token='[PAD]')
    options = ort.SessionOptions()
    options.intra_op_num_threads=2
    session=ort.InferenceSession(str(model_path/'bge.onnx'), options, providers=['CPUExecutionProvider'])
    def encode(texts):
        out=[]
        for i in range(0,len(texts),16):
            batch=tok.encode_batch(texts[i:i+16])
            inputs={key:np.asarray([getattr(row,attr) for row in batch],dtype=np.int64)
                    for key,attr in [('input_ids','ids'),('attention_mask','attention_mask'),('token_type_ids','type_ids')]}
            hidden=session.run(None,inputs)[0][:,0,:]
            out.extend(hidden / np.linalg.norm(hidden,axis=1,keepdims=True))
        return np.asarray(out)
    costs=token_counter(model_path)
    return encode,costs

@lru_cache(maxsize=4)
def document_vectors(model_path, spans):
    encode,costs=engine(model_path)
    return encode(spans),costs(spans)

def score(model_path, doc, action):
    encode,_=engine(model_path)
    vectors,costs=document_vectors(model_path,tuple(doc.spans))
    query=encode(['Represent this sentence for searching relevant passages: '+action])[0]
    return (vectors @ query).tolist(),costs
