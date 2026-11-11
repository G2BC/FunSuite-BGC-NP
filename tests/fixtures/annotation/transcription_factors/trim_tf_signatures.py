"""Trim kept InterProScan 6 runs to the fixture of the CDD and PANTHER transcription-factor signatures (T779).

Usage (from the repository root, with the funsuite package importable)::

    python tests/fixtures/annotation/transcription_factors/trim_tf_signatures.py <results folder of the Starbase batch> \
        tests/fixtures/annotation/transcription_factors/signatures/interproscan.json

``<results folder>/<sample>/d_step2_bgc_annotate/interproscan/interproscan.json`` is the run BGC Annotate made for a curated
Starship (the 368-Starship batch of release v0.2.0, read only). The fixture keeps the proteins of :data:`KEEP` (a sample and
the MD5 InterProScan gave the sequence) and, of every kept result, the matches the annotator reads: a signature or InterPro
entry of the PI's list (``match_accessions``, which includes the four CDD and PANTHER signatures of card T779), a
fungal-specific transcription-factor domain, a coiled coil (COILS) and a transposable-element Pfam family; the GO and
pathway cross-references of a kept match are dropped (the annotator reads none). Every value kept is InterProScan's. The
run's two release keys are kept. The same input gives the same bytes. README.md says why each protein is kept.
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
DROPPED_KEYS = ("goXRefs", "pathwayXRefs")


def _wanted(match: dict) -> bool:
    signature = match.get("signature") or {}
    accession = signature.get("accession")
    entry = (signature.get("entry") or {}).get("accession")
    library = (signature.get("signatureLibraryRelease") or {}).get("library") or ""
    listed = {accession for item in load_tf_list() for accession in item.match_accessions} | {"cd09917"}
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


def main(results: Path, out: Path) -> None:
    kept, header = [], {}
    for sample, md5 in KEEP:
        data = json.loads((results / sample / "d_step2_bgc_annotate" / "interproscan" / "interproscan.json").read_text(encoding="utf-8"))
        header = {key: value for key, value in data.items() if key != "results"}
        (result,) = [r for r in data["results"] if r["md5"] == md5]
        kept.append({**result, "matches": [_strip(m) for m in result["matches"] if _wanted(m)]})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({**header, "results": kept}, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
