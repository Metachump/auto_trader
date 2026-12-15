"""Download the FOMC policy statements from the Federal Reserve's website.

  .venv/bin/python -m src.fed_download
Reads https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm (the last five years) and,
for years it doesn't cover, https://www.federalreserve.gov/monetarypolicy/fomc_historical_year.htm
pages. A policy statement is the HTML link under "Statement:" for a meeting (not minutes, not the
implementation note, not other releases like the Statement on Longer-Run Goals).
Keeps every statement from the training start through the end date in CLAUDE.md, plus the one
before the first (only there as its previous statement). Saves each statement's text, and nothing
else, to data/fed/<YYYY-MM-DD>.txt, lists every date and web address in data/fed/sources.csv and
prints how many it found each year.
"""
from __future__ import annotations

import csv
import re
import time
from collections import Counter
from datetime import date

import requests
from bs4 import BeautifulSoup

from . import settings as S

BASE = "https://www.federalreserve.gov"
CAL = BASE + "/monetarypolicy/fomccalendars.htm"
HIST = BASE + "/monetarypolicy/fomchistorical{year}.htm"
OUT = S.ROOT / "data" / "fed"
UA = {"User-Agent": "Mozilla/5.0 (auto_trader research)"}


def get(url: str, tries: int = 4) -> str:
    err = None
    for k in range(tries):
        try:
            r = requests.get(url, headers=UA, timeout=60)
            r.raise_for_status()
            r.encoding = "utf-8"
            return r.text
        except Exception as e:  # noqa: BLE001
            err = e; time.sleep(2 * (k + 1))
    raise RuntimeError(f"{url}: {err}")


def statement_links(html: str) -> list[tuple[date, str]]:
    """(release date, url) for every 'Statement:' HTML link on a calendar page."""
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for st in soup.find_all("strong", string=re.compile(r"^\s*Statement:\s*$")):
        a = None
        for sib in st.next_siblings:
            if getattr(sib, "name", None) == "strong":
                break
            if getattr(sib, "name", None) == "a" and sib.get_text(strip=True) == "HTML":
                a = sib; break
        if a is None:
            continue
        m = re.search(r"monetary(\d{8})[a-z]?\.htm", a["href"])
        if m:
            d = date(int(m.group(1)[:4]), int(m.group(1)[4:6]), int(m.group(1)[6:]))
            out.append((d, BASE + a["href"] if a["href"].startswith("/") else a["href"]))
    return sorted(set(out))


def statement_text(html: str) -> str:
    """The statement's paragraphs: from the release body, stopping at the media contact line."""
    soup = BeautifulSoup(html, "html.parser")
    art = soup.find(id="article")
    body = next(d for d in art.find_all("div") if "col-sm-8" in (d.get("class") or [])
                and "heading" not in (d.get("class") or []) and d.find("p", recursive=False))
    paras = []
    for p in body.find_all("p"):
        t = re.sub(r"\s+", " ", p.get_text(" ", strip=True)).strip()
        if not t:
            continue
        if t.startswith("For media inquiries") or t.startswith("Implementation Note issued"):
            break
        paras.append(t)
    if not paras:
        raise RuntimeError("no statement text found")
    return "\n\n".join(paras) + "\n"


def main():
    cfg = S.load()
    first, last = cfg.train_start, cfg.data_end
    links = statement_links(get(CAL))
    have_years = {d.year for d, _ in links}
    for y in range(first.year - 1, last.year + 1):          # years the main calendar doesn't cover
        if y not in have_years:
            links += statement_links(get(HIST.format(year=y)))
    links = sorted(set(links))
    keep = [x for x in links if first <= x[0] <= last]
    prev = [x for x in links if x[0] < first]
    if not prev:
        raise RuntimeError("no statement before the training start found")
    rows = [(prev[-1][0], prev[-1][1], "previous only")] + [(d, u, "replay") for d, u in keep]
    OUT.mkdir(parents=True, exist_ok=True)
    for d, u, _ in rows:
        f = OUT / f"{d}.txt"
        if not f.exists():
            f.write_text(statement_text(get(u)), encoding="utf-8")
            time.sleep(0.5)
    with (OUT / "sources.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "url", "role"])
        for d, u, role in rows:
            w.writerow([d, u, role])
    c = Counter(d.year for d, _, role in rows if role == "replay")
    print(f"previous only: {rows[0][0]}")
    for y in sorted(c):
        print(f"{y}: {c[y]}")
    print(f"total in the replay: {sum(c.values())}")


if __name__ == "__main__":
    main()
