# Residency policy

> **Status: experimental.** The policy schema and the `tabayyan.policy` /
> `tabayyan.report` APIs may change in a minor release. See
> [API stability](api-stability.md).

A residency policy answers one question for every LLM call: **may this data go
to that endpoint, and in what form?** You declare where each endpoint is
hosted and write ordered rules. The `Guard` enforces the decision and writes
it to the audit trail, so the record shows not only what happened but which
rule, in which version of the policy, decided it.

```python
from tabayyan import AuditLog, Guard
from tabayyan.policy import ResidencyPolicy

policy = ResidencyPolicy.from_file("residency-policy.json")
guard = Guard(policy=policy, audit=AuditLog(path="audit.jsonl"))

pr = guard.protect("MRN: A1234", destination="https://contoso.openai.azure.com")
pr.blocked              # True
pr.audit.policy_rule    # "health-stays-in-kingdom"
```

Without a policy the `Guard` behaves exactly as before.

## Why not the `.sa` heuristic

Without a policy, a host counts as in-Kingdom when it ends in `.sa` or is in
`in_kingdom_hosts`. That is a convenience, not evidence:

- a `.sa` domain can be served from anywhere;
- an endpoint hosted in the Kingdom often has a host name that does not end
  in `.sa`.

Under a policy, **only declared destinations count**. A host you did not
declare is treated as outside the home jurisdiction, never assumed to be at
home.

## What Tabayyan does not do

- **It does not verify location.** No network calls. A destination's
  jurisdiction is what you declare. Point `evidence` at the contract clause or
  hosting attestation that supports it.
- **It does not decide lawfulness.** `transfer_basis` is your organisation's
  own determination, recorded as free text so the audit shows which basis was
  relied on. Nothing here is legal advice.

## Presets

Five starting points ship with the library. A preset is a set of rules and
defaults. It declares no endpoints, because only you know where yours are
hosted.

| Preset | In short |
|---|---|
| `baseline` | Redact personal data everywhere. Health data and anything Secret or above stay in the home jurisdiction. |
| `strict` | In-Kingdom only. No personal data to any outside or undeclared endpoint, and none without a stated destination. |
| `government` | Undeclared endpoints refused. National identifiers and anything Confidential or above stay home. |
| `health` | Health data never leaves and is not accepted back in a reply from outside. Other personal data leaves only redacted, to a destination with a recorded transfer basis. |
| `financial` | Card numbers never leave and are blocked in replies. Financial and identity data leave only redacted, to a destination with a recorded transfer basis. |

```python
policy = ResidencyPolicy.from_preset("health", destinations=[
    {"name": "in-kingdom-llm", "hosts": ["llm.example.sa"], "jurisdiction": "SA"},
    {"name": "cloud-llm", "hosts": ["contoso.openai.azure.com"], "jurisdiction": "SE",
     "transfer_basis": "Transfer risk assessment TA-2026-003"},
])
```

```bash
tabayyan policy --list-presets
tabayyan policy --preset health                 # show its rules
tabayyan policy --preset health --init > residency-policy.json   # starter file to edit
```

No preset ever forwards detected data in the clear, and each one is covered by
a table of expected outcomes in the test suite.

**A preset is a starting point to review, not a statement of what any
regulation requires.** It encodes a cautious default for the kind of data a
sector handles. Your own classification matrix, contracts and regulator's
requirements decide the final rules; copy the starter file and edit it.

## The policy file

A complete example ships in
[`examples/residency-policy.json`](https://github.com/nasser-gh/Tabayyan/blob/main/examples/residency-policy.json).

```json
{
  "name": "llm-residency",
  "version": "2026-12",
  "home": "SA",
  "trust_sa_tld": false,
  "unknown_destination": "block",
  "default_action": "redact",
  "destinations": [
    {"name": "in-kingdom-llm", "hosts": ["llm.example.sa"], "jurisdiction": "SA",
     "evidence": "Hosting attestation HA-2026-014"},
    {"name": "cloud-llm", "hosts": ["contoso.openai.azure.com"], "jurisdiction": "SE",
     "transfer_basis": "Transfer risk assessment TA-2026-003"}
  ],
  "rules": [
    {"name": "health-stays-in-kingdom",
     "when": {"location": "outside", "categories": ["sensitive_health"]},
     "action": "block"},
    {"name": "in-kingdom-may-receive-clear-text",
     "when": {"destinations": ["in-kingdom-llm"]},
     "action": "allow"}
  ]
}
```

### Top-level keys

| Key | Default | Meaning |
|---|---|---|
| `name`, `version` | none | Labels for your own change control. |
| `description` | none | Free text. |
| `home` | `"SA"` | Home jurisdiction (two-letter country code). A destination is *inside* when its jurisdiction equals `home`. |
| `destinations` | `[]` | The endpoints you have declared. |
| `rules` | `[]` | Ordered rules. **First match wins.** |
| `default_action` | `"redact"` | Action for a request when no rule matches. |
| `response_action` | `"redact"` | Action for a model reply when no rule matches. See [Replies](#replies). |
| `unknown_destination` | `"outside"` | What to do with a host that is not declared. `"outside"`: treat it as outside and run the rules. `"block"`: refuse the call, whatever it contains. |
| `trust_sa_tld` | `false` | Treat an undeclared `.sa` host as inside. Off by default; a declared destination always overrides it. |

Unknown keys are an error. A misspelled `default_action` must not leave you
believing a control is active.

### Destinations

| Key | Required | Meaning |
|---|---|---|
| `name` | yes | Unique label, used in rules and in the audit. |
| `hosts` | yes | Bare host names (`llm.example.sa`) or subdomain wildcards (`*.example.com`). No scheme, port or path. |
| `jurisdiction` | yes | Two-letter upper-case country code where the endpoint is hosted. |
| `transfer_basis` | no | Free text: the basis your organisation relies on for transfers to this destination. |
| `evidence` | no | Free text: reference to the contract or attestation behind the declaration. |

Matching is on the host only, case-insensitive. An exact host beats a
wildcard, and a longer wildcard beats a shorter one. `*.example.com` matches
subdomains but not `example.com` itself. The same pattern cannot appear in two
destinations.

A model running on your own machine is a destination like any other: declare
`localhost` or `127.0.0.1` with your home jurisdiction, otherwise it is
treated as undeclared.

### Rules

```json
{"name": "…", "when": { … }, "action": "allow | redact | block"}
```

Every condition in `when` must hold. An empty `when` matches everything.

| Condition | Value | Holds when |
|---|---|---|
| `location` | `inside`, `outside`, `unspecified` (one or a list) | the destination resolves there. `unspecified` = no destination was given. |
| `categories` | data categories | any detected entity is in one of them. |
| `entities` | entity types | any detected entity is one of them. |
| `min_classification` | `public`, `confidential`, `secret`, `top_secret` | the highest NDMO level present is at least this. |
| `personal_data` | `true` / `false` | personal data is (not) present. |
| `has_transfer_basis` | `true` / `false` | the destination does (not) declare a `transfer_basis`. |
| `known_destination` | `true` / `false` | the host is (not) declared. |
| `destinations` | destination names | the destination is one of them. |
| `jurisdictions` | country codes | the destination is hosted in one of them. |
| `direction` | `request`, `response` (one or a list) | the text is travelling that way. **Omitted means requests only.** |

### Actions

| Action | Effect |
|---|---|
| `redact` | Detected data is redacted with the Guard's mode before the text is forwarded. With nothing detected the text passes and the audit says `allow`. |
| `block` | The call is refused. `Guard.wrap()` raises `PermissionError` naming the rule; `protect()` returns `blocked=True` and masked text. |
| `allow` | The text is forwarded **as-is, including detected data**. Meant for an in-Kingdom endpoint you trust with clear text. |

> **`allow` forwards personal data unredacted.** An `allow` rule that can
> match a destination outside the home jurisdiction sends personal data abroad
> in the clear. The audit records it as a cross-border transfer with action
> `allow`, and the evidence report counts it on its own line so it cannot
> hide.

`block_categories` and `block_cross_border` on the `Guard` still apply on top
of a policy. They can add a block; they cannot loosen one.

## Replies

The Guard can also check what the model sends back
(`Guard.wrap(..., guard_response=True)` or `Guard.protect_response()`, see
[Middleware](middleware.md#protecting-the-reply)). Residency rules are written
about data leaving, so they do not apply to replies unless they say so:

```json
{
  "response_action": "redact",
  "rules": [
    {"name": "no-health-data-in-replies",
     "when": {"direction": "response", "categories": ["sensitive_health"]},
     "action": "block"},
    {"name": "in-kingdom-replies-stay-clear",
     "when": {"direction": "response", "location": "inside"},
     "action": "allow"}
  ]
}
```

- A rule without `direction` is a request rule and is skipped for replies.
- With no matching rule, a reply gets `response_action`.
- `unknown_destination: "block"` refuses *sending* to an undeclared host. A
  reply already in hand is judged by the rules and `response_action`.
- A reply is never recorded as a cross-border transfer. Its audit record has
  `direction: "response"`.

## Checking a policy

```bash
tabayyan policy residency-policy.json \
    -d https://llm.example.sa/v1 -d api.openai.com
```

```text
policy llm-residency 2026-12  id=082b10396760f4d6  valid
home=SA  default_action=redact  response_action=redact  unknown_destination=block  trust_sa_tld=False
destinations (3):
  in-kingdom-llm  SA (inside)  llm.example.sa
  cloud-llm  SE (outside)  contoso.openai.azure.com  basis: Transfer risk assessment TA-2026-003
  vendor-sandbox  US (outside)  *.sandbox.example.com
rules (5), first match wins:
  1. health-stays-in-kingdom -> block  [request]
  2. secret-stays-in-kingdom -> block  [request]
  3. no-personal-data-without-transfer-basis -> block  [request]
  4. in-kingdom-may-receive-clear-text -> allow  [request]
  5. no-health-data-in-replies-from-outside -> block  [response]
https://llm.example.sa/v1: host=llm.example.sa  inside  jurisdiction=SA  [in-kingdom-llm]  no-data action=allow (rule in-kingdom-may-receive-clear-text)
api.openai.com: host=api.openai.com  outside  jurisdiction=?  [NOT DECLARED]  no-data action=block (rule builtin:unknown-destination)
```

An invalid file exits `2` with a message naming the offending key, so the
command works as a CI check on the policy itself. `--json` prints the
canonical policy and its id.

## What the audit records

With a policy, each `AuditRecord` also carries:

| Field | Meaning |
|---|---|
| `policy_id` | 16-hex fingerprint of the policy content. Changes when any rule or destination changes. |
| `policy_rule` | The rule that decided, or `null` for the default action. |
| `destination_name`, `destination_jurisdiction` | The declared destination that matched. |
| `known_destination` | `false` when the host was not declared. |
| `transfer_basis` | As declared for the destination. |

Every record, with or without a policy, also has `direction`: `"request"` or
`"response"`.

Keep the policy file under version control. `policy_id` then ties every audit
record to the exact policy text that produced it.

## Evidence report

```bash
tabayyan report audit.jsonl           # Markdown
tabayyan report audit.jsonl --json    # machine-readable
```

The report aggregates the audit trail: outcomes, how many records held
personal or health data, how many were addressed outside the Kingdom (and how
many of those were blocked or sent unredacted), how many model replies were
checked and how many held personal data, a per-destination table with
jurisdiction and transfer basis, the rules that decided, and NDMO
classification counts.

```text
## Personal data and transfers

| Measure | Records |
|---|---|
| Contained personal data | 4 |
| Contained health data | 1 |
| Personal data addressed outside the Kingdom | 3 |
| of which blocked | 1 |
| of which sent unredacted (action allow) | 0 |
| Sent to an undeclared destination | 1 |

## Destinations

| Host | Declared as | Jurisdiction | Location | Calls | Personal | Cross-border | Allow | Redact | Block | Transfer basis |
|---|---|---|---|---|---|---|---|---|---|---|
| contoso.openai.azure.com | cloud-llm | SE | outside | 3 | 3 | 3 | 0 | 2 | 1 | Transfer risk assessment TA-2026-003 |
| api.unknown.io |  |  | outside | 1 | 0 | 0 | 0 | 0 | 1 |  |
| llm.example.sa | in-kingdom-llm | SA | in-Kingdom | 1 | 1 | 0 | 1 | 0 | 0 |  |
```

The report works on counts only and never prints detected values, even when
the audit was written with `record_values=True`. It also reads audit files
written before policies existed. In code:

```python
from tabayyan.report import load_audit, render_markdown, summarize

summary = summarize(load_audit("audit.jsonl"))
print(render_markdown(summary))
```

## Limits

- One record is written per text span the Guard inspects, so a chat request
  with several messages produces several records. Counts are records, not
  API calls.
- Detection limits apply: a policy can only act on data the detectors found.
  See the [threat model](threat-model.md).
- The decision is per destination host. Tabayyan cannot see where the provider
  routes or stores data after the call.
