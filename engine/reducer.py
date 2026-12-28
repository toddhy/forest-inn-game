from __future__ import annotations

from dataclasses import replace

from engine.camp import apply_scene_choice, descend, rest
from engine.combat import (
    effective_stat,
    resolve_enemy_turn,
    resolve_move,
    resolve_push,
    resolve_strike,
)
from engine.models import GameState


def _check_encounter_cleared(state: GameState, events: list[str]) -> tuple[GameState, list[str]]:
    enemies_alive = any(u.side == "enemy" and u.hp > 0 for u in state.units)
    if not enemies_alive:
        msg = "Encounter cleared! Returning to camp."
        events = [*events, msg]
        state = replace(state, phase="CAMP", active_uid=None, log=[*state.log, msg])
    return state, events


def apply_action(state: GameState, action: dict) -> tuple[GameState, list[str]]:
    action_type = str(action.get("type", "")).upper()

    if action_type in ("MOVE", "STRIKE", "PUSH"):
        if state.phase != "COMBAT":
            return state, [f"Cannot {action_type} outside COMBAT phase."]
        active_id = action.get("unit_id") or state.active_uid
        if active_id is None:
            return state, ["No active unit."]
        tx = int(action.get("x", state.cursor_x))
        ty = int(action.get("y", state.cursor_y))

        if action_type == "MOVE":
            return resolve_move(state, active_id, tx, ty)
        if action_type == "STRIKE":
            new_state, events = resolve_strike(state, active_id, tx, ty)
            return _check_encounter_cleared(new_state, events)
        new_state, events = resolve_push(state, active_id, tx, ty)
        return _check_encounter_cleared(new_state, events)

    if action_type == "END_UNIT_TURN":
        if state.phase != "COMBAT":
            return state, ["Cannot END_UNIT_TURN outside COMBAT phase."]
        events: list[str] = []
        active_id = action.get("unit_id") or state.active_uid
        units = [
            replace(u, acted=True) if u.uid == active_id else u
            for u in state.units
        ]
        cur_state = replace(state, units=units)

        next_ally = next(
            (u for u in cur_state.units if u.side == "ally" and u.hp > 0 and not u.acted),
            None,
        )
        if next_ally is not None:
            msg = f"Next unit: {next_ally.name}."
            events.append(msg)
            return (
                replace(
                    cur_state,
                    active_uid=next_ally.uid,
                    cursor_x=next_ally.x,
                    cursor_y=next_ally.y,
                    log=[*cur_state.log, msg],
                ),
                events,
            )

        # All living allies acted: resolve enemy turn and begin next round.
        cur_state, enemy_events = resolve_enemy_turn(cur_state)
        events.extend(enemy_events)

        reset_units = []
        for u in cur_state.units:
            if u.side == "ally" and u.hp > 0:
                max_ap = effective_stat(u, "max_ap", cur_state.scars_db)
                reset_units.append(replace(u, acted=False, ap=max_ap))
            else:
                reset_units.append(u)

        first_ally = next(
            (u for u in reset_units if u.side == "ally" and u.hp > 0),
            None,
        )
        next_round = cur_state.round_num + 1
        round_msg = f"Round {next_round} begins."
        events.append(round_msg)
        return (
            replace(
                cur_state,
                units=reset_units,
                round_num=next_round,
                active_uid=first_ally.uid if first_ally else None,
                cursor_x=first_ally.x if first_ally else cur_state.cursor_x,
                cursor_y=first_ally.y if first_ally else cur_state.cursor_y,
                log=[*cur_state.log, round_msg],
            ),
            events,
        )

    if action_type == "CAMP_REST":
        if state.phase != "CAMP":
            return state, ["Cannot CAMP_REST outside CAMP phase."]
        return rest(state)

    if action_type == "CAMP_DESCEND":
        if state.phase != "CAMP":
            return state, ["Cannot CAMP_DESCEND outside CAMP phase."]
        return descend(state, next_encounter_id=action.get("encounter_id"))

    if action_type == "CHOOSE_SCENE":
        if state.phase not in ("DIALOGUE", "CAMP"):
            return state, ["Cannot CHOOSE_SCENE during COMBAT."]
        scene_id = action.get("scene_id") or state.current_scene
        if not scene_id:
            return state, ["No active scene."]
        choice_key = str(action.get("choice_key", ""))
        return apply_scene_choice(state, scene_id, choice_key)

    return state, [f"Unknown action: {action_type}"]
