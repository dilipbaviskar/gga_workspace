# Phase 2 — W3–W4: Latency Attack on the Drex Decision Path

Goal: cut median decision latency from **~0.9 s toward <0.5 s** (p95 <0.7 s) so replies land
~2 grid points stale instead of ~5, without hurting action quality. This is the single biggest
Phase 2 lever: every other experiment (opener/stuck/options ablations, Exp 6 combos) is judged
against a policy that is permanently ~5 decision-points behind the game.

 They're the latency levers from §2-W4 of  Phase 2-W3-4.md  — ways to make the Drex decision model faster. Since the model has no KV cache ( use_cache=False  enforced), every decision is a full prefill, so speed = shorter sequence
 × faster kernels:

   • L1 — image size:  GGA_IMAGE_MAX_SIDE  env var downsizes the frame before it goes to the vision encoder. Vision tokens scale ~with pixels, so 768→512 cut median latency 1.035s→0.421s (2.5×). Also has a  max_image_pixels 
     constructor-arg variant (L1b in the table is actually option count — naming is a bit loose in the doc). Status: validated, exp2 scored 0.069.
   • L2 — 8-bit backbone: load the 27B model with  load_in_8bit=True  (bitsandbytes) instead of bf16 — less memory bandwidth per prefill, potentially 1.3–1.8× faster. Status: unresolved — bnb wheel install failed on Kaggle, fell
     back to bf16.
   • L3 — torch.compile: compile  model.backbone  once at load for fused/faster kernels. Status: NO-GO —  dynamic=True  recompiled per game shape and stalled ~1 hour per game.
   • L4 — static-prefix token cache: cache the identical prompt tokens across turns. Dead — prepare is only ~5ms.
   • L5 — cheaper prepare: skip chat-template re-render. Dead — same reason.
   • L6 — multi-image: feed  obs.frames / obs.history  as extra images for motion context. Quality experiment, costs latency — deferred until <0.5s.
   
---

## 1. Background — measured facts

### 1.1 The timing contract (verified in code)

- Decision cadence: **one grid point every 4 frames = 200 ms** at 20 fps
  (`dataset/kaggle_evaluation/gga_gateway.py` docstring, API 1.3).
- A reply "takes effect at the first grid point after the frame the game has reached when it
  arrives" — i.e. effective staleness = `ceil(latency / 0.2) * 0.2` s of game time, plus queueing.
- Hard per-decision deadline: **90 s** (`DECISION_LIMIT_S`, `GGA_DECISION_LIMIT_S`); missing it
  ends that game and keeps its best score. Our max observed 5.5 s is far inside this — latency is
  a *quality* problem, not a *survival* problem.
- `game.handle_tool()` blocks until the reply's grid point, outside the relay deadline; the next
  observation only exists after the previous reply took effect → **no cross-turn pipelining is
  possible**. All wins must come from inside one `step()` call or from startup.

### 1.2 Measured latency (real Drex policy, Kaggle kernel output)

Source: `kaggle/drex_check_out/agent_logs/agent_1796375440_65.jsonl` (58 drex decisions,
`GGA_IMAGE_MAX_SIDE=768`, opener turns excluded by policy='drex' rows):

| metric | value |
|---|---|
| median `latency` | **0.896 s** |
| p95 | **1.072 s** |
| max | 5.532 s (first-call warmup) |

`latency` in telemetry = wall time of `Agent._step` including the deliberate
`REPLY_SECONDS` sleep — which is **0** in our builds, so it is pure compute.

Baseline anchor for comparison: unmodified starter scored **0.062** public LB; our exp1
(workspace-full, same ~0.9 s latency) scored **0.055**.

### 1.3 Where the ~0.9 s goes — RESOLVED (model code now read)

W1 is done ahead of schedule: `kaggle models instances versions files
nace-ai/drex-max/Transformers/v1/1` lists `code/drex_max/model.py` (9.8 kB); the loader source
was fetched from `github.com/nace-ai/drex-decision-models` (`drex_max/model.py`) and saved at
`kaggle/drex_model/code/drex_max/model.py`. Verified facts:

- **Architecture**: Qwen3.5 27B dense hybrid — Gated DeltaNet linear-attention layers (causal)
  + full-attention layers forced **bidirectional/non-causal** over the whole sequence
  (`_bidirectional_full_attention` hook). `use_cache=False` is enforced — **every decision is a
  full prefill, no KV reuse possible**.
- **dtype**: `bfloat16` on CUDA already. `DecisionModel(ckpt, load_in_8bit=True)` exists —
  bitsandbytes 8-bit backbone (~26 GB), visual tower excluded. Untested on the RTX Pro 6000.
- **Per-call CPU work** (`predict → prepare`): `apply_chat_template` renders the whole prompt —
  system + state + question + **all ~255 option labels** — then `processor()` tokenizes text and
  runs the image processor (resize/normalize) every call. The question/options text is identical
  every turn within a game; only `state` (brief + controls + previous_action) and the image change.
- **GPU work** (`forward`): one backbone pass → `last_hidden_state[:, -1]` → `readout` Linear
  (→255) → mask → softmax → `.cpu().tolist()`. Cost scales with **sequence length** = image
  tokens + prompt tokens. Both shrink with fewer/smaller options and smaller images.
- **Image sizing**: `processor.image_processor.size = {"shortest_edge": 65536,
  "longest_edge": max_image_pixels}` where `max_image_pixels` defaults to 4.19 Mpx — our PIL
  `thumbnail(IMAGE_MAX_SIDE)` is the effective cap. Constructor arg `max_image_pixels` can force
  harder downscale inside the processor too.
- **batch_size=8** in `predict` is irrelevant — we send one row.

So the 0.9 s ≈ (chat-template + tokenize + image-preprocess) + (27B bf16 prefill over
~1–4 k tokens, exact split unknown). The prefill almost certainly dominates; CPU-side prepare is
the measurable minority — which is why W2 instruments `prepare` vs `forward` separately by
wrapping `model.prepare`/`model.forward`, not just total `predict`.

### 1.4 Already in flight

- **exp2** = same build with `GGA_IMAGE_MAX_SIDE=512` (sub-59374563, PENDING). Its kernel output
  (`kaggle kernels output <slug>`) will contain fresh `agent_logs/*.jsonl` with per-decision
  latency **before** the LB score lands — use it as the first data point for lever L1.

---

## 2. Work items

### W1 — Step 0: read the model code — ✅ DONE

`code/drex_max/model.py` retrieved (GitHub mirror of the model input; identical to the Kaggle
blob per the file listing) and saved to `kaggle/drex_model/code/drex_max/model.py`.
Requirements pulled too: `torch>=2.14`, `transformers==5.17.0`, `bitsandbytes>=0.45`,
`flash-linear-attention>=0.5.2` — all already in the starter's kit (the setup cell installs
`compressed-tensors` deps; confirm bnb/FLA wheels exist in `kit/wheels` before relying on L2).

Findings that shape W4:

- Multi-image **is supported** (`images` is a list; `_prompt` emits one `{"type":"image"}` per
  entry) → `obs.frames`/`obs.history` motion input is possible (L6), at a latency cost.
- No KV cache by design → the only speed levers are **shorter sequences** and **faster kernels**.
- `load_in_8bit` is a constructor flag — usable without touching model.py (L2).
- `max_image_pixels` constructor arg gives a second, processor-level image cap (L1b).

### W2 — Instrument the decision path (env-gated, zero-cost when off)

Add per-stage timing inside `DrexPolicy.choose` so the next Kaggle demo run prints an exact
split. All behind `GGA_LATENCY_PROF=1`; default off → no behaviour change.

`src/gga_agent/config.py` — add:

```python
LATENCY_PROF = os.environ.get('GGA_LATENCY_PROF', '0') == '1'
```

`src/gga_agent/policies/drex.py` — wrap the stages, and split `predict` into
**prepare (CPU: chat-template + tokenize + image preprocess) vs forward (GPU prefill)** by
calling `model.prepare`/`model(batch)` directly when profiling (same code path `predict` uses):

```python
def choose(self, obs, options, ctx):
    t = {}
    t0 = time.perf_counter()
    frame = Image.open(io.BytesIO(obs.image)).convert('RGB')
    t['decode'] = time.perf_counter() - t0
    t0 = time.perf_counter()
    frame.thumbnail((config.IMAGE_MAX_SIDE, config.IMAGE_MAX_SIDE))
    t['resize'] = time.perf_counter() - t0
    t0 = time.perf_counter()
    state = (...unchanged...)
    row = {'state': state, 'question': self.question, 'images': [frame]}
    if config.LATENCY_PROF:
        batch = self.model.prepare([row])
        t['prepare'] = time.perf_counter() - t0
        t0 = time.perf_counter()
        with torch.inference_mode():
            logits = self.model(batch)                # forward only, same as predict's path
        t['forward'] = time.perf_counter() - t0
        seq = batch.inputs['input_ids'].shape[1]
        print(f"[latprof] decode={t['decode']*1e3:.0f}ms resize={t['resize']*1e3:.0f}ms "
              f"prepare={t['prepare']*1e3:.0f}ms forward={t['forward']*1e3:.0f}ms "
              f"seq={seq} img={frame.size}", flush=True)
        probs = (logits / self.model.temperature).softmax(-1)[0].cpu().tolist()
    else:
        probs = list(self.model.predict([row])[0])
    ...
```

Verification: `pytest tests -q` still passes; `make check` clean. On Kaggle:

```bash
python kaggle/build_notebook.py --demo-seconds 60 --env GGA_POLICY=drex --env GGA_LATENCY_PROF=1
# push kernel, wait COMPLETE, then:
kaggle kernels output <slug> -p out_dir   # read stdout for [latprof] lines
```

Pass criterion for W2 itself: ≥50 `[latprof]` lines showing a stable split.

### W3 — Lever L1: image size sweep (data partially in flight)

`GGA_IMAGE_MAX_SIDE` already exists (default 768; exp2 tests 512).

- When exp2's `agent_logs` land: compare median/p95 vs the 0.896/1.072 baseline → quantifies
  the image-size → latency curve.
- If 512 helps, queue **512 vs 384** as the next single-delta submission (Exp 7 candidate).
- Risk: smaller frames may hurt click precision (15×13 grid options are %-based, so the *option*
  labels don't change — only what Drex sees). Watch `motion_pct`/refusals, not just latency.

### W4 — Levers, now concrete (model.py read; ordered by expected gain × risk)

Since there is **no KV cache**, speed = shorter sequence × faster kernels. Sequence length =
image tokens + prompt tokens; prompt tokens are dominated by the ~255 option labels +
instructions, identical every turn within a game.

| # | lever | how (concrete) | expected saving | risk |
|---|---|---|---|---|
| L1 | image size | `GGA_IMAGE_MAX_SIDE` 768→512 (exp2 in flight), then 384; alt: `DecisionModel(ckpt, max_image_pixels=512*512)` caps inside the processor | vision tokens ~∝ pixels; if forward dominates, up to ~30–50% | click precision ↓ — watch LB |
| L1b | option count | `GGA_OPTIONS=basic` (~65 opts vs 255) shortens the prompt text AND is already Exp 5 — its latency delta comes free in telemetry | maybe 10–25% of forward | this *is* an experiment, not pure speed |
| L2 | 8-bit backbone | `DecisionModel(weights, load_in_8bit=True)` — needs a notebook setup-cell tweak or model rebuild in `drexfast`; verify `bitsandbytes` wheel in `kit/wheels` first | memory-bound 27B → possibly 1.3–1.8× | bnb on RTX Pro 6000 (sm_120?) compat; quality drift |
| L3 | torch.compile | `torch.compile(model.backbone)` (or whole `model`) once at load; shapes vary per game (option count, image tokens) → use `dynamic=True` or pad; compile time counts in 15-min startup | 10–40% typical for prefill | recompile storms across 32 games if shapes differ — must pin dynamic shapes |
| L4 | static-prefix token cache | prompt text is identical all game except `state`'s `Previous action:` field; if we drop/move that field, the entire token sequence is static per game → could cache `input_ids`+text-embeds and only re-run image+state splice. Complex; only if prepare shows >100 ms | kills most of `prepare` | fragile token splicing; defer unless profiling demands |
| L5 | cheaper prepare | reuse `self.question` (already done); skip `apply_chat_template` re-render by pre-building the prompt string per game and calling `processor.tokenizer` directly — saves string templating only | ~5–20 ms | low |
| L6 | multi-image | `images:[f1,f2]` from `obs.frames` — **supported** by `_prompt`/`prepare`; doubles vision tokens | costs latency | quality experiment, not speed; only after <0.5 s |

Priority order to *test*: L1 (free, in flight) → L3 compile (biggest kernel lever) → L2 8-bit
(needs wheel check) → L1b rides along with Exp 5 → L4/L5 only if `prepare` >100 ms in W2 data.

Implementation rule: **all model-touching changes live in a new file**
`src/gga_agent/policies/drex_fast.py` (subclass/wrapper of `DrexPolicy`), selected by
`GGA_POLICY=drexfast`. `drex.py` stays byte-identical → every experiment remains a clean
single-variable delta vs exp1/exp2, and rollback is `--env GGA_POLICY=drex`.
For L2/L3 the *model construction* also changes → that happens in the notebook setup cell;
`build_notebook.py` gets a `--setup-variant drex8bit|drexcompile` flag that patches the setup
cell text (the starter cell ends with `model = DecisionModel(weights)` — replaceable).

### W5 — Non-model overhead trim — ✅ DONE (2026-12-05, verified ~1–2 ms/turn)

Measured with `GGA_STEP_PROF=1` ([stepprof] lines, env-gated, zero cost when off) on
local scripted runs + isolated micro-benchmarks:

- `off_line` (640×640, 298 turns): total med **1.3 ms** — stuck 0.7, telemetry 0.6,
  everything else ≈0.
- `cavebots` (1600×900, 299 turns): total med **1.7 ms** — stuck 1.1, telemetry 0.6.
- Isolated: `tracker.update`/`to_action`/`note_last` <0.01 ms; `telemetry.write`
  0.007 ms; `stuck.update` = JPEG decode + 64×36 diff.
- `REPLY_SECONDS=0` → the `time.sleep` branch is dead code (`used < 0` never true).
  No other sleeps in the package.
- **Fix applied anyway:** `stuck.thumb` now uses `Image.draft('L',(64,36))` — libjpeg
  decodes at reduced DCT scale, ~2× faster worst case (21.7→10.5 ms on a synthetic
  1.6 MP noise frame; real frames ~1 ms so this is headroom, not a hot path).
  Draft error is correlated frame-to-frame so it cancels in the mean-abs-diff.
- `Telemetry.write` is line-buffered (`buffering=1`) at 0.007 ms — no batching needed.
- `build_options` runs once per game (`new_game` ≈1–2 ms) — not a per-turn cost.

Conclusion: non-model overhead is ~1–2 ms/turn ≈ 0.5–1% of a 200 ms budget. Nothing
else to trim; revisit only if STEP_PROF ever shows a surprise on Kaggle.

### W6 — Async/System-2 boundary check (do NOT build the planner here)

Latency budget for a future Gemma planner: it must run on a **background thread** writing a
strategy card, never in `step()`. This work item only *reserves* the seam:

- `Agent.__init__` gains `self.planner = None` slot; `policy.choose` ctx may later read
  `self.planner.card` — no code yet, just don't paint us into a corner (keep `choose` signature).

---

## 3. Commands cheat-sheet

```bash
# local (no model — verifies code paths only)
make test && make check
python scripts/check_actions.py
python scripts/run_local.py --game off_line --minutes 1 --policy scripted

# build variants
python kaggle/build_notebook.py --demo-seconds 60 --env GGA_POLICY=drex --env GGA_IMAGE_MAX_SIDE=512 --env GGA_LATENCY_PROF=1
python kaggle/build_notebook.py --demo-seconds 60 --env GGA_POLICY=drexfast   # after W4

# Kaggle (WSL paths; kaggle.exe is a Windows binary)
export KAGGLE_CONFIG_DIR=/c/Users/dilip.DBAVISKA/.kaggle
K=/mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe
cd kaggle/<push_dir> && $K kernels push -p .
$K kernels status <user>/<slug>
$K kernels output <user>/<slug> -p <out_dir>     # agent_logs/*.jsonl + stdout w/ [latprof]

# analyze latency from any downloaded agent_logs dir
python3 - <<'EOF'
import json,glob,statistics
for f in glob.glob('<out_dir>/agent_logs/*.jsonl'):
    lat=[json.loads(l)['latency'] for l in open(f) if '"latency"' in l]
    if lat: print(f, len(lat), 'med',round(statistics.median(lat),3),'p95',round(sorted(lat)[int(.95*len(lat))],3),'max',round(max(lat),3))
EOF
```

## 4. Verification parameters & pass criteria

| gate | metric | baseline | target |
|---|---|---|---|
| G1 correctness | `pytest tests -q`, `make check`, `check_actions.py` | pass | pass, no regressions |
| G2 latency | telemetry `latency` median / p95 (drex rows only) | 0.896 / 1.072 s | **<0.5 / <0.7 s** for a submission candidate |
| G3 staleness | effective lag = ceil(med/0.2)*0.2 | ~1.0 s (5 grid pts) | ≤0.6 s (3 grid pts) |
| G4 stability | `latency` max (excl. first 10 calls/game warmup) | 5.5 s | <2.0 s — no spikes near 90 s deadline |
| G5 quality guard | public LB score of the latency build | exp1 0.055, starter 0.062 | ≥ exp1; treat <0.05 delta as noise per doc |
| G6 gateway | `cadence_stats` / `action_errors` in submission result | — | action_errors not worse than exp1 |

Submission budget rule (unchanged): max ~1–2 scored submissions/day; latency builds queue
behind Exp 3/4/5 ablations unless a demo run shows >2× median improvement — then it jumps the
queue, because every subsequent experiment inherits the speedup.

## 5. Decision log

- 2026-12-05: plan written. Baseline latency confirmed from `kaggle/drex_check_out` telemetry
  (med 0.896 s / p95 1.072 s / max 5.532 s, n=58 drex decisions). W1 (read `drex_max/model.py`)
  is the blocker for W4; W2 instrumentation and W5 trims can proceed in parallel.
- 2026-12-05: **W1 done.** Model code retrieved via `kaggle models instances versions files
  nace-ai/drex-max/Transformers/v1/1` + GitHub mirror → `kaggle/drex_model/code/drex_max/model.py`.
  Key facts folded into §1.3/§2-W4: 27B Qwen3.5 hybrid, bf16, sdpa, non-causal full attention,
  `use_cache=False` enforced → no KV reuse; `predict = prepare (CPU) + forward (GPU prefill)`;
  multi-image supported; `load_in_8bit` and `max_image_pixels` are constructor flags.
  Next concrete actions: (a) pull exp2 `agent_logs` for the img512 latency delta, (b) implement
  W2 `[latprof]` prepare/forward split, (c) check `kit/wheels` for bitsandbytes before L2.
- 2026-12-05: **W2 implemented + profiling kernel pushed.** `GGA_LATENCY_PROF=1` in
  `config.py`; `drex.py::choose` now splits decode/resize/prepare/forward and prints
  `[latprof] ... seq=N img=WxH` per decision (prepare+forward path mirrors `predict` exactly:
  `model.prepare` → `model(batch)` under `inference_mode` → same temperature/softmax tail).
  `pytest` 8/8 + `check_actions` clean. Pushed `dilipbdilipb/gga-latprof-drex`
  (`kaggle/latprof_push/`): demo 90 s × cavebots+asteroid_capitalist at default 768 px —
  chosen to match the 0.896 s baseline exactly so prepare/forward split attributes cleanly.
- 2026-12-05: **exp2 agent_logs are empty — img512 latency delta is NOT obtainable from kernel
  output.** exp2's notebook had no demo cell (submission-only build), so no decisions ran in the
  notebook session; per-decision telemetry lives only inside the scored competition rerun, which
  is not downloadable. The img512 latency question must be answered by the `[latprof]` run at
  768 (ratio transfers) plus optionally a second latprof run at 512, or by the LB score itself.
- 2026-12-05: **W4 plumbing implemented.** `src/gga_agent/policies/drex_fast.py`
  (`DrexFastPolicy`, `GGA_POLICY=drexfast`, identical behaviour to `drex` — the label keeps
  telemetry/rollback clean) wired into `policies/__init__.py` + `config.py` comment.
  `build_notebook.py --setup-variant {base,drex8bit,drexcompile}` patches the setup cell's
  `model = DecisionModel(weights)` line (asserts exactly one occurrence): drex8bit →
  `load_in_8bit=True` (L2), drexcompile → `torch.compile(model.backbone, dynamic=True)` (L3).
  Wheel check: `dataset/kit/wheels` has NO bitsandbytes — it must come from the Kaggle image
  (requirements.txt lists bnb>=0.45 so likely present; unverified until a kernel run — failure
  is a loud setup exception, not silent). Verified: all 3 variants build, pytest 8/8,
  check_actions clean, `make_policy('drexfast')` resolves correctly.
  Usage: `python kaggle/build_notebook.py --demo-seconds 60 --env GGA_POLICY=drexfast --env GGA_LATENCY_PROF=1 --setup-variant drexcompile`
- 2026-12-05: **latprof-drex (768) COMPLETE; 512 + fastcompile in flight.** Telemetry: 136 drex
  decisions, med latency 1.036 s / max 3.125 s (vs 0.896 baseline — within run variance).
  **Finding: Kaggle notebook kernels do not expose cell stdout via `kernels output` — the
  `.log` is 0 bytes**, so `[latprof]` print lines are unrecoverable for all three runs.
  Total per-decision latency still lands in `agent_logs` → L1/L3 go/no-go still answerable.
  Fix applied: `drex.py` now also appends each `[latprof]` line to `agent_logs/latprof.log`
  (env-gated, inherited by `drexfast`) so future profiling runs keep the prepare/forward split.
  pytest 8/8.
- 2026-12-05: **latprof-drex-512 COMPLETE — L1 answered.** 151 drex decisions: median
  **0.421 s** / p95 0.425 s / max 5.126 s (max = cold-start warmup; steady state tight)
  vs 768-run median 1.035 s → **2.5× faster**, confirming prefill-bound scaling. Still
  ~2× over the 200 ms budget. Remaining levers: `drexcompile`/`drex8bit` (fastcompile
  kernel still RUNNING at check time), option-count trim (W5). Results logged in
  `experiments/log.csv`.
- 2026-12-05: **drex8bit latprof pushed** as `dilipbdilipb/gga-latprof-drex-8bit`
  (Kaggle normalized the slug — `drex8bit` → `drex-8bit`; metadata id updated to match).
  Same recipe as fastcompile: `GGA_POLICY=drexfast GGA_LATENCY_PROF=1`, demo 120 s,
  default 768 px, `--setup-variant drex8bit` → `DecisionModel(weights, load_in_8bit=True)`.
  Status at push: QUEUED. Push dir: `kaggle/drex8bit_push/`. If bitsandbytes is absent
  from the image the setup cell fails loudly — expected outcome is either a latency
  number or a clean bnb ImportError.
- 2026-12-05: **drex8bit root cause found + L2 retry pushed.** The first fail-soft run
  completed but fell back to bf16: `8bit_status.txt` showed Transformers requires
  `bitsandbytes>=0.46.1`, which is absent from the Kaggle image and cannot be fetched
  with internet off. Created private dataset `dilipbdilipb/gga-bnb-wheel` containing the
  PyPI `bitsandbytes-0.50.2` manylinux wheel (SHA-256 verified against PyPI). The
  `drex8bit` setup variant now hash-checks that wheel under `/kaggle/input`, installs it
  with `pip --no-index --no-deps`, then attempts `load_in_8bit=True`; any failure still
  falls back to bf16 and records `8bit_status.txt`. Kernel v3 pushed QUEUED.
- 2026-12-05: **all in-flight runs resolved; scores landed.**
  - exp2 (img512) sub-59374563: **public LB 0.069** — beats baseline 0.062 and exp1 0.055.
    img512 is quality-neutral-to-positive AND ~2.5× faster → becomes the new default
    candidate. Its `agent_logs` are confirmed unobtainable (0-byte jsonl in both
    `exp2_out`/`exp2_out2`; notebook had no demo cell) — submission-side latency must be
    inferred, not measured.
  - llm anchor (Gemma 4 31B) sub-59380481: **public LB 0.093** — beats both Drex builds.
    Architectural context only; does not gate this work.
  - **L3 torch.compile = NO-GO.** `gga-fastcompile-drex` COMPLETE but degenerate: only 8
    drexfast decisions; compile stalled 3663s/4137s on the first decision of each game
    (`dynamic=True` recompiles per shape — option count + image tokens vary per game).
    Even with fixed shapes, per-game compile cost is unusable across 32 scored games.
  - **L2 8-bit = unresolved, leaning dead.** `gga-latprof-drex-8bit` v3 COMPLETE: 192
    drexfast decisions, med **0.461s** / p95 0.479s / max 2.621s. BUT `8bit_status.txt`
    shows `ImportError: bitsandbytes>=0.46.1` — the `gga-bnb-wheel` install did not take
    effect and the model fell back to bf16 (`latprof.log`: forward ~476ms, prepare ~5ms,
    seq ~1289 @ img 640×640). Oddity: this bf16 fallback measured 0.461s med vs the
    latprof-768 run's 1.035s med — either run variance or a partial effect; needs a repeat
    run or wheel-install debug before a final L2 verdict.
  - **L4/L5 dead** per plan threshold: `prepare` ≈ 5 ms << 100 ms (`latprof.log`).
  - Remaining live levers: img512 as new default (queued for next submission), 384px
    sweep, L1b option-count trim (rides with Exp 5), L2 retry/debug. Next submission
    candidate: exp1 + `GGA_IMAGE_MAX_SIDE=512` (+ optionally `GGA_OPTIONS=basic`).
- 2026-12-06: **latprof-drex-512-basic COMPLETE — L1b confounded, real signal found.**
  Test kernel `dilipbdilipb/gga-latprof-drex-512-basic` (private, no submission slot):
  `GGA_POLICY=drex GGA_IMAGE_MAX_SIDE=512 GGA_OPTIONS=basic GGA_LATENCY_PROF=1`,
  demo 90 s × cavebots+asteroid_capitalist. 192 drex decisions, 0 refused:
  **median 0.919 s / p95 0.928 s** (warm max 0.929 s; cold-start max 3.2 s).
  `latprof.log`: forward ~900 ms, prepare ~6 ms, **seq ~2812–2898**, img 512×288.
  - **Baseline was NOT like-for-like.** `kaggle kernels pull` of
    `gga-latprof-drex-512` shows its demo cell ran `off_line` only — the build command
    had no `--game` flag (the "cavebots+asteroid" claim in the task doc/execution log
    was wrong). off_line full-mode ≈ 65 options → seq ~1289 → 0.421 s.
  - **basic ≠ fewer options.** Local check on the real briefs: basic gives ~208–211
    options on mouse games (cavebots 211 vs full 207; asteroid 208 vs full 255) and
    ~208 on keyboard-only games where full caps at ~65–66 (off_line, blarglike). The
    doc's "~65 options" estimate was wrong — basic is starter-equivalent (195-cell
    grid) and can *increase* option count.
  - **Takeaway:** seq length (option count × name tokens + image tokens) dominates
    latency. On option-heavy games, 512 px only improves ~1.035→0.919 s vs the 768 px
    run on the same games — the headline 2.5× img512 win was measured on the easy
    65-option game. Exp 5 (512+basic scored submission) now looks unjustified on
    latency grounds; a 512+full run on cavebots+asteroid would give the clean
    image-size delta on hard games if needed.
- 2026-12-06: **latprof-drex-512-full COMPLETE — like-for-like delta measured.**
  Test kernel `dilipbdilipb/gga-latprof-drex-512-full` (private, no submission slot):
  `GGA_POLICY=drex GGA_IMAGE_MAX_SIDE=512 GGA_OPTIONS=full GGA_LATENCY_PROF=1`,
  demo 90 s × cavebots+asteroid_capitalist, 1.5 min/game. 147 drex decisions, 0 refused:
  **median 1.122 s / p95 1.125 s** (cold-start max 3.1 s). `latprof.log`:
  forward ~1105 ms, prepare ~6 ms, **seq ~3505–3517**, img 512×320.
  - **512+full (1.122 s) is slower than 768+full (1.035 s) on the same games** —
    image size is not the lever on option-heavy games; seq length is. Same-games
    ladder: full@512 seq~3517 → 1.12 s, basic@512 seq~2898 → 0.92 s,
    full@off_line seq~1289 → 0.42 s. Image tokens contribute only ~400–600 seq.
  - L1b verdict firm: the 200 ms budget is unreachable via image size or the
    basic/full option toggle on mouse games; remaining levers are option-count
    reduction (fewer/shorter names), a faster backbone (L2 retry), or accepting
    ~1 s decisions. Exp 5 (512+basic submission) remains unjustified on latency
    grounds — quality question only.
- 2026-12-06: **Step 2.4 sequence macros implemented (local, unverified on Kaggle).**
  `GGA_MACROS=1` (default): `build_options(..., macros=True)` adds timed options in
  full mode only — `tap <key>` (90 ms press+release) for every held key and
  `burst <combo>` (400 ms directional hold then release) for arrow/wasd
  singles+diagonals+dir+Space. `to_action` emits 2-step `sequence` actions whose
  program ends after the timed step, so `obs.program_left_s` counts down.
  `Agent._step` replies `skip` (no model call) while `program_left_s >
  GGA_SKIP_MIN_S` (0.12), capped at `GGA_SKIP_MAX` (6) consecutive skips;
  opener/stuck/recovery take priority, refused replies and notices don't
  blacklist the macro (`sent_tool` guard). Drex `INSTRUCTIONS` documents tap/burst.
  Option counts: cavebots full 207→255 (cap; ~48 click cells displaced),
  asteroid stays 255 (macros push out ~34 click cells), keyboard games 65→97;
  basic mode unchanged. pytest 11/11, `check_actions` all valid. Latency cost:
  ~+30 option names ≈ +150-250 seq tokens (~+50-80 ms est) — flag for the next
  latprof run; `GGA_MACROS=0` is the A/B toggle. Local `run_local.py` is broken
  on Windows Python (signal.SIGHUP) — pre-existing, unrelated.
- 2026-12-06: **Step 2.3 multi-frame input implemented (local, unverified).**
  `GGA_FRAMES=N` (default 0): `DrexPolicy.choose` feeds the N most recent past
  frames (`obs.history + obs.frames[:-1]`, frames' last entry IS the current
  image) oldest->newest, then the current frame last. `model.prepare`/`_prompt`
  already support N images per row (one `{"type":"image"}` content item each);
  context limit 262k makes overflow a non-issue. State text notes the frame
  count/order; `latprof` line gains `nimg=`. pytest 12/12 (new
  `test_drex_multi_frame`). Cost: each extra frame ~doubles-ish vision tokens —
  at 512px expect roughly +0.3-0.5 s forward per added frame on option-heavy
  games; default OFF so all in-flight experiments are unaffected. Candidate
  next test: latprof kernel with `GGA_FRAMES=1` on cavebots+asteroid.
- 2026-12-06: **frames1 latprof ran — marginal frame cost still masked.**
  `gga-latprof-drex-512-frames1` COMPLETE (GGA_FRAMES=1 + GGA_MACROS=0, 512px,
  drex, demo 90s × cavebots+asteroid). 135 forwards, `nimg=2` confirmed;
  telemetry med 1.042s / p95 1.238s; latprof forward med 1014ms / p95 1206ms,
  seq~3202. Per-seq forward ~0.316ms/token — same as 512+full (1103ms @
  seq~3505), so vision tokens price like text tokens. But MACROS=0 dropped
  ~300 seq vs full, masking the true delta; estimate ~+0.35–0.4s forward per
  added 512px frame. Quality effect unknown — needs a scored submission to
  justify. exp3 (sub-59432646) + exp4 (sub-59432647) PENDING; exp5 kernel
  COMPLETE but submit 400'd on the in-flight cap — retry after exp3/4 score.
- 2026-12-06: **Step 2.4 (cont.) prompt-token reduction + adaptive burst implemented,
  kernels prepared (not pushed).** New flags, all defaulting to current behaviour:
  - `GGA_MAX_OPTIONS` (default 255): caps options sent to the policy. Only the final
    plain click grid shrinks (sized to the leftover budget, 6x4 floor when affordable);
    wait/keys/combos/timed macros/mouse macros are kept. `_trim_to_cap` is the overflow
    safeguard for briefs whose pre-grid options alone exceed the cap (drops plain
    clicks → mouse grids → timed taps/bursts → combos → holds, in that order).
    Verified on all 23 briefs (4 dataset + 19 testbed): every cap ∈ {255,160,120,90}
    respected and every option passes `gga.protocol.validate`.
  - `GGA_LABEL_STYLE=compact`: shorter names shown to Drex only (`click 45% 20%` →
    `click 45 20`, `aim and hold left button 45% 20%` → `aim 45 20`,
    `hover 45% 20% then press q` → `hover 45 20 q`); internal option dict and
    `to_action()` unchanged. `Agent.display` maps policy-visible → internal names;
    `ctx['bad']` refusal masking works on the compact names; `DrexPolicy` swaps
    `INSTRUCTIONS` for `COMPACT_INSTRUCTIONS`.
  - `GGA_BURST_MS` (default 400): configurable burst hold; `to_action` gained an
    optional `burst_ms` override applied only to specs flagged `'burst': True`.
  - `GGA_BURST_AUTO=1`: burst duration = rolling median of the last 8 decision
    latencies (the `policy.choose` call only), clamped to [300, 1500] ms; window
    resets per game; taps and all other options untouched.
  - Telemetry: `prog_left_s` on every record; `prompt_tokens` (= `input_ids.shape[1]`,
    the real seq length) and `n_options` added when `GGA_LATENCY_PROF=1`.
  - Idle-time metric: `scripts/idle_time.py` reconstructs held-state from
    steps.jsonl tool/params + elapsed_s deltas (sequence sub-steps with
    `duration_ms`/`keys|buttons`; skip inherits the previous held state — can
    over-count idle slightly since program_left_s isn't in steps.jsonl, now logged
    in agent telemetry instead). Wired into `summarize_runs.py` (new `idle%`
    column) and `eval_local.py` (`idle_pct` field + printed column).
  - Skip-rule review (B4): **0 'skip (program running)' in 505 Kaggle drex
    decisions** across latprof runs — confirms the rule never fires at ~1 s
    latency; locally 1–6 skips per 149–299 steps on scripted runs. Rule left
    unchanged (data says it isn't the bottleneck; BURST_AUTO attacks the idle
    time directly instead).
  - Hypotheses: fewer prompt tokens → lower forward latency (~0.316 ms/token ⇒
    ~120 options ≈ −0.6–0.9k seq ≈ −0.2–0.3 s); compact labels shave a few more %;
    burst ≈ decision latency → idle time per decision drops from ~600 ms toward ~0.
  - Exit criterion for this lever: **median latency < ~0.5 s on mouse-heavy games
    without quality loss, idle time < ~20%** (measured via latprof.log seq/forward
    + idle% column).
  - Kernels prepared, NOT pushed: `gga-l-a1-160`, `gga-l-a1-120`, `gga-l-a1-90`
    (MAX_OPTIONS sweep), `gga-l-a2` (120 + compact), `gga-l-b2` (BURST_AUTO=1,
    255 options), `gga-l-a1-120-offline` (off_line demo, keyboard-only check for
    the leading A setting — 120 chosen pending results). All share the
    512px+full+LATENCY_PROF baseline (med 1.122 s, seq ~3505), demo 90 s ×
    cavebots+asteroid_capitalist. pytest 19/19.
- 2026-12-07: **Step 2.4 follow-up implemented: option pruning (l-a3), centre-dense
  click grid, cold-start warm-up, behaviour metrics. Flags default to current
  behaviour; kernels prepared, NOT pushed.** Findings that motivated it (l-a1-160 /
  l-a1-120 latprof): latency ~0.31 ms/token; at 120 options cavebots degenerated to
  `tap` 104/105 with 16 stuck recoveries; first real decision ~2.9 s (cold start);
  `idle%` was reconstructed from option names and read ~100% by construction.
  - `GGA_PRUNE=1` (default 0; mouse briefs only): keeps `hold` for brief keys +
    BASE_KEYS, but emits `tap`/`burst` only for keys the brief names. Verified on
    real briefs: asteroid @120 clicks 15→23, @160 55→63; cavebots @160 19→37;
    keyboard-only briefs byte-identical.
  - `GGA_GRID_STYLE=centre` (default uniform): plain click grid = ~40% coarse
    uniform full-screen + ~60% finer grid over [0.15, 0.85]^2, deduped on the
    rounded label, never exceeds max_slots, all specs validate.
  - `GGA_WARMUP=1` (default on): `DrexPolicy.warmup()` runs two dummy
    `model.predict` passes at Agent construction — blank frame at
    IMAGE_MAX_SIDE, FRAMES+1 images, ~40 and ~120 synthetic options in real label
    formats — wrapped in try/except (failure never blocks startup); wall time +
    both forward times go to the agent log (`event='warmup'` telemetry record +
    stdout line).
  - Behaviour metrics (`scripts/behaviour_metrics.py`, wired into
    `summarize_runs.py` + `eval_local.py`, approx idle% kept as informational):
    decisions/min, distinct options, top-option share, longest repeat streak,
    A-B-A-B alternation score, stuck recoveries/min, refused, and click_effect
    (% of clicks whose obs hash changed ~1 s later — "did the click do anything").
    `LOOP?` flag when alternation > 0.8 or top share > 0.9 over >= 40 decisions.
  - Exit criterion updated: **no LOOP? flag, stuck recoveries <= baseline,
    median latency < ~0.5 s** (idle% criterion retired — it measured option
    semantics, not behaviour).
  - `scripts/grid_vs_button.py` — min button guaranteed to contain a click point
    at 1600x1000 (worst case = outer region, governed by the coarsest full-screen
    grid):

    | options N | uniform cell px | guaranteed button px | centre: coarse cell | centre fine cell | centre guaranteed button |
    |---|---|---|---|---|---|
    | 90  | 160.0 x 111.1 | 160 x 111 | 266.7 x 166.7 | 124.4 x 116.7 | 267 x 167 |
    | 120 | 106.7 x 125.0 | 107 x 125 | 200.0 x 166.7 |  93.3 x 116.7 | 200 x 167 |
    | 160 | 100.0 x 100.0 | 100 x 100 | 200.0 x 125.0 |  93.3 x  87.5 | 200 x 125 |
    | 255 |  94.1 x  66.7 |  94 x  67 |  94.1 x 166.7 |  65.9 x  77.8 |  94 x 167 |

    Read: uniform grids already guarantee ~100–160 px buttons at N<=160; centre
    trades edge coverage for centre density (fine cells ~66–124 px inside the
    middle 70%) at the cost of a *larger* guaranteed button (~167–267 px) because
    the coarse outer grid is what bounds worst-case coverage.
  - Kernels prepared, NOT pushed (same 512px+LATENCY_PROF baseline, demo 90 s ×
    cavebots+asteroid_capitalist, warm-up ON): `gga-l-a3-120` (MAX_OPTIONS=120 +
    PRUNE), `gga-l-a3c-120` (+ GRID_STYLE=centre), `gga-l-a3c-90` (90 + prune +
    centre). Compare vs l-a1-120 on median + first-3-decision latency, behaviour
    metrics, stuck recoveries. pytest 28/28.
- 2026-12-07: **Phase 2.5 implemented: anti-repeat + wait limiter, click-sweep
  menu recovery, testbed kernels. All flags default OFF = current behaviour;
  kernels prepared, NOT pushed.** Motivation (replay analysis 2026-12-07):
  Drex's failures on the 4 public games are repetition loops, not infra —
  blarglike `tap a` 78% of turns, cavebots same click x123, off_line `wait` x270;
  the cavebots stuck cycle bypasses the policy entirely (is_stuck -> _recover)
  so no policy-side fix reaches it.
  - `GGA_ANTIREPEAT=1` (default 0): `src/gga_agent/guard.py` AntiRepeat keeps a
    24-decision ring (option, type, next-frame delta, stuck flag). Bans via the
    existing `ctx['bad']` refusal mask: (a) same option >= GGA_REPEAT_N(5)
    consecutive picks with mean frame delta < GGA_REPEAT_EPS(1.5); (b) one
    option >= 70% of last 20 decisions with >= 3 stuck flags; (c) wait limiter —
    `wait` >= GGA_WAIT_SHARE(0.40) of last GGA_WAIT_WINDOW(20) decisions while
    action-type options exist and non-wait deltas are not ~0 (turn-based/brief-
    says-wait suppression). Ban TTL GGA_BAN_TURNS(6), doubling per re-trigger to
    GGA_BAN_MAX(40), halved on frame delta > GGA_BAN_DECAY_EPS(8.0); never
    leaves < GGA_MIN_OPTIONS(8) unmasked; `wait` is never banned permanently
    (frame-change decay + expiry). After >= 3 stuck-flagged decisions, with
    probability GGA_EXPLORE_P(0.25) picks uniformly from a brief-derived pool
    (named keys' hold/tap + centre 3x3 click cells + Space/Enter), RNG seeded
    by GGA_SEED. Every ban/skip/decay/explore event -> agent jsonl `event='guard'`.
  - `GGA_RECOVERY=1` (default 0): MenuRecovery in guard.py, integrated into the
    existing `_recover` path (one recovery path). Detects (i) static screen
    (delta < threshold 4 turns) and (ii) A,B,A,B perceptual-hash bounce over
    >= 6 turns — no game knowledge. Script one action/turn: remembered winner
    -> brief_actions() parse (press R / any key / OK / continue / play|start ->
    centre+upper/lower-centre clicks) -> 12x8 uniform sweep centre-out skipping
    outer 3% -> Enter/Space/Escape. Stops at first substantial change that does
    not revert to the pre-action hash; remembers the winning action per game
    (reset on new game), cooldown >= 20 turns, hands back to the model after 3
    consecutive dry fires (logged `recovery_handback`).
  - Telemetry (always on, no flag): every decision record now carries
    `opt_type` (hold/tap/burst/click/aim/hover/right click/wait/recover/opener/
    explore/skip), `n_options`, `prompt_tokens` (when available), and
    `frame_delta` when a guard flag is on; one `event='options'` record per game
    with the prompt's option counts by type.
  - Metrics: `scripts/behaviour_metrics.py::extended_metrics` +
    `summarize_runs.py --agent-logs DIR` + `scripts/compare_runs.py` — per game:
    decisions/min, distinct options, top-3 shares, top share, longest streak,
    alternation, wait share, stuck/min, refused, ban/wait-ban/ban-skip counts,
    explore count, recovery fires/success/handback, option counts by type, mean
    frame delta after click decisions, first-3 + median latency, LOOP? flag
    (alternation > 0.8 or top share > 0.9 over >= 40 decisions).
  - Menu-coverage check (`scripts/menu_coverage.py`, report only): builds the
    option list at caps 255/160/120/90 x prune 0/1 and tests a click cell within
    6% of the brief's named button. Headline result: **cavebots has ZERO plain
    click options at caps 120 and 90** (pre-grid options alone = 141 > cap, so
    _trim_to_cap drops the whole click family) — the PLAY button is unreachable,
    which explains the identical stuck cycle in every capped run. At 160 only
    19 click cells remain but one lands on PLAY. Proposed (NOT implemented):
    guarantee a minimum plain-click grid (the 6x4 menu floor) before spending
    slots on mouse macros, or always include cells on brief-named buttons.
    tb_lanedef covered at all caps; tb_arena covered except cap 90 (and one
    prune=255 edge); blarglike/off_line/tb_roguelike are keyboard menus (n/a);
    asteroid_capitalist button location unknown (minified bundle).
  - Testbed kernels prepared (NOT pushed): `kaggle/tb-drex-{base,prune,new}_push`
    (build_notebook.py --harness-input gga-testbed --demo-video --demo-seconds
    120, all 19 testbed games, 512px) + `kaggle/tb-gemma_push` (unmodified Gemma
    4 31B starter path, same game list, MINUTES=2). Dataset folder
    `kaggle/tb_dataset/gga-testbed/` built by `scripts/package_testbed.py`
    (games.json + gga/ harness + assets/, 717 files ~59 MB). Licences: all 16
    third-party bundles permissive (MIT/BSD/WTFPL/GPLv3; boulderdash MIT per
    upstream README — no LICENSE file shipped); 3 tb_ games original. Optional
    `score_js` + provisional `scoring` added for tb_roguelike/tb_lanedef/
    tb_arena; `scripts/score_shim/usercustomize.py` (on eval_local's PYTHONPATH)
    registers local score readers — verified end-to-end on tb_arena
    (get_score returns a reading). On Kaggle the official kit's readers are
    withheld and the harness cannot be modified, so kernel scores come from
    screenshots/video + behaviour metrics only.
  - Exit criterion for the tb comparison: on the 4 public games and the
    testbed, no LOOP? flag; stuck recoveries/min not higher than tb_drex_base;
    tb_drex_new at least matching tb_drex_base on progress/score where scores
    exist; median + first-3-decision latency not worse than the exp2/512px
    baseline. CLOSED experiments (do not revisit): GGA_GRID_STYLE=centre
    (collapses aimed clicks to click 50% 50%/wait, alternation 0.98),
    compact labels (small latency gain, 5.15 s cold start), burst-auto as a
    latency fix.
