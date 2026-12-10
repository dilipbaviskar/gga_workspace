"""Build the Kaggle Gemma grounding-evaluation kernel folder.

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
DATASET_ID = 'dilipbdilipb/gga-menu-frames'
KERNEL_ID = 'dilipbdilipb/gga-grounding-eval'


def _source(cell) -> str:
    source = cell.get('source', '')
    return ''.join(source) if isinstance(source, list) else source


def _validate_planner(path: Path) -> None:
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
    if 'parse_card' not in top_level or 'GemmaBackend' not in top_level or 'RULES' not in assignments:
        raise ValueError('planner.py must define RULES, GemmaBackend, and parse_card')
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


def _planner_cell(sources: dict[str, str]) -> str:
    return f"""from pathlib import Path
import sys

_PLANNER_PACKAGE_ROOT = Path('/kaggle/working/planner_source/gga_agent')
_PLANNER_SOURCES = {sources!r}
for _relative, _source in _PLANNER_SOURCES.items():
    _target = _PLANNER_PACKAGE_ROOT / _relative
    _target.parent.mkdir(parents=True, exist_ok=True)
    _target.write_text(_source, encoding='utf-8')
sys.path.insert(0, str(_PLANNER_PACKAGE_ROOT.parent))

from gga_agent.planner import GemmaBackend, RULES, parse_card

grounding_backend = GemmaBackend(model, processor, max_new_tokens=48, side=768)
"""


def _eval_cell(genres: dict[str, str]) -> str:
    return f"""from pathlib import Path
import json
import time

INPUT = Path('/kaggle/input/gga-menu-frames')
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


def build(root: Path = ROOT, output: Path = DEFAULT_OUTPUT,
          planner_path: Path | None = None) -> Path:
    starter_path = root / 'kaggle' / 'llm_starter' / STARTER.name
    metadata_path = root / 'kaggle' / 'replay_gemma_push' / REPLAY_METADATA.name
    planner_path = planner_path or root / 'src' / 'gga_agent' / 'planner.py'
    labels_path = root / 'experiments' / 'menu_frames' / 'labels.json'
    for required in (starter_path, metadata_path, labels_path):
        if not required.is_file():
            raise FileNotFoundError(f'required P3-A0c input is missing: {required}')
    _validate_planner(planner_path)

    labels = json.loads(labels_path.read_text(encoding='utf-8'))
    if not any(
        isinstance(entry, dict) and entry.get('needs') in {'click', 'key', 'none'}
        for entry in labels.values()
    ):
        raise ValueError(
            f'No labeled frames in {labels_path}; finish P3-A0b before building the kernel'
        )

    starter = json.loads(starter_path.read_text(encoding='utf-8'))
    replay_metadata = json.loads(metadata_path.read_text(encoding='utf-8'))
    cells = [
        _cell('grounding-intro', 'markdown',
              '# GGA menu grounding evaluation\\n\\n'
              'Runs the P3-B1 planner prompt and parser unchanged on labeled frames.'),
        _setup_cell(starter),
        _cell('planner-source', 'code', _planner_cell(_package_sources(planner_path))),
        _cell('grounding-eval', 'code', _eval_cell(_genre_map(root))),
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

    metadata = dict(replay_metadata)
    metadata.update({
        'id': KERNEL_ID,
        'title': 'GGA Grounding Eval',
        'code_file': 'grounding-eval.ipynb',
        'is_private': True,
        'enable_gpu': True,
        'enable_internet': False,
        'dataset_sources': [DATASET_ID],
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
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--planner', type=Path, default=PLANNER,
                        help='P3-B1 planner.py path (defaults to src/gga_agent/planner.py)')
    args = parser.parse_args(argv)
    output = build(ROOT, args.output, args.planner)
    print(f'Prepared {output}')
    print('Commands to run when ready:')
    print(f'  kaggle datasets create -p "{ROOT / "kaggle" / "menu_frames_dataset"}" --dir-mode zip')
    print(f'  kaggle kernels push -p "{output}"')
    print(f'  kaggle kernels status {KERNEL_ID}')
    print(f'  kaggle kernels output {KERNEL_ID} -p "{ROOT / "kout_grounding"}"')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
