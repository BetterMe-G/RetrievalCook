"""Read local configuration without shell evaluation and never print credentials."""
import os
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]


def load_environment(path=None):
    path=Path(path) if path else ROOT/'.env'
    if not path.exists():return
    allowed={'MODEL_BASE_URL','MODEL_API_KEY','MODEL_PROTOCOL','CHAT_MODEL','CHAT_MAX_TOKENS','CHAT_EFFORT','EMBEDDING_MODEL','EMBEDDING_REVISION',
             'EMBEDDING_BACKEND','EMBEDDING_MODEL_DIR','VECTOR_INDEX_DIR','RECIPE_DATA',
             'ENABLE_LLM_INTENT','ENABLE_LLM_EXPLAIN','ENABLE_LLM_RERANK'}
    for line in path.read_text().splitlines():
        line=line.strip()
        if not line or line.startswith('#') or '=' not in line:continue
        key,value=line.removeprefix('export ').split('=',1);key=key.strip();value=value.strip()
        if key not in allowed:continue
        if len(value)>=2 and value[0]==value[-1] and value[0] in {'"',"'"}:value=value[1:-1]
        if value:os.environ.setdefault(key,value)
