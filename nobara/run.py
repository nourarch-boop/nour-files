#!/usr/bin/env python3
"""Start Nour Files from the source folder:  python3 run.py [folder]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from nourfiles.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
