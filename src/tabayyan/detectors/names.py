"""Arabic personal-name detection (heuristic, context-gated).

NOT machine-learning NER. A precision-oriented heuristic: a name fires only
with supporting evidence —
  (a) a name-introducing trigger ("اسم المريض", "السيد", "د.") followed by
      Arabic tokens, or
  (b) strong name particles in the run ("عبدالله", "عبد العزيز", "بن",
      "بنت", "آل", "أبو"), or
  (c) the name lexicon (see name_lexicon.py): a run of known given and
      family names that contains at least one unambiguous name, or three
      name tokens in a row. A name that is also an ordinary word ("صالح",
      "الشهري") is never evidence on its own, and a match directly after an
      organisation, place or royal-title word is skipped.

The lexicon covers common names only. A name outside it is found by (a) or
(b), or not at all.

Captured spans are trimmed of leading/trailing common words to fix name
boundaries. Confidence is LOW by design: recall is intentionally traded for
precision. Tagged PERSON — sensitive under PDPL/NDMO in a health context.
"""
from __future__ import annotations

import bisect
import re
from typing import Iterable

from ..entities import Category, Confidence, EntityType, Match
from .base import Detector
from .name_lexicon import (
    NOT_A_GIVEN,
    BRAND_FAMILIES, FAMILY_AMBIGUOUS, FAMILY_STRONG, GIVEN_AMBIGUOUS, GIVEN_STRONG,
    GUARD_PROCLITICS, NOT_A_PERSON_AFTER, NOT_A_SURNAME, PARTICLES, PROCLITICS,
    SURNAME_OPENERS, fold,
)

# Arabic LETTERS only — excludes Arabic punctuation (comma U+060C,
# semicolon U+061B, question U+061F, etc.) which must break name tokens.
_AR = r"\u0621-\u063A\u0640-\u064A\u0671-\u06D3\u0750-\u077F\u08A0-\u08FF"
_AR_TOKEN = rf"[{_AR}]{{2,}}"

# Common non-name Arabic tokens that should not be inside a captured name.
_STOPWORDS = {
    "اليوم", "تمت", "تم", "في", "من", "إلى", "الى", "على", "عن", "قد", "كان",
    "هذا", "هذه", "الذي", "التي", "ثم", "حيث", "بعد", "قبل", "مع", "أو", "او",
    "قام", "راجع", "راجعنا", "وصل", "حضر", "غادر", "اليومين", "أمس", "غدا",
    "المستشفى", "العيادة", "القسم", "الموعد", "الملف", "السجل",
    "المريض", "المراجع", "الموظف", "السيد", "السيدة", "الدكتور",
    "الدكتورة", "الطبيب", "طبيب", "اسم",
    "المريضة", "المراجعة", "الموظفة", "الطبيبة", "طبيبة",
    "الاسم", "باسم", "واسم", "اسمه", "اسمها", "اسمي", "اسمك",
    "الهوية", "الإقامة", "الاقامة", "الآيبان", "الايبان", "الجوال",
    "الرقم", "رقم", "الحساب", "العنوان", "التاريخ", "الجنسية",
}

# Triggers must stand alone. Without the guards "د." (Dr.) fires on the end of
# any word that finishes with د before a full stop ("أحد."), and "name" fires
# inside "username". Feminine forms are listed with the masculine ones;
# otherwise "اسم المريضة" captures "المريضة" itself as the name. "اسم" takes
# its ordinary prefixes and suffixes ("باسم", "الاسم", "اسمي") explicitly,
# rather than by matching inside longer words such as the name "قاسم".
#
# A trigger must also END at a word boundary. Without that, "السيد" fires
# inside "السيدات والسادة" and captures "ات والسادة" as a name, "الدكتور"
# fires inside "الدكتوراه", and "اسم" inside "إسماعيل" and "اسمنت".
_END = rf"(?![{_AR}])"
_ROLE = rf"(?:المريض(?:ة)?|المراجع(?:ة)?|الموظف(?:ة)?){_END}"
_TRIGGER = re.compile(
    rf"(?:(?<![{_AR}])(?:(?:[وبل]|ال)?[اإ]سم(?:ه|ها|ي|ك)?{_END}(?:\s*{_ROLE})?|{_ROLE}|"
    rf"السيد(?:ة)?{_END}|الدكتور(?:ة)?{_END}|د\.\s*|طبيب(?:ة)?{_END}|الطبيب(?:ة)?{_END})"
    rf"|(?<![A-Za-z])(?:patient\s+name|name)(?![A-Za-z]))\s*[:：\-]?\s*"
    rf"((?:{_AR_TOKEN}\s+){{0,3}}{_AR_TOKEN})",
    re.IGNORECASE,
)

# A role noun with no colon after it ("المريض", "الموظف", "الطبيب") is followed
# by anything: "المريض جاهز للخروج", "الموظف مجاز اليوم". It introduces a name
# only when something in the following words is known to be one.
_BARE_ROLE = re.compile(rf"(?:{_ROLE}|(?:ال)?طبيب(?:ة)?{_END})\s*$")


def _has_name_evidence(text: str, start: int, end: int) -> bool:
    for m in _TOKEN_SPAN.finditer(text, start, end):
        token = m.group(0)
        if _classify(token) is not None or fold(token) in PARTICLES or token.startswith("عبد"):
            return True
    return False


_PARTICLE_RUN = re.compile(
    rf"((?:{_AR_TOKEN}\s+)?"
    rf"(?:عبد\s*[{_AR}]+|بن|بنت|آل|أبو|ابو|أم|ابن)"
    rf"(?:\s+{_AR_TOKEN}){{1,3}})",
)

_TOKEN_SPAN = re.compile(rf"[{_AR}]+")
_HAS_ARABIC = re.compile(rf"[{_AR}]")
_STOPWORDS_FOLDED = frozenset(fold(w) for w in _STOPWORDS)


def _trim_to_name(text: str, start: int, end: int) -> tuple[int, int] | None:
    """Trim leading/trailing stopword tokens; return tightened span or None."""
    toks = [(m.start(), m.end()) for m in _TOKEN_SPAN.finditer(text, start, end)]
    while toks and text[toks[-1][0]:toks[-1][1]] in _STOPWORDS:
        toks.pop()
    while toks and text[toks[0][0]:toks[0][1]] in _STOPWORDS:
        toks.pop(0)
    if not toks:
        return None
    return toks[0][0], toks[-1][1]


_NOTES = "heuristic, context-gated; not ML NER. PERSON data under PDPL/NDMO."
_LEXICON_NOTES = "name lexicon match; not ML NER. PERSON data under PDPL/NDMO."

_JOIN = re.compile(r"[ \t\u00A0]{1,2}")     # what may separate two parts of a name


def _classify(token: str) -> "tuple[str, int] | None":
    """(class, prefix_length) for a token, or None.

    Classes: G strong given, g ambiguous given, F strong family, f ambiguous
    family, p particle. prefix_length is 1 when a proclitic was stripped
    ("ومحمد" -> "محمد"); only unambiguous given names are found that way.
    """
    word = fold(token)
    if word in GIVEN_STRONG:
        return "G", 0
    if word in FAMILY_STRONG:
        return "F", 0
    if word in GIVEN_AMBIGUOUS:
        return "g", 0
    if word in FAMILY_AMBIGUOUS:
        return "f", 0
    if word in PARTICLES:
        return "p", 0
    if len(word) > 3 and word[0] in PROCLITICS and word[1:] in GIVEN_STRONG:
        return "G", 1
    return None


# Tokens for the lexicon pass keep their vowel marks, so that "سامرّاء" is one
# word and not the name "سامر" followed by a fragment. fold() drops the marks.
_LEX_TOKEN = re.compile(rf"[{_AR}\u064B-\u065F\u0670]+")
_CONJOINED_ARTICLE = ("وال", "بال", "لل", "فال", "كال", "ولل", "وبال")


_TANWEEN = "\u064B"       # the mark on "شروطاً": an indefinite noun, not a name


def _could_be_surname(word: str, raw: str = "") -> bool:
    """Whether an unknown token after a given name is plausibly its family name.

    On real news text the token after an unambiguous given name was a family
    name in all but a handful of cases, and a family name is the identifying
    part, so leaving it exposed is the worse error. The exceptions are
    function words and verbs ("قال", "في", "رقمه") and words carrying a
    conjunction or preposition with the article ("والآيبان", "للعميل").
    """
    return (
        len(word) >= 2
        and word not in NOT_A_SURNAME
        and word not in _STOPWORDS_FOLDED
        and not word.startswith(_CONJOINED_ARTICLE)
        # "ووزيرة", "وأعضاء": a conjunction, not the start of a family name.
        and not (word[0] == "و" and len(word) >= 4)
        # "لتقديم", "للمشاركة": a purpose clause, not a family name.
        and not (word[0] == "ل" and len(word) >= 6)
        and _TANWEEN not in raw
    )


# Endings that mark a verb or a noun with a pronoun attached ("كلمت",
# "راجعنا", "قالوا", "رقمه"), not a given name.
_NOT_GIVEN_ENDINGS = ("ت", "نا", "وا", "تم", "ه", "ها", "هم", "ني", "كم")
_MAX_GIVEN_BEFORE = 2


def _could_be_given(word: str, raw: str = "") -> bool:
    """Whether an unknown token before a family name is plausibly a given name.

    The word before a family name is far more varied than the word after a
    given name: verbs ("كلمت القحطاني"), titles ("المهندس القحطاني") and
    prepositions all sit there. So this is stricter than _could_be_surname.
    """
    return (
        3 <= len(word) <= 8
        and word not in NOT_A_GIVEN
        and word not in NOT_A_SURNAME
        and word not in _STOPWORDS_FOLDED
        and not _is_not_a_person_context(word)
        and not word.startswith("ال")
        and not word.startswith(_CONJOINED_ARTICLE)
        and not (word[0] == "و" and len(word) >= 5)
        and not word.endswith(_NOT_GIVEN_ENDINGS)
        and _TANWEEN not in raw
    )


def _extend_before(text: str, tokens: list, i: int) -> int:
    """Index of the first token of the name, looking back from a family name.

    "مرزوق القرني", "ثامر فلاح الزهراني": the family name is in the lexicon and
    the given names are not. Leaving them visible would redact half a name.
    """
    first = i
    while first > 0 and i - first < _MAX_GIVEN_BEFORE:
        p_start, p_end, p_cls = tokens[first - 1]
        raw = text[p_start:p_end]
        if (p_cls is not None or not _JOIN.fullmatch(text, p_end, tokens[first][0])
                or not _could_be_given(fold(raw), raw)):
            break
        first -= 1
    return first


def _is_not_a_person_context(word: str) -> bool:
    if word in NOT_A_PERSON_AFTER:
        return True
    return len(word) > 3 and word[0] in GUARD_PROCLITICS and word[1:] in NOT_A_PERSON_AFTER


def _lexicon_spans(text: str) -> "list[tuple[int, int]]":
    """Spans of names found through the lexicon."""
    tokens = [(m.start(), m.end(), _classify(m.group(0))) for m in _LEX_TOKEN.finditer(text)]
    spans: list = []
    i, n = 0, len(tokens)
    while i < n:
        start, _end, cls = tokens[i]
        if cls is None or cls[0] == "p":
            i += 1
            continue
        # Extend over adjacent name tokens. A proclitic is only allowed on the
        # first token, and nothing follows a family name except another one.
        run = [i]
        j = i + 1
        while j < n and len(run) < 5:
            prev_end = tokens[j - 1][1]
            nxt = tokens[j][2]
            if nxt is None or nxt[1] or not _JOIN.fullmatch(text, prev_end, tokens[j][0]):
                break
            prev_kind = tokens[run[-1]][2][0]
            if prev_kind in "Ff" and nxt[0] not in "Ff":
                break
            run.append(j)
            j += 1
        while run and tokens[run[-1]][2][0] == "p":      # a name does not end on "بن"
            run.pop()
        kinds = "".join(tokens[k][2][0] for k in run)
        end = tokens[run[-1]][1] if run else start
        # An unambiguous given name with no family name yet: take the next
        # token as the family name unless it is clearly something else.
        nxt_i = run[-1] + 1 if run else n
        if ("G" in kinds and "F" not in kinds and "f" not in kinds and nxt_i < n
                and tokens[nxt_i][2] is None
                and _JOIN.fullmatch(text, end, tokens[nxt_i][0])
                and _could_be_surname(fold(text[tokens[nxt_i][0]:tokens[nxt_i][1]]),
                                      text[tokens[nxt_i][0]:tokens[nxt_i][1]])):
            end = tokens[nxt_i][1]
            # "خالد أبو إسماعيل": the family name is two words.
            after = nxt_i + 1
            if (fold(text[tokens[nxt_i][0]:end]) in SURNAME_OPENERS and after < n
                    and _JOIN.fullmatch(text, end, tokens[after][0])):
                end = tokens[after][1]
        names = kinds.replace("p", "")
        has_strong = "G" in kinds or "F" in kinds
        accepted = bool(run) and (has_strong or len(names) >= 3)
        if accepted and len(run) == 1:
            # One token: an unambiguous given name, or an unambiguous family
            # name that is not better known as a brand.
            word = fold(text[tokens[i][0]:tokens[i][1]])
            accepted = kinds == "G" or (kinds == "F" and word not in BRAND_FAMILIES)
        if accepted and i > 0:
            before_start, before_end, _ = tokens[i - 1]
            if (_JOIN.fullmatch(text, before_end, start)
                    and _is_not_a_person_context(fold(text[before_start:before_end]))):
                accepted = False
        if accepted and kinds[0] == "F" and not cls[1]:
            # The run opens on an unambiguous family name: unknown words just
            # before it are the given names, unless they are clearly not.
            word = fold(text[tokens[i][0]:tokens[i][1]])
            first = i if word in BRAND_FAMILIES else _extend_before(text, tokens, i)
            if first < i and first > 0:
                b_start, b_end, _ = tokens[first - 1]
                if (_JOIN.fullmatch(text, b_end, tokens[first][0])
                        and _is_not_a_person_context(fold(text[b_start:b_end]))):
                    first = i
            start = tokens[first][0]
        if accepted:
            spans.append((start + cls[1], end))
            i = run[-1] + 1
        else:
            i += 1
    return spans


# Function words and verbs that cannot sit inside a name. Words that are also
# names ("أمين", "صالح") are excluded: cutting at them would split a real name.
_KNOWN_NAME_WORDS = (
    GIVEN_STRONG | GIVEN_AMBIGUOUS | FAMILY_STRONG | FAMILY_AMBIGUOUS | PARTICLES | SURNAME_OPENERS
)
_CUT_WORDS = (NOT_A_SURNAME | _STOPWORDS_FOLDED) - _KNOWN_NAME_WORDS
_CUT_PREFIXES = ("وال", "لل", "ولل", "فال")


def _cut_at_non_name(text: str, start: int, end: int) -> int:
    """End of a captured run, cut before the first word that cannot be a name.

    "خالد أبو إسماعيل اتصل" is three name tokens and a verb. The first token
    is kept whatever it is.
    """
    first = True
    for m in _TOKEN_SPAN.finditer(text, start, end):
        word = fold(m.group(0))
        if not first and (
            word in _CUT_WORDS
            # "والآيبان", "للعميل": a new phrase. "بال" is left out because
            # family names such as "بالحارث" begin with it.
            or (word.startswith(_CUT_PREFIXES) and word not in _KNOWN_NAME_WORDS)
        ):
            return len(text[:m.start()].rstrip())
        first = False
    return end


_KUNYA_OPENERS = frozenset({"أبو", "ابو", "أم", "آل", "بن", "بنت", "ابن"})


def _particle_start(text: str, start: int, end: int) -> int:
    """Start of a particle run, without a leading word that is not a name.

    The run may open with the token before the particle: a given name in
    "فهد بن سعد", but an ordinary word in "تحويل عبدالله الغشام". Before "بن"
    it is kept. Before an "عبد..." name it is kept only if the lexicon knows
    it as a given name.
    """
    toks = list(_TOKEN_SPAN.finditer(text, start, end))
    if len(toks) >= 2 and toks[1].group(0).startswith("عبد"):
        first = toks[0].group(0)
        cls = _classify(first)
        is_name_part = (cls is not None and cls[0] in "Ggp") or first in _KUNYA_OPENERS
        if not is_name_part:
            return toks[1].start()
    return start


def _cut_after_family(text: str, start: int, end: int) -> int:
    """End of a captured run, cut after its family name when one is known.

    The trigger and particle rules take up to four tokens, so "عمر عبدالرحمن
    الزهراني يقول الطلبية" runs past the name. A known family name ends a
    name, so anything after it is dropped. Unknown tokens are never cut: a
    family name missing from the lexicon must not be left exposed.
    """
    family_end = None
    for m in _TOKEN_SPAN.finditer(text, start, end):
        cls = _classify(m.group(0))
        if cls and cls[0] in "Ff":
            family_end = m.end()
        elif family_end is not None:
            return family_end
    return end


class ArabicNameDetector(Detector):
    name = "arabic_name"

    def detect(self, text: str) -> Iterable[Match]:
        if not _HAS_ARABIC.search(text):
            return
        # Spans already reported, disjoint and sorted by start, so that an
        # overlap check is two lookups and not a scan of everything found.
        starts: list[int] = []
        ends: list[int] = []

        def add(raw_start, raw_end, notes=_NOTES, cut=True):
            span = _trim_to_name(text, raw_start, raw_end)
            if span is None:
                return None
            s, e = span
            if cut:
                e = _cut_after_family(text, s, _cut_at_non_name(text, s, e))
            i = bisect.bisect_right(starts, s)
            if (i > 0 and ends[i - 1] > s) or (i < len(starts) and starts[i] < e):
                return None
            starts.insert(i, s)
            ends.insert(i, e)
            return Match(
                entity_type=EntityType.ARABIC_NAME, category=Category.PERSON,
                confidence=Confidence.LOW, start=s, end=e, value=text[s:e],
                detector=self.name, notes=notes,
            )

        for m in _TRIGGER.finditer(text):
            lead = text[m.start():m.start(1)]
            if (_BARE_ROLE.search(lead) and "اسم" not in lead
                    and not _has_name_evidence(text, m.start(1), m.end(1))):
                continue
            r = add(m.start(1), m.end(1))
            if r:
                yield r
        for m in _PARTICLE_RUN.finditer(text):
            r = add(_particle_start(text, m.start(1), m.end(1)), m.end(1))
            if r:
                yield r
        for start, end in _lexicon_spans(text):
            r = add(start, end, notes=_LEXICON_NOTES, cut=False)
            if r:
                yield r
