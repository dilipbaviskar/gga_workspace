import io
import sys
import types

import numpy as np
from PIL import Image
from gga.protocol import Observation, validate

from gga_agent import config
from gga_agent.agent import Agent
from gga_agent.action_space import build_options, parse_controls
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


def test_options_validate_and_cap():
    for text in ('', INFO['controls'], 'Click to pop bubbles.'):
        opts = build_options(text)
        assert 1 < len(opts) <= 255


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


def test_agent_survives_exception(monkeypatch):
    monkeypatch.setattr(config, 'LOG', False)
    a = Agent()
    a.policy.choose = lambda *x, **k: 1 / 0
    for i in range(1, 8):
        act = a.step(obs(0.2 * i, {'ok': True}, seed=i), None)
    assert act.tool == 'skip'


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
