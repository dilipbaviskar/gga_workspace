# Step-by-Step Execution
---

## Part 1 — Baseline submission & Drex policy check (next-step.md)

Your next step is to submit the unmodified Drex Max starter as a baseline, and to run the workspace's Drex policy only on Kaggle, where the model exists. Nothing else in the workspace has been tested against the real model, so the baseline is the first real measurement.

export KAGGLE_CONFIG_DIR=/mnt/c/Users/dilip.DBAVISKA/.kaggle; /mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe models get nace-ai/drex-max 2>&1 | grep -E
 │   '"slug"|"framework"|"versionNumber"|"url"' | head -40

 mkdir -p kaggle/baseline_push && cp kaggle/starter/gga-starter-drex-max-decision-model.ipynb kaggle/baseline_push/ && ls kaggle/baseline_push
 │ gga-starter-drex-max-decision-model.ipynb

Step 1: Get the inputs attached (today)

Unzip generalist-gaming-agent.zip into dataset/ in the workspace, so the path matches the README.
On Kaggle, attach the competition data and nace-ai/drex-max to a notebook. Confirm the notebook can find readout.safetensors; the starter's setup cell fails without it.

Step 2: Submit the baseline

Run the starter notebook unmodified with Save & Run All, then submit that version.
Record in experiments/log.csv: public score, startup minutes, and median decision latency from the notebook's printed summary.
This number is your reference. Every later change has to beat it on the public leaderboard.

Step 3: Check the Drex policy on Kaggle, before any submission

Build the workspace notebook with python kaggle/build_notebook.py --demo-seconds 30 and run it live on one game with GGA_POLICY=drex.
Confirm three things:
The policy actually runs. The workspace looks up model in __main__, and the starter's from __main__ import Agent suggests the server shares that process. Check the agent log to see whether it printed policy=drex.
Median latency stays well under 200 ms. A slower reply lands late and the game moves on without it.
Drex picks the new option names (right-click, aim-and-hold, hover-then-press) and not only the starter's keys and clicks. Check the choice counts in the telemetry.

Step 4: Test one change at a time, using the four public games

Compare the workspace against the baseline, one variable at a time, using the GGA_* settings: opener on or off, stuck recovery on or off, and the new option set on or off.
Local runs give no score, so judge them by video, refusal counts and whether the agent gets stuck. Only the Kaggle public leaderboard gives a score.

Step 5: Budget your submissions

A full run plays 32 games of 10 minutes each, about 5.3 hours of game time, and the leaderboard update takes about 6 hours. At most one or two useful submissions a day is realistic.
Keep the 9-hour notebook limit in mind, and keep startup under 15 minutes.

Step 6: Plan the final choice

Only the private leaderboard, which uses 16 games you can't see, decides the ranking. Public scores are a weak guide.
Pick your two final submissions by a robust rule: choose the agent that does well across all games and never stalls, not the one with the highest public number.
Deadlines: team merger Feb 22, 2027; final submission Mar 1, 2027.

What I would not do yet: add a larger vision-language planner or multi-image input. The model's input format is unverified, and a slow planner can fail the real-time loop. Get the baseline and the Drex path working first.

---

## Part 2 — Step 3: Check the Drex policy on Kaggle, before any submission

Goal: build the workspace notebook with `python kaggle/build_notebook.py --demo-seconds 30`, run it live on
one game with `GGA_POLICY=drex`, and confirm three things:

1. **The policy actually runs** — agent log shows `policy=drex` (the `model` lookup in `__main__` works).
2. **Median latency stays well under 200 ms** — a slower reply lands late; the game moves on without it.
3. **Drex picks the new option names** — `right click`, `aim and hold left button`, `hover … then press` —
   not only the starter's keys and clicks. Check the choice counts in the telemetry.

This is a pre-submission check: the notebook is NOT submitted to the competition.

---

## Prerequisite evaluation

Traced path: `kaggle/build_notebook.py` -> generated notebook -> `Agent.step` -> `DrexPolicy` -> `model` in
`__main__` -> telemetry out.

### Verified OK

| Prerequisite | Status |
|---|---|
| `model` exists in notebook `__main__` | Setup cell (reused verbatim from starter) ends with `model = DecisionModel(weights)` — a top-level assignment in the kernel's `__main__` |
| `__main__` lookup works on the **serve** path | `GGAInferenceServer._load_agent()` execs `agent.py` via `importlib` **in the same process** (`dataset/kaggle_evaluation/gga/gga_inference_server.py`), so `sys.modules['__main__']` is still the notebook kernel — `DrexPolicy.from_main()` will find `model` |
| `model.predict` API matches | Starter calls `model.predict([{'state','question','images':[frame]}])`; `DrexPolicy.choose` uses the identical shape |
| Option count <= 255 | Verified locally: cavebots=207, asteroid_capitalist=255 (at cap, truncated safely), blarglike/off_line small |
| Telemetry is retrievable | `agent_logs/*.jsonl` lands under cwd (`/kaggle/working`) -> downloadable via `kaggle kernels output` |
| Local test tooling | Windows Python 3.13 has pytest/playwright/PIL/numpy — `pytest tests` runs locally |

### Gaps found — these block a meaningful Step 3 as literally specified

1. **Demo game is hardcoded to `off_line`, which has zero new-style options.** `build_options` run locally
   on all 4 briefs:
   - `off_line`: 65 opts — only wait/keys/click. **Cannot** verify right-click / aim-and-hold / hover-then-press.
   - `cavebots`: 207 opts incl. **30 `right click` + 48 `hover … then press`** — covers 2 of 3 families.
   - `asteroid_capitalist`: 255 opts incl. **48 `aim and hold left button`** — the only game with that family.
   - No single game exercises all three -> need a multi-game demo.

   Gap 1 — off_line demo can't exercise new-style options Fix: extend  build_notebook.py  with a  --game  arg (comma-separated) so the demo cell loops over games — e.g.  --game cavebots,asteroid_capitalist . One  Agent instance across games matches the real contract ( GameTracker  already handles boundaries). cavebots covers  right click  +  hover … then press , asteroid_capitalist covers  aim and hold left button  — no single game has all three families.


2. **`GGA_POLICY=drex` can't be forced.** `build_notebook.py` emits `os.environ.setdefault('GGA_POLICY', 'auto')`
   — and `auto` *silently falls back to ScriptedPolicy* if the `model` lookup fails
   (`src/gga_agent/policies/__init__.py`). That would make the "policy actually runs" check meaningless.
   GGA_POLICY=drex  can't be forced Fix: add a repeatable  --env KEY=VALUE  flag that emits  os.environ['K']='V'  before the existing  setdefault  lines and before  import gga_agent.agent  (config reads env at import time, so ordering is load-bearing). Passing  --env GGA_POLICY=drex  then makes  make_policy  either return DrexPolicy or raise  RuntimeError  at load — a silent  auto  fallback to ScriptedPolicy becomes impossible.

3. **`policy=drex` proof is stdout-only.** The `[gga_agent] policy=drex` print goes to cell output, which the
   CLI can't download. Telemetry records don't carry the policy name — verification from files alone is
   impossible.
   policy=drex  proof is stdout-only Fix: one-line change in  agent.py  — add  policy=self.policy.name  to the  tel.write(...)  record, so verification is file-based from downloaded  agent_logs/*.jsonl .

4. **Latency field includes the reply sleep** — fine at `GGA_REPLY_SECONDS=0` (pure decision time); the
   median must be computed from `latency` in the jsonl, not from cell output.
   latency includes reply sleep Not a code gap: analyze  latency  from the jsonl with  GGA_REPLY_SECONDS=0  (pass  --env GGA_REPLY_SECONDS=0 ), giving pure decision time. Compute median/p95 locally, target < 0.2 s.
    Then:  pytest tests , build the notebook,  kaggle kernels push  a new  gga-drex-check  kernel (not a submission), poll status, download  agent_logs/*.jsonl , verify the three checks (policy=drex in every record, median latency <200ms, nonzero new-style option counts), and log the result in  experiments/log.csv .



======================================================================================
## STEP-3 Implementation plan
======================================================================================

### Phase A — local changes (~15 min)

1. **`kaggle/build_notebook.py`** — three additions:
   - `--game` arg accepting a comma-separated list (default `off_line`); demo cell loops over games, one
     `Agent` instance across all (matches the real one-agent-all-games contract; `GameTracker` already
     handles boundaries).
   - `--env KEY=VALUE` (repeatable) -> emits `os.environ['K']='V'` **before** the existing `setdefault`
     lines and before `import gga_agent.agent` (config reads env at import time — ordering is load-bearing).
   - Keep `--demo-seconds` / `--reply-seconds` as-is.
2. **`src/gga_agent/agent.py`** — add `policy=self.policy.name` to the `tel.write(...)` record (one line;
   makes the policy check file-based).
3. **Verify locally**: `D:\tools\Python\3_13_9\python.exe -m pytest tests -q` from the workspace, then build:

   ```
   python kaggle/build_notebook.py --demo-seconds 30 --game cavebots,asteroid_capitalist \
       --env GGA_POLICY=drex --env GGA_AGENT_LOG_DIR=/kaggle/working/agent_logs
   ```

   Absolute log dir removes cwd ambiguity. Two games ~= setup ~3-8 min + ~2.5 min play — fine for a test
   notebook (the 15-min startup budget only matters for submissions).

### Phase B — push to Kaggle (~2 min + run)

4. Create `kaggle/drex_check_push/` with the built ipynb + `kernel-metadata.json` — new slug
   `dilipbdilipb/gga-drex-check`, same sources as baseline (`competition_sources: generalist-gaming-agent`,
   `model_sources: nace-ai/drex-max/Transformers/v1/1`), `NvidiaRtxPro6000`, internet off, private.
5. `kaggle kernels push` -> poll `kernels status` until COMPLETE or ERROR. **If `GGA_POLICY=drex` and the
   `__main__` lookup fails, `Agent()` raises at load -> kernel goes ERROR — that itself is the answer to
   check #1.**

### Phase C — verify the three checks (~5 min)

6. `kaggle kernels output` -> download `agent_logs/*.jsonl`, then analyze locally:
   - **Policy ran**: every record has `policy: "drex"`; choices show Drex-style diversity (scripted can only
     ever emit `hold ArrowRight/d/Space/ArrowUp/wait` — a distinct signature).
   - **Latency**: median and p95 of `latency` < 0.2 s.
   - **New options**: count records whose `choice` starts with `right click`, `hover `, `aim and hold` —
     expect nonzero on cavebots (rclick/hoverkey) and asteroid_capitalist (aimhold). Note: Drex *choosing*
     them proves the names work; Drex *never* choosing them is inconclusive (it's a 207-way softmax) —
     presence is the signal, absence is not failure.
   - Sanity: no skip-storms, `last_ok` mostly true, run reached terminal.

### Phase D — record

7. Report results; append a row to `experiments/log.csv` marked as a pre-submission check (no public score).
   **Do not submit this version** — it's a test, and submissions are limited to 5/day with ~6h leaderboard lag.

### Risks

- RTX Pro 6000 queue contention (reported on the forums) — poll patiently.
- If median latency lands >200 ms, that's a real finding for Step 4 (levers: `GGA_IMAGE_MAX_SIDE`, option
  count), not a bug in this test.
- `build_notebook.py` changes are additive — baseline reproducibility unaffected.

---

## Part 3 — Step 4: A/B test the workspace agent against the baseline, one variable at a time

Goal: get a public-leaderboard score for the workspace agent (Drex policy + gga_agent package), then
isolate which of our changes help or hurt — opener, stuck recovery, the new option set, and latency —
using the minimum number of submissions. Every result goes in `experiments/log.csv`.

Context from Step 3 (kernel `gga-drex-check` v2, COMPLETE):

- `policy=drex` verified end-to-end; Drex picks new-style options (`aim and hold left button` x18 on
  asteroid_capitalist).
- **Median decision latency 0.896 s, p95 1.07 s** vs the 200 ms grid cadence (`CADENCE=4` @ 20 fps,
  `dataset/gga/lockstep.py`). Late replies are never dropped but take effect points late, so every
  decision is ~4-5 grid points stale. This is a constant handicap on EVERY submission until fixed.
- 0 refused actions, no skip storms in the 60-turn demo.

Hard constraints (from next-step.md + observed):

- 5 submissions/day, ~6 h leaderboard lag, 32 games x 10 min ≈ 5.3 h eval per submission → realistically
  **1-2 submissions/day**. The experiment budget below assumes ~5 submissions total.
- Notebook startup must stay < 15 min; 9 h notebook limit. Our package adds seconds, fine.
- Only the public LB gives a score; telemetry (refusals, stuck, latency, choices) is downloadable
  post-run via `kaggle kernels output` for diagnosis — but only for kernel runs, see Gap 3.
- Local runs exercise the pipeline (scripted policy) but NOT Drex — weights exist only on Kaggle.
  Local judgment is limited to video/refusals/stuck on `GGA_POLICY=scripted`.

---

## Prerequisite evaluation

Traced path: `kaggle/build_notebook.py --env ...` -> notebook -> competition eval -> 32-game run ->
public LB + `agent_logs/*.jsonl` output.

### Verified OK

| Prerequisite | Status |
|---|---|
| `GGA_OPENER`, `GGA_STUCK` toggles | Exist in `config.py`; `--env` forces them per build (ordering verified on Kaggle) |
| Telemetry per decision | `policy`, `choice`, `latency`, `last_ok`, `stuck`, `n_bad` all in jsonl — enough to diagnose a submission post-hoc |
| Option counts <= 255 | Verified all 4 briefs (asteroid_capitalist at cap) |
| Baseline reference | sub-59336116 submitted 2026-12-04 ~06:48 UTC; score should be on the LB now — collect it FIRST |
| Submission mechanics for code comps | Starter was submitted via UI ("Save & Run All" then Submit). See Gap 3 — confirm whether `kaggle competitions submit` works for this comp or the UI step is manual |

### Gaps found — these shape the plan

1. **No "new option set on/off" toggle.** `build_options` always emits the full control-aware set
   (rclick/aimhold/hoverkey + big click grid). next-step.md's third variable needs a basic mode
   approximating the starter's KEYS+15x13 grid. -> Add `GGA_OPTIONS=full|basic` (config + build_options
   arg). ~30 lines + tests.
2. **Latency is a confound AND a lever.** 0.896 s median is shared by every workspace variant, so A/B
   comparisons stay valid — but the absolute score pays ~4-5 stale grid points per decision. Treat
   latency reduction as its own experiment (Exp 2 below), not a footnote.
3. **Telemetry retrieval on submissions is unverified.** `agent_logs/` landed in kernel output for the
   demo run; whether competition submissions expose `/kaggle/working` output the same way is unknown.
   If not, diagnosis relies on LB score + the notebook's own printed summary only. Test on Exp 1.
4. **No local Drex.** `model` exists only on Kaggle. All Drex-quality judgments require submissions;
   local runs only sanity-check the pipeline (scripted).



======================================================================================
## STEP-4 Implementation plan
======================================================================================
### Phase A — local changes (~45 min)

1. **`src/gga_agent/config.py`** — add `OPTIONS = os.environ.get('GGA_OPTIONS', 'full')` (`full|basic`).
2. **`src/gga_agent/action_space.py`** — `build_options(text, w, h, max_slots, mode='full')`:
   `basic` = starter-equivalent: `wait` + hold-keys for parsed+base keys + a ~15x13-ish click grid,
   no rclick/aimhold/hoverkey, no combos. Keep `to_action` unchanged (spec kinds already handled).
3. **`src/gga_agent/agent.py`** — pass `config.OPTIONS` into `build_options`.
4. **`tests/`** — add: basic mode emits no `right click`/`aim and hold`/`hover` names; option count
   <= 255 on all 4 briefs in both modes; `GGA_OPTIONS` env override works.
5. **Verify**: `pytest tests -q`, then dry-build notebooks for each planned env combo (no push).
6. **Collect baseline score** from the LB (sub-59336116) and record in `experiments/log.csv`.

### Phase B — Exp 1: first workspace submission (~submit + ~12 h)

7. Build: `--demo-seconds 0` (submission: demo cell OFF, it counts toward startup) with
   `--env GGA_POLICY=drex --env GGA_REPLY_SECONDS=0` — everything else default (opener+stuck+full
   options ON). This is the "workspace full" reference point.
8. Push kernel, let it COMPLETE (verify `policy=drex` in output jsonl as a smoke check), then submit
   that version to the competition (UI or API — resolve Gap 3 mechanics first).
9. On LB update: record score + download `agent_logs` if exposed; compute refusal/stuck/latency stats.

### Phase C — one-variable experiments (~1/day, in priority order)

Each is a single `--env` delta vs Exp 1, one submission each:

| Exp | Delta | Hypothesis |
|---|---|---|
| 2 | `GGA_IMAGE_MAX_SIDE=512` (or 384) | latency ~0.9 s -> ~0.5 s; more grid points per decision, better scores if latency-bound |
| 3 | `GGA_OPENER=0` | opener clicks may fire useless inputs on games that don't need them |
| 4 | `GGA_STUCK=0` | recovery inputs may interrupt games that only look stuck |
| 5 | `GGA_OPTIONS=basic` | isolates whether new-style options help or just add softmax noise |

Rules:
- Never change two variables between submissions.
- If Exp 2 shows latency is NOT the binding constraint (score flat), deprioritize further latency work.
- After each result: keep the winner, update `experiments/log.csv`, re-rank remaining experiments.
- Optional Exp 6 (only if budget remains): combine the two best deltas to check for interaction.

### Phase D — record & decide

10. After ~4-5 submissions: pick the config with the best public score that also shows clean telemetry
    (low refusals, no stuck storms, all games reached terminal). That becomes the Step-5/6 candidate;
    final selection still follows the "robust across all games" rule from next-step.md.

---

## Risks

- **Submission mechanics**: if `kaggle competitions submit` doesn't support this comp, every submission
  is a manual UI step — build the ipynb, push, wait COMPLETE, click Submit. Budget human time for it.
- **Telemetry may not ship with submissions** — then per-game diagnosis is impossible and decisions
  rest on LB + printed summary only. Mitigation: the demo-check kernel already proved the pipeline;
  keep one `--demo-seconds 30` variant in back pocket if a submission's score is anomalous.
- **5.3 h eval + 6 h lag** means a bad experiment costs ~a day. The priority order above front-loads
  the highest-expected-value test (latency) second, not last.
- **Non-repeatability**: lockstep doc says scores vary with reply latency; treat small LB deltas
  (< ~0.05) as noise, not signal.
- `basic` mode is an approximation of the starter's option set, not identical — interpret Exp 5 as
  "simple vs rich options", not a perfect starter clone (the real baseline score already covers that).

---

## Step 1.4 — unseen-game testbed (status, 2026-12-06)

Testbed now has **19 games** (`testbed/games.json` + `testbed/assets/`, assets gitignored). Genre counts:
Action 4, Arcade 4, Puzzle 4, Platformer 2, Strategy 2, Racing 1, Simulation 1, Adventure 1.
Added 2026-12-06: `tb_roguelike` (Adventure/Battery Dungeon), `tb_lanedef` (Strategy/Lane Defense,
viewport 1600x900 honored via per-game `viewport` in spec.py), `tb_arena` (Action/Arena Gunner).
All three smoke-tested ok through `eval_local.py --root testbed` (scripted policy, 0 refused).

Still open: the real competition genre list is only partially known (4 of ~10 confirmed from
`dataset/games.json`: Action, Adventure, Strategy, Racing — the other genres come from the 16 hidden
Private LB games). Remaining coverage gaps: games for the unknown genres and a second Racing title,
plus a real Drex run on the testbed via Kaggle (only the scripted policy has run so far).
