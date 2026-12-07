# Replay failure labels — gga-replay-drex / gga-replay-gemma

Date: 2026-12-07. Both kernels COMPLETE. Videos: 4 games × ~5 min each (1600×900 webm).

Method note: labels derived from OCR (tesseract) of frames sampled every 15 s +
frame-diff static analysis + drex agent telemetry jsonl. I could not literally
watch the videos; borderline calls are marked ~. Gemma produced no telemetry —
video only. Raw OCR dump: `E:\tmp\ocr_results.json` (ephemeral).

Game order in both runs: asteroid_capitalist, blarglike, cavebots, off_line.

## gga-replay-drex (Drex Max, 512px, full options — exp2 config)

| game | label | evidence |
|---|---|---|
| asteroid_capitalist | **success (slow → win)** | "congratulations $160" victory screen ~285 s; active gameplay all run, 0 stuck flags. Some menu/PLAY screen mid-run (~165 s) suggests a death+restart, but it recovered and won. |
| blarglike | **wrong control** | Battery 50→29 steadily draining; telemetry: `tap a` = 472/554 turns (85% spam), 78 stuck flags. Agent is mashing one key while the battery resource drains — wrong-action loop, not a menu problem. |
| cavebots | **loop / slow progress** | Energy flat ~21–28 all run, Iron ~0 (Stone 1–2 near end). Title/credits screens reappear (~15–30 s, ~225 s, ~285 s) = repeated returns to menu. Telemetry: same click coord `click 50% 42%` ×123, `click 45% 58%` ×74 — repetitive clicking, little excavation. |
| off_line | **loop (die→restart)** | Score oscillates 19–46, highscore 46; ~75 s near-static stretch; telemetry: `wait` ×270 + `tap Space` ×158 — mostly idling/space-spamming, dies and restarts repeatedly. |

## gga-replay-gemma (Gemma 4 31B QAT starter, REPLY_SECONDS=1.25)

| game | label | evidence |
|---|---|---|
| asteroid_capitalist | **inconclusive (timeout)** | Active gameplay entire 5 min (nonzero frame diff throughout), no victory or defeat text captured. Never reached end screen — either still playing productively or slowly dying; can't distinguish without watching. |
| blarglike | **died fast + wrong control** | Battery 36→0 by ~120 s, then screen static/dead for remaining ~3 min. Whatever it was doing drained the battery and it never recovered. |
| cavebots | **died fast → menu-stuck** | "Defeat! easy — Bots created 8, Tiles excavated 0" at ~105 s. Afterward title ↔ credits screens alternate every ~15 s sample for the rest of the run — stuck bouncing between menu screens, never restarted a run. |
| off_line | **slow progress / repeated deaths** | Score resets repeatedly (42→25→35→20→43), highscore climbs to 98 — dying and restarting often, never sustaining a run. |

## Takeaways for Phase 2 vs 3 decision

- **Drex's remaining failures are control-quality, not infra**: key-spam (`tap a`),
  repeated same-coordinate clicks, wait/space idling. Menu-stuck is rare for drex
  (only cavebots title flashes).
- **Gemma fails harder and earlier**: died fast on blarglike+cavebots, then gets
  stuck on menu screens (cavebots title↔credits loop is the clearest menu-stuck
  case). The 1.25 s reply cadence + weaker spatial grounding shows.
- Biggest wins available: (1) anti-spam / action-repeat penalty in drex policies
  (blarglike, cavebots, off_line all show repetition), (2) menu/restart
  recovery for the LLM path (cavebots defeat→credits loop).
