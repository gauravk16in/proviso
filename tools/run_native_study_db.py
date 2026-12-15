"""Local isolated test harness; launch the DB and a command in the same process namespace."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen
root=Path.cwd()
image=Path(os.environ["PROVISO_NATIVE_HYDRA"]).resolve()
app=root
with tempfile.TemporaryDirectory(prefix='proviso-hydra-') as temporary:
    data=Path(temporary)
    (data/"db").mkdir()
    token=data/'auth-token'
    token.touch(mode=0o600)
    token.write_text(secrets.token_hex(32))
    env=dict(os.environ,LD_LIBRARY_PATH=str(image),CLOUD_PROVIDER='local',LOCAL_PATH=str(data/'db'),GRAPH_DATA_PATH='graph',
        GRAPH_NAMESPACE='default',GRAPH_ID='default',GRAPH_CELL_ID='cell-0',GRAPH_CELLS='cell-0',GRAPH_NODE_ID='node-0',
        GRAPH_BOLT_ADDR='127.0.0.1:7687',GRAPH_HTTP_ADDR='127.0.0.1:8443',GRAPH_HTTP_INTERNAL_ADDR='127.0.0.1:8444',GRAPH_ADMIN_ADDR='127.0.0.1:9090',
        GRAPH_BOLT_INTERNAL_ADDR='127.0.0.1:7688',GRAPH_ADVERTISED_BOLT_ADDR='127.0.0.1:7687',GRAPH_BOLT_NODE_ADDRESSES='node-0=127.0.0.1:7687',
        GRAPH_AUTH_TOKEN_FILE=str(token),GRAPH_ALLOW_PLAINTEXT='true',GRAPH_USAGE_REPORT_ENABLED='false',PROVISO_DB_TOKEN_FILE=str(token))
    with (data/'server.log').open('w+') as log:
        proc=subprocess.Popen([image/'usr/local/bin/graph-node'],cwd=data,env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            for _ in range(120):
                if proc.poll() is not None: break
                try:
                    with urlopen('http://127.0.0.1:9090/readyz',timeout=1) as res:
                        if res.status==200: break
                except OSError: time.sleep(.25)
            else: raise RuntimeError('HydraDB readiness timed out')
            if proc.poll() is not None:
                log.seek(0); raise RuntimeError(log.read()[-3000:])
            subprocess.run([sys.executable,'-m',*sys.argv[1:]],cwd=app,env=env,check=True)
        finally:
            proc.terminate();proc.wait(timeout=30)
