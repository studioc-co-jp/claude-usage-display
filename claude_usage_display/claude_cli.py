"""Claude Code の利用枠を、Claude Code 自身のコマンド（``claude -p "/usage"``）で読む（既定。2026-12-27 から）。

    claude -p /usage --output-format json --no-session-persistence --safe-mode

ログイン用のトークンは Claude Code が自分で使い、このプログラムは読まない（docs/handover.md §4-44）。2.1.358 で確かめたこと:

- モデルは呼ばれない（``num_turns`` 0・費用 0）。``result`` の文に ``Current week (all models): 72% used · … · resets
  Dec 28 at 10am (Asia/Tokyo)`` の形の行がある。モデル別の週次（``Current week (Fable)``）も入る
- そのままでは 1 回に約 10 秒、CPU を約 8 秒使い、Mac が重いと 90 秒でも終わらない。ほとんどは、画面に出さない
  「この Mac の会話の記録の集計」にかかる。このコマンドにだけ、会話の記録（``~/.claude/projects``）を読ませないと、
  約 1 秒・CPU 約 0.3 秒で同じ値が返る（``sandbox-exec``。無ければ、そのまま実行する）
- **取得に失敗しても終了コードは 0 で、最大 60 分前に保存した値を、何の印も付けずに返す**（通信を止めて確かめた）。
  実際に取れた時刻は ``~/.claude.json`` の ``cachedUsageUtilization.fetchedAtMs`` にあるので、それを値の時刻にする。
  ``STALE_SECONDS`` より古ければ、取得の失敗として扱う
- ログインを読めないときは、利用枠の行が無い費用の文だけを返す（これも終了コード 0。環境変数 ``USER`` が無くても同じ）
- 途中で SIGTERM を送ると、自分で後始末をして 1 秒以内に終わる（終了コードは 0 か 143。2026-12-28）。打ち切るときは、
  ログインの更新を書き込む途中で切らないよう、SIGKILL の前に SIGTERM を送って少し待つ
- 古い版が ``/usage`` を命令として扱わず、モデルに送って枠を使ったときは、以後 1 日は呼ばない
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .usage import Meter, Snapshot, UsageError, meter_labels

log = logging.getLogger(__name__)

ARGS = ("-p", "/usage", "--output-format", "json", "--no-session-persistence", "--safe-mode")
SANDBOX = "/usr/bin/sandbox-exec"
PROFILE = '(version 1)(allow default)(deny file-read-data (subpath (param "HISTORY")))'
HISTORY = Path.home() / ".claude/projects"
TIMEOUT_SECONDS = 90
FINISH_SECONDS = 3  # 打ち切るとき、SIGTERM を送ってから SIGKILL までに待つ時間
STALE_SECONDS = 15 * 60
# launchd は PATH を渡さないので、公式のインストーラーと Homebrew の置き場所も探す
SEARCH_PATHS = (Path.home() / ".local/bin/claude", Path("/opt/homebrew/bin/claude"), Path("/usr/local/bin/claude"))
WORKDIR = Path.home() / "Library/Application Support/claude-usage-display/claude"
STATE = Path.home() / ".claude.json"  # 取得の時刻だけを読む。ほかの項目は使わず、書き込みもしない

_LINE = re.compile(r"^Current (session|week)(?: \((.+?)\))?:\s*(\d+(?:\.\d+)?)% used\b(.*)$")
_RESET = re.compile(r"resets\s+(?:([A-Z][a-z]{2})[a-z]*\s+(\d{1,2})(?:,\s*(\d{4}))?(?:,|\s+at)?\s+)?"
                    r"(\d{1,2})(?::(\d{2}))?\s*([ap]m)\b(?:\s*\(([^)]+)\))?", re.IGNORECASE)
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


def parse_reset(text: str, now: datetime) -> datetime:
    """「resets Dec 28 at 10am (Asia/Tokyo)」を日時にする。年が無ければ now にいちばん近い年、日付が無ければ次に来る時刻。

    now は値が取れた時刻。リセットは必ずそれより後なので、日付が無い 10am を、10 時過ぎに取れた値で「今日」と読まない
    （週次のリセットの 24 時間前に「リセット済み」になる。2.1.100 は 24 時間以内の日付を省き、2.1.358 は省かない）。
    1 分のゆとりは、端数を切り捨てた時刻（9:59:59.9 が 9:59am）のため。
    """
    match = _RESET.search(text)
    if match is None:
        raise ValueError("リセットの時刻の形が違う")
    month, day, year, hour, minute, half, zone = match.groups()
    tz = ZoneInfo(zone) if zone else now.astimezone().tzinfo
    if not 1 <= int(hour) <= 12:
        raise ValueError("リセットの時刻の形が違う")
    clock = {"hour": int(hour) % 12 + (12 if half.lower() == "pm" else 0), "minute": int(minute or 0)}
    local = now.astimezone(tz)
    if month is None:
        when = local.replace(second=0, microsecond=0, **clock)
        return when if when > local - timedelta(minutes=1) else when + timedelta(days=1)
    number = _MONTHS.index(month.lower()) + 1
    years = (int(year),) if year else (local.year - 1, local.year, local.year + 1)
    found = []
    for y in years:
        try:
            found.append(datetime(y, number, int(day), tzinfo=tz, **clock))
        except ValueError:  # うるう日が無い年
            pass
    return min(found, key=lambda when: abs(when - now))  # 1 つも無ければ ValueError


def parse_output(stdout: str, now: datetime, model: str = "Fable") -> Snapshot:
    """コマンドの出力から「5 時間・週次・モデル別週次」の 3 本を取り出す。now は値が取れた時刻。"""
    body = json.loads(stdout)
    if not isinstance(body, dict):
        raise UsageError("応答を読めません")
    if body.get("num_turns"):
        raise UsageError("Claude Code の更新が要ります", 86400, detail="/usage が命令として扱われず、モデルに送られました")
    text = body.get("result")
    if body.get("is_error") or not isinstance(text, str):
        raise UsageError("利用枠を読めません", detail=f"subtype: {body.get('subtype')}")
    labels = meter_labels(model)
    meters: dict[int, Meter] = {}
    kinds = []
    for line in text.splitlines():
        match = _LINE.match(line.strip())
        if match is None:
            continue
        window, scope, percent, rest = match.groups()
        kinds.append(window + (f"（{scope}）" if scope else ""))
        name = (scope or "").casefold().removesuffix(" only")
        index = 0 if window == "session" else 1 if name in ("", "all models") else 2 if name == model.casefold() else None
        if index is not None:
            resets_at = parse_reset(rest, now) if "resets" in rest else None
            meters[index] = Meter(labels[index], float(percent), resets_at)
    if not kinds:
        if "subscription" in text:
            raise UsageError("利用枠を読めません", detail="利用枠の行がありません")
        raise UsageError("Claude Code へのログインが要ります", detail="サブスクリプションのログインを読めません")
    return Snapshot(tuple(meters.get(i, Meter(label, None, None)) for i, label in enumerate(labels)), now, tuple(kinds))


def _without_history() -> list[str]:
    """会話の記録を読ませずに実行するための前置き。"""
    return [SANDBOX, "-D", f"HISTORY={HISTORY}", "-p", PROFILE] if os.access(SANDBOX, os.X_OK) else []


def find_claude() -> str | None:
    return shutil.which("claude") or next((str(p) for p in SEARCH_PATHS if os.access(p, os.X_OK)), None)


def _run(command: list[str], timeout: float, **options) -> subprocess.CompletedProcess:
    """コマンドを実行する。時間切れと終了の合図では、まず SIGTERM で終わらせる（``subprocess.run`` はすぐ SIGKILL を送る）。"""
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               encoding="utf-8", errors="replace", **options)
    try:
        stdout, _ = process.communicate(timeout=timeout)
    except BaseException:  # 終了の合図（__main__._Stopping）も含む
        try:
            process.terminate()
            process.wait(timeout=FINISH_SECONDS)
        except subprocess.TimeoutExpired:
            pass
        finally:
            process.kill()  # 終わっていれば何もしない
            process.wait()
            process.stdout.close()
        raise
    return subprocess.CompletedProcess(command, process.returncode, stdout)


class ClaudeReader:
    """``claude`` を実行して利用枠を読む。"""

    def __init__(self, claude: str | None = None, workdir: Path = WORKDIR, state: Path = STATE, run=_run):
        self.claude, self.workdir, self.state, self.run = claude, Path(workdir), Path(state), run
        self.time_missing = False

    def _measured_at(self, now: datetime) -> datetime:
        """値が実際に取れた時刻。読めなければ今（その間は、保存された古い値を見分けられない）。"""
        try:
            value = json.loads(self.state.read_text(encoding="utf-8"))["cachedUsageUtilization"]["fetchedAtMs"]
            at = datetime.fromtimestamp(value / 1000, timezone.utc)
        except (OSError, KeyError, TypeError, ValueError, OverflowError) as e:
            if not self.time_missing:
                log.warning("利用枠が取れた時刻を読めないので、コマンドを実行した時刻を使います（%s）", type(e).__name__)
                self.time_missing = True
            return now
        self.time_missing = False
        return min(at, now)

    def fetch(self, model: str = "Fable") -> Snapshot:
        path = self.claude or find_claude()
        if path is None:
            raise UsageError("claude（Claude Code）が見つかりません")
        try:
            self.workdir.mkdir(parents=True, exist_ok=True)
            result = self.run([*_without_history(), path, *ARGS], timeout=TIMEOUT_SECONDS, cwd=self.workdir,
                              env={**os.environ, "DISABLE_AUTOUPDATER": "1"})
        except subprocess.TimeoutExpired as e:
            raise UsageError("Claude Code の応答がありません", detail=f"{TIMEOUT_SECONDS} 秒") from e
        except OSError as e:
            raise UsageError("Claude Code を起動できません", detail=type(e).__name__) from e
        now = datetime.now(timezone.utc)
        at = self._measured_at(now)
        try:
            snapshot = parse_output(result.stdout or "", at, model)
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError) as e:
            # 文の形は約束されていないので、変わっても常駐を落とさず、画面に理由を出す
            raise UsageError("応答を読めません", detail=f"{type(e).__name__}、終了コード {result.returncode}") from e
        if (now - at).total_seconds() > STALE_SECONDS:
            raise UsageError("利用枠を更新できません", detail=f"Claude Code が返したのは {at.astimezone():%H:%M:%S} の値")
        return snapshot
