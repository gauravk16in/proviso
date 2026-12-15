"""Encode a fixed, label-blind document sample with quantized BGE on CPU."""
import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('split', choices=['train','dev'])
    p.add_argument('--data', type=Path, required=True)
    p.add_argument('--model', type=Path, required=True)
    p.add_argument('--limit', type=int, default=0)
    p.add_argument('--output',type=Path,help='Optional separate score-cache destination')
    args = p.parse_args()
    path = args.data / (args.split + '.json')
    raw = path.read_bytes()
    data = json.loads(raw)
    docs = sorted(data['documents'],key=lambda d:digest(str(d['id']).encode()))
    docs = docs[:args.limit or len(docs)]
    from proviso_app.bge_cpu import engine
    encode,token_costs=engine(args.model)
    labels=list(data['labels'])
    q=encode(['Represent this sentence for searching relevant passages: '+data['labels'][key]['hypothesis'] for key in labels])
    # Count actual wordpieces for formatted evidence with no truncation/padding.
    records=[]
    for d in docs:
        spans=[d['text'][a:b] for a,b in d['spans']]
        start=time.perf_counter()
        scores=q @ encode(spans).T
        elapsed=time.perf_counter()-start
        costs=token_costs(spans)
        records.append(dict(id=d['id'],scores=scores.tolist(),costs=costs,encode_seconds=elapsed))
    result=dict(split=args.split,sha256=digest(raw),model_sha256=digest((args.model/'bge.onnx').read_bytes()),tokenizer_sha256=digest((args.model/'tokenizer.json').read_bytes()),labels=labels,records=records)
    import gzip
    with gzip.open(args.output or Path('study')/(args.split+'-scores.json.gz'),'wt') as f: json.dump(result,f,separators=(',',':'))
    print(args.split,len(docs),'documents encoded',flush=True)


if __name__=='__main__':
    main()
