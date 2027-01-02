import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from PIL import Image, ImageChops

from claude_usage_display import agents, gauge
from claude_usage_display.usage import Meter, Snapshot

NOW = datetime(2027, 1, 3, 1, 0, tzinfo=timezone.utc)
LATER = NOW + timedelta(days=4, hours=14)
SIZES = ((1280, 720), (480, 320))


def claude(percent=83):
    return Snapshot((Meter("5時間", None, None), Meter("週次", percent, LATER), Meter("Fable週次", 7, LATER)), NOW)


def codex(percent=62, label="週次"):
    return Snapshot((Meter(label, percent, LATER),), NOW)


def gemini(percent=93):
    return Snapshot((Meter("Gemini 5時間", 11, LATER), Meter("Gemini 週次", percent, LATER)), NOW - timedelta(minutes=9))


def icons():
    return {name: Image.new("RGBA", size, (0, 255, 0, 255)) for name, size in
            (("claude", (100, 80)), ("codex", (80, 80)), ("antigravity", (100, 90)))}


class AgentsTest(unittest.TestCase):
    def drawn(self, *args, **kwargs):
        """描いた文字と左端・右端・字の大きさを集める。"""
        texts, original = [], agents.ImageDraw.ImageDraw.text

        def text(draw, xy, value, *rest, **options):
            box = draw.textbbox(xy, value, font=options["font"], anchor=options.get("anchor"))
            texts.append((value, box))
            return original(draw, xy, value, *rest, **options)

        with mock.patch.object(agents.ImageDraw.ImageDraw, "text", text):
            image = agents.render(*args, **kwargs)
        return image, texts

    def test_shows_the_weekly_windows_in_order(self):
        for size in SIZES:
            with self.subTest(size=size):
                _image, texts = self.drawn(claude(), NOW, size=size, codex=codex(), gemini=gemini(), icons=icons())
                words = [t for t, _box in texts]
                self.assertEqual([w for w in words if w in agents.NAMES], ["Codex", "Claude", "Antigravity"])
                self.assertEqual([w for w in words if w in ("83", "62", "93", "7", "11")], ["62", "83", "93"])
                self.assertNotIn("週次", words)

    def test_the_length_of_the_codex_window_is_shown_only_when_it_is_not_a_week(self):
        _image, texts = self.drawn(claude(), NOW, codex=codex(1, "月間"), gemini=gemini())
        self.assertEqual([t for t, _box in texts if t in ("週次", "月間")], ["月間"])

    def test_every_name_row_stays_inside_its_column(self):
        for size in SIZES:
            for marks in (icons(), {}):
                layout = gauge.layout_for(size)
                _image, texts = self.drawn(claude(), NOW, size=size, codex=codex(1, "月間"), gemini=gemini(), icons=marks)
                names = [box for t, box in texts if t in agents.NAMES]
                (period,) = [box for t, box in texts if t == "月間"]
                self.assertLess(names[0][2], period[0])
                self.assertLessEqual(period[2], gauge.card_box(0, layout)[2])
                for index, name in enumerate(names):
                    left, _top, right, _bottom = gauge.card_box(index, layout)
                    with self.subTest(size=size, icons=bool(marks), index=index):
                        self.assertGreaterEqual(name[0], left)
                        self.assertLessEqual(name[2], right)

    def test_icons_are_left_of_the_names(self):
        for size in SIZES:
            with_icons = agents.render(claude(), NOW, size=size, codex=codex(), gemini=gemini(), icons=icons())
            green = with_icons.split()[1].point(lambda v: 255 if v == 255 else 0)
            _image, texts = self.drawn(claude(), NOW, size=size, codex=codex(), gemini=gemini(), icons=icons())
            names = [box for t, box in texts if t in agents.NAMES]
            layout = gauge.layout_for(size)
            for index, name in enumerate(names):
                left = gauge.card_box(index, layout)[0]
                with self.subTest(size=size, index=index):
                    box = green.crop((round(left), round(name[1]) - 4, int(name[0]), round(name[3]))).getbbox()
                    self.assertIsNotNone(box)
                    self.assertGreater(box[0], 0)

    def test_failures_name_the_service_and_keep_the_values(self):
        cases = ((dict(status="利用枠を更新できません"), "Claude: 利用枠を更新できません"),
                 (dict(codex_status="ログインしていません"), "Codex: ログインしていません"),
                 (dict(gemini_status="Antigravity にログインしていません"), "Antigravity にログインしていません"),
                 (dict(codex_status="応答がありません", gemini_status="利用枠を読めませんでした"), "Codex・Antigravity を取得できません"))
        for failed, expected in cases:
            for size in SIZES:
                with self.subTest(expected=expected, size=size):
                    _image, texts = self.drawn(claude(), NOW, size=size, codex=codex(), gemini=gemini(), **failed)
                    words = [t for t, _box in texts]
                    self.assertIn(expected, words)
                    self.assertNotIn(agents.TITLE, words)
                    self.assertEqual([w for w in words if w in ("83", "62", "93")], ["62", "83", "93"])

    def test_nothing_fetched_yet(self):
        for size in SIZES:
            image, texts = self.drawn(None, NOW, size=size)
            self.assertEqual(image.size, size)
            self.assertEqual([t for t, _box in texts if t in agents.NAMES], list(agents.NAMES))
            self.assertEqual([t for t, _box in texts].count("--"), 6)  # 数字とリセット

    def test_colors_follow_the_percentage(self):
        calm = agents.render(claude(10), NOW, codex=codex(10), gemini=gemini(10))
        hot = agents.render(claude(95), NOW, codex=codex(10), gemini=gemini(10))
        box = ImageChops.difference(calm, hot).getbbox()
        self.assertGreater(box[0], 1280 / 3 - 10)  # 変わるのは Claude の列（中央）だけ
        self.assertLess(box[2], 1280 * 2 / 3 + 10)


if __name__ == "__main__":
    unittest.main()
