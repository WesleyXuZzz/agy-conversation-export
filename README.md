# agy-conversation-export

A deterministic, zero-dependency Skill collection for exporting local **Google Antigravity (App & CLI `agy`)** conversations to clean Markdown or raw JSONL — without loading transcript contents into the model context.

## Included Skills

- [`skills/conversation-export`](./skills/conversation-export/SKILL.md): Export current or historical local conversations from both Antigravity App (`~/.gemini/antigravity/brain/`) and Antigravity CLI (`~/.gemini/antigravity-cli/brain/`).

## Features

- **App & CLI dual support**: Automatically discovers transcripts from both `~/.gemini/antigravity/brain/` and `~/.gemini/antigravity-cli/brain/`.
- **Zero external dependencies**: Uses Python 3 standard library only.
- **No context bloat**: The agent invokes the local script directly instead of reading large `transcript*.jsonl` files into the prompt window.
- **Standalone CLI capable**: Can be invoked directly from a terminal without running any AI model.
- **Flexible formats**:
  - `compact` (default): User prompts + assistant replies + local timestamps + media references.
  - `full`: Adds tool-call summaries for each assistant turn.
  - `jsonl`: Exports raw `transcript_full.jsonl` (falling back to `transcript.jsonl`).
- **Optional privacy & offline helpers**:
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

- "Export the current conversation"
- "Export conversation `<conversation-id>` with redaction and media copied"
- "List my 15 most recent local conversations"

### Directly from Terminal (0 tokens, no model required)

```bash
# List recent local conversations (App + CLI)
python3 ~/.gemini/config/skills/conversation-export/scripts/export_conversation.py --list 15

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
