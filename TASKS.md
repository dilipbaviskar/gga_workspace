# Pending Tasks

About 25 tasks are pending out of roughly 38 in the plan. Phases 1 and 2 are mostly done (open items below), and Phases 3–6 haven't started. This is a count from the plan, the logs and the code — not an official tracker — and some items could be merged or split.

| Phase | Plan window | Status | Pending |
|---|---|---|---|
| 1. Environment, baselines, eval suite | Dec 2–15 | Mostly done (Step 1.4 residual) | 1 |
| 2. Fast decision loop fixes | Dec 16–29 | About 85% done | 4 |
| 3. Dual-system, async VLM planner | Dec 30–Jan 19 | Not started | 5 |
| 4. Online memory, model exploration, fine-tuning | Jan 20–Feb 2 | Not started | 3 |
| 5. Stress, determinism, chaos tests | Feb 3–16 | Not started | 3 |
| 6. Freeze and final two submissions | Feb 17–Mar 1 | Not started | 4 |

## Open items carried over from Phases 1-2

Status as of the 2026-12-07 snapshot (details: `docs/phase2-findings.md`, `replay-failure-labels.md`).

- [x] Exp 3 / Exp 4 / Exp 5 scores landed: exp3 (OPENER=0) 0.065, exp4 (STUCK=0) 0.060, exp5 (OPTIONS=basic) 0.043 — all at or below exp2's 0.069, so the champion config stands. Separately, the 2026-12-08 submissions scored: gga-fix-rec (RECOVERY=1) **0.093** — tied with the Gemma anchor and +0.024 over champion; gga-fix-ar COMPLETE but score not shown; one more 12-08 submission unattributed (fix-flags or fix-base). See `docs/phase3-p0-findings.md`.
- [ ] Push the testbed dataset (`kaggle/tb_dataset/gga-testbed`, rebuilt 2026-12-10: 717 files / 59 MB / 19 games;
      licences in `kaggle/tb_dataset/LICENSES.md`) and the 4 kernels
      `kaggle/tb-drex-{base,new,rec}_push`, `kaggle/tb-gemma_push` (`kaggle datasets create`, then `kaggle kernels push`;
      `tb-drex-prune` dropped from the default build). Compare with `scripts/compare_runs.py`.
      These are the System-1-only Phase-3 baselines. Prepared 2026-12-10 (P3-P2), not yet pushed.
- [x] `kaggle/l-a3-120_push` (PRUNE+cap) scored **0.034** on 2026-12-10 (sub-59588251) — worst Drex-side result; do not reuse prune+cap. Still open: the two `replay_*_push` kernels (already COMPLETE once; labels in `replay-failure-labels.md`).
- [ ] Step 1.4 residual: real genre list from the Kaggle Data page (only 4 of ~10 genres confirmed), games for unknown genres, a second Racing title.
- [ ] Phase 2 exit: clear LB gain over the starter and zero refused actions on all four sample games.

**Closed experiments (do not revisit):** `GGA_GRID_STYLE=centre`, `GGA_LABEL_STYLE=compact`, `GGA_BURST_AUTO` as a latency fix,
torch.compile (L3), 8-bit (L2, unresolved/leaning dead). Capped option grids can leave zero plain-click options on mouse-heavy briefs.

## Phase 3 pending (5)

- [x] P3-P1: restructure `MenuRecovery` (script budget <= 25%/40 turns + exponential cooldown, mouse-only sweep, 3rd-turn interleave with abort, `GGA_STATIC_TURNS`, hand-back cooldown, `source` telemetry + `recovery_summary`). Flag stays default OFF; verified on testbed briefs, cavebots `drive_local` re-run pending dataset.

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
