"""Embed a fixed set of real menu frames as a notebook code cell."""
import argparse
import base64
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRAME_FILES = (
    'asteroid_capitalist_t0.jpg',
    'cavebots_t0.jpg',
    'off_line_t0.jpg',
    'tb_2048_t0.jpg',
)
MAX_CELL_BYTES = 1_000_000


def build_cell(source_dir: Path) -> str:
    entries = []
    for name in FRAME_FILES:
        image_path = Path(source_dir) / name
        image_bytes = image_path.read_bytes()
        if not image_bytes:
            raise ValueError(f'frame is empty: {image_path}')
        encoded = base64.b64encode(image_bytes).decode('ascii')
        entries.append(f'    {name!r}: _p3_base64.b64decode({encoded!r}),')

    source = (
        'import base64 as _p3_base64\n'
        'P3_SPIKE_FRAME_JPEGS = {\n'
        + '\n'.join(entries)
        + '\n}\n'
    )
    if len(source.encode('utf-8')) >= MAX_CELL_BYTES:
        raise ValueError(
            f'embedded frame cell must be smaller than {MAX_CELL_BYTES} bytes'
        )
    return source


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-dir', type=Path, default=ROOT / 'experiments' / 'menu_frames')
    parser.add_argument('--output', type=Path, default=ROOT / 'kaggle' / 'p3_spike_frames_cell.py')
    args = parser.parse_args(argv)
    source = build_cell(args.source_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(source, encoding='utf-8', newline='\n')
    print(f'Wrote {args.output} ({len(source.encode("utf-8"))} bytes)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
