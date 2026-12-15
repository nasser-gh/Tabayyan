"""Realistic-phrasing corpus for the benchmark in `realistic.py`.

Every value is fabricated. Identifiers satisfy their public checksum (as real
ones do) but are random: none is issued to, or traceable to, any person or
organisation. Names are random pairings of common given and family names.
Email domains are reserved example domains.

What this corpus is for: `recall.py` embeds one clean value in a little noise.
Real text is messier. Here identifiers appear the way people type them
(spaced, dashed, Arabic-Indic digits, with and without a label) inside
documents shaped like the ones an LLM pipeline actually receives: chat
messages, emails, clinical notes, bank notifications, HR letters, support
tickets, logs and structured dumps. Each document also carries ordinary
non-personal numbers (order numbers, timestamps, amounts) so that false
positives are measured in the same text as recall.

What it is not: real data. The phrasing and the mix of formats are the
author's judgement, and the same person wrote the detectors. See the
"Limits" section of REALISTIC.md.

A template is a string with slots:
    {mobile}            a personal-data value, format sampled per type
    {nid:labeled}       same, with a tag recorded for the per-context table
    {~order}            a NON-personal value (tracked to attribute false positives)
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

from tabayyan.checksums import iban_check_digits, luhn_check_digit, saudi_id_check_digit

_AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def _ar(s: str) -> str:
    return s.translate(_AR_DIGITS)


def _d(rng: random.Random, n: int) -> str:
    return "".join(str(rng.randint(0, 9)) for _ in range(n))


# --- names -----------------------------------------------------------------
MALE_AR = ["محمد", "عبدالله", "فهد", "خالد", "سلطان", "فيصل", "سعود", "تركي", "ناصر", "بندر",
           "عبدالعزيز", "عبدالرحمن", "أحمد", "علي", "سعد", "ماجد", "نايف", "مشعل", "يوسف",
           "إبراهيم", "عمر", "حسن", "صالح", "راشد", "وليد", "طلال", "هاني", "زياد", "ريان", "مازن"]
FEMALE_AR = ["نورة", "سارة", "ريم", "هيفاء", "منيرة", "الجوهرة", "لطيفة", "مها", "أمل", "هند",
             "دانة", "لمى", "غادة", "شهد", "رهف", "جواهر", "العنود", "وفاء", "حصة", "موضي"]
FAMILY_AR = ["القحطاني", "العتيبي", "الدوسري", "الشهري", "الزهراني", "الحربي", "المطيري",
             "الشمري", "العنزي", "السبيعي", "البقمي", "المالكي", "الأحمدي", "العمري", "السلمي",
             "الجهني", "البلوي", "الرشيدي", "الخالدي", "العسيري", "القرني", "اليامي", "النعيمي",
             "التميمي", "الحازمي", "العمودي", "الصبان", "كردي", "فلمبان", "نصيف"]
MALE_EN = ["Mohammed", "Abdullah", "Fahad", "Khalid", "Sultan", "Faisal", "Saud", "Turki",
           "Nasser", "Bandar", "Abdulaziz", "Abdulrahman", "Ahmed", "Ali", "Saad", "Majed",
           "Naif", "Yousef", "Ibrahim", "Omar"]
FEMALE_EN = ["Noura", "Sara", "Reem", "Haifa", "Munira", "Latifa", "Maha", "Amal", "Hind", "Dana"]
FAMILY_EN = ["Al-Qahtani", "Alotaibi", "Al-Dosari", "Alshehri", "Al-Zahrani", "Alharbi",
             "Al-Mutairi", "Alshammari", "Al-Anazi", "Al-Subaie", "Almalki", "Al-Amri",
             "Aljuhani", "Al-Asiri", "Alqarni", "Al-Tamimi"]
# Held-out names. Real, but less common, and DELIBERATELY ABSENT from the
# library's name lexicon (tests enforce this). A lexicon always has gaps; this
# slice measures what happens in them, so that name recall is not reported
# only on names the lexicon was built to contain.
RARE_MALE_AR = ["هذال", "مطلق", "غازي", "عايض", "مسفر", "دخيل", "شافي", "معيض", "عوض", "مرزوق",
                "حمود", "عطية", "مناحي", "فلاح", "عقاب", "ثامر", "ضاوي", "رده", "سفر", "مفرح"]
RARE_FEMALE_AR = ["وضحى", "مزنة", "نوير", "شيخة", "قماشة", "عذاري", "طرفة", "هيلة", "صيتة", "بخيتة"]
RARE_FAMILY_AR = ["الغشام", "الحميدان", "العجاجي", "المقبل", "البراك", "الفوزان", "الجريسي",
                  "السحيباني", "الخريجي", "المهيدب", "العثيم", "الدغيثر", "الربيعان", "الزامل",
                  "القصبي", "الحقباني", "المزروع", "العبيكان", "الشثري", "المعجل"]

# The same held-out idea for names in Latin script, kept out of the library's
# Latin name lexicon. These are the Arabic lists above, romanised.
RARE_MALE_EN = ["Hathal", "Mutlaq", "Ghazi", "Ayedh", "Misfer", "Dakheel", "Shafi", "Moeedh", "Awadh",
                "Marzouq", "Hamoud", "Atiyah", "Manahi", "Falah", "Oqab", "Thamer", "Dhawi", "Raddah",
                "Safar", "Mufreh"]
RARE_FEMALE_EN = ["Wadha", "Muznah", "Nuwayyir", "Shaikhah", "Qumasha", "Athari", "Tarfah", "Hailah",
                  "Seetah", "Bakheeta"]
RARE_FAMILY_EN = ["Al-Ghasham", "Al-Humaidan", "Al-Ajaji", "Al-Muqbil", "Al-Barrak", "Al-Fawzan",
                  "Al-Juraisi", "Al-Suhaibani", "Al-Kharaiji", "Al-Muhaidib", "Al-Othaim",
                  "Al-Dughaither", "Al-Rubaian", "Al-Zamil", "Al-Qasabi", "Al-Haqbani", "Al-Mazrou",
                  "Al-Obaikan", "Al-Shathri", "Al-Muajjal"]
# The same name has several Latin spellings. Each common given name is
# rendered in one of its usual forms.
SPELLINGS_EN = {
    "Mohammed": ["Mohammed", "Mohammad", "Muhammad", "Mohamed"], "Abdullah": ["Abdullah", "Abdallah"],
    "Fahad": ["Fahad", "Fahd"], "Khalid": ["Khalid", "Khaled"], "Faisal": ["Faisal", "Faysal"],
    "Nasser": ["Nasser", "Nasir", "Naser"], "Abdulaziz": ["Abdulaziz", "Abdul Aziz", "Abdul-Aziz"],
    "Abdulrahman": ["Abdulrahman", "Abdul Rahman", "Abdelrahman"], "Ahmed": ["Ahmed", "Ahmad"],
    "Majed": ["Majed", "Majid"], "Naif": ["Naif", "Nayef"], "Yousef": ["Yousef", "Yousif", "Yusuf"],
    "Omar": ["Omar", "Omer"], "Noura": ["Noura", "Nora", "Norah"], "Sara": ["Sara", "Sarah"],
    "Munira": ["Munira", "Muneera"], "Latifa": ["Latifa", "Lateefa"],
}

# Which pool the name being rendered draws from. Set by render() per slot.
#   common  given and family from the common lists
#   mixed   exactly one part from the held-out lists
#   rare    both parts from the held-out lists
NAME_POOLS = [("common", 60), ("mixed", 20), ("rare", 20)]
_pool = {"given": "common", "family": "common"}

_EMAIL_DOMAINS = ["example.com", "example.sa", "example.org", "mail.example.net", "corp.example"]


# --- value formats ---------------------------------------------------------
# Each entry: (format name, weight, renderer). Weights are a judgement about
# how often each form turns up; every format is also reported on its own, so
# no conclusion depends on the weights.
def _saudi_id(rng, lead: str) -> str:
    body = lead + _d(rng, 8)
    return body + str(saudi_id_check_digit(body))


def _nid_formats(lead: str):
    return [
        ("contiguous", 70, lambda r: _saudi_id(r, lead)),
        ("arabic_digits", 15, lambda r: _ar(_saudi_id(r, lead))),
        ("grouped_4_4_2", 9, lambda r: (lambda v: f"{v[:4]} {v[4:8]} {v[8:]}")(_saudi_id(r, lead))),
        ("dashed_4_4_2", 6, lambda r: (lambda v: f"{v[:4]}-{v[4:8]}-{v[8:]}")(_saudi_id(r, lead))),
    ]


def _mob(rng) -> str:
    """The 9-digit national number: 5X XXX XXXX."""
    return "5" + rng.choice("0345689") + _d(rng, 7)


_MOBILE = [
    ("05XXXXXXXX", 30, lambda r: "0" + _mob(r)),
    ("+9665XXXXXXXX", 14, lambda r: "+966" + _mob(r)),
    ("9665XXXXXXXX", 5, lambda r: "966" + _mob(r)),
    ("009665XXXXXXXX", 3, lambda r: "00966" + _mob(r)),
    ("05X XXX XXXX", 10, lambda r: (lambda n: f"0{n[:2]} {n[2:5]} {n[5:]}")(_mob(r))),
    ("05X-XXX-XXXX", 5, lambda r: (lambda n: f"0{n[:2]}-{n[2:5]}-{n[5:]}")(_mob(r))),
    ("05XX XXX XXX", 4, lambda r: (lambda n: f"0{n[:3]} {n[3:6]} {n[6:]}")(_mob(r))),
    ("+966 5X XXX XXXX", 8, lambda r: (lambda n: f"+966 {n[:2]} {n[2:5]} {n[5:]}")(_mob(r))),
    ("+966-5X-XXX-XXXX", 2, lambda r: (lambda n: f"+966-{n[:2]}-{n[2:5]}-{n[5:]}")(_mob(r))),
    ("(+966) 5X XXX XXXX", 2, lambda r: (lambda n: f"(+966) {n[:2]} {n[2:5]} {n[5:]}")(_mob(r))),
    ("arabic 05XXXXXXXX", 6, lambda r: _ar("0" + _mob(r))),
    ("arabic 05X XXX XXXX", 3, lambda r: _ar((lambda n: f"0{n[:2]} {n[2:5]} {n[5:]}")(_mob(r)))),
    ("5XXXXXXXX (no zero)", 5, lambda r: _mob(r)),
    ("05X.XXX.XXXX (dots)", 3, lambda r: (lambda n: f"0{n[:2]}.{n[2:5]}.{n[5:]}")(_mob(r))),
]


def _land(rng) -> str:
    return "1" + rng.choice("1234567") + _d(rng, 7)


_LANDLINE = [
    ("01XXXXXXXX", 35, lambda r: "0" + _land(r)),
    ("01X XXX XXXX", 25, lambda r: (lambda n: f"0{n[:2]} {n[2:5]} {n[5:]}")(_land(r))),
    ("01X-XXXXXXX", 12, lambda r: (lambda n: f"0{n[:2]}-{n[2:]}")(_land(r))),
    ("+966 1X XXX XXXX", 15, lambda r: (lambda n: f"+966 {n[:2]} {n[2:5]} {n[5:]}")(_land(r))),
    ("(01X) XXX XXXX", 8, lambda r: (lambda n: f"(0{n[:2]}) {n[2:5]} {n[5:]}")(_land(r))),
    ("+9661XXXXXXXX", 5, lambda r: "+966" + _land(r)),
]


def _iban(rng) -> str:
    bban = _d(rng, 20)
    return "SA" + iban_check_digits("SA", bban) + bban


def _groups(v: str, sep: str) -> str:
    return sep.join(v[i:i + 4] for i in range(0, len(v), 4))


_IBAN = [
    ("contiguous", 50, _iban),
    ("spaced groups", 30, lambda r: _groups(_iban(r), " ")),
    ("dashed groups", 8, lambda r: _groups(_iban(r), "-")),
    ("lowercase", 7, lambda r: _iban(r).lower()),
    ("arabic digits", 5, lambda r: "SA" + _ar(_iban(r)[2:])),
]


def _card(rng) -> str:
    body = rng.choice(["4", "5"]) + _d(rng, 14)
    return body + str(luhn_check_digit(body))


_CARD = [
    ("contiguous", 40, _card),
    ("spaced 4-4-4-4", 45, lambda r: _groups(_card(r), " ")),
    ("dashed 4-4-4-4", 15, lambda r: _groups(_card(r), "-")),
]


def _email(rng) -> str:
    first = rng.choice(MALE_EN + FEMALE_EN).lower()
    family = rng.choice(FAMILY_EN).lower().replace("-", "")
    local = rng.choice([
        f"{first}.{family}", f"{first}{rng.randint(1, 99)}", f"{first[0]}.{family}",
        f"{first}_{family}", f"{family}.{first}{rng.randint(80, 99)}",
    ])
    return f"{local}@{rng.choice(_EMAIL_DOMAINS)}"


_EMAIL = [
    ("lowercase", 80, _email),
    ("mixed case", 12, lambda r: _email(r).title()),
    ("plus tag", 8, lambda r: (lambda e: e.replace("@", "+work@"))(_email(r))),
]

# A renderer may return (prefix, value, suffix): only `value` is the personal
# datum and only its span is scored. The label is part of how MRNs are written,
# so it belongs to the format, not to the gold span.
_MRN = [
    ("MRN: A1234567", 22, lambda r: ("MRN: ", f"{r.choice('ABCKM')}{_d(r, 7)}", "")),
    ("MRN 483920", 18, lambda r: ("MRN ", _d(r, 6), "")),
    ("MRN#483920", 6, lambda r: ("MRN#", _d(r, 6), "")),
    ("Medical Record No. 483920", 8, lambda r: ("Medical Record No. ", _d(r, 6), "")),
    ("رقم الملف الطبي 483920", 22, lambda r: ("رقم الملف الطبي ", _d(r, 6), "")),
    ("رقم الملف الطبي (arabic digits)", 8, lambda r: ("رقم الملف الطبي ", _ar(_d(r, 6)), "")),
    ("ملف المريض رقم 483920", 10, lambda r: ("ملف المريض رقم ", _d(r, 6), "")),
    ("File No. 483920 (no 'medical')", 6, lambda r: ("File No. ", _d(r, 6), "")),
]

_VAT = [
    ("15 digits", 85, lambda r: "3" + _d(r, 13) + "3"),
    ("arabic digits", 15, lambda r: _ar("3" + _d(r, 13) + "3")),
]

_CR = [
    ("10 digits", 85, lambda r: r.choice(["1010", "4030", "2050", "1131"]) + _d(r, 6)),
    ("arabic digits", 15, lambda r: _ar(r.choice(["1010", "4030", "2050"]) + _d(r, 6))),
]


def _m(rng):
    return rng.choice(RARE_MALE_AR if _pool["given"] == "rare" else MALE_AR)


def _f(rng):
    return rng.choice(RARE_FEMALE_AR if _pool["given"] == "rare" else FEMALE_AR)


def _any(rng):
    return _m(rng) if rng.random() < 0.6 else _f(rng)


def _fam(rng):
    return rng.choice(RARE_FAMILY_AR if _pool["family"] == "rare" else FAMILY_AR)


def _set_name_pool(rng) -> str:
    """Choose the pool for the next Arabic name and return its label."""
    total = sum(w for _, w in NAME_POOLS)
    x, label = rng.uniform(0, total), NAME_POOLS[-1][0]
    for name, weight in NAME_POOLS:
        x -= weight
        if x <= 0:
            label = name
            break
    if label == "mixed":
        rare_part = rng.choice(["given", "family"])
        _pool["given"] = "rare" if rare_part == "given" else "common"
        _pool["family"] = "rare" if rare_part == "family" else "common"
    else:
        _pool["given"] = _pool["family"] = label
    return label


_NAME_AR = [
    ("given + family", 34, lambda r: f"{_any(r)} {_fam(r)}"),
    ("given bin given family", 18, lambda r: f"{_m(r)} بن {_m(r)} {_fam(r)}"),
    ("given given family", 20, lambda r: f"{_m(r)} {_m(r)} {_fam(r)}"),
    ("given bint given family", 12, lambda r: f"{_f(r)} بنت {_m(r)} {_fam(r)}"),
    ("given only", 10, lambda r: _any(r)),
    ("kunya (أبو/أم)", 6, lambda r: f"{r.choice(['أبو', 'أم'])} {_m(r)}"),
]

# Latin-script names. The pool and the spelling are chosen with a second
# random stream, so adding them left every other value in the corpus unchanged.
_rng_en = random.Random(0)


def _en_given(rng, common, rare):
    name = rng.choice(common)
    if _pool["given"] == "rare":
        return _rng_en.choice(rare)
    return _rng_en.choice(SPELLINGS_EN.get(name, [name]))


def _en_fam(rng):
    name = rng.choice(FAMILY_EN)
    if _pool["family"] == "rare":
        name = _rng_en.choice(RARE_FAMILY_EN)
    stem = name[3:] if name.startswith("Al-") else name[2:].capitalize()
    style = _rng_en.choices(["Al-{}", "Al{}", "Al {}", "Al{}c"], weights=[35, 35, 20, 10])[0]
    if style == "Al{}":
        return "Al" + stem.lower()
    if style == "Al{}c":
        return "Al" + stem
    return style.format(stem)


_NAME_EN = [
    ("Given Family", 60, lambda r: f"{_en_given(r, MALE_EN + FEMALE_EN, RARE_MALE_EN + RARE_FEMALE_EN)} {_en_fam(r)}"),
    ("Given Given Family", 20,
     lambda r: f"{_en_given(r, MALE_EN, RARE_MALE_EN)} {_en_given(r, MALE_EN, RARE_MALE_EN)} {_en_fam(r)}"),
    ("Given bin Given Family", 10,
     lambda r: f"{_en_given(r, MALE_EN, RARE_MALE_EN)} bin {_en_given(r, MALE_EN, RARE_MALE_EN)} {_en_fam(r)}"),
    ("UPPERCASE", 10, lambda r: f"{_en_given(r, MALE_EN, RARE_MALE_EN)} {_en_fam(r)}".upper()),
]


def _greg(rng):
    return rng.randint(1955, 2008), rng.randint(1, 12), rng.randint(1, 28)


def _hijri(rng):
    return rng.randint(1375, 1429), rng.randint(1, 12), rng.randint(1, 29)


_DOB = [
    ("DD/MM/YYYY", 30, lambda r: (lambda y, m, d: f"{d:02d}/{m:02d}/{y}")(*_greg(r))),
    ("YYYY-MM-DD", 20, lambda r: (lambda y, m, d: f"{y}-{m:02d}-{d:02d}")(*_greg(r))),
    ("DD-MM-YYYY", 10, lambda r: (lambda y, m, d: f"{d:02d}-{m:02d}-{y}")(*_greg(r))),
    ("hijri DD/MM/YYYYهـ", 25, lambda r: ("", (lambda y, m, d: f"{d:02d}/{m:02d}/{y}")(*_hijri(r)), "هـ")),
    ("hijri arabic digits", 15, lambda r: ("", _ar((lambda y, m, d: f"{y}/{m:02d}/{d:02d}")(*_hijri(r))), " هـ")),
]

PII_FORMATS = {
    "nid": _nid_formats("1"),
    "iqama": _nid_formats("2"),
    "mobile": _MOBILE,
    "landline": _LANDLINE,
    "iban": _IBAN,
    "card": _CARD,
    "email": _EMAIL,
    "mrn": _MRN,
    "vat": _VAT,
    "cr": _CR,
    "name_ar": _NAME_AR,
    "name_en": _NAME_EN,
    "dob": _DOB,
    # Not personal data in itself, but a value the library detects on purpose
    # (network category), so it is scored as a target rather than as noise.
    "ip": [("private IPv4", 100, lambda r: f"10.{r.randint(0, 255)}.{r.randint(0, 255)}.{r.randint(1, 254)}")],
}

# Types the library does not claim to detect. They are in the corpus on
# purpose: a benchmark that only contains what the tool supports flatters it.
UNSUPPORTED: set = set()

# Non-personal values that look numeric. Used to attribute false positives.
NOISE = {
    "order": lambda r: _d(r, 10),
    "order_short": lambda r: _d(r, 7),
    "ref12": lambda r: _d(r, 12),
    "invoice": lambda r: f"INV-{r.randint(2023, 2026)}-{_d(r, 6)}",
    "ticket": lambda r: f"#{_d(r, 5)}",
    "ts": lambda r: f"{r.randint(2024, 2026)}-{r.randint(1, 12):02d}-{r.randint(1, 28):02d} "
                    f"{r.randint(0, 23):02d}:{r.randint(0, 59):02d}:{r.randint(0, 59):02d}",
    "ts_dmy": lambda r: f"{r.randint(1, 28):02d}-{r.randint(1, 12):02d}-{r.randint(2024, 2026)} "
                        f"{r.randint(0, 23):02d}:{r.randint(0, 59):02d}",
    "date": lambda r: f"{r.randint(1, 28):02d}/{r.randint(1, 12):02d}/{r.randint(2024, 2026)}",
    "amount": lambda r: f"{r.randint(1, 99)},{_d(r, 3)}.{_d(r, 2)}",
    "amount_plain": lambda r: str(r.randint(50, 250000)),
    "qty": lambda r: str(r.randint(1, 40)),
    "postal": lambda r: _d(r, 5),
    "building": lambda r: _d(r, 4),
    "version": lambda r: f"{r.randint(1, 9)}.{r.randint(0, 30)}.{r.randint(0, 99)}",
    "pct": lambda r: f"{r.randint(1, 99)}%",
    "ext": lambda r: _d(r, 4),
    "sku": lambda r: f"{r.choice(['SKU', 'PN', 'ITM'])}-{_d(r, 8)}",
    "tracking": lambda r: _d(r, 14),
    "serial": lambda r: f"{_d(r, 3)} {_d(r, 3)} {_d(r, 4)}",
    "session": lambda r: "".join(r.choice("0123456789abcdef") for _ in range(24)),
}

# --- document templates ----------------------------------------------------
# (genre, template). Tags after ':' describe the context the value sits in.
TEMPLATES: list[tuple[str, str]] = [
    # chat / messaging, Arabic
    ("chat_ar", "هلا والله، هذا رقمي الجديد {mobile:bare} احفظه عندك"),
    ("chat_ar", "ارسل لي على {mobile:bare} واتساب اذا وصلت"),
    ("chat_ar", "جوال {name_ar:bare} هو {mobile:labeled} كلمه بكرة الصبح"),
    ("chat_ar", "حولت لك {~amount_plain} ريال على الآيبان {iban:labeled} تأكد وصلت"),
    ("chat_ar", "يا {name_ar:bare} رقم الطلب {~order} وصلني اليوم، والمندوب جواله {mobile:labeled}"),
    ("chat_ar", "ابشر، هويتي {nid:labeled} وتاريخ ميلادي {dob:labeled}"),
    ("chat_ar", "الحساب باسم {name_ar:labeled} والآيبان {iban:bare}"),
    ("chat_ar", "كلم {name_ar:bare} على {mobile:bare} او على الثابت {landline:labeled}"),
    ("chat_ar", "ايميلي {email:labeled} ارسل عليه العقد"),
    ("chat_ar", "الموعد {~date} الساعة 4، ورقم الحجز {~order_short}"),
    ("chat_ar", "{name_ar:bare} يقول الطلبية {~qty} كراتين وبتوصل {~date}"),
    ("chat_ar", "رقم اقامة العامل {iqama:labeled} وجواله {mobile:labeled}"),
    ("chat_ar", "{mobile:bare}\nهذا رقم السباك"),
    ("chat_ar", "{nid:bare}"),
    ("chat_ar", "خذ الرقم {mobile:bare} والايميل {email:bare}"),
    # chat, English / mixed
    ("chat_en", "Hi, my number is {mobile:labeled}, call me after 5"),
    ("chat_en", "pls send the invoice to {email:bare} order {~order}"),
    ("chat_en", "{name_en:bare} will pick it up, his mobile {mobile:labeled}"),
    ("chat_mixed", "تم التحويل، IBAN: {iban:labeled} amount {~amount} SAR"),
    ("chat_mixed", "meeting مع {name_ar:bare} بكرة، رقمه {mobile:bare}"),
    # email, formal Arabic
    ("email_ar", "السلام عليكم ورحمة الله\n\nنفيدكم بأن الموظف {name_ar:labeled} رقم الهوية {nid:labeled} "
                 "قد باشر العمل بتاريخ {~date}.\nللتواصل: {email:labeled} أو {landline:labeled} تحويلة {~ext}.\n\nوتقبلوا تحياتنا"),
    ("email_ar", "سعادة المدير العام\n\nإشارة إلى المعاملة رقم {~order_short} وتاريخ {~date}، نأمل تحويل مستحقات "
                 "المقاول على الحساب {iban:labeled} لدى البنك.\nالسجل التجاري {cr:labeled} والرقم الضريبي {vat:labeled}.\n"),
    ("email_ar", "الأخ {name_ar:labeled} المحترم\nمرفق لكم كشف الحساب عن شهر {~qty}. إجمالي المبلغ {~amount} ريال.\n"
                 "في حال وجود استفسار يرجى الاتصال على {mobile:labeled}."),
    ("email_ar", "نود إشعاركم بأن السيدة {name_ar:labeled} (إقامة رقم {iqama:labeled}) تاريخ الميلاد {dob:labeled} "
                 "تم تجديد عقدها حتى {~date}."),
    ("email_ar", "تم استلام طلبكم رقم {~order}. سيتم التواصل معكم على الرقم {mobile:labeled} خلال {~qty} أيام عمل."),
    # email, English
    ("email_en", "Dear {name_en:labeled},\n\nYour request {~ticket} has been received. We will contact you at "
                 "{mobile:labeled} or {email:labeled}.\n\nRegards"),
    ("email_en", "Please update the vendor record: CR {cr:labeled}, VAT number {vat:labeled}, IBAN {iban:labeled}. "
                 "PO {~order} dated {~date}."),
    ("email_en", "Employee: {name_en:labeled}\nNational ID: {nid:labeled}\nDate of birth: {dob:labeled}\n"
                 "Mobile: {mobile:labeled}\nStart date: {~date}"),
    ("email_en", "Hi team, the customer {name_en:bare} ({email:bare}) reports build {~version} fails. Ticket {~ticket}."),
    ("email_en", "Refund of SAR {~amount} issued to card {card:labeled} on {~date}. Reference {~ref12}."),
    # clinical notes
    ("clinical_ar", "المريض {name_ar:labeled}، {mrn:labeled}، هوية {nid:labeled}.\nتاريخ الميلاد {dob:labeled}.\n"
                    "راجع العيادة بتاريخ {~date} ويشكو من ألم في الصدر. تم طلب تحليل."),
    ("clinical_ar", "اسم المريضة: {name_ar:labeled}\n{mrn:labeled}\nجوال المرافق: {mobile:labeled}\nالموعد القادم {~date}"),
    ("clinical_ar", "تقرير طبي\nالاسم {name_ar:labeled} رقم الإقامة {iqama:labeled}\nالضغط 120/80 والنبض {~qty}\n{mrn:labeled}"),
    ("clinical_en", "Patient {name_en:labeled}, {mrn:labeled}, DOB {dob:labeled}. Admitted {~date}. "
                    "BP 130/85, HR {~qty}. Next of kin mobile {mobile:labeled}."),
    ("clinical_en", "Pt: {name_en:labeled} | ID {nid:labeled} | {mrn:labeled}\nDx: T2DM. Rx metformin 500 mg. F/U in {~qty} wks."),
    ("clinical_mixed", "Patient name: {name_ar:labeled}\nNational ID: {nid:labeled}\n{mrn:labeled}\nPhone: {mobile:labeled}"),
    ("clinical_ar", "تم تحويل {name_ar:bare} إلى قسم الباطنة، {mrn:labeled}، سرير {~qty}"),
    # bank notifications
    ("bank_ar", "عزيزي العميل، تم خصم {~amount} ريال من بطاقتك المنتهية بـ {~ext} لدى {~sku} بتاريخ {~date}"),
    ("bank_ar", "تحويل صادر\nمبلغ {~amount} ريال\nإلى {iban:labeled}\nالمستفيد {name_ar:labeled}\nرقم العملية {~ref12}"),
    ("bank_ar", "تم إضافة المستفيد {name_ar:labeled} آيبان {iban:labeled} بنجاح. الرقم المرجعي {~order}"),
    ("bank_en", "Transfer of SAR {~amount} to {iban:bare} completed. Ref {~ref12}. Balance SAR {~amount}."),
    ("bank_en", "Card {card:bare} was charged SAR {~amount} at {~sku} on {~ts_dmy}"),
    ("bank_ar", "رمز التحقق {~ext} لا تشاركه مع أحد. عملية شراء بمبلغ {~amount_plain} ريال"),
    # HR / government style
    ("hr_ar", "خطاب تعريف\nنفيد بأن {name_ar:labeled} سجل مدني {nid:labeled} يعمل لدينا بوظيفة محاسب منذ {~date} "
              "براتب شهري {~amount} ريال."),
    ("hr_ar", "بيانات الموظف\nالاسم: {name_ar:labeled}\nرقم الهوية: {nid:labeled}\nتاريخ الميلاد: {dob:labeled}\n"
              "الجوال: {mobile:labeled}\nالبريد: {email:labeled}\nالآيبان: {iban:labeled}"),
    ("hr_ar", "إشعار نقل كفالة للعامل {name_ar:labeled} رقم الإقامة {iqama:labeled} اعتباراً من {~date}"),
    ("hr_en", "Offer letter for {name_en:labeled} (Iqama {iqama:labeled}). Salary SAR {~amount} monthly. "
              "Contact HR on {landline:labeled} ext {~ext}."),
    ("hr_ar", "العنوان الوطني: مبنى {~building} الرمز البريدي {~postal}، للتواصل {landline:labeled}"),
    # support tickets
    ("ticket_ar", "التذكرة {~ticket}\nالعميل {name_ar:labeled} يشتكي من تأخر الشحنة رقم {~tracking}. "
                  "رقم التواصل {mobile:labeled}"),
    ("ticket_en", "Ticket {~ticket}: user {email:bare} cannot log in since {~ts}. App version {~version}. "
                  "Session {~session}."),
    ("ticket_ar", "العميل يطلب استرجاع المبلغ {~amount_plain} ريال على بطاقته {card:labeled}، رقم الطلب {~order}"),
    ("ticket_mixed", "Customer: {name_ar:bare} / {mobile:bare} / order {~order} / قيمة الطلب {~amount}"),
    ("ticket_en", "Caller {name_en:bare} gave ID {nid:bare} and callback number {mobile:bare}. Case {~order_short}."),
    # logs and structured dumps
    ("log", "{~ts} INFO user_login email={email:labeled} ip={ip:labeled} session={~session} took {~qty}ms"),
    ("log", "{~ts} WARN otp_sent msisdn={mobile:labeled} request_id={~ref12}"),
    ("log", "{~ts} ERROR payment_failed order={~order} amount={~amount} card={card:labeled}"),
    ("log", "{~ts} INFO kyc_check national_id={nid:labeled} result=pass duration={~qty}"),
    ("json", '{{"name": "{name_ar:labeled}", "national_id": "{nid:labeled}", "mobile": "{mobile:labeled}", '
             '"order_id": "{~order}", "total": {~amount_plain}}}'),
    ("json", '{{"customer": "{name_en:labeled}", "email": "{email:labeled}", "iban": "{iban:labeled}", '
             '"invoice": "{~invoice}", "created": "{~ts}"}}'),
    ("csv", "id,name,mobile,amount\n{~order_short},{name_ar:bare},{mobile:bare},{~amount_plain}\n"
            "{~order_short},{name_ar:bare},{mobile:bare},{~amount_plain}"),
    ("csv", "{nid:bare};{name_en:bare};{email:bare};{~date};{~amount_plain}"),
    # invoices / commercial
    ("invoice_ar", "فاتورة ضريبية رقم {~invoice}\nالرقم الضريبي للبائع {vat:labeled}\nالسجل التجاري {cr:labeled}\n"
                   "الإجمالي {~amount} ريال شامل الضريبة {~pct}"),
    ("invoice_en", "Tax invoice {~invoice}. Seller VAT No. {vat:labeled}. CR No. {cr:labeled}. Total SAR {~amount}. "
                   "Bank: {iban:labeled}"),
    ("invoice_ar", "أمر شراء {~order}\nالصنف {~sku} الكمية {~qty} السعر {~amount}\nالتسليم {~date}"),
    # documents with no personal data at all
    ("negative", "تم تحديث النظام إلى الإصدار {~version} بتاريخ {~ts}. عدد الطلبات المعالجة {~amount_plain}."),
    ("negative", "Shipment {~tracking} left the warehouse at {~ts_dmy}. Items: {~qty}. Weight {~qty} kg."),
    ("negative", "الرقم التسلسلي {~serial} والرقم المرجعي {~ref12} للجهاز الجديد، الضمان {~qty} شهر"),
    ("negative", "Order {~order} | SKU {~sku} | qty {~qty} | total {~amount} | invoice {~invoice}"),
    ("negative", "اجتماع اللجنة يوم {~date} لمناقشة الميزانية البالغة {~amount} ريال ونسبة الإنجاز {~pct}"),
    ("negative", "{~ts} INFO batch={~order} rows={~amount_plain} checksum={~session} status=ok"),
    ("negative", "رقم المعاملة {~order} ورقم الصادر {~order_short} بتاريخ {~date}"),
    ("negative", "Build {~version} deployed. Request id {~ref12}. Latency p99 {~qty} ms. Error rate {~pct}."),
    # dates of birth with less usual labels, and with no label at all. The
    # last two are missed by design: nothing in the text says the date is a
    # birth date. They are here so that the reported rate is not 100% only
    # because every date in the corpus was labelled the way the detector expects.
    ("hr_ar", "الموظف {name_ar:labeled} من مواليد {dob:labeled} يباشر العمل بتاريخ {~date}"),
    ("chat_en", "she was born {dob:labeled}, her ID is {nid:bare}"),
    ("json", '{{"birthDate": "{dob:labeled}", "nationalId": "{nid:labeled}"}}'),
    ("csv", "{nid:bare};{name_ar:bare};{dob:bare};{mobile:bare}"),
    ("clinical_en", "{name_en:bare} | {dob:bare} | {mrn:labeled} | seen {~date}"),
]

_SLOT = re.compile(r"\{(~?)([a-z_0-9]+)(?::([a-z_]+))?\}")


@dataclass
class Span:
    start: int
    end: int
    type: str
    format: str = ""
    context: str = ""
    pool: str = ""          # names only: common | mixed | rare


@dataclass
class Document:
    genre: str
    text: str
    gold: list = field(default_factory=list)      # personal-data spans
    noise: list = field(default_factory=list)     # non-personal numeric spans


def _pick(rng: random.Random, formats):
    total = sum(w for _, w, _ in formats)
    x = rng.uniform(0, total)
    for name, weight, render in formats:
        x -= weight
        if x <= 0:
            return name, render
    return formats[-1][0], formats[-1][2]


def render(rng: random.Random, genre: str, template: str) -> Document:
    """Fill a template, recording the exact span of every value."""
    doc = Document(genre=genre, text="")
    out: list[str] = []
    pos = 0
    cursor = 0
    template = template.replace("{{", "\x00").replace("}}", "\x01")
    for m in _SLOT.finditer(template):
        literal = template[cursor:m.start()].replace("\x00", "{").replace("\x01", "}")
        out.append(literal)
        pos += len(literal)
        is_noise, kind, tag = m.group(1) == "~", m.group(2), m.group(3) or ""
        if is_noise:
            value = NOISE[kind](rng)
            doc.noise.append(Span(pos, pos + len(value), kind))
        else:
            fmt, renderer = _pick(rng, PII_FORMATS[kind])
            if kind == "name_ar":
                pool = _set_name_pool(rng)
            elif kind == "name_en":
                pool = _set_name_pool(_rng_en)
            else:
                pool = ""
            rendered = renderer(rng)
            prefix, value, suffix = rendered if isinstance(rendered, tuple) else ("", rendered, "")
            out.append(prefix)
            pos += len(prefix)
            doc.gold.append(Span(pos, pos + len(value), kind, fmt, tag, pool))
            out.append(value)
            pos += len(value)
            out.append(suffix)
            pos += len(suffix)
            cursor = m.end()
            continue
        out.append(value)
        pos += len(value)
        cursor = m.end()
    out.append(template[cursor:].replace("\x00", "{").replace("\x01", "}"))
    doc.text = "".join(out)
    return doc


def build(seed: int = 2026, n: int = 4000) -> list[Document]:
    """Deterministic corpus of `n` documents drawn evenly from the templates."""
    rng = random.Random(seed)
    _rng_en.seed(seed + 1)
    return [render(rng, *TEMPLATES[i % len(TEMPLATES)]) for i in range(n)]
