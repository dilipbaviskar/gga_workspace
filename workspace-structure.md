# Workspace Structure

This repository is the Python workspace for the **Kaggle Generalist Gaming Agent (GGA) competition** — an agent that plays arbitrary browser games with a single policy. It supports local development/testing against the competition harness, packaging for Kaggle notebook submission, and experiment tracking.

## Root Files

| File | Purpose |
|---|---|
| `agent.py` | Local shim so `python -m gga.runner --agent agent.py` loads the `src/gga_agent` package. |
| `requirements.txt` | Dependencies: `playwright==1.60.0`, `pillow`, `numpy`, `fastapi`, `uvicorn`, `pytest`. |
| `Makefile` | Convenience targets: `test`, `check`, `local-1`, `local-all`, `summary`, `notebook`, `setup`. |
| `README.md` | Setup instructions, project layout, Kaggle submission workflow, Phase 3 notes. |
| `TASKS.md` | Pending work tracker — Phases 3–6 of the competition plan plus carried-over Phase 1–2 items. |
| `replay-failure-labels.md` | Drex vs. Gemma replay failure analysis motivating the Phase 3 dual-system design. |
| `poll_kaggle.py` | Polls `kaggle kernels status` for a kernel slug until COMPLETE/ERROR/CANCEL. |

## `src/gga_agent/` — The Agent (submission code)

This package is what gets shipped to Kaggle (copied into the submission notebook by `kaggle/build_notebook.py`).

- **`agent.py`** — `Agent` class implementing the harness contract. `Agent.step()` pipeline: game-boundary detection → refusal checks → opener handling | stuck recovery | guard | policy → emits an `Action`.
- **`action_space.py`** — Control-aware option builder producing ≤255 discrete options per step (keys, combos, right-click, aim+hold, hover+key, click grids, macros). Includes `parse_controls`, `build_options`, `to_action`.
- **`guard.py`** — Anti-repeat and wait-limiter guards plus menu/restart recovery (`AntiRepeat`, `MenuRecovery`). Both off by default, enabled via `GGA_ANTIREPEAT` / `GGA_RECOVERY`.
- **`stuck.py`** — Frozen-screen detector using 64×36 grayscale thumbnails (`StuckDetector`).
- **`game_state.py`** — `GameTracker` detects new-game/reload boundaries per harness rules.
- **`config.py`** — Central config; every tunable overridden via `GGA_*` environment variables.
- **`telemetry.py`** — Writes one JSON line per decision to `agent_logs/` — the basis of all offline comparison.
- **`policies/`** — Pluggable decision policies:
  - `base.py` — `Policy` protocol.
  - `scripted.py` — No-model fallback holding the first direction key named in the brief (runs locally without GPU).
  - `drex.py` — Drex Max (Nace.AI) decision model: one forward pass → probability per option.
  - `drex_fast.py` — Drex Max with kernel-level speed levers at model load (Phase 2 W4).
  - `__init__.py` — `make_policy()` factory.
  - (Phase 3 will add the async VLM planner here.)

## `testbed/` — Local Evaluation Harness

A copy of the competition harness plus **19 unseen open-source HTML5 games** for generalisation testing (`testbed/games.json`).

- **`gga/runner.py`** — Episode runner: launches gateway + supervised agent in separate processes, one game at a time; writes `run.json` and per-step records.
- **`gga/game.py`** — In-process `Game` class (evaluation-service side) with run deadline, frame counting, and observation history.
- **`gga/gateway.py`** — FastAPI HTTP gateway exposing the game over five routes for remote agents.
- **`gga/lockstep.py`** — Lockstep execution: every game (local and evaluation service) runs deterministically on the same frame cadence.
- **`gga/browser.py`** — One Chromium session per game in lockstep; page seeding for deterministic RNG; Xvfb/headless handling.
- **`gga/inputs.py`** — Input programs: desired keyboard/mouse-button/pointer states held per step.
- **`gga/state.py`** — Trusted game-state readers: scores come from the game's own code, never pixels.
- **`gga/scoring.py`** — Trusted scoring: raw metric → [0,1] per game → mean; run comparison and caveats.
- **`gga/replay.py`** — Replays recorded episodes.
- **`gga/protocol.py`** — Observation/Action protocol shared between agent and harness.
- **`gga/spec.py`** — Loads the data-driven game registry (`games.json`).
- **`gga/client.py`, `gga/agent_worker.py`** — Agent-side client/session plumbing.
- **`gga/assets/`** — Vendored open-source game files (Asteroids, Breakout, Tetris, chess, outrun, hextris, roulette, etc.) organized by genre.
- **`gga/readers/`** — Score readers withheld from the participant dataset.

## `scripts/` — Development & Evaluation Tools

- **`_env.py`** — Shared path setup locating the unzipped competition dataset and putting harness + agent package on `sys.path`.
- **`run_local.py`** — Thin wrapper over `python -m gga.runner` with paths/env preset.
- **`drive_local.py`** — In-process driver: `gga.game.Game` + `gga_agent.Agent` in one process.
- **`eval_local.py`** — Local eval suite: runs the agent on sample games and reports metrics.
- **`check_actions.py`** — Validates every option from the action-space builder against the harness's own checker.
- **`compare_runs.py`** — Compares agent runs on the testbed (Phase 2.5, E5).
- **`summarize_runs.py`** — Table of every episode: status, steps, score.
- **`behaviour_metrics.py`** — Per-game behaviour metrics from decision logs.
- **`menu_coverage.py`** — Read-only menu-coverage report (Part D).
- **`package_testbed.py`** — Packages the testbed as a private Kaggle dataset.
- **`push_pending.sh`** — Pushes prepared kernels/datasets to Kaggle.
- **`score_shim/usercustomize.py`** — `PYTHONPATH` shim enabling local testbed scoring.

## `tests/`

- **`conftest.py`** — Path setup via `scripts/_env.py`.
- **`test_agent.py`** — pytest suite covering action space, agent step logic, game-state tracking (requires the competition dataset harness on disk).

## `kaggle/` — Submission Packaging

- **`build_notebook.py`** — Builds `kaggle/out/gga_submission.ipynb` from the Drex Max starter's setup cell + this workspace's `src/gga_agent` package. Flags: `--env KEY=VALUE`, `--game`, `--demo-seconds`, `--no-serve`, `--harness-input`.
- **`build_tb_kernels.sh`** — Builds the four testbed kernels (tb-drex-base/prune/new, tb-gemma) with different `GGA_*` env flags.
- **`tb_games.txt`** — Game list for testbed kernels.
- **`starter/`** — Reference Drex Max starter notebook + kernel metadata.
- **`llm_starter/`** — Gemma-4-31B-on-Transformers starter notebook.
- **`drex_model/`** — Drex model metadata/requirements for the Kaggle model input.
- **`drex_starter/`** — Prepared Drex starter kernel.
- **`*_push/` directories** (`replay_drex_push`, `replay_gemma_push`, `l-a3-120_push`, `tb-drex-base_push`, `tb-drex-new_push`, `tb-drex-prune_push`, `tb-gemma_push`) — Prepared kernels ready for `kaggle kernels push`, each with `kernel-metadata.json` and `gga_submission.ipynb`.

## `experiments/`

- **`log.csv`** — One row per Kaggle submission (env flags, kernel, result).
- **`eval_*.json`** — Local evaluation baselines (testbed smoke/refetch/new3 runs).
- **`cavebots_floor/`** — Frame captures (`f_*.jpg`) and `choices.jsonl` decision logs from cavebots-floor experiments (on/off variants).
- **`log.csv`** — submission log referenced above.

## `dataset/`

Expected location for the unzipped competition dataset (`generalist-gaming-agent.zip`); currently only `README.md`. Tests and `check_actions.py` import the harness from it (override path with `GGA_DATASET`).

## `docs/`

- **`phase2-findings.md`** — Measured facts and decision log from Phase 2.
- **`GGA_Competition_Solution_Plan-v2.docx`**, **`generalist-gaming-agent-dataset-v2.docx`** — Competition plan and dataset spec (binary docs).

## `.github/modernize/`

Runtime agent-hooks for a modernization workflow (telemetry sender scripts, delegation guard). Not part of the agent itself.

## Data Flow Summary

```
Kaggle notebook (kaggle/out/gga_submission.ipynb)
  └─ src/gga_agent/Agent.step()  ──► policies (drex/drex_fast/scripted)
        ▲                                   │
        │ Observation (screenshot+brief)     ▼
   harness protocol ◄── testbed/gga (runner → gateway → game → browser/lockstep)
        │
        ▼
   scripts/* + tests/ validate locally; experiments/log.csv tracks submissions
```
