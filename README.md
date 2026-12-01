<div align="center">

# Glossolalia

**本地优先的单词学习桌面应用**

把学习、复习、训练、分析与 AI 辅助，收进一个安静的桌面工具。

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PyQt6](https://img.shields.io/badge/PyQt6-6.8-41CD52?logo=qt&logoColor=white)](https://pypi.org/project/PyQt6/)
[![Local-first](https://img.shields.io/badge/local--first-yes-4F6F52)](#设计原则)
[![AI optional](https://img.shields.io/badge/AI-Ollama%20%7C%20DeepSeek-BE5836)](#ai-配置可选)
[![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-lightgrey)](#环境要求)
[![License](https://img.shields.io/badge/license-AGPL--3.0--or--later-orange)](LICENSE)
[![Version](https://img.shields.io/badge/version-1.0.0-blue)](#版本信息)

[功能](#功能) · [界面预览](#界面预览) · [架构](#架构) · [快速开始](#快速开始) · [构建与打包](#构建与打包) · [数据](#数据备份与迁移) · [AI 配置](#ai-配置可选)

</div>

---

## 项目简介

Glossolalia 是一个 **local-first（本地优先）** 的桌面单词学习应用：词库、复习记录、
学习统计和 AI 历史都保存在用户自己的目录中，不需要账号，也不会上传到任何服务器。

它不是把几个通用工具拼在一起，而是围绕「背单词」这一件事设计的一体化工作台：

1. **学习闭环**：新词学习 → 间隔重复复习 → 六类练习 → 学习报告 / 薄弱词，形成可解释的循环。
2. **词汇工作流**：词库、卡组、发音、语境、例句、练习卷、备份都在同一个应用里完成。
3. **可选 AI**：本地 Ollama 或云端 DeepSeek，用于生成短文、例句、对话、练习和解释。
   不配置 AI 也能完整使用复习、统计、训练和备份；AI 不会修改复习调度。
4. **桌面质感**：纸墨配色、索引式侧栏、明暗主题、中文/英文界面、键盘优先的操作。

> **版本**：`1.0.0` · **运行环境**：Python 3.11+（推荐 3.13）· **平台**：Linux / macOS / Windows

### 为什么是 Glossolalia

- **为单词而生，而不是通用卡片工具**：首页、词库、学习、语境、复习、训练、报告都围绕词汇学习设计。
- **一条完整的学习路径**：从新词到复习，再到练习、薄弱词和报告，不需要在多个应用之间搬数据。
- **可解释的反馈**：掌握度、薄弱词分数、正确率和趋势都能追溯到具体记录。
- **AI 是选择题，不是必答题**：本地优先、离线可用；需要时再接入本地或云端模型。
- **数据属于你**：本地卡片集合 + 开放的 `.glossbackup` 备份，随时可以带走。

---

## 目录

- [功能](#功能)
- [界面预览](#界面预览)
- [架构](#架构)
- [项目结构](#项目结构)
- [环境要求](#环境要求)
- [快速开始](#快速开始)
- [构建与打包](#构建与打包)
- [安装（Ubuntu）](#安装ubuntu)
- [首次使用](#首次使用)
- [数据、备份与迁移](#数据备份与迁移)
- [AI 配置（可选）](#ai-配置可选)
- [键盘快捷键](#键盘快捷键)
- [常见问题](#常见问题)
- [许可证](#许可证)
- [致谢](#致谢)
- [版本信息](#版本信息)

---

## 功能

| 模块 | 能力 |
|---|---|
| **首页** | 今日学习、待复习、连续天数、目标进度、最近学习、14 天活动曲线 |
| **单词库** | 搜索、状态筛选、排序、分页、增删改、卡组管理（树形/重命名/合并/清理/删除）、`.apkg` 导入导出、发音入口 |
| **学习** | 新词先看词与音标，三档自评（不认识 / 模糊 / 认识）；「模糊」展开提示；可选完整卡片与语境例句 |
| **复习** | 间隔重复调度、显示答案、四档评分（重来 / 困难 / 良好 / 简单）、媒体播放、计时与进度 |
| **语境** | 把最近学过的词放回例句中重读，支持发音 |
| **训练** | 六类练习：单词选择、英文填空、中译英、词义匹配、例句理解、对话补全；本地生成，可选 AI，失败自动回退 |
| **AI 学习** | 短文、例句、对话、练习、解释/翻译；流式输出、取消、历史、缓存、质量检查；Ollama / DeepSeek |
| **学习报告** | 每日曲线、周/月趋势、正确率、卡组统计、掌握度、目标、可选 AI 总结 |
| **薄弱词** | 综合遗忘次数、近期错误、逾期、练习错误与手动标记，给出可解释分数 |
| **目标** | 每日新词/复习/时长、每周单词目标；只做提示，不强制 |
| **数据** | 完整备份 `.glossbackup`（校验/安全恢复）、媒体、导入旧版学习数据、迁移 |
| **体验** | 明暗主题、中文/English、键盘快捷键、空状态、分页、高 DPI、最小 860×560 可缩放窗口 |

### 设计原则

- **本地优先**：默认不联网；只有显式使用 AI 时才访问所配置的服务商。
- **AI 是辅助，不是调度器**：AI 内容只写入 AI/训练历史，不参与复习排期。
- **可解释**：薄弱词分数、掌握度、报告数字都能追溯到具体记录。
- **不锁数据**：本地卡片集合 + 开放的 `.glossbackup`（ZIP）格式，随时可以带走。

### 卡片渲染

卡片模板通常按浏览器 CSS 编写，而 Qt 富文本只支持 CSS 的一个子集。Glossolalia 的卡片渲染管线会
内联 `@import`、合并 `<style>`、删除 `display:none` 子树、把 `padding` 改写为 `margin`、
补偿行内间距、夹紧行高、限制图片宽度，让词典类 `.apkg` 模板在桌面端也能正常排版。

![卡片修复前后](assets/screenshots/card-before-after.png)

---

## 界面预览

| 首页（浅色） | 学习（新词） |
| :---: | :---: |
| ![首页](assets/screenshots/dashboard-light.png) | ![学习](assets/screenshots/learn-front.png) |
| **复习（答案面）** | **训练（选题与选词）** |
| ![复习](assets/screenshots/review-light.png) | ![训练](assets/screenshots/training.png) |
| **AI 学习** | **语境** |
| ![AI 学习](assets/screenshots/ai-learning.png) | ![语境](assets/screenshots/context.png) |

| 单词库 | 学习报告 |
| :---: | :---: |
| ![单词库](assets/screenshots/vocabulary.png) | ![学习报告](assets/screenshots/reports.png) |

<details>
<summary>更多截图：深色主题与卡组管理</summary>

| 首页（深色） | 复习（深色） |
| :---: | :---: |
| ![首页深色](assets/screenshots/dashboard-dark.png) | ![复习深色](assets/screenshots/review-dark.png) |

| 训练（深色） | AI 学习（深色） |
| :---: | :---: |
| ![训练深色](assets/screenshots/training-dark.png) | ![AI 深色](assets/screenshots/ai-learning-dark.png) |

![卡组管理](assets/screenshots/deck-manager.png)

</details>

---

## 架构

Glossolalia 采用 **UI → 服务层 → 学习内核 / 分析 / 训练 / AI** 的分层结构。
页面不直接操作底层集合，所有业务能力都收敛在服务层，便于维护和替换。

```mermaid
flowchart LR
    UI["PyQt6 UI<br/>ui/pages, ui/widgets"] --> SVC["Service layer<br/>services/"]
    SVC --> CORE["Learning core<br/>vendor/core"]
    SVC --> ANA["Analytics<br/>analytics/"]
    SVC --> TRN["Training<br/>training/"]
    SVC --> AI["AI orchestration<br/>ai/"]
    AI --> OLL["Ollama<br/>(local, optional)"]
    AI --> DS["DeepSeek<br/>(cloud, optional)"]
    CORE --> DB[("study database<br/>+ media")]
    AI --> AIDB[("glossolalia_ai.db")]
    TRN --> AIDB
```

| 层 | 位置 | 职责 |
|---|---|---|
| 界面 | `src/glossolalia/ui/` | 窗口、页面、控件、主题、卡片渲染、图表、PDF 导出 |
| 应用装配 | `src/glossolalia/app/` | `AppContext` 把路径、设置、服务装配在一起；日志与入口 |
| 服务 | `src/glossolalia/services/` | 词库、复习、统计、音频、备份、导入导出、语言识别 |
| 统计 | `src/glossolalia/analytics/` | 掌握度、薄弱词、指标计算 |
| 训练 | `src/glossolalia/training/` | 出题、评分、会话持久化 |
| AI | `src/glossolalia/ai/` | 提示词、Provider、流式服务、缓存、质量检查、密钥 |
| 学习内核 | `vendor/core/` | 间隔重复调度、卡片、模板、媒体、集合（Python + 原生桥） |
| 可选 Rust | `vendor/rust/` | 从源码重建原生桥时使用；普通构建不需要 Rust |

技术要点：

- **调度**：内置间隔重复引擎负责队列、到期与复习历史；四档评分映射到
  Again / Hard / Good / Easy，学习与复习共享同一套进度。
- **卡片渲染**：`ui/card_render.py` 负责归一化模板；`ui/card_view.py` 负责高度自适应、
  关闭内部滚动条和图片重采样。
- **AI**：Provider 只负责传输；提示词、重试、缓存、质量检查、错误映射都在
  `ai/service.py`。生成在后台线程执行，UI 不阻塞。
- **安全**：DeepSeek Key 优先放系统 keyring，否则写 `secrets.json`（`0600`）；
  Key 不进日志、不进备份。`@import` 只允许媒体目录内的相对路径。

---

## 项目结构

```text
Glossolalia/
├── src/glossolalia/              # 应用源码（src layout）
│   ├── app/                      # 入口、AppContext、日志
│   ├── ui/                       # 页面、控件、主题、卡片渲染、图表、PDF
│   │   ├── pages/                # dashboard/learn/review/vocabulary/context/
│   │   │                         # training/ai_learning/reports/settings
│   │   ├── dialogs/              # 卡组管理、练习卷导出
│   │   └── ai/                   # 后台生成 worker
│   ├── services/                 # 词库、复习、统计、音频、备份、导入导出
│   ├── analytics/                # 掌握度、薄弱词、指标
│   ├── training/                 # 出题、评分、存储
│   ├── ai/                       # Provider、提示词、缓存、质量检查、密钥
│   ├── config/                   # 设置与 i18n
│   ├── data/                     # 数据目录解析
│   └── resources/                # 图标、SVG
├── vendor/
│   ├── core/                     # 内置学习内核（调度 + 卡片 + 媒体 + 原生桥）
│   └── rust/                     # 可选：重建原生桥的 Rust workspace
├── scripts/                      # run.sh、build_linux.py、build_macos.py、entry.py
├── packaging/                    # Linux .desktop/icon、Windows PyInstaller/Inno Setup
├── assets/screenshots/           # README 截图
├── build.sh / build.bat          # 一键构建入口（Linux/macOS / Windows）
├── pyproject.toml                # 项目元数据、依赖、ruff 配置
├── requirements.txt              # 运行时依赖
├── requirements-build.txt        # 打包依赖（PyInstaller）
├── Makefile                      # 开发快捷命令（Linux/macOS）
└── README.md
```

`vendor/core/` 内含预编译的 Linux x86_64 原生桥；没有 Rust 工具链时也能直接构建应用。
需要从源码重建时使用 `scripts/build_linux.py --rebuild-core`（需要 Rust 1.80+ 与 `protoc`）。

---

## 环境要求

| 平台 | 运行 | 构建 |
|---|---|---|
| **Linux** | Python 3.11+，Qt 6 运行库（`libxcb-cursor0` 等） | 额外需要 `dpkg-deb`（Ubuntu：`sudo apt install dpkg-dev`） |
| **macOS** | Python 3.11+ | Xcode Command Line Tools；产物为 `.app` zip |
| **Windows** | Python 3.11+ | Python 3.13 x64、Rust MSVC、`protoc`、可选 Inno Setup 6 |

- 仅构建/运行应用：**不需要** Node.js、Yarn、Qt 开发包或 Rust。
- 重建原生桥：Rust 1.80+、Cargo、`protoc`。
- 磁盘：依赖 + 打包中间文件约 1.5 GB。

---

## 快速开始

### 方式一：一键脚本（推荐）

在仓库根目录执行：

```bash
# Linux / macOS：创建 .venv、安装依赖、打包
./build.sh

# 或只从源码运行（已有 .venv 时）
./scripts/run.sh
```

```bat
:: Windows：检查 Python 3.13 / Rust / protoc 后打包
build.bat
```

### 方式二：手动安装依赖并运行

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

./scripts/run.sh
```

### 方式三：Makefile（Linux/macOS）

```bash
make install      # 创建 .venv 并安装运行时依赖
make run          # 从源码启动
make build        # 调用 ./build.sh
make clean        # 清理构建输出
make help         # 查看全部命令
```

首次启动会在数据目录创建集合与配置。可指定其他数据目录：

```bash
GLOSSOLALIA_BASE=/path/to/data ./scripts/run.sh
# 或
./scripts/run.sh --base /path/to/data
```

---

## 构建与打包

### 一键构建

| 平台 | 命令 | 产物 |
|---|---|---|
| Ubuntu / Debian | `./build.sh` | `dist/glossolalia_1.0.0_amd64.deb`、`dist/Glossolalia/` |
| macOS | `./build.sh` | `dist/Glossolalia-1.0.0-macos.zip`（含 `.app`） |
| Windows | `build.bat` | `dist/Glossolalia-Portable-1.0.0.zip`、`dist/Glossolalia-Setup-1.0.0.exe`（需 Inno Setup 6） |

脚本行为：

- 自动定位项目根目录，创建或复用 `.venv`，安装 `requirements.txt` + `requirements-build.txt`。
- 依赖未变化且可导入时跳过 pip；`./build.sh --skip-deps` 用于离线或已手工装好依赖的环境。
- `PYTHON=/path/to/python3.13 ./build.sh` 可指定解释器；`./build.sh --help` 查看帮助。
- 只清理/重建构建输出，**不会删除用户数据**。
- 构建结束会做一次启动检查；Linux 还会生成 `.deb`、`build-info.json` 与 `SHA256SUMS`。

### 手动构建 Linux

```bash
sudo apt update
sudo apt install -y python3.13 python3.13-venv python3-pip dpkg-dev

cd Glossolalia
python3.13 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt -r requirements-build.txt

python scripts/build_linux.py
```

产物：

```text
dist/Glossolalia/                    # 自包含程序目录
dist/glossolalia_1.0.0_amd64.deb     # Ubuntu 安装包
dist/build-info.json                 # 构建号、UTC 时间、源码摘要
dist/SHA256SUMS                      # 校验和
```

如果发行版没有 Python 3.13，可用 `uv`：

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
uv python install 3.13
uv venv --seed --python 3.13 .venv
. .venv/bin/activate
pip install -r requirements.txt -r requirements-build.txt
```

### 平台说明

- **macOS**：`./build.sh` 会自动选择 `scripts/build_macos.py`，生成 `.app` zip。
  需要 macOS + Xcode Command Line Tools；签名/公证请在打包后用 `codesign` / `notarytool` 处理。
- **Windows**：`build.bat` 是入口，实际调用 `packaging/windows/build_windows.ps1`。
  需要 Windows 10/11 x64、Python 3.13 x64、Visual Studio 2022 Build Tools（C++）、
  Rust MSVC、`protoc`（可加入 PATH 或设置 `PROTOC`）、可选 Inno Setup 6。
  Windows 包在 Windows 原生环境构建，不能使用 Linux 产物。

---

## 安装（Ubuntu）

```bash
sudo apt install ./dist/glossolalia_1.0.0_amd64.deb
glossolalia
```

| 项目 | 位置 |
|---|---|
| 安装目录 | `/opt/glossolalia` |
| 启动器 | `/usr/bin/glossolalia` |
| 应用菜单 | **Glossolalia** |
| 数据目录 | `~/.local/share/Glossolalia` |

升级：`sudo apt install ./glossolalia_<新版本>_amd64.deb`（程序文件替换，数据保留）。
卸载：`sudo apt remove glossolalia`（默认**不删除**数据目录；彻底删除见
[数据、备份与迁移](#数据备份与迁移)）。

Windows 构建产物：运行 `Glossolalia-Setup-*.exe` 或解压便携 ZIP；默认安装到
`%LOCALAPPDATA%\Programs\Glossolalia`，数据在 `%APPDATA%\Glossolalia`，卸载默认保留数据。

---

## 首次使用

1. 打开「单词库」→「添加单词」，填写 Word 与 Meaning；也可以「导入 .apkg」。
2. 打开「学习」处理新词：先看词与音标，按 `1` 不认识、`2` 模糊（展开提示）、`3` 认识。
3. 打开「复习」，按 `Space` 显示答案，按 `1`–`4` 评分。
4. 在「学习报告」查看真实统计；在「设置 → 备份与恢复」创建第一份备份。

> 建议先创建一份完整备份，再导入大型 `.apkg` 或调整卡组。

---

## 数据、备份与迁移

所有数据都在用户目录下，应用不会读取其他应用的数据。

| 内容 | 路径（Linux / macOS） | 路径（Windows） |
|---|---|---|
| 数据根目录 | `~/.local/share/Glossolalia` | `%APPDATA%\Glossolalia` |
| 学习数据库 | `<根>/data/`（SQLite 集合） | 同左 |
| 媒体 | `<根>/data/collection.media/` | 同左 |
| AI/训练历史 | `<根>/data/glossolalia_ai.db` | 同左 |
| 设置 | `<根>/config.json` | 同左 |
| 日志 | `<根>/logs/glossolalia.log` | 同左 |
| 备份 | `<根>/backups/*.glossbackup` | 同左 |
| DeepSeek Key 回退 | `<根>/secrets.json`（`0600`） | 同左 |

- **完整备份**：设置 → 备份与恢复 → 创建完整备份。包含集合、媒体、配置、AI/训练数据，
  **不包含 API Key**；恢复前会自动创建 `pre-restore` 安全备份。
- **恢复**：选中备份 → 恢复。旧数据移入 `backups/pre-restore-*`，不会直接删除。
- **迁移**：复制 `.glossbackup` 到新机器 → 安装同版本或更新版本 → 恢复 → 重新输入 AI Key。
- **`.apkg` 不是完整备份**：它只用于卡片/媒体交换，不包含设置、AI 历史和训练记录。
- 也可用 `GLOSSOLALIA_BASE` 环境变量或 `--base` 指定其他数据目录。

---

## AI 配置（可选）

AI 完全可选。不配置时，复习、统计、训练、备份都正常工作；配置后，「AI 学习」与
“使用 AI 生成训练题”才会启用。

### Ollama（本地，推荐）

1. 安装 Ollama：<https://ollama.com/download>
2. 启动：`ollama serve`（Windows 安装版通常自动运行）
3. 下载模型：`ollama pull qwen2.5:7b`
4. 应用：**设置 → AI 设置** → 服务商 **Ollama** → 地址 `http://127.0.0.1:11434`
   → 获取模型 → 选择 → 测试连接 → 保存。
5. 在「AI 学习」生成短文 / 例句 / 对话 / 练习 / 解释。

建议 ≥7B 指令模型；0.5B 仅适合检查服务是否可用。

### DeepSeek（云端，付费）

1. 在 <https://platform.deepseek.com/> 创建 API Key。
2. 应用：**设置 → AI 设置** → 服务商 **DeepSeek** → Base URL `https://api.deepseek.com/v1`
   → 模型 `deepseek-chat` → 粘贴 Key → 测试连接 → 保存。
3. Key 优先存入系统 keyring；无 keyring 时存 `secrets.json`（`0600`），
   不写入日志或备份。

---

## 键盘快捷键

| 快捷键 | 动作 |
|---|---|
| `Ctrl+1` … `Ctrl+9` | 首页 / 学习 / 复习 / 单词库 / 语境 / 训练 / AI 学习 / 学习报告 / 设置 |
| `Ctrl+R` | 刷新当前页 |
| `Space` / `Enter` | 复习：显示答案；训练：提交 / 下一题 |
| `1`–`4` | 复习评分：重来 / 困难 / 良好 / 简单 |
| `1` / `2` / `3` | 学习：不认识 / 模糊（提示）/ 认识 |
| `Space` | 学习：播放当前单词发音 |

---

## 常见问题

| 现象 | 处理 |
|---|---|
| `glossolalia: command not found` | 确认 `.deb` 安装完成，或从源码 `./scripts/run.sh` |
| `./build.sh: Permission denied` | `chmod +x build.sh` |
| 找不到 Python 3.11+ | 安装 Python 3.13，或 `PYTHON=/path/to/python3.13 ./build.sh` |
| `pip install` 网络失败 | 配置 PyPI 代理/镜像；或预装依赖后 `./build.sh --skip-deps` |
| Qt 报 `libxcb-cursor0` 缺失 | `sudo apt install libxcb-cursor0` |
| Qt 插件 xcb 加载失败 | 安装 `libxcb-cursor0 libxkbcommon-x11-0`；`QT_DEBUG_PLUGINS=1 glossolalia` 查看 |
| 启动无窗口 | 查看 `~/.local/share/Glossolalia/logs/glossolalia.log`；尝试 `QT_QPA_PLATFORM=xcb` |
| 中文显示为方块 | `sudo apt install fonts-noto-cjk && fc-cache -fv` |
| Ollama 连接失败 | `ollama serve`；`curl http://127.0.0.1:11434/api/tags` |
| DeepSeek 401 / 402 / 429 | Key 错误或过期 / 余额不足 / 限流；重新配置或稍后重试 |
| `.apkg` 导入失败 | 重新导出该卡片包；检查磁盘空间；先备份 |
| 卸载后数据还在 | 这是设计；需要时手动删除数据目录（先备份） |

日志：`~/.local/share/Glossolalia/logs/glossolalia.log`
（Windows：`%APPDATA%\Glossolalia\logs\glossolalia.log`）。日志不记录 API Key。

---

## 许可证

本项目以 **GNU Affero General Public License v3.0 or later（AGPL-3.0-or-later）**
发布。完整文本见 [LICENSE](LICENSE)。

- 修改与分发时请遵守 AGPL 的源码提供义务。
- `vendor/core/` 与 `vendor/rust/` 来自上游开源项目，按其原始许可以
  AGPL-3.0-or-later 发布；附加说明见 [vendor/core/LICENSE](vendor/core/LICENSE)。
- PyQt6 / Qt 以 GPL-3.0（或商业许可）分发；本项目不捆绑 Qt 二进制，
  由依赖安装或打包过程引入。

---

## 致谢

- [Qt / PyQt6](https://www.riverbankcomputing.com/software/pyqt/) — 跨平台桌面 UI。
- [Ollama](https://ollama.com/) 与 [DeepSeek](https://www.deepseek.com/) — 可选 AI 服务。
- 内置学习内核与原生桥的上游开源贡献者。
- 所有为词库和反馈提供帮助的使用者。

---

## 版本信息

- 应用版本：`src/glossolalia/__init__.py` 中的 `APP_VERSION`（当前 `1.0.0`）。
- 构建时由 `scripts/build_linux.py` 生成 `src/glossolalia/_buildinfo.py`：
  构建号、UTC 时间、源码 SHA-256、Git commit（如果可用）。
- 打包后可查看 `dist/build-info.json`，或运行 `glossolalia --version`。
