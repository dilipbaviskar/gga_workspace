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
import statistics
from collections import Counter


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
        'top3': [(c, round(v / n, 3)) for c, v in Counter(choices).most_common(3)],
        'wait_share': round(sum(1 for c in choices if c == 'wait') / n, 3),
        'stuck_count': recoveries,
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


# ---------------------------------------------------------------- Phase 2.5 extended metrics

def _lat(rec):
    return rec.get('latency', rec.get('reply_s'))


def _opt_counts(records):
    counts = {}
    for r in records:
        if r.get('event') == 'options':
            for k, v in (r.get('counts') or {}).items():
                counts[k] = counts.get(k, 0) + v
            return counts
    return counts


def extended_metrics(records):
    """Full per-game metric set from agent_*.jsonl records (decision rows plus
    event='guard'/'options' rows). Missing fields stay None — never inferred."""
    decisions = [r for r in records
                 if r.get('event') not in ('warmup', 'new_game', 'guard', 'options')
                 and _choice(r) not in (None, '?')]
    n = len(decisions)
    out = {'decisions': n}
    if n == 0:
        return out
    times = [_elapsed(r) for r in decisions if _elapsed(r) is not None]
    span = (times[-1] - times[0]) if len(times) > 1 else 0.0
    minutes = max(span / 60.0, 1e-6)
    choices = [_choice(r) for r in decisions]
    counts = Counter(choices)
    top3 = counts.most_common(3)
    streak = best = 0
    prev = None
    for c in choices:
        streak = streak + 1 if c == prev else 1
        best = max(best, streak)
        prev = c
    alt = sum(1 for i in range(n - 2)
              if choices[i] == choices[i + 2] and choices[i] != choices[i + 1])
    real = [r for r in decisions if not str(_choice(r)).startswith('opener')]
    lats = [x for x in (_lat(r) for r in real) if x is not None]
    first3 = [round(x, 3) for x in lats[:3]]
    stuck_count = sum(1 for c in choices if str(c).startswith('recover'))
    # frame change after click decisions: frame_delta logged on the *next* record
    # belongs to the previous action, so pair consecutive records
    click_deltas = []
    for i in range(n - 1):
        if opt_type_of(choices[i]) == 'click' and decisions[i + 1].get('frame_delta') is not None:
            click_deltas.append(decisions[i + 1]['frame_delta'])
    guards = [r for r in records if r.get('event') == 'guard']
    kinds = Counter(g.get('kind') for g in guards)
    out.update({
        'minutes': round(span / 60.0, 2),
        'decisions_per_min': round(n / minutes, 1),
        'distinct_options': len(counts),
        'top3': [(c, round(v / n, 3)) for c, v in top3],
        'top_option_share': round(top3[0][1] / n, 3) if top3 else 0.0,
        'longest_streak': best,
        'alternation': round(alt / max(n - 2, 1), 3),
        'wait_share': round(sum(1 for c in choices if c == 'wait') / n, 3),
        'stuck_per_min': round(stuck_count / minutes, 2),
        'stuck_count': stuck_count,
        'refused': sum(1 for r in decisions if r.get('ok') is False or r.get('last_ok') is False),
        'ban_count': kinds.get('ban', 0),
        'wait_ban_count': sum(1 for g in guards if g.get('kind') == 'ban' and g.get('option') == 'wait'),
        'ban_skipped': kinds.get('ban_skipped', 0),
        'explore_count': sum(1 for c in choices if str(c).startswith('explore')),
        'recovery_fires': kinds.get('recovery_start', 0),
        'recovery_success': kinds.get('recovery_success', 0),
        'recovery_handback': kinds.get('recovery_handback', 0),
        'option_counts_by_type': _opt_counts(records) or None,
        'mean_frame_delta_after_click': (round(sum(click_deltas) / len(click_deltas), 3)
                                       if click_deltas else None),
        'latency_first3': first3,
        'latency_median': round(statistics.median(lats), 3) if lats else None,
    })
    out['loop'] = loop_flag({'decisions': n, 'alternation': out['alternation'],
                             'top_option_share': out['top_option_share']})
    return out


def opt_type_of(choice):
    c = str(choice)
    for prefix, t in (('aim and hold', 'aim'), ('right click', 'right click'),
                      ('hover ', 'hover'), ('burst ', 'burst'), ('tap ', 'tap'),
                      ('hold ', 'hold'), ('click ', 'click')):
        if c.startswith(prefix):
            return t
    return 'wait' if c == 'wait' else 'other'
