# Step 3: Check the Drex policy on Kaggle, before any submission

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

2. **`GGA_POLICY=drex` can't be forced.** `build_notebook.py` emits `os.environ.setdefault('GGA_POLICY', 'auto')`
   — and `auto` *silently falls back to ScriptedPolicy* if the `model` lookup fails
   (`src/gga_agent/policies/__init__.py`). That would make the "policy actually runs" check meaningless.

3. **`policy=drex` proof is stdout-only.** The `[gga_agent] policy=drex` print goes to cell output, which the
   CLI can't download. Telemetry records don't carry the policy name — verification from files alone is
   impossible.

4. **Latency field includes the reply sleep** — fine at `GGA_REPLY_SECONDS=0` (pure decision time); the
   median must be computed from `latency` in the jsonl, not from cell output.

---

## Implementation plan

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
