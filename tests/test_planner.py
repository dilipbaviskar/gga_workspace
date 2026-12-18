"""Planner parsing, request lifecycle, and background-thread tests (no GPU)."""
import importlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from gga_agent import config
from gga_agent import planner as planner_module
from gga_agent.telemetry import Telemetry

CARD_TEXT = '{"mode":"menu","label":"PLAY","x":500,"y":300,"key":""}'
CARD = {'mode': 'menu', 'label': 'PLAY', 'key': '', 'x': 500 / 999, 'y': 300 / 999}


class RecordingTelemetry:
    def __init__(self):
        self.records = []

    def write(self, **record):
        self.records.append(record)


def _wait_idle(planner, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with planner._lock:
            if planner._req is None and planner._inflight is None:
                return
        time.sleep(0.005)
    raise AssertionError('planner worker did not become idle')


def test_parse_card_valid_truncated_junk_and_wrong_mode():
    parsed = planner_module.parse_card('prefix: ' + CARD_TEXT + ' trailing text')
    assert parsed == CARD
    assert planner_module.parse_card('{"mode":"menu","x":500') is None
    assert planner_module.parse_card('not JSON') is None
    assert planner_module.parse_card('{"mode":"unknown","x":500,"y":300}') is None
    assert planner_module.parse_card(None) is None


def test_parse_card_clamps_coordinates_and_caps_text():
    text = json.dumps({
        'mode': 'dead',
        'label': 'L' * 60,
        'key': 'K' * 30,
        'x': 1500,
        'y': -4,
    })
    parsed = planner_module.parse_card(text)
    assert parsed['x'] == 1.0 and parsed['y'] == 0.0
    assert parsed['label'] == 'L' * 40
    assert parsed['key'] == 'K' * 16


def test_parse_card_without_coordinates_is_valid_but_not_clickable():
    parsed = planner_module.parse_card('{"mode":"play","label":"Playing","key":"Space"}')
    assert parsed == {'mode': 'play', 'label': 'Playing', 'key': 'Space'}
    assert planner_module.parse_card('{"mode":"menu","x":true,"y":10}') is None


def test_parse_point_action_click_wait_garbage_and_clamping():
    assert planner_module.parse_point_action(
        'actions:\nCLICK <point>[[513,631]]</point><|im_end|>'
    ) == {'mode': 'menu', 'x': 0.513, 'y': 0.631, 'label': ''}
    assert planner_module.parse_point_action(
        'actions:\nWAIT<|im_end|>'
    ) == {'mode': 'play'}
    assert planner_module.parse_point_action(
        'CLICK <point>[[-4,1201]]</point>'
    ) == {'mode': 'menu', 'x': 0.0, 'y': 1.0, 'label': ''}
    assert planner_module.parse_point_action('not an action') is None


def test_planner_targets_extracts_click_phrases_and_ignores_key_only_briefs():
    assert planner_module.planner_targets('Click PLAY to start') == ['play', 'start']
    assert planner_module.planner_targets('Press the OK button to continue') == [
        'ok', 'continue'
    ]
    assert planner_module.planner_targets('Click the betting button') == ['betting']
    assert planner_module.planner_targets('Press the restart button') == ['restart']
    assert planner_module.planner_targets('Press Space and use arrow keys') == []


def test_planner_thread_dispatches_backend_specific_parser():
    class OSAtlasFakeBackend:
        parse = staticmethod(planner_module.parse_point_action)

        def generate(self, jpeg, brief, reason, recent):
            return 'CLICK <point>[[250,750]]</point>'

    planner = planner_module.PlannerThread(OSAtlasFakeBackend(), sync=True)
    planner.new_game(1)
    assert planner.request(b'frame', 'brief', 'start', [])
    assert planner.card == {
        'mode': 'menu', 'x': 0.25, 'y': 0.75, 'label': ''
    }


def test_planner_import_does_not_load_torch_or_pillow():
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env['PYTHONPATH'] = str(root / 'src')
    code = (
        'import sys; from gga_agent import planner; '
        'assert "torch" not in sys.modules; assert "PIL" not in sys.modules'
    )
    subprocess.run(
        [sys.executable, '-c', code],
        cwd=root,
        env=env,
        check=True,
        timeout=10,
    )


def test_planner_coalesces_same_reason_while_generating():
    class ReentrantBackend:
        def __init__(self):
            self.thread = None
            self.calls = 0
            self.duplicate_accepted = None

        def generate(self, jpeg, brief, reason, recent):
            self.calls += 1
            self.duplicate_accepted = self.thread.request(
                b'inner', brief, reason, recent
            )
            return CARD_TEXT

    backend = ReentrantBackend()
    planner = planner_module.PlannerThread(backend, sync=True)
    backend.thread = planner
    planner.new_game(4)
    assert planner.request(b'outer', 'brief', 'start', [])
    assert backend.calls == 1
    assert backend.duplicate_accepted is False
    assert planner.calls == 1


def test_planner_respects_per_game_call_budget(monkeypatch):
    monkeypatch.setattr(config, 'PLANNER_MAX_CALLS', 2)
    backend = planner_module.FakeBackend(CARD_TEXT)
    planner = planner_module.PlannerThread(backend, sync=True)
    planner.new_game(1)
    assert planner.request(b'a', '', 'start', [])
    assert planner.request(b'b', '', 'stuck', [])
    assert not planner.request(b'c', '', 'periodic', [])
    assert planner.calls == 2
    assert len(backend.requests) == 2


def test_planner_drops_answer_if_game_changes_during_generation():
    class NewGameBackend:
        def __init__(self):
            self.thread = None

        def generate(self, jpeg, brief, reason, recent):
            self.thread.new_game(2)
            return CARD_TEXT

    backend = NewGameBackend()
    planner = planner_module.PlannerThread(backend, sync=True)
    backend.thread = planner
    planner.new_game(1)
    assert planner.request(b'frame', '', 'start', [])
    assert planner.game == 2
    assert planner.card is None
    assert planner.calls == 0


def test_planner_oom_disables_it_and_other_errors_do_not_escape():
    class FailingBackend:
        def __init__(self, error):
            self.error = error

        def generate(self, jpeg, brief, reason, recent):
            raise self.error

    tel = RecordingTelemetry()
    oom = planner_module.PlannerThread(
        FailingBackend(RuntimeError('CUDA out of memory')), tel=tel, sync=True
    )
    oom.new_game(1)
    assert oom.request(b'frame', '', 'start', [])
    assert oom.disabled is True
    assert oom.calls == 1
    assert not oom.request(b'next', '', 'stuck', [])
    assert tel.records[-1]['event'] == 'planner'
    assert tel.records[-1]['ok'] is False

    other = planner_module.PlannerThread(
        FailingBackend(ValueError('bad frame')), sync=True
    )
    other.new_game(1)
    assert other.request(b'frame', '', 'start', [])
    assert other.disabled is False
    assert other.card is None


def test_take_click_ttl_consumption_and_bad_coordinate_tolerance(monkeypatch):
    monkeypatch.setattr(config, 'PLANNER_TTL_S', 6.0)
    planner = planner_module.PlannerThread(planner_module.FakeBackend(CARD_TEXT), sync=True)
    planner.new_game(1)
    planner.request(b'frame', '', 'start', [])
    card_time = planner.card_t
    assert planner.take_click(card_time + 6.01) is None
    card = planner.take_click(card_time + 6.0)
    assert card == CARD
    assert planner.take_click(card_time + 6.0) is None

    planner.request(b'frame2', '', 'stuck', [])
    planner.mark_bad(CARD['x'] + 0.02, CARD['y'] - 0.02)
    assert planner.take_click(planner.card_t + 0.01) is None


def test_take_click_rejects_cards_without_a_point():
    planner = planner_module.PlannerThread(
        planner_module.FakeBackend('{"mode":"menu","label":"PLAY"}'), sync=True
    )
    planner.new_game(1)
    planner.request(b'frame', '', 'start', [])
    assert planner.card == {'mode': 'menu', 'label': 'PLAY', 'key': ''}
    assert planner.take_click() is None


def test_fake_backend_returns_configured_text_after_optional_delay():
    backend = planner_module.FakeBackend('answer', delay=0.001)
    assert backend.generate(b'jpeg', 'brief', 'start', []) == 'answer'
    assert backend.requests == [(b'jpeg', 'brief', 'start', [])]


def test_async_planner_thread_smoke_and_telemetry_jsonl(tmp_path):
    telemetry = Telemetry(True, str(tmp_path))
    backend = planner_module.FakeBackend(CARD_TEXT, delay=0.01)
    planner = planner_module.PlannerThread(backend, tel=telemetry)
    planner.new_game(1)
    payload = bytearray(b'frame-snapshot')
    assert planner.request(payload, 'brief', 'start', ['one'])
    payload[:] = b'mutated-frame'
    assert not planner.request(b'duplicate', 'brief', 'start', ['one'])
    _wait_idle(planner)
    assert backend.requests[0][0] == b'frame-snapshot'
    assert backend.requests[0][3] == ['one']

    for index in range(100):
        planner.request(b'jpeg', 'brief', f'reason-{index}', [str(index)])
        planner.take_click()
    _wait_idle(planner)
    assert 1 <= planner.calls <= config.PLANNER_MAX_CALLS

    telemetry.fh.flush()
    log_path = next(tmp_path.glob('agent_*.jsonl'))
    records = [json.loads(line) for line in log_path.read_text().splitlines()]
    assert records
    assert all(record['event'] == 'planner' for record in records)
    assert all(record['game'] == 1 for record in records)


def test_telemetry_serializes_concurrent_writes(tmp_path):
    telemetry = Telemetry(True, str(tmp_path))

    def write_batch(writer_id):
        for index in range(50):
            telemetry.write(writer=writer_id, index=index)

    writers = [threading.Thread(target=write_batch, args=(i,)) for i in range(4)]
    for writer in writers:
        writer.start()
    for writer in writers:
        writer.join(timeout=5)
        assert not writer.is_alive()

    telemetry.fh.flush()
    log_path = next(tmp_path.glob('agent_*.jsonl'))
    records = [json.loads(line) for line in log_path.read_text().splitlines()]
    assert len(records) == 200
    assert len({(record['writer'], record['index']) for record in records}) == 200


def test_config_planner_flags_default_off(monkeypatch):
    names = {
        'GGA_PLANNER': 'PLANNER',
        'GGA_PLANNER_MODE': 'PLANNER_MODE',
        'GGA_PLANNER_EVERY_S': 'PLANNER_EVERY_S',
        'GGA_PLANNER_IMG': 'PLANNER_IMG',
        'GGA_PLANNER_MAXTOK': 'PLANNER_MAXTOK',
        'GGA_PLANNER_TTL_S': 'PLANNER_TTL_S',
        'GGA_PLANNER_MAX_CALLS': 'PLANNER_MAX_CALLS',
        'GGA_PLANNER_CARD_TO_DREX': 'PLANNER_CARD_TO_DREX',
    }
    original = {name: getattr(config, attribute) for name, attribute in names.items()}
    with monkeypatch.context() as isolated:
        for name in names:
            isolated.delenv(name, raising=False)
        importlib.reload(config)
        assert config.PLANNER is False
        assert config.PLANNER_MODE == 'events'
        assert config.PLANNER_EVERY_S == 8.0
        assert config.PLANNER_IMG == 768.0
        assert config.PLANNER_MAXTOK == 48
        assert config.PLANNER_TTL_S == 6.0
        assert config.PLANNER_MAX_CALLS == 40
        assert config.PLANNER_CARD_TO_DREX is False
    for attribute, value in original.items():
        setattr(config, attribute, value)
