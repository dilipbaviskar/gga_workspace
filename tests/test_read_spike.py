"""Synthetic P3-A1 result-reader tests; no Kaggle outputs required."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import read_spike


def _write_results(directory, spike=None, status=None):
    directory.mkdir(parents=True, exist_ok=True)
    if spike is not None:
        (directory / 'p3_spike.json').write_text(json.dumps(spike), encoding='utf-8')
    if status is not None:
        (directory / 'planner_status.json').write_text(json.dumps(status), encoding='utf-8')
    return directory


def _passing_spike():
    spike = {
        'schema_version': 1,
        'variant': 'p3-spike-s1',
        'drex_loaded': True,
        'planner_loaded': True,
        'planner_warmup_ok': True,
        'free_vram_after_setup_gb': 8.0,
        'setup_wall_s': 599.9,
        'planner_call_s': 14.99,
        'planner_generated_tokens': None,
        'planner_tokens_per_s': None,
        'drex_alone_median_s': 0.5,
        'drex_under_planner_median_s': 0.6,
        'drex_contention_ratio': 1.2,
    }
    spike.update({
        'events_mode_completed': True,
        'events_mode_window_s': 90.0,
        'events_mode_drex_decisions': [
            {'index': index, 'latency_s': 0.6} for index in range(60)
        ],
        'events_mode_planner_calls': [
            {'latency_s': 0.2, 'busy_s': 0.2} for _ in range(23)
        ],
    })
    return spike


def _passing_status():
    return {
        'schema_version': 1,
        'ok': True,
        'setup_wall_s': 599.9,
        'free_vram_gb': 8.0,
        'used_vram_gb': 80.0,
        'total_vram_gb': 88.0,
        'failure_stage': None,
        'error': None,
    }


def test_all_criteria_pass_at_inclusive_and_strict_thresholds(tmp_path):
    output = _write_results(tmp_path / 's1', _passing_spike(), _passing_status())
    report = read_spike.evaluate(output)
    assert report['verdict'] == 'PASS'
    assert report['criteria'] == {
        'both_models_loaded': 'PASS',
        'vram_headroom': 'PASS',
        'setup_time': 'PASS',
        'planner_latency': 'PASS',
        'drex_contention': 'PASS',
    }
    assert report['events_mode_verdict'] == 'PASS'
    assert report['periodic_mode_verdict'] == 'PASS'
    assert report['source_dir'] == str(output)


def test_low_vram_fails_with_named_criterion(tmp_path):
    spike = _passing_spike()
    spike['free_vram_after_setup_gb'] = 7.99
    report = read_spike.evaluate(_write_results(tmp_path / 'vram', spike, _passing_status()))
    assert report['criteria']['vram_headroom'] == 'FAIL'
    assert report['first_failure'] == 'vram_headroom'
    assert report['verdict'] == 'FAIL'


def test_contention_above_limit_fails(tmp_path):
    spike = _passing_spike()
    spike['drex_contention_ratio'] = 1.2001
    report = read_spike.evaluate(_write_results(tmp_path / 'contention', spike, _passing_status()))
    assert report['criteria']['drex_contention'] == 'FAIL'


def test_events_and_periodic_verdicts_use_duty_cycle_metrics(tmp_path):
    spike = _passing_spike()
    spike['drex_contention_ratio'] = 1.94
    spike['events_mode_drex_decisions'] = [
        {'index': index, 'latency_s': 0.62} for index in range(60)
    ]
    report = read_spike.evaluate(
        _write_results(tmp_path / 'events', spike, _passing_status())
    )
    assert report['verdict'] == 'FAIL'
    assert report['events_mode_verdict'] == 'PASS'
    assert report['events_mode']['median_inflation'] == pytest.approx(0.24)
    assert report['events_mode']['delayed_share'] == 1.0
    assert report['events_mode']['planner_busy_fraction'] == pytest.approx(23 * 0.2 / 90)
    assert report['periodic_mode_verdict'] == 'FAIL'
    assert report['worst_case_continuous_ratio'] == 1.94


def test_events_mode_fails_when_drex_p95_exceeds_1_5_seconds(tmp_path):
    spike = _passing_spike()
    spike['events_mode_drex_decisions'] = [
        {'index': index, 'latency_s': 1.6 if index < 4 else 0.6}
        for index in range(60)
    ]
    report = read_spike.evaluate(
        _write_results(tmp_path / 'p95', spike, _passing_status())
    )
    assert report['events_mode']['p95_s'] == 1.6
    assert report['events_mode_criteria']['drex_p95_under_1_5s'] == 'FAIL'
    assert report['periodic_mode_verdict'] == 'PASS'


def test_events_mode_fails_when_median_inflation_exceeds_25_percent(tmp_path):
    spike = _passing_spike()
    spike['events_mode_drex_decisions'] = [
        {'index': index, 'latency_s': 0.63} for index in range(60)
    ]
    report = read_spike.evaluate(
        _write_results(tmp_path / 'inflation', spike, _passing_status())
    )
    assert report['events_mode_criteria']['median_inflation_under_25pct'] == 'FAIL'
    assert report['periodic_mode_criteria']['duty_cycle_median_ratio_under_1_2'] == 'FAIL'


def test_recorded_oom_fails_but_retains_drex_measurement(tmp_path):
    spike = {
        'schema_version': 1,
        'variant': 'p3-spike-s1',
        'drex_loaded': True,
        'planner_loaded': False,
        'planner_error_stage': 'load_model',
        'planner_error_type': 'OutOfMemoryError',
        'planner_error': 'CUDA out of memory during first generation',
        'drex_alone_median_s': 0.42,
    }
    status = {
        'schema_version': 1,
        'ok': False,
        'failure_stage': 'load_model',
        'error_type': 'OutOfMemoryError',
        'error': 'CUDA out of memory during first generation',
    }
    report = read_spike.evaluate(_write_results(tmp_path / 'oom', spike, status))
    assert report['criteria']['both_models_loaded'] == 'FAIL'
    assert report['verdict'] == 'FAIL'
    assert report['drex_alone_median_s'] == 0.42
    assert report['planner_call_s'] is None


def test_missing_outputs_and_metrics_are_unknown_not_zero_filled(tmp_path):
    empty = read_spike.evaluate(_write_results(tmp_path / 'empty'))
    assert empty['verdict'] == 'UNKNOWN'
    assert all(value == 'UNKNOWN' for value in empty['criteria'].values())

    partial_spike = {'planner_loaded': True, 'drex_loaded': True}
    partial_status = {'ok': True}
    partial = read_spike.evaluate(
        _write_results(tmp_path / 'partial', partial_spike, partial_status)
    )
    assert partial['criteria']['both_models_loaded'] == 'PASS'
    assert partial['criteria']['vram_headroom'] == 'UNKNOWN'
    assert partial['free_vram_gb'] is None


def test_strict_setup_and_planner_latency_boundaries_fail(tmp_path):
    spike = _passing_spike()
    spike['setup_wall_s'] = 600
    spike['planner_call_s'] = 15
    status = _passing_status()
    status['setup_wall_s'] = 600
    report = read_spike.evaluate(_write_results(tmp_path / 'boundaries', spike, status))
    assert report['criteria']['setup_time'] == 'FAIL'
    assert report['criteria']['planner_latency'] == 'FAIL'


def test_reader_rejects_success_metrics_after_planner_failure(tmp_path):
    spike = _passing_spike()
    spike['planner_warmup_ok'] = False
    spike['planner_error_stage'] = 'warmup'
    output = _write_results(tmp_path / 'inconsistent', spike, _passing_status())
    with pytest.raises(read_spike.SpikeDataError, match='cannot be recorded after'):
        read_spike.evaluate(output)


@pytest.mark.parametrize(
    'contents, message',
    [
        ('{bad json', 'cannot read valid JSON'),
        ('[]', 'must contain a JSON object'),
        ('{"planner_loaded":"yes"}', 'planner_loaded must be a boolean'),
    ],
)
def test_malformed_outputs_fail_with_nonzero_cli_status(tmp_path, capsys, contents, message):
    output = tmp_path / 'malformed'
    output.mkdir()
    (output / 'p3_spike.json').write_text(contents, encoding='utf-8')
    assert read_spike.main([str(output)]) == 2
    assert message in capsys.readouterr().err


def test_unreadable_output_directory_is_an_error(tmp_path):
    with pytest.raises(read_spike.SpikeDataError, match='output directory'):
        read_spike.evaluate(tmp_path / 'missing')


def test_table_labels_duty_cycle_and_worst_case_metrics(tmp_path, capsys):
    read_spike._print_table([read_spike.evaluate(
        _write_results(tmp_path / 'table', _passing_spike(), _passing_status())
    )])
    output = capsys.readouterr().out
    assert 'Events p95' in output
    assert 'Periodic' in output
    assert 'Worst-case median' in output
    assert 'Worst-case ratio' in output
