"""Read spike outputs and classify legacy, events-mode, and periodic verdicts."""
import argparse
import json
import math
import re
import statistics
import sys
from pathlib import Path

CRITERIA = (
    'both_models_loaded',
    'vram_headroom',
    'setup_time',
    'planner_latency',
    'drex_contention',
)
OOM_WORDS = ('out of memory', 'cuda oom', 'cuda out of memory')


class SpikeDataError(ValueError):
    """Raised when a downloaded spike artifact is malformed or unreadable."""


def _read_object(path: Path):
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SpikeDataError(f'cannot read valid JSON from {path}: {exc}') from exc
    if not isinstance(value, dict):
        raise SpikeDataError(f'{path} must contain a JSON object')
    return value


def _validate_fields(data, path, bool_fields=(), number_fields=(), string_fields=()):
    for field in bool_fields:
        if field in data and data[field] is not None and not isinstance(data[field], bool):
            raise SpikeDataError(f'{path}: {field} must be a boolean or null')
    for field in number_fields:
        value = data.get(field)
        if value is not None:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise SpikeDataError(f'{path}: {field} must be a number or null')
            if not math.isfinite(value) or value < 0:
                raise SpikeDataError(f'{path}: {field} must be finite and non-negative')
    for field in string_fields:
        if field in data and data[field] is not None and not isinstance(data[field], str):
            raise SpikeDataError(f'{path}: {field} must be a string or null')


def _classify(condition):
    if condition is True:
        return 'PASS'
    if condition is False:
        return 'FAIL'
    return 'UNKNOWN'


def _validate_records(spike, path, field, required_number_fields):
    records = spike.get(field)
    if records is None:
        return None
    if not isinstance(records, list):
        raise SpikeDataError(f'{path}: {field} must be a list or null')
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise SpikeDataError(f'{path}: {field}[{index}] must be an object')
        for key in required_number_fields:
            value = record.get(key)
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value < 0
            ):
                raise SpikeDataError(
                    f'{path}: {field}[{index}].{key} must be a finite non-negative number or null'
                )
    return records


def _events_stats(spike, spike_path):
    decisions = _validate_records(
        spike, spike_path, 'events_mode_drex_decisions', ('latency_s',)
    )
    calls = _validate_records(
        spike, spike_path, 'events_mode_planner_calls', ('latency_s', 'busy_s')
    )
    window_s = spike.get('events_mode_window_s')
    if window_s is not None and (
        isinstance(window_s, bool)
        or not isinstance(window_s, (int, float))
        or not math.isfinite(window_s)
        or window_s <= 0
    ):
        raise SpikeDataError(
            f'{spike_path}: events_mode_window_s must be a finite positive number or null'
        )
    if 'events_mode_completed' in spike and not isinstance(
        spike['events_mode_completed'], bool
    ):
        raise SpikeDataError(f'{spike_path}: events_mode_completed must be a boolean')

    latencies = [
        record['latency_s']
        for record in decisions or []
        if record.get('latency_s') is not None
    ]
    alone = spike.get('drex_alone_median_s')
    stats = {
        'sample_count': len(latencies),
        'completed': spike.get('events_mode_completed') is True,
        'median_s': statistics.median(latencies) if latencies else None,
        'p95_s': (
            sorted(latencies)[max(0, math.ceil(0.95 * len(latencies)) - 1)]
            if latencies else None
        ),
        'max_s': max(latencies) if latencies else None,
        'median_inflation': None,
        'delayed_share': None,
        'planner_busy_fraction': None,
        'planner_call_count': len(calls or []),
    }
    if latencies and isinstance(alone, (int, float)) and not isinstance(alone, bool) and alone > 0:
        stats['median_inflation'] = stats['median_s'] / alone - 1.0
        stats['delayed_share'] = sum(latency > 1.2 * alone for latency in latencies) / len(
            latencies
        )
    busy_times = [record.get('busy_s') for record in calls or []]
    if window_s is not None and calls and all(value is not None for value in busy_times):
        busy_s = sum(busy_times)
        stats['planner_busy_fraction'] = busy_s / window_s
    return stats


def _contains_oom(*values):
    return any(
        isinstance(value, str) and (
            any(word in value.lower() for word in OOM_WORDS)
            or re.search(r'\boom\b', value, flags=re.IGNORECASE) is not None
        )
        for value in values
    )


def evaluate(output_dir: Path) -> dict:
    output_dir = Path(output_dir)
    if not output_dir.exists() or not output_dir.is_dir():
        raise SpikeDataError(f'output directory does not exist or is not a directory: {output_dir}')

    spike_path = output_dir / 'p3_spike.json'
    status_path = output_dir / 'planner_status.json'
    spike = _read_object(spike_path)
    status = _read_object(status_path)
    if spike is None:
        spike = {}
    if status is None:
        status = {}

    _validate_fields(
        spike,
        spike_path,
        bool_fields=(
            'drex_loaded',
            'planner_loaded',
            'planner_warmup_ok',
            'events_mode_completed',
        ),
        number_fields=(
            'total_vram_gb',
            'free_vram_after_setup_gb',
            'used_vram_after_setup_gb',
            'setup_wall_s',
            'planner_call_s',
            'planner_generated_tokens',
            'planner_tokens_per_s',
            'drex_alone_median_s',
            'drex_under_planner_median_s',
            'drex_contention_ratio',
            'vram_peak_allocated_gb',
            'events_mode_window_s',
            'events_mode_planner_busy_fraction',
        ),
        string_fields=(
            'variant',
            'gpu_name',
            'planner_error_stage',
            'planner_error_type',
            'planner_error',
            'first_error_stage',
        ),
    )
    probes = spike.get('menu_grounding_probes')
    if probes is not None:
        if not isinstance(probes, list):
            raise SpikeDataError(f'{spike_path}: menu_grounding_probes must be a list or null')
        for index, probe in enumerate(probes):
            if not isinstance(probe, dict):
                raise SpikeDataError(f'{spike_path}: menu_grounding_probes[{index}] must be an object')
            for key in ('target', 'frame'):
                if not isinstance(probe.get(key), str):
                    raise SpikeDataError(
                        f'{spike_path}: menu_grounding_probes[{index}].{key} must be a string'
                    )
            for key in ('raw_output',):
                if probe.get(key) is not None and not isinstance(probe[key], str):
                    raise SpikeDataError(
                        f'{spike_path}: menu_grounding_probes[{index}].{key} must be a string or null'
                    )
            latency = probe.get('latency_s')
            if latency is not None and (
                isinstance(latency, bool)
                or not isinstance(latency, (int, float))
                or not math.isfinite(latency)
                or latency < 0
            ):
                raise SpikeDataError(
                    f'{spike_path}: menu_grounding_probes[{index}].latency_s must be a finite non-negative number or null'
                )
            tokens = probe.get('generated_tokens')
            if tokens is not None and (
                isinstance(tokens, bool) or not isinstance(tokens, int) or tokens < 0
            ):
                raise SpikeDataError(
                    f'{spike_path}: menu_grounding_probes[{index}].generated_tokens must be a non-negative integer or null'
                )
    events = _events_stats(spike, spike_path)
    _validate_fields(
        status,
        status_path,
        bool_fields=('ok',),
        number_fields=(
            'free_vram_gb',
            'used_vram_gb',
            'total_vram_gb',
            'setup_wall_s',
        ),
        string_fields=('stage', 'failure_stage', 'error_type', 'error', 'memory_error'),
    )
    if 'schema_version' in spike and (
        isinstance(spike['schema_version'], bool) or not isinstance(spike['schema_version'], int)
    ):
        raise SpikeDataError(f'{spike_path}: schema_version must be an integer')
    if 'schema_version' in status and (
        isinstance(status['schema_version'], bool) or not isinstance(status['schema_version'], int)
    ):
        raise SpikeDataError(f'{status_path}: schema_version must be an integer')
    if isinstance(spike.get('errors'), list):
        for index, error in enumerate(spike['errors']):
            if not isinstance(error, dict) or not isinstance(error.get('stage'), str):
                raise SpikeDataError(f'{spike_path}: errors[{index}] must have a string stage')
            for key in ('error_type', 'error'):
                if key in error and not isinstance(error[key], str):
                    raise SpikeDataError(f'{spike_path}: errors[{index}].{key} must be a string')
    elif 'errors' in spike and spike['errors'] is not None:
        raise SpikeDataError(f'{spike_path}: errors must be a list or null')
    if (
        spike.get('planner_warmup_ok') is False
        and spike.get('planner_call_s') is not None
    ) or (
        spike.get('planner_error_stage') in {'warmup', 'timed_generate'}
        and spike.get('planner_call_s') is not None
    ):
        raise SpikeDataError(
            f'{spike_path}: planner_call_s cannot be recorded after a warm-up or generate failure'
        )

    spike_planner = spike.get('planner_loaded')
    status_planner = status.get('ok')
    if spike_planner is not None and status_planner is not None and spike_planner != status_planner:
        raise SpikeDataError(
            f'{output_dir}: planner_loaded conflicts between p3_spike.json and planner_status.json'
        )
    planner_loaded = spike_planner if spike_planner is not None else status_planner
    drex_loaded = spike.get('drex_loaded')
    setup_error = status.get('ok') is False
    errors = spike.get('errors') or []
    error_texts = [spike.get('planner_error'), status.get('error')]
    error_texts.extend(error.get('error') for error in errors if isinstance(error, dict))
    oom = _contains_oom(*error_texts)
    explicit_load_error = (
        setup_error
        or (planner_loaded is False and spike.get('planner_error_stage') is not None)
        or any(
            isinstance(error, dict) and error.get('stage') == 'planner_setup_inconsistent'
            for error in errors
        )
        or (
            drex_loaded is False
            and any(
                isinstance(error, dict) and error.get('stage') == 'drex_setup'
                for error in errors
            )
        )
        or any(
            isinstance(error, dict) and error.get('stage') in {
                'planner_warmup', 'planner_timed_generate'
            }
            and _contains_oom(error.get('error'))
            for error in errors
        )
    )
    both_loaded = (
        'FAIL' if oom or explicit_load_error
        else 'PASS' if drex_loaded is True and planner_loaded is True
        else 'UNKNOWN'
    )

    free_vram = spike.get('free_vram_after_setup_gb')
    if free_vram is None:
        free_vram = status.get('free_vram_gb')
    vram = (
        _classify(free_vram >= 8.0)
        if both_loaded == 'PASS' and free_vram is not None
        else 'UNKNOWN'
    )

    setup_time = spike.get('setup_wall_s')
    if setup_time is None:
        setup_time = status.get('setup_wall_s')
    setup = (
        _classify(setup_time < 600.0)
        if both_loaded == 'PASS' and setup_time is not None
        else 'UNKNOWN'
    )

    planner_latency = spike.get('planner_call_s')
    latency = (
        _classify(planner_latency < 15.0)
        if both_loaded == 'PASS' and planner_latency is not None
        else 'UNKNOWN'
    )

    alone = spike.get('drex_alone_median_s')
    under = spike.get('drex_under_planner_median_s')
    ratio = spike.get('drex_contention_ratio')
    if ratio is None and alone is not None and alone > 0 and under is not None:
        ratio = under / alone
    contention = (
        _classify(ratio <= 1.2)
        if both_loaded == 'PASS' and ratio is not None
        else 'UNKNOWN'
    )

    criteria = dict(zip(CRITERIA, (both_loaded, vram, setup, latency, contention)))
    verdict = (
        'FAIL' if 'FAIL' in criteria.values()
        else 'UNKNOWN' if 'UNKNOWN' in criteria.values()
        else 'PASS'
    )

    base_criteria = {
        key: value for key, value in criteria.items() if key != 'drex_contention'
    }
    event_complete = (
        events['completed']
        and events['sample_count'] >= 60
        and events['planner_call_count'] > 0
    )
    event_criteria = dict(base_criteria)
    event_criteria['duty_cycle_sample_count'] = (
        'UNKNOWN' if spike.get('events_mode_drex_decisions') is None
        else 'PASS' if events['sample_count'] >= 60
        else 'FAIL'
    )
    event_criteria['drex_p95_under_1_5s'] = (
        _classify(events['p95_s'] <= 1.5)
        if event_complete and events['p95_s'] is not None
        else 'UNKNOWN'
    )
    event_criteria['median_inflation_under_25pct'] = (
        _classify(events['median_inflation'] <= 0.25)
        if event_complete and events['median_inflation'] is not None
        else 'UNKNOWN'
    )
    event_criteria['delayed_share_reported'] = (
        'PASS' if event_complete and events['delayed_share'] is not None
        else 'UNKNOWN'
    )
    event_verdict = (
        'FAIL' if 'FAIL' in event_criteria.values()
        else 'UNKNOWN' if 'UNKNOWN' in event_criteria.values()
        else 'PASS'
    )

    periodic_ratio = (
        events['median_s'] / alone
        if event_complete and alone is not None and alone > 0
        else None
    )
    periodic_criteria = dict(base_criteria)
    periodic_criteria['duty_cycle_median_ratio_under_1_2'] = (
        _classify(periodic_ratio <= 1.2) if periodic_ratio is not None else 'UNKNOWN'
    )
    periodic_verdict = (
        'FAIL' if 'FAIL' in periodic_criteria.values()
        else 'UNKNOWN' if 'UNKNOWN' in periodic_criteria.values()
        else 'PASS'
    )

    first_failure = next((name for name in CRITERIA if criteria[name] == 'FAIL'), None)
    error_stage = (
        spike.get('planner_error_stage')
        or status.get('failure_stage')
        or spike.get('first_error_stage')
    )
    return {
        'source_dir': str(output_dir),
        'variant': spike.get('variant') or output_dir.name,
        'planner_loaded': planner_loaded,
        'free_vram_gb': free_vram,
        'setup_wall_s': setup_time,
        'planner_call_s': planner_latency,
        'planner_tokens_per_s': spike.get('planner_tokens_per_s'),
        'drex_alone_median_s': alone,
        'drex_under_planner_median_s': under,
        'drex_contention_ratio': ratio,
        'criteria': criteria,
        'verdict': verdict,
        'events_mode': events,
        'events_mode_criteria': event_criteria,
        'events_mode_verdict': event_verdict,
        'periodic_mode_median_ratio': periodic_ratio,
        'periodic_mode_criteria': periodic_criteria,
        'periodic_mode_verdict': periodic_verdict,
        'worst_case_continuous_median_s': (
            spike.get('worst_case_continuous_median_s')
            if spike.get('worst_case_continuous_median_s') is not None
            else under
        ),
        'worst_case_continuous_ratio': (
            spike.get('worst_case_continuous_ratio')
            if spike.get('worst_case_continuous_ratio') is not None
            else ratio
        ),
        'first_failure': first_failure,
        'error_stage': error_stage,
    }


def _display(value, digits=2):
    if value is None:
        return 'UNKNOWN'
    if isinstance(value, float):
        return f'{value:.{digits}f}'
    return str(value)


def _print_table(results):
    columns = (
        ('Variant', 'variant'),
        ('Source', 'source_dir'),
        ('Loaded', 'planner_loaded'),
        ('Free GB', 'free_vram_gb'),
        ('Setup s', 'setup_wall_s'),
        ('Synthetic s', 'planner_call_s'),
        ('Tokens/s', 'planner_tokens_per_s'),
        ('Drex alone', 'drex_alone_median_s'),
        ('Events median', 'events_median_s'),
        ('Events p95', 'events_p95_s'),
        ('Events max', 'events_max_s'),
        ('Inflation', 'events_median_inflation'),
        ('Delayed share', 'events_delayed_share'),
        ('Planner busy', 'events_planner_busy_fraction'),
        ('Periodic', 'periodic_mode_verdict'),
        ('Worst-case median', 'worst_case_continuous_median_s'),
        ('Worst-case ratio', 'worst_case_continuous_ratio'),
        ('Events', 'events_mode_verdict'),
        ('Legacy G2', 'verdict'),
        ('Error stage', 'error_stage'),
    )
    widths = {
        label: max(
            len(label),
            *(
                len(_display(
                    item['events_mode'][key.removeprefix('events_')]
                    if key.startswith('events_') and key.removeprefix('events_') in item['events_mode']
                    else item[key]
                ))
                for item in results
            ),
        )
        for label, key in columns
    }
    print('  '.join(label.ljust(widths[label]) for label, _ in columns))
    print('  '.join('-' * widths[label] for label, _ in columns))
    for result in results:
        values = {
            'events_median_s': result['events_mode']['median_s'],
            'events_p95_s': result['events_mode']['p95_s'],
            'events_max_s': result['events_mode']['max_s'],
            'events_median_inflation': result['events_mode']['median_inflation'],
            'events_delayed_share': result['events_mode']['delayed_share'],
            'events_planner_busy_fraction': result['events_mode']['planner_busy_fraction'],
            'worst_case_continuous_ratio': result['worst_case_continuous_ratio'],
        }
        values.update(result)
        print('  '.join(
            _display(values[key]).ljust(widths[label])
            for label, key in columns
        ))
        print('  Legacy G2 criteria: ' + ', '.join(
            f'{name}={state}' for name, state in result['criteria'].items()
        ))
        print('  Events criteria: ' + ', '.join(
            f'{name}={state}' for name, state in result['events_mode_criteria'].items()
        ))
        print('  Periodic criteria: ' + ', '.join(
            f'{name}={state}' for name, state in result['periodic_mode_criteria'].items()
        ))
        if result['first_failure']:
            print(
                f"  Legacy G2 first failure: {result['first_failure']}"
                + (f" at {result['error_stage']}" if result['error_stage'] else '')
            )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output_dirs', nargs='+', type=Path)
    args = parser.parse_args(argv)
    try:
        results = [evaluate(path) for path in args.output_dirs]
    except (OSError, SpikeDataError) as exc:
        print(f'read_spike: {exc}', file=sys.stderr)
        return 2
    _print_table(results)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
