# Detectors

| Type | Validation | Confidence |
|---|---|---|
| Saudi National ID / Iqama | Luhn-variant checksum | HIGH |
| Saudi IBAN | ISO 13616 mod-97 | HIGH |
| Credit card | Luhn | HIGH |
| Saudi mobile (`+966`/`00966`) | format | MEDIUM |
| Saudi landline (`+966 1X`) | format | MEDIUM |
| VAT / tax number (ZATCA TRN) | 15-digit format + keyword context | MEDIUM |
| Email | format | MEDIUM |
| IP address | parser-validated | MEDIUM |
| Commercial Registration | format + keyword context | LOW |
| Passport number | format + keyword context | LOW |
| Border / visa number | format + keyword context | LOW |
| National Address (short code) | format + keyword context | LOW |
| Unified establishment number (700) | format + keyword context | LOW |
| Medical Record Number | keyword context (health category) | LOW |
| Arabic personal name | context rules + name lexicon | LOW |
| Credential: API key, token, private key, URL password | recognisable format | MEDIUM |
| Credential: labelled `password = …` / `كلمة المرور: …` | label + separator | LOW |
| Lookalike / homoglyph domain | skeleton + edit distance (opt-in) | HIGH/MEDIUM |

HIGH is reserved for checksum-backed types. LOW types need contextual
confirmation before action.

## Arabic names

Names are found two ways, and both report LOW confidence.

**Context rules.** A title or label ("السيد", "الدكتور", "اسم المريض:",
"Name:"), or a particle inside the name (بن, بنت, عبد..., أبو, أم, آل), marks
what follows as a name. These work for any name, including ones the library
has never seen. Titles and labels match whole words only.

**Name lexicon.** `tabayyan.detectors.name_lexicon` holds common Saudi given
names and family names, each marked either unambiguous or ambiguous. A word
is ambiguous when it is also an ordinary word: "عمر" (age), "سارة"
(pleasant), "الشهري" (monthly), "السلمي" (peaceful). The rules:

- A run of name words is reported when it contains an unambiguous name, or is
  three or more name words long. "علي القحطاني" is a name; "علي الشهري" alone
  is not, because both words are ambiguous.
- A single word is reported only if it is an unambiguous given name or an
  unambiguous family name.
- After an unambiguous given name, one following word outside the lexicon is
  taken as the family name ("محمد الغشام"), unless it is a verb, a function
  word or a word carrying a conjunction or preposition.
- Nothing is reported after an organisation, place or royal-title word:
  "مصرف الراجحي", "طريق الملك فهد", "مستشفى سليمان الحبيب". Family names
  that are also brands need a given name beside them.
- Spelling is folded before lookup: hamza forms of alef, tatweel and vowel
  marks. "أحمد" and "احمد" are the same entry.

**Limits.**

- A name outside the lexicon with no title, label or particle is missed.
  On the realistic benchmark that is about half of such names.
- When the family name is known and the given names are not, up to two
  unknown words before an unambiguous family name are taken as given names
  ("مرزوق القرني", "ثامر فلاح الزهراني"). Verbs, titles, prepositions and
  common nouns are excluded ("كلمت القحطاني", "ملف القحطاني"), but the
  exclusion is a word list, not a dictionary: an ordinary word outside it
  that sits directly before a bare family name ("بضاعة الدوسري") is redacted
  with the name. Measured against the vocabulary of Arabic newswire, about
  28% of ordinary word occurrences would pass the filter if they stood in
  that position. This errs toward redacting one word too many over leaving
  half a name visible. It does not apply to ambiguous or brand family names.
- A name with both parts outside the lexicon and no title, label or particle
  is still missed ("هذال الغشام").
- The lexicon is Saudi-centred. Names common elsewhere in the Arab world are
  less well covered.
- Latin-script names are not detected.

**Check on real text.** The benchmark corpus is synthetic, so the lexicon was
also run over Arabic newswire (the UD Arabic-PADT treebank, 7,664 sentences,
used for local evaluation only and not redistributed). It produced 642
detections. A random 100 were labelled by hand by one annotator: 95 pointed
at a real person, 4 took in a following word that was not part of the name,
and 1 was not a person. Of the 95, 22 covered only part of the name, almost
always because the other part was not in the lexicon. Recall on this text was
not measured. Newswire is not chat or business text, and its names are mostly
non-Saudi, so read this as a precision check only.

## Grouped digits

Identifiers are also detected when written in groups, as people type them.

| Type | Accepted forms | Rule |
|---|---|---|
| Mobile | `050 123 4567`, `050-123-4567`, `0501 234 567`, `+966 50 123 4567`, `+966 (0)50 123 4567` | one separator style, a known phone layout |
| Landline | `011 465 1234`, `011-4651234`, `+966 11 465 1234` | one separator style, a known phone layout |
| IBAN | `SA03 8000 ...`, `SA03-8000-...` | mod-97 still required |
| National ID / Iqama | `1010 8645 42`, `1010-8645-42` | checksum **and** an ID label nearby (`ID`, `الهوية`, `الإقامة`, `iqama`) |

Limits, stated plainly:

- A grouped National ID with no label nearby is **not** detected. IDs have no
  standard grouping and one in ten random 10-digit runs passes the checksum,
  so a label is required to keep precision. Contiguous IDs need no label.
- Mixed separators (`05-12-2024 12`) are rejected so timestamps do not read as
  phone numbers.
- Any `05X XXX XXXX` or `01X XXX XXXX` run is treated as a phone number. On
  number-heavy text such as invoice or serial columns this can flag a value
  that only happens to have that layout. Use `--min-confidence high` or
  `--exclude saudi_mobile saudi_landline` where that matters.
- The match `value` is the compact form (separators removed); the span covers
  the text as written.

## Credentials

Pasting a config file, a stack trace or a snippet into a prompt is the usual
way a key reaches an LLM provider. Credentials are detected by default, as
entity type `credential` in category `credential`. They are not personal data,
so they never count as a cross-border transfer of personal data, but they are
classified Confidential and redacted like everything else.

**Recognisable formats (MEDIUM).** The match `label` names the kind, and it is
what appears in the redacted text (`[GITHUB_TOKEN]`):

| Label | Shape |
|---|---|
| `private_key` | a PEM `-----BEGIN … PRIVATE KEY-----` block, redacted whole |
| `aws_access_key_id` | `AKIA…` / `ASIA…` + 16 |
| `github_token` | `ghp_…`, `gho_…`, `ghu_…`, `ghs_…`, `ghr_…`, `github_pat_…` |
| `gitlab_token` | `glpat-…` |
| `slack_token` | `xoxb-…`, `xoxp-…` and siblings |
| `google_api_key` | `AIza…` + 35 |
| `stripe_key` | `sk_live_…`, `sk_test_…`, `rk_live_…` |
| `api_key` | `sk-…` (OpenAI, Anthropic and others) |
| `jwt` | three base64url segments starting `eyJ` |
| `bearer_token` | the token after `Authorization: Bearer` |
| `url_password` | the password in `scheme://user:password@host` |

**Labelled assignments (LOW).** `password`, `passwd`, `pwd`, `passphrase`,
`secret`, `token`, `apikey`, `*_key` (api, secret, access, private, auth,
signing, encryption), `credentials`, and in Arabic `كلمة المرور`, `كلمة السر`,
`الرقم السري`, `الرمز السري`, followed by `:` or `=` and a value. The label
alone is not enough. The value must contain a digit or a symbol, or be a
quoted mixed-case string, so that these are skipped:

- prose: `Password: must be at least 8 characters`
- placeholders: `********`, `<your-password>`, `${API_KEY}`, `changeme`, `null`
- code: `password: SecretStr`, `token = request.auth.token`, `os.environ["KEY"]`
- words that contain a keyword: `max_tokens: 4096`, `secretary: Layla`

Limits, stated plainly:

- **An unlabelled random string is not detected.** Without a prefix or a label
  nothing separates a secret from a hash, a UUID or a session id, and guessing
  by entropy flags far more ordinary text than it catches.
- **Formats are a fixed list.** A provider whose keys have no distinctive
  prefix is caught only when labelled. Add your own with a
  [custom detector](config.md).
- **A labelled password made only of letters is missed** unless quoted in
  mixed case (`password: sunshine` is not flagged).
- Nothing is checked against the issuer. A string with the right shape is
  redacted whether or not it is a live key.

A check on real text rather than synthetic: run over 24 MB of Python source
and documentation (this project, plus the OpenAI and Anthropic SDKs and their
dependencies), the detector flagged 24 spans. Twenty were the password in
example URLs such as `https://user:pass@host`, three were example passwords in
documentation, and one was a false positive (a grammar rule, `token = 1*tchar`).
That is one sample of code-heavy text, not a general precision figure.

To turn the detector off: `"disable": ["secret"]` in the [config](config.md),
or `--exclude credential` on the CLI.
