"""Tests for the antiSMASH KnownClusterBlast scoring port in ``mibig_blast.py``.

``tests/fixtures/mibig/`` holds real data (see its README): DIAMOND output for the
gliotoxin region of *A. fumigatus* Af293 against the KnownClusterBlast 4.0 database, the
``clusters.txt`` rows that output looks up, and antiSMASH 8.0.4's own ranking of the same
region. The differential tests (integration tier) also run antiSMASH's scoring functions
themselves, with the interpreter of the ``funsuite-antismash`` environment (antiSMASH is not
installed in the root environment; ``FUNSUITE_ANTISMASH_ENV`` names it).
"""

from __future__ import annotations

import hashlib
import importlib.util
import itertools
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import pytest
from Bio.Seq import Seq
from Bio import SeqIO
from Bio.SeqFeature import CompoundLocation, FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.consolidation.merger import RawBGC
from funsuite_bgc_np.consolidation.models import validate_method_label
from funsuite_bgc_np.consolidation.parsers.antismash import AntiSMASHParser
from funsuite_bgc_np.consolidation.parsers.funbgcex import FunBGCeXParser
from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.mibig_blast import (
    KCB_COUNT_FIELDS,
    KCB_METHOD,
    KCB_RECORD_FORMAT,
    KcbBgcCounts,
    annotate_raw_bgcs_with_mibig,
    bgc_query_key,
    collect_bgc_cds_proteins,
    describe_mibig_search,
    diamond_command,
    extract_bgc_cds_proteins,
    find_mibig_database,
    kcb_data_version,
    kcb_pair_record,
    parse_blast_tabular,
    parse_kcb_subject,
    parse_mibig_clusters_txt,
    reference_strand,
    run_diamond_search,
    score_knownclusterblast_hits,
)

FIXTURES = Path(__file__).parent / "fixtures"
MIBIG_FIXTURES = FIXTURES / "mibig"
SCORE_KEYS = (
    "accession",
    "cluster_label",
    "hits",
    "core_gene_hits",
    "core_bonus",
    "synteny_score",
    "blast_score",
    "similarity",
)


def _hit(query: str, subject: str, pident: float, length: int, bitscore: float = 100.0) -> dict:
    return {
        "qseqid": query,
        "sseqid": subject,
        "pident": pident,
        "length": length,
        "evalue": 1e-30,
        "bitscore": bitscore,
    }


PROTEIN = "MTESTPROTEINSEQUENCELONG12345"
#: The length of each synthetic CDS that :func:`_assembly` lays on its scaffold.
GENE_BP = 90


def _assembly(
    *runs: tuple[int, Sequence[str]], proteins: Mapping[str, str | None] | None = None, scaffold: str = "scaffold_1"
) -> dict[str, SeqRecord]:
    """A one-record assembly whose CDS carry their proteins as a genome GenBank does (T366).

    It is where ``collect_bgc_cds_proteins`` reads the proteins of a BGC that has no region GenBank
    of its own (every tool but antiSMASH): a parser's ``RawBGC.gene_annotations`` carry gene roles,
    never a protein. Each run is ``(start, genes)``: one CDS of :data:`GENE_BP` per gene, end to end
    from the 1-based ``start``, named by ``/locus_tag`` and carrying ``/translation`` ``PROTEIN + gene``
    or ``proteins[gene]`` (``""`` writes an empty ``/translation``, ``None`` none). The sequence holds
    stop codons only, so a CDS without a ``/translation`` has none to derive either.
    """
    chosen = proteins or {}
    features: list[SeqFeature] = []
    last = 0
    for start, genes in runs:
        for offset, gene in enumerate(genes):
            first = start - 1 + offset * GENE_BP
            protein = chosen.get(gene, PROTEIN + gene)
            qualifiers = {"locus_tag": [gene], **({"translation": [protein]} if protein is not None else {})}
            features.append(SeqFeature(FeatureLocation(first, first + GENE_BP, strand=1), type="CDS", qualifiers=qualifiers))
            last = max(last, first + GENE_BP)
    record = SeqRecord(Seq("TAA" * (last // 3 + 1)), id=scaffold)
    record.features = features
    return {scaffold: record}


def _assembly_of(bgcs: Iterable[RawBGC], proteins: Mapping[str, str | None] | None = None) -> dict[str, SeqRecord]:
    """:func:`_assembly` holding the CDS of each BGC's ``all_genes``, laid from its ``start``."""
    return _assembly(*((bgc.start, bgc.all_genes) for bgc in bgcs if bgc.all_genes), proteins=proteins)


def _region_genbank(path: Path, *genes: str) -> Path:
    """A region GenBank as antiSMASH writes one per region: one CDS per gene with its ``/translation``."""
    record = SeqRecord(Seq("TAA" * (len(genes) * GENE_BP // 3)), id="region", name="region", annotations={"molecule_type": "DNA"})
    record.features = [
        SeqFeature(
            FeatureLocation(i * GENE_BP, (i + 1) * GENE_BP, strand=1),
            type="CDS",
            qualifiers={"locus_tag": [gene], "translation": [PROTEIN + gene]},
        )
        for i, gene in enumerate(genes)
    ]
    SeqIO.write(record, path, "genbank")
    return path


@pytest.fixture(scope="module")
def gliotoxin_inputs() -> dict:
    """Queries, core genes and DIAMOND hits of the real gliotoxin region fixture."""
    region = AntiSMASHParser().parse(FIXTURES / "antismash", "fixture")[0]
    queries = extract_bgc_cds_proteins("gliotoxin", region)
    return {
        "region": region,
        "lengths": {qid: len(seq) for qid, seq in queries},
        "core_genes": {"gliotoxin": set(region.core_genes)},
        "hits": parse_blast_tabular(MIBIG_FIXTURES / "gliotoxin_region_diamond.m8"),
        "clusters": parse_mibig_clusters_txt(MIBIG_FIXTURES / "clusters.txt"),
        "expected": json.loads(
            (MIBIG_FIXTURES / "gliotoxin_region_antismash_kcb.json").read_text(encoding="utf-8")
        ),
    }


@pytest.fixture
def sample_clusters_txt(tmp_path: Path) -> Path:
    clusters_file = tmp_path / "clusters.txt"
    # Columns: accession, description, cluster_label, type, tags (locus tags), proteins.
    clusters_file.write_text(
        "BGC0000001.5\tAflatoxin\tc1\tPKS\tprotA;protB;protC;protD\tP1.1;P2.1;P3.1;P4.1\n"
        "BGC0000002.5\tPenicillin\tc1\tNRP\tprotP1;protP2;protP3\tQ1.1;Q2.1;Q3.1;\n"
    )
    return clusters_file


class TestClustersAndSubjects:
    def test_parse_real_clusters_txt(self):
        clusters = parse_mibig_clusters_txt(MIBIG_FIXTURES / "clusters.txt")
        ref = clusters["BGC0002162.3_c1"]
        assert ref.accession == "BGC0002162.3"
        assert ref.cluster_label == "c1"
        assert ref.cluster_type == "terpene"
        # Column 5 holds the reference locus tags DIAMOND subjects name; column 6 the protein ids.
        assert ref.tags == ["NFIA_055490", "NFIA_055500"]
        assert ref.proteins == ["EAW16200.1", "EAW16201.1"]
        assert "BGC0002162.3" not in clusters

    def test_trailing_empty_protein_is_dropped_as_upstream(self, sample_clusters_txt: Path):
        clusters = parse_mibig_clusters_txt(sample_clusters_txt)
        assert clusters["BGC0000002.5_c1"].proteins == ["Q1.1", "Q2.1", "Q3.1"]
        assert clusters["BGC0000001.5_c1"].tags == ["protA", "protB", "protC", "protD"]

    def test_malformed_row_fails_loudly(self, tmp_path: Path):
        bad = tmp_path / "clusters.txt"
        bad.write_text("BGC0000001.5\tAflatoxin\tc1\n")
        with pytest.raises(ValueError, match="6 tab-separated columns"):
            parse_mibig_clusters_txt(bad)

    def test_subject_layouts(self):
        plain = parse_kcb_subject(
            _hit("b___q", "BGC0000001.5|c1|1-1083|+|AEK75490.1|methyltransferase|AEK75490.1", 82.5, 50, 99.5),
            100,
        )
        assert (plain.name, plain.genecluster, plain.annotation) == (
            "AEK75490.1",
            "BGC0000001.5_c1",
            "methyltransferase",
        )
        assert (plain.perc_ident, plain.blastscore, plain.perc_coverage) == (83, 100, 50.0)
        # The subject id's `start-end|strand` fields, as antiSMASH's `parse_subject` reads them (T164).
        assert (plain.start, plain.end, plain.strand) == (1, 1083, "+")

        linearised = parse_kcb_subject(
            _hit("b___q", "BGC0000009.1|c1|10-20|+|linearised5-20|tagL|annot|nameL", 50, 50), 100
        )
        assert (linearised.name, linearised.annotation, linearised.locus_tag) == ("tagL", "annot", "nameL")
        assert (linearised.start, linearised.end, linearised.strand) == (10, 20, "+")

        untagged = parse_kcb_subject(
            _hit("b___q", "BGC0000009.1|c1|10-20|+|no_locus_tag|annot|nameN", 50, 50), 100
        )
        assert untagged.name == "nameN"


class TestScoring:
    def test_real_region_equals_antismash_ranking(self, gliotoxin_inputs: dict):
        """Real DIAMOND hits → the ranking antiSMASH 8.0.4 itself reported for this region."""
        expected = gliotoxin_inputs["expected"]
        ranked = score_knownclusterblast_hits(
            gliotoxin_inputs["hits"],
            gliotoxin_inputs["clusters"],
            gliotoxin_inputs["lengths"],
            gliotoxin_inputs["core_genes"],
            data_version="4.0",
        )["gliotoxin"]

        assert len(ranked) == expected["total_hits"] == 10
        assert [tuple(h[k] for k in SCORE_KEYS) for h in ranked] == [
            tuple(h[k] for k in SCORE_KEYS) for h in expected["ranking"]
        ]
        assert [[(p["source_locus"], p["target_locus"]) for p in h["synteny_genes"]] for h in ranked] == [
            [(query, subject) for query, _index, subject in h["pairings"]] for h in expected["ranking"]
        ]
        # T164: the reference gene's position and strand of every pair of every ranked reference equal what
        # antiSMASH 8.0.4 itself recorded for the pair (`pairings[].subject.start/end/strand`), with its
        # `"+"` / `"-"` written as 1 / -1 and the positions untouched.
        assert [
            [(p["target_start"], p["target_end"], p["target_strand"]) for p in h["synteny_genes"]] for h in ranked
        ] == [
            [(s["start"], s["end"], {"+": 1, "-": -1}[s["strand"]]) for s in h["subject_positions"]]
            for h in expected["ranking"]
        ]
        assert sum(len(h["synteny_genes"]) for h in ranked) == sum(len(h["subject_positions"]) for h in expected["ranking"]) == 27
        top = ranked[0]
        assert top["score"] == top["hits"] + top["core_bonus"] + top["core_gene_hits"] + top["synteny_score"]
        assert top["method"] == KCB_METHOD
        assert top["data_version"] == "4.0"


    def test_every_hit_records_the_size_of_its_reference_cluster(self, gliotoxin_inputs: dict):
        """T479: ``ref_genes_total`` is ``len(tags)`` of ``clusters.txt``, the denominator of KnownClusterBlast's similarity,
        which no pairing records; the one-to-one similarity and the label eligibility need it (record format 3)."""
        from funsuite_bgc_np.mibig_blast import KCB_RECORD_FORMAT

        ranked = score_knownclusterblast_hits(
            gliotoxin_inputs["hits"], gliotoxin_inputs["clusters"], gliotoxin_inputs["lengths"], gliotoxin_inputs["core_genes"],
            data_version="4.0",
        )["gliotoxin"]
        clusters = gliotoxin_inputs["clusters"]
        assert KCB_RECORD_FORMAT == 3
        assert [h["ref_genes_total"] for h in ranked] == [len(clusters[f"{h['accession']}_{h['cluster_label']}"].tags) for h in ranked]
        assert all(h["ref_genes_total"] >= 1 for h in ranked)
    def test_scorer_and_antismash_parser_emit_the_same_record(self, gliotoxin_inputs: dict):
        ranked = score_knownclusterblast_hits(
            gliotoxin_inputs["hits"],
            gliotoxin_inputs["clusters"],
            gliotoxin_inputs["lengths"],
            gliotoxin_inputs["core_genes"],
            data_version="4.0",
        )["gliotoxin"]
        from_antismash = dict(gliotoxin_inputs["region"].mibig_top_hit)
        assert from_antismash.pop("method") == "upstream:antiSMASH@8.0.4"
        ours = dict(ranked[0])
        assert ours.pop("method") == KCB_METHOD
        assert ours == from_antismash

    def test_reference_strand_is_converted_once_and_never_guessed(self):
        """T164: upstream spells the strand `+` / `-`; the report holds 1 / -1, and `None` for anything else."""
        assert (reference_strand("+"), reference_strand("-")) == (1, -1)
        for unknown in (None, "", "?", ".", 1, -1, 0, "1", "+1", b"+"):
            assert reference_strand(unknown) is None, unknown

    def test_pair_record_carries_upstream_positions_and_none_where_upstream_gave_none(self):
        assert kcb_pair_record("G1", "R1", 83, 10, 20, "-") == {
            "source_locus": "G1",
            "target_locus": "R1",
            "identity": 83,
            "target_start": 10,
            "target_end": 20,
            "target_strand": -1,
        }
        unread = kcb_pair_record("G1", "R1", 83, "10", None, "x")
        assert (unread["target_start"], unread["target_end"], unread["target_strand"]) == (None, None, None)
        assert kcb_pair_record("G1", "R1", 83, True, False, "+")["target_start"] is None, "a bool is not a position"

    def test_a_pair_scored_here_takes_its_position_from_the_subject_id(self, sample_clusters_txt: Path):
        """The positions of a pair come from the `start-end|strand` of the DIAMOND subject id: two hits to
        two genes of one reference, one on each strand."""
        clusters = parse_mibig_clusters_txt(sample_clusters_txt)
        hits = [
            _hit("b___g1", "BGC0000001.5|c1|1-1083|+|protA|annot|protA", 90, 100, 200),
            _hit("b___g2", "BGC0000001.5|c1|1500-2999|-|protB|annot|protB", 80, 100, 150),
        ]
        ranked = score_knownclusterblast_hits(hits, clusters, {"b___g1": 100, "b___g2": 100})["b"]
        (pairs,) = [h["synteny_genes"] for h in ranked if h["accession"] == "BGC0000001.5"]
        assert [(p["source_locus"], p["target_locus"], p["target_start"], p["target_end"], p["target_strand"]) for p in pairs] == [
            ("g1", "protA", 1, 1083, 1),
            ("g2", "protB", 1500, 2999, -1),
        ]

    def test_method_label_follows_the_vocabulary(self):
        assert validate_method_label(KCB_METHOD) == "upstream:antismash-kcb-algorithm@8.0.4"

    def test_thresholds_are_exclusive_on_rounded_values(self, sample_clusters_txt: Path):
        clusters = parse_mibig_clusters_txt(sample_clusters_txt)
        ref = "BGC0000001.5|c1|1-100|+|{0}|annot|{0}"
        lengths = {"b___g1": 100, "b___g2": 100}

        def ranked(pident_a: float, length_b: int) -> list:
            hits = [_hit("b___g1", ref.format("protA"), pident_a, 100), _hit("b___g2", ref.format("protB"), 90, length_b)]
            return score_knownclusterblast_hits(hits, clusters, lengths).get("b", [])

        assert ranked(45.5, 41)  # rounds to 46 > 45; 41 % > 40 %
        assert not ranked(45.4, 41)  # rounds to 45, not > 45: one hit left
        assert not ranked(90, 40)  # coverage exactly 40 %, not > 40

    def test_first_diamond_row_of_a_pair_wins_before_filtering(self, sample_clusters_txt: Path):
        clusters = parse_mibig_clusters_txt(sample_clusters_txt)
        subject_a = "BGC0000001.5|c1|1-100|+|protA|annot|protA"
        subject_b = "BGC0000001.5|c1|1-100|+|protB|annot|protB"
        lengths = {"b___g1": 100, "b___g2": 100}
        failing_first = [
            _hit("b___g1", subject_a, 30, 100),
            _hit("b___g1", subject_a, 90, 100),
            _hit("b___g2", subject_b, 90, 100),
        ]
        assert not score_knownclusterblast_hits(failing_first, clusters, lengths)

    def test_single_protein_reference_needs_one_hit_others_two_subjects(self, tmp_path: Path):
        clusters_file = tmp_path / "clusters.txt"
        clusters_file.write_text(
            "BGC0000010.1\tsingle\tc1\tNRPS\ts1\tS1.1\n"
            "BGC0000011.1\tsame subject twice\tc1\tPKS\ty1;y2\tY1.1;Y2.1\n"
        )
        clusters = parse_mibig_clusters_txt(clusters_file)
        hits = [
            _hit("b___g1", "BGC0000010.1|c1|1-9|+|s1|a|S1.1", 90, 100),
            _hit("b___g1", "BGC0000011.1|c1|1-9|+|y1|a|Y1.1", 90, 100),
            _hit("b___g2", "BGC0000011.1|c1|1-9|+|y1|a|Y1.1", 90, 100),
        ]
        ranked = score_knownclusterblast_hits(hits, clusters, {"b___g1": 100, "b___g2": 100})
        assert [h["accession"] for h in ranked["b"]] == ["BGC0000010.1"]
        assert ranked["b"][0]["similarity"] == 100

    def test_reference_missing_from_clusters_txt_fails_loudly(self, sample_clusters_txt: Path):
        clusters = parse_mibig_clusters_txt(sample_clusters_txt)
        hits = [_hit("b___g1", "BGC0009999.1|c1|1-9|+|z|a|z", 90, 100)]
        with pytest.raises(ValueError, match="different database versions"):
            score_knownclusterblast_hits(hits, clusters, {"b___g1": 100})


# Synthetic DIAMOND rows covering every branch of the upstream scoring: synteny with and
# without core genes, a single-protein reference, linearised and untagged subjects, an
# annotation containing '|', duplicate pairs, both threshold boundaries, a reference hit
# twice through one subject, and a second BGC whose query indices restart at 0.
EDGE_CLUSTERS = (
    "BGCA.1\tmulti\tc1\tPKS\ta1;a2;a3;a4\tPA1;PA2;PA3;PA4\n"
    "BGCS.1\tsingle\tc1\tNRPS\ts1\tPS1\n"
    "BGCL.1\tlinearised\tc1\tterpene\tl1;l2\tPL1;PL2\n"
    "BGCN.1\tuntagged\tc1\tRiPP\tn1;n2;n3\tPN1;PN2;PN3\n"
    "BGCD.1\tduplicates\tc1\tNRPS\td1;d2;d3\tPD1;PD2;PD3\n"
    "BGCX.1\tthresholds\tc1\tPKS\tx1;x2\tPX1;PX2\n"
    "BGCY.1\tone subject\tc1\tPKS\ty1;y2\tPY1;PY2\n"
)
EDGE_HITS = [
    ("r1", "q1", "BGCA.1|c1|1-9|+|a1|annot|PA1", 90, 100, 500),
    ("r1", "q1", "BGCS.1|c1|1-9|+|s1|annot|PS1", 60, 60, 120),
    ("r1", "q1", "BGCD.1|c1|1-9|+|d3|annot|PD3", 70, 90, 110),
    ("r1", "q1", "BGCY.1|c1|1-9|+|y1|annot|PY1", 70, 90, 110),
    ("r1", "q2", "BGCA.1|c1|1-9|+|a2|annot|PA2", 80, 90, 400),
    ("r1", "q2", "BGCX.1|c1|1-9|+|x2|annot|PX2", 45.5, 90, 90),
    ("r1", "q2", "BGCY.1|c1|1-9|+|y1|annot|PY1", 70, 90, 105),
    ("r1", "q3", "BGCA.1|c1|1-9|+|a3|annot|PA3", 70, 80, 300),
    ("r1", "q3", "BGCA.1|c1|1-9|+|a4|Urea_{ECO|EMBL:X}|PA4", 70, 80, 250),
    ("r1", "q3", "BGCX.1|c1|1-9|+|x1|annot|PX1", 45.4, 90, 90),
    ("r1", "q4", "BGCL.1|c1|10-20|+|linearised5-20|l1|annot|PL1", 60, 80, 200),
    ("r1", "q4", "BGCN.1|c1|1-9|+|no_locus_tag|annot|n1", 60, 80, 150),
    ("r1", "q5", "BGCL.1|c1|10-20|+|linearised5-20|l2|annot|PL2", 60, 80, 190),
    ("r1", "q5", "BGCN.1|c1|1-9|+|no_locus_tag|annot|n2", 60, 80, 140),
    ("r1", "q5", "BGCX.1|c1|1-9|+|x1|annot|PX1", 90, 40, 90),
    ("r1", "q6", "BGCD.1|c1|1-9|+|d1|annot|PD1", 40, 100, 300),
    ("r1", "q6", "BGCD.1|c1|1-9|+|d1|annot|PD1", 90, 100, 280),
    ("r1", "q6", "BGCD.1|c1|1-9|+|d2|annot|PD2", 90, 100, 270),
    ("r2", "q7", "BGCA.1|c1|1-9|+|a1|annot|PA1", 90, 100, 500),
    ("r2", "q8", "BGCA.1|c1|1-9|+|a2|annot|PA2", 90, 100, 480),
    ("r2", "q8", "BGCS.1|c1|1-9|+|s1|annot|PS1", 90, 100, 200),
]
EDGE_CORE_GENES = {"r1": {"q2", "q4"}, "r2": {"q8"}}


# Runs antiSMASH's own KnownClusterBlast parsing and scoring (core.py) in a fresh
# interpreter: antiSMASH asserts at import time that importing Bio.SearchIO.BlastIO emits
# exactly one warning (common/subprocessing/blast.py:16-23), which fails once the test
# session has imported it already.
ANTISMASH_SCORER = """
import json, sys
from types import SimpleNamespace
from antismash.modules.clusterblast import core

args = json.load(open(sys.argv[1]))
record = SimpleNamespace(get_cds_features_within_regions=lambda: [
    SimpleNamespace(get_name=lambda name=name: name, translation="M" * size)
    for name, size in args["lengths"].items()
])
by_number, _ = core.parse_all_clusters(args["text"], record, min_seq_coverage=40, min_perc_identity=45)
references = core._load_cluster_data(args["clusters"])
rankings = {}
for bgc, number in args["regions"].items():
    ranking = core.score_clusterblast_output(references, set(args["cores"]), by_number.get(number, {}))
    if ranking:
        rankings[bgc] = [
            [ref.accession, ref.cluster_label, s.hits, s.core_gene_hits, s.core_bonus,
             s.synteny_score, s.blast_score, s.similarity, s.score]
            for ref, s in ranking
        ]
json.dump(rankings, sys.stdout)
"""


def _antismash_interpreter() -> Path | None:
    """Interpreter that imports antiSMASH: its dedicated env's, else this one if it carries it."""
    from funsuite_bgc_np.mining import antismash_python

    python = antismash_python()
    if python is not None:
        return python
    return Path(sys.executable) if importlib.util.find_spec("antismash") is not None else None


@pytest.mark.integration
class TestAgainstAntismashCode:
    """Feed the same DIAMOND rows to antiSMASH's own functions and compare the rankings."""

    @staticmethod
    def _antismash_rankings(rows, clusters_file, lengths, core_genes, tmp_path: Path):
        python = _antismash_interpreter()
        if python is None:
            pytest.skip("antiSMASH not found: set FUNSUITE_ANTISMASH_ENV to the funsuite-antismash env")
        region_numbers = {bgc: n for n, bgc in enumerate(dict.fromkeys(r[0] for r in rows), start=1)}
        text = "\n".join(
            "\t".join(
                [f"input|c{region_numbers[bgc]}|0-1|+|{cds}|product", subject, str(pident), str(length),
                 "0", "0", "1", "2", "1", "2", "1e-30", str(bits)]
            )
            for bgc, cds, subject, pident, length, bits in rows
        )
        args_file = tmp_path / "antismash_scorer_args.json"
        args_file.write_text(
            json.dumps(
                {
                    "text": text,
                    "lengths": lengths,
                    "clusters": str(clusters_file),
                    "regions": region_numbers,
                    "cores": sorted(set().union(*core_genes.values())),
                }
            )
        )
        result = subprocess.run(
            [str(python), "-c", ANTISMASH_SCORER, str(args_file)], capture_output=True, text=True, check=False
        )
        assert result.returncode == 0, result.stderr[-2000:]
        return {bgc: [tuple(row) for row in ranking] for bgc, ranking in json.loads(result.stdout).items()}

    @staticmethod
    def _funsuite_rankings(rows, clusters_file, lengths, core_genes):
        hits = [_hit(f"{bgc}___{cds}", subject, pident, length, bits) for bgc, cds, subject, pident, length, bits in rows]
        query_lengths = {f"{bgc}___{cds}": lengths[cds] for bgc, cds, *_ in rows}
        ranked = score_knownclusterblast_hits(hits, parse_mibig_clusters_txt(clusters_file), query_lengths, core_genes)
        return {
            bgc: [tuple(h[k] for k in (*SCORE_KEYS[:-1], "similarity", "score")) for h in hits]
            for bgc, hits in ranked.items()
        }

    def test_edge_cases_match_antismash(self, tmp_path: Path):
        clusters_file = tmp_path / "clusters.txt"
        clusters_file.write_text(EDGE_CLUSTERS)
        lengths = {f"q{i}": 100 for i in range(1, 9)}
        theirs = self._antismash_rankings(EDGE_HITS, clusters_file, lengths, EDGE_CORE_GENES, tmp_path)
        ours = self._funsuite_rankings(EDGE_HITS, clusters_file, lengths, EDGE_CORE_GENES)
        assert ours == theirs
        # The cases are live, not vacuous: synteny, core bonus and the single-protein rule fire.
        accessions = [row[0] for row in ours["r1"]]
        assert "BGCS.1" in accessions and "BGCY.1" not in accessions
        assert any(row[5] > 0 and row[4] == 3 for row in ours["r1"])
        assert [row[0] for row in ours["r2"]] == ["BGCA.1", "BGCS.1"]

    def test_real_region_matches_antismash_code(self, gliotoxin_inputs: dict, tmp_path: Path):
        rows = []
        for hit in gliotoxin_inputs["hits"]:
            bgc, cds = hit["qseqid"].split("___", 1)
            rows.append((bgc, cds, hit["sseqid"], hit["pident"], hit["length"], hit["bitscore"]))
        lengths = {qid.split("___", 1)[1]: size for qid, size in gliotoxin_inputs["lengths"].items()}
        clusters_file = MIBIG_FIXTURES / "clusters.txt"
        core_genes = gliotoxin_inputs["core_genes"]
        theirs = self._antismash_rankings(rows, clusters_file, lengths, core_genes, tmp_path)
        assert self._funsuite_rankings(rows, clusters_file, lengths, core_genes) == theirs
        assert len(theirs["gliotoxin"]) == 10


class TestDatabaseAndSearch:
    @staticmethod
    def _kcb_version(root: Path, version: str) -> Path:
        version_dir = root / "knownclusterblast" / version
        version_dir.mkdir(parents=True)
        for name in ("proteins.dmnd", "proteins.fasta", "clusters.txt"):
            (version_dir / name).write_text("x")
        return version_dir

    @pytest.fixture
    def isolated_lookup(self, monkeypatch, tmp_path: Path):
        monkeypatch.delenv("FUNSUITE_MIBIG_DIR", raising=False)
        monkeypatch.delenv("MIBIG_DB_DIR", raising=False)
        monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
        monkeypatch.setattr("funsuite_bgc_np.mibig_blast.antismash_default_database_dir", lambda: None)

    def test_find_mibig_database_real_or_missing(self):
        try:
            dmnd, _fasta, clusters = find_mibig_database()
            assert dmnd.is_file()
            assert clusters.is_file()
        except FileNotFoundError as err:
            assert "MIBiG KnownClusterBlast database not found" in str(err)
            assert "funsuite setup" in str(err)

    def test_antismash_database_root_resolves_latest_version(self, isolated_lookup, tmp_path: Path):
        root = tmp_path / "databases"
        self._kcb_version(root, "3.0")
        latest = self._kcb_version(root, "4.0")
        (root / "knownclusterblast" / "README").write_text("not a version")
        for form in (root, root / "knownclusterblast", latest):
            assert find_mibig_database(form) == (
                latest / "proteins.dmnd",
                latest / "proteins.fasta",
                latest / "clusters.txt",
            )
        assert kcb_data_version(latest / "clusters.txt") == "4.0"

    def test_environment_override(self, isolated_lookup, monkeypatch, tmp_path: Path):
        latest = self._kcb_version(tmp_path / "databases", "4.0")
        monkeypatch.setenv("FUNSUITE_MIBIG_DIR", str(tmp_path / "databases"))
        assert find_mibig_database()[2] == latest / "clusters.txt"

    def test_cli_mibig_dir_reaches_the_health_gate(self, isolated_lookup, monkeypatch, tmp_path: Path):
        """``funsuite mibig-blast --mibig-dir`` exports the directory the gate then finds."""
        from funsuite_bgc_np.cli import _apply_mibig_dir
        from funsuite_bgc_np.setup_tools import check_tool_health

        latest = self._kcb_version(tmp_path / "databases", "4.0")
        monkeypatch.setenv("FUNSUITE_MIBIG_DIR", "")  # restored after the test
        _apply_mibig_dir(str(tmp_path / "databases"))
        assert find_mibig_database()[2] == latest / "clusters.txt"
        assert check_tool_health("mibig_blast")["assets"]["clusters_txt"] is True

    def test_default_lookup_reads_the_antismash_database_root(self, monkeypatch, tmp_path: Path):
        """The funsuite-mibig-blast env has no antiSMASH, yet finds the databases setup downloaded."""
        monkeypatch.delenv("FUNSUITE_MIBIG_DIR", raising=False)
        monkeypatch.delenv("MIBIG_DB_DIR", raising=False)
        monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
        monkeypatch.setenv("FUNSUITE_ANTISMASH_DIR", str(tmp_path / "antismash-db"))
        latest = self._kcb_version(tmp_path / "antismash-db", "4.0")
        assert find_mibig_database()[2] == latest / "clusters.txt"

    def test_diamond_comes_only_from_the_dedicated_env(self, monkeypatch, tmp_path: Path):
        from funsuite_bgc_np.mibig_blast import MIBIG_BLAST_ENV_VAR, diamond_binary_problem, resolve_binary

        env_bin = tmp_path / "funsuite-mibig-blast" / "bin"
        env_bin.mkdir(parents=True)
        monkeypatch.setenv(MIBIG_BLAST_ENV_VAR, str(env_bin.parent))
        problem = diamond_binary_problem()
        assert problem is not None and MIBIG_BLAST_ENV_VAR in problem  # strict: no PATH fallback
        (env_bin / "diamond").write_text("#!/bin/sh\n")
        (env_bin / "diamond").chmod(0o755)
        assert resolve_binary("diamond") == str(env_bin / "diamond")
        assert diamond_binary_problem() is None

    def test_missing_database_names_the_fix(self, isolated_lookup, tmp_path: Path):
        with pytest.raises(FileNotFoundError) as err:
            find_mibig_database(tmp_path / "nowhere")
        assert "funsuite setup" in str(err.value)
        assert "--mibig-dir" in str(err.value)

    def test_diamond_command_uses_antismash_options(self, tmp_path: Path):
        cmd = diamond_command("diamond", tmp_path / "q.faa", tmp_path / "proteins.dmnd", tmp_path / "o.m8", tmp_path)
        joined = " ".join(cmd)
        # antismash/modules/clusterblast/core.py:74-79 and common/subprocessing/diamond.py:52-60
        assert "--compress 0 --max-target-seqs 10000 --evalue 1e-05 --outfmt 6" in joined
        assert "--ignore-warnings" in cmd
        assert cmd[1] == "blastp"

    def test_missing_diamond_is_an_error_not_a_blastp_fallback(self, tmp_path: Path):
        with (
            patch("funsuite_bgc_np.mibig_blast.resolve_binary", return_value=None),
            pytest.raises(RuntimeError, match="DIAMOND"),
        ):
            run_diamond_search(tmp_path / "q.faa", tmp_path / "proteins.dmnd")


class TestAnnotation:
    def test_extract_bgc_cds_proteins(self):
        seq = Seq("ATGGCCATTGTAATGGGCCGCTGAAAGGGTGCCCGATAG")
        rec = SeqRecord(seq, id="scaffold_1")
        cds1 = SeqFeature(
            FeatureLocation(0, 21, strand=1),
            type="CDS",
            qualifiers={"locus_tag": ["GENE_001"], "translation": ["MAIVMGRKKKKLLLL"]},
        )
        cds2 = SeqFeature(
            FeatureLocation(0, 21, strand=1),
            type="CDS",
            qualifiers={"protein_id": ["XP_1.1"], "translation": ["MAIVMGRKKKKLLLW"]},
        )
        rec.features.extend([cds1, cds2])
        raw_bgc = RawBGC(
            tool_name="antismash",
            original_id="region01",
            scaffold="scaffold_1",
            start=1,
            end=25,
            raw_class="PKS",
        )
        prots = extract_bgc_cds_proteins("antismash_region01", raw_bgc, {"scaffold_1": rec})
        # Names follow antiSMASH's CDSFeature.get_name(): locus_tag, gene, protein_id.
        assert prots == [
            ("antismash_region01___GENE_001", "MAIVMGRKKKKLLLL"),
            ("antismash_region01___XP_1.1", "MAIVMGRKKKKLLLW"),
        ]

    def test_bgc_keys_stay_unique_across_scaffolds(self):
        first = RawBGC(tool_name="antiSMASH_8", original_id="region001", scaffold="chr1", start=1, end=9, raw_class="x")
        second = RawBGC(tool_name="antiSMASH_8", original_id="region001", scaffold="chr2", start=1, end=9, raw_class="x")
        taken: dict = {}
        keys = []
        for idx, bgc in enumerate([first, second, first]):
            key = bgc_query_key(bgc, idx, taken)
            taken[key] = bgc
            keys.append(key)
        assert keys == ["antiSMASH_8_chr1_region001", "antiSMASH_8_chr2_region001", "antiSMASH_8_chr1_region001_3"]

    @patch("funsuite_bgc_np.mibig_blast.find_mibig_database")
    @patch("funsuite_bgc_np.mibig_blast.run_diamond_search")
    def test_annotate_raw_bgcs_with_mibig(
        self, mock_search, mock_find_db, tmp_path: Path, sample_clusters_txt: Path
    ):
        (tmp_path / "proteins.dmnd").write_text("placeholder")  # hashed into the summary's search record
        mock_find_db.return_value = (
            tmp_path / "proteins.dmnd",
            tmp_path / "proteins.fasta",
            sample_clusters_txt,
        )
        raw_bgc = RawBGC(
            tool_name="funbgcex",
            original_id="BGC_1",
            scaffold="scaffold_1",
            start=1000,
            end=5000,
            raw_class="PKS",
            core_genes=["GENE_001"],
        )
        # A FunBGCeX BGC has no region GenBank: its proteins are the CDS of the assembly in its span.
        assembly = _assembly(
            (1000, ["GENE_001", "GENE_002"]),
            proteins={"GENE_001": "MTESTPROTEINSEQUENCELONG12345", "GENE_002": "MTESTPROTEINSEQUENCELONG67890"},
        )
        key = bgc_query_key(raw_bgc, 0, {})
        mock_search.return_value = [
            _hit(f"{key}___GENE_001", "BGC0000001.5|c1|1-9|+|protA|annot|P1.1", 90.0, 29, 500.0),
            _hit(f"{key}___GENE_002", "BGC0000001.5|c1|1-9|+|protB|annot|P2.1", 80.0, 29, 400.0),
        ]

        out_dir = tmp_path / "mibig_out"
        count = annotate_raw_bgcs_with_mibig(
            raw_bgcs=[raw_bgc],
            assembly_records=assembly,
            output_dir=out_dir,
            sample_name="sample_test",
        )

        assert count == 1
        top = raw_bgc.mibig_top_hit
        assert top["accession"] == "BGC0000001.5"
        assert top["description"] == "Aflatoxin"
        assert top["method"] == KCB_METHOD
        # 2 hits + core bonus 3 + 1 core gene hit + synteny (adjacent pair with a core gene) 2
        assert (top["hits"], top["core_gene_hits"], top["core_bonus"], top["synteny_score"]) == (2, 1, 3, 2)
        assert top["score"] == 8
        assert top["similarity"] == 50  # 2 of 4 reference locus tags
        assert top["blast_score"] == 900.0
        for retired in ("funsuite_synteny_score", "funsuite_jaccard_score", "funsuite_ranking_score"):
            assert retired not in top

        header = (out_dir / "sample_test_mibig_blast.tsv").read_text(encoding="utf-8").splitlines()[0].split("\t")
        assert {"similarity", "score", "synteny_score", "method"} <= set(header)
        assert "funsuite_synteny_score" not in header
        summary = json.loads((out_dir / "sample_test_mibig_blast.json").read_text(encoding="utf-8"))
        assert summary["method"] == KCB_METHOD
        assert summary["bgcs"][key][0]["accession"] == "BGC0000001.5"
        # T98: the summary records what the rankings were made from, and that they were searched.
        search = summary["search"]
        assert (search["method"], search["evalue"], search["query_proteins"]) == (KCB_METHOD, 1e-5, 2)
        assert search["proteins_dmnd_sha256"] == hashlib.sha256(b"placeholder").hexdigest()
        assert search["clusters_txt_sha256"] == hashlib.sha256(sample_clusters_txt.read_bytes()).hexdigest()
        assert summary["reused_from"] is None

    @patch("funsuite_bgc_np.mibig_blast.find_mibig_database")
    @patch("funsuite_bgc_np.mibig_blast.run_diamond_search")
    def test_annotate_forwards_evalue_and_threads(
        self, mock_search, mock_find_db, tmp_path: Path, sample_clusters_txt: Path
    ):
        """``--evalue`` / ``--cpus`` must reach DIAMOND, not be silently dropped."""
        (tmp_path / "proteins.dmnd").write_text("placeholder")  # hashed into the summary's search record
        mock_find_db.return_value = (
            tmp_path / "proteins.dmnd",
            tmp_path / "proteins.fasta",
            sample_clusters_txt,
        )
        mock_search.return_value = []

        raw_bgc = RawBGC(
            tool_name="antismash",
            original_id="region01",
            scaffold="scaffold_1",
            start=1000,
            end=5000,
            raw_class="PKS",
            gbk_path=_region_genbank(tmp_path / "region01.gbk", "GENE_001"),
        )

        annotate_raw_bgcs_with_mibig(
            raw_bgcs=[raw_bgc],
            custom_db_dir=tmp_path,
            evalue=1e-12,
            threads=9,
        )

        assert mock_find_db.call_args.args[0] == tmp_path
        assert mock_search.call_args.kwargs["evalue"] == 1e-12
        assert mock_search.call_args.kwargs["threads"] == 9


def _kcb_database(root: Path, version: str = "4.0", clusters_text: str | None = None) -> Path:
    """An antiSMASH database root holding the fixture ``clusters.txt`` (or ``clusters_text``) as
    KnownClusterBlast ``version``.

    ``proteins.dmnd`` is a placeholder: the tests below replace the DIAMOND search itself.
    """
    version_dir = root / "knownclusterblast" / version
    version_dir.mkdir(parents=True)
    clusters = clusters_text.encode() if clusters_text is not None else (MIBIG_FIXTURES / "clusters.txt").read_bytes()
    (version_dir / "clusters.txt").write_bytes(clusters)
    (version_dir / "proteins.dmnd").write_text("placeholder")
    return root


def _fixture_diamond(query_fasta: Path, _dmnd: Path, **_kwargs) -> list[dict]:
    """The real DIAMOND rows of the gliotoxin region, renamed to the query key of this run."""
    headers = [line[1:].strip() for line in query_fasta.read_text().splitlines() if line.startswith(">")]
    keys = {h.split("___", 1)[0] for h in headers}
    assert len(keys) == 1, keys
    key = keys.pop()
    rows = parse_blast_tabular(MIBIG_FIXTURES / "gliotoxin_region_diamond.m8")
    for row in rows:
        row["qseqid"] = row["qseqid"].replace("gliotoxin___", f"{key}___", 1)
    return rows


def _tree(root: Path) -> dict[str, tuple[int, int]]:
    """Every file under ``root`` with its size and mtime, to prove nothing else was written."""
    return {
        str(p.relative_to(root)): (p.stat().st_size, p.stat().st_mtime_ns)
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


class TestMibigBlastCommand:
    """T73: `funsuite mibig-blast` writes only the MIBiG summary, into --output-dir, and fails loudly."""

    SAMPLE = "NC_007199.1"

    @pytest.fixture
    def sample(self, tmp_path: Path, monkeypatch) -> Path:
        """A sample holding a real antiSMASH region (GenBank only: no KnownClusterBlast of its own)
        and an earlier consolidation that the command must leave alone."""
        monkeypatch.delenv("FUNSUITE_MIBIG_DIR", raising=False)
        monkeypatch.delenv("MIBIG_DB_DIR", raising=False)
        # The gate needs the real diamond, absent from the unit tier; the search is replaced below.
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *a, **k: None)
        sample_dir = tmp_path / "results" / self.SAMPLE
        (sample_dir / "antismash").mkdir(parents=True)
        region = FIXTURES / "antismash" / "NC_007199.1.region001.gbk"
        (sample_dir / "antismash" / region.name).write_bytes(region.read_bytes())
        (sample_dir / "consolidated").mkdir()
        (sample_dir / "consolidated" / "fungi_bgc_consolidated.json").write_text('{"earlier": "run"}')
        return sample_dir

    def _run(self, sample: Path, *extra: str) -> int:
        from funsuite_bgc_np.cli import main

        return main(["mibig-blast", str(sample), "--cpus", "2", "--log-dir", str(sample.parent.parent / "logs"), *extra])

    def test_writes_only_the_summary_into_the_output_dir(self, sample: Path, tmp_path: Path):
        db = _kcb_database(tmp_path / "databases")
        out_dir = tmp_path / "elsewhere" / "out"
        before = _tree(sample)
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=_fixture_diamond) as search:
            assert self._run(sample, "--output-dir", str(out_dir), "--mibig-dir", str(db)) == 0

        limit = search.call_args.kwargs.pop("time_limit")
        assert search.call_args.kwargs == {"evalue": 1e-5, "threads": 2}
        # T88: `funsuite mibig-blast --timeout-min` (default TOOL_TIMEOUTS_MIN) bounds DIAMOND.
        assert limit.minutes == TOOL_TIMEOUTS_MIN["mibig_blast"]
        assert _tree(sample) == before  # consolidated/ and the tool outputs untouched, nothing added
        assert sorted(p.name for p in out_dir.iterdir()) == [
            f"{self.SAMPLE}_mibig_blast.json",
            f"{self.SAMPLE}_mibig_blast.tsv",
        ]
        summary = json.loads((out_dir / f"{self.SAMPLE}_mibig_blast.json").read_text(encoding="utf-8"))
        assert summary["data_version"] == "4.0"
        assert summary["method"] == KCB_METHOD
        (ranking,) = summary["bgcs"].values()
        expected = json.loads((MIBIG_FIXTURES / "gliotoxin_region_antismash_kcb.json").read_text(encoding="utf-8"))
        assert [h["accession"] for h in ranking] == [h["accession"] for h in expected["ranking"]]
        rows = (out_dir / f"{self.SAMPLE}_mibig_blast.tsv").read_text(encoding="utf-8").splitlines()
        assert len(rows) == 2 and expected["ranking"][0]["accession"] in rows[1]

    def test_the_command_says_what_its_count_covers_and_the_summary_holds_the_diagnostics(
        self, sample: Path, tmp_path: Path, capsys
    ):
        """T109: the line names the BGCs ranked and searched and the DIAMOND rows; the JSON has the block."""
        db = _kcb_database(tmp_path / "databases")
        out_dir = tmp_path / "out"
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=_fixture_diamond):
            assert self._run(sample, "--output-dir", str(out_dir), "--mibig-dir", str(db)) == 0
        printed = capsys.readouterr().out
        assert (
            "MIBiG search: 1 BGC(s) ranked, 1 searched (32 protein(s)), 0 skipped because a parser had "
            "already set a MIBiG hit; DIAMOND returned 2680 row(s), 30 left after the identity/coverage filter, "
            "13 reference(s) with a row, 10 ranked; summary written to "
        ) in printed
        block = json.loads((out_dir / f"{self.SAMPLE}_mibig_blast.json").read_text(encoding="utf-8"))["search"]["diagnostics"]
        assert block["outcome"] == "ranked" and block["diamond"]["raw_rows"] == 2680

    def test_default_output_is_the_sample_mibig_blast_dir(self, sample: Path, tmp_path: Path):
        """The Snakemake case: results/<sample>/mibig_blast gets the summary, consolidated/ nothing."""
        db = _kcb_database(tmp_path / "databases")
        before = _tree(sample)
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=_fixture_diamond):
            assert self._run(sample, "--mibig-dir", str(db)) == 0
        after = _tree(sample)
        added = sorted(set(after) - set(before))
        assert added == [
            f"mibig_blast/{self.SAMPLE}_mibig_blast.json",
            f"mibig_blast/{self.SAMPLE}_mibig_blast.tsv",
        ]
        assert {k: v for k, v in after.items() if k in before} == before

    def test_a_mibig_error_fails_the_command(self, sample: Path, tmp_path: Path):
        db = _kcb_database(tmp_path / "databases")
        out_dir = tmp_path / "out"
        with (
            patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=RuntimeError("DIAMOND exited 1")),
            pytest.raises(RuntimeError, match="DIAMOND exited 1"),
        ):
            self._run(sample, "--output-dir", str(out_dir), "--mibig-dir", str(db))
        assert not out_dir.exists()

    def test_an_explicit_database_dir_is_never_replaced_by_the_default(self, sample: Path, tmp_path: Path, monkeypatch):
        """--mibig-dir without a database fails, although the setup default holds one."""
        monkeypatch.setenv("FUNSUITE_ANTISMASH_DIR", str(_kcb_database(tmp_path / "setup-default")))
        empty = tmp_path / "empty"
        empty.mkdir()
        with (
            patch("funsuite_bgc_np.mibig_blast.run_diamond_search") as search,
            pytest.raises(FileNotFoundError, match="never replaced by the default"),
        ):
            self._run(sample, "--output-dir", str(tmp_path / "out"), "--mibig-dir", str(empty))
        search.assert_not_called()

    def test_summary_is_written_when_no_bgc_needs_a_search(self, tmp_path: Path):
        """A BGC carrying its tool's own KnownClusterBlast hit is not searched; the summary still exists."""
        db = _kcb_database(tmp_path / "databases")
        own = RawBGC(tool_name="antiSMASH_8", original_id="region001", scaffold="chr1", start=1, end=9, raw_class="NRPS")
        own.mibig_top_hit = {"accession": "BGC0000361.5", "method": "upstream:antiSMASH@8.0.4"}
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search") as search:
            count = annotate_raw_bgcs_with_mibig([own], output_dir=tmp_path / "out", sample_name="s", custom_db_dir=db)
        search.assert_not_called()
        assert count == 1
        summary = json.loads((tmp_path / "out" / "s_mibig_blast.json").read_text(encoding="utf-8"))
        assert (summary["data_version"], summary["bgcs"]) == ("4.0", {})


class TestExplicitDatabaseDir:
    def test_environment_variable_is_used_alone(self, monkeypatch, tmp_path: Path):
        """FUNSUITE_MIBIG_DIR (set by --mibig-dir or mibig_blast.database_dir) is strict."""
        monkeypatch.setenv("FUNSUITE_ANTISMASH_DIR", str(_kcb_database(tmp_path / "setup-default")))
        monkeypatch.setenv("FUNSUITE_MIBIG_DIR", str(tmp_path / "missing"))
        with pytest.raises(FileNotFoundError) as err:
            find_mibig_database()
        assert str(tmp_path / "missing") in str(err.value)
        assert "funsuite setup" in str(err.value)
        monkeypatch.delenv("FUNSUITE_MIBIG_DIR")
        assert find_mibig_database()[2] == tmp_path / "setup-default" / "knownclusterblast" / "4.0" / "clusters.txt"

    def test_health_gate_names_the_explicit_directory(self, monkeypatch, tmp_path: Path):
        """The gate (onstart, `funsuite mibig-blast`) says which explicit directory lacks the database."""
        from funsuite_bgc_np.setup_tools import check_tool_health

        monkeypatch.setenv("FUNSUITE_ANTISMASH_DIR", str(_kcb_database(tmp_path / "setup-default")))
        monkeypatch.setenv("FUNSUITE_MIBIG_DIR", str(tmp_path / "missing"))
        status = check_tool_health("mibig_blast")
        assert status["ready"] is False and status["assets"]["mibig_dmnd"] is False
        assert any(str(tmp_path / "missing") in error for error in status["errors"])


class TestConsolidationPropagatesMibigErrors:
    def test_a_mibig_error_fails_consolidation(self, tmp_path: Path, monkeypatch):
        """The hits were asked for: consolidation stops instead of warning (docs §6, T73)."""
        from funsuite_bgc_np.consolidation import consolidate_sample

        sample_dir = tmp_path / "S1"
        (sample_dir / "antismash").mkdir(parents=True)
        region = FIXTURES / "antismash" / "NC_007199.1.region001.gbk"
        (sample_dir / "antismash" / region.name).write_bytes(region.read_bytes())

        def failing(**_kwargs):
            raise RuntimeError("DIAMOND exited 1")

        monkeypatch.setattr("funsuite_bgc_np.consolidation.etl.annotate_raw_bgcs_with_mibig", failing)
        with pytest.raises(RuntimeError, match="DIAMOND exited 1"):
            consolidate_sample(sample_dir=sample_dir, run_bigscape=False)
        assert not (sample_dir / "consolidated" / "fungi_bgc_consolidated.json").exists()


def _snapshot(root: Path) -> dict[str, tuple[bytes, int]]:
    """Every file under ``root`` with its bytes and mtime: proves a directory was left alone."""
    return {
        str(p.relative_to(root)): (p.read_bytes(), p.stat().st_mtime_ns)
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


class TestSearchRecord:
    """T98: a summary records what its rankings were made from, and only an equal search reuses it."""

    QUERIES = [("k1___G1", "MAAAK"), ("k1___G2", "MCCCK")]

    def _record(self, db_dir: Path, **changes) -> dict:
        from funsuite_bgc_np.mibig_blast import mibig_search_record

        args = {"evalue": 1e-5, "queries": list(self.QUERIES), "core_genes": {"k1": {"G1"}}, **changes}
        return mibig_search_record(db_dir / "proteins.dmnd", db_dir / "clusters.txt", **args)

    @pytest.fixture
    def db_dir(self, tmp_path: Path) -> Path:
        db = tmp_path / "knownclusterblast" / "4.0"
        db.mkdir(parents=True)
        (db / "proteins.dmnd").write_bytes(b"dmnd v1")
        (db / "clusters.txt").write_bytes((MIBIG_FIXTURES / "clusters.txt").read_bytes())
        return db

    def test_every_input_of_the_ranking_changes_the_record(self, db_dir: Path):
        from funsuite_bgc_np.mibig_blast import MIBIG_REUSE_FIELDS

        base = self._record(db_dir)
        assert base == self._record(db_dir)  # deterministic
        assert (base["data_version"], base["query_proteins"], base["database_dir"]) == ("4.0", 2, str(db_dir))
        assert set(MIBIG_REUSE_FIELDS) <= set(base)
        changed = {
            "evalue": self._record(db_dir, evalue=1e-10),
            "queries_sha256 (translation)": self._record(db_dir, queries=[self.QUERIES[0], ("k1___G2", "MCCCW")]),
            "queries_sha256 (query id)": self._record(db_dir, queries=[self.QUERIES[0], ("k2___G2", "MCCCK")]),
            "queries_sha256 (core genes)": self._record(db_dir, core_genes={"k1": {"G2"}}),
        }
        for what, record in changed.items():
            field = what.split(" ")[0]
            assert record[field] != base[field], what
            assert [k for k in MIBIG_REUSE_FIELDS if record[k] != base[k]] == [field], what
        (db_dir / "proteins.dmnd").write_bytes(b"dmnd v2")
        assert [k for k in MIBIG_REUSE_FIELDS if self._record(db_dir)[k] != base[k]] == ["proteins_dmnd_sha256"]
        # The database directory and the thread count are not compared: only the content is.
        assert "database_dir" not in MIBIG_REUSE_FIELDS and "threads" not in base

    def test_only_a_summary_of_the_same_search_is_reusable(self, db_dir: Path, tmp_path: Path):
        from funsuite_bgc_np.mibig_blast import reusable_mibig_rankings

        search = self._record(db_dir)
        rankings = {"k1": [{"accession": "BGC0000001.5"}]}
        summary = tmp_path / "s_mibig_blast.json"

        summary.write_text(json.dumps({"search": search, "bgcs": rankings}))
        assert reusable_mibig_rankings(summary, search) == (rankings, "")

        summary.write_text(json.dumps({"search": {**search, "evalue": 1e-10}, "bgcs": rankings}))
        assert reusable_mibig_rankings(summary, search) == (None, "its search differs in evalue")

        summary.write_text(json.dumps({"method": KCB_METHOD, "data_version": "4.0", "bgcs": rankings}))
        assert reusable_mibig_rankings(summary, search) == (None, "it records no search (written by an earlier version)")

        summary.write_text("{not json")
        reused, why = reusable_mibig_rankings(summary, search)
        assert reused is None and why.startswith("it cannot be read")

    def test_a_summary_written_before_the_pair_positions_is_not_reused(self, db_dir: Path, tmp_path: Path):
        """T164: the same search by the code before this card gives pairs without `target_start` /
        `target_end` / `target_strand`, so its rankings are searched again, and the reason says why."""
        from funsuite_bgc_np.mibig_blast import MIBIG_REUSE_FIELDS, reusable_mibig_rankings

        search = self._record(db_dir)
        assert search["record_format"] == KCB_RECORD_FORMAT and "record_format" in MIBIG_REUSE_FIELDS
        rankings = {"k1": [{"accession": "BGC0000001.5", "synteny_genes": [{"source_locus": "G1"}]}]}
        summary = tmp_path / "s_mibig_blast.json"
        older = {name: value for name, value in search.items() if name != "record_format"}
        summary.write_text(json.dumps({"search": older, "bgcs": rankings}))
        reused, why = reusable_mibig_rankings(summary, search)
        assert reused is None
        assert why == (
            "its search differs in record_format (written by an earlier version: its gene pairs hold no reference gene positions)"
        )
        summary.write_text(json.dumps({"search": {**search, "record_format": KCB_RECORD_FORMAT - 1}, "bgcs": rankings}))
        assert reusable_mibig_rankings(summary, search) == (None, "its search differs in record_format")


class TestConsolidationKeepsOutOfTheMibigBlastOutput:
    """T98: consolidation writes its MIBiG summary under consolidated/ and never into
    <sample>/mibig_blast/, the output of `funsuite mibig-blast` and the `mibig_blast` rule; it
    reuses that summary only when it records the same search."""

    SAMPLE = "NC_007199.1"

    @pytest.fixture
    def sample(self, tmp_path: Path, monkeypatch) -> Path:
        """A sample holding a real antiSMASH region (GenBank only: no KnownClusterBlast of its own)."""
        monkeypatch.delenv("FUNSUITE_MIBIG_DIR", raising=False)
        monkeypatch.delenv("MIBIG_DB_DIR", raising=False)
        sample_dir = tmp_path / "results" / self.SAMPLE
        (sample_dir / "antismash").mkdir(parents=True)
        region = FIXTURES / "antismash" / "NC_007199.1.region001.gbk"
        (sample_dir / "antismash" / region.name).write_bytes(region.read_bytes())
        return sample_dir

    @pytest.fixture
    def db(self, tmp_path: Path) -> Path:
        return _kcb_database(tmp_path / "databases")

    def _consolidate(self, sample: Path, db: Path, **kwargs):
        from funsuite_bgc_np.consolidation import consolidate_sample

        return consolidate_sample(sample_dir=sample, run_bigscape=False, mibig_db_dir=db, **kwargs)

    def _search_with_mibig_blast(self, sample: Path, db: Path, evalue: float = 1e-5) -> Path:
        """`funsuite mibig-blast` into the sample's mibig_blast/ (what the mibig_blast rule does)."""
        from funsuite_bgc_np.consolidation import ConsolidationEngine

        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=_fixture_diamond):
            return ConsolidationEngine().mibig_blast_sample(
                sample, sample / "mibig_blast", mibig_db_dir=db, mibig_evalue=evalue
            )

    def _summary(self, sample: Path) -> dict:
        path = sample / "consolidated" / f"{self.SAMPLE}_mibig_blast.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def test_without_the_rule_output_it_searches_and_writes_under_consolidated(self, sample: Path, db: Path):
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=_fixture_diamond) as search:
            report = self._consolidate(sample, db)
        search.assert_called_once()
        assert not (sample / "mibig_blast").exists()  # consolidation creates no mibig_blast/ (T62's finding)
        assert sorted(p.name for p in (sample / "consolidated").glob("*_mibig_blast.*")) == [
            f"{self.SAMPLE}_mibig_blast.json",
            f"{self.SAMPLE}_mibig_blast.tsv",
        ]
        summary = self._summary(sample)
        assert summary["reused_from"] is None
        assert summary["search"]["evalue"] == 1e-5
        assert summary["search"]["database_dir"] == str(db / "knownclusterblast" / "4.0")
        expected = json.loads((MIBIG_FIXTURES / "gliotoxin_region_antismash_kcb.json").read_text(encoding="utf-8"))
        (bgc,) = report.bgcs
        assert bgc.mibig_top_hit["accession"] == expected["ranking"][0]["accession"]

    def test_the_log_line_says_what_the_ranked_count_covers(self, sample: Path, db: Path, tmp_path: Path, capsys):
        """T109: consolidation used to print "(N hit(s))" only when N > 0; it now says what N counts, and
        with zero ranked BGCs says where the search ended."""
        from funsuite_bgc_np.reporting import PipelineReporter

        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=_fixture_diamond):
            self._consolidate(sample, db, reporter=PipelineReporter(tmp_path / "logs"))
        printed = capsys.readouterr().out
        assert (
            "MIBiG search: 1 BGC(s) ranked, 1 searched (32 protein(s)), 0 skipped because a parser had "
            "already set a MIBiG hit; DIAMOND returned 2680 row(s), 30 left after the identity/coverage filter, "
            "13 reference(s) with a row, 10 ranked"
        ) in printed
        assert "hit(s))" not in printed

        rows_from_nowhere = []
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", return_value=rows_from_nowhere):
            self._consolidate(sample, db, reporter=PipelineReporter(tmp_path / "logs2"))
        assert (
            "MIBiG search: 0 BGC(s) ranked, 1 searched (32 protein(s)), 0 skipped because a parser had "
            "already set a MIBiG hit; DIAMOND returned 0 row(s), 0 left after the identity/coverage filter, "
            "0 reference(s) with a row, 0 ranked"
        ) in capsys.readouterr().out
        assert self._summary(sample)["search"]["diagnostics"]["outcome"] == "diamond_returned_no_rows"

    def test_the_rule_summary_of_the_same_search_is_reused_and_left_untouched(self, sample: Path, db: Path, tmp_path: Path):
        rule_summary = self._search_with_mibig_blast(sample, db)
        before = _snapshot(sample / "mibig_blast")

        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=AssertionError("searched again")):
            report = self._consolidate(sample, db)

        assert _snapshot(sample / "mibig_blast") == before  # same files, bytes and mtimes
        summary = self._summary(sample)
        assert summary["reused_from"] == str(rule_summary)
        rule = json.loads(rule_summary.read_text(encoding="utf-8"))
        assert (summary["search"], summary["bgcs"]) == (rule["search"], rule["bgcs"])

        # The reused rankings are those a fresh search inside consolidation gives.
        fresh = tmp_path / "fresh" / self.SAMPLE
        (fresh / "antismash").mkdir(parents=True)
        for gbk in (sample / "antismash").iterdir():
            (fresh / "antismash" / gbk.name).write_bytes(gbk.read_bytes())
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=_fixture_diamond):
            fresh_report = self._consolidate(fresh, db)
        assert [b.mibig_top_hit for b in report.bgcs] == [b.mibig_top_hit for b in fresh_report.bgcs]
        assert report.bgcs[0].mibig_top_hit
        assert self._summary(fresh)["bgcs"] == summary["bgcs"]

    def test_a_summary_of_another_search_is_reported_and_searched_again(self, sample: Path, db: Path, caplog):
        self._search_with_mibig_blast(sample, db, evalue=1e-5)
        before = _snapshot(sample / "mibig_blast")

        with (
            caplog.at_level("WARNING", logger="funsuite_bgc_np.mibig_blast"),
            patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=_fixture_diamond) as search,
        ):
            self._consolidate(sample, db, mibig_evalue=1e-10)

        assert search.call_args.kwargs["evalue"] == 1e-10
        assert "its search differs in evalue" in caplog.text
        assert _snapshot(sample / "mibig_blast") == before
        summary = self._summary(sample)
        assert (summary["reused_from"], summary["search"]["evalue"]) == (None, 1e-10)

    def test_a_summary_written_before_t98_is_not_reused(self, sample: Path, db: Path, caplog):
        rule_summary = self._search_with_mibig_blast(sample, db)
        legacy = json.loads(rule_summary.read_text(encoding="utf-8"))
        del legacy["search"], legacy["reused_from"]
        rule_summary.write_text(json.dumps(legacy), encoding="utf-8")

        with (
            caplog.at_level("WARNING", logger="funsuite_bgc_np.mibig_blast"),
            patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=_fixture_diamond) as search,
        ):
            self._consolidate(sample, db)
        search.assert_called_once()
        assert "it records no search (written by an earlier version)" in caplog.text
        assert self._summary(sample)["reused_from"] is None

    def test_cli_mibig_dir_reaches_the_search_inside_consolidation(self, sample: Path, db: Path, tmp_path: Path, monkeypatch):
        """`funsuite consolidate --mibig-dir` names the database, ahead of FUNSUITE_MIBIG_DIR."""
        from funsuite_bgc_np.cli import main

        empty = tmp_path / "empty"
        empty.mkdir()
        monkeypatch.setenv("FUNSUITE_MIBIG_DIR", str(empty))  # would fail: the flag must win
        gated: list[tuple[str, str | None]] = []  # (tool, the database directory its pre-flight reads), T118
        monkeypatch.setattr(
            "funsuite_bgc_np.cli.ensure_tool_ready", lambda tool, **k: gated.append((tool, os.environ.get("FUNSUITE_MIBIG_DIR")))
        )
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=_fixture_diamond):
            argv = ["consolidate", str(sample), "--skip-bigscape", "--log-dir", str(tmp_path / "logs")]
            assert main([*argv, "--mibig-dir", str(db)]) == 0
        # the pre-flight verifies the database the flag names (not the variable's), and only the search that runs
        assert gated == [("mibig_blast", str(db.resolve()))]
        assert self._summary(sample)["search"]["database_dir"] == str(db.resolve() / "knownclusterblast" / "4.0")
        assert not (sample / "mibig_blast").exists()

    def test_cli_mine_forwards_mibig_dir_to_the_consolidation(self, tmp_path: Path, monkeypatch, db: Path):
        from funsuite_bgc_np import cli

        captured: dict = {}
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: None)
        monkeypatch.setattr(cli, "prepare_antismash", lambda *a, **k: None)
        monkeypatch.setattr(cli, "discover_bgcs", lambda *a, **k: captured.update(k))
        genome = tmp_path / "genome"
        genome.mkdir()
        argv = ["bgc-mining", str(genome), "--tools", "antismash"]
        assert cli.main([*argv, "--log-dir", str(tmp_path / "logs1"), "--mibig-dir", str(db)]) == 0
        assert captured["mibig_db_dir"] == db.resolve()
        assert cli.main([*argv, "--log-dir", str(tmp_path / "logs2")]) == 0
        assert captured["mibig_db_dir"] is None


def _row_partition_holds(counts: KcbBgcCounts) -> bool:
    """Every DIAMOND row is a repeat of a pair, removed by one threshold or kept; every reference
    with a row is ranked or dropped by exactly one rule."""
    rows = (
        counts.duplicate_rows
        + counts.removed_by_identity
        + counts.removed_by_coverage
        + counts.removed_by_both
        + counts.rows_kept
    )
    references = (
        counts.references_dropped_no_scored_pairing
        + counts.references_dropped_single_query_hit
        + counts.references_dropped_subject_rule
        + counts.references_ranked
    )
    return rows == counts.raw_rows and references == counts.references_with_rows


class TestSearchCounts:
    """T109: the scoring counts what each filter removed while it makes the ranking, and only counts."""

    def test_each_threshold_and_the_duplicate_rule_is_counted_apart(self, sample_clusters_txt: Path):
        clusters = parse_mibig_clusters_txt(sample_clusters_txt)
        a = "BGC0000001.5|c1|1-100|+|protA|annot|protA"
        b = "BGC0000001.5|c1|1-100|+|protB|annot|protB"
        c = "BGC0000001.5|c1|1-100|+|protC|annot|protC"
        d = "BGC0000001.5|c1|1-100|+|protD|annot|protD"
        lengths = {"k___g1": 100, "k___g2": 100, "k___g3": 100, "k___g4": 100, "k___g5": 100}
        hits = [
            _hit("k___g1", a, 90, 100),  # kept
            _hit("k___g1", a, 95, 100),  # repeats the pair: the first row wins
            _hit("k___g2", b, 90, 100),  # kept
            _hit("k___g3", c, 45.4, 100),  # identity rounds to 45: not > 45
            _hit("k___g4", d, 90, 40),  # coverage exactly 40 %: not > 40
            _hit("k___g5", a, 30, 10),  # both
        ]
        counts: dict[str, KcbBgcCounts] = {}
        ranked = score_knownclusterblast_hits(hits, clusters, lengths, counts=counts)
        assert [h["accession"] for h in ranked["k"]] == ["BGC0000001.5"]
        assert counts["k"] == KcbBgcCounts(
            raw_rows=6,
            queries_with_raw_rows=5,
            duplicate_rows=1,
            removed_by_identity=1,
            removed_by_coverage=1,
            removed_by_both=1,
            rows_kept=2,
            queries_with_rows_kept=2,
            references_with_rows=1,
            references_ranked=1,
        )
        assert _row_partition_holds(counts["k"])

    def test_each_reference_rule_is_counted_apart(self, tmp_path: Path):
        clusters_file = tmp_path / "clusters.txt"
        clusters_file.write_text(
            "BGC0000010.1\tsingle\tc1\tNRPS\ts1\tS1.1\n"
            "BGC0000011.1\ttwo proteins, one query hit\tc1\tPKS\ty1;y2\tY1.1;Y2.1\n"
            "BGC0000012.1\ttwo queries, one subject\tc1\tPKS\tz1;z2\tZ1.1;Z2.1\n"
            "BGC0000013.1\ttwo proteins, two hits\tc1\tPKS\tw1;w2\tW1.1;W2.1\n"
        )
        clusters = parse_mibig_clusters_txt(clusters_file)
        hits = [  # rows of one query are contiguous, as in DIAMOND's output
            _hit("k___g1", "BGC0000010.1|c1|1-9|+|s1|a|S1.1", 90, 100),  # single-protein reference: ranked
            _hit("k___g1", "BGC0000011.1|c1|1-9|+|y1|a|Y1.1", 90, 100),  # one query hit on two proteins
            _hit("k___g1", "BGC0000012.1|c1|1-9|+|z1|a|Z1.1", 90, 100),
            _hit("k___g1", "BGC0000013.1|c1|1-9|+|w1|a|W1.1", 90, 100),
            _hit("k___g2", "BGC0000012.1|c1|1-9|+|z1|a|Z1.1", 90, 100),  # two queries, the same subject
            _hit("k___g2", "BGC0000013.1|c1|1-9|+|w2|a|W2.1", 90, 100),  # ranked
        ]
        counts: dict[str, KcbBgcCounts] = {}
        ranked = score_knownclusterblast_hits(hits, clusters, {"k___g1": 100, "k___g2": 100}, counts=counts)
        assert sorted(h["accession"] for h in ranked["k"]) == ["BGC0000010.1", "BGC0000013.1"]
        tally = counts["k"]
        assert tally.references_with_rows == 4
        assert tally.references_ranked == 2
        assert tally.references_dropped_single_query_hit == 1
        assert tally.references_dropped_subject_rule == 1
        assert tally.references_dropped_no_scored_pairing == 0
        assert _row_partition_holds(tally)

    def test_a_reference_whose_subjects_are_outside_its_tags_has_no_scored_pairing(self, sample_clusters_txt: Path):
        clusters = parse_mibig_clusters_txt(sample_clusters_txt)
        hits = [_hit("k___g1", "BGC0000001.5|c1|1-9|+|elsewhere|a|x", 90, 100)]
        counts: dict[str, KcbBgcCounts] = {}
        assert score_knownclusterblast_hits(hits, clusters, {"k___g1": 100}, counts=counts) == {}
        assert counts["k"].references_dropped_no_scored_pairing == 1 and counts["k"].references_ranked == 0

    def test_counting_never_changes_the_ranking(self, gliotoxin_inputs: dict, tmp_path: Path):
        args = (gliotoxin_inputs["hits"], gliotoxin_inputs["clusters"], gliotoxin_inputs["lengths"])
        plain = score_knownclusterblast_hits(*args, core_genes=gliotoxin_inputs["core_genes"])
        counts: dict[str, KcbBgcCounts] = {}
        counted = score_knownclusterblast_hits(*args, core_genes=gliotoxin_inputs["core_genes"], counts=counts)
        assert counted == plain and plain
        # The real DIAMOND rows of the gliotoxin region (tests/fixtures/mibig/README.md): 2 680 rows,
        # 21 of the 32 proteins with a row, 30 rows past both thresholds, 13 references with a row,
        # 3 of them with a single query hit and 10 ranked, antiSMASH's own `total_hits`.
        tally = counts["gliotoxin"]
        assert tally == KcbBgcCounts(
            raw_rows=2680,
            queries_with_raw_rows=21,
            removed_by_identity=2031,
            removed_by_coverage=5,
            removed_by_both=614,
            rows_kept=30,
            queries_with_rows_kept=14,
            references_with_rows=13,
            references_dropped_single_query_hit=3,
            references_ranked=10,
        )
        assert tally.references_ranked == len(plain["gliotoxin"]) == gliotoxin_inputs["expected"]["total_hits"]
        assert _row_partition_holds(tally)

        clusters_file = tmp_path / "clusters.txt"
        clusters_file.write_text(EDGE_CLUSTERS)
        edge = [_hit(f"{bgc}___{cds}", sub, ident, length, bits) for bgc, cds, sub, ident, length, bits in EDGE_HITS]
        edge_clusters = parse_mibig_clusters_txt(clusters_file)
        edge_lengths = {h["qseqid"]: 100 for h in edge}
        plain_edge = score_knownclusterblast_hits(edge, edge_clusters, edge_lengths, EDGE_CORE_GENES)
        edge_counts: dict[str, KcbBgcCounts] = {}
        counted_edge = score_knownclusterblast_hits(edge, edge_clusters, edge_lengths, EDGE_CORE_GENES, counts=edge_counts)
        assert counted_edge == plain_edge
        assert set(edge_counts) == {"r1", "r2"}
        assert all(_row_partition_holds(t) for t in edge_counts.values())
        assert edge_counts["r1"].duplicate_rows == 1  # q6 hits d1 twice

    def test_count_fields_are_the_dataclass_fields(self):
        assert KCB_COUNT_FIELDS == tuple(KcbBgcCounts.__dataclass_fields__)


class TestQueryProteinCounts:
    """T109: the proteins that are not queried are counted by reason, and the source is named."""

    def test_dropped_proteins_are_counted_by_reason(self):
        genes = ("OK_1", "SHORT", "NONE", "ABSENT")
        assembly = _assembly(
            (1, genes),
            proteins={"OK_1": PROTEIN, "SHORT": "MSHORT", "NONE": "", "ABSENT": None},  # MSHORT: 6 aa < 10
            scaffold="s1",
        )
        bgc = RawBGC(tool_name="funbgcex", original_id="B1", scaffold="s1", start=1, end=len(genes) * GENE_BP, raw_class="PKS")
        found = collect_bgc_cds_proteins("k", bgc, assembly)
        assert found.proteins == [("k___OK_1", PROTEIN)]
        assert found.source == "assembly"
        assert (found.dropped_too_short, found.dropped_no_translation, found.dropped_duplicate_name) == (1, 2, 0)
        assert {item["cds"]: item["source"] for item in found.untranslatable} == {"NONE": "assembly", "ABSENT": "assembly"}
        assert all(item["reason"].endswith("none can be derived: internal stop codon") for item in found.untranslatable)
        assert extract_bgc_cds_proteins("k", bgc, assembly) == found.proteins

    def test_the_parsers_gene_annotations_are_no_protein_source(self, tmp_path: Path):
        """T366: ``RawBGC.gene_annotations`` hold the gene roles antiSMASH and CoreFinder parse, never a
        protein, so a BGC with no region GenBank and no assembly CDS in its span has no query protein,
        and its genes are not counted as CDS without a translation."""
        region = AntiSMASHParser().parse(FIXTURES / "antismash", "fixture")[0]
        assert region.gene_annotations
        assert {key for ann in region.gene_annotations.values() for key in ann} == {"is_core", "is_tailoring", "function"}
        region.gbk_path = tmp_path / "gone.gbk"
        region.gene_annotations["STRAY"] = {"translation": PROTEIN}  # no parser writes it; nothing reads it

        found = collect_bgc_cds_proteins("k", region)

        assert (found.proteins, found.source) == ([], None)
        assert (found.untranslatable, found.dropped_no_translation) == ([], 0)
        assert "FileNotFoundError" in (found.region_gbk_problem or "")

    def test_a_name_seen_twice_is_kept_once_and_counted(self):
        seq = Seq("ATG" * 30)
        rec = SeqRecord(seq, id="s1")
        for _ in range(2):
            rec.features.append(
                SeqFeature(
                    FeatureLocation(0, 60, strand=1),
                    type="CDS",
                    qualifiers={"locus_tag": ["G1"], "translation": ["MAIVMGRKKKKLLLL"]},
                )
            )
        bgc = RawBGC(tool_name="funbgcex", original_id="B1", scaffold="s1", start=1, end=90, raw_class="PKS")
        found = collect_bgc_cds_proteins("k", bgc, {"s1": rec})
        assert len(found.proteins) == 1 and found.source == "assembly"
        assert found.dropped_duplicate_name == 1

    def test_a_bgc_without_any_protein_has_no_source(self):
        bgc = RawBGC(tool_name="smips", original_id="B1", scaffold="s1", start=1, end=9, raw_class="x")
        found = collect_bgc_cds_proteins("k", bgc)
        assert (found.proteins, found.source) == ([], None)
        assert (found.untranslatable, found.region_gbk_problem) == ([], None)

    def test_a_cds_whose_translation_cannot_be_derived_is_listed_with_its_reason(self):
        """T114: each CDS that falls out for lack of a protein is named, with why, never dropped unseen."""
        coding = "ATGAAGGTCCTCGTTCTAGGCTCGGGAGGCATCGGAAGCCGTTGA"  # MKVLVLGSGGIGSR*
        rec = SeqRecord(Seq(coding + "ZZZ" * 5 + "TAAATGATG" + "ATG" * 4), id="s1")

        def cds(start: int, end: int, name: str, **qualifiers) -> SeqFeature:
            return SeqFeature(
                FeatureLocation(start, end, strand=1), type="CDS", qualifiers={"locus_tag": [name], **qualifiers}
            )

        rec.features = [
            cds(0, 45, "DERIVED"),  # no /translation: derived from its nucleotides
            cds(0, 45, "DECLARED", translation=["MTESTPROTEINSEQUENCELONG12345"]),
            cds(45, 60, "BAD_CODON"),  # ZZZ is no codon: Bio.Data.CodonTable.TranslationError
            cds(60, 69, "STOP_FIRST"),  # TAA ATG ATG: nothing before the first stop
            SeqFeature(
                CompoundLocation([FeatureLocation(0, 9, strand=1, ref="OTHER"), FeatureLocation(12, 21, strand=1)]),
                type="CDS",
                qualifiers={"locus_tag": ["OTHER_SEQUENCE"]},
            ),  # ValueError: the feature references another sequence
        ]
        bgc = RawBGC(tool_name="funbgcex", original_id="B1", scaffold="s1", start=1, end=81, raw_class="PKS")

        found = collect_bgc_cds_proteins("k", bgc, {"s1": rec})

        assert [name for name, _ in found.proteins] == ["k___DERIVED", "k___DECLARED"]
        assert dict(found.proteins)["k___DERIVED"] == "MKVLVLGSGGIGSR"
        assert found.source == "assembly" and found.dropped_no_translation == 3
        reasons = {item["cds"]: item["reason"] for item in found.untranslatable}
        assert set(reasons) == {"BAD_CODON", "STOP_FIRST", "OTHER_SEQUENCE"}
        assert {item["source"] for item in found.untranslatable} == {"assembly"}
        assert reasons["BAD_CODON"].startswith("no /translation and none can be derived: translation failed (") and "ZZZ" in reasons["BAD_CODON"]
        assert reasons["STOP_FIRST"] == "no /translation and none can be derived: internal stop codon"
        assert reasons["OTHER_SEQUENCE"].startswith("no /translation and none can be derived: feature location could not be extracted (")
        assert "another sequence" in reasons["OTHER_SEQUENCE"]

    def test_a_cds_with_no_strand_is_not_translated_forward_and_is_listed(self):
        """T176: ``SeqFeature.extract`` reads a part with strand 0 or None forward, an orientation nobody recorded.

        A CDS with such a part and no declared /translation is named in ``untranslatable`` instead of
        sending an invented protein to DIAMOND; a declared /translation is kept, and a CDS whose parts
        lie on both strands is still read part by part.
        """
        coding = "ATGAAGGTCCTCGTTCTAGGCTCGGGAGGCATCGGAAGCCGTTGA"  # MKVLVLGSGGIGSR*
        rec = SeqRecord(Seq(coding[:21] + "A" * 27 + str(Seq(coding[21:]).reverse_complement())), id="s1")

        def cds(location, name: str, **qualifiers) -> SeqFeature:
            return SeqFeature(location, type="CDS", qualifiers={"locus_tag": [name], **qualifiers})

        rec.features = [
            cds(FeatureLocation(0, 21, strand=1), "FORWARD"),
            cds(CompoundLocation([FeatureLocation(0, 21, strand=1), FeatureLocation(48, 72, strand=-1)]), "BOTH"),
            cds(FeatureLocation(0, 45, strand=0), "ZERO"),
            cds(FeatureLocation(0, 45, strand=None), "NONE"),
            cds(FeatureLocation(0, 45, strand=0), "DECLARED", translation=["MTESTPROTEINSEQUENCELONG12345"]),
        ]
        bgc = RawBGC(tool_name="funbgcex", original_id="B1", scaffold="s1", start=1, end=72, raw_class="PKS")

        found = collect_bgc_cds_proteins("k", bgc, {"s1": rec})

        assert dict(found.proteins) == {
            "k___BOTH": "MKVLVLGSGGIGSR",
            "k___DECLARED": "MTESTPROTEINSEQUENCELONG12345",
        }  # FORWARD is 7 aa: below the 10 aa floor, as before
        assert found.dropped_too_short == 1
        reasons = {item["cds"]: item["reason"] for item in found.untranslatable}
        assert set(reasons) == {"ZERO", "NONE"} and found.dropped_no_translation == 2
        assert all("strand unknown" in reason for reason in reasons.values())

    CODING = "ATGAAGGTCCTCGTTCTAGGCTCGGGAGGCATCGGAAGCCGTTGA"  # MKVLVLGSGGIGSR* (standard table), 45 nt

    @classmethod
    def _found(cls, features, sequence: str, scaffold: str = "s1"):
        """``collect_bgc_cds_proteins`` over a one-record assembly of ``sequence`` holding ``features`` (no /translation anywhere)."""
        rec = SeqRecord(Seq(sequence), id=scaffold)
        rec.features = features
        bgc = RawBGC(tool_name="funbgcex", original_id="B1", scaffold=scaffold, start=1, end=len(sequence), raw_class="PKS")
        return collect_bgc_cds_proteins("k", bgc, {scaffold: rec})

    @staticmethod
    def _cds(start: int, end: int, name: str, strand: int = 1, **qualifiers) -> SeqFeature:
        return SeqFeature(
            FeatureLocation(start, end, strand=strand), type="CDS", qualifiers={"locus_tag": [name], **{k: [v] for k, v in qualifiers.items()}}
        )

    def test_the_fallback_translation_honours_codon_start(self):
        """T444: a CDS with no /translation is translated from the base its /codon_start names (INSDC: 1, 2 or 3), as Biopython's own CDS
        translation does, not from its first base (the standard table from base 1 sent DIAMOND the protein of another frame)."""
        lead = {1: "", 2: "G", 3: "GC"}
        for codon_start in (2, 3):
            leading = lead[codon_start]
            found = self._found(
                [self._cds(0, len(leading) + 45, "DECLARED", codon_start=str(codon_start)), self._cds(0, len(leading) + 45, "FIRST_BASE")],
                leading + self.CODING,
            )
            proteins = dict(found.proteins)
            assert proteins["k___DECLARED"] == "MKVLVLGSGGIGSR", codon_start
            assert proteins.get("k___FIRST_BASE") != proteins["k___DECLARED"]  # what the CDS read before: another frame (the wrong protein, or none)
            # on the minus strand the transcript starts at the other end of the location: the same protein from the reverse complement
            reverse = str(Seq(leading + self.CODING).reverse_complement())
            minus = self._found([self._cds(0, len(reverse), "MINUS", strand=-1, codon_start=str(codon_start))], reverse)
            assert dict(minus.proteins) == {"k___MINUS": "MKVLVLGSGGIGSR"}, codon_start
        # codon_start 1 (and none) is the first base: unchanged
        plain = self._found([self._cds(0, 45, "ONE", codon_start="1"), self._cds(0, 45, "NONE")], self.CODING)
        assert dict(plain.proteins) == {"k___ONE": "MKVLVLGSGGIGSR", "k___NONE": "MKVLVLGSGGIGSR"}

    def test_the_fallback_translation_honours_transl_table(self):
        """T444: /transl_table 4 (Mycoplasma: TGA is Trp) turns a TGA that the standard table reads as an internal stop into a W; without
        the qualifier the same CDS has no protein and says why."""
        # ATG AAG TGA GTC CTC GTT CTA GGC TCG GGA GGC ATC GGA TGA AGC TAA
        sequence = "ATGAAGTGAGTCCTCGTTCTAGGCTCGGGAGGCATCGGATGAAGCTAA"
        found = self._found(
            [self._cds(0, 48, "TABLE4", transl_table="4"), self._cds(0, 48, "STANDARD"), self._cds(0, 48, "TABLE11", transl_table="11")],
            sequence,
        )
        assert dict(found.proteins)["k___TABLE4"] == "MKWVLVLGSGGIGWS"
        reasons = {item["cds"]: item["reason"] for item in found.untranslatable}
        assert reasons["STANDARD"] == "no /translation and none can be derived: internal stop codon"
        assert reasons["TABLE11"] == reasons["STANDARD"]  # table 11 reads TGA as a stop too
        assert found.dropped_no_translation == 2

    def test_a_frame_that_does_not_translate_is_listed_with_its_reason_not_dropped(self):
        """T444: an invalid /codon_start, a location too short for one codon after it, an unknown /transl_table and a pseudogene without a
        /translation each name their CDS and say why; a declared /translation is kept for a pseudogene."""
        features = [
            self._cds(0, 45, "GOOD"),
            self._cds(0, 45, "BAD_START_NUMBER", codon_start="4"),
            self._cds(0, 45, "BAD_START_TEXT", codon_start="two"),
            self._cds(0, 4, "TOO_SHORT", codon_start="3"),
            self._cds(0, 45, "BAD_TABLE", transl_table="99"),
            SeqFeature(FeatureLocation(0, 45, strand=1), type="CDS", qualifiers={"locus_tag": ["PSEUDO"], "pseudo": [None]}),
            SeqFeature(
                FeatureLocation(0, 45, strand=1),
                type="CDS",
                qualifiers={"locus_tag": ["PSEUDO_DECLARED"], "pseudo": [None], "translation": [PROTEIN]},
            ),
        ]
        found = self._found(features, self.CODING)
        assert dict(found.proteins) == {"k___GOOD": "MKVLVLGSGGIGSR", "k___PSEUDO_DECLARED": PROTEIN}
        reasons = {item["cds"]: item["reason"] for item in found.untranslatable}
        assert set(reasons) == {"BAD_START_NUMBER", "BAD_START_TEXT", "TOO_SHORT", "BAD_TABLE", "PSEUDO"}
        assert "invalid /codon_start qualifier (4)" in reasons["BAD_START_NUMBER"]
        assert "invalid /codon_start qualifier ('two')" in reasons["BAD_START_TEXT"]
        assert "fewer than one complete codon" in reasons["TOO_SHORT"]
        assert "translation failed" in reasons["BAD_TABLE"]
        assert reasons["PSEUDO"] == "no /translation and the CDS is flagged /pseudo or /pseudogene"
        assert found.dropped_no_translation == 5 and found.untranslatable[0]["source"] == "assembly"

    def test_the_region_genbank_fallback_translates_the_same_way(self, tmp_path: Path):
        """T444: the region GenBank is read by the same function, so its CDS without /translation follow /codon_start too."""
        rec = SeqRecord(Seq("G" + self.CODING), id="R1", name="R1", annotations={"molecule_type": "DNA"})
        rec.features = [self._cds(0, 46, "SHIFTED", codon_start="2"), self._cds(0, 46, "UNSHIFTED")]
        path = tmp_path / "region001.gbk"
        SeqIO.write(rec, path, "genbank")
        bgc = RawBGC(tool_name="antismash", original_id="r1", scaffold="R1", start=1, end=46, raw_class="x", gbk_path=path)
        found = collect_bgc_cds_proteins("k", bgc)
        proteins = dict(found.proteins)
        assert found.source == "region_gbk" and found.untranslatable == []
        assert proteins["k___SHIFTED"] == "MKVLVLGSGGIGSR" and proteins["k___UNSHIFTED"] != proteins["k___SHIFTED"]

    def test_the_real_region_genbank_is_read_without_a_problem(self):
        """The gliotoxin region of Af293 (real antiSMASH 8 output): 32 CDS, all with their /translation."""
        region = AntiSMASHParser().parse(FIXTURES / "antismash", "fixture")[0]
        found = collect_bgc_cds_proteins("gliotoxin", region)
        assert (found.source, len(found.proteins)) == ("region_gbk", 32)
        assert (found.region_gbk_problem, found.untranslatable) == (None, [])
        assert found.dropped_no_translation == found.dropped_too_short == found.dropped_duplicate_name == 0

    @staticmethod
    def _broken_region_genbank(directory: Path, kind: str) -> Path:
        """A region GenBank that cannot be used, of one of the ways a file goes wrong."""
        path = directory / f"region_{kind}.gbk"
        real = (FIXTURES / "antismash" / "NC_007199.1.region001.gbk").read_text(encoding="utf-8")
        if kind == "truncated":  # cut inside the feature table: Biopython raises ValueError
            path.write_text(real[: len(real) * 3 // 10], encoding="utf-8")
        elif kind == "second_record_truncated":  # a record whose CDS were already read, then a broken one
            rec = SeqRecord(Seq("ATG" * 20), id="R1", name="R1", annotations={"molecule_type": "DNA"})
            rec.features.append(
                SeqFeature(
                    FeatureLocation(0, 30, strand=1),
                    type="CDS",
                    qualifiers={"locus_tag": ["FROM_THE_FILE"], "translation": ["MTESTPROTEINSEQUENCELONG12345"]},
                )
            )
            SeqIO.write(rec, path, "genbank")
            with path.open("a", encoding="utf-8") as handle:
                handle.write("LOCUS       BROKEN                    60 bp    DNA     linear   UNK 01-JAN-2026\n")
                handle.write("FEATURES             Location/Qualifiers\n     CDS             join(1..3,")
        elif kind == "not_genbank":  # Biopython yields no record at all: no error to catch
            path.write_text("this is not a GenBank file\n", encoding="utf-8")
        elif kind == "not_utf8":
            path.write_bytes(b"LOCUS       X  10 bp\n\xff\xfe\n")
        return path  # "missing": never written

    @pytest.mark.parametrize(
        ("kind", "expected"),
        [
            ("truncated", "ValueError: Problem with"),
            ("second_record_truncated", "ValueError: Problem with 'CDS' feature"),
            ("not_genbank", "it holds no CDS feature"),
            ("not_utf8", "UnicodeDecodeError"),
            ("missing", "FileNotFoundError"),
        ],
    )
    def test_an_unreadable_region_genbank_is_reported_and_replaced_not_mixed(self, tmp_path: Path, kind: str, expected: str):
        """T114: the file and the error are recorded, the proteins come from the next source, and
        nothing already read from the failed file is kept alongside them."""
        region = self._broken_region_genbank(tmp_path, kind)
        bgc = RawBGC(
            tool_name="antiSMASH_8",
            original_id="region001",
            scaffold="s1",
            start=1,
            end=9,
            raw_class="PKS",
            gbk_path=region,
        )

        found = collect_bgc_cds_proteins("k", bgc, _assembly((1, ["FALLBACK"]), proteins={"FALLBACK": PROTEIN}, scaffold="s1"))

        assert found.region_gbk_problem is not None
        assert found.region_gbk_problem.startswith(f"{region}: ") and expected in found.region_gbk_problem
        assert found.source == "assembly"
        assert found.proteins == [("k___FALLBACK", PROTEIN)]
        assert found.untranslatable == []

    def test_an_unreadable_region_genbank_with_no_other_source_leaves_no_protein(self, tmp_path: Path):
        bgc = RawBGC(
            tool_name="antiSMASH_8",
            original_id="region001",
            scaffold="s1",
            start=1,
            end=9,
            raw_class="PKS",
            gbk_path=tmp_path / "gone.gbk",
        )
        found = collect_bgc_cds_proteins("k", bgc)
        assert (found.proteins, found.source) == ([], None)
        assert "FileNotFoundError" in (found.region_gbk_problem or "")


def _diagnosed_bgc(original_id: str, *genes: str, hit: str | None = None, start: int = 1) -> RawBGC:
    """A FunBGCeX-like BGC whose span holds one :data:`GENE_BP` CDS per gene of the assembly that
    :func:`_assembly_of` builds (``1..9`` without genes)."""
    bgc = RawBGC(
        tool_name="funbgcex",
        original_id=original_id,
        scaffold="scaffold_1",
        start=start,
        end=start - 1 + len(genes) * GENE_BP if genes else start + 8,
        raw_class="PKS",
        all_genes=list(genes),
    )
    if hit:
        bgc.mibig_top_hit = {"accession": hit, "method": "upstream:antiSMASH@8.0.4"}
    return bgc


class TestSearchDiagnostics:
    """T109: the summary says what was queried, what DIAMOND returned and what each filter removed."""

    @pytest.fixture
    def database(self, tmp_path: Path) -> Path:
        """A database whose only reference is a four-protein Aflatoxin cluster (protA-protD)."""
        clusters = "BGC0000001.5\tAflatoxin\tc1\tPKS\tprotA;protB;protC;protD\tP1.1;P2.1;P3.1;P4.1\n"
        return _kcb_database(tmp_path / "databases", clusters_text=clusters)

    @pytest.fixture
    def gliotoxin_database(self, tmp_path: Path) -> Path:
        return _kcb_database(tmp_path / "gliotoxin-databases")

    def _search(self, bgcs, tmp_path: Path, database: Path, rows, **kwargs):
        """Annotate ``bgcs`` with DIAMOND replaced by ``rows``: (block written to the summary, out-param).

        The proteins come from the assembly of :func:`_assembly_of` unless ``assembly_records`` is given.
        """
        kwargs.setdefault("assembly_records", _assembly_of(bgcs))
        out_param: dict = {}
        replacement = {"side_effect": rows} if isinstance(rows, BaseException) else {"return_value": rows}
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", **replacement):
            annotate_raw_bgcs_with_mibig(
                bgcs, output_dir=tmp_path / "out", sample_name="s", custom_db_dir=database, diagnostics=out_param, **kwargs
            )
        summary = json.loads((tmp_path / "out" / "s_mibig_blast.json").read_text(encoding="utf-8"))
        assert summary["search"]["diagnostics"] == out_param
        return summary["search"]["diagnostics"]

    def test_the_block_tells_skipped_empty_and_searched_bgcs_apart(self, tmp_path: Path, database: Path):
        own = _diagnosed_bgc("region001", hit="BGC0000361.5")
        empty = RawBGC(tool_name="smips", original_id="a1", scaffold="scaffold_1", start=1, end=9, raw_class="x")
        searched = _diagnosed_bgc("BGC_1", "G1", "G2", "SHORT", start=101)  # no CDS of it in the span of `empty`
        bgcs = [own, empty, searched]
        block = self._search(bgcs, tmp_path, database, [], assembly_records=_assembly_of(bgcs, {"SHORT": "MSHORT"}))

        key = bgc_query_key(searched, 2, {})
        assert block["bgcs"] == {
            "seen": 3,
            "skipped_parser_hit": {"count": 1, "ids": ["funbgcex_scaffold_1_region001"]},
            "no_query_proteins": {"count": 1, "ids": ["smips_scaffold_1_a1"]},
            "region_gbk_unreadable": {"count": 0, "ids": []},
            "searched": 1,
            "ranked": 0,
        }
        assert block["query_proteins"] == {
            "queried": 2,
            "dropped_no_translation": 0,
            "dropped_too_short": 1,
            "dropped_duplicate_name": 0,
        }
        assert block["thresholds"] == {
            "evalue": 1e-5,
            "max_target_seqs": 10000,
            "min_perc_identity_exclusive": 45,
            "min_seq_coverage_exclusive": 40.0,
            "min_query_hits_multi_gene_reference": 2,
            "min_query_protein_length": 10,
            "reference_hits_kept_per_bgc": 10,
        }
        by_status = {row["status"]: row for row in block["per_bgc"]}
        assert set(by_status) == {"skipped_parser_hit", "no_query_proteins", "searched"}
        assert by_status["skipped_parser_hit"]["parser_hit_accession"] == "BGC0000361.5"
        assert by_status["skipped_parser_hit"]["diamond"] is None
        assert by_status["skipped_parser_hit"]["query_proteins"] is None
        assert by_status["no_query_proteins"]["protein_source"] is None and by_status["no_query_proteins"]["diamond"] is None
        assert (by_status["searched"]["bgc_key"], by_status["searched"]["protein_source"]) == (key, "assembly")
        assert by_status["searched"]["query_proteins"] == 2
        assert by_status["searched"]["diamond"] == asdict(KcbBgcCounts())

    def test_unreadable_region_genbank_and_untranslatable_cds_are_warned_once_and_recorded(
        self, tmp_path: Path, database: Path, caplog
    ):
        """T114: one warning per BGC and problem, naming the file, the error and the replacing source; the
        summary's per-BGC rows and the ``bgcs`` block carry the same."""
        real = (FIXTURES / "antismash" / "NC_007199.1.region001.gbk").read_text(encoding="utf-8")
        truncated = tmp_path / "region001.gbk"
        truncated.write_text(real[: len(real) // 3], encoding="utf-8")
        untranslatable = [f"NOTR{n}" for n in range(5)]
        broken = _diagnosed_bgc("BGC_1", "G1", "G2", *untranslatable)
        broken.gbk_path = truncated
        lonely = _diagnosed_bgc("BGC_2", start=5001)  # no CDS of the assembly in its span
        lonely.gbk_path = tmp_path / "gone.gbk"
        broken_key, lonely_key = bgc_query_key(broken, 0, {}), "funbgcex_scaffold_1_BGC_2"
        assembly = _assembly_of([broken], dict.fromkeys(untranslatable))  # no /translation, stop codons only

        with caplog.at_level("WARNING", logger="funsuite_bgc_np.mibig_blast"):
            block = self._search([broken, lonely], tmp_path, database, [], assembly_records=assembly)

        messages = [record.getMessage() for record in caplog.records]
        about_broken = [m for m in messages if m.startswith(f"{broken_key}: ")]
        assert len(about_broken) == 2  # once for the file, once for the CDS
        assert f"its region GenBank cannot be used ({truncated}: ValueError: " in about_broken[0]
        assert "the query proteins come from the CDS of the assembly that overlap its span instead" in about_broken[0]
        assert (
            "5 CDS without a derivable translation not searched: "
            "NOTR0 (no /translation and none can be derived: internal stop codon); "
        ) in about_broken[1]
        assert "; and 2 more (all listed in the summary" in about_broken[1]
        (about_lonely,) = [m for m in messages if m.startswith(f"{lonely_key}: ")]
        assert "no other source gave a protein, so nothing is searched for it" in about_lonely

        rows = {row["bgc_key"]: row for row in block["per_bgc"]}
        assert rows[broken_key]["region_gbk_problem"].startswith(f"{truncated}: ValueError: ")
        assert rows[broken_key]["protein_source"] == "assembly" and rows[broken_key]["query_proteins"] == 2
        assert [item["cds"] for item in rows[broken_key]["untranslatable_cds"]] == untranslatable
        assert {item["source"] for item in rows[broken_key]["untranslatable_cds"]} == {"assembly"}
        assert rows[lonely_key]["status"] == "no_query_proteins" and "FileNotFoundError" in rows[lonely_key]["region_gbk_problem"]
        assert block["bgcs"]["region_gbk_unreadable"] == {"count": 2, "ids": [broken_key, lonely_key]}
        assert block["query_proteins"]["dropped_no_translation"] == 5
        assert "2 whose region GenBank could not be read (proteins from another source)" in describe_mibig_search(block)

    def test_each_candidate_carries_what_the_search_did_for_it(self, tmp_path: Path, database: Path):
        """T444: every candidate BGC the search saw gets a ``mibig_search`` record (searched, no_query_proteins, skipped_parser_hit) with
        the counts and the CDS it could not translate, and it is the very row of the summary's ``per_bgc``."""
        own = _diagnosed_bgc("region001", hit="BGC0000361.5")
        # BGC_1: two proteins, one CDS without a /translation whose frame has an internal stop (not sent, listed with why)
        searched = _diagnosed_bgc("BGC_1", "G1", "G2", "NOTR", start=91)  # starts on a codon boundary: the sequence is stop codons only
        # BGC_2: its only CDS cannot be translated, so nothing is sent to DIAMOND for it
        hopeless = _diagnosed_bgc("BGC_2", "ONLY", start=1000)
        # BGC_3: no CDS inside its span
        empty = RawBGC(tool_name="smips", original_id="a1", scaffold="scaffold_1", start=5001, end=5009, raw_class="x")
        bgcs = [own, searched, hopeless, empty]
        assembly = _assembly_of(bgcs, {"NOTR": None, "ONLY": None})
        block = self._search(bgcs, tmp_path, database, [], assembly_records=assembly)

        assert own.mibig_search.status == "skipped_parser_hit" and own.mibig_search.parser_hit_accession == "BGC0000361.5"
        assert own.mibig_search.query_proteins is None and own.mibig_search.reason is None

        record = searched.mibig_search
        assert (record.status, record.reason, record.protein_source) == ("searched", None, "assembly")
        assert (record.tool_name, record.original_id, record.query_proteins) == ("funbgcex", "BGC_1", 2)
        assert record.dropped_no_translation == 1
        assert [(c.cds, c.source) for c in record.untranslatable_cds] == [("NOTR", "assembly")]
        assert record.untranslatable_cds[0].reason == "no /translation and none can be derived: internal stop codon"

        assert hopeless.mibig_search.status == "no_query_proteins" and hopeless.mibig_search.query_proteins == 0
        assert hopeless.mibig_search.reason == (
            "no protein to search: 1 CDS without a derivable translation "
            "(first: ONLY, no /translation and none can be derived: internal stop codon)"
        )
        assert empty.mibig_search.status == "no_query_proteins"
        assert empty.mibig_search.reason == "no protein to search: neither its region GenBank nor the assembly holds a CDS inside its span"

        # the same record is the summary's row (the report and the summary never disagree)
        rows = {row["bgc_key"]: row for row in block["per_bgc"]}
        for bgc in bgcs:
            row, record = rows[bgc.mibig_search.bgc_key], bgc.mibig_search
            assert row["status"] == record.status and row["reason"] == record.reason
            assert row["query_proteins"] == record.query_proteins
            assert (row["untranslatable_cds"] or []) == [c.model_dump() for c in record.untranslatable_cds]  # a parser-hit row lists none

    def test_a_reused_search_still_records_the_status_of_this_run(self, tmp_path: Path, database: Path):
        """T444: the rankings may be those of an earlier identical search, the extraction (and so the status) is always this run's."""
        first = _diagnosed_bgc("BGC_1", "G1", "G2")
        self._search([first], tmp_path, database, [])
        summary = tmp_path / "out" / "s_mibig_blast.json"
        again = _diagnosed_bgc("BGC_1", "G1", "G2")
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search") as diamond:
            annotate_raw_bgcs_with_mibig(
                [again], assembly_records=_assembly_of([again]), custom_db_dir=database, sample_name="s", reuse_summary=summary
            )
        diamond.assert_not_called()
        assert again.mibig_search.status == "searched" and again.mibig_search.query_proteins == 2

    def test_a_funbgcex_bgc_with_a_funbgcs_entry_is_searched_and_ranked_against_mibig(
        self, tmp_path: Path, database: Path
    ):
        """T134: FunBGCeX's "Similar BGC" (a FunBGCs-database entry) is not a MIBiG hit, so the BGC is
        searched like any other; the ranking becomes its ``mibig_top_hit`` and the entry stays put."""
        allbgcs = tmp_path / "funbgcex"
        allbgcs.mkdir()
        (allbgcs / "allBGCs.csv").write_text(
            ",Fungus,BGC no.,Scaffold,Start position,End position,Locus tag start,Locus tag end,"
            "Number of genes,Core enzymes,Duplicated fungal proteins,Duplicated human homologues,"
            "Similar BGC,Similarity score,Metabolite from similar BGC,Pfam domains\n"
            '0,Aspergillus fumigatus Af293,1,scaffold_1,1,180,G1,G2,2,PKS,none,none,FBGC00287,80,'
            'fumagillin/pseurotin,"[G1: KAsynt]"\n',
            encoding="utf-8",
        )
        (allbgcs / "funbgcex_manifest.json").write_text('{"version": "1.0.1"}', encoding="utf-8")
        funbgcex = FunBGCeXParser().parse(allbgcs, "s")[0]
        assert funbgcex.mibig_top_hit is None and funbgcex.all_genes == ["G1", "G2"]  # its proteins: the assembly's CDS
        entry = funbgcex.funbgcs_similar_bgc.model_copy()
        own = _diagnosed_bgc("region001", hit="BGC0000361.5")  # antiSMASH-like: a MIBiG hit already

        key = bgc_query_key(funbgcex, 1, {})
        lengths = len(PROTEIN) + 2
        rows = [
            _hit(f"{key}___G1", "BGC0000001.5|c1|1-100|+|protA|annot|P1.1", 90, lengths),
            _hit(f"{key}___G2", "BGC0000001.5|c1|1-100|+|protB|annot|P2.1", 90, lengths),
        ]
        block = self._search([own, funbgcex], tmp_path, database, rows)

        assert block["bgcs"]["skipped_parser_hit"] == {"count": 1, "ids": ["funbgcex_scaffold_1_region001"]}
        assert block["bgcs"]["searched"] == 1 and block["bgcs"]["ranked"] == 1
        assert [row["status"] for row in block["per_bgc"]] == ["skipped_parser_hit", "searched"]
        assert funbgcex.mibig_top_hit["accession"] == "BGC0000001.5"
        assert funbgcex.mibig_top_hit["cluster_type"] == "PKS"
        assert funbgcex.mibig_top_hit["method"] == "upstream:antismash-kcb-algorithm@8.0.4"
        assert funbgcex.funbgcs_similar_bgc == entry  # FunBGCeX's own entry is untouched
        assert own.mibig_top_hit["accession"] == "BGC0000361.5"

    def test_nothing_queried_is_not_diamond_returning_nothing(self, tmp_path: Path, database: Path):
        own = _diagnosed_bgc("region001", hit="BGC0000361.5")
        empty = RawBGC(tool_name="smips", original_id="a1", scaffold="scaffold_1", start=1, end=9, raw_class="x")
        nothing = self._search([own, empty], tmp_path, database, AssertionError("nothing to search"))
        assert nothing["outcome"] == "nothing_queried"
        assert nothing["diamond"] == {"status": "nothing_queried"}

        returned_nothing = self._search([_diagnosed_bgc("BGC_1", "G1")], tmp_path, database, [])
        assert returned_nothing["outcome"] == "diamond_returned_no_rows"
        assert returned_nothing["diamond"]["status"] == "ran" and returned_nothing["diamond"]["raw_rows"] == 0

    def test_each_stage_that_can_end_the_search_has_its_own_outcome(self, tmp_path: Path, database: Path):
        def bgc() -> RawBGC:
            return _diagnosed_bgc("BGC_1", "G1", "G2")

        key = bgc_query_key(bgc(), 0, {})
        lengths = len(PROTEIN) + 2
        a = "BGC0000001.5|c1|1-100|+|protA|annot|P1.1"
        b = "BGC0000001.5|c1|1-100|+|protB|annot|P2.1"

        filtered = self._search([bgc()], tmp_path, database, [_hit(f"{key}___G1", a, 30, lengths)])
        assert filtered["outcome"] == "all_rows_filtered"
        assert (filtered["diamond"]["raw_rows"], filtered["diamond"]["removed_by_identity"], filtered["diamond"]["rows_kept"]) == (1, 1, 0)

        dropped = self._search([bgc()], tmp_path, database, [_hit(f"{key}___G1", a, 90, lengths)])
        assert dropped["outcome"] == "all_references_dropped"  # one hit on a four-protein reference
        assert dropped["diamond"]["rows_kept"] == 1 and dropped["diamond"]["references_with_rows"] == 1
        assert dropped["diamond"]["references_dropped_single_query_hit"] == 1

        ranked = self._search(
            [bgc()], tmp_path, database, [_hit(f"{key}___G1", a, 90, lengths), _hit(f"{key}___G2", b, 90, lengths)]
        )
        assert ranked["outcome"] == "ranked"
        assert ranked["diamond"]["references_ranked"] == 1 and ranked["bgcs"]["ranked"] == 1
        assert ranked["diamond"]["queries_with_raw_rows"] == 2 and ranked["diamond"]["queries_with_rows_kept"] == 2

    def test_the_gliotoxin_region_is_ranked_and_counted(self, tmp_path: Path, gliotoxin_database: Path):
        region = AntiSMASHParser().parse(FIXTURES / "antismash", "fixture")[0]
        region.mibig_top_hit = None  # the fixture has no KnownClusterBlast of its own; make it explicit
        out_param: dict = {}
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=_fixture_diamond):
            annotate_raw_bgcs_with_mibig(
                [region], output_dir=tmp_path / "out", sample_name="s", custom_db_dir=gliotoxin_database, diagnostics=out_param
            )
        diamond = out_param["diamond"]
        assert out_param["outcome"] == "ranked"
        assert (diamond["raw_rows"], diamond["rows_kept"], diamond["references_ranked"]) == (2680, 30, 10)
        assert out_param["bgcs"]["ranked"] == 1 and len(region.metadata["mibig_hits"]) == 10
        assert out_param["query_proteins"]["queried"] == out_param["per_bgc"][0]["query_proteins"] == 32
        assert out_param["per_bgc"][0]["protein_source"] == "region_gbk"

    def test_a_reused_search_keeps_the_counts_of_the_summary_it_reuses(self, tmp_path: Path, database: Path):
        bgcs = [_diagnosed_bgc("BGC_1", "G1", "G2")]
        key = bgc_query_key(bgcs[0], 0, {})
        rule = tmp_path / "rule"
        rows = [_hit(f"{key}___G1", "BGC0000001.5|c1|1-9|+|protA|a|P1.1", 30, len(PROTEIN) + 2)]
        assembly = _assembly_of(bgcs)
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", return_value=rows):
            annotate_raw_bgcs_with_mibig(bgcs, assembly, output_dir=rule, sample_name="s", custom_db_dir=database)
        rule_json = rule / "s_mibig_blast.json"
        recorded = json.loads(rule_json.read_text(encoding="utf-8"))["search"]["diagnostics"]
        assert recorded["diamond"]["removed_by_identity"] == 1

        out_param: dict = {}
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=AssertionError("searched again")):
            annotate_raw_bgcs_with_mibig(
                bgcs, assembly, output_dir=tmp_path / "out", sample_name="s", custom_db_dir=database, reuse_summary=rule_json, diagnostics=out_param
            )
        assert out_param == recorded
        assert json.loads((tmp_path / "out" / "s_mibig_blast.json").read_text(encoding="utf-8"))["reused_from"] == str(rule_json)

    def test_a_reused_summary_without_diagnostics_stays_reusable_and_says_so(self, tmp_path: Path, database: Path):
        """A T98 summary has a ``search`` record and no ``diagnostics``: still reused, counts not recorded."""
        bgcs = [_diagnosed_bgc("BGC_1", "G1", "G2")]
        key = bgc_query_key(bgcs[0], 0, {})
        rows = [
            _hit(f"{key}___G1", "BGC0000001.5|c1|1-9|+|protA|a|P1.1", 90, len(PROTEIN) + 2),
            _hit(f"{key}___G2", "BGC0000001.5|c1|1-9|+|protB|a|P2.1", 90, len(PROTEIN) + 2),
        ]
        rule = tmp_path / "rule"
        assembly = _assembly_of(bgcs)
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", return_value=rows):
            annotate_raw_bgcs_with_mibig(bgcs, assembly, output_dir=rule, sample_name="s", custom_db_dir=database)
        rule_json = rule / "s_mibig_blast.json"
        legacy = json.loads(rule_json.read_text(encoding="utf-8"))
        del legacy["search"]["diagnostics"]  # what T98 wrote
        rule_json.write_text(json.dumps(legacy), encoding="utf-8")

        fresh = [_diagnosed_bgc("BGC_1", "G1", "G2")]
        out_param: dict = {}
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=AssertionError("searched again")):
            count = annotate_raw_bgcs_with_mibig(
                fresh, assembly, output_dir=tmp_path / "out", sample_name="s", custom_db_dir=database, reuse_summary=rule_json, diagnostics=out_param
            )
        assert count == 1 and fresh[0].mibig_top_hit["accession"] == "BGC0000001.5"  # the rankings were reused
        assert out_param["outcome"] == "not_recorded" and out_param["diamond"] == {"status": "not_recorded"}
        assert out_param["bgcs"]["searched"] == 1 and out_param["bgcs"]["ranked"] == 1
        assert out_param["per_bgc"][0]["diamond"] is None
        assert "not recorded" in describe_mibig_search(out_param)

    def test_diagnostics_are_not_part_of_the_reuse_key(self, tmp_path: Path, database: Path):
        from funsuite_bgc_np.mibig_blast import MIBIG_REUSE_FIELDS, mibig_search_record

        record = mibig_search_record(database / "knownclusterblast" / "4.0" / "proteins.dmnd", database / "knownclusterblast" / "4.0" / "clusters.txt", 1e-5, [], {})
        assert "diagnostics" not in MIBIG_REUSE_FIELDS and "diagnostics" not in record

    def test_the_log_sentence_says_what_the_numbers_count(self, tmp_path: Path, database: Path):
        bgcs = [_diagnosed_bgc("region001", hit="BGC0000361.5"), _diagnosed_bgc("BGC_1", "G1", "G2")]
        key = bgc_query_key(bgcs[1], 1, {})
        rows = [_hit(f"{key}___G1", "BGC0000001.5|c1|1-9|+|protA|a|P1.1", 30, len(PROTEIN) + 2)]
        sentence = describe_mibig_search(self._search(bgcs, tmp_path, database, rows))
        assert sentence == (
            "MIBiG search: 0 BGC(s) ranked, 1 searched (2 protein(s)), 1 skipped because a parser had "
            "already set a MIBiG hit; DIAMOND returned 1 row(s), 0 left after the identity/coverage filter, "
            "0 reference(s) with a row, 0 ranked"
        )
        nothing = describe_mibig_search(self._search([bgcs[0]], tmp_path, database, []))
        assert "nothing was queried, so DIAMOND was not run" in nothing


# ------------------------------------------------------------------------------
# T148: `funsuite mibig-blast --only`, the directories the mibig_blast rule declares
# ------------------------------------------------------------------------------


class _ScopedDiamond:
    """Stands in for DIAMOND on a synthetic sample: records the BGCs it was asked about and gives
    the first two proteins of each two hits in one reference cluster (BGC0000293.3 of the fixture
    ``clusters.txt``), so every searched BGC is ranked and a reused ranking is a real one."""

    def __init__(self) -> None:
        self.searched: list[list[str]] = []  # per call: the BGC keys of its query proteins

    def __call__(self, query_fasta: Path, _dmnd: Path, **_kwargs) -> list[dict]:
        proteins: dict[str, list[tuple[str, int]]] = {}
        lines = query_fasta.read_text().splitlines()
        for header, sequence in zip(lines[::2], lines[1::2], strict=True):
            key, _gene = header[1:].split("___", 1)
            proteins.setdefault(key, []).append((header[1:], len(sequence)))
        self.searched.append(list(proteins))
        subjects = (
            "BGC0000293.3|c1|1-300|+|NFIA_055290|acetylaszonalenin|EAW16180.1",
            "BGC0000293.3|c1|301-600|+|NFIA_055300|acetylaszonalenin|EAW16181.1",
        )
        return [
            {
                "qseqid": query_id,
                "sseqid": subject,
                "pident": 60.0,
                "length": length,
                "mismatch": 0,
                "gapopen": 0,
                "qstart": 1,
                "qend": length,
                "sstart": 1,
                "send": length,
                "evalue": 1e-20,
                "bitscore": 100.0,
            }
            for found in proteins.values()
            for (query_id, length), subject in zip(found[:2], subjects, strict=False)
        ]

    def tools_searched(self, call: int = -1) -> list[str]:
        """The tools whose BGCs one call queried (``antiSMASH_8``, ``icsbgc``), sorted."""
        return sorted({key.split("_scaffold_1_")[0] for key in self.searched[call]})


def _spliced_genbank(locus: str, length: int, features: str) -> str:
    """GenBank text: Biopython writes the header and ORIGIN, the feature table is spliced in."""
    from io import StringIO

    from Bio import SeqIO

    rec = SeqRecord(Seq("a" * length), id=locus, name=locus, description=".", annotations={"molecule_type": "DNA"})
    out = StringIO()
    SeqIO.write([rec], out, "genbank")
    marker = "FEATURES             Location/Qualifiers\n"
    return out.getvalue().replace(marker, marker + features.rstrip("\n") + "\n")


def _cds(start: int, end: int, name: str, translation: str) -> str:
    return f'     CDS             {start}..{end}\n                     /locus_tag="{name}"\n                     /translation="{translation}"\n'


class _ScopedSample:
    """The sample of the T148 tests: antiSMASH's region and an icsBGC leftover, the real parsers."""

    SAMPLE = "SAMPLE_T148"

    @pytest.fixture
    def sample(self, tmp_path: Path, monkeypatch) -> Path:
        """antiSMASH's region file, the genome, and an icsBGC summary an earlier run left (the
        rule's ``tools.bgc_mining`` lists antismash only): both loci hold two proteins."""
        monkeypatch.delenv("FUNSUITE_MIBIG_DIR", raising=False)
        monkeypatch.delenv("MIBIG_DB_DIR", raising=False)
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *a, **k: None)
        sample_dir = tmp_path / "results" / self.SAMPLE
        (sample_dir / "antismash").mkdir(parents=True)
        region = (
            "     source          1..1000\n     region          1..1000\n"
            '                     /product="terpene"\n'
            + _cds(100, 400, "GENE_A", "MAAKLVGGRSTP")
            + _cds(500, 800, "GENE_B", "MEEKLVSSRTAP")
        )
        (sample_dir / "antismash" / "scaffold_1.region001.gbk").write_text(
            _spliced_genbank("scaffold_1", 1000, region), encoding="utf-8"
        )
        genome = (
            _cds(100, 400, "GENE_A", "MAAKLVGGRSTP")
            + _cds(500, 800, "GENE_B", "MEEKLVSSRTAP")
            + _cds(1500, 1800, "GENE_C", "MCCKLVTTRGSP")
            + _cds(1900, 2200, "GENE_D", "MDDKLVNNRQAP")
        )
        (sample_dir / "genome.gbk").write_text(_spliced_genbank("scaffold_1", 3000, genome), encoding="utf-8")
        leftover = sample_dir / "icsbgc"
        leftover.mkdir()
        (leftover / f"{self.SAMPLE}_ics_summary.json").write_text(
            json.dumps(
                [{"cluster_id": "ics_001", "contig": "scaffold_1", "start": 1400, "end": 2300, "anchor_locus_tag": "GENE_C"}]
            ),
            encoding="utf-8",
        )
        return sample_dir.resolve()

    @pytest.fixture
    def db(self, tmp_path: Path) -> Path:
        return _kcb_database(tmp_path / "databases")

    @staticmethod
    def _add_a_spanless_prediction(monkeypatch) -> None:
        """``extract_predictions`` also returns a record that locates no BGC (start 0), as
        CoreFinder's gene-role summaries do when a parser is pointed at them."""
        from funsuite_bgc_np.consolidation import ConsolidationEngine

        real = ConsolidationEngine.extract_predictions

        def with_a_spanless_record(self, *args, **kwargs):
            raw_bgcs, captains, tools = real(self, *args, **kwargs)
            raw_bgcs.append(
                RawBGC(
                    tool_name="corefinder",
                    original_id="region001",
                    raw_class="terpene",
                    scaffold="scaffold_1",
                    start=0,
                    end=0,
                    core_genes=["GENE_A"],
                )
            )
            return raw_bgcs, captains, tools

        monkeypatch.setattr(ConsolidationEngine, "extract_predictions", with_a_spanless_record)

    def _rule(self, sample: Path, db: Path, diamond: _ScopedDiamond, only=None, out: Path | None = None) -> Path:
        """What the ``mibig_blast`` rule runs: the search alone, into ``mibig_blast/``."""
        from funsuite_bgc_np.consolidation import ConsolidationEngine

        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=diamond):
            return ConsolidationEngine().mibig_blast_sample(
                sample, out or sample / "mibig_blast", mibig_db_dir=db, only=only
            )

class TestMibigBlastReadsOnlyTheDirectoriesItIsGiven(_ScopedSample):
    """T148: ``funsuite mibig-blast --only DIR[,DIR...]`` searches only the tool predictions of the
    named directories, as ``funsuite consolidate --only`` reads them (T146) and ``funsuite bigscape
    --only`` stages them (T133): a tool directory an earlier run left under the sample and the
    ``mibig_blast`` rule does not declare is not searched as a current result. Without ``--only``
    every tool directory present is read, as before. The real parsers and ``extract_predictions``
    run here; only DIAMOND is replaced."""

    def test_without_only_every_tool_directory_present_is_searched(self, sample: Path, db: Path):
        diamond = _ScopedDiamond()
        summary = json.loads(self._rule(sample, db, diamond).read_text(encoding="utf-8"))

        assert diamond.tools_searched() == ["antiSMASH_8", "icsbgc"]
        assert "only" not in summary["search"]  # what a summary written before T148 looks like too
        assert sorted(summary["bgcs"]) == [
            "antiSMASH_8_scaffold_1_scaffold_1.region001",
            "icsbgc_scaffold_1_ics_001",
        ]

    def test_only_searches_the_named_directories_and_leaves_a_leftover_one_out(self, sample: Path, db: Path):
        diamond = _ScopedDiamond()
        summary = json.loads(self._rule(sample, db, diamond, only=["antismash"]).read_text(encoding="utf-8"))

        assert diamond.tools_searched() == ["antiSMASH_8"]
        assert list(summary["bgcs"]) == ["antiSMASH_8_scaffold_1_scaffold_1.region001"]
        assert summary["search"]["only"] == ["antismash"]
        assert summary["search"]["query_proteins"] == 2
        # the leftover is what the summary would hold without --only
        assert self._rule(sample, db, diamond, only=["icsbgc"], out=sample.parent / "o1")
        assert diamond.tools_searched() == ["icsbgc"]
        assert self._rule(sample, db, diamond, only=["antismash", "icsbgc"], out=sample.parent / "o2")
        assert diamond.tools_searched() == ["antiSMASH_8", "icsbgc"]

    def test_only_takes_names_relative_paths_and_absolute_paths_below_the_sample(self, sample: Path, db: Path):
        diamond = _ScopedDiamond()
        for index, only in enumerate((" antismash ", str(sample / "antismash"), "antismash/../antismash")):
            summary = self._rule(sample, db, diamond, only=[only], out=sample.parent / f"o{index}")
            assert diamond.tools_searched() == ["antiSMASH_8"]
            # recorded as the name below the sample, whichever way it was written
            assert json.loads(summary.read_text(encoding="utf-8"))["search"]["only"] == ["antismash"]

    def test_the_directories_of_other_steps_named_in_only_add_no_candidate(self, sample: Path, db: Path):
        """``consolidate --only`` passes the annotation directories too (T108's exclusions hold)."""
        for name in ("corefinder", "mibig_blast", "bigscape", "consolidated"):
            (sample / name).mkdir()
        diamond = _ScopedDiamond()
        declared = ["antismash", "corefinder", "mibig_blast", "bigscape", "consolidated"]
        self._rule(sample, db, diamond, only=declared, out=sample.parent / "out")
        assert diamond.tools_searched() == ["antiSMASH_8"]

    @pytest.mark.parametrize(
        ("only", "error", "message"),
        [
            (["antismash", "fbgm"], FileNotFoundError, "mibig-blast --only: 'fbgm' is not a directory under"),
            (["genome.gbk"], FileNotFoundError, "'genome.gbk' is not a directory under"),
            (["../elsewhere"], ValueError, "'../elsewhere' is not below the input directory"),
            ([], ValueError, "mibig-blast --only names no directory below"),
            (["", " "], ValueError, "mibig-blast --only names no directory below"),
        ],
    )
    def test_a_wrong_only_fails_naming_the_directory_before_any_work(
        self, sample: Path, db: Path, tmp_path: Path, monkeypatch, only, error, message
    ):
        from funsuite_bgc_np.consolidation import etl

        (sample.parent / "elsewhere").mkdir(exist_ok=True)
        monkeypatch.setattr(etl, "load_or_synthesize_genome_records", lambda *a, **k: pytest.fail("the genome was loaded"))
        monkeypatch.setattr(etl, "annotate_raw_bgcs_with_mibig", lambda *a, **k: pytest.fail("MIBiG search ran"))
        before = sorted(p.name for p in sample.iterdir())
        out = tmp_path / "out"

        with pytest.raises(error, match=message):
            self._rule(sample, db, _ScopedDiamond(), only=only, out=out)

        assert sorted(p.name for p in sample.iterdir()) == before and not out.exists()

    def test_a_prediction_without_a_span_is_not_searched_as_consolidation_does_not_search_it(
        self, sample: Path, db: Path, monkeypatch, caplog
    ):
        """Consolidation searches the candidates that carry a span (T108); the rule must too, or the
        summary holds a core-gene entry the consolidation's search lacks and is not reused."""
        self._add_a_spanless_prediction(monkeypatch)
        diamond = _ScopedDiamond()
        with caplog.at_level("WARNING"):
            summary = json.loads(self._rule(sample, db, diamond, only=["antismash"]).read_text(encoding="utf-8"))

        assert diamond.tools_searched() == ["antiSMASH_8"]
        assert "1 prediction(s) carry no span and are not candidate BGCs" in caplog.text
        assert [row["bgc_key"] for row in summary["search"]["diagnostics"]["per_bgc"]] == [
            "antiSMASH_8_scaffold_1_scaffold_1.region001"
        ]

    def test_the_cli_passes_only_and_refuses_a_wrong_one_before_any_work(
        self, sample: Path, db: Path, tmp_path: Path, capsys, monkeypatch
    ):
        from funsuite_bgc_np import cli
        from funsuite_bgc_np.cli import build_parser

        runs = itertools.count()  # a log directory per run: they are named by the second and the pid

        def command(*extra: str) -> list[str]:
            log_dir = str(tmp_path / f"logs{next(runs)}")
            return ["mibig-blast", str(sample), "--mibig-dir", str(db), "--cpus", "2", "--log-dir", log_dir, *extra]

        assert build_parser().parse_args(command("--only", "antismash, icsbgc")).only == "antismash, icsbgc"
        assert build_parser().parse_args(command()).only is None

        diamond = _ScopedDiamond()
        summary = sample / "mibig_blast" / f"{self.SAMPLE}_mibig_blast.json"
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=diamond):
            assert cli.main(command("--only", "antismash")) == 0
            limited = json.loads(summary.read_text(encoding="utf-8"))["search"]
            assert cli.main(command()) == 0
            everything = json.loads(summary.read_text(encoding="utf-8"))["search"]
        assert (diamond.tools_searched(0), diamond.tools_searched(1)) == (["antiSMASH_8"], ["antiSMASH_8", "icsbgc"])
        assert limited["only"] == ["antismash"] and "only" not in everything

        # a wrong --only is a usage error naming the directory, before the reporter, the pre-flight and the output
        shutil.rmtree(sample / "mibig_blast")
        monkeypatch.setattr(cli, "PipelineReporter", lambda *a, **k: pytest.fail("a reporter was created"))
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: pytest.fail("the pre-flight ran"))
        for only in ("fbgm", ""):
            with pytest.raises(SystemExit) as exit_info:
                cli.main(command("--only", only))
            assert exit_info.value.code == 2
        err = capsys.readouterr().err
        assert "mibig-blast --only: 'fbgm' is not a directory under" in err
        assert "mibig-blast --only names no directory below" in err
        assert not (sample / "mibig_blast").exists()


class TestConsolidationReusesTheRuleSummaryOfTheSameSearch(_ScopedSample):
    """T148: the ``mibig_blast`` rule (``--only`` its declared directories) and ``bgc_consolidation``
    (``--only`` those plus the annotation directories) ask for the same search, so consolidation
    reuses the rule's summary (T98) although a leftover directory is on disk. The reuse key is the
    query proteins, the database and the E-value, never the directories they were read from:
    ``search.only`` is provenance."""

    #: What ``run_consolidation.py`` passes for ``tools.bgc_mining: [antismash, corefinder, mibig_blast, bigscape, ...]``.
    DECLARED = ["antismash", "corefinder", "mibig_blast", "bigscape"]

    def _consolidate(self, sample: Path, db: Path, diamond: _ScopedDiamond, only=None):
        from funsuite_bgc_np.consolidation import consolidate_sample

        for name in ("corefinder", "bigscape"):
            (sample / name).mkdir(exist_ok=True)  # the rule outputs consolidation declares
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=diamond):
            return consolidate_sample(
                sample_dir=sample, assembly_path=sample / "genome.gbk", run_bigscape=False, mibig_db_dir=db, only=only
            )

    def _summary(self, sample: Path) -> dict:
        return json.loads((sample / "consolidated" / f"{self.SAMPLE}_mibig_blast.json").read_text(encoding="utf-8"))

    def test_the_rule_summary_of_the_declared_directories_is_reused_with_a_leftover_on_disk(self, sample: Path, db: Path):
        rule_summary = self._rule(sample, db, _ScopedDiamond(), only=["antismash"])
        rule = json.loads(rule_summary.read_text(encoding="utf-8"))
        before = _snapshot(sample / "mibig_blast")

        again = _ScopedDiamond()
        report = self._consolidate(sample, db, again, only=self.DECLARED)

        assert again.searched == []  # DIAMOND not run again
        assert _snapshot(sample / "mibig_blast") == before
        summary = self._summary(sample)
        assert summary["reused_from"] == str(rule_summary)
        assert summary["bgcs"] == rule["bgcs"] and rule["bgcs"]
        # the same search apart from the provenance the rule records and consolidation does not
        assert rule["search"]["only"] == ["antismash"]
        assert summary["search"] == {k: v for k, v in rule["search"].items() if k != "only"}
        assert report.tools_detected == ["antiSMASH_8"]
        assert [bgc.mibig_top_hit["accession"] for bgc in report.bgcs] == ["BGC0000293.3"]

    def test_the_rule_summary_of_every_directory_is_not_reused_by_a_consolidation_that_leaves_one_out(
        self, sample: Path, db: Path, caplog
    ):
        """What the rule did before T148 (the leftover searched) against T146's consolidation."""
        self._rule(sample, db, _ScopedDiamond())

        again = _ScopedDiamond()
        with caplog.at_level("WARNING", logger="funsuite_bgc_np.mibig_blast"):
            self._consolidate(sample, db, again, only=self.DECLARED)

        assert again.tools_searched() == ["antiSMASH_8"]  # searched again, without the leftover
        assert "its search differs in queries_sha256" in caplog.text
        assert self._summary(sample)["reused_from"] is None

    def test_scopes_that_give_other_queries_are_not_reused_and_the_reason_names_the_recorded_scope(
        self, sample: Path, db: Path, caplog
    ):
        self._rule(sample, db, _ScopedDiamond(), only=["antismash"])

        again = _ScopedDiamond()
        with caplog.at_level("WARNING", logger="funsuite_bgc_np.mibig_blast"):
            self._consolidate(sample, db, again)  # no --only: reads the leftover as well

        assert again.tools_searched() == ["antiSMASH_8", "icsbgc"]
        assert "its search differs in queries_sha256 (it searched the predictions of --only antismash)" in caplog.text
        assert self._summary(sample)["reused_from"] is None

    def test_reuse_reads_the_queries_and_not_the_directories_they_came_from(self, sample: Path, db: Path):
        """Both directories named on one side, no ``--only`` on the other: the same predictions,
        the same queries, so the summary is reused although the scopes are written differently."""
        self._rule(sample, db, _ScopedDiamond(), only=["antismash", "icsbgc"])

        again = _ScopedDiamond()
        report = self._consolidate(sample, db, again)

        assert again.searched == []
        assert self._summary(sample)["reused_from"] is not None
        assert report.tools_detected == ["antiSMASH_8", "icsbgc"]

    def test_a_summary_without_a_scope_is_reused_when_its_queries_match(self, sample: Path, db: Path):
        """A summary written before T148, or by a run without ``--only``, records no ``search.only``:
        it is reused exactly when its queries, database and E-value match, as before."""
        rule_summary = self._rule(sample, db, _ScopedDiamond(), only=["antismash"])
        legacy = json.loads(rule_summary.read_text(encoding="utf-8"))
        del legacy["search"]["only"]
        rule_summary.write_text(json.dumps(legacy), encoding="utf-8")

        again = _ScopedDiamond()
        self._consolidate(sample, db, again, only=self.DECLARED)
        assert again.searched == [] and self._summary(sample)["reused_from"] == str(rule_summary)

        # and it is not reused when its queries differ: it has no scope to name in the reason
        shutil.rmtree(sample / "consolidated")
        self._rule(sample, db, _ScopedDiamond())  # leftover included, no scope recorded
        again = _ScopedDiamond()
        self._consolidate(sample, db, again, only=self.DECLARED)
        assert again.tools_searched() == ["antiSMASH_8"]

    def test_a_prediction_without_a_span_does_not_stop_the_reuse(self, sample: Path, db: Path, monkeypatch):
        """Neither the rule nor consolidation searches it, so their summaries agree (before T148 the
        rule searched it: its core-gene entry made ``queries_sha256`` differ)."""
        self._add_a_spanless_prediction(monkeypatch)
        self._rule(sample, db, _ScopedDiamond(), only=["antismash"])

        again = _ScopedDiamond()
        self._consolidate(sample, db, again, only=self.DECLARED)

        assert again.searched == [] and self._summary(sample)["reused_from"] is not None

    def test_the_scope_is_not_a_reuse_field(self, tmp_path: Path):
        from funsuite_bgc_np.mibig_blast import MIBIG_REUSE_FIELDS, reusable_mibig_rankings

        assert "only" not in MIBIG_REUSE_FIELDS
        search = {name: name for name in MIBIG_REUSE_FIELDS}
        rankings = {"k1": [{"accession": "BGC0000001.5"}]}
        summary = tmp_path / "s_mibig_blast.json"

        def reuse(recorded: dict):
            summary.write_text(json.dumps({"search": recorded, "bgcs": rankings}))
            return reusable_mibig_rankings(summary, search)

        assert reuse({**search, "only": ["antismash"]}) == (rankings, "")
        assert reuse(dict(search)) == (rankings, "")
        other = {**search, "queries_sha256": "other"}
        assert reuse({**other, "only": ["antismash", "icsbgc"]}) == (
            None,
            "its search differs in queries_sha256 (it searched the predictions of --only antismash,icsbgc)",
        )
        assert reuse(other) == (None, "its search differs in queries_sha256")
        # the scope is named only for a difference in the queries
        assert reuse({**search, "evalue": "1e-10", "only": ["antismash"]}) == (None, "its search differs in evalue")
