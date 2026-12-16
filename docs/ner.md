# Optional local NER for names

**Experimental.** Design and reasons are in
[ADR 0008](adr/0008-optional-local-ner.md). The interface may change in a
minor release.

Tabayyan finds names by rules: a lexicon, titles and labels, and the structure
of Arabic names. A name with none of these is missed. "كلمت هذال الغشام أمس"
has no title, no label, no "بن", and neither word is in the lexicon.

`NerNameDetector` adds a statistical model that reads the context. It is
**off unless you add it**, it reads a model **from a local directory only**,
and the rule-based core does not change when you do not use it.

## When to use it

Use it when missing a name costs more than time does: batch redaction,
document review, preparing a dataset.

Do not put it in a hot path. On two CPU cores with no GPU it processed about
18 documents per second on the benchmark, against several thousand per second
for the core alone.

## Install

```bash
pip install "tabayyan[ner]"
```

This adds PyTorch, `transformers` and `safetensors`. The core still depends
on the standard library only and imports none of them.

## Get a model onto the machine

Tabayyan ships no model and downloads none. You choose a model, check its
licence and where it comes from, and place it in a directory. Any
token-classification model in the standard `transformers` layout works if it
has:

- `config.json` with a person label ending in `PER`, `PERS` or `PERSON`;
- a tokenizer that reports character offsets (`tokenizer.json`, or a
  `vocab.txt` for BERT-style models);
- weights as **`model.safetensors`**.

Tested with:

| Model | Licence | Notes |
|---|---|---|
| `CAMeL-Lab/bert-base-arabic-camelbert-msa-ner` | Apache-2.0 | Standard layout. Ships pickle-format weights; convert once (below). |
| `SinaLab/ArabicWojood-FlatNER` | MIT | Needs its own model class and the vocabulary of its base model; not loadable as is. Measured for ADR 0008, not supported by this detector. |

Naming a model here is a record of what was tested. It is not an endorsement,
and Tabayyan does not vet models.

### Why pickle weights are refused

Many models are published as `pytorch_model.bin`. That is a pickle file, and
loading a pickle can run code. `NerNameDetector` opens `model.safetensors`
only, which holds numbers and nothing else, and refuses a directory that has
no such file.

To convert a pickle-format file once, do it in an isolated environment with
no network, in PyTorch's restricted loading mode:

```python
import torch
from safetensors.torch import save_file

state = torch.load("pytorch_model.bin", map_location="cpu", weights_only=True)
save_file({k: v.contiguous() for k, v in state.items()}, "model.safetensors")
```

`weights_only=True` accepts tensors and plain values and rejects anything
else. Keep `config.json` and the tokenizer files next to the new file, and
delete the `.bin`.

## Use

```python
from tabayyan import DetectionEngine
from tabayyan.detectors import default_detectors
from tabayyan.integrations.ner import NerNameDetector

ner = NerNameDetector("/models/arabic-ner")        # loads once; reuse it
engine = DetectionEngine([*default_detectors(), ner])

for match in engine.scan("كلمت هذال الغشام على 0551234567"):
    print(match.entity_type.value, match.value, match.detector)
# arabic_name هذال الغشام ner_name
# saudi_mobile 0551234567 saudi_mobile
```

Loading takes several seconds. Build the detector once and keep it.

## What you get back

- The same entity type as the rule-based detector, `arabic_name`, always at
  **LOW** confidence.
- `detector` is `ner_name` and the note says a model produced the match, so
  an audit can tell a name found by a rule from one found by a model.
- Arabic-script names only. Names in Latin letters are left to the rule-based
  Latin name detector.

### The model proposes, rules dispose

A model also marks email addresses, greetings ("Hi", "Dear") and the word
after a name. Before anything is reported:

1. Only runs of Arabic-script whole words are kept.
2. Each is trimmed with the same rules as the name detector.
3. Where a model span overlaps a rule span, one match covering both is
   reported. Without this, a disagreement about where a name ends would leave
   part of it exposed.

Other types are untouched. On the benchmark, every non-name match was
identical with and without the model.

## What was measured

On the project's realistic benchmark (4,000 synthetic documents), Arabic
names, with `CAMeL-Lab/bert-base-arabic-camelbert-msa-ner`:

| | Core | Core + model |
|---|---|---|
| Names fully covered | 84.9% | 96.1% |
| Names with every part outside the lexicon | 48.9% | 88.4% |
| False alarms on names, per 1,000 documents | 0 | 7.2 |
| Documents per second (2 CPU cores) | about 7,750 | about 18 |

Read this with care:

- The benchmark was written by this project, and it is one run with one
  model. It is a development-set figure, not the rate on your data.
- No figure is given for this model on the independent newswire test used
  elsewhere in these docs: the model was trained on the corpus that test is
  drawn from, so the score would not be independent.
- A different model will give different numbers. Measure on your own text.

## Limits

- **A model can be wrong in ways no one can list.** A rule's misses can be
  described; a model's cannot. It may do worse on names from groups that are
  rare in its training data.
- **Detection aid, not a compliance guarantee.** This applies with more force
  here than to the rule-based detectors.
- **The model directory is content you chose to trust.** Tabayyan narrows the
  risk (safetensors only, no network, no code from the model repository) and
  does not remove it. See the [threat model](threat-model.md).
- **Not deterministic across environments.** Different library versions or
  hardware can change a borderline decision. The golden corpus and the
  determinism guarantee cover the core only.
