"""The registration guard: held-out files are refused, pinned files must keep their hashes."""

import hashlib
from pathlib import Path

from scripts import check_sealed


def _repo(tmp_path: Path) -> Path:
    (tmp_path / "eval").mkdir()
    (tmp_path / "docs").mkdir()
    prereg = tmp_path / "docs" / "PREREGISTRATION.md"
    prereg.write_text("marks\n", encoding="utf-8")
    digest = hashlib.sha256(prereg.read_bytes()).hexdigest()
    (tmp_path / "eval" / "pins.sha256").write_text(f"# comment\n{digest} docs/PREREGISTRATION.md\n", encoding="utf-8")
    (tmp_path / "eval" / "heldout.sha256").write_text(
        hashlib.sha256(b"sealed").hexdigest() + "  heldout.jsonl\n", encoding="utf-8"
    )
    return tmp_path


def test_clean_repo_passes(tmp_path):
    assert check_sealed.problems(_repo(tmp_path)) == []


def test_heldout_file_in_tree_fails(tmp_path):
    root = _repo(tmp_path)
    (root / "eval" / "heldout.jsonl").write_text("{}", encoding="utf-8")
    assert any("held-out-like" in p for p in check_sealed.problems(root))


def test_changed_pinned_file_fails(tmp_path):
    root = _repo(tmp_path)
    (root / "docs" / "PREREGISTRATION.md").write_text("marks moved\n", encoding="utf-8")
    assert any("changed" in p for p in check_sealed.problems(root))


def test_missing_pinned_file_fails(tmp_path):
    root = _repo(tmp_path)
    (root / "docs" / "PREREGISTRATION.md").unlink()
    assert any("missing" in p for p in check_sealed.problems(root))


def test_verify_sealed_file(tmp_path):
    root = _repo(tmp_path)
    sealed = tmp_path / "sealed.jsonl"
    sealed.write_bytes(b"sealed")
    assert check_sealed.problems(root, verify=True, sealed=sealed) == []
    sealed.write_bytes(b"changed")
    assert check_sealed.problems(root, verify=True, sealed=sealed) == [
        "sealed held-out file does not match eval/heldout.sha256"
    ]
    assert "not found" in check_sealed.problems(root, verify=True, sealed=tmp_path / "nope.jsonl")[0]


def test_this_repository_passes():
    assert check_sealed.problems() == []


def test_main_exit_codes(capsys):
    assert check_sealed.main([]) == 0
    assert "ok:" in capsys.readouterr().out
