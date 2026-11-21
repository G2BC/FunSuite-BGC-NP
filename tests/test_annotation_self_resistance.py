"""The ``self_resistance`` annotator, the two-allele duplicated-core-gene test (T692, board decision 79, R2 of T689; ``docs/bgc_annotate.md`` §33.7).

Fast and small (AGENTS.md's rule): a twenty-marker synthetic BUSCO dataset whose profiles are real HMMER3 profiles built by pyhmmer, a handful of proteins of 90 residues, a fake
taxonomy. Nothing is installed, downloaded or read from the host. The acceptance of the card is ``TestAcceptance``: one marker present twice, once inside a BGC and once outside,
gives exactly one ``self_resistance_candidate`` row at E3 with both copy coordinates, the copy count and the boundary distance, and the gene's role is unchanged; with the second
copy removed a ``bgc_colocation`` row at E4 is written instead. On a single-sequence Gene Prediction input (T698's narrowing of T689 D5) an element whose BGC genes carry no marker copy is
``assessed`` with no row, and one whose BGC genes carry one writes neither row and records ``not_assessable: single_sequence_input``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from Bio import SeqIO

import self_resistance_testkit as kit
from test_annotation_runner import BGC_1, SAMPLE, _run, _write_tree

from funsuite_bgc_np import busco_lineages as busco
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import vocabulary
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, annotator_tools, default_annotator_names, load_scope
from funsuite_bgc_np.bgc_annotate import self_resistance as sr
from funsuite_bgc_np.bgc_annotate.annotator import BgcInput
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS
from funsuite_bgc_np.setup_tools import required_tools_for_step
from funsuite_bgc_np.taxonomy import CURRENT, UNKNOWN, Lineage, Resolution, TaxNode

# --------------------------------------------------------------------------- a fake taxonomy and the dataset


def _node(taxid: int, rank: str, name: str) -> TaxNode:
    return TaxNode(taxid, 1, rank, name)


FUNGI = (_node(2759, "domain", "Eukaryota"), _node(4751, "kingdom", "Fungi"), _node(4890, "phylum", "Ascomycota"))
EUROTIOMYCETES = (*FUNGI, _node(147545, "class", "Eurotiomycetes"), _node(746128, "species", "Aspergillus fumigatus"), _node(330879, "strain", "Aspergillus fumigatus Af293"))


class FakeTaxonomy:
    """``lineage()`` of the one taxid it knows; any other is unknown."""

    def __init__(self, nodes: tuple[TaxNode, ...] = EUROTIOMYCETES, known: int = 330879) -> None:
        self.nodes, self.known = nodes, known

    def lineage(self, taxid: int) -> Lineage:
        if int(taxid) in (self.known, self.nodes[-1].taxid):
            return Lineage(Resolution(int(taxid), self.nodes[-1].taxid, CURRENT), self.nodes)
        return Lineage(Resolution(int(taxid), None, UNKNOWN), ())

    def close(self) -> None:
        pass


@pytest.fixture(scope="session")
def dataset_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The synthetic datasets, built once (0.5 s): the class set, the phylum set and the kingdom fallback, each of twenty markers."""
    root = tmp_path_factory.mktemp("busco_synthetic")
    kit.write_dataset(root, kit.DATASET, kit.CLASS_TAXID)
    kit.write_dataset(root, kit.PHYLUM, kit.PHYLUM_TAXID)
    kit.write_dataset(root, kit.FALLBACK, kit.KINGDOM_TAXID)
    return root


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch, dataset_root: Path) -> FakeTaxonomy:
    """The datasets installed (``FUNSUITE_BUSCO_LINEAGES_DIR``) and an *Aspergillus fumigatus* taxonomy: what the pre-flight verifies on a real host."""
    monkeypatch.setenv("FUNSUITE_BUSCO_LINEAGES_DIR", str(dataset_root))
    taxonomy = FakeTaxonomy()
    monkeypatch.setattr(sr.Taxonomy, "open_installed", classmethod(lambda cls: taxonomy))
    return taxonomy


# --------------------------------------------------------------------------- a synthetic genome

#: marker 0 is present twice (in the BGC, diverged 15 %, and outside it, 5 %), marker 1 once inside the BGC, marker 2 once outside it; the rest match no marker
IN_0, IN_1 = kit.mutate(kit.seed(0), 0.15), kit.mutate(kit.seed(1), 0.05)
OUT_0, OUT_2 = kit.mutate(kit.seed(0), 0.05, 9), kit.mutate(kit.seed(2), 0.05)
GENES = (
    ("TST_0001", "XP_1.1", kit.cds(IN_0), IN_0, False),  # in the BGC, copy of marker 0
    ("TST_0002", "XP_2.1", kit.cds(IN_1), IN_1, False),  # in the BGC, the only copy of marker 1
    ("TST_0003", "XP_3.1", kit.cds(kit.unrelated(1)), kit.unrelated(1), False),  # in the BGC, no marker
    ("TST_0004", "XP_4.1", kit.cds(kit.unrelated(2)), kit.unrelated(2), False),  # outside
    ("TST_0005", "XP_5.1", kit.cds(OUT_0), OUT_0, False),  # outside: the second allele of marker 0
    ("TST_0006", "XP_6.1", kit.cds(OUT_2), OUT_2, False),  # outside: marker 2, no copy in a BGC
)
BGC_GENES = {BGC_1: ["TST_0001", "TST_0002", "TST_0003"]}
EDGE_BP = 50  # the BGC's consensus span reaches this far beyond its first and last gene


def _tree(root: Path, genes=GENES, bgcs=None, *, step_0: bool = False, taxid: str | None = "330879") -> Path:
    """``_write_tree`` of the runner's tests, with the consolidated report's taxon and span widened by ``EDGE_BP`` and, for a Gene Prediction input, ``input_from_step``."""
    sample = _write_tree(root, genes=genes, bgcs=bgcs or BGC_GENES)
    path = sample / step_reports.BGC_MINING_REPORT
    report = json.loads(path.read_text(encoding="utf-8"))
    if taxid is not None:
        report["tax_id"] = taxid
    for bgc in report["bgcs"]:
        bgc["max_start"] -= EDGE_BP
        bgc["max_end"] += EDGE_BP
    if step_0:
        report["metadata"] = {"input_from_step": "gene_prediction"}
        report["genes_outside_bgcs"] = []
    path.write_text(json.dumps(report), encoding="utf-8")
    return sample


def _run_self_resistance(sample: Path, **kwargs: Any):
    return _run(sample, [sr.SelfResistance()], **kwargs)


def _rows(sample: Path) -> list[dict[str, str]]:
    """The data rows of ``evidence/self_resistance.tsv`` as dicts."""
    lines = (sample / "bgc_annotate" / "evidence" / "self_resistance.tsv").read_text(encoding="utf-8").splitlines()
    header = lines[0].split("\t")
    return [dict(zip(header, line.split("\t"), strict=True)) for line in lines[1:]]


def _tool_run(report):
    return next(run for run in report.tool_runs if run.annotator == "self_resistance")


def _gene_view(report, *, drop: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """The fields of every gene a run decides; ``drop`` leaves some out (T826: a candidate whose documented-target panel matched takes the role ``resistance_immunity``, and its summary says so)."""
    keys = tuple(key for key in ("locus_tag", "role", "level", "integrity", "protein_class", "flags", "conflicts", "summary") if key not in drop)
    return [{key: gene.model_dump(mode="json").get(key) for key in keys} for gene in report.genes]


def _matched_candidates(report) -> set[str]:
    """The genes whose self-resistance block is a candidate with a matched panel: the one case in which a row of the track gives a role (T826, policy P6 ``candidate_role``)."""
    return {g.locus_tag for g in report.genes if g.self_resistance is not None and g.self_resistance.candidate is True and g.self_resistance.target_panel_status == "matched"}


def _roles(report) -> dict[str, str]:
    return {gene.locus_tag: gene.role for gene in report.genes}


# --------------------------------------------------------------------------- BUSCO's length rule, assignment and the decision (pure)


class TestBuscoRules:
    def test_the_odb12_2_length_rule(self):
        # median 100, smad 5, profile 120: margin = min(25, 10) = 10; lower = min(90, 90, 96) = 90; upper = 150
        assert [sr.length_class(n, 120, 100.0, 5.0) for n in (89, 90, 100, 150, 151)] == ["fragmented", "complete", "complete", "complete", "very_large"]
        # the profile's 80 % lowers the bound for a short profile: min(0.9 * 100, 100 - 10, 0.8 * 80 = 64) = 64
        assert sr.length_class(64, 80, 100.0, 5.0) == "complete" and sr.length_class(63, 80, 100.0, 5.0) == "fragmented"
        # the margin is capped at 25: smad 40 -> min(25, 80) = 25, lower = min(90, 75, 96) = 75
        assert sr.length_class(75, 120, 100.0, 40.0) == "complete" and sr.length_class(74, 120, 100.0, 40.0) == "fragmented"

    @staticmethod
    def _hit(marker: str, tag: str, score: float, length: int = 100, profile: int = 120) -> sr.MarkerHit:
        return sr.MarkerHit(marker, tag, score, 1e-30, length, profile, 1, length, 100)

    def test_a_protein_is_assigned_to_one_marker_the_best_class_first_then_the_best_score(self):
        lengths = {"A": (100.0, 5.0), "B": (200.0, 5.0), "C": (100.0, 5.0)}
        hits = [
            self._hit("A", "g1", 100.0),  # complete under A
            self._hit("B", "g1", 300.0, 100, 300),  # fragmented under B (100 < min(180, 190, 240)): a better score does not beat a better class
            self._hit("A", "g2", 80.0),
            self._hit("C", "g2", 90.0),  # same class, higher score
            self._hit("A", "g3", 70.0),
            self._hit("C", "g3", 70.0),  # a tie goes to the marker id
        ]
        assigned = sr.assigned_matches(hits, lengths)
        assert {tag: (hit.marker, cls) for tag, (hit, cls) in assigned.items()} == {"g1": ("A", "complete"), "g2": ("C", "complete"), "g3": ("A", "complete")}

    def test_a_marker_without_a_length_row_is_a_dataset_error(self):
        with pytest.raises(KeyError, match="lengths_cutoff has no row"):
            sr.assigned_matches([self._hit("Z", "g", 10.0)], {})

    @staticmethod
    def _entries(*tags: str) -> dict[str, sr.ProteomeEntry]:
        return {tag: sr.ProteomeEntry(tag, None, "S", 1, 30, 1, 100, f"key-{tag}") for tag in tags}

    def test_inside_with_an_outside_copy_is_a_candidate_and_without_one_a_colocation(self):
        entries = self._entries("in", "out", "alone")
        matches = {tag: (self._hit(marker, tag, score), "complete") for tag, marker, score in (("in", "M1", 90.0), ("out", "M1", 80.0), ("alone", "M2", 70.0))}
        calls = sr.decide(entries, matches, {"in": ("B1",), "alone": ("B1",)}, sr.Rule("1", 1, False))
        assert [(c.marker, c.gene.entry.locus_tag, c.feature_type, len(c.copies), len(c.inside), len(c.outside)) for c in calls] == [
            ("M1", "in", "self_resistance_candidate", 2, 1, 1),
            ("M2", "alone", "bgc_colocation", 1, 1, 0),
        ]
        # the constant is the card's "at least one further copy": two are asked for, one is not enough
        calls = sr.decide(entries, matches, {"in": ("B1",), "alone": ("B1",)}, sr.Rule("1", 2, False))
        assert {c.marker: c.feature_type for c in calls} == {"M1": "bgc_colocation", "M2": "bgc_colocation"}

    def test_two_copies_that_both_lie_inside_bgcs_are_no_second_allele_outside(self):
        entries = self._entries("a", "b")
        matches = {tag: (self._hit("M1", tag, 90.0), "complete") for tag in entries}
        calls = sr.decide(entries, matches, {"a": ("B1",), "b": ("B2",)}, sr.Rule("1", 1, False))
        assert [(c.feature_type, len(c.copies), len(c.outside)) for c in calls] == [("bgc_colocation", 2, 0), ("bgc_colocation", 2, 0)]

    def test_a_fragmented_match_is_no_copy_unless_the_constant_says_so(self):
        entries = self._entries("in", "frag")
        matches = {"in": (self._hit("M1", "in", 90.0), "complete"), "frag": (self._hit("M1", "frag", 85.0, 40), "fragmented")}  # the class is given
        (call,) = sr.decide(entries, matches, {"in": ("B1",)}, sr.Rule("1", 1, False))
        assert (call.feature_type, len(call.copies), call.fragmented_matches) == ("bgc_colocation", 1, 1)
        (call,) = sr.decide(entries, matches, {"in": ("B1",)}, sr.Rule("1", 1, True))
        assert (call.feature_type, len(call.copies), call.fragmented_matches) == ("self_resistance_candidate", 2, 0)

    def test_the_boundary_context_of_a_gene(self):
        bgc = BgcInput(
            "B1", "S", 1000, 2000, ("g1", "g2", "g3"),
            gene_coordinates={"g1": (1100, 1200, 1), "g2": (1300, 1400, -1), "g3": (1900, 1990, 1)}, core_extent_locus_tags=("g2",),
        )
        first = sr.boundary_context(bgc, "g1")
        assert (first["boundary_distance_bp"], first["boundary_side"], first["genes_from_boundary"], first["in_core_extent"]) == (100, "start", 0, False)
        last = sr.boundary_context(bgc, "g3")
        assert (last["boundary_distance_bp"], last["boundary_side"], last["genes_from_boundary"]) == (10, "end", 0)
        middle = sr.boundary_context(bgc, "g2")
        assert (middle["boundary_distance_bp"], middle["genes_from_boundary"], middle["in_core_extent"], middle["strand"]) == (300, 1, True, -1)
        # a gene that overruns the span is at distance 0; a report with no core says None, never False
        overrun = BgcInput("B1", "S", 1000, 2000, ("g",), gene_coordinates={"g": (900, 1100, 1)})
        assert sr.boundary_context(overrun, "g")["boundary_distance_bp"] == 0 and sr.boundary_context(overrun, "g")["in_core_extent"] is None


# --------------------------------------------------------------------------- the proteome of the assembly


class TestTheProteome:
    def test_the_proteins_of_the_assembly_by_the_scope_s_rules(self, tmp_path: Path):
        genes = (
            ("A_1", "XP_1.1", "ATGAAACTGCCC" + "TAA", "MKLP", False),
            ("A_2", "XP_2.1", "ATGGCTTGG" + "TGA", None, False),  # no /translation: derived (MAW)
            ("A_3", None, "ATGTAAGGG" + "TGA", None, True),  # a pseudogene
            ("A_4", "XP_4.1", "ATGAAACTGCCC" + "TAA", "MK*P", False),  # an internal stop
        )
        sample = _write_tree(tmp_path, genes=genes, bgcs={BGC_1: ["A_1"]})
        wanted = {"A_1": ("NC_TEST.1", 21, 35)}
        entries, account = sr.read_proteome(sample / step_reports.BGC_MINING_GENBANK, wanted)
        assert [(e.locus_tag, s) for e, s in entries] == [("A_1", "MKLP"), ("A_2", "MAW")]
        assert account["cds_seen"] == 4 and account["proteins"] == 2 and account["excluded"] == {"no_usable_translation": 1, "pseudogene_or_no_translation": 1}
        assert entries[0][0].seq_key and entries[0][0].length == 4 and entries[0][0].strand == 1

    def test_a_second_cds_of_a_locus_tag_is_no_second_copy_and_a_wanted_gene_is_the_cds_at_its_coordinates(self, tmp_path: Path):
        genes = (("A_1", "XP_1.1", "ATGAAACTGCCC" + "TAA", "MKLP", False), ("A_1", "XP_1.2", "ATGAAACTGTGG" + "TAA", "MKLW", False), ("A_2", "XP_2.1", "ATGTGGCCC" + "TAA", "MWP", False))
        sample = _write_tree(tmp_path, genes=genes, bgcs={BGC_1: ["A_2"]})
        entries, account = sr.read_proteome(sample / step_reports.BGC_MINING_GENBANK, {})
        assert [(e.locus_tag, e.protein_id) for e, _ in entries] == [("A_1", "XP_1.1"), ("A_2", "XP_2.1")]
        assert account["excluded"] == {"further_cds_of_a_locus_tag": 1}
        # the scope takes the CDS of a BGC gene at its recorded coordinates: the second isoform's, when those are the gene's
        entries, _ = sr.read_proteome(sample / step_reports.BGC_MINING_GENBANK, {"A_1": ("NC_TEST.1", 56, 70)})  # the second CDS: 1-based 56..70, the first is 21..35
        assert [(e.locus_tag, e.protein_id, e.start, e.end) for e, _ in entries] == [("A_1", "XP_1.2", 56, 70), ("A_2", "XP_2.1", 91, 102)]

    def test_no_genbank_record_is_an_error(self, tmp_path: Path):
        empty = tmp_path / "empty.gbk"
        empty.write_text("not a genbank\n", encoding="utf-8")
        with pytest.raises(ValueError, match="holds no GenBank record"):
            sr.read_proteome(empty, {})


# --------------------------------------------------------------------------- the search (real pyhmmer over the synthetic profiles)


class TestTheSearch:
    def test_a_protein_counts_at_or_above_the_cutoff_and_not_below_it(self, dataset_root: Path):
        directory = busco.lineage_dir(kit.DATASET, dataset_root)
        cutoffs = busco.read_scores_cutoff(directory)
        proteins = [("seed0", kit.seed(0)), ("m0_25", kit.mutate(kit.seed(0), 0.25)), ("m0_35", kit.mutate(kit.seed(0), 0.35)), ("random", kit.unrelated(7))]
        hits, stats = sr.search_proteome(proteins, directory, cutoffs, cpus=1)
        assert {(h.locus_tag, h.marker) for h in hits} == {("seed0", kit.marker_id(0)), ("m0_25", kit.marker_id(0))}  # 35 % substituted is under the cutoff, a random protein far under
        assert all(h.score >= cutoffs[h.marker] for h in hits)
        assert stats["markers_searched"] == kit.MARKERS and stats["proteins_searched"] == 4 and stats["engine"].startswith("pyhmmer ")
        top = hits[0]
        assert (top.locus_tag, top.protein_length, top.profile_length, top.env_from, top.env_to, top.hmm_matched) == ("seed0", 90, 90, 1, 90, 90)

    def test_a_profile_without_a_cutoff_is_a_dataset_error(self, dataset_root: Path):
        directory = busco.lineage_dir(kit.DATASET, dataset_root)
        cutoffs = busco.read_scores_cutoff(directory)
        cutoffs.pop(kit.marker_id(3))
        with pytest.raises(ValueError, match="has no cutoff for 1 marker"):
            sr.search_proteome([("p", kit.seed(0))], directory, cutoffs, cpus=1)

    def test_a_residue_the_alphabet_does_not_know_is_left_out_and_counted(self, dataset_root: Path):
        directory = busco.lineage_dir(kit.DATASET, dataset_root)
        hits, stats = sr.search_proteome([("bad", "MKV1LA"), ("good", kit.seed(1))], directory, busco.read_scores_cutoff(directory), cpus=1)
        assert stats["proteins_not_digitised"] == 1 and [h.locus_tag for h in hits] == ["good"]

    def test_the_time_limit_is_looked_at_between_batches(self, dataset_root: Path, monkeypatch: pytest.MonkeyPatch):
        directory = busco.lineage_dir(kit.DATASET, dataset_root)

        class Expired:
            tool = "BGC Annotate of X"

            @staticmethod
            def remaining_s() -> float:
                return 0.0

        with pytest.raises(TimeoutError, match="time limit"):
            sr.search_proteome([("p", kit.seed(0))], directory, busco.read_scores_cutoff(directory), cpus=1, limit=Expired())  # type: ignore[arg-type]

    def test_the_kept_files_round_trip(self, tmp_path: Path):
        entries = [sr.ProteomeEntry("t1", "XP_1", "S1", 5, 99, -1, 31, "k" * 64), sr.ProteomeEntry("t2", None, "S2", 7, 70, 0, 21, "j" * 64)]
        hits = [sr.MarkerHit("M1", "t1", 123.45, 2.5e-30, 31, 40, 3, 31, 28)]
        sr.write_raw(tmp_path, entries, hits, {"engine": "pyhmmer x"})
        read_entries, read_hits, stats = sr.read_raw(tmp_path)
        assert list(read_entries.values()) == entries and read_hits == hits and stats == {"engine": "pyhmmer x"}


# --------------------------------------------------------------------------- the annotator through the runner


@pytest.mark.heuristic  # funsuite-heuristic:two-allele-core-duplication
class TestAcceptance:
    def test_one_marker_twice_gives_one_candidate_at_e3_and_changes_no_role(self, tmp_path: Path, world: FakeTaxonomy):
        sample = _tree(tmp_path)
        report = _run_self_resistance(sample)
        run = _tool_run(report)
        assert run.status == "done" and run.tool == "funsuite" and run.keys_searched == 3 and run.keys_with_rows == 2
        rows = _rows(sample)
        candidates = [row for row in rows if row["feature_type"] == "self_resistance_candidate"]
        assert len(candidates) == 1  # exactly one row for the one marker present twice
        row = candidates[0]
        assert row["locus_tag"] == "TST_0001" and row["feature_id"] == kit.marker_id(0) and row["level_hint"] == "E3" and row["evidence_class"] == "genomic_context"
        assert row["method"] == "funsuite-heuristic:two-allele-core-duplication" and row["tool"] == "funsuite"
        assert row["db_name"] == kit.DATASET and row["db_version"] == "odb12.2 2026-05-13" and row["score_kind"] == "bitscore" and float(row["score"]) > 130
        assert row["feature_label"] == f"BUSCO marker {kit.marker_id(0)} (OrthoDB group: synthetic group 0)"  # the group's name, said to be the group's
        q = json.loads(row["qualifiers"])
        assert (q["genome_copy_count"], q["in_bgc_copy_count"], q["out_of_bgc_copy_count"]) == (2, 1, 1) and q["busco_marker"] == kit.marker_id(0)
        assert q["orthodb_group_description"] == "synthetic group 0"
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)  # the scope is the BGC's genes alone: the second allele is outside it
        by_role = {c["role"]: c for c in q["copies"]}  # the copies are listed by score, the best first
        assert [c["locus_tag"] for c in q["copies"]] == ["TST_0005", "TST_0001"]  # the 5 % copy outside scores above the 15 % copy inside
        assert by_role["in_bgc"]["locus_tag"] == "TST_0001" and by_role["outside_bgcs"]["locus_tag"] == "TST_0005"
        assert scope.genes["TST_0001"].bgc_ids == (BGC_1,) and "TST_0005" not in scope.genes
        for copy in by_role.values():
            assert (copy["scaffold"], copy["strand"], copy["protein_length"]) == (SAMPLE, 1, 90)
            assert copy["bitscore"] > 130 and 0 < copy["score_fraction_of_top"] <= 1.0 and copy["length_class"] == "complete"
        assert by_role["in_bgc"]["score_fraction_of_top"] < by_role["outside_bgcs"]["score_fraction_of_top"] == 1.0
        # both copies' coordinates are the GenBank's own (1-based inclusive)
        record = next(SeqIO.parse(str(sample / step_reports.BGC_MINING_GENBANK), "genbank"))
        placed = {f.qualifiers["locus_tag"][0]: (int(f.location.start) + 1, int(f.location.end)) for f in record.features if f.type == "CDS"}
        assert (by_role["in_bgc"]["start"], by_role["in_bgc"]["end"]) == placed["TST_0001"]
        assert (by_role["outside_bgcs"]["start"], by_role["outside_bgcs"]["end"]) == placed["TST_0005"]
        assert by_role["outside_bgcs"]["distance_to_row_bgc_bp"] >= 0  # the second allele's distance to the BGC, on the same scaffold
        # the boundary distance of the gene to the BGC's span: the first gene lies EDGE_BP from the start
        assert q["boundary_distance_bp"] == EDGE_BP and q["contexts"][0]["boundary_side"] == "start" and q["contexts"][0]["genes_from_boundary"] == 0
        assert q["lineage_status"] == "lineage_match" and q["lineage_fallback"] is False and "never a gene role" in q["essentiality_note"]

    def test_a_single_copy_in_a_bgc_is_a_colocation_at_e4_never_a_candidate(self, tmp_path: Path, world: FakeTaxonomy):
        sample = _tree(tmp_path)
        _run_self_resistance(sample)
        (row,) = [r for r in _rows(sample) if r["locus_tag"] == "TST_0002"]
        assert (row["feature_type"], row["level_hint"], row["feature_id"]) == ("bgc_colocation", "E4", kit.marker_id(1))
        q = json.loads(row["qualifiers"])
        assert (q["genome_copy_count"], q["in_bgc_copy_count"], q["out_of_bgc_copy_count"]) == (1, 1, 0)
        assert {r["locus_tag"] for r in _rows(sample)} == {"TST_0001", "TST_0002"}  # an unrelated BGC gene and the genes outside every BGC get no row

    def test_with_the_second_copy_removed_the_candidate_becomes_a_colocation(self, tmp_path: Path, world: FakeTaxonomy):
        genes = tuple(gene for gene in GENES if gene[0] != "TST_0005")
        sample = _tree(tmp_path, genes=genes)
        _run_self_resistance(sample)
        rows = {r["locus_tag"]: r for r in _rows(sample)}
        assert rows["TST_0001"]["feature_type"] == "bgc_colocation" and rows["TST_0001"]["level_hint"] == "E4"
        assert not [r for r in rows.values() if r["feature_type"] == "self_resistance_candidate"]

    def test_the_rows_set_no_role_level_or_flag(self, tmp_path: Path, world: FakeTaxonomy):
        """The gene keeps whatever role its own evidence gives it: the same run with the rows left out (T689 D1, D3; both types are in ``never_informs_level``)."""

        class Silent(sr.SelfResistance):
            def _rows(self, raw_dir, proteins, context, state):
                return {protein.seq_key: [] for protein in proteins}

        with_rows = _run(_tree(tmp_path / "a"), [sr.SelfResistance()])
        without = _run(_tree(tmp_path / "b"), [Silent()])
        assert [r for r in _rows(tmp_path / "a" / SAMPLE)] and not [r for r in _rows(tmp_path / "b" / SAMPLE)]
        # T826: the rows set no level, class, integrity, flag or conflict; the ONE role they can give is resistance_immunity, to a candidate whose documented-target panel matched
        assert _gene_view(with_rows, drop=("role", "summary")) == _gene_view(without, drop=("role", "summary"))
        matched = _matched_candidates(with_rows)
        assert {t for t, role in _roles(with_rows).items() if role == "resistance_immunity"} == matched  # this run reads no InterProScan rows, so no panel matched: the role is nobody's
        assert {t: r for t, r in _roles(with_rows).items() if t not in matched} == {t: r for t, r in _roles(without).items() if t not in matched}

    def test_a_step_0_sequence_whose_bgc_genes_carry_a_marker_is_not_assessable_not_negative(self, tmp_path: Path, world: FakeTaxonomy):
        """T698: the search runs; TST_0001 and TST_0002 of the BGC carry a marker copy, whose second allele would be in the host assembly, so the test is undefined: no row, and the
        tool run says so (a second copy of marker 0 outside the BGC in the same sequence does not make it a candidate: the input is not the assembly)."""
        sample = _tree(tmp_path, step_0=True)
        report = _run_self_resistance(sample)
        run = _tool_run(report)
        assert run.status == "not_requested" and run.reason.startswith("not_assessable: single_sequence_input: ") and "undefined" in run.reason and "not negative" in run.reason
        assert "host assembly" in run.reason and [db.name for db in run.databases] == [kit.DATASET]
        assert _rows(sample) == []
        summary = report.metadata["annotator_summaries"]["self_resistance"]
        assert summary["status"] == "not_assessable" and summary["not_assessable"] == "single_sequence_input" and summary["counts"] == {"candidates": 0, "colocation": 0}
        assert [(g["locus_tag"], g["busco_marker"]) for g in summary["marker_carriers"]] == [("TST_0001", kit.marker_id(0)), ("TST_0002", kit.marker_id(1))]
        assert summary["single_sequence_rule"] == sr.SINGLE_SEQUENCE_RULE and summary["dataset"]["name"] == kit.DATASET and summary["search"]["proteins_searched"] == 6
        assert list((sample / "bgc_annotate" / "raw").rglob("hmmsearch_hits.tsv"))  # the element's own proteome was searched
        # reconciliation's resistance block (T694) reads the tool run: the run and the BGC are not assessable, never "none"
        assert report.metadata["reconciliation"]["resistance"]["status"] == "not_assessable"
        (bgc,) = report.bgcs
        assert bgc.resistance_candidates.status == "not_assessable" and bgc.resistance_candidates.not_assessable_reason == "single_sequence_input"

    def test_a_step_0_sequence_whose_bgc_genes_carry_no_marker_is_assessed_with_no_candidate(self, tmp_path: Path, world: FakeTaxonomy):
        """T698: the test needs a marker copy in a BGC gene before it asks for a second one, so with none (marker 0's two copies lie outside the BGC here) it cannot fire whatever
        the host holds: assessed, no row, as a genome with no such gene is."""
        sample = _tree(tmp_path, bgcs={BGC_1: ["TST_0003"]}, step_0=True)
        report = _run_self_resistance(sample)
        run = _tool_run(report)
        assert run.status == "done" and run.reason is None and _rows(sample) == []
        summary = report.metadata["annotator_summaries"]["self_resistance"]
        assert summary["status"] == "assessed" and summary["counts"]["candidates"] == 0 and summary["counts"]["colocation"] == 0
        assert summary["single_sequence_rule"] == sr.SINGLE_SEQUENCE_RULE and summary["single_sequence_note"] == sr.SINGLE_SEQUENCE_ASSESSED_NOTE
        (bgc,) = report.bgcs
        assert bgc.resistance_candidates.status == "assessed" and bgc.resistance_candidates.candidate_count == 0 and bgc.resistance_candidates.not_assessable_reason is None
        assert report.metadata["reconciliation"]["resistance"]["status"] == "assessed"

    def test_a_genome_with_the_same_bgcs_records_no_step_0_rule_and_keeps_its_reading_key(self, tmp_path: Path, world: FakeTaxonomy):
        """The narrowing is a Gene Prediction rule: a genome input's summary and reading key carry nothing of it, so a genome annotated before T698 is not read again for it."""
        genome = _run_self_resistance(_tree(tmp_path / "genome", bgcs={BGC_1: ["TST_0003"]}))
        summary = genome.metadata["annotator_summaries"]["self_resistance"]
        assert "single_sequence_rule" not in summary and "single_sequence_note" not in summary
        manifest = json.loads(next((tmp_path / "genome" / SAMPLE / "bgc_annotate" / "cache" / "self_resistance").rglob("manifest.json")).read_text(encoding="utf-8"))
        assert "single_sequence_rule" not in json.dumps(manifest)


class TestAStepZeroRunVerifiesBusco:
    """T698 (the user's narrowing of T689 D5, 2026-11-06): a Gene Prediction single sequence is searched like a genome, so its pre-flight verifies the BUSCO datasets and the
    taxonomy on every path; T701's exemption for it is gone."""

    def test_the_shared_function_asks_the_same_tools_for_both_inputs(self):
        genome = required_tools_for_step("bgc_annotate", annotators=["self_resistance"])
        step_0 = required_tools_for_step("bgc_annotate", annotators=["self_resistance"], input_from_step="gene_prediction")
        assert genome == step_0 == ["busco_lineages", "taxdump"]
        assert annotator_tools(["self_resistance"], "gene_prediction") == annotator_tools(["self_resistance"], None) == genome
        assert ANNOTATORS["self_resistance"].required_tools_for("gene_prediction") == ANNOTATORS["self_resistance"].required_tools

    def test_the_default_list_is_the_same_for_both_inputs(self):
        assert required_tools_for_step("bgc_annotate", input_from_step="gene_prediction") == required_tools_for_step("bgc_annotate")
        assert "busco_lineages" in required_tools_for_step("bgc_annotate", input_from_step="gene_prediction")

    def test_no_annotator_leaves_a_tool_out_for_a_step_0_input(self):
        from funsuite_bgc_np.bgc_annotate import tools_left_out_for_input

        for name, annotator in ANNOTATORS.items():
            assert annotator.required_tools_for("gene_prediction") == annotator.required_tools, name
        assert tools_left_out_for_input(["self_resistance"], "gene_prediction") == [] and tools_left_out_for_input(None, "gene_prediction") == []

    def test_the_cli_verifies_both_datasets_for_a_step_0_report_as_for_a_genome(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]):
        from types import SimpleNamespace

        from funsuite_bgc_np import cli

        def asked(sample: Path) -> list[str]:
            tools: list[str] = []
            monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, *a, **k: tools.append(tool))
            monkeypatch.setattr(cli, "run_bgc_annotate", lambda scope, out, annotators, **kw: SimpleNamespace(status="annotated", tool_runs=[], metadata={}, step_status=None))
            cli.main(["bgc-annotate", str(sample), "--annotators", "self_resistance", "--log-dir", str(sample.parent / "logs")])
            return tools

        assert asked(_tree(tmp_path / "genome")) == ["busco_lineages", "taxdump"]
        assert asked(_tree(tmp_path / "step0", step_0=True)) == ["busco_lineages", "taxdump"]
        assert "not verified, the input is a Gene Prediction single sequence" not in capsys.readouterr().out

    def test_the_snakemake_gate_and_the_web_job_pass_the_same_input_kind(self):
        repo = Path(__file__).resolve().parents[1]
        snakefile = (repo / "workflow" / "Snakefile").read_text(encoding="utf-8")
        assert "input_from_step=STEP_0_INPUT if GENE_PREDICTION_ENABLED else None" in snakefile
        runner = (repo / "src" / "funsuite_bgc_np" / "server" / "pipeline_runner.py").read_text(encoding="utf-8")
        assert "annotate_input = STEP_0_INPUT if gene_prediction is not None else None" in runner and "input_from_step=annotate_input" in runner
        cli_source = (repo / "src" / "funsuite_bgc_np" / "cli.py").read_text(encoding="utf-8")
        assert "input_from_step=scope.input_from_step" in cli_source


class TestNothingToAssess:
    def test_a_sample_with_no_bgc_needs_no_dataset_taxonomy_or_genbank_and_is_not_assessable_never_negative(self, tmp_path: Path):
        """No BGC, no gene of a BGC to test (T823: a Starship no detector called has none): nothing is read (the GenBank may not even exist, as the scope reads such a sample), no row is
        written, and the tool run says the test is NOT ASSESSABLE (``not_requested`` with ``not_assessable: no_bgc``), never ``done``: an empty run that read "assessed, no candidate" would be a negative."""
        sample = _tree(tmp_path)
        path = sample / step_reports.BGC_MINING_REPORT
        report = json.loads(path.read_text(encoding="utf-8"))
        report["bgcs"] = []
        path.write_text(json.dumps(report), encoding="utf-8")
        (sample / step_reports.BGC_MINING_GENBANK).unlink()
        result = _run_self_resistance(sample)  # no FUNSUITE_BUSCO_LINEAGES_DIR and no taxonomy: a read of either would fail
        run = _tool_run(result)
        assert run.status == "not_requested" and run.reason is not None and run.reason.startswith("not_assessable: no_bgc: ") and _rows(sample) == []
        summary = result.metadata["annotator_summaries"]["self_resistance"]
        assert summary["status"] == "not_assessable" and summary["not_assessable"] == "no_bgc" and summary["counts"] == {"candidates": 0, "colocation": 0, "bgcs": 0}
        # the resistance blocks read it the same way: not assessable for the run, no block on a gene, no BGC to carry one
        assert result.metadata["reconciliation"]["resistance"]["status"] == "not_assessable"
        assert result.metadata["reconciliation"]["resistance"]["not_assessable_reason"] == "no_bgc"
        assert all(gene.self_resistance is None for gene in result.genes) and result.bgcs == []


class TestTheRecord:
    def test_the_tool_run_and_the_summary_record_the_proteome_the_dataset_and_the_lineage(self, tmp_path: Path, world: FakeTaxonomy):
        sample = _tree(tmp_path)
        report = _run_self_resistance(sample)
        run = _tool_run(report)
        assert run.inputs == [step_reports.BGC_MINING_GENBANK.as_posix()]
        assert [db.name for db in run.databases] == [kit.DATASET] and run.databases[0].version == "odb12.2 2026-05-13" and run.databases[0].sha256
        assert "pyhmmer.hmmsearch" in run.command[0] and "proteome of 6 protein(s) from " in " ".join(run.command)
        summary = report.metadata["annotator_summaries"]["self_resistance"]
        assert summary["status"] == "assessed" and summary["proteome"]["proteins"] == 6 and summary["proteome"]["source"] == step_reports.BGC_MINING_GENBANK.as_posix()
        assert summary["search"]["markers_searched"] == kit.MARKERS and summary["search"]["proteins_searched"] == 6 and summary["search"]["peak_rss_mb"] is not None
        assert summary["lineage"]["dataset"] == kit.DATASET and summary["lineage"]["status"] == "lineage_match" and summary["lineage"]["sample_taxid"] == 330879
        assert summary["counts"]["candidates"] == 1 and summary["counts"]["colocation"] == 1 and summary["candidates_by_bgc"] == {BGC_1: ["TST_0001"]}
        assert summary["rule"]["method"] == sr.METHOD and summary["rule"]["count_fragmented_matches"] is False and summary["rule"]["min_outside_copies"] == 1
        assert "domain-of-unknown-function" in summary["note"] and "phylogenetic" in summary["note"]  # the decided exclusions travel with the record

    def test_a_sample_whose_class_has_no_dataset_uses_its_phylum_set_which_is_no_fallback(self, tmp_path: Path, world: FakeTaxonomy):
        world.nodes = (*FUNGI, _node(4891, "class", "Saccharomycetes"))
        sample = _tree(tmp_path)
        report = _run_self_resistance(sample)
        summary = report.metadata["annotator_summaries"]["self_resistance"]
        assert summary["lineage"]["dataset"] == kit.PHYLUM and summary["lineage"]["status"] == "lineage_match" and summary["lineage"]["fallback"] is False
        for row in _rows(sample):
            q = json.loads(row["qualifiers"])
            assert q["lineage_status"] == "lineage_match" and q["lineage_fallback"] is False and row["db_name"] == kit.PHYLUM

    def test_a_fungus_outside_the_installed_clades_uses_the_kingdom_set_and_no_status_names_a_phylum(self, tmp_path: Path, world: FakeTaxonomy):
        world.nodes = (*FUNGI[:2], _node(1913637, "phylum", "Mucoromycota"), _node(4842, "species", "Rhizopus"))
        sample = _tree(tmp_path)
        report = _run_self_resistance(sample)
        summary = report.metadata["annotator_summaries"]["self_resistance"]
        assert summary["lineage"]["dataset"] == kit.FALLBACK and summary["lineage"]["status"] == "fallback_kingdom_set" and summary["lineage"]["fallback"] is True
        assert summary["lineage"]["in_fungi"] is True and "ascomycota" not in json.dumps(summary["lineage"]).lower()
        for row in _rows(sample):
            q = json.loads(row["qualifiers"])
            assert q["lineage_status"] == "fallback_kingdom_set" and q["lineage_fallback"] is True and row["db_name"] == kit.FALLBACK

    def test_a_sample_with_no_taxid_falls_back_and_records_why(self, tmp_path: Path, world: FakeTaxonomy):
        sample = _tree(tmp_path, taxid=None)
        report = _run_self_resistance(sample)
        lineage = report.metadata["annotator_summaries"]["self_resistance"]["lineage"]
        assert lineage["dataset"] == kit.FALLBACK and lineage["status"] == "fallback_lineage_not_resolved" and "neither an NCBI taxid nor an organism" in lineage["reason"]
        assert lineage["in_fungi"] is False and "ascomycota" not in json.dumps(lineage).lower()

    def test_a_dataset_that_is_not_installed_fails_the_annotator_naming_the_setup_command(self, tmp_path: Path, world: FakeTaxonomy, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("FUNSUITE_BUSCO_LINEAGES_DIR", str(tmp_path / "nowhere"))
        report = _run_self_resistance(_tree(tmp_path / "t"))
        run = _tool_run(report)
        assert run.status == "failed" and "funsuite setup --tools busco_lineages" in run.reason


class TestTheCache:
    def test_a_second_run_searches_nothing(self, tmp_path: Path, world: FakeTaxonomy, monkeypatch: pytest.MonkeyPatch):
        sample = _tree(tmp_path)
        first = _run_self_resistance(sample)
        assert first.metadata["cache"]["self_resistance"]["chunks_run"] == 1
        before = (sample / "bgc_annotate" / "evidence" / "self_resistance.tsv").read_bytes()
        monkeypatch.setattr(sr, "search_proteome", lambda *a, **k: pytest.fail("the search ran again"))
        second = _run_self_resistance(sample)
        assert second.metadata["cache"]["self_resistance"]["chunks_run"] == 0 and second.metadata["cache"]["self_resistance"]["chunks_reused"] == 1
        assert (sample / "bgc_annotate" / "evidence" / "self_resistance.tsv").read_bytes() == before
        # the summary is made from the kept files too
        assert second.metadata["annotator_summaries"]["self_resistance"]["search"]["markers_searched"] == kit.MARKERS

    def test_a_new_constant_is_read_again_from_the_kept_hits_and_runs_no_search(self, tmp_path: Path, world: FakeTaxonomy, monkeypatch: pytest.MonkeyPatch):
        sample = _tree(tmp_path)
        _run_self_resistance(sample)
        assert {r["feature_type"] for r in _rows(sample)} == {"self_resistance_candidate", "bgc_colocation"}
        monkeypatch.setattr(sr, "search_proteome", lambda *a, **k: pytest.fail("the search ran again"))
        monkeypatch.setitem(TOOL_DEFAULTS["self_resistance"], "min_outside_copies", 2)
        report = _run_self_resistance(sample)
        cache = report.metadata["cache"]["self_resistance"]
        assert cache["chunks_run"] == 0 and cache["chunks_reread"] == 1
        assert {r["feature_type"] for r in _rows(sample)} == {"bgc_colocation"}  # one further copy is no longer enough

    def test_a_new_bgc_membership_is_read_again_and_a_new_proteome_is_searched_again(self, tmp_path: Path, world: FakeTaxonomy, monkeypatch: pytest.MonkeyPatch):
        sample = _tree(tmp_path)
        searched: list[int] = []
        real = sr.search_proteome
        monkeypatch.setattr(sr, "search_proteome", lambda *a, **k: searched.append(1) or real(*a, **k))
        _run_self_resistance(sample)
        assert searched == [1] and {r["locus_tag"] for r in _rows(sample)} == {"TST_0001", "TST_0002"}
        # a re-consolidation that leaves the first gene out of the BGC: the hits are the same, so they are read again and nothing is searched
        sample = _tree(tmp_path, bgcs={BGC_1: ["TST_0002", "TST_0003"]})
        report = _run_self_resistance(sample)
        assert searched == [1] and report.metadata["cache"]["self_resistance"]["chunks_reread"] == 1
        assert {r["locus_tag"] for r in _rows(sample)} == {"TST_0002"}
        # another proteome (one more gene in the assembly): another search
        sample = _tree(tmp_path, genes=(*GENES, ("TST_0007", "XP_7.1", kit.cds(kit.unrelated(3)), kit.unrelated(3), False)))
        report = _run_self_resistance(sample)
        assert searched == [1, 1] and report.metadata["cache"]["self_resistance"]["chunks_run"] == 1
        assert {r["locus_tag"] for r in _rows(sample)} == {"TST_0001", "TST_0002"}


# --------------------------------------------------------------------------- the wiring


class TestTheWiring:
    def test_it_is_a_built_default_annotator_with_no_switch_and_its_tools_are_verified(self):
        assert "self_resistance" in ANNOTATORS and "self_resistance" in default_annotator_names()
        assert vocabulary().annotators["self_resistance"].get("built") is not False and "self_resistance" not in vocabulary().unbuilt_annotators
        assert annotator_tools(["self_resistance"]) == ["busco_lineages", "taxdump"] == required_tools_for_step("bgc_annotate", annotators=["self_resistance"])
        assert ANNOTATORS["self_resistance"].reads_bgc_mining_tools == () and ANNOTATORS["self_resistance"].reads_runs == ()

    def test_its_two_feature_types_are_its_own_gene_scope_genomic_context_and_capped(self):
        for name, cap in (("self_resistance_candidate", "E3"), ("bgc_colocation", "E4")):
            feature = vocabulary().feature_types[name]
            assert feature.scopes == ("gene",) and [(e.annotator, e.evidence_class, e.card) for e in feature.emitters] == [("self_resistance", "genomic_context", "T692")]
            assert cap  # the caps and never_informs_level are pinned by test_virulence_resistance_foundation.py

    def test_the_constants_are_a_fixed_section_and_the_card_s(self):
        assert "self_resistance" in FIXED_SECTIONS
        # the three constants of the rule; T696 added `calibration`, the measurement behind each (read by no run; tests/test_resistance_calibration.py keeps it equal to the records)
        assert {k: v for k, v in TOOL_DEFAULTS["self_resistance"].items() if k != "calibration"} == {"rule_version": "1", "min_outside_copies": 1, "count_fragmented_matches": False}
        assert sr.Rule.from_defaults().record()["method"] == "funsuite-heuristic:two-allele-core-duplication"

    def test_no_helper_environment_or_adapter_exists(self):
        """pyhmmer runs in the root environment (T691): no ``workflow/envs/self_resistance.yaml`` and no adapter, and the BGC Annotate rule runs the annotator with the others."""
        repo = Path(__file__).resolve().parents[1]
        assert not (repo / "workflow" / "envs" / "self_resistance.yaml").exists()
        assert not (repo / "workflow" / "scripts" / "adapters" / "self_resistance.py").exists()
