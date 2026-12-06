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
