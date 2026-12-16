# Realistic-phrasing benchmark

tabayyan 0.17.1, seed=2026, 4000 synthetic documents from 77 templates in 21 genres, 7425 target values. Regenerate with `python benchmarks/realistic.py --write`.

Every value is fabricated. This measures behaviour on **synthetic text with
realistic phrasing**, not on real traffic. Read [Limits](#limits) before
quoting a number.

## Headline

|  | Tabayyan | Naive regex |
|---|---:|---:|
| Supported types: values fully protected | 94.7% | 33.8% |
| Supported types: partially exposed | 0.0% | 0.0% |
| Supported types: missed | 5.3% | 66.2% |
| All types incl. unsupported: fully protected | 94.7% | 33.8% |
| False positives per 1,000 documents | 8.0 | 32.5 |
| Documents with at least one false positive | 0.8% | 3.2% |
| Precision (detections that hit a real value) | 99.5% | 95.1% |
| Detections that also swallow surrounding text | 0.0% | 0.0% |

*Supported types* are the ones Tabayyan claims to detect; at present that
is every type in the corpus, so the two rows are equal. A supported type is
still scored on all of its values: dates of birth with no label beside them
count as missed, although the detector is label-gated by design. IP
addresses are scored as a target because the library detects them on
purpose, though they are a network identifier rather than personal data.

## By entity type (Tabayyan)

| Type | Values | Protected | Partial | Missed | Protected % | Correct label % |
|---|---:|---:|---:|---:|---:|---:|
| nid | 829 | 829 | 0 | 0 | 100.0% | 100.0% |
| iqama | 260 | 260 | 0 | 0 | 100.0% | 100.0% |
| iban | 572 | 572 | 0 | 0 | 100.0% | 100.0% |
| card | 208 | 208 | 0 | 0 | 100.0% | 100.0% |
| mobile | 1403 | 1373 | 0 | 30 | 97.9% | 97.6% |
| landline | 208 | 208 | 0 | 0 | 100.0% | 100.0% |
| email | 572 | 572 | 0 | 0 | 100.0% | 100.0% |
| vat | 208 | 208 | 0 | 0 | 100.0% | 100.0% |
| cr | 208 | 208 | 0 | 0 | 100.0% | 94.7% |
| mrn | 415 | 390 | 0 | 25 | 94.0% | 94.0% |
| ip | 52 | 52 | 0 | 0 | 100.0% | 100.0% |
| name_ar | 1351 | 1147 | 2 | 202 | 84.9% | 84.9% |
| name_en | 571 | 535 | 0 | 36 | 93.7% | 93.7% |
| dob | 568 | 466 | 0 | 102 | 82.0% | 82.0% |

## By written format (Tabayyan)

The blended numbers above depend on how often each format appears, which is
a judgement. This table does not: read it to see exactly what is and is not
caught.

| Type | Format | Values | Protected % | Partial | Missed |
|---|---|---:|---:|---:|---:|
| nid | arabic_digits | 129 | 100.0% | 0 | 0 |
| nid | contiguous | 557 | 100.0% | 0 | 0 |
| nid | dashed_4_4_2 | 51 | 100.0% | 0 | 0 |
| nid | grouped_4_4_2 | 92 | 100.0% | 0 | 0 |
| iqama | arabic_digits | 44 | 100.0% | 0 | 0 |
| iqama | contiguous | 184 | 100.0% | 0 | 0 |
| iqama | dashed_4_4_2 | 12 | 100.0% | 0 | 0 |
| iqama | grouped_4_4_2 | 20 | 100.0% | 0 | 0 |
| iban | arabic digits | 30 | 100.0% | 0 | 0 |
| iban | contiguous | 269 | 100.0% | 0 | 0 |
| iban | dashed groups | 45 | 100.0% | 0 | 0 |
| iban | lowercase | 40 | 100.0% | 0 | 0 |
| iban | spaced groups | 188 | 100.0% | 0 | 0 |
| card | contiguous | 89 | 100.0% | 0 | 0 |
| card | dashed 4-4-4-4 | 30 | 100.0% | 0 | 0 |
| card | spaced 4-4-4-4 | 89 | 100.0% | 0 | 0 |
| mobile | 5XXXXXXXX (no zero) | 60 | 50.0% | 0 | 30 |
| mobile | (+966) 5X XXX XXXX | 27 | 100.0% | 0 | 0 |
| mobile | +966 5X XXX XXXX | 116 | 100.0% | 0 | 0 |
| mobile | +966-5X-XXX-XXXX | 34 | 100.0% | 0 | 0 |
| mobile | +9665XXXXXXXX | 197 | 100.0% | 0 | 0 |
| mobile | 009665XXXXXXXX | 41 | 100.0% | 0 | 0 |
| mobile | 05X XXX XXXX | 142 | 100.0% | 0 | 0 |
| mobile | 05X-XXX-XXXX | 70 | 100.0% | 0 | 0 |
| mobile | 05X.XXX.XXXX (dots) | 52 | 100.0% | 0 | 0 |
| mobile | 05XX XXX XXX | 69 | 100.0% | 0 | 0 |
| mobile | 05XXXXXXXX | 430 | 100.0% | 0 | 0 |
| mobile | 9665XXXXXXXX | 49 | 100.0% | 0 | 0 |
| mobile | arabic 05X XXX XXXX | 32 | 100.0% | 0 | 0 |
| mobile | arabic 05XXXXXXXX | 84 | 100.0% | 0 | 0 |
| landline | (01X) XXX XXXX | 18 | 100.0% | 0 | 0 |
| landline | +966 1X XXX XXXX | 30 | 100.0% | 0 | 0 |
| landline | +9661XXXXXXXX | 8 | 100.0% | 0 | 0 |
| landline | 01X XXX XXXX | 54 | 100.0% | 0 | 0 |
| landline | 01X-XXXXXXX | 27 | 100.0% | 0 | 0 |
| landline | 01XXXXXXXX | 71 | 100.0% | 0 | 0 |
| email | lowercase | 464 | 100.0% | 0 | 0 |
| email | mixed case | 75 | 100.0% | 0 | 0 |
| email | plus tag | 33 | 100.0% | 0 | 0 |
| vat | 15 digits | 179 | 100.0% | 0 | 0 |
| vat | arabic digits | 29 | 100.0% | 0 | 0 |
| cr | 10 digits | 184 | 100.0% | 0 | 0 |
| cr | arabic digits | 24 | 100.0% | 0 | 0 |
| mrn | File No. 483920 (no 'medical') | 25 | 0.0% | 0 | 25 |
| mrn | MRN 483920 | 71 | 100.0% | 0 | 0 |
| mrn | MRN#483920 | 22 | 100.0% | 0 | 0 |
| mrn | MRN: A1234567 | 107 | 100.0% | 0 | 0 |
| mrn | Medical Record No. 483920 | 38 | 100.0% | 0 | 0 |
| mrn | رقم الملف الطبي (arabic digits) | 31 | 100.0% | 0 | 0 |
| mrn | رقم الملف الطبي 483920 | 90 | 100.0% | 0 | 0 |
| mrn | ملف المريض رقم 483920 | 31 | 100.0% | 0 | 0 |
| ip | private IPv4 | 52 | 100.0% | 0 | 0 |
| name_ar | given only | 135 | 63.7% | 0 | 49 |
| name_ar | given + family | 477 | 78.4% | 0 | 103 |
| name_ar | given given family | 275 | 82.5% | 0 | 48 |
| name_ar | kunya (أبو/أم) | 73 | 97.3% | 0 | 2 |
| name_ar | given bin given family | 226 | 99.1% | 2 | 0 |
| name_ar | given bint given family | 165 | 100.0% | 0 | 0 |
| name_en | Given Family | 358 | 92.5% | 0 | 27 |
| name_en | Given Given Family | 109 | 92.7% | 0 | 8 |
| name_en | UPPERCASE | 53 | 98.1% | 0 | 1 |
| name_en | Given bin Given Family | 51 | 100.0% | 0 | 0 |
| dob | DD/MM/YYYY | 146 | 76.0% | 0 | 35 |
| dob | DD-MM-YYYY | 67 | 82.1% | 0 | 12 |
| dob | YYYY-MM-DD | 119 | 82.4% | 0 | 21 |
| dob | hijri DD/MM/YYYYهـ | 154 | 84.4% | 0 | 24 |
| dob | hijri arabic digits | 82 | 87.8% | 0 | 10 |

## By context (Tabayyan)

`labeled`: the value follows a word that says what it is. `bare`: it does not.

| Type | Context | Values | Protected % |
|---|---|---:|---:|
| nid | bare | 258 | 100.0% |
| nid | labeled | 571 | 100.0% |
| iqama | labeled | 260 | 100.0% |
| iban | bare | 104 | 100.0% |
| iban | labeled | 468 | 100.0% |
| card | bare | 52 | 100.0% |
| card | labeled | 156 | 100.0% |
| mobile | bare | 571 | 96.3% |
| mobile | labeled | 832 | 98.9% |
| landline | labeled | 208 | 100.0% |
| email | bare | 260 | 100.0% |
| email | labeled | 312 | 100.0% |
| vat | labeled | 208 | 100.0% |
| cr | labeled | 208 | 100.0% |
| mrn | labeled | 415 | 94.0% |
| ip | labeled | 52 | 100.0% |
| name_ar | bare | 519 | 79.6% |
| name_ar | labeled | 832 | 88.2% |
| name_en | bare | 259 | 89.6% |
| name_en | labeled | 312 | 97.1% |
| dob | bare | 102 | 0.0% |
| dob | labeled | 466 | 100.0% |

## Arabic names: inside and outside the lexicon

The corpus draws Arabic names from two sources: common names, and a held-out
list of less common names that is deliberately kept out of the library's name
lexicon. `mixed` has one part from each. Real text sits somewhere between the
first row and the last, depending on how common the names in it are.

| Names drawn from | Values | Protected % | Partial | Missed |
|---|---:|---:|---:|---:|
| common names only | 811 | 97.2% | 0 | 23 |
| one common part, one held-out part | 264 | 84.8% | 2 | 38 |
| held-out names only | 276 | 48.9% | 0 | 141 |

## Latin-script names: inside and outside the lexicon

The same split for names written in Latin letters. Common given names appear in
several of their usual spellings (Mohammed, Mohammad, Muhammad), and family names
in four styles (Al-Qahtani, Alqahtani, Al Qahtani, AlQahtani).

| Names drawn from | Values | Protected % | Partial | Missed |
|---|---:|---:|---:|---:|
| common names only | 360 | 100.0% | 0 | 0 |
| one common part, one held-out part | 102 | 98.0% | 0 | 2 |
| held-out names only | 109 | 68.8% | 0 | 34 |

## By genre (Tabayyan, all types)

| Genre | Values | Protected % |
|---|---:|---:|
| bank_ar | 208 | 92.8% |
| bank_en | 104 | 100.0% |
| chat_ar | 1144 | 94.9% |
| chat_en | 310 | 95.8% |
| chat_mixed | 156 | 89.7% |
| clinical_ar | 624 | 96.0% |
| clinical_en | 517 | 86.8% |
| clinical_mixed | 208 | 96.2% |
| csv | 568 | 84.0% |
| email_ar | 676 | 97.6% |
| email_en | 676 | 99.4% |
| hr_ar | 676 | 94.7% |
| hr_en | 156 | 94.2% |
| invoice_ar | 104 | 100.0% |
| invoice_en | 156 | 100.0% |
| json | 414 | 98.1% |
| log | 260 | 98.5% |
| ticket_ar | 156 | 91.0% |
| ticket_en | 208 | 100.0% |
| ticket_mixed | 104 | 88.5% |

## False positives

Tabayyan: 32 across 4000 documents. Naive regex: 130.

| What was flagged (non-personal value) | Tabayyan | Naive regex |
|---|---:|---:|
| order | 20 | 129 |
| tracking | 11 | 0 |
| serial | 1 | 0 |
| session | 0 | 1 |

| Flagged as (Tabayyan) | Count |
|---|---:|
| credit_card | 11 |
| saudi_iqama | 6 |
| saudi_national_id | 6 |
| saudi_mobile | 5 |
| saudi_landline | 4 |

## Over-capture

Detections that hit a real value but run more than 5 non-space characters
past it. The value is protected, but ordinary words are redacted with it.

| Flagged as | Count | Example (whole detected span) |
|---|---:|---|
| arabic_name | 3 | `أم تركي المحترم` |

## Examples of what is missed

Synthetic values, shown so the gaps are concrete.

| Type | Format | Outcome | Text |
|---|---|---|---|
| mobile | 5XXXXXXXX (no zero) | missed | `كلم قماشة فلمبان على 566124157 او على الثا` |
| mrn | File No. 483920 (no 'medical') | missed | `d Alqahtani, File No. 637711, DOB 1994-1` |
| name_ar | given + family | missed | `جوال ثامر العثيم هو 05455681` |
| name_ar | given only | missed | `175442,246915 ⏎ 0146133,لطيفة,0595147865,` |
| name_ar | given given family | missed | `الأخ مطلق مرزوق الشثري المحترم ⏎ مرف` |
| name_ar | given bin given family | partial | `meeting مع رده بن هذال القرني بكرة، رقمه ` |
| name_ar | kunya (أبو/أم) | missed | `الأخ أم غازي المحترم ⏎ مرف` |
| name_en | Given Family | missed | `Offer letter for Manahi Alqasabi (Iqama 2279` |
| name_en | Given Given Family | missed | `Ayedh Marzouq Al-Mazrou \| 26/09/197` |
| name_en | UPPERCASE | missed | `AWADH ALMUHAIDIB will pick i` |
| dob | DD/MM/YYYY | missed | `0;عبدالله سعد العتيبي;18/04/1963;+9665996953` |
| dob | hijri arabic digits | missed | `Bandar Al-Fawzan \| ١٣٩٥/٠١/٠٣ هـ \| MRN: C` |
| dob | YYYY-MM-DD | missed | `١٣٣٥٥٨٨٣٥٤;حمود;1971-03-26;+966 58 325` |
| dob | DD-MM-YYYY | missed | `Hathal Aldosari \| 16-03-1977 \| MRN: C384` |
| dob | hijri DD/MM/YYYYهـ | missed | `1783528431;هيفاء;22/03/1404هـ;056 772 2` |

## Examples of false positives

| Flagged as | Actually | Text |
|---|---|---|
| credit_card | tracking | `Shipment 52007009170392 left the ` |
| saudi_iqama | order | `:49:55 INFO batch=2243894579 rows=3155` |
| saudi_mobile | order | `الجريسي رقم الطلب 0509283448 وصلني الي` |
| saudi_landline | order | `:29:35 INFO batch=0177342789 rows=1667` |
| saudi_landline | serial | `الرقم التسلسلي 016 461 0453 والرقم ال` |
| saudi_national_id | order | `اح. الرقم المرجعي 1899245433` |

## Method

- **Corpus.** `benchmarks/realistic_corpus.py` fills document templates
  (chat, email, clinical notes, bank notifications, HR letters, support
  tickets, logs, JSON/CSV, invoices, and documents with no personal data)
  with fabricated values. Each value is rendered in one of several written
  formats. Every document also contains ordinary numbers (order numbers,
  timestamps, amounts, serials).
- **Protected.** At least 90% of a value's non-space characters lie
  inside detected spans, regardless of the label. A value that is partly
  covered is counted as *partial*, not as a success: the rest of it leaks.
- **Correct label.** Protected, and one overlapping detection carries the
  expected entity type.
- **False positive.** A detection that overlaps no gold value. Attributed to
  the non-personal value it landed on.
- **Naive regex.** Five format-only patterns with ASCII digits and no
  checksum, defined in `benchmarks/realistic.py`. A floor, not a competitor.

## Limits

- **Synthetic.** No real documents were used. Real text has typos, OCR noise,
  dialect, abbreviations and layouts that templates do not reproduce.
- **Same author.** The corpus and the detectors were written by the same
  project. Formats were fixed before the first run and misses were left in,
  but an independent corpus would be stronger evidence.
- **It is a development set, not a held-out test.** Defects this corpus
  exposed have been fixed and re-measured on the same corpus, so later
  results are optimistic about text it does not resemble.
- **Format mix is a judgement.** Use the per-format table, not the blended
  percentage, to predict behaviour on your own data.
- **Names are drawn from short lists.** The held-out list estimates behaviour
  on names outside the lexicon, but both lists are small and were chosen by
  the project. The share of real names the lexicon covers is not measured.
- **A random order number can be a valid ID.** About one in ten random
  10-digit numbers starting with 1 or 2 passes the National ID checksum.
  Those appear here as false positives; in practice they cannot be told
  apart from a real ID without context.
- **No other tools are compared here.** Only a naive regex floor.
