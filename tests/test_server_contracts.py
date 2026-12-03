"""Import the gateway with fake credentials and a nonexistent isolated DB."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mihealth_client import ApiError, MiHealthClient


class GatewayContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.calls = []

        class FakeClient:
            def call(self, path, params, **kwargs):
                cls.calls.append((path, json.loads(params.get("data", "{}")), kwargs))
                return {"code": 0, "result": {"data_list": [], "summaries": [], "has_more": False}}

        fake = FakeClient()
        spec = importlib.util.spec_from_file_location("isolated_test_gateway", Path(__file__).resolve().parents[1] / "server.py")
        cls.gateway = importlib.util.module_from_spec(spec)
        with patch("mihealth_client.load_config", return_value={"db": str(Path(cls.temp.name) / "missing.db")}), \
             patch("mihealth_client.client_from_config", return_value=fake), patch("builtins.print"):
            spec.loader.exec_module(cls.gateway)
        cls.gateway.app.testing = True

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.calls.clear()
        self.http = self.gateway.app.test_client()

    def test_health_time_routes_use_canonical_seconds_and_cursor(self):
        for route in ["medical", "project", "aggregated"]:
            with self.subTest(route=route):
                self.calls.clear()
                response = self.http.get(f"/api/{route}?start=1700000000123&end=1700000600999")
                self.assertEqual(response.status_code, 200)
                data = self.calls[0][1]
                self.assertEqual((data["start_time"], data["end_time"]), (1700000000, 1700000600))
                self.assertNotIn("startTime", data)
                self.assertNotIn("cursor", data)
                self.assertIn("next_key", data)

    def test_stat_omits_unverified_window_and_accepts_explicit_raw_values(self):
        self.http.get("/api/stat/sleep")
        self.assertNotIn("start_time", self.calls[-1][1])
        self.assertNotIn("end_time", self.calls[-1][1])
        self.http.get("/api/stat/sleep?start_time=100&end_time=200")
        self.assertEqual(self.calls[-1][1]["start_time"], 100)
        self.assertEqual(self.http.get("/api/stat/sleep?start=100000").status_code, 400)

    def test_summary_uses_real_defaults_and_reads_summaries(self):
        with patch.object(self.gateway.client, "call", return_value={"code": 0, "result": {"summaries": [{"synthetic": True}]}}):
            response = self.http.get("/api/sport_summary")
        self.assertEqual(response.json["items"], [{"synthetic": True}])
        self.http.get("/api/sport_summary")
        params = self.calls[-1][1]
        self.assertEqual(params["granularity"], "total")
        self.assertEqual(params["limit"], 1)
        self.assertEqual(params["stats_type"], "sport_stats_all")
        self.assertEqual(params["zone_offset"], 0)
        self.assertNotIn("start_time", params)
        self.http.get("/api/sport_summary?category=running&granularity=daily")
        self.assertEqual(self.calls[-1][1]["stats_type"], "sport_stats_category")
        self.assertEqual(self.calls[-1][1]["limit"], 100)

    def test_relative_uid_wire_name_and_latest_does_not_add_time_window(self):
        self.assertEqual(self.http.get("/api/relatives/fitness_data").status_code, 400)
        self.http.get("/api/relatives/fitness_data?target=synthetic&start=100000&end=200000")
        params = self.calls[-1][1]
        self.assertEqual(params["relative_uid"], "synthetic")
        self.assertEqual(params["start_time"], 100)
        self.assertNotIn("target", params)
        self.http.get("/api/relatives/latest_data?target=synthetic")
        self.assertEqual(self.calls[-1][1], {"relative_uid": "synthetic"})

    def test_cloud_business_error_is_json_not_empty_success(self):
        with patch.object(self.gateway.client, "call", side_effect=ApiError("invalid request", code=-8)):
            response = self.http.get("/api/medical")
        self.assertEqual(response.status_code, 502)
        self.assertFalse(response.json["ok"])
        self.assertEqual(response.json["code"], -8)

    def test_project_watermark_uses_project_endpoint_without_data(self):
        with patch.object(self.gateway.client, "call", return_value={"code": 0, "result": {"watermark": 42}}) as call:
            response = self.http.get("/api/watermark_feed/project")
        self.assertEqual(response.json["cursor"], 42)
        call.assert_called_once_with("data/get_max_project_data_watermark", {})

    def test_sport_category_pagination_parameters_are_forwarded(self):
        self.http.get("/api/sport_categories?limit=20&next_key=synthetic")
        self.assertEqual(self.calls[-1][1], {"limit": 20, "next_key": "synthetic"})

    def test_repeating_cursor_reports_incomplete_without_hundred_requests(self):
        with patch.object(self.gateway.client, "call", return_value={"code": 0, "result": {"data_list": [], "has_more": True, "next_key": "same"}}) as call:
            response = self.http.get("/api/medical")
        self.assertTrue(response.json["has_more"])
        self.assertIn("incomplete_reason", response.json)
        self.assertEqual(call.call_count, 2)


class CorrectedWindowTests(unittest.TestCase):
    def test_stalled_cloud_cursor_does_not_claim_full_history_complete(self):
        client = MiHealthClient("synthetic", "synthetic", "synthetic")
        with patch.object(client, "call", return_value={"code": 0, "result": {"has_more": True, "next_key": "same", "data_list": []}}) as call:
            result = client.get_fitness_data_all("steps", 0, 1000000000, full_history=True)
            self.assertTrue(result["has_more"])
            self.assertEqual(call.call_count, 2)
        with patch.object(client, "call", return_value={"code": 0, "result": {"has_more": True}}):
            result = client.get_fitness_data_all("steps", 0, 1000000000, full_history=True)
            self.assertTrue(result["has_more"])
        client.http.close()

    def test_fitness_and_sport_do_not_shrink_requested_window_to_one_day(self):
        client = MiHealthClient("synthetic", "synthetic", "synthetic")
        start, end = 100000000, 1000000000
        with patch.object(client, "call", return_value={"code": 0, "result": {}}) as call:
            client.get_fitness_data_all("steps", start, end, full_history=True)
            self.assertEqual(json.loads(call.call_args.args[1]["data"])["start_time"], start // 1000)
            client.get_sport_records_all(start, end, full_history=True)
            self.assertEqual(json.loads(call.call_args.args[1]["data"])["start_time"], start // 1000)
        client.http.close()


if __name__ == "__main__":
    unittest.main()
