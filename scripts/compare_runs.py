"""Compare agent runs on the testbed (Phase 2.5, E5).

Input: run output dirs — either Kaggle kernel outputs containing
agent_logs/agent_*.jsonl, or local eval_local run dirs (runs/<stamp>_<agent>/
with per-game episode.json + steps.jsonl). Policy name = the directory name
(or --label NAME=DIR).

Output: one table per game (rows = games, columns = policies) with the Phase
2.5 behaviour metrics, LOOP? flags, first-3 and median decision latency, and
score where the run recorded one (episode.json 'score', or the score_js
proxy). Ends with a summary of games where each policy is clearly better —
labelled an UNGRADED LOCAL PROXY, not a leaderboard estimate.

    python scripts/compare_runs.py kaggle/tb-drex-base_out kaggle/tb-drex-new_out ...
    python scripts/compare_runs.py --games-json testbed/games.json DIR...
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import behaviour_metrics as bm  # noqa: E402


def _policy_name(path: Path, labels):
    for prefix, name in labels.items():
        if path.name.startswith(prefix):
            return name
    return path.name


def collect_agent_logs(run_dir: Path, games_order):
    """agent_*.jsonl -> {game_index: records}; returns {game_id: metrics}."""
    out = {}
    for f in sorted(run_dir.rglob('agent_*.jsonl')):
        recs = bm.load_steps(f)
        games = {}
        for r in recs:
            g = r.get('game')
            if g is not None:
                games.setdefault(g, []).append(r)
        for g, rs in games.items():
            gid = games_order[g] if games_order and g < len(games_order) else f'game{g}'
            out.setdefault(gid, bm.extended_metrics(rs))
    return out


def collect_episode_runs(run_dir: Path):
    """eval_local run dirs: runs/<stamp>_<agent>/<game>/episode.json + steps.jsonl."""
    out = {}
    for ep in sorted(run_dir.rglob('episode.json')):
        try:
            e = json.loads(ep.read_text())
        except ValueError:
            continue
        gid = e.get('game') or ep.parent.name
        steps = bm.load_steps(ep.parent / 'steps.jsonl')
        m = bm.behaviour_metrics(steps)
        m['score'] = e.get('score')
        m['loop'] = bm.loop_flag(m)
        out[gid] = m
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dirs', nargs='+', help='run output dirs (kernel _out or local runs/)')
    ap.add_argument('--games-json', default='testbed/games.json',
                    help='games.json whose key order maps agent-log game indices to ids')
    ap.add_argument('--game-order', default=None,
                    help='comma-separated play order for agent-log game indices '
                         '(default: games.json key order; must match the notebook order)')
    ap.add_argument('--label', action='append', default=[], metavar='PREFIX=NAME',
                    help='rename a policy column (repeatable)')
    a = ap.parse_args()

    games_order = None
    if a.game_order:
        games_order = [g.strip() for g in a.game_order.split(',') if g.strip()]
    else:
        try:
            games_order = list(json.loads(Path(a.games_json).read_text())['games'])
        except Exception:
            pass
    labels = dict(kv.split('=', 1) for kv in a.label)

    # policy -> {game_id: metrics}
    policies = {}
    for d in a.dirs:
        p = Path(d)
        name = _policy_name(p, labels)
        metrics = collect_agent_logs(p, games_order)
        metrics.update({g: m for g, m in collect_episode_runs(p).items() if g not in metrics})
        policies[name] = metrics
        if not metrics:
            print(f'warning: no metrics found under {p}', file=sys.stderr)

    all_games = sorted({g for m in policies.values() for g in m})
    if not all_games:
        print('no games found')
        return

    def cell(m):
        if m is None:
            return '-'
        lat3 = ','.join(f'{x:.2f}' for x in (m.get('latency_first3') or [])) or '-'
        latmed = m.get('latency_median')
        score = m.get('score')
        flags = 'LOOP?' if m.get('loop') else ''
        bans = m.get('ban_count', 0) + m.get('wait_ban_count', 0)
        return (f"n{m.get('decisions', m.get('steps', 0))} alt{m.get('alternation', 0):.2f} "
                f"top{m.get('top_option_share', 0):.2f} wait{m.get('wait_share', 0):.2f} "
                f"st{m.get('longest_streak', '-')} stk/m{m.get('stuck_per_min', 0):.1f} "
                f"ban{bans} rec{m.get('recovery_fires', 0)} exp{m.get('explore_count', 0)} "
                f"l3[{lat3}] lm{latmed} sc{score if score is not None else '-'} {flags}")

    # one table per policy set: rows = games, columns = policies
    print(f'{"game":20s} ' + ' '.join(f'{p:>28s}' for p in policies))
    print('-' * (22 + 29 * len(policies)))
    for gid in all_games:
        print(f'{gid:20s} ' + ' '.join(f'{cell(mets.get(gid)):>28s}' for mets in policies.values()))
    print()
    print('cell = n<decisions> alt<alternation> top<top-share> wait<wait-share> '
          'st<longest-streak> stk/m<stuck-per-min> ban<bans> rec<recovery-fires> '
          'exp<explore> l3<first-3-latency> lm<median-latency> sc<score> LOOP?')

    # summary: per game, which policy has the best (lowest) alternation/top share
    # and highest score — only where >=2 policies reported the game.
    print('=== summary (UNGRADED LOCAL PROXY — not a leaderboard estimate) ===')
    for gid in all_games:
        rows = {p: m[gid] for p, m in policies.items() if gid in m}
        if len(rows) < 2:
            continue
        scored = {p: m.get('score') for p, m in rows.items() if m.get('score') is not None}
        loops = [p for p, m in rows.items() if m.get('loop')]
        line = f'{gid:20s} '
        if scored:
            best_p = max(scored, key=lambda p: scored[p])
            line += f'score: {best_p} best ({scored[best_p]:.3f})'
        if loops:
            line += f'  LOOP?: {", ".join(loops)}'
        print(line)


if __name__ == '__main__':
    main()
