"""T567: Gene Prediction's Pfam domain scan of the DNA (``docs/gene_prediction.md`` §5a; decisions 65 and 67).

The unit tier needs no Pfam installation: the coordinate mapping is checked against the genetic code on random sequences and on a planted domain in every frame and on both strands, the
search runs real pyhmmer against a toy profile built here (thread invariance included), the loci, their link to the kept models and the two committed lists are tested as pure functions, and
the whole stage runs inside ``run_combined_strategy`` and ``finish_step`` on the synthetic scene of T566 (no gene changes). The real Pfam 38.2 on the three Starships is the ``integration`` test.
"""

from __future__ import annotations

import gzip
import json
import random
import sys
from pathlib import Path

import pytest

import funsuite_bgc_np.pfam_db as pfam_db
from funsuite_bgc_np.consolidation.models import GenePredictionReport, PfamDomainLocus, PfamScanRecord
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.gene_prediction import pfam_scan as ps
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.gene_prediction.starfish_families import KeptModel

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_gate_testkit import revcomp, translate  # noqa: E402
from gene_prediction_runner_testkit import policy_at_least  # noqa: E402
from test_related_species_projection import run_strategy, scene  # noqa: E402,F401  (the synthetic scene of the projection's tests)

REPO_ROOT = Path(__file__).resolve().parents[1]
AMINO = "ACDEFGHIKLMNPQRSTVWY"
# one codon for each amino acid (the first of the standard code's), used to write a protein back into DNA
CODON = {
    "A": "GCT", "C": "TGT", "D": "GAT", "E": "GAA", "F": "TTT", "G": "GGT", "H": "CAT", "I": "ATT", "K": "AAA", "L": "CTT",
    "M": "ATG", "N": "AAT", "P": "CCT", "Q": "CAA", "R": "CGT", "S": "TCT", "T": "ACT", "V": "GTT", "W": "TGG", "Y": "TAT",
}  # fmt: skip


def random_dna(length: int, seed: int) -> str:
    rng = random.Random(seed)
    return "".join(rng.choice("ACGT") for _ in range(length))


# ---------------------------------------------------------------------------------------------
# Six-frame translation and the coordinates
# ---------------------------------------------------------------------------------------------


class TestTheCoordinates:
    @pytest.mark.parametrize("seed", range(6))
    def test_every_residue_range_maps_to_the_nucleotides_that_translate_to_it(self, seed):
        """Both strands and all frames, on random sequences of lengths that leave a partial codon: the nucleotides of any residue range, cut from the input (and reverse-complemented
        for a reverse frame), translate to exactly that range of the segment, derived here with the genetic code and not by the code under test."""
        length = 1000 + seed * 7 + (seed % 3)
        sequence = random_dna(length, seed)
        segments = ps.six_frame_segments(sequence, min_aa=10)
        assert {segment.frame for segment in segments} == {1, 2, 3, -1, -2, -3}
        rng = random.Random(100 + seed)
        for segment in segments:
            for _ in range(5):
                first = rng.randint(1, len(segment.sequence))
                last = rng.randint(first, len(segment.sequence))
                start, end = ps.segment_nt_span(segment, first, last, length)
                assert 1 <= start <= end <= length and (end - start + 1) == 3 * (last - first + 1)
                text = sequence[start - 1 : end]
                text = text if segment.frame > 0 else revcomp(text)
                assert translate(text) == segment.sequence[first - 1 : last], (segment.segment_id, first, last)

    def test_segments_are_stop_to_stop_and_at_least_the_minimum(self):
        sequence = "ATG" + "GCT" * 40 + "TAA" + "GCT" * 5 + "TAG" + "GCT" * 35 + "TGA"
        found = [s for s in ps.six_frame_segments(sequence, min_aa=30) if s.frame == 1]
        assert [(s.offset, len(s.sequence)) for s in found] == [(0, 41), (48, 35)]  # the 5-codon stretch is left out; offsets count the stops
        assert ps.six_frame_segments("ACGT" * 5, min_aa=30) == []

    def test_a_range_outside_its_segment_is_refused(self):
        segment = ps.six_frame_segments("ATG" + "GCT" * 40 + "TAA", min_aa=30)[0]
        with pytest.raises(ValueError):
            ps.segment_nt_span(segment, 1, len(segment.sequence) + 1, 126)

    def test_the_translation_uses_the_standard_code_and_ambiguity_is_x(self):
        found = ps.six_frame_segments("ATG" + "GCT" * 30 + "ANN" + "GCT" * 5, min_aa=30)
        assert found[0].sequence == "M" + "A" * 30 + "X" + "A" * 5


# ---------------------------------------------------------------------------------------------
# The search: real pyhmmer against a toy profile
# ---------------------------------------------------------------------------------------------


def toy_family(tmp_path: Path, *, gathering: float = 20.0) -> tuple[Path, str]:
    """A toy Pfam-like database of one profile (``PF99999.1``) built with HMMER from eight variants of an 80-residue protein; returns its path and the protein."""
    import pyhmmer
    from pyhmmer import easel, plan7

    rng = random.Random(7)
    base = "M" + "".join(rng.choice(AMINO) for _ in range(79))

    def variant(seed: int) -> str:
        r = random.Random(seed)
        return "".join(r.choice(AMINO) if i and r.random() < 0.1 else c for i, c in enumerate(base))

    alphabet = easel.Alphabet.amino()
    msa = easel.TextMSA(name=b"toy", sequences=[easel.TextSequence(name=f"s{i}".encode(), sequence=variant(i)) for i in range(8)]).digitize(alphabet)
    hmm, _, _ = plan7.Builder(alphabet).build_msa(msa, plan7.Background(alphabet))
    hmm.accession, hmm.description = b"PF99999.1", b"A toy domain"
    hmm.cutoffs.gathering = (gathering, gathering)
    path = tmp_path / "toy.hmm"
    with open(path, "wb") as handle:
        hmm.write(handle)
    assert pyhmmer.__version__
    return path, base


def plant(protein: str, *, total: int, at: int, reverse: bool, seed: int = 5) -> tuple[str, int, int]:
    """A random sequence of ``total`` bases with ``protein`` written into it (``CODON``, a stop codon after it) at 0-based ``at``; on the reverse strand when ``reverse``. Returns the
    sequence and the planted 1-based inclusive span (the protein's codons)."""
    dna = list(random_dna(total, seed))
    coding = "".join(CODON[aa] for aa in protein) + "TAA"
    dna[at : at + len(coding)] = coding
    sequence = "".join(dna)
    start, end = at + 1, at + 3 * len(protein)
    if reverse:
        sequence = revcomp(sequence)
        start, end = total - end + 1, total - start + 1
    return sequence, start, end


class TestThePlantedDomain:
    @pytest.mark.parametrize("reverse", [False, True])
    @pytest.mark.parametrize("frame_shift", [0, 1, 2])
    def test_a_domain_in_every_frame_and_on_both_strands_is_found_where_it_was_planted(self, tmp_path, reverse, frame_shift):
        path, protein = toy_family(tmp_path)
        total = 1500
        # forward: the planted codons start at 0-based (400 + frame_shift); reverse: the same on the other strand
        sequence, start, end = plant(protein, total=total, at=400 + frame_shift, reverse=reverse)
        segments = ps.six_frame_segments(sequence, min_aa=30)
        hits = ps.search_segments(segments, path, len(sequence), cpus=2)
        assert hits, "the planted domain was not found"
        best = max(hits, key=lambda h: h.bitscore)
        assert best.accession == "PF99999.1" and best.name == "toy" and best.description == "A toy domain"
        assert best.strand == (-1 if reverse else 1) and abs(best.frame) in (1, 2, 3)
        # the envelope lies inside the planted codons (HMMER may trim a few residues of the ends) and translates to the profile's protein
        assert start <= best.start <= best.end <= end and best.start - start <= 12 and end - best.end <= 12
        cut = sequence[best.start - 1 : best.end]
        assert translate(cut if not reverse else revcomp(cut)) in protein
        assert best.bitscore >= 20.0 and best.i_evalue < 1e-3

    def test_the_hits_do_not_depend_on_the_number_of_cpus(self, tmp_path):
        path, protein = toy_family(tmp_path)
        sequence = random_dna(20000, 31)
        for index, (at, reverse) in enumerate([(300, False), (5000, True), (9001, False), (15002, True)]):
            piece, *_ = plant(protein, total=1500, at=at % 1000 + 100, reverse=reverse, seed=40 + index)
            sequence = sequence[: at] + piece + sequence[at + len(piece) :]
        segments = ps.six_frame_segments(sequence, min_aa=30)
        by_cpus = {cpus: ps.search_segments(segments, path, len(sequence), cpus=cpus) for cpus in (1, 2, 4)}
        assert by_cpus[1] and by_cpus[1] == by_cpus[2] == by_cpus[4]  # the same hits, the same order, the same scores
        assert [(h.start, h.end, h.strand) for h in by_cpus[1]] == sorted((h.start, h.end, h.strand) for h in by_cpus[1])

    def test_the_gathering_threshold_decides_what_is_included(self, tmp_path):
        path, protein = toy_family(tmp_path, gathering=10_000.0)  # no domain can reach it
        sequence, _, _ = plant(protein, total=1500, at=400, reverse=False)
        assert ps.search_segments(ps.six_frame_segments(sequence, min_aa=30), path, len(sequence), cpus=1) == []


# ---------------------------------------------------------------------------------------------
# The loci
# ---------------------------------------------------------------------------------------------


def hit(accession: str, start: int, end: int, strand: int = 1, *, name: str = "Fam", frame: int | None = None, score: float = 30.0) -> ps.DomainHit:
    return ps.DomainHit(
        accession=accession, name=name, description=None, strand=strand, frame=frame or strand, start=start, end=end, segment=f"s{start}",
        env_from=1, env_to=10, bitscore=score, bias=0.0, i_evalue=1e-5, c_evalue=1e-5,
    )  # fmt: skip


class TestTheLoci:
    def test_the_hits_of_one_family_on_one_strand_merge_within_the_gap_and_not_beyond(self):
        hits = [hit("PF00001.1", 100, 200), hit("PF00001.1", 1201, 1300), hit("PF00001.1", 2302, 2400), hit("PF00001.1", 150, 250, score=55.0)]
        loci = ps.merge_domain_loci(hits, gap_bp=1000)
        # 100-250 and 1201-1300 are 950 bases apart: one locus; 2302 starts 1002 bases after 1300: another
        assert [(locus.start, locus.end, locus.hits) for locus in loci] == [(100, 1300, 3), (2302, 2400, 1)]
        assert loci[0].best_bitscore == 55.0 and [locus.locus_id for locus in loci] == ["DL001", "DL002"]
        # exactly the gap (a gap of 1,000 bases) merges; one more base does not
        assert len(ps.merge_domain_loci([hit("PF00001.1", 1, 100), hit("PF00001.1", 1101, 1200)], gap_bp=1000)) == 1
        assert len(ps.merge_domain_loci([hit("PF00001.1", 1, 100), hit("PF00001.1", 1102, 1200)], gap_bp=1000)) == 2

    def test_other_families_and_the_other_strand_never_merge(self):
        loci = ps.merge_domain_loci([hit("PF00001.1", 100, 200), hit("PF00002.1", 150, 250), hit("PF00001.1", 150, 250, strand=-1)], gap_bp=1000)
        assert len(loci) == 3 and {(locus.family, locus.strand) for locus in loci} == {("PF00001", 1), ("PF00002", 1), ("PF00001", -1)}

    def test_the_version_of_an_accession_does_not_split_a_family(self):
        assert len(ps.merge_domain_loci([hit("PF00001.1", 100, 200), hit("PF00001.2", 150, 250)], gap_bp=1000)) == 1

    def test_the_default_gap_is_the_decided_one(self):
        assert TOOL_DEFAULTS["gene_prediction"]["pfam"] == {"min_segment_aa": 30, "merge_gap_bp": 1000, "bit_cutoffs": "gathering"}


class TestTheLinkToTheKeptModels:
    @pytest.fixture
    def lists(self):
        return ps.read_list(ps.MOBILE_LIST), ps.read_list(ps.STARFISH_LIST)

    def link(self, lists, loci_hits, kept):
        mobile, starfish = lists
        return ps.link_domain_loci(ps.merge_domain_loci(loci_hits, gap_bp=1000), kept, mobile=mobile, starfish=starfish, min_overlap_bp=1)

    def test_a_locus_a_kept_model_overlaps_on_its_strand_is_covered_never_registered(self, lists):
        kept = [KeptModel("G_0010", 90, 400, 1, "M"), KeptModel("G_0020", 5000, 5100, -1, "M")]
        links = self.link(lists, [hit("PF11917.14", 100, 200)], kept)
        assert [(link.status, link.models) for link in links] == [("covered", ("G_0010",))]

    def test_a_hit_beside_a_model_in_a_locus_the_model_does_not_overlap_stays_empty(self, lists):
        links = self.link(lists, [hit("PF11917.14", 401, 500)], [KeptModel("G_0010", 90, 400, 1, "M")])  # starts one base after the model's end
        assert links[0].status == "uncurated" and links[0].models == ()

    def test_the_other_strand_does_not_cover_a_locus(self, lists):
        links = self.link(lists, [hit("PF11917.14", 100, 200, strand=-1)], [KeptModel("G_0010", 90, 400, 1, "M")])
        assert links[0].status == "uncurated"

    def test_the_largest_overlap_is_the_locus_gene_and_one_merged_locus_is_judged_as_a_whole(self, lists):
        # two hits 800 bases apart are one locus; a model over only the second still covers the locus
        links = self.link(lists, [hit("PF12520.15", 100, 200), hit("PF12520.15", 1000, 1100)], [KeptModel("G_0010", 1050, 1200, 1, "M"), KeptModel("G_0005", 900, 1100, 1, "M")])
        assert len(links) == 1 and links[0].status == "covered" and links[0].models == ("G_0005", "G_0010")

    @pytest.mark.parametrize(
        ("accession", "family"),
        [("PF11917.14", "tyr"), ("PF12520.15", "duf3723"), ("PF29418.1", "duf3723"), ("PF01794.26", "fre"), ("PF00249.38", "myb"), ("PF05729.19", "nlr"), ("PF06985.18", "nlr"), ("PF01734.28", "plp")],
    )
    def test_an_empty_locus_of_each_starfish_family_is_uncurated_with_its_family(self, lists, accession, family):
        link = self.link(lists, [hit(accession, 100, 200)], [])[0]
        assert (link.status, link.starfish_family) == ("uncurated", family)

    def test_an_empty_locus_of_another_family_is_reported_only(self, lists):
        link = self.link(lists, [hit("PF99999.1", 100, 200)], [])[0]
        assert (link.status, link.starfish_family, link.mobile_element_like) == ("domain_only", None, False)

    def test_the_mobile_element_class_comes_from_the_committed_list(self, lists):
        for accession in ("PF03184.20", "PF00078.31", "PF05225.19", "PF03221.21"):
            assert self.link(lists, [hit(accession, 100, 200)], [])[0].mobile_element_like is True, accession
        assert self.link(lists, [hit("PF00067.28", 100, 200)], [])[0].mobile_element_like is False  # a P450


class TestTheCommittedLists:
    def test_the_starfish_list_is_the_eight_families_of_the_decision(self):
        rows = ps.read_list(ps.STARFISH_LIST).rows
        assert {accession: row["name"] for accession, row in rows.items()} == {
            "PF11917": "DUF3435", "PF12520": "DUF3723", "PF29418": "DUF3723_N", "PF01794": "Ferric_reduct",
            "PF00249": "Myb_DNA-binding", "PF05729": "NACHT", "PF06985": "HET", "PF01734": "Patatin",
        }  # fmt: skip
        assert {row["family"] for row in rows.values()} == {"tyr", "duf3723", "fre", "myb", "nlr", "plp"}

    def test_the_two_lists_are_disjoint_unversioned_and_name_real_families(self):
        mobile, starfish = ps.read_list(ps.MOBILE_LIST), ps.read_list(ps.STARFISH_LIST)
        assert not set(mobile.rows) & set(starfish.rows)
        assert len(mobile.rows) > 100 and all(key.startswith("PF") and "." not in key for key in (*mobile.rows, *starfish.rows))
        assert {"PF03184", "PF00078", "PF03221", "PF05225", "PF00075"} <= set(mobile.rows)  # DDE_1, RVT_1, HTH_Tnp_Tc5, HTH_psq, RNase_H: the families of the diagnostic
        assert all(row["category"] in {"transposase", "integrase", "reverse_transcriptase", "rnase_h"} and row["basis"] for row in mobile.rows.values())

    def test_the_starfish_family_keys_are_the_reports_vocabulary(self):
        from funsuite_bgc_np.consolidation.models import STARFISH_FAMILY_KEYS

        assert {row["family"] for row in ps.read_list(ps.STARFISH_LIST).rows.values()} <= set(STARFISH_FAMILY_KEYS)

    def test_the_builder_applies_its_rule_to_a_pfam_a_dat(self, tmp_path):
        import importlib.util

        spec = importlib.util.spec_from_file_location("build_pfam_lists", REPO_ROOT / "src" / "funsuite_bgc_np" / "resources" / "gene_prediction" / "build_pfam_lists.py")
        builder = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(builder)  # type: ignore[union-attr]
        dat = tmp_path / "pfam_a.dat"
        dat.write_text(
            "# STOCKHOLM 1.0\n#=GF ID   DDE_1\n#=GF AC   PF03184.20\n#=GF DE   DDE superfamily endonuclease\n//\n"
            "# STOCKHOLM 1.0\n#=GF ID   HAT_PRP39_C\n#=GF AC   PF23241.3\n#=GF DE   PRP39 C-terminal HAT repeat\n//\n"
            "# STOCKHOLM 1.0\n#=GF ID   p450\n#=GF AC   PF00067.28\n#=GF DE   Cytochrome P450\n//\n"
            "# STOCKHOLM 1.0\n#=GF ID   HTH_psq\n#=GF AC   PF05225.19\n#=GF DE   helix-turn-helix, Psq domain\n//\n",
            encoding="utf-8",
        )
        rows = builder.build(builder.read_entries(dat))
        assert [row["accession"] for row in rows] == ["PF03184", "PF05225"]  # the HAT repeat is on the exclusion list, a P450 matches nothing, HTH_psq is added by name


# ---------------------------------------------------------------------------------------------
# The stage and the files
# ---------------------------------------------------------------------------------------------


@pytest.fixture
def installed(tmp_path, monkeypatch):
    """The toy database in place of Pfam-A: the pre-flight ready and the HMM path the toy's."""
    path, protein = toy_family(tmp_path)
    monkeypatch.setattr(ps, "check_pfam_health", lambda: {"ready": True, "errors": []})
    monkeypatch.setattr(ps, "hmm_path", lambda: path)
    return protein


class TestTheStage:
    def test_the_scan_records_its_run_and_writes_every_hit(self, tmp_path, installed):
        sequence, start, end = plant(installed, total=2400, at=900, reverse=True)
        fasta = tmp_path / "in" / "S.fa"
        fasta.parent.mkdir()
        fasta.write_text(">SSB000009.1\n" + sequence + "\n")
        guard = check_single_sequence_input(fasta, 1_192_580)
        out = tmp_path / "out"
        result = ps.run_pfam_scan(guard, out, cpus=2)
        assert result.answered and result.run.tool == "pfam" and result.run.role == "domain_scan" and result.run.method.startswith("upstream:pyhmmer@")
        assert len(result.hits) >= 1 and result.segments > 0 and result.run.parameters["pfam"]["release"] == pfam_db.RELEASE
        rows = (out / ps.HITS_FILE).read_text().splitlines()
        assert rows[0].split("\t") == list(ps.HITS_COLUMNS) and len(rows) == 1 + len(result.hits) and "PF99999.1" in rows[1]

    def test_a_missing_pfam_installation_is_a_failed_run_with_the_reason_never_a_crash(self, tmp_path, monkeypatch):
        monkeypatch.setattr(ps, "check_pfam_health", lambda: {"ready": False, "errors": ["Pfam 38.2 is not installed. Run 'funsuite setup --tools pfam'"]})
        fasta = tmp_path / "S.fa"
        fasta.write_text(">SSB000009.1\n" + random_dna(900, 2) + "\n")
        guard = check_single_sequence_input(fasta, 1_192_580)
        result = ps.run_pfam_scan(guard, tmp_path / "out", cpus=1)
        assert not result.answered and result.run.state == "failed" and "funsuite setup --tools pfam" in result.reason

    def test_finish_writes_the_loci_the_gff3_and_a_consistent_record(self, tmp_path):
        out = tmp_path / "out"
        hits = (hit("PF11917.14", 100, 400, name="DUF3435"), hit("PF05699.20", 3000, 3200, -1, name="Dimer_Tnp_hAT"), hit("PF00067.28", 5000, 5100, name="p450"))
        result = ps.PfamScanResult(
            run=ps.GenePredictorRun(tool="pfam", label=ps.LABEL, role="domain_scan", state="answered", method="upstream:pyhmmer@0.12.3"),
            member=ps.member(run=True), hits=hits, segments=10, residues=500, sequence_id="SSB000009.1", cpus=2, wall_time_s=1.5, scan_method="upstream:pyhmmer@0.12.3",
        )  # fmt: skip
        made = ps.finish(result, out, [KeptModel("G_0010", 5050, 5300, 1, "M")])
        record = made.record
        assert (record.release, record.hits, record.loci, record.covered, record.uncurated, record.domain_only) == ("38.2", 3, 3, 1, 1, 1)
        assert record.mobile_element_like == 1 and record.uncurated_by_family == {"tyr": 1} and record.genes_from_domains == 0
        by_id = {locus.accession: locus for locus in record.loci_list}
        assert by_id["PF11917.14"].status == "uncurated" and by_id["PF11917.14"].starfish_family == "tyr" and by_id["PF11917.14"].models == []
        assert by_id["PF00067.28"].status == "covered" and by_id["PF00067.28"].models == ["G_0010"]
        assert by_id["PF05699.20"].mobile_element_like is True and by_id["PF05699.20"].status == "domain_only"
        tsv = [line.split("\t") for line in (out / ps.LOCI_TSV_FILE).read_text().splitlines()]
        assert tsv[0] == list(ps.LOCI_COLUMNS) and {row[1]: row[13] for row in tsv[1:]} == {"PF11917.14": "uncurated", "PF05699.20": "domain_only", "PF00067.28": "covered"}
        gff = (out / ps.LOCI_GFF3_FILE).read_text().splitlines()
        features = [line.split("\t") for line in gff if not line.startswith("#")]
        assert len(features) == 3 and {row[2] for row in features} == {"protein_hmm_match"} and not any(row[2] in {"gene", "CDS", "mRNA", "pseudogene"} for row in features)
        uncurated = next(row for row in features if "status=uncurated" in row[8])
        assert uncurated[0] == "SSB000009.1" and (uncurated[3], uncurated[4], uncurated[6]) == ("100", "400", "+") and "starfish_family=tyr" in uncurated[8] and "Dbxref=Pfam:PF11917.14" in uncurated[8]
        assert record.mobile_list["sha256"] == ps.read_list(ps.MOBILE_LIST).sha256 and record.starfish_list["families"] == 8
        # the record is the contract: it validates, round-trips and refuses a miscounted locus list
        again = PfamScanRecord.model_validate_json(record.model_dump_json())
        assert again == record
        broken = json.loads(record.model_dump_json())
        broken["uncurated"] = 2
        with pytest.raises(ValueError):
            PfamScanRecord.model_validate(broken)
        with pytest.raises(ValueError):
            PfamDomainLocus.model_validate({**json.loads(record.loci_list[0].model_dump_json()), "status": "domain_only", "starfish_family": "tyr", "models": []})


class TestInsideTheStrategy:
    def _result(self, world, guard, tmp_path):
        a = world.a.candidate
        hits = (
            hit("PF11917.14", a.start + 10, a.start + 100, name="DUF3435"),  # inside the gene the predictors found: covered
            hit("PF12520.15", 4000, 4200, name="DUF3723"),  # in no model: an uncurated starfish-family locus
            hit("PF99999.1", 7000, 7100, -1),  # in no model, another family: domain only
        )
        run = ps.GenePredictorRun(tool="pfam", label=ps.LABEL, role="domain_scan", state="answered", method="upstream:pyhmmer@0.12.3", wall_time_s=1.0)
        return ps.PfamScanResult(run=run, member=ps.member(run=True), hits=hits, segments=5, residues=300, sequence_id=guard.record_id, cpus=1, wall_time_s=1.0, scan_method="upstream:pyhmmer@0.12.3")

    def test_no_gene_changes_because_of_a_domain_and_the_uncurated_locus_is_registered(self, scene, tmp_path):  # noqa: F811
        guard, world = scene
        base_run, base = run_strategy(scene, tmp_path / "without")
        run, outcome = run_strategy(scene, tmp_path / "with", pfam_stage=lambda: self._result(world, guard, tmp_path))
        # the genes are the very same, with and without the scan
        key = lambda report: [(g.start, g.end, g.strand, g.curation, [s.tool for s in g.sources]) for g in report.genes]  # noqa: E731
        assert key(outcome.report) == key(base.report) and len(outcome.report.genes) == 3
        report = outcome.report
        assert report.pfam_scan is not None and report.pfam_scan.genes_from_domains == 0
        assert (report.pfam_scan.covered, report.pfam_scan.uncurated, report.pfam_scan.domain_only) == (1, 1, 1)
        statuses = {locus.accession: (locus.status, locus.models) for locus in report.pfam_scan.loci_list}
        gene_tag = next(g.locus_tag for g in report.genes if g.curation is None)
        assert statuses["PF11917.14"] == ("covered", [gene_tag]) and statuses["PF12520.15"][0] == "uncurated" and statuses["PF99999.1"][0] == "domain_only"
        # the member and the run record join the report; the files are recorded with their sha256 and are not the gene files
        assert any(m.tool == "pfam" and m.role == "domain_scan" and m.run for m in report.strategy_members)
        assert any(p.tool == "pfam" and p.state == "answered" for p in report.predictors)
        for role in ("domain_loci_tsv", "domain_loci_gff3"):
            assert role in outcome.files and report.metadata["outputs"][role]["sha256"]
        assert "gene_gff3" not in outcome.files and "pfam" not in {g.sources[0].tool for g in report.genes}
        # T570: the uncurated starfish-family locus is registered in the final feature files (a protein_hmm_match, never a gene); the covered and domain-only loci are not
        gff3 = (tmp_path / "with" / "out" / "S.gff3").read_text()
        assert gff3.count("\tprotein_hmm_match\t") == 1 and "PFAM:PF12520" in gff3 and "status=uncurated" in gff3
        assert "protein_hmm_match" not in (tmp_path / "without" / "out" / "S.gff3").read_text()

    def test_a_run_without_the_scan_records_none_and_leaves_no_file(self, scene, tmp_path):  # noqa: F811
        _, outcome = run_strategy(scene, tmp_path)
        assert outcome.report.pfam_scan is None and not any(m.tool == "pfam" for m in outcome.report.strategy_members)
        assert not (tmp_path / "out" / ps.LOCI_TSV_FILE).exists() and not (tmp_path / "out" / ps.HITS_FILE).exists()

    def test_a_failed_scan_degrades_the_step_and_changes_nothing(self, scene, tmp_path):  # noqa: F811
        guard, _ = scene
        failed = ps.GenePredictorRun(tool="pfam", label=ps.LABEL, role="domain_scan", state="failed", method="upstream:pyhmmer@0.12.3", reasons=[ps.StepStatusReason(reason="the Pfam domain scan failed: boom", count=1)])
        _, outcome = run_strategy(scene, tmp_path, pfam_stage=lambda: ps.PfamScanResult(run=failed, member=ps.member(run=True), sequence_id=guard.record_id))
        assert outcome.report.pfam_scan is None and len(outcome.report.genes) == 3
        assert any(p.tool == "pfam" and p.state == "failed" for p in outcome.report.predictors)
        assert outcome.report.step_status is not None and outcome.report.step_status.level == "degraded"


# ---------------------------------------------------------------------------------------------
# The installation (pfam_db)
# ---------------------------------------------------------------------------------------------


@pytest.fixture
def synthetic_pin(tmp_path, monkeypatch):
    """A small HMMER3-looking file in place of Pfam-A 38.2 (the pin patched to it): returns its path, its gzip and the fetch stand-in."""
    content = b"HMMER3/f [3.3 | Nov 2019]\nNAME  toy\nACC   PF99999.1\n" + b"//\n" * 3
    plain = tmp_path / "source" / "Pfam-A.hmm"
    plain.parent.mkdir()
    plain.write_bytes(content)
    gz = tmp_path / "source" / "Pfam-A.hmm.gz"
    gz.write_bytes(gzip.compress(content, mtime=0))
    monkeypatch.setattr(pfam_db, "HMM_SIZE", len(content))
    monkeypatch.setattr(pfam_db, "HMM_SHA256", pfam_db.sha256_file(plain))
    monkeypatch.setattr(pfam_db, "DOWNLOAD", pfam_db.PinnedFile("Pfam-A.hmm.gz", "https://example.invalid/Pfam-A.hmm.gz", gz.stat().st_size, pfam_db.sha256_file(gz)))
    monkeypatch.setenv("FUNSUITE_PFAM_DIR", str(tmp_path / "pfam"))
    calls: list[str] = []

    def fetch(url: str, target: Path):
        calls.append(url)
        target.write_bytes(gz.read_bytes())
        return target.stat().st_size, pfam_db.sha256_file(target)

    return plain, gz, fetch, calls


class TestTheInstallation:
    def test_the_pin_is_pfam_38_2_and_the_gzip_decompresses_to_the_inter_pro_scan_file(self):
        assert pfam_db.RELEASE == "38.2" and pfam_db.FAMILIES == 30134 and pfam_db.HMM_SIZE == 2246909846
        assert pfam_db.HMM_SHA256 == "4b0da6399b97d2b23329de82190b2e5705bde1dea4cb2d028a52712d5966739e"
        assert pfam_db.DOWNLOAD.url.endswith("/Pfam38.2/Pfam-A.hmm.gz") and pfam_db.INTERPROSCAN_HMM == Path("data/pfam/38.2/pfam_a.hmm")

    def test_not_installed_is_a_preflight_failure_naming_setup(self, synthetic_pin):
        health = pfam_db.check_pfam_health()
        assert not health["ready"] and "funsuite setup --tools pfam" in health["errors"][0] and "FUNSUITE_PFAM_DIR names this directory" in health["errors"][0]

    def test_interproscans_copy_is_linked_when_it_is_the_pinned_file(self, tmp_path, synthetic_pin):
        plain, _, fetch, calls = synthetic_pin
        manifest = pfam_db.build_installation(pfam_db.pfam_root(), fetch=fetch, interproscan_file=plain)
        assert manifest["source"] == "interproscan" and calls == [] and (pfam_db.pfam_root() / "Pfam-A.hmm").is_symlink()
        health = pfam_db.check_pfam_health()
        assert health["ready"], health["errors"] and health["source"] == "interproscan"

    def test_a_copy_that_is_not_the_pinned_file_is_never_linked_and_the_pinned_gzip_is_downloaded(self, tmp_path, synthetic_pin):
        _, _, fetch, calls = synthetic_pin
        other = tmp_path / "interproscan_pfam_a.hmm"
        other.write_bytes(b"HMMER3/f [3.3 | Nov 2019]\nNAME  other\n")
        manifest = pfam_db.build_installation(pfam_db.pfam_root(), fetch=fetch, interproscan_file=other)
        assert manifest["source"] == "download" and calls == [pfam_db.DOWNLOAD.url] and not (pfam_db.pfam_root() / "Pfam-A.hmm").is_symlink()
        assert pfam_db.check_pfam_health()["ready"] and pfam_db.installation_problems(pfam_db.pfam_root(), deep=True) == []

    def test_a_corrupted_download_is_refused_and_installs_nothing(self, tmp_path, synthetic_pin):
        def corrupt(url: str, target: Path):
            target.write_bytes(b"not the file")
            return target.stat().st_size, "0" * 64

        with pytest.raises(pfam_db.PinMismatch):
            pfam_db.build_installation(pfam_db.pfam_root(), fetch=corrupt, interproscan_file=None)
        assert not (pfam_db.pfam_root() / "manifest.json").exists() and not (pfam_db.pfam_root() / "Pfam-A.hmm").exists()

    def test_a_file_of_another_size_or_without_the_header_fails_the_preflight(self, tmp_path, synthetic_pin):
        plain, _, fetch, _ = synthetic_pin
        pfam_db.build_installation(pfam_db.pfam_root(), fetch=fetch, interproscan_file=plain)
        target = pfam_db.pfam_root() / "Pfam-A.hmm"
        target.unlink()
        target.write_bytes(b"short")
        health = pfam_db.check_pfam_health()
        assert not health["ready"] and "bytes, the pinned Pfam 38.2" in health["errors"][0]

    def test_the_manifest_of_another_release_is_refused(self, tmp_path, synthetic_pin):
        plain, _, fetch, _ = synthetic_pin
        pfam_db.build_installation(pfam_db.pfam_root(), fetch=fetch, interproscan_file=plain)
        manifest_file = pfam_db.pfam_root() / "manifest.json"
        manifest = json.loads(manifest_file.read_text())
        manifest["release"] = "37.0"
        manifest_file.write_text(json.dumps(manifest))
        assert not pfam_db.check_pfam_health()["ready"]

    def test_bootstrap_keeps_a_complete_installation(self, tmp_path, synthetic_pin, monkeypatch):
        plain, _, fetch, _ = synthetic_pin
        monkeypatch.setattr(pfam_db, "interproscan_hmm", lambda: plain)
        pfam_db.bootstrap_pfam()
        first = (pfam_db.pfam_root() / "manifest.json").read_text()
        monkeypatch.setattr(pfam_db, "download", fetch)
        pfam_db.bootstrap_pfam()
        assert (pfam_db.pfam_root() / "manifest.json").read_text() == first


# ---------------------------------------------------------------------------------------------
# The contract and the wiring
# ---------------------------------------------------------------------------------------------


class TestTheWiring:
    def test_the_policy_is_at_least_1_16(self):
        assert policy_at_least(1, 16, 0)

    def test_the_combining_strategies_verify_pfam_and_a_single_predictor_does_not(self):
        from funsuite_bgc_np.gene_prediction import STRATEGY_TOOLS, strategy_tools

        assert "pfam" in STRATEGY_TOOLS["combined"] and "pfam" in STRATEGY_TOOLS["combined_evm"] and "pfam" not in STRATEGY_TOOLS["geneml"]
        assert "pfam" in strategy_tools("combined")

    def test_setup_installs_pfam_after_interproscan_with_no_environment(self):
        from funsuite_bgc_np import setup_tools

        step = setup_tools.SETUP_STEP_BY_TOOL["pfam"]
        assert step.after == ("interproscan",) and step.requires == () and step.env is None and "pfam" in setup_tools.KNOWN_TOOLS
        order = [s.tool for s in setup_tools.SETUP_STEPS]
        assert order.index("pfam") < order.index("gene_evidence")

    def test_the_asset_root_is_third_party_pfam(self, monkeypatch):
        from funsuite_bgc_np import tool_assets

        monkeypatch.delenv("FUNSUITE_PFAM_DIR", raising=False)
        assert tool_assets.asset_dir_variable("pfam") == "FUNSUITE_PFAM_DIR"
        assert pfam_db.pfam_root() == (tool_assets.third_party_dir() / "pfam").resolve()

    def test_an_older_report_has_no_pfam_and_loads(self):
        from gene_prediction_testkit import complete_report

        report = complete_report()
        assert report.pfam_scan is not None  # the synthetic report of the web's tests carries one (T567)
        data = json.loads(report.model_dump_json())
        data.pop("pfam_scan")
        assert GenePredictionReport.model_validate(data).pfam_scan is None

    def test_the_stage_count_has_one_more_stage_for_the_scan(self):
        from funsuite_bgc_np.gene_prediction import strategies as st

        assert st.stage_count("combined", host_requested=False) == st.stage_count("combined", host_requested=False, pfam_requested=False) + 1
        predictors = len([tool for tool in st.combined_settings()["predictors"] if not (tool == "annevo" and st.annevo_opted_out())])
        assert st.stage_count("combined", host_requested=False) == predictors + 2 + 1 + 1 + 1 + 1  # the predictors, MetaEuk and miniprot, the Pfam scan, the consensus, the selection, the projection


@pytest.mark.integration
class TestThePfam38_2OnTheStarships:
    """The real Pfam-A 38.2 on the three Starbase Starships (committed copies of T554). Needs ``funsuite setup --tools pfam`` (or InterProScan's file)."""

    @pytest.mark.parametrize(
        ("sample", "families"),
        [
            ("SSB000002.1", {"PF11917", "PF17111", "PF13374", "PF05699"}),  # DUF3435 (the captain's), PigL_N, TPR_10 and a hAT dimerisation domain
            ("SSB000003.1", {"PF11917", "PF12520", "PF29418", "PF01794", "PF00004"}),  # DUF3435, DUF3723 and its N-terminal domain, Ferric_reduct, AAA
            ("SSB000004.1", {"PF00636", "PF00271", "PF03368"}),  # the Dicer domains
        ],
    )
    def test_the_domain_loci_of_a_starship(self, sample, families, tmp_path):
        from funsuite_bgc_np.pfam_db import check_pfam_health

        health = check_pfam_health()
        if not health["ready"]:
            pytest.skip(f"Pfam is not installed: {health['errors']}")
        path = REPO_ROOT / "tests" / "fixtures" / "gene_prediction" / "starships" / f"{sample}.gbk"
        guard = check_single_sequence_input(path, 1_192_580)
        assert guard.accepted
        result = ps.run_pfam_scan(guard, tmp_path / "out", cpus=4)
        assert result.answered, result.reason
        loci = ps.merge_domain_loci(result.hits)
        assert families <= {locus.family for locus in loci}
        assert all(locus.best_bitscore > 0 and 1 <= locus.start <= locus.end <= guard.length for locus in loci)
