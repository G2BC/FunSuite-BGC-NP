"""antiSMASH outputs for the tests of CASSIS once per anchor gene (T260, decision 35).

``cassis.pl``'s anchor filter reads two things of an antiSMASH JSON report: the CDS features whose ``gene_kind`` is
``biosynthetic`` (antiSMASH's core genes, the anchors its own CASSIS seeds) and the CASSIS module's ``subregions`` of
the records CASSIS analysed, with the areas that list the predictions antiSMASH kept. :func:`antismash_report` writes a
report with exactly those keys, in the layout antiSMASH 8.0.4 serialises them (``feature_to_json``: one-element list
qualifiers, ``[<start>:<end>](<strand>)`` locations with a 0-based start and an exclusive end).

:func:`real_chr6_report` is the real one: T259's trimmed fixture of the ``full``-profile run on Af293 chromosome 6
(``tests/fixtures/antismash_cassis/NC_007199.1.json``: areas and the CASSIS module, no features) with the ten core
genes of the same run put back as CDS features. Those ten are what ``jq`` reads from the untrimmed report of that run
(T258; ``.records[0].features[] | select(.type=="CDS" and .qualifiers.gene_kind[0]=="biosynthetic")``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent / "fixtures"
#: T259's trimmed real report of antiSMASH 8.0.4 (profile `full`) on NC_007199.1.
CHR6_CASSIS_REPORT = FIXTURES / "antismash_cassis" / "NC_007199.1.json"
#: The core genes (`gene_kind` biosynthetic) of that run, in record order: CASSIS's ten anchors.
CHR6_CORE_GENES = (
    "AFUA_6G00460",
    "AFUA_6G03480",
    "AFUA_6G08560",
    "AFUA_6G09610",
    "AFUA_6G09660",
    "AFUA_6G09770",
    "AFUA_6G12050",
    "AFUA_6G12080",
    "AFUA_6G13930",
    "AFUA_6G13950",
)
#: The other identifiers that run gives one core gene (gliP), to match an anchor named by them.
CHR6_OTHER_IDS = {"AFUA_6G09660": {"gene": "gliP", "protein_id": "XP_750855.1"}}
#: The anchors the real SMIPS run of the 2026-09-30 demo listed for cassis.pl on the same chromosome
#: (`results-full/NC_007199.1/smips/NC_007199.1_smips_anchors.txt`).
CHR6_SMIPS_ANCHORS = (
    "AFUA_6G03480",
    "AFUA_6G07240",
    "AFUA_6G08560",
    "AFUA_6G09610",
    "AFUA_6G09660",
    "AFUA_6G12050",
    "AFUA_6G12080",
    "AFUA_6G13930",
    "AFUA_6G13980",
)


def cds_feature(locus_tag: str | None, start0: int, end0: int, *, core: bool = False, **qualifiers: str) -> dict[str, Any]:
    """A CDS as antiSMASH serialises it; ``core`` gives it ``gene_kind`` ``biosynthetic``."""
    quals: dict[str, list[str]] = {key: [value] for key, value in qualifiers.items()}
    if locus_tag is not None:
        quals["locus_tag"] = [locus_tag]
    if core:
        quals["gene_kind"] = ["biosynthetic"]
    return {"location": f"[{start0}:{end0}](+)", "type": "CDS", "id": locus_tag or "cds", "qualifiers": quals}


def cassis_subregion(
    anchor: str, start0: int, end0: int, left: str, right: str, *, best: bool = True, number: int = 1, **extra: Any
) -> dict[str, Any]:
    """One prediction of antiSMASH's CASSIS module (``create_subregions``), its qualifiers as one-element lists."""
    qualifiers: dict[str, list[Any]] = {
        "aStool": ["cassis"],
        "label": [anchor],
        "gene_left": [left],
        "gene_right": [right],
        "motif_left": [extra.pop("motif_left", "+03_-04")],
        "motif_right": [extra.pop("motif_right", "+03_-04")],
        "motif_score": [extra.pop("motif_score", "1.2e+01")],
        "abundance": [extra.pop("abundance", 30)],
        "note": [
            f"best prediction (most abundant) for anchor gene {anchor}"
            if best
            else f"alternative prediction ({number}) for anchor gene {anchor}"
        ],
    }
    qualifiers.update({key: [value] for key, value in extra.items()})
    return {"location": f"[{start0}:{end0}](+)", "type": "subregion", "id": anchor, "qualifiers": qualifiers}


def cassis_record(
    record_id: str,
    features: list[dict[str, Any]],
    subregions: list[dict[str, Any]] | None = None,
    *,
    kept: list[tuple[int, int, str]] | None = None,
    cassis: bool = True,
) -> dict[str, Any]:
    """A record of an antiSMASH report. ``cassis`` False leaves the CASSIS module out (a run without ``--cassis``);
    ``kept`` lists the ``(start0, end0, anchor)`` one area lists as antiSMASH's kept subregions."""
    modules: dict[str, Any] = {}
    if cassis:
        modules["antismash.detection.cassis"] = {
            "record_id": record_id,
            "subregions": list(subregions or []),
            "promoters": [],
            "max_percentage": 14.0,
            "max_gap_length": 2,
        }
    areas = []
    if kept:
        areas.append(
            {
                "start": min(start for start, _end, _anchor in kept),
                "end": max(end for _start, end, _anchor in kept),
                "products": ["isocyanide"],
                "subregions": [
                    {"start": start, "end": end, "label": anchor, "tool": "cassis"} for start, end, anchor in kept
                ],
            }
        )
    return {"id": record_id, "features": features, "areas": areas, "modules": modules}


def antismash_report(directory: Path, records: list[dict[str, Any]], *, name: str = "sample", version: str = "8.0.4") -> Path:
    """Write ``<directory>/<name>.json``, an antiSMASH report holding ``records``; return the directory."""
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{name}.json").write_text(json.dumps({"version": version, "records": records}), encoding="utf-8")
    return directory


def real_chr6_report(directory: Path) -> Path:
    """T259's real chromosome 6 report with its ten core genes as CDS features, written to ``directory``."""
    data = json.loads(CHR6_CASSIS_REPORT.read_text(encoding="utf-8"))
    record = data["records"][0]
    record["features"] = [cds_feature(tag, 0, 1, core=True, **CHR6_OTHER_IDS.get(tag, {})) for tag in CHR6_CORE_GENES] + [
        # The two SMIPS anchors antiSMASH did not call core genes, as that run wrote them.
        cds_feature("AFUA_6G07240", 0, 1, protein_id="XP_750617.1"),
        cds_feature("AFUA_6G13980", 0, 1, gene="pyr6", protein_id="XP_751272.2", gene_kind="biosynthetic-additional"),
    ]
    directory.mkdir(parents=True, exist_ok=True)
    (directory / CHR6_CASSIS_REPORT.name).write_text(json.dumps(data), encoding="utf-8")
    return directory
