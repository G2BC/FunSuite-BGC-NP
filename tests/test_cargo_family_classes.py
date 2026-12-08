"""Classes for the protein families that gave no role (class map 1.18.0; ``docs/bgc_annotate.md`` §6.2 P20, rule BA-58 of ``docs/features_and_rules.md``).

* **Nine classes give a role** without a characterized reference or an assigned KO: the BCS1 mitochondrial chaperone, a phosphotransferase of the aminoglycoside-phosphotransferase family, an OTU
  deubiquitinase and a phosphoribosyltransferase (``other_enzymatic``, ``other_cellular`` for the chaperone), a dynamin-like GTPase, a cyclin, an Hsp70 chaperone, a DnaJ co-chaperone and an endosulfine
  (``other_cellular``); three kinase families join the protein-kinase class and the BAH domain the chromatin-reader class.
* **Ten classes name a protein family and give no role** (ankyrin, F-box, BTB/POZ, leucine-rich, TPR, WD40 and kelch repeats, RING finger, the kinase-like fold, the PTH11-like rhodopsin domain).
  Nine of their names are read after every other naming rung; the PTH11-like one is read at rung N4, because the entry's own name says a fold and not the family.
* **The BCS1 fault:** TCDB lists the family as a transport system, so a gene of it read "transport system" with the name "mitochondrial chaperone" and the role ``other_cellular``.
* **The tables:** two transposable-element families and two regulator families join the signed tables, each with the reference checked through doi.org; the families whose check failed are left out and
  the tests say which.

Synthetic rows only (the contract's own ``AnnotationEvidence.create``): nothing here runs a tool or reads an installed release.
"""

from __future__ import annotations

import csv
import re

import pytest
import yaml
from test_annotation_reconcile import ALL_DONE, RESOURCES, done, pfam, resources_with, tc, tf_call
from test_ec_consensus import NOM, egg_ec, hitec_ec
from test_new_roles import SHIPPED, assigned, dom, role_class
from test_product_name_rungs import ipr, named
from test_product_name_rungs import resources_with as resources_with_tables
from test_role_enzyme_rules import one

from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate import tf

CLASS_MAP_TEXT = (RESOURCES / rc.CLASS_MAP_FILE).read_text(encoding="utf-8")
CLASSES = {entry["id"]: entry for entry in yaml.safe_load(CLASS_MAP_TEXT)["classes"]}
ORDER = [klass.id for klass in SHIPPED.classes]
WITH_HITEC = [*ALL_DONE, done("ec_predictor_hitec")]
#: No transmembrane source ran, as on the kept Starship batch: a TC family counts at most E4 (flag `tm_unchecked`) and names its class all the same.
NO_TM_SOURCE = [run for run in ALL_DONE if run.tool != "DeepTMHMM2"]

#: The classes that give a role, with the role, the InterPro entries that name them and the name a gene takes from the class (rung N4).
ROLE_CLASSES = {
    "bcs1_mitochondrial_chaperone": ("other_cellular", ["IPR050747"], "mitochondrial chaperone"),
    "aph_like_phosphotransferase": ("other_enzymatic", ["IPR002575", "IPR051678", "IPR016259"], "phosphotransferase enzyme family protein"),
    "otu_deubiquitinase": ("other_enzymatic", ["IPR051346"], "OTU deubiquitinase"),
    "dynamin_like_gtpase": ("other_cellular", ["IPR022812", "IPR001401", "IPR045063", "IPR030381", "IPR000375", "IPR020850"], "dynamin family protein"),
    "cyclin": ("other_cellular", ["IPR013922", "IPR006671"], "cyclin domain-containing protein"),
    "hsp70_chaperone": ("other_cellular", ["IPR013126", "IPR029047", "IPR018181"], "heat shock protein 70 family protein"),
    "dnaj_co_chaperone": ("other_cellular", ["IPR001623", "IPR036869", "IPR018253"], "DnaJ domain-containing protein"),
    "phosphoribosyltransferase": ("other_enzymatic", ["IPR000836"], "phosphoribosyltransferase domain-containing protein"),
    "endosulfine": ("other_cellular", ["IPR006760"], "endosulfine family protein"),
}
#: The classes that name a family and give no role. Their name is read after every other rung (`product_name_last`).
NAMING_CLASSES = {
    "ankyrin_repeat_protein": (["IPR002110", "IPR036770", "IPR050663", "IPR050776", "IPR052050", "IPR050889"], "ankyrin repeat-containing protein"),
    "f_box_protein": (["IPR001810", "IPR036047", "IPR038946"], "F-box domain-containing protein"),
    "btb_poz_protein": (["IPR000210"], "BTB/POZ domain-containing protein"),
    "leucine_rich_repeat_protein": (["IPR032675"], "leucine-rich repeat-containing protein"),
    "tpr_repeat_protein": (["IPR019734"], "tetratricopeptide repeat-containing protein"),
    "wd40_repeat_protein": (["IPR001680", "IPR019775"], "WD40 repeat-containing protein"),
    "kelch_repeat_protein": (["IPR006652", "IPR011498"], "kelch-type beta-propeller domain-containing protein"),
    "ring_finger_protein": (["IPR001841", "IPR017907", "IPR047134"], "RING-type zinc finger domain-containing protein"),
    "kinase_like_fold_protein": (["IPR011009"], "protein kinase-like domain-containing protein"),
    "pth11_like_rhodopsin_protein": (["IPR049326", "IPR052337"], "PTH11-like integral membrane protein"),
}
#: The two classes that give a role and whose name is read last too: the family's InterPro names are more specific than the generic one.
NAME_LAST_ROLE_CLASSES = ("aph_like_phosphotransferase", "cyclin")
#: The naming class whose name is read at rung N4, ahead of the InterPro entry's own name (which names a fold these proteins are not known by).
NAME_FIRST_NAMING_CLASSES = ("pth11_like_rhodopsin_protein",)
#: Homologous superfamilies that match proteins of other kinds, so no class names them: the fold is shared (SKP1 and the HAC6 family, the PHD fingers, the 7-bladed lactonases and cycloisomerases, Est1).
BROAD_SUPERFAMILIES = {
    "IPR011333": "SKP1/BTB/POZ",
    "IPR013083": "RING/FYVE/PHD",
    "IPR015943": "WD40/YVTN",
    "IPR036322": "WD40 repeat",
    "IPR011043": "galactose oxidase/kelch",
    "IPR015915": "Kelch-type beta-propeller",
    "IPR011990": "TPR-like helical",
}
#: Families the check against the literature or the data left out, and why (the tests below hold the table of reasons to what the files say).
LEFT_OUT = {
    "IPR045153": "Est1/Ebs1-like: the family holds the telomerase subunit Est1, the nonsense-mediated-decay factor Ebs1 and Esl1, which does neither: no one role",
    "IPR018834": "the Est1-type DNA/RNA-binding domain of the same family",
    "IPR006683": "thioesterase domain: the fungal member MRX3 is a component of the MIOREX complexes, not a thioesterase",
    "IPR010349": "L-asparaginase II (PF06089): the yeast asparaginase II (ASP3) is a PF00710 protein; no reference for a member of this family in a fungus",
    "IPR053043": "Ras-cAMP pathway regulator (DUF3295): the reference is the yeast Mks1; no paper shows a Ras-cAMP role for a member in a filamentous fungus",
    "IPR002151": "kinesin light chain: no paper shows a kinesin light chain in a Pezizomycotina; the genes are TPR proteins",
    "IPR027796": "OTT_1508-like deaminase: held",
    "IPR051159": "hexapeptide acetyltransferase: held",
    "IPR027417": "P-loop NTPase: its name is not signed",
    "IPR036879": "MADS-box superfamily: stays off the transcription-factor list",
    "IPR052035": "zinc finger BED family: the transcription-factor list holds the BED domain, so five genes it calls regulators would flip to te_derived",
    "IPR051320": "viral replication and maturation polyprotein: no reference for a fungal member",
}


def families(entries: list[str]):
    return [pytest.param(entry, id=entry) for entry in entries]


class TestTheClasses:
    def test_the_new_classes_follow_every_class_before_them_and_the_naming_classes_come_last(self):
        new = [*ROLE_CLASSES, *NAMING_CLASSES]
        # three stress-resistance classes were added above (the formaldehyde-activating enzyme, metallothionein, phytochelatin synthase), then the fatty-acid-synthase class
        assert len(ORDER) == 81
        old = [klass_id for klass_id in ORDER if klass_id not in new]
        assert len(old) == 62
        # the nine classes that give a role sit just before the TCDB classes (a TCDB family alone ranks below the domain and family classes), the ten that give none after every class
        tcdb = ["tcdb_transport_system", "tcdb_putative_transport_system", "tcdb_accessory_factor"]
        assert ORDER[:59] + tcdb == old and ORDER[59 : 59 + len(ROLE_CLASSES)] == list(ROLE_CLASSES)
        assert ORDER[-len(NAMING_CLASSES) :] == list(NAMING_CLASSES)
        assert ORDER.index("cazy_auxiliary_activity") < ORDER.index("bcs1_mitochondrial_chaperone") < ORDER.index("tcdb_transport_system")
        # the classes that matter to a gene's role come first: scaffold, transposable element, kinase, transcription factor
        for klass_id in ("protein_kinase", "nlr_like", "spore_killer", "transcription_factor", "transposable_element", "chromatin_reader"):
            assert ORDER.index(klass_id) < ORDER.index("aph_like_phosphotransferase")

    def test_every_class_states_its_role_its_name_and_no_ec(self):
        for klass_id, (role, _entries, name) in ROLE_CLASSES.items():
            klass = SHIPPED.klass(klass_id)
            assert (klass.role, klass.product_name) == (role, name), klass_id
        for klass_id, (_entries, name) in NAMING_CLASSES.items():
            klass = SHIPPED.klass(klass_id)
            assert (klass.role, klass.product_name, klass.product_name_last) == (None, name, klass_id not in NAME_FIRST_NAMING_CLASSES), klass_id
        assert {k.id for k in SHIPPED.classes if k.product_name_last} == {*NAMING_CLASSES, *NAME_LAST_ROLE_CLASSES} - set(NAME_FIRST_NAMING_CLASSES)
        # `enzyme: true` and no `ec_prefixes`: a class of a family says nothing of a gene's reaction, so an accepted EC stays what it was (the integrity label of the classes that
        # have no catalytic residue is the next test's)
        assert all(SHIPPED.klass(k).enzyme and not SHIPPED.klass(k).ec_prefixes for k in (*ROLE_CLASSES, *NAMING_CLASSES))
        # no role is added: the nine classes give two roles that exist, the naming classes none
        assert {SHIPPED.klass(k).role for k in ROLE_CLASSES} == {"other_cellular", "other_enzymatic"} and len(rc.vocabulary().roles) == 20

    NO_CATALYTIC_RESIDUE = (
        "het_domain", "helo_domain", "chromatin_reader", "cyclin", "dnaj_co_chaperone", "endosulfine", "ankyrin_repeat_protein", "f_box_protein", "btb_poz_protein",
        "leucine_rich_repeat_protein", "tpr_repeat_protein", "wd40_repeat_protein", "kelch_repeat_protein", "kinase_like_fold_protein", "pth11_like_rhodopsin_protein",
    )
    #: Classes that say `enzyme: true` and are or contain an enzyme: left without the key (what their catalytic part is: the NACHT or NB-ARC NTPase, a SPOK kinase-like and
    #: nuclease pair, the RING E3 ligase, the ATPase of an Hsp70, the ATPase of BCS1, the GTPase of a dynamin, a transposase, a domesticated transposase, the tyrosine recombinase
    #: of a Starship captain, a TCDB accessory factor of a transporter).
    LEFT_FOR_REVIEW = (
        "nlr_like", "spore_killer", "ring_finger_protein", "hsp70_chaperone", "bcs1_mitochondrial_chaperone", "dynamin_like_gtpase", "transposable_element",
        "domesticated_transposase", "starship_captain", "tcdb_accessory_factor",
    )

    def test_the_classes_with_no_catalytic_residue_keep_their_enzyme_key_and_read_not_applicable(self):
        """`no_catalytic_residue` is read in two places: the label of a gene with no integrity row (not_applicable, no kind, where `enzyme: true` gave not_assessed of the kind
        catalytic) and the enzyme test of the flag e1_without_integrity_check (the class alone does not make the gene an enzyme; an accepted EC, a reaction class or an
        enzymatic role still does). `enzyme` is unchanged on every class, and the key is on exactly the classes that have no catalytic part."""
        assert {k.id for k in SHIPPED.classes if k.no_catalytic_residue} == set(self.NO_CATALYTIC_RESIDUE)
        assert all(SHIPPED.klass(k).enzyme for k in self.NO_CATALYTIC_RESIDUE)  # `enzyme` keeps its meaning for the EC veto and is not changed
        assert not any(SHIPPED.klass(k).no_catalytic_residue for k in self.LEFT_FOR_REVIEW)
        res = rc.load_resources()
        for klass_id in self.NO_CATALYTIC_RESIDUE:
            call = rc._integrity_call([], None, SHIPPED.klass(klass_id), True, res)
            assert (call.label, call.kind) == ("not_applicable", None), klass_id
            assert not rc._is_enzyme(SHIPPED.klass(klass_id), [], None, "other_cellular", res), klass_id
            assert rc._is_enzyme(SHIPPED.klass(klass_id), ["3.1.1.1"], None, "other_cellular", res)  # an accepted EC number still shows an enzyme
            assert rc._is_enzyme(SHIPPED.klass(klass_id), [], "EC 3.1.1.-", "other_cellular", res)  # and so does a reaction class
            assert rc._is_enzyme(SHIPPED.klass(klass_id), [], None, "tailoring", res)  # and an enzymatic role
        for klass_id in self.LEFT_FOR_REVIEW:  # an enzyme or a class that holds one: `not_assessed` of the kind catalytic without a row, and an enzyme for the flag
            call = rc._integrity_call([], None, SHIPPED.klass(klass_id), True, res)
            assert (call.label, call.kind) == ("not_assessed", "catalytic") or not SHIPPED.klass(klass_id).enzyme, klass_id
            assert rc._is_enzyme(SHIPPED.klass(klass_id), [], None, "other_cellular", res) == SHIPPED.klass(klass_id).enzyme, klass_id

    def test_a_class_name_is_a_fixed_point_of_the_cleaning_rules(self):
        from funsuite_bgc_np.bgc_annotate import product_names as pn

        rules = pn.load_rules()
        for klass_id in (*ROLE_CLASSES, *NAMING_CLASSES):
            name = SHIPPED.klass(klass_id).product_name
            if name is not None:
                assert rules.name_rules.qc(name) is None and rules.name_rules.clean(name).name == name, name

    @pytest.mark.parametrize("klass_id", list(ROLE_CLASSES))
    def test_each_entry_of_a_role_class_gives_the_role_and_the_name(self, klass_id):
        role, entries, name = ROLE_CLASSES[klass_id]
        for entry in entries:
            gene = one([pfam("PF99999", interpro=entry)])
            assert (gene.role, gene.protein_class, gene.level) == (role, klass_id, "E3"), entry
            assert gene.predicted_product == name and gene.predicted_product_source == "funsuite:N4_family_name", entry

    @pytest.mark.parametrize("klass_id", list(NAMING_CLASSES))
    def test_each_entry_of_a_naming_class_gives_a_class_and_no_role(self, klass_id):
        entries, name = NAMING_CLASSES[klass_id]
        for entry in entries:
            gene = one([pfam("PF99999", interpro=entry)])
            assert (gene.role, gene.protein_class, gene.level) == ("unknown_conserved", klass_id, "E3"), entry
            if name is not None:
                assert gene.predicted_product == name, entry

    def test_three_kinase_families_and_the_bah_domain_join_two_classes(self):
        for entry in ("IPR050235", "IPR051931", "IPR050117"):
            assert role_class([pfam("PF99999", interpro=entry)]) == ("signaling", "protein_kinase"), entry
        assert role_class([pfam("PF99999", interpro="IPR001025")]) == ("dna_chromatin", "chromatin_reader")
        # the BAH homologous superfamily alone is no BAH domain: no class
        assert role_class([pfam("PF99999", interpro="IPR043151")]) == ("unknown_conserved", None)
        assert "BAH domain" in SHIPPED.klass("chromatin_reader").label


class TestAClassNameNeverReplacesAnotherName:
    """The name of a class that says ``product_name_last`` is read after every other rung of the naming ladder: it names a gene nothing else names and never replaces an informative name."""

    def test_a_gene_nothing_else_names_takes_the_class_name_at_rung_n4(self):
        # the class's signature with no entry name beside it: no other rung names the gene, the class's name does
        assert named([pfam("PF99999", interpro="IPR036770")], length=300) == ("ankyrin repeat-containing protein", "N4_family_name")
        # the superfamily entry has a signed row of its own in the superfamily table: that rung is read before the class's name (here it says the same words)
        sf = ipr("IPR036770", "Ankyrin repeat-containing domain superfamily", "Homologous_superfamily", 10, 290)
        assert named([sf], length=300) == ("ankyrin repeat-containing protein", "N6b_superfamily_name")
        # with the row not signed (what a row added later is) the superfamily names no gene, and the class's name does
        text = (RESOURCES / "naming" / "superfamily_names.tsv").read_text(encoding="utf-8")
        row = "IPR036770\tAnkyrin repeat-containing domain superfamily\tankyrin repeat-containing protein\tsigned\tAlexandre Rafael Lenz\t2026-12-07"
        assert row in text
        unsigned = text.replace(row, row.replace("signed\tAlexandre Rafael Lenz\t2026-12-07", "proposed\t\t"), 1).replace("# curation_status: reviewed", "# curation_status: proposed", 1)
        assert named([sf], length=300, res=resources_with_tables(tables={"naming/superfamily_names.tsv": unsigned})) == ("ankyrin repeat-containing protein", "N4_family_name")
        gene = one([pfam("PF99999", interpro="IPR036770")])
        assert (gene.protein_class, gene.role) == ("ankyrin_repeat_protein", "unknown_conserved")

    def test_the_pth11_like_class_names_its_genes_at_rung_n4(self):
        """The one naming class whose name comes first: the entry's own name says a fold ("Rhodopsin domain, fungi"), the family entry is named after one toxin-cluster protein, and
        neither is what these seven-helix membrane proteins are known by."""
        domain = ipr("IPR049326", "Rhodopsin domain, fungi", "Domain", 10, 250, pfam_id="PF20684")
        family = ipr("IPR052337", "Satratoxin biosynthesis SC1 cluster protein 4-like", "Family", 10, 290)
        for rows in ([domain], [family], [domain, family]):
            assert named(rows, length=300) == ("PTH11-like integral membrane protein", "N4_family_name")
        gene = one([pfam("PF99999", interpro="IPR049326")])
        assert (gene.protein_class, gene.role) == ("pth11_like_rhodopsin_protein", "unknown_conserved")
        # the nine other naming classes keep the entry's name: an ankyrin repeat protein is named by its InterPro entries
        ankyrin = ipr("IPR002110", "Ankyrin repeat", "Repeat", 10, 200)
        assert named([ankyrin], length=300)[1] == "N6_interpro_name"

    def test_a_name_another_rung_gives_stays(self):
        ankyrin, f_box = ipr("IPR002110", "Ankyrin repeat", "Repeat", 10, 200), ipr("IPR001810", "F-box domain", "Domain", 220, 290, pfam_id="PF00646")
        assert named([ankyrin, f_box], length=300) == ("ankyrin repeat and F-box domain-containing protein", "N6_interpro_name")
        assert one([pfam("PF99999", interpro="IPR002110"), pfam("PF99998", interpro="IPR001810")]).protein_class == "ankyrin_repeat_protein"
        # the F-box only protein 47 family keeps its own name under the F-box class
        assert named([ipr("IPR038946", "F-box only protein 47", "Family", 10, 290)], length=300) == ("F-box only protein 47 family protein", "N6_interpro_name")
        # a PIRSF family of the phosphotransferase fold keeps the more specific name under the phosphotransferase class
        hygromycin = ipr("IPR016259", "Hygromycin-B kinase", "Family", 10, 290)
        assert named([hygromycin], length=300) == ("hygromycin-B kinase family protein", "N6_interpro_name")
        assert one([pfam("PF99999", interpro="IPR016259")]).protein_class == "aph_like_phosphotransferase"
        # a cyclin subtype keeps the subtype
        assert named([ipr("IPR900020", "Cyclin A/B-like", "Family", 10, 290), ipr("IPR006671", "Cyclin, N-terminal", "Domain", 20, 120, pfam_id="PF00134")], length=300) == ("cyclin A/B-like family protein", "N6_interpro_name")

    def test_a_class_name_at_rung_n4_replaces_a_name_that_is_the_same_or_cleaner(self):
        otu = ipr("IPR051346", "OTU deubiquitinase A20, Cezanne and Trabid", "Family", 10, 290)
        assert named([otu], length=300) == ("OTU deubiquitinase", "N4_family_name")
        assert named([ipr("IPR006760", "Endosulphine", "Family", 10, 130)], length=140) == ("endosulfine family protein", "N4_family_name")

    @pytest.mark.parametrize("accession", list(BROAD_SUPERFAMILIES))
    def test_a_broad_superfamily_on_its_own_gives_no_class(self, accession):
        assert role_class([pfam("PF99999", interpro=accession)]) == ("unknown_conserved", None)

    def test_a_beta_propeller_enzyme_is_no_wd40_repeat_protein_and_a_repeat_entry_is(self):
        propeller = ipr("IPR015943", "WD40/YVTN repeat-like-containing domain superfamily", "Homologous_superfamily", 10, 290)
        assert one([pfam("PF99999", interpro="IPR015943"), pfam("PF99998", interpro="IPR036322")]).protein_class is None
        assert named([propeller], length=300) != ("WD40 repeat-containing protein", "N4_family_name")
        assert one([pfam("PF99999", interpro="IPR001680")]).protein_class == "wd40_repeat_protein"
        assert one([pfam("PF99999", interpro="IPR006652")]).protein_class == "kelch_repeat_protein"

    def test_the_key_needs_a_name_and_a_boolean(self):
        text = (RESOURCES / rc.CLASS_MAP_FILE).read_text(encoding="utf-8")
        bad_type = text.replace("    product_name_last: true\n", '    product_name_last: "true"\n', 1)
        with pytest.raises(rc.ReconciliationResourceError, match="product_name_last is true or false"):
            resources_with(class_map=bad_type)
        nameless = text.replace(
            "    product_name: null  # a candidate, not a call: the name is left to rung N6\n", "    product_name: null\n    product_name_last: true\n", 1
        )
        assert nameless != text
        with pytest.raises(rc.ReconciliationResourceError, match="product_name_last needs a product_name"):
            resources_with(class_map=nameless)


class TestPrecedence:
    def test_a_protein_kinase_domain_keeps_signaling_over_the_phosphotransferase_family(self):
        assert role_class([dom("PF00069", "IPR000719"), dom("PF01636", "IPR002575")]) == ("signaling", "protein_kinase")
        assert role_class([dom("PF01636", "IPR002575")]) == ("other_enzymatic", "aph_like_phosphotransferase")

    def test_a_kinase_active_site_or_the_altered_inheritance_family_is_no_phosphotransferase(self):
        for left_out in ("IPR008266", "IPR008271", "IPR051035"):
            gene = one([dom("PF01636", "IPR002575"), pfam("PF99999", interpro=left_out)])
            assert gene.protein_class != "aph_like_phosphotransferase" and gene.role == "unknown_conserved", left_out
        # the altered-inheritance family keeps the name its own entry gives; the kinase-like fold class does not take it
        gene = one([pfam("PF99999", interpro="IPR011009"), pfam("PF99998", interpro="IPR051035")])
        assert gene.protein_class is None

    def test_the_classes_that_decide_a_role_before_them_keep_it(self):
        # a transcription-factor call, a spore killer, an NLR-like family and a transposable-element signature keep their roles over every family class
        assert one([*tf_call(), pfam("PF99999", interpro="IPR002110")]).role == "regulation"
        assert role_class([dom("PF27653", "IPR060487"), dom("PF01636", "IPR002575")]) == ("meiotic_drive", "spore_killer")
        assert role_class([pfam("PF99999", interpro="IPR053137"), pfam("PF99998", interpro="IPR011990")]) == ("nonself_recognition", "nlr_like")
        assert role_class([pfam("PF00078"), pfam("PF99999", interpro="IPR002110")]) == ("te_derived", "transposable_element")
        assert role_class([pfam("PF07690"), pfam("PF99999", interpro="IPR002110")])[1] == "mfs_transporter"

    def test_among_the_naming_classes_the_first_listed_wins(self):
        gene = one([pfam("PF99999", interpro="IPR002110"), pfam("PF99998", interpro="IPR001810")])
        assert (gene.role, gene.protein_class) == ("unknown_conserved", "ankyrin_repeat_protein")
        gene = one([pfam("PF99999", interpro="IPR011009"), pfam("PF99998", interpro="IPR002575")])
        assert gene.protein_class == "aph_like_phosphotransferase"  # a class that gives a role is listed before one that gives none

    def test_a_class_outranks_the_enzyme_rule_of_p20_and_changes_nothing_else(self):
        """A dynamin-like gene with an accepted EC keeps the EC; the class (decided at E3) gives the role before P20 reads the enzyme signs, so the role is the class's."""
        ecs = [egg_ec("3.2.1.4"), hitec_ec("3.2.1.4")]
        base = one([pfam("PF99999"), *ecs], nomenclature=NOM, tool_runs=WITH_HITEC)
        assert (base.role, base.ec) == ("other_enzymatic", ["EC:3.2.1.4"])
        with_class = one([pfam("PF99999", interpro="IPR022812"), *ecs], nomenclature=NOM, tool_runs=WITH_HITEC)
        assert (with_class.role, with_class.protein_class, with_class.ec, with_class.level) == ("other_cellular", "dynamin_like_gtpase", ["EC:3.2.1.4"], "E3")

    def test_a_naming_class_leaves_the_role_and_the_ec_of_an_enzyme_with_a_repeat_alone(self):
        ecs = [egg_ec("3.2.1.4"), hitec_ec("3.2.1.4")]
        gene = one([pfam("PF99999", interpro="IPR002110"), *ecs], nomenclature=NOM, tool_runs=WITH_HITEC)
        assert (gene.role, gene.protein_class, gene.ec) == ("other_enzymatic", "ankyrin_repeat_protein", ["EC:3.2.1.4"])


class TestTheBcs1Fault:
    """TCDB lists the BCS1 AAA ATPases as 3.A.28 and TCDB's class made them "transport system (TCDB family)" while the KofamScan ortholog named them "mitochondrial chaperone" and gave the role other_cellular."""

    ROWS = [tc("3.A.28", tc_class="3", family="3.A.28")]

    def test_the_family_entry_gives_the_class_the_name_and_the_role_together(self):
        gene = one([pfam("PF99999", interpro="IPR050747"), *self.ROWS], tool_runs=NO_TM_SOURCE)
        assert (gene.protein_class, gene.role, gene.level, gene.predicted_product) == ("bcs1_mitochondrial_chaperone", "other_cellular", "E3", "mitochondrial chaperone")
        assert not [f for f in gene.flags if f.flag == "transport_role_withheld"]

    def test_the_assigned_ortholog_alone_gives_the_same_when_it_is_the_best_hit(self):
        gene = one([assigned("K08900", "mitochondrial chaperone BCS1", rank=1), *self.ROWS], tool_runs=NO_TM_SOURCE)
        assert (gene.protein_class, gene.role) == ("bcs1_mitochondrial_chaperone", "other_cellular")
        other = one([assigned("K08900", "mitochondrial chaperone BCS1", rank=2), *self.ROWS], tool_runs=NO_TM_SOURCE)
        assert other.protein_class == "tcdb_transport_system"  # a KO that is not the best hit names no class

    def test_the_tcdb_family_without_the_entry_stays_a_tcdb_class(self):
        gene = one([*self.ROWS], tool_runs=NO_TM_SOURCE)
        assert (gene.protein_class, gene.role) == ("tcdb_transport_system", "unknown_conserved")


class TestTheTables:
    def te_row(self, accession):
        lines = [line.split("\t") for line in (RESOURCES / "tf" / "te_signatures_added.tsv").read_text().splitlines()]
        return next((dict(zip(lines[0], cells, strict=True)) for cells in lines[1:] if cells[0] == accession), None)

    @pytest.mark.parametrize("accession", ["IPR045249", "IPR053134"])
    def test_a_transposable_element_family_gives_te_derived_and_names_its_reference(self, accession):
        assert role_class([pfam("PF99999", interpro=accession)]) == ("te_derived", "transposable_element")
        row = self.te_row(accession)
        assert row["kind"] == "te_specific" and row["curation_status"] == "confirmed" and re.search(r"doi:10\.\d{4}/\S+", row["reason"])

    def test_the_bed_zinc_finger_family_is_left_out_so_a_bed_transcription_factor_stays_one(self):
        assert self.te_row("IPR052035") is None
        gene = one([*tf_call(families=("IPR003656",)), pfam("PF99999", interpro="IPR052035")])
        assert (gene.role, gene.protein_class) == ("regulation", "transcription_factor")

    @pytest.mark.parametrize("accession", ["IPR053157", "IPR052635"])
    def test_a_regulator_family_is_on_the_list_with_its_reference(self, accession):
        entry = next(e for e in tf.load_tf_list() if e.accession == accession)
        assert (entry.tf_role, entry.flags, entry.db) == ("dbd", (tf.TF_SPECIFIC_NON_DBD,), "InterPro")
        with (RESOURCES / "tf" / "tf_domains.tsv").open(encoding="utf-8", newline="") as handle:
            row = next(r for r in csv.DictReader(handle, delimiter="\t") if r["accession"] == accession)
        assert re.search(r"doi:10\.\d{4}/\S+", row["rationale"]) and "checked through doi.org" in row["rationale"]


class TestWhatIsLeftOut:
    def test_no_class_and_no_table_holds_a_family_that_was_left_out(self):
        listed = {a for klass in SHIPPED.classes for m in (klass.any, *klass.all, *([klass.fallback] if klass.fallback else [])) for a in m.interpro}
        listed |= {e.accession for e in tf.load_tf_list()}
        listed |= {line.split("\t")[0] for line in (RESOURCES / "tf" / "te_signatures_added.tsv").read_text().splitlines()}
        # the MADS-box superfamily and the P-loop fold are the only ones of the table that were never to be listed; the BED family is a TE signature of nobody
        assert not set(LEFT_OUT) & listed, sorted(set(LEFT_OUT) & listed)
        assert all(reason for reason in LEFT_OUT.values())

    def test_a_gene_of_a_left_out_family_has_no_class_and_no_role(self):
        for accession in ("IPR045153", "IPR053043", "IPR002151", "IPR027796", "IPR051159", "IPR010349"):
            assert role_class([pfam("PF99999", interpro=accession)]) == ("unknown_conserved", None), accession


class TestTheTexts:
    def test_every_class_that_rests_on_a_paper_cites_it(self):
        text = CLASS_MAP_TEXT
        for klass_id, dois in {
            "aph_like_phosphotransferase": ("10.1371/journal.pcbi.0010049", "10.1371/journal.pbio.0050017", "10.1002/anie.201705489"),
            "phosphoribosyltransferase": ("10.1016/s0959-440x(01)00274-3", "10.1128/jb.181.1.347-352.1999"),
            "endosulfine": ("10.1016/j.molcel.2010.02.039",),
            "pth11_like_rhodopsin_protein": ("10.1186/gb-2005-6-3-r24", "10.1105/tpc.11.10.2013"),
        }.items():
            start = text.index(f"  - id: {klass_id}\n")
            before = text[max(0, start - 3500) : start]  # the comment block above the class
            assert all(doi in before for doi in dois), klass_id

    def test_the_text_the_classes_add_names_no_card_and_no_person(self):
        roles_start = CLASS_MAP_TEXT.index("# ---------------------------------------------------------------- protein families that give a role")
        tcdb_start = CLASS_MAP_TEXT.index("# ---------------------------------------------------------------- a TCDB family alone")
        names_start = CLASS_MAP_TEXT.index("# ---------------------------------------------------------------- protein families that name a class")
        added = CLASS_MAP_TEXT[roles_start:tcdb_start] + CLASS_MAP_TEXT[names_start:]
        assert not re.search(r"\bT\d{3}\b|\bdecision \d+|the user|\bPI\b", added)
        # and so does the whole file: its comments state the rule and its version history what changed, never a task, a decision number or who asked
        assert CLASS_MAP_TEXT.index('version: "1.22.0"') < CLASS_MAP_TEXT.index("\n# curation_status: confirmed.")
        found = re.findall(r"\bT\d{2,4}[a-z]?\b|\b[Dd]ecision \d+|\bthe user\b|\bthe PI\b|\bboard\b|\bcard\b", CLASS_MAP_TEXT)
        assert found == [], found

    def test_the_meaning_of_other_cellular_names_the_family_route(self):
        meaning = yaml.safe_load((RESOURCES.parent / "annotation_vocab.yaml").read_text(encoding="utf-8"))["roles"]["other_cellular"]["meaning"]
        assert "a protein of a family the class map names" in meaning
        assert rc.vocabulary().version == "1.32.0" and SHIPPED.versions["class_map"] == "1.22.0"
