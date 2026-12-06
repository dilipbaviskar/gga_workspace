"""Validate every option the action-space builder produces against the harness's own checker
(gga.protocol.validate), for the 4 sample games plus synthetic briefs. Run after any change to action_space.py.
    python scripts/check_actions.py"""
import json
import _env
DATASET = _env.setup()
from gga.protocol import validate                      # noqa: E402
from gga_agent.action_space import build_options, to_action   # noqa: E402

briefs = {k: v['description'] + ' ' + v['controls'] for k, v in json.loads((DATASET / 'games.json').read_text())['games'].items()}
briefs |= {'synthetic_empty': '', 'synthetic_mouse_only': 'Click the targets. Drag to connect them. Scroll to zoom.',
           'synthetic_keys': 'Use Z and X to jump and shoot, arrow keys to move. Press P to pause.'}
bad = 0
for name, text in briefs.items():
    for size in ((1600, 1000), (800, 600)):
        opts = build_options(text, *size)
        assert 1 < len(opts) <= 255, (name, len(opts))
        for opt, spec in opts.items():
            a = to_action(spec, *size)
            try:
                validate(a.tool, a.params, *size)
            except Exception as e:                     # noqa: BLE001
                bad += 1
                print('INVALID', name, size, opt, e)
    print(f'{name:24s} {len(opts):3d} options')
print('all valid' if not bad else f'{bad} invalid options')
raise SystemExit(1 if bad else 0)
