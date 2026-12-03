# agy-conversation-export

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
- **Zero External Dependencies**:
  Pure Python 3 standard library.

## One-Command Installation

### Option 1: Install as an Antigravity Plugin (Recommended — includes 0-Token Hook + Skill)

```bash
mkdir -p ~/.gemini/config/plugins
git clone https://github.com/WesleyXuZzz/agy-conversation-export.git ~/.gemini/config/plugins/agy-conversation-export
```

Or via Antigravity CLI:

```bash
agy plugin install https://github.com/WesleyXuZzz/agy-conversation-export.git
```

Start a new conversation in Antigravity App, CLI, or IDE — both the **0-Token `!copy` / `!export` commands** and the **`/conversation-export` skill** are active immediately. Update anytime with `git -C ~/.gemini/config/plugins/agy-conversation-export pull`.

### Option 2: Install Skill Only (without the Hook)

```bash
git clone https://github.com/WesleyXuZzz/agy-conversation-export.git /tmp/agy-conversation-export
mkdir -p ~/.gemini/config/skills
cp -R /tmp/agy-conversation-export/skills/conversation-export ~/.gemini/config/skills/
```

### Windows Note

Clone into `%USERPROFILE%\.gemini\config\plugins\agy-conversation-export`. If your system uses `python` instead of `python3`, update `hooks.json` and `SKILL.md` accordingly.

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

### 2. Natural Language / Slash Command (Skill)

Trigger `/conversation-export` or ask naturally (e.g., *"Export this conversation with redaction"*).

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
├── README.md
└── LICENSE
```

## License

MIT
