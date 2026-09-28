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
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.consolidation.merger import RawBGC
from funsuite_bgc_np.consolidation.models import validate_method_label
from funsuite_bgc_np.consolidation.parsers.antismash import AntiSMASHParser
from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.mibig_blast import (
    KCB_METHOD,
    annotate_raw_bgcs_with_mibig,
    bgc_query_key,
    diamond_command,
    extract_bgc_cds_proteins,
    find_mibig_database,
    kcb_data_version,
    parse_blast_tabular,
    parse_kcb_subject,
    parse_mibig_clusters_txt,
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

        linearised = parse_kcb_subject(
            _hit("b___q", "BGC0000009.1|c1|10-20|+|linearised5-20|tagL|annot|nameL", 50, 50), 100
        )
        assert (linearised.name, linearised.annotation, linearised.locus_tag) == ("tagL", "annot", "nameL")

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
        top = ranked[0]
        assert top["score"] == top["hits"] + top["core_bonus"] + top["core_gene_hits"] + top["synteny_score"]
        assert top["method"] == KCB_METHOD
        assert top["data_version"] == "4.0"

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
            gene_annotations={
                "GENE_001": {"translation": "MTESTPROTEINSEQUENCELONG12345"},
                "GENE_002": {"translation": "MTESTPROTEINSEQUENCELONG67890"},
            },
        )
        key = bgc_query_key(raw_bgc, 0, {})
        mock_search.return_value = [
            _hit(f"{key}___GENE_001", "BGC0000001.5|c1|1-9|+|protA|annot|P1.1", 90.0, 29, 500.0),
            _hit(f"{key}___GENE_002", "BGC0000001.5|c1|1-9|+|protB|annot|P2.1", 80.0, 29, 400.0),
        ]

        out_dir = tmp_path / "mibig_out"
        count = annotate_raw_bgcs_with_mibig(
            raw_bgcs=[raw_bgc],
            assembly_records=None,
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
            gene_annotations={
                "GENE_001": {"translation": "MTESTPROTEINSEQUENCELONG12345"}
            },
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


def _kcb_database(root: Path, version: str = "4.0") -> Path:
    """An antiSMASH database root holding the fixture ``clusters.txt`` as KnownClusterBlast ``version``.

    ``proteins.dmnd`` is a placeholder: the tests below replace the DIAMOND search itself.
    """
    version_dir = root / "knownclusterblast" / version
    version_dir.mkdir(parents=True)
    (version_dir / "clusters.txt").write_bytes((MIBIG_FIXTURES / "clusters.txt").read_bytes())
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
        assert reusable_mibig_rankings(summary, search) == (None, "it records no search (written before T98)")

        summary.write_text("{not json")
        reused, why = reusable_mibig_rankings(summary, search)
        assert reused is None and why.startswith("it cannot be read")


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
        assert "it records no search (written before T98)" in caplog.text
        assert self._summary(sample)["reused_from"] is None

    def test_cli_mibig_dir_reaches_the_search_inside_consolidation(self, sample: Path, db: Path, tmp_path: Path, monkeypatch):
        """`funsuite consolidate --mibig-dir` names the database, ahead of FUNSUITE_MIBIG_DIR."""
        from funsuite_bgc_np.cli import main

        empty = tmp_path / "empty"
        empty.mkdir()
        monkeypatch.setenv("FUNSUITE_MIBIG_DIR", str(empty))  # would fail: the flag must win
        with patch("funsuite_bgc_np.mibig_blast.run_diamond_search", side_effect=_fixture_diamond):
            argv = ["consolidate", str(sample), "--skip-bigscape", "--log-dir", str(tmp_path / "logs")]
            assert main([*argv, "--mibig-dir", str(db)]) == 0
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
        argv = ["mine", str(genome), "--tools", "antismash"]
        assert cli.main([*argv, "--log-dir", str(tmp_path / "logs1"), "--mibig-dir", str(db)]) == 0
        assert captured["mibig_db_dir"] == db.resolve()
        assert cli.main([*argv, "--log-dir", str(tmp_path / "logs2")]) == 0
        assert captured["mibig_db_dir"] is None
