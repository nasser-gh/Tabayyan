"""Residency policy engine.

A declarative answer to one question: *may this data go to that endpoint, and
in what form?* You declare where each LLM endpoint is hosted and write ordered
rules; the engine resolves a destination, evaluates the rules against what was
detected, and returns a decision (allow / redact / block) that the Guard
enforces and records in the audit trail.

    policy = ResidencyPolicy.from_file("residency-policy.json")
    guard = Guard(policy=policy, audit=AuditLog(path="audit.jsonl"))

What this module does NOT do, by design:

* It makes no network calls and cannot verify where a host really is. The
  jurisdiction of a destination is what *you* declare, ideally backed by a
  contract or hosting attestation you reference in `evidence`.
* It does not decide whether a transfer is lawful. `transfer_basis` is your
  organisation's own determination, recorded as free text so the audit trail
  shows which basis was relied on. This is not legal advice.

Stdlib only. JSON (not TOML/YAML) to keep zero runtime dependencies.

Schema (see docs/residency-policy.md for the full reference):
{
  "name": "llm-residency",
  "version": "2026-12",
  "home": "SA",
  "trust_sa_tld": false,
  "unknown_destination": "outside",
  "default_action": "redact",
  "response_action": "redact",
  "destinations": [
    {"name": "in-kingdom-llm", "hosts": ["llm.example.sa"], "jurisdiction": "SA",
     "evidence": "Hosting attestation HA-2026-014"},
    {"name": "cloud-llm", "hosts": ["*.openai.azure.com"], "jurisdiction": "SE",
     "transfer_basis": "Transfer assessment TA-2026-003"}
  ],
  "rules": [
    {"name": "health-stays-home",
     "when": {"location": "outside", "categories": ["sensitive_health"]},
     "action": "block"}
  ]
}
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence
from urllib.parse import urlparse

from .entities import Category, EntityType, Match
from .ndmo import _RANK, Classification, classify

ACTIONS = ("allow", "redact", "block")
LOCATIONS = ("inside", "outside", "unspecified")
DIRECTIONS = ("request", "response")
UNKNOWN_DESTINATION = ("outside", "block")

# Categories that make a payload "personal data" for transfer purposes.
PERSONAL_CATEGORIES = frozenset({
    Category.NATIONAL_IDENTIFIER, Category.FINANCIAL, Category.CONTACT,
    Category.SENSITIVE_HEALTH, Category.PERSON,
})

# Name of the built-in rule reported when `unknown_destination` is "block".
UNKNOWN_DESTINATION_RULE = "builtin:unknown-destination"

_HOST = r"(?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?)(?:\.(?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?))*"
_HOST_PATTERN = re.compile(rf"^(?:\*\.)?{_HOST}$")
_JURISDICTION = re.compile(r"^[A-Z]{2}$")

_CATEGORIES = {c.value: c for c in Category}
_ENTITIES = {e.value: e for e in EntityType}
_CLASSIFICATIONS = {c.value: c for c in Classification}

_TOP_KEYS = {
    "name", "version", "description", "home", "trust_sa_tld", "unknown_destination",
    "default_action", "response_action", "destinations", "rules",
}
_DESTINATION_KEYS = {"name", "hosts", "jurisdiction", "transfer_basis", "evidence"}
_RULE_KEYS = {"name", "when", "action"}
_WHEN_KEYS = {
    "location", "categories", "entities", "min_classification", "personal_data",
    "has_transfer_basis", "known_destination", "destinations", "jurisdictions",
    "direction",
}


class PolicyError(ValueError):
    """The policy document is invalid. The message names the offending key."""


def host_of(destination: str | None) -> str | None:
    """Lower-cased hostname of a URL or bare host, or None."""
    if not destination:
        return None
    if "://" not in destination:
        destination = "//" + destination
    host = urlparse(destination).hostname
    return host.lower() if host else None


@dataclass(frozen=True)
class Destination:
    """An endpoint you have declared, and where you say it is hosted."""

    name: str
    hosts: tuple
    jurisdiction: str
    transfer_basis: str | None = None
    evidence: str | None = None

    def specificity(self, host: str) -> int:
        """How specifically this destination matches `host`; 0 = no match.

        An exact host outranks any wildcard; a longer wildcard suffix
        outranks a shorter one.
        """
        best = 0
        for pattern in self.hosts:
            if pattern.startswith("*."):
                suffix = pattern[1:]  # ".example.com"
                if host.endswith(suffix) and len(host) > len(suffix):
                    best = max(best, len(suffix))
            elif host == pattern:
                best = max(best, 10_000 + len(pattern))
        return best


@dataclass(frozen=True)
class Rule:
    """One ordered rule. Every condition given must hold (logical AND)."""

    name: str
    action: str
    location: frozenset | None = None
    categories: frozenset | None = None
    entities: frozenset | None = None
    min_classification: Classification | None = None
    personal_data: bool | None = None
    has_transfer_basis: bool | None = None
    known_destination: bool | None = None
    destinations: frozenset | None = None
    jurisdictions: frozenset | None = None
    # Which way the text is travelling. None means requests only: a rule has
    # to opt in before it is applied to what the model sends back.
    direction: frozenset | None = None


@dataclass(frozen=True)
class Resolution:
    """Where a destination sits relative to the home jurisdiction."""

    host: str | None
    location: str                        # inside | outside | unspecified
    known: bool                          # declared, or trusted by TLD
    destination: Destination | None = None
    jurisdiction: str | None = None


@dataclass(frozen=True)
class PolicyDecision:
    """The outcome of evaluating a policy for one payload and destination."""

    action: str                          # allow | redact | block
    rule: str | None                     # rule that decided; None = default_action
    location: str
    known_destination: bool
    destination_name: str | None
    jurisdiction: str | None
    transfer_basis: str | None
    policy_id: str
    direction: str = "request"


class ResidencyPolicy:
    """A validated residency policy. Build with `from_dict` / `from_file`."""

    def __init__(
        self,
        destinations: Sequence[Destination] = (),
        rules: Sequence[Rule] = (),
        home: str = "SA",
        default_action: str = "redact",
        response_action: str = "redact",
        unknown_destination: str = "outside",
        trust_sa_tld: bool = False,
        name: str | None = None,
        version: str | None = None,
        description: str | None = None,
    ) -> None:
        self.destinations = tuple(destinations)
        self.rules = tuple(rules)
        self.home = home
        self.default_action = default_action
        self.response_action = response_action
        self.unknown_destination = unknown_destination
        self.trust_sa_tld = trust_sa_tld
        self.name = name
        self.version = version
        self.description = description
        self._validate()
        self.policy_id = self._fingerprint()

    # --- loading -----------------------------------------------------------
    @classmethod
    def from_file(cls, path: "str | Path") -> "ResidencyPolicy":
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise PolicyError(f"policy file is not valid JSON: {exc}") from exc
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: dict) -> "ResidencyPolicy":
        if not isinstance(data, dict):
            raise PolicyError("policy must be a JSON object")
        _reject_unknown(data, _TOP_KEYS, "policy")
        destinations = [
            _parse_destination(d, i) for i, d in enumerate(_as_list(data, "destinations", "policy"))
        ]
        rules = [_parse_rule(r, i) for i, r in enumerate(_as_list(data, "rules", "policy"))]
        return cls(
            destinations=destinations,
            rules=rules,
            home=_as_str(data, "home", "policy", default="SA"),
            default_action=_as_str(data, "default_action", "policy", default="redact"),
            response_action=_as_str(data, "response_action", "policy", default="redact"),
            unknown_destination=_as_str(data, "unknown_destination", "policy", default="outside"),
            trust_sa_tld=_as_bool(data, "trust_sa_tld", "policy", default=False),
            name=_as_str(data, "name", "policy", default=None),
            version=_as_str(data, "version", "policy", default=None),
            description=_as_str(data, "description", "policy", default=None),
        )

    @classmethod
    def from_preset(cls, name: str, destinations: "Sequence[dict]" = (),
                    **overrides) -> "ResidencyPolicy":
        """Build a policy from a built-in sector preset plus your destinations.

            ResidencyPolicy.from_preset("health", destinations=[
                {"name": "in-kingdom-llm", "hosts": ["llm.example.sa"], "jurisdiction": "SA"},
            ])

        A preset is a set of rules and defaults; it declares no endpoints,
        because only you know where yours are hosted. Top-level keys can be
        overridden (`unknown_destination="outside"`, `home="AE"`, ...). See
        `preset_names()` and docs/residency-policy.md. Presets are starting
        points to review, not statements of what any regulation requires.
        """
        data = preset_dict(name)
        data["destinations"] = list(destinations)
        data.update(overrides)
        return cls.from_dict(data)

    def to_dict(self) -> dict:
        """Canonical, JSON-serialisable form (also the fingerprint input)."""
        data = {
            "name": self.name,
            "version": self.version,
            "home": self.home,
            "trust_sa_tld": self.trust_sa_tld,
            "unknown_destination": self.unknown_destination,
            "default_action": self.default_action,
            "response_action": self.response_action,
            "destinations": [
                {"name": d.name, "hosts": list(d.hosts), "jurisdiction": d.jurisdiction,
                 "transfer_basis": d.transfer_basis, "evidence": d.evidence}
                for d in self.destinations
            ],
            "rules": [_rule_to_dict(r) for r in self.rules],
        }
        # Omitted when absent so that policies written before the key existed
        # keep the same fingerprint.
        if self.description is not None:
            data["description"] = self.description
        return data

    # --- evaluation --------------------------------------------------------
    def resolve(self, destination: str | None) -> Resolution:
        """Resolve a URL or host to a location. Most specific pattern wins."""
        try:
            host = host_of(destination)
        except ValueError:
            # Unparseable destination (e.g. a malformed bracketed address):
            # something was specified, so fail closed as an undeclared host.
            return Resolution(host=str(destination), location="outside", known=False)
        if host is None:
            return Resolution(host=None, location="unspecified", known=False)
        host = host.rstrip(".")  # "llm.example.sa." is the same host
        best, best_score = None, 0
        for dest in self.destinations:
            score = dest.specificity(host)
            if score > best_score:
                best, best_score = dest, score
        if best is not None:
            location = "inside" if best.jurisdiction == self.home else "outside"
            return Resolution(host=host, location=location, known=True,
                              destination=best, jurisdiction=best.jurisdiction)
        if self.trust_sa_tld and self.home == "SA" and (host.endswith(".sa") or host == "sa"):
            return Resolution(host=host, location="inside", known=True, jurisdiction="SA")
        # Undeclared host: fail closed, never assume it is at home.
        return Resolution(host=host, location="outside", known=False)

    def evaluate(self, destination: str | None, matches: Sequence[Match] = (),
                 direction: str = "request") -> PolicyDecision:
        """Decide what may happen to a payload with `matches`.

        `direction="request"` is text going to `destination`;
        `direction="response"` is text that came back from it. Rules apply to
        requests unless they name a `direction`; with no matching rule a
        response gets `response_action`.
        """
        if direction not in DIRECTIONS:
            raise ValueError(f"direction must be one of {list(DIRECTIONS)}, got {direction!r}")
        res = self.resolve(destination)
        dest = res.destination

        def decision(action: str, rule: str | None) -> PolicyDecision:
            return PolicyDecision(
                action=action, rule=rule, location=res.location,
                known_destination=res.known,
                destination_name=dest.name if dest else None,
                jurisdiction=res.jurisdiction,
                transfer_basis=dest.transfer_basis if dest else None,
                policy_id=self.policy_id,
                direction=direction,
            )

        # Refusing an undeclared host is a decision about sending. A response
        # already in hand is judged by the rules and response_action instead.
        if (direction == "request" and res.host is not None and not res.known
                and self.unknown_destination == "block"):
            return decision("block", UNKNOWN_DESTINATION_RULE)

        categories = {m.category for m in matches}
        entities = {m.entity_type for m in matches}
        personal = bool(categories & PERSONAL_CATEGORIES)
        level = classify(list(matches))
        has_basis = bool(dest and dest.transfer_basis)

        for rule in self.rules:
            if direction not in (rule.direction or ("request",)):
                continue
            if rule.location is not None and res.location not in rule.location:
                continue
            if rule.categories is not None and not (rule.categories & categories):
                continue
            if rule.entities is not None and not (rule.entities & entities):
                continue
            if rule.min_classification is not None and (
                level is None or _RANK[level] < _RANK[rule.min_classification]
            ):
                continue
            if rule.personal_data is not None and rule.personal_data != personal:
                continue
            if rule.has_transfer_basis is not None and rule.has_transfer_basis != has_basis:
                continue
            if rule.known_destination is not None and rule.known_destination != res.known:
                continue
            if rule.destinations is not None and (dest is None or dest.name not in rule.destinations):
                continue
            if rule.jurisdictions is not None and res.jurisdiction not in rule.jurisdictions:
                continue
            return decision(rule.action, rule.name)
        return decision(self.response_action if direction == "response" else self.default_action, None)

    # --- internals ---------------------------------------------------------
    def _validate(self) -> None:
        if not _JURISDICTION.match(self.home or ""):
            raise PolicyError(f"policy.home must be a two-letter country code, got {self.home!r}")
        if self.default_action not in ACTIONS:
            raise PolicyError(
                f"policy.default_action must be one of {list(ACTIONS)}, got {self.default_action!r}"
            )
        if self.response_action not in ACTIONS:
            raise PolicyError(
                f"policy.response_action must be one of {list(ACTIONS)}, got {self.response_action!r}"
            )
        if self.unknown_destination not in UNKNOWN_DESTINATION:
            raise PolicyError(
                "policy.unknown_destination must be one of "
                f"{list(UNKNOWN_DESTINATION)}, got {self.unknown_destination!r}"
            )
        names: set = set()
        patterns: dict = {}
        for dest in self.destinations:
            if dest.name in names:
                raise PolicyError(f"duplicate destination name {dest.name!r}")
            names.add(dest.name)
            for pattern in dest.hosts:
                if pattern in patterns:
                    raise PolicyError(
                        f"host pattern {pattern!r} is declared by both "
                        f"{patterns[pattern]!r} and {dest.name!r}"
                    )
                patterns[pattern] = dest.name
        rule_names: set = set()
        for rule in self.rules:
            if rule.name in rule_names:
                raise PolicyError(f"duplicate rule name {rule.name!r}")
            if rule.name.startswith("builtin:"):
                raise PolicyError(f"rule name {rule.name!r}: the 'builtin:' prefix is reserved")
            rule_names.add(rule.name)
            for ref in rule.destinations or ():
                if ref not in names:
                    raise PolicyError(
                        f"rule {rule.name!r} refers to undeclared destination {ref!r}"
                    )

    def _fingerprint(self) -> str:
        canonical = json.dumps(self.to_dict(), sort_keys=True, ensure_ascii=False,
                               separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


# --- presets ---------------------------------------------------------------
def preset_names() -> list:
    """Names of the built-in sector presets."""
    from importlib import resources

    return sorted(
        entry.name[:-5] for entry in resources.files("tabayyan.presets").iterdir()
        if entry.name.endswith(".json")
    )


def preset_dict(name: str) -> dict:
    """The raw preset document (rules and defaults, no destinations)."""
    from importlib import resources

    if name not in preset_names():
        raise PolicyError(f"unknown preset {name!r}; available: {preset_names()}")
    text = resources.files("tabayyan.presets").joinpath(f"{name}.json").read_text(encoding="utf-8")
    return json.loads(text)


# --- parsing helpers -------------------------------------------------------
def _reject_unknown(data: dict, allowed: set, where: str) -> None:
    # A misspelled key in a policy must fail loudly: silently ignoring
    # "defualt_action" would leave the reader believing a control is active.
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise PolicyError(f"{where}: unknown key(s) {unknown}; allowed: {sorted(allowed)}")


def _as_list(data: dict, key: str, where: str) -> list:
    value = data.get(key, [])
    if not isinstance(value, list):
        raise PolicyError(f"{where}.{key} must be a list")
    return value


def _as_str(data: dict, key: str, where: str, default=None):
    value = data.get(key, default)
    if value is not None and not isinstance(value, str):
        raise PolicyError(f"{where}.{key} must be a string")
    return value


def _as_bool(data: dict, key: str, where: str, default=None):
    value = data.get(key, default)
    if value is not None and not isinstance(value, bool):
        raise PolicyError(f"{where}.{key} must be true or false")
    return value


def _parse_destination(data, index: int) -> Destination:
    where = f"destinations[{index}]"
    if not isinstance(data, dict):
        raise PolicyError(f"{where} must be an object")
    _reject_unknown(data, _DESTINATION_KEYS, where)
    name = _as_str(data, "name", where)
    if not name:
        raise PolicyError(f"{where}.name is required")
    where = f"destination {name!r}"
    hosts = _as_list(data, "hosts", where)
    if not hosts:
        raise PolicyError(f"{where}: at least one host is required")
    cleaned = []
    for host in hosts:
        if not isinstance(host, str):
            raise PolicyError(f"{where}: hosts must be strings")
        pattern = host.strip().lower()
        if not _HOST_PATTERN.match(pattern):
            raise PolicyError(
                f"{where}: {host!r} is not a host pattern. Use a bare hostname "
                "('llm.example.sa') or a subdomain wildcard ('*.example.com'), "
                "without scheme, port or path."
            )
        cleaned.append(pattern)
    jurisdiction = _as_str(data, "jurisdiction", where)
    if not jurisdiction or not _JURISDICTION.match(jurisdiction):
        raise PolicyError(
            f"{where}.jurisdiction must be a two-letter upper-case country code, "
            f"got {jurisdiction!r}"
        )
    return Destination(
        name=name, hosts=tuple(cleaned), jurisdiction=jurisdiction,
        transfer_basis=_as_str(data, "transfer_basis", where) or None,
        evidence=_as_str(data, "evidence", where) or None,
    )


def _parse_rule(data, index: int) -> Rule:
    where = f"rules[{index}]"
    if not isinstance(data, dict):
        raise PolicyError(f"{where} must be an object")
    _reject_unknown(data, _RULE_KEYS, where)
    name = _as_str(data, "name", where)
    if not name:
        raise PolicyError(f"{where}.name is required")
    where = f"rule {name!r}"
    action = _as_str(data, "action", where)
    if action not in ACTIONS:
        raise PolicyError(f"{where}.action must be one of {list(ACTIONS)}, got {action!r}")
    when = data.get("when", {})
    if not isinstance(when, dict):
        raise PolicyError(f"{where}.when must be an object")
    _reject_unknown(when, _WHEN_KEYS, f"{where}.when")

    def choices(key: str, table: dict):
        if key not in when:
            return None
        raw = when[key]
        values = [raw] if isinstance(raw, str) else raw
        if not isinstance(values, list) or not values:
            raise PolicyError(f"{where}.when.{key} must be a non-empty string or list")
        out = set()
        for v in values:
            if v not in table:
                raise PolicyError(
                    f"{where}.when.{key}: unknown value {v!r}; allowed: {sorted(table)}"
                )
            out.add(table[v])
        return frozenset(out)

    def strings(key: str, pattern=None):
        if key not in when:
            return None
        raw = when[key]
        values = [raw] if isinstance(raw, str) else raw
        if not isinstance(values, list) or not values or not all(isinstance(v, str) for v in values):
            raise PolicyError(f"{where}.when.{key} must be a non-empty string or list of strings")
        if pattern is not None:
            for v in values:
                if not pattern.match(v):
                    raise PolicyError(f"{where}.when.{key}: {v!r} is not a two-letter country code")
        return frozenset(values)

    level = None
    if "min_classification" in when:
        raw = when["min_classification"]
        if raw not in _CLASSIFICATIONS:
            raise PolicyError(
                f"{where}.when.min_classification: unknown value {raw!r}; "
                f"allowed: {sorted(_CLASSIFICATIONS)}"
            )
        level = _CLASSIFICATIONS[raw]

    return Rule(
        name=name, action=action,
        location=choices("location", {v: v for v in LOCATIONS}),
        categories=choices("categories", _CATEGORIES),
        entities=choices("entities", _ENTITIES),
        min_classification=level,
        personal_data=_as_bool(when, "personal_data", f"{where}.when"),
        has_transfer_basis=_as_bool(when, "has_transfer_basis", f"{where}.when"),
        known_destination=_as_bool(when, "known_destination", f"{where}.when"),
        destinations=strings("destinations"),
        jurisdictions=strings("jurisdictions", _JURISDICTION),
        direction=choices("direction", {v: v for v in DIRECTIONS}),
    )


def _rule_to_dict(rule: Rule) -> dict:
    when: dict = {}
    if rule.location is not None:
        when["location"] = sorted(rule.location)
    if rule.categories is not None:
        when["categories"] = sorted(c.value for c in rule.categories)
    if rule.entities is not None:
        when["entities"] = sorted(e.value for e in rule.entities)
    if rule.min_classification is not None:
        when["min_classification"] = rule.min_classification.value
    for key in ("personal_data", "has_transfer_basis", "known_destination"):
        if getattr(rule, key) is not None:
            when[key] = getattr(rule, key)
    if rule.destinations is not None:
        when["destinations"] = sorted(rule.destinations)
    if rule.jurisdictions is not None:
        when["jurisdictions"] = sorted(rule.jurisdictions)
    if rule.direction is not None:
        when["direction"] = sorted(rule.direction)
    return {"name": rule.name, "when": when, "action": rule.action}
