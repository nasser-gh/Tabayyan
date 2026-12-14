"""Built-in sector presets: each must do what its description says."""
from __future__ import annotations

import json

import pytest

from tabayyan import Guard
from tabayyan.cli import main
from tabayyan.policy import PolicyError, ResidencyPolicy, preset_dict, preset_names

NID = "1010864542"
IBAN = "SA0380000000608010167519"
CARD = "4539 1488 0343 6467"
MRN = "MRN: A1234"

HOME = "https://llm.example.sa"
CLOUD_WITH_BASIS = "https://basis.example.com"
CLOUD_NO_BASIS = "https://nobasis.example.com"
UNDECLARED = "https://api.unknown.io"

DESTINATIONS = [
    {"name": "home", "hosts": ["llm.example.sa"], "jurisdiction": "SA"},
    {"name": "cloud-basis", "hosts": ["basis.example.com"], "jurisdiction": "SE", "transfer_basis": "TA-1"},
    {"name": "cloud-nobasis", "hosts": ["nobasis.example.com"], "jurisdiction": "US"},
]


def guard(preset: str) -> Guard:
    return Guard(policy=ResidencyPolicy.from_preset(preset, destinations=DESTINATIONS))


def action(preset, text, destination, reply=False):
    g = guard(preset)
    pr = g.protect_response(text, destination) if reply else g.protect(text, destination)
    return pr.audit.action


def test_the_shipped_presets():
    assert preset_names() == ["baseline", "financial", "government", "health", "strict"]


@pytest.mark.parametrize("name", ["baseline", "financial", "government", "health", "strict"])
def test_preset_is_valid_described_and_declares_no_endpoints(name):
    raw = preset_dict(name)
    assert "destinations" not in raw and raw["description"] and raw["rules"]
    policy = ResidencyPolicy.from_preset(name)
    assert policy.destinations == () and policy.description == raw["description"]
    assert policy.name == f"preset-{name}" and policy.home == "SA"
    assert policy.trust_sa_tld is False and policy.default_action == "redact"
    # No preset ever forwards detected data in the clear.
    assert all(rule.action != "allow" for rule in policy.rules)
    assert policy.response_action != "allow"


# Every row: (preset, text, destination, is_reply, expected action).
CASES = [
    # baseline: redact everywhere, health and Secret stay home, undeclared = outside
    ("baseline", NID, HOME, False, "redact"),
    ("baseline", NID, CLOUD_NO_BASIS, False, "redact"),
    ("baseline", NID, UNDECLARED, False, "redact"),
    ("baseline", MRN, CLOUD_WITH_BASIS, False, "block"),
    ("baseline", MRN, HOME, False, "redact"),
    ("baseline", "no data", UNDECLARED, False, "allow"),
    # strict: nothing personal outside, undeclared refused, destination required
    ("strict", NID, HOME, False, "redact"),
    ("strict", NID, CLOUD_WITH_BASIS, False, "block"),
    ("strict", "no data", CLOUD_WITH_BASIS, False, "allow"),
    ("strict", "no data", UNDECLARED, False, "block"),
    ("strict", NID, None, False, "block"),
    ("strict", "no data", None, False, "allow"),
    # government: identifiers and Confidential+ stay home, undeclared refused
    ("government", NID, HOME, False, "redact"),
    ("government", NID, CLOUD_WITH_BASIS, False, "block"),
    ("government", "050 123 4567", CLOUD_WITH_BASIS, False, "block"),
    ("government", "no data", CLOUD_WITH_BASIS, False, "allow"),
    ("government", "no data", UNDECLARED, False, "block"),
    ("government", NID, None, False, "block"),
    # health: health data never leaves or returns from outside; basis needed
    ("health", MRN, HOME, False, "redact"),
    ("health", MRN, CLOUD_WITH_BASIS, False, "block"),
    ("health", MRN, CLOUD_WITH_BASIS, True, "block"),
    ("health", MRN, HOME, True, "redact"),
    ("health", NID, CLOUD_WITH_BASIS, False, "redact"),
    ("health", NID, CLOUD_NO_BASIS, False, "block"),
    ("health", NID, CLOUD_WITH_BASIS, True, "redact"),
    ("health", MRN, None, False, "block"),
    ("health", "no data", UNDECLARED, False, "block"),
    # financial: cards never leave or come back; financial/ID data needs a basis
    ("financial", CARD, HOME, False, "redact"),
    ("financial", CARD, CLOUD_WITH_BASIS, False, "block"),
    ("financial", CARD, HOME, True, "block"),
    ("financial", IBAN, CLOUD_WITH_BASIS, False, "redact"),
    ("financial", IBAN, CLOUD_NO_BASIS, False, "block"),
    ("financial", NID, CLOUD_NO_BASIS, False, "block"),
    ("financial", MRN, CLOUD_WITH_BASIS, False, "block"),
    ("financial", "no data", UNDECLARED, False, "block"),
]


@pytest.mark.parametrize("preset, text, destination, reply, expected", CASES)
def test_preset_behaviour(preset, text, destination, reply, expected):
    assert action(preset, text, destination, reply) == expected


def test_overrides_and_bad_names():
    relaxed = ResidencyPolicy.from_preset("health", destinations=DESTINATIONS,
                                          unknown_destination="outside")
    assert relaxed.unknown_destination == "outside"
    assert relaxed.policy_id != ResidencyPolicy.from_preset("health", destinations=DESTINATIONS).policy_id
    with pytest.raises(PolicyError, match="unknown preset"):
        ResidencyPolicy.from_preset("aviation")
    with pytest.raises(PolicyError, match="unknown preset"):
        preset_dict("../policy")


# --- fingerprints must not drift between releases ---------------------------
def test_policy_id_is_stable_across_releases():
    # Pinned from 0.12.0. If this changes, audit records written by older
    # versions stop matching the policy that produced them.
    pinned = ResidencyPolicy.from_dict({
        "name": "pin", "version": "1", "home": "SA",
        "destinations": [
            {"name": "home", "hosts": ["llm.example.sa"], "jurisdiction": "SA"},
            {"name": "cloud", "hosts": ["*.example.com"], "jurisdiction": "SE", "transfer_basis": "TA-1"},
        ],
        "rules": [
            {"name": "r1", "when": {"location": "outside", "categories": ["sensitive_health"]}, "action": "block"},
            {"name": "r2", "when": {"direction": "response", "min_classification": "secret"}, "action": "block"},
        ],
    })
    assert pinned.policy_id == "5835fe41ca948cd3"


def test_description_is_optional_and_part_of_the_identity_only_when_present():
    base = {"rules": [], "destinations": []}
    plain = ResidencyPolicy.from_dict(base)
    described = ResidencyPolicy.from_dict({**base, "description": "hello"})
    assert "description" not in plain.to_dict() and described.to_dict()["description"] == "hello"
    assert plain.policy_id != described.policy_id
    with pytest.raises(PolicyError, match="description"):
        ResidencyPolicy.from_dict({**base, "description": 5})


# --- CLI --------------------------------------------------------------------
def test_cli_lists_and_shows_presets(capsys):
    assert main(["policy", "--list-presets"]) == 0
    listed = capsys.readouterr().out
    assert all(name in listed for name in preset_names())
    assert main(["policy", "--preset", "health"]) == 0
    assert "health-data-stays-home" in capsys.readouterr().out


def test_cli_init_writes_a_loadable_starter(tmp_path, capsys):
    assert main(["policy", "--preset", "financial", "--init"]) == 0
    starter = capsys.readouterr().out
    path = tmp_path / "policy.json"
    path.write_text(starter, encoding="utf-8")
    data = json.loads(starter)
    assert "REPLACE" in starter and len(data["destinations"]) == 2
    assert ResidencyPolicy.from_file(path).rules[0].name == "card-numbers-stay-home"


def test_cli_needs_exactly_one_source(tmp_path, capsys):
    assert main(["policy"]) == 2
    path = tmp_path / "p.json"
    path.write_text("{}", encoding="utf-8")
    assert main(["policy", str(path), "--preset", "health"]) == 2
    assert main(["policy", "--preset", "aviation"]) == 2
    assert "unknown preset" in capsys.readouterr().err
