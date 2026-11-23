"""Explicit mapping from the fixed Food.com canonical schema; no factual enrichment."""
from .ingredients import normalize


def adapt_record(row):
    return {
        'recipe_id':str(row['recipe_id']), 'title':row['name'],
        'ingredients':sorted(set(normalize(x) for x in row['ingredients_normalized'])),
        'ingredients_raw':list(row['ingredients_raw']),
        'steps':list(row['steps']), 'minutes':row['minutes'], 'tags':list(row['tags']),
        'description':row['description'] or '', 'source_url':None,
        'rating_mean':row['rating_avg'],'rating_count':row['rating_count'],
        'ingredient_amounts':{}, 'retrieval_text':row['retrieval_text'], 'source':row['source'],
    }
