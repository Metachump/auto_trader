"""Hide dates and names in an FOMC statement, the same way every time.

Fixed rules, applied in this order (no model, no judgment):
1. Remove every web address.
2. Replace named events (war, invasion, conflict, pandemic, COVID-19, virus,
   hurricane, ...) with [EVENT]. This runs before numbers so "COVID-19" goes whole.
3. Remove every full date ("March 16, 2022", "June 1"), then every month and
   weekday name left over.
4. Replace every year (1900-2099) with [YEAR].
5. Replace every interest rate or percentage, including ranges such as
   "5-1/4 to 5-1/2 percent" or "1/4 percentage point", with [RATE].
6. Replace the Federal Reserve, the Committee (and FOMC) with [NAME].
7. Replace people's names (First [M.] Last, or a surname before "voted") with [NAME].
8. Replace countries and places with [NAME].
9. Tidy spaces left by removals.

    .venv/bin/python -m src.fed_redact data/fed/2022-03-16.txt
"""
from __future__ import annotations

import re
import sys

MONTHS = ("January|February|March|April|May|June|July|August|September|"
          "October|November|December")
WEEKDAYS = "Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday"
DASH = r"[-‑–]"  # hyphen, non-breaking hyphen, en dash

URL = re.compile(r"(?:https?://|www\.)\S+", re.I)

EVENTS = [
    r"invasion of Ukraine by Russia",
    r"Russia's invasion of Ukraine",
    r"COVID" + DASH + r"19",
    r"COVID" + DASH + r"related",
    r"COVID",
    r"coronavirus",
    r"pandemic",
    r"virus",
    r"invasion",
    r"wars?",
    r"conflicts?",
    r"Hurricanes? [A-Z][a-z]+",
    r"hurricanes?",
    r"wildfires?",
    r"terrorist attacks?",
]
EVENT = re.compile(r"\b(?:" + "|".join(EVENTS) + r")\b")

FULL_DATE = re.compile(
    r"\b(?:(?:" + WEEKDAYS + r"),?\s+)?(?:" + MONTHS + r")\s+\d{1,2}(?:st|nd|rd|th)?"
    r"(?:,?\s+\d{4})?\b")
MONTH_OR_DAY = re.compile(r"\b(?:" + MONTHS + "|" + WEEKDAYS + r")\b")
YEAR = re.compile(r"\b(?:19|20)\d{2}\b")

NUM = r"(?:\d+(?:\.\d+)?(?:" + DASH + r"\d+/\d+)?|\d+/\d+)"
UNIT = r"(?:percentage points?|percent|basis points?|%)"
RATE = re.compile(
    r"(?<![\w/])" + NUM + r"(?:\s*" + UNIT + r")?(?:\s+to\s+" + NUM + r")?\s*" + UNIT)

INSTITUTIONS = re.compile(
    r"\b(?:Federal Open Market Committee|Board of Governors of the Federal Reserve System|"
    r"Federal Reserve System|Federal Reserve Bank of [A-Z][a-z]+(?: [A-Z][a-z]+)?|"
    r"Federal Reserve|FOMC|Committee)\b")

PERSON = re.compile(r"\b[A-Z][a-z]+(?:\s+[A-Z]\.)?\s+[A-Z][a-z]+\b")
TITLES = {"Vice Chair", "Balance Sheet"}  # two capitalized words that are not people
# Surnames standing alone (e.g. "Goolsbee voted ...").
LONE_SURNAME = re.compile(r"\b[A-Z][a-z]+(?=\s+voted\b)")

PLACES = re.compile(
    r"(?<!\w)(?:U\.S\.|United States|America|Ukraine|Russia|China|Europe|Japan|"
    r"Middle East|Israel|Iran|Gaza|Canada|Mexico|Puerto Rico|Texas|Florida|"
    r"Silicon Valley)(?!\w)")


def _people(sentence: str) -> str:
    def swap(m: re.Match) -> str:
        return m.group() if m.group() in TITLES else "[NAME]"
    s = PERSON.sub(swap, sentence)
    return LONE_SURNAME.sub("[NAME]", s)


def redact(text: str) -> str:
    t = URL.sub("", text)
    t = EVENT.sub("[EVENT]", t)
    t = FULL_DATE.sub("", t)
    t = MONTH_OR_DAY.sub("", t)
    t = YEAR.sub("[YEAR]", t)
    t = RATE.sub("[RATE]", t)
    t = INSTITUTIONS.sub("[NAME]", t)
    t = _people(t)
    t = PLACES.sub("[NAME]", t)
    # tidy: collapse runs of spaces, no space before punctuation
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r" +([,.;:])", r"\1", t)
    t = re.sub(r"[ \t]+\n", "\n", t)
    return t.strip() + "\n"


if __name__ == "__main__":
    for path in sys.argv[1:]:
        sys.stdout.write(redact(open(path, encoding="utf-8").read()))
