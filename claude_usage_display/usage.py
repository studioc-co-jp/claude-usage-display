"""利用枠の取得。

Claude Code が macOS の Keychain に保存したログイン情報（アクセストークン）を読み、
``https://api.anthropic.com/api/oauth/usage`` から利用枠を取得する。

ログイン情報は読むだけで、書き換えない。アクセストークンの期限切れは Claude Code が
次に起動したときに更新するため、ここではリフレッシュトークンを使わない。
（tokscale は更新結果を書き戻して Claude Code のログインを壊した。junhoyeo/tokscale #1001）
"""

from __future__ import annotations

import email.utils
import http.client
import json
import math
import socket
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
BETA_HEADER = "oauth-2025-04-20"
KEYCHAIN_SERVICE = "Claude Code-credentials"

# Retry-After がこれより長くても、この秒数で打ち切る（壊れた値で何時間も止まらないため）
MAX_RETRY_AFTER = 3600
# 起動のときに、保存してある値を使う古さの上限
SAVED_LIMIT = timedelta(hours=6)


@dataclass(frozen=True)
class Meter:
    label: str
    percent: float | None
    resets_at: datetime | None


@dataclass(frozen=True)
class Snapshot:
    meters: tuple[Meter, ...]
    fetched_at: datetime
    limits: tuple[str, ...] = ()  # 応答の limits にあった枠の種類（ログ用。describe_limits）


class UsageError(Exception):
    """取得に失敗した。``message`` は画面に出す短い日本語。

    ``rate_limited`` は HTTP 429（間隔を空けるよう求められた）。``detail`` はログにだけ残す補足で、
    429 の Retry-After などを入れる。アクセストークンや利用者を識別する値は入れない。
    ``transient`` は通信の失敗（つながらない・途中で切れた）。すぐに取り直せば通ることが多い。
    """

    def __init__(self, message: str, retry_after: int | None = None, *, rate_limited: bool = False,
                 detail: str | None = None, transient: bool = False):
        super().__init__(message)
        self.message = message
        self.retry_after = retry_after
        self.rate_limited = rate_limited
        self.detail = detail
        self.transient = transient


def read_access_token() -> str:
    try:
        proc = subprocess.run(
            ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except subprocess.TimeoutExpired as e:
        raise UsageError("Keychain の応答がありません") from e
    if proc.returncode != 0:
        raise UsageError("Keychain にログイン情報がありません")
    try:
        token = json.loads(proc.stdout)["claudeAiOauth"]["accessToken"]
    except (ValueError, KeyError, TypeError) as e:
        raise UsageError("ログイン情報の形式が想定と違います") from e
    if not isinstance(token, str) or not token:
        raise UsageError("ログイン情報にトークンがありません")
    return token


def parse_retry_after(value: str | None, now: datetime | None = None) -> int | None:
    """Retry-After（秒数または HTTP 日付）を秒数にする。"""
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        seconds = int(value)
    else:
        try:
            when = email.utils.parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        seconds = int((when - (now or datetime.now(timezone.utc))).total_seconds())
    return max(0, min(seconds, MAX_RETRY_AFTER))


def describe_rate_limit(raw: str | None, seconds: int | None, headers) -> str:
    """429 のときにログへ残す説明。Retry-After と、名前に ratelimit を含む見出しだけを並べる。"""
    parts = [f"HTTP 429。Retry-After: {raw or 'なし'}" + ("" if seconds is None else f" → {seconds} 秒")]
    parts += [f"{name}: {value}" for name, value in (headers.items() if headers else ()) if "ratelimit" in name.lower()]
    return "。".join(parts)


def describe_connection_error(error: BaseException) -> str:
    """通信の失敗のときにログへ残す理由（例外の種類と文言。要求の見出しは含まれない）。"""
    reason = getattr(error, "reason", None)
    if isinstance(reason, BaseException):  # URLError は、元の例外を reason に持つ
        error = reason
    if isinstance(error, _AllAddressesFailed):
        return str(error)
    return f"{type(error).__name__}: {error}"


class _AllAddressesFailed(OSError):
    """どの宛先にもつながらなかった。"""


def _connect(address, timeout, source_address=None) -> socket.socket:
    """``socket.create_connection`` と同じ。つながらないときは、宛先ごとの理由を並べる。

    標準の処理は最後の宛先の理由だけを返す。api.anthropic.com は IPv4 と IPv6 の宛先を持ち、IPv6 の経路が無い Mac では、
    本当の理由（IPv4）が、必ず出る IPv6 の「No route to host」に隠れていた（2026-12-25。docs/handover.md §4-41）。
    """
    try:
        return socket.create_connection(address, timeout, source_address, all_errors=True)
    except ExceptionGroup as group:
        reasons = "、".join(f"{type(e).__name__}: {e}" for e in group.exceptions)
        raise _AllAddressesFailed(reasons) from group


class _HTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = _connect


class _HTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_HTTPSConnection, req, context=self._context)


_opener = urllib.request.build_opener(_HTTPSHandler)


def fetch_raw(token: str, timeout: float = 15) -> dict:
    req = urllib.request.Request(
        USAGE_URL,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "anthropic-beta": BETA_HEADER,
        },
    )
    try:
        with _opener.open(req, timeout=timeout) as resp:
            body = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise UsageError("ログイン切れ（Claude Code を起動すると戻ります）") from e
        if e.code == 429:
            raw = e.headers.get("Retry-After") if e.headers else None
            seconds = parse_retry_after(raw)
            raise UsageError("取得の間隔を空けています", seconds, rate_limited=True,
                             detail=describe_rate_limit(raw, seconds, e.headers)) from e
        raise UsageError(f"取得に失敗しました（HTTP {e.code}）") from e
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as e:
        # HTTPException は、応答が途中で切れたとき（IncompleteRead）など。OSError ではないので別に書く
        raise UsageError("通信できません", detail=describe_connection_error(e), transient=True) from e
    except ValueError as e:
        raise UsageError("応答を読めません") from e
    if not isinstance(body, dict):
        raise UsageError("応答を読めません")
    return body


def _parse_time(value) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        when = datetime.fromisoformat(value)
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def _percent(value) -> float | None:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        return None
    return float(value)


def _limits(body: dict) -> list[dict]:
    limits = body.get("limits")
    return [e for e in limits if isinstance(e, dict)] if isinstance(limits, list) else []


def _pick(entries: list[dict]) -> dict | None:
    """同じ枠が複数あれば、いま効いている枠（is_active）を優先する。"""
    if not entries:
        return None
    return next((e for e in entries if e.get("is_active") is True), entries[0])


def _model_matches(entry: dict, model: str) -> bool:
    scoped = ((entry.get("scope") or {}).get("model")) or {}
    name = scoped.get("display_name")
    model_id = scoped.get("id")
    wanted = model.casefold()
    return (isinstance(name, str) and name.strip().casefold() == wanted) or (
        isinstance(model_id, str) and wanted in model_id.casefold()
    )


def _from_limit(label: str, entry: dict | None) -> Meter | None:
    if entry is None:
        return None
    return Meter(label, _percent(entry.get("percent")), _parse_time(entry.get("resets_at")))


def _from_window(label: str, window) -> Meter | None:
    if not isinstance(window, dict):
        return None
    return Meter(label, _percent(window.get("utilization")), _parse_time(window.get("resets_at")))


def meter_labels(model: str = "Fable") -> tuple[str, str, str]:
    """3 本のメーターの名前（5 時間・週次・モデル別週次）。値が無いときの画面にも使う。"""
    return "5時間", "週次", f"{model}週次"


def parse_usage(body: dict, model: str = "Fable") -> tuple[Meter, ...]:
    """応答から「5 時間・週次・モデル別週次」の 3 本を取り出す。

    ``limits`` 配列を正とし、無い場合だけ旧来の ``five_hour`` / ``seven_day`` を使う。
    モデル別の週次上限は ``limits`` の ``kind: "weekly_scoped"`` にしか現れない。
    """
    session_label, weekly_label, scoped_label = meter_labels(model)
    limits = _limits(body)
    session = _from_limit(session_label, _pick([e for e in limits if e.get("kind") == "session"]))
    weekly = _from_limit(weekly_label, _pick([e for e in limits if e.get("kind") == "weekly_all"]))
    scoped = _from_limit(
        scoped_label,
        _pick([e for e in limits if e.get("kind") == "weekly_scoped" and _model_matches(e, model)]),
    )
    # limits があるときは、5 時間の枠も limits だけで決める。検証済みの Ultra には 5 時間の制限が無い
    # （公式の記事「What is the Ultra plan?」）。古い five_hour が残っていても使わず、無くなったことが画面に出るようにする
    legacy_session = None if limits else _from_window(session_label, body.get("five_hour"))
    return (
        session or legacy_session or Meter(session_label, None, None),
        weekly or _from_window(weekly_label, body.get("seven_day")) or Meter(weekly_label, None, None),
        scoped or Meter(scoped_label, None, None),
    )


def describe_limits(body: dict) -> tuple[str, ...]:
    """limits の枠を「種類（モデル）」で並べる。is_active が true の枠には「・is_active」を付ける。

    API の形は公式に説明されていないので、5 時間の制限が外れたときなどに何が変わったかを、ログで追えるようにする。
    """
    described = []
    for entry in _limits(body):
        text = str(entry.get("kind"))
        model = (((entry.get("scope") or {}).get("model")) or {}).get("display_name")
        if isinstance(model, str):
            text += f"（{model}）"
        if entry.get("is_active") is True:
            text += "・is_active"
        described.append(text)
    return tuple(described)


def fetch_snapshot(model: str = "Fable") -> Snapshot:
    body = fetch_raw(read_access_token())
    try:
        return Snapshot(parse_usage(body, model), datetime.now(timezone.utc), describe_limits(body))
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError) as e:
        # 文書化されていない API なので、項目の形が変わっても常駐を落とさず、画面に理由を出す
        raise UsageError("応答を読めません", detail=type(e).__name__) from e


def save_snapshot(path: str | Path, snapshot: Snapshot, model: str) -> None:
    """最後に取れた値を保存する（起動し直した直後に取得を断られても、画面を空にしないため）。

    残すのは画面に出す値（枠の名前・使用率・リセットの時刻）と取得の時刻だけ。API の応答やトークンは残さない。
    """
    data = {"model": model, "fetched_at": snapshot.fetched_at.isoformat(),
            "meters": [{"label": m.label, "percent": m.percent,
                        "resets_at": m.resets_at.isoformat() if m.resets_at else None} for m in snapshot.meters]}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")  # 書いている途中で止まっても、前の内容を壊さない
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def load_snapshot(path: str | Path, model: str, now: datetime | None = None) -> Snapshot | None:
    """``save_snapshot`` の値を読む。無い・読めない・古い（``SAVED_LIMIT`` を過ぎた）・枠のリセットを過ぎた・別のモデルのものなら
    None。"""
    now = now or datetime.now(timezone.utc)
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        meters = tuple(Meter(str(m["label"]), _percent(m["percent"]),
                             datetime.fromisoformat(m["resets_at"]) if m["resets_at"] else None) for m in data["meters"])
        fetched_at = datetime.fromisoformat(data["fetched_at"])
        fresh = (timedelta(0) <= now - fetched_at <= SAVED_LIMIT
                 and all(m.resets_at is None or m.resets_at > now for m in meters))
        return Snapshot(meters, fetched_at) if fresh and data["model"] == model and meters else None
    except (OSError, AttributeError, KeyError, TypeError, ValueError):
        return None
