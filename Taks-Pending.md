# Pending Tasks

About 25 tasks are pending out of roughly 38 in the plan. Phases 1 and 2 are mostly done, and Phases 3–6 haven't started. This is a count from the plan, the logs and the code — not an official tracker — and some items could be merged or split.

| Phase | Plan window | Status | Pending |
|---|---|---|---|
| 1. Environment, baselines, eval suite | Dec 2–15 | Mostly done (Step 1.4 residual) | 1 |
| 2. Fast decision loop fixes | Dec 16–29 | About 85% done | 4 |
| 3. Dual-system, async VLM planner | Dec 30–Jan 19 | Not started | 5 |
| 4. Online memory, model exploration, fine-tuning | Jan 20–Feb 2 | Not started | 3 |
| 5. Stress, determinism, chaos tests | Feb 3–16 | Not started | 3 |
| 6. Freeze and final two submissions | Feb 17–Mar 1 | Not started | 4 |

## Phase 1 — mostly done (Step 1.4 residual)

The local harness works, both anchor submissions are in (starter 0.062, Gemma 0.093), `eval_local.py` exists, and the testbed has 19 unseen games (16 original + tb_roguelike Adventure, tb_lanedef Strategy, tb_arena Action, added 2026-12-06; smoke-tested ok, 0 refused). Step 1.4 is mostly done — remaining: (a) real genre list from the Kaggle Data/Overview page (only 4 of ~10 competition genres confirmed), (b) games for the other unknown genres plus a second Racing title, (c) a real Drex run on the testbed via Kaggle (so far only the scripted policy ran).

## Phase 2 pending (4)

- [x] Make 512 px the default. *(done — `IMAGE_MAX_SIDE` defaults to 512 in `config.py`)*
- [ ] Submit the next candidate (512, maybe with basic options). *(exp5 = 512+basic, kernel COMPLETE; submission blocked by in-flight cap until exp3/exp4 score — still PENDING as of 2026-12-06)*
- [ ] Run Exp 3, 4 and 5 (`GGA_OPENER=0`, `GGA_STUCK=0`, `GGA_OPTIONS=basic`). *(exp3 sub-59432646 + exp4 sub-59432647 still PENDING on LB as of 2026-12-06 ~submitted 08:57 UTC; exp5 kernel COMPLETE, `kaggle/exp5_out/submission.parquet` ready, awaiting submission slot)*
- [x] Do the L1b analysis (the private 512 + basic profiling run). *(done — seq length dominates latency; see Phase 2-W3-4.md decision log 2026-12-06)*
- [x] Build multi-frame temporal input (Step 2.3). *(done locally 2026-12-06 — `GGA_FRAMES=N` feeds N past frames oldest→newest before current; pytest 12/12; needs Kaggle latprof/score validation)*
- [x] Add sequence macros (Step 2.4a). *(done locally 2026-12-06 — `tap`/`burst` timed options + skip-while-program-runs, `GGA_MACROS=1`; pytest 11/11; needs Kaggle latprof validation before submission)*
- [x] Step 2.4b latency levers: option cap, compact labels, adaptive burst. *(done locally 2026-12-06 — `GGA_MAX_OPTIONS`, `GGA_LABEL_STYLE=compact`, `GGA_BURST_MS`, `GGA_BURST_AUTO`, prompt-token telemetry, idle% metric; pytest 19/19. Six latprof kernels prepared in `kaggle/l-*_push/`, NOT pushed — awaiting go-ahead)*
- [ ] Push + run the Step 2.4b latprof kernels (`gga-l-a1-160/120/90`, `gga-l-a2`, `gga-l-b2`, `gga-l-a1-120-offline`) and pick the best A setting; exit criterion: **no LOOP? flag, stuck recoveries <= baseline, median latency < ~0.5 s** (idle% criterion retired 2026-12-07 — it measured option semantics, not behaviour). *(a1-160 + a1-120 COMPLETE, outputs in `kaggle/l-a1-*_out/` — med decision latency 0.728s/0.581s; a1-90 + a2 pushed and running; b2 + a1-120-offline + 2 replay kernels queued behind the 2-GPU cap via `scripts/push_pending.sh`. 2026-12-07 follow-up prepared NOT pushed: `gga-l-a3-120` (PRUNE), `gga-l-a3c-120` (+centre grid), `gga-l-a3c-90` — dirs `kaggle/l-a3*_push/`)*
- [x] Failure-label replays: `gga-replay-drex` (best config, 4 games × 5 min, webm + scores) and `gga-replay-gemma` (starter Gemma 31B, same 4 games) built in `kaggle/replay_*_push/`, queued for GPU slots — then label each failure (menu-stuck / loop / wrong control / died fast / slow progress) to decide the Phase 2 vs 3 fix. *(done 2026-12-07 — both kernels COMPLETE; labels in `replay-failure-labels.md`. Drex: 1 win, wrong-control key-spam, click loops. Gemma: died fast ×2, menu-stuck on cavebots, inconclusive asteroid)*
- [ ] Meet the exit criterion: a clear leaderboard gain over the starter and zero refused actions on all four sample games.
- [ ] Push the gga-testbed dataset + 4 testbed kernels once built (`kaggle/tb_dataset/gga-testbed`, `kaggle/tb-drex-{base,prune,new}_push`, `kaggle/tb-gemma_push` — prepared 2026-12-07, NOT pushed; needs `kaggle datasets create` first, then `kaggle kernels push` ×4; 19 games × 120 s each ≈ 40 min/kernel). Then compare with `scripts/compare_runs.py`. Exit: no LOOP? flag, stuck/min ≤ tb_drex_base, tb_drex_new ≥ tb_drex_base on score/progress where available, latency not worse than exp2/512px.

**Closed experiments (do not revisit):** `GGA_GRID_STYLE=centre` (collapses aimed clicks to `click 50% 50%`/`wait`; asteroid alternation back to 0.98 — l-a3c-* runs); `GGA_LABEL_STYLE=compact` (small latency gain, 5.15 s cold start — l-a2); `GGA_BURST_AUTO` as a latency fix (no gain — l-b2). Also closed by evidence: capped option grids can leave ZERO plain-click options on mouse-heavy briefs (cavebots @≤120 → PLAY unreachable, `scripts/menu_coverage.py`).

The 384 px probe, the L2 8-bit debug and the G4 stability re-run are optional.

## Phase 3 pending (5)

Offline vLLM and VLM packaging, the non-blocking planner thread, precise UI grounding for menus, the stuck-state recovery loop, and the exit validation. The README notes that vLLM is not in `kit/`, so check what the Kaggle image offers before committing to the plan's approach.

## Phase 4 pending (3)

Online rule discovery, genre-adaptive pacing, and backbone and GUI-grounding upgrades (optional LoRA tuning).

## Phase 5 pending (3)

The 32-game marathon, determinism and variance control, and chaos and failure testing.

## Phase 6 pending (4)

The rules and team-merger check before Feb 22, building two architecturally diverse final submissions, the final dry run by Feb 27, and selecting the two finals before Mar 1.

## Things to watch

- **Time.** About 4 days into the 12-week plan, but Phase 2 is already running a few days behind its Dec 29 end. Each leaderboard score takes ~6 hours and you can make ~5 submissions a day, so experiments run about one per day.
- **Score gap.** Drex at 512 px scores 0.069 and the Gemma anchor scores 0.093. The analysis says the remaining gap is reasoning, not speed. Phase 3 (the planner) is where the large gains are likely to be, so the Exp 3/4/5 ablations deserve less time than their place in the plan suggests.
- **Phase 3 risk.** It has the most unknowns (offline vLLM, a 15-minute startup limit, VRAM sharing), so it's worth a feasibility check soon.
- **Hidden games.** The Private LB covers 16 hidden games, so the testbed needs a real Drex run, not just the scripted one, before trusting any improvement.

If you want to cut scope, drop Exp 3/4, the 384 px probe and 8-bit, and move straight to multi-frame input and a Phase 3 feasibility check.
