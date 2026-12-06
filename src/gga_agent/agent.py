"""The submission Agent: harness contract + per-game state + a pluggable Policy.

Per turn: detect game boundary -> note refusals -> (opener | stuck recovery | policy) -> Action.
Any exception returns `skip` (the harness would do the same, but we also log the traceback)."""
from __future__ import annotations
import time
import traceback

from gga.protocol import Action

from . import config
from .action_space import build_options, to_action
from .game_state import GameTracker
from .policies import make_policy
from .stuck import RECOVERY, StuckDetector
from .telemetry import Telemetry

OPENING = ('Space', 'Enter', 'click')            # same opener as the dataset template


class Agent:
    def __init__(self):
        self.tracker = GameTracker()
        self.policy = make_policy(config.POLICY)
        self.stuck = StuckDetector(config.STUCK_THRESHOLD, config.STUCK_TURNS)
        self.tel = Telemetry(config.LOG, config.LOG_DIR)
        self.options: dict = {}
        self.bad: set = set()
        self.last_choice = 'none'
        self.recovery_i = 0
        self.skip_run = 0
        self.sent_tool = ''
        print(f'[gga_agent] policy={self.policy.name} reply_seconds={config.REPLY_SECONDS}', flush=True)

    # ------------------------------------------------------------------ harness entry point
    def step(self, obs, tools):
        try:
            return self._step(obs, tools)
        except Exception:
            traceback.print_exc()
            self.sent_tool = 'skip'
            return Action('skip', {}, {'error': traceback.format_exc()[-300:]})

    # ------------------------------------------------------------------ internals
    def _new_game(self, obs):
        info = obs.info or {}
        text = f"{info.get('description', '')} {info.get('controls', '')}"
        self.options = build_options(text, info.get('width', 1600), info.get('height', 1000),
                                     mode=config.OPTIONS, macros=config.MACROS)
        self.bad, self.last_choice, self.recovery_i = set(), 'none', 0
        self.skip_run = 0
        self.stuck.reset()
        self.policy.new_game(self.options, info)

    def _note_last_action(self, obs):
        la = obs.last_action or {}
        if not la:
            return
        if la.get('notice'):                      # local runs: our reply was NOT played (timeout / exception)
            if self.sent_tool != 'skip':          # a skipped-over macro is still running: keep its name
                self.last_choice = 'none'
        elif la.get('ok') is False and self.last_choice in self.options and self.sent_tool != 'skip':
            self.bad.add(self.last_choice)        # refused: never pick it again this game
            self.last_choice = f'{self.last_choice} (refused)'

    def _opener(self, obs, turn):
        opener = OPENING[turn - 1]
        if opener == 'click':
            w, h = obs.info.get('width', 1600), obs.info.get('height', 1000)
            return Action('click', {'x': (w - 1) // 2, 'y': (h - 1) // 2}), 'opener click'
        return Action('press_key', {'key': opener}), f'opener {opener}'

    def _recover(self, obs):
        kind, arg = RECOVERY[self.recovery_i % len(RECOVERY)]
        self.recovery_i += 1
        self.stuck.reset()
        if kind == 'key':
            return Action('press_key', {'key': arg}), f'recover {arg}'
        w, h = obs.info.get('width', 1600), obs.info.get('height', 1000)
        return Action('click', {'x': round(arg[0] * (w - 1)), 'y': round(arg[1] * (h - 1))}), f'recover click {arg}'

    def _step(self, obs, tools):
        t0 = time.time()
        prof = {} if config.STEP_PROF else None

        def mark(name, t1):
            if prof is not None:
                prof[name] = prof.get(name, 0.0) + (time.perf_counter() - t1) * 1e3

        t1 = time.perf_counter()
        event = self.tracker.update(obs)
        mark('tracker', t1)
        if event == 'new_game' or not self.options:
            t1 = time.perf_counter()
            self._new_game(obs)
            mark('new_game', t1)
        t1 = time.perf_counter()
        self._note_last_action(obs)
        mark('note_last', t1)
        t1 = time.perf_counter()
        is_stuck = config.STUCK_ENABLED and self.stuck.update(obs.image)
        mark('stuck', t1)
        turn = self.tracker.turn
        w, h = obs.info.get('width', 1600), obs.info.get('height', 1000)
        conf, label = 0.0, ''
        if config.OPENER and turn <= len(OPENING):
            action, label = self._opener(obs, turn)
        elif is_stuck:
            action, label = self._recover(obs)
            self.skip_run = 0
        elif (config.MACROS and self.skip_run < config.SKIP_MAX
              and obs.program_left_s > config.SKIP_MIN_S
              and (obs.last_action or {}).get('ok') is not False):
            # a timed macro is still playing out: skip costs no model call and does not extend it
            action, label = Action('skip', {}), 'skip (program running)'
            self.skip_run += 1
        else:
            ctx = {'previous_action': self.last_choice, 'bad': self.bad}
            t1 = time.perf_counter()
            name, conf = self.policy.choose(obs, self.options, ctx)
            mark('choose', t1)
            t1 = time.perf_counter()
            self.last_choice, label = name, name
            action = to_action(self.options[name], w, h)
            mark('to_action', t1)
            self.skip_run = 0
        used = time.time() - t0
        if used < config.REPLY_SECONDS:
            time.sleep(config.REPLY_SECONDS - used)
        used = time.time() - t0
        if used > config.STEP_SOFT_LIMIT_S:
            print(f'[gga_agent] slow decision {used:.1f}s at game {self.tracker.game_index} turn {turn}', flush=True)
        t1 = time.perf_counter()
        self.tel.write(game=self.tracker.game_index, turn=turn, t=round(obs.elapsed_s, 2), event=event, choice=label,
                       policy=self.policy.name,
                       conf=round(conf, 3), stuck=bool(is_stuck), latency=round(used, 3), n_bad=len(self.bad),
                       last_ok=(obs.last_action or {}).get('ok'))
        mark('telemetry', t1)
        if prof is not None:
            parts = ' '.join(f'{k}={v:.1f}' for k, v in prof.items())
            print(f"[stepprof] g{self.tracker.game_index} t{turn} total={(time.time()-t0)*1e3:.1f}ms {parts}", flush=True)
        action.meta.update({'choice': label, 'conf': round(conf, 3)})
        self.sent_tool = action.tool
        return action
