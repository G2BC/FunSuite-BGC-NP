"""Trim kept InterProScan 6 runs to the fixture of the CDD and PANTHER transcription-factor signatures (T779).

Usage (from the repository root, with the funsuite package importable)::

    python tests/fixtures/annotation/transcription_factors/trim_tf_signatures.py <results folder of the Starbase batch> \
        tests/fixtures/annotation/transcription_factors/signatures/interproscan.json
    python tests/fixtures/annotation/transcription_factors/trim_tf_signatures.py <results folder of the Starbase batch> \
        tests/fixtures/annotation/transcription_factors/signatures/interproscan.groups.json --groups
    python tests/fixtures/annotation/transcription_factors/trim_tf_signatures.py <results folder of the Starbase batch> \
        tests/fixtures/annotation/transcription_factors/signatures/interproscan.subfamilies.json --subfamilies

``<results folder>/<sample>/d_step2_bgc_annotate/interproscan/interproscan.json`` is the run BGC Annotate made for a curated
Starship (the 368-Starship batch of release v0.2.0, read only). The fixture keeps the proteins of :data:`KEEP` (a sample and
the MD5 InterProScan gave the sequence) and, of every kept result, the matches the annotator reads: a signature or InterPro
entry of the PI's list (``match_accessions``, which includes the four CDD and PANTHER signatures of card T779), a
fungal-specific transcription-factor domain, a coiled coil (COILS) and a transposable-element Pfam family; the GO and
pathway cross-references of a kept match are dropped (the annotator reads none). Every value kept is InterProScan's. The
run's two release keys are kept. The same input gives the same bytes. README.md says why each protein is kept.

Two files: ``interproscan.json`` (:data:`KEEP`, T779's first commit: the four signatures of CDD and PANTHER) keeps the matches of the
list as that commit left it (its first :data:`FIRST_LIST_ENTRIES` rows), so it does not change when the list grows;
``interproscan.groups.json`` (``--groups``, :data:`KEEP_GROUPS`, T779's third and fourth commits: the mined TF families and superfamilies and the
AflR region the user took) keeps the matches of the whole list. Each also keeps the one signature its test shows is not a TF call (the F-box cd09917 in
the first, the BTB domain cd18186 in the second). A third, ``interproscan.subfamilies.json`` (``--subfamilies``, :data:`KEEP_SUBFAMILIES`, card
T816), keeps the matches of the whole list for a protein whose only match of the list is through a subfamily of IPR013087, the valid entry
that stands for the workbook's obsolete IPR007087.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from funsuite_bgc_np.bgc_annotate.tf import COILS_LIBRARY, FUNGAL_SPECIFIC_DOMAINS, load_te_domains, load_tf_list

#: (sample, MD5 of the sequence): what each one shows is in README.md.
KEEP: tuple[tuple[str, str], ...] = (
    ("SSB000034.1", "3704C16CFD55A78D09943B0335230CFF"),  # cd14688 alone
    ("SSB000568.1", "8381950183479F1CCA737C5BD71B3D9B"),  # cd14686 alone
    ("SSB000369.1", "164F0B16040C906EC87B9CF7F10F674A"),  # cd14686 beside IPR004827 / PF00170
    ("SSB000322.1", "A043579A5758BCFA4BCE6E7290A2CD28"),  # cd12148 alone
    ("SSB000145.1", "2CB39184A233C47B32510EE760406F9C"),  # PTHR47785 alone
    ("SSB000318.1", "0CC09567C4B1CBFEF091EA4149B19F10"),  # PTHR47785 and cd12148, no bZIP, no Zn(2)Cys(6)
    ("SSB000331.1", "9B63B2BAADAFA55FAFB0B45B0368D104"),  # Zn(2)Cys(6) (IPR001138, PF00172) and cd12148
    ("SSB0005206.1", "1F2765AAEB769725D9B043E9D02B6C3A"),  # cd09917 (F-box) alone: no TF call
)
#: The list's first rows: the PI's 189 and the four signatures of T779's first commit.
FIRST_LIST_ENTRIES = 193
#: (sample, MD5): the genes of the mined groups (README.md).
KEEP_GROUPS: tuple[tuple[str, str], ...] = (
    ("SSB002298.1", "CFCA659C74DC81F5B9F0BB81A28D73AE"),  # group A: IPR039355 / PTHR10071 (GATA transcription factor family) alone
    ("SSB000034.1", "58BC6A77431F239D35A6EAC09E82FCA6"),  # Zn(2)Cys(6) (IPR001138, PF00172) beside the superfamily IPR036864: still a Zn(2)Cys(6)-only call
    ("SSB000621.1", "19BF03B63D9B629948C2A041D05A94D0"),  # group B: the Zn(2)Cys(6) superfamily IPR036864 alone
    ("SSB000508.1", "2DC8F505CF9A602FA1EF3E15CB9F55B7"),  # group B: the bZIP superfamily IPR046347 alone
    ("SSB000251.1", "75D7D46BD1855D7B96169098D4B403C6"),  # a rejected candidate: the BTB domain cd18186 alone is no TF call
    ("SSB0005258.1", "0E3E7C7C4522D2116749D2B9D3946BE0"),  # the AflR region (IPR013700, Pfam PF08493) alone
    ("SSB0005216.1", "CF39CC7A3817C039AFE5FEA7B7A2F65D"),  # Zn(2)Cys(6) and the AflR region: a DNA-binding family beside it
    ("SSB000142.1", "3E194804C9C3D1BD2C52DE5B8888AFF4"),  # cd14688 (bZIP) beside the bZIP superfamily IPR046347: the family label
)
#: (sample, MD5): a protein that matches the list only through subfamilies of a valid entry (card T816; README.md).
KEEP_SUBFAMILIES: tuple[tuple[str, str], ...] = (
    ("SSB000343.1", "18CB45C76AD8DF45A3061DE7713C43D0"),  # IPR059009 and IPR059095 (PF26177, PF26176), children of IPR013087; no signature of IPR013087 itself
)
DROPPED_KEYS = ("goXRefs", "pathwayXRefs")


def _wanted(match: dict, listed: set[str], extra: str) -> bool:
    signature = match.get("signature") or {}
    accession = signature.get("accession")
    entry = (signature.get("entry") or {}).get("accession")
    library = (signature.get("signatureLibraryRelease") or {}).get("library") or ""
    listed = listed | {extra}
    return bool(
        {accession, entry} & listed
        or accession in FUNGAL_SPECIFIC_DOMAINS
        or entry in FUNGAL_SPECIFIC_DOMAINS.values()
        or library.upper() == COILS_LIBRARY
        or (library.casefold() == "pfam" and accession in load_te_domains())
    )


def _strip(value):
    if isinstance(value, dict):
        return {key: _strip(item) for key, item in value.items() if key not in DROPPED_KEYS}
    if isinstance(value, list):
        return [_strip(item) for item in value]
    return value


def main(results: Path, out: Path, groups: bool = False, subfamilies: bool = False) -> None:
    kept, header = [], {}
    entries = load_tf_list() if groups or subfamilies else load_tf_list()[:FIRST_LIST_ENTRIES]
    listed = {accession for item in entries for accession in item.match_accessions}
    for sample, md5 in KEEP_SUBFAMILIES if subfamilies else KEEP_GROUPS if groups else KEEP:
        data = json.loads((results / sample / "d_step2_bgc_annotate" / "interproscan" / "interproscan.json").read_text(encoding="utf-8"))
        header = {key: value for key, value in data.items() if key != "results"}
        (result,) = [r for r in data["results"] if r["md5"] == md5]
        kept.append({**result, "matches": [_strip(m) for m in result["matches"] if _wanted(m, listed, "cd18186" if groups else "cd09917")]})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({**header, "results": kept}, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), "--groups" in sys.argv[3:], "--subfamilies" in sys.argv[3:])
