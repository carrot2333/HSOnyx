"""Tests for the HsOnyxBot state machine: Game Over -> Select Deck Slot #1 -> Play."""

import numpy as np

from hsonyx.config import HsOnyxConfig
from hsonyx.control.window import WindowBounds
from hsonyx.engine.bot import HsOnyxBot
from hsonyx.models import Action, ActionType, GamePhase
from hsonyx.ocr.engine import NullOCREngine, OCREngine, OCRResult
from hsonyx.vision.layout import HearthstoneLayout


class FakeOCR(OCREngine):
    def __init__(self, text: str = "") -> None:
        self.text = text

    def read_text(self, image: np.ndarray) -> list[OCRResult]:
        if not self.text:
            return []
        return [OCRResult(text=self.text, confidence=0.95)]


class FakeCapturer:
    def __init__(self, frame: np.ndarray) -> None:
        self.frame = frame
        self.bounds = WindowBounds(0, 0, 1280, 720, "Hearthstone")

    def grab(self, bounds=None):
        return self.frame, self.bounds


class RecordingController:
    def __init__(self) -> None:
        self.actions: list[Action] = []

    def move_to(self, pos, bounds):
        pass

    def click(self, pos, bounds, button="left"):
        pass

    def execute(self, action: Action, bounds):
        self.actions.append(action)


def test_game_over_dismisses_then_selects_slot_1():
    cfg = HsOnyxConfig()
    cfg.control.dry_run = True
    cfg.ocr.hover_to_inspect = False
    cfg.loop.game_over_dismiss_delay_sec = 0.0
    cfg.deck.slot_index = 1

    blank = np.zeros((720, 1280, 3), dtype=np.uint8)
    fake_ocr = FakeOCR("Victory!")
    capturer = FakeCapturer(blank)
    ctrl = RecordingController()
    bot = HsOnyxBot(cfg, capturer=capturer, ocr=fake_ocr, controller=ctrl)

    # Step 1: Game Over detected -> dismiss overlay & increment games_completed
    state1, action1 = bot.step()
    assert state1.phase == GamePhase.GAME_OVER
    assert action1.action_type == ActionType.DISMISS_GAME_OVER
    assert bot.games_completed == 1

    # Step 2: Deck Select screen -> selects Deck Slot #1 (Shadow Priest) & clicks Play!
    fake_ocr.text = "Play"
    state2, action2 = bot.step()
    assert state2.phase == GamePhase.DECK_SELECT
    assert action2.action_type == ActionType.SELECT_DECK_AND_PLAY
    assert action2.source_pos == HearthstoneLayout.deck_slot_pos(1)
    assert action2.target_pos == HearthstoneLayout.DECK_PLAY_BTN


def test_max_games_stops_at_deck_select():
    cfg = HsOnyxConfig()
    cfg.control.dry_run = True
    cfg.ocr.hover_to_inspect = False
    cfg.loop.game_over_dismiss_delay_sec = 0.0
    cfg.loop.max_games = 1

    blank = np.zeros((720, 1280, 3), dtype=np.uint8)
    fake_ocr = FakeOCR("Defeat")
    bot = HsOnyxBot(cfg, capturer=FakeCapturer(blank), ocr=fake_ocr, controller=RecordingController())

    bot.step()
    assert bot.games_completed == 1

    fake_ocr.text = "Play"
    state2, action2 = bot.step()
    assert state2.phase == GamePhase.DECK_SELECT
    assert action2.action_type == ActionType.WAIT
    assert bot._stop_requested is True


def test_null_ocr_does_not_crash():
    cfg = HsOnyxConfig()
    cfg.control.dry_run = True
    cfg.ocr.hover_to_inspect = False
    blank = np.zeros((720, 1280, 3), dtype=np.uint8)
    bot = HsOnyxBot(cfg, capturer=FakeCapturer(blank), ocr=NullOCREngine(), controller=RecordingController())
    state, action = bot.step()
    assert state.phase == GamePhase.UNKNOWN
    assert action.action_type == ActionType.WAIT
