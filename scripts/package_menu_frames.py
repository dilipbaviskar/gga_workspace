"""Stage the menu-frame images, labels, and manifest as a private Kaggle dataset.

    python scripts/package_menu_frames.py
    kaggle datasets create -p kaggle/menu_frames_dataset --dir-mode zip
"""
import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / 'experiments' / 'menu_frames'
DEFAULT_OUTPUT = ROOT / 'kaggle' / 'menu_frames_dataset'


def _manifest_entries(value) -> list[dict]:
    entries = value if isinstance(value, list) else value.get('frames', [])
    if not isinstance(entries, list) or any(not isinstance(item, dict) for item in entries):
        raise ValueError('manifest.json must be a list or an object containing a frames list')
    return entries


def _safe_frame_name(value) -> str:
    if not isinstance(value, str):
        raise ValueError(f'manifest frame file must be a string, got {value!r}')
    path = Path(value)
    if path.name != value or value in {'', '.', '..'}:
        raise ValueError(f'frame file must be a root-level filename, got {value!r}')
    return value


def package(source: Path = DEFAULT_SOURCE, output: Path = DEFAULT_OUTPUT) -> int:
    manifest_path = source / 'manifest.json'
    labels_path = source / 'labels.json'
    manifest_raw = json.loads(manifest_path.read_text(encoding='utf-8'))
    entries = _manifest_entries(manifest_raw)
    labels = json.loads(labels_path.read_text(encoding='utf-8'))
    if not isinstance(labels, dict):
        raise ValueError('labels.json must contain an object keyed by frame filename')

    filenames = [_safe_frame_name(entry.get('file')) for entry in entries]
    if len(filenames) != len(set(filenames)):
        raise ValueError('manifest.json contains duplicate frame filenames')
    missing_labels = [filename for filename in filenames if filename not in labels]
    if missing_labels:
        raise ValueError(f'labels.json has no entry for manifest frames: {missing_labels}')
    missing_frames = [filename for filename in filenames if not (source / filename).is_file()]
    if missing_frames:
        raise FileNotFoundError(f'manifest frames are missing from {source}: {missing_frames}')

    output.mkdir(parents=True, exist_ok=True)
    for filename in filenames:
        shutil.copy2(source / filename, output / filename)
    shutil.copy2(manifest_path, output / 'manifest.json')
    shutil.copy2(labels_path, output / 'labels.json')
    metadata = {
        'title': 'gga-menu-frames',
        'id': 'dilipbdilipb/gga-menu-frames',
        'isPrivate': True,
        'licenses': [{'name': 'other'}],
    }
    (output / 'dataset-metadata.json').write_text(
        json.dumps(metadata, indent=2) + '\n', encoding='utf-8'
    )
    return len(filenames)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=DEFAULT_SOURCE)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    count = package(args.source, args.output)
    size = sum(path.stat().st_size for path in args.output.iterdir() if path.is_file())
    print(f'Prepared {count} menu frame(s) in {args.output} ({size / 1e6:.1f} MB)')
    print('Dataset create command:')
    print(f'  kaggle datasets create -p "{args.output}" --dir-mode zip')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
