import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "care_agent"))
sys.path.insert(0, str(ROOT / "data_gen"))
