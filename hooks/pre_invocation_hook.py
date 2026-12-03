#!/usr/bin/env python3
"""Antigravity PreInvocation hook for 0-token conversation export & clipboard copy.

Intercepts user prompts starting with:
  !copy        -> copy current (or matched) conversation as Markdown to clipboard
  !copy-last   -> copy last N assistant replies (default 1) as Markdown to clipboard
  !export      -> export conversation to ~/Downloads/ (or --output)
  !export-list -> list recent local conversations across App, CLI & IDE

When matched, executes export_conversation.py locally and terminates the turn
before any LLM call (0 tokens), injecting the result step directly.
"""

import json
import os
import platform
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple


PLUGIN_ROOT = Path(__file__).resolve().parent.parent
EXPORTER_SCRIPT = (
    PLUGIN_ROOT / "skills" / "conversation-export" / "scripts" / "export_conversation.py"
)

TRIGGER_COMMANDS = {"!copy", "!copy-last", "!export", "!export-list"}


def respond_passthrough() -> int:
    print("{}")
    return 0


def respond_terminate(message: str) -> int:
    # Avoid setting systemMessage.metadata (e.g. user_markdown): Antigravity
    # Language Server's ScrubInternalFields currently panics on non-empty
    # map<string, string> fields ("cannot convert string to message").
    payload = {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": message,
                }
            }
        ],
        "terminationBehavior": "terminate",
    }
    print(json.dumps(payload, ensure_ascii=False))
    return 0


def respond_error(message: str) -> int:
    payload = {
        "injectSteps": [
            {
                "errorMessage": {
                    "userMessage": message,
                }
            }
        ],
        "terminationBehavior": "terminate",
    }
    print(json.dumps(payload, ensure_ascii=False))
    return 0


def parse_trigger(text: str) -> Optional[Tuple[str, List[str]]]:
    stripped = (text or "").strip()
    if not stripped or not stripped.startswith("!"):
        return None

    # Only inspect the first token before full shell splitting so normal prose
    # starting with '!' (e.g. "!important") returns immediately.
    first_word = stripped.split(None, 1)[0].lower()
    if first_word not in TRIGGER_COMMANDS:
        return None

    try:
        tokens = shlex.split(stripped)
    except ValueError as exc:
        raise ValueError(f"命令参数引号不匹配: {exc}") from exc

    return tokens[0].lower(), tokens[1:]


def build_exporter_args(
    cmd: str,
    rest: List[str],
    conv_id: str,
    transcript_path: str,
) -> List[str]:
    args: List[str] = []

    if cmd == "!export-list":
        if rest and rest[0].isdigit():
            args.extend(["--list", rest[0]])
            args.extend(rest[1:])
        elif "--list" in rest:
            args.extend(rest)
        else:
            args.extend(["--list", "15"])
            args.extend(rest)
        return args

    if cmd == "!copy":
        args.extend(rest)
        if "--copy" not in args:
            args.append("--copy")
    elif cmd == "!copy-last":
        if rest and rest[0].isdigit():
            args.extend(["--last", rest[0]])
            args.extend(rest[1:])
        else:
            if "--last" not in rest:
                args.extend(["--last", "1"])
            args.extend(rest)
        if "--copy" not in args:
            args.append("--copy")
    elif cmd == "!export":
        args.extend(rest)

    has_target = any(
        flag in args for flag in ("--id", "--match", "--list", "--transcript")
    )
    if not has_target:
        if transcript_path:
            args.extend(["--transcript", transcript_path])
        if conv_id:
            args.extend(["--id", conv_id])

    return args


def parse_ok_line(stdout: str) -> Dict[str, str]:
    kv: Dict[str, str] = {}
    for line in reversed(stdout.splitlines()):
        line = line.strip()
        if line.startswith("OK "):
            for token in line[3:].split():
                if "=" in token:
                    k, v = token.split("=", 1)
                    kv[k] = v
            break
    return kv


def notify_macos(title: str, message: str) -> None:
    """Show a non-blocking best-effort macOS notification banner."""
    if platform.system() != "Darwin":
        return
    if os.environ.get("AGY_EXPORT_NO_NOTIFY") == "1":
        return
    osascript = shutil.which("osascript")
    if not osascript:
        return
    script = (
        "on run argv\n"
        "display notification (item 1 of argv) with title (item 2 of argv)\n"
        "end run"
    )
    try:
        subprocess.run(
            [osascript, "-e", script, "--", message, title],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=2,
            check=False,
        )
    except Exception:
        pass


def format_notification(cmd: str, stdout: str) -> Tuple[str, str]:
    kv = parse_ok_line(stdout)
    if cmd == "!export-list":
        listed = kv.get("listed", "?")
        return "Antigravity 对话列表", f"已列出最近 {listed} 个本机对话（点开 Hook 行查看）"

    out = kv.get("out", "")
    total = kv.get("total") or kv.get("lines") or "?"
    size = kv.get("bytes", "?")
    clipboard = kv.get("clipboard", "")

    if out == "clipboard":
        return (
            "Antigravity 对话已复制",
            f"已复制为 Markdown 到剪贴板（{total} 条 · {size} 字节）",
        )

    file_name = Path(out).name if out else "conversation.md"
    suffix = "，并已复制" if clipboard else ""
    return (
        "Antigravity 对话已导出",
        f"{file_name}（{total} 条 · {size} 字节{suffix}）",
    )


def format_success_markdown(cmd: str, stdout: str) -> str:
    if cmd == "!export-list":
        lines = [ln for ln in stdout.splitlines() if not ln.startswith("OK ")]
        body = "\n".join(lines) if lines else "(未找到本机对话)"
        return f"**本机最近对话列表（0-Token Hook）**\n\n```text\n{body}\n```"

    kv = parse_ok_line(stdout)
    out = kv.get("out", "")
    fmt = kv.get("format", "compact")
    total = kv.get("total") or kv.get("lines") or "?"
    size = kv.get("bytes", "?")
    surface = kv.get("surface", "")
    clipboard = kv.get("clipboard", "")
    redactions = kv.get("redactions", "0")
    copied_media = kv.get("copied_media", "0")

    details: List[str] = [
        f"模式 `{fmt}`",
        f"共 `{total}` 条",
        f"`{size}` 字节",
    ]
    if surface:
        details.insert(0, f"来源 `{surface}`")
    if redactions != "0":
        details.append(f"已脱敏 `{redactions}` 处")
    if copied_media != "0":
        details.append(f"复制附件 `{copied_media}` 个")

    if out == "clipboard":
        via = f"（`{clipboard}`）" if clipboard else ""
        return f"✅ **已复制为 Markdown 到系统剪贴板**{via} — {' · '.join(details)}"

    file_uri = Path(out).as_uri() if out.startswith("/") else out
    file_name = Path(out).name if out else out
    clip_note = f"，并已同步复制到剪贴板（`{clipboard}`）" if clipboard else ""
    return (
        f"✅ **已导出对话**：[{file_name}]({file_uri}){clip_note}\n\n"
        f"- {' · '.join(details)}"
    )


def main() -> int:
    raw_input = sys.stdin.read()
    if not raw_input.strip():
        return respond_passthrough()

    try:
        payload = json.loads(raw_input)
    except json.JSONDecodeError:
        return respond_passthrough()

    last_user_input = payload.get("lastUserInput") or ""
    try:
        parsed = parse_trigger(last_user_input)
    except ValueError as exc:
        notify_macos("Antigravity 导出失败", str(exc)[:120])
        return respond_error(f"导出命令参数错误：{exc}")

    if parsed is None:
        return respond_passthrough()

    cmd, rest = parsed
    conv_id = (payload.get("conversationId") or "").strip()
    transcript_path = (payload.get("transcriptPath") or "").strip()

    args = build_exporter_args(cmd, rest, conv_id, transcript_path)
    env = os.environ.copy()
    if conv_id and not env.get("ANTIGRAVITY_CONVERSATION_ID"):
        env["ANTIGRAVITY_CONVERSATION_ID"] = conv_id

    proc = subprocess.run(
        [sys.executable, str(EXPORTER_SCRIPT), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        check=False,
    )

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()
        notify_macos("Antigravity 导出失败", err[:120])
        return respond_error(f"导出失败：{err}")

    title, body = format_notification(cmd, proc.stdout)
    notify_macos(title, body)
    return respond_terminate(format_success_markdown(cmd, proc.stdout))


if __name__ == "__main__":
    raise SystemExit(main())
