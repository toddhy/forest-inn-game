from __future__ import annotations

import json
from pathlib import Path

from engine.models import GameData, GameState, Unit

REQUIRED_RULE_KEYS = (
    "move_ap",
    "action_ap",
    "ridge_bonus",
    "push_slam_dmg",
    "camp_rest_heal",
    "camp_rest_ap_cost",
    "descend_ap_cost",
)

REQUIRED_UNIT_KEYS = (
    "name",
    "glyph",
    "side",
    "max_hp",
    "max_ap",
    "dmg",
    "range_max",
    "tags",
)

REQUIRED_SCAR_KEYS = (
    "name",
    "description",
    "modifiers",
    "duration_rooms",
)

REQUIRED_ENCOUNTER_KEYS = (
    "id",
    "depth",
    "terrain",
    "spawns",
    "loot",
)

REQUIRED_SPAWN_KEYS = ("archetype", "x", "y")

REQUIRED_SCENE_KEYS = ("speaker", "text", "choices")

REQUIRED_CHOICE_KEYS = ("label", "key", "effects", "next_scene")


def _load_json(path: Path):
    if not path.is_file():
        raise ValueError(f"Missing required data file: {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


def _require_keys(obj: dict, keys: tuple[str, ...], file_name: str, context: str = "") -> None:
    if not isinstance(obj, dict):
        raise ValueError(f"{file_name}: expected object{f' for {context}' if context else ''}")
    for key in keys:
        if key not in obj:
            ctx = f" ({context})" if context else ""
            raise ValueError(f"{file_name}{ctx}: missing required key '{key}'")


def load_game_data(data_dir: str | Path) -> GameData:
    base = Path(data_dir)

    rules = _load_json(base / "rules.json")
    _require_keys(rules, REQUIRED_RULE_KEYS, "rules.json")

    units = _load_json(base / "units.json")
    if not isinstance(units, dict) or not units:
        raise ValueError("units.json: expected non-empty object keyed by archetype_id")
    for archetype_id, spec in units.items():
        _require_keys(spec, REQUIRED_UNIT_KEYS, "units.json", archetype_id)

    scars = _load_json(base / "scars.json")
    if not isinstance(scars, dict):
        raise ValueError("scars.json: expected object keyed by scar_id")
    for scar_id, spec in scars.items():
        _require_keys(spec, REQUIRED_SCAR_KEYS, "scars.json", scar_id)

    encounters = _load_json(base / "encounters.json")
    if not isinstance(encounters, list) or not encounters:
        raise ValueError("encounters.json: expected non-empty list of encounters")
    for idx, enc in enumerate(encounters):
        _require_keys(enc, REQUIRED_ENCOUNTER_KEYS, "encounters.json", f"encounter[{idx}]")
        enc_id = enc["id"]
        terrain = enc["terrain"]
        if not isinstance(terrain, list) or not terrain:
            raise ValueError(f"encounters.json ({enc_id}): 'terrain' must be a non-empty list of strings")
        row_len = len(terrain[0])
        if row_len == 0 or any(not isinstance(r, str) or len(r) != row_len for r in terrain):
            raise ValueError(f"encounters.json ({enc_id}): terrain grid must be rectangular with equal-length rows")
        for s_idx, spawn in enumerate(enc["spawns"]):
            _require_keys(spawn, REQUIRED_SPAWN_KEYS, "encounters.json", f"{enc_id}.spawns[{s_idx}]")
            if spawn["archetype"] not in units:
                raise ValueError(
                    f"encounters.json ({enc_id}.spawns[{s_idx}]): unknown archetype '{spawn['archetype']}'"
                )

    scenes = _load_json(base / "scenes.json")
    if not isinstance(scenes, dict):
        raise ValueError("scenes.json: expected object keyed by scene_id")
    for scene_id, scene in scenes.items():
        _require_keys(scene, REQUIRED_SCENE_KEYS, "scenes.json", scene_id)
        for c_idx, choice in enumerate(scene["choices"]):
            _require_keys(choice, REQUIRED_CHOICE_KEYS, "scenes.json", f"{scene_id}.choices[{c_idx}]")

    return GameData(
        rules=rules,
        units=units,
        scars=scars,
        encounters=encounters,
        scenes=scenes,
    )


def new_run_state(data: GameData, encounter_id: str) -> GameState:
    encounter = next((e for e in data.encounters if e["id"] == encounter_id), None)
    if encounter is None:
        raise ValueError(f"encounters.json: unknown encounter id '{encounter_id}'")

    units: list[Unit] = []
    counts: dict[str, int] = {}
    for spawn in encounter["spawns"]:
        arch = spawn["archetype"]
        spec = data.units[arch]
        counts[arch] = counts.get(arch, 0) + 1
        uid = f"{arch}_{counts[arch]}"
        units.append(
            Unit(
                uid=uid,
                archetype=arch,
                name=spec["name"],
                glyph=spec["glyph"],
                side=spec["side"],
                x=spawn["x"],
                y=spawn["y"],
                hp=spec["max_hp"],
                max_hp=spec["max_hp"],
                ap=spec["max_ap"],
                max_ap=spec["max_ap"],
                dmg=spec["dmg"],
                range_max=spec["range_max"],
                tags=list(spec["tags"]),
            )
        )

    first_ally = next((u for u in units if u.side == "ally"), None)
    active_uid = first_ally.uid if first_ally else None
    cx, cy = (first_ally.x, first_ally.y) if first_ally else (0, 0)

    return GameState(
        phase="COMBAT",
        encounter_id=encounter["id"],
        depth=encounter["depth"],
        terrain=list(encounter["terrain"]),
        units=units,
        active_uid=active_uid,
        cursor_x=cx,
        cursor_y=cy,
        mode="MOVE",
        round_num=1,
        log=["Cellar skirmish begins. [Tab] unit, [Arrows/WASD] cursor, [m/k/p] mode, [Enter] act."],
        rules=dict(data.rules),
        scars_db=dict(data.scars),
        scenes_db=dict(data.scenes),
        encounters_db=list(data.encounters),
    )
