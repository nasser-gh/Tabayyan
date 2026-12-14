"""Middleware + audit layer.

Sits between an application and an LLM endpoint: scans a prompt, redacts
personal data before it leaves, and emits a structured audit record. The
record is the compensating-control evidence — what was detected, what was
redacted, the data categories involved, and whether the destination
constitutes a cross-border transfer.

Stdlib only. Provider-agnostic: the OpenAI/Azure wrapper is duck-typed and
imports nothing — you pass your own client.

Cross-border logic (the PDPL Art. 29 trigger): if personal data is present
AND the destination endpoint is not in-Kingdom, the call is flagged as a
cross-border transfer event. "In-Kingdom" is determined by a `.sa` host or
an explicit allowlist you configure — until your in-Kingdom endpoint is
live, external endpoints (e.g. *.openai.azure.com) are flagged.

For anything beyond that heuristic, pass a `ResidencyPolicy` (see
`tabayyan.policy`): destinations are then declared explicitly with their
jurisdiction, ordered rules decide allow / redact / block, and each audit
record names the rule and policy that decided.
"""
from __future__ import annotations

import json
import os
import threading

try:                      # POSIX only; on Windows the chain relies on the in-process lock
    import fcntl
except ImportError:       # pragma: no cover
    fcntl = None
import warnings
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Callable, Iterable, Sequence

from .audit_chain import CHAIN_FIELDS, GENESIS, as_key, seal, tail_state
from .engine import DetectionEngine
from .entities import Category, Match
from .ndmo import classification_summary, classify
from .policy import PERSONAL_CATEGORIES as _PERSONAL_CATEGORIES
from .policy import ResidencyPolicy, host_of
from .redaction import RedactionMode, RedactionResult, redact, restore

def _host_for_audit(destination: str | None) -> str | None:
    try:
        return host_of(destination)
    except ValueError:
        return None


def is_in_kingdom(destination: str | None, allowlist: Sequence[str] = ()) -> bool | None:
    """True/False/None(unknown). A `.sa` host or an allowlisted host is in-Kingdom."""
    try:
        host = host_of(destination)
    except ValueError:
        return False  # unparseable destination: never assume it is in-Kingdom
    if host is None:
        return None
    if host.endswith(".sa") or host == "sa":
        return True
    allow = {h.lower() for h in allowlist}
    if host in allow or any(host.endswith("." + h) for h in allow):
        return True
    return False


@dataclass
class AuditRecord:
    timestamp: str
    destination: str | None
    destination_host: str | None
    in_kingdom: bool | None
    cross_border_transfer: bool
    action: str                     # allow | redact | block
    personal_data_present: bool
    health_data_present: bool
    entity_summary: dict            # entity_type -> count
    category_summary: dict          # category -> count
    redacted: bool
    blocked: bool
    data_classification: str | None = None   # highest NDMO level present
    classification_summary: dict = field(default_factory=dict)  # level -> count
    values: list | None = None      # raw values, only if explicitly enabled
    # Set only when the Guard runs with a ResidencyPolicy.
    policy_id: str | None = None             # fingerprint of the deciding policy
    policy_rule: str | None = None           # rule that decided; None = default action
    destination_name: str | None = None      # declared destination, if matched
    destination_jurisdiction: str | None = None
    known_destination: bool | None = None    # False = host not declared in the policy
    transfer_basis: str | None = None        # as declared for the destination
    # "request": text going to the endpoint. "response": text it sent back.
    direction: str = "request"
    # Set only by a chained AuditLog (see tabayyan.audit_chain).
    chain_seq: int | None = None
    chain_prev: str | None = None
    chain_alg: str | None = None
    chain_hash: str | None = None

    def to_dict(self) -> dict:
        """The record as a dict. Chain fields appear only on chained records."""
        data = asdict(self)
        if self.chain_hash is None:
            for name in CHAIN_FIELDS:
                data.pop(name, None)
        return data

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)


@dataclass
class ProtectResult:
    text: str
    audit: AuditRecord
    blocked: bool
    vault: dict = field(default_factory=dict)
    matches: list = field(default_factory=list)


class AuditLog:
    """Append-only audit sink. Writes JSONL to a path and/or a callable.

    The file is created owner-only (0600) on POSIX; on Windows restrict the
    containing directory instead. Writes are serialized within one process.
    Use one writer process per audit file.

    chain: make the trail tamper-evident. Each record then carries a sequence
        number and the hash of the record before it, so an edited, removed,
        inserted or reordered record is detectable with
        `tabayyan.audit_chain.verify` or `tabayyan verify`.
    chain_key: secret for an HMAC chain. Without it, someone who can write the
        file can recompute the chain after editing it; with a key kept away
        from the log they cannot. Implies `chain=True`.

    A chained log continues an existing chained file. It refuses to append to
    a file whose last record is not chained. On POSIX each append takes an
    exclusive file lock, so several processes may share one chained file.
    See `tabayyan.audit_chain` for exactly what the chain does and does not
    prove, in particular that removing records from the end is only
    detectable against a head hash you stored elsewhere (`AuditLog.head`).
    """

    def __init__(self, path: str | None = None, sink: Callable[[AuditRecord], None] | None = None,
                 chain: bool = False, chain_key: "str | bytes | None" = None):
        self.path = path
        self.sink = sink
        self.records: list[AuditRecord] = []
        self._lock = threading.Lock()
        self._chain_key = as_key(chain_key)
        self.chain = bool(chain or self._chain_key)
        self._seq = 0
        self._head = GENESIS

    @property
    def head(self) -> str:
        """Hash of the last record this log wrote (64 zeros before the first).

        Store it somewhere the log writer cannot reach to make truncation of
        the file detectable: `verify(path, expect_head=...)`.
        """
        return self._head

    def _seal(self, rec: AuditRecord, seq: int, prev: str) -> str:
        sealed = seal(rec.to_dict(), seq, prev, self._chain_key)
        for name in CHAIN_FIELDS:
            setattr(rec, name, sealed[name])
        self._seq, self._head = seq, sealed["chain_hash"]
        return json.dumps(sealed, ensure_ascii=False) + "\n"

    def record(self, rec: AuditRecord) -> None:
        with self._lock:
            if not self.chain:
                if self.path:
                    fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                    with os.fdopen(fd, "a", encoding="utf-8") as fh:
                        fh.write(rec.to_json() + "\n")
            elif self.path:
                # Read the current tail and append under one exclusive lock,
                # so the chain stays intact with more than one writer.
                fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
                with os.fdopen(fd, "r+b") as fh:
                    if fcntl is not None:
                        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
                    seq, prev = tail_state(fh)
                    fh.seek(0, 2)
                    fh.write(self._seal(rec, seq + 1, prev).encode("utf-8"))
            else:
                self._seal(rec, self._seq + 1, self._head)
            self.records.append(rec)
        if self.sink:
            self.sink(rec)


class Guard:
    """Scan -> decide -> redact/block -> audit.

    block_categories: if any detected entity falls in these categories the
        call is blocked (action='block', text not forwarded).
    block_cross_border: block (instead of redact) when a cross-border
        transfer of personal data would occur.
    policy: a `tabayyan.policy.ResidencyPolicy`. When given, the policy
        decides where a destination sits (replacing the `.sa` / allowlist
        heuristic, so `in_kingdom_hosts` is ignored) and whether a payload is
        allowed, redacted or blocked. `block_categories` and
        `block_cross_border` still apply on top: any of them can block, none
        can loosen a block.
    """

    def __init__(
        self,
        engine: DetectionEngine | None = None,
        mode: RedactionMode | str = RedactionMode.MASK,
        in_kingdom_hosts: Sequence[str] = (),
        block_categories: Iterable[Category] = (),
        block_cross_border: bool = False,
        audit: AuditLog | None = None,
        record_values: bool = False,
        salt: str = "",
        policy: ResidencyPolicy | None = None,
    ) -> None:
        self.engine = engine or DetectionEngine()
        self.mode = RedactionMode(mode)
        self.in_kingdom_hosts = list(in_kingdom_hosts)
        self.block_categories = set(block_categories)
        self.block_cross_border = block_cross_border
        self.audit = audit
        self.record_values = record_values
        self.salt = salt
        self.policy = policy

    def inspect(self, text: str) -> list[Match]:
        return self.engine.scan(text)

    def protect(self, text: str, destination: str | None = None) -> ProtectResult:
        """Scan text on its way to `destination`, then redact or block it."""
        return self._protect(text, destination, "request")

    def protect_response(self, text: str, destination: str | None = None) -> ProtectResult:
        """Scan text that came back from `destination`, then redact or block it.

        A model can return personal data the request never contained: from a
        tool result, from retrieved documents, or from its own output. This
        applies the same detectors to that text before it reaches the user.

        Differences from `protect()`:
          * It is never a cross-border transfer: the data is arriving.
          * `block_cross_border` does not apply; `block_categories` does.
          * In TOKENIZE mode new findings are masked, not tokenized. They were
            not in the request, so there is nothing to restore them to, and a
            fresh token could collide with one from the request vault.
          * With a policy, only rules that name `"direction": "response"`
            apply; otherwise the policy's `response_action` decides.
        """
        return self._protect(text, destination, "response")

    def _protect(self, text: str, destination: str | None, direction: str) -> ProtectResult:
        is_request = direction == "request"
        matches = self.engine.scan(text)
        categories = {m.category for m in matches}
        personal = bool(categories & _PERSONAL_CATEGORIES)
        health = Category.SENSITIVE_HEALTH in categories

        decision = (
            self.policy.evaluate(destination, matches, direction=direction) if self.policy else None
        )
        if decision is not None:
            in_kingdom = {"inside": True, "outside": False}.get(decision.location)
            cross_border = bool(is_request and personal and decision.location == "outside")
        else:
            in_kingdom = is_in_kingdom(destination, self.in_kingdom_hosts)
            cross_border = bool(
                is_request and personal and in_kingdom is not True and destination is not None
            )

        block = bool(self.block_categories & categories) or (cross_border and self.block_cross_border)
        if decision is not None and decision.action == "block":
            block = True
        # "allow" is an explicit policy decision to forward the text as-is
        # (typically to an in-Kingdom endpoint). Without a policy, detected
        # data is always redacted.
        pass_through = decision is not None and decision.action == "allow"

        vault: dict = {}
        if block:
            # Blocked means "do not forward". We still hand back text for logging
            # context, but it is MASK-redacted, never the raw original: a caller
            # that mistakenly forwards `result.text` must not leak PII. MASK is
            # used regardless of self.mode so this path never needs a salt.
            out_text = redact(text, matches, RedactionMode.MASK).text if matches else text
            action = "block"
            redacted = False
        elif matches and not pass_through:
            mode = self.mode
            if not is_request and mode is RedactionMode.TOKENIZE:
                mode = RedactionMode.MASK
            result: RedactionResult = redact(text, matches, mode, salt=self.salt)
            out_text = result.text
            vault = result.vault
            action = "redact"
            redacted = True
        else:
            out_text = text
            action = "allow"
            redacted = False

        rec = AuditRecord(
            timestamp=datetime.now(timezone.utc).isoformat(),
            destination=destination,
            destination_host=_host_for_audit(destination),
            in_kingdom=in_kingdom,
            cross_border_transfer=cross_border,
            action=action,
            personal_data_present=personal,
            health_data_present=health,
            entity_summary=_count(m.entity_type.value for m in matches),
            category_summary=_count(m.category.value for m in matches),
            redacted=redacted,
            blocked=block,
            data_classification=(c.value if (c := classify(matches)) else None),
            classification_summary=classification_summary(matches),
            values=[m.value for m in matches] if self.record_values else None,
            direction=direction,
        )
        if decision is not None:
            rec.policy_id = decision.policy_id
            rec.policy_rule = decision.rule
            rec.destination_name = decision.destination_name
            rec.destination_jurisdiction = decision.jurisdiction
            rec.known_destination = decision.known_destination if destination else None
            rec.transfer_basis = decision.transfer_basis
        if self.audit:
            self.audit.record(rec)
        return ProtectResult(text=out_text, audit=rec, blocked=block, vault=vault, matches=matches)

    # --- tool payloads: PII hides in function arguments and tool results ---
    def _protect_nested(self, value, destination, audits, vault):
        """Redact every string in a JSON-like value. Returns (copy, blocked)."""
        if isinstance(value, str):
            if not value:
                return value, False
            pr = self.protect(value, destination=destination)
            audits.append(pr.audit)
            vault.update(pr.vault)
            return pr.text, pr.blocked
        if isinstance(value, list):
            pairs = [self._protect_nested(v, destination, audits, vault) for v in value]
            return [p[0] for p in pairs], any(p[1] for p in pairs)
        if isinstance(value, dict):
            out, blocked = {}, False
            for key, item in value.items():
                out[key], item_blocked = self._protect_nested(item, destination, audits, vault)
                blocked = blocked or item_blocked
            return out, blocked
        return value, False

    def _protect_content_part(self, part, destination, audits, vault):
        """Redact one content block: text, Anthropic tool_use input, or
        tool_result content. Other blocks (images) are returned unchanged."""
        if not isinstance(part, dict):
            return part, False
        if isinstance(part.get("text"), str) and part["text"]:
            text, blocked = self._protect_nested(part["text"], destination, audits, vault)
            return {**part, "text": text}, blocked
        if part.get("type") == "tool_use" and isinstance(part.get("input"), (dict, list)):
            new_input, blocked = self._protect_nested(part["input"], destination, audits, vault)
            return {**part, "input": new_input}, blocked
        if part.get("type") == "tool_result":
            inner = part.get("content")
            if isinstance(inner, str):
                text, blocked = self._protect_nested(inner, destination, audits, vault)
                return {**part, "content": text}, blocked
            if isinstance(inner, list):
                pairs = [self._protect_content_part(p, destination, audits, vault) for p in inner]
                return {**part, "content": [p[0] for p in pairs]}, any(p[1] for p in pairs)
        return part, False

    def _protect_call_arguments(self, call, destination, audits, vault):
        """Redact an OpenAI-style call's JSON-string `arguments`. Accepts both
        {"function": {"arguments": ...}} and the legacy flat function_call."""
        if not isinstance(call, dict):
            return call, False
        fn = call.get("function")
        target = fn if isinstance(fn, dict) else call
        args = target.get("arguments")
        if not (isinstance(args, str) and args):
            return call, False
        text, blocked = self._protect_nested(args, destination, audits, vault)
        if target is call:
            return {**call, "arguments": text}, blocked
        return {**call, "function": {**fn, "arguments": text}}, blocked

    def protect_messages(self, messages, destination: str | None = None):
        """Redact a list of chat messages. SDK-agnostic building block.

        Handles three content shapes seen across OpenAI/Azure/Anthropic SDKs:
          * str content                      -> redacted
          * list of parts (multimodal)       -> text parts redacted; Anthropic
            tool_use input and tool_result content redacted; others kept
          * missing/None content             -> passed through
          * tool_calls / function_call       -> JSON-string arguments redacted
        Applies to every role (PII can appear in system/tool/assistant text).

        Returns (safe_messages, audits, merged_vault, blocked). `audits` is one
        AuditRecord per redacted text span group; `merged_vault` lets you
        restore tokens across the whole exchange (tokenize mode).
        """
        safe: list = []
        audits: list[AuditRecord] = []
        vault: dict = {}
        blocked = False
        for msg in messages:
            if not isinstance(msg, dict):
                safe.append(msg)
                continue
            out = msg
            content = msg.get("content")
            if isinstance(content, str) and content:
                text, hit = self._protect_nested(content, destination, audits, vault)
                blocked = blocked or hit
                out = {**out, "content": text}
            elif isinstance(content, list):
                new_parts = []
                for part in content:
                    new_part, hit = self._protect_content_part(part, destination, audits, vault)
                    blocked = blocked or hit
                    new_parts.append(new_part)
                out = {**out, "content": new_parts}
            if isinstance(msg.get("tool_calls"), list):
                new_calls = []
                for call in msg["tool_calls"]:
                    new_call, hit = self._protect_call_arguments(call, destination, audits, vault)
                    blocked = blocked or hit
                    new_calls.append(new_call)
                out = {**out, "tool_calls": new_calls}
            if isinstance(msg.get("function_call"), dict):
                new_call, hit = self._protect_call_arguments(
                    msg["function_call"], destination, audits, vault
                )
                blocked = blocked or hit
                out = {**out, "function_call": new_call}
            safe.append(out)
        return safe, audits, vault, blocked

    # --- provider-agnostic wrapper: one guard, every SDK (duck-typed) ---
    def wrap(self, client, provider: str = "auto", destination: str | None = None,
             restore_response: bool = False, guard_response: bool = False):
        """Wrap any LLM client behind the guard and return a uniform proxy.

        The returned object exposes a single ``create(**kwargs)`` method that
        works for every supported provider: it redacts PII in the request,
        invokes the underlying client, and (in tokenize mode) restores tokens
        in the response. The provider is auto-detected by client shape, or set
        explicitly with ``provider="openai" | "anthropic" | <registered>``.

        Built-in adapters cover OpenAI/Azure and Anthropic; add your own with
        ``tabayyan.providers.register_adapter``. For zero magic, call
        ``protect_messages(...)`` and your client yourself.

        With ``guard_response=True`` the model's reply is scanned as well
        (see ``protect_response``): personal data in it is redacted, or the
        call raises ``PermissionError`` if policy blocks it. Response text is
        checked before tokens are restored, so values restored from the
        request vault are the caller's own and are left alone.

        Limitations match the underlying SDK: with ``stream=True`` the request
        is redacted but the streamed response is passed through (no restore).
        A streamed reply cannot be checked, so ``guard_response=True`` with
        ``stream=True`` raises ``ValueError`` before the client is called
        rather than letting an unchecked reply through.
        """
        from .providers import resolve_adapter

        adapter = resolve_adapter(client, provider)
        guard = self
        if guard_response and not callable(getattr(adapter, "transform_response", None)):
            raise TypeError(
                f"provider adapter {adapter.name!r} cannot guard responses: it has no "
                "transform_response(resp, fn) method"
            )

        class _Wrapped:
            provider_name = adapter.name

            def create(self, **kwargs):
                audits, vault, blocked = adapter.redact_request(guard, kwargs, destination)
                if blocked:
                    cats = sorted({c for a in audits for c in a.category_summary})
                    cb = any(a.cross_border_transfer for a in audits)
                    rules = sorted({a.policy_rule for a in audits if a.blocked and a.policy_rule})
                    raise PermissionError(
                        f"tabayyan Guard blocked a {'cross-border ' if cb else ''}"
                        f"message containing {cats}"
                        + (f" (policy rule: {', '.join(rules)})" if rules else "")
                    )
                if guard_response and kwargs.get("stream"):
                    raise ValueError(
                        "guard_response=True cannot check a streamed reply; "
                        "call without stream=True, or scan the assembled text "
                        "with Guard.protect_response()"
                    )
                resp = adapter.invoke(client, kwargs)
                if guard_response:
                    reply_audits: list = []

                    def check(text: str) -> str:
                        pr = guard.protect_response(text, destination=destination)
                        reply_audits.append(pr.audit)
                        return pr.text

                    adapter.transform_response(resp, check)
                    if any(a.blocked for a in reply_audits):
                        cats = sorted({c for a in reply_audits if a.blocked
                                       for c in a.category_summary})
                        rules = sorted({a.policy_rule for a in reply_audits
                                        if a.blocked and a.policy_rule})
                        raise PermissionError(
                            f"tabayyan Guard blocked a response containing {cats}"
                            + (f" (policy rule: {', '.join(rules)})" if rules else "")
                        )
                if (restore_response and guard.mode is RedactionMode.TOKENIZE
                        and not kwargs.get("stream")):
                    adapter.restore_response(resp, vault)
                return resp

        return _Wrapped()

    # --- reference OpenAI/Azure adapter (duck-typed; imports nothing) ---
    def guard_openai(self, client, destination: str | None = None, restore_response: bool = False):
        """DEPRECATED: use ``wrap(client, provider="openai", ...)`` instead.

        Kept as a thin, backward-compatible OpenAI-style proxy exposing
        ``.chat.completions.create``. New code should prefer ``wrap()``, which
        is provider-agnostic.

        REFERENCE adapter for an OpenAI-style client. Duck-typed.

        IMPORTANT: this is a thin reference wrapper validated against common
        message *shapes*, NOT against a live OpenAI/Azure SDK. For production,
        prefer the stable building block `protect_messages(...)` and call your
        client yourself. Known limitations:
          * Streaming (`stream=True`): the request is still redacted, but the
            streamed response is passed through untouched (no token restore).
          * Response restore works only for non-streaming responses whose
            content is at `resp.choices[i].message.content`.

        `client` must expose `.chat.completions.create(model, messages, ...)`.
        """
        warnings.warn(
            "Guard.guard_openai() is deprecated; use Guard.wrap(client, "
            "provider='openai', ...) instead.",
            DeprecationWarning, stacklevel=2,
        )
        guard = self

        class _Completions:
            def create(self, *, model, messages, **kw):
                safe_messages, _audits, vault, blocked = guard.protect_messages(
                    messages, destination=destination
                )
                if blocked:
                    cats = sorted({c for a in _audits for c in a.category_summary})
                    cb = any(a.cross_border_transfer for a in _audits)
                    raise PermissionError(
                        f"tabayyan Guard blocked a {'cross-border ' if cb else ''}"
                        f"message containing {cats}"
                    )
                resp = client.chat.completions.create(model=model, messages=safe_messages, **kw)
                # Do not attempt to restore into a streaming iterator.
                if restore_response and guard.mode is RedactionMode.TOKENIZE and not kw.get("stream"):
                    _restore_openai_response(resp, vault)
                return resp

        class _Chat:
            completions = _Completions()

        class _Proxy:
            chat = _Chat()

        return _Proxy()


def _restore_openai_response(resp, vault: dict) -> None:
    try:
        for choice in resp.choices:
            msg = choice.message
            if getattr(msg, "content", None):
                msg.content = restore(msg.content, vault)
    except AttributeError:
        pass


def _count(items: Iterable[str]) -> dict:
    out: dict = {}
    for it in items:
        out[it] = out.get(it, 0) + 1
    return out
