"""Prepare a Kaggle kernel folder from the latest generated notebook."""
import argparse
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KAGGLE = ROOT / 'kaggle'
DEFAULT_NOTEBOOK = KAGGLE / 'out' / 'gga_submission.ipynb'
DREX_MODEL = 'nace-ai/drex-max/Transformers/v1/1'
GEMMA_MODEL = 'google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2'
COMPETITION = 'generalist-gaming-agent'


def prepare(name: str, kernel_id: str, title: str, notebook: Path = DEFAULT_NOTEBOOK,
            planner: bool = False, root: Path = ROOT,
            extra_model_sources: list[str] | None = None) -> Path:
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]*', name):
        raise ValueError(f'kernel folder name must be lowercase letters, digits, or hyphens: {name!r}')
    if not re.fullmatch(r'[^/\\\s]+/[^/\\\s]+', kernel_id):
        raise ValueError(f'kernel id must have owner/name form: {kernel_id!r}')
    notebook = Path(notebook)
    if not notebook.is_file():
        raise FileNotFoundError(f'generated notebook not found: {notebook}')

    kaggle_root = root / 'kaggle'
    metadata_path = kaggle_root / 'tb-drex-base_push' / 'kernel-metadata.json'
    if not metadata_path.is_file():
        raise FileNotFoundError(f'baseline kernel metadata not found: {metadata_path}')
    metadata = json.loads(metadata_path.read_text(encoding='utf-8'))
    sources = metadata.get('model_sources')
    competitions = metadata.get('competition_sources')
    if not isinstance(sources, list) or DREX_MODEL not in sources:
        raise ValueError(f'baseline metadata must include the Drex model source: {metadata_path}')
    if not isinstance(competitions, list) or COMPETITION not in competitions:
        raise ValueError(f'baseline metadata must include the {COMPETITION!r} competition')

    if planner and GEMMA_MODEL not in sources:
        sources.append(GEMMA_MODEL)
    for model_source in extra_model_sources or []:
        if model_source not in sources:
            sources.append(model_source)
    metadata.update({
        'id': kernel_id,
        'title': title,
        'code_file': 'gga_submission.ipynb',
        'is_private': True,
        'enable_gpu': True,
        'enable_internet': False,
    })

    output = kaggle_root / f'{name}_push'
    output.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(notebook, output / 'gga_submission.ipynb')
    (output / 'kernel-metadata.json').write_text(
        json.dumps(metadata, indent=2) + '\n', encoding='utf-8'
    )
    return output


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', help='folder slug, e.g. p3-spike-s1')
    parser.add_argument('id', help='Kaggle kernel id, e.g. dilipbdilipb/p3-spike-s1')
    parser.add_argument('title')
    parser.add_argument('--planner', action='store_true',
                        help='attach the Gemma model source alongside Drex')
    parser.add_argument('--model-source', action='append', default=[], metavar='SOURCE',
                        help='additional Kaggle model source to attach (repeatable)')
    parser.add_argument('--notebook', type=Path, default=DEFAULT_NOTEBOOK,
                        help=f'generated notebook to copy (default: {DEFAULT_NOTEBOOK})')
    args = parser.parse_args(argv)
    output = prepare(
        args.name, args.id, args.title, args.notebook, args.planner,
        extra_model_sources=args.model_source,
    )
    print(f'Prepared {output}')
    print(f'Operator command (not run): kaggle kernels push -p "{output}"')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
