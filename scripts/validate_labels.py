"""Validate experiments/menu_frames/labels.json and render check images.

Checks every entry against the manifest:
  * every manifest frame has a labels.json entry (and vice versa)
  * needs is one of click / click_anywhere / key / none / unknown
  * needs=click requires a box; needs=key requires a key
  * box is [x0, y0, x1, y1] in 0-1 fractions, ordered, with area between
    0.2 % and 40 % of the frame
  * optional effective_box, sources, and confidence fields are valid

Every frame is rendered into <out>/checked/ with its labelled box drawn on
top (frames without a box are copied unchanged) so labels can be eyeballed.
Prints counts per needs value and lists frames still marked unknown.

    python scripts/validate_labels.py
    python scripts/validate_labels.py --labels /tmp/labels.json --no-render
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw

_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = _ROOT / 'experiments' / 'menu_frames'
MANIFEST = 'manifest.json'
LABELS = 'labels.json'

NEEDS = {'click', 'click_anywhere', 'key', 'none', 'unknown'}
CONFIDENCE = {'high', 'medium', 'review'}
MIN_AREA = 0.002    # 0.2 % of the frame
MAX_AREA = 0.40     # 40 % of the frame
BOX_RGBA = (255, 40, 40)


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check_entry(name: str, entry: dict) -> list[str]:
    """Return a list of validation error strings for one labels.json entry."""
    errors = []
    if not isinstance(entry, dict):
        return [f'{name}: entry is not an object']
    needs = entry.get('needs')
    if not isinstance(needs, str) or needs not in NEEDS:
        errors.append(f'{name}: needs must be one of {sorted(NEEDS)}, got {needs!r}')
    confidence = entry.get('confidence')
    box = entry.get('box')
    if box is not None:
        min_area = 0.0 if isinstance(entry.get('sources'), dict) else MIN_AREA
        errors += check_box(name, box, min_area=min_area)
    effective_box = entry.get('effective_box')
    if effective_box is not None:
        errors += check_box(name, effective_box, max_area=1.0,
                            min_area=0.0, field='effective_box')
    if needs == 'click' and box is None and effective_box is None and confidence != 'review':
        errors.append(f'{name}: needs=click requires a box')
    if needs == 'key' and not entry.get('key'):
        errors.append(f'{name}: needs=key requires a "key"')
    if confidence is not None and (
            not isinstance(confidence, str) or confidence not in CONFIDENCE):
        errors.append(f'{name}: confidence must be one of {sorted(CONFIDENCE)}, got {confidence!r}')
    if 'sources' in entry and not isinstance(entry['sources'], dict):
        errors.append(f'{name}: sources must be an object')
    return errors


def check_box(name: str, box, max_area: float = MAX_AREA,
              min_area: float = MIN_AREA, field: str = 'box') -> list[str]:
    """Validate a [x0, y0, x1, y1] normalised box; return error strings."""
    errors = []
    if not (isinstance(box, (list, tuple)) and len(box) == 4
            and all(_is_num(v) for v in box)):
        return [f'{name}: {field} must be [x0, y0, x1, y1] of 4 numbers, got {box!r}']
    x0, y0, x1, y1 = (float(v) for v in box)
    if not (0.0 <= x0 < x1 <= 1.0):
        errors.append(f'{name}: {field} x-range {x0:.3f}..{x1:.3f} not ordered/inside 0-1')
    if not (0.0 <= y0 < y1 <= 1.0):
        errors.append(f'{name}: {field} y-range {y0:.3f}..{y1:.3f} not ordered/inside 0-1')
    area = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    if not (min_area <= area <= max_area):
        errors.append(f'{name}: {field} area {area:.4f} outside [{min_area}, {max_area}]')
    return errors


def validate(labels: dict, manifest: list[dict]) -> tuple[list[str], Counter]:
    """Check labels against manifest frames. Returns (errors, needs_counts)."""
    errors = []
    files = [e['file'] for e in manifest]
    known = set(files)
    for f in files:
        if f not in labels:
            errors.append(f'{f}: missing from labels.json')
    for f in labels:
        if f not in known:
            errors.append(f'{f}: in labels.json but not in manifest.json')
    counts = Counter()
    for f, entry in labels.items():
        if isinstance(entry, dict):
            counts[entry.get('needs')] += 1
        errors += check_entry(f, entry)
    return errors, counts


def draw_box(img: Image.Image, box, label: str | None = None) -> Image.Image:
    """Return a copy of img with the normalised box outlined in red."""
    out = img.convert('RGB')
    d = ImageDraw.Draw(out)
    w, h = out.size
    x0, y0, x1, y1 = (v * s for v, s in zip(box, (w, h, w, h)))
    width = max(2, round(min(w, h) / 400))
    d.rectangle([x0, y0, x1, y1], outline=BOX_RGBA, width=width)
    if label:
        d.text((x0 + width, y0 + width), label, fill=BOX_RGBA)
    return out


def render_checked(base: Path, out_dir: Path, manifest: list[dict],
                   labels: dict) -> int:
    """Write one checked/<file>.jpg per manifest frame; returns count written."""
    out_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    for e in manifest:
        f = e['file']
        src = base / f
        dst = out_dir / f
        entry = labels.get(f)
        box = entry.get('box') if isinstance(entry, dict) else None
        try:
            img = Image.open(src)
            if isinstance(box, (list, tuple)) and len(box) == 4:
                img = draw_box(img, box, entry.get('label'))
            img.convert('RGB').save(dst, quality=92)
            n += 1
        except OSError as exc:
            print(f'FAILED {f}: {exc}')
    return n


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dir', default=str(DEFAULT_DIR),
                    help='menu_frames dir holding manifest.json, frames, labels.json')
    ap.add_argument('--labels', default=None, help='labels.json path')
    ap.add_argument('--out', default=None,
                    help='checked-image dir (default <dir>/checked)')
    ap.add_argument('--no-render', action='store_true',
                    help='validate only; do not write checked images')
    a = ap.parse_args()

    base = Path(a.dir)
    labels_path = Path(a.labels) if a.labels else base / LABELS
    manifest = json.loads((base / MANIFEST).read_text())
    manifest = manifest if isinstance(manifest, list) else manifest.get('frames', [])
    if not labels_path.is_file():
        print(f'no labels file at {labels_path}; run make_label_sheets.py --init-labels',
              file=sys.stderr)
        return 2
    labels = json.loads(labels_path.read_text())

    errors, counts = validate(labels, manifest)

    print('counts per needs:')
    for k in sorted(counts, key=lambda k: (k is None, str(k))):
        print(f'  {k}: {counts[k]}')
    unknown = sorted(f for f, e in labels.items()
                     if isinstance(e, dict) and e.get('needs') == 'unknown')
    print(f'\n{len(unknown)} frame(s) still unknown:')
    for f in unknown:
        print(f'  {f}')

    if errors:
        print(f'\n{len(errors)} error(s):')
        for e in errors:
            print(f'  {e}')
    if not a.no_render:
        out = Path(a.out) if a.out else base / 'checked'
        n = render_checked(base, out, manifest, labels)
        print(f'\nwrote {n} checked image(s) to {out}')
    return 1 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
