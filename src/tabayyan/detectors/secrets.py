"""Credentials and secrets: API keys, tokens, private keys, passwords.

Pasting a config file, a stack trace or a snippet into a prompt is the most
common way a credential reaches an LLM provider. These are not personal data,
but a leaked key is usually worse than a leaked phone number.

Two tiers:

* **Recognisable formats** (MEDIUM). Tokens whose shape identifies them:
  cloud and SaaS keys with a fixed prefix and length, JSON Web Tokens, PEM
  private-key blocks, and passwords embedded in a URL. Precision is high
  because the prefix and length are specific.
* **Labelled assignments** (LOW). `password = ...`, `api_key: ...`,
  `كلمة المرور: ...`. No format exists, so the label and an explicit
  separator are required. Placeholders, code references, identifiers and
  ordinary words are skipped: the value must contain a digit or a symbol, or
  be a quoted mixed-case string.

Not detected, by design: an unlabelled random string. Without a prefix or a
label there is nothing to tell a secret from a hash, an identifier or noise,
and guessing by entropy flags far more ordinary text than it catches.

HIGH confidence stays reserved for checksum-backed types.
"""
from __future__ import annotations

import re
from typing import Iterable

from ..entities import Category, Confidence, EntityType, Match
from .base import Detector, case_insensitive

# (label, pattern). The secret is group 1 when present, else the whole match.
_B = r"(?<![A-Za-z0-9_\-])"          # not preceded by a token character
_E = r"(?![A-Za-z0-9_\-])"           # not followed by one
_FORMATS: list = [
    ("private_key", re.compile(
        r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"
        r"(?:[\s\S]*?-----END (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----)?")),
    ("aws_access_key_id", re.compile(_B + r"(?:AKIA|ASIA)[0-9A-Z]{16}" + _E)),
    ("github_token", re.compile(_B + r"(?:gh[pousr]_[A-Za-z0-9]{36,255}|github_pat_[A-Za-z0-9_]{50,255})" + _E)),
    ("gitlab_token", re.compile(_B + r"glpat-[A-Za-z0-9_\-]{20,}" + _E)),
    ("slack_token", re.compile(_B + r"xox[abeprs]-[A-Za-z0-9\-]{10,}" + _E)),
    ("google_api_key", re.compile(_B + r"AIza[0-9A-Za-z_\-]{35}" + _E)),
    ("stripe_key", re.compile(_B + r"(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}" + _E)),
    # OpenAI, Anthropic and several other providers issue keys as "sk-...".
    ("api_key", re.compile(_B + r"sk-[A-Za-z0-9_\-]{20,}" + _E)),
    ("jwt", re.compile(
        _B + r"eyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}" + _E)),
    ("bearer_token", re.compile(
        r"(?i:\bauthorization\s*[:=]\s*[\"']?bearer\s+)([A-Za-z0-9._~+/=\-]{16,})")),
    # scheme://user:PASSWORD@host
    ("url_password", re.compile(r"\b[a-zA-Z][a-zA-Z0-9+.\-]*://[^\s:/@]+:([^\s@/]{3,})@")),
]

_AR = "\u0621-\u064A"
# The label may carry any prefix ("db_password", "MY_API_KEY"); only its last
# word matters, so the pattern starts there. Starting at the prefix instead
# made the engine try every word of the text as a possible prefix.
_ASSIGNMENT = case_insensitive(
    r"(?:(?:password|passwd|pwd|passphrase|secret|token|apikey"
    r"|credentials?|(?:api|secret|access|private|auth|signing|encryption)[_\-]?key)"
    rf"|(?<![{_AR}])(?:كلم[ةه]\s*(?:ال)?(?:مرور|سر)|(?:ال)?رقم\s*(?:ال)?سري|(?:ال)?رمز\s*(?:ال)?سري))"
    r"[\"']?\s*[:=]\s*[\"']?"
    r"([^\s\"',;`]{4,})"
)

# Values that are a stand-in or a reference, not a secret.
_PLACEHOLDER = re.compile(
    r"(?i)^(?:\*+|x{3,}|\.{3,}|-+|none|null|nil|true|false|undefined|changeme|redacted"
    r"|your[_\-]?.*|example.*|placeholder.*|<.*|\{.*|\$.*|%.*|\[.*)$"
)
# Source code is full of `password: SecretStr`, `token = request.auth.token`
# and `KIND_SECRET = "top_secret"`. A call, an index, an attribute path or a
# bare identifier is a reference to a value, not the value.
_CODE_REFERENCE = re.compile(
    r"[()\[\]{}]"                                   # call, index, literal
    r"|^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+\W*$"   # a.b.c
)


def _looks_like_a_secret(value: str, quoted: bool) -> bool:
    """A labelled value counts only if it is not an ordinary word.

    "Password: must be at least 8 characters" has a label, a separator and a
    value. What separates "must" from "hunter2" is a digit or a symbol.
    """
    if _PLACEHOLDER.match(value) or _CODE_REFERENCE.search(value):
        return False
    has_digit = any(c.isdigit() for c in value)
    # "_", "-" and "." join ordinary words and identifiers (top_secret,
    # my-service.local); they are not evidence of a secret on their own.
    has_symbol = any(not c.isalnum() and c not in "_-." for c in value)
    if has_digit or has_symbol:
        return True
    # Letters only: accept a quoted mixed-case string ('IAmSensitive'), but
    # not a bare identifier, which in code is a type or a variable name.
    inner_capital = any(c.isupper() for c in value[1:]) and any(c.islower() for c in value)
    return quoted and inner_capital and "_" not in value and "." not in value


class SecretDetector(Detector):
    name = "secret"

    def detect(self, text: str) -> Iterable[Match]:
        taken: list = []

        def emit(start: int, end: int, label: str, confidence: Confidence, notes: str):
            if any(s < end and start < e for s, e in taken):
                return None
            taken.append((start, end))
            return Match(
                entity_type=EntityType.CREDENTIAL, category=Category.CREDENTIAL,
                confidence=confidence, start=start, end=end, value=text[start:end],
                detector=self.name, notes=notes, label=label,
            )

        for label, pattern in _FORMATS:
            for m in pattern.finditer(text):
                group = 1 if pattern.groups else 0
                match = emit(m.start(group), m.end(group), label, Confidence.MEDIUM,
                             "recognisable credential format; not verified against the issuer")
                if match:
                    yield match

        for m in _ASSIGNMENT.finditer(text):
            quoted = text[m.start(1) - 1:m.start(1)] in ("'", '"')
            if not _looks_like_a_secret(text[m.start(1):m.end(1)], quoted):
                continue
            match = emit(m.start(1), m.end(1), "secret", Confidence.LOW,
                         "labelled assignment; the value has no checkable format")
            if match:
                yield match


SECRET_DETECTORS = [SecretDetector()]
