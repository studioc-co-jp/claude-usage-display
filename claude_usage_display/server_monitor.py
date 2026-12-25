"""サーバーの状態（CloudWatch のメトリクスと、外形・死活監視の判定）の取得と判定。

``monitor`` コマンドが使う。何を読むか（リージョン・メトリクス・しきい値・監視の状態ファイル）は、
git に入れない設定ファイル（``monitor.toml``。見本は ``monitor.example.toml``）に書く。

- メトリクスは ``cloudwatch:GetMetricStatistics`` で ``period`` 秒ごとの平均を読み、いちばん新しい値を使う
  （GetMetricData は無料の範囲の対象外のため使わない。CloudWatch の料金ページ「Free Tier」）
- 画面を赤にするのは、しきい値以上が ``datapoints`` 回続いたとき。CloudWatch のアラームと同じ ``period`` と
  ``datapoints`` を書けば、アラームと同じ条件で赤になる。1 回だけの山では、リングだけが赤になる
  （2026-10-11。直近 1 回で赤にしていたときは、cron やデプロイの 1〜4 分の山でも画面全体が赤になっていた）
- 監視の状態ファイルは、S3 の JSON（``{"<種類>:<名前>": {"alerting": bool, "reason": str, "since": 秒}}``）
- 確認済みの障害（設定の ``[state.acknowledged]`` に ID と ``since`` を書いたもの）は、その障害が続く間だけ
  判定から外す。解決を待つしかない障害を出し続けると、同じ監視で起きた別の失敗にも、ほかの障害にも気付けなく
  なるため（2026-10-16 ユーザーが決定）。成功に戻ってから再び失敗すると ``since`` が変わるので、また出る
- 鍵は Keychain に置いた読み取り専用の IAM ユーザーのもの（アカウント名 = アクセスキー ID、
  パスワード = シークレット）。値をログや画面に出さない
- 件数のメトリクス（設定の ``[[counters]]``。ログのメトリクスフィルタの 5xx などの件数）は、5 分ごとの合計を
  直近 24 時間分読む。いちばん新しい 5 分間の合計が ``alert_at`` 以上なら画面全体を赤にする（CloudWatch の
  アラームと同じ条件を書く）。5.2 インチの画面は、24 時間の件数と 1 時間ごとの棒グラフを出す（2026-11-03）
"""

from __future__ import annotations

import json
import math
import re
import subprocess
import tomllib
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .render import clock

METRIC_WINDOW = timedelta(minutes=15)   # 少なくともこの範囲の平均を読む（続けて超えた回数を数えるため、必要なら広げる）
# これより古い値しかなければ「届いていない」（period が長いときは 3 周期）。CloudWatch に値が載るまでの遅れは、ふだん
# 2 分ほどだが、サーバーが正常でも 5 分を超えることがあり、5 分だと画面全体が赤になった（11-11〜12-24 に 18 回。どれも
# 1〜3 分で戻った）。サイトが落ちたときは外形監視の判定で赤になる（2026-12-24 ユーザーが決定。docs/handover.md §4-40）
METRIC_STALE = timedelta(minutes=10)
WARNING_MARGIN = 15                     # しきい値のこれだけ手前からオレンジにする
COUNTER_PERIOD = 300                    # 件数は 5 分ごとの合計で読む（アラームの Period と同じ）
COUNTER_HOURS = 24                      # 件数を読む範囲（1 時間ごとの棒グラフの本数）
COUNTER_FRESH = timedelta(minutes=10)   # これ以上前に始まった 5 分間しかなければ、いまは 0 件とみなす（ログが来ない＝0 件）
JST = timezone(timedelta(hours=9))


class ConfigError(Exception):
    pass


class FetchError(Exception):
    """取得に失敗した。``message`` は画面に出す短い日本語。``detail`` はログにだけ残す補足（例外の種類の名前だけ。

    AWS の例外の文言には、バケット名を含む URL が入るため残さない）。``status`` は、値と監視の状態の片方だけを読めた
    ときの状態（読めなかった方は前回のまま）。
    """

    def __init__(self, message: str, detail: str | None = None, status: "ServerStatus | None" = None):
        super().__init__(message)
        self.message = message
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class MetricSpec:
    label: str
    namespace: str
    name: str
    dimensions: tuple[tuple[str, str], ...]
    threshold: float
    period: int = 60       # 平均を取る秒数（CloudWatch のアラームの Period）
    datapoints: int = 1    # しきい値以上がこの回数続いたら赤にする（アラームの DatapointsToAlarm）
    # 5.2 インチの画面で、名前の下に出す量（2026-11-21）。capacity_gb は容量（GB）で、使用量は割合 × 容量で出す
    # （CloudWatch のエージェントは割合しか送っていないため）。note は決まった文言（例「2 vCPU」）
    capacity_gb: float | None = None
    note: str | None = None

    def amount_lines(self, value: float | None) -> tuple[str, ...] | None:
        """名前の下に出す量の行（``note`` と「使用量/容量 GB」）。どちらも設定に無ければ None。

        容量が 10 GB 未満なら小数 1 桁（「1.8/3.7 GB」）、それ以上なら整数（「28/77 GB」）で出す。
        """
        lines = [self.note] if self.note else []
        if self.capacity_gb:
            digits = 1 if self.capacity_gb < 10 else 0
            used = "--" if value is None else f"{self.capacity_gb * value / 100:.{digits}f}"
            lines.append(f"{used}/{self.capacity_gb:.{digits}f} GB")
        return tuple(lines) or None

    @property
    def stale_after(self) -> timedelta:
        return max(METRIC_STALE, timedelta(seconds=3 * self.period))

    @property
    def window(self) -> timedelta:
        count = max(self.datapoints + 2, math.ceil(METRIC_WINDOW.total_seconds() / self.period))
        return timedelta(seconds=self.period * count)  # 割り切れないと、最後の区間が途中の値になる


@dataclass(frozen=True)
class CounterSpec:
    """件数のメトリクス。5 分間の合計が ``alert_at`` 以上で画面全体を赤にする。"""

    label: str
    namespace: str
    name: str
    alert_at: float
    dimensions: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class MonitorConfig:
    title: str
    region: str
    keychain_service: str
    metrics: tuple[MetricSpec, ...]
    state_bucket: str | None = None
    state_key: str | None = None
    state_stale: timedelta = timedelta(minutes=5)
    red_kinds: tuple[str, ...] = ("http", "tls")
    names: tuple[tuple[str, str], ...] = ()  # 監視の ID → 画面に出す名前
    logo: str | None = None  # 見出しの名前の左に出すロゴの画像（PNG）の絶対パス
    # True なら、横置きで異常（赤の画面の異常・見出しの警告・取得の失敗）があるときだけ、見出しの名前を出さず、
    # 見出しの行を異常の表示に大きく使う（2026-10-22 ユーザーの指示。異常が無いときは名前を出す）
    large_alerts: bool = False
    # 確認済みの障害の (種類, 名前) と、障害が始まった時刻（UTC、秒まで）
    acknowledged: tuple[tuple[tuple[str, str], datetime], ...] = ()
    counters: tuple[CounterSpec, ...] = ()

    def display_name(self, incident: "Incident") -> str:
        name = dict(self.names).get(incident.name) or incident.label or incident.name
        return f"証明書 {name}" if incident.kind == "tls" else name

    def acknowledges(self, incident: "Incident") -> bool:
        """確認済みの障害か（ID と、障害が始まった時刻が同じ）。"""
        return incident.since is not None and ((incident.kind, incident.name), _second(incident.since)) in self.acknowledged

    def logo_missing(self) -> bool:
        """``logo`` を指定しているのに、画像のファイルが無いか（無い間、画面はロゴなしで描く）。"""
        return self.logo is not None and not Path(self.logo).is_file()


@dataclass(frozen=True)
class MetricValue:
    spec: MetricSpec
    value: float | None
    at: datetime | None
    streak: int | None = None  # いちばん新しい値から、しきい値以上が続いている回数（None は値だけで判断する）
    # この Mac の状態の画面（local_monitor.py）が使う。サーバーの画面は使わない（None のまま）
    detail: tuple[str, ...] | None = None  # リングの右の下の行（None なら「しきい値 N%」。量を出すときに使う）
    tint: str | None = None  # リングの色の段階（normal・warning・critical）の決め打ち。None ならしきい値で決める

    @property
    def sustained(self) -> bool:
        """しきい値以上が ``datapoints`` 回続いているか。"""
        if self.value is None:
            return False
        streak = self.streak if self.streak is not None else int(self.value >= self.spec.threshold)
        return streak >= self.spec.datapoints


@dataclass(frozen=True)
class CounterValue:
    """件数のメトリクスの直近 24 時間。``hourly`` と ``alert_hours`` は古い順に ``COUNTER_HOURS`` 個。"""

    spec: CounterSpec
    hourly: tuple[float, ...]       # 1 時間ごとの合計（値の無い時間は 0）
    alert_hours: tuple[bool, ...]   # その時間に、5 分間の合計が alert_at 以上になったか
    latest: float                   # いちばん新しい 5 分間の合計（COUNTER_FRESH より古ければ 0）

    @property
    def total(self) -> float:
        return sum(self.hourly)

    @property
    def alerting(self) -> bool:
        return self.latest >= self.spec.alert_at


def counter_value(spec: CounterSpec, datapoints: list[dict], now: datetime) -> CounterValue:
    """5 分ごとの合計（GetMetricStatistics の Sum）から、1 時間ごとの合計と、いまの 5 分間の値を作る。"""
    start = now - timedelta(hours=COUNTER_HOURS)
    hourly, alert_hours = [0.0] * COUNTER_HOURS, [False] * COUNTER_HOURS
    latest, latest_at = 0.0, None
    for point in datapoints:
        at, value = point["Timestamp"], float(point["Sum"])
        index = int((at - start).total_seconds() // 3600)
        if 0 <= index < COUNTER_HOURS:
            hourly[index] += value
            alert_hours[index] |= value >= spec.alert_at
        if latest_at is None or at > latest_at:
            latest, latest_at = value, at
    if latest_at is None or now - latest_at >= COUNTER_FRESH:
        latest = 0.0
    return CounterValue(spec, tuple(hourly), tuple(alert_hours), latest)


@dataclass(frozen=True)
class Incident:
    kind: str
    name: str
    reason: str
    since: datetime | None
    label: str = ""  # 状態ファイルの表示名（name）。無ければ ID で出す

    @property
    def key(self) -> str:
        """状態ファイルの項目の名前（``<種類>:<名前>``。名前の無い項目は種類だけ）。"""
        return self.kind if self.name == self.kind else f"{self.kind}:{self.name}"


@dataclass(frozen=True)
class MonitorState:
    incidents: tuple[Incident, ...]
    updated_at: datetime


@dataclass(frozen=True)
class ServerStatus:
    metrics: tuple[MetricValue, ...]
    monitor: MonitorState | None
    fetched_at: datetime
    counters: tuple[CounterValue, ...] = ()
    monitor_at: datetime | None = None  # 監視の状態を最後に読めた時刻（値と別の時刻のときだけ入れる）


@dataclass(frozen=True)
class Assessment:
    """``alerts`` があれば画面全体を赤にする。``warnings`` は見出しにオレンジで出す。

    ``acknowledged`` は、確認済みのため出さなかった障害（ログに残す）。
    """

    alerts: tuple[str, ...]
    warnings: tuple[str, ...]
    alerting_metrics: frozenset[str]
    acknowledged: tuple[str, ...] = ()
    alert_at: datetime | None = None  # 先頭のアラートが、いつ読んだ値によるものか（値と監視の状態は別々に読む）

    @property
    def red(self) -> bool:
        return bool(self.alerts)


def _logo_path(value, config_path: str) -> str | None:
    """``logo`` の値を絶対パスにする。``~`` と、設定ファイルからの相対パスを使える。

    画像が無くても誤りにしない（``MonitorConfig.logo_missing``。無い間はロゴなしで描く）。2026-11-08 にアイコンの
    フォルダが消え、このままでは Mac を再起動したときに常駐が起動せず、画面が止まるところだった
    （2026-11-15 ユーザーが決定。docs/handover.md §4-36）。パスの書き間違いは、自動起動の登録のときに止める
    （scripts/install-launch-agent.sh）。
    """
    if value is None:
        return None
    logo = Path(str(value)).expanduser()
    if not logo.is_absolute():
        logo = Path(config_path).resolve().parent / logo
    return str(logo)


def _second(at: datetime) -> datetime:
    """時刻を UTC の秒までにする（状態ファイルの ``since`` は秒の小数を持つが、設定には秒まで書く）。"""
    return at.astimezone(timezone.utc).replace(microsecond=0)


def _incident_id(key: str) -> tuple[str, str]:
    """状態ファイルの項目の名前を (種類, 名前) にする（``parse_state`` と同じ分け方）。"""
    kind, _, name = key.partition(":")
    return kind, name or kind


def _acknowledged(table) -> tuple[tuple[tuple[str, str], datetime], ...]:
    """``[state.acknowledged]`` を読む。時刻に時差が無ければ日本時間とみなす。"""
    entries = []
    for key, value in table.items():
        if not isinstance(value, datetime):
            raise ConfigError(f"acknowledged の {key}: 障害が始まった時刻を 2026-10-16T08:02:56+09:00 の形で書く"
                              "（monitor --incidents が書き写す行を出す）")
        entries.append((_incident_id(str(key)), _second(value if value.tzinfo else value.replace(tzinfo=JST))))
    return tuple(sorted(entries))


def acknowledge_line(config: MonitorConfig, incident: Incident) -> str | None:
    """``[state.acknowledged]`` に書き写す 1 行（``since`` の無い障害は確認済みにできないので None）。"""
    if incident.since is None:
        return None
    since = _second(incident.since).astimezone(JST).isoformat()
    return f'"{incident.key}" = {since}  # {config.display_name(incident)} {incident.reason}'.rstrip()


def ended_acknowledgements(config: MonitorConfig, incidents) -> tuple[Incident, ...]:
    """確認済みの行のうち、もう続いていない障害（復旧したか、起き直して始まった時刻が変わった）。"""
    current = {((i.kind, i.name), _second(i.since)) for i in incidents if i.since is not None}
    return tuple(Incident(kind, name, "", since) for (kind, name), since in config.acknowledged
                 if ((kind, name), since) not in current)


def load_config(path: str) -> MonitorConfig:
    try:
        with open(path, "rb") as f:
            raw = tomllib.load(f)
    except FileNotFoundError as e:
        raise ConfigError(f"設定ファイルがありません: {path}（monitor.example.toml を写して作る）") from e
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"設定ファイルを読めません: {e}") from e
    try:
        metrics = tuple(
            MetricSpec(m["label"], m["namespace"], m["name"],
                       tuple(sorted((str(k), str(v)) for k, v in m.get("dimensions", {}).items())),
                       float(m["threshold"]), int(m.get("period", 60)), int(m.get("datapoints", 1)),
                       float(m["capacity_gb"]) if "capacity_gb" in m else None,
                       str(m["note"]) if "note" in m else None)
            for m in raw["metrics"])
        counters = tuple(
            CounterSpec(c["label"], c["namespace"], c["name"], float(c["alert_at"]),
                        tuple(sorted((str(k), str(v)) for k, v in c.get("dimensions", {}).items())))
            for c in raw.get("counters", []))
        state = raw.get("state", {})
        config = MonitorConfig(
            title=raw["title"], region=raw["region"], keychain_service=raw["keychain_service"], metrics=metrics,
            state_bucket=state.get("bucket"), state_key=state.get("key"),
            state_stale=timedelta(seconds=int(state.get("stale_seconds", 300))),
            red_kinds=tuple(state.get("red_kinds", ("http", "tls"))),
            names=tuple(sorted((str(k), str(v)) for k, v in state.get("names", {}).items())),
            logo=_logo_path(raw.get("logo"), path), large_alerts=bool(raw.get("large_alerts", False)), acknowledged=_acknowledged(state.get("acknowledged", {})),
            counters=counters)
    except (KeyError, TypeError, ValueError) as e:
        raise ConfigError(f"設定ファイルの項目が足りないか、形が違います: {e!r}") from e
    if len(config.metrics) != 4:
        raise ConfigError(f"metrics は 4 つ書く（画面が 2×2 のため）: {len(config.metrics)} 個")
    if len(config.counters) > 2:
        raise ConfigError(f"counters は 2 つまで（5.2 インチの画面の行が 2 つのため）: {len(config.counters)} 個")
    for spec in config.metrics:
        if spec.period < 60 or spec.period % 60 or spec.datapoints < 1:
            raise ConfigError(f"{spec.label}: period は 60 の倍数、datapoints は 1 以上にする")
        if spec.capacity_gb is not None and spec.capacity_gb <= 0:
            raise ConfigError(f"{spec.label}: capacity_gb は 0 より大きくする")
    return config


def latest(datapoints: list[dict]) -> tuple[float | None, datetime | None]:
    """GetMetricStatistics の Datapoints から、いちばん新しい平均を取り出す。"""
    if not datapoints:
        return None, None
    point = max(datapoints, key=lambda p: p["Timestamp"])
    return float(point["Average"]), point["Timestamp"]


def over_streak(datapoints: list[dict], threshold: float, period: int) -> int:
    """いちばん新しい平均から数えて、しきい値以上が途切れずに続いている回数。

    間が空いた（``period`` より離れた）点は、続いていないとみなす（アラームも欠けた点を超えたとは数えない）。
    """
    streak, previous = 0, None
    for point in sorted(datapoints, key=lambda p: p["Timestamp"], reverse=True):
        if point["Average"] < threshold:
            break
        if previous is not None and (previous - point["Timestamp"]).total_seconds() > period:
            break
        streak, previous = streak + 1, point["Timestamp"]
    return streak


def parse_state(document: dict, updated_at: datetime) -> MonitorState:
    """監視の状態ファイルから、障害中の監視を取り出す（``_`` で始まる項目は監視ではない）。"""
    if not isinstance(document, dict):
        raise ValueError("監視の状態ファイルがオブジェクトではありません")
    incidents = []
    for key, entry in document.items():
        if key.startswith("_") or not isinstance(entry, dict) or not entry.get("alerting"):
            continue
        kind, _, name = key.partition(":")
        try:
            since = datetime.fromtimestamp(entry["since"], timezone.utc)
        except (KeyError, TypeError, ValueError, OverflowError, OSError):  # 無いか、時刻として読めない
            since = None
        # 例外の全文などの長い文言は、画面に収める計算に何分もかかるので切る
        incidents.append(Incident(kind, name or kind, str(entry.get("reason") or "")[:TEXT_LIMIT], since,
                                  str(entry.get("name") or "")[:TEXT_LIMIT]))
    incidents.sort(key=lambda i: (i.since or updated_at, i.kind, i.name))
    return MonitorState(tuple(incidents), updated_at)


# 見出しの注意に出す名前の上限（文字数）。長いと 480×320 の 1 行に理由が収まらない
NAME_LIMIT = 20
# 状態ファイルから読む名前と理由の上限（文字数）。画面に出せるのは 60 文字ほど
TEXT_LIMIT = 200


def short_reason(reason: str) -> str:
    """見出しの 1 行に入る長さにした理由（最初の文だけ・括弧の中を除く）。"""
    first = reason.split("。", 1)[0]
    return re.sub(r"（[^）]*）", "", first).strip()


def assess(status: ServerStatus, config: MonitorConfig, now: datetime, today: datetime | None = None) -> Assessment:
    """アラートは気付くべき順（監視の停止 → サイト → 件数 → 値が届かない → しきい値）に並べる。画面には先頭を出す。

    確認済みの障害は、赤にも件数にも入れない。``now`` は判定の時点（取得に失敗している間は、最後に取れた時点）、
    ``today`` は実際のいま（日付を付けるかを決める。省けば ``now``）。
    """
    stopped, site, missing, over, warnings, alerting_metrics, acknowledged = [], [], [], [], [], set(), []
    errors = []  # 件数のメトリクスが、5 分間に alert_at 以上（利用者にエラーが出ている）
    for counter in status.counters:
        if counter.alerting:
            errors.append(f"{counter.spec.label} {counter.latest:g} 件（5 分間）")
            alerting_metrics.add(counter.spec.label)
    for metric in status.metrics:
        spec = metric.spec
        if metric.value is None or metric.at is None or now - metric.at > spec.stale_after:
            missing.append(f"{spec.label}の値が届いていません")
            alerting_metrics.add(spec.label)
        elif metric.sustained:
            if spec.datapoints > 1:
                minutes = spec.period * spec.datapoints // 60
                over.append(f"{spec.label} {metric.value:.0f}%（{spec.threshold:g}% 以上が {minutes} 分）")
            else:
                over.append(f"{spec.label} {metric.value:.0f}%（しきい値 {spec.threshold:g}%）")
            alerting_metrics.add(spec.label)
    if status.monitor is not None:
        if (status.monitor_at or now) - status.monitor.updated_at > config.state_stale:
            stopped.append(f"監視が止まっています（{clock(status.monitor.updated_at, today or now)} から）")
        others, down = [], []
        for incident in status.monitor.incidents:
            if config.acknowledges(incident):
                acknowledged.append(f"{incident.key}（{incident.since.astimezone(JST):%m-%d %H:%M} から）")
            elif incident.kind in config.red_kinds:
                down.append(incident)
            else:
                others.append(incident)
        # サイトの停止を証明書より先に、同じ種類の中では新しい順に出す（2026-12-25 ユーザーが決定）。始まったのが古い順だと、
        # 証明書の警告の間に起きた停止が「ほか 1 件」に隠れた
        down.sort(key=lambda i: i.since or status.monitor.updated_at, reverse=True)
        down.sort(key=lambda i: i.kind == "tls")
        site += [f"{config.display_name(i)} {i.reason}".strip() for i in down]
        if others:
            # 件数だけでは本物の障害かが分からず、毎回調べないと読めなかった（2026-10-22）。
            # 1 件なら名前と理由、複数なら件数と先頭の名前を出す
            first = config.display_name(others[0])
            if len(first) > NAME_LIMIT:
                first = first[:NAME_LIMIT - 1] + "…"
            if len(others) == 1:
                warnings.append(f"{first}: {short_reason(others[0].reason)}".rstrip(": "))
            else:
                jobs = sum(1 for i in others if i.kind == "job")
                rest = len(others) - jobs
                counts = "・".join(text for text in (f"ジョブ障害 {jobs} 件" if jobs else "",
                                                     f"監視の障害 {rest} 件" if rest else "") if text)
                warnings.append(f"{counts}（{first} ほか）")
    alert_at = (status.monitor_at or status.fetched_at) if stopped or site else status.fetched_at
    return Assessment(tuple(stopped + site + errors + missing + over), tuple(warnings), frozenset(alerting_metrics),
                      tuple(acknowledged), alert_at)


def warning_tint(value: float, threshold: float) -> str:
    """リングの色の段階。"""
    if value >= threshold:
        return "critical"
    if value >= threshold - WARNING_MARGIN:
        return "warning"
    return "normal"


def read_credentials(service: str) -> tuple[str, str]:
    """Keychain から読み取り専用の鍵を読む（アカウント名 = アクセスキー ID、パスワード = シークレット）。"""
    try:
        attrs = subprocess.run(["security", "find-generic-password", "-s", service],
                               capture_output=True, text=True, timeout=10, check=True).stdout
        secret = subprocess.run(["security", "find-generic-password", "-s", service, "-w"],
                                capture_output=True, text=True, timeout=10, check=True).stdout.strip()
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as e:
        raise FetchError("Keychain に鍵がありません") from e
    key_id = next((line.split('"')[3] for line in attrs.splitlines() if '"acct"' in line and line.count('"') >= 4), "")
    if not key_id or not secret:
        raise FetchError("Keychain に鍵がありません")
    return key_id, secret


class AwsReader:
    """CloudWatch と S3 から読む。

    鍵は最初に使うときに Keychain から読み、AWS に断られたら次の取得で読み直す（鍵を入れ替えたときのため）。毎回は
    読まない（Mac が重いときに読めず、「Keychain に鍵がありません」と出た。2026-12-24。docs/handover.md §4-40）。
    """

    def __init__(self, config: MonitorConfig):
        self.config = config
        self._clients = None
        self._last: ServerStatus | None = None  # 片方だけ読めたときに、もう片方へ使う前回の状態

    def _connect(self):
        if self._clients is None:
            key_id, secret = read_credentials(self.config.keychain_service)
            import boto3
            from botocore.config import Config

            session = boto3.session.Session(aws_access_key_id=key_id, aws_secret_access_key=secret,
                                            region_name=self.config.region)
            options = Config(connect_timeout=10, read_timeout=15, retries={"max_attempts": 2})
            # 監視の状態は小さなファイル 1 つ。値を読めなかった後にも読むので、通信が切れているときに長く待たない
            quick = Config(connect_timeout=5, read_timeout=10, retries={"max_attempts": 2})
            self._clients = (session.client("cloudwatch", config=options), session.client("s3", config=quick))
        return self._clients

    def _request(self, action, unreadable: str):
        """AWS を呼ぶ処理を実行し、例外を画面に出す短い文言の FetchError にする。"""
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            return action()
        except ClientError as e:
            code = e.response.get("Error", {}).get("Code", "")
            if code in ("AccessDenied", "AccessDeniedException", "InvalidClientTokenId",
                        "SignatureDoesNotMatch", "UnrecognizedClientException"):
                self._clients = None  # 次の取得で鍵を読み直す
                raise FetchError("AWS の鍵か権限が合いません", code) from e
            raise FetchError(f"取得に失敗しました（{code or 'AWS'}）") from e
        except (BotoCoreError, OSError) as e:
            raise FetchError("通信できません", type(e).__name__) from e
        except (AttributeError, KeyError, TypeError, ValueError) as e:
            raise FetchError(unreadable, type(e).__name__) from e

    def _values(self, cloudwatch, now: datetime) -> tuple[tuple[MetricValue, ...], tuple[CounterValue, ...]]:
        # 区間は StartTime（分に切り下げ）から区切られる（2026-12-25 に実測）。終わりも分にそろえ、始まったばかりの区間の
        # 途中の値が、いちばん新しい点にならないようにする（5 分間の合計や平均が、数十秒分だけの値になる）
        now = now.replace(second=0, microsecond=0)
        metrics = []
        for spec in self.config.metrics:
            response = cloudwatch.get_metric_statistics(
                Namespace=spec.namespace, MetricName=spec.name,
                Dimensions=[{"Name": k, "Value": v} for k, v in spec.dimensions],
                StartTime=now - spec.window, EndTime=now, Period=spec.period, Statistics=["Average"])
            points = response.get("Datapoints", [])
            value, at = latest(points)
            metrics.append(MetricValue(spec, value, at, over_streak(points, spec.threshold, spec.period)))
        counters = []
        for spec in self.config.counters:  # 5 分ごと × 24 時間 = 288 点（1 回で取れる 1,440 点の内）
            response = cloudwatch.get_metric_statistics(
                Namespace=spec.namespace, MetricName=spec.name,
                Dimensions=[{"Name": k, "Value": v} for k, v in spec.dimensions],
                StartTime=now - timedelta(hours=COUNTER_HOURS), EndTime=now, Period=COUNTER_PERIOD,
                Statistics=["Sum"])
            counters.append(counter_value(spec, response.get("Datapoints", []), now))
        return tuple(metrics), tuple(counters)

    def _state(self, s3) -> MonitorState | None:
        if not (self.config.state_bucket and self.config.state_key):
            return None
        obj = s3.get_object(Bucket=self.config.state_bucket, Key=self.config.state_key)
        return parse_state(json.loads(obj["Body"].read()), obj["LastModified"])

    def fetch(self, now: datetime | None = None) -> ServerStatus:
        """値と監視の状態を読む。片方だけ読めたときは、それを ``FetchError.status`` に入れて投げる。

        2026-12-25 までは、監視の状態ファイルだけを読めないときも値をすべて捨て、CPU などが上がっても赤にならなかった。
        """
        now = now or datetime.now(timezone.utc)
        cloudwatch, s3 = self._connect()
        last = self._last
        try:
            metrics, counters = self._request(lambda: self._values(cloudwatch, now), "値を読めません")
        except FetchError as e:
            # 値を読めなくても、サイトの停止は監視の状態から分かる。CloudWatch だけに通信できないことも、起動してから
            # 値を 1 度も読めていないこともあるので、どの失敗でも監視の状態は読みに行く
            try:
                monitor = self._request(lambda: self._state(s3), "監視の状態を読めません")
            except FetchError:
                raise e from None  # 両方とも読めない。理由は先に失敗した方を出す
            if monitor is None:  # 監視の状態を使わない設定
                raise
            self._last = replace(last, monitor=monitor, monitor_at=now) if last else ServerStatus((), monitor, now, (), now)
            raise FetchError(e.message, e.detail, self._last) from e
        try:
            monitor = self._request(lambda: self._state(s3), "監視の状態を読めません")
        except FetchError as e:
            self._last = ServerStatus(metrics, last.monitor if last else None, now, counters,
                                      (last.monitor_at or last.fetched_at) if last else None)
            raise FetchError(e.message, e.detail, self._last) from e
        self._last = ServerStatus(metrics, monitor, now, counters)
        return self._last
