# Phase 3 — small VLM candidates for the planner (P3-A0c input)

Last updated: 2026-12-11. OS-Atlas A1 feasibility run completed; it passed loading, headroom, setup-time, and planner-latency checks, but failed the Drex-contention criterion. G1 grounding remains unmeasured.

## 0. Rules on external models — official page checked

The official [competition rules, section 6](https://www.kaggle.com/competitions/generalist-gaming-agent/rules)
state that external data and models are acceptable unless specifically prohibited by the host, subject to a
reasonableness standard. The same section requires external data to be publicly accessible at no cost to participants
or meet that standard. OS-Atlas-Pro-7B is published under Apache 2.0 at no cost; no model-specific prohibition was
shown on the rules page. The offline kernel must attach the model files rather than depend on internet access.

## 1. Environment facts (from `gga-p3-env-probe`, COMPLETE — `kout_p3/probe_out/probe.json`)

| Fact | Value | Consequence |
|---|---|---|
| transformers | **5.16.1** | Major-version v5 — any candidate must be natively supported there; `trust_remote_code` still works offline if the .py ships in the model dir |
| torch | 2.11.0+cu128, CUDA ok | bf16 fine |
| vLLM, flash-attn, compressed-tensors, autoawq/gptq, optimum | **all NOT INSTALLED** | no vLLM path, no flash-attn; plain eager/sdpa transformers only |
| bitsandbytes | NOT INSTALLED | but a hash-verified `bitsandbytes-0.50.2` wheel already exists as dataset `dilipbdilipb/gga-bnb-wheel` |
| accelerate 1.14, peft 0.20, torchao, einops 0.8.2, timm | present | `device_map`/`dtype` loads OK; Molmo's einops dep satisfied |
| qwen_vl_utils | NOT in pip freeze | avoid or vendor the single-file package; single-image use may not need it (unverified) |
| python 3.13.15 | — | remote-code models must be 3.13-clean |
| RAM 31.3 GB, 4 vCPU | — | CPU-offload fallback is tight; prefer GPU-resident |
| **GPU reported: Tesla T4 14.6 GB** | — | ⚠️ metadata had `machine_shape: NvidiaRtxPro6000` but the run landed on a T4. Either the shape field didn't take or T4s are being assigned. **Verify GPU assignment on the next probe push before trusting any VRAM numbers or running a ~16 GB model eval on it.** |

Drex uses ~50–55 GB of the 96 GB RTX Pro 6000 → planner budget ≈ **≤ ~20 GB bf16** (per task). All shortlisted
candidates below fit that; activations at 768 px add a few GB.

## 2. Candidate comparison

Legend: Kaggle Models = presence on kaggle.com/models (**verified** = page found via search; **unverified** = not
found or page not checkable). "Transformers v5" = expected to load with plain `transformers` 5.16.1 — all rows are
**unverified against v5 until the A0c kernel actually loads them**.

| # | Model | Source / HF repo | bf16 size | License | Kaggle Models | Grounding output | Transformers status |
|---|-------|------------------|-----------|---------|---------------|------------------|---------------------|
| 1 | **Qwen3-VL-8B-Instruct** | `Qwen/Qwen3-VL-8B-Instruct` | ~16.5 GB | Apache 2.0 | **verified**: `qwen-lm/qwen-3-vl` (24 variations; quickstart shows slug pattern `transformers/235b-a22b-instruct`, so `8b-instruct` expected — verify exact slug) | Points/boxes on **0–1000 normalized grid**, JSON or text; marketed for GUI/computer-use grounding | Native (`Qwen3VLForConditionalGeneration`); needs transformers ≥4.57, image has 5.16.1 |
| 2 | **Molmo-7B-D-0924** | `allenai/Molmo-7B-D-0924` | ~15.5 GB | Apache 2.0 | **verified family**: `allenai/molmo` (PyTorch v1); whether `7b-d-0924` is an attachable variation slug is **unverified** | Native pointing: `<point x=".." y=".."/>` tags — purpose-built for point grounding | `AutoModelForCausalLM` + **`trust_remote_code=True`** (modeling_molmo.py ships in repo, works offline); needs einops (present) |
| 3 | **Qwen2.5-VL-7B-Instruct** | `Qwen/Qwen2.5-VL-7B-Instruct` | ~16.6 GB | Apache 2.0 | **verified**: `qwen-lm/qwen2.5-vl` (56 notebooks; per-size variants exist, exact 7B slug unverified) | Points/boxes, absolute or JSON formats on 0–1000 grid | Native (`Qwen2_5_VLForConditionalGeneration`) since transformers 4.49 — longest-proven of the list |
| 4 | **Florence-2-large-ft** | `microsoft/Florence-2-large-ft` | ~1.6 GB | MIT | **unverified** (not found on kaggle.com/models; can be uploaded as own Model/Dataset if rules allow) | Task-token detection `<OD>` → boxes quantized 0–999; no chat, prompt = task string | Native `AutoModelForCausalLM` (transformers ≥4.45); v5 support **unverified** |
| 5 | **OS-Atlas-Pro-7B** (GUI action model) | `OS-Copilot/OS-Atlas-Pro-7B` | 16.58 GB (15.44 GiB) BF16 | Apache 2.0 | Public `dilipbdilipb/os-atlas-pro` mirror verified; variation v1 READY (16,594,383,745 bytes) | `CLICK <point>[[x,y]]</point>`; OS-Atlas README documents points/boxes normalized to 0–1000 | Native Qwen2-VL `Qwen2VLForConditionalGeneration`; offline load and generation verified in the A1 feasibility kernel |

Also considered and deprioritized:

- **UI-TARS-7B-DPO** (ByteDance, Apache 2.0, ~15 GB): strongest GUI-agent pedigree, but needs its own repo
  (`ui_tars` package / custom processor) — high offline-packaging risk; Kaggle availability unverified.
- **ShowUI-2B** (~4 GB): LLaVA-derived custom architecture — no plain-transformers path; likely dead offline.
- **InternVL2.5-8B, MiniCPM-V, Ovis2**: all need `trust_remote_code` + extra pip deps not in the image.
- **SmolVLM2-2.2B, Idefics3-8B, PaliGemma-2, Granite-Vision, Phi-4-multimodal**: loadable-ish but noticeably weaker
  point-grounding than rows 1–3 for this use case; keep as fallback tier.
- **Gemma 3 4B IT** (~8.6 GB): same family as the failing 31B; grounding unproven; only if all else fails.

## 3. Env-probe impact on viability

- transformers 5.16.1 covers all shortlisted archs **in principle**; v5 is a major bump, so treat every
  "native support" claim as unverified until the A0c kernel prints a successful load.
- No vLLM → all candidates run eager bf16; at ~16 GB weights plus Drex 50–55 GB the fit is comfortable on the
  96 GB card (~70–75 GB total) but must be measured in A1.
- The T4-vs-RTX-Pro-6000 discrepancy means **the A0c eval kernel itself may land on a 14.6 GB T4**, where a 16 GB
  bf16 planner does NOT fit. Either fix `machine_shape` handling, run A0c with the model CPU-offloaded / bf16 on
  T4 (too slow?), or wait for an RTX Pro 6000 assignment. This is now the top logistics risk — higher than model choice.
- bitsandbytes wheel exists if 8-bit planner loading is wanted later (bnb 0.50.2 on torch 2.11 — compat unverified).
- OS-Atlas-Pro's upstream inference example imports `qwen_vl_utils`, which the probe did not find. The A1 candidate
  cell uses the Transformers processor with a local PIL image directly; this single-image path worked in the
  feasibility kernel, so no additional dependency or internet access was needed.

## 4. Ranked shortlist (max 5) and P3-A0c recommendation

Ranking weighs grounding quality for *screen/UI* targets, offline-load risk, and Kaggle attachability.

1. **Qwen3-VL-8B-Instruct** — newest, explicit GUI-grounding marketing, verified Kaggle family, Apache 2.0, ~16.5 GB.
2. **Molmo-7B-D-0924** — most diverse (different tokenizer/coords/processor API: `<point>` tags vs 0–1000 text),
   verified Kaggle family, Apache 2.0, ~15.5 GB; remote-code risk is its main cost.
3. **Qwen2.5-VL-7B-Instruct** — safest transformers path, verified Kaggle family, Apache 2.0, ~16.6 GB.
4. **Florence-2-large-ft** — near-free (~1.6 GB), MIT, unique task-token grounding; semantic understanding is the
   weakest of the five.
5. **OS-Atlas-Pro-7B** — purpose-built GUI action model with native Qwen2-VL loading and known coordinate scale;
   requires a self-hosted Kaggle mirror and in-kernel validation.

**Run through P3-A0c (grounding eval): #1 Qwen3-VL-8B-Instruct and #2 Molmo-7B-D-0924.**
Rationale: they differ in architecture, output format (0–1000 grid vs `<point>` tags) and processor API, so the eval
tells us which *interface* `planner.py` should standardize on, not just which weights are better. Qwen2.5-VL-7B is the
drop-in fallback if Molmo's `trust_remote_code` breaks under transformers 5.16.1 or its Kaggle variation slug is
missing — it is ~90 % of Qwen3-VL's path with a longer support history.

## 5. Packaging changes each candidate needs

Common to all:

- `kernel-metadata.json`: add the model to `model_sources` alongside
  `nace-ai/drex-max/Transformers/v1/1` (planner kernels only; A0c needs no Drex).
  Format follows `owner/name/Framework/variation/version`, e.g. expected
  `qwen-lm/qwen-3-vl/Transformers/8b-instruct/<ver>` — **verify the exact variation slug in the Kaggle UI before
  pushing** (the API slug list is not fetchable from CLI).
- `kaggle/build_notebook.py`: new `--setup-variant planner` block (already sketched in `phase-3-task-plan.md` §A3)
  generalized so the model dir is a parameter, not hardcoded to the Gemma path; keep the fail-soft
  `planner_status.json` pattern. The planner load must NOT reuse the `dequantize/remove_dispatch`
  compressed-tensors path — these are plain bf16 checkpoints.
- `src/gga_agent/planner.py`: backend interface per candidate (below); `GemmaBackend`'s `apply_chat_template` +
  `START` prefix trick only applies to chat-template models.

Per candidate:

| Candidate | Load code | Prompt / parse changes |
|---|---|---|
| Qwen3-VL-8B / Qwen2.5-VL-7B | `AutoProcessor.from_pretrained(dir)` + `AutoModelForImageTextToText.from_pretrained(dir, dtype=torch.bfloat16, device_map='cuda')` (or the family-specific `*ForConditionalGeneration`); pass PIL image directly to `processor(text=..., images=[img])` — verify whether `qwen_vl_utils` is needed for single images (probably not; vendor it if it is) | Same chat-template flow as `GemmaBackend`, but **ask for 0–1000 normalized coordinates**; parse the trailing numbers/JSON. Qwen2.5-VL grounding prompts conventionally use phrases like "point to the X" — tune on A0 frames |
| Molmo-7B-D | `AutoProcessor`/`AutoModelForCausalLM.from_pretrained(dir, trust_remote_code=True, dtype='auto', device_map='auto')`; uses `processor.process(images=[pil], text=...)` — **different API, not chat template** | Output `<point x=".." y=".."/>`; parse the tag attributes; coordinates are relative to image size — confirm the exact normalization (0–100 vs pixels) on first output before wiring `take_click` |
| Florence-2-large-ft | `AutoProcessor` + `AutoModelForCausalLM.from_pretrained(dir, dtype=torch.bfloat16)`; prompt is a task string (`'<OD>'` for detection) | Returns text like `label<loc_x><loc_y>...` with coords quantized 0–999 — needs a dedicated parser producing the box center; no chat/reasoning, weakest semantics |
| OS-Atlas-Pro-7B | `Qwen2VLForConditionalGeneration` + `AutoProcessor`, `dtype=torch.bfloat16`, `device_map='cuda'`, and local-only files; native class exists in Transformers 5.16.1 | GUI action prompt; emits `CLICK <point>[[x,y]]</point>`; coordinates use the OS-Atlas 0–1000 normalized grid |

Suggested A0c kernel shape: one kernel per candidate (or one kernel looping over whichever model_sources were
attached), loading each planner **without** Drex (it fits alone even on a T4? — no: ~16 GB bf16 does NOT fit 14.6 GB;
see §3 GPU caveat). Scoring identical to plan: point-in-box hit rate ±2 % tol plus `sweep_rank` comparison on the
same labeled frames.

## 6. Open questions

1. Confirm whether the probe's T4 assignment was expected; if kernels can land on T4, A0c needs a CPU-offload or
   smaller-candidate variant (Florence-2-large-ft at ~1.6 GB is the only one that fits a T4 comfortably).
2. The OS-Atlas public Kaggle variation v1 is READY and attached to the completed A1 kernel. The run measured
   30.341 GiB free after setup (326.646 s setup), 0.181 s planner latency, and Drex contention ratio 1.9372,
   exceeding the 1.2 limit. G2 is therefore FAIL on contention only.
3. OS-Atlas has not been evaluated on our labeled frames; this A1 coexistence probe does not establish G1 grounding
   quality or an A2 model decision.
