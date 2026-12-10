"""Phase-3 A0a: capture_menu_frames.py produces a non-empty viewport-size JPEG.

Runs the script in a subprocess on one testbed game (a clean interpreter, so the
testbed gga package wins over dataset/gga on sys.path). Skips when Playwright's
Chromium is not installed.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

WS = Path(__file__).resolve().parents[1]
SCRIPT = WS / 'scripts' / 'capture_menu_frames.py'
GAME = 'tb_2048'


def _chromium_available() -> bool:
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            return Path(p.chromium.executable_path).exists()
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _chromium_available(),
                                reason='Playwright Chromium not installed')


def test_capture_first_frame(tmp_path):
    out = tmp_path / 'frames'
    env = {'GGA_HEADLESS': '1', 'GGA_ROOT': str(WS / 'testbed'),
           'PYTHONPATH': str(WS / 'src')}
    import os
    r = subprocess.run(
        [sys.executable, str(SCRIPT), '--root', 'testbed', '--games', GAME,
         '--out', str(out)],
        capture_output=True, text=True, timeout=300,
        env={**os.environ, **env}, cwd=str(WS))
    assert r.returncode == 0, r.stderr + r.stdout

    jpg = out / f'{GAME}_t0.jpg'
    assert jpg.is_file() and jpg.stat().st_size > 1000
    data = jpg.read_bytes()
    assert data[:2] == b'\xff\xd8'                     # JPEG SOI

    games = json.loads((WS / 'testbed' / 'games.json').read_text())
    default_vp = games['default_viewport']
    row = games['games'][GAME]
    want = tuple(row.get('viewport', default_vp))

    # parse SOF for the real pixel size (no PIL needed)
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        seg = int.from_bytes(data[i + 2:i + 4], 'big')
        if marker in (0xC0, 0xC1, 0xC2):
            h = int.from_bytes(data[i + 5:i + 7], 'big')
            w = int.from_bytes(data[i + 7:i + 9], 'big')
            assert (w, h) == want
            break
        i += 2 + seg
    else:
        pytest.fail('no SOF marker in JPEG')

    manifest = json.loads((out / 'manifest.json').read_text())
    assert any(e['file'] == f'{GAME}_t0.jpg' and e['game'] == GAME for e in manifest)
