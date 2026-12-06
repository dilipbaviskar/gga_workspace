"""Table of every episode under dataset/runs (or a given dir): status, steps, score (None locally),
refusal count, and the agent's own telemetry. Prints the keys of the first steps.jsonl record once so
you can see exactly what the harness logs, then extend this script.
    python scripts/summarize_runs.py [runs_dir]"""
import json
import sys
from pathlib import Path
import _env
from idle_time import idle_fraction
DATASET = _env.setup()
root = Path(sys.argv[1]) if len(sys.argv) > 1 else DATASET / 'runs'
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
    rows.append((ep.parent.parent.name, ep.parent.name, e.get('status'), e.get('steps', len(steps)), e.get('score'), refused, idle_pct))
print(f'{"run":40s} {"game":22s} {"status":10s} {"steps":>6s} {"score":>8s} {"refused":>7s} {"idle%":>7s}')
for r in rows:
    idle = f'{r[6]:.1f}' if r[6] is not None else '-'
    print(f'{r[0][:40]:40s} {r[1]:22s} {str(r[2]):10s} {r[3]:>6} {str(r[4]):>8s} {r[5]:>7} {idle:>7}')
