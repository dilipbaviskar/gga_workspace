"""Click-cell sizing for the option grids (Step 2.4 l-a3 analysis).

    python scripts/grid_vs_button.py --width 1600 --height 1000 --options 120
    python scripts/grid_vs_button.py --width 1600 --height 1000 --options 160 --grid-style centre

For each style prints the plain-click cell size in pixels and the smallest
on-screen button (w x h) that is *guaranteed* to contain at least one offered
click-cell centre, for a button placed anywhere on screen.

Guarantee rule: grid centres form a product lattice; the farthest any screen
point can be from the nearest centre is half a cell in each axis, so a
rectangle contains a centre iff its width >= cell_w AND its height >= cell_h.
For 'centre' two grids are offered; the coarsest (uniform 40%) subset alone
gives the guarantee, so the required button is sized to that grid. The finer
central grid's cell size is printed for reference.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _env
_env.setup()
from gga_agent.action_space import CENTRE_LO, CENTRE_HI, _cells, best_grid


def grids(n, aspect, style):
    """-> list of (label, cols, rows, fx0, fy0, fx1, fy1) covering the offered click cells."""
    if style != 'centre' or n < 8:
        cols, rows = best_grid(n, aspect)
        return [('uniform', cols, rows, 0.0, 0.0, 1.0, 1.0)]
    n_uni = max(1, round(n * 0.4))
    cu, ru = best_grid(n_uni, aspect)
    out = [('uniform~40%', cu, ru, 0.0, 0.0, 1.0, 1.0)]
    rest = n - cu * ru
    cc, rc = best_grid(rest, aspect)
    span = CENTRE_HI - CENTRE_LO
    out.append(('centre~60%', cc, rc, CENTRE_LO, CENTRE_LO, CENTRE_HI, CENTRE_HI))
    return out


def cell_px(width, height, cols, rows, fx0, fy0, fx1, fy1):
    return ((fx1 - fx0) * width / cols, (fy1 - fy0) * height / rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--width', type=int, default=1600)
    ap.add_argument('--height', type=int, default=1000)
    ap.add_argument('--options', type=int, required=True, help='plain-click slot budget N')
    ap.add_argument('--grid-style', choices=['uniform', 'centre'], default='uniform')
    ap.add_argument('--button-w', type=float, default=None, help='button width px (check only)')
    ap.add_argument('--button-h', type=float, default=None, help='button height px (check only)')
    a = ap.parse_args()
    aspect = a.width / a.height
    print(f'{a.width}x{a.height}  options={a.options}  style={a.grid_style}')
    guaranteed = None
    for label, cols, rows, fx0, fy0, fx1, fy1 in grids(a.options, aspect, a.grid_style):
        cw, ch = cell_px(a.width, a.height, cols, rows, fx0, fy0, fx1, fy1)
        cells = cols * rows
        print(f'  {label:12s} grid {cols:2d}x{rows:2d} = {cells:3d} cells   '
              f'cell {cw:6.1f} x {ch:6.1f} px')
        if guaranteed is None or cw * ch > guaranteed[0] * guaranteed[1]:
            guaranteed = (cw, ch)      # coarsest grid = largest cells = the guarantee
    bw, bh = guaranteed
    print(f'  guaranteed: a button >= {bw:.0f} x {bh:.0f} px always contains a click point')
    if a.button_w is not None and a.button_h is not None:
        ok = a.button_w >= bw and a.button_h >= bh
        print(f'  button {a.button_w:.0f} x {a.button_h:.0f} px: '
              f'{"CONTAINS a click point" if ok else "NOT guaranteed"}')


if __name__ == '__main__':
    main()
