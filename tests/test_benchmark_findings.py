"""Regression tests for the defects the realistic benchmark surfaced."""
from __future__ import annotations

import pytest

from tabayyan import scan


def found(text: str) -> list[tuple[str, str]]:
    return [(m.entity_type.value, m.value) for m in scan(text)]


def kinds(text: str) -> list[str]:
    return [k for k, _ in found(text)]


# 1. "السجل التجاري" (with the article) was not recognised as a CR label.
@pytest.mark.parametrize("label", [
    "السجل التجاري", "السجل التجاري:", "سجل تجاري", "رقم السجل التجاري", "س.ت", "س.ت.",
    "CR", "C.R. No.", "Commercial Registration", "commercial register",
])
def test_cr_labels_are_recognised(label):
    assert found(f"{label} 4030014613") == [("saudi_cr", "4030014613")]


# 2. Short CR labels matched inside unrelated words.
@pytest.mark.parametrize("text", [
    "تم استلام طلبكم رقم 3826538453. سيتم التواصل",   # "ست" inside استلام
    "ستة أصناف، رقم الطلب 3826538453",
    "description 3826538453",                          # "cr" inside description
    "screen id 3826538453",
    "secret 3826538453",
])
def test_cr_label_does_not_match_inside_a_word(text):
    assert "saudi_cr" not in kinds(text)


# 3. "د." (Dr.) fired on any word ending in د before a full stop.
def test_doctor_abbreviation_needs_a_word_boundary():
    assert found("لا تشاركه مع أحد. عملية شراء بمبلغ 157917 ريال") == []
    assert found("الموعد يوم الأحد. يرجى الحضور مبكرا") == []
    assert found("د. خالد العمري") == [("arabic_name", "خالد العمري")]
    assert found("راجع د.سارة المطيري اليوم") == [("arabic_name", "سارة المطيري")]


# 4. Feminine role words were captured as the name itself.
@pytest.mark.parametrize("text, name", [
    ("اسم المريضة: نورة الحربي", "نورة الحربي"),
    ("اسم المراجعة هند العتيبي", "هند العتيبي"),
    ("اسم الموظفة: ريم الشهري", "ريم الشهري"),
    ("المريضة لطيفة القرني", "لطيفة القرني"),
    ("الطبيبة مها الجهني", "مها الجهني"),
])
def test_feminine_role_words_introduce_the_name(text, name):
    assert found(text) == [("arabic_name", name)]


def test_name_word_takes_its_prefixes_but_not_longer_words():
    assert found("الحساب باسم ريم الشهري") == [("arabic_name", "ريم الشهري")]
    assert found("اسمي ماجد القرني") == [("arabic_name", "ماجد القرني")]
    assert found("Name: طلال العسيري") == [("arabic_name", "طلال العسيري")]
    # "قاسم" is a given name that contains "اسم"; it is not the word "name",
    # so the words after it are not captured. The name itself is found by the
    # lexicon.
    assert found("قاسم يقول الطلب جاهز") == [("arabic_name", "قاسم")]
    assert found("username: مدير النظام") == []


# 5. A labelled tax number that passes Luhn was labelled as a credit card.
LUHN_VALID_TRN = "363355883510553"


def test_labelled_tax_number_is_not_a_card():
    assert found(f"الرقم الضريبي {LUHN_VALID_TRN}") == [("saudi_vat", LUHN_VALID_TRN)]
    assert found(f"VAT number {LUHN_VALID_TRN}") == [("saudi_vat", LUHN_VALID_TRN)]


def test_same_digits_without_a_tax_label_are_still_a_card():
    assert found(f"card {LUHN_VALID_TRN}") == [("credit_card", LUHN_VALID_TRN)]


@pytest.mark.parametrize("text", [
    f"private key {LUHN_VALID_TRN}",      # "vat" inside private
    "activation code 310000000000003",    # "vat" inside activation
    "elevator 310000000000003",
])
def test_vat_label_does_not_match_inside_a_word(text):
    assert "saudi_vat" not in kinds(text)


def test_sixteen_digit_cards_are_unaffected_by_a_tax_label():
    assert kinds("الرقم الضريبي 300000000000003 والبطاقة 4539 1488 0343 6467") == ["saudi_vat", "credit_card"]


# Same class as (1): the civil-registry label without the article.
@pytest.mark.parametrize("label", ["سجل مدني", "السجل المدني", "رقم السجل المدني"])
def test_grouped_id_accepts_civil_registry_label(label):
    assert found(f"{label} 1010-8645-42") == [("saudi_national_id", "1010864542")]
