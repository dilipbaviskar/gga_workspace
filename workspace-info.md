# GGA Python Workspace: Status Report

I built the Python workspace, `gga_workspace.zip`. It passes its own checks, but I have not run it against the real Drex Max model, and I have not yet written the revised plan document.

## What was tested

- All 6 unit tests pass.
- Every option the action builder produces passes the competition's own `gga.protocol.validate`, for the 4 sample games and 3 made-up briefs.
- The agent played two sample games end to end through the real harness. `off_line` ran 74 steps and `asteroid_capitalist` ran 71, both using the no-GPU fallback policy.
- A 4-game run was cut off by my own timeout at `blarglike`, so that game and `cavebots` were not tested.
- The notebook builder writes a valid notebook. I ran its package cell in a temp folder, and the generated cells parse.

## What's in the zip

`src/gga_agent/` is the agent package:

- **Per-game options.** It builds the action options from each game's brief. That includes right-click, aim-and-hold-left-button and hover-then-press, which the starter's keys-plus-left-click setup cannot do.
- **Boundary detection.** It detects new games and game reloads using the harness's own rules.
- **Refusals.** It stops repeating any action the harness refused.
- **Stuck screens.** It recovers from frozen screens using centre clicks and keys only.
- **Error handling.** An error returns `skip` and is logged.
- **Policies.** There is a scripted policy for local runs and a Drex policy for Kaggle.

Other parts of the workspace:

- `scripts/` contains `run_local.py`, `summarize_runs.py` and `check_actions.py`, plus a `Makefile` and a pytest suite.
- `kaggle/build_notebook.py` builds a submission notebook from your starter's setup cell plus this package.
- `experiments/log.csv` is a one-row-per-submission log. The README has the day-1 setup.

## Things to know

- **Browser version.** The Chromium in the dataset's `kit/` only works with Playwright 1.60.0. A newer Playwright crashed at launch in my test. The README gives the exact install commands.
- **No local scores.** Local runs report no score because the score readers are withheld from the dataset. Judge runs by video, final frame and your own rubric.
- **Not yet checked:**
  - the Drex policy against the real model
  - whether Drex handles the new option labels (right-click, aim-and-hold, hover-then-press)
  - startup time
  - whether Drex accepts multiple images

## Where to start

On Kaggle, submit the unmodified starter first as your baseline. Then submit the notebook this workspace builds and compare the two.

## Output files

- `gga_workspace.zip`
- `action_space.py`
- `stuck.py`

## Frequently used commands

Run these from the workspace folder. Set `GGA_DATASET` to the unzipped dataset if it is not in `dataset/`.

```bash
export GGA_DATASET=/home/claude/z            # or dataset/ inside the workspace
export PLAYWRIGHT_BROWSERS_PATH=/tmp/browsers
```

### Setup

```bash
pip install -r requirements.txt
pip install --no-index --no-deps --find-links $GGA_DATASET/kit/wheels "playwright==1.60.0" --force-reinstall
cp -r $GGA_DATASET/kit/browsers /tmp/browsers && chmod -R +x /tmp/browsers
```

### Test (no browser needed)

```bash
make test                    # pytest -q tests (6 tests)
python -m pytest -q tests -k parse          # run one test group
python scripts/check_actions.py             # validate every option against gga.protocol.validate
```

### Run locally through the harness

```bash
make local-1                                # off_line, 1 minute
python scripts/run_local.py --game asteroid_capitalist --minutes 1
python scripts/run_local.py --games all --minutes 2 --salt dev    # all 4 sample games
python scripts/run_local.py --game cavebots --minutes 3 --extra "--frames"   # save what the agent saw
python scripts/run_local.py --game off_line --minutes 1 --policy drex       # needs the Drex model (Kaggle)
```

Use a short `--minutes` value (0.25 works) for smoke tests. `--policy` is `scripted` by default; `auto` and `drex` need the notebook's `model`.

### Inspect results

```bash
make summary                                # table of every episode under dataset/runs
python scripts/summarize_runs.py path/to/runs
ls dataset/runs/*/<game>/                   # episode.json, steps.jsonl, final.jpg, video/
tail -50 dataset/runs/*/<game>/gateway.log  # harness and browser errors
tail -50 dataset/runs/*/agent.log           # your agent's prints and tracebacks
head agent_logs/*.jsonl                     # one line per decision: choice, latency, refusals
```

### Debug

```bash
GGA_AGENT_LOG=1 python scripts/run_local.py --game off_line --minutes 0.5   # decision telemetry on
GGA_POLICY=scripted python scripts/run_local.py ...                        # rule out the model
GGA_STUCK=0 python scripts/run_local.py ...                                # turn off stuck recovery
GGA_OPENER=0 python scripts/run_local.py ...                               # turn off the opener
python -c "import json;from gga_agent.action_space import build_options;print(len(build_options(open('brief.txt').read())))"
```

Known failure signatures:

- `gateway_exited` with `Executable doesn't exist at /tmp/browsers/...`: Playwright version does not match the kit's Chromium. Reinstall `playwright==1.60.0`.
- `Connection refused` at stop: the gateway crashed first. Read `gateway.log`.
- `ok false` in `steps.jsonl`: the harness refused an action. The reason is in `error`.
- `interrupted` status: the run hit a timeout or was killed. Use a shorter `--minutes`.

### Build and submit

```bash
python kaggle/build_notebook.py                          # writes kaggle/out/gga_submission.ipynb
python kaggle/build_notebook.py --demo-seconds 30        # adds a 30 s live demo cell (not for submission)
make notebook                                            # same as the first command
```

After each Kaggle submission, add a row to `experiments/log.csv`.
