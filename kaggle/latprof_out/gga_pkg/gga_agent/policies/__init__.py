from .base import Policy
from .scripted import ScriptedPolicy
from .drex import DrexPolicy


def make_policy(kind: str = 'auto') -> Policy:
    """auto: Drex when the notebook has loaded a `model` global, otherwise the scripted fallback."""
    if kind in ('drex', 'auto'):
        p = DrexPolicy.from_main()
        if p is not None:
            return p
        if kind == 'drex':
            raise RuntimeError("GGA_POLICY=drex but no `model` found in __main__ (run the setup cell first)")
    return ScriptedPolicy()
