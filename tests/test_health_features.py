import importlib.util
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

from health_features import query_feature, record, unpack, collect_feature_snapshots
from mihealth_client import AuthError


class HealthFeaturesTests(unittest.TestCase):
    def client(self, result=None):
        client = Mock()
        client.call.return_value = {"code": 0, "result": result or {}}
        return client

    def test_latest_uses_real_api_and_parses_value(self):
        c = self.client()
        c.get_latest_fitness_data.return_value = {"result": {"data_list": [{"key": "heart_rate", "time": 1234, "value": '{"bpm":72}'}]}}
        pack = query_feature(c, 'latest')
        self.assertEqual(pack['items'][0]['title'], '心率')
        self.assertEqual(pack['items'][0]['fields'], [{"key": "bpm", "label": "心率", "value": 72, "unit": "次/分"}])
        self.assertEqual(pack['source'], 'cloud')

    def test_latest_collapses_sources_before_page_limit_and_keeps_newest(self):
        c = self.client()
        c.get_latest_fitness_data.return_value = {'result': {'data_list': [
            *[{'key': 'steps', 'time': n, 'value': '{"steps":1}'} for n in range(60)],
            {'key': 'heart_rate', 'time': 99, 'value': '{"bpm":72}'},
        ]}}
        pack = query_feature(c, 'latest')
        self.assertEqual([row['title'] for row in pack['items']], ['步数', '心率'])
        self.assertEqual(pack['items'][0]['time'], 59)
        self.assertFalse(pack['hasMore'])
        self.assertIn('单条上报', pack['note'])

    def test_training_without_active_plan_is_empty_and_does_not_call_week_plan(self):
        c = self.client({'plan_exist': False, 'plan_list': [{'name': 'template'}]})
        pack = query_feature(c, 'training')
        self.assertEqual(pack['items'], [])
        self.assertIn('尚未创建', pack['emptyReason'])
        self.assertEqual(len(c.call.call_args_list), 1)
        self.assertEqual(c.call.call_args.args[0], 'smart_running/plan_list')

    def test_training_with_active_plan_queries_week_plan(self):
        c = self.client()
        c.call.side_effect = [{'result': {'plan_exist': True}}, {'result': {'week_plan': [{'name': 'test plan'}]}}]
        pack = query_feature(c, 'training')
        self.assertEqual(pack['items'][0]['title'], 'test plan')
        self.assertEqual(c.call.call_args.args[0], 'smart_running/week_plan')

    def test_route_queries_use_verified_page_size(self):
        c = self.client()
        c.get_routes_list.return_value = {'route_list': [], 'has_more': True}
        pack = query_feature(c, 'routes')
        c.get_routes_list.assert_called_once_with(limit=10, max_pages=1)
        self.assertTrue(pack['hasMore'])

    def test_food_requires_search_word_before_calling_cloud(self):
        c = self.client()
        with self.assertRaises(ValueError):query_feature(c, 'food', {'q': ' '})
        c.call.assert_not_called()
        query_feature(c, 'food', {'q': '鸡蛋'})
        self.assertEqual(c.call.call_args.args[0], 'diet/food_search')
        self.assertEqual(json.loads(c.call.call_args.args[1]['data']), {'word': '鸡蛋'})

    def test_routes_detail_does_not_accept_an_arbitrary_endpoint(self):
        c = self.client()
        with self.assertRaises(ValueError):query_feature(c, 'deleteFitnessData')
        with self.assertRaises(ValueError):query_feature(c, 'route_detail', {'id': ''})
        c.get_routes_info.return_value = {'result': []}
        query_feature(c, 'route_detail', {'id': 'synthetic/route'})
        c.get_routes_info.assert_called_once_with(['synthetic/route'])

    def test_medical_and_project_queries_use_seconds_and_read_endpoints(self):
        for section, endpoint in [('medical', 'data/get_medical_data_by_time'), ('project', 'data/get_project_data_by_time')]:
            c = self.client()
            query_feature(c, section, {'days': 7}, now_ms=1700000000000)
            self.assertEqual(c.call.call_args.args[0], endpoint)
            self.assertEqual(json.loads(c.call.call_args.args[1]['data'])['start_time'], 1700000000-7*86400)

    def test_nested_credentials_and_signed_urls_are_not_returned(self):
        result = record({'key': 'steps', 'value': json.dumps({'steps': 12, 'url': 'https://private.invalid/?signature=synthetic', 'secret': 'synthetic', 'nested': {'token': 'synthetic', 'name': 'safe', 'fileUrl': 'synthetic'}})})
        encoded = json.dumps(result)
        self.assertNotIn('synthetic', encoded)
        self.assertNotIn('"data"', encoded)
        self.assertIn('safe', encoded)

    def test_food_weight_is_not_labelled_as_body_weight_kg(self):
        row = record({'weight': 100}, section='food')
        self.assertEqual(row['fields'][0]['label'], '重量')
        self.assertEqual(row['fields'][0]['unit'], '')

    def test_local_mirror_is_readonly_and_does_not_contact_cloud(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'health.db'
            db = sqlite3.connect(path)
            db.execute('CREATE TABLE records(family TEXT,key TEXT,ts INT,value TEXT)')
            db.execute('INSERT INTO records VALUES (?,?,?,?)', ('fitness','steps',1234,'{"steps":12}'))
            db.commit();db.close()
            before = path.read_bytes()
            c = self.client()
            pack = query_feature(c, 'latest', mirror=path)
            self.assertEqual(pack['source'], 'mirror')
            self.assertEqual(pack['items'][0]['time'], 1234)
            self.assertEqual([f['key'] for f in pack['items'][0]['fields']], ['steps'])
            c.get_latest_fitness_data.assert_not_called()
            self.assertEqual(path.read_bytes(), before)

    def test_large_nested_records_are_bounded_for_sync_without_silent_loss(self):
        c = self.client()
        c.get_diet_records_by_time.return_value = {'diet_records': [
            {'name': 'synthetic', **{f'field{k}': ['x'*2000]*50 for k in range(16)}} for _ in range(50)
        ]}
        pack = query_feature(c, 'diet')
        self.assertTrue(pack['hasMore'])
        self.assertGreater(len(pack['items']), 0)
        self.assertLess(len(json.dumps(pack).encode('utf-8')), 60000)
        self.assertIn('已截取', pack['items'][0]['fields'][1]['value'])

    def test_empty_response_and_page_cap_are_distinct(self):
        self.assertEqual(unpack({'result': None}), ([], False))
        rows, more = unpack({'result': {'diet_records': [], 'has_more': True}})
        self.assertEqual(rows, [])
        self.assertTrue(more)
        with self.assertRaises(ValueError):query_feature(self.client(), 'latest', {'days': 1000})

    def test_one_failed_snapshot_does_not_discard_other_sections(self):
        clients = []
        def factory():
            c = self.client()
            c.get_latest_fitness_data.return_value = {'result': {'data_list': []}}
            c.get_diet_records_by_time.return_value = {'diet_records': []}
            c.get_routes_list.return_value = {'route_list': []}
            clients.append(c)
            return c
        with patch('cloud_api.MiHealthCloudAPI.get_current_week_training_plan', side_effect=AuthError('synthetic')):
            packs = collect_feature_snapshots(factory)
        self.assertTrue(packs['latest']['ok'])
        self.assertFalse(packs['training']['ok'])
        self.assertEqual(packs['training']['code'], 'XIAOMI_AUTH')
        for c in clients:c.http.close.assert_called_once()

    def test_standalone_endpoint_is_readonly_and_validates_section(self):
        spec = importlib.util.spec_from_file_location('feature_test_server', Path(__file__).resolve().parents[1]/'server.py')
        module = importlib.util.module_from_spec(spec)
        with tempfile.TemporaryDirectory() as folder, patch('mihealth_client.load_config', return_value={'db': str(Path(folder)/'absent.db')}), patch('mihealth_client.client_from_config', return_value=self.client()), patch('builtins.print'):
            spec.loader.exec_module(module)
        http = module.app.test_client()
        self.assertEqual(http.get('/api/features/not_a_feature').status_code, 404)
        self.assertEqual(http.post('/api/features/food').status_code, 405)
        with patch.object(module, 'query_feature', return_value={'ok': True, 'items': []}) as query:
            response = http.get('/api/features/diet?days=30&refresh=1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(query.call_args.args[1], 'diet')


if __name__ == '__main__':unittest.main()

