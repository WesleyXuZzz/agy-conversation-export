#!/usr/bin/env python3
"""Deterministic local exporter for Antigravity (App & CLI) conversation transcripts."""

import argparse
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_BRAIN_CANDIDATES: List[Tuple[str, Path]] = [
    ("app", Path.home() / ".gemini" / "antigravity" / "brain"),
    ("cli", Path.home() / ".gemini" / "antigravity-cli" / "brain"),
]
DEFAULT_OUTPUT_DIR = Path.home() / "Downloads"
LOCAL_TZ = datetime.now().astimezone().tzinfo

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


def redact_text(text: str) -> Tuple[str, int]:
    total = 0
    out = text
    for pattern, repl in REDACT_PATTERNS:
        out, count = pattern.subn(repl, out)
        total += count
    return out, total


def resolve_brain_dirs(brain_dir_arg: Optional[str]) -> List[Tuple[str, Path]]:
    if brain_dir_arg:
        return [("custom", Path(os.path.expanduser(brain_dir_arg)))]
    return DEFAULT_BRAIN_CANDIDATES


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
        f"未找到对话 {conv_id} 的日志文件（已检查目录: {', '.join(checked)}）"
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
    entries: List[Tuple[float, str, str, str, str]] = []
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
                            preview = extract_user_text(rec.get("content", ""))
                            preview = " ".join(preview.split())[:80]
                            break
            except Exception:
                preview = "(读取预览失败)"

            ts = datetime.fromtimestamp(mtime, tz=LOCAL_TZ).strftime("%Y-%m-%d %H:%M")
            entries.append((mtime, surface, child.name, ts, preview))

    if existing_dirs == 0:
        dirs_str = ", ".join(str(p) for _, p in brain_dirs)
        print(f"ERROR: 未找到可用的 brain 目录: {dirs_str}", file=sys.stderr)
        return 1

    entries.sort(key=lambda x: x[0], reverse=True)
    for idx, (_, surface, conv_id, ts, preview) in enumerate(entries[:limit], 1):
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
    surface: str, src_path: Path, out_path: Path, do_redact: bool
) -> int:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    redactions = 0
    lines = 0
    if not do_redact:
        shutil.copy2(src_path, out_path)
        with src_path.open("r", encoding="utf-8") as f:
            lines = sum(1 for _ in f)
    else:
        with src_path.open("r", encoding="utf-8") as fin, out_path.open(
            "w", encoding="utf-8"
        ) as fout:
            for raw in fin:
                cleaned, count = redact_text(raw)
                redactions += count
                fout.write(cleaned)
                lines += 1

    size_bytes = out_path.stat().st_size
    print(
        f"OK surface={surface} source={src_path} out={out_path} format=jsonl "
        f"lines={lines} redactions={redactions} bytes={size_bytes}"
    )
    return 0


def export_markdown(
    conv_id: str,
    surface: str,
    src_path: Path,
    out_path: Path,
    fmt: str,
    do_redact: bool,
    do_copy_media: bool,
) -> int:
    messages: List[Dict[str, Any]] = []
    first_time = ""
    last_time = ""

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
                    first_time = first_time or ts
                    last_time = ts
                    messages.append(
                        {
                            "role": "用户",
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
                if text or (fmt == "full" and tool_names):
                    ts = format_time(created_at)
                    first_time = first_time or ts
                    last_time = ts
                    messages.append(
                        {
                            "role": "助手",
                            "time": ts,
                            "text": text,
                            "media": [],
                            "tools": tool_names if fmt == "full" else [],
                        }
                    )

    redactions = 0
    if do_redact:
        for msg in messages:
            if msg["text"]:
                msg["text"], count = redact_text(msg["text"])
                redactions += count

    copied_media = 0
    media_dir: Optional[Path] = None
    if do_copy_media:
        copied_media, media_dir = copy_media_files(messages, out_path)

    user_cnt = sum(1 for m in messages if m["role"] == "用户")
    asst_cnt = sum(1 for m in messages if m["role"] == "助手")

    out_lines: List[str] = [
        f"# 对话导出：{conv_id}",
        "",
        f"- **对话 ID**：`{conv_id}`",
        f"- **来源客户端**：`{surface}`（`{src_path.name}`）",
        f"- **导出模式**：`{fmt}`{'（已脱敏）' if do_redact else ''}",
        f"- **起止时间**：{first_time} ~ {last_time}",
        f"- **消息总数**：{len(messages)} 条（用户 {user_cnt} 条 / 助手 {asst_cnt} 条）",
        "",
        "---",
        "",
    ]

    for idx, msg in enumerate(messages, 1):
        out_lines.append(f"## {idx}. {msg['role']}（{msg['time']}）")
        out_lines.append("")
        if msg["tools"]:
            tools_str = ", ".join(f"`{name}`" for name in msg["tools"])
            out_lines.append(f"> 调用工具：{tools_str}")
            out_lines.append("")
        if msg["text"]:
            out_lines.append(msg["text"])
            out_lines.append("")
        if msg["media"]:
            out_lines.append("**附带媒体文件：**")
            for uri in msg["media"]:
                if do_copy_media and not uri.startswith("/"):
                    out_lines.append(f"- [{Path(uri).name}](./{uri})")
                else:
                    out_lines.append(f"- `{uri}`")
            out_lines.append("")
        out_lines.append("---")
        out_lines.append("")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(out_lines), encoding="utf-8")

    size_bytes = out_path.stat().st_size
    extra = f" media_dir={media_dir}" if media_dir else ""
    print(
        f"OK surface={surface} source={src_path} out={out_path} format={fmt} "
        f"total={len(messages)} user={user_cnt} assistant={asst_cnt} "
        f"redactions={redactions} copied_media={copied_media} bytes={size_bytes}{extra}"
    )
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export a local Antigravity (App or CLI) conversation to Markdown or JSONL."
    )
    parser.add_argument(
        "--id",
        dest="conv_id",
        help="Conversation ID (defaults to $ANTIGRAVITY_CONVERSATION_ID).",
    )
    parser.add_argument(
        "--format",
        choices=["compact", "full", "jsonl"],
        default="compact",
        help="Export format (default: compact).",
    )
    parser.add_argument(
        "--output",
        help="Output file or directory (default: ~/Downloads/conversation-<id>.<ext>).",
    )
    parser.add_argument(
        "--redact",
        action="store_true",
        help="Redact common passwords/tokens/API keys.",
    )
    parser.add_argument(
        "--copy-media",
        action="store_true",
        help="Copy referenced uploaded media files next to the exported Markdown.",
    )
    parser.add_argument(
        "--list",
        type=int,
        nargs="?",
        const=15,
        metavar="N",
        help="List the N most recently modified local conversations across App & CLI (default: 15).",
    )
    parser.add_argument(
        "--brain-dir",
        help="Override Antigravity brain directory (default: auto-detect App and CLI brain dirs).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    brain_dirs = resolve_brain_dirs(args.brain_dir)

    if args.list is not None:
        return list_recent_conversations(brain_dirs, max(1, args.list))

    conv_id = (
        args.conv_id or os.environ.get("ANTIGRAVITY_CONVERSATION_ID") or ""
    ).strip()
    if not conv_id:
        print(
            "ERROR: 未指定 --id 且环境变量 ANTIGRAVITY_CONVERSATION_ID 为空。",
            file=sys.stderr,
        )
        return 2

    try:
        surface, src_path = find_transcript_file(brain_dirs, conv_id)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    out_path = resolve_output_path(args.output, conv_id, args.format)
    if args.format == "jsonl":
        return export_jsonl(surface, src_path, out_path, args.redact)
    return export_markdown(
        conv_id=conv_id,
        surface=surface,
        src_path=src_path,
        out_path=out_path,
        fmt=args.format,
        do_redact=args.redact,
        do_copy_media=args.copy_media,
    )


if __name__ == "__main__":
    raise SystemExit(main())
