# Onyx

**Hearthstone Wild Shadow Priest OCR and automation assistant**

Onyx is a cross-platform Windows and macOS tool for screen capture, OCR, game-state detection, and Shadow Priest decision-making. It can run a match loop and requeue for the next game.

> [!IMPORTANT]
> Place the Shadow Priest deck in **Deck Slot #1**, the first deck at the top-left of the deck-selection screen.

> [!WARNING]
> Game automation may violate Blizzard's Hearthstone Terms of Service and can put an account at risk. This project is for computer vision, automation testing, and game-AI research only. Use it at your own risk.

## README / 自述

| English | 简体中文 | 繁體中文 |
|---|---|---|
| [Overview](#overview) | [项目简介](#项目简介) | [專案簡介](#專案簡介) |
| [Installation](#installation) | [安装](#安装) | [安裝](#安裝) |
| [Usage](#usage) | [使用](#使用) | [使用教學](#使用教學) |
| [Configuration](#configuration) | [配置](#配置) | [設定](#設定) |
| [Testing](#testing) | [测试](#测试) | [測試](#測試) |
| [License](#license) | [许可证](#许可证) | [授權條款](#授權條款) |

## Overview

- Cross-platform capture and window detection for Windows and macOS.
- RapidOCR with automatic fallback to EasyOCR or Tesseract.
- Card and card-effect parsing, including unknown and generated cards.
- Lethal calculation, favorable trading, defensive choices, and intelligent card sequencing.
- Automatic Mulligan, requeue, turn execution, and match-state handling.
- Recommended Hearthstone mode: **16:9 windowed mode**, such as `1280x720` or `1920x1080`.

## 项目简介

- 支持 Windows 和 macOS 的跨平台截图与窗口定位。
- RapidOCR 默认离线识别，并可回退到 EasyOCR 或 Tesseract。
- 支持卡牌识别、效果解析，以及衍生牌和未知卡牌的模糊匹配。
- 包含斩杀计算、优劣交换、保命选择和出牌顺序优化。
- 支持起手调度、自动重排、回合操作与结算状态处理。
- 建议使用 **16:9 窗口模式**，例如 `1280x720` 或 `1920x1080`。

## 專案簡介

- 支援 Windows 與 macOS 的跨平台截圖與視窗定位。
- 預設使用離線 RapidOCR，並可自動回退至 EasyOCR 或 Tesseract。
- 支援卡牌與效果識別，以及衍生牌和未知卡牌的模糊比對。
- 包含斬殺計算、優劣交換、保命判斷與出牌順序最佳化。
- 支援起手換牌、自動重排、回合操作與結算畫面處理。
- 建議使用 **16:9 視窗模式**，例如 `1280x720` 或 `1920x1080`。

## Installation

### macOS

```bash
git clone https://github.com/carrot2333/Onyx.git
cd Onyx
chmod +x scripts/setup_mac.sh
./scripts/setup_mac.sh
```

Enable **Screen Recording** and **Accessibility** for your terminal or Python in macOS Privacy & Security settings.

### Windows

```bat
git clone https://github.com/carrot2333/Onyx.git
cd Onyx
scripts\setup_windows.bat
```

## 安装

```bash
git clone https://github.com/carrot2333/Onyx.git
cd Onyx
chmod +x scripts/setup_mac.sh
./scripts/setup_mac.sh
```

在 macOS 的「隐私与安全性」中，为终端或 Python 开启屏幕录制和辅助使用权限。

Windows 可运行：

```bat
scripts\setup_windows.bat
```

## 安裝

```bash
git clone https://github.com/carrot2333/Onyx.git
cd Onyx
chmod +x scripts/setup_mac.sh
./scripts/setup_mac.sh
```

在 macOS「隱私權與安全性」中，為終端機或 Python 開啟螢幕錄製與輔助使用權限。

Windows 可執行：

```bat
scripts\setup_windows.bat
```

## Usage

1. Start Hearthstone and place the Shadow Priest deck in Slot #1.
2. Activate the environment:
   - macOS: `source .venv/bin/activate`
   - Windows: `.venv\Scripts\activate.bat`
3. Decode the deck: `onyx deck`
4. Create a calibration overlay: `onyx calibrate -o debug_captures/calibration.png`
5. Dry run: `onyx run --dry-run -v`
6. Run: `onyx run`

Useful options: `onyx run --max-games 10`, `onyx run --no-requeue`, and `onyx -c config/local_config.yaml run`.

Stop with `Ctrl+C` or move the mouse rapidly to the top-left corner for PyAutoGUI's fail-safe.

## 使用

1. 打开炉石传说，并将暗影牧套牌放在第 1 个卡组位置。
2. 激活虚拟环境：
   - macOS：`source .venv/bin/activate`
   - Windows：`.venv\Scripts\activate.bat`
3. 解码套牌：`onyx deck`
4. 创建校准图：`onyx calibrate -o debug_captures/calibration.png`
5. 试运行：`onyx run --dry-run -v`
6. 正式运行：`onyx run`

常用选项：`onyx run --max-games 10`、`onyx run --no-requeue` 和 `onyx -c config/local_config.yaml run`。

按 `Ctrl+C` 可停止；也可快速将鼠标移到屏幕左上角触发 PyAutoGUI 故障保护。

## 使用教學

1. 開啟《爐石戰記》，並將暗影牧套牌放在第 1 個卡組位置。
2. 啟動虛擬環境：
   - macOS：`source .venv/bin/activate`
   - Windows：`.venv\Scripts\activate.bat`
3. 解碼套牌：`onyx deck`
4. 建立校準疊圖：`onyx calibrate -o debug_captures/calibration.png`
5. 試跑：`onyx run --dry-run -v`
6. 正式執行：`onyx run`

常用選項：`onyx run --max-games 10`、`onyx run --no-requeue` 與 `onyx -c config/local_config.yaml run`。

按 `Ctrl+C` 可停止；也可快速將滑鼠移到螢幕左上角觸發 PyAutoGUI Fail-Safe。

## Configuration

Key settings are in `config/default_config.yaml`:

- `deck.slot_index`: deck position; default `1`.
- `ocr.backend`: `auto`, `rapidocr`, `easyocr`, `tesseract`, or `none`.
- `control.location_activation_mode`: `drag` or `click_then_click`.
- `strategy.low_hp_defensive_threshold`: low-health defensive threshold.
- `strategy.enemy_low_hp_race_threshold`: enemy-health race threshold.
- `loop.auto_requeue`: automatically requeue after a match.

## 配置

主要配置位于 `config/default_config.yaml`：

- `deck.slot_index`：套牌位置，默认 `1`。
- `ocr.backend`：`auto`、`rapidocr`、`easyocr`、`tesseract` 或 `none`。
- `control.location_activation_mode`：`drag` 或 `click_then_click`。
- `strategy.low_hp_defensive_threshold`：低血量防守阈值。
- `strategy.enemy_low_hp_race_threshold`：敌方低血量抢血阈值。
- `loop.auto_requeue`：对局结束后自动重排。

## 設定

主要設定位於 `config/default_config.yaml`：

- `deck.slot_index`：套牌位置，預設 `1`。
- `ocr.backend`：`auto`、`rapidocr`、`easyocr`、`tesseract` 或 `none`。
- `control.location_activation_mode`：`drag` 或 `click_then_click`。
- `strategy.low_hp_defensive_threshold`：低血量防守門檻。
- `strategy.enemy_low_hp_race_threshold`：敵方低血量搶血門檻。
- `loop.auto_requeue`：對局結束後自動重排。

## Supported Deck / 支持的套牌 / 支援的套牌

Deck code:

```text
AAEBAa0GBNfOA6P3A7v3A4aDBQ2hBLq2A/TxA633A92kBYWOBsShBsSoBtXBBuTqBuH6B+T6B/yJCAAA
```

View the decoded card list with:

```bash
onyx deck
```

## Testing

```bash
pytest -v
```

## 测试

```bash
pytest -v
```

## 測試

```bash
pytest -v
```

## License

Onyx is licensed under the **GNU General Public License v3.0**. See [LICENSE](LICENSE).

## 许可证

Onyx 使用 **GNU 通用公共许可证第 3 版（GPL-3.0）**授权。详见 [LICENSE](LICENSE)。

## 授權條款

Onyx 採用 **GNU 通用公共授權條款第 3 版（GPL-3.0）**授權。詳見 [LICENSE](LICENSE)。
