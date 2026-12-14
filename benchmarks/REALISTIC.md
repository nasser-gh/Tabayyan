# Realistic-phrasing benchmark

tabayyan 0.12.0, seed=2026, 4000 synthetic documents from 72 templates in 21 genres, 7232 target values. Regenerate with `python benchmarks/realistic.py --write`.

Every value is fabricated. This measures behaviour on **synthetic text with
realistic phrasing**, not on real traffic. Read [Limits](#limits) before
quoting a number.

## Headline

|  | Tabayyan | Naive regex |
|---|---:|---:|
| Supported types: values fully protected | 84.8% | 41.1% |
| Supported types: partially exposed | 0.0% | 0.0% |
| Supported types: missed | 15.2% | 58.9% |
| All types incl. unsupported: fully protected | 74.3% | 36.0% |
| False positives per 1,000 documents | 50.0 | 35.0 |
| Documents with at least one false positive | 5.0% | 3.5% |
| Precision (detections that hit a real value) | 96.4% | 94.9% |
| Detections that also swallow surrounding text | 2.1% | 0.0% |

*Supported types* are the ones Tabayyan claims to detect. *All types* adds
English names and dates of birth, which it does not detect at all. IP
addresses are scored as a target because the library detects them on
purpose, though they are a network identifier rather than personal data.

## By entity type (Tabayyan)

| Type | Values | Protected | Partial | Missed | Protected % | Correct label % |
|---|---:|---:|---:|---:|---:|---:|
| nid | 722 | 664 | 0 | 58 | 92.0% | 92.0% |
| iqama | 278 | 278 | 0 | 0 | 100.0% | 100.0% |
| iban | 612 | 612 | 0 | 0 | 100.0% | 100.0% |
| card | 221 | 221 | 0 | 0 | 100.0% | 100.0% |
| mobile | 1448 | 1299 | 0 | 149 | 89.7% | 89.6% |
| landline | 222 | 205 | 0 | 17 | 92.3% | 92.3% |
| email | 611 | 611 | 0 | 0 | 100.0% | 100.0% |
| vat | 222 | 222 | 0 | 0 | 100.0% | 90.1% |
| cr | 222 | 123 | 0 | 99 | 55.4% | 45.0% |
| mrn | 392 | 332 | 0 | 60 | 84.7% | 84.7% |
| ip | 55 | 55 | 0 | 0 | 100.0% | 100.0% |
| name_ar | 1336 | 753 | 0 | 583 | 56.4% | 56.4% |
| name_en *(unsupported)* | 556 | 0 | 0 | 556 | 0.0% | n/a |
| dob *(unsupported)* | 335 | 0 | 0 | 335 | 0.0% | n/a |

## By written format (Tabayyan)

The blended numbers above depend on how often each format appears, which is
a judgement. This table does not: read it to see exactly what is and is not
caught.

| Type | Format | Values | Protected % | Partial | Missed |
|---|---|---:|---:|---:|---:|
| nid | dashed_4_4_2 | 51 | 45.1% | 0 | 28 |
| nid | grouped_4_4_2 | 63 | 52.4% | 0 | 30 |
| nid | arabic_digits | 104 | 100.0% | 0 | 0 |
| nid | contiguous | 504 | 100.0% | 0 | 0 |
| iqama | arabic_digits | 42 | 100.0% | 0 | 0 |
| iqama | contiguous | 199 | 100.0% | 0 | 0 |
| iqama | dashed_4_4_2 | 14 | 100.0% | 0 | 0 |
| iqama | grouped_4_4_2 | 23 | 100.0% | 0 | 0 |
| iban | arabic digits | 33 | 100.0% | 0 | 0 |
| iban | contiguous | 310 | 100.0% | 0 | 0 |
| iban | dashed groups | 47 | 100.0% | 0 | 0 |
| iban | lowercase | 51 | 100.0% | 0 | 0 |
| iban | spaced groups | 171 | 100.0% | 0 | 0 |
| card | contiguous | 87 | 100.0% | 0 | 0 |
| card | dashed 4-4-4-4 | 23 | 100.0% | 0 | 0 |
| card | spaced 4-4-4-4 | 111 | 100.0% | 0 | 0 |
| mobile | (+966) 5X XXX XXXX | 21 | 0.0% | 0 | 21 |
| mobile | 05X.XXX.XXXX (dots) | 52 | 0.0% | 0 | 52 |
| mobile | 5XXXXXXXX (no zero) | 76 | 0.0% | 0 | 76 |
| mobile | +966 5X XXX XXXX | 116 | 100.0% | 0 | 0 |
| mobile | +966-5X-XXX-XXXX | 28 | 100.0% | 0 | 0 |
| mobile | +9665XXXXXXXX | 215 | 100.0% | 0 | 0 |
| mobile | 009665XXXXXXXX | 39 | 100.0% | 0 | 0 |
| mobile | 05X XXX XXXX | 155 | 100.0% | 0 | 0 |
| mobile | 05X-XXX-XXXX | 60 | 100.0% | 0 | 0 |
| mobile | 05XX XXX XXX | 51 | 100.0% | 0 | 0 |
| mobile | 05XXXXXXXX | 440 | 100.0% | 0 | 0 |
| mobile | 9665XXXXXXXX | 66 | 100.0% | 0 | 0 |
| mobile | arabic 05X XXX XXXX | 44 | 100.0% | 0 | 0 |
| mobile | arabic 05XXXXXXXX | 85 | 100.0% | 0 | 0 |
| landline | (01X) XXX XXXX | 17 | 0.0% | 0 | 17 |
| landline | +966 1X XXX XXXX | 24 | 100.0% | 0 | 0 |
| landline | +9661XXXXXXXX | 23 | 100.0% | 0 | 0 |
| landline | 01X XXX XXXX | 51 | 100.0% | 0 | 0 |
| landline | 01X-XXXXXXX | 32 | 100.0% | 0 | 0 |
| landline | 01XXXXXXXX | 75 | 100.0% | 0 | 0 |
| email | lowercase | 488 | 100.0% | 0 | 0 |
| email | mixed case | 70 | 100.0% | 0 | 0 |
| email | plus tag | 53 | 100.0% | 0 | 0 |
| vat | 15 digits | 193 | 100.0% | 0 | 0 |
| vat | arabic digits | 29 | 100.0% | 0 | 0 |
| cr | arabic digits | 38 | 50.0% | 0 | 19 |
| cr | 10 digits | 184 | 56.5% | 0 | 80 |
| mrn | File No. 483920 (no 'medical') | 23 | 0.0% | 0 | 23 |
| mrn | ملف المريض رقم 483920 | 37 | 0.0% | 0 | 37 |
| mrn | MRN 483920 | 69 | 100.0% | 0 | 0 |
| mrn | MRN#483920 | 25 | 100.0% | 0 | 0 |
| mrn | MRN: A1234567 | 85 | 100.0% | 0 | 0 |
| mrn | Medical Record No. 483920 | 24 | 100.0% | 0 | 0 |
| mrn | رقم الملف الطبي (arabic digits) | 31 | 100.0% | 0 | 0 |
| mrn | رقم الملف الطبي 483920 | 98 | 100.0% | 0 | 0 |
| ip | private IPv4 | 55 | 100.0% | 0 | 0 |
| name_ar | given only | 137 | 26.3% | 0 | 101 |
| name_ar | given + family | 462 | 28.6% | 0 | 330 |
| name_ar | given given family | 263 | 42.2% | 0 | 152 |
| name_ar | given bin given family | 247 | 100.0% | 0 | 0 |
| name_ar | given bint given family | 140 | 100.0% | 0 | 0 |
| name_ar | kunya (أبو/أم) | 87 | 100.0% | 0 | 0 |
| name_en | Given Family | 321 | 0.0% | 0 | 321 |
| name_en | Given Given Family | 113 | 0.0% | 0 | 113 |
| name_en | Given bin Given Family | 56 | 0.0% | 0 | 56 |
| name_en | UPPERCASE | 66 | 0.0% | 0 | 66 |
| dob | DD-MM-YYYY | 25 | 0.0% | 0 | 25 |
| dob | DD/MM/YYYY | 107 | 0.0% | 0 | 107 |
| dob | YYYY-MM-DD | 55 | 0.0% | 0 | 55 |
| dob | hijri DD/MM/YYYYهـ | 93 | 0.0% | 0 | 93 |
| dob | hijri arabic digits | 55 | 0.0% | 0 | 55 |

## By context (Tabayyan)

`labeled`: the value follows a word that says what it is. `bare`: it does not.

| Type | Context | Values | Protected % |
|---|---|---:|---:|
| nid | bare | 166 | 91.0% |
| nid | labeled | 556 | 92.3% |
| iqama | labeled | 278 | 100.0% |
| iban | bare | 111 | 100.0% |
| iban | labeled | 501 | 100.0% |
| card | bare | 55 | 100.0% |
| card | labeled | 166 | 100.0% |
| mobile | bare | 556 | 91.0% |
| mobile | labeled | 892 | 88.9% |
| landline | labeled | 222 | 92.3% |
| email | bare | 278 | 100.0% |
| email | labeled | 333 | 100.0% |
| vat | labeled | 222 | 100.0% |
| cr | labeled | 222 | 55.4% |
| mrn | labeled | 392 | 84.7% |
| ip | labeled | 55 | 100.0% |
| name_ar | bare | 501 | 39.9% |
| name_ar | labeled | 835 | 66.2% |
| name_en | bare | 222 | 0.0% |
| name_en | labeled | 334 | 0.0% |
| dob | labeled | 335 | 0.0% |

## By genre (Tabayyan, all types)

| Genre | Values | Protected % |
|---|---:|---:|
| bank_ar | 224 | 70.5% |
| bank_en | 110 | 100.0% |
| chat_ar | 1232 | 80.3% |
| chat_en | 224 | 66.1% |
| chat_mixed | 168 | 76.2% |
| clinical_ar | 672 | 75.7% |
| clinical_en | 392 | 51.8% |
| clinical_mixed | 224 | 95.1% |
| csv | 385 | 60.8% |
| email_ar | 728 | 73.9% |
| email_en | 728 | 67.4% |
| hr_ar | 605 | 76.7% |
| hr_en | 165 | 63.6% |
| invoice_ar | 110 | 54.5% |
| invoice_en | 165 | 100.0% |
| json | 330 | 70.3% |
| log | 275 | 95.3% |
| ticket_ar | 165 | 79.4% |
| ticket_en | 220 | 73.2% |
| ticket_mixed | 110 | 67.3% |

## False positives

Tabayyan: 200 across 4000 documents. Naive regex: 140.

| What was flagged (non-personal value) | Tabayyan | Naive regex |
|---|---:|---:|
| order | 79 | 138 |
| other text | 111 | 0 |
| tracking | 7 | 0 |
| serial | 2 | 0 |
| ref12 | 1 | 1 |
| session | 0 | 1 |

| Flagged as (Tabayyan) | Count |
|---|---:|
| arabic_name | 111 |
| saudi_cr | 55 |
| saudi_national_id | 12 |
| credit_card | 7 |
| saudi_mobile | 7 |
| saudi_iqama | 5 |
| saudi_landline | 3 |

## Over-capture

Detections that hit a real value but run more than 5 non-space characters
past it. The value is protected, but ordinary words are redacted with it.

| Flagged as | Count | Example (whole detected span) |
|---|---:|---|
| arabic_name | 114 | `عمر عبدالرحمن الزهراني يقول الطلبية` |

## Examples of what is missed

Synthetic values, shown so the gaps are concrete.

| Type | Format | Outcome | Text |
|---|---|---|---|
| nid | grouped_4_4_2 | missed | `1055 0087 57` |
| nid | dashed_4_4_2 | missed | `أن عبدالعزيز سجل مدني 1195-3918-24 يعمل لدينا ` |
| mobile | 5XXXXXXXX (no zero) | missed | ` 801253 ⏎ جوال المرافق: 539241968 ⏎ الموعد القا` |
| mobile | 05X.XXX.XXXX (dots) | missed | `5 and callback number 058.163.5401. Case 15276` |
| mobile | (+966) 5X XXX XXXX | missed | `ick it up, his mobile (+966) 50 400 7115` |
| landline | (01X) XXX XXXX | missed | `lasiri@example.com أو (016) 161 5969 تحويلة 9813` |
| cr | 10 digits | missed | `١٤٦١٧٥٣ ⏎ السجل التجاري 4030014613 ⏎ الإجمالي 84` |
| cr | arabic digits | missed | `3128023 ⏎ السجل التجاري ١٠١٠٠٨٨٩٠٩ ⏎ الإجمالي 18` |
| mrn | File No. 483920 (no 'medical') | missed | `: 1834728550 ⏎ File No. 689832 ⏎ Phone: 058 ` |
| mrn | ملف المريض رقم 483920 | missed | `نبض 20 ⏎ ملف المريض رقم 413207` |
| name_ar | given + family | missed | `جوال سعود السلمي هو 05875364` |
| name_ar | given given family | missed | `يا زياد خالد العمري رقم الطلب 8` |
| name_ar | given only | missed | `جوال سارة هو 58675548` |
| name_en | Given Family | missed | `Amal Al-Dosari will pick i` |
| name_en | Given bin Given Family | missed | `Employee: Fahad bin Ahmed Al-Anazi ⏎ National ID` |
| name_en | Given Given Family | missed | `Patient Sultan Mohammed Al-Tamimi, رقم الملف ` |
| name_en | UPPERCASE | missed | `Pt: OMAR ALMALKI \| ID 155218` |
| dob | DD-MM-YYYY | missed | `3177848 وتاريخ ميلادي 18-05-1997` |
| dob | DD/MM/YYYY | missed | `845856) تاريخ الميلاد 21/01/2008 تم تجديد عق` |
| dob | hijri DD/MM/YYYYهـ | missed | `718832 ⏎ Date of birth: 19/08/1418هـ ⏎ Mobile: +` |
| dob | YYYY-MM-DD | missed | `٠٠٣١٤٦. ⏎ تاريخ الميلاد 2004-04-26. ⏎ راجع العيا` |
| dob | hijri arabic digits | missed | `9602373 وتاريخ ميلادي ١٤٢١/١٢/٢٠ هـ` |

## Examples of false positives

| Flagged as | Actually | Text |
|---|---|---|
| saudi_cr | order | ` استلام طلبكم رقم 3826538453. سيتم الت` |
| arabic_name | other text | `اسم المريضة: عبدالرحم` |
| saudi_iqama | order | `Example.Com order 2064197110` |
| credit_card | tracking | `Shipment 39506460298871 left the ` |
| saudi_mobile | serial | `الرقم التسلسلي 055 579 4858 والرقم ال` |
| saudi_national_id | order | `ment_failed order=1671519716 amount=98` |
| saudi_mobile | order | `:05:59 INFO batch=0528300269 rows=1743` |
| saudi_landline | order | `Order 0143659903 \| SKU PN-` |
| saudi_mobile | ref12 | `2 9214 request_id=966572734624` |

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
- **Format mix is a judgement.** Use the per-format table, not the blended
  percentage, to predict behaviour on your own data.
- **Names are drawn from short lists** of common given and family names.
  Recall on rarer names will be lower than shown.
- **A random order number can be a valid ID.** About one in ten random
  10-digit numbers starting with 1 or 2 passes the National ID checksum.
  Those appear here as false positives; in practice they cannot be told
  apart from a real ID without context.
- **No other tools are compared here.** Only a naive regex floor.
