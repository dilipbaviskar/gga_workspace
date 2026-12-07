"""Per-game behaviour metrics from decision logs (steps.jsonl records or the agent's
agent_*.jsonl telemetry — both carry enough fields; steps.jsonl is the common source).

Replaces the old "idle%" (reconstructed held-key time, ~100% by construction on click
games) with measures of *what the agent actually does*:

- decisions_per_min    step records per minute of episode time
- distinct_options     distinct meta.choice values (falls back to tool name)
- top_option_share     fraction of decisions using the single most common option
- longest_streak       longest run of the same option in a row
- alternation          fraction of length-3 windows that go A,B,A (choice[i]==choice[i+2]
                       and choice[i]!=choice[i+1]); ~1.0 means a two-option loop
- stuck_per_min        'recover ...' choices per minute (stuck-detector recoveries)
- refused              count of records with ok=False
- click_effect_pct     of click decisions, % after which the observation image hash
                       changed ~1 s later (did the click visibly do anything?)
- approx_idle_pct      kept for reference only: the old held-key estimate

loop_flag(): alternation > 0.8 or top_option_share > 0.9 over >= 40 decisions -> LOOP?
"""
import json


def _elapsed(rec):
    return rec.get('elapsed_s', rec.get('t'))


def _choice(rec):
    meta = rec.get('meta') or {}
    c = meta.get('choice') or rec.get('choice')   # steps.jsonl meta vs agent_*.jsonl top level
    if c:
        return c
    tool = rec.get('tool')
    return tool if tool else '?'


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


def behaviour_metrics(steps):
    """steps: parsed steps.jsonl records (oldest first). Returns a dict; values are
    None when the log is too short to say anything."""
    timed = [s for s in steps if _elapsed(s) is not None]
    n = len(timed)
    if n == 0:
        return {'decisions': 0}
    times = [_elapsed(s) for s in timed]
    span_s = times[-1] - times[0]
    minutes = span_s / 60.0 if span_s > 1 else (n / 20.0 / 60.0)   # ~20 steps/s fallback
    minutes = max(minutes, 1e-6)

    choices = [_choice(s) for s in timed]
    counts = {}
    for c in choices:
        counts[c] = counts.get(c, 0) + 1
    top = max(counts.values()) if counts else 0
    top_name = max(counts, key=counts.get) if counts else ''

    streak = best = 0
    prev = None
    for c in choices:
        streak = streak + 1 if c == prev else 1
        best = max(best, streak)
        prev = c

    alt = sum(1 for i in range(n - 2)
              if choices[i] == choices[i + 2] and choices[i] != choices[i + 1])
    alternation = alt / max(n - 2, 1)

    recoveries = sum(1 for c in choices if c.startswith('recover'))
    refused = sum(1 for s in timed if s.get('ok') is False)

    # did a click do anything? compare the obs hash ~1 s later (first step at/after +1 s)
    changed = seen_clicks = 0
    for i, s in enumerate(timed):
        if s.get('tool') != 'click':
            continue
        j = next((k for k in range(i + 1, n) if times[k] >= times[i] + 1.0), None)
        if j is None:
            continue
        h0, h1 = s.get('obs_image_sha256'), timed[j].get('obs_image_sha256')
        if h0 and h1:
            seen_clicks += 1
            changed += h0 != h1
    click_effect = 100.0 * changed / seen_clicks if seen_clicks else None

    return {
        'decisions': n,
        'minutes': round(span_s / 60.0, 2),
        'decisions_per_min': round(n / minutes, 1),
        'distinct_options': len(counts),
        'top_option': top_name,
        'top_option_share': round(top / n, 3),
        'longest_streak': best,
        'alternation': round(alternation, 3),
        'stuck_per_min': round(recoveries / minutes, 2),
        'refused': refused,
        'click_effect_pct': round(click_effect, 1) if click_effect is not None else None,
    }


def loop_flag(m):
    """True when the behaviour metrics look like a degenerate loop."""
    n = m.get('decisions', 0)
    return n >= 40 and (m.get('alternation', 0) > 0.8 or m.get('top_option_share', 0) > 0.9)
