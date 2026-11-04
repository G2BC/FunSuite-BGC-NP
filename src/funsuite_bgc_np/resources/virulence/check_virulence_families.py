"""Check ``virulence_families.yaml`` against the services it cites (T680; spec ``docs/bgc_annotate.md`` §32.7). A maintainer script: it needs the
network, the annotator never runs it and no unit test calls the services.

* **Every DOI must resolve.** For each reference the script asks Crossref (``https://api.crossref.org/works/<doi>``) and compares the title (letters
  and digits only, case ignored) and the year with the ones the file records. A DOI that is not found, a title that differs or a year that differs
  fails the check, and the table is not to be committed until the entry is read again.
* **The protein-match counts** (``--counts``). For each Pfam entry the script asks the InterPro REST API for the entry's ``counters.matches`` and
  reports the difference to the recorded count. A count that moved is information, not a failure (the table records the count on the day it was
  read): the entry's ``protein_matches_read`` is the date to move when the count is read again.

Run from the repository root (``--mailto`` joins Crossref's polite pool)::

    python src/funsuite_bgc_np/resources/virulence/check_virulence_families.py --mailto you@example.org [--counts]

Exit code 0: every reference resolves and agrees; 1: at least one does not; 2: a service could not be reached.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

CROSSREF = "https://api.crossref.org/works/{doi}"
INTERPRO = "https://www.ebi.ac.uk/interpro/api/entry/pfam/{accession}"
TIMEOUT_S = 30
#: A service that answers 429 or 5xx is asked again after its own ``Retry-After`` (or this many seconds), at most this many times; one request a tenth of a second.
RETRIES = 4
BACKOFF_S = 5.0
PAUSE_S = 0.1

Fetch = Callable[[str], Any]


def _words(text: str) -> str:
    """The letters and digits of ``text`` in lower case: the comparison ignores markup, punctuation, dashes and case (Crossref keeps HTML in titles)."""
    return re.sub(r"[^0-9a-z]+", "", re.sub(r"<[^>]+>", "", str(text)).casefold())


def make_fetch(mailto: str | None) -> Fetch:
    agent = "funsuite-bgc-np check_virulence_families" + (f" (mailto:{mailto})" if mailto else "")

    def fetch(url: str) -> Any:
        request = urllib.request.Request(url, headers={"User-Agent": agent, "Accept": "application/json"})
        for attempt in range(RETRIES + 1):
            time.sleep(PAUSE_S)
            try:
                with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310 - fixed https hosts
                    return json.load(response)
            except urllib.error.HTTPError as error:
                if error.code not in (429, 500, 502, 503, 504) or attempt == RETRIES:
                    raise
                time.sleep(float(error.headers.get("Retry-After") or BACKOFF_S))

    return fetch


def check_references(table: Any, fetch: Fetch) -> list[str]:
    """The problems of the table's references: one line each, empty when every DOI resolves to the title and year the table records."""
    problems: list[str] = []
    checked: dict[str, str | None] = {}
    for family in table.families:
        for reference in family.references:
            where = f"{family.id} {reference.doi}"
            if reference.doi not in checked:
                try:
                    message = fetch(CROSSREF.format(doi=urllib.parse.quote(reference.doi, safe="/()")))["message"]
                except urllib.error.HTTPError as error:
                    if error.code != 404:
                        raise  # Crossref could not answer: not a verdict on the DOI
                    checked[reference.doi] = "does not resolve (Crossref HTTP 404)"
                else:
                    title = " ".join(message.get("title") or [""])
                    year = ((message.get("issued") or {}).get("date-parts") or [[None]])[0][0]
                    issue = None
                    if _words(title) != _words(reference.title):
                        issue = f"title differs: Crossref has {title!r}"
                    elif year != reference.year:
                        issue = f"year differs: Crossref has {year}"
                    checked[reference.doi] = issue
            if checked[reference.doi]:
                problems.append(f"{where}: {checked[reference.doi]}")
    return problems


def check_counts(table: Any, fetch: Fetch) -> list[str]:
    """Where each Pfam entry's InterPro match count stands today against the recorded one: one line each, ``[]`` when none moved."""
    moved: list[str] = []
    for family in table.families:
        if family.protein_matches is None or family.source != "domain":
            continue
        counters = fetch(INTERPRO.format(accession=family.pfam))["metadata"]["counters"]
        if int(counters["matches"]) != family.protein_matches:
            moved.append(f"{family.id}: recorded {family.protein_matches} on {family.protein_matches_read}, InterPro has {counters['matches']} now")
    return moved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mailto", default=None, help="e-mail for Crossref's polite pool (sent in the User-Agent only)")
    parser.add_argument("--counts", action="store_true", help="also compare each Pfam entry's InterPro protein-match count (information, not a failure)")
    args = parser.parse_args(argv)
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from funsuite_bgc_np.bgc_annotate.virulence_family_table import load_table

    table, fetch = load_table(), make_fetch(args.mailto)
    try:
        problems = check_references(table, fetch)
        moved = check_counts(table, fetch) if args.counts else []
    except (urllib.error.URLError, TimeoutError) as error:
        print(f"a service could not be reached: {error}", file=sys.stderr)
        return 2
    references = sum(len(family.references) for family in table.families)
    for line in problems:
        print(f"PROBLEM {line}")
    for line in moved:
        print(f"MOVED   {line}")
    print(f"{len(table.families)} entries, {references} references: {len(problems)} problem(s)" + (f", {len(moved)} count(s) moved" if args.counts else ""))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
