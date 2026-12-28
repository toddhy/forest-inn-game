from __future__ import annotations

from dataclasses import replace

from engine.models import GameState, Unit

DEFAULT_RULES: dict[str, int] = {
    "move_ap": 1,
    "action_ap": 2,
    "ridge_bonus": 2,
    "push_slam_dmg": 4,
}


def _rule(state: GameState, key: str) -> int:
    return state.rules.get(key, DEFAULT_RULES[key])


def _manhattan(x1: int, y1: int, x2: int, y2: int) -> int:
    return abs(x1 - x2) + abs(y1 - y2)


def _in_bounds(terrain: list[str], x: int, y: int) -> bool:
    return 0 <= y < len(terrain) and 0 <= x < len(terrain[y])


def _is_blocked(terrain: list[str], units: list[Unit], x: int, y: int) -> bool:
    if not _in_bounds(terrain, x, y) or terrain[y][x] == "#":
        return True
    return any(u.hp > 0 and u.x == x and u.y == y for u in units)


def _unit_by_id(units: list[Unit], uid: str | None) -> Unit | None:
    if uid is None:
        return None
    for u in units:
        if u.uid == uid:
            return u
    return None


def _unit_at(units: list[Unit], x: int, y: int) -> Unit | None:
    for u in units:
        if u.hp > 0 and u.x == x and u.y == y:
            return u
    return None


def _replace_unit(units: list[Unit], updated: Unit) -> list[Unit]:
    return [updated if u.uid == updated.uid else u for u in units]


def effective_stat(unit: Unit, stat: str, scars_db: dict[str, dict]) -> int:
    base = int(getattr(unit, stat))
    delta = 0
    for scar_id in unit.scars:
        spec = scars_db.get(scar_id)
        if spec:
            delta += int(spec.get("modifiers", {}).get(stat, 0))
    floor = 1 if stat in ("max_hp", "max_ap") else 0
    return max(floor, base + delta)


def get_telegraph(state: GameState, active_id: str | None, cx: int, cy: int, mode: str) -> str:
    active = _unit_by_id(state.units, active_id)
    if active is None or active.hp <= 0:
        return "No active unit."
    if not _in_bounds(state.terrain, cx, cy):
        return "Out of bounds."

    dist = _manhattan(active.x, active.y, cx, cy)
    move_ap = _rule(state, "move_ap")
    action_ap = _rule(state, "action_ap")
    ridge_bonus = _rule(state, "ridge_bonus")
    push_slam_dmg = _rule(state, "push_slam_dmg")

    if mode == "MOVE":
        if dist != 1:
            return "MOVE: select an adjacent tile."
        if _is_blocked(state.terrain, state.units, cx, cy):
            return "MOVE: tile is blocked."
        if active.ap < move_ap:
            return f"MOVE: need {move_ap} AP."
        return f"MOVE: {active.name} -> ({cx},{cy}) [-{move_ap} AP]."

    if mode == "STRIKE":
        target = _unit_at(state.units, cx, cy)
        if target is None or target.side == active.side:
            return "STRIKE: select an enemy in range."
        if dist > active.range_max:
            return f"STRIKE: out of range (max {active.range_max})."
        if active.ap < action_ap:
            return f"STRIKE: need {action_ap} AP."
        dmg = effective_stat(active, "dmg", state.scars_db)
        if state.terrain[active.y][active.x] == "^":
            dmg += ridge_bonus
        return f"STRIKE: {dmg} dmg to {target.name} [-{action_ap} AP]."

    if mode == "PUSH":
        target = _unit_at(state.units, cx, cy)
        if target is None or target.side == active.side:
            return "PUSH: select an adjacent enemy."
        if dist != 1:
            return "PUSH: target must be adjacent."
        if active.ap < action_ap:
            return f"PUSH: need {action_ap} AP."
        px = target.x + (target.x - active.x)
        py = target.y + (target.y - active.y)
        if _is_blocked(state.terrain, state.units, px, py):
            return f"PUSH: slam {target.name} into obstacle for {push_slam_dmg} dmg [-{action_ap} AP]."
        return f"PUSH: shove {target.name} -> ({px},{py}) [-{action_ap} AP]."

    return f"Unknown mode: {mode}"


def resolve_move(
    state: GameState, active_id: str, tx: int, ty: int
) -> tuple[GameState, list[str]]:
    active = _unit_by_id(state.units, active_id)
    if active is None or active.hp <= 0:
        return state, ["No active unit to move."]
    move_ap = _rule(state, "move_ap")
    if _manhattan(active.x, active.y, tx, ty) != 1:
        return state, ["Can only move to an adjacent tile."]
    if _is_blocked(state.terrain, state.units, tx, ty):
        return state, ["That tile is blocked."]
    if active.ap < move_ap:
        return state, [f"{active.name} needs {move_ap} AP to move."]

    moved = replace(active, x=tx, y=ty, ap=active.ap - move_ap)
    msg = f"{active.name} moves to ({tx},{ty})."
    new_state = replace(
        state,
        units=_replace_unit(state.units, moved),
        cursor_x=tx,
        cursor_y=ty,
        log=[*state.log, msg],
    )
    return new_state, [msg]


def resolve_strike(
    state: GameState, active_id: str, tx: int, ty: int
) -> tuple[GameState, list[str]]:
    active = _unit_by_id(state.units, active_id)
    if active is None or active.hp <= 0:
        return state, ["No active unit to strike."]
    action_ap = _rule(state, "action_ap")
    target = _unit_at(state.units, tx, ty)
    if target is None or target.side == active.side:
        return state, ["Select an enemy unit to strike."]
    if _manhattan(active.x, active.y, tx, ty) > active.range_max:
        return state, [f"{target.name} is out of range (max {active.range_max})."]
    if active.ap < action_ap:
        return state, [f"{active.name} needs {action_ap} AP to strike."]

    dmg = effective_stat(active, "dmg", state.scars_db)
    ridge_text = ""
    if state.terrain[active.y][active.x] == "^":
        dmg += _rule(state, "ridge_bonus")
        ridge_text = " (ridge)"

    new_hp = max(0, target.hp - dmg)
    events = [f"{active.name} strikes {target.name} for {dmg}{ridge_text} dmg."]
    if new_hp == 0:
        events.append(f"{target.name} is defeated!")

    updated_active = replace(active, ap=active.ap - action_ap, acted=True)
    updated_target = replace(target, hp=new_hp)
    units = _replace_unit(state.units, updated_active)
    units = _replace_unit(units, updated_target)
    return replace(state, units=units, log=[*state.log, *events]), events


def resolve_push(
    state: GameState, active_id: str, tx: int, ty: int
) -> tuple[GameState, list[str]]:
    active = _unit_by_id(state.units, active_id)
    if active is None or active.hp <= 0:
        return state, ["No active unit to push."]
    action_ap = _rule(state, "action_ap")
    target = _unit_at(state.units, tx, ty)
    if target is None or target.side == active.side:
        return state, ["Select an adjacent enemy to push."]
    if _manhattan(active.x, active.y, tx, ty) != 1:
        return state, ["Target must be adjacent to push."]
    if active.ap < action_ap:
        return state, [f"{active.name} needs {action_ap} AP to push."]

    dx = target.x - active.x
    dy = target.y - active.y
    px, py = target.x + dx, target.y + dy

    updated_active = replace(active, ap=active.ap - action_ap, acted=True)
    if _is_blocked(state.terrain, state.units, px, py):
        slam_dmg = _rule(state, "push_slam_dmg")
        new_hp = max(0, target.hp - slam_dmg)
        updated_target = replace(target, hp=new_hp)
        events = [f"{active.name} slams {target.name} for {slam_dmg} dmg!"]
        if new_hp == 0:
            events.append(f"{target.name} is defeated!")
    else:
        updated_target = replace(target, x=px, y=py)
        events = [f"{active.name} pushes {target.name} to ({px},{py})."]

    units = _replace_unit(state.units, updated_active)
    units = _replace_unit(units, updated_target)
    return replace(state, units=units, log=[*state.log, *events]), events


def resolve_enemy_turn(state: GameState) -> tuple[GameState, list[str]]:
    units = [replace(u) for u in state.units]
    terrain = state.terrain
    events: list[str] = []

    allies = [u for u in units if u.side == "ally" and u.hp > 0]
    enemies = [u for u in units if u.side == "enemy" and u.hp > 0]
    if not allies:
        return state, events

    for idx, e in enumerate(enemies):
        e_ap = effective_stat(e, "max_ap", state.scars_db)
        e_dmg = effective_stat(e, "dmg", state.scars_db)
        cur_e = replace(e, ap=e_ap)
        units = _replace_unit(units, cur_e)

        while cur_e.ap > 0:
            allies = [u for u in units if u.side == "ally" and u.hp > 0]
            if not allies:
                break
            target = min(allies, key=lambda a: _manhattan(cur_e.x, cur_e.y, a.x, a.y))
            dist = _manhattan(cur_e.x, cur_e.y, target.x, target.y)
            if dist <= cur_e.range_max:
                new_hp = max(0, target.hp - e_dmg)
                units = _replace_unit(units, replace(target, hp=new_hp))
                cur_e = replace(cur_e, ap=0, acted=True)
                units = _replace_unit(units, cur_e)
                events.append(f"{cur_e.name} hits {target.name} for {e_dmg} dmg.")
                if new_hp == 0:
                    events.append(f"{target.name} falls! (Camp scar gained)")
            else:
                candidates = [
                    (cur_e.x + dx, cur_e.y + dy)
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                    if not _is_blocked(terrain, units, cur_e.x + dx, cur_e.y + dy)
                ]
                if not candidates:
                    break
                nx, ny = min(candidates, key=lambda p: _manhattan(p[0], p[1], target.x, target.y))
                if _manhattan(nx, ny, target.x, target.y) < dist:
                    cur_e = replace(cur_e, x=nx, y=ny, ap=cur_e.ap - 1)
                    units = _replace_unit(units, cur_e)
                else:
                    break

    return replace(state, units=units, log=[*state.log, *events]), events
