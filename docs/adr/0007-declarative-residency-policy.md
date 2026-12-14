# ADR 0007 — Declarative residency policy

**Status:** Accepted (experimental API)

## Context

The Guard decided "in-Kingdom or not" from the host name: a `.sa` suffix or an
allowlist. That is not evidence. A `.sa` domain can be served from anywhere,
and an endpoint hosted in the Kingdom often has a host that does not end in
`.sa`. The only controls were two flags (`block_categories`,
`block_cross_border`), so a rule such as "health data never leaves, other
personal data may leave redacted, the in-Kingdom endpoint may receive clear
text" could not be expressed, and the audit could not say *why* a call was
allowed or refused.

## Decision

Add an optional, declarative **residency policy** (`tabayyan.policy`):

- **Destinations are declared, not inferred.** Each lists host patterns and
  the jurisdiction the operator asserts, with optional free-text
  `transfer_basis` and `evidence`. Undeclared hosts are outside. The `.sa`
  shortcut is off unless `trust_sa_tld` is set.
- **Ordered rules, first match wins**, each ending in `allow`, `redact` or
  `block`. Conditions cover location, categories, entity types, NDMO
  classification, presence of personal data, and properties of the
  destination.
- **Strict loading.** Unknown keys and values are errors.
- **The decision is recorded.** Audit records gain the policy fingerprint, the
  deciding rule, and the declared destination.
- **Legacy flags compose by restriction.** `block_categories` and
  `block_cross_border` can add a block on top of a policy, never remove one.
- JSON, stdlib only, no network calls; consistent with ADR 0002 and the
  zero-dependency core.

The policy stays out of the top-level `tabayyan` namespace and is marked
experimental until the schema has seen real use.

## Consequences

- The cross-border determination rests on a statement the operator can back
  with a contract or attestation, and the audit names it.
- Tabayyan still does not verify where a host is, and does not judge whether a
  transfer is lawful. Both are stated in the docs and in the report footer.
- `allow` makes it possible to forward personal data unredacted. It is
  explicit, recorded as such, and counted separately in the evidence report.
- First-match-wins is simple to read and audit, at the cost that rule order
  matters. `tabayyan policy` prints the order.
- With no policy configured, behaviour and existing audit fields are
  unchanged.
