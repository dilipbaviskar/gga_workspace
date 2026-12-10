#!/bin/bash
# Phase-3 P2 baseline testbed kernels (System-1-only; no planner).
# All Drex variants share: 512px, GGA_SEED=0, WARMUP=1, 19 testbed games x 120s,
# demo video + telemetry, --no-serve (test kernels - NEVER submit to the comp).
set -e
cd "$(dirname "$0")/.."
GAMES=$(cat kaggle/tb_games.txt)
PY=${PYTHON:-python}

# tb-drex-rec needs the P3-P1 MenuRecovery restructure (GGA_CLICK_FLOOR).
if ! grep -q "GGA_CLICK_FLOOR" src/gga_agent/config.py; then
  echo "WARNING: GGA_CLICK_FLOOR not in src/gga_agent/config.py - tb-drex-rec is BLOCKED on P3-P1"
fi

build() {
  local name=$1; shift
  "$PY" kaggle/build_notebook.py --no-serve --demo-video --demo-seconds 120 \
    --harness-input gga-testbed --game "$GAMES" \
    --env GGA_IMAGE_MAX_SIDE=512 --env GGA_SEED=0 --env GGA_WARMUP=1 "$@"
  mkdir -p "kaggle/${name}_push"
  cp kaggle/out/gga_submission.ipynb "kaggle/${name}_push/gga_submission.ipynb"
  if [ ! -f "kaggle/${name}_push/kernel-metadata.json" ]; then
    cat > "kaggle/${name}_push/kernel-metadata.json" <<EOF
{
  "code_file": "gga_submission.ipynb",
  "language": "python",
  "kernel_type": "notebook",
  "is_private": true,
  "enable_gpu": true,
  "enable_tpu": false,
  "enable_internet": false,
  "keywords": ["gpu"],
  "dataset_sources": ["dilipbdilipb/gga-testbed"],
  "kernel_sources": [],
  "competition_sources": ["generalist-gaming-agent"],
  "model_sources": ["nace-ai/drex-max/Transformers/v1/1"],
  "docker_image": "gcr.io/kaggle-private-byod/python@sha256:9a6bcfda6d03b2cd9aa347ee8c1bae62043328ed0f4afe9bda014e4f8bbf9435",
  "machine_shape": "NvidiaRtxPro6000",
  "id": "dilipbdilipb/${name}",
  "title": "GGA TB ${name#tb-}"
}
EOF
  fi
}

# System-1 baselines: every Phase-3 result is compared against these.
build tb-drex-base --env GGA_MAX_OPTIONS=255 --env GGA_ANTIREPEAT=0 --env GGA_RECOVERY=0 --env GGA_PRUNE=0
build tb-drex-new  --env GGA_MAX_OPTIONS=255 --env GGA_ANTIREPEAT=1 --env GGA_RECOVERY=0 --env GGA_PRUNE=0
build tb-drex-rec  --env GGA_MAX_OPTIONS=255 --env GGA_ANTIREPEAT=1 --env GGA_RECOVERY=1 --env GGA_CLICK_FLOOR=24 --env GGA_PRUNE=0
# build tb-drex-prune --env GGA_MAX_OPTIONS=120 --env GGA_ANTIREPEAT=0 --env GGA_RECOVERY=0 --env GGA_PRUNE=1   # dropped from default build (Phase-2.5 config)
# tb-gemma is unchanged (hand-built Gemma starter replay notebook in kaggle/tb-gemma_push).

echo DONE
