"""Protecting what the model sends back, not only what is sent to it."""
from __future__ import annotations

import json
import types

import pytest

from tabayyan import AuditLog, Category, Guard, RedactionMode, register_adapter
from tabayyan.policy import PolicyError, ResidencyPolicy
from tabayyan.report import render_markdown, summarize

NID = "1010864542"      # checksum-valid synthetic National ID (request side)
NID2 = "1158813996"     # a different valid one (appears only in replies)
CLOUD = "https://contoso.openai.azure.com"
HOME = "https://llm.example.sa"


def openai_client(reply, as_dict=False):
    """Fake OpenAI-shaped client that returns `reply` and records the request."""
    seen = {}

    def create(**kw):
        seen.update(kw)
        text = reply(kw) if callable(reply) else reply
        if as_dict:
            return {"choices": [{"message": {"role": "assistant", "content": text}}]}
        msg = types.SimpleNamespace(content=text)
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])

    client = types.SimpleNamespace(
        chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    client.seen = seen
    return client


def anthropic_client(blocks):
    def create(**kw):
        return types.SimpleNamespace(content=blocks)
    return types.SimpleNamespace(messages=types.SimpleNamespace(create=create))


def content(resp):
    return resp.choices[0].message.content


def ask(wrapped, text="hello"):
    return wrapped.create(model="m", messages=[{"role": "user", "content": text}])


def policy(**extra) -> ResidencyPolicy:
    data = {
        "destinations": [
            {"name": "home", "hosts": ["llm.example.sa"], "jurisdiction": "SA"},
            {"name": "cloud", "hosts": ["contoso.openai.azure.com"], "jurisdiction": "SE"},
        ],
        "rules": [],
    }
    data.update(extra)
    return ResidencyPolicy.from_dict(data)


# --- Guard.protect_response -------------------------------------------------
def test_response_is_redacted_and_audited_as_a_response():
    log = AuditLog()
    pr = Guard(audit=log).protect_response(f"the patient's ID is {NID2}", destination=CLOUD)
    assert pr.text == "the patient's ID is [SAUDI_NATIONAL_ID]"
    assert pr.audit.direction == "response" and pr.audit.action == "redact"
    assert pr.audit.personal_data_present is True
    assert log.records[0].direction == "response"


def test_a_response_is_never_a_cross_border_transfer():
    assert Guard().protect(f"ID {NID}", destination=CLOUD).audit.cross_border_transfer is True
    reply = Guard(block_cross_border=True).protect_response(f"ID {NID2}", destination=CLOUD)
    assert reply.audit.cross_border_transfer is False and reply.blocked is False


def test_block_categories_apply_to_responses():
    g = Guard(block_categories=[Category.SENSITIVE_HEALTH])
    pr = g.protect_response("MRN: A1234", destination=CLOUD)
    assert pr.blocked and "A1234" not in pr.text


def test_request_audit_direction_is_request():
    assert Guard().protect(f"ID {NID}").audit.direction == "request"


def test_tokenize_mode_masks_new_findings_in_a_response():
    pr = Guard(mode=RedactionMode.TOKENIZE).protect_response(f"ID {NID2}")
    assert pr.text == "ID [SAUDI_NATIONAL_ID]" and pr.vault == {}


# --- Guard.wrap(guard_response=True) ---------------------------------------
def test_wrap_redacts_pii_the_model_returns():
    client = openai_client(f"Found the record. National ID {NID2}, mobile 050 123 4567.")
    resp = ask(Guard().wrap(client, destination=CLOUD, guard_response=True))
    assert content(resp) == "Found the record. National ID [SAUDI_NATIONAL_ID], mobile [SAUDI_MOBILE]."


def test_wrap_leaves_replies_alone_by_default():
    client = openai_client(f"National ID {NID2}")
    assert NID2 in content(ask(Guard().wrap(client, destination=CLOUD)))


def test_wrap_handles_dict_shaped_responses():
    client = openai_client(f"ID {NID2}", as_dict=True)
    resp = ask(Guard().wrap(client, provider="openai", destination=CLOUD, guard_response=True))
    assert resp["choices"][0]["message"]["content"] == "ID [SAUDI_NATIONAL_ID]"


def test_wrap_guards_anthropic_text_blocks():
    blocks = [types.SimpleNamespace(type="text", text=f"ID {NID2}"),
              types.SimpleNamespace(type="tool_use", input={"q": "x"}),
              {"type": "text", "text": "mobile +966 50 123 4567"}]
    resp = Guard().wrap(anthropic_client(blocks), guard_response=True).create(
        model="m", messages=[{"role": "user", "content": "hi"}])
    assert resp.content[0].text == "ID [SAUDI_NATIONAL_ID]"
    assert resp.content[2]["text"] == "mobile [SAUDI_MOBILE]"


def test_tokenize_roundtrip_restores_own_values_and_masks_new_ones():
    # The model echoes the caller's token and also volunteers a different ID.
    def reply(kw):
        sent = kw["messages"][-1]["content"]
        return f"{sent} | other record: {NID2}"

    client = openai_client(reply)
    g = Guard(mode=RedactionMode.TOKENIZE)
    wrapped = g.wrap(client, destination=CLOUD, restore_response=True, guard_response=True)
    resp = ask(wrapped, f"look up {NID}")
    assert NID not in client.seen["messages"][-1]["content"]          # request was tokenized
    assert content(resp) == f"look up {NID} | other record: [SAUDI_NATIONAL_ID]"


def test_streaming_with_guard_response_is_refused_before_the_call():
    client = openai_client("should never be produced")
    wrapped = Guard().wrap(client, destination=CLOUD, guard_response=True)
    with pytest.raises(ValueError, match="stream"):
        wrapped.create(model="m", messages=[{"role": "user", "content": "hi"}], stream=True)
    assert client.seen == {}


def test_adapter_without_transform_response_is_rejected_up_front():
    class Minimal:
        name = "minimal-test-adapter"
        def matches(self, client): return False
        def redact_request(self, guard, kwargs, destination): return [], {}, False
        def invoke(self, client, kwargs): return None
        def restore_response(self, resp, vault): return None

    register_adapter(Minimal())
    with pytest.raises(TypeError, match="transform_response"):
        Guard().wrap(object(), provider="minimal-test-adapter", guard_response=True)
    Guard().wrap(object(), provider="minimal-test-adapter")   # fine without it


def test_read_only_response_is_an_error_not_a_silent_pass():
    class Frozen:
        __slots__ = ()
        content = f"ID {NID2}"

    def create(**kw):
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=Frozen())])

    client = types.SimpleNamespace(
        chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    with pytest.raises(TypeError, match="read-only"):
        ask(Guard().wrap(client, destination=CLOUD, guard_response=True))


def test_reply_without_text_passes_through():
    client = openai_client(None)
    assert content(ask(Guard().wrap(client, destination=CLOUD, guard_response=True))) is None


# --- policy: direction ------------------------------------------------------
def test_request_rules_do_not_apply_to_responses_unless_they_say_so():
    p = policy(rules=[{"name": "health-out", "action": "block",
                       "when": {"location": "outside", "categories": ["sensitive_health"]}}])
    g = Guard(policy=p)
    assert g.protect("MRN: A1234", destination=CLOUD).blocked is True
    reply = g.protect_response("MRN: A1234", destination=CLOUD)
    assert reply.blocked is False and reply.audit.action == "redact"
    assert reply.audit.policy_rule is None


def test_response_rule_blocks_and_wrap_names_it():
    p = policy(rules=[{"name": "no-health-in-replies", "action": "block",
                       "when": {"direction": "response", "categories": ["sensitive_health"]}}])
    g = Guard(policy=p)
    assert g.protect("MRN: A1234", destination=CLOUD).blocked is False     # request: not this rule
    wrapped = g.wrap(openai_client("Patient MRN: A1234"), destination=CLOUD, guard_response=True)
    with pytest.raises(PermissionError, match="no-health-in-replies"):
        ask(wrapped)


def test_rule_can_cover_both_directions():
    p = policy(rules=[{"name": "both", "action": "block",
                       "when": {"direction": ["request", "response"], "entities": ["saudi_iban"]}}])
    g = Guard(policy=p)
    iban = "SA0380000000608010167519"
    assert g.protect(iban, destination=CLOUD).blocked and g.protect_response(iban, destination=CLOUD).blocked


def test_response_action_allow_keeps_in_kingdom_replies_clear():
    p = policy(response_action="allow")
    pr = Guard(policy=p).protect_response(f"ID {NID2}", destination=HOME)
    assert pr.text == f"ID {NID2}" and pr.audit.action == "allow" and pr.audit.direction == "response"


def test_response_action_block():
    pr = Guard(policy=policy(response_action="block")).protect_response("anything", destination=CLOUD)
    assert pr.blocked is True


def test_unknown_destination_block_is_a_request_decision():
    g = Guard(policy=policy(unknown_destination="block"))
    assert g.protect("hi", destination="https://x.io").blocked is True
    reply = g.protect_response(f"ID {NID2}", destination="https://x.io")
    assert reply.blocked is False and NID2 not in reply.text


@pytest.mark.parametrize("mutation, fragment", [
    ({"response_action": "drop"}, "response_action"),
    ({"rules": [{"name": "r", "action": "block", "when": {"direction": "reply"}}]}, "unknown value"),
])
def test_invalid_direction_settings_are_rejected(mutation, fragment):
    with pytest.raises(PolicyError, match=fragment):
        policy(**mutation)


def test_evaluate_rejects_an_unknown_direction():
    with pytest.raises(ValueError):
        policy().evaluate(CLOUD, direction="sideways")


def test_policy_roundtrip_keeps_direction_and_response_action():
    p = policy(response_action="block",
               rules=[{"name": "r", "action": "allow", "when": {"direction": "response"}}])
    again = ResidencyPolicy.from_dict(p.to_dict())
    assert again.policy_id == p.policy_id and again.response_action == "block"


# --- report -----------------------------------------------------------------
def test_report_counts_replies():
    log = AuditLog()
    g = Guard(audit=log)
    g.protect(f"ID {NID}", destination=CLOUD)
    g.protect_response(f"ID {NID2}", destination=CLOUD)
    g.protect_response("all clear", destination=CLOUD)
    s = summarize(log.records)
    assert s["response_records"] == 2 and s["response_personal_data_records"] == 1
    assert s["cross_border_records"] == 1          # the request only
    md = render_markdown(s)
    assert "Model replies checked" in md and NID2 not in md


def test_report_reads_records_without_a_direction_field():
    old = json.loads(Guard().protect(f"ID {NID}", destination=CLOUD).audit.to_json())
    del old["direction"]
    assert summarize([old])["response_records"] == 0
