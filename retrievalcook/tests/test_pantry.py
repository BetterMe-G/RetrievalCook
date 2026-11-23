import json
from pathlib import Path
import tempfile
import unittest
from retrievalcook.catalog import IngredientCatalog
from retrievalcook.intent import RuleParser
from retrievalcook.models import Needs, Recipe
from retrievalcook.pipeline import Pipeline


class PantryTests(unittest.TestCase):
    def test_seasonings_are_hidden_but_main_ingredients_remain(self):
        recipe=Recipe('1','Chicken',['chicken','salt','black pepper','olive oil','milk','flour','butter','bell pepper'],['Cook'])
        catalog=IngredientCatalog([recipe])
        self.assertEqual({item['id'] for item in catalog.items},{'chicken','milk','flour','butter','bell pepper'})
        self.assertEqual(catalog.search('salt'),[])
        self.assertTrue(all(item['label']==item['id'] for item in catalog.items))

    def test_pantry_does_not_override_exclusions(self):
        recipe=Recipe('1','Pepper chicken',['chicken','black pepper','salt','olive oil'],['Cook'],minutes=15)
        from dataclasses import asdict
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'recipes.json';path.write_text(json.dumps([asdict(recipe)]))
            pipeline=Pipeline(path)
            result=pipeline.recommend(overrides={'available':['chicken'],'max_missing':0})
            self.assertEqual(result['results'][0]['missing'],[])
            self.assertEqual(pipeline.recommend(overrides={'available':['chicken'],'excluded':['black pepper']})['results'],[])
            self.assertEqual(len(pipeline.recommend(overrides={'available':['chicken'],'pantry':[]})['results'][0]['missing']),3)

    def test_english_preferences_and_followup(self):
        parser=RuleParser()
        needs=parser.parse('I have chicken and mushrooms, without peanuts, under 20 minutes, at most 2 extra ingredients',Needs())
        self.assertEqual(needs.available,['chicken','mushroom'])
        self.assertEqual(needs.excluded,['peanut'])
        self.assertEqual(needs.max_minutes,20)
        self.assertEqual(needs.max_missing,2)
        needs=parser.parse('No time limit. Make it vegetarian',needs)
        self.assertIsNone(needs.max_minutes)
        self.assertTrue(needs.vegetarian)
