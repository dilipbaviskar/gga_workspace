"""Metadata and folder preparation tests for P3 notebook kernels."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import make_kernel_dir as helper


def test_prepare_sets_kernel_identity_and_required_model_sources(tmp_path):
    root = tmp_path
    metadata_dir = root / 'kaggle' / 'tb-drex-base_push'
    metadata_dir.mkdir(parents=True)
    baseline = {
        'id': 'dilipbdilipb/tb-drex-base',
        'title': 'base',
        'code_file': 'old.ipynb',
        'dataset_sources': ['dilipbdilipb/gga-testbed'],
        'competition_sources': [helper.COMPETITION],
        'model_sources': [helper.DREX_MODEL],
        'enable_gpu': True,
        'enable_internet': False,
        'docker_image': 'base-image',
        'machine_shape': 'NvidiaRtxPro6000',
    }
    (metadata_dir / 'kernel-metadata.json').write_text(json.dumps(baseline), encoding='utf-8')
    notebook = root / 'generated.ipynb'
    notebook.write_text('notebook bytes', encoding='utf-8')

    output = helper.prepare(
        'p3-spike-s1', 'dilipbdilipb/p3-spike-s1', 'P3 Spike S1',
        notebook=notebook, planner=True, root=root,
        extra_model_sources=[
            'dilipbdilipb/os-atlas-pro/Transformers/os-atlas-pro-7b/1'
        ],
    )
    metadata = json.loads((output / 'kernel-metadata.json').read_text(encoding='utf-8'))
    assert (output / 'gga_submission.ipynb').read_bytes() == notebook.read_bytes()
    assert metadata['id'] == 'dilipbdilipb/p3-spike-s1'
    assert metadata['title'] == 'P3 Spike S1'
    assert metadata['code_file'] == 'gga_submission.ipynb'
    assert metadata['competition_sources'] == [helper.COMPETITION]
    assert metadata['model_sources'] == [
        helper.DREX_MODEL,
        helper.GEMMA_MODEL,
        'dilipbdilipb/os-atlas-pro/Transformers/os-atlas-pro-7b/1',
    ]
    assert metadata['dataset_sources'] == ['dilipbdilipb/gga-testbed']
    assert metadata['enable_gpu'] is True
    assert metadata['enable_internet'] is False
    assert metadata['docker_image'] == 'base-image'


def test_prepare_without_planner_keeps_drex_only(tmp_path):
    metadata_dir = tmp_path / 'kaggle' / 'tb-drex-base_push'
    metadata_dir.mkdir(parents=True)
    (metadata_dir / 'kernel-metadata.json').write_text(json.dumps({
        'model_sources': [helper.DREX_MODEL],
        'competition_sources': [helper.COMPETITION],
    }), encoding='utf-8')
    notebook = tmp_path / 'generated.ipynb'
    notebook.write_text('notebook', encoding='utf-8')

    output = helper.prepare(
        'p3-spike-base-test', 'owner/p3-spike-base-test', 'Base test',
        notebook=notebook, root=tmp_path,
    )
    metadata = json.loads((output / 'kernel-metadata.json').read_text(encoding='utf-8'))
    assert metadata['model_sources'] == [helper.DREX_MODEL]
