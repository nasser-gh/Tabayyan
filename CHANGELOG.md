# Changelog

## Unreleased

## 0.19.1
A fix for the optional NER detector. The core is unchanged.

- **NER detector:** marks on neighbouring words are reported as one name.
  A model can mark the two words of a name separately; they came back as two
  matches. Both were covered, so nothing was exposed, but the name was split.

## 0.19.0
New, optional and off by default: a local NER model for Arabic names.

- **`tabayyan[ner]` (experimental, ADR 0008).** `NerNameDetector` in
  `tabayyan.integrations.ner` adds a statistical model for names the rules
  cannot reach. You construct it with a local model directory and pass it to
  the engine. Default behaviour, dependencies and published figures are
  unchanged.
- **Local and restricted by construction:** a directory on disk only, no
  download and no model name; `model.safetensors` only, pickle-format weights
  are refused; no code shipped with a model is run. A test loads and runs a
  model with the network cut.
- **The model proposes, rules dispose:** output is cut down to Arabic-script
  words and trimmed; a model span that overlaps a rule span is reported as
  one match covering both; matches are LOW confidence and marked as
  model-produced.
- **Measured** with one Apache-2.0 model on the realistic benchmark: Arabic
  names 84.9% to 96.1%, names outside the lexicon 48.9% to 88.4%, 7.2 false
  alarms on names per 1,000 documents, about 18 documents per second against
  several thousand for the core. A development-set figure from one run; see
  `docs/ner.md`.
- The core imports none of the inference libraries; a test enforces it.
- **Security policy** rewritten (`.github/SECURITY.md`): supported versions,
  private reporting, response targets, and what does and does not count as a
  vulnerability. Documentation only.

## 0.18.0
Arabic names: a larger lexicon, covering names from the wider Arab world.

- **Lexicon:** about 575 words to about 1,370. Added given names and families
  common in Egypt, the Levant, Iraq, the Gulf states, Yemen and the Maghreb.
  Written from general knowledge of Arabic names; nothing was copied from a
  dataset. Names that are also ordinary words ("خيري", "حلمي", "التونسي",
  "حداد") are in the ambiguous lists and never count alone.
- **Two-word given names:** "ضيف الله", "عطا الله", "علاء الدين", "نور الدين"
  and the like are read as one given name. Pairs that are also sentences or
  sayings ("حمد الله", "عماد الدين") are left out.
- **Independent test** (held-out part of CLEANANERCorp, 897 person names):
  names fully covered 15.8% to 20.8%; detections that point at a person 92.7%
  to 91.8% (wrong detections 15 to 21). Most remaining misses are foreign
  names written in Arabic letters.
- Realistic benchmark unchanged: Arabic names 84.9%, all types 94.7%, false
  positives 8.0 per 1,000 documents. The benchmark's held-out names are still
  kept out of the lexicon, so its figures do not move with the lexicon.

## 0.17.1
Arabic names: fewer wrong detections in running text, found by the first test
on data the project did not write.

- **Independent test.** The Arabic name detector was scored on CLEANANERCorp,
  human-annotated Arabic newswire. On the held-out part (897 person names)
  0.17.0 fully covered 17.1% of names, and 85.1% of its detections pointed at
  a person. The benchmark's 85% coverage is for Saudi names in business text
  written by the project; general news is a different and much harder case.
  Details and caveats in `docs/detectors.md`.
- **Fixed, wrong detections:** lineage and kunya particles matched inside
  longer words ("تبنت", "المعبد") or as ordinary words ("ابن عمه", "أمير أم
  وزير"); "باسم" and "اسمها" without a colon captured organisations and verbs
  ("المتحدث باسم الجيش"); a title followed by a description ("السيدة
  الأولى"); places and institutions named after people ("مركز الملك ... بن
  ..."); sentence words swallowed after a name ("أم مرزوق راجعت الفرع").
- **Fixed, missed names:** a label hidden behind a rejected one
  ("بيانات الموظف" then "الاسم: ..."); "عبد الله" cut to "عبد"; a second
  person after a joined conjunction ("... ويوسف حسن رستم").
- **Result on the held-out part:** detections that point at a person 85.1% to
  92.7% (wrong detections 34 to 15); names fully covered 17.1% to 15.8%.
- **Cost.** A kunya with a name outside the lexicon is no longer found in
  running text ("كلم أم غازي"), only after a label, at the start of a field or
  after a word for a person. After a role word with no colon, a name outside
  the lexicon is taken only when it has the shape of a name.
- Realistic benchmark: Arabic names 84.6% to 84.9%, all types 94.6% to 94.7%,
  false positives unchanged at 8.0 per 1,000 documents.

## 0.17.0
One change to default behaviour: a National ID written four-four-two is found
without a label.

- **Grouped National ID without a label:** an ID or Iqama written four-four-two
  ("1010 8645 42", "1010-8645-42") is now found with no ID label beside it,
  at MEDIUM confidence. With a label it stays HIGH. Other groupings still
  need a label. The layout was chosen because nothing else common is written
  that way: 440,000 generated lines of timestamps, dates, phone numbers of
  several countries, card numbers, IBANs and amounts produced no detection.
  **Trade-off:** a number that is not an ID but is written four-four-two is
  reported about one time in fifty. `--min-confidence high` leaves these out.
  On the realistic benchmark National ID goes from 96.4% to 100% and Iqama
  stays at 100%, with false positives unchanged at 8.0 per 1,000 documents.

## 0.16.2
Performance only. What is detected does not change.

- **Speed:** scanning is about three times faster, with no change in what is
  detected. On one machine, single-threaded: `benchmarks/perf.py` goes from
  0.6 to 1.7 MB/s, long Arabic text from 0.2 to 0.8 MB/s, source code from
  0.6 to 2.2 MB/s, and many short documents from 0.33 to 0.57 MB/s. Where the
  time went:
  - Normalization looked at every character in Python, even in plain ASCII.
    It now decides from the distinct characters of the text whether anything
    needs changing, and copies untouched stretches whole.
  - Labels were searched with the regex engine's IGNORECASE mode, which is
    about nine times slower than a plain search. They are now searched in a
    lower-cased copy of the text, with a fallback where lower-casing would
    not be equivalent.
  - The credential pattern tried every word as a possible label prefix.
  - The Arabic name detector compared each name with every name already
    found, which was quadratic in one long document.
  - Each Saudi detector re-translated Arabic-Indic digits the engine had
    already folded.
  The output was compared with the previous version on 34,790 texts,
  including evasion-style input (invisible characters, fullwidth digits,
  changed case), and is identical. The fast paths are also tested against
  plain reference implementations on arbitrary input.
- `Normalized.unchanged` says whether normalization altered the text.

## 0.16.1
More phone layouts and labels, and three false positives fixed. One of the
fixes narrows what is reported as an Arabic name after a role noun.

- **Phone layouts:** mobile numbers are now found with the country code in
  parentheses ("(+966) 50 123 4567"), with dots ("050.123.4567"), and with an
  area-code style prefix ("(050) 123 4567"); landlines likewise
  ("(011) 574 0595"). A dotted number that is a slice of a longer one
  ("1.050.123.4567") is left alone.
- **Mobile with no prefix:** nine digits starting with 5 ("597441586") are
  reported, at LOW confidence, only when a phone word comes just before them
  with no other number in between ("mobile", "جوال", "واتساب", "call").
  Without such a word they are still not reported.
- **Grouped IDs:** the label that allows a grouped National ID now also
  matches `national_id`, "ID number" and "NID".
- **Record numbers:** "ملف المريض رقم ...", "patient file no." and "patient
  record number" are recognised. "File No." alone is not.
- **Fix, affects 0.16.0 and earlier:** the record-number detector redacted
  the word after its label when no number followed: "the medical record
  shows improvement" lost "shows", "MRN pending review" lost "pending". A
  record number must now contain a digit.
- **Fix, affects 0.16.0 and earlier:** a role noun with no colon redacted
  whatever came next as a name: "المريض جاهز للخروج" lost "جاهز", "المراجعة
  تبين النتائج" lost "تبين النتائج". After "المريض", "المراجع", "الموظف" and
  "الطبيب" a name is now reported only if one of the following words is a
  known name or a name particle, or the role is written as a label
  ("المريض: ...", "اسم المريض ..."). **Trade-off:** an unknown name straight
  after a bare role noun ("المريض هذال الغشام") is no longer found. On the
  realistic benchmark this lowers Arabic-name coverage from 86.2% to 84.6%
  (held-out names 55.8% to 48.2%). The benchmark has no sentences of the
  first kind, so it shows the cost of this fix and not its benefit.
- **Fix, affects 0.16.0 and earlier:** the digit alphabet "0123456789", common
  in source code, was reported as a landline.
- Benchmark after these changes: 94.2% of all values (was 92.1%), mobile
  97.9% (was 90.1%), landline 100% (was 91.3%), record numbers 94.0% (was
  86.5%), National ID 96.4% (was 94.3%). False positives unchanged at 8.0 per
  1,000 documents. The layouts added here are ones the benchmark already
  listed as missed, so part of this gain is the detectors catching up with
  their own test.

## 0.16.0
One new detector, on by default. It changes default behaviour: labelled dates
of birth are now redacted.

- **Dates of birth:** a new detector, `date_of_birth`, on by default, with a
  new entity type of the same name (PERSON category). It reports the date
  that directly follows a birth label ("DOB", "Date of birth", "born on",
  "تاريخ الميلاد", "مواليد"), Gregorian or Hijri, numeric or with month
  names, in Latin or Arabic-Indic digits. Full dates are MEDIUM confidence; a
  year alone or a two-digit year is LOW. Other dates are left alone:
  "DOB 1985-03-12. Admitted 2026-01-05." loses only the first. **Behaviour
  change:** labelled birth dates are now redacted. **Not found, by design:**
  a date with no birth label beside it.
- **Benchmark, numbers not comparable with 0.15.0:** dates of birth are now a
  supported type, and five templates were added, three with less usual birth
  labels and two with unlabelled birth dates that the detector cannot find.
  Adding templates reshuffles the whole corpus, so every rate moved by
  sampling noise: Arabic names read 86.2% (were 87.1%) and Latin-script names
  93.7% (were 95.3%) with no change to those detectors. On the 0.15.0 corpus
  the same code scores 93.7% of all values against 89.1% before. On the new
  corpus the figure is 92.1%, with dates of birth at 82.0% (100% labelled, 0%
  unlabelled) and 8.0 false positives per 1,000 documents.

## 0.15.0
One new detector, on by default. It changes default behaviour: names in Latin
script are now redacted.

- **Names in Latin script:** a new detector, `latin_name`, on by default, with
  a new entity type of the same name (PERSON category, LOW confidence). It
  finds "Khalid Alotaibi", "MOHAMMED AL-QAHTANI", "Mohammed bin Salman Al
  Dosari" from a list of common Saudi and Gulf names that tolerates the usual
  spelling variants, and any name after a title, a greeting or a label
  ("Mr. Smith", "Dear John,", "Patient Name: Priya Nair"). On the realistic
  benchmark Latin-script names go from 0% to 95.3% (100% for names in the
  list, 76.1% for held-out names outside it), and coverage of all types from
  81.8% to 89.1%. False positives are unchanged at 9.0 per 1,000 documents.
  Organisations, places and royal titles are left alone ("Al Rajhi Bank",
  "King Fahd Road"). **Behaviour change:** English text now has names
  redacted that were left visible before; disable the detector by name to
  keep the old behaviour. Scanning is about 10 to 15% slower on Latin-script
  text. Not found: a non-Arabic name with no title or label ("John Smith
  called"). Rules, limits and a hand-labelled check are in
  `docs/detectors.md`.
- **Benchmark:** Latin-script names are now a supported type, rendered in
  several spellings and four family-name styles, with their own held-out
  list. The naive-regex baseline for supported types moves from 41.1% to
  37.8% for that reason only.

## 0.14.1
- **Half-redacted names:** when the family name is in the name list and the
  given name is not ("مرزوق القرني", "ثامر فلاح الزهراني"), the detector used
  to cover only the family name and leave the given name visible. It now looks
  back from an unambiguous family name and takes up to two unknown words
  before it as given names. On the realistic benchmark partly covered names
  drop from 41 to 2, and Arabic-name coverage goes from 84.1% to 87.1%. False
  positives are unchanged. Verbs, titles, prepositions and common nouns
  ("كلمت القحطاني", "ملف القحطاني") are not taken. **Trade-off:** an
  ordinary word outside those lists that sits directly before a bare family
  name ("بضاعة الدوسري") is redacted together with it. See
  `docs/detectors.md`.

## 0.14.0
One addition and two fixes. The addition changes default behaviour: more text
is redacted as `arabic_name` than before.

- **Saudi name lexicon:** the Arabic name detector now also recognises names
  from a built-in list of common Saudi given and family names, without needing
  a title, a label or a particle. On the realistic benchmark Arabic-name
  coverage goes from 57.5% to 84.1% (97.6% for names in the list, 53.7% for
  names outside it, which the benchmark now reports separately), and coverage
  of supported types from 87.0% to 92.7%. False positives are unchanged at
  9.0 per 1,000 documents. Words that are both names and ordinary words
  ("عمر", "سارة", "الشهري") count only next to other evidence, and nothing is
  reported after an organisation, place or royal-title word. Matches stay
  LOW confidence. **Behaviour change:** more text is redacted as
  `arabic_name` than before. Known gap: when only the family name is in the
  list, the given name beside it stays visible. Rules, limits and a
  hand-labelled check on real newswire are in `docs/detectors.md`.
- **Fix, affects 0.12.1 and earlier:** name titles and labels matched inside
  longer words and redacted the words after them. "السيدات والسادة الكرام",
  "الدكتوراه في الهندسة" and "إسماعيل اتصل" each lost ordinary text. Titles
  and labels now match whole words only.
- **Fix:** a name found through a title, label or particle no longer takes in
  a following verb or conjoined word ("خالد أبو إسماعيل اتصل",
  "باسم ماجد والآيبان"), or a non-name word in front of an "عبد..." name
  ("تحويل عبدالله الغشام").

## 0.13.0
Three additions. One changes default behaviour: credentials are now detected
and redacted unless the `secret` detector is disabled.

- **Credential detection:** a new default detector for API keys, tokens,
  private keys and passwords, reported as entity type `credential` in the new
  category `credential` (classified Confidential, not personal data).
  Recognisable formats (AWS, GitHub, GitLab, Slack, Google, Stripe, `sk-…`
  keys, JWTs, PEM private-key blocks, `Authorization: Bearer`, passwords in a
  URL) are MEDIUM; labelled assignments such as `password = …` and
  `كلمة المرور: …` are LOW and skip prose, placeholders and code references.
  The redacted text names the kind (`[GITHUB_TOKEN]`). Unlabelled random
  strings are deliberately not detected. **Behaviour change:** text that
  contains a credential is now redacted by default; disable with
  `"disable": ["secret"]`. Also: `scheme://user:password@host` is no longer
  read as an email address.
- **Policy presets (experimental):** five built-in starting points,
  `baseline`, `strict`, `government`, `health` and `financial`, loaded with
  `ResidencyPolicy.from_preset(name, destinations=[...])`. `tabayyan policy
  --list-presets`, `--preset NAME` and `--preset NAME --init` list them, show
  their rules and print a starter file. Presets declare no endpoints and never
  forward detected data in the clear. Policies also accept an optional
  `description`. Fingerprints of existing policies are unchanged.
- **Tamper-evident audit (experimental):** `AuditLog(chain=True)` writes a
  hash chain: each record carries a sequence number and the hash of the one
  before it. `tabayyan verify audit.jsonl` (or `tabayyan.audit_chain.verify`)
  reports the first edited, removed, inserted or reordered record. With
  `chain_key=` the chain is an HMAC that cannot be recomputed without the
  key. `AuditLog.head` and `--expect-head` make truncation detectable against
  a hash stored elsewhere. Unchained logs are unchanged.

## 0.12.1
Detection fixes and a new benchmark. No API changes.

- **Fixes found by the realistic benchmark.** Five defects, each with a
  regression test (`tests/test_benchmark_findings.py`):
  - CR: the usual written form "السجل التجاري" (with the article) was not
    recognised as a label, so most labelled CR numbers were missed.
  - CR and VAT: short labels matched inside unrelated words ("ست" in
    "استلام", "cr" in "description", "vat" in "private"), flagging order
    numbers and other digits.
  - Names: "د." fired at the end of any word ending in د before a full stop
    ("أحد."), redacting ordinary text as a name.
  - Names: feminine role words ("اسم المريضة") were captured as the name
    itself; "اسم" now takes its prefixes and suffixes ("باسم", "اسمي")
    explicitly and no longer matches inside longer words such as "قاسم".
  - VAT: a labelled tax number that also passes the Luhn check was labelled a
    credit card.

  On the realistic benchmark, false positives fell from 50.0 to 8.5 per 1,000
  documents, precision rose from 96.4% to 99.4%, and coverage of supported
  types from 84.8% to 87.0% (CR 55% to 100%). These defects were found with
  that corpus, so the gain on it overstates the gain on unseen text.
- **Benchmark (realistic phrasing):** new `benchmarks/realistic.py` and
  `benchmarks/REALISTIC.md`. 4,000 synthetic documents in 21 genres with
  identifiers written the way people type them and ordinary numbers mixed in,
  scoring coverage, partial exposure, false positives and over-capture in the
  same text, with per-format tables and examples of misses. Headline on
  supported types: about 85% of values fully protected, well below the
  near-perfect scores of the existing decoy and noise benchmarks. A reduced
  sample runs in the test suite as a regression gate. No detector changes in
  this entry.

## 0.12.0
Two additions, both opt-in and both experimental (see
[docs/api-stability.md](docs/api-stability.md)). For existing code that
does not pass `policy=` or `guard_response=`, behaviour is the same with two
visible differences: audit records carry new fields (`direction`, and the
policy fields as `null`), and a malformed destination URL is now treated as
not in-Kingdom instead of raising.

- **Reply protection (experimental):** the Guard can now check what the model
  sends back. `Guard.protect_response(text)` scans reply text, and
  `Guard.wrap(..., guard_response=True)` applies it to OpenAI- and
  Anthropic-shaped responses (verified against the real SDK response types).
  New findings in a reply are masked even in tokenize mode, a reply is never
  flagged as a cross-border transfer, and a blocked reply raises
  `PermissionError`. `guard_response=True` with `stream=True` raises
  `ValueError` before the call instead of passing an unchecked reply through.
  `AuditRecord` gains `direction` (`request` / `response`). Residency policies
  gain `response_action` and a `direction` rule condition; rules without it
  stay request-only. The evidence report counts checked replies.
- **Residency policy engine (experimental):** `Guard(policy=...)` accepts a
  declarative `tabayyan.policy.ResidencyPolicy` loaded from JSON. Endpoints
  are declared with their jurisdiction instead of being inferred from a `.sa`
  host name, ordered rules decide `allow` / `redact` / `block` on location,
  data category, entity type, NDMO classification and transfer basis, and
  undeclared hosts fail closed. Audit records gain `policy_id`, `policy_rule`,
  `destination_name`, `destination_jurisdiction`, `known_destination` and
  `transfer_basis`. New commands: `tabayyan policy FILE` (validate, explain a
  destination) and `tabayyan report AUDIT.jsonl` (evidence report, counts
  only). Behaviour without a policy is unchanged. See
  [docs/residency-policy.md](docs/residency-policy.md) and ADR 0007.

## 0.11.0
Version numbers 0.9.x and 0.10.x are intentionally skipped, so that releases
of `tabayyan` cannot be confused with unofficial packages that used those
numbers. Nothing was published from this repository under them.

- **Detection (grouped digits):** identifiers written in groups are now
  detected. Mobile and landline numbers accept spaces or dashes
  (`050 123 4567`, `+966-50-123-4567`, `+966 (0)50 ...`); IBANs accept dashes
  as well as spaces (a dashed IBAN was previously mis-read as a partial card
  number, leaking its first and last characters); a grouped National ID /
  Iqama (`1010 8645 42`) is detected when an ID label is nearby. Mixed
  separators and non-phone layouts are rejected to protect precision. For
  phones the match `value` is now the compact form. See
  [docs/detectors.md](docs/detectors.md#grouped-digits) for the limits.
- **Attribution:** named the copyright holder in `LICENSE`, added a `NOTICE`
  file (shipped in the wheel and sdist), set `authors` / `maintainers` in the
  package metadata, and added an "Official distribution" note to both READMEs
  clarifying that `tabayyan` is the only package published from this
  repository.
- **README polish (scannability):** added compact **Typical use cases** and
  **Examples** nav sections, a **Project layout** tree, and a "▶ Run it locally"
  Playground CTA; tightened the "Works with" section to a one-liner; surfaced a
  one-line CLI example in Quick start; trimmed duplicated "offline" phrasing;
  refreshed the roadmap to v0.8.0; and noted a post-1.0 "Trusted by" section
  (no placeholder logos). Verified all links/anchors and code snippets.
- **Official brand identity:** adopted the Tabayyan brand kit (from a Claude
  Design handoff) — glyph (scan dots echoing ت + a redacted-document mark),
  gradient app icon, ink icon, and the horizontal lockup — under
  `docs/assets/brand/` with a favicon PNG set. The README header now uses the
  official **lockup** (replacing the improvised banner); the Playground gains a
  favicon and the brand icon in its header; the docs site (mkdocs) gets the
  glyph logo + favicon; and a new `docs/brand.md` documents assets, palette
  (`#0f766e`→`#0e7490`, ink `#0f172a`), type (Sora / Noto Kufi Arabic), and
  usage. Committed SVGs use a system-sans fallback so they render without web
  fonts.

## 0.8.1
Security hardening. Upgrade recommended for anyone using `partial` mode,
tool/function calling, or the CLI as a CI gate.

- **Fix (leak, partial mode):** a value no longer than `keep_last` was returned
  unredacted (`MRN: 4821` came back as-is with the default `keep_last=4`).
  Partial mode now fails closed and masks the whole value.
- **Fix (unscanned content):** `protect_messages()` now redacts OpenAI
  `tool_calls` / legacy `function_call` arguments and Anthropic `tool_use`
  input and `tool_result` content. These previously left the guard untouched.
- **Fix (tokenize):** a generated token can no longer collide with a literal
  such as `<SAUDI_NATIONAL_ID_1>` already present in the input, which made
  `restore()` inject a detected value into text the author wrote.
- **Fix (audit log):** the JSONL audit file is created owner-only (0600) and
  writes are serialized within a process.
- **Fix (CLI):** a missing or unreadable path now exits `2` instead of `0`, so
  a CI / pre-commit gate that scanned nothing cannot look like a clean pass.
- **Fix (streaming):** `scan_file()` no longer drops the `label` of custom
  detector matches.

## 0.8.0
- **Playground (demo web UI):** a new `playground/` FastAPI app — a lightweight,
  fully-offline demo that lets anyone try Tabayyan in the browser (highlighted
  detections, confidence/category cards, JSON view, redaction preview, synthetic
  Arabic samples, `.txt` upload, light/dark themes). It's an **external
  consumer** — imports only the public API, duplicates no logic, and ships
  separately from the zero-dependency core. No external calls/CDNs/telemetry.
- **README redesign (UX):** a centered, product-grade header — SVG banner
  (`docs/assets/banner.svg`), centered badges (PyPI/Python/tests/license), an
  emoji nav row, and a one-line metrics strip — followed by a Mermaid pipeline
  diagram, a before/after example, a capability-comparison table, a "Works
  with" section, and a `> [!NOTE]` scope callout. A first-time visitor grasps
  the value, the differentiator, and how to start in seconds. Metrics are
  verified, not aspirational; integrations list only what actually exists
  (built-in OpenAI/Azure/Anthropic/Presidio + the provider-agnostic building
  block) — no invented screenshots, demos, or integrations.

## 0.7.2
- **Packaging:** richer PyPI listing — added project URLs (Documentation,
  Changelog, Source alongside Homepage/Issues) and classifiers (explicit
  Python 3.9–3.13, `OS Independent`, `Natural Language :: Arabic`/`English`,
  `Text Processing :: Linguistic`); Development Status bumped `Alpha → Beta`.
  No code changes.

## 0.7.1
Thanks to **Ali .Z** for the thorough 0.7.0 hands-on review (Windows 11 /
Python 3.12) that surfaced all of the following.

- **Fix (docs):** the README quick-start used National ID `1010864543`, which
  fails the checksum and was therefore not detected — replaced with a valid
  `1010864542`. New `tests/test_readme_examples.py` asserts every `National ID`
  example in the README passes the checksum and is detected, so this can't
  recur. (#22)
- **DX:** `redact()` / `scan_and_redact()` now accept `keep_last` as an alias
  for `partial_keep_last`, matching the CLI's `--keep-last`. (#23)
- **Docs:** FAQ entries for Windows console encoding
  (`PYTHONIOENCODING=utf-8`, #24) and for when Arabic names are/aren't detected
  (trigger/particle examples, #25).

## 0.7.0
- **Release engineering & governance docs:** `RELEASE.md` (reproducible release
  checklist + trusted-publishing flow), `docs/compatibility.md` (supported
  Python/OS/extras matrix), `docs/adr/` (six Architecture Decision Records —
  normalize-before-detect, single-package, opt-in plugins, API-stability,
  Unicode philosophy, detector/validator split), `docs/detector-guide.md`
  (contributor design guide), and a post-1.0 roadmap in the README.
- **Scheduled fuzzing:** a coverage-guided fuzz target (`fuzz/fuzz_pipeline.py`,
  Atheris) drives the full pipeline — normalize → scan → redact — asserting the
  same invariants as the property tests. It is meant to run **weekly and
  non-blocking**, never on PRs; if Atheris can't be installed the job skips
  rather than adding a fallback fuzzer, and slow inputs are observations, not
  failures. The workflow ships as `fuzz/scheduled-fuzz.yml.example` — copy it to
  `.github/workflows/` to enable. Ships a curated `fuzz/seeds/` corpus (zero-width,
  bidi, mixed-script, Arabic-Indic/fullwidth digits, malformed UTF-8, long
  numeric/whitespace runs, placeholder-collision), a dependency-free
  `python -m fuzz.replay` repro tool, and a `test_fuzz_smoke.py` that runs the
  invariants over the seeds in normal CI.
- **Threat model expanded:** `docs/threat-model.md` now uses non-absolute
  wording ("substantially mitigated for supported rules"), separates upstream
  dependencies (OCR, PDF extraction) from out-of-scope concerns (prompt
  injection/jailbreak), calls out Unicode letter-confusables as ⚠ partial
  (folded for domains, not free text), and adds sections on encoding
  assumptions, resource exhaustion, and regex (ReDoS) safety — plus a threat
  summary table and an explicit "Security guarantees & non-goals" section.
- **Docs consistency:** the README performance section and roadmap no longer
  claim the overlap resolver is O(n log n); they now match the engine docstring
  (sort is O(n log n), worst case O(n²) via `list.insert`). The historical
  v0.4.0 changelog note is annotated with the correction. Code is the reference.
- **Detector plugin system:** extend the engine without touching the core.
  `register_detector()` (instance or `@register_detector` class decorator) adds
  a detector to the default set; `discover_plugins()` loads detectors a package
  advertises under the `tabayyan.detectors` entry-point group. Discovery is
  opt-in — third-party code runs only when you call it, not on import. New
  `docs/plugins.md`; plugins inherit the existing contract tests.
- **API stability & versioning policy:** new `docs/api-stability.md` defines the
  SemVer rules, what counts as a breaking change, the Stable / Experimental /
  Internal surface, and the deprecation policy. `tests/test_public_api.py`
  freezes the Stable export set and key signatures so an accidental
  removal/rename of a public symbol fails CI.
- **Golden corpus + contract tests:** a version-controlled synthetic corpus
  (`tests/golden/detections.json`, regenerated via `python -m
  tests.golden._generate`) locks the engine's exact detections (type, value,
  span) per case, so any unintended detection drift fails CI. New contract
  tests hold **every** detector in the default set to the same invariants —
  valid in-bounds spans, proper enum types, determinism, and no crash on
  arbitrary Unicode (Hypothesis-fuzzed) — so third-party detectors inherit the
  same bar.
- **Property-based tests (Hypothesis):** new `tests/test_properties.py` asserts
  input-agnostic invariants — normalization is idempotent and ASCII-identity,
  offset back-maps stay in bounds, checksum check-digits round-trip (and reject
  every wrong digit), and tokenize→restore is lossless. Part of the v1.0
  hardening track. `hypothesis` added to the dev extra.

## 0.6.0
- **Benchmark expansion:** `benchmarks/run.py` now measures the new Saudi
  entities (landline, VAT, passport, border, National Address, unified 700),
  each with hard negatives that probe the keyword-context gate (valid format,
  no context → must not match), plus a new **evasion-robustness** section
  reporting recall on zero-width / Arabic-Indic / fullwidth-obfuscated
  identifiers with normalization on vs off. The expanded run surfaced and fixed
  a real precision leak: the unified-number `700` context trigger now uses
  `\b700\b` so a `700` digit-substring inside a candidate no longer self-gates.
- **Encrypted vault:** the tokenize vault (token → original — the reversal
  key) can now be persisted password-encrypted via `tabayyan.vault`
  (`save_vault`/`load_vault`, `encrypt_vault`/`decrypt_vault`). Uses the vetted
  `cryptography` library (Fernet + PBKDF2-HMAC-SHA256, 600k iterations) — no
  home-rolled crypto — behind the optional `tabayyan[crypto]` extra, so the
  detection core stays zero-dependency. Files are written `0600`; wrong
  password or tampering raises a clear error.
- **NDMO data classification:** every audit record now carries
  `data_classification` (the highest NDMO sensitivity level among detected
  entities — health → secret, most PII → confidential, org/network → public)
  and a `classification_summary` (level → count). New `tabayyan.ndmo` module
  with `Classification`, `classify()`, `classification_summary()`, and an
  overridable `CATEGORY_CLASSIFICATION` map. Complements the PDPL cross-border
  evidence trail.
- **Provider adapters — one guard, every SDK:** new `Guard.wrap(client,
  provider="auto")` gives a uniform `create(**kwargs)` entry point across LLM
  SDKs, with built-in OpenAI/Azure and **Anthropic** adapters (Anthropic also
  redacts the `system` prompt) and tokenize-restore on responses. Auto-detects
  the provider by client shape; extend to any SDK via
  `tabayyan.providers.register_adapter`. `guard_openai()` is now a deprecated
  alias of `wrap(..., provider="openai")` (still works, warns).
- **Anti-evasion normalization:** an offset-preserving pre-pass
  (`normalize.py`) now runs in the engine before detection — it strips
  zero-width/bidi format characters (Unicode Cf) and folds Arabic-Indic,
  Persian and fullwidth digits (plus per-character NFKC) so evasion via
  invisible or look-alike characters is defeated for **all** detectors, not
  just the Saudi ones. Matches are projected back onto original offsets, so
  redaction still rewrites the real span (invisibles included). Pure-ASCII
  input is unchanged. Opt out with `DetectionEngine(normalize_input=False)`.
- **New Saudi entities:** landline (`+966 1X`), VAT/tax number (ZATCA TRN,
  context-gated), passport, border/visa number, National Address short code,
  and unified establishment number (700) — each format-only and, where
  ambiguous, gated on a keyword context like CR/MRN. Presidio recognizers
  (`SA_VAT`, `SA_PASSPORT`, `SA_BORDER_NUMBER`, `SA_NATIONAL_ADDRESS`,
  `SA_UNIFIED_NUMBER`) added alongside.
- **Security:** `hash` redaction now uses HMAC-SHA256 (keyed) instead of a
  bare `salt||value` digest, and **requires a non-empty salt**. Short
  identifiers (e.g. a 10-digit National ID) were otherwise reversible by
  brute force from the token. CLI exits with a clear error if `--salt` is
  missing in hash mode.
- **Security:** `Guard.protect()` no longer returns the raw original text on a
  blocked call — the returned `text` is MASK-redacted so a caller that
  mistakenly forwards it cannot leak PII.
- **Fix:** audit `timestamp` is now a timezone-aware UTC ISO-8601 value
  (`datetime.now(timezone.utc)`); removed dead `%z`-fallback code.
- **Detection:** Saudi mobile detector now also matches the `00966`
  international prefix.
- Corrected the engine's overlap-resolution complexity note (worst case is
  O(n²) via list.insert, not O(n log n)).

## 0.5.1
- **Fix:** Arabic comma (U+060C) and other Arabic punctuation no longer
  corrupt Arabic-name tokenization (tightened the letter range).
- **Fix:** tokenize/restore now reproduces the original span exactly,
  including Arabic-Indic digits (vault stores the source span, not the
  normalized value).
- **Middleware hardening:** `protect_messages()` building block; handles
  multimodal/list content, system/tool roles, and streaming (request
  redacted, stream passed through). Honest 'reference adapter' disclaimer.
- **Recall benchmark** (`benchmarks/recall.py`): recall under formatting
  noise + an honest context-free section exposing heuristic limits.
- **Arabic README**, before/after showcase, and an interactive notebook.
- Broadened MRN trigger phrasing (recall 0.69 -> 1.0 with context).

## 0.5.0
- **Middleware + audit** (`Guard`, `AuditLog`): scan -> redact/block -> audit
  before a prompt leaves for an LLM endpoint. Cross-border transfer flagging
  (PDPL Art. 29), category-aware blocking, JSONL audit (values withheld by
  default), and a duck-typed OpenAI/Azure wrapper with tokenize-restore.
- **Presidio integration** (`tabayyan[presidio]`): validated Saudi/Arabic
  recognizers (SA_NATIONAL_ID, SA_IQAMA, SA_IBAN, SA_CR, SA_PHONE_NUMBER,
  MEDICAL_RECORD_NUMBER, PERSON, lookalike domains). Complements Presidio;
  parity-tested against the standalone engine. Runtime core stays zero-dep.
- Name detector: added field-label stopwords (الهوية، الآيبان، …) for tighter
  boundaries in record-style text.

## 0.4.2
- **IBAN & Luhn cross-validation**: differential tests against
  `python-stdnum` (dev-only oracle) — Luhn over 20k random samples, IBAN
  over 12k generated Saudi IBANs + mutations.
- **Golden vectors**: official card-network test PANs (Visa, Mastercard,
  Amex, Discover, JCB, Diners) and canonical public example IBANs
  (SA/GB/DE/FR). Runtime stays zero-dependency.

## 0.4.1
- **National ID cross-validation**: validator differentially tested against
  the community reference alhazmy13/Saudi-ID-Validator (MIT; algorithm by
  Abdul-Aziz Al-Oraij) — 100% agreement on a 50k+ random sample. Updated
  REFERENCES.md and the checksum disclaimer accordingly.

## 0.4.0
- **Arabic name detection** (heuristic, context-gated, LOW confidence) — new
  PERSON category; improves recall on health-sector PII.
- **Streaming** large-file scan with overlap windows (`tabayyan scan --stream`,
  `tabayyan.streaming.scan_file`).
- **Reversible tokenize** redaction mode + `restore()` and a token vault.
- **Config** (`--config`, `tabayyan.config.Config`): disable/add detectors,
  custom regex detectors with labels, extend confusables, tune thresholds.
- **Performance**: rewrote overlap resolution to a sorted + bisect approach
  (~110x faster on dense input). Added `benchmarks/perf.py`. (The original note
  claimed O(n log n); the true worst case is O(n²) via `list.insert` — corrected
  in a later release.)
- **Docs**: REFERENCES.md (algorithm provenance), FAQ, threat model, config.
- Golden-vector tests; National ID disclaimer clarifying it is the
  community algorithm, not an authoritative spec.

## 0.3.0
- **Homoglyph / lookalike-domain detection** (opt-in): IDN homograph
  impersonation via confusable skeletons, mixed-script labels
  (incl. Arabic+Latin), and edit-distance typosquats against a watchlist.
  Punycode (`xn--`) labels decoded before analysis. New `tabayyan domains`
  CLI command.
- **Benchmark suite** (`benchmarks/run.py`): precision/recall/F1 on a
  synthetic corpus with hard negatives, plus a naive-regex baseline that
  quantifies the false positives checksum validation eliminates.
- **Adoption**: Dockerfile, pre-commit hook, PyPI release workflow (OIDC
  trusted publishing), MkDocs docs, Makefile.

## 0.2.0
- Redaction engine: mask / remove / hash / partial.
- CLI: `scan` and `redact` with stdin/file/dir input, filters, JSON, exit codes.

## 0.1.0
- Detection core: Saudi (National ID, Iqama, IBAN, CR, mobile, MRN) +
  generic (email, credit card, IP) detectors with checksum validation.
