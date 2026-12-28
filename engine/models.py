from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Unit:
    uid: str
    archetype: str
    name: str
    glyph: str
    side: str
    x: int
    y: int
    hp: int
    max_hp: int
    ap: int
    max_ap: int
    dmg: int
    range_max: int
    acted: bool = False
    tags: list[str] = field(default_factory=list)
    scars: list[str] = field(default_factory=list)


@dataclass
class GameData:
    rules: dict[str, int]
    units: dict[str, dict]
    scars: dict[str, dict]
    encounters: list[dict]
    scenes: dict[str, dict]


@dataclass
class GameState:
    phase: str  # "COMBAT", "CAMP", or "DIALOGUE"
    encounter_id: str
    depth: int
    terrain: list[str]
    units: list[Unit]
    active_uid: str | None
    cursor_x: int
    cursor_y: int
    mode: str  # "MOVE", "STRIKE", or "PUSH"
    round_num: int
    log: list[str]
    ruin_ap: int = 2
    factions: dict[str, int] = field(default_factory=dict)
    inventory: list[str] = field(default_factory=list)
    scars: dict[str, int] = field(default_factory=dict)  # scar_id -> remaining rooms (0 = permanent)
    current_scene: str | None = None
    rules: dict[str, int] = field(default_factory=dict)
    scars_db: dict[str, dict] = field(default_factory=dict)
    scenes_db: dict[str, dict] = field(default_factory=dict)
    encounters_db: list[dict] = field(default_factory=list)
