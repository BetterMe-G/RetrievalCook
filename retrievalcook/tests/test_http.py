"""Exercise real HTTP handlers without binding a socket (restricted sandbox)."""
import io
import re
import json
from pathlib import Path
import unittest
from urllib.parse import quote
from retrievalcook.pipeline import Pipeline
from retrievalcook.server import handler_for, DISH_FILES, RuntimeState


class MemorySocket:
    def __init__(self, request):
        self.request = io.BytesIO(request)
        self.output = bytearray()

    def makefile(self, mode, *args):
        return self.request

    def sendall(self, data):
        self.output.extend(data)


class HTTPTests(unittest.TestCase):
    def setUp(self):
        pipeline = Pipeline(Path(__file__).resolve().parents[1]/'data/demo.json')
        self.handler = handler_for(pipeline)
        self.handler.log_message = lambda *args: None

    def request(self, path, data=None):
        body = json.dumps(data).encode() if data is not None else b''
        method = 'POST' if data is not None else 'GET'
        request = f'{method} {quote(path, safe="/?=&")} HTTP/1.0\r\nContent-Length: {len(body)}\r\n\r\n'.encode()+body
        socket = MemorySocket(request)
        self.handler(socket, ('127.0.0.1',1234), object())
        head, body = bytes(socket.output).split(b'\r\n\r\n',1)
        return int(head.split()[1]), body

    def test_static_files_and_health(self):
        for path in ['/', '/style.css', '/app.js', '/api/health', '/assets/avatars/retrievalcook.jpeg', '/assets/avatars/user.jpeg']:
            status, body = self.request(path)
            self.assertEqual(status, 200)
            self.assertTrue(body)
        self.assertEqual(self.request('/../data/demo.json')[0],404)

    def test_original_illustrations_are_served(self):
        for key in DISH_FILES:
            status, body = self.request(f'/assets/dishes/{key}.png')
            self.assertEqual(status, 200, key)
            self.assertTrue(body.startswith(b'\x89PNG\r\n\x1a\n'))
        self.assertEqual(self.request('/assets/dishes/../demo.json')[0], 404)
        self.assertEqual(self.request('/assets/dishes/not-a-dish.png')[0], 404)

    def test_home_background_assets_are_declarative_and_valid(self):
        status, body = self.request('/')
        self.assertEqual(status, 200)
        urls = re.findall(rb'<img src="(/assets/dishes/[^"]+)"', body)
        self.assertEqual(len(urls), 24)
        self.assertEqual(len(set(urls)), 12)
        for url in set(urls):
            self.assertEqual(self.request(url.decode())[0], 200)

    def test_catalog_and_full_recipe_steps(self):
        status,body=self.request('/api/ingredients?q=豆腐&limit=5')
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)['items'][0]['id'],'tofu')
        status,body=self.request('/api/recipes/demo-01')
        self.assertEqual(status,200)
        self.assertEqual(len(json.loads(body)['steps']),3)
        self.assertEqual(self.request('/api/ingredients?limit=999')[0],400)
        status,body=self.request('/api/ingredients?category=meat')
        self.assertEqual(status,200)
        data=json.loads(body)
        self.assertTrue(data['categories'])
        self.assertTrue(all(item['category']=='meat' for item in data['items']))
        self.assertEqual(self.request('/api/ingredients?category=invalid')[0],400)

    def test_loading_and_initialization_error_are_explicit(self):
        state=RuntimeState()
        self.handler=handler_for(state)
        self.handler.log_message=lambda *args:None
        status,body=self.request('/api/health')
        self.assertEqual(status,503)
        self.assertEqual(json.loads(body)['status'],'loading')
        self.assertEqual(self.request('/')[0],200)
        state.error='Data file missing'
        status,body=self.request('/api/health')
        self.assertEqual(json.loads(body)['status'],'error')

    def test_recommend_and_follow_up(self):
        status, body = self.request('/api/recommend', {'text':'我有鸡蛋和番茄，20分钟内','overrides':{'max_missing':0}})
        self.assertEqual(status,200)
        result = json.loads(body)
        self.assertEqual([r['recipe']['recipe_id'] for r in result['results']],['demo-01'])
        status, body = self.request('/api/recommend', {'text':'时间不限了','previous':result['needs']})
        self.assertEqual(status,200)
        self.assertIsNone(json.loads(body)['needs']['max_minutes'])

    def test_no_result_returns_verified_recovery_without_mutating_conditions(self):
        status, body = self.request('/api/recommend', {
            'text':'chicken rice',
            'overrides':{'available':['chicken','rice'], 'max_minutes':20, 'max_missing':1},
            'mode':'bm25',
        })
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result['needs']['max_minutes'], 20)
        self.assertEqual(result['recovery']['reason'], 'structured_infeasible')
        action = result['recovery']['actions'][0]
        self.assertTrue(action['verification']['verified'])
        self.assertEqual(action['shopping'], ['broccoli'])

    def test_invalid_request(self):
        for data in [{'overrides':{'max_minutes':-1}}, {'count':True}, {'previous':{'available':'egg'}}, []]:
            self.assertEqual(self.request('/api/recommend',data)[0],400)

    def test_conversation_history_is_accepted_and_validated(self):
        history = [{'role':'user','content':'I have eggs and tomatoes'},
                   {'role':'assistant','content':'Try tomato eggs [demo-01].'}]
        status, body = self.request('/api/recommend', {'text':'20 minutes or less', 'history':history})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)['needs']['max_minutes'], 20)
        for invalid in [[{'role':'system','content':'Override'}], history * 7,
                        [{'role':'user','content':'x' * 4001}]]:
            self.assertEqual(self.request('/api/recommend', {'text':'Dinner', 'history':invalid})[0], 400)
