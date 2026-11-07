"""The Zenodo record of the pinned third-party data and the fallback ``funsuite setup`` makes to it (T673, board decision 78; one version for each database since T751, board decision 84).

No network: the record's file list is a constant of the code (its ``SHA256SUMS``, checked against the downloads on 2026-11-06 for TCDB's version 1 and
on 2026-11-07 for ENZYME's version 2), and the fallback is exercised with stand-in downloads. The builders' own fallback tests are in
``test_annotation_tcdb.py`` and ``test_ec_nomenclature.py``.
"""

from __future__ import annotations

import pytest

from funsuite_bgc_np import enzyme_db, pinned_data_record, tcdb_db
from funsuite_bgc_np.pinned_data_record import ENZYME, TCDB
from funsuite_bgc_np.refhits_db import PinMismatch


class TestTheRecord:
    def test_each_database_pins_the_version_doi_that_holds_its_pins_never_the_concept(self):
        assert pinned_data_record.CONCEPT_DOI == "10.5281/zenodo.23954802"
        assert (TCDB.doi, TCDB.record_id, TCDB.source) == ("10.5281/zenodo.23954803", "23954803", "zenodo:10.5281/zenodo.23954803")
        assert (ENZYME.doi, ENZYME.record_id, ENZYME.source) == ("10.5281/zenodo.24010963", "24010963", "zenodo:10.5281/zenodo.24010963")
        assert pinned_data_record.RECORDS == {"tcdb": TCDB, "enzyme": ENZYME}
        for record in (TCDB, ENZYME):
            assert record.doi != pinned_data_record.CONCEPT_DOI and record.doi.rsplit(".", 1)[1] == record.record_id

    def test_a_file_url_is_of_the_version_that_holds_it_and_a_file_of_the_other_database_is_refused(self):
        assert ENZYME.file_url("enzyme.dat") == "https://zenodo.org/records/24010963/files/enzyme.dat?download=1"
        assert TCDB.file_url("tcdb.fasta") == "https://zenodo.org/records/23954803/files/tcdb.fasta?download=1"
        with pytest.raises(KeyError, match="holds no tcdb file 'enzyme.dat'"):
            TCDB.file_url("enzyme.dat")  # version 1 holds ENZYME's old release too, but no TCDB pin may read it
        with pytest.raises(KeyError, match="holds no enzyme file 'tcdb.fasta'"):
            ENZYME.file_url("tcdb.fasta")

    def test_every_tcdb_pin_falls_back_to_its_raw_download_in_version_1(self):
        for pin in tcdb_db.PINNED_FILES:
            assert pin.fallback_url == TCDB.file_url(pin.name)
            assert "/records/23954803/" in pin.fallback_url  # version 2's families.tsv has a family TCDB's pin does not
            assert "fallback_url" not in pin.record()  # the manifest of an installation made before the record keeps matching
        # the two pins whose digest form is the raw bytes (the FASTA) or equal to them (the family table, sorted when downloaded) are the record's bytes
        assert tcdb_db.FASTA.sha256 == TCDB.files["tcdb.fasta"] and tcdb_db.FAMILIES.sha256 == TCDB.files["families.tsv"]

    def test_both_enzyme_pins_are_in_version_2_by_their_bytes(self):
        assert ENZYME.url_for_sha256(enzyme_db.ENTRIES.sha256) == ENZYME.file_url("enzyme.dat")
        assert ENZYME.url_for_sha256(enzyme_db.CLASSES.sha256) == ENZYME.file_url("enzclass.txt")
        assert ENZYME.url_for_sha256("0" * 64) is None
        assert set(ENZYME.files) == {pin.name for pin in enzyme_db.FILES}
        # the release of 02-Sep-2026 (version 1's bytes) is not a pin any more: it is not found by its digest
        assert ENZYME.url_for_sha256("6e1f553fcaa15ba7018344d4181012002547cf15febeb9d3a03dacdd75963001") is None
        assert ENZYME.url_for_sha256("a7e77777ac5260f6c86e6127211f036f202cbfb8e11bcc5e638979e538a14782") is None

    def test_enzyme_pins_are_the_04_nov_2026_release_of_the_record(self):
        """T751: the sizes and sha256 of the two files ExPASy served on 2026-11-07, which are the files of version 2 of the record."""
        assert (enzyme_db.RELEASE, enzyme_db.RELEASE_LABEL) == ("2026-11-04", "04-Nov-2026")
        assert (enzyme_db.ENTRIES.size, enzyme_db.ENTRIES.sha256) == (
            9622539,
            "8864b3b5312248ffbc30dbc8443f925d71a031eec62886648f2415f38ed06942",
        )
        assert (enzyme_db.CLASSES.size, enzyme_db.CLASSES.sha256) == (
            20805,
            "aab30cca937cb1cd4f546eaf4694580bb457f1558d5ed9c9967e6aaae553ac9c",
        )


class TestTheFallback:
    def test_the_primary_source_serves_and_the_record_is_not_asked(self):
        asked: list[str] = []

        def attempt(url: str) -> tuple[int, str]:
            asked.append(url)
            return 3, "abc"

        record = pinned_data_record.fetch_with_fallback(ENZYME, "f.txt", "https://owner/f.txt", "owner", "https://zenodo/f.txt", attempt)
        assert asked == ["https://owner/f.txt"]
        assert record == {"name": "f.txt", "downloaded_size": 3, "downloaded_sha256": "abc", "source": "owner", "url": "https://owner/f.txt"}

    def test_a_failed_or_moved_primary_is_read_from_the_record_and_said_naming_its_own_version(self):
        for database in (TCDB, ENZYME):
            said: list[str] = []
            for failure in (RuntimeError("Failed to download https://owner/f.txt: HTTP Error 404"), PinMismatch("https://owner/f.txt: size 4 sha256 x, pinned 3 abc")):

                def attempt(url: str, failure=failure) -> tuple[int, str]:
                    if url.startswith("https://owner"):
                        raise failure
                    return 3, "abc"

                record = pinned_data_record.fetch_with_fallback(database, "f.txt", "https://owner/f.txt", "owner", "https://zenodo/f.txt", attempt, said.append)
                assert (record["source"], record["url"]) == (database.source, "https://zenodo/f.txt")
            assert len(said) == 2 and all("owner did not serve the pinned file" in line and database.doi in line for line in said)

    def test_with_no_fallback_the_primary_error_is_raised_unchanged(self):
        def attempt(url: str) -> tuple[int, str]:
            raise PinMismatch("moved")

        with pytest.raises(PinMismatch, match="^moved$"):
            pinned_data_record.fetch_with_fallback(ENZYME, "f.txt", "https://owner/f.txt", "owner", None, attempt)

    def test_a_double_failure_names_both_urls_and_both_reasons_and_the_databases_version(self):
        def attempt(url: str) -> tuple[int, str]:
            raise PinMismatch(f"{url}: other bytes")

        with pytest.raises(PinMismatch) as caught:
            pinned_data_record.fetch_with_fallback(ENZYME, "f.txt", "https://owner/f.txt", "owner", "https://zenodo/f.txt", attempt)
        message = str(caught.value)
        assert f"neither https://owner/f.txt nor the Zenodo record {ENZYME.doi}" in message and "https://zenodo/f.txt" in message
        assert "owner: https://owner/f.txt: other bytes" in message and "Zenodo: https://zenodo/f.txt: other bytes" in message
