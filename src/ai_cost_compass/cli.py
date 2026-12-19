"""Command line: ``ai-cost-compass``, with the subcommands quick, estimate, compare,
compare-models, options, search and sources."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError

from ai_cost_compass.engine.catalog_search import search
from ai_cost_compass.engine.compare import compare
from ai_cost_compass.engine.compare_models import compare_models
from ai_cost_compass.engine.estimate import estimate
from ai_cost_compass.engine.listing import list_options
from ai_cost_compass.engine.price import PricingError
from ai_cost_compass.engine.quick import quick_estimate
from ai_cost_compass.engine.sources import pricing_sources
from ai_cost_compass.pricing.store import RateNotFound, load_snapshot
from ai_cost_compass.providers import UnknownProvider
from ai_cost_compass.request import (
    CompareModelsRequest,
    EstimateRequest,
    QuickEstimateRequest,
    Variant,
)
from ai_cost_compass.resolve import ResolveError
from ai_cost_compass.result import (
    BlockTotal,
    CompareModelsResult,
    CompareResult,
    EstimateResult,
    Range,
)

USER_ERRORS = (ResolveError, ValidationError, RateNotFound, PricingError, UnknownProvider)


def money(value: Decimal | None) -> str:
    if value is None:
        return "unknown"
    return f"-${-value:,.2f}" if value < 0 else f"${value:,.2f}"


def _table(rows: list[list[str]], right: set[int]) -> str:
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    out = []
    for n, row in enumerate(rows):
        cells = [
            cell.rjust(widths[i]) if i in right else cell.ljust(widths[i])
            for i, cell in enumerate(row)
        ]
        out.append("  ".join(cells).rstrip())
        if n == 0:
            out.append("  ".join("-" * w for w in widths))
    return "\n".join(out)


def _money_cells(r: Range | BlockTotal) -> list[str]:
    return [money(r.low), money(r.likely), money(r.high)]


def format_estimate(result: EstimateResult) -> str:
    s = result.summary
    rows = [["Block", "Low", "Likely", "High", "Share"]]
    for b in result.blocks:
        rows.append([b.label, *_money_cells(b), f"{b.share_of_likely:.0%}"])
    rows.append(["Total per month", *_money_cells(s.monthly), ""])
    rows.append(["Per conversation", *_money_cells(s.per_conversation), ""])
    rows.append(["One-time setup", *_money_cells(s.one_time_setup), ""])
    lines = [
        f"Estimated monthly cost in {s.currency} (snapshot {s.snapshot_date}, as of {s.as_of})",
        "",
        _table(rows, right={1, 2, 3, 4}),
        "",
    ]
    if result.assumptions:
        lines.append("Assumptions:")
        lines += [f"  - {a.sentence}" for a in result.assumptions]
        lines.append("")
    if result.drivers:
        lines.append("Top drivers:")
        for d in result.drivers:
            swing = money(d.monthly_swing) if d.monthly_swing is not None else "unpriced"
            lines.append(f"  {d.item} ({d.block}): {swing}")
    if result.biggest_line:
        big = result.biggest_line
        lines.append(f"Biggest line: {big.label} ({money(big.likely)})")
    if s.unpriced_lines:
        lines.append(f"Unpriced lines: {s.unpriced_lines}")
    if result.warnings:
        lines.append("Warnings:")
        lines += [f"  [{w.code.value}] {w.message}" for w in result.warnings]
    lines += ["", s.disclaimer] + ([s.scope] if s.scope else [])
    return "\n".join(lines)


def format_compare(result: CompareResult) -> str:
    rows = [["Rank", "Variant", "Low", "Likely", "High", "Delta (likely)"]]
    rows.append(["-", "base", *_money_cells(result.base.monthly), ""])
    for v in result.variants:
        rows.append([str(v.rank), v.name, *_money_cells(v.monthly), money(v.delta.likely)])
    out = [
        f"Comparison (snapshot {result.snapshot_date}, as of {result.as_of})",
        "",
        _table(rows, right={2, 3, 4, 5}),
        "",
    ]
    changed = [v for v in result.variants if v.assumptions]
    if changed:
        out.append("What each variant changes:")
        for v in changed:
            out += [f"  {v.name}: {a.sentence}" for a in v.assumptions]
        out.append("")
    out.append(result.disclaimer)
    if result.scope:
        out.append(result.scope)
    return "\n".join(out)


def format_compare_models(result: CompareModelsResult) -> str:
    rows = [["Rank", "Model", "Tier", "Low", "Likely", "High", "Per turn", "Delta (likely)"]]
    for r in result.rows:
        rows.append(
            [
                str(r.rank),
                r.model_id,
                ", ".join(r.tiers),
                *_money_cells(r.monthly),
                f"${r.per_turn.likely}",
                money(r.delta.likely),
            ]
        )
    lines = [
        f"Models compared (snapshot {result.snapshot_date}, as of {result.as_of}); "
        f"delta against {result.first_model}",
        "",
        _table(rows, right={3, 4, 5, 6, 7}),
    ]
    if result.assumptions:
        lines += ["", "Shared assumptions:"] + [f"  - {a.sentence}" for a in result.assumptions]
    if result.skipped:
        lines += ["", "Skipped:"] + [f"  {s.model}: {s.reason}" for s in result.skipped]
    lines += ["", result.quality_note, result.disclaimer]
    if result.scope:
        lines.append(result.scope)
    return "\n".join(lines)


def _read_request(path: str) -> EstimateRequest:
    return EstimateRequest.model_validate_json(Path(path).read_text(encoding="utf-8"))


def _emit(obj: object, as_json: bool, human: str) -> None:
    if as_json:
        if hasattr(obj, "model_dump_json"):
            print(obj.model_dump_json(indent=2))  # type: ignore[attr-defined]
        else:
            print(json.dumps(obj, indent=2))
    else:
        print(human)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-cost-compass",
        description="Estimate the monthly cost of an AI agent and its data platform.",
    )
    parser.add_argument("--snapshot", help="price snapshot JSON (default: the bundled one)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("quick", help="price a use case in words at every company size")
    p.add_argument("use_case", help='the use case in words, for example "car rental workflow"')
    p.add_argument("--template", help="a template name, only if you want a specific one")
    p.add_argument("--region")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("estimate", help="estimate a request file")
    p.add_argument("file")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("compare", help="compare a request with variants")
    p.add_argument("file")
    p.add_argument(
        "--variant",
        action="append",
        required=True,
        metavar="NAME=PATH",
        help="a partial request JSON merged over the base (repeat up to 6 times)",
    )
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("compare-models", help="price one request on several models")
    p.add_argument(
        "file",
        help="an EstimateRequest, or a CompareModelsRequest ({request, models}) JSON file",
    )
    p.add_argument(
        "--model",
        action="append",
        metavar="NAME",
        help="a model id, alias or <family>:<tier> (repeat; default: every family's tiers)",
    )
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("options", help="list templates, blocks, dropdowns and models")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("search", help="search Billing Catalog SKUs in the snapshot")
    p.add_argument("text")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("sources", help="where the snapshot's prices come from")
    p.add_argument("--json", action="store_true")
    return parser


def run(args: argparse.Namespace) -> int:
    store = load_snapshot(args.snapshot) if args.snapshot else load_snapshot()
    if args.command == "quick":
        quick = quick_estimate(
            QuickEstimateRequest(
                use_case=args.use_case, template=args.template, region=args.region
            ),
            store=store,
        )
        _emit(quick, args.json, quick.answer_markdown.rstrip("\n"))
    elif args.command == "estimate":
        result = estimate(_read_request(args.file), store=store)
        _emit(result, args.json, format_estimate(result))
    elif args.command == "compare":
        variants = []
        for spec in args.variant:
            name, sep, path = spec.partition("=")
            if not sep:
                raise ValueError(f"--variant needs NAME=PATH, got {spec!r}")
            overrides = json.loads(Path(path).read_text(encoding="utf-8"))
            variants.append(Variant(name=name, overrides=overrides))
        result = compare(_read_request(args.file), variants, store=store)
        _emit(result, args.json, format_compare(result))
    elif args.command == "compare-models":
        raw = json.loads(Path(args.file).read_text(encoding="utf-8"))
        if "request" in raw:
            parsed = CompareModelsRequest.model_validate(raw)
            request, models = parsed.request, parsed.models
        else:
            request, models = EstimateRequest.model_validate(raw), None
        result = compare_models(request, args.model or models, store=store)
        _emit(result, args.json, format_compare_models(result))
    elif args.command == "options":
        data = list_options(store=store)
        human = [f"Options (snapshot {data['snapshot_date']})", ""]
        human.append("Templates: " + ", ".join(t["name"] for t in data["templates"]))
        human.append("Models: " + ", ".join(data["models"]))
        human.append("Model tiers (<family>:<tier>):")
        for family in data["model_families"]:
            picks = ", ".join(f"{tier} {model}" for tier, model in family["tiers"].items())
            human.append(f"  {family['family']}: {picks}")
        for block_id, block in data["blocks"].items():
            human += ["", f"{block['label']} ({block_id})"]
            for dropdown_id, dropdown in block["dropdowns"].items():
                values = ", ".join(v["id"] for v in dropdown["values"])
                human.append(f"  {dropdown_id}: {values} (default {dropdown['default']})")
            human.append("  advanced: " + ", ".join(item["id"] for item in block["advanced"]))
        _emit(data, args.json, "\n".join(human))
    elif args.command == "search":
        result = search(args.text, limit=args.limit, store=store)
        rows = [["SKU", "Service", "Description", "Unit", "Rate"]]
        for hit in result.hits:
            rate = "unpriced" if hit.rate is None else f"{hit.rate} per {hit.unit_size}"
            rows.append([hit.sku_id, hit.service, hit.description[:60], hit.unit, rate])
        human = _table(rows, right=set()) if result.hits else "No matching SKUs."
        if result.note:
            human += f"\n\nNote: {result.note}"
        _emit(result, args.json, human)
    elif args.command == "sources":
        result = pricing_sources(store)
        human = "\n".join(
            [
                f"Snapshot {result.snapshot_date} ({result.provider})",
                f"Rates: {result.rate_count} ({result.unpriced_count} unpriced)",
                f"Catalog SKUs: {result.catalog_sku_count}",
                "By family: " + ", ".join(f"{k} {v}" for k, v in result.counts_by_family.items()),
                "By origin: " + ", ".join(f"{k} {v}" for k, v in result.counts_by_origin.items()),
                f"Source pages: {len(result.source_pages)}",
                *[f"  {page}" for page in result.source_pages],
                f"Known gaps: {len(result.gaps)}",
                "",
                result.disclaimer,
            ]
        )
        _emit(result, args.json, human)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except USER_ERRORS as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
