"""Synthetic grounding-score coverage for hits, misses, parsing, keys, and sweep ranks."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import score_grounding as sg


def _box_around(point, radius=0.004):
    x, y = point
    return [x - radius, y - radius, x + radius, y + radius]


def test_score_grounding_synthetic_cases(tmp_path, capsys):
    cells = sg.sweep_cells()
    rank = 5
    sweep_box = _box_around(cells[rank - 1])
    labels = {
        'hit.jpg': {'needs': 'click', 'box': sweep_box, 'game': 'g1', 'genre': 'Arcade'},
        'miss.jpg': {'needs': 'click', 'box': [0.94, 0.94, 0.99, 0.99],
                     'game': 'g2', 'genre': 'Puzzle'},
        'bad-parse.jpg': {'needs': 'click', 'box': [0.0, 0.0, 0.05, 0.05],
                          'game': 'g2', 'genre': 'Puzzle'},
        'key.jpg': {'needs': 'key', 'key': 'Space', 'game': 'g3', 'genre': 'Arcade'},
    }
    results = {
        'model_name': 'Gemma',
        'results': [
            {'file': 'hit.jpg', 'parsed_card': {'mode': 'click', 'x': cells[rank - 1][0],
                                                'y': cells[rank - 1][1]},
             'parse_ok': True, 'latency_s': 1.0, 'game': 'g1', 'genre': 'Arcade'},
            {'file': 'miss.jpg', 'parsed_card': {'mode': 'click', 'x': 0.9, 'y': 0.9},
             'parse_ok': True, 'latency_s': 2.0, 'game': 'g2', 'genre': 'Puzzle'},
            {'file': 'bad-parse.jpg', 'parsed_card': None,
             'parse_ok': False, 'latency_s': 3.0, 'game': 'g2', 'genre': 'Puzzle'},
            {'file': 'key.jpg', 'parsed_card': {'mode': 'key', 'key': 'space'},
             'parse_ok': True, 'latency_s': 4.0, 'game': 'g3', 'genre': 'Arcade'},
        ],
    }

    result_path = tmp_path / 'grounding_results.json'
    labels_path = tmp_path / 'labels.json'
    result_path.write_text(json.dumps(results), encoding='utf-8')
    labels_path.write_text(json.dumps(labels), encoding='utf-8')

    metrics = sg.score(sg._read_json(result_path), sg._read_json(labels_path))
    assert metrics['click_total'] == 3
    assert metrics['click_hits'] == 1
    assert metrics['hit_rate'] == 1 / 3
    assert metrics['parse_ok_count'] == 3
    assert metrics['parse_ok_rate'] == 3 / 4
    assert metrics['key_correct'] == 1
    assert metrics['key_accuracy'] == 1.0
    assert metrics['sweep_ranks'][0] == rank
    assert metrics['sweep_rank_median'] == rank
    assert metrics['latency_median_s'] == 2.5
    assert metrics['latency_p95_s'] == 3.85
    assert metrics['sweep_within_24_share'] == 1 / 3
    assert metrics['g1_verdict'] == 'NO VERDICT'
    assert metrics['trusted_click_total'] == 0
    assert sg.main([str(result_path), str(labels_path), '--model-name', 'small-vlm']) == 0
    output = capsys.readouterr().out
    assert 'Model: small-vlm' in output
    assert 'Per-genre summary' in output
    assert 'Per-game summary' in output
    assert 'G1: NO VERDICT' in output


def test_score_osatlas_multitarget_false_click_wait_and_g1_threshold():
    point = sg.sweep_cells()[0]
    box = _box_around(point, radius=0.01)
    labels = {
        **{
            f'click-{index}.jpg': {
                'needs': 'click', 'box': box, 'confidence': 'high',
            }
            for index in range(8)
        },
        'key.jpg': {'needs': 'key', 'key': 'Space'},
        'none.jpg': {'needs': 'none'},
    }
    click_text = (
        f'actions:\nCLICK <point>[[{point[0] * 1000},{point[1] * 1000}]]'
        '</point><|im_end|>'
    )
    results = {'backend': 'osatlas', 'results': [
        {
            'file': 'click-0.jpg', 'target': 'start', 'backend': 'osatlas',
            'raw_output': 'actions:\nWAIT<|im_end|>', 'latency_s': 0.2,
        },
        {
            'file': 'click-0.jpg', 'target': 'play', 'backend': 'osatlas',
            'raw_output': click_text, 'latency_s': 0.3,
        },
        *[
            {
                'file': f'click-{index}.jpg', 'backend': 'osatlas',
                'raw_output': click_text, 'latency_s': 0.25,
            }
            for index in range(1, 8)
        ],
        {
            'file': 'key.jpg', 'backend': 'osatlas',
            'raw_output': click_text, 'latency_s': 0.2,
        },
        {
            'file': 'none.jpg', 'backend': 'osatlas',
            'raw_output': 'actions:\nWAIT<|im_end|>', 'latency_s': 0.2,
        },
    ]}

    metrics = sg.score(results, labels)
    assert metrics['click_hits'] == 8
    assert metrics['click_scored_total'] == 8
    assert metrics['trusted_click_total'] == 8
    assert metrics['g1_verdict'] == 'PASS'
    assert metrics['false_click_frames'] == 1
    assert metrics['negative_frame_total'] == 2
    assert metrics['false_click_rate'] == 0.5
    assert metrics['wait_count'] == 2
    assert metrics['wait_rate'] == 2 / 11
    assert metrics['latency_median_s'] == 0.25


def test_score_returns_no_verdict_below_eight_trusted_boxes():
    labels = {
        f'click-{index}.jpg': {
            'needs': 'click',
            'box': [0.1, 0.1, 0.2, 0.2],
            'confidence': 'high',
        }
        for index in range(7)
    }
    metrics = sg.score({'results': []}, labels)
    assert metrics['g1_eligible_click_total'] == 7
    assert metrics['g1_verdict'] == 'NO VERDICT'


def test_missing_click_result_counts_as_miss_and_parse_failure():
    cells = sg.sweep_cells()
    box = _box_around(cells[0])
    metrics = sg.score({'results': []}, {'missing.jpg': {'needs': 'click', 'box': box}})
    assert metrics['click_total'] == 1
    assert metrics['click_hits'] == 0
    assert metrics['parse_ok_rate'] == 0


def test_click_hit_uses_two_percent_box_tolerance():
    labels = {'frame.jpg': {'needs': 'click', 'box': [0.4, 0.4, 0.5, 0.5]}}
    results = {'results': [{
        'file': 'frame.jpg', 'parsed_card': {'x': 0.519, 'y': 0.5},
        'parse_ok': True, 'latency_s': 0.1,
    }]}
    assert sg.score(results, labels)['click_hits'] == 1


def test_effective_box_takes_precedence_over_visual_box():
    labels = {'frame.jpg': {
        'needs': 'click', 'box': [0.8, 0.8, 0.9, 0.9],
        'effective_box': [0.2, 0.2, 0.4, 0.4],
    }}
    results = {'results': [{
        'file': 'frame.jpg', 'parsed_card': {'x': 0.3, 'y': 0.3},
        'parse_ok': True,
    }]}
    assert sg.score(results, labels)['click_hits'] == 1
