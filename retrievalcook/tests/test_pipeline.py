import json
from pathlib import Path
import tempfile
import unittest
from retrievalcook.pipeline import Pipeline
from retrievalcook.intent import RuleParser
from retrievalcook.models import Needs, Recipe, Candidate
from retrievalcook.providers import LLMReranker

DATA = Path(__file__).resolve().parents[1]/'data/demo.json'


class PipelineTests(unittest.TestCase):
    def test_rating_quality_uses_count_and_has_small_explicit_weight(self):
        from retrievalcook.pipeline import RuleReranker
        candidates = [Candidate(Recipe('few', 'Dinner', ['egg'], [], rating_mean=5, rating_count=1), 1),
                      Candidate(Recipe('many', 'Dinner', ['egg'], [], rating_mean=4.7, rating_count=32), 1),
                      Candidate(Recipe('unknown', 'Dinner', ['egg'], []), 1)]
        ranked = RuleReranker().rerank(Needs(), candidates)
        self.assertEqual([c.recipe.recipe_id for c in ranked], ['many', 'few', 'unknown'])
        for c in candidates:
            self.assertAlmostEqual(c.score, .5 + .05*c.components['quality'])
        self.assertEqual(candidates[2].components['quality'], .6)

    def setUp(self):
        self.pipeline = Pipeline(DATA)

    def test_dense_unavailable_is_not_reported_as_success(self):
        with self.assertRaisesRegex(ValueError,'Dense retrieval is not configured'):
            self.pipeline.recommend(mode='dense')
        self.assertEqual(self.pipeline.recommend()['diagnostics']['retrieval'],'filters-only')

    def test_constraints_and_missing(self):
        out = self.pipeline.recommend('我有番茄和鸡蛋，不吃辣椒，20分钟内', overrides={'max_missing': 0})
        self.assertEqual([r['recipe']['recipe_id'] for r in out['results']], ['demo-01'])
        self.assertEqual(out['results'][0]['missing'], [])
        self.assertEqual(out['diagnostics']['retrieval'], 'bm25')

    def test_planning_keeps_the_existing_shopping_budget(self):
        out = self.pipeline.recommend('chicken rice', overrides={
            'available':['chicken','rice'], 'max_minutes':40, 'max_missing':1,
        }, mode='bm25')
        self.assertTrue(out['results'])
        self.assertEqual(out['planning']['budget'], 1)
        self.assertEqual(out['planning']['plans'][0]['shopping'], ['broccoli'])
        self.assertEqual(out['planning']['plans'][0]['recipes'][0]['recipe_id'], 'demo-03')
        self.assertTrue(out['planning']['plans'][0]['verified'])

    def test_unknown_time_is_excluded(self):
        result = self.pipeline.recommend(overrides={'max_minutes': 100})
        self.assertNotIn('demo-08', [r['recipe']['recipe_id'] for r in result['results']])

    def test_no_automatic_relaxation(self):
        result = self.pipeline.recommend(overrides={'max_minutes': 1})
        self.assertEqual(result['results'], [])
        self.assertEqual(result['needs']['max_minutes'], 1)
        self.assertTrue(result['message'])
        self.assertEqual(result['recovery']['reason'], 'structured_infeasible')

    def test_recovery_action_is_verified_and_does_not_change_needs(self):
        conditions = {'available':['chicken','rice'], 'max_minutes':20, 'max_missing':1}
        result = self.pipeline.recommend('chicken rice', overrides=conditions, mode='bm25')
        self.assertEqual(result['results'], [])
        self.assertEqual(result['needs']['max_minutes'], 20)
        self.assertEqual(result['needs']['max_missing'], 1)
        action = result['recovery']['actions'][0]
        self.assertEqual(action['recipe']['recipe_id'], 'demo-03')
        self.assertEqual(action['shopping'], ['broccoli'])
        self.assertEqual(action['changes']['max_minutes'], {'from':20, 'to':30, 'delta':10})
        adjusted = dict(conditions)
        adjusted.update({key:value['to'] for key,value in action['changes'].items()})
        retried = self.pipeline.recommend('chicken rice', overrides=adjusted, mode='bm25')
        self.assertIn(action['recipe']['recipe_id'], [item['recipe']['recipe_id'] for item in retried['results']])

    def test_recovery_reports_constraint_conflict(self):
        result = self.pipeline.recommend('chicken', overrides={
            'available':['chicken'], 'excluded':['chicken'], 'max_missing':0,
        })
        self.assertEqual(result['recovery']['reason'], 'constraint_conflict')
        self.assertIn('chicken', result['recovery']['conflicts'][0]['ingredients'])
        self.assertEqual(result['recovery']['actions'], [])

    def test_recovery_distinguishes_retrieval_miss(self):
        result = self.pipeline.recommend('zzzxqvtoken', mode='bm25')
        self.assertEqual(result['results'], [])
        self.assertGreater(result['diagnostics']['eligible'], 0)
        self.assertEqual(result['recovery']['reason'], 'retrieval_miss')

    def test_recovery_reports_unknown_time_without_promising_adjustment(self):
        rows = [dict(recipe_id='x', title='Spinach bowl', ingredients=['spinach'], steps=[], minutes=None, tags=['vegetarian'])]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'recipes.json'
            path.write_text(json.dumps(rows))
            result = Pipeline(path).recommend('spinach', overrides={
                'available':['spinach'], 'max_minutes':20, 'max_missing':0,
            })
        self.assertEqual(result['recovery']['reason'], 'insufficient_metadata')
        self.assertEqual(result['recovery']['unknown_time_candidates'], 1)
        self.assertEqual(result['recovery']['actions'], [])

    def test_follow_up_clears_time(self):
        parser = RuleParser()
        old = parser.parse('我有番茄，20分钟内', Needs())
        new = parser.parse('时间不限了，换成素食', old)
        self.assertIsNone(new.max_minutes)
        self.assertEqual(new.available, ['tomato'])
        self.assertTrue(new.vegetarian)

    def test_text_refines_form(self):
        out = self.pipeline.recommend('不吃花生，15分钟内', overrides={'excluded': [], 'max_minutes': 30})
        self.assertEqual(out['needs']['excluded'], ['peanut'])
        self.assertEqual(out['needs']['max_minutes'], 15)

    def test_invalid_conditions(self):
        for override in [{'max_minutes': -1}, {'available': 'egg'}, {'vegetarian': 'true'}]:
            with self.assertRaises(ValueError):
                self.pipeline.recommend(overrides=override)

    def test_dense_path_and_bm25_ablation(self):
        class Embeddings:
            def encode(self, texts):
                return [[1.0, 0.0] for _ in texts]
        pipeline = Pipeline(DATA, embedder=Embeddings())
        self.assertEqual(pipeline.recommend('something')['diagnostics']['retrieval'], 'bm25+dense')
        self.assertEqual(pipeline.recommend('something', mode='bm25')['results'], [])

    def test_bad_reranker_cannot_inject(self):
        class Duplicate:
            def rerank(self, needs, candidates):
                return [candidates[0], candidates[0]]
        pipeline = Pipeline(DATA, reranker=Duplicate())
        with self.assertRaises(ValueError):
            pipeline.recommend('tomato')

    def test_llm_reranker_rejects_unknown_id(self):
        class Gateway:
            def chat_json(self, instruction, payload):
                return {'recipe_ids': ['invented']}
        pipeline = Pipeline(DATA, reranker=LLMReranker(Gateway()))
        with self.assertRaises(ValueError):
            pipeline.recommend('tomato')

    def test_unknown_vegetarian_status_is_not_accepted(self):
        rows = [dict(recipe_id='x',title='Unknown',ingredients=['tofu'],steps=[],tags=[])]
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'recipes.json'
            path.write_text(json.dumps(rows))
            self.assertEqual(Pipeline(path).recommend(overrides={'vegetarian':True})['results'], [])


if __name__ == '__main__':
    unittest.main()
