"""Regression gate over the realistic-phrasing benchmark.

The full report lives in benchmarks/REALISTIC.md. This test runs a smaller,
fixed sample and fails if detection gets worse than the recorded floors. The
floors sit a little below today's numbers: they exist to catch regressions,
not to certify quality. When a detector improves, raise them.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))

import realistic  # noqa: E402
from realistic_corpus import PII_FORMATS, TEMPLATES, UNSUPPORTED, build, render  # noqa: E402


@pytest.fixture(scope="module")
def result():
    return realistic.score(build(seed=7, n=1440), realistic.tabayyan_system)


def rate(result, kind):
    c = result["by_type"][kind]
    return c["protected"] / c["total"]


# --- the corpus itself ------------------------------------------------------
def test_corpus_is_deterministic():
    a, b = build(seed=3, n=144), build(seed=3, n=144)
    assert [d.text for d in a] == [d.text for d in b]
    assert [d.text for d in a] != [d.text for d in build(seed=4, n=144)]


def test_gold_spans_point_at_the_values():
    import random
    rng = random.Random(1)
    for genre, template in TEMPLATES:
        doc = render(rng, genre, template)
        for span in doc.gold + doc.noise:
            value = doc.text[span.start:span.end]
            assert value and value == value.strip(), (genre, span, value)
        assert "{" not in doc.text.replace('{"', "") or genre == "json"


def test_every_type_and_every_template_slot_is_known():
    import re
    used = set()
    for _, template in TEMPLATES:
        for noise, kind, _tag in re.findall(r"\{(~?)([a-z_0-9]+)(?::([a-z_]+))?\}", template.replace("{{", "")):
            if not noise:
                used.add(kind)
    assert used == set(PII_FORMATS), used ^ set(PII_FORMATS)
    assert set(realistic.EXPECTED) == set(PII_FORMATS) == set(realistic.ORDER)


# --- floors -----------------------------------------------------------------
@pytest.mark.parametrize("kind", ["iqama", "iban", "card", "email", "vat", "cr", "ip"])
def test_checksum_and_format_types_are_fully_protected(result, kind):
    assert rate(result, kind) == 1.0


# Floors allow for sampling noise: at this sample size a type with ~100 values
# moves by several points between seeds, so a floor set just under one
# measurement fails whenever the corpus changes. They catch real regressions,
# not one-point shifts.
@pytest.mark.parametrize("kind, floor", [
    ("nid", 0.97), ("mobile", 0.93), ("landline", 0.93), ("mrn", 0.85),
    ("name_ar", 0.78),
    ("name_en", 0.86),
    ("dob", 0.72),
])
def test_recall_floors(result, kind, floor):
    assert rate(result, kind) >= floor, f"{kind} fell to {rate(result, kind):.3f}"


def test_birth_dates_need_a_label(result):
    by_context = result["by_context"]
    labelled, bare = by_context[("dob", "labeled")], by_context[("dob", "bare")]
    assert labelled["protected"] / labelled["total"] >= 0.95
    # A date with nothing beside it that says "birth" is not reported.
    assert bare["total"] > 10 and bare["protected"] == 0


def test_latin_names_inside_and_outside_the_lexicon(result):
    pools = result["by_pool_en"]
    assert pools["common"]["protected"] / pools["common"]["total"] >= 0.95
    # Held-out names are found only through titles, labels and structure.
    assert pools["rare"]["protected"] / pools["rare"]["total"] >= 0.55
    assert sum(c["partial"] for c in pools.values()) == 0


def test_names_inside_the_lexicon_are_covered(result):
    pools = result["by_pool"]
    assert pools["common"]["protected"] / pools["common"]["total"] >= 0.93


def test_overall_floor_for_supported_types(result):
    supported = [t for t in realistic.ORDER if t not in UNSUPPORTED]
    total = realistic.totals(result, supported)
    assert total["protected"] / total["total"] >= 0.85


def test_no_identifier_is_left_partly_exposed(result):
    # A half-redacted identifier is worse than an obvious miss: it looks handled.
    partial = {kind: c["partial"] for kind, c in result["by_type"].items() if c["partial"]}
    # Names are the exception, and only outside the lexicon: a known family
    # name is covered while an unknown given name beside it is not.
    assert set(partial) <= {"name_ar"}
    assert result["by_pool"]["common"]["partial"] == 0
    assert result["by_pool"]["rare"]["partial"] == 0


def test_false_positive_ceiling(result):
    assert 1000 * result["false_positives"] / result["docs"] <= 25
    assert result["true_positives"] / result["predictions"] >= 0.985


def test_unsupported_types_are_reported_not_hidden(result):
    # If these start being detected, move them out of UNSUPPORTED.
    for kind in UNSUPPORTED:
        assert rate(result, kind) == 0.0


def test_report_renders_and_states_its_limits():
    corpus = build(seed=7, n=288)
    results = {name: realistic.score(corpus, system) for name, system in realistic.SYSTEMS.items()}
    report = realistic.render(results, 288, 7)
    assert "## Limits" in report and "Synthetic" in report and "Same author" in report
