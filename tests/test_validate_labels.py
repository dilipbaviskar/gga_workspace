"""Tests for scripts/validate_labels.py on a small synthetic labels.json."""
import json

import pytest
from PIL import Image

import validate_labels as vl

MANIFEST = [
    {'file': 'a.jpg', 'game': 'g1', 'kind': 'menu'},
    {'file': 'b.jpg', 'game': 'g2', 'kind': 'menu'},
    {'file': 'c.jpg', 'game': 'g3', 'kind': 'unknown'},
]


def errs_for(entry):
    return vl.check_entry('a.jpg', entry)


def test_valid_click_entry():
    e = {'label': 'PLAY', 'box': [0.4, 0.34, 0.6, 0.46], 'needs': 'click'}
    assert errs_for(e) == []


def test_valid_key_and_none_entries():
    assert errs_for({'needs': 'key', 'key': 'Space'}) == []
    assert errs_for({'needs': 'none'}) == []
    assert errs_for({'needs': 'unknown'}) == []
    assert errs_for({'needs': 'click_anywhere'}) == []
    assert errs_for({'needs': 'click', 'effective_box': [0.1, 0.1, 0.9, 0.9],
                     'confidence': 'medium', 'sources': {}}) == []


def test_inverted_box():
    e = {'box': [0.6, 0.46, 0.4, 0.34], 'needs': 'click'}
    msgs = errs_for(e)
    assert any('x-range' in m for m in msgs)
    assert any('y-range' in m for m in msgs)


def test_out_of_range_box():
    assert any('x-range' in m for m in errs_for({'box': [-0.1, 0.1, 0.5, 0.5],
                                                 'needs': 'click'}))
    assert any('y-range' in m for m in errs_for({'box': [0.1, 0.1, 0.5, 1.2],
                                                 'needs': 'click'}))


def test_box_area_bounds():
    # area 0.0001 < MIN_AREA
    assert any('area' in m for m in errs_for({'box': [0.1, 0.1, 0.11, 0.11],
                                              'needs': 'click'}))
    # area 0.64 > MAX_AREA
    assert any('area' in m for m in errs_for({'box': [0.1, 0.1, 0.9, 0.9],
                                              'needs': 'click'}))
    # degenerate zero-area box
    assert errs_for({'box': [0.5, 0.5, 0.5, 0.6], 'needs': 'click'})


def test_small_dom_box_is_allowed_only_with_new_source_metadata():
    small_box = [0.1, 0.1, 0.11, 0.11]
    assert errs_for({
        'needs': 'click', 'box': small_box, 'confidence': 'medium',
        'sources': {'dom': {'needs': 'click', 'box': small_box}},
    }) == []
    assert any('area' in error for error in errs_for({
        'needs': 'click', 'box': small_box,
    }))


def test_bad_box_shape():
    for bad in ([0.1, 0.1, 0.5], 'nope', [0.1, 0.1, 0.5, 'x']):
        assert errs_for({'box': bad, 'needs': 'click'})


def test_click_requires_box():
    assert any('requires a box' in m for m in errs_for({'needs': 'click'}))
    assert errs_for({'needs': 'click', 'confidence': 'review'}) == []


def test_key_requires_key():
    assert any('requires a "key"' in m for m in errs_for({'needs': 'key'}))


def test_invalid_needs():
    assert errs_for({'needs': 'bogus'})


def test_validate_missing_and_extra_frames(tmp_path):
    labels = {
        'a.jpg': {'needs': 'click', 'box': [0.1, 0.1, 0.2, 0.2]},
        'b.jpg': {'needs': 'none'},
        'zzz.jpg': {'needs': 'none'},
        # c.jpg missing
    }
    errors, counts = vl.validate(labels, MANIFEST)
    assert any('c.jpg: missing from labels.json' in e for e in errors)
    assert any('zzz.jpg: in labels.json but not in manifest.json' in e for e in errors)
    assert counts['click'] == 1 and counts['none'] == 2


def test_validate_clean(tmp_path):
    labels = {f['file']: {'needs': 'unknown'} for f in MANIFEST}
    labels['a.jpg'] = {'needs': 'click', 'box': [0.4, 0.3, 0.6, 0.5], 'label': 'OK'}
    errors, counts = vl.validate(labels, MANIFEST)
    assert errors == []
    assert counts['unknown'] == 2 and counts['click'] == 1


def test_render_checked_draws_box(tmp_path):
    frame = tmp_path / 'a.jpg'
    Image.new('RGB', (100, 50), (10, 20, 30)).save(frame)
    (tmp_path / 'b.jpg').parent.mkdir(exist_ok=True)
    Image.new('RGB', (100, 50), (1, 2, 3)).save(tmp_path / 'b.jpg')
    Image.new('RGB', (100, 50), (4, 5, 6)).save(tmp_path / 'c.jpg')
    labels = {
        'a.jpg': {'needs': 'click', 'box': [0.1, 0.1, 0.5, 0.5], 'label': 'GO'},
        'b.jpg': {'needs': 'key', 'key': 'Space'},
        'c.jpg': {'needs': 'unknown'},
    }
    n = vl.render_checked(tmp_path, tmp_path / 'checked', MANIFEST, labels)
    assert n == 3
    for f in ('a.jpg', 'b.jpg', 'c.jpg'):
        assert (tmp_path / 'checked' / f).is_file()
    # box pixels were painted red inside the region, corner stays background
    px = Image.open(tmp_path / 'checked' / 'a.jpg').convert('RGB')
    r, g, b = px.getpixel((10, 15))  # on the left edge of the box (JPEG-tolerant)
    assert r > 150 and g < 110 and b < 110
    r, g, b = px.getpixel((1, 1))
    assert abs(r - 10) < 15 and abs(g - 20) < 15 and abs(b - 30) < 15


def test_real_labels_cover_manifest():
    """The shipped labels.json must have an entry for every manifest frame."""
    import validate_labels
    base = validate_labels.DEFAULT_DIR
    manifest = json.loads((base / vl.MANIFEST).read_text())
    labels = json.loads((base / vl.LABELS).read_text())
    errors, _ = vl.validate(labels, manifest)
    missing = [e for e in errors if 'missing from labels.json' in e]
    assert missing == []
