"""Drex Max with kernel-level speed levers applied at model load (Phase 2 W4).

Selected by GGA_POLICY=drexfast. The levers themselves (8-bit backbone, torch.compile)
happen in the notebook setup cell via `kaggle/build_notebook.py --setup-variant`;
this policy is otherwise identical to DrexPolicy so every experiment stays a clean
single-variable delta and rollback is `GGA_POLICY=drex`.
"""
from .drex import DrexPolicy


class DrexFastPolicy(DrexPolicy):
    name = 'drexfast'
