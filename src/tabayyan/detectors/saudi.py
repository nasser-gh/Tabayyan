"""Saudi-specific entity detectors — the differentiator."""
from __future__ import annotations

import re
from typing import Iterable

from ..checksums import iban_mod97_is_valid, saudi_id_is_valid
from ..entities import Category, Confidence, EntityType, Match
from .base import Detector, case_insensitive as _ci

_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

# Context window (chars) within which a label must sit for a context-gated,
# format-only identifier to be accepted. Mirrors the original CR heuristic.
_CONTEXT_WINDOW = 40


_HAS_ARABIC_DIGIT = re.compile("[٠-٩]")


def _normalise_digits(text: str) -> str:
    # The engine has usually folded these digits already; translating a long
    # text again in every detector costs more than looking for one first.
    if text.isascii() or not _HAS_ARABIC_DIGIT.search(text):
        return text
    return text.translate(_ARABIC_DIGITS)


# Context labels must be whole words. Without these guards a short label
# matches inside an unrelated word: "cr" in "description", "vat" in
# "private", and the abbreviation "س.ت" in "استلام".
_NOT_AFTER_LATIN = r"(?<![A-Za-z])"
_NOT_BEFORE_LATIN = r"(?![A-Za-z])"
_AR_LETTER = r"\u0621-\u064A"
_NOT_AFTER_ARABIC = rf"(?<![{_AR_LETTER}])"
_NOT_BEFORE_ARABIC = rf"(?![{_AR_LETTER}])"


def _near(start: int, end: int, spans: list[tuple[int, int]], window: int = _CONTEXT_WINDOW) -> bool:
    """True if [start, end) is within `window` chars of any context span."""
    return any(abs(start - ke) <= window or abs(ks - end) <= window for ks, ke in spans)


_SEPARATORS = re.compile(r"[ \-().]")



def _digits(text: str) -> str:
    return _SEPARATORS.sub("", text)


def _one_separator_style(text: str) -> bool:
    """True if a grouped number uses one separator: spaces, dashes or dots.

    People write "050 123 4567", "050-123-4567" or "050.123.4567". A run that
    mixes them, such as the timestamp "05-12-2024 12", is several fields that
    happen to add up to the right digit count, so it is rejected.
    """
    return sum(sep in text for sep in " -.") <= 1


# Group sizes people use when writing the 9-digit national number (the part
# after 0 / +966), e.g. "50 123 4567" -> (2, 3, 4), "0501 234 567" -> (3, 3, 3).
_MOBILE_SHAPES = {(2, 3, 4), (2, 7), (2, 4, 3), (2, 3, 2, 2), (3, 3, 3), (3, 6)}
_LANDLINE_SHAPES = {(2, 3, 4), (2, 7), (2, 4, 3), (2, 3, 2, 2)}


def _phone_grouping_ok(nsn: str, shapes: set) -> bool:
    """Accept a national number only in a shape people use for phones.

    `nsn` is the number without its prefix. Contiguous digits always pass.
    A grouped number must use one separator style and one of the known
    group layouts, which keeps columns of unrelated numbers
    ("05 12 34 56 78", "0512-3456-78") from reading as a phone.
    """
    if nsn.isdigit():
        return True
    if not _one_separator_style(nsn):
        return False
    return tuple(len(g) for g in re.split(r"[ \-.]", nsn)) in shapes


def _dotted_run_continues(text: str, start: int, end: int) -> bool:
    """A dotted number that is a slice of a longer one: "1.050.123.4567", an IP."""
    before = text[start - 2:start] if start >= 2 else ""
    return (len(before) == 2 and before[1] == "." and before[0].isdigit()) or (
        text[end:end + 1] == "." and text[end + 1:end + 2].isdigit())


# Words that say the number beside them is a phone number.
_PHONE_CONTEXT = _ci(
    rf"(?:{_NOT_AFTER_LATIN}(?:mobile|cell(?:phone)?|phone|tel(?:ephone)?|whats\s?app|call(?:back)?)"
    rf"{_NOT_BEFORE_LATIN}"
    r"|جوال|موبايل|هاتف|تلفون|تليفون|اتصال|[إا]تصل|تواصل|واتس)"
    )


def _label_before(text: str, start: int, spans: list, window: int = _CONTEXT_WINDOW) -> bool:
    """True if a label ends within `window` chars before `start`, with no other
    number in between: in "mobile 0551234567, ref 512345678" the label belongs
    to the first number, not the second."""
    return any(0 <= start - ke <= window and not any(ch.isdigit() for ch in text[ke:start])
               for _, ke in spans)


_UNLABELLED_ID_SHAPE = re.compile(r"\d{4}([ \-])\d{4}\1\d{2}")


def _part_of_a_longer_token(text: str, start: int, end: int) -> bool:
    """The number is glued to something: "12:1010 8645 42", "ORD-1010-8645-42".

    A decimal, a time, a date or a range touching it, a code that continues
    with a dash or an underscore, or a letter with no space in between.
    """
    before, before2 = text[start - 1:start], text[start - 2:start - 1]
    after, after2 = text[end:end + 1], text[end + 1:end + 2]
    if before in ("-", "_") or before.isalpha() or after in ("-", "_") or after.isalpha():
        return True
    return ((before in (".", ":", "/", ",", "+") and before2.isdigit())
            or (after in (".", ":", "/", ",") and after2.isdigit()))


class SaudiNationalIdDetector(Detector):
    name = "saudi_national_id"
    _pattern = re.compile(r"(?<!\d)([12]\d{9})(?!\d)")
    # Grouped form, e.g. "1010 8645 42". An ID has no standard grouping, and
    # one in ten random 10-digit runs passes the checksum, so grouped digits
    # in any layout are accepted only next to an ID label. Boundaries are
    # also stricter than the contiguous form: a digit group on either side
    # means this is a slice of a longer number (a card PAN written in fours).
    #
    # One layout is accepted with no label: four, four, two ("1010 8645 42",
    # "1010-8645-42"). Phone numbers, dates, times and card numbers are not
    # written that way, so little else has this shape; what does is still
    # cut to one in fifty by the first digit and the checksum together.
    _grouped_context = _ci(
        r"(?:national[\s_]*id|\bid\b|(?<![A-Za-z])nid(?![A-Za-z])|id[\s_]*(?:number|no)\b|identity|iqama"
        r"|resident\s*permit"
        r"|هوي[ةه]|[إا]قام[ةه]|(?:ال)?سجل\s*(?:ال)?مدني|رقم\s*وطني)"
    )
    _grouped = re.compile(r"(?<!\d)(?<!\d[ \-])([12](?:[ \-]?\d){9})(?![ \-]?\d)")

    def detect(self, text: str) -> Iterable[Match]:
        norm = _normalise_digits(text)
        for m in self._pattern.finditer(norm):
            value = m.group(1)
            if not saudi_id_is_valid(value):
                continue
            is_iqama = value[0] == "2"
            yield Match(
                entity_type=EntityType.SAUDI_IQAMA if is_iqama else EntityType.SAUDI_NATIONAL_ID,
                category=Category.NATIONAL_IDENTIFIER,
                confidence=Confidence.HIGH,
                start=m.start(1), end=m.end(1), value=value, detector=self.name,
                notes="checksum-valid; not verified against any registry",
            )
        labels = None
        for m in self._grouped.finditer(norm):
            raw = m.group(1)
            if raw.isdigit():
                continue  # contiguous form is handled above
            if not _one_separator_style(raw):
                continue
            value = _digits(raw)
            if not saudi_id_is_valid(value):
                continue
            if labels is None:
                labels = [c.span() for c in self._grouped_context.finditer(norm)]
            if _near(m.start(1), m.end(1), labels):
                confidence = Confidence.HIGH
                notes = "checksum-valid, grouped digits next to an ID label; not verified against any registry"
            elif (_UNLABELLED_ID_SHAPE.fullmatch(raw)
                  and not _part_of_a_longer_token(norm, m.start(1), m.end(1))):
                confidence = Confidence.MEDIUM
                notes = ("checksum-valid, grouped four-four-two with no ID label; "
                         "not verified against any registry")
            else:
                continue
            is_iqama = value[0] == "2"
            yield Match(
                entity_type=EntityType.SAUDI_IQAMA if is_iqama else EntityType.SAUDI_NATIONAL_ID,
                category=Category.NATIONAL_IDENTIFIER,
                confidence=confidence,
                start=m.start(1), end=m.end(1), value=value, detector=self.name,
                notes=notes,
            )


class SaudiIbanDetector(Detector):
    name = "saudi_iban"
    _pattern = re.compile(r"(?<![A-Z0-9])SA\d{2}(?:[\s\-]?[A-Z0-9]){20}(?![A-Z0-9])", re.IGNORECASE)

    def detect(self, text: str) -> Iterable[Match]:
        for m in self._pattern.finditer(text):
            compact = re.sub(r"[\s\-]", "", m.group(0)).upper()
            if len(compact) != 24 or not iban_mod97_is_valid(compact):
                continue
            yield Match(
                entity_type=EntityType.SAUDI_IBAN, category=Category.FINANCIAL,
                confidence=Confidence.HIGH, start=m.start(), end=m.end(),
                value=compact, detector=self.name, notes="mod-97 valid",
            )


class SaudiMobileDetector(Detector):
    name = "saudi_mobile"
    # Accepts +966 / 00966 / 966 / 0 prefixes, an optional trunk zero after
    # the country code ("+966 (0)50 ..."), a country code in parentheses
    # ("(+966) 50 ..."), and digits grouped by spaces, dashes or dots
    # ("050 123 4567", "+966-50-123-4567", "050.123.4567").
    _pattern = re.compile(
        r"(?<!\d)(?P<prefix>(?:\((?:\+|00)?966\)|(?:\+|00)?966)[ \-]?(?:\(0\)[ \-]?|0)?|0)"
        r"(?P<nsn>5(?:[ \-.]?\d){8})(?!\d)"
    )
    # Area-code style: "(050) 123 4567".
    _parenthesised = re.compile(r"(?<![\d(])\(05\d\)[ \-]?\d{3}[ \-]?\d{4}(?!\d)")
    # The national number with nothing in front: "5XXXXXXXX". Nine digits
    # starting with 5 are also order numbers and amounts, so this form is
    # accepted only after a phone word.
    _bare = re.compile(r"(?<![\d+.\-/])5\d{8}(?![\d.\-/]\d|\d)")

    def detect(self, text: str) -> Iterable[Match]:
        norm = _normalise_digits(text)
        for m in self._pattern.finditer(norm):
            nsn = m.group("nsn")
            if not _phone_grouping_ok(nsn, _MOBILE_SHAPES):
                continue
            if "." in nsn and _dotted_run_continues(norm, m.start(), m.end()):
                continue
            yield Match(
                entity_type=EntityType.SAUDI_MOBILE, category=Category.CONTACT,
                confidence=Confidence.MEDIUM, start=m.start(), end=m.end(),
                value=_digits(m.group(0)), detector=self.name,
                notes="format-only; no checksum exists for MSISDN",
            )
        for m in self._parenthesised.finditer(norm):
            yield Match(
                entity_type=EntityType.SAUDI_MOBILE, category=Category.CONTACT,
                confidence=Confidence.MEDIUM, start=m.start(), end=m.end(),
                value=_digits(m.group(0)), detector=self.name,
                notes="format-only; no checksum exists for MSISDN",
            )
        labels = None
        for m in self._bare.finditer(norm):
            if labels is None:
                labels = [c.span() for c in _PHONE_CONTEXT.finditer(norm)]
            if not labels:
                break
            if not _label_before(norm, m.start(), labels):
                continue
            yield Match(
                entity_type=EntityType.SAUDI_MOBILE, category=Category.CONTACT,
                confidence=Confidence.LOW, start=m.start(), end=m.end(),
                value=m.group(0), detector=self.name,
                notes="nine digits with no prefix, after a phone word; format and context only",
            )


class SaudiCrDetector(Detector):
    name = "saudi_cr"
    # "السجل التجاري" (with the article) is the usual written form. The
    # abbreviation is accepted only as "س.ت", dot included, standing alone.
    _context = _ci(
        rf"(?:{_NOT_AFTER_LATIN}C\.?R\.?{_NOT_BEFORE_LATIN}"
        r"|commercial\s+regist(?:ration|er)"
        r"|(?:ال)?سجل\s*(?:ال)?تجاري"
        rf"|{_NOT_AFTER_ARABIC}س\.\s?ت\.?{_NOT_BEFORE_ARABIC})"
    )
    _number = re.compile(r"(?<!\d)(\d{10})(?!\d)")

    def detect(self, text: str) -> Iterable[Match]:
        norm = _normalise_digits(text)
        spans = [m.span() for m in self._context.finditer(norm)]
        if not spans:
            return
        for m in self._number.finditer(norm):
            if not _near(m.start(), m.end(), spans):
                continue
            yield Match(
                entity_type=EntityType.SAUDI_CR, category=Category.ORGANISATION,
                confidence=Confidence.LOW, start=m.start(1), end=m.end(1),
                value=m.group(1), detector=self.name,
                notes="format+context only; no published checksum",
            )


class MedicalRecordNumberDetector(Detector):
    name = "medical_record_number"
    _pattern = _ci(
        rf"(?:{_NOT_AFTER_LATIN}MRN|medical\s+record(?:\s+(?:no|number))?\.?"
        rf"|{_NOT_AFTER_LATIN}patient\s+(?:file|record|chart)(?:\s+(?:no|number))?\.?"
        r"|رقم\s*(?:ال)?(?:ملف|سجل)(?:\s*(?:ال)?طبي)?"
        r"|ملف\s*(?:ال)?مريضة?(?:\s*رقم)?"
        r"|(?:ال)?سجل\s*(?:ال)?طبي)"
        r"\s*[:#\-]?\s*([A-Za-z0-9\-]{4,20})"
    )

    def detect(self, text: str) -> Iterable[Match]:
        for m in self._pattern.finditer(text):
            value = text[m.start(1):m.end(1)]     # the pattern ran on a lower-cased copy
            if not any(ch.isdigit() for ch in value):
                continue        # "the medical record shows": a word, not a number
            yield Match(
                entity_type=EntityType.MEDICAL_RECORD_NUMBER, category=Category.SENSITIVE_HEALTH,
                confidence=Confidence.LOW, start=m.start(1), end=m.end(1),
                value=value, detector=self.name,
                notes="context-only; MRN has no national format. Health data: PDPL/NDMO.",
            )


class SaudiLandlineDetector(Detector):
    """Fixed-line numbers: +966 1X XXXXXXX or 0 1X XXXXXXX (area codes 11-17).

    Distinct prefix from mobile (5...), so it is reliable standalone.
    """
    name = "saudi_landline"
    _pattern = re.compile(
        r"(?<!\d)(?P<prefix>(?:\+|00)?966[ \-]?(?:\(0\)[ \-]?|0)?|0)(?P<nsn>1[1-7](?:[ \-]?\d){7})(?!\d)"
    )

    # Area code in parentheses: "(011) 574 0595".
    _parenthesised = re.compile(r"(?<![\d(])\(01[1-7]\)[ \-]?\d{3}[ \-]?\d{4}(?!\d)")

    def detect(self, text: str) -> Iterable[Match]:
        norm = _normalise_digits(text)
        for m in self._pattern.finditer(norm):
            if not _phone_grouping_ok(m.group("nsn"), _LANDLINE_SHAPES):
                continue
            if m.group(0) == "0123456789":
                continue        # the digit alphabet, common in code
            yield Match(
                entity_type=EntityType.SAUDI_LANDLINE, category=Category.CONTACT,
                confidence=Confidence.MEDIUM, start=m.start(), end=m.end(),
                value=_digits(m.group(0)), detector=self.name,
                notes="format-only; no checksum exists for a landline number",
            )
        for m in self._parenthesised.finditer(norm):
            yield Match(
                entity_type=EntityType.SAUDI_LANDLINE, category=Category.CONTACT,
                confidence=Confidence.MEDIUM, start=m.start(), end=m.end(),
                value=_digits(m.group(0)), detector=self.name,
                notes="format-only; no checksum exists for a landline number",
            )


class SaudiVatDetector(Detector):
    """ZATCA VAT / tax registration number: 15 digits, context-gated.

    A bare 15-digit run also matches some card PANs (e.g. Amex), so this is
    gated on a tax-context label and emitted at MEDIUM; if a span also looks
    like a Luhn-valid card, the engine keeps the higher-confidence card match.
    """
    name = "saudi_vat"
    _context = _ci(
        rf"(?:{_NOT_AFTER_LATIN}(?:VAT|TRN){_NOT_BEFORE_LATIN}"
        r"|tax\s+(?:id|number|registration)|الرقم\s*الضريبي|ضريب)"
    )
    _number = re.compile(r"(?<!\d)(\d{15})(?!\d)")

    @classmethod
    def is_labelled_trn(cls, text: str, start: int, end: int) -> bool:
        """True if text[start:end] is a 15-digit number of ZATCA shape (starts
        and ends with 3) sitting next to a tax label.

        Used by the card detector: one such number in ten also passes the
        Luhn check, and the label says which of the two it is.
        """
        value = _normalise_digits(text[start:end])
        if not (len(value) == 15 and value.isdigit() and value[0] == "3" and value[-1] == "3"):
            return False
        spans = [m.span() for m in cls._context.finditer(text)]
        return _near(start, end, spans)

    def detect(self, text: str) -> Iterable[Match]:
        norm = _normalise_digits(text)
        spans = [m.span() for m in self._context.finditer(norm)]
        if not spans:
            return
        for m in self._number.finditer(norm):
            if not _near(m.start(1), m.end(1), spans):
                continue
            yield Match(
                entity_type=EntityType.SAUDI_VAT, category=Category.FINANCIAL,
                confidence=Confidence.MEDIUM, start=m.start(1), end=m.end(1),
                value=m.group(1), detector=self.name,
                notes="format+context only; ZATCA TRN has no public checksum",
            )


class SaudiPassportDetector(Detector):
    """Saudi passport number: one letter + 8 digits. Context-gated (LOW)."""
    name = "saudi_passport"
    _context = _ci(r"(?:passport|جواز(?:\s*سفر)?|رقم\s*الجواز)")
    _number = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]\d{8})(?![A-Za-z0-9])")

    def detect(self, text: str) -> Iterable[Match]:
        spans = [m.span() for m in self._context.finditer(text)]
        if not spans:
            return
        for m in self._number.finditer(text):
            if not _near(m.start(1), m.end(1), spans):
                continue
            yield Match(
                entity_type=EntityType.SAUDI_PASSPORT, category=Category.NATIONAL_IDENTIFIER,
                confidence=Confidence.LOW, start=m.start(1), end=m.end(1),
                value=m.group(1), detector=self.name,
                notes="format+context only; passport numbers have no public checksum",
            )


class SaudiBorderNumberDetector(Detector):
    """Border/visa number (رقم الحدود / رقم التأشيرة): 10 digits, context-gated."""
    name = "saudi_border_number"
    _context = _ci(
        r"(?:border\s*(?:no|number)|رقم\s*الحدود|تأشير|visa\s*(?:no|number))"
    )
    _number = re.compile(r"(?<!\d)(\d{10})(?!\d)")

    def detect(self, text: str) -> Iterable[Match]:
        norm = _normalise_digits(text)
        spans = [m.span() for m in self._context.finditer(norm)]
        if not spans:
            return
        for m in self._number.finditer(norm):
            if not _near(m.start(1), m.end(1), spans):
                continue
            yield Match(
                entity_type=EntityType.SAUDI_BORDER_NUMBER, category=Category.NATIONAL_IDENTIFIER,
                confidence=Confidence.LOW, start=m.start(1), end=m.end(1),
                value=m.group(1), detector=self.name,
                notes="format+context only; issued to visitors (Hajj/Umrah/visa)",
            )


class SaudiNationalAddressDetector(Detector):
    """National Address short code (e.g. RRRD2929): 4 letters + 4 digits, context-gated."""
    name = "saudi_national_address"
    _context = _ci(
        r"(?:national\s*address|short\s*address|العنوان\s*الوطني|الرمز\s*البريدي|رمز\s*المبنى)"
    )
    _code = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{4}\d{4})(?![A-Za-z0-9])")

    def detect(self, text: str) -> Iterable[Match]:
        spans = [m.span() for m in self._context.finditer(text)]
        if not spans:
            return
        for m in self._code.finditer(text):
            if not _near(m.start(1), m.end(1), spans):
                continue
            yield Match(
                entity_type=EntityType.SAUDI_NATIONAL_ADDRESS, category=Category.CONTACT,
                confidence=Confidence.LOW, start=m.start(1), end=m.end(1),
                value=m.group(1), detector=self.name,
                notes="format+context only; Saudi Post short address",
            )


class SaudiUnifiedNumberDetector(Detector):
    """Unified national number for establishments (700 number): starts with 7,
    10 digits. Context-gated (LOW)."""
    name = "saudi_unified_number"
    # \b700\b matches the colloquial "700 number" but NOT a "700" that is just
    # a digit run inside the candidate itself (which would self-trigger).
    _context = _ci(r"(?:unified\s*(?:national\s*)?number|الرقم\s*الموحد|\b700\b)")
    _number = re.compile(r"(?<!\d)(7\d{9})(?!\d)")

    def detect(self, text: str) -> Iterable[Match]:
        norm = _normalise_digits(text)
        spans = [m.span() for m in self._context.finditer(norm)]
        if not spans:
            return
        for m in self._number.finditer(norm):
            if not _near(m.start(1), m.end(1), spans):
                continue
            yield Match(
                entity_type=EntityType.SAUDI_UNIFIED_NUMBER, category=Category.ORGANISATION,
                confidence=Confidence.LOW, start=m.start(1), end=m.end(1),
                value=m.group(1), detector=self.name,
                notes="format+context only; establishment unified number",
            )


SAUDI_DETECTORS = [
    SaudiNationalIdDetector(), SaudiIbanDetector(), SaudiMobileDetector(),
    SaudiLandlineDetector(), SaudiCrDetector(), SaudiVatDetector(),
    SaudiPassportDetector(), SaudiBorderNumberDetector(),
    SaudiNationalAddressDetector(), SaudiUnifiedNumberDetector(),
    MedicalRecordNumberDetector(),
]
