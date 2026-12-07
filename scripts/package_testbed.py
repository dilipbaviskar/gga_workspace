"""Package the GGA testbed as a private Kaggle dataset (Phase 2.5, E1/E2).

Builds kaggle/tb_dataset/gga-testbed/ containing everything a kernel needs to
run the unseen-generalisation testbed on Kaggle:

    gga-testbed/
      dataset-metadata.json   (title "gga-testbed", private)
      games.json              (all testbed games, incl. score_js proxies)
      gga/                    (harness copy: game/runner/protocol, readers stub)
      assets/                 (the 16 third-party games + 3 original tb_ games)

Licence check (E2): every third-party bundle carries a LICENSE file, or the
upstream repo states one (boulderdash: MIT per github.com/jakesgordon/
javascript-boulderdash README). All are permissive (MIT/BSD/WTFPL/GPLv3) and
allow redistribution in a private dataset; nothing is excluded. The three
tb_roguelike/tb_lanedef/tb_arena games are original to this workspace.

    python scripts/package_testbed.py            # build the folder
    # then, to publish (NOT run by this script):
    #   kaggle datasets create -p kaggle/tb_dataset/gga-testbed --dir-mode zip

The kernel side attaches the dataset and points the harness root at
/kaggle/input/gga-testbed (see build_notebook.py --harness-input).
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TB = ROOT / 'testbed'
OUT = ROOT / 'kaggle' / 'tb_dataset' / 'gga-testbed'

# game_id -> (asset dir, licence evidence). All allow redistribution.
LICENCES = {
    'tb_asteroids':    ('Action/asteroids', 'MIT (LICENSE file)'),
    'tb_breakout':     ('Arcade/breakout', 'MIT (LICENSE file; sound BSD)'),
    'tb_pong':         ('Arcade/pong', 'MIT (LICENSE file)'),
    'tb_snake':        ('Arcade/snake', 'MIT (LICENSE file)'),
    'tb_pacman':       ('Arcade/pacman', 'WTFPL (LICENSE file)'),
    'tb_tetris':       ('Puzzle/tetris', 'MIT (LICENSE file)'),
    'tb_2048':         ('Puzzle/g2048', 'MIT (LICENSE.txt)'),
    'tb_hextris':      ('Puzzle/hextris', 'GPLv3 (LICENSE.md)'),
    'tb_boulderdash':  ('Puzzle/boulderdash', 'MIT (upstream README, no LICENSE file shipped)'),
    'tb_tiny_platformer': ('Platformer/tiny-platformer', 'MIT (LICENSE file)'),
    'tb_tower_platformer': ('Platformer/tower-platformer', 'MIT (license file)'),
    'tb_outrun':       ('Racing/outrun', 'MIT (LICENSE file)'),
    'tb_delta':        ('Action/delta', 'MIT (LICENSE file)'),
    'tb_gauntlet':     ('Action/gauntlet', 'MIT (LICENSE file)'),
    'tb_chess':        ('Strategy/chess', 'MIT (LICENSE file)'),
    'tb_roulette':     ('Simulation/roulette', 'GPLv3 (LICENSE file)'),
    'tb_roguelike':    ('Adventure/tb_roguelike', 'original (this workspace)'),
    'tb_lanedef':      ('Strategy/tb_lanedef', 'original (this workspace)'),
    'tb_arena':        ('Action/tb_arena', 'original (this workspace)'),
}


def build():
    games = json.loads((TB / 'games.json').read_text())['games']
    missing = [g for g in games if g not in LICENCES]
    extra = [g for g in LICENCES if g not in games]
    if missing or extra:
        raise SystemExit(f'games.json/licence table mismatch: missing={missing} extra={extra}')

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    shutil.copy2(TB / 'games.json', OUT / 'games.json')

    def _ignore(dirpath, names):
        return [n for n in names if n == '__pycache__' or n.endswith('.pyc')]

    shutil.copytree(TB / 'gga', OUT / 'gga', ignore=_ignore)
    shutil.copytree(TB / 'assets', OUT / 'assets', ignore=_ignore)

    meta = {
        'title': 'gga-testbed',
        'id': 'dilipbdilipb/gga-testbed',
        'licenses': [{'name': 'other'}],
    }
    (OUT / 'dataset-metadata.json').write_text(json.dumps(meta, indent=2) + '\n')

    n_files = sum(1 for _ in OUT.rglob('*') if _.is_file())
    size = sum(f.stat().st_size for f in OUT.rglob('*') if f.is_file())
    print(f'wrote {OUT} ({n_files} files, {size / 1e6:.0f} MB, {len(games)} games)')
    for gid, (path, lic) in sorted(LICENCES.items()):
        print(f'  {gid:20s} {path:38s} {lic}')
    print('\nPublish with:')
    print(f'  kaggle datasets create -p "{OUT}" --dir-mode zip')
    print('then attach dataset "dilipbdilipb/gga-testbed" to each tb_* kernel.')


if __name__ == '__main__':
    sys.exit(build())
