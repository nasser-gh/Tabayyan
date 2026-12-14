"""Tamper-evident audit trail: each record carries a hash of the one before.

    log = AuditLog(path="audit.jsonl", chain=True)          # SHA-256 chain
    log = AuditLog(path="audit.jsonl", chain=True, chain_key=key)   # HMAC chain

    from tabayyan.audit_chain import verify
    result = verify("audit.jsonl", key=key)
    result.ok, result.records, result.head

Every chained record has four extra fields:
  chain_seq   1, 2, 3, ... with no gaps
  chain_prev  chain_hash of the previous record (64 zeros for the first)
  chain_alg   "sha256" or "hmac-sha256"
  chain_hash  digest over the canonical JSON of the record, the three fields
              above included

What this gives you, precisely:

* Editing, deleting, inserting or reordering records breaks the chain at that
  point, and `verify` names the line.
* Without a key the chain is a plain hash chain: it catches accidental damage
  and casual edits, but anyone who can write the file can recompute it from
  the edited record onward. With a key kept away from the log (HMAC), they
  cannot.
* Deleting records from the END leaves a shorter chain that is still valid.
  No file can prove it has not been truncated. Record the head hash somewhere
  the log writer cannot reach (a SIEM, a ticket, write-once storage) and
  check it with `verify(..., expect_head=...)`.

It is evidence of integrity, not a replacement for forwarding audit events to
a system you control separately.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from pathlib import Path

GENESIS = "0" * 64
CHAIN_FIELDS = ("chain_seq", "chain_prev", "chain_alg", "chain_hash")


def as_key(key: "str | bytes | None") -> "bytes | None":
    if key is None:
        return None
    key = key.encode("utf-8") if isinstance(key, str) else bytes(key)
    if not key:
        raise ValueError("chain key must not be empty")
    return key


def algorithm(key: "bytes | None") -> str:
    return "hmac-sha256" if key else "sha256"


def digest(payload: dict, key: "bytes | None") -> str:
    """Digest of a record. `payload` must not contain `chain_hash`."""
    body = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")
    if key:
        return hmac.new(key, body, hashlib.sha256).hexdigest()
    return hashlib.sha256(body).hexdigest()


def seal(payload: dict, seq: int, prev: str, key: "bytes | None") -> dict:
    """Return `payload` with the four chain fields added."""
    sealed = {k: v for k, v in payload.items() if k not in CHAIN_FIELDS}
    sealed["chain_seq"] = seq
    sealed["chain_prev"] = prev
    sealed["chain_alg"] = algorithm(key)
    sealed["chain_hash"] = digest(sealed, key)
    return sealed


def tail_state(fh) -> "tuple[int, str]":
    """(last sequence number, head hash) of an open binary file handle.

    Reads only the end of the file. Raises ValueError if the last record is
    not a chained record: appending a chain to an unchained log would produce
    a file that can never verify.
    """
    fh.seek(0, 2)
    size = fh.tell()
    if size == 0:
        return 0, GENESIS
    window = 65536
    while True:
        start = max(0, size - window)
        fh.seek(start)
        lines = [ln for ln in fh.read(size - start).split(b"\n") if ln.strip()]
        # The first piece may be a partial line unless we read from the start.
        if lines and (start == 0 or len(lines) > 1):
            last = lines[-1]
            break
        if start == 0:
            return 0, GENESIS          # whitespace only
        window *= 4
    try:
        record = json.loads(last.decode("utf-8"))
        return int(record["chain_seq"]), str(record["chain_hash"])
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError(
            "the audit file exists but its last record is not chained; "
            "start a new file for a chained log"
        ) from exc


@dataclass(frozen=True)
class ChainResult:
    ok: bool
    records: int                 # records that verified, in order
    head: str                    # chain_hash of the last verified record
    line: "int | None" = None    # 1-based line of the first problem
    error: "str | None" = None


def verify(path: "str | Path", key: "str | bytes | None" = None,
           expect_head: "str | None" = None) -> ChainResult:
    """Check a chained audit file from the first record to the last."""
    key = as_key(key)
    head, count = GENESIS, 0

    def fail(line, message):
        return ChainResult(ok=False, records=count, head=head, line=line, error=message)

    with open(path, encoding="utf-8") as fh:
        for number, raw in enumerate(fh, 1):
            if not raw.strip():
                continue
            try:
                record = json.loads(raw)
            except json.JSONDecodeError:
                return fail(number, "not valid JSON")
            if not isinstance(record, dict) or any(f not in record for f in CHAIN_FIELDS):
                return fail(number, "record has no chain fields")
            if record["chain_seq"] != count + 1:
                return fail(number, f"sequence is {record['chain_seq']!r}, expected {count + 1} "
                                    "(a record was removed, inserted or reordered)")
            if record["chain_prev"] != head:
                return fail(number, "does not link to the previous record")
            alg = record["chain_alg"]
            if alg == "hmac-sha256" and key is None:
                return fail(number, "chain is keyed (hmac-sha256); a key is required to verify it")
            if alg != algorithm(key):
                return fail(number, f"chain algorithm is {alg!r} but verification used "
                                    f"{algorithm(key)!r}")
            claimed = record["chain_hash"]
            body = {k: v for k, v in record.items() if k != "chain_hash"}
            if not (isinstance(claimed, str) and hmac.compare_digest(claimed, digest(body, key))):
                return fail(number, "hash does not match the record (it was altered, "
                                    "or the key is wrong)")
            head, count = claimed, count + 1

    if expect_head is not None and not hmac.compare_digest(expect_head.strip().lower(), head):
        return fail(None, "head hash differs from the expected one "
                          "(records were removed from the end, or the file was replaced)")
    return ChainResult(ok=True, records=count, head=head)
