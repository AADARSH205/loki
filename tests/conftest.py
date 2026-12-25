import sys
from pathlib import Path

# Ensure the project's src directory is on sys.path so that `loki` package is importable
_src_path = Path(__file__).resolve().parent.parent / "src"
if str(_src_path) not in sys.path:
    sys.path.insert(0, str(_src_path))