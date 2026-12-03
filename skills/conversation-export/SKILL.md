---
name: conversation-export
description: >-
  Export local Antigravity (App and CLI) conversations — current or by
  conversation ID — to clean Markdown or raw JSONL using a deterministic local
  Python script without loading transcript contents into the model context. Use
  when the user asks to export a conversation, save chat history, list recent
  local conversation IDs, or archive a thread to Markdown/JSONL.
---

# 本机对话导出（Antigravity App & CLI）

使用内置的确定性 Python 脚本导出本机 Antigravity App（`~/.gemini/antigravity/brain/`）与 Antigravity CLI（`~/.gemini/antigravity-cli/brain/`）的对话记录，**不将 `transcript*.jsonl` 正文读入模型上下文**，确保导出完整、低延迟、低 Token 消耗。

## 执行原则

1. **禁止读取整份日志**：不要用 `read_file` 或 shell 命令把 `transcript.jsonl` / `transcript_full.jsonl` 读入上下文；直接调用脚本完成解析和导出。
2. **默认直接执行，不无故反问**：除非用户要求含糊且无法定位目标对话，否则直接使用以下默认配置一步完成：
   - **目标对话**：用户给出 ID 时传 `--id <conversation-id>`；要求导出“当前对话”或未指定 ID 时**省略 `--id`**（脚本自动读取环境变量 `ANTIGRAVITY_CONVERSATION_ID`）。
   - **客户端自动识别**：脚本默认依次检查 App 与 CLI 两个 `brain` 目录，无需手动区分来源；如需指定，可传 `--brain-dir <path>`。
   - **导出格式**：默认 `compact`（精简 Markdown，仅用户显式输入与助手正文回复 + 本地时间戳 + 媒体路径）。用户要求含工具调用摘要时用 `--format full`；要求原始数据时用 `--format jsonl`。
   - **输出位置**：默认写入 `~/Downloads/conversation-<id>.md`（`jsonl` 格式为 `.jsonl`）。用户指定路径或目录时传 `--output <path>`。
   - **敏感信息**：默认保留原文（不脱敏）；仅当用户要求脱敏或外发分享时加 `--redact`。
   - **图片附件**：默认保留路径引用；当用户要求打包图片/离线查看时加 `--copy-media`。

## 标准命令

保持命令形态简洁固定，不拼接环境变量展开、命令替换或链式命令（便于前缀授权复用）：

```bash
# 导出当前对话（默认精简 Markdown -> ~/Downloads/）
python3 ~/.gemini/config/skills/conversation-export/scripts/export_conversation.py

# 导出指定对话（自动匹配 App 或 CLI）
python3 ~/.gemini/config/skills/conversation-export/scripts/export_conversation.py --id <conversation-id>

# 完整模式 / 脱敏 / 打包附件 / 自定义输出路径
python3 ~/.gemini/config/skills/conversation-export/scripts/export_conversation.py --id <conversation-id> --format full --redact --copy-media --output ~/Desktop/

# 不知道 ID 时，列出最近 15 个本机对话（合并 App & CLI）
python3 ~/.gemini/config/skills/conversation-export/scripts/export_conversation.py --list 15
```

## 沙盒与权限处理

1. 先按默认沙盒执行脚本。
2. 当需要跨对话读取其他对话目录或写入 `~/Downloads/` 等工作区外目录被沙盒拒绝时，**仅对该单条导出命令**以相同 `toolSummary` 开启 `BypassSandbox: true` 重试。

## 验证与交付

1. 确认脚本退出码为 `0`，并读取脚本打印的 `OK ...` 汇总信息（来源客户端、来源文件、输出路径、消息数、字节数）。
2. 如需抽检格式，仅用 `read_file` 查看导出文件前 20–30 行即可，不必读取全文。
3. 回复时提供导出文件的可点击 `file://` 链接，以及起止时间、消息条数、文件大小和是否启用脱敏/附件复制。
