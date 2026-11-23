import unittest
from unittest.mock import patch
import os
from retrievalcook.models import Needs,Recipe,Candidate
from retrievalcook.providers import LLMIntentParser,LLMExplainer,LLMReranker,Gateway


class GatewayFixture:
    def __init__(self,output):self.output=output;self.payload=None
    def chat_json(self,instruction,payload):self.payload=payload;return self.output


class ProviderTests(unittest.TestCase):
    def test_rerank_is_bounded_and_returns_only_supplied_ids(self):
        from retrievalcook.pipeline import RuleReranker
        candidates = [Candidate(Recipe(str(i), 'Dinner', ['egg'], ['Full source step.'],
                                       description='x' * 1000, retrieval_text='Full retrieval document.'), 1)
                      for i in range(25)]
        head = RuleReranker().rerank(Needs(), candidates)[:20]
        ids = [c.recipe.recipe_id for c in reversed(head)]
        gateway = GatewayFixture({'recipe_ids': ids})
        ranked = LLMReranker(gateway).rerank(Needs(), candidates)
        self.assertEqual([c.recipe.recipe_id for c in ranked], ids)
        self.assertEqual(len(gateway.payload['candidates']), 20)
        self.assertEqual(len(gateway.payload['candidates'][0]['description']), 600)
        self.assertNotIn('steps', gateway.payload['candidates'][0])
        self.assertNotIn('retrieval_text', gateway.payload['candidates'][0])
        self.assertIn('rating_mean', gateway.payload['candidates'][0])
        self.assertIn('rating_count', gateway.payload['candidates'][0])
        for bad in [ids[:-1], ids[:-1] + [ids[0]], ['invented'] + ids[1:], [{}] * 20, None]:
            gateway.output = {'recipe_ids': bad}
            with self.assertRaises(ValueError):
                LLMReranker(gateway).rerank(Needs(), candidates)

    def test_empty_rerank_does_not_call_model(self):
        gateway = GatewayFixture(None)
        self.assertEqual(LLMReranker(gateway).rerank(Needs(), []), [])
        self.assertIsNone(gateway.payload)

    def test_chat_json_parses_plain_or_fenced_json_and_rejects_arrays(self):
        gateway=object.__new__(Gateway)
        for content in ['{"ok":true}','```json\n{"ok":true}\n```']:
            gateway.post=lambda path,payload:{'choices':[{'message':{'content':content}}]}
            with patch.dict(os.environ,{'CHAT_MODEL':'test-model'}):
                self.assertEqual(gateway.chat_json('instruction',{}),{'ok':True})
        gateway.post=lambda path,payload:{'choices':[{'message':{'content':'[]'}}]}
        with patch.dict(os.environ,{'CHAT_MODEL':'test-model'}):
            with self.assertRaises(ValueError):gateway.chat_json('instruction',{})

    def test_anthropic_request_and_text_blocks(self):
        gateway=object.__new__(Gateway)
        gateway.base='https://provider.example/anthropic'
        gateway.key='fixture-key'
        gateway.protocol='anthropic'
        with patch.dict(os.environ,{'CHAT_MODEL':'MiniMax-M3.1-Flash'}):
            path,body=gateway.chat_request('Return JSON',{'question':'test'})
        self.assertEqual(path,'/v1/messages')
        self.assertIn('system',body)
        self.assertEqual(body['output_config']['effort'],'low')
        self.assertEqual(gateway.headers()['anthropic-version'],'2023-06-01')
        result={'content':[{'type':'thinking','thinking':'Not part of the final response.'},
                           {'type':'text','text':'{"ok":true}'}],'stop_reason':'end_turn'}
        self.assertEqual(Gateway.parse_chat_json(result),{'ok':True})
        result['stop_reason']='max_tokens'
        with self.assertRaisesRegex(ValueError,'truncated'):Gateway.parse_chat_json(result)

    def test_intent_schema_and_state(self):
        from dataclasses import asdict
        output=asdict(Needs(available=['mushroom'],max_minutes=20,query='quick mushroom supper'))
        gateway=GatewayFixture(output)
        result=LLMIntentParser(gateway).parse('I have mushrooms',Needs())
        self.assertEqual(result.max_minutes,20)
        self.assertEqual(gateway.payload['text'],'I have mushrooms')
        output['unexpected']='no'
        with self.assertRaises(ValueError):LLMIntentParser(gateway).parse('hello',Needs())

    def test_explanations_are_bound_to_retrieved_ids_and_source_steps(self):
        recipe=Recipe('real-id','Mushroom supper',['mushroom'],['Original step.'],minutes=20)
        candidate=Candidate(recipe,1,matched=['mushroom'])
        gateway=GatewayFixture({'explanations':{'real-id':'Uses your mushrooms.'}})
        reason=LLMExplainer(gateway).explain(Needs(),[candidate])
        self.assertEqual(reason['real-id'],'Uses your mushrooms.')
        self.assertEqual(gateway.payload['candidates'][0]['recipe']['steps'],['Original step.'])
        gateway.output={'explanations':{'invented-id':'An invented recipe.'}}
        with self.assertRaises(ValueError):LLMExplainer(gateway).explain(Needs(),[candidate])
