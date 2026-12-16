# ADR 0008 — Optional local NER for person names

**Status:** Accepted (experimental API). Implemented in
`tabayyan.integrations.ner`; usage in [docs/ner.md](../ner.md).

## Context

Person names are Tabayyan's weakest type. Every other supported type is found
by a format, a checksum or a label. A name has none of these, so the detectors
rely on a lexicon, on titles and labels, and on the structure of Arabic names
("بن", "عبد", "أبو").

Two measurements show where that approach stops:

- On the project's own realistic benchmark, Arabic names are covered at
  84.9%, but names whose parts are all outside the lexicon are covered at
  48.9%.
- On independent, human-annotated Arabic newswire (the held-out part of
  CLEANANERCorp, 897 person names), 0.18.0 fully covers 20.8% of names. Going
  from 0.17.1 to 0.18.0 more than doubled the lexicon and moved that figure by
  five points.

A lexicon cannot list every name, and it cannot cover foreign names written in
Arabic letters at all. The remaining lever is a statistical model that reads
context: named-entity recognition (NER).

NER conflicts with three things Tabayyan promises: a core with no
dependencies, no network calls, and behaviour that can be explained rule by
rule. This record decides how to offer it without breaking them.

### What was measured

Four Arabic NER models were run locally, offline, on CPU, on the same two
tests. Two of them carry no stated licence and are left out of this record;
they also scored lower. The two with a licence:

| Arabic names | Tabayyan 0.18.0 | with model A | with model B |
|---|---|---|---|
| Benchmark, all names | 84.9% | 95.0% | 95.0% |
| Benchmark, names outside the lexicon | 48.9% | 85.1% | 83.7% |
| Benchmark, false alarms per 1,000 documents (names) | 0 | 5.5 | 10.5 |
| Newswire, model alone: names covered | 20.8% | not given (*) | 80.3% |
| Newswire, model alone: detections on a person | 91.8% | not given (*) | 93.3% |

Model A is `CAMeL-Lab/bert-base-arabic-camelbert-msa-ner` (Apache-2.0).
Model B is `SinaLab/ArabicWojood-FlatNER` (MIT).

(*) Model A was fine-tuned on ANERcorp, the corpus this newswire test is
drawn from. Its score there is not an independent result, so it is left out
of this record. Model B was trained on a different corpus.

How to read the table:

- The benchmark rows use a simple filter of the kind an integration would
  apply (Arabic-script words only, trimmed, and not on top of something
  already reported as another type). Without it the models raise 164 and 91
  false alarms per 1,000 documents, mostly on email addresses and on English
  words such as "Hi" and "Dear".
- The benchmark was written by this project. The filter is a first attempt.
  Each figure is one run.
- Model B was run without the text pre-processing its base model recommends,
  and its repository ships a tokenizer that does not match its weights; the
  matching vocabulary was taken from the base model. Its figures may
  understate it.

### What it costs

- **Speed.** 13 to 19 documents per second on two CPU cores with no GPU. The
  rule-based core processes the same 4,000 documents in a few seconds.
- **Size.** 420 to 520 MB of weights per model, plus PyTorch and
  `transformers`.
- **Explainability.** A rule can be read. A model's decision cannot.

## Decision

Offer NER as an **optional, explicit, local** detector. Nothing changes for
anyone who does not ask for it.

1. **An extra, not a dependency.** `pip install tabayyan[ner]` adds the
   inference libraries. The core keeps depending on the standard library
   only, and imports none of them. A test enforces that `import tabayyan`
   and a default scan work with the extra absent.
2. **Never on by default.** The detector is not in `DEFAULT_DETECTORS`. The
   user constructs it and passes it to the engine. Default behaviour, the
   benchmarks and the published figures stay those of the rule-based core.
3. **Local files only.** The detector takes a path to a model directory on
   disk. Tabayyan does not download a model, does not accept a model name to
   fetch, and runs the libraries in offline mode. Getting the model onto the
   machine is the operator's step, outside Tabayyan. This keeps the
   no-network promise true with the extra installed.
4. **No model is bundled or redistributed.** Tabayyan ships no weights. The
   documentation names the models it was tested with and their licences;
   choosing one, and checking its licence and origin, is the operator's
   decision.
5. **Safetensors weights only.** The detector loads `model.safetensors` and
   refuses pickle-format weight files, because loading a pickle can run code.
   The documentation shows how to convert a pickle-format file once, in the
   restricted loading mode, in an isolated environment.
6. **A model proposes; rules dispose.** Model output is filtered before it
   becomes a match: Arabic-script words only, trimmed with the same rules as
   the name detector, and dropped where it overlaps a match of another type.
   Matches are reported as the existing Arabic name type, at LOW confidence,
   with a detector name and a note that say a model produced them, so the
   audit shows which names came from rules and which from a model.
7. **Model-agnostic.** Any token-classification model in the standard
   `transformers` layout with person labels works. Tabayyan is not tied to
   one model or one publisher.
8. **Experimental.** The API stays out of the top-level namespace and may
   change in a minor release, as ADR 0004 allows for experimental features.

## Consequences

- Users who need higher recall on names (batch redaction, document review)
  can get it, at a stated cost in speed, size and false alarms.
- The default product is unchanged: no dependencies, no network, the same
  measured figures.
- The threat model gains an entry. A model directory is third-party content
  the operator chose to trust, like a plugin or a config file. Tabayyan
  narrows the risk (safetensors only, offline, no code from the model
  repository) and does not remove it. A model can also be wrong in ways that
  are hard to predict, including on names from groups under-represented in
  its training data.
- The "detection aid, not a compliance guarantee" statement applies with more
  force. A model's misses cannot be enumerated the way a rule's can.
- Published figures must keep the two modes apart. Core figures are quoted
  without the model. Any figure with a model names the model, and a model is
  not scored on text it was trained on.
- Maintenance: the extra adds a test job that needs the libraries, and
  breakage in upstream libraries becomes possible in that job only.

## Alternatives considered

- **Keep growing the lexicon.** Cheap and explainable, and it will continue.
  The measurements show its ceiling.
- **Bundle a model in the package.** Rejected: hundreds of megabytes, a
  licence and an origin chosen on every user's behalf, and weights the
  project cannot audit.
- **Download a model by name on first use.** Rejected: it is a network call
  from Tabayyan and breaks the local-first promise.
- **A separate distribution.** Rejected by ADR 0002: one package, with
  extras.
- **A lighter runtime (ONNX).** Smaller install and faster on CPU. Not
  rejected; it needs converted model files and can follow once the interface
  has settled.
- **A zero-shot model (GLiNER family).** Not measured. Left open.

## Implementation notes

- The detector supports the standard `transformers` token-classification
  layout. Model B needs its own model class and a vocabulary taken from its
  base model, so it was measured for this record but is not loadable by the
  detector as published.
- Where a model span and a rule span overlap, one match covering both is
  reported. The engine keeps one of two overlapping matches, so without this
  a disagreement about where a name ends would leave part of it exposed.
- Measured with the implemented detector and model A on the benchmark:
  Arabic names 84.9% to 96.1%, names outside the lexicon 48.9% to 88.4%,
  7.2 false alarms on names per 1,000 documents, about 18 documents per
  second. Every match of every other type was identical with and without
  the model.

## Open questions

- Which tested model the documentation lists first. On this evidence model A
  is the simpler choice: standard layout, fewer false alarms, a tie on the
  neutral benchmark.
- Whether to measure on independent Saudi business text. None is public;
  until some exists, the benchmark figure with a model remains a
  development-set figure.
