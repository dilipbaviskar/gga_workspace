TASK: Step 2.4 latency work, part (a) prompt-token reduction and part (b) macro timing. Implement behind env flags, add tests, and prepare (do NOT push or submit) Kaggle latency-profiling kernels.

CONTEXT (verified from the code and experiments/log.csv)
- Drex Max does one forward pass over the whole prompt, no KV cache (non-causal attention), so latency is proportional to prompt tokens: about 0.316 ms/token on the RTX Pro 6000 (BF16).
  Measured: ~1.3k tokens -> 0.42 s, ~2.9k -> 0.92 s, ~3.5k -> 1.12 s. Image tokens add ~400-600 per 512px frame.
- On mouse games, build_options() (src/gga_agent/action_space.py) fills the final plain click grid up to MAX_SLOTS (255) -> 207-255 options, ~2.5k prompt tokens. Keyboard-only games are already capped at 40 grid cells.
- The "burst" macros release after BURST_MS = 400 ms, but a model call takes ~1 s, so the avatar idles ~600 ms per decision. The skip rule (obs.program_left_s > SKIP_MIN_S) rarely fires because the program has already finished when the model replies.
- Constraints: no game-ID hardcoding anywhere; defaults must keep current behaviour; do not edit tests to make them pass; do not touch testbed/, dataset/ or the 16+3 testbed games.

PART A: cut prompt tokens
A1. Add config GGA_MAX_OPTIONS (int, default 255 = current behaviour). Thread it into build_options as max_slots from agent._new_game. Priority when trimming: keep wait, keys/combos, macros, mouse macros first; shrink only the final plain click grid, never below the existing 6x4 minimum. Test values to profile later: 255, 160, 120, 90.
A2. Add config GGA_LABEL_STYLE = full | compact (default full).
    compact shortens the option NAMES sent to Drex only (e.g. "click 45% 20%" -> "click 45 20", "aim and hold left button 45% 20%" -> "aim 45 20", "hover 45% 20% then press q" -> "hover 45 20 q"), while keeping the internal option dict and to_action() unchanged. Update DrexPolicy.INSTRUCTIONS to describe the compact forms when compact is on. Keep a bidirectional map so the chosen compact name maps back to the internal option; refused-action tracking (ctx['bad']) must still work.
A3. Log the prompt token count (batch.inputs['input_ids'].shape[1]) in telemetry for every decision when GGA_LATENCY_PROF=1, plus the option count.

PART B: macro timing
B1. Add GGA_BURST_MS (float, default 400 = current). Make BURST_MS configurable.
B2. Add GGA_BURST_AUTO (0/1, default 0). When 1, burst duration = rolling median of the last 8 decision latencies, clamped to [300, 1500] ms, applied at to_action() time (add a flag on burst specs so tap options are never changed). Reset the rolling window on a new game.
B3. Add an idle-time metric to scripts/summarize_runs.py and eval_local.py: fraction of game time with no key or button held, computed from steps.jsonl (read its format first; if the data is insufficient, say so and log the program_left_s at each reply instead).
B4. Review the skip rule: with SKIP_MIN_S = 0.12 and ~1 s latency it rarely fires. Report how often 'skip (program running)' appears in an existing agent_logs/*.jsonl if present; do not change the rule without data.

TESTS (tests/test_agent.py or a new file)
- Defaults produce the same options as before (compare option dict equality for the 4 sample-game briefs and the 3 testbed briefs).
- GGA_MAX_OPTIONS=120 gives <= 120 options, still includes wait/keys/macros, and every option passes gga.protocol.validate (reuse scripts/check_actions.py logic).
- compact labels round-trip back to the right internal option; refused compact names get masked.
- Auto burst clamps to [300, 1500] and changes only burst options.
- make test must pass.

KAGGLE KERNELS (prepare only; show me the commands, do not run kaggle push or submit)
Use kaggle/build_notebook.py with --demo-seconds 90 --game cavebots,asteroid_capitalist --env GGA_POLICY=drex --env GGA_LATENCY_PROF=1 plus one flag set per kernel, in new kaggle/<name>_push/ folders copying the kernel-metadata.json pattern of kaggle/latprof512full_push/. Change ONE variable per kernel versus the 512px + full baseline (med 1.122 s, seq ~3505):
  l_a1_160: GGA_MAX_OPTIONS=160
  l_a1_120: GGA_MAX_OPTIONS=120
  l_a1_90 : GGA_MAX_OPTIONS=90
  l_a2    : GGA_MAX_OPTIONS=120 GGA_LABEL_STYLE=compact
  l_b2    : GGA_BURST_AUTO=1 (keep 255 options)
Also one keyboard-only run with --game off_line for the best A setting.

DOCS
- Add rows to experiments/log.csv for each prepared kernel with status "prepared, not pushed".
- Update "Phase 2-W3-4.md" Step 2.4 with the new flags, the hypotheses (fewer tokens -> lower latency; burst ~ latency -> less idle time), and the exit criterion: median latency < ~0.5 s on mouse-heavy games without quality loss, idle time < ~20%.
- Update Taks-Pending.md accordingly.

OUTPUT
Commit as "Phase-2 Step-2.4 option cap, compact labels, adaptive burst (flags off by default)". Final message: files changed, test results, the exact kaggle commands for me to run, and any place where the code differed from this description. Stop and ask before pushing any kernel or making any submission.