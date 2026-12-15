#!/usr/bin/env python3
"""Build generated/requests.json and generated/requests.md from requests/requests.yaml.

With --check nothing is written; the exit code is 1 when a generated file is stale.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import requests_lib as lib  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="fail when generated/ does not match the source; write nothing")
    args = parser.parse_args()

    pin = lib.load_pin()
    document = lib.load_source()
    errors = lib.validate(document, pin)
    if errors:
        for error in errors:
            print(f"requests/requests.yaml: {error}", file=sys.stderr)
        return 1

    stale = []
    for path, text in lib.outputs(document, pin).items():
        name = f"generated/{path.name}"
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current == text:
            continue
        stale.append(str(name))
        if not args.check:
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print(f"wrote {name}")
    if args.check and stale:
        print(f"stale: {', '.join(stale)}. Run: python scripts/build.py", file=sys.stderr)
        return 1
    if not stale:
        print("generated/ is up to date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
