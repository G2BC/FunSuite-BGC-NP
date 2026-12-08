#!/usr/bin/env python3
"""Maintainer script (T567): write the two committed Pfam lists of Gene Prediction's domain scan from ``pfam_a.dat`` of the pinned release.

Not run at setup or run time: the lists are committed and the scan reads them (``gene_prediction/pfam_scan.py``); this script records how
``pfam_mobile_element_families.tsv`` was made, so that a newer Pfam release can be reviewed (read the families it adds and drops).

    python build_pfam_lists.py <pfam_a.dat> <output directory>

``pfam_a.dat`` is Pfam's stockholm-format metadata of Pfam-A (InterProScan 6.0.3.0 ships it beside ``pfam_a.hmm``:
``data/pfam/38.2/pfam_a.dat``; the release's own is ``Pfam-A.hmm.dat.gz``). The input is read, never downloaded.

**What ``mobile_element_like`` means**: the *family* belongs to a transposase, integrase, reverse transcriptase, or the gag / protease /
RNase H of a retroelement, or is an accessory domain of one (a transposase's DNA-binding HTH, dimerisation or zinc-binding region). It is a
property of the family, decided here once from the family's own Pfam name (``ID``) and description (``DE``), never by matching text at run
time. A family that is a host gene derived from a transposable element (CENP-B, RAG1, THAP9, telomerase reverse transcriptase) or that only
contains the word (HAT repeats, thyroid cancer protein 1) is left out, each with the reason in ``EXCLUDED``. The result is
``curation_status: reviewed`` (a change is a decision of the project and a new Gene Prediction policy version).

**The rule** is the union of ``INCLUDE`` (whole-word, case-insensitive, over ``ID`` and ``DE``) and ``ADDED`` (named by accession, with the reason),
minus ``EXCLUDED``. ``starfish``'s own families (``pfam_starfish_families.tsv``) are never in it: DUF3435 is the Starship captain's domain and has
its own class.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

RELEASE = "38.2"

INCLUDE = re.compile(
    r"\btransposase|\btransposon|\btransposable element|\bretrotranspos|\bintegrase\b|reverse transcriptase|\bretrovir|\bretroelement|\bgag\b|\bgag-pol|"
    r"\bLTR\b|\bnon-LTR|\bTc1\b|\bTc3\b|\bTc5\b|\bmariner\b|\bhAT\b|\bpiggyBac|\bHarbinger|\bMuDR|\bMutator\b|\bMULE\b|\bhelitron|\bDDE\b|\bTy1\b|\bTy3\b|\bTy4\b|"
    r"\bcopia\b|\bgypsy\b|\bIS\d+\b|\bTnp|\bTnpB|\bRNase H\b|\bRNaseH\b|\bRVT\b|\bRVP\b|\bKDZ\b|\bCxC\d\b|\bPlavaka|\bP element|\bMu transposase|\bTn\d+\b",
    re.IGNORECASE,
)
#: Families the rule would catch that are not a mobile element's, each with the reason.
EXCLUDED = {
    "PF02184": "HAT (Half-A-TPR) repeat: an unrelated repeat",
    "PF23241": "PRP39 HAT repeat: a splicing factor",
    "PF23240": "PRP39 HAT repeat: a splicing factor",
    "PF23231": "Syf1 HAT repeat: a splicing factor",
    "PF23233": "Syf1 HAT repeat: a splicing factor",
    "PF23220": "SYF1 HAT repeat: a splicing factor",
    "PF23119": "telomerase reverse transcriptase: a host gene",
    "PF11474": "telomerase reverse transcriptase: a host gene",
    "PF21399": "telomerase reverse transcriptase: a host gene",
    "PF17984": "telomerase reverse transcriptase: a host gene",
    "PF15063": "thyroid cancer protein 1: an unrelated gene",
    "PF15325": "modulator of retrovirus infection: a host gene",
    "PF00559": "retroviral Vif: an accessory protein of retroviruses, not of retroelements",
    "PF00517": "retroviral envelope: a virus gene",
    "PF03708": "avian retrovirus envelope: a virus gene",
    "PF28640": "HERV-H LTR-associating protein 1: a host gene",
    "PF15395": "retroelement silencing factor 1: a host gene",
    "PF10599": "nucleoporin retro-transposon transporting motif: a host protein",
    "PF07999": "trypanosome retrotransposon hot spot protein",
    "PF20445": "trypanosome retrotransposon hot spot protein",
    "PF29694": "regulator of Ty1 transposition 105: a host gene",
    "PF16770": "regulator of Ty1 transposition 107: a host gene",
    "PF16771": "regulator of Ty1 transposition 107: a host gene",
    "PF09026": "CENP-B: a host centromere protein derived from a transposase",
    "PF04218": "CENP-B: a host centromere protein derived from a transposase",
    "PF26025": "RAG1: a domesticated transposase of vertebrates",
    "PF26100": "RAG1: a domesticated transposase of vertebrates",
    "PF22824": "THAP9: a domesticated transposase of animals",
    "PF22619": "DNA polymerase I exonuclease: a host enzyme",
    "PF22123": "Exuperantia: a host protein",
    "PF22530": "bacteriophage T7 terminase: not a mobile element of fungi",
    "PF09293": "T4 RNase H: a phage enzyme",
    "PF22920": "UvrC: a repair enzyme",
    "PF08459": "UvrC: a repair enzyme",
    "PF04308": "generic ribonuclease H-like fold",
    "PF13032": "RNaseH domain of a bacterial pPIWI_RE protein: not a mobile element",
    "PF17288": "phage terminase RNaseH-like domain",
    "PF17289": "phage terminase RNaseH-like domain",
    "PF17738": "DUF5575 central RNaseH-like domain: unrelated",
    "PF21056": "ZSWIM1/3 RNaseH-like domain: a host protein",
    "PF21787": "TNP-like (GTP-binding insertion) domain: a host protein family of unclear origin",
    "PF21788": "TNP-like (GTP-binding insertion) domain: a host protein family of unclear origin",
    "PF21789": "TNP-like (GTP-binding insertion) domain: a host protein family of unclear origin",
    "PF16828": "GAG-binding domain of a surface antigen: unrelated to gag",
}
#: Families the rule misses that are a mobile element's, each with the reason (the families of the diagnostic of 2026-10-29: HTH_psq 41 domain-only loci).
ADDED = {
    "PF05225": "HTH_psq: the Psq helix-turn-helix of the pogo / Tc1 transposases",
}
CATEGORIES = (
    ("integrase", re.compile(r"integrase|\brve|\bINT_|Integrase|\brva|IN_DBD|MLVIN|Phage_int", re.IGNORECASE)),
    ("reverse_transcriptase", re.compile(r"reverse transcriptase|\bRVT|retrotranspos|\bLTR|\bgag\b|\bGag|\bTy\d|\bTYA\b|copia|gypsy|retrovir|\bRVP\b|retroelement|Retrotran|\bRT_", re.IGNORECASE)),
    ("rnase_h", re.compile(r"\bRNase H\b|\bRNaseH\b", re.IGNORECASE)),
)


def read_entries(path: Path) -> list[dict[str, str]]:
    entries = []
    for block in path.read_text(encoding="utf-8").split("//\n"):
        accession = re.search(r"#=GF AC   (PF\d+)\.(\d+)", block)
        if not accession:
            continue
        entries.append(
            {
                "accession": accession.group(1),
                "version": accession.group(2),
                "name": re.search(r"#=GF ID   (\S+)", block).group(1),  # type: ignore[union-attr]
                "description": re.search(r"#=GF DE   (.*)", block).group(1).strip(),  # type: ignore[union-attr]
            }
        )
    return entries


def category(entry: dict[str, str]) -> str:
    text = f"{entry['name']} {entry['description']}"
    for name, pattern in CATEGORIES:
        if pattern.search(text):
            return name
    return "transposase"


def build(entries: list[dict[str, str]]) -> list[dict[str, str]]:
    starfish = {line.split("\t")[0] for line in (Path(__file__).parent / "pfam_starfish_families.tsv").read_text(encoding="utf-8").splitlines() if line.startswith("PF")} if (Path(__file__).parent / "pfam_starfish_families.tsv").is_file() else set()
    rows = []
    for entry in entries:
        accession = entry["accession"]
        if accession in EXCLUDED or accession in starfish:
            continue
        text = f"{entry['name']} {entry['description']}"
        if accession in ADDED:
            basis = f"added by name: {ADDED[accession]}"
        elif INCLUDE.search(text):
            basis = "Pfam name/description names a transposase, integrase, reverse transcriptase or retroelement protein"
        else:
            continue
        rows.append({**entry, "category": category(entry), "basis": basis})
    return sorted(rows, key=lambda row: row["accession"])


HEADER = """# Pfam-A {release} families of mobile elements (Step 0's Pfam domain scan class `mobile_element_like`).
# Made by build_pfam_lists.py from the NAME (ID) and DESCRIPTION (DE) of each family in pfam_a.dat of Pfam {release}: transposases, integrases, reverse transcriptases,
# the gag / protease / RNase H of retroelements and the accessory domains of a transposase (the rule, the families it leaves out and the ones it adds by name are in the script).
# A property of the family, decided here once: the scan reads this file and never matches text at run time. Accessions are written without their version.
# curation_status: reviewed. The 188 families were read; a change is a decision of the project and a new Step 0 policy version.
# PF00075 (RNase H) is on the list in the category `rnase_h`: in Gene Prediction the class labels a domain locus, and in BGC Annotate the
# transposable-element classes rank an RNase H domain below any functional class, so a host RNase H keeps its own class there.
"""


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    entries = read_entries(Path(argv[1]))
    rows = build(entries)
    out = Path(argv[2])
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "pfam_mobile_element_families.tsv", "w", encoding="utf-8", newline="") as handle:
        handle.write(HEADER.format(release=RELEASE))
        handle.write("accession\tname\tversion\tdescription\tcategory\tbasis\n")
        for row in rows:
            handle.write("\t".join((row["accession"], row["name"], row["version"], row["description"], row["category"], row["basis"])) + "\n")
    print(f"{len(entries)} families read; {len(rows)} mobile-element families written to {out / 'pfam_mobile_element_families.tsv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
