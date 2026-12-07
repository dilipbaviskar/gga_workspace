#!/bin/bash
cd /mnt/e/Workspace/python-ws/gga_workspace
for pair in kaggle/l-b2_push kaggle/l-a1-120-offline_push; do
  for i in $(seq 1 60); do
    out=$(kaggle.exe kernels push -p "$pair" 2>&1 | grep -v Warning)
    echo "$(date +%H:%M:%S) $pair -> $out"
    if echo "$out" | grep -q "successfully pushed"; then
      break
    fi
    sleep 150
  done
done
