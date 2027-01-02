import argparse
import errno
import io
import os
import signal
import subprocess
import sys
import time
import unittest
from dataclasses import replace as cli_replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from PIL import Image

from claude_usage_display import __main__ as cli
from claude_usage_display.turing import Command, encode_command
from claude_usage_display.turzx_usb import CMD_PNG, CMD_SYNC
from claude_usage_display.usage import Meter, Snapshot, UsageError, save_snapshot
from tests.test_turzx_usb import FakeTransport as FakeTurzxTransport
from tests.test_turzx_usb import decrypt

LANDSCAPE_HEADER = encode_command(Command.DISPLAY_BITMAP, 0, 0, 479, 319)


def setUpModule():
    """差し替えを忘れたテストが、本物の利用枠の API・Keychain・claude に触れないようにする（2026-12-27 に API を数回呼んだ）。"""
    for target in ("claude_usage_display.usage.read_access_token", "claude_usage_display.usage.fetch_raw",
                   "claude_usage_display.claude_cli.find_claude", "claude_usage_display.codex_cli.find_codex",
                   "claude_usage_display.antigravity.find_agy"):
        patcher = mock.patch(target, side_effect=AssertionError(f"本物を呼ぼうとしました: {target}"))
        patcher.start()
        unittest.addModuleCleanup(patcher.stop)


def make_args(**overrides):
    values = dict(model="Fable", brightness=30, flip=False, interval=120, save_png=None, theme="gauge", device="auto", source="api",
                  gemini_interval=900)
    values.update(overrides)
    return argparse.Namespace(**values)


def snapshot():
    now = datetime.now(timezone.utc)
    later = now + timedelta(hours=1)
    return Snapshot((Meter("5時間", 26, later), Meter("週次", 3, later), Meter("Fable週次", 0, later)), now)


class StopAfterFrames:
    """横向きの画面を ``frames`` 枚受け取ったら、ループに終了の合図を出す送信路。"""

    def __init__(self, runner, frames=1):
        self.runner = runner
        self.frames = frames
        self.writes = []

    def write(self, data):
        self.writes.append(bytes(data))
        if data == LANDSCAPE_HEADER:
            self.frames -= 1
        elif self.frames == 0 and sum(map(len, self.writes[self.writes.index(LANDSCAPE_HEADER) + 1:])) == 480 * 320 * 2:
            self.runner.stop.set()

    def close(self):
        pass


class FailOnFrame:
    """画面の送信を始めたところで ``error`` を出し、ループに終了の合図を出す送信路。"""

    def __init__(self, runner, error):
        self.runner = runner
        self.error = error

    def write(self, data):
        if data == LANDSCAPE_HEADER:
            self.runner.stop.set()
            raise self.error

    def close(self):
        pass


class RunnerTest(unittest.TestCase):
    def setUp(self):
        # 5.2 インチは先に探されるので、ここでは未接続にして 3.5 インチ（rev A）の経路を試す
        patcher = mock.patch.object(cli.TurzxUsbTransport, "open", side_effect=cli.DeviceNotFound("未接続"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_connects_fetches_and_sends_one_full_frame(self):
        runner = cli.Runner(make_args())
        transport = StopAfterFrames(runner)
        with mock.patch.object(cli.UsbTransport, "open", return_value=transport), \
                mock.patch.object(cli, "fetch_snapshot", return_value=snapshot()) as fetch:
            self.assertEqual(runner.loop(), 0)
        fetch.assert_called_once_with("Fable")
        self.assertIn(LANDSCAPE_HEADER, transport.writes)
        self.assertIsNone(runner.status)

    def test_fetch_error_keeps_running_and_respects_retry_after(self):
        runner = cli.Runner(make_args())
        transport = StopAfterFrames(runner)
        with mock.patch.object(cli.UsbTransport, "open", return_value=transport), \
                mock.patch.object(cli, "fetch_snapshot", side_effect=UsageError("取得の間隔を空けています", 900)), \
                mock.patch.object(cli.time, "monotonic", return_value=1000.0):
            runner.loop()
        self.assertEqual(runner.status, "取得の間隔を空けています")
        self.assertEqual(runner.next_fetch, 1900.0)

    def test_retry_after_counts_from_the_response(self):
        # 2026-10-26 16:03:01 の 429（Retry-After 218 秒）は、応答に約 1.3 秒かかり、要求の前から数えたため
        # 1.3 秒早く取りに行って、また 429（Retry-After 2 秒）になった
        runner = cli.Runner(make_args())
        limited = UsageError("取得の間隔を空けています", 218, rate_limited=True, detail="HTTP 429。Retry-After: 218 → 218 秒")
        with mock.patch.object(cli, "fetch_snapshot", side_effect=limited), \
                mock.patch.object(cli.time, "monotonic", side_effect=[1000.0, 1001.3]), \
                self.assertLogs(cli.log, "WARNING"):
            runner._fetch_if_due()
        self.assertEqual(runner.next_fetch, 1001.3 + 218)

    def test_rate_limit_is_logged_every_time_with_wait_and_recovery_duration(self):
        runner = cli.Runner(make_args())
        limited = UsageError("取得の間隔を空けています", 212, rate_limited=True, detail="HTTP 429。Retry-After: 212 → 212 秒")
        jst = cli.render.JST
        clock = iter([datetime(2026, 10, 9, 22, 56, 29, tzinfo=jst), datetime(2026, 10, 9, 22, 56, 29, tzinfo=jst),
                      datetime(2026, 10, 9, 23, 0, 1, tzinfo=jst), datetime(2026, 10, 9, 23, 3, 35, tzinfo=jst)])
        fake_datetime = mock.Mock(wraps=datetime, now=lambda tz=None: next(clock))
        with mock.patch.object(cli, "fetch_snapshot", side_effect=[limited, limited, snapshot()]), \
                mock.patch.object(cli, "datetime", fake_datetime), \
                mock.patch.object(cli.time, "monotonic", side_effect=[0.0, 0.5, 1000.0, 1000.5, 2000.0]), \
                self.assertLogs(cli.log, "INFO") as logs:
            for _ in range(3):
                runner._fetch_if_due()
        self.assertEqual([r.getMessage() for r in logs.records], [
            "取得の間隔を空けるよう求められました（HTTP 429。Retry-After: 212 → 212 秒。次の取得は 23:00:01）",
            "取得の間隔を空けるよう求められました（HTTP 429。Retry-After: 212 → 212 秒。次の取得は 23:03:33）",
            "取得が戻りました（22:56:29 から 7 分 6 秒）",
            "利用枠の種類: なし",  # 最初に取れたときに 1 度、枠の種類を記録する（見本の値は limits を持たない）
        ])
        self.assertIsNone(runner.status)

    def test_missing_session_is_logged_once_and_not_shown_in_the_header(self):
        # 2026-11-02 から 5 時間の枠が無い応答を見出しに出していたが、2026-11-04 にユーザーの指示でログだけにした
        now = datetime.now(timezone.utc)
        weekly = (Meter("週次", 9, now), Meter("Fable週次", 0, now))
        with_session = Snapshot((Meter("5時間", 16, now), *weekly), now, ("session・is_active", "weekly_all"))
        without = Snapshot((Meter("5時間", None, None), *weekly), now, ("weekly_all",))
        runner = cli.Runner(make_args())
        with mock.patch.object(cli, "fetch_snapshot", side_effect=[with_session, without, without, with_session]), \
                mock.patch.object(cli.time, "monotonic", side_effect=[0.0, 1000.0, 2000.0, 3000.0]), \
                self.assertLogs(cli.log, "INFO") as logs:
            missing = []
            for _ in range(4):
                runner._fetch_if_due()
                missing.append(runner.session_missing)
        self.assertEqual(missing, [False, True, True, False])
        self.assertEqual([r.getMessage() for r in logs.records], [
            "利用枠の種類: session・is_active、weekly_all",
            "利用枠の種類: weekly_all",
            "5 時間の枠が応答にありません",
            "利用枠の種類: session・is_active、weekly_all",
            "5 時間の枠が応答に戻りました",
        ])
        self.assertIsNone(runner.status)  # 取得の失敗ではない

    def test_missing_session_does_not_change_the_header(self):
        # 見出しに出すのは取得の失敗だけ（5 時間の枠が無いことは出さない）
        runner = cli.Runner(make_args())
        runner.session_missing = True
        draw = mock.Mock(wraps=cli.THEMES["gauge"])
        with mock.patch.dict(cli.THEMES, {"gauge": draw}):
            runner._draw((480, 320))
            self.assertIsNone(draw.call_args.args[2])
            runner.status = "通信できません"
            runner._draw((480, 320))
            self.assertEqual(draw.call_args.args[2], "通信できません")

    def test_other_failures_are_logged_once_while_they_continue(self):
        runner = cli.Runner(make_args())
        with mock.patch.object(cli, "fetch_snapshot", side_effect=UsageError("通信できません")), \
                mock.patch.object(cli.time, "monotonic", side_effect=[0.0, 0.5, 1000.0, 1000.5]), \
                self.assertLogs(cli.log, "WARNING") as logs:
            runner._fetch_if_due()
            runner._fetch_if_due()
        self.assertEqual(len(logs.records), 1)

    def test_a_dropped_connection_is_retried_once_before_it_is_shown(self):
        dropped = UsageError("通信できません", detail="ConnectionResetError: x", transient=True)
        runner = cli.Runner(make_args())
        clock = iter([0.0, 0.5, 6.0, 1000.0, 1000.5, 1006.0, 1006.5, 2000.0, 2000.5])
        seen = []
        with mock.patch.object(cli, "fetch_snapshot", side_effect=[dropped, snapshot(), dropped, dropped, dropped]), \
                mock.patch.object(cli.time, "monotonic", side_effect=lambda: next(clock)), \
                self.assertLogs(cli.log, "INFO") as logs:
            for _ in range(5):
                runner._fetch_if_due()
                seen.append((runner.status, runner.next_fetch))
        self.assertEqual(seen, [(None, 5.5), (None, 126.0),  # 1 度目は出さず、5 秒後に取り直して戻った
                                (None, 1005.5), ("通信できません", 1036.5), ("通信できません", 2030.5)])  # 続けば出し、30 秒ごとに試す
        messages = [r.getMessage() for r in logs.records]
        self.assertEqual(messages.count("通信できないため 5 秒後に取り直します（ConnectionResetError: x）"), 2)
        self.assertEqual(messages.count("取得に失敗しました: 通信できません（ConnectionResetError: x）"), 1)

    def test_waits_without_fetching_while_device_is_absent(self):
        runner = cli.Runner(make_args())

        def absent():
            runner.stop.set()
            raise cli.DeviceNotFound("未接続")

        with mock.patch.object(cli.UsbTransport, "open", side_effect=absent), \
                mock.patch.object(cli, "fetch_snapshot") as fetch:
            runner.loop()
        fetch.assert_not_called()

    def test_labels_follow_model_when_nothing_was_fetched(self):
        runner = cli.Runner(make_args(model="Opus"))
        transport = StopAfterFrames(runner)
        draw = mock.Mock(wraps=cli.THEMES["gauge"])
        with mock.patch.object(cli.UsbTransport, "open", return_value=transport), \
                mock.patch.object(cli, "fetch_snapshot", side_effect=UsageError("通信できません")), \
                mock.patch.dict(cli.THEMES, {"gauge": draw}), self.assertLogs(cli.log, "WARNING"):
            runner.loop()
        self.assertEqual(draw.call_args.args[3], ("5時間", "週次", "Opus週次"))

    def test_gemini_has_its_own_interval_and_stops_for_good_on_permanent_errors(self):
        runner = cli.Runner(make_args(gemini=True, gemini_interval=900))
        runner.gemini.reader = reader = mock.Mock()
        signed_out = cli.AntigravityError("Antigravity にログインしていません")
        reader.fetch.side_effect = [snapshot(), signed_out, signed_out, snapshot(),
                                    cli.AntigravityError("agy が /usage を命令として扱いませんでした", permanent=True)]
        clock = mock.Mock(return_value=0.0)
        steps = [(0, 900, None), (899, 900, None), (900, 960, None),  # 1 度目の失敗は画面に出さず、60 秒後に取り直す
                 (960, 1260, "Antigravity にログインしていません"), (1260, 2160, None),
                 (2160, float("inf"), "agy が /usage を命令として扱いませんでした"), (99999, float("inf"), "agy が /usage を命令として扱いませんでした")]
        with mock.patch.object(cli.time, "monotonic", clock), self.assertLogs(cli.log, "INFO") as logs:
            for at, next_fetch, status in steps:
                clock.return_value = float(at)
                runner._fetch_extra_if_due()
                self.assertEqual((runner.gemini.next_fetch, runner.gemini.status), (next_fetch, status), at)
        self.assertEqual(reader.fetch.call_count, 5)
        self.assertEqual([r.getMessage() for r in logs.records], [
            "Gemini を取得できないため 60 秒後に取り直します（Antigravity にログインしていません）",
            "Gemini の取得に失敗しました: Antigravity にログインしていません",
            "Gemini の取得が戻りました",
            "Gemini の取得に失敗しました: agy が /usage を命令として扱いませんでした",
            "Gemini の取得をやめます（起動し直すまで）",
        ])
        self.assertIsNotNone(runner.gemini.snapshot)  # 前に取れた値は残す

    def test_three_services_are_fetched_one_at_a_time_and_drawn_together(self):
        runner = cli.Runner(make_args(theme="agents", interval=300, gemini_interval=900))
        later = datetime.now(timezone.utc) + timedelta(days=3)
        week = Snapshot((Meter("週次", 40, later),), datetime.now(timezone.utc))
        runner.codex.reader = mock.Mock(**{"fetch.return_value": week})
        runner.gemini.reader = mock.Mock(**{"fetch.return_value": snapshot()})
        runner._fetch_extra_if_due()
        self.assertEqual((runner.codex.reader.fetch.call_count, runner.gemini.reader.fetch.call_count), (1, 0))
        self.assertEqual(runner._seconds_to_wait(), 1.0)  # Antigravity は、描いた後の次の回に取る
        runner._fetch_extra_if_due()
        runner._fetch_extra_if_due()
        self.assertEqual((runner.codex.reader.fetch.call_count, runner.gemini.reader.fetch.call_count), (1, 1))
        runner.codex.status = "ログインしていません"
        with mock.patch.object(cli.agents, "render", wraps=cli.agents.render) as draw:
            self.assertEqual(runner._draw((1280, 720)).size, (1280, 720))
        self.assertEqual(draw.call_args.kwargs["codex"].meters[0].percent, 40)
        self.assertEqual(draw.call_args.kwargs["codex_status"], "ログインしていません")
        runner.codex.snapshot = Snapshot((Meter("週次", 40, later - timedelta(days=4)),), later)  # リセットを過ぎた
        with mock.patch.object(cli.agents, "render", wraps=cli.agents.render) as draw:
            runner._draw((1280, 720))
        self.assertIsNone(draw.call_args.kwargs["codex"].meters[0].percent)

    def test_other_themes_do_not_ask_codex_or_antigravity(self):
        for theme in ("gauge", "pace", "classic"):
            self.assertEqual(cli.Runner(make_args(theme=theme)).extras, [])

    def test_gemini_screen_is_drawn_when_enabled(self):
        runner = cli.Runner(make_args(gemini=True, gemini_interval=900))
        runner.gemini.reader = mock.Mock(**{"fetch.return_value": snapshot()})
        transport = StopAfterFrames(runner)
        draw = mock.Mock(wraps=cli.gauge.render_with_gemini)
        with mock.patch.object(cli.UsbTransport, "open", return_value=transport), \
                mock.patch.object(cli, "fetch_snapshot", return_value=snapshot()), \
                mock.patch.object(cli.gauge, "render_with_gemini", draw):
            runner.loop()
        self.assertEqual(draw.call_args.kwargs["size"], (480, 320))
        self.assertEqual(draw.call_args.args[6], ("Gemini 5時間", "Gemini 週次"))

    def test_unplugging_is_logged_in_one_line_and_waits_again(self):
        import usb.core

        for error, level, traceback in ((usb.core.USBError("No such device", -4, errno.ENODEV), "WARNING", False),
                                        (usb.core.USBError("Pipe error", -9, errno.EPIPE), "ERROR", True)):
            runner = cli.Runner(make_args())
            with self.subTest(errno=error.errno), \
                    mock.patch.object(cli.UsbTransport, "open", return_value=FailOnFrame(runner, error)), \
                    mock.patch.object(cli, "fetch_snapshot", return_value=snapshot()), \
                    self.assertLogs(cli.log, "WARNING") as logs:
                runner.loop()
                self.assertIsNone(runner.display)
                record = logs.records[0]
                self.assertEqual((record.levelname, record.exc_info is not None), (level, traceback))


class StopAfterImage(FakeTurzxTransport):
    """5.2 インチの偽の送信路。画像を 1 枚受け取ったら、ループに終了の合図を出す。"""

    def __init__(self, runner):
        super().__init__()
        self.runner = runner

    def write(self, data):
        super().write(data)
        if decrypt(data)[0] == CMD_PNG:
            self.runner.stop.set()

    def first_image(self) -> Image.Image:
        """最初に送った画像（終わるときに消すための黒の画像は、その後に送られる）。"""
        png = next(w for w in self.writes if decrypt(w)[0] == CMD_PNG)
        return Image.open(io.BytesIO(png[512:])).convert("RGB")


class TurzxRunnerTest(unittest.TestCase):
    def test_prefers_turzx_and_sends_letterboxed_portrait_png(self):
        runner = cli.Runner(make_args())
        transport = StopAfterImage(runner)
        with mock.patch.object(cli.TurzxUsbTransport, "open", return_value=(transport, 0x0050)), \
                mock.patch.object(cli.UsbTransport, "open") as rev_a, \
                mock.patch.object(cli, "fetch_snapshot", return_value=snapshot()):
            self.assertEqual(runner.loop(), 0)
        rev_a.assert_not_called()
        self.assertTrue(transport.drained)
        self.assertEqual(transport.commands()[0], CMD_SYNC)
        sent = transport.first_image()
        self.assertEqual(sent.size, (720, 1280))
        # ゲージ型は 1280×720 で直接描く。横向きの左のリングの 3 時の位置（26% の弧の中）は、
        # 時計回りに 90 度回した縦長では (719 - y, x) に来る（逆に回すと、0% の右のリングの下の黒地に当たる）
        layout = cli.gauge.layout_for((1280, 720))
        _label, ring_y, *_rest, content_height = cli.gauge.content_rows(layout)
        left, top, right, bottom = cli.gauge.card_box(0, layout)
        radius, width = layout.ring_px()
        x = int((left + right) / 2 + radius - width / 2)
        y = int(cli.gauge.content_top(layout) + ring_y)
        pixel = sent.getpixel((719 - y, x))
        self.assertTrue(all(abs(a - b) <= 2 for a, b in zip(pixel, layout.blue)), pixel)

    def test_classic_theme_is_letterboxed_on_the_larger_screen(self):
        runner = cli.Runner(make_args(theme="classic"))
        transport = StopAfterImage(runner)
        with mock.patch.object(cli.TurzxUsbTransport, "open", return_value=(transport, 0x0050)), \
                mock.patch.object(cli, "fetch_snapshot", return_value=snapshot()):
            runner.loop()
        sent = transport.first_image()
        # 480×320 を 2.25 倍の 1080×720 にして中央に置くので、横向きの左右 100 ピクセルは黒い。
        # 縦長に回した後は、上下の 100 ピクセルに当たる
        self.assertEqual(sent.getpixel((360, 50)), (0, 0, 0))
        self.assertEqual(sent.getpixel((360, 1229)), (0, 0, 0))
        self.assertNotEqual(sent.getpixel((360, 640)), (0, 0, 0))


class MonitorRunnerTest(unittest.TestCase):
    def test_draws_the_large_layout_on_the_52_inch_display(self):
        # 2026-11-03、サーバーの状態を 5.2 インチに移した。1280×720 のディスプレイには 2.25 倍の 2×2 を描く
        from tests.test_server_monitor import config, status

        runner = cli.MonitorRunner(argparse.Namespace(flip=False, device="5.2", brightness=40, interval=0,
                                                      portrait=False), config(), reader=mock.Mock())
        runner.status = status()
        runner.display = mock.Mock(width=1280, height=720)
        self.assertEqual(runner._render().size, (1280, 720))
        runner.display = mock.Mock(width=480, height=320)
        self.assertEqual(runner._render().size, (480, 320))

    def test_portrait_is_only_for_the_35_inch_display(self):
        with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
            cli.main(["monitor", "--device", "5.2", "--portrait", "--preview", "x.png"])

    def test_sends_changes_and_logs_alerts_and_recovery(self):
        from tests.test_server_monitor import config, status

        cfg = config()
        runner = cli.MonitorRunner(argparse.Namespace(flip=False, device="3.5", brightness=30, interval=0, portrait=False), cfg,
                                   reader=mock.Mock())
        statuses = [status(), status(values=(92, 61, 47, 3)), status()]
        runner.reader.fetch.side_effect = statuses
        shown = []

        class Display:
            width, height = 480, 320  # 3.5 インチ（本物の TuringRevA と同じく大きさを持つ）

            def initialize(self, brightness):
                pass

            def show(self, image):
                shown.append(image.getpixel((2, 300)))
                if len(shown) == len(statuses):
                    runner.stop.set()

            def close(self):
                pass

        now = statuses[0].fetched_at
        with mock.patch.object(cli, "open_display", return_value=Display()) as opened, \
                mock.patch.object(cli, "datetime", mock.Mock(wraps=datetime, now=lambda tz=None: now)), \
                self.assertLogs(cli.log, "INFO") as logs:
            runner.loop()
        opened.assert_called_once_with(False, "3.5", False, None)  # 最後は USB の位置（--location。無ければ None）
        self.assertEqual(shown, [(0, 0, 0), cli.gauge.RED, (0, 0, 0)])
        messages = [r.getMessage() for r in logs.records]
        self.assertIn("アラート: CPU 92%（80% 以上が 5 分）", messages)
        self.assertIn("アラートが解消しました", messages)

    def make_runner(self, statuses):
        from tests.test_server_monitor import config

        runner = cli.MonitorRunner(argparse.Namespace(flip=False, device="3.5", brightness=30, interval=0, portrait=False),
                                   config(), reader=mock.Mock())
        runner.reader.fetch.side_effect = statuses
        return runner

    def test_a_lost_connection_is_orange_not_red(self):
        # README「この Mac から AWS に届かないとき … 赤にはしません」。11-11〜12-24 は、値が古くなって赤になっていた
        from claude_usage_display.server_monitor import FetchError
        from tests.test_server_monitor import status

        first = status()
        lost = FetchError("通信できません", "EndpointConnectionError")
        runner = self.make_runner([first, lost, lost])
        clock = [first.fetched_at]
        with mock.patch.object(cli, "datetime", mock.Mock(wraps=datetime, now=lambda tz=None: clock[0])), \
                self.assertLogs(cli.log, "INFO") as logs:
            self.assertFalse(runner.fetch().red)
            clock[0] += cli.timedelta(hours=6)
            runner.fetch()
            assessment = runner.fetch()
        self.assertFalse(assessment.red)
        self.assertEqual(runner.error, "通信できません")  # 見出しにオレンジで出る
        self.assertEqual([r.getMessage() for r in logs.records if "失敗" in r.getMessage()],
                         ["取得に失敗しました: 通信できません（EndpointConnectionError）"])

    def test_an_alert_stays_red_while_the_connection_is_lost(self):
        from claude_usage_display.server_monitor import FetchError
        from tests.test_server_monitor import status

        runner = self.make_runner([status(values=(92, 61, 47, 3)), FetchError("通信できません")])
        now = status().fetched_at
        with mock.patch.object(cli, "datetime", mock.Mock(wraps=datetime, now=lambda tz=None: now)), \
                self.assertLogs(cli.log, "INFO"):
            self.assertTrue(runner.fetch().red)
            self.assertTrue(runner.fetch().red)

    def test_operations_that_keep_failing_are_spaced_out_and_logged_once(self):
        # 接続はできるのに送信だけが失敗し続けると、休みなく接続し直し、毎回トレースバックを残した（2026-12-25）
        from tests.test_server_monitor import status

        display = mock.Mock(width=480, height=320)
        display.show.side_effect = RuntimeError("応答がありません")
        runner = self.make_runner(lambda: status())
        waits = []
        runner.stop.wait = lambda seconds=None: (waits.append(seconds), len(waits) >= 4 and runner.stop.set())[0]
        with mock.patch.object(cli, "open_display", return_value=display), self.assertLogs(cli.log, "INFO") as logs:
            runner.loop()
        self.assertEqual(waits, [cli.DEVICE_RETRY_SECONDS] * 4)
        self.assertEqual(display.show.call_count, 5)  # 1 度目の失敗だけは、すぐに接続し直す
        self.assertEqual(len([r for r in logs.records if r.levelname == "ERROR"]), 1)
        # 失敗し続ける間の接続は、最初の 2 回だけ残す（10 秒ごとに 1 行ずつ増えるため）
        self.assertEqual(len([r for r in logs.records if "接続しました" in r.getMessage()]), 2)
        display.show.side_effect = None
        runner.display = display
        with self.assertLogs(cli.log, "INFO") as logs:
            self.assertTrue(runner._operate(lambda: None))
        self.assertIn("ディスプレイへ送れるようになりました", logs.output[0])

    def test_a_fetch_does_not_start_after_a_stop_signal(self):
        # 合図は 1 度しか来ない。初期化の送信中に受けた後で取得を始めると、打ち切れなかった（2026-12-25）
        started = []
        runner = self.make_runner([])
        runner.stop.set()
        runner._interruptibly(lambda: started.append(1))
        self.assertEqual((started, runner.interruptible), ([], False))

    def test_a_stop_signal_interrupts_a_fetch_and_blanks_the_screen(self):
        # 通信が切れていると取得に数十秒かかり、launchd に強制終了されて画面を消せなかった（2026-12-25）
        display = mock.Mock(width=480, height=320)
        after = []

        def slow():
            os.kill(os.getpid(), signal.SIGTERM)
            time.sleep(0.2)
            after.append("打ち切られていない")

        runner = self.make_runner(slow)
        previous = signal.signal(signal.SIGTERM, runner.request_stop)
        self.addCleanup(signal.signal, signal.SIGTERM, previous)
        with mock.patch.object(cli, "open_display", return_value=display), self.assertLogs(cli.log, "INFO"):
            self.assertEqual(runner.loop(), 0)
        self.assertEqual(after, [])
        display.blank.assert_called_once_with()
        display.close.assert_called_once_with()

    def test_a_stop_signal_does_not_interrupt_sending(self):
        runner = self.make_runner([])
        with self.assertLogs(cli.log, "INFO"):
            runner.request_stop(signal.SIGTERM, None)  # 例外を出さず、合図だけ立てる
        self.assertTrue(runner.stop.is_set())

    def test_every_resident_listens_to_the_stop_signals(self):
        example = str(Path(cli.__file__).resolve().parent.parent / "monitor.example.toml")
        for name, argv in (("Runner", ["run"]), ("MonitorRunner", ["monitor", "--config", example]), ("LocalRunner", ["local"])):
            with self.subTest(name=name), mock.patch.object(cli, name) as runner, \
                    mock.patch.object(cli.signal, "signal") as register:
                runner.return_value.loop.return_value = 0
                self.assertEqual(cli.main(argv), 0)
                self.assertEqual([c.args for c in register.call_args_list],
                                 [(signal.SIGTERM, runner.return_value.request_stop), (signal.SIGINT, runner.return_value.request_stop)])

    def test_a_display_that_fails_to_initialize_is_closed(self):
        display = mock.Mock()
        display.initialize.side_effect = RuntimeError("応答がありません")
        runner = self.make_runner([])
        with mock.patch.object(cli, "open_display", return_value=display), self.assertLogs(cli.log, "ERROR"):
            self.assertFalse(runner._connect())
        display.close.assert_called_once_with()
        self.assertIsNone(runner.display)

    def test_missing_logo_keeps_running_and_is_logged_once_until_restored(self):
        # 2026-11-15、ロゴの画像が無くても止めずにロゴなしで描き、無くなったときと戻ったときをログに残す
        import tempfile
        from dataclasses import replace
        from pathlib import Path

        from tests.test_server_monitor import config, status

        with tempfile.TemporaryDirectory() as directory:
            mark = Path(directory) / "mark.png"
            cfg = replace(config(), logo=str(mark))
            with self.assertLogs(cli.log, "INFO") as logs:
                runner = cli.MonitorRunner(argparse.Namespace(flip=False, device="5.2", brightness=40, interval=0,
                                                              portrait=False), cfg, reader=mock.Mock())
                runner.status = status()
                runner.display = mock.Mock(width=1280, height=720)
                self.assertEqual(runner._render().size, (1280, 720))
                runner._watch_logo()  # 無いままなら、繰り返し記録しない
                Image.new("RGBA", (40, 40), (255, 255, 255, 255)).save(mark)  # 白一色の見本（本物のロゴは使わない）
                runner._watch_logo()
                runner._watch_logo()
        messages = [r.getMessage() for r in logs.records]
        self.assertEqual(messages, [f"ロゴの画像がありません（ロゴなしで描きます）: {mark}",
                                    f"ロゴの画像が戻りました: {mark}"])
        self.assertEqual(logs.records[0].levelname, "WARNING")

    def test_missing_icon_folder_is_logged_at_start(self):
        with self.assertLogs(cli.log, "WARNING") as logs:
            runner = cli.Runner(make_args(icons="/nonexistent/icons"))
            runner._watch_icons()  # 無い間は、繰り返し残さない
        self.assertEqual(runner.icons, {})
        self.assertEqual([r.getMessage() for r in logs.records],
                         ["アイコンのフォルダがありません（アイコンなしで描きます）: /nonexistent/icons"])


class FitToTest(unittest.TestCase):
    def test_same_size_is_returned_as_is(self):
        image = Image.new("RGB", (480, 320))
        self.assertIs(cli.fit_to(image, (480, 320)), image)

    def test_keeps_aspect_ratio_and_centers(self):
        fitted = cli.fit_to(Image.new("RGB", (480, 320), (255, 255, 255)), (1280, 720))
        self.assertEqual(fitted.size, (1280, 720))
        self.assertEqual(fitted.getbbox(), (100, 0, 1180, 720))


class SavedUsageTest(unittest.TestCase):
    """起動し直しても、最後に取れた値から始める（2026-12-25 に、429 で画面が空になった）。"""

    def setUp(self):
        import tempfile

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "cache" / "usage.json"
        self.now = datetime.now(timezone.utc)

    def saved(self, age, resets=timedelta(hours=3)):
        meters = (Meter("5時間", None, None), Meter("週次", 47.0, self.now + resets))
        return Snapshot(meters, self.now - timedelta(seconds=age))

    def runner(self):
        return cli.Runner(make_args(saved_usage=self.path))

    def test_a_restart_keeps_the_values_and_the_interval(self):
        with self.assertLogs(cli.log, "INFO"), mock.patch.object(cli, "fetch_snapshot", return_value=self.saved(30)):
            self.runner()._fetch_if_due()
            restarted = self.runner()
        self.assertEqual(restarted.snapshot, self.saved(30))
        with mock.patch.object(cli, "fetch_snapshot") as fetch:
            restarted._fetch_if_due()  # 前の取得から 2 分たつまで、取りに行かない
        fetch.assert_not_called()
        self.assertAlmostEqual(restarted.next_fetch - time.monotonic(), 90, delta=5)

    def test_values_stay_on_the_screen_when_the_first_fetch_is_refused(self):
        save_snapshot(self.path, self.saved(600), "Fable")
        limited = UsageError("取得の間隔を空けています", 0, rate_limited=True)
        with self.assertLogs(cli.log, "INFO"), mock.patch.object(cli, "fetch_snapshot", side_effect=limited):
            runner = self.runner()
            runner._fetch_if_due()
        self.assertEqual((runner.snapshot, runner.status), (self.saved(600), "取得の間隔を空けています"))

    def test_values_that_can_not_be_trusted_are_not_used(self):
        for name, value, model in (("古い", self.saved(7 * 3600), "Fable"), ("未来", self.saved(-60), "Fable"),
                                   ("リセット済み", self.saved(60, timedelta(seconds=-1)), "Fable"),
                                   ("別のモデル", self.saved(60), "Opus")):
            save_snapshot(self.path, value, model)
            with self.subTest(name):
                self.assertIsNone(self.runner().snapshot)
        for text in ("", "[]", "{}", '{"model": "Fable", "fetched_at": 3, "meters": [1]}',
                     '{"model": "Fable", "fetched_at": "2026-12-25T00:00:00", "meters": []}'):
            self.path.write_text(text)
            with self.subTest(text):
                self.assertIsNone(self.runner().snapshot)

    def test_a_folder_that_can_not_be_written_does_not_stop_the_resident(self):
        self.path.parent.write_text("フォルダではない")
        with self.assertLogs(cli.log, "WARNING") as logs, \
                mock.patch.object(cli, "fetch_snapshot", return_value=self.saved(0)):
            runner = self.runner()
            runner._fetch_if_due()
            runner._save()
        self.assertEqual(len([m for m in logs.output if "保存できません" in m]), 1)


class WatchdogTest(unittest.TestCase):
    """固まった常駐は、launchd の KeepAlive では起動し直されない（2026-12-25）。"""

    def run_child(self, body):
        code = ("import sys, time; from claude_usage_display import __main__ as cli\n"
                "dog = cli._Watchdog(0.4)\ndog.start()\n" + body)
        return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30,
                              cwd=Path(cli.__file__).resolve().parent.parent)

    def test_a_stuck_process_exits_and_tells_where_it_was(self):
        result = self.run_child("def stuck():\n    time.sleep(20)\nstuck()\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("in stuck", result.stderr)

    def test_a_process_that_keeps_going_is_left_alone(self):
        result = self.run_child("for _ in range(20):\n    time.sleep(0.05); dog.beat()\nsys.exit(7)\n")
        self.assertEqual(result.returncode, 7)

    def test_long_waits_count_as_progress(self):
        for presence in (mock.Mock(enabled=False), mock.Mock(enabled=True, away=lambda: False)):
            runner = cli.Runner(make_args())
            runner.presence, waits = presence, []
            clock = [0.0]
            runner.stop.wait = lambda seconds: (waits.append(seconds), clock.__setitem__(0, clock[0] + seconds))
            with mock.patch.object(cli.time, "monotonic", lambda: clock[0]):
                runner._wait(3600)
                self.assertEqual((clock[0], runner.watchdog.beat_at), (3600, 3600))
            self.assertLessEqual(max(waits), 30)

    def test_waiting_for_a_display_or_a_person_counts_as_progress(self):
        # _wait を通らない待ち方。合図が無いと、正常なのに 10 分ごとに終わる
        from tests.test_server_monitor import config

        monitor_args = argparse.Namespace(flip=False, device="3.5", brightness=30, interval=60, portrait=False)
        for make in (lambda: cli.Runner(make_args()),
                     lambda: cli.MonitorRunner(monitor_args, config(), reader=mock.Mock())):
            for away in (False, True):
                runner = make()
                with self.subTest(runner=type(runner).__name__, away=away):
                    clock, silent = [0.0], []
                    runner.watchdog = cli._Watchdog()
                    runner.watchdog.start, runner.watchdog.beat_at = mock.Mock(), 0.0
                    runner.presence = mock.Mock(enabled=True, away=lambda: away)
                    runner.display = mock.Mock() if away else None
                    runner._connect, runner._blank = lambda: False, lambda: True
                    runner.fetch, runner._shutdown = mock.Mock(return_value=None), mock.Mock()

                    def wait(seconds):
                        clock[0] += max(seconds, 0.01)
                        silent.append(clock[0] - runner.watchdog.beat_at)
                        if clock[0] > cli.STUCK_SECONDS * 2:
                            runner.stop.set()

                    runner.stop.wait = wait
                    with mock.patch.object(cli.time, "monotonic", lambda: clock[0]), self.assertLogs(cli.log, "INFO"):
                        runner.loop()
                    runner.watchdog.start.assert_called_once_with()  # 見張りが動いている
                    self.assertLess(max(silent), 60)


class ResetTest(unittest.TestCase):
    def test_every_screen_drops_the_percentage_after_the_reset(self):
        now = datetime.now(timezone.utc)
        meters = lambda percent: tuple(Meter(n, percent, now - timedelta(hours=1)) for n in ("5時間", "週次", "Fable週次"))  # noqa: E731
        for theme in cli.THEMES:
            runner = cli.Runner(make_args(theme=theme))
            images = []
            for percent in (93, None):
                runner.snapshot = Snapshot(meters(percent), now)
                images.append(runner._draw((480, 320)).tobytes())
            with self.subTest(theme=theme):
                self.assertEqual(*images)


class IconsTest(unittest.TestCase):
    def test_icons_follow_the_folder_without_a_restart(self):
        import tempfile

        with tempfile.TemporaryDirectory() as directory, self.assertLogs(cli.log, "INFO") as logs:
            folder = Path(directory) / "icons"
            runner = cli.Runner(make_args(icons=str(folder)))
            self.assertEqual(runner.icons, {})
            folder.mkdir()
            (folder / "claude.png").write_bytes(b"\x89PNG")  # 書き込みの途中
            runner._watch_icons()
            self.assertEqual(runner.icons, {})
            Image.new("RGBA", (40, 40), (255, 255, 255, 255)).save(folder / "claude.png")  # 白一色の見本
            runner._watch_icons()
            self.assertEqual(list(runner.icons), ["claude"])
            with mock.patch.object(cli.gauge, "load_icons") as load:
                runner._watch_icons()  # 変わっていなければ、読み直さない
            load.assert_not_called()
            (folder / "claude.png").unlink()
            folder.rmdir()
            runner._watch_icons()
            self.assertEqual(runner.icons, {})
        self.assertEqual([m.split(":", 2)[2].split(":")[0] for m in logs.output],
                         ["アイコンのフォルダがありません（アイコンなしで描きます）", "アイコンのフォルダが戻りました",
                          "アイコンのフォルダがありません（アイコンなしで描きます）"])


class LocalRunnerTest(unittest.TestCase):
    def test_opens_the_display_at_its_location_and_logs_pressure_swap_and_warnings(self):
        from claude_usage_display import local_monitor as lm
        from tests.test_local_monitor import NOW, sample

        readings = [lm.build(sample(), NOW), lm.build(sample(pressure=2, swap=round(4.2 * 2 ** 30),
                                                         swap_busy_seconds=lm.SWAP_SUSTAINED), NOW),
                    lm.build(sample(), NOW)]
        reader = mock.Mock()
        reader.fetch.side_effect = readings
        args = argparse.Namespace(flip=False, device="3.5", portrait=False, brightness=30, interval=0, title="Mac mini",
                                  ssd="/Volumes/SSD", location=0x00111000)
        runner = cli.LocalRunner(args, reader=reader)
        shown = []
        display = RecordingDisplay(on_show=lambda image: (shown.append(image.getpixel((250 + 58, 44 + 69 - 52 + 5))),
                                                          len(shown) == len(readings) and runner.stop.set()))
        with mock.patch.object(cli, "open_display", return_value=display) as opened, \
                self.assertLogs(cli.log, "INFO") as logs:
            runner.loop()
        opened.assert_called_once_with(False, "3.5", False, 0x00111000)
        self.assertEqual(len(shown), 3)
        self.assertTrue(near_color(shown[1], cli.gauge.ORANGE))  # 逼迫の段階 2 で、メモリのリングがオレンジ
        messages = [r.getMessage() for r in logs.records]
        self.assertEqual([m for m in messages if m.startswith("メモリの逼迫")],
                         ["メモリの逼迫の段階 1、スワップ 0.0 GB", "メモリの逼迫の段階 2、スワップ 4.2 GB",
                          "メモリの逼迫の段階 1、スワップ 0.0 GB"])
        self.assertIn("見出しの注意: メモリ逼迫　スワップ 4.2 GB", messages)
        self.assertIn("見出しの注意: なし", messages)

    def test_warnings_are_logged_again_only_when_more_than_the_amount_changes(self):
        from claude_usage_display import local_monitor as lm
        from tests.test_local_monitor import NOW, sample

        texts = ("メモリ逼迫　スワップ 4.2 GB", "メモリ逼迫　スワップ 4.7 GB", "backup のバックアップが 3 日ありません",
                 "backup のバックアップが 4 日ありません", "backup2 のバックアップが 4 日ありません")
        reader = mock.Mock()
        reader.fetch.side_effect = [cli_replace(lm.build(sample(), NOW), warnings=(w,)) for w in texts]
        args = argparse.Namespace(flip=False, device="3.5", portrait=False, brightness=30, interval=0, title="Mac mini",
                                  ssd="/Volumes/SSD", location=None)
        runner = cli.LocalRunner(args, reader=reader)
        with self.assertLogs(cli.log, "INFO") as logs:
            for _ in texts:
                runner.fetch()
        logged = [r.getMessage().removeprefix("見出しの注意: ") for r in logs.records if "見出しの注意" in r.getMessage()]
        self.assertEqual(logged, [texts[0], texts[2], texts[4]])

    def test_read_errors_keep_the_last_values_and_are_logged_once(self):
        from claude_usage_display import local_monitor as lm
        from tests.test_local_monitor import NOW, sample

        reader = mock.Mock()
        reader.fetch.side_effect = [lm.build(sample(), NOW), OSError("読めない"), OSError("読めない"),
                                    lm.build(sample(), NOW)]
        args = argparse.Namespace(flip=False, device="3.5", portrait=False, brightness=30, interval=0, title="Mac mini",
                                  ssd="/Volumes/SSD", location=None)
        runner = cli.LocalRunner(args, reader=reader)
        with self.assertLogs(cli.log, "INFO") as logs:
            runner.assessment = runner.fetch()
            status = runner.status
            for _ in range(2):  # 読めない間は、前回の判定と値をそのまま使う
                self.assertIs(runner.fetch(), runner.assessment)
                self.assertIs(runner.status, status)
                # 古い値だと分かるように、見出しに出す（2026-12-25）
                self.assertEqual(runner.error, "値を読めません")
                runner.display = mock.Mock(width=480, height=320)
                header = runner._render().crop((0, 0, 480, 40))
                self.assertTrue(any(near_color(p, (255, 146, 48)) for p in header.get_flattened_data()))
            runner.fetch()
            self.assertIsNone(runner.error)
        messages = [r.getMessage() for r in logs.records]
        self.assertEqual(messages.count("この Mac の値を読めません"), 1)
        self.assertIn("この Mac の値を読めるようになりました", messages)
        self.assertIsNotNone(runner.status)


def near_color(pixel, color, tolerance=12):
    return all(abs(a - b) <= tolerance for a, b in zip(pixel, color))


class FakePresence:
    """席を離れているかを、決めた順に答える。"""

    enabled = True
    away_after = 600

    def __init__(self, answers):
        self.answers = list(answers)

    def away(self):
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


class RecordingDisplay:
    def __init__(self, on_show=None):
        self.calls = []
        self.on_show = on_show
        self.width, self.height = 480, 320

    def initialize(self, brightness):
        self.calls.append("initialize")

    def blank(self):
        self.calls.append("blank")

    def unblank(self, brightness):
        self.calls.append(f"unblank {brightness}")

    def show(self, image):
        self.calls.append("show")
        if self.on_show:
            self.on_show(image)

    def close(self):
        self.calls.append("close")


class AwayTest(unittest.TestCase):
    """席を離れている間の消灯（焼き付き対策。2026-10-15）。"""

    def setUp(self):
        patcher = mock.patch.object(cli, "POLL_SECONDS", 0)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_usage_screen_stops_fetching_while_away_and_redraws_when_back(self):
        runner = cli.Runner(make_args(brightness=40))
        runner.presence = FakePresence([True, True, False])
        display = RecordingDisplay(on_show=lambda image: runner.stop.set())
        with mock.patch.object(cli, "open_display", return_value=display), \
                mock.patch.object(cli, "fetch_snapshot", return_value=snapshot()) as fetch, \
                self.assertLogs(cli.log, "INFO") as logs:
            runner.loop()
        self.assertEqual(display.calls, ["initialize", "blank", "unblank 40", "show", "blank", "close"])
        fetch.assert_called_once()  # 離れている間は取得しない
        messages = [r.getMessage() for r in logs.records]
        self.assertIn("席を離れたので消灯しました（無操作 10 分）", messages)
        self.assertIn("操作が戻ったので点灯しました", messages)

    def test_server_screen_lights_up_only_for_a_red_alert_while_away(self):
        from tests.test_server_monitor import config, status

        runner = cli.MonitorRunner(argparse.Namespace(flip=False, device="3.5", brightness=25, interval=0, portrait=False),
                                   config(), reader=mock.Mock())
        runner.presence = FakePresence([True])
        statuses = iter([status(), status(values=(92, 61, 47, 3)), status()])

        def fetch():
            value = next(statuses, None)
            if value is None:
                runner.stop.set()
                return last
            return value

        last = status()
        runner.reader.fetch.side_effect = fetch
        shown = []
        display = RecordingDisplay(on_show=lambda image: shown.append(image.getpixel((2, 300))))
        now = last.fetched_at
        with mock.patch.object(cli, "open_display", return_value=display), \
                mock.patch.object(cli, "datetime", mock.Mock(wraps=datetime, now=lambda tz=None: now)), \
                self.assertLogs(cli.log, "INFO") as logs:
            runner.loop()
        # 終わるときは消灯中なので、消し直さずに閉じる
        self.assertEqual(display.calls, ["initialize", "blank", "unblank 25", "show", "blank", "close"])
        self.assertEqual(shown, [cli.gauge.RED])
        self.assertIn("異常が起きた（席を離れています）ので点灯しました", [r.getMessage() for r in logs.records])


class ShutdownTest(unittest.TestCase):
    """終わるときは画面を消してから閉じる（最後の画面が点き続けないように。2026-10-17）。"""

    def test_each_resident_blanks_the_screen_before_closing(self):
        from tests.test_server_monitor import config, status

        usage = cli.Runner(make_args())
        server = cli.MonitorRunner(argparse.Namespace(flip=False, device="3.5", brightness=25, interval=0, portrait=False),
                                   config(), reader=mock.Mock(**{"fetch.return_value": status()}))
        for runner in (usage, server):
            with self.subTest(runner=type(runner).__name__):
                display = RecordingDisplay(on_show=lambda image, runner=runner: runner.stop.set())
                with mock.patch.object(cli, "open_display", return_value=display), \
                        mock.patch.object(cli, "fetch_snapshot", return_value=snapshot()), \
                        self.assertLogs(cli.log, "INFO") as logs:
                    runner.loop()
                self.assertEqual(display.calls[-3:], ["show", "blank", "close"])
                self.assertIsNone(runner.display)
                self.assertEqual(logs.records[-1].getMessage(), "終了しました")

    def test_a_display_unplugged_before_stopping_is_closed_quietly(self):
        import usb.core

        runner = cli.Runner(make_args())

        class Unplugged(RecordingDisplay):
            def blank(self):
                raise usb.core.USBError("No such device", -4, errno.ENODEV)

        display = Unplugged(on_show=lambda image: runner.stop.set())
        with mock.patch.object(cli, "open_display", return_value=display), \
                mock.patch.object(cli, "fetch_snapshot", return_value=snapshot()), \
                self.assertLogs(cli.log, "INFO") as logs:
            runner.loop()
        self.assertEqual(display.calls[-1], "close")
        self.assertEqual([r.levelname for r in logs.records], ["INFO"] * len(logs.records))


class ArgumentsTest(unittest.TestCase):
    def setUp(self):
        # main() はログの出力先を設定する。後に続くテストの出力にログが混ざらないよう止める
        patcher = mock.patch.object(cli.logging, "basicConfig")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_rejects_out_of_range_options_before_starting(self):
        for argv in (["run", "--brightness", "101"], ["run", "--brightness", "-1"],
                     ["test-pattern", "--brightness", "101"], ["run", "--interval", "59"],
                     ["run", "--theme", "unknown"], ["run", "--gemini-interval", "299"],
                     ["run", "--gemini", "--theme", "classic"], ["run", "--gemini", "--theme", "agents"], ["preview", "--gemini", "--theme", "classic"],
                     ["run", "--away-minutes", "-1"], ["run", "--away-minutes", "1441"]):
            with self.subTest(argv=argv), mock.patch.object(cli, "cmd_run") as run, \
                    mock.patch.object(cli, "cmd_test_pattern") as test_pattern, mock.patch("sys.stderr"):
                with self.assertRaises(SystemExit) as raised:
                    cli.main(argv)
                self.assertEqual(raised.exception.code, 2)
                run.assert_not_called()
                test_pattern.assert_not_called()

    def test_accepts_brightness_bounds(self):
        for value in ("0", "100"):
            with self.subTest(value=value), mock.patch.object(cli, "cmd_run", return_value=0) as run:
                self.assertEqual(cli.main(["run", "--brightness", value]), 0)
                self.assertEqual(run.call_args.args[0].brightness, int(value))

    def test_away_minutes_default_to_ten_for_both_residents(self):
        for argv in (["run"], ["monitor"], ["run", "--away-minutes", "0"]):
            with self.subTest(argv=argv), mock.patch.object(cli, "cmd_run", return_value=0) as run, \
                    mock.patch.object(cli, "cmd_monitor", return_value=0) as monitor:
                cli.main(argv)
                called = run if argv[0] == "run" else monitor
                self.assertEqual(called.call_args.args[0].away_minutes, int(argv[2]) if len(argv) > 2 else 10)

    def test_default_source_never_touches_the_api_or_the_token(self):
        """既定では、利用枠の API を直接呼ばず、Keychain のトークンも読まない（2026-12-27 ユーザーが決定）。"""
        with mock.patch.object(cli, "cmd_run", return_value=0) as run:
            cli.main(["run"])
        args = run.call_args.args[0]
        self.assertEqual(args.source, "cli")
        with mock.patch.object(cli, "fetch_snapshot", side_effect=AssertionError("API")), \
                mock.patch("claude_usage_display.usage.read_access_token", side_effect=AssertionError("Keychain")), \
                mock.patch.object(cli.ClaudeReader, "fetch",
                                  side_effect=[UsageError("利用枠を更新できません"), snapshot()]) as fetch:
            runner = cli.Runner(args)
            runner._fetch_if_due()
            self.assertEqual(runner.status, "利用枠を更新できません")
            self.assertGreater(runner.next_fetch, time.monotonic() + 290)  # 1 回に 10 秒かかるので、すぐには取り直さない
            runner.next_fetch = 0.0
            runner._fetch_if_due()
            self.assertIsNone(runner.status)
        self.assertEqual([c.args for c in fetch.call_args_list], [("Fable",), ("Fable",)])

    def test_usage_is_fetched_every_five_minutes_by_default(self):
        """HTTP 429 を減らすため、2 分から延ばした（2026-12-27 ユーザーが決定）。サーバーの状態は 60 秒のまま。"""
        with mock.patch.object(cli, "cmd_run", return_value=0) as run, \
                mock.patch.object(cli, "cmd_monitor", return_value=0) as monitor:
            cli.main(["run"])
            cli.main(["monitor"])
        self.assertEqual((run.call_args.args[0].interval, monitor.call_args.args[0].interval), (300, 60))

    def test_local_defaults_and_location(self):
        with mock.patch.object(cli, "cmd_local", return_value=0) as local:
            cli.main(["local"])
            args = local.call_args.args[0]
            self.assertEqual((args.interval, args.away_minutes, args.ssd, args.location, args.title, args.logo),
                             (60, 10, "/Volumes/SSD", None, None, None))
            for text in ("0x00111000", "00111000"):
                cli.main(["local", "--location", text])
                self.assertEqual(local.call_args.args[0].location, 0x00111000)
        with mock.patch.object(cli, "cmd_monitor", return_value=0) as monitor:
            cli.main(["monitor", "--device", "3.5", "--location", "0x00111000"])
            self.assertEqual(monitor.call_args.args[0].location, 0x00111000)
        for argv in (["local", "--location", "zz"], ["local", "--location", "0x100000000"], ["local", "--device", "3.5"],
                     ["monitor", "--device", "5.2", "--location", "0x00111000"], ["local", "--demo", "normal"],
                     ["local", "--interval", "59"]):
            with self.subTest(argv=argv), mock.patch.object(cli, "cmd_local") as local, \
                    mock.patch.object(cli, "cmd_monitor") as monitor, mock.patch("sys.stderr"):
                with self.assertRaises(SystemExit) as raised:
                    cli.main(argv)
                self.assertEqual(raised.exception.code, 2)
                local.assert_not_called()
                monitor.assert_not_called()

    def test_local_logo_is_an_absolute_path_and_reaches_the_screen(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            logo = Path(directory) / "logo.png"
            Image.new("RGBA", (40, 50), (255, 255, 255, 255)).save(logo)  # 白一色の見本（本物のロゴは使わない）
            with mock.patch.object(cli, "cmd_local", return_value=0) as local, \
                    mock.patch.dict("os.environ", {"HOME": directory}):
                cli.main(["local", "--logo", "~/logo.png"])
            args = local.call_args.args[0]
            self.assertEqual(args.logo, str(logo.resolve()))
            args.title = "Mac mini"
            self.assertEqual(cli.LocalRunner(args, reader=mock.Mock()).config.logo, args.logo)
            plain = argparse.Namespace(title="Mac mini", ssd="/Volumes/SSD")  # --logo が無い常駐（テストの引数など）
            self.assertIsNone(cli._local_config(plain).logo)

    def test_local_logo_may_be_missing_when_the_resident_starts(self):
        # 2026-11-15、画像が無くても起動する（ロゴなしで描く）。書き間違いは登録のスクリプトが止める
        with mock.patch.object(cli, "cmd_local", return_value=0) as local:
            self.assertEqual(cli.main(["local", "--logo", "/nonexistent/logo.png"]), 0)
        self.assertEqual(local.call_args.args[0].logo, "/nonexistent/logo.png")

    def test_local_warnings_use_the_whole_header_row(self):
        # 2026-11-02、この Mac の状態の画面も、注意は見出しの行をまるごと使って大きく出す（ユーザーの指示）
        args = argparse.Namespace(title="Mac mini", ssd="/Volumes/SSD")
        self.assertTrue(cli._local_config(args).large_alerts)
        now = datetime(2026, 10, 15, 9, 0, tzinfo=timezone.utc)
        reading = cli.local_monitor.build(cli.local_monitor.demo_sample("warning", now), now)
        image = cli.monitor_screen.render(reading.status, cli.Assessment((), reading.warnings, frozenset()),
                                          cli._local_config(args), note=reading.note)
        stamp = [image.getpixel((x, y)) for x in range(380, 460) for y in range(8, 30)]
        self.assertFalse(any(min(p) > 200 for p in stamp))  # 右上の時刻（白）を出さない
        title = [image.getpixel((x, 20)) for x in range(20, 80)]
        self.assertFalse(any(min(p) > 200 for p in title))  # 名前（白）を出さない

    def test_preview_size(self):
        for argv, expected in ((["preview"], "480x320"), (["preview", "--size", "1280x720"], "1280x720")):
            with self.subTest(argv=argv), mock.patch.object(cli, "cmd_preview", return_value=0) as preview:
                cli.main(argv)
                self.assertEqual(preview.call_args.args[0].size, expected)

    def test_model_can_be_given_after_the_command(self):
        # 自動起動の登録は、オプションを run の後ろに置く（2026-12-25 までは、登録では --model を使えなかった）
        for argv, expected in ((["run"], "Fable"), (["--model", "Opus", "run"], "Opus"), (["run", "--model", "Opus"], "Opus")):
            with self.subTest(argv=argv), mock.patch.object(cli, "cmd_run", return_value=0) as run:
                cli.main(argv)
                self.assertEqual(run.call_args.args[0].model, expected)

    def test_every_theme_accepts_icons(self):
        # 横棒の画面にアイコンのフォルダを付けると、TypeError で常駐が落ちた（2026-12-25）
        icons = {"claude": Image.new("RGBA", (40, 40), (255, 255, 255, 255))}
        for name, draw in cli.THEMES.items():
            with self.subTest(theme=name):
                image = draw(snapshot(), datetime.now(timezone.utc), None, size=(480, 320), icons=icons)
                self.assertEqual(image.size, (480, 320))

    def test_theme_defaults_to_gauge_and_classic_stays_available(self):
        for argv, expected in ((["run"], "gauge"), (["run", "--theme", "classic"], "classic"),
                               (["preview", "--theme", "classic"], "classic")):
            with self.subTest(argv=argv), mock.patch.object(cli, "cmd_run", return_value=0) as run, \
                    mock.patch.object(cli, "cmd_preview", return_value=0) as preview:
                cli.main(argv)
                called = run if argv[0] == "run" else preview
                self.assertEqual(called.call_args.args[0].theme, expected)


if __name__ == "__main__":
    unittest.main()
