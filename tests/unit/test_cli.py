import json
from pathlib import Path

from ai_cost_compass.cli import main

ROOT = Path(__file__).parents[2]
EXAMPLE = str(ROOT / "examples" / "support_chatbot.json")
FIXTURE = str(ROOT / "tests" / "fixtures" / "test_snapshot.json")


def test_estimate_table(capsys) -> None:
    assert main(["estimate", EXAMPLE]) == 0
    out = capsys.readouterr().out
    for label in ("AI models", "Knowledge and RAG", "Data and analytics", "Compute and runtime"):
        assert label in out
    assert "Total per month" in out
    assert "Unpriced lines" not in out  # printed only when some lines are unpriced
    assert "List prices" in out


def test_estimate_json(capsys) -> None:
    assert main(["--snapshot", FIXTURE, "estimate", EXAMPLE, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["summary"]["unpriced_lines"] == 0
    assert float(data["summary"]["monthly"]["likely"]) > 0


def model(name: str) -> dict:
    return {"blocks": {"ai_models": {"preset": {"model": name}}}}


def test_compare(tmp_path: Path, capsys) -> None:
    pro = tmp_path / "pro.json"
    pro.write_text(json.dumps({"blocks": {"ai_models": {"preset": {"model": "gemini-pro"}}}}))
    lite = tmp_path / "lite.json"
    lite.write_text(
        json.dumps({"blocks": {"ai_models": {"preset": {"model": "gemini-flash-lite"}}}})
    )
    args = ["--snapshot", FIXTURE, "compare", EXAMPLE, "--variant", f"pro={pro}"]
    assert main([*args, "--variant", f"lite={lite}"]) == 0
    out = capsys.readouterr().out
    assert out.index("lite") < out.index("pro")
    assert main([*args, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["variants"][0]["name"] == "pro"


def test_options(capsys) -> None:
    assert main(["options"]) == 0
    out = capsys.readouterr().out
    assert "support_chatbot" in out and "retrieval: rag_engine" in out
    assert main(["options", "--json"]) == 0
    model = json.loads(capsys.readouterr().out)["blocks"]["ai_models"]["dropdowns"]["model"]
    assert model["default"] == "google:medium"


def test_search(capsys) -> None:
    assert main(["--snapshot", FIXTURE, "search", "pub sub"]) == 0
    assert "TEST-PUBSUB-0001" in capsys.readouterr().out
    assert main(["search", "pub sub"]) == 0
    assert "Pub/Sub" in capsys.readouterr().out


def test_sources(capsys) -> None:
    assert main(["sources"]) == 0
    out = capsys.readouterr().out
    assert "unpriced" in out and "https://cloud.google.com/bigquery/pricing" in out


def test_bad_value_is_a_clean_error(tmp_path: Path, capsys) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps({"workload": {}, "blocks": {"knowledge": {"preset": {"retrieval": "x"}}}})
    )
    assert main(["estimate", str(bad)]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error:") and "rag_engine" in err and "Traceback" not in err


def test_compare_models(capsys) -> None:
    example = str(Path(__file__).parents[2] / "examples" / "compare_models.json")
    assert main(["compare-models", example, "--model", "llama", "--model", "claude-sonnet"]) == 0
    out = capsys.readouterr().out
    assert out.index("llama-4-maverick") < out.index("claude-sonnet-5-5")
    assert "ranks cost only" in out
    assert main(["compare-models", example, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["quality_assessed"] is False


def test_estimate_prints_assumptions(capsys) -> None:
    example = str(Path(__file__).parents[2] / "examples" / "support_chatbot.json")
    assert main(["estimate", example]) == 0
    out = capsys.readouterr().out
    assert "Assumptions:" in out
    assert "Conversations per day: 2,000 conversations (set in the request)." in out
