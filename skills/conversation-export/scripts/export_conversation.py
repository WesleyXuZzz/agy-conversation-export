#!/usr/bin/env python3
"""Deterministic local exporter for Antigravity (App, CLI & IDE) conversation transcripts."""

import argparse
import json
import locale
import os
import platform
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_BRAIN_CANDIDATES: List[Tuple[str, Path]] = [
    ("app", Path.home() / ".gemini" / "antigravity" / "brain"),
    ("cli", Path.home() / ".gemini" / "antigravity-cli" / "brain"),
    ("ide", Path.home() / ".gemini" / "antigravity-ide" / "brain"),
]
DEFAULT_OUTPUT_DIR = Path.home() / "Downloads"
LOCAL_TZ = datetime.now().astimezone().tzinfo
# Keep in sync with TRIGGER_COMMANDS in hooks/pre_invocation_hook.py.
HOOK_TRIGGER_COMMANDS = {"!copy", "!copy-last", "!export", "!export-list"}


def detect_lang() -> str:
    """Detect output language ('zh' or 'en') via AGY_EXPORT_LANG or system locale."""
    override = (os.environ.get("AGY_EXPORT_LANG") or "").strip().lower()
    if override:
        if override.startswith("zh"):
            return "zh"
        if override.startswith("en"):
            return "en"

    for key in ("LC_ALL", "LC_MESSAGES", "LANG"):
        val = (os.environ.get(key) or "").strip().lower()
        if val:
            return "zh" if val.startswith("zh") else "en"

    try:
        sys_loc = (locale.getlocale()[0] or "").lower()
    except Exception:
        sys_loc = ""
    return "zh" if sys_loc.startswith("zh") else "en"


def msg_i18n(zh: str, en: str) -> str:
    return zh if detect_lang() == "zh" else en

USER_REQUEST_RE = re.compile(
    r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.DOTALL
)

# Conservative credential redaction patterns (used only when --redact is set).
REDACT_PATTERNS: List[Tuple[re.Pattern, str]] = [
    # Explicit Chinese/English password or secret labels
    (
        re.compile(
            r"(?i)((?:密码|口令|password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key)\s*[:：=]\s*)(['\"]?)([^\s'\"`<>）,，。；;]+)\2"
        ),
        r"\1\2[REDACTED]\2",
    ),
    # Inline Chinese phrasing like "密码abc123#"
    (
        re.compile(r"(密码)([A-Za-z0-9_@#$%^&*!.\-+]{4,})"),
        r"\1[REDACTED]",
    ),
    # Authorization Bearer tokens
    (
        re.compile(r"(?i)(Bearer\s+)([A-Za-z0-9._\-~+/=]{12,})"),
        r"\1[REDACTED]",
    ),
    # Common provider key prefixes
    (
        re.compile(
            r"\b(sk-[A-Za-z0-9_\-]{16,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b"
        ),
        "[REDACTED]",
    ),
]


def format_time(iso_str: str) -> str:
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        local_dt = dt.astimezone(LOCAL_TZ)
        offset = local_dt.strftime("%z")
        if len(offset) == 5:
            offset = f"{offset[:3]}:{offset[3:]}"
        return f"{local_dt.strftime('%Y-%m-%d %H:%M:%S')} {offset}".strip()
    except Exception:
        return iso_str


def extract_user_text(content: str) -> str:
    if not content:
        return ""
    m = USER_REQUEST_RE.search(content)
    if m:
        return m.group(1).strip()
    return content.strip()


def is_hook_command(text: str) -> bool:
    stripped = (text or "").strip()
    if not stripped or not stripped.startswith("!"):
        return False
    first_word = stripped.split(None, 1)[0].lower()
    return first_word in HOOK_TRIGGER_COMMANDS


def filter_hook_command_messages(
    messages: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Drop orphaned user messages intercepted by the export PreInvocation hook."""
    filtered: List[Dict[str, Any]] = []
    total = len(messages)
    for idx, msg in enumerate(messages):
        if msg["role"] == "user" and is_hook_command(msg["text"]):
            next_is_assistant = (
                idx + 1 < total and messages[idx + 1]["role"] == "assistant"
            )
            if not next_is_assistant:
                continue
        filtered.append(msg)
    return filtered


def redact_text(text: str) -> Tuple[str, int]:
    total = 0
    out = text
    for pattern, repl in REDACT_PATTERNS:
        out, count = pattern.subn(repl, out)
        total += count
    return out, total


def copy_to_clipboard(text: str) -> str:
    system = platform.system()
    candidates: List[List[str]] = []
    if system == "Darwin":
        candidates = [["pbcopy"]]
    elif system == "Windows":
        candidates = [["clip"]]
    else:
        candidates = [
            ["wl-copy"],
            ["xclip", "-selection", "clipboard"],
            ["xsel", "--clipboard", "--input"],
        ]

    last_err = ""
    blocked_path = ""
    for cmd in candidates:
        resolved = shutil.which(cmd[0])
        if not resolved:
            if system == "Darwin" and cmd[0] == "pbcopy" and os.path.exists("/usr/bin/pbcopy"):
                blocked_path = "/usr/bin/pbcopy"
            continue
        proc = subprocess.run(
            cmd,
            input=text.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if proc.returncode == 0:
            return cmd[0]
        last_err = proc.stderr.decode("utf-8", errors="replace").strip()

    if last_err:
        raise RuntimeError(
            msg_i18n(
                f"写入剪贴板失败: {last_err}",
                f"Failed to write to clipboard: {last_err}",
            )
        )
    if blocked_path:
        raise RuntimeError(
            msg_i18n(
                f"当前执行环境禁止运行 {blocked_path}（可能受沙盒限制），请在沙盒外重试。",
                f"Execution of {blocked_path} is blocked by the current environment (likely sandboxed); retry outside the sandbox.",
            )
        )
    raise RuntimeError(
        msg_i18n(
            f"未找到可用的系统剪贴板命令（当前系统: {system}）",
            f"No supported system clipboard command found (OS: {system})",
        )
    )


def resolve_brain_dirs(brain_dir_arg: Optional[str]) -> List[Tuple[str, Path]]:
    if brain_dir_arg:
        return [("custom", Path(os.path.expanduser(brain_dir_arg)))]
    return DEFAULT_BRAIN_CANDIDATES


def iter_conversation_entries(
    brain_dirs: List[Tuple[str, Path]],
) -> Tuple[int, List[Tuple[float, str, str, Path, str, str]]]:
    """Return (existing_dir_count, entries sorted by mtime desc)."""
    entries: List[Tuple[float, str, str, Path, str, str]] = []
    existing_dirs = 0

    for surface, brain_dir in brain_dirs:
        if not brain_dir.is_dir():
            continue
        existing_dirs += 1
        for child in brain_dir.iterdir():
            if not child.is_dir():
                continue
            log_dir = child / ".system_generated" / "logs"
            src = log_dir / "transcript_full.jsonl"
            if not src.is_file():
                src = log_dir / "transcript.jsonl"
            if not src.is_file():
                continue

            mtime = src.stat().st_mtime
            preview = ""
            fallback_preview = ""
            try:
                with src.open("r", encoding="utf-8") as f:
                    for raw in f:
                        raw = raw.strip()
                        if not raw:
                            continue
                        rec = json.loads(raw)
                        if (
                            rec.get("type") == "USER_INPUT"
                            and rec.get("source") == "USER_EXPLICIT"
                        ):
                            text = extract_user_text(rec.get("content", ""))
                            compact = " ".join(text.split())[:80]
                            if not fallback_preview and compact:
                                fallback_preview = compact
                            if is_hook_command(text):
                                continue
                            preview = compact
                            break
                if not preview:
                    preview = fallback_preview
            except Exception:
                preview = msg_i18n("(读取预览失败)", "(failed to read preview)")

            ts = datetime.fromtimestamp(mtime, tz=LOCAL_TZ).strftime("%Y-%m-%d %H:%M")
            entries.append((mtime, surface, child.name, src, ts, preview))

    entries.sort(key=lambda x: x[0], reverse=True)
    return existing_dirs, entries


def find_transcript_file(
    brain_dirs: List[Tuple[str, Path]], conv_id: str
) -> Tuple[str, Path]:
    checked: List[str] = []
    for surface, brain_dir in brain_dirs:
        log_dir = brain_dir / conv_id / ".system_generated" / "logs"
        full_path = log_dir / "transcript_full.jsonl"
        compact_path = log_dir / "transcript.jsonl"
        if full_path.is_file():
            return surface, full_path
        if compact_path.is_file():
            return surface, compact_path
        checked.append(str(log_dir))
    raise FileNotFoundError(
        msg_i18n(
            f"未找到对话 {conv_id} 的日志文件（已检查目录: {', '.join(checked)}）",
            f"Transcript file not found for conversation {conv_id} (checked: {', '.join(checked)})",
        )
    )


def find_conversation_by_keyword(
    brain_dirs: List[Tuple[str, Path]], keyword: str
) -> Tuple[str, str, Path]:
    existing_dirs, entries = iter_conversation_entries(brain_dirs)
    if existing_dirs == 0:
        dirs_str = ", ".join(str(p) for _, p in brain_dirs)
        raise FileNotFoundError(
            msg_i18n(
                f"未找到可用的 brain 目录: {dirs_str}",
                f"No available brain directories found: {dirs_str}",
            )
        )

    kw = keyword.lower().strip()
    for _, surface, conv_id, src, _, preview in entries:
        if preview and not is_hook_command(preview) and kw in preview.lower():
            return conv_id, surface, src
        # Fallback: scan user inputs in the transcript for a match
        try:
            with src.open("r", encoding="utf-8") as f:
                checked_msgs = 0
                for raw in f:
                    raw = raw.strip()
                    if not raw:
                        continue
                    rec = json.loads(raw)
                    if (
                        rec.get("type") == "USER_INPUT"
                        and rec.get("source") == "USER_EXPLICIT"
                    ):
                        text = extract_user_text(rec.get("content", ""))
                        if is_hook_command(text):
                            continue
                        if kw in text.lower():
                            return conv_id, surface, src
                        checked_msgs += 1
                        if checked_msgs >= 10:
                            break
        except Exception:
            continue

    raise FileNotFoundError(
        msg_i18n(
            f"未找到包含关键词 {keyword!r} 的本机对话",
            f"No local conversation found matching keyword {keyword!r}",
        )
    )


def resolve_output_path(
    output_arg: Optional[str], conv_id: str, fmt: str
) -> Path:
    ext = "jsonl" if fmt == "jsonl" else "md"
    default_name = f"conversation-{conv_id}.{ext}"
    if not output_arg:
        return DEFAULT_OUTPUT_DIR / default_name

    target = Path(os.path.expanduser(output_arg))
    if target.exists() and target.is_dir():
        return target / default_name
    if str(output_arg).endswith(os.sep) or (not target.suffix and not target.exists()):
        return target / default_name
    return target


def list_recent_conversations(
    brain_dirs: List[Tuple[str, Path]], limit: int
) -> int:
    existing_dirs, entries = iter_conversation_entries(brain_dirs)
    if existing_dirs == 0:
        dirs_str = ", ".join(str(p) for _, p in brain_dirs)
        print(
            "ERROR: "
            + msg_i18n(
                f"未找到可用的 brain 目录: {dirs_str}",
                f"No available brain directories found: {dirs_str}",
            ),
            file=sys.stderr,
        )
        return 1

    for idx, (_, surface, conv_id, _, ts, preview) in enumerate(entries[:limit], 1):
        print(f"{idx:2d}. [{surface}] {conv_id}  [{ts}]  {preview}")

    print(f"OK listed={min(len(entries), limit)} total_available={len(entries)}")
    return 0


def copy_media_files(
    messages: List[Dict[str, Any]], out_path: Path
) -> Tuple[int, Optional[Path]]:
    media_dir = out_path.parent / f"{out_path.stem}_media"
    copied = 0
    seen: Dict[str, str] = {}

    for msg in messages:
        new_media: List[str] = []
        for uri in msg["media"]:
            src = Path(uri)
            if uri in seen:
                new_media.append(seen[uri])
                continue
            if src.is_file():
                media_dir.mkdir(parents=True, exist_ok=True)
                dest_name = src.name
                dest = media_dir / dest_name
                if dest.exists() and dest.resolve() != src.resolve():
                    dest_name = f"{copied + 1}_{src.name}"
                    dest = media_dir / dest_name
                shutil.copy2(src, dest)
                rel = f"{media_dir.name}/{dest_name}"
                seen[uri] = rel
                new_media.append(rel)
                copied += 1
            else:
                new_media.append(uri)
        msg["media"] = new_media

    return copied, (media_dir if copied > 0 else None)


def export_jsonl(
    surface: str,
    src_path: Path,
    out_path: Optional[Path],
    do_redact: bool,
    do_copy: bool,
) -> int:
    redactions = 0
    lines = 0
    chunks: List[str] = []

    with src_path.open("r", encoding="utf-8") as fin:
        for raw in fin:
            if do_redact:
                cleaned, count = redact_text(raw)
                redactions += count
                chunks.append(cleaned)
            else:
                chunks.append(raw)
            lines += 1

    payload = "".join(chunks)
    clipboard_tool = ""
    if do_copy:
        clipboard_tool = copy_to_clipboard(payload)

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload, encoding="utf-8")

    size_bytes = len(payload.encode("utf-8"))
    parts = [
        f"OK surface={surface}",
        f"source={src_path}",
        f"out={out_path}" if out_path is not None else "out=clipboard",
        "format=jsonl",
        f"lines={lines}",
        f"redactions={redactions}",
        f"bytes={size_bytes}",
    ]
    if clipboard_tool:
        parts.append(f"clipboard={clipboard_tool}")
    print(" ".join(parts))
    return 0


def export_markdown(
    conv_id: str,
    surface: str,
    src_path: Path,
    out_path: Optional[Path],
    fmt: str,
    do_redact: bool,
    do_copy_media: bool,
    do_copy: bool,
    last_n: Optional[int],
) -> int:
    messages: List[Dict[str, Any]] = []

    with src_path.open("r", encoding="utf-8") as f:
        for raw in f:
            raw = raw.strip()
            if not raw:
                continue
            try:
                rec = json.loads(raw)
            except json.JSONDecodeError:
                continue

            rec_type = rec.get("type")
            source = rec.get("source")
            created_at = rec.get("created_at", "")
            content = rec.get("content", "")

            if rec_type == "USER_INPUT" and source == "USER_EXPLICIT":
                text = extract_user_text(content)
                media = [
                    m.get("uri", "")
                    for m in (rec.get("media") or [])
                    if isinstance(m, dict) and m.get("uri")
                ]
                if text or media:
                    ts = format_time(created_at)
                    messages.append(
                        {
                            "role": "user",
                            "time": ts,
                            "text": text,
                            "media": media,
                            "tools": [],
                        }
                    )
            elif rec_type == "PLANNER_RESPONSE" and source == "MODEL":
                text = (content or "").strip()
                tool_names = [
                    tc.get("name", "")
                    for tc in (rec.get("tool_calls") or [])
                    if isinstance(tc, dict) and tc.get("name")
                ]
                if text or (fmt == "full" and tool_names and last_n is None):
                    ts = format_time(created_at)
                    messages.append(
                        {
                            "role": "assistant",
                            "time": ts,
                            "text": text,
                            "media": [],
                            "tools": tool_names if fmt == "full" else [],
                        }
                    )

    messages = filter_hook_command_messages(messages)
    first_time = messages[0]["time"] if messages else ""
    last_time = messages[-1]["time"] if messages else ""

    if last_n is not None:
        assistant_msgs = [m for m in messages if m["role"] == "assistant" and m["text"]]
        if not assistant_msgs:
            print(
                "ERROR: "
                + msg_i18n(
                    "该对话中没有可导出的助手正文回复。",
                    "No assistant text replies found in this conversation.",
                ),
                file=sys.stderr,
            )
            return 1
        messages = assistant_msgs[-last_n:]
        first_time = messages[0]["time"]
        last_time = messages[-1]["time"]

    redactions = 0
    if do_redact:
        for msg in messages:
            if msg["text"]:
                msg["text"], count = redact_text(msg["text"])
                redactions += count

    copied_media = 0
    media_dir: Optional[Path] = None
    if do_copy_media and out_path is not None:
        copied_media, media_dir = copy_media_files(messages, out_path)

    user_cnt = sum(1 for m in messages if m["role"] == "user")
    asst_cnt = sum(1 for m in messages if m["role"] == "assistant")
    lang = detect_lang()

    # Single-reply copy mode: emit clean Markdown body directly (like Claude Code /copy).
    if last_n == 1 and do_copy and out_path is None:
        rendered = messages[0]["text"] + "\n"
    else:
        time_range = f"{first_time} ~ {last_time}" if (first_time or last_time) else "-"
        if lang == "zh":
            out_lines: List[str] = [
                f"# 对话导出：{conv_id}",
                "",
                f"- **对话 ID**：`{conv_id}`",
                f"- **来源客户端**：`{surface}`（`{src_path.name}`）",
                f"- **导出模式**：`{fmt}`"
                + (f"（最近 {len(messages)} 条助手回复）" if last_n is not None else "")
                + ("（已脱敏）" if do_redact else ""),
                f"- **起止时间**：{time_range}",
                f"- **消息总数**：{len(messages)} 条（用户 {user_cnt} 条 / 助手 {asst_cnt} 条）",
                "",
                "---",
                "",
            ]
        else:
            mode_notes: List[str] = []
            if last_n is not None:
                reply_word = "reply" if len(messages) == 1 else "replies"
                mode_notes.append(f"last {len(messages)} assistant {reply_word}")
            if do_redact:
                mode_notes.append("redacted")
            mode_suffix = f" ({', '.join(mode_notes)})" if mode_notes else ""
            out_lines = [
                f"# Conversation Export: {conv_id}",
                "",
                f"- **Conversation ID**: `{conv_id}`",
                f"- **Client**: `{surface}` (`{src_path.name}`)",
                f"- **Format**: `{fmt}`{mode_suffix}",
                f"- **Time Range**: {time_range}",
                f"- **Messages**: {len(messages)} total ({user_cnt} user / {asst_cnt} assistant)",
                "",
                "---",
                "",
            ]

        for idx, msg in enumerate(messages, 1):
            if lang == "zh":
                role_label = "用户" if msg["role"] == "user" else "助手"
                out_lines.append(f"## {idx}. {role_label}（{msg['time']}）")
            else:
                role_label = "User" if msg["role"] == "user" else "Assistant"
                out_lines.append(f"## {idx}. {role_label} ({msg['time']})")
            out_lines.append("")
            if msg["tools"]:
                tools_str = ", ".join(f"`{name}`" for name in msg["tools"])
                if lang == "zh":
                    out_lines.append(f"> 调用工具：{tools_str}")
                else:
                    out_lines.append(f"> Tool calls: {tools_str}")
                out_lines.append("")
            if msg["text"]:
                out_lines.append(msg["text"])
                out_lines.append("")
            if msg["media"]:
                out_lines.append(
                    "**附带媒体文件：**" if lang == "zh" else "**Attached Media:**"
                )
                for uri in msg["media"]:
                    if do_copy_media and out_path is not None and not Path(uri).is_absolute():
                        out_lines.append(f"- [{Path(uri).name}](./{uri})")
                    else:
                        out_lines.append(f"- `{uri}`")
                out_lines.append("")
            out_lines.append("---")
            out_lines.append("")

        rendered = "\n".join(out_lines)

    clipboard_tool = ""
    if do_copy:
        clipboard_tool = copy_to_clipboard(rendered)

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")

    size_bytes = len(rendered.encode("utf-8"))
    parts = [
        f"OK surface={surface}",
        f"source={src_path}",
        f"out={out_path}" if out_path is not None else "out=clipboard",
        f"format={fmt}",
        f"total={len(messages)}",
        f"user={user_cnt}",
        f"assistant={asst_cnt}",
        f"redactions={redactions}",
        f"copied_media={copied_media}",
        f"bytes={size_bytes}",
    ]
    if clipboard_tool:
        parts.append(f"clipboard={clipboard_tool}")
    if media_dir:
        parts.append(f"media_dir={media_dir}")
    print(" ".join(parts))
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export or copy a local Antigravity (App, CLI, or IDE) conversation to Markdown or JSONL."
    )
    parser.add_argument(
        "--id",
        dest="conv_id",
        help="Conversation ID (defaults to $ANTIGRAVITY_CONVERSATION_ID).",
    )
    parser.add_argument(
        "--match",
        help="Find the most recent conversation matching this keyword in user prompts (used when --id is omitted).",
    )
    parser.add_argument(
        "--format",
        choices=["compact", "full", "jsonl"],
        default="compact",
        help="Export format (default: compact).",
    )
    parser.add_argument(
        "--output",
        help="Output file or directory (default: ~/Downloads/conversation-<id>.<ext>; omitted when --copy is used alone).",
    )
    parser.add_argument(
        "--copy",
        action="store_true",
        help="Copy output to the system clipboard (skips writing a file unless --output is also specified).",
    )
    parser.add_argument(
        "--last",
        type=int,
        nargs="?",
        const=1,
        metavar="N",
        help="Export/copy only the last N assistant replies (default: 1, Markdown modes only).",
    )
    parser.add_argument(
        "--redact",
        action="store_true",
        help="Redact common passwords/tokens/API keys.",
    )
    parser.add_argument(
        "--copy-media",
        action="store_true",
        help="Copy referenced uploaded media files next to the exported Markdown (requires file output).",
    )
    parser.add_argument(
        "--list",
        type=int,
        nargs="?",
        const=15,
        metavar="N",
        help="List the N most recently modified local conversations across App, CLI & IDE (default: 15).",
    )
    parser.add_argument(
        "--brain-dir",
        help="Override Antigravity brain directory (default: auto-detect App, CLI and IDE brain dirs).",
    )
    parser.add_argument(
        "--transcript",
        help="Direct path to a transcript.jsonl or transcript_full.jsonl file (used by hooks).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    brain_dirs = resolve_brain_dirs(args.brain_dir)

    if args.list is not None:
        return list_recent_conversations(brain_dirs, max(1, args.list))

    if args.match is not None and not args.match.strip():
        print(
            "ERROR: "
            + msg_i18n(
                "--match 关键词不能为空。",
                "--match keyword must not be empty.",
            ),
            file=sys.stderr,
        )
        return 2

    if args.last is not None and args.last < 1:
        print(
            "ERROR: "
            + msg_i18n(
                "--last 必须为大于等于 1 的整数。",
                "--last must be an integer greater than or equal to 1.",
            ),
            file=sys.stderr,
        )
        return 2

    if args.last is not None and args.format == "jsonl":
        print(
            "ERROR: "
            + msg_i18n(
                "--last 仅支持 compact 或 full Markdown 模式，不支持 jsonl。",
                "--last is only supported with compact or full Markdown formats, not jsonl.",
            ),
            file=sys.stderr,
        )
        return 2

    if args.copy_media and args.copy and not args.output:
        print(
            "ERROR: "
            + msg_i18n(
                "--copy-media 需要落盘文件输出，请同时指定 --output 或去掉 --copy。",
                "--copy-media requires file output; specify --output or omit --copy.",
            ),
            file=sys.stderr,
        )
        return 2

    try:
        if args.transcript:
            t_path = Path(os.path.expanduser(args.transcript))
            full_sibling = t_path.parent / "transcript_full.jsonl"
            if t_path.name == "transcript.jsonl" and full_sibling.is_file():
                src_path = full_sibling
            elif t_path.is_file():
                src_path = t_path
            else:
                raise FileNotFoundError(
                    msg_i18n(
                        f"指定的 transcript 文件不存在: {t_path}",
                        f"Specified transcript file does not exist: {t_path}",
                    )
                )

            conv_id = (
                args.conv_id
                or os.environ.get("ANTIGRAVITY_CONVERSATION_ID")
                or t_path.parent.parent.parent.name
                or "conversation"
            ).strip()
            path_str = str(src_path)
            if "antigravity-cli" in path_str:
                surface = "cli"
            elif "antigravity-ide" in path_str:
                surface = "ide"
            elif "antigravity" in path_str:
                surface = "app"
            else:
                surface = "custom"
        elif args.conv_id:
            conv_id = args.conv_id.strip()
            surface, src_path = find_transcript_file(brain_dirs, conv_id)
        elif args.match:
            conv_id, surface, src_path = find_conversation_by_keyword(
                brain_dirs, args.match
            )
        else:
            conv_id = (os.environ.get("ANTIGRAVITY_CONVERSATION_ID") or "").strip()
            if not conv_id:
                print(
                    "ERROR: "
                    + msg_i18n(
                        "未指定 --id / --match 且环境变量 ANTIGRAVITY_CONVERSATION_ID 为空。",
                        "Neither --id nor --match was specified, and ANTIGRAVITY_CONVERSATION_ID is unset.",
                    ),
                    file=sys.stderr,
                )
                return 2
            surface, src_path = find_transcript_file(brain_dirs, conv_id)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    # When --copy is set without --output, write only to clipboard (no file left behind).
    out_path: Optional[Path]
    if args.copy and not args.output:
        out_path = None
    else:
        out_path = resolve_output_path(args.output, conv_id, args.format)

    try:
        if args.format == "jsonl":
            return export_jsonl(surface, src_path, out_path, args.redact, args.copy)
        return export_markdown(
            conv_id=conv_id,
            surface=surface,
            src_path=src_path,
            out_path=out_path,
            fmt=args.format,
            do_redact=args.redact,
            do_copy_media=args.copy_media,
            do_copy=args.copy,
            last_n=args.last,
        )
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
