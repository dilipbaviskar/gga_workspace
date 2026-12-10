# Phase 3 — Dual-System Architecture (Async VLM Planner) — v2

Window: Dec 30 – Jan 19. Builds on `phase-3-task-plan.md` after checking it against the code in
`gga_workspace_2.zip` (HEAD `ee7cf2d`). Sections 1–3 are the analysis; sections 4–8 are the working plan.

**Exit (unchanged):** reliably clears start menus, adapts to unseen games, beats System-1-only on the testbed and the
public LB.


I've written phase3-prompts.md with 18 prompts, one per task ID. I haven't run any of them, and the prompts reference facts from the v2 plan that I checked against your code but not against a run.

How to use it

Paste the shared preamble (section 0) first, then one task prompt.
Section 1 gives the run order, what each task depends on, and which gate (G1–G3) it feeds.

Order and task IDs

Order	IDs	What they cover
1–3	P3-P0, P3-P1, P3-P2	Read the pending scores and audit notebooks, restructure recovery, define the baseline kernels
4–6	P3-A0a, A0b, A0c	Capture and label menu frames, then build the grounding-eval kernel and scorer (gate G1)
7–10	P3-B1, A3, A1, A2	Planner module, packaging variant, VRAM and latency spike (gate G2), then the model-choice doc
11–14	P3-B2, C, D, E1	Agent wiring, menu memory, stuck escalation, and a local end-to-end test with a fake backend
15–18	P3-E2, E3, E4, E5	Testbed planner kernels (gate G3), metrics, submission build with a verifier, exit report

Things worth knowing before you start

B1 comes before A3 and A1. The spike imports GemmaBackend from the planner module, so the module has to exist first.
P3-P1 comes before the baseline kernels. tb-drex-rec can't be built honestly until the recovery restructure lands.
Every prompt stops before pushing or submitting. They print the exact Kaggle commands for you to run.
The agent must say "unknown" instead of inventing numbers. This is in the shared rules and repeated where results matter (P3-P0, P3-A2, P3-E5).
The first two tasks are the safest to start with. P3-P0 is read-only apart from docs. P3-P1 is the one that unblocks everything downstream.

---

## 1. Verdict on the original plan

The structure is right (spike first, thread not blocking `step()`, menu grounding, escalation chain, testbed
validation) and its main technical call is right: use `transformers`, not vLLM. It needs **eleven changes**, three of
which change what gets built first.

### The three that matter most

1. **The planner's core assumption is unproven.** The plan assumes Gemma 31B can name a menu button's coordinates.
   The only evidence in the repo points the other way: in `replay-failure-labels.md` Gemma never restarted a run on
   cavebots (title↔credits bounce for ~3 minutes). Before packaging anything, run a cheap **grounding eval on recorded
   menu frames (A0)**. If Gemma's hit rate is poor, the whole planner-for-menus idea needs a different model or a
   heuristic.
2. **The baseline to beat is not "no menu handling".** `GGA_RECOVERY=1` plus `GGA_CLICK_FLOOR` already passed the
   cavebots title screen locally (commit `1ce8614`). The sweep covers 12×8 cells at ~0.2 s per turn (no model call), so
   a full sweep is ~20 s of game time. The planner only earns its VRAM if it clears menus **faster or more reliably than
   the sweep**. Add `menu_clear_s` as a metric and a `tb-drex-rec` baseline.
3. **Phase 2 recovery is not finished, and Phase 3 builds on it.** `guard.py` still has `STATIC_TURNS = 4`,
   `RECOVERY_COOLDOWN = 20`, `RECOVERY_MAX_FIRES = 3`, no mouse-only gate, no 25 % budget. In the earlier flags-on run
   the script owned 38 % of blarglike turns. Workstream D hooks into this code, so the restructure (P1) must land first.

### The other eight

4. **Opener race.** `agent.py` plays Space, Enter, centre-click on turns 1–3 (`OPENING`). A planner call fired on turn 1
   returns after ~3–8 s, so the card must be consumed only if the screen is *still static* (consume gate), never blindly.
5. **Coordinate system.** The Gemma starter states Gemma reads images on a **0–999 grid** (`to_pixels` in the starter).
   Ask for 0–999 and divide by 999; do not ask for normalised 0–1.
6. **Planner image size.** The plan says 384–512 px. Calls are rare, so use **768 px** (the starter's size); small menu
   buttons need the resolution.
7. **Event-driven first, periodic later.** Periodic "strategy cards" every 3–5 s contend with Drex for the GPU every few
   seconds. Make menu/stuck-event mode the **default** and periodic mode the experiment, the reverse of the original.
8. **Strategy-card injection into Drex is unvalidated.** Drex's `state` is `Brief / Controls / Previous action`
   (`policies/drex.py`); it was trained on that shape. Put the injection behind its own flag
   (`GGA_PLANNER_CARD_TO_DREX`, default 0) and A/B it.
9. **Setup-cell env timing.** `build_notebook.py` sets `--env` values in the *package* cell, which runs **after** the
   setup cell. Planner load options (dequantize, remove_dispatch) must be baked into the setup cell at build time, not
   read from `os.environ` there.
10. **Compressed-tensors install.** The Drex starter installs only `playwright`
    (`pip install ... playwright`); the Gemma starter also installs `compressed-tensors` from `kit/wheels`. The planner
    block must install it too.
11. **Packed-weight runtime may be slow.** The Gemma starter sets `dequantize = True` and calls `remove_dispatch`
    ("slows every token down"). The plan's "keep it quantised" fix may therefore cost speed, not just add VRAM headroom.
    The spike must measure tokens/s on the packed path.

---

## 2. Facts verified in the code (cite these, do not re-derive)

| Fact | Where | Why it matters |
|---|---|---|
| Agent runs in **its own spawned process**; one process serves every game; load limit 900 s; decision limit 90 s | `testbed/gga/agent_worker.py` | A daemon planner thread persists across games. A crash restarts a **new Agent()**; the planner must lazy-init and tolerate that. |
| Observation: `image` (JPEG at viewport size), `frames`, `history`, `held`, `program_left_s`, `last_action`, `info` (`width`, `height`, `fps`=20, `grid_frames`=4) | `testbed/gga/protocol.py` | Decision points every 4 frames = **200 ms minimum**. Snapshot only `obs.image` bytes and `obs.info` for the thread. |
| Drex is a global: `DrexPolicy.from_main()` reads `sys.modules['__main__'].model` | `policies/drex.py` | Planner model/processor follow the same pattern (`__main__.planner_model`, `__main__.planner_processor`). |
| Setup cell line to patch: `    bar.n = 97` (once, 4-space indent, after `model = DecisionModel(weights)` closes its `with`) | `kaggle/starter/...ipynb` | Insertion anchor for the planner block. The existing `_MODEL_LINE` is inside `redirect_stderr` (8 spaces), wrong place for a second load. |
| `Telemetry.write` is a bare `fh.write(json.dumps(...))` | `telemetry.py` | Not thread-safe; add a lock before a second thread writes. |
| `frame_delta` is logged **only when** a guard flag is on (`guard_on`) | `agent.py` | The planner metrics need it; log it whenever the planner is on. |
| `MenuRecovery` emits `recovery_start`, `recovery_success`, `recovery_end`, `recovery_handback` events | `guard.py` | Hook points for escalation (D). |
| Kernel metadata lists one `model_sources` entry per kernel | `kaggle/*_push/kernel-metadata.json` | The planner kernel needs both `nace-ai/drex-max/Transformers/v1/1` and `google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2`. |
| Gemma starter reply: JSON prefix `{"tool":"` forced, `max_new_tokens=64`, `prompt_lookup_num_tokens=20`, greedy | starter cell 3 | Reuse the prefix trick for the planner (`{"mode":"`). |
| Existing tests use a stub policy and `monkeypatch` on `config` | `tests/test_agent.py` | Planner tests follow the same style with a fake backend. |

---

## 3. Dependency order and gates

```
P0 scores + P1 recovery restructure + P2 baselines  (Phase 2 carry-over; blocks D and E)
        │
A0 grounding eval ──gate G1──► A1 VRAM/latency spike ──gate G2──► A3 packaging
                                                                      │
                                    B planner module (can start after A0 passes, tests need no GPU)
                                                                      │
                                         C menu grounding ──► D escalation ──► E testbed + LB
```

| Gate | Question | Pass | If it fails |
|---|---|---|---|
| **G1** (after A0) | Does a VLM ground menu buttons? | hit rate ≥ 70 % on menu frames **and** better than recovery-only on the same frames | try the small-VLM alternative (A2); if also < 70 %, drop the VLM-for-menus idea and invest in a heuristic menu finder + Phase 4 memory |
| **G2** (after A1) | Do both models fit and run? | both resident with ≥ 8 GB free; startup < 10 min; planner call < 15 s; Drex median latency under planner load ≤ +20 % | smaller VLM → events-only with unload between games → drop VLM |
| **G3** (after E2) | Does it beat System-1-only? | menu-clear rate and `menu_clear_s` better than `tb-drex-rec`; no new LOOP?; no latency regression | keep Drex + recovery as the submission; the planner stays optional |

---

## 4. Workstreams

### P — Prerequisites from Phase 2 (do first, 2–3 days)

**P0. Read the pending scores.** Submissions 59531412 (`gga-fix-ar`) and 59531454 (`gga-fix-rec`). Confirm each notebook
has no demo cell (see check below) and record flags in `experiments/log.csv`. These tell you whether the anti-repeat
layer is worth keeping in the Phase 3 baseline.

```bash
python - <<'E'
import json, glob
for p in glob.glob('kaggle/*_push/gga_submission.ipynb'):
    nb = json.load(open(p)); src = ''.join(''.join(c['source']) for c in nb['cells'])
    print(p, 'demo cell:', 'Game(name)' in src)
E
```

**P1. Restructure `MenuRecovery`** (`src/gga_agent/guard.py`, flag-gated by `GGA_RECOVERY`). Required changes:

- script turns must not feed `StuckDetector` or the static counter (`agent._recover` calls `self.stuck.reset()`;
  also skip `menu_rec.observe` counting for turns the script owns);
- sweep stage only when `parse_controls(brief)['mouse']`; keyboard briefs get only brief keys + Enter/Space/Escape;
- budget: the script may own ≤ 25 % of decisions in any 40-turn window; then exponential cooldown 20 → 40 → 80;
- `STATIC_TURNS` becomes `GGA_STATIC_TURNS` (default 8); no trigger when the last model picks were varied movement keys;
- interleave: every 3rd script turn lets the model decide; if its pick changes the screen, abort the script;
- hand-back resets the sweep index.

Use the Phase 2.5 close-out prompt for the agent; the decision-source shares (model / script / guard / explore / skip)
from `opt_type` are the acceptance check, and the script share must stay < 25 %.

**P2. Baseline kernels** (these are the "System-1-only" comparators for G3):

| Kernel | Flags |
|---|---|
| `tb-drex-base` | 512 px, 255 options, no guards |
| `tb-drex-new` | + `GGA_ANTIREPEAT=1` (recovery off until P1 lands) |
| `tb-drex-rec` | + `GGA_ANTIREPEAT=1 GGA_RECOVERY=1 GGA_CLICK_FLOOR=24` after P1 |
| `tb-gemma` | unmodified Gemma starter path |

---

### A0 — Menu grounding eval (new, 1–2 days, no agent code)

**Goal:** measure, on real menu screens, how often each candidate model points inside the correct button, and how often
the recovery sweep would have found it. This is the cheapest high-information step in the phase.

**A0.1 Capture frames** (local, needs the competition dataset; the 3 `tb_` games and 16 testbed games need only `testbed/`):

```python
# scripts/capture_menu_frames.py  (sketch; run with scripts/_env.py setup like drive_local.py)
import sys, pathlib, json, time
sys.path.insert(0, str(pathlib.Path(__file__).parent)); import _env; _env.setup()
from gga.game import Game

OUT = pathlib.Path('experiments/menu_frames'); OUT.mkdir(parents=True, exist_ok=True)
games = sys.argv[1:] or ['asteroid_capitalist', 'blarglike', 'cavebots', 'off_line']
for name in games:
    g = Game(name); g.initialize({'minutes': 0.2}); g.tools()
    obs = g.get_observation()                              # first frame = title/menu
    (OUT / f'{name}_t0.jpg').write_bytes(obs.image)
    g.stop()
    print(name, obs.info.get('width'), obs.info.get('height'))
```

Also copy the existing `experiments/cavebots_floor/f_*.jpg` and extract menu/defeat frames from the `gga-replay-*`
videos (`ffmpeg -ss 0 -i replay.webm -frames:v 1 f.jpg`; add a post-defeat frame per game).

**A0.2 Label ground truth.** One JSON file, normalised boxes, 20–30 frames (~20 min with any image viewer):

```json
{"cavebots_t0.jpg": {"label": "PLAY", "box": [0.40, 0.34, 0.60, 0.46]},
 "tb_lanedef_t0.jpg": {"label": "PLAY", "box": [0.39, 0.55, 0.61, 0.67]}}
```

**A0.3 Run the eval on Kaggle.** One kernel that loads Gemma *the proven way* (dequantised; it fits alone in 96 GB, this
step does not test VRAM), asks for the planner JSON on each frame, and scores a hit when the point lies inside the box
(± 2 % tolerance). Also report the hit rate of the *sweep order* (how many clicks until a cell lands in the box):

```python
def hit(card, box, tol=0.02):
    x, y = card['x'], card['y']
    return box[0]-tol <= x <= box[2]+tol and box[1]-tol <= y <= box[3]+tol

def sweep_rank(box):               # clicks the recovery sweep needs; uses guard.sweep_cells()
    from gga_agent.guard import sweep_cells
    for i, (fx, fy) in enumerate(sweep_cells(), 1):
        if box[0] <= fx <= box[2] and box[1] <= fy <= box[3]:
            return i
    return None
```

Report per model: hit rate, median latency, and `sweep_rank` median (the comparison number). Run Gemma 31B first; if the
hit rate is < 70 %, also run the small-VLM alternative from A2 on the same frames.

---

### A1 — VRAM / latency spike (1–2 days)

**Spike cell** appended after setup (needs `build_notebook.py --setup-variant planner --extra-cell`, below). Measures
everything the go/no-go needs:

```python
# kaggle/p3_spike_cell.py
import json, threading, time, torch
from pathlib import Path
import __main__ as m

def vram_gb():
    free, total = torch.cuda.mem_get_info(); return round((total - free) / 2**30, 1)

res = {'vram_after_load_gb': vram_gb(), 'total_gb': round(torch.cuda.mem_get_info()[1] / 2**30, 1)}
pm, pp = getattr(m, 'planner_model', None), getattr(m, 'planner_processor', None)
res['planner_loaded'] = pm is not None
from gga_agent.planner import GemmaBackend
from PIL import Image
import io
img = io.BytesIO(); Image.new('RGB', (1600, 900), (30, 30, 30)).save(img, 'JPEG')
jpeg = img.getvalue()
brief = 'Click PLAY to start.'
if pm is not None:
    be = GemmaBackend(pm, pp, max_new_tokens=48, side=768)
    be.generate(jpeg, brief, 'start', [])                    # warm-up
    t = time.perf_counter(); out = be.generate(jpeg, brief, 'start', [])
    res['planner_call_s'] = round(time.perf_counter() - t, 2)
    res['planner_out'] = out[:120]

def drex_row():
    side = 512
    return {'state': 'Brief: x\nControls: y\nPrevious action: none',
            'question': {'type': 'choice', 'criteria': dict.fromkeys([f'click {i}% 50%' for i in range(100)] + ['wait']),
                         'instructions': 'x'},
            'images': [Image.new('RGB', (side, side))]}
def drex_lat(n=8):
    ts = []
    for _ in range(n):
        t = time.perf_counter(); m.model.predict([drex_row()]); ts.append(time.perf_counter() - t)
    return sorted(ts)[len(ts) // 2]

res['drex_alone_s'] = round(drex_lat(), 3)
if pm is not None:
    stop = threading.Event()
    def load():
        while not stop.is_set(): be.generate(jpeg, brief, 'stuck', [])
    th = threading.Thread(target=load, daemon=True); th.start(); time.sleep(1)
    res['drex_under_planner_s'] = round(drex_lat(), 3)       # contention number for G2
    stop.set(); th.join(timeout=60)
res['vram_peak_gb'] = round(torch.cuda.max_memory_allocated() / 2**30, 1)
Path('/kaggle/working/p3_spike.json').write_text(json.dumps(res, indent=1)); print(res)
```

**Variants to run (one kernel each, same cell):**

| Variant | Planner load |
|---|---|
| S1 | packed w4a16, `remove_dispatch` on |
| S2 | packed w4a16, `remove_dispatch` off |
| S3 | small VLM bf16 (A2), if G1 asked for it |

**Pass (G2):** both resident with ≥ 8 GB free, startup < 10 min, `planner_call_s` < 15, `drex_under_planner_s` ≤ 1.2 ×
`drex_alone_s`. If S1/S2 are too slow per token, the quantised-planner path is dead and S3 or events-only unload is next.

### A2 — Model choice (decision matrix)

| Option | VRAM (estimate, verify in A1) | Risk |
|---|---|---|
| Gemma 31B w4a16 kept packed | Drex 50–55 + ~19 | packed runtime may be slow (see change 11) |
| Gemma 31B dequantised bf16 | Drex 50–55 + ~62 | **does not fit** in 96 GB with Drex |
| Small VLM (≈ 7–8 B, bf16 ≈ 15–17 GB), e.g. a Qwen-VL class model | Drex + ~16 | must exist as an attachable Kaggle Model; I could not check availability or transformers support from here |
| No VLM, heuristic menu finder + sweep | Drex only | no semantic understanding; strongest fallback |

---

### A3 — Packaging changes in `kaggle/build_notebook.py`

Three small changes: a `planner` setup variant (patches the setup cell at build time), build-time planner options, and
a generic `--extra-cell`.

```python
# new arguments
ap.add_argument('--setup-variant', choices=['base', 'drex8bit', 'drexcompile', 'planner'], default='base')
ap.add_argument('--planner-dequant', type=int, default=0)          # baked into the setup cell
ap.add_argument('--planner-remove-dispatch', type=int, default=1)
ap.add_argument('--extra-cell', action='append', default=[], metavar='FILE')   # appended after the package cell

_PLANNER_ANCHOR = '    bar.n = 97\n'
def planner_block(dequant, remove_dispatch):
    return f'''    bar.set_description_str('Loading planner')
    planner_model = planner_processor = None
    try:
        import json, torch
        subprocess.run(f'pip install -q --no-index --find-links {{kit}}/wheels compressed-tensors', shell=True, check=True)
        gw = next(root.rglob('gemma-4-31b-it-qat-w4a16-ct/*/model.safetensors')).parent
        fd = os.open(gw / 'model.safetensors', os.O_RDONLY)
        offs = range(0, os.fstat(fd).st_size, PIECE)
        with ThreadPoolExecutor(16) as pool:
            list(pool.map(lambda o: os.pread(fd, PIECE, o), offs))
        os.close(fd)
        from compressed_tensors.offload import remove_dispatch
        from transformers import AutoConfig, AutoModelForImageTextToText, AutoProcessor
        planner_processor = AutoProcessor.from_pretrained(gw)
        pcfg = AutoConfig.from_pretrained(gw)
        pcfg.quantization_config['dequantize'] = bool({dequant})
        with contextlib.redirect_stderr(io.StringIO()):
            planner_model = AutoModelForImageTextToText.from_pretrained(gw, config=pcfg, dtype=torch.bfloat16, device_map='cuda')
        if {remove_dispatch}:
            remove_dispatch(planner_model)
        free, total = torch.cuda.mem_get_info()
        Path('/kaggle/working/planner_status.json').write_text(json.dumps({{'ok': True, 'used_gb': round((total - free) / 2**30, 1)}}))
    except Exception as exc:
        planner_model = planner_processor = None
        Path('/kaggle/working/planner_status.json').write_text(json.dumps({{'ok': False, 'error': repr(exc)}}))
'''
if a.setup_variant == 'planner':
    assert setup.count(_PLANNER_ANCHOR) == 1, 'setup cell anchor `bar.n = 97` not found exactly once'
    setup = setup.replace(_PLANNER_ANCHOR, planner_block(a.planner_dequant, a.planner_remove_dispatch) + _PLANNER_ANCHOR)

# after the package cell is appended:
for f in a.extra_cell:
    cells.append(cell('code', Path(f).read_text()))
```

Note the block is **fail-soft** (same pattern as `drex8bit`): on any error `planner_model` stays `None`, the agent sees no
backend and runs System-1-only. It writes `planner_status.json` because kernel stdout is not downloadable.

**Kernel metadata** for planner kernels (copy `tb-drex-base_push/kernel-metadata.json`, change `id`, `title`, and the
model list):

```json
"model_sources": ["nace-ai/drex-max/Transformers/v1/1",
                  "google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"]
```

---

### B — Planner module and agent wiring (3–4 days; tests need no GPU)

**B0. Config additions** (`src/gga_agent/config.py`, all default off):

```python
PLANNER = os.environ.get('GGA_PLANNER', '0') == '1'
PLANNER_MODE = os.environ.get('GGA_PLANNER_MODE', 'events')        # events | periodic
PLANNER_EVERY_S = _f('GGA_PLANNER_EVERY_S', 8.0)                   # periodic mode only
PLANNER_IMG = _f('GGA_PLANNER_IMG', 768.0)
PLANNER_MAXTOK = _f('GGA_PLANNER_MAXTOK', 48)
PLANNER_TTL_S = _f('GGA_PLANNER_TTL_S', 6.0)                       # card older than this is never clicked
PLANNER_MAX_CALLS = _f('GGA_PLANNER_MAX_CALLS', 40)                # per game; bounds GPU contention
PLANNER_CARD_TO_DREX = os.environ.get('GGA_PLANNER_CARD_TO_DREX', '0') == '1'
```

**B1. `src/gga_agent/planner.py`** (skeleton; keep the backend swappable so tests use a fake):

```python
"""Async VLM planner. A daemon thread; Agent.step() never joins it and never reads live obs from it."""
from __future__ import annotations
import io, json, threading, time
from dataclasses import dataclass

from . import config

MODES = ('menu', 'play', 'stuck', 'dead')

def parse_card(text: str):
    """Validated card or None. x, y arrive on Gemma's 0-999 grid and leave as 0-1 fractions."""
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[text.index('{'):])
    except (ValueError, TypeError):
        return None
    if not isinstance(obj, dict) or obj.get('mode') not in MODES:
        return None
    card = {'mode': obj['mode'], 'label': str(obj.get('label', ''))[:40], 'key': str(obj.get('key', ''))[:16]}
    try:
        if obj.get('x') is not None and obj.get('y') is not None:
            card['x'] = min(max(float(obj['x']), 0.0), 999.0) / 999.0
            card['y'] = min(max(float(obj['y']), 0.0), 999.0) / 999.0
    except (TypeError, ValueError):
        pass
    return card

RULES = ('You see one screenshot of a browser game. Say whether it is a menu, gameplay, a stuck screen or '
         'a game-over screen. If a button or prompt must be used to continue, give its label and the centre of '
         'the button on a 0-999 grid (x from the left edge, y from the top edge), or the key to press. '
         'Reply with one JSON object: {"mode":"menu|play|stuck|dead","label":"...","x":0,"y":0,"key":""}')

class GemmaBackend:
    START = '{"mode":"'
    def __init__(self, model, processor, max_new_tokens=48, side=768):
        self.model, self.processor, self.max_new_tokens, self.side = model, processor, max_new_tokens, side
    def generate(self, jpeg, brief, reason, recent):
        import torch
        from PIL import Image
        frame = Image.open(io.BytesIO(jpeg)).convert('RGB'); frame.thumbnail((self.side, self.side))
        text = (f'Brief: {brief}\nReason for asking: {reason}\nRecent actions: {", ".join(recent[-5:]) or "none"}')
        messages = [{'role': 'system', 'content': [{'type': 'text', 'text': RULES}]},
                    {'role': 'user', 'content': [{'type': 'image'}, {'type': 'text', 'text': text}]}]
        prompt = self.processor.apply_chat_template(messages, add_generation_prompt=True) + self.START
        inputs = self.processor(text=prompt, images=[frame], return_tensors='pt').to(self.model.device)
        with torch.inference_mode():
            out = self.model.generate(**inputs, max_new_tokens=self.max_new_tokens, do_sample=False,
                                      prompt_lookup_num_tokens=20)
        return self.START + self.processor.decode(out[0, inputs['input_ids'].shape[1]:], skip_special_tokens=True)

@dataclass
class Request:
    jpeg: bytes; brief: str; reason: str; recent: list; game: int; t0: float

class PlannerThread:
    BAD_TOL = 0.03                       # a click within 3 % of a failed coordinate counts as the same click

    def __init__(self, backend, tel=None, sync=False):
        self.backend, self.tel, self.sync = backend, tel, sync
        self._lock, self._ev = threading.Lock(), threading.Event()
        self._req = None; self.card = None; self.card_t = 0.0; self._consumed = True
        self.game = -1; self.calls = 0; self.bad = []; self.disabled = False
        if not sync:
            threading.Thread(target=self._run, daemon=True, name='gga-planner').start()

    def new_game(self, game):
        with self._lock:
            self.game, self.calls, self.card, self._consumed, self.bad, self._req = game, 0, None, True, [], None

    def request(self, jpeg, brief, reason, recent):
        """Cheap and non-blocking: copies bytes, coalesces by reason, returns False when over budget."""
        if self.disabled or self.calls >= config.PLANNER_MAX_CALLS:
            return False
        with self._lock:
            if self._req is not None and self._req.reason == reason:
                return False
            self._req = Request(bytes(jpeg), str(brief), reason, list(recent), self.game, time.time())
        if self.sync:
            self._work()
        else:
            self._ev.set()
        return True

    def take_click(self, now=None):
        """The card's click once, if fresh, valid and not a known-bad coordinate. Else None."""
        now = time.time() if now is None else now
        with self._lock:
            c = self.card
            if c is None or self._consumed or 'x' not in c or now - self.card_t > config.PLANNER_TTL_S:
                return None
            if any(abs(c['x'] - bx) < self.BAD_TOL and abs(c['y'] - by) < self.BAD_TOL for bx, by in self.bad):
                return None
            self._consumed = True
            return dict(c)

    def mark_bad(self, x, y):
        with self._lock:
            self.bad.append((x, y))

    def _run(self):
        while True:
            self._ev.wait(); self._ev.clear(); self._work()

    def _work(self):
        with self._lock:
            req, self._req = self._req, None
        if req is None:
            return
        t = time.time()
        try:
            card = parse_card(self.backend.generate(req.jpeg, req.brief, req.reason, req.recent))
            ok = card is not None
        except Exception as exc:                           # never raise into the agent
            card, ok = None, False
            if 'out of memory' in str(exc).lower():
                self.disabled = True                       # an OOM disables the planner for the rest of the run
        self.calls += 1
        if self.tel:
            self.tel.write(event='planner', game=req.game, reason=req.reason, ok=ok,
                           latency_s=round(time.time() - t, 3), card=card)
        with self._lock:
            if ok and req.game == self.game:               # drop answers that arrive after a game change
                self.card, self.card_t, self._consumed = card, time.time(), False
```

**B2. Thread-safe telemetry** (`telemetry.py`): add a `threading.Lock()` around `fh.write`.

**B3. Agent wiring** (`agent.py`, ~45 lines). Create the planner only when the notebook provided a backend, otherwise
run System-1-only:

```python
# __init__
self.planner = None
if config.PLANNER:
    import sys
    from .planner import GemmaBackend, PlannerThread
    m = sys.modules.get('__main__')
    pm, pp = getattr(m, 'planner_model', None), getattr(m, 'planner_processor', None)
    if pm is not None and pp is not None:
        self.planner = PlannerThread(GemmaBackend(pm, pp, config.PLANNER_MAXTOK, int(config.PLANNER_IMG)), self.tel)
    self.tel.write(event='planner_init', ok=self.planner is not None)

# _new_game
if self.planner is not None:
    self.planner.new_game(self.tracker.game_index)
    self.planner.request(obs.image, text, 'start', [])       # runs in parallel with the opener

# _step, right after is_stuck is computed
planner_on = self.planner is not None
if planner_on and (delta is None):                           # frame_delta is needed for the consume gate
    cur = frame_thumb(obs.image); delta = frame_delta(self._prev_thumb, cur); self._prev_thumb = cur
if planner_on:
    rising = is_stuck and not self._was_stuck
    self._was_stuck = bool(is_stuck)
    if rising:
        self.planner.request(obs.image, self._brief_text, 'stuck', self._recent)
    elif config.PLANNER_MODE == 'periodic' and obs.elapsed_s - self._last_plan_s >= config.PLANNER_EVERY_S:
        self._last_plan_s = obs.elapsed_s
        self.planner.request(obs.image, self._brief_text, 'periodic', self._recent)

# _step, in the action-selection chain AFTER the opener branch and BEFORE the recovery branch
elif planner_on and (card := self._planner_click(obs, delta)) is not None:
    action, label, opt_kind = card
```

```python
def _planner_click(self, obs, delta):
    """Consume gate: only act on a card while the screen is static, and verify its effect next turn."""
    if self._pending_click is not None:                       # judge the previous planner click
        x, y = self._pending_click; self._pending_click = None
        if delta is not None and delta < config.STUCK_THRESHOLD * 2:
            self.planner.mark_bad(x, y)                       # nothing changed: never repeat this coordinate
    if delta is None or delta >= config.STUCK_THRESHOLD * 2:
        return None                                           # screen is changing: leave it to System 1
    c = self.planner.take_click()
    if c is None:
        return None
    w, h = obs.info.get('width', 1600), obs.info.get('height', 1000)
    self._pending_click = (c['x'], c['y'])
    return (Action('click', {'x': round(c['x'] * (w - 1)), 'y': round(c['y'] * (h - 1))}),
            f"planner click {c['x']:.0%} {c['y']:.0%} {c['label']}".strip(), 'planner')
```

Also: if the card has `key` and no coordinates, return `Action('press_key', ...)` the same way. Reset `_was_stuck`,
`_pending_click`, `_last_plan_s`, `_recent` (last 5 choice labels) in `_new_game`. Log `frame_delta` whenever
`planner_on` (not only `guard_on`) and add `planner_age_s` to the decision record.

**B4. Optional card-to-Drex** (`GGA_PLANNER_CARD_TO_DREX=1` only): in `DrexPolicy.choose`, append
`f"\nStrategy: {ctx['strategy']}"` to `state` when `ctx.get('strategy')` is set; the agent fills it from the latest
fresh card (`mode`, `label`). Default off; evaluate in E.

**B5. Thread-safety rules.** All shared state through `self._lock` or immutable snapshots; the thread never touches `obs`;
no `gc` / `empty_cache` outside `new_game`; add a `planner_gpu_lock` (a `threading.Lock` around `backend.generate`
shared with nothing else) only if A1 shows contention corrupting output (it should not, only slowing).

---

### C — Menu and UI grounding (2–3 days)

- Planner prompt is the `RULES` above: mode + label + point on the 0–999 grid + optional key.
- **Consume gate** (implemented in `_planner_click`): act only while the screen is static (`delta < 2 × STUCK_THRESHOLD`).
- **One-shot + verification:** a coordinate is clicked once; if the next frame has not changed, it goes into `bad`
  (3 % tolerance) and `MenuRecovery` takes over.
- **Dedupe by screen:** keep a per-game dict `{phash: coord}` of clicks that *worked* (a successful verification);
  on a repeat of that menu (die → restart) click the remembered coordinate without calling the planner. This is the seed
  for Phase 4 memory and complements `MenuRecovery.memory`.
- **Menu triggers (any):** `StuckDetector` still-count ≥ 3, `recovery_start`, planner `mode in (menu, dead)`, and turn 1.
- **Ablation:** `GGA_PLANNER_MODE=events` is the default; `periodic` is tested only after events mode shows value.

### D — Stuck-state escalation (2 days; needs P1)

The sweep needs ~20 s of game time (96 cells × ~0.2 s), the planner ~3–8 s, so the planner should be **requested when
the sweep starts**, not after two dry fires, and its click inserted ahead of the remaining cells.

```
static/bounce detected
  → recovery_start → planner.request(reason='menu_stuck')            # in parallel with the first script turns
  → card arrives → _planner_click inserts it ahead of the sweep       # verified; bad coords recorded
  → no change: sweep continues; recovery_handback → planner.request(reason='handback') once
  → still stuck: AntiRepeat explore pool (existing)
```

Code hooks in `agent._recover` / the guard-event drain: when an event with `kind == 'recovery_start'` or
`'recovery_handback'` is drained, call `self.planner.request(...)`. In `guard.py` no logic change is needed beyond P1.
The per-game menu memory (C) lives next to `MenuRecovery.memory`; reset it in `_new_game`.

### E — Tests, kernels, validation

**E1. Unit tests (no GPU), `tests/test_planner.py`, following the existing `monkeypatch` + stub style:**

- `parse_card`: valid JSON, truncated JSON, junk, out-of-range coords (clamped), missing `x`/`y`;
- `PlannerThread(sync=True)` with a fake backend: coalescing by reason, `max_calls`, answer dropped after a game change,
  OOM message disables it, exception never escapes `request()`;
- `take_click`: TTL expiry, consumed once, bad-coordinate tolerance;
- `Agent` with a fake planner: no planner → identical decisions to current main (extend
  `test_flags_off_reproduce_current_behaviour`); consume gate refuses while the screen changes; click verified/marked bad;
  planner click ordered after the opener and before recovery;
- thread smoke: 100 concurrent `request()` calls plus `take_click()` loop, no deadlock, telemetry lines all valid JSON.

**E2. Kernels** (add to `build_tb_kernels.sh`):

| Kernel | Flags | Purpose |
|---|---|---|
| `tb-planner-events` | `--setup-variant planner` + `GGA_PLANNER=1 GGA_PLANNER_MODE=events` + the P2 `tb-drex-rec` flags | the main candidate |
| `tb-planner-periodic` | same, `GGA_PLANNER_MODE=periodic GGA_PLANNER_EVERY_S=8` | only if events shows value |
| `tb-planner-card` | events + `GGA_PLANNER_CARD_TO_DREX=1` | card-injection A/B |

**E3. New metric** in `scripts/behaviour_metrics.py`: `menu_clear_s` = game time of the first turn after which
`frame_delta` stays above `STUCK_THRESHOLD` for ≥ 5 consecutive turns **and** the screen hash differs from the first
frame's. Add: planner call count, planner latency median/p95, planner-click success rate (click followed by a screen
change), `planner_age_s` at consumption, share of decisions with `opt_type == 'planner'`.

**E4. Public LB:** one submission of the best planner config **only after G3 passes** (demo cell off, flags checked
against the notebook). Compare with 0.069 (exp2) and 0.093 (Gemma). Gains under ~0.01 are noise.

**E5. Exit checklist**

- [ ] Startup < 10 min with both models, internet off (`planner_status.json` shows ok)
- [ ] Zero refused actions; all planner coordinates clamped to the viewport
- [ ] `step()` never waits on the planner (no `join`; the thread is a daemon); max decision latency unchanged
- [ ] Drex median latency under planner load ≤ +20 % vs `tb-drex-rec`
- [ ] Menu clear verified on the 4 public games and ≥ 3 testbed menus; `menu_clear_s` better than `tb-drex-rec`
- [ ] No new LOOP? flags; script share < 25 %
- [ ] A planner OOM or load failure degrades to System-1-only without crashing
- [ ] Beats System 1 only on testbed metrics and/or the LB

---

## 5. Day-by-day

| Days | Work |
|---|---|
| 1–3 | P0 scores, **P1 recovery restructure**, P2 baseline kernels pushed (testbed dataset first) |
| 2–4 | **A0** capture + label frames; run the grounding eval (parallel with P1) → **G1** |
| 4–6 | **A1** spike kernels S1/S2 (S3 if needed) → **G2**; B1–B3 coded behind `GGA_PLANNER=0` with fake-backend tests |
| 7–9 | A3 packaging finished; C grounding rules; D escalation hooks; prompt iteration on the A0 frames |
| 10–12 | E2 testbed kernels pushed and compared (`compare_runs.py`) → **G3** |
| 13–15 | E4 one LB submission; exit checklist; buffer for the ~6 h score lag and GPU queue |

If G1 or G2 fails, stop that branch there and spend the remaining time on the fallback (heuristic menu finder + Phase 4
memory); do not push through a planner that has no evidence behind it.

---

## 6. Command cheat-sheet

```bash
# --- local checks ---
make test
python scripts/menu_coverage.py                    # existing coverage report
python scripts/capture_menu_frames.py              # A0.1 (new)

# --- A0 grounding eval kernel (Gemma loaded the proven dequantised way; frames in a private dataset) ---
kaggle datasets create -p kaggle/menu_frames_dataset --dir-mode zip

# --- A1 spike kernels ---
python kaggle/build_notebook.py --setup-variant planner --planner-dequant 0 --planner-remove-dispatch 1 \
  --no-serve --extra-cell kaggle/p3_spike_cell.py --env GGA_POLICY=drex
mkdir -p kaggle/p3-spike-s1_push && cp kaggle/out/gga_submission.ipynb kaggle/p3-spike-s1_push/
# copy kernel-metadata.json from tb-drex-base_push, set id, add the Gemma model_source, then:
(cd kaggle/p3-spike-s1_push && kaggle kernels push -p .)
kaggle kernels status dilipbdilipb/p3-spike-s1
kaggle kernels output dilipbdilipb/p3-spike-s1 -p kaggle/p3-spike-s1_out     # p3_spike.json, planner_status.json
# S2: rebuild with --planner-remove-dispatch 0

# --- E2 testbed planner kernel ---
python kaggle/build_notebook.py --setup-variant planner --harness-input gga-testbed --demo-video \
  --demo-seconds 120 --game $(paste -sd, kaggle/tb_games.txt) \
  --env GGA_POLICY=drex --env GGA_IMAGE_MAX_SIDE=512 --env GGA_SEED=0 --env GGA_WARMUP=1 \
  --env GGA_ANTIREPEAT=1 --env GGA_RECOVERY=1 --env GGA_CLICK_FLOOR=24 \
  --env GGA_PLANNER=1 --env GGA_PLANNER_MODE=events --env GGA_AGENT_LOG_DIR=/kaggle/working/agent_logs

# --- compare ---
python scripts/compare_runs.py kaggle/tb-drex-rec_out kaggle/tb-planner-events_out kaggle/tb-gemma_out
```

The existing `scripts/push_pending.sh` handles the two-GPU in-flight cap; add the new kernels to its list rather than
pushing by hand.

---

## 7. Risks and kill criteria

| Risk | Signal | Response |
|---|---|---|
| VLM can't ground menu buttons | A0 hit rate < 70 % or no better than sweep rank | try the small VLM; else drop the VLM-for-menus idea |
| Both models don't fit or startup too slow | A1: free VRAM < 8 GB, startup > 10 min | small VLM → events-only with unload between games → drop |
| Packed 4-bit runtime too slow | S1/S2 `planner_call_s` > 15 | small VLM, or smaller `PLANNER_MAXTOK` |
| GPU contention slows Drex | `drex_under_planner_s` > 1.2 × alone | lower `PLANNER_MAX_CALLS`, events-only, `planner_gpu_lock` |
| Planner clicks into gameplay | consume gate lets a click through while the game is live | tighten the gate (`delta` threshold), log `planner` decisions with `frame_delta` for review |
| Planner leaks memory over 32 games | VRAM growth over a long run | cap images, close PIL buffers, `new_game` reset only, Phase 5 marathon test |
| vLLM temptation | — | resist unless the Kaggle image already ships it (check with `pip list` in a spike kernel) |
| Phase 2 behaviour still unstable | script share > 25 %, new LOOP? flags | fix before enabling the planner; the planner can mask but not fix a bad recovery layer |

---

## 8. Unverified assumptions (check, do not trust)

- VRAM numbers (50–55 GB Drex, ~19 GB packed Gemma, ~62 GB dequantised) are the plan's estimates; A1 measures them.
- Whether a small VLM (7–8 B class) exists as an attachable Kaggle Model and loads with the image's `transformers` version.
- Whether the evaluation service runs the agent in a process that keeps `__main__.planner_model` visible. Drex already
  relies on the same pattern, so it should, but confirm in the first planner submission's `planner_init` telemetry.
- The two pending submissions' (59531412, 59531454) flags and demo-cell state; their push folders are not in this workspace.
- Whether the Kaggle image already contains vLLM (`pip list`); the plan assumes it does not.
