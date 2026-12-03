# agy-conversation-export

A deterministic, zero-dependency Skill & CLI collection for exporting or copying local **Google Antigravity (App & CLI `agy`)** conversations to clean Markdown, system clipboard, or raw JSONL — without loading transcript contents into the model context.

## Included Skills

- [`skills/conversation-export`](./skills/conversation-export/SKILL.md): Export or copy current/historical local conversations from both Antigravity App (`~/.gemini/antigravity/brain/`) and Antigravity CLI (`~/.gemini/antigravity-cli/brain/`).

## Features

- **Copy as Markdown (`--copy`)**: Write clean Markdown directly to your system clipboard (`pbcopy` / `wl-copy` / `xclip` / `xsel` / `clip`) without leaving temporary files behind.
- **Last N replies (`--last [N]`)**: Copy only the latest assistant reply (clean Markdown body, similar to Claude Code `/copy`) or the last N replies.
- **Keyword lookup (`--match`)**: Locate the most recent matching local conversation without memorizing UUIDs.
- **App & CLI dual support**: Automatically discovers transcripts from both `~/.gemini/antigravity/brain/` and `~/.gemini/antigravity-cli/brain/`.
- **Zero external dependencies**: Uses Python 3 standard library only.
- **No context bloat & standalone CLI capable**: Runs deterministically outside the model context; can be triggered via Skill in App/CLI or invoked directly from terminal / Raycast / Shortcuts with 0 tokens.
- **Flexible formats & privacy helpers**:
  - `compact` (default): User prompts + assistant replies + local timestamps + media references.
  - `full`: Adds tool-call summaries for each assistant turn.
  - `jsonl`: Exports raw `transcript_full.jsonl` (falling back to `transcript.jsonl`).
  - `--redact`: Redacts common passwords, Bearer tokens, and API keys.
  - `--copy-media`: Copies referenced uploaded media files alongside the Markdown and rewrites links to relative paths.
  - `--list [N]`: Lists the most recently modified local conversations across App and CLI.

## Installation

### Global installation (recommended, works across Antigravity App, IDE, and `agy` CLI)

```bash
git clone https://github.com/<your-username>/agy-conversation-export.git /tmp/agy-conversation-export
mkdir -p ~/.gemini/config/skills
cp -R /tmp/agy-conversation-export/skills/conversation-export ~/.gemini/config/skills/
```

Or keep the repository synced via symlink:

```bash
git clone https://github.com/<your-username>/agy-conversation-export.git ~/agy-conversation-export
mkdir -p ~/.gemini/config/skills
ln -s ~/agy-conversation-export/skills/conversation-export ~/.gemini/config/skills/conversation-export
```

> Start a new conversation in Antigravity App or `agy` CLI and the `/conversation-export` skill will be discovered automatically.

### Windows note

Copy `skills/conversation-export` to `%USERPROFILE%\.gemini\config\skills\conversation-export`. If your system uses `python` instead of `python3`, adjust the command in `SKILL.md` accordingly.

## Usage

### Inside Antigravity App / `agy` CLI

Trigger via `/conversation-export` or natural language:

- "Copy this conversation as Markdown"
- "Copy the last reply as Markdown"
- "Export conversation `<conversation-id>` with redaction and media copied"
- "List my 15 most recent local conversations"

### Directly from Terminal (0 tokens, no model required)

```bash
# List recent local conversations (App + CLI)
python3 ~/.gemini/config/skills/conversation-export/scripts/export_conversation.py --list 15

# Copy a conversation as Markdown directly to clipboard (no file created)
python3 ~/.gemini/config/skills/conversation-export/scripts/export_conversation.py --id <conversation-id> --copy

# Match a conversation by keyword and copy its last assistant reply to clipboard
python3 ~/.gemini/config/skills/conversation-export/scripts/export_conversation.py --match "router" --last --copy

# Export a specific conversation to ~/Downloads/conversation-<id>.md
python3 ~/.gemini/config/skills/conversation-export/scripts/export_conversation.py --id <conversation-id>

# Export with tool summaries, credential redaction, and bundled media
python3 ~/.gemini/config/skills/conversation-export/scripts/export_conversation.py \
  --id <conversation-id> \
  --format full \
  --redact \
  --copy-media \
  --output ~/Desktop/
```

## License

MIT
