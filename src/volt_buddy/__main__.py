"""Starts Volt:  python3 src/volt_buddy  from a checkout, or  python3 -m volt_buddy"""
import sys
from pathlib import Path

if not __package__:  # started by its path, so Python doesn't know where the package is yet
    sys.path[0] = str(Path(__file__).resolve().parent.parent)

from volt_buddy.buddy import main  # noqa: E402

if __name__ == "__main__":
    main()
