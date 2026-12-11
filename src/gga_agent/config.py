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
CHANGE_EPS = _f('GGA_CHANGE_EPS', 3.0)                   # minimum frame-change threshold for effect probes
MACROS = os.environ.get('GGA_MACROS', '1') == '1'        # timed sequence options (tap/burst) + skip while a program still runs
MAX_OPTIONS = _f('GGA_MAX_OPTIONS', 255)                # cap on options sent to the policy; trims only the plain click grid first
LABEL_STYLE = os.environ.get('GGA_LABEL_STYLE', 'full')  # full | compact (shorter option names for the model; internal names unchanged)
BURST_MS = _f('GGA_BURST_MS', 400.0)                     # burst macro hold time; with BURST_AUTO, rolling median of decision latency instead
BURST_AUTO = os.environ.get('GGA_BURST_AUTO', '0') == '1'  # burst duration = clamp(median(last 8 decision latencies), 300, 1500) ms
SKIP_MIN_S = _f('GGA_SKIP_MIN_S', 0.12)                  # program_left_s above this -> reply skip instead of a model call
SKIP_MAX = _f('GGA_SKIP_MAX', 6)                         # max consecutive skips; bounds regret if program_left_s misbehaves
IMAGE_MAX_SIDE = _f('GGA_IMAGE_MAX_SIDE', 512)           # 512px default: ~2.5x faster on keyboard games, quality-neutral (exp2 LB 0.069); 768 overridable via env
FRAMES = _f('GGA_FRAMES', 0)                             # extra past frames fed to the model (0 = current frame only; each adds ~one image's worth of vision tokens)
LATENCY_PROF = os.environ.get('GGA_LATENCY_PROF', '0') == '1'  # print per-stage [latprof] timings
PRUNE = os.environ.get('GGA_PRUNE', '0') == '1'               # drop tap/burst options for keys the brief doesn't name (mouse briefs only)
GRID_STYLE = os.environ.get('GGA_GRID_STYLE', 'uniform')      # uniform | centre (40% full-screen + 60% central-region click cells)
WARMUP = os.environ.get('GGA_WARMUP', '1') == '1'             # two dummy Drex forward passes at startup (short + long option lists)
ANTIREPEAT = os.environ.get('GGA_ANTIREPEAT', '0') == '1'     # ban useless-repeat options + wait-share limiter + stuck exploration
REPEAT_N = _f('GGA_REPEAT_N', 5)                              # consecutive identical picks with ~no frame change -> useless
REPEAT_EPS = _f('GGA_REPEAT_EPS', 1.5)                        # mean |frame diff| below this counts as "nothing happened"
BAN_TURNS = _f('GGA_BAN_TURNS', 6)                            # initial ban length; doubles per re-trigger, capped at BAN_MAX
BAN_MAX = _f('GGA_BAN_MAX', 40)
BAN_DECAY_EPS = _f('GGA_BAN_DECAY_EPS', 8.0)                  # a frame change this large halves every active ban
WAIT_SHARE = _f('GGA_WAIT_SHARE', 0.40)                       # wait >= this share of last WAIT_WINDOW decisions -> ban wait
WAIT_WINDOW = _f('GGA_WAIT_WINDOW', 20)
DOMINANT_SHARE = _f('GGA_DOMINANT_SHARE', 0.70)               # one option >= this share of last WAIT_WINDOW + stucks -> ban
STUCK_BAN_COUNT = _f('GGA_STUCK_BAN_COUNT', 3)                # stuck flags inside that window needed for the dominant-option ban
MIN_OPTIONS = _f('GGA_MIN_OPTIONS', 8)                        # a ban never leaves fewer unmasked options than this
EXPLORE_P = _f('GGA_EXPLORE_P', 0.25)                         # chance of a brief-derived pick while stuck persists
SEED = _f('GGA_SEED', 0)                                      # seeds the exploration RNG (0 = deterministic default)
RECOVERY = os.environ.get('GGA_RECOVERY', '0') == '1'         # restart/menu recovery script with click sweep (replaces fixed RECOVERY cycle)
STATIC_TURNS = _f('GGA_STATIC_TURNS', 8)                      # ~static frames before MenuRecovery's static trigger (was fixed 4)
CLICK_FLOOR = _f('GGA_CLICK_FLOOR', 0)                        # guaranteed plain-click cells on mouse briefs (0 = off; effective floor is max(this, 24))
PLANNER = os.environ.get('GGA_PLANNER', '0') == '1'            # optional asynchronous VLM planner; default off
PLANNER_MODE = os.environ.get('GGA_PLANNER_MODE', 'events')    # events | periodic
PLANNER_EVERY_S = _f('GGA_PLANNER_EVERY_S', 8.0)              # periodic mode only
PLANNER_IMG = _f('GGA_PLANNER_IMG', 768.0)                    # maximum image side passed to Gemma
PLANNER_MAXTOK = _f('GGA_PLANNER_MAXTOK', 48)
PLANNER_TTL_S = _f('GGA_PLANNER_TTL_S', 6.0)                  # stale cards are never consumed
PLANNER_MAX_CALLS = _f('GGA_PLANNER_MAX_CALLS', 40)           # per game
PLANNER_CARD_TO_DREX = os.environ.get('GGA_PLANNER_CARD_TO_DREX', '0') == '1'
STEP_PROF = os.environ.get('GGA_STEP_PROF', '0') == '1'        # print per-stage [stepprof] timings around policy.choose
STEP_SOFT_LIMIT_S = _f('GGA_STEP_SOFT_LIMIT_S', 20.0)    # warn in log when a decision is this slow (hard limit is 90 s)
LOG = os.environ.get('GGA_AGENT_LOG', '1') == '1'
LOG_DIR = os.environ.get('GGA_AGENT_LOG_DIR', 'agent_logs')
