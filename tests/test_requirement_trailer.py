import importlib.util
import os

_PATH = os.path.join(os.path.dirname(__file__), "..", "scripts", "check_evidence_contract.py")
_spec = importlib.util.spec_from_file_location("check_evidence_contract", _PATH)
checker = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(checker)

KNOWN = {"ENT-REQ-001", "ENT-REQ-002"}


def test_known_requirement_id_passes():
    assert checker.requirement_problem("Fix x\n\nRequirement: ENT-REQ-001\n", KNOWN) is None


def test_several_ids_all_must_exist():
    assert checker.requirement_problem("Requirement: ENT-REQ-001, ENT-REQ-002", KNOWN) is None
    assert "ENT-REQ-999" in checker.requirement_problem("Requirement: ENT-REQ-001, ENT-REQ-999", KNOWN)


def test_missing_trailer_fails():
    assert "no 'Requirement:' trailer" == checker.requirement_problem("Fix x\n\nEvidence: pytest", KNOWN)


def test_none_needs_a_reason():
    assert checker.requirement_problem("Requirement: none dependency bump, no stated need", KNOWN) is None
    assert checker.requirement_problem("Requirement: none", KNOWN) is not None
    assert checker.requirement_problem("Requirement: none x", KNOWN) is not None


def test_unknown_id_fails():
    assert checker.requirement_problem("Requirement: ENT-REQ-777", KNOWN) is not None


def test_every_trailer_is_checked_not_only_the_first():
    message = "Fix x\n\nRequirement: ENT-REQ-001\nRequirement: ENT-REQ-999\n"
    assert "ENT-REQ-999" in checker.requirement_problem(message, KNOWN)


def test_a_value_merely_starting_with_none_is_not_the_none_form():
    assert checker.requirement_problem("Requirement: nonexistent-identifier", KNOWN) is not None


def _scratch_repo(tmp_path):
    import subprocess

    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t",
                        *args], check=True, capture_output=True)

    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "m.py").write_text("a\nb\nc\nd\ne\n")
    git("init", "-q", "-b", "main")
    git("add", "app/m.py")
    git("commit", "-q", "-m", "base")
    return git


def test_an_automatically_merged_file_is_not_the_merger_s_to_answer_for(tmp_path, monkeypatch):
    git = _scratch_repo(tmp_path)
    git("checkout", "-q", "-b", "feature")
    (tmp_path / "app" / "m.py").write_text("A\nb\nc\nd\ne\n")
    git("commit", "-q", "-am", "top\n\nRequirement: none brief reason here")
    git("checkout", "-q", "main")
    (tmp_path / "app" / "m.py").write_text("a\nb\nc\nd\nE\n")
    git("commit", "-q", "-am", "bottom\n\nRequirement: none brief reason here")
    git("merge", "-q", "--no-ff", "-m", "Merge feature", "feature")
    monkeypatch.setattr(checker, "ROOT", str(tmp_path))
    monkeypatch.setattr(checker, "_requirement_ids", lambda: set())
    assert checker.check_requirement("HEAD~1..HEAD") == []


def test_a_conflict_resolved_by_hand_in_a_merge_needs_its_own_trailer(tmp_path, monkeypatch):
    git = _scratch_repo(tmp_path)
    git("checkout", "-q", "-b", "feature")
    (tmp_path / "app" / "m.py").write_text("a\nb\nFEATURE\nd\ne\n")
    git("commit", "-q", "-am", "f\n\nRequirement: none brief reason here")
    git("checkout", "-q", "main")
    (tmp_path / "app" / "m.py").write_text("a\nb\nMAIN\nd\ne\n")
    git("commit", "-q", "-am", "m\n\nRequirement: none brief reason here")
    try:
        git("merge", "-q", "--no-ff", "-m", "Merge feature", "feature")
    except Exception:
        (tmp_path / "app" / "m.py").write_text("a\nb\nRESOLVED\nd\ne\n")
        git("add", "app/m.py")
        git("commit", "-q", "-m", "Merge feature")
    monkeypatch.setattr(checker, "ROOT", str(tmp_path))
    monkeypatch.setattr(checker, "_requirement_ids", lambda: set())
    assert any("no 'Requirement:' trailer" in p for p in checker.check_requirement("HEAD~1..HEAD"))


def test_the_pull_request_range_from_ci_replaces_the_main_comparison(monkeypatch):
    monkeypatch.setenv("REQUIREMENT_RANGE", "aaa..bbb")
    seen = []
    monkeypatch.setattr(checker, "_range_commits", lambda r: seen.append(r) or [])
    checker._requirement_commits(None)
    assert seen == ["aaa..bbb"]


def test_a_range_git_cannot_resolve_is_a_finding_not_a_pass(tmp_path, monkeypatch):
    _scratch_repo(tmp_path)
    monkeypatch.setattr(checker, "ROOT", str(tmp_path))
    monkeypatch.setattr(checker, "_requirement_ids", lambda: set())
    assert "did not resolve" in checker.check_requirement("nosuch ^origin/main")[0]
    assert "did not resolve" in checker.check_evidence(False, "nosuch ^origin/main")[0]


def test_a_range_with_exclusions_keeps_main_s_history_out_of_a_stacked_pull_request(tmp_path, monkeypatch):
    git = _scratch_repo(tmp_path)
    git("checkout", "-q", "-b", "parent")
    git("checkout", "-q", "-b", "child")
    (tmp_path / "app" / "m.py").write_text("A\nb\nc\nd\ne\n")
    git("commit", "-q", "-am", "child work\n\nRequirement: none brief reason here")
    git("checkout", "-q", "main")
    (tmp_path / "app" / "m.py").write_text("a\nb\nc\nd\nE\n")
    git("commit", "-q", "-am", "main work without a trailer")
    git("checkout", "-q", "child")
    git("merge", "-q", "--no-edit", "main")
    monkeypatch.setattr(checker, "ROOT", str(tmp_path))
    monkeypatch.setattr(checker, "_requirement_ids", lambda: set())
    # the parent branch lacks main's commit, so base..head alone would judge it
    assert checker.check_requirement("parent..child") != []
    assert checker.check_requirement("child ^parent ^main") == []
