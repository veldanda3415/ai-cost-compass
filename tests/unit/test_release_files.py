"""The release workflow only runs on version tags and publishes to PyPI only when allowed."""

from pathlib import Path

import yaml

ROOT = Path(__file__).parents[2]


def workflow() -> dict:
    return yaml.safe_load((ROOT / ".github" / "workflows" / "release.yml").read_text())


def test_runs_only_on_version_tags() -> None:
    triggers = workflow()[True]  # PyYAML reads the bare key `on` as True
    assert set(triggers) == {"push"}
    assert triggers["push"] == {"tags": ["v*"]}


def test_pypi_publish_is_gated_on_the_environment() -> None:
    jobs = workflow()["jobs"]
    pypi = jobs["pypi"]
    assert pypi["environment"] == "pypi"
    assert pypi["if"] == "needs.pypi-environment.outputs.exists == 'true'"
    assert pypi["permissions"] == {"id-token": "write"}
    steps = " ".join(str(step) for step in pypi["steps"])
    assert "pypa/gh-action-pypi-publish" in steps
    assert "password" not in steps  # trusted publishing, no stored token


def test_build_job_checks_and_builds() -> None:
    runs = " ".join(step.get("run", "") for step in workflow()["jobs"]["build"]["steps"])
    assert "make check" in runs
    assert "uv build" in runs
    assert "ai-cost-compass sources" in runs


def test_changelog_has_unreleased_section() -> None:
    text = (ROOT / "CHANGELOG.md").read_text()
    assert "## [Unreleased]" in text
