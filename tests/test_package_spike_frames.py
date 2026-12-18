import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import package_spike_frames


def test_real_frame_cell_is_complete_and_under_one_megabyte():
    source = package_spike_frames.build_cell(ROOT / 'experiments' / 'menu_frames')
    namespace = {}
    exec(compile(source, 'p3-spike-frames-cell', 'exec'), namespace)

    assert set(namespace['P3_SPIKE_FRAME_JPEGS']) == set(package_spike_frames.FRAME_FILES)
    assert len(source.encode('utf-8')) < 1_000_000
    for name in package_spike_frames.FRAME_FILES:
        assert namespace['P3_SPIKE_FRAME_JPEGS'][name] == (
            ROOT / 'experiments' / 'menu_frames' / name
        ).read_bytes()


def test_frame_cell_rejects_empty_and_oversized_inputs(tmp_path, monkeypatch):
    source_dir = tmp_path / 'frames'
    source_dir.mkdir()
    for name in package_spike_frames.FRAME_FILES:
        (source_dir / name).write_bytes(b'jpeg')
    (source_dir / package_spike_frames.FRAME_FILES[0]).write_bytes(b'')
    with pytest.raises(ValueError, match='frame is empty'):
        package_spike_frames.build_cell(source_dir)

    (source_dir / package_spike_frames.FRAME_FILES[0]).write_bytes(b'jpeg')
    monkeypatch.setattr(package_spike_frames, 'MAX_CELL_BYTES', 10)
    with pytest.raises(ValueError, match='must be smaller'):
        package_spike_frames.build_cell(source_dir)
