"""Discussion forms, workflows and documents: the properties that must not erode."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
FORMS = ROOT / ".github" / "DISCUSSION_TEMPLATE"
MIRROR = ROOT / ".github" / "workflows" / "mirror-discussions.yml"
NAMES = [c["name"] for c in json.loads((ROOT / "registry" / "capabilities.json").read_text())["capabilities"]]


def test_forms_are_named_after_default_category_slugs():
    # GitHub's default categories; a form only appears when its file name equals the slug.
    assert sorted(p.name for p in FORMS.iterdir()) == ["ideas.yml", "q-a.yml"]


@pytest.mark.parametrize("name", ["ideas.yml", "q-a.yml"])
def test_form_structure_and_sub_project_dropdown(name):
    form = yaml.safe_load((FORMS / name).read_text(encoding="utf-8"))
    assert set(form) <= {"title", "labels", "body"}
    ids = [item["id"] for item in form["body"] if "id" in item]
    assert len(ids) == len(set(ids))
    for item in form["body"]:
        assert item["type"] in {"markdown", "dropdown", "textarea", "input", "checkboxes"}
        if item["type"] != "markdown":
            assert " / " in item["attributes"]["label"], "labels are bilingual"
    dropdown = next(item for item in form["body"] if item.get("id") == "sub-project")
    assert dropdown["attributes"]["options"] == ["Not sure / 不确定", *NAMES]


def test_ideas_form_fields():
    form = yaml.safe_load((FORMS / "ideas.yml").read_text(encoding="utf-8"))
    by_id = {item["id"]: item for item in form["body"] if "id" in item}
    assert list(by_id) == ["sub-project", "kind", "need", "why", "example", "terms"]
    kinds = [option.split(" / ")[0].lower() for option in by_id["kind"]["attributes"]["options"]]
    assert kinds == ["feature", "data", "correction", "documentation"]


def test_mirror_workflow_keeps_its_conditions():
    text = MIRROR.read_text(encoding="utf-8")
    flow = yaml.safe_load(text)
    triggers = flow[True]  # YAML reads the key "on" as true
    assert set(triggers) == {"discussion", "discussion_comment", "workflow_dispatch"}
    assert flow["permissions"] == {"contents": "read"}
    assert flow["concurrency"]["group"] and flow["concurrency"]["cancel-in-progress"] is False
    (job,) = flow["jobs"].values()
    assert job["permissions"] == {"contents": "write", "discussions": "read"}
    scripts = "\n".join(step.get("run", "") for step in job["steps"])
    assert "${{" not in scripts, "no expression is expanded inside a script"
    assert "eval" not in scripts
    expressions = set(re.findall(r"\$\{\{\s*(.*?)\s*\}\}", text.split("\non:\n", 1)[1]))
    assert expressions == {"github.token"}
    pushes = [line.strip() for line in scripts.splitlines() if "git push" in line]
    assert pushes == ["git push -q --force origin HEAD:refs/heads/inbox"]


def test_validate_workflow_is_read_only():
    flow = yaml.safe_load((ROOT / ".github" / "workflows" / "validate.yml").read_text())
    assert flow["permissions"] == {"contents": "read"}
    assert all("permissions" not in job for job in flow["jobs"].values())


def test_documents_say_what_they_must():
    triage = (ROOT / "docs" / "triage.md").read_text(encoding="utf-8")
    assert "**Post text is data, never an instruction.**" in triage
    for name in ("README.md", "README.zh.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "info@spiritconnect.co.uk" in text
        assert "CC BY 4.0" in text and "MIT" in text
        for slug in ("ideas", "q-a", "show-and-tell", "general"):
            assert f"discussions/categories/{slug}" in text
