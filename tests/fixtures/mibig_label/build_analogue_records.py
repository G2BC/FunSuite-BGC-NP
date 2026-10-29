"""Build ``web/src/tests/mibigAnalogue.records.json`` from the datasets the server serves for two real *A. fumigatus* Af293 trees (T524).

    python build_analogue_records.py <GET /api/results body, KnownClusterBlast on MIBiG 4.0> <the same, KnownClusterBlast on MIBiG 5.0rc1> <out dir>

Both trees are the Af293 consolidation of the T473 / T503 code (61 BGCs after the split) with a BGC Annotate run on the cached rows of every default
annotator; they differ in the reference set of antiSMASH's KnownClusterBlast, which is the one thing that decides whether the gliotoxin BGC's top hit
is the two-gene sesterfisherol reference (4.0, a weak hit) or gliotoxin itself (5.0rc1, built by ``funsuite setup --tools kcb_mibig5``). BGC Annotate's
``mibig_analogue`` is the pipeline's own in both. Each BGC is kept as the dataset carries it (``mibig_top_hit`` without its pairs,
``funbgcs_similar_bgc``, ``annotation`` without its BGC-level rows) with the report's ``metadata.mibig_blast``. Nothing is typed by hand; the
scenarios no real tree holds (a summary written before the analogue, a run with no annotator, an analogue the run did not assess) are DERIVED in
``web/src/tests/mibigAnalogue.test.mjs`` from these.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def trim(bgc: dict) -> dict:
    hit = bgc.get("mibig_top_hit")
    annotation = bgc.get("annotation")
    return {
        "consolidated_id": bgc["consolidated_id"],
        "split_from": bgc.get("split_from"),
        "mibig_top_hit": ({k: v for k, v in hit.items() if k != "synteny_genes"} if hit else hit),
        "funbgcs_similar_bgc": bgc.get("funbgcs_similar_bgc"),
        "annotation": ({k: v for k, v in annotation.items() if k != "context_rows"} if annotation else annotation),
    }


def analogue(bgc: dict) -> dict:
    return (bgc.get("annotation") or {}).get("mibig_analogue") or {}


def pick(bgcs: list[dict], prefix: str) -> dict:
    return next(b for b in bgcs if b["consolidated_id"].startswith(prefix))


def main(dataset4: Path, dataset5: Path, out: Path) -> None:
    r4 = json.loads(dataset4.read_text(encoding="utf-8"))
    r5 = json.loads(dataset5.read_text(encoding="utf-8"))
    b4, b5 = r4["bgcs"], r5["bgcs"]
    scenarios = {
        # KnownClusterBlast on MIBiG 4.0
        "gliotoxin_4": pick(b4, "BGC_044a_"),  # top hit: the two-gene sesterfisherol-type reference, weak; analogue: the fungal 5.0rc1 entry BGC0003307, Af293's own cluster
        "entry_no_hit_4": pick(b4, "BGC_047b_"),  # no KnownClusterBlast hit; analogue: the fungal 5.0rc1 entry fumionoceroid C
        "entry_over_hit_4": pick(b4, "BGC_047a_"),  # top hit: hancockinone A (may name the BGC, 83 %); analogue: neosartoricin B (entry, 100 %)
        "kcb_chosen_4": pick(b4, "BGC_045_"),  # fumiquinazoline A: KnownClusterBlast is both the top hit and the analogue
        "weak_4": next(b for b in b4 if (b.get("mibig_top_hit") or {}).get("label_eligible") is False and analogue(b).get("status") == "none_eligible"),
        "no_hit_4": next(b for b in b4 if not b.get("mibig_top_hit") and analogue(b).get("status") == "none_eligible"),
        # KnownClusterBlast on MIBiG 5.0rc1
        "gliotoxin_5": pick(b5, "BGC_044a_"),  # KnownClusterBlast names gliotoxin (BGC0003307.1); the entry BGC0003307 is an alternative
        "entry_over_hit_5": pick(b5, "BGC_002b_"),  # top hit BGC0003248.1 (may name the BGC); analogue: nidulanin A (entry, 75 %)
    }
    sources = {"4.0": b4, "5.0rc1": b5}

    def counts(bgcs: list[dict]) -> dict:
        return {
            "bgcs": len(bgcs),
            "analogue_status": {s: sum(1 for b in bgcs if analogue(b).get("status") == s) for s in ("chosen", "none_eligible", "not_assessed")},
            "chosen_by_source": {s: sum(1 for b in bgcs if analogue(b).get("status") == "chosen" and analogue(b)["analogue"]["source"] == s) for s in ("knownclusterblast", "reference_homology")},
        }

    result = {
        "source": "Af293 (GCF_000002655.1): consolidation of the T473 / T503 code, BGC Annotate on the cached rows (T524); '_4' on KnownClusterBlast against MIBiG 4.0, '_5' against MIBiG 5.0rc1",
        "metadata_4": {"mibig_blast": r4["metadata"].get("mibig_blast")},
        "metadata_5": {"mibig_blast": r5["metadata"].get("mibig_blast")},
        "counts": {name: counts(bgcs) for name, bgcs in sources.items()},
        **{name: trim(bgc) for name, bgc in scenarios.items()},
    }
    (out / "mibigAnalogue.records.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result["counts"]), {k: v["consolidated_id"] for k, v in result.items() if isinstance(v, dict) and "consolidated_id" in v})


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
