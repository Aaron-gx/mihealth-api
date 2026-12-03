"""Synthetic account fixtures; this suite never sends login or 2FA requests."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import requests

import login


def response(body, headers=None, status=200):
    r = Mock(spec=requests.Response)
    r.text = body if isinstance(body, str) else "&&&START&&&" + json.dumps(body)
    r.status_code = status
    r.headers = headers or {}
    return r


def session():
    s = Mock(spec=requests.Session)
    s.cookies = requests.cookies.RequestsCookieJar()
    return s


class LoginTests(unittest.TestCase):
    def setUp(self):
        # Fail closed if an unmocked code path attempts real account traffic.
        guard = patch.object(requests.sessions.Session, "request",
                             side_effect=AssertionError("network is forbidden in offline tests"))
        guard.start()
        self.addCleanup(guard.stop)

    def test_password_hash_is_single_uppercase_md5(self):
        self.assertEqual(login.hash_password("password"), "5F4DCC3B5AA765D61D8327DEB882CF99")

    def test_json_security_prefix_and_malformed_body(self):
        self.assertEqual(login._json_body('&&&START&&&{"code":0}'), {"code": 0})
        self.assertEqual(login._json_body("not JSON"), {})
        self.assertEqual(login._json_body("{broken"), {})

    def test_generated_device_identifier_is_shared_by_session_and_identity(self):
        with patch.object(login, "_device_id", return_value="SYNTHETIC-DEVICE") as generate, \
                patch.object(login, "_session", return_value=session()) as create:
            s = login.new_login_session()
        generate.assert_called_once()
        create.assert_called_once_with(None, "SYNTHETIC-DEVICE")
        self.assertEqual(s.__dict__["_mih_device_id"], login.md5_upper("SYNTHETIC-DEVICE"))

    def test_explicit_device_identifier_is_preserved(self):
        with patch.object(login, "_device_id") as generate, \
                patch.object(login, "_session", return_value=session()) as create:
            s = login.new_login_session(device_id="explicit")
        generate.assert_not_called()
        create.assert_called_once_with(None, "explicit")
        self.assertEqual(s.__dict__["_mih_device_id"], login.md5_upper("explicit"))

    def test_network_retry_has_no_sleep_after_last_attempt(self):
        s = session()
        s.get.side_effect = requests.Timeout("synthetic timeout")
        with patch.object(login.time, "sleep") as sleep:
            with self.assertRaisesRegex(login.LoginError, "2"):
                login._req(s, "get", "https://example.invalid", tries=2)
        self.assertEqual(s.get.call_count, 2)
        sleep.assert_called_once_with(1)

    def test_password_login_captcha_returns_challenge_without_sts(self):
        s = session()
        s.get.return_value = response({"_sign": "synthetic-sign"})
        s.post.return_value = response({"code": 87001, "captchaUrl": "/synthetic-captcha"})
        with self.assertRaises(login.LoginError) as raised:
            login.login_with_password("synthetic-user", "password", session=s)
        self.assertEqual(raised.exception.captcha_url, "/synthetic-captcha")
        self.assertEqual(s.get.call_count, 1)
        fields = s.post.call_args.kwargs["params"]
        self.assertEqual(fields["hash"], "5F4DCC3B5AA765D61D8327DEB882CF99")
        self.assertNotIn("password", fields)

    def test_password_login_missing_sts_token_is_an_error(self):
        s = session()
        s.get.side_effect = [response({"_sign": "synthetic-sign"}), response({})]
        s.post.return_value = response({"ssecurity": "synthetic-security", "location": "https://example.invalid/sts"})
        with self.assertRaisesRegex(login.LoginError, "serviceToken"):
            login.login_with_password("synthetic-user", "password", session=s)

    def test_password_login_extracts_sts_token_without_returning_password(self):
        s = session()
        s.get.side_effect = [response({"_sign": "synthetic-sign"}),
                             response({}, {"Set-Cookie": "serviceToken=synthetic-token; Secure"})]
        s.post.return_value = response({"ssecurity": "synthetic-security", "cUserId": "synthetic-cuid",
                                       "userId": "1", "passToken": "synthetic-pass-token",
                                       "location": "https://example.invalid/sts"})
        result = login.login_with_password("synthetic-user", "synthetic-password", session=s)
        self.assertEqual(result["service_token"], "synthetic-token")
        self.assertNotIn("synthetic-password", json.dumps(result))

    def test_pass_token_exchange_authenticates_first_request_and_disables_sts_redirect(self):
        s = session()
        s.get.side_effect = [response({"code": 0, "location": "https://example.invalid/sts",
                                      "ssecurity": "synthetic-security"}),
                             response({}, {"Set-Cookie": "serviceToken=synthetic-token; Secure"})]
        with patch.object(login, "_session", return_value=s):
            result = login.exchange_pass_token("synthetic-pass", "synthetic-cuid", "1")
        first = s.get.call_args_list[0]
        self.assertEqual(first.kwargs["cookies"]["passToken"], "synthetic-pass")
        self.assertFalse(s.get.call_args_list[1].kwargs["allow_redirects"])
        self.assertEqual(result["service_token"], "synthetic-token")

    def test_2fa_missing_sts_token_is_an_error(self):
        s = session()
        s.post.return_value = response({"code": 0, "location": "/identity/complete"})
        s.get.side_effect = [response({}),
                             response({"code": 0, "ssecurity": "synthetic-security",
                                       "location": "https://example.invalid/sts"}), response({})]
        with self.assertRaisesRegex(login.LoginError, "serviceToken"):
            login.finish_2fa(s, "000000", "synthetic-context")

    def test_refresh_without_refresh_material_fails_before_network(self):
        with patch.object(login, "exchange_pass_token") as exchange:
            with self.assertRaises(login.LoginError):
                login.refresh_session({})
        exchange.assert_not_called()

    def test_save_session_preserves_unrelated_configuration(self):
        # dir is this repository, so temporary artifacts remain on its volume.
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            path = Path(tmp) / "synthetic-config.json"
            path.write_text(json.dumps({"region": "abroad", "db": "synthetic.db"}), encoding="utf-8")
            login.save_session(str(path), {"service_token": "synthetic-token", "ts": 1})
            saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(saved["region"], "abroad")
        self.assertEqual(saved["db"], "synthetic.db")
        self.assertEqual(saved["service_token"], "synthetic-token")
        self.assertNotIn("password", saved)


if __name__ == "__main__":
    unittest.main()
