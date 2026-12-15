#!/usr/bin/env python3
"""Export every discussion of the repository to <out>/discussions/<number>.json.

Used by .github/workflows/mirror-discussions.yml, which publishes the result on
the branch "inbox". Standard library only.

Everything read here was written by the public and is UNTRUSTED. It is stored
as JSON string values and is never executed, evaluated or used as a file name:
the file name is the discussion number, checked to be a positive integer.

Environment: GITHUB_TOKEN (read access to discussions), GITHUB_REPOSITORY (owner/name).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Callable

API = "https://api.github.com/graphql"
FORMAT = "aipe.community/discussion/1"

LIST_QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    discussions(first: 50, after: $cursor, orderBy: {field: CREATED_AT, direction: ASC}) {
      pageInfo { hasNextPage endCursor }
      nodes { number }
    }
  }
}
"""

DISCUSSION_QUERY = """
query($owner: String!, $name: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    discussion(number: $number) {
      number url title body createdAt updatedAt upvoteCount closed
      author { login }
      category { slug name }
      comments(first: 50, after: $cursor) {
        pageInfo { hasNextPage endCursor }
        nodes {
          url body createdAt updatedAt upvoteCount isAnswer
          author { login }
          replies(first: 100) {
            pageInfo { hasNextPage }
            nodes { url body createdAt updatedAt upvoteCount author { login } }
          }
        }
      }
    }
  }
}
"""

Query = Callable[[str, dict], dict]


def github_query(token: str) -> Query:
    def run(query: str, variables: dict) -> dict:
        request = urllib.request.Request(
            API,
            data=json.dumps({"query": query, "variables": variables}).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                     "User-Agent": "aipe-community-mirror"},
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            payload = json.load(response)
        if payload.get("errors"):
            raise RuntimeError(f"GraphQL error: {json.dumps(payload['errors'])[:500]}")
        return payload["data"]
    return run


def _login(node: dict) -> str | None:
    return (node.get("author") or {}).get("login")  # None: the account was deleted


def _post(node: dict) -> dict:
    return {
        "url": node["url"],
        "author": _login(node),
        "created_at": node["createdAt"],
        "updated_at": node["updatedAt"],
        "upvotes": node["upvoteCount"],
        "body": node["body"],
    }


def list_numbers(query: Query, owner: str, name: str) -> list[int]:
    numbers, cursor = [], None
    while True:
        page = query(LIST_QUERY, {"owner": owner, "name": name, "cursor": cursor})
        page = page["repository"]["discussions"]
        numbers += [node["number"] for node in page["nodes"]]
        if not page["pageInfo"]["hasNextPage"]:
            return numbers
        cursor = page["pageInfo"]["endCursor"]


def export_discussion(query: Query, owner: str, name: str, number: int) -> dict | None:
    comments, cursor, head = [], None, None
    while True:
        data = query(DISCUSSION_QUERY,
                     {"owner": owner, "name": name, "number": number, "cursor": cursor})
        node = data["repository"]["discussion"]
        if node is None:  # deleted between the listing and this call
            return None
        head = head or node
        for comment in node["comments"]["nodes"]:
            entry = _post(comment)
            entry["is_answer"] = comment["isAnswer"]
            entry["replies"] = [_post(reply) for reply in comment["replies"]["nodes"]]
            # More than 100 replies under one comment: the rest is on the website only.
            entry["replies_truncated"] = comment["replies"]["pageInfo"]["hasNextPage"]
            comments.append(entry)
        if not node["comments"]["pageInfo"]["hasNextPage"]:
            break
        cursor = node["comments"]["pageInfo"]["endCursor"]
    return {
        "format": FORMAT,
        "number": head["number"],
        "url": head["url"],
        "category": {"slug": head["category"]["slug"], "name": head["category"]["name"]},
        "title": head["title"],
        "author": _login(head),
        "created_at": head["createdAt"],
        "updated_at": head["updatedAt"],
        "upvotes": head["upvoteCount"],
        "closed": head["closed"],
        "body": head["body"],
        "comments": comments,
    }


def export_all(query: Query, repository: str, out: Path) -> int:
    owner, name = repository.split("/", 1)
    target = out / "discussions"
    target.mkdir(parents=True, exist_ok=False)  # never merge into an older export
    count = 0
    for number in list_numbers(query, owner, name):
        if type(number) is not int or number < 1:
            raise ValueError(f"unexpected discussion number: {number!r}")
        record = export_discussion(query, owner, name, number)
        if record is None:
            continue
        text = json.dumps(record, indent=2, ensure_ascii=False, sort_keys=False) + "\n"
        (target / f"{number}.json").write_text(text, encoding="utf-8")
        count += 1
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True,
                        help="directory that does not yet contain discussions/")
    args = parser.parse_args()
    token = os.environ.get("GITHUB_TOKEN")
    repository = os.environ.get("GITHUB_REPOSITORY")
    if not token or not repository:
        print("GITHUB_TOKEN and GITHUB_REPOSITORY must be set", file=sys.stderr)
        return 2
    count = export_all(github_query(token), repository, args.out)
    print(f"exported {count} discussions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
