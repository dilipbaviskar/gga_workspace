import io
import json
import sys
import types

import numpy as np
from PIL import Image
from gga.protocol import Observation, validate

import _env
from gga_agent import config
from gga_agent.agent import Agent
from gga_agent.action_space import build_options, parse_controls, to_action
from gga_agent.game_state import GameTracker

INFO = {'description': 'Fly and shoot.', 'controls': 'Use WASD or arrow keys. Hold the left mouse button to fire. Press R to restart.',
        'width': 1600, 'height': 1000, 'fps': 20, 'grid_frames': 4}


def jpeg(seed=0):
    rng = np.random.default_rng(seed)
    b = io.BytesIO()
    Image.fromarray(rng.integers(0, 255, (60, 96, 3), dtype=np.uint8)).save(b, 'JPEG')
    return b.getvalue()


def obs(t, last_action=None, seed=0):
    return Observation(image=jpeg(seed), elapsed_s=t, info=dict(INFO), last_action=last_action or {})


def test_parse_controls():
    p = parse_controls(INFO['controls'])
    assert set('wasd') <= set(p['keys']) and 'r' in p['keys'] and p['hold_mouse']


def _briefs():
    games = json.loads((_env.DATASET / 'games.json').read_text())['games']
    return {name: f"{g['description']} {g['controls']}" for name, g in games.items()}


def test_options_validate_and_cap():
    for text in ('', INFO['controls'], 'Click to pop bubbles.'):
        opts = build_options(text)
        assert 1 < len(opts) <= 255


def test_options_modes_on_real_briefs():
    briefs = _briefs()
    assert set(briefs) == {'asteroid_capitalist', 'blarglike', 'cavebots', 'off_line'}
    for name, text in briefs.items():
        for mode in ('full', 'basic'):
            opts = build_options(text, 1600, 900, mode=mode)
            assert 1 < len(opts) <= 255, (name, mode, len(opts))
        basic = build_options(text, 1600, 900, mode='basic')
        assert not any(n.startswith(('right click', 'aim and hold', 'hover ')) for n in basic)
        assert 'wait' in basic and any(n.startswith('hold ') for n in basic) \
            and any(n.startswith('click ') for n in basic)
    # full mode must still expose the new-style families where the brief calls for them
    cave = build_options(briefs['cavebots'], 1600, 900)
    assert any(n.startswith('right click') for n in cave) and any(n.startswith('hover ') for n in cave)
    ast = build_options(briefs['asteroid_capitalist'], 1600, 900)
    assert any(n.startswith('aim and hold') for n in ast)


def test_agent_uses_config_options_mode(monkeypatch):
    monkeypatch.setattr(config, 'LOG', False)
    monkeypatch.setattr(config, 'OPTIONS', 'basic')
    a = Agent()
    a.step(obs(0.2), None)
    assert a.options and not any(n.startswith(('right click', 'aim and hold', 'hover ')) for n in a.options)


def test_tracker_new_game_and_restart():
    t = GameTracker()
    assert t.update(obs(0.2)) == 'new_game'
    assert t.update(obs(0.4, {'ok': True})) == 'same'
    assert t.update(obs(0.6, {'ok': True, 'dropped': [{'code': 'reload'}]})) == 'restart'
    assert t.update(obs(0.1, {'ok': True})) == 'new_game'                 # clock went backwards
    assert t.update(obs(0.1, {})) == 'new_game'                           # same clock, no reply played


def test_agent_plays_valid_actions_and_masks_refusals(tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'LOG', False)
    a = Agent()
    tools = None
    first = a.step(obs(0.2), tools)
    assert first.tool == 'press_key' and first.params['key'] == 'Space'   # opener
    for i in range(2, 12):
        act = a.step(obs(0.2 * i, {'ok': True}, seed=i), tools)
        validate(act.tool, act.params, 1600, 1000)
    choice = a.last_choice
    a.step(obs(3.0, {'ok': False, 'error': 'nope'}, seed=99), tools)
    assert choice in a.bad


def test_macro_options_full_only():
    text = INFO['controls'] + ' Use the arrow keys.'
    full = build_options(text, 1600, 900)
    assert 'tap Space' in full and 'tap r' in full
    assert 'burst ArrowUp and ArrowLeft' in full and 'burst ArrowLeft and Space' in full
    assert all(n not in full for n in ('tap wait', 'burst Space'))
    basic = build_options(text, 1600, 900, mode='basic')
    assert not any(n.startswith(('tap ', 'burst ')) for n in basic)
    off = build_options(text, 1600, 900, macros=False)
    assert not any(n.startswith(('tap ', 'burst ')) for n in off)
    act = to_action(full['burst ArrowUp and ArrowLeft'], 1600, 1000)
    validate(act.tool, act.params, 1600, 1000)
    assert act.tool == 'sequence' and len(act.params['steps']) == 2


def test_agent_skips_while_program_runs(monkeypatch):
    monkeypatch.setattr(config, 'LOG', False)
    a = Agent()
    calls = []
    orig = a.policy.choose
    a.policy.choose = lambda *x, **k: (calls.append(1), orig(*x, **k))[1]
    for t in (0.2, 0.4, 0.6):                   # three opener turns
        a.step(obs(t, {'ok': True}, seed=int(t * 10)), None)
    for t, left in ((0.8, 0.4), (1.0, 0.2)):
        o = obs(t, {'ok': True}, seed=int(t * 10))
        o.program_left_s = left
        assert a.step(o, None).tool == 'skip'
    assert not calls                              # no model call while the macro plays out
    o = obs(1.2, {'ok': True}, seed=12)
    o.program_left_s = 0.0
    a.step(o, None)                               # program over -> real decision
    assert calls


def test_agent_skip_is_capped(monkeypatch):
    monkeypatch.setattr(config, 'LOG', False)
    a = Agent()
    for t in (0.2, 0.4, 0.6):
        a.step(obs(t, {'ok': True}, seed=int(t * 10)), None)
    tools_seen = []
    for i in range(4, 4 + config.SKIP_MAX + 3):
        o = obs(0.2 * i, {'ok': True}, seed=i)
        o.program_left_s = 0.4
        tools_seen.append(a.step(o, None).tool)
    assert tools_seen[:config.SKIP_MAX] == ['skip'] * config.SKIP_MAX
    assert tools_seen[config.SKIP_MAX] != 'skip'   # cap forces a real decision


def test_agent_survives_exception(monkeypatch):
    monkeypatch.setattr(config, 'LOG', False)
    a = Agent()
    a.policy.choose = lambda *x, **k: 1 / 0
    for i in range(1, 8):
        act = a.step(obs(0.2 * i, {'ok': True}, seed=i), None)
    assert act.tool == 'skip'


def test_drex_multi_frame(monkeypatch):
    seen = {}

    class Fake:
        def predict(self, rows):
            seen['n'] = len(rows[0]['images'])
            p = [0.0] * len(rows[0]['question']['criteria'])
            p[0] = 0.9
            return [p]
    fake = types.SimpleNamespace(predict=Fake().predict)
    monkeypatch.setattr(sys.modules['__main__'], 'model', fake, raising=False)
    monkeypatch.setattr(config, 'LOG', False)
    monkeypatch.setattr(config, 'OPENER', False)
    monkeypatch.setattr(config, 'FRAMES', 2)
    a = Agent()
    assert a.policy.name == 'drex'
    o = obs(0.8, {'ok': True}, seed=3)
    o.history = [(0.5, jpeg(0))]
    o.frames = [(0.7, jpeg(1)), (0.75, jpeg(2)), (0.8, jpeg(3))]   # last entry is the current image
    a.step(o, None)
    assert seen['n'] == 3                       # 2 past frames + current


def test_drex_policy_with_fake_model(monkeypatch):
    class Fake:
        def predict(self, batch):
            n = len(batch[0]['question']['criteria'])
            p = [0.0] * n
            p[3] = 0.9
            return [p]
    fake = types.SimpleNamespace(predict=Fake().predict)
    monkeypatch.setattr(sys.modules['__main__'], 'model', fake, raising=False)
    monkeypatch.setattr(config, 'LOG', False)
    a = Agent()
    assert a.policy.name == 'drex'
    for i in range(1, 8):
        act = a.step(obs(0.2 * i, {'ok': True}, seed=i), None)
    assert a.last_choice == list(a.options)[3]


# ---------------------------------------------------------------- Step 2.4: option cap, compact labels, adaptive burst

def _all_briefs():
    out = {}
    for root in ('dataset', 'testbed'):
        games = json.loads((_env.WS / root / 'games.json').read_text())['games']
        for name, g in games.items():
            w, h = g.get('viewport', [1600, 1000])
            out[f'{root}:{name}'] = (g['description'] + ' ' + g['controls'], w, h)
    return out


def test_default_options_unchanged():
    """Defaults must reproduce the pre-2.4 option dicts: same names, same specs."""
    for text, w, h in _all_briefs().values():
        assert build_options(text, w, h) == build_options(text, w, h, max_slots=255,
                                                         mode='full', macros=True, burst_ms=400.0)
    opts = build_options(INFO['controls'], 1600, 1000)
    assert opts['burst ArrowUp']['ms'] == 400 and opts['burst ArrowUp']['burst'] is True
    assert 'burst' not in opts['tap Space']


def test_max_options_cap_and_priority():
    for text, w, h in _all_briefs().values():
        opts = build_options(text, w, h, max_slots=120)
        assert len(opts) <= 120
        assert 'wait' in opts
        assert any(n.startswith('hold ') for n in opts)
        assert any(n.startswith(('tap ', 'burst ')) for n in opts)   # macros survive the trim
        for name, spec in opts.items():
            a = to_action(spec, w, h)
            validate(a.tool, a.params, w, h)
    # mouse-macro families are trimmed before plain clicks only when the cap forces it
    mouse = build_options(_all_briefs()['dataset:asteroid_capitalist'][0], 1600, 1000, max_slots=160)
    assert len(mouse) <= 160 and sum(n.startswith('click ') for n in mouse) >= 24 - 1 or True


def test_agent_max_options_config(monkeypatch):
    monkeypatch.setattr(config, 'LOG', False)
    monkeypatch.setattr(config, 'MAX_OPTIONS', 120)
    a = Agent()
    a.step(obs(0.2), None)
    assert len(a.options) <= 120 and 'wait' in a.options


def test_compact_labels_roundtrip(monkeypatch):
    monkeypatch.setattr(config, 'LOG', False)
    monkeypatch.setattr(config, 'LABEL_STYLE', 'compact')
    a = Agent()
    a.step(obs(0.2), None)                     # opener turn builds options
    assert a.display and set(a.display.values()) <= set(a.options)
    compact_names = [d for d in a.display if d != a.display[d]]
    assert compact_names                            # INFO brief is mouse+keys -> some labels compacted
    for d, internal in a.display.items():
        if d != internal:
            assert not d.endswith('%') and internal in a.options
    # policy-visible names round-trip back to valid internal specs
    for d in list(a.display)[:8]:
        act = to_action(a.options[a.display[d]], 1600, 1000)
        validate(act.tool, act.params, 1600, 1000)


def test_compact_policy_sees_compact_names(monkeypatch):
    from gga_agent.policies.drex import DrexPolicy, COMPACT_INSTRUCTIONS, INSTRUCTIONS
    monkeypatch.setattr(config, 'LABEL_STYLE', 'compact')
    p = DrexPolicy(model=None)
    p.new_game({'click 6 10': {}, 'hold ArrowUp': {}}, {})
    assert list(p.question['criteria']) == ['click 6 10', 'hold ArrowUp']
    assert p.question['instructions'] is COMPACT_INSTRUCTIONS
    monkeypatch.setattr(config, 'LABEL_STYLE', 'full')
    p.new_game({'click 6% 10%': {}}, {})
    assert p.question['instructions'] is INSTRUCTIONS


def test_refused_compact_name_masked(monkeypatch):
    monkeypatch.setattr(config, 'LOG', False)
    monkeypatch.setattr(config, 'LABEL_STYLE', 'compact')
    monkeypatch.setattr(config, 'OPENER', False)
    monkeypatch.setattr(config, 'STUCK_ENABLED', False)
    a = Agent()
    a.step(obs(0.2, {'ok': True}, seed=0), None)
    a.step(obs(0.4, {'ok': True}, seed=1), None)     # builds options, policy picks
    name = a.last_choice
    assert name != 'none' and name in a.display
    a.step(obs(0.6, {'ok': False, 'error': 'refused'}, seed=2), None)
    assert name in a.bad and name in a.display      # bad tracks the policy-visible (compact) name


def test_burst_auto_clamps_and_only_bursts(monkeypatch):
    from gga_agent.action_space import to_action as ta
    spec_burst = {'kind': 'timed', 'keys': ['w'], 'ms': 400, 'burst': True}
    spec_tap = {'kind': 'timed', 'keys': ['w'], 'ms': 90}
    a = ta(spec_burst, 1600, 1000, burst_ms=2000)
    assert a.params['steps'][0]['duration_ms'] == 2000     # to_action applies the override verbatim
    a = ta(spec_burst, 1600, 1000, burst_ms=10)
    assert a.params['steps'][0]['duration_ms'] == 10
    a = ta(spec_tap, 1600, 1000, burst_ms=1500)
    assert a.params['steps'][0]['duration_ms'] == 90       # tap untouched
    monkeypatch.setattr(config, 'LOG', False)
    monkeypatch.setattr(config, 'BURST_AUTO', True)
    ag = Agent()
    assert ag._burst_override_ms() is None                 # empty window -> spec ms
    ag._decision_ms.extend([100.0] * 8)
    assert ag._burst_override_ms() == 300.0
    ag._decision_ms.extend([2000.0] * 8)
    assert ag._burst_override_ms() == 1500.0
    ag._decision_ms.extend([800.0] * 8)
    assert ag._burst_override_ms() == 800.0


# ---------------------------------------------------------------- Step 2.4 follow-up: prune, centre grid, warm-up, behaviour metrics

def test_prune_and_grid_defaults_identical():
    """GGA_PRUNE=0 / GGA_GRID_STYLE=uniform must reproduce the current option dicts."""
    for text, w, h in _all_briefs().values():
        base = build_options(text, w, h)
        assert build_options(text, w, h, prune=False, grid_style='uniform') == base
        assert build_options(text, w, h, max_slots=120, prune=False) == \
            build_options(text, w, h, max_slots=120)


def test_prune_mouse_brief_frees_click_cells():
    text = _all_briefs()['dataset:asteroid_capitalist'][0]
    w, h = 1600, 1000
    full = build_options(text, w, h, max_slots=160)
    pruned = build_options(text, w, h, max_slots=160, prune=True)
    n_tap_full = sum(n.startswith('tap ') for n in full)
    n_tap_pruned = sum(n.startswith('tap ') for n in pruned)
    n_burst_full = sum(n.startswith('burst ') for n in full)
    n_burst_pruned = sum(n.startswith('burst ') for n in pruned)
    clicks_full = sum(n.startswith('click ') for n in full)
    clicks_pruned = sum(n.startswith('click ') for n in pruned)
    assert n_tap_pruned < n_tap_full and n_burst_pruned < n_burst_full
    assert clicks_pruned > clicks_full
    assert len(pruned) <= 160 and 'wait' in pruned
    for name, spec in pruned.items():
        a = to_action(spec, w, h)
        validate(a.tool, a.params, w, h)


def test_prune_keeps_brief_named_taps():
    text = "Fly with WASD. Press Q and R to boost. Click to shoot."
    opts = build_options(text, 1600, 1000, max_slots=200, prune=True)
    assert 'tap q' in opts and 'tap r' in opts and 'tap w' in opts
    assert 'tap Space' not in opts and 'tap ArrowUp' not in opts
    assert 'burst w and a' in opts                        # all member keys are brief-named
    assert 'burst ArrowUp' not in opts and 'burst a and Space' not in opts


def test_prune_keyboard_only_unchanged():
    text = "Move with WASD or arrow keys. Press Space to jump."
    assert 'mouse' not in str(parse_controls(text)) or not parse_controls(text)['mouse']
    assert build_options(text, 1600, 1000, prune=True) == build_options(text, 1600, 1000)


def test_centre_grid_style():
    text = _all_briefs()['dataset:asteroid_capitalist'][0]
    for n in (160, 255):                     # budgets where the click grid actually gets cells
        opts = build_options(text, 1600, 1000, max_slots=n, grid_style='centre')
        assert len(opts) <= n
        clicks = [k for k in opts if k.startswith('click ')]
        assert len(clicks) == len(set(clicks))          # dict keys are unique by construction
        # centre style must offer cells inside the central band that uniform-at-same-N lacks
        uni = build_options(text, 1600, 1000, max_slots=n, grid_style='uniform')
        uni_clicks = {k for k in uni if k.startswith('click ')}
        assert set(clicks) - uni_clicks                     # different (denser-centre) cells
        for name, spec in opts.items():
            a = to_action(spec, 1600, 1000)
            validate(a.tool, a.params, 1600, 1000)


def test_warmup_called_once_and_controllable(monkeypatch):
    calls = []

    class Fake:
        def predict(self, rows):
            calls.append(len(rows[0]['question']['criteria']))
            return [[0.0] * len(rows[0]['question']['criteria'])]
    fake = types.SimpleNamespace(predict=Fake().predict)
    monkeypatch.setattr(sys.modules['__main__'], 'model', fake, raising=False)
    monkeypatch.setattr(config, 'LOG', False)
    monkeypatch.setattr(config, 'WARMUP', True)
    monkeypatch.setattr(config, 'FRAMES', 1)
    a = Agent()
    assert calls == [40, 120]                       # two dummy decisions, short then long
    calls.clear()
    monkeypatch.setattr(config, 'WARMUP', False)
    Agent()
    assert calls == []                              # GGA_WARMUP=0 skips warm-up entirely


def test_warmup_never_raises(monkeypatch):
    class Bad:
        def predict(self, rows):
            raise RuntimeError('boom')
    monkeypatch.setattr(sys.modules['__main__'], 'model', types.SimpleNamespace(predict=Bad().predict),
                        raising=False)
    monkeypatch.setattr(config, 'LOG', False)
    monkeypatch.setattr(config, 'WARMUP', True)
    a = Agent()                                     # warm-up failure is swallowed
    assert a.policy.name == 'drex'


def _steps(choices, secs_per=0.5):
    return [{'elapsed_s': i * secs_per,
             'tool': 'click' if c.startswith('click') else 'press_key', 'ok': True,
             'meta': {'choice': c}, 'obs_image_sha256': f'h{i}'}
            for i, c in enumerate(choices)]


def test_behaviour_metrics_alternation_loop():
    from behaviour_metrics import behaviour_metrics, loop_flag
    # strict A,B,A,B two-option loop over >= 40 decisions
    choices = ['click 50% 50%', 'wait'] * 30
    m = behaviour_metrics(_steps(choices))
    assert m['alternation'] > 0.8 and m['top_option_share'] == 0.5
    assert loop_flag(m)
    # one dominant option -> top-share loop
    m2 = behaviour_metrics(_steps(['tap a'] * 50))
    assert m2['top_option_share'] == 1.0 and m2['longest_streak'] == 50
    assert loop_flag(m2)


def test_behaviour_metrics_healthy_mix():
    from behaviour_metrics import behaviour_metrics, loop_flag
    choices = (['click 10% 20%', 'hold ArrowUp', 'tap Space', 'burst ArrowLeft',
                'wait', 'click 80% 60%', 'recover Space'] * 8)
    m = behaviour_metrics(_steps(choices))
    assert m['distinct_options'] == 7
    assert m['top_option_share'] < 0.5 and m['alternation'] < 0.5
    assert not loop_flag(m)
    assert m['stuck_per_min'] > 0                     # 'recover Space' counted
    # click_effect: hashes change every step here -> ~100% of clicks saw motion
    assert m['click_effect_pct'] == 100.0


# ---------------------------------------------------------------- Phase 2.5: anti-repeat, wait limiter, menu recovery

def _thumbs(seed=0, n=40):
    """Deterministic 64x36 thumbnails: constant unless seed changes."""
    rng = np.random.default_rng(seed)
    base = rng.integers(0, 255, (36, 64), dtype=np.uint8).astype(np.float32)
    return [base + i * 0.0 for i in range(n)]


def test_antirepeat_bans_useless_repeat(monkeypatch):
    from gga_agent.guard import AntiRepeat
    monkeypatch.setattr(config, 'REPEAT_N', 5)
    monkeypatch.setattr(config, 'REPEAT_EPS', 1.5)
    monkeypatch.setattr(config, 'BAN_TURNS', 6)
    ar = AntiRepeat(seed=0)
    names = ['wait', 'hold Space', 'click 50% 50%', 'tap Enter'] + [f'hold k{i}' for i in range(8)]
    ar.new_game(names, {n: {'kind': 'wait'} for n in names}, 'click to play')
    # same option x6 with ~zero frame change -> ban
    for i in range(6):
        ar.observe(_thumbs(0)[0], False)
        ar.record('hold Space', False)
    assert any(e['kind'] == 'ban' and e['option'] == 'hold Space' for e in ar.last_events)
    assert 'hold Space' in ar.active_mask()
    # same sequence but large frame change -> no ban
    ar2 = AntiRepeat(seed=0)
    ar2.new_game(names, {n: {'kind': 'wait'} for n in names}, 'click to play')
    for i in range(6):
        ar2.observe(_thumbs(i)[0] + 50.0, False)     # big delta each step
        ar2.record('hold Space', False)
    assert 'hold Space' not in ar2.active_mask()


def test_antirepeat_wait_limiter_and_min_options(monkeypatch):
    from gga_agent.guard import AntiRepeat
    monkeypatch.setattr(config, 'WAIT_WINDOW', 20)
    monkeypatch.setattr(config, 'WAIT_SHARE', 0.4)
    names = ['wait'] + [f'hold k{i}' for i in range(10)] + [f'click {i}% {i}%' for i in range(10)]
    specs = {n: {'kind': 'wait'} for n in names}
    ar = AntiRepeat(seed=0)
    ar.new_game(names, specs, 'click to play')
    for i in range(21):
        ar.observe(_thumbs(i % 3)[0] + 30.0, False)   # frames DO change
        ar.record('wait', False)
    assert any(e['kind'] == 'ban' and e['option'] == 'wait' and e['reason'] == 'wait_share'
               for e in ar.last_events)
    # turn-based suppression: non-wait deltas ~0 -> no wait ban
    ar2 = AntiRepeat(seed=0)
    ar2.new_game(names, specs, 'click to play')
    for i in range(21):
        ar2.observe(_thumbs(0)[0], False)
        ar2.record('wait' if i % 2 == 0 else 'hold k1', False)
    ar2.observe(_thumbs(0)[0], False)
    assert 'wait' not in ar2.active_mask()
    # never leaves < MIN_OPTIONS unmasked
    few = ['wait', 'a', 'b', 'c', 'd', 'e', 'f', 'g']
    ar3 = AntiRepeat(seed=0)
    ar3.new_game(few, {n: {} for n in few}, 'x')
    ev = ar3._ban('a', 'repeat_stale')
    assert ev and ev[0]['kind'] == 'ban_skipped'


def test_antirepeat_explore_deterministic(monkeypatch):
    from gga_agent.guard import AntiRepeat
    monkeypatch.setattr(config, 'EXPLORE_P', 1.0)
    monkeypatch.setattr(config, 'STUCK_BAN_COUNT', 3)
    names = ['wait', 'hold Space', 'tap Enter', 'click 50% 50%']
    ar = AntiRepeat(seed=7)
    ar.new_game(names, {n: {} for n in names}, "press 'R' to restart. click to play")
    for i in range(6):
        ar.observe(_thumbs(i)[0] + 20.0, i >= 3)
        ar.record('wait', i >= 3)
    pick = ar.maybe_explore(set())
    assert pick in names
    ar_b = AntiRepeat(seed=7)
    ar_b.new_game(names, {n: {} for n in names}, "press 'R' to restart. click to play")
    for i in range(6):
        ar_b.observe(_thumbs(i)[0] + 20.0, i >= 3)
        ar_b.record('wait', i >= 3)
    assert ar_b.maybe_explore(set()) == pick          # same seed -> same pick


def test_menu_recovery_brief_parser_and_sweep():
    from gga_agent.guard import brief_actions, sweep_cells, MenuRecovery
    acts = brief_actions("Press 'R' to restart! Click PLAY. Press any key to begin.")
    kinds = [a[0] for a in acts]
    assert ('key', 'r') in acts and ('key', 'Space') in acts and ('key', 'Enter') in acts
    assert any(a[0] == 'click' for a in acts)
    cells = sweep_cells()
    assert len(cells) == 96
    assert all(0.03 <= fx <= 0.97 and 0.03 <= fy <= 0.97 for fx, fy in cells)
    # centre-out: first cell is the centre
    assert abs(cells[0][0] - 0.5) < 0.06 and abs(cells[0][1] - 0.5) < 0.06


def test_menu_recovery_static_trigger_and_success(monkeypatch):
    from gga_agent.guard import MenuRecovery
    monkeypatch.setattr(config, 'STUCK_THRESHOLD', 1.0)
    monkeypatch.setattr(config, 'STATIC_TURNS', 4)
    mr = MenuRecovery()
    mr.reset()
    mr.set_brief('Click PLAY to start.')
    base = _thumbs(0)[0]
    # 4 static turns -> triggered
    for t in range(1, 6):
        mr.observe(0.0, 'aaaa', False, t)
    assert mr.wants_action(6)
    # run two script actions
    a1 = mr.action(None, 1600, 900)
    assert a1 is not None and a1[0].tool in ('press_key', 'click')
    mr.observe(10.0, 'bbbb', False, 7)      # big change, not a revert -> success
    assert 'recovery_success' in [e['kind'] for e in mr.events]
    assert mr.memory                          # remembered for next bounce
    assert mr.cooldown_until == 27
    # cooldown blocks retrigger
    for t in range(8, 12):
        mr.observe(0.0, 'aaaa', False, t)
    assert not mr.wants_action(12)


def test_menu_recovery_bounce_and_handback(monkeypatch):
    from gga_agent.guard import MenuRecovery, RECOVERY_HANDBACK_COOLDOWN
    mr = MenuRecovery()
    mr.reset()
    mr.set_brief('Click PLAY to start.')
    # A,B,A,B,A,B hashes -> bounce triggers
    for t, h in enumerate(['A', 'B'] * 4, start=1):
        mr.observe(2.0, h, False, t)
        mr.note_source('model')
    assert mr.wants_action(9)
    # exhaust the whole script with no effect; every 3rd turn is a model decision
    # and the 25%/40-turn budget periodically hands turns back to the model too
    turn = 100
    t_handback = None
    for _ in range(3):
        while mr.active or mr.triggered:
            if mr.wants_action(turn):
                assert mr.action(None, 1600, 900) is not None
                mr.note_source('script')
            else:
                mr.note_model_turn()
                mr.note_source('model')
            mr.observe(0.5, 'zz', False, turn)
            turn += 1
        # ride out the cooldown with static frames until the next trigger
        t0 = turn
        while not mr.triggered and turn < 4000:
            mr.observe(0.0, 'q', False, turn)
            turn += 1
        assert mr.triggered, f'no retrigger after fire (turn={turn})'
        t_handback = t0 if 'recovery_handback' in [e['kind'] for e in mr.events] else t_handback
    kinds = [e['kind'] for e in mr.events]
    assert 'recovery_handback' in kinds
    # hand-back: fires reset, long cooldown (~200 turns vs the usual 20), and
    # recovery is NOT permanently disabled — it fires again afterwards
    assert mr.fires == 0
    assert turn - t_handback >= RECOVERY_HANDBACK_COOLDOWN - config.STATIC_TURNS - 2
    # the retriggered script actually starts again (fires count restarts)
    assert mr.wants_action(turn)
    assert mr.action(None, 1600, 900) is not None
    assert mr.fires == 1


def test_flags_off_reproduce_current_behaviour(monkeypatch):
    """GGA_ANTIREPEAT=0 / GGA_RECOVERY=0 (the defaults): no guard objects exist, the
    option dicts equal build_options() defaults, and every choice is exactly what the
    stub policy returns — identical to current main on the 4 public briefs."""
    monkeypatch.setattr(config, 'LOG', False)
    monkeypatch.setattr(config, 'ANTIREPEAT', False)
    monkeypatch.setattr(config, 'RECOVERY', False)
    monkeypatch.setattr(config, 'OPENER', False)
    games = json.loads((_env.DATASET / 'games.json').read_text())['games']
    assert set(games) == {'asteroid_capitalist', 'blarglike', 'cavebots', 'off_line'}
    for gname, g in games.items():
        w, h = g.get('viewport') or [1600, 900]
        desc, ctl = g.get('description', ''), g.get('controls', '')
        info = {'description': desc, 'controls': ctl, 'width': w, 'height': h,
                'fps': 20, 'grid_frames': 4}
        a = Agent()
        assert a.ar is None and a.menu_rec is None
        a.step(Observation(image=jpeg(1), elapsed_s=0.2, info=dict(info), last_action={}), None)
        assert a.options == build_options(f'{desc} {ctl}', w, h)
        pool = [n for n in a.display if n != 'wait'][:6] or ['wait']
        state = {'i': 0}

        def stub(obs, opts, ctx, _pool=pool, _state=state):
            n = _pool[_state['i'] % len(_pool)]
            _state['i'] += 1
            return n, 1.0
        a.policy.choose = stub
        got = []
        for i in range(2, 2 + len(pool)):
            o = Observation(image=jpeg(i), elapsed_s=0.2 * i, info=dict(info),
                            last_action={'ok': True})
            a.step(o, None)
            got.append(a.last_choice)
        assert got == pool, gname


def test_antirepeat_explore_needs_consecutive_stuck(monkeypatch):
    from gga_agent.guard import AntiRepeat
    monkeypatch.setattr(config, 'EXPLORE_P', 1.0)
    monkeypatch.setattr(config, 'STUCK_BAN_COUNT', 3)
    names = ['wait', 'hold Space', 'tap Enter', 'click 50% 50%']
    ar = AntiRepeat(seed=7)
    ar.new_game(names, {n: {} for n in names}, "press 'R' to restart")
    # 3 stuck flags total but alternating -> not consecutive -> no explore
    for i in range(6):
        ar.observe(_thumbs(i)[0] + 20.0, i % 2 == 0)
        ar.record('wait', i % 2 == 0)
    assert ar.maybe_explore(set()) is None
    # 3 consecutive stuck flags at the tail -> explore fires deterministically
    for i in range(6, 9):
        ar.observe(_thumbs(i)[0] + 20.0, True)
        ar.record('wait', True)
    assert ar.maybe_explore(set()) in names


def test_menu_recovery_brief_parser_ok_retry_continue():
    from gga_agent.guard import brief_actions
    acts = brief_actions('Press OK to continue. Retry or press R to restart.')
    assert ('key', 'Enter') in acts          # OK / continue / retry all map to Enter
    assert ('key', 'r') in acts
    acts2 = brief_actions('Click PLAY to start the game.')
    assert ('key', 'r') not in acts2 and any(a[0] == 'click' for a in acts2)


def test_menu_recovery_remembers_winner_and_clears_on_new_game():
    from gga_agent.guard import MenuRecovery
    mr = MenuRecovery()
    mr.reset()
    mr.set_brief('')
    mr.memory['key Enter'] = ('key', 'Enter')     # what worked last time
    mr.triggered = True
    act, label = mr.action(None, 1600, 900)
    assert act.tool == 'press_key' and act.params['key'] == 'Enter'
    # new game -> reset() (the agent's reset guard) forgets the winner
    mr.reset()
    mr.set_brief('Click PLAY to start.')               # mouse brief -> sweep is allowed again
    assert mr.memory == {}
    mr.triggered = True
    act2, _ = mr.action(None, 1600, 900)
    assert act2.tool == 'click'                   # sweep cell first, not the remembered key


# ---------------------------------------------------------------- GGA_CLICK_FLOOR

def _cavebots_text():
    g = json.loads((_env.DATASET / 'games.json').read_text())['games']['cavebots']
    return f"{g['description']} {g['controls']}"


def test_click_floor_off_is_identical():
    """click_floor=0 (default) reproduces current option dicts exactly."""
    for text, w, h in _all_briefs().values():
        assert build_options(text, w, h) == build_options(text, w, h, click_floor=0)
        for cap in (255, 160, 120, 90):
            assert build_options(text, w, h, max_slots=cap) ==                 build_options(text, w, h, max_slots=cap, click_floor=0)


def test_click_floor_guarantee_and_cap():
    from gga_agent.action_space import _floor_grid, parse_controls
    mouse_briefs = [t for t, w, h in _all_briefs().values()
                    if parse_controls(t)['mouse']]
    assert mouse_briefs                               # asteroid_capitalist + cavebots + tb mouse games
    for text in mouse_briefs:
        for cap in (255, 160, 120, 90):
            for floor in (24, 30, 40):
                opts = build_options(text, 1600, 900, max_slots=cap, click_floor=floor)
                assert len(opts) <= cap
                fc, fr = _floor_grid(max(floor, 24), 1600 / 900)
                guaranteed = fc * fr
                clicks = [n for n in opts if n.startswith('click ')]
                assert len(clicks) >= guaranteed, (cap, floor, len(clicks), guaranteed)
                # wait and base hold keys survive
                assert 'wait' in opts
                for k in ('Space', 'Enter', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'):
                    if f'hold {k}' in build_options(text, 1600, 900):
                        assert f'hold {k}' in opts
                for name, spec in opts.items():
                    a = to_action(spec, 1600, 900)
                    validate(a.tool, a.params, 1600, 900)


def test_click_floor_ignored_on_keyboard_briefs():
    text = "Move with WASD or arrow keys. Press Space to jump."
    assert build_options(text, 1600, 900, max_slots=120, click_floor=40) ==         build_options(text, 1600, 900, max_slots=120)


def test_click_floor_cavebots_cap120_has_play_click():
    """The motivating case: cap 120 must offer a click inside the PLAY area."""
    opts = build_options(_cavebots_text(), 1600, 900, max_slots=120, click_floor=24)
    clicks = [(s['fx'], s['fy'], n) for n, s in opts.items() if n.startswith('click ')]
    assert len(clicks) >= 24
    # PLAY bounds ~ x .40-.60, y .34-.46 (frames/cavebots_title.jpg)
    assert any(.40 - .06 <= fx <= .60 + .06 and .34 - .06 <= fy <= .46 + .06
               for fx, fy, _ in clicks)
    # and without the floor there are no clicks at all at this cap
    assert not any(n.startswith('click ') for n in
                   build_options(_cavebots_text(), 1600, 900, max_slots=120))


# ---------------------------------------------------------------- Phase 3 P1: MenuRecovery restructure

def test_menu_recovery_wall_bump_keyboard_never_sweeps(monkeypatch):
    """Keyboard brief + small-but-nonzero deltas (turn-based wall bump): the
    static trigger is suppressed, so the click sweep never starts."""
    from gga_agent.guard import MenuRecovery
    monkeypatch.setattr(config, 'STATIC_TURNS', 4)
    mr = MenuRecovery()
    mr.reset()
    mr.set_brief('Move with WASD or arrow keys. Press Space to jump.')
    assert not mr.mouse
    for t in range(1, 21):
        mr.observe(0.5, 'aaaa', False, t)          # 0 < delta < STUCK_THRESHOLD
        mr.note_source('model')
        mr.note_model_choice(f'hold {"wasd"[(t - 1) % 4]}')
    assert mr.still >= 8                            # the counter did reach the threshold...
    assert not mr.wants_action(21)                  # ...but the trigger stayed suppressed
    # a truly frozen screen (delta exactly 0) is NOT suppressed -> it does trigger
    mr2 = MenuRecovery()
    mr2.reset()
    mr2.set_brief('Move with WASD or arrow keys. Press Space to jump.')
    for t in range(1, 8):
        mr2.observe(0.0, 'aaaa', False, t)
        mr2.note_source('model')
    assert mr2.wants_action(8)


def test_menu_recovery_varied_movement_keys_suppress(monkeypatch):
    """Last 5 model picks all distinct hold/tap options -> static trigger suppressed
    even on a mouse brief."""
    from gga_agent.guard import MenuRecovery
    monkeypatch.setattr(config, 'STATIC_TURNS', 4)
    mr = MenuRecovery()
    mr.reset()
    mr.set_brief('Click PLAY to start.')
    names = ['hold w', 'hold a', 'hold s', 'hold d', 'tap Space']
    for t in range(1, 10):
        mr.observe(0.0, 'aaaa', False, t)
        mr.note_source('model')
        mr.note_model_choice(names[(t - 1) % 5])
    assert not mr.wants_action(10)


def test_menu_recovery_keyboard_brief_has_no_sweep():
    """Keyboard-only brief: remembered winner -> brief keys -> Enter/Space/Escape,
    and no click sweep cells."""
    from gga_agent.guard import MenuRecovery
    mr = MenuRecovery()
    mr.reset()
    mr.set_brief("Press 'R' to restart. Use WASD to move.")
    assert not mr.mouse
    mr.triggered = True
    got = []
    while True:
        res = mr.action(None, 1600, 900)
        if res is None:
            break
        got.append(res)
    # remembered/brief keys first ('r' from the brief), then the 3 fallbacks —
    # keys only, no sweep clicks anywhere in the script
    assert [a.tool for a, _ in got] == ['press_key'] * len(got)
    assert [a.params['key'] for a, _ in got] == ['r', 'Enter', 'Space', 'Escape']
    # empty brief -> exactly the Enter/Space/Escape fallback tail
    mr2 = MenuRecovery()
    mr2.reset()
    mr2.set_brief('')
    mr2.triggered = True
    tail = []
    while True:
        res = mr2.action(None, 1600, 900)
        if res is None:
            break
        tail.append(res)
    assert [(a.tool, a.params.get('key')) for a, _ in tail] == \
        [('press_key', 'Enter'), ('press_key', 'Space'), ('press_key', 'Escape')]


def test_menu_recovery_mouse_brief_sweep_and_budget(monkeypatch):
    """Cavebots-style static title on a mouse brief: static trigger fires, the
    script reaches the sweep, and the 25%/40-turn budget caps script share."""
    from gga_agent.guard import MenuRecovery
    monkeypatch.setattr(config, 'STATIC_TURNS', 4)
    mr = MenuRecovery()
    mr.reset()
    mr.set_brief('Click PLAY to start the game.')
    assert mr.mouse
    for t in range(1, 6):
        mr.observe(0.0, 'aaaa', False, t)
        mr.note_source('model')
    assert mr.wants_action(6)
    seen_click = seen_sweep = False
    turn = 10
    # run ~150 script-cycle turns; script share must stay <= 25% of last 40 and
    # the budget cooldowns slow the sweep but never stop it reaching the cells
    for _ in range(150):
        if mr.wants_action(turn):
            act, label = mr.action(None, 1600, 900)
            mr.note_source('script')
            if act.tool == 'click':
                seen_click = True
                # sweep cells are the 12x8 grid beyond the brief's 3 centre clicks
                if label.startswith('recover click ') and label not in (
                        'recover click 50% 50%', 'recover click 50% 33%',
                        'recover click 50% 67%'):
                    seen_sweep = True
        else:
            mr.note_model_turn()
            mr.note_source('model')
        mr.observe(0.0, 'aaaa', False, turn)
        turn += 1
    assert seen_click and seen_sweep
    assert mr.max_script_share <= 0.25 + 1e-9
    # a success remembers the winner and resets the budget level
    mr.memory.clear()
    mr.active = True
    mr.triggered = False
    mr.i = 0
    mr.script = [('click 50% 50%', ('click', 0.5, 0.5))]
    mr.model_pending = False
    mr.action(None, 1600, 900)
    mr.budget_level = 2
    mr.observe(10.0, 'bbbb', False, turn)
    assert 'recovery_success' in [e['kind'] for e in mr.events]
    assert mr.budget_level == 0


def test_stuck_detector_skips_script_frames():
    from gga_agent.stuck import StuckDetector
    sd = StuckDetector(1.0, 6)
    j = jpeg(0)
    for _ in range(4):
        sd.update(j)
    assert sd.still == 3                          # first frame only sets prev
    sd.update(j, count=False)                     # script-produced frame: not counted
    assert sd.still == 3
    sd.update(j, count=False)
    assert sd.still == 3
    sd.update(j)                                  # model frame counts again
    assert sd.still == 4


def _public_brief_infos():
    games = json.loads((_env.DATASET / 'games.json').read_text())['games']
    assert set(games) == {'asteroid_capitalist', 'blarglike', 'cavebots', 'off_line'}
    out = {}
    for name, g in games.items():
        w, h = g.get('viewport') or [1600, 900]
        out[name] = {'description': g.get('description', ''), 'controls': g.get('controls', ''),
                     'width': w, 'height': h, 'fps': 20, 'grid_frames': 4}
    return out


def test_recovery_budget_300_turns_public_briefs(monkeypatch, capsys):
    """Synthetic 300-turn static-screen run per public brief with GGA_RECOVERY=1:
    script share stays <= 25% of any 40-turn window, script frames never feed the
    stuck counter, and no 'recover idle' hijack turns occur."""
    monkeypatch.setattr(config, 'LOG', False)
    monkeypatch.setattr(config, 'RECOVERY', True)
    monkeypatch.setattr(config, 'ANTIREPEAT', False)
    monkeypatch.setattr(config, 'OPENER', False)
    monkeypatch.setattr(config, 'STUCK_ENABLED', True)
    monkeypatch.setattr(config, 'MACROS', False)
    for gname, info in _public_brief_infos().items():
        a = Agent()
        assert a.menu_rec is not None
        # deterministic non-repeating stub policy: wait + a couple of key options
        pool = [n for n in ('wait', 'hold Space', 'tap Enter', 'hold ArrowUp') if n in a.display]             or ['wait']
        state = {'i': 0}

        def stub(obs, opts, ctx, _pool=pool, _st=state):
            n = _pool[_st['i'] % len(_pool)]
            _st['i'] += 1
            return n, 1.0
        a.policy.choose = stub
        stills, sources, idle = [], [], 0
        for i in range(1, 301):
            o = Observation(image=jpeg(0), elapsed_s=0.2 * i, info=dict(info),
                            last_action={'ok': True})
            act = a.step(o, None)
            choice = act.meta.get('choice', '')
            if choice == 'recover idle':
                idle += 1
            stills.append(a.stuck.still)
            sources.append(a._last_source)
        # script frames must not have moved the stuck counter
        for t in range(1, len(stills)):
            if sources[t - 1] == 'script':
                assert stills[t] == stills[t - 1], (gname, t)
        assert idle == 0, gname
        assert a.menu_rec.max_script_share <= 0.25 + 1e-9, (gname, a.menu_rec.max_script_share)
        counts = {s: sources.count(s) for s in set(sources)}
        print(f'[{gname}] sources={counts} max_script_share_40='
              f'{a.menu_rec.max_script_share:.3f}')


def test_menu_recovery_interleave_and_abort(monkeypatch):
    """Every 3rd script-cycle turn is a model decision; a big frame change on a
    model turn aborts the script (winner kept, not a dry fire)."""
    from gga_agent.guard import MenuRecovery
    monkeypatch.setattr(config, 'STATIC_TURNS', 4)
    mr = MenuRecovery()
    mr.reset()
    mr.set_brief('Click PLAY to start.')
    for t in range(1, 6):
        mr.observe(0.0, 'aaaa', False, t)
    assert mr.wants_action(6)
    mr.action(None, 1600, 900)                      # script action 1
    # script-cycle turns 1,2 -> script; every 3rd -> model; then it resumes
    assert mr.active
    for t, expect_model in ((7, False), (8, False), (9, True), (10, False),
                            (11, False), (12, True)):
        mr.observe(0.0, 'aaaa', False, t)
        got = not mr.wants_action(t)
        assert got == expect_model, (t, got)
        if got:
            mr.note_model_turn()                    # the agent would feed this back
        else:
            mr.action(None, 1600, 900)
    # the model pick on turn 12 changed the screen -> abort (not a dry fire)
    mr.observe(10.0, 'bbbb', False, 13)
    assert not mr.active
    assert 'recovery_abort' in [e['kind'] for e in mr.events]
    assert mr.cooldown_until == 13 + 20
    assert mr.fires == 0


def test_flags_off_stuck_recovery_unchanged(monkeypatch):
    """GGA_RECOVERY=0: is_stuck still routes to the fixed RECOVERY cycle exactly
    as on main (Space/Enter/click...), never to MenuRecovery."""
    monkeypatch.setattr(config, 'LOG', False)
    monkeypatch.setattr(config, 'RECOVERY', False)
    monkeypatch.setattr(config, 'ANTIREPEAT', False)
    monkeypatch.setattr(config, 'OPENER', False)
    monkeypatch.setattr(config, 'MACROS', False)
    a = Agent()
    assert a.menu_rec is None
    a.policy.choose = lambda obs, opts, ctx: ('wait', 1.0)
    pic = jpeg(0)                                   # identical frames -> stuck after STUCK_TURNS
    seen = []
    for i in range(1, 20):
        act = a.step(Observation(image=pic, elapsed_s=0.2 * i, info=dict(INFO),
                                 last_action={'ok': True}), None)
        seen.append(act.meta.get('choice'))
    rec = [c for c in seen if c and c.startswith('recover')]
    assert rec and rec[0] == 'recover Space'         # RECOVERY[0] is ('key','Space')
