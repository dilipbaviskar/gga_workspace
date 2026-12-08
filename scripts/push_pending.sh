#!/bin/bash
cd "$(dirname "$0")/.."
DIRS="${DIRS:-kaggle/l-a3-120_push kaggle/replay_drex_push kaggle/replay_gemma_push}"
pending="$DIRS"
for round in $(seq 1 80); do
  still=""
  for pair in $pending; do
    out=$(${KAGGLE:-kaggle} kernels push -p "$pair" 2>&1 | grep -v Warning)
    echo "$(date +%H:%M:%S) $pair -> $out"
    echo "$out" | grep -q "successfully pushed" || still="$still $pair"
  done
  pending="$still"
  [ -z "$pending" ] && break
  sleep 150
done
echo "DONE pending:$pending"
