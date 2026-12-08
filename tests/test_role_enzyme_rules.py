"""T825: the role rules of 2026-11-20 (``docs/bgc_annotate.md`` §6.2 P20, P1 ``cluster_membership``, P12 ``yield_to_enzyme_class``; T823 removed the ``detected_clusters_only`` switches: a BGC exists only when a detector called it).

* **A, the enzyme rule (P20):** a gene that would end ``unknown_conserved`` and has an accepted EC, a confirmed E1 reference with a reaction class, a KofamScan KO whose definition names an EC
  or an InterPro2GO catalytic-activity term takes ``other_enzymatic``; a protein kinase takes ``signaling`` before the signs are read (T826: it was left out in T825); without the ontology the GO sign
  and the kinase step are not assessed. The other steps of P20's fallbacks (T826) are in ``test_new_roles.py``.
* **B, cluster membership (P1):** inside a BGC such a gene whose confirmed E1 Swiss-Prot Fungi reference states membership of a biosynthetic gene cluster takes ``tailoring``.
* **C, tailoring needs a cluster (P20):** ``tailoring`` on a gene that lies in no BGC is ``other_enzymatic``.
* **D, P4 and P13 read the BGCs that list the gene** (a gene in no BGC is no edge gene), and **E, a transcription-factor call with no DNA-binding domain yields to an enzyme class**.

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
    identity: float = 0.95,
    name: str | None = None,
    details: dict[str, Any] | None = None,
) -> AnnotationEvidence:
    """A ``ref_hit`` row of Swiss-Prot Fungi as T445 writes it: the claims its entry has experimental evidence for and the entry's function text. ``name`` is the entry's protein name and
    ``details`` its ``source_details`` (gene names, entry name), as the reference table carries them."""
    return ev(
        "reference_homology",
        "ref_hit",
        f"{database}:{accession}",
        gene,
        level_hint="E1" if e1 else "E3",
        identity=identity,
        q_coverage=0.95,
        t_coverage=0.95,
        db_name=database,
        db_version="1",
        qualifiers={
            "database": database,
            "name": name or f"reference {accession}",
            "e1_candidate": e1,
            "experimental": True,
            "experimental_activity": activity,
            "ec": list(ec),
            "ec_transferable": list(ec) if activity else [],
            "mibig_category": [],
            "mite_reaction": [],
            "experimental_claims": list(claims),
            "function": text,
            **({"source_details": details} if details is not None else {}),
        },
    )


def place(
    rows: list[AnnotationEvidence],
    genes: list[str] | None = None,
    *,
    bgcs: dict[str, list[str]] | None = None,
    ontology: GoOntology | None = ONTOLOGY,
    res: rc.Resources | None = None,
    nomenclature=None,
    tool_runs=None,
    module=None,
):
    """Reconcile ``rows`` for ``genes`` (default: the genes the rows name, in one detected cluster). ``bgcs`` maps a BGC id to its genes (a gene no BGC lists is outside every BGC), ``ontology`` the pinned Gene Ontology (``None``: not handed over)."""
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
        [BgcContext(bgc_id, tuple(tags), None) for bgc_id, tags in bgcs.items()],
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

    def test_never_outside_a_bgc(self):
        rows = [pfam("PF99999"), *self.ENZYME, swiss()]
        assert one(rows, bgcs={}).role == "other_enzymatic"  # a gene no BGC lists
        assert one(rows, bgcs={BGC: ["G1"], "BGC_2": ["G1"]}).role == "tailoring"  # lists a BGC (two)

    COLLISION = [*assigned_ko("K01638"), kofam_ec("K09998", ecs=["2.5.1.49"]), swiss(), pfam("PF00668", "G2"), core("antiSMASH", "G2")]

    def test_a_gene_rule_b_places_that_p4_would_make_housekeeping_likely_is_other_enzymatic_and_a_conflict_records_both_claims(self):
        """T826 (the user's decision of 2026-11-20): fumarylacetoacetase and its kin are catabolic primary-metabolism enzymes whose Swiss-Prot entry says "part of the ... gene cluster": neither claim is right."""
        gene = gene_of(place(self.COLLISION, ["G1", "G2"]))
        assert gene.role == "other_enzymatic" and "housekeeping_candidate" in gene.flag_names and "membership_support_weak" not in gene.flag_names  # no CoreFinder `other` (T829)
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
            assert "P4 keeps the role: the characterized reference Swiss-Prot Fungi:Q4WHT8" in gene.summary and "(P1)" in gene.summary

    def test_the_collision_role_is_one_of_the_three_the_loader_names(self):
        with pytest.raises(rc.ReconciliationResourceError, match="p4_collision.role"):
            resources_with(policies=POLICIES.replace("      p4_collision:\n        role: other_enzymatic\n", "      p4_collision:\n        role: transport\n"))


# --------------------------------------------------------------------------- B: a reference that denies a role of its own protein


#: Excerpts of entries of the Swiss-Prot Fungi table that the reference assets install (release 2026_03): the entry's protein name, the gene names and the entry name of its
#: ``source_details``, the sentence that states the cluster membership and the sentence a denial reading looks at (the rest of each entry's function text is left out; a stop followed
#: by a capital ends a sentence, as in the table). The accession is the entry's.
CLUSTER = "; part of the gene cluster that mediates the biosynthesis of"
ENTRIES: dict[str, dict[str, Any]] = {
    "F1DBB2": {
        "name": "Inosine-5'-monophosphate dehydrogenase",
        "details": {"gene_names": ["mpaF"], "entry_name": "MPAF_PENBR"},
        "text": "Catalyzes the conversion of inosine 5'-phosphate (IMP) to xanthosine 5'-phosphate (XMP) (By similarity). Part of the gene cluster that mediates the biosynthesis of mycophenolic acid (MPA)"
        " (PubMed:21398490). Does not play a role in the biosynthesis of MPA, but is involved in self resistance to MPA, since MPA acts as an inhibitor of IMP dehydrogenases (PubMed:21923907)..",
    },
    # the glyoxalase RDO1 of the itaconate cluster says of itself what the entries of the cluster's other proteins repeat
    "A0A0U2WCB2": {
        "name": "Glyoxalase domain-containing protein RDO1",
        "details": {"gene_names": ["RDO1"], "entry_name": "RDO1_MYCMD"},
        "text": "Glyoxalase domain-containing protein" + CLUSTER + " itaconic acid and 2- hydroxyparaconate (PubMed:26639528, PubMed:27750034). The glyoxalase domain-containing protein RDO1 is not involved"
        " in the biosynthesis of itaconate and 2-hydroxyparaconate, however, it might play a role in the further conversion of 2- hydroxyparaconate to itatartarate (PubMed:27750034)..",
    },
    "A0A0U2IR85": {
        "name": "Mitochondrial tricarboxylate transporter 1",
        "details": {"gene_names": ["MTT1"], "entry_name": "MTT1_MYCMD"},
        "text": "Mitochondrial tricarboxylate transporter" + CLUSTER + " itaconic acid and 2- hydroxyparaconate (PubMed:26639528, PubMed:27750034). The glyoxalase domain-containing protein RDO1 is not"
        " involved in the biosynthesis of itaconate and 2-hydroxyparaconate, however, it might play a role in the further conversion of 2- hydroxyparaconate to itatartarate (PubMed:27750034)..",
    },
    "A0A443HK66": {
        "name": "Highly reducing polyketide synthase VdtX",
        "details": {"gene_names": ["VdtX"], "entry_name": "VDTX1_PAEVA"},
        "text": "Highly reducing polyketide synthase" + CLUSTER + " viriditoxin, one of the 'classical' secondary metabolites produced by fungi and that has antibacterial activity (PubMed:31304040). The highly"
        " reducing polyketide synthase VdtX is not involved in viriditoxin synthesis, but might possibly play a role in the production of additional metabolites not identified yet (PubMed:31304040)..",
    },
    "A0A443HJY8": {
        "name": "O-methyltransferase VdtC",
        "details": {"gene_names": ["VdtC"], "entry_name": "VDTC1_PAEVA"},
        "text": "O-methyltransferase" + CLUSTER + " viriditoxin, one of the 'classical' secondary metabolites produced by fungi and that has antibacterial activity (PubMed:31045362, PubMed:31304040). The highly"
        " reducing polyketide synthase VdtX is not involved in viriditoxin synthesis, but might possibly play a role in the production of additional metabolites not identified yet (PubMed:31045362)..",
    },
    "A0A443HJZ5": {
        "name": "MFS-type transporter VdtG",
        "details": {"gene_names": ["VdtG"], "entry_name": "VDTG1_PAEVA"},
        "text": "MFS-type transporter" + CLUSTER + " viriditoxin, one of the 'classical' secondary metabolites produced by fungi and that has antibacterial activity (PubMed:31304040). Is not essential for"
        " viriditoxin production (PubMed:31304040)..",
    },
    "A0A348AXY2": {
        "name": "Probable thioesterase KK1J",
        "details": {"gene_names": ["kk1J"], "entry_name": "KK1J_CURCL"},
        "text": "Probable thioesterase" + CLUSTER + " KK-1, a novel cyclic depsipeptide with 10 residues (PubMed:29686660). Within the pathway, kk1J is not essential for the biosynthesis of KK-1, but plays a role"
        " for efficient production via correction of peptide chain synthesis by kk1B (Probable).",
    },
    "E5A7D9": {
        "name": "Highly reducing polyketide synthase pks5",
        "details": {"gene_names": ["pks5"], "entry_name": "PKS5_LEPMJ"},
        "text": "Highly reducing polyketide synthase" + CLUSTER + " abscisic acid (ABA), a phytohormone that acts antagonistically toward salicylic acid (SA) (PubMed:31034868). Pks5 is clearly not involved in the"
        " production of ABA. Nonetheless, the possibility cannot be excluded that pks5 may modify ABA into another compound.",
    },
    # no gene name in this entry: its symbol is the part of the entry name before the underscore
    "P9WEF3": {
        "name": "Short chain dehydrogenase vniD",
        "details": {"gene_names": [], "entry_name": "VNID_VIRNI"},
        "text": "Short chain dehydrogenase" + CLUSTER + " the oxidized diterpene (-)-vinigrol (PubMed:39489701). VniD is not involved in the biosynthesis of that of (-)-vinigrol that requires only two"
        " enzymes, the diterpene cyclase vniA and the cytochrome P450 monooxygensase vniB (PubMed:39489701)..",
    },
    "Q4WYN5": {
        "name": "Probable alcohol acetyltransferase crmB",
        "details": {"gene_names": ["crmB"], "entry_name": "CRMB_ASPFU"},
        "text": "Probable alcohol acetyltransferase; part of the crm gene cluster that mediates the biosynthesis of a yet unidentified copper-responsive metabolite (PubMed:29844112). In contrast to crmA, is not"
        " involved in the biosynthesis of fumivalines or fumicicolins (PubMed:35973982)..",
    },
    "P9WEI2": {
        "name": "Cytochrome P450 monooxygenase claW",
        "details": {"gene_names": ["claW"], "entry_name": "CLAW_AMPCV"},
        "text": "Cytochrome P450 monooxygenase" + CLUSTER + " clavilactone A, a meroterpenoid (PubMed:38602511). Cytochrome P450 monooxygenases claO, claP, claQ, claU, and claW are close orthologs. These"
        " monooxygenases are not involved in clavilactone A biosynthesis nor its modification (PubMed:38602511).",
    },
    "A0A2I2F2I5": {
        "name": "Acetolactate synthase catalytic subunit, mitochondrial",
        "details": {"gene_names": ["cfoL"], "entry_name": "CFOL_ASPCN"},
        "text": "Acetolactate synthase catalytic subunit, mitochondrial" + CLUSTER + " chlorflavonin, a fungal flavonoid with acetolactate synthase inhibitory activity (PubMed:36704842). Is not direcly"
        " involved in chlorflavonin biosynthesis but acts as a self-resistant protein that effectively confers chlorflavonin resistance to the native host (PubMed:36704842).",
    },
    "S7Z6X4": {
        "name": "Cytochrome P450 monooxygenase opdE",
        "details": {"gene_names": ["opdE"], "entry_name": "OPDE_PENO1"},
        "text": "Cytochrome P450 monooxygenase" + CLUSTER + " oxopyrrolidines, polyketide-amino acid hybrid compounds (PubMed:36005526). Does not seem to play a role in oxopyrrolidines A and B biosynthesis"
        " (PubMed:36005526).",
    },
}
#: The entries whose own protein the text denies a role in the biosynthesis, and those whose text leaves the membership as it was (the same reasons, in the order of ``ENTRIES``).
DENIED = ("F1DBB2", "A0A0U2WCB2", "A0A443HK66", "E5A7D9", "P9WEF3", "Q4WYN5", "A0A2I2F2I5", "S7Z6X4")
KEPT = {
    "A0A0U2IR85": "the denial is about RDO1, another protein of the itaconate cluster",
    "A0A443HJY8": "the denial is about VdtX, another protein of the viriditoxin cluster",
    "A0A443HJZ5": "is not essential is no denial",
    "A0A348AXY2": "is not essential is no denial",
    "P9WEI2": "These monooxygenases: the subject cannot be told",
}


def entry(accession: str, *, gene: str = "G1", **fields: Any) -> AnnotationEvidence:
    """The ``ref_hit`` row of an entry of ``ENTRIES`` (a confirmed E1 reference with the experimentally evidenced membership claim)."""
    data = ENTRIES[accession]
    return swiss(gene, text=data["text"], accession=accession, name=data["name"], details=data["details"], **fields)


class TestClusterMembershipDenial:
    """P1's ``cluster_membership.denial``: a reference that states membership and says, of its own protein, that it plays no role in the biosynthesis gives rule B nothing."""

    ENZYME = [pfam("PF99999"), kofam_ec(ecs=["2.5.1.49"])]

    def test_a_self_resistance_gene_whose_entry_denies_a_biosynthetic_role_is_no_tailoring_gene(self):
        member = entry("F1DBB2")
        gene = one([*self.ENZYME, member])
        assert (gene.role, gene.level, gene.protein_class) == ("other_enzymatic", "E1", None)
        assert member.evidence_id in gene.evidence_ids and not gene.conflicts
        assert "Role from enzyme evidence with no role-giving class (P20): KofamScan K09999 (EC 2.5.1.49); the characterized reference Swiss-Prot Fungi:F1DBB2" in gene.summary
        assert 'states that the protein is part of a biosynthetic gene cluster ("Part of the gene cluster that mediates the biosynthesis") and also, of the protein itself, ' in gene.summary
        assert 'that it plays no role in the biosynthesis ("Does not play a role in the biosynthesis"), so its cluster membership is not read (P1)' in gene.summary
        assert "tailoring" not in gene.summary.lower()

    def test_the_same_entry_with_no_denial_still_gives_tailoring(self):
        """The control: the entry's membership sentence alone is what rule B has always read."""
        text = ENTRIES["F1DBB2"]["text"].split(" Does not play")[0]
        gene = one([*self.ENZYME, swiss(text=text, accession="F1DBB2", name="Inosine-5'-monophosphate dehydrogenase", details=ENTRIES["F1DBB2"]["details"])])
        assert gene.role == "tailoring" and "so its cluster membership is not read" not in gene.summary

    def test_outside_a_cluster_the_summary_does_not_speak_of_a_membership_no_rule_would_have_applied(self):
        gene = one([*self.ENZYME, entry("F1DBB2")], bgcs={})
        assert gene.role == "other_enzymatic" and "membership is not read" not in gene.summary

    @pytest.mark.parametrize("accession", sorted(ENTRIES))
    def test_each_excerpt_of_an_entry_is_read_as_the_entry_says(self, accession):
        gene = one([*self.ENZYME, entry(accession)])
        if accession in DENIED:
            assert gene.role == "other_enzymatic" and "so its cluster membership is not read (P1)" in gene.summary, accession
        else:
            assert gene.role == "tailoring" and "membership is not read" not in gene.summary, f"{accession}: {KEPT[accession]}"

    def test_every_excerpt_is_in_one_of_the_two_lists(self):
        assert set(ENTRIES) == set(DENIED) | set(KEPT) and not set(DENIED) & set(KEPT)

    @staticmethod
    def denial_of(text: str, *, gene_names: tuple[str, ...] = ("abcA",), entry_name: str = "ABCA_ASPNI", name: str = "Putative enzyme abcA") -> str | None:
        rule = rc.load_resources().enzyme_role
        row = swiss(text=text, name=name, details={"gene_names": list(gene_names), "entry_name": entry_name})
        return enz.own_denial(rule, row)

    @pytest.mark.parametrize(
        "text",
        [
            "Does not play a role in the biosynthesis of X.",
            "Does not play any role in the synthesis of X (PubMed:1).",
            "Plays no role in the production of X (PubMed:1).",
            "Does not participate in the biosynthesis of X.",
            "Is not involved in X biosynthesis.",
            "Is not directly involved in the biosynthesis of X.",
            "Is not direcly involved in X biosynthesis but acts as a self-resistant protein (Swiss-Prot's spelling).",
            "Abca is clearly not directly involved in the production of X.",
            "However, does not play a role in the biosynthesis of X.",
            "Catalyzes the first step, but does not play a role in the biosynthesis of X.",
            "In contrast to abcB, is not involved in the biosynthesis of X.",
            "AbcA is not involved in the biosynthesis of X.",
            "However, abcA is clearly not involved in the production of X.",
            "The putative enzyme abcA does not play a role in the biosynthesis of X.",
            "Putative enzyme abcA is not involved in the biosynthesis of X.",
            "ABCA and abcB are not involved in the biosynthesis of X.",
            "Part of the cluster; does not participate in the biosynthesis of X.",
            # the hedged denials Swiss-Prot writes where a deletion left the product unchanged
            "Does not seem to be involved in the biosynthesis of X.",
            "Does not seem to be involved directly in the biosynthesis of X.",
            "Does not seem to play a direct role in the biosynthesis but might have a regulatory function.",
            "Does not seem to play a role within the pathway.",
            "Does not seem to contribute to the final X product.",
            "AbcA does not seem to play any role in X and Y biosynthesis.",
            "Seems not to play a role in the biosynthesis of X.",
            # a plural verb reads its whole subject, the list
            "The other enzymes from the cluster, abcB, ABCA, abcC and abcD seem not to be involved in the biosynthesis of X.",
            "The remaining enzymes of the cluster, abcA, abcB and abcC, seem not to be involved in X biosynthesis.",
            "The dioxygenases abcA and abcB, as well as the acetyltransferase abcC, do not seem to be involved in the biosynthesis of X.",
            "Four enzymes are sufficient: abcB and abcC; the oxidase abcD and the putative enzyme abcA do not seem to play a role in biosynthesis of X.",
        ],
    )
    def test_the_wordings_of_a_denial_of_the_entrys_own_protein(self, text):
        assert self.denial_of(text) is not None, text

    @pytest.mark.parametrize(
        "text",
        [
            "AbcB is not involved in the biosynthesis of X.",
            "The enzyme abcB is not involved in the biosynthesis of X.",
            "Catalyzes the first step, but abcB is not involved in the biosynthesis of X.",
            "These enzymes are not involved in the biosynthesis of X.",
            "The other members of the cluster do not play a role in the biosynthesis of X.",
            "A cluster that is not involved in the biosynthesis of X.",
            "Is not essential for the biosynthesis of X.",
            "Is not required for the production of X.",
            "Is dispensable for the production of X.",
            "Is not involved in the transport of X, directly or in the biosynthesis of Y.",
            "May not play a role in the biosynthesis of X.",
            # a hedged denial of one step, of the transport, or one that names another role inside the pathway, leaves the membership
            "Does not seem to be involved in this step.",
            "Does not seem to be involved in X translocation.",
            "Does not seem to be directly involved in X biogenesis and, like abcB, might be involved in modifications within the X biosynthetic pathway.",
            # a list that does not name the entry's protein, with a plural verb, after a comma or a semicolon
            "The remaining enzymes of the cluster, abcB, abcC and abcD, seem not to be involved in X biosynthesis.",
            "The other enzymes from the cluster, abcB, abcC and abcD seem not to be involved in the biosynthesis of X.",
            "Four enzymes are sufficient: abcA and abcB; the oxidase abcC and the putative enzyme abcD do not seem to play a role in biosynthesis of X.",
            "Does not play a major role in the biosynthesis of X.",
            "Does not play a role in the secretion of X.",
            "Does not play a role in the regulation of the biosynthesis of X.",
            "Is not involved in the transport of X, and in the biosynthesis of Y.",
            "Plays a role in the biosynthesis of X.",
            "",
        ],
    )
    def test_what_leaves_the_membership_as_it_was(self, text):
        assert self.denial_of(text) is None, text

    def test_a_protein_name_is_a_subject_too(self):
        bare = {"gene_names": (), "entry_name": ""}  # no symbol: only the protein name can tell
        assert self.denial_of("The enzyme abcA is not involved in the biosynthesis of X.", **bare) is None  # the name is not repeated in full
        assert self.denial_of("The putative enzyme abcA is not involved in the biosynthesis of X.", **bare) is not None

    def test_the_entry_name_gives_the_symbol_when_the_entry_has_no_gene_name(self):
        text = "AbcA is not involved in the biosynthesis of X."
        assert self.denial_of(text, gene_names=(), entry_name="ABCA_ASPNI", name="Enzyme") is not None
        assert self.denial_of(text, gene_names=(), entry_name="", name="Enzyme") is None

    def test_an_entry_without_details_is_read_by_what_it_says_of_no_subject(self):
        rule = rc.load_resources().enzyme_role
        bare = swiss(text="Does not play a role in the biosynthesis of X.")
        assert enz.own_denial(rule, bare) is not None
        assert enz.own_denial(rule, swiss(text="AbcA is not involved in the biosynthesis of X.")) is None

    def test_the_best_reference_that_states_the_membership_decides(self):
        """A weaker reference is never turned to: the nearest entry's own words count, whichever way they go."""
        denied, plain = entry("F1DBB2", identity=0.98), entry("A0A443HJZ5", identity=0.90)
        assert one([*self.ENZYME, denied, plain]).role == "other_enzymatic"
        assert one([*self.ENZYME, entry("F1DBB2", identity=0.90), entry("A0A443HJZ5", identity=0.98)]).role == "tailoring"

    def test_an_entry_that_states_no_membership_has_nothing_to_deny(self):
        by_similarity = swiss(text=ENTRIES["F1DBB2"]["text"], claims=(), details=ENTRIES["F1DBB2"]["details"])  # the claim is a transfer by similarity, no experiment
        gene = one([*self.ENZYME, by_similarity])
        assert gene.role == "other_enzymatic" and "membership is not read" not in gene.summary

    def test_the_denial_is_data(self):
        """Without the predicates the entry's membership is read as before."""
        old = "        patterns:\n          - '\\b(?:does|do|did)\\s+not\\s+play\\s+(?:a|any)\\s+role\\s+in\\b"
        assert old in POLICIES
        start = POLICIES.index(old)
        end = POLICIES.index("  P2:\n", start)
        res = resources_with(policies=POLICIES[:start] + "        patterns:\n          - '\\bnever matches anything here\\b'\n" + POLICIES[end:])
        assert one([*self.ENZYME, entry("F1DBB2")], res=res).role == "tailoring"

    def test_the_reconciliation_version_moves_with_the_denial(self):
        res = rc.load_resources()
        changed = resources_with(policies=POLICIES.replace("        curation_status: reviewed\n        details_qualifier:", "        curation_status: decided\n        details_qualifier:"))
        assert rc.reconciliation_version(res, rc.thresholds()) != rc.reconciliation_version(changed, rc.thresholds())


# --------------------------------------------------------------------------- C: tailoring needs a cluster


class TestTailoringNeedsACluster:
    P450 = [pfam("PF00067")]

    def test_a_class_s_tailoring_inside_a_bgc_stands(self):
        gene = one(self.P450)
        assert (gene.role, gene.protein_class, gene.level) == ("tailoring", "cytochrome_p450", "E3")

    def test_outside_a_bgc_it_is_other_enzymatic_with_the_class_and_level_unchanged(self):
        inside = one(self.P450)
        gene = one(self.P450, bgcs={})
        assert gene.role == "other_enzymatic"
        for field in ("level", "protein_class", "subclass", "ec", "integrity", "flags", "reaction_class", "product"):
            assert getattr(gene, field) == getattr(inside, field), field
        assert "which gives tailoring only inside a BGC; the gene lies in none, so its role is other enzymatic (P20)" in gene.summary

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

    def test_a_genome_has_no_gene_outside_a_bgc_so_nothing_moves(self):
        """Every annotated gene of a genome is in a BGC a detector called."""
        genes = ["G1", "G2", "G3"]
        rows = [pfam("PF00067", tag) for tag in genes]
        result = place(rows, genes, bgcs={"BGC_1": ["G1", "G2"], "BGC_2": ["G3"]})
        assert {gene.role for gene in result.genes} == {"tailoring"}


# --------------------------------------------------------------------------- D: P4 and P13 read the BGCs that list the gene (T823)


class TestP4AndP13ReadTheBgcsThatListTheGene:
    """A BGC exists only because a BGC Mining detector called it (T823), so there is no stand-in BGC to ignore: a gene at the edge of a BGC is an edge gene, and a gene in no BGC (a Gene
    Prediction gene no detector called) is never one."""

    ROWS = [*assigned_ko("K01638"), pfam("PF00668", "G2"), core("antiSMASH", "G2")]
    KO = [*assigned_ko("K01638")]
    OTHER = [ev("context_ingest", "corefinder_gene_role", "other", "G1", qualifiers={})]

    def test_at_the_edge_of_a_bgc_the_gene_is_housekeeping_likely(self):
        assert gene_of(place(self.ROWS, ["G1", "G2"])).role == "housekeeping_likely"

    def test_a_gene_in_no_bgc_is_no_edge_gene_and_keeps_p4s_flag(self):
        result = place(self.KO, ["G1"], bgcs={})
        gene = gene_of(result)
        assert gene.role == "unknown_conserved" and "housekeeping_candidate" in gene.flag_names  # P4's flag has no edge condition and stays
        assert "membership_support_weak" not in gene.flag_names  # P13: no BGC, no edge
        assert "p4_edge_at_whole_sequence_bgc_not_counted" not in result.summary["enzyme_role"] and "p13_flag_at_whole_sequence_bgc_not_set" not in result.summary["enzyme_role"]

    def test_the_switches_of_the_stand_in_are_gone(self):
        res = rc.load_resources()
        assert "detected_clusters_only" not in res.policy("P4") and "detected_clusters_only" not in res.policy("P13")
        assert not hasattr(BgcContext(BGC, ("G1",), None), "whole_sequence")

    def test_a_gene_at_the_edge_of_a_bgc_keeps_the_flag(self):
        assert "membership_support_weak" in gene_of(place([*self.KO, *self.OTHER], ["G1"])).flag_names
        for rows in (self.KO, self.OTHER):  # T829: one signal alone is not weak membership
            assert "membership_support_weak" not in gene_of(place(rows, ["G1"])).flag_names

    def test_a_gene_in_two_bgcs_is_an_edge_gene_when_it_is_one_in_each(self):
        gene = gene_of(place([*self.KO, *self.OTHER], ["G1"], bgcs={BGC: ["G1"], "BGC_2": ["G1"]}))
        assert "membership_support_weak" in gene.flag_names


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
            ("      p4_collision:\n        role: other_enzymatic\n        curation_status: reviewed\n", "      p4_collision:\n        role: other_enzymatic\n        curation_status: maybe\n", "p4_collision"),
            ("      curation_status: reviewed\n      database: Swiss-Prot Fungi\n", "      curation_status: maybe\n      database: Swiss-Prot Fungi\n", "cluster_membership states its curation_status"),
            ("      curation_status: reviewed\n      order: [\"4a\", \"4b\", \"4c\", \"4d\"]\n", "      order: [\"4a\", \"4b\", \"4c\", \"4d\"]\n", "P20 fallbacks states its curation_status"),
            ("    yield_to_enzyme_class: true\n", "    yield_to_enzyme_class: maybe\n", "yield_to_enzyme_class"),
        ],
    )
    def test_a_policy_file_that_breaks_the_rules_is_refused(self, old, new, says):
        assert old in POLICIES, old
        with pytest.raises(rc.ReconciliationResourceError, match=says):
            resources_with(policies=POLICIES.replace(old, new, 1))

    DENIAL = "      denial:\n"

    @pytest.mark.parametrize(
        ("old", "new", "says"),
        [
            ("        curation_status: reviewed\n        details_qualifier:", "        curation_status: maybe\n        details_qualifier:", "denial states its curation_status"),
            ("        details_qualifier: source_details\n", "        details_qualifier: ''\n", "denial details_qualifier is a non-empty string"),
            ("        symbol_key: gene_names\n", "        symbol_key: 3\n", "denial symbol_key is a non-empty string"),
            ("        entry_name_key: entry_name\n", "        entry_name_key: ''\n", "denial entry_name_key is a non-empty string"),
            ("        name_qualifier: name\n", "        name_qualifier: ''\n", "denial name_qualifier is a non-empty string"),
            ("        connectives: [also,", "        connectives: not-a-list\n        was: [also,", "denial connectives is a list of words"),
            ("        connectives: [also,", "        connectives: [' also',", "denial connectives is a list of words"),
        ],
    )
    def test_a_malformed_denial_block_is_refused_and_named(self, old, new, says):
        assert old in POLICIES, old
        with pytest.raises(rc.ReconciliationResourceError, match=says):
            resources_with(policies=POLICIES.replace(old, new, 1))

    def test_a_policy_without_the_denial_block_is_refused(self):
        start = POLICIES.index(self.DENIAL)
        end = POLICIES.index("  P2:\n", start)
        with pytest.raises(rc.ReconciliationResourceError, match="P1 cluster_membership denial is a table"):
            resources_with(policies=POLICIES[:start] + POLICIES[end:])

    @pytest.mark.parametrize(
        ("pattern", "says"),
        [
            ("(unclosed", "denial patterns"),
            (".*", "matches an empty text"),
            ("\\bnever\\b|", "matches an empty text"),
        ],
    )
    def test_a_denial_pattern_that_cannot_compile_or_matches_everything_is_refused(self, pattern, says):
        start = POLICIES.index(self.DENIAL)
        marker = "        patterns:\n"
        at = POLICIES.index(marker, start) + len(marker)
        with pytest.raises(rc.ReconciliationResourceError, match=says):
            resources_with(policies=POLICIES[:at] + f"          - '{pattern}'\n" + POLICIES[at:])

    def test_a_denial_with_no_pattern_is_refused(self):
        start = POLICIES.index(self.DENIAL)
        marker = "        patterns:\n"
        at = POLICIES.index(marker, start)
        end = POLICIES.index("  P2:\n", at)
        with pytest.raises(rc.ReconciliationResourceError, match="denial patterns"):
            resources_with(policies=POLICIES[:at] + "        patterns: []\n" + POLICIES[end:])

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
            "if call.role == rule.outside_from_role and not in_bgc:",
            "if False:",
        ),
        "membership without the cluster": (
            "and enzyme.membership is not None and in_bgc and call.role == rule.role:",
            "and enzyme.membership is not None and call.role == rule.role:",
        ),
        "a gene in no bgc is an edge gene": (
            "return bool(clusters) and not is_core and all(",
            "return not is_core and all(",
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
        "membership without the cluster": lambda m: place([pfam("PF99999"), kofam_ec(ecs=["2.5.1.49"]), swiss()], bgcs={}, module=m),
        "a gene in no bgc is an edge gene": lambda m: place(TestP4AndP13ReadTheBgcsThatListTheGene.KO, ["G1"], bgcs={}, module=m),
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


#: The Swiss-Prot Fungi release on which every entry that states a cluster membership was read for a denial of its own protein, and the entries that reading excludes (each read one by one in the
#: installed table: the entry's own sentence says that the protein plays no role in the biosynthesis, is not directly involved in it, or does not seem to be
#: involved in it; a plural verb's subject is its whole list).
REVIEWED_RELEASE = "2026_03"
REVIEWED_DENIED = {
    # a plain denial of the entry's own protein
    "A0A0U2WCB2": "M. maydis RDO1, the glyoxalase of the itaconate cluster",
    "A0A2I2F2I5": "A. candidus cfoL, an acetolactate synthase subunit of the chlorflavonin cluster that is a self-resistant protein",
    "A0A443HK66": "P. variotii VdtX, the polyketide synthase of the viriditoxin cluster that is not involved in viriditoxin synthesis",
    "E5A7D9": "L. maculans pks5, the polyketide synthase of the abscisic acid cluster that is not involved in the production of ABA",
    "F1DBB2": "P. brevicompactum mpaF, the IMP dehydrogenase of the mycophenolic acid cluster that is a self-resistance gene",
    "P9WEF3": "V. nigra vniD, a short chain dehydrogenase of the vinigrol cluster",
    "P9WEF4": "V. nigra vniE, a FAD-containing monooxygenase of the vinigrol cluster",
    "Q4WYN3": "A. fumigatus crmD, a putative copper transporter of the crm cluster: not involved in the fumivalines or fumicicolins crmA makes",
    "Q4WYN4": "A. fumigatus crmC, a copper-regulated major facilitator transporter of the crm cluster: the same",
    "Q4WYN5": "A. fumigatus crmB, a probable alcohol acetyltransferase of the crm cluster: the same",
    "W6QIT2": "P. roqueforti mpaF, the IMP dehydrogenase of the mycophenolic acid cluster that is a self-resistance gene",
    # a hedged denial of the entry's own protein (policies 1.72.0): "does not seem to be involved in / play a role in", "seem not to be involved in"
    "A0A017SEY2": "A. ruber fogG, a short-chain dehydrogenase of the flavoglaucin cluster",
    "A0A1B1JE71": "Penicillium pigL of the azaphilone pigment cluster: no direct role, perhaps a regulatory one",
    "A0A1C3YKE0": "F. graminearum FGM3 of the fusaoctaxin A cluster (FGM1, FGM2, FGM3 and FGM9, one sentence)",
    "I1S2J3": "F. graminearum FGM9 of the fusaoctaxin A cluster",
    "I1S2J5": "F. graminearum FGM1 of the fusaoctaxin A cluster (the list subject)",
    "I1S2J6": "F. graminearum FGM2 of the fusaoctaxin A cluster (the list subject)",
    "A0A1W5SKT4": "pgmF, a trans-enoyl reductase of the pigment cluster (PgmF and pgmG)",
    "A0A1W5SP56": "pgmG, an MFS transporter of the pigment cluster",
    "Q0CJC4": "A. terreus pgmG, an MFS transporter of the pigment cluster",
    "Q0CJC5": "A. terreus pgmF, a trans-enoyl reductase of the pigment cluster",
    "A0A481WP37": "traE of the terrestric acid cluster, in the conditions the paper used",
    "A0A516F401": "peniD, a dioxygenase of the penifulvin A cluster (peniD, peniF and peniE, one sentence)",
    "A0A516F409": "peniE, an acetyltransferase of the penifulvin A cluster",
    "A0A516F413": "peniF, a dioxygenase of the penifulvin A cluster",
    "A0A8D5RZ52": "esdpJ, an alpha-ketoglutarate-dependent dioxygenase not involved in its pathway",
    "B0XZU9": "A. fumigatus sphI, a ketoreductase of the sphingofungin cluster: perhaps regulation or resistance",
    "C9K203": "A. flavus cpaM, a putative methyltransferase of the cyclopiazonic acid cluster",
    "G9N4A3": "T. virens virJ, a glutamine-tRNA ligase of the virensol cluster",
    "P0DY22": "mfmG, a GMC oxidoreductase not directly involved in 11'-O-desmethylfendlerol biosynthesis",
    "P9WEF8": "mfmJ, a short chain dehydrogenase not directly involved in 11'-O-desmethylfendlerol biosynthesis",
    "P54006": "C. carbonum TOXD, a trans-enoyl reductase of the HC-toxin cluster",
    "P9WEH2": "fsoC, a glucose oxidase-like protein of the fuscoatroside cluster (four other enzymes suffice)",
    "P9WEH3": "fsoB, a cytochrome P450 of the fuscoatroside cluster",
    "Q2TXQ1": "A. oryzae aoiO, an O-methyltransferase of its cluster",
    "S0EG57": "F. fujikuroi FFUJ_09178, a methyltransferase of the DMATS1 cluster",
    "S0ENB0": "F. fujikuroi FFUJ_09176, a cytochrome P450 of the DMATS1 cluster",
    "S7Z6X4": "P. oxalicum opdE, a cytochrome P450 of the oxopyrrolidine cluster",
    "S7ZC62": "P. oxalicum opdI of the oxopyrrolidine cluster",
    "S7ZC70": "P. oxalicum opdB, a cytochrome P450 of the oxopyrrolidine cluster",
    "S7ZC75": "P. oxalicum opdN, a short chain dehydrogenase of the oxopyrrolidine cluster",
    "S8AWN1": "P. oxalicum opdG of the oxopyrrolidine cluster",
    "S8AWN7": "P. oxalicum opdD, a FAD-dependent monooxygenase of the oxopyrrolidine cluster",
    "S8AWQ1": "P. oxalicum opdO of the oxopyrrolidine cluster",
    "W6QCM8": "P. roqueforti anuD, a short-chain dehydrogenase of the annullatin cluster (anuD, anuI and anuJ; not the polyketide synthase anuA)",
    "W6QCN3": "P. roqueforti anuI, a short-chain dehydrogenase of the annullatin cluster",
    "W6QJR3": "P. roqueforti anuJ, a FAD-dependent monooxygenase of the annullatin cluster",
}


@pytest.mark.integration
def test_the_entries_the_denial_excludes_are_the_reviewed_ones():
    """Needs ``funsuite setup --tools refhits``. The denial reads a sentence's subject, and a subject of nothing but connectives is read as the entry's own protein; that is right for "In contrast to
    crmA, is not involved ..." and would be wrong for "The protein RDO1, however, is not involved ..." in the entry of another protein. No entry of the reviewed release is read wrongly (each excluded
    entry was read), so a changed set must be read again.

    The table is the installed ``swissprot_fungi.refs.tsv`` (the package's asset root, ``refhits_db.refhits_root``), read by the package's ``read_references``. Each entry is given to
    ``enzyme_role.read_membership`` as the only confirmed reference of one gene, with the qualifiers ``reference_homology`` copies from the entry's metadata into a ``ref_hit`` row (the
    ``METADATA_KEYS``: the claims, the function text, ``source_details`` and the name); the identity and the evidence id are placeholders, as one reference needs no ranking. The entries that state
    membership AND are denied must be the reviewed set; with another release installed the test fails (the reading is needed exactly then) and says which entries joined and left."""
    from types import SimpleNamespace

    from funsuite_bgc_np import refhits_db

    table = refhits_db.refhits_root() / refhits_db.database_files("swissprot_fungi")["refs"]
    if not table.is_file():
        pytest.skip(f"the Swiss-Prot Fungi reference table is not installed ({table}): funsuite setup --tools refhits")
    rule = rc.load_resources().enzyme_role
    assert rule is not None
    references = refhits_db.read_references(table)
    denied = set()
    for accession, meta in references.items():
        row = SimpleNamespace(qualifiers={key: meta.get(key) for key in refhits_db.METADATA_KEYS}, identity=1.0, evidence_id=accession)
        _, excluded = enz.read_membership(rule, [row])
        if excluded is not None:
            denied.add(accession)
    releases = sorted({str(meta.get("release")) for meta in references.values()})
    joined, left = sorted(denied - set(REVIEWED_DENIED)), sorted(set(REVIEWED_DENIED) - denied)
    assert releases == [REVIEWED_RELEASE] and not joined and not left, (
        f"the installed Swiss-Prot Fungi release is {releases} and the denial's excluded entries were read on {REVIEWED_RELEASE}: read the excluded entries again "
        f"(joined: {joined}; left: {left}), then update REVIEWED_RELEASE and REVIEWED_DENIED"
    )
