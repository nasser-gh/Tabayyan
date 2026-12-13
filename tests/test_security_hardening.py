"""Regression tests for the 0.8.1 security hardening release."""
from __future__ import annotations

import json
import os
import stat
import sys

import pytest

from tabayyan import AuditLog, Guard, scan_and_redact
from tabayyan.cli import main
from tabayyan.config import Config
from tabayyan.redaction import restore
from tabayyan.streaming import scan_file

NID = "1010864542"  # checksum-valid synthetic National ID


# --- partial mode must never return the raw value -------------------------
@pytest.mark.parametrize("value", ["4821", "A482", "48213"])
def test_partial_never_returns_the_whole_value(value):
    out = scan_and_redact(f"MRN: {value}", "partial").text
    assert value not in out


def test_partial_short_value_is_fully_masked():
    assert scan_and_redact("MRN: 4821", "partial").text == "MRN: ****"


def test_partial_keep_last_larger_than_value_masks_everything():
    out = scan_and_redact(f"id {NID}", "partial", keep_last=50).text
    assert out == "id " + "*" * len(NID)


# --- tokenize must not collide with text the author wrote -----------------
def test_tokenize_skips_tokens_already_present_in_input():
    text = f"the literal <SAUDI_NATIONAL_ID_1> is documentation; real id {NID}"
    result = scan_and_redact(text, "tokenize")
    assert "<SAUDI_NATIONAL_ID_1>" not in result.vault
    assert restore(result.text, result.vault) == text


# --- streaming keeps custom labels ----------------------------------------
def test_stream_scan_preserves_custom_label(tmp_path):
    engine = Config.from_dict({
        "custom_detectors": [{"label": "employee_id", "pattern": r"EMP-\d{6}"}],
    }).build_engine()
    f = tmp_path / "doc.txt"
    f.write_text("badge EMP-123456 issued", encoding="utf-8")
    matches = list(scan_file(f, engine))
    assert [m.label for m in matches] == ["employee_id"]


# --- audit log file is owner-only -----------------------------------------
@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")
def test_audit_file_is_created_owner_only(tmp_path):
    path = tmp_path / "audit.jsonl"
    old = os.umask(0)
    try:
        Guard(audit=AuditLog(path=str(path))).protect(f"id {NID}", destination="local")
    finally:
        os.umask(old)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert json.loads(path.read_text(encoding="utf-8"))["action"] == "redact"


# --- tool payloads are scanned --------------------------------------------
def test_openai_tool_call_arguments_are_redacted():
    msgs = [{
        "role": "assistant", "content": None,
        "tool_calls": [{"id": "c1", "type": "function", "function": {
            "name": "lookup", "arguments": json.dumps({"national_id": NID})}}],
    }]
    safe, audits, _vault, _blocked = Guard().protect_messages(msgs)
    assert NID not in json.dumps(safe)
    assert audits and audits[0].action == "redact"
    assert NID in msgs[0]["tool_calls"][0]["function"]["arguments"]  # caller data untouched


def test_legacy_function_call_arguments_are_redacted():
    msgs = [{"role": "assistant", "content": None,
             "function_call": {"name": "lookup", "arguments": f'{{"id": "{NID}"}}'}}]
    safe, *_ = Guard().protect_messages(msgs)
    assert NID not in json.dumps(safe)


def test_anthropic_tool_use_and_tool_result_are_redacted():
    msgs = [
        {"role": "assistant", "content": [
            {"type": "tool_use", "id": "t1", "name": "lookup",
             "input": {"patient": {"ids": [NID]}}}]},
        {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "t1", "content": f"record for {NID}"},
            {"type": "tool_result", "tool_use_id": "t2",
             "content": [{"type": "text", "text": f"again {NID}"}]}]},
    ]
    safe, *_ = Guard().protect_messages(msgs)
    assert NID not in json.dumps(safe)


def test_tool_payload_can_trigger_block():
    from tabayyan import Category
    g = Guard(block_categories=[Category.NATIONAL_IDENTIFIER])
    msgs = [{"role": "assistant", "content": None,
             "tool_calls": [{"function": {"name": "f", "arguments": f'{{"id":"{NID}"}}'}}]}]
    *_, blocked = g.protect_messages(msgs)
    assert blocked is True


# --- CLI: unreadable input is an error, not a clean pass ------------------
def test_cli_missing_path_exits_2(tmp_path, capsys):
    code = main(["scan", "--fail-on-find", str(tmp_path / "nope.txt")])
    assert code == 2
    assert "cannot read" in capsys.readouterr().err


def test_cli_missing_path_exits_2_in_stream_mode(tmp_path):
    assert main(["scan", "--stream", str(tmp_path / "nope.txt")]) == 2


def test_cli_error_takes_precedence_over_findings(tmp_path):
    good = tmp_path / "a.txt"
    good.write_text(f"id {NID}", encoding="utf-8")
    assert main(["scan", "--fail-on-find", str(good), str(tmp_path / "nope.txt")]) == 2


def test_cli_clean_run_still_exits_0(tmp_path):
    good = tmp_path / "a.txt"
    good.write_text("nothing here", encoding="utf-8")
    assert main(["scan", "--fail-on-find", str(good)]) == 0
