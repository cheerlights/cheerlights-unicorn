import sys
from pathlib import Path

# The board's modules import each other by bare name (import effects), as they do on the board.
DEVICE = Path(__file__).resolve().parents[1] / "src" / "cheerlights_unicorn" / "device"
sys.path.insert(0, str(DEVICE))

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_micropython  # noqa: E402, F401
