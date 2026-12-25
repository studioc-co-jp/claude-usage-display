"""この Mac の状態（CPU・メモリ・内蔵ディスク・外付けの SSD）の取得と、画面に出す値の組み立て。

``local`` コマンドが使う。画面はサーバーの状態の画面（``monitor_screen``）の横置きと同じ 2×2 で、リングの右の
下の行に、しきい値ではなく量を出す。設計の経緯と出典は ``docs/handover.md`` §4-15。

- どれも管理者権限なしで読み、WindowServer にも問い合わせない（``CGDisplayIsAsleep`` を問い合わせた直後に
  Mac が固まった件。§4-12）
- CPU: ``host_processor_info`` の CPU ごとの時間の差から、前回の取得からの平均を出す（1 分ごとに取れば 1 分の
  平均。一瞬の値だと短い山でも赤になるため）。高性能コアと高効率コアは、デバイスツリーの ``cluster-type``（P・E）で分ける
- メモリ: 使用率は、アクティビティモニタの「使用済みメモリ」と同じ、アプリ＋確保＋圧縮（``used_pages``）。2026-12-25 までは
  ``100 - kern.memorystatus_level`` だったが、アプリのメモリを空けられる分として除いた値で、使用率ではなかった
  （``docs/handover.md`` §4-42）。下の行に、使用量とスワップの量を出す
  リングの色は、使用率（80% からオレンジ・90% から赤）と ``kern.memorystatus_vm_pressure_level``
  （1 正常・2 警告・4 危険）の、重い方で決める（``memory_tint``。2026-12-25 ユーザーが決定）。段階だけで決めると、
  80% でも青だった。macOS の逼迫の判定は、圧縮されずに残るメモリの量で決まり、使用率を使っていないので、段階も残す
  （xnu ``osfmk/vm/vm_pageout.c`` の ``VM_PRESSURE_NORMAL_TO_WARNING``）
- ディスク・SSD: ``kCFURLVolumeAvailableCapacityForImportantUsageKey``（purge で空く見込みの分を含む空き。
  CoreFoundation の ``CFURL.h``）。スナップショットなど自動で空く分まで「使用中」に数えない（自動で空く分を
  使用中に数えると、足りているのに不足に見えるため。2026-12-24 ユーザーが決定）。スナップショットを消した直後は、
  macOS が計算し直すまで実際より低く出る（``docs/handover.md`` §4-39）
- 見出しの行: 普段は最後のバックアップの時刻（緑）。異常があればその内容（オレンジ）。異常は、メモリの逼迫
  （スワップの量を添える）・熱による性能の制限・内蔵 SSD の SMART・バックアップが古いこと
- メモリの逼迫を見出しに出すのは、段階 4（危険）か、段階 2（警告）でスワップの読み書きが続いているときだけ
  （``SWAP_ACTIVE``。2026-10-25 ユーザーが決めた）。32 GB の Mac で普段の作業をすると段階 2 は毎日出て
  （10-21〜24 に 1 日 3〜15 回）、そのたびに重くなっていたわけではなく、見出しの注意に慣れてしまうため。
  段階 2 だけのときはリングのオレンジ（macOS のアクティビティモニタの黄色と同じ判定）に任せる。
  読み書きの速さは ``host_statistics64`` の ``swapins`` と ``swapouts`` の、直前の取得からの差から出す。
  2026-12-24 からは、その状態が 5 分続いたときだけ出す（``SWAP_SUSTAINED``）。11-11〜12-23 は 1 日平均 23 回出て、
  約 6 割は 1 分以内に消えていた（ユーザーが決定。``docs/handover.md`` §4-40）
- 最後のバックアップの時刻は、バックアップ先のディスクのスナップショットの名前
  （``diskutil apfs listSnapshots`` の ``com.apple.TimeMachine.2026-10-16-062646.backup``。この Mac の時刻）から読む。
  読めなければ Time Machine の設定ファイル（``SnapshotDates``）から読む（launchd からはフルディスクアクセスが無く読めない）。
  バックアップ先は ``tmutil destinationinfo -X`` の MountPoint。どちらも launchd から読めることを 2026-10-16 に確かめた
  （``tmutil latestbackup`` はフルディスクアクセスが要る）。成功したバックアップだけがバックアップ先に残る。
  読み直すのは 5 分ごとと、バックアップが終わったときだけ（コマンドを 3 つ起動するため）
- バックアップ先が 2 台あるとき、片方だけが外れるかロックされても、もう片方の時刻が出続けて気付けなかった。
  直接つなぐバックアップ先が 1 台でも使えなければ、名前つきで見出しに出す（2026-12-24 ユーザーが決定）。
  つながっていても 1 台だけ失敗し続けることがあるので、3 日バックアップが無い先も出す（``DESTINATION_STALE``。
  2026-12-25 ユーザーが決定。Time Machine は 2 台を交互に使い、1 台の間隔は最長 52 時間だった。docs/handover.md §4-41）
"""

from __future__ import annotations

import ctypes
import logging
import os
import plistlib
import re
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from xml.parsers.expat import ExpatError

from .render import CRITICAL_AT, WARNING_AT
from .server_monitor import MetricSpec, MetricValue, ServerStatus

log = logging.getLogger("claude_usage_display")

JST = timezone(timedelta(hours=9))
# しきい値（2026-10-15 ユーザーが決めた）。メモリの色は memory_tint で決め、この 90 は使わない
SPECS = (MetricSpec("CPU", "local", "cpu", (), 80), MetricSpec("メモリ", "local", "memory", (), 90),
         MetricSpec("ディスク", "local", "disk", (), 90), MetricSpec("SSD", "local", "ssd", (), 90))
PRESSURE_TINT = {1: "normal", 2: "warning", 4: "critical"}  # kern.memorystatus_vm_pressure_level
# OSThermalNotification.h の macOS の段階（0 Nominal・1 Moderate・2 Heavy・3 Trapping・4 Sleeping）。Heavy から出す
THERMAL_WARNING = 2
BACKUP_STALE = timedelta(hours=36)  # 毎日のバックアップが 1 回抜けたら気付けるように
SMART_INTERVAL = 600  # 内蔵 SSD の SMART を読み直す間隔（秒）
TM_PLIST = "/Library/Preferences/com.apple.TimeMachine.plist"
GIB = 2 ** 30
# plist を読めないときの例外。途中で切れた XML は InvalidFileException ではなく ExpatError になる
PLIST_ERRORS = (plistlib.InvalidFileException, ExpatError, ValueError)
# 段階 2 の注意を出すスワップの読み書きの速さ（バイト/秒。直前の取得からの平均）。この Mac の起動後 7 日間の
# 平均は約 44 KB/秒（2026-10-25 の vm_stat）で、その約 20 倍。段階 2 でも読み書きが 0 のときは重くならなかった
SWAP_ACTIVE = 2 ** 20
SWAP_SUSTAINED = 300  # 段階 2 の注意は、その読み書きがこの秒数続いたら出す（サーバーの CPU の警報の「5 分」と同じ）
DESTINATION_STALE = timedelta(days=3)  # バックアップ先の 1 台だけがこれより古いときも、名前つきで注意を出す
BACKUP_INTERVAL = 300  # 最後のバックアップの時刻を読み直す間隔（秒）


@dataclass(frozen=True)
class Sample:
    """1 回の取得で読んだ値（画面に出す形にする前）。"""

    cpu: float | None
    performance: float | None  # 高性能コアの使用率の平均
    efficiency: float | None   # 高効率コアの使用率の平均
    memory: float              # 使用率
    memory_total: int          # バイト
    pressure: int              # kern.memorystatus_vm_pressure_level
    swap: int                  # 使用中のスワップ（バイト）
    disk: tuple[int, int] | None  # 全体・空き（バイト）
    ssd: tuple[int, int] | None
    thermal: int | None
    smart: str | None
    last_backup: datetime | None
    backup_running: bool = False
    backup_percent: float | None = None  # 0〜1
    swap_busy_seconds: float = 0  # 段階 2 以上で、スワップの読み書きが SWAP_ACTIVE 以上の状態が続いている秒数
    backup_times: tuple[tuple[str, datetime], ...] = ()  # バックアップ先ごとの（名前, 最後のバックアップの時刻）
    backup_missing: tuple[tuple[str, bool], ...] = ()  # つながっていないバックアップ先の（名前, ロックされているか）


@dataclass(frozen=True)
class LocalReading:
    status: ServerStatus
    note: str | None              # 異常が無いときの見出しの行（緑）
    warnings: tuple[str, ...]     # 異常（オレンジ。画面には先頭を出す）
    pressure: int
    swap: int


def capacity_text(total: int, free: int) -> str:
    """「327/494 GB」「1.6/4.0 TB」。スラッシュの前後に空白を入れない（左の列の区切り線を越えないように）。"""
    used = total - free
    if total >= 10 ** 12:
        return f"{used / 10 ** 12:.1f}/{total / 10 ** 12:.1f} TB"
    return f"{used / 10 ** 9:.0f}/{total / 10 ** 9:.0f} GB"


def backup_line(last: datetime | None, running: bool, percent: float | None, now: datetime,
                locked: bool = False) -> tuple[str | None, str | None]:
    """（普段の文言, 異常の文言）。どちらか一方だけを返す。"""
    if running:
        return (f"バックアップ中 {percent * 100:.0f}%" if percent is not None else "バックアップ中"), None
    if last is None:
        return None, "バックアップ先がロックされています" if locked else "バックアップの時刻を読めません"
    local = last.astimezone(JST)
    if now - last > BACKUP_STALE:
        days = (now.astimezone(JST).date() - local.date()).days
        return None, f"バックアップ {local.month}/{local.day}（{days} 日前）"
    clock = f"{local.hour}:{local.minute:02d}"
    if local.date() == now.astimezone(JST).date():
        return f"バックアップ {clock}", None
    return f"バックアップ {local.month}/{local.day} {clock}", None


def memory_tint(percent: float, pressure: int) -> str:
    """メモリのリングの色。使用率と macOS の逼迫の段階の、重い方。"""
    shown = round(percent)  # 画面の数字と同じ丸め方にする（「80」と出ているのに青、とならないように）
    if shown >= CRITICAL_AT or pressure >= 4:
        return "critical"
    return "warning" if shown >= WARNING_AT else PRESSURE_TINT.get(pressure, "normal")


def build(sample: Sample, now: datetime) -> LocalReading:
    """読んだ値を、画面の 4 つのリングと見出しの行にする。"""
    if sample.performance is not None and sample.efficiency is not None:
        cpu_detail = (f"性能 {sample.performance:.0f}%", f"効率 {sample.efficiency:.0f}%")
    else:
        cpu_detail = ()
    total_gib = sample.memory_total / GIB
    memory_detail = (f"{total_gib * sample.memory / 100:.1f}/{total_gib:.0f} GB",
                     f"Swap {sample.swap / GIB:.1f} GB")  # 「スワップ」では画面の右端（480）を越える

    def disk_metric(spec, pair, missing):
        if pair is None:
            return MetricValue(spec, None, now, None, (missing,))
        total, free = pair
        return MetricValue(spec, 100 * (total - free) / total, now, None, (capacity_text(total, free),))

    metrics = (MetricValue(SPECS[0], sample.cpu, now, None, cpu_detail),
               MetricValue(SPECS[1], sample.memory, now, None, memory_detail,
                           memory_tint(sample.memory, sample.pressure)),
               disk_metric(SPECS[2], sample.disk, "読めません"),
               disk_metric(SPECS[3], sample.ssd, "未接続"))
    note, backup_warning = backup_line(sample.last_backup, sample.backup_running, sample.backup_percent, now,
                                       any(locked for _, locked in sample.backup_missing))
    warnings = []
    if sample.pressure >= 4:
        warnings.append(f"メモリ危険　スワップ {sample.swap / GIB:.1f} GB")
    elif sample.pressure >= 2 and sample.swap_busy_seconds >= SWAP_SUSTAINED:
        warnings.append(f"メモリ逼迫　スワップ {sample.swap / GIB:.1f} GB")
    if sample.thermal is not None and sample.thermal >= THERMAL_WARNING:
        warnings.append("熱で性能を制限しています")
    if sample.smart not in (None, "Verified"):
        warnings.append(f"内蔵 SSD の SMART: {sample.smart}")
    if backup_warning:
        warnings.append(backup_warning)
    if sample.last_backup is not None or sample.backup_running:  # 時刻も読めないときは、上の注意にまとめる
        warnings += [f"{name} が{'ロックされています' if locked else 'つながっていません'}"
                     for name, locked in sample.backup_missing]
    if not backup_warning:  # どの先も古いときは、上の注意にまとめる
        warnings += [f"{name} のバックアップが {(now - at).days} 日ありません"
                     for name, at in sample.backup_times if now - at > DESTINATION_STALE]
    return LocalReading(ServerStatus(metrics, None, now), note, tuple(warnings), sample.pressure, sample.swap)


def demo_sample(case: str, now: datetime) -> Sample:
    """local --preview --demo の見本の値。normal は正常、warning はメモリの逼迫。"""
    backup = now.astimezone(JST).replace(hour=8, minute=33, second=0, microsecond=0)
    if backup > now:
        backup -= timedelta(days=1)
    warning = case == "warning"
    return Sample(cpu=33, performance=22, efficiency=40, memory=78 if warning else 44, memory_total=32 * GIB,
                  pressure=2 if warning else 1, swap=round(4.2 * GIB) if warning else 0,
                  disk=(494_384_795_648, 167_220_789_603), ssd=(4_000_109_887_488, 2_392_104_269_419), thermal=0,
                  smart="Verified", last_backup=backup, swap_busy_seconds=SWAP_SUSTAINED if warning else 0)


# ---- 取得（ctypes とコマンド）

_libc = ctypes.CDLL("/usr/lib/libSystem.dylib")
_libc.mach_host_self.restype = ctypes.c_uint
_libc.host_processor_info.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.POINTER(ctypes.c_uint),
                                      ctypes.POINTER(ctypes.POINTER(ctypes.c_int)), ctypes.POINTER(ctypes.c_uint)]
_libc.host_statistics64.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)]
_libc.vm_deallocate.argtypes = [ctypes.c_uint, ctypes.c_size_t, ctypes.c_size_t]
_libc.sysctlbyname.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t), ctypes.c_void_p,
                               ctypes.c_size_t]
_libc.notify_register_check.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
_libc.notify_get_state.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_uint64)]
PROCESSOR_CPU_LOAD_INFO = 2  # mach/processor_info.h。CPU ごとに user・system・idle・nice の 4 つ（CPU_STATE_MAX）


def cpu_ticks(host: int) -> list[tuple[int, int, int, int]]:
    count, info, size = ctypes.c_uint(), ctypes.POINTER(ctypes.c_int)(), ctypes.c_uint()
    result = _libc.host_processor_info(host, PROCESSOR_CPU_LOAD_INFO, ctypes.byref(count), ctypes.byref(info),
                                       ctypes.byref(size))
    if result != 0:
        raise OSError(f"host_processor_info が失敗しました（{result}）")
    try:
        return [tuple(info[i * 4 + j] & 0xFFFFFFFF for j in range(4)) for i in range(count.value)]
    finally:
        # 結果はカーネルが割り当てたページに入る。返さないと、1 分ごとに 1 ページずつ増え続ける
        task = ctypes.c_uint.in_dll(_libc, "mach_task_self_").value
        _libc.vm_deallocate(task, ctypes.cast(info, ctypes.c_void_p).value, size.value * ctypes.sizeof(ctypes.c_int))


def cpu_usage(before, after, kinds: list[str] | None) -> tuple[float | None, float | None, float | None]:
    """（全体, 高性能コア, 高効率コア）の使用率。``kinds`` は CPU の番号の順の P・E。"""
    rows = []
    for old, new in zip(before, after):
        user, system, idle, nice = ((n - o) % 2 ** 32 for o, n in zip(old, new))  # 32 ビットの数が一周しても差は正しい
        rows.append((user + system + nice, user + system + idle + nice))

    def share(selected):
        total = sum(t for _, t in selected)
        return 100 * sum(u for u, _ in selected) / total if total else None

    if not kinds or len(kinds) != len(rows):
        return share(rows), None, None
    return (share(rows), share([r for r, k in zip(rows, kinds) if k == "P"]),
            share([r for r, k in zip(rows, kinds) if k == "E"]))


def parse_cpu_kinds(text: str) -> list[str] | None:
    """``ioreg -p IODeviceTree -r -n cpus -l`` の ``cpuN`` ごとの ``cluster-type``（P・E）を番号の順に。"""
    kinds, current = {}, None
    for line in text.splitlines():
        match = re.search(r"\+-o cpu(\d+)@", line)
        if match:
            current = int(match.group(1))
            continue
        match = re.search(r'"cluster-type" = <"([A-Z])"', line)
        if match and current is not None:
            kinds[current], current = match.group(1), None
    if not kinds or sorted(kinds) != list(range(len(kinds))):
        return None
    return [kinds[i] for i in range(len(kinds))]


def _run(command: list[str], timeout: float = 10) -> str | None:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=True).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
        return None


def sysctl(name: str, ctype=ctypes.c_int):
    value = ctype()
    size = ctypes.c_size_t(ctypes.sizeof(value))
    if _libc.sysctlbyname(name.encode(), ctypes.byref(value), ctypes.byref(size), None, 0) != 0:
        raise OSError(f"sysctl {name} を読めません")
    return value


class _SwapUsage(ctypes.Structure):  # sys/sysctl.h の struct xsw_usage
    _fields_ = [("total", ctypes.c_uint64), ("avail", ctypes.c_uint64), ("used", ctypes.c_uint64),
                ("pagesize", ctypes.c_uint32), ("encrypted", ctypes.c_bool)]


class _VmStatistics64(ctypes.Structure):  # mach/vm_statistics.h の struct vm_statistics64
    _fields_ = [("free_count", ctypes.c_uint32), ("active_count", ctypes.c_uint32),
                ("inactive_count", ctypes.c_uint32), ("wire_count", ctypes.c_uint32),
                ("zero_fill_count", ctypes.c_uint64), ("reactivations", ctypes.c_uint64),
                ("pageins", ctypes.c_uint64), ("pageouts", ctypes.c_uint64), ("faults", ctypes.c_uint64),
                ("cow_faults", ctypes.c_uint64), ("lookups", ctypes.c_uint64), ("hits", ctypes.c_uint64),
                ("purges", ctypes.c_uint64), ("purgeable_count", ctypes.c_uint32),
                ("speculative_count", ctypes.c_uint32), ("decompressions", ctypes.c_uint64),
                ("compressions", ctypes.c_uint64), ("swapins", ctypes.c_uint64), ("swapouts", ctypes.c_uint64),
                ("compressor_page_count", ctypes.c_uint32), ("throttled_count", ctypes.c_uint32),
                ("external_page_count", ctypes.c_uint32), ("internal_page_count", ctypes.c_uint32),
                ("total_uncompressed_pages_in_compressor", ctypes.c_uint64)]


HOST_VM_INFO64 = 4  # mach/host_info.h


def vm_statistics(host) -> _VmStatistics64:
    stats = _VmStatistics64()
    count = ctypes.c_uint(ctypes.sizeof(stats) // 4)
    if _libc.host_statistics64(host, HOST_VM_INFO64, ctypes.byref(stats), ctypes.byref(count)) != 0:
        raise OSError("host_statistics64 を読めません")
    return stats


def swap_pages(stats: _VmStatistics64) -> int:
    """起動後のスワップの読み書きの合計（ページ数）。"""
    return stats.swapins + stats.swapouts


def used_pages(stats: _VmStatistics64) -> int:
    """使用済みのメモリ（ページ数）。アクティビティモニタの「使用済みメモリ」と同じ、アプリ＋確保＋圧縮。"""
    return (stats.internal_page_count - stats.purgeable_count) + stats.wire_count + stats.compressor_page_count


def swap_rate(before: tuple[float, int] | None, now: float, pages: int, page_size: int) -> float | None:
    """（時刻, ページ数）の前回との差から、スワップの読み書きの速さ（バイト/秒）。前回が無い・戻った・間が空かないときは None。"""
    if before is None or now <= before[0] or pages < before[1]:
        return None
    return (pages - before[1]) * page_size / (now - before[0])


def busy_since(since: float | None, previous: float | None, pressure: int, rate: float | None) -> float | None:
    """段階 2 以上で、スワップの読み書きが ``SWAP_ACTIVE`` 以上の状態が始まった時刻。その状態でなければ None。

    速さは前回の取得（``previous``）からの平均なので、始まりは最初に当てはまった取得の、前回の取得の時刻とする。
    """
    if pressure < 2 or rate is None or rate < SWAP_ACTIVE:
        return None
    return previous if since is None else since


def volume(path: str) -> tuple[int, int] | None:
    """（全体, purge で空く見込みの分を含む空き）。つながっていなければ None。"""
    if path != "/" and not os.path.ismount(path):  # 外したあとに残った空のフォルダを、内蔵の値で読まないように
        return None
    cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    cf.CFURLCreateFromFileSystemRepresentation.restype = ctypes.c_void_p
    cf.CFURLCreateFromFileSystemRepresentation.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long,
                                                           ctypes.c_bool]
    cf.CFURLCopyResourcePropertyForKey.restype = ctypes.c_bool
    cf.CFURLCopyResourcePropertyForKey.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
                                                   ctypes.c_void_p]
    cf.CFNumberGetValue.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
    cf.CFRelease.argtypes = [ctypes.c_void_p]
    raw = path.encode()
    url = cf.CFURLCreateFromFileSystemRepresentation(None, raw, len(raw), True)
    if not url:
        return None
    try:
        values = []
        for key in ("kCFURLVolumeTotalCapacityKey", "kCFURLVolumeAvailableCapacityForImportantUsageKey"):
            number = ctypes.c_void_p()
            if not cf.CFURLCopyResourcePropertyForKey(url, ctypes.c_void_p.in_dll(cf, key), ctypes.byref(number),
                                                      None) or not number:
                return None
            out = ctypes.c_int64()
            cf.CFNumberGetValue(number, 4, ctypes.byref(out))  # kCFNumberSInt64Type
            cf.CFRelease(number)
            values.append(out.value)
        total, free = values
        if free == 0:  # バックアップ先などのボリュームは、空きがあっても 0 が返る（2026-12-25 に確かめた）
            stat = os.statvfs(path)
            free = stat.f_bavail * stat.f_frsize
        return (total, free) if total > 0 else None
    finally:
        cf.CFRelease(url)


def parse_destinations(data: bytes) -> list[tuple[str, str | None]]:
    """``tmutil destinationinfo -X`` の、直接つなぐバックアップ先の（名前, マウント先）。つながっていなければ None。

    ネットワークのバックアップ先は、使うときだけマウントされるので数えない。
    """
    try:
        found = plistlib.loads(data).get("Destinations", [])
    except PLIST_ERRORS:
        return []
    return [(d.get("Name", "バックアップ先"), d.get("MountPoint")) for d in found if d.get("Kind") == "Local"]


def parse_backup_snapshots(text: str) -> datetime | None:
    """``diskutil apfs listSnapshots`` の ``com.apple.TimeMachine.2026-10-16-062646.backup``（この Mac の時刻）の最新。"""
    stamps = re.findall(r"com\.apple\.TimeMachine\.(\d{4}-\d{2}-\d{2}-\d{6})\.backup", text)
    if not stamps:
        return None
    return datetime.strptime(max(stamps), "%Y-%m-%d-%H%M%S").astimezone(timezone.utc)


def backup_times(mounts: dict[str, str]) -> dict[str, datetime]:
    """つながっているバックアップ先（名前 → マウント先）ごとの、最後のバックアップの時刻。読めないものは入れない。"""
    found = {}
    for name, mount in mounts.items():
        stamp = parse_backup_snapshots(_run(["/usr/sbin/diskutil", "apfs", "listSnapshots", mount], timeout=30) or "")
        if stamp:
            found[name] = stamp
    return found


def recorded_backup() -> datetime | None:
    """Time Machine の設定ファイルにある最後のバックアップの時刻。launchd から起動すると、フルディスクアクセスが無いので読めない。"""
    try:
        with open(TM_PLIST, "rb") as f:
            data = plistlib.load(f)
    except (OSError, *PLIST_ERRORS):
        return None
    dates = [d for destination in data.get("Destinations", []) for d in destination.get("SnapshotDates", [])]
    return max(dates).replace(tzinfo=timezone.utc) if dates else None  # plistlib の日時は UTC（タイムゾーン無し）


def parse_locked_volumes(data: bytes) -> set[str]:
    """``diskutil apfs list -plist`` の、ロックされたバックアップ用のボリューム（Roles が Backup）の名前。"""
    try:
        containers = plistlib.loads(data).get("Containers", [])
    except PLIST_ERRORS:
        return set()
    return {v.get("Name", "") for c in containers for v in c.get("Volumes", [])
            if v.get("Locked") and "Backup" in v.get("Roles", [])}


def backup_progress() -> tuple[bool, float | None]:
    text = _run(["tmutil", "status", "-X"])
    if not text:
        return False, None
    try:
        data = plistlib.loads(text.encode())
    except PLIST_ERRORS:
        return False, None
    if not data.get("Running"):
        return False, None
    percent = data.get("Progress", {}).get("Percent", data.get("Percent"))
    try:
        percent = float(percent)
    except (TypeError, ValueError):
        return True, None
    return True, percent if 0 <= percent <= 1 else None


def machine_name() -> str:
    """見出しの名前の既定（「Mac mini」などの機種名）。"""
    text = _run(["system_profiler", "SPHardwareDataType", "-xml"], timeout=30)
    try:
        return plistlib.loads(text.encode())[0]["_items"][0]["machine_name"]
    except (AttributeError, IndexError, KeyError, TypeError, *PLIST_ERRORS):
        return "Mac"


class LocalReader:
    def __init__(self, ssd_path: str = "/Volumes/SSD"):
        self.ssd_path = ssd_path
        self.host = _libc.mach_host_self()
        self.kinds = parse_cpu_kinds(_run(["ioreg", "-p", "IODeviceTree", "-r", "-n", "cpus", "-l", "-w0"]) or "")
        if self.kinds is None:
            log.warning("CPU の種類（高性能・高効率）を読めません。CPU は全体の使用率だけを出します")
        self.previous: list | None = None
        self.previous_swap: tuple[float, int] | None = None
        self.swap_busy_since: float | None = None
        self.last_backup: datetime | None = None
        self.backup_known: dict[str, datetime] = {}  # 実際に読めた、バックアップ先ごとの最後の時刻
        self.backup_times: dict[str, datetime] = {}
        self.backup_missing: tuple[tuple[str, bool], ...] = ()
        self.backup_read_at = float("-inf")
        self.backup_running = False
        self.memory_total = sysctl("hw.memsize", ctypes.c_uint64).value
        name = ctypes.c_char_p.in_dll(_libc, "kOSThermalNotificationPressureLevelName").value
        token = ctypes.c_int()
        self.thermal_token = token.value if _libc.notify_register_check(name, ctypes.byref(token)) == 0 else None
        self.smart_disk = self._internal_disk()
        self.smart: str | None = None
        self.smart_read_at = float("-inf")

    @staticmethod
    def _internal_disk() -> str | None:
        """起動ディスクの物理ディスク（disk0 など）。APFS の物理ストア（disk0s2）から。"""
        text = _run(["diskutil", "info", "-plist", "/"])
        try:
            store = plistlib.loads(text.encode())["APFSPhysicalStores"][0]["APFSPhysicalStore"]
        except (AttributeError, IndexError, KeyError, TypeError, *PLIST_ERRORS):
            return None
        match = re.match(r"disk\d+", store)
        return match.group(0) if match else None

    def _smart(self) -> str | None:
        if self.smart_disk and time.monotonic() - self.smart_read_at >= SMART_INTERVAL:
            text = _run(["diskutil", "info", "-plist", self.smart_disk])
            try:
                self.smart = plistlib.loads(text.encode()).get("SMARTStatus")
            except (AttributeError, *PLIST_ERRORS):
                self.smart = None
            self.smart_read_at = time.monotonic()
        return self.smart

    def _backup(self, running: bool) -> None:
        """バックアップ先がつながっているかと最後のバックアップの時刻を、5 分ごとと、バックアップが終わったときに読み直す。

        読めないバックアップ先があるときは、つなぎ直したりロックを解除したりした後すぐに戻るよう、毎回読む。
        """
        finished, self.backup_running = self.backup_running and not running, running
        due = time.monotonic() - self.backup_read_at >= BACKUP_INTERVAL
        if not (finished or due or self.last_backup is None or self.backup_missing):
            return
        listed = _run(["/usr/bin/tmutil", "destinationinfo", "-X"])
        if listed is None:  # 1 度の時間切れで、前の状態を捨てない（次の取得で読み直す）
            self.backup_read_at = float("-inf")
            return
        self.backup_read_at = time.monotonic()
        destinations = parse_destinations(listed.encode())
        missing = [name for name, mount in destinations if mount is None]
        locked = parse_locked_volumes((_run(["/usr/sbin/diskutil", "apfs", "list", "-plist"], timeout=30) or "").encode()
                                      ) if missing else set()
        self.backup_missing = tuple((name, name in locked) for name in missing)
        if not running:  # バックアップ中は、時刻を画面に出さない
            mounts = {name: mount for name, mount in destinations if mount}
            # 時刻を読めない先は、前に読めた時刻のままにする（1 台の時間切れで、古い方の時刻へ下がらないように）
            self.backup_known.update(backup_times(mounts))
            self.last_backup = max((at for name, at in self.backup_known.items() if name in mounts),
                                   default=None) or recorded_backup()
            # 1 度も読めていない先は、つながっているのを初めて見た時刻から数える（1 度もバックアップに成功していない先が
            # 3 日続いたときも、気付けるように）
            now = datetime.now(timezone.utc)
            # 初めて見た先の時刻を読めないときは、1 度だけ次の取得で読み直す（起動の直後は、保つ前の値が無い。
            # 1 度の時間切れで、古い方のディスクの「N 日前」が 5 分間出ていた）
            if any(name not in self.backup_known and name not in self.backup_times for name in mounts):
                self.backup_read_at = float("-inf")
            self.backup_times = {name: self.backup_known.get(name) or self.backup_times.get(name) or now
                                 for name in mounts}

    def _thermal(self) -> int | None:
        state = ctypes.c_uint64()
        if self.thermal_token is None or _libc.notify_get_state(self.thermal_token, ctypes.byref(state)) != 0:
            return None
        return state.value

    def sample(self) -> Sample:
        ticks = cpu_ticks(self.host)
        if self.previous is None:  # 初回だけ 1 秒の差を取る。以降は前回の取得からの平均
            time.sleep(1)
            self.previous, ticks = ticks, cpu_ticks(self.host)
        cpu, performance, efficiency = cpu_usage(self.previous, ticks, self.kinds)
        self.previous = ticks
        swap = _SwapUsage()
        size = ctypes.c_size_t(ctypes.sizeof(swap))
        if _libc.sysctlbyname(b"vm.swapusage", ctypes.byref(swap), ctypes.byref(size), None, 0) != 0:
            raise OSError("sysctl vm.swapusage を読めません")
        vm = vm_statistics(self.host)
        now, pages = time.monotonic(), swap_pages(vm)
        rate = swap_rate(self.previous_swap, now, pages, swap.pagesize)
        pressure = sysctl("kern.memorystatus_vm_pressure_level").value
        self.swap_busy_since = busy_since(self.swap_busy_since, self.previous_swap[0] if self.previous_swap else None,
                                          pressure, rate)
        self.previous_swap = (now, pages)
        running, percent = backup_progress()
        self._backup(running)
        return Sample(cpu=cpu, performance=performance, efficiency=efficiency,
                      memory=100 * used_pages(vm) * swap.pagesize / self.memory_total, memory_total=self.memory_total,
                      pressure=pressure, swap=swap.used,
                      disk=volume("/"), ssd=volume(self.ssd_path), thermal=self._thermal(), smart=self._smart(),
                      last_backup=self.last_backup, backup_running=running, backup_percent=percent,
                      swap_busy_seconds=0 if self.swap_busy_since is None else now - self.swap_busy_since,
                      backup_missing=self.backup_missing, backup_times=tuple(self.backup_times.items()))

    def fetch(self, now: datetime | None = None) -> LocalReading:
        sample = self.sample()
        return build(sample, now or datetime.now(timezone.utc))
