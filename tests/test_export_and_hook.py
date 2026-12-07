import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
EXPORTER_PATH = (
    REPO_ROOT / "skills" / "conversation-export" / "scripts" / "export_conversation.py"
)
HOOK_PATH = REPO_ROOT / "hooks" / "pre_invocation_hook.py"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


exporter = _load_module("export_conversation", EXPORTER_PATH)
hook = _load_module("pre_invocation_hook", HOOK_PATH)


def _write_sample_transcript(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    records = [
        {
            "type": "USER_INPUT",
            "source": "USER_EXPLICIT",
            "created_at": "2026-07-04T10:00:00Z",
            "content": "<USER_REQUEST>\nCheck router password=MySecret123!\n</USER_REQUEST>",
        },
        {
            "type": "PLANNER_RESPONSE",
            "source": "MODEL",
            "created_at": "2026-07-04T10:00:05Z",
            "content": "Checking status now.",
            "tool_calls": [{"name": "run_command"}],
        },
        {
            "type": "PLANNER_RESPONSE",
            "source": "MODEL",
            "created_at": "2026-07-04T10:00:10Z",
            "content": "Final reply with token Bearer abcdefghijkl123456.",
            "tool_calls": [],
        },
    ]
    with path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


class TestExporter(unittest.TestCase):
    def test_extract_user_text(self) -> None:
        raw = "prefix <USER_REQUEST>\nHello world\n</USER_REQUEST> suffix"
        self.assertEqual(exporter.extract_user_text(raw), "Hello world")
        self.assertEqual(exporter.extract_user_text("  plain text  "), "plain text")

    def test_redact_text(self) -> None:
        sample = (
            "password=Secret123! Bearer abcdefghijkl123456 "
            "sk-1234567890abcdef1234 密码Pass99#"
        )
        redacted, count = exporter.redact_text(sample)
        self.assertGreaterEqual(count, 4)
        self.assertNotIn("Secret123!", redacted)
        self.assertNotIn("abcdefghijkl123456", redacted)
        self.assertNotIn("sk-1234567890abcdef1234", redacted)
        self.assertNotIn("Pass99#", redacted)

    def test_export_markdown_bilingual_and_formats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            transcript = (
                tmp_path
                / "conv-1"
                / ".system_generated"
                / "logs"
                / "transcript_full.jsonl"
            )
            _write_sample_transcript(transcript)

            out_en = tmp_path / "out_en.md"
            with mock.patch.dict(os.environ, {"AGY_EXPORT_LANG": "en"}, clear=False):
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = exporter.export_markdown(
                        conv_id="conv-1",
                        surface="app",
                        src_path=transcript,
                        out_path=out_en,
                        fmt="full",
                        do_redact=True,
                        do_copy_media=False,
                        do_copy=False,
                        last_n=None,
                    )
            self.assertEqual(rc, 0)
            self.assertIn("OK surface=app", buf.getvalue())
            content_en = out_en.read_text(encoding="utf-8")
            self.assertIn("# Conversation Export: conv-1", content_en)
            self.assertIn("> Tool calls: `run_command`", content_en)
            self.assertIn("[REDACTED]", content_en)
            self.assertNotIn("MySecret123!", content_en)

            out_zh = tmp_path / "out_zh.md"
            with mock.patch.dict(os.environ, {"AGY_EXPORT_LANG": "zh"}, clear=False):
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = exporter.export_markdown(
                        conv_id="conv-1",
                        surface="app",
                        src_path=transcript,
                        out_path=out_zh,
                        fmt="compact",
                        do_redact=False,
                        do_copy_media=False,
                        do_copy=False,
                        last_n=1,
                    )
            self.assertEqual(rc, 0)
            content_zh = out_zh.read_text(encoding="utf-8")
            self.assertIn("# 对话导出：conv-1", content_zh)
            self.assertIn("最近 1 条助手回复", content_zh)
            self.assertIn("Final reply", content_zh)

    def test_single_reply_copy_mode_emits_pure_body(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            transcript = (
                Path(tmp)
                / "conv-2"
                / ".system_generated"
                / "logs"
                / "transcript_full.jsonl"
            )
            _write_sample_transcript(transcript)

            captured = {}

            def fake_copy(text: str) -> str:
                captured["text"] = text
                return "mockclip"

            with mock.patch.object(exporter, "copy_to_clipboard", side_effect=fake_copy):
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = exporter.export_markdown(
                        conv_id="conv-2",
                        surface="cli",
                        src_path=transcript,
                        out_path=None,
                        fmt="compact",
                        do_redact=False,
                        do_copy_media=False,
                        do_copy=True,
                        last_n=1,
                    )
            self.assertEqual(rc, 0)
            self.assertEqual(
                captured["text"],
                "Final reply with token Bearer abcdefghijkl123456.\n",
            )
            self.assertIn("out=clipboard", buf.getvalue())
            self.assertIn("clipboard=mockclip", buf.getvalue())

    def test_list_and_match_conversations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            brain = Path(tmp) / "brain"
            t1 = brain / "conv-alpha" / ".system_generated" / "logs" / "transcript_full.jsonl"
            _write_sample_transcript(t1)

            # Newer conversation containing a leading hook command + '!copy --match "router"'
            # must NOT self-match on --match "router", and --list preview should skip leading hook commands.
            t2 = brain / "conv-beta" / ".system_generated" / "logs" / "transcript_full.jsonl"
            t2.parent.mkdir(parents=True, exist_ok=True)
            t2_records = [
                {
                    "type": "USER_INPUT",
                    "source": "USER_EXPLICIT",
                    "created_at": "2026-07-04T11:00:00Z",
                    "content": "<USER_REQUEST>\n!export-list\n</USER_REQUEST>",
                },
                {
                    "type": "USER_INPUT",
                    "source": "USER_EXPLICIT",
                    "created_at": "2026-07-04T11:00:05Z",
                    "content": "<USER_REQUEST>\nDaily standup notes\n</USER_REQUEST>",
                },
                {
                    "type": "USER_INPUT",
                    "source": "USER_EXPLICIT",
                    "created_at": "2026-07-04T11:00:10Z",
                    "content": '<USER_REQUEST>\n!copy --match "router"\n</USER_REQUEST>',
                },
            ]
            with t2.open("w", encoding="utf-8") as f:
                for rec in t2_records:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            os.utime(t1, (1000, 1000))
            os.utime(t2, (2000, 2000))

            conv_id, surface, src = exporter.find_conversation_by_keyword(
                [("custom", brain)], "router"
            )
            self.assertEqual(conv_id, "conv-alpha")
            self.assertEqual(surface, "custom")
            self.assertEqual(src, t1)

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = exporter.list_recent_conversations([("custom", brain)], 5)
            self.assertEqual(rc, 0)
            list_out = buf.getvalue()
            self.assertIn("conv-alpha", list_out)
            self.assertIn("conv-beta", list_out)
            self.assertIn("Daily standup notes", list_out)
            self.assertNotIn("!export-list", list_out)
            self.assertIn("OK listed=2 total_available=2", list_out)

    def test_jsonl_export_and_copy_media(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            media_src = tmp_path / "shot.png"
            media_src.write_bytes(b"\x89PNG\r\n\x1a\n")

            transcript = (
                tmp_path
                / "conv-media"
                / ".system_generated"
                / "logs"
                / "transcript_full.jsonl"
            )
            transcript.parent.mkdir(parents=True, exist_ok=True)
            records = [
                {
                    "type": "USER_INPUT",
                    "source": "USER_EXPLICIT",
                    "created_at": "2026-07-04T10:00:00Z",
                    "content": "See image with password=TopSecret99!",
                    "media": [{"uri": str(media_src)}],
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "source": "MODEL",
                    "created_at": "2026-07-04T10:00:05Z",
                    "content": "Got it.",
                    "tool_calls": [],
                },
            ]
            with transcript.open("w", encoding="utf-8") as f:
                for rec in records:
                    f.write(json.dumps(rec) + "\n")

            out_jsonl = tmp_path / "raw.jsonl"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = exporter.export_jsonl("app", transcript, out_jsonl, True, False)
            self.assertEqual(rc, 0)
            self.assertIn("format=jsonl", buf.getvalue())
            self.assertNotIn("TopSecret99!", out_jsonl.read_text(encoding="utf-8"))

            out_md = tmp_path / "with_media.md"
            with mock.patch.dict(os.environ, {"AGY_EXPORT_LANG": "en"}, clear=False):
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = exporter.export_markdown(
                        conv_id="conv-media",
                        surface="app",
                        src_path=transcript,
                        out_path=out_md,
                        fmt="compact",
                        do_redact=False,
                        do_copy_media=True,
                        do_copy=False,
                        last_n=None,
                    )
            self.assertEqual(rc, 0)
            self.assertIn("copied_media=1", buf.getvalue())
            self.assertTrue((tmp_path / "with_media_media" / "shot.png").is_file())
            md_text = out_md.read_text(encoding="utf-8")
            self.assertIn("[shot.png](./with_media_media/shot.png)", md_text)

    def test_cli_validation_errors(self) -> None:
        env = os.environ.copy()
        env["AGY_EXPORT_LANG"] = "en"

        for bad_args in (
            ["--match", "   "],
            ["--last", "0"],
            ["--last", "1", "--format", "jsonl"],
            ["--copy", "--copy-media"],
        ):
            proc = subprocess.run(
                [sys.executable, str(EXPORTER_PATH), *bad_args],
                text=True,
                capture_output=True,
                env=env,
                check=False,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertIn("ERROR:", proc.stderr)

    def test_filter_orphaned_hook_commands_in_markdown(self) -> None:
        self.assertEqual(exporter.HOOK_TRIGGER_COMMANDS, hook.TRIGGER_COMMANDS)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            transcript = (
                tmp_path
                / "conv-cmd"
                / ".system_generated"
                / "logs"
                / "transcript_full.jsonl"
            )
            transcript.parent.mkdir(parents=True, exist_ok=True)
            records = [
                {
                    "type": "USER_INPUT",
                    "source": "USER_EXPLICIT",
                    "created_at": "2026-07-04T10:00:00Z",
                    "content": "<USER_REQUEST>\nHello\n</USER_REQUEST>",
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "source": "MODEL",
                    "created_at": "2026-07-04T10:00:05Z",
                    "content": "Hi there.",
                    "tool_calls": [],
                },
                # Mid-conversation orphaned !copy (intercepted by hook, no assistant reply)
                {
                    "type": "USER_INPUT",
                    "source": "USER_EXPLICIT",
                    "created_at": "2026-07-04T10:01:00Z",
                    "content": "<USER_REQUEST>\n!copy\n</USER_REQUEST>",
                },
                # User message starting with !export that DID get an assistant reply (kept)
                {
                    "type": "USER_INPUT",
                    "source": "USER_EXPLICIT",
                    "created_at": "2026-07-04T10:02:00Z",
                    "content": "<USER_REQUEST>\n!export how does this command work?\n</USER_REQUEST>",
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "source": "MODEL",
                    "created_at": "2026-07-04T10:02:10Z",
                    "content": "It exports the conversation.",
                    "tool_calls": [],
                },
                # Trailing !export command (intercepted by hook, must be dropped)
                {
                    "type": "USER_INPUT",
                    "source": "USER_EXPLICIT",
                    "created_at": "2026-07-04T10:59:45Z",
                    "content": "<USER_REQUEST>\n!export --format compact\n</USER_REQUEST>",
                },
            ]
            with transcript.open("w", encoding="utf-8") as f:
                for rec in records:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")

            out_md = tmp_path / "filtered.md"
            with mock.patch.dict(os.environ, {"AGY_EXPORT_LANG": "en"}, clear=False):
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = exporter.export_markdown(
                        conv_id="conv-cmd",
                        surface="app",
                        src_path=transcript,
                        out_path=out_md,
                        fmt="compact",
                        do_redact=False,
                        do_copy_media=False,
                        do_copy=False,
                        last_n=None,
                    )
            self.assertEqual(rc, 0)
            self.assertIn("total=4 user=2 assistant=2", buf.getvalue())
            md_text = out_md.read_text(encoding="utf-8")
            self.assertNotIn("\n!copy\n", md_text)
            self.assertNotIn("!export --format compact", md_text)
            self.assertIn("!export how does this command work?", md_text)
            # Time range must end at the last real assistant reply, not the trailing !export
            self.assertIn(exporter.format_time("2026-07-04T10:02:10Z"), md_text)
            self.assertNotIn(exporter.format_time("2026-07-04T10:59:45Z"), md_text)

            # Raw JSONL export keeps all lines untouched
            out_jsonl = tmp_path / "raw.jsonl"
            buf_jsonl = io.StringIO()
            with redirect_stdout(buf_jsonl):
                rc_jsonl = exporter.export_jsonl("app", transcript, out_jsonl, False, False)
            self.assertEqual(rc_jsonl, 0)
            self.assertIn("lines=6", buf_jsonl.getvalue())
            self.assertIn("!export --format compact", out_jsonl.read_text(encoding="utf-8"))

            # Conversation containing only !export handles empty result gracefully
            only_cmd = tmp_path / "only_cmd.jsonl"
            only_cmd.write_text(json.dumps(records[-1]) + "\n", encoding="utf-8")
            out_empty = tmp_path / "empty.md"
            with mock.patch.dict(os.environ, {"AGY_EXPORT_LANG": "en"}, clear=False):
                buf_empty = io.StringIO()
                with redirect_stdout(buf_empty):
                    rc_empty = exporter.export_markdown(
                        conv_id="conv-empty",
                        surface="app",
                        src_path=only_cmd,
                        out_path=out_empty,
                        fmt="compact",
                        do_redact=False,
                        do_copy_media=False,
                        do_copy=False,
                        last_n=None,
                    )
            self.assertEqual(rc_empty, 0)
            self.assertIn("total=0 user=0 assistant=0", buf_empty.getvalue())
            self.assertIn("- **Time Range**: -", out_empty.read_text(encoding="utf-8"))


class TestPreInvocationHook(unittest.TestCase):
    def test_parse_trigger(self) -> None:
        self.assertIsNone(hook.parse_trigger("hello world"))
        self.assertIsNone(hook.parse_trigger("!important note"))
        self.assertEqual(hook.parse_trigger("!copy"), ("!copy", []))
        self.assertEqual(
            hook.parse_trigger('!copy --match "my router"'),
            ("!copy", ["--match", "my router"]),
        )
        self.assertEqual(hook.parse_trigger("!copy-last 3"), ("!copy-last", ["3"]))
        with self.assertRaises(ValueError):
            hook.parse_trigger('!copy --match "unclosed')

    def test_build_exporter_args(self) -> None:
        self.assertEqual(
            hook.build_exporter_args("!copy", [], "cid-1", "/tmp/t.jsonl"),
            ["--copy", "--transcript", "/tmp/t.jsonl", "--id", "cid-1"],
        )
        self.assertEqual(
            hook.build_exporter_args("!copy-last", ["2"], "cid-1", ""),
            ["--last", "2", "--copy", "--id", "cid-1"],
        )
        self.assertEqual(
            hook.build_exporter_args("!copy", ["--match", "foo"], "cid-1", "/tmp/t.jsonl"),
            ["--match", "foo", "--copy"],
        )
        self.assertEqual(
            hook.build_exporter_args("!copy", ["--id=other-id"], "cid-1", "/tmp/t.jsonl"),
            ["--id=other-id", "--copy"],
        )
        self.assertEqual(
            hook.build_exporter_args("!copy-last", ["--last=3"], "cid-1", ""),
            ["--last=3", "--copy", "--id", "cid-1"],
        )
        self.assertEqual(
            hook.build_exporter_args("!export-list", ["10"], "cid-1", ""),
            ["--list", "10"],
        )
        self.assertEqual(
            hook.build_exporter_args("!export-list", ["--list=5"], "cid-1", ""),
            ["--list=5"],
        )

    def test_bilingual_formatting(self) -> None:
        ok_stdout = (
            "OK surface=app source=/tmp/t.jsonl out=clipboard "
            "format=compact total=4 user=2 assistant=2 redactions=1 "
            "copied_media=0 bytes=512 clipboard=pbcopy\n"
        )
        with mock.patch.dict(os.environ, {"AGY_EXPORT_LANG": "en"}, clear=False):
            title, body = hook.format_notification("!copy", ok_stdout)
            md = hook.format_success_markdown("!copy", ok_stdout)
        self.assertEqual(title, "Antigravity Conversation Copied")
        self.assertIn("512 bytes", body)
        self.assertIn("Copied as Markdown to clipboard", md)
        self.assertIn("`1` redaction", md)

        with mock.patch.dict(os.environ, {"AGY_EXPORT_LANG": "zh"}, clear=False):
            title_zh, body_zh = hook.format_notification("!copy", ok_stdout)
            md_zh = hook.format_success_markdown("!copy", ok_stdout)
        self.assertEqual(title_zh, "Antigravity 对话已复制")
        self.assertIn("512 字节", body_zh)
        self.assertIn("已复制为 Markdown 到系统剪贴板", md_zh)

    def test_parse_ok_line_with_spaces_in_paths(self) -> None:
        line = (
            "OK surface=app source=/tmp/my brain/conv-1/transcript_full.jsonl "
            "out=/tmp/My Exports/conversation-1.md format=compact total=3 bytes=128\n"
        )
        kv = hook.parse_ok_line(line)
        self.assertEqual(kv["surface"], "app")
        self.assertEqual(kv["source"], "/tmp/my brain/conv-1/transcript_full.jsonl")
        self.assertEqual(kv["out"], "/tmp/My Exports/conversation-1.md")
        self.assertEqual(kv["total"], "3")
        self.assertEqual(kv["bytes"], "128")

    def test_detect_lang_precedence(self) -> None:
        with mock.patch.dict(
            os.environ,
            {"AGY_EXPORT_LANG": "zh", "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8"},
            clear=False,
        ):
            self.assertEqual(hook.detect_lang(), "zh")
            self.assertEqual(exporter.detect_lang(), "zh")

        with mock.patch.dict(
            os.environ,
            {"AGY_EXPORT_LANG": "en", "LANG": "zh_CN.UTF-8", "LC_ALL": "zh_CN.UTF-8"},
            clear=False,
        ):
            self.assertEqual(hook.detect_lang(), "en")
            self.assertEqual(exporter.detect_lang(), "en")

        with mock.patch.dict(
            os.environ,
            {"AGY_EXPORT_LANG": "", "LC_ALL": "", "LC_MESSAGES": "", "LANG": "zh_CN.UTF-8"},
            clear=False,
        ):
            self.assertEqual(hook.detect_lang(), "zh")
            self.assertEqual(exporter.detect_lang(), "zh")

    def test_hook_passthrough_and_export_e2e(self) -> None:
        env = os.environ.copy()
        env["AGY_EXPORT_NO_NOTIFY"] = "1"
        env["AGY_EXPORT_LANG"] = "en"

        # Normal prompt passes through with "{}"
        proc = subprocess.run(
            [sys.executable, str(HOOK_PATH)],
            input=json.dumps({"lastUserInput": "Explain Python decorators"}),
            text=True,
            capture_output=True,
            env=env,
            check=True,
        )
        self.assertEqual(json.loads(proc.stdout), {})

        # !export runs end-to-end against a temporary transcript with spaces in output path
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            transcript = (
                tmp_path
                / "conv-e2e"
                / ".system_generated"
                / "logs"
                / "transcript_full.jsonl"
            )
            _write_sample_transcript(transcript)
            out_dir = tmp_path / "My Exports"
            out_dir.mkdir()
            out_file = out_dir / "exported file.md"

            # Simulate Antigravity writing the triggering !export turn to the transcript
            # before invoking the PreInvocation hook.
            trigger_cmd = f'!export --output "{out_file}"'
            with transcript.open("a", encoding="utf-8") as f:
                f.write(
                    json.dumps(
                        {
                            "type": "USER_INPUT",
                            "source": "USER_EXPLICIT",
                            "created_at": "2026-07-04T10:59:45Z",
                            "content": f"<USER_REQUEST>\n{trigger_cmd}\n</USER_REQUEST>",
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )

            payload = {
                "lastUserInput": trigger_cmd,
                "conversationId": "conv-e2e",
                "transcriptPath": str(transcript),
            }
            proc = subprocess.run(
                [sys.executable, str(HOOK_PATH)],
                input=json.dumps(payload),
                text=True,
                capture_output=True,
                env=env,
                check=True,
            )
            resp = json.loads(proc.stdout)
            self.assertEqual(resp["terminationBehavior"], "terminate")
            msg = resp["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("Conversation exported", msg)
            self.assertIn("exported file.md", msg)
            self.assertTrue(out_file.is_file())
            self.assertNotIn(trigger_cmd, out_file.read_text(encoding="utf-8"))

            # Error path returns errorMessage + terminate
            err_payload = {
                "lastUserInput": "!export --id non-existent-conv-id",
                "conversationId": "conv-e2e",
            }
            proc_err = subprocess.run(
                [sys.executable, str(HOOK_PATH)],
                input=json.dumps(err_payload),
                text=True,
                capture_output=True,
                env=env,
                check=True,
            )
            resp_err = json.loads(proc_err.stdout)
            self.assertEqual(resp_err["terminationBehavior"], "terminate")
            self.assertIn("errorMessage", resp_err["injectSteps"][0])


if __name__ == "__main__":
    unittest.main()
