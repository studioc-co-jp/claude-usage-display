"""コマンドライン。

    python -m claude_usage_display preview [-o out.png] [--demo]  画像だけ作る（ディスプレイ不要）
    python -m claude_usage_display probe                          ディスプレイの USB 情報を出す
    python -m claude_usage_display test-pattern                   向きと色の確認画面を出す
    python -m claude_usage_display run                            常駐して表示し続ける
    python -m claude_usage_display monitor                        サーバーの状態を表示し続ける（monitor.toml）
    python -m claude_usage_display local                          この Mac の状態を表示し続ける（local_monitor.py）

ディスプレイは、TURZX の 5.2 インチ（turzx_usb.py）を先に探し、無ければ 3.5 インチ（rev A、turing.py）を使う。
2 台を別々のプログラムに使うときは --device 3.5 / --device 5.2 で指定する。3.5 インチを 2 台使うときは、
USB の位置（--location。probe が出す）で分ける（ID もシリアル番号も同じため）。

run と preview に --gemini を付けると、Antigravity の Gemini の枠（antigravity.py）も下の段に出す。
--theme agents は、Codex（codex_cli.py）・Claude・Antigravity の週の枠を 3 つのリングで並べる（agents.py）。
--icons で、画面に出すアイコン（claude.png・codex.png など）のフォルダを指定する（ロゴはリポジトリに入れない）。
"""

from __future__ import annotations

import argparse
import faulthandler
import logging
import math
import os
import re
import signal
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image

from . import agents, gauge, local_monitor, monitor_screen, pace, render
from .antigravity import LABELS as GEMINI_LABELS
from .antigravity import AntigravityError, AntigravityReader
from .claude_cli import ClaudeReader
from .codex_cli import CodexError, CodexReader
from .presence import DEFAULT_AWAY_MINUTES, POLL_SECONDS, Presence
from .render import render_test_pattern
from .server_monitor import (Assessment, AwsReader, ConfigError, CounterValue, FetchError, Incident, MetricValue, MonitorConfig,
                             MonitorState, ServerStatus, acknowledge_line, assess, ended_acknowledgements,
                             load_config)
from .turing import PID, VID, DeviceNotFound, TuringRevA, UsbTransport, is_disconnected, location_id
from .turzx_usb import MODELS as TURZX_MODELS
from .turzx_usb import VID as TURZX_VID
from .turzx_usb import TurzxUsb, TurzxUsbTransport
from .usage import Meter, Snapshot, UsageError, fetch_snapshot, load_snapshot, meter_labels, save_snapshot

log = logging.getLogger("claude_usage_display")

DEVICE_RETRY_SECONDS = 10
SAVED_USAGE = Path.home() / "Library/Caches/claude-usage-display/usage.json"  # 最後に取れた利用枠の値（常駐だけが使う）
STUCK_SECONDS = 600  # 常駐の処理がこの秒数進まなければ、固まったとみなして終了する（launchd が起動し直す）
RETRY_SECONDS = 5  # 利用枠の取得で通信に失敗したとき、1 度だけすぐに取り直すまでの秒数
USAGE_INTERVAL = 300  # 利用枠の取得の間隔（秒）。2026-12-27 に 120 から延ばした（HTTP 429 を減らすため。docs/handover.md §4-43）
EXTRA_RETRY_SECONDS = 60  # Claude 以外の枠の取得に失敗したとき、1 度だけ、画面に出さずに取り直すまでの秒数
TRANSIENT_INTERVAL = 30  # 取り直しても通信できない間の、取得の間隔（秒）。次の取得まで待つと、戻った後も「通信できません」が残る
DEVICE_IDS ="・".join([f"{TURZX_VID:04x}:{pid:04x}" for pid in TURZX_MODELS] + [f"{VID:04x}:{PID:04x}"])

DEFAULT_THEME = "gauge"
SIZES = {"480x320": (480, 320), "1280x720": (1280, 720)}  # 3.5 インチと 5.2 インチ


DEVICES = ("auto", "3.5", "5.2")


def _location(text: str) -> int:
    """--location の値（16 進数。「0x00111000」も「00111000」も受け付ける）。"""
    try:
        value = int(text, 16)
    except ValueError:
        raise argparse.ArgumentTypeError(f"位置は 16 進数で書いてください（例: 0x00111000）: {text}") from None
    if not 0 <= value <= 0xFFFFFFFF:
        raise argparse.ArgumentTypeError(f"位置は 8 桁の 16 進数です（例: 0x00111000）: {text}")
    return value


def _logo_file(text: str) -> str:
    """--logo の値（画像のパス。``~`` を使える）を絶対パスにする。

    画像が無くても誤りにしない（無い間はロゴなしで描き、ログに残す。``MonitorRunner._watch_logo``）。Mac を
    再起動したときに画像が無いと、常駐が起動せず画面が止まるため（2026-11-15。docs/handover.md §4-36）。
    パスの書き間違いは、自動起動の登録のときに止める（scripts/install-launch-agent.sh）。
    """
    return str(Path(text).expanduser().resolve())


def _warn_missing_logo(config: MonitorConfig) -> None:
    """--preview で、ロゴの画像が無くロゴなしで描いたことを伝える。"""
    if config.logo_missing():
        print(f"ロゴの画像がありません（ロゴなしで描きました）: {config.logo}", file=sys.stderr)


def device_ids(device: str) -> str:
    """接続を待つときにログへ出す USB の ID。"""
    return {"3.5": f"{VID:04x}:{PID:04x}", "5.2": f"{TURZX_VID:04x}:" + "/".join(f"{p:04x}" for p in TURZX_MODELS)}.get(
        device, DEVICE_IDS)


def open_display(flipped: bool, device: str = "auto", portrait: bool = False,
                 location: int | None = None) -> TuringRevA | TurzxUsb:
    """つながっているディスプレイを開く。

    auto は TURZX の 5.2 インチを先に探し、無ければ 3.5 インチ（rev A）。2 台を別々のプログラムに使うときは、
    3.5 か 5.2 を指定する（auto のままだと、5.2 インチを外したときに、もう一方のプログラムの 3.5 インチを取りに行く）。
    3.5 インチを 2 台使うときは、``location``（USB の位置）でどちらかを選ぶ（ID もシリアル番号も同じため）。
    """
    if location is not None:
        return TuringRevA(UsbTransport.open(location), flipped=flipped, portrait=portrait)
    if device != "3.5":
        try:
            transport, pid = TurzxUsbTransport.open()
        except DeviceNotFound:
            if device == "5.2":
                raise
        else:
            return TurzxUsb(transport, pid, flipped=flipped, portrait=portrait)
    return TuringRevA(UsbTransport.open(), flipped=flipped, portrait=portrait)


def fit_to(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    """大きさの違う画面へ、縦横比を保って拡大・縮小し、黒地の中央に置く。

    横棒の画面（480×320 だけ）を 5.2 インチ（1280×720）に出すときに使う。
    """
    if image.size == size:
        return image
    scale = min(size[0] / image.width, size[1] / image.height)
    resized = image.resize((round(image.width * scale), round(image.height * scale)), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", size)
    canvas.paste(resized, ((size[0] - resized.width) // 2, (size[1] - resized.height) // 2))
    return canvas


def _classic(snapshot, now, status=None, labels=("5時間", "週次", "Fable週次"), size=SIZES["480x320"], icons=None):
    """横棒の画面は 480×320 だけなので、ほかの大きさの画面には拡大して中央に置く。アイコンは出さない（``icons`` は使わない）。"""
    return fit_to(render.render(snapshot, now, status, labels), size)


# 画面のデザイン。classic は最初に作った横棒の画面。pace は利用枠の 2 つ（いまは Fable週次・週次）を太い横棒で出す
# 5.2 インチ向けの画面（2026-11-03）。agents は Codex・Claude・Antigravity の週の枠を並べる画面（2027-01-03）。どれも size=(幅, 高さ) を受け取る
THEMES = {"gauge": gauge.render, "classic": _classic, "pace": pace.render, "agents": agents.render}


# 利用枠の値の取り方。cli は Claude Code 自身のコマンド（claude_cli.py）。api は公式に説明されていない API を、ログイン用の
# トークンで直接呼ぶ（2026-12-27 まで使っていた。docs/handover.md §4-44）
SOURCES = ("cli", "api")


def _fetch_usage(args, reader: ClaudeReader) -> Snapshot:
    return fetch_snapshot(args.model) if args.source == "api" else reader.fetch(args.model)


def _demo_snapshot(now: datetime, model: str) -> Snapshot:
    return Snapshot((
        Meter("5時間", 26, now + timedelta(hours=1, minutes=5)),
        Meter("週次", 84, now + timedelta(days=6, hours=17)),
        Meter(f"{model}週次", 93, now + timedelta(days=6, hours=17)),
    ), now)


def _demo_gemini(now: datetime) -> Snapshot:
    return Snapshot((
        Meter("Gemini 5時間", 12, now + timedelta(hours=2, minutes=5)),
        Meter("Gemini 週次", 38, now + timedelta(days=3, hours=3)),
    ), now - timedelta(minutes=4))


def _demo_codex(now: datetime) -> Snapshot:
    return Snapshot((Meter("週次", 62, now + timedelta(days=3, hours=14)),), now)


def _fetch_extra(name: str, fetch) -> tuple[Snapshot | None, str | None]:
    """Claude 以外の枠を 1 度だけ取る（preview 用）。値か、失敗の理由を返す。"""
    try:
        return fetch(), None
    except (AntigravityError, CodexError) as e:
        print(f"{name} の取得に失敗しました: {_with_detail(e)}", file=sys.stderr)
        return None, e.message


def cmd_preview(args) -> int:
    now = datetime.now(timezone.utc)
    size = SIZES[args.size]
    labels = meter_labels(args.model)
    snapshot = status = None
    if args.demo:
        snapshot = _demo_snapshot(now, args.model)
    else:
        try:
            snapshot = _fetch_usage(args, ClaudeReader())
        except UsageError as e:
            status = e.message
            print(f"取得に失敗しました: {e.message}", file=sys.stderr)
    three = args.theme == "agents"
    gemini = codex = (None, None)
    if args.gemini or three:
        gemini = (_demo_gemini(now), None) if args.demo else _fetch_extra("Gemini", AntigravityReader(args.agy).fetch)
    if three:
        codex = (_demo_codex(now), None) if args.demo else _fetch_extra("Codex", CodexReader(args.codex).fetch)
    icons = gauge.load_icons(args.icons) if args.icons else {}
    if args.gemini:
        image = gauge.render_with_gemini(snapshot, gemini[0], now, status, gemini[1], labels, GEMINI_LABELS,
                                         size=size, icons=icons)
    elif three:
        image = agents.render(snapshot, now, status, size=size, icons=icons, codex=codex[0], gemini=gemini[0],
                              codex_status=codex[1], gemini_status=gemini[1])
    else:
        image = THEMES[args.theme](snapshot, now, status, labels, size=size, **({"icons": icons} if icons else {}))
    image.save(args.output)
    print(args.output)
    return 0


def _describe(device) -> None:
    import usb.core
    import usb.util

    for field in ("manufacturer", "product", "serial_number"):
        try:
            print(f"  {field}: {usb.util.get_string(device, getattr(device, 'i' + field.title().replace('_', '')))}")
        except (ValueError, usb.core.USBError, NotImplementedError) as e:
            print(f"  {field}: 取得できません（{e}）")
    for config in device:
        print(f"  configuration {config.bConfigurationValue}")
        for interface in config:
            try:
                attached = device.is_kernel_driver_active(interface.bInterfaceNumber)
            except (NotImplementedError, usb.core.USBError) as e:
                attached = f"不明（{e}）"
            print(f"    interface {interface.bInterfaceNumber} class=0x{interface.bInterfaceClass:02x} "
                  f"kernel_driver={attached}")
            for endpoint in interface:
                kind = usb.util.endpoint_type(endpoint.bmAttributes)
                direction = "IN" if usb.util.endpoint_direction(endpoint.bEndpointAddress) else "OUT"
                print(f"      endpoint 0x{endpoint.bEndpointAddress:02x} {direction} type={kind} "
                      f"max_packet={endpoint.wMaxPacketSize}")


def cmd_probe(args) -> int:
    import usb.core

    from .turing import _libusb_backend

    known = {(VID, PID): "3.5 インチ（rev A）"}
    known.update({(TURZX_VID, pid): f"TURZX {name}" for pid, (name, _w, _h) in TURZX_MODELS.items()})
    # 同じ機種名でも中身の世代が違う個体があるため（docs/handover.md §4-9）、知らない ID も一覧に出す
    devices = list(usb.core.find(find_all=True, backend=_libusb_backend(),
                                 custom_match=lambda d: d.idVendor in (VID, TURZX_VID)))
    if not devices:
        print(f"{VID:04x}:xxxx・{TURZX_VID:04x}:xxxx の機器は接続されていません")
        return 1
    for device in devices:
        name = known.get((device.idVendor, device.idProduct), "対応していない ID")
        print(f"{device.idVendor:04x}:{device.idProduct:04x} {name} bus={device.bus} address={device.address} "
              f"位置 0x{location_id(device.bus, device.port_numbers):08x}")
        _describe(device)
    found = {(d.idVendor, d.idProduct) for d in devices} & known.keys()
    if not found:
        print("対応している ID の機器がありません")
        return 1
    failed = False
    # 2 台をつないでいると、片方はもう一方の常駐が使っていて確保できない。それでも残りの機器を確かめる。
    # 3.5 インチは同じ ID の 2 台がありうるので、位置ごとに確かめる（--location に書く値）
    targets = [(TURZX_VID, pid, None) for vid, pid in sorted(found) if vid == TURZX_VID]
    targets += [(VID, PID, location_id(d.bus, d.port_numbers)) for d in devices if (d.idVendor, d.idProduct) == (VID, PID)]
    for vid, pid, location in targets:
        label = known[(vid, pid)] + ("" if location is None else f"（位置 0x{location:08x}）")
        try:
            if vid == TURZX_VID:
                TurzxUsbTransport.open()[0].close()
            else:
                UsbTransport.open(location).close()
            print(f"{label}: インターフェースを確保できました")
        except Exception as e:  # noqa: BLE001 - 原因をそのまま見せる
            print(f"{label}: インターフェースを確保できません: {e!r}")
            failed = True
    return 1 if failed else 0


def cmd_test_pattern(args) -> int:
    display = open_display(args.flip, args.device, args.portrait, args.location)
    try:
        display.initialize(args.brightness)
        display.show(render_test_pattern((display.width, display.height)))
    finally:
        if isinstance(display, TurzxUsb):  # 応答の形を実機で確かめるため、届いた応答をそのまま見せる
            for command, response in display.history:
                print(f"命令 {command} の応答: {response[:16].hex(' ')}")
        display.close()
    print("確認画面を送りました。左上に赤と「左上」が見えれば向きは正しいです。")
    return 0


def _duration(elapsed: timedelta) -> str:
    seconds = max(0, round(elapsed.total_seconds()))
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours} 時間 {minutes} 分"
    return f"{minutes} 分 {seconds} 秒" if minutes else f"{seconds} 秒"


def _with_detail(error) -> str:
    """ログに残す失敗の説明（画面に出す文言と、あれば補足）。"""
    detail = getattr(error, "detail", None)
    return f"{error.message}（{detail}）" if detail else error.message


class _Stopping(BaseException):
    """取得の途中で終了の合図を受けた（取得の処理の ``except Exception`` に捕まらないよう、BaseException にする）。"""


class _Watchdog:
    """常駐の処理が固まったら、プロセスを終える見張り。

    launchd の KeepAlive は、プロセスが終わったときしか起動し直さない。USB や OS の呼び出しから戻らないと、古い画面を
    出したまま止まり続ける。時間は ``time.monotonic``（macOS では、スリープの間は進まない）で数えるので、スリープや
    時計の変更では働かない。
    """

    def __init__(self, limit: float = STUCK_SECONDS):
        self.limit = limit
        self.beat_at = time.monotonic()

    def beat(self) -> None:
        self.beat_at = time.monotonic()

    def start(self) -> None:
        self.beat()
        threading.Thread(target=self._watch, name="watchdog", daemon=True).start()

    def _watch(self) -> None:
        while time.monotonic() - self.beat_at <= self.limit:
            time.sleep(min(30, self.limit / 4))
        log.error("処理が %d 分以上進まないので、終了して起動し直します。止まっていた場所:", self.limit // 60)
        faulthandler.dump_traceback()  # どこで止まったかをログ（標準エラー）に残す
        os._exit(1)  # 固まった処理は待たない


class _Resident:
    """3 つの常駐の共通部分: ディスプレイの接続と操作の失敗の扱い、席を離れている間の消灯（焼き付き対策）。"""

    def _setup_display(self) -> None:
        self.display: TuringRevA | TurzxUsb | None = None
        self.last_frame: bytes | None = None
        self.waiting_logged = False
        self.open_error: str | None = None
        self.send_error: str | None = None
        self.failures = 0  # ディスプレイへの操作が続けて失敗した回数
        self.interruptible = False  # 終了の合図で、いまの処理を打ち切ってよいか（取得の間だけ）
        self.watchdog = _Watchdog()
        self.presence = Presence(getattr(self.args, "away_minutes", 0))
        self.blanked = False

    def _connect(self) -> bool:
        try:
            display = open_display(self.args.flip, self.args.device, getattr(self.args, "portrait", False),
                                   getattr(self.args, "location", None))
        except DeviceNotFound:
            if not self.waiting_logged:
                log.info("ディスプレイの接続を待っています（%s）", device_ids(self.args.device))
                self.waiting_logged = True
            return False
        except Exception as e:  # noqa: BLE001
            # 権限不足などは 10 秒ごとに繰り返すため、内容が変わったときだけ記録する
            if repr(e) != self.open_error:
                log.exception("ディスプレイを開けません")
                self.open_error = repr(e)
            return False
        try:
            display.initialize(self.args.brightness)
        except Exception as e:  # noqa: BLE001
            if repr(e) != self.open_error:
                log.exception("ディスプレイの初期化に失敗しました")
                self.open_error = repr(e)
            self._close(display)
            return False
        if self.failures <= 1:  # 接続はできるのに操作が失敗し続けるときは、繰り返し残さない
            log.info("ディスプレイに接続しました")
        self.display = display
        self.last_frame = None
        self.waiting_logged = False
        self.open_error = None
        self.blanked = False  # 初期化で明るさが戻っている
        return True

    @staticmethod
    def _close(display: TuringRevA | TurzxUsb) -> None:
        try:
            display.close()
        except Exception:  # noqa: BLE001
            pass

    def _operate(self, action) -> bool:
        """ディスプレイへの操作。失敗したら閉じて、接続を待つ状態に戻す。

        1 度の失敗ではすぐに接続し直す。接続はできるのに操作だけが失敗し続けるときは、間を空け、同じ失敗は 1 度だけ
        記録する（空けないと、接続と失敗を休みなく繰り返す）。
        """
        try:
            action()
            if self.failures > 1:
                log.info("ディスプレイへ送れるようになりました")
            self.failures, self.send_error = 0, None
            return True
        except Exception as e:  # noqa: BLE001
            self.failures += 1
            if repr(e) != self.send_error:
                self.send_error = repr(e)
                if is_disconnected(e):  # 抜いただけなので、トレースバックは残さない
                    log.warning("ディスプレイが外れました。接続を待ちます")
                else:
                    log.exception("送信に失敗しました。接続し直します")
            self._close(self.display)
            self.display = None
            if self.failures > 1:
                self.stop.wait(DEVICE_RETRY_SECONDS)
            return False

    def request_stop(self, signum, _frame) -> None:
        """SIGTERM・SIGINT を受けたとき。

        送信中に止めるとパネルの同期が崩れるため、ふだんは合図だけ立てる。取得の間はすぐに打ち切る（通信が切れていると
        数十秒かかり、launchd の待ち時間の 20 秒を超えると強制終了され、画面を消せない）。
        """
        log.info("終了の合図を受けました（%s）", signal.Signals(signum).name)
        self.stop.set()
        if self.interruptible:
            self.interruptible = False
            raise _Stopping

    def _interruptibly(self, action) -> None:
        """取得など、途中で止めてよい処理を実行する。終了の合図を受けたら打ち切る。"""
        try:
            self.interruptible = True
            if not self.stop.is_set():  # 合図は 1 度しか来ない。送信中に受けていたら、取得を始めない
                action()
        except _Stopping:
            pass
        finally:
            self.interruptible = False

    def _blank(self) -> bool:
        if self.blanked:
            return True
        if not self._operate(self.display.blank):
            return False
        log.info("席を離れたので消灯しました（無操作 %g 分）", self.presence.away_after / 60)
        self.blanked = True
        return True

    def _unblank(self, reason: str) -> bool:
        if not self.blanked:
            return True
        if not self._operate(lambda: self.display.unblank(self.args.brightness)):
            return False
        log.info("%sので点灯しました", reason)
        self.blanked = False
        self.last_frame = None  # 送り直す
        return True

    def _shutdown(self) -> None:
        """画面を消してから閉じる（2026-10-17 ユーザーが決定）。

        2026-10-16 に利用枠の常駐が止まったまま（登録が ``run --help`` に置き換わった）、5.2 インチは最後の画面を
        一晩出し続け、席を離れたときの消灯も効かなかった。強制終了（SIGKILL）や異常終了では消せない。
        """
        if self.display is None:
            return
        try:
            if not self.blanked:
                self.display.blank()
        except Exception as e:  # noqa: BLE001
            if not is_disconnected(e):  # 外れていれば、消す必要も無い
                log.exception("終わる前に画面を消せませんでした")
        self._close(self.display)
        self.display = None

    def _wait(self, seconds: float, wake=None) -> None:
        """``seconds`` 待つ。消灯を使うときは、その間も ``wake``（既定は席を離れたか）を確かめ、真になったら待つのをやめる。"""
        wake = (wake or self.presence.away) if self.presence.enabled else (lambda: False)
        step = POLL_SECONDS if self.presence.enabled else 30
        end = time.monotonic() + seconds
        while not self.stop.is_set():
            left = end - time.monotonic()
            if left <= 0:
                return
            self.stop.wait(min(left, step))
            self.watchdog.beat()
            if wake():
                return


class _Extra:
    """Claude 以外の枠（Antigravity の Gemini・Codex）の取得。Claude とは別の間隔で取る。"""

    def __init__(self, name: str, reader, interval: float):
        self.name, self.reader, self.interval = name, reader, interval
        self.snapshot: Snapshot | None = None
        self.status: str | None = None
        self.next_fetch = 0.0
        self.retried = False  # 失敗の後、画面に出さない取り直しを済ませたか（取得が戻るまで 1 度だけ）

    def due(self) -> bool:
        return time.monotonic() >= self.next_fetch

    def fetch(self) -> None:
        try:
            self.snapshot = self.reader.fetch()
        except (AntigravityError, CodexError) as e:
            if e.permanent:
                log.warning("%s の取得に失敗しました: %s", self.name, _with_detail(e))
                log.warning("%s の取得をやめます（起動し直すまで）", self.name)
                self.status, self.next_fetch = e.message, math.inf
                return
            if not self.retried:
                self.retried = True
                log.info("%s を取得できないため %d 秒後に取り直します（%s）", self.name, EXTRA_RETRY_SECONDS, _with_detail(e))
                self.next_fetch = time.monotonic() + EXTRA_RETRY_SECONDS
                return
            if e.message != self.status:
                log.warning("%s の取得に失敗しました: %s", self.name, _with_detail(e))
            self.status = e.message
            self.next_fetch = time.monotonic() + min(self.interval, USAGE_INTERVAL)
            return
        if self.status:
            log.info("%s の取得が戻りました", self.name)
        self.status, self.retried = None, False
        self.next_fetch = time.monotonic() + self.interval


class Runner(_Resident):
    def __init__(self, args):
        self.args = args
        self.stop = threading.Event()
        self.snapshot: Snapshot | None = None
        self.status: str | None = None
        self.session_missing = False  # 応答に 5 時間の枠が無いか（ログに残すため）
        self.limits_seen: tuple[str, ...] | None = None  # 前回の応答の limits の枠の種類（変わったときだけ記録する）
        self.next_fetch = 0.0
        self.failed_since: datetime | None = None  # 取得に失敗し始めた時刻（戻ったときに止まっていた長さを記録する）
        self.retried = False  # 通信の失敗の後、すぐの取り直しを済ませたか（取得が戻るまで 1 度だけ）
        self.reader = ClaudeReader()
        self.saved = getattr(args, "saved_usage", None)
        self._restore()
        self.icons: dict[str, Image.Image] = {}
        self.icon_files: tuple | None = None  # 読んだときのアイコンのファイル（名前・更新の時刻・大きさ）
        self.icons_missing = False
        self._watch_icons()
        three = args.theme == "agents"
        self.codex = _Extra("Codex", CodexReader(getattr(args, "codex", None)), args.interval) if three else None
        # agy の実行に約 6 秒かかるので、Claude とは別の長い間隔で取る
        self.gemini = (_Extra("Gemini", AntigravityReader(getattr(args, "agy", None)), args.gemini_interval)
                       if three or getattr(args, "gemini", False) else None)
        self.extras = [extra for extra in (self.codex, self.gemini) if extra]
        self._setup_display()

    def _restore(self) -> None:
        """前回の常駐が最後に取った値から始める。取得の間隔（``interval``）も、その取得から数える。

        2026-12-25 に、起動し直しを 2 分以内（当時の間隔）に重ねたら最初の取得が HTTP 429 になり、値を持っていないので画面が
        「取得の間隔を空けています」だけになった。
        """
        self.snapshot = load_snapshot(self.saved, self.args.model) if self.saved else None
        if self.snapshot:
            age = (datetime.now(timezone.utc) - self.snapshot.fetched_at).total_seconds()
            self.next_fetch = time.monotonic() + max(0.0, self.args.interval - age)
            log.info("前回の値から始めます（%s 時点）", f"{self.snapshot.fetched_at.astimezone(render.JST):%H:%M:%S}")

    def _save(self) -> None:
        if not self.saved:
            return
        try:
            save_snapshot(self.saved, self.snapshot, self.args.model)
        except OSError as e:  # 保存できなくても、表示は続ける
            log.warning("利用枠の値を保存できません（%s）", type(e).__name__)
            self.saved = None  # 取得のたびに繰り返し残さない

    def _watch_icons(self) -> None:
        """アイコンのフォルダの中身が変わったときだけ、読み直す。フォルダが無くなったときと戻ったときは、ログに残す。

        2026-11-08 にアイコンのフォルダが消え、3 日後まで気づかなかった（docs/handover.md §4-35・§4-36）。2026-12-25 までは
        起動のときだけ読んでいて、戻した後に常駐の起動し直しが要った。
        """
        if not getattr(self.args, "icons", None):
            return
        try:
            files = tuple(sorted((p.name, s.st_mtime_ns, s.st_size) for p in Path(self.args.icons).glob("*.png")
                                 for s in (p.stat(),)))
        except OSError:  # 調べている間に消えた。次の回に見る
            return
        if files != self.icon_files:
            self.icons, self.icon_files = gauge.load_icons(self.args.icons), files
        missing = not Path(self.args.icons).is_dir()
        if missing and not self.icons_missing:
            log.warning("アイコンのフォルダがありません（アイコンなしで描きます）: %s", self.args.icons)
        elif not missing and self.icons_missing:
            log.info("アイコンのフォルダが戻りました: %s", self.args.icons)
        self.icons_missing = missing

    def _fetch_if_due(self) -> None:
        now = time.monotonic()
        if now < self.next_fetch:
            return
        try:
            self.snapshot = _fetch_usage(self.args, self.reader)
            if self.status and self.failed_since:
                log.info("取得が戻りました（%s から %s）", f"{self.failed_since:%H:%M:%S}",
                         _duration(datetime.now(render.JST) - self.failed_since))
            self.status = None
            self.failed_since = None
            self.retried = False
            self.next_fetch = now + self.args.interval
            self._watch_session(self.snapshot)
            self._save()
        except UsageError as e:
            if e.transient and not self.retried:
                # 1 度の失敗では見出しに出さず、すぐに取り直す。11-11〜12-23 の「通信できません」277 回のうち 227 回は、
                # 同じころに AWS からの取得（boto3 が中で取り直す）は切れていなかった（docs/handover.md §4-40）
                self.retried = True
                log.info("通信できないため %d 秒後に取り直します（%s）", RETRY_SECONDS, e.detail)
                self.next_fetch = time.monotonic() + RETRY_SECONDS
                return
            wait = (min(self.args.interval, TRANSIENT_INTERVAL) if e.transient
                    else max(self.args.interval, e.retry_after or 0))
            if self.failed_since is None:
                self.failed_since = datetime.now(render.JST)
            if e.rate_limited:  # 原因を絞り込めるよう、429 は続いても毎回、待ち時間とともに記録する
                retry_at = datetime.now(render.JST) + timedelta(seconds=wait)
                log.warning("取得の間隔を空けるよう求められました（%s。次の取得は %s）", e.detail, f"{retry_at:%H:%M:%S}")
            elif e.message != self.status:
                log.warning("取得に失敗しました: %s", _with_detail(e))
            self.status = e.message
            # Retry-After は応答の時点から数える。要求の前の now から数えると、応答にかかった分（429 で 1〜3 秒）だけ
            # 早く取りに行き、また 429 になって 2 分止まる（2026-10-21・10-26 に 4 回）
            self.next_fetch = time.monotonic() + wait

    def _watch_session(self, snapshot: Snapshot) -> None:
        """5 時間の枠が応答から無くなったときと戻ったときに、ログに残す。limits の枠の種類は、変わったときに記録する。

        2026-11-02 から見出しにも注意（「5時間の枠がなくなりました」）を出していたが、Ultra で枠が消えたのを確かめた後、
        ユーザーの指示で見出しには出さないことにした（2026-11-04。Max に戻れば枠も戻る。docs/handover.md §4-28）。
        """
        if snapshot.limits != self.limits_seen:
            log.info("利用枠の種類: %s", "、".join(snapshot.limits) or "なし")
            self.limits_seen = snapshot.limits
        missing = snapshot.meters[0].percent is None
        if missing and not self.session_missing:
            log.warning("5 時間の枠が応答にありません")
        elif not missing and self.session_missing:
            log.info("5 時間の枠が応答に戻りました")
        self.session_missing = missing

    def _fetch_extra_if_due(self) -> None:
        """時刻の来た枠を 1 つだけ取る（続けて取ると、席に戻ったときに画面の描き直しが遅れる。残りは次の回に取る）。"""
        for extra in self.extras:
            if extra.due():
                extra.fetch()
                return

    def _draw(self, size: tuple[int, int]) -> Image.Image:
        now = datetime.now(timezone.utc)
        snapshot = render.current(self.snapshot, now)
        labels = meter_labels(self.args.model)
        gemini = render.current(self.gemini.snapshot, now) if self.gemini else None
        if self.codex:
            return agents.render(snapshot, now, self.status, size=size, icons=self.icons,
                                 codex=render.current(self.codex.snapshot, now), gemini=gemini,
                                 codex_status=self.codex.status, gemini_status=self.gemini.status)
        if self.gemini:
            return gauge.render_with_gemini(snapshot, gemini, now, self.status, self.gemini.status, labels,
                                            GEMINI_LABELS, size=size, icons=self.icons)
        extra = {"icons": self.icons} if self.icons else {}
        return THEMES[self.args.theme](snapshot, now, self.status, labels, size=size, **extra)

    def _seconds_to_wait(self) -> float:
        now = datetime.now()
        to_next_minute = 60 - now.second - now.microsecond / 1_000_000 + 0.5
        to_next_fetch = min([self.next_fetch] + [extra.next_fetch for extra in self.extras]) - time.monotonic()
        return max(1.0, min(to_next_minute, to_next_fetch))

    def loop(self) -> int:
        self.watchdog.start()
        while not self.stop.is_set():
            self.watchdog.beat()
            if self.display is None and not self._connect():
                self.stop.wait(DEVICE_RETRY_SECONDS)
                continue
            if self.presence.away():
                # 席を離れている間は、取得も描き直しもしない。戻ったら、止まっていた取得から始める
                if self._blank():
                    self.stop.wait(POLL_SECONDS)
                continue
            if not self._unblank("操作が戻った"):
                continue
            self._interruptibly(self._fetch_if_due)
            self._interruptibly(self._fetch_extra_if_due)
            if self.stop.is_set():
                break
            self._watch_icons()
            image = self._draw((self.display.width, self.display.height))
            frame = image.tobytes()
            if frame != self.last_frame:
                if not self._operate(lambda: self.display.show(image)):
                    continue
                self.last_frame = frame
                if self.args.save_png:
                    image.save(self.args.save_png)
            self._wait(self._seconds_to_wait())
        self._shutdown()
        log.info("終了しました")
        return 0


def _demo_server_status(config, now: datetime, case: str) -> ServerStatus:
    """monitor --demo の見本の値。normal は正常、alert は CPU とサイトの異常、jobs はジョブの障害。"""
    values = {"normal": (23, 61, 47, 3), "alert": (92, 61, 47, 3), "jobs": (23, 61, 47, 3)}[case]
    incidents = {
        "normal": (),
        "alert": (Incident("http", "top", "HTTP 503（期待 200）", now - timedelta(minutes=3)),),
        "jobs": (Incident("job", "nightly-backup", "直近の実行が失敗", now - timedelta(hours=2)),
                 Incident("job", "daily-report", "直近の実行が失敗", now - timedelta(days=5))),
    }[case]
    # しきい値以上の値は、アラームと同じ回数（datapoints）続いているものとして描く
    metrics = tuple(MetricValue(spec, value, now - timedelta(minutes=1), spec.datapoints if value >= spec.threshold else 0)
                    for spec, value in zip(config.metrics, values))
    # 件数は、1 つ目に 8 時間前と 3 時間前の少しの件数（警報の条件には届かない）、ほかは 0 件
    counters = tuple(CounterValue(spec, tuple(float(index == 0 and hour in (15, 20)) for hour in range(24)),
                                  (False,) * 24, 0.0) for index, spec in enumerate(config.counters))
    return ServerStatus(metrics, MonitorState(incidents, now - timedelta(seconds=30)), now, counters)


class MonitorRunner(_Resident):
    """サーバーの状態を ``interval`` 秒ごとに取得し、変わったときだけ送る。

    席を離れている間は消灯するが、取得は続け、画面全体が赤になる異常のときは点灯して赤を出す
    （戻ったときに異常に気付けるように。2026-10-15 ユーザーが決定）。
    """

    def __init__(self, args, config, reader=None):
        self.args = args
        self.config = config
        self.reader = reader or AwsReader(config)
        self.stop = threading.Event()
        self.status: ServerStatus | None = None
        self.error: str | None = None
        self.alerts: tuple[str, ...] = ()
        self.warnings: tuple[str, ...] = ()
        self.acknowledged: tuple[str, ...] = ()
        self.assessment = None
        self.next_fetch = 0.0
        self.logo_missing = False
        self._watch_logo()
        self._setup_display()

    def _watch_logo(self) -> None:
        """ロゴの画像が無くなったときと戻ったときに、ログに残す。

        無い間も常駐は止めず、ロゴなしで描く（``monitor_screen._logo``）。2026-11-08 にアイコンのフォルダが消えたとき、
        常駐は起動のときに読んだ画像を出し続け、3 日後まで気づかなかった（2026-11-15。docs/handover.md §4-36）。
        """
        missing = self.config.logo_missing()
        if missing and not self.logo_missing:
            log.warning("ロゴの画像がありません（ロゴなしで描きます）: %s", self.config.logo)
        elif not missing and self.logo_missing:
            log.info("ロゴの画像が戻りました: %s", self.config.logo)
        self.logo_missing = missing

    def fetch(self) -> Assessment | None:
        try:
            self.status = self.reader.fetch()
            if self.error:
                log.info("取得が戻りました")
            self.error = None
        except FetchError as e:
            if e.message != self.error:
                log.warning("取得に失敗しました: %s", _with_detail(e))
            self.error = e.message
            if e.status is not None:  # 値と監視の状態の、片方だけは読めた
                self.status = e.status
        # 取得に失敗している間は、最後に取れた時点で判定する（この Mac の通信が切れただけで、値が古くなったことを
        # 「値が届いていません」「監視が止まっています」の赤にしないため。見出しにオレンジで失敗の理由を出す。
        # 2026-12-24 ユーザーが決定。docs/handover.md §4-40）
        today = datetime.now(timezone.utc)
        now = today if self.error is None or self.status is None else self.status.fetched_at
        assessment = assess(self.status, self.config, now, today) if self.status else None
        alerts = assessment.alerts if assessment else ()
        warnings = assessment.warnings if assessment else ()
        if alerts != self.alerts:
            if alerts:
                log.warning("アラート: %s", " / ".join(alerts))
            else:
                log.info("アラートが解消しました")
            self.alerts = alerts
        if warnings != self.warnings:
            log.info("見出しの注意: %s", " / ".join(warnings) or "なし")
            self.warnings = warnings
        acknowledged = assessment.acknowledged if assessment else ()
        if acknowledged != self.acknowledged:
            log.info("確認済みのため出さない障害: %s", " / ".join(acknowledged) or "なし")
            self.acknowledged = acknowledged
        return assessment

    def _update(self) -> None:
        self.assessment = self.fetch()

    def loop(self) -> int:
        self.watchdog.start()
        while not self.stop.is_set():
            self.watchdog.beat()
            if self.display is None and not self._connect():
                self.stop.wait(DEVICE_RETRY_SECONDS)
                continue
            if time.monotonic() >= self.next_fetch:
                self._interruptibly(self._update)
                if self.stop.is_set():
                    break
                self._watch_logo()
                self.next_fetch = time.monotonic() + self.args.interval
            red = self.assessment is not None and self.assessment.red
            away = self.presence.away()
            if away and not red:
                if self._blank():
                    self.stop.wait(min(POLL_SECONDS, max(0.0, self.next_fetch - time.monotonic())))
                continue
            if not self._unblank("異常が起きた（席を離れています）" if away else "操作が戻った"):
                continue
            image = self._render()
            frame = image.tobytes()
            if frame != self.last_frame:
                if not self._operate(lambda: self.display.show(image)):
                    continue
                self.last_frame = frame
            # 赤を出している間は、席を離れていても待つ（次の取得で異常が解けていれば消灯する）
            self._wait(max(0.0, self.next_fetch - time.monotonic()), wake=lambda: not red and self.presence.away())
        self._shutdown()
        log.info("終了しました")
        return 0

    def _render(self) -> Image.Image:
        # 5.2 インチ（1280×720）は、横置きの 2×2 を 2.25 倍で描く（2026-11-03）
        layout = monitor_screen.layout_for((self.display.width, self.display.height), self.args.portrait)
        return monitor_screen.render(self.status, self.assessment, self.config, self.error, layout=layout)


class LocalRunner(MonitorRunner):
    """この Mac の状態（local_monitor）を ``interval`` 秒ごとに読み、変わったときだけ送る。

    画面はサーバーの状態の画面の横置きと同じ。画面全体を赤にする異常は無く、異常は見出しにオレンジで出す。
    メモリの逼迫の段階とスワップの量は、変わったときにログへ残す（再起動するとスワップの記録が消え、
    いつ・どれだけ使ったかを後から追えなかったため。2026-10-15）。
    """

    def __init__(self, args, reader=None):
        super().__init__(args, _local_config(args), reader or local_monitor.LocalReader(args.ssd))
        self.note: str | None = None
        self.pressure: int | None = None
        self.swap_step: float | None = None
        self.read_error = False

    def fetch(self):
        try:
            reading = self.reader.fetch()
        except Exception:  # noqa: BLE001 - 読めない値があっても常駐は止めない（前回の値を残す）
            if not self.read_error:
                log.exception("この Mac の値を読めません")
                self.read_error = True
            self.error = "値を読めません"  # 前回の値を出し続ける。いつの値かは、monitor_screen が下に出す
            return self.assessment
        if self.read_error:
            log.info("この Mac の値を読めるようになりました")
            self.read_error = False
        self.error = None
        self.status, self.note = reading.status, reading.note
        swap_step = round(reading.swap / local_monitor.GIB * 2) / 2  # 0.5 GB 刻みで変わったときだけ残す
        if reading.pressure != self.pressure or swap_step != self.swap_step:
            log.info("メモリの逼迫の段階 %d、スワップ %.1f GB", reading.pressure, reading.swap / local_monitor.GIB)
            self.pressure, self.swap_step = reading.pressure, swap_step
        # スワップの量などの数字だけが変わったときは残さない（逼迫が続くと、毎分 1 行ずつ増えた。2026-12-25）
        # 単位の付いた数字だけを除く。ディスクの名前（backup と backup2）は区別する
        kinds = [[re.sub(r"[\d.]+(?= (?:GB|日))", "", w) for w in warnings] for warnings in (reading.warnings, self.warnings)]
        if kinds[0] != kinds[1]:
            log.info("見出しの注意: %s", " / ".join(reading.warnings) or "なし")
        self.warnings = reading.warnings
        return Assessment((), reading.warnings, frozenset())

    def _render(self) -> Image.Image:
        return monitor_screen.render(self.status, self.assessment, self.config, self.error, note=self.note)


def _local_config(args) -> MonitorConfig:
    """この Mac の状態の画面の設定。見出しの名前と、名前の左のロゴ（--logo。無ければ出さない）だけを持つ。

    注意（メモリ逼迫など）は、サーバーの状態の画面の large_alerts と同じく、見出しのロゴ・名前・時刻を出さず、
    見出しの行をまるごと使って大きく出す（2026-11-02 ユーザーの指示）。
    """
    return MonitorConfig(title=args.title, region="-", keychain_service="-", metrics=local_monitor.SPECS,
                         logo=getattr(args, "logo", None), large_alerts=True)


def cmd_local(args) -> int:
    args.device, args.portrait = "3.5", False  # 3.5 インチの横置きだけ（CPU の 2 行目が縦置きの区画に収まらないため）
    args.title = args.title or local_monitor.machine_name()
    if args.preview:
        now = datetime.now(timezone.utc)
        if args.demo:
            reading = local_monitor.build(local_monitor.demo_sample(args.demo, now), now)
        else:
            reading = local_monitor.LocalReader(args.ssd).fetch(now)
        config = _local_config(args)
        monitor_screen.render(reading.status, Assessment((), reading.warnings, frozenset()), config,
                              note=reading.note).save(args.preview)
        _warn_missing_logo(config)
        print(args.preview)
        return 0
    runner = LocalRunner(args)
    signal.signal(signal.SIGTERM, runner.request_stop)
    signal.signal(signal.SIGINT, runner.request_stop)
    return runner.loop()


def _print_incidents(config: MonitorConfig) -> int:
    """いま障害中の監視を、``[state.acknowledged]`` に書き写す形で出す。確認済みの行のうち、もう続いていないものも出す。"""
    try:
        status = AwsReader(config).fetch()
    except FetchError as e:
        print(f"取得に失敗しました: {e.message}", file=sys.stderr)
        return 1
    if status.monitor is None:
        print("設定に監視の状態ファイル（[state]）がありません", file=sys.stderr)
        return 2
    incidents = status.monitor.incidents
    print("# いま障害中の監視。確認済みにするものを monitor.toml の [state.acknowledged] に写し、常駐を再起動する")
    for incident in incidents:
        line = acknowledge_line(config, incident)
        mark = "（確認済み）" if config.acknowledges(incident) else ""
        print(f"{line}{mark}" if line else f"# {incident.key}: 始まった時刻が無いため確認済みにできません")
    if not incidents:
        print("# なし")
    for ended in ended_acknowledgements(config, incidents):
        print(f"# 確認済みの {ended.key}（{ended.since.astimezone(render.JST):%m-%d %H:%M} から）は続いていません。"
              "行を消してかまいません")
    return 0


def cmd_monitor(args) -> int:
    try:
        config = load_config(args.config)
    except ConfigError as e:
        print(e, file=sys.stderr)
        return 2
    if args.incidents:
        return _print_incidents(config)
    if args.preview:
        now = datetime.now(timezone.utc)
        error = None
        if args.demo:
            status = _demo_server_status(config, now, args.demo)
        else:
            try:
                status = AwsReader(config).fetch(now)
            except FetchError as e:
                status, error = None, e.message
                print(f"取得に失敗しました: {e.message}", file=sys.stderr)
        assessment = assess(status, config, now) if status else None
        size = (1280, 720) if args.device == "5.2" else (480, 320)  # --device 5.2 なら 5.2 インチの大きさで描く
        layout = monitor_screen.layout_for(size, args.portrait)
        monitor_screen.render(status, assessment, config, error, layout=layout).save(args.preview)
        _warn_missing_logo(config)
        print(args.preview)
        return 0
    runner = MonitorRunner(args, config)
    signal.signal(signal.SIGTERM, runner.request_stop)
    signal.signal(signal.SIGINT, runner.request_stop)
    return runner.loop()


def cmd_run(args) -> int:
    args.saved_usage = SAVED_USAGE
    runner = Runner(args)
    signal.signal(signal.SIGTERM, runner.request_stop)
    signal.signal(signal.SIGINT, runner.request_stop)
    return runner.loop()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="claude_usage_display", description="Claude Code の利用枠を表示する")
    parser.add_argument("--model", default="Fable", help="モデル別週次で表示するモデル名（既定: Fable）")
    sub = parser.add_subparsers(dest="command", required=True)

    preview = sub.add_parser("preview", help="画像だけ作る（ディスプレイ不要）")
    preview.add_argument("-o", "--output", default="preview.png")
    preview.add_argument("--demo", action="store_true", help="API を呼ばず見本の値で描く")
    preview.add_argument("--size", choices=SIZES, default="480x320",
                         help="画面の大きさ（既定: 480x320。1280x720 は 5.2 インチ）")
    preview.set_defaults(func=cmd_preview)

    theme_help = (f"画面のデザイン（既定: {DEFAULT_THEME}。classic は横棒の画面、"
                  "pace は利用枠の 2 つを太い横棒で出す 5.2 インチ向けの画面、"
                  "agents は Codex・Claude・Antigravity の週の枠を並べる画面）")
    preview.add_argument("--theme", choices=THEMES, default=DEFAULT_THEME, help=theme_help)

    def add_gemini_options(p) -> None:
        # 自動起動の登録ではコマンドの後ろにしかオプションを置けないので、後ろでも受ける（書かなければ前の値のまま）
        p.add_argument("--model", default=argparse.SUPPRESS, help="モデル別週次で表示するモデル名（既定: Fable）")
        p.add_argument("--gemini", action="store_true",
                       help="Antigravity の Gemini の枠も出す（下の段。ゲージ型の画面だけ）")
        p.add_argument("--agy", help="agy（Antigravity の CLI）のパス（既定: PATH と /opt/homebrew/bin などから探す）")
        p.add_argument("--codex", help="codex（Codex の CLI）のパス（既定: PATH と ChatGPT のアプリの中などから探す）")
        p.add_argument("--source", choices=SOURCES, default=SOURCES[0],
                       help="利用枠の値の取り方（既定: cli は Claude Code の claude -p /usage。api はログイン用のトークンで"
                            "利用枠の API を直接呼ぶ。README「規約上の位置づけ」を読んでから使う）")
        p.add_argument("--icons", help="画面に出すアイコン（claude.png・codex.png・antigravity.png・gemini.png）のフォルダ")

    add_gemini_options(preview)

    probe = sub.add_parser("probe", help="ディスプレイの USB 情報を出す")
    probe.set_defaults(func=cmd_probe)

    for name, func, help_text in (("test-pattern", cmd_test_pattern, "向きと色の確認画面を出す"),
                                  ("run", cmd_run, "常駐して表示し続ける"),
                                  ("monitor", cmd_monitor, "サーバーの状態を表示し続ける（monitor.toml）"),
                                  ("local", cmd_local, "この Mac の状態（CPU・メモリ・ディスク・SSD）を表示し続ける"
                                                       "（3.5 インチ・横置き）")):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--brightness", type=int, default=30, help="明るさ 0〜100（既定: 30）")
        p.add_argument("--flip", action="store_true", help="上下を反転する（ケーブルの向きに合わせる）")
        if name != "local":
            p.add_argument("--device", choices=DEVICES, default="auto",
                           help="使うディスプレイ（既定: auto は 5.2 インチを先に探す。2 台を使い分けるときは指定する）")
        p.add_argument("--location", type=_location,
                       help="3.5 インチを USB の位置で選ぶ（probe が出す「位置 0x…」。同じ 3.5 インチを 2 台つなぐときに使う）")
        p.set_defaults(func=func)
        if name == "run":
            p.add_argument("--interval", type=int, default=USAGE_INTERVAL, help="取得の間隔（秒、既定: %(default)s）")
            p.add_argument("--save-png", help="送った画像をこのパスにも保存する（確認用）")
            p.add_argument("--theme", choices=THEMES, default=DEFAULT_THEME, help=theme_help)
            add_gemini_options(p)
            p.add_argument("--gemini-interval", type=int, default=900,
                           help="Gemini の取得の間隔（秒、既定: 900。agy の実行に約 6 秒かかるため長めにする）")
        if name == "local":
            p.add_argument("--interval", type=int, default=60, help="取得の間隔（秒、既定: 60。CPU はこの間の平均）")
            p.add_argument("--title", help="見出しの名前（既定: 機種名。例: Mac mini）")
            p.add_argument("--logo", type=_logo_file,
                           help="見出しの名前の左に出すロゴの画像（白一色の PNG。既定: 出さない）")
            p.add_argument("--ssd", default="/Volumes/SSD",
                           help="4 つ目のリングに出す外付けのディスクの場所（既定: /Volumes/SSD）")
            p.add_argument("--preview", help="ディスプレイに送らず、画像をこのパスに保存して終わる")
            p.add_argument("--demo", choices=("normal", "warning"),
                           help="--preview で、この Mac を読まず見本の値で描く（warning はメモリの逼迫）")
        if name in ("run", "monitor", "local"):
            p.add_argument("--away-minutes", type=int, default=DEFAULT_AWAY_MINUTES,
                           help=f"キーボード・マウスをこの分数触らなければ消灯する（焼き付き対策。既定: {DEFAULT_AWAY_MINUTES}。0 で消灯しない）")
        if name in ("test-pattern", "monitor"):
            p.add_argument("--portrait", action="store_true", help="縦置き（320×480）で出す")
        if name == "monitor":
            p.add_argument("--config", default="monitor.toml", help="設定ファイル（既定: monitor.toml）")
            p.add_argument("--interval", type=int, default=60, help="取得の間隔（秒、既定: 60）")
            p.add_argument("--preview", help="ディスプレイに送らず、画像をこのパスに保存して終わる")
            p.add_argument("--demo", choices=("normal", "alert", "jobs"),
                           help="--preview で、AWS を呼ばず見本の値で描く")
            p.add_argument("--incidents", action="store_true",
                           help="いま障害中の監視を、確認済みにするとき monitor.toml に書き写す形で出して終わる")

    args = parser.parse_args(argv)
    if getattr(args, "interval", 60) < 60:
        parser.error("--interval は 60 秒以上にしてください")
    if getattr(args, "gemini_interval", 300) < 300:
        parser.error("--gemini-interval は 300 秒以上にしてください")
    if getattr(args, "gemini", False) and args.theme != "gauge":
        parser.error("--gemini はゲージ型の画面（--theme gauge）で使ってください")
    if getattr(args, "demo", None) and args.command in ("monitor", "local") and not args.preview:
        parser.error(f"{args.command} の --demo は --preview と一緒に使ってください")
    if getattr(args, "location", None) is not None and getattr(args, "device", "3.5") == "5.2":
        parser.error("--location は 3.5 インチを選ぶためのものです（--device 5.2 とは一緒に使えません）")
    if args.command == "monitor" and args.portrait and args.device == "5.2":
        parser.error("サーバーの状態の画面の縦置きは 3.5 インチだけです（--device 5.2 とは一緒に使えません）")
    if not 0 <= getattr(args, "away_minutes", 0) <= 1440:
        parser.error("--away-minutes は 0〜1440 にしてください")
    # 範囲外の値は接続した時点で初めて失敗し、run が初期化を繰り返し続けるため、ここで止める
    if not 0 <= getattr(args, "brightness", 0) <= 100:
        parser.error("--brightness は 0〜100 にしてください")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
