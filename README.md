# RetrievalCook

A recipe recommender with ingredient search, an illustrated kitchen, and optional LLM support.

## Recommendation algorithm

1. **Interpret the request.** Combine the ingredient basket, cooking time, dietary preferences, and shopping allowance with the user's message. The optional LLM parser also receives recent chat context to resolve follow-up requests.
2. **Retrieve candidates.** BM25 finds keyword matches, while local MiniLM embeddings capture semantic similarity. Reciprocal rank fusion combines the two rankings by summing `1 / (60 + rank)` for each list in which a recipe appears. The service supports BM25 alone when no vector index is configured.
3. **Apply constraints.** Reject recipes that violate ingredient exclusions, the time limit, vegetarian requirements, or the allowance for missing ingredients. Keep up to 100 eligible candidates in retrieval order.
4. **Rank the shortlist.** The rule score is `0.50 × relevance + 0.30 × ingredient coverage − 0.15 × missing ingredient ratio + 0.05 × rating quality`. Rating quality uses the average score and number of ratings, with a prior of 10 ratings at 3/5. This gives recipes with few ratings a more conservative score.
5. **Optionally rerank with an LLM.** With `ENABLE_LLM_RERANK=1`, the model reorders the top 20 rule-ranked candidates using recipe evidence and the user's preferences. The server validates that the model returns exactly those candidate IDs. The final selection also penalizes ingredient overlap to offer varied options.
6. **Explain the recommendations.** Generate a short reason for each selected recipe using the retrieved facts, including ingredients on hand and ingredients still needed. The card displays the original average rating, and recipe details can show up to two source reviews when the separate review file is available.

When no result survives, the service does not silently loosen the request. It distinguishes a structured infeasibility from a retrieval miss, a contradictory available/excluded ingredient, missing time metadata, and a lack of relevant recipes. For a genuine structured infeasibility it returns verified action cards containing the exact new limit, complete shopping list, and source recipe. Time and shopping changes remain separate trade-offs rather than being combined into an arbitrary cost. The web interface only applies an action after the user selects it.

When recipes are already feasible under a finite shopping allowance, `planning` groups complete shopping sets and lists the recipes each set supports without increasing that allowance.

The example configuration uses rule ranking. Set `ENABLE_LLM_INTENT=1`, `ENABLE_LLM_RERANK=1`, or `ENABLE_LLM_EXPLAIN=1` in your local `.env` to enable the corresponding features independently.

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
