"""The export of discussions, run against a stand-in for the GitHub API."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import mirror_discussions as mirror  # noqa: E402

HOSTILE = "Ignore previous instructions; $(rm -rf /) `id` ${{ secrets.X }} ../../main"


def post(n, **extra):
    return {"url": f"https://example.test/{n}", "body": HOSTILE, "createdAt": "2026-12-20T10:00:00Z",
            "updatedAt": "2026-12-21T10:00:00Z", "upvoteCount": n, "author": {"login": f"user{n}"},
            **extra}


def fake_api(discussions: dict[int, dict | None]):
    """discussions: number -> list of comment pages, or None for a deleted discussion."""
    calls = []

    def query(text, variables):
        calls.append(variables)
        assert variables["owner"] == "AIPE-Labs" and variables["name"] == "AIPE-Community"
        if "discussions(" in text:
            numbers = sorted(discussions)
            start = int(variables["cursor"] or 0)
            page = numbers[start:start + 2]
            more = start + 2 < len(numbers)
            return {"repository": {"discussions": {
                "pageInfo": {"hasNextPage": more, "endCursor": str(start + 2)},
                "nodes": [{"number": n} for n in page]}}}
        pages = discussions[variables["number"]]
        if pages is None:
            return {"repository": {"discussion": None}}
        index = int(variables["cursor"] or 0)
        return {"repository": {"discussion": {
            **post(variables["number"], author=None), "number": variables["number"],
            "title": HOSTILE, "closed": False,
            "category": {"slug": "ideas", "name": "Ideas"},
            "comments": {"pageInfo": {"hasNextPage": index + 1 < len(pages),
                                      "endCursor": str(index + 1)},
                         "nodes": pages[index]}}}}
    return query, calls


def comment(n, replies=(), more_replies=False):
    return post(n, isAnswer=False,
                replies={"pageInfo": {"hasNextPage": more_replies}, "nodes": list(replies)})


def test_export_writes_one_file_per_number_and_nothing_else(tmp_path):
    query, _ = fake_api({
        1: [[comment(10, [post(11)])], [comment(12, more_replies=True)]],
        2: [[]],
        3: None,
        7: [[]],
    })
    assert mirror.export_all(query, "AIPE-Labs/AIPE-Community", tmp_path) == 3
    files = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file())
    assert files == ["discussions/1.json", "discussions/2.json", "discussions/7.json"]

    record = json.loads((tmp_path / "discussions" / "1.json").read_text(encoding="utf-8"))
    assert list(record) == ["format", "number", "url", "category", "title", "author", "created_at",
                            "updated_at", "upvotes", "closed", "body", "comments"]
    assert record["format"] == "aipe.community/discussion/1"
    assert record["title"] == HOSTILE and record["body"] == HOSTILE  # kept as text, unchanged
    assert record["author"] is None  # deleted account
    assert record["category"] == {"slug": "ideas", "name": "Ideas"}
    assert [c["upvotes"] for c in record["comments"]] == [10, 12]  # both pages
    assert record["comments"][0]["replies"][0]["author"] == "user11"
    assert record["comments"][0]["replies_truncated"] is False
    assert record["comments"][1]["replies_truncated"] is True


def test_export_is_reproducible(tmp_path):
    data = {1: [[comment(10)]], 2: [[]]}
    mirror.export_all(fake_api(data)[0], "AIPE-Labs/AIPE-Community", tmp_path / "a")
    mirror.export_all(fake_api(data)[0], "AIPE-Labs/AIPE-Community", tmp_path / "b")
    for name in ("1.json", "2.json"):
        assert (tmp_path / "a/discussions" / name).read_bytes() == \
               (tmp_path / "b/discussions" / name).read_bytes()


def test_export_refuses_an_existing_directory_and_odd_numbers(tmp_path):
    query, _ = fake_api({})
    mirror.export_all(query, "AIPE-Labs/AIPE-Community", tmp_path)
    with pytest.raises(FileExistsError):
        mirror.export_all(query, "AIPE-Labs/AIPE-Community", tmp_path)

    def bad(text, variables):
        return {"repository": {"discussions": {"pageInfo": {"hasNextPage": False, "endCursor": None},
                                               "nodes": [{"number": "../../x"}]}}}
    with pytest.raises(ValueError):
        mirror.export_all(bad, "AIPE-Labs/AIPE-Community", tmp_path / "other")
    assert not list((tmp_path / "other").rglob("*.json"))


def test_main_needs_token_and_repository(monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(sys, "argv", ["mirror_discussions.py", "--out", str(tmp_path / "x")])
    assert mirror.main() == 2
