"""One ASGI app: stateless MCP streamable HTTP at ``/mcp`` plus plain JSON routes.

Routes (docs/CONTRACT.md section 5): ``POST /quick-estimate``, ``POST /estimate``,
``POST /compare``, ``POST /compare-models``, ``GET /options``,
``GET /catalog?q=&limit=``, ``GET /healthz`` and ``/mcp``. No route keeps state between
requests; the only module-level state is the read-only snapshot cache in ``pricing.store``.
``ai-cost-compass-http`` serves it with uvicorn on ``$HOST:$PORT`` (default 127.0.0.1:8080, this
machine only; the container image sets ``HOST=0.0.0.0``).
"""

from __future__ import annotations

import os
from typing import Any

from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from ai_cost_compass.engine.catalog_search import search
from ai_cost_compass.engine.compare import compare
from ai_cost_compass.engine.compare_models import compare_models
from ai_cost_compass.engine.estimate import estimate
from ai_cost_compass.engine.listing import list_options
from ai_cost_compass.engine.price import PricingError
from ai_cost_compass.engine.quick import quick_estimate
from ai_cost_compass.pricing.store import RateNotFound, load_snapshot
from ai_cost_compass.providers import UnknownProvider
from ai_cost_compass.request import (
    CompareModelsRequest,
    CompareRequest,
    EstimateRequest,
    QuickEstimateRequest,
)
from ai_cost_compass.resolve import ResolveError
from ai_cost_compass.server import build_server

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8080
MAX_CATALOG_LIMIT = 100
USER_ERRORS = (ResolveError, RateNotFound, PricingError, UnknownProvider)


def _error(status: int, message: str, details: Any = None) -> JSONResponse:
    body: dict[str, Any] = {"error": message}
    if details is not None:
        body["details"] = details
    return JSONResponse(body, status_code=status)


def _validation_details(exc: ValidationError) -> list[dict[str, Any]]:
    return [
        {"loc": list(err["loc"]), "msg": err["msg"], "type": err["type"]} for err in exc.errors()
    ]


async def _json_body(request: Request) -> Any:
    try:
        return await request.json()
    except ValueError as exc:
        raise _BadBody(f"request body is not valid JSON: {exc}") from exc


class _BadBody(Exception):
    pass


async def quick_estimate_route(request: Request) -> Response:
    try:
        body = await _json_body(request)
        parsed = QuickEstimateRequest.model_validate(body)
        result = quick_estimate(parsed)
    except _BadBody as exc:
        return _error(400, str(exc))
    except ValidationError as exc:
        return _error(422, "invalid quick estimate request", _validation_details(exc))
    except USER_ERRORS as exc:
        return _error(422, str(exc))
    return JSONResponse(result.model_dump(mode="json"))


async def estimate_route(request: Request) -> Response:
    try:
        body = await _json_body(request)
        parsed = EstimateRequest.model_validate(body)
        result = estimate(parsed)
    except _BadBody as exc:
        return _error(400, str(exc))
    except ValidationError as exc:
        return _error(422, "invalid estimate request", _validation_details(exc))
    except USER_ERRORS as exc:
        return _error(422, str(exc))
    return JSONResponse(result.model_dump(mode="json"))


async def compare_route(request: Request) -> Response:
    try:
        body = await _json_body(request)
        parsed = CompareRequest.model_validate(body)
        result = compare(parsed.request, parsed.variants)
    except _BadBody as exc:
        return _error(400, str(exc))
    except ValidationError as exc:
        return _error(422, "invalid compare request", _validation_details(exc))
    except USER_ERRORS as exc:
        return _error(422, str(exc))
    return JSONResponse(result.model_dump(mode="json"))


async def compare_models_route(request: Request) -> Response:
    try:
        body = await _json_body(request)
        parsed = CompareModelsRequest.model_validate(body)
        result = compare_models(parsed.request, parsed.models)
    except _BadBody as exc:
        return _error(400, str(exc))
    except ValidationError as exc:
        return _error(422, "invalid compare-models request", _validation_details(exc))
    except USER_ERRORS as exc:
        return _error(422, str(exc))
    return JSONResponse(result.model_dump(mode="json"))


async def options_route(request: Request) -> Response:
    return JSONResponse(list_options())


async def catalog_route(request: Request) -> Response:
    text = request.query_params.get("q", "")
    raw_limit = request.query_params.get("limit", "10")
    try:
        limit = int(raw_limit)
    except ValueError:
        return _error(422, f"limit must be an integer, got {raw_limit!r}")
    if not 1 <= limit <= MAX_CATALOG_LIMIT:
        return _error(422, f"limit must be between 1 and {MAX_CATALOG_LIMIT}, got {limit}")
    return JSONResponse(search(text, limit=limit).model_dump(mode="json"))


async def healthz_route(request: Request) -> Response:
    return JSONResponse(
        {"status": "ok", "snapshot_date": load_snapshot().snapshot_date.isoformat()}
    )


def create_app() -> Starlette:
    """A fresh app. Each call builds its own MCP server and session manager."""
    server = build_server()
    server.custom_route("/quick-estimate", methods=["POST"], name="quick_estimate")(
        quick_estimate_route
    )
    server.custom_route("/estimate", methods=["POST"], name="estimate")(estimate_route)
    server.custom_route("/compare", methods=["POST"], name="compare")(compare_route)
    server.custom_route("/compare-models", methods=["POST"], name="compare_models")(
        compare_models_route
    )
    server.custom_route("/options", methods=["GET"], name="options")(options_route)
    server.custom_route("/catalog", methods=["GET"], name="catalog")(catalog_route)
    server.custom_route("/healthz", methods=["GET"], name="healthz")(healthz_route)
    # host="0.0.0.0" leaves the SDK's localhost-only DNS-rebinding guard off: behind Cloud Run
    # the Host header is the service URL and access is controlled by IAM (see deploy/).
    return server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        host="0.0.0.0",
    )


def main() -> None:
    import uvicorn

    host = os.environ.get("HOST", DEFAULT_HOST)
    port = int(os.environ.get("PORT", DEFAULT_PORT))
    uvicorn.run(create_app(), host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
