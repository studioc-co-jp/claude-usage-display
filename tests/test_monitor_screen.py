import itertools
import tempfile
import unittest
from dataclasses import replace
from unittest import mock
from datetime import timedelta
from pathlib import Path

from PIL import Image, ImageDraw

from claude_usage_display import monitor_screen as ms
from claude_usage_display import server_monitor as sm
from claude_usage_display.gauge import BACKGROUND, ICON_GAP, ICON_SIZE, ORANGE, RED, SECONDARY, load_icons
from claude_usage_display.render import SMALL_WEIGHT, as_of, font
from tests.test_server_monitor import NOW, config, status


def near(pixel, color, tolerance=12):
    return all(abs(a - b) <= tolerance for a, b in zip(pixel, color))


def right_ring_left():
    """横置きの右の列のリングの左端（3.5 インチ）。"""
    return ms.LANDSCAPE.cells[1][0] + ms.LANDSCAPE.ring[0] - ms.LANDSCAPE.ring[2]


COUNTERS = (sm.CounterSpec("5xx エラー", "Example/Application", "Http5xx", 5),
            sm.CounterSpec("PHP エラー", "Example/Application", "PhpFatalError", 1))


def status_with_counters(hourly_5xx=(0,) * 24, alarmed_5xx=(False,) * 24, latest_5xx=0):
    """件数の見本（5xx だけ値を変えられる。PHP は 0 件）を付けた状態。"""
    base = status(cfg=config(counters=COUNTERS))
    return sm.ServerStatus(base.metrics, base.monitor, base.fetched_at, (
        sm.CounterValue(COUNTERS[0], tuple(map(float, hourly_5xx)), tuple(alarmed_5xx), float(latest_5xx)),
        sm.CounterValue(COUNTERS[1], (0.0,) * 24, (False,) * 24, 0.0)))


class MonitorScreenTest(unittest.TestCase):
    def render(self, st, error=None):
        cfg = config()
        return ms.render(st, sm.assess(st, cfg, NOW) if st else None, cfg, error)

    def test_normal_is_black(self):
        image = self.render(status())
        self.assertEqual(image.size, (480, 320))
        self.assertEqual(image.getpixel((2, 300)), BACKGROUND)

    def test_alert_turns_the_whole_screen_red_and_the_alerting_ring_white(self):
        image = self.render(status(values=(92, 61, 47, 3)))
        self.assertEqual(image.getpixel((2, 300)), RED)
        # CPU（左上）のリングの 3 時の位置は白、メモリ（右上）は薄い色
        cx, cy, radius, width = ms.LANDSCAPE.ring
        self.assertTrue(near(image.getpixel((round(20 + cx + radius - width / 2), 44 + cy)), (255, 255, 255)))
        self.assertFalse(near(image.getpixel((round(250 + cx + radius - width / 2), 44 + cy)), (255, 255, 255)))

    def test_landscape_puts_the_number_inside_the_ring(self):
        # 2026-10-15 に、数字をリングの右からリングの中へ移した。リングの内側に数字の白があり、右には無い
        image = self.render(status(values=(11, 61, 47, 3)))
        cx, cy, radius, width = ms.LANDSCAPE.ring
        inside = [image.getpixel((20 + x, 44 + y)) for x in range(round(cx - 20), round(cx + 20))
                  for y in range(round(cy - 15), round(cy + 15))]
        self.assertTrue(any(near(p, (255, 255, 255), 40) for p in inside))
        label_x, label_y, _, _ = ms.LANDSCAPE.label
        _, threshold_y, _, threshold_size = ms.LANDSCAPE.threshold
        right = [image.getpixel((20 + x, 44 + y)) for x in range(label_x, 220)
                 for y in range(round(label_y + 2), round(threshold_y - threshold_size))]
        self.assertTrue(all(p == BACKGROUND for p in right))

    def test_landscape_stamp_stays_right_of_the_pill(self):
        # 2026-10-15 に時刻を 13→16 ピクセルにした。帯（アラートの白い地）に時刻がかからない
        start = 480 - ms.LANDSCAPE.inset - font(ms.LANDSCAPE.stamp_size, SMALL_WEIGHT).getlength("00:00 更新")
        self.assertGreater(start, ms.LANDSCAPE.pill[2])

    def test_landscape_threshold_stays_left_of_the_right_column(self):
        # 2026-11-03 に罫線を消した。左の列のしきい値は、右の列のリングの左端から 12 ピクセル以上離れる
        threshold_x, _, _, threshold_size = ms.LANDSCAPE.threshold
        end = ms.LANDSCAPE.cells[0][0] + threshold_x + font(threshold_size, SMALL_WEIGHT).getlength("しきい値 85%")
        self.assertEqual(ms.LANDSCAPE.dividers, ())
        self.assertLessEqual(end, right_ring_left() - 12)

    def test_landscape_detail_stays_gray_and_the_number_has_no_percent_sign(self):
        # 2026-10-27、視認性を上げるため、しきい値を 14→15 ピクセルにし、% を外して数字を 30→38 にした。
        # しきい値を白にもしたが、実機を見たユーザーが「がちゃがちゃする」として灰色に戻した
        image = self.render(status())
        x, y = ms.LANDSCAPE.cells[0]
        threshold_x, threshold_y, _, size = ms.LANDSCAPE.threshold
        band = [image.getpixel((x + px, y + py)) for px in range(threshold_x, threshold_x + 60)
                for py in range(threshold_y - size, threshold_y + 2)]
        self.assertTrue(any(near(p, SECONDARY, 8) for p in band))
        self.assertFalse(any(min(p) > 200 for p in band))  # 白い字が無い（灰色は明るくても 147）
        _, _, number_size, unit_size, _ = ms.LANDSCAPE.number
        self.assertEqual(unit_size, 0)
        _, _, radius, width = ms.LANDSCAPE.ring
        self.assertLess(ms.rounded(number_size).getlength("100"), 2 * (radius - width) - 6)  # 「100」もリングの内側に収まる

    def test_large_layout_is_two_by_two_like_the_mac_mini(self):
        # 2026-11-21、5.2 インチを Mac mini（LANDSCAPE）と同じリング 4 つの 2×2 にした（ユーザーの指示。件数の行は外した）。
        # 横幅いっぱいに広げ、リングを縦の上限（半径 60）まで大きくする案を見本から選んだ
        large = ms.LANDSCAPE_LARGE
        self.assertIs(ms.layout_for((1280, 720)), large)
        self.assertIs(ms.layout_for((480, 320)), ms.LANDSCAPE)
        self.assertIs(ms.layout_for((320, 480), portrait=True), ms.PORTRAIT)
        self.assertIsNone(large.counter_rows)
        self.assertEqual(large.headings, ())
        cfg = config(counters=COUNTERS)
        st = status_with_counters()
        image = ms.render(st, sm.assess(st, cfg, NOW), cfg, layout=large)
        self.assertEqual(image.size, (1280, 720))
        _, cy, radius, width = large.ring
        tops = sorted({y for _, y in large.cells})
        self.assertGreater(tops[0] + cy - radius, ms.BIG_BOX[2][1])  # 上の段は異常の 2 行の帯の下
        self.assertLessEqual(tops[1] + cy + radius, 320 - 8)  # 下の段は画面の下端の手前
        self.assertLess(tops[0] + cy + radius, tops[1] + cy - radius)  # 上下の段のリングは重ならない
        self.assertLess(ms.rounded(large.number[2]).getlength("100"), 2 * (radius - width) - 6)
        # 左の列の字（いちばん長い「しきい値 90%」「ディスク」）は、右の列のリングの手前で止まる
        lefts = sorted({x for x, _ in large.cells})
        text_right = lefts[0] + large.threshold[0] + max(
            ms.font(large.label[3], 6).getlength("ディスク"),
            ms.font(large.threshold[3], ms.SMALL_WEIGHT).getlength("28/77 GB"),
            ms.font(large.threshold_after, ms.SMALL_WEIGHT).getlength("しきい値 90%"))
        self.assertLess(text_right + 10, lefts[1])
        self.assertLess(lefts[1] + large.threshold[0] + ms.font(large.label[3], 6).getlength("スワップ"),
                        large.size[0] - 10)

    def test_large_layout_shows_the_amount_and_a_smaller_threshold_below_the_name(self):
        # 2026-11-21、名前の下に Mac mini と同じく量（「1.8/3.7 GB」）を出し、その下に一段小さいしきい値を出す
        # （ユーザーの指示「下にしきい値をいれてみて」「しきい値のフォントサイズは少し小さくして」。38 px と 32 px）
        large = ms.LANDSCAPE_LARGE
        self.assertEqual((round(large.threshold[3] * large.k), round(large.threshold_after * large.k)), (38, 32))
        specs = (replace(sm.MetricSpec("CPU", "n", "cpu", (), 80), note="2 vCPU"),
                 replace(sm.MetricSpec("メモリ", "n", "mem", (), 85), capacity_gb=3.7),
                 replace(sm.MetricSpec("ディスク", "n", "disk", (), 90), capacity_gb=77),
                 sm.MetricSpec("スワップ", "n", "swap", (), 90))  # 量を設定しない項目は、しきい値だけ
        cfg = config(metrics=specs)
        st = status(values=(13, 46, 37, 65), cfg=cfg)
        drawn = []
        original = ms.ImageDraw.ImageDraw.text

        def record(draw, xy, text, *args, **kwargs):
            drawn.append((text, kwargs["font"].size))
            return original(draw, xy, text, *args, **kwargs)

        with mock.patch.object(ms.ImageDraw.ImageDraw, "text", record):
            ms.render(st, sm.assess(st, cfg, NOW), cfg, layout=large)
        self.assertIn(("2 vCPU", 38), drawn)
        self.assertIn(("1.7/3.7 GB", 38), drawn)
        self.assertIn(("28/77 GB", 38), drawn)
        self.assertIn(("しきい値 80%", 32), drawn)
        self.assertIn(("しきい値 90%", 38), drawn)  # スワップ（量なし）は、しきい値を量の位置と大きさで出す
        # 3.5 インチ（横置き）は、量を設定していても、これまでどおりしきい値だけ
        drawn.clear()
        with mock.patch.object(ms.ImageDraw.ImageDraw, "text", record):
            ms.render(st, sm.assess(st, cfg, NOW), cfg, layout=ms.LANDSCAPE)
        self.assertNotIn("2 vCPU", [text for text, _ in drawn])
        self.assertIn("しきい値 80%", [text for text, _ in drawn])

    def test_counters_layout_has_a_row_of_rings_and_the_counter_rows(self):
        # 2026-11-03〜11-21 の 5.2 インチは、4 つのリングを横 1 列に、その下に件数の行（5xx・PHP エラー）を置いた
        # （ユーザーが見本で選んだ。戻せるよう LANDSCAPE_LARGE_COUNTERS に残している）
        large = ms.LANDSCAPE_LARGE_COUNTERS
        cfg = config(counters=COUNTERS)
        st = status_with_counters()
        big = ms.render(st, sm.assess(st, cfg, NOW), cfg, layout=large)
        self.assertEqual(big.size, (1280, 720))
        # リングは横 1 列で、隣と重ならず、横の区切り線の上に収まる。「100」もリングの内側に収まる
        _, cy, radius, width = large.ring
        xs = [x for x, _ in large.cells]
        self.assertEqual(len(xs), 4)
        # 隣のリングとの間は 5.2 インチで 30 px 以上（2026-11-04 にリングを外径 268 px にして 32 px）
        self.assertTrue(all((b - a - 2 * radius) * large.k >= 30 for a, b in zip(xs, xs[1:])))
        # リングとしきい値の字は「直近 24 時間」の小見出しの上に収まる（上下のまとまりの間の罫線は 2026-11-03 に消した）
        self.assertEqual(large.dividers, ())
        caption_x, caption_y, _caption, caption_size, _w, _a = large.headings[-1]  # 「直近 24 時間」
        self.assertLess(cy + radius, large.threshold[1] - large.threshold[3])
        self.assertLess(large.threshold[1] + 3, caption_y - caption_size - 10)
        self.assertGreater(cy - radius, ms.BIG_BOX[2][1])  # 異常の 2 行の帯の下
        self.assertLess(ms.rounded(large.number[2]).getlength("100"), 2 * (radius - width) - 6)
        # 件数の行は画面の内側に収まる
        rows = large.counter_rows
        self.assertLessEqual(rows.top + rows.height * 2, 320)

    def test_large_caption_sits_closer_to_the_counter_rows(self):
        # 2026-11-04、「直近 24 時間（1 時間ごと）のテキストをもう少し下に」（ユーザーの指示）。小見出しは下の件数の行の
        # 見出しなので、しきい値との間（45 ピクセル）より、「5xx エラー」との間（32 ピクセル）を狭くする
        cfg = config(counters=COUNTERS)
        st = status_with_counters()
        image = ms.render(st, sm.assess(st, cfg, NOW), cfg, layout=ms.LANDSCAPE_LARGE_COUNTERS)
        inked = [y for y in range(440, 620) if any(min(image.getpixel((x, y))) > 60 for x in range(60, 400))]
        starts = [inked[0]] + [b for a, b in zip(inked, inked[1:]) if b - a > 1]
        ends = [a for a, b in zip(inked, inked[1:]) if b - a > 1]
        threshold_end, caption, caption_end, label = ends[0], starts[1], ends[1], starts[2]
        above, below = caption - threshold_end - 1, label - caption_end - 1
        self.assertLess(below, above)
        self.assertGreaterEqual(below, 24)  # 件数の行にくっつけない

    def test_large_threshold_keeps_a_gap_below_the_label(self):
        # 2026-11-04、「項目名と下のしきい値の間をもう少し隙間空けて」（ユーザーの指示）。字の形の間は 5→11 ピクセル
        cfg = config(counters=COUNTERS)
        st = status_with_counters()
        image = ms.render(st, sm.assess(st, cfg, NOW), cfg, layout=ms.LANDSCAPE_LARGE_COUNTERS)
        k = ms.LANDSCAPE_LARGE_COUNTERS.k
        x0 = round(ms.LANDSCAPE_LARGE_COUNTERS.cells[0][0] * k)  # 1 つ目（CPU）の列の中央
        label_y, threshold_y = ms.LANDSCAPE_LARGE_COUNTERS.label[1] * k, ms.LANDSCAPE_LARGE_COUNTERS.threshold[1] * k
        inked = [y for y in range(round(label_y - 40), round(threshold_y + 10))
                 if any(min(image.getpixel((x, y))) > 60 for x in range(x0 - 90, x0 + 90))]
        gaps = [b - a - 1 for a, b in zip(inked, inked[1:]) if b - a > 1]
        self.assertEqual(len(gaps), 1)  # 名前としきい値の 2 つの字の並びの間
        self.assertGreaterEqual(gaps[0], 10)

    def test_counter_rows_show_the_total_and_red_bars_for_alarmed_hours(self):
        cfg = config(counters=COUNTERS)
        st = status_with_counters(hourly_5xx=(0,) * 21 + (1, 3, 12), alarmed_5xx=(False,) * 23 + (True,))
        image = ms.render(st, sm.assess(st, cfg, NOW), cfg, layout=ms.LANDSCAPE_LARGE_COUNTERS)
        k, rows = ms.LANDSCAPE_LARGE_COUNTERS.k, ms.LANDSCAPE_LARGE_COUNTERS.counter_rows
        bottom = rows.spark[2]
        spark_x, spark_right = ms._spark_span(rows, COUNTERS, st.counters, k)
        spark_w = spark_right - spark_x
        # 最後の時間（警報の条件を満たした）の棒も、その前の時間（満たしていない）の棒も、同じ赤
        # （2026-11-06、「1 件でもあれば調査すべきなので、全部同じ赤に」。それまでは満たしていない時間の棒は白）
        y = round((rows.top + bottom - 2) * k)
        last = round((spark_x + spark_w * 23.5 / 24) * k)
        before = round((spark_x + spark_w * 22.5 / 24) * k)
        self.assertTrue(near(image.getpixel((last, y)), RED, 30))
        self.assertTrue(near(image.getpixel((before, y)), RED, 30))
        # 警報の条件を満たした時間があれば、件数（16）も赤。PHP の行（0 件）は白
        number_row = [image.getpixel((x, round((rows.top + rows.baseline - 8) * k))) for x in range(1050, 1180)]
        self.assertTrue(any(near(p, RED, 30) for p in number_row))

    def test_no_line_between_the_counter_rows(self):
        # 2026-11-04、5xx エラーと PHP エラーの行の間の罫線を消した（ユーザーの指示）。行の境目の高さは黒だけ
        cfg = config(counters=COUNTERS)
        st = status_with_counters()
        image = ms.render(st, sm.assess(st, cfg, NOW), cfg, layout=ms.LANDSCAPE_LARGE_COUNTERS)
        k, rows = ms.LANDSCAPE_LARGE_COUNTERS.k, ms.LANDSCAPE_LARGE_COUNTERS.counter_rows
        y = round((rows.top + rows.height) * k)
        self.assertTrue(all(image.getpixel((x, y)) == BACKGROUND for x in range(round(rows.left * k), round(rows.right * k))))

    def test_counter_labels_align_the_last_word(self):
        # 2026-11-04、「エラーの文字が上下で揃っていない」（ユーザーの指示）。名前の最後の空白の後ろ（「エラー」）の
        # 左端を行の間でそろえる。「5xx」は「PHP」より狭いので、そろえないと 10 ピクセルずれる
        cfg = config(counters=COUNTERS)
        st = status_with_counters()
        image = ms.render(st, sm.assess(st, cfg, NOW), cfg, layout=ms.LANDSCAPE_LARGE_COUNTERS)
        k, rows = ms.LANDSCAPE_LARGE_COUNTERS.k, ms.LANDSCAPE_LARGE_COUNTERS.counter_rows
        spark_x = ms._spark_span(rows, COUNTERS, st.counters, k)[0]

        def runs(index):
            """名前の欄の、字のある列の連なり（左端・右端）。"""
            baseline = round((rows.top + rows.height * index + rows.baseline) * k)
            inked = [any(min(image.getpixel((x, y))) > 120 for y in range(baseline - 30, baseline + 4))
                     for x in range(round(rows.left * k) - 4, round(spark_x * k) - 4)]
            found, start = [], None
            for x, ink in enumerate(inked + [False]):
                if ink and start is None:
                    start = x
                elif not ink and start is not None:
                    found.append((start, x))
                    start = None
            return found

        def tail_start(found):
            gaps = [(found[i + 1][0] - found[i][1], found[i + 1][0]) for i in range(len(found) - 1)]
            return max(gaps)[1]  # いちばん広い隙間（空白）の右の字の左端

        first, second = runs(0), runs(1)
        self.assertLessEqual(abs(tail_start(first) - tail_start(second)), 1)
        self.assertLessEqual(abs(first[0][0] - second[0][0]), 3)  # 左端もそろったまま（字の左の余白の差だけ）

    def test_spark_keeps_the_same_gap_to_the_label_and_the_number(self):
        # 2026-11-04、「横棒の後ろの件数の前の空きが気になる」「エラーの右隙間と件数の左隙間が合ってない」（ユーザーの
        # 指示）。棒グラフの 0 の線の両端を、名前の字の右端・件数の数字の字の左端から、同じ 40 ピクセル（5.2 インチ）
        # あけた所にする。2 行の両端はそろい、件数の桁が増えると右端が縮む
        cfg = config(counters=COUNTERS)
        k, rows = ms.LANDSCAPE_LARGE_COUNTERS.k, ms.LANDSCAPE_LARGE_COUNTERS.counter_rows
        ends = {}
        for total in (2, 1234):
            st = status_with_counters(hourly_5xx=(0,) * 23 + (total,))
            image = ms.render(st, sm.assess(st, cfg, NOW), cfg, layout=ms.LANDSCAPE_LARGE_COUNTERS)
            spans, gaps = [], []
            for index in range(2):
                top = rows.top + rows.height * index
                y = round((top + rows.spark[2]) * k) - 1  # 0 の線
                line = [x for x in range(round(rows.right * k)) if image.getpixel((x, y)) != BACKGROUND]
                baseline = round((top + rows.baseline) * k)
                text = [x for x in range(1280)
                        if any(min(image.getpixel((x, yy))) > 120 for yy in range(baseline - 30, baseline + 4))]
                spans.append((line[0], line[-1]))
                gaps.append((line[0] - max(x for x in text if x < line[0]) - 1,
                             min(x for x in text if x > line[-1]) - line[-1] - 1))
            self.assertEqual(spans[0], spans[1])  # 2 行の両端はそろう
            for left_gap, _ in gaps:
                self.assertAlmostEqual(left_gap, 40, delta=2)
            # 右は、件数の幅の大きい行で 40（もう一方の行は、その分広い。1 桁どうしでも「2」は「0」より 3 ピクセル広い）
            self.assertAlmostEqual(min(right for _, right in gaps), 40, delta=2)
            ends[total] = spans[0][1]
        self.assertLess(ends[1234], ends[2] - 80)  # 4 桁は 1 桁より約 100 ピクセル短い

    def test_counter_alert_turns_the_screen_red(self):
        # 2026-11-03、5xx・PHP エラーが警報の条件（5 分間の合計が alert_at 以上）を満たしたら画面全体を赤にする
        cfg = config(counters=COUNTERS, large_alerts=True)
        st = status_with_counters(latest_5xx=11)
        assessment = sm.assess(st, cfg, NOW)
        self.assertTrue(assessment.red)
        self.assertEqual(assessment.alerts[0], "5xx エラー 11 件（5 分間）")
        for layout in (ms.LANDSCAPE_LARGE, ms.LANDSCAPE_LARGE_COUNTERS, ms.LANDSCAPE):  # 件数の行が無い画面も赤
            image = ms.render(st, assessment, cfg, layout=layout)
            self.assertEqual(image.getpixel((2, image.height - 2)), RED)

    def test_headings_under_a_two_line_alert_are_not_drawn(self):
        # 2 行の異常の文言の帯にかかる小見出しは描かない（「サーバー」の小見出しがあった 2026-11-03 に入れた仕組み。
        # 同日その小見出しは消したので、帯にかかる位置に小見出しを置いた配置で確かめる）
        cfg = config(counters=COUNTERS, large_alerts=True)
        long = "トップ 本文に必要な文字列が無い状態が続いていて、再読み込みしても戻らない"
        st = status_with_counters()
        assessment = sm.Assessment((long,), (), frozenset())
        layout = replace(ms.LANDSCAPE_LARGE_COUNTERS, headings=((26.7, 54.2, "サーバー", 12, 6, "ls"),))
        image = ms.render(st, assessment, cfg, layout=layout)
        k = layout.k
        _hx, hy, _text, size, _w, _a = layout.headings[0]
        self.assertLessEqual(hy - size, ms.BIG_BOX[2][1])  # この小見出しは 2 行の帯にかかる位置にある
        bare = ms.render(st, assessment, cfg, layout=replace(layout, headings=()))
        band = (0, 0, 1280, round(ms.BIG_BOX[2][1] * k))  # 帯の下端までは、小見出しの無い配置と同じ
        self.assertEqual(image.crop(band).tobytes(), bare.crop(band).tobytes())

    def test_landscape_long_labels_fit_their_cells(self):
        # 2026-10-27 に名前を 18→22、2026-11-03 に 24 ピクセルにした。左の列の名前は右の列のリングの手前、
        # 右の列の名前はその下の「しきい値 90%」より右へ出ない
        label_x, _, _, label_size = ms.LANDSCAPE.label
        threshold_x, _, _, threshold_size = ms.LANDSCAPE.threshold
        width = max(font(label_size, 6).getlength(text) for text in ("ディスク", "スワップ"))
        self.assertLess(ms.LANDSCAPE.cells[2][0] + label_x + width, right_ring_left() - 12)
        self.assertLessEqual(label_x + width, threshold_x + font(threshold_size, SMALL_WEIGHT).getlength("しきい値 90%"))

    def test_job_incidents_show_an_orange_dot_on_black(self):
        incidents = (sm.Incident("job", "nightly-backup", "直近の実行が失敗", None),)
        image = self.render(status(incidents=incidents))
        self.assertEqual(image.getpixel((2, 300)), BACKGROUND)
        header = [image.getpixel((x, 20)) for x in range(116, 364)]
        self.assertTrue(any(near(p, ORANGE) for p in header))

    def test_missing_status_and_fetch_errors_still_render(self):
        self.assertEqual(self.render(None, "通信できません").size, (480, 320))
        self.assertEqual(self.render(status(values=(None, 61, 47, 3)), "通信できません").getpixel((2, 300)), RED)
        stale = status(age=timedelta(minutes=11))
        self.assertEqual(self.render(stale).getpixel((2, 300)), RED)

    def test_portrait(self):
        cfg = config()
        normal, alert = status(), status(values=(92, 61, 47, 3))
        image = ms.render(normal, sm.assess(normal, cfg, NOW), cfg, portrait=True)
        self.assertEqual((image.size, image.getpixel((2, 470))), ((320, 480), BACKGROUND))
        image = ms.render(alert, sm.assess(alert, cfg, NOW), cfg, portrait=True)
        self.assertEqual(image.getpixel((2, 470)), RED)
        # CPU（左上の区画）のリングの 3 時の位置は白、メモリ（右上）は薄い色
        cx, cy, radius, width = ms.PORTRAIT.ring
        self.assertTrue(near(image.getpixel((round(cx + radius - width / 2), 80 + cy)), (255, 255, 255)))
        self.assertFalse(near(image.getpixel((round(160 + cx + radius - width / 2), 80 + cy)), (255, 255, 255)))

    def test_portrait_splits_two_or_more_alerts_into_two_lines(self):
        cfg = config()
        below_one_line = (40, ms.PORTRAIT.pill[3] + 8)  # 1 行の帯の下、2 行の帯の中
        one = status(values=(92, 61, 47, 3))
        self.assertEqual(len(sm.assess(one, cfg, NOW).alerts), 1)
        image = ms.render(one, sm.assess(one, cfg, NOW), cfg, portrait=True)
        self.assertEqual(image.getpixel(below_one_line), RED)
        two = status(values=(92, 90, 47, 3))
        self.assertEqual(len(sm.assess(two, cfg, NOW).alerts), 2)
        image = ms.render(two, sm.assess(two, cfg, NOW), cfg, portrait=True)
        self.assertEqual(image.getpixel(below_one_line), (255, 255, 255))


class RoundedColorTest(unittest.TestCase):
    def test_the_color_matches_the_number_on_the_screen(self):
        # 「80」と出ているのに 80% からの色にならなかった（2026-12-25）
        from claude_usage_display import gauge, render

        cx, cy, radius, width = ms.LANDSCAPE.ring
        x, y = ms.LANDSCAPE.cells[0]
        for value, color in ((64.4, ms.BLUE), (64.6, ORANGE), (79.4, ORANGE), (79.6, RED)):
            st, cfg = status(values=(value, 1, 1, 1)), config()
            assessment = sm.assess(st, cfg, NOW)
            self.assertFalse(assessment.red)  # 画面全体の赤は、アラームと同じく丸める前の値で決める
            image = ms.render(st, assessment, cfg)
            with self.subTest(value=value):
                self.assertTrue(near(image.getpixel((round(x + cx), round(y + cy - radius + width / 2))), color))
        for percent, name, color in ((79.4, "BLUE", "ACCENT"), (79.6, "ORANGE", "WARNING"), (89.6, "RED", "CRITICAL")):
            self.assertEqual(gauge.tint(percent), getattr(gauge, name))
            self.assertEqual(render.severity_color(percent), getattr(render, color))


class LocalScreenTest(unittest.TestCase):
    """この Mac の状態の画面（local）が使う、下の行の量・色の決め打ち・見出しの文言（2026-10-15）。"""

    def render(self, **overrides):
        from claude_usage_display import local_monitor as lm
        from tests.test_local_monitor import NOW as LOCAL_NOW
        from tests.test_local_monitor import sample

        reading = lm.build(sample(**overrides), LOCAL_NOW)
        cfg = sm.MonitorConfig(title="Mac mini", region="-", keychain_service="-", metrics=lm.SPECS)
        return ms.render(reading.status, sm.Assessment((), reading.warnings, frozenset()), cfg, note=reading.note)

    def test_cpu_has_a_second_line_below_the_first(self):
        image = self.render()
        x, y = ms.LANDSCAPE.cells[0]
        threshold_x, threshold_y, _, size = ms.LANDSCAPE.threshold
        second = [image.getpixel((x + threshold_x + dx, y + threshold_y + ms.DETAIL_LINE - dy))
                  for dx in range(0, 60) for dy in range(1, size)]
        self.assertTrue(any(p != BACKGROUND for p in second))
        # ディスクは 1 行だけ（2 行目の位置は空いている）
        x, y = ms.LANDSCAPE.cells[2]
        second = [image.getpixel((x + threshold_x + dx, y + threshold_y + ms.DETAIL_LINE - dy))
                  for dx in range(0, 60) for dy in range(1, size)]
        self.assertTrue(all(p == BACKGROUND for p in second))

    def test_the_swap_line_fits_on_the_screen(self):
        x = ms.LANDSCAPE.cells[1][0] + ms.LANDSCAPE.threshold[0]
        self.assertLess(x + font(ms.LANDSCAPE.threshold[3], SMALL_WEIGHT).getlength("Swap 88.8 GB"), 480)
        image = self.render(memory=78, swap=round(88.8 * 2 ** 30))
        self.assertTrue(all(image.getpixel((479, y)) == BACKGROUND for y in range(320)))

    def test_memory_ring_follows_the_percentage_and_the_pressure_level(self):
        cx, cy, radius, width = ms.LANDSCAPE.ring
        x, y = ms.LANDSCAPE.cells[1]
        at_twelve = (round(x + cx), round(y + cy - radius + width / 2))  # 弧の始まり（12 時）
        self.assertTrue(near(self.render(memory=30, pressure=2).getpixel(at_twelve), ORANGE))
        self.assertTrue(near(self.render(memory=30, pressure=4).getpixel(at_twelve), RED))
        self.assertTrue(near(self.render(memory=82, pressure=1).getpixel(at_twelve), ORANGE))
        self.assertTrue(near(self.render(memory=95, pressure=1).getpixel(at_twelve), RED))
        self.assertTrue(near(self.render(memory=74, pressure=1).getpixel(at_twelve), ms.BLUE))

    def test_note_is_shown_with_a_green_dot_and_warnings_replace_it(self):
        header = lambda image: [image.getpixel((px, round(ms.LANDSCAPE.dot_y))) for px in range(116, 364)]
        self.assertTrue(any(near(p, ms.GREEN) for p in header(self.render())))
        warned = header(self.render(pressure=2, swap_busy_seconds=300))
        self.assertTrue(any(near(p, ORANGE) for p in warned))
        self.assertFalse(any(near(p, ms.GREEN) for p in warned))
        # 段階 2 だけ（スワップの読み書きが無い）なら、見出しは緑のまま。リングの色は別に黄色になる
        quiet = header(self.render(pressure=2, swap_busy_seconds=240))
        self.assertTrue(any(near(p, ms.GREEN) for p in quiet))


class HeaderTest(unittest.TestCase):
    def test_logo_sits_left_of_the_title_on_black_and_red(self):
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            Image.new("RGBA", (40, 40), (0, 255, 0, 255)).save(f, format="PNG")
        self.addCleanup(Path(f.name).unlink)
        cfg = sm.MonitorConfig(**{**sm.load_config(str(Path(sm.__file__).parents[1] / "monitor.example.toml")).__dict__,
                                  "logo": f.name})
        for portrait in (False, True):
            layout = ms.PORTRAIT if portrait else ms.LANDSCAPE
            for st in (status(), status(values=(92, 61, 47, 3))):
                with self.subTest(portrait=portrait, red=st.metrics[0].value > 80):
                    image = ms.render(st, sm.assess(st, cfg, NOW), cfg, portrait=portrait)
                    center = (layout.inset + ICON_SIZE // 2, round(layout.title_baseline - ms.LOGO_RISE))
                    self.assertTrue(near(image.getpixel(center), (0, 255, 0)))
                    # 名前は、ロゴの枠と間の分だけ右から始まる
                    left = layout.inset + ICON_SIZE + ICON_GAP
                    row = range(layout.title_baseline - 12, layout.title_baseline)
                    background = image.getpixel((left - 2, layout.title_baseline - 6))
                    ink = [x for x in range(left - ICON_GAP + 1, left + 6)
                           if any(image.getpixel((x, y)) != background for y in row)]
                    self.assertTrue(ink and ink[0] >= left - 1, ink)

    def test_missing_logo_draws_as_if_no_logo_was_set_and_comes_back_when_restored(self):
        # 2026-11-15、画像が無いときは止めずにロゴなしで描く（2026-11-08 にアイコンのフォルダが消えた）
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: [p.unlink() for p in folder.iterdir()] and None or folder.rmdir())
        mark = folder / "mark.png"
        plain = sm.load_config(str(Path(sm.__file__).parents[1] / "monitor.example.toml"))
        cfg = replace(plain, logo=str(mark))
        st = status()
        for layout in (ms.LANDSCAPE, ms.PORTRAIT, ms.LANDSCAPE_LARGE):
            with self.subTest(layout=layout.size):
                expected = ms.render(st, sm.assess(st, plain, NOW), plain, layout=layout).tobytes()
                self.assertEqual(ms.render(st, sm.assess(st, cfg, NOW), cfg, layout=layout).tobytes(), expected)
        Image.new("RGBA", (40, 40), (0, 255, 0, 255)).save(mark)
        image = ms.render(st, sm.assess(st, cfg, NOW), cfg)
        center = (ms.LANDSCAPE.inset + ICON_SIZE // 2, round(ms.LANDSCAPE.title_baseline - ms.LOGO_RISE))
        self.assertTrue(near(image.getpixel(center), (0, 255, 0)))  # 戻せば、次に描くときに出る

    def test_landscape_pill_moves_right_of_a_long_title(self):
        # 帯の左端（116）にかかる名前。直す前は、末尾が白い帯に隠れていた
        cfg = config(title="example.com")
        st = status(values=(92, 61, 47, 3))
        image = ms.render(st, sm.assess(st, cfg, NOW), cfg)
        end = ms.LANDSCAPE.inset + font(15, 6).getlength("example.com")
        self.assertGreater(end, ms.LANDSCAPE.pill[0])
        middle = (ms.LANDSCAPE.pill[1] + ms.LANDSCAPE.pill[3]) // 2
        gap = [image.getpixel((x, middle)) for x in range(round(end) + 2, round(end) + ms.TITLE_GAP - 1)]
        self.assertTrue(all(near(p, RED) for p in gap), gap)

    def test_the_date_of_old_values_does_not_overlap_the_status(self):
        # 日付の分だけ長くなった時刻が、同じ行の帯や文言に重なっていた（2026-12-25）
        original = ImageDraw.ImageDraw.text
        for title, layout, values, error in itertools.product(
                ("example.com", "短い名前"), (ms.LANDSCAPE, ms.LANDSCAPE_LARGE, ms.LANDSCAPE_LARGE_COUNTERS),
                ((92, 61, 47, 3), (23, 61, 47, 3)), ("通信できません", "AWS の鍵か権限が合いません")):
            cfg, spans = config(title=title), []

            def text(self, xy, text, font=None, anchor="la", **kwargs):
                if xy[1] <= 30 * layout.k:  # 見出しの行
                    left = xy[0] - font.getlength(text) * {"l": 0, "m": 0.5, "r": 1}[anchor[0]]
                    spans.append((left, left + font.getlength(text), text))
                original(self, xy, text, font=font, anchor=anchor, **kwargs)

            st = status(values=values)
            with self.subTest(title=title, layout=layout.size, red=values[0] > 80, error=error), \
                    mock.patch.object(ImageDraw.ImageDraw, "text", text), \
                    mock.patch.object(ms, "as_of", lambda at, now=None: as_of(at.replace(month=12, day=30), NOW)):
                image = ms.render(st, sm.assess(st, cfg, NOW), cfg, error, layout=layout)
                name, middle, stamp = sorted(spans)
                self.assertIn("12/30", stamp[2])
                self.assertLess(name[1], middle[0])
                self.assertLess(middle[1], stamp[0])
                if values[0] > 80:  # 白い帯も、時刻の手前で終わる
                    y = round((layout.pill[1] + layout.pill[3]) / 2 * layout.k)
                    self.assertTrue(near(image.getpixel((int(stamp[0]) - 2, y)), RED))

    def test_long_alerts_and_names_stay_inside_the_band(self):
        # 帯を時刻の手前まで詰めたら、長い異常が帯の外へはみ出し、赤い地に赤い字で消えた（2026-12-25）
        original, original_pill = ImageDraw.ImageDraw.text, ms._Shapes.pill
        long_reason = sm.Incident("http", "top", "HTTP 503（期待 200）", None)
        endless = sm.Incident("http", "top", "あ" * 200, None)
        for title, incidents, day, layout in itertools.product(
                ("example.com", "とても長い名前の見本のサイト" * 4), ((long_reason,), (endless,)), (NOW, NOW - timedelta(days=3)),
                (ms.LANDSCAPE, ms.LANDSCAPE_LARGE, ms.PORTRAIT)):
            for values, red in (((92, 61, 47, 3), True), ((23, 61, 47, 3), False)):
                cfg, spans, pills = config(title=title), [], []

                def text(self, xy, text, font=None, anchor="la", **kwargs):
                    if xy[1] <= 90 * layout.k and layout is ms.PORTRAIT or xy[1] <= 30 * layout.k:
                        left = xy[0] - font.getlength(text) * {"l": 0, "m": 0.5, "r": 1}[anchor[0]]
                        spans.append((left / layout.k, (left + font.getlength(text)) / layout.k, text))
                    original(self, xy, text, font=font, anchor=anchor, **kwargs)

                def pill(self, box, *args, **kwargs):
                    pills.append(box)
                    original_pill(self, box, *args, **kwargs)

                st = status(values=values, incidents=incidents if red else ())
                error = "通信できません" if red else "とても長い失敗の理由の見本（括弧の中の説明）" * 3
                with self.subTest(title=title[:8], reason=incidents[0].reason[:8], day=day, layout=layout.size, red=red), \
                        mock.patch.object(ImageDraw.ImageDraw, "text", text), mock.patch.object(ms._Shapes, "pill", pill), \
                        mock.patch.object(ms, "as_of", lambda at, now=None: as_of(day, NOW)):
                    ms.render(st, sm.assess(st, cfg, NOW), cfg, error, layout=layout, portrait=layout is ms.PORTRAIT)
                    if red:
                        band = pills[0]
                        inside = [s for s in spans if s[2].startswith(("トップ", "top", "あ", "CPU", "ほか")) or "件" in s[2]]
                        self.assertTrue(inside)
                        self.assertTrue(any("ほか 1 件" in s[2] for s in inside), inside)
                        for left, right, _ in inside:
                            self.assertGreaterEqual(left, band[0])
                            self.assertLessEqual(right, band[2])
                    if layout is not ms.PORTRAIT:
                        name, middle, stamp = sorted(spans)
                        self.assertLess(name[1], middle[0])
                        self.assertLess(middle[1], stamp[0])

    def test_a_line_that_fits_is_not_shortened(self):
        text = "トップ HTTP 503（期待 200）"
        for width, expected in ((300, text + "　ほか 1 件"), (160, "トップ HTTP 503　ほか 1 件"), (110, None)):
            line, f = ms._fit_line(text, width, 18, 6, "　ほか 1 件")
            self.assertLessEqual(f.getlength(line), width)
            if expected:
                self.assertEqual(line, expected)
            else:
                self.assertTrue(line.endswith("…　ほか 1 件"), line)


class HiddenTitleTest(unittest.TestCase):
    """異常の文言を大きく出す設定（large_alerts = true）。異常のあるときだけ、見出しの名前を出さず、行いっぱいに出す。"""

    WIDTH = 296

    def test_short_text_stays_on_one_line_at_the_big_size(self):
        lines, f = ms._big_lines("監視の障害 1 件", self.WIDTH, SMALL_WEIGHT)
        self.assertEqual(lines, ["監視の障害 1 件"])
        self.assertEqual(f.size, ms.BIG_SIZE)

    def test_name_and_reason_are_split_on_two_lines(self):
        lines, f = ms._big_lines("example job: 直近の実行が失敗", self.WIDTH, SMALL_WEIGHT)
        self.assertEqual(lines, ["example job", "直近の実行が失敗"])
        self.assertLessEqual(f.size, ms.BIG_SMALL)

    def test_more_alerts_are_split_before_the_count_of_others(self):
        lines, f = ms._big_lines("トップ HTTP 503（期待 200）　ほか 1 件", self.WIDTH, 6)
        self.assertEqual(lines, ["トップ HTTP 503（期待 200）", "ほか 1 件"])
        self.assertTrue(all(f.getlength(line) <= self.WIDTH for line in lines))

    def test_job_count_is_split_before_the_bracket(self):
        lines, _ = ms._big_lines("ジョブ障害 2 件（nightly-backup ほか）", self.WIDTH, SMALL_WEIGHT)
        self.assertEqual(lines, ["ジョブ障害 2 件", "nightly-backup ほか"])

    def test_text_without_separators_stays_on_one_line_when_it_fits(self):
        # 2026-11-02 の実機。区切りの無い文言が 17 ピクセルの 1 行に収まると、2 行目が空のまま 2 行分の帯になっていた
        text = 'ユーザー登録 本文に「id="edit-name"」が無い'
        lines, f = ms._big_lines(text, 416, 6)
        self.assertEqual(lines, [text])
        self.assertEqual(f.size, 18)  # 1 行に収まる最も大きい大きさ

    def test_big_text_has_equal_gaps_above_and_below(self):
        # 2026-11-02、実機で「テキスト下の padding が大きすぎる。上下の隙間を合わせて」（ユーザーの指示）
        cfg = config(title="example.com", large_alerts=True)
        for size in (ms.BIG_SIZE, 20, ms.BIG_MIN):
            for lines in (["監視の障害 1 件"], ["トップ HTTP 503（期待 200）", "ほか 1 件"]):
                with self.subTest(size=size, lines=len(lines)):
                    f = ms.font(size, 6)
                    top, bottom = ms.BIG_BOX[len(lines)]
                    baselines = ms._centered_baselines(lines, f, top, bottom)
                    ink_top = baselines[0] + f.getbbox(lines[0], anchor="ls")[1]
                    ink_bottom = baselines[-1] + f.getbbox(lines[-1], anchor="ls")[3]
                    self.assertAlmostEqual(ink_top - top, bottom - ink_bottom, places=6)
        # 赤の画面で、白い帯の中の赤い字の上下の隙間が、画素で 1 以内
        red = status(values=(92, 61, 47, 3))
        image = ms.render(red, sm.assess(red, cfg, NOW), cfg)
        column = range(60, 420)
        pill_rows = [y for y in range(0, 60) if near(image.getpixel((40, y)), (255, 255, 255), 30)]
        text_rows = [y for y in range(0, 60) if any(near(image.getpixel((x, y)), RED, 60) for x in column)
                     and min(pill_rows) < y < max(pill_rows)]
        gap_top, gap_bottom = min(text_rows) - min(pill_rows), max(pill_rows) - max(text_rows)
        self.assertLessEqual(abs(gap_top - gap_bottom), 1, (gap_top, gap_bottom))

    def test_a_broken_logo_file_is_drawn_without_the_logo(self):
        with tempfile.TemporaryDirectory() as directory:
            logo = Path(directory) / "logo.png"
            logo.write_bytes(b"\x89PNG")  # 書き込みの途中
            self.assertIsNone(ms._logo(str(logo)))
            for error in (SyntaxError("broken PNG file"), Image.DecompressionBombError("大きすぎる")):
                with mock.patch("PIL.Image.open", side_effect=error):
                    self.assertIsNone(ms._logo(str(logo)))
                    (Path(directory) / "claude.png").write_bytes(b"x")
                    self.assertEqual(load_icons(directory), {})

    def test_red_header_tells_when_the_values_are_old(self):
        # 赤の間は右上の時刻を出さないので、取得に失敗していても画像が 1 ピクセルも変わらなかった（2026-12-25）
        cfg = replace(config(), large_alerts=True)
        alert = status(values=(92, 61, 47, 3))
        assessment = sm.assess(alert, cfg, NOW)
        for size in ((480, 320), (1280, 720)):
            layout = ms.layout_for(size, False)
            self.assertNotEqual(ms.render(alert, assessment, cfg, layout=layout).tobytes(),
                                ms.render(alert, assessment, cfg, "通信できません", layout=layout).tobytes())
        with mock.patch.object(ms, "as_of", return_value="12/30 23:58 時点") as when, \
                mock.patch.object(ms, "_stale_lines", wraps=ms._stale_lines) as lines:
            ms.render(alert, assessment, cfg, "通信できません")
        when.assert_called_with(assessment.alert_at)
        self.assertEqual(lines.call_args.args[1], "12/30 23:58 時点・通信できません")

    def drawn(self, *args, **kwargs):
        shown, original = [], ImageDraw.ImageDraw.text
        with mock.patch.object(ImageDraw.ImageDraw, "text",
                               lambda self, xy, text, **k: (shown.append(text), original(self, xy, text, **k))):
            ms.render(*args, **kwargs)
        return shown

    def test_black_header_tells_when_the_values_are_old(self):
        # 「通信できません」だけでは、下の数字がいつの値か分からなかった（2026-12-25）
        cfg, st = replace(config(), large_alerts=True), status()
        for size in ((480, 320), (1280, 720)):
            shown = self.drawn(st, sm.assess(st, cfg, NOW), cfg, "通信できません", layout=ms.layout_for(size, False))
            self.assertEqual(shown[:2], ["通信できません", as_of(st.fetched_at)])
        nothing = replace(st, metrics=())  # 値を 1 度も読めていないときは、時点が無い
        self.assertEqual(self.drawn(nothing, sm.assess(nothing, cfg, NOW), cfg, "通信できません")[0], "通信できません")
        self.assertNotIn(as_of(st.fetched_at), self.drawn(nothing, sm.assess(nothing, cfg, NOW), cfg, "通信できません"))

    def test_the_number_of_other_warnings_is_shown(self):
        warnings = ("メモリ危険　スワップ 9.0 GB", "内蔵 SSD の SMART: Failing", "backup2 がつながっていません")
        for big in (True, False):
            cfg = replace(config(), large_alerts=big)
            for count, expected in ((1, False), (2, True), (3, True)):
                with self.subTest(big=big, count=count):
                    shown = " ".join(self.drawn(status(), sm.Assessment((), warnings[:count], frozenset()), cfg))
                    self.assertEqual(f"ほか {count - 1} 件" in shown, expected, shown)
        lines, f = ms._big_lines("あ" * 90 + "　ほか 2 件", 416, SMALL_WEIGHT)
        self.assertTrue(lines[1].endswith("…　ほか 2 件"), lines)
        self.assertTrue(all(f.getlength(line) <= 416 for line in lines))

    def test_lines_of_an_old_alert_keep_the_count_and_the_time(self):
        # 長い異常では、理由の末尾と「ほか N 件」が消えていた（2026-12-25）
        width = 416  # 3.5 インチの帯の、文字を置ける幅（5.2 インチはこれより広い）
        stale = "14:05 時点・通信できません"
        long_name = "とても長い名前の見本のページ HTTP 503"
        for alerts, expected in (
                (("CPU 92%（80% 以上が 5 分）",), ["CPU 92%（80% 以上が 5 分）", stale]),
                (("トップ HTTP 503", "CPU 92%"), ["トップ HTTP 503　ほか 1 件", stale]),
                ((long_name + "（期待 200）", "a", "b"), [long_name, "ほか 2 件　" + stale])):
            for k in (1.0, 2.25):
                with self.subTest(alerts=alerts, k=k):
                    lines, f = ms._stale_lines(sm.Assessment(alerts, (), frozenset()), stale, width * k, k)
                    self.assertEqual(lines, expected)
                    self.assertTrue(all(f.getlength(line) <= width * k for line in lines))
        lines, f = ms._stale_lines(sm.Assessment(("あ" * 60, "b"), (), frozenset()), stale, width)
        self.assertTrue(lines[0].endswith("…") and f.getlength(lines[0]) <= width)
        self.assertEqual(lines[1], "ほか 1 件　" + stale)

    def test_text_that_cannot_be_split_is_cut_with_an_ellipsis(self):
        lines, f = ms._big_lines("あ" * 60, self.WIDTH, SMALL_WEIGHT)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[1].endswith("…"))
        self.assertTrue(all(f.getlength(line) <= self.WIDTH for line in lines))
        self.assertEqual(f.size, ms.BIG_MIN)

    def test_title_is_hidden_only_while_there_is_an_alert(self):
        normal, red = status(), status(values=(92, 61, 47, 3))
        incidents = (sm.Incident("job", "nightly-backup", "直近の実行が失敗", None),)
        warned = status(incidents=incidents)
        shown, large = config(title="example.com"), config(title="example.com", large_alerts=True)
        left = ms.LANDSCAPE.inset

        def title_ink(cfg, st):  # 名前があった位置（ロゴの無い設定なので左端）に、名前の白があるか
            # （2026-11-02 から、異常の文言も左端から出るので、オレンジの字とは色で見分ける）
            image = ms.render(st, sm.assess(st, cfg, NOW), cfg)
            return any(min(image.getpixel((x, 20))) > 200 for x in range(left, left + 60))

        # 異常が無いときは、設定があっても名前を出す
        self.assertTrue(title_ink(large, normal))
        # 異常のあるときだけ、名前を出さない（設定が無ければ出したまま）
        self.assertFalse(title_ink(large, warned))
        self.assertTrue(title_ink(shown, warned))
        # 赤の画面は、白い帯が名前の位置まで広がる（設定が無ければ、名前の右から始まる）
        wide = ms.render(red, sm.assess(red, large, NOW), large)
        narrow = ms.render(red, sm.assess(red, shown, NOW), shown)
        self.assertTrue(near(wide.getpixel((left + 30, 8)), (255, 255, 255)))
        self.assertFalse(near(narrow.getpixel((left + 30, 8)), (255, 255, 255)))

    def test_alert_hides_the_logo_and_the_time_and_uses_the_whole_row(self):
        # 2026-11-02、異常のときは、名前だけでなく左のロゴと右上の時刻も出さず、見出しの行をまるごと使う（ユーザーの指示）
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            Image.new("RGBA", (40, 40), (0, 255, 0, 255)).save(f, format="PNG")
        self.addCleanup(Path(f.name).unlink)
        large = config(title="example.com", large_alerts=True, logo=f.name)
        inset, logo = ms.LANDSCAPE.inset, (ms.LANDSCAPE.inset + ICON_SIZE // 2, round(25 - ms.LOGO_RISE))
        # 赤の画面: 白い帯が左右の余白の内側いっぱいに広がり、ロゴも時刻も無い
        red = status(values=(92, 61, 47, 3))
        image = ms.render(red, sm.assess(red, large, NOW), large)
        self.assertTrue(near(image.getpixel((inset + 30, 8)), (255, 255, 255)))
        self.assertTrue(near(image.getpixel((480 - inset - 30, 8)), (255, 255, 255)))
        self.assertFalse(near(image.getpixel(logo), (0, 255, 0)))
        # オレンジの注意: ロゴの緑も、時刻の白い字も無い
        warned = status(incidents=(sm.Incident("job", "nightly-backup", "直近の実行が失敗", None),))
        image = ms.render(warned, sm.assess(warned, large, NOW), large)
        self.assertFalse(near(image.getpixel(logo), (0, 255, 0)))
        stamp = [image.getpixel((x, y)) for x in range(380, 460) for y in range(8, 30)]
        self.assertFalse(any(min(p) > 200 for p in stamp))
        # 異常が無いときは、ロゴと時刻を出す
        image = ms.render(status(), sm.assess(status(), large, NOW), large)
        self.assertTrue(near(image.getpixel(logo), (0, 255, 0)))
        stamp = [image.getpixel((x, y)) for x in range(380, 460) for y in range(8, 30)]
        self.assertTrue(any(min(p) > 200 for p in stamp))

    def test_warning_is_drawn_larger_on_two_lines(self):
        # 見出しの行をまるごと使う（2026-11-02）と 1 行に収まる文言が増えたので、2 行になる長い理由で確かめる
        incidents = (sm.Incident("job", "nightly-backup", "直近の実行が失敗し、続けて行った再実行も同じ理由で失敗した",
                                 None),)
        st = status(incidents=incidents)
        large = config(title="example.com", large_alerts=True)
        image = ms.render(st, sm.assess(st, large, NOW), large)
        # 異常の文言（オレンジ）は、見出しの高さの外（35 ピクセルより下）にも、2 行目として出る
        rows = [y for y in range(0, 56) if any(near(image.getpixel((x, y)), ORANGE, 40) for x in range(120, 360))]
        self.assertGreater(max(rows) - min(rows), 30)

    def test_default_is_off(self):
        self.assertFalse(config().large_alerts)
        self.assertTrue(config(large_alerts=True).large_alerts)

    def test_portrait_ignores_the_setting(self):
        st = status(values=(92, 61, 47, 3))
        hidden = config(title="example.com", large_alerts=True)
        shown = config(title="example.com")
        a = ms.render(st, sm.assess(st, hidden, NOW), hidden, portrait=True)
        b = ms.render(st, sm.assess(st, shown, NOW), shown, portrait=True)
        self.assertEqual(a.tobytes(), b.tobytes())


if __name__ == "__main__":
    unittest.main()
