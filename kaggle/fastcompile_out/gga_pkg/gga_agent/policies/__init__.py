from .base import Policy
from .scripted import ScriptedPolicy
from .drex import DrexPolicy
from .drex_fast import DrexFastPolicy


def make_policy(kind: str = 'auto') -> Policy:
    """auto: Drex when the notebook has loaded a `model` global, otherwise the scripted fallback."""
    if kind in ('drex', 'drexfast', 'auto'):
        cls = DrexFastPolicy if kind == 'drexfast' else DrexPolicy
        p = cls.from_main()
        if p is not None:
            return p
        if kind != 'auto':
            raise RuntimeError(f"GGA_POLICY={kind} but no `model` found in __main__ (run the setup cell first)")
    return ScriptedPolicy()
