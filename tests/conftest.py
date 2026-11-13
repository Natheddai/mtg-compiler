"""Shared pytest path bootstrap (namespace package, no __init__.py)."""

import sys
from pathlib import Path

COMPILER_ROOT = Path(__file__).resolve().parents[1]
if str(COMPILER_ROOT) not in sys.path:
    sys.path.insert(0, str(COMPILER_ROOT))
