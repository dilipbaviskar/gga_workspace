"""Game-boundary detection, using the harness's own rules (submission/agent.py docstring)."""
from __future__ import annotations

RESTART_CODES = ('reload', 'relaunch')   # game restarted from its start while elapsed_s keeps running


class GameTracker:
    def __init__(self):
        self.last_elapsed = float('inf')
        self.turn = 0            # turns since the game (re)started
        self.restarts = 0
        self.game_index = -1

    def update(self, obs) -> str:
        """Returns 'new_game', 'restart' or 'same'. Call once per observation."""
        la = obs.last_action or {}
        event = 'same'
        if obs.elapsed_s < self.last_elapsed or (obs.elapsed_s == self.last_elapsed and not la):
            self.turn, self.restarts, event = 0, 0, 'new_game'
            self.game_index += 1
        elif self.restarts < 2 and any(d.get('code') in RESTART_CODES for d in (la.get('dropped') or [])):
            self.turn, event = 0, 'restart'
            self.restarts += 1
        self.last_elapsed = obs.elapsed_s
        self.turn += 1
        return event
