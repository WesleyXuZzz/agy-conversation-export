# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-07

### Added
- Antigravity Plugin bundle (`plugin.json`, `hooks.json`, `hooks/pre_invocation_hook.py`, `skills/conversation-export/`).
- 0-token `PreInvocation` hook commands (`!copy`, `!copy-last`, `!export`, `!export-list`) with macOS notification banner (`AGY_EXPORT_NO_NOTIFY=1` to disable).
- Standalone local exporter (`export_conversation.py`) supporting `--copy`, `--last`, `--match`, `--format compact|full|jsonl`, `--redact`, `--copy-media`, and `--list` across App, CLI, and IDE transcripts.
- Bilingual (`zh` / `en`) auto-detection for hook notifications, hook responses, error messages, and exported Markdown headers, with `AGY_EXPORT_LANG` override.
- Automatic filtering of orphaned `PreInvocation` hook trigger commands from Markdown exports (`compact` / `full`), `--match` keyword lookup, and `--list` previews (while keeping `--format jsonl` raw).
- English (`README.md`) and Chinese (`README.zh-CN.md`) documentation covering installation, CLI options, environment variables, compatibility, privacy, and troubleshooting.
- Unit test suite (`tests/test_export_and_hook.py`) and GitHub Actions CI workflow (`.github/workflows/ci.yml`) testing Python 3.11–3.13.
