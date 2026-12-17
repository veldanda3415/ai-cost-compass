"""The engine, store, CLI and servers never touch the network at run time."""

import ast
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
PACKAGE = ROOT / "src" / "ai_cost_compass"
NETWORK_ALLOWED = {PACKAGE / "pricing" / "catalog.py"}
NETWORK_MODULES = {
    "httpx",
    "requests",
    "urllib3",
    "aiohttp",
    "socket",
    "http.client",
    "urllib.request",
}

RUNTIME_CHECK = r"""
import socket

def refuse(*args, **kwargs):
    raise RuntimeError("network access at run time")

socket.socket = refuse
socket.create_connection = refuse
socket.getaddrinfo = refuse

import sys
from pathlib import Path
from ai_cost_compass.engine.catalog_search import search
from ai_cost_compass.engine.compare import compare
from ai_cost_compass.engine.estimate import estimate
from ai_cost_compass.engine.listing import list_options
from ai_cost_compass.engine.sources import pricing_sources
from ai_cost_compass.pricing.store import load_snapshot
from ai_cost_compass.request import EstimateRequest, Variant

request = EstimateRequest.model_validate_json(Path(sys.argv[1]).read_text())
for store in (load_snapshot(), load_snapshot(sys.argv[2])):
    estimate(request, store=store)
    pro = {"blocks": {"ai_models": {"preset": {"model": "gemini-pro"}}}}
    compare(request, [Variant(name="pro", overrides=pro)], store=store)
    search("pub sub", store=store)
    pricing_sources(store)
    list_options(store=store)
assert "httpx" not in sys.modules, "httpx was imported at run time"
print("ok")
"""


def test_runtime_paths_make_no_network_calls() -> None:
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            RUNTIME_CHECK,
            str(ROOT / "examples" / "support_chatbot.json"),
            str(ROOT / "tests" / "fixtures" / "test_snapshot.json"),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "ok"


@pytest.mark.filterwarnings("ignore:A test tried to use socket.socket")
def test_in_process_with_sockets_disabled(socket_disabled) -> None:
    from ai_cost_compass.engine.catalog_search import search
    from ai_cost_compass.engine.compare import compare
    from ai_cost_compass.engine.estimate import estimate
    from ai_cost_compass.engine.sources import pricing_sources
    from ai_cost_compass.pricing import store as store_module
    from ai_cost_compass.request import EstimateRequest, Variant

    store_module._bundled.cache_clear()
    request = EstimateRequest.model_validate_json(
        (ROOT / "examples" / "support_chatbot.json").read_text()
    )
    assert estimate(request).summary.unpriced_lines > 0
    compare(request, [Variant(name="same")])
    search("pub sub")
    pricing_sources()

    import socket

    from pytest_socket import SocketBlockedError

    with pytest.raises(SocketBlockedError):
        socket.socket()


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_only_the_catalog_client_imports_network_libraries() -> None:
    offenders = []
    for path in PACKAGE.rglob("*.py"):
        if path in NETWORK_ALLOWED:
            continue
        found = {
            name
            for name in _imports(path)
            if name in NETWORK_MODULES or name.split(".")[0] in {"httpx", "requests", "aiohttp"}
        }
        if found:
            offenders.append(f"{path.relative_to(ROOT)}: {sorted(found)}")
    assert not offenders
