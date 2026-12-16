"""Optional local NER for Arabic person names (extra: `tabayyan[ner]`).

Experimental; see ADR 0008. The rule-based name detectors read a lexicon,
labels and the structure of Arabic names. A name with none of these is missed.
This detector adds a statistical model that reads context.

What it guarantees:

- **Opt-in.** It is not in the default detectors. You construct it and pass
  it to the engine.
- **Local files only.** It takes a directory on disk. It does not download a
  model and does not accept a model name to fetch.
- **Safetensors weights only.** A directory with only pickle-format weights
  (``pytorch_model.bin``) is refused, because loading a pickle can run code.
- **No code from the model.** ``trust_remote_code`` is off.

What it does not guarantee: that the model is right. A model's misses cannot
be listed the way a rule's can, and Tabayyan does not vet the model you give
it. Matches are reported at LOW confidence and marked as model-produced.

    from tabayyan import DetectionEngine
    from tabayyan.detectors import default_detectors
    from tabayyan.integrations.ner import NerNameDetector

    engine = DetectionEngine([*default_detectors(), NerNameDetector("/models/arabic-ner")])
"""
from __future__ import annotations

import os
import re
from typing import Callable, Iterable, List, Sequence, Tuple

from ..detectors.base import Detector
from ..detectors.names import ArabicNameDetector, _cut_at_non_name, _trim_to_name
from ..entities import Category, Confidence, EntityType, Match

Span = Tuple[int, int]
Tagger = Callable[[Sequence[str]], List[List[Span]]]

_NOTES = "statistical model (NER), not a rule; LOW confidence. PERSON data under PDPL/NDMO."
_NOTES_BOTH = "name rules and statistical model (NER) together; LOW confidence. PERSON data under PDPL/NDMO."

_AR = "\u0621-\u064A"
_HAS_ARABIC = re.compile(f"[{_AR}]")
# Arabic-script words separated by single spaces: what may be a name.
_ARABIC_RUN = re.compile(f"[{_AR}]+(?:[ \\t\u00A0][{_AR}]+)*")
# Where running text may be cut into pieces for the model.
_PIECE = re.compile(r"[^\n\r.!?؟]+[.!?؟]*")
_WORD = re.compile(r"\S+")

_PERSON_LABELS = ("PERS", "PER", "PERSON")
_WEIGHTS = "model.safetensors"
_PICKLE_WEIGHTS = ("pytorch_model.bin", "tf_model.h5", "flax_model.msgpack")


class NerUnavailable(ImportError):
    """The inference libraries are not installed."""


def _check_model_dir(model_dir: "str | os.PathLike") -> str:
    """Return the directory as a string, or raise with the reason it is refused."""
    path = os.fspath(model_dir)
    if not os.path.isdir(path):
        raise ValueError(
            f"NER model directory not found: {path!r}. Tabayyan loads a model from a "
            "local directory only; it does not download one and does not accept a "
            "model name."
        )
    if not os.path.isfile(os.path.join(path, "config.json")):
        raise ValueError(f"{path!r} has no config.json; it is not a model directory.")
    if not os.path.isfile(os.path.join(path, _WEIGHTS)):
        found = [f for f in _PICKLE_WEIGHTS if os.path.isfile(os.path.join(path, f))]
        if "pytorch_model.bin" in found:
            raise ValueError(
                f"{path!r} has pickle-format weights (pytorch_model.bin) and no "
                f"{_WEIGHTS}. Pickle files can run code when loaded, so they are "
                "refused. Convert the weights to safetensors first; see docs/ner.md."
            )
        raise ValueError(f"{path!r} has no {_WEIGHTS}.")
    return path


def _person_label_ids(id2label: dict) -> "set[int]":
    ids = {
        int(i) for i, label in id2label.items()
        if str(label).upper().replace("_", "-").split("-")[-1] in _PERSON_LABELS
    }
    if not ids:
        raise ValueError(
            "The model has no person label (expected one ending in PER, PERS or "
            f"PERSON); its labels are {sorted(map(str, id2label.values()))}."
        )
    return ids


class _TransformersTagger:
    """Runs a token-classification model from a local directory, offline."""

    def __init__(self, model_dir: str, *, batch_size: int, max_tokens: int) -> None:
        try:
            import torch
            from transformers import AutoModelForTokenClassification, AutoTokenizer
        except ImportError as exc:
            raise NerUnavailable(
                "The NER detector needs the inference libraries. Install them with:  "
                "pip install 'tabayyan[ner]'"
            ) from exc
        # local_files_only: no network. use_safetensors: no pickle.
        # trust_remote_code=False: no code shipped with the model is run.
        options = {"local_files_only": True, "trust_remote_code": False}
        self._torch = torch
        self._tokenizer = AutoTokenizer.from_pretrained(model_dir, use_fast=True, **options)
        if not getattr(self._tokenizer, "is_fast", False):
            raise ValueError(
                "The model's tokenizer cannot report character offsets (it is not a "
                "'fast' tokenizer), which the detector needs."
            )
        self._model = AutoModelForTokenClassification.from_pretrained(
            model_dir, use_safetensors=True, **options
        )
        self._model.eval()
        self._person = _person_label_ids(self._model.config.id2label)
        self._batch_size = batch_size
        self._max_tokens = max_tokens

    def __call__(self, texts: Sequence[str]) -> List[List[Span]]:
        out: List[List[Span]] = []
        for i in range(0, len(texts), self._batch_size):
            batch = list(texts[i:i + self._batch_size])
            enc = self._tokenizer(
                batch, return_offsets_mapping=True, truncation=True,
                max_length=self._max_tokens, padding=True, return_tensors="pt",
            )
            offsets = enc.pop("offset_mapping").tolist()
            with self._torch.no_grad():
                predicted = self._model(**enc).logits.argmax(-1).tolist()
            for row, labels in zip(offsets, predicted):
                spans: List[List[int]] = []
                for (start, end), label in zip(row, labels):
                    if end <= start or label not in self._person:
                        continue
                    if spans and start - spans[-1][1] <= 1:
                        spans[-1][1] = end           # same name, next sub-word
                    else:
                        spans.append([start, end])
                out.append([(s, e) for s, e in spans])
        return out


def _pieces(text: str, max_words: int) -> "Iterable[Span]":
    """Cut text into sentence-sized pieces the model can read whole.

    A model reads a limited number of tokens. A long line is cut again every
    ``max_words`` words so that nothing is silently dropped off the end.
    """
    for piece in _PIECE.finditer(text):
        words = list(_WORD.finditer(text, piece.start(), piece.end()))
        for k in range(0, len(words), max_words):
            chunk = words[k:k + max_words]
            yield chunk[0].start(), chunk[-1].end()


def _whole_words(text: str, start: int, end: int) -> Span:
    """Grow a span to the edges of the words it touches."""
    while start > 0 and not text[start - 1].isspace():
        start -= 1
    while end < len(text) and not text[end].isspace():
        end += 1
    return start, end


def _name_spans(text: str, spans: "Iterable[Span]") -> "List[Span]":
    """What is kept of the model's output: Arabic-script words, trimmed.

    A model also marks email addresses, greetings ("Hi", "Dear") and the word
    after a name. Only runs of Arabic-script words are kept, and each is
    trimmed with the same rules as the name detector.
    """
    # Grow to whole words, then join marks on neighbouring words: a model can
    # mark "هذال" and the "غشام" of "الغشام" separately, and they are one name.
    grown: List[List[int]] = []
    for start, end in sorted(_whole_words(text, s, e) for s, e in spans):
        if grown and start <= grown[-1][1] + 1 and text[grown[-1][1]:start] in ("", " ", "\t", "\u00A0"):
            grown[-1][1] = max(grown[-1][1], end)
        else:
            grown.append([start, end])
    kept: List[Span] = []
    for start, end in grown:
        for run in _ARABIC_RUN.finditer(text, start, end):
            # A run must be whole words: "محمد" inside "x@محمد.sa" is not a name.
            before = text[run.start() - 1] if run.start() else " "
            after = text[run.end()] if run.end() < len(text) else " "
            if not (before.isspace() or before in "\"'«»()[]،,:؛-") or \
                    not (after.isspace() or after in "\"'«»()[]،,.:؛!?؟-"):
                continue
            trimmed = _trim_to_name(text, run.start(), run.end())
            if trimmed is None:
                continue
            a, b = trimmed
            b = _cut_at_non_name(text, a, b)
            if b - a >= 3:
                kept.append((a, b))
    return kept


def _union(spans: "Iterable[Span]") -> "List[Span]":
    merged: List[List[int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(s, e) for s, e in merged]


class NerNameDetector(Detector):
    """Arabic person names found by a local NER model. Experimental.

    ``model_dir`` is a directory holding a token-classification model in the
    standard ``transformers`` layout with ``model.safetensors`` weights and a
    person label (PER, PERS or PERSON).

    The model proposes; rules dispose. Output is cut down to Arabic-script
    words and trimmed. Where a model span overlaps a span from the rule-based
    name detector, one match covering both is reported, so that a name is not
    left half exposed when the two disagree about where it ends.
    """

    name = "ner_name"

    def __init__(
        self,
        model_dir: "str | os.PathLike",
        *,
        batch_size: int = 16,
        max_words: int = 80,
        max_tokens: int = 512,
        _tagger: "Tagger | None" = None,
    ) -> None:
        if batch_size < 1 or max_words < 1 or max_tokens < 8:
            raise ValueError("batch_size, max_words and max_tokens must be positive.")
        self._max_words = max_words
        self._rules = ArabicNameDetector()
        if _tagger is not None:                      # tests supply their own
            self._tagger = _tagger
        else:
            self._tagger = _TransformersTagger(
                _check_model_dir(model_dir), batch_size=batch_size, max_tokens=max_tokens
            )

    def detect(self, text: str) -> Iterable[Match]:
        if not _HAS_ARABIC.search(text):
            return
        pieces = [(s, e) for s, e in _pieces(text, self._max_words) if _HAS_ARABIC.search(text, s, e)]
        if not pieces:
            return
        tagged = self._tagger([text[s:e] for s, e in pieces])
        model_spans: List[Span] = []
        for (offset, _end), spans in zip(pieces, tagged):
            model_spans.extend((offset + s, offset + e) for s, e in spans)
        model_spans = _name_spans(text, model_spans)
        if not model_spans:
            return
        rule_spans = [(m.start, m.end) for m in self._rules.detect(text)]
        for start, end in _union(model_spans + rule_spans):
            from_model = any(s < end and start < e for s, e in model_spans)
            if not from_model:
                continue                              # the rule detector reports its own
            from_rules = any(s < end and start < e for s, e in rule_spans)
            yield Match(
                entity_type=EntityType.ARABIC_NAME, category=Category.PERSON,
                confidence=Confidence.LOW, start=start, end=end, value=text[start:end],
                detector=self.name, notes=_NOTES_BOTH if from_rules else _NOTES,
            )
