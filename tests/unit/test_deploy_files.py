"""Static checks on the container and Cloud Run deploy files. Nothing is built or deployed."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
DEPLOY = ROOT / "deploy" / "cloud_run" / "deploy.sh"
DOCKERFILE = ROOT / "Dockerfile"


def run_deploy(*args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Run deploy.sh with a fake gcloud on PATH that fails if it is ever called."""
    return subprocess.run(
        ["bash", str(DEPLOY), *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


@pytest.fixture
def trap_env(tmp_path: Path) -> dict[str, str]:
    fake = tmp_path / "bin"
    fake.mkdir()
    marker = tmp_path / "gcloud-called"
    gcloud = fake / "gcloud"
    gcloud.write_text(f"#!/usr/bin/env bash\ntouch {marker}\nexit 1\n")
    gcloud.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k not in {"PROJECT_ID", "REGION", "SERVICE"}}
    env["PATH"] = f"{fake}{os.pathsep}{env.get('PATH', '')}"
    env["_MARKER"] = str(marker)
    return env


def test_deploy_script_syntax() -> None:
    assert shutil.which("bash")
    subprocess.run(["bash", "-n", str(DEPLOY)], check=True)


def test_deploy_script_is_strict() -> None:
    lines = DEPLOY.read_text().splitlines()
    assert lines[0] == "#!/usr/bin/env bash"
    first_code = next(line for line in lines[1:] if line and not line.startswith("#"))
    assert first_code == "set -euo pipefail"


def test_dry_run_prints_commands_and_runs_nothing(trap_env: dict[str, str]) -> None:
    result = run_deploy("--dry-run", env={**trap_env, "PROJECT_ID": "x"})
    assert result.returncode == 0, result.stderr
    out = result.stdout
    assert "gcloud run deploy ai-cost-compass" in out
    assert "--source ." in out
    assert "--no-allow-unauthenticated" in out
    assert "--min-instances 0" in out
    assert "--region us-central1" in out
    assert "--project x" in out
    assert not Path(trap_env["_MARKER"]).exists(), "gcloud was called during a dry run"


def test_dry_run_honours_region_and_service(trap_env: dict[str, str]) -> None:
    env = {**trap_env, "PROJECT_ID": "x", "REGION": "europe-west4", "SERVICE": "compass-dev"}
    result = run_deploy("--dry-run", env=env)
    assert result.returncode == 0
    assert "gcloud run deploy compass-dev" in result.stdout
    assert "--region europe-west4" in result.stdout


def test_refuses_without_project_id(trap_env: dict[str, str]) -> None:
    result = run_deploy("--dry-run", env=trap_env)
    assert result.returncode != 0
    assert "PROJECT_ID" in result.stderr
    assert not Path(trap_env["_MARKER"]).exists()


def test_unknown_argument_is_rejected(trap_env: dict[str, str]) -> None:
    result = run_deploy("--yes", env={**trap_env, "PROJECT_ID": "x"})
    assert result.returncode == 2


def test_dockerfile() -> None:
    text = DOCKERFILE.read_text()
    froms = [line for line in text.splitlines() if line.startswith("FROM ")]
    assert len(froms) >= 2, "expected a multi-stage build"
    assert all(line.split()[1] == "python:3.12-slim" for line in froms)
    assert "astral-sh/uv" in text
    assert "--frozen" in text
    assert "USER compass" in text
    assert 'CMD ["ai-cost-compass-http"]' in text
    assert "PORT=8080" in text


def test_dockerignore_keeps_secrets_and_tests_out() -> None:
    ignored = (ROOT / ".dockerignore").read_text().split()
    for entry in (".git", ".env", ".venv", "tests"):
        assert entry in ignored


def test_readme_covers_deploy_token_and_cost() -> None:
    text = (ROOT / "deploy" / "cloud_run" / "README.md").read_text()
    assert "deploy.sh --dry-run" in text
    assert "print-identity-token" in text
    assert "scales to zero" in text
