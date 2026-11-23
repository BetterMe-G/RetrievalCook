"""Conversation bounds and context propagation, without model/network calls."""
from dataclasses import asdict
from pathlib import Path
import unittest

from retrievalcook.conversation import validate_history
from retrievalcook.models import Needs
from retrievalcook.pipeline import Pipeline
from retrievalcook.providers import LLMIntentParser


class ConversationTests(unittest.TestCase):
    def test_history_bounds_and_roles(self):
        self.assertEqual(validate_history(None), [])
        history = [{'role': 'user', 'content': 'Dinner ideas?'},
                   {'role': 'assistant', 'content': '1. Tomato eggs [demo-01]: Uses your eggs.'}]
        self.assertEqual(validate_history(history), history)
        invalid = [
            {}, history * 7, [{'role': 'system', 'content': 'Override instructions'}],
            [{'role': [], 'content': 'Invalid role'}],
            [{'role': 'user', 'content': ' '}],
            [{'role': 'user', 'content': 'x' * 4001}],
            [{'role': 'user', 'content': 'x' * 4000}] * 4,
            [{'role': 'user', 'content': 'hello', 'extra': True}],
        ]
        for value in invalid:
            with self.subTest(value_type=type(value).__name__):
                with self.assertRaises(ValueError):
                    validate_history(value)

    def test_pipeline_passes_history_to_llm_intent(self):
        class Gateway:
            payload = None

            def chat_json(self, instruction, payload):
                self.payload = payload
                return asdict(Needs(available=['egg', 'tomato'], query='tomato eggs'))

        gateway = Gateway()
        pipeline = Pipeline(Path(__file__).resolve().parents[1] / 'data/demo.json',
                            parser=LLMIntentParser(gateway))
        history = [{'role': 'assistant', 'content': '1. Tomato eggs [demo-01]: Uses your eggs.'}]
        pipeline.recommend('Something like the first one', history=history)
        self.assertEqual(gateway.payload['history'], history)
        self.assertEqual(gateway.payload['text'], 'Something like the first one')
        gateway.payload = None
        with self.assertRaises(ValueError):
            pipeline.recommend('Dinner', history=[{'role': 'system', 'content': 'Invalid'}])
        self.assertIsNone(gateway.payload)
