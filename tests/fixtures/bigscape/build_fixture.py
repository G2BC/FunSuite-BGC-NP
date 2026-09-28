"""Rebuild tests/fixtures/bigscape from real BiG-SCAPE 2.0.3 runs (see README.md).

Needs the funsuite-bgc-np env (big_scape 2.0.3 + Pfam-A.hmm), the git-ignored antiSMASH
results of GCF_000002655.1 and GCA_014839625.1 under results/, and the Af293 assembly
under data/genomes/GCF_000002655.1/. Usage:

    python tests/fixtures/bigscape/build_fixture.py <scratch work dir>
"""

from __future__ import annotations

import shutil
import sqlite3
import sys
from pathlib import Path

from Bio import SeqIO

from funsuite_bgc_np.bigscape import run_bigscape, stage_predicted_bgcs
from funsuite_bgc_np.consolidation.parsers.base import RawBGC

FIXTURE = Path(__file__).resolve().parent
REPO = FIXTURE.parents[2]

REGIONS = [  # (sample, antiSMASH record, region number)
    ("GCF_000002655.1", "NC_007197.1", 2),  # isocyanide, A. fumigatus Af293
    ("GCA_014839625.1", "WIWV01000194.1", 1),  # isocyanide, P. ucsense
    ("GCF_000002655.1", "NC_007198.1", 4),  # isocyanide, xanthocillin locus (AFUA_5G02660)
    ("GCA_014839625.1", "WIWV01000053.1", 1),  # isocyanide
    ("GCF_000002655.1", "NC_007194.1", 4),  # terpene-precursor
    ("GCA_014839625.1", "WIWV01000232.1", 1),  # terpene-precursor
]


def main(work: Path) -> None:
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    raw = []
    for sample, record, n in REGIONS:
        gbk = REPO / "results" / sample / "antismash" / f"{record}.region{n:03d}.gbk"
        rec = SeqIO.read(gbk, "genbank")
        comment = rec.annotations["structured_comment"]["antiSMASH-Data"]
        region = next(f for f in rec.features if f.type == "region")
        raw.append(
            RawBGC(
                tool_name="antiSMASH_8",
                original_id=f"region{n:03d}",
                scaffold=record,
                start=int(comment["Orig. start"]) + 1,  # antiSMASH writes it 0-based
                end=int(comment["Orig. end"]),
                raw_class=", ".join(region.qualifiers["product"]),
                gbk_path=gbk,
            )
        )
    # A non-antiSMASH candidate: the assembly slice of the xanthocillin locus (no gbk_path).
    chrom5 = next(
        r
        for r in SeqIO.parse(REPO / "data/genomes/GCF_000002655.1/GCF_000002655.1.gbff", "genbank")
        if r.id == "NC_007198.1"
    )
    xan = raw[2]
    raw.append(
        RawBGC(
            tool_name="assembly_slice",
            original_id=f"{xan.start}_{xan.end}",
            scaffold="NC_007198.1",
            start=xan.start,
            end=xan.end,
            raw_class="other",
        )
    )

    staged = stage_predicted_bgcs(raw, {"NC_007198.1": chrom5}, work / "predicted_bgcs").files
    subset = work / "predicted_bgcs_subset"
    subset.mkdir()
    for p in staged:
        if "WIWV01000232.1" not in p.name:
            shutil.copy(p, subset / p.name)

    out = work / "bigscape"
    for kwargs in (
        {"input_dir": work / "predicted_bgcs", "cutoff": 0.3, "label": "funsuite_candidates"},
        {"input_dir": work / "predicted_bgcs", "cutoff": 0.7, "label": "funsuite_candidates"},
        {"input_dir": work / "predicted_bgcs", "cutoff": 0.3, "label": "funsuite_candidates"},  # cache hit
        {"input_dir": work / "predicted_bgcs", "cutoff": 0.3, "label": "funsuite_mix", "classify": "none", "mix": True},
        {"input_dir": subset, "cutoff": 0.3, "label": "funsuite_candidates"},  # other inputs: new run
    ):
        run = run_bigscape(output_dir=out, cores=8, **kwargs)
        print(f"{run.run_label} c{run.cutoff} classify={run.classify} mix={run.mix} reused={run.reused}")

    # Keep the database and each bin's clustering/network files; drop HTML, logs, manifests.
    shutil.rmtree(FIXTURE / "output_files", ignore_errors=True)
    for f in sorted((out / "output_files").glob("*/*/*")):
        if f.name.endswith(".network") or "_clustering_" in f.name:
            dest = FIXTURE / f.relative_to(out)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(f, dest)
    db = FIXTURE / "bigscape.db"
    shutil.copy(out / "bigscape.db", db)
    # gbk.path holds the absolute scratch path of each input; keep only predicted_bgcs/<file>.
    with sqlite3.connect(db) as conn:
        for gbk_id, path in conn.execute("SELECT id, path FROM gbk").fetchall():
            conn.execute("UPDATE gbk SET path = ? WHERE id = ?", (f"predicted_bgcs/{Path(path).name}", gbk_id))
    with sqlite3.connect(db) as conn:
        conn.execute("VACUUM")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
