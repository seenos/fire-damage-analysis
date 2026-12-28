"""Bundle a self-contained offline viewer. Local geometry is opt-in only."""
import sys,json
from project_paths import WEB
from web.agent import ROOT,read,PROFILES,SUPPLEMENT,evidence,TOOLS,ROUTING
from server import demo,details

def build(local=False):
    catalog={}
    for p in [*PROFILES,*SUPPLEMENT.values()]:
        if p.get('supplement'):
            use,wall,h=p['attrs']
        else:
            size,wall,_,use=[s.split(':')[1] for s in p['items']]
            h={'저층(1~2)':1,'중층(3~5)':3,'고층(6+)':6}[size]
        attrs=[use,wall,h]
        row=details(attrs)
        for t,data in row.items():
            data['answers']={k:evidence(attrs,t,k) for k in TOOLS}
        catalog['|'.join(map(str,attrs))]=row
    data={'catalog':catalog,'demo':demo(),'evaluation':read('evaluation.json'),'gisScope':read('gis-scope-evaluation.json'),'routing':ROUTING}
    if local:data['local']=read('local-map.json')
    html=(WEB/'index.html').read_text(encoding='utf8')
    html=html.replace('<link rel="stylesheet" href="/style.css">','<style>'+(WEB/'style.css').read_text(encoding='utf8')+'</style>')
    patterns=(ROOT/'patterns.html').read_text(encoding='utf8')
    verification=(ROOT/'verification.html').read_text(encoding='utf8')
    import base64
    html=html.replace('<a href="/patterns" target="_blank" rel="noopener">전체 패턴 비교 ↗</a>','<button id="compare">전체 패턴 비교</button><dialog id="panel"><button id="close">닫기</button><iframe title="전체 패턴" style="width:82vw;height:74vh;display:block;border:0"></iframe></dialog>')
    html=html.replace('<a id="verification-link" href="/verification" target="_blank" rel="noopener">전체 연구 검증과 근거 보기 ↗</a>', '<button id="verification-open" type="button">전체 연구 검증과 근거 보기</button><dialog id="verification-dialog"><button id="verification-close" type="button">닫기</button><iframe title="연구 검증" style="width:82vw;height:74vh;display:block;border:0"></iframe></dialog>')
    js=(WEB/'app.js').read_text(encoding='utf8')
    js=js[:js.index('async function api(')]+(WEB/'offline.js').read_text(encoding='utf8')+js[js.index('async function load('):]
    script='const snapshot='+json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+';\n'+js
    script+="\n$('panel').querySelector('iframe').src='data:text/html;charset=utf-8;base64,"+base64.b64encode(patterns.encode()).decode()+"';"
    script+="\n$('verification-dialog').querySelector('iframe').src='data:text/html;charset=utf-8;base64,"+base64.b64encode(verification.encode()).decode()+"';"
    script+="\n$('verification-open').onclick=()=>$('verification-dialog').showModal();$('verification-close').onclick=()=>$('verification-dialog').close();"
    html=html.replace('<script src="/app.js"></script>','<script>'+script+'</script>')
    (ROOT/('local-view.html' if local else 'demo.html')).write_text(html,newline='\n',encoding='utf8')
if __name__=='__main__':build('--local' in sys.argv)
