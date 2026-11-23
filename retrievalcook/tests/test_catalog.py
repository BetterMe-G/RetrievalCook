import unittest
from retrievalcook.catalog import IngredientCatalog
from retrievalcook.categories import categorize
from retrievalcook.models import Recipe, Needs
from retrievalcook.ingredients import normalize, ingredient_matches
from retrievalcook.intent import RuleParser


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.catalog=IngredientCatalog([Recipe('1','Soup',['carrot','ground beef','shiitake mushroom'],['a'])])

    def test_chinese_english_and_dataset_vocabulary(self):
        self.assertEqual(self.catalog.search('胡萝卜')[0]['id'],'carrot')
        self.assertEqual(self.catalog.search('牛肉')[0]['id'],'ground beef')
        self.assertEqual(self.catalog.search('shiitake')[0]['id'],'shiitake mushroom')
        self.assertEqual(self.catalog.search('不存在'),[])

    def test_categories_filter_without_breaking_search(self):
        self.assertEqual(self.catalog.search(category='meat')[0]['id'],'ground beef')
        self.assertEqual({item['id'] for item in self.catalog.search(category='vegetables')},{'carrot','shiitake mushroom'})
        self.assertEqual(self.catalog.search('beef',category='vegetables'),[])
        with self.assertRaises(ValueError):self.catalog.search(category='not-a-category')
        for ingredient,category in [('chicken breast','meat'),('salmon','seafood'),('oyster mushrooms','vegetables'),
                                     ('egg','eggs-dairy'),('egg noodles','noodles'),('rice noodles','noodles'),
                                     ('cooked rice','grains'),('firm tofu','beans'),('coconut milk','other'),('beef broth','other')]:
            self.assertEqual(categorize(ingredient),category,ingredient)

    def test_normalized_queries_and_compound_matching(self):
        self.assertEqual(normalize('米饭'),'cooked rice')
        self.assertEqual(normalize('大米'),'rice')
        self.assertTrue(ingredient_matches('boneless skinless chicken breasts','chicken'))
        self.assertFalse(ingredient_matches('chicken broth','chicken'))
        self.assertFalse(ingredient_matches('beef bouillon granules','beef'))
        self.assertTrue(ingredient_matches('chicken broth','chicken',excluded=True))
        self.assertFalse(ingredient_matches('black pepper','chili',excluded=True))
        self.assertTrue(ingredient_matches('chili powder','chili',excluded=True))

    def test_rule_parser_recognizes_more_than_demo_ingredients(self):
        needs=RuleParser().parse('我有胡萝卜和牛肉，不吃花生',Needs())
        self.assertIn('carrot',needs.available)
        self.assertIn('beef',needs.available)
        self.assertEqual(needs.excluded,['peanut'])
