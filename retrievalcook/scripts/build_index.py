"""Offline embedding build; defaults to the full 50K collection."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from retrievalcook.models import Recipe
from retrievalcook.config import load_environment
from retrievalcook.ingredients import normalize
import os
from retrievalcook.embeddings import LocalEmbedder,file_sha256
from retrievalcook.vector_index import build_index


def main():
    load_environment()
    parser=argparse.ArgumentParser()
    parser.add_argument('--data',type=Path,default=Path(os.environ.get('RECIPE_DATA',str(ROOT/'data/processed/recipes_50k.json'))))
    parser.add_argument('--model',type=Path,default=Path(os.environ.get('EMBEDDING_MODEL_DIR',str(ROOT/'models/minilm'))))
    parser.add_argument('--output',type=Path,default=Path(os.environ.get('VECTOR_INDEX_DIR',str(ROOT/'data/indexes'))))
    parser.add_argument('--batch-size',type=int,default=32)
    parser.add_argument('--backend',choices=['local','remote'],default='local')
    parser.add_argument('--threads',type=int,default=4)
    args=parser.parse_args()
    load_environment()
    recipes=[Recipe(**row) for row in json.loads(args.data.read_text())]
    for recipe in recipes:recipe.ingredients=sorted(set(normalize(x) for x in recipe.ingredients))
    if args.backend=='local':embedder=LocalEmbedder(args.model,args.threads)
    else:
        from retrievalcook.providers import Gateway,RemoteEmbedder
        embedder=RemoteEmbedder(Gateway())
    start=time.monotonic();last=[0]
    def progress(done,total):
        now=time.monotonic()
        if now-last[0]>=10 or done==total:
            print(f'Embedding {done:,}/{total:,} ({done/total:.1%}); elapsed {now-start:.1f}s',flush=True);last[0]=now
    folder,built=build_index(recipes,embedder,args.output,args.batch_size,progress)
    manifest_path=folder/'manifest.json'
    manifest=json.loads(manifest_path.read_text())
    source_manifest=args.data.parent/'manifest.json'
    source=json.loads(source_manifest.read_text()) if source_manifest.exists() else {}
    manifest['source']={'data_file':args.data.name,'data_sha256':file_sha256(args.data),'revision':source.get('revision')}
    temporary=folder/'manifest.json.tmp'
    temporary.write_text(json.dumps(manifest,indent=2)+'\n');temporary.replace(manifest_path)
    print(json.dumps({'index':str(folder),'built':built,'recipes':len(recipes),'seconds':time.monotonic()-start},indent=2),flush=True)


if __name__=='__main__':main()
