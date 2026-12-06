from __future__ import annotations
from typing import Protocol


class Policy(Protocol):
    name: str

    def new_game(self, options: dict, info: dict) -> None: ...

    def choose(self, obs, options: dict, ctx: dict) -> tuple[str, float]:
        """Pick one key of `options`. ctx: previous_action (str), bad (set of refused option names).
        Returns (option_name, confidence 0..1)."""
