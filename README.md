# GGA workspace (Generalist Gaming Agent)

Python workspace to build, test and ship an agent for the Kaggle GGA competition. Cleaned up for Phase 3 onward
(dual-system: fast Drex decision loop + async VLM planner).

## Layout
```
agent.py                 local shim: `--agent agent.py` loads src/gga_agent
src/gga_agent/
  agent.py               Agent.step(): boundary detect -> refusals -> opener | stuck recovery | guard | policy -> Action
  action_space.py        per-game option builder (<=255): keys, combos, right-click, aim+hold, hover+key, click grid, macros
  guard.py               anti-repeat, wait limiter, menu/restart recovery (flags in config.py)
  stuck.py               frozen-screen detector + safe recovery order
  game_state.py          new-game / reload detection (harness rules)
  policies/              scripted (local, no GPU) | drex / drexfast (Kaggle, uses notebook `model`) - add the planner here
  telemetry.py           one JSON line per decision -> agent_logs/
  config.py              every knob via GGA_* env vars
scripts/                 run_local, drive_local, eval_local, compare_runs, summarize_runs, check_actions,
                         behaviour_metrics, menu_coverage, package_testbed, push_pending.sh, score_shim/
tests/                   pytest (needs the dataset harness, see below)
testbed/                 19 unseen games + gga harness copy (generalisation check; see testbed/games.json)
kaggle/                  build_notebook.py, build_tb_kernels.sh, tb_games.txt
                         starter/ llm_starter/ drex_model/   reference notebooks + Drex model code
                         drex_starter/ replay_*_push/ tb-*_push/ l-a3-120_push/   prepared kernels (see TASKS.md)
experiments/             log.csv (one row per submission) + local eval JSON baselines
docs/                    phase2-findings.md (measured facts + decision log), plan and dataset spec (.docx)
replay-failure-labels.md Drex vs Gemma failure analysis that motivates Phase 3
TASKS.md                 pending work (Phase 3-6) and carried-over items
```
Finished one-off experiment kernels and outputs were removed; rebuild any of them with `kaggle/build_notebook.py` and
the env flags recorded in `experiments/log.csv` / `docs/phase2-findings.md`. Full history is in git.

## Setup
1. `python3.11+ -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`
2. Unzip `generalist-gaming-agent.zip` into `dataset/` (or `export GGA_DATASET=/path`). Tests and `check_actions.py` import the harness from it.
3. Browser: kit Chromium rev 1223 needs `playwright==1.60.0`:
   `pip install --no-index --no-deps --find-links dataset/kit/wheels playwright==1.60.0 --force-reinstall`, then
   `cp -r dataset/kit/browsers /tmp/browsers && chmod -R +x /tmp/browsers && export PLAYWRIGHT_BROWSERS_PATH=/tmp/browsers`.
4. `make test`, `make check`, `make local-1`, `make local-all`, `make summary`.

Local runs report no score (readers withheld): judge by video, `final.jpg`, refusal count and your own rubric.
Scores for the testbed come from Kaggle runs compared with `scripts/compare_runs.py`.

## Kaggle submission
1. `python kaggle/build_notebook.py [--env KEY=VALUE ...]` -> `kaggle/out/gga_submission.ipynb`.
2. Upload as a notebook with the competition + `nace-ai/drex-max` inputs, RTX Pro 6000, internet off. Save & Run All, Submit.
3. Log the row in `experiments/log.csv`.
Helper scripts read `PYTHON` / `KAGGLE` env vars instead of hardcoded paths.

## Phase 3 notes
- vLLM is not in the competition `kit/`: check what the Kaggle image offers before committing to the plan.
- Watch the 15-minute startup limit and VRAM sharing between Drex (27B) and any planner model.
- Drex failures are control-quality (key spam, repeated clicks, idling), not infra; see `replay-failure-labels.md`.
