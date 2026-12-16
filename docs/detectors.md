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
| Latin-script personal name | titles, labels, structure + name lexicon | LOW |
| Date of birth | label-gated, Gregorian and Hijri | MEDIUM (LOW for a year alone) |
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
- A role noun with no colon ("المريض", "المراجع", "الموظف", "الطبيب")
  introduces a name only if one of the words after it is a known name or a
  particle. "المريض جاهز للخروج" is ordinary text, and so, to the detector,
  is "المريض هذال الغشام". Write the role as a label ("المريض: ...",
  "اسم المريض ...") or use a title to have any name after it covered.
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
- For names the rules cannot reach, an optional local NER model can be added;
  see [ner.md](ner.md). It is off by default and experimental.
- The lexicon is strongest on Saudi names. Names from the wider Arab world
  were added later and are covered less densely. Foreign names written in
  Arabic letters ("جون سميث") are not in it.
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

**Independent test.** Every number above comes from text or labels the
project produced. To get one that does not, the detector was scored on
CLEANANERCorp, Arabic newswire with person names marked by human annotators
(used for local evaluation only and not redistributed). The training part
(2,685 names) was used to find and fix mistakes; the test part (897 names)
was held out.

| Held-out test part, 897 person names | 0.17.0 | 0.17.1 (fixes) | larger lexicon |
|---|---|---|---|
| Names fully covered | 17.1% | 15.8% | 20.8% |
| Names partly covered | 4.7% | 4.7% | 4.5% |
| Detections that point at a person | 85.1% (194 of 228) | 92.7% (191 of 206) | 91.8% (235 of 256) |
| Detections on something else | 34 | 15 | 21 |

The last column adds names from the wider Arab world to the lexicon (about
575 words to about 1,370) and two-word given names such as "ضيف الله" and
"علاء الدين". The names were written from general knowledge, not copied from
the test data; the training part was used to see which kinds of names were
missing and to catch new mistakes. On the training part coverage went from
21.4% to 27.0% and precision from 96.2% to 95.5%.

On the training part the same change moved precision from 83.6% to 96.2%
with coverage level (21.5% to 21.4%).

How to read it:

- **About one person name in five is found on general Arabic news** (one in
  six before the larger lexicon). Most of what is still missed is foreign
  names written in Arabic letters, which a name list cannot cover. The
  benchmark's 85% is for Saudi names in business text, written by the
  project. News is mostly non-Saudi and foreign names, bare surnames and
  public figures. Neither number is the rate on your data; the true rate for
  Saudi business text lies between them and has not been measured on
  independent data, because no such labelled data is public.
- Released versions made mistakes this test exposed: "بنت", "عبد" and "أم"
  matched inside or as ordinary words ("تبنت الحكومة", "أمير أم وزير"),
  "باسم" in "المتحدث باسم الجيش" was read as a name label, and places named
  after people were reported. These are fixed, and they cost a little
  coverage on the held-out part.
- The test part was scored three times while the fixes were made, and once
  more for the larger lexicon. No rule was
  written from its errors, but one change (a title before a name) was
  prompted by its coverage figure and then worked out on the training part.
  Treat the final figures as slightly optimistic for that reason.
- One annotator's labels, one domain, one run. The labels follow that
  corpus's own guidelines, which count some nicknames and historical figures
  as people.

## Names in Latin script

Detector `latin_name`, entity type `latin_name`, always LOW confidence. Saudi
business text carries many names in English letters: emails, HR records,
tickets, clinical notes.

**Titles, greetings and labels.** "Mr. Smith", "Dr Maria Garcia", "Dear John,",
"Patient Name: Priya Nair", `"customer": "..."`. These work for any name in
any language. A role with a colon or with no colon ("Employee: ...",
"Patient ...") needs two capitalised words after it, unless the word is in
the lexicon.

**Structure.** "X bin Y", "Abdul Rahman", "Abu Fahad", and "Al-Something"
after a given name.

**Name lexicon.** `tabayyan.detectors.latin_name_lexicon` holds common Saudi
and Gulf given and family names. Arabic names have no single Latin spelling,
so lookup ignores case, hyphens, doubled consonants, a final "h" after "a",
q/k, ou/oo/u, ee/i and a final y/i, and other vowel variants are listed
(Khalid, Khaled). A family name matches with or without the article and in
any of its forms: Al-Qahtani, Alqahtani, Al Qahtani, AlQahtani, Qahtani. The
rules mirror the Arabic ones:

- A given name that is also an English word, a title, a greeting or a place
  (Sultan, Noor, Karim, Hind) counts only beside other evidence.
- After a clear given name, one unknown capitalised word is taken as the
  family name ("Khalid Barakat"). Before a clear family name, up to two
  unknown capitalised words are taken as given names ("Hathal Al-Qahtani"),
  unless the word opens a sentence and looks like a verb.
- Nothing is reported beside an organisation, place or royal-title word:
  "Al Rajhi Bank", "King Fahd Road", "Dr. Sulaiman Al Habib Hospital",
  "Alotaibi Trading Est". "Al" followed by a place or a club is not a family
  name: Al Khobar, Al Hilal, Al Jazeera.
- All lower case ("khalid alotaibi") is accepted only as a clear given name
  with a clear family name. One word in capitals ("ALI") is not reported.

**Limits.**

- A non-Arabic name in running text with no title, greeting or label is
  missed: "John Smith called".
- A name with both parts outside the lexicon and nothing beside it is missed:
  "Hathal Alghasham called". On the realistic benchmark 76% of held-out names
  are still covered, because most of them sit next to a label or a title.
- "Al-Unknown" on its own is not reported, because Saudi districts and
  streets have the same shape.
- A lower-case given name alone is not reported.
- Spellings far from the listed ones are missed.

**Check on real text.** Run over the UD English-EWT treebank (16,622
sentences of web text and email, used for local evaluation only), the detector
made 368 detections. A random 100 were labelled by hand by one annotator: 96
pointed at a person's name, 1 took in a following word, 3 were not a person.
About 10 of the 96 covered only part of the name. Over 26 MB of Python source
code it made 23 detections. Recall on real text was not measured, and this
text has few Saudi names in it, so read it as a check on false alarms in
ordinary English.

## Dates of birth

Detector `date_of_birth`, entity type `date_of_birth`, PERSON category.

A date is personal data when it is somebody's date of birth, and in plain
text the only reliable sign of that is a label. The detector reports the date
that directly follows one:

- English: DOB, D.O.B., Date of birth, Birth date, Birthday, born (on / in),
  and the keys `dob`, `date_of_birth`, `birthDate`.
- Arabic: تاريخ الميلاد, تاريخ ميلادي, تاريخ الولادة, مواليد, من مواليد,
  المولود في, ولد في, سنة الميلاد.

Between the label and the date there may be a colon, quotes, a parenthesis
such as "(Hijri)" and one short linking word. Dates are accepted as
DD/MM/YYYY, MM/DD/YYYY, YYYY-MM-DD with `/`, `-` or `.`, with month names in
English or Arabic (Gregorian and Hijri months), and in Arabic-Indic digits.
The day, month and year must be possible: years 1900 to 2100, or 1300 to 1500
for Hijri.

Confidence is MEDIUM for a full date. A year alone ("مواليد 1405", "born in
1985") and a two-digit year are LOW.

**Limits.**

- A date with no birth label beside it is not reported: a bare date in a CSV
  row, a column under a "DOB" header, "12/03/1985" in a sentence about a
  person. On the realistic benchmark that is 18% of birth dates.
- Only the first date after a label is taken.
- Other personal dates (hire date, passport expiry, appointment) are out of
  scope.

**Check on real text.** No false alarms were found in three bodies of text
with no birth dates in them: one detection in 16,622 sentences of English web
text and two in 7,664 sentences of Arabic newswire, all three real birth
dates or birth years; none in 26 MB of Python source.

## Grouped digits

Identifiers are also detected when written in groups, as people type them.

| Type | Accepted forms | Rule |
|---|---|---|
| Mobile | `050 123 4567`, `050-123-4567`, `0501 234 567`, `+966 50 123 4567`, `+966 (0)50 123 4567`, `(+966) 50 123 4567`, `(050) 123 4567`, `050.123.4567` | one separator style, a known phone layout |
| Landline | `011 465 1234`, `011-4651234`, `+966 11 465 1234`, `(011) 465 1234` | one separator style, a known phone layout |
| Mobile, no prefix | `597441586` | LOW confidence; only straight after a phone word (`mobile`, `جوال`, `واتساب`, `call`), with no other number in between |
| IBAN | `SA03 8000 ...`, `SA03-8000-...` | mod-97 still required |
| National ID / Iqama, four-four-two | `1010 8645 42`, `1010-8645-42` | checksum; HIGH next to an ID label, MEDIUM without one |
| National ID / Iqama, other groupings | `10108 64542`, `1 0108 64542` | checksum **and** an ID label nearby (`ID`, `الهوية`, `الإقامة`, `iqama`) |

Limits, stated plainly:

- A grouped National ID with no label nearby is detected in one layout only:
  four digits, four digits, two digits, with spaces or with dashes. IDs have
  no standard grouping and one in ten random 10-digit runs passes the
  checksum, so every other layout still needs a label. This one is allowed
  because phone numbers, dates, times, amounts and card numbers are not
  written that way: over 440,000 generated lines of such values it produced
  no detection. A number that is not an ID but happens to be written
  four-four-two is reported about one time in fifty (the first digit must be
  1 or 2 and the checksum must pass), at MEDIUM confidence. It is not
  reported when glued to a longer code or number ("ORD-1010-8645-42",
  "12:1010 8645 42"). Contiguous IDs need no label.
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
