<div align="center">

# Glossolalia

**A Local-First Desktop Vocabulary Learning App**

Bring learning, review, practice, analytics, and AI assistance together in one calm desktop workspace.

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PyQt6](https://img.shields.io/badge/PyQt6-6.8-41CD52?logo=qt&logoColor=white)](https://pypi.org/project/PyQt6/)
[![Local-first](https://img.shields.io/badge/local--first-yes-4F6F52)](#design-principles)
[![AI optional](https://img.shields.io/badge/AI-Ollama%20%7C%20DeepSeek-BE5836)](#optional-ai-configuration)
[![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-lightgrey)](#system-requirements)
[![License](https://img.shields.io/badge/license-AGPL--3.0--or--later-orange)](LICENSE)
[![Version](https://img.shields.io/badge/version-1.0.0-blue)](#version-information)

[English](README.md) · [简体中文](README_CH.md)

[Features](#features) · [Screenshots](#screenshots) · [Architecture](#architecture) · [Getting Started](#getting-started) · [Build & Packaging](#build--packaging) · [Data & Backups](#data-backup--migration) · [AI Setup](#optional-ai-configuration)

</div>

---

## Overview

Glossolalia is a **local-first** desktop application for vocabulary learning. Your vocabulary collection, review history, learning statistics, and AI history are stored in your own data directory. No account is required, and your data is never uploaded to a server.

Rather than combining a collection of generic tools, Glossolalia is designed as an integrated workspace centered on one goal: learning vocabulary.

1. **A complete learning loop:** Learn new words → spaced-repetition review → six types of practice → learning reports and weak-word analysis, forming an explainable learning cycle.
2. **An integrated vocabulary workflow:** Manage vocabulary, decks, pronunciation, context, example sentences, practice exercises, and backups in one application.
3. **Optional AI assistance:** Use local Ollama or cloud-based DeepSeek to generate passages, example sentences, dialogues, exercises, explanations, and translations. Review, analytics, practice, and backups work normally without AI. AI does not modify the review schedule.
4. **A considered desktop experience:** A paper-and-ink color palette, index-style sidebar, light and dark themes, Chinese and English interfaces, and keyboard-first interactions.

> **Version:** `1.0.0` · **Runtime:** Python 3.11+ (Python 3.13 recommended) · **Platforms:** Linux / macOS / Windows

### Why Glossolalia?

- **Built for vocabulary, not generic flashcards:** The dashboard, vocabulary library, learning, context, review, practice, and reports are all designed around vocabulary learning.
- **One continuous learning path:** Move from new words to review, practice, weak-word analysis, and reports without moving data between multiple applications.
- **Explainable feedback:** Mastery, weak-word scores, accuracy, and trends can all be traced back to specific records.
- **AI is optional, not mandatory:** The app is local-first and works offline. Connect a local or cloud model only when you need one.
- **Your data stays yours:** Keep your local collection and take it with you at any time using the open `.glossbackup` backup format.

---

## Table of Contents

- [Features](#features)
- [Screenshots](#screenshots)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [System Requirements](#system-requirements)
- [Getting Started](#getting-started)
- [Build & Packaging](#build--packaging)
- [Installation on Ubuntu](#installation-on-ubuntu)
- [First-Time Use](#first-time-use)
- [Data, Backup & Migration](#data-backup--migration)
- [Optional AI Configuration](#optional-ai-configuration)
- [Keyboard Shortcuts](#keyboard-shortcuts)
- [Troubleshooting](#troubleshooting)
- [License](#license)
- [Acknowledgements](#acknowledgements)
- [Version Information](#version-information)

---

## Features

| Module | Capabilities |
|---|---|
| **Dashboard** | Today's learning activity, due reviews, streak, goal progress, recent activity, and a 14-day activity chart |
| **Vocabulary** | Search, status filters, sorting, pagination, full CRUD operations, deck management (tree view, rename, merge, cleanup, delete), `.apkg` import/export, and pronunciation access |
| **Learning** | New words are introduced with the word and phonetic transcription first, followed by a three-level self-assessment (Don't know / Unsure / Know); the Unsure option reveals a hint; full cards and contextual examples are available |
| **Review** | Spaced-repetition scheduling, answer reveal, four-level grading (Again / Hard / Good / Easy), media playback, timer, and progress tracking |
| **Context** | Revisit recently learned words in example sentences, with pronunciation support |
| **Practice** | Six exercise types: multiple-choice vocabulary, English fill-in-the-blank, Chinese-to-English translation, meaning matching, sentence comprehension, and dialogue completion; generated locally with optional AI and automatic fallback on failure |
| **AI Learning** | Passages, example sentences, dialogues, exercises, explanations, and translations; streaming output, cancellation, history, caching, and quality checks; supports Ollama and DeepSeek |
| **Learning Reports** | Daily activity charts, weekly/monthly trends, accuracy, deck statistics, mastery, goals, and optional AI summaries |
| **Weak Words** | Explainable scores based on forgetting frequency, recent mistakes, overdue reviews, practice errors, and manual flags |
| **Goals** | Daily new-word, review, and study-time goals, plus weekly vocabulary goals; goals provide guidance without enforcing restrictions |
| **Data** | Full `.glossbackup` backups with validation and safe restoration, media, legacy learning-data import, and migration |
| **Experience** | Light and dark themes, Chinese/English interface, keyboard shortcuts, empty states, pagination, high-DPI support, and a resizable window with a minimum size of 860×560 |

### Design Principles

- **Local-first:** No network access by default. The app only contacts a configured provider when you explicitly use an AI feature.
- **AI assists; it does not schedule:** AI content is stored only in AI/practice history and never affects review scheduling.
- **Explainable:** Weak-word scores, mastery levels, and report metrics can be traced to their underlying records.
- **No data lock-in:** Your local collection and the open `.glossbackup` (ZIP) format make your data portable.

### Card Rendering

Card templates are usually written using browser CSS, while Qt rich text supports only a subset of CSS. Glossolalia's card-rendering pipeline adapts these templates for desktop display. It inlines `@import` rules, merges `<style>` blocks, removes `display:none` subtrees, rewrites `padding` as `margin`, compensates for inline spacing, clamps line heights, and limits image widths. This helps dictionary-style `.apkg` templates render correctly on desktop.

![Card rendering before and after](assets/screenshots/card-before-after.png)

---

## Screenshots

| Dashboard (Light) | Learning (New Words) |
| :---: | :---: |
| ![Dashboard](assets/screenshots/dashboard-light.png) | ![Learning](assets/screenshots/learn-front.png) |
| **Review (Answer Side)** | **Practice (Exercise and Word Selection)** |
| ![Review](assets/screenshots/review-light.png) | ![Practice](assets/screenshots/training.png) |
| **AI Learning** | **Context** |
| ![AI Learning](assets/screenshots/ai-learning.png) | ![Context](assets/screenshots/context.png) |

| Vocabulary Library | Learning Reports |
| :---: | :---: |
| ![Vocabulary Library](assets/screenshots/vocabulary.png) | ![Learning Reports](assets/screenshots/reports.png) |

<details>
<summary>More screenshots: Dark Theme and Deck Management</summary>

| Dashboard (Dark) | Review (Dark) |
| :---: | :---: |
| ![Dashboard Dark](assets/screenshots/dashboard-dark.png) | ![Review Dark](assets/screenshots/review-dark.png) |

| Practice (Dark) | AI Learning (Dark) |
| :---: | :---: |
| ![Practice Dark](assets/screenshots/training-dark.png) | ![AI Learning Dark](assets/screenshots/ai-learning-dark.png) |

![Deck Management](assets/screenshots/deck-manager.png)

</details>

---

## Architecture

Glossolalia uses a layered architecture: **UI → Service Layer → Learning Core / Analytics / Practice / AI**. Pages do not access the underlying collection directly. Business logic is centralized in the service layer, making the application easier to maintain and components easier to replace.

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

| Layer | Location | Responsibilities |
|---|---|---|
| UI | `src/glossolalia/ui/` | Window, pages, widgets, themes, card rendering, charts, and PDF export |
| Application Assembly | `src/glossolalia/app/` | `AppContext` brings paths, settings, and services together; logging and application entry point |
| Services | `src/glossolalia/services/` | Vocabulary, review, statistics, audio, backups, import/export, and language detection |
| Analytics | `src/glossolalia/analytics/` | Mastery, weak-word analysis, and metric calculations |
| Practice | `src/glossolalia/training/` | Exercise generation, grading, and session persistence |
| AI | `src/glossolalia/ai/` | Prompts, providers, streaming services, caching, quality checks, and secrets |
| Learning Core | `vendor/core/` | Spaced-repetition scheduling, cards, templates, media, and collection (Python + native bridge) |
| Optional Rust | `vendor/rust/` | Used when rebuilding the native bridge from source; Rust is not required for a standard build |

### Technical Notes

- **Scheduling:** The built-in spaced-repetition engine manages queues, due dates, and review history. The four ratings map to Again / Hard / Good / Easy. Learning and review share the same progress state.
- **Card rendering:** `ui/card_render.py` normalizes templates. `ui/card_view.py` handles adaptive height, disables internal scrollbars, and resamples images.
- **AI:** Providers handle transport only. Prompts, retries, caching, quality checks, and error mapping are implemented in `ai/service.py`. Generation runs in background threads so the UI remains responsive.
- **Security:** DeepSeek keys are stored in the system keyring when available; otherwise, they are stored in `secrets.json` with `0600` permissions. Keys are never written to logs or backups. `@import` is restricted to relative paths within the media directory.

---

## Project Structure

```text
Glossolalia/
├── src/glossolalia/              # Application source (src layout)
│   ├── app/                      # Entry point, AppContext, logging
│   ├── ui/                       # Pages, widgets, themes, card rendering, charts, PDF
│   │   ├── pages/                # dashboard/learn/review/vocabulary/context/
│   │   │                         # training/ai_learning/reports/settings
│   │   ├── dialogs/              # Deck management, practice-sheet export
│   │   └── ai/                   # Background generation workers
│   ├── services/                 # Vocabulary, review, statistics, audio, backup, import/export
│   ├── analytics/                # Mastery, weak words, metrics
│   ├── training/                 # Exercise generation, grading, storage
│   ├── ai/                       # Providers, prompts, cache, quality checks, secrets
│   ├── config/                   # Settings and i18n
│   ├── data/                     # Data-directory resolution
│   └── resources/                # Icons and SVG assets
├── vendor/
│   ├── core/                     # Built-in learning core (scheduling + cards + media + native bridge)
│   └── rust/                     # Optional Rust workspace for rebuilding the native bridge
├── scripts/                      # run.sh, build_linux.py, build_macos.py, entry.py
├── packaging/                    # Linux .desktop/icons, Windows PyInstaller/Inno Setup
├── assets/screenshots/           # README screenshots
├── build.sh / build.bat          # One-command build entry points (Linux/macOS / Windows)
├── pyproject.toml                # Project metadata, dependencies, Ruff configuration
├── requirements.txt              # Runtime dependencies
├── requirements-build.txt        # Packaging dependencies (PyInstaller)
├── Makefile                      # Development shortcuts (Linux/macOS)
└── README.md
```

`vendor/core/` includes a precompiled Linux x86_64 native bridge, so you can build the application without a Rust toolchain. To rebuild it from source, use `scripts/build_linux.py --rebuild-core` (requires Rust 1.80+ and `protoc`).

---

## System Requirements

| Platform | Runtime | Build |
|---|---|---|
| **Linux** | Python 3.11+, Qt 6 runtime libraries (such as `libxcb-cursor0`) | `dpkg-deb` is also required (on Ubuntu: `sudo apt install dpkg-dev`) |
| **macOS** | Python 3.11+ | Xcode Command Line Tools; produces an `.app` ZIP archive |
| **Windows** | Python 3.11+ | Python 3.13 x64, Rust MSVC, `protoc`, and optionally Inno Setup 6 |

- To build or run the application, you **do not need** Node.js, Yarn, Qt development packages, or Rust.
- To rebuild the native bridge: Rust 1.80+, Cargo, and `protoc` are required.
- Disk space: approximately 1.5 GB for dependencies and intermediate build files.

---

## Getting Started

### Option 1: One-Command Script (Recommended)

Run the following commands from the repository root:

```bash
# Linux / macOS: create .venv, install dependencies, and build
./build.sh

# Or run from source only (when .venv already exists)
./scripts/run.sh
```

```bat
:: Windows: check for Python 3.13 / Rust / protoc, then build
build.bat
```

### Option 2: Install Dependencies and Run Manually

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

./scripts/run.sh
```

### Option 3: Makefile (Linux/macOS)

```bash
make install      # Create .venv and install runtime dependencies
make run          # Launch from source
make build        # Invoke ./build.sh
make clean        # Remove build outputs
make help         # Show all available commands
```

On first launch, the application creates the collection and configuration in the data directory. You can specify a different data directory:

```bash
GLOSSOLALIA_BASE=/path/to/data ./scripts/run.sh
# or
./scripts/run.sh --base /path/to/data
```

---

## Build & Packaging

### One-Command Build

| Platform | Command | Output |
|---|---|---|
| Ubuntu / Debian | `./build.sh` | `dist/glossolalia_1.0.0_amd64.deb`, `dist/Glossolalia/` |
| macOS | `./build.sh` | `dist/Glossolalia-1.0.0-macos.zip` (contains the `.app`) |
| Windows | `build.bat` | `dist/Glossolalia-Portable-1.0.0.zip`, `dist/Glossolalia-Setup-1.0.0.exe` (requires Inno Setup 6) |

### Build Script Behavior

- Automatically locates the project root, creates or reuses `.venv`, and installs `requirements.txt` plus `requirements-build.txt`.
- Skips pip installation when dependencies have not changed and can be imported successfully. Use `./build.sh --skip-deps` for offline environments or when dependencies have already been installed manually.
- Set `PYTHON=/path/to/python3.13 ./build.sh` to select a Python interpreter. Run `./build.sh --help` for usage information.
- Cleans or rebuilds build outputs only; **user data is never deleted**.
- Performs a launch check after building. On Linux, it also generates a `.deb` package, `build-info.json`, and `SHA256SUMS`.

### Manual Linux Build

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

Build artifacts:

```text
dist/Glossolalia/                    # Self-contained application directory
dist/glossolalia_1.0.0_amd64.deb     # Ubuntu package
dist/build-info.json                 # Build number, UTC timestamp, source summary
dist/SHA256SUMS                      # Checksums
```

If your distribution does not provide Python 3.13, you can use `uv`:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
uv python install 3.13
uv venv --seed --python 3.13 .venv
. .venv/bin/activate
pip install -r requirements.txt -r requirements-build.txt
```

### Platform Notes

- **macOS:** `./build.sh` automatically selects `scripts/build_macos.py` and creates an `.app` ZIP archive. macOS and Xcode Command Line Tools are required. Handle signing and notarization after packaging with `codesign` / `notarytool`.
- **Windows:** `build.bat` is the entry point and invokes `packaging/windows/build_windows.ps1`. Requirements: Windows 10/11 x64, Python 3.13 x64, Visual Studio 2022 Build Tools (C++), Rust MSVC, and `protoc` (add it to `PATH` or set `PROTOC`). Inno Setup 6 is optional. Windows packages must be built in a native Windows environment; Linux build artifacts cannot be used.

---

## Installation on Ubuntu

```bash
sudo apt install ./dist/glossolalia_1.0.0_amd64.deb
glossolalia
```

| Item | Location |
|---|---|
| Installation directory | `/opt/glossolalia` |
| Launcher | `/usr/bin/glossolalia` |
| Application menu | **Glossolalia** |
| Data directory | `~/.local/share/Glossolalia` |

Upgrade: `sudo apt install ./glossolalia_<new-version>_amd64.deb` (replaces application files and preserves data).

Uninstall: `sudo apt remove glossolalia` (the data directory is **not deleted** by default; see [Data, Backup & Migration](#data-backup--migration) for complete removal).

For Windows builds, run `Glossolalia-Setup-*.exe` or extract the portable ZIP. The default installation directory is `%LOCALAPPDATA%\Programs\Glossolalia`, and data is stored in `%APPDATA%\Glossolalia`. Uninstalling preserves user data by default.

---

## First-Time Use

1. Open **Vocabulary → Add Word** and enter the Word and Meaning. You can also use **Import .apkg**.
2. Open **Learning** to process new words. First view the word and its phonetic transcription, then press `1` for Don't Know, `2` for Unsure (to reveal a hint), or `3` for Know.
3. Open **Review**, press `Space` to reveal the answer, and use `1`–`4` to rate your recall.
4. Check your actual learning statistics in **Learning Reports**. Then create your first backup under **Settings → Backup & Restore**.

> We recommend creating a full backup before importing a large `.apkg` file or making major changes to your decks.

---

## Data, Backup & Migration

All data is stored in your user directory. The application does not read data belonging to other applications.

| Data | Path (Linux / macOS) | Path (Windows) |
|---|---|---|
| Data root | `~/.local/share/Glossolalia` | `%APPDATA%\Glossolalia` |
| Learning database | `<root>/data/` (SQLite collection) | Same as left |
| Media | `<root>/data/collection.media/` | Same as left |
| AI / practice history | `<root>/data/glossolalia_ai.db` | Same as left |
| Settings | `<root>/config.json` | Same as left |
| Logs | `<root>/logs/glossolalia.log` | Same as left |
| Backups | `<root>/backups/*.glossbackup` | Same as left |
| DeepSeek key fallback | `<root>/secrets.json` (`0600`) | Same as left |

- **Full backup:** Go to Settings → Backup & Restore → Create Full Backup. It includes the collection, media, configuration, and AI/practice data, but **does not include API keys**. A `pre-restore` safety backup is created automatically before restoration.
- **Restore:** Select a backup and choose Restore. Previous data is moved to `backups/pre-restore-*` rather than being deleted directly.
- **Migration:** Copy the `.glossbackup` file to the new machine → install the same or a newer application version → restore the backup → re-enter your AI key.
- **An `.apkg` file is not a full backup:** It is intended for exchanging cards and media only. It does not include settings, AI history, or practice records.
- You can also use the `GLOSSOLALIA_BASE` environment variable or the `--base` argument to specify a different data directory.

---

## Optional AI Configuration

AI is entirely optional. Review, analytics, practice, and backups work normally without it. Once configured, **AI Learning** and **Generate Practice Questions with AI** become available.

### Ollama (Local, Recommended)

1. Install Ollama: <https://ollama.com/download>
2. Start it with `ollama serve` (the Windows installer usually starts it automatically).
3. Download a model: `ollama pull qwen2.5:7b`
4. In the application, go to **Settings → AI Settings** → select **Ollama** as the provider → set the address to `http://127.0.0.1:11434` → fetch available models → select a model → test the connection → save.
5. Open **AI Learning** to generate passages, example sentences, dialogues, exercises, and explanations.

A model with at least 7B parameters and instruction tuning is recommended. A 0.5B model is suitable only for checking whether the service is available.

### DeepSeek (Cloud, Paid)

1. Create an API key at <https://platform.deepseek.com/>.
2. In the application, go to **Settings → AI Settings** → select **DeepSeek** as the provider → set the Base URL to `https://api.deepseek.com/v1` → set the model to `deepseek-chat` → paste your key → test the connection → save.
3. The key is stored in the system keyring when available. Otherwise, it is stored in `secrets.json` with `0600` permissions. It is never written to logs or backups.

---

## Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+1` … `Ctrl+9` | Dashboard / Learning / Review / Vocabulary / Context / Practice / AI Learning / Learning Reports / Settings |
| `Ctrl+R` | Refresh the current page |
| `Space` / `Enter` | Review: reveal the answer; Practice: submit / next question |
| `1`–`4` | Review ratings: Again / Hard / Good / Easy |
| `1` / `2` / `3` | Learning: Don't Know / Unsure (hint) / Know |
| `Space` | Learning: play the pronunciation of the current word |

---

## Troubleshooting

| Symptom | Resolution |
|---|---|
| `glossolalia: command not found` | Make sure the `.deb` package was installed, or launch from source with `./scripts/run.sh` |
| `./build.sh: Permission denied` | Run `chmod +x build.sh` |
| Python 3.11+ not found | Install Python 3.13, or run `PYTHON=/path/to/python3.13 ./build.sh` |
| Network failure during `pip install` | Configure a PyPI proxy/mirror, or install dependencies in advance and use `./build.sh --skip-deps` |
| Qt reports missing `libxcb-cursor0` | Run `sudo apt install libxcb-cursor0` |
| Qt's xcb plugin fails to load | Install `libxcb-cursor0 libxkbcommon-x11-0`; run `QT_DEBUG_PLUGINS=1 glossolalia` for diagnostics |
| Application starts with no window | Check `~/.local/share/Glossolalia/logs/glossolalia.log`; try `QT_QPA_PLATFORM=xcb` |
| Chinese characters appear as boxes | Run `sudo apt install fonts-noto-cjk && fc-cache -fv` |
| Cannot connect to Ollama | Run `ollama serve`; check with `curl http://127.0.0.1:11434/api/tags` |
| DeepSeek returns 401 / 402 / 429 | The key may be invalid or expired / the balance may be insufficient / the request may be rate-limited. Reconfigure or try again later. |
| `.apkg` import fails | Export the deck again, check available disk space, and create a backup first |
| Data remains after uninstall | This is intentional. Manually delete the data directory if needed (back it up first). |

Log file: `~/.local/share/Glossolalia/logs/glossolalia.log` (Windows: `%APPDATA%\Glossolalia\logs\glossolalia.log`). API keys are not recorded in logs.

---

## License

This project is released under the **GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later)**. See [LICENSE](LICENSE) for the full license text.

- When modifying or distributing this project, comply with the AGPL source-code disclosure requirements.
- `vendor/core/` and `vendor/rust/` originate from upstream open-source projects and are distributed under their original licenses, identified here as AGPL-3.0-or-later. Additional information is available in [vendor/core/LICENSE](vendor/core/LICENSE).
- PyQt6 / Qt is distributed under GPL-3.0 (or a commercial license). This project does not bundle Qt binaries; they are introduced through dependency installation or the packaging process.

---

## Acknowledgements

- [Qt / PyQt6](https://www.riverbankcomputing.com/software/pyqt/) — Cross-platform desktop UI.
- [Ollama](https://ollama.com/) and [DeepSeek](https://www.deepseek.com/) — Optional AI services.
- The upstream open-source contributors behind the bundled learning core and native bridge.
- Everyone who has contributed vocabulary decks and feedback.

---

## Version Information

- Application version: `APP_VERSION` in `src/glossolalia/__init__.py` (currently `1.0.0`).
