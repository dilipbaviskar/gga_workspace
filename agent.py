"""Local shim: lets `python -m gga.runner --agent agent.py` and `gga.game --agent agent.py` load the package."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'src'))
from gga_agent.agent import Agent  # noqa: E402,F401
