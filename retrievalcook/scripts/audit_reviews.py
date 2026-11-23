"""Inspect the original review CSV and export only interactions for our 50K recipes.
Does not change source data, recipe records, retrieval text or vector indexes.
"""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import random

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = 'https://www.kaggle.com/datasets/shuyangli94/food-com-recipes-and-user-interactions'
DOWNLOAD_URL = 'https://www.kaggle.com/api/v1/datasets/download/shuyangli94/food-com-recipes-and-user-interactions/RAW_interactions.csv'


def distribution(values):
    values = sorted(values)
    if not values:
        return None
    return {'min': values[0], 'median': values[len(values)//2],
            'p95': values[math.ceil(len(values)*.95)-1],
            'p99': values[math.ceil(len(values)*.99)-1], 'max': values[-1],
            'mean': round(sum(values)/len(values), 3)}


def audit(raw, recipes, output, reports):
    catalog = pq.read_table(recipes, columns=['recipe_id', 'name', 'review_count']).to_pylist()
    titles = {str(r['recipe_id']): r['name'] for r in catalog}
    expected = {str(r['recipe_id']): r['review_count'] for r in catalog}
    counts = Counter()
    text_counts = Counter()
    ratings = Counter()
    lengths = []
    samples = []
    rng = random.Random(42)
    total = nonempty = matched = matched_text = matched_nonempty = placeholder_text = 0
    earliest = latest = None
    schema = pa.schema([('user_id', pa.string()), ('recipe_id', pa.string()), ('date', pa.string()),
                        ('rating', pa.int8()), ('review', pa.string())])
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + '.partial')
    batch = []
    unique_recipes = set()
    csv.field_size_limit(16 * 1024 * 1024)
    with raw.open(encoding='utf-8', newline='') as stream, pq.ParquetWriter(temporary, schema, compression='zstd') as writer:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ['user_id', 'recipe_id', 'date', 'rating', 'review']:
            raise ValueError('Unexpected review columns')
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError('Malformed CSV row')
            total += 1
            rid = row['recipe_id']
            unique_recipes.add(rid)
            text = row['review'].strip()
            has_text = bool(text) and text.lower() != 'null'
            nonempty += bool(text)
            placeholder_text += bool(text) and not has_text
            rating = int(row['rating'])
            if not 0 <= rating <= 5:
                raise ValueError('Unexpected rating')
            if row['date']:
                earliest = min(earliest or row['date'], row['date'])
                latest = max(latest or row['date'], row['date'])
            if rid not in titles:
                continue
            matched += 1
            matched_nonempty += bool(text)
            counts[rid] += 1
            ratings[rating] += 1
            record = {**row, 'rating': rating}
            batch.append(record)
            if has_text:
                matched_text += 1
                text_counts[rid] += 1
                lengths.append(len(row['review']))
                sample = {**record, 'recipe_title': titles[rid]}
                if len(samples) < 20:
                    samples.append(sample)
                else:
                    index = rng.randrange(matched_text)
                    if index < len(samples):
                        samples[index] = sample
            if len(batch) >= 5000:
                writer.write_table(pa.Table.from_pylist(batch, schema=schema))
                batch.clear()
        if batch:
            writer.write_table(pa.Table.from_pylist(batch, schema=schema))
    temporary.replace(output)
    with raw.open('rb') as stream:
        sha256 = hashlib.file_digest(stream, 'sha256').hexdigest()
    mismatch = [rid for rid in titles if text_counts[rid] != expected[rid]]
    report = {
        'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'source': {'dataset_url': SOURCE_URL, 'download_url': DOWNLOAD_URL,
                   'local_file': str(raw.relative_to(ROOT)), 'bytes': raw.stat().st_size,
                   'sha256': sha256, 'columns': schema.names},
        'full_data': {'interactions': total, 'nonempty_reviews': nonempty, 'empty_reviews': total-nonempty, 'null_placeholder_reviews': placeholder_text,
                      'usable_reviews': nonempty-placeholder_text,
                      'unique_recipe_ids': len(unique_recipes), 'date_min': earliest, 'date_max': latest},
        'our_50k': {'recipes': len(titles), 'matched_interactions': matched, 'nonempty_reviews': matched_nonempty,
                    'usable_reviews': matched_text, 'empty_reviews': matched-matched_nonempty,
                    'null_placeholder_reviews': matched_nonempty-matched_text, 'recipes_with_interactions': len(counts),
                    'recipes_with_usable_reviews': len(text_counts),
                    'recipes_without_usable_reviews': len(titles)-len(text_counts),
                    'review_count_distribution_including_zero': distribution([text_counts[rid] for rid in titles]),
                    'review_character_distribution': distribution(lengths),
                    'rating_counts': dict(sorted(ratings.items())),
                    'upstream_review_count_mismatched_recipes': len(mismatch),
                    'upstream_review_count_mismatch_examples': [
                        {'recipe_id': rid, 'upstream_count': expected[rid], 'raw_interactions': counts[rid],
                         'usable_reviews': text_counts[rid]} for rid in mismatch[:10]]},
        'artifacts': {'matched_reviews': str(output.relative_to(ROOT)), 'matched_bytes': output.stat().st_size,
                      'preview': str((reports/'reviews_preview20.json').relative_to(ROOT))},
        'notes': ['Raw CSV preserved unchanged; matched export preserves review text, including empty text.',
                  'Empty text and literal null (case-insensitive, after trimming) are excluded from usable review counts; original text is retained.',
                  'Rating 0 is retained as source data and must not be described as a positive star rating.',
                  'Preview uses a fixed-seed reservoir sample of 20 usable matched reviews; no sentiment selection.',
                  'No reviews are loaded into the app or sent to the LLM by this export.'],
    }
    reports.mkdir(parents=True, exist_ok=True)
    (reports/'review_data_audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    (reports/'reviews_preview20.json').write_text(json.dumps(samples, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--raw', type=Path, default=ROOT/'data/raw/RAW_interactions.csv')
    args = parser.parse_args()
    audit(args.raw, ROOT/'data/raw/recipes_clean_50k.parquet',
          ROOT/'data/processed/reviews_50k.parquet', ROOT/'reports')
