import json
from pathlib import Path
import tempfile
import unittest
from retrievalcook.dataset import adapt_record
from retrievalcook.ingredients import is_animal_ingredient
from retrievalcook.models import Recipe
from retrievalcook.pipeline import Pipeline


class DatasetTests(unittest.TestCase):
    def record(self):
        return dict(recipe_id=123,name='Soup',ingredients_raw=['eggs','tomato'],ingredients_normalized=['eggs','tomato'],
                    steps=['Cook thoroughly.'],minutes=20.5,tags=['vegetarian'],description=None,
                    rating_avg=None,rating_count=0,retrieval_text='Title: Soup\nIngredients: eggs, tomato',source='food_com')

    def test_adapter_preserves_facts_and_official_text(self):
        row=self.record()
        recipe=Recipe(**adapt_record(row))
        self.assertEqual(recipe.recipe_id,'123')
        self.assertEqual(recipe.minutes,20.5)
        self.assertEqual(recipe.ingredients_raw,['eggs','tomato'])
        self.assertEqual(recipe.ingredients,['egg','tomato'])
        self.assertEqual(recipe.text,row['retrieval_text'])
        self.assertIsNone(recipe.source_url)
        self.assertEqual(recipe.ingredient_amounts,{})
        self.assertEqual(row['ingredients_normalized'],['eggs','tomato'])

    def test_fractional_time_is_not_rounded_down(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'recipes.json'
            path.write_text(json.dumps([adapt_record(self.record())]))
            self.assertEqual(Pipeline(path).recommend(overrides={'max_minutes':20})['results'],[])

    def test_compound_animal_ingredient_is_filtered_despite_tag(self):
        row=self.record()
        row['ingredients_normalized']=['low sodium chicken broth','tomato']
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'recipes.json'
            path.write_text(json.dumps([adapt_record(row)]))
            pipeline=Pipeline(path)
            self.assertEqual(pipeline.recommend(overrides={'vegetarian':True})['results'],[])
            self.assertEqual(len(pipeline.recommend()['results']),1)
        self.assertFalse(is_animal_ingredient('vegetarian chicken broth'))
        self.assertFalse(is_animal_ingredient('egg'))
        self.assertTrue(is_animal_ingredient('canned tuna'))
