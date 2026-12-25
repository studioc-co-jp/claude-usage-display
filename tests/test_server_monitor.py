import dataclasses
import io
import dataclasses
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from claude_usage_display import server_monitor as sm

NOW = datetime(2026, 10, 10, 3, 0, tzinfo=timezone.utc)  # JST 12:00
EXAMPLE = Path(__file__).resolve().parent.parent / "monitor.example.toml"


def config(**overrides):
    base = sm.load_config(str(EXAMPLE))
    return sm.MonitorConfig(**{**base.__dict__, **overrides})


def status(values=(23, 61, 47, 3), age=timedelta(minutes=1), incidents=(), state_age=timedelta(seconds=30), cfg=None,
           streaks=None):
    """``streaks`` を省くと、しきい値以上の値は datapoints 回続いている（アラームの条件を満たす）ものとして作る。"""
    cfg = cfg or config()
    if streaks is None:
        streaks = [spec.datapoints if value is not None and value >= spec.threshold else 0
                   for spec, value in zip(cfg.metrics, values)]
    metrics = tuple(sm.MetricValue(spec, value, None if value is None else NOW - age, streak)
                    for spec, value, streak in zip(cfg.metrics, values, streaks))
    return sm.ServerStatus(metrics, sm.MonitorState(tuple(incidents), NOW - state_age), NOW)


class ConfigTest(unittest.TestCase):
    def test_amount_lines_come_from_note_and_capacity(self):
        # 2026-11-21、5.2 インチの名前の下の量。CloudWatch は割合しか持たないので、容量は設定に書く
        cfg = sm.load_config(str(EXAMPLE))
        self.assertEqual([(m.note, m.capacity_gb) for m in cfg.metrics],
                         [("2 vCPU", None), (None, 3.7), (None, 80), (None, 2.0)])
        cpu, memory, disk, swap = cfg.metrics
        self.assertEqual(cpu.amount_lines(13), ("2 vCPU",))
        self.assertEqual(memory.amount_lines(47.3), ("1.8/3.7 GB",))  # 10 GB 未満は小数 1 桁
        self.assertEqual(disk.amount_lines(36.8), ("29/80 GB",))  # 10 GB 以上は整数
        self.assertEqual(swap.amount_lines(None), ("--/2.0 GB",))  # 値が届いていない
        self.assertIsNone(sm.MetricSpec("CPU", "n", "cpu", (), 80).amount_lines(13))  # どちらも無ければ出さない
        with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as f:
            f.write(EXAMPLE.read_text().replace("capacity_gb = 3.7", "capacity_gb = 0"))
        self.addCleanup(Path(f.name).unlink)
        with self.assertRaises(sm.ConfigError):
            sm.load_config(f.name)

    def test_example_is_valid(self):
        cfg = sm.load_config(str(EXAMPLE))
        self.assertEqual([m.label for m in cfg.metrics], ["CPU", "メモリ", "ディスク", "スワップ"])
        self.assertEqual(cfg.metrics[0].dimensions, (("cpu", "cpu-total"),))
        self.assertEqual(cfg.metrics[0].threshold, 80)
        # アラームと同じ条件: CPU・メモリは 1 分×5、ディスクは 1 回、スワップは 5 分×3
        self.assertEqual([(m.period, m.datapoints) for m in cfg.metrics], [(60, 5), (60, 5), (60, 1), (300, 3)])
        self.assertEqual(cfg.state_stale, timedelta(seconds=300))
        self.assertEqual(cfg.display_name(sm.Incident("http", "top", "", None)), "トップ")
        self.assertEqual(cfg.display_name(sm.Incident("tls", "example.com", "", None)), "証明書 example.com")

    def test_counters_are_optional_and_at_most_two(self):
        cfg = sm.load_config(str(EXAMPLE))
        self.assertEqual([(c.label, c.name, c.alert_at) for c in cfg.counters],
                         [("5xx エラー", "Http5xx", 5), ("PHP エラー", "PhpFatalError", 1)])
        text = EXAMPLE.read_text()
        start = text.index("[[counters]]")
        for body, ok in ((text[:start], True), (text + "\n" + text[start:], False)):  # 0 個は省ける、4 個は多すぎる
            with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as f:
                f.write(body)
            self.addCleanup(Path(f.name).unlink)
            with self.subTest(ok=ok):
                if ok:
                    self.assertEqual(sm.load_config(f.name).counters, ())
                else:
                    with self.assertRaises(sm.ConfigError):
                        sm.load_config(f.name)

    def test_period_and_datapoints_are_checked(self):
        text = EXAMPLE.read_text()
        for bad in ("period = 90", "period = 30", "datapoints = 0"):
            broken = text.replace("period = 60\ndatapoints = 5   # 5 分続いたら", bad, 1)
            self.assertNotEqual(broken, text)
            with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as f:
                f.write(broken)
            self.addCleanup(Path(f.name).unlink)
            with self.subTest(bad=bad), self.assertRaises(sm.ConfigError):
                sm.load_config(f.name)

    def test_needs_four_metrics_and_an_existing_file(self):
        text = EXAMPLE.read_text()
        three = text[:text.rindex("[[metrics]]")]
        with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as f:
            f.write(three)
        self.addCleanup(Path(f.name).unlink)
        with self.assertRaises(sm.ConfigError):
            sm.load_config(f.name)
        with self.assertRaises(sm.ConfigError):
            sm.load_config("/nonexistent/monitor.toml")

    def test_logo_is_relative_to_the_config_file_and_may_be_missing(self):
        # 2026-11-15、画像が無くても設定を読めるようにした（常駐はロゴなしで描く。Mac の再起動で画面を止めないため）
        self.assertIsNone(sm.load_config(str(EXAMPLE)).logo)
        self.assertFalse(sm.load_config(str(EXAMPLE)).logo_missing())
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: [p.unlink() for p in folder.iterdir()] and None or folder.rmdir())
        path = folder / "monitor.toml"
        path.write_text(EXAMPLE.read_text().replace('title = "example.com"\n', 'title = "example.com"\nlogo = "mark.png"\n'))
        missing = sm.load_config(str(path))
        self.assertEqual(missing.logo, str((folder / "mark.png").resolve()))
        self.assertTrue(missing.logo_missing())
        (folder / "mark.png").write_bytes(b"")
        self.assertEqual(sm.load_config(str(path)).logo, missing.logo)
        self.assertFalse(missing.logo_missing())  # 画像を戻せば、読み直さなくても「ある」になる

    def write_acknowledged(self, lines: str) -> str:
        text = EXAMPLE.read_text().replace("[state.names]", f"[state.acknowledged]\n{lines}\n\n[state.names]", 1)
        with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as f:
            f.write(text)
        self.addCleanup(Path(f.name).unlink)
        return f.name

    def test_acknowledged_is_read_as_utc_seconds(self):
        self.assertEqual(sm.load_config(str(EXAMPLE)).acknowledged, ())
        # 時差を書かない時刻は日本時間とみなす。名前の無い項目（ledger）は種類だけで書く
        path = self.write_acknowledged('"job:nightly-backup" = 2026-10-10T09:00:00+09:00\nledger = 2026-10-10T12:30:00')
        self.assertEqual(sm.load_config(path).acknowledged,
                         ((("job", "nightly-backup"), datetime(2026, 10, 10, 0, 0, tzinfo=timezone.utc)),
                          (("ledger", "ledger"), datetime(2026, 10, 10, 3, 30, tzinfo=timezone.utc))))
        with self.assertRaises(sm.ConfigError):
            sm.load_config(self.write_acknowledged('"job:nightly-backup" = true'))

    def test_acknowledge_line_can_be_pasted_back(self):
        cfg = sm.load_config(str(EXAMPLE))
        incident = sm.Incident("http", "top", "HTTP 503（期待 200）", NOW + timedelta(microseconds=700_000))
        line = sm.acknowledge_line(cfg, incident)
        self.assertEqual(line, '"http:top" = 2026-10-10T12:00:00+09:00  # トップ HTTP 503（期待 200）')
        self.assertTrue(sm.load_config(self.write_acknowledged(line)).acknowledges(incident))
        self.assertIsNone(sm.acknowledge_line(cfg, sm.Incident("ledger", "ledger", "違う", None)))


class ParseTest(unittest.TestCase):
    def test_latest_datapoint(self):
        points = [{"Timestamp": NOW - timedelta(minutes=3), "Average": 10.0},
                  {"Timestamp": NOW - timedelta(minutes=1), "Average": 12.5}]
        self.assertEqual(sm.latest(points), (12.5, NOW - timedelta(minutes=1)))
        self.assertEqual(sm.latest([]), (None, None))

    def test_over_streak_counts_only_the_latest_unbroken_run(self):
        def points(*pairs):
            return [{"Timestamp": NOW - timedelta(minutes=m), "Average": v} for m, v in pairs]

        self.assertEqual(sm.over_streak(points((1, 85), (2, 90), (3, 81), (4, 70), (5, 95)), 80, 60), 3)
        self.assertEqual(sm.over_streak(points((1, 79), (2, 90)), 80, 60), 0)       # いちばん新しい値が下回る
        self.assertEqual(sm.over_streak(points((1, 90), (3, 90), (4, 90)), 80, 60), 1)  # 間が空いたら続いていない
        self.assertEqual(sm.over_streak(points((5, 95), (10, 95), (15, 95)), 90, 300), 3)
        self.assertEqual(sm.over_streak([], 80, 60), 0)

    def test_state_keeps_only_alerting_entries(self):
        since = (NOW - timedelta(hours=1)).timestamp()
        document = {"_meta": {"started": 1}, "http:top": {"alerting": True, "reason": "HTTP 503", "since": since},
                    "http:login": {"alerting": False, "fails": 1}, "ledger": {"alerting": True, "reason": "違う"}}
        state = sm.parse_state(document, NOW)
        self.assertEqual([(i.kind, i.name) for i in state.incidents], [("http", "top"), ("ledger", "ledger")])
        self.assertEqual(state.incidents[0].since, NOW - timedelta(hours=1))


class AssessTest(unittest.TestCase):
    def test_normal(self):
        result = sm.assess(status(), config(), NOW)
        self.assertFalse(result.red)
        self.assertEqual(result.warnings, ())

    def test_threshold_and_missing_values_turn_red(self):
        result = sm.assess(status(values=(92, None, 47, 3)), config(), NOW)
        self.assertEqual(result.alerts, ("メモリの値が届いていません", "CPU 92%（80% 以上が 5 分）"))
        self.assertEqual(result.alerting_metrics, {"CPU", "メモリ"})

    def test_values_may_be_ten_minutes_late(self):
        # CloudWatch に載るまでの遅れで赤にしない（2026-12-24。それまでは 5 分）。スワップは 5 分ごとなので 3 周期
        self.assertFalse(sm.assess(status(age=timedelta(minutes=10)), config(), NOW).red)
        self.assertEqual(sm.assess(status(age=timedelta(minutes=11)), config(), NOW).alerts,
                         ("CPUの値が届いていません", "メモリの値が届いていません", "ディスクの値が届いていません"))
        self.assertEqual(len(sm.assess(status(age=timedelta(minutes=16)), config(), NOW).alerts), 4)
        for spec in config().metrics:  # 待つ長さより、読む範囲のほうが広い
            self.assertGreater(spec.window, spec.stale_after)

    def test_a_short_spike_does_not_turn_the_screen_red(self):
        # CPU 92% が 4 分続いただけ（アラームは 5 分）。画面は赤にしないが、リングはしきい値以上の色
        result = sm.assess(status(values=(92, 61, 47, 3), streaks=(4, 0, 0, 0)), config(), NOW)
        self.assertFalse(result.red)
        self.assertEqual(sm.warning_tint(92, 80), "critical")
        self.assertTrue(sm.assess(status(values=(92, 61, 47, 3), streaks=(5, 0, 0, 0)), config(), NOW).red)

    def test_a_single_datapoint_is_enough_where_the_alarm_needs_one(self):
        # ディスクは datapoints 1。スワップは 5 分の平均が 3 回で、2 回では赤にしない
        result = sm.assess(status(values=(23, 61, 91, 95), streaks=(0, 0, 1, 2)), config(), NOW)
        self.assertEqual(result.alerts, ("ディスク 91%（しきい値 90%）",))
        self.assertIn("スワップ 95%（90% 以上が 15 分）",
                      sm.assess(status(values=(23, 61, 47, 95), streaks=(0, 0, 0, 3)), config(), NOW).alerts)

    def test_a_long_period_is_not_stale_after_five_minutes(self):
        # スワップは 5 分ごとの平均なので、いちばん新しい点が 14 分前でも届いている
        cfg = config()
        metrics = tuple(sm.MetricValue(spec, 3.0, NOW - (timedelta(minutes=14) if spec.period == 300 else timedelta(minutes=1)), 0)
                        for spec in cfg.metrics)
        self.assertFalse(sm.assess(sm.ServerStatus(metrics, None, NOW), cfg, NOW).red)

    def test_site_turns_red_but_jobs_only_warn(self):
        incidents = (sm.Incident("job", "nightly-backup", "直近の実行が失敗", None),
                     sm.Incident("ledger", "ledger", "違う", None),
                     sm.Incident("http", "top", "HTTP 503（期待 200）", None))
        result = sm.assess(status(values=(92, 61, 47, 3), incidents=incidents), config(), NOW)
        self.assertEqual(result.alerts, ("トップ HTTP 503（期待 200）", "CPU 92%（80% 以上が 5 分）"))
        self.assertEqual(result.warnings, ("ジョブ障害 1 件・監視の障害 1 件（nightly-backup ほか）",))

    def test_single_incident_shows_its_name_and_reason(self):
        """件数だけでは本物の障害かが分からないので、1 件なら表示名と理由の最初の文を出す（括弧の中は除く）。"""
        settings = sm.Incident("settings", "settings", "設定ファイル（aaaa）が見本（bbbb）と違う。書き直す",
                               None, "見本の設定")
        result = sm.assess(status(incidents=(settings,)), config(), NOW)
        self.assertEqual(result.warnings, ("見本の設定: 設定ファイルが見本と違う",))
        # 表示名が状態ファイルに無ければ ID で出す
        job = sm.Incident("job", "nightly-backup", "直近の実行が失敗", None)
        self.assertEqual(sm.assess(status(incidents=(job,)), config(), NOW).warnings,
                         ("nightly-backup: 直近の実行が失敗",))

    def test_long_name_is_cut(self):
        job = sm.Incident("job", "x", "直近の実行が失敗", None, "a-very-long-job-name-for-the-screen")
        self.assertEqual(sm.assess(status(incidents=(job,)), config(), NOW).warnings,
                         ("a-very-long-job-nam…: 直近の実行が失敗",))

    def test_state_name_becomes_the_label(self):
        state = sm.parse_state({"job:x": {"alerting": True, "reason": "直近の実行が失敗", "name": "夜間の控え"}}, NOW)
        self.assertEqual(state.incidents[0].label, "夜間の控え")

    def test_acknowledged_incident_is_left_out_while_it_lasts(self):
        # 状態ファイルの since は秒の小数を持つ。設定には秒まで書くので、秒までで比べる
        since = NOW - timedelta(hours=3) + timedelta(microseconds=400_000)
        job = sm.Incident("job", "nightly-backup", "直近の実行が失敗", since)
        site = sm.Incident("http", "top", "HTTP 503（期待 200）", since)
        cfg = config(acknowledged=((("job", "nightly-backup"), NOW - timedelta(hours=3)),
                                   (("http", "top"), NOW - timedelta(hours=3))))
        result = sm.assess(status(incidents=(job, site)), cfg, NOW)
        self.assertFalse(result.red)
        self.assertEqual(result.warnings, ())
        self.assertEqual(result.acknowledged, ("job:nightly-backup（10-10 09:00 から）", "http:top（10-10 09:00 から）"))
        # 成功に戻ってから再び失敗すると since が変わるので、また出る
        again = sm.Incident("job", "nightly-backup", "直近の実行が失敗", NOW - timedelta(minutes=5))
        other = sm.Incident("job", "mail-check", "直近の実行が失敗", since)
        result = sm.assess(status(incidents=(again, other)), cfg, NOW)
        self.assertEqual(result.warnings, ("ジョブ障害 2 件（nightly-backup ほか）",))
        self.assertEqual(result.acknowledged, ())
        self.assertEqual(sm.ended_acknowledgements(cfg, (again, other)),
                         (sm.Incident("job", "nightly-backup", "", NOW - timedelta(hours=3)),
                          sm.Incident("http", "top", "", NOW - timedelta(hours=3))))

    def test_stopped_monitor_comes_first(self):
        result = sm.assess(status(values=(92, 61, 47, 3), state_age=timedelta(minutes=6)), config(), NOW)
        self.assertEqual(result.alerts[0], "監視が止まっています（11:54 から）")
        result = sm.assess(status(state_age=timedelta(days=3)), config(), NOW)  # 何日前からかが分かるように
        self.assertEqual(result.alerts[0], f"監視が止まっています（{(NOW - timedelta(days=3)).astimezone(sm.JST):%-m/%-d %H:%M} から）")

        # 値の取得に失敗している間は、判定の時点（昨日）ではなく、実際のいまと比べて日付を付ける
        s = status(state_age=timedelta(hours=1))
        self.assertIn("（10/", sm.assess(s, config(), NOW, NOW + timedelta(days=1)).alerts[0])

    def test_a_new_outage_comes_before_older_troubles(self):
        # 証明書の警告が続く間に起きた停止が、「ほか 1 件」に隠れた（2026-12-25）
        ago = lambda **t: NOW - timedelta(**t)  # noqa: E731
        incidents = (sm.Incident("tls", "cert", "残り 13 日", ago(days=4)), sm.Incident("http", "slow", "応答が遅い", ago(days=2)),
                     sm.Incident("tls", "cert2", "残り 9 日", ago(minutes=1)), sm.Incident("http", "down", "HTTP 503", ago(minutes=3)))
        alerts = sm.assess(status(incidents=incidents), config(), NOW).alerts
        self.assertEqual([a.split()[0] for a in alerts], ["down", "slow", "証明書", "証明書"])
        self.assertIn("cert2", alerts[2])

    def test_tint(self):
        self.assertEqual([sm.warning_tint(v, 80) for v in (64, 65, 79, 80)], ["normal", "warning", "warning", "critical"])


class CounterTest(unittest.TestCase):
    SPEC = sm.CounterSpec("5xx エラー", "Example/Application", "Http5xx", 5)

    def test_hourly_totals_alarmed_hours_and_the_latest_five_minutes(self):
        points = [{"Timestamp": NOW - timedelta(hours=23, minutes=50), "Sum": 2.0},   # 最初の時間
                  {"Timestamp": NOW - timedelta(minutes=55), "Sum": 1.0},             # 最後の時間
                  {"Timestamp": NOW - timedelta(minutes=10), "Sum": 6.0},             # 最後の時間（5 件以上）
                  {"Timestamp": NOW - timedelta(minutes=5), "Sum": 3.0},              # いちばん新しい 5 分間
                  {"Timestamp": NOW - timedelta(hours=25), "Sum": 9.0}]               # 24 時間より前は数えない
        value = sm.counter_value(self.SPEC, points, NOW)
        self.assertEqual(len(value.hourly), 24)
        self.assertEqual((value.hourly[0], value.hourly[-1], value.total), (2.0, 10.0, 12.0))
        self.assertEqual((value.alert_hours[0], value.alert_hours[-1]), (False, True))
        self.assertEqual(value.latest, 3.0)
        self.assertFalse(value.alerting)  # いまの 5 分間は 3 件（5 件未満）

    def test_latest_is_zero_when_no_recent_five_minutes(self):
        # ログが来ない時間は値が無い（警報も欠けた点を 0 件として扱う）。古い 5 分間の値で赤にしない
        stale = [{"Timestamp": NOW - timedelta(minutes=30), "Sum": 12.0}]
        value = sm.counter_value(self.SPEC, stale, NOW)
        self.assertEqual((value.latest, value.alerting, value.total), (0.0, False, 12.0))
        fresh = [{"Timestamp": NOW - timedelta(minutes=5), "Sum": 12.0}]
        self.assertTrue(sm.counter_value(self.SPEC, fresh, NOW).alerting)

    def test_alerting_counter_turns_the_screen_red_after_site_alerts(self):
        cfg = config(counters=(self.SPEC,))
        alarmed = sm.counter_value(self.SPEC, [{"Timestamp": NOW - timedelta(minutes=5), "Sum": 11.0}], NOW)
        base = status(cfg=cfg)
        st = sm.ServerStatus(base.metrics, base.monitor, base.fetched_at, (alarmed,))
        assessment = sm.assess(st, cfg, NOW)
        self.assertTrue(assessment.red)
        self.assertEqual(assessment.alerts, ("5xx エラー 11 件（5 分間）",))
        self.assertIn("5xx エラー", assessment.alerting_metrics)


class ReaderTest(unittest.TestCase):
    def test_credentials_come_from_keychain(self):
        attrs = mock.Mock(stdout='keychain: "x"\n    "acct"<blob>="AKIAEXAMPLE"\n')
        secret = mock.Mock(stdout="secret/value+1\n")
        with mock.patch.object(sm.subprocess, "run", side_effect=[attrs, secret]):
            self.assertEqual(sm.read_credentials("svc"), ("AKIAEXAMPLE", "secret/value+1"))
        with mock.patch.object(sm.subprocess, "run", side_effect=sm.subprocess.CalledProcessError(44, "security")):
            with self.assertRaises(sm.FetchError):
                sm.read_credentials("svc")

    def fetch_with(self, cloudwatch, s3):
        reader = sm.AwsReader(config(state_bucket="bucket", state_key="state/status.json"))
        with mock.patch.object(reader, "_connect", return_value=(cloudwatch, s3)):
            return reader.fetch(NOW)

    def test_fetch_reads_metrics_and_state(self):
        cloudwatch = mock.Mock()
        cloudwatch.get_metric_statistics.return_value = {
            "Datapoints": [{"Timestamp": NOW - timedelta(minutes=2), "Average": 95.0, "Sum": 95.0},
                           {"Timestamp": NOW - timedelta(minutes=1), "Average": 11.0, "Sum": 11.0}]}
        s3 = mock.Mock()
        s3.get_object.return_value = {"Body": io.BytesIO(b'{"http:top": {"alerting": true, "reason": "x"}}'),
                                      "LastModified": NOW - timedelta(seconds=20)}
        result = self.fetch_with(cloudwatch, s3)
        self.assertEqual([m.value for m in result.metrics], [11.0] * 4)
        self.assertEqual([m.streak for m in result.metrics], [0] * 4)  # いちばん新しい 11% で途切れる
        self.assertEqual(result.monitor.incidents[0].name, "top")
        calls = [c.kwargs for c in cloudwatch.get_metric_statistics.call_args_list]
        self.assertEqual((calls[0]["MetricName"], calls[0]["Dimensions"], calls[0]["Period"]),
                         ("cpu_usage_active", [{"Name": "cpu", "Value": "cpu-total"}], 60))
        # スワップは 5 分ごとの平均を、3 回続いたかが分かる範囲（5 分×5）で読む
        self.assertEqual((calls[3]["Period"], calls[3]["EndTime"] - calls[3]["StartTime"]), (300, timedelta(minutes=25)))
        self.assertEqual(calls[0]["EndTime"] - calls[0]["StartTime"], timedelta(minutes=15))
        # 件数は、5 分ごとの合計を直近 24 時間分読む（4 つのメトリクスの後）
        self.assertEqual([(c["MetricName"], c["Period"], c["Statistics"], c["EndTime"] - c["StartTime"]) for c in calls[4:]],
                         [("Http5xx", 300, ["Sum"], timedelta(hours=24)), ("PhpFatalError", 300, ["Sum"], timedelta(hours=24))])
        self.assertEqual([c.latest for c in result.counters], [11.0, 11.0])
        self.assertEqual(result.counters[0].alerting, True)  # 5 分間に 11 件（5 件以上）

    def test_a_count_is_red_for_five_minutes_only(self):
        # 終わりの時刻を分にそろえたら、5〜10 分前の区間が「ちょうど 10 分前」になり、赤が 10 分続いた（2026-12-25）
        happened, red = NOW + timedelta(seconds=30), []

        def answer(**call):
            start = call["StartTime"]
            index = (happened - start) // timedelta(seconds=call["Period"])
            inside = call["Statistics"] == ["Sum"] and happened < call["EndTime"]
            at = start + index * timedelta(seconds=call["Period"])
            return {"Datapoints": [{"Timestamp": at, "Sum": 9.0}] if inside else []}

        cloudwatch = mock.Mock(**{"get_metric_statistics.side_effect": answer})
        reader = sm.AwsReader(config())
        for minute in range(1, 15):
            _, counters = reader._values(cloudwatch, NOW + timedelta(minutes=minute, seconds=20))
            red += [minute] if counters[0].alerting else []
        self.assertEqual(red, [1, 2, 3, 4, 5])

    def test_the_window_is_a_multiple_of_the_period(self):
        for period in (60, 120, 240, 300, 3600):
            for datapoints in (1, 3, 5):
                window = sm.MetricSpec("a", "b", "c", (), 80, period, datapoints).window.total_seconds()
                self.assertEqual(window % period, 0)
                self.assertGreaterEqual(window, max(900, period * (datapoints + 2)))

    def test_the_newest_period_is_always_complete(self):
        # 区間の途中の値を読むと、直前の 5 分間に 40 件あっても「1 件」になり、赤が出ない
        cloudwatch, now = mock.Mock(), NOW + timedelta(seconds=52)
        cloudwatch.get_metric_statistics.return_value = {"Datapoints": []}
        sm.AwsReader(config())._values(cloudwatch, now)
        calls = [c.kwargs for c in cloudwatch.get_metric_statistics.call_args_list]
        self.assertEqual(len(calls), 6)
        for call in calls:
            self.assertEqual(call["EndTime"], NOW)
            self.assertEqual((call["EndTime"] - call["StartTime"]).total_seconds() % call["Period"], 0)

    def test_values_and_state_are_kept_apart_when_only_one_of_them_fails(self):
        # 2026-12-25 までは、監視の状態ファイルだけを読めないときも値をすべて捨て、CPU が上がっても赤にならなかった
        from botocore.exceptions import ClientError

        def points(value, at):
            return {"Datapoints": [{"Timestamp": at - timedelta(minutes=m), "Average": value, "Sum": 0.0} for m in range(15)]}

        gone = ClientError({"Error": {"Code": "NoSuchKey", "Message": "no"}}, "GetObject")
        cloudwatch, s3 = mock.Mock(), mock.Mock()
        body = lambda at: {"Body": io.BytesIO(b"{}"), "LastModified": at}
        reader = sm.AwsReader(config(state_bucket="bucket", state_key="state/status.json"))
        later = NOW + timedelta(minutes=30)
        with mock.patch.object(reader, "_connect", return_value=(cloudwatch, s3)):
            cloudwatch.get_metric_statistics.return_value = points(20.0, NOW)
            s3.get_object.return_value = body(NOW)
            reader.fetch(NOW)
            for failure in ({"side_effect": gone}, {"side_effect": None, "return_value": {"Body": io.BytesIO(b"[]"), "LastModified": later}}):
                s3.get_object.configure_mock(**failure)
                cloudwatch.get_metric_statistics.return_value = points(95.0, later)
                with self.subTest(failure=str(failure)), self.assertRaises(sm.FetchError) as raised:
                    reader.fetch(later)
                assessment = sm.assess(raised.exception.status, config(), later)
                self.assertTrue(any("CPU 95%" in a for a in assessment.alerts), assessment.alerts)
                self.assertFalse(any("監視が止まって" in a for a in assessment.alerts))  # 読めていないだけ
            # 値だけを読めないとき: 監視の状態は新しくなり、値は前回のまま
            s3.get_object.configure_mock(side_effect=None, return_value={
                "Body": io.BytesIO(b'{"http:top": {"alerting": true, "reason": "HTTP 503"}}'), "LastModified": later})
            cloudwatch.get_metric_statistics.side_effect = ClientError({"Error": {"Code": "Throttling"}}, "x")
            with self.assertRaises(sm.FetchError) as raised:
                reader.fetch(later)
            status = raised.exception.status
            self.assertEqual((status.fetched_at, status.monitor_at, len(status.monitor.incidents)), (later, later, 1))
            self.assertTrue(sm.assess(status, config(), status.fetched_at).red)

    def test_an_outage_is_seen_even_when_the_values_never_came(self):
        # 値を読めない間（CloudWatch だけに通信できない・起動してから 1 度も読めていない）も、サイトの停止は赤にする
        from botocore.exceptions import ClientError, ReadTimeoutError

        for error in (ReadTimeoutError(endpoint_url="x"), ClientError({"Error": {"Code": "AccessDenied"}}, "x")):
            cloudwatch, s3 = mock.Mock(), mock.Mock()
            cloudwatch.get_metric_statistics.side_effect = error
            s3.get_object.return_value = {
                "Body": io.BytesIO(b'{"http:top": {"alerting": true, "reason": "HTTP 503"}}'), "LastModified": NOW}
            reader = sm.AwsReader(config(state_bucket="bucket", state_key="state/status.json"))
            with self.subTest(error=type(error).__name__), \
                    mock.patch.object(reader, "_connect", return_value=(cloudwatch, s3)), \
                    self.assertRaises(sm.FetchError) as raised:
                reader.fetch(NOW)
            assessment = sm.assess(raised.exception.status, config(), NOW)
            self.assertEqual(len(assessment.alerts), 1)  # 「値が届いていません」は足さない
            self.assertIn("HTTP 503", assessment.alerts[0])

    def test_both_failing_gives_the_first_reason_and_no_status(self):
        cloudwatch, s3 = mock.Mock(), mock.Mock()
        cloudwatch.get_metric_statistics.side_effect = OSError("切れた")
        s3.get_object.side_effect = KeyError("x")
        reader = sm.AwsReader(config(state_bucket="bucket", state_key="state/status.json"))
        with mock.patch.object(reader, "_connect", return_value=(cloudwatch, s3)), \
                self.assertRaises(sm.FetchError) as raised:
            reader.fetch(NOW)
        self.assertEqual((raised.exception.message, raised.exception.status), ("通信できません", None))

    def test_the_time_of_an_alert_is_when_its_source_was_read(self):
        hours = lambda n: NOW - timedelta(hours=n)
        down = status(incidents=(sm.Incident("http", "top", "HTTP 503", None),))
        for values, state, expected in ((hours(0), hours(6), hours(6)), (hours(6), hours(0), hours(0))):
            s = dataclasses.replace(down, fetched_at=values, monitor_at=state)
            self.assertEqual(sm.assess(s, config(), values).alert_at, expected)
        over = dataclasses.replace(status(values=(92, 61, 47, 3)), monitor_at=hours(6))
        self.assertEqual(sm.assess(over, config(), NOW).alert_at, over.fetched_at)

    def test_a_very_long_reason_is_cut_before_it_is_drawn(self):
        # 3,000 文字の理由で、1 回の描画に 43 秒かかった（2026-12-25）
        state = sm.parse_state({"http:a": {"alerting": True, "reason": "あ" * 3000, "name": None}}, NOW)
        self.assertEqual(len(state.incidents[0].reason), sm.TEXT_LIMIT)
        named = sm.parse_state({"http:a": {"alerting": True, "reason": "x", "name": "あ" * 3000}}, NOW)
        self.assertLessEqual(len(config().display_name(named.incidents[0])), sm.TEXT_LIMIT)
        self.assertNotIn("None", config().display_name(state.incidents[0]))

    def test_unexpected_state_files_do_not_stop_the_resident(self):
        for document in ([], "x", None, 3):
            with self.subTest(document=document), self.assertRaises(ValueError):
                sm.parse_state(document, NOW)
        state = sm.parse_state({"http:a": {"alerting": True, "since": 1e18}, "http:b": {"alerting": True, "since": "x"}}, NOW)
        self.assertEqual([i.since for i in state.incidents], [None, None])

    def test_key_is_read_once_and_again_after_aws_refuses_it(self):
        # 毎分読むと、Mac が重いときに読めず「Keychain に鍵がありません」と出た（2026-12-24）
        from botocore.exceptions import ClientError

        refused = ClientError({"Error": {"Code": "InvalidClientTokenId", "Message": "no"}}, "GetMetricStatistics")
        cloudwatch, s3 = mock.Mock(), mock.Mock()
        cloudwatch.get_metric_statistics.return_value = {"Datapoints": []}
        s3.get_object.return_value = {"Body": mock.Mock(read=lambda: b"{}"), "LastModified": NOW}
        session = mock.Mock()
        session.client.side_effect = lambda name, config: {"cloudwatch": cloudwatch, "s3": s3}[name]
        reader = sm.AwsReader(config(state_bucket="bucket", state_key="state/status.json"))
        with mock.patch.object(sm, "read_credentials", return_value=("AKIAEXAMPLE", "secret")) as read, \
                mock.patch("boto3.session.Session", return_value=session):
            reader.fetch(NOW)
            reader.fetch(NOW)
            self.assertEqual(read.call_count, 1)
            cloudwatch.get_metric_statistics.side_effect = refused
            with self.assertRaises(sm.FetchError):
                reader.fetch(NOW)
            cloudwatch.get_metric_statistics.side_effect = None
            reader.fetch(NOW)
            self.assertEqual(read.call_count, 2)

    def test_errors_are_short_messages(self):
        from botocore.exceptions import ClientError, EndpointConnectionError

        denied = ClientError({"Error": {"Code": "AccessDenied", "Message": "no"}}, "GetObject")
        for error, message in ((denied, "AWS の鍵か権限が合いません"),
                               (EndpointConnectionError(endpoint_url="https://x"), "通信できません")):
            cloudwatch = mock.Mock()
            cloudwatch.get_metric_statistics.side_effect = error
            with self.subTest(message=message), self.assertRaises(sm.FetchError) as raised:
                self.fetch_with(cloudwatch, mock.Mock())
            self.assertEqual(raised.exception.message, message)
            self.assertNotIn("https", raised.exception.detail)  # ログに残す補足に、バケット名を含む URL を入れない


if __name__ == "__main__":
    unittest.main()
