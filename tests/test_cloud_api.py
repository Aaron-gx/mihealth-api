"""Golden APK DTO/verb regressions using an injected fake client only."""
import copy
import json
import math
import unittest
from unittest.mock import Mock

from cloud_api import ENDPOINTS, MiHealthCloudAPI


class CloudAPITests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.client.call.return_value = {"code": 0, "result": {}}
        self.api = MiHealthCloudAPI(self.client)

    def body(self):
        return json.loads(self.client.call.call_args.args[1]["data"])

    def test_construction_is_offline(self):
        self.client.call.assert_not_called()

    def test_latest_medical_uses_serialized_params_and_omits_null_time(self):
        self.api.request("FitnessApiService.getLatestMedicalData",
                         {"dataList": [{"key": "ecg", "limit": 1, "time": None}]})
        self.assertEqual(self.body(), {"params": [{"key": "ecg", "limit": 1}]})
        self.assertEqual(self.client.call.call_args.args[0], "data/get_latest_medical_data")

    def test_upload_fitness_serializes_nested_dto_aliases_and_preserves_input(self):
        body = {"phoneId": "synthetic-phone", "dataList": [
            {"sid": "synthetic-source", "key": "steps", "time": 100,
             "zoneOffsetInSec": 28800, "zoneName": "Asia/Shanghai", "value": '{"steps":1}'}]}
        before = copy.deepcopy(body)
        self.api.request("FitnessApiService.uploadFitnessData", body)
        self.assertEqual(body, before)
        self.assertEqual(self.body(), {"phone_id": "synthetic-phone", "data_list": [
            {"sid": "synthetic-source", "key": "steps", "time": 100,
             "zone_offset": 28800, "zone_name": "Asia/Shanghai", "value": '{"steps":1}'}]})
        self.assertEqual(self.client.call.call_args.kwargs["method"], "POST")
        self.assertEqual(self.client.call.call_args.kwargs["retries"], 0)
        self.assertFalse(self.client.call.call_args.kwargs["allow_auth_refresh"])

    def test_delete_fitness_uses_keys_instead_of_upload_list(self):
        self.api.delete_fitness_data("synthetic-phone", [{"sid": "source", "key": "steps", "time": 100}])
        self.assertEqual(self.body(), {"phone_id": "synthetic-phone",
                                       "keys": [{"sid": "source", "key": "steps", "time": 100}]})
        self.assertEqual(self.client.call.call_args.args[0], "data/delete_fitness_data")
        self.assertEqual(self.client.call.call_args.kwargs["retries"], 0)

    def test_fds_uses_healthapp_did_and_timestamp_alias(self):
        self.api.request("FDSApiService.getFDSDownloadUrl",
                         {"sid": "synthetic-did", "items": [{"suffix": "route", "timeStamp": 123}]})
        self.assertEqual(self.body(), {"did": "synthetic-did", "items": [{"suffix": "route", "timestamp": 123}]})
        self.assertEqual(self.client.call.call_args.kwargs,
                         {"method": "GET", "prefix": "/healthapp/", "signature_prefix": "healthapp/"})

    def test_food_search_preserves_unicode_in_compact_json(self):
        self.api.search_food("米饭")
        raw = self.client.call.call_args.args[1]["data"]
        self.assertEqual(raw, '{"word":"米饭"}')
        self.assertEqual(self.client.call.call_args.args[0], "diet/food_search")

    def test_weight_plan_updates_apply_nested_update_mask(self):
        self.api.update_weight_loss_plan({"planId": 3, "reminderSwitch": True,
                                          "updateMask": {"paths": ["reminder_switch"]},
                                          "planContent": {"initializer": {"courseTags": [{"group": "type", "values": []}]}}})
        self.assertEqual(self.body(), {"plan_id": 3, "reminder_switch": True,
                                       "update_mask": {"paths": ["reminder_switch"]},
                                       "plan_content": {"initializer": {"course_tags": [{"group": "type", "values": []}]}}})

    def test_get_mutations_never_enable_automatic_replay(self):
        for endpoint in ("WeightApiService.collectFoodCancel", "WeightApiService.setWeightLossUserProfile",
                         "TrainingPlanApiService.stopAbilityPlan", "TrainingPlanApiService.terminateHabitPlan",
                         "RouteService.collectRoute", "RouteService.routeClockIn", "FDSApiService.getFDSUploadUrl"):
            with self.subTest(endpoint=endpoint):
                spec = ENDPOINTS[endpoint]
                self.api.request(endpoint, {} if spec.has_data else None)
                self.assertEqual(self.client.call.call_args.kwargs["method"], "GET")
                self.assertEqual(self.client.call.call_args.kwargs["retries"], 0)
                self.assertFalse(self.client.call.call_args.kwargs["allow_auth_refresh"])

    def test_upload_url_preparation_disables_both_transport_and_auth_replay(self):
        for endpoint in ("FDSApiService.getFDSUploadUrl", "FDSApiService.getAlgoFileUploadUrl",
                         "TrackService.getTrackRunningRouteUploadUrl"):
            with self.subTest(endpoint=endpoint):
                self.api.request(endpoint, {})
                self.assertEqual(self.client.call.call_args.kwargs["retries"], 0)
                self.assertFalse(self.client.call.call_args.kwargs["allow_auth_refresh"])

    def test_route_list_and_info_are_post_reads(self):
        self.api.get_user_routes(100, 50, next_key="cursor")
        self.assertEqual(self.client.call.call_args.args[0], "running_route/get_user_routes_list")
        self.assertEqual(self.client.call.call_args.kwargs["method"], "POST")
        self.assertNotIn("retries", self.client.call.call_args.kwargs)
        self.assertNotIn("allow_auth_refresh", self.client.call.call_args.kwargs)
        self.api.get_user_route_info(["synthetic-route"])
        self.assertEqual(self.body(), {"route_ids": ["synthetic-route"]})
        self.assertEqual(self.client.call.call_args.kwargs["method"], "POST")

    def test_no_data_endpoints_send_no_synthetic_json_parameter(self):
        self.api.get_current_week_training_plan()
        self.assertEqual(self.client.call.call_args.args, ("smart_running/week_plan", {}))
        with self.assertRaisesRegex(ValueError, "no JSON data"):
            self.api.request("FitnessApiService.getCurWeekTrainingPlan", {"unexpected": 1})

    def test_stat_default_request_matches_observed_apk_no_time_window(self):
        self.api.get_stat_data_by_time("daily", "sleep")
        self.assertEqual(self.body(), {"tag": "daily", "key": "sleep", "reverse": True, "limit": 50})

    def test_diet_summary_key_list_canonicalizes_nested_fields(self):
        self.api.request("WeightApiService.getDietSummary", {
            "keyList": [{"granularity": "weekly", "statsType": "diet_stats_all",
                         "timestamp": 100, "zoneOffset": 28800}]})
        self.assertEqual(self.body(), {"key_list": [{"granularity": "weekly", "stats_type": "diet_stats_all",
                                                     "time": 100, "zone_offset": 28800}]})

    def test_diet_summary_convenience_requires_explicit_period_context(self):
        with self.assertRaisesRegex(ValueError, "granularity"):
            self.api.get_diet_summary([{"time": 100}])
        self.client.call.assert_not_called()

    def test_canonical_alias_conflicts_are_rejected_before_transport(self):
        with self.assertRaisesRegex(ValueError, "phone_id"):
            self.api.request("FitnessApiService.uploadFitnessData", {"phoneId": "a", "phone_id": "b"})
        self.client.call.assert_not_called()

    def test_unknown_endpoint_and_dynamic_url_are_not_silently_dispatched(self):
        for endpoint in ("unknown", "FDSApiService.downloadRoute", "TrainingPlanApiService.getAbilityPlanQuestion"):
            with self.subTest(endpoint=endpoint), self.assertRaisesRegex(ValueError, "unknown fixed"):
                self.api.request(endpoint)
        self.client.call.assert_not_called()

    def test_invalid_json_values_are_rejected_before_transport(self):
        with self.assertRaises(ValueError):
            self.api.request("FitnessApiService.uploadFitnessData", {"phone_id": "synthetic", "value": math.nan})
        with self.assertRaises(TypeError):
            self.api.request("FitnessApiService.uploadFitnessData", "{}")
        self.client.call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
