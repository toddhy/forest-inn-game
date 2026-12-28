from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from engine.loader import load_game_data, new_run_state
from engine.models import GameState
from engine.reducer import apply_action
from persistence.save_json import DEFAULT_SAVE_PATH, load_state, save_state
from ui.ansi_view import render
from ui.input_win import read_key

DATA_DIR = Path("data")


def _load_or_new(save_path: Path = DEFAULT_SAVE_PATH) -> GameState:
    if save_path.is_file():
        return load_state(save_path)
    data = load_game_data(DATA_DIR)
    return new_run_state(data, data.encounters[0]["id"])


def _cycle_active_unit(state: GameState) -> GameState:
    allies = [u for u in state.units if u.side == "ally" and u.hp > 0]
    if not allies:
        return state
    try:
        idx = next(i for i, u in enumerate(allies) if u.uid == state.active_uid)
        nxt = allies[(idx + 1) % len(allies)]
    except StopIteration:
        nxt = allies[0]
    return replace(state, active_uid=nxt.uid, cursor_x=nxt.x, cursor_y=nxt.y)


def _move_cursor(state: GameState, dx: int, dy: int) -> GameState:
    if not state.terrain:
        return state
    max_y = len(state.terrain) - 1
    max_x = len(state.terrain[0]) - 1
    nx = max(0, min(max_x, state.cursor_x + dx))
    ny = max(0, min(max_y, state.cursor_y + dy))
    return replace(state, cursor_x=nx, cursor_y=ny)


def main() -> None:
    state = _load_or_new()

    while True:
        print(render(state), flush=True)
        key = read_key()

        if key == "q":
            saved = save_state(state)
            print(f"\nSaved to {saved}. Goodbye.")
            break

        if state.phase == "COMBAT":
            if key == "UP":
                state = _move_cursor(state, 0, -1)
            elif key == "DOWN":
                state = _move_cursor(state, 0, 1)
            elif key == "LEFT":
                state = _move_cursor(state, -1, 0)
            elif key == "RIGHT":
                state = _move_cursor(state, 1, 0)
            elif key == "m":
                state = replace(state, mode="MOVE")
            elif key == "k":
                state = replace(state, mode="STRIKE")
            elif key == "p":
                state = replace(state, mode="PUSH")
            elif key == "TAB":
                state = _cycle_active_unit(state)
            elif key == "e":
                state, _ = apply_action(state, {"type": "END_UNIT_TURN"})
            elif key == "ENTER":
                state, _ = apply_action(
                    state,
                    {"type": state.mode, "x": state.cursor_x, "y": state.cursor_y},
                )
        elif state.phase == "CAMP":
            if key == "1":
                state, _ = apply_action(state, {"type": "CAMP_REST"})
            elif key == "2":
                state, _ = apply_action(state, {"type": "CAMP_DESCEND"})
        elif state.phase == "DIALOGUE":
            if key.isdigit():
                state, _ = apply_action(state, {"type": "CHOOSE_SCENE", "choice_key": key})


if __name__ == "__main__":
    main()
