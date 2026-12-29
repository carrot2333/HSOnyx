# Changelog / 更新日誌

All notable changes to HsOnyx are documented in this file.
Format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

本專案所有重要變更皆記錄於此檔案。格式參考 [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)，版本號遵循 [Semantic Versioning](https://semver.org/spec/v2.0.0.html)。

## [0.3.2] - 2026-12-29

### Fixed / 已修復

- **Eliminated mulligan stall / 消除起手換牌久等**:
  - Mulligan blue-button check now runs **before** the 3 Game Over OCRs (1 OCR call instead of 5–10 on dimmed mulligan screens); `_is_mulligan_screen` short-circuits immediately when the Confirm button matches `確定/確認/Confirm`.
  - `_read_mulligan` now reads all 3–4 opening cards in **one horizontal strip OCR pass** (downscaled to max 900px), falling back to per-card OCR only for missed slots and dropping inverted cost-gem retry spam.
  - Settle re-read (`0.35s`) only triggers when *all* opening cards failed to decode instead of stalling whenever one ornate cost digit missed.
  - 起手換牌偵測移至結束畫面 OCR 之前、支援單次橫條 OCR 同時讀取全部起手牌，大幅縮短換牌等待時間。
- **Eliminated in-turn rope burn / 消除局內燒繩不出牌**:
  - `PhaseDetector` skips the expensive `CHOOSE_BANNER_ROI` OCR on normal turns (0 OCR calls for `PLAYER_TURN`!) and only runs it after playing `Dark Deacon`/unknown cards or on dimmed overlays (`frame_sat < 60`).
  - Widened warm gold/amber End Turn hue (`16` → `12`, `lime_ratio` `0.38` → `0.35`, text gate `0.15` → `0.10`) so warm/rope-lit End Turn buttons are never misclassified as `OPPONENT_TURN`.
  - `ScreenCapturer.grab()` caps captured frame width at `1520px` (cuts macOS Retina 2x / 4K OpenCV & HSV cost by 4x while keeping logical click coordinates unchanged).
  - `RapidOCREngine` disables unnecessary angle classification (`use_cls=False`); `read_number` caps upscale to ~180px.
  - Added full board-band pixel-diff caching, skipped phantom badge fallback OCRs when no digit or glow is present, downscaled `_preview_rect` diff mask to 640px, and added a 4.0s hover time budget in `_read_hand` so reading never stalls to the rope.
  - Added per-step timing logs (`read=...ms, mana=..., hand=..., board=...`) for instant live diagnostics.

## [0.3.1] - 2026-12-29

### Fixed / 已修復

- **End Turn cursor parking direction / 結束回合滑鼠方向修正**: moved `SAFE_PARK_POS` from the far left `(0.12, 0.50)` (which whipped the cursor across the entire board right after clicking End Turn and hovered the action-history sidebar) to the empty upper-right margin `(0.94, 0.30)` next to the End Turn button.
  將 `SAFE_PARK_POS` 由最左側 `(0.12, 0.50)` 移至右上角空白邊界 `(0.94, 0.30)`，避免點完結束回合後滑鼠瞬間甩向左側並觸發左側歷程欄懸停。
- **Play multiple cards per turn reliably / 加快連打多張牌速度**: added ordered per-turn hand caching (`notify_card_played` / `invalidate_hand_cache`) so shifting hand positions after playing card #1 no longer miss the cache and re-hover/re-OCR every remaining card; added pixel-diff caching for hero HP and board badges within a turn.
  新增同回合手牌順序快取與血量/場面像素差快取，打出第一張牌後手牌位移不再重新懸停與重複 OCR，可流暢連續打出第二、三張牌。
- **Startup, mulligan, drag & post-game speed / 全面縮短啟動、選牌、拖曳與結算耗時**:
  - `PhaseDetector` now skips `GAME_OVER` OCR on saturated player-turn and deck-select frames (1 OCR call on Deck Select, 0 game-over OCRs on Player Turn).
  - Lowered `pyautogui.PAUSE` (0.05→0.015s), click holds (0.20+0.20→0.05+0.06s), drag timing (keep press-and-hold pickup + slow first third, ~0.68s vs ~1.62s), deck-select click gap (0.35→0.15s), mulligan settle sleep (1.2→0.6s), and startup focus poll (2.0→1.0s).
  - Removed the redundant double 0.8s sleep during `DISMISS_GAME_OVER` (single 0.35s configurable delay + 0.25s post-click).

### Documentation / 文件

- Added a prominent **switch to Wild format (狂野模式)** notice in English, Simplified Chinese, and Traditional Chinese in `README.md` (and startup logs).
  於 `README.md` 三語說明與啟動日誌中加入務必切換至**狂野模式（Wild）**的醒目提示。

## [0.3.0] - 2026-12-29

### Fixed / 已修復

- **Phase detection on the live client / 實機階段偵測**: measured End Turn button ROI and lime thresholds,
  mulligan blue-confirm gate with the real button text （確定/確認/Confirm) and banner （起手的手牌/
  保留或更換卡牌）, greyed End Turn button on the mulligan screen no longer misread as player turn,
  tolerant button-text matching （方回合 after dropped glyphs), queue-screen red-reel fast path with
  找對手 OCR tolerance, deck-select fast path via the 開始/Play button text, and game-over screens
  (victory banner, defeat banner 落敗， rank ribbon, click-to-continue prompt) in Traditional Chinese,
  Simplified Chinese, and English.
  以實機量測修正結束回合按鈕 ROI、起手確認鈕與橫幅關鍵字、排隊與結束畫面偵測，三語（繁中/簡中/英文）皆支援。
- **Mulligan / 起手換牌**: settle re-read no longer discards a valid first read (infinite loop that let
  the timer expire); clicks now toggle only the symmetric difference using the bot's own click history;
  3-card vs 4-card hands are distinguished by matching measured card centres against both layouts;
  whole-card OCR with the name-plate band (0.35–0.65) plus live zh-TW plate aliases
  （心靈烙印、以太先知、黑暗輔祭、暗影炸彈手、發狂的魔翼、長老真言：預見）.
  起手落定重讀失敗不再丟棄判讀；點擊改為只切換差集並以自身點擊紀錄為準；牌名頻帶修正。
- **In-game reading / 局內讀取**: phantom board minions eliminated (saturation+edge mask with badge
  confirmation), hand fan measured from the low strip with coverage trimming, playable-glow threshold
  raised to the measured 0.08, board badges read in one combined OCR pass, weapon detection via tracked
  equip instead of a false-positive saturation guess.
- **Mouse control / 滑鼠操作**: press-and-hold drag timing (slow first third, then faster to the target,
  ~1.3s total) so cards actually lift; click press holds; Space-switch pre-action guard — static screens
  execute after refocusing instead of being discarded.
- **Strategy / 策略**: targeted cards are not played without a valid target; Raise Dead death counting now
  persists across opponent turns (default: play at ≥2 friendly deaths, configurable via
  `raise_dead_min_deaths`); hero-power icon position corrected to the measured (0.605, 0.73).

### Added / 新增

- Hover-preview localisation by pixel diff (preview appears at side or centre anchors depending on the
  hovered card) with single-pass anchor OCR for cost + title + effect text.
  以像素差定位懸停預覽位置（左側／右側／中間皆可），一次 OCR 取得費用、名稱與效果文字。
- Board identity tracking from our own plays (Ethereal Oracle spell damage, Voidtouched aura,
  Papercraft hero-power discount now work in live games, not only in tests).
  依自身出牌紀錄追蹤場上隨從身分（法術傷害／虛觸光環／紙藝技能在實機生效）。
- Snake Oil trading: fires with spell damage (face or finisher), otherwise traded into the deck
  (Tradeable) instead of sitting in hand forever.
- Per-turn hand-identity cache; mid-turn mana OCR skipped (glow gating + inference); hero-power cost
  OCR removed (Priest hero power is always (2), (0) with Papercraft).
- macOS permission hints at startup (Accessibility / Screen Recording per hosting app) and AppKit-based
  window activation (no osascript subprocess).

### Changed / 已調整

- Default delays shortened: hover delay 0.35→0.15s, action delay 0.45→0.20s, move 0.18→0.10s,
  poll 0.6→0.3s, game-over dismiss delay 1.5→0.8s; startup window wait capped at 2s.
- Shadowcloth Needle cost corrected 2→1 (live client gem), matching the current card.
- Measured layout positions: End Turn button (0.85, 0.46), deck Play button (0.745, 0.825),
  friendly deck pos for trading (0.90, 0.60), mulligan card centres (3-card: 0.30/0.505/0.71 @ y0.46).
- README examples fixed: the global `-v` flag must precede the subcommand (`hsonyx -v run --dry-run`).

## [0.2.0] - 2026-12-28

- Renamed the project from Onyx to HsOnyx: GitHub repository, Python package (`hsonyx`), source module,
  and the command-line tool are now `hsonyx`.
  專案由 Onyx 更名為 HsOnyx，包含 GitHub 儲存庫、Python 套件、模組與指令名稱。

## [0.1.0] - 2026-12-28

- Initial release: cross-platform (Windows & macOS) Hearthstone Shadow Priest OCR identification and
  automatic play assistance — screen recognition, game-state detection, card-play strategy, and the
  automatic next-match loop.
  初版：跨平台《爐石戰記》暗影牧 OCR 識別與自動對戰輔助工具。
