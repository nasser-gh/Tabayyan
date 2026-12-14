# Middleware & audit

`Guard` sits between your application and an LLM endpoint: it scans a prompt,
redacts personal data before it leaves, and emits a structured audit record.
The record is the **compensating-control evidence** — what was detected, what
was redacted, the data categories, and whether the destination is a
cross-border transfer. Stdlib only; the OpenAI/Azure wrapper is duck-typed.

```python
from tabayyan import Guard, AuditLog, RedactionMode

guard = Guard(
    mode=RedactionMode.MASK,
    in_kingdom_hosts=["llm.myhospital.health.sa"],
    audit=AuditLog(path="audit.jsonl"),
)

pr = guard.protect(
    "اسم المريض عبدالله القحطاني، الهوية 1158813996",
    destination="https://contoso.openai.azure.com/v1/chat",
)
print(pr.text)                       # redacted
print(pr.audit.cross_border_transfer)  # True — external endpoint + personal data
print(pr.audit.health_data_present)    # category-aware
```

## Cross-border logic (PDPL Art. 29)

If personal data is present **and** the destination is not in-Kingdom, the
call is flagged as a cross-border transfer. "In-Kingdom" = a `.sa` host or a
host in `in_kingdom_hosts`. Until your in-Kingdom endpoint is live, external
endpoints (e.g. `*.openai.azure.com`) are flagged — exactly the evidence trail
a reviewer expects for a conditional cloud-AI pilot.

For anything beyond that heuristic, declare your endpoints and rules in a
[residency policy](residency-policy.md): a `.sa` host name is a convenience,
not evidence of where an endpoint is hosted.

## Blocking

```python
from tabayyan.entities import Category

# Block (don't just redact) when sensitive categories would cross the border
guard = Guard(block_cross_border=True)                       # block any cross-border personal data
guard = Guard(block_categories=[Category.SENSITIVE_HEALTH])  # block health data outright
```

## Wrapping any LLM client — one guard, every SDK

`Guard.wrap()` returns a uniform proxy with a single `create(**kwargs)` method.
The provider is auto-detected from the client's shape, or set explicitly. PII
in the request (messages **and**, for Anthropic, the `system` prompt) is
redacted before the call.

```python
# OpenAI / Azure (auto-detected)
gpt = guard.wrap(OpenAI(...), destination="https://contoso.openai.azure.com")
gpt.create(model="gpt-4o", messages=[...])

# Anthropic / Claude (auto-detected)
claude = guard.wrap(Anthropic(...))
claude.create(model="claude-sonnet-4-6", system="...", messages=[...])

# Force a provider, or wrap a custom SDK you registered
client = guard.wrap(my_client, provider="anthropic")
```

Built-in adapters cover OpenAI/Azure and Anthropic. Teach it a new SDK with
`register_adapter`:

```python
from tabayyan import register_adapter

class MyAdapter:
    name = "myllm"
    def matches(self, client): ...
    def redact_request(self, guard, kwargs, destination): ...   # returns (audits, vault, blocked)
    def invoke(self, client, kwargs): ...
    def restore_response(self, resp, vault): ...

register_adapter(MyAdapter())
```

With `RedactionMode.TOKENIZE` and `restore_response=True`, the wrapper restores
original values in the model's reply so personalization survives.

For zero magic, the fully provider-agnostic building block is
`guard.protect_messages(messages)` — redact, then call your client yourself.

> `guard_openai()` is **deprecated** in favour of `wrap(client, provider="openai")`;
> it still works (and emits a `DeprecationWarning`).

## Protecting the reply

Redacting the request is half the job. A model can return personal data the
request never contained: from a tool result, from documents retrieved into the
context, or from its own output. Turn on `guard_response` to scan the reply
with the same detectors before it reaches the user.

```python
gpt = guard.wrap(OpenAI(...), destination="https://contoso.openai.azure.com",
                 guard_response=True)
resp = gpt.create(model="gpt-4o", messages=[...])
resp.choices[0].message.content   # personal data in the reply is redacted
```

Or call it yourself on any text that came back:

```python
pr = guard.protect_response(reply_text, destination="https://contoso.openai.azure.com")
pr.text              # redacted
pr.audit.direction   # "response"
```

How a reply differs from a request:

- It is never flagged as a cross-border transfer, and `block_cross_border`
  does not apply: the data is arriving, not leaving. `block_categories` does
  apply.
- In `TOKENIZE` mode, new findings in a reply are **masked**, not tokenized.
  They were not in the request, so there is nothing to restore them to. With
  `restore_response=True` the reply is checked first and tokens are restored
  after, so the caller's own values come back and anything new stays masked.
- A blocked reply raises `PermissionError`.

Limits:

- **Streaming is refused, not skipped.** `guard_response=True` with
  `stream=True` raises `ValueError` before the client is called. A streamed
  reply cannot be checked chunk by chunk, and passing it through unchecked
  would look like protection without being it. Assemble the text and call
  `protect_response()`.
- Only reply **text** is checked. Tool-call arguments the model produces are
  not, since they go to your own tools rather than to the user.
- A custom adapter needs a `transform_response(resp, fn)` method; without one
  `wrap(..., guard_response=True)` raises `TypeError` up front.

With a [residency policy](residency-policy.md), rules apply to requests unless
they name `"direction": "response"`, and `response_action` is the default for
replies.

## NDMO data classification

Every audit record carries `data_classification` — the highest NDMO sensitivity
level among the detected entities — plus a `classification_summary` (level →
count). Health data classifies as **secret**, most PII (IDs, financial,
contact, names) as **confidential**, and org/network identifiers as **public**.

```python
pr = guard.protect("MRN: A1234, ID 1158813996", destination="...")
pr.audit.data_classification   # "secret"  (health outranks the ID)
pr.audit.classification_summary  # {"secret": 1, "confidential": 1}
```

The mapping is a practical default — override `tabayyan.ndmo.CATEGORY_CLASSIFICATION`
to match your own data-classification matrix. Use it directly without the
middleware via `tabayyan.classify(matches)` / `classification_summary(matches)`.

## Tamper-evident audit

An audit trail is only evidence if you can show nobody edited it. Turn on
`chain` and each record carries a sequence number and the hash of the record
before it:

```python
log = AuditLog(path="audit.jsonl", chain=True)
guard = Guard(audit=log)
...
log.head    # hash of the last record written
```

```bash
tabayyan verify audit.jsonl
# OK  1284 records, chain intact
# head 9f2c…
```

An edited, removed, inserted or reordered record breaks the chain, and
`verify` names the line. Exit code `0` intact, `1` tampered, `2` unreadable.

What it proves, and what it does not:

- **Without a key** it is a plain hash chain. It catches accidental damage
  and casual edits, but someone who can write the file can recompute the
  chain after editing it.
- **With a key** (`AuditLog(..., chain_key=key)`, verified with
  `tabayyan verify audit.jsonl --key-env VAR`) the chain is an HMAC. Keep the
  key away from the log and the chain cannot be rebuilt by whoever edits the
  file.
- **Truncation is invisible to the file itself.** Removing records from the
  end leaves a shorter chain that still verifies. Store `log.head` somewhere
  the log writer cannot reach (your SIEM, a ticket, write-once storage) and
  check against it: `tabayyan verify audit.jsonl --expect-head <hash>`.

A chained log continues an existing chained file, and refuses to append to an
unchained one. On POSIX several processes can share one chained file.

This is integrity evidence for the file. It does not replace forwarding audit
events to a system administered separately from the application.

## Audit privacy

Raw values are **not** written to the audit by default (`record_values=False`).
The audit captures counts, categories, and classification — not the data itself.
