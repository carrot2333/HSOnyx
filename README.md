<div align="center">

# HSOnyx

| English | 简体中文 | 繁體中文 |
|:---:|:---:|:---:|
| [English](#english) | [简体中文](#简体中文) | [繁體中文](#繁體中文) |

</div>

---

## English

# HSOnyx — Hearthstone Shadow Priest OCR Assistant

Cross-platform (**Windows & macOS**) Hearthstone **Shadow Priest** OCR identification and automatic play assistance tool.

> [!IMPORTANT]
> **1. Switch Hearthstone to Wild format!** This deck is a **Wild** Shadow Priest deck — Standard mode cannot queue it.
>
> **2. You MUST place your Shadow Priest deck in the 1st deck slot (the top-left first position on the deck selection screen)!**
>
> After each match (victory / defeat), HSOnyx will automatically close the result screen, return to the deck selection screen, and **always select the 1st deck slot (Slot #1) and click Play to start the next match**.

> [!WARNING]
> Automating game actions may violate Blizzard's Hearthstone Terms of Service and may carry an account suspension risk. This project is for computer vision (OCR), automation testing, and game AI decision research and communication only. Use it at your own risk.

---

## Core Features

- **Windows & macOS support**: Uses `mss` for cross-platform screenshots, `Quartz` / `pygetwindow` for window positioning (supports Windows high DPI and macOS coordinate mapping), and normalized proportional coordinates for 16:9 / 16:10 screens.
- **Multilingual OCR card and effect recognition**: Built-in `RapidOCR` (default, offline, lightweight, supports Traditional Chinese, Simplified Chinese, and English), with automatic fallback to `EasyOCR` / `Tesseract`; built-in fuzzy matching and a dynamic OCR effect parser (`effect_parser.py`) that can parse damage, buffs, card draw, spell damage, locations, and other effects even for generated or unknown cards.
- **Intelligent location operation (Cathedral of Atonement)**:
  - If you have no friendly minions on the board, the bot plays a minion before activating the location to avoid wasting the activation.
  - An activated location is **dragged onto the best friendly minion face** (preferring a minion that can attack this turn to deal +2 damage or secure lethal, or protecting core aura minions such as `Voidtouched Attendant`, `Papercraft Angel`, and `Ethereal Oracle` from crossing their damage threshold).
  - Supports `drag` (drag directly, default) and `click_then_click` (click the location, then click the target minion).
- **Shadow Priest AI that does not blindly face or clear the board**:
  - **Precise lethal calculation**: Integrates `Voidtouched Attendant` (both heroes take 1 additional damage), `Ethereal Oracle` (spell damage +1), `Shadowcloth Needle` (all Shadow spells deal 1 damage), `Mind Sear` (killing a minion deals 3 additional face damage), location +2 attack, Shadowform Hero Power, and enemy Taunt calculations.
  - **Board trade vs. face pressure evaluation**: Prioritizes dealing with Taunts and high-threat minions, avoids inefficient favorable-kill trades, favors clearing to preserve health when your health is low, and aggressively races face damage when the opponent enters lethal range.
  - **Chain play sequencing**:
    1. Equip `Shadowcloth Needle` before casting Shadow spells.
    2. Play `Voidtouched Attendant` before damage spells, Hero Powers, or attacks.
    3. Play `Papercraft Angel` before using the 0-cost Hero Power.
    4. Deal damage to the enemy hero before playing `Frenzied Felwing` (cost reduction) and `Twilight Deceptor` (draw a Shadow spell).
    5. Prefer casting `Mind Sear` on a minion it can kill to trigger the additional 3 face damage.
    6. Follow `Elder Word: Foresight` / `Elder Word: Flay` with a Shadow spell to trigger repeated effects.
    7. Safe self-damage protection: does not use `Acupuncture`, `Shadowbomber`, or `Raise Dead` in ways that kill itself.
    8. Supports `Dark Deacon` choice options (`CHOOSE_ONE`) and `Snake Oil` for spell-damage finishing or face damage.
- **Fully automatic next-match loop**: Main menu → deck selection (**1st deck slot**) → matchmaking → Mulligan → automatic cards and attacks → end turn → result screen closes automatically and the 1st deck is selected again for the next match.

---

## Supported Deck (Shadow Priest)

Deck Code:

```text
AAEBAa0GBNfOA6P3A7v3A4aDBQ2hBLq2A/TxA633A92kBYWOBsShBsSoBtXBBuTqBuH6B+T6B/yJCAAA
```

| Count | Cost | Type | English Name | Core Synergy / Strategy |
|---:|---:|---|---|---|
| 1x | 0 | Spell (Shadow) | Raise Dead | Recovers a resource after a friendly minion dies if health is safe |
| 2x | 1 | Spell (Shadow) | Acupuncture | Combines with Voidtouched Attendant / Shadowcloth Needle for high damage and suicide prevention |
| 2x | 1 | Spell (Shadow) | Elder Word: Flay | Copies the next Shadow spell to deal 3 damage to a random enemy |
| 2x | 1 | Spell (Shadow) | Mind Sear | Prioritize killing minions to trigger 3 additional face damage |
| 2x | 1 | Minion | Miracle Salesman | Strong 1-cost card; Deathrattle gives Snake Oil, which can combine with Ethereal Oracle spell damage |
| 2x | 1 | Minion | Shadowbomber | 1-cost face damage and cost-reduction / draw trigger |
| 2x | 2 | Spell (Shadow) | Mind Blast | Efficient lethal direct damage |
| 2x | 2 | Minion | Papercraft Angel | Enables the 0-cost Hero Power and should be played first |
| 2x | 1 | Weapon | Shadowcloth Needle | Equip before Shadow spells to deal 1 damage everywhere |
| 1x | 2 | Minion | Twilight Deceptor | After the hero takes damage this turn, play it to draw a Shadow spell |
| 2x | 2 | Minion | Voidtouched Attendant | Play first to amplify all later damage dealt to heroes |
| 1x | 3 | Location | Cathedral of Atonement | **Automatically drags onto the best friendly minion** for +2/+1 and card draw |
| 2x | 3 | Minion | Dark Deacon | Choose a C'Thun option after casting a Shadow spell |
| 2x | 3 | Spell (Shadow) | Elder Word: Foresight | Draw cards, reduce their cost by 2, and copy the next Shadow spell |
| 2x | 4 | Minion | Ethereal Oracle | Spell damage +1; combines with low-cost spells to trigger Spellburst and draw 2 |
| 2x | 4 | Minion | Frenzied Felwing | Dealing hero damage reduces this card's cost and enables free board development |
| 1x | 5 | Minion | Darkbishop Benedictus | Enter Shadowform at the start; must be mulliganed away |

> View the full decoded deck list with: `hsonyx deck`

---

## Installation

### 1. macOS

```bash
git clone https://github.com/carrot2333/HSOnyx.git
cd HSOnyx
chmod +x scripts/setup_mac.sh
./scripts/setup_mac.sh
```

> **Required macOS permissions**:
> Go to **System Settings → Privacy & Security**:
> - **Screen Recording**: Enable it for your terminal (Terminal / iTerm / VS Code) or Python.
> - **Accessibility**: Enable it for your terminal or Python, otherwise the bot cannot move or drag the mouse.

### 2. Windows

```bat
git clone https://github.com/carrot2333/HSOnyx.git
cd HSOnyx
scripts\setup_windows.bat
```

Set Hearthstone to **16:9 windowed mode** (for example `1280×720` or `1920×1080`) and avoid having the taskbar cover the game window.

---

## Usage

1. Open Hearthstone, **switch the play mode to Wild format**, and **confirm that your Shadow Priest deck is in the 1st deck slot (the top-left first position)**.
2. Activate the virtual environment:
   - macOS: `source .venv/bin/activate`
   - Windows: `.venv\Scripts\activate.bat`
3. Verify deck decoding:
   ```bash
   hsonyx deck
   ```

4. Generate a calibration overlay (for first-time use, verify that the ROI boxes align with the buttons, hand, and mana):
   ```bash
   hsonyx calibrate -o debug_captures/calibration.png
   ```

5. **Dry-run mode (does not move the mouse)**:
   ```bash
   hsonyx -v run --dry-run
   ```

6. **Run automatically**:
   ```bash
   hsonyx run
   ```

   - Limit the number of matches: `hsonyx run --max-games 10`
   - Disable automatic requeue: `hsonyx run --no-requeue`
   - Use a custom config file: `hsonyx -c config/local_config.yaml run`

### Emergency Stop

- Press `Ctrl + C` in the terminal.
- Or quickly move the mouse to the **top-left corner** of the screen to trigger PyAutoGUI Fail-Safe and stop immediately.

---

## Configuration (`config/default_config.yaml`)

- `deck.slot_index`: Default `1` (corresponds to the top-left 1st deck slot; do not change it and ensure Shadow Priest is first).
- `ocr.backend`: `auto` | `rapidocr` | `easyocr` | `tesseract` | `none`.
- `control.location_activation_mode`: `drag` (default, drag the location directly onto a friendly minion) or `click_then_click` (click the location first, then click a friendly minion).
- `strategy.low_hp_defensive_threshold`: When health is below this threshold, favor clearing the board and survival.
- `strategy.enemy_low_hp_race_threshold`: When enemy health is below this threshold, favor face damage and race pressure.
- `loop.auto_requeue`: Default `true`; after a match ends, automatically select the 1st deck slot and requeue.

---

## Testing

```bash
pytest -v
```

## License

GNU General Public License v3.0

---

## 简体中文

# HSOnyx — 炉石传说暗影牧 OCR 助手

跨平台（**Windows & macOS**）的《炉石传说》**暗影牧（Shadow Priest）** OCR识别与自动对战辅助工具。

> [!IMPORTANT]
> **1. 请务必将对战模式切换为「狂野模式（Wild）」！** 本卡组为狂野暗影牧，标准模式无法使用。
>
> **2. 务必将暗影牧（Shadow Priest）套牌放在第 1 个卡组位置（选牌界面左上角第一位）！**
>
> 每局游戏结束（胜利 / 战败）后，HSOnyx 会自动关闭结算画面、返回选牌界面，并**固定选择第 1 个卡组（Slot #1）并点击「开始」进行下一局**。

> [!WARNING]
> 自动化操作游戏可能违反暴雪《炉石传说》服务条款，并有账号停权风险。本项目仅供计算机视觉（OCR）、自动化测试与游戏 AI 决策研究交流使用，请自行承担使用风险。

---

## 核心功能

- **支持 Windows & macOS**：使用 `mss` 跨平台截图、`Quartz` / `pygetwindow` 窗口定位（支持 Windows 高 DPI 与 macOS 坐标映射），并采用比例归一化坐标适配 16:9 / 16:10 屏幕。
- **多语言 OCR 卡牌与效果识别**：内置 `RapidOCR`（默认、离线、轻量，支持繁简中文与英文），可自动回退至 `EasyOCR` / `Tesseract`；内置模糊匹配与动态 OCR 效果解析器（`effect_parser.py`），即使遇到衍生牌或未知卡牌也能解析伤害、增益、抽牌、法术伤害、地点等效果。
- **智慧地点击发（Cathedral of Atonement / 赎罪大教堂）**：
  - 场上没有己方随从时会先下怪再触发地点，避免空放浪费。
  - 会将已开启的地点**拖曳到最适合的己方随从脸上**（优先选择当回合可攻击随从以打出 +2 伤害或斩杀，或保护 `Voidtouched Attendant` / `Papercraft Angel` / `Ethereal Oracle` 等核心光环随从脱离解牌血线）。
  - 支持 `drag`（默认直接拖曳）与 `click_then_click`（点击地点再点目标随从）两种操作模式。
- **不盲目打脸、不盲目解场的暗影牧 AI**：
  - **精准斩杀计算**：整合 `Voidtouched Attendant`（双方英雄多受 1 点伤害）、`Ethereal Oracle`（法术伤害 +1）、`Shadowcloth Needle`（暗影法术全场打 1）、`Mind Sear`击杀追加 3 点打脸、地点 +2 攻击、暗影形态英雄技能以及敌方嘲讽计算。
  - **优势交换与抢血评估**：优先处理嘲讽与高威胁随从，避免低收益自杀交换；自身血线偏低时偏向解场保命，对手血线进入斩杀射程时积极抢血。
  - **连锁出牌顺序优化**：
    1. 先装上 `Shadowcloth Needle` 再放暗影法术。
    2. 先下 `Voidtouched Attendant` 再打伤害法术 / 英雄技能 / 攻击。
    3. 先下 `Papercraft Angel` 再使用 0 费英雄技能。
    4. 先对敌方英雄造成伤害，再打 `Frenzied Felwing`（减费）与 `Twilight Deceptor`（抽暗影法术）。
    5. 优先对可击杀的随从施放 `Mind Sear`，触发额外 3 点打脸伤害。
    6. `Elder Word: Foresight` / `Elder Word: Flay` 后接暗影法术触发重复效果。
    7. 安全自伤保护：不会用 `Acupuncture` / `Shadowbomber` / `Raise Dead` 把自己打死。
    8. 支持 `Dark Deacon` 选择选项（`CHOOSE_ONE`）与 `Snake Oil` 配合法术伤害补刀或打脸。
- **全自动循环下一局**：主菜单 → 选牌（**第 1 个卡组位置**）→ 配对 → 起手换牌（Mulligan）→ 自动出牌与攻击 → 结束回合 → 结算画面自动关闭并重新选择第 1 个卡组开始下一局。

---

## 支持卡组（暗影牧）

卡组代码（Deck Code）：

```text
AAEBAa0GBNfOA6P3A7v3A4aDBQ2hBLq2A/TxA633A92kBYWOBsShBsSoBtXBBuTqBuH6B+T6B/yJCAAA
```

| 数量 | 费用 | 类型 | 英文名称 | 简体中文 | 核心联动 / 策略 |
|---:|---:|---|---|---|---|
| 1x | 0 | 法术（暗影） | Raise Dead | 复活死者 | 友方随从阵亡后且血线安全时回手补资源 |
| 2x | 1 | 法术（暗影） | Acupuncture | 针灸 | 搭配虚触侍从 / 影布针打高额伤害（防自杀） |
| 2x | 1 | 法术（暗影） | Elder Word: Flay | 古神真言：鞭挞 | 下一个暗影法术重复对随机敌人造成 3 点伤害 |
| 2x | 1 | 法术（暗影） | Mind Sear | 心灵灼烧 | 优先打能击杀的随从以触发额外 3 点打脸伤害 |
| 2x | 1 | 随从 | Miracle Salesman | 奇迹推销员 | 优质 1 费随从，死亡获得蛇油（可配神谕者法术伤害） |
| 2x | 1 | 随从 | Shadowbomber | 暗影轰炸者 | 1 费抢血，并配合减费 / 抽牌触发条件 |
| 2x | 2 | 法术（暗影） | Mind Blast | 心灵震爆 | 高效率斩杀直伤 |
| 2x | 2 | 随从 | Papercraft Angel | 纸艺天使 | 英雄技能降为 0 费，应优先施放 |
| 2x | 1 | 武器 | Shadowcloth Needle | 影布针 | 优先在暗影法术前装备，触发全场打 1 |
| 1x | 2 | 随从 | Twilight Deceptor | 暮光欺诈者 | 英雄本回合受伤后打出，抽取暗影法术 |
| 2x | 2 | 随从 | Voidtouched Attendant | 虚触侍从 | 优先打出，以放大后续所有对英雄造成的伤害 |
| 1x | 3 | 地点 | Cathedral of Atonement | 赎罪大教堂 | **自动拖曳到最佳己方随从**，获得 +2/+1 并抽牌 |
| 2x | 3 | 随从 | Dark Deacon | 黑暗执事 | 施放暗影法术后触发克苏恩选项选择 |
| 2x | 3 | 法术（暗影） | Elder Word: Foresight | 古神真言：预视 | 抽牌并使费用降低 2，下个暗影法术重复触发 |
| 2x | 4 | 随从 | Ethereal Oracle | 虚灵神谕者 | 法术伤害 +1，搭配低费法术触发法术迸发并抽 2 张 |
| 2x | 4 | 随从 | Frenzied Felwing | 狂乱魔翼 | 对敌方英雄造成伤害后减费，并能免费铺场 |
| 1x | 5 | 随从 | Darkbishop Benedictus | 黑暗主教本尼迪塔斯 | 开局进入暗影形态（起手必换走） |

> 查看程序解码后的完整卡组清单可执行：`hsonyx deck`

---

## 安装方式

### 1. macOS

```bash
git clone https://github.com/carrot2333/HSOnyx.git
cd HSOnyx
chmod +x scripts/setup_mac.sh
./scripts/setup_mac.sh
```

> **macOS 权限设置（必做）**：
> 前往「系统设置 → 隐私与安全性」：
> - **屏幕录制（Screen Recording）**：勾选你的终端（Terminal / iTerm / VS Code）或 Python。
> - **辅助使用（Accessibility）**：勾选你的终端或 Python，否则无法自动移动或拖曳鼠标。

### 2. Windows

```bat
git clone https://github.com/carrot2333/HSOnyx.git
cd HSOnyx
scripts\setup_windows.bat
```

建议将《炉石传说》设为 **16:9 窗口模式**（例如 `1280×720` 或 `1920×1080`），避免被任务栏遮挡。

---

## 使用教程

1. 打开《炉石传说》，**切换为「狂野模式（Wild）」**，并**确认你的暗影牧（Shadow Priest）套牌位于第 1 个卡组位置（左上角第一位）**！
2. 启动虚拟环境：
   - macOS: `source .venv/bin/activate`
   - Windows: `.venv\Scripts\activate.bat`
3. 验证套牌解码：
   ```bash
   hsonyx deck
   ```

4. 生成校准叠图（建议第一次使用时先检查 ROI 框是否对准按钮、手牌与法力）：
   ```bash
   hsonyx calibrate -o debug_captures/calibration.png
   ```

5. **试运行模式（Dry Run，不实际移动鼠标）**：
   ```bash
   hsonyx -v run --dry-run
   ```

6. **正式自动执行**：
   ```bash
   hsonyx run
   ```

   - 限制游玩局数：`hsonyx run --max-games 10`
   - 关闭自动重排下一局：`hsonyx run --no-requeue`
   - 使用自定义配置文件：`hsonyx -c config/local_config.yaml run`

### 紧急停止

- 在终端按 `Ctrl + C`
- 或将鼠标**快速甩到屏幕左上角**触发 PyAutoGUI Fail-Safe 立即中止。

---

## 配置文件说明 (`config/default_config.yaml`)

- `deck.slot_index`: 默认 `1`（对应左上角第 1 个卡组位置，**请勿随意修改，并确保暗影牧放在第一位**）。
- `ocr.backend`: `auto` | `rapidocr` | `easyocr` | `tesseract` | `none`。
- `control.location_activation_mode`: `drag`（默认，直接将地点拖曳到己方随从）或 `click_then_click`（先点击地点，再点击随从）。
- `strategy.low_hp_defensive_threshold`: 自身血量低于此阈值时偏向控场解怪。
- `strategy.enemy_low_hp_race_threshold`: 敌方血量低于此阈值时偏向抢血压制。
- `loop.auto_requeue`: 默认 `true`，对局结束后自动选择第 1 个卡组重排。

---

## 测试

```bash
pytest -v
```

## License

GNU General Public License v3.0

---

## 繁體中文

# HSOnyx — Hearthstone Shadow Priest OCR Assistant

跨平台（**Windows & macOS**）的《爐石戰記》**暗影牧（Shadow Priest）** OCR 識別與自動對戰輔助工具。

> [!IMPORTANT]
> **1. 請務必將對戰模式切換為「狂野模式（Wild）」！** 本卡組為狂野暗影牧，標準模式無法使用。
>
> **2. 務必將暗影牧（Shadow Priest）卡組放在第 1 個卡組位置（選牌介面左上角第一位）！**
>
> 每局遊戲結束（勝利 / 戰敗）後，HSOnyx 會自動關閉結算畫面、返回選牌介面，並**固定選擇第 1 個卡組（Slot #1）點擊「開始」進行下一局**。

> [!WARNING]
> 自動化操作遊戲可能違反暴雪《爐石戰記》服務條款並有帳號停權風險。本專案僅供電腦視覺（OCR）、自動化測試與遊戲 AI 決策研究交流使用，請自行承擔使用風險。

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
| 2x | 1 | Weapon | Shadowcloth Needle | 影布針 | 優先於暗影法術裝備，觸發全場打 1 |
| 1x | 2 | Minion | Twilight Deceptor | 暮光欺詐者 | 英雄本回合受傷後打出，抽暗影法術 |
| 2x | 2 | Minion | Voidtouched Attendant | 虛觸侍從 | 優先打出以放大後續所有對英雄傷害 |
| 1x | 3 | Location | Cathedral of Atonement | 贖罪大教堂 | **自動拖曳至最佳己方隨從** +2/+1 並抽牌 |
| 2x | 3 | Minion | Dark Deacon | 黑暗執事 | 施放暗影法術後觸發 C'Thun 選項選擇 |
| 2x | 3 | Spell (Shadow) | Elder Word: Foresight | 古神真言：預視 | 抽牌減 2 費，下個暗影法術重複 |
| 2x | 4 | Minion | Ethereal Oracle | 虛靈神諭者 | 法傷 +1，搭配低費法術觸發法術迸發抽 2 |
| 2x | 4 | Minion | Frenzied Felwing | 狂亂魔翼 | 對敵方英雄造成傷害減費後免費鋪場 |
| 1x | 5 | Minion | Darkbishop Benedictus | 黑暗主教本尼迪塔斯 | 開局進入暗影形態（起手必換走） |

> 查看程式解碼後的完整卡組清單可執行：`hsonyx deck`

---

## 安裝方式

### 1. macOS

```bash
git clone https://github.com/carrot2333/HSOnyx.git
cd HSOnyx
chmod +x scripts/setup_mac.sh
./scripts/setup_mac.sh
```

> **macOS 權限設定（必做）**：
> 前往「系統設定 → 隱私權與安全性」：
> - **螢幕錄製（Screen Recording）**：勾選你的終端機（Terminal / iTerm / VS Code）或 Python。
> - **輔助使用（Accessibility）**：勾選你的終端機或 Python，否則無法自動移動與拖曳滑鼠。

### 2. Windows

```bat
git clone https://github.com/carrot2333/HSOnyx.git
cd HSOnyx
scripts\setup_windows.bat
```

建議將《爐石戰記》設為 **16:9 視窗模式**（例如 `1280×720` 或 `1920×1080`），避免被工作列遮擋。

---

## 使用教學

1. 打開《爐石戰記》，**切換為「狂野模式（Wild）」**，並**確認你的暗影牧（Shadow Priest）位於第 1 個卡組位置（左上角第一位）**！
2. 啟動虛擬環境：
   - macOS: `source .venv/bin/activate`
   - Windows: `.venv\Scripts\activate.bat`
3. 驗證卡組解碼：
   ```bash
   hsonyx deck
   ```

4. 產生校準疊圖（建議第一次使用先檢查 ROI 框是否對準按鈕、手牌與法力）：
   ```bash
   hsonyx calibrate -o debug_captures/calibration.png
   ```

5. **試跑模式（Dry Run，不實際移動滑鼠）**：
   ```bash
   hsonyx -v run --dry-run
   ```

6. **正式自動執行**：
   ```bash
   hsonyx run
   ```

   - 限制遊玩局數：`hsonyx run --max-games 10`
   - 關閉自動重排下一局：`hsonyx run --no-requeue`
   - 使用自訂設定檔：`hsonyx -c config/local_config.yaml run`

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
