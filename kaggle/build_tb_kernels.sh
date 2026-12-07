#!/bin/bash
set -e
cd /mnt/e/Workspace/python-ws/gga_workspace
GAMES=$(cat kaggle/tb_games.txt)
PY=/mnt/d/tools/Python/3_13_9/python.exe
build() {
  local name=$1; shift
  "$PY" kaggle/build_notebook.py --no-serve --demo-video --demo-seconds 120 \
    --harness-input gga-testbed --game "$GAMES" "$@"
  mkdir -p "kaggle/${name}_push"
  cp kaggle/out/gga_submission.ipynb "kaggle/${name}_push/gga_submission.ipynb"
}
build tb-drex-base --env GGA_WARMUP=1 --env GGA_ANTIREPEAT=0 --env GGA_RECOVERY=0 --env GGA_PRUNE=0 --env GGA_MAX_OPTIONS=255
build tb-drex-prune --env GGA_WARMUP=1 --env GGA_ANTIREPEAT=0 --env GGA_RECOVERY=0 --env GGA_PRUNE=1 --env GGA_MAX_OPTIONS=120
build tb-drex-new --env GGA_WARMUP=1 --env GGA_ANTIREPEAT=1 --env GGA_RECOVERY=1 --env GGA_PRUNE=1 --env GGA_MAX_OPTIONS=120
echo DONE
