"""Arabic name lexicon: what counts as evidence of a person, and what does not."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tabayyan import scan
from tabayyan.detectors import name_lexicon as lex

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
import realistic_corpus as corpus  # noqa: E402


def names(text: str) -> list[str]:
    return [m.value for m in scan(text) if m.entity_type.value == "arabic_name"]


# --- the lexicon itself -----------------------------------------------------
def test_sets_do_not_overlap():
    assert not lex.GIVEN_STRONG & lex.GIVEN_AMBIGUOUS
    assert not lex.FAMILY_STRONG & lex.FAMILY_AMBIGUOUS
    assert not (lex.GIVEN_STRONG | lex.GIVEN_AMBIGUOUS) & (lex.FAMILY_STRONG | lex.FAMILY_AMBIGUOUS)
    assert lex.BRAND_FAMILIES <= (lex.FAMILY_STRONG | lex.FAMILY_AMBIGUOUS)


def test_lexicon_has_a_useful_size():
    assert len(lex.GIVEN_STRONG) >= 200 and len(lex.FAMILY_STRONG) >= 150
    assert len(lex.GIVEN_AMBIGUOUS) >= 80 and len(lex.FAMILY_AMBIGUOUS) >= 50


def test_held_out_names_stay_out_of_the_lexicon():
    # The benchmark reports name recall separately on these. Adding one here
    # would quietly turn the out-of-lexicon measurement into an in-lexicon one.
    everything = (lex.GIVEN_STRONG | lex.GIVEN_AMBIGUOUS | lex.FAMILY_STRONG
                  | lex.FAMILY_AMBIGUOUS)
    held_out = corpus.RARE_MALE_AR + corpus.RARE_FEMALE_AR + corpus.RARE_FAMILY_AR
    leaked = sorted(n for n in held_out if lex.fold(n) in everything)
    assert leaked == []


def test_words_that_are_also_names_are_marked_ambiguous():
    for word in ["عمر", "سارة", "صالح", "سعيد", "أمل", "حسن", "علي", "تركي", "حمد", "سلمى", "منى"]:
        assert lex.fold(word) in lex.GIVEN_AMBIGUOUS, word
    for word in ["الشهري", "السلمي", "العمودي", "الحربي", "المدني", "الشريف", "القاضي", "الخريف"]:
        assert lex.fold(word) in lex.FAMILY_AMBIGUOUS, word


def test_fold_handles_hamza_tatweel_and_vowel_marks():
    assert lex.fold("أحمد") == lex.fold("احمد") == "احمد"
    assert lex.fold("اســامة") == "اسامة"
    assert lex.fold("مُحَمَّد") == "محمد"
    assert lex.fold("منى") != lex.fold("مني")          # ى and ي are not folded


# --- names that are found ---------------------------------------------------
@pytest.mark.parametrize("text, expected", [
    ("كلمت نورة العتيبي أمس", ["نورة العتيبي"]),
    ("جوال سعود السبيعي هو", ["سعود السبيعي"]),
    ("يا زياد خالد العنزي وينك", ["زياد خالد العنزي"]),
    ("محمد خالد", ["محمد خالد"]),                       # two given names
    ("علي القحطاني", ["علي القحطاني"]),                  # ambiguous given + clear family
    ("محمد الشهري", ["محمد الشهري"]),                    # clear given + ambiguous family
    ("حسن صالح الشريف", ["حسن صالح الشريف"]),            # three ambiguous tokens in a row
    ("يا فهد وينك", ["فهد"]),                            # an unambiguous given name alone
    ("راجعنا القحطاني أمس", ["القحطاني"]),               # an unambiguous family name alone
    ("ومحمد العتيبي حضر", ["محمد العتيبي"]),             # proclitic و, not part of the span
    ("أرسلتها لفهد اليوم", ["فهد"]),                     # proclitic ل
    ("احمد الدوسري", ["احمد الدوسري"]),                  # hamza-less spelling
    ("اســامة الجهني", ["اســامة الجهني"]),               # tatweel
    ("محمد العتيبي الروقي", ["محمد العتيبي الروقي"]),    # tribe and branch
])
def test_lexicon_names(text, expected):
    assert names(text) == expected


# --- family names the lexicon does not contain ------------------------------
@pytest.mark.parametrize("text, expected", [
    ("ومحمد الغشام حضر", ["محمد الغشام"]),
    ("قابلت فيصل البراك", ["فيصل البراك"]),
    ("خالد أبو إسماعيل اتصل", ["خالد أبو إسماعيل"]),     # two-word family name
    ("أحمد عز يحدد الأسعار", ["أحمد عز"]),               # two-letter family name
])
def test_unknown_family_name_after_a_clear_given_name_is_covered(text, expected):
    assert names(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("قال محمد إنه سيحضر", ["محمد"]),
    ("أرسل خالد التقرير أمس", ["خالد"]),
    ("محمد يقول الطلب جاهز", ["محمد"]),
    ("فيصل ووزيرة الدولة", ["فيصل"]),                    # conjunction, not a surname
    ("يوسف للمشاركة في", ["يوسف"]),                      # purpose clause
    ("موسى رأى أن الموضوع", ["موسى"]),
    ("طه شروطاً لقبول", ["طه"]),                         # tanween: an indefinite noun
    ("الحساب باسم ماجد والآيبان", ["ماجد"]),
    ("إسماعيل اتصل اليوم", ["إسماعيل"]),
])
def test_following_word_that_is_not_a_surname_is_left_alone(text, expected):
    assert names(text) == expected


# --- given names the lexicon does not contain -------------------------------
@pytest.mark.parametrize("text, expected", [
    ("هذال القحطاني", ["هذال القحطاني"]),
    ("مرزوق القرني", ["مرزوق القرني"]),
    ("ثامر فلاح الزهراني", ["ثامر فلاح الزهراني"]),       # two unknown given names
    ("يا مناحي الرشيدي وينك", ["مناحي الرشيدي"]),
    ("كلم بخيتة البلوي", ["بخيتة البلوي"]),
    ("حساب مزنة البقمي", ["مزنة البقمي"]),
    ("تم تحويل مفرح القحطاني", ["مفرح القحطاني"]),
    ("اتصل هذال القحطاني", ["هذال القحطاني"]),
])
def test_unknown_given_name_before_a_clear_family_name_is_covered(text, expected):
    # Covering only the family name would leave a half-redacted name.
    assert names(text) == expected


@pytest.mark.parametrize("text", [
    "كلمت القحطاني أمس",          # verb
    "راجعنا القحطاني",
    "قال القحطاني إن الطلب جاهز",
    "المهندس القحطاني حضر",        # title
    "مع الشهراني",                 # preposition
    "ملف القحطاني جاهز",           # something the person has
    "سيارة الدوسري",
    "زوجة العتيبي",
    "موظف القحطاني",
    "طلب العنزي مرفوض",
    "رقمه القحطاني",               # pronoun ending
])
def test_ordinary_word_before_a_family_name_is_left_alone(text):
    (found,) = names(text)
    assert " " not in found, found


def test_looking_back_stops_after_two_words_and_never_before_a_brand():
    assert names("ثامر فلاح ضاوي الزهراني") == ["فلاح ضاوي الزهراني"]
    assert names("فرع الراجحي") == []
    assert names("شركة أبناء القحطاني") == ["القحطاني"]


def test_unknown_given_and_unknown_family_is_a_known_gap():
    assert names("هذال الغشام") == []


# --- ordinary text that must stay untouched --------------------------------
@pytest.mark.parametrize("text", [
    "الراتب الشهري 5000 ريال",              # الشهري = monthly
    "الحل السلمي للأزمة",                   # السلمي = peaceful
    "الخط العمودي والأفقي",                 # العمودي = vertical
    "عمر المريض 45 سنة",                    # عمر = age
    "أخبار سارة اليوم",                     # سارة = pleasant
    "بحمد الله تم الإنجاز",                 # ب + حمد
    "وصلت برقية عاجلة",                     # ب + رقية would be a name
    "يعاني من بدانة مفرطة",                 # ب + دانة would be a name
    "الطقس جميل وسعيد",
    "هذا القرار صالح للتطبيق",
    "حل سلمى للمشكلات",                     # ى written for ي
    "هذا الكتاب مني لك",
    "مسلسل تركي جديد",
    "زيد المبلغ بنسبة عشرة",
    "غير مجدي اقتصاديا",
    "منطقة آمنة",
    "السجل المدني",
    "المجال الحربي",
    "سامرّاء مدينة عراقية",                 # vowel mark inside the word
    "حسن الشريف",                           # two ambiguous tokens: not enough
    "علي الشهري",
])
def test_ordinary_words_are_not_names(text):
    assert names(text) == []


@pytest.mark.parametrize("text", [
    "مصرف الراجحي فرع العليا", "حولت لك على الراجحي", "صيدلية النهدي", "أسواق التميمي",
    "مستشفى سليمان الحبيب", "بمستشفى الحسين الجامعي", "طريق الملك فهد", "جامعة الملك سعود",
    "مطار الملك خالد الدولي", "شارع الأمير سلطان", "حي الملك فيصل", "شركة القحطاني للمقاولات",
    "ميناء بور فؤاد",
])
def test_organisations_places_and_royal_titles_are_not_private_persons(text):
    assert names(text) == []


def test_a_brand_family_with_a_given_name_is_still_a_person():
    assert names("كلمني عبدالله الراجحي") == ["عبدالله الراجحي"]
    assert names("فهد النهدي") == ["فهد النهدي"]


# --- trigger and particle rules: boundaries --------------------------------
@pytest.mark.parametrize("text", [
    "السيدات والسادة الكرام",        # "السيد" inside "السيدات"
    "المريضات في القسم",
    "الدكتوراه في الهندسة",          # "الدكتور" inside "الدكتوراه"
    "طبيبات القسم مشغولات",
    "الاسماء المطلوبة هنا",          # "اسم" inside "الاسماء"
    "اسمنت وحديد للبناء",            # "اسم" inside "اسمنت"
])
def test_trigger_does_not_fire_inside_a_longer_word(text):
    assert names(text) == []


@pytest.mark.parametrize("text, expected", [
    ("السيد خالد العمري", ["خالد العمري"]),
    ("السيدة: نورة الحربي", ["نورة الحربي"]),
    ("اسم المريضة: هند العتيبي", ["هند العتيبي"]),
    ("الدكتور فيصل الغشام", ["فيصل الغشام"]),
    ("د. هذال الغشام", ["هذال الغشام"]),                # trigger covers names outside the lexicon
    ("Name: طلال العسيري", ["طلال العسيري"]),
])
def test_triggers_still_work(text, expected):
    assert names(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("عمر عبدالرحمن الزهراني يقول الطلبية جاهزة", ["عمر عبدالرحمن الزهراني"]),
    ("تم تحويل عبدالله الغشام إلى قسم الباطنة", ["عبدالله الغشام"]),
    ("المريض فهد بن سعد قال انه بخير", ["فهد بن سعد"]),
    ("السيد محمد أمين الحربي المحترم", ["محمد أمين الحربي"]),
    ("الاسم: أم عبدالعزيز", ["أم عبدالعزيز"]),
    ("ابو مازن وصل", ["ابو مازن"]),                      # kunya written without hamza
    ("عبدالعزيز بن محمد آل سعود", ["عبدالعزيز بن محمد آل سعود"]),
])
def test_captured_runs_stop_at_the_end_of_the_name(text, expected):
    assert names(text) == expected


# --- a role noun with no colon -------------------------------------------------
@pytest.mark.parametrize("text", [
    "المريض جاهز للخروج",              # redacted "جاهز" in 0.16.0 and earlier
    "ملف المريض جاهز",
    "الموظف مجاز اليوم",
    "المراجع ينتظر",
    "المراجعة تبين النتائج",
    "الطبيب يوصي بالراحة",
    "المريضة تعاني من صداع",
])
def test_a_role_noun_followed_by_ordinary_words_is_not_a_name(text):
    assert names(text) == []


@pytest.mark.parametrize("text, expected", [
    ("المريض خالد العتيبي يشكو من صداع", ["خالد العتيبي"]),      # a known name follows
    ("المريضة نورة", ["نورة"]),
    ("الموظف عبدالله الغشام", ["عبدالله الغشام"]),
    ("المريض هذال بن فلاح", ["هذال بن فلاح"]),                    # a particle is evidence
    ("المريض: هذال الغشام", ["هذال الغشام"]),                     # a colon makes it a label
    ("اسم المريض هذال الغشام", ["هذال الغشام"]),
    ("الدكتور هذال الغشام", ["هذال الغشام"]),                     # titles are unchanged
])
def test_a_role_noun_introduces_a_name_when_there_is_evidence(text, expected):
    assert names(text) == expected


def test_unknown_name_after_a_bare_role_noun_is_a_known_gap():
    assert names("المريض هذال الغشام") == []


def test_name_matches_stay_low_confidence_and_are_person_data():
    (m,) = [m for m in scan("كلمت نورة العتيبي") if m.entity_type.value == "arabic_name"]
    assert m.confidence.value == "low" and m.category.value == "person"
    assert "lexicon" in m.notes
