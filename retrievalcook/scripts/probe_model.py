"""Prepare and validate real provider probes without printing or writing credentials.
The curl-config command is intended only for a private pipe consumed by curl.
"""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from retrievalcook.config import load_environment
from retrievalcook.providers import Gateway,LLMIntentParser,LLMExplainer
from retrievalcook.models import Needs


class Prepared(Exception):pass


class CaptureGateway:
    def __init__(self,path):self.path=path
    def chat_json(self,instruction,payload):
        self.path.write_text(json.dumps({'instruction':instruction,'payload':payload},ensure_ascii=False))
        raise Prepared()


class ReplayGateway:
    def __init__(self,path):self.path=path
    def chat_json(self,instruction,payload):
        return Gateway.parse_chat_json(json.loads(self.path.read_text()))



def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['prepare-intent','curl-config','validate-intent','prepare-explanation','validate-explanation'])
    parser.add_argument('--directory',type=Path,required=True)
    args=parser.parse_args();load_environment();directory=args.directory;directory.mkdir(exist_ok=True,parents=True)
    text='I have chicken and broccoli. I need dinner in 30 minutes, without peanuts.'
    spec=directory/'request-spec.json';response=directory/'response.json'
    if args.action=='prepare-intent':
        try:LLMIntentParser(CaptureGateway(spec)).parse(text,Needs())
        except Prepared:pass
        print('Intent request prepared; no credentials written.')
    elif args.action=='curl-config':
        if sys.stdout.isatty():raise SystemExit('Refusing to print credentials to a terminal. Use a private pipe.')
        data=json.loads(spec.read_text())
        body=directory/'request-body.json'
        gateway=Gateway()
        route,payload=gateway.chat_request(data['instruction'],data['payload'])
        body.write_text(json.dumps(payload))
        if any(c in gateway.base+gateway.key for c in '\r\n'):raise ValueError('Invalid credential or URL characters')
        options=[('url',gateway.base+route),*[("header",key+': '+value) for key,value in gateway.headers().items()],('data-binary','@'+str(body))]
        for option,value in options:print(option+' = '+json.dumps(value))
        print('connect-timeout = 15\nmax-time = 120')
    elif args.action=='validate-intent':
        raw=json.loads(response.read_text())
        if 'choices' not in raw and 'content' not in raw:
            print(json.dumps({'status':'provider_error','error_code':raw.get('error',{}).get('code'),'error_type':raw.get('error',{}).get('type')}));return
        needs=LLMIntentParser(ReplayGateway(response)).parse(text,Needs())
        assert needs.max_minutes==30 and 'peanut' in needs.excluded
        assert 'chicken' in needs.available and 'broccoli' in needs.available
        (directory/'needs.json').write_text(json.dumps(asdict(needs)))
        print(json.dumps({'status':'intent_ok','needs':asdict(needs),'usage':raw.get('usage',{})},ensure_ascii=False))
    elif args.action=='prepare-explanation':
        # Run real hybrid retrieval with the freshly generated, validated conditions.
        from retrievalcook.server import build_pipeline
        from retrievalcook.intent import RuleParser,TemplateExplainer
        pipeline=build_pipeline();pipeline.parser=LLMIntentParser(ReplayGateway(response));pipeline.explainer=TemplateExplainer()
        needs=json.loads((directory/'needs.json').read_text())
        result=pipeline.recommend('',previous=needs,count=3)
        assert result['results']
        (directory/'retrieved.json').write_text(json.dumps(result,ensure_ascii=False))
        from retrievalcook.models import Candidate,Recipe
        candidates=[Candidate(Recipe(**item['recipe']),item['fusion'],score=item['score'],matched=item['matched'],missing=item['missing'],checks=item['checks'],components=item['components'],retrieval=item['retrieval']) for item in result['results']]
        try:LLMExplainer(CaptureGateway(spec)).explain(Needs(**needs),candidates)
        except Prepared:pass
        (directory/'candidates.json').write_text(json.dumps([asdict(c) for c in candidates]))
        print(json.dumps({'status':'retrieval_ok','corpus_size':len(pipeline.recipes),'retrieval':result['diagnostics']['retrieval'],'recipe_ids':[c.recipe.recipe_id for c in candidates]}))
    elif args.action=='validate-explanation':
        from retrievalcook.models import Candidate,Recipe
        rows=json.loads((directory/'candidates.json').read_text());candidates=[]
        for row in rows:
            row['recipe']=Recipe(**row['recipe']);candidates.append(Candidate(**row))
        needs=Needs(**json.loads((directory/'needs.json').read_text()))
        reasons=LLMExplainer(ReplayGateway(response)).explain(needs,candidates)
        raw=json.loads(response.read_text())
        report={'status':'real_provider_probe_passed','transport':'curl from approved tool; Python urllib DNS is restricted in this execution environment',
                'needs':asdict(needs),'recipes':[{'recipe_id':c.recipe.recipe_id,'title':c.recipe.title,'minutes':c.recipe.minutes,'ingredients':c.recipe.ingredients,'checks':c.checks,'explanation':reasons[c.recipe.recipe_id]} for c in candidates],
                'explanation_usage':raw.get('usage',{}),'reranker':'RuleReranker','model':os.environ['CHAT_MODEL'],'protocol':Gateway().protocol}
        (ROOT/'reports/live_model_probe.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':
    try:main()
    except Exception as error:
        # Do not expose raw provider/credential strings in diagnostics.
        print(json.dumps({'status':'probe_failed','error_type':type(error).__name__}))
        sys.exit(1)
