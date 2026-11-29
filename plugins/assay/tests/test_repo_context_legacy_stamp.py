"""0.8.0 rename compat: pre-rename repo-context survey docs keep re-verdicting.

The 0.8.0 rename moved STAMP_MARK text to the assay label. Docs surveyed by
the old plugin carry the dev-pipeline mark; _find_doc and _stamp_fields must
accept both. Imported directly (stdlib script, no subprocess seam needed).
"""
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/repo-context/scripts/inventory.py"
spec = importlib.util.spec_from_file_location("assay_inventory", SCRIPT)
inventory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory)


def _stamp(mark: str) -> str:
    return (f"<!-- {mark} survey_date=2026-11-01 head_sha=abc det_hash=def -->\n")


def test_find_doc_accepts_the_current_mark(tmp_path):
    doc = tmp_path / "standards.md"
    doc.write_text(_stamp(inventory.STAMP_MARK), encoding="utf-8")
    assert inventory._find_doc(tmp_path, doc) == doc


def test_find_doc_accepts_the_pre_rename_mark(tmp_path):
    doc = tmp_path / "standards.md"
    doc.write_text(_stamp(inventory.LEGACY_STAMP_MARK), encoding="utf-8")
    assert inventory._find_doc(tmp_path, doc) == doc


def test_stamp_fields_parse_a_legacy_marked_line():
    fields = inventory._stamp_fields(_stamp(inventory.LEGACY_STAMP_MARK))
    assert fields["survey_date"] == "2026-11-01"
    assert fields["det_hash"] == "def"


def test_stamp_fields_reject_an_unmarked_line():
    assert inventory._stamp_fields("random line\n") is None