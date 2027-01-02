"""Codex（OpenAI）の利用枠を、公式のコマンド（``codex app-server``）で読む。

OpenAI の API を自分で呼ばず、``codex`` に聞く。``codex`` は自分のログイン情報で認証するので、このプログラムは
``~/.codex/auth.json`` を読まない。

- ``codex app-server`` は、標準入出力で 1 行 1 つの JSON をやり取りする（https://developers.openai.com/codex/app-server）。
  ``initialize`` → ``initialized`` → ``account/rateLimits/read`` の順に送ると、枠が返る。会話は始めないので、枠は
  使わない。コマンドの説明では「experimental」なので、形が変わったら画面に理由を出す
- 応答の ``rateLimits`` の ``primary``・``secondary`` に、``usedPercent``・``windowDurationMins``（枠の長さ）・
  ``resetsAt``（UNIX 時刻）がある。**どちらが週の枠かは決まっていない**ので、枠の長さで選ぶ。Plus は primary が
  5 時間（300）、secondary が 1 週間（10080）、無料のプランは primary が 30 日（43200）だけだった（2027-01-03、
  codex-cli 0.180.0-alpha.5.1 で確かめた。docs/handover.md §4-46）
- 1 回 0.7〜1 秒。``~/.codex/`` の中の、Codex 自身のログ（SQLite）に書き込みがある。標準入力を閉じると、すぐに終わる
- Plus の枠は ChatGPT と共通（https://help.openai.com/en/articles/20001625）
"""

from __future__ import annotations

import json
import os
import select
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from .usage import Meter, Snapshot

WEEK = 7 * 24 * 60  # 分
TIMEOUT_SECONDS = 30
FINISH_SECONDS = 3  # 終わらせるときに待つ秒数
MAX_BYTES = 4 * 1024 * 1024  # 応答の大きさの上限
WORKDIR = Path.home() / "Library" / "Application Support" / "claude-usage-display" / "codex"
# launchd は PATH を渡さない。ChatGPT のアプリに入っているものも探す
SEARCH_PATHS = ("/opt/homebrew/bin/codex", "/usr/local/bin/codex",
                "/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex")
READ_ID = 2
MESSAGES = (
    {"id": 1, "method": "initialize",
     "params": {"clientInfo": {"name": "claude-usage-display", "title": "claude-usage-display", "version": "1"}}},
    {"method": "initialized"},
    {"id": READ_ID, "method": "account/rateLimits/read"},
)


class CodexError(Exception):
    """取得に失敗した。``message`` は画面に出す短い日本語。``detail`` はログにだけ残す補足。"""

    permanent = False

    def __init__(self, message: str, detail: str | None = None):
        super().__init__(message)
        self.message = message
        self.detail = detail


def find_codex(explicit: str | None = None) -> str | None:
    if explicit:
        return explicit if os.access(explicit, os.X_OK) else None
    return shutil.which("codex") or next((path for path in SEARCH_PATHS if os.access(path, os.X_OK)), None)


def period_name(minutes: int | None) -> str:
    """枠の長さの名前。"""
    if not minutes:
        return ""
    if minutes == WEEK:
        return "週次"
    days = minutes / (24 * 60)
    if 28 <= days <= 31:
        return "月間"
    return f"{round(days)}日" if days >= 1 else f"{round(minutes / 60)}時間"


def parse_limits(response: dict, now: datetime) -> Snapshot:
    """``account/rateLimits/read`` の応答から、週の枠（無ければいちばん長い枠）を 1 つ取り出す。名前は枠の長さ。"""
    error = response.get("error")
    if error:
        text = str(error.get("message", "")).lower()
        if "authentication" in text or "log in" in text or "login" in text:
            raise CodexError("ログインしていません")
        # 説明の文には利用者を識別する値が入りうるので、番号だけを残す
        raise CodexError("利用枠を読めません", f"エラー {error.get('code')}")
    limits = response["result"]["rateLimits"]
    windows = [w for w in (limits.get("primary"), limits.get("secondary"))
               if w and isinstance(w.get("usedPercent"), (int, float))]
    if not windows:
        raise CodexError("利用枠が応答にありません")
    window = max(windows, key=lambda w: (w.get("windowDurationMins") == WEEK, w.get("windowDurationMins") or 0))
    resets_at = window.get("resetsAt")
    return Snapshot((Meter(period_name(window.get("windowDurationMins")), float(window["usedPercent"]),
                           datetime.fromtimestamp(resets_at, timezone.utc) if resets_at else None),), now)


def ask(command: list[str], timeout: float, **options) -> dict:
    """``codex app-server`` を起動して、枠の応答を 1 つ受け取って終わらせる。"""
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **options)
    try:
        process.stdin.write("".join(json.dumps(m) + "\n" for m in MESSAGES).encode())
        process.stdin.flush()  # 閉じると、答える前に終わる
        deadline = time.monotonic() + timeout
        received = b""
        while True:
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([process.stdout], [], [], left)[0]:
                raise CodexError("応答がありません", f"{timeout:g} 秒")
            chunk = os.read(process.stdout.fileno(), 65536)
            if not chunk:
                raise CodexError("応答を読めません", "答える前に終わりました")
            *lines, received = (received + chunk).split(b"\n")
            if len(received) > MAX_BYTES:
                raise CodexError("応答を読めません", "大きすぎます")
            for line in lines:
                try:
                    value = json.loads(line)
                except ValueError:
                    continue
                if isinstance(value, dict) and value.get("id") == READ_ID and "method" not in value:
                    return value
    finally:  # 終了の合図（__main__._Stopping）のときも、プロセスを残さない
        try:
            try:
                process.stdin.close()
            except OSError:  # 先に終わっていた
                pass
            try:
                process.wait(timeout=FINISH_SECONDS)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(timeout=FINISH_SECONDS)
        except subprocess.TimeoutExpired:
            pass
        finally:
            process.kill()  # 終わっていれば何もしない
            process.wait()
            process.stdout.close()


class CodexReader:
    """``codex`` を実行して利用枠を読む。"""

    def __init__(self, codex: str | None = None, workdir: Path = WORKDIR, ask=ask):
        self.codex, self.workdir, self.ask = codex, Path(workdir), ask

    def fetch(self, now: datetime | None = None) -> Snapshot:
        path = find_codex(self.codex)
        if path is None:
            raise CodexError("codex が見つかりません")
        try:
            self.workdir.mkdir(parents=True, exist_ok=True)
            response = self.ask([path, "app-server"], TIMEOUT_SECONDS, cwd=self.workdir)
        except OSError as e:
            raise CodexError("codex を起動できません", type(e).__name__) from e
        try:
            return parse_limits(response, now or datetime.now(timezone.utc))
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError) as e:  # 形が変わっても、常駐を落とさない
            raise CodexError("応答を読めません", type(e).__name__) from e
