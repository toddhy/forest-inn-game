from __future__ import annotations

import msvcrt

_ARROW_MAP: dict[str, str] = {
    "H": "UP",
    "P": "DOWN",
    "K": "LEFT",
    "M": "RIGHT",
}

_DIRECT_KEYS: set[str] = {
    "m",
    "k",
    "p",
    "e",
    "q",
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
}


def read_key() -> str:
    """Block until a key is pressed and return a normalized key string.

    Normalized values:
    - Arrow keys: ``"UP"``, ``"DOWN"``, ``"LEFT"``, ``"RIGHT"``
    - Control keys: ``"ENTER"``, ``"TAB"``
    - Action/menu keys: ``"m"``, ``"k"``, ``"p"``, ``"e"``, ``"q"``, ``"1"``-``"9"``
    """
    while True:
        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):
            ext = msvcrt.getwch()
            if ext in _ARROW_MAP:
                return _ARROW_MAP[ext]
            continue
        if ch in ("\r", "\n"):
            return "ENTER"
        if ch == "\t":
            return "TAB"
        lower = ch.lower()
        if lower in _DIRECT_KEYS:
            return lower
