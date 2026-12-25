"""Turing Smart Screen 3.5 インチ（rev A、USB ``1a86:5722``）への送信。

通信の仕様は次の 2 つから得た事実に基づき、コードは流用せずに書いている
（いずれも GPL-3.0 のため）。

- mathoudebine/turing-smart-screen-python ``library/lcd/lcd_comm_rev_a.py``
  （コマンド番号、6 バイトのコマンド形式、画素の形式）
- 同リポジトリ issue #7 と、そこで報告された macOS 用の実装（gist amarok30/cddaa9a9…）

macOS ではシリアル（``/dev/cu.usbmodem…``）を使わない。macOS の CDC ドライバーが
USB 転送を任意に分割・結合するため、コマンドと画素が混ざって画面が崩れる（issue #7）。
代わりに libusb でバルク OUT エンドポイント ``0x03`` へ直接書き、次を守る。

1. コマンドは 1 つずつ、それだけで 1 回の転送にする（画素と同じ転送に入れない）
2. ``SET_ORIENTATION`` は 11 バイト（6 バイトのコマンド＋向き＋幅・高さ）
3. 画素は 64 バイトの倍数で区切り、合計をちょうど 幅×高さ×2 バイトにする
4. 画素を送っている途中に、ほかのものを書かない

全画面（307,200 バイト）の転送は約 1.87 秒かかり、速さはディスプレイの側で決まる（docs/handover.md §4-8）。1 分ごとに
変わるのは時刻や数字だけなので、前に送った画像と違う区画だけを送る（``changed_regions``。2026-12-25、§4-41）。
規則 3 を守るため、区画の幅は 32 画素（64 バイト）の倍数にする。
"""

from __future__ import annotations

import errno
import os
from enum import IntEnum

from PIL import Image, ImageChops

VID = 0x1A86
PID = 0x5722
INTERFACE = 1  # CDC のデータ側インターフェース
EP_OUT = 0x03
WRITE_TIMEOUT_MS = 10_000
CHUNK = 4096  # 64 の倍数
TILE_WIDTH, TILE_HEIGHT = 32, 16  # 違いを調べる区画。幅は 32 画素（64 バイト）の倍数にする
FULL_FRAME_RATIO = 0.6  # 違う区画がこの割合を超えたら、全画面を送る
FULL_FRAME_EVERY = 60   # 区画だけの更新がこの回数続いたら、念のため全画面を送り直す（1 分ごとの更新で約 1 時間）

NATIVE_WIDTH, NATIVE_HEIGHT = 320, 480  # パネル本来の向き（縦長）

LIBUSB_CANDIDATES = ("/opt/homebrew/lib/libusb-1.0.dylib", "/usr/local/lib/libusb-1.0.dylib")


class Command(IntEnum):
    RESET = 101
    CLEAR = 102
    SCREEN_OFF = 108
    SCREEN_ON = 109
    SET_BRIGHTNESS = 110
    SET_ORIENTATION = 121
    DISPLAY_BITMAP = 197


class Orientation(IntEnum):
    PORTRAIT = 0
    REVERSE_PORTRAIT = 1
    LANDSCAPE = 2
    REVERSE_LANDSCAPE = 3


class DeviceNotFound(Exception):
    pass


class IncompleteWrite(Exception):
    """1 回の転送が途中で終わった。同期が崩れるので、接続し直す。"""


def is_disconnected(error: BaseException) -> bool:
    """送信中にディスプレイが抜かれたときの例外か（libusb は ENODEV を返し、pyusb の USBError の errno に入る）。"""
    return getattr(error, "errno", None) == errno.ENODEV


def encode_command(cmd: Command, x: int = 0, y: int = 0, ex: int = 0, ey: int = 0) -> bytes:
    """座標 4 つ（各 10 ビット）とコマンド番号を 6 バイトに詰める。"""
    for value in (x, y, ex, ey):
        if not 0 <= value < 1024:
            raise ValueError(f"座標は 0〜1023: {value}")
    return bytes((
        x >> 2,
        ((x & 3) << 6) | (y >> 4),
        ((y & 15) << 4) | (ex >> 6),
        ((ex & 63) << 2) | (ey >> 8),
        ey & 255,
        int(cmd),
    ))


def encode_orientation(orientation: Orientation) -> bytes:
    landscape = orientation in (Orientation.LANDSCAPE, Orientation.REVERSE_LANDSCAPE)
    width, height = (NATIVE_HEIGHT, NATIVE_WIDTH) if landscape else (NATIVE_WIDTH, NATIVE_HEIGHT)
    return encode_command(Command.SET_ORIENTATION) + bytes((
        int(orientation) + 100, width >> 8, width & 255, height >> 8, height & 255,
    ))


def brightness_level(percent: int) -> int:
    """明るさ（0〜100%）をパネルの値（0 が最も明るく 255 が最も暗い）にする。"""
    if not 0 <= percent <= 100:
        raise ValueError(f"明るさは 0〜100: {percent}")
    return int(255 - percent * 255 / 100)


def to_rgb565le(image: Image.Image) -> bytes:
    raw = image.convert("RGB").tobytes()
    out = bytearray(len(raw) // 3 * 2)
    j = 0
    for i in range(0, len(raw), 3):
        value = ((raw[i] & 0xF8) << 8) | ((raw[i + 1] & 0xFC) << 3) | (raw[i + 2] >> 3)
        out[j] = value & 0xFF
        out[j + 1] = value >> 8
        j += 2
    return bytes(out)


def changed_regions(before: Image.Image, after: Image.Image) -> list[tuple[int, int, int, int]]:
    """2 枚の画像で違う所を囲む長方形（左・上・右・下。右と下は含まない）。

    幅が 32 画素の倍数の区画で調べ、横に続く区画と、同じ幅で縦に続く区画を 1 つにまとめる。
    """
    channels = ImageChops.difference(before, after).split()
    difference = ImageChops.lighter(ImageChops.lighter(channels[0], channels[1]), channels[2])
    width, height = after.size
    done, open_runs = [], {}
    for top in range(0, height, TILE_HEIGHT):
        bottom = min(top + TILE_HEIGHT, height)
        runs, start = set(), None
        for left in range(0, width + TILE_WIDTH, TILE_WIDTH):
            changed = left < width and difference.crop((left, top, left + TILE_WIDTH, bottom)).getbbox() is not None
            if changed and start is None:
                start = left
            elif not changed and start is not None:
                runs.add((start, left))
                start = None
        for run in [run for run in open_runs if run not in runs]:
            done.append((run[0], open_runs.pop(run), run[1], top))
        for run in runs:
            open_runs.setdefault(run, top)
    done += [(left, top, right, height) for (left, right), top in open_runs.items()]
    return sorted(done, key=lambda r: (r[1], r[0]))


def _libusb_backend():
    import usb.backend.libusb1 as libusb1

    for path in LIBUSB_CANDIDATES:
        if os.path.exists(path):
            backend = libusb1.get_backend(find_library=lambda _name, p=path: p)
            if backend is not None:
                return backend
    backend = libusb1.get_backend()
    if backend is None:
        raise RuntimeError("libusb が見つかりません（brew install libusb）")
    return backend


def location_id(bus: int, ports) -> int:
    """macOS の USB の位置（``system_profiler`` の Location ID）。

    上の 8 ビットがバス、続く 4 ビットずつがハブの端子の番号（根元から）。libusb はバスを Location ID の
    上の 8 ビットから、端子の番号を 4 ビットずつから作るので、逆に組み立てると同じ値になる
    （2026-10-15 にこの Mac の 17 台で ``ioreg -p IOUSB`` と一致することを確かめた）。
    """
    value = bus << 24
    for depth, port in enumerate(ports or ()):
        value |= port << (20 - 4 * depth)
    return value


def find_devices(location: int | None = None) -> list:
    """3.5 インチ（``1a86:5722``）を探す。``location`` を渡すと、その位置の 1 台だけ。

    同じ機種を 2 台つなぐと、USB の ID もシリアル番号（``USB35INCHIPSV2``）も同じなので、位置で見分ける。
    """
    import usb.core

    devices = list(usb.core.find(find_all=True, idVendor=VID, idProduct=PID, backend=_libusb_backend()))
    if location is not None:
        devices = [d for d in devices if location_id(d.bus, d.port_numbers) == location]
    return devices


class UsbTransport:
    """1 回の ``write`` が 1 回の USB 転送になる送信路。"""

    def __init__(self, device):
        self.device = device

    @classmethod
    def open(cls, location: int | None = None) -> "UsbTransport":
        import usb.core
        import usb.util

        devices = find_devices(location)
        if not devices:
            where = "" if location is None else f"（位置 0x{location:08x}）"
            raise DeviceNotFound(f"{VID:04x}:{PID:04x}{where} が接続されていません")
        device = devices[0]
        try:
            device.set_configuration()
        except usb.core.USBError:
            pass  # 構成済み
        try:
            if device.is_kernel_driver_active(INTERFACE):
                device.detach_kernel_driver(INTERFACE)
        except (NotImplementedError, usb.core.USBError):
            pass
        usb.util.claim_interface(device, INTERFACE)
        return cls(device)

    def write(self, data: bytes) -> None:
        sent = self.device.write(EP_OUT, data, timeout=WRITE_TIMEOUT_MS)
        if sent != len(data):  # 時間切れで一部だけ送れたとき、pyusb は例外を出さずに送れた長さを返す
            raise IncompleteWrite(f"{len(data)} バイトのうち {sent} バイトしか送れませんでした")

    def close(self) -> None:
        import usb.util

        try:
            usb.util.release_interface(self.device, INTERFACE)
        finally:
            usb.util.dispose_resources(self.device)


class TuringRevA:
    def __init__(self, transport, flipped: bool = False, portrait: bool = False):
        """``portrait`` は縦置き（320×480）。``flipped`` は上下（縦置きでは天地）を逆にする。"""
        self.transport = transport
        if portrait:
            self.orientation = Orientation.REVERSE_PORTRAIT if flipped else Orientation.PORTRAIT
            self.width, self.height = NATIVE_WIDTH, NATIVE_HEIGHT
        else:
            self.orientation = Orientation.REVERSE_LANDSCAPE if flipped else Orientation.LANDSCAPE
            self.width, self.height = NATIVE_HEIGHT, NATIVE_WIDTH
        self.shown: Image.Image | None = None  # いまパネルに出ている画像。分からないときは None（次は全画面を送る）
        self.partial_updates = 0

    def _send_pixels(self, frame: bytes) -> None:
        for start in range(0, len(frame), CHUNK):
            self.transport.write(frame[start:start + CHUNK])

    def resync(self) -> None:
        """前のプロセスが画素の途中で止まっていても、数え残しを埋めて同期を戻す。

        パネルは DISPLAY_BITMAP の後、幅×高さ分の画素を数え終えるまで、届いたものを
        すべて画素として扱う。全画面分の黒を送れば、どの数え残しでも埋まる。
        同期していた場合は、画面が黒くなるだけである。
        """
        self.transport.write(encode_command(Command.DISPLAY_BITMAP, 0, 0, NATIVE_WIDTH - 1, NATIVE_HEIGHT - 1))
        self._send_pixels(bytes(NATIVE_WIDTH * NATIVE_HEIGHT * 2))

    def initialize(self, brightness: int) -> None:
        """同期を戻し、向きを決めて、画面を点ける。

        前のプロセスが終わるときに SCREEN_OFF で消しているので、SCREEN_ON も送る
        （消した後に明るさの命令だけで点くかは確かめていない。2026-10-17）。
        """
        self.shown = None
        self.resync()
        self.transport.write(encode_orientation(self.orientation))
        self.unblank(brightness)

    def set_brightness(self, percent: int) -> None:
        self.transport.write(encode_command(Command.SET_BRIGHTNESS, brightness_level(percent)))

    def show_frame(self, frame: bytes) -> None:
        if len(frame) != self.width * self.height * 2:
            raise ValueError(f"画素数が合いません: {len(frame)} バイト")
        self.transport.write(encode_command(Command.DISPLAY_BITMAP, 0, 0, self.width - 1, self.height - 1))
        self._send_pixels(frame)

    def show(self, image: Image.Image) -> None:
        if image.size != (self.width, self.height):
            raise ValueError(f"画像の大きさが合いません: {image.size}")
        image = image.convert("RGB")
        regions = self._regions(image)
        self.shown = None  # 途中で失敗したら、何が出ているか分からない
        if regions is None:
            self.show_frame(to_rgb565le(image))
            self.partial_updates = 0
        else:
            for left, top, right, bottom in regions:
                self.transport.write(encode_command(Command.DISPLAY_BITMAP, left, top, right - 1, bottom - 1))
                self._send_pixels(to_rgb565le(image.crop((left, top, right, bottom))))
            self.partial_updates += 1
        self.shown = image

    def _regions(self, image: Image.Image) -> list[tuple[int, int, int, int]] | None:
        """送る区画。全画面を送るときは None。"""
        if self.shown is None or self.partial_updates >= FULL_FRAME_EVERY:
            return None
        regions = changed_regions(self.shown, image)
        area = sum((right - left) * (bottom - top) for left, top, right, bottom in regions)
        return None if area > FULL_FRAME_RATIO * self.width * self.height else regions

    def blank(self) -> None:
        """画面を消す（SCREEN_OFF。バックライトも消えることを 2026-10-15 に実機で確かめた）。"""
        self.shown = None  # 点けた後は全画面を送り直す
        self.transport.write(encode_command(Command.SCREEN_OFF))

    def unblank(self, brightness: int) -> None:
        """画面を点ける。表示は呼び出し側が送り直す。"""
        self.transport.write(encode_command(Command.SCREEN_ON))
        self.set_brightness(brightness)

    def close(self) -> None:
        self.transport.close()
