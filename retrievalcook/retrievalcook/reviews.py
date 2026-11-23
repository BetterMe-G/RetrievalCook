"""At most two source reviews per detail view; never load reviews into retrieval."""
from functools import lru_cache
from pathlib import Path
import re


def choose_reviews(rows):
    seen = set()
    useful = []
    for row in rows:
        text = row.get('review') or ''
        key = ' '.join(text.split()).casefold()
        if key in seen or key in {'', 'null'} or not 40 <= len(text) <= 1500 or len(text.split()) < 8:
            continue
        seen.add(key)
        specificity = len(set(re.findall(r'\b(?:flavor|texture|tender|crispy|salty|sweet|easy|difficult|bake|cook|simmer|roast|added|replaced|instead|omitted)\b', key)))
        useful.append((specificity, min(len(text), 600), row))
    useful.sort(key=lambda item: (-item[0], -item[1], item[2].get('date', ''), item[2].get('user_id', '')))
    if not useful:
        return []
    chosen = [useful[0][2]]
    rest = [item[2] for item in useful[1:]]
    # Include a concrete lower-rated experience when available, rather than selecting only praise.
    alternatives = [row for row in rest if 0 < (row.get('rating') or 0) <= 3] if not 0 < (chosen[0].get('rating') or 0) <= 3 else []
    if rest:
        chosen.append((alternatives or rest)[0])
    return [{key: row.get(key) for key in ('user_id', 'date', 'rating', 'review')} for row in chosen]


@lru_cache(maxsize=128)
def _load(path, modified, recipe_id):
    import pyarrow.parquet as pq
    rows = pq.read_table(path, filters=[('recipe_id', '=', recipe_id)]).to_pylist()
    return choose_reviews(rows)


def recipe_reviews(path, recipe_id):
    path = Path(path)
    if not path.is_file():
        return []
    return _load(str(path), path.stat().st_mtime_ns, recipe_id)
