import argparse
from dataclasses import asdict, dataclass
import json
import logging
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlsplit
from .pipeline import Pipeline, apply_conditions
from .models import Needs
from .pantry import BASIC_SEASONINGS
from .config import load_environment
from .conversation import validate_history
from .providers import Gateway, RemoteEmbedder, LLMReranker, LLMIntentParser, LLMExplainer

ROOT = Path(__file__).resolve().parent.parent
DISH_FILES = {name:name for name in ('spaghetti','pizza','salad','chicken','taco','pie','cupcake','seafood','lasagna','sandwich','steak','doughnut',
    'soup','rice','vegetables','fish','eggs','cake','bread','cookies','potato','noodles','tofu','smoothie','tomato_pasta','cream_pasta','pepper_pasta')}


@dataclass
class RuntimeState:
    pipeline: Pipeline | None = None
    error: str = ''


def build_pipeline():
    load_environment()
    gateway=Gateway() if os.environ.get('MODEL_BASE_URL') else None
    enabled=lambda name:os.environ.get(name)=='1'
    if any(enabled(k) for k in ('ENABLE_LLM_RERANK','ENABLE_LLM_INTENT','ENABLE_LLM_EXPLAIN')):
        if not gateway or not os.environ.get('CHAT_MODEL'):
            raise ValueError('LLM features require MODEL_BASE_URL and CHAT_MODEL')
    path=Path(os.environ.get('RECIPE_DATA',str(ROOT/'data/processed/recipes_50k.json')))
    if not path.is_file():
        raise ValueError('Recipe data is missing. Run the export script or explicitly set RECIPE_DATA=data/demo.json.')
    backend=os.environ.get('EMBEDDING_BACKEND','auto')
    if backend not in {'auto','local','remote','none'}:raise ValueError('Unknown EMBEDDING_BACKEND')
    model_dir=Path(os.environ.get('EMBEDDING_MODEL_DIR',str(ROOT/'models/minilm')))
    index_root=Path(os.environ.get('VECTOR_INDEX_DIR',str(ROOT/'data/indexes')))
    if backend=='auto':
        if gateway and os.environ.get('EMBEDDING_MODEL'):backend='remote'
        elif (model_dir/'model.onnx').exists() and any(index_root.glob('*/manifest.json')):backend='local'
        else:backend='none'
    embedder=None
    if backend=='local':
        from .embeddings import LocalEmbedder
        embedder=LocalEmbedder(model_dir)
    elif backend=='remote':
        if not gateway or not os.environ.get('EMBEDDING_MODEL'):raise ValueError('Remote embeddings require MODEL_BASE_URL and EMBEDDING_MODEL')
        embedder=RemoteEmbedder(gateway)
    return Pipeline(path,embedder=embedder,index_root=index_root if embedder else None,
        parser=LLMIntentParser(gateway) if enabled('ENABLE_LLM_INTENT') else None,
        explainer=LLMExplainer(gateway) if enabled('ENABLE_LLM_EXPLAIN') else None,
        reranker=LLMReranker(gateway) if enabled('ENABLE_LLM_RERANK') else None)



def handler_for(pipeline):
    state=pipeline if isinstance(pipeline,RuntimeState) else RuntimeState(pipeline=pipeline)
    class Handler(BaseHTTPRequestHandler):
        def respond(self,status,value):
            body=json.dumps(value,ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type','application/json; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers();self.wfile.write(body)

        def ready(self):
            if state.pipeline is not None:return True
            self.respond(503,{'status':'error' if state.error else 'loading',
                              'error':state.error or 'Loading recipe index. Please wait.'})
            return False

        def do_GET(self):
            url=urlsplit(self.path);path=url.path
            if path=='/api/health':
                if not self.ready():return
                active=state.pipeline
                steps=[len(r.steps) for r in active.recipes]
                return self.respond(200,{'status':'ok','api_version':2,'recipes':len(active.recipes),
                    'parser':type(active.parser).__name__,'assets_version':2,
                    'retrieval':'bm25+dense' if active.retriever.embedder else 'bm25',
                    'embedding_model':getattr(active.retriever.embedder,'identity',None),
                    'generation':'llm' if isinstance(active.explainer,LLMExplainer) else 'template',
                    'reranker':type(active.reranker).__name__,
                    'ingredient_count':len(active.catalog.items),'pantry_defaults':sorted(BASIC_SEASONINGS),
                    'step_range':[min(steps),max(steps)] if steps else [0,0],
                    'data_file':active.data_path.name,
                    'data_source':'food_com' if active.recipes and active.recipes[0].source=='food_com' else 'demo_or_custom'})
            if path=='/api/ingredients':
                if not self.ready():return
                query=parse_qs(url.query)
                try:
                    limit=int(query.get('limit',['20'])[0])
                    if not 1<=limit<=50:raise ValueError()
                except ValueError:return self.respond(400,{'error':'limit must be between 1 and 50'})
                category=query.get('category',['all'])[0]
                try:items=state.pipeline.catalog.search(query.get('q',[''])[0],limit,category)
                except ValueError as error:return self.respond(400,{'error':str(error)})
                return self.respond(200,{'items':items,'total':len(state.pipeline.catalog.items),
                                         'categories':state.pipeline.catalog.categories,'category':category})
            if path.startswith('/api/recipes/'):
                if not self.ready():return
                rid=path.removeprefix('/api/recipes/')
                record=next((r for r in state.pipeline.recipes if r.recipe_id==rid),None)
                if record is None:return self.respond(404,{'error':'Recipe not found'})
                payload=asdict(record)
                try:
                    from .reviews import recipe_reviews
                    payload['reviews']=recipe_reviews(ROOT/'data/processed/reviews_50k.parquet',rid) if record.source=='food_com' else []
                except Exception:
                    logging.exception('Review loading failed')
                    payload['reviews']=[];payload['reviews_unavailable']=True
                return self.respond(200,payload)
            assets={f'/assets/dishes/{key}.png':ROOT.parent/'pics'/(name+'.png') for key,name in DISH_FILES.items()}
            assets.update({f'/assets/avatars/{name}.jpeg':ROOT.parent/(name+'.jpeg') for name in ('retrievalcook','user')})
            if path in assets:
                try:body=assets[path].read_bytes()
                except FileNotFoundError:return self.respond(404,{'error':'Image not found'})
                mime='image/jpeg' if assets[path].suffix=='.jpeg' else 'image/png';cache='public, max-age=3600'
            else:
                files={'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),'/style.css':('style.css','text/css')}
                if path not in files:return self.respond(404,{'error':'Not found'})
                name,mime=files[path];body=(ROOT/'web'/name).read_bytes();cache='no-store'
                mime+='; charset=utf-8'
            self.send_response(200)
            self.send_header('Content-Type',mime);self.send_header('Cache-Control',cache)
            self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)

        def do_POST(self):
            if urlsplit(self.path).path!='/api/recommend':return self.respond(404,{'error':'Not found'})
            if not self.ready():return
            active=state.pipeline
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=65536:raise ValueError('Invalid request size')
                data=json.loads(self.rfile.read(length))
                if not isinstance(data,dict) or not isinstance(data.get('text',''),str):raise ValueError('Invalid request object or text')
                previous=data.get('previous')
                if previous is not None:
                    if not isinstance(previous,dict):raise ValueError('previous must be an object')
                    allowed={'available','excluded','pantry','max_minutes','max_missing','vegetarian','query'}
                    if set(previous)-allowed or not isinstance(previous.get('query',''),str):raise ValueError('Invalid previous state')
                    base=asdict(apply_conditions(Needs(),{k:v for k,v in previous.items() if k!='query'}))
                    base['query']=previous.get('query','');previous=base
                overrides=data.get('overrides')
                if overrides is not None and not isinstance(overrides,dict):raise ValueError('overrides must be an object')
                history=validate_history(data.get('history'))
                count=data.get('count',5)
                if type(count) is not int or not 1<=count<=10:raise ValueError('count must be between 1 and 10')
                if data.get('mode','hybrid') not in {'hybrid','bm25','dense'}:raise ValueError('Unknown retrieval mode')
                # Validate controls before entering the model/pipeline boundary.
                apply_conditions(Needs(),overrides)
            except (ValueError,TypeError,KeyError) as error:return self.respond(400,{'error':str(error)})
            try:result=active.recommend(data.get('text',''),previous,overrides,count,data.get('mode','hybrid'),history=history)
            except Exception:
                logging.exception('Recommendation failed')
                return self.respond(502,{'error':'Recommendation failed. Please retry; your ingredients and preferences are preserved.'})
            self.respond(200,result)
    return Handler


def main():
    # Use the project's installed model runtime even when an older launch command uses system Python.
    project_python=ROOT/'.venv/bin/python'
    if project_python.exists() and Path(sys.prefix)!=ROOT/'.venv':
        os.execv(str(project_python),[str(project_python),'-m','retrievalcook.server',*sys.argv[1:]])
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8000)
    args=parser.parse_args();state=RuntimeState()
    try:server=ThreadingHTTPServer(('127.0.0.1',args.port),handler_for(state))
    except OSError as error:
        raise SystemExit(f'无法启动本地服务（端口 {args.port}）：{error}')
    print(f'RetrievalCook: http://127.0.0.1:{args.port} — 正在加载真实食谱库',flush=True)
    def load():
        try:
            state.pipeline=build_pipeline()
            print(f'已就绪：{len(state.pipeline.recipes)} 道食谱，{len(state.pipeline.catalog.counts)} 种食材；数据文件 {state.pipeline.data_path.name}',flush=True)
        except Exception as error:
            logging.exception('Dataset initialization failed');state.error=str(error)
    Thread(target=load,daemon=True).start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()


if __name__=='__main__':main()
