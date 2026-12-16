"""Isolated regression tests for the memory/skill write-approval gate.

These tests never read, replace, or write the developer's real ~/.hermes/config.yaml.
"""
import pytest

from hermes_cli import config as config_module
from approval import write_approval as wa


@pytest.mark.parametrize("value, expected", [(True, True), (False, False), ("true", True),
    ("enabled", True), ("false", False), ("off", False), ("0", False)])
def test_explicit_values_are_respected(monkeypatch, value, expected):
    monkeypatch.setattr(config_module, "read_raw_config_readonly",
                        lambda: {"memory": {"write_approval": value}})
    assert wa._read_write_approval_setting(wa.MEMORY) is expected


@pytest.mark.parametrize("raw", [{}, {"memory": {}}, {"memory": {"write_approval": None}},
    {"memory": {"write_approval": "perhaps"}}, {"memory": {"write_approval": 1}}])
def test_missing_null_and_invalid_values_raise(monkeypatch, raw):
    monkeypatch.setattr(config_module, "read_raw_config_readonly", lambda: raw)
    with pytest.raises(ValueError):
        wa._read_write_approval_setting(wa.MEMORY)


def test_memory_and_skills_read_their_own_settings(monkeypatch):
    monkeypatch.setattr(config_module, "read_raw_config_readonly", lambda: {
        "memory": {"write_approval": False},
        "skills": {"write_approval": True},
    })
    assert wa._read_write_approval_setting(wa.MEMORY) is False
    assert wa._read_write_approval_setting(wa.SKILLS) is True


def test_config_read_failure_is_reported_as_enabled(monkeypatch):
    def fail():
        raise OSError("synthetic config read failure")
    monkeypatch.setattr(config_module, "read_raw_config_readonly", fail)
    assert wa.write_approval_enabled(wa.MEMORY) is True


def test_evaluator_blocks_missing_or_invalid_config(monkeypatch):
    def fail(_subsystem):
        raise ValueError("missing explicit setting")
    monkeypatch.setattr(wa, "_read_write_approval_setting", fail)
    for subsystem in (wa.MEMORY, wa.SKILLS):
        decision = wa.evaluate_gate(subsystem)
        assert decision.blocked
        assert not decision.allow


def test_evaluator_uses_subsystem_setting(monkeypatch):
    observed = []
    def enabled(subsystem):
        observed.append(subsystem)
        return subsystem == wa.SKILLS
    monkeypatch.setattr(wa, "_read_write_approval_setting", enabled)
    monkeypatch.setattr(wa, "current_origin", lambda: "foreground")
    decision_memory = wa.evaluate_gate(wa.MEMORY)
    decision_skills = wa.evaluate_gate(wa.SKILLS)
    assert decision_memory.allow
    assert decision_skills.stage
    assert observed == [wa.MEMORY, wa.SKILLS]


def test_unknown_subsystem_is_blocked():
    decision = wa.evaluate_gate("memory_extra")
    assert decision.blocked
    assert not decision.allow


def test_legacy_normalizer_export_remains_available():
    assert wa._normalize_enabled(True) is True
    assert wa._normalize_enabled(False) is False
    assert wa._normalize_enabled(None) is False
    assert wa._normalize_enabled("legacy-value") is True


def test_stage_write_persists_and_retrieves_record(tmp_path, monkeypatch):
    monkeypatch.setattr(wa, "_pending_path",
                        lambda subsystem, pid: tmp_path / subsystem / f"{pid}.json")
    record = wa.stage_write(wa.MEMORY, {"action": "add", "content": "test"},
                            summary="test proposal", origin="foreground")
    assert record.get("id")
    stored = wa.get_pending(wa.MEMORY, record["id"])
    assert stored == record
    assert stored["payload"]["content"] == "test"


def test_stage_write_returns_failure_on_disk_error(tmp_path, monkeypatch):
    monkeypatch.setattr(wa, "_pending_path",
                        lambda subsystem, pid: tmp_path / subsystem / f"{pid}.json")
    def fail(*_args, **_kwargs):
        raise OSError("synthetic disk failure")
    monkeypatch.setattr(wa, "atomic_json_write", fail)
    result = wa.stage_write(wa.MEMORY, {"action": "add"}, summary="test", origin="foreground")
    assert result.get("success") is False
    assert "error" in result


def test_stage_write_rejects_unknown_subsystem():
    result = wa.stage_write("unknown", {}, summary="test", origin="foreground")
    assert result.get("success") is False


def test_memory_caller_refuses_unverified_staging(monkeypatch):
    from tools import memory_tool
    monkeypatch.setattr(memory_tool, "_pin_matched_entries", lambda _store, _payload: None)
    monkeypatch.setattr(wa, "evaluate_gate", lambda *_a, **_k: wa.GateDecision(stage=True, message="pending"))
    monkeypatch.setattr(wa, "stage_write", lambda *_a, **_k: {"success": False, "error": "disk full"})
    result = memory_tool._gate_or_stage(object(), "summary", "detail", {"action": "add"})
    assert result is not None
    assert "staged" not in result or '"success": false' in result.lower()


def test_skill_caller_refuses_unverified_staging(monkeypatch):
    from types import SimpleNamespace
    import approval
    from tools import skill_manager_tool

    fake = SimpleNamespace(
        SKILLS=wa.SKILLS,
        evaluate_gate=lambda *_a, **_k: wa.GateDecision(stage=True, message="pending"),
        stage_write=lambda *_a, **_k: {"success": False, "error": "disk full"},
        current_origin=lambda: "foreground",
    )
    monkeypatch.setattr(approval, "write_approval", fake, raising=False)
    result = skill_manager_tool._run_write_gate(lambda _wa: ({"action": "create"}, "test"))
    assert result is not None
    assert "refused" in result.lower()


def test_skill_caller_fails_closed_when_approval_import_fails(monkeypatch):
    import builtins
    from tools import skill_manager_tool

    real_import = builtins.__import__
    def fail_approval_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "approval" and "write_approval" in fromlist:
            raise ImportError("synthetic approval import failure")
        return real_import(name, globals, locals, fromlist, level)
    monkeypatch.setattr(builtins, "__import__", fail_approval_import)
    result = skill_manager_tool._run_write_gate(lambda _wa: pytest.fail("staging callback must not run"))
    assert result is not None
    assert "refused" in result.lower()
