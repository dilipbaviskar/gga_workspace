"""In-process local driver: gga.game.Game + gga_agent.Agent in one process.

The official gga.runner needs POSIX signals (SIGHUP/killpg), so it cannot run on
Windows; this mirrors its turn loop (get_observation -> agent.step -> handle_tool)
closely enough for local verification. Saves a frame JPEG every --shot-every
seconds into --shots for before/after inspection, and writes choices.jsonl.

    python scripts/drive_local.py --game cavebots --minutes 1.5 --shots out/cavebots_off
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
for p in (str(_ROOT / 'dataset'), str(_ROOT / 'src')):
    if p not in sys.path:
        sys.path.insert(0, p)
os.environ.setdefault('GGA_ROOT', str(_ROOT / 'dataset'))
os.environ.setdefault('GGA_HEADLESS', '1')

from gga.game import Game                     # noqa: E402
from gga.protocol import EpisodeEnded         # noqa: E402
from gga_agent.agent import Agent             # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', required=True)
    ap.add_argument('--minutes', type=float, default=1.5)
    ap.add_argument('--shots', default=None, help='dir for frame JPEGs + choices.jsonl')
    ap.add_argument('--shot-every', type=float, default=10.0)
    a = ap.parse_args()
    shots = Path(a.shots) if a.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    game = Game(a.game)
    game.initialize({'minutes': a.minutes})
    tools = game.tools()
    agent = Agent()
    steps = refused = 0
    choices = []
    next_shot = 0.0
    t0 = time.time()
    try:
        while not game.is_terminal():
            try:
                obs = game.get_observation()
            except EpisodeEnded:
                break
            if obs.info.get('remaining_s') == 0.0:
                break
            if obs.elapsed_s >= next_shot:
                next_shot = obs.elapsed_s + a.shot_every
                if shots:
                    (shots / f'f_{obs.elapsed_s:06.1f}.jpg').write_bytes(obs.image)
            action = agent.step(obs, tools)
            choices.append({'t': round(obs.elapsed_s, 2),
                            'choice': action.meta.get('choice'), 'tool': action.tool})
            result = game.handle_tool(action.tool, action.params, None)
            steps += 1
            if not result.get('ok'):
                refused += 1
    finally:
        game.stop()
    wall = time.time() - t0
    out = {'game': a.game, 'steps': steps, 'refused': refused, 'wall_s': round(wall, 1),
           'score': game.get_score() if hasattr(game, 'get_score') else None}
    print(json.dumps(out))
    if shots:
        (shots / 'choices.jsonl').write_text(
            '\n'.join(json.dumps(c) for c in choices))


if __name__ == '__main__':
    main()
