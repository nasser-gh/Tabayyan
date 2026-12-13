"""Identifiers written the way people actually type them: grouped digits."""
from __future__ import annotations

import pytest

from tabayyan import DetectionEngine, scan_and_redact

NID = "1010864542"                    # checksum-valid synthetic National ID
IBAN = "SA0380000000608010167519"     # canonical synthetic Saudi IBAN

engine = DetectionEngine()


def found(text: str) -> list[tuple[str, str]]:
    return [(m.entity_type.value, m.value) for m in engine.scan(text)]


@pytest.mark.parametrize("text, value", [
    ("+966 50 123 4567", "+966501234567"),
    ("+966-50-123-4567", "+966501234567"),
    ("00966 50 123 4567", "00966501234567"),
    ("+966 (0)50 123 4567", "+9660501234567"),
    ("050 123 4567", "0501234567"),
    ("050-123-4567", "0501234567"),
    ("0501 234 567", "0501234567"),
    ("050 123 45 67", "0501234567"),
    ("050 1234567", "0501234567"),
    ("٠٥٠ ١٢٣ ٤٥٦٧", "0501234567"),
])
def test_grouped_mobile_is_detected(text, value):
    assert found(f"جوالي {text} للتواصل") == [("saudi_mobile", value)]


@pytest.mark.parametrize("text, value", [
    ("011 465 1234", "0114651234"),
    ("011-4651234", "0114651234"),
    ("+966 11 465 1234", "+966114651234"),
])
def test_grouped_landline_is_detected(text, value):
    assert found(f"tel {text}.") == [("saudi_landline", value)]


@pytest.mark.parametrize("text", ["1010 8645 42", "1010-8645-42", "10108 64542", "1 0108 64542"])
def test_grouped_national_id_is_detected(text):
    assert found(f"الهوية {text}") == [("saudi_national_id", NID)]


@pytest.mark.parametrize("label", ["National ID", "ID", "رقم الهوية", "الإقامة", "iqama no"])
def test_grouped_national_id_needs_an_id_label(label):
    assert [k for k, _ in found(f"{label}: 1010 8645 42")] == ["saudi_national_id"]
    assert found("1010 8645 42") == []


def test_contiguous_national_id_still_needs_no_label():
    assert found(NID) == [("saudi_national_id", NID)]


@pytest.mark.parametrize("text", [
    "SA03-8000-0000-6080-1016-7519",
    "SA03 8000 0000 6080 1016 7519",
    "sa03-8000-0000-6080-1016-7519",
])
def test_grouped_iban_is_detected_whole(text):
    assert found(f"IBAN: {text}") == [("saudi_iban", IBAN)]


def test_grouped_values_are_redacted_completely():
    text = "id 1010 8645 42, iban SA03-8000-0000-6080-1016-7519, mobile 050-123-4567"
    out = scan_and_redact(text, "mask").text
    assert out == "id [SAUDI_NATIONAL_ID], iban [SAUDI_IBAN], mobile [SAUDI_MOBILE]"


def test_match_span_covers_the_original_text():
    text = "call +966 50 123 4567 today"
    (m,) = engine.scan(text)
    assert text[m.start:m.end] == "+966 50 123 4567"


def test_adjacent_contiguous_numbers_stay_separate():
    assert found("0501234567 0551234567") == [
        ("saudi_mobile", "0501234567"), ("saudi_mobile", "0551234567"),
    ]


# Look-alikes that must stay silent.
@pytest.mark.parametrize("text", [
    "05-12-2024 12:30",            # timestamp: mixed separators
    "2024-01-15 12:30",
    "2024 01 15 12 30",
    "order 1010 8645 43",          # grouped, checksum-invalid
    "1010 8645 42 77",             # slice of a longer grouped number
    "050 123 456",                 # too short
    "05012345678",                 # too long
    "0112-2024",
    "05 12 34 56 78",              # column of two-digit values
    "0 501 234 567",
    "0512-3456-78",                # ten digits, but not a phone layout
    "ref 1010 8645 42",            # grouped valid ID, but no ID label nearby
    "table: 1 0108 64542 | 20000 00000",
])
def test_lookalikes_are_not_flagged(text):
    kinds = {k for k, _ in found(text)}
    assert not kinds & {"saudi_mobile", "saudi_landline", "saudi_national_id", "saudi_iqama", "saudi_iban"}


def test_card_number_in_fours_is_not_read_as_an_id():
    assert [k for k, _ in found("card 1234 5678 9012 3452")] == ["credit_card"]
