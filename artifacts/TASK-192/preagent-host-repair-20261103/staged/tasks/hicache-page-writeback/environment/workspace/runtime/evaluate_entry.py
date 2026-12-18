"""Import trusted sibling modules under Python's isolated mode."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate import main

if __name__ == "__main__":
    raise SystemExit(main())
