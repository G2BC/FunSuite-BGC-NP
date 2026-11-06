"""The Zenodo record of the pinned third-party data and the fallback ``funsuite setup`` makes to it (T673, board decision 78).

No network: the record's file list is a constant of the code (its ``SHA256SUMS``, checked against the downloads on 2026-11-06), and the fallback
is exercised with stand-in downloads. The builders' own fallback tests are in ``test_annotation_tcdb.py`` and ``test_ec_nomenclature.py``.
"""

from __future__ import annotations

import pytest

from funsuite_bgc_np import enzyme_db, pinned_data_record, tcdb_db
from funsuite_bgc_np.refhits_db import PinMismatch


class TestTheRecord:
    def test_the_version_doi_is_pinned_not_the_concept(self):
        assert pinned_data_record.DOI == "10.5281/zenodo.23954803" and pinned_data_record.CONCEPT_DOI == "10.5281/zenodo.23954802"
        assert pinned_data_record.RECORD_ID == pinned_data_record.DOI.rsplit(".", 1)[1]
        assert pinned_data_record.SOURCE == "zenodo:10.5281/zenodo.23954803"

    def test_a_file_url_is_of_the_version_and_an_unknown_name_is_refused(self):
        assert pinned_data_record.file_url("enzyme.dat") == "https://zenodo.org/records/23954803/files/enzyme.dat?download=1"
        with pytest.raises(KeyError, match="holds no file 'tcdb.faa'"):
            pinned_data_record.file_url("tcdb.faa")

    def test_every_tcdb_pin_falls_back_to_its_raw_download_in_the_record(self):
        for pin in tcdb_db.PINNED_FILES:
            assert pin.fallback_url == pinned_data_record.file_url(pin.name)
            assert "fallback_url" not in pin.record()  # the manifest of an installation made before the record keeps matching
        # the two pins whose digest form is the raw bytes (the FASTA) or equal to them (the family table, sorted when downloaded) are the record's bytes
        assert tcdb_db.FASTA.sha256 == pinned_data_record.FILES["tcdb.fasta"] and tcdb_db.FAMILIES.sha256 == pinned_data_record.FILES["families.tsv"]

    def test_both_enzyme_pins_are_in_the_record_by_their_bytes(self):
        assert pinned_data_record.url_for_sha256(enzyme_db.ENTRIES.sha256) == pinned_data_record.file_url("enzyme.dat")
        assert pinned_data_record.url_for_sha256(enzyme_db.CLASSES.sha256) == pinned_data_record.file_url("enzclass.txt")
        assert pinned_data_record.url_for_sha256("0" * 64) is None


class TestTheFallback:
    def test_the_primary_source_serves_and_the_record_is_not_asked(self):
        asked: list[str] = []

        def attempt(url: str) -> tuple[int, str]:
            asked.append(url)
            return 3, "abc"

        record = pinned_data_record.fetch_with_fallback("f.txt", "https://owner/f.txt", "owner", "https://zenodo/f.txt", attempt)
        assert asked == ["https://owner/f.txt"]
        assert record == {"name": "f.txt", "downloaded_size": 3, "downloaded_sha256": "abc", "source": "owner", "url": "https://owner/f.txt"}

    def test_a_failed_or_moved_primary_is_read_from_the_record_and_said(self):
        said: list[str] = []
        for failure in (RuntimeError("Failed to download https://owner/f.txt: HTTP Error 404"), PinMismatch("https://owner/f.txt: size 4 sha256 x, pinned 3 abc")):

            def attempt(url: str, failure=failure) -> tuple[int, str]:
                if url.startswith("https://owner"):
                    raise failure
                return 3, "abc"

            record = pinned_data_record.fetch_with_fallback("f.txt", "https://owner/f.txt", "owner", "https://zenodo/f.txt", attempt, said.append)
            assert (record["source"], record["url"]) == (pinned_data_record.SOURCE, "https://zenodo/f.txt")
        assert len(said) == 2 and all("owner did not serve the pinned file" in line and pinned_data_record.DOI in line for line in said)

    def test_with_no_fallback_the_primary_error_is_raised_unchanged(self):
        def attempt(url: str) -> tuple[int, str]:
            raise PinMismatch("moved")

        with pytest.raises(PinMismatch, match="^moved$"):
            pinned_data_record.fetch_with_fallback("f.txt", "https://owner/f.txt", "owner", None, attempt)

    def test_a_double_failure_names_both_urls_and_both_reasons(self):
        def attempt(url: str) -> tuple[int, str]:
            raise PinMismatch(f"{url}: other bytes")

        with pytest.raises(PinMismatch) as caught:
            pinned_data_record.fetch_with_fallback("f.txt", "https://owner/f.txt", "owner", "https://zenodo/f.txt", attempt)
        message = str(caught.value)
        assert "neither https://owner/f.txt nor the Zenodo record" in message and "https://zenodo/f.txt" in message
        assert "owner: https://owner/f.txt: other bytes" in message and "Zenodo: https://zenodo/f.txt: other bytes" in message
