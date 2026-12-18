"""P3-A3 notebook packaging tests; no GPU or Kaggle access."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / 'kaggle' / 'build_notebook.py'
# SHA256s captured with the pre-A3 builder from this starter and package source.
BASELINE_HASHES = {
    'base': '12ea0a99559ef13130372decad74f4b1fd7e670d521895f851a8c56af8f149fa',
    'drex8bit': 'a557a537e2099e291ad7fe9b783baebe82c3b24ac64f28ec043bd6dc5a4d22a0',
    'drexcompile': '88f2b1b115b05794722807d30febbeffbdcfd877b0e1123da562fcf6b4c905fe',
}


def _build(output, *args):
    subprocess.run(
        [sys.executable, str(BUILDER), *args, '--output', str(output)],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return output.read_bytes()


def _notebook(path):
    return json.loads(path.read_text(encoding='utf-8'))


def _source(cell):
    source = cell.get('source', '')
    return ''.join(source) if isinstance(source, list) else source


def test_existing_variants_remain_byte_identical_without_extra_cells(tmp_path):
    for variant, expected_hash in BASELINE_HASHES.items():
        output = tmp_path / f'{variant}.ipynb'
        args = [] if variant == 'base' else ['--setup-variant', variant]
        content = _build(output, *args)
        assert hashlib.sha256(content).hexdigest() == expected_hash


def test_planner_setup_and_extra_cell_compile_and_keep_order(tmp_path):
    extra = ROOT / 'kaggle' / 'p3_spike_cell.py'
    second_extra = tmp_path / 'marker.py'
    second_extra.write_text("P3_SPIKE_VARIANT = 'test'\n", encoding='utf-8')
    output = tmp_path / 'planner.ipynb'
    _build(
        output,
        '--setup-variant', 'planner',
        '--planner-dequant', '1',
        '--planner-remove-dispatch', '0',
        '--extra-cell', str(extra),
        '--extra-cell', str(second_extra),
        '--no-serve',
    )
    notebook = _notebook(output)
    code_cells = [cell for cell in notebook['cells'] if cell['cell_type'] == 'code']
    for index, cell in enumerate(code_cells):
        compile(_source(cell), f'notebook-cell-{index}', 'exec')

    setup = _source(code_cells[0])
    assert setup.count("planner_status = {") == 1
    assert setup.count('AutoModelForImageTextToText.from_pretrained(') == 1
    assert "_p3_config.quantization_config['dequantize'] = bool(1)" in setup
    assert 'if 0:' in setup
    assert setup.count('    bar.n = 97\n') == 1
    assert setup.index("planner_status = {") < setup.index('    bar.n = 97\n')
    assert setup.count('_t_setup0 = _p3_time.perf_counter()') == 1
    assert _source(code_cells[2]) == extra.read_text(encoding='utf-8')
    assert _source(code_cells[3]) == "P3_SPIKE_VARIANT = 'test'\n"
    assert len(code_cells) == 4


def test_os_atlas_planner_setup_and_backend_cells_compile(tmp_path):
    backend_cell = ROOT / 'kaggle' / 'p3_os_atlas_backend.py'
    frames_cell = ROOT / 'kaggle' / 'p3_spike_frames_cell.py'
    spike_cell = ROOT / 'kaggle' / 'p3_spike_cell.py'
    output = tmp_path / 'os_atlas_planner.ipynb'
    _build(
        output,
        '--setup-variant', 'planner',
        '--planner-backend', 'os-atlas',
        '--extra-cell', str(backend_cell),
        '--extra-cell', str(frames_cell),
        '--extra-cell', str(spike_cell),
        '--no-serve',
    )
    notebook = _notebook(output)
    code_cells = [cell for cell in notebook['cells'] if cell['cell_type'] == 'code']
    for index, cell in enumerate(code_cells):
        compile(_source(cell), f'notebook-cell-{index}', 'exec')

    setup = _source(code_cells[0])
    assert "model_type') == 'qwen2_vl'" in setup
    assert 'Qwen2VLForConditionalGeneration.from_pretrained(' in setup
    assert 'local_files_only=True' in setup
    assert 'compressed-tensors' not in setup
    assert 'planner_status.json' in setup
    assert 'failure_stage' in setup
    assert "planner_status['free_vram_gb']" in setup
    assert _source(code_cells[2]) == backend_cell.read_text(encoding='utf-8')
    assert _source(code_cells[3]) == frames_cell.read_text(encoding='utf-8')
    assert len(_source(code_cells[3]).encode('utf-8')) < 1_000_000
    assert _source(code_cells[4]) == spike_cell.read_text(encoding='utf-8')
    assert len(code_cells) == 5
