"""Dataset packaging coverage for the menu-grounding inputs."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import package_menu_frames as packager


def test_packages_manifest_frames_and_private_metadata(tmp_path):
    source = tmp_path / 'source'
    output = tmp_path / 'dataset'
    source.mkdir()
    (source / 'one.jpg').write_bytes(b'jpeg-bytes')
    (source / 'ignored.jpg').write_bytes(b'not-listed')
    (source / 'manifest.json').write_text(json.dumps([
        {'file': 'one.jpg', 'game': 'test'}
    ]), encoding='utf-8')
    (source / 'labels.json').write_text(json.dumps({
        'one.jpg': {'needs': 'unknown'}
    }), encoding='utf-8')

    assert packager.package(source, output) == 1
    assert (output / 'one.jpg').read_bytes() == b'jpeg-bytes'
    assert not (output / 'ignored.jpg').exists()
    assert json.loads((output / 'manifest.json').read_text(encoding='utf-8')) == [
        {'file': 'one.jpg', 'game': 'test'}
    ]
    metadata = json.loads((output / 'dataset-metadata.json').read_text(encoding='utf-8'))
    assert metadata['title'] == 'gga-menu-frames'
    assert metadata['isPrivate'] is True
