"""The submission Agent: harness contract + per-game state + a pluggable Policy.

Per turn: detect game boundary -> note refusals -> (opener | stuck recovery | policy) -> Action.
Any exception returns `skip` (the harness would do the same, but we also log the traceback)."""
from __future__ import annotations
import statistics
import time
import traceback
from collections import Counter, deque

from gga.protocol import Action

from . import config
from .action_space import build_options, compact_label, to_action
from .game_state import GameTracker
from .guard import AntiRepeat, MenuRecovery, frame_delta, frame_thumb, opt_type, phash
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
        if config.WARMUP and hasattr(self.policy, 'warmup'):
            try:
                t0 = time.perf_counter()
                forwards = self.policy.warmup()
                wall = time.perf_counter() - t0
                self.tel.write(event='warmup', wall_s=round(wall, 3),
                               forwards_s=[round(t, 3) for t in forwards])
                print(f'[gga_agent] warmup wall={wall:.2f}s forwards={[round(t, 2) for t in forwards]}s', flush=True)
            except Exception:
                traceback.print_exc()
                print('[gga_agent] warmup failed; continuing without it', flush=True)
        self.options: dict = {}
        self.display: dict = {}          # policy-visible name -> internal option name (identity when LABEL_STYLE=full)
        self.bad: set = set()
        self.last_choice = 'none'
        self.recovery_i = 0
        self.skip_run = 0
        self.sent_tool = ''
        self.ar = AntiRepeat(config.SEED) if config.ANTIREPEAT else None
        self.menu_rec = MenuRecovery() if config.RECOVERY else None
        self._prev_thumb = None
        self._last_source = None                          # decision source of the previous step
        self._src_counts = Counter()                      # per-game decision sources (recovery_summary)
        self._src_window = deque(maxlen=40)
        self._max_script_share = 0.0
        self._decision_ms: deque = deque(maxlen=8)   # GGA_BURST_AUTO rolling window, reset per game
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
                                     max_slots=config.MAX_OPTIONS, mode=config.OPTIONS,
                                     macros=config.MACROS, burst_ms=config.BURST_MS,
                                     prune=config.PRUNE, grid_style=config.GRID_STYLE,
                                     click_floor=config.CLICK_FLOOR)
        if config.LABEL_STYLE == 'compact':
            self.display = {compact_label(k): k for k in self.options}
        else:
            self.display = {k: k for k in self.options}
        self.bad, self.last_choice, self.recovery_i = set(), 'none', 0
        self.skip_run = 0
        self._decision_ms.clear()
        self._last_source = None
        self._src_counts.clear()
        self._src_window.clear()
        self._max_script_share = 0.0
        self.stuck.reset()
        self._prev_thumb = None
        if self.ar is not None:
            self.ar.new_game(list(self.display),
                             {d: self.options[i] for d, i in self.display.items()}, text)
        if self.menu_rec is not None:
            self.menu_rec.reset()
            self.menu_rec.set_brief(text)
        if config.LOG:
            counts = {}
            for n in self.options:
                t = opt_type(n)
                counts[t] = counts.get(t, 0) + 1
            self.tel.write(event='options', game=self.tracker.game_index, counts=counts,
                           n_options=len(self.options))
        self.policy.new_game({d: self.options[i] for d, i in self.display.items()}, info)

    def _write_source_summary(self, game):
        """Per-game decision-source summary (event='recovery_summary'): who owned
        each turn and the worst script share seen in any full 40-turn window."""
        total = sum(self._src_counts.values())
        if not total:
            return
        counts = {k: self._src_counts[k] for k in ('model', 'script', 'guard', 'explore', 'skip')
                  if self._src_counts[k]}
        self.tel.write(event='recovery_summary', game=game, decisions=total,
                       sources=counts,
                       shares={k: round(v / total, 4) for k, v in counts.items()},
                       max_script_share_40=round(self._max_script_share, 4))

    def _burst_override_ms(self):
        """GGA_BURST_AUTO: burst hold = rolling median of the last 8 decision latencies,
        clamped to [300, 1500] ms. None until the first decision lands (spec ms is used)."""
        if not self._decision_ms:
            return None
        return min(1500.0, max(300.0, statistics.median(self._decision_ms)))

    def _note_last_action(self, obs):
        la = obs.last_action or {}
        if not la:
            return
        if la.get('notice'):                      # local runs: our reply was NOT played (timeout / exception)
            if self.sent_tool != 'skip':          # a skipped-over macro is still running: keep its name
                self.last_choice = 'none'
        elif la.get('ok') is False and self.last_choice in self.display and self.sent_tool != 'skip':
            self.bad.add(self.last_choice)        # refused: never pick it again this game
            self.last_choice = f'{self.last_choice} (refused)'

    def _opener(self, obs, turn):
        opener = OPENING[turn - 1]
        if opener == 'click':
            w, h = obs.info.get('width', 1600), obs.info.get('height', 1000)
            return Action('click', {'x': (w - 1) // 2, 'y': (h - 1) // 2}), 'opener click'
        return Action('press_key', {'key': opener}), f'opener {opener}'

    def _recover(self, obs):
        """Returns (Action, label, source). With GGA_RECOVERY=1 the MenuRecovery
        script is the only recovery path; its turns are source='script' (the
        idle wait fallback is 'guard'). With the flag off the fixed RECOVERY
        cycle runs and is 'guard' too."""
        if self.menu_rec is not None:
            w = obs.info.get('width', 1600)
            h = obs.info.get('height', 1000)
            res = self.menu_rec.action(obs, w, h)
            for ev in self.menu_rec.events:      # e.g. recovery_start from _start()
                self.tel.write(event='guard', game=self.tracker.game_index,
                               **{'turn': self.tracker.turn, **ev})
            self.menu_rec.events.clear()
            if res is not None:
                return res[0], res[1], 'script'
            return Action('wait', {'duration_ms': 1, 'release_inputs': True}), 'recover idle', 'guard'
        kind, arg = RECOVERY[self.recovery_i % len(RECOVERY)]
        self.recovery_i += 1
        self.stuck.reset()
        if kind == 'key':
            return Action('press_key', {'key': arg}), f'recover {arg}', 'guard'
        w, h = obs.info.get('width', 1600), obs.info.get('height', 1000)
        return Action('click', {'x': round(arg[0] * (w - 1)), 'y': round(arg[1] * (h - 1))}), \
            f'recover click {arg}', 'guard'

    def _step(self, obs, tools):
        t0 = time.time()
        prof = {} if config.STEP_PROF else None

        def mark(name, t1):
            if prof is not None:
                prof[name] = prof.get(name, 0.0) + (time.perf_counter() - t1) * 1e3

        t1 = time.perf_counter()
        event = self.tracker.update(obs)
        mark('tracker', t1)
        if event == 'new_game' and self._src_counts:
            self._write_source_summary(self.tracker.game_index - 1)
        if event == 'new_game' or not self.options:
            t1 = time.perf_counter()
            self._new_game(obs)
            mark('new_game', t1)
        t1 = time.perf_counter()
        self._note_last_action(obs)
        mark('note_last', t1)
        t1 = time.perf_counter()
        # a frame produced by a recovery-script action must not feed the stuck
        # counter or MenuRecovery's static counter
        script_frame = self._last_source == 'script'
        is_stuck = config.STUCK_ENABLED and self.stuck.update(obs.image, count=not script_frame)
        mark('stuck', t1)
        turn = self.tracker.turn
        w, h = obs.info.get('width', 1600), obs.info.get('height', 1000)
        guard_on = self.ar is not None or self.menu_rec is not None
        delta = ph = None
        if guard_on:
            cur = frame_thumb(obs.image)
            delta = frame_delta(self._prev_thumb, cur)
            ph = phash(cur)
            self._prev_thumb = cur
            if self.ar is not None:
                for ev in self.ar.observe(cur, is_stuck):
                    self.tel.write(event='guard', game=self.tracker.game_index, turn=turn, **ev)
            if self.menu_rec is not None:
                self.menu_rec.observe(delta, ph, is_stuck, turn, script_owned=script_frame)
                for ev in self.menu_rec.events:
                    self.tel.write(event='guard', game=self.tracker.game_index,
                                   **{'turn': turn, **ev})
                self.menu_rec.events.clear()
        conf, label = 0.0, ''
        name = ''
        source = 'model'
        opt_kind = ''
        if config.OPENER and turn <= len(OPENING):
            action, label = self._opener(obs, turn)
            opt_kind = 'opener'
            source = 'guard'                  # fixed opener, not a model decision
        elif (is_stuck and self.menu_rec is None) or \
                (self.menu_rec is not None and self.menu_rec.wants_action(turn)):
            # with GGA_RECOVERY=1 only the MenuRecovery script may take a turn;
            # is_stuck alone must not hijack control into 'recover idle' waits
            action, label, source = self._recover(obs)
            opt_kind = 'recover'
            self.skip_run = 0
        elif (config.MACROS and self.skip_run < config.SKIP_MAX
              and obs.program_left_s > config.SKIP_MIN_S
              and (obs.last_action or {}).get('ok') is not False):
            # a timed macro is still playing out: skip costs no model call and does not extend it
            action, label = Action('skip', {}), 'skip (program running)'
            opt_kind = 'skip'
            source = 'skip'
            self.skip_run += 1
        if opt_kind in ('opener', 'recover', 'skip'):
            if self.ar is not None:
                self.ar.record(label, is_stuck)
        else:
            masked = set(self.bad)
            if self.ar is not None:
                masked |= self.ar.active_mask()
            explore = self.ar.maybe_explore(masked) if self.ar is not None else None
            if explore is not None:
                name, conf = explore, 1.0
                label = f'explore {name}'
                opt_kind = 'explore'
                source = 'explore'
                self.tel.write(event='guard', game=self.tracker.game_index, turn=turn,
                               kind='explore', option=name, reason='stuck_explore')
            else:
                ctx = {'previous_action': self.last_choice, 'bad': masked}
                t1 = time.perf_counter()
                name, conf = self.policy.choose(obs, self.display, ctx)
                mark('choose', t1)
                label = name
            if config.BURST_AUTO:
                self._decision_ms.append((time.perf_counter() - t1) * 1e3)
            t1 = time.perf_counter()
            self.last_choice = name
            opt_kind = opt_kind or opt_type(name)
            action = to_action(self.options[self.display.get(name, name)], w, h,
                               burst_ms=self._burst_override_ms() if config.BURST_AUTO else None)
            mark('to_action', t1)
            if self.ar is not None:
                self.ar.record(name, is_stuck)
            self.skip_run = 0
        if self.menu_rec is not None:
            self.menu_rec.note_source(source)
            if source == 'model' and name:
                self.menu_rec.note_model_choice(name)
                if self.menu_rec.active:
                    self.menu_rec.note_model_turn()
        self._last_source = source
        self._src_counts[source] += 1
        self._src_window.append(source)
        if len(self._src_window) == 40:
            share = sum(s == 'script' for s in self._src_window) / 40
            self._max_script_share = max(self._max_script_share, share)
        used = time.time() - t0
        if used < config.REPLY_SECONDS:
            time.sleep(config.REPLY_SECONDS - used)
        used = time.time() - t0
        if used > config.STEP_SOFT_LIMIT_S:
            print(f'[gga_agent] slow decision {used:.1f}s at game {self.tracker.game_index} turn {turn}', flush=True)
        t1 = time.perf_counter()
        extra = {'prog_left_s': round(getattr(obs, 'program_left_s', 0.0) or 0.0, 3),
                 'opt_type': opt_kind, 'source': source, 'n_options': len(self.options)}
        if guard_on:
            extra['frame_delta'] = round(delta, 3) if delta is not None else None
        seq = getattr(self.policy, 'last_seq', None)
        if seq is not None:
            extra['prompt_tokens'] = seq
        self.tel.write(game=self.tracker.game_index, turn=turn, t=round(obs.elapsed_s, 2), event=event, choice=label,
                       policy=self.policy.name,
                       conf=round(conf, 3), stuck=bool(is_stuck), latency=round(used, 3), n_bad=len(self.bad),
                       last_ok=(obs.last_action or {}).get('ok'), **extra)
        mark('telemetry', t1)
        if prof is not None:
            parts = ' '.join(f'{k}={v:.1f}' for k, v in prof.items())
            print(f"[stepprof] g{self.tracker.game_index} t{turn} total={(time.time()-t0)*1e3:.1f}ms {parts}", flush=True)
        action.meta.update({'choice': label, 'conf': round(conf, 3)})
        self.sent_tool = action.tool
        return action
