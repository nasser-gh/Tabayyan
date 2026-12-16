# Security Policy

Tabayyan is maintained by one person in a personal, community capacity. This
page says which versions get fixes, how to report a problem privately, and
what to expect after you do.

## Supported versions

Tabayyan is pre-1.0 and releases often. Security fixes go into the **latest
release on PyPI** only; older versions are not patched. Check what you run
with `pip show tabayyan` and upgrade before reporting.

## Reporting a vulnerability

Report privately through GitHub: open the repository's **Security** tab and
choose **Report a vulnerability**. Do not open a public issue or pull request
for a security problem.

Include:

- the Tabayyan version and Python version;
- a minimal reproduction, as code or a CLI command;
- what you expected and what happened;
- the impact as you see it.

**Use synthetic data only.** Do not put real personal data in a report, a
reproduction or a screenshot. An identifier that only needs to pass a checksum
can be generated; see `tests/synthetic.py`.

## What to expect

- An acknowledgement within 7 days.
- An assessment, and a fix plan if the report is confirmed, within 30 days.
- A fix in a new release, a CHANGELOG entry, and a GitHub Security Advisory
  for confirmed vulnerabilities. You are credited unless you ask not to be.

These are targets for a project with one maintainer, not a service-level
agreement. Please allow a fix to ship before publishing details.

## What counts as a vulnerability

A vulnerability breaks something Tabayyan says it does. Examples:

- **A leak through redaction.** A value Tabayyan detected is still readable in
  the output: in `mask`, `partial`, `hash` or `tokenize` mode, through the
  middleware, in a tool-call payload, or in the audit log.
- **A bypass of a mitigated evasion.** An identifier in a supported format is
  missed because of invisible characters, bidi controls or digit variants that
  the [threat model](../docs/threat-model.md) lists as mitigated.
- **A weakness in the vault or in hashing.** Recovering originals from an
  encrypted vault without its password, token collisions, or `hash` output that
  is reversible beyond what the documentation states.
- **Network or telemetry in the core.** Any network call or data egress from
  the detection core.
- **Denial of service.** A short input that makes a built-in detector run for
  an unreasonable time (catastrophic backtracking), or a crash on valid `str`
  input.
- **Unsafe file handling.** The CLI or the audit log writing outside the path
  it was given, or creating files others can read when the documentation says
  owner-only.
- **The release pipeline.** Anything that lets someone publish or alter the
  `tabayyan` package on PyPI or the release workflow.

## What does not

These are worth reporting, as ordinary public issues:

- **A missed or wrong detection in a format that is not listed as
  supported.** Tabayyan is a detection aid; detectors have false negatives
  and false positives, and `docs/detectors.md` states the measured rates and
  the known gaps. Names, in particular, are low-recall by design.
- Anything the [threat model](../docs/threat-model.md) marks as out of scope,
  partial or an upstream dependency: prompt injection, OCR and PDF extraction
  quality, confusable letters in free text, very large inputs without
  streaming.
- A slow or unsafe **custom** pattern supplied through `--config`, or the
  behaviour of a third-party plugin. Configuration and plugins are code you
  chose to trust.
- A checksum-valid number that belongs to no real person. Checksums show a
  number is well formed, not that it was issued.

## Design commitments

- **Local-first.** The detection core makes no network calls and runs
  offline or air-gapped.
- **Zero telemetry.** No usage data, no phone-home, no licence check.
- **No core dependencies.** The detection engine depends only on the Python
  standard library. Optional extras are opt-in and kept out of the core.
- **Detection aid, not a compliance guarantee.** Do not rely on Tabayyan as
  the sole control for personal or health data. Validate it against your own
  data and your obligations (PDPL, NDMO, NCA) before operational use.

## Verifying what you install

- The only package published from this repository is
  [`tabayyan`](https://pypi.org/project/tabayyan/) on PyPI. Packages with
  similar names are not maintained, reviewed or endorsed here.
- Releases are built by GitHub Actions from a `v*` tag and published to PyPI
  through trusted publishing (OIDC). The workflow stores no PyPI token.
- Every release has a matching tag and CHANGELOG entry in this repository.
