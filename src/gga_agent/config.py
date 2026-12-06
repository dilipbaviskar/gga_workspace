"""Every tunable in one place. Override with environment variables (GGA_*) - no code edits needed
when sweeping on Kaggle or locally."""
import os


def _f(name, default):
    return type(default)(os.environ.get(name, default))


POLICY = os.environ.get('GGA_POLICY', 'auto')           # auto | drex | drexfast | scripted
OPTIONS = os.environ.get('GGA_OPTIONS', 'full')          # full | basic (starter-like: keys + plain click grid)
REPLY_SECONDS = _f('GGA_REPLY_SECONDS', 0.0)             # starter used 1.25 (repeatability only). 0 = reply ASAP
OPENER = os.environ.get('GGA_OPENER', '1') == '1'        # Space, Enter, centre click on first turns of a game
STUCK_ENABLED = os.environ.get('GGA_STUCK', '1') == '1'
STUCK_TURNS = _f('GGA_STUCK_TURNS', 6)                   # unchanged screens before recovery (1 turn = 200 ms min)
STUCK_THRESHOLD = _f('GGA_STUCK_THRESHOLD', 1.0)         # mean abs pixel diff on 64x36 thumbnail
MACROS = os.environ.get('GGA_MACROS', '1') == '1'        # timed sequence options (tap/burst) + skip while a program still runs
SKIP_MIN_S = _f('GGA_SKIP_MIN_S', 0.12)                  # program_left_s above this -> reply skip instead of a model call
SKIP_MAX = _f('GGA_SKIP_MAX', 6)                         # max consecutive skips; bounds regret if program_left_s misbehaves
IMAGE_MAX_SIDE = _f('GGA_IMAGE_MAX_SIDE', 512)           # 512px default: ~2.5x faster on keyboard games, quality-neutral (exp2 LB 0.069); 768 overridable via env
FRAMES = _f('GGA_FRAMES', 0)                             # extra past frames fed to the model (0 = current frame only; each adds ~one image's worth of vision tokens)
LATENCY_PROF = os.environ.get('GGA_LATENCY_PROF', '0') == '1'  # print per-stage [latprof] timings
STEP_PROF = os.environ.get('GGA_STEP_PROF', '0') == '1'        # print per-stage [stepprof] timings around policy.choose
STEP_SOFT_LIMIT_S = _f('GGA_STEP_SOFT_LIMIT_S', 20.0)    # warn in log when a decision is this slow (hard limit is 90 s)
LOG = os.environ.get('GGA_AGENT_LOG', '1') == '1'
LOG_DIR = os.environ.get('GGA_AGENT_LOG_DIR', 'agent_logs')
