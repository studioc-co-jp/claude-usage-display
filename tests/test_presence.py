import re
import subprocess
import unittest
from unittest import mock

from claude_usage_display import presence


class IdleTest(unittest.TestCase):
    def test_reads_the_same_value_as_ioreg(self):
        # 触っている最中でも通るよう、間に起動した ioreg の値との差だけを見る（値は触ると 0 に戻る）
        before = presence.idle_seconds()
        text = subprocess.run(["/usr/sbin/ioreg", "-c", "IOHIDSystem", "-d", "4"], capture_output=True, text=True,
                              timeout=30, check=True).stdout
        after = presence.idle_seconds()
        counted = int(re.search(r'"HIDIdleTime" = (\d+)', text).group(1)) / 1e9
        self.assertIsNotNone(before)
        self.assertGreaterEqual(before, 0)
        if after >= before:  # 間に触っていなければ、ioreg の値は前後の値の間に入る
            self.assertLessEqual(before, counted)
            self.assertLessEqual(counted, after)

    def test_starts_no_process(self):
        # 5 秒ごとに読むので、コマンドを起動しない（Mac が重いと終わらず、席を離れているのに点灯した。2026-12-24）
        with mock.patch.object(subprocess, "Popen", side_effect=AssertionError("コマンドを起動した")):
            self.assertIsNotNone(presence.idle_seconds())

    def test_gives_up_quietly_when_the_libraries_are_missing(self):
        with mock.patch.object(presence, "_libraries", side_effect=OSError("macOS ではない")):
            self.assertIsNone(presence.idle_seconds())


class PresenceTest(unittest.TestCase):
    def test_away_after_the_given_minutes(self):
        idle = [599.0, 600.0]
        detector = presence.Presence(10, read=lambda: idle.pop(0))
        self.assertEqual([detector.away(), detector.away()], [False, True])

    def test_zero_minutes_never_reads(self):
        detector = presence.Presence(0, read=lambda: self.fail("読まない"))
        self.assertFalse(detector.enabled)
        self.assertFalse(detector.away())

    def test_unreadable_idle_keeps_the_display_on_and_is_logged_once(self):
        detector = presence.Presence(10, read=lambda: None)
        with self.assertLogs(presence.log, "WARNING") as logs:
            self.assertFalse(detector.away())
            self.assertFalse(detector.away())
        self.assertEqual(len(logs.records), 1)


if __name__ == "__main__":
    unittest.main()
