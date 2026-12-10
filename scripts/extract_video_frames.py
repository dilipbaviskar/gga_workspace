"""Extract still frames from replay videos for the menu-grounding eval
(Phase-3 A0a, gate G1). Local only.

For each video, saves the first frame plus N-1 evenly spaced frames as
``<stem>_f000.jpg`` ... into --out, then merges manifest entries into
<out>/manifest.json ({file, game, source, kind, width, height}; kind 'unknown' —
a guess to be corrected during labeling). Also registers pre-existing frame
directories with --existing DIR (repeatable): their *.jpg files are copied in as
``<dirname>_<name>.jpg``.

    python scripts/extract_video_frames.py runs/x/video/ep.webm --per-video 8
    python scripts/extract_video_frames.py --existing experiments/cavebots_floor

ffmpeg is taken from PATH, else from the Playwright browser cache
(ffmpeg-*/ffmpeg-*). If neither exists the script says so and exits 2.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = _ROOT / 'experiments' / 'menu_frames'
MANIFEST = 'manifest.json'


def find_ffmpeg() -> str | None:
    found = shutil.which('ffmpeg')
    if found:
        return found
    # Playwright ships an ffmpeg per browser revision; newest cache dir wins.
    candidates = []
    for base in (Path(os.environ.get('LOCALAPPDATA', '')) / 'ms-playwright',
                 Path.home() / '.cache' / 'ms-playwright'):
        if base.is_dir():
            candidates += sorted(base.glob('ffmpeg-*'), reverse=True)
    for d in candidates:
        for name in ('ffmpeg.exe', 'ffmpeg-win64.exe', 'ffmpeg-linux', 'ffmpeg'):
            p = d / name
            if p.is_file():
                return str(p)
    return None


def jpeg_size(path: Path) -> tuple[int, int] | None:
    data = path.read_bytes()[:65536]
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
            return (int.from_bytes(data[i + 7:i + 9], 'big'),
                    int.from_bytes(data[i + 5:i + 7], 'big'))
        i += 2 + seg_len
    return None


def video_duration(ffmpeg: str, video: Path) -> float | None:
    probe = shutil.which('ffprobe')
    if not probe:
        # ffmpeg -i prints duration on stderr; good enough for a fallback
        r = subprocess.run([ffmpeg, '-hide_banner', '-i', str(video)],
                           capture_output=True, text=True)
        import re
        m = re.search(r'Duration: (\d+):(\d+):([\d.]+)', r.stderr)
        if m:
            return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        return None
    r = subprocess.run([probe, '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'csv=p=0', str(video)], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def load_manifest(out: Path) -> list[dict]:
    p = out / MANIFEST
    if p.is_file():
        try:
            data = json.loads(p.read_text())
            return data if isinstance(data, list) else data.get('frames', [])
        except ValueError:
            pass
    return []


def upsert(out: Path, entry: dict) -> None:
    entries = [e for e in load_manifest(out) if e.get('file') != entry['file']]
    entries.append(entry)
    out.mkdir(parents=True, exist_ok=True)
    (out / MANIFEST).write_text(json.dumps(entries, indent=1) + '\n')


def extract_video(ffmpeg: str, video: Path, out: Path, per_video: int,
                  game: str | None) -> int:
    duration = video_duration(ffmpeg, video)
    if duration is None or duration <= 0:
        print(f'   skip {video.name}: could not read duration', file=sys.stderr)
        return 0
    stem = video.stem
    times = [0.0] + [duration * i / (per_video - 1) for i in range(1, per_video)] \
        if per_video > 1 else [0.0]
    saved = 0
    for i, t in enumerate(times):
        fname = f'{stem}_f{i:03d}.jpg'
        dest = out / fname
        r = subprocess.run(
            [ffmpeg, '-y', '-hide_banner', '-loglevel', 'error', '-ss', f'{t:.3f}',
             '-i', str(video), '-frames:v', '1', '-q:v', '3', str(dest)],
            capture_output=True, text=True)
        if r.returncode != 0 or not dest.is_file():
            print(f'   ffmpeg failed at {t:.1f}s of {video.name}: {r.stderr.strip()[:200]}',
                  file=sys.stderr)
            continue
        size = jpeg_size(dest)
        upsert(out, {'file': fname, 'game': game or stem,
                     'source': 'video', 'kind': 'unknown',
                     'width': size[0] if size else None,
                     'height': size[1] if size else None,
                     'note': f'{video.name} @ {t:.1f}s'})
        saved += 1
    return saved


def register_existing(src_dir: Path, out: Path) -> int:
    """Copy the first (title) frame of each subdirectory holding JPEGs."""
    saved = 0
    by_dir: dict[Path, list[Path]] = {}
    for img in src_dir.rglob('*.jpg'):
        by_dir.setdefault(img.parent, []).append(img)
    for parent, imgs in sorted(by_dir.items()):
        img = sorted(imgs)[0]
        # include the subdir: runs of the same game share frame names (f_0000.2.jpg)
        tag = f'{parent.name}_' if parent != src_dir else ''
        dest = out / f'{src_dir.name}_{tag}{img.stem}.jpg'
        if dest.resolve() == img.resolve():
            continue
        shutil.copy2(img, dest)
        size = jpeg_size(dest)
        game = src_dir.name
        upsert(out, {'file': dest.name, 'game': game, 'source': 'existing',
                     'kind': 'menu', 'width': size[0] if size else None,
                     'height': size[1] if size else None,
                     'note': f'pre-existing frame {img.relative_to(src_dir.parent)}'})
        saved += 1
    return saved


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('videos', nargs='*', help='video files (.webm/.mp4) to sample')
    ap.add_argument('--per-video', type=int, default=8,
                    help='frames per video: first frame + evenly spaced rest')
    ap.add_argument('--game', default=None,
                    help='game id stamped into manifest entries (default: video stem)')
    ap.add_argument('--out', default=str(DEFAULT_OUT))
    ap.add_argument('--existing', action='append', default=[],
                    help='directory of pre-existing frames to register (repeatable)')
    a = ap.parse_args()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    total = 0

    if a.existing:
        for d in a.existing:
            src = Path(d)
            if not src.is_dir():
                print(f'   skip --existing {d}: not a directory', file=sys.stderr)
                continue
            n = register_existing(src, out)
            print(f'{src}: registered {n} frame(s) as source=existing')
            total += n

    videos = [Path(v) for v in a.videos]
    videos = [v for v in videos if v.is_file()]
    if videos:
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            print('ffmpeg not found on PATH or in the Playwright cache; '
                  'skipping video extraction', file=sys.stderr)
            return 2
        print(f'ffmpeg: {ffmpeg}')
        for v in videos:
            n = extract_video(ffmpeg, v, out, a.per_video, a.game)
            print(f'{v.name}: {n} frame(s)')
            total += n
    elif a.videos:
        print('no readable video paths given', file=sys.stderr)
        return 2

    if total == 0:
        print('nothing to do: no videos and no --existing dirs')
    else:
        print(f'wrote {total} frame(s) under {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
