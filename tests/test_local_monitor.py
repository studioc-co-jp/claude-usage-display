import ctypes
import os
import plistlib
import re
import subprocess
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from claude_usage_display import local_monitor as lm

NOW = datetime(2026, 10, 15, 9, 0, tzinfo=timezone.utc)  # JST 18:00
GIB = 2 ** 30


def sample(**overrides):
    values = dict(cpu=29.3, performance=13.2, efficiency=40.4, memory=44, memory_total=32 * GIB, pressure=1, swap=0,
                  disk=(494_384_795_648, 167_220_789_603), ssd=(4_000_109_887_488, 2_392_104_269_419), thermal=0,
                  smart="Verified", last_backup=datetime(2026, 10, 14, 23, 33, tzinfo=timezone.utc))  # JST 8:33
    values.update(overrides)
    return lm.Sample(**values)


class TextTest(unittest.TestCase):
    def test_capacity_has_no_spaces_around_the_slash(self):
        # 空白を入れると、左の列の「327 / 494 GB」が区切り線を越える（2026-10-15）
        self.assertEqual(lm.capacity_text(494_384_795_648, 167_220_789_603), "327/494 GB")
        self.assertEqual(lm.capacity_text(4_000_109_887_488, 2_392_104_269_419), "1.6/4.0 TB")

    def test_backup_line(self):
        today = datetime(2026, 10, 14, 23, 33, tzinfo=timezone.utc)      # JST 10/15 8:33
        yesterday = datetime(2026, 10, 14, 0, 19, tzinfo=timezone.utc)   # JST 10/14 9:19（32 時間 41 分前）
        stale = datetime(2026, 10, 12, 23, 33, tzinfo=timezone.utc)      # JST 10/13 8:33（2 日前）
        cases = ((today, False, None, ("バックアップ 8:33", None)),
                 (yesterday, False, None, ("バックアップ 10/14 9:19", None)),
                 (stale, False, None, (None, "バックアップ 10/13（2 日前）")),
                 (stale, True, 0.42, ("バックアップ中 42%", None)),
                 (stale, True, None, ("バックアップ中", None)),
                 (None, False, None, (None, "バックアップの時刻を読めません")))
        self.assertEqual(lm.backup_line(None, False, None, NOW, locked=True), (None, "バックアップ先がロックされています"))
        both = (("backup", True), ("backup2", False))
        self.assertEqual(lm.build(sample(last_backup=None, backup_missing=both), NOW).warnings,
                         ("バックアップ先がロックされています",))
        # 片方が使えていても、もう片方が使えなければ名前つきで出す（2026-12-24）
        self.assertEqual(lm.build(sample(backup_missing=(("backup2", True),)), NOW).warnings, ("backup2 がロックされています",))
        self.assertEqual(lm.build(sample(backup_missing=(("backup2", False),), backup_running=True), NOW).warnings,
                         ("backup2 がつながっていません",))
        for last, running, percent, expected in cases:
            with self.subTest(last=last, running=running):
                self.assertEqual(lm.backup_line(last, running, percent, NOW), expected)


class BuildTest(unittest.TestCase):
    def test_four_rings_with_amounts(self):
        reading = lm.build(sample(), NOW)
        metrics = reading.status.metrics
        self.assertEqual([m.spec.label for m in metrics], ["CPU", "メモリ", "ディスク", "SSD"])
        self.assertEqual([m.spec.threshold for m in metrics], [80, 90, 90, 90])
        self.assertEqual([m.detail for m in metrics],
                         [("性能 13%", "効率 40%"), ("14.1/32 GB", "Swap 0.0 GB"), ("327/494 GB",), ("1.6/4.0 TB",)])
        self.assertAlmostEqual(metrics[2].value, 66.18, places=2)
        self.assertIsNone(reading.status.monitor)
        self.assertEqual((reading.note, reading.warnings), ("バックアップ 8:33", ()))

    def test_memory_color_is_the_worse_of_the_percentage_and_the_pressure_level(self):
        # 段階だけで決めていたので、80% でも青だった（2026-12-25）。79.5 は画面に「80」と出る
        for memory, pressure, tint in (
                (30, 1, "normal"), (30, 2, "warning"), (30, 4, "critical"), (30, 8, "critical"), (79.4, 1, "normal"),
                (79.6, 1, "warning"), (89.4, 1, "warning"), (89.6, 1, "critical"), (92, 2, "critical"), (82, 4, "critical")):
            with self.subTest(memory=memory, pressure=pressure):
                self.assertEqual(lm.build(sample(memory=memory, pressure=pressure), NOW).status.metrics[1].tint, tint)
        self.assertIsNone(lm.build(sample(), NOW).status.metrics[0].tint)  # CPU はしきい値で決める

    def test_missing_volumes_and_cpu_kinds(self):
        reading = lm.build(sample(disk=None, ssd=None, performance=None, efficiency=None), NOW)
        cpu, _, disk, ssd = reading.status.metrics
        self.assertEqual(cpu.detail, ())
        self.assertEqual((disk.value, disk.detail), (None, ("読めません",)))
        self.assertEqual((ssd.value, ssd.detail), (None, ("未接続",)))

    def test_warnings_in_order(self):
        reading = lm.build(sample(pressure=4, swap=round(4.2 * GIB), thermal=2, smart="Failing",
                                  last_backup=datetime(2026, 10, 12, 23, 33, tzinfo=timezone.utc)), NOW)
        self.assertEqual(reading.warnings, ("メモリ危険　スワップ 4.2 GB", "熱で性能を制限しています",
                                            "内蔵 SSD の SMART: Failing", "バックアップ 10/13（2 日前）"))
        self.assertIsNone(reading.note)
        self.assertEqual(lm.build(sample(pressure=2, swap=0, swap_busy_seconds=lm.SWAP_SUSTAINED), NOW).warnings,
                         ("メモリ逼迫　スワップ 0.0 GB",))
        self.assertEqual(lm.build(sample(thermal=1), NOW).warnings, ())  # Moderate はまだ出さない
        self.assertEqual(lm.build(sample(smart=None, thermal=None), NOW).warnings, ())  # 読めないときは出さない

    def test_memory_alert_needs_danger_or_swap_activity(self):
        """段階 2 は日常的に出るので、スワップの読み書きが 5 分続いたときだけ見出しに出す（段階 4 はすぐに出す）。"""
        cases = ((1, 600, False), (2, 0, False), (2, 299, False), (2, 300, True), (2, 600, True), (4, 0, True))
        for pressure, busy, shown in cases:
            with self.subTest(pressure=pressure, busy=busy):
                warnings = lm.build(sample(pressure=pressure, swap_busy_seconds=busy), NOW).warnings
                self.assertEqual(bool(warnings), shown)
        # 注意が出なくても、リングは段階どおりに黄色にする
        self.assertEqual(lm.build(sample(pressure=2), NOW).status.metrics[1].tint, "warning")

    def test_swap_rate(self):
        self.assertIsNone(lm.swap_rate(None, 10.0, 100, 16384))
        self.assertIsNone(lm.swap_rate((10.0, 100), 10.0, 100, 16384))  # 間が空かない
        self.assertIsNone(lm.swap_rate((10.0, 100), 20.0, 50, 16384))   # 再起動などでカウンターが戻った
        self.assertEqual(lm.swap_rate((10.0, 100), 20.0, 100, 16384), 0.0)
        self.assertEqual(lm.swap_rate((10.0, 100), 70.0, 164, 16384), 64 * 16384 / 60)

    def test_swap_must_stay_busy_from_one_reading_to_the_next(self):
        busy = lm.SWAP_ACTIVE
        since = None
        history = []
        # 1 分ごとの取得。4 分続いて途切れ、その後 5 分続く
        readings = [(2, busy)] * 4 + [(2, busy - 1)] + [(2, busy)] * 2 + [(4, busy)] + [(2, busy * 9)] * 2
        for minute, (pressure, rate) in enumerate(readings, start=1):
            since = lm.busy_since(since, (minute - 1) * 60.0, pressure, rate)
            history.append(0 if since is None else minute * 60 - since)
        self.assertEqual(history, [60, 120, 180, 240, 0, 60, 120, 180, 240, 300])
        self.assertIsNone(lm.busy_since(60.0, 120.0, 1, busy))     # 段階 1 に戻った
        self.assertIsNone(lm.busy_since(60.0, 120.0, 2, None))     # 速さが読めない
        self.assertIsNone(lm.busy_since(None, None, 2, busy))      # 前回が無い

    def test_demo_samples(self):
        self.assertEqual(lm.build(lm.demo_sample("normal", NOW), NOW).warnings, ())
        warning = lm.build(lm.demo_sample("warning", NOW), NOW)
        self.assertEqual(warning.warnings, ("メモリ逼迫　スワップ 4.2 GB",))
        self.assertEqual(warning.status.metrics[1].tint, "warning")


class CpuTest(unittest.TestCase):
    def test_usage_is_split_by_core_kind(self):
        before = [(0, 0, 0, 0)] * 4
        # E の 2 つは 50%、P の 2 つは 100% と 0%
        after = [(30, 20, 50, 0), (40, 10, 50, 0), (90, 10, 0, 0), (0, 0, 100, 0)]
        self.assertEqual(lm.cpu_usage(before, after, ["E", "E", "P", "P"]), (50.0, 50.0, 50.0))
        after = [(30, 20, 50, 0), (40, 10, 50, 0), (90, 10, 0, 0), (90, 10, 0, 0)]
        self.assertEqual(lm.cpu_usage(before, after, ["E", "E", "P", "P"]), (75.0, 100.0, 50.0))
        self.assertEqual(lm.cpu_usage(before, after, None), (75.0, None, None))
        self.assertEqual(lm.cpu_usage(before, after, ["E", "P"]), (75.0, None, None))  # 数が合わなければ分けない

    def test_counter_wraparound(self):
        before = [(2 ** 32 - 10, 0, 2 ** 32 - 10, 0)]
        after = [(10, 0, 10, 0)]
        self.assertEqual(lm.cpu_usage(before, after, None), (50.0, None, None))

    def test_reads_this_mac(self):
        reader_host = lm._libc.mach_host_self()
        ticks = lm.cpu_ticks(reader_host)
        self.assertGreater(len(ticks), 0)
        self.assertTrue(all(len(t) == 4 for t in ticks))
        # 起動後の累計なので、vm_stat の Swapins と Swapouts の合計をはさむ。再起動の直後は 0 のこともある
        # （2026-10-27、macOS 27.2 への更新の後。0 より大きいと決めつけていたため落ちた）
        first = lm.swap_pages(lm.vm_statistics(reader_host))
        vm_stat = subprocess.run(["vm_stat"], capture_output=True, text=True, check=True).stdout
        counted = sum(int(m) for m in re.findall(r"^Swap(?:ins|outs):\s+(\d+)\.", vm_stat, re.MULTILINE))
        # macOS は、続けて読むと最長で約 1 秒前の値を返す（2026-12-25 に実測。Mac が重いときに 1 度落ちた）
        end = time.monotonic() + 5
        while (second := lm.swap_pages(lm.vm_statistics(reader_host))) < counted and time.monotonic() < end:
            time.sleep(0.2)
        self.assertLessEqual(first, counted)
        self.assertLessEqual(counted, second)

    def test_used_memory_matches_vm_stat(self):
        # 100 - kern.memorystatus_level は、アプリのメモリを除くので、74% のときに 48% と出ていた（2026-12-25）
        stats = lm._VmStatistics64(internal_page_count=800, purgeable_count=10, wire_count=200, compressor_page_count=600,
                                   external_page_count=300, free_count=50, active_count=500, inactive_count=590)
        self.assertEqual(lm.used_pages(stats), 1590)
        # この Mac の値。読む間にも動くので、いちばん近い回で比べる（総ページ数の 2% 以内）
        host, total = lm._libc.mach_host_self(), lm.sysctl("hw.memsize", ctypes.c_uint64).value
        gaps = []
        for _ in range(5):
            text = subprocess.run(["vm_stat"], capture_output=True, text=True, check=True).stdout
            page = int(re.search(r"page size of (\d+)", text)[1])
            count = lambda name: int(re.search(rf"^{name}:\s+(\d+)", text, re.M)[1])  # noqa: E731
            expected = (count("Anonymous pages") - count("Pages purgeable") + count("Pages wired down")
                        + count("Pages occupied by compressor"))
            gaps.append(abs(lm.used_pages(lm.vm_statistics(host)) - expected) * page / total)
            if min(gaps) < 0.02:
                break
            time.sleep(0.5)
        self.assertLess(min(gaps), 0.02)

    def test_the_sample_uses_the_used_memory(self):
        stats = lm._VmStatistics64(internal_page_count=2 ** 20)
        with mock.patch.object(lm, "vm_statistics", return_value=stats), \
                mock.patch.object(lm.LocalReader, "_backup"), mock.patch.object(lm, "_run", return_value=None):
            reader = lm.LocalReader()
            sample = reader.sample()
        page = lm.sysctl("hw.pagesize", ctypes.c_uint64).value
        self.assertAlmostEqual(sample.memory, 100 * 2 ** 20 * page / reader.memory_total)


class ParseTest(unittest.TestCase):
    def test_cpu_kinds(self):
        text = "\n".join(f'  +-o cpu{i}@{i}  <class IOPlatformDevice>\n  |     "cluster-type" = <"{k}">'
                         for i, k in enumerate("EEEEEEPPPP"))
        self.assertEqual(lm.parse_cpu_kinds(text), list("EEEEEEPPPP"))
        self.assertIsNone(lm.parse_cpu_kinds(""))
        self.assertIsNone(lm.parse_cpu_kinds('  +-o cpu1@1\n  "cluster-type" = <"E">'))  # cpu0 が無い

    def test_backup_destination_and_snapshots(self):
        info = {"Destinations": [{"Name": "backup", "Kind": "Local", "MountPoint": "/Volumes/backup"},
                                 {"Name": "backup2", "Kind": "Local"},  # 外れているとき
                                 {"Name": "nas", "Kind": "Network", "URL": "smb://nas.example.com/tm"}]}
        self.assertEqual(lm.parse_destinations(plistlib.dumps(info)), [("backup", "/Volumes/backup"), ("backup2", None)])
        self.assertEqual(lm.parse_destinations(b""), [])  # コマンドが失敗したとき
        # 2026-10-16 に launchd から実行した diskutil apfs listSnapshots の形
        snapshots = ("|   Name:        com.apple.TimeMachine.2026-10-14-091707.backup\n"
                     "|   Name:        com.apple.TimeMachine.2026-10-15-083315.backup\n"
                     "    Name:        com.apple.TimeMachine.2026-10-16-062646.backup\n")
        self.assertEqual(lm.parse_backup_snapshots(snapshots), datetime(2026, 10, 16, 6, 26, 46).astimezone(timezone.utc))
        self.assertIsNone(lm.parse_backup_snapshots("No snapshots for disk5s1\n"))

    def test_one_destination_that_stopped_being_backed_up(self):
        # 2 台ともつながっていても、片方だけ失敗し続けることがある（2026-12-25）
        def warnings(hours, **k):
            return lm.build(sample(last_backup=NOW - timedelta(hours=2), backup_times=(
                ("backup", NOW - timedelta(hours=2)), ("backup2", NOW - timedelta(hours=hours))), **k), NOW).warnings

        self.assertEqual(warnings(52), ())  # 正常なときの最長
        self.assertEqual(warnings(72), ())
        self.assertEqual(warnings(73), ("backup2 のバックアップが 3 日ありません",))
        self.assertEqual(warnings(200, backup_running=True), ("backup2 のバックアップが 8 日ありません",))
        old = NOW - timedelta(days=5)
        both = lm.build(sample(last_backup=old, backup_times=(("backup", old), ("backup2", old))), NOW).warnings
        self.assertEqual(len(both), 1)  # 2 台とも古いときは、まとめて 1 つ

    def test_a_destination_never_backed_up_is_counted_from_when_it_was_first_seen(self):
        # スナップショットが 1 つも無い先は、3 日を過ぎても注意が出なかった（2026-12-25）
        reader = object.__new__(lm.LocalReader)
        reader.last_backup, reader.backup_missing, reader.backup_times, reader.backup_known = None, (), {}, {}
        reader.backup_read_at, reader.backup_running = float("-inf"), False
        with mock.patch.object(lm, "parse_destinations", return_value=[("backup", "/a"), ("backup2", "/b")]), \
                mock.patch.object(lm, "_run", return_value=""), \
                mock.patch.object(lm, "backup_times", return_value={"backup": NOW}):
            reader._backup(False)
            first = reader.backup_times["backup2"]
            reader.backup_read_at = float("-inf")
            reader._backup(False)
        self.assertEqual((reader.last_backup, reader.backup_times), (NOW, {"backup": NOW, "backup2": first}))
        later = first + timedelta(days=4)
        reading = lm.build(sample(last_backup=later, backup_times=(("backup", later), ("backup2", first))), later)
        self.assertEqual(reading.warnings, ("backup2 のバックアップが 4 日ありません",))

    def test_one_failed_read_does_not_change_the_backup_times(self):
        # 1 度の時間切れで、古い方の時刻に下がるか、「時刻を読めません」が出ていた（2026-12-25）
        reader = object.__new__(lm.LocalReader)
        reader.last_backup, reader.backup_missing, reader.backup_times, reader.backup_known = None, (), {}, {}
        reader.backup_running = False
        old, new = NOW - timedelta(days=2), NOW
        reads = ({"backup": new, "backup2": old}, {"backup2": old}, {})
        for listed, read in (("x", reads[0]), ("x", reads[1]), ("x", reads[2]), (None, reads[2])):
            reader.backup_read_at = float("-inf")
            with self.subTest(listed=listed, read=list(read)), \
                    mock.patch.object(lm, "parse_destinations", return_value=[("backup", "/a"), ("backup2", "/b")]), \
                    mock.patch.object(lm, "_run", return_value=listed), \
                    mock.patch.object(lm, "backup_times", return_value=read):
                reader._backup(False)
                self.assertEqual((reader.last_backup, reader.backup_times), (new, {"backup": new, "backup2": old}))
        with mock.patch.object(lm, "_run", return_value=""), mock.patch.object(lm, "recorded_backup", return_value=None), \
                mock.patch.object(lm, "parse_destinations", return_value=[("backup", None)]):
            reader._backup(False)
        self.assertIsNone(reader.last_backup)  # 外したディスクの時刻は使わない

    def test_times_are_read_for_each_destination(self):
        names = {"/Volumes/backup": "com.apple.TimeMachine.2026-12-25-053007.backup", "/Volumes/backup2": ""}
        with mock.patch.object(lm, "_run", side_effect=lambda c, timeout=10: names[c[-1]]):
            times = lm.backup_times({"backup": "/Volumes/backup", "backup2": "/Volumes/backup2"})
        self.assertEqual(list(times), ["backup"])

    def test_locked_backup_volume(self):
        volumes = [{"Name": "Data", "Locked": True, "Roles": ["Data"]}, {"Name": "SSD", "Locked": True, "Roles": []},
                   {"Name": "backup", "Locked": False, "Roles": ["Backup"]},
                   {"Name": "backup2", "Locked": True, "Roles": ["Backup"]}]
        self.assertEqual(lm.parse_locked_volumes(plistlib.dumps({"Containers": [{"Volumes": volumes}]})), {"backup2"})
        self.assertEqual(lm.parse_locked_volumes(b""), set())  # コマンドが失敗したとき

    def test_a_plist_cut_off_midway_is_unreadable_not_a_crash(self):
        # 途中で切れた XML は InvalidFileException ではなく ExpatError になる（2026-12-25）
        cut = plistlib.dumps({"Destinations": [{"Name": "backup"}], "Running": True})[:-40]
        self.assertEqual(lm.parse_destinations(cut), [])
        self.assertEqual(lm.parse_locked_volumes(cut), set())
        with mock.patch.object(lm, "_run", return_value=cut.decode()):
            self.assertEqual(lm.backup_progress(), (False, None))

    def test_volumes(self):
        total, free = lm.volume("/")
        self.assertGreater(total, free)
        self.assertGreater(free, 0)
        # 自動で空く分（purgeable）は「使用中」に数えない = 実際の空きより少なくならない（docs/handover.md §4-39）
        stat = os.statvfs("/")
        self.assertGreater(free / 1e9, stat.f_bavail * stat.f_frsize / 1e9 - 2)
        self.assertIsNone(lm.volume("/Volumes/claude-usage-display-no-such-volume"))

    def test_a_volume_that_answers_zero_uses_the_plain_free_space(self):
        # Time Machine のバックアップ先は、空きが 5.2 TB あっても 0 が返り、100% の赤になる（2026-12-25）
        def answer(number, _, out):
            ctypes.cast(out, ctypes.POINTER(ctypes.c_int64))[0] = next(values)

        values, cf = iter((8000, 0)), mock.MagicMock()
        cf.CFNumberGetValue.side_effect = answer
        cf.CFURLCopyResourcePropertyForKey.side_effect = lambda url, key, out, error: bool(
            ctypes.cast(out, ctypes.POINTER(ctypes.c_void_p)).__setitem__(0, 1)) or True
        with mock.patch.object(lm.ctypes, "CDLL", return_value=cf), \
                mock.patch.object(lm.ctypes.c_void_p, "in_dll", create=True, return_value=ctypes.c_void_p()), \
                mock.patch.object(lm.os, "statvfs", return_value=mock.Mock(f_bavail=13, f_frsize=400)):
            self.assertEqual(lm.volume("/"), (8000, 5200))


def destinations(*mounted, missing=()):
    found = [{"Name": n, "Kind": "Local", "MountPoint": f"/Volumes/{n}"} for n in mounted]
    return plistlib.dumps({"Destinations": found + [{"Name": n, "Kind": "Local"} for n in missing]}).decode()


def volumes(**locked):
    return plistlib.dumps({"Containers": [{"Volumes": [{"Name": n, "Locked": v, "Roles": ["Backup"]}
                                                       for n, v in locked.items()]}]}).decode()


class BackupReadingTest(unittest.TestCase):
    """バックアップ先と最後の時刻は、5 分ごとと、バックアップが終わったときだけ読む（2026-12-24）。"""

    def setUp(self):
        self.reader = lm.LocalReader.__new__(lm.LocalReader)
        self.reader.last_backup, self.reader.backup_missing = None, ()
        self.reader.backup_times, self.reader.backup_known = {}, {}
        self.reader.backup_read_at, self.reader.backup_running = float("-inf"), False

    def read_at(self, clock, running, last=NOW, info=destinations("backup", "backup2"), listing=None, unread=()):
        """（時刻を読んだ回数, 起動したコマンドの数）。"""
        times = lambda mounts: {} if last is None else {name: last for name in mounts if name not in unread}  # noqa: E731
        with mock.patch.object(lm, "backup_times", side_effect=times) as read, \
                mock.patch.object(lm, "recorded_backup", return_value=None), \
                mock.patch.object(lm, "_run", side_effect=lambda c, timeout=10: info if "tmutil" in c[0] else listing) as run, \
                mock.patch.object(lm.time, "monotonic", return_value=clock):
            self.reader._backup(running)
        if read.called:
            self.mounts = list(read.call_args.args[0].values())
        return read.call_count, run.call_count

    def test_interval_and_the_end_of_a_backup(self):
        steps = ((0.0, False, (1, 1)), (60.0, False, (0, 0)), (299.0, False, (0, 0)), (300.0, False, (1, 1)),
                 (360.0, True, (0, 0)), (900.0, True, (0, 1)), (960.0, False, (1, 1)), (1020.0, False, (0, 0)))
        for clock, running, expected in steps:
            with self.subTest(clock=clock):
                self.assertEqual(self.read_at(clock, running), expected)

    def test_a_destination_not_read_at_the_start_is_read_again_once(self):
        # 起動の直後に新しい方の時刻だけを読めないと、古い方の「2 日前」が 5 分間出ていた（2026-12-25）
        old = NOW - timedelta(days=2)
        self.assertEqual(self.read_at(0.0, False, last=old, unread=("backup2",)), (1, 1))
        self.assertEqual(self.reader.last_backup, old)
        self.assertEqual(self.read_at(60.0, False), (1, 1))
        self.assertEqual(self.reader.last_backup, NOW)

    def test_a_destination_that_can_not_be_read_is_not_read_every_minute(self):
        steps = ((0.0, (1, 1)), (60.0, (1, 1)), (120.0, (0, 0)), (359.0, (0, 0)), (360.0, (1, 1)), (420.0, (0, 0)))
        for clock, expected in steps:
            with self.subTest(clock=clock):
                self.assertEqual(self.read_at(clock, False, unread=("backup2",)), expected)

    def test_a_failed_list_of_destinations_is_read_again_at_the_next_fetch(self):
        self.read_at(0.0, False)
        self.assertEqual(self.read_at(300.0, False, info=None), (0, 1))
        self.assertEqual(self.read_at(360.0, False), (1, 1))

    def test_one_of_two_destinations_is_missing(self):
        self.read_at(0.0, False)
        info = destinations("backup", missing=["backup2"])
        self.assertEqual(self.read_at(300.0, False, info=info, listing=volumes(backup=False, backup2=True)), (1, 2))
        self.assertEqual((self.reader.backup_missing, self.mounts), ((("backup2", True),), ["/Volumes/backup"]))
        self.assertEqual(self.read_at(360.0, True, info=info, listing=volumes(backup=False)), (0, 2))  # 毎回確かめる
        self.assertEqual(self.reader.backup_missing, (("backup2", False),))
        self.assertEqual(self.read_at(420.0, False), (1, 1))
        self.assertEqual(self.reader.backup_missing, ())  # つなぎ直した

    def test_all_destinations_are_missing(self):
        info = destinations(missing=["backup", "backup2"])
        self.read_at(0.0, False, last=None, info=info, listing=volumes(backup=True, backup2=True))
        self.assertEqual(self.reader.backup_missing, (("backup", True), ("backup2", True)))
        self.assertEqual(self.read_at(60.0, False), (1, 1))
        self.assertEqual((self.reader.last_backup, self.reader.backup_missing), (NOW, ()))


if __name__ == "__main__":
    unittest.main()
