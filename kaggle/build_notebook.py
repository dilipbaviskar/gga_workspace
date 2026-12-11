"""Build kaggle/out/gga_submission.ipynb from the starter's setup cell + this workspace's package.

    python kaggle/build_notebook.py [--demo-seconds 0] [--reply-seconds 0] [--game off_line] [--env KEY=VALUE ...]

Notebook layout (run top to bottom on Kaggle, accelerator RTX Pro 6000, Internet off, inputs: the competition
data + nace-ai/drex-max):
  1. setup      - verbatim from the Drex Max starter (Chromium + Xvfb + loads `model`)
  2. package    - writes src/gga_agent/*.py to /kaggle/working/gga_pkg and /kaggle/working/agent.py
  3. (optional) - short live demo game; leave off for submission, it counts toward the 15-minute startup
  4. serve      - starts the inference server (unconditionally, as the competition requires)
"""
import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / 'src' / 'gga_agent'
STARTER = HERE / 'starter' / 'gga-starter-drex-max-decision-model.ipynb'

ap = argparse.ArgumentParser()
ap.add_argument('--demo-seconds', type=float, default=0)
ap.add_argument('--reply-seconds', type=float, default=0.0)
ap.add_argument('--game', default='off_line', help='comma-separated game names for the demo cell')
ap.add_argument('--env', action='append', default=[], metavar='KEY=VALUE',
                help='force an env var before package import (repeatable); beats setdefault defaults')
ap.add_argument('--setup-variant', choices=['base', 'drex8bit', 'drexcompile', 'planner'], default='base',
                help='patch setup model construction (Phase 2 levers or the Phase 3 planner loader)')
ap.add_argument('--planner-dequant', type=int, choices=[0, 1], default=0,
                help='dequantize the planner weights to bf16 (planner setup variant only)')
ap.add_argument('--planner-remove-dispatch', type=int, choices=[0, 1], default=1,
                help='remove compressed-tensors dispatch after load (planner setup variant only)')
ap.add_argument('--planner-backend', choices=['gemma', 'os-atlas'], default='gemma',
                help='planner loader to use with the planner setup variant')
ap.add_argument('--extra-cell', action='append', default=[], metavar='FILE',
                help='append a Python cell after the package cell (repeatable)')
ap.add_argument('--output', type=Path, default=HERE / 'out' / 'gga_submission.ipynb',
                help='notebook output path (default: kaggle/out/gga_submission.ipynb)')
ap.add_argument('--harness-input', default=None, metavar='DATASET_SLUG',
                help='point the harness root at /kaggle/input/<slug> instead of rglob discovery '
                     '(testbed kernels: the gga-testbed dataset ships its own gga/ + assets/ + games.json)')
ap.add_argument('--demo-video', action='store_true',
                help='demo cell records webm per game into /kaggle/working/replay_<game>/ and prints scores')
ap.add_argument('--no-serve', action='store_true',
                help='omit the inference-server cell (replay/test kernels only)')
a = ap.parse_args()

env_pairs = []
for kv in a.env:
    key, _, val = kv.partition('=')
    if not key or not _:
        ap.error(f'--env expects KEY=VALUE, got {kv!r}')
    env_pairs.append((key, val))

nb_in = json.loads(STARTER.read_text())
setup = ''.join(nb_in['cells'][1]['source'])

_MODEL_LINE = '        model = DecisionModel(weights)\n'
_VARIANTS = {
    'base': _MODEL_LINE,
    # L2: 8-bit backbone via bitsandbytes. The Kaggle image lacks bnb>=0.46.1 and internet is off,
    # so install the hash-verified wheel from the attached gga-bnb-wheel dataset before loading.
    # Fail-soft: on any exception fall back to the bf16 load and record the error in 8bit_status.txt
    # (kernel stdout is not downloadable, but files in /kaggle/working are).
    'drex8bit': "        try:\n"
                "            import hashlib\n"
                "            wheel = next(Path('/kaggle/input').glob('*/bitsandbytes-0.50.2-*.whl'), None)\n"
                "            if wheel is None:\n"
                "                raise FileNotFoundError('bitsandbytes 0.50.2 wheel not found under /kaggle/input')\n"
                "            digest = hashlib.sha256(wheel.read_bytes()).hexdigest()\n"
                "            if digest != '55348a9a4a21bfd99cf8c7b32fe67b4030ae5c2a05738e03c1747f65fa6ec283':\n"
                "                raise ValueError(f'bitsandbytes wheel sha256 mismatch: {digest}')\n"
                "            subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--upgrade',\n"
                "                            '--no-index', '--no-deps', str(wheel)], check=True)\n"
                "            import bitsandbytes as bnb\n"
                "            model = DecisionModel(weights, load_in_8bit=True)\n"
                "            Path('/kaggle/working/8bit_status.txt').write_text(f'8bit ok (bnb {bnb.__version__})')\n"
                "        except Exception as exc:\n"
                "            Path('/kaggle/working/8bit_status.txt').write_text(f'8bit failed: {exc!r}')\n"
                "            model = DecisionModel(weights)\n",
    # L3: torch.compile the backbone, dynamic shapes so per-game seq-len/option-count changes don't recompile
    'drexcompile': _MODEL_LINE + '        import torch\n'
                                '        model.backbone = torch.compile(model.backbone, dynamic=True)\n',
}
if a.setup_variant in {'drex8bit', 'drexcompile'}:
    assert setup.count(_MODEL_LINE) == 1, 'setup cell model-load line not found verbatim'
    setup = setup.replace(_MODEL_LINE, _VARIANTS[a.setup_variant])

_PLANNER_ANCHOR = '    bar.n = 97\n'


def planner_block(dequant, remove_dispatch, backend='gemma'):
    if backend == 'os-atlas':
        return '''    planner_model = planner_processor = None
    planner_status = {
        'schema_version': 1,
        'ok': False,
        'stage': 'planner_load',
        'failure_stage': None,
        'error_type': None,
        'error': None,
        'free_vram_gb': None,
        'used_vram_gb': None,
        'total_vram_gb': None,
        'setup_wall_s': None,
    }
    _p3_planner_stage = 'find_weights'
    try:
        import json as _p3_json
        import torch as _p3_torch

        _p3_candidates = []
        for _p3_index in Path('/kaggle/input').rglob('model.safetensors.index.json'):
            _p3_config_path = _p3_index.parent / 'config.json'
            if not _p3_config_path.is_file():
                continue
            _p3_config = _p3_json.loads(_p3_config_path.read_text(encoding='utf-8'))
            if (_p3_config.get('model_type') == 'qwen2_vl'
                    and 'Qwen2VLForConditionalGeneration' in _p3_config.get('architectures', [])):
                _p3_candidates.append(_p3_index.parent)
        if len(_p3_candidates) != 1:
            raise FileNotFoundError(
                f"Expected exactly one attached OS-Atlas Qwen2-VL checkpoint; found: {_p3_candidates}")
        gw = _p3_candidates[0]

        _p3_planner_stage = 'load_processor'
        from transformers import AutoProcessor, Qwen2VLForConditionalGeneration
        planner_processor = AutoProcessor.from_pretrained(gw, local_files_only=True)

        _p3_planner_stage = 'load_model'
        with contextlib.redirect_stderr(io.StringIO()):
            planner_model = Qwen2VLForConditionalGeneration.from_pretrained(
                gw, dtype=_p3_torch.bfloat16, device_map='cuda', local_files_only=True)
        planner_status['ok'] = True
        planner_status['stage'] = 'complete'
    except Exception as _p3_exc:
        planner_model = planner_processor = None
        planner_status['failure_stage'] = _p3_planner_stage
        planner_status['error_type'] = type(_p3_exc).__name__
        planner_status['error'] = str(_p3_exc)
        print(f"Planner load failed at {_p3_planner_stage}: {type(_p3_exc).__name__}: {_p3_exc}",
              flush=True)
    finally:
        planner_status['setup_wall_s'] = round(_p3_time.perf_counter() - _t_setup0, 3)
        try:
            _p3_free, _p3_total = _p3_torch.cuda.mem_get_info()
            planner_status['free_vram_gb'] = round(_p3_free / 2**30, 3)
            planner_status['total_vram_gb'] = round(_p3_total / 2**30, 3)
            planner_status['used_vram_gb'] = round((_p3_total - _p3_free) / 2**30, 3)
        except Exception as _p3_mem_exc:
            planner_status['memory_error'] = (
                f"{type(_p3_mem_exc).__name__}: {_p3_mem_exc}")
        _p3_status_path = Path('/kaggle/working/planner_status.json')
        _p3_status_path.write_text(_p3_json.dumps(planner_status, indent=2), encoding='utf-8')
        print('planner_status:', _p3_json.dumps(planner_status, sort_keys=True), flush=True)
'''
    return f'''    planner_model = planner_processor = None
    planner_status = {{
        'schema_version': 1,
        'ok': False,
        'stage': 'planner_load',
        'failure_stage': None,
        'error_type': None,
        'error': None,
        'free_vram_gb': None,
        'used_vram_gb': None,
        'total_vram_gb': None,
        'setup_wall_s': None,
    }}
    _p3_planner_stage = 'install_dependencies'
    try:
        import json as _p3_json
        import torch as _p3_torch
        subprocess.run(
            [sys.executable, '-m', 'pip', 'install', '-q', '--no-index',
             '--find-links', f'{{kit}}/wheels', 'compressed-tensors'],
            check=True,
        )

        _p3_planner_stage = 'find_weights'
        gw = next(root.rglob('gemma-4-31b-it-qat-w4a16-ct/*/model.safetensors')).parent
        _p3_fd = os.open(gw / 'model.safetensors', os.O_RDONLY)
        try:
            _p3_offsets = range(0, os.fstat(_p3_fd).st_size, PIECE)

            def _p3_read_piece(offset):
                os.pread(_p3_fd, PIECE, offset)

            _p3_planner_stage = 'pre_read_weights'
            with ThreadPoolExecutor(16) as _p3_pool:
                _p3_reads = _p3_pool.map(_p3_read_piece, _p3_offsets)
                from compressed_tensors.offload import remove_dispatch
                from transformers import AutoConfig, AutoModelForImageTextToText, AutoProcessor
                planner_processor = AutoProcessor.from_pretrained(gw)
                list(_p3_reads)
        finally:
            os.close(_p3_fd)

        _p3_planner_stage = 'load_model'
        _p3_config = AutoConfig.from_pretrained(gw)
        _p3_config.quantization_config['dequantize'] = bool({dequant})
        with contextlib.redirect_stderr(io.StringIO()):
            planner_model = AutoModelForImageTextToText.from_pretrained(
                gw, config=_p3_config, dtype=_p3_torch.bfloat16, device_map='cuda')
        if {remove_dispatch}:
            _p3_planner_stage = 'remove_dispatch'
            remove_dispatch(planner_model)
        planner_status['ok'] = True
        planner_status['stage'] = 'complete'
    except Exception as _p3_exc:
        planner_model = planner_processor = None
        planner_status['failure_stage'] = _p3_planner_stage
        planner_status['error_type'] = type(_p3_exc).__name__
        planner_status['error'] = str(_p3_exc)
        print(f"Planner load failed at {{_p3_planner_stage}}: {{type(_p3_exc).__name__}}: {{_p3_exc}}",
              flush=True)
    finally:
        planner_status['setup_wall_s'] = round(_p3_time.perf_counter() - _t_setup0, 3)
        try:
            _p3_free, _p3_total = _p3_torch.cuda.mem_get_info()
            planner_status['free_vram_gb'] = round(_p3_free / 2**30, 3)
            planner_status['total_vram_gb'] = round(_p3_total / 2**30, 3)
            planner_status['used_vram_gb'] = round((_p3_total - _p3_free) / 2**30, 3)
        except Exception as _p3_mem_exc:
            planner_status['memory_error'] = (
                f"{{type(_p3_mem_exc).__name__}}: {{_p3_mem_exc}}")
        _p3_status_path = Path('/kaggle/working/planner_status.json')
        _p3_status_path.write_text(_p3_json.dumps(planner_status, indent=2), encoding='utf-8')
        print('planner_status:', _p3_json.dumps(planner_status, sort_keys=True), flush=True)
'''

if a.setup_variant == 'planner':
    if setup.count(_PLANNER_ANCHOR) != 1:
        raise ValueError('planner setup anchor must occur exactly once')
    setup = (
        'import time as _p3_time\n'
        '_t_setup0 = _p3_time.perf_counter()\n'
        + setup.replace(_PLANNER_ANCHOR, planner_block(
            a.planner_dequant, a.planner_remove_dispatch, a.planner_backend) + _PLANNER_ANCHOR)
    )

_HARNESS_LINE = "harness = next(root.rglob('gga/protocol.py')).parents[1]"
if a.harness_input:
    assert setup.count(_HARNESS_LINE) == 1, 'setup cell harness-discovery line not found verbatim'
    setup = setup.replace(_HARNESS_LINE,
                          f"harness = Path('/kaggle/input/{a.harness_input}')")

files = {p.relative_to(SRC.parent).as_posix(): p.read_text() for p in sorted(SRC.rglob('*.py'))}
env_lines = ''.join(f"os.environ[{json.dumps(k)}] = {json.dumps(v)}\n" for k, v in env_pairs)
package_cell = f'''import os, sys
from pathlib import Path
FILES = {json.dumps(files)}
root = Path('/kaggle/working/gga_pkg')
for rel, text in FILES.items():
    f = root / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
{env_lines}os.environ.setdefault('GGA_POLICY', 'auto')
os.environ.setdefault('GGA_REPLY_SECONDS', '{a.reply_seconds}')
os.environ.setdefault('GGA_WARMUP', '1')
Path('/kaggle/working/agent.py').write_text(
    "import sys\\nsys.path.insert(0, '/kaggle/working/gga_pkg')\\nfrom gga_agent.agent import Agent\\n")
sys.path.insert(0, '/kaggle/working/gga_pkg')
import gga_agent.agent
print('package written:', sorted(FILES))
'''

games = json.dumps([g.strip() for g in a.game.split(',') if g.strip()])
if a.demo_video:
    demo_cell = f'''from gga.game import Game
from gga_agent.agent import Agent
agent = None
for name in {games}:
    game = Game(name, video_dir=f'/kaggle/working/replay_{{name}}')
    game.initialize({{'minutes': {a.demo_seconds / 60}}})
    tools = game.tools()
    if agent is None:
        agent = Agent()
    while not game.is_terminal():
        obs = game.get_observation()
        act = agent.step(obs, tools)
        game.handle_tool(act.tool, act.params)
    game.stop()
    print(f'REPLAY {{name}} score={{game.get_score()}} video={{game.video}}', flush=True)
'''
else:
    demo_cell = f'''from gga.game import Game
from gga_agent.agent import Agent
agent = None
for name in {games}:
    game = Game(name); game.initialize({{'minutes': {a.demo_seconds / 60}}})
    tools = game.tools()
    if agent is None:
        agent = Agent()
    while not game.is_terminal():
        obs = game.get_observation()
        act = agent.step(obs, tools)
        game.handle_tool(act.tool, act.params)
    game.stop()
'''

serve_cell = '''from kaggle_evaluation.gga.gga_inference_server import GGAInferenceServer
GGAInferenceServer().run()
'''


def cell(kind, text):
    base = {'cell_type': kind, 'metadata': {}, 'source': text.splitlines(keepends=True)}
    return base | ({'outputs': [], 'execution_count': None} if kind == 'code' else {})


cells = [cell('markdown', '# GGA submission: Drex Max + gga_agent package\nBuilt by kaggle/build_notebook.py. Edit the package, not this notebook.'),
         cell('code', setup), cell('code', package_cell)]
for extra_path in a.extra_cell:
    path = Path(extra_path)
    if not path.is_file():
        ap.error(f'--extra-cell file does not exist: {extra_path}')
    cells.append(cell('code', path.read_text(encoding='utf-8')))
if a.demo_seconds > 0:
    cells.append(cell('code', demo_cell))
if not a.no_serve:
    cells.append(cell('code', serve_cell))
out = a.output
out.parent.mkdir(parents=True, exist_ok=True)
nb = {'cells': cells, 'metadata': nb_in.get('metadata', {}), 'nbformat': 4, 'nbformat_minor': nb_in.get('nbformat_minor', 5)}
out.write_text(json.dumps(nb, indent=1))
print('wrote', out, f'({len(files)} package files, demo={a.demo_seconds}s)')
