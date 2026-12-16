"""Optional local NER detector (ADR 0008).

Most tests here need no inference library: the model is replaced by a
function that returns chosen spans, so the filtering, the merging with the
rule-based detector and the refusals are tested in the normal test run. The
tests at the bottom load a tiny, untrained model built on the spot; they are
skipped when the libraries are not installed.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys

import pytest

from tabayyan import DetectionEngine
from tabayyan.detectors import default_detectors
from tabayyan.entities import Confidence, EntityType
from tabayyan.integrations.ner import NerNameDetector, NerUnavailable

HAVE_LIBS = all(importlib.util.find_spec(m) for m in ("torch", "transformers", "safetensors"))


def tagger_for(*names: str):
    """A stand-in model: marks each given string wherever it occurs."""
    calls = []

    def tag(texts):
        calls.append(list(texts))
        out = []
        for text in texts:
            spans = []
            for name in names:
                at = text.find(name)
                while at != -1:
                    spans.append((at, at + len(name)))
                    at = text.find(name, at + 1)
            out.append(sorted(spans))
        return out

    tag.calls = calls
    return tag


def detector(*names: str, **kwargs) -> NerNameDetector:
    return NerNameDetector("unused", _tagger=tagger_for(*names), **kwargs)


def found(det: NerNameDetector, text: str) -> list[str]:
    return [m.value for m in det.detect(text)]


# --- what a model adds --------------------------------------------------------
def test_a_name_outside_the_lexicon_is_reported_as_model_produced():
    text = "كلمت هذال الغشام أمس"
    rules_only = [m for m in DetectionEngine().scan(text) if m.entity_type is EntityType.ARABIC_NAME]
    assert rules_only == []                      # the rules miss it

    (match,) = list(detector("هذال الغشام").detect(text))
    assert match.value == "هذال الغشام"
    assert match.entity_type is EntityType.ARABIC_NAME
    assert match.confidence is Confidence.LOW
    assert match.detector == "ner_name"
    assert "model" in match.notes


def test_it_works_through_the_engine_next_to_the_default_detectors():
    engine = DetectionEngine([*default_detectors(), detector("هذال الغشام")])
    matches = engine.scan("كلمت هذال الغشام على 0551234567")
    assert [(m.entity_type.value, m.value) for m in matches] == [
        ("arabic_name", "هذال الغشام"), ("saudi_mobile", "0551234567"),
    ]


def test_it_is_not_a_default_detector():
    assert "ner_name" not in {d.name for d in default_detectors()}
    assert "ner_name" not in {d.name for d in DetectionEngine().detectors}


# --- the model proposes, rules dispose ---------------------------------------
@pytest.mark.parametrize("text, marked", [
    ("Hi team, the customer called", "Hi"),
    ("الايميل dana_alotaibi@example.com مرفق", "dana_alotaibi@example.com"),
    ("Dear Ahmed, الملف مرفق", "Dear Ahmed"),
    ("الآيبان SA03 7875 3477 مرفق", "7875"),
])
def test_output_that_is_not_arabic_script_is_dropped(text, marked):
    assert found(detector(marked), text) == []


def test_a_trailing_word_that_is_not_a_name_is_trimmed():
    assert found(detector("هذال الغشام قال"), "أمس هذال الغشام قال إنه مشغول") == ["هذال الغشام"]


def test_a_span_is_grown_to_whole_words():
    # Models work on word pieces and can stop inside a word.
    assert found(detector("هذال الغش"), "كلمت هذال الغشام أمس") == ["هذال الغشام"]


def test_marks_on_neighbouring_words_are_one_name():
    # A model can mark the two words of a name separately, or skip the article.
    assert found(detector("هذال", "غشام"), "كلمت هذال الغشام أمس") == ["هذال الغشام"]
    # Words on different lines stay apart.
    assert found(detector("هذال", "الغشام"), "حضر هذال\nالغشام غائب") == ["هذال", "الغشام"]


def test_arabic_letters_inside_another_token_are_not_a_name():
    assert found(detector("هذال"), "المعرف user_هذال_77 مسجل") == []


def test_text_without_arabic_never_reaches_the_model():
    det = detector("Smith")
    assert found(det, "John Smith called about invoice 4411") == []
    assert det._tagger.calls == []


# --- no half-exposed names ----------------------------------------------------
def test_a_model_span_and_a_rule_span_that_overlap_become_one_match():
    # The rules stop at "فهد هذال"; the model marks "هذال الغشام".
    text = "اتصل فهد هذال الغشام أمس"
    rules = [m.value for m in DetectionEngine().scan(text) if m.entity_type is EntityType.ARABIC_NAME]
    assert rules == ["فهد هذال"]
    engine = DetectionEngine([*default_detectors(), detector("هذال الغشام")])
    names = [m for m in engine.scan(text) if m.entity_type is EntityType.ARABIC_NAME]
    assert [m.value for m in names] == ["فهد هذال الغشام"]
    assert names[0].detector == "ner_name" and "rules" in names[0].notes


def test_a_name_the_rules_already_cover_stays_a_rule_match():
    text = "اتصل خالد العتيبي أمس"
    engine = DetectionEngine([*default_detectors(), detector("خالد العتيبي")])
    (name,) = [m for m in engine.scan(text) if m.entity_type is EntityType.ARABIC_NAME]
    assert name.value == "خالد العتيبي" and name.detector != "ner_name"


# --- long text ----------------------------------------------------------------
def test_long_lines_are_cut_into_pieces_and_offsets_stay_right():
    filler = " ".join(["كلمة"] * 25)
    text = f"{filler} ثم حضر هذال الغشام بعدها {filler}"
    det = detector("هذال الغشام", max_words=10)
    (match,) = list(det.detect(text))
    assert text[match.start:match.end] == "هذال الغشام"
    pieces = det._tagger.calls[0]
    assert len(pieces) > 3 and all(len(p.split()) <= 10 for p in pieces)
    assert " ".join(pieces).split() == text.split()      # nothing dropped


def test_each_line_is_read_separately():
    det = detector("هذال الغشام")
    text = "السطر الأول\nحضر هذال الغشام\nINFO line with no Arabic"
    assert found(det, text) == ["هذال الغشام"]
    assert det._tagger.calls[0] == ["السطر الأول", "حضر هذال الغشام"]


# --- what is refused, before any library is touched --------------------------
def make_dir(tmp_path, *files):
    d = tmp_path / "model"
    d.mkdir()
    for name in files:
        (d / name).write_text("{}" if name.endswith(".json") else "x", encoding="utf-8")
    return d


def test_a_model_name_is_not_fetched():
    with pytest.raises(ValueError, match="local directory only"):
        NerNameDetector("some-org/some-arabic-ner")


def test_pickle_format_weights_are_refused(tmp_path):
    d = make_dir(tmp_path, "config.json", "pytorch_model.bin")
    with pytest.raises(ValueError, match="[Pp]ickle"):
        NerNameDetector(d)


def test_a_directory_without_weights_or_config_is_refused(tmp_path):
    with pytest.raises(ValueError, match="config.json"):
        NerNameDetector(make_dir(tmp_path))
    (tmp_path / "model" / "config.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="model.safetensors"):
        NerNameDetector(tmp_path / "model")


@pytest.mark.parametrize("kwargs", [{"batch_size": 0}, {"max_words": 0}, {"max_tokens": 2}])
def test_bad_sizes_are_refused(kwargs):
    with pytest.raises(ValueError):
        NerNameDetector("unused", _tagger=tagger_for(), **kwargs)


@pytest.mark.skipif(HAVE_LIBS, reason="the inference libraries are installed")
def test_without_the_extra_the_error_says_how_to_install_it(tmp_path):
    d = make_dir(tmp_path, "config.json", "model.safetensors")
    with pytest.raises(NerUnavailable, match=r"tabayyan\[ner\]"):
        NerNameDetector(d)


# --- the core stays free of the libraries ------------------------------------
def test_the_core_and_the_ner_module_import_no_inference_library():
    code = (
        "import sys, tabayyan\n"
        "tabayyan.scan('هوية 1010864542 للموظف خالد العتيبي')\n"
        "import tabayyan.integrations.ner\n"
        "heavy = {'torch', 'transformers', 'safetensors', 'tokenizers', 'numpy'}\n"
        "print(sorted(heavy & set(sys.modules)))\n"
    )
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]"


# --- with the libraries: a tiny untrained model, built here -------------------
needs_libs = pytest.mark.skipif(not HAVE_LIBS, reason="needs tabayyan[ner]")

WORDS = "[PAD] [UNK] [CLS] [SEP] [MASK] كلمت حضر هذال الغشام أمس الاجتماع قال".split()


def build_model(path, labels=("O", "B-PERS", "I-PERS"), person_bias=True):
    """Write a one-layer model that marks every token as a person."""
    import torch
    from transformers import BertConfig, BertForTokenClassification, BertTokenizerFast

    path.mkdir()
    (path / "vocab.txt").write_text("\n".join(WORDS) + "\n", encoding="utf-8")
    BertTokenizerFast(str(path / "vocab.txt"), do_lower_case=False).save_pretrained(str(path))
    config = BertConfig(
        vocab_size=len(WORDS), hidden_size=16, num_hidden_layers=1, num_attention_heads=2,
        intermediate_size=32, max_position_embeddings=64,
        id2label=dict(enumerate(labels)), label2id={label: i for i, label in enumerate(labels)},
    )
    model = BertForTokenClassification(config)
    with torch.no_grad():
        model.classifier.weight.zero_()
        model.classifier.bias.copy_(torch.tensor(
            [10.0 if (i == 1 and person_bias) else -10.0 for i in range(len(labels))]))
    model.save_pretrained(str(path), safe_serialization=True)
    return path


@needs_libs
def test_a_local_safetensors_model_loads_and_runs_with_the_network_cut(tmp_path, monkeypatch):
    import socket

    def no_network(*args, **kwargs):
        raise AssertionError("the NER detector tried to open a network connection")

    path = build_model(tmp_path / "tiny")
    assert (path / "model.safetensors").is_file()
    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    det = NerNameDetector(path)
    # Every token is marked; the filter keeps what can be a name.
    assert found(det, "name: هذال الغشام (VIP)") == ["هذال الغشام"]
    assert found(det, "Hi team") == []


@needs_libs
def test_a_model_without_a_person_label_is_refused(tmp_path):
    path = build_model(tmp_path / "tiny", labels=("O", "B-LOC", "I-LOC"))
    with pytest.raises(ValueError, match="no person label"):
        NerNameDetector(path)


@needs_libs
def test_pickle_weights_next_to_a_converted_copy_are_never_opened(tmp_path):
    path = build_model(tmp_path / "tiny")
    # Not a valid pickle: opening it would raise.
    (path / "pytorch_model.bin").write_bytes(b"not a pickle")
    assert found(NerNameDetector(path), "name: هذال الغشام") == ["هذال الغشام"]


@needs_libs
def test_the_model_config_cannot_ask_for_remote_code(tmp_path):
    path = build_model(tmp_path / "tiny")
    config = json.loads((path / "config.json").read_text(encoding="utf-8"))
    config["auto_map"] = {"AutoModelForTokenClassification": "evil.Model"}
    (path / "evil.py").write_text("raise SystemExit('remote code ran')\n", encoding="utf-8")
    (path / "config.json").write_text(json.dumps(config), encoding="utf-8")
    try:
        det = NerNameDetector(path)
    except (ValueError, OSError):
        return                                   # refused outright: also fine
    assert found(det, "name: هذال الغشام") == ["هذال الغشام"]
