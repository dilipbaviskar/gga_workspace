"""Part D menu-coverage check (report only, read-only).

For every brief in dataset/games.json and testbed/games.json, build the option
list at GGA_MAX_OPTIONS in {255, 160, 120, 90} with GGA_PRUNE in {0, 1} and check
whether a plain `click` option lands within 6% (x and y) of the game's named
button area. Button areas come from measured screenshots where available;
otherwise the row is reported as unknown — never guessed.

    python scripts/menu_coverage.py [--floor N] [--games g1 g2 ...]

--floor N passes click_floor=N to build_options (GGA_CLICK_FLOOR) and adds a
"floor" column: the number of plain click cells vs the guaranteed grid size.
"""
import argparse
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / 'src'))
sys.path.insert(0, str(_ROOT / 'dataset'))
from gga_agent.action_space import _floor_grid, build_options  # noqa: E402

# Named button areas as (x_lo, x_hi, y_lo, y_hi) fractions of the frame.
# cavebots PLAY: measured on frames/cavebots_title.jpg (1600x900 title screen) —
# menu panel spans x~28-70%; text rows at y~36-38.6% and a highlighted item at
# y~58-62%. A click at (50%, 42%) was observed to start the game in an earlier
# replay, so the PLAY hit area is taken as x 40-60%, y 34-46% (generous union).
# Games without a measurable button area -> reported as unknown, never guessed.
BUTTON_AREAS = {
    'cavebots': (0.40, 0.60, 0.34, 0.46),
    # tb_lanedef PLAY button rect read from testbed/assets/Strategy/tb_lanedef/index.html
    # (PLAY={x:380,y:300,w:200,h:60} on a 960x540 canvas shown at 100vw/vh).
    'tb_lanedef': (380 / 960, 580 / 960, 300 / 540, 360 / 540),
    # tb_arena PLAY rect from testbed/assets/Action/tb_arena/index.html
    # (PLAY={x:400,y:300,w:200,h:60} on a 1000x625 canvas).
    'tb_arena': (400 / 1000, 600 / 1000, 300 / 625, 360 / 625),
}

# Briefs whose menu/start action is a keypress, not a click: click coverage is
# not the binding constraint (reported as 'keyboard').
KEYBOARD_MENUS = {'blarglike', 'off_line', 'tb_roguelike'}

CAPS = (255, 160, 120, 90)
TOL = 0.06


def brief_text(game):
    parts = [game.get('controls', ''), game.get('description', '')]
    return ' '.join(p for p in parts if p)


def click_cells(opts):
    out = []
    for name, spec in opts.items():
        if spec.get('kind') == 'click' and name.startswith('click '):
            out.append((spec['fx'], spec['fy'], name))
    return out


def covered(cells, area):
    """Nearest plain-click cell to `area`; covered if inside area expanded by TOL."""
    if area is None or not cells:
        return None, None
    x_lo, x_hi, y_lo, y_hi = area
    best, best_d = None, 1e9
    for fx, fy, name in cells:
        # distance to the rectangle (0 inside)
        dx = max(x_lo - fx, 0, fx - x_hi)
        dy = max(y_lo - fy, 0, fy - y_hi)
        d = (dx * dx + dy * dy) ** 0.5
        if d < best_d:
            best, best_d = (fx, fy, name), d
    inside = best_d <= TOL or (x_lo - TOL <= best[0] <= x_hi + TOL
                               and y_lo - TOL <= best[1] <= y_hi + TOL)
    return inside, best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--floor', type=int, default=0)
    ap.add_argument('--games', nargs='*', default=None)
    a = ap.parse_args()
    games = {}
    for path in ('dataset/games.json', 'testbed/games.json'):
        d = json.loads(Path(path).read_text())
        for gid, g in d['games'].items():
            games[gid] = g
    if a.games:
        games = {k: v for k, v in games.items() if k in set(a.games)}

    hdr = (f'{"game":22s} {"cap":>4s} {"prune":>5s} {"n_opt":>5s} {"covered":>8s}  nearest click')
    if a.floor > 0:
        hdr += '  floor(grid/clicks)'
    print(hdr)
    print('-' * 100)
    for gid in sorted(games):
        text = brief_text(games[gid])
        w, h = games[gid].get('viewport') or [1600, 900]
        aspect = w / h
        area = BUTTON_AREAS.get(gid)
        guaranteed = 0
        if a.floor > 0:
            fc, fr = _floor_grid(max(a.floor, 24), aspect)
            guaranteed = fc * fr
        for cap in CAPS:
            for prune in (0, 1):
                opts = build_options(text, max_slots=cap, prune=bool(prune),
                                     width=w, height=h, click_floor=a.floor)
                cells = click_cells(opts)
                ok, near = covered(cells, area)
                if near and area:
                    fx, fy, name = near
                    x_lo, x_hi, y_lo, y_hi = area
                    dx = max(x_lo - fx, 0, fx - x_hi)
                    dy = max(y_lo - fy, 0, fy - y_hi)
                    near_s = f'{name} (gap {((dx*dx+dy*dy)**0.5):.3f})'
                else:
                    near_s = 'n/a'
                cov = ('keyboard' if gid in KEYBOARD_MENUS
                       else 'yes' if ok else ('no' if area else 'unknown'))
                line = f'{gid:22s} {cap:>4d} {prune:>5d} {len(opts):>5d} {cov:>8s}  {near_s}'
                if a.floor > 0:
                    line += f'  {guaranteed}/{len(cells)}'
                print(line)
        print()


if __name__ == '__main__':
    main()
