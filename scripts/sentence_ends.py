"""2.23: one recording = one sentence, so a sentence end inside a training line becomes a comma (its pause is kept).
Used by make_ssml.py and full_labels.py alike, after the language's own preparation, so the two never disagree.

A stop is a sentence end only when what follows starts a sentence (a capital letter, an Arabic letter, a quote or a
bracket) and, for a full stop, when it does not end an abbreviation (Mr., Dr., p.m., e.g.) or sit between digits."""
import re

ABBREV = {"mr", "mrs", "ms", "dr", "st", "prof", "jr", "sr", "vs", "etc", "no", "mt", "ave", "inc", "ltd", "co",
          "fig", "vol", "dept", "gen", "sen", "rep", "gov", "capt", "lt", "col", "sgt", "rev", "hr", "min", "approx",
          "bzw", "ca", "usw", "nr", "str", "dkk", "nok", "kr", "vb", "örn", "vs"}
_NEXT = "A-Z\u00C0-\u00DE\u0130\u0621-\u064A\u0622-\u06D3\"'(\u00AB\u201C\u2018\u060C"
_STOP = re.compile("([.!?\u061F\u06D4]+)(?=\\s+[" + _NEXT + "])")


def ends_to_commas(t, comma=","):
    def one(m):
        stops = m.group(1)
        if "." in stops and not set(stops) - {"."}:
            before = t[:m.start()]
            word = re.search(r"([^\s.]+)$", before)
            w = word.group(1).casefold() if word else ""
            if w in ABBREV or re.search(r"(?:^|\s)(?:\w\.)+\w$", before) or len(w) == 1 and w.isalpha():
                return stops                      # Mr. Smith, p.m. Then, J. Smith: an abbreviation, not an end
            if before[-1:].isdigit() and t[m.end():].lstrip()[:1].isdigit():
                return stops
        return comma
    return _STOP.sub(one, t)
