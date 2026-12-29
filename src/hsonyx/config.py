"""Configuration dataclasses and YAML loader."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

DEFAULT_DECK_CODE = (
    "AAEBAa0GBNfOA6P3A7v3A4aDBQ2hBLq2A/TxA633A92kBYWOBsShBsSoBtXBBuTqBuH6B+T6B/yJCAAA"
)


@dataclass
class DeckConfig:
    code: str = DEFAULT_DECK_CODE
    slot_index: int = 1


@dataclass
class OCRConfig:
    backend: str = "auto"
    languages: list[str] = field(default_factory=lambda: ["ch_tra", "en"])
    min_confidence: float = 0.45
    fuzzy_threshold: float = 62.0
    hover_to_inspect: bool = True
    hover_delay_sec: float = 0.08


@dataclass
class ControlConfig:
    dry_run: bool = False
    move_duration_sec: float = 0.06
    drag_duration_sec: float = 0.32
    action_delay_sec: float = 0.12
    location_activation_mode: str = "drag"
    failsafe: bool = True
    window_title: str = "Hearthstone"


@dataclass
class LoopConfig:
    poll_interval_sec: float = 0.2
    turn_action_timeout_sec: float = 65.0
    queue_timeout_sec: float = 120.0
    game_over_dismiss_delay_sec: float = 0.35
    auto_requeue: bool = True
    max_games: int = 0
    save_debug_screenshots: bool = False
    debug_dir: str = "debug_captures"


@dataclass
class StrategyConfig:
    prefer_lethal: bool = True
    low_hp_defensive_threshold: int = 12
    enemy_low_hp_race_threshold: int = 10
    raise_dead_min_deaths: int = 2
    raise_dead_low_hand_override: int = 2
    location_require_friendly_minion: bool = True


@dataclass
class HSOnyxConfig:
    deck: DeckConfig = field(default_factory=DeckConfig)
    ocr: OCRConfig = field(default_factory=OCRConfig)
    control: ControlConfig = field(default_factory=ControlConfig)
    loop: LoopConfig = field(default_factory=LoopConfig)
    strategy: StrategyConfig = field(default_factory=StrategyConfig)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HSOnyxConfig:
        cfg = cls()
        if "deck" in data:
            cfg.deck = DeckConfig(**{k: v for k, v in data["deck"].items() if k in DeckConfig.__dataclass_fields__})
        if "ocr" in data:
            cfg.ocr = OCRConfig(**{k: v for k, v in data["ocr"].items() if k in OCRConfig.__dataclass_fields__})
        if "control" in data:
            cfg.control = ControlConfig(
                **{k: v for k, v in data["control"].items() if k in ControlConfig.__dataclass_fields__}
            )
        if "loop" in data:
            cfg.loop = LoopConfig(**{k: v for k, v in data["loop"].items() if k in LoopConfig.__dataclass_fields__})
        if "strategy" in data:
            cfg.strategy = StrategyConfig(
                **{k: v for k, v in data["strategy"].items() if k in StrategyConfig.__dataclass_fields__}
            )
        return cfg

    @classmethod
    def load(cls, path: str | Path | None = None) -> HSOnyxConfig:
        if path is None:
            default_path = Path(__file__).resolve().parents[2] / "config" / "default_config.yaml"
            if not default_path.exists():
                return cls()
            path = default_path
        with Path(path).open("r", encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}
        return cls.from_dict(raw)
