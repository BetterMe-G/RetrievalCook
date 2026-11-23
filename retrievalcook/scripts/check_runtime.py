"""Check production handlers against the full dataset without binding a network port."""
import io
import json
from pathlib import Path
import sys
import time
from urllib.parse import quote

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from retrievalcook.server import build_pipeline,handler_for


class Socket:
    def __init__(self,request):self.request=io.BytesIO(request);self.output=bytearray()
    def makefile(self,*args):return self.request
    def sendall(self,data):self.output.extend(data)


def main():
    start=time.perf_counter();pipeline=build_pipeline();startup=time.perf_counter()-start
    handler=handler_for(pipeline);handler.log_message=lambda *args:None
    def request(path,payload=None):
        body=json.dumps(payload,ensure_ascii=False).encode() if payload is not None else b''
        method='POST' if payload is not None else 'GET'
        raw=f'{method} {quote(path,safe="/?=&")} HTTP/1.0\r\nContent-Length: {len(body)}\r\n\r\n'.encode()+body
        socket=Socket(raw);handler(socket,('127.0.0.1',1234),object())
        head,body=bytes(socket.output).split(b'\r\n\r\n',1)
        assert head.split()[1]==b'200',(path,head,body)
        return json.loads(body)
    health=request('/api/health');assert health['recipes']==50000,health
    full=request('/api/recipes/156102');assert len(full['steps'])==9
    catalogs={q:request('/api/ingredients?q='+q+'&limit=5') for q in ['牛肉','胡萝卜','牛奶','鸡胸肉','salmon','香菇']}
    assert all(result['items'] for result in catalogs.values())
    checks=[]
    for text,available in [('我有胡萝卜和牛肉',['carrot','beef']),('我有牛奶和燕麦',['milk','oats']),('我有三文鱼',['salmon'])]:
        start=time.perf_counter()
        output=request('/api/recommend',{'text':text,'overrides':{'available':available,'max_missing':None,'max_minutes':60},'count':4})
        elapsed=time.perf_counter()-start
        assert output['results'],text
        assert output['diagnostics']['corpus_size']==50000
        for result in output['results']:
            assert all(result['checks'].values())
            assert result['recipe']['steps']==next(r.steps for r in pipeline.recipes if r.recipe_id==result['recipe']['recipe_id'])
        checks.append({'text':text,'seconds':elapsed,'results':[{'id':r['recipe']['recipe_id'],'title':r['recipe']['title'],'steps':len(r['recipe']['steps']),'matched':r['matched']} for r in output['results']]})
    report={'verification':'Production HTTP handlers with in-memory sockets, not a bound service or browser.',
            'startup_seconds':startup,'health':health,'full_recipe_example':{'id':full['recipe_id'],'steps':len(full['steps'])},'catalogs':catalogs,'queries':checks}
    path=ROOT/'reports/real_handler_check.json';path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'health':health,'startup_seconds':startup,'catalog_queries':list(catalogs),'query_step_counts':[[r['steps'] for r in check['results']] for check in checks]},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
