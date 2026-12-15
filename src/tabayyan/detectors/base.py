"""Detector base class. Detectors are pure: text in, matches out."""
from __future__ import annotations

import re

from abc import ABC, abstractmethod
from typing import Iterable

from ..entities import Match


class Detector(ABC):
    name: str = "detector"

    @abstractmethod
    def detect(self, text: str) -> Iterable[Match]:
        raise NotImplementedError


class _CaseInsensitive:
    """A case-insensitive pattern that searches a lower-cased copy of the text.

    The regex engine's own IGNORECASE mode is about nine times slower than a
    plain search, and labels are looked for across the whole text. Lower-casing
    once and searching that copy gives the same matches at the same offsets.
    Matches carry lower-cased text, so use their spans, not their groups. When
    lower-casing changes the length of the text (a few non-Latin letters do
    that) the slow mode is used instead.
    """

    __slots__ = ("_slow", "_fast")

    def __init__(self, source: str) -> None:
        self._slow = re.compile(source, re.IGNORECASE)
        lowered = source.lower()
        # "\\S" and "\\s" mean different things: only lower-case a pattern
        # that has no upper-case escapes.
        self._fast = None if re.search(r"\\[A-Z]", source) else re.compile(lowered)

    def _target(self, text: str):
        # IGNORECASE also treats dotless "ı" as "i" and long "ſ" as "s", which
        # lower-casing does not; text containing either takes the slow mode.
        if self._fast is not None and "\u0131" not in text and "\u017f" not in text:
            low = text.lower()
            if len(low) == len(text):
                return self._fast, low
        return self._slow, text

    def finditer(self, text: str, *args):
        pattern, target = self._target(text)
        return pattern.finditer(target, *args)

    def search(self, text: str, *args):
        pattern, target = self._target(text)
        return pattern.search(target, *args)


def case_insensitive(source: str) -> _CaseInsensitive:
    """Compile `source` for case-insensitive search over long text."""
    return _CaseInsensitive(source)
