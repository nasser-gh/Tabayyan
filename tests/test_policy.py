"""Residency policy engine: resolution, rule evaluation, validation, Guard wiring."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tabayyan import AuditLog, Category, Guard, RedactionMode
from tabayyan.policy import (
    UNKNOWN_DESTINATION_RULE, PolicyError, ResidencyPolicy,
)

NID = "1010864542"            # checksum-valid synthetic National ID
IN_KINGDOM = "https://llm.example.sa/v1/chat"
CLOUD = "https://contoso.openai.azure.com/openai/deployments/x"
SANDBOX = "https://eu.sandbox.example.com"
UNDECLARED = "https://api.unknown-vendor.io"

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "residency-policy.json"


def base(**overrides) -> dict:
    data = {
        "home": "SA",
        "destinations": [
            {"name": "home-llm", "hosts": ["llm.example.sa"], "jurisdiction": "SA"},
            {"name": "cloud", "hosts": ["contoso.openai.azure.com"], "jurisdiction": "SE",
             "transfer_basis": "TA-1"},
            {"name": "sandbox", "hosts": ["*.sandbox.example.com"], "jurisdiction": "US"},
        ],
        "rules": [],
    }
    data.update(overrides)
    return data


def policy(**overrides) -> ResidencyPolicy:
    return ResidencyPolicy.from_dict(base(**overrides))


# --- resolution ------------------------------------------------------------
def test_declared_home_destination_is_inside():
    res = policy().resolve(IN_KINGDOM)
    assert (res.location, res.jurisdiction, res.known) == ("inside", "SA", True)
    assert res.destination.name == "home-llm"


def test_declared_foreign_destination_is_outside():
    res = policy().resolve(CLOUD)
    assert (res.location, res.jurisdiction, res.known) == ("outside", "SE", True)


def test_wildcard_matches_subdomains_only():
    p = policy()
    assert p.resolve("a.b.sandbox.example.com").destination.name == "sandbox"
    assert p.resolve("sandbox.example.com").known is False
    assert p.resolve("evilsandbox.example.com").known is False


def test_undeclared_host_fails_closed_to_outside():
    res = policy().resolve(UNDECLARED)
    assert (res.location, res.known, res.jurisdiction) == ("outside", False, None)


def test_sa_tld_is_not_trusted_unless_asked():
    assert policy().resolve("https://other.com.sa").location == "outside"
    trusted = policy(trust_sa_tld=True).resolve("https://other.com.sa")
    assert (trusted.location, trusted.known, trusted.jurisdiction) == ("inside", True, "SA")


def test_declared_sa_host_abroad_overrides_the_tld():
    # A .sa domain hosted abroad: the declaration wins even with trust_sa_tld.
    p = policy(trust_sa_tld=True, destinations=[
        {"name": "sa-domain-abroad", "hosts": ["app.vendor.sa"], "jurisdiction": "IE"},
    ])
    assert p.resolve("https://app.vendor.sa").location == "outside"


def test_missing_destination_is_unspecified():
    assert policy().resolve(None).location == "unspecified"


def test_most_specific_pattern_wins():
    p = policy(destinations=[
        {"name": "wide", "hosts": ["*.example.com"], "jurisdiction": "US"},
        {"name": "narrow", "hosts": ["*.ksa.example.com"], "jurisdiction": "SA"},
        {"name": "exact", "hosts": ["api.ksa.example.com"], "jurisdiction": "SA"},
    ])
    assert p.resolve("x.example.com").destination.name == "wide"
    assert p.resolve("x.ksa.example.com").destination.name == "narrow"
    assert p.resolve("api.ksa.example.com").destination.name == "exact"


def test_host_matching_ignores_case_scheme_port_and_path():
    assert policy().resolve("HTTPS://LLM.Example.SA:8443/v1?x=1").destination.name == "home-llm"
    assert policy().resolve("llm.example.sa").destination.name == "home-llm"


def test_trailing_dot_and_local_hosts():
    p = policy(destinations=[
        {"name": "home-llm", "hosts": ["llm.example.sa"], "jurisdiction": "SA"},
        {"name": "local", "hosts": ["localhost", "127.0.0.1"], "jurisdiction": "SA"},
    ])
    assert p.resolve("https://llm.example.sa./v1").destination.name == "home-llm"
    assert p.resolve("http://localhost:11434/api").location == "inside"
    assert p.resolve("http://127.0.0.1:8000").location == "inside"
    assert policy().resolve("http://localhost:11434").location == "outside"   # not declared


@given(st.text(max_size=60))
@settings(max_examples=300, deadline=None)
def test_arbitrary_destinations_never_resolve_inside_unless_declared(destination):
    # Whatever string arrives as a destination, the engine must not crash and
    # must never call an undeclared host "inside".
    res = policy().resolve(destination)
    assert res.location in {"inside", "outside", "unspecified"}
    if res.location == "inside":
        assert res.host == "llm.example.sa"
    decision = policy(unknown_destination="block").evaluate(destination)
    assert decision.action in {"allow", "redact", "block"}


# --- rule evaluation -------------------------------------------------------
def guard_for(rules, **overrides) -> Guard:
    return Guard(policy=policy(rules=rules, **overrides))


def test_default_action_redacts_and_names_no_rule():
    pr = guard_for([]).protect(f"ID {NID}", destination=CLOUD)
    assert pr.audit.action == "redact" and pr.audit.policy_rule is None
    assert NID not in pr.text


def test_first_matching_rule_wins():
    rules = [
        {"name": "first", "when": {"location": "outside"}, "action": "block"},
        {"name": "second", "when": {"location": "outside"}, "action": "allow"},
    ]
    pr = guard_for(rules).protect(f"ID {NID}", destination=CLOUD)
    assert pr.blocked and pr.audit.policy_rule == "first"


def test_health_rule_blocks_only_outside():
    rules = [{"name": "health-home", "action": "block",
              "when": {"location": "outside", "categories": ["sensitive_health"]}}]
    g = guard_for(rules)
    assert g.protect("MRN: A1234", destination=CLOUD).blocked is True
    assert g.protect("MRN: A1234", destination=IN_KINGDOM).blocked is False
    assert g.protect(f"ID {NID}", destination=CLOUD).blocked is False


def test_min_classification_rule():
    rules = [{"name": "secret-home", "action": "block",
              "when": {"location": "outside", "min_classification": "secret"}}]
    g = guard_for(rules)
    assert g.protect("MRN: A1234", destination=CLOUD).blocked is True      # health = secret
    assert g.protect(f"ID {NID}", destination=CLOUD).blocked is False       # confidential
    assert g.protect("nothing here", destination=CLOUD).blocked is False    # unclassified


def test_transfer_basis_rule():
    rules = [{"name": "need-basis", "action": "block",
              "when": {"location": "outside", "personal_data": True, "has_transfer_basis": False}}]
    g = guard_for(rules)
    assert g.protect(f"ID {NID}", destination=SANDBOX).blocked is True      # no basis declared
    assert g.protect(f"ID {NID}", destination=CLOUD).blocked is False       # basis declared
    assert g.protect("no personal data", destination=SANDBOX).blocked is False


def test_rule_can_target_entities_jurisdictions_and_destinations():
    by_entity = guard_for([{"name": "r", "action": "block", "when": {"entities": ["saudi_iban"]}}])
    assert by_entity.protect("SA0380000000608010167519", destination=CLOUD).blocked is True
    assert by_entity.protect(f"ID {NID}", destination=CLOUD).blocked is False

    by_country = guard_for([{"name": "r", "action": "block", "when": {"jurisdictions": ["US"]}}])
    assert by_country.protect("hi", destination=SANDBOX).blocked is True
    assert by_country.protect("hi", destination=CLOUD).blocked is False

    by_name = guard_for([{"name": "r", "action": "block", "when": {"destinations": ["cloud"]}}])
    assert by_name.protect("hi", destination=CLOUD).blocked is True
    assert by_name.protect("hi", destination=SANDBOX).blocked is False


def test_allow_forwards_clear_text_only_where_the_policy_says_so():
    rules = [{"name": "home-clear", "when": {"location": "inside"}, "action": "allow"}]
    g = guard_for(rules)
    home = g.protect(f"ID {NID}", destination=IN_KINGDOM)
    assert home.text == f"ID {NID}" and home.audit.action == "allow"
    assert home.audit.redacted is False and home.audit.personal_data_present is True
    assert home.audit.cross_border_transfer is False
    away = g.protect(f"ID {NID}", destination=CLOUD)
    assert NID not in away.text and away.audit.action == "redact"


def test_allow_outside_is_recorded_as_an_unredacted_cross_border_transfer():
    g = guard_for([{"name": "risky", "when": {"destinations": ["cloud"]}, "action": "allow"}])
    pr = g.protect(f"ID {NID}", destination=CLOUD)
    assert pr.text == f"ID {NID}"
    assert pr.audit.cross_border_transfer is True and pr.audit.action == "allow"


def test_unknown_destination_block():
    g = guard_for([], unknown_destination="block")
    pr = g.protect("no data at all", destination=UNDECLARED)
    assert pr.blocked and pr.audit.policy_rule == UNKNOWN_DESTINATION_RULE
    assert pr.audit.known_destination is False
    assert g.protect("no data", destination=CLOUD).blocked is False


def test_unknown_destination_defaults_to_outside_and_is_flagged():
    pr = guard_for([]).protect(f"ID {NID}", destination=UNDECLARED)
    assert pr.audit.cross_border_transfer is True and pr.audit.known_destination is False
    assert pr.audit.in_kingdom is False


def test_rule_can_target_undeclared_destinations():
    rules = [{"name": "undeclared-pii", "action": "block",
              "when": {"known_destination": False, "personal_data": True}}]
    g = guard_for(rules)
    assert g.protect(f"ID {NID}", destination=UNDECLARED).blocked is True
    assert g.protect("no data", destination=UNDECLARED).blocked is False


def test_unspecified_destination_uses_default_and_is_not_cross_border():
    pr = guard_for([{"name": "r", "when": {"location": "outside"}, "action": "block"}]).protect(f"ID {NID}")
    assert pr.blocked is False and pr.audit.cross_border_transfer is False
    assert pr.audit.in_kingdom is None and pr.audit.known_destination is None


def test_blocked_text_never_carries_the_raw_value():
    g = guard_for([{"name": "r", "when": {"location": "outside"}, "action": "block"}])
    pr = g.protect(f"ID {NID}", destination=CLOUD)
    assert pr.blocked and NID not in pr.text


# --- Guard interplay -------------------------------------------------------
def test_legacy_block_flags_still_apply_on_top_of_an_allow_rule():
    allow_all = [{"name": "allow-all", "when": {}, "action": "allow"}]
    by_category = Guard(policy=policy(rules=allow_all),
                        block_categories=[Category.NATIONAL_IDENTIFIER])
    assert by_category.protect(f"ID {NID}", destination=IN_KINGDOM).blocked is True
    by_border = Guard(policy=policy(rules=allow_all), block_cross_border=True)
    assert by_border.protect(f"ID {NID}", destination=CLOUD).blocked is True
    assert by_border.protect(f"ID {NID}", destination=IN_KINGDOM).blocked is False


def test_policy_replaces_the_sa_heuristic_and_allowlist():
    g = Guard(policy=policy(), in_kingdom_hosts=["api.unknown-vendor.io"])
    assert g.protect(f"ID {NID}", destination=UNDECLARED).audit.in_kingdom is False
    assert g.protect(f"ID {NID}", destination="https://other.com.sa").audit.in_kingdom is False


def test_without_a_policy_behaviour_and_audit_are_unchanged():
    pr = Guard().protect(f"ID {NID}", destination="https://x.example.sa")
    assert pr.audit.in_kingdom is True and pr.audit.action == "redact"
    assert pr.audit.policy_id is None and pr.audit.policy_rule is None
    assert pr.audit.known_destination is None


def test_audit_record_carries_the_decision(tmp_path):
    path = tmp_path / "audit.jsonl"
    p = policy(rules=[{"name": "r1", "when": {"location": "outside"}, "action": "redact"}])
    Guard(policy=p, audit=AuditLog(path=str(path))).protect(f"ID {NID}", destination=CLOUD)
    rec = json.loads(path.read_text(encoding="utf-8"))
    assert rec["policy_id"] == p.policy_id and rec["policy_rule"] == "r1"
    assert rec["destination_name"] == "cloud" and rec["destination_jurisdiction"] == "SE"
    assert rec["transfer_basis"] == "TA-1" and rec["known_destination"] is True
    assert NID not in path.read_text(encoding="utf-8")


def test_protect_messages_blocks_when_any_part_is_blocked():
    g = guard_for([{"name": "health", "action": "block",
                    "when": {"location": "outside", "categories": ["sensitive_health"]}}])
    msgs = [{"role": "user", "content": "hello"},
            {"role": "user", "content": "MRN: A1234"}]
    *_, blocked = g.protect_messages(msgs, destination=CLOUD)
    assert blocked is True


def test_wrap_error_names_the_rule():
    class Client:
        class chat:
            class completions:
                @staticmethod
                def create(**kw):
                    raise AssertionError("must not be called")

    g = guard_for([{"name": "health-stays-home", "action": "block",
                    "when": {"location": "outside", "categories": ["sensitive_health"]}}])
    wrapped = g.wrap(Client(), provider="openai", destination=CLOUD)
    with pytest.raises(PermissionError, match="health-stays-home"):
        wrapped.create(model="m", messages=[{"role": "user", "content": "MRN: A1234"}])


def test_tokenize_mode_still_restores_under_a_policy():
    g = Guard(policy=policy(), mode=RedactionMode.TOKENIZE)
    pr = g.protect(f"ID {NID}", destination=CLOUD)
    assert NID not in pr.text and NID in pr.vault.values()


@pytest.mark.parametrize("guard", [Guard(), Guard(policy=policy())])
def test_malformed_destination_fails_closed_without_crashing(guard):
    pr = guard.protect(f"ID {NID}", destination="http://[not-an-address")
    assert NID not in pr.text
    assert pr.audit.in_kingdom is False and pr.audit.cross_border_transfer is True


# --- identity --------------------------------------------------------------
def test_policy_id_is_stable_and_changes_with_content():
    a, b = policy(), policy()
    assert a.policy_id == b.policy_id and len(a.policy_id) == 16
    assert policy(default_action="block").policy_id != a.policy_id
    assert ResidencyPolicy.from_dict(a.to_dict()).policy_id == a.policy_id


def test_example_policy_loads_and_behaves_as_documented():
    p = ResidencyPolicy.from_file(EXAMPLE)
    g = Guard(policy=p)
    assert g.protect(f"ID {NID}", destination=IN_KINGDOM).audit.action == "allow"
    assert g.protect(f"ID {NID}", destination=CLOUD).audit.action == "redact"
    assert g.protect("MRN: A1234", destination=CLOUD).audit.policy_rule == "health-stays-in-kingdom"
    sandbox = g.protect(f"ID {NID}", destination=SANDBOX)
    assert sandbox.audit.policy_rule == "no-personal-data-without-transfer-basis"
    assert g.protect("hi", destination=UNDECLARED).audit.policy_rule == UNKNOWN_DESTINATION_RULE


# --- validation: a wrong policy must fail loudly ---------------------------
@pytest.mark.parametrize("mutation, fragment", [
    ({"defualt_action": "block"}, "unknown key"),
    ({"default_action": "deny"}, "default_action"),
    ({"unknown_destination": "allow"}, "unknown_destination"),
    ({"home": "Saudi"}, "home"),
    ({"trust_sa_tld": "yes"}, "trust_sa_tld"),
    ({"destinations": "llm.example.sa"}, "must be a list"),
    ({"destinations": [{"name": "a", "hosts": ["https://x.sa/v1"], "jurisdiction": "SA"}]}, "host pattern"),
    ({"destinations": [{"name": "a", "hosts": ["*"], "jurisdiction": "SA"}]}, "host pattern"),
    ({"destinations": [{"name": "a", "hosts": ["x.sa"], "jurisdiction": "sa"}]}, "jurisdiction"),
    ({"destinations": [{"name": "a", "hosts": [], "jurisdiction": "SA"}]}, "at least one host"),
    ({"destinations": [{"hosts": ["x.sa"], "jurisdiction": "SA"}]}, "name is required"),
    ({"destinations": [{"name": "a", "hosts": ["x.sa"], "jurisdiction": "SA", "region": "ruh"}]}, "unknown key"),
    ({"destinations": [{"name": "a", "hosts": ["x.sa"], "jurisdiction": "SA"},
                       {"name": "a", "hosts": ["y.sa"], "jurisdiction": "SA"}]}, "duplicate destination"),
    ({"destinations": [{"name": "a", "hosts": ["x.sa"], "jurisdiction": "SA"},
                       {"name": "b", "hosts": ["X.SA"], "jurisdiction": "US"}]}, "declared by both"),
    ({"rules": [{"name": "r", "action": "deny"}]}, "action"),
    ({"rules": [{"action": "block"}]}, "name is required"),
    ({"rules": [{"name": "r", "action": "block", "when": {"locaton": "outside"}}]}, "unknown key"),
    ({"rules": [{"name": "r", "action": "block", "when": {"location": "abroad"}}]}, "unknown value"),
    ({"rules": [{"name": "r", "action": "block", "when": {"categories": ["health"]}}]}, "unknown value"),
    ({"rules": [{"name": "r", "action": "block", "when": {"min_classification": "high"}}]}, "min_classification"),
    ({"rules": [{"name": "r", "action": "block", "when": {"personal_data": "true"}}]}, "personal_data"),
    ({"rules": [{"name": "r", "action": "block", "when": {"destinations": ["nope"]}}]}, "undeclared destination"),
    ({"rules": [{"name": "r", "action": "block", "when": {"jurisdictions": ["USA"]}}]}, "country code"),
    ({"rules": [{"name": "r", "action": "block"}, {"name": "r", "action": "allow"}]}, "duplicate rule"),
    ({"rules": [{"name": "builtin:x", "action": "block"}]}, "reserved"),
])
def test_invalid_policies_are_rejected(mutation, fragment):
    with pytest.raises(PolicyError, match=fragment):
        ResidencyPolicy.from_dict(base(**mutation))


def test_invalid_json_file_is_a_policy_error(tmp_path):
    bad = tmp_path / "p.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(PolicyError, match="not valid JSON"):
        ResidencyPolicy.from_file(bad)
