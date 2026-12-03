---
name: conversation-export
description: >-
  Export or copy local Antigravity (App, CLI, and IDE) conversations — current,
  by conversation ID, or by keyword — to clean Markdown, system clipboard, or
  raw JSONL using a deterministic local Python script without loading transcript
  contents into the model context. Use when the user asks to export a
  conversation, copy a session or last reply as Markdown, save chat history,
  list recent local conversation IDs, or archive a thread.
---

# 本机对话导出与复制（Antigravity App / CLI / IDE）

使用内置的确定性 Python 脚本导出或复制本机 Antigravity App（`~/.gemini/antigravity/brain/`）、CLI（`~/.gemini/antigravity-cli/brain/`）与 IDE（`~/.gemini/antigravity-ide/brain/`）的对话记录，**不将 `transcript*.jsonl` 正文读入模型上下文**。

> 提示：作为 Plugin 安装后，本插件还内置了 `PreInvocation` 零 Token Hook——直接发送 `!copy`、`!copy-last`、`!export` 或 `!export-list` 会在调用模型前直接拦截执行，完全不消耗 Token。

## 执行原则

1. **禁止读取整份日志**：不要用 `read_file` 或 shell 命令把 `transcript.jsonl` / `transcript_full.jsonl` 读入上下文；直接调用脚本完成解析、导出或写入剪贴板。
2. **默认直接执行，不无故反问**：除非用户要求含糊且无法定位目标对话，否则直接按以下规则一步完成：
   - **目标对话**：
     - 给出 ID → 传 `--id <conversation-id>`；
     - 给出标题/内容关键词（不知道 ID）→ 传 `--match "<关键词>"`；
     - 导出/复制“当前对话”或未指定目标 → **省略 `--id`**（脚本自动读取 `ANTIGRAVITY_CONVERSATION_ID`）。
   - **输出去向**：
     - 用户说“复制为 Markdown / 复制到剪贴板 / 复制上一条回复” → 传 **`--copy`**（默认只写入系统剪贴板，不落盘；如同时要求存文件再加 `--output`）。
     - 用户说“导出 / 保存” → 默认写入 `~/Downloads/conversation-<id>.md`（`jsonl` 为 `.jsonl`），指定路径时传 `--output <path>`。
   - **范围与格式**：
     - 仅复制/导出最近 N 条助手回复 → 传 `--last`（默认 1 条；`--last 1 --copy` 直接复制干净的 Markdown 正文）。
     - 默认格式 `compact`（精简 Markdown）；含工具调用摘要用 `--format full`；原始数据用 `--format jsonl`。
   - **敏感信息与附件**：
     - 默认保留原文；用户要求脱敏/外发分享时加 `--redact`。
     - 落盘时用户要求打包图片/离线查看加 `--copy-media`。

## 标准命令

保持命令形态简洁固定，不拼接环境变量展开、命令替换或链式命令（便于前缀授权复用）。按当前安装位置调用对应的 `export_conversation.py`（Plugin 路径为 `~/.gemini/config/plugins/agy-conversation-export/skills/conversation-export/scripts/export_conversation.py`；若仅作为独立 Skill 安装则在 `~/.gemini/config/skills/conversation-export/scripts/export_conversation.py`）：

```bash
# 导出当前对话到 ~/Downloads/（默认精简 Markdown）
python3 ~/.gemini/config/plugins/agy-conversation-export/skills/conversation-export/scripts/export_conversation.py

# 将当前对话直接复制为 Markdown 到剪贴板（不生成文件）
python3 ~/.gemini/config/plugins/agy-conversation-export/skills/conversation-export/scripts/export_conversation.py --copy

# 复制上一条助手回复的纯 Markdown 正文到剪贴板
python3 ~/.gemini/config/plugins/agy-conversation-export/skills/conversation-export/scripts/export_conversation.py --last --copy

# 按关键词匹配历史对话并复制为 Markdown
python3 ~/.gemini/config/plugins/agy-conversation-export/skills/conversation-export/scripts/export_conversation.py --match "路由器" --copy

# 导出指定对话（自动匹配 App / CLI / IDE）
python3 ~/.gemini/config/plugins/agy-conversation-export/skills/conversation-export/scripts/export_conversation.py --id <conversation-id>

# 完整模式 / 脱敏 / 打包附件 / 自定义输出路径
python3 ~/.gemini/config/plugins/agy-conversation-export/skills/conversation-export/scripts/export_conversation.py --id <conversation-id> --format full --redact --copy-media --output ~/Desktop/

# 列出最近 15 个本机对话（合并 App / CLI / IDE）
python3 ~/.gemini/config/plugins/agy-conversation-export/skills/conversation-export/scripts/export_conversation.py --list 15
```

## 沙盒与权限处理

1. 先按默认沙盒执行脚本。
2. 当需要跨对话读取其他对话目录、写入 `~/Downloads/` 等工作区外目录，或写入系统剪贴板（`pbcopy`）被沙盒拒绝时，**仅对该单条导出命令**以相同 `toolSummary` 开启 `BypassSandbox: true` 重试。

## 验证与交付

1. 确认脚本退出码为 `0`，并读取脚本打印的 `OK ...` 汇总信息（来源客户端、输出路径或 `out=clipboard`、消息数、字节数）。
2. 如为文件导出且需抽检格式，仅用 `read_file` 查看导出文件前 20–30 行即可，不必读取全文。
3. 回复时提供导出文件的可点击 `file://` 链接（或确认已写入系统剪贴板），以及来源、消息条数、字节数和是否启用脱敏/附件复制。
