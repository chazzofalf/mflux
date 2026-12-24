#!/usr/bin/env python3
"""
mflux_cli.py — backward-compatible shim.

The CLI now lives in the installable ``mflux_studio`` package
(``src/mflux_studio/cli.py``), exposed as the ``mflux_studio`` command after
``pip install`` (or ``uv sync``).  This shim keeps ``python mflux_cli.py``
working from a source checkout; prefer the installed command instead:

    mflux_studio --mode generate --prompt "..." --output name
"""

import os
import sys

try:
    from mflux_studio.cli import main
except ImportError:
    # Not installed: fall back to the src/ layout in this checkout.
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
    from mflux_studio.cli import main

if __name__ == "__main__":
    main(sys.argv[1:])