from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from engine.models import GameState, Unit

DEFAULT_SAVE_PATH = Path("saves/slot1.json")

REQUIRED_STATE_KEYS = (
    "phase",
    "encounter_id",
    "depth",
    "terrain",
    "units",
    "active_uid",
    "cursor_x",
    "cursor_y",
    "mode",
    "round_num",
    "log",
)

REQUIRED_UNIT_KEYS = (
    "uid",
    "archetype",
    "name",
    "glyph",
    "side",
    "x",
    "y",
    "hp",
    "max_hp",
    "ap",
    "max_ap",
    "dmg",
    "range_max",
)


def save_state(state: GameState, path: str | Path = DEFAULT_SAVE_PATH) -> Path:
    """Serialize a GameState to a JSON save file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(asdict(state), indent=2), encoding="utf-8")
    return target


def load_state(path: str | Path = DEFAULT_SAVE_PATH) -> GameState:
    """Deserialize a GameState from a JSON save file."""
    target = Path(path)
    if not target.is_file():
        raise ValueError(f"Save file not found: {target}")
    raw = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{target.name}: expected JSON object for GameState")
    for key in REQUIRED_STATE_KEYS:
        if key not in raw:
            raise ValueError(f"{target.name}: missing required key '{key}'")

    units: list[Unit] = []
    for idx, u in enumerate(raw["units"]):
        if not isinstance(u, dict):
            raise ValueError(f"{target.name}: units[{idx}] must be an object")
        for key in REQUIRED_UNIT_KEYS:
            if key not in u:
                raise ValueError(f"{target.name} (units[{idx}]): missing required key '{key}'")
        units.append(
            Unit(
                uid=u["uid"],
                archetype=u["archetype"],
                name=u["name"],
                glyph=u["glyph"],
                side=u["side"],
                x=u["x"],
                y=u["y"],
                hp=u["hp"],
                max_hp=u["max_hp"],
                ap=u["ap"],
                max_ap=u["max_ap"],
                dmg=u["dmg"],
                range_max=u["range_max"],
                acted=bool(u.get("acted", False)),
                tags=list(u.get("tags", [])),
                scars=list(u.get("scars", [])),
            )
        )

    return GameState(
        phase=raw["phase"],
        encounter_id=raw["encounter_id"],
        depth=raw["depth"],
        terrain=list(raw["terrain"]),
        units=units,
        active_uid=raw["active_uid"],
        cursor_x=raw["cursor_x"],
        cursor_y=raw["cursor_y"],
        mode=raw["mode"],
        round_num=raw["round_num"],
        log=list(raw["log"]),
        ruin_ap=raw.get("ruin_ap", 2),
        factions=dict(raw.get("factions", {})),
        inventory=list(raw.get("inventory", [])),
        scars=dict(raw.get("scars", {})),
        current_scene=raw.get("current_scene"),
        rules=dict(raw.get("rules", {})),
        scars_db=dict(raw.get("scars_db", {})),
        scenes_db=dict(raw.get("scenes_db", {})),
        encounters_db=list(raw.get("encounters_db", [])),
    )
