"""Local eval suite (plan Step 1.3): run the agent on the sample games and print a
telemetry table — status, steps, decision latency (median/p95/max), refused-action
rate, a visual-progress proxy, and replay paths.

    .venv/bin/python scripts/eval_local.py                      # all 4 games, 2 min each
    .venv/bin/python scripts/eval_local.py --games off_line cavebots --minutes 1
    .venv/bin/python scripts/eval_local.py --policy drex --json out.json

Local runs have no competition score; "motion%" is the share of steps whose
observation image differed from the previous step (a stuck agent scores ~0).
Replays land in dataset/runs/<stamp>_<agent>/<game>/video/*.webm.
"""
import argparse
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

import _env
from idle_time import idle_fraction
from behaviour_metrics import behaviour_metrics, loop_flag
DATASET = _env.setup()
RUNS = DATASET / 'runs'


def percentile(xs, q):
    if not xs:
        return float('nan')
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    f, c = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def episode_stats(ep_dir: Path):
    ep = json.loads((ep_dir / 'episode.json').read_text())
    steps_path = ep_dir / 'steps.jsonl'
    lat, refused, hashes, tools = [], 0, [], {}
    score_reads = 0
    recs = []
    if steps_path.exists():
        prev_hash = None
        for line in steps_path.read_text().splitlines():
            try:
                s = json.loads(line)
            except ValueError:
                continue
            recs.append(s)
            if s.get('reply_s') is not None:
                lat.append(s['reply_s'])
            if s.get('ok') is False:
                refused += 1
            h = s.get('obs_image_sha256')
            if h:
                hashes.append(h)
            tools[s.get('tool')] = tools.get(s.get('tool'), 0) + 1
            if s.get('score') is not None:
                score_reads += 1
    n = max(len(hashes) - 1, 1)
    motion = sum(1 for a, b in zip(hashes, hashes[1:]) if a != b) / n if len(hashes) > 1 else 0.0
    idle_pct, _ = idle_fraction(recs)
    bm = behaviour_metrics(recs)
    videos = [str(p) for p in (ep_dir / 'video').glob('*.webm')] if (ep_dir / 'video').exists() else []
    return {
        'game': ep.get('game'), 'status': ep.get('status'), 'steps': ep.get('steps', 0),
        'score': ep.get('score'),
        'latency_median': round(percentile(lat, 0.5), 3) if lat else None,
        'latency_p95': round(percentile(lat, 0.95), 3) if lat else None,
        'latency_max': round(max(lat), 3) if lat else None,
        'refused': refused,
        'motion_pct': round(100 * motion, 1),
        'approx_idle_pct': round(idle_pct, 1) if idle_pct is not None else None,
        'behaviour': bm,
        'loop': loop_flag(bm),
        'score_reads': score_reads,
        'top_tools': sorted(tools.items(), key=lambda kv: -kv[1])[:3],
        'video': videos[0] if videos else None,
        'dir': str(ep_dir),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--games', nargs='+', default=None,
                    help='game ids; default: every game in the root\'s games.json')
    ap.add_argument('--root', default=str(_env.DATASET),
                    help='dataset root containing gga/, games.json, assets/ (e.g. testbed/)')
    ap.add_argument('--minutes', default='2')
    ap.add_argument('--agent', default=str(_env.WS / 'agent.py'))
    ap.add_argument('--policy', default=os.environ.get('GGA_POLICY', 'scripted'))
    ap.add_argument('--salt')
    ap.add_argument('--extra', default='')
    ap.add_argument('--json', dest='json_out')
    a = ap.parse_args()

    root = Path(a.root).resolve()
    before = {p.name for p in (root / 'runs').glob('*')} if (root / 'runs').exists() else set()
    # score_shim/usercustomize.py registers score_js readers for testbed games
    # that declare one in games.json (local scoring proxy; no-op elsewhere).
    shim = str(_env.WS / 'scripts' / 'score_shim')
    env = {**os.environ, 'GGA_HEADLESS': os.environ.get('GGA_HEADLESS', '1'), 'GGA_POLICY': a.policy,
           'GGA_ROOT': str(root),
           'PYTHONPATH': os.pathsep.join([shim, str(root), str(_env.WS / 'src')])}
    # --games takes a split/all, not ids: one agent process across games when the request
    # covers the whole registry (like the real eval); otherwise run each game alone.
    all_ids = set(json.loads((root / 'games.json').read_text())['games'])
    wanted = a.games or sorted(all_ids)
    t0 = time.time()
    rc = 0
    if set(wanted) == all_ids:
        cmd = [sys.executable, '-m', 'gga.runner', '--agent', a.agent, '--minutes', a.minutes,
               '--games', 'all']
        if a.salt:
            cmd += ['--salt', a.salt]
        cmd += a.extra.split()
        print('>', ' '.join(cmd))
        rc = subprocess.call(cmd, cwd=root, env=env)
    else:
        for g in wanted:
            cmd = [sys.executable, '-m', 'gga.runner', '--agent', a.agent, '--minutes', a.minutes,
                   '--game', g]
            if a.salt:
                cmd += ['--salt', a.salt]
            cmd += a.extra.split()
            print('>', ' '.join(cmd))
            rc = rc or subprocess.call(cmd, cwd=root, env=env)

    runs_dir = root / 'runs'
    new_runs = sorted((p for p in runs_dir.glob('*') if p.name not in before),
                      key=lambda p: p.stat().st_mtime) if runs_dir.exists() else []
    rows = []
    for run_dir in new_runs:
        for ep_dir in sorted(run_dir.iterdir()):
            if (ep_dir / 'episode.json').exists() and not ep_dir.name.endswith('.crash1'):
                rows.append(episode_stats(ep_dir))
    print(f'\n{"game":22s} {"status":12s} {"steps":>6s} {"med_s":>7s} {"p95_s":>7s} {"max_s":>7s} '
          f'{"refused":>7s} {"motion%":>7s} {"dec/m":>6s} {"top%":>6s} {"alt":>6s} {"streak":>6s} '
          f'{"rec/m":>6s} {"clk~1s%":>8s} {"approx idle%":>12s}  video')
    for r in rows:
        bm = r['behaviour']
        loop = ' LOOP?' if r['loop'] else ''
        clk = f'{bm["click_effect_pct"]:.0f}' if bm.get('click_effect_pct') is not None else '-'
        idle = r['approx_idle_pct'] if r['approx_idle_pct'] is not None else float('nan')
        print(f'{r["game"]:22s} {str(r["status"]):12s} {r["steps"]:>6} '
              f'{(r["latency_median"] if r["latency_median"] is not None else float("nan")):>7} '
              f'{(r["latency_p95"] if r["latency_p95"] is not None else float("nan")):>7} '
              f'{(r["latency_max"] if r["latency_max"] is not None else float("nan")):>7} '
              f'{r["refused"]:>7} {r["motion_pct"]:>6.1f}% '
              f'{bm.get("decisions_per_min", 0):>6} {bm.get("top_option_share", 0):>6.2f} '
              f'{bm.get("alternation", 0):>6.2f} {bm.get("longest_streak", 0):>6} '
              f'{bm.get("stuck_per_min", 0):>6} {clk:>8} {idle:>12.1f}%{loop}  {r["video"] or "-"}')
    run_dirs = ', '.join(str(p) for p in new_runs) or '-'
    print(f'run dir(s): {run_dirs}  ({time.time() - t0:.0f}s wall)')
    if a.json_out:
        Path(a.json_out).write_text(json.dumps({'run_dirs': [str(p) for p in new_runs], 'episodes': rows}, indent=2))
        print(f'wrote {a.json_out}')
    return rc


if __name__ == '__main__':
    raise SystemExit(main())
