"""Run our agent through the harness. Thin wrapper over `python -m gga.runner` with paths and env set.

    python scripts/run_local.py --game off_line --minutes 1
    python scripts/run_local.py --games all --minutes 2 --salt dev1      # all 4 sample games, eval-style seeding
    python scripts/run_local.py --game cavebots --minutes 3 --extra "--frames"
Env: GGA_HEADLESS=1 is set by default (use xvfb-run on a display-less Linux box if the browser needs a display)."""
import argparse
import os
import subprocess
import sys
import _env
DATASET = _env.setup()

ap = argparse.ArgumentParser()
ap.add_argument('--game'), ap.add_argument('--games'), ap.add_argument('--minutes', default='1')
ap.add_argument('--salt'), ap.add_argument('--agent', default=str(_env.WS / 'agent.py'))
ap.add_argument('--policy', default='scripted', help='scripted (no GPU) | auto | drex')
ap.add_argument('--extra', default='', help='extra args passed to gga.runner')
a = ap.parse_args()

cmd = [sys.executable, '-m', 'gga.runner', '--agent', a.agent, '--minutes', a.minutes]
cmd += ['--games', a.games] if a.games else ['--game', a.game or 'off_line']
if a.salt:
    cmd += ['--salt', a.salt]
cmd += a.extra.split()
env = {**os.environ, 'GGA_HEADLESS': os.environ.get('GGA_HEADLESS', '1'), 'GGA_POLICY': a.policy,
       'GGA_ROOT': str(DATASET), 'PYTHONPATH': os.pathsep.join([str(DATASET), str(_env.WS / 'src')])}
print('>', ' '.join(cmd))
raise SystemExit(subprocess.call(cmd, cwd=DATASET, env=env))
