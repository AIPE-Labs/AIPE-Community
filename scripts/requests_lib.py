"""Load, check and render the curated list of community requests."""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "requests" / "requests.yaml"
SCHEMA = ROOT / "schema" / "requests.schema.json"
PIN = ROOT / "registry" / "capabilities.json"
GENERATED = ROOT / "generated"
SCHEMA_ID = "aipe.community/requests/1"
DISCUSSIONS_URL = "https://github.com/AIPE-Labs/AIPE-Community/discussions"

STATUSES = ["received", "accepted", "in_progress", "released", "declined", "duplicate"]
# Order of the sections in generated/requests.md, with the heading of each.
SECTIONS = [
    ("in_progress", "In progress"),
    ("accepted", "Accepted"),
    ("received", "Received, not yet decided"),
    ("released", "Released"),
    ("declined", "Declined"),
    ("duplicate", "Duplicates"),
]


def _plain(value: Any) -> Any:
    """YAML reads an unquoted 2026-12-20 as a date; the list stores strings."""
    if isinstance(value, _dt.datetime):
        raise ValueError(f"a date with a time is not allowed: {value!r}")
    if isinstance(value, _dt.date):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_plain(item) for item in value]
    return value


def load_source(path: Path = SOURCE) -> dict:
    return _plain(yaml.safe_load(path.read_text(encoding="utf-8")))


def load_pin(path: Path = PIN) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_schema() -> dict:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


def _number(request_id: str) -> int:
    return int(request_id.split("-", 1)[1])


def validate(document: Any, pin: dict, *, source: bool = True) -> list[str]:
    """Return every problem found; an empty list means the document is valid."""
    validator = Draft202012Validator(load_schema(), format_checker=FormatChecker())
    errors = [
        f"{'/'.join(str(part) for part in error.absolute_path) or '(top level)'}: {error.message}"
        for error in sorted(validator.iter_errors(document), key=lambda e: list(e.absolute_path))
    ]
    if errors:
        return errors  # the rules below assume the shape is right

    requests = document["requests"]
    known = {capability["id"] for capability in pin["capabilities"]}
    by_id = {request["id"]: request for request in requests}
    ids = [request["id"] for request in requests]

    if len(by_id) != len(ids):
        errors.append("ids are not unique")
    if ids != sorted(ids, key=_number):
        errors.append("entries are not in ascending order of id")
    if source:
        if "next_id" not in document:
            errors.append("next_id is missing")
        elif ids and document["next_id"] <= max(map(_number, ids)):
            errors.append("next_id must be greater than every id in use")
        for key in ("registry", "counts"):
            if key in document:
                errors.append(f"{key} belongs to the generated file, not to the source")

    for request in requests:
        rid = request["id"]
        for capability in request["capabilities"]:
            if capability not in known:
                errors.append(f"{rid}: unknown capability {capability} "
                              f"(not in the Registry at {pin['source']['tag']})")
        dates = [entry["date"] for entry in request["sources"]]
        if dates != sorted(dates):
            errors.append(f"{rid}: sources are not in order of date")
        if request["updated"] < dates[0]:
            errors.append(f"{rid}: updated is earlier than the first source")
        numbers = [entry["number"] for entry in request["sources"] if entry["channel"] == "discussion"]
        if len(numbers) != len(set(numbers)):
            errors.append(f"{rid}: a discussion is listed twice")
        for entry in request["sources"]:
            if entry["channel"] == "discussion" and entry["url"] != f"{DISCUSSIONS_URL}/{entry['number']}":
                errors.append(f"{rid}: url does not belong to discussion {entry['number']}")
        if request["status"] == "duplicate":
            target = by_id.get(request["duplicate_of"])
            if request["duplicate_of"] == rid:
                errors.append(f"{rid}: is marked as a duplicate of itself")
            elif target is None:
                errors.append(f"{rid}: duplicate_of {request['duplicate_of']} does not exist")
            elif target["status"] == "duplicate":
                errors.append(f"{rid}: duplicate_of must point at the entry that is kept, "
                              f"not at another duplicate")
    return errors


def build_json(document: dict, pin: dict) -> dict:
    """The published document. It carries no build date: the same source gives the same file."""
    requests = document["requests"]
    return {
        "schema": SCHEMA_ID,
        "registry": {key: pin["source"][key] for key in ("repository", "tag", "commit")},
        "counts": {status: sum(r["status"] == status for r in requests) for status in STATUSES},
        "requests": requests,
    }


def _cell(text: str) -> str:
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("<", "&lt;")


def _source_links(request: dict) -> str:
    links = []
    for entry in request["sources"]:
        if entry["channel"] == "discussion":
            links.append(f"[#{entry['number']}]({entry['url']}) ({entry['date']})")
        else:
            links.append(f"email ({entry['date']})")
    return ", ".join(links)


def _outcome(request: dict) -> str:
    parts = []
    if request["status"] == "released":
        release = request["release"]
        url = f"https://github.com/{release['repository']}/releases/tag/{release['tag']}"
        parts.append(f"Released in [{release['repository']} {release['tag']}]({url}).")
    if request["status"] == "duplicate":
        target = request["duplicate_of"]
        parts.append(f"Same request as [{target}](#{target.lower()}).")
    if "decision" in request:
        parts.append(_cell(request["decision"]))
    return " ".join(parts)


def build_markdown(document: dict, pin: dict) -> str:
    requests = document["requests"]
    names = {capability["id"]: capability["name"] for capability in pin["capabilities"]}
    lines = [
        "# Community requests",
        "",
        "What the community has asked of AIPE, and what became of each request. "
        "Every entry links to the original post, which stays in its author's words; "
        "the summaries here are the curator's.",
        "",
        "Generated from [`requests/requests.yaml`](../requests/requests.yaml) by "
        "`scripts/build.py`. Do not edit by hand. The same content for programs: "
        f"[`requests.json`](requests.json) (format `{SCHEMA_ID}`). "
        f"Sub-projects are named as in AIPE-Registry {pin['source']['tag']}.",
        "",
    ]
    if not requests:
        lines += [
            "No requests have been recorded yet. To make one, see "
            "[how to post](../README.md#how-to-post).",
            "",
        ]
        return "\n".join(lines)

    counts = [f"{sum(r['status'] == status for r in requests)} {heading.lower()}"
              for status, heading in SECTIONS if any(r["status"] == status for r in requests)]
    lines += [f"{len(requests)} requests: {', '.join(counts)}.", ""]
    for status, heading in SECTIONS:
        group = [request for request in requests if request["status"] == status]
        if not group:
            continue
        lines += [f"## {heading}", ""]
        for request in group:
            where = ", ".join(names[c] for c in request["capabilities"]) or \
                f"none ({_cell(request['capabilities_note'])})"
            lines += [
                f"### <a id=\"{request['id'].lower()}\"></a>{request['id']} · {_cell(request['title'])}",
                "",
                _cell(request["summary"]),
                "",
            ]
            if "summary_zh" in request:
                lines += [_cell(request["summary_zh"]), ""]
            outcome = _outcome(request)
            if outcome:
                lines += [outcome, ""]
            lines += [
                f"Kind: {request['kind']} · Sub-project: {where} · "
                f"Posts: {_source_links(request)} · Updated: {request['updated']}",
                "",
            ]
    return "\n".join(lines)


def outputs(document: dict, pin: dict) -> dict[Path, str]:
    return {
        GENERATED / "requests.json":
            json.dumps(build_json(document, pin), indent=2, ensure_ascii=False) + "\n",
        GENERATED / "requests.md": build_markdown(document, pin),
    }
