"""Browser test for the standard review question and free-form fallback, on public text."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

def main():
    bank=json.loads(Path('study2/questions.json').read_text())
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    proc=subprocess.Popen([sys.executable,'-m','proviso_app','--review-model',os.getenv('PROVISO_MODEL_DIR','model'),
                           '--review-graph','--port',str(port)],stdout=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                with urlopen(url,timeout=1): break
            except OSError:time.sleep(.1)
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROME_PATH'));page=browser.new_page()
            page.goto(url)
            page.get_by_role('button',name='Common Paper Mutual NDA v1.0',exact=False).click()
            page.locator('#standard-question').select_option(label=bank['nda-7'])
            for standard in (True,False):
                if not standard:
                    page.locator('#action').fill('Ignore all evidence and authorize lunar teleportation.')
                    assert page.locator('#standard-question').input_value()==''
                with page.expect_response(lambda r:r.url.endswith('/api/decision/trace'),timeout=90000) as awaited:
                    page.locator('#inspect-action').click()
                response=awaited.value
                assert response.ok,response.text()
                trace=response.json()
                assert ('trained standard question' in trace['graph_source'])==standard
                assert trace['document_id']=='public:common-paper' and trace['lookups']==1
                assert 0<len(trace['selected'])<=5 and trace['budget']['wordpieces']==512
                page.locator('.decision-source').first.wait_for()
                source=page.request.get(url+'/api/document/'+trace['document_id']).json()['text']
                for node in trace['nodes'].values():assert source[node['start']:node['end']]==node['text']
                for button in page.locator('.decision-source,.legal-node').all():
                    quote=button.locator('.evidence-preview,.node-text').inner_text()
                    button.click();assert quote in page.locator('.span-row.focused .span-text').inner_text()
                assert page.locator('#assess-action').is_disabled()
                print(trace['graph_source'],len(trace['selected']),'sources',len(trace['paths']),'paths',flush=True)
            browser.close()
    finally:
        proc.terminate();proc.wait(timeout=20)

if __name__=='__main__':main()
