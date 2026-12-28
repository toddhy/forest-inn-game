from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from engine.combat import (
    effective_stat,
    get_telegraph,
    resolve_enemy_turn,
    resolve_move,
    resolve_push,
    resolve_strike,
)
from engine.loader import load_game_data
from engine.models import GameState, Unit
from engine.reducer import apply_action


def _make_unit(
    uid: str,
    side: str,
    x: int,
    y: int,
    *,
    hp: int = 10,
    max_hp: int = 10,
    ap: int = 3,
    max_ap: int = 3,
    dmg: int = 4,
    range_max: int = 1,
    scars: list[str] | None = None,
) -> Unit:
    return Unit(
        uid=uid,
        archetype="warden" if side == "ally" else "raider",
        name=uid,
        glyph="W" if side == "ally" else "r",
        side=side,
        x=x,
        y=y,
        hp=hp,
        max_hp=max_hp,
        ap=ap,
        max_ap=max_ap,
        dmg=dmg,
        range_max=range_max,
        scars=list(scars or []),
    )


def _make_state(
    terrain: list[str],
    units: list[Unit],
    *,
    rules: dict[str, int] | None = None,
    scars_db: dict[str, dict] | None = None,
) -> GameState:
    default_rules = {
        "move_ap": 1,
        "action_ap": 2,
        "ridge_bonus": 2,
        "push_slam_dmg": 4,
        "camp_rest_heal": 6,
        "camp_rest_ap_cost": 1,
        "descend_ap_cost": 1,
    }
    return GameState(
        phase="COMBAT",
        encounter_id="test_room",
        depth=1,
        terrain=terrain,
        units=units,
        active_uid=units[0].uid if units else None,
        cursor_x=0,
        cursor_y=0,
        mode="MOVE",
        round_num=1,
        log=[],
        rules=rules if rules is not None else default_rules,
        scars_db=scars_db if scars_db is not None else {},
    )


def _write_valid_data(base: Path) -> None:
    (base / "rules.json").write_text(
        json.dumps(
            {
                "move_ap": 1,
                "action_ap": 2,
                "ridge_bonus": 2,
                "push_slam_dmg": 4,
                "camp_rest_heal": 6,
                "camp_rest_ap_cost": 1,
                "descend_ap_cost": 1,
            }
        ),
        encoding="utf-8",
    )
    (base / "units.json").write_text(
        json.dumps(
            {
                "warden": {
                    "name": "Warden",
                    "glyph": "W",
                    "side": "ally",
                    "max_hp": 12,
                    "max_ap": 3,
                    "dmg": 4,
                    "range_max": 1,
                    "tags": [],
                }
            }
        ),
        encoding="utf-8",
    )
    (base / "scars.json").write_text(
        json.dumps(
            {
                "bruised": {
                    "name": "Bruised",
                    "description": "-1 dmg",
                    "modifiers": {"dmg": -1},
                    "duration_rooms": 1,
                }
            }
        ),
        encoding="utf-8",
    )
    (base / "encounters.json").write_text(
        json.dumps(
            [
                {
                    "id": "room_1",
                    "depth": 1,
                    "terrain": ["...", "..."],
                    "spawns": [{"archetype": "warden", "x": 0, "y": 0}],
                    "loot": [],
                }
            ]
        ),
        encoding="utf-8",
    )
    (base / "scenes.json").write_text(json.dumps({}), encoding="utf-8")


class CombatRegressionTests(unittest.TestCase):
    def test_ridge_bonus_adds_damage_on_high_ground(self) -> None:
        ally = _make_unit("ally_1", "ally", 1, 1, dmg=4, ap=3)
        enemy = _make_unit("enemy_1", "enemy", 2, 1, hp=10)
        state = _make_state([".....", ".^...", "....."], [ally, enemy])

        telegraph = get_telegraph(state, ally.uid, 2, 1, "STRIKE")
        self.assertIn("6 dmg", telegraph)

        new_state, events = resolve_strike(state, ally.uid, 2, 1)
        updated_enemy = next(u for u in new_state.units if u.uid == "enemy_1")
        self.assertEqual(updated_enemy.hp, 4)
        self.assertTrue(any("(ridge)" in e for e in events))

    def test_push_into_wall_deals_slam_damage(self) -> None:
        ally = _make_unit("ally_1", "ally", 1, 1, ap=3)
        enemy = _make_unit("enemy_1", "enemy", 2, 1, hp=10)
        state = _make_state(["####", "#..#", "####"], [ally, enemy])

        telegraph = get_telegraph(state, ally.uid, 2, 1, "PUSH")
        self.assertIn("slam", telegraph)
        self.assertIn("4 dmg", telegraph)

        new_state, events = resolve_push(state, ally.uid, 2, 1)
        updated_enemy = next(u for u in new_state.units if u.uid == "enemy_1")
        self.assertEqual((updated_enemy.x, updated_enemy.y), (2, 1))
        self.assertEqual(updated_enemy.hp, 6)
        self.assertTrue(any("slams" in e for e in events))

    def test_scar_stat_modifiers_and_floors(self) -> None:
        scars_db = {
            "weakened": {
                "name": "Weakened",
                "description": "Reduced dmg and AP",
                "modifiers": {"dmg": -2, "max_ap": -10, "max_hp": -20},
                "duration_rooms": 0,
            }
        }
        unit = _make_unit("ally_1", "ally", 0, 0, dmg=5, max_ap=3, max_hp=10, scars=["weakened"])
        self.assertEqual(effective_stat(unit, "dmg", scars_db), 3)
        self.assertEqual(effective_stat(unit, "max_ap", scars_db), 1)
        self.assertEqual(effective_stat(unit, "max_hp", scars_db), 1)

        enemy = _make_unit("enemy_1", "enemy", 1, 0, hp=10)
        state = _make_state(["..."], [unit, enemy], scars_db=scars_db)
        new_state, _ = resolve_strike(state, unit.uid, 1, 0)
        updated_enemy = next(u for u in new_state.units if u.uid == "enemy_1")
        self.assertEqual(updated_enemy.hp, 7)

    def test_ap_gating_blocks_actions_without_enough_ap(self) -> None:
        ally = _make_unit("ally_1", "ally", 0, 0, ap=0)
        enemy = _make_unit("enemy_1", "enemy", 1, 0, hp=10)
        state = _make_state(["...", "..."], [ally, enemy])

        moved_state, move_events = resolve_move(state, ally.uid, 0, 1)
        self.assertEqual(moved_state, state)
        self.assertTrue(any("AP" in e for e in move_events))

        struck_state, strike_events = resolve_strike(state, ally.uid, 1, 0)
        self.assertEqual(struck_state, state)
        self.assertTrue(any("AP" in e for e in strike_events))

        pushed_state, push_events = resolve_push(state, ally.uid, 1, 0)
        self.assertEqual(pushed_state, state)
        self.assertTrue(any("AP" in e for e in push_events))

        low_ap_ally = _make_unit("ally_1", "ally", 0, 0, ap=1)
        state_one_ap = _make_state(["...", "..."], [low_ap_ally, enemy])
        blocked_strike, blocked_events = resolve_strike(state_one_ap, low_ap_ally.uid, 1, 0)
        self.assertEqual(blocked_strike, state_one_ap)
        self.assertTrue(any("need" in e.lower() for e in blocked_events))

    def test_enemy_turn_order_follows_unit_list_order(self) -> None:
        ally = _make_unit("ally_1", "ally", 1, 0, hp=10)
        enemy_first = _make_unit("enemy_a", "enemy", 0, 0, dmg=3, max_ap=2)
        enemy_second = _make_unit("enemy_b", "enemy", 2, 0, dmg=5, max_ap=2)
        state = _make_state(["..."], [ally, enemy_first, enemy_second])

        new_state, events = resolve_enemy_turn(state)
        hit_events = [e for e in events if "hits" in e]
        self.assertEqual(len(hit_events), 2)
        self.assertTrue(hit_events[0].startswith("enemy_a hits ally_1"))
        self.assertTrue(hit_events[1].startswith("enemy_b hits ally_1"))

        updated_ally = next(u for u in new_state.units if u.uid == "ally_1")
        self.assertEqual(updated_ally.hp, 2)

        # Also verify reducer triggers enemy turn only after all allies end turn.
        after_end, end_events = apply_action(state, {"type": "END_UNIT_TURN"})
        self.assertEqual(after_end.round_num, 2)
        self.assertTrue(any(e.startswith("enemy_a hits") for e in end_events))

    def test_invalid_json_missing_key_raises_value_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            _write_valid_data(base)
            bad_rules = json.loads((base / "rules.json").read_text(encoding="utf-8"))
            del bad_rules["ridge_bonus"]
            (base / "rules.json").write_text(json.dumps(bad_rules), encoding="utf-8")

            with self.assertRaises(ValueError) as ctx:
                load_game_data(base)
            msg = str(ctx.exception)
            self.assertIn("rules.json", msg)
            self.assertIn("ridge_bonus", msg)

    def test_non_rectangular_terrain_raises_value_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            _write_valid_data(base)
            enc = json.loads((base / "encounters.json").read_text(encoding="utf-8"))
            enc[0]["terrain"] = ["...", ".."]
            (base / "encounters.json").write_text(json.dumps(enc), encoding="utf-8")

            with self.assertRaises(ValueError) as ctx:
                load_game_data(base)
            self.assertIn("rectangular", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
