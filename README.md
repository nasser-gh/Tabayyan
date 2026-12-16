<div align="center">

<img src="docs/assets/brand/tabayyan-lockup.svg" alt="Tabayyan — Saudi-first PII detection &amp; redaction for LLM pipelines" width="540">

<p>
<a href="https://pypi.org/project/tabayyan/"><img src="https://img.shields.io/pypi/v/tabayyan.svg" alt="PyPI"></a>
<a href="https://pypi.org/project/tabayyan/"><img src="https://img.shields.io/pypi/pyversions/tabayyan.svg" alt="Python"></a>
<a href="https://github.com/nasser-gh/tabayyan/actions"><img src="https://github.com/nasser-gh/tabayyan/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache_2.0-blue.svg" alt="License: Apache-2.0"></a>
</p>

<p>
<b><a href="#install">Install</a></b> ·
<a href="#quick-start">Quick start</a> ·
<a href="docs/middleware.md">Middleware &amp; audit</a> ·
<a href="docs/plugins.md">Plugins</a> ·
<a href="docs/api-stability.md">API stability</a> ·
<a href="CHANGELOG.md">Changelog</a>
</p>

<sub><b>16 detectors</b> · <b>240+ tests</b> (property · golden-regression · contract · fuzz) · <b>Python 3.9–3.13</b> · <b>zero-dependency, offline core</b></sub>

</div>

Generic PII libraries target international identifiers and either miss Saudi ones
or flag them with no validation. **Tabayyan** adds first-class Saudi & Arabic
identifier support, backed by real checksums — extensible and production-friendly.

```bash
pip install tabayyan
```

> [!NOTE]
> A detection **aid**, not a compliance guarantee — deploy it as one layer in a
> defense-in-depth strategy, with human review for LOW-confidence findings.
> See [Scope and honest limits](#scope-and-honest-limits).

## How it works

<img src="docs/assets/pipeline.svg" alt="Pipeline: input → Unicode normalization → detection → checksum validation → classification → redact/hash/tokenize → safe output" width="100%">

<sub>**Input** → **Unicode normalization** (strip zero-width/bidi, fold Arabic-Indic & fullwidth digits) → **detection** → **checksum validation** → **classification** (type · confidence · NDMO level) → **redact / hash / tokenize** → **safe output**. Pure-ASCII input is unchanged; matches map back to the original offsets.</sub>

## Before / after

`scan_and_redact(text, "mask")` — detects, then rewrites the original text in place:

<table>
<tr><th align="left">Input</th><th align="left">Output</th></tr>
<tr valign="top">
<td>

```text
المريض محمد بن عبدالله
National ID: 1158813996
Phone: +966512345678
```

</td>
<td>

```text
المريض [ARABIC_NAME]
National ID: [SAUDI_NATIONAL_ID]
Phone: [SAUDI_MOBILE]
```

</td>
</tr>
</table>

## Why Tabayyan?

| Capability | Tabayyan | Generic PII tools |
|---|:---:|:---:|
| Saudi National ID / Iqama | ✅ checksum-validated | ❌ missed / unvalidated |
| Saudi IBAN (mod-97) | ✅ | ⚠️ partial |
| Saudi VAT · CR · passport · National Address | ✅ | ❌ |
| Arabic-Indic digits & Unicode-evasion aware | ✅ normalized | ⚠️ often missed |
| Checksum validation (not just format) | ✅ | ⚠️ rare |
| Offline · zero-dependency core | ✅ | ⚠️ varies |
| LLM guard + PDPL cross-border audit | ✅ | ❌ |
| Homograph / Arabic+Latin lookalike domains | ✅ (opt-in) | ⚠️ rare |

## Typical use cases

| Sector | Example |
|---|---|
| Healthcare | Redact patient identifiers before notes reach an LLM |
| Government | PDPL-aware document processing |
| Banking | Detect Saudi financial identifiers (IBAN, VAT) |
| Insurance | Sanitize claims & customer documents |
| Enterprise AI | Prompt sanitization for LLM apps |

## Works with

**Built-in adapters:** OpenAI · Azure OpenAI · Anthropic · Microsoft Presidio.
Any other stack (FastAPI, LangChain, batch jobs, your own SDK) plugs in via the
provider-agnostic `Guard.protect_messages` / `Guard.wrap` — see
[middleware](docs/middleware.md).

## Examples

[Python API](#quick-start) · [CLI](#cli) · [Middleware & audit](docs/middleware.md) · [Presidio](docs/presidio.md) · [Plugins](docs/plugins.md) · [Playground](#playground-demo-web-ui)

## Playground (demo web UI)

<p align="center">
<img src="docs/assets/playground.svg" alt="Tabayyan Playground — Saudi PII highlighted, classified, and listed as cards, with redaction preview" width="100%">
</p>

Highlight, classify, and redact PII in the browser — public API only, **zero
external calls**. Editor + per-category highlighting, detection cards, JSON view,
redaction preview, synthetic Arabic samples, `.txt` upload, light/dark.

**▶ Run it locally:**

```bash
pip install -e . && pip install -r playground/requirements.txt
uvicorn playground.app:app          # → http://127.0.0.1:8000
```

Details in [playground/README.md](playground/README.md).

## Status

Public release (v0.19.1). The pre-1.0 version numbers track development
milestones — the CHANGELOG documents each. Expect the API to stabilise
toward 1.0. What's covered by versioning and what's still experimental is
spelled out in [docs/api-stability.md](docs/api-stability.md).

## Install

```bash
pip install tabayyan             # core (zero dependencies)
pip install "tabayyan[crypto]"   # + encrypted tokenize vault
pip install "tabayyan[presidio]" # + Microsoft Presidio recognizers
# from source (dev): pip install -e ".[dev]"
```

> [!IMPORTANT]
> **Official distribution.** The only package published from this repository
> is [`tabayyan`](https://pypi.org/project/tabayyan/) on PyPI. Packages with
> similar names are independent forks: they are
> not maintained, reviewed, or endorsed here. They install the same
> `import tabayyan` namespace, so installing one alongside `tabayyan`
> overwrites it. Install only one.

## Quick start

```python
from tabayyan import scan, scan_and_redact, RedactionMode

for m in scan("call +966512345678 — National ID 1010864542 on file"):
    print(m.entity_type.value, m.confidence.value, m.category.value)

# Redact in one step
result = scan_and_redact("National ID 1158813996", RedactionMode.MASK)
print(result.text)  # National ID [SAUDI_NATIONAL_ID]
```

Each result is a `Match` with `entity_type`, `category`, `confidence`
(HIGH / MEDIUM / LOW), character `start`/`end`, the matched `value`, and a
`.redacted()` placeholder.

Prefer the shell? `echo "National ID 1158813996" | tabayyan scan -` — full [CLI](#cli) below.

> **Windows:** if printing Arabic raises `UnicodeEncodeError`, set
> `PYTHONIOENCODING=utf-8` (a console limitation, not the library) — see the
> [FAQ](docs/faq.md).

## CLI

```bash
# detect (table or --json); reads stdin, files, or directories
echo "National ID 1158813996" | tabayyan scan -
tabayyan scan ./docs --json --min-confidence high

# redact: mask | remove | hash | partial
cat note.txt | tabayyan redact - --mode mask
cat note.txt | tabayyan redact - --mode partial --keep-last 4
cat note.txt | tabayyan redact - --mode hash --salt "$SALT"

# CI / pre-commit gate: non-zero exit if anything is found
tabayyan scan ./src --fail-on-find
```

Filters: `--min-confidence {low,medium,high}`, `--only TYPE...`, `--exclude TYPE...`.

## Redaction modes

| Mode | Output for a National ID | Use case |
|------|--------------------------|----------|
| `mask` | `[SAUDI_NATIONAL_ID]` | default; keeps text readable |
| `remove` | *(deleted)* | strip entirely |
| `hash` | `[HASH:f999c93a6934]` | keyed (HMAC), deterministic; correlate without exposing |
| `partial` | `******8153` | keep last N for debugging |

`hash` is HMAC-SHA256 keyed by `--salt` and **requires a non-empty salt** — a
bare digest of a 10-digit identifier is reversible by brute force, so the key
is what makes the token non-reversible. The same value maps to the same token
under a given salt, so you can correlate occurrences without revealing the
value; change the salt to break correlation across datasets. Treat `hash`
output as pseudonymous, not anonymous.

In code:

```python
from tabayyan import scan_and_redact, RedactionMode

result = scan_and_redact(text, RedactionMode.MASK)
print(result.text)   # sanitised
print(result.count)  # entities redacted
print(result.items)  # per-entity mapping
```

## Confidence model

- **HIGH** — passes a published checksum (National ID, Iqama, IBAN, credit card). Very low false-positive rate.
- **MEDIUM** — strong, specific format match with no checksum available (+966 mobile, email).
- **LOW** — format/context only, meaningful false-positive potential (CR, MRN). Confirm before acting.

## Lookalike / homoglyph domains (opt-in)

Beyond PII, Tabayyan can flag domains that impersonate a watchlist using
confusable characters (IDN homograph attacks), mixed scripts (including
Arabic+Latin), or edit-distance typosquats.

```bash
tabayyan domains email.eml --watchlist my-domains.txt
```

```python
from tabayyan.homoglyph import scan_text

scan_text("login at ex\u0430mple.com", ["example.com"])
# -> impersonation (Cyrillic 'a'), target example.com, HIGH
```

This is not in the default PII detector set — construct
`LookalikeDomainDetector(watchlist=...)` or use the `domains` command.

## Benchmarks

Reproducible on a synthetic corpus with hard negatives:

```bash
python benchmarks/run.py --write  # writes benchmarks/RESULTS.md
```

The headline is the false-positive contrast against a naive format-only regex —
checksum validation removes the entire decoy class:

| Entity type | Naive regex FP | Tabayyan FP |
|---|---|---|
| saudi_national_id | 300 | 0 |
| saudi_iqama | 300 | 0 |
| saudi_iban | 300 | 0 |
| credit_card | 300 | 0 |

*(300 invalid-checksum decoys per type. Synthetic data measures detectors
against their design assumptions, not real-world traffic — see the honest
caveat below.)*

The run also reports an **evasion-robustness** section: recall on identifiers
hidden behind zero-width, Arabic-Indic, or fullwidth characters, with the
normalization pre-pass on vs off — recall stays `1.000` normalized and
collapses without it. Full tables in [benchmarks/RESULTS.md](benchmarks/RESULTS.md).

**The harder test.** Those two benchmarks show the detectors meet their own
design assumptions. [benchmarks/REALISTIC.md](benchmarks/REALISTIC.md) asks
what happens in documents shaped like real LLM traffic, with identifiers typed
the way people type them:

| 4,000 synthetic documents, 21 genres | Tabayyan | Naive regex |
|---|---:|---:|
| Values fully protected, all types | 94.7% | 33.8% |
| False positives per 1,000 documents | 8.0 | 32.5 |

Checksum-backed identifiers and emails are fully covered. Arabic names are
covered at 85% overall: about 97% when the name is in the built-in list of
common Saudi names, and about half when it is not. Names in Latin script are
covered at 94%, and at 69% when neither part is in the name list. Dates of
birth are covered when a birth label stands beside them and not otherwise
(82% of those in the corpus). Mobile numbers are at 98%; the rest are nine
digits with no prefix and no phone word beside them. The
report lists every format with its own rate. It is still synthetic, and the
corpus was written by the same project as the detectors.

One test uses data the project did not write: human-annotated Arabic newswire,
where most names are non-Saudi or foreign. There the Arabic name detector
fully covers about one person name in five, and about 92% of what it reports
is a person. See [docs/detectors.md](docs/detectors.md) for the figures and
their limits.

Validators are independently cross-checked: National ID against
[alhazmy13/Saudi-ID-Validator](https://github.com/alhazmy13/Saudi-ID-Validator),
and IBAN + Luhn against python-stdnum plus official card-network test PANs.
See [REFERENCES.md](docs/REFERENCES.md).

## Docker & pre-commit

```bash
# Docker
docker build -t tabayyan:local .
echo "National ID 1158813996" | docker run --rm -i tabayyan:local scan -

# pre-commit: block accidental PII in commits
# add this repo to .pre-commit-config.yaml (see the file in this repo)
```

## Middleware & audit (Azure / OpenAI)

Put a guard in front of your LLM endpoint: redact personal data before it
leaves, and emit an audit trail — including cross-border transfer flagging
(PDPL Art. 29) for endpoints outside the Kingdom.

```python
from tabayyan import Guard, AuditLog, RedactionMode

guard = Guard(in_kingdom_hosts=["llm.myhospital.health.sa"],
              audit=AuditLog(path="audit.jsonl"))
pr = guard.protect("الهوية 1158813996", destination="https://contoso.openai.azure.com")
pr.text                         # redacted before send
pr.audit.cross_border_transfer  # True for external endpoints with personal data
```

Wrap **any** LLM client — OpenAI/Azure or Anthropic, auto-detected — with
`guard.wrap(client, destination=...)`, then call `.create(...)`; PII is redacted
before the request leaves. See [docs/middleware.md](docs/middleware.md).

### Residency policy (experimental)

A `.sa` host name is a convenience, not evidence of where an endpoint is
hosted. Declare your endpoints and rules in a JSON policy instead: which
jurisdiction each endpoint is in, what may go there, and in what form.

```python
from tabayyan import AuditLog, Guard
from tabayyan.policy import ResidencyPolicy

policy = ResidencyPolicy.from_file("examples/residency-policy.json")
guard = Guard(policy=policy, audit=AuditLog(path="audit.jsonl"))

pr = guard.protect("MRN: A1234", destination="https://contoso.openai.azure.com")
pr.blocked            # True: health data may not leave the Kingdom
pr.audit.policy_rule  # "health-stays-in-kingdom"
```

```bash
tabayyan policy examples/residency-policy.json -d api.openai.com   # validate, explain
tabayyan report audit.jsonl                                        # evidence report
```

Pass `guard_response=True` to `guard.wrap(...)` to scan the model's reply as
well: personal data it returns (from a tool result, retrieved documents, or
its own output) is redacted before it reaches the user.

Undeclared hosts fail closed, every decision names the rule and policy version
that made it, and the report is counts only. Tabayyan does not verify where a
host is and does not judge whether a transfer is lawful: both are your
declarations. See [docs/residency-policy.md](docs/residency-policy.md).

## Use it inside Presidio

Already on Microsoft Presidio? Add Tabayyan's validated Saudi/Arabic
recognizers with one import:

```bash
pip install "tabayyan[presidio]"
```

```python
from presidio_analyzer import AnalyzerEngine
from tabayyan.integrations.presidio import register_saudi_recognizers

analyzer = AnalyzerEngine()
register_saudi_recognizers(analyzer)  # SA_NATIONAL_ID, SA_IQAMA, SA_IBAN, ...
```

It complements Presidio (adds what it lacks, no duplication) and is
parity-tested against the standalone engine. See
[docs/presidio.md](docs/presidio.md).

## Optional: a local NER model for names (experimental)

Names with no title, no label and no part in the lexicon are the rules' blind
spot. `pip install "tabayyan[ner]"` adds a detector that runs a NER model
**you supply, from a local directory**. It is off unless you add it, it never
downloads anything, it loads safetensors weights only, and the core stays
free of dependencies.

```python
from tabayyan import DetectionEngine
from tabayyan.detectors import default_detectors
from tabayyan.integrations.ner import NerNameDetector

engine = DetectionEngine([*default_detectors(), NerNameDetector("/models/arabic-ner")])
```

On the realistic benchmark with one Apache-2.0 model, Arabic names went from
84.9% to 96.1% covered, at about 18 documents per second instead of several
thousand, and with 7 false alarms on names per 1,000 documents. That is a
development-set figure from one run. How to prepare a model safely, what was
measured and the limits: [docs/ner.md](docs/ner.md).

## Performance

Single-threaded, default detector set, on synthetic text:

```bash
python benchmarks/perf.py
```

Overlap resolution sorts in O(n log n) and accepts each match with two bisect
lookups; keeping the disjoint set ordered uses `list.insert`, so the worst case
is O(n²) for pathologically dense input (n = matches, not bytes). In practice n
is tiny: a dense 5 MB sample (one entity per ~57 bytes) still scans in under
2 seconds on a typical CPU, and real prose is far sparser. For very large
files, use streaming so memory stays flat:

```bash
tabayyan scan huge.log --stream
```

## Reversible redaction (tokenize)

```python
from tabayyan import scan_and_redact, restore, RedactionMode

r = scan_and_redact("ID 1158813996, again 1158813996", RedactionMode.TOKENIZE)
# "ID <SAUDI_NATIONAL_ID_1>, again <SAUDI_NATIONAL_ID_1>"  (repeats share a token)
assert restore(r.text, r.vault) == "ID 1158813996, again 1158813996"
```

The vault (token → original) is the reversal key — store it as securely as
the source data.

## Extending via config

```json
{ "disable": ["saudi_cr"],
  "custom_detectors": [
    {"label": "employee_id", "pattern": "EMP-\\d{6}",
     "category": "organisation", "confidence": "medium"}] }
```

```bash
tabayyan scan note.txt --config my-config.json
```

See [docs/config.md](docs/config.md), [docs/faq.md](docs/faq.md),
[docs/threat-model.md](docs/threat-model.md), and
[REFERENCES.md](docs/REFERENCES.md) for algorithm provenance.

## Scope and honest limits

Tabayyan is a **detection aid, not a compliance guarantee**.

- Passing a checksum means a value is *structurally valid*, **not** that it was
  ever issued or belongs to a real person.
- The **National ID** validator uses the de-facto community Luhn variant,
  cross-validated against an independent reference (100% agreement on 50k+
  samples) but **not** an authoritative government spec. Confirm before
  production reliance (see docs/REFERENCES.md).
- **Dates of birth** are found only directly after a birth label ("DOB",
  "Date of birth", "تاريخ الميلاد", "مواليد"). A date with no such label is
  not reported, because most dates in business text are not birth dates.
- **Latin-script names** ("Khalid Alotaibi", "Mr. Smith") are found from a
  list of common Saudi and Gulf names, from titles, greetings and labels, and
  from structure ("X bin Y"). A non-Arabic name in running text with no title
  or label ("John Smith called") is not found. See docs/detectors.md.
- **Arabic name** detection is rules plus a list of common Saudi names, not
  ML NER. Names outside the list are found only next to a title, a label or
  a particle (بن, عبد, أبو), or directly beside a listed name. An ordinary
  word directly before a bare family name can be redacted with it. See
  docs/detectors.md.
- **CR** has no public checksum; detection is format + keyword context only.
- **MRN** has no national format; detection is keyword-context only and is
  inherently lower precision. It is still tagged as **health data**, which
  carries the strictest handling obligations under PDPL/NDMO — weight it
  accordingly even at LOW detection confidence.
- **False negatives exist.** Do not make this your sole control for personal
  or health data.

## Project layout

```text
tabayyan/
├── src/tabayyan/   core library (detectors · engine · redaction · middleware) + the `tabayyan` CLI
├── playground/     offline demo web UI
├── docs/           guides, ADRs, threat model, brand
├── examples/       runnable snippets
└── benchmarks/     precision/recall + evasion harness
```

## Roadmap

- **v0.1** — detection core + Saudi/generic detectors + tests.
- **v0.2** — redaction modes (mask/remove/hash/partial) + CLI.
- **v0.3** — homoglyph/lookalike-domain detection, benchmark suite, Docker / pre-commit / PyPI / docs.
- **v0.4** — Arabic name detection, streaming large files, reversible tokenize redaction, JSON config + custom detectors, faster bisect-based overlap resolution, references + FAQ + threat-model docs.
- **v0.5** — middleware + audit (cross-border flagging) and Presidio integration (validated Saudi recognizers).
- **v0.6** — six new Saudi entities (VAT, landline, passport, border/visa, National Address, unified 700); offset-preserving anti-evasion normalization; provider-agnostic adapter layer (OpenAI + Anthropic); NDMO data classification in the audit; password-encrypted tokenize vault; expanded precision/recall + evasion-robustness benchmarks; and security hardening (HMAC-keyed hash, block-path leak fix, timezone-aware audit timestamps).
- **v0.7** — detector plugin system (`register_detector` + opt-in `entry_points` discovery); verification & governance: property-based tests, golden corpus + contract tests, frozen public-API + SemVer/deprecation policy; expanded threat model; scheduled fuzzing; and release-engineering docs (RELEASE, compatibility matrix, ADRs, detector guide).
- **v0.7.1 – v0.7.2** — community-review fixes (README ID checksum + regression test, `keep_last` alias, Windows/Arabic-name docs); richer PyPI metadata.
- **v0.8.0** — Playground demo web UI, README UX overhaul, and the official brand identity.
- **v0.8.1** — security hardening: partial-mode leak fix, tool-call payload scanning, tokenize collision fix, owner-only audit log, CLI exit code on unreadable input.
- **v0.11.0** — grouped-digit detection (mobile, landline, IBAN, National ID written with spaces or dashes), named copyright holder and `NOTICE` file. 0.9.x and 0.10.x are skipped.
- **v0.12.0** — residency policy engine (declared destinations, ordered allow / redact / block rules, audit evidence report) and reply protection (`guard_response`). Both experimental.
- **v0.12.1** — realistic-phrasing benchmark, and five detection defects it exposed fixed (CR labels, labels matching inside words, two name-trigger bugs, VAT mislabelled as a card).
- **v0.13.0** — tamper-evident hash-chained audit log with `tabayyan verify`, five built-in policy presets (baseline, strict, government, health, financial), and credential detection (API keys, tokens, private keys, passwords).
- **v0.14.0** — Saudi name lexicon (Arabic-name coverage 57.5% → 84.1% on the realistic benchmark) and a fix for name triggers firing inside longer words.
- **v0.14.1** — names are no longer half-redacted when the family name is in the name list and the given name is not.
- **v0.15.0** — names in Latin script ("Khalid Alotaibi", "Mr. Smith"): new `latin_name` detector and entity type.
- **v0.16.0** — dates of birth after a birth label, Gregorian and Hijri: new `date_of_birth` detector and entity type.
- **v0.16.1** — more phone layouts and record-number labels; fixes for ordinary words redacted after "medical record" and after role nouns such as "المريض".
- **v0.16.2** — scanning about three times faster, with identical output.
- **v0.19.1** *(current)* — fix for the optional NER detector: neighbouring marked words are reported as one name.
- **v0.19.0** — optional, off-by-default local NER model for Arabic names (`tabayyan[ner]`, experimental): local directory only, safetensors only, core unchanged. Also a rewritten security policy.
- **v0.18.0** — Arabic name lexicon more than doubled, with names from the wider Arab world and two-word given names ("ضيف الله", "علاء الدين").
- **v0.17.1** — Arabic names: fewer wrong detections in running text, after the first test on data the project did not write (human-annotated Arabic newswire). Details in `docs/detectors.md`.
- **v0.17.0** — a National ID or Iqama grouped four-four-two ("1010 8645 42") is found without an ID label, at medium confidence.
- **Toward 1.0** — the verification, API-stability, and governance foundations are in place; 1.0 is a stabilization milestone rather than a feature one.

### After 1.0

A short list of priorities (not a wishlist):

- improved homoglyph / letter-confusable handling in free text;
- additional regional identifiers;
- enterprise integrations;
- performance and streaming improvements;
- optional static typing (mypy) in CI;
- optional prompt-injection heuristics (isolated module);
- a "Trusted by" / adopters showcase — once there are public adopters to name (no placeholder logos until then).

## Contributing

See [CONTRIBUTING.md](.github/CONTRIBUTING.md) and the
[detector guide](docs/detector-guide.md). One hard rule: **synthetic data only —
never** commit real personal data. Releases follow [RELEASE.md](RELEASE.md);
supported environments are listed in [docs/compatibility.md](docs/compatibility.md),
and the design rationale lives in the [ADRs](docs/adr/README.md).

## Security

Found a vulnerability? Report it privately, not in a public issue. The
[security policy](.github/SECURITY.md) explains how, what to expect, and what
counts as a vulnerability. Use synthetic data only in any report.

## License

[Apache-2.0](LICENSE). Copyright 2026 Nasser AlGhamdi and Tabayyan contributors.
Redistributions and forks must keep the attribution in [NOTICE](NOTICE).
