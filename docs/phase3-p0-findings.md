# Phase 3 P0 — submission scores and notebook audit (2026-12-09)

Read-only audit, no `src/` changes. fix-* notebooks weren't in the workspace; pulled via
`kaggle kernels pull` into `.audit/` (metadata + ipynb preserved there).

## Score table (`kaggle competitions submissions`)

| ref | date | kernel | verified flags | status | public LB |
|---|---|---|---|---|---|
| 59336116 | 12-04 | starter baseline | unmodified Drex | COMPLETE | 0.062 |
| 59342406 | 12-04 | gga-exp1-full | drex opener+stuck+full 512px | COMPLETE | 0.055 |
| 59374563 | 12-05 | gga-exp2-img512 | champion config | COMPLETE | 0.069 |
| 59380481 | 12-05 | gga-llm-starter | unmodified Gemma 4 31B | COMPLETE | 0.093 |
| 59432646 | 12-06 | gga-exp3-noopener | +OPENER=0 | COMPLETE | 0.065 |
| 59432647 | 12-06 | gga-exp4-nostuck | +STUCK=0 | COMPLETE | 0.060 |
| 59451884 | 12-06 | gga-exp5-basic | +OPTIONS=basic | COMPLETE | 0.043 |
| 59531412 | 12-08 | gga-fix-ar | 512px + ANTIREPEAT=1 | COMPLETE | pending |
| 59531454 | 12-08 | gga-fix-rec | 512px + RECOVERY=1 | COMPLETE | **0.093** |
| 59537939 | 12-08 | unattributed | fix-flags (AR+REC) or fix-base | COMPLETE | pending |
| 59588251 | 12-09 | gga-l-a3-120 | 512px + MAX_OPTIONS=120 + PRUNE=1 | PENDING | pending |

Noise (~±0.01 of 0.069): exp3, starter, exp4 inside/at edge; exp1, exp5 real regressions.
fix-rec 0.093 is +0.024 — outside noise, exactly ties the Gemma anchor.

## Demo-cell verdict

- fix-ar/rec/flags/base (`.audit/`): cell 3 runs **4 games × 5 min ≈ 20 min** before the serve
  cell — past `build_notebook.py`'s 15-min warning, yet fix-rec scored 0.093. Serving was not
  blocked, but eval time may have been eaten; rebuild submissions with `--demo-seconds 0`.
- l-a3-120: demo cell = 2 games × 1.5 min ≈ 3 min — same flag, smaller.
- replay_*/tb_* notebooks also have demo cells but are test kernels, not submissions.
- Serve cells (`GGAInferenceServer`) verified present in every submission notebook.

## Phase-3 baseline implication

fix-rec (RECOVERY=1 alone) tying Gemma is the biggest Drex-side result to date. If it
replicates via fix-flags/59537939, the Phase-3 System-1 baseline becomes **512px drex +
RECOVERY (+ANTIREPEAT pending fix-ar)**, not plain exp2. Anti-repeat: keep the flag until
fix-ar/fix-flags scores land — do not drop it yet.
