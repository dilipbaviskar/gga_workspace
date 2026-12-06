"""Estimate the fraction of episode time with no key or button held, from steps.jsonl.

steps.jsonl has no explicit held-state field, so this reconstructs it from each step's
tool/params (the executed Action) and the wall-clock spacing between steps:

- sequence: sub-steps with duration_ms > 0 hold their keys/buttons for that long;
  a trailing sub-step with duration_ms == 0 and inputs holds until the next action.
- click / press_key / wait: momentary or releasing -> ~0 held time.
- skip: no new action was sent; the previous held state persists for the interval
  (a timed program's remaining time is not logged, so this can over-count idle time
  slightly; agent telemetry now records program_left_s for a precise version later).

Intervals come from elapsed_s deltas; the last step uses the median interval.
"""
import json
import statistics


def _held_ms(action, interval_ms):
    """Milliseconds of `interval_ms` during which some key/button is held."""
    tool, params = action.get('tool'), action.get('params') or {}
    if tool == 'sequence':
        held = 0.0
        for st in params.get('steps', []):
            dur = st.get('duration_ms') or 0
            has_input = bool(st.get('keys') or st.get('buttons'))
            if dur > 0:
                if has_input:
                    held += min(dur, interval_ms - held)
            elif has_input:
                held = interval_ms          # duration 0 = held until the next action
                break
        return min(held, interval_ms)
    return 0.0                            # click, press_key, wait, skip handled by caller


def idle_fraction(steps):
    """steps: list of parsed steps.jsonl records. Returns (idle_pct, n_intervals) or (None, 0)."""
    timed = [s for s in steps if s.get('elapsed_s') is not None]
    if len(timed) < 2:
        return None, 0
    intervals = [b['elapsed_s'] - a['elapsed_s'] for a, b in zip(timed, timed[1:])]
    intervals = [i for i in intervals if i > 0] or [0.2]
    med = statistics.median(intervals)
    idle_ms = total_ms = 0.0
    prev_held_open = False                # previous action left keys/buttons held
    for i, s in enumerate(timed):
        interval = (timed[i + 1]['elapsed_s'] - s['elapsed_s']) if i + 1 < len(timed) else med
        interval_ms = interval * 1e3
        if s.get('tool') == 'skip':
            held = interval_ms if prev_held_open else 0.0
        else:
            held = _held_ms(s, interval_ms)
            prev_held_open = held >= interval_ms - 1e-6 and s.get('tool') == 'sequence'
        idle_ms += max(0.0, interval_ms - held)
        total_ms += interval_ms
    return (100.0 * idle_ms / total_ms if total_ms else None), len(timed)


def load_steps(path):
    out = []
    try:
        for line in open(path, encoding='utf-8', errors='replace'):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    return out
