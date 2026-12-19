"""``quick_estimate(request)``: a use case described in words, priced at every company size.

For a question with no volumes ("estimate the cost for a car rental company automating its
workflow"), every client should give the same answer. So the server, not the client's model,
picks the template (by the templates' keywords), prices each company size from the provider's
options file, tries the cheaper versions listed there on the reference size, and writes the
answer as markdown. Every figure comes from the engine; this module only formats them.

Provider-agnostic: the sizes, keywords, variants and wording come from the provider's files.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from typing import Literal

from ai_cost_compass.engine.assumptions import number
from ai_cost_compass.engine.compare import estimate_variant
from ai_cost_compass.engine.estimate import Estimation, estimate_full
from ai_cost_compass.model_tiers import resolve_model_name
from ai_cost_compass.options import Options, QuickOptions, load_options, load_template
from ai_cost_compass.pricing.store import RateNotFound, RateStore, load_snapshot
from ai_cost_compass.request import EstimateRequest, QuickEstimateRequest, Variant
from ai_cost_compass.resolve import ResolveError
from ai_cost_compass.result import (
    CheaperVersion,
    QuickEstimateResult,
    Range,
    RunValues,
    SizeEstimate,
)

TemplateSource = Literal["user", "keywords", "default"]
MAX_CHEAPER_SHOWN = 4


class QuickEstimateUnavailable(ResolveError):
    """The provider's options file has no sizes or quick section."""


# --------------------------------------------------------------------------- template pick


def _normalise(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9&]+", " ", text.lower()).strip() + " "


def keyword_matches(use_case: str, keywords: list[str]) -> list[str]:
    """The words of the use case that match a keyword, as the user wrote them (lower case).
    Matching ignores case and punctuation; a keyword ending in ``*`` matches any word that
    starts with it."""
    text = _normalise(use_case)
    found = []
    for keyword in keywords:
        stem = keyword.endswith("*")
        words = _normalise(keyword.rstrip("*")).strip()
        if not words:
            continue
        tail = r"[a-z0-9&]*" if stem else r"(?![a-z0-9&])"
        match = re.search(r"(?<![a-z0-9&])" + re.escape(words) + tail, text)
        if match and match.group(0) not in found:
            found.append(match.group(0))
    return found


def pick_template(
    use_case: str, options: Options, provider: str
) -> tuple[str, list[str], TemplateSource]:
    """The template with the most keyword matches. Ties go to the more specific template: the
    default template (the general one) loses every tie. No match at all gives the default."""
    assert options.quick is not None
    default = options.quick.default_template
    names = [n for n in options.workload.template.values if n != "custom"]
    ordered = [n for n in names if n != default] + [default]
    best, best_hits = default, []
    for name in ordered:
        hits = keyword_matches(use_case, load_template(provider, name).keywords)
        if len(hits) > len(best_hits):
            best, best_hits = name, hits
    return best, best_hits, ("keywords" if best_hits else "default")


# --------------------------------------------------------------------------- pricing


def _size_request(request: QuickEstimateRequest, template: str, size: str) -> EstimateRequest:
    data: dict[str, object] = {
        "provider": request.provider,
        "workload": {"template": template, "size": size},
    }
    if request.region:
        data["region"] = request.region
    if request.as_of:
        data["as_of"] = request.as_of.isoformat()
    return EstimateRequest.model_validate(data)


def _data_summary(options: Options, estimation: Estimation, size: str) -> str:
    spec = options.sizes[size]
    for block_id, setting in spec.blocks.items():
        presets = estimation.resolved.presets[block_id]
        if any(presets.get(d) == v for d, v in setting.unless.items()):
            return "No data warehouse in this template."
    return spec.data_summary or "As set by the template."


def _variant_name(variant_name: str, overrides: dict, store: RateStore, provider: str) -> str:
    model = (
        overrides.get("blocks", {}).get("ai_models", {}).get("preset", {}).get("model")
        if isinstance(overrides.get("blocks"), dict)
        else None
    )
    if isinstance(model, str):
        try:
            return f"{variant_name} ({resolve_model_name(model, store, provider)})"
        except (ResolveError, KeyError, ValueError):
            return variant_name
    return variant_name


def _cheaper_versions(
    quick: QuickOptions,
    base: Estimation,
    store: RateStore,
    provider: str,
    today: date | None,
) -> list[CheaperVersion]:
    out: list[tuple[Decimal, int, CheaperVersion]] = []
    bm = base.result.summary.monthly
    exact = base.result.summary.exact_monthly
    assert exact is not None
    for index, spec in enumerate(quick.variants):
        variant = Variant(name=spec.name, overrides=spec.overrides)
        try:
            priced = estimate_variant(base.resolved.request, variant, store, today)
        except (ResolveError, RateNotFound):
            continue  # a variant that does not fit this template is skipped
        summary = priced.result.summary
        assert summary.exact_monthly is not None
        if summary.unpriced_lines > base.result.summary.unpriced_lines:
            continue
        if summary.exact_monthly.likely >= exact.likely:
            continue  # saves nothing for this template
        m = summary.monthly
        out.append(
            (
                summary.exact_monthly.likely,
                index,
                CheaperVersion(
                    name=_variant_name(spec.name, spec.overrides, store, provider),
                    monthly=m,
                    saving=Range.cents(bm.low - m.low, bm.likely - m.likely, bm.high - m.high),
                ),
            )
        )
    out.sort(key=lambda entry: (entry[0], entry[1]))
    return [entry[2] for entry in out]


def quick_estimate(
    request: QuickEstimateRequest,
    store: RateStore | None = None,
    today: date | None = None,
) -> QuickEstimateResult:
    """Price a use case described in words at every company size. Pure: reads the snapshot."""
    store = store or load_snapshot()
    options = load_options(request.provider)
    if options.quick is None or not options.sizes:
        raise QuickEstimateUnavailable(
            f"provider {request.provider!r} has no company sizes for quick_estimate"
        )
    quick = options.quick

    if request.template is not None:
        template, matched, source = request.template, [], "user"
    else:
        template, matched, source = pick_template(request.use_case, options, request.provider)
    spec = load_template(request.provider, template)

    sizes: list[SizeEstimate] = []
    reference: Estimation | None = None
    for size in options.sizes:
        estimation = estimate_full(
            _size_request(request, template, size), store=store, today=today, with_drivers=True
        )
        if size == quick.reference_size:
            reference = estimation
        result = estimation.result
        conversations = estimation.resolved.line("workload.conversations_per_day")
        assert conversations is not None
        sizes.append(
            SizeEstimate(
                size=size,
                label=options.sizes[size].label,
                description=options.sizes[size].description,
                data_summary=_data_summary(options, estimation, size),
                conversations_per_day=RunValues(
                    low=conversations.low, likely=conversations.likely, high=conversations.high
                ),
                monthly=result.summary.monthly,
                per_conversation=result.summary.per_conversation,
                one_time_setup=result.summary.one_time_setup,
                blocks=result.blocks,
                unpriced_lines=result.summary.unpriced_lines,
                request=estimation.resolved.request.model_dump(mode="json", exclude_none=True),
            )
        )
    assert reference is not None
    cheaper = _cheaper_versions(quick, reference, store, request.provider, today)

    result = QuickEstimateResult(
        use_case=request.use_case,
        template=template,
        template_label=spec.label,
        template_description=spec.description,
        matched_keywords=matched,
        template_source=source,
        sizes=sizes,
        reference_size=quick.reference_size,
        cheaper_versions=cheaper,
        assumptions=reference.result.assumptions,
        biggest_line=reference.result.biggest_line,
        not_included=list(quick.not_included),
        warnings=reference.result.warnings,
        snapshot_date=store.snapshot_date,
        as_of=reference.resolved.as_of,
        scope=options.scope_note,
        answer_markdown="",
    )
    return result.model_copy(update={"answer_markdown": render_markdown(result, quick)})


# --------------------------------------------------------------------------- answer


def money(value: Decimal) -> str:
    sign = "-" if value < 0 else ""
    return f"{sign}${abs(value):,.2f}"


def _conversations(values: RunValues) -> str:
    text = number(values.likely)
    if values.low != values.high:
        text += f" ({number(values.low)} to {number(values.high)})"
    return text


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(row) + " |" for row in rows]
    return out


def _quote(text: str, limit: int = 160) -> str:
    flat = " ".join(text.split()).replace("|", "/").replace("*", "").replace("_", " ")
    return flat if len(flat) <= limit else flat[: limit - 1].rstrip() + "…"


def render_markdown(result: QuickEstimateResult, quick: QuickOptions) -> str:
    sizes = result.sizes
    ref = next(s for s in sizes if s.size == result.reference_size)
    lines: list[str] = [
        f"## Estimated monthly cost on {quick.provider_label}: {result.template_label}",
        "",
        f"For: {_quote(result.use_case)}",
        "",
    ]
    why = {
        "user": "as you asked",
        "default": "the general-purpose template, since no more specific one matched",
        "keywords": "because your request mentions "
        + ", ".join(f'"{k}"' for k in result.matched_keywords),
    }[result.template_source]
    lines += [
        "No volumes were given, so this prices three company sizes. "
        f"Template: **{result.template}** ({why}): {result.template_description}",
        "",
    ]
    rows = [
        ["Conversations a day"] + [_conversations(s.conversations_per_day) for s in sizes],
        ["Data platform"] + [s.data_summary for s in sizes],
        ["**Likely per month**"] + [f"**{money(s.monthly.likely)}**" for s in sizes],
        ["Range (low to high)"]
        + [f"{money(s.monthly.low)} to {money(s.monthly.high)}" for s in sizes],
        ["Per conversation (likely)"] + [money(s.per_conversation.likely) for s in sizes],
    ]
    if any(s.one_time_setup.likely > 0 for s in sizes):
        rows.append(["One-time setup (likely)"] + [money(s.one_time_setup.likely) for s in sizes])
    if any(s.unpriced_lines for s in sizes):
        rows.append(["Unpriced lines"] + [str(s.unpriced_lines) for s in sizes])
    lines += _table([""] + [s.label for s in sizes], rows)

    lines += ["", f"### Where the money goes ({ref.label.lower()}, likely)", ""]
    lines += _table(
        ["Block", "Per month", "Share"],
        [
            [b.label, money(b.likely), f"{b.share_of_likely:.0%}"]
            for b in sorted(ref.blocks, key=lambda b: b.likely, reverse=True)
            if b.likely > 0
        ],
    )
    if result.biggest_line is not None:
        lines += [
            "",
            f"Biggest single line: {result.biggest_line.label} "
            f"({money(result.biggest_line.likely)} likely).",
        ]

    if result.cheaper_versions:
        lines += [
            "",
            f"### Cheaper versions ({ref.label.lower()})",
            "",
        ]
        lines += _table(
            ["Change", "Likely per month", "Saves (likely)"],
            [
                [c.name, money(c.monthly.likely), money(c.saving.likely)]
                for c in result.cheaper_versions[:MAX_CHEAPER_SHOWN]
            ],
        )
        if any("model" in c.name.lower() for c in result.cheaper_versions[:MAX_CHEAPER_SHOWN]):
            lines += [
                "",
                "Model changes are ranked on cost only: check answer quality on your own test "
                "set before switching.",
            ]

    lines += ["", f"### What the {ref.label.lower()} estimate assumes", ""]
    lines += [f"- {a.sentence}" for a in result.assumptions]

    if result.not_included:
        lines += ["", "### Not included", ""]
        lines += [f"- {item}" for item in result.not_included]

    if any(s.unpriced_lines for s in sizes):
        lines += [
            "",
            "Some rates are not filled in yet, so the totals leave those lines out and are lower "
            "than the real cost.",
        ]
    lines += [
        "",
        f"{quick.provider_label} list prices from the snapshot dated "
        f"{result.snapshot_date.isoformat()}, with no negotiated discounts, committed-use "
        "discounts, credits or taxes." + (f" {result.scope}" if result.scope else ""),
        "",
        "To get one exact estimate, give your conversations a day, turns per conversation, "
        "data volumes or preferred model.",
    ]
    return "\n".join(lines) + "\n"
