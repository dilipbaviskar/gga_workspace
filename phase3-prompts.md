# Phase 3 — coding-agent prompts (one per task)

Companion to `phase-3-task-plan-v2.md`. Task IDs match that plan. Every prompt is self-contained: paste the **shared
preamble** (section 0) first, then the one prompt you want. Run them in the order of section 1; each prompt stops and
asks before pushing, submitting or going beyond its list.

## 0. Shared preamble (paste before every prompt)

````
SHARED RULES (apply to every task below)
- Repo: gga_workspace (git, branch main). Read phase-3-task-plan-v2.md and workspace-structure.md before changing anything; they describe the design and the verified facts. If the code differs from them, trust the code and say so.
- No game-ID hardcoding anywhere in src/. Every new behaviour is behind a GGA_* env flag that defaults to OFF; with all flags at defaults, decisions and option dicts must be identical to current main.
- Do not edit existing tests to make them pass. New tests go in tests/ in the same style (pytest, monkeypatch on gga_agent.config, stub policies). `make test` must pass before you commit.
- Do not run `kaggle kernels push`, `kaggle datasets create`, `kaggle competitions submit`, or anything that spends GPU/quota. Prepare files and PRINT the exact commands for me to run.
- Do not modify testbed/gga/, dataset/, the official kit, or the original 19 testbed games.
- Never invent measured numbers or kernel flags. If a value is not in the repo or the outputs you were given, write "unknown".
- Update TASKS.md (tick or add the item) and add/adjust the row in experiments/log.csv only when the task says so. Commit only files the task touched; commit message given in each task.
- Final message format: (1) what you did per numbered step, (2) files changed, (3) test results, (4) commands for me to run, (5) anything that differed from the description or that you could not verify. Then stop and ask.
````

## 1. Order and dependencies

| Order | Task ID | Title | Needs | Gate it feeds |
|---|---|---|---|---|
| 1 | P3-P0 | Read pending scores, verify notebooks | — | — |
| 2 | P3-P1 | Restructure MenuRecovery | — | blocks D |
| 3 | P3-P2 | Baseline testbed kernels | P1 (for `tb-drex-rec`) | G3 |
| 4 | P3-A0a | Capture menu frames | — | G1 |
| 5 | P3-A0b | Labeling helpers | A0a | G1 |
| 6 | P3-A0c | Grounding-eval kernel + scorer | A0b, B1 (parse + prompt) | **G1** |
| 7 | P3-B1 | Planner module, config, thread-safe telemetry | — | — |
| 8 | P3-A3 | Packaging: planner setup variant | B1 | — |
| 9 | P3-A1 | VRAM / latency spike kernels | A3, B1 | **G2** |
| 10 | P3-A2 | Model-choice decision doc | A0c, A1 results | G1/G2 |
| 11 | P3-B2 | Agent wiring + consume gate | B1, P1 | — |
| 12 | P3-C | Menu grounding refinements | B2, A0c | — |
| 13 | P3-D | Stuck-state escalation | B2, P1 | — |
| 14 | P3-E1 | Local end-to-end test with fake backend | B2, C, D | — |
| 15 | P3-E2 | Testbed planner kernels | P2, A3, D | **G3** |
| 16 | P3-E3 | Metrics: `menu_clear_s` and planner metrics | — (can run earlier) | G3 |
| 17 | P3-E4 | Submission build + verifier | G3 passed | — |
| 18 | P3-E5 | Exit report | all results | exit |

Gates: **G1** grounding hit rate ≥ 70 % and better than sweep rank; **G2** both models resident with ≥ 8 GB free, startup
< 10 min, planner call < 15 s, Drex under load ≤ 1.2 × alone; **G3** better than `tb-drex-rec` on menu-clear rate and
`menu_clear_s`, no new LOOP?, no latency regression.

---

## P3-P0 — Read pending scores, verify notebooks [Done 10th Dec 2026 10AM IST]
````
TASK P3-P0: Establish the facts about the two submissions made 2026-12-08 and about every submission notebook. Report-and-record only: no code changes under src/.

CONTEXT
- Submissions 59531412 (kernel gga-fix-ar, COMPLETE, public score not shown yet at last check) and 59531454 (kernel gga-fix-rec, PENDING). Their push folders were not in the workspace snapshot I last saw. Known scores: starter 0.062 (59336116), exp1 0.055 (59342406), exp2/img512 0.069 (59374563), Gemma anchor 0.093 (59380481), exp3 0.065 (59432646), exp4 0.060 (59432647), exp5 0.043 (59451884).
- A submission notebook must NOT contain the demo cell (build_notebook.py docstring: it counts toward the 15-minute startup limit). The demo cell is the one containing `Game(name`.

STEPS
1. Run `kaggle competitions submissions -c generalist-gaming-agent` (read only) and list ref, date, status, public score for every submission. Mark scores that are not shown as "pending".
2. Find the push folders / notebooks for gga-fix-ar and gga-fix-rec (search kaggle/ and any status_check or *_out folders). If you cannot find them, say so and do NOT guess their flags.
3. For every kaggle/*_push/gga_submission.ipynb (and any other notebook you found for fix-ar / fix-rec) print: path, whether any cell contains 'Game(name' (demo cell), whether the serve cell (GGAInferenceServer) is present, and every `os.environ["GGA_..."] = ...` line.
4. If a submission notebook has a demo cell, flag it loudly and state which submission it explains.
5. Update experiments/log.csv: one row per submission with ref, kernel, flags (only those you verified), public score (empty if not shown). Update TASKS.md: replace the stale "Exp 3 / Exp 4 pending" lines with the scores above.
6. Write docs/phase3-p0-findings.md (under 40 lines): the score table, which results are inside noise (< ~0.01 of 0.069), the demo-cell verdict per notebook, and what the two pending scores mean for the Phase 3 baseline (anti-repeat kept or dropped).

CONSTRAINTS: read-only Kaggle commands only. Commit message: "Phase-3 P0: submission scores and notebook audit".
````

## P3-P1 — Restructure MenuRecovery [Done 10th Dec 2026 1500 IST]

````
TASK P3-P1: Fix MenuRecovery (src/gga_agent/guard.py, wired in src/gga_agent/agent.py) so GGA_RECOVERY=1 stops hijacking control. Flag stays default OFF.

EVIDENCE
- gga-fix-flags (ANTIREPEAT=1 RECOVERY=1) vs gga-fix-base on 4 public games (g0 asteroid_capitalist, g1 blarglike, g2 cavebots, g3 off_line): blarglike had 981 of 2596 turns opt_type=recover and 390 skip (base: recover 117/1612); median decision latency 0.004-0.006 s = scripted turns bypassing the model; stuck counts 416/420/145 vs 78/36/3.
- Current constants in guard.py: STATIC_TURNS = 4, RECOVERY_COOLDOWN = 20, RECOVERY_MAX_FIRES = 3, BOUNCE_TURNS = 6, CHANGE_EPS = 4.0. The click sweep also runs on keyboard-only briefs, script turns feed the stuck detector (agent._recover calls self.stuck.reset(), and is_stuck re-arms wants_action), and there is no budget.
- Commit 1ce8614 fixed a crash (duplicate 'turn' kwarg) in the guard-event telemetry; keep that fix.
- Locally verified (scripts/drive_local.py): cavebots at cap 120 with GGA_CLICK_FLOOR=24 passes the title with GGA_RECOVERY=1 and stays stuck without. Preserve that.

CHANGES (all behind GGA_RECOVERY=1)
1. Script-executed turns must not count toward the stuck counter or the static-screen counter and must not re-arm the trigger. Track "script owned" turns explicitly.
2. Sweep stage only when parse_controls(brief)['mouse'] is true; keyboard-only briefs only get: remembered winner, brief-derived keys, then Enter, Space, Escape.
3. Budget: script-owned turns <= 25% of decisions in any trailing 40-turn window; after exceeding it apply exponential cooldown 20 -> 40 -> 80 turns (reset on a recovery_success), during which the model decides.
4. Config GGA_STATIC_TURNS (default 8, replacing the STATIC_TURNS constant); the static trigger must not fire when the last 5 model-chosen options were varied movement keys, nor when frame_delta after a key press is small but non-zero in a brief that looks turn-based (reuse the AntiRepeat turn-based heuristic if one exists; otherwise implement the simplest version and document it). Keep the A,B,A,B hash-bounce trigger at >= 6.
5. Interleave: while a script runs, every 3rd script turn gives the model the decision; if the model's choice changes the screen (delta >= CHANGE_EPS) abort the script and keep the remembered-winner logic.
6. Hand-back after RECOVERY_MAX_FIRES dry fires must reset the sweep index and set a long cooldown; emit recovery_handback as now.
7. Telemetry: every decision record carries opt_type in {model options..., recover, skip, opener, explore}; add `source` in {model, script, guard, explore, skip} and a per-game summary line (event='recovery_summary') with source shares and script-share maximum over any 40-turn window.

TESTS
- wall-bump sequence on a keyboard brief (frame_delta small but non-zero, turn-based) never starts the sweep;
- cavebots-style static title screen on a mouse brief reaches the sweep and finds the winner within the budget;
- script turns are not counted as stuck; the 25% cap holds over a synthetic 300-turn run for every one of the 4 public briefs (print the source shares);
- interleave: the 3rd script turn is a model decision and a changed screen aborts the script;
- with GGA_RECOVERY=0 behaviour is identical to current main (extend the flags-off identity test).
Run scripts/drive_local.py on cavebots (cap 120, floor 24, RECOVERY on/off) and report whether the title is still passed.

DOCS: docs/phase2-findings.md decision-log entry (what changed, thresholds); TASKS.md tick "restructure recovery".
Commit message: "Phase-3 P1: restructure MenuRecovery (budget, mouse-only sweep, interleave, source telemetry)".
````

## P3-P2 — Baseline testbed kernels[DONE 10th December 2026  15:15 IST ]

````
TASK P3-P2: Define and prepare the System-1-only baseline kernels that every Phase 3 result is compared against. Prepare only; do not push.

CONTEXT
- Existing: kaggle/build_tb_kernels.sh, kaggle/tb_games.txt, kaggle/tb-drex-{base,prune,new}_push, kaggle/tb-gemma_push, kaggle/tb_dataset/gga-testbed (about 59 MB, built by scripts/package_testbed.py; slug dilipbdilipb/gga-testbed). These are test kernels (demo cell with video, 120 s per game) and must never be submitted to the competition.
- Old tb-drex-new used ANTIREPEAT=1 RECOVERY=1 PRUNE=1 MAX_OPTIONS=120 and no click floor; that measured the unrestructured recovery. Redefine.

KERNEL SET (512 px via an explicit GGA_IMAGE_MAX_SIDE=512, GGA_SEED=0, GGA_WARMUP=1)
- tb-drex-base: GGA_MAX_OPTIONS=255, ANTIREPEAT=0, RECOVERY=0, PRUNE=0.
- tb-drex-new: same plus GGA_ANTIREPEAT=1.
- tb-drex-rec: same as tb-drex-new plus GGA_RECOVERY=1 GGA_CLICK_FLOOR=24 (requires task P3-P1 to be merged; if it is not, generate the folder but mark it "blocked on P1" in the script output).
- tb-gemma: unchanged Gemma starter path.
Drop tb-drex-prune from the default build (keep a commented line).

STEPS
1. Edit kaggle/build_tb_kernels.sh to build the set above; regenerate the push folders (kernel-metadata.json ids: dilipbdilipb/tb-drex-base, -new, -rec, tb-gemma; dataset_sources include dilipbdilipb/gga-testbed; model_sources unchanged per kernel).
2. For each kernel print: the exact GGA_* env lines, the game list (tb_games.txt count), per-game seconds, and whether the notebook has the competition serve cell (it may, but note that these are test kernels).
3. Confirm the testbed dataset folder exists and print its size and file count; confirm licences are recorded (kaggle/tb_dataset/LICENSES.md); do not run `kaggle datasets create`.
4. Estimate runtime per kernel (games x seconds + model load) and say whether it fits Kaggle's session limit; if not, split into two halves and generate both.
5. Print, in order, the commands for me to run: dataset create, then pushes tb-drex-base, tb-drex-new, tb-gemma, tb-drex-rec; mention the two-GPU in-flight cap and scripts/push_pending.sh.
6. experiments/log.csv: rows "prepared, not pushed" for each kernel; TASKS.md updated.

Commit message: "Phase-3 P2: baseline testbed kernels (base/new/rec/gemma)".
````

Kernel set (all: 19 games × 120 s,  --no-serve ,  --demo-video ,  --harness-input gga-testbed , RTX Pro 6000)

 ┌──────────────┬─────────────────────────────┬──────────────────────────────────────────────────────────────────────────────────────────────────┐
 │ kernel       │ id                          │ extra env (all share  GGA_IMAGE_MAX_SIDE=512 GGA_SEED=0 GGA_WARMUP=1 )                           │
 ├──────────────┼─────────────────────────────┼──────────────────────────────────────────────────────────────────────────────────────────────────┤
 │ tb-drex-base │  dilipbdilipb/tb-drex-base  │  GGA_MAX_OPTIONS=255 GGA_ANTIREPEAT=0 GGA_RECOVERY=0 GGA_PRUNE=0                                 │
 ├──────────────┼─────────────────────────────┼──────────────────────────────────────────────────────────────────────────────────────────────────┤
 │ tb-drex-new  │  dilipbdilipb/tb-drex-new   │ same +  GGA_ANTIREPEAT=1                                                                         │
 ├──────────────┼─────────────────────────────┼──────────────────────────────────────────────────────────────────────────────────────────────────┤
 │ tb-drex-rec  │  dilipbdilipb/tb-drex-rec   │ same as new +  GGA_RECOVERY=1 GGA_CLICK_FLOOR=24                                                 │
 ├──────────────┼─────────────────────────────┼──────────────────────────────────────────────────────────────────────────────────────────────────┤
 │ tb-gemma     │  dilipbdilipb/tb-gemma      │ unchanged Gemma starter notebook ( gga-replay-gemma.ipynb ,  REPLY_SECONDS=1.25 ,  MINUTES=2.0 ) │
 └──────────────┴─────────────────────────────┴──────────────────────────────────────────────────────────────────────────────────────────────────┘

 Verified in the built notebooks: env lines are baked into the package cell as  os.environ[...]  assignments, game list = all 19 names from  kaggle/tb_games.txt ,  game.initialize({'minutes': 2.0})  (=120 s). No serve cell in any of the
 four ( --no-serve  / no  GGAInferenceServer ) — they are test kernels, never submit them.  dataset_sources: ["dilipbdilipb/gga-testbed"]  on all; model sources unchanged (drex-max for the three, gemma-4-31b-qat for tb-gemma). P3-P1 is
 merged ( ec25079 ), so  tb-drex-rec  is not blocked; the script still prints a "BLOCKED on P3-P1" warning if  GGA_CLICK_FLOOR  ever disappears from  config.py .  tb-drex-prune  is commented out of the default build.

 Dataset

  kaggle/tb_dataset/  did not exist — rebuilt via  scripts/package_testbed.py :  gga-testbed/  = 717 files, 59 MB, 19 games +  dataset-metadata.json  (private,  dilipbdilipb/gga-testbed ). Licences recorded in  kaggle/tb_dataset/LICENSE
 S.md  (all MIT/BSD/WTFPL/GPLv3 or original). Did not run  kaggle datasets create . Added  kaggle/tb_dataset/gga-testbed/  to  .gitignore  (payload is generated; only  LICENSES.md  is committed).

 Runtime estimate

 19 × 120 s = 38 min game-time per kernel + setup/model load (~5–10 min) + per-step inference overhead. Wall-clock realistically ~1–2 h — comfortably inside Kaggle's session limit; no split needed.

 Commands for you to run, in order

 
   kaggle datasets create -p kaggle/tb_dataset/gga-testbed --dir-mode zip
 
   DIRS="kaggle/tb-drex-base_push kaggle/tb-drex-new_push kaggle/tb-gemma_push kaggle/tb-drex-rec_push" \
     bash scripts/push_pending.sh
 

  push_pending.sh  respects the two-GPU in-flight cap: it pushes all four, retries the ones that fail every 150 s (up to 80 rounds) until all succeed. Individual pushes if you prefer one at a time:  kaggle kernels push -p kaggle/tb-drex-
 base_push  (etc.).

  experiments/log.csv  got four "prepared, not pushed" rows and  TASKS.md  now lists the  {base,new,rec}  set with the rebuilt dataset noted.
  

## P3-A0a — Capture menu frames[Done 10th December 2026 1900 IST]

````
TASK P3-A0a: Build the frame set for the menu-grounding eval (gate G1). Local only, no GPU.

CONTEXT
- Goal: real title/menu/defeat screens with enough variety to test whether a VLM can point at the right button.
- Harness API used elsewhere (scripts/drive_local.py, kaggle demo cell): `from gga.game import Game; g = Game(name); g.initialize({'minutes': m}); tools = g.tools(); obs = g.get_observation(); ... g.stop()`. obs.image is JPEG bytes at the viewport size; obs.info has width, height, description, controls. scripts/_env.py sets up paths (see other scripts).
- Frames needed: (a) first frame of each testbed game (19) and of each public game if the dataset is on disk (asteroid_capitalist, blarglike, cavebots, off_line); (b) the cavebots title frames already in experiments/cavebots_floor/*.jpg; (c) post-defeat/game-over frames: for the tb_ games run the scripted policy until game over where feasible, otherwise skip and say so; (d) frames from the gga-replay-drex / gga-replay-gemma videos if the .webm files exist locally (extract with ffmpeg: first frame, plus frames where OCR or frame-diff suggests a menu; if ffmpeg is missing, say so and skip).

STEPS
1. scripts/capture_menu_frames.py [--games ...] [--out experiments/menu_frames] [--after-secs 0 2]: for each game save `<game>_t0.jpg` and, with --after-secs, a frame after N seconds of no input (some games change after loading). Print width, height and brief controls text per game.
2. scripts/extract_video_frames.py: given video paths, save N evenly spaced frames per video plus the first frame; write the list to experiments/menu_frames/manifest.json with fields {file, game, source (testbed|public|video|existing), kind (menu|defeat|gameplay|unknown), width, height}. kind is a guess to be corrected during labeling; mark guesses as "unknown" rather than inventing.
3. Run both and print counts per kind and per source. Save at most ~60 frames; downscale nothing (keep native size).
4. Add experiments/menu_frames to git (small JPEGs) unless total size > 15 MB; if larger, add to .gitignore and say so.

TESTS: a small pytest that runs the capture on one testbed game and asserts a non-empty JPEG with the viewport size from games.json (skip if Chromium is unavailable).
Commit message: "Phase-3 A0a: menu frame capture scripts and manifest".
````

## P3-A0b — Labeling helpers [ Done 10th December 2026 2000 IST]

````
TASK P3-A0b: Make labeling 20-30 menu frames fast and checkable. Local only.

CONTEXT: ground truth is a normalised box per frame for the button/prompt that must be used to continue, e.g. {"cavebots_t0.jpg": {"label": "PLAY", "box": [0.40, 0.34, 0.60, 0.46], "kind": "menu", "needs": "click"}}. Some frames need a key instead ({"needs": "key", "key": "Space"}) or are gameplay with no action ({"needs": "none"}). Boxes are [x0, y0, x1, y1] in 0-1 fractions of the frame.

STEPS
1. scripts/make_label_sheets.py: for each frame in experiments/menu_frames/manifest.json write a copy with a labelled 10% grid overlay (lines every 10%, tick labels 0.0-1.0 on all four edges, semi-transparent) to experiments/menu_frames/sheets/. Also write a contact sheet per 6 frames so I can read coordinates by eye.
2. experiments/menu_frames/labels.json: create it pre-filled with every frame and {"needs": "unknown"}; I will fill boxes by hand. Do not guess boxes.
3. scripts/validate_labels.py: check every entry (box ordered, inside 0-1, area between 0.2% and 40% of the frame, needs in {click, key, none, unknown}); render each labelled box onto the frame into experiments/menu_frames/checked/ so I can eyeball it; print counts per needs and list frames still unknown.
4. For the 4 public games where the button position is unknown (asteroid_capitalist: minified bundle), keep "unknown" and list them.

TESTS: pytest for validate_labels on a small synthetic labels.json (valid, inverted box, out-of-range, missing frame).
Commit message: "Phase-3 A0b: labeling sheets and validator".
````

## P3-A0c — Grounding-eval kernel and scorer (gate G1) [ DONE 10th December 2026 2010 IST]

````
TASK P3-A0c: Build the Kaggle kernel that measures how often a VLM points inside the correct button, plus the local scorer. Prepare only; do not push. Depends on A0b labels and on B1 (planner parse_card and RULES prompt).

CONTEXT
- The Gemma starter (kaggle/llm_starter/*.ipynb) loads Gemma 4 31B w4a16 dequantised (config.quantization_config['dequantize'] = True; remove_dispatch) with transformers + compressed-tensors from kit/wheels; it fits alone in 96 GB. This task does NOT test VRAM, so reuse that proven load. Gemma reads images on a 0-999 grid.
- The planner prompt and parser come from src/gga_agent/planner.py (RULES, GemmaBackend, parse_card) written in task B1. Use them unchanged so the eval measures the real prompt.
- Baseline to beat: how many clicks the recovery sweep needs to land inside the box: guard.sweep_cells() order, rank of the first cell inside the box (None if none).

STEPS
1. kaggle/build_grounding_eval.py: builds kaggle/grounding_eval_push/ with a notebook that (a) runs the starter's setup cell for Gemma (verbatim, dequantise on), (b) reads frames + labels.json from a dataset mounted at /kaggle/input/gga-menu-frames, (c) for each labelled frame calls GemmaBackend.generate with reason in {'start','stuck'} and the brief text from manifest (empty brief if unknown), (d) writes /kaggle/working/grounding_results.json with per frame: raw output, parsed card, latency_s, parse_ok. kernel-metadata.json: model_sources only the Gemma model, dataset_sources dilipbdilipb/gga-menu-frames, no internet, enable_gpu, same docker_image and machine_shape as kaggle/replay_gemma_push.
2. scripts/package_menu_frames.py: zips experiments/menu_frames (frames, labels.json, manifest.json) into kaggle/menu_frames_dataset/ with dataset-metadata.json (title gga-menu-frames, private).
3. scripts/score_grounding.py <grounding_results.json> <labels.json>: per frame hit (point inside box +/- 2%), overall hit rate over frames with needs == click, parse_ok rate, latency median/p95, sweep_rank median and the share of frames the sweep would find within 24 and within 96 clicks, key-hint accuracy for needs == key. Print a per-genre/per-game table and the G1 verdict: PASS when hit rate >= 70% AND model hit rate >= sweep-within-24 share.
4. Print the exact commands: dataset create, kernel push, status, output.

TESTS: scorer on a synthetic results/labels pair (hit, miss, parse failure, key frame, sweep rank computed against a known box).
Also support a second backend later: scripts must take --model-name only for labelling output, no code changes needed to compare a small VLM.
Commit message: "Phase-3 A0c: grounding eval kernel, frame dataset packager, scorer".
````

## P3-B1 — Planner module, config, thread-safe telemetry[ In Progress 10th December 2122 IST]

````
TASK P3-B1: Add the async planner building blocks. No agent wiring yet (that is P3-B2). No GPU needed.

CONTEXT
- Design is in phase-3-task-plan-v2.md section B. The agent runs in a spawned process that serves every game; the planner is a daemon thread that Agent.step() never joins. step() must never read live obs from the thread: snapshot bytes only.
- Telemetry.write (src/gga_agent/telemetry.py) is a bare fh.write(json.dumps(...)): not thread-safe.
- config.py style: `_f(name, default)` casts to type(default); flags are `os.environ.get('GGA_X', '0') == '1'`.

STEPS
1. config.py: add PLANNER (GGA_PLANNER, default 0), PLANNER_MODE ('events' | 'periodic', default events), PLANNER_EVERY_S (8.0), PLANNER_IMG (768.0), PLANNER_MAXTOK (48), PLANNER_TTL_S (6.0), PLANNER_MAX_CALLS (40 per game), PLANNER_CARD_TO_DREX (GGA_PLANNER_CARD_TO_DREX, default 0).
2. telemetry.py: guard write() with a threading.Lock; keep behaviour otherwise identical.
3. src/gga_agent/planner.py with: MODES; parse_card(text) -> validated dict or None (x, y arrive on Gemma's 0-999 grid and leave as 0-1 fractions, clamped; label and key length-capped; invalid mode or JSON -> None); RULES prompt string (asks for one JSON object {"mode","label","x","y","key"} with coordinates on a 0-999 grid); GemmaBackend(model, processor, max_new_tokens, side) with generate(jpeg, brief, reason, recent) using the forced prefix '{"mode":"', greedy decoding, prompt_lookup_num_tokens=20, torch.inference_mode, image thumbnail to `side`; Request dataclass; PlannerThread(backend, tel=None, sync=False) with new_game(game), request(jpeg, brief, reason, recent) (non-blocking, copies bytes, coalesces identical reason, respects max_calls and disabled), take_click(now) (fresh, valid, not consumed, not within 3% of a bad coordinate; marks consumed), mark_bad(x, y), the worker loop, and _work() that catches every exception (an 'out of memory' message sets disabled), logs event='planner' (game, reason, ok, latency_s, card), and drops answers whose game index changed meanwhile. sync=True runs _work inline for tests.
4. Keep the model import lazy (torch and PIL imported inside GemmaBackend.generate) so importing planner.py never needs a GPU.
5. A FakeBackend class in planner.py (generate returns a configurable string; optional delay) for tests and local runs.

TESTS (tests/test_planner.py)
- parse_card: valid, truncated, junk, out-of-range clamp, missing x/y, wrong mode;
- PlannerThread(sync=True): coalescing by reason, max_calls, answer dropped after new_game, OOM disables, exception never escapes request(), TTL expiry, consumed-once, bad-coordinate tolerance;
- thread smoke: sync=False with FakeBackend(delay=0.01), 100 request() calls interleaved with take_click(), no deadlock (timeout 10 s), telemetry file lines all valid JSON;
- config defaults: all planner flags off.
Commit message: "Phase-3 B1: planner module, config flags, thread-safe telemetry".
````

## P3-A3 — Packaging: planner setup variant

````
TASK P3-A3: Extend kaggle/build_notebook.py so a kernel can load the planner model next to Drex. Build-time only; do not push.

CONTEXT
- build_notebook.py patches the Drex starter's setup cell (setup = cells[1]). The existing variants patch `        model = DecisionModel(weights)\n` (8 spaces, inside redirect_stderr). The planner load must go AFTER that `with` closes, at 4-space indent, before the line `    bar.n = 97\n` (appears exactly once in the starter's setup cell).
- --env values are written in the PACKAGE cell, which runs after the setup cell, so setup-cell options must be baked in at build time, not read from os.environ.
- The Drex starter installs only `playwright` from {kit}/wheels; the Gemma starter also installs compressed-tensors. The planner block must `pip install -q --no-index --find-links {kit}/wheels compressed-tensors`.
- Weights: `gw = next(root.rglob('gemma-4-31b-it-qat-w4a16-ct/*/model.safetensors')).parent`; pre-read in 16 streams (os.pread, PIECE = 64 * 2**20, ThreadPoolExecutor(16)); AutoProcessor/AutoConfig/AutoModelForImageTextToText as in kaggle/llm_starter. Fail-soft like the drex8bit variant.

STEPS
1. New args: --setup-variant gains 'planner'; --planner-dequant {0,1} (default 0: keep packed), --planner-remove-dispatch {0,1} (default 1), --extra-cell FILE (repeatable; appended as a code cell right after the package cell, before the demo/serve cells).
2. planner block (indent 4, in a try/except): install compressed-tensors; locate and pre-read weights; load processor, config (quantization_config['dequantize'] = bool(dequant)), model with dtype bfloat16 and device_map='cuda' inside redirect_stderr; optional remove_dispatch; define module-level `planner_model` and `planner_processor` (None on failure); write /kaggle/working/planner_status.json {ok, used_gb (via torch.cuda.mem_get_info), error}. Assert the anchor occurs exactly once; fail the build otherwise.
3. Kernel metadata helper: scripts/make_kernel_dir.sh NAME ID TITLE [--planner] that creates kaggle/NAME_push/, copies kaggle/out/gga_submission.ipynb, copies kernel-metadata.json from kaggle/tb-drex-base_push, sets id/title, and with --planner adds the Gemma model_source "google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2" alongside "nace-ai/drex-max/Transformers/v1/1".
4. Output must stay byte-identical for variants other than planner and when --extra-cell is not used: rebuild the base notebook before and after your change and diff (empty diff required).

TESTS (tests/test_build_notebook.py, no GPU): run the build into a temp dir for each variant; assert the planner variant contains the block exactly once, every code cell compiles with `compile(src, name, 'exec')`, the anchor line is preserved, planner-dequant/remove-dispatch values are baked as literals, the base variant is unchanged, --extra-cell appears after the package cell.
Commit message: "Phase-3 A3: planner setup variant, extra-cell, kernel-dir helper".
````

## P3-A1 — VRAM and latency spike (gate G2)

````
TASK P3-A1: Prepare the spike kernels that decide whether both models fit and run (gate G2). Prepare only; do not push. Depends on P3-A3 and P3-B1.

CONTEXT
- The spike cell runs after the package cell (via --extra-cell). It imports gga_agent.planner.GemmaBackend (B1) and uses the globals planner_model, planner_processor from the setup cell and `model` (Drex).
- G2 pass: both resident with >= 8 GB free; startup < 10 min; planner call < 15 s for ~48 tokens; Drex median forward under planner load <= 1.2 x Drex alone.

STEPS
1. kaggle/p3_spike_cell.py: measures (JSON written to /kaggle/working/p3_spike.json and printed): total and used VRAM after load (torch.cuda.mem_get_info), whether the planner loaded, planner call latency on a 1600x900 test image (after one warm-up call) with output text, tokens/s if you can read generated length, Drex median predict latency alone (8 calls, 100 click options + wait, 512 px image, same row shape as DrexPolicy.warmup), Drex median latency while a daemon thread loops planner.generate (contention), peak allocated memory, and setup wall time if you can capture it (record time.time() at the top of the setup cell via the variant block: add a `_t_setup0` assignment at the start of the setup cell only for the planner variant).
2. Three kernel folders via scripts/make_kernel_dir.sh: p3-spike-s1 (packed, remove_dispatch=1), p3-spike-s2 (packed, remove_dispatch=0), p3-spike-s3 (planner-dequant=1 on purpose, to record the OOM/VRAM number; expected to fail or not fit, keep it fail-soft). Each: --no-serve, --demo-seconds 0, --env GGA_POLICY=drex.
3. scripts/read_spike.py <dir...>: reads p3_spike.json and planner_status.json from downloaded outputs and prints a table plus the G2 verdict per variant with the failing criterion named; "unknown" for missing fields.
4. Print the exact commands for me: build each variant, make_kernel_dir, push, status, output.

TESTS: pytest for read_spike on synthetic JSONs (pass, fail on VRAM, fail on contention, missing field).
Commit message: "Phase-3 A1: VRAM/latency spike cell, kernels and reader".
````

## P3-A2 — Model-choice decision doc

````
TASK P3-A2: Turn the measured results into the planner model decision. Docs only. Depends on the A0c grounding results and the A1 spike outputs; if either is missing, stop and ask.

STEPS
1. Read the downloaded outputs I point you to (grounding_results.json + labels via scripts/score_grounding.py; p3_spike.json via scripts/read_spike.py).
2. Write docs/phase3-model-choice.md with: the measured table (hit rate, sweep comparison, latency, VRAM, contention, startup), the G1 and G2 verdicts with the failing criterion where relevant, and the decision from this matrix: (a) Gemma 31B packed, (b) small VLM (list candidates ONLY if you can verify them as attachable Kaggle Models; otherwise write "unverified"), (c) no VLM: heuristic menu finder + sweep. State what to build next for the chosen branch and what to cancel.
3. If the decision is (c), propose the heuristic menu finder design (text-region / button-like blob detection from the frame, ranked cells for the sweep) in 20 lines, do not implement it.
4. Update phase-3-task-plan-v2.md section 3 with the gate results and TASKS.md.

Do not invent numbers; every figure must come from a file you read, with the file path cited.
Commit message: "Phase-3 A2: planner model decision from measured results".
````

## P3-B2 — Agent wiring and consume gate

````
TASK P3-B2: Wire the planner into src/gga_agent/agent.py. Flag GGA_PLANNER default OFF. Depends on B1 and P1.

CONTEXT
- Order of the action chain in _step today: opener (turns <= 3) -> recovery (is_stuck or menu_rec.wants_action) -> macro skip -> policy/explore. The planner click goes AFTER the opener and BEFORE recovery.
- The planner model arrives as globals of __main__ (planner_model, planner_processor), same pattern as DrexPolicy.from_main. No backend -> planner stays None and behaviour is unchanged.
- Consume gate: act on a card only while the screen is static (frame_delta < 2 x config.STUCK_THRESHOLD); never click into a changing screen. Verify each planner click on the next turn; if the screen did not change, mark the coordinate bad.
- Decision points are >= 200 ms apart, Drex ~0.5-1 s per decision; a card from a turn-1 request typically arrives several turns later.

STEPS
1. Agent.__init__: if config.PLANNER, look up planner_model/planner_processor in sys.modules['__main__']; if both exist build PlannerThread(GemmaBackend(...), self.tel); log event='planner_init' ok=<bool>. Init _was_stuck, _pending_click, _last_plan_s, _recent (deque of last 5 choice labels), _brief_text.
2. _new_game: planner.new_game(index); reset the fields above; store the brief text; request reason='start' (runs in parallel with the opener).
3. _step: when the planner is on and frame_delta is None, compute it (frame_thumb/frame_delta) so the gate works even without guard flags; request reason='stuck' on the rising edge of is_stuck; in periodic mode request reason='periodic' every PLANNER_EVERY_S of game time.
4. _planner_click(obs, delta) as in phase-3-task-plan-v2.md B3: judge the previous planner click, apply the gate, take_click(), convert 0-1 to pixels clamped to the viewport, return (Action('click', ...), label 'planner click X% Y% <label>', opt_kind 'planner'); support key-only cards (Action('press_key', {'key': ...}) with the key validated by gga.protocol.normalize_key / NAMED_KEYS; unknown key -> ignore).
5. Telemetry: log frame_delta whenever the planner is on; add planner_age_s and planner_calls to the decision record; opt_type 'planner'.
6. GGA_PLANNER_CARD_TO_DREX=1: put ctx['strategy'] = 'mode: label' from the latest fresh card, and in DrexPolicy.choose append "\nStrategy: ..." to state only when present. Default off; with the flag off Drex input is byte-identical.
7. Opt-out safety: any exception inside planner code is caught, logged once, and permanently disables the planner for the run; step() must still return a valid action.

TESTS (extend tests/test_agent.py or tests/test_planner_agent.py, FakeBackend, sync=True)
- GGA_PLANNER=0 or no backend: decisions identical to current main (extend the flags-off identity test);
- card ignored while the screen changes; used while static; used once; verified; unchanged screen marks the coordinate bad and it is not clicked again;
- ordering: opener first, planner before recovery, recovery still works when no card;
- key-only card; invalid key ignored; out-of-range coordinates clamped to the viewport;
- planner exception disables it and step() still returns an Action;
- CARD_TO_DREX off: policy state string unchanged.
Commit message: "Phase-3 B2: planner wiring, consume gate, verification, card-to-Drex flag".
````

## P3-C — Menu grounding refinements

````
TASK P3-C: Make menu handling robust and cheap on repeat menus. Depends on B2 and the A0c results.

CONTEXT: Gemma's coordinates are on a 0-999 grid. Menus repeat (die -> restart); MenuRecovery already keeps a per-game memory of the winning action. Clicks that worked once should be reused without another planner call.

STEPS
1. Per-game menu memory in the agent: dict {screen_phash: (x, y, label)} filled when a planner click is verified (screen changed and did not revert); on a later static screen with the same phash (Hamming distance <= 4 bits), click the remembered coordinate first, no planner call; clear it in _new_game. Also seed MenuRecovery.memory with the verified click so the sweep tries it first.
2. Prompt variants: move the planner prompt into a versioned registry (planner.PROMPTS = {'v1': ..., 'v2': ...}) selectable with GGA_PLANNER_PROMPT (default 'v1' = the B1 prompt). Draft a 'v2' that asks for the exact button text and a tight point at the text centre; keep it under ~120 words.
3. scripts/score_grounding.py gets a --prompt-version note in its output header so A0c results can compare v1 and v2. Do not change the scorer's maths.
4. Menu triggers (any): still-count >= 3, recovery_start, planner mode in (menu, dead), turn 1. Implement the planner-mode trigger by letting the agent treat a card with mode in ('menu', 'dead') as a signal to keep the consume gate open for PLANNER_TTL_S even if the sweep is running.
5. Deduplication: do not issue two planner requests within 2 s of each other for different reasons ('start' then 'stuck'): keep the later one, drop the older pending request only if it has not started.

TESTS: remembered-click reuse on a repeated phash; memory cleared on a new game; hash tolerance; v1 prompt string unchanged by default (hash-compare against a stored constant); request dedupe window; consume gate stays open for a menu/dead card.
Commit message: "Phase-3 C: verified-click menu memory, prompt registry, trigger rules".
````

## P3-D — Stuck-state escalation

````
TASK P3-D: Connect MenuRecovery to the planner so a stuck menu escalates in parallel with the sweep. Depends on B2 and P1.

CONTEXT
- The sweep needs about 20 s of game time (96 cells x ~0.2 s per turn with no model call); the planner returns in roughly 3-8 s. So request the planner when the sweep STARTS and insert its click ahead of the remaining cells.
- MenuRecovery emits events recovery_start, recovery_success, recovery_end, recovery_handback; the agent drains them into telemetry after observe() and after action().

STEPS
1. In agent: when a drained event has kind == 'recovery_start' request reason='menu_stuck'; on 'recovery_handback' request reason='handback' once; on 'recovery_success' record the winning action into the per-game menu memory (C) if not already there.
2. In _step: when the script is active and a fresh planner card passes the consume gate, play it before the next sweep cell and do not advance the sweep index; verify it like any planner click; a bad planner click returns control to the sweep.
3. Still stuck after the card was consumed and the cooldown: existing AntiRepeat explore path, then the sweep resumes. Do not add new loops: cap planner requests per stuck episode at 2.
4. Telemetry: guard events 'planner_escalate' with reason and turn; per-game summary line event='escalation_summary' (requests, cards used, planner-click successes, sweep-click successes).

TESTS (FakeBackend, sync=True, synthetic frames)
- static mouse-brief screen: recovery_start triggers one planner request; a correct card is played before the sweep continues and ends the script on success; a wrong card is marked bad and the sweep continues;
- keyboard-only brief: no sweep, planner can still suggest a key;
- cap of 2 requests per stuck episode; handback request fires once;
- GGA_PLANNER=0: behaviour identical to P1.
Commit message: "Phase-3 D: escalate recovery_start/handback to the planner".
````

## P3-E1 — Local end-to-end test with a fake backend

````
TASK P3-E1: Prove the whole planner path works end to end locally without a GPU, using the in-process driver. Depends on B2, C, D.

CONTEXT
- scripts/drive_local.py runs gga.game.Game + gga_agent.Agent in one process (the official runner needs POSIX signals).
- tb_lanedef menu: PLAY button spans x 380-580, y 300-360 on a 960x540 canvas, so its centre is about (0.50, 0.61) of the frame; tb_arena PLAY spans 400-600 x 300-360 on a 1000x625 canvas, centre about (0.50, 0.53); tb_roguelike starts on any key. Verify these numbers from the game files before relying on them.
- The FakeBackend can return a fixed JSON card, e.g. {"mode":"menu","label":"PLAY","x":500,"y":611,"key":""} (coordinates on the 0-999 grid).

STEPS
1. scripts/planner_e2e.py: for tb_lanedef and tb_arena run drive_local-style episodes of 20 s with GGA_PLANNER=1, a FakeBackend returning the correct card, and a scripted/stub policy that never clicks the button (so only the planner can start the game). Report per game: turn at which the screen first changed substantially, whether the planner click was the cause (decision opt_type == 'planner'), the telemetry events (planner_init, planner, escalation_summary).
2. Repeat with a WRONG card (e.g. top-left corner) and assert the coordinate is marked bad, not clicked again, and that MenuRecovery's sweep then starts the game within its budget (GGA_RECOVERY=1, GGA_CLICK_FLOOR=24).
3. Repeat with GGA_PLANNER=0 and confirm the decisions match current main exactly for the same seed.
4. Print a short table of the three scenarios. If Chromium/Xvfb is not available, say so and skip rather than mocking the game.

Commit message: "Phase-3 E1: local end-to-end planner scenarios".
````

## P3-E2 — Testbed planner kernels (gate G3)

````
TASK P3-E2: Prepare the testbed kernels that compare the planner against System 1 only (gate G3). Prepare only; do not push. Depends on P2, A3, D.

KERNELS (same games, 120 s per game, 512 px, GGA_SEED=0, GGA_WARMUP=1, baseline flags = tb-drex-rec: GGA_ANTIREPEAT=1 GGA_RECOVERY=1 GGA_CLICK_FLOOR=24)
- tb-planner-events: --setup-variant planner (packed, remove_dispatch=1, or whichever the A1/A2 decision chose: read docs/phase3-model-choice.md), GGA_PLANNER=1 GGA_PLANNER_MODE=events.
- tb-planner-card: as above plus GGA_PLANNER_CARD_TO_DREX=1 (card-injection A/B).
- tb-planner-periodic: GGA_PLANNER_MODE=periodic GGA_PLANNER_EVERY_S=8. Prepare but mark "only run if events shows value".
Both models must be listed in model_sources (scripts/make_kernel_dir.sh --planner). Use --harness-input gga-testbed --demo-video as the existing tb kernels do. Agent logs to /kaggle/working/agent_logs. planner_status.json must be present in each output.

STEPS
1. Add the kernels to kaggle/build_tb_kernels.sh; regenerate folders.
2. Verify per kernel and print: env lines, setup variant, model_sources, game count, per-game seconds, estimated runtime including both model loads (say whether to split into halves; generate halves if needed).
3. Add the kernels to scripts/push_pending.sh in the right order, respecting the two-GPU cap.
4. Print the commands: push order, status, output, then `python scripts/compare_runs.py kaggle/tb-drex-rec_out kaggle/tb-planner-events_out kaggle/tb-gemma_out`.
5. log.csv rows "prepared, not pushed"; TASKS.md updated.

Commit message: "Phase-3 E2: testbed planner kernels".
````

## P3-E3 — Metrics: menu_clear_s and planner metrics

````
TASK P3-E3: Add the metrics Phase 3 is judged on to scripts/behaviour_metrics.py, summarize_runs.py and compare_runs.py. Can be done any time; it only reads logs.

FIRST inspect the fields that exist in agent_logs/*.jsonl and testbed run outputs (decision records: game, turn, t, choice, opt_type, stuck, latency, frame_delta (only when a guard flag or the planner is on), event='planner', 'guard', 'options', 'recovery_summary'). Do not assume fields; list what is missing per run type.

METRICS (per game)
- menu_clear_s: game time `t` of the first turn after which frame_delta stays above config.STUCK_THRESHOLD for >= 5 consecutive turns AND the first frame's perceptual hash differs (needs the screen hash; if the hash is not logged, add `phash` to the decision record when a guard flag or the planner is on, and say that older runs cannot be scored for this). Report None when never cleared.
- menu_cleared (bool) and the menu-clear rate across games.
- planner: calls, parse_ok rate, latency median/p95, planner clicks, planner click success rate (screen changed at the next turn), planner_age_s at consumption median, share of decisions with opt_type == 'planner', escalation requests per stuck episode.
- decision-source shares (model / script / planner / guard / explore / skip) and the script-share maximum over a trailing 40-turn window.
- Drex median latency during planner calls vs outside them (use planner event timestamps vs decision `t`; if overlap cannot be determined, report "unknown").
compare_runs.py: add the columns and a one-line verdict per game comparing columns of the first two runs given (candidate vs baseline) for menu_clear_s, LOOP? flags and median latency.

TESTS: synthetic logs: a game that clears at turn 12, one that never clears, one with a planner click, one with a hash bounce; latency overlap computation; missing-field handling.
Commit message: "Phase-3 E3: menu_clear_s and planner metrics".
````

## P3-E4 — Submission build and verifier

````
TASK P3-E4: Build the leaderboard-submission notebook for the winning planner config and verify it cannot fail for avoidable reasons. Run only after gate G3 passed. Do not submit.

STEPS
1. Build with kaggle/build_notebook.py: --setup-variant planner (same planner options as the winning tb kernel), --demo-seconds 0 (no demo cell), no --no-serve, env flags exactly as the winning testbed kernel, GGA_AGENT_LOG_DIR left at its default, GGA_LATENCY_PROF off. Put the result in kaggle/sub_planner_push/ with both model_sources and a kernel-metadata.json id like dilipbdilipb/gga-planner-sub.
2. scripts/verify_submission_nb.py <notebook> <kernel-metadata.json>: assert and print PASS/FAIL for: no demo cell (no 'Game(name'); the serve cell (GGAInferenceServer().run()) present and last; the planner block present exactly once; every code cell compiles; the env lines (print them all); model_sources include both models; internet disabled; GPU enabled with the machine_shape used by the other submissions; no leftover test flags (GGA_LATENCY_PROF, GGA_STEP_PROF, --demo-video); the package cell writes agent.py. Also compare the package files embedded in the notebook with the files under src/gga_agent (hash match) so the notebook ships exactly the committed code.
3. Estimate startup time from the latest spike/testbed outputs (setup wall time + warm-up) and state the margin against the 15-minute limit; say "unknown" if no measurement exists.
4. Print the checklist I follow before pressing submit, and the exact commands: push the kernel, wait for COMPLETE, submit the version to generalist-gaming-agent (describe, do not run). Remind me of the daily submission budget.

TESTS: pytest for verify_submission_nb on a good notebook and on notebooks with a demo cell, a missing serve cell, a missing planner block, a debug flag.
Commit message: "Phase-3 E4: submission build and notebook verifier".
````

## P3-E5 — Exit report

````
TASK P3-E5: Produce docs/phase3-exit-report.md from the results. Docs/scripts only; run when the testbed outputs and the LB score exist.

STEPS
1. scripts/exit_report.py: reads kaggle/tb-drex-rec_out, tb-planner-events_out (and card/periodic if present), tb-gemma_out, the spike and grounding results, and experiments/log.csv; writes a Markdown report with:
   - the exit checklist from phase-3-task-plan-v2.md E5, each item PASS / FAIL / UNKNOWN with the file and number that decides it (startup time, refused actions, max decision latency, Drex latency under planner load vs baseline, menu clear on the 4 public games and at least 3 testbed menus, LOOP? flags, script share < 25%, planner OOM/load-failure degrade path, beats System-1-only);
   - the gate table G1-G3 with measured values;
   - the per-game comparison tables from compare_runs.py;
   - the leaderboard result next to 0.069 (exp2) and 0.093 (Gemma anchor), marking differences under ~0.01 as noise.
2. Any criterion with no data is UNKNOWN, never PASS. Do not round up.
3. End the report with a recommendation (ship planner / keep System-1 + recovery / drop VLM and invest in heuristic + Phase 4 memory), written as a proposal for me to decide, plus the carried-over items for Phase 4.
4. TASKS.md: update the Phase 3 section with the result.

Commit message: "Phase-3 E5: exit report generator and report".
````
