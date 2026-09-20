#!/usr/bin/env python3
"""Run the suite with no third-party test runner: `python run_tests.py`."""

import sys
import unittest
from pathlib import Path

if __name__ == "__main__":
    root = Path(__file__).parent
    sys.path.insert(0, str(root))
    suite = unittest.defaultTestLoader.discover(str(root / "tests"),
                                                top_level_dir=str(root))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
