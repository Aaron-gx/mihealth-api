"""Offline protocol and regression checks. All credentials and rows are synthetic.

Run: python -m unittest discover -s tests -v
No configuration, health database, account or device is accessed.
"""
import base64
import copy
import json
import struct
import unittest
from unittest.mock import Mock, patch

import requests

import mihealth_client as client


SECURITY = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="
NONCE = "AQIDBAUGBwgAADA5"
# Independently encrypted using PyCryptodome ARC4(key=SHA256(security+nonce),
# drop=1024) for the UTF-8 bytes {"code":0,"result":{"ok":true}}.
SUCCESS_BODY = "hx+i7Oxtm+RkBsFV1reIkif8O6wa6KlWbl/3uD6LXw=="


def make_client(**kw):
    c = client.MiHealthClient(SECURITY, "synthetic-token", "synthetic-user", **kw)
    c.http.close()
    c.http = Mock(spec=requests.Session)
    return c


def response(status=200, body=None):
    r = Mock(spec=requests.Response)
    r.status_code = status
    r.text = SUCCESS_BODY if body is None else body
    r.headers = {}
    return r


def page(rows, cursor=None, more=False, field="data_list", watermark=None):
    result = {field: rows, "next_key": cursor, "has_more": more}
    if watermark is not None:
        result["watermark"] = watermark
    return {"code": 0, "result": result}


class CryptoTests(unittest.TestCase):
    def test_rc4_rfc6229_vector_c_and_python(self):
        # RFC 6229 section 2, 256-bit key 01..20, stream offset 1024.
        # https://www.rfc-editor.org/rfc/rfc6229.html#section-2
        key = bytes(range(1, 33))
        expected = bytes.fromhex("7fec5bfd9f9b89ce6548309092d7e958")
        self.assertEqual(client.RC4(key).crypt(bytes(16)), expected)
        with patch.object(client, "_ARC4", None):
            self.assertEqual(client.RC4(key).crypt(bytes(16)), expected)

    def test_rc4_stream_continues_across_chunks(self):
        key = bytes(range(32))
        for implementation in (None, client._ARC4):
            with self.subTest(implementation=bool(implementation)), patch.object(client, "_ARC4", implementation):
                one = client.RC4(key).crypt(b"a" * 4097)
                stream = client.RC4(key)
                chunks = stream.crypt(b"a") + stream.crypt(b"a" * 1024) + stream.crypt(b"a" * 3072)
                self.assertEqual(one, chunks)

    def test_rc4_rejects_wrong_session_key_size(self):
        for length in (0, 16, 31, 33):
            with self.subTest(length=length), self.assertRaises(ValueError):
                client.RC4(bytes(length))

    def test_session_key_known_synthetic_vector(self):
        self.assertEqual(client.session_key(SECURITY, NONCE),
                         "zpOiYVNmuEYAMZBLvMYis8u6BlPMysYpHV6S76d0LJY=")

    def test_nonce_is_big_endian_minute_with_millisecond_offset(self):
        with patch.object(client.random, "getrandbits", return_value=0x0102030405060708), \
                patch.object(client.time, "time", return_value=12344 * 60):
            nonce = client.gen_nonce(time_diff=60000)
        self.assertEqual(nonce, NONCE)
        self.assertEqual(struct.unpack(">i", base64.b64decode(nonce)[8:])[0], 12345)

    def test_encrypted_response_fixture(self):
        self.assertEqual(json.loads(client.decrypt_response(SUCCESS_BODY, NONCE, SECURITY)),
                         {"code": 0, "result": {"ok": True}})

    def test_hmac_sha256_rfc4231_vector(self):
        # RFC 4231 test case 1.
        digest = client.hmac_sha256_b64("Hi There", client.b64e(bytes([0x0B]) * 20))
        self.assertEqual(base64.b64decode(digest).hex(),
                         "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7")


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.nonce = patch.object(client, "gen_nonce", return_value=NONCE)
        self.nonce.start()
        self.addCleanup(self.nonce.stop)
        self.sleep = patch.object(client.time, "sleep")
        self.sleep_mock = self.sleep.start()
        self.addCleanup(self.sleep.stop)

    def test_signed_get_decrypts_response_and_carries_cookies(self):
        c = make_client()
        c.http.get.return_value = response()
        self.assertEqual(c.call("data/example", {"data": "{}"}),
                         {"code": 0, "result": {"ok": True}})
        args, kw = c.http.get.call_args
        self.assertEqual(args[0], "https://hlth.io.mi.com/app/v1/data/example")
        self.assertEqual(kw["cookies"], {"cUserId": "synthetic-user",
                                           "serviceToken": "synthetic-token", "locale": "zh_cn"})
        self.assertEqual(kw["params"]["_nonce"], NONCE)
        self.assertNotEqual(kw["params"]["data"], "{}")
        self.assertIn("signature", kw["params"])

    def test_post_uses_form_body(self):
        c = make_client()
        c.http.post.return_value = response()
        c.call("data/example", {"data": "{}"}, method="POST", retries=0)
        self.assertIn("data", c.http.post.call_args.kwargs)
        self.assertNotIn("params", c.http.post.call_args.kwargs)
        c.http.get.assert_not_called()

    def test_fds_wire_prefix_is_stripped_from_signature_path(self):
        c = make_client()
        c.http.get.return_value = response()
        with patch.object(client, "signed_encrypted", wraps=client.signed_encrypted) as signer:
            c.gen_fds_download_url("synthetic-sid", [{"suffix": "route", "timeStamp": 1}])
        self.assertEqual(c.http.get.call_args.args[0],
                         "https://hlth.io.mi.com/healthapp/service/gen_download_url")
        self.assertEqual(signer.call_args.args[1], "/service/gen_download_url")

    def test_prefix_normalization_including_root(self):
        for prefix, expected in (("healthapp", "/healthapp/data/example"),
                                 ("/healthapp/", "/healthapp/data/example"),
                                 ("", "/data/example"), ("/", "/data/example")):
            with self.subTest(prefix=prefix):
                c = make_client()
                c.http.get.return_value = response()
                c.call("/data/example", {"data": "{}"}, prefix=prefix)
                self.assertEqual(c.http.get.call_args.args[0], c.base + expected)

    def test_http_transient_statuses_retry_then_decrypt(self):
        for status in client.MiHealthClient.RETRY_STATUS:
            with self.subTest(status=status):
                c = make_client(max_retries=1)
                failed = response(status, "temporary")
                c.http.get.side_effect = [failed, response()]
                self.assertEqual(c.call("data/example", {"data": "{}"})["code"], 0)
                self.assertEqual(c.http.get.call_count, 2)
                failed.close.assert_called_once()

    def test_retry_budget_is_shared_between_timeout_and_http_failure(self):
        c = make_client(max_retries=2)
        c.http.get.side_effect = [requests.Timeout("synthetic"), response(503, "temporary"), response()]
        self.assertEqual(c.call("data/example", {"data": "{}"})["code"], 0)
        self.assertEqual(c.http.get.call_count, 3)

    def test_retries_zero_does_not_replay_post(self):
        c = make_client()
        c.http.post.return_value = response(503, "temporary")
        with self.assertRaisesRegex(client.ApiError, "HTTP 503"):
            c.call("data/example_write", {"data": "{}"}, method="POST", retries=0)
        c.http.post.assert_called_once()
        self.sleep_mock.assert_not_called()

    def test_non_retryable_http_status_fails_once(self):
        c = make_client()
        c.http.get.return_value = response(400, "invalid request")
        with self.assertRaisesRegex(client.ApiError, "HTTP 400"):
            c.call("data/example", {"data": "{}"})
        c.http.get.assert_called_once()

    def test_timeout_budget_exhaustion_raises_api_error(self):
        c = make_client(max_retries=1)
        c.http.get.side_effect = requests.Timeout("synthetic")
        with self.assertRaisesRegex(client.ApiError, "after 2 tries"):
            c.call("data/example", {"data": "{}"})
        self.assertEqual(c.http.get.call_count, 2)

    def test_auth_refresh_uses_new_cookie_once(self):
        def refresh(c, why):
            self.assertEqual(why, "HTTP 401")
            c.reload_credentials(service_token="synthetic-renewed")
            return True

        handler = Mock(side_effect=refresh)
        c = make_client(on_auth_error=handler)
        c.http.get.side_effect = [response(401, "expired"), response()]
        self.assertEqual(c.call("data/example", {"data": "{}"})["code"], 0)
        handler.assert_called_once()
        self.assertEqual(c.http.get.call_args.kwargs["cookies"]["serviceToken"], "synthetic-renewed")

    def test_repeated_auth_error_stops_after_one_refresh(self):
        handler = Mock(return_value=True)
        c = make_client(on_auth_error=handler)
        c.http.get.return_value = response(403, "expired")
        with self.assertRaises(client.AuthError):
            c.call("data/example", {"data": "{}"})
        handler.assert_called_once()
        self.assertEqual(c.http.get.call_count, 2)

    def test_mutation_can_disable_auth_refresh_replay(self):
        handler = Mock(return_value=True)
        c = make_client(on_auth_error=handler)
        c.http.post.return_value = response(401, "expired")
        with self.assertRaises(client.AuthError):
            c.call("data/example_write", {"data": "{}"}, method="POST", retries=0,
                   allow_auth_refresh=False)
        handler.assert_not_called()
        c.http.post.assert_called_once()

    def test_plaintext_business_auth_error_refreshes(self):
        handler = Mock(return_value=True)
        c = make_client(on_auth_error=handler)
        c.http.get.side_effect = [response(200, '{"code":2,"message":"auth expired"}'), response()]
        self.assertEqual(c.call("data/example", {"data": "{}"})["code"], 0)
        self.assertEqual(handler.call_args.args[1], "code=2")

    def test_nonzero_business_error_is_structured_and_not_empty_success(self):
        for code in (-8, "-8", 503, "503", "-8.0"):
            with self.subTest(code=code):
                c = make_client()
                c.http.get.return_value = response(200, json.dumps({"code": code, "message": "invalid params"}))
                with self.assertRaises(client.ApiError) as raised:
                    c.get_fitness_data_all("steps", 100000, 200000)
                self.assertEqual(raised.exception.code, int(float(code)))
                self.assertEqual(raised.exception.response["code"], code)
                c.http.get.assert_called_once()

    def test_string_zero_and_json_without_code_remain_supported(self):
        for body in ({"code": "0", "result": {}}, {"code": "0.0"}, {"result": {}}, [{"time": 1}]):
            with self.subTest(body=body):
                c = make_client()
                c.http.get.return_value = response(200, json.dumps(body))
                self.assertEqual(c.call("data/example", {"data": "{}"}), body)

    def test_string_auth_code_uses_refresh_path(self):
        handler = Mock(return_value=True)
        c = make_client(on_auth_error=handler)
        c.http.get.side_effect = [response(200, '{"code":"2","message":"expired"}'), response()]
        self.assertEqual(c.call("data/example", {"data": "{}"})["code"], 0)
        handler.assert_called_once()

    def test_raw_mode_preserves_ciphertext(self):
        c = make_client()
        c.http.get.return_value = response()
        self.assertEqual(c.call("data/example", {"data": "{}"}, decrypt=False), SUCCESS_BODY)


class PagingTests(unittest.TestCase):
    def test_fitness_cursor_overlap_and_window_filter(self):
        c = make_client()
        c.get_fitness_data_by_time = Mock(side_effect=[
            page([{"time": 201, "steps": 2}, {"time": 200, "steps": 3}], "a", True),
            page([{"time": 200, "steps": 5}, {"time": 100, "steps": 1}, {"time": 99}], "b", False),
        ])
        result = c.get_fitness_data_all("steps", 100000, 200000)
        self.assertEqual([r["time"] for r in result["data_list"]], [100, 200])
        self.assertEqual(result["data_list"][-1]["steps"], 5)
        self.assertFalse(result["has_more"])
        self.assertIsNone(c.get_fitness_data_by_time.call_args_list[0].args[-1])
        self.assertEqual(c.get_fitness_data_by_time.call_args_list[1].args[-1], "a")

    def test_streaming_time_pagination_includes_final_page_without_accumulation(self):
        c = make_client()
        c.get_fitness_data_by_time = Mock(side_effect=[
            page([{"time": 200}], "a", True), page([{"time": 100}], more=False),
        ])
        received = []
        result = c.get_fitness_data_all("steps", 100000, 200000,
                                       on_page=lambda rows, cursor, index: received.append((rows, cursor, index)))
        self.assertEqual(result, {"data_list": [], "has_more": False})
        self.assertEqual([entry[2] for entry in received], [0, 1])
        self.assertEqual(received[-1][0][0]["_t"], 100)

    def test_ascending_fitness_does_not_stop_on_old_first_page(self):
        c = make_client()
        c.get_fitness_data_by_time = Mock(side_effect=[
            page([{"time": 99}], "a", True), page([{"time": 100}], more=False),
        ])
        result = c.get_fitness_data_all("steps", 100000, 200000, reverse=False)
        self.assertEqual([r["time"] for r in result["data_list"]], [100])
        self.assertEqual(c.get_fitness_data_by_time.call_count, 2)

    def test_ascending_sport_does_not_stop_on_old_first_page(self):
        c = make_client()
        c.get_sport_records_by_time = Mock(side_effect=[
            page([{"time": 99}], "a", True, field="sport_records"),
            page([{"time": 100}], more=False, field="sport_records"),
        ])
        result = c.get_sport_records_all(100000, 200000, reverse=False)
        self.assertEqual([r["time"] for r in result["sport_records"]], [100])

    def test_descending_window_stops_below_start(self):
        c = make_client()
        c.get_fitness_data_by_time = Mock(return_value=page([{"time": 99}], "a", True))
        self.assertEqual(c.get_fitness_data_all("steps", 100000, 200000),
                         {"data_list": [], "has_more": False})
        c.get_fitness_data_by_time.assert_called_once()

    def test_page_cap_reports_incomplete(self):
        c = make_client()
        c.get_fitness_data_by_time = Mock(return_value=page([{"time": 100}], "a", True))
        self.assertTrue(c.get_fitness_data_all("steps", 100000, 200000, max_pages=1)["has_more"])

    def test_full_history_sends_entire_canonical_window(self):
        c = make_client()
        c.get_fitness_data_by_time = Mock(return_value=page([]))
        c.get_fitness_data_all("steps", 1, 10 * 86400000, full_history=True)
        # Old camelCase probes cannot justify shrinking a correct snake_case
        # request to the latest day. Preserve the caller's full range.
        self.assertEqual(c.get_fitness_data_by_time.call_args.args[1], 1)

    def test_watermark_final_page_is_persisted_and_cursor_advanced(self):
        c = make_client()
        c.call = Mock(side_effect=[page([{"time": 10}], more=True, watermark=11),
                                   page([{"time": 20}], watermark=12)])
        received = []
        result = c.sync_by_watermark("data/example", start_wm=10,
                                    on_page=lambda rows, wm, i: received.append((copy.deepcopy(rows), wm, i)))
        self.assertEqual(result, ([], 12, False))
        self.assertEqual([(r[1], r[2]) for r in received], [(11, 0), (12, 1)])
        self.assertEqual(received[-1][0][0]["_t"], 20)

    def test_watermark_zero_head_marker_keeps_previous_cursor(self):
        c = make_client()
        c.call = Mock(return_value=page([{"time": 20}], watermark=0))
        received = []
        result = c.sync_by_watermark("data/example", start_wm=99,
                                    on_page=lambda rows, wm, i: received.append((rows, wm, i)))
        self.assertEqual(result, ([], 99, False))
        self.assertEqual(received[0][1], 99)

    def test_watermark_seek_empty_page_continues_at_seed(self):
        c = make_client()
        c.call = Mock(side_effect=[page([], more=True, watermark=8),
                                   page([{"time": 20}], watermark=9)])
        items, wm, more = c.sync_by_watermark("data/example", start_wm=0)
        self.assertEqual([r["time"] for r in items], [20])
        self.assertEqual((wm, more), (9, False))
        request = json.loads(c.call.call_args_list[1].args[1]["data"])
        self.assertEqual(request["watermark"], 8)

    def test_watermark_no_progress_retains_incomplete_flag(self):
        c = make_client()
        c.call = Mock(return_value=page([], more=True, watermark=8))
        self.assertEqual(c.sync_by_watermark("data/example", start_wm=8), ([], 8, True))
        c.call.assert_called_once()

    def test_watermark_preserves_same_second_sources_keys_updates_and_deletion_order(self):
        c = make_client()
        events = [
            {"sid": "watch-a", "key": "heart_rate", "time": 100, "watermark": 11, "value": "hr"},
            {"sid": "watch-a", "key": "steps", "time": 100, "watermark": 12, "value": "first"},
            {"sid": "watch-b", "key": "steps", "time": 100, "watermark": 13, "value": "second"},
            {"sid": "watch-a", "key": "steps", "time": 100, "watermark": 14, "value": "updated"},
            {"sid": "watch-a", "key": "steps", "time": 100, "watermark": 15, "deleted": True},
        ]
        c.call = Mock(side_effect=[page(copy.deepcopy(events[:2]), more=True, watermark=12),
                                   page(copy.deepcopy(events[2:]), watermark=15)])
        items, watermark, more = c.sync_by_watermark("data/example", start_wm=10)
        self.assertEqual([{k: v for k, v in item.items() if k != "_t"} for item in items], events)
        self.assertEqual((watermark, more), (15, False))

    def test_watermark_preserves_server_event_order_instead_of_sorting_by_time(self):
        c = make_client()
        c.call = Mock(return_value=page([
            {"key": "steps", "time": 200, "watermark": 11},
            {"key": "steps", "time": 100, "watermark": 12},
        ], watermark=12))
        items, _, _ = c.sync_by_watermark("data/example", start_wm=10)
        self.assertEqual([item["time"] for item in items], [200, 100])

    def test_diet_resume_cursor_is_sent_and_then_advanced(self):
        c = make_client()
        c.call = Mock(side_effect=[page([{"time": 100}], "next", True, "diet_records"),
                                   page([{"time": 99}, {"time": 101}], field="diet_records")])
        result = c.get_diet_records_by_time(100, 200, next_key="resume")
        cursors = [json.loads(call.args[1]["data"])["next_key"] for call in c.call.call_args_list]
        self.assertEqual(cursors, ["resume", "next"])
        self.assertEqual([r["time"] for r in result["diet_records"]], [100, 101])

    def test_dex_serialized_names_for_latest_time_watermark_and_fds(self):
        c = make_client()
        c.call = Mock(return_value={"code": 0})
        c.get_latest_fitness_data([("steps", 1)])
        self.assertEqual(json.loads(c.call.call_args.args[1]["data"]),
                         {"params": [{"key": "steps", "limit": 1}]})
        c.get_fitness_data_by_time("steps", 1000, 2000)
        self.assertEqual(json.loads(c.call.call_args.args[1]["data"])["start_time"], 1)
        c.get_sport_records_by_time(1000, 2000)
        self.assertEqual(json.loads(c.call.call_args.args[1]["data"])["end_time"], 2)
        c.get_fitness_data_by_watermark("synthetic-phone", 42)
        self.assertEqual(json.loads(c.call.call_args.args[1]["data"]),
                         {"phone_id": "synthetic-phone", "watermark": 42})
        old_item = {"suffix": "route", "timeStamp": 123}
        c.gen_fds_download_url("synthetic-did", [old_item])
        self.assertEqual(json.loads(c.call.call_args.args[1]["data"]),
                         {"did": "synthetic-did", "items": [{"suffix": "route", "timestamp": 123}]})
        self.assertEqual(old_item, {"suffix": "route", "timeStamp": 123})

    def test_diet_summary_window_builds_local_midnight_second_keys(self):
        c = make_client()
        c.call = Mock(return_value={"code": 0})
        # +08:00's next midnight is 16:00 UTC, not 00:00 UTC.
        c.get_diet_summary(57599, 57600)
        self.assertEqual(json.loads(c.call.call_args.args[1]["data"]), {"key_list": [
            {"granularity": "daily", "stats_type": "diet_stats_all", "time": -28800, "zone_offset": 28800},
            {"granularity": "daily", "stats_type": "diet_stats_all", "time": 57600, "zone_offset": 28800},
        ]})

    def test_diet_summary_explicit_keys_do_not_infer_defaults(self):
        c = make_client()
        c.call = Mock(return_value={"code": 0})
        keys = [{"granularity": "monthly", "stats_type": "diet_stats_all", "time": 0, "zone_offset": 0}]
        c.get_diet_summary_keys(keys)
        self.assertEqual(json.loads(c.call.call_args.args[1]["data"]), {"key_list": keys})
        with self.assertRaises(ValueError):
            c.get_diet_summary_keys([{"time": 0}])
        with self.assertRaises(ValueError):
            c.get_diet_summary(200, 100)

    def test_legacy_routes_convenience_uses_post(self):
        c = make_client()
        c.call = Mock(return_value=page([], field="route_list"))
        c.get_routes_list()
        self.assertEqual(c.call.call_args.kwargs["method"], "POST")
        payload = json.loads(c.call.call_args.args[1]["data"])
        self.assertEqual(payload['next_key'], '')
        self.assertEqual(payload['limit'], 10)
        self.assertIs(payload['reverse'], False)
        with self.assertRaises(ValueError):c.get_routes_list(limit=50)
        c.get_routes_info(["synthetic-route"])
        self.assertEqual(c.call.call_args.kwargs["method"], "POST")


if __name__ == "__main__":
    unittest.main()
