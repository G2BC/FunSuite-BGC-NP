"""T825: the role rules of 2026-11-20 (``docs/bgc_annotate.md`` §6.2 P20, P1 ``cluster_membership``, P4 ``detected_clusters_only``, P12 ``yield_to_enzyme_class``).

* **A, the enzyme rule (P20):** a gene that would end ``unknown_conserved`` and has an accepted EC, a confirmed E1 reference with a reaction class, a KofamScan KO whose definition names an EC
  or an InterPro2GO catalytic-activity term takes ``other_enzymatic``; a protein kinase takes ``signaling`` before the signs are read (T826: it was left out in T825); without the ontology the GO sign
  and the kinase step are not assessed. The other steps of P20's fallbacks (T826) are in ``test_new_roles.py``.
* **B, cluster membership (P1):** inside a detected cluster such a gene whose confirmed E1 Swiss-Prot Fungi reference states membership of a biosynthetic gene cluster takes ``tailoring``.
* **C, tailoring needs a cluster (P20):** ``tailoring`` on a gene that lies in no detected cluster is ``other_enzymatic``.
* **D, P4 reads the detected clusters only,** and **E, a transcription-factor call with no DNA-binding domain yields to an enzyme class** (the orchestrator's recommendations).

Synthetic rows only (the contract's own ``AnnotationEvidence.create``) and a six-line Gene Ontology of the test's own: nothing here runs a tool or reads an installed release.
"""

from __future__ import annotations

from typing import Any

import pytest
from test_annotation_reconcile import (
    ALL_DONE,
    BGC,
    RESOURCES,
    assigned_ko,
    core,
    egg_ko,
    ev,
    gene_of,
    key,
    mhr_only,
    done,
    mutant_reconcile,
    pfam,
    resources_with,
    tf_call,
)
from test_ec_consensus import NOM, egg_ec, hitec_ec

from funsuite_bgc_np.bgc_annotate import enzyme_role as enz
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate.reconcile import BgcContext, GeneInput, reconcile
from funsuite_bgc_np.consolidation.models import AnnotationEvidence
from funsuite_bgc_np.go_ontology import GoOntology

POLICIES = (RESOURCES / rc.POLICIES_FILE).read_text()
#: The annotators of the unit tier's ``ALL_DONE`` and HIT-EC, which the EC consensus (P17) reads.
WITH_HITEC = [*ALL_DONE, done("ec_predictor_hitec")]

#: A Gene Ontology of the test's own: catalytic activity, its children and the terms the policy names (ids of the pinned release, names as it writes them).
OBO = """format-version: 1.2
data-version: releases/test

""" + "".join(
    f"[Term]\nid: {term}\nname: {name}\nnamespace: molecular_function\n" + "".join(f"is_a: {parent}\n" for parent in parents) + "\n"
    for term, name, parents in (
        ("GO:0003674", "molecular_function", ()),
        ("GO:0005488", "binding", ("GO:0003674",)),
        ("GO:0005515", "protein binding", ("GO:0005488",)),
        ("GO:0003824", "catalytic activity", ("GO:0003674",)),
        ("GO:0016491", "oxidoreductase activity", ("GO:0003824",)),
        ("GO:0016787", "hydrolase activity", ("GO:0003824",)),
        ("GO:0016817", "hydrolase activity, acting on acid anhydrides", ("GO:0016787",)),
        ("GO:0016818", "hydrolase activity, acting on acid anhydrides, in phosphorus-containing anhydrides", ("GO:0016817",)),
        ("GO:0016462", "pyrophosphatase activity", ("GO:0016818",)),
        ("GO:0017111", "ribonucleoside triphosphate phosphatase activity", ("GO:0016462",)),
        ("GO:0016887", "ATP hydrolysis activity", ("GO:0017111",)),
        ("GO:0003924", "GTPase activity", ("GO:0017111",)),
        ("GO:0016301", "kinase activity", ("GO:0003824",)),
        ("GO:0004672", "protein kinase activity", ("GO:0016301",)),
        ("GO:0004674", "protein serine/threonine kinase activity", ("GO:0004672",)),
    )
)
ONTOLOGY = GoOntology.from_text(OBO, release="test")


def go_row(term: str, gene: str = "G1", *, annotator: str = "interproscan_ingest", status: str = "current", tags: list[str] | None = None, primary: str | None = None) -> AnnotationEvidence:
    """A ``go_term`` row as the runner stamps it (T483): its status in the pinned release, its primary id and its over-propagation tags."""
    qualifiers: dict[str, Any] = {"go_status": status, "go_primary_id": primary or term, "source": "InterPro"}
    if tags:
        qualifiers["go_tags"] = tags
    return ev(annotator, "go_term", term, gene, db_name="InterPro", db_version="106.0", qualifiers=qualifiers)


def kofam_ec(ko: str = "K09999", gene: str = "G1", ecs: list[str] | None = None, *, assigned: bool = True) -> AnnotationEvidence:
    """A KofamScan row whose KO definition names ``ecs`` (``ec_from_definition``): ``kegg_ko`` (assigned, E3) or ``kegg_ko_candidate`` (E4)."""
    return ev(
        "kofamscan",
        "kegg_ko" if assigned else "kegg_ko_candidate",
        ko,
        gene,
        level_hint="E3" if assigned else "E4",
        score=300.0,
        score_kind="bitscore",
        qualifiers={"assigned": assigned, "threshold": 250.0, "score_ratio": 1.2, "ec_from_definition": ecs or []},
    )


def swiss(
    gene: str = "G1",
    *,
    text: str = "Sulfhydrylase; part of the gene cluster that mediates the biosynthesis of fusaric acid, a mycotoxin (PubMed:25372119).",
    claims: tuple[str, ...] = ("pathway_membership",),
    accession: str = "Q4WHT8",
    database: str = "Swiss-Prot Fungi",
    e1: bool = True,
    ec: tuple[str, ...] = (),
    activity: bool = False,
) -> AnnotationEvidence:
    """A ``ref_hit`` row of Swiss-Prot Fungi as T445 writes it: the claims its entry has experimental evidence for and the entry's function text."""
    return ev(
        "reference_homology",
        "ref_hit",
        f"{database}:{accession}",
        gene,
        level_hint="E1" if e1 else "E3",
        identity=0.95,
        q_coverage=0.95,
        t_coverage=0.95,
        db_name=database,
        db_version="1",
        qualifiers={
            "database": database,
            "name": f"reference {accession}",
            "e1_candidate": e1,
            "experimental": True,
            "experimental_activity": activity,
            "ec": list(ec),
            "ec_transferable": list(ec) if activity else [],
            "mibig_category": [],
            "mite_reaction": [],
            "experimental_claims": list(claims),
            "function": text,
        },
    )


def place(
    rows: list[AnnotationEvidence],
    genes: list[str] | None = None,
    *,
    bgcs: dict[str, list[str]] | None = None,
    whole: tuple[str, ...] = (),
    ontology: GoOntology | None = ONTOLOGY,
    res: rc.Resources | None = None,
    nomenclature=None,
    tool_runs=None,
    module=None,
):
    """Reconcile ``rows`` for ``genes`` (default: the genes the rows name, in one detected cluster). ``bgcs`` maps a BGC id to its genes (a gene no BGC lists is outside every BGC), ``whole`` names the
    BGCs that are the whole-sequence BGC of a Gene Prediction input, ``ontology`` the pinned Gene Ontology (``None``: not handed over)."""
    genes = genes or list(dict.fromkeys(row.locus_tag for row in rows)) or ["G1"]
    bgcs = {BGC: genes} if bgcs is None else bgcs
    member_of: dict[str, list[str]] = {}
    for bgc_id, tags in bgcs.items():
        for tag in tags:
            member_of.setdefault(tag, []).append(bgc_id)
    by_key: dict[str, list[AnnotationEvidence]] = {}
    for row in rows:
        by_key.setdefault(str(row.seq_key), []).append(row)
    return (module.reconcile if module is not None else reconcile)(
        [GeneInput(tag, None, tuple(sorted(member_of.get(tag, ()))), key(tag), None) for tag in genes],
        [BgcContext(bgc_id, tuple(tags), None, bgc_id in whole) for bgc_id, tags in bgcs.items()],
        by_key,
        {},
        ALL_DONE if tool_runs is None else tool_runs,
        bgc_searchers={"antismash_harvest", "context_ingest"},
        res=res,
        nomenclature=nomenclature,
        ontology=ontology,
    )


def one(rows: list[AnnotationEvidence], **kwargs: Any):
    return gene_of(place(rows, **kwargs))


# --------------------------------------------------------------------------- A: the enzyme rule


class TestTheEnzymeRule:
    def test_a_gene_with_family_evidence_and_no_sign_stays_unknown_conserved(self):
        gene = one([pfam("PF99999")])
        assert (gene.role, gene.level) == ("unknown_conserved", "E3") and "P20" not in gene.summary

    def test_an_accepted_ec_makes_an_enzyme_a1(self):
        result = place([pfam("PF99999"), egg_ec("3.2.1.4"), hitec_ec("3.2.1.4")], nomenclature=NOM, tool_runs=WITH_HITEC)
        gene = gene_of(result)
        assert gene.ec == ["EC:3.2.1.4"] and (gene.role, gene.level, gene.protein_class) == ("other_enzymatic", "E3", None)
        assert "Role from enzyme evidence with no role-giving class (P20): an accepted EC number EC:3.2.1.4 (P17)." in gene.summary
        # one family alone is no accepted EC
        assert one([pfam("PF99999"), egg_ec("3.2.1.4")], nomenclature=NOM, tool_runs=WITH_HITEC).role == "unknown_conserved"

    def test_a_confirmed_e1_reference_with_a_reaction_class_makes_an_enzyme_a2(self):
        shows = swiss(text="Cellulase.", claims=("activity",), ec=("3.2.1.4",), activity=True)
        gene = one([pfam("PF99999"), shows])
        assert (gene.role, gene.level, gene.reaction_class) == ("other_enzymatic", "E1", "EC 3.2.1.-")
        assert "the characterized reference Swiss-Prot Fungi:Q4WHT8 (reference Q4WHT8) with the reaction class EC 3.2.1.-" in gene.summary
        assert shows.evidence_id in gene.evidence_ids
        # E1 for a pathway claim and no activity: the level, no reaction class, no sign: P20 step 4d (T826) gives it the role other_cellular (a known function with no sign of an enzyme)
        gene = one([pfam("PF99999"), swiss(text="Cellulase.", claims=("pathway_membership",), ec=("3.2.1.4",), activity=False)])
        assert (gene.role, gene.level, gene.reaction_class) == ("other_cellular", "E1", None)

    def test_a_kofamscan_ko_that_names_an_ec_makes_an_enzyme_a3(self):
        row = kofam_ec(ecs=["2.3.1.85"])
        gene = one([pfam("PF99999"), row])
        assert gene.role == "other_enzymatic" and "KofamScan K09999 (EC 2.3.1.85)" in gene.summary and row.evidence_id in gene.evidence_ids
        for no in (kofam_ec(ecs=[]), kofam_ec(ecs=["2.3.1.85"], assigned=False)):  # a definition with no EC; a hit under its threshold (a candidate row)
            assert one([pfam("PF99999"), no]).role == "unknown_conserved"

    def test_an_interpro_go_catalytic_term_makes_an_enzyme_a4(self):
        row = go_row("GO:0016491")
        gene = one([pfam("PF99999"), row])
        assert (gene.role, gene.level) == ("other_enzymatic", "E3")
        assert "InterPro2GO GO:0016491 (oxidoreductase activity)" in gene.summary and row.evidence_id in gene.evidence_ids

    @pytest.mark.parametrize(
        ("row", "why"),
        [
            (go_row("GO:0003824"), "catalytic activity itself is too generic"),
            (go_row("GO:0016887"), "ATP hydrolysis activity is a generic NTPase term"),
            (go_row("GO:0003924"), "GTPase activity is a generic NTPase term"),
            (go_row("GO:0016817"), "hydrolase acting on acid anhydrides is generic"),
            (go_row("GO:0005515"), "protein binding is no catalytic activity"),
            (go_row("GO:0016491", status="obsolete"), "an obsolete term"),
            (go_row("GO:0016491", status="not_in_release"), "a term the release does not hold"),
            (go_row("GO:0016491", tags=["go_bulk_transfer"]), "a tagged term"),
            (go_row("GO:0016491", annotator="eggnog_mapper"), "eggNOG-mapper's GO rows are a bulk orthology transfer"),
        ],
    )
    def test_the_go_terms_that_make_no_enzyme(self, row, why):
        assert one([pfam("PF99999"), row]).role == "unknown_conserved", why

    def test_an_unstamped_go_row_is_not_assessed(self):
        row = ev("interproscan_ingest", "go_term", "GO:0016491", "G1", db_name="InterPro", db_version="106.0", qualifiers={"source": "InterPro"})
        assert one([pfam("PF99999"), row]).role == "unknown_conserved"

    def test_a_go_row_is_read_by_its_primary_id(self):
        """An alternative id the release resolved (``go_primary_id``) is judged as the term it resolves to."""
        assert one([pfam("PF99999"), go_row("GO:9999999", primary="GO:0016491")]).role == "other_enzymatic"
        assert one([pfam("PF99999"), go_row("GO:0016491", primary="GO:0003824")]).role == "unknown_conserved"

    def test_without_the_ontology_the_go_sign_is_not_assessed_and_the_record_says_so(self):
        rows = [pfam("PF99999"), go_row("GO:0016491")]
        result = place(rows, ontology=None)
        assert gene_of(result).role == "unknown_conserved"
        assert result.summary["enzyme_role"]["go_sign"] == {"assessed": False, "reason": "the pinned Gene Ontology was not handed to reconciliation"}
        # the other signs still decide
        assert one([pfam("PF99999"), kofam_ec(ecs=["2.3.1.85"])], ontology=None).role == "other_enzymatic"
        ran = place(rows)
        assert ran.summary["enzyme_role"]["go_sign"]["assessed"] is True and ran.summary["enzyme_role"]["go_sign"]["release"] == "test"
        # InterProScan did not finish: no GO row is a source
        runs = [run for run in ALL_DONE if run.annotator != "interproscan_ingest"]
        result = place(rows, tool_runs=runs)
        assert result.summary["enzyme_role"]["go_sign"]["reason"] == "interproscan_ingest did not finish in this run"

    def test_a_protein_kinase_is_signaling_whatever_its_other_signs(self):
        for term in ("GO:0004672", "GO:0004674"):  # the root and a descendant
            rows = [pfam("PF99999"), kofam_ec(ecs=["2.7.11.1"]), go_row(term), go_row("GO:0016491")]
            gene = one(rows)
            assert gene.role == "signaling", term  # T826: it was left out (unknown_conserved) in T825; the kinase step comes before the signs
            assert f"the InterPro2GO protein-kinase term {term}" in gene.summary and "(P20 step 4b)" in gene.summary
        assert one([pfam("PF99999"), go_row("GO:0016301")]).role == "other_enzymatic"  # kinase activity in general (a sugar kinase) is an enzyme: the step reads protein kinases
        result = place([pfam("PF99999"), kofam_ec(ecs=["2.7.11.1"]), go_row("GO:0004674")])
        assert result.summary["enzyme_role"]["by_step"] == {"4a": 0, "4b": 1, "4c": 0, "4d": 0} and result.summary["enzyme_role"]["genes_moved"] == 1

    def test_the_level_the_class_and_the_flags_do_not_change(self):
        rows = [pfam("PF99999"), go_row("GO:0016491")]
        gene = gene_of(place(rows))
        off = gene_of(place(rows, ontology=None))  # the same rows without the rule's GO sign: the gene as it was
        assert off.role == "unknown_conserved"
        for field in ("level", "protein_class", "subclass", "ec", "integrity", "flags", "conflicts", "reaction_class", "product"):
            assert getattr(gene, field) == getattr(off, field), field

    def test_a_role_a_class_a_core_call_or_a_captain_gives_stands(self):
        evidence = go_row("GO:0016491")
        p450 = one([pfam("PF00067"), evidence])
        assert (p450.role, p450.protein_class) == ("tailoring", "cytochrome_p450")
        assert one([core("antiSMASH"), evidence]).role == "scaffold_biosynthesis"
        captain = ev("context_ingest", "starship_captain", "captain:YR1")
        assert one([captain, evidence]).role == "starship_machinery"

    def test_a_gene_with_no_informative_evidence_is_unknown_and_never_moved(self):
        gene = one([ev("interproscan_ingest", "domain", "mobidb-lite", "G1", level_hint="E5", qualifiers={"member": "MobiDB-lite"})])
        assert gene.role == "unknown"

    def test_the_record_counts_the_genes_by_sign_and_final_role(self):
        rows = [
            pfam("PF99999", "G1"), go_row("GO:0016491", "G1"),
            pfam("PF99999", "G2"), kofam_ec("K09999", "G2", ["2.3.1.85"]), go_row("GO:0016787", "G2"),
            pfam("PF99999", "G3"),
        ]  # fmt: skip
        summary = place(rows, ["G1", "G2", "G3"]).summary["enzyme_role"]
        assert summary["genes_moved"] == 2 and summary["by_sign"] == {"A1": 0, "A2": 0, "A3": 1, "A4": 2} and summary["by_step"] == {"4a": 0, "4b": 0, "4c": 2, "4d": 0}
        assert summary["by_final_role"] == {"other_enzymatic": 2} and summary["method"] == "funsuite-heuristic:enzyme-role" and summary["rule_version"] == "2"

    def test_p4_still_takes_a_role_the_class_does_not_give(self):
        """The enzyme rule decides before P4: at the edge of a BGC a gene with a supported primary-metabolism KO and no class is housekeeping_likely, as before."""
        rows = [*assigned_ko("K01638"), go_row("GO:0016491"), pfam("PF00668", "G2"), core("antiSMASH", "G2")]
        result = place(rows, ["G1", "G2"])
        assert gene_of(result).role == "housekeeping_likely"
        assert result.summary["enzyme_role"]["by_final_role"] == {"housekeeping_likely": 1}


# --------------------------------------------------------------------------- B: cluster membership


class TestClusterMembership:
    ENZYME = [kofam_ec(ecs=["2.5.1.49"])]

    def test_inside_a_detected_cluster_a_reference_that_states_membership_gives_tailoring(self):
        member = swiss()
        gene = one([pfam("PF99999"), *self.ENZYME, member])
        assert (gene.role, gene.level, gene.protein_class) == ("tailoring", "E1", None)
        assert "Role from the characterized reference Swiss-Prot Fungi:Q4WHT8 (reference Q4WHT8) (Swiss-Prot Fungi), whose entry states experimentally that the protein is part of a biosynthetic gene cluster" in gene.summary
        assert '"part of the gene cluster that mediates the biosynthesis"' in gene.summary and member.evidence_id in gene.evidence_ids

    @pytest.mark.parametrize(
        "text",
        [
            "Dehydratase; part of the Pks1 gene cluster that mediates the biosynthesis of an anthraquinone derivative pigment (PubMed:28447400).",
            "Oxidoreductase; part of the gene clusters that mediate the biosynthesis of the host-selective toxins (PubMed:1).",
            "X; part of the cluster that mediates the biosynthesis of shearones, diterpenoid pyrones (PubMed:2).",
            "X; part of the satratoxin SC1 cluster involved in the biosynthesis of satratoxins (PubMed:3).",
            "X; part of the tra gene cluster that produces terrestric acid (PubMed:4).",
        ],
    )
    def test_the_wordings_swiss_prot_uses(self, text):
        assert one([pfam("PF99999"), *self.ENZYME, swiss(text=text)]).role == "tailoring"

    @pytest.mark.parametrize(
        "text",
        [
            "Catalyzes the conversion of O-acetyl-L-homoserine into homocysteine in the methionine biosynthesis pathway (PubMed:6381643).",
            "Part of the Pks2 gene cluster that mediates the formation of infectious structures (PubMed:5).",
            "Part of the qa gene cluster that mediates the catabolism of quinic acid (PubMed:6).",
            "Part of the ergochrome gene cluster responsible for the typical purple-black color of the sclerotia (PubMed:7).",
        ],
    )
    def test_a_function_text_that_names_no_biosynthetic_cluster_gives_no_role(self, text):
        gene = one([pfam("PF99999"), *self.ENZYME, swiss(text=text)])
        assert gene.role == "other_enzymatic"

    def test_each_condition_of_the_reference(self):
        enzyme = [pfam("PF99999"), *self.ENZYME]
        assert one([*enzyme, swiss(claims=("activity",))]).role == "other_enzymatic"  # the claim is not membership
        assert one([*enzyme, swiss(claims=())]).role == "other_enzymatic"
        assert one([*enzyme, swiss(e1=False)]).role == "other_enzymatic"  # not a confirmed E1 reference
        other = swiss(database="MIBiG", accession="BGC1:X")
        assert one([*enzyme, other]).role == "other_enzymatic"  # another database
        degraded = [*enzyme, swiss(), pfam("PF00067"), ev("catalytic_integrity", "integrity_status", "PF00067:degraded", "G1", heuristic=True)]
        assert one(degraded).level != "E1"  # a degraded catalytic domain: P16 does not confirm the reference

    def test_a_gene_needs_the_enzyme_rule_first(self):
        """The reference alone moves nothing: the gene must be one the enzyme rule moves."""
        assert one([pfam("PF99999"), swiss()]).role == "other_cellular"  # no enzyme sign: step 4d (T826), not a cluster gene
        kinase = one([pfam("PF99999"), *self.ENZYME, go_row("GO:0004672"), swiss()])
        assert kinase.role == "signaling"  # a protein kinase is signaling before the signs (and so the cluster membership) are read

    def test_never_over_a_class_or_a_core_call(self):
        plp = pfam("PF00155")  # a PLP-dependent enzyme: the class gives other_enzymatic
        gene = one([plp, swiss()])
        assert (gene.protein_class, gene.role) == ("plp_dependent_enzyme", "other_enzymatic")
        assert one([core("antiSMASH"), swiss(), *self.ENZYME]).role == "scaffold_biosynthesis"

    def test_never_outside_a_detected_cluster(self):
        rows = [pfam("PF99999"), *self.ENZYME, swiss()]
        assert one(rows, bgcs={}).role == "other_enzymatic"  # a gene no BGC lists
        assert one(rows, whole=(BGC,)).role == "other_enzymatic"  # the whole-sequence BGC is no cluster
        assert one(rows, bgcs={BGC: ["G1"], "BGC_2": ["G1"]}, whole=(BGC,)).role == "tailoring"  # lists a detected cluster too

    COLLISION = [*assigned_ko("K01638"), kofam_ec("K09998", ecs=["2.5.1.49"]), swiss(), pfam("PF00668", "G2"), core("antiSMASH", "G2")]

    def test_a_gene_rule_b_places_that_p4_would_make_housekeeping_likely_is_other_enzymatic_and_a_conflict_records_both_claims(self):
        """T826 (the user's decision of 2026-11-20): fumarylacetoacetase and its kin are catabolic primary-metabolism enzymes whose Swiss-Prot entry says "part of the ... gene cluster": neither claim is right."""
        gene = gene_of(place(self.COLLISION, ["G1", "G2"]))
        assert gene.role == "other_enzymatic" and "housekeeping_candidate" in gene.flag_names and "membership_support_weak" in gene.flag_names
        assert [c.policy for c in gene.conflicts] == ["P1"]
        note = gene.conflicts[0].note
        assert "Swiss-Prot Fungi:Q4WHT8" in note and "gives tailoring (P1 cluster_membership)" in note and "K01638" in note and "gives housekeeping_likely at a BGC edge (P4)" in note and "enzyme evidence gives other_enzymatic" in note
        assert swiss().evidence_id in gene.conflicts[0].evidence_ids
        assert "P4 does not take the role" in gene.summary and "Role from enzyme evidence with no role-giving class (P20)" in gene.summary
        assert (gene.level, gene.protein_class) == ("E1", None)
        assert place(self.COLLISION, ["G1", "G2"]).summary["enzyme_role"]["p4_collision_cluster_membership_and_housekeeping"] == 1

    def test_a_gene_that_only_carries_the_flag_keeps_the_cluster_membership_role(self):
        """The rule is narrow: the flag alone moves nothing. A gene that is not an edge gene, or whose KO is an uncorroborated eggNOG KO, keeps tailoring."""
        inside = [*assigned_ko("K01638"), kofam_ec("K09998", ecs=["2.5.1.49"]), swiss(), core("antiSMASH", "G0"), pfam("PF00668", "G2"), core("antiSMASH", "G2")]
        gene = gene_of(place(inside, ["G0", "G1", "G2"]))  # an anchor gene lies before it: no edge
        assert gene.role == "tailoring" and "housekeeping_candidate" in gene.flag_names and not gene.conflicts
        eggnog_only = [egg_ko("K01638"), kofam_ec("K09998", ecs=["2.5.1.49"]), swiss(), pfam("PF00668", "G2"), core("antiSMASH", "G2")]
        gene = gene_of(place(eggnog_only, ["G1", "G2"]))  # an edge gene, but its KO is uncorroborated: P4 does not move it
        assert gene.role == "tailoring" and "housekeeping_candidate" in gene.flag_names and not gene.conflicts and "P4 keeps the role" in gene.summary
        assert any("uncorroborated eggNOG KO" in (flag.reason or "") for flag in gene.flags)

    def test_a_gene_with_no_enzyme_sign_is_never_placed_by_rule_b_and_keeps_housekeeping_likely(self):
        rows = [*assigned_ko("K01638"), swiss(), pfam("PF00668", "G2"), core("antiSMASH", "G2")]  # the reference states membership, no sign says it is an enzyme
        gene = gene_of(place(rows, ["G1", "G2"]))
        assert gene.role == "housekeeping_likely" and not gene.conflicts

    @pytest.mark.parametrize(("role", "conflicts"), [("tailoring", 0), ("housekeeping_likely", 0), ("other_enzymatic", 1)])
    def test_the_collision_role_is_data(self, role, conflicts):
        assert "      p4_collision:\n        role: other_enzymatic\n" in POLICIES
        res = resources_with(policies=POLICIES.replace("      p4_collision:\n        role: other_enzymatic\n", f"      p4_collision:\n        role: {role}\n"))
        gene = gene_of(place(self.COLLISION, ["G1", "G2"], res=res))
        assert gene.role == role and len(gene.conflicts) == conflicts
        if role == "tailoring":
            assert "P4 keeps the role: the characterized reference Swiss-Prot Fungi:Q4WHT8" in gene.summary and "(P1, card T825)" in gene.summary

    def test_the_collision_role_is_one_of_the_three_the_loader_names(self):
        with pytest.raises(rc.ReconciliationResourceError, match="p4_collision.role"):
            resources_with(policies=POLICIES.replace("      p4_collision:\n        role: other_enzymatic\n", "      p4_collision:\n        role: transport\n"))


# --------------------------------------------------------------------------- C: tailoring needs a cluster


class TestTailoringNeedsACluster:
    P450 = [pfam("PF00067")]

    def test_a_class_s_tailoring_inside_a_detected_cluster_stands(self):
        gene = one(self.P450)
        assert (gene.role, gene.protein_class, gene.level) == ("tailoring", "cytochrome_p450", "E3")

    @pytest.mark.parametrize("where", ["no BGC", "the whole-sequence BGC"])
    def test_outside_a_detected_cluster_it_is_other_enzymatic_with_the_class_and_level_unchanged(self, where):
        inside = one(self.P450)
        gene = one(self.P450, bgcs={}) if where == "no BGC" else one(self.P450, whole=(BGC,))
        assert gene.role == "other_enzymatic"
        for field in ("level", "protein_class", "subclass", "ec", "integrity", "flags", "reaction_class", "product"):
            assert getattr(gene, field) == getattr(inside, field), field
        assert "which gives tailoring only inside a detected cluster; the gene lies in none, so its role is other enzymatic (P20)" in gene.summary

    def test_only_tailoring_moves(self):
        outside = {"bgcs": {}}
        assert one([pfam("PF00109")], **outside).role == "scaffold_biosynthesis"  # a PKS domain
        assert one([core("antiSMASH")], **outside).role == "scaffold_biosynthesis"
        assert one(tf_call(), **outside).role == "regulation"
        assert one([pfam("PF99999"), go_row("GO:0016491")], **outside).role == "other_enzymatic"

    def test_a_reference_s_or_a_syntenic_tailoring_follows_the_same_rule(self):
        mibig = ev(
            "reference_homology", "ref_hit", "MIBiG:BGC1:X", "G1", level_hint="E1", identity=0.9, q_coverage=0.95, t_coverage=0.95, db_name="MIBiG", db_version="1",
            qualifiers={"database": "MIBiG", "name": "x", "e1_candidate": True, "experimental": True, "experimental_activity": True, "ec": [], "ec_transferable": [], "mibig_category": ["Tailoring"], "mite_reaction": []},
        )  # fmt: skip
        assert one([pfam("PF99999"), mibig]).role == "tailoring"
        assert one([pfam("PF99999"), mibig], bgcs={}).role == "other_enzymatic"

    def test_the_record_counts_them(self):
        result = place([*self.P450, pfam("PF00067", "G2")], ["G1", "G2"], bgcs={BGC: ["G1"]})
        assert [gene_of(result, tag).role for tag in ("G1", "G2")] == ["tailoring", "other_enzymatic"]
        assert result.summary["enzyme_role"]["tailoring_outside_detected_cluster"] == 1

    def test_a_genome_has_no_whole_sequence_bgc_so_nothing_moves(self):
        """Every annotated gene of a genome is in a detected cluster: ``BgcContext.whole_sequence`` is false for every BGC of a genome input."""
        genes = ["G1", "G2", "G3"]
        rows = [pfam("PF00067", tag) for tag in genes]
        result = place(rows, genes, bgcs={"BGC_1": ["G1", "G2"], "BGC_2": ["G3"]})
        assert {gene.role for gene in result.genes} == {"tailoring"}


# --------------------------------------------------------------------------- D: P4 reads the detected clusters


class TestP4DetectedClusters:
    ROWS = [*assigned_ko("K01638"), pfam("PF00668", "G2"), core("antiSMASH", "G2")]

    def test_at_the_edge_of_a_detected_cluster_the_gene_is_housekeeping_likely_as_before(self):
        assert gene_of(place(self.ROWS, ["G1", "G2"])).role == "housekeeping_likely"

    def test_the_whole_sequence_bgc_is_no_edge(self):
        result = place(self.ROWS, ["G1", "G2"], whole=(BGC,))
        gene = gene_of(result)
        assert gene.role == "unknown_conserved" and gene.flag_names >= {"housekeeping_candidate"}  # the flag is P4's and stays
        assert "membership_support_weak" not in gene.flag_names  # P13 reads the detected clusters too (T826: its own switch, below)
        assert result.summary["enzyme_role"]["p4_edge_at_whole_sequence_bgc_not_counted"] == 1

    def test_a_gene_in_a_detected_cluster_and_the_whole_sequence_bgc_is_an_edge_of_the_detected_one(self):
        result = place(self.ROWS, ["G1", "G2"], bgcs={BGC: ["G1", "G2"], "BGC_2": ["G1", "G2"]}, whole=(BGC,))
        assert gene_of(result).role == "housekeeping_likely"

    def test_the_policy_switch_gives_the_old_rule_back(self):
        assert POLICIES.count("detected_clusters_only: true") == 2  # P4's (T825) and P13's (T826)
        old = resources_with(policies=POLICIES.replace("    detected_clusters_only: true\n  P5:", "    detected_clusters_only: false\n  P5:", 1))
        gene = gene_of(place(self.ROWS, ["G1", "G2"], whole=(BGC,), res=old))
        assert gene.role == "housekeeping_likely"
        assert "membership_support_weak" not in gene.flag_names  # P13's own switch is still on


# --------------------------------------------------------------------------- P13 reads the detected clusters (T826)


class TestP13DetectedClusters:
    """The flag ``membership_support_weak`` is set at the edge of a DETECTED cluster. On a Starship where no detector called a cluster the whole element is one BGC with every gene in it and usually no anchor
    gene, so every gene is an edge gene and CoreFinder calls most of them other: the flag said nothing."""

    KO = [*assigned_ko("K01638")]
    OTHER = [ev("context_ingest", "corefinder_gene_role", "other", "G1", qualifiers={})]

    def test_a_gene_of_the_whole_sequence_bgc_gets_no_flag(self):
        for rows in (self.KO, self.OTHER):
            gene = gene_of(place(rows, ["G1"], whole=(BGC,)))
            assert "membership_support_weak" not in gene.flag_names
        assert "housekeeping_candidate" in gene_of(place(self.KO, ["G1"], whole=(BGC,))).flag_names  # P4's flag has no edge condition and is unchanged
        assert place(self.KO, ["G1"], whole=(BGC,)).summary["enzyme_role"]["p13_flag_at_whole_sequence_bgc_not_set"] == 1

    def test_a_gene_at_the_edge_of_a_detected_cluster_keeps_the_flag(self):
        for rows in (self.KO, self.OTHER):
            assert "membership_support_weak" in gene_of(place(rows, ["G1"])).flag_names

    def test_a_gene_in_a_detected_cluster_and_the_whole_sequence_bgc_is_judged_by_the_detected_one(self):
        gene = gene_of(place(self.KO, ["G1"], bgcs={BGC: ["G1"], "BGC_2": ["G1"]}, whole=(BGC,)))
        assert "membership_support_weak" in gene.flag_names

    def test_the_switch_gives_the_old_rule_back(self):
        text = POLICIES.replace("    corefinder_label: other\n    detected_clusters_only: true\n", "    corefinder_label: other\n    detected_clusters_only: false\n", 1)
        assert text != POLICIES
        old = resources_with(policies=text)
        for rows in (self.KO, self.OTHER):
            assert "membership_support_weak" in gene_of(place(rows, ["G1"], whole=(BGC,), res=old)).flag_names

    def test_nothing_but_the_flag_changes(self):
        text = POLICIES.replace("    corefinder_label: other\n    detected_clusters_only: true\n", "    corefinder_label: other\n    detected_clusters_only: false\n", 1)
        old = resources_with(policies=text)
        new, before = gene_of(place(self.KO, ["G1"], whole=(BGC,))), gene_of(place(self.KO, ["G1"], whole=(BGC,), res=old))
        a, b = new.model_dump(mode="json"), before.model_dump(mode="json")
        for field in ("flags", "summary", "evidence_ids"):
            a.pop(field), b.pop(field)
        assert a == b and {f for f in before.flag_names} - {f for f in new.flag_names} == {"membership_support_weak"}


# --------------------------------------------------------------------------- E: a TF call with no DBD yields to an enzyme class


class TestATfCallWithoutADbdYieldsToAnEnzymeClass:
    PLP = pfam("PF00155")  # a PLP-dependent enzyme: a class that follows the transcription-factor class in the class map, role other_enzymatic

    def test_the_enzyme_class_decides_the_role_and_the_tf_call_is_a_p12_conflict(self):
        rows = [*mhr_only(), self.PLP]
        off = resources_with(policies=POLICIES.replace("yield_to_enzyme_class: true", "yield_to_enzyme_class: false"))
        before = one(rows, res=off)
        gene = one(rows)
        assert (before.role, before.protein_class) == ("regulation", "transcription_factor") and not before.conflicts
        assert (gene.role, gene.protein_class, gene.level) == ("other_enzymatic", "plp_dependent_enzyme", "E3")
        assert [conflict.policy for conflict in gene.conflicts] == ["P12"]
        assert "no DNA-binding domain was found" in gene.conflicts[0].note and "tf_without_dbd_check_gene_model" in gene.flag_names
        assert "Other classes in its evidence: transcription factor." in gene.summary
        assert mhr_only()[0].evidence_id in gene.conflicts[0].evidence_ids and self.PLP.evidence_id in gene.conflicts[0].evidence_ids
        assert place(rows).summary["enzyme_role"]["tf_call_yielded_to_enzyme_class"] == 1

    def test_a_tf_call_with_a_dna_binding_domain_is_untouched(self):
        gene = one([*tf_call(basis="dbd", families=("IPR001138",)), self.PLP])
        assert (gene.role, gene.protein_class) == ("regulation", "transcription_factor") and not gene.conflicts

    def test_a_known_regulator_ortholog_supports_the_call_and_keeps_it(self):
        known = ev("transcription_factors", "tf_known_ortholog", "P0001", "G1", heuristic=True, qualifiers={"identity": 0.9})
        gene = one([*mhr_only(), known, self.PLP])
        assert (gene.role, gene.protein_class) == ("regulation", "transcription_factor") and not gene.conflicts

    def test_no_enzyme_class_means_nothing_yields(self):
        for other in (pfam("PF99999"), pfam("PF07690")):  # no class; a transporter class (no enzyme family)
            gene = one([*mhr_only(), other])
            assert (gene.role, gene.protein_class) == ("regulation", "transcription_factor") and not gene.conflicts

    def test_an_enzyme_class_that_wins_anyway_records_nothing(self):
        gene = one([*mhr_only(), pfam("PF00067")])  # the P450 class precedes the transcription-factor class in the class map
        assert (gene.role, gene.protein_class) == ("tailoring", "cytochrome_p450") and not gene.conflicts


# --------------------------------------------------------------------------- the policies as data


class TestThePolicyData:
    def test_the_package_policies_load_and_state_the_rule(self):
        rule = rc.load_resources().enzyme_role
        assert rule is not None and rule.role == "other_enzymatic" and rule.rule_version == "2"
        assert rule.go_root == "GO:0003824" and "GO:0003824" in rule.go_generic and rule.kinase_roots == ("GO:0004672",)
        assert rule.outside_from_role == "tailoring" and rule.membership.role == "tailoring" and rule.membership.claim == "pathway_membership"

    @pytest.mark.parametrize(
        ("old", "new", "says"),
        [
            ("    kinase_roots:\n      - \"GO:0004672\"  # protein kinase activity\n", "    kinase_roots: []\n", "kinase roots"),
            ("        root: \"GO:0003824\"  # catalytic activity\n", "        root: catalytic\n", "GO ids"),
            ("    method: funsuite-heuristic:enzyme-role\n", "    method: other\n", "P20 method"),
            ("      from_role: tailoring\n      to_role: other_enzymatic\n", "      from_role: tailoring\n      to_role: transport\n", "outside_cluster"),
            ("      claim: pathway_membership\n", "      claim: ''\n", "cluster_membership claim"),
            ("      p4_collision:\n        role: other_enzymatic\n        curation_status: proposed\n", "      p4_collision:\n        role: other_enzymatic\n        curation_status: maybe\n", "p4_collision"),
            ("    detected_clusters_only: true\n  P5:", "    detected_clusters_only: maybe\n  P5:", "P4 detected_clusters_only"),
            ("    corefinder_label: other\n    detected_clusters_only: true\n", "    corefinder_label: other\n    detected_clusters_only: maybe\n", "P13 detected_clusters_only"),
            ("    yield_to_enzyme_class: true\n", "    yield_to_enzyme_class: maybe\n", "yield_to_enzyme_class"),
        ],
    )
    def test_a_policy_file_that_breaks_the_rules_is_refused(self, old, new, says):
        assert old in POLICIES, old
        with pytest.raises(rc.ReconciliationResourceError, match=says):
            resources_with(policies=POLICIES.replace(old, new, 1))

    def test_a_pattern_that_is_no_regular_expression_is_refused(self):
        text = POLICIES.replace("        - '\\bpart of\\b[^.;()]{0,60}?\\bclusters?\\b[^.;()]{0,30}?\\bthat produces?\\b'\n", "        - '(unclosed'\n")
        assert text != POLICIES
        with pytest.raises(rc.ReconciliationResourceError, match="pattern"):
            resources_with(policies=text)

    def test_a_policy_id_the_pinned_ontology_lacks_is_refused_when_it_is_handed_over(self):
        small = GoOntology.from_text(OBO.replace("GO:0003924", "GO:0003925"), release="test")
        with pytest.raises(rc.ReconciliationResourceError, match="GO:0003924 is not a term of the pinned Gene Ontology"):
            place([pfam("PF99999")], ontology=small)
        assert enz.ontology_problems(rc.load_resources().enzyme_role, ONTOLOGY) == []

    def test_the_reconciliation_version_moves_with_the_data(self):
        res = rc.load_resources()
        changed = resources_with(policies=POLICIES.replace('"GO:0016818"  # hydrolase activity, acting on acid anhydrides, in phosphorus-containing anhydrides', '"GO:0016818"  # x'))
        assert rc.reconciliation_version(res, rc.thresholds()) != rc.reconciliation_version(changed, rc.thresholds())


# --------------------------------------------------------------------------- mutants of reconcile.py


class TestMutants:
    """Each mutant changes a decision the tests above pin."""

    MUTANTS = {
        "tailoring outside a cluster stays tailoring": (
            "if call.role == rule.outside_from_role and not in_detected_cluster:",
            "if False:",
        ),
        "the whole-sequence BGC is a cluster for the placed role": (
            "placed = _placed_role(call, bool(detected_bgcs), res)",
            "placed = _placed_role(call, bool(gene_bgcs), res)",
        ),
        "membership without the cluster": (
            "and enzyme.membership is not None and in_detected_cluster and call.role == rule.role:",
            "and enzyme.membership is not None and call.role == rule.role:",
        ),
        "P4 reads every BGC": (
            'if p4["detected_clusters_only"] else is_edge_anywhere',
            "if False else is_edge_anywhere",
        ),
        "the enzyme rule also for a gene that has a role": (
            'if role == "unknown_conserved" and not captain_rows and res.enzyme_role is not None:',
            "if not captain_rows and res.enzyme_role is not None:",
        ),
        "a transcription-factor call always yields": (
            "if not tf.rows or not all(",
            "if not tf.rows or all(",
        ),
    }

    CASES = {
        "tailoring outside a cluster stays tailoring": lambda m: place([pfam("PF00067")], bgcs={}, module=m),
        "the whole-sequence BGC is a cluster for the placed role": lambda m: place([pfam("PF00067")], whole=(BGC,), module=m),
        "membership without the cluster": lambda m: place([pfam("PF99999"), kofam_ec(ecs=["2.5.1.49"]), swiss()], bgcs={}, module=m),
        "P4 reads every BGC": lambda m: place(TestP4DetectedClusters.ROWS, ["G1", "G2"], whole=(BGC,), module=m),
        "the enzyme rule also for a gene that has a role": lambda m: place([pfam("PF00067"), go_row("GO:0016491")], module=m),
        "a transcription-factor call always yields": lambda m: place([*tf_call(basis="dbd"), pfam("PF00155")], module=m),
    }

    @pytest.mark.parametrize("mutant", sorted(MUTANTS))
    def test_each_mutant_is_caught(self, mutant, monkeypatch):
        module = mutant_reconcile(monkeypatch, *self.MUTANTS[mutant])
        real = self.CASES[mutant](None)
        mutated = self.CASES[mutant](module)
        assert [(g.role, g.protein_class, g.conflicts and [c.policy for c in g.conflicts]) for g in real.genes] != [
            (g.role, g.protein_class, g.conflicts and [c.policy for c in g.conflicts]) for g in mutated.genes
        ], f"the mutant {mutant!r} changed no decision"


@pytest.mark.integration
def test_the_policy_s_go_ids_are_the_terms_of_the_installed_release():
    """Needs ``funsuite setup --tools go`` (``FUNSUITE_GO_DIR``): every GO id P20 names is a current term of the pinned release, under the name the policy's comment gives."""
    from funsuite_bgc_np import go_ontology

    try:
        installed = go_ontology.open_installed()
    except go_ontology.GoError as exc:
        pytest.skip(f"the Gene Ontology is not installed: {exc}")
    rule = rc.load_resources().enzyme_role
    assert rule is not None and enz.ontology_problems(rule, installed) == []
    assert installed.terms["GO:0003824"].name == "catalytic activity" and installed.terms["GO:0004672"].name == "protein kinase activity"
    assert "GO:0003824" in installed.ancestors("GO:0016491") and "GO:0004672" in installed.ancestors("GO:0004674")
