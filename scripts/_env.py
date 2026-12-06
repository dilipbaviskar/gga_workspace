"""Shared path setup: locate the unzipped competition dataset and put harness + our package on sys.path."""
import os
import sys
from pathlib import Path

WS = Path(__file__).resolve().parents[1]
DATASET = Path(os.environ.get('GGA_DATASET', WS / 'dataset')).resolve()


def setup():
    if not (DATASET / 'gga' / 'protocol.py').is_file():
        raise SystemExit(f'Dataset not found at {DATASET}. Unzip generalist-gaming-agent.zip into dataset/ '
                         f'or set GGA_DATASET.')
    os.environ.setdefault('GGA_ROOT', str(DATASET))
    for p in (str(DATASET), str(WS / 'src')):
        if p not in sys.path:
            sys.path.insert(0, p)
    return DATASET
