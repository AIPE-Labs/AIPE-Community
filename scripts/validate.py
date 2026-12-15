#!/usr/bin/env python3
"""Check requests/requests.yaml against the schema, the pinned Registry index and the list's rules."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import requests_lib as lib  # noqa: E402


def main() -> int:
    pin = lib.load_pin()
    try:
        document = lib.load_source()
    except Exception as error:  # a YAML syntax error, a date with a time
        print(f"requests/requests.yaml cannot be read: {error}", file=sys.stderr)
        return 1
    errors = lib.validate(document, pin)
    for error in errors:
        print(f"requests/requests.yaml: {error}", file=sys.stderr)
    if errors:
        return 1
    print(f"requests/requests.yaml: {len(document['requests'])} requests, valid "
          f"(capabilities as in the Registry at {pin['source']['tag']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
