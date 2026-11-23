"""Audit all records without modifying source data; optionally export the runtime view.
Run from the project root: .venv/bin/python scripts/audit_dataset.py --export
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import random
import re
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
REVISION = 'a35aec8d6ec47f626aba9017357de55ee2fd45d2'


def audit(raw, output, export=False):
    import pyarrow.parquet as pq
    files = {name: raw/name for name in ['recipes_clean_50k.parquet','recipes_dev_5k.parquet','retrieval_docs_50k.jsonl']}
    table = pq.read_table(files['recipes_clean_50k.parquet'])
    rows = table.to_pylist()
    dev = pq.read_table(files['recipes_dev_5k.parquet']).to_pylist()
    docs = [json.loads(line) for line in files['retrieval_docs_50k.jsonl'].read_text().splitlines() if line.strip()]
    failures = Counter()
    examples = defaultdict(list)
    warnings = Counter()
    warning_examples = defaultdict(list)

    def record(counts, samples, kind, row_id, detail=''):
        counts[kind] += 1
        if len(samples[kind]) < 8:
            samples[kind].append({'recipe_id': str(row_id), 'detail': str(detail)[:400]})

    def fail(kind, row_id, detail=''):
        record(failures, examples, kind, row_id, detail)

    def warn(kind, row_id, detail=''):
        record(warnings, warning_examples, kind, row_id, detail)

    ids = [str(row['recipe_id']) for row in rows]
    lookup = {str(row['recipe_id']): row for row in rows}
    doc_ids = [str(row['recipe_id']) for row in docs]
    dev_ids = [str(row['recipe_id']) for row in dev]
    identity = {
        'main_count':len(rows), 'main_unique_ids':len(set(ids)),
        'dev_count':len(dev), 'dev_unique_ids':len(set(dev_ids)),
        'retrieval_count':len(docs), 'retrieval_unique_ids':len(set(doc_ids)),
        'main_only_ids':len(set(ids)-set(doc_ids)), 'retrieval_only_ids':len(set(doc_ids)-set(ids)),
        'dev_outside_main':len(set(dev_ids)-set(ids)),
    }
    for key, expected in [('main_count',50000),('main_unique_ids',50000),('dev_count',5000),('dev_unique_ids',5000),('retrieval_count',50000),('retrieval_unique_ids',50000)]:
        if identity[key] != expected:
            fail('unexpected_'+key, '', identity[key])
    for key in ['main_only_ids','retrieval_only_ids','dev_outside_main']:
        if identity[key]: fail(key,'',identity[key])
    for row in dev:
        if row != lookup.get(str(row['recipe_id'])):
            fail('dev_row_differs_from_main',row['recipe_id'])

    ingredients = Counter()
    nulls = Counter()
    minutes = []
    lengths = []
    duplicate_keys = defaultdict(list)
    score_sum = 0.0
    rating_total = 0
    meat_pattern = re.compile(r'\b(chicken|beef|pork|bacon|ham|turkey|lamb|veal|venison|fish|salmon|tuna|shrimp|prawn|anchov(?:y|ies)|gelatin|lard|oyster sauce|fish sauce)\b')
    for row in rows:
        rid=row['recipe_id']
        for key in ['recipe_id','name','ingredients_raw','ingredients_normalized','steps','tags','source','retrieval_text','rating_count','review_count']:
            if row.get(key) is None: fail('missing_'+key,rid)
        if not isinstance(row.get('name'),str) or not row['name'].strip(): fail('invalid_name',rid)
        for key in ['ingredients_raw','ingredients_normalized','steps','tags']:
            value=row.get(key)
            if not isinstance(value,list) or any(not isinstance(x,str) or not x.strip() for x in value):
                fail('invalid_'+key,rid)
            elif key != 'tags' and not value:
                fail('empty_'+key,rid)
        if row['n_ingredients'] != len(row['ingredients_raw']): fail('ingredient_count_mismatch',rid)
        if row['n_steps'] != len(row['steps']): fail('step_count_mismatch',rid)
        ing=row['ingredients_normalized']
        ingredients.update(ing)
        if len(ing) != len(set(ing)): warn('duplicate_ingredient_in_record',rid,ing)
        if any(x != re.sub(r'\s+',' ',x).strip().lower() for x in ing): fail('ingredient_not_normalized',rid)
        t=row.get('minutes')
        if t is None: nulls['minutes']+=1
        elif not isinstance(t,(int,float)) or not math.isfinite(t) or t<=0: fail('invalid_minutes',rid,t)
        else:
            minutes.append(t)
            if t>1440: warn('time_over_one_day_not_necessarily_error',rid,t)
            if not float(t).is_integer(): warn('fractional_minutes',rid,t)
        for key in ['description','nutrition','rating_avg','positive_ratio']:
            nulls[key] += row.get(key) is None
        n=row.get('rating_count')
        avg=row.get('rating_avg')
        if type(n) is not int or n<0: fail('invalid_rating_count',rid,n)
        elif n==0:
            if avg is not None: fail('rating_present_with_zero_count',rid,avg)
        elif avg is None or not math.isfinite(avg) or not 1<=avg<=5:
            fail('invalid_rating_average',rid,avg)
        else:
            score_sum+=avg*n
            rating_total+=n
        review=row.get('review_count')
        if type(review) is not int or review<0: fail('invalid_review_count',rid,review)
        ratio=row.get('positive_ratio')
        if ratio is not None and (not math.isfinite(ratio) or not 0<=ratio<=1): fail('invalid_positive_ratio',rid,ratio)
        if (n==0) != (ratio is None): fail('positive_ratio_count_mismatch',rid)
        nutrition=row.get('nutrition')
        if nutrition is not None:
            if not isinstance(nutrition,dict) or len(nutrition)!=7: fail('invalid_nutrition_schema',rid)
            elif any(v is None or not isinstance(v,(int,float)) or not math.isfinite(v) for v in nutrition.values()): fail('invalid_nutrition_value',rid)
            elif any(v<0 for v in nutrition.values()): warn('negative_nutrition_value',rid,nutrition)
        if not isinstance(row.get('retrieval_text'),str) or not row['retrieval_text'].strip(): fail('empty_retrieval_text',rid)
        else:
            lengths.append(len(row['retrieval_text']))
            if len(row['retrieval_text'])>8000: warn('retrieval_text_over_8000_chars',rid,len(row['retrieval_text']))
        if 'vegetarian' in row['tags']:
            hits=[x for x in ing if meat_pattern.search(x) and not re.search(r'vegetarian|vegan|meatless|imitation|substitute',x)]
            if hits: warn('vegetarian_tag_needs_semantic_review',rid,hits)
        signature=(row['name'].casefold(),tuple(sorted(ing)))
        duplicate_keys[signature].append(str(rid))
    global_mean=score_sum/rating_total if rating_total else None
    for row in rows:
        n=row['rating_count']
        expected=(n*(row['rating_avg'] or 0)+10*global_mean)/(n+10)
        if not math.isclose(row['popularity_score'],expected,rel_tol=1e-10,abs_tol=1e-10):
            fail('popularity_formula_mismatch',row['recipe_id'])
    for doc in docs:
        rid=str(doc['recipe_id'])
        row=lookup.get(rid)
        if row is None: continue
        if doc.get('text') != row['retrieval_text']: fail('retrieval_text_mismatch',rid)
        expected={'name':row['name'],'minutes':row['minutes'],'tags':row['tags'],'source':row['source']}
        if doc.get('metadata') != expected: fail('retrieval_metadata_mismatch',rid)

    duplicates=[value for value in duplicate_keys.values() if len(value)>1]
    from retrievalcook.ingredients import normalize
    merged=defaultdict(set)
    for ingredient in ingredients:
        merged[normalize(ingredient)].add(ingredient)
    variants={k:sorted(v) for k,v in merged.items() if len(v)>1}
    examples50=random.Random(42).sample(rows,min(20,len(rows)))
    report={
        'revision':REVISION, 'checked_at':datetime.now(timezone.utc).isoformat(),
        'scope':'All 50K canonical rows, all 5K subset rows, all 50K retrieval rows; automatic structural and consistency audit, not certification of cooking semantics.',
        'source_sha256':{name:hashlib.sha256(path.read_bytes()).hexdigest() for name,path in files.items()},
        'parquet_schema':str(table.schema), 'identity':identity,
        'blocking_failures':dict(failures),'blocking_examples':dict(examples),
        'advisory_counts':dict(warnings),'advisory_examples':dict(warning_examples),
        'null_counts':dict(nulls), 'valid_rating_records':rating_total,'global_rating_mean':global_mean,
        'minutes':{'min':min(minutes),'median':statistics.median(minutes),'max':max(minutes)},
        'retrieval_characters':{'median':statistics.median(lengths),'max':max(lengths)},
        'unique_ingredients':len(ingredients),'top_ingredients':ingredients.most_common(30),
        'existing_app_alias_merges':variants,
        'same_name_and_ingredient_groups':duplicates,
        'verdict':'PASS' if not failures else 'FAIL',
        'interpretation':'Advisories are candidates for inspection, not proof that cleaning failed. Nulls and recipe durations above one day may be legitimate.',
    }
    output.mkdir(parents=True,exist_ok=True)
    (output/'dataset_quality.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    (output/'review_sample20.json').write_text(json.dumps(examples50,ensure_ascii=False,indent=2)+'\n')
    if export:
        if failures: raise ValueError('Refusing runtime export: blocking audit failures')
        from retrievalcook.dataset import adapt_record
        destination=ROOT/'data/processed'
        destination.mkdir(parents=True,exist_ok=True)
        for name,source in [('recipes_50k.json',rows),('recipes_5k.json',dev)]:
            (destination/name).write_text(json.dumps([adapt_record(row) for row in source],ensure_ascii=False,allow_nan=False))
        (destination/'manifest.json').write_text(json.dumps({'revision':REVISION,'audit_sha256':hashlib.sha256((output/'dataset_quality.json').read_bytes()).hexdigest(),'counts':identity,'source_sha256':report['source_sha256']},indent=2)+'\n')
    print(json.dumps({key:report[key] for key in ['verdict','identity','blocking_failures','advisory_counts','null_counts','global_rating_mean','minutes','retrieval_characters','unique_ingredients','same_name_and_ingredient_groups']},ensure_ascii=False,indent=2))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--raw',type=Path,default=ROOT/'data/raw')
    parser.add_argument('--output',type=Path,default=ROOT/'reports')
    parser.add_argument('--export',action='store_true')
    args=parser.parse_args()
    report=audit(args.raw,args.output,args.export)
    sys.exit(0 if report['verdict']=='PASS' else 1)
