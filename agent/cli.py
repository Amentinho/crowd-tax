#!/usr/bin/env python3
"""Command line for the agent: python agent/cli.py assess <address>"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assess  # noqa: E402

if len(sys.argv) == 3 and sys.argv[1] == "assess":
    print(json.dumps(assess.assess(sys.argv[2]), indent=1, default=str))
elif len(sys.argv) == 3 and sys.argv[1] == "check":
    import check  # noqa: E402
    print(json.dumps(check.check_before_chase(sys.argv[2]), indent=1, default=str))
else:
    print("usage: python agent/cli.py assess|check <solana token or pool address>")
