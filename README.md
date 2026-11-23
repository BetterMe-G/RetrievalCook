# RetrievalCook

A recipe recommender with ingredient search, an illustrated kitchen, and optional LLM support.

## Start with the sample recipes

Run from the repository root with Python 3.12:

```sh
cd retrievalcook
RECIPE_DATA=data/demo.json EMBEDDING_BACKEND=none python3 -m retrievalcook.server --port 8000
```

Open http://127.0.0.1:8000. The sample runs without an API key.

## Use the team dataset

Download the three source files from [RetrievalCook 50K](https://huggingface.co/datasets/tamako1912sjtu/retrieval-cook-50k) into `retrievalcook/data/raw/`. From `retrievalcook/`, run:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-data.txt -r requirements-rag.txt
.venv/bin/python scripts/audit_dataset.py --export
.venv/bin/python scripts/download_embedding.py
.venv/bin/python scripts/build_index.py
.venv/bin/python scripts/dev_server.py --port 8000
```

For optional LLM features, copy `.env.example` to `.env` inside `retrievalcook/` and configure your own API credentials locally.

## Verify

From `retrievalcook/`, run `python3 -m unittest discover -s tests -q` and `node tests/ui_smoke.cjs`.
