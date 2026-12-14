"""Credential detection: recognisable formats, labelled assignments, and the
ordinary text that must not be flagged."""
from __future__ import annotations

import pytest

from tabayyan import Category, Guard, scan, scan_and_redact
from tabayyan.ndmo import Classification, classify

# Fabricated values with the right shape. None is a real credential.
AWS = "AKIA" + "IOSFODNN7EXAMPLE"
GITHUB = "ghp_" + "aB3dE6gH9jK2mN5pQ8sT1vW4yZ7cF0hL3nR6"
GITHUB_PAT = "github_pat_" + "11ABCDEFG0aBcDeFgHiJkL_" + "mNoPqRsTuVwXyZ0123456789abcdefghijklmnopqrstuvwxyzABCDE"
GITLAB = "glpat-" + "x7Kp2mQ9vL4nR8sT1wYz"
SLACK = "xoxb-" + "2048576-4096152-aBcDeFgHiJkLmNoPqRsTuVwX"
GOOGLE = "AIza" + "SyD3x4mpl3K3yF0rT3st1ngPurp0s3s0-_A"
STRIPE = "sk_live_" + "51H8exampleKEYfortesting0000"
OPENAI = "sk-proj-" + "abcdEFGH1234567890abcdEFGH1234567890"
ANTHROPIC = "sk-ant-api03-" + "aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789"
JWT = ("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
       "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IlRlc3QifQ."
       "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c")
PEM = ("-----BEGIN RSA PRIVATE KEY-----\n"
       "MIIEowIBAAKCAQEAfakefakefakefakefakefakefakefakefakefakefakefake\n"
       "fakefakefakefakefakefakefakefakefakefakefakefakefakefakefakefake\n"
       "-----END RSA PRIVATE KEY-----")


def found(text):
    return [(m.entity_type.value, m.label, m.value) for m in scan(text)]


def labels(text):
    return [m.label for m in scan(text) if m.entity_type.value == "credential"]


# --- recognisable formats ---------------------------------------------------
@pytest.mark.parametrize("label, value", [
    ("aws_access_key_id", AWS), ("github_token", GITHUB), ("github_token", GITHUB_PAT),
    ("gitlab_token", GITLAB), ("slack_token", SLACK), ("google_api_key", GOOGLE),
    ("stripe_key", STRIPE), ("api_key", OPENAI), ("api_key", ANTHROPIC), ("jwt", JWT),
])
def test_known_token_formats(label, value):
    assert found(f"here it is: {value} thanks") == [("credential", label, value)]
    assert found(f'KEY="{value}"') == [("credential", label, value)]
    assert found(f"المفتاح {value}") == [("credential", label, value)]


def test_private_key_block_is_one_span():
    text = f"my key\n{PEM}\nplease debug"
    assert found(text) == [("credential", "private_key", PEM)]
    assert scan_and_redact(text, "mask").text == "my key\n[PRIVATE_KEY]\nplease debug"


def test_private_key_header_alone_is_still_flagged():
    assert labels("-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXk") == ["private_key"]
    assert labels("-----BEGIN PUBLIC KEY-----\nMIIB") == []
    assert labels("-----BEGIN CERTIFICATE-----\nMIIB") == []


def test_bearer_token_keeps_the_header_and_takes_the_token():
    text = "Authorization: Bearer abcDEF123456ghiJKL789012"
    assert found(text) == [("credential", "bearer_token", "abcDEF123456ghiJKL789012")]
    assert scan_and_redact(text, "mask").text == "Authorization: Bearer [BEARER_TOKEN]"


def test_password_in_a_url_takes_only_the_password():
    text = "DATABASE_URL=postgres://app_user:S3cr3t!pw@db.example.sa:5432/prod"
    assert scan_and_redact(text, "mask").text == \
        "DATABASE_URL=postgres://app_user:[URL_PASSWORD]@db.example.sa:5432/prod"
    assert labels("see https://docs.example.com:8443/guide and http://10.0.0.1:8080/x") == []


def test_url_credentials_are_not_read_as_an_email():
    assert [k for k, _, _ in found("redis://default:p4ss@cache.example.com:6379")] == ["credential"]
    # An ordinary email, and one inside a URL path or query, are still emails.
    assert [k for k, _, _ in found("mail sara@example.com now")] == ["email"]
    assert [k for k, _, _ in found("https://example.com/u?to=sara@example.com")] == ["email"]
    assert [k for k, _, _ in found("mailto:sara@example.com")] == ["email"]


# --- labelled assignments ---------------------------------------------------
@pytest.mark.parametrize("text, value", [
    ("password: hunter2", "hunter2"),
    ("PASSWORD=P@ssw0rd!", "P@ssw0rd!"),
    ('"db_password": "Tr0ub4dor&3"', "Tr0ub4dor&3"),
    ("api_key = 9f8e7d6c5b4a3210", "9f8e7d6c5b4a3210"),
    ("AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"),
    ("client_secret: aB3-dE6_gH9", "aB3-dE6_gH9"),
    ("token=7c9e6679f4a2", "7c9e6679f4a2"),
    ('passphrase: "CorrectHorseBattery"', "CorrectHorseBattery"),
    ("password='IAmSensitive'", "IAmSensitive"),
    ("كلمة المرور: Abc@12345", "Abc@12345"),
    ("كلمة السر = 9Lives!", "9Lives!"),
    ("الرقم السري: 4821", "4821"),
])
def test_labelled_secrets(text, value):
    assert found(text) == [("credential", "secret", value)]


@pytest.mark.parametrize("text", [
    # prose: a label and a separator, but an ordinary word follows
    "Password: must be at least 8 characters",
    "Password: Please enter it twice",
    "كلمة المرور: يجب أن تكون ثمانية أحرف على الأقل",
    "the password is hunter2",                       # no separator: not an assignment
    # placeholders and references
    "password: ********", "password=<your-password>", "api_key: ${API_KEY}",
    "token = {{ token }}", "password: changeme", "secret: null", "api_key=YOUR_API_KEY",
    'api_key = os.environ["KEY"]', "password = getpass()", "token: config.token",
    "secret: example-value-here", "password: xxxxxxxx",
    # source code: types, attribute paths, identifiers, constants
    "password: SecretStr", "password: str = Field(default=None)",
    "username, password = request.url.username, request.url.password",
    'TOP_SECRET = "top_secret"', "Category.CREDENTIAL: Classification.CONFIDENTIAL",
    '{"salt": b64, "token": fernet}', "`auth_token=auth_token`", "`api_key=None`",
    "shows `signing_secret=REDACTED`, and", "token: Optional[str] = None",
    "passphrase: CorrectHorseBattery",      # bare letters-only word: could be an identifier
    "secret: my-service.internal", "api_key: settings_value",
    # words that merely contain a keyword
    "max_tokens: 4096", "total_tokens=1532", "tokenizer: gpt2", "passwords: 3 found",
    "secretary: Layla", "keyboard: US-104",
    # look-alikes of the token formats
    "sk-short", "task-1234567890abcdefghij", "AKIA123", "ghp_tooshort", "desk-" + "a" * 30,
    "eyJhbGciOi.only.two", "xoxo-love", "risk_live_score",
    # hashes, ids and other random-looking text with no label
    "commit 3f2a9c1d8e7b6a5f4c3d2e1f0a9b8c7d6e5f4a3b",
    "session=0a1b2c3d4e5f6a7b8c9d0e1f", "uuid 550e8400-e29b-41d4-a716-446655440000",
    "sha256:9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
])
def test_ordinary_text_is_not_a_credential(text):
    assert labels(text) == []


# --- behaviour in the pipeline ----------------------------------------------
def test_category_and_classification():
    (m,) = scan(f"key {GITHUB}")
    assert m.category is Category.CREDENTIAL and m.confidence.value == "medium"
    assert classify([m]) is Classification.CONFIDENTIAL
    (low,) = scan("password: hunter2")
    assert low.confidence.value == "low"


def test_a_credential_is_not_personal_data_or_a_cross_border_transfer():
    pr = Guard().protect(f"deploy with {OPENAI}", destination="https://api.example.com")
    assert OPENAI not in pr.text and pr.audit.action == "redact"
    assert pr.audit.personal_data_present is False and pr.audit.cross_border_transfer is False
    assert pr.audit.category_summary == {"credential": 1}


def test_redaction_names_the_kind_of_secret():
    text = f"aws={AWS} gh={GITHUB} password: hunter2"
    assert scan_and_redact(text, "mask").text == \
        "aws=[AWS_ACCESS_KEY_ID] gh=[GITHUB_TOKEN] password: [SECRET]"


def test_tokenize_and_restore_roundtrip():
    from tabayyan.redaction import restore
    text = f"use {GITHUB} then {GITHUB} again"
    result = scan_and_redact(text, "tokenize")
    assert GITHUB not in result.text and restore(result.text, result.vault) == text


def test_guard_can_block_credentials():
    g = Guard(block_categories=[Category.CREDENTIAL])
    assert g.protect(f"key {AWS}").blocked is True
    assert g.protect("no secrets here").blocked is False


def test_policy_rule_on_credentials():
    from tabayyan.policy import ResidencyPolicy
    policy = ResidencyPolicy.from_dict({
        "destinations": [{"name": "cloud", "hosts": ["api.example.com"], "jurisdiction": "US"}],
        "rules": [{"name": "no-credentials-out", "action": "block",
                   "when": {"location": "outside", "categories": ["credential"]}}],
    })
    pr = Guard(policy=policy).protect(f"key {AWS}", destination="https://api.example.com")
    assert pr.blocked and pr.audit.policy_rule == "no-credentials-out"


def test_mixed_with_personal_data():
    text = f"ID 1010864542, token {GITHUB}, call 050 123 4567"
    assert [k for k, _, _ in found(text)] == ["saudi_national_id", "credential", "saudi_mobile"]


def test_secret_can_be_excluded_through_config():
    from tabayyan.config import Config
    engine = Config.from_dict({"disable": ["secret"]}).build_engine()
    assert [m.entity_type.value for m in engine.scan(f"key {AWS}")] == []
