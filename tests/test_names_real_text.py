"""Arabic names in running text: mistakes found on text the project did not write.

The detector was scored on human-annotated Arabic newswire. Coverage there is
low, as expected for a Saudi lexicon, but the run also showed detections that
were plainly not names. Each case below is one of those shapes, rebuilt with
invented names.
"""
from __future__ import annotations

import pytest

from tabayyan import scan


def names(text: str) -> list[str]:
    return [m.value for m in scan(text) if m.entity_type.value == "arabic_name"]


# --- particles are whole words ------------------------------------------------
@pytest.mark.parametrize("text", [
    "تبنت الحكومة القرار الجديد",          # "بنت" inside a verb
    "زار الوفد المعبد القديم",             # "عبد" inside a noun
    "وبنت الشركة المزيد من المخازن",        # "and built"
    "وهو ابن عشر سنين",                    # "aged ten"
    "سافر مع ابن عمه إلى جدة",             # "his cousin"
    "هل هو مدير أم موظف ، أم متقاعد",       # "or"
    "لا نعرف إن كانت سعودية ام كويتية",
])
def test_ordinary_words_that_contain_a_particle(text):
    assert names(text) == []


@pytest.mark.parametrize("text, expected", [
    ("اتصل خالد بن سعد وطلب موعدا", "خالد بن سعد"),
    ("قابلت هيلة بنت رده السحيباني أمس", "هيلة بنت رده السحيباني"),
    ("راجعنا نهاد أبو القمصان في المكتب", "نهاد أبو القمصان"),
    ("حضر عمرو بن ود العامري الاجتماع", "عمرو بن ود العامري"),
])
def test_lineage_names_are_still_found_whole(text, expected):
    assert names(text) == [expected]


def test_a_rejected_particle_does_not_hide_the_next_name():
    assert names("سافر ابن عمه مع فهد بن سعد القحطاني") == ["فهد بن سعد القحطاني"]


def test_a_joined_conjunction_starts_the_next_person():
    found = names("حضر عبد الله قاسم حسن ويوسف حسن رستم")
    assert found == ["عبد الله قاسم حسن", "يوسف حسن رستم"]


def test_abd_names_keep_their_second_word():
    assert names("وصل عبد الله الغشام صباحا") == ["عبد الله الغشام"]


def test_words_after_a_particle_name_are_limited():
    # One unknown word may be the family name; a sentence is not.
    assert names("أكد عبدالله تذوق الفريق طعم الفوز") in (["عبدالله"], ["عبدالله تذوق"])


# --- kunya --------------------------------------------------------------------
@pytest.mark.parametrize("text, expected", [
    ("بيانات الموظف\nالاسم: أم عوض\nرقم الملف: 18", ["أم عوض"]),
    ("5686885,أم حمود,ملف 12", ["أم حمود"]),
    ("المستفيد أم مسفر\nرقم العملية 28", ["أم مسفر"]),
    ("نود إشعاركم بأن السيدة أم مرزوق راجعت الفرع", ["أم مرزوق"]),
    ("كلم أم خالد بخصوص الموعد", ["أم خالد"]),      # a known name after it
])
def test_kunya_where_it_can_only_be_a_name(text, expected):
    assert names(text) == expected


# --- the word "name" without a colon -----------------------------------------
@pytest.mark.parametrize("text", [
    "قال المتحدث باسم الجيش إن العملية انتهت",
    "صرح الناطق باسم وزارة الصحة أمس",
    "أطلق على المدينة اسم مشهد التي تعني المزار",
    "اسمها يعنى السلام بلغتهم",
    "لا تريدين الافصاح عن اسم زوجك ، هل هو معروف",
    "يتطلب الاشتراك باسم مستخدم وكلمة سر",
])
def test_the_word_name_followed_by_something_else(text):
    assert names(text) == []


@pytest.mark.parametrize("text, expected", [
    ("الحساب باسم هيلة المهيدب والآيبان مرفق", ["هيلة المهيدب"]),
    ("تقرير طبي\nالاسم مناحي مطلق القصبي رقم الملف 7", ["مناحي مطلق القصبي"]),
    ("الحساب باسم ضاوي والآيبان مرفق", ["ضاوي"]),
    ("له صديق اسمه هاشم فتحي ، ويعمل سائقا", ["هاشم فتحي"]),
    ("اسم المريض: هذال الغشام", ["هذال الغشام"]),
])
def test_the_word_name_followed_by_a_name(text, expected):
    assert names(text) == expected


def test_a_rejected_label_does_not_hide_the_next_label():
    assert names("بيانات الموظف\nالاسم: ضاوي\nرقم الملف: 13") == ["ضاوي"]


# --- titles and role words ----------------------------------------------------
@pytest.mark.parametrize("text", [
    "هي السيدة الاولى في البلاد",
    "قام بها سعادة الدكتور رئيس الجامعة",
    "درس مع طبيب نفسي فرنسي مشهور",
])
def test_a_title_followed_by_a_description(text):
    assert names(text) == []


@pytest.mark.parametrize("text, expected", [
    ("الموظف جواهر من مواليد 1996", ["جواهر"]),
    ("وأكد الطبيب علي موسي مدير القسم", ["علي موسي"]),
    ("الدكتور رمضان عبدالله شلح حضر", ["رمضان عبدالله شلح"]),
])
def test_weak_triggers_take_a_short_name(text, expected):
    assert names(text) == expected


# --- places and institutions named after people -------------------------------
@pytest.mark.parametrize("text", [
    "راجع مركز الملك راشد بن سعد للأورام",
    "يقع في شارع الأمير سلطان بن فهد",
    "تحويل إلى مستشفى الملك فهد",
    "زار الوفد ضريح سعد بن مالك",
    "الموقع على طريق الملك فهد",
])
def test_places_and_institutions_are_not_people(text):
    assert names(text) == []


def test_a_title_before_a_structured_name_is_a_person():
    assert names("استقبل الأمير راشد بن سعد آل فهد الوفد") == ["راشد بن سعد آل فهد"]


def test_ahmad_followed_by_allah_is_a_verb():
    assert names("احمد الله على نعمته") == []
