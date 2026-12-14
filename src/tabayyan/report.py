"""Evidence report over an audit trail.

Turns the JSONL audit log written by `AuditLog` into a summary a reviewer can
read: how many calls, what happened to them, which destinations and
jurisdictions received personal data, and which policy rules fired.

    from tabayyan.report import load_audit, summarize, render_markdown
    print(render_markdown(summarize(load_audit("audit.jsonl"))))

The audit never contains raw values unless `record_values=True` was set, and
this report never prints them either way: it works on counts only.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, Iterator

_ACTIONS = ("allow", "redact", "block")


def load_audit(path: "str | Path") -> Iterator[dict]:
    """Yield audit records from a JSONL file. Blank lines are skipped; a
    malformed line raises ValueError naming its line number."""
    with open(path, encoding="utf-8") as fh:
        for number, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}: line {number} is not valid JSON: {exc}") from exc
            if not isinstance(record, dict):
                raise ValueError(f"{path}: line {number} is not an audit record")
            yield record


def _bump(table: dict, key, amount: int = 1) -> None:
    table[key] = table.get(key, 0) + amount


def summarize(records: Iterable[dict]) -> dict:
    """Aggregate audit records (dicts, or objects with `to_json`) into counts."""
    total = 0
    actions: dict = {}
    entities: dict = {}
    categories: dict = {}
    classifications: dict = {}
    rules: dict = {}
    policies: dict = {}
    destinations: dict = {}
    personal = health = cross_border = cross_border_blocked = unknown_destination = 0
    cross_border_unredacted = 0
    responses = responses_personal = 0
    first = last = None

    for rec in records:
        if not isinstance(rec, dict):
            rec = json.loads(rec.to_json())
        total += 1
        ts = rec.get("timestamp")
        if ts:
            first = ts if first is None or ts < first else first
            last = ts if last is None or ts > last else last
        action = rec.get("action") or "unknown"
        _bump(actions, action)
        is_personal = bool(rec.get("personal_data_present"))
        is_cross = bool(rec.get("cross_border_transfer"))
        blocked = bool(rec.get("blocked"))
        is_response = rec.get("direction") == "response"
        responses += is_response
        responses_personal += is_response and is_personal
        personal += is_personal
        health += bool(rec.get("health_data_present"))
        cross_border += is_cross
        cross_border_blocked += is_cross and blocked
        # Allowed while cross-border: personal data left the Kingdom unredacted.
        cross_border_unredacted += is_cross and action == "allow"
        if rec.get("known_destination") is False:
            unknown_destination += 1
        for name, count in (rec.get("entity_summary") or {}).items():
            _bump(entities, name, count)
        for name, count in (rec.get("category_summary") or {}).items():
            _bump(categories, name, count)
        if rec.get("data_classification"):
            _bump(classifications, rec["data_classification"])
        if rec.get("policy_id"):
            _bump(policies, rec["policy_id"])
            _bump(rules, rec.get("policy_rule") or "(default action)")

        host = rec.get("destination_host") or "(none)"
        row = destinations.setdefault(host, {
            "host": host,
            "name": rec.get("destination_name"),
            "jurisdiction": rec.get("destination_jurisdiction"),
            "in_kingdom": rec.get("in_kingdom"),
            "transfer_basis": rec.get("transfer_basis"),
            "calls": 0, "personal_data": 0, "cross_border": 0,
            "allow": 0, "redact": 0, "block": 0,
        })
        row["calls"] += 1
        row["personal_data"] += is_personal
        row["cross_border"] += is_cross
        if action in _ACTIONS:
            row[action] += 1

    return {
        "records": total,
        "period": {"first": first, "last": last},
        "actions": {**{a: actions.get(a, 0) for a in _ACTIONS},
                    **{a: n for a, n in actions.items() if a not in _ACTIONS}},
        "personal_data_records": personal,
        "health_data_records": health,
        "cross_border_records": cross_border,
        "cross_border_blocked": cross_border_blocked,
        "cross_border_unredacted": cross_border_unredacted,
        "unknown_destination_records": unknown_destination,
        "response_records": responses,
        "response_personal_data_records": responses_personal,
        "highest_classification": dict(sorted(classifications.items())),
        "categories": dict(sorted(categories.items())),
        "entities": dict(sorted(entities.items())),
        "policies": dict(sorted(policies.items())),
        "rules": dict(sorted(rules.items(), key=lambda kv: (-kv[1], kv[0]))),
        "destinations": sorted(destinations.values(), key=lambda d: (-d["calls"], d["host"])),
    }


def _table(headers: list, rows: list) -> list:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return out


def _location(row: dict) -> str:
    if row["in_kingdom"] is True:
        return "in-Kingdom"
    if row["in_kingdom"] is False:
        return "outside"
    return "unspecified"


def render_markdown(summary: dict) -> str:
    """Render `summarize()` output as a Markdown evidence report."""
    s = summary
    lines = ["# Tabayyan audit evidence report", ""]
    period = s["period"]
    if period["first"]:
        lines += [f"Period: {period['first']} to {period['last']}", ""]
    lines += [f"Records: **{s['records']}**", ""]
    if not s["records"]:
        return "\n".join(lines + ["No audit records.", ""])

    lines += ["## Outcome", ""]
    lines += _table(["Action", "Records"], [[a, n] for a, n in s["actions"].items()])
    lines += [
        "",
        "## Personal data and transfers",
        "",
        *_table(["Measure", "Records"], [
            ["Contained personal data", s["personal_data_records"]],
            ["Contained health data", s["health_data_records"]],
            ["Personal data addressed outside the Kingdom", s["cross_border_records"]],
            ["of which blocked", s["cross_border_blocked"]],
            ["of which sent unredacted (action allow)", s["cross_border_unredacted"]],
            ["Sent to an undeclared destination", s["unknown_destination_records"]],
            ["Model replies checked", s["response_records"]],
            ["of which contained personal data", s["response_personal_data_records"]],
        ]),
        "",
        "## Destinations",
        "",
        *_table(
            ["Host", "Declared as", "Jurisdiction", "Location", "Calls", "Personal",
             "Cross-border", "Allow", "Redact", "Block", "Transfer basis"],
            [[d["host"], d["name"] or "", d["jurisdiction"] or "", _location(d), d["calls"],
              d["personal_data"], d["cross_border"], d["allow"], d["redact"], d["block"],
              d["transfer_basis"] or ""] for d in s["destinations"]],
        ),
        "",
    ]
    if s["rules"]:
        lines += ["## Policy rules that decided", ""]
        lines += _table(["Rule", "Records"], [[r, n] for r, n in s["rules"].items()])
        lines += ["", "Policy id(s): " + ", ".join(f"`{p}` ({n})" for p, n in s["policies"].items()), ""]
    if s["highest_classification"]:
        lines += ["## Highest NDMO classification per record", ""]
        lines += _table(["Level", "Records"], [[k, v] for k, v in s["highest_classification"].items()])
        lines += [""]
    if s["categories"]:
        lines += ["## Detected data categories (entity count)", ""]
        lines += _table(["Category", "Entities"], [[k, v] for k, v in s["categories"].items()])
        lines += [""]
    if s["entities"]:
        lines += ["## Detected entity types (entity count)", ""]
        lines += _table(["Entity", "Count"], [[k, v] for k, v in s["entities"].items()])
        lines += [""]
    lines += [
        "---",
        "Counts only: this report contains no detected values. Jurisdictions and",
        "transfer bases are those declared in the residency policy, not verified",
        "by Tabayyan.",
        "",
    ]
    return "\n".join(lines)
