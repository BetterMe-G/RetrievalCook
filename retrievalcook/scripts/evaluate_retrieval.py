"""Real-corpus retrieval comparison. Handwritten smoke queries are not gold relevance labels."""
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from retrievalcook.embeddings import LocalEmbedder
from retrievalcook.server import build_pipeline

REQUESTS=[
    {'text':'A quick poultry dinner with rice','overrides':{'available':['chicken','rice'],'max_minutes':30}},
    {'text':'A meat-free dinner with mushrooms and greens','overrides':{'available':['mushroom','spinach'],'vegetarian':True,'max_minutes':30}},
    {'text':'A warm, comforting bowl for a cold evening','overrides':{'max_minutes':45}},
    {'text':'Something crunchy and fresh with a tangy dressing','overrides':{'max_minutes':20}},
    {'text':'A sweet treat to use up ripe bananas','overrides':{'available':['banana']}},
    {'text':'A filling supper with beans and vegetables','overrides':{'available':['black beans','carrot'],'vegetarian':True}},
    {'text':'Fish for a quick weeknight meal','overrides':{'available':['salmon'],'max_minutes':30}},
    {'text':'Nothing spicy and no peanuts','overrides':{'available':['chicken'],'excluded':['peanut','chili'],'max_minutes':30}},
    {'text':'','overrides':{'max_minutes':0}},
]


def main():
    # Isolate retrieval: do not spend chat API calls in a retrieval comparison.
    for key in ['ENABLE_LLM_INTENT','ENABLE_LLM_EXPLAIN','ENABLE_LLM_RERANK']:os.environ[key]='0'
    calls=[];original=LocalEmbedder.encode
    def tracked(self,texts):
        calls.append(len(texts));return original(self,texts)
    with patch.object(LocalEmbedder,'encode',tracked):
        start=time.perf_counter();pipeline=build_pipeline();startup=time.perf_counter()-start
        if not pipeline.retriever.dense_index:raise ValueError('Build the real vector index before evaluation')
        assert calls==[], 'Serving re-encoded the corpus instead of loading the cache'
        outputs=[]
        for request in REQUESTS:
            comparison={}
            for mode in ['bm25','dense','hybrid']:
                start=time.perf_counter();result=pipeline.recommend(**request,count=5,mode=mode)
                elapsed=time.perf_counter()-start
                assert all(all(candidate['checks'].values()) for candidate in result['results'])
                comparison[mode]={'seconds':elapsed,'needs':result['needs'],'diagnostics':result['diagnostics'],
                    'results':[{'recipe_id':c['recipe']['recipe_id'],'title':c['recipe']['title'],'minutes':c['recipe']['minutes'],
                                'steps':len(c['recipe']['steps']),'matched':c['matched'],'missing':c['missing'],
                                'score':c['score'],'retrieval':c['retrieval'],'explanation':c['explanation']} for c in result['results']]}
            outputs.append({'request':request,'comparison':comparison})
            print('Compared BM25 / dense / hybrid:',request['text'] or '(no-solution case)',flush=True)
        assert all(count==1 for count in calls),'Corpus embeddings were recomputed during retrieval'
        # A second construction proves persistent cache loading rather than in-memory reuse.
        query_encode_calls=len(calls)
        calls.clear();start=time.perf_counter();second=build_pipeline();reload_seconds=time.perf_counter()-start
        assert calls==[]
        report={'corpus_size':len(pipeline.recipes),'embedding':pipeline.retriever.embedder.identity,
                'vector_index':pipeline.retriever.dense_index.manifest,'startup_seconds':startup,
                'second_startup_seconds':reload_seconds,'corpus_encode_calls_on_startup':0,'query_encode_calls':query_encode_calls,
                'generation':type(pipeline.explainer).__name__,'reranker':type(pipeline.reranker).__name__,
                'scope':'Handwritten smoke queries and constrained comparisons, not a labeled relevance benchmark. No browser/live-port verification.',
                'results':outputs}
        path=ROOT/'reports/retrieval_comparison.json';path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps({'report':str(path),'recipes':len(pipeline.recipes),'startup_seconds':startup,
                         'second_startup_seconds':reload_seconds,'corpus_encode_calls_on_startup':0,
                         'generation':report['generation']},indent=2))


if __name__=='__main__':main()
