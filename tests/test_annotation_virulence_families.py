"""T680 (board decision 79): the ``virulence_families`` annotator and its curated table.

``docs/bgc_annotate.md`` §32.7. The annotator runs no tool and reads rows other annotators wrote in the same step run, so these tests build those rows
(stand-ins of ``interproscan_ingest`` and ``merops`` that exist in these tests only, a handful of synthetic proteins from the runner's synthetic
tree) and never touch the network: the DOIs are checked for shape here and resolved by ``check_virulence_families.py``, a maintainer script.
"""

from __future__ import annotations

import copy
import csv
import dataclasses
import json
import re
import sys
import urllib.error
from pathlib import Path
from typing import Any

import pytest
import yaml

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import evidence_id_for, vocabulary
from funsuite_bgc_np.bgc_annotate import (
    ANNOTATORS,
    Annotator,
    AnnotatorDescription,
    default_annotator_names,
    load_scope,
    resolve_annotators,
    run_bgc_annotate,
)
from funsuite_bgc_np.bgc_annotate import virulence_family_table as vt
from funsuite_bgc_np.bgc_annotate.virulence_families import SourceRowsMissing, VirulenceFamilies
from funsuite_bgc_np.consolidation.models import AnnotationEvidence, upstream_method
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.resources.virulence import check_virulence_families as checker
from funsuite_bgc_np.setup_tools import required_tools_for_step

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_annotation_reconcile import BGC, ALL_DONE, done, key, run  # noqa: E402
from test_annotation_runner import _parse_common, _table_rows, _WorkflowError, _write_tree  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
PACK = REPO_ROOT / "tests" / "fixtures" / "snapshots"  # snapshots kept with the tests
TABLE_YAML = REPO_ROOT / "src" / "funsuite_bgc_np" / "resources" / "virulence" / "virulence_families.yaml"
SPEC = (REPO_ROOT / "docs" / "bgc_annotate.md").read_text(encoding="utf-8")
DICTIONARY = (REPO_ROOT / "docs" / "data_dictionary.md").read_text(encoding="utf-8")

#: The card's table (T680 "Evidence"): Pfam accession -> (InterPro, protein matches, track). PF11917 is deliberately not an entry.
CARD_TABLE: dict[str, tuple[str, int, str]] = {
    "PF05730": ("IPR008427", 14313, "both"),
    "PF01476": ("IPR018392", 146382, "both"),
    "PF30480": ("IPR063594", 1612, "both"),
    "PF25139": ("IPR057277", 349, "both"),
    "PF00187": ("IPR001002", 12271, "both"),
    "PF01185": ("IPR001338", 5464, "both"),
    "PF06766": ("IPR010636", 1671, "both"),
    "PF08881": ("IPR011058", 4521, "both"),
    "PF12296": ("IPR021054", 3919, "both"),
    "PF11327": ("IPR021476", 3135, "both"),
    "PF07249": ("IPR010829", 2212, "both"),
    "PF09044": ("IPR015131", 916, "both"),
    "PF05630": ("IPR008701", 4672, "plant"),
    "PF08995": ("IPR015087", 39, "plant"),
    "PF14856": ("IPR029226", 1843, "plant"),
    "PF11584": ("IPR021635", 39, "plant"),
    "PF18224": ("IPR041450", 120, "plant"),
    "PF18661": ("IPR040621", 53, "plant"),
    "PF11529": ("IPR021608", 13, "plant"),
    "PF23364": ("IPR057100", 5, "plant"),
    "PF00293": ("IPR000086", 252948, "both"),
}


#: The eleven entries T826 added (the user's decisions of 2026-11-20; InterPro's counts read on 2026-11-20, the DOIs checked against Crossref the same day): accession -> (InterPro entry, protein matches, track).
T826_TABLE = {
    "PF28515": ("IPR059509", 593, "animal"),
    "PF28646": ("IPR062105", 416, "animal"),
    "PF28647": ("IPR062022", 108, "animal"),
    "PF30957": ("IPR063679", 1168, "animal"),
    "PF28613": ("IPR063397", 581, "animal"),
    "PF11001": ("IPR047092", 1751, "animal"),
    "PF06687": ("IPR009571", 8784, "animal"),
    "PF22347": ("IPR055020", 5, "plant"),
    "PF30910": ("IPR063815", 944, "animal"),
    "PF05792": ("IPR008440", 9128, "animal"),
    "PF09729": ("IPR018608", 5402, "both"),
}


#: The four families whose evidence is a phenotype of one member of one species: context only since the review of the table (1.3.0).
ONE_MEMBER_FAMILIES = {"PF06687", "PF30910", "PF05792", "PF09729"}


@pytest.fixture
def registry():
    """The annotator registry, emptied for the test and restored after it: the stand-ins and the annotator under test are the only annotators."""
    saved = dict(ANNOTATORS)
    ANNOTATORS.clear()
    yield ANNOTATORS
    ANNOTATORS.clear()
    ANNOTATORS.update(saved)


@pytest.fixture
def sample(tmp_path: Path) -> Path:
    return _write_tree(tmp_path)


# --------------------------------------------------------------------------- the curated table


def _entry(raw: dict[str, Any], family: str) -> dict[str, Any]:
    return next(item for item in raw["families"] if item["id"] == family)


class TestTheTable:
    def test_every_entry_of_the_card_and_the_two_peptidase_families_and_nothing_else(self):
        table = vt.load_table()
        pfam = {f.id: f for f in table.families if f.source == "domain"}
        assert set(pfam) == set(CARD_TABLE) | set(T826_TABLE) and "PF11917" not in pfam  # the Starship captain's domain keeps its role, no virulence entry
        for accession, (interpro, matches, track) in {**CARD_TABLE, **T826_TABLE}.items():
            family = pfam[accession]
            assert (family.pfam, family.interpro, family.protein_matches, family.track) == (accession, interpro, matches, track), accession
            assert family.protein_matches_read == ("2026-11-04" if accession in CARD_TABLE else "2026-11-20")
        # the eleven families added on 2026-11-20, each with a caveat and a Crossref-checked reference: the six hrmA-associated ones and AvrPiz-t are virulence_associated (the six say what the family
        # does not show), and the four whose evidence is one member of one species are context_only since the review of the table (1.3.0)
        assert all(pfam[a].caveat for a in T826_TABLE)
        assert {a for a in T826_TABLE if pfam[a].klass == "virulence_associated"} == {"PF28515", "PF28646", "PF28647", "PF30957", "PF28613", "PF11001", "PF22347"}
        assert {a for a in T826_TABLE if pfam[a].klass == "context_only"} == ONE_MEMBER_FAMILIES
        for accession in ("PF28515", "PF28646", "PF28647", "PF30957", "PF28613", "PF11001"):
            assert pfam[accession].track == "animal" and "not a demonstrated virulence function of the individual gene" in pfam[accession].caveat
            assert sorted(ref.doi for ref in pfam[accession].references) == ["10.1038/s41564-019-0558-7", "10.1128/mbio.03579-20"]
        assert sorted(ref.doi for ref in pfam["PF09729"].references) == ["10.1073/pnas.0710448105", "10.1094/mpmi-09-13-0281-r"]
        assert [f.id for f in table.families if f.source == "peptidase_family"] == ["S08", "M36"]
        # T681 item 4: the one entry read from localization's rows (the GPI proxy), on the animal track
        [gpi] = [f for f in table.families if f.source == "gpi_proxy"]
        assert (gpi.id, gpi.klass, gpi.track, gpi.pfam, gpi.interpro, gpi.annotator) == ("gpi_anchored_cell_wall", "virulence_associated", "animal", None, None, "localization")
        assert len(table.families) == len(CARD_TABLE) + len(T826_TABLE) + 3 and table.curation_status == "reviewed" and table.version == "1.3.0"
        counts = {klass: sum(1 for f in table.families if f.klass == klass) for klass in vt.FAMILY_CLASSES}
        assert counts == {"effector_specific": 9, "virulence_associated": 15, "context_only": 11}
        assert all(f.protein_matches is None for f in table.families if f.source == "peptidase_family")  # not InterPro entries

    def test_the_pack_s_measured_table_is_the_table_s_counts(self):
        with (PACK / "effector_pfam_entries.tsv").open(encoding="utf-8", newline="") as handle:
            measured = {row["pfam"]: row for row in csv.DictReader(handle, delimiter="\t")}
        by_id = {f.id: f for f in vt.load_table().families}
        assert set(by_id) - {"S08", "M36", "gpi_anchored_cell_wall"} - set(T826_TABLE) == set(measured) - {"PF11917"}
        for accession, row in measured.items():
            if accession == "PF11917":
                continue
            assert (by_id[accession].interpro, by_id[accession].protein_matches) == (row["interpro"], int(row["protein_matches"])), accession

    def test_the_classes_the_card_and_the_review_name(self):
        by_id = {f.id: f for f in vt.load_table().families}
        for accession in ("PF11584", "PF14856", "PF18661", "PF11529", "PF23364", "PF18224", "PF08995", "PF30480", "PF25139"):
            assert by_id[accession].klass == "effector_specific", accession  # ToxA, Hce2; Pfam's own effector entries
        # KP4: the documented activity is antifungal (the target is another fungus), so the family is virulence-associated at most and never E2
        for accession in ("PF05730", "PF07249", "PF11327", "PF05630", "PF09044", "S08", "M36"):
            assert by_id[accession].klass == "virulence_associated", accession
        assert "antifungal" in by_id["PF09044"].caveat and "not a host" in by_id["PF09044"].caveat
        # HsbA (both cited phenotypes move the wrong way) and CVNH (no deletion phenotype) are context, as are the four families of one member of one species
        for accession in ("PF12296", "PF08881", *sorted(ONE_MEMBER_FAMILIES)):
            assert by_id[accession].klass == "context_only" and by_id[accession].caveat.startswith("Context only. "), accession
        assert "raised virulence" in by_id["PF12296"].caveat and "no gene-deletion virulence phenotype" in by_id["PF08881"].caveat
        # NUDIX, bare LysM, bare chitin-binding and the two hydrophobin families: the general cell-surface coat of filamentous fungi, whose cited
        # studies document single genes of single pathogens, so a family match is context and the gene keeps the other_cellular role of its class.
        for accession in ("PF00293", "PF01476", "PF00187", "PF01185", "PF06766"):
            assert by_id[accession].klass == "context_only", accession
        for accession in ("PF01185", "PF06766"):
            assert by_id[accession].caveat.startswith("Context, not support") and "other_cellular" in by_id[accession].caveat, accession
        assert by_id["S08"].track == by_id["M36"].track == "both" and by_id["PF11584"].track == "plant"

    def test_no_entry_without_a_reference_and_every_doi_is_well_formed_and_says_what_it_supports(self):
        for family in vt.load_table().families:
            assert family.references, family.id
            assert len({reference.doi for reference in family.references}) == len(family.references), family.id
            for reference in family.references:
                assert vt.DOI_PATTERN.match(reference.doi), (family.id, reference.doi)
                assert reference.supports.strip() and reference.title.strip() and reference.first_author and 1990 <= reference.year <= 2026

    def test_the_caveats_the_review_asks_to_encode_are_encoded(self):
        by_id = {f.id: f for f in vt.load_table().families}
        assert "non-effector" in by_id["PF01476"].caveat and "252,948" in by_id["PF00293"].caveat and "membrane" in by_id["PF05730"].caveat
        assert "5 matches" in by_id["PF23364"].caveat and "kexin" in by_id["S08"].caveat
        # no caveat says who may decide what, and none names a file kept outside the repository
        text = TABLE_YAML.read_text(encoding="utf-8")
        assert "The PI" not in text and "effector_review" not in text and "docs/remediation" not in text

    def _raw(self) -> dict[str, Any]:
        return copy.deepcopy(yaml.safe_load(TABLE_YAML.read_text(encoding="utf-8")))

    def test_the_file_parses_and_the_checks_hold(self):
        assert vt.parse_table(self._raw()).families == vt.load_table().families

    @pytest.mark.parametrize(
        ("mutate", "says"),
        [
            (lambda raw: raw["families"][0].update(references=[]), "no entry without a reference"),
            (lambda raw: raw["families"][0]["references"][0].update(doi="doi:10.1234/x"), "is not well formed"),
            (lambda raw: raw["families"][0]["references"][0].update(supports=" "), "says what it supports"),
            (lambda raw: raw["families"][0].update(**{"class": "effector"}), "class 'effector' is one of"),
            (lambda raw: raw["families"][0].update(track="fungi"), "track 'fungi' is one of"),
            (lambda raw: raw["families"][0].update(source="gene"), "source 'gene' is one of"),
            (lambda raw: raw["families"][1].update(id=raw["families"][0]["id"], pfam=raw["families"][0]["id"]), "listed twice"),
            (lambda raw: raw["families"][0].update(pfam=None), "a domain entry's id is its Pfam accession"),
            (lambda raw: raw["families"][0].update(interpro="IPR12"), "InterPro accession"),
            (lambda raw: raw["families"][0].update(protein_matches_read=None), "given together"),
            (lambda raw: raw["families"][0].update(protein_matches=None, protein_matches_read=None), "records its protein-match count"),
            (lambda raw: raw["families"][0].update(surprise=1), "keys"),
            (lambda raw: _entry(raw, "S08").update(pfam="PF05730"), "only a domain entry has Pfam"),
            (lambda raw: _entry(raw, "S08").update(id="subtilisin", subfamily=None), "is not a peptidase_family id"),
            (lambda raw: _entry(raw, "S08").update(subfamily="S09A"), "is not a subfamily of S08"),
            (lambda raw: _entry(raw, "S08").update(subfamily="S08"), "is not a subfamily of S08"),
            (lambda raw: _entry(raw, "S08").update(subfamily="subtilisin"), "is not a subfamily of S08"),
            (lambda raw: raw["families"][0].update(subfamily="S08A"), "only a peptidase_family entry is restricted to a subfamily"),
            (lambda raw: raw.update(curation_status="approved"), "curation_status"),
            (lambda raw: raw["classes"].pop("context_only"), "exactly the three classes"),
        ],
    )
    def test_each_check_fails_on_its_own_mutant(self, mutate, says):
        raw = self._raw()
        mutate(raw)
        with pytest.raises(vt.VirulenceTableError, match=re.escape(says) if "(" in says else says):
            vt.parse_table(raw)

    def test_the_table_is_package_data_read_without_the_network(self):
        text = vt.table_text()
        assert text.startswith("# The curated effector- and virulence-associated families") and "curation_status: reviewed" in text
        assert vt.table_sha256() == vt.load_table().sha256 and len(vt.table_sha256()) == 64


# --------------------------------------------------------------------------- the level rule


class TestTheLevelRule:
    @pytest.mark.parametrize(
        ("klass", "secretion", "level"),
        [
            ("effector_specific", "classical", "E2"),
            ("effector_specific", None, "E3"),
            ("effector_specific", "not_secreted", "E3"),
            ("effector_specific", "sp_retained", "E3"),
            ("effector_specific", "topology_not_assessed", "E3"),
            ("virulence_associated", "classical", "E3"),
            ("virulence_associated", None, "E3"),
            ("context_only", "classical", "E5"),
            ("context_only", None, "E5"),
        ],
    )
    def test_the_cards_rule(self, klass, secretion, level):
        assert vt.family_level(klass, secretion) == level

    def test_an_unknown_class_is_refused(self):
        with pytest.raises(ValueError, match="unknown family class 'effector'"):
            vt.family_level("effector", None)

    def test_a_source_hint_below_e3_caps_it_and_a_strong_one_caps_nothing(self):
        assert vt.apply_ceiling("E2", ["E3"]) == "E2"  # the secretion rule alone raises above the source's E3
        assert vt.apply_ceiling("E3", ["E4"]) == "E4" and vt.apply_ceiling("E2", ["E4", "E5"]) == "E4"
        assert vt.apply_ceiling("E3", ["E4", "E3"]) == "E3"  # the strongest source row counts
        assert vt.apply_ceiling("E5", ["E3"]) == "E5" and vt.apply_ceiling("E3", []) == "E3"

    def test_the_host_gate_is_the_foundation_s_wording(self):
        assert vt.track_allowed("both", "unknown") and not vt.track_allowed("plant", "unknown") and vt.track_allowed("plant", "plant")
        assert vt.track_allowed("plant", "both") and not vt.track_allowed("plant", "animal") and vt.track_allowed("animal", "both")
        assert vt.track_gate_reason("both", "unknown") is None and vt.track_gate_reason("plant", "both") is None
        assert vt.track_gate_reason("plant", "unknown").startswith("host context undeclared (funsuite bgc-annotate --host-context")
        assert vt.track_gate_reason("plant", "animal") == "host context is animal; the plant-track family set does not occur in this input"
        assert vt.track_gate_reason("animal", "plant") == "host context is plant; the animal-track family set does not occur in this input"


# --------------------------------------------------------------------------- the rows


def domain(accession: str, start: int = 10, end: int = 90, *, member: str = "Pfam", interpro: str | None = None, level_hint: str = "E3") -> dict[str, Any]:
    """A ``domain`` row as ``interproscan_ingest`` writes it (the fields of ROW_FIELDS)."""
    qualifiers: dict[str, Any] = {"member": member}
    if interpro:
        qualifiers["interpro"] = interpro
    return {
        "tool": "InterProScan",
        "tool_version": "6.0.3.0",
        "method": upstream_method("InterProScan", "6.0.3.0"),
        "db_name": member,
        "db_version": "38.2",
        "feature_type": "domain",
        "feature_id": accession,
        "feature_label": None,
        "q_start": start,
        "q_end": end,
        "evidence_class": "sequence_model_match",
        "level_hint": level_hint,
        "qualifiers": qualifiers,
    }


def peptidase(family: str, *, homologue: bool = False, inhibitor: bool = False, t_coverage: float = 0.9, subfamily: str | None = None) -> dict[str, Any]:
    """A ``peptidase_family`` row as ``merops`` writes it."""
    return {
        "tool": "diamond",
        "tool_version": "2.1.9",
        "method": upstream_method("diamond", "2.1.9"),
        "db_name": "MEROPS",
        "db_version": "12.5",
        "feature_type": "peptidase_family",
        "feature_id": family,
        "feature_label": family,
        "q_start": 20,
        "q_end": 300,
        "score": 250.0,
        "score_kind": "bitscore",
        "evalue": 1e-40,
        "identity": 0.6,
        "q_coverage": 0.8,
        "t_coverage": t_coverage,
        "evidence_class": "sequence_similarity",
        "level_hint": "E4" if homologue else "E3",
        "qualifiers": {"inhibitor": inhibitor, "non_peptidase_homologue": homologue, "family": family, "subfamily": subfamily, "merops_id": f"{family}.001"},
    }


def rows_read(**by_annotator: list[dict[str, Any]]) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """``AnnotatorContext.rows`` for one protein, ``"P1"``."""
    return {annotator: {"P1": rows} for annotator, rows in by_annotator.items()}


def hits_of(rows: dict[str, dict[str, list[dict[str, Any]]]]) -> list[vt.FamilyHit]:
    return vt.protein_hits(vt.FamilyIndex.of(vt.load_table().families), rows, "P1")


def row_of(hit: vt.FamilyHit, *, host: str = "both") -> dict[str, Any]:
    return vt.family_row(hit, "P1", tool_version="0.2.0", db_version=vt.load_table().version, host_context=host)


class TestTheRows:
    def test_cfem_is_virulence_associated_at_e3_and_names_its_source_row(self):
        source = domain("PF05730", 12, 88)
        [hit] = hits_of(rows_read(interproscan_ingest=[source]))
        row = row_of(hit)
        assert (row["feature_type"], row["feature_id"], row["feature_label"], row["tool"], row["method"]) == (
            "virulence_family", "PF05730", "CFEM domain", "funsuite", "funsuite-heuristic:virulence-families",
        )
        assert (row["q_start"], row["q_end"], row["level_hint"], row["evidence_class"]) == (12, 88, "E3", "sequence_model_match")
        q = row["qualifiers"]
        assert (q["family_class"], q["track"], q["source_feature_type"], q["source_annotator"]) == ("virulence_associated", "both", "domain", "interproscan_ingest")
        assert q["source_evidence_ids"] == [evidence_id_for(annotator="interproscan_ingest", subject="P1", feature_type="domain", feature_id="PF05730", q_start=12, q_end=88, tool_version="6.0.3.0", db_version="38.2")]
        assert (q["pfam"], q["interpro"], q["level_without_secretion"], q["level_if_classically_secreted"]) == ("PF05730", "IPR008427", "E3", "E3")
        assert q["secretion_class_read"] is False and "reconciliation output" in q["secretion_note"] and "10.1186/s12915-022-01254-x" in q["references"]
        assert "membrane proteins" in q["caveat"]

    def test_toxa_is_e3_without_the_secretion_class_and_carries_the_e2_it_gets_when_classical(self):
        [hit] = hits_of(rows_read(interproscan_ingest=[domain("PF11584")]))
        row = row_of(hit)
        assert row["level_hint"] == "E3" and row["qualifiers"]["level_if_classically_secreted"] == "E2"
        assert row["qualifiers"]["family_class"] == "effector_specific" and row["qualifiers"]["track"] == "plant"
        # the one rule, read by the gene's own class: this is what P19 (T686) applies
        assert [vt.family_level(row["qualifiers"]["family_class"], c) for c in (None, "classical", "not_secreted")] == ["E3", "E2", "E3"]

    def test_nudix_is_context_only_at_e5_whatever_the_secretion(self):
        [hit] = hits_of(rows_read(interproscan_ingest=[domain("PF00293")]))
        row = row_of(hit)
        assert row["level_hint"] == "E5" and row["qualifiers"]["level_if_classically_secreted"] == "E5" and row["qualifiers"]["family_class"] == "context_only"

    def test_a_pfam_row_and_another_member_s_row_of_the_same_interpro_entry_are_one_family_row_with_both_sources(self):
        rows = [domain("PF05730", 12, 88), domain("PS51050", 10, 92, member="PROSITE profiles", interpro="IPR008427")]
        [hit] = hits_of(rows_read(interproscan_ingest=rows))
        q = row_of(hit)["qualifiers"]
        assert len(q["source_evidence_ids"]) == 2 and q["source_members"] == ["PROSITE profiles", "Pfam"] and q["source_feature_ids"] == ["PF05730", "PS51050"]
        row = row_of(hit)
        assert (row["q_start"], row["q_end"]) == (10, 92) and q["source_row_count"] == 2 and q["locations"] == [[10, 92], [12, 88]]

    def test_a_repeated_domain_is_one_row_over_its_span(self):
        rows = [domain("PF01476", 30, 70), domain("PF01476", 120, 160), domain("PF01476", 200, 240)]
        [hit] = hits_of(rows_read(interproscan_ingest=rows))
        row = row_of(hit)
        assert (row["feature_id"], row["q_start"], row["q_end"], row["qualifiers"]["source_row_count"]) == ("PF01476", 30, 240, 3)

    def test_a_row_that_is_no_pfam_row_does_not_match_by_accession_and_an_unlisted_family_matches_nothing(self):
        assert hits_of(rows_read(interproscan_ingest=[domain("PF05730", member="SMART")])) == []  # an accession of another member is not a Pfam call
        assert hits_of(rows_read(interproscan_ingest=[domain("PF00067"), domain("PF11917")])) == []  # P450 and the Starship captain's domain: no virulence entry
        assert hits_of(rows_read(interproscan_ingest=[], merops=[], dbcan=[])) == []

    def test_a_small_secreted_cysteine_rich_protein_with_no_listed_family_gets_no_row(self):
        # no size, cysteine or secretion rule exists (T677 D3, review 11.5 item 4): only a listed family gives a row
        rows = [domain("PF99999", 1, 80), {**domain("SignalP_EUK", 1, 22, member="SignalP"), "feature_type": "signal_peptide"}]
        assert hits_of(rows_read(interproscan_ingest=rows)) == []

    def test_the_peptidase_families_by_id_but_not_a_non_peptidase_homologue_or_an_inhibitor(self):
        [s08] = hits_of(rows_read(merops=[peptidase("S08", subfamily="S08A")]))
        row = row_of(s08)
        assert (row["feature_id"], row["feature_label"], row["level_hint"], row["qualifiers"]["family_class"]) == ("S08", "MEROPS subfamily S08A (subtilisins)", "E3", "virulence_associated")
        assert (row["qualifiers"]["source_annotator"], row["qualifiers"]["merops"], row["qualifiers"]["source_subfamily"]) == ("merops", "S08", "S08A")
        assert row["qualifiers"]["merops_subfamily"] == "S08A" and row["qualifiers"]["rule_version"] == vt.RULE_VERSION == "2"
        assert row["qualifiers"]["source_evidence_ids"][0] == evidence_id_for(
            annotator="merops", subject="P1", feature_type="peptidase_family", feature_id="S08", q_start=20, q_end=300, tool_version="2.1.9", db_version="12.5"
        )
        assert [h.family.id for h in hits_of(rows_read(merops=[peptidase("M36")]))] == ["M36"]
        assert hits_of(rows_read(merops=[peptidase("S08", subfamily="S08A", homologue=True)])) == []  # the X.9nn defect the review names (T477)
        assert hits_of(rows_read(merops=[peptidase("S08", subfamily="S08A", inhibitor=True)])) == []
        assert hits_of(rows_read(merops=[peptidase("S01")])) == []  # a family the table does not list

    def test_the_s08_entry_is_the_subtilisin_subfamily_so_a_kexin_has_no_row(self):
        """The cited studies are about the secreted subtilisins (MEROPS subfamily S08A). A kexin is S08B, a housekeeping peptidase of the secretory
        pathway, and a hit to which MEROPS gives no subfamily cannot be shown to be a subtilisin: neither has a row, and an entry with no subfamily
        (M36) is read from every hit of its family."""
        table = vt.load_table()
        by_id = {f.id: f for f in table.families}
        assert (by_id["S08"].subfamily, by_id["M36"].subfamily) == ("S08A", None)
        assert by_id["S08"].accessions() == {"merops": "S08", "merops_subfamily": "S08A"} and by_id["M36"].accessions() == {"merops": "M36"}
        assert hits_of(rows_read(merops=[peptidase("S08", subfamily="S08B")])) == []  # the kexin KEX2
        assert hits_of(rows_read(merops=[peptidase("S08")])) == []  # MEROPS gives the hit no subfamily
        # a protein with a subtilisin hit and a kexin hit: the row rests on the subtilisin hit alone
        subtilisin, kexin = peptidase("S08", subfamily="S08A"), {**peptidase("S08", subfamily="S08B"), "q_start": 400, "q_end": 700}
        [hit] = hits_of(rows_read(merops=[kexin, subtilisin]))
        row = row_of(hit)
        assert hit.rows == (subtilisin,) and (row["q_start"], row["q_end"], row["qualifiers"]["source_row_count"]) == (20, 300, 1)
        assert [h.family.id for h in hits_of(rows_read(merops=[peptidase("M36"), peptidase("M36", subfamily="M36A")]))] == ["M36"]
        # the same rows against the same entry without its restriction: the kexin would have a row (what the restriction removes)
        whole = vt.FamilyIndex.of([dataclasses.replace(f, subfamily=None) for f in table.families])
        assert [h.family.id for h in vt.protein_hits(whole, rows_read(merops=[peptidase("S08", subfamily="S08B")]), "P1")] == ["S08"]

    def test_a_meops_hit_under_the_unit_coverage_floor_is_capped_at_e4_as_reconciliation_does(self):
        floor = TOOL_DEFAULTS["bgc_annotate"]["reconcile_merops_min_unit_coverage"]
        [hit] = hits_of(rows_read(merops=[peptidase("S08", subfamily="S08A", t_coverage=floor - 0.01)]))
        row = row_of(hit)
        assert row["level_hint"] == "E4" and row["qualifiers"]["level_if_classically_secreted"] == "E4" and row["qualifiers"]["level_cap"][0].startswith("the MEROPS hit covers under")
        [at] = hits_of(rows_read(merops=[peptidase("S08", subfamily="S08A", t_coverage=floor)]))
        assert row_of(at)["level_hint"] == "E3" and "level_cap" not in row_of(at)["qualifiers"]

    def test_a_source_hint_below_e3_caps_the_row(self):
        [hit] = hits_of(rows_read(interproscan_ingest=[domain("PF05730", level_hint="E4")]))
        row = row_of(hit)
        assert row["level_hint"] == "E4"
        [strong] = hits_of(rows_read(interproscan_ingest=[domain("PF05730", level_hint="E4"), domain("PF05730", 100, 160)]))
        assert row_of(strong)["level_hint"] == "E3"

    def test_cazy_rows_are_read_by_family_id_when_the_table_lists_one(self):
        raw = yaml.safe_load(TABLE_YAML.read_text(encoding="utf-8"))
        raw["families"].append(
            {
                "id": "PL1", "source": "cazy_family", "name": "Pectate lyase family 1", "track": "plant", "class": "virulence_associated",
                "references": [{"doi": "10.1000/test", "first_author": "A", "year": 2000, "title": "T", "journal": "J", "supports": "s"}],
            }
        )
        table = vt.parse_table(raw)
        cazy = {"feature_type": "cazy_family", "feature_id": "PL1", "tool": "run_dbcan", "tool_version": "5.2.9", "db_version": "v14", "q_start": None, "q_end": None, "level_hint": "E3", "qualifiers": {}}
        [hit] = vt.protein_hits(vt.FamilyIndex.of(table.families), {"dbcan": {"P1": [cazy]}}, "P1")
        row = row_of(hit)
        assert (row["feature_id"], row["q_start"], row["q_end"], row["qualifiers"]["cazy"], row["qualifiers"]["source_annotator"]) == ("PL1", None, None, "PL1", "dbcan")
        assert "dbcan" in table.sources() and "dbcan" in VirulenceFamilies.reads_rows

    def test_hits_come_in_the_tables_order(self):
        rows = [domain("PF00293"), domain("PF11584"), domain("PF05730")]
        assert [h.family.id for h in hits_of(rows_read(interproscan_ingest=rows))] == ["PF11584", "PF05730", "PF00293"]

    def test_every_row_validates_against_the_contract(self):
        for source in (domain("PF05730"), domain("PF11584"), domain("PF00293")):
            [hit] = hits_of(rows_read(interproscan_ingest=[source]))
            AnnotationEvidence.create(**row_of(hit), locus_tag="G1", bgc_ids=["BGC_1"], seq_key=key("G1"), annotator=vt.ANNOTATOR)


# --------------------------------------------------------------------------- reconciliation: the axis sits beside the role


def vt_axis_roles() -> frozenset[str]:
    from funsuite_bgc_np.bgc_annotate import reconcile as rc

    return rc.load_resources().virulence.move_from_roles


class TestTheRowsChangeNoRoleOrLevel:
    @pytest.mark.parametrize("source", [domain("PF05730"), domain("PF11584"), domain("PF00293"), peptidase("S08", subfamily="S08A"), peptidase("M36")])
    def test_a_gene_with_the_rows_has_the_role_level_flags_and_conflicts_of_a_gene_without_them(self, source):
        feature = source["feature_type"]
        annotator = "interproscan_ingest" if feature == "domain" else "merops"
        # the source row as the contract writes it, and the family row made from it
        base = AnnotationEvidence.create(**source, locus_tag="G1", bgc_ids=[BGC], seq_key=key("G1"), annotator=annotator)
        raw = {"interproscan_ingest": {"P1": [source]}} if feature == "domain" else {"merops": {"P1": [source]}}
        [hit] = vt.protein_hits(vt.FamilyIndex.of(vt.load_table().families), raw, "P1")
        family = AnnotationEvidence.create(**row_of(hit), locus_tag="G1", bgc_ids=[BGC], seq_key=key("G1"), annotator=vt.ANNOTATOR)
        without = run([base], tool_runs=ALL_DONE).genes[0]
        with_rows = run([base, family], tool_runs=[*ALL_DONE, done("virulence_families")]).genes[0]
        # T826 (the user's decision of 2026-11-20): the rows change no level, flag, conflict or class; the role changes only to `virulence`, from a role P19's role_move lists, and only for a family that makes
        # a claim (a context_only family, NUDIX, makes none)
        assert (with_rows.level, with_rows.flags, with_rows.conflicts, with_rows.protein_class) == (without.level, without.flags, without.conflicts, without.protein_class)
        listed = without.role in vt_axis_roles()
        if source["feature_id"] == "PF00293":
            assert with_rows.role == without.role
        else:
            assert with_rows.role == ("virulence" if listed else without.role)

    def test_the_type_is_in_the_guard_list_and_no_class_of_the_map_names_it(self):
        from funsuite_bgc_np.bgc_annotate import reconcile as rc

        res = rc.load_resources()
        assert vt.FEATURE_TYPE in res.policies["never_informs_level"]["feature_types"]
        assert vt.FEATURE_TYPE not in (REPO_ROOT / "src" / "funsuite_bgc_np" / "resources" / "annotation_class_map.yaml").read_text(encoding="utf-8")


# --------------------------------------------------------------------------- the annotator in a step run


class StandIn(Annotator):
    """A stand-in of ``interproscan_ingest`` / ``merops`` (their ids, in tests only): the rows of ``by_translation`` for each protein."""

    tool = "standin"
    by_translation: dict[str, list[dict[str, Any]]] = {}

    def describe(self, context):
        return AnnotatorDescription(tool_version="1.0", version_source="pinned", parameters={"rows": json.dumps(self.by_translation, sort_keys=True)})

    def annotate(self, proteins, workdir, context):
        return {p.seq_key: [copy.deepcopy(r) for r in self.by_translation.get(p.translation, [])] for p in proteins}


def stand_in(name: str, by_translation: dict[str, list[dict[str, Any]]]) -> Annotator:
    return type(name, (StandIn,), {"name": name, "by_translation": by_translation})()


#: MKLP is the protein of TST_0001 and TST_0003, MAW of TST_0002, MWWH of TST_0005 (the runner's synthetic tree).
DOMAINS = {
    "MKLP": [domain("PF05730", 12, 88), domain("PF11584", 100, 160), domain("PF00293", 170, 230)],
    "MAW": [domain("PF05730", 12, 88), domain("PS51050", 10, 92, member="PROSITE profiles", interpro="IPR008427")],
    "MWWH": [domain("PF00067", 5, 400)],
}
PEPTIDASES = {"MWWH": [peptidase("S08", subfamily="S08A")], "MAW": [peptidase("M36", homologue=True)]}


def virulence_run(sample: Path, registry, *, host: str | None = None, domains=None, peptidases=None, with_merops: bool = True, with_ips: bool = True):
    annotators: list[Annotator] = []
    if with_ips:
        annotators.append(stand_in("interproscan_ingest", domains if domains is not None else DOMAINS))
    if with_merops:
        annotators.append(stand_in("merops", peptidases if peptidases is not None else PEPTIDASES))
    annotators.append(VirulenceFamilies())
    for annotator in annotators:
        registry[annotator.name] = type(annotator)
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    kwargs = {} if host is None else {"host_context": host}
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, annotators, cpus=2, **kwargs)


def runs_of(report, annotator: str = "virulence_families"):
    return {run.tool: run for run in report.tool_runs if run.annotator == annotator}


class TestTheAnnotatorInAStepRun:
    def test_under_the_default_host_context_the_host_agnostic_families_are_written_and_the_plant_track_says_why_not(self, sample, registry):
        report = virulence_run(sample, registry)
        assert report.metadata["host_context"] == "unknown"
        rows = _table_rows(sample, "virulence_families")
        by_gene = {(r["locus_tag"], r["feature_id"]): r for r in rows}
        # CFEM (both) and NUDIX (both) written; ToxA (plant) is not
        assert set(by_gene) == {
            ("TST_0001", "PF05730"), ("TST_0003", "PF05730"), ("TST_0001", "PF00293"), ("TST_0003", "PF00293"),
            ("TST_0002", "PF05730"), ("TST_0005", "S08"),
        }
        assert by_gene["TST_0001", "PF05730"]["level_hint"] == "E3" and by_gene["TST_0001", "PF00293"]["level_hint"] == "E5"
        assert by_gene["TST_0005", "S08"]["qualifiers"]["source_subfamily"] == "S08A"
        # the PROSITE profile and the Pfam row of MAW are one family row with both sources
        assert len(by_gene["TST_0002", "PF05730"]["qualifiers"]["source_evidence_ids"]) == 2
        runs = runs_of(report)
        assert runs["funsuite"].status == "done" and runs["funsuite"].keys_with_rows == 3
        plant = runs["funsuite (plant track)"]
        assert plant.status == "not_requested" and plant.reason.startswith("host context undeclared (") and "--host-context" in plant.reason
        assert runs["funsuite (animal track)"].reason.startswith("host context undeclared (")  # T681: the GPI entry is the animal track's
        assert set(runs) == {"funsuite", "funsuite (plant track)", "funsuite (animal track)", "funsuite (gpi_proxy rows)"}  # these tests run no localization

    def test_a_plant_host_adds_the_plant_track_and_the_record_of_the_gate_goes(self, sample, registry):
        report = virulence_run(sample, registry, host="plant")
        by_gene = {(r["locus_tag"], r["feature_id"]): r for r in _table_rows(sample, "virulence_families")}
        toxa = by_gene["TST_0001", "PF11584"]
        assert toxa["level_hint"] == "E3" and toxa["qualifiers"]["level_if_classically_secreted"] == "E2" and toxa["qualifiers"]["host_context"] == "plant"
        assert set(runs_of(report)) == {"funsuite", "funsuite (animal track)", "funsuite (gpi_proxy rows)"} and report.metadata["host_context"] == "plant"

    def test_both_hosts_read_every_track_and_an_animal_host_says_the_plant_track_does_not_occur(self, sample, registry):
        report = virulence_run(sample, registry, host="both")
        assert ("TST_0001", "PF11584") in {(r["locus_tag"], r["feature_id"]) for r in _table_rows(sample, "virulence_families")}
        assert set(runs_of(report)) == {"funsuite", "funsuite (gpi_proxy rows)"}  # no localization in these tests: the GPI entry's source did not run
        report = virulence_run(sample, registry, host="animal")
        assert ("TST_0001", "PF11584") not in {(r["locus_tag"], r["feature_id"]) for r in _table_rows(sample, "virulence_families")}
        plant = runs_of(report)["funsuite (plant track)"]
        assert plant.status == "not_requested" and plant.reason == "host context is animal; the plant-track family set does not occur in this input"

    def test_without_interproscan_s_rows_the_annotator_fails_loudly_and_never_reports_no_hit(self, sample, registry):
        report = virulence_run(sample, registry, with_ips=False)
        run_ = runs_of(report)["funsuite"]
        assert run_.status == "failed" and "list interproscan_ingest too" in run_.reason and SourceRowsMissing.__name__ in run_.reason
        assert not (sample / step_reports.bgc_annotate_evidence_table("virulence_families")).exists()

    def test_without_merops_the_peptidase_part_is_a_not_requested_tool_run_not_an_absence(self, sample, registry):
        report = virulence_run(sample, registry, with_merops=False)
        runs = runs_of(report)
        part = runs["funsuite (peptidase_family rows)"]
        assert part.status == "not_requested" and part.reason == "merops did not finish in this BGC Annotate run, so its peptidase_family rows were not read"
        assert runs["funsuite"].status == "done"
        assert "S08" not in {r["feature_id"] for r in _table_rows(sample, "virulence_families")}
        summary = report.metadata["annotator_summaries"]["virulence_families"]
        assert summary["sources"]["merops"]["read"] is False and summary["not_read"]

    def test_the_summary_counts_what_it_found_and_says_the_secretion_class_is_not_read(self, sample, registry):
        report = virulence_run(sample, registry, host="plant")
        summary = report.metadata["annotator_summaries"]["virulence_families"]
        assert summary["table"]["version"] == vt.load_table().version and summary["table"]["curation_status"] == "reviewed"
        assert summary["families"] == {"PF00293": 1, "PF05730": 2, "PF11584": 1, "S08": 1}
        assert summary["by_class"] == {"context_only": 1, "effector_specific": 1, "virulence_associated": 3}
        assert summary["proteins_with_family"] == 3 and summary["genes_with_family"] == 4  # MKLP is two genes
        assert summary["tracks"] == {
            "plant": "evaluated",
            "animal": "host context is plant; the animal-track family set does not occur in this input",
            "both": "evaluated",
        } and "reconciliation output" in summary["secretion"]
        assert summary["rule_version"] == vt.RULE_VERSION and summary["level_rule"] == vt.LEVEL_RULE

    def test_the_cache_serves_a_rerun_and_the_host_the_table_and_the_source_rows_are_in_its_key(self, sample, registry, monkeypatch):
        first = virulence_run(sample, registry)
        assert first.metadata["cache"]["virulence_families"]["chunks_run"] == 1
        again = virulence_run(sample, registry)
        assert again.metadata["cache"]["virulence_families"]["chunks_run"] == 0
        assert virulence_run(sample, registry, host="plant").metadata["cache"]["virulence_families"]["chunks_run"] == 1
        changed = {**DOMAINS, "MWWH": [domain("PF05730", 3, 70)]}
        assert virulence_run(sample, registry, domains=changed).metadata["cache"]["virulence_families"]["chunks_run"] == 1
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_merops_min_unit_coverage", 0.95)
        assert virulence_run(sample, registry, domains=changed).metadata["cache"]["virulence_families"]["chunks_run"] == 1

    def test_the_rerun_writes_the_same_table(self, sample, registry):
        virulence_run(sample, registry)
        path = sample / step_reports.bgc_annotate_evidence_table("virulence_families")
        first = path.read_text(encoding="utf-8")
        virulence_run(sample, registry)
        assert path.read_text(encoding="utf-8") == first

    def test_a_protein_with_no_listed_family_has_no_row_and_is_still_counted_as_searched(self, sample, registry):
        report = virulence_run(sample, registry, domains={"MWWH": [domain("PF00067")]}, peptidases={})
        run_ = runs_of(report)["funsuite"]
        assert run_.status == "done" and run_.keys_searched == 3 and run_.keys_with_rows == 0
        assert _table_rows(sample, "virulence_families") == []

    def test_a_row_names_its_sources_in_the_tables_it_came_from(self, sample, registry):
        virulence_run(sample, registry)
        source_ids = {r["evidence_id"] for r in _table_rows(sample, "interproscan_ingest")} | {r["evidence_id"] for r in _table_rows(sample, "merops")}
        for row in _table_rows(sample, "virulence_families"):
            assert set(row["qualifiers"]["source_evidence_ids"]) <= source_ids, row["feature_id"]


# --------------------------------------------------------------------------- registration and wiring


class TestTheWiring:
    def test_it_is_registered_a_default_and_declared_built(self):
        assert "virulence_families" in ANNOTATORS and "virulence_families" in default_annotator_names()
        assert "virulence_families" not in vocabulary().unbuilt_annotators
        names = [a.name for a in resolve_annotators(None)]
        assert names.index("contp") < names.index("virulence_families") < names.index("curated_match")
        assert vocabulary().annotators["virulence_families"] == {"card": "T680", "default": True}

    def test_it_runs_no_tool_and_downloads_nothing(self):
        assert required_tools_for_step("bgc_annotate", annotators=["interproscan_ingest", "virulence_families"]) == required_tools_for_step("bgc_annotate", annotators=["interproscan_ingest"])
        assert VirulenceFamilies.required_tools == () and VirulenceFamilies.tool == "funsuite" and VirulenceFamilies.optional_licensed_tools == ()

    def test_it_reads_the_rows_of_three_annotators_and_the_run_of_interproscan(self):
        assert VirulenceFamilies.reads_rows == ("interproscan_ingest", "merops", "dbcan", "localization") and VirulenceFamilies.reads_runs == ("interproscan",)
        with pytest.raises(ValueError, match="virulence_families reads the interproscan run that interproscan_ingest makes"):
            resolve_annotators(["virulence_families"])

    def test_snakemake_names_it_a_default_and_refuses_a_list_that_has_it_without_interproscan_ingest(self):
        assert "virulence_families" in _parse_common({})["BGC_ANNOTATE_ANNOTATORS"] and "virulence_families" in _parse_common({})["BGC_ANNOTATE_DEFAULT_ANNOTATORS"]
        assert _parse_common({})["BGC_ANNOTATE_READS_RUNS"]["virulence_families"] == ("interproscan",)
        with pytest.raises(_WorkflowError, match="add interproscan_ingest to tools.bgc_annotate or drop virulence_families"):
            _parse_common({"tools": {"bgc_mining": [], "bgc_annotate": ["virulence_families"]}})["_check_bgc_annotate"]()
        _parse_common({"tools": {"bgc_mining": [], "bgc_annotate": ["interproscan_ingest", "virulence_families"]}})["_check_bgc_annotate"]()
        shipped = yaml.safe_load((REPO_ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))["tools"]["bgc_annotate"]
        assert shipped.index("contp") < shipped.index("virulence_families") < shipped.index("curated_match")

    def test_the_log_of_the_runner_with_every_default_annotator_has_a_file_name_the_file_system_accepts(self, tmp_path):
        """The runner's label lists every annotator and the log file is named after it: with this 17th default annotator the name was 261 characters
        (the limit is 255) and `funsuite bgc-annotate` with the default list stopped with ENAMETOOLONG; the name is now cut."""
        from funsuite_bgc_np.pipeline_steps import BGC_ANNOTATE
        from funsuite_bgc_np.reporting import LOG_NAME_MAX_CHARS, PipelineReporter

        label = f"Annotation runner ({', '.join(default_annotator_names())})"
        log = PipelineReporter(tmp_path / "logs").start_tool(BGC_ANNOTATE, 1, 1, label)
        assert len(log.name.encode()) <= 255 and log.name.startswith("tool_01_annotation_runner_antismash_harvest") and log.is_file()
        assert len(log.name) <= len("tool_01_") + LOG_NAME_MAX_CHARS + len(".log")

    def test_every_source_annotator_of_the_table_is_one_it_reads(self):
        assert set(vt.load_table().sources()) <= set(VirulenceFamilies.reads_rows)
        for source, annotator in vt.SOURCES.items():
            # `gpi_proxy` is not a feature type but a reading of localization's rows (T681 item 4)
            assert (source == "gpi_proxy" or source in vocabulary().feature_types) and annotator in vocabulary().annotators

    def test_the_vocabulary_gives_the_rows_their_class_and_the_type_is_the_annotators_alone(self):
        assert vt.evidence_class() == "sequence_model_match"
        assert [(e.card, e.annotator) for e in vocabulary().feature_types["virulence_family"].emitters] == [("T680", "virulence_families")]

    def test_the_docs_describe_it_as_built_with_its_rule_and_its_table(self):
        assert "### 32.7 The `virulence_families` annotator" in SPEC and "resources/virulence/virulence_families.yaml" in SPEC
        assert "level_if_classically_secreted" in SPEC and "check_virulence_families.py" in SPEC and "family_level" in SPEC
        row = next(line for line in SPEC.splitlines() if line.startswith("| `virulence_families` | curated"))
        assert "not built yet" not in row
        dictionary_row = next(line for line in DICTIONARY.splitlines() if line.startswith("| `virulence_families` | yes"))
        assert "not built yet" not in dictionary_row


# --------------------------------------------------------------------------- the maintainer script (no network: the services are stubbed)


class TestTheMaintainerCheck:
    def _fetch(self, titles: dict[str, tuple[str, int]], missing: set[str] = frozenset(), failing: set[str] = frozenset()):
        def fetch(url: str):
            doi = urllib_unquote(url.split("/works/", 1)[1])
            if doi in failing:
                raise urllib.error.HTTPError(url, 429, "Too Many Requests", None, None)  # type: ignore[arg-type]
            if doi in missing:
                raise urllib.error.HTTPError(url, 404, "Not Found", None, None)  # type: ignore[arg-type]
            title, year = titles[doi]
            return {"message": {"title": [title], "issued": {"date-parts": [[year]]}}}

        return fetch

    def _good(self) -> dict[str, tuple[str, int]]:
        return {r.doi: (f"<i>{r.title}</i>.", r.year) for f in vt.load_table().families for r in f.references}

    def test_a_table_whose_references_all_agree_has_no_problem(self):
        assert checker.check_references(vt.load_table(), self._fetch(self._good())) == []

    def test_a_title_a_year_and_a_missing_doi_are_each_a_problem_and_a_busy_service_is_not_a_verdict(self):
        good = self._good()
        first = vt.load_table().families[0].references[0]
        bad = {**good, first.doi: ("A different paper", first.year)}
        [line] = [p for p in checker.check_references(vt.load_table(), self._fetch(bad)) if first.doi in p][:1]
        assert "title differs" in line
        assert any("year differs" in p for p in checker.check_references(vt.load_table(), self._fetch({**good, first.doi: (first.title, first.year + 1)})))
        assert any("does not resolve (Crossref HTTP 404)" in p for p in checker.check_references(vt.load_table(), self._fetch(good, missing={first.doi})))
        with pytest.raises(urllib.error.HTTPError):
            checker.check_references(vt.load_table(), self._fetch(good, failing={first.doi}))

    def test_a_moved_count_is_reported_not_failed(self):
        def fetch(url: str):
            return {"metadata": {"counters": {"matches": 1}}}

        moved = checker.check_counts(vt.load_table(), fetch)
        assert len(moved) == len(CARD_TABLE) + len(T826_TABLE) and "PF05730: recorded 14313 on 2026-11-04, InterPro has 1 now" in moved

    def test_the_comparison_ignores_markup_case_and_punctuation(self):
        assert checker._words("<i>The</i> Magnaporthe-grisea, MSP1.") == checker._words("the magnaporthe grisea msp1")


def urllib_unquote(text: str) -> str:
    import urllib.parse

    return urllib.parse.unquote(text)
