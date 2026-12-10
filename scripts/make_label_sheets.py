"""Make labeling aids for the menu-grounding eval (Phase-3 A0b). Local only.

For every frame listed in experiments/menu_frames/manifest.json this writes a
copy with a labelled 10 % grid overlay (lines every 10 %, tick labels 0.0-1.0
on all four edges, semi-transparent) to <out>/sheets/, plus a contact sheet
per ``--group`` frames (default 6) under <out>/sheets/contact_XX.jpg so frames
can be eyeballed in batches.

With ``--init-labels`` it also writes experiments/menu_frames/labels.json
pre-filled with {"needs": "unknown"} for every manifest frame — no boxes are
guessed; the four public games (asteroid_capitalist, blarglike, cavebots,
off_line) get a note that the button position is unknown.

    python scripts/make_label_sheets.py
    python scripts/make_label_sheets.py --init-labels
"""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = _ROOT / 'experiments' / 'menu_frames'
MANIFEST = 'manifest.json'
LABELS = 'labels.json'

# Public games whose button position cannot be read from source; frames stay
# "unknown" until a human labels them by eye.
PUBLIC_GAMES = {'asteroid_capitalist', 'blarglike', 'cavebots', 'off_line'}
PUBLIC_NOTE = 'public game; button position unknown'

GRID_STEPS = 11          # 0.0 .. 1.0 inclusive
GRID_RGBA = (255, 60, 60, 110)
LABEL_RGBA = (255, 214, 0)
LABEL_STROKE = (0, 0, 0)

_FONT_CANDIDATES = ['arial.ttf', 'DejaVuSans.ttf', 'segoeui.ttf']


def _load_manifest(path: Path) -> list[dict]:
    data = json.loads(path.read_text())
    return data if isinstance(data, list) else data.get('frames', [])


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in _FONT_CANDIDATES:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10 has no size kwarg
        return ImageFont.load_default()


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def draw_grid(img: Image.Image) -> Image.Image:
    """Return img with a semi-transparent 10 % grid and 0.0-1.0 edge labels."""
    w, h = img.size
    base = img.convert('RGBA')
    overlay = Image.new('RGBA', img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    for i in range(GRID_STEPS):
        t = i / (GRID_STEPS - 1)
        x = round(t * (w - 1))
        y = round(t * (h - 1))
        d.line([(x, 0), (x, h - 1)], fill=GRID_RGBA, width=2)
        d.line([(0, y), (w - 1, y)], fill=GRID_RGBA, width=2)
    base = Image.alpha_composite(base, overlay)

    d = ImageDraw.Draw(base)
    font = _font(max(14, min(w, h) // 45))
    pad = max(4, font.size // 3 if hasattr(font, 'size') else 6)
    for i in range(GRID_STEPS):
        t = f'{i / (GRID_STEPS - 1):.1f}'
        x = round(i / (GRID_STEPS - 1) * (w - 1))
        y = round(i / (GRID_STEPS - 1) * (h - 1))
        # horizontal-axis labels along the top and bottom edges
        for cy in (pad, h - pad):
            bb = d.textbbox((x, cy), t, font=font, anchor='mm')
            tx = _clamp(x, bb[2] / 2 + pad, w - bb[2] / 2 - pad)
            d.text((tx, cy), t, font=font, fill=LABEL_RGBA,
                   anchor='mm', stroke_width=2, stroke_fill=LABEL_STROKE)
        # vertical-axis labels along the left and right edges
        for cx in (pad, w - pad):
            bb = d.textbbox((cx, y), t, font=font, anchor='mm')
            ty = _clamp(y, bb[3] / 2 + pad, h - bb[3] / 2 - pad)
            anchor = 'rm' if cx < w / 2 else 'lm'
            d.text((cx, ty), t, font=font, fill=LABEL_RGBA,
                   anchor=anchor, stroke_width=2, stroke_fill=LABEL_STROKE)
    return base.convert('RGB')


def contact_sheet(paths: list[Path], out_path: Path, thumb_w: int = 760) -> None:
    """Tile up to 6 frames (2x3) with filename captions into one JPEG."""
    cols, rows = 2, 3
    gap, cap_h = 8, 26
    thumbs = []
    for p in paths:
        im = Image.open(p).convert('RGB')
        th = max(1, round(im.height * thumb_w / im.width))
        thumbs.append((p.name, im.resize((thumb_w, th), Image.LANCZOS)))
    tw = max(t.width for _, t in thumbs)
    th = max(t.height for _, t in thumbs)
    sheet = Image.new('RGB', (cols * tw + (cols + 1) * gap,
                              rows * (th + cap_h) + (rows + 1) * gap),
                      (24, 24, 28))
    d = ImageDraw.Draw(sheet)
    font = _font(18)
    for idx, (name, t) in enumerate(thumbs):
        r, c = divmod(idx, cols)
        x = gap + c * (tw + gap)
        y = gap + r * (th + cap_h + gap)
        sheet.paste(t, (x, y + cap_h))
        d.text((x + 4, y + 4), name, font=font, fill=(255, 255, 255))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, quality=88)


def init_labels(manifest: list[dict], path: Path) -> None:
    labels = {}
    for e in manifest:
        entry = {'needs': 'unknown'}
        if e.get('game') in PUBLIC_GAMES:
            entry['note'] = PUBLIC_NOTE
        labels[e['file']] = entry
    path.write_text(json.dumps(labels, indent=1) + '\n')


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dir', default=str(DEFAULT_DIR),
                    help='menu_frames dir holding manifest.json and the frames')
    ap.add_argument('--out', default=None,
                    help='output dir for sheets (default <dir>/sheets)')
    ap.add_argument('--group', type=int, default=6,
                    help='frames per contact sheet')
    ap.add_argument('--thumb-w', type=int, default=760,
                    help='contact-sheet thumbnail width in px')
    ap.add_argument('--init-labels', action='store_true',
                    help=f'write {LABELS} pre-filled with {{"needs": "unknown"}}')
    a = ap.parse_args()

    base = Path(a.dir)
    manifest = _load_manifest(base / MANIFEST)
    out = Path(a.out) if a.out else base / 'sheets'
    out.mkdir(parents=True, exist_ok=True)

    if a.init_labels:
        init_labels(manifest, base / LABELS)
        print(f'wrote {base / LABELS} ({len(manifest)} frames, all needs=unknown)')

    written = []
    for e in manifest:
        src = base / e['file']
        dst = out / e['file']
        try:
            draw_grid(Image.open(src)).save(dst, quality=90)
            written.append(dst)
        except OSError as exc:
            print(f'FAILED {e["file"]}: {exc}')

    n_sheets = 0
    for i in range(0, len(written), a.group):
        contact_sheet(written[i:i + a.group],
                      out / 'contact' / f'contact_{n_sheets:02d}.jpg',
                      thumb_w=a.thumb_w)
        n_sheets += 1

    print(f'wrote {len(written)} grid sheet(s) to {out} '
          f'({n_sheets} contact sheet(s) of {a.group})')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
