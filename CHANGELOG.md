# Changelog / 更新日誌

All notable changes to HsOnyx are documented in this file.
Format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

本專案所有重要變更皆記錄於此檔案。格式參考 [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)，版本號遵循 [Semantic Versioning](https://semver.org/spec/v2.0.0.html)。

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
