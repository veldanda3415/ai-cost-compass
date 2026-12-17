"""deploy/agent_engine/deploy.py: dry run prints the config and makes no network call."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
SCRIPT = ROOT / "deploy" / "agent_engine" / "deploy.py"

ENV = {
    "PROJECT_ID": "demo-project",
    "REGION": "us-central1",
    "STAGING_BUCKET": "gs://demo-bucket",
    "COMPASS_MCP_URL": "https://ai-cost-compass-abc.a.run.app/mcp",
}


def load_module():
    spec = importlib.util.spec_from_file_location("agent_engine_deploy", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


deploy = load_module()


def config_json(out: str) -> dict:
    return json.loads(out[: out.index("\n+ ")])


@pytest.mark.usefixtures("socket_disabled")
def test_dry_run_prints_config_without_network(monkeypatch, capsys) -> None:
    def no_subprocess(*args, **kwargs):
        raise AssertionError("dry run must not start a process")

    monkeypatch.setattr(subprocess, "run", no_subprocess)
    monkeypatch.setattr(subprocess, "Popen", no_subprocess)
    assert deploy.main(["--dry-run"], env=ENV) == 0
    out = capsys.readouterr().out
    config = config_json(out)
    assert config["project_id"] == "demo-project"
    assert config["region"] == "us-central1"
    assert config["staging_bucket"] == "gs://demo-bucket"
    assert config["agent_env"] == {
        "GOOGLE_GENAI_USE_VERTEXAI": "TRUE",
        "COMPASS_MCP_URL": ENV["COMPASS_MCP_URL"],
        "COMPASS_MCP_AUDIENCE": "https://ai-cost-compass-abc.a.run.app",
        "COMPASS_AGENT_MODEL": "gemini-3.5-flash",
    }
    assert "+ adk deploy agent_engine --project demo-project --region us-central1" in out
    assert "dry run: nothing was deployed" in out


def test_dry_run_as_a_script() -> None:
    """The documented command, in a child process with the four env vars set."""
    env = {"PATH": "/usr/bin:/bin", **ENV}
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--dry-run"],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert config_json(result.stdout)["mcp_url"] == ENV["COMPASS_MCP_URL"]


@pytest.mark.parametrize("name", sorted(ENV))
def test_refuses_when_a_variable_is_missing(name: str, capsys) -> None:
    env = {k: v for k, v in ENV.items() if k != name}
    assert deploy.main(["--dry-run"], env=env) == 2
    assert name in capsys.readouterr().err


def test_rejects_non_https_url_and_bad_bucket(capsys) -> None:
    assert deploy.main(["--dry-run"], env={**ENV, "COMPASS_MCP_URL": "http://x/mcp"}) == 2
    assert deploy.main(["--dry-run"], env={**ENV, "STAGING_BUCKET": "demo-bucket"}) == 2


def test_optional_settings() -> None:
    env = {
        **ENV,
        "COMPASS_MCP_AUDIENCE": "https://custom.example",
        "COMPASS_AGENT_MODEL": "gemini-3.5-pro",
        "SERVICE_ACCOUNT": "agent@demo-project.iam.gserviceaccount.com",
    }
    config = deploy.load_config(env)
    assert config.agent_env["COMPASS_MCP_AUDIENCE"] == "https://custom.example"
    assert config.agent_env["COMPASS_AGENT_MODEL"] == "gemini-3.5-pro"
    command = deploy.deploy_command(config, "/tmp/agent")
    assert command[command.index("--service_account") + 1] == env["SERVICE_ACCOUNT"]
    assert command[-1] == "/tmp/agent"


def test_stage_agent_writes_env_and_requirements(tmp_path: Path) -> None:
    config = deploy.load_config(ENV)
    staged = deploy.stage_agent(config, tmp_path)
    assert (staged / "agent.py").exists()
    env_text = (staged / ".env").read_text()
    assert f"COMPASS_MCP_URL={ENV['COMPASS_MCP_URL']}" in env_text
    assert "GOOGLE_API_KEY" not in env_text
    assert "google-adk" in (staged / "requirements.txt").read_text()
    assert not (staged / ".env.example").exists()
