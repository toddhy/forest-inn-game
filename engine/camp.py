from __future__ import annotations

from dataclasses import replace

from engine.combat import effective_stat
from engine.models import GameState, Unit

DEFAULT_CAMP_RULES: dict[str, int] = {
    "camp_rest_heal": 6,
    "camp_rest_ap_cost": 1,
    "descend_ap_cost": 1,
}


def _rule(state: GameState, key: str) -> int:
    return int(state.rules.get(key, DEFAULT_CAMP_RULES[key]))


def apply_scar(
    state: GameState, scar_id: str, unit_id: str | None = None
) -> tuple[GameState, list[str]]:
    spec = state.scars_db.get(scar_id)
    if spec is None:
        return state, [f"Unknown scar: {scar_id}"]

    duration = int(spec.get("duration_rooms", 0))
    scars = dict(state.scars)
    scars[scar_id] = duration

    units = list(state.units)
    events: list[str] = [f"Scar gained: {spec['name']}."]

    if unit_id is not None:
        updated_units: list[Unit] = []
        for u in units:
            if u.uid == unit_id:
                u_scars = list(u.scars)
                if scar_id not in u_scars:
                    u_scars.append(scar_id)
                temp = replace(u, scars=u_scars)
                eff_max_hp = effective_stat(temp, "max_hp", state.scars_db)
                eff_max_ap = effective_stat(temp, "max_ap", state.scars_db)
                updated_units.append(
                    replace(
                        temp,
                        hp=min(u.hp, eff_max_hp),
                        ap=min(u.ap, eff_max_ap),
                    )
                )
                events.append(f"{u.name} suffers {spec['name']}.")
            else:
                updated_units.append(u)
        units = updated_units

    new_state = replace(
        state,
        units=units,
        scars=scars,
        log=[*state.log, *events],
    )
    return new_state, events


def rest(state: GameState) -> tuple[GameState, list[str]]:
    cost = _rule(state, "camp_rest_ap_cost")
    heal = _rule(state, "camp_rest_heal")

    if state.ruin_ap < cost:
        return state, [f"Not enough Ruin AP to rest (need {cost})."]

    events: list[str] = [f"Party rests at camp (-{cost} Ruin AP, +{heal} HP)."]
    updated_units: list[Unit] = []
    for u in state.units:
        if u.side == "ally":
            eff_max_hp = effective_stat(u, "max_hp", state.scars_db)
            new_hp = min(eff_max_hp, u.hp + heal)
            updated_units.append(replace(u, hp=new_hp))
        else:
            updated_units.append(u)

    new_state = replace(
        state,
        units=updated_units,
        ruin_ap=state.ruin_ap - cost,
        log=[*state.log, *events],
    )
    return new_state, events


def descend(
    state: GameState, next_encounter_id: str | None = None
) -> tuple[GameState, list[str]]:
    cost = _rule(state, "descend_ap_cost")
    if state.ruin_ap < cost:
        return state, [f"Not enough Ruin AP to descend (need {cost})."]

    remaining_scars: dict[str, int] = {}
    expired: set[str] = set()
    for scar_id, rooms_left in state.scars.items():
        if rooms_left == 0:
            remaining_scars[scar_id] = 0
        elif rooms_left - 1 > 0:
            remaining_scars[scar_id] = rooms_left - 1
        else:
            expired.add(scar_id)

    events: list[str] = []
    for scar_id in sorted(expired):
        name = state.scars_db.get(scar_id, {}).get("name", scar_id)
        events.append(f"Scar faded: {name}.")

    updated_units: list[Unit] = []
    for u in state.units:
        u_scars = [s for s in u.scars if s not in expired]
        if u.side == "ally":
            temp = replace(u, scars=u_scars, acted=False)
            eff_max_ap = effective_stat(temp, "max_ap", state.scars_db)
            updated_units.append(replace(temp, ap=eff_max_ap))
        else:
            updated_units.append(replace(u, scars=u_scars))

    next_depth = state.depth + 1
    encounter_id = state.encounter_id
    terrain = list(state.terrain)
    if next_encounter_id is not None:
        enc = next(
            (e for e in state.encounters_db if e["id"] == next_encounter_id),
            None,
        )
        if enc is not None:
            encounter_id = enc["id"]
            next_depth = int(enc["depth"])
            terrain = list(enc["terrain"])

    events.append(f"Party descends to depth {next_depth} (-{cost} Ruin AP).")

    new_state = replace(
        state,
        phase="COMBAT",
        encounter_id=encounter_id,
        depth=next_depth,
        terrain=terrain,
        units=updated_units,
        round_num=1,
        ruin_ap=state.ruin_ap - cost,
        scars=remaining_scars,
        current_scene=None,
        log=[*state.log, *events],
    )
    return new_state, events


def apply_scene_choice(
    state: GameState, scene_id: str, choice_key: str
) -> tuple[GameState, list[str]]:
    scene = state.scenes_db.get(scene_id)
    if scene is None:
        return state, [f"Unknown scene: {scene_id}"]

    choice = next(
        (c for c in scene.get("choices", []) if str(c.get("key")) == str(choice_key)),
        None,
    )
    if choice is None:
        return state, [f"Invalid choice '{choice_key}' for scene '{scene_id}'."]

    effects = choice.get("effects", {})
    ruin_ap = state.ruin_ap
    factions = dict(state.factions)
    inventory = list(state.inventory)
    units = list(state.units)
    events: list[str] = [f"Choice: {choice['label']}"]

    if "ruin_ap" in effects:
        delta = int(effects["ruin_ap"])
        ruin_ap = max(0, ruin_ap + delta)
        events.append(f"Ruin AP {delta:+d} (now {ruin_ap}).")

    if "factions" in effects:
        for fac_id, delta in effects["factions"].items():
            factions[fac_id] = factions.get(fac_id, 0) + int(delta)
            events.append(f"Faction {fac_id} {int(delta):+d} (now {factions[fac_id]}).")

    if "inventory" in effects:
        items = list(effects["inventory"])
        inventory.extend(items)
        events.append(f"Received: {', '.join(items)}.")

    if "hp" in effects:
        hp_delta = int(effects["hp"])
        updated_units: list[Unit] = []
        for u in units:
            if u.side == "ally" and u.hp > 0:
                eff_max_hp = effective_stat(u, "max_hp", state.scars_db)
                new_hp = max(0, min(eff_max_hp, u.hp + hp_delta))
                updated_units.append(replace(u, hp=new_hp))
            else:
                updated_units.append(u)
        units = updated_units
        events.append(f"Party HP {hp_delta:+d}.")

    next_scene = choice.get("next_scene")
    next_phase = "DIALOGUE" if next_scene is not None else "CAMP"

    cur_state = replace(
        state,
        phase=next_phase,
        ruin_ap=ruin_ap,
        factions=factions,
        inventory=inventory,
        units=units,
        current_scene=next_scene,
        log=[*state.log, *events],
    )

    if "scars" in effects:
        for scar_id in effects["scars"]:
            cur_state, scar_events = apply_scar(cur_state, scar_id)
            events.extend(scar_events)

    return cur_state, events
