"""Command-line interface for Tabayyan. Stdlib only.

Commands:
  tabayyan scan    [paths...]  detect entities, print findings
  tabayyan redact  [paths...]  detect + redact, print sanitised text
  tabayyan domains [paths...]  detect lookalike / homoglyph domains
  tabayyan policy  FILE        validate a residency policy, explain a destination
  tabayyan report  AUDIT.jsonl summarise an audit trail as an evidence report
  tabayyan verify  AUDIT.jsonl check a hash-chained audit trail for tampering

Reads stdin when no path is given or path is '-'. Supports batch over
files and directories.

Exit codes:
  0  clean run (or findings without --fail-on-find)
  1  entities found and --fail-on-find was given (CI / pre-commit gates)
  2  usage or input error (a path that is missing or cannot be read)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Iterable

from . import __version__
from .config import Config
from .engine import DetectionEngine
from .streaming import scan_file
from .entities import Confidence, Match
from .homoglyph import scan_text as _scan_domains
from .redaction import RedactionMode, redact

_CONFIDENCE_ORDER = {Confidence.LOW: 0, Confidence.MEDIUM: 1, Confidence.HIGH: 2}
_TEXT_SUFFIXES = {".txt", ".md", ".log", ".json", ".csv", ".eml", ".text"}


# Paths that could not be read during the current main() call. A gate that
# scanned nothing must not report a clean pass, so main() exits 2 when this
# is non-empty.
_INPUT_ERRORS: list[str] = []


def _input_error(path: str, reason: object = "no such file or directory") -> None:
    _INPUT_ERRORS.append(path)
    print(f"tabayyan: cannot read '{path}': {reason}", file=sys.stderr)


def _iter_inputs(paths: list[str]) -> Iterable[tuple[str, str]]:
    """Yield (source_name, text). '-' or empty -> stdin. Unreadable paths are
    reported on stderr and recorded in _INPUT_ERRORS."""
    if not paths or paths == ["-"]:
        yield ("<stdin>", sys.stdin.read())
        return
    for raw in paths:
        if raw == "-":
            yield ("<stdin>", sys.stdin.read())
            continue
        p = Path(raw)
        if p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and child.suffix.lower() in _TEXT_SUFFIXES:
                    try:
                        yield (str(child), child.read_text(encoding="utf-8", errors="replace"))
                    except OSError as exc:
                        _input_error(str(child), exc)
        elif p.is_file():
            try:
                yield (str(p), p.read_text(encoding="utf-8", errors="replace"))
            except OSError as exc:
                _input_error(raw, exc)
        else:
            _input_error(raw)


def _engine_from_args(args) -> DetectionEngine:
    cfg = getattr(args, "config", None)
    return Config.from_file(cfg).build_engine() if cfg else DetectionEngine()


def _filter_matches(matches: list[Match], args) -> list[Match]:
    out = matches
    if args.min_confidence:
        floor = _CONFIDENCE_ORDER[Confidence(args.min_confidence)]
        out = [m for m in out if _CONFIDENCE_ORDER[m.confidence] >= floor]
    if args.only:
        only = set(args.only)
        out = [m for m in out if m.entity_type.value in only]
    if args.exclude:
        excl = set(args.exclude)
        out = [m for m in out if m.entity_type.value not in excl]
    return out


def _cmd_scan(args) -> int:
    engine = _engine_from_args(args)
    found_any = False
    report = []
    if args.stream:
        for raw in args.paths:
            if raw in ("", "-"):
                _input_error(raw, "--stream requires file paths, not stdin")
                continue
            try:
                matches = _filter_matches(list(scan_file(raw, engine)), args)
            except OSError as exc:
                _input_error(raw, exc)
                continue
            if matches:
                found_any = True
            if args.json:
                report.append({"source": raw, "matches": [m.to_dict() for m in matches]})
            else:
                for m in matches:
                    val = "" if args.no_values else f"  {m.value!r}"
                    print(f"{raw}:{m.start}-{m.end}\t{m.entity_type.value}\t"
                          f"{m.confidence.value}\t{m.category.value}{val}")
        if args.json:
            json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
            sys.stdout.write("\n")
        return (1 if found_any else 0) if args.fail_on_find else 0
    for name, text in _iter_inputs(args.paths):
        matches = _filter_matches(engine.scan(text), args)
        if matches:
            found_any = True
        if args.json:
            report.append({"source": name, "matches": [m.to_dict() for m in matches]})
        else:
            for m in matches:
                val = "" if args.no_values else f"  {m.value!r}"
                print(f"{name}:{m.start}-{m.end}\t{m.entity_type.value}\t"
                      f"{m.confidence.value}\t{m.category.value}{val}")
    if args.json:
        json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    return (1 if found_any else 0) if args.fail_on_find else 0


def _cmd_redact(args) -> int:
    engine = _engine_from_args(args)
    mode = RedactionMode(args.mode)
    if mode is RedactionMode.HASH and not args.salt:
        print(
            "error: --mode hash requires a non-empty --salt (used as the HMAC key); "
            "an empty key leaves short identifiers reversible by brute force.",
            file=sys.stderr,
        )
        return 2
    found_any = False
    inputs = list(_iter_inputs(args.paths))
    multi = len(inputs) > 1
    for name, text in inputs:
        matches = _filter_matches(engine.scan(text), args)
        if matches:
            found_any = True
        result = redact(
            text, matches, mode,
            salt=args.salt, hash_length=args.hash_length,
            partial_keep_last=args.keep_last,
        )
        if args.json:
            payload = result.to_dict()
            payload["source"] = name
            json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
            sys.stdout.write("\n")
        else:
            if multi:
                print(f"===== {name} =====")
            sys.stdout.write(result.text)
            if not result.text.endswith("\n"):
                sys.stdout.write("\n")
            if result.vault:
                print(f"# vault ({len(result.vault)} tokens) — store securely; "
                      f"use --json to capture", file=sys.stderr)
    return (1 if found_any else 0) if args.fail_on_find else 0


def _load_watchlist(path: str | None) -> list[str]:
    if not path:
        return []
    return [ln.strip() for ln in Path(path).read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.startswith("#")]


def _cmd_domains(args) -> int:
    try:
        watchlist = _load_watchlist(args.watchlist)
    except OSError as exc:
        _input_error(args.watchlist, exc)
        return 2
    found_any = False
    report = []
    for name, text in _iter_inputs(args.paths):
        findings = _scan_domains(text, watchlist,
                                 typosquat_max_distance=args.max_distance)
        if findings:
            found_any = True
        if args.json:
            report.append({"source": name, "findings": [vars(f) for f in findings]})
        else:
            for f in findings:
                tgt = f" -> {f.target}" if f.target else ""
                print(f"{name}:{f.start}-{f.end}\t{f.domain}\t{f.reason}\t"
                      f"{f.confidence}{tgt}\t{f.detail}")
    if args.json:
        json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    return (1 if found_any else 0) if args.fail_on_find else 0


def _cmd_policy(args: argparse.Namespace) -> int:
    from .policy import PolicyError, ResidencyPolicy, preset_dict, preset_names

    if args.list_presets:
        for name in preset_names():
            print(f"{name}\t{preset_dict(name)['description']}")
        return 0
    if bool(args.file) == bool(args.preset):
        print("tabayyan: give a policy FILE or --preset NAME (not both)", file=sys.stderr)
        return 2
    try:
        if args.preset and args.init:
            # A starter file: the preset's rules plus placeholder destinations
            # to replace with your own endpoints.
            starter = preset_dict(args.preset)
            rules = starter.pop("rules")
            starter["destinations"] = [
                {"name": "in-kingdom-llm", "hosts": ["llm.example.sa"], "jurisdiction": "SA",
                 "evidence": "REPLACE: contract clause or hosting attestation"},
                {"name": "cloud-llm", "hosts": ["REPLACE.example.com"], "jurisdiction": "XX",
                 "transfer_basis": "REPLACE: your recorded transfer basis"},
            ]
            starter["rules"] = rules
            json.dump(starter, sys.stdout, ensure_ascii=False, indent=2)
            sys.stdout.write("\n")
            return 0
        if args.preset:
            policy = ResidencyPolicy.from_preset(args.preset)
        else:
            policy = ResidencyPolicy.from_file(args.file)
    except OSError as exc:
        _input_error(args.file, exc)
        return 2
    except PolicyError as exc:
        print(f"tabayyan: invalid policy '{args.file or args.preset}': {exc}", file=sys.stderr)
        return 2

    resolutions = []
    for destination in args.destination or []:
        res = policy.resolve(destination)
        decision = policy.evaluate(destination)
        resolutions.append({
            "destination": destination, "host": res.host, "location": res.location,
            "declared": res.destination.name if res.destination else None,
            "jurisdiction": res.jurisdiction, "known": res.known,
            "transfer_basis": decision.transfer_basis,
            # What the policy does to a payload with no detected data. Rules
            # that depend on the data only show up at run time.
            "action_without_data": decision.action,
            "rule_without_data": decision.rule,
        })

    if args.json:
        json.dump({"policy_id": policy.policy_id, "policy": policy.to_dict(),
                   "resolutions": resolutions}, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
        return 0

    label = " ".join(x for x in (policy.name, policy.version) if x) or "(unnamed)"
    print(f"policy {label}  id={policy.policy_id}  valid")
    if policy.description:
        print(policy.description)
    print(f"home={policy.home}  default_action={policy.default_action}  "
          f"response_action={policy.response_action}  "
          f"unknown_destination={policy.unknown_destination}  trust_sa_tld={policy.trust_sa_tld}")
    print(f"destinations ({len(policy.destinations)}):")
    for d in policy.destinations:
        where = "inside" if d.jurisdiction == policy.home else "outside"
        basis = f"  basis: {d.transfer_basis}" if d.transfer_basis else ""
        print(f"  {d.name}\t{d.jurisdiction} ({where})\t{', '.join(d.hosts)}{basis}")
    print(f"rules ({len(policy.rules)}), first match wins:")
    for i, r in enumerate(policy.rules, 1):
        applies = "/".join(sorted(r.direction)) if r.direction else "request"
        print(f"  {i}. {r.name} -> {r.action}  [{applies}]")
    for r in resolutions:
        declared = r["declared"] or ("trusted .sa host" if r["known"] else "NOT DECLARED")
        print(f"{r['destination']}: host={r['host']}  {r['location']}  "
              f"jurisdiction={r['jurisdiction'] or '?'}  [{declared}]  "
              f"no-data action={r['action_without_data']}"
              + (f" (rule {r['rule_without_data']})" if r["rule_without_data"] else ""))
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    from .report import load_audit, render_markdown, summarize

    try:
        summary = summarize(load_audit(args.file))
    except OSError as exc:
        _input_error(args.file, exc)
        return 2
    except ValueError as exc:
        print(f"tabayyan: {exc}", file=sys.stderr)
        return 2
    if args.json:
        json.dump(summary, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(render_markdown(summary))
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    import os

    from .audit_chain import verify

    key = None
    if args.key_env:
        key = os.environ.get(args.key_env)
        if not key:
            print(f"tabayyan: environment variable {args.key_env} is not set", file=sys.stderr)
            return 2
    try:
        result = verify(args.file, key=key, expect_head=args.expect_head)
    except OSError as exc:
        _input_error(args.file, exc)
        return 2
    if args.json:
        json.dump({"ok": result.ok, "records": result.records, "head": result.head,
                   "line": result.line, "error": result.error}, sys.stdout, indent=2)
        sys.stdout.write("\n")
    elif result.ok:
        print(f"OK  {result.records} records, chain intact")
        print(f"head {result.head}")
    else:
        where = f"line {result.line}: " if result.line else ""
        print(f"FAILED  {where}{result.error}")
        print(f"{result.records} records verified before the failure")
    return 0 if result.ok else 1


def _add_common_filters(p: argparse.ArgumentParser) -> None:
    p.add_argument("paths", nargs="*", help="files/dirs, or '-' for stdin")
    p.add_argument("--min-confidence", choices=["low", "medium", "high"],
                   help="drop matches below this confidence")
    p.add_argument("--only", nargs="+", metavar="TYPE", help="keep only these entity types")
    p.add_argument("--exclude", nargs="+", metavar="TYPE", help="drop these entity types")
    p.add_argument("--json", action="store_true", help="emit JSON")
    p.add_argument("--fail-on-find", action="store_true",
                   help="exit 1 if any entity is found (for CI / pre-commit)")
    p.add_argument("--config", help="JSON config: disable/add detectors, thresholds")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tabayyan", description=__doc__.splitlines()[0])
    parser.add_argument("--version", action="version", version=f"tabayyan {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    ps = sub.add_parser("scan", help="detect entities")
    _add_common_filters(ps)
    ps.add_argument("--no-values", action="store_true", help="hide raw values in output")
    ps.add_argument("--stream", action="store_true",
                    help="scan large files incrementally (file paths only)")
    ps.set_defaults(func=_cmd_scan)

    pr = sub.add_parser("redact", help="detect and redact")
    _add_common_filters(pr)
    pr.add_argument("--mode", choices=[m.value for m in RedactionMode], default="mask")
    pr.add_argument("--salt", default="", help="HMAC key for hash mode (required, non-empty)")
    pr.add_argument("--hash-length", type=int, default=12, help="hash token length")
    pr.add_argument("--keep-last", type=int, default=4, help="kept chars in partial mode")
    pr.set_defaults(func=_cmd_redact)
    pd = sub.add_parser("domains", help="detect lookalike / homoglyph domains")
    pd.add_argument("paths", nargs="*", help="files/dirs, or '-' for stdin")
    pd.add_argument("--watchlist", help="file of legitimate domains, one per line")
    pd.add_argument("--max-distance", type=int, default=1,
                    help="max edit distance for typosquat flag")
    pd.add_argument("--json", action="store_true", help="emit JSON")
    pd.add_argument("--fail-on-find", action="store_true",
                    help="exit 1 if any suspicious domain is found")
    pd.set_defaults(func=_cmd_domains)

    pp = sub.add_parser("policy", help="validate a residency policy file")
    pp.add_argument("file", nargs="?", help="residency policy JSON file")
    pp.add_argument("--preset", metavar="NAME", help="show a built-in sector preset instead of a file")
    pp.add_argument("--init", action="store_true",
                    help="with --preset: print a starter policy file to edit")
    pp.add_argument("--list-presets", action="store_true", help="list the built-in presets")
    pp.add_argument("--destination", "-d", action="append", metavar="URL",
                    help="show how this URL or host resolves (repeatable)")
    pp.add_argument("--json", action="store_true", help="emit JSON")
    pp.set_defaults(func=_cmd_policy)

    prp = sub.add_parser("report", help="summarise an audit trail (JSONL) as evidence")
    prp.add_argument("file", help="audit JSONL file written by AuditLog")
    prp.add_argument("--json", action="store_true", help="emit JSON instead of Markdown")
    prp.set_defaults(func=_cmd_report)

    pv = sub.add_parser("verify", help="check a hash-chained audit trail for tampering")
    pv.add_argument("file", help="audit JSONL file written by AuditLog(chain=True)")
    pv.add_argument("--key-env", metavar="VAR",
                    help="name of the environment variable holding the HMAC chain key")
    pv.add_argument("--expect-head", metavar="HASH",
                    help="head hash recorded elsewhere; detects records removed from the end")
    pv.add_argument("--json", action="store_true", help="emit JSON")
    pv.set_defaults(func=_cmd_verify)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _INPUT_ERRORS.clear()
    code = args.func(args)
    return 2 if _INPUT_ERRORS else code


if __name__ == "__main__":
    raise SystemExit(main())
