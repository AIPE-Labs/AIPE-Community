"""The curated list: schema, cross-field rules, generated files."""
from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import requests_lib as lib  # noqa: E402

PIN = lib.load_pin()


def entry(**changes) -> dict:
    base = {
        "id": "REQ-0001",
        "title": "Core-loss data for a nanocrystalline material",
        "summary": "Measured core-loss tables between 10 kHz and 50 kHz.",
        "kind": "data",
        "capabilities": ["aipe.magnetics-database"],
        "sources": [{"channel": "discussion", "number": 12,
                     "url": f"{lib.DISCUSSIONS_URL}/12", "date": "2026-12-20"}],
        "status": "received",
        "updated": "2026-12-21",
    }
    base.update(changes)
    return {key: value for key, value in base.items() if value is not None}


def document(*requests: dict, next_id: int | None = None) -> dict:
    highest = max((int(r["id"][4:]) for r in requests), default=0)
    return {"schema": lib.SCHEMA_ID, "next_id": next_id or highest + 1, "requests": list(requests)}


def problems(*requests: dict, **kwargs) -> list[str]:
    return lib.validate(document(*requests, **kwargs), PIN)


def test_repository_list_is_valid_and_generated_files_are_current():
    doc = lib.load_source()
    assert lib.validate(doc, PIN) == []
    for path, text in lib.outputs(doc, PIN).items():
        assert path.read_text(encoding="utf-8") == text, f"{path.name} is stale"


def test_commented_example_in_the_list_is_a_valid_entry():
    lines = (ROOT / "requests" / "requests.yaml").read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("# - id:"))
    block = []
    for line in lines[start:]:
        if not line.startswith("#"):
            break
        block.append(line[2:])
    requests = lib._plain(yaml.safe_load("\n".join(block)))
    assert requests[0]["status"] == "released"
    assert lib.validate(document(*requests), PIN) == []


def test_minimal_entry_is_valid():
    assert problems(entry()) == []


def test_yaml_dates_become_strings():
    assert lib._plain(yaml.safe_load("d: 2026-12-20")) == {"d": "2026-12-20"}


@pytest.mark.parametrize("changes, expected", [
    ({"capabilities": ["aipe.does-not-exist"]}, "unknown capability"),
    ({"capabilities": []}, "capabilities_note"),
    ({"status": "declined"}, "decision"),
    ({"status": "released"}, "release"),
    ({"release": {"repository": "AIPE-Labs/AIPE-Core", "tag": "v1"}}, "release"),
    ({"status": "duplicate"}, "duplicate_of"),
    ({"duplicate_of": "REQ-0002"}, "duplicate_of"),
    ({"status": "duplicate", "duplicate_of": "REQ-0001"}, "duplicate of itself"),
    ({"status": "duplicate", "duplicate_of": "REQ-0009"}, "does not exist"),
    ({"updated": "2026-12-01"}, "earlier than the first source"),
    ({"updated": "2026-13-01"}, "date"),
    ({"summary": "Asked by someone at someone@example.org"}, "summary"),
    ({"summary": "two\nlines"}, "summary"),
    ({"kind": "wish"}, "kind"),
    ({"status": "done"}, "status"),
    ({"votes": 3}, "votes"),
    ({"id": "REQ-1"}, "id"),
    ({"sources": []}, "sources"),
    ({"sources": [{"channel": "email", "date": "2026-12-20", "from": "x"}]}, "sources"),
    ({"sources": [{"channel": "discussion", "number": 12, "date": "2026-12-20",
                   "url": f"{lib.DISCUSSIONS_URL}/13"}]}, "does not belong to discussion 12"),
    ({"sources": [{"channel": "discussion", "number": 12, "date": "2026-12-20",
                   "url": "https://example.org/discussions/12"}]}, "sources"),
])
def test_invalid_entries_are_rejected(changes, expected):
    found = problems(entry(**changes))
    assert found and any(expected in problem for problem in found), found


def test_valid_variants():
    assert problems(
        entry(capabilities=[], capabilities_note="About the website as a whole."),
        entry(id="REQ-0002", status="declined", decision="Out of scope for an open data project."),
        entry(id="REQ-0003", status="released",
              release={"repository": "AIPE-Labs/AIPE-Magnetics-Database", "tag": "v0.6.0"}),
        entry(id="REQ-0004", status="duplicate", duplicate_of="REQ-0003"),
        entry(id="REQ-0005", sources=[{"channel": "email", "date": "2026-12-19"},
                                      {"channel": "discussion", "number": 14,
                                       "url": f"{lib.DISCUSSIONS_URL}/14", "date": "2026-12-20"}]),
    ) == []


def test_list_level_rules():
    assert any("unique" in p for p in problems(entry(), entry()))
    assert any("ascending" in p for p in problems(entry(id="REQ-0002"), entry()))
    assert any("next_id" in p for p in problems(entry(id="REQ-0003"), next_id=3))
    assert problems(entry(id="REQ-0003"), next_id=7) == []  # ids of removed entries stay retired
    chain = problems(entry(), entry(id="REQ-0002", status="duplicate", duplicate_of="REQ-0001"),
                     entry(id="REQ-0003", status="duplicate", duplicate_of="REQ-0002"))
    assert any("another duplicate" in p for p in chain)
    without = document(entry())
    del without["next_id"]
    assert any("next_id" in p for p in lib.validate(without, PIN))


def test_generated_json_is_valid_reproducible_and_carries_no_date_of_build():
    doc = document(entry(), entry(id="REQ-0002", status="declined", decision="Out of scope."))
    built = lib.build_json(copy.deepcopy(doc), PIN)
    assert built == lib.build_json(copy.deepcopy(doc), PIN)
    assert built["schema"] == "aipe.community/requests/1"
    assert set(built) == {"schema", "registry", "counts", "requests"}
    assert built["registry"]["tag"] == PIN["source"]["tag"]
    assert built["counts"]["received"] == 1 and built["counts"]["declined"] == 1
    assert lib.validate(built, PIN, source=False) == []
    assert json.loads(json.dumps(built)) == built


def test_markdown_reads_for_a_person():
    doc = document(
        entry(title="Loss | data <b>"),
        entry(id="REQ-0002", status="released", decision="Accepted: open data exists.",
              release={"repository": "AIPE-Labs/AIPE-Magnetics-Database", "tag": "v0.6.0"}),
        entry(id="REQ-0003", status="duplicate", duplicate_of="REQ-0002"),
        entry(id="REQ-0004", capabilities=[], capabilities_note="General.",
              sources=[{"channel": "email", "date": "2026-12-20"}], summary_zh="中文摘要。"),
    )
    text = lib.build_markdown(doc, PIN)
    assert "4 requests: 2 received, not yet decided, 1 released, 1 duplicates." in text
    assert text.index("## Received") < text.index("## Released") < text.index("## Duplicates")
    assert "Loss \\| data &lt;b>" in text
    assert "[#12](https://github.com/AIPE-Labs/AIPE-Community/discussions/12) (2026-12-20)" in text
    assert "AIPE Magnetics Database" in text and "none (General.)" in text
    assert "releases/tag/v0.6.0" in text and "Accepted: open data exists." in text
    assert "[REQ-0002](#req-0002)" in text and '<a id="req-0002"></a>' in text
    assert "email (2026-12-20)" in text and "中文摘要。" in text


def test_build_check_fails_when_generated_is_stale(tmp_path, monkeypatch):
    import build
    monkeypatch.setattr(lib, "GENERATED", tmp_path)
    monkeypatch.setattr(sys, "argv", ["build.py", "--check"])
    assert build.main() == 1
    assert list(tmp_path.iterdir()) == []  # --check writes nothing
    monkeypatch.setattr(sys, "argv", ["build.py"])
    assert build.main() == 0
    monkeypatch.setattr(sys, "argv", ["build.py", "--check"])
    assert build.main() == 0


def test_command_line_scripts_pass_on_the_repository():
    for script in (["scripts/validate.py"], ["scripts/build.py", "--check"]):
        done = subprocess.run([sys.executable, *script], cwd=ROOT, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr


def test_pinned_registry_index():
    assert PIN["source"]["repository"] == "AIPE-Labs/AIPE-Registry"
    assert PIN["source"]["tag"] == "v0.3.7"
    ids = [capability["id"] for capability in PIN["capabilities"]]
    assert ids == sorted(ids) and len(ids) == len(set(ids)) and "aipe.core" in ids
