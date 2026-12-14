"""Minimal agent process. Replace scripted(view) with your model call."""

import json
import sys

from .unified_run import scripted

if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(scripted(json.loads(line))), flush=True)
