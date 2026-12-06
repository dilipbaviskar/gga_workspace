"""Control-aware option builder for the Drex Max starter (at most 255 options).

Replaces the starter's fixed KEYS + 15x13 GRID. Call build_options() once per game
(when a new game is detected) with obs.info['controls'] + obs.info['description'].
Every option is a name -> spec dict; to_action() turns a chosen spec into an Action.
Only tools and key names that exist in gga.protocol are used.
"""
from __future__ import annotations
import re
from gga.protocol import Action

MAX_SLOTS = 255
ARROWS = ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight']
BASE_KEYS = ['Space', 'Enter', 'Escape', *ARROWS, 'w', 'a', 's', 'd', 'Shift']
NAMED_WORDS = {'space': 'Space', 'enter': 'Enter', 'return': 'Enter', 'escape': 'Escape', 'esc': 'Escape',
               'shift': 'Shift', 'ctrl': 'Control', 'control': 'Control', 'tab': 'Tab',
               'backspace': 'Backspace'}


def parse_controls(text: str) -> dict:
    """What the brief says about input. Deliberately generous: a missing mention never removes
    the basic keys or a small click grid (hidden games' briefs may be incomplete)."""
    low = text.lower()
    keys: list[str] = []

    def add(k):
        if k not in keys:
            keys.append(k)
    if 'wasd' in low:
        for k in 'wasd':
            add(k)
    if 'arrow' in low:
        for k in ARROWS:
            add(k)
    for word, name in NAMED_WORDS.items():
        if re.search(rf'\b{word}\b', low):
            add(name)
    for m in re.finditer(r"['\"]([A-Za-z0-9])['\"]", text):          # quoted: press 'R'
        add(m.group(1).lower())
    for m in re.finditer(r'\b(?i:press|hold|tap)\s+([A-Z])\b', text):             # Press R to restart
        add(m.group(1).lower())
    for m in re.finditer(r'\b[A-Z](?:\s*(?:,|/|\bor\b|\band\b)\s*[A-Z]\b)+', text):   # Q, W, E or R
        for ch in re.findall(r'[A-Z]', m.group(0)):
            add(ch.lower())
    mouse_words = ('mouse', 'click', 'drag', 'cursor', 'hover', 'aim', 'pointer', 'tap')
    return {
        'keys': keys,
        'mouse': any(w in low for w in mouse_words),
        'right_click': bool(re.search(r'right[- ](?:mouse )?(?:click|button)|right mouse', low)),
        'hold_mouse': bool(re.search(r'hold[^.]{0,30}(?:left |mouse )[^.]{0,20}(?:button|click)|hold the mouse|continuously', low)),
        'hover_key': 'hover' in low and bool(keys),
        'drag': 'drag' in low,
        'scroll': 'scroll' in low or 'wheel' in low,
        'any_key': 'any key' in low,
    }


def best_grid(n: int, aspect: float = 16 / 10) -> tuple[int, int]:
    """(cols, rows) with cols*rows <= n, as many cells as fit, closest to the screen's aspect ratio."""
    best, best_key = (1, 1), (-1, 0.0)
    for rows in range(1, n + 1):
        cols = n // rows
        if cols == 0:
            break
        key = (cols * rows, -abs(cols / rows - aspect))
        if key > best_key:
            best, best_key = (cols, rows), key
    return best


def _cells(cols, rows):
    return [((c + 0.5) / cols, (r + 0.5) / rows) for r in range(rows) for c in range(cols)]


BASIC_GRID = 195           # starter's 15x13 click grid
TAP_MS = 90                # tap: press and release quickly (jump, fire, confirm)
BURST_MS = 400             # burst: hold a movement combo ~2 grid points, then release


def build_options(text: str, width: int = 1600, height: int = 1000, max_slots: int = MAX_SLOTS,
                  mode: str = 'full', macros: bool = True) -> dict:
    info = parse_controls(text)
    aspect = width / height
    opts: dict[str, dict] = {'wait': {'kind': 'wait'}}

    # 1) keys: brief's keys first, then the basics, as single holds
    ordered = list(dict.fromkeys([*info['keys'], *BASE_KEYS]))
    for k in ordered:
        opts[f'hold {k}'] = {'kind': 'keys', 'keys': [k]}
    if mode == 'basic':
        # starter-equivalent: singles + a plain click grid, no combos or mouse macros
        cols, rows = best_grid(min(BASIC_GRID, max_slots - len(opts)), aspect)
        for fx, fy in _cells(cols, rows):
            opts[f'click {fx:.0%} {fy:.0%}'] = {'kind': 'click', 'fx': fx, 'fy': fy}
        return dict(list(opts.items())[:max_slots])
    # 2) combos: diagonals + movement-with-Space, only for keys the game uses
    arrows_in = all(a in ordered for a in ARROWS)
    wasd_in = all(k in ordered for k in 'wasd')
    if arrows_in:
        for v in ('ArrowUp', 'ArrowDown'):
            for h in ('ArrowLeft', 'ArrowRight'):
                opts[f'hold {v} and {h}'] = {'kind': 'keys', 'keys': [v, h]}
        for k in ('ArrowLeft', 'ArrowRight'):
            opts[f'hold {k} and Space'] = {'kind': 'keys', 'keys': [k, 'Space']}
    if wasd_in:
        for v in 'ws':
            for h in 'ad':
                opts[f'hold {v} and {h}'] = {'kind': 'keys', 'keys': [v, h]}
        for k in 'ad':
            opts[f'hold {k} and Space'] = {'kind': 'keys', 'keys': [k, 'Space']}
    # 3) extra letters the brief names (already added as singles); add a few generic ones only if no keys found
    if not info['keys']:
        for k in 'zxcqerf':
            opts.setdefault(f'hold {k}', {'kind': 'keys', 'keys': [k]})

    # 4) mouse macros, coarse grids so they stay cheap
    if info['right_click']:
        for fx, fy in _cells(*best_grid(30, aspect)):
            opts[f'right click {fx:.0%} {fy:.0%}'] = {'kind': 'rclick', 'fx': fx, 'fy': fy}
    if info['hold_mouse']:        # aim + hold left button (fire / paint) until the next turn
        for fx, fy in _cells(*best_grid(48, aspect)):
            opts[f'aim and hold left button {fx:.0%} {fy:.0%}'] = {'kind': 'aimhold', 'fx': fx, 'fy': fy}
    if info['hover_key']:         # hover a spot, press a build/ability key there
        letters = [k for k in info['keys'] if len(k) == 1][:4]
        for k in letters:
            for fx, fy in _cells(*best_grid(12, aspect)):
                opts[f'hover {fx:.0%} {fy:.0%} then press {k}'] = {'kind': 'hoverkey', 'fx': fx, 'fy': fy, 'key': k}

    # 4b) timed macros (full mode only): the agent replies skip while the program still runs,
    # so one decision buys several grid points of committed motion. Taps for every key we
    # already offer as a hold; bursts for the directional combos from section 2.
    if macros:
        for k in ordered:
            opts[f'tap {k}'] = {'kind': 'timed', 'keys': [k], 'ms': TAP_MS}
        burst_combos = []
        if arrows_in:
            burst_combos += [['ArrowUp'], ['ArrowDown'], ['ArrowLeft'], ['ArrowRight'],
                             ['ArrowUp', 'ArrowLeft'], ['ArrowUp', 'ArrowRight'],
                             ['ArrowDown', 'ArrowLeft'], ['ArrowDown', 'ArrowRight'],
                             ['ArrowLeft', 'Space'], ['ArrowRight', 'Space']]
        if wasd_in:
            burst_combos += [['w'], ['s'], ['a'], ['d'],
                             ['w', 'a'], ['w', 'd'], ['s', 'a'], ['s', 'd'],
                             ['a', 'Space'], ['d', 'Space']]
        for keys_ in burst_combos:
            opts[f"burst {' and '.join(keys_)}"] = {'kind': 'timed', 'keys': keys_, 'ms': BURST_MS}

    # 5) plain left-click grid gets everything left, never fewer than a 6x4 menu grid
    remaining = max(24, max_slots - len(opts))
    if not info['mouse']:                 # keyboard-only brief: keep just a menu-sized grid, fewer options = cleaner choice
        remaining = min(remaining, 40)
    cols, rows = best_grid(remaining, aspect)
    for fx, fy in _cells(cols, rows):
        opts[f'click {fx:.0%} {fy:.0%}'] = {'kind': 'click', 'fx': fx, 'fy': fy}
    return dict(list(opts.items())[:max_slots])


def to_action(spec: dict, width: int, height: int) -> Action:
    px = lambda f, size: max(0, min(size - 1, round(f * (size - 1))))
    kind = spec['kind']
    if kind == 'wait':
        return Action('wait', {'duration_ms': 1, 'release_inputs': True})
    if kind == 'keys':   # release for 50 ms so a repeated choice re-presses, then hold until the next reply
        return Action('sequence', {'steps': [{'keys': [], 'duration_ms': 50},
                                             {'keys': spec['keys'], 'duration_ms': 0}]})
    if kind == 'timed':    # hold the keys for ms, then release everything (program ends -> agent decides again)
        return Action('sequence', {'steps': [{'keys': spec['keys'], 'duration_ms': spec['ms']},
                                             {'keys': [], 'duration_ms': 0}]})
    x, y = px(spec['fx'], width), px(spec['fy'], height)
    if kind == 'click':
        return Action('click', {'x': x, 'y': y})
    if kind == 'rclick':
        return Action('click', {'x': x, 'y': y, 'button': 'right'})
    if kind == 'aimhold':
        return Action('sequence', {'steps': [{'x': x, 'y': y, 'duration_ms': 50},
                                             {'buttons': ['left'], 'x': x, 'y': y, 'duration_ms': 0}]})
    if kind == 'hoverkey':
        return Action('sequence', {'steps': [{'x': x, 'y': y, 'duration_ms': 100},
                                             {'keys': [spec['key']], 'x': x, 'y': y, 'duration_ms': 100},
                                             {'x': x, 'y': y, 'duration_ms': 0}]})
    raise ValueError(kind)
