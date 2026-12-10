# Phase 3 — small VLM candidates for the planner (P3-A0c input)

Date: 2026-12-09. Research only — nothing built, pushed or submitted.

## 0. Rules on external models — NOT fully verified

**The Kaggle rules page (`kaggle.com/competitions/generalist-gaming-agent/rules`) could not be fetched** — kaggle.com
returns an empty/blocked page to non-browser fetches, and the kaggle CLI has no rules endpoint. Please paste the rules
page text so the exact wording can be quoted. Until then:

- Secondary summary (aicontest.info, checked 2026-11-25, not the official page): notebooks only, internet off,
  RTX Pro 6000 96 GB, **"you may use free public external data and pretrained models"** and "external data and models
  ... must meet reasonableness standards and cannot exclude others because of cost."
- Working assumption for this doc: pretrained weights are allowed **provided they are attached to the notebook**
  (Kaggle Models / Datasets), since internet is disabled. Whether *self-uploaded* weights to your own Kaggle
  Models/Datasets count as "public" is **unverified — confirm against the rules text**.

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
| 5 | **OS-Atlas-Pro-7B** (GUI-grounding specialist) | `OS-Copilot/OS-Atlas-Pro-7B` | ~15 GB | Apache 2.0 (verify) | **unverified** — HF only as far as search showed; upload path if rules allow | JSON `{"action":"click","coordinate":[x,y]}` on 0–1000 grid — explicitly GUI-tuned | Architecturally Qwen2-VL: card says `Qwen2VLForConditionalGeneration` + `AutoProcessor`; may load natively **unverified** |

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

## 4. Ranked shortlist (max 5) and P3-A0c recommendation

Ranking weighs grounding quality for *screen/UI* targets, offline-load risk, and Kaggle attachability.

1. **Qwen3-VL-8B-Instruct** — newest, explicit GUI-grounding marketing, verified Kaggle family, Apache 2.0, ~16.5 GB.
2. **Molmo-7B-D-0924** — most diverse (different tokenizer/coords/processor API: `<point>` tags vs 0–1000 text),
   verified Kaggle family, Apache 2.0, ~15.5 GB; remote-code risk is its main cost.
3. **Qwen2.5-VL-7B-Instruct** — safest transformers path, verified Kaggle family, Apache 2.0, ~16.6 GB.
4. **Florence-2-large-ft** — near-free (~1.6 GB), MIT, unique task-token grounding; semantic understanding is the
   weakest of the five.
5. **OS-Atlas-Pro-7B** — purpose-built GUI grounding but unverified on every axis (Kaggle, transformers v5, license).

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
| OS-Atlas-Pro-7B | Same classes as Qwen2-VL (`Qwen2VLForConditionalGeneration` + `AutoProcessor`) **if** it loads natively — unverified; may need its repo's processor code | Expects grounding question phrasing ("what is the position of the element ...?") and returns 0–1000 coords or JSON; parse like Qwen |

Suggested A0c kernel shape: one kernel per candidate (or one kernel looping over whichever model_sources were
attached), loading each planner **without** Drex (it fits alone even on a T4? — no: ~16 GB bf16 does NOT fit 14.6 GB;
see §3 GPU caveat). Scoring identical to plan: point-in-box hit rate ±2 % tol plus `sweep_rank` comparison on the
same labeled frames.

## 6. Open questions for you

1. Paste the competition rules page (external-data/model wording verbatim) — could not fetch it.
2. Confirm whether the probe's T4 assignment was expected; if kernels can land on T4, A0c needs a CPU-offload or
   smaller-candidate variant (Florence-2-large-ft at ~1.6 GB is the only one that fits a T4 comfortably).
3. Confirm you can create your own Kaggle Model/Dataset uploads for Florence-2 / OS-Atlas if their HF repos aren't
   mirrored on Kaggle Models.
