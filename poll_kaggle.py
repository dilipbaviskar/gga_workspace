import subprocess, time, sys
import os
PY = os.environ.get('PYTHON', sys.executable)
slug = sys.argv[1]
while True:
    out = subprocess.run([PY, '-m', 'kaggle', 'kernels', 'status', slug],
                         capture_output=True, text=True).stdout
    status = out.strip().split('status')[-1].strip().strip('"') if 'status' in out else out.strip()
    print(time.strftime('%H:%M:%S'), status, flush=True)
    if any(k in status for k in ('COMPLETE', 'ERROR', 'CANCEL')):
        break
    time.sleep(90)
