"""Make the Week 2 contracts importable. Import this first."""
import sys
from pathlib import Path

WEEK2 = Path(__file__).resolve().parent.parent / "Milestone Week 2"
if str(WEEK2) not in sys.path:
    sys.path.insert(0, str(WEEK2))
