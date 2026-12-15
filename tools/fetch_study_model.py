"""Fetch and verify the two public BGE artifacts used for frozen CPU scoring."""
import hashlib
from pathlib import Path
import tempfile
from urllib.request import urlopen
import shutil

BASE='https://huggingface.co/Xenova/bge-small-en-v1.5/resolve/ea104dacec62c0de699686887e3f920caeb4f3e3/'
FILES=[
    ('onnx/model_quantized.onnx','bge.onnx','6c9c6101a956d62dfb5e7190c538226c0c5bb9cb27b651234b6df063ee7dbfe4'),
    ('tokenizer.json','tokenizer.json','d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66'),
]

def checksum(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def main():
    folder=Path('model')
    folder.mkdir(exist_ok=True)
    for upstream,name,expected in FILES:
        output=folder/name
        if output.exists():
            if checksum(output)!=expected: raise ValueError(f'An unrelated file exists at {output}')
            continue
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            part=Path(tmp)/name
            with urlopen(BASE+upstream,timeout=90) as src, part.open('wb') as dest:
                shutil.copyfileobj(src,dest)
            if checksum(part)!=expected: raise ValueError(f'Wrong digest for {name}')
            part.replace(output)
        print('Verified',output)

if __name__=='__main__':
    main()
