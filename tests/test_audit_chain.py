"""Hash-chained audit trail: what tampering it detects, and what it cannot."""
from __future__ import annotations

import json
import multiprocessing
import os
import stat
import sys

import pytest

from tabayyan import AuditLog, Guard
from tabayyan.audit_chain import GENESIS, verify
from tabayyan.cli import main
from tabayyan.report import load_audit, summarize

NID = "1010864542"
DEST = "https://contoso.openai.azure.com"


def write(path, n=5, **log_kwargs) -> AuditLog:
    log = AuditLog(path=str(path), chain=True, **log_kwargs)
    guard = Guard(audit=log)
    for i in range(n):
        guard.protect(f"record {i} ID {NID}", destination=DEST)
    return log


def lines(path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def rewrite(path, new_lines) -> None:
    path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


# --- writing ----------------------------------------------------------------
def test_chain_links_every_record(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = write(path, 4)
    records = [json.loads(line) for line in lines(path)]
    assert [r["chain_seq"] for r in records] == [1, 2, 3, 4]
    assert records[0]["chain_prev"] == GENESIS
    assert [r["chain_prev"] for r in records[1:]] == [r["chain_hash"] for r in records[:-1]]
    assert {r["chain_alg"] for r in records} == {"sha256"}
    assert log.head == records[-1]["chain_hash"]
    assert log.records[-1].chain_hash == log.head and log.records[0].chain_seq == 1


def test_intact_chain_verifies(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = write(path, 6)
    result = verify(path)
    assert (result.ok, result.records, result.head, result.error) == (True, 6, log.head, None)


def test_unchained_log_is_unchanged(tmp_path):
    path = tmp_path / "audit.jsonl"
    Guard(audit=AuditLog(path=str(path))).protect(f"ID {NID}", destination=DEST)
    record = json.loads(lines(path)[0])
    assert not any(key.startswith("chain_") for key in record)


def test_a_new_writer_continues_the_chain(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 3)
    second = write(path, 2)
    result = verify(path)
    assert result.ok and result.records == 5 and result.head == second.head


def test_chaining_refuses_an_unchained_file(tmp_path):
    path = tmp_path / "audit.jsonl"
    Guard(audit=AuditLog(path=str(path))).protect(f"ID {NID}", destination=DEST)
    with pytest.raises(ValueError, match="not chained"):
        write(path, 1)
    assert len(lines(path)) == 1          # nothing was appended


def test_in_memory_chain_without_a_file():
    log = AuditLog(chain=True)
    guard = Guard(audit=log)
    guard.protect("a")
    guard.protect("b")
    assert [r.chain_seq for r in log.records] == [1, 2]
    assert log.records[1].chain_prev == log.records[0].chain_hash
    assert log.head == log.records[1].chain_hash


def test_chain_key_alone_turns_chaining_on():
    assert AuditLog(chain_key="k").chain is True
    with pytest.raises(ValueError):
        AuditLog(chain_key="")


def test_large_records_do_not_break_tail_reading(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path=str(path), chain=True)
    guard = Guard(audit=log, record_values=True)
    guard.protect(" ".join(f"user{i}@example.com" for i in range(9000)))   # one line > 64 KiB
    guard.protect(f"ID {NID}")
    guard.protect(f"ID {NID}")
    assert len(lines(path)[0]) > 65536
    assert verify(path).records == 3


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")
def test_chained_file_is_owner_only(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 1)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


# --- tampering that IS detected --------------------------------------------
def test_edited_record_is_detected_at_its_line(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 5)
    rows = lines(path)
    rows[2] = rows[2].replace('"action": "redact"', '"action": "allow"')
    rewrite(path, rows)
    result = verify(path)
    assert (result.ok, result.line, result.records) == (False, 3, 2)
    assert "altered" in result.error


def test_removed_record_is_detected(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 5)
    rows = lines(path)
    del rows[1]
    rewrite(path, rows)
    result = verify(path)
    assert (result.ok, result.line) == (False, 2) and "sequence" in result.error


def test_reordered_records_are_detected(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 5)
    rows = lines(path)
    rows[1], rows[2] = rows[2], rows[1]
    rewrite(path, rows)
    assert verify(path).ok is False and verify(path).line == 2


def test_inserted_record_is_detected(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 4)
    rows = lines(path)
    rows.insert(2, rows[1])
    rewrite(path, rows)
    assert verify(path).ok is False


def test_record_without_chain_fields_is_detected(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 2)
    rows = lines(path) + ['{"action": "allow"}']
    rewrite(path, rows)
    result = verify(path)
    assert (result.ok, result.line) == (False, 3) and "no chain fields" in result.error


def test_garbage_line_is_detected(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 2)
    rewrite(path, lines(path) + ["not json"])
    assert verify(path).error == "not valid JSON"


# --- the stated limits ------------------------------------------------------
def test_truncation_passes_alone_but_fails_against_a_stored_head(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = write(path, 5)
    stored_head = log.head
    rewrite(path, lines(path)[:3])                 # drop the last two records
    assert verify(path).ok is True                 # a shorter chain is still a valid chain
    result = verify(path, expect_head=stored_head)
    assert result.ok is False and "removed from the end" in result.error
    assert verify(path, expect_head=verify(path).head).ok is True


def _recompute(rows, key=None):
    from tabayyan.audit_chain import seal
    out, prev = [], GENESIS
    for i, row in enumerate(rows, 1):
        sealed = seal(json.loads(row), i, prev, key)
        prev = sealed["chain_hash"]
        out.append(json.dumps(sealed, ensure_ascii=False))
    return out


def test_unkeyed_chain_can_be_recomputed_by_whoever_can_write_the_file(tmp_path):
    # Stated limit, pinned by a test so the docs stay honest.
    path = tmp_path / "audit.jsonl"
    write(path, 4)
    rows = lines(path)
    rows[1] = rows[1].replace('"action": "redact"', '"action": "allow"')
    rewrite(path, _recompute(rows))
    assert verify(path).ok is True


def test_keyed_chain_cannot_be_recomputed_without_the_key(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 4, chain_key="correct horse battery staple")
    rows = lines(path)
    rows[1] = rows[1].replace('"action": "redact"', '"action": "allow"')
    rewrite(path, _recompute(rows, key=b"attacker guess"))
    assert verify(path, key="correct horse battery staple").ok is False


# --- keys -------------------------------------------------------------------
def test_keyed_chain_verifies_only_with_the_right_key(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 3, chain_key="k1")
    assert json.loads(lines(path)[0])["chain_alg"] == "hmac-sha256"
    assert verify(path, key="k1").ok is True
    assert verify(path, key=b"k1").ok is True
    wrong = verify(path, key="k2")
    assert wrong.ok is False and wrong.line == 1
    missing = verify(path)
    assert missing.ok is False and "key is required" in missing.error


def test_unkeyed_chain_does_not_verify_as_keyed(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 2)
    assert verify(path, key="k").ok is False


# --- concurrency ------------------------------------------------------------
def _worker(path, n):
    guard = Guard(audit=AuditLog(path=path, chain=True))
    for i in range(n):
        guard.protect(f"ID {NID} #{i}", destination=DEST)


@pytest.mark.skipif(sys.platform == "win32", reason="cross-process locking is POSIX only")
def test_several_processes_can_share_one_chained_file(tmp_path):
    path = str(tmp_path / "audit.jsonl")
    ctx = multiprocessing.get_context("spawn")
    procs = [ctx.Process(target=_worker, args=(path, 40)) for _ in range(4)]
    for p in procs:
        p.start()
    for p in procs:
        p.join(60)
        assert p.exitcode == 0
    result = verify(path)
    assert result.ok and result.records == 160


def test_threads_share_one_log(tmp_path):
    import threading
    path = tmp_path / "audit.jsonl"
    guard = Guard(audit=AuditLog(path=str(path), chain=True))
    threads = [threading.Thread(target=lambda: [guard.protect(f"ID {NID}") for _ in range(50)])
               for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert verify(path).records == 300


# --- report and CLI ---------------------------------------------------------
def test_report_reads_a_chained_file(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 3)
    assert summarize(load_audit(path))["records"] == 3


def test_cli_verify(tmp_path, capsys, monkeypatch):
    path = tmp_path / "audit.jsonl"
    log = write(path, 3, chain_key="s3cret")
    monkeypatch.setenv("TABAYYAN_CHAIN_KEY", "s3cret")
    assert main(["verify", str(path), "--key-env", "TABAYYAN_CHAIN_KEY"]) == 0
    out = capsys.readouterr().out
    assert "OK  3 records" in out and log.head in out

    assert main(["verify", str(path), "--key-env", "TABAYYAN_CHAIN_KEY",
                 "--expect-head", "f" * 64]) == 1
    assert "FAILED" in capsys.readouterr().out

    rows = lines(path)
    rows[0] = rows[0].replace("redact", "allow")
    rewrite(path, rows)
    assert main(["verify", str(path), "--key-env", "TABAYYAN_CHAIN_KEY", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["line"] == 1


def test_cli_verify_input_errors(tmp_path, capsys, monkeypatch):
    assert main(["verify", str(tmp_path / "missing.jsonl")]) == 2
    path = tmp_path / "audit.jsonl"
    write(path, 1)
    monkeypatch.delenv("NOPE_KEY", raising=False)
    assert main(["verify", str(path), "--key-env", "NOPE_KEY"]) == 2
    assert "not set" in capsys.readouterr().err


def test_empty_file_verifies_as_an_empty_chain(tmp_path):
    path = tmp_path / "audit.jsonl"
    path.write_text("", encoding="utf-8")
    result = verify(path)
    assert (result.ok, result.records, result.head) == (True, 0, GENESIS)
    assert os.path.getsize(path) == 0
