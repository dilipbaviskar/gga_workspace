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


def compact_label(name: str) -> str:
    """Shorter option name sent to the model (GGA_LABEL_STYLE=compact). Internal names and
    to_action() are unchanged; agent keeps a compact -> internal map. Only display sugar:
    'click 45% 20%' -> 'click 45 20', 'aim and hold left button 45% 20%' -> 'aim 45 20',
    'hover 45% 20% then press q' -> 'hover 45 20 q', 'right click 45% 20%' -> 'right click 45 20'.
    hold/tap/burst/wait names are already short and pass through unchanged."""
    if name.startswith('aim and hold left button '):
        return 'aim ' + name[len('aim and hold left button '):].replace('%', '')
    if name.startswith('hover ') and ' then press ' in name:
        spot, key = name[len('hover '):].rsplit(' then press ', 1)
        return f'hover {spot.replace("%", "")} {key}'
    if name.startswith('click '):
        return 'click ' + name[len('click '):].replace('%', '')
    if name.startswith('right click '):
        return 'right click ' + name[len('right click '):].replace('%', '')
    return name


def _family(name: str) -> str:
    """Trim bucket. GGA_MAX_OPTIONS keeps wait, keys/combos, timed macros and mouse macros;
    only the final plain click grid shrinks (build_options sizes it to the leftover budget).
    _trim_to_cap is the overflow safeguard for briefs whose pre-grid options alone exceed
    the cap; it drops lowest-value families first: plain clicks, then mouse grids, then
    timed taps/bursts, combos, and single holds last."""
    if name == 'wait' or name.startswith(('hold ', 'tap ', 'burst ')):
        return 'keep'
    if name.startswith(('right click', 'aim and hold', 'hover ')):
        return 'mouse'
    return 'click'


def _trim_to_cap(opts: dict, max_slots: int) -> dict:
    """Enforce max_slots by dropping lowest-priority families first (see _family), preserving
    order inside each family. Only reached when the non-click options alone exceed the cap."""
    if len(opts) <= max_slots:
        return opts
    drop_order = ('click', 'mouse', 'timed_tap', 'timed_burst', 'combo', 'hold')

    def bucket(name):
        if name.startswith('burst '):
            return 'timed_burst'
        if name.startswith('tap '):
            return 'timed_tap'
        if ' and ' in name and name.startswith('hold '):
            return 'combo'
        if name.startswith('hold '):
            return 'hold'
        return _family(name)

    for fam in drop_order:
        keys = [k for k in opts if bucket(k) == fam]
        for k in reversed(keys):
            if len(opts) <= max_slots:
                return opts
            del opts[k]
    return dict(list(opts.items())[:max_slots])


CENTRE_LO, CENTRE_HI = 0.15, 0.85        # GGA_GRID_STYLE=centre: fine grid covers this fraction range


def _click_cells(n: int, aspect: float, style: str):
    """(fx, fy) cell centres for n plain-click slots. 'uniform' is one best_grid over the
    whole screen; 'centre' spends ~40% on a coarse uniform grid + ~60% on a finer grid over
    [CENTRE_LO, CENTRE_HI]^2. Returns centres in label order, duplicates possible."""
    if style != 'centre' or n < 8:
        return _cells(*best_grid(n, aspect))
    n_uni = max(1, round(n * 0.4))
    cells = list(_cells(*best_grid(n_uni, aspect)))
    rest = n - len(cells)
    cols, rows = best_grid(rest, aspect)
    cells += [(CENTRE_LO + (CENTRE_HI - CENTRE_LO) * (c + 0.5) / cols,
               CENTRE_LO + (CENTRE_HI - CENTRE_LO) * (r + 0.5) / rows)
              for r in range(rows) for c in range(cols)]
    return cells


def _floor_grid(n: int, aspect: float = 16 / 10) -> tuple[int, int]:
    """Smallest uniform (cols, rows) grid with >= n cells for GGA_CLICK_FLOOR.
    Landscape only (cols >= rows), >= 3 rows and cols/rows <= 2.6 so the grid is
    not degenerate; ties prefer odd column counts (an x=50% cell exists), then
    closeness to the screen aspect ratio."""
    best = None
    for rows in range(3, 33):
        for cols in range(rows, 66):
            if cols / rows > 2.6:
                break
            cells = cols * rows
            if cells < n:
                continue
            score = (cells, 0 if cols % 2 else 1, abs(cols / rows - aspect))
            if best is None or score < best[0]:
                best = (score, cols, rows)
    if best is None:                     # unreachable for n >= 24; safety net
        return best_grid(n, aspect)
    return best[1], best[2]


def _ensure_click_floor(opts: dict, max_slots: int, floor: int, aspect: float,
                        base_holds: set) -> dict:
    """Guarantee a plain uniform click grid of >= max(floor, 24) cells on mouse
    briefs (GGA_CLICK_FLOOR). Adds the floor grid, then trims the least useful
    non-click options until the cap fits: timed tap/burst variants, combos,
    extra (non-base) hold keys, mouse macros, then surplus plain clicks.
    wait, base hold keys and the floor cells are never trimmed."""
    n = max(floor, 24)                   # never go under the existing 6x4 minimum
    cols, rows = _floor_grid(n, aspect)
    floor_names = set()
    for fx, fy in _cells(cols, rows):
        name = f'click {fx:.0%} {fy:.0%}'
        floor_names.add(name)
        opts.setdefault(name, {'kind': 'click', 'fx': fx, 'fy': fy})
    protected = {'wait'} | base_holds | floor_names

    def bucket(name):
        if name in protected:
            return -1
        if name.startswith(('tap ', 'burst ')):
            return 0
        if name.startswith('hold ') and ' and ' in name:
            return 1
        if name.startswith('hold '):
            return 2
        if name.startswith(('right click', 'aim and hold', 'hover ')):
            return 3
        if name.startswith('click '):
            return 4
        return 5

    while len(opts) > max_slots:
        pick = None
        for name in opts:
            b = bucket(name)
            if b >= 0 and (pick is None or b < pick):
                pick = b
        if pick is None:
            break                               # only protected options left; the cap wins
        for name in [k for k in reversed(list(opts)) if bucket(k) == pick]:
            if len(opts) <= max_slots:
                break
            del opts[name]
    return opts


def build_options(text: str, width: int = 1600, height: int = 1000, max_slots: int = MAX_SLOTS,
                  mode: str = 'full', macros: bool = True, burst_ms: float = BURST_MS,
                  prune: bool = False, grid_style: str = 'uniform',
                  click_floor: int = 0) -> dict:
    info = parse_controls(text)
    aspect = width / height
    # GGA_PRUNE: on mouse briefs, taps/bursts survive only for keys the brief names;
    # keyboard-only briefs are untouched (prune requires info['mouse']).
    prune = prune and info['mouse']
    named = set(info['keys'])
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
            if prune and k not in named:
                continue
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
            if prune and not all(k in named for k in keys_):
                continue
            opts[f"burst {' and '.join(keys_)}"] = {'kind': 'timed', 'keys': keys_, 'ms': burst_ms, 'burst': True}

    # 5) plain left-click grid gets everything left, never fewer than a 6x4 menu grid
    #    (the 24-cell floor applies only when the budget allows it; max_slots is a hard cap)
    budget = max_slots - len(opts)
    remaining = max(24, budget) if budget >= 24 else max(0, budget)
    if not info['mouse']:                 # keyboard-only brief: keep just a menu-sized grid, fewer options = cleaner choice
        remaining = min(remaining, 40)
    if remaining > 0:
        for fx, fy in _click_cells(remaining, aspect, grid_style):
            name = f'click {fx:.0%} {fy:.0%}'
            if name in opts:                 # centre grids can collide on the rounded label
                continue
            opts[name] = {'kind': 'click', 'fx': fx, 'fy': fy}
    if click_floor > 0 and info['mouse']:
        opts = _ensure_click_floor(opts, max_slots, click_floor, aspect,
                                   {f'hold {k}' for k in ordered})
    return _trim_to_cap(opts, max_slots)


def to_action(spec: dict, width: int, height: int, burst_ms: float | None = None) -> Action:
    px = lambda f, size: max(0, min(size - 1, round(f * (size - 1))))
    kind = spec['kind']
    if kind == 'wait':
        return Action('wait', {'duration_ms': 1, 'release_inputs': True})
    if kind == 'keys':   # release for 50 ms so a repeated choice re-presses, then hold until the next reply
        return Action('sequence', {'steps': [{'keys': [], 'duration_ms': 50},
                                             {'keys': spec['keys'], 'duration_ms': 0}]})
    if kind == 'timed':    # hold the keys for ms, then release everything (program ends -> agent decides again)
        # burst_ms overrides only burst specs (GGA_BURST_AUTO); tap options keep their fixed ms
        ms = burst_ms if (burst_ms is not None and spec.get('burst')) else spec['ms']
        return Action('sequence', {'steps': [{'keys': spec['keys'], 'duration_ms': ms},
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
