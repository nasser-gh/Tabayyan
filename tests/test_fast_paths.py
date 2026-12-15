"""The fast paths must give exactly what the slow, obvious code gives.

Normalization and case-insensitive label search were rewritten for speed.
Each is checked here against a plain reference implementation on arbitrary
input, because a fast path that is subtly different is an evasion hole.
"""
from __future__ import annotations

import re
import time
import unicodedata

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tabayyan import scan
from tabayyan.detectors.base import case_insensitive
from tabayyan.normalize import _DIGIT_FOLD, _EXTRA_STRIP, normalize


def _reference_normalize(text: str) -> "tuple[str, list[int]]":
    """The original character-by-character implementation."""
    out, src = [], []
    for i, ch in enumerate(text):
        if ch in _EXTRA_STRIP or unicodedata.category(ch) == "Cf":
            continue
        folded = _DIGIT_FOLD.get(ch)
        if folded is None:
            folded = unicodedata.normalize("NFKC", ch)
            if not folded:
                continue
        for c in folded:
            out.append(c)
            src.append(i)
    return "".join(out), src


_mixed = st.text(
    st.one_of(
        st.characters(),                                           # anything at all
        st.sampled_from(list("abcXYZ 0123456789٠١٢٣٤٥٦٧٨٩۰۱۲أبتثةهـ،")),
        st.sampled_from(["​", "‍", "‮", "­", "﻿", "０", "９", "Ａ", "ﷺ", "ﻻ", "ﬁ"]),
    ),
    max_size=80,
)


@given(_mixed)
def test_normalize_matches_the_reference(text):
    n = normalize(text)
    ref_text, ref_src = _reference_normalize(text)
    assert n.text == ref_text
    assert list(n._src) == ref_src
    if n.unchanged:
        assert ref_text == text and ref_src == list(range(len(text)))


@pytest.mark.parametrize("text", [
    "", "plain ascii 0551234567", "نص عربي عادي 0551234567", "رقم ٠٥٥١٢٣٤٥٦٧", "zero​width",
    "ﬁnance ０５５", "‮abc", "a­b", "ﷺ",
])
def test_normalize_examples(text):
    n = normalize(text)
    ref_text, ref_src = _reference_normalize(text)
    assert (n.text, list(n._src)) == (ref_text, ref_src)
    for start in range(len(n.text)):
        o_start, o_end = n.map_span(start, start + 1)
        assert 0 <= o_start < o_end <= len(text)


def test_unchanged_text_is_returned_as_is():
    for text in ("plain ascii", "نص عربي بأرقام 123"):
        n = normalize(text)
        assert n.unchanged and n.text is text and n.map_span(2, 5) == (2, 5)
    assert not normalize("رقم ٠٥٥").unchanged


_PATTERNS = [
    r"(?<![A-Za-z])(?:mrn|vat|trn)(?![A-Za-z])",
    r"national[\s_]*id|\bid\b|iqama",
    r"tax\s+(?:id|number)|ضريب",
    r"(?:password|secret|token)[\"']?\s*[:=]\s*[\"']?([^\s\"',;`]{4,})",
]
_labelish = st.text(st.sampled_from(list("mrnMRNvatVATidID nationalNATIONAL_ passwordPASSWORD:='\"taxTAX ضريبİıſKǅß\n12ab")),
                    max_size=60)


@pytest.mark.parametrize("source", _PATTERNS)
@given(text=_labelish)
def test_case_insensitive_search_matches_ignorecase(source, text):
    slow = [m.span() for m in re.compile(source, re.IGNORECASE).finditer(text)]
    fast = [m.span() for m in case_insensitive(source).finditer(text)]
    # The alphabet includes the letters where lower-casing and IGNORECASE
    # disagree (İ, ı, ſ, the Kelvin sign): the helper must fall back for them.
    assert fast == slow


def test_case_insensitive_falls_back_when_lowering_changes_length():
    text = "İ MRN 483920"                    # "İ".lower() is two characters
    assert len(text.lower()) != len(text)
    assert ("medical_record_number", "483920") in [(m.entity_type.value, m.value) for m in scan(text)]


def test_pattern_with_upper_case_escapes_is_not_lowered():
    assert [m.group(0) for m in case_insensitive(r"ID\S+").finditer("id123 ID456 xx")] == ["id123", "ID456"]


def test_values_keep_their_original_case():
    found = {(m.entity_type.value, m.value) for m in scan("MRN: AB-10293 and DB_PASSWORD = 'HunTer2xyZ9'")}
    assert ("medical_record_number", "AB-10293") in found
    assert ("credential", "HunTer2xyZ9") in found


# --- no quadratic behaviour on one long, dense document ---------------------
def _seconds(text: str) -> float:
    start = time.perf_counter()
    scan(text)
    return time.perf_counter() - start


@pytest.mark.parametrize("line", [
    "كلمت نورة العتيبي أمس بخصوص طلب مرزوق القرني، الجوال 0551234567. ",
    "Hi team, the customer Khalid Alotaibi (k@example.sa) called 0551234567 today. ",
])
def test_time_grows_in_step_with_length(line):
    _seconds(line * 50)                                  # warm caches
    small = min(_seconds(line * 400) for _ in range(3))
    large = min(_seconds(line * 3200) for _ in range(3))
    # Eight times the text. Linear work gives about 8x; the old overlap check
    # in the name detector gave far more. The bound is loose on purpose.
    assert large < small * 24
