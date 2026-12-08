"""T826: seven roles for genes whose function is known (the user's decisions of 2026-11-20; ``docs/bgc_annotate.md`` §4.3 and §6.2 P20, rules BA-11 and BA-49 to BA-53 of ``docs/features_and_rules.md``).

* **The classes** of the class map (1.17.0): their precedence (a SPOK protein is not a kinase, a retrotransposon chromodomain stays ``te_derived``, starfish's genes keep ``starship_machinery``, a TF call keeps
  ``regulation``, an arsenic enzyme reads ``stress_resistance`` and an arsenite pump keeps ``transport`` under its own class), the KofamScan-assigned KO that alone counts, the miner's core call an NLR-like family never takes away.
* **P20's four steps** for a gene with no role vote: a transcription-factor name, a protein-kinase GO term, the enzyme signs, a known function that is no enzyme's, in this order, and what each leaves alone.
* **P19 ``role_move``:** a ``supported`` association gives ``virulence`` over a short list of roles and over no other; a candidate, a tested negative, a classifier row and a position give nothing; nothing but the role changes.
* **P6 ``candidate_role``:** a self-resistance candidate whose documented-target panel matched gives ``resistance_immunity`` over every role but three; nothing else of the track does; the loader refuses any other shape.
* **Old reports load unchanged.**

Synthetic rows only (the contract's own ``AnnotationEvidence.create``): nothing here runs a tool or reads an installed release but the one ``integration`` test, which asks the installed InterProScan for every
identifier the class map names.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest
import yaml
from test_annotation_contract import bgc_summary, counts
from test_annotation_reconcile import ALL_DONE, RESOURCES, core, done, egg_ko, ev, gene_of, pfam, resources_with, tc, tf_call, tm
from test_resistance_block import POLICIES, RUNS, amr_row, block_of, block_run, r2_row
from test_role_enzyme_rules import go_row, kofam_ec, one, place, swiss
from test_virulence_axis import CLASSIFIER_RUNS, axis_run, cargo, classifier, family, phi

from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate import resistance_block as rb
from funsuite_bgc_np.bgc_annotate import virulence_axis as vax
from funsuite_bgc_np.consolidation.models import (
    ANNOTATION_ROLES,
    ROLES_ADDED_LATER,
    AnnotationEvidence,
    BgcAnnotationSummary,
    GeneAnnotation,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
CLASS_MAP_TEXT = (RESOURCES / rc.CLASS_MAP_FILE).read_text(encoding="utf-8")
NEW_ROLES = ("signaling", "nonself_recognition", "meiotic_drive", "virulence", "stress_resistance", "dna_chromatin", "other_cellular")
SHIPPED = rc.load_resources()


def dom(accession: str, interpro: str, gene: str = "G1") -> AnnotationEvidence:
    """A Pfam ``domain`` row of the InterPro entry ``interpro`` (the class map's ``interpro`` identifier matches the entry of any member)."""
    return pfam(accession, gene, interpro=interpro)


def signature(accession: str, gene: str = "G1", *, member: str = "PANTHER") -> AnnotationEvidence:
    """A ``domain`` row of a signature InterPro has not integrated (the class map's ``feature`` identifier matches its id)."""
    return ev("interproscan_ingest", "domain", accession, gene, q_start=10, q_end=200, qualifiers={"member": member})


def assigned(ko: str, definition: str, gene: str = "G1", *, ecs: list[str] | None = None, rank: int | None = 1) -> AnnotationEvidence:
    """A KofamScan row that reaches its KO's threshold (``kegg_ko``, ``assigned``), with the KO's definition and its rank among the protein's KofamScan hits by score (1 = the best; ``None``: not recorded)."""
    return ev(
        "kofamscan",
        "kegg_ko",
        ko,
        gene,
        level_hint="E3",
        score=300.0,
        score_kind="bitscore",
        qualifiers={"assigned": True, "threshold": 250.0, "score_ratio": 1.2, "ko_definition": definition, "ec_from_definition": ecs or [], **({"rank_by_score": rank} if rank is not None else {})},
    )


def named_reference(name: str, gene: str = "G1", *, accession: str = "Q9P8K7") -> AnnotationEvidence:
    """A confirmed E1 Swiss-Prot Fungi reference (a localisation claim, no activity) whose entry is named ``name``."""
    return ev(
        "reference_homology",
        "ref_hit",
        f"Swiss-Prot Fungi:{accession}",
        gene,
        level_hint="E1",
        identity=0.95,
        q_coverage=0.95,
        t_coverage=0.95,
        db_name="Swiss-Prot Fungi",
        db_version="1",
        qualifiers={
            "database": "Swiss-Prot Fungi",
            "accession": accession,
            "name": name,
            "e1_candidate": True,
            "experimental": True,
            "experimental_activity": False,
            "ec": [],
            "ec_transferable": [],
            "mibig_category": [],
            "mite_reaction": [],
            "experimental_claims": ["localisation"],
            "function": "Part of a regulatory network.",
        },
    )


def role_class(rows, **kwargs) -> tuple[str, str | None]:
    gene = one(rows, **kwargs)
    return gene.role, gene.protein_class


# --------------------------------------------------------------------------- the roles


class TestTheRoles:
    def test_the_vocabulary_the_models_and_the_class_map_agree_on_twenty_roles(self):
        vocab_roles = list(rc.vocabulary().roles)
        assert vocab_roles == list(ANNOTATION_ROLES) and len(vocab_roles) == 20
        assert set(NEW_ROLES) == set(ROLES_ADDED_LATER) and set(NEW_ROLES) <= set(vocab_roles)
        assert all(rc.vocabulary().roles[role] == () for role in NEW_ROLES)  # a FunSuite role: no MIBiG category
        assert set(NEW_ROLES) <= set(rc.ROLE_WORDS)
        # every role a class of the map gives is a role of the vocabulary
        assert {klass.role for klass in SHIPPED.classes if klass.role} <= set(vocab_roles)

    def test_an_older_report_loads_unchanged_its_role_counts_read_0_for_the_roles_added(self):
        old_counts = {role: 0 for role in ANNOTATION_ROLES if role not in ROLES_ADDED_LATER}
        old_counts.update(scaffold_biosynthesis=1, unknown=1)
        summary = BgcAnnotationSummary.model_validate(bgc_summary(role_counts=old_counts))
        assert set(summary.role_counts) == set(ANNOTATION_ROLES) and all(summary.role_counts[role] == 0 for role in NEW_ROLES)
        assert summary.role_counts["scaffold_biosynthesis"] == 1
        # a summary that names the new roles is read as written, and a partial list of the old keys is still refused
        full = BgcAnnotationSummary.model_validate(bgc_summary(role_counts=counts(ANNOTATION_ROLES, signaling=1, unknown=1)))
        assert full.role_counts["signaling"] == 1
        with pytest.raises(ValueError, match="every key"):
            BgcAnnotationSummary.model_validate(bgc_summary(role_counts={"unknown": 2}))

    def test_a_gene_at_level_e5_has_the_role_unknown_but_for_the_two_roles_that_rows_with_no_level_give(self):
        base = dict(locus_tag="G1", protein_id=None, bgc_ids=[], level="E5", flags=[], conflicts=[], evidence_ids=[pfam("PF99999").evidence_id], tools_run=[], summary="x", method="funsuite-heuristic:annotation-reconcile")
        for role in ("unknown", "virulence", "resistance_immunity"):
            GeneAnnotation.model_validate({**base, "role": role})
        for role in ("signaling", "tailoring", "other_cellular", "unknown_conserved"):
            with pytest.raises(ValueError, match="E5 exactly when its role is unknown"):
                GeneAnnotation.model_validate({**base, "role": role})
        with pytest.raises(ValueError, match="E5 exactly when its role is unknown"):
            GeneAnnotation.model_validate({**base, "role": "unknown", "level": "E3"})


# --------------------------------------------------------------------------- the classes


class TestTheClassesAndTheirPrecedence:
    ORDER = [klass.id for klass in SHIPPED.classes]

    def test_the_sixteen_classes_give_their_roles(self):
        expected = {
            "spore_killer": "meiotic_drive",
            "arsenic_resistance_enzyme": "stress_resistance",
            "arsenite_efflux_transporter": "transport",  # a pump that exports a toxic compound is a transporter: its mechanism is transport and the resistance its consequence
            "heavy_metal_atpase": "transport",
            "chromate_transporter": "transport",
            "formaldehyde_detoxification_enzyme": "stress_resistance",
            "formaldehyde_activating_enzyme": "stress_resistance",
            "metallothionein": "stress_resistance",  # a non-enzyme: it binds the metal instead of turning it over
            "phytochelatin_synthase": "stress_resistance",
            "nlr_like": "nonself_recognition",
            "het_domain": "nonself_recognition",
            "helo_domain": "nonself_recognition",
            "protein_kinase": "signaling",
            "histone_modifying_protein": "dna_chromatin",
            "chromatin_reader": "dna_chromatin",
            "dna_repair_replication_protein": "dna_chromatin",
        }
        assert {k.id: k.role for k in SHIPPED.classes if k.id in expected} == expected
        # one narrow family names its gene at rung N4 (its Pfam member is a DUF and its InterPro name an identifier); every other class leaves the name to the rungs below N4, as before
        named_by_the_class = {"phytochelatin_synthase": "phytochelatin synthase"}
        assert {k.id: k.product_name for k in SHIPPED.classes if k.id in expected and k.product_name is not None} == named_by_the_class
        # the classes of protein families that give other_cellular (a later class map) come on top of these thirteen
        family_classes = {"bcs1_mitochondrial_chaperone", "dynamin_like_gtpase", "cyclin", "hsp70_chaperone", "dnaj_co_chaperone", "endosulfine"}
        assert {k.id for k in SHIPPED.classes if k.role in NEW_ROLES} - family_classes == set(expected) - {"arsenite_efflux_transporter", "heavy_metal_atpase", "chromate_transporter"}

    def test_the_order_of_the_class_map(self):
        at = self.ORDER.index
        # the starfish classes, the scaffold classes (the fatty acid synthase ahead of the polyketide synthase it would read as) and the two transposable-element classes stay first
        first = ["starship_captain", "starship_family_component", "fatty_acid_synthase", "polyketide_synthase", "type_iii_polyketide_synthase", "nonribosomal_peptide_synthetase", "nrps_like", "terpene_cyclase", "dmats_prenyltransferase",
                 "isocyanide_synthase", "domesticated_transposase", "transposable_element"]
        assert self.ORDER[: len(first)] == first
        stress = ["arsenic_resistance_enzyme", "arsenite_efflux_transporter", "heavy_metal_atpase", "chromate_transporter", "formaldehyde_detoxification_enzyme",
                  "formaldehyde_activating_enzyme", "metallothionein", "phytochelatin_synthase"]
        # a spore killer outranks the kinase class, then the stress classes, and all of them come before the tailoring and the transport classes
        assert at("transposable_element") < at("spore_killer") < min(at(c) for c in stress)
        assert max(at(c) for c in stress) < at("cytochrome_p450") < at("methyltransferase") < at("transcription_factor")
        assert max(at(c) for c in stress) < min(at(c) for c in ("mfs_transporter", "abc_transporter", "secondary_transporter", "p_type_atpase", "tcdb_transport_system"))
        # the kinase class is after the transcription-factor class and before the other_enzymatic classes
        assert at("transcription_factor") < at("protein_kinase") < min(at(c) for c in ("adenylate_forming_enzyme", "plp_dependent_enzyme", "atp_grasp_enzyme", "peptidase", "carbohydrate_active_enzyme"))
        assert at("spore_killer") < at("protein_kinase")
        for c in ("nlr_like", "het_domain", "helo_domain", "histone_modifying_protein", "chromatin_reader", "dna_repair_replication_protein"):
            assert at("transcription_factor") < at(c) < at("mfs_transporter")

    def test_a_spore_killer_outranks_the_kinase_class(self):
        spok = [dom("PF27653", "IPR060487"), dom("PF00069", "IPR000719")]
        assert role_class(spok) == ("meiotic_drive", "spore_killer")
        assert role_class([dom("PF00069", "IPR000719")]) == ("signaling", "protein_kinase")
        assert role_class([signature("PTHR37171")]) == ("unknown_conserved", None)  # a PANTHER family is the entry's member: InterPro's entry names it, the row's `interpro` qualifier is what matches
        # the class is the SPOK_N domain alone: the family entry over the same drivers (IPR052396) also matches proteins of a third of a
        # driver's length, so it gives no class of its own and such a gene keeps the role its other evidence gives it
        assert role_class([pfam("PF99999", interpro="IPR052396")]) == ("unknown_conserved", None)
        assert role_class([dom("PF27653", "IPR060487")]) == ("meiotic_drive", "spore_killer")  # the domain alone

    @pytest.mark.parametrize(
        ("rows", "klass"),
        [
            ([dom("PF05729", "IPR007111")], "nlr_like"),
            ([dom("PF00931", "IPR002182")], "nlr_like"),
            ([pfam("PF99999", interpro="IPR053137")], "nlr_like"),
            ([dom("PF24883", "IPR056884")], "nlr_like"),
            ([signature("PTHR35205")], "nlr_like"),
            ([dom("PF06985", "IPR010730")], "het_domain"),
            ([signature("PTHR10622")], "het_domain"),
            ([dom("PF14479", "IPR029498")], "helo_domain"),
            ([dom("PF11558", "IPR021084")], "helo_domain"),
        ],
    )
    def test_the_nonself_recognition_families(self, rows, klass):
        assert role_class(rows) == ("nonself_recognition", klass)

    EXPECTED_OVERRIDES = ("nlr_like", "het_domain", "helo_domain", "protein_kinase", "chromatin_reader", "histone_modifying_protein")

    def test_starfish_outranks_an_expected_class_with_no_p5_conflict(self):
        """The NLR, HET, HeLo, kinase, chromo and JmjC classes are starfish's own families under another name (P5 ``expected_class_overrides``): the role is the machinery's and no conflict is recorded."""
        captain = ev("context_ingest", "starship_captain", "captain:YR1")
        for row, label in (
            (dom("PF05729", "IPR007111"), "NLR-like protein"),
            (dom("PF06985", "IPR010730"), "HET"),
            (dom("PF14479", "IPR029498"), "HeLo"),
            (dom("PF00069", "IPR000719"), "protein kinase"),
            (dom("PF00385", "IPR023780"), "chromatin-reading protein"),
            (dom("PF02373", "IPR003347"), "histone-modifying protein"),
        ):
            gene = one([captain, row])
            assert (gene.role, gene.protein_class) == ("starship_machinery", "starship_captain"), label
            assert not gene.conflicts, label
            assert label.split()[0].lower() in gene.summary.lower(), label  # the class is still named in the sentence of the classes in the gene's evidence
        assert set(self.EXPECTED_OVERRIDES) == set(SHIPPED.policy("P5")["expected_class_overrides"]["classes"])

    def test_starfish_outranking_any_other_class_a_reference_or_a_core_call_is_still_a_p5_conflict(self):
        captain = ev("context_ingest", "starship_captain", "captain:YR1")
        for row, said in (
            (pfam("PF00067"), "tailoring"),  # a class that is not on the list
            (dom("PF27653", "IPR060487"), "meiotic_drive"),  # a spore killer: not on the list
            (pfam("PF99999", interpro="IPR014063"), "stress_resistance"),
            (dom("PF00533", "IPR001357"), "dna_chromatin"),  # a DNA repair class: not on the list
            (core("antiSMASH"), "scaffold_biosynthesis"),
        ):
            gene = one([captain, row])
            assert gene.role == "starship_machinery" and [c.policy for c in gene.conflicts] == ["P5"], said
            assert said in gene.conflicts[0].note, said
        # the expected class and an unexpected one together: the conflict names the unexpected one alone
        both = one([captain, dom("PF05729", "IPR007111"), pfam("PF00067")])
        assert [c.policy for c in both.conflicts] == ["P5"] and "tailoring" in both.conflicts[0].note and "nonself_recognition" not in both.conflicts[0].note

    def test_an_expected_class_is_not_a_class_of_its_own_for_the_ec_veto_of_a_starfish_gene(self):
        """A starfish family gene's accepted EC is vetoed by its own class (the class states no EC); an NLR-like class that states none either (no prefix, ``enzyme: true``) would let one through:
        it must not for a gene P5 gave the role, and it must not veto an EC of a gene no starfish row gave the role."""
        from test_ec_consensus import NOM, egg_ec, hitec_ec

        family_gene = ev("context_ingest", "starship_family_gene", "nlr:pfam", qualifiers={"component_source": "pfam", "component_family": "NLR", "component_id": "NLR1"})
        ecs = [egg_ec("3.2.1.4"), hitec_ec("3.2.1.4")]
        runs = [*ALL_DONE, done("ec_predictor_hitec")]
        base = gene_of(place([family_gene, *ecs], nomenclature=NOM, tool_runs=runs))
        with_nlr = gene_of(place([family_gene, dom("PF05729", "IPR007111"), *ecs], nomenclature=NOM, tool_runs=runs))
        assert base.ec == with_nlr.ec == [] and [c.policy for c in base.conflicts] == [c.policy for c in with_nlr.conflicts] == ["P17"]
        free = gene_of(place([dom("PF05729", "IPR007111"), *ecs], nomenclature=NOM, tool_runs=runs))
        assert free.protein_class == "nlr_like" and free.ec == ["EC:3.2.1.4"] and not [c for c in free.conflicts if c.policy == "P17"]

    def test_the_loader_refuses_a_p5_list_that_names_an_unknown_or_a_starship_class(self):
        old = "      classes: [nlr_like, het_domain, helo_domain, protein_kinase, chromatin_reader, histone_modifying_protein]\n"
        assert old in POLICIES
        for new in (
            "      classes: [nlr_like, no_such_class]\n",
            "      classes: [nlr_like, starship_family_component]\n",
            "      classes: [nlr_like, nlr_like]\n",
            "      classes: nlr_like\n",
        ):
            with pytest.raises(rc.ReconciliationResourceError, match="expected_class_overrides"):
                resources_with(policies=POLICIES.replace(old, new, 1))
        without = POLICIES.replace(old, "", 1).replace("    expected_class_overrides:\n      curation_status: proposed\n", "", 1)
        with pytest.raises(rc.ReconciliationResourceError, match="expected_class_overrides"):
            resources_with(policies=without)
        # the list is data: an empty one restores the conflict
        narrower = resources_with(policies=POLICIES.replace(old, "      classes: [het_domain]\n", 1))
        gene = one([ev("context_ingest", "starship_captain", "captain:YR1"), dom("PF05729", "IPR007111")], res=narrower)
        assert [c.policy for c in gene.conflicts] == ["P5"]

    def test_a_transcription_factor_call_keeps_regulation_over_the_classes_after_it(self):
        for other in (dom("PF00069", "IPR000719"), dom("PF05729", "IPR007111"), dom("PF02373", "IPR003347"), dom("PF00385", "IPR023780")):
            gene = one([*tf_call(), other])
            assert (gene.role, gene.protein_class) == ("regulation", "transcription_factor"), other.feature_id

    def test_a_transposon_class_is_listed_earlier_so_a_chromodomain_on_a_retrotransposon_protein_stays_te_derived(self):
        assert role_class([pfam("PF00078"), dom("PF00385", "IPR023780")]) == ("te_derived", "transposable_element")
        assert role_class([dom("PF00385", "IPR023780")]) == ("dna_chromatin", "chromatin_reader")

    def test_the_nlr_like_class_keeps_its_role_under_a_miner_s_core_call_and_another_class_does_not(self):
        # a class the class map marks core_compatible keeps its own role against a core call, and no conflict is recorded (P10 core_compatible_class_keeps_role)
        gene = one([core("antiSMASH"), pfam("PF99999", interpro="IPR053137")])
        assert gene.role == "nonself_recognition" and gene.protein_class == "nlr_like" and not [c for c in gene.conflicts if c.policy == "P10"]
        # ... another new class, a specific one, loses the role to the core call, which is a P10 conflict as for every class
        other = one([core("antiSMASH"), dom("PF00069", "IPR000719")])
        assert other.role == "scaffold_biosynthesis" and other.protein_class == "protein_kinase" and [c.policy for c in other.conflicts] == ["P10"]

    def test_the_kinase_class_takes_the_kinase_domains_and_not_the_folds_the_user_left_out(self):
        for entry in ("IPR000719", "IPR040976", "IPR004166", "IPR005467", "IPR001245", "IPR050285", "IPR050660", "IPR050956"):
            assert role_class([pfam("PF99999", interpro=entry)])[0] == "signaling", entry
        for left_out in (dom("PF01636", "IPR002575"), dom("PF02518", "IPR003594"), pfam("SSF56112", interpro="IPR011009", member="SUPERFAMILY")):
            assert role_class([left_out])[0] != "signaling", left_out.feature_id
        assert role_class([assigned("K08832", "serine/threonine-protein kinase SRPK3 [EC:2.7.11.1]", ecs=["2.7.11.1"])]) == ("signaling", "protein_kinase")

    def test_a_ko_counts_only_when_kofamscan_assigned_it(self):
        assert role_class([assigned("K03325", "arsenite transporter")])[1] == "arsenite_efflux_transporter"
        assert role_class([egg_ko("K03325")])[1] is None  # eggNOG-mapper's KO alone names no class
        candidate = ev("kofamscan", "kegg_ko_candidate", "K03325", "G1", level_hint="E4", qualifiers={"assigned": False})
        assert role_class([candidate])[1] is None  # below its threshold: evidence, no class

    @pytest.mark.parametrize(
        ("rows", "klass"),
        [
            ([assigned("K11811", "arsenical resistance protein ArsH")], "arsenic_resistance_enzyme"),
            ([assigned("K03741", "arsenate reductase (thioredoxin) [EC:1.20.4.4]", ecs=["1.20.4.4"])], "arsenic_resistance_enzyme"),
            ([pfam("PF99999", interpro="IPR026669")], "arsenic_resistance_enzyme"),
            ([pfam("PF99999", interpro="IPR014063")], "arsenic_resistance_enzyme"),
            ([assigned("K00121", "S-(hydroxymethyl)glutathione dehydrogenase / alcohol dehydrogenase [EC:1.1.1.284 1.1.1.1]")], "formaldehyde_detoxification_enzyme"),
            ([assigned("K01070", "S-formylglutathione hydrolase [EC:3.1.2.12]")], "formaldehyde_detoxification_enzyme"),
        ],
    )
    def test_an_enzyme_that_detoxifies_reads_stress_resistance(self, rows, klass):
        assert role_class(rows) == ("stress_resistance", klass)

    @pytest.mark.parametrize(
        ("rows", "klass"),
        [
            ([pfam("PF99999", interpro="IPR014185")], "formaldehyde_activating_enzyme"),  # the narrow family (HAMAP, PIRSF, NCBIFAM), EC 4.4.1.22
            ([pfam("PF99999", interpro="IPR057193")], "metallothionein"),  # a non-enzyme: it binds the metal with its cysteines
            ([pfam("PF99999", interpro="IPR007719")], "phytochelatin_synthase"),
        ],
    )
    def test_a_protein_that_detoxifies_or_sequesters_a_toxic_compound_reads_stress_resistance(self, rows, klass):
        """The third enzyme of the glutathione-dependent formaldehyde pathway and the two metal-sequestration families: the role is what the
        protein does to the toxic compound, so a protein that binds the metal instead of turning it over takes it too."""
        assert role_class(rows) == ("stress_resistance", klass)
        by_id = {k.id: k for k in SHIPPED.classes}
        assert by_id["metallothionein"].enzyme is False and by_id["metallothionein"].ec_prefixes == () and by_id["metallothionein"].product_name is None
        assert by_id["formaldehyde_activating_enzyme"].ec_prefixes == ("4.",) and by_id["phytochelatin_synthase"].ec_prefixes == ("2.",)

    def test_the_broad_entry_beside_a_narrow_stress_family_gives_no_class(self):
        # the CENP-V/GFA domain also names centromere protein V (39,117 proteins), and the metallothionein domain is a homologous
        # superfamily: neither says which protein this is, so a gene that carries one keeps the role its other evidence gives it
        for left_out in (pfam("PF99999", interpro="IPR006913"), pfam("PF99999", interpro="IPR017854")):
            assert role_class([left_out]) == ("unknown_conserved", None), left_out.feature_id

    @pytest.mark.parametrize(
        ("rows", "klass", "tc_row"),
        [
            ([pfam("PF99999", interpro="IPR004706")], "arsenite_efflux_transporter", tc("2.A.59.1", level="subfamily")),
            ([assigned("K03325", "arsenite transporter")], "arsenite_efflux_transporter", tc("2.A.59.1", level="subfamily")),
            ([pfam("PF99999", interpro="IPR027256")], "heavy_metal_atpase", tc("3.A.3.5", level="subfamily", tc_class="3")),
            ([signature("TIGR01511", member="NCBIFAM")], "heavy_metal_atpase", tc("3.A.3.5", level="subfamily", tc_class="3")),
            ([dom("PF00403", "IPR006121")], "heavy_metal_atpase", tc("3.A.3.5", level="subfamily", tc_class="3")),
            ([dom("PF02417", "IPR003370")], "chromate_transporter", tc("2.A.51.1", level="subfamily")),
        ],
    )
    def test_a_pump_that_exports_a_toxic_compound_keeps_the_role_transport_under_its_own_class(self, rows, klass, tc_row):
        """The user's decision of 2026-11-20: the mechanism is transport and the resistance is its consequence. The class is the specific one, the role is P7's transport role: it needs the TCDB call and the
        membrane segment like any transport role, and a gene that fails the gate keeps its class and carries ``transport_role_withheld``."""
        passing = one([*rows, tc_row, *tm(n=8)])
        assert (passing.role, passing.protein_class) == ("transport", klass) and not passing.flag_names - {"tm_unchecked"}
        failing = one(rows)
        assert (failing.role, failing.protein_class) == ("unknown_conserved", klass) and "transport_role_withheld" in failing.flag_names
        no_helix = one([*rows, tc_row, *tm(n=0)])
        assert no_helix.role != "transport" and "transport_role_withheld" in no_helix.flag_names and no_helix.protein_class == klass

    def test_the_pump_classes_stay_ahead_of_the_generic_transport_classes_so_the_class_and_the_name_are_the_specific_ones(self):
        tcdb = tc("3.A.3.5", level="subfamily", tc_class="3")
        gene = one([pfam("PF00122"), pfam("PF99999", interpro="IPR027256"), tcdb, *tm(n=8)])
        assert (gene.role, gene.protein_class) == ("transport", "heavy_metal_atpase")
        generic = one([pfam("PF00122"), tcdb, *tm(n=8)])
        assert generic.role == "transport" and generic.protein_class == "p_type_atpase"

    def test_an_arsenite_methyltransferase_and_a_formaldehyde_dehydrogenase_read_stress_resistance_and_not_tailoring_or_an_enzyme_of_no_role(self):
        methylase = one([dom("PF08241", "IPR029063"), pfam("PF99999", interpro="IPR026669")])
        assert (methylase.role, methylase.protein_class) == ("stress_resistance", "arsenic_resistance_enzyme")
        assert role_class([dom("PF08241", "IPR029063")]) == ("tailoring", "methyltransferase")
        mdr = one([assigned("K00121", "S-(hydroxymethyl)glutathione dehydrogenase / alcohol dehydrogenase [EC:1.1.1.284 1.1.1.1]"), pfam("PF08240")])
        assert mdr.role == "stress_resistance"

    def test_the_general_ion_homeostasis_and_the_broad_families_are_no_determinant(self):
        for left_out in (pfam("PF01545"), pfam("PF00394"), pfam("PF04828"), pfam("PF99999", interpro="IPR014183"), signature("PIRSF000350", member="PIRSF")):
            assert role_class([left_out])[0] != "stress_resistance", left_out.feature_id
        assert role_class([assigned("K03396", "S-(hydroxymethyl)glutathione synthase [EC:4.4.1.22]", ecs=["4.4.1.22"])])[1] is None  # no class: the user left the GFA family out

    @pytest.mark.parametrize(
        ("rows", "klass"),
        [
            ([dom("PF02373", "IPR003347")], "histone_modifying_protein"),
            ([dom("PF00856", "IPR001214")], "histone_modifying_protein"),
            ([pfam("PF99999", interpro="IPR050690")], "histone_modifying_protein"),
            ([dom("PF00439", "IPR001487")], "chromatin_reader"),
            ([dom("PF00385", "IPR023780")], "chromatin_reader"),
            ([pfam("PF99999", interpro="IPR051219")], "chromatin_reader"),
            ([dom("PF00533", "IPR001357")], "dna_repair_replication_protein"),
            ([dom("PF04098", "IPR041247")], "dna_repair_replication_protein"),
            ([assigned("K07466", "replication factor A1")], "dna_repair_replication_protein"),
            ([assigned("K15255", "ATP-dependent DNA helicase PIF1 [EC:5.6.2.3]", ecs=["5.6.2.3"])], "dna_repair_replication_protein"),
        ],
    )
    def test_the_chromatin_and_dna_classes(self, rows, klass):
        assert role_class(rows) == ("dna_chromatin", klass)

    def test_what_the_chromatin_and_dna_classes_leave_out(self):
        for left_out in (pfam("PF00078"), pfam("PF05970"), pfam("PF00098"), pfam("PF00075")):  # a reverse transcriptase; the PIF1-like helicase family; the CCHC knuckle and RNase H (a transposon class, T788)
            assert role_class([left_out])[0] != "dna_chromatin", left_out.feature_id
        for ko in ("K03701", "K03593", "K11493"):  # a bacterial UvrA, a chromosome-partitioning ATPase, RCC1: none is DNA repair or replication of a fungus
            assert role_class([assigned(ko, "x")])[0] != "dna_chromatin", ko

    def test_the_new_classes_leave_the_integrity_and_the_ec_check_of_a_gene_that_gains_one_as_they_were(self):
        """``enzyme: true`` on every class of T826 but the two transporters, so a gene that gains a class keeps ``not_assessed`` and an accepted EC is checked against the prefixes it states."""
        by_id = {k.id: k for k in SHIPPED.classes}
        for klass in ("spore_killer", "nlr_like", "het_domain", "helo_domain", "protein_kinase", "histone_modifying_protein", "chromatin_reader", "dna_repair_replication_protein",
                      "arsenic_resistance_enzyme", "heavy_metal_atpase", "formaldehyde_detoxification_enzyme"):
            assert by_id[klass].enzyme is True, klass
        for klass in ("arsenite_efflux_transporter", "chromate_transporter"):
            assert by_id[klass].enzyme is False and by_id[klass].ec_prefixes == ("7.",), klass
        # no class of T826 but the two transporters states ec_prefixes: a family is no statement about a reaction, so an accepted EC stays (`enzyme: true`, no prefix, vetoes nothing)
        assert [k for k in ("nlr_like", "het_domain", "helo_domain", "protein_kinase", "spore_killer", "histone_modifying_protein", "chromatin_reader", "dna_repair_replication_protein",
                            "arsenic_resistance_enzyme", "formaldehyde_detoxification_enzyme") if by_id[k].ec_prefixes] == []
        assert by_id["nlr_like"].core_compatible is True
        assert one([dom("PF00069", "IPR000719")]).integrity == "not_assessed"


# --------------------------------------------------------------------------- P20's four steps


class TestTheFourStepsForAGeneWithNoRoleVote:
    def test_4a_a_confirmed_e1_reference_named_as_a_transcription_factor_gives_regulation(self):
        named = named_reference("Zn(2)-C6 fungal-type transcription factor clcA")
        gene = one([pfam("PF99999"), named])
        assert gene.role == "regulation" and gene.protein_class is None and "which is named as a transcription factor (P12, P20 step 4a)" in gene.summary
        assert named.evidence_id in gene.evidence_ids
        # a reference named otherwise gives no regulation (step 4d: a known function with no sign of an enzyme)
        assert one([pfam("PF99999"), named_reference("Secondary metabolism regulator LAE1")]).role == "other_cellular"
        assert one([pfam("PF99999"), named_reference("General transcription factor 3C polypeptide 1")]).role == "other_cellular"

    @pytest.mark.parametrize(
        ("name", "gives"),
        [
            ("Gti1/Pac2 family transcription factor", True),
            ("C6 transcription factor GliZ", True),
            ("transcription factor CP2 and related proteins", True),
            ("transcriptional regulatory protein GAL4", True),
            ("transcription regulator galc", True),
            ("transcription initiation factor TFIID subunit 5", False),
            ("transcription initiation factor TFIID TATA-box-binding protein", False),
            ("general transcription factor 3C polypeptide 1", False),
            ("Secondary metabolism regulator LAE1", False),
            ("zinc finger protein 106", False),
        ],
    )
    def test_4a_the_name_patterns_of_the_policy_on_a_kofamscan_ko(self, name, gives):
        gene = one([pfam("PF99999"), assigned("K99999", name)])
        assert (gene.role == "regulation") is gives, name
        if gives:
            assert "the KofamScan ortholog K99999" in gene.summary

    def test_4a_only_a_kofamscan_assigned_ko_counts_and_a_transcription_factor_call_still_decides(self):
        assert one([pfam("PF99999"), egg_ko("K21631")]).role == "unknown_conserved"  # eggNOG's KO has no definition here and is no KofamScan row
        called = one([*tf_call(), assigned("K99999", "transcription initiation factor TFIID subunit 5")])
        assert (called.role, called.protein_class) == ("regulation", "transcription_factor") and "step 4a" not in called.summary
        # the TF call decides even where a name says otherwise
        assert one([*tf_call(), assigned("K99999", "protein kinase C")]).protein_class == "transcription_factor"

    def test_4b_a_protein_kinase_go_term_gives_signaling_before_the_enzyme_signs(self):
        rows = [pfam("PF99999"), go_row("GO:0004674"), kofam_ec(ecs=["2.7.11.1"]), go_row("GO:0016491")]
        gene = one(rows)
        assert (gene.role, gene.protein_class) == ("signaling", None) and "P20 step 4b" in gene.summary
        assert one([pfam("PF99999"), go_row("GO:0016301")]).role == "other_enzymatic"  # kinase activity in general
        assert one(rows, ontology=None).role == "other_enzymatic"  # without the ontology the kinase step is not assessed; the enzyme signs still decide

    def test_4a_comes_before_4b_and_4b_before_4c_and_4c_before_4d(self):
        tf_name = assigned("K99999", "Gti1/Pac2 family transcription factor")
        kinase = go_row("GO:0004672")
        enzyme = kofam_ec("K09998", ecs=["2.3.1.85"])
        cellular = swiss(claims=("activity",), text="A protein.")
        assert one([pfam("PF99999"), tf_name, kinase, enzyme, cellular]).role == "regulation"
        assert one([pfam("PF99999"), kinase, enzyme, cellular]).role == "signaling"
        assert one([pfam("PF99999"), enzyme, cellular]).role == "other_enzymatic"
        assert one([pfam("PF99999"), cellular]).role == "other_cellular"
        assert one([pfam("PF99999")]).role == "unknown_conserved"  # known only by a family or a domain name

    def test_4d_a_confirmed_e1_reference_with_no_enzyme_sign_gives_other_cellular(self):
        gene = one([pfam("PF99999"), swiss(claims=("localisation",), text="Component of the nuclear pore.")])
        assert gene.role == "other_cellular" and (gene.level, gene.reaction_class) == ("E1", None)
        assert "a confirmed E1 reference with no sign that the protein is an enzyme (P20 step 4d)" in gene.summary

    def test_4d_a_kofamscan_ko_with_an_informative_definition_gives_other_cellular_and_an_uninformative_one_does_not(self):
        assert one([pfam("PF99999"), assigned("K11593", "eukaryotic translation initiation factor 2C")]).role == "other_cellular"
        for definition in ("uncharacterized protein", "hypothetical protein", "putative uncharacterized protein", "uncharacterised protein C7orf26", "protein of unknown function DUF1234", "DUF2345 family protein", ""):
            assert one([pfam("PF99999"), assigned("K99998", definition)]).role == "unknown_conserved", definition
        assert one([pfam("PF99999"), egg_ko("K11593")]).role == "unknown_conserved"  # eggNOG's KO is no KofamScan row

    def test_4d_leaves_alone_a_gene_with_an_enzyme_sign_and_a_gene_whose_transport_vote_p7_withheld(self):
        # an enzyme sign: the definition names an EC, so step 4c gives other_enzymatic
        assert one([pfam("PF99999"), assigned("K11593", "kinase-like enzyme [EC:2.3.1.85]", ecs=["2.3.1.85"])]).role == "other_enzymatic"
        # a class that would give transport, withheld for want of a transmembrane segment and a vote: the gene is not moved
        withheld = one([pfam("PF07690"), swiss(claims=("localisation",), text="Transporter.")])
        assert withheld.role == "unknown_conserved" and "transport_role_withheld" in withheld.flag_names

    def test_the_record_counts_each_step(self):
        rows = [pfam("PF99999", "G1"), assigned("K99999", "Gti1/Pac2 family transcription factor", "G1"), pfam("PF99999", "G2"), go_row("GO:0004672", "G2"), pfam("PF99999", "G3"),
                kofam_ec("K09998", "G3", ["2.3.1.85"]), pfam("PF99999", "G4"), swiss("G4", claims=("activity",), text="A protein."), pfam("PF99999", "G5")]
        record = place(rows, ["G1", "G2", "G3", "G4", "G5"]).summary["enzyme_role"]
        assert record["by_step"] == {"4a": 1, "4b": 1, "4c": 1, "4d": 1} and record["genes_moved"] == 4 and record["rule_version"] == "2"
        assert record["by_final_role"] == {"other_cellular": 1, "other_enzymatic": 1, "regulation": 1, "signaling": 1}

    def test_a_role_a_class_a_core_call_or_the_captain_gives_stands_over_every_step(self):
        for rows, role in (([pfam("PF00067"), go_row("GO:0004672")], "tailoring"), ([core("antiSMASH"), go_row("GO:0004672")], "scaffold_biosynthesis"),
                           ([ev("context_ingest", "starship_captain", "captain:YR1"), go_row("GO:0004672")], "starship_machinery")):
            assert one(rows).role == role


class TestAKoGivesARoleOnlyAtRank1:
    """An assigned KofamScan KO counts for a role of T826 (a class of the class map, step 4a, step 4d) only when it is the protein's best-scoring KofamScan hit (``rank_by_score`` 1)."""

    def test_a_class_ko_at_another_rank_or_with_no_rank_gives_no_class(self):
        for ko, definition, klass in (
            ("K08832", "serine/threonine-protein kinase SRPK3", "protein_kinase"),
            ("K10838", "xeroderma pigmentosum group C-complementing protein", "dna_repair_replication_protein"),
            ("K00121", "S-(hydroxymethyl)glutathione dehydrogenase / alcohol dehydrogenase", "formaldehyde_detoxification_enzyme"),
            ("K03325", "arsenite transporter", "arsenite_efflux_transporter"),
        ):
            assert role_class([assigned(ko, definition)])[1] == klass, ko
            assert role_class([assigned(ko, definition, rank=2)])[1] is None, ko
            assert role_class([assigned(ko, definition, rank=4)])[1] is None, ko
            assert role_class([assigned(ko, definition, rank=None)])[1] is None, ko  # a row that records no rank is not known to be the best

    def test_step_4a_and_step_4d_read_an_assigned_ko_at_rank_1_alone(self):
        tf = "Gti1/Pac2 family transcription factor"
        assert one([pfam("PF99999"), assigned("K21631", tf)]).role == "regulation"
        assert one([pfam("PF99999"), assigned("K21631", tf, rank=3)]).role == "unknown_conserved"
        assert one([pfam("PF99999"), assigned("K21631", tf, rank=None)]).role == "unknown_conserved"
        assert one([pfam("PF99999"), assigned("K11593", "eukaryotic translation initiation factor 2C")]).role == "other_cellular"
        assert one([pfam("PF99999"), assigned("K11593", "eukaryotic translation initiation factor 2C", rank=2)]).role == "unknown_conserved"
        assert one([pfam("PF99999"), assigned("K11593", "eukaryotic translation initiation factor 2C", rank=None)]).role == "unknown_conserved"
        # a rank-1 KO still wins over a lower-ranked one named as a transcription factor: the gate is per KO
        two = one([pfam("PF99999"), assigned("K21631", tf, rank=2), assigned("K11593", "eukaryotic translation initiation factor 2C")])
        assert two.role == "other_cellular"

    def test_a_lower_ranked_ko_still_reads_as_an_enzyme_sign_and_in_p4(self):
        """The gate is T826's: step 4c's enzyme sign (T825), P4 and the product naming read every assigned KO as before."""
        gene = one([pfam("PF99999"), assigned("K99997", "kinase-like enzyme [EC:2.3.1.85]", ecs=["2.3.1.85"], rank=4)])
        assert gene.role == "other_enzymatic" and "KofamScan K99997" in gene.summary

    def test_the_loader_refuses_a_policy_with_no_rank_rule_or_a_bad_one(self):
        old = "      ko_rank: {qualifier: rank_by_score, max: 1, curation_status: reviewed}\n"
        assert old in POLICIES
        for new in (
            "",
            "      ko_rank: {qualifier: rank_by_score, max: 0, curation_status: reviewed}\n",
            "      ko_rank: {qualifier: rank_by_score, max: 1}\n",
            "      ko_rank: {max: 1, curation_status: reviewed}\n",
        ):
            with pytest.raises(rc.ReconciliationResourceError, match="fallbacks.ko_rank"):
                resources_with(policies=POLICIES.replace(old, new, 1))
        # a policy that raises the rank to 2 is the user's to decide: it is data and the rule follows it
        wider = resources_with(policies=POLICIES.replace(old, "      ko_rank: {qualifier: rank_by_score, max: 2, curation_status: reviewed}\n", 1))
        assert one([pfam("PF99999"), assigned("K11593", "eukaryotic translation initiation factor 2C", rank=2)], res=wider).role == "other_cellular"

    def test_every_ko_identifier_of_the_new_classes_states_the_rank_gate(self):
        document = yaml.safe_load(CLASS_MAP_TEXT)
        checked = 0
        for klass in document["classes"]:
            for feature in (klass.get("match") or {}).get("any", {}).get("feature", []):
                if feature["type"] == "kegg_ko" and klass["id"] in {
                    "arsenic_resistance_enzyme", "arsenite_efflux_transporter", "chromate_transporter", "formaldehyde_detoxification_enzyme", "protein_kinase", "dna_repair_replication_protein",
                }:
                    assert feature["qualifier"] == {"assigned": [True], "rank_by_score": [1]}, klass["id"]
                    checked += 1
        assert checked == 6


# --------------------------------------------------------------------------- P19 role_move


def vir_run(rows, *, host: str = "unknown", res: rc.Resources | None = None, genes: list[str] | None = None, **kwargs):
    return axis_run(rows, host=host, res=res or SHIPPED, runs=CLASSIFIER_RUNS, genes=genes, **kwargs)


class TestAVirulenceRoleFromASupportedAssociation:
    SUPPORT = staticmethod(lambda gene="G1": [family(gene)])  # a curated virulence-associated family at E3: supported once the gate is open (the shipped one is)

    #: (rows that give the gene its role without the axis, that role)
    MOVED = {
        "unknown": [ev("interproscan_ingest", "domain", "mobidb-lite", level_hint="E5", qualifiers={"member": "MobiDB-lite"})],
        "unknown_conserved": [pfam("PF99999")],
        "other_enzymatic": [pfam("PF00155")],
        "other_cellular": [pfam("PF99999"), swiss(claims=("activity",), text="A protein.")],
        "signaling": [dom("PF00069", "IPR000719")],
        "dna_chromatin": [dom("PF02373", "IPR003347")],
    }
    KEPT = {
        "scaffold_biosynthesis": [core("antiSMASH")],
        "tailoring": [pfam("PF00067")],
        "activation_processing": [pfam("PF01648")],
        "regulation": tf_call(),
        "starship_machinery": [ev("context_ingest", "starship_captain", "captain:YR1")],
        "te_derived": [pfam("PF00078")],
        "meiotic_drive": [dom("PF27653", "IPR060487")],
        "nonself_recognition": [dom("PF06985", "IPR010730")],
        "stress_resistance": [pfam("PF99999", interpro="IPR014063")],
    }

    @pytest.mark.parametrize("role", sorted(MOVED))
    def test_a_supported_gene_takes_virulence_over_the_listed_roles(self, role):
        rows = self.MOVED[role]
        before = gene_of(vir_run(rows))
        assert before.role == role and before.virulence is None or before.role == role
        after = gene_of(vir_run([*rows, *self.SUPPORT()]))
        assert after.virulence is not None and after.virulence.association == "supported"
        assert after.role == "virulence", role
        assert "Role from the virulence axis: association supported at E3" in after.summary and "(P19)" in after.summary
        # nothing but the role (and what the role says) changes
        a, b = before.model_dump(mode="json"), after.model_dump(mode="json")
        for field in ("role", "summary", "virulence", "evidence_ids", "tools_run"):
            a.pop(field), b.pop(field)
        assert a == b

    @pytest.mark.parametrize("role", sorted(KEPT))
    def test_it_never_replaces_the_roles_the_user_keeps(self, role):
        rows = self.KEPT[role]
        after = gene_of(vir_run([*rows, *self.SUPPORT()]))
        assert after.virulence is not None and after.virulence.association == "supported" and after.role == role

    def test_a_gene_no_other_row_informs_stands_at_e5_with_the_role_virulence(self):
        gene = gene_of(vir_run([*self.SUPPORT()]))
        assert (gene.role, gene.level) == ("virulence", "E5") and gene.protein_class is None

    def test_a_candidate_a_tested_negative_a_classifier_row_and_a_position_give_nothing(self):
        base = [pfam("PF99999")]
        for extra, association in (
            ([classifier()], "candidate"),
            ([phi(polarity="negative", phenotype="unaffected pathogenicity")], "tested_negative"),
            ([family(klass="context_only", accession="PF00293", label="NUDIX")], "none"),
            ([cargo()], "none"),
        ):
            gene = gene_of(vir_run([*base, *extra]))
            assert gene.role == "unknown_conserved" and (gene.virulence is None or gene.virulence.association == association), association

    def test_a_supported_association_the_release_gate_withholds_is_a_candidate_and_gives_nothing(self):
        text = re.sub(r'^        "3": \{date: "2026-11-07".*\n', "", POLICIES, count=1, flags=re.M)  # measurement 3 unrecorded: the unknown host needs 1, 2 and 3
        assert text != POLICIES
        closed = resources_with(policies=text)
        gene = gene_of(vir_run([pfam("PF99999"), *self.SUPPORT()], res=closed))
        assert gene.virulence is not None and gene.virulence.association == "candidate" and gene.role == "unknown_conserved"

    def test_a_cluster_role_a_supported_gene_keeps_counts_in_its_cluster(self):
        result = vir_run([pfam("PF99999", "G1"), *self.SUPPORT("G1"), pfam("PF00067", "G2"), *self.SUPPORT("G2")], genes=["G1", "G2"])
        counts_ = result.bgcs[0].role_counts
        assert counts_["virulence"] == 1 and counts_["tailoring"] == 1 and counts_["unknown_conserved"] == 0
        assert result.summary["enzyme_role"]["role_moves"] == {"virulence": {"unknown_conserved": 1}}

    def test_the_move_is_data_and_the_loader_refuses_a_list_that_replaces_a_role_the_user_keeps(self):
        assert "      from_roles: [unknown, unknown_conserved, other_enzymatic, other_cellular, signaling, dna_chromatin, housekeeping_likely]\n" in POLICIES
        for kept in sorted(vax.NEVER_REPLACED_BY_VIRULENCE):
            text = POLICIES.replace("housekeeping_likely]\n    # The annotators whose done", f"housekeeping_likely, {kept}]\n    # The annotators whose done", 1)
            assert text != POLICIES
            with pytest.raises(rc.ReconciliationResourceError, match="role_move.from_roles"):
                resources_with(policies=text)
        for old, new, says in (
            ("      association: supported\n", "      association: candidate\n", "role_move gives the role virulence and only from the association supported"),
            ("      role: virulence\n      association", "      role: transport\n      association", "role_move gives the role virulence"),
        ):
            with pytest.raises(rc.ReconciliationResourceError, match=says):
                resources_with(policies=POLICIES.replace(old, new, 1))
        for needed in ("transport", "regulation", "meiotic_drive", "nonself_recognition", "stress_resistance", "resistance_immunity", "tailoring", "scaffold_biosynthesis", "te_derived", "starship_machinery"):
            assert needed in vax.NEVER_REPLACED_BY_VIRULENCE
        assert vax.NEVER_REPLACED_BY_VIRULENCE.isdisjoint(SHIPPED.virulence.move_from_roles)

    def test_moved_role_is_a_pure_function_of_the_block(self):
        rule = SHIPPED.virulence
        block = gene_of(vir_run([pfam("PF99999"), *self.SUPPORT()])).virulence
        assert vax.moved_role(rule, "unknown_conserved", block) == "virulence"
        assert vax.moved_role(rule, "tailoring", block) is None and vax.moved_role(rule, "unknown_conserved", None) is None
        weaker = block.model_copy(update={"association": "candidate"})
        assert vax.moved_role(rule, "unknown_conserved", weaker) is None


# --------------------------------------------------------------------------- P6 candidate_role


class TestAResistanceRoleFromAMatchedCandidate:
    BASE = {
        "unknown": [ev("interproscan_ingest", "domain", "mobidb-lite", level_hint="E5", qualifiers={"member": "MobiDB-lite"})],
        "unknown_conserved": [pfam("PF99999")],
        "tailoring": [pfam("PF00067")],
        "other_enzymatic": [pfam("PF00155")],
        "regulation": tf_call(),
        "transport": [],  # filled below with a TCDB-backed membrane gene
        "signaling": [dom("PF00069", "IPR000719")],
        "stress_resistance": [pfam("PF99999", interpro="IPR014063")],
        "nonself_recognition": [dom("PF06985", "IPR010730")],
        "dna_chromatin": [dom("PF02373", "IPR003347")],
        "activation_processing": [pfam("PF01648")],
    }
    EXCEPT = {
        "starship_machinery": [ev("context_ingest", "starship_captain", "captain:YR1")],
        "te_derived": [pfam("PF00078")],
        "scaffold_biosynthesis": [core("antiSMASH")],
    }

    @pytest.mark.parametrize("role", sorted(r for r, rows in BASE.items() if rows))
    def test_a_matched_candidate_takes_resistance_immunity_over_every_role_but_three(self, role):
        rows = self.BASE[role]
        before = gene_of(block_run(rows))
        assert before.role == role
        result = block_run([*rows, r2_row("G1", panel="matched")])
        gene = gene_of(result)
        assert block_of(result).target_panel_status == "matched" and block_of(result).candidate is True
        assert gene.role == "resistance_immunity", role
        assert "the self-resistance candidate rows" in gene.summary and "documented target family CYP51/ERG11 (P6)" in gene.summary
        a, b = before.model_dump(mode="json"), gene.model_dump(mode="json")
        for field in ("role", "summary", "self_resistance", "evidence_ids"):
            a.pop(field), b.pop(field)
        assert a == b  # the level, class, EC, flags and conflicts are what they were

    @pytest.mark.parametrize("role", sorted(EXCEPT))
    def test_a_starship_gene_a_transposon_gene_and_a_scaffold_enzyme_keep_their_role(self, role):
        result = block_run([*self.EXCEPT[role], r2_row("G1", panel="matched")])
        assert gene_of(result).role == role and block_of(result).target_panel_status == "matched"

    def test_a_gene_that_is_a_matched_candidate_and_has_a_supported_association_is_resistance_immunity(self):
        """Resistance is applied before virulence, and virulence never replaces ``resistance_immunity``."""
        runs = [*RUNS, done("virulence_families"), done("phibase")]
        gene = gene_of(block_run([pfam("PF99999"), family(), r2_row("G1", panel="matched")], runs=runs))
        assert gene.virulence is not None and gene.virulence.association == "supported"
        assert gene.role == "resistance_immunity"

    @pytest.mark.parametrize("panel", ["no_match", "not_read", None])
    def test_a_candidate_the_panel_did_not_match_or_did_not_read_gives_no_role(self, panel):
        gene = gene_of(block_run([pfam("PF99999"), r2_row("G1", panel=panel)]))
        assert gene.role == "unknown_conserved"

    def test_a_colocation_and_a_bacterial_amr_hit_give_no_role(self):
        for row in (r2_row("G1", candidate=False), amr_row("G1")):
            assert gene_of(block_run([pfam("PF99999"), row])).role == "unknown_conserved"
        assert gene_of(block_run([pfam("PF99999"), r2_row("G1", candidate=False, panel="matched")])).role == "unknown_conserved"

    def test_the_rows_that_give_the_role_still_inform_no_level_and_name_no_class(self):
        gene = gene_of(block_run([r2_row("G1", panel="matched", level_hint="E1")]))
        assert gene.role == "resistance_immunity" and (gene.level, gene.protein_class) == ("E5", None)  # a gene no other row informs, at E5

    def test_resistance_role_is_a_pure_function_of_the_block(self):
        rule = SHIPPED.resistance
        block = block_of(block_run([pfam("PF99999"), r2_row("G1", panel="matched")]))
        assert rb.resistance_role(rule, "tailoring", block) == "resistance_immunity" and rb.resistance_role(rule, "te_derived", block) is None
        assert rb.resistance_role(rule, "tailoring", None) is None
        assert rb.resistance_role(rule, "tailoring", block.model_copy(update={"candidate": False})) is None
        assert rb.resistance_role(rule, "tailoring", block.model_copy(update={"target_panel_status": "no_match"})) is None

    @pytest.mark.parametrize(
        ("old", "new", "says"),
        [
            ("      panel_status: matched\n", "      panel_status: no_match\n", "documented-target panel to have matched"),
            ("      feature_type: self_resistance_candidate\n      panel_status", "      feature_type: bgc_colocation\n      panel_status", "candidate_role names self_resistance_candidate alone"),
            ("      feature_type: self_resistance_candidate\n      panel_status", "      feature_type: bacterial_amr_model_hit\n      panel_status", "candidate_role names self_resistance_candidate alone"),
            ("      except_roles: [starship_machinery, te_derived, scaffold_biosynthesis]\n", "      except_roles: [starship_machinery, te_derived]\n", "candidate_role.except_roles holds"),
            ("      except_roles: [starship_machinery, te_derived, scaffold_biosynthesis]\n", "      except_roles: [starship_machinery, te_derived, scaffold_biosynthesis, nothing]\n", "candidate_role.except_roles holds"),
            ("      role: resistance_immunity\n      feature_type", "      role: tailoring\n      feature_type", "candidate_role gives resistance_immunity"),
        ],
    )
    def test_the_loader_refuses_any_other_shape_of_the_exception(self, old, new, says):
        assert old in POLICIES
        with pytest.raises(rc.ReconciliationResourceError, match=says):
            resources_with(policies=POLICIES.replace(old, new, 1))

    def test_the_exception_is_one_block_and_nothing_else_widens_the_guarantee(self):
        text = POLICIES.replace("      except_roles: [starship_machinery, te_derived, scaffold_biosynthesis]\n", "      except_roles: [starship_machinery, te_derived, scaffold_biosynthesis]\n      also: [bgc_colocation]\n", 1)
        with pytest.raises(rc.ReconciliationResourceError, match=r"candidate_role is \{role, feature_type, panel_status, except_roles\}"):
            resources_with(policies=text)
        missing = POLICIES.replace("    candidate_role:\n", "    candidate_role_x:\n", 1)
        with pytest.raises(rc.ReconciliationResourceError, match="candidate_role is"):
            resources_with(policies=missing)
        # the four checks the three types always had still hold: a candidate that is no longer capped is refused
        uncapped = POLICIES.replace("  - {policy: P6, feature_type: self_resistance_candidate, max: E3}\n", "", 1)
        with pytest.raises(rc.ReconciliationResourceError, match="has no cap"):
            resources_with(policies=uncapped)


# --------------------------------------------------------------------------- the families of rule 5 (the table), the loaders and the data


class TestTheVirulenceFamiliesOfT826:
    def test_the_hrmA_associated_families_fire_on_the_animal_track_and_not_on_an_undeclared_host(self):
        from funsuite_bgc_np.bgc_annotate import virulence_family_table as vt

        table = vt.load_table()
        index_unknown = vt.FamilyIndex.of([f for f in table.families if vt.track_gate_reason(f.track, "unknown") is None])
        index_animal = vt.FamilyIndex.of([f for f in table.families if vt.track_gate_reason(f.track, "animal") is None])
        raw = {"interproscan_ingest": {"P": [{"feature_type": "domain", "feature_id": "PF28646", "qualifiers": {"member": "Pfam", "interpro": "IPR062105"}, "level_hint": "E3", "q_start": 1, "q_end": 80}]}}
        assert vt.protein_hits(index_unknown, raw, "P") == []  # the kept batch ran with no host declared: the entries do not fire
        assert [hit.family.id for hit in vt.protein_hits(index_animal, raw, "P")] == ["PF28646"]
        for accession in ("PF28515", "PF28646", "PF28647", "PF30957", "PF28613", "PF11001"):
            [entry] = [f for f in table.families if f.id == accession]
            assert (entry.klass, entry.track, entry.source) == ("virulence_associated", "animal", "domain")

    def test_the_gti1_family_is_both_track_and_fires_without_a_declared_host(self):
        from funsuite_bgc_np.bgc_annotate import virulence_family_table as vt

        table = vt.load_table()
        index = vt.FamilyIndex.of([f for f in table.families if vt.track_gate_reason(f.track, "unknown") is None])
        raw = {"interproscan_ingest": {"P": [{"feature_type": "domain", "feature_id": "PF09729", "qualifiers": {"member": "Pfam", "interpro": "IPR018608"}, "level_hint": "E3", "q_start": 1, "q_end": 80}]}}
        assert [hit.family.id for hit in vt.protein_hits(index, raw, "P")] == ["PF09729"]
        # and the gene is a transcription factor by name (step 4a), a role virulence never replaces
        gene = gene_of(vir_run([pfam("PF99999"), assigned("K21631", "Gti1/Pac2 family transcription factor"), family(accession="PF09729", label="Gti1/Pac2 family")]))
        assert gene.role == "regulation" and gene.virulence.association == "supported"


# --------------------------------------------------------------------------- the identifiers, read from the installed InterProScan


@pytest.mark.integration
def test_every_identifier_of_the_new_classes_is_in_the_installed_interproscan_with_its_name_and_type():
    """Every Pfam, InterPro, PANTHER and NCBIfam identifier the thirteen classes name is an entry or a signature of the installed InterProScan 6.0.3.0 (InterPro 110.0); an InterPro entry is of the
    type the class map's comment says. (An ``integration`` test: it needs the install, which ``funsuite setup`` made.)"""
    root = os.environ.get("FUNSUITE_INTERPROSCAN_DIR") or str(REPO_ROOT / "third_party" / "interproscan-6.0.3.0")
    entries_file = Path(root) / "data" / "interpro" / "110.0" / "entries.json"
    if not entries_file.is_file():
        pytest.skip(f"the installed InterProScan's entries.json is not at {entries_file}")
    entries = json.loads(entries_file.read_text(encoding="utf-8"))
    document = yaml.safe_load(CLASS_MAP_TEXT)
    new_ids = {"spore_killer", "arsenic_resistance_enzyme", "arsenite_efflux_transporter", "heavy_metal_atpase", "chromate_transporter", "formaldehyde_detoxification_enzyme", "nlr_like", "het_domain",
               "helo_domain", "protein_kinase", "histone_modifying_protein", "chromatin_reader", "dna_repair_replication_protein",
               "formaldehyde_activating_enzyme", "metallothionein", "phytochelatin_synthase"}
    checked = 0
    for klass in document["classes"]:
        if klass["id"] not in new_ids:
            continue
        match = klass["match"]["any"]
        for entry in match.get("interpro", []):
            assert entries[entry]["database"] == "InterPro", (klass["id"], entry)
            checked += 1
        for feature in match.get("feature", []):
            if feature["type"] == "domain":
                for signature_id in feature["ids"]:
                    assert signature_id in entries, (klass["id"], signature_id)
                    checked += 1
    assert checked >= 50
    # the names the card relies on
    assert entries["IPR060487"]["name"] == "SPOK_N" and entries["IPR053137"]["name"] == "NLR-like" and entries["IPR010730"]["name"] == "HET"
    assert entries["IPR000719"]["name"] == "Prot_kinase_dom" and entries["IPR014063"]["name"] == "Arsenate-R_ArsH" and entries["IPR027256"]["name"] == "P-typ_ATPase_IB"
    # the entries of the three stress classes, their types, and the two entries the narrowing turns on: the family over the drivers is a KINASE family
    for accession, name, kind in (("IPR014185", "Formald_GSH", "Family"), ("IPR057193", "CmtA", "Family"), ("IPR007719", "PCS_N", "Domain"),
                                  ("IPR060487", "SPOK_N", "Domain"), ("IPR052396", "Meiotic_Drive_Suppr_Kinase", "Family")):
        assert (entries[accession]["name"], entries[accession]["type"]) == (name, kind), accession
    for signature, entry in (("PF27653", "IPR060487"), ("PF25277", "IPR057193"), ("PF05023", "IPR007719"), ("MF_00723", "IPR014185"), ("TIGR02820", "IPR014185")):
        assert entries[signature]["integrated"] == entry, signature
    # the broad entries the three stress classes leave out: the CENP-V/GFA domain and the metallothionein homologous superfamily
    assert entries["IPR006913"]["name"] == "CENP-V/GFA" and entries["IPR017854"]["type"] == "Homologous_superfamily"
    matched = {entry for klass in document["classes"] for entry in (klass["match"].get("any") or {}).get("interpro", [])}
    assert not matched & {"IPR006913", "IPR017854", "IPR052396"}  # named in the comments as read and refused, matched by no class
    # the families of rule 5
    for accession, entry in (("PF28515", "IPR059509"), ("PF28646", "IPR062105"), ("PF28647", "IPR062022"), ("PF30957", "IPR063679"), ("PF28613", "IPR063397"), ("PF11001", "IPR047092"),
                             ("PF06687", "IPR009571"), ("PF22347", "IPR055020"), ("PF30910", "IPR063815"), ("PF05792", "IPR008440"), ("PF09729", "IPR018608")):
        assert entries[accession]["integrated"] == entry, accession
    # the identifiers the user's lists leave out are not in the classes
    assert re.search(r"IPR011009|PF05970|PF01636|PF02518", "\n".join(re.findall(r"^\s+(?:interpro|pfam):.*$", CLASS_MAP_TEXT.split("- id: spore_killer")[1].split("- id: mfs_transporter")[0], flags=re.M))) is None
