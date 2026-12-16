"""Phone layouts, labelled no-prefix mobiles, ID labels and record numbers."""
from __future__ import annotations

import pytest

from tabayyan import scan


def found(text: str) -> list[tuple[str, str]]:
    return [(m.entity_type.value, m.value) for m in scan(text)]


# --- mobile and landline layouts -------------------------------------------
@pytest.mark.parametrize("text, expected", [
    ("his mobile (+966) 59 330 1756", [("saudi_mobile", "+966593301756")]),
    ("(00966) 50 772 0630", [("saudi_mobile", "00966507720630")]),
    ("Next of kin mobile 050.733.6882.", [("saudi_mobile", "0507336882")]),      # sentence-final dot
    ("ارسل لي على 050.718.8105 واتساب", [("saudi_mobile", "0507188105")]),
    ("+966 50.123.4567", [("saudi_mobile", "+966501234567")]),
    ("call (055) 123 4567", [("saudi_mobile", "0551234567")]),
    ("الثابت (017) 948 6050", [("saudi_landline", "0179486050")]),
    ("للتواصل (011) 574-0595", [("saudi_landline", "0115740595")]),
])
def test_phone_layouts(text, expected):
    assert found(text) == expected


@pytest.mark.parametrize("text", [
    "version 1.050.733.6882 build",       # a slice of a longer dotted number
    "ip 050.733.6882.1",
    "050.73.36882",                       # not a phone grouping
    "050-733.6882",                       # two separator styles
    "Tel: 5.5 hours",
    "05-12-2024 12",
    "((011) 574 0595",
])
def test_dotted_and_bracketed_look_alikes_are_left_alone(text):
    assert [e for e in found(text) if e[0] in ("saudi_mobile", "saudi_landline")] == []


def test_the_digit_alphabet_is_not_a_landline():
    # "0123456789" read as a Makkah landline in 0.16.0 and earlier.
    text = 'digits = "0123456789"'
    assert found(text) == []
    assert found("هاتف 0123456780") == [("saudi_landline", "0123456780")]



# --- nine digits with no prefix: only after a phone word --------------------
@pytest.mark.parametrize("text, value", [
    ("Next of kin mobile 597441586.", "597441586"),
    ("جوال المرافق: 596132076", "596132076"),
    ("للتواصل واتساب 512345678", "512345678"),
    ("call me on 566124157", "566124157"),
    ("phone: ٥٦٦١٢٤١٥٧", "566124157"),
])
def test_bare_mobile_after_a_phone_word_is_low_confidence(text, value):
    (m,) = [m for m in scan(text) if m.entity_type.value == "saudi_mobile"]
    assert m.value == value and m.confidence.value == "low"


@pytest.mark.parametrize("text", [
    "order 597441586 shipped",
    "كلم قماشة على 566124157",                   # no phone word
    "amount 512345678 SAR mobile app",           # the word comes after, not before
    "mobile version 2 released, build 512345678 on the server farm today",   # too far
    "phone 5123456789",                          # ten digits
    "tel 512345678.25",
    "1104558713;شافي البراك;564875171",
])
def test_bare_nine_digits_without_a_phone_word_are_left_alone(text):
    assert [e for e in found(text) if e[0] == "saudi_mobile"] == []


def test_a_phone_word_belongs_to_the_nearest_number_only():
    assert found("mobile 0551234567, ref 512345678") == [("saudi_mobile", "0551234567")]


# --- grouped IDs: more label spellings --------------------------------------
@pytest.mark.parametrize("text, value", [
    ("kyc_check national_id=1394 0035 35 result=pass", "1394003535"),
    ('"national_id": "1706-1256-53"', "1706125653"),
    ("ID Number: 1394 0035 35", "1394003535"),
    ("NID 1394-0035-35", "1394003535"),
])
def test_grouped_id_after_more_label_spellings(text, value):
    assert ("saudi_national_id", value) in found(text)


def test_grouped_id_in_other_layouts_still_needs_a_label():
    assert found("13940 03535;Majid Omar") == [("latin_name", "Majid Omar")]


# --- medical record numbers --------------------------------------------------
@pytest.mark.parametrize("text, value", [
    ("ملف المريض رقم 028837", "028837"),
    ("ملف المريضة: 162695", "162695"),
    ("patient file no. A-10293", "A-10293"),
    ("Patient record number 483920", "483920"),
    ("MRN 483920", "483920"),
])
def test_record_number_labels(text, value):
    assert ("medical_record_number", value) in found(text)


@pytest.mark.parametrize("text", [
    "the medical record shows improvement",      # redacted "shows" in 0.16.0 and earlier
    "MRN pending review",
    "medical record number unavailable",
    "patient file attached",
    "File No. 637711",                           # "file" alone says nothing about health
])
def test_a_record_label_followed_by_a_word_is_not_a_record_number(text):
    assert [e for e in found(text) if e[0] == "medical_record_number"] == []
