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
    COMPOUND_ALLAH,
    COMPOUND_DIN,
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


# The same goes for the bare word "اسم": "متحدث باسم الجيش", "اسمها يعني
# الحرب", "اسم والدي". With a colon, or as "اسم المريض ...", it is a label and
# whatever follows is taken.
_BARE_NAME_WORD = re.compile(
    r"(?:[وبل]|ال)?[اإ]سم(?P<suffix>ه|ها|ي|ك)?\s*$|(?:patient\s+name|name)\s*$", re.IGNORECASE)


def _needs_evidence(lead: str, first_word: str = "") -> bool:
    """Whether a trigger is too weak to turn unknown words into a name.

    For the plain word "اسم" (no pronoun) unknown words are still accepted
    when they are shaped like a name; see ``_plausible_unknown_name``.
    """
    if ":" in lead or "：" in lead:
        return False
    return bool(_BARE_ROLE.search(lead)) and "اسم" not in lead


def _has_name_evidence(text: str, start: int, end: int) -> bool:
    """A clear name, a particle, or two words that are each possibly a name."""
    weak = 0
    words = [m.group(0) for m in _TOKEN_SPAN.finditer(text, start, end)]
    # "المريض أم مرزوق": a kunya right after the word for a person.
    if (len(words) >= 2 and words[0] in ("أم", "ام", "أبو", "ابو")
            and _could_be_given(fold(words[1]), words[1])):
        return True
    for m in _TOKEN_SPAN.finditer(text, start, end):
        token = m.group(0)
        cls = _classify(token)
        if fold(token) in PARTICLES or token.startswith("عبد") or (cls is not None and cls[0] in "GF"):
            return True
        if cls is not None:
            weak += 1
    return weak >= 2


def _plausible_unknown_name(text: str, start: int, end: int) -> bool:
    """Unknown words shaped like "given ... Al-family": "مناحي مطلق القصبي".

    Every word before the family name must be able to be a given name, and
    the family name must carry the article. "اسم مشهد التي", "باسم قوى 14"
    and "اسم نجم خليجي" do not have that shape.
    """
    found = list(_TOKEN_SPAN.finditer(text, start, end))
    for k, m in enumerate(found):
        raw = m.group(0)
        word = fold(raw)
        if k and word.startswith("ال") and len(word) > 4:
            return word not in NOT_A_SURNAME and word not in _STOPWORDS_FOLDED
        if not _could_be_given(word, raw) or word[0] in "يت":
            return False
        # "اسمه هاشم فتحي ، ويعمل": two or three such words, then punctuation.
        rest = text[m.end():m.end() + 3].lstrip(" \t\u00A0")
        if k and (not rest or not _TOKEN_SPAN.match(rest)):
            return True
    return False


# The word as a form field, or a bank account "in the name of".
_FORM_NAME_LEAD = re.compile(r"(?:(?<![\u0621-\u064A])الاسم|الحساب\s+باسم|مسجل(?:ة)?\s+باسم)\s*$")


def _weak_name_end(text: str, start: int, end: int, lead: str) -> "int | None":
    """End of a short name after a weak trigger, or None.

    A role word or the bare word "اسم" is followed by all kinds of words. With
    no clear name among them, only this much is taken: the leading words that
    are in the lexicon ("الموظف جواهر من مواليد" -> "جواهر"), or, after a form
    label, one word that can be a given name ("الاسم ضاوي رقم" -> "ضاوي").
    """
    last = None
    for m in _TOKEN_SPAN.finditer(text, start, end):
        if _classify(m.group(0)) is None or (last is not None and not _JOIN.fullmatch(text, last, m.start())):
            break
        last = m.end()
    if last is not None:
        # "الطبيب علي موسي مدير": one more word, if it can be a family name.
        nxt = _TOKEN_SPAN.search(text, last, end)
        if nxt and _JOIN.fullmatch(text, last, nxt.start()):
            word = fold(nxt.group(0))
            if (_could_be_surname(word, nxt.group(0)) and word not in NOT_A_GIVEN
                    and not _is_not_a_person_context(word) and word[0] not in "يت"):
                return nxt.end()
        return last
    first = _TOKEN_SPAN.match(text, start)
    if first and _FORM_NAME_LEAD.search(lead):
        word = fold(first.group(0))
        if _could_be_given(word, first.group(0)) and word[0] not in "يت":
            return first.end()
    return None


_TITLE_LEAD = re.compile(r"(?:السيد(?:ة)?|الدكتور(?:ة)?|د\.)\s*$")


# A particle is a word of its own, optionally with one conjunction or
# preposition letter in front. Without the boundaries "بن" fired inside
# "روبن", "بنت" inside "تبنت" and "عبد" inside "المعبد".
_PARTICLE_RUN = re.compile(
    rf"((?:(?P<lead>{_AR_TOKEN})\s+)?"
    rf"(?<![{_AR}])(?:(?P<pro>[وفلبك]?)(?P<particle>عبد\s*[{_AR}]+|آل{_END})"
    rf"|(?P<pro2>[وف]?)(?P<particle2>(?:بن|بنت|أبو|ابو|أم|ابن){_END}))"
    rf"(?:\s+{_AR_TOKEN}){{1,3}})",
)
# "ابن", "بنت" and "أم" are also the ordinary words for son, daughter, mother
# and "or". They join or open a name only when a name follows.
_LINEAGE_OR_KUNYA = frozenset({"بن", "بنت", "ابن", "أم", "أبو", "ابو"})
_NOT_AFTER_KUNYA = frozenset(fold(w) for w in "ظبي ظبى الهول قير غريب رديس زعبل سمبل".split())


# Words after which "أم" opens a kunya and is not the conjunction "or".
_BEFORE_KUNYA = frozenset(fold(w) for w in (
    "المستفيد المستفيدة العميل العميلة الأخت السيدة المريضة الموظفة المراجعة "
    "الوالدة والدته والدتها الزوجة زوجته المرافقة"
).split())


def _opens_a_field(text: str, at: int, lead: "str | None") -> bool:
    """Whether a kunya at ``at`` opens a field or follows a word for a person.

    "5686885,أم حمود,055...", "المستفيد أم مسفر". In running text "أم" is
    nearly always "or" ("أمير أم وزير"), so an unknown word after it is a name
    only in these places.
    """
    if lead is not None:
        return fold(lead) in _BEFORE_KUNYA
    before = text[:at].rstrip(" \t\u00A0")
    return not before or before[-1] in "\n\r,;|:\t"


def _follows_like_a_name(word: str, particle: str, has_lead: bool = False,
                         in_field: bool = False) -> bool:
    """Whether the word after "بن", "أم" and the like can be a name."""
    if (_classify(word) is not None or word.startswith("عبد")
            or fold(word) in SURNAME_OPENERS or fold(word) in _BINDS_NEXT):
        return True
    if particle in ("أم", "ام") and not in_field:
        return False                     # "أم في سوق": only "أم" + a known name
    folded = fold(word)
    if folded in _NOT_AFTER_KUNYA or folded.startswith("اسم"):
        return False
    if folded.startswith("ال"):
        # "نهاد أبو القمصان", "حازم بن الشيخ": a family name with the article.
        # Not "وبنت المزيد من", "ابن البلد".
        return (_could_be_surname(folded, word)
                and (particle in ("أبو", "ابو") or (particle == "بن" and has_lead)))
    if particle in ("بن", "بنت") and has_lead:
        # "هيلة بنت رده السحيباني": between two words these mean "son of" and
        # "daughter of", and the father's name can be any word.
        return (len(folded) >= 2 and folded not in _STOPWORDS_FOLDED
                and folded not in NOT_A_SURNAME and folded[0] not in "0123456789")
    return _could_be_given(folded, word)


def _limit_tail(text: str, start: int, end: int) -> int:
    """End of a particle name, with at most one unknown word after its last
    known part.

    The pattern takes up to three words after the particle. "عبدالله سعد
    الغشام" needs them; in "عبدالله تذوق طعم الفوز" they are a sentence. Known
    name words and words bound by a particle are kept; of the words the
    lexicon does not know, one is kept as a family name and the rest go.
    """
    unknown = 0
    previous = ""
    last_end = end
    after_particle = False              # the word before the particle is not counted
    for m in _TOKEN_SPAN.finditer(text, start, end):
        raw = m.group(0)
        word = fold(raw)
        bound, previous = previous in _BINDS_NEXT, word
        binder = word in _BINDS_NEXT or raw.startswith("عبد") or word in PARTICLES
        cls = _classify(raw)
        if cls is not None and cls[1] and m.start() > start and not bound:
            # "عبد الله قاسم ويوسف رستم": "ويوسف" is the next person.
            return len(text[:m.start()].rstrip())
        known = cls is not None or binder or bound or not after_particle
        after_particle = after_particle or binder
        if not known:
            unknown += 1
            if unknown > 1 or not _could_be_surname(word, raw):
                return len(text[:m.start()].rstrip())
        last_end = m.end()
    return last_end


def _particle_run_is_a_name(text: str, m: "re.Match") -> bool:
    particle = m.group("particle2")
    if particle is None:
        return True                      # عبد..., آل
    after = _TOKEN_SPAN.search(text, m.end("particle2"), m.end(1))
    lead = m.group("lead")
    has_lead = (lead is not None and not m.group("pro2")
                and (_classify(lead) is not None or _could_be_given(fold(lead), lead)))
    in_field = particle in ("أم", "ام") and _opens_a_field(text, m.start("particle2"), lead)
    return after is not None and _follows_like_a_name(after.group(0), particle, has_lead, in_field)


def _particle_run_start(text: str, m: "re.Match") -> int:
    """Where the name starts: at the word before the particle, or at the particle.

    "خالد بن سعد" starts at "خالد". In "خالد وعبدالله" the conjunction opens a
    second name, and the conjunction itself is not part of it.
    """
    particle = "particle" if m.group("particle") is not None else "particle2"
    joined = m.group("pro") or m.group("pro2")
    lead = m.group("lead")
    if lead is None or joined:
        return m.start(particle)
    # The word before the particle is part of the name only if it can be one:
    # "خالد بن سعد", but not "يا أبو فهد" or "وهو ابن ...".
    if _classify(lead) is None and (
            not _could_be_given(fold(lead), lead)
            # "لمقابلة ابو سفيان": a preposition joined to a noun.
            or (fold(lead)[0] == "ل" and len(fold(lead)) >= 5)):
        return m.start(particle)
    return _particle_start(text, m.start(1), m.end(1))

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
_NOT_GIVEN_ENDINGS = ("ت", "نا", "وا", "تم", "ه", "ها", "هم", "ني", "كم", "ون")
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


def _merge_compounds(text: str, tokens: list) -> list:
    """Join "ضيف الله" and "علاء الدين" into one unambiguous given name."""
    if "الله" not in text and "الدين" not in text:
        return tokens
    merged: list = []
    for start, end, cls in tokens:
        second = text[start:end]
        if merged and second in ("الله", "الدين"):
            p_start, p_end, _p_cls = merged[-1]
            first = fold(text[p_start:p_end])
            openers = COMPOUND_ALLAH if second == "الله" else COMPOUND_DIN
            if first in openers and _JOIN.fullmatch(text, p_end, start):
                merged[-1] = (p_start, end, ("G", 0))
                continue
        merged.append((start, end, cls))
    return merged


def _lexicon_spans(text: str) -> "list[tuple[int, int]]":
    """Spans of names found through the lexicon."""
    tokens = _merge_compounds(
        text, [(m.start(), m.end(), _classify(m.group(0))) for m in _LEX_TOKEN.finditer(text)])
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
            # "أحمد الله على نعمته": the verb "I thank", not the name.
            if (accepted and word == "احمد" and nxt_i < n
                    and text[tokens[nxt_i][0]:tokens[nxt_i][1]] == "الله"):
                accepted = False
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


_BINDS_NEXT = frozenset(fold(w) for w in "عبد وعبد أبو ابو أبي ابي أبا ابا بن ابن بنت آل أم".split())


def _cut_at_non_name(text: str, start: int, end: int) -> int:
    """End of a captured run, cut before the first word that cannot be a name.

    "خالد أبو إسماعيل اتصل" is three name tokens and a verb. The first token
    is kept whatever it is.
    """
    first = True
    previous = ""
    for m in _TOKEN_SPAN.finditer(text, start, end):
        word = fold(m.group(0))
        # The word after "عبد", "أبو", "بن" belongs to the name whatever it
        # is: "عبد الله", "أبي طالب", "بن راشد".
        bound, previous = previous in _BINDS_NEXT, word
        if bound:
            first = False
            continue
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
        bare = first[1:] if first[:1] in "وف" and len(first) > 3 else first
        is_name_part = (cls is not None and cls[0] in "Ggp") or bare in _KUNYA_OPENERS
        if bare in _KUNYA_OPENERS and bare != first:
            return toks[0].start() + 1          # keep "ابو", drop the conjunction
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


# Titles of people. They are in NOT_A_PERSON_AFTER because the lexicon alone
# is not evidence enough after them ("طريق الملك فهد"); a name found through
# its own structure ("الملك حمد بن عيسى") is a person all the same.
_PERSON_TITLES = frozenset(fold(w) for w in (
    "الملك الملكة الأمير الأميرة الرئيس الشيخ الشيخة الإمام السلطان الخليفة "
    "والملك والأمير والرئيس والشيخ للملك للأمير للرئيس للشيخ"
).split())


def _kunya_end(text: str, start: int, end: int) -> int:
    """End of a name that opens with "أم" or "أبو".

    A kunya is the opener and one word. What may follow is a family name the
    lexicon knows or one with the article ("أبو فهد القحطاني", "أبو فهد
    المزروع"), not any word ("أم مرزوق راجعت الفرع").
    """
    found = list(_TOKEN_SPAN.finditer(text, start, end))
    if len(found) < 3 or found[0].group(0) not in ("أم", "ام", "أبو", "ابو"):
        return end
    last = found[1].end()
    for m in found[2:]:
        cls = _classify(m.group(0))
        word = fold(m.group(0))
        family_shaped = (word.startswith("ال") and len(word) > 4
                         and _could_be_surname(word, m.group(0)))
        if not _JOIN.fullmatch(text, last, m.start()) or (cls is not None and cls[1]):
            break
        if cls is None and not family_shaped:
            break
        last = m.end()
        if cls is None:
            break                        # one unknown family name, no more
    return last


def _triggers(text: str):
    """Trigger matches, looking again inside a capture that was not a name.

    In "بيانات الموظف\nالاسم: أم عوض" the first trigger captures the word
    "الاسم", which is itself the next trigger. Matches are yielded in order;
    the caller rejects some, so every capture is searched again from its
    first word on.
    """
    pos = 0
    while True:
        m = _TRIGGER.search(text, pos)
        if m is None:
            return
        yield m
        inner = _TRIGGER.search(text, m.start(1))
        pos = inner.start() if inner is not None and inner.start() < m.end(1) else max(m.end(), pos + 1)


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
                e = _kunya_end(text, s, e)
                # "مركز الملك الحسين بن طلال", "بوابة فاطمة": a place or an
                # institution, whatever rule found the words after it.
                # Trimming may have dropped a leading word, so look in front
                # of both the trimmed and the original start.
                guarded = False
                for at in {s, raw_start}:
                    near = list(_TOKEN_SPAN.finditer(text, max(0, at - 40), at))[-2:]
                    if not near or not _JOIN.fullmatch(text, near[-1].end(), at):
                        continue
                    word = fold(near[-1].group(0))
                    if word in _PERSON_TITLES:
                        # "الملك عبدالله الثاني" is a person; "مركز الملك
                        # الحسين بن طلال" and "شارع الأمير سلطان" are not.
                        if (len(near) == 2 and _JOIN.fullmatch(text, near[0].end(), near[1].start())
                                and _is_not_a_person_context(fold(near[0].group(0)))):
                            guarded = True
                    elif _is_not_a_person_context(word):
                        guarded = True
                if guarded:
                    # Reserve the span, so that no later rule reports a
                    # piece of it.
                    e = span[1]                 # the whole run, before any cut
                    i = bisect.bisect_right(starts, s)
                    if not ((i > 0 and ends[i - 1] > s) or (i < len(starts) and starts[i] < e)):
                        starts.insert(i, s)
                        ends.insert(i, e)
                    return None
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

        for m in _triggers(text):
            lead = text[m.start():m.start(1)]
            first = _TOKEN_SPAN.match(text, m.start(1))
            first_word = first.group(0) if first else ""
            if _is_not_a_person_context(fold(first_word)) and ":" not in lead:
                continue                 # "باسم نادي الوحدة", "باسم وزارة ..."
            evidence = _has_name_evidence(text, m.start(1), m.end(1))
            weak = ":" not in lead and "：" not in lead and not evidence and (
                _needs_evidence(lead, first_word)
                or (_BARE_NAME_WORD.search(lead)
                    and not _plausible_unknown_name(text, m.start(1), m.end(1))))
            if weak:
                wider_lead = text[max(0, m.start() - 12):m.start(1)]
                short_end = _weak_name_end(text, m.start(1), m.end(1), wider_lead)
                r = add(m.start(1), short_end, cut=False) if short_end is not None else None
                if r:
                    yield r
                continue
            if _TITLE_LEAD.search(lead) and _classify(first_word) is None and not evidence:
                # "السيدة الأولى", "الدكتور رئيس الجامعة": a title followed by
                # a description, not by a name.
                folded = fold(first_word)
                if first_word not in _KUNYA_OPENERS and (
                        folded.startswith("ال") or folded in NOT_A_GIVEN or folded in NOT_A_SURNAME):
                    continue
            r = add(m.start(1), m.end(1))
            if r:
                yield r
        pos = 0
        while True:
            m = _PARTICLE_RUN.search(text, pos)
            if m is None:
                break
            particle = "particle" if m.group("particle") is not None else "particle2"
            if not _particle_run_is_a_name(text, m):
                pos = m.end(particle)           # look again right after the word
                continue
            start = _particle_run_start(text, m)
            r = add(start, _limit_tail(text, start, m.end(1)))
            pos = max(m.end(particle), r.end if r else m.end(particle))
            if r:
                yield r
        for start, end in _lexicon_spans(text):
            r = add(start, end, notes=_LEXICON_NOTES, cut=False)
            if r:
                yield r
