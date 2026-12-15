"""Names in Latin script: lexicon, structure, titles and labels."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tabayyan import scan, scan_and_redact
from tabayyan.detectors import latin_name_lexicon as lex

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
import realistic_corpus as corpus  # noqa: E402


def names(text: str) -> list[str]:
    return [m.value for m in scan(text) if m.entity_type.value == "latin_name"]


# --- the lexicon ------------------------------------------------------------
def test_sets_do_not_overlap():
    assert not lex.GIVEN_STRONG & lex.GIVEN_AMBIGUOUS
    assert not lex.FAMILY_STRONG & lex.FAMILY_AMBIGUOUS
    assert not (lex.GIVEN_STRONG | lex.GIVEN_AMBIGUOUS) & (lex.FAMILY_STRONG | lex.FAMILY_AMBIGUOUS)
    assert lex.BRAND_FAMILIES <= lex.FAMILY_STRONG
    assert not lex.NOT_A_FAMILY_AFTER_AL & lex.FAMILY_STRONG


def test_lexicon_has_a_useful_size():
    assert len(lex.GIVEN_STRONG) >= 400 and len(lex.FAMILY_STRONG) >= 250


def test_held_out_names_stay_out_of_the_lexicon():
    everything = (lex.GIVEN_STRONG | lex.GIVEN_AMBIGUOUS | lex.FAMILY_STRONG | lex.FAMILY_AMBIGUOUS)
    held_out = corpus.RARE_MALE_EN + corpus.RARE_FEMALE_EN + [f[3:] for f in corpus.RARE_FAMILY_EN]
    assert sorted(n for n in held_out if lex.key(n) in everything) == []


@pytest.mark.parametrize("spellings", [
    ["Mohammed", "Mohamed"], ["Abdullah", "Abdulla"], ["Sarah", "Sara"], ["Asiri", "Aseeri", "Assiri"],
    ["Harbi", "Harby"], ["Qahtani", "Kahtani"], ["Dosari", "Dossari", "Dossary"], ["Noor", "Nur"],
    ["Al-Qahtani", "Alqahtani", "AlQahtani", "ALQAHTANI"],
])
def test_key_merges_spellings_of_one_name(spellings):
    assert len({lex.key(s) for s in spellings}) == 1


@pytest.mark.parametrize("a, b", [
    ("Saad", "Sad"), ("Saleh", "Sale"), ("Turki", "Turkey"), ("Alaa", "Allah"), ("Samer", "Summer"),
])
def test_key_keeps_names_apart_from_english_words(a, b):
    assert lex.key(a) != lex.key(b)


# --- names found from the lexicon ------------------------------------------
@pytest.mark.parametrize("text, expected", [
    ("Khalid Alotaibi will pick it up", ["Khalid Alotaibi"]),
    ("the customer Noura Al-Qahtani (n@example.sa)", ["Noura Al-Qahtani"]),
    ("signed by Fahad Al Shehri today", ["Fahad Al Shehri"]),
    ("Mohammad AlGhamdi", ["Mohammad AlGhamdi"]),
    ("MOHAMMED AL-QAHTANI", ["MOHAMMED AL-QAHTANI"]),
    ("call khalid alotaibi tomorrow", ["khalid alotaibi"]),
    ("Mohammed bin Salman Al Dosari called", ["Mohammed bin Salman Al Dosari"]),
    ("Abdul Rahman Al-Faisal", ["Abdul Rahman Al-Faisal"]),
    ("Abdul-Aziz Alharbi", ["Abdul-Aziz Alharbi"]),
    ("Abu Fahad called", ["Abu Fahad"]),
    ("Hi Khalid, please check", ["Khalid"]),
    ("Ali and Omar went", ["Ali", "Omar"]),
    ("Fahad's car", ["Fahad"]),
    ("ask Alqahtani about it", ["Alqahtani"]),
])
def test_lexicon_names(text, expected):
    assert names(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("Khalid Barakat joined", ["Khalid Barakat"]),               # unknown family name
    ("Sultan Al-Ghasham", ["Sultan Al-Ghasham"]),                # ambiguous given + Al-Unknown
    ("Hathal Al-Qahtani signed", ["Hathal Al-Qahtani"]),         # unknown given name
    ("the customer Mutlaq Falah Alharbi (m@example.sa)", ["Mutlaq Falah Alharbi"]),
    ("Offer letter for DAKHEEL ALMALKI (Iqama", ["DAKHEEL ALMALKI"]),
    ("Hathal bin Falah Al Ghasham", ["Hathal bin Falah Al Ghasham"]),   # structure only
])
def test_name_parts_outside_the_lexicon_are_covered_beside_a_known_part(text, expected):
    assert names(text) == expected


def test_a_verb_at_the_start_of_a_sentence_is_not_a_given_name():
    assert names("Emailed Alqahtani yesterday.") == ["Alqahtani"]
    assert names("Please call Alotaibi") == ["Alotaibi"]


# --- titles, greetings and labels: any name, in any language ----------------
@pytest.mark.parametrize("text, expected", [
    ("Mr. Smith arrived", ["Smith"]),
    ("Dr Maria Garcia will see you", ["Maria Garcia"]),
    ("MR. KHALID ALOTAIBI", ["KHALID ALOTAIBI"]),
    ("Dear John,", ["John"]),
    ("Dear Wadha Alfawzan,\n\nYour request", ["Wadha Alfawzan"]),
    ("Patient Name: John Smith", ["John Smith"]),
    ("Full name: Priya Nair", ["Priya Nair"]),
    ("Employee: Fahad Abdul Rahman Al Shehri", ["Fahad Abdul Rahman Al Shehri"]),
    ('{"customer": "Wadha Alfawzan", "email": "w@example.sa"}', ["Wadha Alfawzan"]),
    ("Patient Hathal Alghasham, MRN 123", ["Hathal Alghasham"]),
    ("Name: KHALID", ["KHALID"]),
])
def test_titles_greetings_and_labels(text, expected):
    assert names(text) == expected


# --- ordinary text that must stay untouched --------------------------------
@pytest.mark.parametrize("text", [
    "Sad news from Sale",
    "Ally Bank and Turkey",
    "Already done. Also, although it works",
    "Bloody Mary",
    "Sultan of Oman",                       # ambiguous given name alone
    "Amin said yes",
    "Noor Riyadh festival",
    "Ramadan Kareem",
    "Eid Mubarak",
    "the recycle bin is full",
    "et al. 2020",
    "MRN ALI",                              # one word in capitals
    "Dear Customer,",
    "Dear Sir or Madam,",
    "Hello World",
    "Hi Team,",
    "Customer Service Team",
    "Patient Care Unit",
    "Employee Self Service",
    "File name: Report Final",
    "Company Name: Example Trading",
    "name = None",
    "I(name='LONG')",
    "name: None",
    "name='MainThread'",
    "MS Compiler version",
])
def test_ordinary_text_is_not_a_name(text):
    assert names(text) == []


@pytest.mark.parametrize("text", [
    "Al Rajhi Bank transfer", "Dr. Sulaiman Al Habib Hospital", "King Fahd Road",
    "Prince Sultan University", "King Abdullah Financial District", "Al Khobar branch",
    "Al Hilal won", "Al-Jazeera reported", "Saleh & Sons Co", "Alotaibi Trading Est",
    "Bank Albilad", "Tamimi Markets", "ask Al Rajhi about the transfer",
])
def test_organisations_places_and_royal_titles_are_not_private_persons(text):
    assert names(text) == []


def test_a_brand_family_with_a_given_name_is_still_a_person():
    assert names("Abdullah Al Rajhi called") == ["Abdullah Al Rajhi"]


# --- limits the docs state --------------------------------------------------
def test_known_gaps():
    assert names("John Smith called") == []                 # no title, label or lexicon
    assert names("Hathal Alghasham called") == []           # both parts outside the lexicon
    assert names("mohammed called") == []                   # lower case, alone
    assert names("FAHAD") == []                             # one word in capitals


# --- wiring -----------------------------------------------------------------
def test_matches_are_low_confidence_person_data():
    (m,) = [m for m in scan("Khalid Alotaibi") if m.entity_type.value == "latin_name"]
    assert m.confidence.value == "low" and m.category.value == "person"
    assert m.detector == "latin_name"


def test_redaction_and_mixed_script_text():
    out = scan_and_redact("العميل Khalid Alotaibi جواله 0551234567", "mask").text
    assert "Khalid" not in out and "Alotaibi" not in out and "0551234567" not in out
    both = scan("نورة العتيبي and Sara Alharbi")
    assert {m.entity_type.value for m in both} == {"arabic_name", "latin_name"}


def test_detector_can_be_disabled_by_name():
    from tabayyan import DetectionEngine
    from tabayyan.detectors import DEFAULT_DETECTORS
    engine = DetectionEngine([d for d in DEFAULT_DETECTORS if d.name != "latin_name"])
    assert [m for m in engine.scan("Khalid Alotaibi") if m.entity_type.value == "latin_name"] == []
