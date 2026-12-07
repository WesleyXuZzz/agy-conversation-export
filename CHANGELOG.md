# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Bilingual (`zh` / `en`) auto-detection for hook notifications, hook responses, error messages, and exported Markdown headers, with `AGY_EXPORT_LANG` override.
- Chinese documentation (`README.zh-CN.md`) and expanded English documentation (`README.md`) with CLI options, environment variables, compatibility, privacy, and troubleshooting sections.
- macOS notification banner for 0-token `PreInvocation` hook commands (`AGY_EXPORT_NO_NOTIFY=1` to disable).
- Unit test suite (`tests/test_export_and_hook.py`), GitHub Actions CI workflow (`.github/workflows/ci.yml`), and `.gitignore`.

### Changed
- Markdown exports (`compact` / `full`) automatically exclude orphaned `PreInvocation` hook trigger commands (`!copy`, `!copy-last`, `!export`, `!export-list`) and recompute the exported time range (`--format jsonl` remains raw).
- Updated CLI help text and docstring in `export_conversation.py` to reflect App, CLI & IDE support consistently.

### Fixed
- Prevented `--match` keyword lookup and `--list` previews from matching or displaying hook trigger commands (e.g., in-chat `!copy --match "..."` no longer self-matches the current conversation).

## [0.1.0] - 2026-12-03

### Added
- Antigravity Plugin bundle (`plugin.json`, `hooks.json`, `hooks/pre_invocation_hook.py`, `skills/conversation-export/`).
- 0-token `PreInvocation` hook commands: `!copy`, `!copy-last`, `!export`, and `!export-list`.
- Standalone local exporter (`export_conversation.py`) supporting `--copy`, `--last`, `--match`, `--format compact|full|jsonl`, `--redact`, `--copy-media`, and `--list` across App, CLI, and IDE transcripts.
