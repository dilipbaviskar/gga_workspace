"""Table of every episode under dataset/runs (or a given dir): status, steps, score (None locally),
refusal count, and per-game behaviour metrics computed from steps.jsonl (see
behaviour_metrics.py). Prints the keys of the first steps.jsonl record once so
you can see exactly what the harness logs, then extend this script.
    python scripts/summarize_runs.py [runs_dir]"""
import json
import sys
from pathlib import Path
import _env
from idle_time import idle_fraction
from behaviour_metrics import behaviour_metrics, loop_flag, extended_metrics, load_steps
DATASET = _env.setup()
root = Path(sys.argv[1]) if len(sys.argv) > 1 else DATASET / 'runs'

if '--agent-logs' in sys.argv:
    # Phase 2.5 mode: directories of agent_*.jsonl telemetry (kaggle kernel outputs
    # or local runs). One extended-metrics row per game per log file.
    import glob as _glob
    logdirs = [a for a in sys.argv[1:] if a != '--agent-logs'] or ['.']
    for d in logdirs:
        files = sorted(_glob.glob(str(Path(d) / '**' / 'agent_*.jsonl'), recursive=True))
        if not files:
            print(f'{d}: no agent_*.jsonl found')
            continue
        for f in files:
            recs = load_steps(f)
            games = {}
            for r in recs:
                g = r.get('game')
                if g is not None:
                    games.setdefault(g, []).append(r)
            for g in sorted(games):
                m = extended_metrics(games[g])
                if m.get('decisions', 0) == 0:
                    continue
                lat3 = ','.join(f'{x:.2f}' for x in (m.get('latency_first3') or []))
                top3 = ' '.join(f'{c}={s:.2f}' for c, s in (m.get('top3') or []))
                print(f"{Path(f).parent.parent.name}/{Path(f).name[:22]:22s} g{g} "
                      f"n={m['decisions']:4d} dec/min={m['decisions_per_min']:6.1f} "
                      f"alt={m['alternation']:.2f} top%={m['top_option_share']:.2f} "
                      f"wait%={m['wait_share']:.2f} streak={m['longest_streak']} "
                      f"stuck={m.get('stuck_count', 0)} stuck/min={m['stuck_per_min']:5.1f} "
                      f"ref={m['refused']} "
                      f"ban={m['ban_count']} waitban={m['wait_ban_count']} "
                      f"recov={m['recovery_fires']} explore={m['explore_count']} "
                      f"lat3=[{lat3}] latmed={m['latency_median']}\n"
                      f"    top3: {top3}"
                      + (' LOOP?' if m.get('loop') else ''))
    sys.exit(0)

shown = False
rows = []
for ep in sorted(root.glob('*/*/episode.json')):
    try:
        e = json.loads(ep.read_text())
    except ValueError:
        continue
    steps = []
    sp = ep.parent / 'steps.jsonl'
    if sp.exists():
        for line in sp.read_text().splitlines():
            try:
                steps.append(json.loads(line))
            except ValueError:
                pass
    if steps and not shown:
        print('steps.jsonl record keys:', sorted(steps[0]), '\n')
        shown = True
    refused = sum(1 for s in steps if s.get('ok') is False)   # steps.jsonl has top-level 'ok' and 'error'
    idle_pct, _ = idle_fraction(steps)
    bm = behaviour_metrics(steps)
    rows.append((ep.parent.parent.name, ep.parent.name, e.get('status'), e.get('steps', len(steps)),
                 e.get('score'), refused, bm, idle_pct))
hdr = (f'{"run":28s} {"game":20s} {"status":10s} {"steps":>6s} {"score":>8s} {"refused":>7s} '
       f'{"dec/m":>6s} {"distinct":>8s} {"top%":>6s} {"wait%":>6s} {"streak":>6s} {"alt":>6s} '
       f'{"stk":>4s} {"rec/m":>6s} {"clk~1s%":>8s} {"approx idle%":>12s}  top3')
print(hdr)
for r in rows:
    bm = r[6]
    loop = ' LOOP?' if loop_flag(bm) else ''
    clk = f'{bm["click_effect_pct"]:.0f}' if bm.get('click_effect_pct') is not None else '-'
    idle = f'{r[7]:.1f}' if r[7] is not None else '-'
    top3 = ' '.join(f'{c}={s:.2f}' for c, s in (bm.get('top3') or []))
    print(f'{r[0][:28]:28s} {r[1]:20s} {str(r[2]):10s} {r[3]:>6} {str(r[4]):>8s} {r[5]:>7} '
          f'{bm.get("decisions_per_min", 0):>6} {bm.get("distinct_options", 0):>8} '
          f'{bm.get("top_option_share", 0):>6.2f} {bm.get("wait_share", 0):>6.2f} '
          f'{bm.get("longest_streak", 0):>6} {bm.get("alternation", 0):>6.2f} '
          f'{bm.get("stuck_count", 0):>4} {bm.get("stuck_per_min", 0):>6} '
          f'{clk:>8} {idle:>12}{loop}  {top3}')
