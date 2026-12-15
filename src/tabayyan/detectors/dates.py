"""Dates of birth.

A date is everywhere in business text: invoices, admissions, log lines. It is
personal data when it is somebody's date of birth, and the only reliable sign
of that in plain text is a label. So this detector is label-gated: it reports
the date that directly follows "DOB", "Date of birth", "تاريخ الميلاد",
"مواليد" and their variants, in Gregorian or Hijri form, and nothing else.

A date with no birth label beside it is not reported, by design.
"""
from __future__ import annotations

import re
from typing import Iterable

from ..entities import Category, Confidence, EntityType, Match
from .base import Detector, case_insensitive

_EN_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
             r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?")
_AR_MONTH = (r"(?:يناير|فبراير|مارس|[أا]بريل|مايو|يونيو|يوليو|[أا]غسطس|سبتمبر|[أا]كتوبر|نوفمبر|ديسمبر|"
             r"محرم|صفر|ربيع\s+(?:ال[أا]ول|ال[آا]خر|الثاني)|جماد[ىي]\s+(?:ال[أا]ول[ىي]|ال[آا]خرة|الثانية)|"
             r"رجب|شعبان|رمضان|شوال|ذ[وي]\s+القعدة|ذ[وي]\s+الحجة)")
_SEP = r"[/\-.]"
_DATE = (
    rf"(?P<dmy>\d{{1,2}}{_SEP}\d{{1,2}}{_SEP}\d{{4}})(?!\d)"
    rf"|(?P<ymd>\d{{4}}{_SEP}\d{{1,2}}{_SEP}\d{{1,2}})(?!\d)"
    rf"|(?P<short>\d{{1,2}}{_SEP}\d{{1,2}}{_SEP}\d{{2}})(?![\d/\-.])"
    rf"|(?P<text>\d{{1,2}}(?:st|nd|rd|th)?[ \t]+(?:of[ \t]+)?{_EN_MONTH}[ \t]*,?[ \t]*\d{{4}}"
    rf"|{_EN_MONTH}[ \t]+\d{{1,2}}(?:st|nd|rd|th)?[ \t]*,?[ \t]+\d{{4}}"
    rf"|\d{{1,2}}[ \t]+{_AR_MONTH}[ \t]+\d{{4}})(?!\d)"
    rf"|(?P<year>\d{{4}})(?![\d/\-.:])"
)
_EN_LABEL = (r"(?<![A-Za-z])(?:d\.?o\.?b\.?|date[ _]?of[ _]?birth|birth[ _]?date|birthday|"
             r"born(?:[ \t]+(?:on|in))?|birth[ _]?year|year[ _]of[ _]birth)(?![A-Za-z])")
_AR_LABEL = (r"(?<![\u0621-\u064A])[وفبل]?(?:تاريخ\s+(?:ال)?(?:ميلاد|ولادة)(?:ي|ه|ها|ك|هم)?|(?:سنة|عام)\s+(?:ال)?ميلاد(?:ي|ه|ها)?|"
             r"(?:من\s+)?مواليد(?:\s+(?:عام|سنة))?|المولودة?\s+(?:في|بتاريخ)|ولدت?\s+(?:في|بتاريخ))")
# What may stand between the label and the date: a parenthesis such as
# "(Hijri)", quotes and a colon (also a JSON key), and one short linking word.
_GAP = (r"[ \t]*(?:\([^)\n]{0,24}\))?[ \t]*[\"']?[ \t]*[:=\-–]?[ \t]*[\"']?[ \t]*"
        r"(?:(?:is|was|on|in|هو|هي|في|بتاريخ|يوم|عام|سنة)[ \t]+)?")
_DOB = re.compile(rf"(?:{_EN_LABEL}|{_AR_LABEL}){_GAP}(?:{_DATE})", re.IGNORECASE)
_NUMBERS = re.compile(r"\d+")
# Every label contains one of these. Looking for them first, and trying the
# full pattern only around each hit, keeps the cost near zero on text that has
# no birth label at all.
_HINT = case_insensitive(r"birth|born|d\.?o\.?b|ميلاد|مواليد|ولاد|مولود|ولد")
_BEFORE_HINT, _AFTER_HINT = 16, 96


def _plausible(day: int, month: int, year: int) -> bool:
    """A calendar date that could be a birth date, Gregorian or Hijri."""
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return False
    return 1900 <= year <= 2100 or 1300 <= year <= 1500


def _plausible_year(year: int) -> bool:
    return 1900 <= year <= 2100 or 1300 <= year <= 1500


class DateOfBirthDetector(Detector):
    name = "date_of_birth"

    def detect(self, text: str) -> Iterable[Match]:
        seen = set()
        for hint in _HINT.finditer(text):
            m = _DOB.search(text, max(0, hint.start() - _BEFORE_HINT),
                            min(len(text), hint.end() + _AFTER_HINT))
            if m is None or m.start() > hint.start() or m.span() in seen:
                continue
            seen.add(m.span())
            kind = m.lastgroup
            start, end = m.span(kind)
            value = text[start:end]
            confidence = Confidence.MEDIUM
            if kind in ("dmy", "ymd", "short"):
                a, b, c = (int(n) for n in _NUMBERS.findall(value))
                if kind == "ymd":
                    ok = _plausible(c, b, a)
                elif kind == "dmy":
                    ok = _plausible(a, b, c) or _plausible(b, a, c)      # day or month first
                else:
                    ok = (1 <= a <= 31 and 1 <= b <= 12) or (1 <= b <= 31 and 1 <= a <= 12)
                    confidence = Confidence.LOW                           # two-digit year
                if not ok:
                    continue
            elif kind == "year":
                if not _plausible_year(int(value)):
                    continue
                confidence = Confidence.LOW                               # a year alone
            elif not _plausible_year(int(_NUMBERS.findall(value)[-1])):
                continue
            yield Match(
                entity_type=EntityType.DATE_OF_BIRTH, category=Category.PERSON,
                confidence=confidence, start=start, end=end, value=value,
                detector=self.name,
                notes="label-gated: a date directly after a birth label. PERSON data under PDPL/NDMO.",
            )
