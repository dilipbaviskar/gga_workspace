"""Build a Kaggle Gemma or OS-Atlas grounding-evaluation kernel folder.

The build requires the P3-B1 planner module and at least one non-unknown
P3-A0b label. The planner source is embedded byte-for-byte as Python source;
the kernel does not reimplement RULES, GemmaBackend, or parse_card.
"""
import argparse
import ast
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / 'kaggle' / 'llm_starter' / \
    'gga-starter-gemma-4-31b-on-transformers.ipynb'
REPLAY_METADATA = ROOT / 'kaggle' / 'replay_gemma_push' / 'kernel-metadata.json'
PLANNER = ROOT / 'src' / 'gga_agent' / 'planner.py'
LABELS = ROOT / 'experiments' / 'menu_frames' / 'labels.json'
DEFAULT_OUTPUT = ROOT / 'kaggle' / 'grounding_eval_push'
OSATLAS_OUTPUT = ROOT / 'kaggle' / 'grounding_eval_osatlas_push'
DATASET_ID = 'dilipbdilipb/gga-menu-frames'
KERNEL_ID = 'dilipbdilipb/gga-grounding-eval'
OSATLAS_KERNEL_DIR = 'p3-spike-os-atlas-drex_push'
OSATLAS_KERNEL_ID = 'dilipbdilipb/gga-grounding-eval-osatlas'


def _source(cell) -> str:
    source = cell.get('source', '')
    return ''.join(source) if isinstance(source, list) else source


def _validate_planner(path: Path, backend: str = 'gemma') -> None:
    if not path.is_file():
        raise FileNotFoundError(
            f'{path} is missing; P3-A0c requires the P3-B1 planner module'
        )
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    top_level = {node.name: node for node in tree.body if isinstance(
        node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    )}
    assignments = {
        target.id for node in tree.body if isinstance(node, (ast.Assign, ast.AnnAssign))
        for target in (
            node.targets if isinstance(node, ast.Assign) else [node.target]
        ) if isinstance(target, ast.Name)
    }
    required = {'parse_card', 'GemmaBackend'}
    if backend == 'osatlas':
        required.update({
            'parse_point_action', 'planner_targets', 'OSAtlasBackend',
        })
    if not required <= set(top_level) or 'RULES' not in assignments:
        raise ValueError(
            f'planner.py must define RULES and {", ".join(sorted(required))}'
        )
    backend = top_level['GemmaBackend']
    generate = next(
        (node for node in backend.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
         and node.name == 'generate'),
        None,
    )
    if generate is None:
        raise ValueError('GemmaBackend must define generate(jpeg, brief, reason, recent)')
    params = {arg.arg for arg in generate.args.args}
    if not {'self', 'jpeg', 'brief', 'reason', 'recent'} <= params:
        raise ValueError('GemmaBackend.generate must accept jpeg, brief, reason, and recent')


def _setup_cell(starter: dict) -> dict:
    matches = [
        cell for cell in starter.get('cells', [])
        if cell.get('cell_type') == 'code'
        and "config.quantization_config['dequantize'] = True" in _source(cell)
        and 'remove_dispatch(model)' in _source(cell)
    ]
    if len(matches) != 1:
        raise ValueError(f'expected exactly one Gemma setup cell; found {len(matches)}')
    setup = copy.deepcopy(matches[0])
    setup['outputs'] = []
    setup['execution_count'] = None
    return setup


def _osatlas_setup(root: Path) -> tuple[dict, dict]:
    kernel_dir = root / 'kaggle' / OSATLAS_KERNEL_DIR
    notebook_path = kernel_dir / 'gga_submission.ipynb'
    metadata_path = kernel_dir / 'kernel-metadata.json'
    for path in (notebook_path, metadata_path):
        if not path.is_file():
            raise FileNotFoundError(
                f'OS-Atlas evaluation requires the verified spike artifact: {path}'
            )

    notebook = json.loads(notebook_path.read_text(encoding='utf-8'))
    setup_cells = [
        cell for cell in notebook.get('cells', [])
        if cell.get('cell_type') == 'code'
        and 'Qwen2VLForConditionalGeneration.from_pretrained(' in _source(cell)
        and 'planner_status.json' in _source(cell)
    ]
    if len(setup_cells) != 1:
        raise ValueError(
            f'expected exactly one OS-Atlas setup cell in {notebook_path}; '
            f'found {len(setup_cells)}'
        )
    setup = copy.deepcopy(setup_cells[0])
    setup['outputs'] = []
    setup['execution_count'] = None
    metadata = json.loads(metadata_path.read_text(encoding='utf-8'))
    model_sources = metadata.get('model_sources')
    if not isinstance(model_sources, list) or not model_sources:
        raise ValueError(f'OS-Atlas spike metadata has no model_sources: {metadata_path}')
    return setup, metadata


def _package_sources(planner_path: Path) -> dict[str, str]:
    package_root = planner_path.parent
    sources = {}
    for path in sorted(package_root.rglob('*.py')):
        relative = path.relative_to(package_root).as_posix()
        if '__pycache__' not in path.parts:
            sources[relative] = path.read_text(encoding='utf-8')
    return sources


def _genre_map(root: Path) -> dict[str, str]:
    genres = {}
    for path in (root / 'dataset' / 'games.json', root / 'testbed' / 'games.json'):
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding='utf-8'))
        games = data.get('games', {})
        items = games.items() if isinstance(games, dict) else (
            (game.get('id') or game.get('name'), game) for game in games
        )
        for game_id, game in items:
            if game_id and isinstance(game, dict) and game.get('genre'):
                genres[game_id] = game['genre']
    return genres


def _cell(cell_id: str, cell_type: str, source: str) -> dict:
    cell = {
        'cell_type': cell_type,
        'id': cell_id,
        'metadata': {},
        'source': source.splitlines(keepends=True),
    }
    if cell_type == 'code':
        cell.update({'outputs': [], 'execution_count': None})
    return cell


def _planner_cell(sources: dict[str, str], backend: str = 'gemma') -> str:
    if backend == 'osatlas':
        imports = 'from gga_agent.planner import OSAtlasBackend, planner_targets'
        init = (
            'grounding_backend = OSAtlasBackend(\n'
            '    planner_model, planner_processor, max_new_tokens=48\n'
            ')'
        )
    else:
        imports = 'from gga_agent.planner import GemmaBackend, RULES, parse_card'
        init = 'grounding_backend = GemmaBackend(model, processor, max_new_tokens=48, side=768)'
    template = """from pathlib import Path
import sys

_PLANNER_PACKAGE_ROOT = Path('/kaggle/working/planner_source/gga_agent')
_PLANNER_SOURCES = __PLANNER_SOURCES__
for _relative, _source in _PLANNER_SOURCES.items():
    _target = _PLANNER_PACKAGE_ROOT / _relative
    _target.parent.mkdir(parents=True, exist_ok=True)
    _target.write_text(_source, encoding='utf-8')
sys.path.insert(0, str(_PLANNER_PACKAGE_ROOT.parent))

__PLANNER_IMPORTS__

__PLANNER_INIT__
"""
    return template.replace('__PLANNER_SOURCES__', repr(sources)).replace(
        '__PLANNER_IMPORTS__', imports
    ).replace('__PLANNER_INIT__', init)


def _eval_cell(genres: dict[str, str]) -> str:
    return f"""from pathlib import Path
import json
import time

_INPUT_ROOT = Path('/kaggle/input')
_DATASET_DIRS = sorted({{
    path.parent for path in _INPUT_ROOT.rglob('labels.json')
    if (path.parent / 'manifest.json').is_file()
}})
if len(_DATASET_DIRS) != 1:
    raise FileNotFoundError(
        f"Expected exactly one mounted menu-frame dataset with labels.json and manifest.json "
        f"under {{_INPUT_ROOT}}; found: {{_DATASET_DIRS}}")
INPUT = _DATASET_DIRS[0]
labels = json.loads((INPUT / 'labels.json').read_text(encoding='utf-8'))
manifest_data = json.loads((INPUT / 'manifest.json').read_text(encoding='utf-8'))
manifest = manifest_data if isinstance(manifest_data, list) else manifest_data.get('frames', [])
_GENRES = {genres!r}
results = []

for item in manifest:
    filename = item['file']
    label = labels.get(filename)
    if label is None:
        raise ValueError(f'No label for manifest frame {{filename}}')
    needs = label.get('needs')
    if needs == 'unknown':
        continue
    if needs not in {{'click', 'key', 'none'}}:
        raise ValueError(f'Unsupported needs value for {{filename}}: {{needs!r}}')

    frame_path = INPUT / filename
    if not frame_path.is_file():
        raise FileNotFoundError(frame_path)
    reason = item.get('reason')
    if reason not in {{'start', 'stuck'}}:
        reason = 'start' if item.get('kind') == 'menu' else 'stuck'
    brief = item.get('brief') or ''
    started = time.perf_counter()
    raw_output = grounding_backend.generate(frame_path.read_bytes(), brief, reason, [])
    latency_s = time.perf_counter() - started
    parsed_card = parse_card(raw_output)
    results.append({{
        'file': filename,
        'game': item.get('game', ''),
        'genre': item.get('genre') or _GENRES.get(item.get('game'), 'unknown'),
        'needs': needs,
        'reason': reason,
        'raw_output': raw_output,
        'parsed_card': parsed_card,
        'latency_s': latency_s,
        'parse_ok': parsed_card is not None,
    }})

output_path = Path('/kaggle/working/grounding_results.json')
output_path.write_text(
    json.dumps({{'model_name': 'Gemma 4 31B', 'results': results}}, indent=2),
    encoding='utf-8',
)
print(f'Wrote {{len(results)}} frame result(s) to {{output_path}}', flush=True)
"""


def _osatlas_eval_cell(genres: dict[str, str]) -> str:
    template = """from pathlib import Path
import json
import time

_INPUT_ROOT = Path('/kaggle/input')
_DATASET_DIRS = sorted({
    path.parent for path in _INPUT_ROOT.rglob('labels.json')
    if (path.parent / 'manifest.json').is_file()
})
if len(_DATASET_DIRS) != 1:
    raise FileNotFoundError(
        f"Expected exactly one mounted menu-frame dataset with labels.json and manifest.json "
        f"under {_INPUT_ROOT}; found: {_DATASET_DIRS}")
INPUT = _DATASET_DIRS[0]
labels = json.loads((INPUT / 'labels.json').read_text(encoding='utf-8'))
manifest_data = json.loads((INPUT / 'manifest.json').read_text(encoding='utf-8'))
manifest = manifest_data if isinstance(manifest_data, list) else manifest_data.get('frames', [])
_GENRES = __GENRES__
results = []

for item in manifest:
    filename = item['file']
    label = labels.get(filename)
    if label is None:
        raise ValueError(f'No label for manifest frame {filename}')
    needs = label.get('needs')
    if needs == 'unknown':
        continue
    if needs not in {'click', 'key', 'none'}:
        raise ValueError(f'Unsupported needs value for {filename}: {needs!r}')

    frame_path = INPUT / filename
    if not frame_path.is_file():
        raise FileNotFoundError(frame_path)
    reason = item.get('reason')
    if reason not in {'start', 'stuck'}:
        reason = 'start' if item.get('kind') == 'menu' else 'stuck'
    brief = item.get('brief') or ''
    targets = planner_targets(brief)[:3] if needs == 'click' else [None]
    if not targets:
        results.append({
            'file': filename,
            'game': item.get('game', ''),
            'genre': item.get('genre') or _GENRES.get(item.get('game'), 'unknown'),
            'needs': needs,
            'reason': reason,
            'target': None,
            'backend': 'osatlas',
            'raw_output': None,
            'parsed_card': None,
            'latency_s': None,
            'parse_ok': False,
        })
        continue

    for target in targets:
        started = time.perf_counter()
        raw_output = grounding_backend.generate(
            frame_path.read_bytes(), brief, reason, [], target=target
        )
        latency_s = time.perf_counter() - started
        parsed_card = grounding_backend.parse(raw_output)
        results.append({
            'file': filename,
            'game': item.get('game', ''),
            'genre': item.get('genre') or _GENRES.get(item.get('game'), 'unknown'),
            'needs': needs,
            'reason': reason,
            'target': target,
            'backend': 'osatlas',
            'raw_output': raw_output,
            'parsed_card': parsed_card,
            'latency_s': latency_s,
            'parse_ok': parsed_card is not None,
        })

output_path = Path('/kaggle/working/grounding_results.json')
output_path.write_text(
    json.dumps({
        'model_name': 'OS-Atlas-Pro-7B',
        'backend': 'osatlas',
        'results': results,
    }, indent=2),
    encoding='utf-8',
)
print(f'Wrote {len(results)} frame result(s) to {output_path}', flush=True)
"""
    return template.replace('__GENRES__', repr(genres))


def build(root: Path = ROOT, output: Path = DEFAULT_OUTPUT,
          planner_path: Path | None = None, backend: str = 'gemma') -> Path:
    if backend not in {'gemma', 'osatlas'}:
        raise ValueError(f'Unsupported grounding backend: {backend!r}')
    starter_path = root / 'kaggle' / 'llm_starter' / STARTER.name
    metadata_path = root / 'kaggle' / 'replay_gemma_push' / REPLAY_METADATA.name
    planner_path = planner_path or root / 'src' / 'gga_agent' / 'planner.py'
    labels_path = root / 'experiments' / 'menu_frames' / 'labels.json'
    for required in (labels_path,):
        if not required.is_file():
            raise FileNotFoundError(f'required P3-A0c input is missing: {required}')
    _validate_planner(planner_path, backend)

    if backend == 'osatlas':
        setup, source_metadata = _osatlas_setup(root)
        metadata = dict(source_metadata)
        kernel_id = OSATLAS_KERNEL_ID
        title = 'GGA Grounding Eval OSAtlas'
        eval_cell = _osatlas_eval_cell(_genre_map(root))
    else:
        for required in (starter_path, metadata_path):
            if not required.is_file():
                raise FileNotFoundError(f'required P3-A0c input is missing: {required}')
        starter = json.loads(starter_path.read_text(encoding='utf-8'))
        replay_metadata = json.loads(metadata_path.read_text(encoding='utf-8'))
        setup = _setup_cell(starter)
        metadata = dict(replay_metadata)
        kernel_id = KERNEL_ID
        title = 'GGA Grounding Eval'
        eval_cell = _eval_cell(_genre_map(root))

    labels = json.loads(labels_path.read_text(encoding='utf-8'))
    if not any(
        isinstance(entry, dict) and entry.get('needs') in {'click', 'key', 'none'}
        for entry in labels.values()
    ):
        raise ValueError(
            f'No labeled frames in {labels_path}; finish P3-A0b before building the kernel'
        )

    starter = (
        json.loads(starter_path.read_text(encoding='utf-8'))
        if starter_path.is_file() else {}
    )
    cells = [
        _cell('grounding-intro', 'markdown',
              '# GGA menu grounding evaluation\\n\\n'
              f'Runs the P3-B1 planner with the {backend} backend on labeled frames.'),
        setup,
        _cell('planner-source', 'code',
              _planner_cell(_package_sources(planner_path), backend)),
        _cell('grounding-eval', 'code', eval_cell),
    ]
    notebook = {
        'cells': cells,
        'metadata': {
            'kernelspec': starter.get('metadata', {}).get('kernelspec', {
                'display_name': 'Python 3', 'language': 'python', 'name': 'python3'
            }),
            'language_info': starter.get('metadata', {}).get('language_info', {}),
        },
        'nbformat': starter.get('nbformat', 4),
        'nbformat_minor': starter.get('nbformat_minor', 5),
    }

    metadata.update({
        'id': kernel_id,
        'title': title,
        'code_file': 'grounding-eval.ipynb',
        'is_private': True,
        'enable_gpu': True,
        'enable_internet': False,
        'dataset_sources': list(dict.fromkeys([
            *metadata.get('dataset_sources', []), DATASET_ID,
        ])),
    })
    output.mkdir(parents=True, exist_ok=True)
    (output / 'grounding-eval.ipynb').write_text(
        json.dumps(notebook, ensure_ascii=False, indent=1) + '\n', encoding='utf-8'
    )
    (output / 'kernel-metadata.json').write_text(
        json.dumps(metadata, indent=2) + '\n', encoding='utf-8'
    )
    return output


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', choices=('gemma', 'osatlas'), default='gemma')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--planner', type=Path, default=PLANNER,
                        help='P3-B1 planner.py path (defaults to src/gga_agent/planner.py)')
    args = parser.parse_args(argv)
    output = args.output or (
        DEFAULT_OUTPUT if args.backend == 'gemma' else OSATLAS_OUTPUT
    )
    output = build(ROOT, output, args.planner, args.backend)
    kernel_id = KERNEL_ID if args.backend == 'gemma' else OSATLAS_KERNEL_ID
    result_dir = 'kout_grounding' if args.backend == 'gemma' else 'kout_grounding_osatlas'
    print(f'Prepared {output}')
    print('Commands to run when ready:')
    print(f'  python scripts/package_menu_frames.py --output "{ROOT / "kaggle" / "menu_frames_dataset"}"')
    print(f'  kaggle datasets create -p "{ROOT / "kaggle" / "menu_frames_dataset"}" --dir-mode zip')
    print(f'  python kaggle/build_grounding_eval.py --backend {args.backend}')
    print(f'  kaggle kernels push -p "{output}"')
    print(f'  kaggle kernels status {kernel_id}')
    print(f'  kaggle kernels output {kernel_id} -p "{ROOT / result_dir}"')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
