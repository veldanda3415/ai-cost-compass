"""Deploy the cost_architect ADK agent to Vertex AI Agent Engine.

The deployed agent talks to the ai-cost-compass MCP server on Cloud Run over streamable HTTP
(``COMPASS_MCP_URL``), sending a Google identity token for the service.

    PROJECT_ID=my-project REGION=us-central1 STAGING_BUCKET=gs://my-bucket \\
    COMPASS_MCP_URL=https://ai-cost-compass-xyz.a.run.app/mcp \\
    uv run python deploy/agent_engine/deploy.py --dry-run

Required env: PROJECT_ID, REGION, STAGING_BUCKET, COMPASS_MCP_URL.
Optional env: COMPASS_MCP_AUDIENCE (default: the origin of COMPASS_MCP_URL),
COMPASS_AGENT_MODEL (default gemini-3.5-flash), SERVICE_ACCOUNT (runtime identity; it needs
roles/run.invoker on the Cloud Run service), DISPLAY_NAME (default ai-cost-compass-agent).

``--dry-run`` prints the configuration and the command, then exits without any network call.
Without it, the script stages a copy of agent/cost_architect with a generated .env and
requirements.txt and runs ``adk deploy agent_engine`` (google-adk 2.17), which builds and
creates a billable Agent Engine instance.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
AGENT_DIR = ROOT / "agent" / "cost_architect"
REQUIRED = ("PROJECT_ID", "REGION", "STAGING_BUCKET", "COMPASS_MCP_URL")
DEFAULT_MODEL = "gemini-3.5-flash"
DEFAULT_DISPLAY_NAME = "ai-cost-compass-agent"
DESCRIPTION = "Estimates the monthly cost of an AI agent and its data platform on Google Cloud."
REQUIREMENTS = ["google-adk>=2.17.0,<3", "mcp>=2.3.0,<3", "google-auth>=2.30"]


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class DeployConfig:
    project_id: str
    region: str
    staging_bucket: str
    mcp_url: str
    display_name: str
    service_account: str | None
    agent_env: dict[str, str] = field(default_factory=dict)
    requirements: list[str] = field(default_factory=lambda: list(REQUIREMENTS))


def origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def load_config(env: Mapping[str, str]) -> DeployConfig:
    values = {name: env.get(name, "").strip() for name in REQUIRED}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise ConfigError(f"missing required environment variables: {', '.join(missing)}")
    url = values["COMPASS_MCP_URL"]
    if urlsplit(url).scheme != "https":
        raise ConfigError(f"COMPASS_MCP_URL must be an https URL, got {url!r}")
    if not values["STAGING_BUCKET"].startswith("gs://"):
        raise ConfigError("STAGING_BUCKET must start with gs://")
    agent_env = {
        "GOOGLE_GENAI_USE_VERTEXAI": "TRUE",
        "COMPASS_MCP_URL": url,
        "COMPASS_MCP_AUDIENCE": env.get("COMPASS_MCP_AUDIENCE", "").strip() or origin(url),
        "COMPASS_AGENT_MODEL": env.get("COMPASS_AGENT_MODEL", "").strip() or DEFAULT_MODEL,
    }
    return DeployConfig(
        project_id=values["PROJECT_ID"],
        region=values["REGION"],
        staging_bucket=values["STAGING_BUCKET"],
        mcp_url=url,
        display_name=env.get("DISPLAY_NAME", "").strip() or DEFAULT_DISPLAY_NAME,
        service_account=env.get("SERVICE_ACCOUNT", "").strip() or None,
        agent_env=agent_env,
    )


def deploy_command(config: DeployConfig, agent_path: str | Path) -> list[str]:
    command = [
        "adk",
        "deploy",
        "agent_engine",
        "--project",
        config.project_id,
        "--region",
        config.region,
        "--display_name",
        config.display_name,
        "--description",
        DESCRIPTION,
    ]
    if config.service_account:
        command += ["--service_account", config.service_account]
    return [*command, str(agent_path)]


def stage_agent(config: DeployConfig, into: Path) -> Path:
    """Copy the agent folder and write its .env and requirements.txt for Agent Engine."""
    target = into / AGENT_DIR.name
    shutil.copytree(
        AGENT_DIR, target, ignore=shutil.ignore_patterns("__pycache__", ".env", ".env.*")
    )
    env_lines = [f"{key}={value}" for key, value in config.agent_env.items()]
    (target / ".env").write_text("\n".join(env_lines) + "\n")
    (target / "requirements.txt").write_text("\n".join(config.requirements) + "\n")
    return target


def main(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deploy cost_architect to Agent Engine.")
    parser.add_argument("--dry-run", action="store_true", help="print the config and exit")
    args = parser.parse_args(argv)
    try:
        config = load_config(os.environ if env is None else env)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(asdict(config), indent=2))
    if args.dry_run:
        command = deploy_command(config, "<staged copy of agent/cost_architect>")
        print("+ " + shlex.join(command))
        print("dry run: nothing was deployed")
        return 0

    if shutil.which("adk") is None:
        print("error: the adk CLI is not on PATH; run `uv sync --all-extras`", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="compass-agent-") as tmp:
        staged = stage_agent(config, Path(tmp))
        command = deploy_command(config, staged)
        print("+ " + shlex.join(command))
        return subprocess.run(command, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
