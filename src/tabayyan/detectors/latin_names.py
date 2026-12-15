"""Personal names written in Latin script.

Saudi business text is full of names in English letters: emails, HR records,
tickets, clinical notes. This detector finds them three ways, all reported at
LOW confidence:

* **Titles, greetings and labels.** "Mr. Khalid Alotaibi", "Dear Noura,",
  "Patient Name: John Smith". These work for any name in any language.
* **Structure.** "X bin Y", "Abdul Rahman", and a capitalised word followed
  by "Al-Something" after a known given name.
* **Name lexicon.** Common Saudi and Gulf given and family names in their
  usual Latin spellings (see ``latin_name_lexicon``).

Not ML NER. A name that is outside the lexicon and has no title, label or
structure beside it is missed, which includes most non-Arabic names in running
text.
"""
from __future__ import annotations

import re
from typing import Iterable

from ..entities import Category, Confidence, EntityType, Match
from .base import Detector
from .latin_name_lexicon import (
    ABD,
    ARTICLE,
    BRAND_FAMILIES,
    FAMILY_AMBIGUOUS,
    FAMILY_STRONG,
    GIVEN_AMBIGUOUS,
    GIVEN_STRONG,
    KEY_COLLISIONS,
    KUNYA,
    LINEAGE,
    NOT_A_FAMILY_AFTER_AL,
    NOT_A_NAME,
    NOT_A_PERSON_NEAR,
    key,
)

_NOTES = "heuristic, context-gated; not ML NER. PERSON data under PDPL/NDMO."
_LEXICON_NOTES = "name lexicon match; not ML NER. PERSON data under PDPL/NDMO."

_WORD = re.compile(r"[A-Za-z]+(?:[-'’](?![sS]\b)[A-Za-z]+)*")
_JOIN = re.compile(r"[ \t ]")              # what may separate two parts of a name
_SENTENCE_START = re.compile(r"(?:^|[.!?:;\n\r\"“(\[|,]\s*|\t)$")
_MAX_GIVEN_BEFORE = 2
_KNOWN = GIVEN_STRONG | GIVEN_AMBIGUOUS | FAMILY_STRONG | FAMILY_AMBIGUOUS
_cache: "dict[str, str]" = {}


def _shape(raw: str) -> str:
    """C capitalised, U all capitals, L lower case."""
    if raw.isupper():
        return "U" if len(raw) > 1 else "C"
    return "C" if raw[0].isupper() else "L"


def _family_stem(k: str, raw: str) -> "str | None":
    """Classify the part after "Al": F, f, B (brand), x (unknown), or None."""
    if k in NOT_A_FAMILY_AFTER_AL:
        return None
    if k in FAMILY_STRONG:
        return "B" if k in BRAND_FAMILIES else "F"
    if k in FAMILY_AMBIGUOUS or k in GIVEN_STRONG or k in GIVEN_AMBIGUOUS:
        # "Al-Saleh", "Al Fahad": the article turns a given name into a family name.
        return "F" if k in GIVEN_STRONG else "f"
    return "x"


def _classify(raw: str) -> str:
    """One letter for what a token is.

    G/g given name (clear / ambiguous), F/f family name, B brand family,
    x "Al-Unknown" (a family name only beside a given name), l lineage word,
    a article, k kunya opener, d "Abdul", - nothing.
    """
    hit = _cache.get(raw)
    if hit is not None:
        return hit
    low = raw.lower()
    kind = "-"
    if low in LINEAGE:
        kind = "l"
    elif low in ARTICLE:
        kind = "a"
    elif low in KUNYA:
        kind = "k"
    elif low in ABD:
        kind = "d"
    elif low not in NOT_A_NAME and low not in KEY_COLLISIONS and len(low) >= 3:
        k = key(raw)
        if k in GIVEN_STRONG:
            kind = "G"
        elif k in GIVEN_AMBIGUOUS:
            kind = "g"
        elif k in FAMILY_STRONG:
            kind = "B" if k in BRAND_FAMILIES else "F"
        elif k in FAMILY_AMBIGUOUS:
            kind = "f"
        elif len(k) > 4 and k[:2] in ("al", "el"):
            # Al-Qahtani, Alqahtani, AlQahtani. The hyphen or the inner
            # capital is what allows an unknown stem: "Already" has neither.
            stem = _family_stem(k[2:], raw)
            marked = raw[2:3] in "-'’" or (raw[:2] in ("Al", "El") and raw[2:3].isupper())
            if stem == "x":
                kind = "x" if marked and len(k) >= 6 else "-"
            elif stem is not None:
                kind = stem
    if len(_cache) < 50_000:
        _cache[raw] = kind
    return kind


def _adjacent(text: str, left_end: int, right_start: int) -> bool:
    return right_start - left_end == 1 and bool(_JOIN.fullmatch(text, left_end, right_start))


def _parts(text: str) -> list:
    """Tokens, with "Al Qahtani", "Abdul Rahman" and "Abu Fahad" joined.

    Each part is (start, end, kind, shape_word, raw). Kinds are those of
    ``_classify`` plus "!" for "Al" + a place or organisation. ``shape_word``
    is the word whose capitalisation counts for the part.

    Most text has no name word in it at all, so the words are classified
    first and nothing more is built unless one of them is.
    """
    spans = [m.span() for m in _WORD.finditer(text)]
    raws = [text[s:e] for s, e in spans]
    get = _cache.get
    kinds = [get(raw) or _classify(raw) for raw in raws]
    if kinds.count("-") == len(kinds):
        return []
    parts = [(s, e, k, raw, raw) for (s, e), k, raw in zip(spans, kinds, raws)]
    openers = [i for i, k in enumerate(kinds) if k in "adk"]
    if not openers:
        return parts

    # Join each article, "Abdul" or kunya opener with the word after it.
    n = len(raws)
    merged: dict = {}          # index of the opener -> the joined part
    skip = set()               # index of the word that was joined to it
    for i in openers:
        if i in skip:
            continue
        s, e = spans[i]
        raw = raws[i]
        if i + 1 < n and _adjacent(text, e, spans[i + 1][0]):
            nraw, nkind = raws[i + 1], kinds[i + 1]
            usable = nkind not in "ladk" and nraw.lower() not in NOT_A_NAME and len(nraw) >= 3
            same_case = nraw[0].isupper() or raw.islower()
            if usable and same_case:
                if kinds[i] == "a":
                    stem = _family_stem(key(nraw), nraw)
                    kind = "!" if stem is None else stem
                else:
                    kind = "G"
                ne = spans[i + 1][1]
                merged[i] = (s, ne, kind, nraw, text[s:ne])
                skip.add(i + 1)
                continue
        merged[i] = (s, e, "-", raw, raw)
    return [merged.get(i, part) for i, part in enumerate(parts) if i not in skip]


def _plain_capital(raw: str) -> bool:
    """A capitalised ordinary-looking word that could be a name we do not know."""
    return (len(raw) >= 3 and raw[0].isupper() and raw[1:].islower()
            and raw.lower() not in NOT_A_NAME and raw.lower() not in NOT_A_PERSON_NEAR)


_NOT_A_NAME_ENDING = ("ed", "ing", "ly", "tion", "ment", "ness")


def _could_be_given(text: str, start: int, raw: str) -> bool:
    """Whether an unknown capitalised word before a family name is a given name.

    In the middle of a sentence English capitalises almost nothing but names.
    At the start of one every word is capitalised, so there the word must not
    look like a verb or an adverb either.
    """
    if not _plain_capital(raw):
        return False
    if _SENTENCE_START.search(text, max(0, start - 3), start):
        return not raw.lower().endswith(_NOT_A_NAME_ENDING)
    return True


def _near_org(text: str, parts: list, first: int, last: int) -> bool:
    """Whether an organisation, place or royal-title word touches the run."""
    if first > 0:
        ps, pe, _, _, praw = parts[first - 1]
        if _adjacent(text, pe, parts[first][0]) and praw.lower() in NOT_A_PERSON_NEAR:
            return True
    if last + 1 < len(parts):
        ns, _, _, _, nraw = parts[last + 1]
        gap = text[parts[last][1]:ns]
        if gap in (" ", " & ", " and ", "'s ", "’s ") and nraw.lower() in NOT_A_PERSON_NEAR:
            return True
    return False


def _lexicon_spans(text: str) -> "list[tuple[int, int]]":
    parts = _parts(text)
    spans = []
    n = len(parts)
    i = 0
    while i < n:
        if parts[i][2] in "-!l":
            i += 1
            continue
        j = i
        while (j + 1 < n and parts[j + 1][2] not in "-!"
               and _adjacent(text, parts[j][1], parts[j + 1][0])):
            j += 1
        while j > i and parts[j][2] == "l":       # no dangling "bin"
            j -= 1
        span = _accept(text, parts, i, j)
        if span:
            spans.append(span)
        i = j + 1
    return spans


def _accept(text: str, parts: list, first: int, last: int) -> "tuple[int, int] | None":
    kinds = "".join(p[2] for p in parts[first:last + 1])
    names = [k for k in kinds if k != "l"]
    shapes = {_shape(p[3]) for p in parts[first:last + 1] if p[2] != "l"}
    has_given = any(k in "Gg" for k in names)
    strong = any(k in "GF" for k in names)

    if "x" in names and not has_given:
        return None                      # "Al-Unknown" alone: as likely a place
    if "B" in names and not has_given:
        return None                      # a brand family on its own: a company
    if shapes == {"L"}:
        # all lower case ("khalid alotaibi"): only a clear given name and a
        # clear family name together.
        if not ("G" in names and any(k in "FB" for k in names)):
            return None
    elif "L" in shapes:
        return None                      # mixed case inside a name: not a name
    if not strong and len(names) < 3:
        lineage = "l" in kinds and len(names) >= 2
        if not lineage and not (has_given and any(k in "Bx" for k in names)):
            return None
    if _near_org(text, parts, first, last):
        return None

    start, end = parts[first][0], parts[last][1]
    capitalised = shapes == {"C"}

    # A clear given name followed by one unknown capitalised word: the family
    # name is outside the lexicon ("Khalid Barakat").
    if capitalised and kinds[-1] == "G" and last + 1 < len(parts):
        ns, ne, nk, _, nraw = parts[last + 1]
        if nk == "-" and _adjacent(text, end, ns) and _plain_capital(nraw):
            if _near_org(text, parts, first, last + 1):
                return None
            end = ne

    # A clear family name with unknown capitalised words before it: the given
    # names are outside the lexicon ("Hathal Al-Qahtani").
    if (capitalised or shapes == {"U"}) and kinds[0] == "F":
        k = first
        while k > 0 and first - k < _MAX_GIVEN_BEFORE:
            ps, pe, pk, pshape_word, praw = parts[k - 1]
            if pk != "-" or not _adjacent(text, pe, parts[k][0]):
                break
            if capitalised and not _could_be_given(text, ps, praw):
                break
            if not capitalised and not (_shape(pshape_word) == "U" and len(praw) >= 3 and praw.isalpha()
                                        and praw.lower() not in NOT_A_NAME
                                        and praw.lower() not in NOT_A_PERSON_NEAR):
                break
            k -= 1
        if k < first and not _near_org(text, parts, k, last):
            start = parts[k][0]
    if shapes == {"U"} and len(names) < 2 and start == parts[first][0]:
        return None                      # one word in capitals: often an acronym
    return start, end


# --- titles, greetings and labels ------------------------------------------
# A word that can be part of a name: Khalid, KHALID, Al-Qahtani, AlQahtani,
# McDonald, O'Brien. Not CamelCase identifiers such as MainThread.
_NAME_WORD = (r"(?:(?:Al|El|Mc|Mac|De|Di|La|Le|O['’])?[A-Z][a-z]+(?:[-'’][A-Za-z][a-z]+)*"
              r"|[A-Z]{2,}(?:-[A-Z]{2,})*|bin|bint|ibn|al|el)(?![A-Za-z_0-9])")
_NAME_RUN = rf"{_NAME_WORD}(?:[ \t ]{_NAME_WORD}){{0,4}}"
_TITLE = re.compile(
    rf"\b(?:(?:Mr|Mrs|Ms|Miss|Dr|Eng|Engr|Prof|Capt|Sheikh|Shaikh|Sheikha)\b\.?|(?:MR|MRS|MS|DR|ENG)\.)"
    rf"[ \t]+({_NAME_RUN})")
_GREETING = re.compile(rf"\b(?:Dear|Hi|Hello|Hey|DEAR)[ \t]+({_NAME_RUN})(?=[ \t]*[,:!\n\r]|[ \t]*$)", re.M)
_PERSON_FIELD = (r"(?:full|first|last|middle|family|given|patient|employee|customer|client|"
                 r"beneficiary|account|cardholder|card[ _]?holder|applicant|father|mother|guardian|"
                 r"sender|recipient|receiver|payee|payer|owner|tenant|contact|student|staff|member|"
                 r"passenger|guest|insured|holder)")
# Labels are found from the colon backwards: looking for the colon first is
# several times faster than trying every label at every position.
_AFTER_COLON = re.compile(rf":[ \t]*[\"']?({_NAME_RUN})")
_NAME_LABEL = re.compile(
    rf"(?i)(?<![A-Za-z])(?:{_PERSON_FIELD}(?:'s)?[ _]?name|name|account[ _]holder|cardholder|"
    rf"beneficiary|attn|attention)[\"']?[ \t]*$")
_ROLE_LABEL = re.compile(
    r"(?i)(?<![A-Za-z])(?:patient|pt|employee|emp|customer|client|applicant|caller|passenger|guest|"
    r"tenant|insured|owner|contact|user)[\"']?[ \t]*$")
_ROLE = re.compile(
    rf"(?<![A-Za-z])(?:[Pp]atient|Pt|[Ee]mployee|[Cc]ustomer|[Cc]lient|[Cc]aller|[Aa]pplicant|"
    rf"[Pp]assenger|[Gg]uest|[Bb]eneficiary)[ \t]+({_NAME_RUN})")
# "File name:", "Company name:" and the like are not people.
_NOT_PERSON_NAME_FIELD = re.compile(
    r"(?i)(?:file|company|bank|product|project|host|domain|user|display|branch|brand|group|class|"
    r"table|column|field|function|variable|device|server|service|event|city|country|street|"
    r"building|district|school|hospital|drug|medication|item|package|model|plan|role|job|"
    r"business|trade|store|shop|site|team|department|vendor|supplier|organi[sz]ation|"
    r"institution|test|rule|policy|preset|key)[ _]?$")


def _clean_run(text: str, start: int, end: int, *, min_words: int,
               allow_unknown_single: bool) -> "tuple[int, int] | None":
    """Cut a captured run at the first word that cannot be part of a name."""
    words = list(_WORD.finditer(text, start, end))
    kept = []
    for w in words:
        raw = w.group(0)
        low = raw.lower()
        if low in NOT_A_NAME or low in NOT_A_PERSON_NEAR:
            break
        if raw[0].islower() and low not in LINEAGE and low not in ARTICLE:
            break
        kept.append(w)
    while kept and kept[-1].group(0).lower() in LINEAGE | ARTICLE:
        kept.pop()
    if not kept:
        return None
    # The word right after the run decides too: "Dr. Sulaiman Al Habib Hospital".
    after = _WORD.match(text, kept[-1].end() + 1) if text[kept[-1].end():kept[-1].end() + 1] == " " else None
    if after and after.group(0).lower() in NOT_A_PERSON_NEAR:
        return None
    real = [w for w in kept if w.group(0).lower() not in LINEAGE | ARTICLE]
    if len(real) == 1 and real[0].group(0).isupper() and _classify(real[0].group(0)) not in "GgFf":
        return None                      # one unknown word in capitals: a code or constant
    if len(real) < min_words:
        known = len(real) == 1 and _classify(real[0].group(0)) in "GgFf"
        if not (known or (allow_unknown_single and len(real) == 1)):
            return None
    if len(real) == 1 and len(real[0].group(0)) < 3:
        return None
    return kept[0].start(), kept[-1].end()


_LINEAGE_RUN = re.compile(
    r"\b([A-Z][a-z]+(?:[ \t][A-Z][a-z]+)?[ \t](?:bin|bint|ibn|Bin|Bint|Ibn)[ \t]"
    rf"{_NAME_RUN})")


class LatinNameDetector(Detector):
    name = "latin_name"

    def detect(self, text: str) -> Iterable[Match]:
        if not _WORD.search(text):
            return
        found: list[tuple[int, int, str]] = []

        def add(span, notes):
            if span is not None:
                found.append((span[0], span[1], notes))

        for m in _TITLE.finditer(text):
            add(_clean_run(text, m.start(1), m.end(1), min_words=1, allow_unknown_single=True), _NOTES)
        for m in _GREETING.finditer(text):
            add(_clean_run(text, m.start(1), m.end(1), min_words=1, allow_unknown_single=True), _NOTES)
        for m in _AFTER_COLON.finditer(text):
            before = text[max(0, m.start() - 40):m.start()]
            label = _NAME_LABEL.search(before)
            if label:
                if _NOT_PERSON_NAME_FIELD.search(before, 0, label.start()):
                    continue
                add(_clean_run(text, m.start(1), m.end(1), min_words=1, allow_unknown_single=True), _NOTES)
            elif _ROLE_LABEL.search(before):
                add(_clean_run(text, m.start(1), m.end(1), min_words=2, allow_unknown_single=False), _NOTES)
        for m in _ROLE.finditer(text):
            add(_clean_run(text, m.start(1), m.end(1), min_words=2, allow_unknown_single=False), _NOTES)
        for m in _LINEAGE_RUN.finditer(text):
            add(_clean_run(text, m.start(1), m.end(1), min_words=2, allow_unknown_single=False), _NOTES)
        for span in _lexicon_spans(text):
            add(span, _LEXICON_NOTES)

        # Several rules can find the same name; of overlapping readings keep
        # the longest.
        kept: list[tuple[int, int, str]] = []
        for span in sorted(found):
            if kept and span[0] < kept[-1][1]:
                if span[1] - span[0] > kept[-1][1] - kept[-1][0]:
                    kept[-1] = span
            else:
                kept.append(span)
        for s, e, notes in kept:
            yield Match(
                entity_type=EntityType.LATIN_NAME, category=Category.PERSON,
                confidence=Confidence.LOW, start=s, end=e, value=text[s:e],
                detector=self.name, notes=notes,
            )
