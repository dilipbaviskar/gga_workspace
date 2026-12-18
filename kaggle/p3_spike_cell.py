import json
import math
import os
import statistics
import threading
import time
from pathlib import Path

import __main__ as m

_output_path = Path('/kaggle/working/p3_spike.json')
_status_path = Path('/kaggle/working/planner_status.json')
_errors = []
_torch = None
_Image = None
_result = {
    'schema_version': 1,
    'variant': None,
    'gpu_name': None,
    'total_vram_gb': None,
    'free_vram_after_setup_gb': None,
    'used_vram_after_setup_gb': None,
    'drex_loaded': None,
    'planner_loaded': None,
    'planner_error_stage': None,
    'planner_error_type': None,
    'planner_error': None,
    'planner_warmup_ok': False,
    'planner_call_s': None,
    'planner_call_context': 'synthetic gray frame; baseline only',
    'planner_generated_tokens': None,
    'planner_tokens_per_s': None,
    'planner_output_prefix': None,
    'drex_alone_median_s': None,
    'drex_under_planner_median_s': None,
    'drex_contention_ratio': None,
    'worst_case_continuous_median_s': None,
    'worst_case_continuous_ratio': None,
    'worst_case_continuous_label': 'worst case: continuous planner generation',
    'menu_frame_sources': [],
    'menu_grounding_probes': [],
    'events_mode_drex_decisions': [],
    'events_mode_drex_median_s': None,
    'events_mode_drex_p95_s': None,
    'events_mode_drex_max_s': None,
    'events_mode_median_inflation': None,
    'events_mode_delayed_share': None,
    'events_mode_planner_calls': [],
    'events_mode_planner_busy_fraction': None,
    'events_mode_window_s': 90.0,
    'events_mode_completed': False,
    'vram_peak_allocated_gb': None,
    'setup_wall_s': None,
}


def _record_error(stage, exc):
    item = {
        'stage': stage,
        'error_type': type(exc).__name__,
        'error': str(exc),
    }
    _errors.append(item)
    print(f"{stage} failed: {item['error_type']}: {item['error']}", flush=True)


def _sync_cuda():
    if _torch is not None and _torch.cuda.is_available():
        _torch.cuda.synchronize()


def _drex_row():
    from gga_agent.policies.drex import INSTRUCTIONS

    image = _Image.new('RGB', (512, 512), (24, 24, 24))
    criteria = {f'click {index}% 50%': None for index in range(100)}
    criteria['wait'] = None
    return {
        'state': 'Brief: warm-up.\nControls: warm-up.\nPrevious action: none',
        'question': {
            'type': 'choice',
            'criteria': criteria,
            'instructions': INSTRUCTIONS,
        },
        'images': [image],
    }


def _drex_median(model, row, count):
    samples = []
    for _ in range(count):
        _sync_cuda()
        started = time.perf_counter()
        model.predict([row])
        _sync_cuda()
        samples.append(time.perf_counter() - started)
    return statistics.median(samples)


def _timed_planner_call(backend, jpeg, brief, reason, recent):
    started = None
    output = None
    error = None
    try:
        _sync_cuda()
        started = time.perf_counter()
        output = backend.generate(jpeg, brief, reason, recent)
        _sync_cuda()
    except Exception as exc:
        error = {
            'error_type': type(exc).__name__,
            'error': str(exc),
        }
        try:
            _sync_cuda()
        except Exception as sync_exc:
            error['sync_error'] = f'{type(sync_exc).__name__}: {sync_exc}'
    elapsed = time.perf_counter() - started if started is not None else None
    tokens = getattr(backend, 'last_generated_tokens', None) if error is None else None
    if not isinstance(tokens, int) or isinstance(tokens, bool) or tokens < 0:
        tokens = None
    return {
        'output': output,
        'latency_s': elapsed,
        'generated_tokens': tokens,
        'error': error,
    }


def _p95(values):
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


try:
    try:
        import torch as _torch
        from PIL import Image as _Image
    except Exception as exc:
        _record_error('spike_imports', exc)

    _result['variant'] = os.environ.get('P3_SPIKE_VARIANT') or 'unspecified'
    _frame_map = getattr(m, 'P3_SPIKE_FRAME_JPEGS', None)
    _menu_frames = []
    if isinstance(_frame_map, dict):
        _menu_frames = [
            (name, image_bytes)
            for name, image_bytes in _frame_map.items()
            if isinstance(name, str) and isinstance(image_bytes, bytes) and image_bytes
        ]
    _result['menu_frame_sources'] = [name for name, _ in _menu_frames]
    if len(_menu_frames) < 3:
        _record_error(
            'menu_frames_load',
            ValueError(f'expected at least 3 embedded JPEG frames, found {len(_menu_frames)}'),
        )

    _planner_status = None
    try:
        _planner_status = json.loads(_status_path.read_text(encoding='utf-8'))
        if not isinstance(_planner_status, dict):
            raise ValueError('planner_status.json must contain a JSON object')
    except FileNotFoundError:
        _record_error('planner_status_missing', FileNotFoundError(str(_status_path)))
    except Exception as exc:
        _record_error('planner_status_read', exc)

    if _planner_status is not None:
        _status_setup = _planner_status.get('setup_wall_s')
        if isinstance(_status_setup, (int, float)) and not isinstance(_status_setup, bool):
            _result['setup_wall_s'] = float(_status_setup)

    _planner_model = getattr(m, 'planner_model', None)
    _planner_processor = getattr(m, 'planner_processor', None)
    if _planner_status is not None and isinstance(_planner_status.get('ok'), bool):
        _result['planner_loaded'] = bool(
            _planner_status['ok'] and _planner_model is not None and _planner_processor is not None
        )
        if _planner_status['ok'] and not _result['planner_loaded']:
            _record_error(
                'planner_setup_inconsistent',
                RuntimeError('setup reported success but planner globals are missing'),
            )
    if _planner_status is not None:
        _result['planner_error_stage'] = _planner_status.get('failure_stage')
        _result['planner_error_type'] = _planner_status.get('error_type')
        _result['planner_error'] = _planner_status.get('error')
        if _planner_status.get('ok') is False and _result['planner_error'] is not None:
            print(
                f"Planner setup failed at {_result['planner_error_stage']}: "
                f"{_result['planner_error_type']}: {_result['planner_error']}",
                flush=True,
            )

    _drex_model = getattr(m, 'model', None)
    _result['drex_loaded'] = bool(
        _drex_model is not None and callable(getattr(_drex_model, 'predict', None))
    )
    if not _result['drex_loaded']:
        _record_error('drex_setup', RuntimeError('expected model.predict global is unavailable'))

    if _torch is not None:
        try:
            if not _torch.cuda.is_available():
                raise RuntimeError('CUDA is unavailable')
            _result['gpu_name'] = _torch.cuda.get_device_name()
            _free, _total = _torch.cuda.mem_get_info()
            _result['total_vram_gb'] = round(_total / 2**30, 3)
            _result['free_vram_after_setup_gb'] = round(_free / 2**30, 3)
            _result['used_vram_after_setup_gb'] = round((_total - _free) / 2**30, 3)
            _torch.cuda.reset_peak_memory_stats()
        except Exception as exc:
            _record_error('gpu_probe', exc)

    if _result['drex_loaded'] and _Image is not None:
        try:
            _row = _drex_row()
            _sync_cuda()
            _drex_model.predict([_row])
            _sync_cuda()
            _result['drex_alone_median_s'] = round(_drex_median(_drex_model, _row, 8), 4)
        except Exception as exc:
            _record_error('drex_alone_probe', exc)

    if _result['planner_loaded'] is True:
        try:
            _backend = getattr(m, 'p3_planner_backend', None)
            if _backend is None:
                from gga_agent.planner import GemmaBackend

                _backend = GemmaBackend(
                    _planner_model, _planner_processor, max_new_tokens=48, side=768
                )
            _image_buffer = __import__('io').BytesIO()
            _Image.new('RGB', (1600, 900), (30, 30, 30)).save(_image_buffer, format='JPEG')
            _jpeg = _image_buffer.getvalue()
            _brief = 'Click PLAY to start.'
            _sync_cuda()
            _backend.generate(_jpeg, _brief, 'start', [])
            _sync_cuda()
            _result['planner_warmup_ok'] = True
        except Exception as exc:
            _result['planner_error_stage'] = 'warmup'
            _result['planner_error_type'] = type(exc).__name__
            _result['planner_error'] = str(exc)
            _record_error('planner_warmup', exc)

        if _result['planner_warmup_ok']:
            try:
                _sync_cuda()
                _started = time.perf_counter()
                _planner_output = _backend.generate(_jpeg, _brief, 'start', [])
                _sync_cuda()
                _planner_elapsed = time.perf_counter() - _started
                _result['planner_call_s'] = round(_planner_elapsed, 3)
                _result['planner_output_prefix'] = str(_planner_output)[:120]
                _generated_tokens = getattr(_backend, 'last_generated_tokens', None)
                if (
                    isinstance(_generated_tokens, int)
                    and not isinstance(_generated_tokens, bool)
                    and _generated_tokens >= 0
                ):
                    _result['planner_generated_tokens'] = _generated_tokens
                    if _planner_elapsed > 0:
                        _result['planner_tokens_per_s'] = round(
                            _generated_tokens / _planner_elapsed, 3
                        )
            except Exception as exc:
                _result['planner_error_stage'] = 'timed_generate'
                _result['planner_error_type'] = type(exc).__name__
                _result['planner_error'] = str(exc)
                _record_error('planner_timed_generate', exc)

        if _result['planner_call_s'] is not None and _menu_frames:
            _targets = ('PLAY', 'START', 'OK', 'RESTART')
            for _index, _target in enumerate(_targets):
                _frame_name, _frame_jpeg = _menu_frames[_index % len(_menu_frames)]
                _brief = (
                    f'Find the {_target} control. Click it if visible; otherwise wait.'
                )
                _probe = _timed_planner_call(
                    _backend, _frame_jpeg, _brief, f'find {_target}', []
                )
                _result['menu_grounding_probes'].append({
                    'target': _target,
                    'frame': _frame_name,
                    'raw_output': (
                        str(_probe['output']) if _probe['output'] is not None else None
                    ),
                    'generated_tokens': _probe['generated_tokens'],
                    'latency_s': _probe['latency_s'],
                    'error': _probe['error'],
                })
                if _probe['error'] is not None:
                    _record_error(
                        f"grounding_probe_{_target.lower()}",
                        RuntimeError(
                            f"{_probe['error']['error_type']}: {_probe['error']['error']}"
                        ),
                    )

        _events_worker_stopped = True
        if (
            _result['planner_call_s'] is not None
            and _result['drex_alone_median_s'] is not None
            and len(_menu_frames) >= 3
        ):
            _events_stop = threading.Event()
            _events_worker_errors = []
            _events_start = time.perf_counter()
            _events_deadline = _events_start + _result['events_mode_window_s']
            _events_call_busy_s = []
            _targets = ('PLAY', 'START', 'OK', 'RESTART')
            _period_s = 4.0

            def _events_planner_worker():
                _call_index = 0
                _next_due = _events_start
                while not _events_stop.is_set():
                    _wait_s = _next_due - time.perf_counter()
                    if _wait_s > 0 and _events_stop.wait(_wait_s):
                        return
                    _call_started = time.perf_counter()
                    if _call_started >= _events_deadline:
                        return
                    _frame_name, _frame_jpeg = _menu_frames[
                        _call_index % len(_menu_frames)
                    ]
                    _target = _targets[_call_index % len(_targets)]
                    _brief = (
                        f'Find the {_target} control. Click it if visible; otherwise wait.'
                    )
                    _call = _timed_planner_call(
                        _backend, _frame_jpeg, _brief, f'find {_target}', []
                    )
                    _busy_s = (
                        None
                        if _call['latency_s'] is None
                        else max(
                            0.0,
                            min(_call['latency_s'], _events_deadline - _call_started),
                        )
                    )
                    _events_call_busy_s.append(_busy_s)
                    _call_record = {
                        'frame': _frame_name,
                        'target': _target,
                        'latency_s': _call['latency_s'],
                        'generated_tokens': _call['generated_tokens'],
                        'busy_s': _busy_s,
                        'error': _call['error'],
                    }
                    _result['events_mode_planner_calls'].append(_call_record)
                    if _call['error'] is not None:
                        _events_worker_errors.append(_call['error'])
                        return
                    _call_index += 1
                    _next_due += _period_s
                    while _next_due <= time.perf_counter():
                        _next_due += _period_s

            _events_worker = threading.Thread(
                target=_events_planner_worker, daemon=True
            )
            try:
                _events_worker.start()
                for _decision_index in range(64):
                    if time.perf_counter() >= _events_deadline:
                        break
                    try:
                        _sync_cuda()
                        _decision_started = time.perf_counter()
                        _drex_model.predict([_row])
                        _sync_cuda()
                        _decision_latency = time.perf_counter() - _decision_started
                        _result['events_mode_drex_decisions'].append({
                            'index': _decision_index,
                            'latency_s': _decision_latency,
                        })
                    except Exception as exc:
                        _record_error('events_mode_drex_decision', exc)
                        break
                while time.perf_counter() < _events_deadline:
                    time.sleep(min(0.1, _events_deadline - time.perf_counter()))
            except Exception as exc:
                _record_error('events_mode_probe', exc)
            finally:
                _events_stop.set()
                if _events_worker.is_alive():
                    _events_worker.join(timeout=30)
                if _events_worker.is_alive():
                    _events_worker_stopped = False
                    _events_worker_errors.append({
                        'error_type': 'TimeoutError',
                        'error': 'events planner worker did not stop within 30 seconds',
                    })
                _events_elapsed = time.perf_counter() - _events_start
                _events_latencies = [
                    decision['latency_s']
                    for decision in _result['events_mode_drex_decisions']
                ]
                if _events_latencies:
                    _result['events_mode_drex_median_s'] = statistics.median(
                        _events_latencies
                    )
                    _result['events_mode_drex_p95_s'] = _p95(_events_latencies)
                    _result['events_mode_drex_max_s'] = max(_events_latencies)
                    if _result['drex_alone_median_s'] > 0:
                        _result['events_mode_median_inflation'] = (
                            _result['events_mode_drex_median_s']
                            / _result['drex_alone_median_s']
                        ) - 1.0
                        _result['events_mode_delayed_share'] = sum(
                            latency > 1.2 * _result['drex_alone_median_s']
                            for latency in _events_latencies
                        ) / len(_events_latencies)
                if _events_call_busy_s and all(
                    busy_s is not None for busy_s in _events_call_busy_s
                ):
                    _result['events_mode_planner_busy_fraction'] = (
                        sum(_events_call_busy_s) / _result['events_mode_window_s']
                    )
                _result['events_mode_completed'] = (
                    len(_events_latencies) >= 60
                    and not _events_worker_errors
                    and _events_elapsed >= _result['events_mode_window_s']
                    and not _events_worker.is_alive()
                )
                if _events_worker_errors:
                    _record_error(
                        'events_mode_planner_call',
                        RuntimeError(
                            '; '.join(
                                f"{error['error_type']}: {error['error']}"
                                for error in _events_worker_errors
                            )
                        ),
                    )
                if len(_events_latencies) < 60:
                    _record_error(
                        'events_mode_sample_count',
                        RuntimeError(
                            f'expected at least 60 Drex decisions, got {len(_events_latencies)}'
                        ),
                    )

        if (
            _result['planner_call_s'] is not None
            and _result['drex_alone_median_s'] is not None
            and _events_worker_stopped
        ):
            _stop = threading.Event()
            _started_event = threading.Event()
            _worker_errors = []

            def _planner_worker():
                while not _stop.is_set():
                    try:
                        _started_event.set()
                        _sync_cuda()
                        _backend.generate(
                            _jpeg, 'Click PLAY to start.', 'stuck', []
                        )
                        _sync_cuda()
                    except Exception as exc:
                        _worker_errors.append(exc)
                        _stop.set()
                        _started_event.set()
                        return

            _worker = threading.Thread(target=_planner_worker, daemon=True)
            try:
                _worker.start()
                if not _started_event.wait(timeout=10):
                    raise TimeoutError('planner contention worker did not start')
                if _worker_errors:
                    raise _worker_errors[0]
                _under = _drex_median(_drex_model, _row, 8)
                if _worker_errors:
                    raise _worker_errors[0]
                _result['drex_under_planner_median_s'] = round(_under, 4)
                _result['worst_case_continuous_median_s'] = round(_under, 4)
                if _result['drex_alone_median_s'] > 0:
                    _result['drex_contention_ratio'] = round(
                        _under / _result['drex_alone_median_s'], 4
                    )
                    _result['worst_case_continuous_ratio'] = round(
                        _under / _result['drex_alone_median_s'], 4
                    )
            except Exception as exc:
                _record_error('contention_probe', exc)
            finally:
                _stop.set()
                if _worker.is_alive():
                    _worker.join(timeout=60)
                if _worker.is_alive():
                    _record_error(
                        'contention_worker_shutdown',
                        TimeoutError('planner contention worker did not stop within 60 seconds'),
                    )
                elif _worker_errors:
                    _record_error('contention_worker', _worker_errors[0])
                    _result['drex_under_planner_median_s'] = None
                    _result['drex_contention_ratio'] = None

    if _torch is not None and _torch.cuda.is_available():
        try:
            _result['vram_peak_allocated_gb'] = round(
                _torch.cuda.max_memory_allocated() / 2**30, 3
            )
        except Exception as exc:
            _record_error('vram_peak_probe', exc)
except Exception as exc:
    _record_error('spike_cell', exc)
finally:
    _result['errors'] = _errors
    _result['first_error_stage'] = _errors[0]['stage'] if _errors else None
    _output_path.parent.mkdir(parents=True, exist_ok=True)
    _output_path.write_text(
        json.dumps(_result, indent=2, allow_nan=False),
        encoding='utf-8',
    )
    print(
        'P3 spike summary:',
        json.dumps({
            'variant': _result['variant'],
            'planner_loaded': _result['planner_loaded'],
            'free_vram_after_setup_gb': _result['free_vram_after_setup_gb'],
            'setup_wall_s': _result['setup_wall_s'],
            'planner_call_s': _result['planner_call_s'],
            'drex_alone_median_s': _result['drex_alone_median_s'],
            'drex_under_planner_median_s': _result['drex_under_planner_median_s'],
            'drex_contention_ratio': _result['drex_contention_ratio'],
            'worst_case_continuous_median_s': (
                _result['worst_case_continuous_median_s']
            ),
            'worst_case_continuous_ratio': (
                _result['worst_case_continuous_ratio']
            ),
            'worst_case_continuous_label': (
                _result['worst_case_continuous_label']
            ),
            'events_mode_drex_median_s': _result['events_mode_drex_median_s'],
            'events_mode_drex_p95_s': _result['events_mode_drex_p95_s'],
            'events_mode_delayed_share': _result['events_mode_delayed_share'],
            'events_mode_planner_busy_fraction': (
                _result['events_mode_planner_busy_fraction']
            ),
            'first_error_stage': _result['first_error_stage'],
        }, sort_keys=True),
        flush=True,
    )
