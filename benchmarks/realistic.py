"""Realistic-phrasing benchmark: recall and false positives in the same text.

`run.py` measures false positives on decoys and `recall.py` measures recall on
one clean value in light noise. Both report near-perfect numbers, which says
the detectors meet their own design assumptions. This benchmark asks the
harder question: in documents shaped like real LLM traffic, with identifiers
typed the way people type them, how much personal data is actually covered,
and how often is an ordinary number flagged?

Metrics (see REALISTIC.md for the full definitions):
  protected  a gold value with >= 90% of its non-space characters inside
             detected spans, whatever the label. This is what redaction needs.
  partial    some characters covered, but under 90%: part of the value leaks.
  missed     nothing covered.
  typed      protected and labelled with the expected entity type.
  false positive  a detected span that overlaps no gold value.

Run:  python benchmarks/realistic.py [--write] [--n 4000] [--seed 2026]
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from realistic_corpus import TEMPLATES, UNSUPPORTED, build  # noqa: E402

from tabayyan import DetectionEngine, __version__  # noqa: E402

PROTECTED_AT = 0.90
# A detection that hits a real value but also swallows more than this many
# non-space characters of surrounding text is counted as an over-capture.
OVERCAPTURE_AT = 5

# Gold type -> the Tabayyan entity type expected for it (None = unsupported).
EXPECTED = {
    "nid": "saudi_national_id", "iqama": "saudi_iqama", "mobile": "saudi_mobile",
    "landline": "saudi_landline", "iban": "saudi_iban", "card": "credit_card",
    "email": "email", "mrn": "medical_record_number", "vat": "saudi_vat",
    "cr": "saudi_cr", "name_ar": "arabic_name", "name_en": "latin_name", "dob": "date_of_birth",
    "ip": "ip_address",
}
ORDER = ["nid", "iqama", "iban", "card", "mobile", "landline", "email", "vat", "cr", "mrn",
         "ip", "name_ar", "name_en", "dob"]


# --- systems under test: text -> [(start, end, label)] ----------------------
_engine = DetectionEngine()


def tabayyan_system(text: str):
    return [(m.start, m.end, m.entity_type.value) for m in _engine.scan(text)]


# What a developer writes in ten minutes: format-only patterns, ASCII digits,
# no checksum, no grouping. The usual first attempt, used here as a floor.
_NAIVE = [
    ("saudi_national_id", re.compile(r"(?<!\d)[12]\d{9}(?!\d)")),
    ("saudi_iban", re.compile(r"SA\d{22}")),
    ("saudi_mobile", re.compile(r"(?<!\d)(?:\+?966|0)5\d{8}(?!\d)")),
    ("credit_card", re.compile(r"(?<!\d)\d{16}(?!\d)")),
    ("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
]


def naive_system(text: str):
    return [(m.start(), m.end(), label) for label, rx in _NAIVE for m in rx.finditer(text)]


SYSTEMS = {"tabayyan": tabayyan_system, "naive regex": naive_system}


# --- scoring ----------------------------------------------------------------
def _overlaps(a_start, a_end, b_start, b_end) -> bool:
    return a_start < b_end and b_start < a_end


def score(corpus, system) -> dict:
    by_type = defaultdict(Counter)
    by_format = defaultdict(Counter)
    by_context = defaultdict(Counter)
    by_genre = defaultdict(Counter)
    by_pool = defaultdict(Counter)
    by_pool_en = defaultdict(Counter)
    fp_by_source = Counter()
    fp_by_label = Counter()
    predictions = true_positives = 0
    docs_with_fp = 0
    misses: dict = defaultdict(list)
    false_positives: list = []
    overcapture_by_label = Counter()
    overcaptures: list = []

    for doc in corpus:
        preds = system(doc.text)
        covered = bytearray(len(doc.text))
        for start, end, _ in preds:
            for i in range(max(0, start), min(len(doc.text), end)):
                covered[i] = 1

        for g in doc.gold:
            chars = [i for i in range(g.start, g.end) if not doc.text[i].isspace()]
            hit = sum(covered[i] for i in chars)
            ratio = hit / len(chars) if chars else 0.0
            outcome = "protected" if ratio >= PROTECTED_AT else ("partial" if hit else "missed")
            labels = {label for s, e, label in preds if _overlaps(s, e, g.start, g.end)}
            typed = outcome == "protected" and EXPECTED[g.type] in labels
            tables = [(by_type, g.type), (by_format, (g.type, g.format)),
                      (by_context, (g.type, g.context or "-")), (by_genre, doc.genre)]
            if g.pool:
                tables.append((by_pool if g.type == "name_ar" else by_pool_en, g.pool))
            for table, key in tables:
                table[key]["total"] += 1
                table[key][outcome] += 1
                table[key]["typed"] += typed
            if outcome != "protected" and len(misses[g.type]) < 400:
                misses[g.type].append((g.format, outcome, doc.text[max(0, g.start - 22):g.end + 12]))

        doc_fp = False
        for start, end, label in preds:
            predictions += 1
            if any(_overlaps(start, end, g.start, g.end) for g in doc.gold):
                true_positives += 1
                excess = sum(
                    1 for i in range(max(0, start), min(len(doc.text), end))
                    if not doc.text[i].isspace()
                    and not any(g.start <= i < g.end for g in doc.gold)
                )
                if excess > OVERCAPTURE_AT:
                    overcapture_by_label[label] += 1
                    if len(overcaptures) < 200:
                        overcaptures.append((label, doc.text[max(0, start):end]))
                continue
            doc_fp = True
            source = next((n.type for n in doc.noise if _overlaps(start, end, n.start, n.end)),
                          "other text")
            fp_by_source[source] += 1
            fp_by_label[label] += 1
            if len(false_positives) < 400:
                false_positives.append((label, source, doc.text[max(0, start - 18):end + 10]))
        docs_with_fp += doc_fp

    return {
        "by_type": by_type, "by_format": by_format, "by_context": by_context,
        "by_genre": by_genre, "by_pool": by_pool, "by_pool_en": by_pool_en, "fp_by_source": fp_by_source, "fp_by_label": fp_by_label,
        "predictions": predictions, "true_positives": true_positives,
        "false_positives": predictions - true_positives, "docs_with_fp": docs_with_fp,
        "docs": len(corpus), "miss_examples": misses, "fp_examples": false_positives,
        "overcapture_by_label": overcapture_by_label, "overcapture_examples": overcaptures,
    }


def totals(result: dict, types) -> Counter:
    out = Counter()
    for t in types:
        out.update(result["by_type"][t])
    return out


# --- rendering --------------------------------------------------------------
def _pct(n, d) -> str:
    return f"{100 * n / d:.1f}%" if d else "n/a"


def _row(cells) -> str:
    return "| " + " | ".join(str(c) for c in cells) + " |"


def _one_line(s: str) -> str:
    return s.replace("\n", " ⏎ ").replace("|", "\\|")


def render(results: dict, n: int, seed: int) -> str:
    tab, naive = results["tabayyan"], results["naive regex"]
    supported = [t for t in ORDER if t not in UNSUPPORTED]
    sup, all_ = totals(tab, supported), totals(tab, ORDER)
    nsup = totals(naive, supported)
    genres = Counter(g for g, _ in TEMPLATES)

    L = [
        "# Realistic-phrasing benchmark",
        "",
        f"tabayyan {__version__}, seed={seed}, {n} synthetic documents from "
        f"{len(TEMPLATES)} templates in {len(genres)} genres, "
        f"{all_['total']} target values. Regenerate with "
        "`python benchmarks/realistic.py --write`.",
        "",
        "Every value is fabricated. This measures behaviour on **synthetic text with",
        "realistic phrasing**, not on real traffic. Read [Limits](#limits) before",
        "quoting a number.",
        "",
        "## Headline",
        "",
        _row(["", "Tabayyan", "Naive regex"]),
        "|---|---:|---:|",
        _row(["Supported types: values fully protected",
              _pct(sup["protected"], sup["total"]), _pct(nsup["protected"], nsup["total"])]),
        _row(["Supported types: partially exposed",
              _pct(sup["partial"], sup["total"]), _pct(nsup["partial"], nsup["total"])]),
        _row(["Supported types: missed",
              _pct(sup["missed"], sup["total"]), _pct(nsup["missed"], nsup["total"])]),
        _row(["All types incl. unsupported: fully protected",
              _pct(all_["protected"], all_["total"]),
              _pct(totals(naive, ORDER)["protected"], all_["total"])]),
        _row(["False positives per 1,000 documents",
              f"{1000 * tab['false_positives'] / n:.1f}", f"{1000 * naive['false_positives'] / n:.1f}"]),
        _row(["Documents with at least one false positive",
              _pct(tab["docs_with_fp"], n), _pct(naive["docs_with_fp"], n)]),
        _row(["Precision (detections that hit a real value)",
              _pct(tab["true_positives"], tab["predictions"]),
              _pct(naive["true_positives"], naive["predictions"])]),
        _row(["Detections that also swallow surrounding text",
              _pct(sum(tab["overcapture_by_label"].values()), tab["true_positives"]),
              _pct(sum(naive["overcapture_by_label"].values()), naive["true_positives"])]),
        "",
        "*Supported types* are the ones Tabayyan claims to detect; at present that",
        "is every type in the corpus, so the two rows are equal. A supported type is",
        "still scored on all of its values: dates of birth with no label beside them",
        "count as missed, although the detector is label-gated by design. IP",
        "addresses are scored as a target because the library detects them on",
        "purpose, though they are a network identifier rather than personal data.",
        "",
        "## By entity type (Tabayyan)",
        "",
        _row(["Type", "Values", "Protected", "Partial", "Missed", "Protected %", "Correct label %"]),
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for t in ORDER:
        c = tab["by_type"][t]
        note = " *(unsupported)*" if t in UNSUPPORTED else ""
        L.append(_row([t + note, c["total"], c["protected"], c["partial"], c["missed"],
                       _pct(c["protected"], c["total"]),
                       _pct(c["typed"], c["total"]) if EXPECTED[t] else "n/a"]))

    L += ["", "## By written format (Tabayyan)", "",
          "The blended numbers above depend on how often each format appears, which is",
          "a judgement. This table does not: read it to see exactly what is and is not",
          "caught.", "",
          _row(["Type", "Format", "Values", "Protected %", "Partial", "Missed"]),
          "|---|---|---:|---:|---:|---:|"]
    for t in ORDER:
        rows = sorted(((f, c) for (tt, f), c in tab["by_format"].items() if tt == t),
                      key=lambda kv: (kv[1]["protected"] / kv[1]["total"], kv[0]))
        for f, c in rows:
            L.append(_row([t, f, c["total"], _pct(c["protected"], c["total"]),
                           c["partial"], c["missed"]]))

    L += ["", "## By context (Tabayyan)", "",
          "`labeled`: the value follows a word that says what it is. `bare`: it does not.", "",
          _row(["Type", "Context", "Values", "Protected %"]), "|---|---|---:|---:|"]
    for t in ORDER:
        for (tt, ctx), c in sorted(tab["by_context"].items()):
            if tt == t:
                L.append(_row([t, ctx, c["total"], _pct(c["protected"], c["total"])]))

    L += ["", "## Arabic names: inside and outside the lexicon", "",
          "The corpus draws Arabic names from two sources: common names, and a held-out",
          "list of less common names that is deliberately kept out of the library's name",
          "lexicon. `mixed` has one part from each. Real text sits somewhere between the",
          "first row and the last, depending on how common the names in it are.", "",
          _row(["Names drawn from", "Values", "Protected %", "Partial", "Missed"]),
          "|---|---:|---:|---:|---:|"]
    for pool in ("common", "mixed", "rare"):
        c = tab["by_pool"][pool]
        label = {"common": "common names only", "mixed": "one common part, one held-out part",
                 "rare": "held-out names only"}[pool]
        L.append(_row([label, c["total"], _pct(c["protected"], c["total"]), c["partial"], c["missed"]]))

    L += ["", "## Latin-script names: inside and outside the lexicon", "",
          "The same split for names written in Latin letters. Common given names appear in",
          "several of their usual spellings (Mohammed, Mohammad, Muhammad), and family names",
          "in four styles (Al-Qahtani, Alqahtani, Al Qahtani, AlQahtani).", "",
          _row(["Names drawn from", "Values", "Protected %", "Partial", "Missed"]),
          "|---|---:|---:|---:|---:|"]
    for pool in ("common", "mixed", "rare"):
        c = tab["by_pool_en"][pool]
        label = {"common": "common names only", "mixed": "one common part, one held-out part",
                 "rare": "held-out names only"}[pool]
        L.append(_row([label, c["total"], _pct(c["protected"], c["total"]), c["partial"], c["missed"]]))

    L += ["", "## By genre (Tabayyan, all types)", "",
          _row(["Genre", "Values", "Protected %"]), "|---|---:|---:|"]
    for genre, c in sorted(tab["by_genre"].items()):
        L.append(_row([genre, c["total"], _pct(c["protected"], c["total"])]))

    L += ["", "## False positives", "",
          f"Tabayyan: {tab['false_positives']} across {n} documents. "
          f"Naive regex: {naive['false_positives']}.", "",
          _row(["What was flagged (non-personal value)", "Tabayyan", "Naive regex"]),
          "|---|---:|---:|"]
    for source in sorted(set(tab["fp_by_source"]) | set(naive["fp_by_source"]),
                         key=lambda s: -(tab["fp_by_source"][s] + naive["fp_by_source"][s])):
        L.append(_row([source, tab["fp_by_source"][source], naive["fp_by_source"][source]]))
    L += ["", _row(["Flagged as (Tabayyan)", "Count"]), "|---|---:|"]
    for label, count in tab["fp_by_label"].most_common():
        L.append(_row([label, count]))

    L += ["", "## Over-capture", "",
          f"Detections that hit a real value but run more than {OVERCAPTURE_AT} non-space characters",
          "past it. The value is protected, but ordinary words are redacted with it.", "",
          _row(["Flagged as", "Count", "Example (whole detected span)"]), "|---|---:|---|"]
    for label, count in tab["overcapture_by_label"].most_common():
        example = next((t for lab, t in tab["overcapture_examples"] if lab == label), "")
        L.append(_row([label, count, "`" + _one_line(example) + "`"]))
    if not tab["overcapture_by_label"]:
        L.append(_row(["(none)", 0, ""]))

    L += ["", "## Examples of what is missed", "",
          "Synthetic values, shown so the gaps are concrete.", "",
          _row(["Type", "Format", "Outcome", "Text"]), "|---|---|---|---|"]
    for t in ORDER:
        seen = set()
        for fmt, outcome, ctx in tab["miss_examples"].get(t, []):
            if (fmt, outcome) in seen:
                continue
            seen.add((fmt, outcome))
            L.append(_row([t, fmt, outcome, "`" + _one_line(ctx) + "`"]))
    L += ["", "## Examples of false positives", "",
          _row(["Flagged as", "Actually", "Text"]), "|---|---|---|"]
    seen = set()
    for label, source, ctx in tab["fp_examples"]:
        if (label, source) in seen:
            continue
        seen.add((label, source))
        L.append(_row([label, source, "`" + _one_line(ctx) + "`"]))

    L += [
        "",
        "## Method",
        "",
        "- **Corpus.** `benchmarks/realistic_corpus.py` fills document templates",
        "  (chat, email, clinical notes, bank notifications, HR letters, support",
        "  tickets, logs, JSON/CSV, invoices, and documents with no personal data)",
        "  with fabricated values. Each value is rendered in one of several written",
        "  formats. Every document also contains ordinary numbers (order numbers,",
        "  timestamps, amounts, serials).",
        f"- **Protected.** At least {int(PROTECTED_AT * 100)}% of a value's non-space characters lie",
        "  inside detected spans, regardless of the label. A value that is partly",
        "  covered is counted as *partial*, not as a success: the rest of it leaks.",
        "- **Correct label.** Protected, and one overlapping detection carries the",
        "  expected entity type.",
        "- **False positive.** A detection that overlaps no gold value. Attributed to",
        "  the non-personal value it landed on.",
        "- **Naive regex.** Five format-only patterns with ASCII digits and no",
        "  checksum, defined in `benchmarks/realistic.py`. A floor, not a competitor.",
        "",
        "## Limits",
        "",
        "- **Synthetic.** No real documents were used. Real text has typos, OCR noise,",
        "  dialect, abbreviations and layouts that templates do not reproduce.",
        "- **Same author.** The corpus and the detectors were written by the same",
        "  project. Formats were fixed before the first run and misses were left in,",
        "  but an independent corpus would be stronger evidence.",
        "- **It is a development set, not a held-out test.** Defects this corpus",
        "  exposed have been fixed and re-measured on the same corpus, so later",
        "  results are optimistic about text it does not resemble.",
        "- **Format mix is a judgement.** Use the per-format table, not the blended",
        "  percentage, to predict behaviour on your own data.",
        "- **Names are drawn from short lists.** The held-out list estimates behaviour",
        "  on names outside the lexicon, but both lists are small and were chosen by",
        "  the project. The share of real names the lexicon covers is not measured.",
        "- **A random order number can be a valid ID.** About one in ten random",
        "  10-digit numbers starting with 1 or 2 passes the National ID checksum.",
        "  Those appear here as false positives; in practice they cannot be told",
        "  apart from a real ID without context.",
        "- **No other tools are compared here.** Only a naive regex floor.",
        "",
    ]
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--n", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--write", action="store_true", help="write benchmarks/REALISTIC.md")
    args = ap.parse_args()

    corpus = build(seed=args.seed, n=args.n)
    results = {name: score(corpus, system) for name, system in SYSTEMS.items()}
    report = render(results, args.n, args.seed)
    if args.write:
        (Path(__file__).resolve().parent / "REALISTIC.md").write_text(report, encoding="utf-8")
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
