# GGA workspace (Generalist Gaming Agent)

Python workspace to build, test and ship an agent for the Kaggle GGA competition. Verified against the
competition harness (`gga/`), the Drex Max starter notebook and the dataset spec.

## Layout
```
agent.py                    local shim: `--agent agent.py` loads src/gga_agent
src/gga_agent/
  agent.py                  Agent.step(): boundary detect -> refusals -> opener | stuck recovery | policy -> Action
  action_space.py           per-game option builder (<=255): keys, combos, right-click, aim+hold-mouse, hover+key, click grid
  game_state.py             new-game / reload detection (harness rules)
  stuck.py                  frozen-screen detector + safe recovery order (no edge clicks)
  policies/                 scripted (no GPU, local) | drex (Kaggle, uses notebook `model`) - add your own here
  telemetry.py              one JSON line per decision -> agent_logs/
  config.py                 all knobs via GGA_* env vars
scripts/   check_actions.py  run_local.py  summarize_runs.py
tests/     pytest (6 tests: parsing, tracker, refusal masking, exception safety, fake Drex)
kaggle/    build_notebook.py -> kaggle/out/gga_submission.ipynb (starter setup cell + this package)
experiments/log.csv         one row per submission
dataset/                    unzip generalist-gaming-agent.zip here
```

## Day-1 setup
1. `python3.11+ -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`
2. Unzip `generalist-gaming-agent.zip` into `dataset/` (or `export GGA_DATASET=/path`).
3. Browser: the dataset's `kit/browsers` has Chromium **rev 1223**; the pip package must match the kit wheel:
   `pip install --no-index --find-links dataset/kit/wheels playwright==1.60.0` then
   `cp -r dataset/kit/browsers /tmp/browsers && chmod -R +x /tmp/browsers && export PLAYWRIGHT_BROWSERS_PATH=/tmp/browsers`
   (a newer Playwright wants a different Chromium and crashes at launch; `playwright install chromium` also works
   if you have internet). On a display-less Linux box without GPU libs you may need the `.deb`s in `dataset/kit/debs`.
4. `make test` and `make check` (no browser needed).
5. `make local-1` -> one 1-minute game through the real harness. `make local-all` -> all 4 sample games.
   Each game takes ~1 min of load + game time; the run dir is `dataset/runs/<stamp>_<agent>/<game>/`.
6. `make summary` -> table of episodes. Local runs report **no score** (readers withheld): judge by video
   (`video/*.webm`), `final.jpg`, refusal count and your own rubric (dollars / floor x nutrients / survival s / time on line).

## Kaggle submission
1. `python kaggle/build_notebook.py` (add `--demo-seconds 30` only to watch a game; it counts toward the 15-min startup).
2. Upload `kaggle/out/gga_submission.ipynb` as a Kaggle notebook. Inputs: the competition + `nace-ai/drex-max`.
   Accelerator RTX Pro 6000, Internet off. Save & Run All, then Submit. Score appears ~6 h later.
3. Log the row in `experiments/log.csv` (startup minutes, median/p95 latency from `agent_logs`, refusals).

## What is verified vs. still to check
Verified here: option space is accepted by `gga.protocol.validate` for the 4 briefs; tests pass; the agent plays
real games through `gga.runner` (off_line, asteroid_capitalist ran end to end with the scripted policy).
NOT verified (needs Kaggle/GPU): DrexPolicy against the real model, Drex latency, whether Drex generalises to the
new option labels (right click / aim and hold / hover then press), startup time, multi-image input.
First Kaggle experiment: run the notebook as built vs. the unmodified starter and compare public LB + latency.

## Next steps (plan phases)
1. Submit the unmodified starter (baseline), then this workspace's notebook with defaults.
2. Ablate one change at a time via env vars: `GGA_REPLY_SECONDS` (0 vs 1.25), `GGA_OPENER`, `GGA_STUCK`.
3. Read `drex_max/model.py` in the model input to learn if several images are accepted; if yes add a policy using
   `obs.history`/`obs.frames`.
4. Only then consider a slower VLM planner (vLLM is NOT in `kit/`; check what the Kaggle image has).
