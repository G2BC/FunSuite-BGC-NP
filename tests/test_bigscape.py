"""Unit tests for BiG-SCAPE 2 integration engine."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.bigscape import (
    annotate_raw_bgcs_with_bigscape,
    find_bigscape_db,
    find_pfam_database,
    parse_bigscape_results,
    run_bigscape,
    sanitize_locus_tag,
    stage_predicted_bgcs,
    verify_bigscape_dependencies,
)
from funsuite_bgc_np.consolidation.merger import RawBGC


class TestBigscape:
    """Test BiG-SCAPE 2 integration and staging."""

    def test_sanitize_locus_tag(self):
        assert sanitize_locus_tag("antismash_region01") == "antismash_region"
        assert len(sanitize_locus_tag("antismash_region01")) <= 16
        assert sanitize_locus_tag("short_id") == "short_id"
        assert sanitize_locus_tag("id with spaces!@#") == "id_with_spaces__"

    def test_find_pfam_database(self, tmp_path: Path):
        # When custom path exists
        fake_pfam = tmp_path / "Pfam-A.hmm"
        fake_pfam.write_text("HMMER3/f")
        res = find_pfam_database(custom_path=fake_pfam)
        assert res == fake_pfam

        # When missing
        with pytest.raises(FileNotFoundError) as exc:
            find_pfam_database(custom_path=tmp_path / "nonexistent.hmm")
        assert "Pfam-A.hmm database file was not found" in str(exc.value)

    def test_stage_predicted_bgcs(self, tmp_path: Path):
        # Create assembly record with CDS
        seq = Seq("ATGAAGGTCCTCGTTCTAGGCTCGGGAGGCATCGGAAGCCGTTGA")
        rec = SeqRecord(seq, id="scaffold_1")
        cds = SeqFeature(
            FeatureLocation(0, 45, strand=1),
            type="CDS",
            qualifiers={"locus_tag": ["GENE_001"]},
        )
        rec.features.append(cds)

        raw_bgc = RawBGC(
            tool_name="fbgm",
            original_id="bgc_01",
            scaffold="scaffold_1",
            start=1,
            end=45,
            raw_class="NRPS",
        )

        staging_dir = tmp_path / "staged"
        staged_files = stage_predicted_bgcs(
            raw_bgcs=[raw_bgc],
            assembly_records={"scaffold_1": rec},
            staging_dir=staging_dir,
        )

        assert len(staged_files) == 1
        staged = staged_files[0]
        assert staged.is_file()

        # Parse staged file
        recs = list(SeqIO.parse(str(staged), "genbank"))
        assert len(recs) == 1
        parsed = recs[0]
        assert len(parsed.name) <= 16

        cds_feats = [f for f in parsed.features if f.type == "CDS"]
        assert len(cds_feats) == 1
        assert "gene_kind" in cds_feats[0].qualifiers
        assert cds_feats[0].qualifiers["gene_kind"] == ["biosynthetic"]
        assert "translation" in cds_feats[0].qualifiers

    def test_stage_predicted_bgcs_excludes_pseudo_and_untranslatable_cds(self, tmp_path: Path):
        """BiG-SCAPE reads /translation: CDS flagged /pseudo or without a protein are left out."""
        coding = "ATGAAGGTCCTCGTTCTAGGCTCGGGAGGCATCGGAAGCCGTTGA"
        rec = SeqRecord(Seq(coding + "N" * 45 + coding), id="scaffold_1")
        rec.features = [
            SeqFeature(FeatureLocation(0, 45, strand=1), type="CDS", qualifiers={"locus_tag": ["GOOD"]}),
            SeqFeature(
                FeatureLocation(45, 90, strand=1),
                type="CDS",
                qualifiers={"locus_tag": ["PSEUDO"], "pseudo": [None], "note": ["translation unavailable: test"]},
            ),
            SeqFeature(FeatureLocation(90, 135, strand=1), type="CDS", qualifiers={"locus_tag": ["UPSTREAM"], "translation": ["MKVLVLGSGGIGSR"]}),
        ]
        raw_bgc = RawBGC(tool_name="fbgm", original_id="bgc_02", scaffold="scaffold_1", start=1, end=135, raw_class="NRPS")
        staged_files = stage_predicted_bgcs(raw_bgcs=[raw_bgc], assembly_records={"scaffold_1": rec}, staging_dir=tmp_path / "staged")
        parsed = SeqIO.read(str(staged_files[0]), "genbank")
        cds = {f.qualifiers["locus_tag"][0]: f for f in parsed.features if f.type == "CDS"}
        assert set(cds) == {"GOOD", "UPSTREAM"}
        assert all("translation" in f.qualifiers and "pseudo" not in f.qualifiers for f in cds.values())
        assert cds["UPSTREAM"].qualifiers["translation"] == ["MKVLVLGSGGIGSR"]

    def test_parse_bigscape_tsv_results(self, tmp_path: Path):
        # Mock BiG-SCAPE TSV output
        output_files = tmp_path / "output_files"
        output_files.mkdir(parents=True)
        tsv_file = output_files / "mix_clustering_c0.30.tsv"
        tsv_file.write_text(
            "Record\tFamily\tCutoff\n"
            "antismash_region01\tFAM_00001\tc0.30\n"
            "fbgm_bgc_01\tFAM_00002\tc0.30\n"
        )

        gcf_map, edges = parse_bigscape_results(tmp_path)
        assert "antismash_region01" in gcf_map
        assert gcf_map["antismash_region01"] == "FAM_00001"
        assert "fbgm_bgc_01" in gcf_map
        assert gcf_map["fbgm_bgc_01"] == "FAM_00002"

    def test_parse_bigscape_sqlite_results(self, tmp_path: Path):
        # Mock BiG-SCAPE SQLite DB output
        db_file = tmp_path / "output.db"
        conn = sqlite3.connect(str(db_file))
        cur = conn.cursor()
        cur.execute("CREATE TABLE gbk (id INTEGER PRIMARY KEY, path TEXT)")
        cur.execute("CREATE TABLE family (id INTEGER PRIMARY KEY, name TEXT)")
        cur.execute("CREATE TABLE bgc_record (id INTEGER PRIMARY KEY, gbk_id INTEGER)")
        cur.execute("CREATE TABLE bgc_record_family (record_id INTEGER, family_id INTEGER)")

        cur.execute("INSERT INTO gbk VALUES (1, 'antismash_region01.gbk')")
        cur.execute("INSERT INTO family VALUES (42, 'Family 42')")
        cur.execute("INSERT INTO bgc_record VALUES (10, 1)")
        cur.execute("INSERT INTO bgc_record_family VALUES (10, 42)")
        conn.commit()
        conn.close()

        gcf_map, edges = parse_bigscape_results(tmp_path)
        assert "antismash_region01" in gcf_map
        assert gcf_map["antismash_region01"] == "FAM_00042"

    def test_annotate_raw_bgcs_with_bigscape(self):
        raw_bgc1 = RawBGC(
            tool_name="antismash",
            original_id="region01",
            scaffold="scaffold_1",
            start=1000,
            end=5000,
            raw_class="PKS",
        )
        raw_bgc2 = RawBGC(
            tool_name="fbgm",
            original_id="bgc_02",
            scaffold="scaffold_2",
            start=2000,
            end=6000,
            raw_class="NRPS",
        )

        gcf_map = {
            "antismash_region01": "FAM_00100",
            "fbgm_bgc_02": "FAM_00200",
        }

        count = annotate_raw_bgcs_with_bigscape([raw_bgc1, raw_bgc2], gcf_map)
        assert count == 2
        assert raw_bgc1.metadata["gcf_id"] == "FAM_00100"
        assert raw_bgc2.metadata["gcf_id"] == "FAM_00200"

    def test_find_bigscape_db(self, tmp_path: Path):
        bs_dir = tmp_path / "bigscape"
        bs_dir.mkdir()
        assert find_bigscape_db(bs_dir) is None

        # BiG-SCAPE 2 default name: <dirname>.db
        db_file = bs_dir / "bigscape.db"
        db_file.write_text("sqlite")
        assert find_bigscape_db(bs_dir) == db_file

    def test_run_bigscape_command_generation(self, tmp_path: Path, monkeypatch):
        in_dir = tmp_path / "input_gbks"
        in_dir.mkdir()
        out_dir = tmp_path / "output_bs"

        fake_pfam = tmp_path / "Pfam-A.hmm"
        fake_pfam.write_text("HMMER3/f")

        monkeypatch.setattr(
            "funsuite_bgc_np.bigscape.verify_bigscape_dependencies",
            lambda: None,
        )
        monkeypatch.setattr(
            "funsuite_bgc_np.bigscape.find_pfam_database",
            lambda *args, **kwargs: fake_pfam,
        )

        recorded_cmd = []

        def mock_run(cmd, *args, **kwargs):
            nonlocal recorded_cmd
            recorded_cmd = list(cmd)
            res = MagicMock()
            res.returncode = 0
            res.stdout = ""
            res.stderr = ""
            return res

        monkeypatch.setattr("subprocess.run", mock_run)

        run_bigscape(
            input_dir=in_dir,
            output_dir=out_dir,
            pfam_path=fake_pfam,
            cutoff=0.30,
            cores=2,
        )

        assert "--cutoffs" not in recorded_cmd
        assert "--gcf-cutoffs" in recorded_cmd
        cutoff_idx = recorded_cmd.index("--gcf-cutoffs")
        assert recorded_cmd[cutoff_idx + 1] == "0.3"
        assert "--no-trees" in recorded_cmd
        assert "--force-gbk" in recorded_cmd
        assert "--include-gbk" in recorded_cmd
        assert "--mix" not in recorded_cmd
        assert "--include-singletons" not in recorded_cmd


