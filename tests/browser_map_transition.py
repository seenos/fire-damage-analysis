"""Opt-in Chrome fixture checks; loopback only, never external APIs."""
import os,sys,threading,subprocess
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from server import Handler,demo,details,read

class Fixture(Handler):
    def do_GET(self):
        if self.path.startswith('/fixture/'):
            action=self.path.split('/')[-1]
            if action in ('switch','failure'):
                self.server.mode=action
                self.server.release.clear()
                self.server.started.clear()
            elif action=='release':
                self.server.release.set()
            elif action=='started':
                return self.send({'started':self.server.started.is_set()})
            return self.send({'ok':True})
        if self.path=='/info':
            return self.send({'local':self.server.mode=='switch','solar':False,'live':False,'hub':False,
                              'evaluation':read('evaluation.json'),'gisScope':read('gis-scope-evaluation.json')})
        if self.path=='/map/local':
            return self.send([dict(**f,values=details(f['attrs'])) for f in demo()[:2][::-1]])
        if self.path=='/map/demo':
            self.server.started.set()
            if not self.server.release.wait(10):
                return self.send({'error':'fixture timeout'},code=502)
            if self.server.mode=='failure':
                return self.send({'error':'초기 지도 fixture 실패'},code=502)
        return super().do_GET()

if __name__=='__main__':
    with patch.dict(os.environ,{k:'' for k in ('UPSTAGE_API_KEY','VWORLD_API_KEY','DATA_GO_KR_API_KEY','BLDG_HUB_API_KEY')}):
        with ThreadingHTTPServer(('127.0.0.1',0),Fixture) as srv:
            srv.release=threading.Event()
            srv.started=threading.Event()
            srv.mode='switch'
            t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
            try:
                subprocess.run(['node',str(ROOT/'tests/browser_map_transition.cjs'),f'http://127.0.0.1:{srv.server_port}'],cwd=ROOT,check=True,timeout=90)
            finally:
                srv.release.set();srv.shutdown();t.join()
