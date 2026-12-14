"""Audit evidence report and the `policy` / `report` CLI commands."""
from __future__ import annotations

import json
from pathlib import Path

from tabayyan import AuditLog, Guard
from tabayyan.cli import main
from tabayyan.policy import ResidencyPolicy
from tabayyan.report import load_audit, render_markdown, summarize

NID = "1010864542"
EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "residency-policy.json"
IN_KINGDOM = "https://llm.example.sa/v1"
CLOUD = "https://contoso.openai.azure.com"


def write_trail(path) -> None:
    g = Guard(policy=ResidencyPolicy.from_file(EXAMPLE), audit=AuditLog(path=str(path)))
    g.protect(f"ID {NID}", destination=IN_KINGDOM)          # allow
    g.protect(f"ID {NID}", destination=CLOUD)               # redact, cross-border
    g.protect("MRN: A1234", destination=CLOUD)              # block, health
    g.protect("nothing", destination=CLOUD)                 # redact rule, no data -> allow
    g.protect("hi", destination="https://api.unknown.io")   # block, undeclared


def test_summary_counts(tmp_path):
    path = tmp_path / "audit.jsonl"
    write_trail(path)
    s = summarize(load_audit(path))
    assert s["records"] == 5
    assert s["actions"] == {"allow": 2, "redact": 1, "block": 2}
    assert s["personal_data_records"] == 3 and s["health_data_records"] == 1
    assert s["cross_border_records"] == 2 and s["cross_border_blocked"] == 1
    assert s["cross_border_unredacted"] == 0
    assert s["unknown_destination_records"] == 1
    assert s["rules"]["health-stays-in-kingdom"] == 1
    by_host = {d["host"]: d for d in s["destinations"]}
    cloud = by_host["contoso.openai.azure.com"]
    assert (cloud["calls"], cloud["jurisdiction"], cloud["cross_border"]) == (3, "SE", 2)
    assert cloud["transfer_basis"] == "Transfer risk assessment TA-2026-003"
    assert by_host["llm.example.sa"]["in_kingdom"] is True


def test_summary_accepts_audit_record_objects():
    log = AuditLog()
    Guard(audit=log).protect(f"ID {NID}", destination=CLOUD)
    s = summarize(log.records)
    assert s["records"] == 1 and s["cross_border_records"] == 1 and s["rules"] == {}


def test_report_reads_records_written_before_policies_existed():
    old = {"timestamp": "2026-07-01T00:00:00+00:00", "destination_host": "x.com",
           "in_kingdom": False, "cross_border_transfer": True, "action": "redact",
           "personal_data_present": True, "health_data_present": False,
           "entity_summary": {"saudi_national_id": 1}, "category_summary": {"national_identifier": 1},
           "redacted": True, "blocked": False}
    s = summarize([old])
    assert s["cross_border_records"] == 1 and s["unknown_destination_records"] == 0
    assert "x.com" in render_markdown(s)


def test_markdown_never_contains_values(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path=str(path))
    Guard(audit=log, record_values=True).protect(f"ID {NID}", destination=CLOUD)
    md = render_markdown(summarize(load_audit(path)))
    assert NID not in md and "contoso.openai.azure.com" in md


def test_empty_trail_renders():
    assert "No audit records." in render_markdown(summarize([]))


def test_cli_report(tmp_path, capsys):
    path = tmp_path / "audit.jsonl"
    write_trail(path)
    assert main(["report", str(path)]) == 0
    out = capsys.readouterr().out
    assert "# Tabayyan audit evidence report" in out and "health-stays-in-kingdom" in out
    assert main(["report", str(path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["records"] == 5


def test_cli_report_errors(tmp_path, capsys):
    assert main(["report", str(tmp_path / "missing.jsonl")]) == 2
    bad = tmp_path / "bad.jsonl"
    bad.write_text("{}\nnot json\n", encoding="utf-8")
    assert main(["report", str(bad)]) == 2
    assert "line 2" in capsys.readouterr().err


def test_cli_policy_validates_and_explains(capsys):
    assert main(["policy", str(EXAMPLE), "-d", IN_KINGDOM, "-d", "api.unknown.io"]) == 0
    out = capsys.readouterr().out
    assert "valid" in out and "in-kingdom-llm" in out and "NOT DECLARED" in out
    assert main(["policy", str(EXAMPLE), "--json", "-d", CLOUD]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["resolutions"][0]["jurisdiction"] == "SE" and len(data["policy_id"]) == 16


def test_cli_policy_rejects_bad_files(tmp_path, capsys):
    bad = tmp_path / "p.json"
    bad.write_text(json.dumps({"defualt_action": "block"}), encoding="utf-8")
    assert main(["policy", str(bad)]) == 2
    assert "unknown key" in capsys.readouterr().err
    assert main(["policy", str(tmp_path / "missing.json")]) == 2
