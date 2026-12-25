"""席を離れているかを、キーボード・マウスの無操作の時間で判定する。ディスプレイの焼き付き対策の消灯に使う。

無操作の時間は、macOS の IOHIDSystem の ``HIDIdleTime``（最後の入力からのナノ秒）を IOKit で直接読む
（1 回 0.05 ミリ秒ほど。WindowServer にも TCC にも問い合わせない）。

- 2026-12-24 までは ``ioreg`` を 5 秒ごとに起動して読んでいた。Mac が重いときに 5 秒で終わらず、「読めないときは
  表示を続ける」扱いになって、席を離れているのに点灯した（11-11〜12-24 に 37 回。docs/handover.md §4-40）
- Mac の画面が消えたかを、CoreGraphics の ``CGDisplayIsAsleep`` で問い合わせる方法は使わない。WindowServer に
  接続して問い合わせることになり、2026-10-15 に試した直後に Mac がフリーズした（原因は ESET と trustd の
  行き詰まりで、問い合わせとの関係は確定しなかった。docs/handover.md §4-12）
- ``ioreg`` の ``IOMobileFramebufferShim`` の ``CurrentPowerState`` は、Mac の画面が消えても 1 のままで使えなかった
- この Mac は無操作 10 分で画面を消す設定（``pmset -g`` の ``displaysleep 10``）なので、既定の 10 分で、
  Mac の画面とほぼ同じ時に消える
"""

from __future__ import annotations

import ctypes
import logging
from functools import lru_cache

POLL_SECONDS = 1  # 席を離れたかを確かめる間隔。操作が戻ってから点くまで、最長でこの秒数かかる（直接読む形にして 5 秒から縮めた）
DEFAULT_AWAY_MINUTES = 10

log = logging.getLogger("claude_usage_display")

_FRAMEWORK = "/System/Library/Frameworks/{0}.framework/{0}"
_UTF8 = 0x08000100  # CFString.h の kCFStringEncodingUTF8
_SINT64 = 4         # CFNumber.h の kCFNumberSInt64Type


@lru_cache(maxsize=1)
def _libraries():
    """IOKit・CoreFoundation と、``HIDIdleTime`` の名前（CFString。常駐の間ずっと使うので解放しない）。"""
    iokit, cf = ctypes.CDLL(_FRAMEWORK.format("IOKit")), ctypes.CDLL(_FRAMEWORK.format("CoreFoundation"))
    iokit.IOServiceMatching.restype = ctypes.c_void_p
    iokit.IOServiceMatching.argtypes = [ctypes.c_char_p]
    iokit.IOServiceGetMatchingService.restype = ctypes.c_uint32
    iokit.IOServiceGetMatchingService.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    iokit.IORegistryEntryCreateCFProperty.restype = ctypes.c_void_p
    iokit.IORegistryEntryCreateCFProperty.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
    iokit.IOObjectRelease.argtypes = [ctypes.c_uint32]
    cf.CFStringCreateWithCString.restype = ctypes.c_void_p
    cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
    cf.CFNumberGetValue.restype = ctypes.c_bool
    cf.CFNumberGetValue.argtypes = [ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p]
    cf.CFRelease.argtypes = [ctypes.c_void_p]
    return iokit, cf, cf.CFStringCreateWithCString(None, b"HIDIdleTime", _UTF8)


def idle_seconds() -> float | None:
    """キーボード・マウスを最後に触ってからの秒数。読めなければ None。"""
    try:
        iokit, cf, key = _libraries()
    except (OSError, AttributeError):  # macOS 以外
        return None
    # IOServiceMatching が返す辞書は、IOServiceGetMatchingService が解放する
    service = iokit.IOServiceGetMatchingService(0, iokit.IOServiceMatching(b"IOHIDSystem"))
    if not service:
        return None
    try:
        number = iokit.IORegistryEntryCreateCFProperty(service, key, None, 0)
        if not number:
            return None
        try:
            value = ctypes.c_int64()
            return value.value / 1e9 if cf.CFNumberGetValue(number, _SINT64, ctypes.byref(value)) else None
        finally:
            cf.CFRelease(number)
    finally:
        iokit.IOObjectRelease(service)


class Presence:
    """``away_minutes`` 分以上キーボードとマウスを触っていなければ、席を離れているとみなす。0 なら判定しない。"""

    def __init__(self, away_minutes: float, read=idle_seconds):
        self.away_after = away_minutes * 60
        self.read = read
        self.failed = False

    @property
    def enabled(self) -> bool:
        return self.away_after > 0

    def away(self) -> bool:
        if not self.enabled:
            return False
        idle = self.read()
        if idle is None:  # 読めないときは、消したまま戻らなくなるより、表示を続ける
            if not self.failed:
                log.warning("無操作の時間を読めません。消灯せずに表示を続けます")
                self.failed = True
            return False
        self.failed = False
        return idle >= self.away_after
