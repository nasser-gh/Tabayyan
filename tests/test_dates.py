"""Dates of birth: label-gated, Gregorian and Hijri."""
from __future__ import annotations

import pytest

from tabayyan import scan, scan_and_redact


def dobs(text: str) -> list[str]:
    return [m.value for m in scan(text) if m.entity_type.value == "date_of_birth"]


@pytest.mark.parametrize("text, expected", [
    ("Date of birth: 12/03/1985", ["12/03/1985"]),
    ("DOB 1985-03-12. Admitted 2026-01-05.", ["1985-03-12"]),      # the admission date is left
    ("dob: 12-03-1985", ["12-03-1985"]),
    ("D.O.B. 12.03.1985", ["12.03.1985"]),
    ("DOB: 03/25/1985", ["03/25/1985"]),                            # month first
    ("Birth date: 1 Jan 1990", ["1 Jan 1990"]),
    ("born on 12 March 1985", ["12 March 1985"]),
    ("Born March 12, 1985 in Riyadh", ["March 12, 1985"]),
    ("birthday 31/12/1999", ["31/12/1999"]),
    ('"date_of_birth": "1990-01-01"', ["1990-01-01"]),
    ('{"birthDate": "1990-01-01"}', ["1990-01-01"]),
    ("Date of Birth (Hijri): 12/03/1405", ["12/03/1405"]),
    ("DOB: 01/01/1990, DOB: 02/02/1992", ["01/01/1990", "02/02/1992"]),
    ("تاريخ الميلاد: 1405/03/12 هـ", ["1405/03/12"]),
    ("وتاريخ ميلادي 07/07/1400هـ", ["07/07/1400"]),
    ("تاريخ الولادة 12/03/1985", ["12/03/1985"]),
    ("تاريخ الميلاد 12 رمضان 1405", ["12 رمضان 1405"]),
    ("ولد في 3 يناير 1990", ["3 يناير 1990"]),
    ("الموظف من مواليد 1405/03/12", ["1405/03/12"]),
])
def test_birth_dates(text, expected):
    assert dobs(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("من مواليد 1985", "1985"), ("مواليد عام 1405", "1405"), ("born in 1985", "1985"),
    ("DOB 12/03/85", "12/03/85"),
])
def test_a_year_alone_or_a_two_digit_year_is_low_confidence(text, expected):
    (m,) = [m for m in scan(text) if m.entity_type.value == "date_of_birth"]
    assert m.value == expected and m.confidence.value == "low"


@pytest.mark.parametrize("text", [
    "Invoice date: 12/03/2025",
    "Admitted 2026-01-05",
    "تاريخ الفاتورة 12/03/2025",
    "تاريخ الانتهاء: 1447/05/01",
    "12/03/1985",                                    # no label: not reported, by design
    "1104558713;نورة العتيبي;12/03/1985;0551234567",
    "DOB: 45/45/1985",                               # not a calendar date
    "DOB: 12/03/2599",                               # not a plausible year
    "Date of birth: unknown, admitted 01/02/2024",   # the date is not next to the label
    "birth certificate issued 01/02/2024",
    "Dobson 12/03/1985",
    "xDOB 1/1/1990",
    "عدد المواليد 1450 هذا العام",                    # "the newborns", not "born in"
    "born free",
])
def test_other_dates_and_look_alikes_are_left_alone(text):
    assert dobs(text) == []


def test_arabic_indic_digits_are_found_and_redacted_in_place():
    text = "تاريخ الميلاد ١٤٢١/١١/٢٨ هـ"
    (m,) = [m for m in scan(text) if m.entity_type.value == "date_of_birth"]
    assert text[m.start:m.end] == "١٤٢١/١١/٢٨"
    assert "١٤٢١" not in scan_and_redact(text, "mask").text


def test_match_is_person_data_at_medium_confidence():
    (m,) = [m for m in scan("Date of birth: 12/03/1985") if m.entity_type.value == "date_of_birth"]
    assert m.category.value == "person" and m.confidence.value == "medium"
    assert m.detector == "date_of_birth"


def test_redaction_keeps_the_label_and_other_dates():
    out = scan_and_redact("DOB 1985-03-12. Admitted 2026-01-05.", "mask").text
    assert "1985-03-12" not in out and "DOB" in out and "2026-01-05" in out
