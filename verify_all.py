"""Offline release gate: tests + real loopback HTTP smoke. No external API calls."""
import http.client,json,os,shutil,subprocess,sys,threading
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
ROOT=Path(__file__).resolve().parent

def main():
    # Child interpreters must inherit UTF-8 mode even on Korean Windows.
    env=os.environ.copy();env["PYTHONUTF8"]="1"
    for argv in ([sys.executable,'-m','unittest','discover','-v','-s','tests','-t','.'],[sys.executable,'baseline/verify.py','-v']):subprocess.run(argv,cwd=ROOT,check=True,env=env)
    import server
    # Force offline even on machines with keys. .env is not changed.
    with patch.dict(os.environ,{'UPSTAGE_API_KEY':'','VWORLD_API_KEY':'','DATA_GO_KR_API_KEY':'','BLDG_HUB_API_KEY':''}):
        with ThreadingHTTPServer(('127.0.0.1',0),server.Handler) as httpd:
            t=threading.Thread(target=httpd.serve_forever,daemon=True);t.start()
            port=httpd.server_port
            try:
                def call(path,body=None):
                    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=10)
                    try:
                        kwargs={} if body is None else {'body':json.dumps(body).encode(),'headers':{'Content-Type':'application/json','Origin':f'http://127.0.0.1:{port}'}}
                        conn.request('GET' if body is None else 'POST',path,**kwargs);r=conn.getresponse();return r.status,r.read()
                    finally:conn.close()
                for path in ['/','/app.js','/style.css','/patterns','/verification','/info','/map/demo']:assert call(path)[0]==200,path
                info=json.loads(call('/info')[1]);assert not info['live'] and not info['solar']
                rows=json.loads(call('/map/demo')[1]);assert len(rows)==48
                assert rows[0]['values']['prop']['rank']==94 and rows[0]['values']['cas']['rank']==51.8
                assert b'FIRE LAB' in call('/verification')[1]
                assert call('/.env')[0]==404 and call('/config.py')[0]==404
                for target,rank in [('prop','94.0'),('cas','51.8')]:
                    code,body=call('/ask',dict(source='demo',id=0,target=target,question='순위'));data=json.loads(body);assert code==200 and rank in data['lines'][0]
                assert call('/live/search',{'q':'조치원역'})[0]==502
                assert call('/live/map')[0]==404
            finally:httpd.shutdown();t.join()
    if not shutil.which('node'):
        print('PARTIAL: Python and HTTP checks passed; 2 Node.js dispatcher tests skipped (Node.js not installed).')
    else:
        print('PASS: offline release checks and real HTTP demo; live external APIs are separate (verify_live.py).')

if __name__=='__main__':main()
