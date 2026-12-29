"""Make the Week 2 contracts and the Week 3 pipeline importable. Import this first."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEEK2 = ROOT / "Milestone Week 2"
for folder in (WEEK2, ROOT / "Milestone Week 3"):
    if str(folder) not in sys.path:
        sys.path.append(str(folder))  # append: each folder has its own _paths.py
