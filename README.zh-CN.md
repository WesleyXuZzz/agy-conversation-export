# agy-conversation-export

[![CI](https://github.com/WesleyXuZzz/agy-conversation-export/actions/workflows/ci.yml/badge.svg)](https://github.com/WesleyXuZzz/agy-conversation-export/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://www.python.org/)

[English](README.md) | 简体中文

一站式 **Google Antigravity 插件**（零 Token `PreInvocation` Hook + Skill + 独立 CLI），用于将本机 **Antigravity App、CLI（`agy`）与 IDE** 的对话记录导出或复制为干净的 Markdown、系统剪贴板内容或原始 JSONL。

## 核心特性

- **真正的 0-Token 对话内命令（`PreInvocation` Hook）**：
  在任意 Antigravity 对话中直接输入 `!copy`、`!copy-last`、`!export` 或 `!export-list` —— Hook 会在**调用大模型之前**直接拦截执行本地 Python 导出脚本，弹出 macOS 通知横幅（可通过 `AGY_EXPORT_NO_NOTIFY=1` 关闭），并终止当前轮次，**全程消耗 0 Token**。
- **单命令安装为 Plugin**：
  在一个目录内同时打包 `plugin.json`、`hooks.json` 与 `skills/conversation-export/`，无需手动编辑全局 `hooks.json`，并可在 Antigravity 设置 → Plugins 中一键启停。
- **直接复制为 Markdown（`--copy`）**：
  直接将干净的 Markdown 写入系统剪贴板（`pbcopy` / `wl-copy` / `xclip` / `xsel` / `clip`），不残留临时文件。
- **仅复制最近 N 条回复（`--last [N]`）**：
  支持仅复制最新一条助手回复（纯 Markdown 正文，体验类似 Claude Code `/copy`）或最近 N 条回复。
- **关键词匹配历史对话（`--match`）**：
  无需记忆 UUID，按用户提问关键词自动定位最近匹配的本机对话。
- **跨端自动发现（App / CLI / IDE）**：
  自动扫描 `~/.gemini/antigravity/brain/`、`~/.gemini/antigravity-cli/brain/` 与 `~/.gemini/antigravity-ide/brain/`。
- **中英文自适应输出（`zh` / `en`）**：
  通知横幅、Hook 返回消息与导出 Markdown 标题默认跟随系统语言自动切换，也可通过 `AGY_EXPORT_LANG=zh|en` 显式指定。
- **零外部依赖**：
  纯 Python 3 标准库实现。

## 环境要求与兼容性

- **Python**：3.11+（仅依赖标准库，无需 `pip install`）。
- **操作系统与剪贴板支持**：
  - **macOS**：使用系统内置 `pbcopy` 与 `osascript`（通知横幅）。
  - **Linux**：使用 `wl-copy`（Wayland）、`xclip` 或 `xsel`（X11）；如需使用 `--copy` / `!copy`，请先安装其中之一。
  - **Windows**：使用系统内置 `clip`。请克隆到 `%USERPROFILE%\.gemini\config\plugins\agy-conversation-export`；若系统命令为 `python` 而非 `python3`，请相应调整 `hooks.json` 与 `SKILL.md`。

## 安装方式

### 方式一：作为 Antigravity Plugin 安装（推荐 — 包含 0-Token Hook + Skill）

```bash
mkdir -p ~/.gemini/config/plugins
git clone https://github.com/WesleyXuZzz/agy-conversation-export.git ~/.gemini/config/plugins/agy-conversation-export
```

或通过 Antigravity CLI 安装：

```bash
agy plugin install https://github.com/WesleyXuZzz/agy-conversation-export.git
```

在 Antigravity App、CLI 或 IDE 中开启新对话即可生效 —— **0-Token `!copy` / `!export` 命令**与 **`/conversation-export` Skill** 会同时启用。

随时更新到最新版本：

```bash
git -C ~/.gemini/config/plugins/agy-conversation-export pull
```

### 方式二：仅安装 Skill（不含 Hook）

```bash
git clone https://github.com/WesleyXuZzz/agy-conversation-export.git /tmp/agy-conversation-export
mkdir -p ~/.gemini/config/skills
cp -R /tmp/agy-conversation-export/skills/conversation-export ~/.gemini/config/skills/
```

### 卸载

可在 Antigravity 设置 → Plugins 中禁用，或直接删除插件目录：

```bash
rm -rf ~/.gemini/config/plugins/agy-conversation-export
```

## 使用方法

### 1. 对话内零 Token 命令（Plugin Hook）

直接在 Antigravity 对话框中发送以下命令（0 Token，不触发模型调用）：

| 命令 | 行为 |
| :--- | :--- |
| `!copy` | 将当前对话复制为干净的 Markdown 到剪贴板（不生成文件） |
| `!copy-last` | 仅复制最后一条助手回复的纯 Markdown 正文到剪贴板 |
| `!copy-last 3` | 复制最近 3 条助手回复到剪贴板 |
| `!copy --match "路由器"` | 查找最近包含 `"路由器"` 的对话并复制为 Markdown |
| `!export` | 将当前对话导出到 `~/Downloads/conversation-<id>.md` |
| `!export --redact --copy-media` | 导出时自动脱敏常见凭据并打包附带媒体文件 |
| `!export --format full` | 导出并包含工具调用摘要 |
| `!export --format jsonl` | 导出原始 `transcript_full.jsonl` |
| `!export-list 15` | 列出最近修改的 15 个本机对话（合并 App / CLI / IDE） |

> **提示**：由于 Hook 在调用模型前就结束了本轮对话，在 Antigravity 界面中点开对应的 Hook 步骤即可查看完整输出（例如 `!export-list` 列表或导出文件链接）。

### 2. 自然语言 / Slash 命令（Skill）

输入 `/conversation-export` 或直接用自然语言提出需求（例如：*“帮我脱敏导出当前对话”* 或 *“把上一条回复复制为 Markdown”*）。Skill 会直接调用本地脚本处理，不会把整份 `transcript*.jsonl` 正文读入模型上下文。

### 3. 在终端 / Raycast / 快捷指令中直接调用（0 Token）

```bash
SCRIPT=~/.gemini/config/plugins/agy-conversation-export/skills/conversation-export/scripts/export_conversation.py

# 列出最近的本机对话
python3 "$SCRIPT" --list 15

# 将指定对话直接复制为 Markdown 到剪贴板
python3 "$SCRIPT" --id <conversation-id> --copy

# 按关键词匹配并复制最后一条助手回复
python3 "$SCRIPT" --match "路由器" --last --copy

# 完整模式 + 脱敏 + 打包媒体文件 + 自定义输出目录
python3 "$SCRIPT" --id <conversation-id> --format full --redact --copy-media --output ~/Desktop/
```

## CLI 参数与环境变量

### CLI 参数

| 参数 | 说明 |
| :--- | :--- |
| `--id <id>` | 对话 ID（省略时默认读取 `$ANTIGRAVITY_CONVERSATION_ID`）。 |
| `--match <关键词>` | 按用户提问关键词匹配最近的本机对话。 |
| `--format <compact\|full\|jsonl>` | 导出格式：`compact`（默认，精简 Markdown）、`full`（含工具调用摘要）、`jsonl`（原始日志）。 |
| `--output <路径>` | 输出文件或目录路径（默认 `~/Downloads/conversation-<id>.<ext>`；单独使用 `--copy` 时不落盘）。 |
| `--copy` | 写入系统剪贴板（除非同时传入 `--output`，否则不生成文件）。 |
| `--last [N]` | 仅导出/复制最近 `N` 条助手回复（默认 `1`，仅支持 Markdown 模式）。 |
| `--redact` | 对常见密码、Bearer Token 和 API Key 前缀做保守脱敏。 |
| `--copy-media` | 将对话引用的上传媒体文件复制到导出文件旁的 `*_media/` 目录（需落盘输出）。 |
| `--list [N]` | 列出最近修改的 `N` 个本机对话（合并 App / CLI / IDE，默认 `15`）。 |
| `--brain-dir <目录>` | 手动指定 brain 目录，覆盖默认的跨端自动发现。 |
| `--transcript <文件>` | 直接指定 `transcript.jsonl` 或 `transcript_full.jsonl` 路径（供 Hook 调用）。 |

### 环境变量

| 变量 | 说明 |
| :--- | :--- |
| `ANTIGRAVITY_CONVERSATION_ID` | 未传 `--id` / `--match` 时默认使用的当前对话 ID。 |
| `AGY_EXPORT_LANG` | 强制指定输出语言（`zh` 或 `en`）；未设置时按系统 locale 自动判断。 |
| `AGY_EXPORT_NO_NOTIFY` | 设为 `1` 可关闭 macOS 下 `PreInvocation` Hook 的系统通知横幅。 |

## 工作原理与隐私说明

- **0-Token 拦截机制**：Antigravity 会在请求大模型前执行 `hooks/pre_invocation_hook.py`。普通对话消息会立即放行（返回 `{}`）；以 `!copy`、`!copy-last`、`!export`、`!export-list` 开头的命令会本地执行 `export_conversation.py` 并返回 `terminationBehavior: "terminate"`，完全跳过模型推理。
- **纯净导出（自动过滤触发命令）**：Markdown 导出（`compact` / `full`）会自动过滤被 Hook 拦截的孤立触发命令（如 `!export`、`!copy`），避免导出命令本身污染对话记录；`--format jsonl` 保持原始日志完整不变。
- **100% 本地运行**：脚本不发起任何网络请求，所有解析、导出与剪贴板操作均在本机完成。
- **脱敏说明**：`--redact` 采用保守正则匹配常见敏感模式（如 `密码:`、`password=`、`token:`、`Bearer ...`、`sk-...`、`ghp_...`、`AKIA...`），无法保证覆盖所有自定义凭据格式，公开分享前仍建议人工复核。

## 常见问题

- **Linux 下剪贴板复制失败**：请安装 `wl-copy`（Wayland）或 `xclip` / `xsel`（X11）。
- **通过 Skill 触发时提示权限/沙盒限制**：通过自然语言调用时，读取其他对话目录、写入 `~/Downloads/` 或调用 `pbcopy` 可能需要批准该条命令在沙盒外执行；使用 `!copy` / `!export` Hook 命令则无需额外确认。
- **提示未找到本机对话**：确认 `~/.gemini/antigravity*/brain/` 下存在对话日志，或通过 `--brain-dir <目录>` 手动指定。

## 开发与测试

运行标准库单元测试（无需安装任何第三方包）：

```bash
python3 -m unittest discover -s tests -v
```

## 目录结构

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

## 许可证

[MIT](LICENSE)
