# P3-A1 — VRAM and Latency Spike: Implementation Plan

**Prepared:** 2026-12-11

**Purpose:** Track the P3-A1 implementation and evidence package for gate G2. Kernel runs are authorized only where recorded below; competition submissions remain out of scope.

Yes—P3-A3 is still a hard prerequisite for building and integrating the A1 kernels. Cross-checking the task prompt against the current worktree:

Dependency	Status
P3-B1 planner module	Complete: planner.py exists.
P3-A3 notebook packaging	Implemented and locally tested: planner variant, build options, repeatable --extra-cell, output path, and scripts/make_kernel_dir.py.
A1 spike harness/reader	Implemented and locally tested: p3_spike_cell.py, read_spike.py, and synthetic reader tests.
Prior Gemma result	Available: the earlier RTX Pro 6000 run recorded an OOM at first generation in the task log. You don’t need to repeat S1 just to begin implementation.
G1 grounding result	Gemma v3 complete: 2/24 click hits (8.3%), G1 FAIL. No OS-Atlas grounding result exists.
Prepared A1 kernel folders: p3-spike-s1, p3-spike-s2, and p3-spike-os-atlas-drex. S2 was pushed at the operator's explicit request and completed with an OOM on the first planner warm-up generation. The objects loaded, with 22.654 GiB free after setup, but generation tried to allocate another 442 MiB with only 65.62 MiB free. Drex-alone median was 0.5652 s; planner latency and contention are unavailable. This closes the packed-Gemma + plain-Transformers branch; do not repeat S1/S2. S1 remains prepared but unpushed. Gemma's G1 result is FAIL; small-VLM adoption remains UNKNOWN pending candidate-specific grounding and A2. The OS-Atlas A1 probe completed on an RTX PRO 6000: both loaded, 30.341 GiB free, setup 326.646 s, planner 0.181 s, Drex-alone/loaded medians 0.5623/1.0893 s, contention ratio 1.9372. G2 FAIL is limited to Drex contention.

## 1. Current position

The first Gemma feasibility kernel has already established an important result:

- `dilipbdilipb/gga-p3-vram-check` loaded Drex and the packed Gemma checkpoint, then failed with CUDA OOM during Gemma's first warm-up `generate`.
- The task log attributes this to `compressed-tensors` expanding the packed weights to bf16 during the first forward pass. The estimated combined footprint is about 50–55 GiB for Drex plus about 62 GiB for Gemma, against about 95 GiB available.
- This is a **no-go for the tested Gemma + plain Transformers path**, not a latency measurement. The failed run does not provide `planner_call_s` or `drex_under_planner_s`.
- The environment probe was also completed. Its T4 result came from a kernel without the competition attached; the later GPU check indicates that `competition_sources: ["generalist-gaming-agent"]` is necessary to obtain the competition accelerator. A `machine_shape` entry alone did not establish the GPU.

Do not treat the OOM as a defect to mask with a success-shaped fallback. Preserve it as a measured failure, make every run emit machine-readable failure-stage details, and only calculate G2 metrics when the relevant model actually loaded and generated.

## 2. Scope and dependencies

### In scope

1. Add the repeatable spike measurement cell and a results reader.
2. Prepare consistently named, metadata-checked kernel folders for the planned variants.
3. Add focused unit tests for result parsing and G2 classification.
4. Record the existing OOM and any subsequent results in `experiments/log.csv`.
5. [x] Record exact operator commands for push, status, and output retrieval; run only after explicit operator authorization.

### Dependencies / blockers

- **P3-B1 is complete:** `src/gga_agent/planner.py` provides `GemmaBackend`.
- **P3-A3 is implemented:** `kaggle/build_notebook.py` supports the planner setup variant, planner load options, repeatable `--extra-cell`, and `--output`; `scripts/make_kernel_dir.py` prepares metadata and notebook folders. Focused tests confirm existing variants remain byte-identical.
- **G1 Gemma result is measured and fails:** 2/24 click hits (8.3%). This does not establish OS-Atlas grounding quality or an A2 decision.
- **Original P3-A1 scope was prepare-only.** On 2026-12-11 the operator explicitly authorized verifying policy/packaging and then uploading, pushing, and running a candidate-specific OS-Atlas + Drex A1 kernel if allowed. No competition submission is authorized.

## 3. Deliverables

| Path | Purpose |
|---|---|
| `kaggle/p3_spike_cell.py` | Post-package cell that records planner-load outcome, VRAM, planner generation latency, Drex latency, and contention where measurable. |
| `scripts/read_spike.py` | Reads downloaded per-variant outputs, validates fields, prints a comparison table and criterion-specific G2 verdicts. |
| `tests/test_read_spike.py` | Synthetic reader tests: pass, VRAM failure, contention failure, model-load/OOM failure, and missing-field/unknown cases. |
| `scripts/package_spike_frames.py`, `kaggle/p3_spike_frames_cell.py` | Embed four real menu frames as a notebook cell under the 1 MB limit. |
| `kaggle/p3-spike-s1_push/`, `p3-spike-s2_push/`, `p3-spike-os-atlas-drex_push/` | Prepared notebooks and metadata; OS-Atlas variant is a candidate-specific feasibility probe, not a model selection. Use distinct names to disambiguate the old S3 definition. |
| `experiments/log.csv` | One row per prepared or executed variant, with measured results and status clearly distinguished. |

Use the existing `kaggle/p3-vram-check_push/` and its recorded output as the S1 historical evidence. Do not overwrite that original notebook or describe its `vram_check.json` as if it were the new `p3_spike.json` schema.

## 4. Measurement contract

### 4.1 JSON outputs

The setup/load block should write `/kaggle/working/planner_status.json` even when planner loading fails. The spike cell should independently write `/kaggle/working/p3_spike.json` in a `finally`-safe path, including when planner loading or generation fails.

Recommended fields:

```json
{
  "schema_version": 1,
  "variant": "p3-spike-s1",
  "gpu_name": "reported device name",
  "total_vram_gb": null,
  "free_vram_after_setup_gb": null,
  "used_vram_after_setup_gb": null,
  "drex_loaded": null,
  "planner_loaded": false,
  "planner_error_stage": null,
  "planner_error": null,
  "planner_warmup_ok": false,
  "planner_call_s": null,
  "planner_generated_tokens": null,
  "planner_tokens_per_s": null,
  "drex_alone_median_s": null,
  "drex_under_planner_median_s": null,
  "drex_contention_ratio": null,
  "vram_peak_allocated_gb": null,
  "setup_wall_s": null
}
```

Use JSON `null` for measurements that were not possible; never use zero to mean “not measured.” Include exception type/message and stage (planner load, warm-up, timed generate, Drex-alone probe, or contention probe) in the JSON and printed output. Keep credentials, environment dumps, and model contents out of logs.

### 4.2 Sampling and timing

- Capture setup start at the beginning of the generated setup cell with `time.perf_counter()`. Once Drex and the planner load block finish, record `setup_wall_s` and free/total memory. This measures the setup cell, not Kaggle queue time.
- Call `torch.cuda.synchronize()` immediately before and after each timed GPU operation. Warm up before timing; the timed planner call uses the same 1600×900 synthetic image, `Click PLAY to start.` brief, `start` reason, and 48-token ceiling from the task spec.
- Construct `GemmaBackend` with the loaded module globals `planner_model` and `planner_processor`. Record the actual generated token count if available; calculate tokens/sec only when that count and elapsed time are valid.
- Measure Drex using the real input structure used by `DrexPolicy.warmup` in `src/gga_agent/policies/drex.py`, not a guessed request shape: 512 px image, 100 click options plus `wait`, 8 timed predictions, median reported.
- When a planner is available, repeat the Drex samples while a daemon worker performs planner generation. Use a stop event and `try/finally` so the worker is stopped even on exceptions. Report `drex_contention_ratio = under_planner_median / alone_median`.
- Measure peak allocated memory separately from post-load free VRAM. Reset peak stats only after recording load-time memory; label the resulting peak as a post-load/probe peak, not a model-load peak.
- If planner setup fails, still run the Drex-alone measurement and write both JSON files. Contention and planner latency remain `null`.

### 4.3 G2 rules

The reader should apply the plan's criteria independently and then give an overall verdict:

| Criterion | Pass condition | On absent/invalid evidence |
|---|---|---|
| Both models loaded | Drex and planner are resident and both `drex_loaded == true` and `planner_loaded == true` | FAIL if a recorded load/OOM error; otherwise UNKNOWN |
| VRAM headroom | At least 8 GiB free after both loads | FAIL below 8 GiB; UNKNOWN if no measurement |
| Setup time | Less than 600 seconds | FAIL at/above 600 seconds; UNKNOWN if absent |
| Planner latency | Less than 15 seconds for the measured call | FAIL at/above 15 seconds; UNKNOWN if no valid call |
| Drex contention | Median under planner load is no more than 1.2× the alone median | FAIL above 1.2×; UNKNOWN if planner could not run |

Overall G2 is PASS only if all criteria pass. A recorded OOM means the tested variant fails G2; it does not convert other unavailable measurements into passes. The report must distinguish `FAIL` from `UNKNOWN` and name the first failure stage.

## 5. Variant plan and decision points

There are two conflicting definitions of “S3” in the historical planning documents: the original phase plan says S3 may be a small VLM if G1 requests it; the detailed P3-A1 prompt defines S3 as Gemma with dequantization enabled to capture its failure mode. Keep names unambiguous in artifacts and logs:

| ID | Configuration | Treatment |
|---|---|---|
| S1 / `p3-spike-s1` | Gemma packed (`planner-dequant=0`), `remove_dispatch=1` | Existing `p3-vram-check` is prior evidence for this path: OOM at first generation. Preserve it as historical S1 evidence. Do not spend a duplicate run unless the new harness must verify the new output schema. |
| S2 / `p3-spike-s2` | Gemma packed (`planner-dequant=0`), `remove_dispatch=0` | Completed once: planner objects loaded, then first warm-up generation OOM'd. This closes the packed-Gemma + plain-Transformers branch; do not repeat S1/S2. No contention/latency comparison is possible. |
| S3-Gemma / `p3-spike-s3-gemma` | Gemma dequantized (`planner-dequant=1`) | Optional diagnostic only. The documented estimate is beyond available memory with Drex. Skip unless an explicit measurement of load-stage failure is needed; keep the setup fail-soft. |
| S-small / `p3-spike-small-<candidate>` | Candidate-specific small VLM, with its own load backend and metadata | Not part of the Gemma comparison. OS-Atlas-Pro-7B + Drex is authorized for a feasibility-only A1 probe after the Gemma G1 failure; this does not select it for adoption or replace candidate-specific G1/A2. |

The current evidence makes the packed Gemma + plain Transformers path a no-go and Gemma G1 fails. The OS-Atlas A1 probe measures only whether its model can coexist with Drex; it does not establish grounding quality. A repeated Gemma run is not needed. Do not claim a complete latency comparison for Gemma; those metrics are unavailable because the planner never reached a valid forward pass.

## 6. Implementation sequence

### Step 1 — Complete A3 prerequisites

Implement A3 as described in `phase3-prompts.md` before generating A1 notebooks:

1. Add `planner` to `--setup-variant`, and add build-time `--planner-dequant`, `--planner-remove-dispatch`, repeatable `--extra-cell`, and setup timing support.
2. Keep loading fail-soft, but emit `planner_status.json` with `ok`, stage, error, and post-load memory. Keep planner globals set to `None` after failure.
3. Add `scripts/make_kernel_dir.sh` or the repository-approved equivalent. It must copy the built notebook and baseline metadata, set the exact kernel ID/title, retain `competition_sources: ["generalist-gaming-agent"]`, and attach both required model sources for Gemma variants.
4. Test that the base output is byte-identical when no planner options or extra cell are used, and compile every generated code cell.

Do not duplicate the A3 implementation in A1. If A3 fails its tests, stop before preparing spike folders and record the blocker.

### Step 2 — Implement the spike cell

Add `kaggle/p3_spike_cell.py` following §4. It should:

1. Validate that the expected `model` global exists; report an explicit stage error if not.
2. Read `planner_model`/`planner_processor` without assuming they loaded. Never import or construct Gemma if setup reported a failure.
3. Record GPU name, `torch.cuda.mem_get_info()` free/total, and memory after setup.
4. Measure Drex-alone latency using the existing warm-up row shape.
5. If the planner exists, run one warm-up generation, then the timed generation, and then the Drex-under-planner contention sample.
6. Always emit valid JSON and a concise stdout summary; do not swallow errors or report successful latency after an exception.

### Step 3 — Implement the results reader

Add `scripts/read_spike.py <output-dir> [<output-dir> ...]`.

- Read `p3_spike.json` and `planner_status.json` from each output directory; tolerate a missing file as `UNKNOWN`, not as a fabricated default.
- Validate JSON types and required fields. Include `variant`, `planner_loaded`, free VRAM, setup time, planner latency/tokens/sec, Drex-alone and under-planner medians, ratio, error stage, and per-criterion PASS/FAIL/UNKNOWN.
- Print one row per variant plus a G2 verdict and named failure criterion.
- Exit non-zero for malformed JSON or unreadable paths; a legitimate recorded OOM is data and should print FAIL without being treated as a reader crash.
- Preserve the source directory in the output so results remain traceable to downloaded Kaggle artifacts.

### Step 4 — Add focused tests

Create synthetic fixtures under `tests/` rather than depending on Kaggle output:

1. All metrics satisfy thresholds → overall PASS.
2. Free VRAM is below 8 GiB → FAIL with the VRAM criterion named.
3. Contention ratio exceeds 1.2 → FAIL with contention named.
4. `planner_status.json` records OOM and spike output has null planner metrics → FAIL for that variant, Drex-alone result retained.
5. Missing metrics/files → UNKNOWN for those criteria; no zero-filled measurement.
6. Malformed JSON/wrong field types → clear error and non-zero reader exit.
7. Threshold boundaries: setup exactly 600 seconds, planner call exactly 15 seconds, ratio exactly 1.2, and free VRAM exactly 8 GiB. Check the stated strict/inclusive semantics.

### Step 5 — Prepare notebooks and local validation

Build each selected variant sequentially because `kaggle/out/gga_submission.ipynb` is overwritten on every build. The helper should copy each result into its own push folder immediately. Use `--demo-seconds 0` and `--no-serve`; these are measurement kernels, not submissions.

## 7. Commands

Commands below assume the A3 CLI/helper additions from §6 Step 1 have landed. Run them from the repository root in PowerShell, except the helper invocations which use Bash (for example Git Bash). The current OS-Atlas folder was rebuilt after adding exact generated-token reporting; its notebook matches the prepared copy.

### Local tests and generated notebook checks

```powershell
python -m pytest -q tests\test_build_notebook.py tests\test_make_kernel_dir.py tests\test_read_spike.py tests\test_os_atlas_backend.py
git diff --check
```

The historical S1 and S2 build commands are retained below for reproducibility only. Do not repeat their equivalent Gemma runs; S2 already verified the new output schema.

```powershell
$s1 = Join-Path $env:TEMP 'p3-spike-s1.ipynb'
python kaggle\build_notebook.py --setup-variant planner --planner-dequant 0 --planner-remove-dispatch 1 --no-serve --demo-seconds 0 --extra-cell kaggle\p3_spike_cell.py --env GGA_POLICY=drex --env P3_SPIKE_VARIANT=p3-spike-s1 --output $s1
python scripts\make_kernel_dir.py p3-spike-s1 dilipbdilipb/p3-spike-s1 "P3 Spike S1" --planner --notebook $s1

$s2 = Join-Path $env:TEMP 'p3-spike-s2.ipynb'
python kaggle\build_notebook.py --setup-variant planner --planner-dequant 0 --planner-remove-dispatch 0 --no-serve --demo-seconds 0 --extra-cell kaggle\p3_spike_cell.py --env GGA_POLICY=drex --env P3_SPIKE_VARIANT=p3-spike-s2 --output $s2
python scripts\make_kernel_dir.py p3-spike-s2 dilipbdilipb/p3-spike-s2 "P3 Spike S2" --planner --notebook $s2
```

Optional dequantized Gemma diagnostic:

```powershell
$s3 = Join-Path $env:TEMP 'p3-spike-s3-gemma.ipynb'
python kaggle\build_notebook.py --setup-variant planner --planner-dequant 1 --planner-remove-dispatch 1 --no-serve --demo-seconds 0 --extra-cell kaggle\p3_spike_cell.py --env GGA_POLICY=drex --env P3_SPIKE_VARIANT=p3-spike-s3-gemma --output $s3
python scripts\make_kernel_dir.py p3-spike-s3-gemma dilipbdilipb/p3-spike-s3-gemma "P3 Spike S3 Gemma" --planner --notebook $s3
```

Before any operator push, inspect each metadata file and notebook:

```powershell
Get-Content kaggle\p3-spike-s1_push\kernel-metadata.json
Get-Content kaggle\p3-spike-s2_push\kernel-metadata.json
```

For Gemma variants, confirm exact `id`, `enable_gpu: true`, `enable_internet: false`, `competition_sources` includes `generalist-gaming-agent`, and `model_sources` includes Drex and Gemma. For the OS-Atlas probe, confirm Drex and `dilipbdilipb/os-atlas-pro/Transformers/os-atlas-pro-7b/1`. Confirm the notebook contains no demo/serve cells and exactly one spike cell.

### Authorized OS-Atlas A1 execution

The original task was prepare-only. On 2026-12-11 the operator authorized policy/packaging verification followed by model upload, kernel push, and run if allowed. The OS-Atlas model variation v1 is READY and the A1 kernel v1 has completed:

```powershell
kaggle kernels push -p kaggle\p3-spike-os-atlas-drex_push
kaggle kernels status dilipbdilipb/p3-spike-os-atlas-drex
kaggle kernels output dilipbdilipb/p3-spike-os-atlas-drex -p kaggle\p3-spike-os-atlas-drex_out
python scripts\read_spike.py kaggle\p3-spike-os-atlas-drex_out
```

Do not repeat the already completed S2 run. Only run the S3-Gemma commands if the optional diagnostic is approved:

```powershell
kaggle kernels push -p kaggle\p3-spike-s3-gemma_push
kaggle kernels status dilipbdilipb/p3-spike-s3-gemma
kaggle kernels output dilipbdilipb/p3-spike-s3-gemma -p kaggle\p3-spike-s3-gemma_out
python scripts\read_spike.py kaggle\p3-spike-s1_out kaggle\p3-spike-s2_out kaggle\p3-spike-s3-gemma_out
```

Pull output only after the kernel reaches a terminal state. If Kaggle reports a T4, inspect `competition_sources` first; do not compare that run to the RTX Pro 6000 result as though the hardware were equivalent. Do not launch multiple large model-load kernels concurrently.

## 8. Completion checklist

- [x] A3 prerequisite landed; base-byte-identity and generated-cell compilation tests pass.
- [x] Spike cell ran on S2, emitted valid JSON for the warm-up OOM, and retained Drex-alone timing.
- [x] Reader and synthetic tests cover thresholds, OOM, missing data, and malformed data.
- [x] Prepared S1/S2 metadata has the competition attached and both model sources.
- [x] Existing OOM is cited as prior S1 evidence; prepared variants are separately identified.
- [x] `experiments/log.csv` records the S2 output path, measured values, OOM stage, and unavailable metrics as null.
- [x] G2 classification reports FAIL for the packed-Gemma configuration; planner latency/contention remain unavailable, not inferred.
- [x] No competition submission occurred; S2 and the OS-Atlas feasibility kernel were pushed only after explicit operator requests.
- [x] OS-Atlas + Drex feasibility kernel completed with GPU, competition, Drex, and OS-Atlas model sources; G2 is FAIL on contention only.
- [x] Verify uploaded OS-Atlas model variation and classify the A1 result. This result does not substitute for OS-Atlas G1 or an A2 selection.

S2 OOM'd on its first planner warm-up generation, confirming the no-go for packed Gemma + plain Transformers. Stop equivalent Gemma runs. OS-Atlas passed load, headroom, setup, and planner-latency checks but failed the contention limit; its A1 feasibility result is not a grounding evaluation. Adoption remains gated on candidate-specific G1/A0c grounding results and the A2 choice.

## 9. P3-A1b duty-cycled contention probe

The A1b variant is a prepare-only follow-up to the completed OS-Atlas + Drex feasibility probe. The prior continuous-load ratio of `1.9372` is historical evidence from `kaggle/p3-spike-os-atlas-drex_out/p3_spike.json`; it is not an A1b result and does not replace the new measurements.

The new spike cell embeds the four real menu frames from `experiments/menu_frames` in a generated cell smaller than 1 MB. It records full raw output, generated-token count, and latency for one OS-Atlas grounding call each for PLAY, START, OK, and RESTART. It then runs one planner call every four seconds for a 90-second duty-cycle window while collecting at least 60 sequential Drex decisions. It records each Drex latency, median, p95, max, median inflation, the share exceeding 1.2 times the Drex-alone median, and the sum of measured planner call times divided by the 90-second window. The separate continuous planner loop remains labeled as the worst-case figure.

The reader prints three distinct classifications:

- **Events mode:** base model/VRAM/setup/planner criteria plus Drex p95 <= 1.5 s, median inflation <= 25%, and a reported delayed-decision share.
- **Periodic mode:** the same base criteria plus the 1.2x median ratio on the duty-cycled sample. This is a separate, stricter verdict; it is not the continuous-load result.
- **Legacy G2 / worst case:** retains the original 1.2x criterion on the continuous planner-load sample where available.

No A1b run has been performed. All A1b measurements and verdicts remain unavailable until output is pulled from a later authorized run. The prepared variant is `p3-spike-os-atlas-drex-a1b`; it does not overwrite the historical A1 kernel or output folder.

### Prepare and validate locally

From the repository root in PowerShell:

```powershell
python scripts\package_spike_frames.py
$a1b = Join-Path $PWD 'kaggle\out\p3-spike-os-atlas-drex-a1b.ipynb'
python kaggle\build_notebook.py --setup-variant planner --planner-backend os-atlas --no-serve --demo-seconds 0 --extra-cell kaggle\p3_os_atlas_backend.py --extra-cell kaggle\p3_spike_frames_cell.py --extra-cell kaggle\p3_spike_cell.py --env GGA_POLICY=drex --env P3_SPIKE_VARIANT=p3-spike-os-atlas-drex-a1b --output $a1b
python scripts\make_kernel_dir.py p3-spike-os-atlas-drex-a1b dilipbdilipb/p3-spike-os-atlas-drex-a1b "P3 Spike OS-Atlas + Drex A1b" --model-source dilipbdilipb/os-atlas-pro/Transformers/os-atlas-pro-7b/1 --notebook $a1b
python -m pytest -q tests\test_build_notebook.py tests\test_package_spike_frames.py tests\test_read_spike.py tests\test_os_atlas_backend.py
git diff --check
```

Inspect `kaggle\p3-spike-os-atlas-drex-a1b_push\kernel-metadata.json` before any push. Confirm the exact kernel ID, GPU enabled, internet disabled, `competition_sources` includes `generalist-gaming-agent`, and `model_sources` includes both `nace-ai/drex-max/Transformers/v1/1` and `dilipbdilipb/os-atlas-pro/Transformers/os-atlas-pro-7b/1`. Confirm the notebook contains backend, frame, and spike cells in that order, with no demo or serve cell.

### Later operator commands (not run)

Only after explicit operator authorization, from the repository root:

```powershell
kaggle kernels push -p kaggle\p3-spike-os-atlas-drex-a1b_push
kaggle kernels status dilipbdilipb/p3-spike-os-atlas-drex-a1b
kaggle kernels output dilipbdilipb/p3-spike-os-atlas-drex-a1b -p kaggle\p3-spike-os-atlas-drex-a1b_out
python scripts\read_spike.py kaggle\p3-spike-os-atlas-drex-a1b_out
```

Wait for a terminal kernel status before pulling. The preparation task must stop before `kaggle kernels push`, status checks, output pulls, or competition submissions.

The A1b implementation and notebook preparation commit message is: `Phase-3 A1b: duty-cycled contention measurement`.

## 10. References

- [Phase 3 task plan](./phase-3-task-plan.md) — §3 gates, §A1 measurement design, §A3 packaging assumptions, §6 command cheat-sheet, §7 kill criteria.
- [Phase 3 prompts](./phase3-prompts.md) — P3-A3 and P3-A1 detailed requirements and acceptance tests.
- [Phase 3 task logs](./phase-3-task-logs.md) — prior `gga-p3-vram-check` OOM, root-cause note, environment probe and GPU assignment finding.
- [Notebook builder](./kaggle/build_notebook.py) — current CLI and setup/package/demonstration/serve-cell construction.
- [Prior VRAM-check metadata](./kaggle/p3-vram-check_push/kernel-metadata.json) — historical model/competition sources and kernel settings.
- [Drex policy](./src/gga_agent/policies/drex.py) — canonical warm-up request shape for the synthetic latency probe.
- [Planner module](./src/gga_agent/planner.py) — `GemmaBackend` interface used by the spike cell.
- [OS-Atlas backend cell](./kaggle/p3_os_atlas_backend.py) — candidate-specific grounding prompt and generation interface.
- [Frame-cell generator](./scripts/package_spike_frames.py) — embeds source menu frames for the offline kernel.
- [Spike result reader](./scripts/read_spike.py) — legacy G2, events-mode, and periodic-mode classifications.
- [Small-VLM candidate research](./docs/phase3-small-vlm-candidates.md) — environment probe findings and candidate shortlist; not a substitute for the A2 decision.
- [Pending-kernel push helper](./scripts/push_pending.sh) — existing serialized/retry push workflow; the OS-Atlas kernel push is specifically authorized after its model source is verified.

**Prior A1 implementation commit message:** `Phase-3 A1: VRAM/latency spike cell, kernels and reader`
