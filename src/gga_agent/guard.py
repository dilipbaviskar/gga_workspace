"""Phase 2.5 guards, both off by default (GGA_ANTIREPEAT / GGA_RECOVERY).

AntiRepeat: per-game ring of the last decisions with the frame change each caused;
bans options that provably do nothing (useless repeats, dominant-option+stuck loops,
wait-share limiter) through the same mask the policy already honours for refusals.
Also owns the brief-derived exploration pool used while stuckness persists.

MenuRecovery: generic restart/menu handling with no game knowledge. Fires on a
static screen or a two-screen perceptual-hash bounce, then walks a script one
action per turn: remembered winner -> brief-derived keys/clicks -> a centre-out
12x8 click sweep (outer 3% skipped, mouse briefs only) -> Enter/Space/Escape.
Remembers what worked per game, cools down >= 20 turns, hands back after 3 dry
fires. Script turns are budgeted (<= 25% of any trailing 40 decisions, then an
exponential 20 -> 40 -> 80 cooldown), every 3rd script-cycle turn is left to the
model (a big frame change aborts the script), and frames the script produced do
not feed the static counter.
"""
from __future__ import annotations
import hashlib
import random
import re
from collections import Counter, deque

import numpy as np

from gga.protocol import Action

from . import config
from .action_space import parse_controls
from .stuck import thumb

SWEEP_COLS, SWEEP_ROWS, SWEEP_MARGIN = 12, 8, 0.03
RECOVERY_COOLDOWN = 20
RECOVERY_MAX_FIRES = 3
RECOVERY_HANDBACK_COOLDOWN = 200   # long cooldown after handing back to the model
BOUNCE_TURNS = 6
CHANGE_EPS = 4.0          # "substantial" frame change that ends a recovery script
INTERLEAVE = 3            # every 3rd script-cycle turn is left to the model
BUDGET_WINDOW = 40        # trailing decision window for the script budget
BUDGET_SHARE = 0.25       # script-owned turns must stay <= this share of the window
BUDGET_COOLDOWNS = (20, 40, 80)   # exponential backoff when the budget is exceeded
STATIC_MODEL_HISTORY = 5  # model picks inspected by the static-trigger suppression
STATIC_DELTA_WINDOW = 8   # recent per-step deltas inspected by the turn-based suppression
CENTRE_CELLS = [(0.5, 0.5), (0.5, 1 / 3), (0.5, 2 / 3), (1 / 3, 0.5), (2 / 3, 0.5),
                (1 / 3, 1 / 3), (1 / 3, 2 / 3), (2 / 3, 1 / 3), (2 / 3, 2 / 3)]
FALLBACK_KEYS = ('Enter', 'Space', 'Escape')


def opt_type(name: str) -> str:
    """Decision-record type for telemetry and metrics."""
    if name.startswith('opener '):
        return 'opener'
    if name.startswith('explore '):
        return 'explore'
    if name.startswith('recover'):
        return 'recover'
    if name == 'wait':
        return 'wait'
    if name.startswith('burst '):
        return 'burst'
    if name.startswith('tap '):
        return 'tap'
    if name.startswith('hold '):
        return 'hold'
    if name.startswith('aim and hold'):
        return 'aim'
    if name.startswith('hover '):
        return 'hover'
    if name.startswith('right click'):
        return 'right click'
    if name.startswith('click '):
        return 'click'
    return 'other'


def frame_thumb(jpeg: bytes):
    return thumb(jpeg)


def frame_delta(prev, cur) -> float:
    return float(np.abs(cur - prev).mean()) if prev is not None else 0.0


def phash(arr) -> str:
    """Tiny perceptual hash: 16x9 grayscale, thresholded at its own mean."""
    small = np.asarray(arr[::4, ::4], dtype=np.float32)          # 16x9 from the 64x36 thumb
    bits = (small > small.mean()).astype(np.uint8).tobytes()
    return hashlib.md5(bits).hexdigest()[:12]


# --------------------------------------------------------------------------- anti-repeat

class AntiRepeat:
    """Ring of recent option decisions + temporary ban mask + stuck exploration."""

    def __init__(self, seed: int = 0):
        self.rng = random.Random(seed)
        self.ring: deque = deque(maxlen=24)
        self.bans: dict = {}                # option name -> {'until': step, 'reason': str}
        self.ban_counts: dict = {}          # option name -> times it has been banned (doubling)
        self.pending = None                 # last ring entry awaiting its next-frame delta
        self.prev_thumb = None
        self.display_names: list = []
        self.explore_pool: list = []
        self.brief_text = ''
        self._step = 0
        self.last_events: list = []

    # ------------------------------------------------------------- per game
    def new_game(self, display_names, specs: dict, text: str):
        """display_names: policy-visible option names; specs: display name -> option spec."""
        self.ring.clear()
        self.bans.clear()
        self.ban_counts.clear()
        self.pending = None
        self.prev_thumb = None
        self.display_names = list(display_names)
        self.brief_text = text or ''
        self.explore_pool = self._build_pool(text, specs)
        self.last_events = []

    def _build_pool(self, text: str, specs: dict) -> list:
        """Brief-derived exploration candidates (display names), deduped."""
        info = parse_controls(text)
        pool = []

        def add(name):
            if name in self.display_names and name not in pool:
                pool.append(name)

        for k in info['keys']:
            add(f'hold {k}')
            add(f'tap {k}')
        for k in ('Space', 'Enter'):
            add(f'hold {k}')
            add(f'tap {k}')
        clicks = [(n, (s.get('fx'), s.get('fy'))) for n, s in specs.items()
                  if n.startswith('click ') and s.get('fx') is not None]
        for cx, cy in CENTRE_CELLS:
            if clicks:
                best = min(clicks, key=lambda nf: abs(nf[1][0] - cx) + abs(nf[1][1] - cy))[0]
                add(best)
        return pool

    # ------------------------------------------------------------- per step
    def observe(self, cur_thumb, is_stuck: bool):
        """Feed the current frame. Returns guard events (ban / wait_share / decay)."""
        self._step += 1
        delta = frame_delta(self.prev_thumb, cur_thumb)
        self.prev_thumb = cur_thumb
        events = []
        if self.pending is not None and self.pending.get('delta') is None:
            self.pending['delta'] = delta
        # substantial change halves every active ban ("decaying when the game state changes")
        if delta > config.BAN_DECAY_EPS:
            for name, b in self.bans.items():
                left = b['until'] - self._step
                if left > 1:
                    b['until'] = self._step + max(1, left // 2)
                    events.append({'kind': 'ban_decay', 'option': name, 'step': self._step})
        events += self._evaluate()
        self.last_events = events
        return events

    def record(self, name: str, is_stuck: bool):
        """A policy/explore decision was made: queue it for next step's delta."""
        self.pending = {'name': name, 'type': opt_type(name), 'delta': None, 'stuck': bool(is_stuck)}
        self.ring.append(self.pending)

    def _window(self, n: int) -> list:
        return list(self.ring)[-n:]

    def _evaluate(self) -> list:
        events = []
        n_rep = config.REPEAT_N
        if len(self.ring) >= n_rep:
            tail = self._window(n_rep)
            if len({e['name'] for e in tail}) == 1:
                deltas = [e['delta'] for e in tail if e['delta'] is not None]
                if deltas and sum(deltas) / len(deltas) < config.REPEAT_EPS:
                    events += self._ban(tail[-1]['name'], 'repeat_stale')
        w = config.WAIT_WINDOW
        if len(self.ring) >= w:
            win = self._window(w)
            counts = Counter(e['name'] for e in win)
            top_name, top_n = counts.most_common(1)[0]
            stuck_n = sum(1 for e in win if e['stuck'])
            if top_n / w >= config.DOMINANT_SHARE and stuck_n >= config.STUCK_BAN_COUNT:
                events += self._ban(top_name, 'dominant_stuck')
            # wait limiter: suppressed when non-wait actions also see ~no change
            # (turn-based game or a brief that says to wait)
            if sum(1 for e in win if e['name'] == 'wait') / w >= config.WAIT_SHARE \
                    and self._has_action_options() and not self._turn_based() \
                    and not self._brief_says_wait():
                events += self._ban('wait', 'wait_share')
        return events

    def _brief_says_wait(self) -> bool:
        """The brief itself asks for waiting/patience -> never ban wait."""
        return bool(re.search(r'\bwait\b', self.brief_text.lower()))

    def _has_action_options(self) -> bool:
        return any(opt_type(n) in ('hold', 'tap', 'burst', 'click', 'aim', 'hover', 'right click')
                   for n in self.display_names)

    def _turn_based(self) -> bool:
        deltas = [e['delta'] for e in self.ring if e['name'] != 'wait' and e['delta'] is not None]
        return bool(deltas) and sum(deltas) / len(deltas) < config.REPEAT_EPS

    def _ban(self, name: str, reason: str) -> list:
        if name not in self.display_names:
            return []
        active = self.active_mask()
        prospective = active | {name}
        if len(self.display_names) - len(prospective) < config.MIN_OPTIONS:
            return [{'kind': 'ban_skipped', 'option': name, 'reason': reason,
                     'step': self._step, 'detail': f'would leave < {config.MIN_OPTIONS} unmasked'}]
        count = self.ban_counts.get(name, 0)
        self.ban_counts[name] = count + 1
        ttl = min(config.BAN_MAX, config.BAN_TURNS * (2 ** count))
        self.bans[name] = {'until': self._step + ttl, 'reason': reason}
        return [{'kind': 'ban', 'option': name, 'reason': reason,
                 'ttl': ttl, 'step': self._step}]

    def active_mask(self) -> set:
        """Option names currently banned (expired entries are dropped)."""
        for name in [n for n, b in self.bans.items() if b['until'] <= self._step]:
            del self.bans[name]
        return set(self.bans)

    def maybe_explore(self, masked: set):
        """With GGA_EXPLORE_P probability while the last GGA_STUCK_BAN_COUNT
        decisions in a row all saw a stuck flag, pick uniformly from the
        brief-derived pool. Returns a display name or None."""
        stuck_run = 0
        for e in reversed(self.ring):
            if not e['stuck']:
                break
            stuck_run += 1
        if stuck_run < config.STUCK_BAN_COUNT:
            return None
        candidates = [n for n in self.explore_pool if n not in masked]
        if not candidates:
            return None
        if self.rng.random() >= config.EXPLORE_P:
            return None
        return self.rng.choice(candidates)


# --------------------------------------------------------------------------- menu recovery

def brief_actions(text: str) -> list:
    """Ordered recovery actions implied by the brief's own words.
    Each item is ('key', name) or ('click', fx, fy)."""
    low = text.lower()
    acts = []

    def add(item):
        if item not in acts:
            acts.append(item)

    if re.search(r'press\s+[' + "'\"]?r['\"]?", low) or 'restart' in low or 'play again' in low:
        add(('key', 'r'))
    if 'any key' in low:
        add(('key', 'Space'))
        add(('key', 'Enter'))
    if re.search(r'\bok\b', low) or 'continue' in low or 'retry' in low:
        add(('key', 'Enter'))
    if 'play' in low or 'start' in low:
        add(('click', 0.5, 0.5))
        add(('click', 0.5, 1 / 3))
        add(('click', 0.5, 2 / 3))
    return acts


def sweep_cells():
    """12x8 uniform grid inside the outer 3% margin, centre-out: middle rows first,
    and within each row the columns nearest the centre first."""
    cells = []
    for r in range(SWEEP_ROWS):
        fy = SWEEP_MARGIN + (r + 0.5) / SWEEP_ROWS * (1 - 2 * SWEEP_MARGIN)
        for c in range(SWEEP_COLS):
            fx = SWEEP_MARGIN + (c + 0.5) / SWEEP_COLS * (1 - 2 * SWEEP_MARGIN)
            cells.append((fx, fy))
    cells.sort(key=lambda p: (abs(p[1] - 0.5), abs(p[0] - 0.5)))
    return cells


class MenuRecovery:
    """One recovery path: detect static/bounce screens, run a remembered->brief->
    sweep->fallback script one action per turn."""

    def __init__(self):
        self.reset()

    def reset(self):
        """New game: forget the screen history, the script and the remembered winner."""
        self.still = 0
        self.hashes = deque(maxlen=BOUNCE_TURNS)
        self.prev_delta = None
        self.brief = []
        self.mouse = False             # parse_controls(brief)['mouse'] at set_brief
        self.memory = {}               # action label -> spec, per game
        self.active = False
        self.triggered = False
        self.trigger_kind = None         # 'static' | 'bounce' | None
        self.script = []
        self.i = 0
        self.just_fired = False        # an action went out last step; judge its effect now
        self.last_label = None
        self.cooldown_until = -1
        self.fires = 0
        self.script_turns = 0          # observes while a script runs (interleave counter)
        self.model_pending = False     # the model decided during a script; judge its delta next
        self.model_recent = deque(maxlen=STATIC_MODEL_HISTORY)
        self.delta_hist = deque(maxlen=STATIC_DELTA_WINDOW)
        self.sources = deque(maxlen=BUDGET_WINDOW)   # decision sources, for the script budget
        self.max_script_share = 0.0
        self.budget_level = 0
        self.budget_until = -1
        self.events = []

    def set_brief(self, text: str):
        self.brief = brief_actions(text)
        self.mouse = bool(parse_controls(text)['mouse'])

    # ------------------------------------------------------------- agent feedback
    def note_source(self, source: str):
        """The agent reports who owned the last decision (model/script/guard/
        explore/skip); feeds the script budget and the max script-share stat."""
        self.sources.append(source)
        if len(self.sources) == BUDGET_WINDOW:
            share = sum(s == 'script' for s in self.sources) / BUDGET_WINDOW
            if share > self.max_script_share:
                self.max_script_share = share

    def note_model_choice(self, name: str):
        """A policy-chosen option name; feeds the static-trigger suppression."""
        self.model_recent.append(name)

    def note_model_turn(self):
        """The model decided while a script was active: the next observed delta
        is the model pick's effect — it can abort the script, and it must not be
        claimed by the pending script action's success check."""
        if self.active:
            self.just_fired = False
            self.model_pending = True

    # ------------------------------------------------------------- detection
    def observe(self, delta, ph, is_stuck: bool, turn: int, script_owned: bool = False):
        """Feed frame stats each step. Returns nothing; agent polls wants_action().
        self.events accumulates until the agent drains it (observe + action both
        append; the agent clears after writing so no event is lost).
        script_owned: the observed frame was produced by a script action — it
        must not feed the static-screen counter (the stuck counter is handled
        agent-side via StuckDetector.update(count=False))."""
        self.prev_delta = delta
        if delta is not None:
            self.delta_hist.append(delta)
        was_model = self.model_pending
        self.model_pending = False
        if was_model and self.active and delta is not None and delta >= CHANGE_EPS:
            # the model's interleave pick moved the screen: the game is alive,
            # so the script is pointless — abort it (winner stays remembered)
            self._abort(turn)
        if delta is not None and delta < config.STUCK_THRESHOLD:
            if not script_owned:
                self.still += 1
        else:
            self.still = 0
        self.hashes.append(ph)
        if self.active:
            self.script_turns += 1
        # judge the action sent on the previous step exactly once
        if self.active and self.just_fired:
            self.just_fired = False
            if delta is not None and delta >= CHANGE_EPS and len(self.hashes) >= 3 \
                    and ph != self.hashes[-3]:
                # substantial change that did not revert to the screen before last
                self.memory[self.last_label] = self._last_spec
                self.events.append({'kind': 'recovery_success', 'action': self.last_label,
                                    'turn': turn})
                self.active = False
                self.fires = 0
                self.budget_level = 0
                self.cooldown_until = turn + RECOVERY_COOLDOWN
        if self.active and self.i >= len(self.script):
            self._end_script(turn, 'exhausted')
        if not self.active and delta is not None and delta >= CHANGE_EPS:
            self.triggered, self.trigger_kind = False, None   # the screen moved: moot
        # detection (only when idle)
        if not self.active and turn > self.cooldown_until:
            if self._bouncing():
                self.triggered, self.trigger_kind = True, 'bounce'
            elif self.still >= config.STATIC_TURNS and not self._static_suppressed():
                self.triggered, self.trigger_kind = True, 'static'
        # a pending static trigger is cancelled if the screen starts looking alive
        if self.triggered and self.trigger_kind == 'static' and self._static_suppressed():
            self.triggered, self.trigger_kind = False, None

    def _static_suppressed(self) -> bool:
        """True when a 'static' screen is probably just a live game, so the static
        trigger should not fire. Two cheap checks (the simplest version of the
        AntiRepeat._turn_based heuristic — mean recent delta below the stuck
        threshold but above zero):
        (a) the last STATIC_MODEL_HISTORY model picks were all distinct hold/tap
            options — the model is varying movement keys and the screen legitimately
            looks similar between them;
        (b) the brief mentions no mouse and every recent per-step delta is small
            but non-zero — a turn-based game animating a little after each key
            press (deltas of exactly 0.0 still count as static)."""
        recent = list(self.model_recent)
        if len(recent) == STATIC_MODEL_HISTORY and len(set(recent)) == STATIC_MODEL_HISTORY \
                and all(n.startswith(('hold ', 'tap ')) for n in recent):
            return True
        if not self.mouse:
            ds = [d for d in self.delta_hist if d is not None]
            if len(ds) >= 4 and all(0.0 < d < config.STUCK_THRESHOLD for d in ds):
                return True
        return False

    def _bouncing(self) -> bool:
        h = list(self.hashes)
        return len(h) >= BOUNCE_TURNS and h[-1] != h[-2] \
            and all(h[i] == h[i - 2] for i in range(len(h) - BOUNCE_TURNS, len(h)))

    def _budget_blocked(self, turn: int) -> bool:
        """Script-owned turns must stay <= BUDGET_SHARE of the trailing decisions
        (window = up to the last BUDGET_WINDOW). The check is prospective: a script
        turn is only allowed while it would keep the share <= BUDGET_SHARE. When it
        would exceed, back off exponentially (20 -> 40 -> 80, capped) while the
        model decides; the level resets on a recovery_success."""
        if turn <= self.budget_until:
            return True
        win = list(self.sources)
        if len(win) < 4:
            return False                     # window too small to judge
        n_script = sum(1 for s in win if s == 'script')
        if (n_script + 1) <= BUDGET_SHARE * (len(win) + 1):
            return False
        cool = BUDGET_COOLDOWNS[min(self.budget_level, len(BUDGET_COOLDOWNS) - 1)]
        self.budget_level += 1
        self.budget_until = turn + cool
        self.events.append({'kind': 'recovery_budget', 'turn': turn,
                            'script_share': round(n_script / len(win), 3),
                            'cooldown': cool})
        return True

    def _end_script(self, turn: int, why: str):
        self.active = False
        self.just_fired = False
        self.i = 0
        self.script = []
        dry = self.fires >= RECOVERY_MAX_FIRES
        self.events.append({'kind': 'recovery_end', 'why': why, 'fires': self.fires,
                            'turn': turn})
        if dry:
            # hand back to the model for a long cooldown, then allow another cycle
            self.fires = 0
            self.cooldown_until = turn + RECOVERY_HANDBACK_COOLDOWN
            self.events.append({'kind': 'recovery_handback', 'turn': turn})
        else:
            self.cooldown_until = turn + RECOVERY_COOLDOWN

    def _abort(self, turn: int):
        """A model interleave turn changed the screen: the game is moving, so the
        script is pointless. Keep the remembered winner; not a dry fire."""
        self.active = False
        self.just_fired = False
        self.model_pending = False
        self.fires = 0
        self.cooldown_until = turn + RECOVERY_COOLDOWN
        self.events.append({'kind': 'recovery_abort', 'turn': turn})

    # ------------------------------------------------------------- script
    def wants_action(self, turn: int) -> bool:
        """True when this turn belongs to the recovery script. Every INTERLEAVE-th
        script-cycle turn and every budget-cooldown turn is left to the model."""
        pending = self.triggered or \
            (self.active and self.script_turns % INTERLEAVE != 0)
        if not pending:
            return False
        return not self._budget_blocked(turn)

    def _start(self):
        self.fires += 1
        self.script_turns = 0
        remembered = [(k, v) for k, v in self.memory.items()]
        # keyboard-only briefs get remembered winner + brief keys + fallbacks:
        # no click sweep (there is no mouse to sweep with)
        brief = self.brief if self.mouse else [s for s in self.brief if s[0] == 'key']
        script = []
        for label, spec in remembered + [(self._label(s), s) for s in brief]:
            if spec not in [s for _, s in script]:
                script.append((label, spec))
        if self.mouse:
            for cell in sweep_cells():
                script.append((f'click {cell[0]:.0%} {cell[1]:.0%}', ('click', *cell)))
        for k in FALLBACK_KEYS:
            script.append((f'key {k}', ('key', k)))
        self.script = script
        self.i = 0
        self.active = True
        self.triggered = False
        self.trigger_kind = None
        self.events.append({'kind': 'recovery_start', 'fires': self.fires})

    @staticmethod
    def _label(spec):
        return spec[1] if spec[0] == 'key' else f'click {spec[1]:.0%} {spec[2]:.0%}'

    def action(self, obs, w: int, h: int):
        """Next script action as (Action, label). None when nothing is running."""
        if not self.active:
            if not self.triggered:
                return None
            self._start()
        if self.i >= len(self.script):
            return None
        label, spec = self.script[self.i]
        self.i += 1
        self.last_label, self._last_spec = label, spec
        self.just_fired = True
        if spec[0] == 'key':
            return Action('press_key', {'key': spec[1]}), f'recover {label}'
        fx, fy = spec[1], spec[2]
        return Action('click', {'x': round(fx * (w - 1)), 'y': round(fy * (h - 1))}), \
            f'recover click {fx:.0%} {fy:.0%}'
