import json
import socket
import threading
import unittest
from unittest import mock
from datetime import datetime, timezone
from pathlib import Path

from claude_usage_display import usage
from claude_usage_display.usage import describe_limits, parse_retry_after, parse_usage

FIXTURE = Path(__file__).parent / "fixtures" / "usage_response.json"


def load_fixture() -> dict:
    return json.loads(FIXTURE.read_text())


class ParseUsageTest(unittest.TestCase):
    def test_three_meters_from_limits(self):
        session, weekly, fable = parse_usage(load_fixture())
        self.assertEqual((session.label, session.percent), ("5時間", 26.0))
        self.assertEqual((weekly.label, weekly.percent), ("週次", 3.0))
        self.assertEqual((fable.label, fable.percent), ("Fable週次", 0.0))
        self.assertEqual(session.resets_at, datetime(2026, 10, 5, 7, 29, 59, 962121, tzinfo=timezone.utc))
        self.assertEqual(fable.resets_at, datetime(2026, 10, 12, 1, 0, tzinfo=timezone.utc))

    def test_model_name_is_case_insensitive(self):
        *_, fable = parse_usage(load_fixture(), model="fable")
        self.assertEqual(fable.percent, 0.0)

    def test_unknown_model_has_no_value(self):
        *_, other = parse_usage(load_fixture(), model="Opus")
        self.assertEqual((other.label, other.percent, other.resets_at), ("Opus週次", None, None))

    def test_falls_back_to_legacy_windows_without_limits(self):
        body = load_fixture()
        del body["limits"]
        session, weekly, fable = parse_usage(body)
        self.assertEqual(session.percent, 26.0)
        self.assertEqual(weekly.percent, 3.0)
        self.assertIsNone(fable.percent)

    def test_session_comes_only_from_limits_when_limits_exist(self):
        # 検証済みの Ultra は 5 時間の制限が無い（2026-11-02）。limits から session が消えたら、古い five_hour が
        # 残っていても使わず、値なしにする（画面で気づけるように）
        body = load_fixture()
        body["limits"] = [e for e in body["limits"] if e["kind"] != "session"]
        self.assertIsNotNone(body.get("five_hour"))
        session, weekly, _fable = parse_usage(body)
        self.assertEqual((session.label, session.percent, session.resets_at), ("5時間", None, None))
        self.assertIsNotNone(weekly.percent)

    def test_describe_limits(self):
        body = {"limits": [
            {"kind": "session", "percent": 16, "is_active": True},
            {"kind": "weekly_all", "percent": 9, "is_active": False},
            {"kind": "weekly_scoped", "scope": {"model": {"id": None, "display_name": "Fable"}}, "is_active": False},
        ]}
        self.assertEqual(describe_limits(body), ("session・is_active", "weekly_all", "weekly_scoped（Fable）"))
        self.assertEqual(describe_limits({}), ())

    def test_limits_not_a_list_degrades_to_legacy_windows(self):
        body = load_fixture()
        body["limits"] = {"unexpected": "shape"}
        session, *_ = parse_usage(body)
        self.assertEqual(session.percent, 26.0)

    def test_active_entry_wins_among_duplicates(self):
        body = load_fixture()
        body["limits"] = [
            {"kind": "session", "percent": 10, "is_active": False},
            {"kind": "session", "percent": 55, "is_active": True},
        ]
        session, *_ = parse_usage(body)
        self.assertEqual(session.percent, 55.0)

    def test_boolean_is_not_a_percent(self):
        body = {"limits": [{"kind": "session", "percent": True}]}
        session, *_ = parse_usage(body)
        self.assertIsNone(session.percent)


class RetryAfterTest(unittest.TestCase):
    def test_seconds(self):
        self.assertEqual(parse_retry_after("120"), 120)

    def test_capped(self):
        self.assertEqual(parse_retry_after("999999"), 3600)

    def test_http_date(self):
        now = datetime(2026, 10, 5, 7, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(parse_retry_after("Mon, 05 Oct 2026 07:05:00 GMT", now), 300)

    def test_garbage(self):
        self.assertIsNone(parse_retry_after("soon"))
        self.assertIsNone(parse_retry_after(None))



class RateLimitTest(unittest.TestCase):
    def raise_429(self, headers):
        import email.message
        import urllib.error

        message = email.message.Message()
        for name, value in headers.items():
            message[name] = value
        error = urllib.error.HTTPError(usage.USAGE_URL, 429, "Too Many Requests", message, None)
        with mock.patch.object(usage._opener, "open", side_effect=error), \
                self.assertRaises(usage.UsageError) as raised:
            usage.fetch_raw("token-value")
        return raised.exception

    def test_429_keeps_retry_after_and_rate_limit_headers_for_the_log(self):
        error = self.raise_429({"Retry-After": "212", "anthropic-ratelimit-unified-status": "rejected",
                                "request-id": "req_123", "set-cookie": "secret"})
        self.assertTrue(error.rate_limited)
        self.assertEqual((error.message, error.retry_after), ("取得の間隔を空けています", 212))
        self.assertEqual(error.detail, "HTTP 429。Retry-After: 212 → 212 秒。anthropic-ratelimit-unified-status: rejected")
        self.assertNotIn("token-value", error.detail)

    def test_429_without_retry_after(self):
        error = self.raise_429({})
        self.assertIsNone(error.retry_after)
        self.assertEqual(error.detail, "HTTP 429。Retry-After: なし")


class ConnectionTest(unittest.TestCase):
    def test_a_response_cut_off_midway_is_a_connection_error(self):
        # IncompleteRead は OSError ではないので、2026-12-24 までは捕まえられず、常駐が落ちた
        server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(server.close)

        def serve():
            connection, _ = server.accept()
            connection.recv(4096)
            connection.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 500\r\n\r\n{"limits":')
            connection.close()

        threading.Thread(target=serve, daemon=True).start()
        with mock.patch.object(usage, "USAGE_URL", f"http://127.0.0.1:{server.getsockname()[1]}/"), \
                self.assertRaises(usage.UsageError) as raised:
            usage.fetch_raw("SECRET-TOKEN", timeout=5)
        self.assertEqual((raised.exception.message, raised.exception.transient), ("通信できません", True))
        self.assertIn("IncompleteRead", raised.exception.detail)
        self.assertNotIn("SECRET-TOKEN", raised.exception.detail)

    def test_every_address_is_listed_when_none_connects(self):
        # 標準の処理は最後の宛先（経路の無い IPv6）の理由だけを返し、本当の理由が分からなかった（2026-12-25）
        failed = ExceptionGroup("x", [TimeoutError("timed out"), OSError(65, "No route to host")])
        with mock.patch.object(usage.socket, "create_connection", side_effect=failed), \
                self.assertRaises(usage.UsageError) as raised:
            usage.fetch_raw("SECRET-TOKEN", timeout=1)
        self.assertEqual(raised.exception.detail, "TimeoutError: timed out、OSError: [Errno 65] No route to host")
        self.assertTrue(raised.exception.transient)

    def test_an_unexpected_shape_is_an_error_message_not_a_crash(self):
        for body in ({"limits": [{"kind": "weekly_scoped", "scope": "Fable"}]},
                     {"limits": [{"kind": "weekly_scoped", "scope": {"model": ["Fable"]}}]}):
            with self.subTest(body=body), mock.patch.object(usage, "read_access_token", return_value="x"), \
                    mock.patch.object(usage, "fetch_raw", return_value=body), \
                    self.assertRaises(usage.UsageError) as raised:
                usage.fetch_snapshot()
            self.assertEqual(raised.exception.message, "応答を読めません")

    def test_percent_must_be_a_finite_number(self):
        for value in (float("nan"), float("inf"), "5", True, None):
            self.assertIsNone(usage._percent(value))
        self.assertEqual(usage._percent(47), 47.0)

    def test_the_reason_is_taken_out_of_urlerror(self):
        error = usage.urllib.error.URLError(ConnectionResetError(54, "Connection reset by peer"))
        with mock.patch.object(usage._opener, "open", side_effect=error), \
                self.assertRaises(usage.UsageError) as raised:
            usage.fetch_raw("x")
        self.assertTrue(raised.exception.detail.startswith("ConnectionResetError: "))
        self.assertTrue(raised.exception.transient)


if __name__ == "__main__":
    unittest.main()
