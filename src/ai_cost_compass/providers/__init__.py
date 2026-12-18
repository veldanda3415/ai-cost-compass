"""Provider registry.

Each provider is a package under ``providers/<id>/`` holding its options file, templates,
rate map and block calculators. Core modules look providers up here and never name a
provider's services directly.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cache
from importlib.resources import files
from importlib.resources.abc import Traversable
from typing import Any

import yaml

#: provider id -> package that holds its data and calculators
REGISTRY: dict[str, str] = {"gcp": "ai_cost_compass.providers.gcp"}


class UnknownProvider(ValueError):
    pass


@dataclass(frozen=True)
class Provider:
    id: str
    package: str
    #: block id -> dotted module path of a module exposing ``build_lines``
    block_modules: dict[str, str] = field(default_factory=dict)

    def data_file(self, relative: str) -> Traversable:
        resource = files(self.package)
        for part in relative.split("/"):
            resource = resource.joinpath(part)
        return resource

    def template_names(self) -> list[str]:
        folder = self.data_file("templates")
        return sorted(
            entry.name.removesuffix(".yaml")
            for entry in folder.iterdir()
            if entry.name.endswith(".yaml")
        )

    def block_builder(self, block_id: str) -> Callable[..., Any]:
        module = importlib.import_module(self.block_modules[block_id])
        return module.build_lines

    @property
    def rate_map(self) -> dict[str, dict[str, str]]:
        return _rate_map(self.id)


@cache
def get_provider(provider_id: str) -> Provider:
    if provider_id not in REGISTRY:
        raise UnknownProvider(
            f"unknown provider {provider_id!r}; available providers: {', '.join(REGISTRY)}"
        )
    module = importlib.import_module(REGISTRY[provider_id])
    return Provider(id=provider_id, package=REGISTRY[provider_id], block_modules=module.BLOCKS)


@cache
def _rate_map(provider_id: str) -> dict[str, dict[str, str]]:
    provider = get_provider(provider_id)
    data = yaml.safe_load(provider.data_file("rate_map.yaml").read_text(encoding="utf-8"))
    return data["blocks"]


def rate_id(provider_id: str, block: str, billable: str, **params: str) -> str:
    """Fill the rate id template for one billable item from the provider's rate map."""
    try:
        template = _rate_map(provider_id)[block][billable]
    except KeyError as exc:
        raise KeyError(f"rate map has no entry for {block}/{billable}") from exc
    return template.format(**params)
