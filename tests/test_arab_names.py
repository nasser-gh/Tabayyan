"""Names from the wider Arab world, and the ordinary words that look like them."""
from __future__ import annotations

import pytest

from tabayyan import scan
from tabayyan.detectors import name_lexicon as lex


def names(text: str) -> list[str]:
    return [m.value for m in scan(text) if m.entity_type.value == "arabic_name"]


@pytest.mark.parametrize("text, expected", [
    ("راجعنا سمير الزعبي أمس", ["سمير الزعبي"]),
    ("اتصلت نسرين خوري بالعميل", ["نسرين خوري"]),
    ("وقع حسني الشرقاوي العقد", ["حسني الشرقاوي"]),
    ("أرسل عبدالفتاح البرغوثي الملف", ["عبدالفتاح البرغوثي"]),
    ("كلمت جعفر أمس", ["جعفر"]),
])
def test_names_from_outside_the_gulf(text, expected):
    assert names(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("حضر ضيف الله العتيبي الاجتماع", ["ضيف الله العتيبي"]),
    ("كتب علاء الدين محمود التقرير", ["علاء الدين محمود"]),
    ("راجع نورالدين الملف", ["نورالدين"]),
])
def test_two_word_given_names(text, expected):
    assert names(text) == expected


@pytest.mark.parametrize("text", [
    "في أمان الله",
    "حمد الله على السلامة",
    "الصلاة عماد الدين",
    "هذا عمل خيري كبير",
    "يسري القرار من اليوم",
    "ما لدينا نفس الرؤية",
    "حلمي أن أسافر",
    "هذا مضر بالصحة",
    "وقع العدوان أمس",
    "المنتخب التونسي فاز",
    "اشتغل حداد في الورشة",
    "الجهاز المناعي ضعيف",
    "قطار بخاري قديم",
    "رفعت الشركة السعر",
])
def test_ordinary_words_that_are_also_names(text):
    assert names(text) == []


def test_a_name_that_is_also_a_word_needs_company():
    # "حلمي" alone is "my dream"; before a family name it is a given name.
    assert names("حلمي أن أسافر") == []
    assert names("راجعنا حلمي الشرقاوي") == ["حلمي الشرقاوي"]


def test_new_lists_follow_the_ambiguity_rule():
    assert not lex.GIVEN_STRONG & lex.GIVEN_AMBIGUOUS
    assert not lex.FAMILY_STRONG & lex.FAMILY_AMBIGUOUS
    for word in ("خيري", "حلمي", "رفعت", "دينا", "صدام"):
        assert lex.fold(word) in lex.GIVEN_AMBIGUOUS
    for word in ("التونسي", "حداد", "بخاري", "المناعي"):
        assert lex.fold(word) in lex.FAMILY_AMBIGUOUS
