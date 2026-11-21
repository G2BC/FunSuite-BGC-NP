"""T489: the pinned ExPASy ENZYME release, the EC normaliser and the accepted names.

Unit tests read a synthetic release (``tests/enzyme_testkit.py``) that holds one entry for each case the normaliser tells apart: an
active EC, a transfer to one target, to several, through a chain, to a deleted entry and to one the release does not hold, a
deleted EC, a preliminary (``n``) serial, a loop and a ``DE`` wrapped over lines. One integration test reads the installed release.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import re
from pathlib import Path
from typing import Any

import pytest

import funsuite_bgc_np.ec_nomenclature as ecn
import funsuite_bgc_np.enzyme_db as enzyme_db
import funsuite_bgc_np.pinned_data_record as pinned_data_record
from funsuite_bgc_np.bgc_annotate import reconcile
from funsuite_bgc_np.ec_nomenclature import (
    EcCheck,
    EcStatus,
    EcSyntaxError,
    EnzymeFormatError,
    EnzymeNotInstalled,
    Nomenclature,
)
from funsuite_bgc_np.refhits_db import PinMismatch, PinnedFile

from enzyme_testkit import CLASSES, ENTRIES, HEADER, RELEASE, entries_text, install_for_unit_tests, sha256_text, write_release


@pytest.fixture
def nomenclature() -> Nomenclature:
    return Nomenclature.from_text(entries_text(), CLASSES)


# --------------------------------------------------------------------------------------------------------------------
# The syntax of an EC number

class TestSyntax:
    @pytest.mark.parametrize(
        ("value", "fields"),
        [
            ("1.1.1.1", ("1", "1", "1", "1")),
            ("EC:3.2.1.15", ("3", "2", "1", "15")),
            ("ec:3.2.1.15", ("3", "2", "1", "15")),
            ("EC 3.2.1.15", ("3", "2", "1", "15")),
            ("  3.2.1.15.  ", ("3", "2", "1", "15")),
            ("3.5.1.n3", ("3", "5", "1", "n3")),
            ("3.2.1.-", ("3", "2", "1", "-")),
            ("3.2.-.-", ("3", "2", "-", "-")),
            ("1.-.-.-", ("1", "-", "-", "-")),
            ("2.4.1.0", ("2", "4", "1", "0")),  # well formed; the release does not hold it
            ("1.14.11.8", ("1", "14", "11", "8")),
        ],
    )
    def test_the_forms_that_are_ec_numbers(self, value: str, fields: tuple[str, ...]) -> None:
        assert ecn.parse_ec(value) == fields
        assert ecn.canonical(value) == ".".join(fields)

    @pytest.mark.parametrize(
        "value",
        ["", "-", "3.2.1", "3.2.1.15.1", "3.-.1.1", "3.2.-.1", "a.b.c.d", "03.2.1.15", "3.2.1.n", "3.2.1.n0", "3.2.1.15n", "GH28:3.2.1.15", None, 7, ["3.2.1.15"]],
    )
    def test_what_is_not(self, value: Any) -> None:
        assert ecn.parse_ec(value) is None
        assert ecn.canonical(value) is None

    @pytest.mark.parametrize(
        ("ec", "levels"),
        [("1.-.-.-", 1), ("1.1.-.-", 2), ("1.1.1.-", 3), ("1.1.1.1", 4), ("3.5.1.n3", 4), ("EC:3.2.1.-", 3)],
    )
    def test_depth(self, ec: str, levels: int) -> None:
        assert ecn.depth(ec) == levels
        assert ecn.is_partial(ec) is (levels < 4)

    def test_parent(self) -> None:
        assert ecn.parent("3.2.1.15", 3) == "3.2.1.-"
        assert ecn.parent("3.2.1.15", 2) == "3.2.-.-"
        assert ecn.parent("3.2.1.15", 1) == "3.-.-.-"
        assert ecn.parent("3.2.1.15", 4) == "3.2.1.15"
        assert ecn.parent("3.2.1.15", 0) is None and ecn.parent("3.2.1.15", 5) is None
        assert ecn.parent("3.2.-.-", 3) is None  # deeper than the EC itself
        assert ecn.parent("3.5.1.n3", 3) == "3.5.1.-"

    @pytest.mark.parametrize(
        ("ancestor", "descendant", "answer"),
        [
            ("3.2.-.-", "3.2.1.15", True),
            ("3.2.1.-", "3.2.1.15", True),
            ("3.-.-.-", "3.2.1.-", True),
            ("3.-.-.-", "3.2.-.-", True),
            ("3.2.1.15", "3.2.1.15", False),  # never its own ancestor
            ("3.2.1.-", "3.2.1.-", False),
            ("3.2.1.15", "3.2.1.-", False),  # the other way round
            ("3.2.1.15", "3.2.1.16", False),  # a full EC has no descendant
            ("3.2.-.-", "3.5.1.1", False),
            ("3.2.1.-", "3.2.2.1", False),
            ("1.-.-.-", "3.2.1.15", False),
        ],
    )
    def test_is_ancestor(self, ancestor: str, descendant: str, answer: bool) -> None:
        assert ecn.is_ancestor(ancestor, descendant) is answer

    def test_a_value_that_is_not_an_ec_is_a_syntax_error_for_the_hierarchy_functions(self) -> None:
        for call in (lambda: ecn.depth("x"), lambda: ecn.parent("x", 1), lambda: ecn.is_ancestor("x", "1.1.1.1"), lambda: ecn.is_ancestor("1.-.-.-", "x")):
            with pytest.raises(EcSyntaxError):
                call()

    def test_find_ecs_reads_the_numbers_out_of_other_text(self) -> None:
        assert ecn.find_ecs("GH28:3.2.1.15") == ["3.2.1.15"]
        assert ecn.find_ecs("ec:1.1.1.1 and EC 3.4.-.-, 1.1.1.1.") == ["1.1.1.1", "3.4.-.-"]
        assert ecn.find_ecs("Transferred entry: 1.1.1.303 and 1.1.1.304.") == ["1.1.1.303", "1.1.1.304"]
        assert ecn.find_ecs("AAO41660.1|GH75|3.2.1.132") == ["3.2.1.132"]
        assert ecn.find_ecs("version 1.2.3 of 10.2.3.4.5") == []  # three fields, five fields
        assert ecn.find_ecs("2.4.1.0") == ["2.4.1.0"]


# --------------------------------------------------------------------------------------------------------------------
# The reader

class TestTheReleaseFiles:
    def test_release_counts_and_classes(self, nomenclature: Nomenclature) -> None:
        assert (nomenclature.release, nomenclature.release_label) == (RELEASE, "04-Nov-2026")
        assert len(nomenclature) == len(ENTRIES)
        assert nomenclature.counts() == {"active": 8, "preliminary": 2, "transferred": 9, "deleted": 1}
        assert nomenclature.class_count == 14

    def test_a_de_line_ending_in_a_hyphen_continues_the_word_and_any_other_wraps_with_a_space(self, nomenclature: Nomenclature) -> None:
        assert nomenclature.accepted_name("1.14.11.8") == "3,4-dihydroxy-9,10-secoandrosta-1,3,5(10)-triene-9,17-dione 4,5-dioxygenase"
        assert nomenclature.accepted_name("1.14.99.1") == "[1-hydroxy-2-(trimethylamino)ethyl]phosphonate dioxygenase (glycine-betaine-forming)"
        assert nomenclature.status("2.7.1.37") == EcStatus("transferred", ("2.7.11.1", "2.7.11.8", "2.7.12.1"))  # the wrapped DE

    def test_other_line_types_and_the_header_are_skipped(self) -> None:
        entries, release, label = ecn.parse_entries(entries_text())
        assert (release, label) == (RELEASE, "04-Nov-2026") and len(entries) == len(ENTRIES)
        assert entries["1.1.1.1"].name == "alcohol dehydrogenase"

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            (HEADER + "ID   1.1.1.1\nDE   a.\n", "not closed"),
            (HEADER + "ID   1.1.1.1\nDE   a.\n//\nID   1.1.1.1\nDE   b.\n//\n", "appears twice"),
            (HEADER + "ID   1.1.1.1\n//\n", "no DE line"),
            (HEADER + "ID   1.1.1.-\nDE   a.\n//\n", "not an EC number"),
            (HEADER + "ID   nonsense\nDE   a.\n//\n", "not an EC number"),
            (HEADER + "DE   a.\n//\n", "outside a record"),
            (HEADER + "ID   1.1.1.1\nDE   Transferred entry: soon.\n//\n", "names no EC number"),
            (HEADER + "ID   1.1.1.1\nID   1.1.1.2\n", "not closed"),
            (HEADER + "ID   1.1.1.1\n garbage here\nDE   a.\n//\n", "not a record line"),
        ],
    )
    def test_a_file_that_is_not_the_format_is_refused_naming_the_line(self, text: str, message: str) -> None:
        with pytest.raises(EnzymeFormatError, match=message):
            ecn.parse_entries(text)

    def test_the_two_files_must_agree_on_the_release_and_the_header_must_give_one(self) -> None:
        with pytest.raises(EnzymeFormatError, match="enzclass.txt is of release 2026-08-01"):
            Nomenclature.from_text(entries_text(), CLASSES.replace("04-Nov-2026", "01-Aug-2026"))
        with pytest.raises(EnzymeFormatError, match="no 'Release of"):
            Nomenclature.from_text(entries_text(header="CC   nothing\n//\n"), CLASSES)
        with pytest.raises(EnzymeFormatError, match="holds no record"):
            Nomenclature.from_text("CC   Release of 04-Nov-2026\n//\n", CLASSES)
        with pytest.raises(EnzymeFormatError, match="holds no class"):
            Nomenclature.from_text(entries_text(), "Release:     04-Nov-2026\n")
        with pytest.raises(EnzymeFormatError, match="is not a month"):
            ecn.parse_entries("CC   Release of 02-Xyz-2026\n//\n")

    def test_the_classes_are_listed_under_their_partial_ec(self) -> None:
        classes, release = ecn.parse_classes(CLASSES)
        assert release == RELEASE
        assert classes["1.-.-.-"] == "Oxidoreductases"
        assert classes["1.1.-.-"] == "Acting on the CH-OH group of donors"
        assert classes["1.1.1.-"] == "With NAD(+) or NADP(+) as acceptor"
        assert classes["1.14.-.-"].startswith("Acting on paired donors")
        assert len(classes) == 14

    def test_from_files_names_the_setup_command_when_a_file_is_missing(self, tmp_path: Path) -> None:
        with pytest.raises(EnzymeNotInstalled, match=r"funsuite setup --tools enzyme"):
            Nomenclature.from_files(tmp_path)


class TestStatusAndNormalise:
    @pytest.mark.parametrize(
        ("ec", "status", "normalised", "reason"),
        [
            ("1.1.1.1", "active", "1.1.1.1", "active"),
            ("EC:1.1.1.1", "active", "1.1.1.1", "active"),
            ("1.1.1.32", "transferred:1.1.1.1", "1.1.1.1", "transferred"),
            ("1.1.1.33", "transferred:1.1.1.32", "1.1.1.1", "transferred"),  # a chain of single targets
            ("1.1.1.n2", "transferred:1.1.1.303", "1.1.1.303", "transferred"),
            ("1.1.1.5", "transferred:1.1.1.303,1.1.1.304", None, "ambiguous_transfer"),
            ("2.7.1.37", "transferred:2.7.11.1,2.7.11.8,2.7.12.1", None, "ambiguous_transfer"),
            ("1.1.1.74", "deleted", None, "deleted"),
            ("1.1.1.161", "transferred:1.1.1.74", None, "transfer_target_deleted"),
            ("1.1.2.7", "transferred:1.1.2.99", None, "transfer_target_unknown"),
            ("9.9.9.1", "transferred:9.9.9.2", None, "transfer_cycle"),
            ("1.1.1.n1", "preliminary", "1.1.1.n1", "preliminary"),
            ("3.5.1.n3", "preliminary", "3.5.1.n3", "preliminary"),
            ("1.1.1.-", "partial", "1.1.1.-", "partial"),
            ("1.1.-.-", "partial", "1.1.-.-", "partial"),
            ("1.-.-.-", "partial", "1.-.-.-", "partial"),
            ("3.2.1.-", "partial", "3.2.1.-", "partial"),
            ("1.1.9.-", "unknown", None, "unknown"),  # the sub-subclass does not exist
            ("7.-.-.-", "unknown", None, "unknown"),
            ("2.4.1.0", "unknown", None, "unknown"),  # well formed, not in the release
            ("1.1.1.99", "unknown", None, "unknown"),
            ("3.2.1.n9", "unknown", None, "unknown"),
            ("not an ec", "unknown", None, "unknown"),
            ("", "unknown", None, "unknown"),
        ],
    )
    def test_each_case(self, nomenclature: Nomenclature, ec: str, status: str, normalised: str | None, reason: str) -> None:
        assert str(nomenclature.status(ec)) == status
        assert nomenclature.normalise(ec) == (normalised, reason)

    def test_status_gives_the_targets_in_the_order_enzyme_names_them(self, nomenclature: Nomenclature) -> None:
        assert nomenclature.status("1.1.1.5") == EcStatus("transferred", ("1.1.1.303", "1.1.1.304"))
        assert nomenclature.status("1.1.1.1") == EcStatus("active") and nomenclature.status("1.1.1.1").targets == ()

    def test_check_keeps_the_ec_as_written_when_it_is_not_one(self, nomenclature: Nomenclature) -> None:
        assert nomenclature.check("EC:1.1.1.32") == EcCheck("1.1.1.32", "transferred", "1.1.1.1", "transferred")
        assert nomenclature.check(" what? ") == EcCheck("what?", "unknown", None, "unknown")
        assert nomenclature.check(None) == EcCheck("", "unknown", None, "unknown")

    def test_the_loop_ends(self, nomenclature: Nomenclature) -> None:
        assert nomenclature.normalise("9.9.9.2") == (None, "transfer_cycle")

    def test_a_chain_that_reaches_a_preliminary_ec_is_followed_to_it(self) -> None:
        entries = (*ENTRIES, ("5.5.5.1", ("Transferred entry: 1.1.1.n1.",)))
        n = Nomenclature.from_text(entries_text(entries), CLASSES)
        assert n.normalise("5.5.5.1") == ("1.1.1.n1", "transferred")


class TestAcceptedNamesAndClasses:
    def test_accepted_name(self, nomenclature: Nomenclature) -> None:
        assert nomenclature.accepted_name("2.3.1.161") == "lovastatin nonaketide synthase"
        assert nomenclature.accepted_name("EC:1.1.1.1") == "alcohol dehydrogenase"
        assert nomenclature.accepted_name("1.1.1.304") == "diacetyl reductase [(S)-acetoin forming]"  # a bracket is part of the name
        assert nomenclature.accepted_name("3.5.1.n3") == "4-deoxy-4-formamido-L-arabinose-phosphoundecaprenol deformylase"  # preliminary

    @pytest.mark.parametrize("ec", ["1.1.1.32", "1.1.1.5", "1.1.1.74", "1.1.1.-", "2.4.1.0", "x", None])
    def test_a_transferred_deleted_partial_or_unknown_ec_has_no_accepted_name(self, nomenclature: Nomenclature, ec: Any) -> None:
        assert nomenclature.accepted_name(ec) is None

    def test_class_name(self, nomenclature: Nomenclature) -> None:
        assert nomenclature.class_name("3.2.-.-") == "Glycosylases"
        assert nomenclature.class_name("3.2.1.-") == "Glycosidases, i.e. enzymes hydrolyzing O- and S-glycosyl compounds"
        assert nomenclature.class_name("3.-.-.-") == "Hydrolases"
        assert nomenclature.class_name("3.2.1.15") == "Glycosidases, i.e. enzymes hydrolyzing O- and S-glycosyl compounds"  # a full EC: its sub-subclass
        assert nomenclature.class_name("3.2.1.15", 1) == "Hydrolases"
        assert nomenclature.class_name("3.2.1.15", 2) == "Glycosylases"
        assert nomenclature.class_name("3.2.-.-", 3) is None  # deeper than the EC names
        assert nomenclature.class_name("3.2.1.15", 4) is None and nomenclature.class_name("3.2.1.15", 0) is None
        assert nomenclature.class_name("8.1.1.-") is None and nomenclature.class_name("nope") is None
        assert nomenclature.class_name("3.5.1.n3") == "In linear amides"


# --------------------------------------------------------------------------------------------------------------------
# The rows

class TestStampingRows:
    def _row(self, feature_type: str, feature_id: str, **qualifiers: Any) -> dict[str, Any]:
        return {"feature_type": feature_type, "feature_id": feature_id, "feature_label": None, "qualifiers": qualifiers}

    def test_a_row_that_is_one_ec_gets_scalars(self, nomenclature: Nomenclature) -> None:
        row = self._row("ec_number", "EC:3.2.1.15", value="ec:3.2.1.15", confidence="0.9")
        original = copy.deepcopy(row)
        stamped, checks = ecn.stamp_row(row, ("feature_id",), nomenclature)
        assert row == original  # the cached row is never changed
        assert stamped["feature_id"] == "EC:3.2.1.15"  # and the EC as written stays where it was
        assert stamped["qualifiers"] == {
            "value": "ec:3.2.1.15",
            "confidence": "0.9",
            "ec_status": "active",
            "ec_normalised": "3.2.1.15",
            "enzyme_release": RELEASE,
            "ec_check_method": "funsuite-heuristic:enzyme-ec-normalise",
        }
        assert checks == [EcCheck("3.2.1.15", "active", "3.2.1.15", "active")]

    @pytest.mark.parametrize(
        ("written", "status", "normalised", "reason"),
        [
            ("EC:1.1.1.32", "transferred", "1.1.1.1", "transferred"),
            ("EC:1.1.1.5", "transferred", None, "ambiguous_transfer"),
            ("EC:1.1.1.74", "deleted", None, "deleted"),
            ("EC:2.4.1.0", "unknown", None, "unknown"),
            ("EC:1.1.1.n1", "preliminary", "1.1.1.n1", None),
            ("EC:3.2.1.-", "partial", "3.2.1.-", None),
        ],
    )
    def test_a_changed_or_dropped_ec_says_why_and_a_kept_one_does_not(
        self, nomenclature: Nomenclature, written: str, status: str, normalised: str | None, reason: str | None
    ) -> None:
        stamped, _ = ecn.stamp_row(self._row("ec_number", written), ("feature_id",), nomenclature)
        q = stamped["qualifiers"]
        assert (q["ec_status"], q["ec_normalised"], q.get("ec_reason")) == (status, normalised, reason)
        assert "ec_normalised" in q  # null is information: the EC was dropped

    def test_a_row_that_lists_ecs_gets_mappings_keyed_by_each_ec(self, nomenclature: Nomenclature) -> None:
        row = self._row("cazy_subfamily", "GH28_2", ec=[{"ec": "3.2.1.15", "count": 3}, {"ec": "1.1.1.32", "count": 1}, {"ec": "1.1.1.74", "count": 1}])
        stamped, checks = ecn.stamp_row(row, ("qualifiers.ec",), nomenclature)
        q = stamped["qualifiers"]
        assert q["ec_status"] == {"3.2.1.15": "active", "1.1.1.32": "transferred", "1.1.1.74": "deleted"}
        assert q["ec_normalised"] == {"3.2.1.15": "3.2.1.15", "1.1.1.32": "1.1.1.1", "1.1.1.74": None}
        assert q["ec_reason"] == {"1.1.1.32": "transferred", "1.1.1.74": "deleted"}  # only the ECs the check changed or dropped
        assert q["enzyme_release"] == RELEASE and q["ec"] == row["qualifiers"]["ec"]
        assert [c.ec for c in checks] == ["3.2.1.15", "1.1.1.32", "1.1.1.74"]

    def test_cupp_ecs_carry_their_family_prefix_and_both_lists_are_one_mapping(self, nomenclature: Nomenclature) -> None:
        row = self._row("cupp_group", "GH32", ec_best=["GH32:3.2.1.153"], ec_full=["GH32:2.4.1.0", "GH32:3.2.1.153"])
        stamped, _ = ecn.stamp_row(row, ("qualifiers.ec_best", "qualifiers.ec_full"), nomenclature)
        assert stamped["qualifiers"]["ec_status"] == {"3.2.1.153": "active", "2.4.1.0": "unknown"}
        assert stamped["qualifiers"]["ec_normalised"] == {"3.2.1.153": "3.2.1.153", "2.4.1.0": None}

    def test_a_reference_lists_ecs_as_text_and_a_value_that_is_no_ec_is_reported_never_skipped(self, nomenclature: Nomenclature) -> None:
        row = self._row("ref_hit", "sp:P1", ec=["1.1.1.-", "3.5.1.n3", "garbage", "1.1.1.-"])
        stamped, checks = ecn.stamp_row(row, ("qualifiers.ec",), nomenclature)
        assert stamped["qualifiers"]["ec_status"] == {"1.1.1.-": "partial", "3.5.1.n3": "preliminary", "garbage": "unknown"}
        assert len(checks) == 3  # a repeated EC is checked once

    def test_a_row_with_no_ec_is_left_as_it_is(self, nomenclature: Nomenclature) -> None:
        for row, places in (
            (self._row("ref_hit", "x", ec=[]), ("qualifiers.ec",)),
            (self._row("ref_hit", "x"), ("qualifiers.ec",)),
            (self._row("ref_hit", "x", ec=None), ("qualifiers.ec",)),
            (self._row("ref_hit", "x", ec=["", "  "]), ("qualifiers.ec",)),
            ({"feature_type": "ec_number", "feature_id": ""}, ("feature_id",)),
        ):
            stamped, checks = ecn.stamp_row(row, places, nomenclature)
            assert stamped == row and checks == []

    def test_a_new_release_replaces_the_stamps_of_the_old_one(self, nomenclature: Nomenclature) -> None:
        row = self._row("ec_number", "EC:1.1.1.32", ec_status="deleted", ec_normalised=None, ec_reason="deleted", enzyme_release="2020-01-01")
        stamped, _ = ecn.stamp_row(row, ("feature_id",), nomenclature)
        q = stamped["qualifiers"]
        assert (q["ec_status"], q["ec_normalised"], q["enzyme_release"]) == ("transferred", "1.1.1.1", RELEASE)
        once = ecn.stamp_row(stamped, ("feature_id",), nomenclature)[0]
        assert once == stamped  # stamping twice is stamping once

    def test_the_places_an_annotator_may_declare(self) -> None:
        assert ecn.validate_places(["feature_id"]) == ("feature_id",)
        assert ecn.validate_places(("qualifiers.ec", "qualifiers.ec_full")) == ("qualifiers.ec", "qualifiers.ec_full")
        for bad in ((), ("feature_id", "qualifiers.ec"), ("qualifiers.",), ("ec",), ("feature_label",)):
            with pytest.raises(ValueError):
                ecn.validate_places(bad)

    def test_kept_ec_reads_what_the_check_left_and_the_ec_as_written_before_it(self) -> None:
        assert ecn.kept_ec({"ec_status": "transferred", "ec_normalised": "1.1.1.1"}, "EC:1.1.1.32") == ("1.1.1.1", True)
        assert ecn.kept_ec({"ec_status": "deleted", "ec_normalised": None}, "EC:1.1.1.74") == (None, True)
        assert ecn.kept_ec({"value": "ec:1.1.1.1"}, "EC:1.1.1.1") == ("EC:1.1.1.1", False)

    def test_the_summary_counts_distinct_ecs_and_lists_what_changed(self, nomenclature: Nomenclature) -> None:
        checks = [nomenclature.check(ec) for ec in ("1.1.1.1", "1.1.1.1", "1.1.1.32", "1.1.1.5", "1.1.1.74", "3.5.1.n3", "1.1.1.-", "2.4.1.0")]
        summary = ecn.check_summary(Nomenclature.from_text(entries_text(), CLASSES, "f" * 64), 9, checks)
        assert summary["release"] == RELEASE and summary["rows_with_ec"] == 9 and summary["distinct_ecs"] == 7
        assert summary["distinct_ecs_by_status"] == {"active": 1, "preliminary": 1, "partial": 1, "transferred": 2, "deleted": 1, "unknown": 1}
        assert [(c["ec"], c["normalised"]) for c in summary["changed"]] == [
            ("1.1.1.32", "1.1.1.1"),
            ("1.1.1.5", None),
            ("1.1.1.74", None),
            ("2.4.1.0", None),
        ]
        assert summary["changed_or_dropped"] == 4 == summary["changed_listed"]
        assert summary["enzyme_dat_sha256"] == "f" * 64 and summary["method"].startswith("funsuite-heuristic:")


@pytest.mark.heuristic
def test_the_method_of_the_stamps_is_a_funsuite_heuristic() -> None:
    assert ecn.CHECK_METHOD == "funsuite-heuristic:enzyme-ec-normalise"


# --------------------------------------------------------------------------------------------------------------------
# GeneAnnotation.ec (the interim reconcile change)

class TestTheGeneEcs:
    def _row(self, feature_id: str, **qualifiers: Any) -> reconcile.Row:
        return reconcile.Row(
            evidence_id=("a" * 19 + str(abs(hash(feature_id)) % 10))[:20],
            annotator="eggnog_mapper",
            tool="eggnog-mapper",
            feature_type="ec_number",
            feature_id=feature_id,
            feature_label=None,
            evidence_class="orthology_transfer",
            level_hint="E3",
            qualifiers=qualifiers,
        )

    def _stamped(self, nomenclature: Nomenclature, written: str) -> reconcile.Row:
        stamped, _ = ecn.stamp_row({"feature_type": "ec_number", "feature_id": written, "qualifiers": {}}, ("feature_id",), nomenclature)
        return self._row(written, **stamped["qualifiers"])

    def test_the_normalised_form_is_proposed_and_a_dropped_ec_is_a_rejected_vote_with_its_reason(self, nomenclature: Nomenclature) -> None:
        """T474 moved this reading from ``reconcile._gene_ecs`` to the EC consensus: a family proposes the normalised EC, and an EC
        the release deletes, transfers to several ECs or does not hold is a rejected vote that says why (rows are never removed)."""
        from funsuite_bgc_np.bgc_annotate import ec_consensus as ec_con
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS

        rows = [self._stamped(nomenclature, w) for w in ("EC:1.1.1.1", "EC:1.1.1.32", "EC:1.1.1.5", "EC:1.1.1.74", "EC:2.4.1.0", "EC:3.5.1.n3")]
        checks = {row.feature_id: ec_con.row_checks(row, ("feature_id",))[0] for row in rows}
        assert [(w, c.normalised) for w, c in checks.items()] == [
            ("EC:1.1.1.1", "1.1.1.1"), ("EC:1.1.1.32", "1.1.1.1"), ("EC:1.1.1.5", None), ("EC:1.1.1.74", None), ("EC:2.4.1.0", None), ("EC:3.5.1.n3", "3.5.1.n3"),
        ]
        decision = ec_con.decide(rows, reconcile.load_resources().ec_rule, TOOL_DEFAULTS["bgc_annotate"])
        by_ec = {vote.ec: vote for vote in decision.votes}
        assert {ec for ec, vote in by_ec.items() if vote.status == "rejected"} == {"EC:1.1.1.5", "EC:1.1.1.74", "EC:2.4.1.0"}
        assert {ec for ec, vote in by_ec.items() if vote.status == "single_family"} == {"EC:1.1.1.1", "EC:3.5.1.n3"}  # the transfer lands on the EC the gene has
        assert "ambiguous transfer" in by_ec["EC:1.1.1.5"].reason and "deleted" in by_ec["EC:1.1.1.74"].reason and "unknown" in by_ec["EC:2.4.1.0"].reason
        assert all(f"ENZYME release {RELEASE}" in vote.reason and "policy P17" in vote.reason and "T489" not in vote.reason for vote in by_ec.values() if vote.status == "rejected")

    def test_a_row_written_before_the_check_keeps_its_ec_as_written(self) -> None:
        from funsuite_bgc_np.bgc_annotate import ec_consensus as ec_con

        (check,) = ec_con.row_checks(self._row("EC:1.1.1.1", value="ec:1.1.1.1"), ("feature_id",))
        assert (check.written, check.normalised, check.status) == ("1.1.1.1", "1.1.1.1", "unchecked")

    def test_the_gene_keeps_its_evidence_rows_for_a_dropped_ec(self, nomenclature: Nomenclature) -> None:
        # reconciliation drops the EC from `ec` only: the row is still cited as evidence (rows are never deleted)
        row = self._stamped(nomenclature, "EC:1.1.1.74")
        assert row.qualifiers["ec_normalised"] is None and row.feature_id == "EC:1.1.1.74"


# --------------------------------------------------------------------------------------------------------------------
# The installed files: the pins, the pre-flight and the setup tool

class TestThePins:
    def test_the_pins_are_the_two_files_of_one_release(self) -> None:
        assert enzyme_db.RELEASE == "2026-11-04" and enzyme_db.RELEASE_LABEL == "04-Nov-2026"
        assert [pin.name for pin in enzyme_db.FILES] == ["enzyme.dat", "enzclass.txt"]
        for pin in enzyme_db.FILES:
            assert pin.url == f"https://ftp.expasy.org/databases/enzyme/{pin.name}"
            assert pin.size > 0 and re.fullmatch(r"[0-9a-f]{64}", pin.sha256)

    def test_the_licence_the_setup_refuses_to_lose_is_cc_by(self) -> None:
        assert "CC BY 4.0" in enzyme_db.LICENCE and "Creative Commons Attribution (CC BY 4.0)" in enzyme_db.LICENCE_STATEMENT
        assert "Bairoch" in enzyme_db.CITATION

    def test_the_asset_root_is_third_party_enzyme(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("FUNSUITE_ENZYME_DIR", raising=False)
        assert ecn.enzyme_root().name == "enzyme" and ecn.enzyme_root().parent.name == "third_party"


@pytest.fixture
def synthetic_pins(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """The pins of ``enzyme_db`` moved to the synthetic release (its size and sha256) and a fake download that serves it."""
    served = tmp_path / "served"
    write_release(served)
    dat, classes = (served / "enzyme.dat").read_text(encoding="utf-8"), (served / "enzclass.txt").read_text(encoding="utf-8")
    entries = PinnedFile("enzyme.dat", enzyme_db.ENTRIES.url, len(dat.encode()), sha256_text(dat))
    class_pin = PinnedFile("enzclass.txt", enzyme_db.CLASSES.url, len(classes.encode()), sha256_text(classes))
    monkeypatch.setattr(enzyme_db, "ENTRIES", entries)
    monkeypatch.setattr(enzyme_db, "CLASSES", class_pin)
    monkeypatch.setattr(enzyme_db, "FILES", (entries, class_pin))
    downloads: list[str] = []

    def fetch(url: str, target: Path) -> tuple[int, str]:
        downloads.append(url)
        data = (served / url.rsplit("/", 1)[1]).read_bytes()
        target.write_bytes(data)
        import hashlib

        return len(data), hashlib.sha256(data).hexdigest()

    return served, fetch, downloads


class TestSetup:
    def test_the_tool_is_a_setup_step_with_no_env_and_no_helper(self) -> None:
        from funsuite_bgc_np.setup_envs import TOOL_ENVS
        from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL

        step = SETUP_STEP_BY_TOOL["enzyme"]
        assert "enzyme" in KNOWN_TOOLS and step.helpers == () and step.requires == () and step.env is None
        assert "enzyme" not in TOOL_ENVS

    def test_install_then_check_then_keep(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, synthetic_pins) -> None:
        _served, fetch, downloads = synthetic_pins
        root = tmp_path / "enzyme"
        monkeypatch.setenv("FUNSUITE_ENZYME_DIR", str(root))
        from funsuite_bgc_np.setup_tools import check_tool_health

        before = check_tool_health("enzyme")
        assert before["ready"] is False and "funsuite setup --tools enzyme" in before["errors"][0] and "FUNSUITE_ENZYME_DIR names this directory" in before["errors"][0]
        manifest = enzyme_db.build_installation(root, fetch=fetch)
        assert downloads == [pin.url for pin in enzyme_db.FILES]
        assert manifest["release"] == RELEASE and manifest["counts"] == {"active": 8, "preliminary": 2, "transferred": 9, "deleted": 1, "entries": 20, "classes": 14}
        assert sorted(p.name for p in root.iterdir()) == ["enzclass.txt", "enzyme.dat", "manifest.json"]  # the staging directory is gone
        health = check_tool_health("enzyme")
        assert health["ready"] is True and health["release"] == RELEASE and health["entries"] == 20 and health["errors"] == []
        assert ecn.open_installed().accepted_name("2.3.1.161") == "lovastatin nonaketide synthase"
        assert ecn.installed_manifest()["files"][0]["sha256"] == enzyme_db.ENTRIES.sha256
        # an installation that is complete for the pins is kept: nothing is downloaded again
        downloads.clear()
        assert enzyme_db.bootstrap_enzyme() == root and downloads == []

    def test_the_manifest_is_the_last_file_written(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, synthetic_pins) -> None:
        _served, fetch, _ = synthetic_pins
        root = tmp_path / "enzyme"
        monkeypatch.setenv("FUNSUITE_ENZYME_DIR", str(root))
        enzyme_db.build_installation(root, fetch=fetch)
        replaced: list[str] = []
        real = enzyme_db.os.replace

        def recording(src: Any, dst: Any) -> None:
            replaced.append(Path(dst).name)
            real(src, dst)

        monkeypatch.setattr(enzyme_db.os, "replace", recording)
        enzyme_db.build_installation(root, fetch=fetch)
        assert replaced == ["enzyme.dat", "enzclass.txt", "manifest.json"]

    @pytest.mark.parametrize("what", ["manifest", "size", "content", "release", "builder"])
    def test_the_pre_flight_refuses_what_is_not_the_pinned_release(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, synthetic_pins, what: str
    ) -> None:
        _served, fetch, _ = synthetic_pins
        root = tmp_path / "enzyme"
        monkeypatch.setenv("FUNSUITE_ENZYME_DIR", str(root))
        enzyme_db.build_installation(root, fetch=fetch)
        assert enzyme_db.check_enzyme_health()["ready"] is True
        if what == "manifest":
            (root / "manifest.json").unlink()
        elif what == "size":
            (root / "enzyme.dat").write_text("short", encoding="utf-8")
        elif what == "content":  # same size, other bytes
            data = (root / "enzclass.txt").read_bytes()
            (root / "enzclass.txt").write_bytes(data[:-1] + b"!")
        elif what == "release":
            manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
            manifest["release"], manifest["release_label"] = "2025-01-01", "01-Jan-2025"
            (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        else:
            manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
            manifest["builder_version"] = "0"
            (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        health = enzyme_db.check_enzyme_health()
        assert health["ready"] is False
        (error,) = health["errors"]
        assert "funsuite setup --tools enzyme" in error and "FUNSUITE_ENZYME_DIR" in error

    def test_a_download_that_is_not_the_pin_is_refused_and_says_which_release_is_served(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, synthetic_pins
    ) -> None:
        served, _fetch, _ = synthetic_pins
        newer = (served / "enzyme.dat").read_text(encoding="utf-8").replace("04-Nov-2026", "01-Dec-2026")

        def moved(url: str, target: Path) -> tuple[int, str]:
            data = newer.encode() if url.endswith("enzyme.dat") else (served / "enzclass.txt").read_bytes()
            target.write_bytes(data)
            import hashlib

            return len(data), hashlib.sha256(data).hexdigest()

        root = tmp_path / "enzyme"
        monkeypatch.setenv("FUNSUITE_ENZYME_DIR", str(root))
        with pytest.raises(PinMismatch, match=r"serves release 01-Dec-2026 now, this package pins 04-Nov-2026.*Refresh the pin"):
            enzyme_db.build_installation(root, fetch=moved)
        assert not (root / "manifest.json").exists() and not (root / "enzyme.dat").exists()  # nothing half installed
        assert [p.name for p in root.iterdir()] == []

    @staticmethod
    def _record_and_fetch(monkeypatch: pytest.MonkeyPatch, served: Path, expasy: dict[str, bytes | Exception]):
        """The Zenodo record holding the synthetic release by its bytes (T673), and a download in which ExPASy answers ``expasy[name]`` (bytes, or the
        error it raises; a name not listed is the pinned file) and the record serves the pinned files."""
        import hashlib

        monkeypatch.setattr(
            pinned_data_record, "ENZYME", dataclasses.replace(pinned_data_record.ENZYME, files={pin.name: pin.sha256 for pin in enzyme_db.FILES})
        )  # the record holding the synthetic release by its bytes
        asked: list[str] = []

        def fetch(url: str, target: Path) -> tuple[int, str]:
            asked.append(url)
            if url.startswith("https://zenodo.org/"):
                data = (served / url.split("/files/", 1)[1].split("?", 1)[0]).read_bytes()
            else:
                name = url.rsplit("/", 1)[1]
                answer = expasy.get(name, (served / name).read_bytes())
                if isinstance(answer, Exception):
                    raise answer
                data = answer
            target.write_bytes(data)
            return len(data), hashlib.sha256(data).hexdigest()

        return fetch, asked

    def test_a_release_expasy_no_longer_serves_is_read_from_the_zenodo_record(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, synthetic_pins, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """T673: ExPASy serves a later release of enzyme.dat and fails on enzclass.txt; the record serves the pinned bytes, the installation is the pinned
        release, and the manifest says the record served both while its pins (what the pre-flight compares) are unchanged."""
        served, _fetch, _ = synthetic_pins
        newer = (served / "enzyme.dat").read_text(encoding="utf-8").replace("04-Nov-2026", "01-Dec-2026").encode()
        fetch, asked = self._record_and_fetch(monkeypatch, served, {"enzyme.dat": newer, "enzclass.txt": RuntimeError("Failed to download enzclass.txt: <urlopen error timed out>")})
        root = tmp_path / "enzyme"
        monkeypatch.setenv("FUNSUITE_ENZYME_DIR", str(root))
        manifest = enzyme_db.build_installation(root, fetch=fetch)
        assert [(item["name"], item["source"], item["url"]) for item in manifest["downloaded"]] == [
            ("enzyme.dat", pinned_data_record.ENZYME.source, pinned_data_record.ENZYME.file_url("enzyme.dat")),
            ("enzclass.txt", pinned_data_record.ENZYME.source, pinned_data_record.ENZYME.file_url("enzclass.txt")),
        ]
        assert asked == [enzyme_db.ENTRIES.url, pinned_data_record.ENZYME.file_url("enzyme.dat"), enzyme_db.CLASSES.url, pinned_data_record.ENZYME.file_url("enzclass.txt")]
        assert manifest["files"] == [enzyme_db.source_record(pin) for pin in enzyme_db.FILES] and manifest["release"] == RELEASE
        assert enzyme_db.check_enzyme_health()["ready"] is True
        out = capsys.readouterr().out
        assert "ftp.expasy.org did not serve the pinned file" in out and "serves release 01-Dec-2026 now" in out and "urlopen error timed out" in out

    def test_expasy_serving_the_pin_is_recorded_and_the_record_is_not_asked(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, synthetic_pins) -> None:
        served, _fetch, _ = synthetic_pins
        fetch, asked = self._record_and_fetch(monkeypatch, served, {})
        manifest = enzyme_db.build_installation(tmp_path / "enzyme", fetch=fetch)
        assert asked == [pin.url for pin in enzyme_db.FILES]
        assert [(item["name"], item["source"]) for item in manifest["downloaded"]] == [("enzyme.dat", "ftp.expasy.org"), ("enzclass.txt", "ftp.expasy.org")]

    def test_neither_expasy_nor_the_record_serving_the_pin_installs_nothing_and_names_both(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, synthetic_pins
    ) -> None:
        served, _fetch, _ = synthetic_pins
        newer = (served / "enzyme.dat").read_text(encoding="utf-8").replace("04-Nov-2026", "01-Dec-2026").encode()
        fetch, _asked = self._record_and_fetch(monkeypatch, served, {"enzyme.dat": newer})
        (served / "enzyme.dat").write_bytes(newer)  # the record does not hold the pinned bytes either
        root = tmp_path / "enzyme"
        with pytest.raises(PinMismatch) as caught:
            enzyme_db.build_installation(root, fetch=fetch)
        message = str(caught.value)
        assert f"neither {enzyme_db.ENTRIES.url} nor the Zenodo record {pinned_data_record.ENZYME.doi}" in message
        assert pinned_data_record.ENZYME.file_url("enzyme.dat") in message and "serves release 01-Dec-2026 now" in message
        assert [p.name for p in root.iterdir()] == []

    def test_a_header_that_no_longer_states_the_licence_is_refused(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, synthetic_pins) -> None:
        served, _fetch, _ = synthetic_pins
        text = (served / "enzyme.dat").read_text(encoding="utf-8").replace("Creative Commons Attribution (CC BY 4.0)", "a new licence")
        (served / "enzyme.dat").write_text(text, encoding="utf-8")
        pin = PinnedFile("enzyme.dat", enzyme_db.ENTRIES.url, len(text.encode()), sha256_text(text))
        monkeypatch.setattr(enzyme_db, "ENTRIES", pin)
        monkeypatch.setattr(enzyme_db, "FILES", (pin, enzyme_db.CLASSES))
        root = tmp_path / "enzyme"
        _s, fetch, _ = synthetic_pins
        with pytest.raises(ecn.EnzymeError, match="no longer states the licence"):
            enzyme_db.build_installation(root, fetch=fetch)
        assert not (root / "manifest.json").exists()

    def test_files_of_another_release_than_the_pin_are_refused(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, synthetic_pins) -> None:
        monkeypatch.setattr(enzyme_db, "RELEASE", "2026-12-01")
        monkeypatch.setattr(enzyme_db, "RELEASE_LABEL", "01-Dec-2026")
        _s, fetch, _ = synthetic_pins
        with pytest.raises(ecn.EnzymeError, match="state release 04-Nov-2026, this package pins 01-Dec-2026"):
            enzyme_db.build_installation(tmp_path / "enzyme", fetch=fetch)

    def test_open_installed_names_the_setup_command_and_reads_a_changed_file_again(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setenv("FUNSUITE_ENZYME_DIR", str(tmp_path / "none"))
        with pytest.raises(EnzymeNotInstalled, match="funsuite setup --tools enzyme"):
            ecn.open_installed()
        root = tmp_path / "release"
        write_release(root)
        monkeypatch.setenv("FUNSUITE_ENZYME_DIR", str(root))
        first = ecn.open_installed()
        assert ecn.open_installed() is first  # read once per file version
        (root / "enzyme.dat").write_text(entries_text(ENTRIES[:2]), encoding="utf-8")
        assert len(ecn.open_installed()) == 2

    def test_the_unit_testkit_installs_a_release_the_preflight_accepts(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        root = install_for_unit_tests(monkeypatch, tmp_path / "kit")
        assert enzyme_db.check_enzyme_health()["ready"] is True
        assert ecn.open_installed().status("1.1.1.5").kind == "transferred" and root.is_dir()


# --------------------------------------------------------------------------------------------------------------------
# The annotators that carry ECs declare it, and the vocabulary agrees

class TestTheAnnotatorsThatCarryEcs:
    def test_the_six_sources_declare_where_their_ecs_are_and_require_the_tool(self) -> None:
        from funsuite_bgc_np.bgc_annotate import ANNOTATORS

        declared = {name: dict(cls.ec_fields) for name, cls in ANNOTATORS.items() if cls.ec_fields}
        assert declared == {
            "eggnog_mapper": {"ec_number": ("feature_id",)},
            "dbcan": {"cazy_subfamily": ("qualifiers.ec",)},
            "cupp": {"cupp_group": ("qualifiers.ec_best", "qualifiers.ec_full")},
            "reference_homology": {"ref_hit": ("qualifiers.ec",)},
            "kofamscan": {"kegg_ko": ("qualifiers.ec_from_definition",)},  # T492: the EC numbers of an assigned KO's definition
            "ec_predictor_hitec": {"ec_prediction": ("feature_id",)},  # T474: HIT-EC's rows, each one EC (complete or partial)
        }
        assert all("enzyme" in ANNOTATORS[name].required_tools for name in declared)

    def test_an_annotator_that_declares_ecs_without_requiring_the_tool_is_not_registered(self) -> None:
        from funsuite_bgc_np.bgc_annotate import annotator as base

        for tools, ec_fields, message in (
            ((), {"ref_hit": ("qualifiers.ec",)}, "must require the 'enzyme' tool"),
            (("enzyme",), {"not_a_feature": ("feature_id",)}, "no feature type of the vocabulary"),
            (("enzyme",), {"ref_hit": ("feature_label",)}, "neither 'feature_id' nor"),
        ):
            cls = type("Bad", (base.Annotator,), {"name": "tcdb", "tool": "x", "required_tools": tools, "ec_fields": ec_fields, "describe": lambda self, c: None, "annotate": lambda self, p, w, c: {}})
            saved = dict(base.ANNOTATORS)
            base.ANNOTATORS.pop("tcdb")
            try:
                with pytest.raises(ValueError, match=message):
                    base.register_annotator(cls)
            finally:
                base.ANNOTATORS.clear()
                base.ANNOTATORS.update(saved)

    def test_the_pre_flight_of_a_run_lists_the_tool_once(self) -> None:
        from funsuite_bgc_np.setup_tools import required_tools_for_step

        tools = required_tools_for_step("bgc_annotate", annotators=["eggnog_mapper", "dbcan", "reference_homology"])
        assert tools == ["refhits", "enzyme", "taxdump", "curated_bgc", "eggnog", "go", "dbcan"]  # the vocabulary's order, the tool once (eggnog_mapper also requires go, T483; reference_homology the curated FunBGCs table, T598)
        assert required_tools_for_step("bgc_annotate", annotators=["antismash_harvest", "context_ingest"]) == []


# --------------------------------------------------------------------------------------------------------------------
# The installed release (needs `funsuite setup --tools enzyme`)

@pytest.mark.integration
def test_the_installed_release_normalises_and_names(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reads the files ``funsuite setup --tools enzyme`` installed (``FUNSUITE_ENZYME_DIR`` or ``third_party/enzyme``)."""
    health = enzyme_db.check_enzyme_health()
    if not health["ready"]:
        pytest.skip("the ENZYME nomenclature is not installed: run 'funsuite setup --tools enzyme' (or set FUNSUITE_ENZYME_DIR)")
    n = ecn.open_installed()
    manifest = ecn.installed_manifest()
    assert (n.release, n.release_label) == (enzyme_db.RELEASE, enzyme_db.RELEASE_LABEL)
    assert {**n.counts(), "entries": len(n), "classes": n.class_count} == manifest["counts"]
    # the card's check
    assert n.accepted_name("2.3.1.161") == "lovastatin nonaketide synthase"
    assert n.status("2.3.1.161") == EcStatus("active")
    # one EC of each case of the release the pins describe
    assert n.normalise("1.1.1.32") == ("1.1.1.1", "transferred")
    assert n.normalise("1.1.1.5") == (None, "ambiguous_transfer") and n.status("1.1.1.5").targets == ("1.1.1.303", "1.1.1.304")
    assert n.normalise("1.1.1.74") == (None, "deleted")
    assert n.status("3.5.1.n3").kind == "preliminary" and n.accepted_name("3.5.1.n3")
    assert n.normalise("3.2.1.-") == ("3.2.1.-", "partial") and n.normalise("2.4.1.0") == (None, "unknown")
    # what the release of 04-Nov-2026 changed against 02-Sep-2026 (T751): a new active EC, a deleted one and a renamed one
    assert n.normalise("1.1.1.446") == ("1.1.1.446", "active") and n.accepted_name("1.1.1.446") == "L-cysteinolate dehydrogenase"
    assert n.normalise("2.1.1.55") == (None, "deleted")
    assert n.accepted_name("1.1.1.316") == "L-galactose 1-dehydrogenase (NAD(+))"
    assert n.class_name("3.2.1.-") == "Glycosidases, i.e. enzymes hydrolyzing O- and S-glycosyl compounds"
    assert ecn.is_ancestor("2.3.-.-", "2.3.1.161") and ecn.parent("2.3.1.161", 3) == "2.3.1.-"
    # every transfer target is in the release, and no chain loops
    assert all(n.status(target).kind != "unknown" for entry in n._entries.values() for target in entry.targets)
    assert all(n.normalise(ec)[1] != "transfer_cycle" for ec, entry in n._entries.items() if entry.kind == "transferred")
