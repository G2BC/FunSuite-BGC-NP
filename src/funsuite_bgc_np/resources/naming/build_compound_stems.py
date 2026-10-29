#!/usr/bin/env python3
"""Write ``mibig_compound_stems.yaml``: the trivial names of the compounds of MIBiG's fungal entries (T476, policy P18).

A protein name that carries a compound's name ("tryprostatin B 6-hydroxylase", "gliotoxin biosynthesis protein") is specific to one
pathway: it is correct for the reference's own cluster and wrong when it is copied to another genome (the *R. edulis* audit's
failure mode, comparison row A15). P18 therefore refuses such a name unless the reference is the gene's own record (rung N3 at R0)
or a close characterised reference supports the complete EC (rung N1, scaffold rule). This script writes the list the refusal
reads. It is run once by the maintainer, on the ``mibig.refs.tsv`` that ``funsuite setup --tools refhits`` builds (MIBiG 5.0rc1's
fungal entries, T491); nothing reads MIBiG at run time but this committed file.

    python src/funsuite_bgc_np/resources/naming/build_compound_stems.py <FUNSUITE_REFHITS_DIR>/mibig.refs.tsv

The rule (the file records it): a compound name is a *trivial name* when, after its diacritics are folded, it is one word of at
least four letters, optionally followed by one short designator (a letter, a number, a Roman numeral) or the word "acid";
systematic names (locants, brackets, several numbers) are left out. The stem is that first word, lower case. A short list of words
that are also ordinary biochemical vocabulary is excluded (``GENERIC``). MIBiG is CC BY 4.0 (attribution in ``NOTICE``).
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

VERSION = "1.0.0"
#: Words that are compound names in MIBiG and ordinary vocabulary of enzyme names ("choline kinase", "biotin carboxylase").
GENERIC = ("biotin", "butyrolactone", "choline", "chromane", "compound", "isoindolinone", "naphthopyrone", "prenylhydroquinone")
_TRIVIAL = re.compile(r"^([A-Za-z]{4,})(?:[ -]?(?:[A-Za-z0-9]{1,3}|acid))?$")
OUTPUT = Path(__file__).with_name("mibig_compound_stems.yaml")


def fold(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))


def read_compounds(path: Path) -> tuple[dict[str, set[str]], str, int]:
    """``({compound name: {MIBiG accessions}}, the release string, the number of reference rows)`` of a ``mibig.refs.tsv``."""
    compounds: dict[str, set[str]] = defaultdict(set)
    release = ""
    rows = 0
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            parts = line.rstrip("\n").split("\t", 1)
            if len(parts) < 2:
                continue
            meta = json.loads(parts[1])
            rows += 1
            release = release or str(meta.get("release") or "")
            for name in (meta.get("source_details") or {}).get("compounds") or ():
                compounds[str(name)].add(str(meta.get("mibig_accession") or ""))
    return compounds, release, rows


def stems_of(compounds: dict[str, set[str]]) -> dict[str, list[str]]:
    stems: dict[str, set[str]] = defaultdict(set)
    for name in compounds:
        folded = fold(name).strip()
        found = _TRIVIAL.match(folded)
        if found is None or re.search(r"\d.*\d", folded):
            continue
        stem = found.group(1).lower()
        if stem not in GENERIC:
            stems[stem].add(name)
    return {stem: sorted(names) for stem, names in sorted(stems.items())}


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    source = Path(argv[1])
    compounds, release, rows = read_compounds(source)
    stems = stems_of(compounds)
    lines = [
        "# The trivial names of the compounds of MIBiG's fungal entries (T476, policy P18; docs/bgc_annotate.md section 29).",
        "# Written by src/funsuite_bgc_np/resources/naming/build_compound_stems.py from the mibig.refs.tsv that `funsuite setup --tools",
        "# refhits` builds: edit the script, not this file. Reconciliation reads it to refuse a protein name that carries a compound's",
        "# name (a name specific to one pathway) unless the reference is the gene's own record or a close characterised reference",
        "# supports the complete EC. MIBiG (https://mibig.secondarymetabolites.org): CC BY 4.0, attribution in NOTICE.",
        "# curation_status: auto. The principal investigator reviews the list with the other naming tables.",
        f"version: {json.dumps(VERSION)}",
        "method: funsuite-heuristic:compound-stems",
        "curation_status: auto",
        "source:",
        f"  database: {json.dumps('MIBiG ' + release)}",
        f"  file: mibig.refs.tsv  # sha256 {hashlib.sha256(source.read_bytes()).hexdigest()}, {rows} reference rows",
        f"  compound_names: {len(compounds)}",
        f"  excluded_generic: {json.dumps(list(GENERIC))}",
        "rule: >-",
        "  A compound name is a trivial name when, with its diacritics folded, it is one word of at least four letters, optionally",
        "  followed by one short designator (a letter, a number or a Roman numeral) or the word 'acid'; a systematic name (locants,",
        "  brackets, two or more numbers) is left out. The stem is that first word in lower case.",
        "stems:",
    ]
    for stem, names in stems.items():
        lines.append(f"  {stem}: {json.dumps(names, ensure_ascii=False)}")
    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(stems)} stems from {len(compounds)} compound names ({rows} reference rows) -> {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
