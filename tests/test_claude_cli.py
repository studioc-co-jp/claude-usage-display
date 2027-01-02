import json
import os
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from claude_usage_display import claude_cli as cc
from claude_usage_display.usage import UsageError

NOW = datetime(2026, 12, 27, 5, 5, tzinfo=timezone.utc)  # JST 14:05
JST = timezone(timedelta(hours=9))
# 使う行だけを残した見本（数字は架空）。下の内訳にも「%」の行がある
TEXT = """You are currently using your subscription to power your Claude Code usage

Current week (all models): 42% used · day 6 of 7 · resets Dec 28 at 10am (Asia/Tokyo)
Current week (Fable): 7% used · resets Dec 28 at 10am (Asia/Tokyo)

What's contributing to your usage?
Last 24h · 10 requests · 2 sessions
  88%  Start fresh when you switch tasks · run /clear
"""
COST_ONLY = "Estimated cost:        $0.0000\nTotal duration (API):  0s\nUsage:                 0 input, 0 output"


def output(text=TEXT, **more):
    return json.dumps({"type": "result", "subtype": "success", "is_error": False, "num_turns": 0, "result": text, **more})


class ParseTest(unittest.TestCase):
    def test_reads_the_weekly_and_the_model_lines(self):
        snapshot = cc.parse_output(output(), NOW)
        self.assertEqual([(m.label, m.percent) for m in snapshot.meters], [("5時間", None), ("週次", 42.0), ("Fable週次", 7.0)])
        self.assertEqual([m.resets_at for m in snapshot.meters[1:]], [datetime(2026, 12, 28, 10, tzinfo=JST)] * 2)
        self.assertEqual(snapshot.limits, ("week（all models）", "week（Fable）"))

    def test_reads_the_session_and_another_model(self):
        text = ("Current session: 5% used · resets 4:10pm (Asia/Tokyo)\nCurrent week (all models): 0% used\n"
                "Current week (Sonnet only): 12.5% used · resets Dec 28, 10am (Asia/Tokyo)")
        session, weekly, sonnet = cc.parse_output(output(text), NOW, "Sonnet").meters
        self.assertEqual((session.percent, session.resets_at), (5.0, datetime(2026, 12, 27, 16, 10, tzinfo=JST)))
        self.assertEqual((weekly.percent, weekly.resets_at), (0.0, None))
        self.assertEqual(sonnet.percent, 12.5)
        self.assertIsNone(cc.parse_output(output(text), NOW, "Fable").meters[2].percent)

    def test_failures_become_short_japanese(self):
        week = "Current week (all models): 42% used · "
        cases = ((output(COST_ONLY), "Claude Code へのログインが要ります"),
                 (output(TEXT.split("\n")[0]), "利用枠を読めません"),
                 (output(is_error=True), "利用枠を読めません"), (output(None), "利用枠を読めません"), ("[]", "応答を読めません"))
        for stdout, message in cases:
            with self.subTest(stdout=stdout[:60]), self.assertRaises(UsageError) as raised:
                cc.parse_output(stdout, NOW)
            self.assertEqual(raised.exception.message, message)
        for stdout in ("", "Not logged in", output(week + "resets soon"), output(week + "resets Dec 28 at 10am (Nowhere/X)"),
                       output(week + "resets Dec 32 at 10am"), output(week + "resets Dec 28 at 13pm")):
            with self.subTest(stdout=stdout[-40:]), self.assertRaises((ValueError, KeyError)):
                cc.parse_output(stdout, NOW)

    def test_a_prompt_instead_of_a_command_stops_for_a_day(self):
        with self.assertRaises(UsageError) as raised:
            cc.parse_output(output(num_turns=1), NOW)
        self.assertEqual(raised.exception.retry_after, 86400)


class ResetTest(unittest.TestCase):
    def test_formats(self):
        cases = {"resets Dec 28 at 10am (Asia/Tokyo)": datetime(2026, 12, 28, 10, tzinfo=JST),
                 "resets Dec 28, 9:59am (Asia/Tokyo)": datetime(2026, 12, 28, 9, 59, tzinfo=JST),
                 "resets Jan 4 at 10am (Asia/Tokyo)": datetime(2027, 1, 4, 10, tzinfo=JST),       # 年をまたぐ
                 "resets Jan 4, 2027 at 10am (Asia/Tokyo)": datetime(2027, 1, 4, 10, tzinfo=JST),
                 "resets Jan 4, 2027, 12am (UTC)": datetime(2027, 1, 4, tzinfo=timezone.utc),
                 "resets Dec 28 at 12 PM (UTC)": datetime(2026, 12, 28, 12, tzinfo=timezone.utc),
                 "resets 12:30am (Asia/Tokyo)": datetime(2026, 12, 28, 0, 30, tzinfo=JST),         # 次に来る時刻
                 "resets 2pm (Asia/Tokyo)": datetime(2026, 12, 28, 14, tzinfo=JST),                # 24 時間以内の、明日の時刻
                 "resets 2:05pm (Asia/Tokyo)": datetime(2026, 12, 27, 14, 5, tzinfo=JST)}          # 端数の切り捨て
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(cc.parse_reset(text, NOW + timedelta(seconds=30)), expected)
        self.assertEqual(cc.parse_reset("resets Dec 31 at 10am (Asia/Tokyo)", datetime(2027, 1, 1, tzinfo=timezone.utc)),
                         datetime(2026, 12, 31, 10, tzinfo=JST))


class ReaderTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.dir = Path(temporary.name)
        self.calls = []

    def reader(self, stdout=None, age=1, error=None):
        def run(command, **options):
            self.calls.append((command, options))
            if error:
                raise error
            return subprocess.CompletedProcess(command, 0, output() if stdout is None else stdout, "")
        if age is not None:
            (self.dir / "state").write_text(json.dumps({"cachedUsageUtilization": {"fetchedAtMs": (time.time() - age) * 1000}}))
        return cc.ClaudeReader("/x/claude", self.dir / "work", self.dir / "state", run)

    def test_runs_the_command_without_saving_a_session(self):
        self.reader().fetch()
        (command, options), = self.calls
        self.assertEqual(command[-7:], ["/x/claude", "-p", "/usage", "--output-format", "json",
                                        "--no-session-persistence", "--safe-mode"])
        self.assertEqual(options["cwd"], self.dir / "work")
        self.assertEqual(options["env"]["DISABLE_AUTOUPDATER"], "1")
        self.assertLess(options["timeout"], 600)

    @unittest.skipUnless(os.access(cc.SANDBOX, os.X_OK), "sandbox-exec が無い")
    def test_only_the_history_is_hidden_from_the_command(self):
        history = self.dir / "記録"
        history.mkdir()
        (history / "a.jsonl").write_text("記録")
        (self.dir / "ほか").write_text("読める")
        with mock.patch.object(cc, "HISTORY", history.resolve()):
            prefix = cc._without_history()
        hidden, readable = (subprocess.run([*prefix, "/bin/cat", str(p)], capture_output=True, text=True, timeout=20)
                            for p in (history / "a.jsonl", self.dir / "ほか"))
        self.assertNotEqual(hidden.returncode, 0)
        self.assertEqual((readable.returncode, readable.stdout), (0, "読める"))
        with mock.patch.object(cc, "SANDBOX", "/無い"):
            self.assertEqual(cc._without_history(), [])

    def test_time_is_when_the_value_was_measured(self):
        snapshot = self.reader(age=200).fetch()
        self.assertAlmostEqual(snapshot.fetched_at.timestamp(), time.time() - 200, delta=5)

    def test_reset_without_a_date_is_counted_from_when_the_value_was_measured(self):
        """10 分前に取れた値の「5 分前の時刻」は、明日ではなく、もう過ぎたリセット。"""
        reset = datetime.now(JST).replace(second=0, microsecond=0) - timedelta(minutes=5)
        text = f"Current week (Fable): 7% used · resets {reset:%I:%M%p} (Asia/Tokyo)"
        for age, expected in ((600, reset), (1, reset + timedelta(days=1))):
            with self.subTest(age=age):
                self.assertEqual(self.reader(output(text), age=age).fetch().meters[2].resets_at, expected)

    def fake(self, script):
        path = self.dir / "claude"
        path.write_text("#!/bin/sh\n" + script)
        path.chmod(0o755)
        self.reader()  # 値が取れた時刻のファイルを置く
        return cc.ClaudeReader(str(path), self.dir / "work", self.dir / "state")

    def test_broken_characters_do_not_stop_the_program(self):
        with self.assertRaises(UsageError) as raised:
            self.fake("printf '\\377\\376'; printf '\\377' >&2").fetch()
        self.assertEqual(raised.exception.message, "応答を読めません")

    def test_a_slow_command_can_finish_its_work_before_it_is_killed(self):
        """SIGKILL では、ログインの更新を書き込む途中でも止まる。"""
        script = f"trap 'echo 済 > \"{self.dir}/done\"; exit 0' TERM\necho 始 > \"{self.dir}/started\"\nwhile :; do sleep 0.1; done"
        with mock.patch.object(cc, "TIMEOUT_SECONDS", 4), self.assertRaises(UsageError) as raised:
            self.fake(script).fetch()
        self.assertEqual(raised.exception.message, "Claude Code の応答がありません")
        self.assertTrue((self.dir / "started").exists())
        self.assertTrue((self.dir / "done").exists())

    def test_a_command_that_ignores_the_signal_is_killed(self):
        started = time.monotonic()
        with mock.patch.object(cc, "TIMEOUT_SECONDS", 4), mock.patch.object(cc, "FINISH_SECONDS", 0.5), \
                self.assertRaises(UsageError):
            self.fake(f"trap '' TERM\necho $$ > \"{self.dir}/pid\"\nwhile :; do sleep 0.1; done").fetch()
        self.assertLess(time.monotonic() - started, 20)
        with self.assertRaises(ProcessLookupError):
            os.kill(int((self.dir / "pid").read_text()), 0)

    def test_a_stop_signal_does_not_leave_the_command_running(self):
        """終了の合図（``__main__._Stopping``）は ``Exception`` ではない。その道筋でも、コマンドを終わらせてから抜ける。"""
        class Stop(BaseException):
            pass

        started = []

        def interrupted(process, *_args, **_options):
            started.append(process)
            self.addCleanup(process.kill)
            raise Stop
        with mock.patch.object(subprocess.Popen, "communicate", autospec=True, side_effect=interrupted), self.assertRaises(Stop):
            self.fake("exec sleep 30").fetch()
        self.assertEqual(len(started), 1)
        self.assertIsNotNone(started[0].returncode)

    def test_saved_old_value_is_a_failure(self):
        """通信できないと、Claude Code は最大 60 分前の値を、印を付けずに返す。"""
        with self.assertRaises(UsageError) as raised:
            self.reader(age=cc.STALE_SECONDS + 60).fetch()
        self.assertEqual(raised.exception.message, "利用枠を更新できません")
        self.assertFalse(raised.exception.transient)

    def test_uses_the_current_time_and_says_so_once_when_the_state_is_unreadable(self):
        for text in (None, "{", "{}", '{"cachedUsageUtilization": {"fetchedAtMs": "x"}}'):
            with self.subTest(text=text):
                reader = self.reader(age=None)
                if text is not None:
                    (self.dir / "state").write_text(text)
                with self.assertLogs(cc.log, "WARNING") as logs:
                    first, _second = reader.fetch(), reader.fetch()
                self.assertEqual(len(logs.output), 1)
                self.assertAlmostEqual(first.fetched_at.timestamp(), time.time(), delta=5)

    def test_process_failures_become_short_japanese(self):
        for error, message in ((subprocess.TimeoutExpired("claude", 90), "Claude Code の応答がありません"),
                               (PermissionError(), "Claude Code を起動できません")):
            with self.subTest(message=message), self.assertRaises(UsageError) as raised:
                self.reader(error=error).fetch()
            self.assertEqual(raised.exception.message, message)
        with self.assertRaises(UsageError) as raised:
            self.reader("別の形").fetch()
        self.assertEqual(raised.exception.message, "応答を読めません")
        self.assertNotIn("別の形", raised.exception.detail)


if __name__ == "__main__":
    unittest.main()
