"""Tests for the BiG-SCAPE 2 wrapper: staging, command, cache, failures and output parsing.

Parsing is checked against ``tests/fixtures/bigscape``: the database and per-bin output
files of four real BiG-SCAPE 2.0.3 runs sharing one output directory (see its README).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import yaml
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import CompoundLocation, FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import bigscape
from funsuite_bgc_np.base import declared_directories
from funsuite_bgc_np.bigscape import (
    annotate_raw_bgcs_with_bigscape,
    bigscape_run_completed,
    find_bigscape_db,
    find_bigscape_reference_dir,
    find_pfam_database,
    find_run_labels,
    parse_bigscape_results,
    run_bigscape,
    sanitize_locus_tag,
    select_bigscape_inputs,
    stage_predicted_bgcs,
    stage_sample_inputs,
    staged_record_stem,
    verify_bigscape_dependencies,
)
from funsuite_bgc_np.consolidation.genome_io import derive_cds_translation
from funsuite_bgc_np.consolidation.merger import RawBGC

REPO = Path(__file__).resolve().parents[1]
_real_subprocess_run = subprocess.run
FIXTURE = REPO / "tests" / "fixtures" / "bigscape"
RUN_C03 = "funsuite_candidates_2026-09-24_11-15-30"
RUN_C07 = "funsuite_candidates_2026-09-24_11-15-34"
RUN_MIX = "funsuite_mix_2026-09-24_11-15-36"
RUN_C03_SUBSET = "funsuite_candidates_2026-09-24_11-15-39"
ISO_AF = "antiSMASH_8_NC_007197.1_region002"
ISO_PU = "antiSMASH_8_WIWV01000194.1_region001"
XAN_AF = "antiSMASH_8_NC_007198.1_region004"
XAN_SLICE = "assembly_slice_NC_007198.1_666714_729049"
CODING = "ATGAAGGTCCTCGTTCTAGGCTCGGGAGGCATCGGAAGCCGTTGA"


def _db_families(run_label: str, cutoff: float, mix: bool) -> dict[str, str]:
    """Independent oracle: family rows filtered on ``run_id``, ``cutoff`` and ``bin_label``."""
    bin_filter = "f.bin_label = 'mix'" if mix else "f.bin_label != 'mix'"
    with sqlite3.connect(FIXTURE / "bigscape.db") as conn:
        rows = conn.execute(
            f"""
            SELECT g.path, f.id FROM bgc_record_family brf
            JOIN family f ON f.id = brf.family_id
            JOIN run ON run.id = f.run_id
            JOIN bgc_record r ON r.id = brf.record_id
            JOIN gbk g ON g.id = r.gbk_id
            WHERE run.label = ? AND f.cutoff = ? AND {bin_filter}
            """,
            (run_label, cutoff),
        ).fetchall()
    return {Path(path).stem: f"FAM_{fam:05d}" for path, fam in rows}


def _raw(tool: str, original_id: str, scaffold: str = "scaffold_1", start: int = 1, end: int = 45, **kw) -> RawBGC:
    return RawBGC(tool_name=tool, original_id=original_id, scaffold=scaffold, start=start, end=end, raw_class="NRPS", **kw)


def _record_with_minus_two_exon_cds() -> tuple[SeqRecord, SeqFeature]:
    """145-nt scaffold with CODING split by a 20-nt intron on the minus strand.

    Exon 1 is 0-based 85..105 and exon 2 is 40..65, listed in transcript order as a minus-strand
    Biopython ``CompoundLocation`` (GenBank ``complement(join(41..65,86..105))``).
    """
    gene = "C" * 10 + CODING[:20] + "GTAAGTTAACTAACTTGCAG" + CODING[20:] + "G" * 10
    rec = SeqRecord(
        Seq("A" * 30 + str(Seq(gene).reverse_complement()) + "A" * 30),
        id="scaffold_1",
        annotations={"molecule_type": "DNA"},
    )
    cds = SeqFeature(
        CompoundLocation([FeatureLocation(85, 105, strand=-1), FeatureLocation(40, 65, strand=-1)]),
        type="CDS",
        qualifiers={"locus_tag": ["TWO_EXON"]},
    )
    rec.features.append(cds)
    return rec, cds


class TestStaging:
    def test_sanitize_locus_tag(self):
        assert sanitize_locus_tag("antismash_region01") == "antismash_region"
        assert len(sanitize_locus_tag("antismash_region01")) <= 16
        assert sanitize_locus_tag("short_id") == "short_id"
        assert sanitize_locus_tag("id with spaces!@#") == "id_with_spaces__"

    def test_find_pfam_database(self, tmp_path: Path):
        fake_pfam = tmp_path / "Pfam-A.hmm"
        fake_pfam.write_text("HMMER3/f")
        assert find_pfam_database(custom_path=fake_pfam) == fake_pfam
        with pytest.raises(FileNotFoundError, match="the file named by --pfam-path"):
            find_pfam_database(custom_path=tmp_path / "nonexistent.hmm")

    def test_find_pfam_database_reads_the_antismash_database_root(self, tmp_path: Path, monkeypatch):
        """antiSMASH is not installed here: its Pfam comes from the database root, newest first.

        No Pfam variable is set: ``conftest.py`` unsets them for every unit test (T120).
        """
        monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
        monkeypatch.setenv("FUNSUITE_ANTISMASH_DIR", str(tmp_path / "db"))
        for version in ("35.0", "37.0"):
            (tmp_path / "db" / "pfam" / version).mkdir(parents=True)
            (tmp_path / "db" / "pfam" / version / "Pfam-A.hmm").write_text("HMMER3/f")
        assert find_pfam_database() == tmp_path / "db" / "pfam" / "37.0" / "Pfam-A.hmm"

    def test_staged_record_stem_includes_scaffold(self):
        # antiSMASH numbers regions per record, so the original ID alone is not unique.
        assert staged_record_stem("antiSMASH_8", "NC_007194.1", "region001") == "antiSMASH_8_NC_007194.1_region001"
        assert staged_record_stem("antiSMASH_8", "NC_007195.1", "region001") == "antiSMASH_8_NC_007195.1_region001"
        assert staged_record_stem("my tool", "gi|1|ref", "a/b") == "my_tool_gi_1_ref_a_b"

    def test_stage_slice_adds_no_gene_kind_and_keeps_source_date(self, tmp_path: Path):
        rec = SeqRecord(Seq(CODING), id="scaffold_1", annotations={"date": "11-DEC-2025"})
        rec.features.append(SeqFeature(FeatureLocation(0, 45, strand=1), type="CDS", qualifiers={"locus_tag": ["GENE_001"]}))
        staged = stage_predicted_bgcs([_raw("fbgm", "bgc_01")], {"scaffold_1": rec}, tmp_path / "staged").files

        assert [p.name for p in staged] == ["fbgm_scaffold_1_bgc_01.gbk"]
        parsed = SeqIO.read(str(staged[0]), "genbank")
        assert len(parsed.name) <= 16
        assert parsed.annotations["date"] == "11-DEC-2025"
        (cds,) = [f for f in parsed.features if f.type == "CDS"]
        assert "translation" in cds.qualifiers
        # BiG-SCAPE reads gene_kind="biosynthetic" as a core gene: FunSuite never invents it.
        assert "gene_kind" not in cds.qualifiers

    def test_stage_slice_of_undated_record_does_not_invent_a_date(self, tmp_path: Path):
        rec = SeqRecord(Seq(CODING), id="scaffold_1")
        rec.features.append(SeqFeature(FeatureLocation(0, 45, strand=1), type="CDS", qualifiers={"locus_tag": ["G1"]}))
        staged = stage_predicted_bgcs([_raw("fbgm", "bgc_01")], {"scaffold_1": rec}, tmp_path / "staged").files
        assert "01-JAN-2026" not in staged[0].read_text()

    def test_stage_keeps_the_tools_gene_kind_and_drops_the_inputs(self, tmp_path: Path):
        """T309, decision 34: antiSMASH's region GenBank keeps the /gene_kind antiSMASH wrote; a slice of the
        assembly keeps the identity of each input gene model only, so an input /gene_kind (an antiSMASH GenBank
        given as the assembly) or an antiSMASH 4 /sec_met never makes BiG-SCAPE read a core gene."""
        region = SeqRecord(Seq(CODING + CODING), id="scaffold_1", annotations={"molecule_type": "DNA"})
        region.features = [
            SeqFeature(FeatureLocation(0, 45, strand=1), type="CDS", qualifiers={"locus_tag": ["CORE"], "gene_kind": ["biosynthetic"]}),
            SeqFeature(FeatureLocation(45, 90, strand=1), type="CDS", qualifiers={"locus_tag": ["OTHER"]}),
        ]
        region_gbk = tmp_path / "region.gbk"
        SeqIO.write(region, str(region_gbk), "genbank")
        assembly = SeqRecord(Seq(CODING + CODING), id="scaffold_1", annotations={"molecule_type": "DNA"})
        assembly.features = [
            SeqFeature(
                FeatureLocation(0, 45, strand=1),
                type="CDS",
                qualifiers={
                    "locus_tag": ["CORE"],
                    "gene": ["coreA"],
                    "product": ["polyketide synthase"],
                    "gene_kind": ["biosynthetic"],
                    "sec_met": ["Kind: biosynthetic"],
                    "note": ["EggNog:ENOG41"],
                    "db_xref": ["PFAM:PF00109"],
                    "EC_number": ["2.3.1.94"],
                },
            ),
            SeqFeature(FeatureLocation(45, 90, strand=1), type="CDS", qualifiers={"locus_tag": ["OTHER"], "sec_met": ["Kind: biosynthetic"]}),
        ]
        raw_from_file = _raw("antiSMASH_8", "region001", end=90, gbk_path=region_gbk)
        raw_slice = _raw("fbgm", "bgc_01", end=90)

        own, sliced = stage_predicted_bgcs([raw_from_file, raw_slice], {"scaffold_1": assembly}, tmp_path / "staged").files
        cds = {f.qualifiers["locus_tag"][0]: f for f in SeqIO.read(str(own), "genbank").features if f.type == "CDS"}
        assert cds["CORE"].qualifiers["gene_kind"] == ["biosynthetic"]
        assert "gene_kind" not in cds["OTHER"].qualifiers
        cds = {f.qualifiers["locus_tag"][0]: f for f in SeqIO.read(str(sliced), "genbank").features if f.type == "CDS"}
        assert sorted(cds["CORE"].qualifiers) == ["gene", "locus_tag", "product", "translation"]
        assert sorted(cds["OTHER"].qualifiers) == ["locus_tag", "translation"]
        # The assembly the slice came from is untouched (the slice copied each feature's qualifier dict).
        assert assembly.features[0].qualifiers["gene_kind"] == ["biosynthetic"]

    def test_stage_excludes_pseudo_and_untranslatable_cds(self, tmp_path: Path):
        """BiG-SCAPE reads /translation: CDS flagged /pseudo or without a protein are left out."""
        rec = SeqRecord(Seq(CODING + "N" * 45 + CODING), id="scaffold_1")
        rec.features = [
            SeqFeature(FeatureLocation(0, 45, strand=1), type="CDS", qualifiers={"locus_tag": ["GOOD"]}),
            SeqFeature(
                FeatureLocation(45, 90, strand=1),
                type="CDS",
                qualifiers={"locus_tag": ["PSEUDO"], "pseudo": [None], "note": ["translation unavailable: test"]},
            ),
            SeqFeature(FeatureLocation(90, 135, strand=1), type="CDS", qualifiers={"locus_tag": ["UPSTREAM"], "translation": ["MKVLVLGSGGIGSR"]}),
        ]
        result = stage_predicted_bgcs([_raw("fbgm", "bgc_02", end=135)], {"scaffold_1": rec}, tmp_path / "staged")
        parsed = SeqIO.read(str(result.files[0]), "genbank")
        cds = {f.qualifiers["locus_tag"][0]: f for f in parsed.features if f.type == "CDS"}
        assert set(cds) == {"GOOD", "UPSTREAM"}
        assert all("translation" in f.qualifiers and "pseudo" not in f.qualifiers for f in cds.values())
        assert cds["UPSTREAM"].qualifiers["translation"] == ["MKVLVLGSGGIGSR"]
        assert result.skipped_cds == {"fbgm_scaffold_1_bgc_02": ["PSEUDO: flagged /pseudo (no functional translation)"]}
        assert result.cds_skipped == 1

    def test_stage_slice_keeps_a_minus_strand_two_exon_cds(self, tmp_path: Path):
        """The slice keeps both exons, re-based, in transcript order; the protein is the spliced one."""
        rec, parent_cds = _record_with_minus_two_exon_cds()
        # 1-based 21..125 holds the whole gene (0-based parts 85..105 and 40..65 on the scaffold)
        result = stage_predicted_bgcs([_raw("fbgm", "bgc_10", start=21, end=125)], {"scaffold_1": rec}, tmp_path / "staged")

        parsed = SeqIO.read(str(result.files[0]), "genbank")
        (cds,) = [f for f in parsed.features if f.type == "CDS"]
        assert cds.location.strand == -1
        assert [(int(p.start), int(p.end)) for p in cds.location.parts] == [(65, 85), (20, 45)]
        assert str(cds.extract(parsed.seq)) == str(parent_cds.extract(rec.seq)) == CODING
        # Done-when of T66: equal to derive_cds_translation of the same feature on the scaffold
        assert cds.qualifiers["translation"] == [derive_cds_translation(parent_cds, rec.seq)[0]] == ["MKVLVLGSGGIGSR"]
        assert result.skipped_cds == {}
        assert "translation" not in parent_cds.qualifiers  # the assembly record is left unchanged

    def test_stage_slice_leaves_out_cds_crossing_the_candidate_boundary(self, tmp_path: Path):
        """A clipped CDS is not staged, and the parent's full-length /translation never reaches it."""
        rec = SeqRecord(Seq(CODING + CODING), id="scaffold_1")
        rec.features = [
            SeqFeature(FeatureLocation(0, 45, strand=1), type="CDS", qualifiers={"locus_tag": ["FIRST"]}),
            SeqFeature(FeatureLocation(45, 90, strand=1), type="CDS", qualifiers={"locus_tag": ["SECOND"], "translation": ["MKVLVLGSGGIGSR"]}),
        ]
        raws = [_raw("fbgm", "bgc_03", end=60), _raw("fbgm", "bgc_04", start=20, end=90)]
        result = stage_predicted_bgcs(raws, {"scaffold_1": rec}, tmp_path / "staged")

        staged_cds = {
            path.stem: [(f.qualifiers["locus_tag"][0], f.qualifiers["translation"]) for f in SeqIO.read(str(path), "genbank").features if f.type == "CDS"]
            for path in result.files
        }
        assert staged_cds == {
            "fbgm_scaffold_1_bgc_03": [("FIRST", ["MKVLVLGSGGIGSR"])],
            "fbgm_scaffold_1_bgc_04": [("SECOND", ["MKVLVLGSGGIGSR"])],
        }
        assert result.skipped_cds == {
            "fbgm_scaffold_1_bgc_03": ["SECOND: crosses the candidate boundary scaffold_1:1-60"],
            "fbgm_scaffold_1_bgc_04": ["FIRST: crosses the candidate boundary scaffold_1:20-90"],
        }

    def test_stage_slice_honours_codon_start_and_skips_internal_stops(self, tmp_path: Path):
        """``/codon_start=2`` shifts the frame; a frame with an internal stop is not truncated but left out."""
        rec = SeqRecord(Seq("C" + CODING + "ATGTAAAAGTGA"), id="scaffold_1")
        rec.features = [
            SeqFeature(FeatureLocation(0, 46, strand=1), type="CDS", qualifiers={"locus_tag": ["PHASED"], "codon_start": ["2"]}),
            SeqFeature(FeatureLocation(46, 58, strand=1), type="CDS", qualifiers={"locus_tag": ["INTERNAL_STOP"]}),
        ]
        result = stage_predicted_bgcs([_raw("fbgm", "bgc_05", end=58)], {"scaffold_1": rec}, tmp_path / "staged")

        parsed = SeqIO.read(str(result.files[0]), "genbank")
        cds = {f.qualifiers["locus_tag"][0]: f for f in parsed.features if f.type == "CDS"}
        assert set(cds) == {"PHASED"}
        assert cds["PHASED"].qualifiers["translation"] == ["MKVLVLGSGGIGSR"]
        assert cds["PHASED"].qualifiers["codon_start"] == ["2"]
        assert result.skipped_cds == {"fbgm_scaffold_1_bgc_05": ["INTERNAL_STOP: no derivable translation (internal stop codon)"]}

    def test_stage_from_gbk_path_derives_missing_translations(self, tmp_path: Path):
        """The candidate's own GenBank: exon order, /codon_start and internal stops as for a slice."""
        rec, two_exon = _record_with_minus_two_exon_cds()
        tail = len(rec.seq)
        rec.seq = rec.seq + Seq("C" + CODING + "ATGTAAAAGTGA")
        rec.annotations["molecule_type"] = "DNA"
        phased = SeqFeature(FeatureLocation(tail, tail + 46, strand=1), type="CDS", qualifiers={"locus_tag": ["PHASED"], "codon_start": ["2"]})
        stop = SeqFeature(FeatureLocation(tail + 46, tail + 58, strand=1), type="CDS", qualifiers={"locus_tag": ["INTERNAL_STOP"]})
        rec.features += [phased, stop]
        region_gbk = tmp_path / "scaffold_1.region001.gbk"
        SeqIO.write(rec, str(region_gbk), "genbank")

        raw = _raw("antiSMASH_8", "region001", end=len(rec.seq), gbk_path=region_gbk)
        result = stage_predicted_bgcs([raw], None, tmp_path / "staged")

        parsed = SeqIO.read(str(result.files[0]), "genbank")
        cds = {f.qualifiers["locus_tag"][0]: f for f in parsed.features if f.type == "CDS"}
        assert set(cds) == {"TWO_EXON", "PHASED"}
        assert len(cds["TWO_EXON"].location.parts) == 2
        for tag, feature in (("TWO_EXON", two_exon), ("PHASED", phased)):
            assert cds[tag].qualifiers["translation"] == [derive_cds_translation(feature, rec.seq)[0]] == ["MKVLVLGSGGIGSR"]
        assert result.skipped_cds == {"antiSMASH_8_scaffold_1_region001": ["INTERNAL_STOP: no derivable translation (internal stop codon)"]}

    def test_stage_same_region_number_on_two_scaffolds_gives_two_records(self, tmp_path: Path):
        records = {}
        for name in ("scaffold_1", "scaffold_2"):
            records[name] = SeqRecord(Seq(CODING), id=name)
            records[name].features.append(SeqFeature(FeatureLocation(0, 45, strand=1), type="CDS", qualifiers={"locus_tag": [f"{name}_g1"]}))
        raws = [_raw("antiSMASH_8", "region001", scaffold="scaffold_1"), _raw("antiSMASH_8", "region001", scaffold="scaffold_2")]
        staged = stage_predicted_bgcs(raws, records, tmp_path / "staged").files
        assert len({p.name for p in staged}) == 2

        gcf_map = {"antiSMASH_8_scaffold_1_region001": "FAM_00001", "antiSMASH_8_scaffold_2_region001": "FAM_00002"}
        assert annotate_raw_bgcs_with_bigscape(raws, gcf_map) == 2
        assert [r.metadata["gcf_id"] for r in raws] == ["FAM_00001", "FAM_00002"]

    def test_stage_keeps_the_tools_own_region_features_that_a_slice_lacks(self, tmp_path: Path):
        """The real antiSMASH 8 region of Af293: its own record carries the region / protocluster /
        proto_core features and gene_kind qualifiers BiG-SCAPE bins and extends by; a slice of the
        assembly for the same span has a synthetic region only (T114: why an unreadable file is an error)."""
        region = REPO / "tests" / "fixtures" / "antismash" / "NC_007199.1.region001.gbk"
        own = SeqIO.read(region, "genbank")
        raw = _raw("antiSMASH_8", "region001", scaffold="NC_007199.1", end=len(own.seq), gbk_path=region)
        (own_staged,) = stage_predicted_bgcs([raw], None, tmp_path / "own").files

        staged_types = {f.type for f in SeqIO.read(own_staged, "genbank").features}
        assert {"region", "cand_cluster", "protocluster", "proto_core"} <= staged_types

        parent = SeqRecord(own.seq, id="NC_007199.1", features=[f for f in own.features if f.type in ("CDS", "gene")])
        slice_raw = _raw("fbgm", "bgc_01", scaffold="NC_007199.1", end=len(own.seq))
        (slice_staged,) = stage_predicted_bgcs([slice_raw], {"NC_007199.1": parent}, tmp_path / "slice").files
        assert {"cand_cluster", "protocluster", "proto_core"}.isdisjoint(f.type for f in SeqIO.read(slice_staged, "genbank").features)

    @pytest.mark.parametrize("kind", ["truncated", "missing", "empty", "not_utf8"])
    def test_stage_an_unreadable_own_genbank_raises_and_is_not_replaced_by_a_slice(self, tmp_path: Path, kind: str):
        """T114: the candidate's own GenBank cannot be read: the error names the file and the assembly
        slice is not staged in its place (it would be another record than the tool's own)."""
        real = (REPO / "tests" / "fixtures" / "antismash" / "NC_007199.1.region001.gbk").read_text(encoding="utf-8")
        region = tmp_path / f"{kind}.region001.gbk"
        if kind == "truncated":
            region.write_text(real[: len(real) // 3], encoding="utf-8")
        elif kind == "empty":
            region.write_text("", encoding="utf-8")
        elif kind == "not_utf8":
            region.write_bytes(b"LOCUS       X  10 bp\n\xff\xfe\n")
        assembly = SeqRecord(Seq(CODING), id="scaffold_1")
        assembly.features.append(SeqFeature(FeatureLocation(0, 45, strand=1), type="CDS", qualifiers={"locus_tag": ["G1"]}))
        raw = _raw("antiSMASH_8", "region001", gbk_path=region)
        staging = tmp_path / "staged"

        with pytest.raises(ValueError, match=rf"antiSMASH_8:region001: its GenBank file {region} .*cannot be staged") as error:
            stage_predicted_bgcs([raw], {"scaffold_1": assembly}, staging)

        assert "not replaced by a slice of the assembly" in str(error.value) or "holds no GenBank record" in str(error.value)
        assert list(staging.glob("*.gbk")) == []

    def test_stage_refuses_duplicate_record_names(self, tmp_path: Path):
        rec = SeqRecord(Seq(CODING), id="scaffold_1")
        with pytest.raises(ValueError, match="share the BiG-SCAPE record name"):
            stage_predicted_bgcs([_raw("fbgm", "bgc_01"), _raw("fbgm", "bgc_01")], {"scaffold_1": rec}, tmp_path / "staged")

    def test_annotate_matches_the_staged_stem_only(self):
        raw_bgc = _raw("antiSMASH_8", "region001", scaffold="NC_007194.1")
        # Neither the bare original ID nor the scaffold name identifies the staged record.
        assert annotate_raw_bgcs_with_bigscape([raw_bgc], {"region001": "FAM_1", "NC_007194.1": "FAM_2"}) == 0
        assert "gcf_id" not in raw_bgc.metadata
        assert annotate_raw_bgcs_with_bigscape([raw_bgc], {"antiSMASH_8_NC_007194.1_region001": "FAM_00100"}) == 1
        assert raw_bgc.metadata["gcf_id"] == "FAM_00100"


@pytest.fixture
def default_locations(tmp_path: Path, monkeypatch) -> dict[str, Path]:
    """Every default Pfam and reference location moved into ``tmp_path``, all variables unset.

    ``FUNSUITE_PFAM_PATH``, ``PFAM_PATH`` and ``FUNSUITE_BIGSCAPE_REFERENCE_DIR`` are unset for every unit
    test by ``conftest.py`` (``_no_host_tool_envs``, T120; pinned in ``test_host_environment.py``),
    so each test below sets the ones it needs. Nothing exists yet: ``home_pfam``
    (``~/.funsuite/pfam/Pfam-A.hmm``), ``antismash_pfam`` (the antiSMASH databases' Pfam 35.0),
    ``home_ref`` (``~/.funsuite/bigscape/mibig``) and ``env_ref``
    (``<FUNSUITE_BIGSCAPE_ENV>/share/bigscape/mibig``); those two directory names keep ``mibig``
    on purpose (T130), an existing installation may hold references there.
    """
    monkeypatch.setenv("HOME", str(tmp_path / "home"))  # what `~` in a variable expands to
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    monkeypatch.setenv("FUNSUITE_ANTISMASH_DIR", str(tmp_path / "db"))
    monkeypatch.setenv("FUNSUITE_BIGSCAPE_ENV", str(tmp_path / "funsuite-bigscape"))
    return {
        "home_pfam": tmp_path / "home" / ".funsuite" / "pfam" / "Pfam-A.hmm",
        "antismash_pfam": tmp_path / "db" / "pfam" / "35.0" / "Pfam-A.hmm",
        "home_ref": tmp_path / "home" / ".funsuite" / "bigscape" / "mibig",
        "env_ref": tmp_path / "funsuite-bigscape" / "share" / "bigscape" / "mibig",
    }


def _pfam(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("HMMER3/f")
    return path


def _reference_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "BGC0000001.gbk").write_text("LOCUS BGC0000001\n//\n")
    return path


class TestExplicitPathsAreUsedAlone:
    """T99: a Pfam file or reference directory named explicitly is never replaced by a default."""

    def test_unset_the_defaults_keep_their_order(self, default_locations):
        antismash_pfam = _pfam(default_locations["antismash_pfam"])
        assert find_pfam_database() == antismash_pfam
        home_pfam = _pfam(default_locations["home_pfam"])
        assert find_pfam_database() == home_pfam

        assert find_bigscape_reference_dir() is None
        env_ref = _reference_dir(default_locations["env_ref"])
        assert find_bigscape_reference_dir() == env_ref
        home_ref = _reference_dir(default_locations["home_ref"])
        assert find_bigscape_reference_dir() == home_ref

    @pytest.mark.parametrize("variable", ["FUNSUITE_PFAM_PATH", "PFAM_PATH"])
    def test_a_wrong_pfam_variable_is_named_not_replaced(self, variable, default_locations, tmp_path, monkeypatch):
        default = _pfam(default_locations["antismash_pfam"])
        monkeypatch.setenv(variable, str(tmp_path / "missing" / "Pfam-A.hmm"))
        with pytest.raises(FileNotFoundError) as err:
            find_pfam_database()
        message = str(err.value)
        assert f"the file named by {variable}" in message
        assert str(tmp_path / "missing" / "Pfam-A.hmm") in message
        assert f"would otherwise read {default}" in message

    def test_a_wrong_pfam_variable_without_any_default_still_says_so(self, default_locations, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_PFAM_PATH", str(tmp_path / "missing.hmm"))
        with pytest.raises(FileNotFoundError, match="named by FUNSUITE_PFAM_PATH.*no default Pfam-A.hmm is installed"):
            find_pfam_database()

    def test_the_named_pfam_wins_and_the_precedence_holds(self, default_locations, tmp_path, monkeypatch):
        _pfam(default_locations["antismash_pfam"])
        named = _pfam(tmp_path / "home" / "pfam38" / "Pfam-A.hmm")
        monkeypatch.setenv("PFAM_PATH", str(tmp_path / "missing.hmm"))
        monkeypatch.setenv("FUNSUITE_PFAM_PATH", "~/pfam38/Pfam-A.hmm")
        assert find_pfam_database() == named  # FUNSUITE_PFAM_PATH beats PFAM_PATH; ~ is expanded
        custom = _pfam(tmp_path / "custom.hmm")
        monkeypatch.setenv("FUNSUITE_PFAM_PATH", str(tmp_path / "missing.hmm"))
        assert find_pfam_database(custom) == custom  # the argument beats both variables

    def test_no_pfam_anywhere_names_the_variable_and_setup(self, default_locations):
        with pytest.raises(FileNotFoundError) as err:
            find_pfam_database()
        message = str(err.value)
        assert str(default_locations["home_pfam"]) in message
        assert "FUNSUITE_PFAM_PATH" in message and "funsuite setup" in message

    @pytest.mark.parametrize("kind", ["missing", "empty"])
    def test_a_wrong_reference_variable_is_named_not_replaced(self, kind, default_locations, tmp_path, monkeypatch):
        default = _reference_dir(default_locations["home_ref"])
        named = tmp_path / "references"
        if kind == "empty":
            named.mkdir()
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_REFERENCE_DIR", str(named))
        with pytest.raises(FileNotFoundError) as err:
            find_bigscape_reference_dir()
        message = str(err.value)
        assert f"{named}, named by FUNSUITE_BIGSCAPE_REFERENCE_DIR, holds no .gbk file" in message
        assert f"would otherwise pass {default}" in message

    def test_the_named_reference_directory_wins(self, default_locations, tmp_path, monkeypatch):
        _reference_dir(default_locations["home_ref"])
        named = _reference_dir(tmp_path / "references")
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_REFERENCE_DIR", str(named))
        assert find_bigscape_reference_dir() == named
        custom = _reference_dir(tmp_path / "custom_references")
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_REFERENCE_DIR", str(tmp_path / "missing"))
        assert find_bigscape_reference_dir(custom) == custom
        monkeypatch.delenv("FUNSUITE_BIGSCAPE_REFERENCE_DIR")
        with pytest.raises(FileNotFoundError, match="named by the reference_dir argument"):
            find_bigscape_reference_dir(tmp_path / "missing")

    def test_the_named_reference_directory_expands_the_home_directory(self, default_locations, tmp_path, monkeypatch):
        named = _reference_dir(tmp_path / "home" / "references")
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_REFERENCE_DIR", "~/references")
        assert find_bigscape_reference_dir() == named

    @pytest.mark.parametrize("value", ["", None])
    def test_an_empty_retired_variable_is_not_a_setting(self, value, default_locations, monkeypatch):
        """Like every other variable of the package: empty is unset (``_explicit_path``)."""
        if value is not None:
            monkeypatch.setenv("FUNSUITE_BIGSCAPE_MIBIG", value)
        assert find_bigscape_reference_dir() is None

    @pytest.mark.parametrize("kind", ["existing", "missing"])
    def test_the_retired_variable_is_refused_naming_its_replacement(
        self, kind, default_locations, tmp_path, monkeypatch
    ):
        """T130: ``FUNSUITE_BIGSCAPE_MIBIG`` is never read as an alias, whether or not its value is usable."""
        value = _reference_dir(tmp_path / "references") if kind == "existing" else tmp_path / "missing"
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_MIBIG", str(value))
        with pytest.raises(bigscape.RetiredVariableError) as err:
            find_bigscape_reference_dir()
        message = str(err.value)
        assert message.startswith("FUNSUITE_BIGSCAPE_MIBIG is no longer read: it was renamed FUNSUITE_BIGSCAPE_REFERENCE_DIR")
        assert "Export FUNSUITE_BIGSCAPE_REFERENCE_DIR with the same directory instead, or unset FUNSUITE_BIGSCAPE_MIBIG" in message
        assert "non-MIBiG" in message

    def test_the_retired_variable_is_refused_even_beside_the_new_one_or_an_argument(
        self, default_locations, tmp_path, monkeypatch
    ):
        named = _reference_dir(tmp_path / "references")
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_REFERENCE_DIR", str(named))
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_MIBIG", str(named))
        with pytest.raises(bigscape.RetiredVariableError, match="FUNSUITE_BIGSCAPE_REFERENCE_DIR"):
            find_bigscape_reference_dir()
        with pytest.raises(bigscape.RetiredVariableError, match="FUNSUITE_BIGSCAPE_REFERENCE_DIR"):
            find_bigscape_reference_dir(named)

    def test_verification_names_a_wrong_variable(self, default_locations, tmp_path, monkeypatch):
        monkeypatch.setattr(bigscape, "bigscape_runtime_problem", lambda: None)
        _pfam(default_locations["antismash_pfam"])
        verify_bigscape_dependencies()
        monkeypatch.setenv("FUNSUITE_PFAM_PATH", str(tmp_path / "missing.hmm"))
        with pytest.raises(RuntimeError, match="Pfam database verification failed.*FUNSUITE_PFAM_PATH"):
            verify_bigscape_dependencies()
        monkeypatch.delenv("FUNSUITE_PFAM_PATH")
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_REFERENCE_DIR", str(tmp_path / "missing"))
        with pytest.raises(
            RuntimeError, match="reference directory verification failed.*FUNSUITE_BIGSCAPE_REFERENCE_DIR"
        ):
            verify_bigscape_dependencies()
        monkeypatch.delenv("FUNSUITE_BIGSCAPE_REFERENCE_DIR")
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_MIBIG", str(_reference_dir(tmp_path / "references")))
        with pytest.raises(RuntimeError, match="verification failed: FUNSUITE_BIGSCAPE_MIBIG is no longer read.*REFERENCE_DIR"):
            verify_bigscape_dependencies()

    def test_run_bigscape_passes_the_named_reference_and_refuses_a_wrong_one(
        self, default_locations, tmp_path, monkeypatch
    ):
        """Before T99 a missing reference directory was dropped and BiG-SCAPE ran without it."""
        in_dir = tmp_path / "predicted_bgcs"
        in_dir.mkdir()
        (in_dir / "fbgm_scaffold_1_bgc_01.gbk").write_text("LOCUS one\n//\n")
        pfam = _pfam(default_locations["antismash_pfam"])
        monkeypatch.setattr(bigscape, "bigscape_runtime_problem", lambda: None)
        monkeypatch.setattr(bigscape, "bigscape_version", lambda: "2.0.3")
        monkeypatch.setattr(bigscape, "bigscape_python", lambda: Path(sys.executable))
        fake = _FakeBigscape()
        monkeypatch.setattr(bigscape, "run_process", fake)

        with pytest.raises(RuntimeError, match="named by the reference_dir argument"):
            run_bigscape(in_dir, tmp_path / "bigscape", reference_dir=tmp_path / "missing")
        monkeypatch.setenv("FUNSUITE_PFAM_PATH", str(tmp_path / "missing.hmm"))
        with pytest.raises(RuntimeError, match="FUNSUITE_PFAM_PATH"):
            run_bigscape(in_dir, tmp_path / "bigscape")
        assert fake.calls == []

        monkeypatch.delenv("FUNSUITE_PFAM_PATH")
        references = _reference_dir(tmp_path / "references")
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_REFERENCE_DIR", str(references))
        run_bigscape(in_dir, tmp_path / "bigscape")
        (cmd,) = fake.calls
        assert cmd[cmd.index("-p") + 1] == str(pfam)
        assert cmd[cmd.index("--reference-dir") + 1] == str(references)

    def test_run_bigscape_refuses_the_retired_variable_before_any_work(self, default_locations, tmp_path, monkeypatch):
        """T130: a stale ``FUNSUITE_BIGSCAPE_MIBIG`` stops the run before BiG-SCAPE starts or anything is written."""
        in_dir = tmp_path / "predicted_bgcs"
        in_dir.mkdir()
        (in_dir / "fbgm_scaffold_1_bgc_01.gbk").write_text("LOCUS one\n//\n")
        _pfam(default_locations["antismash_pfam"])
        monkeypatch.setattr(bigscape, "bigscape_runtime_problem", lambda: None)
        fake = _FakeBigscape()
        monkeypatch.setattr(bigscape, "run_process", fake)
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_MIBIG", str(_reference_dir(tmp_path / "references")))

        with pytest.raises(RuntimeError, match="FUNSUITE_BIGSCAPE_MIBIG is no longer read.*FUNSUITE_BIGSCAPE_REFERENCE_DIR"):
            run_bigscape(in_dir, tmp_path / "bigscape")
        assert fake.calls == []
        assert not (tmp_path / "bigscape").exists()

    def test_the_cli_refuses_the_retired_variable_at_the_pre_flight_before_any_work(
        self, default_locations, tmp_path, monkeypatch
    ):
        """``funsuite bigscape`` with a stale ``FUNSUITE_BIGSCAPE_MIBIG``: the pre-flight (the real one,
        whose BiG-SCAPE package check is the only thing faked) stops it before staging, before
        BiG-SCAPE and before the output directory exists. The Snakemake gate and the web runner call
        the same ``ensure_tool_ready``."""
        from funsuite_bgc_np import cli

        sample = tmp_path / "sample"
        _touch_all(sample, ["antismash/NC_1.region001.gbk"])
        pfam = _pfam(default_locations["antismash_pfam"])
        for suffix in (".h3f", ".h3i", ".h3m", ".h3p"):
            pfam.with_name(pfam.name + suffix).write_text("pressed")
        monkeypatch.setattr(bigscape, "bigscape_runtime_problem", lambda: None)
        monkeypatch.setattr(cli, "stage_sample_inputs", lambda *a, **k: pytest.fail("inputs were staged"))
        monkeypatch.setattr(cli, "run_bigscape", lambda *a, **k: pytest.fail("BiG-SCAPE was started"))
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_MIBIG", str(tmp_path / "x"))
        out = tmp_path / "out"

        with pytest.raises(RuntimeError) as err:
            cli.main(["bigscape", str(sample), "--output-dir", str(out), "--log-dir", str(tmp_path / "logs")])

        message = str(err.value)
        assert "Tool 'bigscape' failed pre-flight verification" in message
        assert "FUNSUITE_BIGSCAPE_MIBIG is no longer read: it was renamed FUNSUITE_BIGSCAPE_REFERENCE_DIR" in message
        assert not out.exists() and not (sample / "bigscape").exists()

        # The new name is what works: the same pre-flight passes with it.
        monkeypatch.delenv("FUNSUITE_BIGSCAPE_MIBIG")
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_REFERENCE_DIR", str(_reference_dir(tmp_path / "references")))
        from funsuite_bgc_np.setup_tools import ensure_tool_ready

        ensure_tool_ready("bigscape")


class TestParseRealOutput:
    """Four real BiG-SCAPE 2.0.3 runs in one output directory and one database."""

    def test_find_bigscape_db_uses_the_upstream_default_name(self, tmp_path: Path):
        assert find_bigscape_db(FIXTURE) == FIXTURE / "bigscape.db"
        (tmp_path / "output.db").write_text("")  # not <dir name>.db: BiG-SCAPE never writes it
        assert find_bigscape_db(tmp_path) is None

    def test_find_run_labels_by_cutoff_and_label(self):
        assert find_run_labels(FIXTURE, 0.3, "funsuite_candidates") == [RUN_C03, RUN_C03_SUBSET]
        assert find_run_labels(FIXTURE, 0.3) == [RUN_C03, RUN_MIX, RUN_C03_SUBSET]
        assert find_run_labels(FIXTURE, 0.30) == find_run_labels(FIXTURE, 0.3)
        assert find_run_labels(FIXTURE, 0.7) == [RUN_C07]
        assert find_run_labels(FIXTURE, 0.3, "funsuite") == []  # a prefix of another label
        assert find_run_labels(FIXTURE, 0.5) == []

    def test_run_completion_comes_from_the_run_table(self):
        for run_label in (RUN_C03, RUN_C07, RUN_MIX, RUN_C03_SUBSET):
            assert bigscape_run_completed(FIXTURE, run_label)
        assert not bigscape_run_completed(FIXTURE, "funsuite_candidates_2020-01-01_00-00-00")

    @pytest.mark.parametrize(
        ("run_label", "cutoff", "mix"),
        [(RUN_C03, 0.3, False), (RUN_C07, 0.7, False), (RUN_MIX, 0.3, True), (RUN_C03_SUBSET, 0.3, False)],
    )
    def test_parse_matches_the_database_filtered_by_run_cutoff_and_bin(self, run_label, cutoff, mix):
        gcf_map, _ = parse_bigscape_results(FIXTURE, cutoff=cutoff, run_label=run_label, mix=mix)
        assert gcf_map
        assert gcf_map == _db_families(run_label, cutoff, mix)

    def test_one_record_has_a_family_per_run_so_unfiltered_reads_are_wrong(self):
        with sqlite3.connect(FIXTURE / "bigscape.db") as conn:
            families = conn.execute(
                "SELECT DISTINCT brf.family_id FROM bgc_record_family brf "
                "JOIN bgc_record r ON r.id = brf.record_id JOIN gbk g ON g.id = r.gbk_id WHERE g.path LIKE ?",
                (f"%{ISO_AF}.gbk",),
            ).fetchall()
        assert len(families) == 4

    def test_parse_first_run_at_cutoff_03(self):
        gcf_map, edges = parse_bigscape_results(FIXTURE, cutoff=0.3, run_label=RUN_C03)
        assert gcf_map == {ISO_AF: "FAM_00001", ISO_PU: "FAM_00001"}
        assert edges == [
            {"source": ISO_AF, "target": ISO_PU, "distance": 0.26, "jaccard": 0.82, "adjacency": 0.57, "dss": 0.73, "bin": "other"}
        ]

    def test_parse_defaults_to_the_newest_run(self):
        assert parse_bigscape_results(FIXTURE, cutoff=0.3, label="funsuite_candidates")[0] == {ISO_AF: "FAM_00007", ISO_PU: "FAM_00007"}
        assert parse_bigscape_results(FIXTURE, cutoff=0.3)[0] == {ISO_AF: "FAM_00007", ISO_PU: "FAM_00007"}

    def test_parse_cutoff_07_reads_every_classification_bin(self):
        gcf_map, edges = parse_bigscape_results(FIXTURE, cutoff=0.7)
        assert gcf_map == {
            XAN_AF: "FAM_00003",
            "antiSMASH_8_WIWV01000053.1_region001": "FAM_00003",
            ISO_AF: "FAM_00004",
            ISO_PU: "FAM_00004",
            "antiSMASH_8_NC_007194.1_region004": "FAM_00002",
            "antiSMASH_8_WIWV01000232.1_region001": "FAM_00002",
        }
        assert {e["bin"] for e in edges} == {"other", "terpene"}
        assert sorted(e["distance"] for e in edges) == [0.26, 0.39, 0.68]
        assert all(e["distance"] < 0.7 for e in edges)

    def test_parse_mix_bin_joins_the_slice_and_the_region_of_the_same_locus(self):
        gcf_map, edges = parse_bigscape_results(FIXTURE, cutoff=0.3, label="funsuite_mix", mix=True)
        assert gcf_map[XAN_SLICE] == gcf_map[XAN_AF] == "FAM_00006"
        assert {"source": XAN_AF, "target": XAN_SLICE, "distance": 0.0, "jaccard": 1.0, "adjacency": 1.0, "dss": 1.0, "bin": "mix"} in edges
        # The mix run has no classification bin.
        assert parse_bigscape_results(FIXTURE, cutoff=0.3, label="funsuite_mix", mix=False) == ({}, [])

    def test_parse_missing_run_or_cutoff_raises(self):
        with pytest.raises(FileNotFoundError, match="No BiG-SCAPE run with cutoff 0.5"):
            parse_bigscape_results(FIXTURE, cutoff=0.5)
        with pytest.raises(FileNotFoundError, match="run output not found"):
            parse_bigscape_results(FIXTURE, cutoff=0.3, run_label=RUN_C07)

    def test_parse_missing_clustering_file_raises(self, tmp_path: Path):
        copy = tmp_path / "bigscape"
        shutil.copytree(FIXTURE / "output_files", copy / "output_files")
        (copy / "output_files" / f"{RUN_C07}_c0.7" / "terpene" / "terpene_clustering_c0.7.tsv").unlink()
        with pytest.raises(FileNotFoundError, match="terpene_clustering_c0.7.tsv"):
            parse_bigscape_results(copy, cutoff=0.7, run_label=RUN_C07)


class _FakeBigscape:
    """Stands in for ``run_process``: writes what BiG-SCAPE 2.0.3 writes for a run."""

    def __init__(self, returncode: int = 0, write_output: bool = True, stderr: str = ""):
        self.calls: list[list[str]] = []
        self.envs: list[dict[str, str]] = []
        self.returncode = returncode
        self.write_output = write_output
        self.stderr = stderr
        self._clock = datetime(2026, 9, 24, 12, 0, 0, tzinfo=timezone.utc)

    def __call__(self, cmd, *args, **kwargs):
        self.calls.append(list(cmd))
        self.envs.append(dict(kwargs.get("env") or {}))
        if self.returncode == 0 and self.write_output:
            out = Path(cmd[cmd.index("-o") + 1])
            self._clock += timedelta(seconds=1)
            run_label = f"{cmd[cmd.index('--label') + 1]}_{self._clock:%Y-%m-%d_%H-%M-%S}"
            cutoff = float(cmd[cmd.index("--gcf-cutoffs") + 1])
            (out / "output_files" / f"{run_label}_c{cutoff}").mkdir(parents=True)
            with sqlite3.connect(out / f"{out.name}.db") as conn:
                conn.execute("CREATE TABLE IF NOT EXISTS run (id INTEGER PRIMARY KEY AUTOINCREMENT, label TEXT, end_time TEXT)")
                conn.execute("INSERT INTO run (label, end_time) VALUES (?, ?)", (run_label, f"{self._clock}"))
        res = MagicMock()
        res.returncode = self.returncode
        res.stdout = ""
        res.stderr = self.stderr
        return res


@pytest.fixture
def fake_env(tmp_path: Path, monkeypatch):
    """An input directory with one GenBank file, a fake Pfam and no real BiG-SCAPE."""
    in_dir = tmp_path / "predicted_bgcs"
    in_dir.mkdir()
    (in_dir / "fbgm_scaffold_1_bgc_01.gbk").write_text("LOCUS one\n//\n")
    pfam = tmp_path / "Pfam-A.hmm"
    pfam.write_text("HMMER3/f")
    monkeypatch.setattr(bigscape, "verify_bigscape_dependencies", lambda **_: None)
    monkeypatch.setattr(bigscape, "bigscape_version", lambda: "2.0.3")
    monkeypatch.setattr(bigscape, "bigscape_python", lambda: Path(sys.executable))
    monkeypatch.setattr(bigscape, "find_bigscape_reference_dir", lambda *a, **k: None)
    return in_dir, tmp_path / "bigscape", pfam


def _key_before_t135(input_dir: Path, input_files: list[Path], **params) -> str:
    """The cache key T111 wrote (no ``numpy_seed``): the same hash, without that one entry."""
    digest = hashlib.sha256()
    keyed = {
        "label": params["label"],
        "cutoff": float(params["cutoff"]),
        "classify": params["classify"],
        "mix": params["mix"],
        "include_singletons": params["include_singletons"],
        "pfam_path": str(params["pfam_path"]),
        "reference_dir": None,
        "version": params["version"],
        "hash_seed": bigscape.BIGSCAPE_HASH_SEED,
    }
    digest.update(json.dumps(keyed, sort_keys=True).encode())
    for f in input_files:
        digest.update(f"\0{f.relative_to(input_dir).as_posix()}\0{bigscape._sha256_file(f)}".encode())
    return digest.hexdigest()


class TestRunBigscape:
    def test_command_line(self, fake_env, monkeypatch):
        in_dir, out_dir, pfam = fake_env
        fake = _FakeBigscape()
        monkeypatch.setattr(bigscape, "run_process", fake)

        run = run_bigscape(input_dir=in_dir, output_dir=out_dir, pfam_path=pfam, cutoff=0.30, cores=2)

        (cmd,) = fake.calls
        # The interpreter runs the seeding launcher (`-c`), never `-m big_scape` (T135).
        assert cmd[:3] == [sys.executable, "-c", bigscape.bigscape_launcher_command(sys.executable)[2]]
        assert cmd[3] == "cluster" and "-m" not in cmd[:3]
        assert cmd[cmd.index("-i") + 1] == str(in_dir)
        assert cmd[cmd.index("-o") + 1] == str(out_dir)
        assert cmd[cmd.index("-p") + 1] == str(pfam)
        assert cmd[cmd.index("--label") + 1] == "funsuite"
        assert cmd[cmd.index("--classify") + 1] == "category"
        assert cmd[cmd.index("--gcf-cutoffs") + 1] == "0.3"
        assert cmd[cmd.index("--include-gbk") + 1] == "*"
        assert cmd[cmd.index("--cores") + 1] == "2"
        assert "--cutoffs" not in cmd
        assert {"--no-trees", "--force-gbk", "--quiet"} <= set(cmd)
        assert "--mix" not in cmd and "--include-singletons" not in cmd

        assert run.run_label == "funsuite_2026-09-24_12-00-01"
        assert run.cutoff_dir == out_dir / "output_files" / "funsuite_2026-09-24_12-00-01_c0.3"
        assert (run.reused, run.version, run.classify) == (False, "2.0.3", "category")
        (manifest,) = (out_dir / "funsuite_runs").glob("*.json")
        assert '"run_label": "funsuite_2026-09-24_12-00-01"' in manifest.read_text()

    def test_mix_classify_and_label_options(self, fake_env, monkeypatch):
        in_dir, out_dir, pfam = fake_env
        fake = _FakeBigscape()
        monkeypatch.setattr(bigscape, "run_process", fake)
        run_bigscape(in_dir, out_dir, pfam_path=pfam, classify="none", mix=True, include_singletons=True, label="sampleA")
        (cmd,) = fake.calls
        assert cmd[cmd.index("--classify") + 1] == "none"
        assert cmd[cmd.index("--label") + 1] == "sampleA"
        assert "--mix" in cmd and "--include-singletons" in cmd

    def test_cache_is_keyed_on_label_cutoff_and_input_content(self, fake_env, monkeypatch):
        in_dir, out_dir, pfam = fake_env
        fake = _FakeBigscape()
        monkeypatch.setattr(bigscape, "run_process", fake)

        first = run_bigscape(in_dir, out_dir, pfam_path=pfam, cutoff=0.3)
        again = run_bigscape(in_dir, out_dir, pfam_path=pfam, cutoff=0.3)
        assert len(fake.calls) == 1
        assert again.reused and again.run_label == first.run_label

        run_bigscape(in_dir, out_dir, pfam_path=pfam, cutoff=0.5)
        run_bigscape(in_dir, out_dir, pfam_path=pfam, cutoff=0.3, label="other_label")
        run_bigscape(in_dir, out_dir, pfam_path=pfam, cutoff=0.3, classify="class")
        assert len(fake.calls) == 4

        (in_dir / "fbgm_scaffold_1_bgc_01.gbk").write_text("LOCUS changed\n//\n")
        changed = run_bigscape(in_dir, out_dir, pfam_path=pfam, cutoff=0.3)
        assert len(fake.calls) == 5 and not changed.reused and changed.run_label != first.run_label

    def test_a_fixed_hash_seed_is_set_whatever_the_caller_and_the_cores(self, fake_env, monkeypatch):
        """T111: upstream has no seed, and its record order (hence every pair's orientation) follows
        Python's per-process string hashes, so the run gets a fixed ``PYTHONHASHSEED`` (measured: it
        makes the distances and edges identical run to run at 1, 4 and 10 cores)."""
        in_dir, out_dir, pfam = fake_env
        fake = _FakeBigscape()
        monkeypatch.setattr(bigscape, "run_process", fake)
        monkeypatch.setenv("PYTHONHASHSEED", "random")

        run_bigscape(in_dir, out_dir, pfam_path=pfam, cores=1)
        run_bigscape(in_dir, out_dir / "other", pfam_path=pfam, cores=7)

        assert bigscape.BIGSCAPE_HASH_SEED == "0"
        assert [env["PYTHONHASHSEED"] for env in fake.envs] == ["0", "0"]
        assert [cmd[cmd.index("--cores") + 1] for cmd in fake.calls] == ["1", "7"]  # cores stay the caller's
        (manifest,) = (out_dir / "funsuite_runs").glob("*.json")
        assert json.loads(manifest.read_text())["environment"] == {"PYTHONHASHSEED": "0", "numpy.random.seed": 0}

    def test_the_hash_seed_is_part_of_the_cache_key(self, fake_env, monkeypatch):
        """A run made without the seed (or with another) is never reused as this one."""
        in_dir, out_dir, pfam = fake_env
        fake = _FakeBigscape()
        monkeypatch.setattr(bigscape, "run_process", fake)

        run_bigscape(in_dir, out_dir, pfam_path=pfam)
        assert run_bigscape(in_dir, out_dir, pfam_path=pfam).reused and len(fake.calls) == 1

        monkeypatch.setattr(bigscape, "BIGSCAPE_HASH_SEED", "1")
        assert not run_bigscape(in_dir, out_dir, pfam_path=pfam).reused
        assert [env["PYTHONHASHSEED"] for env in fake.envs] == ["0", "1"]

    def test_the_numpy_seed_and_the_launcher_are_in_every_command_whatever_the_caller(self, fake_env, monkeypatch):
        """T135 (decision 26): BiG-SCAPE's Affinity Propagation has no ``random_state``, so the
        launcher seeds numpy's global generator; nothing the caller exports or passes can drop it."""
        in_dir, out_dir, pfam = fake_env
        fake = _FakeBigscape()
        monkeypatch.setattr(bigscape, "run_process", fake)
        monkeypatch.setenv("PYTHONHASHSEED", "random")
        monkeypatch.setenv("PYTHONPATH", "/nowhere")

        run_bigscape(in_dir, out_dir, pfam_path=pfam, cores=1)
        run_bigscape(in_dir, out_dir / "other", pfam_path=pfam, cores=7, classify="class", mix=True, cutoff=0.7)

        assert bigscape.BIGSCAPE_NUMPY_SEED == 0
        for cmd in fake.calls:
            assert cmd[1] == "-c" and "numpy.random.seed(0)" in cmd[2]
            assert "run_module('big_scape', run_name='__main__', alter_sys=True)" in cmd[2]
            assert "-m" not in cmd[:3] and cmd[3] == "cluster"
        (first_manifest,) = (out_dir / "funsuite_runs").glob("*.json")
        manifest = json.loads(first_manifest.read_text())
        assert manifest["environment"]["numpy.random.seed"] == 0
        assert manifest["command"] == fake.calls[0]  # the recorded command carries the launcher and the seed

    def test_the_numpy_seed_is_part_of_the_cache_key(self, fake_env, monkeypatch):
        """A run made without the numpy seed (before T135), or with another, is never reused."""
        in_dir, out_dir, pfam = fake_env
        fake = _FakeBigscape()
        monkeypatch.setattr(bigscape, "run_process", fake)

        run_bigscape(in_dir, out_dir, pfam_path=pfam)
        assert run_bigscape(in_dir, out_dir, pfam_path=pfam).reused and len(fake.calls) == 1

        monkeypatch.setattr(bigscape, "BIGSCAPE_NUMPY_SEED", 1)
        assert not run_bigscape(in_dir, out_dir, pfam_path=pfam).reused
        assert ["numpy.random.seed(0)" in cmd[2] for cmd in fake.calls] == [True, False]
        assert "numpy.random.seed(1)" in fake.calls[1][2]

        # The key without the seed (what T111 wrote) differs from the key with it.
        files = bigscape.bigscape_input_files(in_dir)
        kwargs = {
            "label": "funsuite",
            "cutoff": 0.3,
            "classify": "category",
            "mix": False,
            "include_singletons": False,
            "pfam_path": pfam,
            "reference_dir": None,
            "version": "2.0.3",
        }
        assert bigscape.bigscape_cache_key(in_dir, files, **kwargs) != _key_before_t135(in_dir, files, **kwargs)

    def test_cache_ignores_a_run_the_database_does_not_record_as_finished(self, fake_env, monkeypatch):
        in_dir, out_dir, pfam = fake_env
        fake = _FakeBigscape()
        monkeypatch.setattr(bigscape, "run_process", fake)
        first = run_bigscape(in_dir, out_dir, pfam_path=pfam)
        with sqlite3.connect(out_dir / "bigscape.db") as conn:
            conn.execute("UPDATE run SET end_time = NULL WHERE label = ?", (first.run_label,))
        assert not run_bigscape(in_dir, out_dir, pfam_path=pfam).reused
        assert len(fake.calls) == 2

    def test_nonzero_exit_raises_with_upstream_message(self, fake_env, monkeypatch):
        in_dir, out_dir, pfam = fake_env
        monkeypatch.setattr(bigscape, "run_process", _FakeBigscape(returncode=1, stderr="InvalidGBKError: boom"))
        with pytest.raises(RuntimeError, match="exit 1.*InvalidGBKError: boom"):
            run_bigscape(in_dir, out_dir, pfam_path=pfam)
        assert not (out_dir / "funsuite_runs").exists()

    def test_exit_zero_without_run_output_raises(self, fake_env, monkeypatch):
        in_dir, out_dir, pfam = fake_env
        monkeypatch.setattr(bigscape, "run_process", _FakeBigscape(write_output=False))
        with pytest.raises(RuntimeError, match="wrote no output_files/funsuite_<timestamp>_c0.3"):
            run_bigscape(in_dir, out_dir, pfam_path=pfam)

    def test_invalid_options_and_empty_input_raise_before_running(self, fake_env, monkeypatch, tmp_path: Path):
        in_dir, out_dir, pfam = fake_env
        fake = _FakeBigscape()
        monkeypatch.setattr(bigscape, "run_process", fake)
        with pytest.raises(ValueError, match="needs mix=True"):
            run_bigscape(in_dir, out_dir, pfam_path=pfam, classify="none")
        with pytest.raises(ValueError, match="--classify"):
            run_bigscape(in_dir, out_dir, pfam_path=pfam, classify="families")
        with pytest.raises(ValueError, match="label"):
            run_bigscape(in_dir, out_dir, pfam_path=pfam, label="../escape")
        empty = tmp_path / "empty"
        empty.mkdir()
        with pytest.raises(RuntimeError, match="No .gbk input"):
            run_bigscape(empty, out_dir, pfam_path=pfam)
        assert fake.calls == []


# What a sample holds after a fresh Snakemake run of the mining rules: antiSMASH's whole-record GenBank
# beside its region files, FunBGCeX's per-BGC GenBank in its two output trees, icsBGC's cluster files.
MINING_FILES = [
    "antismash/NC_1.region001.gbk",
    "antismash/NC_1.region002.gbk",
    "funbgcex/all_clusters/Org_BGCs/BGC1_NC_1_G1_G2.gbk",
    "funbgcex/results/NC_1_results/BGCs/BGC1_NC_1_G1_G2.gbk",
    "icsbgc/sample_ics_cluster_001.gbk",
]
WHOLE_RECORD = "antismash/NC_1.gbk"
# FunBGCeX's second copy of each BGC GenBank (byte-identical to the one under all_clusters/): read once (T133).
FUNBGCEX_TWIN = "funbgcex/results/NC_1_results/BGCs/BGC1_NC_1_G1_G2.gbk"
SELECTED = sorted(set(MINING_FILES) - {FUNBGCEX_TWIN})
# Everything the other steps and consolidation add under the same sample directory.
OTHER_STEP_FILES = [
    "consolidated/fungi_bgc_consolidated.gbk",
    "consolidated/sample_consolidated.gbk",
    "consolidated/clusters/BGC_001_NC_1.gbk",
    "consolidated/clusters_excluded/BGC_002_NC_1.gbk",
    "consolidated/predicted_bgcs/antiSMASH_8_NC_1_NC_1.region001.gbk",
    "consolidated/corefinder/x.gbk",
    "predicted_bgcs/legacy_before_t105.gbk",
    "bigscape/funsuite_input/antismash/NC_1.region001.gbk",
    "mibig_blast/hit.gbk",
    "corefinder/region.gbk",
    "logs/run.gbk",
    "bgc_annotate/a.gbk",
    "chemical_structure/s.gbk",
    "chemical_classification/c.gbk",
    "bioactivity_properties/b.gbk",
    # the same directories before the five-step renumbering, left on disk by a tree re-run in place (T252)
    "structures/s.gbk",
    "classification/chamois/chamois_input.gbk",
    "bioactivity/b.gbk",
]


def _touch_all(root: Path, names: list[str]) -> None:
    for name in names:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"LOCUS {Path(name).stem}\n//\n")


def _relative(paths: list[Path], root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in paths)


class TestSampleInputScope:
    """``funsuite bigscape <sample>`` reads the mining tools' GenBank files only, the same set
    before and after the sample was consolidated (T108)."""

    def test_the_selection_is_the_mining_files_less_the_antismash_whole_record(self, tmp_path: Path):
        _touch_all(tmp_path, [*MINING_FILES, WHOLE_RECORD])

        selection = select_bigscape_inputs(tmp_path)

        assert _relative(selection.files, tmp_path) == SELECTED
        assert _relative(selection.whole_record, tmp_path) == [WHOLE_RECORD]
        assert _relative(selection.duplicates, tmp_path) == [FUNBGCEX_TWIN]
        assert selection.elsewhere == [] and selection.undeclared == []
        assert selection.summary() == (
            f"BiG-SCAPE input: 4 GenBank file(s) under {tmp_path.resolve()}; "
            "left out: 1 antiSMASH whole-record GenBank file(s), 1 byte-identical copy(ies) of a selected file"
        )

    def test_a_rerun_after_consolidation_selects_the_same_files(self, tmp_path: Path):
        _touch_all(tmp_path, [*MINING_FILES, WHOLE_RECORD])
        fresh = select_bigscape_inputs(tmp_path)

        _touch_all(tmp_path, OTHER_STEP_FILES)  # consolidation, the other rules and Chemical Structure, Chemical Classification and Bioactivity & Properties ran
        after = select_bigscape_inputs(tmp_path)

        assert after.files == fresh.files
        assert _relative(after.elsewhere, tmp_path) == sorted(OTHER_STEP_FILES)
        assert f"{len(OTHER_STEP_FILES)} in results directories of other steps" in after.summary()
        # BiG-SCAPE's own recursive listing is the set that used to be read: it grew by all of them
        assert len(bigscape.bigscape_input_files(tmp_path)) == len(MINING_FILES) + 1 + len(OTHER_STEP_FILES)

    def test_names_are_matched_by_directory_at_any_depth_below_the_input_and_never_by_the_input_itself(self, tmp_path: Path):
        _touch_all(tmp_path, ["run/Consolidated/x.gbk", "run/antismash/NC_1.region001.gbk", "run/deeper/logs/y.gbk"])
        selection = select_bigscape_inputs(tmp_path / "run")
        assert _relative(selection.files, tmp_path / "run") == ["antismash/NC_1.region001.gbk"]
        assert _relative(selection.elsewhere, tmp_path / "run") == ["Consolidated/x.gbk", "deeper/logs/y.gbk"]

        # a directory of candidate records is read whole, whatever it is called or lies under
        _touch_all(tmp_path, ["results/consolidated/predicted_bgcs/a.gbk", "results/consolidated/predicted_bgcs/b.gbk"])
        staged = select_bigscape_inputs(tmp_path / "results" / "consolidated" / "predicted_bgcs")
        assert _relative(staged.files, tmp_path / "results" / "consolidated" / "predicted_bgcs") == ["a.gbk", "b.gbk"]

    def test_whole_record_is_left_out_only_beside_its_own_region_files(self, tmp_path: Path):
        _touch_all(
            tmp_path,
            [
                "antismash/A.gbk", "antismash/A.region001.gbk",  # A.gbk is a whole record
                "antismash/B.gbk",  # no region file of B: kept, it is the only file for B
                "other/A.gbk",  # same name, another directory: kept
                "antismash/C.region.gbk",  # not antiSMASH's `.region<NNN>.gbk`
                "antismash/C.gbk",
            ],
        )
        selection = select_bigscape_inputs(tmp_path)
        assert _relative(selection.whole_record, tmp_path) == ["antismash/A.gbk"]
        assert _relative(selection.files, tmp_path) == [
            "antismash/A.region001.gbk",
            "antismash/B.gbk",
            "antismash/C.gbk",
            "antismash/C.region.gbk",
            "other/A.gbk",
        ]

    def test_the_output_directory_is_never_an_input_whatever_it_is_called(self, tmp_path: Path):
        _touch_all(tmp_path, ["antismash/NC_1.region001.gbk", "my_run/funsuite_input/antismash/NC_1.region001.gbk"])
        selection = select_bigscape_inputs(tmp_path, exclude=[tmp_path / "my_run"])
        assert _relative(selection.files, tmp_path) == ["antismash/NC_1.region001.gbk"]
        assert _relative(selection.elsewhere, tmp_path) == ["my_run/funsuite_input/antismash/NC_1.region001.gbk"]

    def test_staging_copies_the_selection_keeping_relative_paths_and_replaces_an_earlier_staging(self, tmp_path: Path):
        sample, out = tmp_path / "sample", tmp_path / "sample" / "bigscape"
        _touch_all(sample, [*MINING_FILES, WHOLE_RECORD, *OTHER_STEP_FILES])

        staged = stage_sample_inputs(sample, out)

        assert staged == out.resolve() / "funsuite_input"
        assert _relative(list(staged.rglob("*.gbk")), staged) == SELECTED
        assert (staged / MINING_FILES[0]).read_bytes() == (sample / MINING_FILES[0]).read_bytes()
        assert (sample / MINING_FILES[0]).is_file()  # copied, not moved

        # a file that is no longer selected leaves the staging; a file FunSuite did not stage stays
        (staged / "notes.txt").write_text("mine")
        (sample / MINING_FILES[1]).unlink()
        stage_sample_inputs(sample, out)
        assert _relative(list(staged.rglob("*.gbk")), staged) == sorted(set(SELECTED) - {MINING_FILES[1]})
        assert (staged / "notes.txt").read_text() == "mine"
        assert not (staged / "antismash" / "NC_1.region002.gbk").exists()
        # the previous staging under the sample is itself never selected (it lies under bigscape/)
        assert not any("funsuite_input" in p.parts for p in select_bigscape_inputs(sample).files)

    def test_staging_reports_what_it_left_out_and_fails_when_nothing_is_left(self, tmp_path: Path):
        sample = tmp_path / "sample"
        _touch_all(sample, ["consolidated/predicted_bgcs/a.gbk", "antismash/NC_1.gbk", "antismash/NC_1.region001.gbk"])
        messages: list[str] = []
        reporter = MagicMock()
        reporter.progress.side_effect = lambda message, **_: messages.append(message)

        stage_sample_inputs(sample, tmp_path / "out", reporter=reporter)

        assert messages == [
            f"BiG-SCAPE input: 1 GenBank file(s) under {sample.resolve()}; left out: 1 in results directories of "
            "other steps, 1 antiSMASH whole-record GenBank file(s)"
        ]
        empty = tmp_path / "only_consolidated"
        _touch_all(empty, ["consolidated/predicted_bgcs/a.gbk"])
        with pytest.raises(RuntimeError, match=r"No \.gbk input for BiG-SCAPE under .*left out: 1 in results directories"):
            stage_sample_inputs(empty, tmp_path / "out2")
        with pytest.raises(FileNotFoundError, match="BiG-SCAPE input directory not found"):
            stage_sample_inputs(tmp_path / "missing", tmp_path / "out3")

    def test_the_cli_runs_bigscape_on_the_staged_selection_and_reuses_it_after_consolidation(
        self, tmp_path: Path, monkeypatch
    ):
        """What the ``bigscape_clustering`` rule runs (``funsuite bigscape results/<sample>``), with a fake
        BiG-SCAPE process: the command's ``-i`` is the staged copy, its manifest lists exactly the mining
        files, and the run after ``consolidated/`` appeared is the same run (same cache key, not run again)."""
        from funsuite_bgc_np import cli

        sample = tmp_path / "results" / "sample"
        out = sample / "bigscape"
        _touch_all(sample, [*MINING_FILES, WHOLE_RECORD])
        pfam = tmp_path / "Pfam-A.hmm"
        pfam.write_text("HMMER3/f")
        fake = _FakeBigscape()
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: None)
        monkeypatch.setattr(bigscape, "verify_bigscape_dependencies", lambda **_: None)
        monkeypatch.setattr(bigscape, "bigscape_version", lambda: "2.0.3")
        monkeypatch.setattr(bigscape, "bigscape_python", lambda: Path(sys.executable))
        monkeypatch.setattr(bigscape, "find_bigscape_reference_dir", lambda *a, **k: None)
        monkeypatch.setattr(bigscape, "run_process", fake)
        argv = ["bigscape", str(sample), "--output-dir", str(out), "--pfam-path", str(pfam)]

        assert cli.main([*argv, "--log-dir", str(tmp_path / "logs1")]) == 0

        (cmd,) = fake.calls
        assert cmd[cmd.index("-i") + 1] == str(out.resolve() / "funsuite_input")
        (manifest,) = (out / "funsuite_runs").glob("*.json")
        first = json.loads(manifest.read_text())
        assert first["input_files"] == SELECTED  # each FunBGCeX record once

        _touch_all(sample, OTHER_STEP_FILES)  # a consolidation happened
        assert cli.main([*argv, "--log-dir", str(tmp_path / "logs2")]) == 0

        assert len(fake.calls) == 1  # the same key: BiG-SCAPE was not run again
        (manifest,) = (out / "funsuite_runs").glob("*.json")
        assert json.loads(manifest.read_text()) == first

    # T133: the rule reads the directories it declares, and each distinct file once

    def test_only_reads_the_named_directories_and_reports_the_leftover_one(self, tmp_path: Path):
        """A sample tree holding ``antismash/`` and an ``fbgm/`` left by an earlier run: with
        ``only=["antismash"]`` (the directories the rule declares) nothing of ``fbgm/`` is read."""
        _touch_all(
            tmp_path,
            [
                "antismash/NC_1.region001.gbk",
                "antismash/NC_1.region002.gbk",
                "fbgm/leftover_cluster_1.gbk",
                "fbgm/leftover_cluster_2.gbk",
            ],
        )

        selection = select_bigscape_inputs(tmp_path, only=["antismash"])

        assert _relative(selection.files, tmp_path) == ["antismash/NC_1.region001.gbk", "antismash/NC_1.region002.gbk"]
        assert _relative(selection.undeclared, tmp_path) == ["fbgm/leftover_cluster_1.gbk", "fbgm/leftover_cluster_2.gbk"]
        assert selection.summary() == (
            f"BiG-SCAPE input: 2 GenBank file(s) under {tmp_path.resolve()}; "
            "left out: 2 in directories the run does not declare (--only)"
        )
        # without it, every directory is read (a sample directory given alone keeps its behaviour)
        assert len(select_bigscape_inputs(tmp_path).files) == 4

    def test_only_with_every_present_mining_directory_selects_what_the_sample_alone_does(self, tmp_path: Path):
        """The default tools' input set is unchanged: the rule's declared directories are the
        mining directories of a fresh run, so ``only`` naming them all equals no ``only`` at all."""
        _touch_all(tmp_path, [*MINING_FILES, WHOLE_RECORD, *OTHER_STEP_FILES])
        alone = select_bigscape_inputs(tmp_path)

        declared = select_bigscape_inputs(tmp_path, only=["antismash", "funbgcex", "icsbgc"])

        assert declared.files == alone.files
        assert _relative(declared.elsewhere, tmp_path) == _relative(alone.elsewhere, tmp_path)
        assert declared.undeclared == []

    def test_only_keeps_the_other_selection_rules_inside_the_named_directories(self, tmp_path: Path):
        _touch_all(
            tmp_path,
            ["antismash/NC_1.gbk", "antismash/NC_1.region001.gbk", "antismash/logs/x.gbk", "consolidated/c.gbk", "fbgm/f.gbk"],
        )
        selection = select_bigscape_inputs(tmp_path, only=["antismash", "consolidated"])
        assert _relative(selection.files, tmp_path) == ["antismash/NC_1.region001.gbk"]
        assert _relative(selection.whole_record, tmp_path) == ["antismash/NC_1.gbk"]
        # another step's directory stays out even when it is named, and is reported as such
        assert _relative(selection.elsewhere, tmp_path) == ["antismash/logs/x.gbk", "consolidated/c.gbk"]
        assert _relative(selection.undeclared, tmp_path) == ["fbgm/f.gbk"]

    def test_only_takes_names_relative_paths_or_absolute_paths_below_the_input(self, tmp_path: Path):
        _touch_all(tmp_path, ["a/x.gbk", "b/deep/y.gbk", "c/z.gbk"])
        assert declared_directories(tmp_path, ["a", "b/deep", tmp_path / "c", " a "]) == [
            tmp_path.resolve() / "a",
            tmp_path.resolve() / "b" / "deep",
            tmp_path.resolve() / "c",
        ]
        selection = select_bigscape_inputs(tmp_path, only=["b"])
        assert _relative(selection.files, tmp_path) == ["b/deep/y.gbk"]

    @pytest.mark.parametrize(
        ("only", "error", "message"),
        [
            (["missing"], FileNotFoundError, "'missing' is not a directory under"),
            (["a", "../elsewhere"], ValueError, "'../elsewhere' is not below the input directory"),
            ([], ValueError, "names no directory below"),
            (["", " "], ValueError, "names no directory below"),
        ],
    )
    def test_a_wrong_only_fails_naming_the_directory_and_never_selects_less_silently(
        self, tmp_path: Path, only, error, message
    ):
        _touch_all(tmp_path, ["a/x.gbk"])
        (tmp_path.parent / "elsewhere").mkdir(exist_ok=True)
        with pytest.raises(error, match=message):
            select_bigscape_inputs(tmp_path, only=only)
        with pytest.raises(error, match=message):
            stage_sample_inputs(tmp_path, tmp_path / "out", only=only)
        assert not (tmp_path / "out").exists()

    def test_a_declared_directory_that_is_a_symbolic_link_is_read(self, tmp_path: Path):
        real, sample = tmp_path / "real_antismash", tmp_path / "sample"
        _touch_all(real, ["NC_1.region001.gbk"])
        sample.mkdir()
        (sample / "antismash").symlink_to(real, target_is_directory=True)
        selection = select_bigscape_inputs(sample, only=["antismash"])
        assert _relative(selection.files, sample.resolve()) == ["antismash/NC_1.region001.gbk"]

    def test_byte_identical_files_are_selected_once_whatever_directory_or_tool_they_come_from(self, tmp_path: Path):
        """BiG-SCAPE 2.0.3 drops them itself by the SHA-256 of the content
        (``load_files.remove_duplicate_gbk``); the first path in sorted order is the one kept."""
        for name in ("x/a.gbk", "y/deep/copy_of_a.gbk", "z/a.gbk"):
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / name).write_text("LOCUS same\n//\n")
        (tmp_path / "x" / "b.gbk").write_text("LOCUS same \n//\n")  # one byte different: a different record

        selection = select_bigscape_inputs(tmp_path)

        assert _relative(selection.files, tmp_path) == ["x/a.gbk", "x/b.gbk"]
        assert _relative(selection.duplicates, tmp_path) == ["y/deep/copy_of_a.gbk", "z/a.gbk"]

    def test_only_and_duplicates_reach_the_staged_input_the_manifest_and_the_cache_key(
        self, tmp_path: Path, monkeypatch
    ):
        """What the rule runs (``funsuite bigscape results/<sample> --only <declared>``) with a fake BiG-SCAPE
        process. A leftover ``fbgm/`` is not read (not staged, not in the manifest) and each FunBGCeX record is
        listed once; the same ``--only`` again is the same run (same cache key, not run again)."""
        from funsuite_bgc_np import cli

        sample = tmp_path / "results" / "sample"
        _touch_all(sample, [*MINING_FILES, WHOLE_RECORD, "fbgm/leftover_1.gbk", "fbgm/leftover_2.gbk"])
        pfam = tmp_path / "Pfam-A.hmm"
        pfam.write_text("HMMER3/f")
        fake = _FakeBigscape()
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: None)
        monkeypatch.setattr(bigscape, "verify_bigscape_dependencies", lambda **_: None)
        monkeypatch.setattr(bigscape, "bigscape_version", lambda: "2.0.3")
        monkeypatch.setattr(bigscape, "bigscape_python", lambda: Path(sys.executable))
        monkeypatch.setattr(bigscape, "find_bigscape_reference_dir", lambda *a, **k: None)
        monkeypatch.setattr(bigscape, "run_process", fake)

        def run(out_name: str, *extra: str, log_name: str) -> dict:
            out = tmp_path / out_name
            argv = ["bigscape", str(sample), "--output-dir", str(out), "--pfam-path", str(pfam), *extra]
            assert cli.main([*argv, "--log-dir", str(tmp_path / log_name)]) == 0
            (manifest,) = (out / "funsuite_runs").glob("*.json")
            return json.loads(manifest.read_text())

        everything = run("out_all", log_name="logs1")
        declared = run("out_declared", "--only", "antismash,funbgcex,icsbgc", log_name="logs2")
        old_tool_left_behind = run("out_two", "--only", "antismash,funbgcex", log_name="logs3")

        assert everything["input_files"] == sorted([*SELECTED, "fbgm/leftover_1.gbk", "fbgm/leftover_2.gbk"])
        assert declared["input_files"] == SELECTED
        assert not any(name.startswith("fbgm/") for name in declared["input_files"])
        assert old_tool_left_behind["input_files"] == sorted(set(SELECTED) - {"icsbgc/sample_ics_cluster_001.gbk"})
        for out_name in ("out_declared", "out_two"):
            assert not (tmp_path / out_name / "funsuite_input" / "fbgm").exists()
        # the same files give the same key on a rerun (reusable, not run again)
        again = run("out_declared", "--only", "antismash , funbgcex,icsbgc", log_name="logs4")
        assert again["cache_key"] == declared["cache_key"]
        assert len(fake.calls) == 3

    def test_the_cli_refuses_a_wrong_only_before_any_pre_flight_or_output(self, tmp_path: Path, monkeypatch, capsys):
        from funsuite_bgc_np import cli

        sample = tmp_path / "sample"
        _touch_all(sample, ["antismash/NC_1.region001.gbk"])
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: pytest.fail("pre-flight ran"))
        for only in ("funbgcex", ""):
            with pytest.raises(SystemExit) as exit_info:
                cli.main(["bigscape", str(sample), "--only", only, "--log-dir", str(tmp_path / "logs")])
            assert exit_info.value.code == 2
        err = capsys.readouterr().err
        assert "--only: 'funbgcex' is not a directory under" in err
        assert "--only names no directory below" in err
        assert not (sample / "bigscape").exists()


# T147: antiSMASH's combined GenBank of a multi-record input is named after the input file, not a record.

REAL_REGION_FILE = REPO / "tests" / "fixtures" / "antismash" / "NC_007199.1.region001.gbk"


def _antismash_text(records: list[tuple[str, int]], extract: tuple[int, int] | None = None) -> str:
    """GenBank text shaped like antiSMASH 8.0.4 output: ``records`` are ``(record id, region features)``.

    Without ``extract`` it is the combined file (``Version`` and ``Run date`` in the ``antiSMASH-Data``
    block, measured on the real output of Af293); with ``extract=(start, end)`` it is one region's file
    (the block also holds ``NOTE``, ``Orig. start`` and ``Orig. end``, as in the real fixture).
    """
    lines: list[str] = []
    for record_id, regions in records:
        lines += [
            f"LOCUS       {record_id.split('.')[0]:<16} {10:>11} bp    DNA     linear   CON 11-DEC-2025",
            f"VERSION     {record_id}",
            "COMMENT     ##Genome-Annotation-Data-START##",
            "            Annotation Provider :: INSDC submitter",
            "            ##Genome-Annotation-Data-END##",
            "            ##antiSMASH-Data-START##",
            "            Version             :: 8.0.4",
            "            Run date            :: 2026-09-30 16:15:33",
        ]
        if extract:
            lines += [
                "            NOTE :: This is a single region extracted from a larger record!",
                f"            Orig. start         :: {extract[0]}",
                f"            Orig. end           :: {extract[1]}",
            ]
        lines += ["            ##antiSMASH-Data-END##", "FEATURES             Location/Qualifiers"]
        for number in range(1, regions + 1):
            lines += [f"     region          {number * 100}..{number * 100 + 50}", f'                     /region_number="{number}"']
        lines += ["ORIGIN", "        1 acgtacgtac", "//"]
    return "\n".join(lines) + "\n"


def _write_files(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)


def _multi_record_antismash_tree(root: Path, combined: list[tuple[str, int]], combined_name: str = "GCF_1.gbk") -> list[str]:
    """What antiSMASH writes for a multi-record input ``GCF_1.gbff``: the combined file, named after
    the input file, beside one ``<record id>.region<NNN>.gbk`` per region, with the other tools' files.
    Returns the names of the files that must be read."""
    extracts = {
        f"antismash/{record}.region{n:03d}.gbk": _antismash_text([(record, 1)], extract=(n * 100, n * 100 + 50))
        for record, count in combined
        for n in range(1, count + 1)  # distinct bytes: an identical copy would be read once (T133)
    }
    _write_files(root, {f"antismash/{combined_name}": _antismash_text(combined), **extracts})
    regions = list(extracts)
    others = ["funbgcex/all_clusters/Org_BGCs/BGC1_NC_1_G1_G2.gbk", "icsbgc/sample_ics_cluster_001.gbk"]
    _touch_all(root, others)
    return sorted([*regions, *others])


class TestAntismashCombinedGenbank:
    """``antismash/<input file>.gbk`` holds every record and region of the input; BiG-SCAPE cannot use
    it, and antiSMASH names it after the input file, so it is recognised by what it is (T147)."""

    def test_the_combined_file_named_after_the_input_is_left_out_and_every_region_file_is_read(self, tmp_path: Path):
        expected = _multi_record_antismash_tree(tmp_path, [("NC_1.1", 3), ("NC_2.1", 2), ("NC_3.1", 4)])

        selection = select_bigscape_inputs(tmp_path)

        # no record is called GCF_1, so the T108 rule (``<record>.gbk`` beside ``<record>.region<NNN>.gbk``) cannot see it
        assert not (tmp_path / "antismash" / "GCF_1.region001.gbk").exists()
        assert _relative(selection.whole_record, tmp_path) == ["antismash/GCF_1.gbk"]
        assert _relative(selection.files, tmp_path) == expected
        assert len([name for name in expected if name.startswith("antismash/")]) == 9  # every region, once
        assert selection.summary() == (
            f"BiG-SCAPE input: 11 GenBank file(s) under {tmp_path.resolve()}; "
            "left out: 1 antiSMASH whole-record GenBank file(s)"
        )

    @pytest.mark.parametrize(
        "combined",
        [
            pytest.param([("NC_1.1", 3), ("NC_2.1", 2)], id="several-regions-in-the-first-record"),
            pytest.param([("NC_1.1", 0), ("NC_2.1", 2)], id="no-region-in-the-first-record"),
            pytest.param([("NC_1.1", 1), ("NC_2.1", 2)], id="one-region-in-the-first-record"),
            pytest.param([("NC_1.1", 1)], id="one-record-one-region-not-named-after-its-record"),
        ],
    )
    def test_the_combined_file_is_left_out_whatever_it_holds(self, tmp_path: Path, combined):
        """BiG-SCAPE 2.0.3 reads the first record of a file only: more than one region in it, or none, stops the
        whole run, and one region is read again as a copy of the region file's. A count of ``region`` features
        would miss the last three; what the file is (antiSMASH's, not one region's extract) does not."""
        expected = _multi_record_antismash_tree(tmp_path, combined)

        selection = select_bigscape_inputs(tmp_path)

        assert _relative(selection.whole_record, tmp_path) == ["antismash/GCF_1.gbk"]
        assert _relative(selection.files, tmp_path) == expected

    def test_the_name_of_the_combined_file_does_not_matter(self, tmp_path: Path):
        expected = _multi_record_antismash_tree(tmp_path, [("NC_1.1", 2), ("NC_2.1", 1)], combined_name="my genome (v2).gbk")
        selection = select_bigscape_inputs(tmp_path)
        assert _relative(selection.whole_record, tmp_path) == ["antismash/my genome (v2).gbk"]
        assert _relative(selection.files, tmp_path) == expected

    def test_only_what_antismash_wrote_and_is_not_one_region_is_left_out(self, tmp_path: Path):
        _write_files(
            tmp_path,
            {
                "antismash/NC_1.1.region001.gbk": _antismash_text([("NC_1.1", 1)], extract=(100, 150)),
                # an extract that lost the name antiSMASH gave it is still one region: read
                "antismash/renamed_extract.gbk": _antismash_text([("NC_1.1", 1)], extract=(200, 250)),
                # not written by antiSMASH (no antiSMASH-Data block), several regions: read, BiG-SCAPE decides
                "antismash/other_tool.gbk": "LOCUS       X\nFEATURES             Location/Qualifiers\n     region          1..5\n//\n",
                "antismash/combined.gbk": _antismash_text([("NC_1.1", 2)]),
            },
        )
        selection = select_bigscape_inputs(tmp_path)
        assert _relative(selection.whole_record, tmp_path) == ["antismash/combined.gbk"]
        assert _relative(selection.files, tmp_path) == [
            "antismash/NC_1.1.region001.gbk",
            "antismash/other_tool.gbk",
            "antismash/renamed_extract.gbk",
        ]

    def test_a_directory_without_region_files_is_not_touched(self, tmp_path: Path):
        """The regions of the combined file are only left to the region files when there are some: without
        them (``--no-region-gbks``, or another tool's directory) the file stays and BiG-SCAPE's own message
        is the right one."""
        _write_files(tmp_path, {"antismash/GCF_1.gbk": _antismash_text([("NC_1.1", 2)])})
        selection = select_bigscape_inputs(tmp_path)
        assert _relative(selection.files, tmp_path) == ["antismash/GCF_1.gbk"]
        assert selection.whole_record == []

    def test_region_files_of_another_directory_do_not_count(self, tmp_path: Path):
        _write_files(
            tmp_path,
            {
                "antismash/NC_1.1.region001.gbk": _antismash_text([("NC_1.1", 1)], extract=(1, 50)),
                "elsewhere/GCF_1.gbk": _antismash_text([("NC_1.1", 2)]),
            },
        )
        selection = select_bigscape_inputs(tmp_path)
        assert _relative(selection.files, tmp_path) == ["antismash/NC_1.1.region001.gbk", "elsewhere/GCF_1.gbk"]

    def test_the_header_is_all_that_is_read_and_it_is_the_comment_biopython_and_the_parser_read(self, tmp_path: Path):
        combined = tmp_path / "combined.gbk"
        # a later record and a feature qualifier that mention the key are not the header of the first record
        combined.write_text(_antismash_text([("NC_1.1", 2)]).replace("ORIGIN", '                     /note="Orig. start :: 5"\nORIGIN', 1))
        extract = tmp_path / "extract.gbk"
        extract.write_text(_antismash_text([("NC_1.1", 1)], extract=(1, 50)))

        assert bigscape._is_antismash_annotated_input(combined) is True
        assert bigscape._is_antismash_annotated_input(extract) is False
        assert bigscape._is_antismash_annotated_input(REAL_REGION_FILE) is False  # verbatim antiSMASH 8.0.4 output
        # the same marker through Biopython, which is what ``parsers/antismash.py`` reads for the region span
        for path, expected in ((combined, False), (extract, True), (REAL_REGION_FILE, True)):
            structured = next(SeqIO.parse(path, "genbank")).annotations["structured_comment"]["antiSMASH-Data"]
            assert ("Orig. start" in structured) is expected
        with pytest.raises(FileNotFoundError):  # an unreadable file is an error, not a file skipped in silence
            bigscape._is_antismash_annotated_input(tmp_path / "missing.gbk")

    def test_staging_leaves_the_combined_file_out_and_never_hashes_it(self, tmp_path: Path, monkeypatch):
        sample, out = tmp_path / "sample", tmp_path / "sample" / "bigscape"
        expected = _multi_record_antismash_tree(sample, [("NC_1.1", 3), ("NC_2.1", 2)])
        hashed: list[Path] = []
        real_hash = bigscape._sha256_file
        monkeypatch.setattr(bigscape, "_sha256_file", lambda path: hashed.append(Path(path)) or real_hash(path))
        messages: list[str] = []
        reporter = MagicMock()
        reporter.progress.side_effect = lambda message, **_: messages.append(message)

        staged = stage_sample_inputs(sample, out, reporter=reporter, only=["antismash", "funbgcex", "icsbgc"])

        assert _relative(list(staged.rglob("*.gbk")), staged) == expected
        assert not any(path.name == "GCF_1.gbk" for path in hashed)  # the 56 MB file of a real genome is not read
        assert messages == [
            f"BiG-SCAPE input: 7 GenBank file(s) under {sample.resolve()}; left out: 1 antiSMASH whole-record GenBank file(s)"
        ]


class TestDedicatedEnvironment:
    """BiG-SCAPE lives only in funsuite-bigscape, reached through FUNSUITE_BIGSCAPE_ENV."""

    @staticmethod
    def _env(root: Path, script: str) -> Path:
        bin_dir = root / "bin"
        bin_dir.mkdir(parents=True)
        python = bin_dir / "python"
        python.write_text(f"#!/bin/sh\n{script}\n")
        python.chmod(0o755)
        return python

    def test_the_env_interpreter_runs_big_scape(self, tmp_path: Path, monkeypatch):
        in_dir = tmp_path / "predicted_bgcs"
        in_dir.mkdir()
        (in_dir / "fbgm_scaffold_1_bgc_01.gbk").write_text("LOCUS one\n//\n")
        pfam = tmp_path / "Pfam-A.hmm"
        pfam.write_text("HMMER3/f")
        python = self._env(tmp_path / "funsuite-bigscape", "echo 2.0.3")
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_ENV", str(python.parent.parent))
        monkeypatch.setenv("FUNSUITE_PFAM_PATH", str(pfam))
        monkeypatch.setattr(bigscape, "find_bigscape_reference_dir", lambda *a, **k: None)
        fake = _FakeBigscape()
        monkeypatch.setattr(bigscape, "run_process", _VersionThenFake(fake))

        run = run_bigscape(in_dir, tmp_path / "bigscape", pfam_path=pfam, cutoff=0.30, cores=2)

        # The version probe and the run both use funsuite-bigscape's interpreter, not this one.
        assert fake.calls[0][:3] == bigscape.bigscape_launcher_command(python)
        assert fake.calls[0][3] == "cluster"
        assert run.version == "2.0.3"

    def test_the_variable_is_strict_and_names_the_env(self, tmp_path: Path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_ENV", str(tmp_path / "missing-env"))
        problem = bigscape.bigscape_runtime_problem()
        assert problem is not None and "FUNSUITE_BIGSCAPE_ENV" in problem and "no python" in problem

        python = self._env(tmp_path / "old-env", "echo 1.1.9")
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_ENV", str(python.parent.parent))
        assert "BiG-SCAPE 1.1.9" in (bigscape.bigscape_runtime_problem() or "")

        python.write_text("#!/bin/sh\necho 2.0.3\n")
        assert bigscape.bigscape_runtime_problem() is None
        assert bigscape.bigscape_python() == python

    @staticmethod
    def _versions_env(root: Path, **versions: str) -> Path:
        """An env whose interpreter answers the version probe (``python -c <probe> <distribution>``)
        with the version of that distribution: ``big-scape`` and ``sqlalchemy`` by name."""
        cases = "\n".join(f'  {name.replace("_", "-")}) echo {version};;' for name, version in versions.items())
        return TestDedicatedEnvironment._env(root, f'case "$3" in\n{cases}\n  *) ;;\nesac')

    @pytest.mark.parametrize("sqlalchemy", ["2.0.2", "2.0.3", "2.0.54"])
    def test_a_supported_sqlalchemy_is_accepted(self, tmp_path: Path, monkeypatch, sqlalchemy: str):
        """T118: the env `funsuite setup` builds (sqlalchemy=2.0.2) and any 2.0.x after it."""
        python = self._versions_env(tmp_path / "env", big_scape="2.0.3", sqlalchemy=sqlalchemy)
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_ENV", str(python.parent.parent))
        assert bigscape.bigscape_runtime_problem() is None

    @pytest.mark.parametrize("sqlalchemy", ["2.1.0", "2.1.2", "2.1.0b1", "2.1.0rc2", "3.0.0"])
    def test_sqlalchemy_2_1_is_refused_before_any_job_naming_the_fix(self, tmp_path: Path, monkeypatch, sqlalchemy: str):
        """T118: a `funsuite-bigscape` built before the T94 pin resolved SQLAlchemy 2.1, where every
        run fails at start (`DB.init_run` executes a compiled statement, which 2.1 no longer runs)."""
        python = self._versions_env(tmp_path / "env", big_scape="2.0.3", sqlalchemy=sqlalchemy)
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_ENV", str(python.parent.parent))
        problem = bigscape.bigscape_runtime_problem()
        assert problem is not None
        for expected in (
            f"SQLAlchemy {sqlalchemy}",  # the version found
            str(python),
            ">=2.0.2,<2.1",  # the range, and why
            "Connection._execute_compiled",
            "sqlalchemy=2.0.2",  # the pin
            "workflow/envs/bigscape.yaml",
            "funsuite setup --tools bigscape",
        ):
            assert expected in problem
        with pytest.raises(RuntimeError, match="funsuite setup --tools bigscape"):
            verify_bigscape_dependencies()  # `bootstrap_bigscape` and `funsuite bigscape` read the same answer

    @pytest.mark.parametrize("sqlalchemy", [None, "2.0.1", "1.4.54"])
    def test_a_missing_or_older_sqlalchemy_is_refused(self, tmp_path: Path, monkeypatch, sqlalchemy: str | None):
        versions = {"big_scape": "2.0.3", **({"sqlalchemy": sqlalchemy} if sqlalchemy else {})}
        python = self._versions_env(tmp_path / "env", **versions)
        monkeypatch.setenv("FUNSUITE_BIGSCAPE_ENV", str(python.parent.parent))
        problem = bigscape.bigscape_runtime_problem() or ""
        assert ("is not installed for" if sqlalchemy is None else f"SQLAlchemy {sqlalchemy} is installed") in problem
        assert "sqlalchemy >=2.0.2,<2.1" in problem and "funsuite setup --tools bigscape" in problem

    def test_the_setup_health_check_refuses_an_env_with_sqlalchemy_2_1(self, tmp_path: Path, monkeypatch):
        """`funsuite setup --check-only` and the CLI/Snakemake pre-flights go through this check."""
        from funsuite_bgc_np.setup_tools import check_tool_health

        for variable in ("FUNSUITE_PFAM_PATH", "PFAM_PATH", "FUNSUITE_BIGSCAPE_REFERENCE_DIR", "FUNSUITE_BIGSCAPE_MIBIG"):
            monkeypatch.delenv(variable, raising=False)
        bad = self._versions_env(tmp_path / "built-before-the-pin", big_scape="2.0.3", sqlalchemy="2.1.0")
        good = self._versions_env(tmp_path / "funsuite-bigscape", big_scape="2.0.3", sqlalchemy="2.0.2")

        monkeypatch.setenv("FUNSUITE_BIGSCAPE_ENV", str(bad.parent.parent))
        health = check_tool_health("bigscape")
        assert health["ready"] is False and health["packages"]["big_scape"] is False
        assert any("SQLAlchemy 2.1.0" in error and "funsuite setup --tools bigscape" in error for error in health["errors"])

        monkeypatch.setenv("FUNSUITE_BIGSCAPE_ENV", str(good.parent.parent))
        health = check_tool_health("bigscape")
        assert health["packages"]["big_scape"] is True
        assert not any("SQLAlchemy" in error for error in health["errors"])

    def test_the_constants_match_the_env_spec_pin(self):
        """The refusal and `workflow/envs/bigscape.yaml` name one SQLAlchemy: the pin is inside the range."""
        deps = yaml.safe_load((REPO / "workflow" / "envs" / "bigscape.yaml").read_text())["dependencies"]
        assert f"sqlalchemy={bigscape.SQLALCHEMY_PIN}" in deps
        pin = bigscape._release_tuple(bigscape.SQLALCHEMY_PIN)
        assert bigscape.SQLALCHEMY_MIN_VERSION <= pin < bigscape.SQLALCHEMY_BELOW_VERSION
        assert bigscape.sqlalchemy_problem(Path("python"), bigscape.SQLALCHEMY_PIN) is None

    def test_without_the_variable_or_the_package_setup_is_named(self, monkeypatch):
        real_find_spec = importlib.util.find_spec
        monkeypatch.setattr(
            bigscape.importlib.util, "find_spec", lambda name, *a: None if name == "big_scape" else real_find_spec(name, *a)
        )
        problem = bigscape.bigscape_runtime_problem()
        assert problem is not None
        assert "funsuite-bigscape" in problem and "funsuite setup" in problem


class _VersionThenFake:
    """``run_process`` for a fake env: runs the fake BiG-SCAPE; anything else runs for real."""

    def __init__(self, fake: _FakeBigscape):
        self.fake = fake

    def __call__(self, cmd, *args, **kwargs):
        if cmd[1] == "-c" and "big_scape" in cmd[2]:
            assert kwargs["env"]["PATH"].split(":")[0] == str(Path(cmd[0]).parent)
            return self.fake(cmd, *args, **kwargs)
        kwargs.pop("limit")
        return _real_subprocess_run(cmd, *args, **kwargs)


class TestPreflight:
    def test_requires_the_big_scape_package_in_this_interpreter(self, monkeypatch):
        real_find_spec = importlib.util.find_spec
        monkeypatch.setattr(
            bigscape.importlib.util, "find_spec", lambda name, *a: None if name == "big_scape" else real_find_spec(name, *a)
        )
        with pytest.raises(RuntimeError, match="workflow/envs/bigscape.yaml"):
            verify_bigscape_dependencies()

    def test_refuses_a_bigscape_that_is_not_version_2(self, monkeypatch):
        monkeypatch.setattr(bigscape.importlib.util, "find_spec", lambda name, *a: object())
        monkeypatch.setattr(bigscape, "bigscape_version", lambda: "1.1.9")
        with pytest.raises(RuntimeError, match="BiG-SCAPE 1.1.9"):
            verify_bigscape_dependencies()

    def test_env_spec_pins_python_311_bigscape_203_and_sqlalchemy_202(self):
        deps = yaml.safe_load((REPO / "workflow" / "envs" / "bigscape.yaml").read_text())["dependencies"]
        assert "python>=3.11" in deps  # big-scape 2.0.3 declares Requires-Python >=3.11
        assert "bigscape=2.0.3" in deps
        # BiG-SCAPE 2.0.3's own environment.yml pins sqlalchemy=2.0.2; bioconda relaxes it to
        # >=2.0.2 and SQLAlchemy 2.1 rejects the compiled insert `DB.init_run` executes (T94).
        sqlalchemy = [dep for dep in deps if isinstance(dep, str) and dep.startswith("sqlalchemy")]
        assert sqlalchemy == ["sqlalchemy=2.0.2"]

    def test_env_spec_pins_the_numeric_stack_the_seeded_families_depend_on(self):
        """T135: the partition a numpy seed selects is a property of scikit-learn's Affinity
        Propagation and numpy's generator, and the domain hits of pyhmmer, so all four are pinned
        exactly (bioconda's recipe leaves numpy, scikit-learn and scipy free and asks pyhmmer
        >=0.12.0; the values are the ones every T111/T135 measurement ran with)."""
        deps = yaml.safe_load((REPO / "workflow" / "envs" / "bigscape.yaml").read_text())["dependencies"]
        pins = {
            dep.split("=")[0]: dep
            for dep in deps
            if isinstance(dep, str) and dep.split("=")[0] in {"numpy", "scikit-learn", "scipy", "pyhmmer"}
        }
        assert pins == {
            "numpy": "numpy=2.4.6",
            "scikit-learn": "scikit-learn=1.9.1",
            "scipy": "scipy=1.17.1",
            "pyhmmer": "pyhmmer=0.12.3",
        }


class TestSeedingLauncher:
    """The ``python -c`` launcher runs upstream's ``__main__`` unchanged after seeding numpy (T135).

    A fake ``big_scape`` package stands in for upstream: its ``__main__`` records what it saw
    (``sys.argv``, ``__name__``, the first draw of numpy's global generator) and exits with a code.
    """

    @staticmethod
    def _fake_upstream(root: Path) -> Path:
        package = root / "fake_site" / "big_scape"
        package.mkdir(parents=True, exist_ok=True)
        (package / "__init__.py").write_text("")
        (package / "__main__.py").write_text(
            "import json, os, sys\n"
            "import numpy\n"
            "report = {'argv': sys.argv, 'name': __name__, 'draw': float(numpy.random.random_sample())}\n"
            "with open(os.environ['FAKE_BIGSCAPE_REPORT'], 'w', encoding='utf-8') as fh:\n"
            "    json.dump(report, fh)\n"
            "if os.environ.get('FAKE_BIGSCAPE_RAISE'):\n"
            "    raise RuntimeError('upstream failed')\n"
            "sys.exit(int(os.environ.get('FAKE_BIGSCAPE_EXIT', '0')))\n"
        )
        return package.parent

    def _run(self, tmp_path: Path, argv: list[str], *, module: bool = False, **extra_env: str):
        site = self._fake_upstream(tmp_path)
        report = tmp_path / "report.json"
        report.unlink(missing_ok=True)
        env = {**os.environ, "PYTHONPATH": str(site), "FAKE_BIGSCAPE_REPORT": str(report), **extra_env}
        env.pop("PYTHONHASHSEED", None)
        head = [sys.executable, "-m", "big_scape"] if module else bigscape.bigscape_launcher_command(sys.executable)
        proc = _real_subprocess_run([*head, *argv], env=env, cwd=tmp_path, capture_output=True, text=True, check=False)
        return proc, (json.loads(report.read_text()) if report.is_file() else None)

    def test_numpy_is_seeded_before_upstream_runs_and_the_arguments_arrive_unchanged(self, tmp_path: Path):
        import numpy

        argv = [
            *("cluster", "-i", "/data/in put", "-o", "out", "-p", "Pfam-A.hmm", "--label", "funsuite"),
            *("--include-gbk", "*", "--gcf-cutoffs", "0.3", "--quiet", "--cores", "2"),
            *("--reference-dir", "é ü", ""),
        ]
        proc, report = self._run(tmp_path, argv)

        assert proc.returncode == 0, proc.stderr
        assert report["argv"][1:] == argv  # every argument, in order, quoting intact
        assert report["argv"][0].endswith(os.path.join("big_scape", "__main__.py"))  # as `python -m big_scape`
        assert report["name"] == "__main__"  # upstream's `if __name__ == "__main__"` guard would run
        # The first draw upstream's code makes is the first draw after numpy.random.seed(BIGSCAPE_NUMPY_SEED).
        assert report["draw"] == float(numpy.random.RandomState(bigscape.BIGSCAPE_NUMPY_SEED).random_sample())

        # Control: run the same fake as `python -m big_scape` (no launcher) and its first draw is
        # entropy, so the equality above is the launcher's doing and not a property of the fake.
        control, control_report = self._run(tmp_path, argv, module=True)
        assert control.returncode == 0, control.stderr
        assert control_report["argv"][1:] == argv
        assert control_report["draw"] != report["draw"]

    def test_the_seed_in_the_program_is_the_constant(self, tmp_path: Path, monkeypatch):
        import numpy

        monkeypatch.setattr(bigscape, "BIGSCAPE_NUMPY_SEED", 12345)
        proc, report = self._run(tmp_path, ["cluster"])
        assert proc.returncode == 0, proc.stderr
        assert report["draw"] == float(numpy.random.RandomState(12345).random_sample())

    @pytest.mark.parametrize("code", [0, 1, 2, 3, 130])
    def test_the_exit_code_of_upstream_is_the_exit_code_of_the_launcher(self, tmp_path: Path, code: int):
        proc, report = self._run(tmp_path, ["cluster"], FAKE_BIGSCAPE_EXIT=str(code))
        assert report is not None  # upstream ran
        assert proc.returncode == code

    def test_an_upstream_exception_fails_the_launcher_with_its_traceback(self, tmp_path: Path):
        proc, report = self._run(tmp_path, ["cluster"], FAKE_BIGSCAPE_RAISE="1")
        assert report is not None
        assert proc.returncode == 1
        assert "RuntimeError: upstream failed" in proc.stderr


def _real_bigscape_available() -> bool:
    if importlib.util.find_spec("big_scape") is None:
        return False
    try:
        find_pfam_database()
    except FileNotFoundError:
        return False
    return True


@pytest.mark.integration
@pytest.mark.skipif(not _real_bigscape_available(), reason="needs big_scape 2 and Pfam-A.hmm (funsuite setup)")
def test_real_bigscape_run_parse_and_reuse(tmp_path: Path):
    """Real BiG-SCAPE ``cluster`` through the seeding launcher: two tools calling the same antiSMASH region form one GCF."""
    region = REPO / "tests" / "fixtures" / "bgc_mac" / "KV441386.1.region001.gbk"
    raws = [
        _raw(tool, "region001", scaffold="KV441386.1", start=1, end=len(SeqIO.read(region, "genbank")), gbk_path=region)
        for tool in ("tool_a", "tool_b")
    ]
    staged = stage_predicted_bgcs(raws, None, tmp_path / "predicted_bgcs").files
    assert len(staged) == 2

    run = run_bigscape(tmp_path / "predicted_bgcs", tmp_path / "bigscape", cores=2, label="funsuite_candidates")
    assert run.version.startswith("2.") and not run.reused and bigscape_run_completed(run.output_dir, run.run_label)

    gcf_map, edges = parse_bigscape_results(run.output_dir, cutoff=run.cutoff, run_label=run.run_label)
    assert annotate_raw_bgcs_with_bigscape(raws, gcf_map) == 2
    assert raws[0].metadata["gcf_id"] == raws[1].metadata["gcf_id"]
    assert [e["distance"] for e in edges] == [0.0]

    assert run_bigscape(tmp_path / "predicted_bgcs", tmp_path / "bigscape", cores=2, label="funsuite_candidates").reused


def _sample_with_one_antismash_region(tmp_path: Path) -> tuple[Path, Path]:
    sample_dir = tmp_path / "SAMPLE_BS"
    (sample_dir / "antismash").mkdir(parents=True)
    seq = Seq((CODING + "TAG") * 20)
    genome = SeqRecord(seq, id="scaffold_1", name="scaffold_1", annotations={"molecule_type": "DNA"})
    genome.features.append(SeqFeature(FeatureLocation(0, 45, strand=1), type="CDS", qualifiers={"locus_tag": ["GENE_E1"], "translation": ["MKVLVLGSGGIGSR"]}))
    SeqIO.write(genome, str(sample_dir / "genome.gbk"), "genbank")
    region = SeqRecord(seq[:100], id="as_bgc1", name="as_bgc1", annotations={"molecule_type": "DNA"})
    region.features.append(SeqFeature(FeatureLocation(0, 100), type="region", qualifiers={"product": ["NRPS"]}))
    region.features.append(SeqFeature(FeatureLocation(0, 45, strand=1), type="CDS", qualifiers={"locus_tag": ["GENE_E1"]}))
    # TAG ATG AAG GTC CTC: the frame opens on a stop, so no protein can be derived for BiG-SCAPE
    region.features.append(SeqFeature(FeatureLocation(45, 60, strand=1), type="CDS", qualifiers={"locus_tag": ["GENE_E2"]}))
    SeqIO.write(region, str(sample_dir / "antismash" / "sample.region001.gbk"), "genbank")
    return sample_dir, sample_dir / "genome.gbk"


class TestConsolidationIntegration:
    def test_bigscape_failure_fails_the_consolidation(self, tmp_path: Path, monkeypatch):
        from funsuite_bgc_np.consolidation import consolidate_sample

        sample_dir, genome = _sample_with_one_antismash_region(tmp_path)

        def failing_run(**kwargs):
            raise RuntimeError("BiG-SCAPE execution failed (exit 1): InvalidGBKError")

        monkeypatch.setattr("funsuite_bgc_np.consolidation.etl.run_bigscape", failing_run)
        with pytest.raises(RuntimeError, match="InvalidGBKError"):
            consolidate_sample(sample_dir=sample_dir, assembly_path=genome, run_mibig_blast=False)
        assert not (sample_dir / "consolidated" / "fungi_bgc_consolidated.json").exists()

    def test_run_is_recorded_and_edges_are_linked_to_consolidated_bgcs(self, tmp_path: Path, monkeypatch):
        from funsuite_bgc_np.bigscape import BigscapeRun
        from funsuite_bgc_np.consolidation import consolidate_sample

        sample_dir, genome = _sample_with_one_antismash_region(tmp_path)
        seen: dict[str, object] = {}

        def fake_run(input_dir, output_dir, **kwargs):
            seen["stems"] = sorted(p.stem for p in Path(input_dir).glob("*.gbk"))
            seen["dirs"] = (Path(input_dir), Path(output_dir))
            seen["kwargs"] = kwargs
            return BigscapeRun(
                output_dir=Path(output_dir),
                run_label="funsuite_candidates_2026-09-24_12-00-00",
                label=kwargs["label"],
                cutoff=kwargs["cutoff"],
                classify=kwargs["classify"],
                mix=False,
                version="2.0.3",
                reused=False,
                mibig_version=kwargs["mibig_version"],
            )

        def fake_parse(bs_dir, cutoff, run_label, mix):
            (stem,) = seen["stems"]
            edge = {"source": stem, "target": "fbgm_scaffold_9_bgc_1", "distance": 0.2, "jaccard": 0.9, "adjacency": 0.5, "dss": 0.8, "bin": "NRPS"}
            # T451: the candidate's family holds two MIBiG entries, one of them with a pair BiG-SCAPE wrote
            ref_edge = {"source": stem, "target": "BGC0000042", "distance": 0.12, "jaccard": 0.8, "adjacency": 0.7, "dss": 0.9, "bin": "NRPS"}
            return {stem: "FAM_00001", "BGC0000042": "FAM_00001", "BGC0000007": "FAM_00001"}, [edge, ref_edge]

        monkeypatch.setattr("funsuite_bgc_np.consolidation.etl.run_bigscape", fake_run)
        monkeypatch.setattr("funsuite_bgc_np.consolidation.etl.parse_bigscape_results", fake_parse)
        reporter = MagicMock()
        report = consolidate_sample(sample_dir=sample_dir, assembly_path=genome, run_mibig_blast=False, reporter=reporter)

        (stem,) = seen["stems"]
        # T105: staged and run under the consolidation's own output, not beside the rules' outputs
        out = sample_dir.resolve() / "consolidated"
        assert seen["dirs"] == (out / "predicted_bgcs", out / "bigscape")
        assert not (sample_dir / "predicted_bgcs").exists() and not (sample_dir / "bigscape").exists()
        staged = {f.qualifiers["locus_tag"][0]: f for f in SeqIO.read(str(out / "predicted_bgcs" / f"{stem}.gbk"), "genbank").features if f.type == "CDS"}
        assert list(staged) == ["GENE_E1"] and staged["GENE_E1"].qualifiers["translation"] == ["MKVLVLGSGGIGSR"]
        warnings = [c.args[0] for c in reporter.warning.call_args_list]
        assert f"{stem}: 1 CDS left out of the BiG-SCAPE input: GENE_E2: no derivable translation (internal stop codon)" in warnings
        assert seen["kwargs"]["label"] == "funsuite_candidates"
        assert seen["kwargs"]["classify"] == "category" and seen["kwargs"]["cutoff"] == 0.30
        assert seen["kwargs"]["mibig_version"] == "4.0"  # T451: every consolidation run compares with the MIBiG set
        (bgc,) = report.bgcs
        # T451 (decision 56): one genome reports no gcf_id; the entries of its family are its reference_family
        assert bgc.gcf_id is None and "gcf_id" not in bgc.metadata
        assert all("gcf_id" not in e.metadata and "reference_family" not in e.metadata for e in bgc.tool_predictions)  # held once, on the BGC
        assert bgc.reference_family is not None
        assert bgc.reference_family.method == "upstream:big-scape@2.0.3"
        assert (bgc.reference_family.mibig_version, bgc.reference_family.cutoff) == ("4.0", 0.30)
        assert bgc.reference_family.family_ids == ["FAM_00001"]
        assert [(m.accession, m.distance, m.via_records) for m in bgc.reference_family.references] == [
            ("BGC0000042", 0.12, [stem]),
            ("BGC0000007", None, [stem]),
        ]
        meta = report.metadata["bigscape"]
        assert meta["status"] == "completed" and meta["method"] == "upstream:big-scape@2.0.3"
        assert meta["output_dir"] == str(out / "bigscape")
        assert (meta["run_label"], meta["records_staged"], meta["cds_skipped"], meta["records_in_gcfs"], meta["gcf_count"]) == (
            "funsuite_candidates_2026-09-24_12-00-00",
            1,
            1,
            1,
            1,
        )
        assert (meta["genomes"], meta["gcf_reported"], meta["mibig_version"]) == (1, False, "4.0")
        assert "one genome" in meta["gcf_reason"] and "reference_family" in meta["gcf_reason"]
        assert (meta["bgcs_with_reference_family"], meta["reference_entries"]) == (1, 2)
        (edge,) = meta["edges"]  # the pair with the MIBiG entry is not a candidate pair
        assert edge["source_bgc"] == bgc.consolidated_id
        assert edge["target_bgc"] is None  # no consolidated BGC holds that record
        saved = (sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text()
        assert '"source_bgc"' in saved and "upstream:big-scape@2.0.3" in saved and '"reference_family"' in saved

    def test_cli_consolidate_forwards_the_bigscape_and_mibig_settings(self, tmp_path: Path, monkeypatch):
        """T62: `funsuite consolidate --bigscape-cutoff/--bigscape-classify/--mibig-evalue` reach
        the BiG-SCAPE run and the MIBiG search inside consolidation (they were fixed at 0.30,
        category and 1e-5), and the report records the cutoff that was run."""
        from funsuite_bgc_np.bigscape import BigscapeRun
        from funsuite_bgc_np.cli import main

        sample_dir, genome = _sample_with_one_antismash_region(tmp_path)
        seen: dict[str, object] = {}

        def fake_run(input_dir, output_dir, **kwargs):
            seen["bigscape"] = kwargs
            return BigscapeRun(
                output_dir=Path(output_dir),
                run_label="funsuite_candidates_2026-09-28_12-00-00",
                label=kwargs["label"],
                cutoff=kwargs["cutoff"],
                classify=kwargs["classify"],
                mix=False,
                version="2.0.3",
                reused=False,
            )

        def fake_mibig(**kwargs):
            seen["mibig_evalue"] = kwargs["evalue"]
            return 0

        monkeypatch.setattr("funsuite_bgc_np.consolidation.etl.run_bigscape", fake_run)
        monkeypatch.setattr("funsuite_bgc_np.consolidation.etl.parse_bigscape_results", lambda *a, **k: ({}, []))
        monkeypatch.setattr("funsuite_bgc_np.consolidation.etl.annotate_raw_bgcs_with_mibig", fake_mibig)
        verified: list[str] = []  # the pre-flight (T118) is not under test here: no DIAMOND or BiG-SCAPE env in CI
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda tool, **k: verified.append(tool))
        argv = ["consolidate", str(sample_dir), "--assembly", str(genome)]
        main([*argv, "--log-dir", str(tmp_path / "logs1"), "--bigscape-cutoff", "0.7", "--bigscape-classify", "class", "--mibig-evalue", "1e-10"])

        assert seen["bigscape"]["cutoff"] == 0.7 and seen["bigscape"]["classify"] == "class"
        assert seen["mibig_evalue"] == 1e-10
        saved = yaml.safe_load((sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text())
        assert saved["metadata"]["bigscape"]["cutoff"] == 0.7
        assert saved["metadata"]["bigscape"]["classify"] == "class"

        main([*argv, "--log-dir", str(tmp_path / "logs2")])  # no flag: the TOOL_DEFAULTS values, as before T62
        assert (seen["bigscape"]["cutoff"], seen["bigscape"]["classify"], seen["mibig_evalue"]) == (0.3, "category", 1e-5)
        assert verified == ["mibig_blast", "bigscape"] * 2  # both searches it ran were verified first, each time

    def test_no_candidate_records_a_skip(self, tmp_path: Path, monkeypatch):
        from funsuite_bgc_np.consolidation import consolidate_sample

        sample_dir = tmp_path / "EMPTY"
        sample_dir.mkdir()
        genome = SeqRecord(Seq(CODING), id="scaffold_1", annotations={"molecule_type": "DNA"})
        SeqIO.write(genome, str(sample_dir / "genome.gbk"), "genbank")
        monkeypatch.setattr("funsuite_bgc_np.consolidation.etl.run_bigscape", lambda **kw: pytest.fail("must not run"))
        report = consolidate_sample(sample_dir=sample_dir, assembly_path=sample_dir / "genome.gbk", run_mibig_blast=False)
        assert report.metadata["bigscape"] == {"status": "skipped", "reason": "no candidate BGCs to cluster"}


# ---------------------------------------------------------------------------
# MIBiG references and reference families (T451, audit C12, decision 56 / Q9.3)
# ---------------------------------------------------------------------------


def _mibig_archive(tmp_path: Path, names: tuple[str, ...] = ("BGC0000001.gbk", "BGC0000002.gbk", "BGC0000003.gbk")) -> Path:
    """A small stand-in for the antiSMASH-processed MIBiG archive: the real top directory, a few records, and the entries a
    careless extractor would follow (a path outside the directory, a link, a file that is not a MIBiG record)."""
    import io
    import tarfile

    src = tmp_path / "archive" / bigscape.MIBIG_ARCHIVE_NAME
    src.parent.mkdir()
    with tarfile.open(src, "w:bz2") as tar:
        top = tarfile.TarInfo(bigscape.MIBIG_ARCHIVE_TOP)
        top.type = tarfile.DIRTYPE
        tar.addfile(top)
        for name in names:
            data = f"LOCUS {name}\n//\n".encode()
            info = tarfile.TarInfo(f"{bigscape.MIBIG_ARCHIVE_TOP}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for hostile in ("../escape.gbk", f"{bigscape.MIBIG_ARCHIVE_TOP}/../escape.gbk", "/abs/BGC0009999.gbk", f"{bigscape.MIBIG_ARCHIVE_TOP}/notes.txt"):
            data = b"x"
            info = tarfile.TarInfo(hostile)
            info.size = 1
            tar.addfile(info, io.BytesIO(data))
        link = tarfile.TarInfo(f"{bigscape.MIBIG_ARCHIVE_TOP}/BGC0000777.gbk")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        tar.addfile(link)
    return src


@pytest.fixture
def small_mibig(tmp_path: Path, monkeypatch):
    """The pins of a three-record archive, an asset root of the test's own and a fake BiG-SCAPE package directory."""
    archive = _mibig_archive(tmp_path)
    monkeypatch.setattr(bigscape, "MIBIG_ARCHIVE_SIZE", archive.stat().st_size)
    monkeypatch.setattr(bigscape, "MIBIG_ARCHIVE_SHA256", bigscape._sha256_stream(archive))
    monkeypatch.setattr(bigscape, "MIBIG_RECORDS", 3)
    root = tmp_path / "assets"
    monkeypatch.setenv("FUNSUITE_BIGSCAPE_DIR", str(root))
    package = tmp_path / "env" / "big_scape"
    package.mkdir(parents=True)
    monkeypatch.setattr(bigscape, "mibig_env_link", lambda: package / "MIBiG" / bigscape.MIBIG_SET_DIR)

    def fetch(url: str, target: Path) -> tuple[int, str]:
        assert url == bigscape.MIBIG_ARCHIVE_URL
        shutil.copy(archive, target)
        return target.stat().st_size, bigscape._sha256_stream(target)

    return type("Small", (), {"archive": archive, "root": root, "package": package, "fetch": staticmethod(fetch)})


@pytest.mark.real_mibig_check
class TestMibigReferenceSet:
    def test_the_pin_is_the_release_bigscape_looks_for(self):
        """BiG-SCAPE 2.0.3 uses ``<big_scape>/MIBiG/mibig_antismash_<version>_gbk`` when it exists and downloads when not."""
        assert bigscape.MIBIG_VERSION == "4.0" and bigscape.MIBIG_SET_DIR == "mibig_antismash_4.0_gbk"
        assert bigscape.MIBIG_ARCHIVE_URL.endswith("/mibig_antismash_4.0_gbk_as8b1.tar.bz2")
        assert bigscape.MIBIG_ARCHIVE_TOP == "mibig_antismash_4.0_gbk_as8b1" and len(bigscape.MIBIG_ARCHIVE_SHA256) == 64
        assert bigscape.MIBIG_ARCHIVE_SIZE == 66068532 and bigscape.MIBIG_RECORDS == 2632

    def test_nothing_installed_is_a_pre_flight_failure_that_names_setup(self, small_mibig):
        problem = bigscape.mibig_references_problem()
        assert problem and "funsuite setup --tools bigscape" in problem and "FUNSUITE_BIGSCAPE_DIR" in problem
        with pytest.raises(RuntimeError, match="MIBiG reference verification failed"):
            verify_bigscape_dependencies_with_only_the_mibig_check()

    def test_install_extracts_only_mibig_records_checks_the_pin_and_links_the_env(self, small_mibig):
        bigscape.install_mibig_references(fetch=small_mibig.fetch)

        installed = small_mibig.root / bigscape.MIBIG_SET_DIR
        assert sorted(p.name for p in installed.iterdir()) == ["BGC0000001.gbk", "BGC0000002.gbk", "BGC0000003.gbk"]
        assert not (small_mibig.root.parent / "escape.gbk").exists() and not (small_mibig.root / "escape.gbk").exists()
        assert sorted(p.name for p in small_mibig.root.iterdir() if p.name.startswith(".")) == []  # staging removed
        manifest = bigscape.read_mibig_manifest()
        assert manifest["mibig_version"] == "4.0" and manifest["source"]["sha256"] == bigscape.MIBIG_ARCHIVE_SHA256
        assert manifest["records"] == 3 and set(manifest["files"]) == {p.name for p in installed.iterdir()}
        link = small_mibig.package / "MIBiG" / bigscape.MIBIG_SET_DIR
        assert link.is_symlink() and os.path.samefile(link, installed)
        assert bigscape.mibig_references_problem(deep=True) is None

    def test_a_second_install_changes_nothing_and_does_not_download(self, small_mibig):
        bigscape.install_mibig_references(fetch=small_mibig.fetch)
        before = (small_mibig.root / bigscape.MIBIG_MANIFEST_FILE).read_bytes()
        bigscape.install_mibig_references(fetch=lambda *a: pytest.fail("downloaded again"))
        assert (small_mibig.root / bigscape.MIBIG_MANIFEST_FILE).read_bytes() == before

    def test_a_download_that_is_not_the_pinned_file_installs_nothing(self, small_mibig):
        def corrupted(url: str, target: Path) -> tuple[int, str]:
            target.write_bytes(b"not the archive")
            return target.stat().st_size, "0" * 64

        with pytest.raises(RuntimeError, match="the download was deleted and nothing was installed"):
            bigscape.install_mibig_references(fetch=corrupted)
        assert not (small_mibig.root / bigscape.MIBIG_SET_DIR).exists()
        assert not (small_mibig.root / bigscape.MIBIG_MANIFEST_FILE).exists()
        assert not any(small_mibig.root.glob(".mibig-incoming-*"))

    def test_a_record_that_is_gone_or_changed_fails_the_pre_flight(self, small_mibig):
        bigscape.install_mibig_references(fetch=small_mibig.fetch)
        record = small_mibig.root / bigscape.MIBIG_SET_DIR / "BGC0000002.gbk"
        record.write_text("LOCUS changed in place\n//\n")  # another size
        assert "BGC0000002.gbk" in bigscape.mibig_references_problem()
        record.write_text(f"LOCUS {record.name}\n//\n")  # the very bytes the archive held
        assert bigscape.mibig_references_problem(deep=True) is None
        record.write_text("LOCUS BGC0000002.gbk\n/#\n")  # same size, other content: only the deep check sees it
        assert bigscape.mibig_references_problem() is None
        assert "BGC0000002.gbk" in bigscape.mibig_references_problem(deep=True)
        record.unlink()
        assert "BGC0000002.gbk" in bigscape.mibig_references_problem()

    def test_a_manifest_of_another_release_or_archive_is_refused(self, small_mibig):
        bigscape.install_mibig_references(fetch=small_mibig.fetch)
        path = small_mibig.root / bigscape.MIBIG_MANIFEST_FILE
        manifest = json.loads(path.read_text())
        path.write_text(json.dumps({**manifest, "mibig_version": "3.1"}))
        assert "not the pinned MIBiG 4.0" in bigscape.mibig_references_problem()
        path.write_text("[]")
        assert "not installed" in bigscape.mibig_references_problem()

    def test_a_missing_or_foreign_link_is_refused_because_bigscape_would_download(self, small_mibig, tmp_path):
        bigscape.install_mibig_references(fetch=small_mibig.fetch)
        link = small_mibig.package / "MIBiG" / bigscape.MIBIG_SET_DIR
        link.unlink()
        assert "downloads a missing MIBiG set at run time" in bigscape.mibig_references_problem()
        other = tmp_path / "other"
        other.mkdir()
        link.symlink_to(other, target_is_directory=True)
        assert "is not the installed set" in bigscape.mibig_references_problem()

    def test_a_real_directory_where_the_link_goes_is_never_replaced(self, small_mibig):
        link = small_mibig.package / "MIBiG" / bigscape.MIBIG_SET_DIR
        link.mkdir(parents=True)
        (link / "BGC0000001.gbk").write_text("a set BiG-SCAPE downloaded itself\n")
        with pytest.raises(RuntimeError, match="real directory"):
            bigscape.install_mibig_references(fetch=small_mibig.fetch)
        assert (link / "BGC0000001.gbk").is_file()


def verify_bigscape_dependencies_with_only_the_mibig_check() -> None:
    """``verify_bigscape_dependencies`` with everything before the MIBiG check standing in as healthy."""
    from unittest.mock import patch

    with (
        patch.object(bigscape, "bigscape_runtime_problem", return_value=None),
        patch.object(bigscape, "find_pfam_database", return_value=Path("Pfam-A.hmm")),
        patch.object(bigscape, "find_bigscape_reference_dir", return_value=None),
    ):
        verify_bigscape_dependencies()


class TestRunWithMibigReferences:
    def test_the_run_passes_bigscapes_own_mibig_version_and_keys_its_cache_on_the_set(self, fake_env, monkeypatch):
        in_dir, out_dir, pfam = fake_env
        fake = _FakeBigscape()
        monkeypatch.setattr(bigscape, "run_process", fake)
        monkeypatch.setattr(bigscape, "_mibig_manifest_sha256", lambda: "aaaa")

        run = run_bigscape(in_dir, out_dir, pfam_path=pfam)
        (cmd,) = fake.calls
        assert run.mibig_version == "4.0" and cmd[cmd.index("--mibig-version") + 1] == "4.0"
        assert "--reference-dir" not in cmd  # the user's own references stay a separate option
        (manifest,) = (out_dir / "funsuite_runs").glob("*.json")
        assert json.loads(manifest.read_text())["mibig_version"] == "4.0"

        assert run_bigscape(in_dir, out_dir, pfam_path=pfam).reused and len(fake.calls) == 1
        monkeypatch.setattr(bigscape, "_mibig_manifest_sha256", lambda: "bbbb")  # another installed set: another run
        assert not run_bigscape(in_dir, out_dir, pfam_path=pfam).reused
        assert not run_bigscape(in_dir, out_dir, pfam_path=pfam, mibig_version=None).reused
        assert "--mibig-version" not in fake.calls[-1]
        assert len(fake.calls) == 3


class TestReferenceFamilies:
    STAGED = ("antiSMASH_8_s1_region001", "FunBGCeX_s1_BGC1", "f-BGM_s1_bgc_2")

    def _edge(self, a, b, distance):
        return {"source": a, "target": b, "distance": distance, "jaccard": 0.5, "adjacency": 0.6, "dss": 0.7, "bin": "NRPS"}

    def test_edges_are_split_by_whether_one_end_is_a_mibig_entry(self):
        own = self._edge(self.STAGED[0], self.STAGED[1], 0.1)
        ref = self._edge("BGC0000042", self.STAGED[0], 0.2)
        user_ref = self._edge(self.STAGED[0], "my_reference_7", 0.2)  # a user's --reference-dir entry: kept as before
        both = self._edge("BGC0000001", "BGC0000002", 0.1)
        assert bigscape.split_reference_edges([own, ref, user_ref, both], self.STAGED) == ([own, user_ref], [ref])

    def test_a_family_member_is_a_mibig_record_of_the_same_family_with_the_pair_distance_where_there_is_one(self):
        gcf_map = {
            self.STAGED[0]: "FAM_1",
            self.STAGED[1]: "FAM_2",
            "BGC0000042": "FAM_1",
            "BGC0000007": "FAM_1",
            "BGC0000099": "FAM_2",
        }
        members = bigscape.reference_family_members(
            gcf_map,
            [self._edge("BGC0000042", self.STAGED[0], 0.12), self._edge("BGC0000042", self.STAGED[0], 0.2)],
            self.STAGED,
        )
        assert set(members) == {self.STAGED[0], self.STAGED[1]}  # f-BGM's record is in no family
        assert [(m["accession"], m["family_id"], m["distance"]) for m in members[self.STAGED[0]]] == [
            ("BGC0000042", "FAM_1", 0.12),  # the smaller of the pair's two rows
            ("BGC0000007", "FAM_1", None),  # in the family through another record: no pair, last
        ]
        assert [(m["accession"], m["distance"], m["dss"]) for m in members[self.STAGED[1]]] == [("BGC0000099", None, None)]

    def test_one_genome_reports_the_reference_family_and_no_gcf_id(self):
        gcf_map = {staged_record_stem("antiSMASH_8", "s1", "region001"): "FAM_1", "BGC0000042": "FAM_1"}
        raw = RawBGC(tool_name="antiSMASH_8", scaffold="s1", original_id="region001", start=1, end=10, raw_class="NRPS")
        members = bigscape.reference_family_members(gcf_map, [], [staged_record_stem("antiSMASH_8", "s1", "region001")])
        run = {"method": "upstream:big-scape@2.0.3", "mibig_version": "4.0", "cutoff": 0.3}

        assert annotate_raw_bgcs_with_bigscape([raw], gcf_map, report_gcf=False, reference_members=members, reference_run=run) == 1
        assert "gcf_id" not in raw.metadata and "bigscape_family" not in raw.metadata
        assert raw.metadata["reference_family"][0]["accession"] == "BGC0000042"
        assert raw.metadata["reference_family"][0]["via_record"] == staged_record_stem("antiSMASH_8", "s1", "region001")

        cohort = RawBGC(tool_name="antiSMASH_8", scaffold="s1", original_id="region001", start=1, end=10, raw_class="NRPS")
        annotate_raw_bgcs_with_bigscape([cohort], gcf_map)  # report_gcf defaults to True: what a cohort run does
        assert cohort.metadata["gcf_id"] == "FAM_1"

    def test_the_merger_lists_an_entry_once_with_the_smallest_pair_and_every_record_that_reached_it(self):
        from funsuite_bgc_np.consolidation.merger import merge_reference_family

        run = {"method": "upstream:big-scape@2.0.3", "mibig_version": "4.0", "cutoff": 0.3}

        def raw(tool, accession_rows):
            bgc = RawBGC(tool_name=tool, scaffold="s1", original_id="1", start=1, end=10, raw_class="NRPS")
            bgc.metadata["reference_family"] = [
                {"accession": a, "family_id": f, "distance": d, "jaccard": None, "adjacency": None, "dss": None, "via_record": f"{tool}_s1_1", "via_tool": tool}
                for a, f, d in accession_rows
            ]
            bgc.metadata["reference_family_run"] = run
            return bgc

        assert merge_reference_family([RawBGC(tool_name="x", scaffold="s", original_id="1", start=1, end=2, raw_class="NRPS")]) is None
        family = merge_reference_family(
            [raw("antiSMASH_8", [("BGC0000042", "FAM_1", 0.2), ("BGC0000007", "FAM_1", None)]), raw("FunBGCeX", [("BGC0000042", "FAM_3", 0.15)])]
        )
        assert family is not None and (family.method, family.mibig_version, family.cutoff) == ("upstream:big-scape@2.0.3", "4.0", 0.3)
        assert [(m.accession, m.distance, m.family_id, m.via_tools) for m in family.references] == [
            ("BGC0000042", 0.15, "FAM_3", ["antiSMASH_8", "FunBGCeX"]),
            ("BGC0000007", None, "FAM_1", ["antiSMASH_8"]),
        ]
        assert family.family_ids == ["FAM_1", "FAM_3"]
