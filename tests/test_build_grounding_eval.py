"""Grounding-kernel build validation without GPU or Kaggle access."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'kaggle'))
import build_grounding_eval as builder


PLANNER_SOURCE = '''RULES = "unchanged planner prompt"

def parse_card(text):
    return None

class GemmaBackend:
    def __init__(self, model, processor, max_new_tokens, side):
        pass

    def generate(self, jpeg, brief, reason, recent):
        return ""

def parse_point_action(text):
    return None

def planner_targets(brief):
    return []

class OSAtlasBackend:
    def __init__(self, model, processor, max_new_tokens=48):
        pass

    def generate(self, jpeg, brief, reason, recent, target=None):
        return ""
'''
SETUP_SOURCE = (
    "config.quantization_config['dequantize'] = True\n"
    "remove_dispatch(model)\n"
)


def _write_inputs(root, needs='click'):
    starter = root / 'kaggle' / 'llm_starter'
    replay = root / 'kaggle' / 'replay_gemma_push'
    planner_dir = root / 'src' / 'gga_agent'
    labels_dir = root / 'experiments' / 'menu_frames'
    for path in (starter, replay, planner_dir, labels_dir):
        path.mkdir(parents=True, exist_ok=True)
    notebook = {
        'cells': [{
            'cell_type': 'code',
            'id': 'gemma-setup',
            'source': SETUP_SOURCE.splitlines(keepends=True),
            'metadata': {},
            'outputs': [{'output_type': 'stream', 'text': 'old output'}],
            'execution_count': 1,
        }],
        'metadata': {'kernelspec': {'name': 'python3', 'language': 'python'}},
        'nbformat': 4,
        'nbformat_minor': 5,
    }
    (starter / builder.STARTER.name).write_text(json.dumps(notebook), encoding='utf-8')
    (replay / 'kernel-metadata.json').write_text(json.dumps({
        'id': 'dilipbdilipb/gga-replay-gemma',
        'title': 'GGA Replay Gemma',
        'code_file': 'old.ipynb',
        'model_sources': ['google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2'],
        'dataset_sources': [],
        'competition_sources': ['generalist-gaming-agent'],
        'enable_gpu': True,
        'enable_internet': False,
        'docker_image': 'same-image',
        'machine_shape': 'same-machine',
    }), encoding='utf-8')
    planner_path = planner_dir / 'planner.py'
    planner_path.write_text(PLANNER_SOURCE, encoding='utf-8')
    (planner_dir / '__init__.py').write_text('', encoding='utf-8')
    (labels_dir / 'labels.json').write_text(json.dumps({
        'one.jpg': {'needs': needs, 'box': [0.2, 0.2, 0.3, 0.3]}
    }), encoding='utf-8')
    for directory in (root / 'dataset', root / 'testbed'):
        directory.mkdir(exist_ok=True)
        (directory / 'games.json').write_text(json.dumps({'games': {
            'one': {'genre': 'Puzzle'}
        }}), encoding='utf-8')
    return planner_path


def test_build_reuses_setup_and_embeds_planner_and_metadata(tmp_path):
    planner_path = _write_inputs(tmp_path)
    output = tmp_path / 'grounding_eval_push'
    builder.build(tmp_path, output, planner_path)

    notebook = json.loads((output / 'grounding-eval.ipynb').read_text(encoding='utf-8'))
    code_cells = [cell for cell in notebook['cells'] if cell['cell_type'] == 'code']
    setup_source = builder._source(code_cells[0])
    assert setup_source == SETUP_SOURCE
    assert code_cells[0]['outputs'] == []
    assert code_cells[0]['execution_count'] is None
    for cell in code_cells:
        compile(builder._source(cell), 'notebook-cell', 'exec')

    planner_cell = builder._source(code_cells[1])
    assert repr(PLANNER_SOURCE) in planner_cell
    eval_cell = builder._source(code_cells[2])
    assert "generate(frame_path.read_bytes(), brief, reason, [])" in eval_cell
    assert "parse_card(raw_output)" in eval_cell
    assert "'genre': item.get('genre') or _GENRES.get(item.get('game'), 'unknown')" in eval_cell
    assert "_INPUT_ROOT = Path('/kaggle/input')" in eval_cell
    assert "_INPUT_ROOT.rglob('labels.json')" in eval_cell
    assert "Expected exactly one mounted menu-frame dataset" in eval_cell
    assert "Path('/kaggle/input/gga-menu-frames')" not in eval_cell

    metadata = json.loads((output / 'kernel-metadata.json').read_text(encoding='utf-8'))
    assert metadata['model_sources'] == [
        'google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2'
    ]
    assert metadata['dataset_sources'] == ['dilipbdilipb/gga-menu-frames']
    assert metadata['enable_gpu'] is True
    assert metadata['enable_internet'] is False
    assert metadata['docker_image'] == 'same-image'
    assert metadata['machine_shape'] == 'same-machine'


def test_gemma_default_matches_explicit_backend_output(tmp_path):
    planner_path = _write_inputs(tmp_path)
    default_output = tmp_path / 'default'
    explicit_output = tmp_path / 'explicit'
    builder.build(tmp_path, default_output, planner_path)
    builder.build(tmp_path, explicit_output, planner_path, backend='gemma')
    for filename in ('grounding-eval.ipynb', 'kernel-metadata.json'):
        assert (default_output / filename).read_bytes() == (
            explicit_output / filename
        ).read_bytes()


def test_gemma_builder_keeps_its_original_planner_requirements(tmp_path):
    planner_path = _write_inputs(tmp_path)
    planner_path.write_text(
        PLANNER_SOURCE.partition('def parse_point_action')[0],
        encoding='utf-8',
    )
    builder.build(tmp_path, tmp_path / 'gemma-output', planner_path)


def test_osatlas_build_reuses_verified_setup_sources_and_compiles_cells(tmp_path):
    planner_path = _write_inputs(tmp_path)
    spike_dir = tmp_path / 'kaggle' / builder.OSATLAS_KERNEL_DIR
    spike_dir.mkdir(parents=True)
    setup_source = (
        'planner_model = planner_processor = None\n'
        'if True:\n'
        '    planner_model = Qwen2VLForConditionalGeneration.from_pretrained("local")\n'
        "Path('/kaggle/working/planner_status.json').write_text('{}')\n"
    )
    spike_notebook = {
        'cells': [{
            'cell_type': 'code',
            'id': 'osatlas-setup',
            'source': setup_source.splitlines(keepends=True),
            'metadata': {},
            'outputs': [{'output_type': 'stream', 'text': 'old'}],
            'execution_count': 3,
        }],
    }
    (spike_dir / 'gga_submission.ipynb').write_text(
        json.dumps(spike_notebook), encoding='utf-8'
    )
    model_sources = [
        'nace-ai/drex-max/Transformers/v1/1',
        'dilipbdilipb/os-atlas-pro/Transformers/os-atlas-pro-7b/1',
    ]
    (spike_dir / 'kernel-metadata.json').write_text(json.dumps({
        'model_sources': model_sources,
        'dataset_sources': ['dilipbdilipb/gga-testbed'],
        'competition_sources': ['generalist-gaming-agent'],
        'enable_gpu': True,
    }), encoding='utf-8')

    output = tmp_path / 'grounding_eval_osatlas_push'
    builder.build(tmp_path, output, planner_path, backend='osatlas')
    notebook = json.loads((output / 'grounding-eval.ipynb').read_text(encoding='utf-8'))
    code_cells = [cell for cell in notebook['cells'] if cell['cell_type'] == 'code']
    for cell in code_cells:
        compile(builder._source(cell), 'notebook-cell', 'exec')
    assert builder._source(code_cells[0]) == setup_source
    assert builder._source(code_cells[1]).startswith(
        'from pathlib import Path\nimport sys\n'
    )
    eval_source = builder._source(code_cells[2])
    assert 'planner_targets(brief)[:3]' in eval_source
    assert 'target=target' in eval_source
    assert 'grounding_backend.parse(raw_output)' in eval_source
    assert "'raw_output': raw_output" in eval_source

    metadata = json.loads((output / 'kernel-metadata.json').read_text(encoding='utf-8'))
    assert metadata['model_sources'] == model_sources
    assert metadata['competition_sources'] == ['generalist-gaming-agent']
    assert metadata['dataset_sources'] == [
        'dilipbdilipb/gga-testbed', 'dilipbdilipb/gga-menu-frames'
    ]
    assert metadata['id'] == builder.OSATLAS_KERNEL_ID


def test_build_waits_for_labeled_frames(tmp_path):
    planner_path = _write_inputs(tmp_path, needs='unknown')
    try:
        builder.build(tmp_path, tmp_path / 'output', planner_path)
    except ValueError as exc:
        assert 'finish P3-A0b' in str(exc)
    else:
        raise AssertionError('build should not create a zero-example evaluation kernel')


def test_build_waits_for_b1_planner(tmp_path):
    planner_path = _write_inputs(tmp_path)
    planner_path.unlink()
    try:
        builder.build(tmp_path, tmp_path / 'output')
    except FileNotFoundError as exc:
        assert 'P3-B1' in str(exc)
    else:
        raise AssertionError('build should require the P3-B1 planner module')
