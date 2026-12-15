"""Start an isolated Docker database and run the requested Python module against it."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen
from uuid import uuid4

def main():
    if len(sys.argv)<2:
        raise SystemExit('Usage: python tools/run_study_db.py MODULE [ARGS]')
    # v0.5.0 supports Linux AMD64 and ARM64. Use an immutable platform manifest.
    import platform
    machine=platform.machine().lower()
    digests={'x86_64':'9d946e9ff1cbd77bba85a1927a724afb7d4e52a605cd3dc23ac3b39e189a920d',
             'amd64':'9d946e9ff1cbd77bba85a1927a724afb7d4e52a605cd3dc23ac3b39e189a920d',
             'aarch64':'dc2a99a4263e6d00f725017dc243073b512b8ac4117de605296e511fd9bc8fd1',
             'arm64':'dc2a99a4263e6d00f725017dc243073b512b8ac4117de605296e511fd9bc8fd1'}
    if machine not in digests: raise SystemExit('Unsupported Docker platform')
    image='ghcr.io/hydra-db/hydradb@sha256:'+digests[machine]
    with tempfile.TemporaryDirectory(prefix='proviso-storage-') as tmp:
        token=Path(tmp)/'auth-token'
        token.touch(mode=0o600)
        token.write_text(secrets.token_hex(32))
        name='proviso-study-'+uuid4().hex[:10]
        command=['docker','run','-d','--rm','--name',name,'-p','127.0.0.1:7687:7687','-p','127.0.0.1::9090','--volume','/data',
                 '--mount',f'type=bind,src={token.resolve()},dst=/run/secrets/auth-token,readonly',
                 '-e','CLOUD_PROVIDER=local','-e','LOCAL_PATH=/data','-e','GRAPH_NAMESPACE=default',
                 '-e','GRAPH_ID=default','-e','GRAPH_CELL_ID=cell-0','-e','GRAPH_CELLS=cell-0','-e','GRAPH_NODE_ID=node-0',
                 '-e','GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687','-e','GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687',
                 '-e','GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token','-e','GRAPH_ALLOW_PLAINTEXT=true',
                 '-e','GRAPH_USAGE_REPORT_ENABLED=false',image]
        subprocess.run(command,check=True,stdout=subprocess.DEVNULL)
        try:
            address=subprocess.check_output(['docker','port',name,'9090/tcp'],text=True).strip()
            for _ in range(100):
                try:
                    with urlopen('http://'+address+'/readyz',timeout=1) as response:
                        if response.status==200: break
                except OSError: time.sleep(.3)
            else: raise RuntimeError('Database readiness timed out')
            subprocess.run([sys.executable,'-m',*sys.argv[1:]],check=True,
                           env=dict(os.environ,PROVISO_DB_TOKEN_FILE=str(token)))
        finally:
            subprocess.run(['docker','stop',name],check=False,stdout=subprocess.DEVNULL)

if __name__=='__main__':
    main()
