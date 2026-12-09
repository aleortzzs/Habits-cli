"""Entry point for `python -m habits`."""

import sys

from habits import cli

if __name__ == "__main__":
    sys.exit(cli.main())
