import importlib.util
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from ai_cost_compass.pricing.store import read_snapshot

ROOT = Path(__file__).parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "test_snapshot.json"

spec = importlib.util.spec_from_file_location("diff_snapshot", ROOT / "scripts/diff_snapshot.py")
diff_snapshot = importlib.util.module_from_spec(spec)
sys.modules["diff_snapshot"] = diff_snapshot
spec.loader.exec_module(diff_snapshot)


def snapshots():
    old = read_snapshot(FIXTURE)
    return old, old.model_copy(deep=True)


def test_identical_snapshots_report_no_changes() -> None:
    old, new = snapshots()
    new = new.model_copy(update={"snapshot_date": date(2026, 2, 1)})
    diff = diff_snapshot.diff_snapshots(old, new)
    assert not diff.has_changes
    assert "No changes." in diff_snapshot.to_markdown(diff, old, new)


def test_added_removed_and_changed_are_reported() -> None:
    old, new = snapshots()
    removed = new.rates.pop(0)
    added = new.rates[0].model_copy(update={"id": "gcp.brand.new"})
    new.rates.append(added)
    target = next(i for i, r in enumerate(new.rates) if r.id == "gcp.looker_studio_pro.seat")
    new.rates[target] = new.rates[target].model_copy(update={"price_usd": Decimal("11")})

    diff = diff_snapshot.diff_snapshots(old, new)
    assert [r.id for r in diff.added] == ["gcp.brand.new"]
    assert [r.id for r in diff.removed] == [removed.id]
    assert [(a.id, b.price_usd) for a, b in diff.changed] == [
        ("gcp.looker_studio_pro.seat", Decimal("11"))
    ]
    text = diff_snapshot.to_markdown(diff, old, new)
    assert "### Added" in text and "### Removed" in text and "### Changed" in text
    assert "| gcp.looker_studio_pro.seat | 10 per 1 seats | 11 per 1 seats |" in text


def test_free_tier_change_is_a_change() -> None:
    old, new = snapshots()
    i = next(i for i, r in enumerate(new.rates) if r.free_tier is not None)
    tier = new.rates[i].free_tier.model_copy(update={"quantity": Decimal(999)})
    new.rates[i] = new.rates[i].model_copy(update={"free_tier": tier})
    assert len(diff_snapshot.diff_snapshots(old, new).changed) == 1


def test_cli_writes_github_output_and_changelog(tmp_path: Path) -> None:
    old, new = snapshots()
    new.rates.pop()
    new = new.model_copy(update={"snapshot_date": date(2026, 2, 2)})
    old_path, new_path = tmp_path / "old.json", tmp_path / "new.json"
    old_path.write_text(old.model_dump_json())
    new_path.write_text(new.model_dump_json())
    out = tmp_path / "out.txt"
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text("# Price changelog\n\nIntro.\n\n## Unreleased\n\n- old\n")
    assert (
        diff_snapshot.main(
            [
                str(old_path),
                str(new_path),
                "--github-output",
                str(out),
                "--changelog",
                str(changelog),
            ]
        )
        == 0
    )
    assert out.read_text() == "changed=true\n"
    text = changelog.read_text()
    assert text.index("## 2026-02-02") < text.index("## Unreleased")
    assert "0 added, 1 removed, 0 changed" in text
