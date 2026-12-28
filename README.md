<div align="center">

# Onyx

| English | 简体中文 | 繁體中文 |
|:---:|:---:|:---:|
| [English](#english) | [简体中文](#简体中文) | [繁體中文](#繁體中文) |

</div>

---

## English

Onyx is a cross-platform **Windows and macOS** OCR and automation assistant for **Hearthstone Shadow Priest**.

> [!IMPORTANT]
> You MUST place your Shadow Priest deck in **Deck Slot #1**, the first deck at the top-left of the deck-selection screen.

> [!WARNING]
> Automating gameplay may violate Blizzard's Hearthstone Terms of Service and may carry an account-suspension risk. This project is for computer vision, automation testing, and game-AI research only. Use it at your own risk.

---

## Features

- **Windows and macOS support**: Uses `mss` for cross-platform captures, `Quartz` or `pygetwindow` for window positioning, and normalized coordinates for 16:9 and 16:10 screens.
- **Multilingual OCR**: Uses `RapidOCR` by default and can fall back to `EasyOCR` or `Tesseract`.
- **Card and effect parsing**: Includes fuzzy matching and dynamic parsing for damage, buffs, card draw, spell damage, locations, and unknown or generated cards.
- **Shadow Priest strategy**: Supports lethal calculations, favorable trades, defensive decisions, card sequencing, and automatic turn actions.
- **Full match loop**: Main menu, deck selection, matchmaking, Mulligan, play, turn ending, result handling, and automatic requeue.

---

## Supported Deck

Deck code:

```text
AAEBAa0GBNfOA6P3A7v3A4aDBQ2hBLq2A/TxA633A92kBYWOBsShBsSoBtXBBuTqBuH6B+T6B/yJCAAA
```

Run `onyx deck` to view the decoded card list.

---

## Installation

### 1. macOS

```bash
git clone https://github.com/carrot2333/Onyx.git
cd Onyx
chmod +x scripts/setup_mac.sh
./scripts/setup_mac.sh
```

On macOS, enable **Screen Recording** and **Accessibility** for your terminal or Python in **System Settings → Privacy & Security**.

### 2. Windows

```bat
git clone https://github.com/carrot2333/Onyx.git
cd Onyx
scripts\setup_windows.bat
```

Set Hearthstone to **16:9 windowed mode**, such as `1280×720` or `1920×1080`, and avoid having the taskbar cover the game window.

---

## Usage

1. Open Hearthstone and confirm that your Shadow Priest deck is in **Deck Slot #1**.
2. Activate the virtual environment:
   - macOS: `source .venv/bin/activate`
   - Windows: `.venv\Scripts\activate.bat`
3. Verify deck decoding:
   ```bash
   onyx deck
   ```
4. Generate a calibration overlay:
   ```bash
   onyx calibrate -o debug_captures/calibration.png
   ```
5. Use dry-run mode without moving the mouse:
   ```bash
   onyx run --dry-run -v
   ```
6. Run Onyx:
   ```bash
   onyx run
   ```
   - Limit matches: `onyx run --max-games 10`
   - Disable automatic requeue: `onyx run --no-requeue`
   - Use a custom configuration: `onyx -c config/local_config.yaml run`

### Emergency Stop

- Press `Ctrl + C` in the terminal.
- Quickly move the mouse to the top-left corner to trigger PyAutoGUI's fail-safe.

---

## Configuration (`config/default_config.yaml`)

- `deck.slot_index`: Default `1`, corresponding to the first deck at the top-left.
- `ocr.backend`: `auto` | `rapidocr` | `easyocr` | `tesseract` | `none`.
- `control.location_activation_mode`: `drag` or `click_then_click`.
- `strategy.low_hp_defensive_threshold`: Lower this threshold to favor defensive play.
- `strategy.enemy_low_hp_race_threshold`: Lower this threshold to favor race and face damage.
- `loop.auto_requeue`: Default `true`; automatically requeues after a match.

---

## Testing

```bash
pytest -v
```

## License

GNU General Public License v3.0

---

## 简体中文

Onyx 是一款跨平台（**Windows & macOS**）的《炉石传说》**暗影牧** OCR识别与自动对战辅助工具。

> [!IMPORTANT]
> 请务必将暗影牧套牌放在第 **1** 个卡组位置（选牌界面左上角第一位）。

> [!WARNING]
> 自动化操作游戏可能违反暴雪《炉石传说》服务条款，并可能导致账号停权。本项目仅供计算机视觉（OCR）、自动化测试与游戏 AI 决策研究交流使用，请自行承担使用风险。

---

## 核心功能

- **支持 Windows & macOS**：使用 `mss` 跨平台截图、`Quartz` / `pygetwindow` 定位窗口，并使用比例归一化坐标适配 16:9 / 16:10 屏幕。
- **多语言 OCR 卡牌与效果识别**：内置 `RapidOCR`（默认离线识别），可回退到 `EasyOCR` / `Tesseract`；支持模糊匹配和动态效果解析。
- **智慧地点击发**：支持直接拖拽或点击地点再点击目标随从，并优先选择合适的友方随从。
- **暗影牧决策策略**：整合斩杀计算、交换评估、保命选择与连锁出牌顺序优化。
- **全自动下一局**：主菜单 → 选牌 → 配对 → 起手换牌 → 出牌与攻击 → 结算 → 自动重排下一局。

---

## 支持的套牌

套牌代码：

```text
AAEBAa0GBNfOA6P3A7v3A4aDBQ2hBLq2A/TxA633A92kBYWOBsShBsSoBtXBBuTqBuH6B+T6B/yJCAAA
```

执行 `onyx deck` 可查看程序解码后的完整套牌清单。

---

## 安装方式

### 1. macOS

```bash
git clone https://github.com/carrot2333/Onyx.git
cd Onyx
chmod +x scripts/setup_mac.sh
./scripts/setup_mac.sh
```

请前往「系统设置 → 隐私与安全性」，为终端、iTerm、VS Code 或 Python 启用**屏幕录制**和**辅助使用**权限。

### 2. Windows

```bat
git clone https://github.com/carrot2333/Onyx.git
cd Onyx
scripts\setup_windows.bat
```

建议将《炉石传说》设为 **16:9 窗口模式**（例如 `1280×720` 或 `1920×1080`），避免被任务栏遮挡。

---

## 使用教程

1. 打开《炉石传说》，确认暗影牧套牌位于第 **1** 个卡组位置（左上角第一位）。
2. 启动虚拟环境：
   - macOS：`source .venv/bin/activate`
   - Windows：`.venv\Scripts\activate.bat`
3. 验证套牌解码：
   ```bash
   onyx deck
   ```
4. 生成校准叠图：
   ```bash
   onyx calibrate -o debug_captures/calibration.png
   ```
5. **试运行模式（Dry Run，不实际移动鼠标）**：
   ```bash
   onyx run --dry-run -v
   ```
6. **正式自动执行**：
   ```bash
   onyx run
   ```
   - 限制对局局数：`onyx run --max-games 10`
   - 关闭自动重排：`onyx run --no-requeue`
   - 使用自定义配置：`onyx -c config/local_config.yaml run`

### 紧急停止

- 在终端按 `Ctrl + C`。
- 或将鼠标快速甩到屏幕左上角触发 PyAutoGUI Fail-Safe。

---

## 配置文件说明 (`config/default_config.yaml`)

- `deck.slot_index`: 默认 `1`（对应左上角第一个卡组位置）。
- `ocr.backend`: `auto` | `rapidocr` | `easyocr` | `tesseract` | `none`。
- `control.location_activation_mode`: `drag`（默认，拖拽地点到随从）或 `click_then_click`（先点击地点再点击随从）。
- `strategy.low_hp_defensive_threshold`: 自身血量低于此阈值时偏向解场保命。
- `strategy.enemy_low_hp_race_threshold`: 敌方血量低于此阈值时偏向抢血。
- `loop.auto_requeue`: 默认 `true`，对局结束后自动选择第一个卡组重排。

---

## 测试

```bash
pytest -v
```

## License

GNU General Public License v3.0

---

## 繁體中文

跨平台（**Windows & macOS**）的《爐石戰記》（Hearthstone）**暗影牧（Shadow Priest）** OCR 識別與自動對戰輔助工具。

> [!IMPORTANT]
> **務必將暗影牧（Shadow Priest）卡組放在第 1 個卡組位置（選牌介面左上角第一位）！**
>
> 每局遊戲結束（勝利 / 戰敗）後，Onyx 會自動關閉結算畫面、返回選牌介面，並**固定選擇第 1 個卡組（Slot #1）點擊「開始」進行下一局**。

> [!WARNING]
> 自動化操作遊戲可能違反 Blizzard（暴雪）《爐石戰記》服務條款並有帳號停權風險。本專案僅供電腦視覺（OCR）、自動化測試與遊戲 AI 決策研究交流使用，請自行承擔使用風險。

---

## 核心功能

- **支援 Windows & macOS**：使用 `mss` 跨平台截圖、`Quartz` / `pygetwindow` 視窗定位（支援 Windows 高 DPI 與 macOS 座標映射），並採用比例歸一化座標適配 16:9 / 16:10 螢幕。
- **多語言 OCR 卡牌與效果識別**：內建 `RapidOCR`（預設，離線、輕量、支援繁簡中文與英文），可自動回退至 `EasyOCR` / `Tesseract`；內建模糊匹配與動態 OCR 效果解析器（`effect_parser.py`），即使遇到衍生牌或未知卡牌也能解析傷害、增益、抽牌、法術傷害、地點等效果。
- **智慧地點操作（Cathedral of Atonement / 贖罪大教堂）**：
  - 場上沒有己方隨從時會先下怪再觸發地點，避免空放浪費。
  - 會將已開啟的地點**拖曳到最適合的己方隨從臉上**（優先選擇當回合可攻擊隨從以打出 +2 傷害或斬殺、或保護 `Voidtouched Attendant` / `Papercraft Angel` / `Ethereal Oracle` 等核心光環怪脫離解牌血線）。
  - 支援 `drag`（預設直接拖曳）與 `click_then_click`（點擊地點再點目標隨從）兩種操作模式。
- **不無腦打臉、不盲目解場的 Shadow Priest AI**：
  - **精準斬殺計算**：整合 `Voidtouched Attendant`（雙方英雄多受 1 點傷害）、`Ethereal Oracle`（法術傷害 +1）、`Shadowcloth Needle`（暗影法術全場打 1）、`Mind Sear` 擊殺追加 3 點打臉、地點 +2 攻擊、暗影形態英雄技能、以及敵方嘲諷計算。
  - **優勢交換 vs 搶血評估**：會優先處理嘲諷與高威脅隨從、避免低效益自殺交換，當自身血線偏低時偏向解場保命，當對手血線進入斬殺射程時積極搶血。
  - **連鎖出牌順序最佳化**：
    1. 先掛 `Shadowcloth Needle` 再放暗影法術。
    2. 先下 `Voidtouched Attendant` 再打傷害法術 / 英雄技能 / 攻擊。
    3. 先下 `Papercraft Angel` 再用 0 費英雄技能。
    4. 先造成英雄傷害再打 `Frenzied Felwing`（減費）與 `Twilight Deceptor`（抽暗影法術）。
    5. 優先對可擊殺的随從施放 `Mind Sear` 觸發額外 3 點打臉傷害。
    6. `Elder Word: Foresight` / `Elder Word: Flay` 後接暗影法術觸發重複效果。
    7. 安全自傷保護：不會用 `Acupuncture` / `Shadowbomber` / `Raise Dead` 把自己打死。
    8. 支援 `Dark Deacon` 選擇選項（`CHOOSE_ONE`）與 `Snake Oil` 配合法傷補刀或打臉。
- **全自動循環下一局**：主選單 → 選牌（**第 1 個卡組位置**）→ 配對 → 起手換牌（Mulligan）→ 自動出牌與攻擊 → 結束回合 → 結算畫面自動關閉並重新選擇第 1 個卡組開下一局。

---

## 支援卡組（Shadow Priest）

卡組代碼（Deck Code）：

```text
AAEBAa0GBNfOA6P3A7v3A4aDBQ2hBLq2A/TxA633A92kBYWOBsShBsSoBtXBBuTqBuH6B+T6B/yJCAAA
```

| 數量 | 費用 | 類型 | 英文名稱 | 繁體中文 | 核心連動 / 策略 |
|---:|---:|---|---|---|---|
| 1x | 0 | Spell (Shadow) | Raise Dead | 復活死者 | 友方隨從陣亡後且血線安全時回手補資源 |
| 2x | 1 | Spell (Shadow) | Acupuncture | 針灸 | 搭配虛觸侍從 / 影布針打高額傷害（防自殺） |
| 2x | 1 | Spell (Shadow) | Elder Word: Flay | 古神真言：鞭撻 | 下一個暗影法術重複打隨機敵人 3 |
| 2x | 1 | Spell (Shadow) | Mind Sear | 心靈灼燒 | 優先打能擊殺的怪以觸發額外 3 點打臉 |
| 2x | 1 | Minion | Miracle Salesman | 奇蹟推銷員 | 優質 1 費，死亡獲得蛇油（可配神諭者法傷） |
| 2x | 1 | Minion | Shadowbomber | 暗影轟炸者 | 1 費搶血與配合減費 / 抽牌觸發條件 |
| 2x | 2 | Spell (Shadow) | Mind Blast | 心靈震爆 | 高效率斬殺直傷 |
| 2x | 2 | Minion | Papercraft Angel | 紙藝天使 | 英雄技能 0 費，優先於技能施放 |
| 2x | 2 | Weapon | Shadowcloth Needle | 影布針 | 優先於暗影法術裝備，觸發全場打 1 |
| 1x | 2 | Minion | Twilight Deceptor | 暮光欺詐者 | 英雄本回合受傷後打出，抽暗影法術 |
| 2x | 2 | Minion | Voidtouched Attendant | 虛觸侍從 | 優先打出以放大後續所有對英雄傷害 |
| 1x | 3 | Location | Cathedral of Atonement | 贖罪大教堂 | **自動拖曳至最佳己方隨從** +2/+1 並抽牌 |
| 2x | 3 | Minion | Dark Deacon | 黑暗執事 | 施放暗影法術後觸發 C'Thun 選項選擇 |
| 2x | 3 | Spell (Shadow) | Elder Word: Foresight | 古神真言：預視 | 抽牌減 2 費，下個暗影法術重複 |
| 2x | 4 | Minion | Ethereal Oracle | 虛靈神諭者 | 法傷 +1，搭配低費法術觸發法術迸發抽 2 |
| 2x | 4 | Minion | Frenzied Felwing | 狂亂魔翼 | 對敵方英雄造成傷害減費後免費鋪場 |
| 1x | 5 | Minion | Darkbishop Benedictus | 黑暗主教本尼迪塔斯 | 開局進入暗影形態（起手必換走） |

> 查看程式解碼後的完整卡組清單可執行：`onyx deck`

---

## 安裝方式

### 1. macOS

```bash
git clone https://github.com/carrot2333/Onyx.git
cd Onyx
chmod +x scripts/setup_mac.sh
./scripts/setup_mac.sh
```

> **macOS 權限設定（必做）**：
> 前往「系統設定 → 隱私權與安全性」：
> - **螢幕錄製（Screen Recording）**：勾選你的終端機（Terminal / iTerm / VS Code）或 Python。
> - **輔助使用（Accessibility）**：勾選你的終端機或 Python，否則無法自動移動與拖曳滑鼠。

### 2. Windows

```bat
git clone https://github.com/carrot2333/Onyx.git
cd Onyx
scripts\setup_windows.bat
```

建議將《爐石戰記》設為 **16:9 視窗模式**（例如 `1280×720` 或 `1920×1080`），避免被工作列遮擋。

---

## 使用教學

1. 打開《爐石戰記》，**確認你的暗影牧（Shadow Priest）位於第 1 個卡組位置（左上角第一位）**！
2. 啟動虛擬環境：
   - macOS: `source .venv/bin/activate`
   - Windows: `.venv\Scripts\activate.bat`
3. 驗證卡組解碼：
   ```bash
   onyx deck
   ```
4. 產生校準疊圖（建議第一次使用先檢查 ROI 框是否對準按鈕、手牌與法力）：
   ```bash
   onyx calibrate -o debug_captures/calibration.png
   ```
5. **試跑模式（Dry Run，不實際移動滑鼠）**：
   ```bash
   onyx run --dry-run -v
   ```
6. **正式自動執行**：
   ```bash
   onyx run
   ```
   - 限制遊玩局數：`onyx run --max-games 10`
   - 關閉自動重排下一局：`onyx run --no-requeue`
   - 使用自訂設定檔：`onyx -c config/local_config.yaml run`

### 緊急停止

- 在終端機按 `Ctrl + C`
- 或將滑鼠**快速甩到螢幕左上角**觸發 PyAutoGUI Fail-Safe 立即中止。

---

## 設定檔說明 (`config/default_config.yaml`)

- `deck.slot_index`: 預設 `1`（對應左上角第 1 個卡組位置，**請勿隨意修改，並確保暗影牧放在第一位**）。
- `ocr.backend`: `auto` | `rapidocr` | `easyocr` | `tesseract` | `none`。
- `control.location_activation_mode`: `drag`（預設，將地點直接拖曳至己方隨從）或 `click_then_click`（先點地點再開箭頭點隨從）。
- `strategy.low_hp_defensive_threshold`: 自身血量低於此門檻時偏向控場解怪。
- `strategy.enemy_low_hp_race_threshold`: 敵方血量低於此門檻時偏向搶血壓制。
- `loop.auto_requeue`: 預設 `true`，對局結束後自動選擇第 1 個卡組重排。

---

## 測試

```bash
pytest -v
```

## License

GNU General Public License v3.0
