"""Codex・Claude・Antigravity の週の枠を、3 つのリングで並べる画面（``--theme agents``）。

2027-01-03、ユーザーが見本の 3 案（横棒 3 段・リング 3 つ・Claude を大きく）からリングを選び、名前の左にそれぞれの
アイコンを出すよう指示した。並びもユーザーの指示（``docs/handover.md`` §4-46）。リングと下の行はゲージ型の画面（``gauge.render``）のまま。

- 名前の右に「週次」は出さない（2027-01-03 ユーザーの指示）。Codex は契約で枠の長さが変わる（無料のプランは月間だけ）
  ので、週次でないときだけ、応答にあった長さを小さい灰色で添える
- Antigravity は「Gemini Models」のグループの週の枠。画像生成の枠は ``agy`` の応答に無い
- 見出しの時刻は Claude の値が取れた時刻。Codex は同じ間隔、Antigravity はそれより長い間隔で取る（``--gemini-interval``）
- どれかの取得に失敗したら、見出しに、どれが失敗したかと理由を出す。値は前に取れたものを残す
"""

from __future__ import annotations

from datetime import datetime

from PIL import Image, ImageDraw

from . import gauge
from .gauge import BACKGROUND, LABEL, SECONDARY
from .render import SMALL_WEIGHT, font
from .usage import Meter, Snapshot

TITLE = "AI の利用枠"
WEEKLY = "週次"
NAMES = ("Codex", "Claude", "Antigravity")  # 左から順
ICONS = ("codex", "claude", "antigravity")
# 名前の行の寸法（3.5 インチ。カードの中身の倍率を掛ける。5.2 インチでは名前 40・枠の長さ 28・アイコンの高さ 46 ピクセル）
NAME, PERIOD = gauge.SUBHEAD, 10.5
ICON = (20.7, 17)  # アイコンを収める幅と高さ
GAP = 4.4          # アイコン・名前・枠の長さの間
ICON_RAISE = 5.6   # アイコンの縦の中心を、名前の基準線からどれだけ上げるか


def header_status(failures: list[tuple[str, str]]) -> str | None:
    """見出しに出す失敗の説明。``failures`` は（名前, 理由）。"""
    if not failures:
        return None
    if len(failures) == 1:
        name, reason = failures[0]
        return reason if name in reason else f"{name}: {reason}"  # 「Antigravity にログインしていません」はそのまま
    return "・".join(name for name, _reason in failures) + " を取得できません"


def _name_row(image: Image.Image, draw: ImageDraw.ImageDraw, layout: gauge.Layout, cx: float, baseline: float,
              name: str, period: str, icon: Image.Image | None, inner: float) -> None:
    scale = 1.0
    while True:  # 幅に収まるまで縮める
        size, small = round(layout.cpt(NAME) * scale), round(layout.cpt(PERIOD) * scale)
        name_font, period_font = font(size, 6), font(small, 6 if small > 13 else SMALL_WEIGHT)
        gap = layout.cpx(GAP) * scale
        mark = None
        if icon is not None:
            fit = min(layout.cpx(ICON[0]) * scale / icon.width, layout.cpx(ICON[1]) * scale / icon.height)
            mark = icon.resize((max(1, round(icon.width * fit)), max(1, round(icon.height * fit))), Image.LANCZOS)
        name_width, period_width = name_font.getlength(name), period_font.getlength(period)
        width = (mark.width + gap if mark else 0) + name_width + (gap + period_width if period else 0)
        if width <= inner or scale < 0.6:
            break
        scale -= 0.02
    x = cx - width / 2
    if mark:
        image.paste(mark, (round(x), round(baseline - layout.cpx(ICON_RAISE) * scale - mark.height / 2)), mark)
        x += mark.width + gap
    draw.text((x, baseline), name, font=name_font, fill=LABEL, anchor="ls")
    if period:
        draw.text((x + name_width + gap, baseline), period, font=period_font, fill=SECONDARY, anchor="ls")


def render(snapshot: Snapshot | None, now: datetime, status: str | None = None, labels: tuple[str, ...] = (),
           size: tuple[int, int] = (1280, 720), icons: dict[str, Image.Image] | None = None,
           codex: Snapshot | None = None, gemini: Snapshot | None = None,
           codex_status: str | None = None, gemini_status: str | None = None) -> Image.Image:
    """``snapshot`` は Claude の枠（週次を使う）、``codex`` は 1 つの枠、``gemini`` は Antigravity の枠（週次を使う）。

    ``labels`` はほかの画面と引数をそろえるためのもので、使わない。
    """
    layout = gauge.layout_for(size)
    icons = icons or {}
    nothing = Meter("", None, None)
    # どれも NAMES の順
    meters = (codex.meters[0] if codex else nothing, snapshot.meters[1] if snapshot else nothing,
              gemini.meters[1] if gemini else nothing)
    periods = ("" if meters[0].label == WEEKLY else meters[0].label, "", "")
    sources = (codex, snapshot, gemini)
    failures = [(i, reason) for i, reason in enumerate((codex_status, status, gemini_status)) if reason]
    message = header_status([(NAMES[i], reason) for i, reason in failures])
    header = sources[failures[0][0]] if failures else snapshot  # 失敗したものの、値が取れた時刻を出す
    inner = layout.card_width - layout.px(gauge.CARD_PADDING)

    def name_row(image, draw, index, cx, baseline):
        _name_row(image, draw, layout, cx, baseline, NAMES[index], periods[index], icons.get(ICONS[index]), inner)

    return gauge.draw_rings(meters, now, layout, message, name_row,
                            lambda image, draw: gauge._header(image, draw, layout, gauge.HEADER_BASELINE, TITLE, header,
                                                              message, None, layout.stamp))
