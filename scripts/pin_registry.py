#!/usr/bin/env python3
"""Write registry/capabilities.json from a Registry index (generated/aipe.json).

Usage: python scripts/pin_registry.py PATH/TO/aipe.json --tag v0.3.7 --commit <sha>

Only the fields this repository needs are kept (id, name, repository).
After a new pin, update the dropdown in .github/DISCUSSION_TEMPLATE/ideas.yml;
tests/test_forms.py fails until both agree.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = "AIPE-Labs/AIPE-Registry"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("index", type=Path)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    index = json.loads(args.index.read_text(encoding="utf-8"))
    capabilities = sorted(
        ({"id": c["id"], "name": c["name"], "repository": c["repository"]}
         for c in index["capabilities"]),
        key=lambda c: c["id"],
    )
    pin = {
        "source": {"repository": REGISTRY, "tag": args.tag, "commit": args.commit,
                   "file": "generated/aipe.json"},
        "capabilities": capabilities,
    }
    out = ROOT / "registry" / "capabilities.json"
    out.write_text(json.dumps(pin, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{out.relative_to(ROOT)}: {len(capabilities)} capabilities at {args.tag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
