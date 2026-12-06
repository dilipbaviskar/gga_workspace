"""No-model fallback: holds the first direction key the brief names. Lets the whole pipeline run locally
(no GPU, no Drex) and doubles as a floor to beat."""
from __future__ import annotations


class ScriptedPolicy:
    name = 'scripted'

    def new_game(self, options, info):
        self.order = [n for n in ('hold ArrowRight', 'hold d', 'hold Space', 'hold ArrowUp') if n in options] or ['wait']
        self.i = 0

    def choose(self, obs, options, ctx):
        good = [n for n in self.order if n not in ctx['bad']] or ['wait']
        return good[0], 1.0
