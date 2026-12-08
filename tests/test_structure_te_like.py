"""BGC Annotate: P2's review flag ``structure_te_like`` for a dark gene whose structural neighbour is a transposon protein (T785, the user's decision of 2026-11-12, option A; ``docs/bgc_annotate.md`` §34).

The flag changes nothing: no role, class, level, reaction class, EC, conflict or NAME (the user: "names are important even for transposon proteins"). The rows of the cases are REAL
``structure_hit`` rows of proteins of the T287 study (``tests/fixtures/annotation/structure_te_like.records.json``: the qualifiers ``structure_search.hit_rows`` writes, Baktfold 0.4.0, the label tables of
InterPro 110.0 and Pfam 38.2, the target names of Baktfold's database), cut down to one protein each; the few cases the data has no instance of (a telomerase target, a bare ``integrase``) are
SYNTHETIC and say so. Nothing runs a tool or reads an installed asset.
"""

from __future__ import annotations

import dataclasses
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from funsuite_bgc_np import baktfold_labels as bl
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate import structure_te_like as ste
from funsuite_bgc_np.consolidation.models import AnnotationEvidence
from test_annotation_reconcile import ALL_DONE, RESOURCES, done, ev, gene_of, pfam, ref, run

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "annotation" / "structure_te_like.records.json").read_text(encoding="utf-8"))["cases"]
SOURCE = Path(ste.__file__).parent
RUNS = [*ALL_DONE, done("structure_search", "Baktfold")]
RULES = ste.load_rules()
#: The reconciliation resources with the flag's list switched off: the same run without the flag (the A/B of the name test).
OFF = dataclasses.replace(rc.load_resources(), structure_te=ste.empty_rules())


def hit_rows(case: str, gene: str = "G1") -> list[AnnotationEvidence]:
    """The ``structure_hit`` rows of a fixture protein as ``structure_search`` wrote them, on ``gene``."""
    return [
        ev(
            "structure_search",
            "structure_hit",
            row["feature_id"],
            gene,
            level_hint="E4",
            qualifiers=row["qualifiers"],
            tool="Baktfold",
            feature_label=row["feature_label"],
            q_start=row["q_start"],
            q_end=row["q_end"],
            score=row["score"],
            score_kind=row["score_kind"],
            evalue=row["evalue"],
            identity=row["identity"],
            q_coverage=row["q_coverage"],
            t_coverage=row["t_coverage"],
            db_name=row["db_name"],
            db_version=row["db_version"],
        )
        for row in FIXTURE[case]["rows"]
    ]


def synthetic_row(gene: str = "G1", *, target: str = "AF-X-F1-model_v6", units: tuple[str, ...] = (), family: tuple[str, ...] = (), name: str | None = None) -> AnnotationEvidence:
    """A synthetic ``structure_hit`` row (a case the data has no instance of): ``units`` are superfamily-level, ``family`` family-level, ``name`` the target's name."""
    qualifiers: dict[str, Any] = {"database": "afdbclusters", "target": target, "superfamily_units": list(units), "family_units": list(family), "unit_names": {}, "label_levels": ["family"]}
    if name is not None:
        qualifiers["target_name"] = name
    return ev("structure_search", "structure_hit", f"afdbclusters:{target}", gene, level_hint="E4", qualifiers=qualifiers, tool="Baktfold", score=300.0, score_kind="bitscore")


def flags_of(gene: Any) -> list[str]:
    return [flag.flag for flag in gene.flags]


class TestTheList:
    def test_it_is_a_signed_list_and_says_that_an_unsigned_row_would_fire_too(self):
        assert RULES.version == "1.1.0" and RULES.curation_status == "confirmed"  # every row of the table is signed
        header = "\n".join(line for line in (RESOURCES / "structure_search" / "te_like_units.tsv").read_text(encoding="utf-8").splitlines() if line.startswith("#"))
        assert "curation_status: confirmed" in header and "NOT be inert" in header and "THE FLAG CHANGES NOTHING" in header

    def test_only_te_specific_rows_fire_and_an_excluded_or_vetoed_row_never_does(self):
        fired = set(RULES.units)
        assert not fired & set(RULES.excluded_units) and not fired & set(RULES.veto_units)
        own = {entry.key: entry for entry in RULES.entries if entry.match == "unit"}
        assert {key for key, entry in own.items() if entry.kind == "te_specific"} <= fired
        assert {key for key, entry in own.items() if entry.kind in ("excluded", "veto")}.isdisjoint(fired)

    @pytest.mark.parametrize(
        "unit",
        [
            "isf:IPR013762", "isf:IPR011010", "cath:1.10.443.10", "ssf:SSF56349", "ipf:IPR002104",  # the tyrosine-recombinase superfamilies and domain
            "pf:PF00589", "pf:PF02899", "pf:PF12482", "pf:PF16795", "pf:PF30405",  # phage-integrase Pfam families that te_domains.tsv lists
        ],
    )
    def test_the_tyrosine_recombinase_units_are_not_on_the_list(self, unit: str):
        """The user's decision (2026-11-12): the Starship captain's own fold is not a transposon call."""
        assert unit not in RULES.units and unit in RULES.excluded_units

    def test_no_pfam_family_of_the_tyrosine_recombinase_clans_is_on_the_list(self):
        lines = [line.split("\t") for line in (RESOURCES / "tf" / "te_domains.tsv").read_text(encoding="utf-8").splitlines()[1:]]
        recombinase = {f"pf:{cells[0]}" for cells in lines if cells[4] in ("CL0382", "CL0469") or re.search(r"phage integrase|lambda integrase|tn916 integrase", cells[2], re.I)}
        assert len(recombinase) == 18
        assert not recombinase & set(RULES.units), sorted(recombinase & set(RULES.units))
        assert set(RULES.overridden) == recombinase and all(unit in RULES.excluded_units for unit in RULES.overridden)  # every one is removed by an excluded row of the list

    @pytest.mark.parametrize(
        "unit",
        ["isf:IPR012337", "ssf:SSF53098", "cath:3.30.420.10", "isf:IPR036397", "clan:CL0219", "isf:IPR043502", "ssf:SSF56672", "clan:CL0027", "isf:IPR036691", "ssf:SSF56219", "cath:3.60.10.10", "ipf:IPR005135", "clan:CL0530", "isf:IPR036875", "clan:CL0511"],
    )
    def test_the_broad_folds_are_judged_and_left_off_the_list(self, unit: str):
        assert unit not in RULES.units and unit in RULES.excluded_units

    def test_the_rows_already_signed_for_the_te_classes_are_read_and_the_ambiguous_ones_stay_out(self):
        signed = [line.split("\t") for line in (RESOURCES / "tf" / "te_signatures_added.tsv").read_text(encoding="utf-8").splitlines()[1:]]
        specific = {(cells[0], cells[1]) for cells in signed if cells[6] in ("te_specific", "te_fallback") and cells[10] == "confirmed"}  # a fallback signature (T788) is a transposon signature all the same
        assert specific and all((f"pf:{acc}" if db == "Pfam" else f"ipf:{acc}") in RULES.units for acc, db in specific)
        # a row that is only proposed (a family added after a check of the literature, waiting for the principal investigator) is not signed yet: the list does not read it
        proposed = {cells[0] for cells in signed if cells[10] == "proposed"}
        assert proposed == {"IPR045249", "IPR053134"} and not {f"ipf:{acc}" for acc in proposed} & set(RULES.units)
        ambiguous = {cells[0] for cells in signed if cells[6] == "excluded"}
        assert ambiguous == {"IPR000953", "IPR023780", "PF00385", "PF00533", "PF27041", "PF27039", "PF05970", "PF02171"}  # eight since T788 moved the CCHC knuckle and the RNase H domain
        assert ambiguous and not any(unit.split(":")[1] in ambiguous for unit in RULES.units)
        assert "pf:PF00078" in RULES.units and "ipf:IPR000477" in RULES.units and "pf:PF14529" in RULES.units

    @pytest.mark.parametrize("unit", ["pf:PF00098", "ipf:IPR001878", "pf:PF00075", "ipf:IPR002156"])
    def test_t788_the_cchc_knuckle_and_the_rnase_h_domain_are_on_the_list_through_the_te_signatures_table(self, unit: str):
        """The user (2026-11-12): "include these two CCHC knuckle and RNase H signatures in TE classes". The four rows of ``te_signatures_added.tsv`` are ``te_fallback`` now (they rank below a functional class
        in the TE class, the user's answer "Rank below functional"), and the list reads them as units that fire: the ranking is the class map's and means nothing to a flag on a dark gene; no row of
        ``te_like_units.tsv`` names them (one table signs a signature, and a second row would be a second decision)."""
        assert unit in RULES.units and unit not in RULES.excluded_units
        assert RULES.units[unit].basis == ste.BASIS_TE_SIGNATURES and RULES.units[unit].kind == "te_specific" and "T788" in RULES.units[unit].reason
        assert not any(entry.key == unit for entry in RULES.entries)

    @pytest.mark.parametrize(
        "unit",
        ["isf:IPR036875", "ssf:SSF57756", "cath:4.10.60.10", "clan:CL0511", "isf:IPR012337", "isf:IPR036397", "clan:CL0219", "isf:IPR043502", "pf:PF00385", "ipf:IPR000953", "pf:PF00533"],
    )
    def test_t788_the_broad_folds_of_the_same_domains_and_the_other_eight_signatures_stay_excluded(self, unit: str):
        """The decision names four signatures, not the folds they sit in (the CCHC superfamily and clan, the RNase H-like and polymerase superfamilies) and not the other eight of the table."""
        assert unit not in RULES.units and unit in RULES.excluded_units

    def test_the_te_domains_tsv_is_part_of_the_list_but_the_flag_is_separate_from_the_te_class_tables(self):
        domains = [line.split("\t")[0] for line in (RESOURCES / "tf" / "te_domains.tsv").read_text(encoding="utf-8").splitlines()[1:]]
        assert len(RULES.units) >= len(domains) - len(RULES.overridden)
        assert all(f"pf:{acc}" in RULES.units or f"pf:{acc}" in RULES.excluded_units for acc in domains)

    def test_the_policy_names_the_flag_the_roles_and_the_table(self):
        te_like = rc.load_resources().policy("P2")["te_like"]
        assert te_like == {"flag": "structure_te_like", "roles": ["unknown", "unknown_conserved"], "feature_type": "structure_hit", "table": ste.TABLE_NAME}

    def test_the_lists_sha256_is_in_the_reconciliation_version(self):
        values = rc.thresholds()
        assert rc.reconciliation_version(rc.load_resources(), values) != rc.reconciliation_version(OFF, values)
        assert any(db.name == ste.TABLE_NAME and db.version == "1.1.0" for db in rc.resource_databases(rc.load_resources()))
        assert not any(db.name == ste.TABLE_NAME for db in rc.resource_databases(OFF))


class TestTheListIsReadStrictly:
    TABLE = (RESOURCES / "structure_search" / "te_like_units.tsv").read_text(encoding="utf-8")
    DOMAINS = (RESOURCES / "tf" / "te_domains.tsv").read_text(encoding="utf-8")
    SIGNED = (RESOURCES / "tf" / "te_signatures_added.tsv").read_text(encoding="utf-8")

    def parse(self, table: str) -> ste.TeLikeRules:
        return ste.parse_rules(table, self.DOMAINS, self.SIGNED)

    def row(self, *cells: str) -> str:
        return "\t".join(cells)

    def with_row(self, *cells: str) -> str:
        return self.TABLE + self.row(*cells) + "\n"

    def test_the_package_table_parses_to_the_loaded_rules(self):
        assert self.parse(self.TABLE) == RULES

    @pytest.mark.parametrize(
        "mutate, message",
        [
            (lambda t: t.replace("# version: 1.1.0\n", ""), "version"),
            (lambda t: t.replace("match\tkey\tname", "kind\tkey\tname", 1), "columns"),
            (lambda t: t + "unit\tpf:PF99999\tx\tmaybe\tb\tproposed\tr\n", "kind"),
            (lambda t: t + "unit\tpf:PF99999\tx\tte_specific\tb\tunsigned\tr\n", "curation_status"),
            (lambda t: t + "unit\tPF99999\tx\tte_specific\tb\tproposed\tr\n", "no unit"),
            (lambda t: t + "unit\tzzz:PF99999\tx\tte_specific\tb\tproposed\tr\n", "no unit"),
            (lambda t: t + "name\t(unclosed\tx\tte_specific\tb\tproposed\tr\n", "regular expression"),
            (lambda t: t + "unit\tpf:PF99999\tx\tte_specific\tb\tproposed\t\n", "required"),
            (lambda t: t + "unit\tpf:PF99999\tx\tte_specific\tb\n", "cells"),
            (lambda t: t + "unit\tipf:IPR000477\tx\tte_specific\tb\tproposed\tr\n", "listed twice"),
        ],
    )
    def test_a_table_that_breaks_its_layout_is_refused(self, mutate, message: str):
        with pytest.raises(ste.TeLikeError, match=message):
            self.parse(mutate(self.TABLE))

    def test_an_own_te_specific_row_that_another_table_excludes_is_refused_and_an_excluded_row_removes_an_imported_unit(self):
        """A unit the user kept out of the TE classes (``te_signatures_added.tsv``: the chromo domain) cannot be made te_specific here; an excluded row removes a unit the signed ``te_domains.tsv`` lists."""
        with pytest.raises(ste.TeLikeError, match="also excluded or vetoed"):
            self.parse(self.with_row("unit", "pf:PF00385", "Chromo", "te_specific", "b", "proposed", "r"))
        assert "pf:PF00078" in RULES.units
        removed = self.parse(self.with_row("unit", "pf:PF00078", "RVT_1", "excluded", "b", "proposed", "r"))
        assert "pf:PF00078" not in removed.units and "pf:PF00078" in removed.overridden

    def test_t788_a_unit_one_source_signs_and_another_excludes_is_resolved_by_one_rule(self):
        """The outcome when two sources disagree about one unit is explicit: an own ``excluded`` row of the list removes a unit that the signed TE tables list (the 18 phage-integrase families), so
        the list's own decision wins over an imported ``te_specific`` row; the reverse is refused, an own ``te_specific`` row of a unit that the TE table excludes (the chromo domain) is an error. The
        four signatures T788 moved are not disputed by any row, so they fire; naming one again in this list as ``excluded`` removes it and says so (``overridden``)."""
        removed = self.parse(self.with_row("unit", "pf:PF00098", "Zinc knuckle", "excluded", "b", "proposed", "r"))
        assert "pf:PF00098" not in removed.units and "pf:PF00098" in removed.overridden and removed.overridden["pf:PF00098"].kind == "excluded"
        assert "ipf:IPR001878" in removed.units  # the InterPro entry is a different unit and is not removed by it
        with pytest.raises(ste.TeLikeError, match="also excluded or vetoed"):
            self.parse(self.with_row("unit", "pf:PF00533", "BRCT", "te_specific", "b", "proposed", "r"))
        # and the table's own kind decides: with the four rows as T776 left them (excluded) none of the four fires
        signed = self.SIGNED
        for accession in ("PF00098", "IPR001878", "PF00075", "IPR002156"):
            row = next(line for line in signed.splitlines() if line.startswith(f"{accession}\t"))
            signed = signed.replace(row, row.replace("\tte_fallback\t", "\texcluded\t"))
        before = ste.parse_rules(self.TABLE, self.DOMAINS, signed)
        assert not {"pf:PF00098", "ipf:IPR001878", "pf:PF00075", "ipf:IPR002156"} & set(before.units)
        assert {"pf:PF00098", "ipf:IPR001878", "pf:PF00075", "ipf:IPR002156"} <= set(before.excluded_units)

    def test_a_veto_beats_a_te_specific_unit_of_the_target(self):
        call = ste.assess_row(RULES, {"family_units": ["ipf:IPR000477", "pf:PF00078", "ipf:IPR003545"], "target_name": "Telomerase reverse transcriptase"})
        assert not call and call.vetoed_by == "ipf:IPR003545"


class TestTheVerdictOnRealRows:
    @pytest.mark.parametrize("case", sorted(FIXTURE))
    def test_each_real_protein_gets_the_verdict_recorded_with_it(self, case: str):
        qualifiers = [row["qualifiers"] for row in FIXTURE[case]["rows"]]
        assert bool(ste.assess_gene(RULES, qualifiers)) is FIXTURE[case]["expected_flag"], case

    def test_a_reverse_transcriptase_label_fires_by_its_units_and_by_the_targets_name(self):
        (index, call), = ste.assess_gene(RULES, [row["qualifiers"] for row in FIXTURE["transposon_fold_unit_and_name"]["rows"]]).rows
        assert index == 0 and {hit.unit for hit in call.units} >= {"ipf:IPR000477", "pf:PF00078", "pf:PF14529"}
        assert [hit.entry.key for hit in call.names] == ["reverse transcriptase"] and call.names[0].target_name == "Reverse transcriptase domain-containing protein"

    def test_a_target_named_a_transposase_fires_by_its_name_alone(self):
        (_, call), = ste.assess_gene(RULES, [row["qualifiers"] for row in FIXTURE["transposase_name_only"]["rows"]]).rows
        assert not call.units and [hit.target_name for hit in call.names] == ["AC transposase"]

    def test_the_line_endonuclease_reverse_transcriptase_family_fires_beside_a_broad_endonuclease_name(self):
        (_, call), = ste.assess_gene(RULES, [row["qualifiers"] for row in FIXTURE["transposon_unit_only_broad_name"]["rows"]]).rows
        assert {hit.unit for hit in call.units} == {"pf:PF14529"} and not call.names  # the word 'endonuclease' is not a pattern

    def test_a_starship_captains_tyrosine_recombinase_label_fires_nothing(self):
        """The study's rule flagged the captain fold; the list does not (the user, 2026-11-12)."""
        qualifiers = [row["qualifiers"] for row in FIXTURE["captain_tyrosine_recombinase_fold"]["rows"]]
        units = {unit for q in qualifiers for unit in q["superfamily_units"] + q["family_units"]}
        assert units & {"isf:IPR013762", "cath:1.10.443.10", "clan:CL0382"}
        assert not ste.assess_gene(RULES, qualifiers)

    @pytest.mark.parametrize("case", ["kinase_with_rnase_h_like_fold", "dna_polymerase_fold"])
    def test_a_broad_fold_or_a_broad_word_is_no_transposon_call(self, case: str):
        qualifiers = [row["qualifiers"] for row in FIXTURE[case]["rows"]]
        assert any(unit in RULES.excluded_units for q in qualifiers for unit in q["superfamily_units"] + q["family_units"])
        assert not ste.assess_gene(RULES, qualifiers)

    @pytest.mark.parametrize(
        ("case", "signatures", "broad"),
        [
            ("cchc_knuckle", {"ipf:IPR001878"}, {"isf:IPR036875", "ssf:SSF57756"}),
            ("rnase_h_domain_protein", {"ipf:IPR002156", "pf:PF00075"}, {"isf:IPR012337", "isf:IPR036397", "clan:CL0219", "ssf:SSF53098", "cath:3.30.420.10"}),
        ],
    )
    def test_t788_a_cchc_knuckle_or_rnase_h_domain_label_fires_by_its_signature_and_not_by_its_fold(self, case: str, signatures: set[str], broad: set[str]):
        """The user (2026-11-12) moved the CCHC knuckle and RNase H domain signatures into the TE classes. The real dark proteins whose label carries them are flagged by those units, while the broad
        fold units they also carry (the CCHC superfamily, the RNase H-like superfamily) fire nothing and the target's name ('CCHC-type ...', 'RNase H ...') is no pattern."""
        qualifiers = [row["qualifiers"] for row in FIXTURE[case]["rows"]]
        (index, call), = ste.assess_gene(RULES, qualifiers).rows
        assert {hit.unit for hit in call.units} == signatures and not call.names
        assert all(hit.entry.basis == ste.BASIS_TE_SIGNATURES for hit in call.units)
        units = {unit for q in qualifiers for unit in q["superfamily_units"] + q["family_units"]}
        assert broad <= units and not broad & {hit.unit for hit in call.units}
        # the same label without its signature units is no call: the folds and the name alone fire nothing
        stripped = [{**q, "superfamily_units": [u for u in q["superfamily_units"] if u not in signatures], "family_units": [u for u in q["family_units"] if u not in signatures]} for q in qualifiers]
        assert not ste.assess_gene(RULES, stripped)

    @pytest.mark.parametrize(
        ("case", "name"),
        [("cchc_knuckle", "CCHC-type zinc finger domain-containing protein"), ("rnase_h_domain_protein", "ribonuclease H domain-containing protein")],
    )
    def test_t788_the_flag_of_a_cchc_or_rnase_h_protein_keeps_its_name_and_changes_nothing_else(self, case: str, name: str):
        """The same A/B as every flagged gene: the list off and on differ in ``flags``, ``summary`` and ``evidence_ids`` only, and the name (rung N6d, the structural label's) is kept. A structural
        neighbour names a class through the class map's own identifiers (P2): the four signatures are TE identifiers now, so the dark gene's class is ``transposable_element`` at E4 and gives no
        role, with the list off as well as on."""
        on = gene_of(run(hit_rows(case), tool_runs=RUNS))
        off = gene_of(run(hit_rows(case), tool_runs=RUNS, res=OFF))
        assert flags_of(on) == ["structure_te_like"] and flags_of(off) == []
        a, b = on.model_dump(mode="json"), off.model_dump(mode="json")
        assert {key for key in a if a[key] != b[key]} <= {"flags", "summary", "evidence_ids"}
        assert (on.role, on.level, on.protein_class) == (off.role, off.level, off.protein_class) == ("unknown_conserved", "E4", "transposable_element")
        assert (on.product, on.product_source) == (off.product, off.product_source) == (name, "funsuite:N6d_structure_label_name")


class TestTheVerdictOnSyntheticRows:
    """SYNTHETIC: cases the study's data has no instance of."""

    @pytest.mark.parametrize(
        "qualifiers",
        [
            {"superfamily_units": ["isf:IPR036691", "ssf:SSF56219", "cath:3.60.10.10"], "family_units": ["ipf:IPR005135"], "target_name": "Endonuclease/exonuclease/phosphatase"},
            {"family_units": ["ipf:IPR002104"], "target_name": "Integrase"},
            {"family_units": [], "target_name": "Phage integrase family protein"},
            {"family_units": [], "target_name": "Regulator of Ty1 transposition protein 109"},
            {"family_units": [], "target_name": "Histone acetyltransferase (HAT) domain-containing protein"},
            {"family_units": [], "target_name": "Pol-like protein"},
            {"family_units": ["clan:CL0511", "isf:IPR036875"], "target_name": "CCHC-type domain-containing protein"},  # the CCHC fold and the bare word; the signatures PF00098 / IPR001878 fire (T788)
            {"family_units": ["isf:IPR012337", "clan:CL0219"], "target_name": "RNase H domain-containing protein"},  # the RNase H-like fold and the bare word; PF00075 / IPR002156 fire (T788)
            {"family_units": [], "target_name": "Ribonuclease H"},
            {"family_units": [], "target_name": "Homing endonuclease"},
        ],
    )
    def test_a_word_or_fold_that_is_not_specific_to_transposons_fires_nothing(self, qualifiers: dict[str, Any]):
        assert not ste.assess_row(RULES, qualifiers)

    @pytest.mark.parametrize("unit", ["pf:PF00098", "ipf:IPR001878", "pf:PF00075", "ipf:IPR002156"])
    def test_t788_each_of_the_four_signatures_alone_fires_whatever_the_targets_name(self, unit: str):
        """SYNTHETIC rows: the unit alone, with a name that is no pattern ('hypothetical protein'), with a broad name ('RNase H', 'CCHC') and with no name at all (a row written before the name was read)."""
        for qualifiers in (
            {"family_units": [unit], "target_name": "hypothetical protein"},
            {"family_units": [unit], "target_name": "CCHC-type domain-containing protein"},
            {"family_units": [], "superfamily_units": [unit], "target_name": "RNase H"},
            {"family_units": [unit]},
        ):
            call = ste.assess_row(RULES, qualifiers)
            assert call and [hit.unit for hit in call.units] == [unit] and not call.names, qualifiers

    def test_t788_a_telomerase_target_still_vetoes_the_signatures(self):
        """A veto beats a te_specific unit of the same target, the four signatures included (telomerase carries an RNase H-like fold and no CCHC knuckle, but the veto is the rule)."""
        call = ste.assess_row(RULES, {"family_units": ["pf:PF00075", "ipf:IPR002156", "ipf:IPR003545"], "target_name": "Telomerase reverse transcriptase"})
        assert not call and call.vetoed_by == "ipf:IPR003545"

    @pytest.mark.parametrize(
        "name",
        ["Transposase", "Mariner transposase", "Probable transposable element", "Retrotransposon Ty3-gypsy subclass", "Reverse transcriptase", "Integrase catalytic domain-containing protein", "GAG-pre-integrase domain-containing protein",
         "Gag-Pol polyprotein", "Helitron helicase-like", "Copia protein", "hAT dimerization domain", "PiggyBac transposable element-derived protein", "DDE-1 domain-containing protein"],
    )
    def test_a_target_named_for_a_transposon_protein_fires_by_its_name(self, name: str):
        call = ste.assess_row(RULES, {"family_units": [], "target_name": name})
        assert call and call.names and not call.units, name

    @pytest.mark.parametrize("name", ["Telomerase reverse transcriptase", "telomerase catalytic subunit (reverse transcriptase)"])
    def test_a_telomerase_target_is_vetoed_by_name_and_by_unit(self, name: str):
        assert ste.assess_row(RULES, {"family_units": [], "target_name": name}).vetoed_by == "name telomerase"
        assert ste.assess_row(RULES, {"family_units": ["ipf:IPR041580"], "target_name": "x"}).vetoed_by == "ipf:IPR041580"

    def test_a_row_written_before_the_name_was_read_is_decided_by_its_units_alone(self):
        qualifiers = dict(FIXTURE["transposase_name_only"]["rows"][0]["qualifiers"])
        qualifiers.pop("target_name")
        assert not ste.assess_row(RULES, qualifiers)  # nothing to test: no name and no listed unit
        unit_case = dict(FIXTURE["transposon_fold_unit_and_name"]["rows"][0]["qualifiers"])
        unit_case.pop("target_name")
        call = ste.assess_row(RULES, unit_case)
        assert call and call.units and not call.names


class TestReconciliation:
    def test_a_dark_gene_with_a_transposon_label_carries_the_flag_with_its_reason(self):
        gene = gene_of(run(hit_rows("transposon_fold_unit_and_name"), tool_runs=RUNS))
        assert (gene.role, gene.level) == ("unknown_conserved", "E4")
        (flag,) = [f for f in gene.flags if f.flag == "structure_te_like"]
        assert "the structural neighbour afdbclusters:" in flag.reason and "ipf:IPR000477 (Reverse transcriptase domain)" in flag.reason
        assert "Reverse transcriptase domain-containing protein" in flag.reason and "'reverse transcriptase'" in flag.reason
        assert "funsuite-heuristic:structure-te-like, list 1.1.0, confirmed" in flag.reason and "unchanged" in flag.reason
        assert set(flag.evidence_ids) <= {row.evidence_id for row in hit_rows("transposon_fold_unit_and_name")} and flag.evidence_ids
        assert "structure_te_like" in gene.summary

    @pytest.mark.parametrize(
        "case",
        ["transposon_fold_unit_and_name", "transposon_name_only", "transposon_unit_only_broad_name", "transposase_name_only", "captain_with_transposase_label"],
    )
    def test_a_flagged_gene_changes_nothing_but_the_flag_its_note_and_the_rows_it_cites(self, case: str):
        """The same reconciliation with the list switched off: every field but ``flags``, ``summary`` and ``evidence_ids`` is equal, ``summary`` differs by the flag's sentence only."""
        on = gene_of(run(hit_rows(case), tool_runs=RUNS))
        off = gene_of(run(hit_rows(case), tool_runs=RUNS, res=OFF))
        assert flags_of(on) == ["structure_te_like"] and flags_of(off) == []
        a, b = on.model_dump(mode="json"), off.model_dump(mode="json")
        assert {key for key in a if a[key] != b[key]} <= {"flags", "summary", "evidence_ids"}
        assert "Flags: structure_te_like" in a["summary"] and "Flags:" not in b["summary"]
        assert set(b["evidence_ids"]) <= set(a["evidence_ids"])

    @pytest.mark.parametrize(
        ("case", "name"),
        [
            ("transposon_fold_unit_and_name", "reverse transcriptase domain-containing protein"),
            ("transposon_name_only", "reverse transcriptase domain-containing protein"),
            ("transposon_unit_only_broad_name", "endonuclease/exonuclease/phosphatase domain-containing protein"),
        ],
    )
    def test_a_transposon_protein_keeps_the_name_its_structural_label_gives_it(self, case: str, name: str):
        """The user (2026-11-12): names are important even for transposon proteins. The flagged gene's name is the rung N6d name, the same as with the flag off; the flag never suppresses, rewrites or downgrades it."""
        on = gene_of(run(hit_rows(case), tool_runs=RUNS))
        off = gene_of(run(hit_rows(case), tool_runs=RUNS, res=OFF))
        assert flags_of(on) == ["structure_te_like"]
        assert (on.product, on.product_source) == (name, "funsuite:N6d_structure_label_name") == (off.product, off.product_source)
        decided = {"gene_name", "product", "product_source", "predicted_product", "predicted_product_source", "predicted_product_evidence_ids", "predicted_product_rule_version", "predicted_product_inferences"}
        assert on.model_dump(include=decided) == off.model_dump(include=decided) and on.gene_symbol == off.gene_symbol and on.characterized_references == off.characterized_references

    def test_a_gene_that_is_not_dark_never_carries_the_flag(self):
        tailoring = gene_of(run([*hit_rows("transposon_fold_unit_and_name"), pfam("PF00067")], tool_runs=RUNS))
        assert tailoring.role != "unknown_conserved" and "structure_te_like" not in flags_of(tailoring), tailoring.role

    def test_a_starship_captain_never_carries_the_flag_whatever_its_structural_neighbour(self):
        captain = ev("context_ingest", "starship_captain", "captain:YR1")
        gene = gene_of(run([captain, *hit_rows("captain_with_transposase_label")], tool_runs=RUNS))
        assert gene.role == "starship_machinery" and "structure_te_like" not in flags_of(gene)

    def test_a_dark_gene_with_a_captain_fold_label_is_not_flagged(self):
        gene = gene_of(run(hit_rows("captain_tyrosine_recombinase_fold"), tool_runs=RUNS))
        assert gene.role == "unknown_conserved" and flags_of(gene) == []

    def test_a_gene_with_no_structure_row_is_not_flagged_and_a_run_without_the_annotator_flags_nothing(self):
        assert flags_of(gene_of(run([pfam("PF00067")], tool_runs=RUNS))) == []
        assert flags_of(gene_of(run(hit_rows("transposon_fold_unit_and_name"), tool_runs=ALL_DONE))) == []  # reconciliation ignores the rows of an annotator that did not run

    def test_the_flag_reaches_the_run_summary_and_its_counts(self):
        result = run([*hit_rows("transposon_fold_unit_and_name", "G1"), *hit_rows("kinase_with_rnase_h_like_fold", "G2")], tool_runs=RUNS)
        assert result.summary["flags"]["structure_te_like"] == 1
        resource = result.summary["resources"][ste.TABLE_NAME]
        assert resource["version"] == "1.1.0" and resource["curation_status"] == "confirmed" and len(resource["sha256"]) == 64

    def test_an_old_row_without_the_target_name_still_flags_by_its_units(self):
        rows = hit_rows("transposon_fold_unit_and_name")
        stripped = [
            ev("structure_search", "structure_hit", r.feature_id, "G1", level_hint="E4", tool="Baktfold", score=r.score, score_kind="bitscore", qualifiers={k: v for k, v in r.qualifiers.items() if k != "target_name"})
            for r in rows
        ]
        assert flags_of(gene_of(run(stripped, tool_runs=RUNS))) == ["structure_te_like"]


class TestTheClassOfAStructuralNeighbour:
    """T788 ("Rank below functional"): the four CCHC knuckle and RNase H domain signatures give ``transposable_element`` only for a gene with no other class. P2 already names a class from a
    structural neighbour only for a gene with no sequence class; the four units count in that step when no other class is found, after the rows' own classes (also the fallback ones)."""

    def test_a_structural_label_of_one_of_the_four_units_names_the_te_class_for_a_gene_with_no_class(self):
        for unit in ("pf:PF00098", "ipf:IPR001878", "pf:PF00075", "ipf:IPR002156"):
            gene = gene_of(run([synthetic_row(family=(unit,))], tool_runs=RUNS))
            assert (gene.protein_class, gene.role, gene.level) == ("transposable_element", "unknown_conserved", "E4"), unit
            assert "rests on a structural neighbour alone" in gene.summary

    def test_a_structural_label_with_a_functional_family_unit_names_that_class_and_not_the_te_one(self):
        gene = gene_of(run([synthetic_row(family=("ipf:IPR001878", "pf:PF00067"))], tool_runs=RUNS))
        assert (gene.protein_class, gene.role, gene.level) == ("cytochrome_p450", "unknown_conserved", "E4")
        assert gene_of(run([synthetic_row(family=("ipf:IPR001878", "ipf:IPR000477"))], tool_runs=RUNS)).protein_class == "transposable_element"  # a top-ranked TE unit: the class by its own rank

    def test_a_sequence_signature_of_the_four_names_the_class_before_a_structural_neighbour_does(self):
        rows = [pfam("PF00098"), synthetic_row(family=("pf:PF00067",))]
        gene = gene_of(run(rows, tool_runs=RUNS))
        assert (gene.protein_class, gene.role, gene.level) == ("transposable_element", "te_derived", "E3")  # the sequence's class (a fallback one) comes first
        functional = gene_of(run([pfam("PF00067"), pfam("PF00098"), synthetic_row(family=("ipf:IPR001878",))], tool_runs=RUNS))
        assert functional.protein_class == "cytochrome_p450" and "outranked" in functional.summary

    def test_a_structural_fallback_unit_yields_to_a_confirmed_e1_reference_too(self):
        """T788, "Also an E1 reference": the four units name the class from a structural label only for a gene with no confirmed E1 reference either. A gene with one is not dark in the pipeline (the search
        reads proteins with no informative reference), but the rule is stated and holds for the rows reconciliation is given: the structural label of a CCHC knuckle names no class beside an E1 reference, and
        the gene is what it is without the label; a top-ranked unit of the label (the Pfam table's reverse transcriptase family) still names the class, as before the card."""
        reference = ref("G1", accession="P40009", ec=["3.1.26.4"])
        reference = reference.model_copy(update={"qualifiers": {**reference.qualifiers, "accession": "P40009"}})
        for unit in ("pf:PF00098", "ipf:IPR001878", "pf:PF00075", "ipf:IPR002156"):
            with_label = gene_of(run([reference, synthetic_row(family=(unit,))], tool_runs=RUNS))
            without = gene_of(run([reference], tool_runs=RUNS))
            # T825 (P20, A2): the reference shows an activity with an EC, so the gene is an enzyme: other_enzymatic, with or without the label
            assert (with_label.protein_class, with_label.role, with_label.level) == (without.protein_class, without.role, without.level) == (None, "other_enzymatic", "E1"), unit
        top = gene_of(run([reference, synthetic_row(family=("pf:PF00078",))], tool_runs=RUNS))  # the reverse transcriptase family of the Pfam table
        assert top.protein_class == "transposable_element" and top.level == "E1" and top.role == "other_enzymatic"

    def test_the_flag_is_set_only_on_a_dark_gene_whatever_the_rank(self):
        dark = gene_of(run([synthetic_row(family=("pf:PF00098",))], tool_runs=RUNS))
        assert flags_of(dark) == ["structure_te_like"] and dark.role == "unknown_conserved"
        with_sequence = gene_of(run([pfam("PF00098"), synthetic_row(family=("pf:PF00098",))], tool_runs=RUNS))
        assert with_sequence.role == "te_derived" and flags_of(with_sequence) == []


class TestTheNamingCodeNeverReadsTheFlagOrTheList:
    """The name is decided before the flag and by code that does not know it exists (a source scan: the user, 2026-11-12, the flag changes no name)."""

    @pytest.mark.parametrize("module", ["product_names.py", "naming.py", "signature_names.py", "characterized_gene.py", "syntenic_ortholog.py"])
    def test_the_naming_modules_do_not_mention_the_flag_or_the_list(self, module: str):
        text = (SOURCE / module).read_text(encoding="utf-8")
        for needle in ("structure_te_like", "te_like", "structure_te", "te_like_units", "target_name"):
            assert needle not in text, (module, needle)

    def test_the_policy_text_of_the_naming_ladder_does_not_name_the_flag(self):
        policies = (RESOURCES / "annotation_policies.yaml").read_text(encoding="utf-8")
        p18 = policies.split("  P18:", 1)[1].split("\n  P19:", 1)[0]
        assert "structure_te_like" not in p18 and "te_like" not in p18

    def test_reconciliation_decides_the_product_before_it_sets_the_flag(self):
        source = (SOURCE / "reconcile.py").read_text(encoding="utf-8")
        assert source.index("decision = naming.decide_product(") < source.index("flags[ste.FLAG] =")
        loop = source.split("decision = naming.decide_product(", 1)[1].split("flag_list = [flags[name]", 1)[0]
        assert "ste." in loop  # the flag is set in this loop ...
        naming_call = source.split("decision = naming.decide_product(", 1)[1].split("decisions[gene.locus_tag] = decision", 1)[0]
        assert "ste." not in naming_call and "structure_te" not in naming_call  # ... and never passed to the naming call


class TestTheTargetNames:
    """``baktfold_labels.target_names`` over a tiny database built for the test (Baktfold's ``baktfold.db`` tables and columns)."""

    @pytest.fixture
    def root(self, tmp_path: Path) -> Path:
        connection = sqlite3.connect(tmp_path / "baktfold.db")
        connection.executescript(
            """
            CREATE TABLE afdbclusters (id TEXT PRIMARY KEY, product TEXT NOT NULL) WITHOUT ROWID;
            CREATE TABLE swissprot (id TEXT PRIMARY KEY, product TEXT NOT NULL) WITHOUT ROWID;
            CREATE TABLE pdb (id TEXT PRIMARY KEY, product TEXT NOT NULL) WITHOUT ROWID;
            CREATE TABLE pdb_chain (id TEXT PRIMARY KEY, product TEXT, source TEXT, uniprot TEXT);
            CREATE TABLE cath (id TEXT PRIMARY KEY, cath_class TEXT NOT NULL, product TEXT NOT NULL) WITHOUT ROWID;
            INSERT INTO afdbclusters VALUES ('A0A9W9LF95', 'Reverse transcriptase domain-containing protein');
            INSERT INTO swissprot VALUES ('P02185', 'Myoglobin');
            INSERT INTO pdb VALUES ('101m', 'SPERM WHALE MYOGLOBIN F46V'), ('9xyz', 'A whole entry');
            INSERT INTO pdb_chain VALUES ('101m_A', 'Myoglobin chain', 'uniprot', 'P02185');
            INSERT INTO cath VALUES ('13pkA02', '3.40.50.1260', 'Phosphoglycerate kinase, N-terminal domain');
            """
        )
        connection.commit()
        connection.close()
        return tmp_path

    def test_each_database_gives_the_name_of_its_target(self, root: Path):
        targets = {
            ("afdbclusters", "AF-A0A9W9LF95-F1-model_v6"),
            ("swissprot", "AF-P02185-F1-model_v6"),
            ("pdb", "101m-assembly1.cif.gz_A"),
            ("pdb", "9xyz-assembly1.cif.gz_B"),
            ("cath", "13pkA02"),
        }
        assert bl.target_names(targets, baktfold_root=root) == {
            ("afdbclusters", "AF-A0A9W9LF95-F1-model_v6"): "Reverse transcriptase domain-containing protein",
            ("swissprot", "AF-P02185-F1-model_v6"): "Myoglobin",
            ("pdb", "101m-assembly1.cif.gz_A"): "Myoglobin chain",
            ("pdb", "9xyz-assembly1.cif.gz_B"): "A whole entry",  # no chain row: the entry's name
            ("cath", "13pkA02"): "Phosphoglycerate kinase, N-terminal domain",
        }

    def test_a_target_the_database_has_no_name_for_is_absent_and_nothing_is_asked_when_there_is_nothing_to_ask(self, root: Path):
        assert bl.target_names({("afdbclusters", "AF-ZZZZZ-F1-model_v6"), ("cath", "nope")}, baktfold_root=root) == {}
        assert bl.target_names(set(), baktfold_root=root / "missing") == {}

    def test_a_missing_database_and_an_unknown_database_fail_loudly(self, tmp_path: Path):
        with pytest.raises(bl.BaktfoldLabelsError, match="funsuite setup --tools baktfold"):
            bl.target_names({("cath", "13pkA02")}, baktfold_root=tmp_path)
        with pytest.raises(bl.BaktfoldLabelsError, match="not one of Baktfold's databases"):
            bl.target_names({("uniref", "x")}, baktfold_root=tmp_path)
