# agy-conversation-export

[![CI](https://github.com/WesleyXuZzz/agy-conversation-export/actions/workflows/ci.yml/badge.svg)](https://github.com/WesleyXuZzz/agy-conversation-export/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://www.python.org/)

English | [简体中文](README.zh-CN.md)

An all-in-one **Google Antigravity Plugin** (0-Token `PreInvocation` Hook + Skill + standalone CLI) for exporting or copying local **Antigravity App, CLI (`agy`), and IDE** conversations to clean Markdown, system clipboard, or raw JSONL.

## Highlights

- **True 0-Token In-Chat Commands (via `PreInvocation` Hook)**:
  Type `!copy`, `!copy-last`, `!export`, or `!export-list` directly in any Antigravity chat — the hook intercepts the command **before the LLM is invoked**, runs the local Python exporter, shows a macOS notification banner (disable with `AGY_EXPORT_NO_NOTIFY=1`), and terminates the turn with **0 tokens consumed**.
- **One-Command Install as a Plugin**:
  Bundles `plugin.json`, `hooks.json`, and `skills/conversation-export/` into a single directory — no manual `hooks.json` editing required, and toggleable on/off in Antigravity Settings → Plugins.
- **Copy as Markdown (`--copy`)**:
  Writes clean Markdown directly to your system clipboard (`pbcopy` / `wl-copy` / `xclip` / `xsel` / `clip`) without leaving temporary files behind.
- **Last N Replies (`--last [N]`)**:
  Copies only the latest assistant reply (clean Markdown body, similar to Claude Code `/copy`) or the last N replies.
- **Keyword Lookup (`--match`)**:
  Locates the most recent matching local conversation without memorizing UUIDs.
- **App, CLI & IDE Support**:
  Automatically discovers transcripts across `~/.gemini/antigravity/brain/`, `~/.gemini/antigravity-cli/brain/`, and `~/.gemini/antigravity-ide/brain/`.
- **Bilingual Output (`zh` / `en`)**:
  Automatically adapts notifications, hook responses, and Markdown headers to your system locale, or override explicitly via `AGY_EXPORT_LANG=en|zh`.
- **Zero External Dependencies**:
  Pure Python 3 standard library.

## Requirements & Compatibility

- **Python**: 3.11+ (standard library only, no `pip install` needed).
- **OS & Clipboard Support**:
  - **macOS**: Uses built-in `pbcopy` and `osascript` (for notification banners).
  - **Linux**: Uses `wl-copy` (Wayland), `xclip`, or `xsel` (X11) — install one of them if using `--copy` / `!copy`.
  - **Windows**: Uses built-in `clip`. Clone into `%USERPROFILE%\.gemini\config\plugins\agy-conversation-export`; if your system uses `python` instead of `python3`, update `hooks.json` and `SKILL.md` accordingly.

## Installation

### Option 1: Install as an Antigravity Plugin (Recommended — includes 0-Token Hook + Skill)

```bash
mkdir -p ~/.gemini/config/plugins
git clone https://github.com/WesleyXuZzz/agy-conversation-export.git ~/.gemini/config/plugins/agy-conversation-export
```

Or via Antigravity CLI:

```bash
agy plugin install https://github.com/WesleyXuZzz/agy-conversation-export.git
```

Start a new conversation in Antigravity App, CLI, or IDE — both the **0-Token `!copy` / `!export` commands** and the **`/conversation-export` skill** are active immediately.

Update anytime:

```bash
git -C ~/.gemini/config/plugins/agy-conversation-export pull
```

### Option 2: Install Skill Only (without the Hook)

```bash
git clone https://github.com/WesleyXuZzz/agy-conversation-export.git /tmp/agy-conversation-export
mkdir -p ~/.gemini/config/skills
cp -R /tmp/agy-conversation-export/skills/conversation-export ~/.gemini/config/skills/
```

### Uninstall

Disable the plugin in Antigravity Settings → Plugins, or remove the cloned directory:

```bash
rm -rf ~/.gemini/config/plugins/agy-conversation-export
```

## Usage

### 1. Zero-Token In-Chat Commands (Plugin Hook)

Send any of these directly in an Antigravity conversation (0 tokens, no LLM call):

| Command | Behavior |
| :--- | :--- |
| `!copy` | Copy the current conversation as clean Markdown to the clipboard (no file created) |
| `!copy-last` | Copy only the last assistant reply as pure Markdown to the clipboard |
| `!copy-last 3` | Copy the last 3 assistant replies to the clipboard |
| `!copy --match "router"` | Find the most recent conversation matching `"router"` and copy as Markdown |
| `!export` | Export the current conversation to `~/Downloads/conversation-<id>.md` |
| `!export --redact --copy-media` | Export with credential redaction and bundled media files |
| `!export --format full` | Include tool-call summaries |
| `!export --format jsonl` | Export raw `transcript_full.jsonl` |
| `!export-list 15` | List the 15 most recently modified local conversations across App / CLI / IDE |

> **Tip**: Because the hook terminates the turn before an LLM response is generated, click/expand the Hook step in Antigravity to view the full output (e.g., `!export-list` results or exported file link).

### 2. Natural Language / Slash Command (Skill)

Trigger `/conversation-export` or ask naturally (e.g., *"Export this conversation with redaction"* or *"Copy the last reply as Markdown"*). The skill runs the local script directly without loading transcript contents into the model context.

### 3. Directly from Terminal / Raycast / Shortcuts (0 Tokens)

```bash
SCRIPT=~/.gemini/config/plugins/agy-conversation-export/skills/conversation-export/scripts/export_conversation.py

# List recent local conversations
python3 "$SCRIPT" --list 15

# Copy a conversation as Markdown directly to clipboard
python3 "$SCRIPT" --id <conversation-id> --copy

# Match by keyword and copy the last assistant reply
python3 "$SCRIPT" --match "router" --last --copy

# Export with tool summaries, redaction, and bundled media
python3 "$SCRIPT" --id <conversation-id> --format full --redact --copy-media --output ~/Desktop/
```

## CLI Options & Environment Variables

### CLI Options

| Flag | Description |
| :--- | :--- |
| `--id <id>` | Conversation ID (defaults to `$ANTIGRAVITY_CONVERSATION_ID`). |
| `--match <keyword>` | Match the most recent local conversation containing `<keyword>` in user prompts. |
| `--format <compact\|full\|jsonl>` | Output format: `compact` (default, clean Markdown), `full` (Markdown with tool-call summaries), or `jsonl` (raw transcript). |
| `--output <path>` | Target file or directory (default: `~/Downloads/conversation-<id>.<ext>`; omitted when `--copy` is used alone). |
| `--copy` | Copy output to the system clipboard (no file written unless `--output` is also provided). |
| `--last [N]` | Export/copy only the last `N` assistant replies (default: `1`, Markdown formats only). |
| `--redact` | Apply conservative redaction for common passwords, Bearer tokens, and API key prefixes. |
| `--copy-media` | Copy referenced uploaded media files alongside the exported Markdown (requires file output). |
| `--list [N]` | List the `N` most recently modified local conversations across App, CLI & IDE (default: `15`). |
| `--brain-dir <dir>` | Override brain directory auto-discovery. |
| `--transcript <file>` | Direct path to a `transcript.jsonl` or `transcript_full.jsonl` file (used by hooks). |

### Environment Variables

| Variable | Description |
| :--- | :--- |
| `ANTIGRAVITY_CONVERSATION_ID` | Default conversation ID when `--id` and `--match` are omitted. |
| `AGY_EXPORT_LANG` | Force output language (`en` or `zh`). Defaults to auto-detection from system locale. |
| `AGY_EXPORT_NO_NOTIFY` | Set to `1` to disable macOS notification banners from the `PreInvocation` hook. |

## How It Works & Privacy

- **0-Token Interception**: Antigravity invokes `hooks/pre_invocation_hook.py` before sending your prompt to the model. Normal messages pass through immediately (`{}`). Messages starting with `!copy`, `!copy-last`, `!export`, or `!export-list` run `export_conversation.py` locally and return `terminationBehavior: "terminate"`, skipping the LLM call completely.
- **Clean Exports (No Command Noise)**: Markdown exports (`compact` / `full`) automatically exclude orphaned hook trigger turns (`!export`, `!copy`, etc.) so the export command itself does not appear in the exported transcript, while `--format jsonl` keeps the raw transcript untouched.
- **100% Local**: No network requests are ever made. All transcript parsing and exporting happen strictly on your machine.
- **Redaction Disclaimer**: `--redact` uses conservative regular expressions to mask common credential patterns (`password=`, `token:`, `Bearer ...`, `sk-...`, `ghp_...`, `AKIA...`). Always review exported files before sharing publicly.

## Troubleshooting

- **Clipboard fails on Linux**: Install `wl-copy` (Wayland) or `xclip` / `xsel` (X11).
- **Sandboxed Skill execution**: When triggered via natural language (`/conversation-export`), accessing `~/Downloads/`, another conversation's brain directory, or `pbcopy` may require approving unsandboxed execution for that single export command. Using the `!copy` / `!export` hook commands avoids this.
- **No conversations found**: Verify that Antigravity transcripts exist under `~/.gemini/antigravity*/brain/`, or pass `--brain-dir <path>` explicitly.

## Development & Tests

Run the unit test suite (standard library `unittest`, zero dependencies):

```bash
python3 -m unittest discover -s tests -v
```

## Repository Layout

```text
agy-conversation-export/
├── plugin.json
├── hooks.json
├── hooks/
│   └── pre_invocation_hook.py
├── skills/
│   └── conversation-export/
│       ├── SKILL.md
│       └── scripts/
│           └── export_conversation.py
├── tests/
│   └── test_export_and_hook.py
├── .github/
│   └── workflows/
│       └── ci.yml
├── CHANGELOG.md
├── README.md
├── README.zh-CN.md
└── LICENSE
```

## License

[MIT](LICENSE)
