"""Report what changed between two snapshots, as Markdown.

    uv run python scripts/diff_snapshot.py OLD NEW [--github-output PATH] [--changelog PATH]

Rates are keyed by id and effective_from; catalog SKUs by id. A change is any difference in
price, tiers, free tier, unit, unit size or effective dates. The snapshot date alone is not
a change. --github-output appends ``changed=true|false``; --changelog prepends a dated entry
to the price changelog when something changed.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from ai_cost_compass.pricing.models import RateRecord, Snapshot
from ai_cost_compass.pricing.store import read_snapshot

COMPARED = ("price_usd", "tiers", "free_tier", "unit", "unit_size", "effective_to", "sku_id")


@dataclass
class SnapshotDiff:
    added: list[RateRecord] = field(default_factory=list)
    removed: list[RateRecord] = field(default_factory=list)
    changed: list[tuple[RateRecord, RateRecord]] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        return bool(self.added or self.removed or self.changed)


def _key(row: RateRecord) -> tuple[str, str]:
    return (row.id, row.effective_from.isoformat() if row.effective_from else "")


def _fingerprint(row: RateRecord) -> dict:
    return row.model_dump(mode="json", include=set(COMPARED))


def diff_snapshots(old: Snapshot, new: Snapshot) -> SnapshotDiff:
    result = SnapshotDiff()
    old_rows = {_key(r): r for r in old.rates + old.catalog}
    new_rows = {_key(r): r for r in new.rates + new.catalog}
    for key in sorted(new_rows.keys() - old_rows.keys()):
        result.added.append(new_rows[key])
    for key in sorted(old_rows.keys() - new_rows.keys()):
        result.removed.append(old_rows[key])
    for key in sorted(old_rows.keys() & new_rows.keys()):
        if _fingerprint(old_rows[key]) != _fingerprint(new_rows[key]):
            result.changed.append((old_rows[key], new_rows[key]))
    return result


def _price(row: RateRecord) -> str:
    if row.tiers:
        return "tiered: " + ", ".join(f"{t.start}+ @ {t.price_usd}" for t in row.tiers)
    return "null" if row.price_usd is None else str(row.price_usd)


def to_markdown(diff: SnapshotDiff, old: Snapshot, new: Snapshot) -> str:
    lines = [f"## Price snapshot {old.snapshot_date} -> {new.snapshot_date}", ""]
    if not diff.has_changes:
        lines.append("No changes.")
        return "\n".join(lines) + "\n"
    lines.append(
        f"{len(diff.added)} added, {len(diff.removed)} removed, {len(diff.changed)} changed."
    )
    if diff.added:
        lines += ["", "### Added", "", "| id | price | unit |", "|---|---|---|"]
        lines += [f"| {r.id} | {_price(r)} | {r.unit} |" for r in diff.added]
    if diff.removed:
        lines += ["", "### Removed", "", "| id | price | unit |", "|---|---|---|"]
        lines += [f"| {r.id} | {_price(r)} | {r.unit} |" for r in diff.removed]
    if diff.changed:
        lines += ["", "### Changed", "", "| id | before | after |", "|---|---|---|"]
        for before, after in diff.changed:
            b = f"{_price(before)} per {before.unit_size} {before.unit}"
            a = f"{_price(after)} per {after.unit_size} {after.unit}"
            lines.append(f"| {after.id} | {b} | {a} |")
    return "\n".join(lines) + "\n"


def prepend_changelog(path: Path, entry_date: date, diff: SnapshotDiff) -> None:
    text = path.read_text(encoding="utf-8") if path.exists() else "# Price changelog\n\n"
    entry = (
        f"## {entry_date.isoformat()}\n\n"
        f"- Weekly refresh: {len(diff.added)} added, {len(diff.removed)} removed, "
        f"{len(diff.changed)} changed rates.\n\n"
    )
    index = text.find("\n## ")
    if index == -1:
        text = text.rstrip("\n") + "\n\n" + entry
    else:
        text = text[: index + 1] + entry + text[index + 1 :]
    path.write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path)
    parser.add_argument("--github-output", type=Path)
    parser.add_argument("--changelog", type=Path)
    args = parser.parse_args(argv)

    old, new = read_snapshot(args.old), read_snapshot(args.new)
    diff = diff_snapshots(old, new)
    sys.stdout.write(to_markdown(diff, old, new))
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as fh:
            fh.write(f"changed={'true' if diff.has_changes else 'false'}\n")
    if args.changelog and diff.has_changes:
        prepend_changelog(args.changelog, new.snapshot_date, diff)
    return 0


if __name__ == "__main__":
    sys.exit(main())
