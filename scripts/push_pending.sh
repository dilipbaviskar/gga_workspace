#!/bin/bash
cd /mnt/e/Workspace/python-ws/gga_workspace
DIRS="kaggle/l-b2_push kaggle/l-a1-120-offline_push kaggle/replay_drex_push kaggle/replay_gemma_push"
pending="$DIRS"
for round in $(seq 1 80); do
  still=""
  for pair in $pending; do
    out=$(kaggle.exe kernels push -p "$pair" 2>&1 | grep -v Warning)
    echo "$(date +%H:%M:%S) $pair -> $out"
    echo "$out" | grep -q "successfully pushed" || still="$still $pair"
  done
  pending="$still"
  [ -z "$pending" ] && break
  sleep 150
done
echo "DONE pending:$pending"
