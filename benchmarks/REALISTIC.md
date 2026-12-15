# Realistic-phrasing benchmark

tabayyan 0.14.1, seed=2026, 4000 synthetic documents from 72 templates in 21 genres, 7232 target values. Regenerate with `python benchmarks/realistic.py --write`.

Every value is fabricated. This measures behaviour on **synthetic text with
realistic phrasing**, not on real traffic. Read [Limits](#limits) before
quoting a number.

## Headline

|  | Tabayyan | Naive regex |
|---|---:|---:|
| Supported types: values fully protected | 93.4% | 37.8% |
| Supported types: partially exposed | 0.0% | 0.0% |
| Supported types: missed | 6.5% | 62.2% |
| All types incl. unsupported: fully protected | 89.1% | 36.0% |
| False positives per 1,000 documents | 9.0 | 37.0 |
| Documents with at least one false positive | 0.9% | 3.7% |
| Precision (detections that hit a real value) | 99.4% | 94.6% |
| Detections that also swallow surrounding text | 0.3% | 0.0% |

*Supported types* are the ones Tabayyan claims to detect. *All types* adds
English names and dates of birth, which it does not detect at all. IP
addresses are scored as a target because the library detects them on
purpose, though they are a network identifier rather than personal data.

## By entity type (Tabayyan)

| Type | Values | Protected | Partial | Missed | Protected % | Correct label % |
|---|---:|---:|---:|---:|---:|---:|
| nid | 722 | 690 | 0 | 32 | 95.6% | 95.6% |
| iqama | 278 | 278 | 0 | 0 | 100.0% | 100.0% |
| iban | 612 | 612 | 0 | 0 | 100.0% | 100.0% |
| card | 221 | 221 | 0 | 0 | 100.0% | 100.0% |
| mobile | 1448 | 1321 | 0 | 127 | 91.2% | 90.7% |
| landline | 222 | 200 | 0 | 22 | 90.1% | 90.1% |
| email | 611 | 611 | 0 | 0 | 100.0% | 100.0% |
| vat | 222 | 222 | 0 | 0 | 100.0% | 100.0% |
| cr | 222 | 222 | 0 | 0 | 100.0% | 91.9% |
| mrn | 392 | 319 | 0 | 73 | 81.4% | 81.4% |
| ip | 55 | 55 | 0 | 0 | 100.0% | 100.0% |
| name_ar | 1336 | 1163 | 2 | 171 | 87.1% | 87.1% |
| name_en | 556 | 530 | 0 | 26 | 95.3% | 95.3% |
| dob *(unsupported)* | 335 | 0 | 0 | 335 | 0.0% | n/a |

## By written format (Tabayyan)

The blended numbers above depend on how often each format appears, which is
a judgement. This table does not: read it to see exactly what is and is not
caught.

| Type | Format | Values | Protected % | Partial | Missed |
|---|---|---:|---:|---:|---:|
| nid | dashed_4_4_2 | 45 | 64.4% | 0 | 16 |
| nid | grouped_4_4_2 | 63 | 74.6% | 0 | 16 |
| nid | arabic_digits | 102 | 100.0% | 0 | 0 |
| nid | contiguous | 512 | 100.0% | 0 | 0 |
| iqama | arabic_digits | 46 | 100.0% | 0 | 0 |
| iqama | contiguous | 195 | 100.0% | 0 | 0 |
| iqama | dashed_4_4_2 | 15 | 100.0% | 0 | 0 |
| iqama | grouped_4_4_2 | 22 | 100.0% | 0 | 0 |
| iban | arabic digits | 23 | 100.0% | 0 | 0 |
| iban | contiguous | 312 | 100.0% | 0 | 0 |
| iban | dashed groups | 57 | 100.0% | 0 | 0 |
| iban | lowercase | 41 | 100.0% | 0 | 0 |
| iban | spaced groups | 179 | 100.0% | 0 | 0 |
| card | contiguous | 78 | 100.0% | 0 | 0 |
| card | dashed 4-4-4-4 | 34 | 100.0% | 0 | 0 |
| card | spaced 4-4-4-4 | 109 | 100.0% | 0 | 0 |
| mobile | (+966) 5X XXX XXXX | 24 | 0.0% | 0 | 24 |
| mobile | 05X.XXX.XXXX (dots) | 32 | 0.0% | 0 | 32 |
| mobile | 5XXXXXXXX (no zero) | 71 | 0.0% | 0 | 71 |
| mobile | +966 5X XXX XXXX | 114 | 100.0% | 0 | 0 |
| mobile | +966-5X-XXX-XXXX | 30 | 100.0% | 0 | 0 |
| mobile | +9665XXXXXXXX | 218 | 100.0% | 0 | 0 |
| mobile | 009665XXXXXXXX | 41 | 100.0% | 0 | 0 |
| mobile | 05X XXX XXXX | 135 | 100.0% | 0 | 0 |
| mobile | 05X-XXX-XXXX | 61 | 100.0% | 0 | 0 |
| mobile | 05XX XXX XXX | 59 | 100.0% | 0 | 0 |
| mobile | 05XXXXXXXX | 454 | 100.0% | 0 | 0 |
| mobile | 9665XXXXXXXX | 72 | 100.0% | 0 | 0 |
| mobile | arabic 05X XXX XXXX | 42 | 100.0% | 0 | 0 |
| mobile | arabic 05XXXXXXXX | 95 | 100.0% | 0 | 0 |
| landline | (01X) XXX XXXX | 22 | 0.0% | 0 | 22 |
| landline | +966 1X XXX XXXX | 35 | 100.0% | 0 | 0 |
| landline | +9661XXXXXXXX | 14 | 100.0% | 0 | 0 |
| landline | 01X XXX XXXX | 48 | 100.0% | 0 | 0 |
| landline | 01X-XXXXXXX | 23 | 100.0% | 0 | 0 |
| landline | 01XXXXXXXX | 80 | 100.0% | 0 | 0 |
| email | lowercase | 491 | 100.0% | 0 | 0 |
| email | mixed case | 64 | 100.0% | 0 | 0 |
| email | plus tag | 56 | 100.0% | 0 | 0 |
| vat | 15 digits | 190 | 100.0% | 0 | 0 |
| vat | arabic digits | 32 | 100.0% | 0 | 0 |
| cr | 10 digits | 190 | 100.0% | 0 | 0 |
| cr | arabic digits | 32 | 100.0% | 0 | 0 |
| mrn | File No. 483920 (no 'medical') | 27 | 0.0% | 0 | 27 |
| mrn | ملف المريض رقم 483920 | 46 | 0.0% | 0 | 46 |
| mrn | MRN 483920 | 79 | 100.0% | 0 | 0 |
| mrn | MRN#483920 | 18 | 100.0% | 0 | 0 |
| mrn | MRN: A1234567 | 72 | 100.0% | 0 | 0 |
| mrn | Medical Record No. 483920 | 36 | 100.0% | 0 | 0 |
| mrn | رقم الملف الطبي (arabic digits) | 30 | 100.0% | 0 | 0 |
| mrn | رقم الملف الطبي 483920 | 84 | 100.0% | 0 | 0 |
| ip | private IPv4 | 55 | 100.0% | 0 | 0 |
| name_ar | given only | 108 | 63.9% | 0 | 39 |
| name_ar | given + family | 473 | 81.4% | 1 | 87 |
| name_ar | given given family | 272 | 83.1% | 1 | 45 |
| name_ar | given bin given family | 249 | 100.0% | 0 | 0 |
| name_ar | given bint given family | 160 | 100.0% | 0 | 0 |
| name_ar | kunya (أبو/أم) | 74 | 100.0% | 0 | 0 |
| name_en | Given Family | 325 | 93.8% | 0 | 20 |
| name_en | Given Given Family | 100 | 96.0% | 0 | 4 |
| name_en | UPPERCASE | 52 | 96.2% | 0 | 2 |
| name_en | Given bin Given Family | 79 | 100.0% | 0 | 0 |
| dob | DD-MM-YYYY | 37 | 0.0% | 0 | 37 |
| dob | DD/MM/YYYY | 101 | 0.0% | 0 | 101 |
| dob | YYYY-MM-DD | 58 | 0.0% | 0 | 58 |
| dob | hijri DD/MM/YYYYهـ | 90 | 0.0% | 0 | 90 |
| dob | hijri arabic digits | 49 | 0.0% | 0 | 49 |

## By context (Tabayyan)

`labeled`: the value follows a word that says what it is. `bare`: it does not.

| Type | Context | Values | Protected % |
|---|---|---:|---:|
| nid | bare | 166 | 92.8% |
| nid | labeled | 556 | 96.4% |
| iqama | labeled | 278 | 100.0% |
| iban | bare | 111 | 100.0% |
| iban | labeled | 501 | 100.0% |
| card | bare | 55 | 100.0% |
| card | labeled | 166 | 100.0% |
| mobile | bare | 556 | 91.4% |
| mobile | labeled | 892 | 91.1% |
| landline | labeled | 222 | 90.1% |
| email | bare | 278 | 100.0% |
| email | labeled | 333 | 100.0% |
| vat | labeled | 222 | 100.0% |
| cr | labeled | 222 | 100.0% |
| mrn | labeled | 392 | 81.4% |
| ip | labeled | 55 | 100.0% |
| name_ar | bare | 501 | 80.4% |
| name_ar | labeled | 835 | 91.0% |
| name_en | bare | 222 | 93.7% |
| name_en | labeled | 334 | 96.4% |
| dob | labeled | 335 | 0.0% |

## Arabic names: inside and outside the lexicon

The corpus draws Arabic names from two sources: common names, and a held-out
list of less common names that is deliberately kept out of the library's name
lexicon. `mixed` has one part from each. Real text sits somewhere between the
first row and the last, depending on how common the names in it are.

| Names drawn from | Values | Protected % | Partial | Missed |
|---|---:|---:|---:|---:|
| common names only | 826 | 97.6% | 0 | 20 |
| one common part, one held-out part | 253 | 86.6% | 2 | 32 |
| held-out names only | 257 | 53.7% | 0 | 119 |

## Latin-script names: inside and outside the lexicon

The same split for names written in Latin letters. Common given names appear in
several of their usual spellings (Mohammed, Mohammad, Muhammad), and family names
in four styles (Al-Qahtani, Alqahtani, Al Qahtani, AlQahtani).

| Names drawn from | Values | Protected % | Partial | Missed |
|---|---:|---:|---:|---:|
| common names only | 347 | 100.0% | 0 | 0 |
| one common part, one held-out part | 100 | 100.0% | 0 | 0 |
| held-out names only | 109 | 76.1% | 0 | 26 |

## By genre (Tabayyan, all types)

| Genre | Values | Protected % |
|---|---:|---:|
| bank_ar | 224 | 91.1% |
| bank_en | 110 | 100.0% |
| chat_ar | 1232 | 86.0% |
| chat_en | 224 | 93.8% |
| chat_mixed | 168 | 91.7% |
| clinical_ar | 672 | 83.2% |
| clinical_en | 392 | 78.8% |
| clinical_mixed | 224 | 94.2% |
| csv | 385 | 88.3% |
| email_ar | 728 | 88.7% |
| email_en | 728 | 90.8% |
| hr_ar | 605 | 85.3% |
| hr_en | 165 | 90.9% |
| invoice_ar | 110 | 100.0% |
| invoice_en | 165 | 100.0% |
| json | 330 | 94.2% |
| log | 275 | 95.6% |
| ticket_ar | 165 | 90.9% |
| ticket_en | 220 | 99.1% |
| ticket_mixed | 110 | 88.2% |

## False positives

Tabayyan: 36 across 4000 documents. Naive regex: 148.

| What was flagged (non-personal value) | Tabayyan | Naive regex |
|---|---:|---:|
| order | 23 | 145 |
| tracking | 13 | 0 |
| session | 0 | 3 |

| Flagged as (Tabayyan) | Count |
|---|---:|
| credit_card | 13 |
| saudi_iqama | 9 |
| saudi_mobile | 7 |
| saudi_landline | 6 |
| saudi_national_id | 1 |

## Over-capture

Detections that hit a real value but run more than 5 non-space characters
past it. The value is protected, but ordinary words are redacted with it.

| Flagged as | Count | Example (whole detected span) |
|---|---:|---|
| arabic_name | 18 | `المستفيد أبو مشعل` |

## Examples of what is missed

Synthetic values, shown so the gaps are concrete.

| Type | Format | Outcome | Text |
|---|---|---|---|
| nid | grouped_4_4_2 | missed | `1190 7014 72;Awadh Alsuh` |
| nid | dashed_4_4_2 | missed | `1496-0720-65;Sara Alqarn` |
| mobile | (+966) 5X XXX XXXX | missed | `ick it up, his mobile (+966) 59 330 1756` |
| mobile | 05X.XXX.XXXX (dots) | missed | `9. Next of kin mobile 050.733.6882.` |
| mobile | 5XXXXXXXX (no zero) | missed | `الله، هذا رقمي الجديد 580950601 احفظه عندك` |
| landline | (01X) XXX XXXX | missed | `لبريدي 52418، للتواصل (013) 995 5874` |
| mrn | ملف المريض رقم 483920 | missed | `العنزي ⏎ ملف المريض رقم 028837 ⏎ جوال المراف` |
| mrn | File No. 483920 (no 'medical') | missed | `h Almuajjal, File No. 488102, DOB 12/04/` |
| name_ar | given + family | missed | `جوال ثامر العثيم هو 05455681` |
| name_ar | given only | missed | `بيانات الموظف ⏎ الاسم: ضاوي ⏎ رقم الهوية:` |
| name_ar | given given family | missed | `التذكرة #92311 ⏎ العميل عقاب عوض الفوزان يشتكي من تأ` |
| name_ar | given + family | partial | `026 2039,2327 ⏎ 6017803,رده الدوسري,0550067676,` |
| name_ar | given given family | partial | `154205030660 ⏎ المستفيد رده دخيل النعيمي ⏎ رقم العملية` |
| name_en | Given Family | missed | `Offer letter for Manahi Alqasabi (Iqama 2279` |
| name_en | Given Given Family | missed | `Mutlaq Dakheel Alghasham will pick i` |
| name_en | UPPERCASE | missed | `Offer letter for MOEEDH AL-ZAMIL (Iqama ٢٥٥٦` |
| dob | hijri DD/MM/YYYYهـ | missed | `٨٦٤٨٨٧٧ وتاريخ ميلادي 07/07/1400هـ` |
| dob | hijri arabic digits | missed | `688552 ⏎ Date of birth: ١٤٢١/١١/٢٨ هـ ⏎ Mobile: ` |
| dob | YYYY-MM-DD | missed | `853861 ⏎ تاريخ الميلاد: 1970-01-01 ⏎ الجوال: +96` |
| dob | DD/MM/YYYY | missed | `3717118 وتاريخ ميلادي 08/04/1972` |
| dob | DD-MM-YYYY | missed | `878496. ⏎ تاريخ الميلاد 04-11-1980. ⏎ راجع العيا` |

## Examples of false positives

| Flagged as | Actually | Text |
|---|---|---|
| credit_card | tracking | `Shipment 52007009170392 left the ` |
| saudi_mobile | order | `اح. الرقم المرجعي 0590619227` |
| saudi_iqama | order | ` استلام طلبكم رقم 2798030900. سيتم الت` |
| saudi_national_id | order | ` البلوي رقم الطلب 1108692359 وصلني الي` |
| saudi_landline | order | `:01:35 INFO batch=0147511507 rows=1422` |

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
