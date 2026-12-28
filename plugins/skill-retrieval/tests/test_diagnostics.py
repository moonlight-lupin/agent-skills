import argparse
import json

from scripts import diagnostics


def _ns(**kw):
    return argparse.Namespace(
        home=str(kw.pop("home")),
        timeout=kw.pop("timeout", 20.0),
        **kw,
    )


def _json(capsys):
    out = capsys.readouterr().out
    return json.loads(out)


def test_status_rebuild_validate_cycle(tmp_path, capsys):
    home = tmp_path / "home"
    home.mkdir()
    assert diagnostics.cmd_rebuild(_ns(home=home)) == 0
    rebuilt = _json(capsys)
    assert rebuilt["ready"] is True
    assert rebuilt["status"] == "ready"
    assert rebuilt["cache_path"]

    assert diagnostics.cmd_status(_ns(home=home, offline=False, strict=True)) == 0
    status = _json(capsys)
    assert status["cache_valid"] is True
    assert status["fresh"] is True
    assert status["skill_count"] == 0

    assert diagnostics.cmd_validate(_ns(home=home)) == 0
    validated = _json(capsys)
    assert validated["ok"] is True
    assert validated["fingerprint_matches"] is True
    assert validated["missing_count"] == 0


def test_explain_missing_skill(tmp_path, capsys):
    home = tmp_path / "home"
    home.mkdir()
    args = argparse.Namespace(
        home=str(home), timeout=20.0, query="kernel driver ioctl",
        skill="not-a-real-skill", platform=None, top=5,
    )
    assert diagnostics.cmd_explain(args) == 0
    report = _json(capsys)
    assert report["ok"] is True
    assert report["skill"]["indexed"] is False
    assert report["skill"]["included_in_top_k"] is False
    assert "not discovered" in report["skill"]["excluded_reason"]


def test_benchmark_small_corpus_meets_targets(capsys):
    args = argparse.Namespace(size=40, timeout=30.0)
    assert diagnostics.cmd_benchmark(args) == 0
    report = _json(capsys)
    assert report["ok"] is True
    assert report["cold_callback_returned_none"] is True
    assert report["cache_restore"]["cache_hit"] is True
    assert all(report["targets"].values())
