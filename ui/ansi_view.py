from __future__ import annotations

from engine.combat import effective_stat, get_telegraph
from engine.models import GameState, Unit

RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[2m"
CYAN = "\x1b[36m"
GREEN = "\x1b[32m"
RED = "\x1b[31m"
YELLOW = "\x1b[33m"
MAGENTA = "\x1b[35m"
WHITE = "\x1b[37m"
BG_CURSOR = "\x1b[44m"
CLEAR_SCREEN = "\x1b[2J\x1b[H"


def _unit_at(units: list[Unit], x: int, y: int) -> Unit | None:
    for u in units:
        if u.hp > 0 and u.x == x and u.y == y:
            return u
    return None


def _active_unit(state: GameState) -> Unit | None:
    if state.active_uid is None:
        return None
    for u in state.units:
        if u.uid == state.active_uid:
            return u
    return None


def _render_log(log: list[str], limit: int = 5) -> list[str]:
    lines = [f"{DIM}--- Log ---{RESET}"]
    for entry in log[-limit:]:
        lines.append(f"  {entry}")
    return lines


def render_combat(state: GameState) -> str:
    active = _active_unit(state)
    lines: list[str] = [
        f"{BOLD}{CYAN}=== WAYSIDE RUINS — COMBAT (Depth {state.depth}, Round {state.round_num}) ==={RESET}",
        f"Encounter: {state.encounter_id} | Mode: {BOLD}{state.mode}{RESET} | Ruin AP: {state.ruin_ap}",
        "",
    ]

    for y, row in enumerate(state.terrain):
        rendered_row: list[str] = []
        for x, tile in enumerate(row):
            unit = _unit_at(state.units, x, y)
            if unit is not None:
                color = GREEN if unit.side == "party" else RED
                if active and unit.uid == active.uid:
                    cell = f"{BOLD}{YELLOW}{unit.glyph}{RESET}"
                else:
                    cell = f"{color}{unit.glyph}{RESET}"
            elif tile == "#":
                cell = f"{DIM}#{RESET}"
            elif tile == "^":
                cell = f"{YELLOW}^{RESET}"
            else:
                cell = "."
            if x == state.cursor_x and y == state.cursor_y:
                cell = f"{BG_CURSOR}{cell}{RESET}"
            rendered_row.append(cell)
        lines.append(" ".join(rendered_row))

    lines.append("")
    if active is not None:
        dmg = effective_stat(active, "dmg", state.scars_db)
        max_hp = effective_stat(active, "max_hp", state.scars_db)
        max_ap = effective_stat(active, "max_ap", state.scars_db)
        lines.append(
            f"Active: {BOLD}{active.name}{RESET} "
            f"HP {active.hp}/{max_hp} | AP {active.ap}/{max_ap} | DMG {dmg} | RNG {active.range_max}"
        )
    else:
        lines.append("Active: None")

    telegraph = get_telegraph(state, state.active_uid, state.cursor_x, state.cursor_y, state.mode)
    lines.append(f"{CYAN}Telegraph:{RESET} {telegraph}")
    lines.append(
        f"{DIM}Keys: Arrows move cursor | M move | K strike | P push | ENTER act | TAB next unit | E end turn | Q quit{RESET}"
    )
    lines.append("")
    lines.extend(_render_log(state.log))
    return "\n".join(lines)


def render_camp(state: GameState) -> str:
    rest_heal = state.rules.get("camp_rest_heal", 4)
    rest_cost = state.rules.get("camp_rest_ap_cost", 1)
    descend_cost = state.rules.get("descend_ap_cost", 1)

    lines: list[str] = [
        f"{BOLD}{YELLOW}=== WAYSIDE INN & RUINS — CAMP (Depth {state.depth}) ==={RESET}",
        f"Ruin AP: {BOLD}{state.ruin_ap}{RESET} | Scars: {len(state.scars)} | Inventory: {', '.join(state.inventory) if state.inventory else 'empty'}",
        "",
        f"{BOLD}Party:{RESET}",
    ]
    for u in state.units:
        if u.side == "party":
            max_hp = effective_stat(u, "max_hp", state.scars_db)
            scars_str = f" [scars: {', '.join(u.scars)}]" if u.scars else ""
            lines.append(f"  {GREEN}{u.glyph}{RESET} {u.name}: HP {u.hp}/{max_hp}{scars_str}")

    if state.factions:
        lines.append("")
        lines.append(f"{BOLD}Factions:{RESET} " + ", ".join(f"{k}: {v}" for k, v in state.factions.items()))

    lines.extend(
        [
            "",
            f"{BOLD}Actions:{RESET}",
            f"  [1] Rest (+{rest_heal} HP, -{rest_cost} Ruin AP)",
            f"  [2] Descend to next depth (-{descend_cost} Ruin AP)",
            "  [Q] Save & Quit",
            "",
        ]
    )
    lines.extend(_render_log(state.log))
    return "\n".join(lines)


def render_dialogue(state: GameState) -> str:
    scene = state.scenes_db.get(state.current_scene or "")
    lines: list[str] = [
        f"{BOLD}{MAGENTA}=== WAYSIDE INN & RUINS — DIALOGUE ==={RESET}",
        "",
    ]
    if scene is None:
        lines.append(f"{RED}No active scene ({state.current_scene}).{RESET}")
        lines.append("  [Q] Quit")
    else:
        speaker = scene.get("speaker", "Unknown")
        text = scene.get("text", "")
        lines.append(f"{BOLD}{speaker}:{RESET}")
        lines.append(f"  {text}")
        lines.append("")
        lines.append(f"{BOLD}Choices:{RESET}")
        for idx, choice in enumerate(scene.get("choices", []), start=1):
            key = choice.get("key", str(idx))
            label = choice.get("label", "...")
            lines.append(f"  [{key}] {label}")
        lines.append("  [Q] Save & Quit")

    lines.append("")
    lines.extend(_render_log(state.log))
    return "\n".join(lines)


def render(state: GameState, clear: bool = True) -> str:
    """Render the current GameState as an ANSI-formatted string."""
    if state.phase == "COMBAT":
        body = render_combat(state)
    elif state.phase == "CAMP":
        body = render_camp(state)
    elif state.phase == "DIALOGUE":
        body = render_dialogue(state)
    else:
        body = f"{RED}Unknown phase: {state.phase}{RESET}"
    return (CLEAR_SCREEN + body) if clear else body
