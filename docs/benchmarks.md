# Benchmarks

Three harnesses, each answering a different question. All use fabricated data.

## Realistic phrasing: how much is actually covered?

```bash
python benchmarks/realistic.py --write
```

Documents shaped like real LLM traffic (chat, email, clinical notes, bank
notifications, HR letters, tickets, logs, JSON/CSV), with identifiers written
the way people type them and ordinary numbers mixed in. Recall and false
positives are measured in the same text.

This is the number to look at first, and it is not flattering: on supported
types roughly 92% of values are fully protected, checksum-backed identifiers
and emails are at 100%, Arabic names are at 86% (about 97% inside the name
lexicon, about half outside it), and unlabelled record numbers and some phone
layouts are missed. Names in Latin script are at 94% (69% when neither part
is in the name lexicon). Dates of birth are at 82%: all of those with a birth
label beside them, none of those without. The report lists every format with its
own rate, the false positives and what caused them, and concrete examples of
misses.
See [REALISTIC.md](https://github.com/nasser-gh/tabayyan/blob/main/benchmarks/REALISTIC.md).

A reduced sample runs in the test suite as a regression gate
(`tests/test_realistic_benchmark.py`).

## Decoys: does a checksum remove false positives?

```bash
python benchmarks/run.py --write
```

Valid entities against hard negatives (wrong checksum, wrong prefix). The
result is the false-positive comparison against a naive format-only regex:
checksum validation removes the decoy class.
See [RESULTS.md](https://github.com/nasser-gh/tabayyan/blob/main/benchmarks/RESULTS.md).

## Noise: does formatting break detection?

```bash
python benchmarks/recall.py --write
```

One clean value in light noise (Arabic-Indic digits, labels, punctuation).
See [RECALL.md](https://github.com/nasser-gh/tabayyan/blob/main/benchmarks/RECALL.md).

## Reading the numbers

The decoy and noise benchmarks report near-perfect scores. That shows the
detectors meet their own design assumptions; it does not describe real
traffic. The realistic benchmark is closer, but it is still synthetic, and the
corpus was written by the same project as the detectors. None of these replace
an evaluation on your own data.
