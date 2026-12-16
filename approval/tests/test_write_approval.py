"""Isolated regression tests for the memory/skill write-approval gate.

These tests never read, replace, or write the developer's real ~/.hermes/config.yaml.
"""
import pytest

from hermes_cli import config as config_module
from approval import write_approval as wa


@pytest.mark.parametrize("value, expected", [(True, True), (False, False), ("true", True),
    ("enabled", True), ("false", False), ("off", False), ("0", False)])
def test_explicit_values_are_respected(monkeypatch, value, expected):
    monkeypatch.setattr(config_module, "read_user_config_raw",
                        lambda: {"memory": {"write_approval": value}})
    assert wa._read_write_approval_setting(wa.MEMORY) is expected


@pytest.mark.parametrize("raw", [{}, {"memory": {}}, {"memory": {"write_approval": None}},
    {"memory": {"write_approval": "perhaps"}}, {"memory": {"write_approval": 1}}])
def test_missing_null_and_invalid_values_raise(monkeypatch, raw):
    monkeypatch.setattr(config_module, "read_user_config_raw", lambda: raw)
    with pytest.raises(ValueError):
        wa._read_write_approval_setting(wa.MEMORY)


def test_memory_and_skills_read_their_own_settings(monkeypatch):
    monkeypatch.setattr(config_module, "read_user_config_raw", lambda: {
        "memory": {"write_approval": False},
        "skills": {"write_approval": True},
    })
    assert wa._read_write_approval_setting(wa.MEMORY) is False
    assert wa._read_write_approval_setting(wa.SKILLS) is True


def test_config_read_failure_is_reported_as_enabled(monkeypatch):
    def fail():
        raise OSError("synthetic config read failure")
    monkeypatch.setattr(config_module, "read_user_config_raw", fail)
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
