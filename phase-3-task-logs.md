December 09th 2026 
-------------------------------------------------------------------------------------------------------------------------------------------------------------------------
TASK P3-P0: Establish the facts about the two submissions made 2026-12-08 and about every submission notebook. Report-and-record only: no code changes under src/.
 
  CONTEXT
  - Submissions 59531412 (kernel gga-fix-ar, COMPLETE, public score not shown yet at last check) and 59531454 (kernel gga-fix-rec, PENDING). Their push folders were not in the workspace 
  snapshot I last saw. Known scores: starter 0.062 (59336116), exp1 0.055 (59342406), exp2/img512 0.069 (59374563), Gemma anchor 0.093 (59380481), exp3 0.065 (59432646), exp4 0.060 (59432647), 
  exp5 0.043 (59451884).
  - A submission notebook must NOT contain the demo cell (build_notebook.py docstring: it counts toward the 15-minute startup limit). The demo cell is the one containing `Game(name`.
 
  STEPS
  1. Run `kaggle competitions submissions -c generalist-gaming-agent` (read only) and list ref, date, status, public score for every submission. Mark scores that are not shown as "pending".
  2. Find the push folders / notebooks for gga-fix-ar and gga-fix-rec (search kaggle/ and any status_check or *_out folders). If you cannot find them, say so and do NOT guess their flags.
  3. For every kaggle/*_push/gga_submission.ipynb (and any other notebook you found for fix-ar / fix-rec) print: path, whether any cell contains 'Game(name' (demo cell), whether the serve cell 
  (GGAInferenceServer) is present, and every `os.environ["GGA_..."] = ...` line.
  4. If a submission notebook has a demo cell, flag it loudly and state which submission it explains.
  5. Update experiments/log.csv: one row per submission with ref, kernel, flags (only those you verified), public score (empty if not shown). Update TASKS.md: replace the stale "Exp 3 / Exp 4 
  pending" lines with the scores above.
  6. Write docs/phase3-p0-findings.md (under 40 lines): the score table, which results are inside noise (< ~0.01 of 0.069), the demo-cell verdict per notebook, and what the two pending scores 
  mean for the Phase 3 baseline (anti-repeat kept or dropped).
 
  CONSTRAINTS: read-only Kaggle commands only. Commit message: "Phase-3 P0: submission scores and notebook audit".

 ✓ /mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe competitions submissions -c generalist-gaming-agent 2>&1 | tail -15
 ✓ find . -iname "*fix*" -o -iname "*ar_push*" -o -iname "*rec_push*" | grep -v node_modules | head -20; ls kaggle/
 ✓ find . -type d \( -name "*_out" -o -name "*push*" -o -iname "*status*" \) | head -30; grep -rln "fix-ar\|fix-rec\|fix_ar\|fix_rec" . --include="*" -l 2>/dev/null | head -20
 ✓ grep -rn "fix-ar\|fix-rec\|fix_ar\|fix_rec\|59531412\|59531454\|59537939" phase-3-task-plan.md phase3-prompts.md TASKS.md docs/ experiments/ 2>/dev/null | head -30; ls -la; find . -name "*.…
 ✓ /mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe kernels list -m 2>&1 | head -40
 ✓ mkdir -p /tmp/gga-kernels && cd /tmp/gga-kernels && for k in gga-fix-ar gga-fix-rec gga-fix-flags gga-fix-base; do mkdir -p $k && /mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe kernels pull …
 ✓ cd /tmp && mkdir -p gga-kernels && cd gga-kernels && /mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe kernels pull dilipbdilipb/gga-fix-ar -p fix-ar -m 2>&1 | tail -3
 ✓ cd /tmp/gga-kernels && for k in gga-fix-rec gga-fix-flags gga-fix-base; do d=$(echo $k | sed 's/gga-//'); mkdir -p $d; /mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe kernels pull dilipbdilip…
 ✓ cd /tmp/gga-kernels && mkdir -p fix-rec && /mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe kernels pull dilipbdilipb/gga-fix-rec -p fix-rec -m 2>&1 | tail -1
 ✓ cd /tmp/gga-kernels && mkdir -p fix-flags && /mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe kernels pull dilipbdilipb/gga-fix-flags -p fix-flags -m 2>&1 | tail -1
 ✓ cd /tmp/gga-kernels && mkdir -p fix-base && /mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe kernels pull dilipbdilipb/gga-fix-base -p fix-base -m 2>&1 | tail -1
 ✓ python3 - <<'EOF' (+17 lines)
 ✗ sed -n 1,40p kaggle/build_notebook.py; grep -n "demo" kaggle/build_notebook.py | head; python3 -c " (+5 lines) · Exited with code 1
 ✓ ls /tmp/gga-kernels/*/; sed -n 100,140p kaggle/build_notebook.py

 The  /tmp  pulls got cleaned between shells. Re-pulling into a workspace temp dir and auditing in one shot.

 ✓ cd /mnt/e/Workspace/python-ws/gga_workspace && mkdir -p .audit/fix-ar .audit/fix-rec .audit/fix-flags .audit/fix-base && for k in fix-ar fix-rec fix-flags fix-base; do /mnt/d/tools/Python/3…
 ✓ find .audit -type f 2>/dev/null; ls -la .audit 2>/dev/null
 ✓ /mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe kernels pull dilipbdilipb/gga-fix-rec -p .audit/fix-rec -m 2>&1; ls -la .audit/fix-rec
 ✓ /mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe kernels pull dilipbdilipb/gga-fix-ar -p .audit/fix-ar -m 2>&1 | tail -1; /mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe kernels pull dilipbdilip…
 ✓ python3 - <<'EOF' (+15 lines)
 ✓ python3 - <<'EOF' (+10 lines)
 ✓ python3 - <<'EOF' (+10 lines)
 ✓ git status --short | head -20; git log --oneline -5

 Many unrelated dirty files exist — I'll stage only my task files at commit time. Now updating  log.csv  with the three 12-08 submissions.

 ✓ Edited .\experiments\log.csv +4 -1
 ✓ Edited .\TASKS.md +1 -1
 ✓ Edited .\TASKS.md +1 -1
 ✓ Wrote .\docs\phase3-p0-findings.md +46
 ✓ wc -l docs/phase3-p0-findings.md; python3 -c " (+3 lines)

 Doc is 46 lines — trimming under 40.

 ✓ Wrote .\docs\phase3-p0-findings.md +39 -46
 ✓ git add experiments/log.csv TASKS.md docs/phase3-p0-findings.md .audit && git commit -m "$(cat <<'EOF' (+7 lines)

 Done — committed as  Phase-3 P0: submission scores and notebook audit . Summary of what the audit found:

 Scores (all 11 submissions now accounted for)

   • exp3 0.065, exp4 0.060, exp5 0.043 — champion config (exp2, 0.069) stands
   • gga-fix-rec scored 0.093 — identical to the Gemma anchor, +0.024 over champion. That's outside noise and the biggest Drex-side result yet
   • gga-fix-ar: COMPLETE but score still not displayed (pending)
   • One more 12-08 submission (59537939) has no description and its kernel can't be mapped via the API — candidates are  gga-fix-flags  (AR+REC) or  gga-fix-base  (plain replicate)

 Notebooks — the fix-* push folders weren't in the workspace, so I pulled all four kernels read-only into  .audit/  (committed, so they're preserved):

   • fix-ar:  GGA_ANTIREPEAT=1 , 512px, drex
   • fix-rec:  GGA_RECOVERY=1 , 512px, drex
   • fix-flags: both flags; fix-base: neither

 Demo-cell verdict — flagged loudly: every fix-* notebook has a demo cell running 4 games × 5 min ≈ 20 min before the serve cell — well past the 15-min startup warning in  build_notebook.py .
 Despite that, fix-rec scored 0.093, so serving wasn't blocked, but eval time may have been eaten.  l-a3-120  (today's pending submission) also has a demo cell, smaller (~3 min). Future
 submissions should use  --demo-seconds 0 .

 Phase-3 implication: if fix-rec's 0.093 replicates, the System-1 baseline becomes 512px drex + RECOVERY, not plain exp2. Anti-repeat stays in pending fix-ar/fix-flags scores — recorded in  doc
 s/phase3-p0-findings.md ,  log.csv  (3 new rows), and  TASKS.md .

----------------------------------------------------------------------------------------------
what task i can start immediately from phase 3 ?

 Workstream A1 — the VRAM/feasibility spike kernel ( gga-p3-vram-check ) is the right immediate start. It's the first task in  phase-3-task-plan.md  and everything else in Phase 3 depends on
 its go/no-go.

 Why it first:

   • It's pure measurement — build a test kernel that loads Drex + Gemma 4 31B QAT (quantized, without  dequantize ), records  torch.cuda.mem_get_info()  after each load, cold-start wall time,
     and one  generate  latency for ~64 tokens.
   • It de-risks the plan's biggest unknowns before any agent code is written: whether both models fit in 96 GB VRAM, whether startup stays under ~10 min, whether transformers (not vLLM — it's
     not in  kit/ ) is fast enough for an async planner.
   • No dependency on the pending scores (fix-ar, 59537939, l-a3-120) — those only affect which System-1 flags the planner sits on top of.

 Concrete first actions:

   1. Read the Gemma starter's setup cell ( kaggle/llm_starter/gga-starter-gemma-4-31b-on-transformers.ipynb ) to copy its quantized load pattern.
   2. Build the spike by hand or via  build_notebook.py --setup-variant  — append a second load block after  model = DecisionModel(weights)  using the same fail-soft/hash-checked pattern as  dr
      ex8bit , writing  planner_status.txt .
   3. Push as a private test kernel, pull output, log the row in  experiments/log.csv .

 Pass criteria from the plan: both models resident, startup < 10 min, planner generate < ~15 s for 64 tokens.

 One caveat worth checking first (5 min): whether vLLM happens to already exist in the Kaggle image — the plan says verify before committing to plain  transformers.generate . That check can
 ride along in the same spike kernel.
----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
 Want me to start building the spike kernel?
 Start building the spike kernel?
 
✓ sed -n 40,100p kaggle/build_notebook.py; wc -l kaggle/build_notebook.py
 ✓ sed -n 140,158p kaggle/build_notebook.py; python3 -c " (+5 lines)
 ✓ python3 -c " (+4 lines)
 ✓ find kaggle/llm_starter kaggle/starter kaggle/drex_starter -type f | head; cat kaggle/l-a3-120_push/kernel-metadata.json | python3 -c "import json,sys; print(json.load(sys.stdin))" 2>/dev/n…
 ✓ Read .\kaggle\llm_starter\kernel-metadata.json, .\kaggle\drex_starter\kernel-metadata.json
 ✓ python3 -c " (+6 lines)

 Now let me check how the Gemma starter calls the processor/model for generation, so the spike's latency probe matches the real usage pattern.

 ✓ python3 -c " (+6 lines)

 Building the spike kernel now — Drex setup verbatim + a measurement cell (VRAM after each load, cold load time, vLLM presence check, one timed 64-token generate).

 ✓ mkdir -p kaggle/p3-vram-check_push && python3 - <<'PYEOF' (+130 lines)
 ✓ Wrote .\kaggle\p3-vram-check_push\kernel-metadata.json +25
 ✓ /mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe kernels push -p kaggle/p3-vram-check_push 2>&1 | tail -5
 ✓ sleep 60; /mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe kernels status dilipbdilipb/gga-p3-vram-check 2>&1 | tail -2 · Running in background shell 951202
 ✗ get_output(command="sleep 70", shell_id="951202", timeout=90000) · Tool 'get_output' validation failed: Failed to parse input: tool 'get_output' does not accept field 'command', so the call…
 ✓ Read shell 951202

 Kernel pushed and queued. Logging the row in  experiments/log.csv  per convention.

 ✓ Ran command · Exited with code 0
 ✓ python3 -c " (+3 lines)
 ✓ Edited .\experiments\log.csv +1 -1
 ✓ python3 -c " (+3 lines)

 Spike kernel is built and pushed:  dilipbdilipb/gga-p3-vram-check  v1 — currently QUEUED.

 What it does ( kaggle/p3-vram-check_push/ ):

   • Cell 1: Drex Max starter setup verbatim (loads  model , Chromium/Xvfb, ~8 min)
   • Cell 2 (spike): installs  compressed-tensors  from kit wheels → 16-thread pread warm-read of the Gemma QAT weights →  AutoModelForImageTextToText.from_pretrained(..., dtype='auto', device_
     map='cuda')  without  dequantize  (bf16 fallback if  dtype='auto'  fails, error recorded) →  remove_dispatch  → VRAM via  torch.cuda.mem_get_info()  after each stage → one 8-token warmup +
     one timed 64-token generate on a synthetic 512×320 frame, same call shape as the Gemma starter ( apply_chat_template  +  prompt_lookup_num_tokens=20 )
   • Also records vLLM presence ( find_spec  +  pip show ) — answers the plan's open question about whether vLLM is even in the image
   • Writes  planner_status.txt  +  vram_check.json  to  /kaggle/working ; no demo/serve cells since it's a test kernel
   • Both model sources attached:  nace-ai/drex-max  +  google/gemma-4-31b-it-qat-w4a16-ct/2 

 Pass criteria (from the plan): both resident in 96 GB, startup < 10 min, generate < ~15 s/64 tokens.

 Logged as a new row in  experiments/log.csv  (uncommitted, along with the push dir — say the word if you want it committed). Once it completes I'll pull the output with  kaggle kernels output 
 and record the go/no-go. Queue times have been running ~30–60 min lately, so check back in a bit — or ask me to poll.

  Status of the last submitted task ( gga-p3-vram-check  spike kernel):

   • Build + push + log: complete (kernel pushed, row added to  experiments/log.csv )
   • Kaggle execution:  ERROR  — and the pulled log is 0 bytes, so it died very early, likely during setup/image init rather than in the spike cell
   • Estimated time to a usable result if we fix and re-push: queue is running ~30–60 min lately, plus ~15–25 min of runtime (Drex setup ~8 min, then wheel install + both model loads + timed
     generate). So roughly 1–1.5 hours until we know whether both models fit in 96 GB.

 Caveats:

   • I can't see why it errored yet — empty log suggests an infra/setup failure, not the measurement logic. The first step is diagnosing that (checking  kernel-metadata.json , image
     requirements, or the setup cell).
   • If you're asking about the bigger picture: Phase 3 has 5 pending items scheduled Dec 30–Jan 19, and this spike is the go/no-go gate for the dual-model planner. The whole phase
     realistically needs most of that ~3-week window given the 15-min startup and VRAM unknowns.

 Want me to dig into why the kernel errored and re-push a fixed version?


 Why the kernel errored

  gga-p3-vram-check  v1 ran ~2 min of notebook time, then died at the warmup  generate  with  CUDA out of memory  — and the cause is definitive, not a bug:

   • The spike loaded Gemma without  dequantize , so weights stayed packed 4-bit (~19 GB) alongside Drex (~50–55 GB) — that part fit fine.
   • But on the first forward pass,  compressed_tensors '  ct_decompress_hook  expanded all packed weights to bf16 (~62 GB) before computing. Hugging Face's own docs confirm pack-quantized
     (w4a16) has no quantized kernels in transformers — the default path is "stay compressed until first forward, then decompress everything." So there is no way to keep this checkpoint at 4-
     bit in plain transformers;  S1 / S2  in the plan's variant table are dead — it OOMs rather than running slowly.
   • bf16 Gemma + Drex ≈ 115 GB > 95 GB, matching the plan's own A2 estimate ("does not fit").

 G2 verdict: the dual-model transformers path is a NO-GO. Per the plan's fallback order, next options are: small VLM (~7–8 B), events-only with unload, or drop the VLM — unless vLLM happens to
 be in the image.

 What I did

   • Updated the  gga-p3-vram-check  row in  experiments/log.csv  with the OOM result and root cause.
   • Built and pushed  gga-p3-env-probe  (v1, queued) — a ~2 min kernel with no models that reports: vLLM presence, torch/transformers/compressed-tensors versions,  CompressedLinear 
     availability, GPU VRAM, and system RAM. This is the cheap check the plan calls for before committing to a direction. Logged in  log.csv .

 Note: the slug resolved to  dilipbdilipb/gga-p3-env-probe  (title-derived, not the metadata id) — use that for  kernels output .

 Worth deciding next

 If vLLM is absent (expected), the realistic Phase-3 planner options narrow to a small VLM — which needs an attachable Kaggle Model (e.g. a Qwen2.5-VL-7B-class checkpoint; availability
 unverified) — or the heuristic menu-finder + sweep fallback. Want me to research which small VLMs are actually available as Kaggle Models while the probe runs?
 -----------------------------------------------------------------------------------------------------------------------------------------------------------------
 TASK: Research small VLM candidates for the Phase 3 planner. Research and docs only; do not build, push or submit anything.
CONTEXT: Gemma 31B w4a16 cannot stay 4-bit in plain transformers (gga-p3-vram-check OOM at first forward: compressed-tensors decompresses everything to bf16, ~62 GB, beside Drex ~50-55 GB in a 95 GB GPU). gga-p3-env-probe is running and reports vLLM/library presence, versions, VRAM and RAM.
1. Read the competition rules page on external data and models; quote the exact rule on what external models may be used and how they must be provided. If you cannot access the page, say so and ask me to paste it.
2. Search for VLMs that are attachable as Kaggle Models or that the rules allow me to upload: target bf16 size <= ~20 GB, strong screen grounding (point/box output), loadable offline with the image's transformers version. For each candidate list: name, source, size, license, Kaggle availability (verified or unverified), grounding output format, and the transformers support status. Mark anything you could not verify as "unverified".
3. Check my env-probe output when it completes and update which candidates are viable.
4. Write docs/phase3-small-vlm-candidates.md with a ranked shortlist (max 5) and a recommendation of which two to run through the grounding eval (P3-A0c), plus the packaging changes each needs (model_sources entry, load code, prompt/parse changes).
Do not invent availability or numbers. Stop and ask before doing anything else.

 Done — research complete, doc written to  docs/phase3-small-vlm-candidates.md . Nothing was built, pushed, or submitted.

 Key findings:

   • Env probe COMPLETE ( kout_p3/probe_out/probe.json ): transformers 5.16.1, torch 2.11+cu128, accelerate/peft/einops present; no vLLM, no compressed-tensors, no flash-attn, no bitsandbytes
     (bnb wheel already exists as  gga-bnb-wheel  dataset). ⚠️  It ran on aTesla T4 14.6 GB, not the RTX Pro 6000 — the  machine_shape  field didn't take. This is now the top logistics risk: a
     ~16 GB bf16 planner won't fit a T4.
   • Rules page unreachable: kaggle.com blocks non-browser fetches and the CLI has no rules endpoint. Secondary sources say external pretrained models are allowed if attached, but I could not
     quote the verbatim rule — please paste the rules page so I can confirm exact wording (noted in doc §0 and §6).
   • Shortlist (max 5): Qwen3-VL-8B-Instruct, Molmo-7B-D-0924, Qwen2.5-VL-7B-Instruct, Florence-2-large-ft, OS-Atlas-Pro-7B. Kaggle Models verified for the Qwen family ( qwen-lm/qwen-3-vl ,  qw
     en2.5-vl ) and  allenai/molmo ; Florence-2 and OS-Atlas unverified.
   • Recommendation for P3-A0c: run Qwen3-VL-8B-Instruct and Molmo-7B-D-0924 — deliberately different grounding interfaces (0–1000 grid text vs  <point>  tags +  trust_remote_code ), with
     Qwen2.5-VL-7B as the drop-in fallback.
   • Per-candidate  model_sources  slugs, load code, and prompt/parse changes are in doc §5; exact Kaggle variation slugs need UI verification before pushing.

 Stopping here as instructed. Two things I need from you: (1) the rules page text, (2) whether the T4 GPU assignment on the probe was expected — it changes whether A0c can run bf16 planners at
 all.

  Nothing is queued — I checked the status of all 20 kernels on your account and every one is  COMPLETE :

   • Phase-3:  gga-p3-env-probe  (already pulled into  kout_p3/probe_out/ ),  gga-p3-vram-check  errored earlier (OOM at Gemma decompress — recorded in  log.csv )
   • Fix ablations:  gga-fix-ar ,  gga-fix-rec ,  gga-fix-flags ,  gga-fix-base  — all COMPLETE
   • Replays:  gga-replay-gemma ,  gga-replay-drex  — COMPLETE
   • Everything else (latprof, l-a*, exp5, llm-starter-baseline, etc.) — COMPLETE

 The queue has fully drained. The only loose ends are scoreboard-side, not kernel-side: scores still pending on  gga-fix-ar , submission 59537939, and  gga-l-a3-120  (sub-59588251) — want me to check  kaggle competitions submissions  for
 those?

❭ yes

 ✓ /mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe competitions submissions -c generalist-gaming-agent 2>&1 | head -30

 Scores are in for one of the three pending — and it's bad news:

   •  gga-l-a3-120  (sub-59588251): public score 0.034 — well below everything else (champion exp2 = 0.069). The prune+cap stack (MAX_OPTIONS=120 + PRUNE=1) appears to have hurt badly, consistent with the earlier note that capped grids
     can starve mouse-heavy briefs.
   •  gga-fix-ar  (sub-59531412): still no score shown — COMPLETE but blank.
   • Submission 59537939: still no score shown — COMPLETE but blank. Both may just be slow to display, or the API isn't surfacing them.

 Let me record the l-a3-120 result in  log.csv  per convention.

 ✓ grep -n "59588251" experiments/log.csv | cut -c1-120
 ✓ Read lines 30-30 in .\experiments\log.csv · 1 lines
 ✓ Edited .\experiments\log.csv +1 -1
 ✓ Edited .\experiments\log.csv +1 -1
 ✓ Edited .\TASKS.md +1 -1

 Done. Summary of what changed:

   •  gga-l-a3-120  scored 0.034 — recorded in  experiments/log.csv  and  TASKS.md . That's the worst Drex-side score yet (−0.035 vs exp2's 0.069), so the PRUNE+MAX_OPTIONS=120 stack is effectively dead on the LB, matching the earlier
     warning about capped grids starving mouse-heavy briefs.
   •  gga-fix-ar  (59531412) and 59537939 still show COMPLETE with no public score — nothing more I can pull via the API; the scores may just not be displayed.
   • Also updated the env-probe row to COMPLETE since its output is already in  kout_p3/probe_out/ .

 Net picture:  fix-rec  (RECOVERY=1, full options) at 0.093 remains the best Drex-side result, tied with the Gemma anchor. The uncommitted changes are in  experiments/log.csv  and  TASKS.md  — say the word if you want them committed.

 what does above results conclude for starting phase 3 

 Here's what the scoreboard says for Phase 3:

 What Phase 3 inherits

 System-1 baseline is now  fix-rec , not exp2. RECOVERY=1 on 512px drex with full options scored 0.093 — tied with the Gemma anchor and +0.024 over the old champion. That's the config the async planner should sit on top of. Caveat:
 single run, and two ablation scores (fix-ar, 59537939) are still hidden, so antirepeat/combined-flags aren't fully ruled out — but they shouldn't block starting.

 Dead ends confirmed:

   • PRUNE + MAX_OPTIONS cap: 0.034 — catastrophic. Don't carry it into Phase 3.
   • Gemma 31B dual-model in transformers: OOM at first forward (decompresses to bf16). vLLM isn't in the image either (env probe). The plan's S1/S2 variants are dead.

 What Phase 3 actually looks like now

 The planner must be a small VLM (~3–8B), an events-only approach, or dropped entirely — per the fallback order in  docs/phase3-small-vlm-candidates.md . The shortlist is already ranked: Qwen3-VL-8B-Instruct and Molmo-7B-D-0924 for the
 P3-A0c grounding eval, Qwen2.5-VL-7B as fallback.

 The real blocker isn't scores — it's the GPU

 The env probe ran on a Tesla T4 (14.6 GB), not the RTX Pro 6000, because  machine_shape  didn't take. If Phase-3 kernels keep landing on T4s:

   • Drex alone (~50–55 GB) wouldn't even fit — which suggests submission kernels get the big GPU but test kernels may not, or the shape field needs fixing in  kernel-metadata.json .
   • A bf16 7–8B planner (~16 GB) definitely won't fit a T4 alongside anything.

 Recommended order

   1. Fix/verify GPU shape first — a 5-min metadata check or tiny probe; everything else is moot if we can't get the right hardware.
   2. Paste the competition rules on external models (still missing — gates whether Molmo/Qwen are even legal).
   3. P3-A0c grounding eval on Qwen3-VL + Molmo once GPU and rules are confirmed.
   4. The two pending LB scores (fix-ar, 59537939) can land whenever — they refine flag choice but don't gate the planner work.

 Want me to check the  kernel-metadata.json   machine_shape / enable_gpu  fields and prep a minimal GPU-shape probe?
 Building a minimal GPU-shape probe — same as the env probe but with  competition_sources  attached, to test whether competition attachment is what selects the RTX Pro 6000.

 ✓ Wrote .\kaggle\p3-gpu-check_push\gga-p3-gpu-check.ipynb +61
 ✓ Wrote .\kaggle\p3-gpu-check_push\kernel-metadata.json +22
 ✓ /mnt/d/tools/Python/3_13_9/Scripts/kaggle.exe kernels push -p kaggle/p3-gpu-check_push 2>&1 | tail -5

 Pushed. Logging it in  log.csv  per convention:

 ✓ tail -1 experiments/log.csv | cut -c1-80; head -1 experiments/log.csv
 ✓ Ran command · Exited with code 0

 Done — here's the picture:

 What the metadata shows

 Every  kernel-metadata.json  already sets  "machine_shape": "NvidiaRtxPro6000"  — including the env probe that landed on a T4. So the field alone doesn't control GPU assignment (it's also not a standard Kaggle API field, so it's likely
 ignored).

 The correlation that does hold:

 ┌────────────────────────┬───────────────────────────┬──────────────────────────┐
 │ Kernel                 │  competition_sources      │ GPU seen                 │
 ├────────────────────────┼───────────────────────────┼──────────────────────────┤
 │  gga-p3-env-probe      │ none                      │ Tesla T4, 14.6 GB        │
 ├────────────────────────┼───────────────────────────┼──────────────────────────┤
 │  gga-p3-vram-check     │  generalist-gaming-agent  │ 94.97 GiB (RTX Pro 6000) │
 ├────────────────────────┼───────────────────────────┼──────────────────────────┤
 │ all submission kernels │  generalist-gaming-agent  │ RTX Pro 6000             │
 └────────────────────────┴───────────────────────────┴──────────────────────────┘

 Working hypothesis: attaching the competition is what gets you the competition accelerator, not  machine_shape .

 What I did

   • Built  kaggle/p3-gpu-check_push/  — a ~1 min notebook that reports GPU name/VRAM/nvidia-smi and whether competition data mounted, writing  gpu_check.json .
   • Its metadata is identical to the env probe except  competition_sources: ["generalist-gaming-agent"]  added.
   • Pushed as  dilipbdilipb/gga-p3-gpu-check  v1 (QUEUED) and logged the row in  experiments/log.csv .

 If it comes back RTX Pro 6000 → Phase-3 eval kernels just need the competition attached (which they likely want anyway for  kit/ ). If it's still a T4 →  machine_shape  is truly ignored and we need to find the real accelerator field or
 size the planner for 14.6 GB.

 Side note:  docs/phase3-small-vlm-candidates.md  line 12 already quotes the rules as allowing "free public external data and pretrained models" — worth re-checking that section since the earlier log said the rules page was unreachable;
 if you pasted it in, that gates Qwen/Molmo are cleared.
