import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from PIL import Image, ImageDraw

from claude_usage_display.render import (
    ACCENT,
    CRITICAL,
    HEIGHT,
    MARGIN_X,
    MIN_FONT_SIZE,
    SMALL_WEIGHT,
    STATUS_GAP,
    SURFACE,
    WARNING,
    WIDTH,
    as_of,
    current,
    fit_font,
    font,
    format_reset,
    render,
    severity_color,
)
from claude_usage_display.usage import Meter, Snapshot

NOW = datetime(2026, 10, 5, 6, 24, tzinfo=timezone.utc)  # JST 15:24


class FormatResetTest(unittest.TestCase):
    def test_same_day_shows_time_and_remaining(self):
        self.assertEqual(format_reset(NOW + timedelta(hours=1, minutes=5), NOW), "リセット 16:29（あと1時間05分）")

    def test_under_an_hour(self):
        self.assertEqual(format_reset(NOW + timedelta(minutes=7), NOW), "リセット 15:31（あと7分）")

    def test_next_day_shows_date_even_within_24_hours(self):
        self.assertEqual(format_reset(NOW + timedelta(hours=10), NOW), "リセット 10/6(火) 01:24（あと10時間00分）")

    def test_days_ahead(self):
        resets = datetime(2026, 10, 12, 0, 59, 59, 962143, tzinfo=timezone.utc)  # API の 10:00 のリセット（1 秒未満早く返る）
        self.assertEqual(format_reset(resets, NOW), "リセット 10/12(月) 10:00（あと6日18時間）")

    def test_past_and_missing(self):
        self.assertEqual(format_reset(NOW - timedelta(minutes=1), NOW), "リセット済み（次の取得で更新）")
        self.assertEqual(format_reset(None, NOW), "リセット時刻なし")


class AsOfTest(unittest.TestCase):
    def test_the_date_is_added_only_when_it_is_not_today(self):
        # 3 日前の値も「15:22 時点」と出て、古さが分からなかった（2026-12-25）
        at = datetime(2026, 12, 31, 6, 22, tzinfo=timezone.utc)  # 日本時間 12/31 15:22
        for hours, expected in ((8, "15:22 時点"), (9, "12/31 15:22 時点"), (72, "12/31 15:22 時点")):  # 9 時間後は年明け
            self.assertEqual(as_of(at, at + timedelta(hours=hours)), expected)


    def test_the_bar_screen_shows_the_date_of_old_values(self):
        shown = []
        with mock.patch.object(ImageDraw.ImageDraw, "text", lambda self, xy, text, **kwargs: shown.append(text)):
            render(Snapshot((Meter("週次", 3, NOW),), NOW - timedelta(days=3)), NOW, "通信できません")
        self.assertTrue([text for text in shown if as_of(NOW - timedelta(days=3), NOW) in text], shown)


class CurrentTest(unittest.TestCase):
    def test_a_percentage_is_dropped_once_its_limit_was_reset(self):
        # 取得に失敗したままリセットを過ぎると、「93%」の赤と「リセット済み」が並んだ（2026-12-25）
        snapshot = Snapshot((Meter("5時間", 93, NOW), Meter("週次", 41, NOW + timedelta(minutes=1)), Meter("Fable週次", 7, None)),
                            NOW - timedelta(hours=2))
        self.assertEqual([m.percent for m in current(snapshot, NOW).meters], [None, 41, 7])
        self.assertEqual([m.resets_at for m in current(snapshot, NOW).meters], [m.resets_at for m in snapshot.meters])
        self.assertEqual(current(snapshot, NOW - timedelta(minutes=1)), snapshot)
        self.assertIsNone(current(None, NOW))


class SeverityTest(unittest.TestCase):
    def test_thresholds(self):
        self.assertEqual(severity_color(79.4), ACCENT)
        self.assertEqual(severity_color(80), WARNING)
        self.assertEqual(severity_color(90), CRITICAL)


class RenderTest(unittest.TestCase):
    def test_size_and_mode(self):
        snapshot = Snapshot((Meter("5時間", 26, NOW), Meter("週次", 3, NOW), Meter("Fable週次", 0, NOW)), NOW)
        image = render(snapshot, NOW)
        self.assertEqual((image.size, image.mode), ((WIDTH, HEIGHT), "RGB"))

    def test_renders_without_snapshot_and_with_error(self):
        image = render(None, NOW, "通信できません")
        self.assertEqual(image.size, (WIDTH, HEIGHT))

    def test_over_100_percent_does_not_overflow(self):
        snapshot = Snapshot((Meter("5時間", 140, NOW), Meter("週次", -5, NOW), Meter("Fable週次", None, None)), NOW)
        render(snapshot, NOW)

    def test_status_line_stays_inside_and_apart_from_time(self):
        snapshot = Snapshot((Meter("5時間", 26, NOW), Meter("週次", 3, NOW), Meter("Fable週次", 0, NOW)), NOW)
        time_left = WIDTH - MARGIN_X - font(14, 3).getlength("15:24 時点")
        for status in ("ログイン切れ（Claude Code を起動すると戻ります）",  # いちばん長い実際の文言
                       "ログイン切れ（Claude Code を起動すると戻ります）。再試行中"):  # 縮めて収める長さ
            with self.subTest(status=status):
                image = render(snapshot, NOW, status)
                inked = {x for x in range(WIDTH) for y in range(HEIGHT - 26, HEIGHT)
                         if image.getpixel((x, y)) != SURFACE}
                self.assertFalse({x for x in inked if x > WIDTH - MARGIN_X + 1}, "右の余白にはみ出している")
                gap = range(round(time_left - STATUS_GAP) + 2, round(time_left) - 2)
                self.assertFalse(inked & set(gap), "理由と時刻が重なっている")

    def test_fit_font_shrinks_only_when_needed(self):
        self.assertEqual(fit_font("短い", 448, 14).size, 14)
        long_text = "長" * 40
        fitted = fit_font(long_text, 448, 14)
        self.assertLess(fitted.size, 14)
        self.assertLessEqual(fitted.getlength(long_text), 448)

    def test_small_weight_keeps_crossbar_of_four(self):
        """W3 の 12・13 ピクセルでは「4」の横棒が消え、濃い画素の続く幅が字幅の 0.33〜0.44 になる。"""
        if not str(getattr(font(14, SMALL_WEIGHT), "path", "")).endswith(".ttc"):
            self.skipTest("ヒラギノ角ゴシックが無い")
        for size in range(MIN_FONT_SIZE, 14):
            image = Image.new("L", (size * 2, size * 2), 0)
            ImageDraw.Draw(image).text((size // 2, size // 2), "4", font=font(size, SMALL_WEIGHT), fill=255)
            left, top, right, bottom = image.getbbox()
            longest = 0
            for y in range(top, bottom):
                run = 0
                for x in range(left, right):
                    run = run + 1 if image.getpixel((x, y)) >= 128 else 0
                    longest = max(longest, run)
            with self.subTest(size=size):
                self.assertGreaterEqual(longest / (right - left), 0.7)


if __name__ == "__main__":
    unittest.main()
