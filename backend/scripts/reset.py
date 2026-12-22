from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from scripts.seed import seed_workspace  # noqa: E402

if __name__ == "__main__":
    seed_workspace(reset_first=True)
    print("Workspace reset to initial starting state.")
