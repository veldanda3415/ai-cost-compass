"""The sample MCP HTTP client in examples/ (the server half is covered by test_http.py)."""

import importlib.util
from pathlib import Path

import httpx2
import pytest

PATH = Path(__file__).parents[2] / "examples" / "mcp_http_client.py"


@pytest.fixture(scope="module")
def client_module():
    spec = importlib.util.spec_from_file_location("mcp_http_client", PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_connection_error_is_found_inside_exception_groups(client_module) -> None:
    refused = ConnectionRefusedError(111, "Connection refused")
    group = ExceptionGroup("client", [ExceptionGroup("transport", [refused])])
    assert client_module.connection_error(group) is refused
    assert client_module.connection_error(ValueError("other")) is None


def test_httpx_connect_error_counts(client_module) -> None:
    err = httpx2.ConnectError("no server")
    assert client_module.connection_error(RuntimeError("wrapped")) is None
    wrapped = RuntimeError("wrapped")
    wrapped.__cause__ = err
    assert client_module.connection_error(wrapped) is err
