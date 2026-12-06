.PHONY: setup test check local-1 local-all summary notebook
setup:        ; pip install -r requirements.txt && playwright install chromium
test:         ; pytest -q tests
check:        ; python scripts/check_actions.py
local-1:      ; python scripts/run_local.py --game off_line --minutes 1
local-all:    ; python scripts/run_local.py --games all --minutes 2 --salt dev
summary:      ; python scripts/summarize_runs.py
notebook:     ; python kaggle/build_notebook.py
