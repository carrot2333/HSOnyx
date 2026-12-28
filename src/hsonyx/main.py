"""HSOnyx CLI entry point."""

from __future__ import annotations

import argparse
import logging
import sys

from hsonyx.config import HSOnyxConfig
from hsonyx.deck import CardDatabase


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def cmd_deck(cfg: HSOnyxConfig) -> int:
    db = CardDatabase(cfg.deck.code)
    print(f"Deck Code: {cfg.deck.code}")
    print(f"Format: {'Wild' if db.decoded.format == 1 else db.decoded.format} | Total Cards: {db.decoded.total_cards}")
    print(f"Deck Slot Required: #{cfg.deck.slot_index} (FIRST slot / 左上角第一位)\n")
    print(f"{'Qty':>3}  {'Cost':>4}  {'Type':<9}  {'Name (EN)':<26}  {'繁體中文'}")
    print("-" * 74)
    for card, count in sorted(db.get_deck_cards(), key=lambda x: (x[0].cost, x[0].name_en)):
        print(f"{count:>3}x {card.cost:>4}  {card.card_type.value:<9}  {card.name_en:<26}  {card.name_zh_tw}")
    return 0


def cmd_run(cfg: HSOnyxConfig, dry_run: bool, max_games: int | None, no_requeue: bool) -> int:
    from hsonyx.engine.bot import HSOnyxBot

    if dry_run:
        cfg.control.dry_run = True
    if max_games is not None:
        cfg.loop.max_games = max_games
    if no_requeue:
        cfg.loop.auto_requeue = False
    bot = HSOnyxBot(cfg)
    bot.run()
    return 0


def cmd_calibrate(cfg: HSOnyxConfig, out_path: str) -> int:
    import cv2

    from hsonyx.vision.capture import ScreenCapturer
    from hsonyx.vision.layout import HearthstoneLayout

    capturer = ScreenCapturer(cfg.control.window_title)
    frame, bounds = capturer.grab()
    h, w = frame.shape[:2]

    def draw_rect(rect, color, label):
        x1, y1, x2, y2 = rect.to_pixels(w, h)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        cv2.putText(frame, label, (x1, max(16, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)

    def draw_pt(pos, color, label):
        px, py = int(pos[0] * w), int(pos[1] * h)
        cv2.circle(frame, (px, py), 8, color, 2)
        cv2.putText(frame, label, (px + 10, py + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)

    draw_pt(HearthstoneLayout.deck_slot_pos(cfg.deck.slot_index), (255, 200, 0), f"Deck#{cfg.deck.slot_index}")
    draw_rect(HearthstoneLayout.DECK_PLAY_BTN_ROI, (255, 160, 0), "PlayBtn")
    draw_rect(HearthstoneLayout.END_TURN_BTN_ROI, (0, 255, 0), "EndTurn")
    draw_rect(HearthstoneLayout.MANA_ROI, (255, 255, 0), "Mana")
    draw_rect(HearthstoneLayout.FRIENDLY_HERO_HP_ROI, (0, 255, 255), "MyHP")
    draw_rect(HearthstoneLayout.ENEMY_HERO_HP_ROI, (0, 0, 255), "EnemyHP")
    draw_rect(HearthstoneLayout.HERO_POWER_GLOW_ROI, (255, 0, 255), "HeroPower")
    draw_rect(HearthstoneLayout.HAND_SCAN_ROI, (0, 200, 255), "HandScan")

    capturer.save(frame, out_path)
    print(f"Saved calibration overlay ({bounds.width}x{bounds.height} @ {bounds.left},{bounds.top}) -> {out_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hsonyx",
        description="HSOnyx: Cross-platform OCR Hearthstone Shadow Priest automation assistant",
    )
    parser.add_argument("-c", "--config", default=None, help="Path to custom YAML config file")
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable debug logging")

    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("deck", help="Decode and display the configured Shadow Priest decklist")

    p_run = sub.add_parser("run", help="Start the automated Shadow Priest loop")
    p_run.add_argument("--dry-run", action="store_true", help="Log planned actions without moving mouse")
    p_run.add_argument("--max-games", type=int, default=None, help="Stop after N completed games (0=unlimited)")
    p_run.add_argument("--no-requeue", action="store_true", help="Disable auto-selecting Deck Slot #1 after game over")

    p_cal = sub.add_parser("calibrate", help="Capture Hearthstone window and save ROI calibration overlay image")
    p_cal.add_argument("-o", "--output", default="debug_captures/calibration.png", help="Output PNG path")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _setup_logging(args.verbose)
    cfg = HSOnyxConfig.load(args.config)

    if args.command == "deck":
        return cmd_deck(cfg)
    if args.command == "run":
        return cmd_run(cfg, dry_run=args.dry_run, max_games=args.max_games, no_requeue=args.no_requeue)
    if args.command == "calibrate":
        return cmd_calibrate(cfg, out_path=args.output)
    return 1


if __name__ == "__main__":
    sys.exit(main())
