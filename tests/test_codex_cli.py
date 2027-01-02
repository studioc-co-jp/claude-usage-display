import stat
import tempfile
import textwrap
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

from claude_usage_display import codex_cli as codex

NOW = datetime(2027, 1, 3, 1, 0, tzinfo=timezone.utc)
FIVE_HOURS = {"usedPercent": 40, "windowDurationMins": 300, "resetsAt": 1798923680}
WEEKLY = {"usedPercent": 12, "windowDurationMins": 10080, "resetsAt": 1799510480}
MONTHLY = {"usedPercent": 1, "windowDurationMins": 43200, "resetsAt": 1801495936}


def response(primary=None, secondary=None):
    return {"id": 2, "result": {"rateLimits": {"limitId": "codex", "primary": primary, "secondary": secondary}}}


class ParseTest(unittest.TestCase):
    def test_the_week_is_chosen_by_its_length_not_by_its_place(self):
        for windows in ((FIVE_HOURS, WEEKLY), (WEEKLY, FIVE_HOURS), (WEEKLY, MONTHLY), (WEEKLY, None)):
            with self.subTest(windows=windows):
                (meter,) = codex.parse_limits(response(*windows), NOW).meters
                self.assertEqual((meter.label, meter.percent), ("週次", 12.0))
                self.assertEqual(meter.resets_at, datetime(2027, 1, 9, 16, 1, 20, tzinfo=timezone.utc))

    def test_without_a_week_the_longest_window_is_shown_with_its_own_name(self):
        # 無料のプランは 30 日の枠だけ（2027-01-03）
        for windows, label in (((MONTHLY, None), "月間"), ((FIVE_HOURS, None), "5時間"),
                               ((FIVE_HOURS, {"usedPercent": 3, "windowDurationMins": 1440}), "1日")):
            with self.subTest(windows=windows):
                self.assertEqual(codex.parse_limits(response(*windows), NOW).meters[0].label, label)

    def test_missing_reset_time(self):
        (meter,) = codex.parse_limits(response({"usedPercent": 0, "windowDurationMins": 10080}), NOW).meters
        self.assertEqual((meter.percent, meter.resets_at), (0.0, None))

    def test_errors_become_short_japanese_without_the_original_text(self):
        for error, message in (({"code": -32600, "message": "codex account authentication required to read rate limits"},
                                "ログインしていません"),
                               ({"code": -32603, "message": "failed for someone@example.com"}, "利用枠を読めません")):
            with self.subTest(error=error), self.assertRaises(codex.CodexError) as caught:
                codex.parse_limits({"id": 2, "error": error}, NOW)
            self.assertEqual(caught.exception.message, message)
            self.assertNotIn("example.com", str(caught.exception.detail))
        with self.assertRaises(codex.CodexError):
            codex.parse_limits(response(), NOW)


class ReaderTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def fake(self, body):
        """標準入出力で答える、偽の codex。"""
        path = self.folder / "codex"
        path.write_text("#!/usr/bin/python3\nimport json, os, signal, sys, time\n"
                        f"open({str(self.folder / 'pid')!r}, 'w').write(str(os.getpid()))\n" + textwrap.dedent(body))
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        return codex.CodexReader(str(path), self.folder / "work")

    def assert_gone(self):
        import os
        with self.assertRaises(ProcessLookupError):
            os.kill(int((self.folder / "pid").read_text()), 0)

    def test_asks_in_order_and_ends_the_process(self):
        reader = self.fake(f"""
            asked = [json.loads(sys.stdin.readline()).get("method") for _ in range(3)]
            assert sys.argv[1:] == ["app-server"] and asked == ["initialize", "initialized", "account/rateLimits/read"]
            print(json.dumps({{"id": 1, "result": {{}}}}), flush=True)
            print("JSON ではない行", flush=True)
            print(json.dumps({{"method": "skills/changed"}}), flush=True)
            print({__import__('json').dumps(response(FIVE_HOURS, WEEKLY))!r}, flush=True)
            sys.stdin.read()
        """)
        self.assertEqual(reader.fetch(NOW).meters[0].percent, 12.0)
        self.assert_gone()

    def test_a_process_that_does_not_answer_is_stopped(self):
        reader = self.fake("signal.signal(signal.SIGTERM, signal.SIG_IGN)\nprint('{', flush=True)\nwhile True: time.sleep(1)\n")
        ask = lambda command, timeout, **options: codex.ask(command, 1.0, **options)  # noqa: E731
        reader.ask, started = ask, time.monotonic()
        finish, codex.FINISH_SECONDS = codex.FINISH_SECONDS, 0.3
        self.addCleanup(setattr, codex, "FINISH_SECONDS", finish)
        with self.assertRaises(codex.CodexError) as caught:
            reader.fetch(NOW)
        self.assertEqual(caught.exception.message, "応答がありません")
        self.assertLess(time.monotonic() - started, 5)
        self.assert_gone()

    def test_unexpected_answers_do_not_stop_the_resident(self):
        for body, message in (("sys.exit(0)", "応答を読めません"),
                              ("sys.stdin.readline(); print('{\"id\": 2, \"result\": []}', flush=True)", "応答を読めません"),
                              ("sys.stdin.readline(); print('{\"id\": 2, \"result\": {\"rateLimits\": 5}}', flush=True)",
                               "応答を読めません")):
            with self.subTest(body=body), self.assertRaises(codex.CodexError) as caught:
                self.fake(body).fetch(NOW)
            self.assertIn(caught.exception.message, (message, "codex を起動できません"))
            self.assertFalse(caught.exception.permanent)

    def test_missing_codex(self):
        with self.assertRaises(codex.CodexError) as caught:
            codex.CodexReader(str(self.folder / "none"), self.folder).fetch(NOW)
        self.assertEqual(caught.exception.message, "codex が見つかりません")


if __name__ == "__main__":
    unittest.main()
