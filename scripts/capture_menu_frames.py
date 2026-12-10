"""Capture menu/title (and optionally post-defeat) frames for the menu-grounding
eval (Phase-3 A0a, gate G1). Local only, no GPU.

For every game in a harness root (dataset/ for the public games, testbed/ for the
tb_* testbed games) this saves the first observation frame as ``<game>_t0.jpg``
and, with ``--after-secs``, a frame after N seconds of no input (some games only
show their menu after loading). With ``--rollout-secs`` it then plays a light
random key/click policy for that many game seconds, saving a frame every
``--rollout-every`` seconds as ``<game>_r<t>.jpg`` — a cheap way to fish for
post-defeat/game-over screens where the game ends on its own (there is no
in-package score reader for tb_ games, so defeat is a guess for labeling).

    python scripts/capture_menu_frames.py --root testbed --out experiments/menu_frames
    python scripts/capture_menu_frames.py --root dataset --games off_line cavebots
    python scripts/capture_menu_frames.py --root testbed --games tb_snake --rollout-secs 90

Prints each game's viewport size and brief controls text. Appends entries to
<out>/manifest.json ({file, game, source, kind, width, height}); kind is only a
guess to be corrected during labeling — 'menu' for t0 frames, 'unknown' for the
rest. Skips games whose id is not in the root's games.json.
"""
import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = _ROOT / 'experiments' / 'menu_frames'
MANIFEST = 'manifest.json'

# Random-policy keys for --rollout-secs; games ignore what they do not use.
ROLL_KEYS = ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown',
             'Space', 'Enter', 'w', 'a', 's', 'd']


def _manifest_path(out: Path) -> Path:
    return out / MANIFEST


def _load_manifest(out: Path) -> list[dict]:
    p = _manifest_path(out)
    if p.is_file():
        try:
            data = json.loads(p.read_text())
            return data if isinstance(data, list) else data.get('frames', [])
        except ValueError:
            pass
    return []


def _save_manifest(out: Path, entries: list[dict]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    _manifest_path(out).write_text(json.dumps(entries, indent=1) + '\n')


def _upsert(out: Path, entry: dict) -> None:
    """Add/replace the manifest entry for entry['file'] and write it back."""
    entries = [e for e in _load_manifest(out) if e.get('file') != entry['file']]
    entries.append(entry)
    _save_manifest(out, entries)


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    """(width, height) from a JPEG's SOF marker, no imaging dependency."""
    if data[:2] != b'\xff\xd8':
        return None
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        seg_len = int.from_bytes(data[i + 2:i + 4], 'big')
        if marker in (0xC0, 0xC1, 0xC2):
            h = int.from_bytes(data[i + 5:i + 7], 'big')
            w = int.from_bytes(data[i + 7:i + 9], 'big')
            return w, h
        i += 2 + seg_len
    return None


def _controls_text(info: dict) -> str:
    text = (info.get('controls') or info.get('description') or '').replace('\n', ' ')
    return ' '.join(text.split())[:160]


def capture_game(game, name: str, out: Path, source: str, args, rng: random.Random) -> int:
    """Run one game, save its frames, upsert manifest entries. Returns frames saved."""
    from gga.protocol import EpisodeEnded  # local import: gga must already be on sys.path

    saved = 0
    game.initialize({'minutes': args.minutes})
    try:
        tools = game.tools()
        obs = game.get_observation()
        w, h = obs.info.get('width'), obs.info.get('height')
        size = _jpeg_size(obs.image) or (w, h)
        print(f'{name:22s} viewport={size[0]}x{size[1]}  controls: {_controls_text(obs.info)}')

        def snap(tag: str, kind: str, note: str | None = None) -> None:
            nonlocal saved
            fname = f'{name}_{tag}.jpg'
            (out / fname).write_bytes(obs.image)
            entry = {'file': fname, 'game': name, 'source': source,
                     'kind': kind, 'width': size[0], 'height': size[1]}
            if note:
                entry['note'] = note
            _upsert(out, entry)
            saved += 1

        snap('t0', 'menu')
        base_t = time.monotonic()
        for n in args.after_secs:
            wait = n - (time.monotonic() - base_t)
            if wait > 0:
                time.sleep(wait)
            try:
                obs = game.get_observation()
            except EpisodeEnded:
                break
            snap(f't{n:g}', 'unknown', 'frame after idle; menu may appear post-load')

        if args.rollout_secs > 0:
            deadline = obs.elapsed_s + args.rollout_secs
            next_shot = obs.elapsed_s + args.rollout_every
            while obs.elapsed_s < deadline and not game.is_terminal():
                try:
                    obs = game.get_observation()
                except EpisodeEnded:
                    break
                if obs.elapsed_s >= next_shot:
                    next_shot = obs.elapsed_s + args.rollout_every
                    snap(f'r{obs.elapsed_s:04.0f}', 'unknown',
                         'random-key rollout; may include defeat/game-over')
                # light random policy: a key tap most ticks, sometimes a click
                r = rng.random()
                if r < 0.75:
                    tool, params = 'press_key', {'key': rng.choice(ROLL_KEYS)}
                elif r < 0.9:
                    tool, params = 'click', {'x': rng.randint(0, size[0] - 1),
                                             'y': rng.randint(0, size[1] - 1)}
                else:
                    tool, params = 'skip', {}
                try:
                    game.handle_tool(tool, params, None)
                except Exception:
                    pass
            # the last frame is the most likely defeat/game-over candidate
            try:
                obs = game.get_observation()
                snap('rlast', 'defeat', 'end of random rollout; defeat/game-over guess')
            except EpisodeEnded:
                pass
    finally:
        game.stop()
    return saved


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--games', nargs='+', default=None,
                    help='game ids; default: every game in the root games.json')
    ap.add_argument('--root', default=None,
                    help='harness root containing gga/ and games.json '
                         '(default: dataset/, or testbed/ if it is the only one present)')
    ap.add_argument('--out', default=str(DEFAULT_OUT))
    ap.add_argument('--minutes', type=float, default=1.0,
                    help='episode length cap passed to initialize()')
    ap.add_argument('--after-secs', nargs='+', type=float, default=[],
                    help='also save a frame after N seconds of no input (repeatable)')
    ap.add_argument('--rollout-secs', type=float, default=0.0,
                    help='after the idle frames, play random inputs this many game '
                         'seconds and snapshot every --rollout-every seconds')
    ap.add_argument('--rollout-every', type=float, default=15.0)
    ap.add_argument('--seed', type=int, default=0)
    a = ap.parse_args()

    os.environ.setdefault('GGA_HEADLESS', '1')
    root = Path(a.root).resolve() if a.root else (
        _ROOT / 'testbed' if not (_ROOT / 'dataset' / 'gga' / 'protocol.py').is_file()
        else _ROOT / 'dataset')
    if not (root / 'gga' / 'protocol.py').is_file():
        print(f'no gga package under {root}', file=sys.stderr)
        return 2
    registry = json.loads((root / 'games.json').read_text())['games']
    wanted = a.games or sorted(registry)
    missing = [g for g in wanted if g not in registry]
    if missing:
        print(f'not in {root.name}/games.json: {missing}', file=sys.stderr)
        return 2

    # the gga package is resolved once per process: put the chosen root first
    for p in (str(root), str(_ROOT / 'src')):
        if p in sys.path:
            sys.path.remove(p)
        sys.path.insert(0, p)
    os.environ['GGA_ROOT'] = str(root)

    from gga.game import Game  # noqa: E402  (must come after sys.path setup)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    source = 'testbed' if root.name == 'testbed' else 'public'
    rng = random.Random(a.seed)
    total = 0
    for name in wanted:
        print(f'-- {name} ({source})', flush=True)
        try:
            game = Game(name)
            total += capture_game(game, name, out, source, a, rng)
        except Exception as e:  # one bad game must not sink the batch
            print(f'   FAILED {name}: {e}', file=sys.stderr)
    print(f'\nwrote {total} frame(s) under {out} (source={source})')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
