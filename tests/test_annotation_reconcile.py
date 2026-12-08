"""T279: BGC Annotate's reconciliation, one role, level and summary per gene and per BGC (``docs/bgc_annotate.md`` §5, §6, §7).

Every policy of §6.2 is data (``resources/annotation_policies.yaml``) and has a test here on synthetic evidence rows, built
through the contract's own model (``AnnotationEvidence.create``), so a row a test uses is a row an annotator could write.
Two policies whose sources are not built yet (P2's structure hits, T287; P11's fungal SM library, T283) have no annotator a
row could name: their tests hand reconciliation its own ``Row`` directly. The switches of the decision cards (T336, T338,
T340, T342, T332) are flipped one by one (T340's MEROPS floor and T342's P7 at the family level are at the user's answers,
decision 42). Nothing here runs a tool or reads a results tree.
"""

from __future__ import annotations

import functools
import hashlib
import json
import random
import re
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
import yaml

from funsuite_bgc_np.annotation_contract import vocabulary
from funsuite_bgc_np.bgc_annotate import context_ingest as ci
from funsuite_bgc_np.bgc_annotate import enzyme_role as enz
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate.reconcile import BgcContext, GeneInput, Row, reconcile
from funsuite_bgc_np.consolidation import models
from funsuite_bgc_np.consolidation.models import (
    ANNOTATION_RECONCILE_METHOD,
    AnnotationEvidence,
    AnnotationToolRun,
    BgcAnnotateReport,
    CaptainProximity,
    GeneAnnotation,
)
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

REPO = Path(__file__).resolve().parents[1]
RESOURCES = REPO / "src" / "funsuite_bgc_np" / "resources"
BGC = "BGC_001_NC_TEST.1"


def key(name: str) -> str:
    return hashlib.sha256(name.encode()).hexdigest()


def _evidence_class(annotator: str, feature_type: str) -> str:
    entry = vocabulary().feature_types[feature_type]
    return next(e.evidence_class for e in entry.emitters if e.annotator == annotator)


def ev(
    annotator: str,
    feature_type: str,
    feature_id: str,
    gene: str = "G1",
    *,
    level_hint: str = "E3",
    qualifiers: dict[str, Any] | None = None,
    heuristic: bool = False,
    bgc: str = BGC,
    tool: str = "tool",
    bgc_id: str | None = None,
    **fields: Any,
) -> AnnotationEvidence:
    """One evidence row of ``gene`` as ``annotator`` would write it (the contract validates it); with ``bgc_id``, a BGC
    row of that BGC (spec §3.2)."""
    tool, method = ("funsuite", "funsuite-heuristic:test") if heuristic else (tool, f"upstream:{tool}@1")
    identity = {"bgc_id": bgc_id, "bgc_ids": [bgc_id]} if bgc_id else {"locus_tag": gene, "bgc_ids": [bgc], "seq_key": key(gene)}
    return AnnotationEvidence.create(
        **identity,
        annotator=annotator,
        tool=tool,
        tool_version="1",
        method=method,
        feature_type=feature_type,
        feature_id=feature_id,
        evidence_class=_evidence_class(annotator, feature_type),
        level_hint=level_hint,
        qualifiers=qualifiers or {},
        **fields,
    )


def pfam(accession: str, gene: str = "G1", start: int = 10, end: int = 200, **qualifiers: Any) -> AnnotationEvidence:
    return ev("interproscan_ingest", "domain", accession, gene, q_start=start, q_end=end, qualifiers={"member": "Pfam", **qualifiers})


def go(term: str, gene: str = "G1", *, db_name: str = "InterPro") -> AnnotationEvidence:
    """A ``go_term`` row as ``interproscan_ingest`` writes it: one per GO term and source (``InterPro`` or ``PANTHER``), each
    with its own release (the evidence id hashes ``db_version``, not ``db_name``, so two sources of one term are two rows)."""
    release = {"InterPro": "106.0", "PANTHER": "PANTHER 19.0"}[db_name]
    return ev("interproscan_ingest", "go_term", term, gene, db_name=db_name, db_version=release, qualifiers={"source": db_name})


def integrity(pfam_accession: str, status: str, gene: str = "G1", **qualifiers: Any) -> AnnotationEvidence:
    return ev("catalytic_integrity", "integrity_status", f"{pfam_accession}:{status}", gene, heuristic=True, qualifiers=qualifiers or None)


def merops_row(
    family: str,
    gene: str = "G1",
    *,
    homologue: bool = False,
    inhibitor: bool = False,
    merops_id: str | None = None,
    name: str | None = None,
    level_hint: str | None = None,
    **fields: Any,
) -> AnnotationEvidence:
    """A ``peptidase_family`` row as T273 writes it since T477: a peptidase unit's family at E3, or, when its best hit is a
    non-peptidase homologue (identifier X.9nn), the family labelled so at E4, with ``non_peptidase_homologue`` set."""
    qualifiers = {"inhibitor": inhibitor, "non_peptidase_homologue": homologue}
    if merops_id:
        qualifiers["merops_id"] = merops_id
    if name:
        qualifiers["name"] = name
    return ev(
        "merops",
        "peptidase_family",
        family,
        gene,
        level_hint=level_hint or ("E4" if homologue else "E3"),
        feature_label=f"{family} non-peptidase homologue" if homologue else family,
        qualifiers=qualifiers,
        **fields,
    )


def ref(
    gene: str = "G1",
    *,
    database: str = "Swiss-Prot Fungi",
    accession: str = "P00001",
    identity: float = 0.95,
    coverage: float = 0.95,
    e1: bool = True,
    experimental: bool = True,
    activity: bool | None = None,
    ec: list[str] | None = None,
    ec_transferable: list[str] | None = None,
    category: list[str] | None = None,
    mite_reaction: list[dict[str, Any]] | None = None,
    withheld: str | None = None,
    relation: str | None = None,
    enzyme: dict[str, tuple[str, str | None]] | None = None,
) -> AnnotationEvidence:
    """A ``ref_hit`` row as T270 writes it, with T468's level and function flags: hint E1 for an E1 candidate, E3 at identity >= 0.30,
    else E4. ``experimental`` is the level (any experimental evidence of the function), ``activity`` the function that transfers
    (a shown activity; default: the same as ``experimental``), ``ec_transferable`` the ECs that may transfer (default: all of ``ec``
    where an activity is shown, else none). ``withheld`` is the ``function_withheld`` reason the annotator writes on an E1 hit whose
    reference shows no activity. ``relation`` (T437) is the taxon relation of the reference's organism to the genome (R0-R5 or ``not_assessed``) as
    ``reference_homology`` writes it: the row then carries ``taxon_relation`` and ``non_independent`` (R0-R2); ``None``: a row written before T437.
    ``enzyme`` (T495) is what the runner's ENZYME check stamped (T489): ``{written EC: (status, normalised EC or None)}``, absent: a row written before the check."""
    hint = "E1" if e1 else ("E3" if identity >= 0.30 else "E4")
    activity = experimental if activity is None else activity
    if ec_transferable is None:
        ec_transferable = list(ec or []) if activity else []
    return ev(
        "reference_homology",
        "ref_hit",
        f"{database}:{accession}",
        gene,
        level_hint=hint,
        identity=identity,
        q_coverage=coverage,
        t_coverage=coverage,
        db_name=database,
        db_version="1",
        qualifiers={
            "database": database,
            "name": f"reference {accession}",
            "e1_candidate": e1,
            "experimental": experimental,
            "experimental_activity": activity,
            "ec": ec or [],
            "ec_transferable": ec_transferable,
            "mibig_category": category or [],
            "mite_reaction": mite_reaction or [],
            **({"function_withheld": withheld} if withheld else {}),
            **({"taxon_relation": relation, "non_independent": relation in ("R0", "R1", "R2")} if relation else {}),
            **(
                {
                    "ec_status": {ec: status for ec, (status, _) in enzyme.items()},
                    "ec_normalised": {ec: normalised for ec, (_, normalised) in enzyme.items()},
                }
                if enzyme
                else {}
            ),
        },
    )


def core(miner: str, gene: str = "G1") -> AnnotationEvidence:
    annotator = {"antiSMASH": "antismash_harvest", "SMIPS": "interproscan_ingest"}.get(miner, "context_ingest")
    return ev(annotator, "miner_core_call", f"{miner}:core", gene, level_hint="E4" if miner == "f-BGM" else "E3")


def corefinder(label: str, gene: str = "G1") -> AnnotationEvidence:
    return ev("context_ingest", "corefinder_gene_role", label, gene, level_hint="E4")


def tm(gene: str = "G1", n: int = 1) -> list[AnnotationEvidence]:
    return [
        ev("localization", "tm_topology", "DeepTMHMM2:TM_HELIX", gene, q_start=10 + 30 * i, q_end=30 + 30 * i)
        for i in range(n)
    ]


def tc(
    feature_id: str, gene: str = "G1", *, level: str = "family", tc_class: str = "2", family: str | None = None, ref_id: str | None = None
) -> AnnotationEvidence:
    """A ``transporter_tc`` row; ``ref_id`` (``<TC number>|<accession>``) names the TCDB protein the best hit is (T539: an entry can be
    on the list of entries that hold an enzyme)."""
    extra = {} if ref_id is None else {"ref_id": ref_id, "tc_id": ref_id.split("|")[0], "accession": ref_id.split("|")[1]}
    return ev(
        "tcdb",
        "transporter_tc",
        feature_id,
        gene,
        identity=0.5,
        q_coverage=0.9,
        t_coverage=0.9,
        qualifiers={"tc_level": level, "tc_class": tc_class, "tc_family": family or feature_id, **extra},
    )


def contp(distance: float = 0.3, tcid: str = "2.A.1.2", gene: str = "G1", *, status: str = "called", reason: str | None = None) -> AnnotationEvidence:
    """A ``transporter_contp`` row as T540 writes it: ConTP's nearest TC prototype within the cut-off (``status`` ``called``), or the mark of a
    protein it did not assess (``not_assessed``, never read as "no vote")."""
    if status == "not_assessed":
        return ev("contp", "transporter_contp", "not_assessed", gene, tool="contp", level_hint="E5", qualifiers={"status": status, "reason": reason or "too long"})
    return ev(
        "contp",
        "transporter_contp",
        tcid,
        gene,
        tool="contp",
        level_hint="E4",
        score=distance,
        score_kind="distance",
        qualifiers={"status": "called", "tc_class": tcid.split(".")[0], "tc_family": ".".join(tcid.split(".")[:3]), "distance": distance},
    )


def done(annotator: str, tool: str = "tool") -> AnnotationToolRun:
    return AnnotationToolRun(
        annotator=annotator, tool=tool, tool_version="1", version_source="live", keys_searched=1, keys_with_rows=1, status="done"
    )


ALL_DONE = [
    done(name)
    for name in (
        "antismash_harvest",
        "interproscan_ingest",
        "context_ingest",
        "reference_homology",
        "eggnog_mapper",
        "kofamscan",
        "dbcan",
        "merops",
        "tcdb",
        "transcription_factors",
        "catalytic_integrity",
        "p450",
        "contp",
    )
] + [done("localization", "DeepTMHMM2"), done("localization", "DeepLoc"), done("localization", "funsuite")]


def run(
    rows: list[AnnotationEvidence],
    genes: list[str] | None = None,
    *,
    tool_runs: list[AnnotationToolRun] | None = None,
    bgcs: dict[str, list[str]] | None = None,
    bgc_rows: dict[str, list[AnnotationEvidence]] | None = None,
    res: rc.Resources | None = None,
    captain: CaptainProximity | None = None,
    module: ModuleType | None = None,
    strands: dict[str, int] | None = None,
):
    """Reconcile ``rows`` for ``genes`` (default: the genes the rows name, in one BGC, in that order); with ``module``, by
    that module's ``reconcile`` (a mutant of :mod:`rc`, :func:`mutant_reconcile`); ``strands`` gives genes a strand (T484); a gene of ``genes`` that
    ``bgcs`` does not list is a gene outside every BGC (a Gene Prediction input annotates them too, T614)."""
    genes = genes or list(dict.fromkeys(row.locus_tag for row in rows)) or ["G1"]
    bgcs = bgcs or {BGC: genes}
    member_of: dict[str, list[str]] = {}
    for bgc_id, tags in bgcs.items():
        for tag in tags:
            member_of.setdefault(tag, []).append(bgc_id)
    by_key: dict[str, list[AnnotationEvidence]] = {}
    for row in rows:
        by_key.setdefault(str(row.seq_key), []).append(row)
    result = (module.reconcile if module is not None else reconcile)(
        [GeneInput(tag, None, tuple(sorted(member_of.get(tag, ()))), key(tag), None, strand=(strands or {}).get(tag)) for tag in genes],
        [BgcContext(bgc_id, tuple(tags), captain) for bgc_id, tags in bgcs.items()],
        by_key,
        bgc_rows or {},
        ALL_DONE if tool_runs is None else tool_runs,
        bgc_searchers={"antismash_harvest", "context_ingest"},
        res=res,
    )
    return result


def mutant_reconcile(monkeypatch, old: str, new: str) -> ModuleType:
    """:mod:`rc` with ``old`` replaced by ``new`` in its source (once), loaded as a module of its own: a mutant a test must
    catch. The package's module is untouched."""
    source = Path(rc.__file__).read_text(encoding="utf-8")
    assert source.count(old) == 1, f"the mutant's text is not in reconcile.py once: {old!r}"
    name = "funsuite_bgc_np.bgc_annotate._reconcile_mutant"
    module = ModuleType(name)
    module.__package__ = "funsuite_bgc_np.bgc_annotate"
    module.__file__ = rc.__file__
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source.replace(old, new), rc.__file__, "exec"), module.__dict__)
    return module


def gene_of(result, tag: str = "G1"):
    return next(gene for gene in result.genes if gene.locus_tag == tag)


def report_of(result) -> SimpleNamespace:
    """What :func:`rc.reconciliation_line` reads of a report: its genes, BGCs and ``metadata.reconciliation``."""
    return SimpleNamespace(genes=result.genes, bgcs=result.bgcs, metadata={"reconciliation": result.summary})


def policies_with_abc_orders(orders: dict[str, str]) -> str:
    """The package's policies with P7's ABC domain order table replaced by ``orders``."""
    text = (RESOURCES / rc.POLICIES_FILE).read_text()
    start, end = text.index("    abc_domain_order:\n"), text.index("  P8:\n")
    return text[:start] + f"    abc_domain_order: {json.dumps(orders)}\n" + text[end:]


def before_t830_text() -> str:
    text = (RESOURCES / rc.POLICIES_FILE).read_text()
    for key in ("core_call_prevails", "ml_core_vote_prevails"):
        text = text.replace(f"    {key}: true\n", f"    {key}: false\n")
    return text


def before_t830() -> rc.Resources:
    """The package's resources with P10's two T830 switches off: a contradicted core call sets no role (the rule before T830)."""
    text = (RESOURCES / rc.POLICIES_FILE).read_text()
    for key in ("core_call_prevails", "ml_core_vote_prevails"):
        assert text.count(f"    {key}: true\n") == 1, key
        text = text.replace(f"    {key}: true\n", f"    {key}: false\n")
    return resources_with(policies=text)


#: P10's four cases in which a core call that prevails gives way, each as the policy text that turns it off.
P10_PARTS = {
    "outranking_reference": ("      databases: [MIBiG]\n      level: E1\n", "      databases: []\n      level: E1\n"),
    "core_compatible_class_keeps_role": ("    core_compatible_class_keeps_role: true\n", "    core_compatible_class_keeps_role: false\n"),
    "ml_vote_yields": ("    ml_vote_yields: true\n", "    ml_vote_yields: false\n"),
    "no_role_labels": ('    no_role_labels:\n      SMIPS: [trans-AT, "PKS-like*"]\n', "    no_role_labels: {}\n"),
}


def p10_without_text(*parts: str) -> str:
    text = (RESOURCES / rc.POLICIES_FILE).read_text()
    for part in parts:
        on, off = P10_PARTS[part]
        assert text.count(on) == 1, part
        text = text.replace(on, off)
    return text


def p10_without(*parts: str) -> rc.Resources:
    """The package's resources with the named cases of P10 turned off (a core call then prevails there, as it did before the case existed)."""
    return resources_with(policies=p10_without_text(*parts))


def smips_call(label: str, gene: str = "G1") -> AnnotationEvidence:
    """A SMIPS anchor call with its own label (``SMIPS:<label>``), as ``interproscan_ingest`` writes it."""
    return ev("interproscan_ingest", "miner_core_call", f"SMIPS:{label}", gene, level_hint="E3")


def mibig_ref(entry: str, protein: str, category: list[str], **kw: Any) -> AnnotationEvidence:
    """A MIBiG ``ref_hit`` row that names its entry and protein as ``reference_homology`` writes them (``mibig_accession``, ``accession``)."""
    row = ref(database="MIBiG", accession=f"{entry}:{protein}", category=category, **kw)
    return row.model_copy(update={"qualifiers": {**row.qualifiers, "mibig_accession": entry, "accession": protein}})


def swissprot_ref(accession: str, *, entry_version: str | None = None, **kw: Any) -> AnnotationEvidence:
    """A Swiss-Prot Fungi ``ref_hit`` row that names its entry as ``reference_homology`` writes it: the ``accession`` qualifier and,
    when one is given, the entry version the row recorded (``source_details.entry_version``, a string in the rows)."""
    row = ref(accession=accession, **kw)
    details = {"source_details": {"entry_version": entry_version}} if entry_version else {}
    return row.model_copy(update={"qualifiers": {**row.qualifiers, "accession": accession, **details}})


def resources_with(
    policies: str | None = None,
    class_map: str | None = None,
    kos: str | None = None,
    ko_specificity: str | None = None,
    tc_calls: str | None = None,
    reference_class: str | None = None,
) -> rc.Resources:
    """The package's resources with one file's text replaced (a test of a policy that needs other data)."""
    return rc.parse_resources(
        policies if policies is not None else (RESOURCES / rc.POLICIES_FILE).read_text(),
        class_map if class_map is not None else (RESOURCES / rc.CLASS_MAP_FILE).read_text(),
        kos if kos is not None else (RESOURCES / rc.KO_FILE).read_text(),
        (RESOURCES / "tf" / "te_domains.tsv").read_text(),
        ko_specificity if ko_specificity is not None else (RESOURCES / "kegg" / "ko_specificity.tsv").read_text(),
        tc_calls_text=tc_calls,
        reference_class_text=reference_class,
    )


@functools.cache
def putative_class_9() -> rc.Resources:
    """The package's resources with TCDB class 9 listed as a putative transport class again (the data's ``putative_classes: ["9"]``): T485's
    behaviour (decision 58, comparison row B17), which the package's data switched off in T539."""
    text = (RESOURCES / "tcdb" / "transport_calls.yaml").read_text()
    assert "putative_classes: []" in text
    return resources_with(tc_calls=text.replace("putative_classes: []", "putative_classes: ['9']"))


def ko_document(kos: list[str]) -> str:
    """A KO list file of P4 holding ``kos`` (a test of P4 that needs a list of its own, not the package's)."""
    return yaml.safe_dump({"version": "test", "status": "listed" if kos else "empty", "curation_status": "reviewed", "maps": [], "kos": kos})


@pytest.fixture(autouse=True)
def _defaults(monkeypatch):
    """Each test starts from the switches as the defaults set them: at the spec's behaviour, or at the user's answer once a
    card is decided (decision 42: T340's MEROPS floor of 0.5, T342's P7 at the TC family level; the annotation pack's T477: a
    family under the floor names no class); a test that flips one does it with monkeypatch."""
    for name, value in (
        ("reconcile_merops_min_unit_coverage", 0.5),
        ("reconcile_class_from_capped_rows", False),
        ("reconcile_p7_family_level", True),
        ("reconcile_ignored_reference_databases", []),
        ("reconcile_ignored_annotators", []),
        ("reconcile_ignored_interproscan_members", []),
    ):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], name, value)


# --------------------------------------------------------------------------- the resources (§6.1 rule 2)


class TestTheResources:
    def test_every_policy_is_data_and_every_class_names_a_role_of_the_spec(self):
        res = rc.load_resources()
        assert set(res.policies["policies"]) == {f"P{n}" for n in range(1, 21)}
        assert all(entry["rule"] for entry in res.policies["policies"].values())
        roles = set(vocabulary().roles)
        assert set(rc.ROLE_WORDS) == roles  # every role has its words in a summary
        assert {klass.role for klass in res.classes} <= roles | {None}
        assert not {klass.role for klass in res.classes} & {"unknown", "unknown_conserved", "housekeeping_likely"}
        # P12 and P5: only one class gives regulation, only one starship_machinery
        assert [k.id for k in res.classes if k.role == "regulation"] == ["transcription_factor"]
        assert [k.id for k in res.classes if k.role == "starship_machinery"] == ["starship_captain", "starship_family_component"]  # T628: the six families
        # the scaffold classes come first, the TCDB-only classes last (§6.1 rule 3: precedence)
        ids = [k.id for k in res.classes]
        assert ids.index("polyketide_synthase") < ids.index("short_chain_dehydrogenase")
        # the classes that name a protein family and give no role come after them: no class above, and no role one gives, ever yields to one of them
        family_names = [k.id for k in res.classes if k.role is None and k.id != "tcdb_accessory_factor"]
        assert len(family_names) == 10 and ids[-len(family_names) :] == family_names
        assert ids[-len(family_names) - 3 : -len(family_names)] == ["tcdb_transport_system", "tcdb_putative_transport_system", "tcdb_accessory_factor"]
        # the TE families are the TF annotator's table, read, never copied; since T776 the class also reads the signed additions (TestTransposableElementSignatures)
        te = rc._te_table((RESOURCES / "tf" / "te_domains.tsv").read_text())
        added = rc._te_signatures((RESOURCES / "tf" / "te_signatures_added.tsv").read_text(), te)["te_specific"][0]
        assert res.klass("transposable_element").any.pfam == te | added and te < res.klass("transposable_element").any.pfam and "PF00078" in te

    def test_every_pfam_accession_of_the_class_map_is_one_and_every_antismash_name_is_antismash_s(self):
        res = rc.load_resources()
        for klass in res.classes:
            for matcher in (klass.any, *klass.all, *( [klass.none] if klass.none else [])):
                assert all(a.startswith("PF") and a[2:].isdigit() and len(a) == 7 for a in matcher.pfam), klass.id
                assert all(i.startswith("IPR") for i in matcher.interpro), klass.id

    def test_the_primary_metabolism_list_is_drawn_from_named_kegg_maps_with_their_release_and_queries(self):
        """The orthologs of named KEGG Metabolism maps, 01110 and the secondary-metabolite maps left out, with the maps, the
        KEGG release and every query recorded, and the terms quoted."""
        res = rc.load_resources()
        doc = res.ko_document
        assert doc["status"] == "listed" and doc["curation_status"] == "reviewed" and doc["version"] == "1"
        named = set(doc["categories_named"])
        assert named == {
            "Carbohydrate metabolism",
            "Energy metabolism",
            "Lipid metabolism",
            "Nucleotide metabolism",
            "Amino acid metabolism",
            "Metabolism of other amino acids",
            "Metabolism of cofactors and vitamins",
        }
        # the list is the union of the listed maps' orthologs, every map of a named category, each with its reason
        assert res.kos == frozenset(ko for entry in doc["maps"] for ko in entry["kos"]) and len(res.kos) > 1000
        assert all(entry["category"] in named and entry["why"] and entry["title"] for entry in doc["maps"] + doc["maps_left_out"])
        listed = {entry["id"] for entry in doc["maps"]}
        left_out = {entry["id"]: entry["why"] for entry in doc["maps_left_out"]}
        assert not listed & set(left_out)
        assert {"map00010", "map00020", "map00030", "map00190", "map00230", "map00240", "map00250", "map00860"} <= listed
        # 01110 and every secondary-metabolite map are left out whole, as categories
        whole = {entry["category"]: entry["maps"] for entry in doc["categories_left_out"]}
        assert "map01110" in whole["Global and overview maps"] and "map00254" in whole["Biosynthesis of other secondary metabolites"]
        assert {"map00900", "map00909"} <= set(whole["Metabolism of terpenoids and polyketides"])
        assert not listed & {m for maps in whole.values() for m in maps}
        # the only 009xx numbers listed are KEGG's two energy maps, nitrogen and sulfur metabolism (not secondary metabolism)
        assert {m for m in listed if m.startswith("map009")} == {"map00910", "map00920"} and "map01110" not in listed
        # a map holding a step fungal BGCs make with their own enzymes is left out, with its evidence
        assert "PMID 8962148" in left_out["map00061"] and "33857369" in left_out["map00100"]
        assert "A4GYZ0" in left_out["map00480"] and "Q4WLD0" in left_out["map00130"]
        # the release and every query, and KEGG's terms in the header with the decision-13 flag
        assert doc["release"]["kegg"].startswith("KEGG Release ") and doc["release"]["organism"].startswith("afm ")
        urls = [query["url"] for query in doc["queries"]]
        assert urls == [
            "https://rest.kegg.jp/info/kegg",
            "https://www.kegg.jp/kegg/docs/relnote.html",
            "https://rest.kegg.jp/get/br:br08901",
            "https://rest.kegg.jp/list/pathway/afm",
            "https://rest.kegg.jp/link/ko/pathway",
        ]
        assert all(len(query["sha256"]) == 64 and query["lines"] > 0 for query in doc["queries"])
        text = (RESOURCES / rc.KO_FILE).read_text()
        assert "https://www.kegg.jp/kegg/legal.html" in text and "Non-academic use of KEGG requires a commercial license" in text
        assert "made available only for academic use by academic" in text and "committed on the terms' silence about copying" in text
        assert "CURATION STATUS: REVIEWED" in text  # the maps kept and the maps left out were read

    def test_the_orthologs_of_the_left_out_secondary_metabolite_steps_are_not_listed(self):
        """The glutathione S-transferase and gamma-glutamyl cyclotransferase (00480: gliotoxin's GliG and GliK), the UbiA
        prenyltransferases and 4-coumarate-CoA ligase (00130: pyripyropene's Pyr6 and Pyr1), the fatty acid synthase
        (00061) and CYP51 (00100) are no primary-metabolism orthologs; malate synthase, glutamine synthetase and IMP
        dehydrogenase are."""
        kos = rc.load_resources().kos
        assert not {"K00799", "K00682", "K06125", "K03179", "K01904", "K00667", "K00668", "K05917", "K09831"} & kos
        assert {"K01638", "K01915", "K00088"} <= kos

    def test_the_file_is_what_its_build_script_renders(self):
        from funsuite_bgc_np.resources import build_primary_metabolism_kos as build

        text = (RESOURCES / rc.KO_FILE).read_text(encoding="utf-8")
        assert text.startswith(build.HEADER)
        assert build.render(yaml.safe_load(text)) == text
        # the curation places every map it names once, and lists none it says KEGG draws no Af293 pathway for
        assert all(build.NO_AFM not in why for listed, why in build.CURATION.values() if listed)

    def test_the_version_is_policies_class_map_and_vocabulary_and_moves_with_each(self, monkeypatch):
        res = rc.load_resources()
        version = rc.reconciliation_version(res, rc.thresholds())
        policies_sha, class_map_sha, vocab_version = version.split("-", 2)
        assert len(policies_sha) == len(class_map_sha) == 64 and vocab_version == vocabulary().version
        # a threshold the policies read is part of the policies as applied
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "p450_reference_min_identity", 0.8)
        assert rc.reconciliation_version(res, rc.thresholds()).split("-")[0] != policies_sha
        # the class map and the KO list too
        edited = (RESOURCES / rc.CLASS_MAP_FILE).read_text() + "\n# edited\n"
        assert resources_with(class_map=edited).class_map_sha256 != res.class_map_sha256
        kos = ko_document(sorted(res.kos - {"K00001"}))
        assert rc.reconciliation_version(resources_with(kos=kos), rc.thresholds()).split("-")[0] != policies_sha

    @pytest.mark.parametrize(
        "edit, says",
        [
            (("  P18:\n", "  P21:\n"), "every policy P1-P20"),
            (("role_giving_max_level: E3", "role_giving_max_level: E9"), "role_giving_max_level"),
            (("family_level_switch: reconcile_p7_family_level", "family_level_switch: nothing"), "P7 names no switch"),
            (('"3.A.1.205": NBD-TMD', '"3.A.1.205": NBD_TMD'), "P7 abc_domain_order '3.A.1.205'"),
            (('"3.A.1.201": TMD-NBD', '"2.A.1.2": TMD-NBD'), "P7 abc_domain_order '2.A.1.2'"),
            (('"3.A.1.201": TMD-NBD', '"3.A.1": TMD-NBD'), "P7 abc_domain_order '3.A.1'"),
            (("abc_nbd_pfam: [PF00005]", "abc_nbd_pfam: []"), "P7 abc_nbd_pfam"),
            (("abc_tmd_pfam: [PF00664, PF01061, PF12698]", "abc_tmd_pfam: [ABC_membrane]"), "P7 abc_tmd_pfam"),
            # P8's CAZy consensus (decision 45, card T395): at least two voters, each an annotator that emits its type
            (("      min_annotators: 2\n", "      min_annotators: 1\n"), "P8 consensus min_annotators is at least 2 \\(one annotator is no consensus\\)"),
            (("      min_annotators: 2\n", "      min_annotators: 4\n"), "at most the 3 sources"),
            (("      min_annotators: 2\n", "      min_annotators: two\n"), "P8 consensus min_annotators"),
            (("annotator: cupp, label: CUPP,", "annotator: cuppy, label: CUPP,"), "P8 consensus source"),
            (("feature_types: [orthology_cazy]}", "feature_types: [cazy_family]}"), "cazy_family is not a feature type eggnog_mapper emits"),
            (("feature_types: [orthology_cazy]}", "feature_types: [no_such_type]}"), "an annotator and feature_types, a list of feature types of the vocabulary"),
            (("feature_types: [orthology_cazy]}", "feature_types: orthology_cazy}"), "an annotator and feature_types, a list of feature types of the vocabulary"),
            (("feature_types: [orthology_cazy]}", "feature_types: []}"), "an annotator and feature_types, a list of feature types of the vocabulary"),
            (("feature_types: [orthology_cazy]}", "feature_types: [orthology_cazy, orthology_cazy]}"), "a feature type is listed once"),
            (
                ("{annotator: eggnog_mapper, label: eggNOG-mapper, feature_types: [orthology_cazy]}", "{annotator: dbcan, label: dbCAN, feature_types: [cazy_subfamily]}"),
                "an annotator is a source once",
            ),
            # dbCAN's candidate row (decision 46, card T399): one of the source's own feature types
            (("candidate_feature_type: cazy_family_candidate}", "candidate_feature_type: cazy_subfamily}"), "candidate_feature_type is one of its feature_types"),
            (("candidate_feature_type: cazy_family_candidate}", "candidate_feature_type: no_such_type}"), "candidate_feature_type is one of its feature_types"),
            (("feature_types: [cazy_family, cazy_family_candidate]", "feature_types: [cazy_family, cupp_group]"), "cupp_group is not a feature type dbcan emits"),
            (("same_cazy_family_from: P8", "same_cazy_family_from: P9"), "P14 same_cazy_family_from names P8"),
            # P8's AA list (T488) is the one list cazy_families.SM_OVERLAP_FAMILIES reads: AA<n> names, once each
            (("cazy_families: [AA1, AA3, AA4, AA7]", "cazy_families: []"), "P8 cazy_families lists CAZy auxiliary-activity families"),
            (("cazy_families: [AA1, AA3, AA4, AA7]", "cazy_families: [AA1, GH5]"), "P8 cazy_families lists CAZy auxiliary-activity families"),
            (("cazy_families: [AA1, AA3, AA4, AA7]", "cazy_families: [AA1, AA1]"), "P8 cazy_families lists CAZy auxiliary-activity families"),
            # P11's exception sources (T488, comparison row C20): named tools, a fallback only after the tools it waits for
            (("      - {tool: SignalP}\n", ""), "P11 exception_gene_sources: DeepTMHMM2 reads only when tools listed before it did not run"),
            (("      - {tool: Phobius, only_when_not_run: [SignalP]}\n", "      - {tool: SignalP}\n"), "P11 exception_gene_sources: .* names a tool once"),
            (("      - {tool: Phobius, only_when_not_run: [SignalP]}\n", "      - {tool: Phobius, only_when_not_run: [TMbed]}\n"), "P11 exception_gene_sources: Phobius reads only when"),
        ],
    )
    def test_a_policies_file_that_breaks_its_rules_is_refused(self, edit, says):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        assert edit[0] in text
        with pytest.raises(rc.ReconciliationResourceError, match=says):
            resources_with(policies=text.replace(*edit))

    @pytest.mark.parametrize("prefixes", ["[gt]", "[G1]", "GT", "[GT, 7]", "[[GT]]"])
    def test_a_cazy_consensus_identifier_is_the_capital_letters_a_family_name_opens_with(self, prefixes):
        text = (RESOURCES / rc.CLASS_MAP_FILE).read_text()
        assert "        cazy_consensus: [GT]\n" in text
        with pytest.raises(rc.ReconciliationResourceError, match="cazy_consensus lists the letters"):
            resources_with(class_map=text.replace("        cazy_consensus: [GT]\n", f"        cazy_consensus: {prefixes}\n"))

    def test_a_class_map_that_asks_for_the_consensus_beside_a_policy_that_states_none_is_refused(self):
        policies = (RESOURCES / rc.POLICIES_FILE).read_text()
        start, end = policies.index("    consensus:\n      min_annotators"), policies.index("  P9:\n")
        without = policies[:start] + policies[end:]
        # the policy file alone is fine: a consensus is optional, no class then names one
        plain = (RESOURCES / rc.CLASS_MAP_FILE).read_text().replace("        cazy_consensus: [GT]\n", "").replace("        cazy_consensus: [GH, CE, PL]\n", "").replace("        cazy_consensus: [AA]\n", "")
        assert resources_with(policies=without.replace("    same_cazy_family_from: P8\n", ""), class_map=plain).cazy is None
        with pytest.raises(rc.ReconciliationResourceError, match="a class names cazy_consensus but P8 states no consensus"):
            resources_with(policies=without.replace("    same_cazy_family_from: P8\n", ""))

    def test_the_cazy_classes_and_the_consensus_sources_of_the_resources_are_the_ones_the_annotators_write(self):
        """The three CAZy classes name the family letters, P8 names the three annotators and the one place each writes its
        family; a feature type the class map names by itself (``cazy_family``) is dbCAN's alone."""
        res = rc.load_resources()
        assert {k.id: k.any.cazy_consensus for k in res.classes if k.any.cazy_consensus} == {
            "glycosyltransferase": ("GT",),
            "carbohydrate_active_enzyme": ("GH", "CE", "PL"),
            "cazy_auxiliary_activity": ("AA",),
        }
        assert res.cazy is not None and res.cazy.min_annotators == 2
        assert [(s.annotator, s.feature_types, s.family_qualifier, s.candidate_feature_type) for s in res.cazy.sources] == [
            ("dbcan", ("cazy_family", "cazy_family_candidate"), None, "cazy_family_candidate"),
            ("cupp", ("cupp_group",), "family", None),
            ("eggnog_mapper", ("orthology_cazy",), None, None),
        ]
        # neither CUPP's, eggNOG-mapper's nor dbCAN's candidate feature type is named by a class on its own: no class alone
        for klass in res.classes:
            for matcher in (klass.any, *klass.all):
                assert not {f.type for f in matcher.features} & {"cupp_group", "orthology_cazy", "cazy_family_candidate"}, klass.id
        # dbCAN's own family still gives each class by its feature identifier (it gives a class alone, as before)
        for class_id in ("glycosyltransferase", "carbohydrate_active_enzyme", "cazy_auxiliary_activity"):
            assert any(f.type == "cazy_family" for f in res.klass(class_id).any.features)

    def test_a_class_map_that_gives_regulation_beside_the_tf_class_is_refused(self):
        text = (RESOURCES / rc.CLASS_MAP_FILE).read_text().replace("  - id: halogenase\n    label: flavin-dependent halogenase\n    role: tailoring", "  - id: halogenase\n    label: flavin-dependent halogenase\n    role: regulation")
        with pytest.raises(rc.ReconciliationResourceError, match="P12"):
            resources_with(class_map=text)

    @pytest.mark.parametrize(
        "edit, says",
        [
            (("      FunBGCeX: [RiPP PP]\n", "      CoreFinder: [RiPP PP]\n"), "P10 ml_labels 'CoreFinder'"),
            (("      FunBGCeX: [RiPP PP]\n", "      f-BGM: [NRPS]\n"), "P10 ml_labels 'f-BGM'"),
            (("      FunBGCeX: [RiPP PP]\n", "      FunBGCeX: RiPP PP\n"), "P10 ml_labels 'FunBGCeX': 'RiPP PP'"),
            (("      FunBGCeX: [RiPP PP]\n", "      FunBGCeX: []\n"), "P10 ml_labels 'FunBGCeX': []"),
            (("      FunBGCeX: [RiPP PP]\n", "      FunBGCeX: [RiPP PP, RiPP PP]\n"), "P10 ml_labels 'FunBGCeX'"),
            (("      FunBGCeX: [RiPP PP]\n", '      FunBGCeX: ["RiPP PP "]\n'), "P10 ml_labels 'FunBGCeX'"),
            (("    ml_labels:\n      FunBGCeX: [RiPP PP]\n", "    ml_labels: [RiPP PP]\n"), "P10 ml_labels is a table"),
            (("    ml_miners: [f-BGM]\n", "    ml_miners: [f-BGM, FunBGCeX]\n"), "P10: a miner is rule-based or ML, not both (FunBGCeX)"),
            (("    ml_miners: [f-BGM]\n", "    ml_miners: f-BGM\n"), "P10 ml_miners lists miner names"),
            (("rule_based_miners: [antiSMASH, SMIPS, icsbgc, FunBGCeX]", "rule_based_miners: [antiSMASH, SMIPS, icsbgc, FunBGCeX:NRPS]"), "P10 rule_based_miners"),
            (("rule_based_miners: [antiSMASH, SMIPS, icsbgc, FunBGCeX]", "rule_based_miners: [antiSMASH, SMIPS, SMIPS, icsbgc, FunBGCeX]"), "P10 rule_based_miners"),
        ],
    )
    def test_a_malformed_p10_miner_entry_is_refused(self, edit, says):
        """Decision 42 (card T354): two disjoint lists of miner names and, per rule-based miner, the labels that are ML
        votes; anything else is refused when the resources are read, never applied."""
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        assert edit[0] in text
        with pytest.raises(rc.ReconciliationResourceError) as refused:
            resources_with(policies=text.replace(*edit))
        assert says in str(refused.value)


# --------------------------------------------------------------------------- §5 and the level rules


class TestLevels:
    def test_a_gene_with_no_row_or_only_rows_that_inform_nothing_is_e5_unknown(self):
        rows = [
            ev("localization", "subcellular_location", "DeepLoc:Cytoplasm", "G1", level_hint="E4", tool="DeepLoc", feature_label="Cytoplasm", score=0.9, score_kind="probability", qualifiers={"call": "localization"}),
            *tm("G1", 2),
            ev("eggnog_mapper", "ec_number", "EC:1.1.1.1", "G1"),
            corefinder("other", "G1"),
        ]
        result = run(rows, ["G1", "G2"])
        for tag in ("G1", "G2"):
            gene = gene_of(result, tag)
            assert (gene.role, gene.level) == ("unknown", "E5")
        assert gene_of(result).localization == "Cytoplasm" and gene_of(result).tm_count == 2  # said, never a level (§5 rule 1)
        assert gene_of(result).ec == []  # supporting evidence only (§5 rule 3); one family alone is no consensus (P17, T474)
        assert [(v.ec, v.status, v.families) for v in gene_of(result).ec_votes] == [("EC:1.1.1.1", "single_family", ["ORTH"])]
        assert gene_of(result, "G2").tm_count == 0 and gene_of(result, "G2").localization is None

    def test_family_evidence_with_no_role_giving_class_is_unknown_conserved(self):
        result = run([pfam("PF04082"), ev("eggnog_mapper", "orthology_og", "OG1@4751|x")])
        gene = gene_of(result)
        assert (gene.role, gene.level, gene.protein_class) == ("unknown_conserved", "E3", None)

    def test_only_a_reference_reaches_e1_and_any_other_hint_counts_at_most_e3(self):
        row = Row(evidence_id="a" * 20, annotator="x", tool="t", feature_type="domain", feature_id="PF00067", feature_label=None, evidence_class="sequence_model_match", level_hint="E1")
        assert rc.row_level(row, rc.load_resources(), rc.thresholds())[0] == "E3"

    def test_levels_are_only_e1_to_e5_and_e1_needs_no_destroyed_catalytic_site(self):
        # T438 (board decision 56): an integrity nothing assessed does not block E1; the gene says no residue check read it
        result = run([pfam("PF00891"), ref(ec=["2.1.1.-"])])
        gene = gene_of(result)
        assert gene.level == "E1" and gene.integrity == "not_assessed" and gene.reaction_class == "EC 2.1.1.-"
        assert gene.integrity_checked is False and [flag.flag for flag in gene.flags] == ["e1_without_integrity_check"]
        assert "Flags: e1_without_integrity_check" in gene.summary and "not E1" not in gene.summary
        result = run([pfam("PF00891"), ref(ec=["2.1.1.-"]), integrity("PF00891", "competent")])
        gene = gene_of(result)
        assert gene.level == "E1" and gene.reaction_class == "EC 2.1.1.-" and gene.integrity_checked is True and not gene.flags


class TestDonorIndependence:
    """T437 (board decision 56, audit C03): a reference hit to the same strain or species counts, flagged ``non_independent``, and the gene is read
    a second time without such hits (``level_independent``), so both numbers are shown."""

    BASE = [pfam("PF00891"), integrity("PF00891", "competent")]

    def test_an_e1_that_rests_on_a_same_species_donor_alone_is_lower_without_it(self):
        gene = gene_of(run([*self.BASE, ref(ec=["2.1.1.-"], relation="R2")]))
        assert gene.level == "E1" and gene.level_independent == "E3"  # the family evidence stays, the experimental reference does not

    def test_the_same_strain_and_the_genome_s_own_record_are_non_independent_too(self):
        for relation in ("R0", "R1"):
            assert gene_of(run([*self.BASE, ref(ec=["2.1.1.-"], relation=relation)])).level_independent == "E3", relation

    def test_a_donor_of_another_genus_leaves_the_level_where_it_is(self):
        for relation in ("R3", "R4", "R5"):
            gene = gene_of(run([*self.BASE, ref(ec=["2.1.1.-"], relation=relation)]))
            assert gene.level == "E1" and gene.level_independent == "E1", relation

    def test_a_second_independent_e1_donor_keeps_the_level(self):
        rows = [*self.BASE, ref(accession="P00001", identity=0.99, ec=["2.1.1.-"], relation="R2"), ref(accession="P00002", identity=0.7, ec=["2.1.1.-"], relation="R3")]
        gene = gene_of(run(rows))
        assert (gene.level, gene.level_independent) == ("E1", "E1")

    def test_a_hit_whose_relation_is_not_assessed_gives_no_independent_level_never_a_guess(self):
        for relation in ("not_assessed", None):  # the genome records no taxon / a row written before T437
            gene = gene_of(run([*self.BASE, ref(ec=["2.1.1.-"], relation=relation)]))
            assert gene.level == "E1" and gene.level_independent is None, relation
        # a weak hit (hint E4) cannot inform a level: its missing relation does not stop the call
        weak = gene_of(run([*self.BASE, ref(e1=False, identity=0.2, activity=False, relation=None)]))
        assert weak.level_independent == weak.level

    def test_a_gene_with_no_reference_hit_rests_on_no_donor_and_a_run_without_the_search_assesses_nothing(self):
        gene = gene_of(run(self.BASE))
        assert gene.level_independent == gene.level
        without = [done(name) for name in ("antismash_harvest", "interproscan_ingest", "catalytic_integrity")]
        assert gene_of(run(self.BASE, tool_runs=without)).level_independent is None

    def test_the_bgc_counts_the_independent_levels_and_are_absent_when_a_gene_could_not_be_assessed(self):
        rows = [*self.BASE, ref(ec=["2.1.1.-"], relation="R2")]
        result = run(rows, ["G1", "G2"])
        (bgc,) = result.bgcs
        assert bgc.level_counts["E1"] == 1 and bgc.level_counts_independent is not None
        assert bgc.level_counts_independent["E1"] == 0 and sum(bgc.level_counts_independent.values()) == 2
        unassessed = run([*self.BASE, ref(ec=["2.1.1.-"], relation="not_assessed")], ["G1", "G2"])
        assert unassessed.bgcs[0].level_counts_independent is None

    def test_the_run_summary_says_both_numbers_and_the_reason_when_none_could_be_assessed(self):
        result = run([*self.BASE, ref(ec=["2.1.1.-"], relation="R2")])
        block = result.summary["donor_independence"]
        whole = {"all_genes": 1, "assessed_genes": 1, "not_assessed_genes": 0, "without_same_strain_or_species_donors": 0}
        none = {key: 0 for key in whole}
        # a genome input: every gene is in a BGC, so the clusters' counts are the run's and no gene is outside (T731 item 2)
        assert block["assessed"] is True and block["e1"] == {**whole, "in_bgcs": whole, "outside_bgcs": none}
        assert block["genes_with_lower_level_without_donors"] == 1 and block["lower_level_locus_tags"] == ["G1"]
        assert "E1 1 of 1 gene(s) assessed, 0 without same-strain or same-species donors" in rc.reconciliation_line(report_of(result))
        none = run([*self.BASE, ref(ec=["2.1.1.-"], relation=None)]).summary["donor_independence"]
        assert none["assessed"] is False and "genome records no NCBI taxid" in none["reason"]
        no_search = run(self.BASE, tool_runs=[done("catalytic_integrity"), done("interproscan_ingest")]).summary["donor_independence"]
        assert no_search["assessed"] is False and "did not run" in no_search["reason"]

    @staticmethod
    def _step_zero_case():
        """Five E1 genes: G1 and G2 in a BGC, G3 to G5 outside every BGC; the donors' relations decide which stay E1 without them."""

        def gene_rows(tag: str, relation: str) -> list[AnnotationEvidence]:
            return [pfam("PF00891", gene=tag), integrity("PF00891", "competent", gene=tag), ref(tag, ec=["2.1.1.-"], relation=relation)]

        rows = [*gene_rows("G1", "R2"), *gene_rows("G2", "R3"), *gene_rows("G3", "R2"), *gene_rows("G4", "not_assessed"), *gene_rows("G5", "R3")]
        return rows, ["G1", "G2", "G3", "G4", "G5"], {BGC: ["G1", "G2"]}

    def test_the_e1_counts_tell_the_clusters_genes_from_the_genes_outside_them(self):
        """T731 item 2: a Gene Prediction input annotates every protein it kept; the web's line sits beside the lists of the clusters' genes, so the block
        records the four E1 counts of the BGCs' genes (``in_bgcs``) and of the others (``outside_bgcs``) beside the whole run's."""
        rows, genes, bgcs = self._step_zero_case()
        e1 = run(rows, genes, bgcs=bgcs).summary["donor_independence"]["e1"]
        # the cluster holds G1 (an E1 that rests on a same-species donor: lower without it) and G2 (a donor of another genus: stays E1)
        assert e1["in_bgcs"] == {"all_genes": 2, "assessed_genes": 2, "not_assessed_genes": 0, "without_same_strain_or_species_donors": 1}
        # outside: G3 falls, G4 is not assessed (its relation is), G5 stays
        assert e1["outside_bgcs"] == {"all_genes": 3, "assessed_genes": 2, "not_assessed_genes": 1, "without_same_strain_or_species_donors": 1}
        # the whole run's four counts are the two groups' sum, as before the split
        whole = {key: e1["in_bgcs"][key] + e1["outside_bgcs"][key] for key in e1["in_bgcs"]}
        assert {key: e1[key] for key in whole} == whole == {"all_genes": 5, "assessed_genes": 4, "not_assessed_genes": 1, "without_same_strain_or_species_donors": 2}

    def test_each_part_of_the_split_is_needed(self, monkeypatch):
        rows, genes, bgcs = self._step_zero_case()
        right = run(rows, genes, bgcs=bgcs).summary["donor_independence"]["e1"]
        for old, new in [
            ('"in_bgcs": _e1_counts(inside)', '"in_bgcs": _e1_counts(genes)'),
            ('"outside_bgcs": _e1_counts(outside)', '"outside_bgcs": _e1_counts(inside)'),
            ("outside = [gene for gene in genes if not gene.bgc_ids]\n    out[", "outside = []\n    out["),
            ("inside = [gene for gene in genes if gene.bgc_ids]\n    outside", "inside = list(genes)\n    outside"),
            ('"all_genes": sum(1 for gene in genes if gene.level == "E1"),\n        "assessed_genes": sum(1 for gene in assessed if gene.level == "E1"),\n        "not_assessed_genes"', '"all_genes": sum(1 for gene in assessed if gene.level == "E1"),\n        "assessed_genes": sum(1 for gene in assessed if gene.level == "E1"),\n        "not_assessed_genes"'),
        ]:
            module = mutant_reconcile(monkeypatch, old, new)
            assert run(rows, genes, bgcs=bgcs, module=module).summary["donor_independence"]["e1"] != right, old

    def test_a_run_with_no_gene_outside_the_clusters_records_zeros_there_and_a_run_that_assessed_none_still_splits(self):
        rows = [*self.BASE, ref(ec=["2.1.1.-"], relation=None)]  # the genome records no taxon: nothing is assessed
        block = run(rows).summary["donor_independence"]
        assert block["assessed"] is False
        assert block["e1"]["in_bgcs"] == {"all_genes": 1, "assessed_genes": 0, "not_assessed_genes": 1, "without_same_strain_or_species_donors": 0}
        assert block["e1"]["outside_bgcs"] == {"all_genes": 0, "assessed_genes": 0, "not_assessed_genes": 0, "without_same_strain_or_species_donors": 0}

    def test_an_independent_level_is_a_level_and_the_report_validates_its_counts(self):
        result = run([*self.BASE, ref(ec=["2.1.1.-"], relation="R2")])
        with pytest.raises(ValueError):
            GeneAnnotation.model_validate({**gene_of(result).model_dump(), "level_independent": "E9"})
        broken = result.bgcs[0].model_dump()
        broken["level_counts_independent"] = {**broken["level_counts_independent"], "E5": 5}
        with pytest.raises(ValueError, match="level_counts_independent"):
            type(result.bgcs[0]).model_validate(broken)


# --------------------------------------------------------------------------- the policies, one by one


class TestP1References:
    def test_a_characterized_reference_of_another_class_is_family_evidence_and_a_conflict(self):
        result = run([pfam("PF00891"), integrity("PF00891", "competent"), ref(ec=["3.1.1.1"])])
        gene = gene_of(result)
        assert gene.level == "E3" and gene.reaction_class is None
        (conflict,) = gene.conflicts
        assert conflict.policy == "P1" and "EC 3.1.1.1" in conflict.note

    # T495 part 2: the class-consistency check reads the ECs the pinned ENZYME release normalised (T489's stamps), not the ones the source wrote.
    METHYLTRANSFERASE = [pfam("PF00891"), integrity("PF00891", "competent")]

    def test_a_reference_ec_that_enzyme_transferred_into_the_class_is_consistent(self):
        stamps = {"3.1.1.1": ("transferred", "2.1.1.4")}  # written as an esterase, ENZYME's release follows it to a methyltransferase
        gene = gene_of(run([*self.METHYLTRANSFERASE, ref(ec=["3.1.1.1"], enzyme=stamps)]))
        assert gene.level == "E1" and not gene.conflicts

    def test_a_reference_ec_that_enzyme_transferred_out_of_the_class_is_inconsistent_and_the_conflict_names_the_target(self):
        stamps = {"2.1.1.4": ("transferred", "3.1.1.1")}  # written as a methyltransferase, followed to an esterase
        gene = gene_of(run([*self.METHYLTRANSFERASE, ref(ec=["2.1.1.4"], enzyme=stamps)]))
        assert gene.level == "E3"
        (conflict,) = gene.conflicts
        assert conflict.policy == "P1" and "EC 3.1.1.1" in conflict.note and "2.1.1.4 to 3.1.1.1" in conflict.note

    def test_a_reference_ec_that_enzyme_dropped_states_none_and_contradicts_nothing(self):
        for status in ("deleted", "unknown", "ambiguous_transfer"):
            stamps = {"3.1.1.1": (status, None)}
            gene = gene_of(run([*self.METHYLTRANSFERASE, ref(ec=["3.1.1.1"], enzyme=stamps)]))
            assert gene.level == "E1" and not gene.conflicts, status

    def test_one_surviving_ec_is_enough_and_a_row_written_before_the_check_is_read_as_written(self):
        stamps = {"3.1.1.1": ("deleted", None), "2.1.1.4": ("active", "2.1.1.4")}
        assert gene_of(run([*self.METHYLTRANSFERASE, ref(ec=["3.1.1.1", "2.1.1.4"], enzyme=stamps)])).level == "E1"
        unchecked = gene_of(run([*self.METHYLTRANSFERASE, ref(ec=["3.1.1.1"])]))  # no ec_status: the EC as written
        assert unchecked.level == "E3" and unchecked.conflicts

    # T736: the reaction class P1 prints reads the same ECs, so the class check, P17's REF family and the reaction class of one reference agree.
    # Relation R2 and identity 0.95 transfer all four EC fields (decision 56's table), so the number shown is the whole EC.
    def test_the_reaction_class_shows_the_ec_enzyme_transferred_to_and_says_so(self):
        stamps = {"3.1.1.1": ("transferred", "2.1.1.4")}  # written as an esterase, ENZYME's release follows it to a methyltransferase (consistent: T495)
        gene = gene_of(run([*self.METHYLTRANSFERASE, ref(ec=["3.1.1.1"], enzyme=stamps, relation="R2")]))
        assert gene.level == "E1" and gene.reaction_class == "EC 2.1.1.4"  # the base printed EC 3.1.1.1, the number the release no longer holds
        assert "reads its EC numbers as ENZYME release" in gene.summary and "follows 3.1.1.1 to 2.1.1.4" in gene.summary and "(P1)." in gene.summary and "card T" not in gene.summary

    def test_the_reaction_class_of_an_ec_enzyme_dropped_is_none_and_the_summary_says_why(self):
        for status in ("deleted", "unknown", "ambiguous_transfer"):
            stamps = {"2.1.1.4": (status, None)}
            gene = gene_of(run([*self.METHYLTRANSFERASE, ref(ec=["2.1.1.4"], enzyme=stamps, relation="R2")]))
            assert gene.level == "E1" and gene.reaction_class is None, status  # the base printed EC 2.1.1.4
            assert "the release drops 2.1.1.4" in gene.summary, status

    def test_a_dropped_ec_beside_a_surviving_one_leaves_the_survivor_and_names_the_dropped(self):
        stamps = {"3.1.1.1": ("deleted", None), "2.1.1.4": ("active", "2.1.1.4")}
        gene = gene_of(run([*self.METHYLTRANSFERASE, ref(ec=["3.1.1.1", "2.1.1.4"], enzyme=stamps, relation="R2")]))
        assert gene.reaction_class == "EC 2.1.1.4" and "the release drops 3.1.1.1" in gene.summary  # the base printed EC 2.1.1.4, 3.1.1.1

    def test_a_transferred_ec_is_cut_after_it_is_followed_and_a_row_written_before_the_check_is_read_as_written(self):
        stamps = {"3.1.1.1": ("transferred", "2.1.1.4")}
        cut = gene_of(run([*self.METHYLTRANSFERASE, ref(ec=["3.1.1.1"], enzyme=stamps, identity=0.5, relation="R2")]))  # identity 0.50 at R2 transfers three EC fields
        assert cut.reaction_class == "EC 2.1.1.-" and "EC 2.1.1.4 gives EC 2.1.1.-" in cut.summary and "follows 3.1.1.1 to 2.1.1.4" in cut.summary
        unchecked = gene_of(run([*self.METHYLTRANSFERASE, ref(ec=["2.1.1.4"], relation="R2")]))  # no ec_status: the EC as written, no ENZYME note
        assert unchecked.reaction_class == "EC 2.1.1.4" and "reads its EC numbers as ENZYME release" not in unchecked.summary

    def test_an_unchanged_ec_says_nothing_of_enzyme(self):
        stamps = {"2.1.1.4": ("active", "2.1.1.4")}
        gene = gene_of(run([*self.METHYLTRANSFERASE, ref(ec=["2.1.1.4"], enzyme=stamps, relation="R2")]))
        assert gene.reaction_class == "EC 2.1.1.4" and "reads its EC numbers as ENZYME release" not in gene.summary

    def test_a_reference_whose_experiments_are_not_of_an_activity_is_e1_and_transfers_no_function(self):
        # T468 (decision 61): the annotator hands over an E1 candidate whose reference shows no activity with the reason on the row;
        # reconciliation gives the level E1, no reaction class, and says why in the gene's summary and in function_withheld
        why = "its Swiss-Prot entry has experimental evidence of membership of a pathway or gene cluster, not of an activity"
        rows = [pfam("PF00891"), integrity("PF00891", "competent")]
        result = run([*rows, ref(ec=["2.1.1.-"], activity=False, withheld=why)])
        gene = gene_of(result)
        assert gene.level == "E1" and gene.reaction_class is None and not gene.conflicts and gene.function_withheld == why
        assert "Level E1 from the characterized reference Swiss-Prot Fungi:P00001" in gene.summary
        assert f"gives the level E1 and transfers no function: {why}, so no reaction class, EC number or reference name is transferred from it (P1)." in gene.summary
        # a second E1 reference that shows an activity transfers its reaction class and the gene says nothing of the first
        confirmed = gene_of(run([*rows, ref(ec=["2.1.1.-"], activity=False, withheld=why), ref(accession="P00002", ec=["2.1.1.-"], identity=0.8)]))
        assert confirmed.level == "E1" and confirmed.reaction_class == "EC 2.1.1.-" and confirmed.function_withheld is None
        assert why not in confirmed.summary and "Swiss-Prot Fungi:P00002" in confirmed.summary
        # an EC with experimental evidence of its own transfers from a reference that shows no activity
        own = gene_of(run([*rows, ref(ec=["2.1.1.-", "2.1.1.4"], activity=False, ec_transferable=["2.1.1.4"], withheld=None)]))
        assert own.reaction_class == "EC 2.1.1.-" and own.function_withheld is None  # cut to the three fields identity 0.95 allows (T438)
        # no E1 at all (a weak hit): nothing to say
        weak = gene_of(run([*rows, ref(e1=False, identity=0.4, activity=False)]))
        assert weak.level == "E3" and weak.function_withheld is None and "transfer no function" not in weak.summary

    def test_the_best_reference_that_shows_an_activity_gives_the_reaction_class_not_the_closest_one(self):
        rows = [pfam("PF00891"), integrity("PF00891", "competent")]
        closer = ref(accession="P00001", identity=0.99, ec=["2.1.1.-"], activity=False, withheld="its Swiss-Prot entry has experimental evidence of a phenotype, not of an activity")
        farther = ref(accession="P00002", identity=0.7, ec=["2.1.1.7"])
        gene = gene_of(run([*rows, closer, farther]))
        assert gene.level == "E1" and gene.reaction_class == "EC 2.1.1.-" and "Swiss-Prot Fungi:P00002" in gene.summary and gene.function_withheld is None
        assert "EC 2.1.1.7 gives EC 2.1.1.-" in gene.summary  # T438: identity 0.70 transfers three EC fields

    def test_a_knocked_out_mibig_gene_is_e1_keeps_its_role_vote_and_transfers_no_function(self):
        # decision 61 keeps P1's role votes from MIBiG categories for E1 candidates; MIBiG has no reaction class to give either way
        why = "its MIBiG gene function is recorded with Knock-out, not with Activity assay or Heterologous expression"
        rows = [pfam("PF00891"), integrity("PF00891", "competent")]
        gene = gene_of(run([*rows, ref(database="MIBiG", accession="BGC1:KO", category=["Tailoring"], activity=False, withheld=why)]))
        assert (gene.role, gene.level, gene.reaction_class) == ("tailoring", "E1", None) and gene.function_withheld == why
        assert "Characterized reference MIBiG:BGC1:KO" in gene.summary and why in gene.summary

    def test_a_p450_reference_needs_the_p450_identity(self):
        rows = [pfam("PF00067"), integrity("PF00067", "competent")]
        assert gene_of(run([*rows, ref(identity=0.6, ec=["1.14.14.1"])])).level == "E3"
        assert gene_of(run([*rows, ref(identity=0.75, ec=["1.14.14.1"])])).level == "E1"

    def test_the_reaction_class_comes_only_from_an_e1_reference(self):
        mite = [{"description": "x", "evidence": ["Knock-out studies"], "tailoring": ["Methylation"]}]
        result = run([pfam("PF00891"), integrity("PF00891", "competent"), ref(database="MITE", accession="MITE0000001", mite_reaction=mite)])
        assert gene_of(result).reaction_class == "Methylation" and gene_of(result).level == "E1"
        result = run([pfam("PF00891"), ref(database="MITE", accession="MITE0000001", mite_reaction=mite, e1=False, identity=0.4)])
        assert gene_of(result).reaction_class is None and gene_of(result).level == "E3"
        result = run([pfam("PF00891"), integrity("PF00891", "degraded"), ref(database="MITE", accession="MITE0000001", mite_reaction=mite)])
        assert gene_of(result).reaction_class is None and gene_of(result).level == "E3"

    def test_a_characterized_mibig_gene_s_own_category_decides_over_a_core_call_and_its_class(self):
        # fmqC (MIBiG BGC0000355): an NRPS MIBiG curates as Tailoring; antiSMASH and SMIPS call it a core gene
        rows = [pfam("PF00668"), pfam("PF00501", start=300, end=700), core("antiSMASH"), core("SMIPS"), ref(database="MIBiG", accession="BGC0000355:X", category=["Tailoring"])]
        # the function MIBiG records with evidence for a reference confirmed at E1 decides over the core call (P10 outranking_reference)
        gene = gene_of(run(rows))
        assert gene.role == "tailoring" and gene.level == "E1" and gene.protein_class == "nonribosomal_peptide_synthetase"  # no residue rule, still E1
        assert [c.policy for c in gene.conflicts] == ["P1", "P10"]
        p10_note = next(c.note for c in gene.conflicts if c.policy == "P10")
        assert "would make the gene scaffold_biosynthesis" in p10_note and "(MIBiG category Tailoring) gives tailoring" in p10_note
        assert "Role from the characterized reference MIBiG:BGC0000355:X" in gene.summary
        # with the case off the core call prevails and the reference's role is the P10 conflict
        gene = gene_of(run(rows, res=p10_without("outranking_reference")))
        assert gene.role == "scaffold_biosynthesis" and gene.level == "E1"
        assert [c.policy for c in gene.conflicts] == ["P10"] and "tailoring from the characterized reference" in gene.conflicts[0].note
        # with the two switches off (a contradicted call sets no role) the reference decides too
        gene = gene_of(run(rows, res=before_t830()))
        assert gene.role == "tailoring" and gene.level == "E1"
        assert [c.policy for c in gene.conflicts] == ["P1", "P10"]

    def test_only_a_listed_database_and_a_confirmed_reference_decide_over_a_core_call(self):
        nrps = [pfam("PF00668"), pfam("PF00501", start=300, end=700), core("antiSMASH")]
        reaction = [{"description": "x", "evidence": ["Knock-out studies"], "tailoring": ["Cyclization"]}]
        # a MITE entry says which reaction an enzyme catalyses: it does not outrank a detector's call
        mite = gene_of(run([*nrps, ref(database="MITE", accession="MITE0000200", mite_reaction=reaction)]))
        assert mite.role == "scaffold_biosynthesis" and [c.policy for c in mite.conflicts] == ["P10"]
        assert "prevails over tailoring from the characterized reference MITE:MITE0000200" in mite.conflicts[0].note
        # a MIBiG reference that is no E1 candidate casts no role vote at all, so nothing outranks the call
        weak = gene_of(run([*nrps, ref(database="MIBiG", accession="BGC1:X", identity=0.4, e1=False, category=["Tailoring"])]))
        assert weak.role == "scaffold_biosynthesis" and not weak.conflicts
        # the best MIBiG reference decides, whatever a MITE entry of higher identity says
        both = [*nrps, ref(database="MITE", accession="MITE0000200", mite_reaction=reaction, identity=0.99), ref(database="MIBiG", accession="BGC1:Y", identity=0.8, category=["Precursor biosynthesis"])]
        assert gene_of(run(both)).role == "precursor_biosynthesis"
        # a MIBiG reference that says scaffold agrees with the call: the MITE entry stays the recorded conflict
        agree = gene_of(run([*nrps, ref(database="MITE", accession="MITE0000200", mite_reaction=reaction, identity=0.99), ref(database="MIBiG", accession="BGC1:Z", identity=0.8, category=["Scaffold biosynthesis"])]))
        assert agree.role == "scaffold_biosynthesis" and [c.policy for c in agree.conflicts] == ["P10"]

    def test_a_megasynthase_mibig_files_under_precursor_biosynthesis_is_read_as_a_scaffold_gene(self):
        """The seven role corrections of P1 (five megasynthases, and the two trans-acting enoyl reductases of the same two PKS-NRPS
        clusters): the reference's role is the corrected one, only while MIBiG records the category the correction answers, and
        whatever the protein's version."""
        corrections = rc.load_resources().policy("P1")["reference_roles"]["MIBiG"]["role_corrections"]
        assert [(c["entry"], c["protein"], c["recorded"], c["role"]) for c in corrections] == [
            ("BGC0001118", "EAL84397.1", ["Precursor biosynthesis"], "scaffold_biosynthesis"),
            ("BGC0001865", "XP_001798923.1", ["Precursor biosynthesis"], "scaffold_biosynthesis"),
            ("BGC0001866", "XP_028481820.1", ["Precursor biosynthesis"], "scaffold_biosynthesis"),
            ("BGC0002066", "KKP04599.1", ["Precursor biosynthesis"], "scaffold_biosynthesis"),
            ("BGC0002067", "EPS34234.1", ["Precursor biosynthesis"], "scaffold_biosynthesis"),
            ("BGC0002066", "KKP04596.1", ["Precursor biosynthesis"], "scaffold_biosynthesis"),
            ("BGC0002067", "EPS34237.1", ["Precursor biosynthesis"], "scaffold_biosynthesis"),
        ]
        # A trans-acting enoyl reductase is no megasynthase and carries no core call: the corrected reference role is its vote.
        trans_er = gene_of(run([pfam("PF00107"), mibig_ref("BGC0002066", "KKP04596.1", ["Precursor biosynthesis"])]))
        assert trans_er.role == "scaffold_biosynthesis"
        pks = [pfam("PF00109"), pfam("PF02801", start=300, end=420), core("antiSMASH")]
        for protein in ("EAL84397.1", "EAL84397.2"):
            gene = gene_of(run([*pks, mibig_ref("BGC0001118", protein, ["Precursor biosynthesis"])]))
            assert gene.role == "scaffold_biosynthesis" and not gene.conflicts, protein
        # without a core call the corrected role is the reference's vote, and the summary says how the category was read
        alone = gene_of(run([pfam("PF00109"), mibig_ref("BGC0001118", "EAL84397.1", ["Precursor biosynthesis"])]))
        assert alone.role == "scaffold_biosynthesis" and "MIBiG category Precursor biosynthesis, read as scaffold_biosynthesis (P1 role_corrections)" in alone.summary
        # another protein of the entry, and the same protein once MIBiG records another category, are read as MIBiG says
        other = gene_of(run([*pks, mibig_ref("BGC0001118", "EAL84398.1", ["Precursor biosynthesis"])]))
        assert other.role == "precursor_biosynthesis"
        changed = gene_of(run([*pks, mibig_ref("BGC0001118", "EAL84397.1", ["Tailoring"])]))
        assert changed.role == "tailoring"

    def test_a_malformed_role_correction_is_refused_when_the_policies_load(self):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        row = "          - {entry: BGC0001118, protein: EAL84397.1, gene: encA, compound: endocrocin, recorded: [Precursor biosynthesis], role: scaffold_biosynthesis}\n"
        assert text.count(row) == 1
        with pytest.raises(ValueError, match="is no role of the vocabulary"):
            resources_with(policies=text.replace(row, row.replace("role: scaffold_biosynthesis", "role: backbone")))
        with pytest.raises(ValueError, match="role_corrections lists BGC0001118:EAL84397 twice"):
            resources_with(policies=text.replace(row, row + row.replace("EAL84397.1", "EAL84397.2")))
        with pytest.raises(ValueError, match="the categories the reference records"):
            resources_with(policies=text.replace(row, row.replace("recorded: [Precursor biosynthesis], ", "")))

    def test_a_weaker_reference_or_one_without_experiment_gives_no_role(self):
        weak = ref(database="MIBiG", accession="BGC1:X", identity=0.4, e1=False, category=["Tailoring"])
        not_experimental = ref(database="MIBiG", accession="BGC1:Y", experimental=False, category=["Tailoring"])
        for row in (weak, not_experimental):
            gene = gene_of(run([pfam("PF00668"), row]))
            assert gene.role == "scaffold_biosynthesis" and not gene.conflicts

    def test_mibig_other_or_two_categories_give_no_role(self):
        for category in (["Other"], ["Tailoring", "Transport"]):
            gene = gene_of(run([pfam("PF04082"), ref(database="MIBiG", accession="BGC1:Z", category=category)]))
            assert gene.role == "other_cellular"  # no role from the category (P1); T826 step 4d: a confirmed E1 reference with no sign of an enzyme gives other_cellular


class TestP2StructuralHits:
    def test_a_structure_hit_counts_at_most_e4_and_sets_no_role(self):
        res = rc.load_resources()
        row = Row(evidence_id="b" * 20, annotator="structure", tool="foldseek", feature_type="structure_hit", feature_id="AF-P1", feature_label="x", evidence_class="structural_similarity", level_hint="E3", score=0.95)
        assert rc.row_level(row, res, rc.thresholds()) == ("E4", ["P2"])
        call = rc.call_protein([row], res, rc.thresholds(), frozenset({"x"}), frozenset())
        assert (call.level, call.role, call.klass) == ("E4", "unknown_conserved", None)


class TestP3MachineLearning:
    def test_a_corefinder_label_alone_is_e4_and_never_a_role(self):
        # an ML core vote is still capped at E4 and flagged, but with nothing against it it gives the core role (ml_core_vote_prevails)
        gene = gene_of(run([corefinder("biosynthetic")]))
        assert (gene.role, gene.level) == ("scaffold_biosynthesis", "E4")
        assert [flag.flag for flag in gene.flags] == ["core_ml_only"]
        assert "Role from the ML core vote CoreFinder:biosynthetic" in gene.summary
        before = gene_of(run([corefinder("biosynthetic")], res=before_t830()))
        assert (before.role, before.level) == ("unknown_conserved", "E4")

    def test_an_ml_row_is_capped_at_e4_whatever_its_hint(self):
        row = Row(evidence_id="c" * 20, annotator="x", tool="t", feature_type="ec_number", feature_id="EC:1", feature_label=None, evidence_class="ml_prediction", level_hint="E3")
        assert rc.row_level(row, rc.load_resources(), rc.thresholds()) == ("E4", ["P3"])


def egg_ko(ko: str, gene: str = "G1", **kw: Any) -> AnnotationEvidence:
    """An eggNOG-mapper KEGG ortholog row (E3), what P4 and the KO evidence of T493 read."""
    return ev("eggnog_mapper", "kegg_ko", ko, gene, **kw)


def assigned_ko(ko: str, gene: str = "G1") -> list[AnnotationEvidence]:
    """An eggNOG-mapper KO that KofamScan assigns too (T493): the rows P4 may move a role for."""
    return [egg_ko(ko, gene), kofam("kegg_ko", ko, gene)]


class TestP4Housekeeping:
    KOS = ko_document(["K00001"])

    def test_with_an_empty_list_no_gene_is_a_candidate_and_the_summary_says_why(self):
        res = resources_with(kos=ko_document([]))
        result = run([ev("eggnog_mapper", "kegg_ko", "K00001", "G1"), pfam("PF00891", "G2")], res=res)
        assert not gene_of(result).flags and result.summary["p4"]["kos"] == 0
        assert "flags no gene" in result.summary["p4"]["note"] and result.summary["p4"]["curation_status"] == "reviewed"
        line = rc.reconciliation_line(report_of(result))
        assert "P4: the primary-metabolism KO list is empty: P4 flags no gene" in line

    def test_the_package_list_flags_a_primary_metabolism_ortholog_and_the_summary_names_its_maps_and_release(self):
        """Malate synthase (K01638: 00620, 00630) is listed; a glutathione S-transferase (K00799, 00480 left out) is not."""
        res = rc.load_resources()
        rows = [*assigned_ko("K01638", "G1"), egg_ko("K00799", "G2"), pfam("PF00668", "G3")]
        result = run(rows, ["G1", "G2", "G3"])
        assert gene_of(result, "G1").flag_names >= {"housekeeping_candidate"} and gene_of(result, "G1").role == "housekeeping_likely"
        assert "housekeeping_candidate" not in gene_of(result, "G2").flag_names
        p4 = result.summary["p4"]
        assert p4["kos"] == len(res.kos) and p4["maps"] == len(res.ko_document["maps"]) and p4["status"] == "listed"
        assert p4["kegg_release"] == res.ko_document["release"]["kegg"] and p4["kegg_release"] in p4["note"]
        assert "P4:" not in rc.reconciliation_line(report_of(result))

    def test_a_listed_ko_at_an_edge_is_housekeeping_likely_and_in_the_middle_only_a_candidate(self):
        res = resources_with(kos=self.KOS)
        ko = lambda tag: assigned_ko("K00001", tag)  # noqa: E731
        rows = [*ko("G1"), pfam("PF00668", "G2"), *ko("G3"), pfam("PF00067", "G4"), *ko("G5")]
        result = run(rows, ["G1", "G2", "G3", "G4", "G5"], res=res)
        assert gene_of(result, "G1").role == "housekeeping_likely" and gene_of(result, "G5").role == "housekeeping_likely"
        middle = gene_of(result, "G3")
        assert middle.role == "unknown_conserved" and middle.flag_names == {"housekeeping_candidate"}
        assert "membership_support_weak" not in gene_of(result, "G1").flag_names  # P13 (T829): a KO with no CoreFinder `other` is not weak membership

    def test_a_core_gene_is_never_a_candidate(self):
        res = resources_with(kos=self.KOS)
        gene = gene_of(run([ev("eggnog_mapper", "kegg_ko", "K00001"), pfam("PF00668"), core("antiSMASH")], res=res))
        assert gene.role == "scaffold_biosynthesis" and not gene.flags


def kofam(feature_type: str, ko: str = "K00001", gene: str = "G1", *, ratio: float | None = 1.2) -> AnnotationEvidence:
    """A KofamScan row as the annotator writes it: ``kegg_ko`` (E3) for a hit that reaches its KO's threshold, else
    ``kegg_ko_candidate`` (E4)."""
    return ev(
        "kofamscan",
        feature_type,
        ko,
        gene,
        level_hint="E3" if feature_type == "kegg_ko" else "E4",
        score=300.0,
        score_kind="bitscore",
        qualifiers={"assigned": feature_type == "kegg_ko", "threshold": 250.0 if ratio else None, "score_ratio": ratio},
    )


class TestKofamscanRows:
    """T492 (decision 58): KofamScan's hits that reach their KO's own threshold are ordinary KO evidence (E3, like eggNOG's),
    and every other hit is a ``kegg_ko_candidate`` that informs no level and no policy (``never_informs_level``)."""

    KOS = ko_document(["K00001"])

    def test_a_hit_below_its_threshold_informs_no_level_and_sets_no_role(self):
        gene = gene_of(run([kofam("kegg_ko_candidate", ratio=0.7)]))
        assert (gene.level, gene.role) == ("E5", "unknown") and gene.evidence_ids == []

    def test_an_assigned_ko_is_e3_evidence_like_eggnogs_and_gives_no_role_alone(self):
        for annotator_row in (kofam("kegg_ko", "K99901"), ev("eggnog_mapper", "kegg_ko", "K99901")):  # a KO P4 does not list
            gene = gene_of(run([annotator_row]))
            assert (gene.level, gene.role) == ("E3", "unknown_conserved"), annotator_row.annotator
            assert len(gene.evidence_ids) == 1

    def test_a_candidate_next_to_an_assigned_ko_changes_nothing(self):
        alone = gene_of(run([kofam("kegg_ko", "K99901")]))
        both = gene_of(run([kofam("kegg_ko", "K99901"), kofam("kegg_ko_candidate", "K99902", ratio=0.9)]))
        assert (both.level, both.role, both.evidence_ids) == (alone.level, alone.role, alone.evidence_ids)

    def test_p4_reads_the_ko_kofamscan_assigns_and_not_a_candidate(self):
        res = resources_with(kos=self.KOS)
        assigned = run([kofam("kegg_ko", "K00001", "G1"), pfam("PF00668", "G2"), core("antiSMASH", "G2")], ["G1", "G2"], res=res)
        assert gene_of(assigned, "G1").role == "housekeeping_likely" and "housekeeping_candidate" in gene_of(assigned, "G1").flag_names
        candidate = run([kofam("kegg_ko_candidate", "K00001", "G1"), pfam("PF00668", "G2"), core("antiSMASH", "G2")], ["G1", "G2"], res=res)
        assert gene_of(candidate, "G1").role == "unknown" and not gene_of(candidate, "G1").flags

    def test_the_candidate_is_in_never_informs_level_and_without_it_a_candidate_would_inform_e4(self, monkeypatch):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        assert "    - kegg_ko_candidate\n" in text and "kegg_ko_candidate" in rc.load_resources().policies["never_informs_level"]["feature_types"]
        row = Row.of(kofam("kegg_ko_candidate"))
        assert rc.informs_level(row, "E4", rc.load_resources()) is False
        without = resources_with(policies=text.replace("    - kegg_ko_candidate\n", "", 1))
        assert rc.informs_level(row, "E4", without) is True  # the mutant: the candidate would make the gene unknown_conserved

    def test_a_ko_both_annotators_name_is_one_support_item_p14(self):
        res = rc.load_resources()
        same = [Row.of(ev("eggnog_mapper", "kegg_ko", "K99901")), Row.of(kofam("kegg_ko", "K99901"))]
        assert rc.support_items(same, res) == 1
        other = [Row.of(ev("eggnog_mapper", "kegg_ko", "K99901")), Row.of(kofam("kegg_ko", "K99902"))]
        assert rc.support_items(other, res) == 2
        assert "kegg_ko" in res.policy("P14")["same_term_feature_types"]
        gene = gene_of(run([ev("eggnog_mapper", "kegg_ko", "K99901"), kofam("kegg_ko", "K99901")]))
        assert "1 support item(s) in 2 informative row(s)" in gene.summary

    def test_the_vocabulary_and_the_policies_agree_on_the_feature_type(self):
        assert "kegg_ko_candidate" in vocabulary().feature_types
        version = yaml.safe_load((RESOURCES / rc.POLICIES_FILE).read_text())["version"]
        assert tuple(int(part) for part in version.split(".")) >= (1, 16, 0)  # T488 took 1.16.0 (T485: 1.18.0); a later card moves it on


class TestP4KeepsAClassRole:
    """Decision 44 (card T392, option B): P4 keeps a role the gene's own class gives at E3 or stronger, as reconciliation's
    class vote has it (the class map's role, at the level the class's rows reach, ``role_giving_max_level``), and only
    adds its flag, which names the KEGG ortholog and its listed maps; at a BGC edge P13 flags the gene too. A gene whose
    class gives no role at E3 (no class, a class with no role, a class reached at E4 only) becomes housekeeping_likely at
    an edge, as T346 built it.

    The measured cases are card T346's on NC_007199.1 (spec §23 item 10): each gene's InterProScan Pfam matches, its
    listed eggNOG KEGG ortholog (the package's list), CoreFinder's label and catalytic_integrity's verdict as that tree has
    them, at a BGC edge or in the middle as there (a core gene anchors the other side)."""

    #: tag -> (Pfam accessions, the listed KO, CoreFinder's label, at a BGC edge, T346's role, T392's role)
    MEASURED = {
        "AFUA_6G00510": (["PF08240", "PF00107"], "K00002", "biosynthetic-additional", True, "housekeeping_likely", "tailoring"),
        "AFUA_6G09470": (["PF14529", "PF00078", "PF00075"], "K01593", "other", True, "housekeeping_likely", "te_derived"),
        "AFUA_6G08440": (["PF01593"], "K00231", "other", True, "housekeeping_likely", "tailoring"),
        "AFUA_6G00300": (["PF00155"], "K00654", "biosynthetic-additional", True, "housekeeping_likely", "other_enzymatic"),
        "AFUA_6G00260": (["PF12588", "PF02666"], "K01613", "other", True, "housekeeping_likely", "housekeeping_likely"),
        "AFUA_6G09590": (["PF08240", "PF13602"], "K01113", "biosynthetic-additional", False, "tailoring", "tailoring"),
        "AFUA_6G00490": (["PF01989", "PF04412"], "K09123", "other", False, "unknown_conserved", "unknown_conserved"),
    }
    #: the listed maps of each measured ortholog, as T346's check printed them from the package's KO list
    MAPS = {
        "K00002": "map00010, map00561, map00620",
        "K01593": "map00350, map00360, map00380",
        "K00231": "map00860",
        "K00654": "map00600",
        "K01613": "map00564",
        "K01113": "map00790",
        "K09123": "map00330",
    }

    def measured(self, tag: str, *, supported: bool = True, **kw):
        """Reconcile one measured gene with an anchoring core gene beside it (one side at an edge, both in the middle). Its
        KEGG ortholog is the one KofamScan assigns too (card T493: the rows a role may move for); ``supported=False`` leaves
        eggNOG-mapper's row alone."""
        pfams, ko, label, edge, _, _ = self.MEASURED[tag]
        rows = [pfam(accession, tag, start=10 + 400 * i, end=300 + 400 * i) for i, accession in enumerate(pfams)]
        rows += [*(assigned_ko(ko, tag) if supported else [egg_ko(ko, tag)]), corefinder(label, tag), pfam("PF00668", "CORE1"), core("antiSMASH", "CORE1")]
        if tag == "AFUA_6G00300":  # E1 from Swiss-Prot's serine palmitoyltransferase LCB2, its PLP domain competent
            rows += [integrity("PF00155", "competent", tag), ref(tag, accession="P40970", identity=0.53, coverage=0.9, ec=["2.3.1.50"])]
        genes = [tag, "CORE1"] if edge else ["CORE1", tag, "CORE2"]
        if not edge:
            rows += [pfam("PF00668", "CORE2"), core("antiSMASH", "CORE2")]
        return gene_of(run(rows, genes, **kw), tag)

    def expected_flags(self, tag: str) -> set[str]:
        _, _, label, edge, _, _ = self.MEASURED[tag]
        # P13 (T829): an edge gene with its listed KO is weak only when CoreFinder also calls it `other`
        return {"housekeeping_candidate", "membership_support_weak"} if edge and label == "other" else {"housekeeping_candidate"}

    def test_the_measured_cases_keep_the_role_their_class_gives_and_carry_the_flag(self):
        for tag, (_, ko, _, edge, _, role) in self.MEASURED.items():
            gene = self.measured(tag)
            assert (gene.role, gene.flag_names) == (role, self.expected_flags(tag)), tag
            (flag,) = [f for f in gene.flags if f.flag == "housekeeping_candidate"]
            assert flag.reason == f"a primary-metabolism KEGG ortholog (P4): {ko} ({self.MAPS[ko]})", tag
            kept = edge and role != "housekeeping_likely"
            assert ("P4 keeps the role:" in gene.summary) == kept and "card T" not in gene.summary, tag
            assert ("Role from P4:" in gene.summary) == (role == "housekeeping_likely"), tag
        tailoring = self.measured("AFUA_6G00510")
        assert tailoring.level == "E3" and tailoring.protein_class == "medium_chain_dehydrogenase"
        assert (
            "Role from the class medium-chain dehydrogenase/reductase. P4 keeps the role: the class medium-chain "
            "dehydrogenase/reductase gives tailoring at E3, at a BGC edge with the primary-metabolism KEGG "
            "ortholog K00002 (map00010, map00561, map00620)."
        ) in tailoring.summary
        assert "membership_support_weak" not in tailoring.flag_names  # CoreFinder calls it biosynthetic-additional (T829)
        (p13,) = [f for f in self.measured("AFUA_6G08440").flags if f.flag == "membership_support_weak"]  # CoreFinder `other` and the KO
        assert p13.reason.startswith("an edge gene with a primary-metabolism KEGG ortholog (P4) that CoreFinder also calls other")
        spt = self.measured("AFUA_6G00300")  # E1 from its reference; the role is its PLP class's
        assert (spt.level, spt.protein_class, spt.reaction_class) == ("E1", "plp_dependent_enzyme", "EC 2.3.-.-")  # T438: identity under 0.60, two EC fields
        assert "the class pyridoxal 5'-phosphate-dependent enzyme gives other_enzymatic at E3" in spt.summary
        none = self.measured("AFUA_6G00260")
        assert none.protein_class is None and "Role from P4: a primary-metabolism KEGG ortholog at a BGC edge, K01613 (map00564)." in none.summary

    def test_t346_s_rule_is_the_policy_switched_off(self):
        """``class_role_kept: false`` gives back T346's measured roles: every edge gene P4 flags is housekeeping_likely."""
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        assert text.count("    class_role_kept: true") == 1
        res = resources_with(policies=text.replace("    class_role_kept: true", "    class_role_kept: false"))
        for tag, (_, _, _, _, t346, _) in self.MEASURED.items():
            gene = self.measured(tag, res=res)
            assert (gene.role, gene.flag_names) == (t346, self.expected_flags(tag)), tag
            assert "(card T392)" not in gene.summary, tag
        with pytest.raises(rc.ReconciliationResourceError, match="class_role_kept"):
            resources_with(policies=text.replace("    class_role_kept: true", "    class_role_kept: yes please"))

    def test_a_class_reached_at_e4_gives_no_role_so_p4_gives_one(self, monkeypatch):
        """A MEROPS family under T340's floor counts E4: with the capped row allowed to name a class (T477's switch on, T340 as
        built) its peptidase class names the protein and gives no role (the gene is E3 by its ortholog alone, malate synthase's
        K01638), so its role comes from nothing stronger than the ortholog and P4 gives housekeeping_likely."""
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_class_from_capped_rows", True)
        partial = merops_row("S09", identity=0.371, q_coverage=0.073, t_coverage=0.229)
        rows = [partial, *assigned_ko("K01638", "G1"), pfam("PF00668", "G2"), core("antiSMASH", "G2")]
        gene = gene_of(run(rows, ["G1", "G2"]))
        assert (gene.level, gene.protein_class, gene.role) == ("E3", "peptidase", "housekeeping_likely")
        # by default (T477) the capped row names no class, and P4 gives the same role
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_class_from_capped_rows", False)
        gene = gene_of(run(rows, ["G1", "G2"]))
        assert (gene.level, gene.protein_class, gene.role) == ("E3", None, "housekeeping_likely")
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_class_from_capped_rows", True)
        # at its unit's floor the family is E3, the class gives other_enzymatic and P4 keeps it
        whole = merops_row("S09", t_coverage=0.97)
        kept = gene_of(run([whole, *rows[1:]], ["G1", "G2"]))
        assert (kept.level, kept.role) == ("E3", "other_enzymatic") and "P4 keeps the role:" in kept.summary and "card T" not in kept.summary

    def test_a_reference_s_role_with_no_role_giving_class_is_not_a_class_role(self):
        """Decision 44 keeps a role the gene's own class gives; a characterized MIBiG gene's own category (P1) on a protein
        whose class gives no role is no class role, so P4 still gives housekeeping_likely at an edge (card T396 asks)."""
        mibig = ref(database="MIBiG", accession="BGC1:X", category=["Tailoring"])
        rows = [pfam("PF04082"), mibig, *assigned_ko("K01638"), pfam("PF00668", "G2"), core("antiSMASH", "G2")]
        assert gene_of(run(rows[:2])).role == "tailoring"
        gene = gene_of(run(rows, ["G1", "G2"]))
        assert gene.role == "housekeeping_likely" and gene.flag_names == {"housekeeping_candidate", "e1_without_integrity_check"}  # no CoreFinder `other`: no P13 flag (T829)

    def test_the_captain_keeps_its_role_and_carries_both_flags(self):
        captain = ev("context_ingest", "starship_captain", "captain:YR1")
        rows = [captain, *assigned_ko("K01638"), corefinder("other"), pfam("PF00668", "G2"), core("antiSMASH", "G2")]
        gene = gene_of(run(rows, ["G1", "G2"]))
        assert gene.role == "starship_machinery" and gene.flag_names == {"housekeeping_candidate", "membership_support_weak"}
        alone = gene_of(run([rows[0], *rows[1:-3], *rows[-2:]], ["G1", "G2"]))  # the KO without CoreFinder's `other` (T829)
        assert alone.role == "starship_machinery" and alone.flag_names == {"housekeeping_candidate"}
        assert "P4 keeps the candidate captain's role (P5) at a BGC edge with the primary-metabolism KEGG ortholog K01638" in gene.summary

    MUTANTS = {
        "P4 takes every class role away (T346 in code)": (
            'elif is_edge and call.class_vote is not None and p4["class_role_kept"]:',
            "elif False:",
        ),
        "any class protects, whatever its level or role": (
            'call.class_vote is not None and p4["class_role_kept"]:\n                vote = call.class_vote\n',
            'call.klass is not None and p4["class_role_kept"]:\n'
            '                vote = call.class_vote or Vote("class", call.role, call.level, [], f"the class {call.klass.label}")\n',
        ),
        "the roles a class keeps listed by hand (P4's biosynthetic roles)": (
            "call.class_vote is not None and",
            'call.class_vote is not None and call.role in p4["biosynthetic_roles"] and',
        ),
        "P13 with either signal (the rule before T829)": (
            "            if ((ko_rows and weak) if both else (ko_rows or weak)) and not coevolution:",
            "            if (ko_rows or weak) and not coevolution:",
        ),
        "P13 only for housekeeping_likely (T346's P13)": (
            "            if ((ko_rows and weak) if both else (ko_rows or weak)) and not coevolution:",
            '            if (role == "housekeeping_likely" and weak) and not coevolution:',
        ),
        "the flag without its ortholog and maps": (
            'f"a primary-metabolism KEGG ortholog (P4): {orthologs}"',
            '"a primary-metabolism KEGG ortholog (P4)"',
        ),
        "housekeeping_likely in the middle of a BGC too": (
            '            elif is_edge:\n                role = "housekeeping_likely"',
            '            else:\n                role = "housekeeping_likely"',
        ),
    }

    @pytest.mark.parametrize("mutant", sorted(MUTANTS))
    def test_each_mutant_is_caught(self, mutant, monkeypatch):
        """Each mutant of reconcile.py changes at least one decision the tests above pin."""
        module = mutant_reconcile(monkeypatch, *self.MUTANTS[mutant])
        caught = []
        for tag, (_, ko, _, _, _, role) in self.MEASURED.items():
            gene = self.measured(tag, module=module)
            flag = next((f for f in gene.flags if f.flag == "housekeeping_candidate"), None)
            if (gene.role, gene.flag_names) != (role, self.expected_flags(tag)) or flag is None or ko not in (flag.reason or ""):
                caught.append(tag)
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_class_from_capped_rows", True)  # the E4 class (T340 as built)
        partial = merops_row("S09", identity=0.371, q_coverage=0.073, t_coverage=0.229)
        rows = [partial, *assigned_ko("K01638", "G1"), pfam("PF00668", "G2"), core("antiSMASH", "G2")]
        if gene_of(run(rows, ["G1", "G2"], module=module)).role != "housekeeping_likely":
            caught.append("the E4 class")
        assert caught, f"the mutant {mutant!r} changed no decision"
        # the package's module is untouched by the mutant
        assert self.measured("AFUA_6G00510").role == "tailoring"


# --------------------------------------------------------------------------- KO specificity and support (T493)


def kofam_ko(ko: str, gene: str = "G1", *, ratio: float | None, score: float = 300.0) -> AnnotationEvidence:
    """A KofamScan row of ``ko`` at ``ratio`` of the KO's threshold (``None``: KOfam gives the KO no threshold): an assigned
    ``kegg_ko`` at 1.0 or more, else a ``kegg_ko_candidate``, as the annotator writes them."""
    assigned = ratio is not None and ratio >= 1.0
    return ev(
        "kofamscan",
        "kegg_ko" if assigned else "kegg_ko_candidate",
        ko,
        gene,
        level_hint="E3" if assigned else "E4",
        score=score,
        score_kind="bitscore",
        qualifiers={
            "assigned": assigned,
            "threshold": None if ratio is None else round(score / ratio, 2),
            "score_ratio": ratio,
        },
    )


#: LovB (lovastatin nonaketide synthase): R1, R2 and R4 in KEGG, and no KOfam threshold. The helvolic acid P450 K21445: R3.
LOVB, HELB1, ACE1 = "K20981", "K21445", "K15394"


class TestKoSpecificityTable:
    """T493 (decision 58, row A08): ``resources/kegg/ko_specificity.tsv``, written once by ``build_ko_specificity.py`` from KEGG's
    REST API. These tests read the committed table; ``test_ko_specificity_build.py`` tests the script's functions."""

    def table(self):
        return rc.load_resources().ko_specificity

    def test_ko_specificity_of_the_kos_the_card_cites(self):
        table = self.table()
        assert table.flags_of(LOVB) == ("R1", "R2", "R4")  # lovastatin: its map (00997), BRITE ko01008 and module M00893
        assert table.flags_of(ACE1) == ("R2",) and table.flags_of("K15390") == ("R2",) and table.flags_of("K15391") == ("R2",)
        for helb in (HELB1, "K22726", "K22727", "K22728"):  # no map, no module: only the definition names the compound
            assert table.flags_of(helb) == ("R3",), helb
            assert "helvolic acid biosynthesis" in table.definitions[helb]
        # the KOs of spec §23 item 10 are primary metabolism: no flag
        for ko in ("K00002", "K01593", "K01113", "K01915", "K01638"):
            assert table.flags_of(ko) == (), ko

    def test_ko_specificity_header_records_every_query_the_release_and_the_terms_of_the_kegg_content(self):
        table = self.table()
        header = table.header
        assert header["curation_status"] == "reviewed" and "decision_card" not in header
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", header["read_on"]) and header["release"]["kegg"].startswith("KEGG Release")
        assert [query["url"] for query in header["queries"]] == [
            "https://rest.kegg.jp/info/kegg",
            "https://www.kegg.jp/kegg/docs/relnote.html",
            "https://rest.kegg.jp/list/ko",
            "https://rest.kegg.jp/get/br:br08901",
            "https://rest.kegg.jp/link/ko/pathway",
            "https://rest.kegg.jp/get/br:ko00002",
            "https://rest.kegg.jp/link/module/ko",
            "https://rest.kegg.jp/get/br:ko01008",
        ]
        assert all(re.fullmatch(r"[0-9a-f]{64}", query["sha256"]) and query["lines"] > 0 for query in header["queries"])
        text = (RESOURCES / "kegg" / "ko_specificity.tsv").read_text(encoding="utf-8")
        assert "committed on the terms' silence about copying" in text and "CURATION STATUS:\n# REVIEWED" in text
        assert "https://www.kegg.jp/kegg/legal.html" in text and "made available only for academic use by academic users" in text
        # the counts of the header are the table's
        assert header["counts"]["kos_flagged"] == len(table.flags)
        for flag in ("R1", "R2", "R3", "R4"):
            assert header["counts"][flag] == sum(1 for flags in table.flags.values() if flag in flags), flag

    def test_ko_specificity_was_built_from_the_pattern_list_in_the_package(self):
        header = self.table().header
        patterns = (RESOURCES / "kegg" / "ko_specificity_patterns.yaml").read_text(encoding="utf-8")
        assert header["r3_patterns"]["sha256"] == hashlib.sha256(patterns.encode("utf-8")).hexdigest()
        document = yaml.safe_load(patterns)
        assert document["curation_status"] == "reviewed" and header["r3_patterns"]["version"] == str(document["version"])

    @pytest.mark.parametrize(
        ("edit", "says"),
        [
            (lambda t: t.replace("ko\tdefinition\tR1\tR2\tR3\tR4", "ko\tdefinition\tR1\tR2\tR3"), "the columns must be"),
            (lambda t: t.replace("#---\n", "", 1), "has no '#---' line"),
            (lambda t: t.replace("K00083\t", "K00083x\t", 1), "no K##### in order"),
            (lambda t: t.replace("\t1\t0\t0\t1\n", "\t2\t0\t0\t1\n", 1), "the flags are 0 or 1"),
            (lambda t: t.replace("\t1\t0\t0\t1\n", "\t0\t0\t0\t0\n", 1), "is listed with no flag"),
        ],
    )
    def test_ko_specificity_a_table_that_breaks_its_rules_is_refused(self, edit, says):
        from funsuite_bgc_np.bgc_annotate import ko_evidence

        text = (RESOURCES / "kegg" / "ko_specificity.tsv").read_text(encoding="utf-8")
        assert edit(text) != text
        with pytest.raises(ko_evidence.KoEvidenceError, match=re.escape(says)):
            ko_evidence.parse_specificity(edit(text))

    def test_ko_specificity_a_ko_out_of_order_is_refused(self):
        from funsuite_bgc_np.bgc_annotate import ko_evidence

        lines = (RESOURCES / "kegg" / "ko_specificity.tsv").read_text(encoding="utf-8").splitlines()
        first = next(i for i, line in enumerate(lines) if line.startswith("K"))
        lines[first], lines[first + 1] = lines[first + 1], lines[first]
        with pytest.raises(ko_evidence.KoEvidenceError, match="in order, once"):
            ko_evidence.parse_specificity("\n".join(lines) + "\n")


def ko_assessments(rows, *, ran: bool = True, ratio: float = 0.5, res: rc.Resources | None = None):
    """``ko_evidence.assess`` of the rows of one protein, as reconciliation calls it."""
    from funsuite_bgc_np.bgc_annotate import ko_evidence

    res = res or rc.load_resources()
    return ko_evidence.assess([Row.of(row) for row in rows], res.ko_rule, res.ko_specificity, min_ratio=ratio, support_ran=ran)


class TestKoSupport:
    """T493 (decisions 58 and 59): S1, a KofamScan row of the same KO on the same protein, is the only KO support. An assigned
    row, or a candidate whose score is at least ``ko_support_min_score_ratio`` (0.5) of the KO's threshold, supports; anything
    else does not, and the reason says which."""

    def only(self, rows, **kw):
        return ko_assessments(rows, **kw)[rows[0].evidence_id]

    def test_ko_support_an_assigned_row_supports_and_names_its_score_and_threshold(self):
        egg, kofam_row = egg_ko("K00001"), kofam("kegg_ko", "K00001")
        found = self.only([egg, kofam_row])
        assert (found.support, found.supported, found.withheld) == ("kofamscan_assigned", True, False)
        assert found.reason == "KofamScan assigns K00001 (score 300, threshold 250)" and found.support_evidence_id == kofam_row.evidence_id

    def test_ko_support_a_hit_at_half_of_the_threshold_supports_and_under_half_does_not(self):
        at_half = self.only([egg_ko("K00001"), kofam_ko("K00001", ratio=0.5)])
        assert (at_half.support, at_half.supported) == ("kofamscan_score_ratio", True)
        assert "at 0.50 of its threshold" in at_half.reason and "at least 0.5" in at_half.reason
        under = self.only([egg_ko("K00001"), kofam_ko("K00001", ratio=0.4999)])
        assert (under.support, under.supported) == ("none", False)
        assert under.reason == "KofamScan's best hit for K00001 is at 0.50 of its threshold, under 0.5"  # the rounding of the words only
        # the ratio is the setting's: 0.4 supports a hit at 0.45
        assert self.only([egg_ko("K00001"), kofam_ko("K00001", ratio=0.45)], ratio=0.4).support == "kofamscan_score_ratio"

    def test_ko_support_a_ko_with_no_threshold_cannot_be_judged_and_is_unsupported(self):
        """T492's follow-up: KOfam gives 1,866 of its 28,453 KOs no threshold (LovB's K20981 among them), so KofamScan never
        assigns them and their hit has no ratio. The conservative reading: no support, and the reason says why."""
        found = self.only([egg_ko(LOVB), kofam_ko(LOVB, ratio=None)])
        assert (found.support, found.supported) == ("none", False)
        assert found.reason == "KofamScan has a hit for K20981, but KOfam gives the KO no threshold, so KofamScan cannot judge it"

    def test_ko_support_no_hit_or_a_hit_of_another_ko_is_no_support(self):
        assert self.only([egg_ko("K00001")]).reason == "KofamScan has no hit for K00001"
        assert self.only([egg_ko("K00001"), kofam("kegg_ko", "K00002")]).support == "none"

    def test_ko_support_without_kofamscan_in_the_run_nothing_is_supported_and_the_reason_says_so(self):
        found = self.only([egg_ko("K00001"), kofam("kegg_ko", "K00001")], ran=False)
        assert (found.support, found.supported) == ("none", False)
        assert found.reason == "kofamscan did not run in this step run, so no KO is supported"

    def test_ko_support_a_kofamscan_row_stands_for_itself_and_carries_its_flags(self):
        row = kofam("kegg_ko", LOVB)
        found = ko_assessments([row])[row.evidence_id]
        assert (found.support, found.supported, found.withheld, found.flags) == (None, True, False, ("R1", "R2", "R4"))

    def test_ko_support_the_best_row_is_the_one_named(self):
        two = [egg_ko("K00001"), kofam_ko("K00001", ratio=0.6, score=100.0)]
        assert self.only(two).support_evidence_id == two[1].evidence_id

    def test_ko_support_only_an_unsupported_flagged_ko_is_withheld(self):
        assert self.only([egg_ko(LOVB)]).withheld is True  # flagged, no hit
        assert self.only([egg_ko("K00001")]).withheld is False  # not flagged: orthology-only genes keep their level (D2 not done)
        assert self.only([egg_ko(HELB1), kofam_ko(HELB1, ratio=0.7)]).withheld is False  # flagged, supported


class TestKoWithheldFromTheLevel:
    """T493: an eggNOG-mapper KO that the specificity table flags and no KofamScan row supports informs no level, and stays
    evidence with the reason (the summary says so)."""

    def test_ko_specificity_a_lovb_ko_on_a_gene_with_no_other_evidence_leaves_it_unknown(self):
        egg = egg_ko(LOVB)
        gene = gene_of(run([egg]))
        assert (gene.level, gene.role, gene.protein_class) == ("E5", "unknown", None)
        assert egg.evidence_id in gene.evidence_ids  # it stays evidence
        # without the flag the same row informs E3 (D2 is not done: orthology-only genes keep their level)
        assert gene_of(run([egg_ko("K00001")])).level == "E3"

    def test_ko_specificity_the_note_names_the_ko_the_flags_the_reason_and_what_it_loses(self):
        gene = gene_of(run([pfam("PF00067"), egg_ko(HELB1), kofam_ko(HELB1, ratio=0.3)]))
        assert (
            "KEGG ortholog K21445 (eggnog_mapper) is specific to one pathway or compound (R3); KofamScan's best hit for K21445 is at "
            "0.30 of its threshold, under 0.5; it informs no level and is not read by the orthology vote or the naming."
        ) in gene.summary

    def test_ko_support_a_supported_flagged_ko_informs_the_level_as_before(self):
        for kofam_row in (kofam("kegg_ko", HELB1), kofam_ko(HELB1, ratio=0.6)):
            gene = gene_of(run([egg_ko(HELB1), kofam_row]))
            assert (gene.level, gene.role) == ("E3", "unknown_conserved"), kofam_row.feature_type
            assert "informs no level" not in gene.summary

    def test_ko_support_a_withheld_ko_does_not_change_the_gene_that_has_other_evidence(self):
        """The Af293 case: a PKS with its domains keeps its class, role and level; only the KO row is set aside."""
        with_ko = gene_of(run([pfam("PF00109"), pfam("PF02801"), pfam("PF00550"), egg_ko(LOVB)]))
        without = gene_of(run([pfam("PF00109"), pfam("PF02801"), pfam("PF00550")]))
        assert (with_ko.level, with_ko.role, with_ko.protein_class) == (without.level, without.role, without.protein_class)
        assert with_ko.summary != without.summary and "is not read by the orthology vote or the naming" in with_ko.summary and "card T" not in with_ko.summary

    def test_ko_support_a_withheld_row_is_not_a_support_item(self):
        gene = gene_of(run([egg_ko(LOVB), pfam("PF00109")]))
        assert "1 support item(s) in 1 informative row(s)" in gene.summary

    def test_ko_support_without_kofamscan_in_the_run_a_flagged_ko_is_withheld_and_says_so(self):
        runs = [r for r in ALL_DONE if r.annotator != "kofamscan"]
        gene = gene_of(run([egg_ko(HELB1)], tool_runs=runs))
        assert gene.level == "E5" and "kofamscan did not run in this step run" in gene.summary

    def test_ko_support_the_switch_gives_back_the_level_of_every_ko(self):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        assert text.count("  withhold_unsupported_flagged: true") == 1
        res = resources_with(policies=text.replace("  withhold_unsupported_flagged: true", "  withhold_unsupported_flagged: false"))
        gene = gene_of(run([egg_ko(LOVB)], res=res))
        assert (gene.level, gene.role) == ("E3", "unknown_conserved")
        with pytest.raises(rc.ReconciliationResourceError, match="withhold_unsupported_flagged"):
            resources_with(policies=text.replace("  withhold_unsupported_flagged: true", "  withhold_unsupported_flagged: maybe"))

    def test_ko_support_the_run_summary_counts_the_flagged_the_supported_and_the_withheld(self):
        rows = [
            egg_ko(LOVB, "G1"),  # flagged, no hit: withheld
            egg_ko(HELB1, "G2"),
            kofam("kegg_ko", HELB1, "G2"),  # flagged, assigned
            egg_ko("K00001", "G3"),  # not flagged, no hit
        ]
        result = run(rows, ["G1", "G2", "G3"])
        summary = result.summary["ko_evidence"]
        assert summary["ko_rows_checked"] == 3 and summary["ko_rows_flagged"] == 3 and summary["ko_rows_withheld"] == 1
        assert summary["ko_rows_by_support"] == {"kofamscan_assigned": 1, "kofamscan_score_ratio": 0, "none": 2}
        assert summary["withheld_kos"] == {LOVB: 1} and summary["genes_with_withheld_ko"] == 1
        assert summary["specificity_table"]["curation_status"] == "reviewed" and summary["support"]["min_score_ratio"] == 0.5
        assert "KO evidence: 1 unsupported pathway-specific eggNOG KO row(s) withheld from the level" in rc.reconciliation_line(report_of(result))
        assert "KO evidence" not in rc.reconciliation_line(report_of(run([egg_ko("K00001")])))  # nothing to say: nothing said

    def test_ko_support_the_run_summary_gives_the_seed_identity_of_the_rows_p4_and_t493_acted_on(self):
        """T520: the seed identity of the eggNOG-mapper KO rows on the genes P4 flagged or moved and of the rows T493
        withheld, beside the counts; an empty group has None statistics, never 0, and nothing else moves."""
        rows = [egg_ko(LOVB, "G1", identity=0.66), egg_ko("K00001", "G3", identity=1.0)]
        seed = run(rows, ["G1", "G3"]).summary["ko_evidence"]["seed_identity"]
        assert seed["method"] == "funsuite-heuristic:seed-identity-distribution"
        assert seed["rows_withheld"]["n"] == 1 and seed["rows_withheld"]["median"] == 0.66
        assert seed["edges"] == list(TOOL_DEFAULTS["bgc_annotate"]["eggnog_seed_identity_edges"])
        empty = run([egg_ko("K00001", "G3", identity=1.0)], ["G3"]).summary["ko_evidence"]["seed_identity"]["rows_withheld"]
        assert empty["n"] == 0 and empty["median"] is None
        with_identity, without = run(rows, ["G1", "G3"]), run([egg_ko(LOVB, "G1"), egg_ko("K00001", "G3")], ["G1", "G3"])
        assert [(g.role, g.level, [f.flag for f in g.flags]) for g in with_identity.genes] == [
            (g.role, g.level, [f.flag for f in g.flags]) for g in without.genes
        ]

    def test_ko_specificity_the_table_is_part_of_the_reconciliation_version_and_of_its_tool_run(self):
        res = rc.load_resources()
        text = (RESOURCES / "kegg" / "ko_specificity.tsv").read_text(encoding="utf-8")
        edited = text.replace("K00083\tCAD", "K00083\tCADX", 1)
        assert edited != text
        other = resources_with(ko_specificity=edited)
        assert other.ko_specificity.sha256 != res.ko_specificity.sha256
        assert rc.reconciliation_version(other, rc.thresholds()).split("-")[0] != rc.reconciliation_version(res, rc.thresholds()).split("-")[0]
        databases = rc.resource_databases(res)
        # T539: which TCDB calls count as transport; T481: the GPI proxy's measurement is the last database (the package ships one)
        assert [database.name for database in databases] == [
            rc.POLICIES_FILE, rc.CLASS_MAP_FILE, rc.KO_FILE, "kegg/ko_specificity.tsv", rc.NAMING_FILE, "refhits/reference_name_to_class.tsv",
            "naming/name_rules.yaml", "naming/core_architecture_names.yaml", "naming/family_name_templates.yaml",
            "naming/mibig_compound_stems.yaml", "naming/starship_component_names.yaml", "naming/superfamily_names.tsv", "naming/cdd_panther_names.tsv",
            rc.TC_CALLS_NAME, "structure_search/te_like_units.tsv", rc.GPI_CALIBRATION_NAME,  # T785: the list of P2's review flag structure_te_like
        ]
        assert databases[3].sha256 == res.ko_specificity.sha256 and databases[3].version == "1"

    def test_ko_support_the_ratio_is_a_setting_the_version_follows(self, monkeypatch):
        res = rc.load_resources()
        before = rc.reconciliation_version(res, rc.thresholds())
        assert "ko_support_min_score_ratio" in rc.THRESHOLD_KEYS and "ko_support_min_score_ratio" in rc.SWITCHES
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "ko_support_min_score_ratio", 0.9)
        assert rc.reconciliation_version(res, rc.thresholds()) != before
        # and reconciliation reads it: a hit at 0.6 is no longer support
        gene = gene_of(run([egg_ko(HELB1), kofam_ko(HELB1, ratio=0.6)]))
        assert gene.level == "E5" and "under 0.9" in gene.summary


class TestP4CorroboratedKo:
    """T493 (decision 58, row A09): P4 moves an edge gene's role to housekeeping_likely only for a supported KO. Otherwise the
    gene keeps its role and gets the flag, with the reason "uncorroborated eggNOG KO". The measured cases are spec §23 item 10."""

    MEASURED = TestP4KeepsAClassRole.MEASURED
    measured = TestP4KeepsAClassRole.measured

    def test_p4_the_false_positives_of_spec_23_item_10_keep_their_role_without_a_kofamscan_row(self):
        """K00002 on AFUA_6G00510 (a zinc alcohol dehydrogenase), K01593 on AFUA_6G09470 (a transposase-domain protein) and K01113
        on AFUA_6G09590: their role stays, under T346's rule (every class role taken away) too, and the flag says why."""
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        t346 = resources_with(policies=text.replace("    class_role_kept: true", "    class_role_kept: false"))
        for tag, role in (("AFUA_6G00510", "tailoring"), ("AFUA_6G09470", "te_derived"), ("AFUA_6G09590", "tailoring")):
            _, ko, _, edge, *_ = TestP4KeepsAClassRole.MEASURED[tag]
            for res in (None, t346):
                gene = self.measured(tag, supported=False, res=res)
                assert gene.role == role, (tag, res is t346)
                (flag,) = [f for f in gene.flags if f.flag == "housekeeping_candidate"]
                assert f"uncorroborated eggNOG KO: {ko} (KofamScan has no hit for {ko})" in flag.reason
        # T346's rule with the KO supported is what T346 measured: the support is what keeps the role
        assert self.measured("AFUA_6G00510", res=t346).role == "housekeeping_likely"
        assert "an uncorroborated eggNOG KO, which no KofamScan row supports" in self.measured("AFUA_6G00510", supported=False, res=t346).summary

    def test_p4_a_gene_with_no_class_role_keeps_what_its_evidence_gives_not_housekeeping_likely(self):
        gene = self.measured("AFUA_6G00260", supported=False)  # K01613: no class, so T392 gave it housekeeping_likely
        assert (gene.role, gene.level) == ("unknown_conserved", "E3")
        assert gene.flag_names == {"housekeeping_candidate", "membership_support_weak"}  # P13 still flags the edge gene
        assert "P4 keeps the role at a BGC edge with the primary-metabolism KEGG ortholog K01613 (map00564)" in gene.summary
        assert self.measured("AFUA_6G00260").role == "housekeeping_likely"

    def test_p4_the_supported_glutamine_synthetase_stays_housekeeping_likely(self):
        """AFUA_6G03530 (K01915, which KofamScan assigns: score 300.8, threshold 32.6) at a BGC edge, with no class role."""
        domains = [pfam("PF00120"), pfam("PF03951", start=210, end=400)]
        anchor = [pfam("PF00668", "G2"), core("antiSMASH", "G2")]
        assigned = kofam_ko("K01915", "G1", ratio=300.8 / 32.6, score=300.8)
        gene = gene_of(run([*domains, egg_ko("K01915"), assigned, *anchor], ["G1", "G2"]))
        assert (gene.role, gene.level) == ("housekeeping_likely", "E3")
        assert "Role from P4: a primary-metabolism KEGG ortholog at a BGC edge, K01915 (map00220, map00250, map00630, map00910)." in gene.summary
        (flag,) = [f for f in gene.flags if f.flag == "housekeeping_candidate"]
        assert "uncorroborated" not in flag.reason
        # the same gene with eggNOG's KO alone keeps its (absent) role
        alone = gene_of(run([*domains, egg_ko("K01915"), *anchor], ["G1", "G2"]))
        assert alone.role == "unknown_conserved"
        assert "uncorroborated eggNOG KO: K01915 (KofamScan has no hit for K01915)" in alone.flags[0].reason

    def test_p4_kofamscans_ko_is_its_own_corroboration(self):
        gene = gene_of(run([kofam("kegg_ko", "K01638"), pfam("PF00668", "G2"), core("antiSMASH", "G2")], ["G1", "G2"]))
        assert gene.role == "housekeeping_likely"

    def test_p4_a_hit_at_half_of_the_threshold_corroborates_and_one_under_does_not(self):
        def edge(ratio):
            rows = [egg_ko("K01638"), kofam_ko("K01638", ratio=ratio), pfam("PF00668", "G2"), core("antiSMASH", "G2")]
            return gene_of(run(rows, ["G1", "G2"]))

        assert edge(0.75).role == "housekeeping_likely"  # S1 support: one notion of support for the level and for P4
        assert edge(0.5).role == "housekeeping_likely"
        under = edge(0.49)
        assert under.role == "unknown_conserved"
        assert "KofamScan's best hit for K01638 is at 0.49 of its threshold, under 0.5" in under.flags[0].reason

    def test_p4_without_kofamscan_in_the_run_no_role_moves(self):
        runs = [r for r in ALL_DONE if r.annotator != "kofamscan"]
        rows = [egg_ko("K01638"), pfam("PF00668", "G2"), core("antiSMASH", "G2")]
        gene = gene_of(run(rows, ["G1", "G2"], tool_runs=runs))
        assert gene.role == "unknown_conserved" and "kofamscan did not run in this step run" in gene.flags[0].reason

    def test_p4_a_mixed_gene_moves_for_its_supported_ko_and_names_the_other_as_uncorroborated(self):
        rows = [*assigned_ko("K01638"), egg_ko("K00001"), pfam("PF00668", "G2"), core("antiSMASH", "G2")]
        res = resources_with(kos=ko_document(["K01638", "K00001"]))
        gene = gene_of(run(rows, ["G1", "G2"], res=res))
        assert gene.role == "housekeeping_likely"
        assert "Role from P4: a primary-metabolism KEGG ortholog at a BGC edge, K01638." in gene.summary
        reason = gene.flags[0].reason
        assert "uncorroborated eggNOG KO: K00001 (KofamScan has no hit for K00001)" in reason and "K01638 (" not in reason.split("uncorroborated")[1]

    def test_p4_require_ko_support_false_is_t392s_rule(self):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        assert text.count("    require_ko_support: true") == 1
        res = resources_with(policies=text.replace("    require_ko_support: true", "    require_ko_support: false"))
        rows = [egg_ko("K01638"), pfam("PF00668", "G2"), core("antiSMASH", "G2")]
        gene = gene_of(run(rows, ["G1", "G2"], res=res))
        assert gene.role == "housekeeping_likely" and "uncorroborated" not in gene.flags[0].reason
        with pytest.raises(rc.ReconciliationResourceError, match="require_ko_support"):
            resources_with(policies=text.replace("    require_ko_support: true", "    require_ko_support: perhaps"))

    def test_p4_a_middle_gene_is_flagged_with_the_reason_and_keeps_its_role(self):
        res = resources_with(kos=ko_document(["K00001"]))
        rows = [pfam("PF00668", "G0"), core("antiSMASH", "G0"), egg_ko("K00001", "G1"), pfam("PF00668", "G2"), core("antiSMASH", "G2")]
        middle = gene_of(run(rows, ["G0", "G1", "G2"], res=res), "G1")
        assert middle.role == "unknown_conserved" and middle.flag_names == {"housekeeping_candidate"}
        assert "uncorroborated eggNOG KO: K00001" in middle.flags[0].reason

    MUTANTS = {
        "P4 ignores the support (T392's rule)": (
            'if p4["require_ko_support"] and not _ko_supported(call, row)]',
            "if False]",
        ),
        "a withheld KO still informs the level": (
            "informing = [row for row in informing if row.evidence_id not in ko_withheld]",
            "informing = informing",
        ),
        "an unsupported KO moves the role at an edge": (
            "            elif is_edge and not corroborated:",
            "            elif False:",
        ),
        "the flag without its reason": (
            'reason += "; uncorroborated eggNOG KO: " + ',
            'reason += "" + ',
        ),
        "an unassessed row (an ignored annotator's) corroborates": (
            "return assessed is not None and assessed.supported",
            "return assessed is None or assessed.supported",
        ),
    }

    @pytest.mark.parametrize("mutant", sorted(MUTANTS))
    def test_p4_each_mutant_is_caught(self, mutant, monkeypatch):
        """Each mutant of reconcile.py changes a decision the tests above pin."""
        module = mutant_reconcile(monkeypatch, *self.MUTANTS[mutant])
        caught = []
        edge_rows = [egg_ko("K01638"), pfam("PF00668", "G2"), core("antiSMASH", "G2")]
        edge_gene = gene_of(run(edge_rows, ["G1", "G2"], module=module))
        if edge_gene.role != "unknown_conserved":
            caught.append("an unsupported KO moves a role")
        if "uncorroborated" not in (edge_gene.flags[0].reason or ""):
            caught.append("the flag's reason")
        if gene_of(run([egg_ko(LOVB)], module=module)).level != "E5":
            caught.append("a withheld KO informs")
        if module._ko_supported(SimpleNamespace(ko_assessments={}), Row.of(egg_ko("K01638"))) is not False:
            caught.append("an unassessed row corroborates")
        assert caught, f"the mutant {mutant!r} changed no decision"
        assert gene_of(run(edge_rows, ["G1", "G2"])).role == "unknown_conserved"  # the package's module is untouched


class TestP5Captain:
    def test_the_captain_takes_precedence_over_any_class_and_says_so(self):
        captain = ev("context_ingest", "starship_captain", "captain:YR1")
        gene = gene_of(run([captain, pfam("PF00067")]))
        assert gene.role == "starship_machinery" and gene.protein_class == "starship_captain"
        (conflict,) = gene.conflicts
        assert conflict.policy == "P5" and "tailoring" in conflict.note

    def test_one_source_is_e3_both_sources_are_e2_and_a_primary_ko_is_a_recorded_contradiction(self):
        """T621 (decision 70, D-O5)."""
        pfam_row = ev("context_ingest", "starship_captain", "captain:pfam:DUF3435", qualifiers={"captain_source": "pfam"})
        star_row = ev("context_ingest", "starship_captain", "captain:YR1", qualifiers={"captain_source": "starfish"})
        one = gene_of(run([pfam_row]))
        assert one.role == "starship_machinery" and one.level == "E3"
        both = gene_of(run([pfam_row, star_row]))
        assert both.role == "starship_machinery" and both.level == "E2"
        with_ko = gene_of(run([pfam_row, *assigned_ko("K01673")]))
        assert with_ko.role == "starship_machinery"
        notes = [c.note for c in with_ko.conflicts if c.policy == "P5"]
        assert any("points the other way" in n for n in notes)

    def test_captain_proximity_is_context_never_a_role(self):
        proximity = CaptainProximity(gene_id="CAP1", contig="NC_TEST.1", distance_bp=10, bgc_side="5prime", method="funsuite-heuristic:captain-proximity")
        context = ev("context_ingest", "captain_proximity", "captain:CAP1", bgc_id=BGC, level_hint="E5", heuristic=True)
        result = run([pfam("PF00067")], bgc_rows={"context_ingest": [context]}, captain=proximity)
        assert gene_of(result).role == "tailoring"
        (bgc,) = result.bgcs
        assert bgc.nearest_captain == proximity and list(bgc.context_rows) == [context.evidence_id]


class TestP6Resistance:
    def test_resistance_only_from_a_confirmed_e1_reference(self):
        resistance = ref(database="MIBiG", accession="BGC1:R", category=["Resistance/immunity"])
        not_confirmed = gene_of(run([pfam("PF00891"), integrity("PF00891", "degraded"), resistance]))  # a destroyed catalytic site: not E1
        assert not_confirmed.role == "tailoring" and "(P6)" in not_confirmed.summary
        unchecked = gene_of(run([pfam("PF00891"), resistance]))  # an enzyme with no integrity rule: E1 since T438, flagged
        assert unchecked.role == "resistance_immunity" and unchecked.level == "E1" and unchecked.flag_names == {"e1_without_integrity_check"}
        confirmed = gene_of(run([pfam("PF07690"), resistance]))  # a transporter: integrity not_applicable, so E1
        assert confirmed.role == "resistance_immunity" and confirmed.level == "E1"


class TestP1CuratedReferenceRoles:
    """A reviewed Swiss-Prot entry states its function in words and records no category, so two documented functions had no route to a role:
    self-protection (the gene that modifies or degrades its cluster's own product leaves no target copy for P6's panel) and heterokaryon
    incompatibility (three of the six characterised proteins carry no protein signature at all). ``P1.reference_roles`` reads them from a
    curated table of accessions, each with the sentence the entry states and the entry version it was read at."""

    def test_a_curated_self_protection_reference_gives_resistance_immunity_and_the_summary_names_the_route(self):
        gene = gene_of(run([swissprot_ref("E9RAH5")]))  # gliT: the gliotoxin oxidoreductase that protects its producer
        assert gene.role == "resistance_immunity" and gene.level == "E1"
        assert "Swiss-Prot Fungi gliT of Aspergillus fumigatus, uniprot:self-protection (P1 curated_roles)" in gene.summary

    def test_a_curated_heterokaryon_incompatibility_reference_gives_nonself_recognition(self):
        for accession, gene_name in (("P0DW09", "het-Q2"), ("B2AXJ5", "het-Q1"), ("Q7SBA0", "rcd-1-1"), ("B2ACC7", "het-S")):
            gene = gene_of(run([swissprot_ref(accession)]))
            assert (gene.role, gene.level) == ("nonself_recognition", "E1"), accession
            assert f"Swiss-Prot Fungi {gene_name} of " in gene.summary, accession
        # without the table such a gene takes the fallback for a non-enzyme of known function (P20 step 4d)
        assert gene_of(run([swissprot_ref("P00001")])).role == "other_cellular"

    def test_the_accession_is_compared_without_its_version_and_an_entry_that_moved_says_so(self):
        assert gene_of(run([swissprot_ref("E9RAH5.2")])).role == "resistance_immunity"
        moved = gene_of(run([swissprot_ref("E9RAH5", entry_version="99")]))
        assert moved.role == "resistance_immunity" and "read at entry version 72, the reference records 99" in moved.summary
        read = gene_of(run([swissprot_ref("E9RAH5", entry_version="72")]))
        assert read.role == "resistance_immunity" and "entry version" not in read.summary

    def test_the_role_needs_a_confirmed_e1_reference_with_experimental_evidence(self):
        # an E1 candidate the integrity check does not confirm (a destroyed catalytic site) gives no role, and the gene's summary says why
        not_confirmed = gene_of(run([pfam("PF00891"), integrity("PF00891", "degraded"), swissprot_ref("P0DW09")]))
        assert not_confirmed.role == "tailoring" and "is a curated reference of nonself_recognition, which only a confirmed E1 reference gives (P1 curated_roles)" in not_confirmed.summary
        resistance = gene_of(run([pfam("PF00891"), integrity("PF00891", "degraded"), swissprot_ref("E9RAH5")]))
        assert resistance.role == "tailoring" and "which only a confirmed E1 reference gives (P6)" in resistance.summary
        # no experimental evidence of the function, and a hit below the E1 candidate bar, give no role either (as for a MIBiG category)
        assert gene_of(run([swissprot_ref("E9RAH5", experimental=False)])).role == "other_cellular"
        assert gene_of(run([swissprot_ref("E9RAH5", e1=False, identity=0.5)])).role == "unknown_conserved"

    def test_a_class_that_disagrees_with_the_curated_role_is_a_recorded_conflict(self):
        gene = gene_of(run([pfam("PF00067"), swissprot_ref("E9RAH5")]))  # a P450 class (tailoring) against the curated reference
        assert gene.role == "resistance_immunity" and [c.policy for c in gene.conflicts] == ["P1"]
        assert gene.protein_class == "cytochrome_p450"

    def test_the_table_is_checked_when_the_policies_load(self):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        bases = '        bases:\n          "uniprot:self-protection": resistance_immunity\n          "uniprot:heterokaryon-incompatibility": nonself_recognition\n'
        assert bases in text and "        from_accession: accession\n" in text
        for broken, message in (
            (text.replace(bases, ""), "curated_roles and bases come together"),
            (text.replace(bases, bases.replace("resistance_immunity", "self resistance")), "is no role of the vocabulary"),
            (text.replace("        from_accession: accession\n", ""), "needs from_accession"),
            (text.replace("        from_accession: accession\n", "        from_accession: accession\n        from_qualifier: mibig_category\n"), "reads accessions, not a category"),
            (text.replace("accession: Q4X158, entry_version: 75", "accession: E9RAH5, entry_version: 75"), "curated_roles lists E9RAH5 twice"),
            (text.replace("accession: E9RAH5, entry_version: 72", 'accession: E9RAH5, entry_version: "72"'), "accession, entry_version, gene, organism, basis, sentence"),
            (text.replace('basis: "uniprot:self-protection", sentence: "GliT', 'basis: "uniprot:resistance", sentence: "GliT'), "is no basis of bases"),
        ):
            with pytest.raises(ValueError, match=message):
                resources_with(policies=broken)


class TestP7Transporters:
    def test_a_tc_subfamily_on_a_protein_with_no_transmembrane_segment_is_a_conflict(self):
        gene = gene_of(run([tc("2.A.1.3", level="subfamily", family="2.A.1"), pfam("PF07690")]))
        assert [c.policy for c in gene.conflicts] == ["P7"] and gene.tm_count == 0
        gene = gene_of(run([tc("2.A.1.3", level="subfamily", family="2.A.1"), pfam("PF07690"), *tm(n=12)]))
        assert not gene.conflicts and gene.tm_count == 12 and gene.subclass == "2.A.1.3"

    def test_no_tm_source_no_check(self):
        runs = [r for r in ALL_DONE if r.tool != "DeepTMHMM2"]
        gene = gene_of(run([tc("2.A.1.3", level="subfamily")], tool_runs=runs))
        assert not gene.conflicts and gene.tm_count is None

    def test_a_tc_family_counts_as_transport_only_with_a_membrane_segment(self, monkeypatch):
        """Decision 42 (card T342, option A): P7 checks TC family rows too, so a TC family on a protein with no
        transmembrane segment is a P7 conflict and gives no transport role; the row is unchanged and stays evidence."""
        family = tc("1.A.1", tc_class="1")
        gene = gene_of(run([family]))
        assert (gene.level, gene.role, gene.protein_class, gene.subclass) == ("E3", "unknown_conserved", None, None)
        (conflict,) = gene.conflicts
        assert conflict.policy == "P7" and conflict.evidence_ids == [family.evidence_id]
        assert conflict.note == "TC family 1.A.1 (class 1) is a membrane transport system; the protein has no transmembrane segment"
        assert "TC family 1.A.1 gives no transport role: the protein has no transmembrane segment (P7)." in gene.summary
        assert family.level_hint == "E3" and family.evidence_id in gene.evidence_ids
        # the sentence sits where P7 is decided, before the references P1 does not confirm (as on the ligase AFUA_6G13920)
        ligase = gene_of(run([tc("1.A.1", tc_class="1"), pfam("PF00501"), integrity("PF00501", "degraded"), ref(ec=["6.2.1.-"], accession="Q4WLD5")]))
        assert (ligase.role, ligase.protein_class) == ("other_enzymatic", "adenylate_forming_enzyme")
        assert ligase.summary.index("TC family 1.A.1 gives no transport role") < ligase.summary.index("not E1: integrity degraded (PF00501")
        # T539: the real ligase's family, 4.C.1 (group translocators), casts no vote: the same place says so, and there is no conflict
        ligase = gene_of(run([tc("4.C.1", tc_class="4"), pfam("PF00501"), integrity("PF00501", "degraded"), ref(ec=["6.2.1.-"], accession="Q4WLD5")]))
        assert (ligase.role, ligase.protein_class) == ("other_enzymatic", "adenylate_forming_enzyme") and not ligase.conflicts
        assert ligase.summary.index("TC family 4.C.1 gives no transport class or vote") < ligase.summary.index("not E1: integrity degraded (PF00501")
        # one transmembrane segment is enough: the same family is a transport system
        gene = gene_of(run([family, *tm(n=1)]))
        assert (gene.role, gene.protein_class, gene.subclass) == ("transport", "tcdb_transport_system", "1.A.1")
        assert not gene.conflicts and "T342" not in gene.summary
        # with no TM source run, P7 cannot check: no conflict, and (card T485, below) the family counts at most E4 and is flagged
        runs = [r for r in ALL_DONE if r.tool != "DeepTMHMM2"]
        gene = gene_of(run([family], tool_runs=runs))
        assert gene.role == "unknown_conserved" and gene.level == "E4" and not gene.conflicts and gene.tm_count is None
        assert gene.flag_names == {"tm_unchecked"} and gene.protein_class == "tcdb_transport_system"
        # ... and with the switch off (T485's reconcile_p7_require_tm_source) P7 checks nothing, as T279 built it; the transport role
        # still needs a membrane segment (T522), so it is the second switch that gives the role back
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_p7_require_tm_source", False)
        gene = gene_of(run([family], tool_runs=runs))
        assert (gene.role, gene.level, gene.flag_names) == ("unknown_conserved", "E3", {"transport_role_withheld"}) and not gene.conflicts
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_transport_requires_tcdb_and_tm", False)
        gene = gene_of(run([family], tool_runs=runs))
        assert gene.role == "transport" and gene.level == "E3" and not gene.conflicts and not gene.flag_names
        # the switch off (P7 as T279 built it): the subfamily level only, and the family gives the role
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_p7_family_level", False)
        gene = gene_of(run([family]))
        assert (gene.role, gene.protein_class) == ("transport", "tcdb_transport_system") and not gene.conflicts
        assert "T342" not in gene.summary

    def test_a_mismatched_subfamily_and_family_are_named_and_a_transporter_domain_keeps_its_role(self, monkeypatch):
        """Both TC rows are conflicts; the summary names them when the gene is no transporter, and says nothing more when
        another class of the evidence (MFS_1, PF07690) makes it one: the conflict is the record then."""
        rows = [tc("2.A.1.3", level="subfamily", family="2.A.1"), tc("2.A.1")]
        gene = gene_of(run(rows))
        assert (gene.role, gene.protein_class) == ("unknown_conserved", None) and [c.policy for c in gene.conflicts] == ["P7", "P7"]
        assert "TC family 2.A.1 and TC subfamily 2.A.1.3 give no transport role: the protein has no transmembrane segment (P7)." in gene.summary
        domain = gene_of(run([*rows, pfam("PF07690")]))
        # T522: the class is the protein's, and no membrane segment withholds the role MFS_1 would give (the TCDB call is there)
        assert (domain.role, domain.protein_class, domain.subclass) == ("unknown_conserved", "mfs_transporter", "2.A.1.3")
        assert [c.policy for c in domain.conflicts] == ["P7", "P7"] and domain.flag_names == {"transport_role_withheld"}
        withheld = gene_of(run([*rows, pfam("PF07690"), *tm(n=12)]))  # ... with the segments the same protein is a transporter
        assert (withheld.role, withheld.protein_class, withheld.subclass) == ("transport", "mfs_transporter", "2.A.1.3")
        # the switch off: the subfamily alone is a conflict, and with no class dropped the TC rows give the role
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_p7_family_level", False)
        gene = gene_of(run(rows))
        assert gene.protein_class == "mfs_transporter" and [c.policy for c in gene.conflicts] == ["P7"] and "T342" not in gene.summary
        # ... no class is dropped, but the protein has no membrane segment, so (T522) the role stays withheld until that switch is off too
        assert (gene.role, gene.flag_names) == ("unknown_conserved", {"transport_role_withheld"})
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_transport_requires_tcdb_and_tm", False)
        assert gene_of(run(rows)).role == "transport"

    def test_p7_checks_every_tcdb_class_the_class_map_counts_as_transport(self):
        """Card T342: every TC class a transport class of the class map can match is one P7 checks (TCDB class 9 since
        T342), so no TCDB family counts as transport without a membrane segment; class 8, whose class gives no role, is
        not checked."""
        res = rc.load_resources()
        membrane = set(res.policy("P7")["membrane_tc_classes"])
        assert membrane == {"1", "2", "3", "4", "5", "9"}
        named: dict[str | None, set[str]] = {}
        for klass in res.classes:
            for matcher in (klass.any, *klass.all):
                for feature in matcher.features:
                    if feature.type != "transporter_tc":
                        continue
                    tc_classes = {str(v) for key, values in feature.qualifier if key == "tc_class" for v in values}
                    tc_classes |= {tc_id.split(".")[0] for tc_id in (*(feature.ids or ()), *feature.prefixes)}
                    assert tc_classes, f"{klass.id}: a transporter_tc identifier names its TC class"
                    named.setdefault(klass.role, set()).update(tc_classes)
        assert named == {"transport": membrane, None: {"8"}}
        fkbp = gene_of(run([tc("8.A.11", tc_class="8"), tc("8.A.11.1", level="subfamily", tc_class="8", family="8.A.11")]))
        assert (fkbp.role, fkbp.protein_class, fkbp.subclass) == ("unknown_conserved", "tcdb_accessory_factor", "8.A.11.1")
        assert not fkbp.conflicts and "T342" not in fkbp.summary

    #: Af293 chromosome 6 (NC_007199.1): the six BGC proteins whose TCDB family (as pinned on 2026-10-21) DeepTMHMM2 calls
    #: soluble, and the 12-helix MFS whose best hit covers 42 % of a longer TCDB protein (AFUA_6G06730, card T342's option
    #: C). Their TC rows, InterProScan's Pfam matches and DeepTMHMM2's helices in the BGC Annotate tree of card T342's check;
    #: the roles are what that tree's reconciliation gives them (the P450's PANTHER family is left out here).
    #: T539 (the user's decision of 2026-10-29): the five soluble proteins whose TC family is no transport call (1.A.115 Ayr1, class 9, class 4, the
    #: P450's TCDB entry 2.A.57.3.3|OXN28687) have no P7 conflict now, since a row that casts no transport vote claims no membrane transport; the
    #: tuples are (TC number, level, TC class[, the TCDB protein the hit is]).
    CHROMOSOME_6 = {
        "AFUA_6G03520": ([("1.A.115", "family", "1")], ["PF13561"], 0, ("tailoring", "short_chain_dehydrogenase", [])),
        "AFUA_6G13830": ([("1.A.115", "family", "1")], ["PF13561"], 0, ("tailoring", "short_chain_dehydrogenase", [])),
        "AFUA_6G08620": ([("9.A.48", "family", "9")], ["PF04495"], 0, ("unknown_conserved", None, [])),
        "AFUA_6G12170": ([("8.A.11", "family", "8"), ("8.A.11.1", "subfamily", "8")], ["PF00254"], 0, ("unknown_conserved", "tcdb_accessory_factor", [])),
        "AFUA_6G13920": ([("4.C.1", "family", "4")], ["PF00501", "PF13193"], 0, ("other_enzymatic", "adenylate_forming_enzyme", [])),
        "AFUA_6G09760": ([("2.A.57", "family", "2", "2.A.57.3.3|OXN28687")], ["PF00067"], 0, ("tailoring", "cytochrome_p450", [])),
        "AFUA_6G06730": ([("2.A.1", "family", "2")], ["PF07690"], 12, ("transport", "mfs_transporter", [])),
    }

    def _chromosome_6(self, res=None):
        rows = []
        for tag, (tcs, pfams, helices, _) in self.CHROMOSOME_6.items():
            for tc_id, level, tc_class, *entry in tcs:
                rows.append(tc(tc_id, tag, level=level, tc_class=tc_class, family=tc_id.rsplit(".", 1)[0] if level == "subfamily" else tc_id, ref_id=entry[0] if entry else None))
            rows += [pfam(accession, tag, start=20 + 300 * i, end=250 + 300 * i) for i, accession in enumerate(pfams)]
            rows += tm(tag, helices)
        return run(rows, res=res)

    def test_the_six_soluble_proteins_of_chromosome_6_and_the_real_mfs(self, monkeypatch):
        """The measured case of card T342, as T539 leaves it: none of the six soluble proteins is a P7 conflict (their TC families give no
        transport vote), none is a transport system, and the FKBP (TCDB class 8) and the 12-helix MFS do not change. With TCDB class 9 listed
        as a putative class again (T485's data) the GRASP is the one that is a P7 conflict, as T342 and T485 built it."""
        genes = {gene.locus_tag: gene for gene in self._chromosome_6().genes}
        for tag, (_tcs, _pfams, _helices, (role, klass, conflicts)) in self.CHROMOSOME_6.items():
            gene = genes[tag]
            assert (gene.role, gene.protein_class, [c.policy for c in gene.conflicts]) == (role, klass, conflicts), tag
            assert ("(P7, card T342)." in gene.summary) == bool(conflicts), tag
            # the TCDB class is among the other classes of the MFS's evidence only: the rows that cast no vote name none
            assert ("transport system (TCDB family)" in gene.summary) == (tag == "AFUA_6G06730"), tag
            assert ("gives no transport class or vote" in gene.summary) == (tag in ("AFUA_6G03520", "AFUA_6G13830", "AFUA_6G08620", "AFUA_6G13920", "AFUA_6G09760")), tag
        assert genes["AFUA_6G06730"].subclass == "2.A.1" and genes["AFUA_6G06730"].tm_count == 12
        putative = {gene.locus_tag: gene for gene in self._chromosome_6(putative_class_9()).genes}
        grasp = putative["AFUA_6G08620"]
        assert (grasp.role, grasp.protein_class, [c.policy for c in grasp.conflicts]) == ("unknown_conserved", None, ["P7"])
        assert {tag for tag in self.CHROMOSOME_6 if [c.policy for c in putative[tag].conflicts] != [c.policy for c in genes[tag].conflicts]} == {"AFUA_6G08620"}
        # the switch off (T342): the GRASP is a TCDB putative transport system and nothing is a conflict
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_p7_family_level", False)
        before = {gene.locus_tag: gene for gene in self._chromosome_6(putative_class_9()).genes}
        # T485: a family of TCDB class 9 is the putative transport system, capped at E4, which gives no role
        assert (before["AFUA_6G08620"].role, before["AFUA_6G08620"].protein_class) == ("unknown_conserved", "tcdb_putative_transport_system")
        assert not [tag for tag, gene in before.items() if gene.conflicts]

    def test_an_abc_domain_order_the_subfamily_does_not_have_is_a_conflict(self):
        rows = [tc("3.A.1.205", level="subfamily", tc_class="3", family="3.A.1"), pfam("PF00664", start=50, end=300), pfam("PF00005", start=400, end=550), *tm(n=6)]
        gene = gene_of(run(rows))  # 3.A.1.205 (PDR, ABCG) is NBD-TMD in the package's table (card T347)
        assert [c.policy for c in gene.conflicts] == ["P7"]
        assert gene.conflicts[0].note == (
            "TC subfamily 3.A.1.205 has the domain order NBD-TMD; the protein's is TMD-NBD "
            "(its first NBD PF00005 at 400, first TMD PF00664 at 50)"
        )
        # the conflict names the TC row and the two Pfam rows that gave the order
        assert gene.conflicts[0].evidence_ids == sorted(row.evidence_id for row in rows[:3])
        assert set(gene.conflicts[0].evidence_ids) <= set(gene.evidence_ids)
        # with no order recorded (the table before card T347) the same rows compare nothing
        empty = resources_with(policies=policies_with_abc_orders({}))
        assert not gene_of(run(rows, res=empty)).conflicts
        # the order is the FIRST NBD's and the FIRST TMD's: a later TMD changes nothing
        later = gene_of(run([*rows, pfam("PF01061", start=700, end=900)])).conflicts
        assert [c.policy for c in later] == ["P7"] and "first TMD PF00664 at 50" in later[0].note
        # a protein with no TMD, or no NBD, among the Pfam rows has no order to compare
        assert not gene_of(run([rows[0], rows[1], *rows[3:]])).conflicts
        assert not gene_of(run([rows[0], rows[2], *rows[3:]])).conflicts

    def test_the_abc_order_table_is_each_tcdb_subfamily_s_hugo_subfamily_s_order_with_its_sources(self):
        """Card T347: an entry is a 3.A.1 subfamily TCDB's own name places in one HUGO subfamily, NBD-TMD for ABCG (the
        reverse topology) and TMD-NBD for the others, its TCDB name quoted beside it; the reviews are cited once."""
        table = rc.load_resources().policy("P7")["abc_domain_order"]
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        hugo = dict(re.findall(r'# "(3\.A\.1\.\d+): The [^"]+? Family \((ABC[A-G])\)', text))
        assert set(table) == set(hugo) and len(table) == 11
        for subfamily, order in table.items():
            assert order == ("NBD-TMD" if hugo[subfamily] == "ABCG" else "TMD-NBD"), subfamily
        assert {k: table[k] for k in ("3.A.1.201", "3.A.1.204", "3.A.1.205", "3.A.1.208", "3.A.1.211")} == {
            "3.A.1.201": "TMD-NBD",
            "3.A.1.204": "NBD-TMD",
            "3.A.1.205": "NBD-TMD",
            "3.A.1.208": "TMD-NBD",
            "3.A.1.211": "TMD-NBD",
        }
        assert "3.A.1.207" not in table  # E-ABC3: no HUGO subfamily, no source states its order
        for source in (
            "https://www.tcdb.org/search/result.php?tc=3.A.1.205",
            "PMID 20233411",
            "the nucleotide-binding domain precedes the transmembrane",
            "PMID 34998388",
            "where a TMD is most N-terminal",
            "read 2026-10-21",
        ):
            assert source in text, source

    #: Real proteins (Pfam matches with their start positions). FsqE, AFUA_6G03470 of the fumisoquin cluster: its rows in
    #: the NC_007199.1 BGC Annotate tree (InterProScan's Pfam, DIAMOND's TCDB subfamily 3.A.1.201, DeepTMHMM2's 12
    #: helices). AtrF, AFUA_6G04360 (UniProt Q4WDD4, TCDB's own system 3.A.1.205.30), a PDR transporter of no BGC of that
    #: tree, and human ABCA1 (UniProt O95477, TCDB 3.A.1.211.1): InterPro's Pfam matches, read 2026-10-21.
    FSQE = [("PF00664", 55, 327), ("PF00005", 396, 553), ("PF00664", 707, 981), ("PF00005", 1061, 1212)]
    ATRF = [("PF14510", 91, 179), ("PF00005", 213, 365), ("PF01061", 532, 745), ("PF06422", 758, 845), ("PF00005", 911, 1058), ("PF01061", 1205, 1417)]
    ABCA1 = [("PF12698", 640, 841), ("PF00005", 917, 1061), ("PF26955", 1175, 1244), ("PF12698", 1543, 1869), ("PF00005", 1932, 2073), ("PF23321", 2136, 2210)]

    def _protein(self, domains, subfamily: str, helices: int = 12):
        rows = [tc(subfamily, level="subfamily", tc_class="3", family="3.A.1"), tc("3.A.1", tc_class="3")]
        return gene_of(run([*rows, *(pfam(acc, start=start, end=end) for acc, start, end in domains), *tm(n=helices)]))

    def test_real_abc_transporters_agree_with_their_subfamily_and_disagree_with_the_other_order(self):
        fsqe = self._protein(self.FSQE, "3.A.1.201")  # ABC-B: TMD-NBD, as recorded
        assert not fsqe.conflicts and (fsqe.role, fsqe.subclass) == ("transport", "3.A.1.201")
        atrf = self._protein(self.ATRF, "3.A.1.205")  # ABC-G (PDR): NBD-TMD, as recorded
        assert not atrf.conflicts and (atrf.role, atrf.subclass) == ("transport", "3.A.1.205")
        abca1 = self._protein(self.ABCA1, "3.A.1.211")  # ABC-A: its TMD is PF12698
        assert not abca1.conflicts and abca1.subclass == "3.A.1.211"
        # each one's architecture against a subfamily of the other order is a P7 conflict
        for domains, subfamily, says in (
            (self.FSQE, "3.A.1.205", "the protein's is TMD-NBD (its first NBD PF00005 at 396, first TMD PF00664 at 55)"),
            (self.ATRF, "3.A.1.201", "the protein's is NBD-TMD (its first NBD PF00005 at 213, first TMD PF01061 at 532)"),
            (self.ABCA1, "3.A.1.204", "the protein's is TMD-NBD (its first NBD PF00005 at 917, first TMD PF12698 at 640)"),
        ):
            gene = self._protein(domains, subfamily)
            assert [c.policy for c in gene.conflicts] == ["P7"] and gene.conflicts[0].note.endswith(says), subfamily
            assert "Conflicts: P7." in gene.summary

    def test_the_run_summary_names_the_table(self):
        summary = run([tc("3.A.1.201", level="subfamily", tc_class="3", family="3.A.1"), *tm(n=12)]).summary["p7_abc_domain_order"]
        assert summary["subfamilies_recorded"] == 11 and summary["orders"]["3.A.1.205"] == "NBD-TMD"
        assert list(summary["orders"]) == sorted(summary["orders"]) and "TC subfamily order(s)" in summary["note"] and "card T" not in summary["note"]
        empty = run([tc("3.A.1.201", level="subfamily", tc_class="3")], res=resources_with(policies=policies_with_abc_orders({})))
        assert empty.summary["p7_abc_domain_order"] == {
            "subfamilies_recorded": 0,
            "orders": {},
            "note": "no TC subfamily's ABC domain order is recorded: P7 compares the TM count only",
        }


class TestP7TransporterCaps:
    """T485 (decision 58, comparison rows B15, B16, B17): TCDB class 9 is a putative transport system, a TC family counts at most
    E4 where it is class 9 or where no transmembrane source ran, and a TC subfamily lifts the cap."""

    NO_TM_SOURCE = [r for r in ALL_DONE if r.tool != "DeepTMHMM2"]

    def test_a_class_9_family_is_a_putative_transport_system_at_e4_with_no_role(self):
        family = tc("9.A.48", tc_class="9")
        gene = gene_of(run([family, *tm(n=6)], res=putative_class_9()))
        assert (gene.protein_class, gene.level, gene.role, gene.subclass) == ("tcdb_putative_transport_system", "E4", "unknown_conserved", "9.A.48")
        assert not gene.conflicts and not gene.flags and gene.tm_count == 6
        assert "TC family 9.A.48 counts at most E4: TCDB class 9 holds incompletely characterized transport systems and no TC subfamily is reached (P7)." in gene.summary
        assert family.level_hint == "E3" and family.evidence_id in gene.evidence_ids  # the row is unchanged
        # a class of 1 to 5 is not capped by its class
        assert (gene_of(run([tc("2.A.57", tc_class="2"), *tm(n=6)])).level, gene_of(run([tc("2.A.57", tc_class="2"), *tm(n=6)])).role) == ("E3", "transport")

    def test_a_tc_subfamily_of_class_9_reaches_e3_and_the_transport_role(self):
        rows = [tc("9.A.48", tc_class="9"), tc("9.A.48.1", level="subfamily", tc_class="9", family="9.A.48"), *tm(n=6)]
        gene = gene_of(run(rows, res=putative_class_9()))
        assert (gene.protein_class, gene.level, gene.role, gene.subclass) == ("tcdb_putative_transport_system", "E3", "transport", "9.A.48.1")
        assert "TC family 9.A.48 counts at most E4: TCDB class 9 holds incompletely characterized transport systems and only the TC subfamily 9.A.48.1 is not capped (P7)." in gene.summary
        assert all(row.evidence_id in gene.evidence_ids for row in rows[:2])  # ... and the subfamily row decides the level

    def test_a_class_9_family_with_no_tm_source_gives_both_reasons_in_one_note(self):
        gene = gene_of(run([tc("9.A.48", tc_class="9")], tool_runs=self.NO_TM_SOURCE, res=putative_class_9()))
        assert (gene.protein_class, gene.level, gene.role, gene.flag_names) == ("tcdb_putative_transport_system", "E4", "unknown_conserved", {"tm_unchecked"})
        assert (
            "TC family 9.A.48 counts at most E4: TCDB class 9 holds incompletely characterized transport systems and no TC subfamily is reached; "
            "no transmembrane source (DeepTMHMM2, Phobius) ran, so the membrane transport could not be checked (P7)."
        ) in gene.summary

    def test_a_class_9_family_with_no_membrane_segment_is_still_a_p7_conflict(self):
        gene = gene_of(run([tc("9.A.48", tc_class="9")], res=putative_class_9()))
        assert [c.policy for c in gene.conflicts] == ["P7"] and gene.protein_class is None and gene.role == "unknown_conserved"
        # T539: the package's data lists no putative class, so the same row is evidence, no vote and no conflict
        plain = gene_of(run([tc("9.A.48", tc_class="9")]))
        assert not plain.conflicts and plain.protein_class is None and plain.level == "E4"

    def test_with_no_tm_source_a_family_counts_at_most_e4_and_the_gene_is_flagged(self, monkeypatch):
        family = tc("2.A.57", tc_class="2")
        gene = gene_of(run([family], tool_runs=self.NO_TM_SOURCE))
        assert (gene.protein_class, gene.level, gene.role, gene.tm_count) == ("tcdb_transport_system", "E4", "unknown_conserved", None)
        (flag,) = gene.flags
        assert flag.flag == "tm_unchecked" and flag.evidence_ids == [family.evidence_id]
        assert flag.reason == "no transmembrane source (DeepTMHMM2, Phobius) ran, so TC family 2.A.57 could not be checked against a membrane segment (P7)"
        assert "TC family 2.A.57 counts at most E4: no transmembrane source (DeepTMHMM2, Phobius) ran, so the membrane transport could not be checked (P7)." in gene.summary
        assert not gene.conflicts and family.evidence_id in gene.evidence_ids
        # a TM source that ran leaves the family at E3 and the gene unflagged: with helices, and with none (a conflict instead)
        assert (gene_of(run([family, *tm(n=1)])).level, gene_of(run([family, *tm(n=1)])).flag_names) == ("E3", frozenset())
        assert gene_of(run([family])).flag_names == frozenset() and [c.policy for c in gene_of(run([family])).conflicts] == ["P7"]
        # Phobius alone is a TM source too
        phobius = [r for r in ALL_DONE if r.tool != "DeepTMHMM2"] + [done("localization", "Phobius")]
        assert gene_of(run([family], tool_runs=phobius)).flag_names == frozenset()
        # a class 8 accessory factor is no membrane class, so nothing is unchecked
        assert gene_of(run([tc("8.A.11", tc_class="8")], tool_runs=self.NO_TM_SOURCE)).flag_names == frozenset()
        # the switch off: P7 checks nothing when no TM source ran (as T279 built it); the transport role still needs a membrane
        # segment (T522), whose own switch gives the role back
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_p7_require_tm_source", False)
        gene = gene_of(run([family], tool_runs=self.NO_TM_SOURCE))
        assert (gene.level, gene.role, gene.flag_names) == ("E3", "unknown_conserved", {"transport_role_withheld"})
        assert "T485" not in gene.summary
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_transport_requires_tcdb_and_tm", False)
        gene = gene_of(run([family], tool_runs=self.NO_TM_SOURCE))
        assert (gene.level, gene.role, gene.flag_names) == ("E3", "transport", frozenset())

    def test_a_subfamily_is_not_capped_by_the_missing_tm_source_but_is_flagged(self):
        rows = [tc("3.A.1", tc_class="3"), tc("3.A.1.201", level="subfamily", tc_class="3", family="3.A.1")]
        gene = gene_of(run(rows, tool_runs=self.NO_TM_SOURCE))
        # T522 (the user's answer, "keep the role, flagged"): a TC subfamily whose topology is unknown keeps the role, as before the rule
        assert (gene.level, gene.role, gene.subclass, gene.protein_class) == ("E3", "transport", "3.A.1.201", "abc_transporter")
        (flag,) = gene.flags
        assert flag.flag == "tm_unchecked" and len(flag.evidence_ids) == 2
        assert "TC family 3.A.1 counts at most E4" in gene.summary and "TC subfamily 3.A.1.201 counts" not in gene.summary

    def test_a_domain_class_keeps_its_class_but_not_the_role_when_no_tm_source_assessed_the_protein(self):
        gene = gene_of(run([tc("2.A.1", tc_class="2"), pfam("PF07690")], tool_runs=self.NO_TM_SOURCE))
        # T522: before it, the MFS_1 class gave the role the capped TC family could not; the role needs a membrane segment too
        assert (gene.protein_class, gene.level, gene.role) == ("mfs_transporter", "E3", "unknown_conserved")
        assert gene.flag_names == {"tm_unchecked", "transport_role_withheld"}  # the TCDB call is still unchecked

    def test_an_sdr_with_a_1a115_row_keeps_its_class_whatever_the_tm_source_says(self):
        """Comparison row B15: TCDB 1.A.115 (Ayr1) attracts short-chain dehydrogenases. The SDR domain class precedes the TCDB-only
        class, so the gene stays a short_chain_dehydrogenase (tailoring) whatever the TM source says. Since T539 the family is on the list
        of families that hold enzymes (resources/tcdb/transport_calls.yaml), so its row casts no transport vote: no P7 conflict with a TM source
        that saw no helix, no cap and no flag with none; a class 1 family that does vote keeps T485's behaviour."""
        for family, expected in (
            ("1.A.115", (([], frozenset()), ([], frozenset()))),
            ("1.A.1", ((["P7"], frozenset()), ([], frozenset({"tm_unchecked"})))),
        ):
            sdr = [tc(family, tc_class="1"), pfam("PF13561"), pfam("PF00106", start=10, end=150)]
            for (rows, runs), (conflicts, flags) in zip(((sdr + tm(n=0), None), (sdr, self.NO_TM_SOURCE)), expected, strict=True):
                gene = gene_of(run(rows, tool_runs=runs))
                assert (gene.protein_class, gene.role, gene.level) == ("short_chain_dehydrogenase", "tailoring", "E3"), family
                assert [c.policy for c in gene.conflicts] == conflicts and gene.flag_names == flags, family

    def test_the_policies_and_the_run_summary_say_the_switch_and_the_class_map_splits_class_9(self):
        res = rc.load_resources()
        p7 = res.policy("P7")
        assert p7["family_caps"] == {
            "levels": ["family"],
            "max_level": "E4",
            "putative_tc_classes": ["9"],
            "unchecked_switch": "reconcile_p7_require_tm_source",
            "unchecked_flag": "tm_unchecked",
        }
        assert vocabulary().flags["tm_unchecked"] == "P7" and "tm_unchecked" in res.policies["flags"]
        assert set(p7["family_caps"]["putative_tc_classes"]) <= set(p7["membrane_tc_classes"])
        putative = res.klass("tcdb_putative_transport_system")
        assert (putative.label, putative.role, putative.enzyme) == ("putative transport system", "transport", False)
        wanted = lambda klass: {v for f in klass.any.features for k, values in f.qualifier if k == "tc_class" for v in values}  # noqa: E731
        assert wanted(putative) == {"9"} and "9" not in wanted(res.klass("tcdb_transport_system"))
        # T539: both classes need the transport vote the data gives, so with no putative class in the data the class matches nothing
        assert all(("tcdb_transport_vote", (True,)) in f.qualifier for k in (putative, res.klass("tcdb_transport_system")) for f in k.any.features)
        result = run([tc("9.A.48", tc_class="9"), *tm(n=6)])
        assert result.summary["switches"]["reconcile_p7_require_tm_source"] == {"value": True}

    def test_the_policies_are_checked_at_load(self):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        for old, new, says in (
            ("      unchecked_flag: tm_unchecked\n", "      unchecked_flag: no_such_flag\n", "unchecked_flag is no flag"),
            ("      unchecked_switch: reconcile_p7_require_tm_source\n", "      unchecked_switch: no_such_switch\n", "unchecked_switch"),
            ('      putative_tc_classes: ["9"]\n', '      putative_tc_classes: ["8"]\n', "putative_tc_classes are membrane classes"),
        ):
            assert text.count(old) == 1
            with pytest.raises(rc.ReconciliationResourceError, match=says):
                resources_with(policies=text.replace(old, new))

    MUTANTS = {
        "the class 9 cap is not applied": (
            'why = ["putative"] if str(row.qualifiers.get("tc_class")) in',
            'why = ["putative"] if False and str(row.qualifiers.get("tc_class")) in',
            lambda module: gene_of(run([tc("9.A.48", tc_class="9"), *tm(n=6)], module=module)).level,
            "E4",
        ),
        "the missing TM source caps nothing": (
            'return [*why, *(["unchecked"] if row.evidence_id in unchecked else [])]',
            "return why",
            lambda module: gene_of(run([tc("2.A.57", tc_class="2")], tool_runs=TestP7TransporterCaps.NO_TM_SOURCE, module=module)).level,
            "E4",
        ),
        "the missing TM source flags nothing": (
            "    if unchecked_rows:\n        flags[",
            "    if False:\n        flags[",
            lambda module: sorted(gene_of(run([tc("2.A.57", tc_class="2")], tool_runs=TestP7TransporterCaps.NO_TM_SOURCE, module=module)).flag_names),
            ["tm_unchecked"],
        ),
        "a subfamily is capped too": (
            'row.qualifiers.get("tc_level") not in set(caps["levels"])',
            'False',
            lambda module: gene_of(run([tc("9.A.48", tc_class="9"), tc("9.A.48.1", level="subfamily", tc_class="9", family="9.A.48"), *tm(n=6)], module=module)).level,
            "E3",
        ),
    }

    @pytest.mark.parametrize("mutant", sorted(MUTANTS))
    def test_each_mutant_is_caught(self, mutant, monkeypatch):
        old, new, read, expected = self.MUTANTS[mutant]
        assert read(None) == expected  # the package passes it
        assert read(mutant_reconcile(monkeypatch, old, new)) != expected, f"the mutant {mutant!r} changed no decision"


class TestTcdbRowsThatAreNoTransportVote:
    """T539 (the user's decision of 2026-10-29, options A and B): a TCDB row counts as a transport VOTE only for the solute-transport
    subclasses 1.A, 1.B, 2.A and 3.A, minus the families and entries ``resources/tcdb/transport_calls.yaml`` lists; every other TC row stays
    evidence and gives no transport class, no vote, no P7 mismatch and no cap. The rows are Af293's (AFUA_2G01270, AFUA_5G10060 and
    AFUA_2G17610, the three false transport roles T538 found, and AFUA_5G10140, the MFS transporter the identity waiver is for)."""

    NO_VOTE = "gives no transport class or vote"

    def test_a_class_5_family_names_no_transport_class_and_gives_no_role(self):
        """AFUA_2G01270 (NADPH oxidase / ferric reductase, best hit 5.B.1.5.4) and AFUA_5G10060 (cytochrome b5 reductase, 5.B.1.2.11)."""
        for tag, entry, helices in (("AFUA_2G01270", "5.B.1.5.4|G2X8Y4", 3), ("AFUA_5G10060", "5.B.1.2.11|P00387", 2)):
            row = tc("5.B.1", tag, tc_class="5", ref_id=entry)
            gene = gene_of(run([row, *tm(tag, helices)]), tag)
            assert (gene.role, gene.protein_class, gene.subclass, gene.level) == ("unknown_conserved", None, None, "E3"), tag  # the row stays evidence
            assert not gene.conflicts and not gene.flags and row.evidence_id in gene.evidence_ids, tag
            assert f"TC family 5.B.1 {self.NO_VOTE}: TCDB subclass 5.B names no solute transport system (only 1.A, 1.B, 2.A, 3.A do)" in gene.summary
            assert "(P7)" in gene.summary
        # ... and, with no transmembrane segment, no P7 mismatch either: the row claims no membrane transport
        assert not gene_of(run([tc("5.B.1", tc_class="5")])).conflicts

    def test_a_family_of_enzyme_named_entries_gives_no_vote(self):
        """AFUA_2G17610, a sulfatase with five helices whose best hit is 2.A.127 (the 'Enterobacterial Cardiolipin Transporter' family of phosphatases and LTA
        synthases): a subclass 2.A family, so only the list keeps it from being a transport system."""
        gene = gene_of(run([tc("2.A.127", tc_class="2", ref_id="2.A.127.1.8|WP_084264158.1"), *tm(n=5)]))
        assert (gene.role, gene.protein_class) == ("unknown_conserved", None)
        assert f"TC family 2.A.127 {self.NO_VOTE}: TCDB family 2.A.127 is on the list of families that hold enzymes or machinery" in gene.summary
        # the package's list names it for the reason the data records
        entry = next(e for e in rc.load_resources().tc_calls.exclusions if e.id == "2.A.127")
        assert entry.basis == "enzyme_named_entries" and "named as enzymes" in entry.reason

    def test_a_listed_entry_loses_the_vote_and_its_family_keeps_it_for_the_other_entries(self):
        """The P450 of an ENT-family fusion entry (2.A.57.3.3|OXN28687) and a real ENT transporter (2.A.57.5.3|Q12482, BTN1-like)."""
        fusion = gene_of(run([tc("2.A.57", tc_class="2", ref_id="2.A.57.3.3|OXN28687"), pfam("PF00067"), *tm(n=1)]))
        assert (fusion.role, fusion.protein_class, fusion.level) == ("tailoring", "cytochrome_p450", "E3") and not fusion.conflicts
        assert "TCDB entry 2.A.57.3.3|OXN28687 is on the list of entries that hold an enzyme or machinery" in fusion.summary
        real = gene_of(run([tc("2.A.57", tc_class="2", ref_id="2.A.57.5.3|Q12482"), *tm(n=10)]))
        assert (real.role, real.protein_class, real.subclass) == ("transport", "tcdb_transport_system", "2.A.57") and self.NO_VOTE not in real.summary

    def test_a_listed_tcdb_row_is_no_vote_for_the_pfam_vote_or_for_contp_and_tcdb_together(self):
        """An MFS_1 protein whose best TCDB hit is a listed entry: T540's Pfam vote still carries the role (it needs no TCDB call), the class is the
        protein's and the listed row gives it no subclass; with the topology unknown, ConTP and TCDB together keep the role only when the TCDB row votes
        (T539: the TCDB vote of ``transport_role.votes`` is the data's verdict)."""
        listed = tc("2.A.57", tc_class="2", ref_id="2.A.57.3.3|OXN28687")
        gene = gene_of(run([listed, pfam("PF07690"), *tm(n=12)]))
        assert (gene.protein_class, gene.role, gene.subclass, gene.flag_names) == ("mfs_transporter", "transport", None, frozenset())
        assert "The role transport rests on the Pfam family PF07690 and a transmembrane segment: no TCDB call covers the protein (P7)." in gene.summary
        no_source = [r for r in ALL_DONE if r.tool != "DeepTMHMM2"]
        votes = [pfam("PF07690"), contp(0.3)]
        voting = gene_of(run([*votes, tc("2.A.1")], tool_runs=no_source))  # ConTP + a TCDB vote: the role is kept, flagged
        assert (voting.role, voting.flag_names) == ("transport", {"tm_unchecked"})
        for row in (listed, tc("5.B.1", tc_class="5")):  # ConTP + a TCDB row that casts no vote: not the two votes, so the role is withheld
            gene = gene_of(run([*votes, row], tool_runs=no_source))
            assert gene.role == "unknown_conserved" and "transport_role_withheld" in gene.flag_names, row.feature_id

    def test_the_bgc_summary_names_only_the_tc_families_that_vote(self):
        rows = [pfam("PF07690"), tc("2.A.1"), tc("5.B.1", tc_class="5"), *tm(n=12)]
        (bgc,) = run(rows).bgcs
        assert bgc.tc_families == ["2.A.1"]

    def test_a_toxin_the_nuclear_pore_and_a_respiratory_complex_are_no_transport_calls(self):
        for family, tc_class in (("1.C.132", "1"), ("1.I.1", "1"), ("3.D.1", "3"), ("4.C.1", "4"), ("9.B.142", "9")):
            gene = gene_of(run([tc(family, tc_class=tc_class), *tm(n=4)]))
            assert (gene.role, gene.protein_class) == ("unknown_conserved", None), family
            assert self.NO_VOTE in gene.summary and not gene.conflicts, family

    def test_the_vote_is_decided_once_by_the_data(self, monkeypatch):
        """One answer: a mutant that lets every TC row vote makes the class-5 row a mismatch again, and one that drops the vote's qualifier from the
        rows takes the class away from a real transporter."""
        row = [tc("5.B.1", tc_class="5")]
        everything_votes = mutant_reconcile(monkeypatch, "return row.qualifiers.get(tcdb_tr.VOTE_QUALIFIER) is True", "return True")
        assert [c.policy for c in gene_of(run(row, module=everything_votes)).conflicts] == ["P7"] and not gene_of(run(row)).conflicts
        nothing_judged = mutant_reconcile(monkeypatch, "    return replace(row, qualifiers=res.tc_calls.qualifiers_for(row.qualifiers))", "    return row")
        real = [tc("2.A.57", tc_class="2", ref_id="2.A.57.5.3|Q12482"), *tm(n=6)]
        assert gene_of(run(real)).protein_class == "tcdb_transport_system" and gene_of(run(real, module=nothing_judged)).protein_class is None

    def test_a_waived_row_of_a_hit_that_is_no_transport_call_is_no_evidence(self):
        """Option B: the waiver of the coverage floors exists for transporters. A TC family only the waiver gave, of a hit that casts no vote, names no
        class and informs no level (AFUA_1G10295: 7 % of its protein matches a nuclear pore biogenesis entry); one that votes stays the evidence it is."""
        waived = {"family_floors_waived": True}
        weak = ev("tcdb", "transporter_tc", "9.A.34", identity=0.525, q_coverage=0.068, t_coverage=0.124, qualifiers={"tc_level": "family", "tc_class": "9", "tc_family": "9.A.34", **waived})
        gene = gene_of(run([weak]))
        assert (gene.level, gene.role, gene.protein_class) == ("E5", "unknown", None) and weak.evidence_id not in gene.evidence_ids
        assert "TC family 9.A.34 rests only on the identity waiver of the coverage floors (identity 52.5 %, query coverage 6.8 %, target coverage 12.4 %)" in gene.summary
        assert "gives no transport vote, so it is not evidence (P7)" in gene.summary
        # the same kind of row without the waiver is the evidence it was (T538's floors: a family row of a group translocator, class 4): E3, kept
        plain = gene_of(run([ev("tcdb", "transporter_tc", "4.C.1", identity=0.525, q_coverage=0.9, t_coverage=0.9, qualifiers={"tc_level": "family", "tc_class": "4", "tc_family": "4.C.1"})]))
        assert plain.level == "E3" and "rests only on the identity waiver" not in plain.summary and self.NO_VOTE in plain.summary
        # a waived row that votes: AFUA_5G10140, an MFS transporter at 70.9 % identity over 80.3 % of itself and 34.6 % of the TCDB entry 2.A.1.3.68
        mfs = ev("tcdb", "transporter_tc", "2.A.1", identity=0.709, q_coverage=0.803, t_coverage=0.346, qualifiers={"tc_level": "family", "tc_class": "2", "tc_family": "2.A.1", "ref_id": "2.A.1.3.68|B6Q577", **waived})
        gene = gene_of(run([mfs, pfam("PF07690"), *tm(n=6)]))
        assert (gene.role, gene.protein_class, gene.level, gene.flag_names) == ("transport", "mfs_transporter", "E3", frozenset()) and mfs.evidence_id in gene.evidence_ids

    def test_the_data_is_part_of_the_reconciliation_version_and_the_tool_run(self):
        res = rc.load_resources()
        text = (RESOURCES / "tcdb" / "transport_calls.yaml").read_text()
        edited = text.replace("version: 1.0.0\n", "version: 1.0.1\n", 1)
        assert edited != text
        other = resources_with(tc_calls=edited)
        assert other.tc_calls.sha256 != res.tc_calls.sha256
        assert rc.reconciliation_version(other, rc.thresholds()).split("-")[0] != rc.reconciliation_version(res, rc.thresholds()).split("-")[0]
        database = next(d for d in rc.resource_databases(res) if d.name == rc.TC_CALLS_NAME)
        assert (database.sha256, database.version) == (res.tc_calls.sha256, res.tc_calls.version)
        assert res.tc_calls.curation_status == "reviewed"
        resources = run([tc("2.A.1"), *tm(n=6)]).summary["resources"]
        assert resources[rc.TC_CALLS_NAME] == {"version": res.tc_calls.version, "sha256": res.tc_calls.sha256, "curation_status": "reviewed"}

    def test_the_class_map_asks_for_the_vote_wherever_it_matches_a_tcdb_family(self):
        res = rc.load_resources()
        for klass in res.classes:
            for matcher in (klass.any, *klass.all):
                for feature in matcher.features:
                    if feature.type == "transporter_tc" and klass.role == "transport":
                        assert ("tcdb_transport_vote", (True,)) in feature.qualifier, klass.id
            if klass.subclass_from == "transporter_tc" and klass.role == "transport":
                assert klass.subclass_qualifier == (("tcdb_transport_vote", (True,)),), klass.id


class TestTransportRoleVotes:
    """T522 (board decision 61: "Transporters must be covered by TCDB AND contain transmembrane") as T540 changed it (the user's answers of
    2026-10-29): the role transport needs a transmembrane segment from a TM source that assessed the protein and ONE of three votes (P7
    ``transport_role.votes``, data): a TCDB call, a ConTP call (the nearest TC prototype within the cut-off, TCDB class 1 to 5) or a Pfam
    transporter family. With the topology not assessed the role is kept, flagged, for a TC subfamily and for ConTP and TCDB together; a protein
    a TM source found soluble stays withheld. ``transport_role_withheld`` names what is missing."""

    FLAG = "transport_role_withheld"
    NO_TM_SOURCE = [r for r in ALL_DONE if r.tool != "DeepTMHMM2"]
    NO_TCDB = "no TCDB call covers the protein (no TC family or subfamily of a solute-transport subclass (1.A, 1.B, 2.A, 3.A) that is not on the list of families and entries that hold enzymes or machinery)"  # T539
    NO_CONTP = "no ConTP call covers the protein (its nearest TC prototype is beyond the cut-off, or is not in a solute-transport subclass (1.A, 1.B, 2.A, 3.A) or is in a family on the list of families that hold enzymes or machinery)"  # T539
    NO_PFAM = "no Pfam transporter family matches the protein (none of the listed Pfam accessions is among its InterProScan matches)"
    NO_VOTE = f"{NO_TCDB}; {NO_CONTP}; {NO_PFAM}"

    #: P16's flags (T438) on a gene whose E1 reference no residue rule read: not this rule's, so the transport assertions leave them out
    P16_FLAGS = frozenset({"e1_without_integrity_check", "e1_truncated_integrity"})

    def flags(self, gene):
        return frozenset(gene.flag_names) - self.P16_FLAGS

    def flag_of(self, gene):
        return next(f for f in gene.flags if f.flag == self.FLAG)

    def transport_reference(self):
        """A role vote for transport that is no vote of the rule: a characterized reference's category."""
        return ref(database="MIBiG", accession="BGC1:T", category=["Transport"])

    def test_a_transport_vote_with_no_tcdb_contp_or_pfam_call_keeps_its_class_but_not_the_role(self, monkeypatch):
        reference = self.transport_reference()
        gene = gene_of(run([reference, *tm(n=12)]))
        assert (gene.role, gene.tm_count) == ("unknown_conserved", 12)
        assert self.flags(gene) == {self.FLAG} and not gene.conflicts
        flag = self.flag_of(gene)
        assert flag.reason.endswith(f"which needs a transmembrane segment and one of a TCDB call or a ConTP call or a Pfam transporter family: {self.NO_VOTE} (P7)")
        assert reference.evidence_id in flag.evidence_ids and reference.evidence_id in gene.evidence_ids
        assert f"is withheld: {self.NO_VOTE} (P7)." in gene.summary
        # the switch off: the vote gives the role alone, as before T522
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_transport_requires_tcdb_and_tm", False)
        gene = gene_of(run([reference, *tm(n=12)]))
        assert (gene.role, self.flags(gene)) == ("transport", frozenset())

    def test_a_pfam_transporter_family_and_a_segment_give_the_role_and_the_summary_says_what_it_rests_on(self):
        for accession, klass in (("PF07690", "mfs_transporter"), ("PF00122", "p_type_atpase"), ("PF00664", "abc_transporter"), ("PF13520", "secondary_transporter")):
            domain = pfam(accession)
            gene = gene_of(run([domain, *tm(n=8)]))
            assert (gene.protein_class, gene.role, gene.level, gene.tm_count) == (klass, "transport", "E3", 8)
            assert not gene.flags and not gene.conflicts
            assert f"The role transport rests on the Pfam family {accession} and a transmembrane segment: no TCDB call covers the protein (P7)." in gene.summary
            assert domain.evidence_id in gene.evidence_ids
        # the Pfam family alone, with no segment, is no role
        gene = gene_of(run([pfam("PF07690"), *tm(n=0)]))
        assert (gene.role, self.flags(gene)) == ("unknown_conserved", {self.FLAG})

    def test_a_contp_call_and_a_segment_unlock_a_transport_vote(self):
        reference, call = self.transport_reference(), contp(0.307, "2.A.1.2")
        gene = gene_of(run([reference, call, *tm(n=12)]))
        assert (gene.role, self.flags(gene)) == ("transport", frozenset())
        assert "The role transport rests on ConTP's nearest TC prototype 2.A.1.2 at distance 0.307 and a transmembrane segment: no TCDB call covers the protein (P7)." in gene.summary
        assert call.evidence_id in gene.evidence_ids
        # ConTP alone creates no role: a class or a reference has to propose it
        gene = gene_of(run([call, *tm(n=12)]))
        assert gene.role == "unknown" and not gene.flags

    def test_a_tcdb_call_still_gives_the_role_and_the_summary_stays_as_before(self):
        for rows in (
            [pfam("PF07690"), tc("2.A.1"), *tm(n=12)],
            [tc("2.A.1.3", level="subfamily", family="2.A.1"), tc("2.A.1"), pfam("PF07690"), *tm(n=12)],
            [tc("2.A.57"), *tm(n=1)],
        ):
            gene = gene_of(run(rows))
            assert gene.role == "transport" and not gene.flags and not gene.conflicts and gene.level == "E3"
            assert "withheld" not in gene.summary and "card T540" not in gene.summary

    def test_a_contp_call_votes_only_through_a_prototype_the_tcdb_data_counts_as_transport(self):
        """T539 (the user's decision of 2026-10-29, after T540): a ConTP call votes by its nearest TC prototype, through the SAME data as a TCDB row
        (``resources/tcdb/transport_calls.yaml``): a prototype of the solute subclasses 1.A, 1.B, 2.A or 3.A that is not in a family on the list. A prototype of
        4.C (acyl-CoA ligases), 1.I (the nuclear pore), 3.D (the respiratory complexes), 5.B or a listed family (2.A.127) casts no vote, whatever its class 1-5;
        entries (TCDB proteins) do not apply to a prototype, so a prototype of an entry's family keeps its vote."""
        reference = self.transport_reference()
        for tcid in ("2.A.1.2", "3.A.1.201", "1.A.8.6", "1.B.1.1", "2.A.57.3"):
            gene = gene_of(run([reference, contp(0.3, tcid), *tm(n=12)]))
            assert (gene.role, self.flags(gene)) == ("transport", frozenset()), tcid
            assert f"ConTP's nearest TC prototype {tcid} at distance 0.3" in gene.summary, tcid
        for tcid in ("4.C.1.1", "1.I.1.1", "3.D.1.6", "5.B.2.2", "4.D.3.1", "1.C.137.1", "2.A.127.1", "3.A.5.1"):
            gene = gene_of(run([reference, contp(0.2, tcid), *tm(n=12)]))
            assert (gene.role, self.flags(gene)) == ("unknown_conserved", {self.FLAG}), tcid
            assert self.NO_CONTP in self.flag_of(gene).reason, tcid
        # the verdict is the data's: with TCDB class 9 listed as putative (T485's data) a class 9 prototype votes again, and a non-solute 4.C one still does not
        putative = putative_class_9()
        assert gene_of(run([reference, contp(0.2, "9.B.313.1"), *tm(n=12)], res=putative)).role == "transport"
        assert gene_of(run([reference, contp(0.2, "4.C.1.1"), *tm(n=12)], res=putative)).role == "unknown_conserved"
        # ... and ConTP with a TCDB vote and an unknown topology keeps the role only for a prototype that votes
        no_source = self.NO_TM_SOURCE
        assert gene_of(run([pfam("PF07690"), tc("2.A.1"), contp(0.3, "2.A.1.2")], tool_runs=no_source)).role == "transport"
        assert gene_of(run([pfam("PF07690"), tc("2.A.1"), contp(0.3, "4.C.1.1")], tool_runs=no_source)).role == "unknown_conserved"

    def test_a_contp_row_of_class_8_or_9_is_no_vote_and_a_not_assessed_row_is_said(self):
        reference = self.transport_reference()
        for tcid in ("8.A.11.1", "9.B.313.1"):
            gene = gene_of(run([reference, contp(0.2, tcid), *tm(n=12)]))
            assert (gene.role, self.flags(gene)) == ("unknown_conserved", {self.FLAG})
            assert self.NO_CONTP in self.flag_of(gene).reason
        gene = gene_of(run([reference, contp(status="not_assessed", reason="the protein has 2500 residues, more than the ceiling of 2000"), *tm(n=12)]))
        assert gene.role == "unknown_conserved"
        reason = self.flag_of(gene).reason
        assert "ConTP did not assess the protein (the protein has 2500 residues, more than the ceiling of 2000), so no ConTP call covers the protein" in reason
        assert self.NO_TCDB in reason and self.NO_PFAM in reason

    def test_a_vote_whose_annotator_did_not_run_is_said(self):
        no_contp = [r for r in ALL_DONE if r.annotator != "contp"]
        no_tcdb = [r for r in ALL_DONE if r.annotator != "tcdb"]
        gene = gene_of(run([self.transport_reference(), *tm(n=12)], tool_runs=no_contp))
        assert "contp did not run, so no ConTP call covers the protein" in self.flag_of(gene).reason
        gene = gene_of(run([self.transport_reference(), *tm(n=12)], tool_runs=no_tcdb))
        assert "tcdb did not run, so no TCDB call covers the protein" in self.flag_of(gene).reason

    def test_a_protein_a_tm_source_found_soluble_stays_withheld_whatever_the_votes(self):
        gene = gene_of(run([pfam("PF07690"), tc("2.A.1"), contp(0.2), *tm(n=0)]))
        assert (gene.protein_class, gene.role, gene.tm_count) == ("mfs_transporter", "unknown_conserved", 0)
        assert [c.policy for c in gene.conflicts] == ["P7"] and self.flags(gene) == {self.FLAG}
        assert self.flag_of(gene).reason.endswith("one of a TCDB call or a ConTP call or a Pfam transporter family: the protein has no transmembrane segment (P7)")

    def test_both_halves_missing_are_both_said(self):
        gene = gene_of(run([self.transport_reference()]))
        assert self.flags(gene) == {self.FLAG}
        assert self.flag_of(gene).reason.endswith(f"{self.NO_VOTE}; the protein has no transmembrane segment (P7)")

    def test_a_class_8_accessory_row_is_no_tcdb_call(self):
        gene = gene_of(run([self.transport_reference(), tc("8.A.11", tc_class="8"), *tm(n=12)]))
        assert gene.role == "unknown_conserved" and self.NO_TCDB in self.flag_of(gene).reason

    def test_a_subfamily_with_an_unknown_topology_keeps_the_role_flagged(self):
        """The user's answer (2026-10-29): "Keep the role, flagged". No TM source ran, or DeepTMHMM2 gave no full-length topology and
        nothing else answered: the TC subfamily keeps the transport role with T485's / T501's flags, exactly as before T522."""
        subfamily = [tc("3.A.1", tc_class="3"), tc("3.A.1.201", level="subfamily", tc_class="3", family="3.A.1")]
        gene = gene_of(run(subfamily, tool_runs=self.NO_TM_SOURCE))
        assert (gene.role, gene.protein_class, gene.tm_count, self.flags(gene)) == ("transport", "abc_transporter", None, {"tm_unchecked"})
        gene = gene_of(run([tc("2.A.1.3", level="subfamily", family="2.A.1"), tc("2.A.1"), pfam("PF07690")], tool_runs=self.NO_TM_SOURCE))
        assert (gene.role, gene.protein_class, self.flags(gene)) == ("transport", "mfs_transporter", {"tm_unchecked"})
        gene = gene_of(run([*subfamily, tm_check()]))
        assert (gene.role, gene.tm_count, self.flags(gene)) == ("transport", None, {"tm_unchecked", "tm_topology_not_assessed"})

    def test_contp_and_tcdb_together_keep_the_role_when_the_topology_is_unknown(self):
        """T540, decision 3: "ConTP + TCDB without a segment" counts only where no TM source assessed the protein; the gene keeps transport
        with tm_unchecked (the TCDB family row is the unchecked one)."""
        gene = gene_of(run([pfam("PF07690"), tc("2.A.1"), contp(0.3)], tool_runs=self.NO_TM_SOURCE))
        assert (gene.protein_class, gene.role, self.flags(gene)) == ("mfs_transporter", "transport", {"tm_unchecked"})
        # either alone is not enough: the topology is not known, and a TC family alone stays under T485's cap
        for rows in ([pfam("PF07690"), tc("2.A.1")], [pfam("PF07690"), contp(0.3)], [pfam("PF07690")], [self.transport_reference(), contp(0.3)]):
            gene = gene_of(run(rows, tool_runs=self.NO_TM_SOURCE))
            assert gene.role == "unknown_conserved" and self.FLAG in self.flags(gene)
            assert "only a TC subfamily, or a ConTP call and a TCDB call together, keep the role while they are" in self.flag_of(gene).reason
        # DeepTMHMM2 ran and gave no full-length topology (T501), nothing else answered: the same
        gene = gene_of(run([pfam("PF07690"), tc("2.A.1"), contp(0.3), tm_check()]))
        assert (gene.role, gene.tm_count) == ("transport", None)

    def test_a_family_only_with_an_unknown_topology_stays_under_the_cap_and_gives_no_role(self):
        gene = gene_of(run([tc("2.A.57", tc_class="2")], tool_runs=self.NO_TM_SOURCE))  # T485's cap: E4, no role, no class vote
        assert (gene.role, gene.level, self.flags(gene)) == ("unknown_conserved", "E4", {"tm_unchecked"})
        gene = gene_of(run([self.transport_reference()], tool_runs=self.NO_TM_SOURCE))
        assert self.flags(gene) == {self.FLAG} and self.NO_VOTE in self.flag_of(gene).reason
        assert "not assessed" in self.flag_of(gene).reason

    def test_a_segment_of_a_partial_prediction_is_a_membrane_segment(self):
        partial = tm(n=1)  # DeepTMHMM2 wrote a partial prediction (a segment) for a protein with no full-length topology
        gene = gene_of(run([pfam("PF07690"), tc("2.A.1"), tm_check(), *partial]))
        assert (gene.role, gene.tm_count) == ("transport", None) and self.flags(gene) == {"tm_topology_not_assessed"}

    def test_a_characterized_reference_s_transport_category_needs_a_vote_and_a_segment(self):
        reference = self.transport_reference()
        gene = gene_of(run([reference, *tm(n=12)]))
        assert (gene.role, self.flags(gene)) == ("unknown_conserved", {self.FLAG})
        assert "the characterized reference" in self.flag_of(gene).reason
        for vote in (tc("2.A.1"), pfam("PF07690"), contp(0.3)):
            gene = gene_of(run([reference, vote, *tm(n=12)]))
            assert (gene.role, self.flags(gene)) == ("transport", frozenset())
        # a withheld vote of one kind leaves the others: a tailoring reference still decides the role
        other = gene_of(run([self.transport_reference(), ref(database="MIBiG", accession="BGC1:U", category=["Tailoring"]), *tm(n=12)]))
        assert other.role == "tailoring" and self.FLAG in other.flag_names

    def test_the_role_is_withheld_from_the_p4_edge_class_vote_too(self):
        rows = [self.transport_reference(), *assigned_ko("K00001"), *tm(n=12)]
        gene = gene_of(run(rows))
        assert self.flags(gene) >= {self.FLAG}

    def test_the_bgc_summary_counts_the_withheld_gene_as_unknown_conserved(self):
        result = run(
            [self.transport_reference(), *tm("G1", n=12), self.transport_reference_for("G2"), tc("2.A.1", "G2"), *tm("G2", n=12)],
            ["G1", "G2"],
        )
        (bgc,) = result.bgcs
        assert {k: v for k, v in bgc.role_counts.items() if v} == {"transport": 1, "unknown_conserved": 1}
        assert result.summary["flags"][self.FLAG] == 1

    def transport_reference_for(self, gene):
        return ref(gene, database="MIBiG", accession="BGC1:T", category=["Transport"])

    def test_the_switch_and_the_policy_are_checked_and_reported(self):
        res = rc.load_resources()
        rule = res.policy("P7")["transport_role"]
        assert [vote["id"] for vote in rule["votes"]] == ["tcdb", "contp", "pfam_family"]
        assert {key: rule[key] for key in ("switch", "role", "flag", "with_segment", "unknown_topology")} == {
            "switch": "reconcile_transport_requires_tcdb_and_tm",
            "role": "transport",
            "flag": "transport_role_withheld",
            "with_segment": {"min_votes": 1},
            "unknown_topology": {"subfamily_of": "tcdb", "all_of": ["contp", "tcdb"]},
        }
        assert vocabulary().flags[self.FLAG] == "P7" and self.FLAG in res.policies["flags"]
        assert TOOL_DEFAULTS["bgc_annotate"]["reconcile_transport_requires_tcdb_and_tm"] is True
        assert run([self.transport_reference()]).summary["switches"]["reconcile_transport_requires_tcdb_and_tm"] == {"value": True}
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        for old, new, says in (
            ("      flag: transport_role_withheld\n", "      flag: no_such_flag\n", "transport_role flag is no flag"),
            ("      switch: reconcile_transport_requires_tcdb_and_tm\n", "      switch: no_such_switch\n", "transport_role names no switch"),
            ("      role: transport\n", "      role: no_such_role\n", "transport_role role is no role"),
            ("          annotator: contp\n", "          annotator: no_such_annotator\n", "annotator is no annotator"),
            ("          feature_type: transporter_contp\n", "          feature_type: no_such_type\n", "feature_type is no feature type"),
            ("          tc_levels: [family, subfamily]\n", "          tc_levels: [class]\n", "tc_levels are TC levels"),
            ("          qualifier: {status: called, tcdb_transport_vote: true}\n", '          qualifier: {status: called, tcdb_transport_vote: true}\n          tc_classes: ["1", "7"]\n', "tc_classes are membrane classes"),
            ("            PF07690: Major Facilitator Superfamily (MFS_1)\n", "            XX07690: Major Facilitator Superfamily (MFS_1)\n", "accessions are Pfam accessions"),
            ("        min_votes: 1\n", "        min_votes: 4\n", "min_votes is a count of the votes"),
            ("        subfamily_of: tcdb\n", "        subfamily_of: nobody\n", "subfamily_of is a vote id"),
            ("        all_of: [contp, tcdb]\n", "        all_of: [contp, nobody]\n", "all_of lists vote ids"),
        ):
            assert text.count(old) == 1, old
            with pytest.raises(rc.ReconciliationResourceError, match=says):
                resources_with(policies=text.replace(old, new))

    def test_the_pfam_vote_list_stays_inside_the_class_map_s_transport_classes_and_is_reviewed(self):
        res = rc.load_resources()
        vote = next(v for v in res.policy("P7")["transport_role"]["votes"] if v["id"] == "pfam_family")
        assert vote["curation_status"] == "reviewed"  # the maintainers read the 13 families and kept them (it equals the four transport classes' Pfam lists plus the ABC-2 domain)
        class_map = (RESOURCES / rc.CLASS_MAP_FILE).read_text()
        named = set()
        for klass in ("mfs_transporter", "abc_transporter", "secondary_transporter", "p_type_atpase"):
            block = class_map[class_map.index(f"- id: {klass}\n"):]
            block = block[: block.index("\n  - id:", 1)] if "\n  - id:" in block[1:] else block
            named |= set(re.findall(r"PF\d{5}", block.split("match:")[1]))
        # every accession of the vote is one the class map's transport classes name, or the ABC-2 TMD of P7's own abc_tmd_pfam
        assert set(vote["accessions"]) - named <= set(res.policy("P7")["abc_tmd_pfam"])
        assert named <= set(vote["accessions"])

    MUTANTS = {
        "a class vote is cast whatever the gate says": (
            '        if cast.role == gate.role and gate.withholds:\n            withheld_votes.append(cast)',
            '        if False:\n            withheld_votes.append(cast)',
            lambda module: gene_of(run([pfam("PF07690"), *tm(n=0)], module=module)).role,
            "unknown_conserved",
        ),
        "a reference vote is cast whatever the gate says": (
            '        if role == gate.role and gate.withholds:\n            withheld_votes.append(vote)',
            '        if False:\n            withheld_votes.append(vote)',
            lambda module: gene_of(run([ref(database="MIBiG", accession="BGC1:T", category=["Transport"]), *tm(n=12)], module=module)).role,
            "unknown_conserved",
        ),
        "every called ConTP row votes whatever its prototype": (
            "return replace(row, qualifiers=res.tc_calls.prototype_qualifiers_for(row.feature_id, row.qualifiers))",
            "return replace(row, qualifiers={**row.qualifiers, tcdb_tr.VOTE_QUALIFIER: True})",
            lambda module: gene_of(run([TestTransportRoleVotes.transport_reference(None), contp(0.2, "4.C.1.1"), *tm(n=12)], module=module)).role,
            "unknown_conserved",
        ),
        "no ConTP row is judged": (
            "return replace(row, qualifiers=res.tc_calls.prototype_qualifiers_for(row.feature_id, row.qualifiers))",
            "return row",
            lambda module: gene_of(run([TestTransportRoleVotes.transport_reference(None), contp(0.3, "2.A.1.2"), *tm(n=12)], module=module)).role,
            "transport",
        ),
        "no vote is required": (
            '    if len(cast) < min_votes:',
            '    if False:',
            lambda module: gene_of(run([ref(database="MIBiG", accession="BGC1:T", category=["Transport"]), *tm(n=12)], module=module)).role,
            "unknown_conserved",
        ),
        "no membrane segment is not a failure": (
            '    elif tm_count == 0:\n        tm_missing = "the protein has no transmembrane segment"',
            '    elif tm_count == 0:\n        tm_missing = None',
            lambda module: gene_of(run([pfam("PF07690"), tc("2.A.1"), *tm(n=0)], module=module)).role,
            "unknown_conserved",
        ),
        "an unknown topology never keeps the role": (
            '    elif any(row.qualifiers.get("tc_level") == "subfamily" for row in cast.get(unknown["subfamily_of"], ())) or all(\n        vote_id in cast for vote_id in unknown["all_of"]\n    ):',
            '    elif False:',
            lambda module: gene_of(run([tc("3.A.1", tc_class="3"), tc("3.A.1.201", level="subfamily", tc_class="3", family="3.A.1")], tool_runs=TestTransportRoleVotes.NO_TM_SOURCE, module=module)).role,
            "transport",
        ),
        "a family keeps the role while the topology is unknown": (
            'any(row.qualifiers.get("tc_level") == "subfamily" for row in cast.get(',
            'any(True for row in cast.get(',
            lambda module: gene_of(run([tc("2.A.1"), pfam("PF07690")], tool_runs=TestTransportRoleVotes.NO_TM_SOURCE, module=module)).role,
            "unknown_conserved",
        ),
        "ConTP and TCDB together never keep the role while the topology is unknown": (
            ' or all(\n        vote_id in cast for vote_id in unknown["all_of"]\n    ):',
            ' or False:',
            lambda module: gene_of(run([pfam("PF07690"), tc("2.A.1"), contp(0.3)], tool_runs=TestTransportRoleVotes.NO_TM_SOURCE, module=module)).role,
            "transport",
        ),
        "the flag is not set": (
            '    if withheld_votes and not captain_rows:',
            '    if False:',
            lambda module: sorted(
                flag
                for flag in gene_of(run([ref(database="MIBiG", accession="BGC1:T", category=["Transport"]), *tm(n=12)], module=module)).flag_names
                if flag not in {"e1_without_integrity_check", "e1_truncated_integrity"}  # P16's (T438), not this rule's
            ),
            ["transport_role_withheld"],
        ),
        "the switch is ignored": (
            '    if not values.get(rule["switch"]):\n        return TransportGate(role=rule["role"], enforced=False)',
            '    if False:\n        return TransportGate(role=rule["role"], enforced=False)',
            lambda module: gene_of(run([ref(database="MIBiG", accession="BGC1:T", category=["Transport"]), *tm(n=12)], module=module)).role,
            "transport",
        ),
    }

    @pytest.mark.parametrize("name", sorted(MUTANTS))
    def test_a_mutant_of_the_gate_is_caught(self, monkeypatch, name):
        old, new, observe, expected = self.MUTANTS[name]
        if name == "the switch is ignored":
            monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_transport_requires_tcdb_and_tm", False)
        module = mutant_reconcile(monkeypatch, old, new)
        # the mutant must change what the real module answers (the test of the rule above would fail)
        real = observe(rc)
        mutated = observe(module)
        assert real != mutated or name == "the switch is ignored", f"{name}: the mutant changed nothing"
        if name != "the switch is ignored":
            assert real == expected


def tm_check(gene: str = "G1", problem: str = "DeepTMHMM2 wrote no prediction for it") -> AnnotationEvidence:
    """The ``tm_topology_check`` row ``localization`` makes for a protein T482's check found no full-length DeepTMHMM2 topology for."""
    return ev(
        "localization",
        "tm_topology_check",
        "funsuite:DEEPTMHMM2_NO_FULL_LENGTH_TOPOLOGY",
        gene,
        heuristic=True,
        level_hint="E5",
        qualifiers={"member": "DeepTMHMM2", "problem": problem},
    )


def phobius(gene: str = "G1", n: int = 1) -> list[AnnotationEvidence]:
    return [
        ev("localization", "tm_topology", "Phobius:TRANSMEMBRANE", gene, tool="Phobius", q_start=10 + 30 * i, q_end=30 + 30 * i)
        for i in range(n)
    ]


class TestTransmembraneCountNotAssessed:
    """T501 (decision 58): a protein DeepTMHMM2 gave no full-length topology (a ``tm_topology_check`` row) has its transmembrane count
    NOT ASSESSED: ``tm_count`` is Phobius's where Phobius ran and ``None`` otherwise, never ``0``, with the flag
    ``tm_topology_not_assessed`` and no P7 mismatch."""

    WITH_PHOBIUS = [*ALL_DONE, done("localization", "Phobius")]
    FLAG = "tm_topology_not_assessed"

    def test_the_count_is_none_the_gene_is_flagged_with_the_row_as_evidence_and_nothing_else_changes(self):
        check = tm_check()
        gene = gene_of(run([check]))
        assert gene.tm_count is None and gene.flag_names == {self.FLAG} and not gene.conflicts
        (flag,) = gene.flags
        assert flag.evidence_ids == [check.evidence_id] and check.evidence_id in gene.evidence_ids
        assert flag.reason == (
            "DeepTMHMM2 gave the protein no full-length topology (DeepTMHMM2 wrote no prediction for it) and no other transmembrane "
            "source answered, so its transmembrane segments are not assessed (P7)"
        )
        assert "1 flag(s): tm_topology_not_assessed." in gene.summary
        # the check is no evidence of what the protein is: the level and the role are what they were without it
        bare = gene_of(run([pfam("PF07690")]))
        with_check = gene_of(run([pfam("PF07690"), check]))
        assert (with_check.level, with_check.role, with_check.protein_class) == (bare.level, bare.role, bare.protein_class)
        # a protein DeepTMHMM2 did predict is unchanged: its helices are its count, and none is a count of zero
        assert (gene_of(run([*tm(n=3)])).tm_count, gene_of(run([*tm(n=3)])).flag_names) == (3, frozenset())
        assert (gene_of(run([pfam("PF00067")])).tm_count, gene_of(run([pfam("PF00067")])).flag_names) == (0, frozenset())

    def test_the_next_source_counts_when_it_ran_and_the_summary_says_whose_count_it_is(self):
        check = tm_check()
        gene = gene_of(run([check, *phobius(n=2)], tool_runs=self.WITH_PHOBIUS))
        assert gene.tm_count == 2 and not gene.flags
        assert "DeepTMHMM2 gave the protein no full-length topology (DeepTMHMM2 wrote no prediction for it); its transmembrane count is the next source's (P7)." in gene.summary
        assert check.evidence_id in gene.evidence_ids
        none = gene_of(run([check], tool_runs=self.WITH_PHOBIUS))  # Phobius ran and saw no segment: that is a count
        assert none.tm_count == 0 and not none.flags
        # a DeepTMHMM2 tool run that is not done is no source: its check row says nothing, and the count is Phobius's or absent
        runs = [r for r in self.WITH_PHOBIUS if r.tool != "DeepTMHMM2"]
        assert (gene_of(run([check], tool_runs=runs)).tm_count, gene_of(run([check], tool_runs=runs)).flag_names) == (0, frozenset())
        no_source = [r for r in ALL_DONE if r.tool != "DeepTMHMM2"]
        assert (gene_of(run([check], tool_runs=no_source)).tm_count, gene_of(run([check], tool_runs=no_source)).flag_names) == (None, frozenset())

    def test_p7_makes_no_mismatch_of_a_protein_it_cannot_check_and_caps_its_family_like_a_run_with_no_tm_source(self):
        family = tc("1.A.1", tc_class="1")
        check = tm_check()
        # a protein DeepTMHMM2 predicted no helix for is a mismatch (P7); one it gave no topology for is not assessed
        assert [c.policy for c in gene_of(run([family])).conflicts] == ["P7"]
        gene = gene_of(run([family, check]))
        assert not gene.conflicts and gene.tm_count is None
        assert (gene.level, gene.role, gene.protein_class) == ("E4", "unknown_conserved", "tcdb_transport_system")
        assert gene.flag_names == {"tm_unchecked", self.FLAG}
        unchecked = next(flag for flag in gene.flags if flag.flag == "tm_unchecked")
        assert unchecked.reason == (
            "DeepTMHMM2 gave the protein no full-length topology and no other transmembrane source answered, so TC family 1.A.1 "
            "could not be checked against a membrane segment (P7)"
        )
        assert unchecked.evidence_ids == [family.evidence_id]
        assert (
            "TC family 1.A.1 counts at most E4: DeepTMHMM2 gave the protein no full-length topology and no other transmembrane source "
            "answered, so the membrane transport could not be checked (P7)."
        ) in gene.summary
        assert family.level_hint == "E3"  # the row is unchanged
        # a run with no TM source at all keeps its own words
        words = gene_of(run([family], tool_runs=[r for r in ALL_DONE if r.tool != "DeepTMHMM2"]))
        assert words.flag_names == {"tm_unchecked"} and "no transmembrane source (DeepTMHMM2, Phobius) ran, so" in next(iter(words.flags)).reason
        # Phobius answering for the protein: it is checked again, and its count of zero is a mismatch
        checked = gene_of(run([family, check], tool_runs=self.WITH_PHOBIUS))
        assert [c.policy for c in checked.conflicts] == ["P7"] and checked.tm_count == 0 and not checked.flag_names
        assert gene_of(run([family, check, *phobius(n=1)], tool_runs=self.WITH_PHOBIUS)).role == "transport"

    def test_a_segment_of_the_partial_prediction_is_a_membrane_segment_and_a_lower_bound_never_the_count(self):
        family = tc("2.A.57", tc_class="2")
        gene = gene_of(run([family, tm_check(problem="its segments cover 12 of 400 residues"), *tm(n=2)]))
        assert gene.tm_count is None and gene.flag_names == {self.FLAG} and not gene.conflicts
        assert (gene.level, gene.role) == ("E3", "transport")  # the family is consistent with a membrane segment: not capped
        (flag,) = gene.flags
        assert "(the 2 segment(s) of its partial prediction are a lower bound)" in flag.reason
        assert len(flag.evidence_ids) == 3

    def test_the_policies_name_the_source_feature_and_the_flag(self):
        res = rc.load_resources()
        first, second = res.policies["tm_count_sources"]
        assert first["tool"] == "DeepTMHMM2" and first["not_assessed_feature_type"] == "tm_topology_check"
        assert "not_assessed_feature_type" not in second and "topology_check" not in res.policies["secretion"]
        assert res.policy("P7")["not_assessed_flag"] == self.FLAG == next(f for f in vocabulary().flags if f == self.FLAG)
        assert vocabulary().flags[self.FLAG] == "P7" and self.FLAG in res.policies["flags"]

    def test_the_policies_are_checked_at_load(self):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        for old, new, says in (
            ("    not_assessed_flag: tm_topology_not_assessed\n", "    not_assessed_flag: no_such_flag\n", "not_assessed_flag is no flag"),
            ("not_assessed_feature_type: tm_topology_check}", "not_assessed_feature_type: no_such_feature}", "which is no feature type"),
            (", not_assessed_feature_type: tm_topology_check}", "}", "no TM source names a not_assessed_feature_type"),
        ):
            assert text.count(old) == 1
            with pytest.raises(rc.ReconciliationResourceError, match=says):
                resources_with(policies=text.replace(old, new))

    def test_a_report_written_before_the_card_loads_unchanged(self):
        old = {
            "locus_tag": "G1",
            "bgc_ids": [BGC],
            "role": "unknown",
            "level": "E5",
            "summary": "Unknown (E5).",
            "method": "funsuite-heuristic:annotation-reconcile",
            "tools_run": ["localization"],
            "tm_count": 0,
        }
        assert GeneAnnotation.model_validate(old).tm_count == 0  # an integer is a count, as it was
        flagged = GeneAnnotation.model_validate({**old, "tm_count": None, "flags": [{"flag": self.FLAG, "evidence_ids": []}]})
        assert flagged.tm_count is None and flagged.flag_names == {self.FLAG}

    MUTANTS = {
        "the flag is not set": (
            "        if tm_count is None:\n            flags[p7[\"not_assessed_flag\"]]",
            "        if False:\n            flags[p7[\"not_assessed_flag\"]]",
            lambda module: sorted(gene_of(run([tm_check()], module=module)).flag_names),
            ["tm_topology_not_assessed"],
        ),
        "DeepTMHMM2 is still the source of a protein it did not assess": (
            "if rows is not None and _not_assessed_rows(source, rows):",
            "if False:",
            lambda module: gene_of(run([tm_check()], module=module)).tm_count,
            None,
        ),
        "the next source is not consulted": (
            "if rows is not None and _not_assessed_rows(source, rows):\n            continue",
            "if rows is not None and _not_assessed_rows(source, rows):\n            return None",
            lambda module: gene_of(run([tm_check(), *phobius(n=2)], tool_runs=TestTransmembraneCountNotAssessed.WITH_PHOBIUS, module=module)).tm_count,
            2,
        ),
        "the unassessed protein is not capped": (
            "        or _tm_source(res, tool_runs_done, rows) is not None\n",
            "        or True\n",
            lambda module: gene_of(run([tc("1.A.1", tc_class="1"), tm_check()], module=module)).level,
            "E4",
        ),
        "a partial prediction's segment does not lift the cap": (
            "        or _tm_partial_rows(rows, res, tool_runs_done)\n",
            "",
            lambda module: gene_of(run([tc("2.A.57", tc_class="2"), tm_check(), *tm(n=2)], module=module)).level,
            "E3",
        ),
    }

    @pytest.mark.parametrize("mutant", sorted(MUTANTS))
    def test_each_mutant_is_caught(self, mutant, monkeypatch):
        old, new, read, expected = self.MUTANTS[mutant]
        assert read(None) == expected  # the package passes it
        assert read(mutant_reconcile(monkeypatch, old, new)) != expected, f"the mutant {mutant!r} changed no decision"


class TestP8Cazy:
    def test_an_aa_label_never_overrides_an_sm_oxidoreductase(self):
        gene = gene_of(run([ev("dbcan", "cazy_family", "AA3"), pfam("PF00732")]))
        assert gene.protein_class == "gmc_oxidoreductase" and gene.role == "tailoring"
        assert [c.policy for c in gene.conflicts] == ["P8"]
        alone = gene_of(run([ev("dbcan", "cazy_family", "AA3")]))
        assert alone.protein_class == "cazy_auxiliary_activity" and not alone.conflicts


def dbcan_family(family: str, gene: str = "G1") -> AnnotationEvidence:
    """A ``cazy_family`` row as dbCAN writes it (its two-of-three-methods rule already applied)."""
    return ev("dbcan", "cazy_family", family, gene, qualifiers={"family": family})


def dbcan_candidate(family: str, gene: str = "G1", *, level_hint: str = "E4", start: int = 10, end: int = 120, methods: tuple[str, ...] = ("dbcan_sub",)) -> AnnotationEvidence:
    """A ``cazy_family_candidate`` row as dbCAN writes it (T399, decision 46): a family one profile method names where its
    two-of-three-methods rule kept no ``cazy_family`` row; E4."""
    return ev(
        "dbcan", "cazy_family_candidate", family, gene, level_hint=level_hint, q_start=start, q_end=end,
        qualifiers={"methods": list(methods), "methods_agreeing": len(methods), "min_methods_agree": 2},
    )


def cupp_group(family: str, gene: str = "G1", *, group: str | None = None, start: int = 10, end: int = 200) -> AnnotationEvidence:
    """A ``cupp_group`` row as CUPP writes it: the CUPP group is the feature id, the CAZy family a qualifier."""
    return ev("cupp", "cupp_group", group or f"{family}:36.1", gene, q_start=start, q_end=end, qualifiers={"family": family})


def eggnog_cazy(family: str, gene: str = "G1") -> AnnotationEvidence:
    """An ``orthology_cazy`` row as eggNOG-mapper writes it: the family as it writes it, its description the label."""
    return ev("eggnog_mapper", "orthology_cazy", family, gene, feature_label=f"{family} family.", qualifiers={"family": family.split("_")[0]})


WITH_CUPP = [*ALL_DONE, done("cupp", "CUPP")]


class TestP8CazyConsensus:
    """Decision 45 (card T395): a CAZy family gives its class when at least two of dbCAN, CUPP and eggNOG-mapper name
    it; dbCAN alone still does; the consensus only adds classes."""

    def test_cupp_and_eggnog_mapper_naming_one_family_give_its_class_with_the_tools_that_agreed(self):
        rows = [cupp_group("GT31"), eggnog_cazy("GT31")]
        gene = gene_of(run(rows, tool_runs=WITH_CUPP))
        assert (gene.protein_class, gene.role, gene.level) == ("glycosyltransferase", "tailoring", "E3")
        assert {row.evidence_id for row in rows} <= set(gene.evidence_ids)  # the class names the rows of the tools that agreed
        assert "Class: glycosyltransferase (GT31)." in gene.summary and "Role from the class glycosyltransferase." in gene.summary  # T791: the family the consensus names is the subclass
        assert "CAZy family GT31 is named by CUPP and eggNOG-mapper (at least 2 of dbCAN, CUPP, eggNOG-mapper agree)" in gene.summary
        assert "gives the class glycosyltransferase (P8)." in gene.summary
        assert not gene.conflicts

    @pytest.mark.parametrize(
        "family, klass, role, subclass",
        [
            ("GT2", "glycosyltransferase", "tailoring", "GT2"),  # T791: a glycosyltransferase's subclass is its GT family
            ("GH16", "carbohydrate_active_enzyme", "other_enzymatic", "GH16"),
            ("CE4", "carbohydrate_active_enzyme", "other_enzymatic", "CE4"),
            ("PL1", "carbohydrate_active_enzyme", "other_enzymatic", "PL1"),
            ("AA9", "cazy_auxiliary_activity", "other_enzymatic", "AA9"),
        ],
    )
    def test_each_cazy_class_of_the_class_map_is_given_by_its_families(self, family, klass, role, subclass):
        gene = gene_of(run([cupp_group(family), eggnog_cazy(family)], tool_runs=WITH_CUPP))
        assert (gene.protein_class, gene.subclass, gene.role, gene.level) == (klass, subclass, role, "E3")

    def test_one_annotator_alone_gives_no_class_whatever_it_names(self):
        """eggNOG-mapper alone, CUPP alone and a family each names differently: family evidence at E3, no class."""
        for rows in ([eggnog_cazy("GT31")], [cupp_group("GT31")], [cupp_group("GT31"), eggnog_cazy("GH16")]):
            gene = gene_of(run(rows, tool_runs=WITH_CUPP))
            assert (gene.protein_class, gene.role, gene.level) == (None, "unknown_conserved", "E3"), rows
            assert "CAZy family" not in gene.summary and not gene.conflicts
        # two domains of one family are one vote (an annotator votes once)
        twice = gene_of(run([cupp_group("GT31", start=10, end=100), cupp_group("GT31", group="GT31:7.2", start=150, end=250)], tool_runs=WITH_CUPP))
        assert twice.protein_class is None and twice.role == "unknown_conserved"

    def test_dbcan_alone_still_gives_the_class_as_before(self):
        gene = gene_of(run([dbcan_family("GT32")]))
        assert (gene.protein_class, gene.subclass, gene.role, gene.level) == ("glycosyltransferase", "GT32", "tailoring", "E3")  # T791: the GT family dbCAN recorded
        assert "CAZy family" not in gene.summary  # no consensus: the summary names no consensus (it names the subclass, as it does for every CAZy class)

    def test_the_consensus_with_dbcan_names_every_annotator_and_changes_no_class_role_or_level(self):
        alone = gene_of(run([dbcan_family("GH3")]))
        for rows, tool_runs, annotators in (
            ([dbcan_family("GH3"), eggnog_cazy("GH3")], None, "dbCAN and eggNOG-mapper"),
            ([dbcan_family("GH3"), cupp_group("GH3")], WITH_CUPP, "dbCAN and CUPP"),
            ([dbcan_family("GH3"), cupp_group("GH3"), eggnog_cazy("GH3")], WITH_CUPP, "dbCAN, CUPP and eggNOG-mapper"),
        ):
            gene = gene_of(run(rows, tool_runs=tool_runs))
            assert (gene.protein_class, gene.subclass, gene.role, gene.level) == (alone.protein_class, alone.subclass, alone.role, alone.level)
            assert f"CAZy family GH3 is named by {annotators}" in gene.summary and {r.evidence_id for r in rows} <= set(gene.evidence_ids)

    def test_a_family_is_compared_at_the_family_level(self):
        """eggNOG-mapper's or dbCAN's GH5_7 and CUPP's GH5 are one family; GH5 and GH6 are two."""
        gene = gene_of(run([cupp_group("GH5"), eggnog_cazy("GH5_7")], tool_runs=WITH_CUPP))
        assert (gene.protein_class, gene.subclass) == ("carbohydrate_active_enzyme", "GH5")
        assert gene_of(run([cupp_group("GH5"), eggnog_cazy("GH6")], tool_runs=WITH_CUPP)).protein_class is None

    def test_a_family_with_no_class_in_the_class_map_gives_none_even_when_all_three_agree(self):
        rows = [dbcan_family("CBM50"), cupp_group("CBM50"), eggnog_cazy("CBM50")]
        gene = gene_of(run(rows, tool_runs=WITH_CUPP))
        assert gene.protein_class is None and gene.role == "unknown_conserved" and "CAZy family" not in gene.summary

    def test_the_consensus_adds_a_class_and_takes_none_away_dbcans_family_stands(self):
        """dbCAN names GH16; CUPP and eggNOG-mapper name GT31. GT precedes GH in the class map, so the consensus class
        would take the gene's class: it is held back, the disagreement is a P8 conflict, and dbCAN's class stands."""
        rows = [dbcan_family("GH16"), cupp_group("GT31"), eggnog_cazy("GT31")]
        gene = gene_of(run(rows, tool_runs=WITH_CUPP))
        assert (gene.protein_class, gene.subclass, gene.role) == ("carbohydrate_active_enzyme", "GH16", "other_enzymatic")
        (conflict,) = gene.conflicts
        assert conflict.policy == "P8" and "GT31 would give the class glycosyltransferase" in conflict.note
        assert "dbCAN's own family gives the class carbohydrate-active enzyme" in conflict.note
        assert {r.evidence_id for r in rows} <= set(conflict.evidence_ids)
        assert "gives the class glycosyltransferase" not in gene.summary  # the consensus gave no class here
        # without dbCAN's family the same two annotators give the class
        assert gene_of(run(rows[1:], tool_runs=WITH_CUPP)).protein_class == "glycosyltransferase"

    def test_the_aa1_aa3_and_aa7_consensus_is_a_p8_label_that_never_overrides_an_sm_oxidoreductase(self):
        for family in ("AA1", "AA3", "AA7"):
            rows = [cupp_group(family), eggnog_cazy(family), pfam("PF00732")]
            gene = gene_of(run(rows, tool_runs=WITH_CUPP))
            assert (gene.protein_class, gene.role) == ("gmc_oxidoreductase", "tailoring")
            (conflict,) = gene.conflicts
            assert conflict.policy == "P8" and f"the CAZy label {family} does not override the class" in conflict.note
            assert {rows[0].evidence_id, rows[1].evidence_id} <= set(conflict.evidence_ids)
        # one annotator's AA7 is no label of the consensus: the SM class stands with no conflict
        assert not gene_of(run([cupp_group("AA7"), pfam("PF00732")], tool_runs=WITH_CUPP)).conflicts
        # AA9 is no overlap (P8 names AA1, AA3 and AA7), and with no SM class the AA family gives its class
        assert not gene_of(run([cupp_group("AA9"), eggnog_cazy("AA9"), pfam("PF00732")], tool_runs=WITH_CUPP)).conflicts
        assert gene_of(run([cupp_group("AA7"), eggnog_cazy("AA7")], tool_runs=WITH_CUPP)).protein_class == "cazy_auxiliary_activity"

    def test_dbcans_own_aa_label_is_a_p8_conflict_as_before(self):
        gene = gene_of(run([dbcan_family("AA7"), pfam("PF00732")]))
        (conflict,) = gene.conflicts
        assert conflict.policy == "P8" and "the CAZy label AA7 does not override" in conflict.note

    def test_aa4_is_a_p8_label_like_aa1_aa3_and_aa7(self):
        """T488 (comparison row B04): AA4 (vanillyl-alcohol oxidase) is the fold of the class map's vao_bbe_flavin_oxidase
        (PF08031, PF01565), an SM oxidoreductase class, so its label never overrides that class: dbCAN's own row and the
        consensus alike are a P8 conflict. R. edulis: both AA4 calls of dbCAN3 are on FAD_binding_4 + FAD-oxidase_C."""
        gene = gene_of(run([dbcan_family("AA4"), pfam("PF01565")]))
        assert (gene.protein_class, gene.role) == ("vao_bbe_flavin_oxidase", "tailoring")
        (conflict,) = gene.conflicts
        assert conflict.policy == "P8" and "the CAZy label AA4 does not override the class" in conflict.note
        rows = [cupp_group("AA4"), eggnog_cazy("AA4"), pfam("PF08031")]
        gene = gene_of(run(rows, tool_runs=WITH_CUPP))
        assert gene.protein_class == "vao_bbe_flavin_oxidase" and [c.policy for c in gene.conflicts] == ["P8"]
        # with no SM class the AA4 family gives its CAZy class, as AA7 does
        assert gene_of(run([cupp_group("AA4"), eggnog_cazy("AA4")], tool_runs=WITH_CUPP)).protein_class == "cazy_auxiliary_activity"

    def test_the_p8_list_and_the_sm_overlap_qualifier_read_one_list(self):
        """T488 (comparison row B04): the AA families of P8 are written once, in the policies; the families whose rows carry
        ``sm_overlap`` are read from there, and a family that is neither is not an overlap."""
        from funsuite_bgc_np.bgc_annotate import cazy_families as cf

        listed = list(rc.load_resources().policy("P8")["cazy_families"])
        assert listed == ["AA1", "AA3", "AA4", "AA7"]
        assert cf.SM_OVERLAP_FAMILIES == frozenset(listed) == cf.policy_sm_overlap_families()
        assert cf.SM_OVERLAP_POLICY == "P8: CAZy labels never override SM oxidoreductase classes (AA1, AA3, AA4, AA7)"
        for family in listed:
            assert cf.sm_overlap_qualifiers(family)["sm_overlap"] is True
            assert cf.sm_overlap_qualifiers(f"{family}_e12")["sm_overlap"] is True  # a subfamily is read at the family level
        for family in ("AA2", "AA9", "GH5", "CBM1"):
            assert cf.sm_overlap_qualifiers(family) == {}
        # every class of the class map P8 protects names a flavin / GMC / copper oxidase fold the listed families have
        assert {klass.id for klass in rc.load_resources().classes if klass.sm_oxidoreductase} >= {"vao_bbe_flavin_oxidase", "gmc_oxidoreductase"}

    def test_an_annotator_that_did_not_run_gives_no_vote(self):
        """The rows of an annotator that is not done in this run are not read (a stale table never votes)."""
        gene = gene_of(run([cupp_group("GT31"), eggnog_cazy("GT31")]))  # ALL_DONE has no cupp
        assert gene.protein_class is None and gene.level == "E3" and "cupp" not in gene.tools_run

    def test_an_ignored_annotator_gives_no_vote(self, monkeypatch):
        """T338's switch ignores dbCAN: the other two still vote, the ignored one does not."""
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_ignored_annotators", ["dbcan"])
        assert gene_of(run([dbcan_family("GH3"), eggnog_cazy("GH3")])).protein_class is None
        assert gene_of(run([dbcan_family("GH3"), cupp_group("GH3"), eggnog_cazy("GH3")], tool_runs=WITH_CUPP)).protein_class == "carbohydrate_active_enzyme"

    def test_the_family_is_counted_once_as_a_support_item(self):
        """P14: the same CAZy family from two annotators is one fact, whatever the feature type each writes it in."""
        res = rc.load_resources()
        one = [Row.of(dbcan_family("GH3")), Row.of(cupp_group("GH3")), Row.of(eggnog_cazy("GH3"))]
        assert rc.support_items(one, res) == 1
        assert rc.support_items([*one, Row.of(eggnog_cazy("CBM1"))], res) == 2  # another family: another fact
        assert rc.support_items([Row.of(cupp_group("GH3", start=1, end=50)), Row.of(cupp_group("GH3", group="GH3:2.1", start=60, end=90))], res) == 2
        gene = gene_of(run([dbcan_family("GH3"), cupp_group("GH3"), eggnog_cazy("GH3")], tool_runs=WITH_CUPP))
        assert f"1 support item(s) in 3 informative row(s) from {len(gene.tools_run)} annotator(s)." in gene.summary

    def test_p4_keeps_the_role_a_consensus_class_gives_at_a_bgc_edge(self):
        """Cards T392 and T395 together: the class the consensus gives is a class that gives a role at E3, so P4 (decision
        44) keeps it at an edge with a listed ortholog and only flags; a family one annotator names gives no class, so P4
        gives housekeeping_likely; a class held back by the consensus leaves dbCAN's class as the class vote."""
        ko = assigned_ko("K01638", "G1")  # malate synthase, in the package's list
        anchor_gene = [pfam("PF00668", "G2"), core("antiSMASH", "G2")]

        def edge(*cazy):
            return gene_of(run([*cazy, *ko, *anchor_gene], ["G1", "G2"], tool_runs=WITH_CUPP))

        agreed = edge(cupp_group("GT31"), eggnog_cazy("GT31"))
        assert (agreed.protein_class, agreed.role, agreed.level) == ("glycosyltransferase", "tailoring", "E3")
        assert agreed.flag_names == {"housekeeping_candidate"}  # no CoreFinder `other`: no P13 flag (T829)
        assert "P4 keeps the role: the class glycosyltransferase gives tailoring at E3" in agreed.summary
        assert "gives the class glycosyltransferase (P8)." in agreed.summary
        alone = edge(eggnog_cazy("GT31"))  # one annotator: no consensus, no class, so P4's own role
        assert (alone.protein_class, alone.role) == (None, "housekeeping_likely") and "Role from P4:" in alone.summary
        held = edge(dbcan_family("GH16"), cupp_group("GT31"), eggnog_cazy("GT31"))
        assert (held.protein_class, held.role) == ("carbohydrate_active_enzyme", "other_enzymatic")
        assert "P4 keeps the role: the class carbohydrate-active enzyme (glycoside hydrolase, carbohydrate esterase or polysaccharide lyase) gives other_enzymatic at E3" in held.summary

    def test_the_run_summary_says_what_the_consensus_found(self):
        genes = ["G1", "G2", "G3", "G4"]
        rows = [
            cupp_group("GT31", "G1"), eggnog_cazy("GT31", "G1"),  # a class the consensus added
            dbcan_family("GH3", "G2"), eggnog_cazy("GH3", "G2"),  # a class dbCAN gave: nothing added
            dbcan_family("GH16", "G3"), cupp_group("GT31", "G3"), eggnog_cazy("GT31", "G3"),  # held back
            cupp_group("GH5", "G4"),  # one annotator
        ]
        summary = run(rows, genes, tool_runs=WITH_CUPP).summary["cazy_consensus"]
        assert summary["min_annotators"] == 2 and [s["annotator"] for s in summary["sources"]] == ["dbcan", "cupp", "eggnog_mapper"]
        assert summary["genes_with_consensus"] == 3 and summary["genes_by_family"] == {"GH3": 1, "GT31": 2}
        assert summary["families_by_annotators"] == {"cupp+eggnog_mapper": 2, "dbcan+eggnog_mapper": 1}
        assert summary["classes_added"] == {"glycosyltransferase": 1}
        assert "only eggNOG-mapper names gives none" in summary["note"]


class TestP8DbcanCandidate:
    """Decision 46 (card T399): where dbCAN's two-of-three-methods rule kept no ``cazy_family`` row, the family one of its
    profile methods names (its E4 ``cazy_family_candidate`` row, never DIAMOND alone) is dbCAN's vote in the CAZy
    consensus. It gives no class alone and dbCAN still votes once."""

    def test_cupp_and_a_dbcan_candidate_naming_one_family_give_its_class(self):
        """AFUA_6G00520 of the chromosome 6 run: CUPP's GT31:36.1 and dbCAN-sub's GT31 (DIAMOND says GT0)."""
        rows = [dbcan_candidate("GT31"), cupp_group("GT31")]
        gene = gene_of(run(rows, tool_runs=WITH_CUPP))
        assert (gene.protein_class, gene.role, gene.level) == ("glycosyltransferase", "tailoring", "E3")
        assert {row.evidence_id for row in rows} <= set(gene.evidence_ids)
        assert "CAZy family GT31 is named by dbCAN and CUPP (at least 2 of dbCAN, CUPP, eggNOG-mapper agree)" in gene.summary
        assert "gives the class glycosyltransferase (P8)." in gene.summary
        assert "dbCAN's vote for GT31 is its candidate row: a family one of its methods names, for which its own agreement rule kept no family row (E4)." in gene.summary
        assert not gene.conflicts and "dbcan" in gene.tools_run

    def test_a_candidate_and_eggnog_mapper_give_the_class_in_a_run_without_cupp(self):
        gene = gene_of(run([dbcan_candidate("GH16"), eggnog_cazy("GH16")]))
        assert (gene.protein_class, gene.subclass, gene.role, gene.level) == ("carbohydrate_active_enzyme", "GH16", "other_enzymatic", "E3")
        assert "CAZy family GH16 is named by dbCAN and eggNOG-mapper" in gene.summary

    def test_all_three_annotators_naming_a_family_with_dbcans_vote_a_candidate(self):
        gene = gene_of(run([dbcan_candidate("GT31"), cupp_group("GT31"), eggnog_cazy("GT31")], tool_runs=WITH_CUPP))
        assert gene.protein_class == "glycosyltransferase" and "CAZy family GT31 is named by dbCAN, CUPP and eggNOG-mapper" in gene.summary

    def test_a_candidate_alone_gives_no_class_and_counts_at_e4(self):
        """A candidate is family evidence below E3 and no class of the class map names it: the gene is unknown_conserved."""
        gene = gene_of(run([dbcan_candidate("GT31")]))
        assert (gene.protein_class, gene.role, gene.level) == (None, "unknown_conserved", "E4")
        assert "CAZy family" not in gene.summary and not gene.conflicts and not gene.flags
        # one annotator's row never gives a class, whatever its level hint (a drifted E3 hint is capped to E4 by P8's cap)
        drifted = gene_of(run([dbcan_candidate("GT31", level_hint="E3")]))
        assert (drifted.protein_class, drifted.role, drifted.level) == (None, "unknown_conserved", "E4")
        capped, why = rc.row_level(Row.of(dbcan_candidate("GT31", level_hint="E3")), rc.load_resources(), rc.thresholds())
        assert (capped, why) == ("E4", ["P8"])

    def test_dbcan_votes_once_whatever_its_rows(self):
        """Two candidates of one family, a family row beside a candidate of the same family, dbCAN's two feature types:
        one annotator, one vote, so no consensus."""
        for rows in (
            [dbcan_candidate("GT31", start=10, end=100), dbcan_candidate("GT31", start=150, end=250)],
            [dbcan_family("GT31"), dbcan_candidate("GT31")],
        ):
            gene = gene_of(run(rows))
            assert "CAZy family" not in gene.summary, rows
        assert gene_of(run([dbcan_candidate("GT31", start=10, end=100), dbcan_candidate("GT31", start=150, end=250)])).protein_class is None
        # dbCAN's own family row gives its class alone, as before, and its candidate adds nothing
        assert gene_of(run([dbcan_family("GT31"), dbcan_candidate("GT31")])).protein_class == "glycosyltransferase"

    def test_the_other_dbcan_rows_are_no_vote(self):
        """A dbCAN-sub subfamily row names a family too but is not one of dbCAN's family rows: it never votes."""
        sub = ev("dbcan", "cazy_subfamily", "GT31_e197", qualifiers={"family": "GT31"})
        assert gene_of(run([sub, cupp_group("GT31")], tool_runs=WITH_CUPP)).protein_class is None

    def test_a_candidate_never_overrides_the_class_dbcans_own_family_gives(self):
        """dbCAN's family GH16 and its candidate GT31, which CUPP names too: the consensus would add the GT class, which is
        held back (the consensus adds classes and takes none away), and the disagreement is a P8 conflict."""
        rows = [dbcan_family("GH16"), dbcan_candidate("GT31"), cupp_group("GT31")]
        gene = gene_of(run(rows, tool_runs=WITH_CUPP))
        assert (gene.protein_class, gene.subclass) == ("carbohydrate_active_enzyme", "GH16")
        (conflict,) = gene.conflicts
        assert conflict.policy == "P8" and "GT31 would give the class glycosyltransferase" in conflict.note
        assert {r.evidence_id for r in rows} <= set(conflict.evidence_ids)

    def test_a_family_with_no_class_in_the_class_map_gives_none_with_a_candidate_too(self):
        gene = gene_of(run([dbcan_candidate("CBM67"), cupp_group("CBM67")], tool_runs=WITH_CUPP))
        assert gene.protein_class is None and gene.role == "unknown_conserved" and "CAZy family" not in gene.summary

    def test_an_aa_candidate_is_a_p8_label_only_where_it_is_agreed(self):
        """A candidate of AA1, AA3 or AA7 never overrides an SM oxidoreductase class, but it is a label (a conflict) only
        when the consensus names the family: alone it is no dbCAN family row."""
        assert not gene_of(run([dbcan_candidate("AA7"), pfam("PF00732")])).conflicts
        rows = [dbcan_candidate("AA7"), eggnog_cazy("AA7"), pfam("PF00732")]
        gene = gene_of(run(rows))
        assert (gene.protein_class, gene.role) == ("gmc_oxidoreductase", "tailoring")
        (conflict,) = gene.conflicts
        assert conflict.policy == "P8" and "the CAZy label AA7 does not override the class" in conflict.note
        assert {rows[0].evidence_id, rows[1].evidence_id} <= set(conflict.evidence_ids)

    def test_an_ignored_dbcan_gives_no_vote_through_its_candidate_either(self, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_ignored_annotators", ["dbcan"])
        assert gene_of(run([dbcan_candidate("GT31"), cupp_group("GT31")], tool_runs=WITH_CUPP)).protein_class is None
        assert gene_of(run([dbcan_candidate("GT31"), eggnog_cazy("GT31")])).protein_class is None

    def test_the_family_is_one_support_item_with_a_candidate_too(self):
        res = rc.load_resources()
        assert rc.support_items([Row.of(dbcan_candidate("GT31")), Row.of(cupp_group("GT31"))], res) == 1
        assert rc.support_items([Row.of(dbcan_candidate("GT31")), Row.of(cupp_group("GH3"))], res) == 2

    def test_p4_keeps_the_role_the_candidate_consensus_class_gives_at_a_bgc_edge(self):
        ko = assigned_ko("K01638", "G1")
        rows = [dbcan_candidate("GT31"), cupp_group("GT31"), *ko, pfam("PF00668", "G2"), core("antiSMASH", "G2")]
        gene = gene_of(run(rows, ["G1", "G2"], tool_runs=WITH_CUPP))
        assert (gene.protein_class, gene.role, gene.level) == ("glycosyltransferase", "tailoring", "E3")
        assert gene.flag_names == {"housekeeping_candidate"}  # no CoreFinder `other`: no P13 flag (T829)
        assert "P4 keeps the role: the class glycosyltransferase gives tailoring at E3" in gene.summary

    def test_the_run_summary_names_the_candidate_sources_and_what_the_consensus_found(self):
        rows = [dbcan_candidate("GT31", "G1"), cupp_group("GT31", "G1"), dbcan_candidate("GH5", "G2")]
        summary = run(rows, ["G1", "G2"], tool_runs=WITH_CUPP).summary["cazy_consensus"]
        assert summary["sources"][0] == {
            "annotator": "dbcan",
            "label": "dbCAN",
            "feature_types": ["cazy_family", "cazy_family_candidate"],
            "family_qualifier": None,
            "candidate_feature_type": "cazy_family_candidate",
        }
        assert summary["genes_with_consensus"] == 1 and summary["families_by_annotators"] == {"dbcan+cupp": 1}
        assert summary["classes_added"] == {"glycosyltransferase": 1} and "only eggNOG-mapper names gives none" in summary["note"]

    SCENARIOS = {
        "a dbCAN candidate and CUPP give the class": (lambda module: gene_of(run([dbcan_candidate("GT31"), cupp_group("GT31")], tool_runs=WITH_CUPP, module=module)).protein_class, "glycosyltransferase"),
        "a candidate alone gives no class": (lambda module: gene_of(run([dbcan_candidate("GT31")], module=module)).protein_class, None),
        "one annotator votes once": (
            lambda module: gene_of(run([dbcan_candidate("GT31", start=10, end=100), dbcan_candidate("GT31", start=150, end=250)], module=module)).protein_class,
            None,
        ),
        "a family row and a candidate of one family are one vote": (
            lambda module: gene_of(run([dbcan_family("GT31"), dbcan_candidate("GT31")], module=module)).summary.count("CAZy family"),
            0,
        ),
        "a candidate never rises above E4": (lambda module: gene_of(run([dbcan_candidate("GT31", level_hint="E3")], module=module)).level, "E4"),
    }

    MUTANTS = {
        "the candidate is no source of dbCAN's vote": (
            "row.feature_type in s.feature_types)",
            "row.feature_type == s.feature_types[0])",
        ),
        "a candidate gives a class alone": (
            "        if self.cazy_consensus and consensus is not None:\n            family = consensus.get(row.evidence_id)\n",
            "        if self.cazy_consensus:\n            family = (consensus or {}).get(row.evidence_id) or (row.feature_id if row.feature_type == \"cazy_family_candidate\" else None)\n",
        ),
        "an annotator's rows are counted, not the annotator (dbCAN twice)": (
            "if len(by_annotator) >= rule.min_annotators",
            "if sum(len(group) for group in by_annotator.values()) >= rule.min_annotators",
        ),
        "the E4 cap is not applied": (
            "        if _rank(cap[\"max\"]) > _rank(level):",
            "        if False:",
        ),
    }

    @pytest.mark.parametrize("mutant", sorted(MUTANTS))
    def test_each_mutant_is_caught(self, mutant, monkeypatch):
        """Each mutant of reconcile.py changes at least one decision the tests above pin."""
        module = mutant_reconcile(monkeypatch, *self.MUTANTS[mutant])
        assert all(scenario(None) == expected for scenario, expected in self.SCENARIOS.values())  # the package passes them all
        try:
            changed = [name for name, (scenario, expected) in self.SCENARIOS.items() if scenario(module) != expected]
        except ValueError as refused:  # T694: a mutant of the caps is also refused when the resources load (decision 80's probe of the Resfams rows), which catches it before any decision
            changed = [str(refused)]
        assert changed, f"the mutant {mutant!r} changed no decision"


class TestP9Dirigent:
    def test_a_degraded_hydrolase_beside_a_multicopper_oxidase_is_flagged(self):
        rows = [pfam("PF12697", "G1"), integrity("PF12697", "degraded", "G1"), pfam("PF00394", "G2")]
        assert gene_of(run(rows), "G1").flag_names == {"dirigent_like_candidate"}
        assert not gene_of(run(rows[:2] + [pfam("PF00067", "G2")]), "G1").flags
        assert not gene_of(run([pfam("PF12697", "G1"), integrity("PF12697", "competent", "G1"), pfam("PF00394", "G2")]), "G1").flags

    def test_the_policy_lists_the_four_hydrolase_models_and_its_version_moved(self):
        """T504: PF00135 (COesterase, the class of T486) is read beside Abhydrolase_1, _3 and _6."""
        res = rc.load_resources()
        assert res.policy("P9")["hydrolase_integrity_pfams"] == ["PF00561", "PF07859", "PF12697", "PF00135"]
        assert tuple(int(part) for part in res.versions["policies"].split(".")) >= (1, 21, 0)  # T504 took 1.21.0

    # The viriditoxin case (spec 4.4, P9): VdtD of Paecilomyces variotii (UniProtKB A0A443HK52, "Inactive carboxylesterase-like
    # protein") is a PF00135 protein with an Asp for the catalytic serine, so T277's carboxylesterase_triad labels its domain
    # degraded; the multicopper oxidase VdtB (the laccase, PF00394) is in its cluster.

    def vdtd(self, status: str = "degraded", partner: str = "PF00394") -> list[AnnotationEvidence]:
        return [pfam("PF00135", "G1", start=24, end=583), integrity("PF00135", status, "G1"), pfam(partner, "G2")]

    def test_a_degraded_pf00135_protein_beside_a_multicopper_oxidase_is_flagged(self):
        result = run(self.vdtd())
        vdtd = gene_of(result, "G1")
        assert (vdtd.protein_class, vdtd.integrity, vdtd.flag_names) == ("alpha_beta_hydrolase", "degraded", {"dirigent_like_candidate"})
        assert "G2" in vdtd.flags[0].reason and "multicopper oxidase" in vdtd.flags[0].reason and "(P9)" in vdtd.flags[0].reason
        # the flag cites the degraded row of the hydrolase and the oxidase's own domain row, and nothing else moves
        assert len(vdtd.flags[0].evidence_ids) == 2 and "PF00135:degraded" in {
            row.feature_id for row in self.vdtd() if row.evidence_id in vdtd.flags[0].evidence_ids
        }
        assert (vdtd.role, vdtd.level) == ("tailoring", "E3")  # a flag, no role or level change
        assert not gene_of(result, "G2").flags

    def test_a_competent_pf00135_protein_or_one_with_no_integrity_row_is_not(self):
        assert not gene_of(run(self.vdtd("competent")), "G1").flags
        for status in ("truncated_model", "not_assessed"):
            assert not gene_of(run(self.vdtd(status)), "G1").flags
        assert not gene_of(run(self.vdtd()[:1] + self.vdtd()[2:]), "G1").flags  # no catalytic_integrity row: nothing to flag

    def test_a_degraded_pf00135_protein_with_no_multicopper_oxidase_in_its_bgc_is_not(self):
        assert not gene_of(run(self.vdtd(partner="PF00067")), "G1").flags  # the partner is a P450
        # the oxidase is a gene of another BGC
        rows = self.vdtd()
        assert not gene_of(run(rows, bgcs={"BGC_A": ["G1"], "BGC_B": ["G2"]}), "G1").flags
        assert gene_of(run(rows, bgcs={"BGC_A": ["G1", "G2"]}), "G1").flag_names == {"dirigent_like_candidate"}

    def test_the_policy_list_decides_and_the_flag_needs_no_particular_lost_site(self):
        """Decision of T504: P9 reads the integrity row's label, whichever essential site it lost (the serine of VdtD, the
        histidine of aacG, the acid of FDB34: the three fungal PF00135 members that read degraded, T486)."""
        policies = (RESOURCES / rc.POLICIES_FILE).read_text()
        assert "[PF00561, PF07859, PF12697, PF00135]" in policies
        t486 = resources_with(policies=policies.replace("[PF00561, PF07859, PF12697, PF00135]", "[PF00561, PF07859, PF12697]"))
        assert not gene_of(run(self.vdtd(), res=t486), "G1").flags  # the state before the card: PF00135 is in no list
        for lost in ("nucleophile", "histidine", "acid"):
            row = ev(
                "catalytic_integrity", "integrity_status", "PF00135:degraded", "G1", heuristic=True,
                qualifiers={"status": "degraded", "lost_essential_sites": [lost], "rule": "carboxylesterase_triad"},
            )
            rows = [pfam("PF00135", "G1", start=24, end=583), row, pfam("PF00394", "G2")]
            assert gene_of(run(rows), "G1").flag_names == {"dirigent_like_candidate"}, lost


class TestP10CoreCalls:
    def test_a_rule_based_core_call_makes_scaffold_biosynthesis(self):
        for miner in ("antiSMASH", "SMIPS", "icsbgc"):
            gene = gene_of(run([core(miner)]))
            assert gene.role == "scaffold_biosynthesis" and not gene.flags and not gene.conflicts

    def test_a_class_of_another_role_contradicts_it_and_nothing_is_overridden_silently(self):
        # a rule-based core call decides over the gene's class
        gene = gene_of(run([core("SMIPS"), pfam("PF00067")]))
        assert gene.role == "scaffold_biosynthesis" and gene.protein_class == "cytochrome_p450"
        assert [c.policy for c in gene.conflicts] == ["P10"] and "which prevails over tailoring from the class" in gene.conflicts[0].note
        # with the switch off, the rule before T830: the class decides and the call is the conflict
        before = gene_of(run([core("SMIPS"), pfam("PF00067")], res=before_t830()))
        assert before.role == "tailoring" and [c.policy for c in before.conflicts] == ["P10"]

    def test_an_adenylate_forming_core_gene_stays_a_scaffold_gene(self):
        """REDULIS_017590 (R. edulis NMJ514, BGC_009): antiSMASH and FunBGCeX call it NRPS-like; its class (AMP-binding, no
        thiolation domain) is the general family and gives other_enzymatic, which took the role while a contradicted call set none."""
        rows = [core("antiSMASH"), self.funbgcex("NRPS-like"), pfam("PF00501")]
        gene = gene_of(run(rows))
        assert (gene.role, gene.protein_class) == ("scaffold_biosynthesis", "adenylate_forming_enzyme")
        assert [c.policy for c in gene.conflicts] == ["P10"]
        assert gene_of(run(rows, res=before_t830())).role == "other_enzymatic"
        # none of the four cases in which a call gives way touches it
        assert gene_of(run(rows, res=p10_without(*P10_PARTS))).role == "scaffold_biosynthesis"

    def test_an_ml_vote_alone_does_not_keep_the_role_against_p4_and_p5_still_precedes_a_core_call(self):
        kos = ko_document(["K00001"])
        rows = [*assigned_ko("K00001"), corefinder("biosynthetic"), pfam("PF00668", "G2")]
        gene = gene_of(run(rows, ["G1", "G2"], res=resources_with(kos=kos)))
        assert gene.role == "housekeeping_likely" and {"housekeeping_candidate", "core_ml_only"} <= gene.flag_names
        assert "Role from P4: a primary-metabolism KEGG ortholog at a BGC edge" in gene.summary
        # with the case off the ML vote keeps the role, and P4 says so
        kept = gene_of(run(rows, ["G1", "G2"], res=resources_with(policies=p10_without_text("ml_vote_yields"), kos=kos)))
        assert kept.role == "scaffold_biosynthesis" and {"housekeeping_candidate", "core_ml_only"} <= kept.flag_names
        assert "P4 keeps the role: a BGC Mining core vote gives scaffold_biosynthesis (P10)" in kept.summary
        assert gene_of(run(rows, ["G1", "G2"], res=resources_with(policies=before_t830_text(), kos=kos))).role == "housekeeping_likely"
        captain = gene_of(run([ev("context_ingest", "starship_captain", "captain:YR1"), core("antiSMASH")]))
        assert captain.role == "starship_machinery"

    def test_an_ml_vote_alone_gives_way_to_a_class_or_a_reference_and_decides_when_nothing_says_otherwise(self):
        """What the two kept genomes showed: CoreFinder's biosynthetic label on a UstYa oxidase, a Zn(II)2Cys6 transcription
        factor and an AMP ligase, each with a class at E3 that names another role."""
        for vote in (corefinder("biosynthetic"), core("f-BGM")):
            gene = gene_of(run([vote, pfam("PF00067")]))
            assert (gene.role, gene.protein_class, gene.level) == ("tailoring", "cytochrome_p450", "E3")
            assert gene.flag_names == {"core_ml_only"} and [c.policy for c in gene.conflicts] == ["P10"]
            assert "would make the gene scaffold_biosynthesis" in gene.conflicts[0].note and "an ML vote with no rule-based call gives way" in gene.conflicts[0].note
            assert "Role from the class" in gene.summary
        # a class of the same role, and no class at all: the vote decides
        assert gene_of(run([core("f-BGM"), pfam("PF00668")])).role == "scaffold_biosynthesis"
        assert gene_of(run([corefinder("biosynthetic")])).role == "scaffold_biosynthesis"
        # a reference confirmed at E1 of another role decides too, whatever its database
        reaction = [{"description": "x", "evidence": ["Knock-out studies"], "tailoring": ["Methylation"]}]
        referenced = gene_of(run([corefinder("biosynthetic"), ref(database="MITE", accession="MITE0000001", mite_reaction=reaction)]))
        assert referenced.role == "tailoring" and [c.policy for c in referenced.conflicts] == ["P10"]
        # with the case off an ML vote prevails over the class, as a rule-based call does
        prevails = gene_of(run([corefinder("biosynthetic"), pfam("PF00067")], res=p10_without("ml_vote_yields")))
        assert prevails.role == "scaffold_biosynthesis" and "which prevails over tailoring from the class" in prevails.conflicts[0].note
        # a rule-based call beside the ML vote is no ML vote alone: it prevails over the class
        assert gene_of(run([core("antiSMASH"), corefinder("biosynthetic"), pfam("PF00067")])).role == "scaffold_biosynthesis"

    def test_the_switches_are_checked_when_the_policies_load(self):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        for key in ("core_call_prevails", "ml_core_vote_prevails", "core_compatible_class_keeps_role", "ml_vote_yields"):
            with pytest.raises(ValueError, match=f"P10 {key} is true or false"):
                resources_with(policies=text.replace(f"    {key}: true\n", f"    {key}: yes please\n"))
        on, _ = P10_PARTS["outranking_reference"]
        # FunBGCs is a reference database of the same searches, and P1 reads no role from it (MIBiG's categories, MITE's reactions and the curated Swiss-Prot entries are the three it reads)
        with pytest.raises(ValueError, match="names a database P1 reads no role from: FunBGCs"):
            resources_with(policies=text.replace(on, on.replace("[MIBiG]", "[MIBiG, FunBGCs]")))
        with pytest.raises(ValueError, match="P10 outranking_reference level is an evidence level"):
            resources_with(policies=text.replace(on, on.replace("level: E1", "level: confirmed")))
        with pytest.raises(ValueError, match="P10 outranking_reference is a table with databases"):
            resources_with(policies=text.replace(on, "      databases: MIBiG\n      level: E1\n"))
        labels, _ = P10_PARTS["no_role_labels"]
        with pytest.raises(ValueError, match="P10 no_role_labels 'CASSIS'"):
            resources_with(policies=text.replace(labels, labels.replace("SMIPS:", "CASSIS:")))
        with pytest.raises(ValueError, match="an ML vote or casts no role vote, not both \\(RiPP PP\\)"):
            resources_with(policies=text.replace(labels, labels + "      FunBGCeX: [RiPP PP]\n"))

    def test_a_core_compatible_class_keeps_its_own_role(self):
        """A family the detectors anchor on that is no scaffold enzyme: a UbiA prenyltransferase SMIPS anchors as DMATS, a polyprenyl
        diphosphate synthase FunBGCeX names PPPS and antiSMASH terpene-precursor ("Compound likely used as a terpene precursor")."""
        ubia = gene_of(run([core("SMIPS"), pfam("PF01040")]))
        assert (ubia.role, ubia.protein_class) == ("tailoring", "ubia_prenyltransferase") and not ubia.conflicts
        assert "names the gene an anchor of its cluster; the class UbiA-family prenyltransferase keeps its role tailoring (P10)" in ubia.summary
        for call in (self.funbgcex("PPPS"), ev("antismash_harvest", "miner_core_call", "antiSMASH:terpene-precursor", "G1", level_hint="E3"), corefinder("biosynthetic")):
            synthase = gene_of(run([call, pfam("PF00348")]))
            assert (synthase.role, synthase.protein_class) == ("precursor_biosynthesis", "polyprenyl_diphosphate_synthase") and not synthase.conflicts
        # with the case off the call gives the role, with no conflict
        gene = gene_of(run([core("SMIPS"), pfam("PF01040")], res=p10_without("core_compatible_class_keeps_role")))
        assert gene.role == "scaffold_biosynthesis" and gene.protein_class == "ubia_prenyltransferase" and not gene.conflicts
        # a class that is not core_compatible gives way to the call (an NRPS-like enzyme against the adenylate-forming class)
        assert gene_of(run([core("antiSMASH"), pfam("PF00501")])).role == "scaffold_biosynthesis"

    def test_a_fatty_acid_synthase_subunit_is_no_polyketide_synthase(self):
        """The alpha subunit of the fungal type I fatty acid synthase carries a ketosynthase domain, which the polyketide-synthase class matches and the detectors anchor on. The class
        listed before it reads the domains only the two subunits carry: the gene is an enzyme of no stated pathway role, whatever calls it a core gene."""
        fatty = rc.load_resources().klass("fatty_acid_synthase")
        ids = [k.id for k in rc.load_resources().classes]
        assert ids.index("fatty_acid_synthase") + 1 == ids.index("polyketide_synthase")
        assert (fatty.role, fatty.product_name, fatty.core_compatible, fatty.enzyme) == ("other_enzymatic", None, True, True)
        ketosynthase = [pfam("PF00109"), pfam("PF02801", start=210, end=330)]
        alpha = [*ketosynthase, pfam("PF18325", start=340, end=400), pfam("PF18314", start=410, end=480)]
        beta = [pfam("PF08354"), pfam("PF17828", start=210, end=300), pfam("PF17951", start=310, end=400), pfam("PF22235", start=410, end=500)]
        for rows in (alpha, beta):
            gene = gene_of(run(rows))
            assert (gene.role, gene.protein_class, gene.level) == ("other_enzymatic", "fatty_acid_synthase", "E3") and not gene.conflicts
        assert "Other classes in its evidence: type I polyketide synthase." in gene_of(run(alpha)).summary
        # a detector's core call, rule-based or ML, leaves the role and records no conflict (P10 core_compatible_class_keeps_role)
        for call in (core("SMIPS"), core("antiSMASH"), corefinder("biosynthetic")):
            gene = gene_of(run([call, *alpha]))
            assert (gene.role, gene.protein_class) == ("other_enzymatic", "fatty_acid_synthase") and not gene.conflicts
            assert "the class fungal type I fatty acid synthase subunit keeps its role other_enzymatic (P10)" in gene.summary
        # each of the six domains is enough, and without one a ketosynthase is the polyketide synthase it was
        for domain in ("PF18325", "PF18314", "PF08354", "PF17828", "PF17951", "PF22235"):
            assert gene_of(run([*ketosynthase, pfam(domain, start=340, end=400)])).protein_class == "fatty_acid_synthase", domain
        plain = gene_of(run([core("SMIPS"), *ketosynthase]))
        assert (plain.role, plain.protein_class) == ("scaffold_biosynthesis", "polyketide_synthase")

    def test_a_label_that_asks_for_no_scaffold_domain_casts_no_role_vote(self):
        """SMIPS's trans-AT (one acyltransferase-superfamily domain, which the patatin-like phospholipases carry) and PKS-like* (two
        PKS-type domains, no ketosynthase asked)."""
        p10 = rc.load_resources().policy("P10")
        assert p10["no_role_labels"] == {"SMIPS": ["trans-AT", "PKS-like*"]}
        assert [rc.core_call_gives_no_role(i, p10) for i in ("SMIPS:trans-AT", "SMIPS:PKS-like*", "SMIPS:PKS-like", "SMIPS:PKS", "antiSMASH:trans-AT")] == [True, True, False, False, False]
        assert rc.core_call_kind("SMIPS:trans-AT", p10) == "rule_based"  # still a rule-based miner's call: the gene is its anchor
        for label in ("trans-AT", "PKS-like*"):
            alone = gene_of(run([smips_call(label)]))
            assert alone.role == "unknown_conserved" and not alone.conflicts and not alone.flags
            assert f"The core call SMIPS:{label} casts no role vote" in alone.summary
            classed = gene_of(run([smips_call(label), pfam("PF00067")]))
            assert classed.role == "tailoring" and not classed.conflicts
        # the label beside a label that names a scaffold enzyme: that one decides, and the vote names it alone
        both = gene_of(run([smips_call("trans-AT"), smips_call("PKS")]))
        assert both.role == "scaffold_biosynthesis" and "Role from the core call SMIPS:PKS." in both.summary
        # an ML vote on the gene is not an ML vote alone (a rule-based detector called the gene), and CoreFinder's other label still flags
        assert gene_of(run([smips_call("trans-AT"), corefinder("biosynthetic")])).role == "unknown_conserved"
        assert gene_of(run([smips_call("trans-AT"), corefinder("other")])).flag_names == {"core_disagreement"}
        # with the case off the call makes a scaffold gene, as every rule-based call
        assert gene_of(run([smips_call("trans-AT")], res=p10_without("no_role_labels"))).role == "scaffold_biosynthesis"

    def test_a_gene_whose_call_casts_no_role_vote_stays_the_detector_s_anchor(self):
        """P4 reads no KO of a gene a miner calls a core gene, and such a gene is no edge gene: a no-role label changes neither."""
        res = resources_with(kos=ko_document(["K00001"]))
        gene = gene_of(run([*assigned_ko("K00001"), smips_call("trans-AT"), pfam("PF00668", "G2")], ["G1", "G2"], res=res))
        assert gene.role != "housekeeping_likely" and "housekeeping_candidate" not in gene.flag_names

    def test_corefinder_and_f_bgm_are_votes(self):
        assert gene_of(run([core("antiSMASH"), corefinder("other")])).flag_names == {"core_disagreement"}
        agree = gene_of(run([core("antiSMASH"), corefinder("biosynthetic")]))
        assert not agree.flags and "agrees with the core call" in agree.summary
        assert gene_of(run([core("f-BGM"), pfam("PF00668")])).flag_names == {"core_ml_only"}

    # Decision 42 (the user, 2026-10-21; card T354, option D): FunBGCeX's per-gene core calls (T327) count by class. The
    # classes FunBGCeX names from its own core-enzyme profiles and domain rules are rule-based calls, as antiSMASH's,
    # SMIPS's and icsbgc's; its RiPP precursor peptide, "RiPP PP", named by a signal-peptide model and a repeat search,
    # is an ML vote, as f-BGM's.

    @staticmethod
    def funbgcex(label: str, gene: str = "G1") -> AnnotationEvidence:
        """A FunBGCeX core call as ``context_ingest`` writes it (T327): ``FunBGCeX:<class>`` at the annotator's own hint."""
        return ev("context_ingest", "miner_core_call", f"{ci.FUNBGCEX}:{label}", gene, level_hint=ci.core_call_level(ci.FUNBGCEX, label))

    @staticmethod
    def policies_with(rule_based: str, ml: str, ml_labels: str | None) -> str:
        """The package's policies with P10's three miner entries replaced (``ml_labels`` left out when ``None``)."""
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        start, end = text.index("    rule_based_miners:"), text.index("    corefinder_feature_type:")
        entries = f"    rule_based_miners: {rule_based}\n    ml_miners: {ml}\n"
        return text[:start] + entries + (f"    ml_labels: {ml_labels}\n" if ml_labels is not None else "") + text[end:]

    #: The four options of card T354, as P10's entries (rule_based_miners, ml_miners, ml_labels).
    OPTIONS = {
        "A": ("[antiSMASH, SMIPS, icsbgc]", "[f-BGM]", None),
        "B": ("[antiSMASH, SMIPS, icsbgc, FunBGCeX]", "[f-BGM]", None),
        "C": ("[antiSMASH, SMIPS, icsbgc]", "[f-BGM, FunBGCeX]", None),
        "D": ("[antiSMASH, SMIPS, icsbgc, FunBGCeX]", "[f-BGM]", "{FunBGCeX: [RiPP PP]}"),
    }

    def test_funbgcex_s_profile_classes_are_rule_based_calls_and_its_ripp_precursor_an_ml_vote(self):
        """Option D, the package's policies: the two NC_007199.1 genes card T354 measured, AFUA_6G06710 (FunBGCeX ``TC
        (SHC/OSC)`` alone, CoreFinder ``other``) and AFUA_6G00690 (``RiPP PP`` alone, CoreFinder ``other``)."""
        p10 = rc.load_resources().policy("P10")
        assert (p10["rule_based_miners"], p10["ml_miners"], p10["ml_labels"]) == (
            ["antiSMASH", "SMIPS", "icsbgc", "FunBGCeX"],
            ["f-BGM"],
            {"FunBGCeX": ["RiPP PP"]},
        )
        shc = gene_of(run([self.funbgcex("TC (SHC/OSC)"), corefinder("other")]))
        assert (shc.role, shc.level, shc.flag_names, shc.conflicts) == ("scaffold_biosynthesis", "E3", {"core_disagreement"}, [])
        assert "the core call FunBGCeX:TC (SHC/OSC)" in shc.summary
        ripp = gene_of(run([self.funbgcex("RiPP PP"), corefinder("other")]))
        assert (ripp.role, ripp.level, ripp.flag_names) == ("scaffold_biosynthesis", "E4", {"core_ml_only"})  # T830: an ML core vote gives the role
        assert ripp.flags[0].evidence_ids == sorted(r.evidence_id for r in [self.funbgcex("RiPP PP")])
        # a profile class of FunBGCeX is a rule-based call like antiSMASH's: alone it makes the gene a scaffold gene, and
        # a class of another role contradicts it (P10 conflict, nothing overridden)
        assert gene_of(run([self.funbgcex("NRPS")])).role == "scaffold_biosynthesis"
        contradicted = gene_of(run([self.funbgcex("NRPS"), pfam("PF00067")]))
        assert contradicted.role == "scaffold_biosynthesis" and [c.policy for c in contradicted.conflicts] == ["P10"]  # T830
        # the RiPP precursor vote beside a rule-based call (FunBGCeX's own or antiSMASH's) is support, no flag
        assert not gene_of(run([self.funbgcex("NRPS"), self.funbgcex("RiPP PP")])).flags
        assert not gene_of(run([core("antiSMASH"), self.funbgcex("RiPP PP")])).flags
        agree = gene_of(run([self.funbgcex("RiPP PP"), corefinder("biosynthetic")]))
        assert agree.flag_names == {"core_ml_only"} and agree.role == "scaffold_biosynthesis"  # T830

    @pytest.mark.parametrize(
        "option, shc, ripp",
        [
            ("A", ("unknown_conserved", set()), ("unknown_conserved", set())),
            ("B", ("scaffold_biosynthesis", {"core_disagreement"}), ("unknown_conserved", {"core_disagreement"})),
            ("C", ("unknown_conserved", {"core_ml_only"}), ("unknown_conserved", {"core_ml_only"})),
            ("D", ("scaffold_biosynthesis", {"core_disagreement"}), ("unknown_conserved", {"core_ml_only"})),
        ],
    )
    def test_the_four_options_of_card_t354_as_measured(self, option, shc, ripp):
        """Each option as P10 data gives what card T354 measured on NC_007199.1, under the rule of T354 (T830's switches
        off); D is the package's miner lists."""
        text = self.policies_with(*self.OPTIONS[option]).replace("    core_call_prevails: true\n", "    core_call_prevails: false\n").replace(
            "    ml_core_vote_prevails: true\n", "    ml_core_vote_prevails: false\n"
        )
        res = resources_with(policies=text)
        for label, expected in (("TC (SHC/OSC)", shc), ("RiPP PP", ripp)):
            gene = gene_of(run([self.funbgcex(label), corefinder("other")], res=res))
            assert (gene.role, set(gene.flag_names)) == expected, (option, label)
        if option == "D":
            package = rc.load_resources().policy("P10")
            assert {k: res.policy("P10")[k] for k in ("rule_based_miners", "ml_miners", "ml_labels")} == {
                k: package[k] for k in ("rule_based_miners", "ml_miners", "ml_labels")
            }

    def test_core_call_kind_reads_the_miner_and_for_a_rule_based_miner_the_label(self):
        p10 = rc.load_resources().policy("P10")
        kinds = {
            feature_id: rc.core_call_kind(feature_id, p10)
            for feature_id in (
                "antiSMASH:T1PKS",
                "SMIPS:NRPS",
                "icsbgc:Isocyanide",
                "FunBGCeX:TC (SHC/OSC)",
                "FunBGCeX:chimeric TS",
                "FunBGCeX:RiPP PP",
                "FunBGCeX:RiPP",  # a label is matched whole, as FunBGCeX writes it
                "FunBGCeX:ripp pp",
                "f-BGM:NRPS",
                "f-BGM:RiPP PP",
                "CoreFinder:biosynthetic",  # no miner of P10: no vote, no flag
                "RiPP PP",
            )
        }
        assert kinds == {
            "antiSMASH:T1PKS": "rule_based",
            "SMIPS:NRPS": "rule_based",
            "icsbgc:Isocyanide": "rule_based",
            "FunBGCeX:TC (SHC/OSC)": "rule_based",
            "FunBGCeX:chimeric TS": "rule_based",
            "FunBGCeX:RiPP PP": "ml",
            "FunBGCeX:RiPP": "rule_based",
            "FunBGCeX:ripp pp": "rule_based",
            "f-BGM:NRPS": "ml",
            "f-BGM:RiPP PP": "ml",
            "CoreFinder:biosynthetic": None,
            "RiPP PP": None,
        }

    def test_a_mutant_that_reads_the_miner_alone_is_caught(self, monkeypatch):
        """T279's reading (the feature id's miner only, ``ml_labels`` ignored) makes the RiPP precursor a rule-based call:
        option B's flags, which the option D test above refuses."""

        def miner_only(feature_id: str, p10):
            miner = feature_id.split(":", 1)[0]
            return "ml" if miner in p10["ml_miners"] else "rule_based" if miner in p10["rule_based_miners"] else None

        rows = [self.funbgcex("RiPP PP"), corefinder("other")]
        assert gene_of(run(rows)).flag_names == {"core_ml_only"}
        monkeypatch.setattr(rc, "core_call_kind", miner_only)
        assert gene_of(run(rows)).flag_names == {"core_disagreement"}

    def test_the_split_is_the_one_the_annotators_hint_and_names_every_miner_they_ingest(self):
        """A rule-based call is hinted E3 and an ML vote E4 by the annotator that writes it (spec §5, §13 item 1;
        ``context_ingest.LEVELS``), so P10 and the hints cannot drift apart; every miner whose core calls BGC Annotate
        ingests (``context_ingest``'s, antiSMASH's and SMIPS's) is one of P10's."""
        p10 = rc.load_resources().policy("P10")
        hinted = {key.split(":", 1)[1]: level for key, level in ci.LEVELS.items() if key.startswith("miner_core_call:")}
        assert hinted == {"f-BGM": "E4", "icsbgc": "E3", "FunBGCeX": "E3", "FunBGCeX:RiPP PP": "E4"}
        for name, level in hinted.items():
            feature_id = name if ":" in name else f"{name}:a class"
            assert rc.core_call_kind(feature_id, p10) == {"E3": "rule_based", "E4": "ml"}[level], name
        assert p10["ml_labels"] == {ci.FUNBGCEX: [ci.FUNBGCEX_RIPP_PRECURSOR]}
        from funsuite_bgc_np.bgc_annotate.interproscan_ingest import SMIPS_TOOL

        # antismash_harvest writes antiSMASH's as antiSMASH:<rule>, interproscan_ingest SMIPS's as SMIPS:<anchor type>
        ingested = {*ci.CORE_CALL_READERS, "antiSMASH", SMIPS_TOOL}
        assert {*p10["rule_based_miners"], *p10["ml_miners"]} == ingested


class TestP11Unconfirmed:
    def test_the_unconfirmed_library_counts_at_most_e4(self):
        row = Row(evidence_id="d" * 20, annotator="fsm", tool="hmmer", feature_type="fsm_family", feature_id="FSM1", feature_label=None, evidence_class="sequence_model_match", level_hint="E3")
        assert rc.row_level(row, rc.load_resources(), rc.thresholds()) == ("E4", ["P11"])


    def test_the_exception_names_the_tools_whose_signal_peptide_rows_open_it(self):
        """T488 (comparison row C20): the exception was "a signal_peptide row" of any tool. The policy now says whose: SignalP 6,
        then DeepTMHMM2 or Phobius only when SignalP did not run. Nothing applies it yet (T283 and T291 build the exception)."""
        from funsuite_bgc_np.bgc_annotate.localization import MEMBER_SOURCES, SIGNAL_PEPTIDE

        p11 = rc.load_resources().policy("P11")
        assert p11["exception_gene_feature_type"] == SIGNAL_PEPTIDE
        assert p11["exception_gene_sources"] == [
            {"tool": "SignalP"},
            {"tool": "DeepTMHMM2", "only_when_not_run": ["SignalP"]},
            {"tool": "Phobius", "only_when_not_run": ["SignalP"]},
        ]
        # each tool is one the localization annotator writes a signal_peptide row for, by the name on its rows
        writes = {
            source.tool
            for source in MEMBER_SOURCES
            if SIGNAL_PEPTIDE in {*source.feature_types.values(), *([source.accession_prefix[1]] if source.accession_prefix else [])}
        }
        assert {entry["tool"] for entry in p11["exception_gene_sources"]} == writes == {"SignalP", "DeepTMHMM2", "Phobius"}
        assert "exception_gene_sources" in p11["rule"]


class TestP12TranscriptionFactors:
    def test_regulation_needs_a_tf_call_or_a_known_ortholog_and_is_never_e2(self):
        tf = ev("transcription_factors", "tf_candidate", "tf", heuristic=True)
        family = ev("transcription_factors", "tf_dbd_family", "IPR001138", heuristic=True)
        gene = gene_of(run([tf, family, pfam("PF00172")]))
        assert (gene.role, gene.level, gene.protein_class, gene.subclass) == ("regulation", "E3", "transcription_factor", "IPR001138")
        ortholog = ev("transcription_factors", "tf_known_ortholog", "UniProt:Q4WMK0", identity=1.0, q_coverage=1.0, t_coverage=1.0)
        assert gene_of(run([ortholog])).role == "regulation" and gene_of(run([ortholog])).level == "E3"
        coregulator = ev("transcription_factors", "tf_candidate", "tf_coregulator", level_hint="E4", heuristic=True)
        assert gene_of(run([coregulator])).role == "unknown_conserved"

    def test_the_family_label_prefers_a_domain_or_family_row_to_a_homologous_superfamily_row(self):
        """T779 (the user, 2026-11-11): the class's subclass is the longest feature id of its tf_dbd_family rows, so a bZIP protein with cd14688
        took the longer superfamily IPR046347 for its label; the superfamily rows (``homologous_superfamily_only``) now give it only when no
        domain or family row does, and the longest id still decides within each kind."""
        candidate = ev("transcription_factors", "tf_candidate", "tf", heuristic=True)
        domain = ev("transcription_factors", "tf_dbd_family", "cd14688", heuristic=True)
        superfamily = ev("transcription_factors", "tf_dbd_family", "IPR046347", heuristic=True, qualifiers={"homologous_superfamily_only": True})
        longer_domain = ev("transcription_factors", "tf_dbd_family", "IPR001138", heuristic=True)
        assert gene_of(run([candidate, domain, superfamily])).subclass == "cd14688"
        assert gene_of(run([candidate, superfamily])).subclass == "IPR046347"  # a preference, not a filter
        assert gene_of(run([candidate, domain, longer_domain, superfamily])).subclass == "IPR001138"  # the longest id within the kind
        text = (RESOURCES / rc.CLASS_MAP_FILE).read_text()
        line = "    subclass_prefer: {homologous_superfamily_only: [null]}  # a domain or family entry of the list before a homologous superfamily\n"
        assert line in text
        without = resources_with(class_map=text.replace(line, ""))  # the mutant: the old rule
        assert gene_of(run([candidate, domain, superfamily], res=without)).subclass == "IPR046347"
        # a class map that asks for a preference without a subclass_from type is refused
        with pytest.raises(rc.ReconciliationResourceError, match="subclass_prefer is a table"):
            resources_with(class_map=text.replace("    subclass_from: tf_dbd_family\n" + line, "    subclass_prefer: {homologous_superfamily_only: [null]}\n"))

    def test_a_reference_s_regulation_category_alone_is_no_regulation(self):
        gene = gene_of(run([pfam("PF04082"), ref(database="MIBiG", accession="BGC1:T", category=["Regulation"])]))
        assert gene.role == "other_cellular" and "(P12)" in gene.summary  # T826 step 4d: the reference is E1 and the protein is no enzyme; still no regulation


# --------------------------------------------------------------------------- P10: a scaffold class that is a tailoring enzyme in another kind of cluster

AMBIGUOUS = "core_or_tailoring_ambiguous"
DMATS = "PF11991"


def dmats(gene: str = "G1", *, called: bool = True) -> list[AnnotationEvidence]:
    """A prenyltransferase of the DMATS family, with or without the detectors' core call."""
    return [pfam(DMATS, gene), *([core("antiSMASH", gene), core("SMIPS", gene)] if called else [])]


def nrps(gene: str = "G2") -> list[AnnotationEvidence]:
    return [pfam("PF00668", gene), pfam("PF00501", gene, start=300, end=700), core("antiSMASH", gene)]


def flag_names(gene) -> list[str]:
    return [flag.flag for flag in gene.flags]


def core_or_tailoring_off() -> rc.Resources:
    text = (RESOURCES / rc.POLICIES_FILE).read_text()
    assert text.count("      classes: [dmats_prenyltransferase]\n") == 1
    return resources_with(policies=text.replace("      classes: [dmats_prenyltransferase]\n", "      classes: []\n"))


class TestP10CoreOrTailoring:
    """A DMATS-type prenyltransferase is the scaffold enzyme of an ergot-alkaloid cluster and a tailoring enzyme where it prenylates the product of another scaffold enzyme.
    The family does not tell which: the gene keeps the role and carries a review flag where its cluster holds a scaffold gene of another scaffold class."""

    def test_beside_a_scaffold_gene_of_another_class_the_gene_keeps_its_role_and_carries_the_flag(self):
        rows = [*dmats(), *nrps()]
        result = run(rows)
        gene, partner = gene_of(result), gene_of(result, "G2")
        assert (gene.role, gene.protein_class, gene.level) == ("scaffold_biosynthesis", "dmats_prenyltransferase", "E3")
        (flag,) = [flag for flag in gene.flags if flag.flag == AMBIGUOUS]
        assert flag.reason == (
            "a dimethylallyl tryptophan synthase-type prenyltransferase is the scaffold enzyme of some clusters and a tailoring enzyme of others: "
            "its BGC also holds the scaffold gene G2 (nonribosomal peptide synthetase), and no characterized reference gives this gene its role (P10)"
        )
        # the rows behind it: the gene's own family and core call, and the partner's family
        ids = {row.locus_tag: row.evidence_id for row in rows if row.feature_type == "domain" and row.feature_id in (DMATS, "PF00668")}
        assert {ids["G1"], ids["G2"]} <= set(flag.evidence_ids) <= set(gene.evidence_ids)
        assert f"Flags: {AMBIGUOUS}." in gene.summary
        # the partner is no gene of a listed class: it carries no flag
        assert partner.role == "scaffold_biosynthesis" and AMBIGUOUS not in flag_names(partner)

    @pytest.mark.parametrize(
        ("partner", "label"),
        [
            ([pfam("PF00109", "G2"), core("antiSMASH", "G2")], "type I polyketide synthase"),
            ([pfam("PF03936", "G2")], "terpene cyclase"),  # the partner's class alone gives it the role: no detector need call it
        ],
    )
    def test_a_polyketide_synthase_or_a_terpene_cyclase_is_a_partner_too(self, partner, label):
        gene = gene_of(run([*dmats(), *partner]))
        (flag,) = [flag for flag in gene.flags if flag.flag == AMBIGUOUS]
        assert f"the scaffold gene G2 ({label})" in flag.reason

    def test_the_class_alone_is_enough_and_every_partner_is_named_once(self):
        """No detector called the prenyltransferase: its class gives the role, and the question is the same. A gene two BGCs list with one partner names it once."""
        rows = [*dmats(called=False), *nrps(), pfam("PF00109", "G3"), core("antiSMASH", "G3")]
        gene = gene_of(run(rows, ["G1", "G2", "G3"], bgcs={"BGC_A": ["G1", "G2"], "BGC_B": ["G2", "G1", "G3"]}))
        (flag,) = [flag for flag in gene.flags if flag.flag == AMBIGUOUS]
        assert gene.role == "scaffold_biosynthesis"
        assert "the scaffold gene G2 (nonribosomal peptide synthetase), G3 (type I polyketide synthase), and" in flag.reason

    @pytest.mark.parametrize(
        "others",
        [
            [pfam("PF00067", "G2")],  # a P450: a tailoring gene is no partner
            [pfam(DMATS, "G2"), core("antiSMASH", "G2")],  # a second DMATS gene: the same class asks the same question, it does not answer it
            [core("antiSMASH", "G2"), pfam("PF00498", "G2")],  # a detector's anchor with no class: nothing says which enzyme it is
            [core("SMIPS", "G2"), pfam("PF01040", "G2")],  # a UbiA prenyltransferase a detector anchors on keeps its tailoring role (core_compatible)
        ],
    )
    def test_no_scaffold_gene_of_another_scaffold_class_no_flag(self, others):
        result = run([*dmats(), *others])
        assert gene_of(result).role == "scaffold_biosynthesis" and AMBIGUOUS not in flag_names(gene_of(result))
        assert AMBIGUOUS not in flag_names(gene_of(result, "G2"))

    def test_the_partner_must_share_a_cluster_with_the_gene(self):
        rows = [*dmats(), *nrps()]
        apart = run(rows, ["G1", "G2"], bgcs={"BGC_A": ["G1"], "BGC_B": ["G2"]})
        assert AMBIGUOUS not in flag_names(gene_of(apart))
        outside = run(rows, ["G1", "G2"], bgcs={"BGC_B": ["G2"]})  # the prenyltransferase lies in no cluster
        assert gene_of(outside).bgc_ids == [] and AMBIGUOUS not in flag_names(gene_of(outside))

    def test_a_characterized_reference_that_gives_the_gene_its_role_settles_it(self):
        # the hexadehydroastechrome case: MIBiG files the prenyltransferase as Tailoring with evidence, the reference decides over the call, and nothing is left to ask
        tailoring = gene_of(run([*dmats(), *nrps(), ref(database="MIBiG", accession="BGC0000372:E", category=["Tailoring"])]))
        assert tailoring.role == "tailoring" and [c.policy for c in tailoring.conflicts] == ["P1", "P10"] and AMBIGUOUS not in flag_names(tailoring)
        # a reference that MIBiG files as a scaffold gene agrees with the call: the role was shown for a homolog
        scaffold = gene_of(run([*dmats(), *nrps(), ref(database="MIBiG", accession="BGC0000001:D", category=["Scaffold biosynthesis"])]))
        assert scaffold.role == "scaffold_biosynthesis" and scaffold.level == "E1" and AMBIGUOUS not in flag_names(scaffold)
        # a characterized reference that states no function in a pathway gives the level and no role: the question stays
        plain = gene_of(run([*dmats(), *nrps(), ref()]))
        assert plain.role == "scaffold_biosynthesis" and plain.level == "E1" and AMBIGUOUS in flag_names(plain)
        # a reference whose role does not decide (MITE's reading of a reaction never outranks a call) leaves the role the detectors gave, and the flag
        mite = [{"reaction_class": "Prenylation", "tailoring": ["Prenylation"]}]
        outvoted = gene_of(run([*dmats(), *nrps(), ref(database="MITE", accession="MITE0000001", mite_reaction=mite)]))
        assert outvoted.role == "scaffold_biosynthesis" and AMBIGUOUS in flag_names(outvoted)

    def test_the_flag_changes_no_role_class_level_or_name(self):
        rows = [*dmats(), *nrps(), pfam("PF00067", "G3")]
        on, off = run(rows), run(rows, res=core_or_tailoring_off())
        for tag in ("G1", "G2", "G3"):
            a, b = gene_of(on, tag).model_dump(), gene_of(off, tag).model_dump()
            changed = sorted(key for key in a if a[key] != b[key])
            assert changed == (["evidence_ids", "flags", "summary"] if tag == "G1" else []), (tag, changed)
        assert AMBIGUOUS not in flag_names(gene_of(off))
        assert gene_of(on).summary.replace(f", {AMBIGUOUS}", "").replace(f" Flags: {AMBIGUOUS}.", "") == gene_of(off).summary

    def test_the_block_is_checked_when_the_policies_load(self):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        block = "    core_or_tailoring:\n      flag: core_or_tailoring_ambiguous\n      classes: [dmats_prenyltransferase]\n"
        assert text.count(block) == 1
        with pytest.raises(ValueError, match="P10 core_or_tailoring is a table with flag and classes"):
            resources_with(policies=text.replace(block, ""))
        with pytest.raises(ValueError, match="P10 core_or_tailoring is a table with flag and classes"):
            resources_with(policies=text.replace(block, block.replace("[dmats_prenyltransferase]", "dmats_prenyltransferase")))
        with pytest.raises(ValueError, match="P10 core_or_tailoring flag is no flag of the vocabulary"):
            resources_with(policies=text.replace(block, block.replace("flag: core_or_tailoring_ambiguous", "flag: ambiguous")))
        # the flag is for a gene that keeps the scaffold role: a class of another role, or no class of the map, is refused
        for wrong in ("ubia_prenyltransferase", "no_such_class"):
            with pytest.raises(ValueError, match=f"P10 core_or_tailoring '{wrong}': a class of the class map whose role is scaffold_biosynthesis"):
                resources_with(policies=text.replace(block, block.replace("[dmats_prenyltransferase]", f"[{wrong}]")))
        assert rc.load_resources().policy("P10")["core_or_tailoring"] == {"flag": AMBIGUOUS, "classes": ["dmats_prenyltransferase"]}


# --------------------------------------------------------------------------- T484: review flags, no level change

ZN2CYS6_PATTERN = "C-X2-C-X6-C-X5-12-C-X2-C-X6-8-C"


def tf_call(
    gene: str = "G1",
    *,
    basis: str | None = "dbd",
    families: tuple[str, ...] = ("IPR001138",),
    zn2cys6_only: bool | None = None,
    **extra: Any,
) -> list[AnnotationEvidence]:
    """The ``transcription_factors`` rows of a protein with a ``tf`` call as T484 writes them: the candidate (with ``tf_basis``,
    ``dbd_detected`` and, for a protein with a real DNA-binding family, ``zn2cys6_only_dbd``) and one family row each."""
    qualifiers: dict[str, Any] = {"dbd_families": list(families), **extra}
    if basis is not None:
        qualifiers.update(tf_basis=basis, dbd_detected=basis not in ("tf_specific_non_dbd",))
    if zn2cys6_only is not None:
        qualifiers["zn2cys6_only_dbd"] = zn2cys6_only
    return [
        ev("transcription_factors", "tf_candidate", "tf", gene, heuristic=True, qualifiers=qualifiers),
        *(ev("transcription_factors", "tf_dbd_family", family, gene, heuristic=True) for family in families),
    ]


def zn2cys6_subtype(gene: str = "G1", *, canonical: bool = True, with_mhr: bool = False) -> AnnotationEvidence:
    suffix = "fungal_specific_domain" if with_mhr else "no_fungal_specific_domain"
    return ev(
        "transcription_factors",
        "tf_subtype",
        f"Zn2Cys6:N-terminal:{suffix}",
        gene,
        level_hint="E4",
        heuristic=True,
        qualifiers={
            "cysteine_spacing": {"pattern": ZN2CYS6_PATTERN, "canonical": canonical, "motifs": []},
            "fungal_specific_domain": [{"signature": "Pfam:PF04082"}] if with_mhr else [],
        },
    )


def mhr_only(gene: str = "G1") -> list[AnnotationEvidence]:
    return tf_call(gene, basis="tf_specific_non_dbd", families=("PF04082",))


def zn2cys6_gene(gene: str, *, with_mhr: bool = False) -> list[AnnotationEvidence]:
    return [*tf_call(gene, zn2cys6_only=True), zn2cys6_subtype(gene, with_mhr=with_mhr)]


class TestP12ReviewFlags:
    """T484 (decision 58 U7, comparison rows B23 and B27): review flags on a TF call; they change no role, level or class."""

    def test_a_tf_call_that_rests_on_the_fungal_specific_domain_alone_is_flagged_and_keeps_its_level(self):
        rows = mhr_only()
        gene = gene_of(run(rows))
        assert (gene.role, gene.level, gene.protein_class, gene.subclass) == ("regulation", "E3", "transcription_factor", "PF04082")
        (flag,) = gene.flags
        assert flag.flag == "tf_without_dbd_check_gene_model"
        assert flag.evidence_ids == sorted(row.evidence_id for row in rows)
        assert "fungal-specific TF domain PF04082 alone" in flag.reason and "check the gene model" in flag.reason
        assert "Flags: tf_without_dbd_check_gene_model." in gene.summary
        assert {row.evidence_id for row in rows} <= set(gene.evidence_ids)

    def test_nothing_changes_but_the_flag(self):
        flagged = gene_of(run(mhr_only()))
        plain = gene_of(run(tf_call(basis="dbd", families=("PF04082",))))  # the same rows, the basis not MHR-only
        for field in ("role", "level", "protein_class", "subclass", "integrity", "reaction_class", "ec", "conflicts"):
            assert getattr(flagged, field) == getattr(plain, field), field
        assert not plain.flags and flagged.flag_names == {"tf_without_dbd_check_gene_model"}

    @pytest.mark.parametrize("basis", ["dbd", "homologous_superfamily", None])
    def test_a_dna_binding_basis_or_a_report_that_records_none_is_not_flagged(self, basis):
        assert not gene_of(run(tf_call(basis=basis, families=("IPR001138",)))).flags

    def test_the_known_ortholog_does_not_hide_the_missing_domain(self):
        ortholog = ev("transcription_factors", "tf_known_ortholog", "UniProt:Q4WMK0", identity=1.0, q_coverage=1.0, t_coverage=1.0)
        assert gene_of(run([*mhr_only(), ortholog])).flag_names == {"tf_without_dbd_check_gene_model"}

    def test_the_flag_is_in_the_run_summary_count(self):
        result = run([*mhr_only("G1"), *zn2cys6_gene("G2")])
        assert result.summary["flags"]["tf_without_dbd_check_gene_model"] == 1 and result.summary["flags"]["possible_split_tf"] == 0

    # -- possible_split_tf

    def test_an_adjacent_same_strand_zn2cys6_gene_without_a_fungal_specific_domain_marks_a_possible_split(self):
        """The R. edulis pair REDUTMP_056730 (Zn2Cys6, no MHR) / 056740 (MHR only) as synthetic genes."""
        rows = [*zn2cys6_gene("G1"), *mhr_only("G2")]
        result = run(rows, ["G1", "G2"], strands={"G1": 1, "G2": 1})
        gene = gene_of(result, "G2")
        assert gene.flag_names == {"tf_without_dbd_check_gene_model", "possible_split_tf"}
        flag = next(f for f in gene.flags if f.flag == "possible_split_tf")
        assert "the preceding gene G1" in flag.reason and BGC not in flag.reason and "may be one gene split" in flag.reason  # the words name the neighbouring gene, not a BGC (T823)
        subtype = next(r for r in rows if r.feature_type == "tf_subtype")
        assert subtype.evidence_id in flag.evidence_ids
        assert (gene.role, gene.level) == ("regulation", "E3")
        # the Zn2Cys6 gene itself is not flagged, and its call is unchanged
        neighbour = gene_of(result, "G1")
        assert not neighbour.flags and (neighbour.role, neighbour.level) == ("regulation", "E3")

    def test_a_gene_outside_every_bgc_reads_its_neighbour_on_the_sequence(self):
        """T823, D2: on a Gene Prediction input the neighbour is the sequence's, in a BGC or not (a Starship no detector called has no BGC at all)."""
        def split(places, *, bgcs=None, step_0=True):
            rows = [*zn2cys6_gene("G1"), *mhr_only("G2")]
            by_key: dict[str, list[AnnotationEvidence]] = {}
            for row in rows:
                by_key.setdefault(str(row.seq_key), []).append(row)
            member_of = {tag: tuple(b for b, tags in (bgcs or {}).items() if tag in tags) for tag in places}
            genes = [GeneInput(tag, None, member_of[tag], key(tag), None, strand=1, scaffold=where[0], start=where[1], end=where[2]) for tag, where in places.items()]
            result = reconcile(genes, [BgcContext(b, tuple(tags), None) for b, tags in (bgcs or {}).items()], by_key, {}, ALL_DONE, bgc_searchers={"antismash_harvest", "context_ingest"}, step_0=step_0)
            return gene_of(result, "G2")

        near = {"G1": ("s", 100, 400), "G2": ("s", 500, 800)}
        gene = split(near)
        assert gene.bgc_ids == [] and "possible_split_tf" in gene.flag_names
        assert "the preceding gene G1" in next(f for f in gene.flags if f.flag == "possible_split_tf").reason
        # a gene between them or another record: not adjacent
        between = {"G1": ("s", 100, 400), "G3": ("s", 420, 480), "G2": ("s", 500, 800)}
        assert "possible_split_tf" not in split(between).flag_names  # G3 lies between them
        assert "possible_split_tf" not in split({"G1": ("s", 100, 400), "G2": ("t", 500, 800)}).flag_names
        # in a BGC the same flag, with the neighbour on the sequence
        assert "possible_split_tf" in split(near, bgcs={BGC: ["G1", "G2"]}).flag_names
        # the sequence's neighbour may be a gene outside the BGC the gene is in
        assert "possible_split_tf" in split(near, bgcs={BGC: ["G2"]}).flag_names

    def test_the_neighbour_may_follow(self):
        rows = [*mhr_only("G1"), *zn2cys6_gene("G2")]
        gene = gene_of(run(rows, ["G1", "G2"], strands={"G1": -1, "G2": -1}), "G1")
        assert "possible_split_tf" in gene.flag_names
        assert "the following gene G2" in next(f for f in gene.flags if f.flag == "possible_split_tf").reason

    @pytest.mark.parametrize(
        "strands",
        [{"G1": 1, "G2": -1}, {"G1": -1, "G2": 1}, {"G1": 1}, {"G2": 1}, {}, {"G1": 0, "G2": 0}],
        ids=["opposite", "opposite-2", "neighbour-unrecorded", "gene-unrecorded", "none-recorded", "both-zero"],
    )
    def test_another_strand_or_an_unrecorded_one_is_never_the_same_strand(self, strands):
        rows = [*zn2cys6_gene("G1"), *mhr_only("G2")]
        assert gene_of(run(rows, ["G1", "G2"], strands=strands), "G2").flag_names == {"tf_without_dbd_check_gene_model"}

    def test_only_the_adjacent_gene_counts(self):
        rows = [*zn2cys6_gene("G1"), pfam("PF00067", "G3"), *mhr_only("G2")]
        gene = gene_of(run(rows, ["G1", "G3", "G2"], strands={"G1": 1, "G3": 1, "G2": 1}), "G2")
        assert gene.flag_names == {"tf_without_dbd_check_gene_model"}

    def test_a_neighbour_with_a_fungal_specific_domain_or_without_a_zn2cys6_domain_is_no_split(self):
        strands = {"G1": 1, "G2": 1}
        with_mhr = [*zn2cys6_gene("G1", with_mhr=True), *mhr_only("G2")]
        assert gene_of(run(with_mhr, ["G1", "G2"], strands=strands), "G2").flag_names == {"tf_without_dbd_check_gene_model"}
        bzip = [*tf_call("G1", families=("IPR004827",), zn2cys6_only=False), *mhr_only("G2")]
        assert gene_of(run(bzip, ["G1", "G2"], strands=strands), "G2").flag_names == {"tf_without_dbd_check_gene_model"}
        enzyme = [pfam("PF00067", "G1"), *mhr_only("G2")]
        assert gene_of(run(enzyme, ["G1", "G2"], strands=strands), "G2").flag_names == {"tf_without_dbd_check_gene_model"}

    def test_a_gene_with_a_dna_binding_domain_is_never_a_possible_split(self):
        rows = [*zn2cys6_gene("G1"), *zn2cys6_gene("G2", with_mhr=True)]
        assert not gene_of(run(rows, ["G1", "G2"], strands={"G1": 1, "G2": 1}), "G2").flags

    def test_adjacency_is_within_a_bgc(self):
        rows = [*zn2cys6_gene("G1"), *mhr_only("G2")]
        apart = run(rows, ["G1", "G2"], bgcs={"BGC_A": ["G1"], "BGC_B": ["G2"]}, strands={"G1": 1, "G2": 1})
        assert gene_of(apart, "G2").flag_names == {"tf_without_dbd_check_gene_model"}
        shared = run(rows, ["G1", "G2"], bgcs={"BGC_A": ["G1", "G2"], "BGC_B": ["G2"]}, strands={"G1": 1, "G2": 1})
        assert "possible_split_tf" in gene_of(shared, "G2").flag_names

    # -- dbd_motif_noncanonical

    def _odd_zn2cys6(self, canonical: bool = False, only: bool = True) -> list[AnnotationEvidence]:
        return [*tf_call(zn2cys6_only=only), zn2cys6_subtype(canonical=canonical)]

    def test_a_noncanonical_zn2cys6_only_call_whose_domain_is_not_competent_is_flagged(self):
        for status in ("degraded", "truncated_model", "not_assessed"):
            rows = [*self._odd_zn2cys6(), pfam("PF00172"), integrity("PF00172", status)]
            gene = gene_of(run(rows))
            assert (gene.role, gene.level, gene.protein_class) == ("regulation", "E3", "transcription_factor"), status
            (flag,) = gene.flags
            assert flag.flag == "dbd_motif_noncanonical" and f"integrity of the domain (PF00172) is {status}" in flag.reason, status
            assert ZN2CYS6_PATTERN in flag.reason
            assert integrity("PF00172", status).evidence_id in flag.evidence_ids

    def test_a_competent_domain_canonical_spacing_or_another_dna_binding_domain_is_not_flagged(self):
        assert not gene_of(run([*self._odd_zn2cys6(), pfam("PF00172"), integrity("PF00172", "competent")])).flags
        assert not gene_of(run([*self._odd_zn2cys6(canonical=True), pfam("PF00172"), integrity("PF00172", "degraded")])).flags
        assert not gene_of(run([*self._odd_zn2cys6(only=False), pfam("PF00172"), integrity("PF00172", "degraded")])).flags

    def test_a_domain_the_integrity_annotator_never_assessed_counts_as_not_competent(self):
        """Af293: AFUA_6G03430's Zn2Cys6 domain is matched by CDD and PROSITE only, so PF00172 has no integrity row."""
        gene = gene_of(run(self._odd_zn2cys6()))
        (flag,) = gene.flags
        assert flag.flag == "dbd_motif_noncanonical"
        assert "not recorded: catalytic_integrity assessed no PF00172 domain of this protein" in flag.reason
        # ... and without catalytic_integrity in the run, the reason says that instead
        without = [r for r in ALL_DONE if r.annotator != "catalytic_integrity"]
        (flag,) = gene_of(run(self._odd_zn2cys6(), tool_runs=without)).flags
        assert "not recorded: catalytic_integrity did not run" in flag.reason

    def test_a_report_without_the_basis_qualifiers_is_not_flagged(self):
        rows = [*tf_call(basis=None, zn2cys6_only=None), zn2cys6_subtype(canonical=False)]
        assert not gene_of(run(rows)).flags

    def test_both_review_flags_on_one_gene_cannot_both_hold(self):
        """A call that rests on the MHR alone has no Zn2Cys6 as its only DNA-binding domain: the two flags exclude each other."""
        rows = [*mhr_only(), zn2cys6_subtype(canonical=False)]
        assert gene_of(run(rows)).flag_names == {"tf_without_dbd_check_gene_model"}

    def test_the_flags_are_data_and_in_the_vocabulary(self):
        res = rc.load_resources()
        review = res.policy("P12")["review"]
        flags = vocabulary().flags
        assert [review["without_dbd_flag"], review["split_flag"], review["zn2cys6_flag"]] == [
            "tf_without_dbd_check_gene_model",
            "possible_split_tf",
            "dbd_motif_noncanonical",
        ]
        assert all(flags[name] == "P12" for name in (review["without_dbd_flag"], review["split_flag"], review["zn2cys6_flag"]))
        assert flags["possible_fused_gene_model"] == "§6.1"
        assert list(res.policies["flags"]) == list(flags)

    @pytest.mark.parametrize(
        ("old", "new", "message"),
        [
            ("      without_dbd_flag: tf_without_dbd_check_gene_model\n", "      without_dbd_flag: no_such_flag\n", "without_dbd_flag is no flag"),
            ("      split_flag: possible_split_tf\n", "      split_flag: no_such_flag\n", "split_flag is no flag"),
            ("      subtype_feature_type: tf_subtype\n", "      subtype_feature_type: no_such_type\n", "subtype_feature_type is no feature type"),
            ("      zn2cys6_integrity_pfam: PF00172\n", "      zn2cys6_integrity_pfam: ''\n", "zn2cys6_integrity_pfam is a non-empty string"),
        ],
    )
    def test_a_review_entry_that_names_nothing_is_refused(self, old, new, message):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        assert text.count(old) == 1
        with pytest.raises(rc.ReconciliationResourceError, match=message):
            resources_with(policies=text.replace(old, new))


class TestPossibleFusedGeneModels:
    """T484 (decision 58 U7, comparison row B21): two enzyme or transport classes on domains that do not overlap are a possible
    merged gene model. The flag changes no role, level or class; the cited natural fusions are not flagged."""

    def test_a_p450_with_an_mfs_domain_on_another_span_is_flagged_and_stays_a_p450(self):
        """The shape of REDUTMP_060920: MFS_1 + p450 in one gene model."""
        rows = [pfam("PF00067", start=20, end=520), pfam("PF07690", start=560, end=900)]
        gene = gene_of(run(rows))
        assert (gene.protein_class, gene.role, gene.level) == ("cytochrome_p450", "tailoring", "E3")
        (flag,) = gene.flags
        assert flag.flag == "possible_fused_gene_model"
        assert "cytochrome P450 (PF00067 20-520) and major facilitator superfamily transporter (PF07690 560-900)" in flag.reason
        assert flag.evidence_ids == sorted(row.evidence_id for row in rows)
        assert "Flags: possible_fused_gene_model." in gene.summary and "Other classes in its evidence: major facilitator" in gene.summary
        # the same protein without the second domain differs by the flag only
        alone = gene_of(run(rows[:1]))
        assert (alone.protein_class, alone.role, alone.level) == (gene.protein_class, gene.role, gene.level) and not alone.flags

    def test_a_p450_with_a_flavin_oxidase_domain_is_flagged(self):
        """The shape of REDUTMP_044840: FAD_binding_4 + p450."""
        gene = gene_of(run([pfam("PF00067", start=20, end=450), pfam("PF01565", start=470, end=640)]))
        assert gene.protein_class == "cytochrome_p450" and gene.flag_names == {"possible_fused_gene_model"}

    def test_domains_that_overlap_are_one_region_and_not_flagged(self):
        assert not gene_of(run([pfam("PF00067", start=20, end=520), pfam("PF07690", start=500, end=900)])).flags
        # sharing no residue is enough: an end next to a start
        assert gene_of(run([pfam("PF00067", start=20, end=520), pfam("PF07690", start=521, end=900)])).flag_names == {"possible_fused_gene_model"}

    def test_a_class_of_one_span_is_not_a_fusion(self):
        assert not gene_of(run([pfam("PF00067", start=20, end=520), pfam("PF00067", start=700, end=900)])).flags

    def test_the_p450_reductase_fusion_is_a_cited_natural_fusion(self):
        """REDUTMP_053340: FAD_binding_1 + Flavodoxin_1 + NAD_binding_1 beside the p450, which p450 flags as cyp_fusion."""
        rows = [
            pfam("PF00067", start=20, end=480),
            pfam("PF00258", start=520, end=650),
            pfam("PF00667", start=670, end=860),
            pfam("PF00175", start=880, end=1000),
            ev("p450", "cyp_fusion", "PF00067-PF00258-PF00667-PF00175", heuristic=True),
        ]
        assert not gene_of(run(rows)).flags

    def test_the_partner_domains_are_left_out_even_where_the_class_map_names_them(self):
        """The p450-peroxidase fusion (PpoA): PF03098 excluded by the policy, though a class map that named it would give a class."""
        class_map = (RESOURCES / rc.CLASS_MAP_FILE).read_text()
        old = "pfam: [PF07690, PF00083]"
        assert class_map.count(old) == 1
        naming_it = resources_with(class_map=class_map.replace(old, "pfam: [PF07690, PF00083, PF03098]"))
        rows = [pfam("PF00067", start=20, end=480), pfam("PF03098", start=520, end=900)]
        assert not gene_of(run(rows, res=naming_it)).flags
        # without the exclusion that same class map flags it: the exclusion is what keeps the cited fusion out
        policies = (RESOURCES / rc.POLICIES_FILE).read_text()
        assert policies.count("cited_partner_pfams: [PF00258, PF00667, PF00175, PF03098]") == 1
        without = resources_with(
            policies=policies.replace("cited_partner_pfams: [PF00258, PF00667, PF00175, PF03098]", "cited_partner_pfams: [PF00258, PF00667, PF00175]"),
            class_map=class_map.replace(old, "pfam: [PF07690, PF00083, PF03098]"),
        )
        assert gene_of(run(rows, res=without)).flag_names == {"possible_fused_gene_model"}

    def test_a_pks_or_nrps_module_is_not_a_fusion(self):
        """A PKS carries methyltransferase and reductase domains of its own (Af293 AFUA_2G01290, AFUA_3G14700)."""
        rows = [
            pfam("PF00109", start=10, end=300),
            pfam("PF08242", start=1493, end=1603),
            pfam("PF08240", start=1912, end=1975),
        ]
        gene = gene_of(run(rows))
        assert gene.protein_class == "polyketide_synthase" and not gene.flags
        # the same two tailoring classes without the PKS domain are flagged: the scaffold class is what exempts it
        assert gene_of(run(rows[1:])).flag_names == {"possible_fused_gene_model"}

    def test_a_transporter_and_an_enzyme_class_is_flagged(self):
        gene = gene_of(run([pfam("PF07690", start=10, end=400), pfam("PF00743", start=450, end=700)]))
        assert gene.flag_names == {"possible_fused_gene_model"}

    def test_only_interproscan_domain_rows_with_a_position_give_a_span(self):
        antismash = ev("antismash_harvest", "antismash_pfam", "PF07690", q_start=560, q_end=900)
        assert not gene_of(run([pfam("PF00067", start=20, end=520), antismash])).flags
        assert not gene_of(run([pfam("PF00067", start=20, end=520), tc("2.A.1", tc_class="2")])).flags

    def test_a_class_without_an_enzyme_or_transport_role_is_not_a_part(self):
        # a transcription factor beside a P450 is no fusion of the flag's kind (regulation is not an enzyme or transport role)
        assert not gene_of(run([pfam("PF00067", start=20, end=520), *tf_call(basis="dbd", families=("IPR001138",))])).flags

    def test_the_section_is_data(self):
        res = rc.load_resources()
        section = res.policies["fused_gene_models"]
        assert section["flag"] == "possible_fused_gene_model" and "scaffold_biosynthesis" in section["exempt_roles"]
        assert not set(section["roles"]) & set(section["exempt_roles"])
        assert {"PF00258", "PF00667", "PF00175"} == set(rc_p450_partners()) <= set(section["cited_partner_pfams"])

    @pytest.mark.parametrize(
        ("old", "new", "message"),
        [
            ("  exempt_roles: [scaffold_biosynthesis, starship_machinery, te_derived]\n", "  exempt_roles: [starship_machinery]\n", "hold scaffold_biosynthesis"),
            ("  roles: [tailoring, precursor_biosynthesis, activation_processing, other_enzymatic, transport]\n", "  roles: [tailoring, scaffold_biosynthesis]\n", "share none"),
            ("  flag: possible_fused_gene_model\n", "  flag: no_such_flag\n", "flag is no flag"),
            ("  cited_partner_pfams: [PF00258, PF00667, PF00175, PF03098]\n", "  cited_partner_pfams: [IPR000001]\n", "lists Pfam accessions"),
        ],
    )
    def test_a_section_that_breaks_its_rules_is_refused(self, old, new, message):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        assert text.count(old) == 1
        with pytest.raises(rc.ReconciliationResourceError, match=message):
            resources_with(policies=text.replace(old, new))


class TestT484Mutants:
    """Each mutant of reconcile.py changes at least one decision of the review flags above (the package's module is untouched)."""

    MUTANTS = {
        "any strand is the same strand": ("neighbour.strand != gene.strand", "False"),
        "a gene of an unrecorded strand may be split": ("    if gene.strand not in (1, -1):\n        return None\n    candidate", "    candidate"),
        "an MHR neighbour is a split": ('if subtype is None or subtype.qualifiers.get(review["fungal_specific_qualifier"]):', "if subtype is None:"),
        "the neighbour need not be adjacent": (
            'found.extend((side, order[index + step]) for step, side in ((-1, "preceding"), (1, "following"))',
            'found.extend((side, order[index + step]) for step, side in ((-2, "preceding"), (2, "following"))',
        ),
        "an unassessed domain is competent": ('and status != "competent":', 'and status not in (None, "competent"):'),
        "a canonical spacing is flagged": ('spacing.get(review["canonical_key"]) is False', 'spacing.get(review["canonical_key"]) is not None'),
        "a Zn2Cys6 beside another DBD is flagged": ('if candidate.qualifiers.get(review["zn2cys6_only_qualifier"]) is True:', "if True:"),
        "every basis is flagged": ('if candidate.qualifiers.get(review["basis_qualifier"]) == review["non_dbd_basis"]:', "if True:"),
        "a PKS is assessed": ('if any(match.klass.role in set(section["exempt_roles"]) for match in matches):', "if False:"),
        "overlapping spans are two": ("min(a.q_end or 0, b.q_end or 0) - max(a.q_start or 0, b.q_start or 0) + 1 > 0", "False"),
        "a cited partner domain is a span": ('and not (row.qualifiers.get("member") == "Pfam" and row.feature_id in partners)', ""),
    }

    @staticmethod
    def observations(module=None) -> list[object]:
        pair = [*zn2cys6_gene("G1"), *mhr_only("G2")]
        odd = [*tf_call(zn2cys6_only=True), zn2cys6_subtype(canonical=False)]
        peroxidase = [pfam("PF00067", start=20, end=480), pfam("PF03098", start=520, end=900)]
        class_map = (RESOURCES / rc.CLASS_MAP_FILE).read_text().replace("pfam: [PF07690, PF00083]", "pfam: [PF07690, PF00083, PF03098]")
        genes = ["G1", "G2"]
        return [
            gene_of(run(pair, genes, strands={"G1": 1, "G2": 1}, module=module), "G2").flag_names,
            gene_of(run(pair, genes, strands={"G1": 1, "G2": -1}, module=module), "G2").flag_names,
            gene_of(run(pair, genes, strands={"G1": 1}, module=module), "G2").flag_names,
            gene_of(run(pair, genes, strands={}, module=module), "G2").flag_names,
            gene_of(run([*zn2cys6_gene("G1", with_mhr=True), *mhr_only("G2")], genes, strands={"G1": 1, "G2": 1}, module=module), "G2").flag_names,
            gene_of(run([*pair, pfam("PF00067", "G3")], ["G1", "G3", "G2"], strands={"G1": 1, "G3": 1, "G2": 1}, module=module), "G2").flag_names,
            gene_of(run([*odd, pfam("PF00172"), integrity("PF00172", "competent")], module=module)).flag_names,
            gene_of(run(odd, module=module)).flag_names,
            gene_of(run([*tf_call(zn2cys6_only=False), zn2cys6_subtype(canonical=False)], module=module)).flag_names,
            gene_of(run([*tf_call(zn2cys6_only=True), zn2cys6_subtype(canonical=True)], module=module)).flag_names,
            gene_of(run(tf_call(basis="dbd"), module=module)).flag_names,
            gene_of(run([pfam("PF00109", start=10, end=300), pfam("PF08242", start=400, end=500), pfam("PF08240", start=600, end=700)], module=module)).flag_names,
            gene_of(run([pfam("PF00067", start=20, end=520), pfam("PF07690", start=500, end=900)], module=module)).flag_names,
            gene_of(run(peroxidase, res=resources_with(class_map=class_map), module=module)).flag_names,
        ]

    def test_the_unmutated_module_gives_the_expected_observations(self):
        none = frozenset()
        assert self.observations() == [
            {"tf_without_dbd_check_gene_model", "possible_split_tf"},
            {"tf_without_dbd_check_gene_model"},
            {"tf_without_dbd_check_gene_model"},
            {"tf_without_dbd_check_gene_model"},
            {"tf_without_dbd_check_gene_model"},
            {"tf_without_dbd_check_gene_model"},
            none,
            {"dbd_motif_noncanonical"},
            none,
            none,
            none,
            none,
            none,
            none,
        ]

    @pytest.mark.parametrize("mutant", sorted(MUTANTS))
    def test_each_mutant_is_caught(self, mutant, monkeypatch):
        module = mutant_reconcile(monkeypatch, *self.MUTANTS[mutant])
        assert self.observations(module) != self.observations(), f"the mutant {mutant!r} changed no decision"


def rc_p450_partners() -> tuple[str, ...]:
    """The reductase partner domains p450 flags a ``cyp_fusion`` for: the policy must exclude the same ones."""
    from funsuite_bgc_np.bgc_annotate.p450 import REDUCTASE_PARTNERS

    return tuple(REDUCTASE_PARTNERS)


class TestP13Membership:
    """P13 (T829, the user's option B of 2026-11-23): an edge gene is weak only with BOTH signals, a listed primary-metabolism KEGG ortholog (P4) and CoreFinder's
    `other`; either alone flags nothing, and an inner gene is never weak."""

    KOS = ko_document(["K00001"])

    def rows(self, tag: str, *, ko: bool, other: bool) -> list[AnnotationEvidence]:
        return [*(assigned_ko("K00001", tag) if ko else []), *([corefinder("other", tag)] if other else [])]

    def layout(self, *, ko: bool, other: bool, res: rc.Resources):
        rows = [*self.rows("G1", ko=ko, other=other), pfam("PF00668", "G2"), *self.rows("G3", ko=ko, other=other), pfam("PF00067", "G4"), *self.rows("G5", ko=ko, other=other)]
        return run(rows, ["G1", "G2", "G3", "G4", "G5"], res=res)

    def test_an_edge_gene_is_weak_only_with_both_signals_and_an_inner_one_never(self):
        res = resources_with(kos=self.KOS)
        assert res.policy("P13")["require_both_signals"] is True
        both = self.layout(ko=True, other=True, res=res)
        for tag in ("G1", "G5"):
            (flag,) = [f for f in gene_of(both, tag).flags if f.flag == "membership_support_weak"]
            assert flag.reason == "an edge gene with a primary-metabolism KEGG ortholog (P4) that CoreFinder also calls other, with no co-evolution support (P13)"
            assert set(flag.evidence_ids) == {row.evidence_id for row in self.rows(tag, ko=True, other=True)}  # CoreFinder's row and the KO rows
        assert "membership_support_weak" not in gene_of(both, "G3").flag_names
        for ko, other in ((True, False), (False, True)):
            alone = self.layout(ko=ko, other=other, res=res)
            assert not any("membership_support_weak" in gene_of(alone, tag).flag_names for tag in ("G1", "G3", "G5")), (ko, other)

    def test_either_signal_is_the_policy_switched_off(self):
        """``require_both_signals: false`` gives back the rule before T829: either signal flags an edge gene."""
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        assert text.count("    require_both_signals: true") == 1
        res = resources_with(policies=text.replace("    require_both_signals: true", "    require_both_signals: false"), kos=self.KOS)
        for ko, other in ((True, False), (False, True), (True, True)):
            result = self.layout(ko=ko, other=other, res=res)
            assert "membership_support_weak" in gene_of(result, "G1").flag_names and "membership_support_weak" in gene_of(result, "G5").flag_names, (ko, other)
            assert "membership_support_weak" not in gene_of(result, "G3").flag_names

    def test_a_core_gene_is_never_an_edge_gene(self):
        result = run([core("antiSMASH", "G1"), corefinder("other", "G1"), pfam("PF00067", "G2")], ["G1", "G2"])
        assert gene_of(result, "G1").flag_names == {"core_disagreement"}


class TestP14Overlaps:
    def test_a_fact_two_sources_report_is_one_support_item(self):
        res = rc.load_resources()
        rows = [
            Row.of(pfam("PF00067", start=10, end=400)),
            Row.of(ev("antismash_harvest", "antismash_pfam", "PF00067", q_start=12, q_end=398)),
            Row.of(ev("interproscan_ingest", "go_term", "GO:0004497")),
            Row.of(ev("eggnog_mapper", "go_term", "GO:0004497")),
            Row.of(ev("antismash_harvest", "antismash_go", "GO:0004497")),
        ]
        assert rc.support_items(rows, res) == 2
        apart = Row.of(ev("antismash_harvest", "antismash_pfam", "PF00067", q_start=500, q_end=600))
        assert rc.support_items([rows[0], apart], res) == 2  # same accession, no overlap: two facts

    def test_a_go_term_is_one_item_whichever_source_gave_it(self):
        """T400 (decision 47): InterPro's InterPro2GO term and PANTHER's tree-node term are both ``interproscan_ingest``'s rows
        (``db_name`` ``InterPro`` and ``PANTHER``); the same term on the same gene is one fact, not two."""
        res = rc.load_resources()
        interpro, panther = go("GO:0004497"), go("GO:0004497", db_name="PANTHER")
        assert interpro.evidence_id != panther.evidence_id and {interpro.annotator, panther.annotator} == {"interproscan_ingest"}
        assert rc.support_items([Row.of(interpro), Row.of(panther)], res) == 1
        assert rc.support_items([Row.of(panther)], res) == 1  # a PANTHER row alone is one item
        other = go("GO:0016491", db_name="PANTHER")
        assert rc.support_items([Row.of(interpro), Row.of(panther), Row.of(other)], res) == 2  # another term: another fact
        # The three sources of one term (two of them one annotator's) are one item, whatever the order the rows come in:
        # the old rule joined each row to the FIRST one's annotator only, so InterPro + PANTHER + eggNOG-mapper counted two.
        every = [
            Row.of(interpro),
            Row.of(panther),
            Row.of(ev("eggnog_mapper", "go_term", "GO:0004497")),
            Row.of(ev("antismash_harvest", "antismash_go", "GO:0004497")),
        ]
        assert rc.support_items(every, res) == 1
        assert rc.support_items(every[::-1], res) == 1
        assert rc.support_items([*every, Row.of(go("GO:0016491"))], res) == 2

    def test_a_go_term_two_sources_give_changes_the_summary_count_and_nothing_else(self):
        """T400: the count is text (``summary``); no role, level, class, integrity, flag or conflict reads it (the evidence
        rows are reconciliation's input and stay as written, each with its source)."""
        base = [pfam("PF00067"), go("GO:0004497"), go("GO:0016491")]
        both = [*base, go("GO:0004497", db_name="PANTHER"), go("GO:0016491", db_name="PANTHER")]
        one, two = gene_of(run(base)), gene_of(run(both))
        assert f"3 support item(s) in 3 informative row(s) from {len(one.tools_run)} annotator(s)." in one.summary
        assert f"3 support item(s) in 5 informative row(s) from {len(two.tools_run)} annotator(s)." in two.summary
        decided = ("role", "level", "protein_class", "subclass", "reaction_class", "integrity", "flags", "conflicts", "tools_run", "evidence_ids")
        assert {f: getattr(one, f) for f in decided} == {f: getattr(two, f) for f in decided}

    def test_a_housekeeping_class_and_the_rows_it_names_are_one_item(self):
        ko = ev("eggnog_mapper", "kegg_ko", "K05917")
        house = ev("p450", "cyp_housekeeping", "CYP51", heuristic=True, qualifiers={"supports": [{"evidence_id": ko.evidence_id}]})
        assert rc.support_items([Row.of(ko), Row.of(house)], rc.load_resources()) == 1


class TestP15Bacterial:
    def test_bacterial_only_outputs_never_set_a_role_or_a_level(self):
        tta = ev("antismash_harvest", "antismash_tta", "TTA:1", level_hint="E3")
        assert gene_of(run([tta])).level == "E5"
        smcog = ev("antismash_harvest", "antismash_smcog", "SMCOG1001", level_hint="E3")
        consensus = ev("antismash_harvest", "antismash_nrps_pks_domain", "consensus:Ala", level_hint="E3")
        for row in (smcog, consensus):
            gene = gene_of(run([row]))
            assert (gene.role, gene.level) == ("unknown_conserved", "E4"), row.feature_type

    def test_antismash_generic_rows_for_a_resfams_hit_count_at_e5_and_the_other_function_rows_stay_at_e4(self):
        """Decision 80 (T694): the `resist` gene function and the gene kind `resistance` are R1, a resemblance to a bacterial determinant: E5, they inform no level (the `extras` rows keep P15's E4)."""
        resist = ev("antismash_harvest", "antismash_gene_function", "ABC_efflux", level_hint="E3", qualifiers={"genefunctions_tool": "resist"})
        kind = ev("antismash_harvest", "antismash_gene_kind", "resistance", level_hint="E4")
        extras = ev("antismash_harvest", "antismash_gene_function", "something", level_hint="E3", qualifiers={"genefunctions_tool": "extras"})
        other_kind = ev("antismash_harvest", "antismash_gene_kind", "transport", level_hint="E4")
        for row in (resist, kind):
            gene = gene_of(run([row]))
            assert (gene.role, gene.level) == ("unknown", "E5"), row.feature_type
        for row in (extras, other_kind):
            gene = gene_of(run([row]))
            assert gene.level == "E4", row.feature_type
        # the cap only lowers: a gene with other evidence at E3 keeps it, and the row is no support item beside it
        with_family = gene_of(run([resist, kind, pfam("PF00891")]))
        assert with_family.level == "E3"
        assert gene_of(run([pfam("PF00891")])).level == "E3"


class TestP16E1Gate:
    """T438 (board decision 56, Q2 D-A1 and D-A2): transfer reliability and catalytic integrity are two axes. Only a destroyed catalytic site
    blocks E1; an integrity nothing assessed does not, and the gene says so."""

    def test_a_degraded_domain_blocks_e1_and_says_which(self):
        gene = gene_of(run([pfam("PF00891"), ref(ec=["2.1.1.-"]), integrity("PF00891", "degraded", lost_essential_sites=["his"])]))
        assert gene.level == "E3" and gene.reaction_class is None and gene.integrity == "degraded" and gene.integrity_checked is None
        assert not gene.flags
        assert "not E1: integrity degraded (PF00891: an essential residue is lost) (P16)" in gene.summary

    def test_a_truncated_domain_blocks_e1_only_when_the_truncation_covers_the_catalytic_position(self):
        reaches = [pfam("PF00891"), ref(ec=["2.1.1.-"]), integrity("PF00891", "truncated_model", uncovered_essential_sites=[], lost_essential_sites=[], coverage=0.55)]
        gene = gene_of(run(reaches))
        assert gene.level == "E1" and gene.integrity == "truncated_model" and gene.integrity_checked is True
        (flag,) = gene.flags
        assert flag.flag == "e1_truncated_integrity" and "PF00891" in flag.reason and "55%" in flag.reason and "essential site" in flag.reason
        assert integrity_row_ids(reaches) <= set(flag.evidence_ids)
        for key in ("uncovered_essential_sites", "lost_essential_sites"):
            qualifiers = {"uncovered_essential_sites": [], "lost_essential_sites": [], key: ["ser"]}
            gene = gene_of(run([pfam("PF00891"), ref(ec=["2.1.1.-"]), integrity("PF00891", "truncated_model", **qualifiers)]))
            assert gene.level == "E3" and gene.integrity_checked is None and not gene.flags
            assert "not E1: integrity truncated_model (PF00891: the truncation covers the catalytic position, essential site(s) ser not reached or lost) (P16)" in gene.summary
        # a row that records neither list (a report written before T277 recorded them) is a truncation that reaches its sites
        assert gene_of(run([pfam("PF00891"), ref(ec=["2.1.1.-"]), integrity("PF00891", "truncated_model")])).level == "E1"

    def test_the_most_severe_domain_decides_one_degraded_domain_blocks_a_gene_with_a_competent_one(self):
        rows = [pfam("PF00891"), pfam("PF00067", start=300, end=500), ref(ec=["2.1.1.-"]), integrity("PF00891", "competent"), integrity("PF00067", "degraded")]
        assert gene_of(run(rows)).level == "E3"

    def test_no_residue_rule_for_the_gene_is_e1_with_the_flag_and_not_applicable_is_e1_with_nothing_to_say(self):
        unread = gene_of(run([pfam("PF00891"), ref(ec=["2.1.1.-"]), integrity("PF00067", "not_assessed")]))
        assert unread.level == "E1" and unread.integrity == "not_assessed" and unread.integrity_checked is False
        assert [flag.flag for flag in unread.flags] == ["e1_without_integrity_check"]
        assert "no residue rule covers its domains" in unread.flags[0].reason
        # a transporter has no catalytic site to check: E1, no P16 flag, integrity_checked not set (with no TCDB call and no transmembrane
        # segment T522's transport_role_withheld is its only flag). T820: its label is not_assessed of the kind domain (a domain check
        # applies to a class that is no enzyme family and no rule covers its domains), where it was not_applicable
        transporter = gene_of(run([pfam("PF07690"), ref(ec=[])]))
        assert (transporter.level, transporter.integrity, transporter.integrity_kind, transporter.integrity_checked) == ("E1", "not_assessed", "domain", None)
        assert [flag.flag for flag in transporter.flags] == ["transport_role_withheld"]
        # a gene whose only domains were assessed elsewhere and one not assessed here: the read domain counts as checked
        mixed = gene_of(run([pfam("PF00891"), ref(ec=["2.1.1.-"]), integrity("PF00891", "competent"), integrity("PF00067", "not_assessed")]))
        assert mixed.level == "E1" and mixed.integrity == "not_assessed" and mixed.integrity_checked is True and not mixed.flags

    def test_without_catalytic_integrity_the_gene_keeps_its_e1_and_the_flag_says_the_annotator_did_not_run(self):
        runs = [done(name) for name in ("reference_homology", "interproscan_ingest", "context_ingest")]
        gene = gene_of(run([pfam("PF00891"), ref(ec=["2.1.1.-"])], tool_runs=runs))
        assert gene.integrity is None and gene.level == "E1" and gene.integrity_checked is False
        assert "catalytic_integrity did not run" in gene.flags[0].reason

    def test_a_gene_that_is_not_e1_has_no_integrity_checked_and_a_competent_e1_none_of_the_flags(self):
        gene = gene_of(run([pfam("PF00891"), integrity("PF00891", "competent")]))
        assert gene.level == "E3" and gene.integrity_checked is None and not gene.flags

    def test_e2_still_needs_competent(self):
        clade = ev("p450", "cyp_clade", "PTHR24287", q_start=30, q_end=500)
        assert gene_of(run([clade, pfam("PF00067"), integrity("PF00067", "not_assessed")])).level == "E3"

    @pytest.mark.parametrize(
        ("edit", "says"),
        [
            (("    e1_blocking_integrity: [degraded]\n", "    e1_blocking_integrity: []\n"), "e1_blocking_integrity"),
            (("    e1_blocking_integrity: [degraded]\n", "    e1_blocking_integrity: [competent]\n"), "e1_blocking_integrity"),
            (("{status: truncated_model, qualifiers: [uncovered_essential_sites, lost_essential_sites]}", "{status: truncated_model, qualifiers: []}"), "e1_truncated_blocks_when"),
            (("    e1_unchecked_flag: e1_without_integrity_check\n", "    e1_unchecked_flag: no_such_flag\n"), "e1_unchecked_flag"),
            (("    e1_truncated_flag: e1_truncated_integrity\n", "    e1_truncated_flag: no_such_flag\n"), "e1_truncated_flag"),
            (("      roles: [scaffold_biosynthesis, tailoring, precursor_biosynthesis, activation_processing, other_enzymatic]\n", "      roles: []\n"), "enzyme_signs"),
            (("      roles: [scaffold_biosynthesis, tailoring, precursor_biosynthesis, activation_processing, other_enzymatic]\n", "      roles: [no_such_role]\n"), "enzyme_signs"),
        ],
    )
    def test_a_malformed_p16_gate_is_refused(self, edit, says):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        assert edit[0] in text
        with pytest.raises(rc.ReconciliationResourceError) as refused:
            resources_with(policies=text.replace(*edit))
        assert says in str(refused.value)


def integrity_row_ids(rows) -> set[str]:
    return {row.evidence_id for row in rows if row.feature_type == "integrity_status"}


class TestP1ReactionClassDepth:
    """T438 (board decision 56, comparison row C09): the EC a reference transfers as the reaction class is cut to the fields decision 56's table
    gives for its identity, the table and the function P17's REF family reads."""

    ROWS = [pfam("PF00891"), integrity("PF00891", "competent")]

    def test_a_compound_specific_ec_is_cut_to_the_depth_its_identity_allows(self):
        # the synthetic hit records no taxon relation (T437): R4's row, 3 fields from 0.60, 2 from 0.40
        gene = gene_of(run([*self.ROWS, ref(identity=0.95, ec=["2.1.1.293"])]))
        assert gene.level == "E1" and gene.reaction_class == "EC 2.1.1.-"
        assert "is cut to 3 EC field(s) by the EC depth table's R4 row (taxon relation not assessed): EC 2.1.1.293 gives EC 2.1.1.- (P1)." in gene.summary
        low = gene_of(run([*self.ROWS, ref(identity=0.55, ec=["2.1.1.293"])]))
        assert low.reaction_class == "EC 2.1.-.-" and "cut to 2 EC field(s)" in low.summary

    def test_an_ec_the_reference_states_to_the_depth_allowed_is_not_cut_and_says_nothing(self):
        gene = gene_of(run([*self.ROWS, ref(identity=0.95, ec=["2.1.1.-"])]))
        assert gene.reaction_class == "EC 2.1.1.-" and "is cut to" not in gene.summary

    def test_each_ec_is_cut_and_the_duplicates_merge(self):
        gene = gene_of(run([*self.ROWS, ref(identity=0.95, ec=["2.1.1.7", "2.1.1.293", "2.1.2.1"])]))
        assert gene.reaction_class == "EC 2.1.1.-, 2.1.2.-"

    def test_the_table_is_decision_56s_and_a_taxon_relation_row_would_give_four_fields(self, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "ec_depth_default_relation", "R0")
        gene = gene_of(run([*self.ROWS, ref(identity=0.99, ec=["2.1.1.293"])]))
        assert gene.reaction_class == "EC 2.1.1.293" and "is cut to" not in gene.summary
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "ec_depth_default_relation", "R4")
        assert gene_of(run([*self.ROWS, ref(identity=0.99, ec=["2.1.1.293"])])).reaction_class == "EC 2.1.1.-"

    def test_the_reaction_class_and_the_ec_consensus_read_one_depth(self):
        from funsuite_bgc_np.bgc_annotate import ec_consensus as ec_con

        res = rc.load_resources()
        values = rc.thresholds()
        for identity, digits in ((0.99, 3), (0.6, 3), (0.59, 2), (0.4, 2), (0.39, 0)):
            row = rc.Row.of(ref(identity=identity, ec=["2.1.1.293"]))
            assert ec_con.reference_ec_depth(row, res.ec_rule, values)[0] == digits
        assert ec_con.cut_ec("2.1.1.293", 3) == "2.1.1.-" and ec_con.cut_ec("2.1.1.293", 4) == "2.1.1.293" and ec_con.cut_ec("2.1.1.-", 4) == "2.1.1.-"
        assert ec_con.cut_ec("2.1.1.293", 0) is None and ec_con.cut_ec("not an ec", 2) == "not an ec"

    def test_a_mite_reaction_is_not_an_ec_and_is_not_cut(self):
        mite = ref(database="MITE", accession="MITE0001", identity=0.95, mite_reaction=[{"tailoring": ["methylation"]}], ec=[])
        gene = gene_of(run([*self.ROWS, mite]))
        assert gene.level == "E1" and gene.reaction_class == "methylation" and "is cut to" not in gene.summary


class TestP16E2:
    def test_a_specialized_family_with_its_site_verified_is_e2(self):
        clade = ev("p450", "cyp_clade", "PTHR24287", q_start=30, q_end=500)
        verified = [clade, pfam("PF00067"), integrity("PF00067", "competent")]
        gene = gene_of(run(verified))
        assert gene.level == "E2" and gene.subclass == "PTHR24287" and gene.integrity == "competent"
        assert gene_of(run([clade, pfam("PF00067")])).level == "E3"
        assert gene_of(run([clade, pfam("PF00067"), integrity("PF00067", "degraded")])).level == "E3"
        # the gene competent through another family's domain: not that family's verified site
        other = gene_of(run([clade, pfam("PF00067"), pfam("PF00891", start=600, end=800), integrity("PF00891", "competent")]))
        assert other.integrity == "competent" and other.level == "E3"

    def test_merops_s09_with_its_triad_is_e2_and_a_family_without_a_rule_is_not(self):
        s09 = merops_row("S09", identity=0.6, q_coverage=0.9, t_coverage=0.9)
        gene = gene_of(run([s09, pfam("PF00326"), integrity("PF00326", "competent")]))
        assert gene.level == "E2" and gene.protein_class == "peptidase"
        # a family with no rule is E3 (S12 has none), and a family's rule reads its own domain's integrity, not another's
        assert gene_of(run([merops_row("S12"), integrity("PF00326", "competent")])).level == "E3"
        assert gene_of(run([merops_row("S10"), integrity("PF00326", "competent")])).level == "E3"

    def test_t477_merops_s10_with_its_carboxypeptidase_triad_is_e2(self):
        """Comparison row B29: the serine_carboxypeptidase_triad rule (PF00450, T334 / T388) is an E2 source for an S10 family.
        AFUA_6G00310, carboxypeptidase O of A. saitoi (S10.014) at 79.6 % identity over 96.6 % of its unit, is the measured
        case (DIAMOND's real row of the MEROPS fixture)."""
        s10 = merops_row("S10", merops_id="S10.014", name="carboxypeptidase O", identity=0.796, q_coverage=0.827, t_coverage=0.966)
        rows = [s10, pfam("PF00450"), integrity("PF00450", "competent")]
        gene = gene_of(run(rows))
        assert (gene.level, gene.role, gene.protein_class, gene.subclass, gene.integrity) == ("E2", "other_enzymatic", "peptidase", "S10", "competent")
        assert s10.evidence_id in gene.evidence_ids and gene.summary.startswith("Other enzymatic (E2). Class: peptidase (S10).")
        # E2 needs the domain's rule to read competent, whatever the family says
        for status in ("degraded", "truncated_model", "not_assessed"):
            assert gene_of(run([s10, pfam("PF00450"), integrity("PF00450", status)])).level == "E3", status
        assert gene_of(run([s10, pfam("PF00450")])).level == "E3"
        # a hit under T340's floor is E4, never an E2 source
        partial = merops_row("S10", identity=0.4, q_coverage=0.3, t_coverage=0.4)
        assert gene_of(run([partial, pfam("PF00450"), integrity("PF00450", "competent")])).level == "E3"
        # P16's table lists S10 beside S08 and S09, and since T822 item 3 A01 (PF00026)
        assert rc.load_resources().policy("P16")["e2_sources"]["peptidase_family"]["by_feature_id"] == {"S08": ["PF00082"], "S09": ["PF00326"], "S10": ["PF00450"], "A01": ["PF00026"]}

    def test_t822_an_a01_family_with_its_aspartic_dyad_competent_is_e2(self):
        """T822 item 3 (the user's "3 add" of 2026-11-21): an A01 peptidase family whose PF00026 domain reads competent is an E2 source, as S08, S09
        and S10 are; a degraded dyad or another family's competent domain leaves it at E3."""
        a01 = merops_row("A01", merops_id="A01.018", name="penicillopepsin", identity=0.62, q_coverage=0.9, t_coverage=0.92)
        gene = gene_of(run([a01, pfam("PF00026"), integrity("PF00026", "competent")]))
        assert (gene.level, gene.protein_class, gene.subclass, gene.integrity) == ("E2", "peptidase", "A01", "competent")
        assert gene_of(run([a01, pfam("PF00026"), integrity("PF00026", "degraded", lost_essential_sites=["asp2"])])).level == "E3"
        assert gene_of(run([a01, integrity("PF00082", "competent")])).level == "E3"

    def test_t477_a_non_peptidase_homologue_is_never_an_e2_source(self):
        """Even with the unit's own Pfam domain competent (the S09.979 acetylcholinesterase of AFUA_7G01180 has none, but a
        carboxylesterase may), a non-peptidase homologue's row is no E2 source, whatever level hint it carries."""
        for hint in ("E4", "E3"):  # E3: a row of a hypothetical annotator that did not demote it; the policy still refuses it
            homologue = merops_row("S09", homologue=True, level_hint=hint, merops_id="S09.979", name="acetylcholinesterase", t_coverage=0.946)
            gene = gene_of(run([homologue, pfam("PF00326"), integrity("PF00326", "competent")]))
            assert gene.level == "E3", hint  # the Pfam domain's own E3, not E2
        # the same row with a peptidase unit instead is E2
        peptidase = merops_row("S09", merops_id="S09.001", name="prolyl oligopeptidase", t_coverage=0.946)
        assert gene_of(run([peptidase, pfam("PF00326"), integrity("PF00326", "competent")])).level == "E2"


# --------------------------------------------------------------------------- MEROPS non-peptidase homologues (T477)


class TestMeropsNonPeptidaseHomologues:
    """Comparison rows B08 and B12: a MEROPS best hit whose identifier is ``X.9nn`` is a non-peptidase homologue, a protein of a
    peptidase family that lacks catalytic residues (an epoxide hydrolase, an FGAM synthase, an acetylcholinesterase). Its row is
    family evidence at E4 and gives no peptidase class. The three units are the ones of Af293's AFUA_4G03270 (S33.971),
    AFUA_5G02720 (C56.972) and AFUA_7G01180 (S09.979); the numbers are DIAMOND's own rows of the run."""

    UNITS = {
        "AFUA_4G03270": dict(family="S33", merops_id="S33.971", name="epoxide hydrolase", identity=0.333, q_coverage=0.49, t_coverage=0.295),
        "AFUA_5G02720": dict(family="C56", merops_id="C56.972", name="phosphoribosylformylglycinamidine synthase", identity=0.531, q_coverage=0.07, t_coverage=0.97),
        "AFUA_7G01180": dict(family="S09", merops_id="S09.979", name="acetylcholinesterase", identity=0.31, q_coverage=0.613, t_coverage=0.946),
    }

    def homologue(self, tag: str, **fields):
        unit = dict(self.UNITS[tag])
        return merops_row(unit.pop("family"), homologue=True, **{**unit, **fields})

    @pytest.mark.parametrize("tag", sorted(UNITS))
    def test_a_homologue_names_no_peptidase_class_and_the_summary_says_so(self, tag):
        row = self.homologue(tag)
        assert row.level_hint == "E4" and row.feature_label.endswith("non-peptidase homologue")
        gene = gene_of(run([row]))
        unit = self.UNITS[tag]
        assert (gene.level, gene.role, gene.protein_class, gene.subclass) == ("E4", "unknown_conserved", None, None)
        assert row.evidence_id in gene.evidence_ids
        assert f"MEROPS {unit['merops_id']} ({unit['name']}) is a non-peptidase homologue of family {unit['family']}" in gene.summary
        assert "names no peptidase class" in gene.summary and "Class:" not in gene.summary
        # a hit under T340's floor is not also capped: the homologue's E4 is its own, the summary says one thing
        assert "T340" not in gene.summary

    @pytest.mark.parametrize("tag", sorted(UNITS))
    def test_the_same_unit_as_a_peptidase_was_class_peptidase(self, tag):
        """The base behaviour (T273 as built, the row without the flag read as a peptidase unit's) for the same numbers: the
        gene was class peptidase and, at the unit's coverage, other_enzymatic: the misclassification the card fixes."""
        unit = dict(self.UNITS[tag])
        family = unit.pop("family")
        as_peptidase = merops_row(family, **{k: v for k, v in unit.items() if k != "name"})
        gene = gene_of(run([as_peptidase]))
        covered = unit["t_coverage"] >= 0.5
        assert gene.protein_class == "peptidase" if covered else gene.protein_class is None
        assert (gene.role == "other_enzymatic") == covered

    def test_a_homologue_does_not_cancel_a_class_another_row_gives(self):
        """A peptidase domain of its own still gives the class; the homologue's family is not the peptidase's subclass."""
        gene = gene_of(run([self.homologue("AFUA_7G01180"), pfam("PF00326")]))
        assert (gene.protein_class, gene.role, gene.subclass) == ("peptidase", "other_enzymatic", None)
        # with a peptidase unit the same domain gives the subclass
        gene = gene_of(run([merops_row("S09", t_coverage=0.946), pfam("PF00326")]))
        assert (gene.protein_class, gene.subclass) == ("peptidase", "S09")

    def test_a_row_without_the_flag_and_an_inhibitor_unit_give_no_peptidase_class(self):
        # a row written before T477 does not say what its unit is: it is not read as a peptidase (annotator cache keys changed)
        old = ev("merops", "peptidase_family", "S10", qualifiers={"inhibitor": False})
        assert gene_of(run([old])).protein_class is None
        # the class map has no inhibitor class: an inhibitor unit, or a homologue in an inhibitor family, names none
        for inhibitor_row in (merops_row("I78", inhibitor=True), merops_row("I04", inhibitor=True, homologue=True)):
            gene = gene_of(run([inhibitor_row]))
            assert gene.protein_class is None and gene.role == "unknown_conserved"

    def test_the_homologue_removes_the_p1_conflict_with_the_peptidase_class(self):
        """AFUA_5G02720: a Swiss-Prot reference of EC 6.3.5.3 (FGAM synthase) at the E1 thresholds conflicted with the class
        peptidase (EC 3.4.) that its C56.972 hit gave; with no peptidase class it has nothing to contradict."""
        reference = ref(accession="P35421", identity=0.62, coverage=0.9, ec=["6.3.5.3"])
        conflicted = gene_of(run([merops_row("C56", t_coverage=0.97), reference]))
        assert conflicted.protein_class == "peptidase" and [c.policy for c in conflicted.conflicts] == ["P1"]
        gene = gene_of(run([self.homologue("AFUA_5G02720"), reference]))
        assert gene.protein_class is None and gene.conflicts == []


class TestDmatsWithAnM77Row:
    """Comparison row B09 (T488): the pinned MEROPS library holds four M77 units, "tryptophanyl aminopeptidase 7-DMATS / FgaPT1 /
    FtmPT1 / cdpNPT-type peptidase" of A. fumigatus (clan MV), which are the DMATS prenyltransferases themselves. A best hit to
    one is a ``peptidase_family`` M77 row (Af293: AFUA_2G17990, 2G18040, 3G12930, 7G00170, 8G00210, 8G00250, 8G00620, several at
    100 % identity). The class map lists ``dmats_prenyltransferase`` before ``peptidase``, so the gene keeps its scaffold class and
    role, and ``peptidase`` is named among its other classes: the precedence is the rule, and these tests pin it."""

    UNITS = {
        "AFUA_2G17990": dict(merops_id="M77.002", name="tryptophanyl aminopeptidase FgaPT1-type peptidase", identity=1.0, q_coverage=0.963, t_coverage=1.0),
        "AFUA_2G18040": dict(merops_id="M77.002", name="tryptophanyl aminopeptidase FgaPT1-type peptidase", identity=0.358, q_coverage=0.891, t_coverage=0.998),
        "AFUA_3G12930": dict(merops_id="M77.001", name="tryptophanyl aminopeptidase 7-DMATS-type peptidase", identity=0.996, q_coverage=1.0, t_coverage=1.0),
    }

    @pytest.mark.parametrize("tag", sorted(UNITS))
    def test_a_dmats_with_an_m77_row_keeps_its_class_and_names_peptidase_as_another(self, tag):
        m77 = merops_row("M77", **self.UNITS[tag])
        gene = gene_of(run([m77, pfam("PF11991")]))  # PF11991: Trp_DMAT
        assert (gene.protein_class, gene.role, gene.subclass) == ("dmats_prenyltransferase", "scaffold_biosynthesis", None)
        assert m77.evidence_id not in gene.evidence_ids  # the class's evidence is the Pfam domain; the M77 row is another class's
        assert "Other classes in its evidence: peptidase." in gene.summary

    def test_the_m77_row_alone_is_a_peptidase_and_the_order_of_the_class_map_decides_the_rest(self):
        m77 = merops_row("M77", **self.UNITS["AFUA_2G17990"])
        alone = gene_of(run([m77]))
        assert (alone.protein_class, alone.subclass, alone.role) == ("peptidase", "M77", "other_enzymatic")
        ids = [klass.id for klass in rc.load_resources().classes]
        assert ids.index("dmats_prenyltransferase") < ids.index("peptidase")


class TestCarboxylesteraseClass:
    """Card T486: PF00135 (COesterase, the carboxylesterase / cholinesterase family) is in the alpha/beta-hydrolase class, as
    Pfam's clan CL0028 has it, so a carboxylesterase whose only other evidence is a TCDB class 8 row and a MEROPS
    non-peptidase homologue (Af293's AFUA_7G01180: S09.979 acetylcholinesterase, 8.A.117) is no longer an accessory factor
    of a transport system. The numbers of the rows are the gene's own."""

    @staticmethod
    def afua_7g01180(*extra):
        homologue = merops_row("S09", homologue=True, merops_id="S09.979", name="acetylcholinesterase", identity=0.31, q_coverage=0.613, t_coverage=0.946)
        return [homologue, tc("8.A.117", tc_class="8"), pfam("PF00135", start=20, end=540), *extra]

    def test_the_class_map_names_the_family_and_its_version_moved(self):
        res = rc.load_resources()
        assert "PF00135" in res.klass("alpha_beta_hydrolase").any.pfam
        assert tuple(int(part) for part in res.versions["class_map"].split(".")) >= (1, 3, 0)  # T486 took 1.3.0 (T485: 1.4.0)
        ids = [k.id for k in res.classes]
        assert ids.index("alpha_beta_hydrolase") < ids.index("tcdb_accessory_factor")  # the domain class precedes the TCDB-only one

    def test_the_domain_class_wins_over_the_tcdb_accessory_factor(self):
        gene = gene_of(run(self.afua_7g01180()))
        assert gene.protein_class == "alpha_beta_hydrolase" and gene.role == "tailoring" and gene.level == "E3"
        assert gene.summary.startswith("Tailoring (E3). Class: alpha/beta hydrolase.")
        # before the card: no class from the domain, the TCDB accessory-factor class and no role (T477's outcome)
        without = [row for row in self.afua_7g01180() if row.feature_type != "domain"]
        before = gene_of(run(without))
        assert (before.protein_class, before.role) == ("tcdb_accessory_factor", "unknown_conserved")

    def test_the_integrity_label_is_the_genes_and_a_degraded_one_is_said(self):
        competent = gene_of(run(self.afua_7g01180(integrity("PF00135", "competent"))))
        assert (competent.protein_class, competent.integrity) == ("alpha_beta_hydrolase", "competent")
        degraded = gene_of(run(self.afua_7g01180(integrity("PF00135", "degraded"))))
        assert (degraded.protein_class, degraded.integrity) == ("alpha_beta_hydrolase", "degraded")
        # the gene with no rule row for the domain stays not_assessed, not competent
        assert gene_of(run(self.afua_7g01180())).integrity == "not_assessed"


def eggnog_cog(letter: str, gene: str = "G1", *, no_cog: bool = False, cog: str = "COG1020") -> AnnotationEvidence:
    """A ``cog_category`` row as eggNOG-mapper writes it since T478: eggNOG 7's ``S`` (no COG assigned: ``cog_assigned`` false), or
    a category of the COG NCBI's COG 2024 definition gives."""
    if no_cog:
        return ev(
            "eggnog_mapper", "cog_category", "S", gene, feature_label="no COG assigned (eggNOG 7 'S')",
            qualifiers={"value": "S", "from": "eggnog_category", "cog_assigned": False},
        )
    return ev(
        "eggnog_mapper", "cog_category", letter, gene, feature_label="a COG category",
        qualifiers={"value": cog, "from": "ncbi_cog_definition", "cog_name": "an NCBI COG", "rank": 1},
    )


class TestEggnogNoCogAssigned:
    """T478 (annotation pack 2026-10-28, comparison row A06): eggNOG 7 writes COG ``S`` for every orthologous group it maps to
    no COG, functional groups included, so the row says that no COG was assigned and informs no level
    (``never_informs_level`` ``qualifiers``). A category of a real COG (NCBI's COG 2024 definition) is a family row as before."""

    def test_a_gene_whose_only_row_is_the_no_cog_s_is_e5_unknown(self):
        gene = gene_of(run([eggnog_cog("S", no_cog=True)]))
        assert (gene.level, gene.role, gene.protein_class) == ("E5", "unknown", None)

    def test_a_category_of_a_real_cog_still_informs_e3(self):
        gene = gene_of(run([eggnog_cog("Q")]))
        assert (gene.level, gene.role) == ("E3", "unknown_conserved")
        # NCBI's own category S (a COG whose only category is S) is a real COG's category: it informs too
        gene = gene_of(run([eggnog_cog("S", cog="COG0001")]))
        assert (gene.level, gene.role) == ("E3", "unknown_conserved")

    def test_the_no_cog_s_beside_other_evidence_changes_nothing(self):
        other = ev("eggnog_mapper", "orthology_og", "OG1@4751|x")
        with_s = gene_of(run([other, eggnog_cog("S", no_cog=True)]))
        without = gene_of(run([other]))
        assert (with_s.level, with_s.role, with_s.evidence_ids) == (without.level, without.role, without.evidence_ids)
        assert with_s.summary == without.summary  # the summary's counts of informative rows leave it out

    def test_the_policy_names_the_qualifier_rule_and_the_row_alone_decides(self):
        res = rc.load_resources()
        assert res.policies["never_informs_level"]["qualifiers"] == {"cog_category": {"cog_assigned": [False]}}
        no_cog, real = rc.Row.of(eggnog_cog("S", no_cog=True)), rc.Row.of(eggnog_cog("Q"))
        assert not rc.informs_level(no_cog, "E3", res) and rc.informs_level(real, "E3", res)

    def test_a_mutant_that_ignores_the_qualifier_rule_is_caught(self, monkeypatch):
        module = mutant_reconcile(monkeypatch, "if wanted and _qualifier_matches(row, wanted):", "if False:")
        assert gene_of(run([eggnog_cog("S", no_cog=True)], module=module)).level == "E3"  # what the rule prevents
        assert gene_of(run([eggnog_cog("S", no_cog=True)])).level == "E5"

    @pytest.mark.parametrize(
        ("edit", "says"),
        [
            (("    cog_category: {cog_assigned: [false]}\n", "    cog_category: {cog_assigned: false}\n"), "never_informs_level qualifiers of cog_category"),
            (("    cog_category: {cog_assigned: [false]}\n", "    cog_category: {}\n"), "never_informs_level qualifiers of cog_category"),
            (("    cog_category: {cog_assigned: [false]}\n", "    cog_category: {cog_assigned: []}\n"), "never_informs_level qualifiers of cog_category"),
            (("    cog_category: {cog_assigned: [false]}\n", "    cog_group: {cog_assigned: [false]}\n"), "cog_group is no feature type"),
        ],
    )
    def test_a_malformed_qualifier_rule_is_refused(self, edit, says):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        assert edit[0] in text
        with pytest.raises(rc.ReconciliationResourceError) as refused:
            resources_with(policies=text.replace(*edit))
        assert says in str(refused.value)


# --------------------------------------------------------------------------- the switches of the decision cards


FIXTURES = REPO / "tests" / "fixtures" / "annotation" / "te_signatures"


@functools.cache
def te_signature_rows() -> dict[str, Any]:
    """The real rows of sixteen genes of the kept EBC Starship batch (``tests/fixtures/annotation/te_signatures/``): ``{case: {kept, rows}}``."""
    document = json.loads((FIXTURES / "rows.json").read_text(encoding="utf-8"))
    cases = {}
    for name, case in document["cases"].items():
        rows = [AnnotationEvidence.from_tsv_values(cells) for cells in case["rows"]]
        cases[name] = {"kept": case["kept"], "rows": rows, "locus_tag": case["locus_tag"]}
    return cases


def run_real(rows: list[AnnotationEvidence], res: rc.Resources | None = None):
    """Reconcile the one gene whose real rows these are (its own locus tag, sequence key and BGC), as the runner does."""
    first = rows[0]
    bgc = first.bgc_ids[0]
    return reconcile(
        [GeneInput(first.locus_tag, None, tuple(first.bgc_ids), str(first.seq_key), None)],
        [BgcContext(bgc, (first.locus_tag,), None)],
        {str(first.seq_key): list(rows)},
        {},
        ALL_DONE,
        bgc_searchers={"antismash_harvest", "context_ingest"},
        res=res or rc.load_resources(),
    ).genes[0]


@functools.cache
def class_map_before_t776() -> rc.Resources:
    """The package's resources with the class map as it was before T776 (no domesticated class, no signature table): what the batch recorded."""
    text = (RESOURCES / rc.CLASS_MAP_FILE).read_text()
    start, end = text.index("  - id: domesticated_transposase\n"), text.index("  - id: transposable_element\n")
    text = text[:start] + text[end:]
    line = "        signature_table: {file: tf/te_signatures_added.tsv, kind: te_specific}\n"
    assert text.count(line) == 1
    return resources_with(class_map=without_fallback(text.replace(line, "")))


def without_fallback(class_map_text: str) -> str:
    """The class map without T788's ``fallback`` block of ``transposable_element`` (the four signatures give no class)."""
    block = "      fallback:\n        signature_table: {file: tf/te_signatures_added.tsv, kind: te_fallback}\n"
    assert class_map_text.count(block) == 1
    comment = next(line for line in class_map_text.splitlines(keepends=True) if line.lstrip().startswith("# Ranked below every functional class and every confirmed E1 reference: the CCHC zinc knuckle"))
    return class_map_text.replace(comment, "").replace(block, "")


class TestTransposableElementSignatures:
    """T776 (the user's decisions of 2026-11-11, "follow recommendations"): the TE class reads the transposable-element signatures its Pfam table
    missed, from ``resources/tf/te_signatures_added.tsv`` (kept apart from the TF annotator's ``te_domains.tsv``). Q1: the nine Pfam families and
    three InterPro entries under "not in the table" and IPR001878 are TE-specific and join ``transposable_element``; the twelve ambiguous
    signatures stayed out. Q2: a domesticated-transposase family (CENP-B) takes ``te_derived`` and its class label says so.

    T788 (the user, 2026-11-12: "include these two CCHC knuckle and RNase H signatures in TE classes") reverses four of the twelve: the CCHC zinc knuckle
    (PF00098, IPR001878) and the RNase H domain (PF00075, IPR002156) are ``te_fallback`` now (the user's answer, "Rank below functional": they give
    ``transposable_element`` only for a gene with NO other class), so eight signatures stay ``excluded`` (chromo and chromo shadow,
    BRCT, the two ZBED1 RNase-like domains, the PIF1-like helicase, Piwi) and the broad structural superfamilies (the RNase H-like IPR012337 / IPR036397, the
    CCHC superfamily IPR036875) are in no table and match no class. The cases are the real rows of sixteen genes of the kept EBC batch, cut down to the rows
    that decide them; each ``kept`` is what the batch recorded before T776."""

    PFAM = ("PF03184", "PF13358", "PF05699", "PF14214", "PF25597", "PF22936", "PF30863", "PF30901", "PF16297")
    INTERPRO = ("IPR038717", "IPR047655", "IPR001584")
    DOMESTICATED = ("IPR050863",)
    #: Two families added after a check of the literature, kind te_specific, each with the reference that was checked through doi.org in its reason, signed by the review of the family classes
    #: (the BED zinc-finger family IPR052035 was checked and left out: the list of transcription factors holds the BED domain, so five genes it calls regulators would flip).
    LATER = ("IPR045249", "IPR053134")
    #: The four signatures moved from ``excluded`` to ``te_fallback`` (CCHC zinc knuckle, RNase H domain).
    MOVED = ("PF00098", "IPR001878", "PF00075", "IPR002156")
    MOVED_PFAM, MOVED_INTERPRO = ("PF00098", "PF00075"), ("IPR001878", "IPR002156")
    #: The eight that stay out (the twelve judged ambiguous less the four above).
    EXCLUDED = ("IPR000953", "IPR023780", "PF00385", "PF00533", "PF27041", "PF27039", "PF05970", "PF02171")
    #: The broad structural superfamilies of the same folds: in no table, so they match no class.
    BROAD_FOLDS = ("IPR012337", "IPR036397", "IPR036875", "IPR043502")

    @staticmethod
    def table() -> list[dict[str, str]]:
        lines = [line.split("\t") for line in (RESOURCES / "tf" / "te_signatures_added.tsv").read_text().splitlines() if line.strip()]
        return [dict(zip(lines[0], cells, strict=True)) for cells in lines[1:]]

    @staticmethod
    def with_table(text: str) -> rc.Resources:
        return rc.parse_resources(
            (RESOURCES / rc.POLICIES_FILE).read_text(),
            (RESOURCES / rc.CLASS_MAP_FILE).read_text(),
            (RESOURCES / rc.KO_FILE).read_text(),
            (RESOURCES / "tf" / "te_domains.tsv").read_text(),
            (RESOURCES / "kegg" / "ko_specificity.tsv").read_text(),
            te_signatures_text=text,
        )

    # ------------------------------------------------------------------------------------------------ the signed table
    def test_the_table_holds_the_signed_signatures_and_nothing_else(self):
        rows = self.table()
        by_kind = {kind: sorted(r["accession"] for r in rows if r["kind"] == kind) for kind in rc.TE_SIGNATURE_KINDS}
        assert by_kind["te_specific"] == sorted((*self.PFAM, *self.INTERPRO, *self.LATER))
        assert by_kind["te_fallback"] == sorted(self.MOVED)
        assert by_kind["domesticated"] == sorted(self.DOMESTICATED)
        assert by_kind["excluded"] == sorted(self.EXCLUDED)
        assert {r["curation_status"] for r in rows} == {"confirmed"}  # every row is signed
        assert all(r["reason"] and not re.search(r"\bT\d{2,4}\b", r["reason"]) for r in rows)  # the reason states the rule, and a flag prints it
        later = [r for r in rows if r["accession"] in self.LATER]
        assert len(later) == 2 and [r["db"] for r in later] == ["InterPro"] * 2
        assert all("doi:10." in r["reason"] and "checked through doi.org" in r["reason"] for r in later)
        moved = [r for r in rows if r["accession"] in self.MOVED]
        assert len(moved) == 4 and all(r["kind"] == "te_fallback" and "ranked below every functional class" in r["reason"] for r in moved)
        assert not any("ranked below every functional class" in r["reason"] for r in rows if r["accession"] not in self.MOVED)
        assert {r["accession"] for r in rows if r["kind"] == "excluded"} == set(self.EXCLUDED) and len(self.EXCLUDED) == 8
        assert [r["db"] for r in rows if r["accession"] in self.INTERPRO or r["accession"] in self.DOMESTICATED] == ["InterPro"] * 4
        assert {r["interpro_release"] for r in rows} == {"110.0"} and {r["pfam_release"] for r in rows if r["db"] == "Pfam"} == {"38.2"}

    def test_a_domesticated_row_quotes_interpros_words_and_no_other_row_claims_it(self):
        domesticated = [r for r in self.table() if r["kind"] == "domesticated"]
        assert [r["description"] for r in domesticated] == ["Centromere and Transposable Element-Derived Protein"]
        assert "Centromere and Transposable Element-Derived Protein" in domesticated[0]["kind_basis"] and "CENP-B" in domesticated[0]["kind_basis"]
        assert all(not r["kind_basis"] for r in self.table() if r["kind"] != "domesticated")

    def test_the_table_is_kept_apart_from_the_tf_annotators_table(self):
        from funsuite_bgc_np.bgc_annotate.tf import load_te_domains

        te = load_te_domains()
        assert len(te) == 147 and not te & {r["accession"] for r in self.table()}  # the TF annotator's te_confusable discount reads this one only
        assert te == rc._te_table((RESOURCES / "tf" / "te_domains.tsv").read_text())

    def test_the_classes_match_the_kinds_and_nothing_matches_an_excluded_signature(self):
        res = rc.load_resources()
        te, domesticated = res.klass("transposable_element"), res.klass("domesticated_transposase")
        assert set(self.PFAM) <= te.any.pfam and not set(self.MOVED_PFAM) & te.any.pfam  # T788: the four are not among the class's top-ranked identifiers ...
        assert set(self.INTERPRO) | set(self.LATER) == te.any.interpro and not set(self.DOMESTICATED) & te.any.interpro
        assert "IPR052035" not in te.any.interpro  # the BED zinc-finger family stays out: the transcription-factor list holds the BED domain
        assert te.fallback is not None and te.fallback.pfam == set(self.MOVED_PFAM) and te.fallback.interpro == set(self.MOVED_INTERPRO)  # ... but its fallback ones
        assert [k.id for k in res.classes if k.fallback is not None] == ["transposable_element"]
        assert set(self.DOMESTICATED) == domesticated.any.interpro and not domesticated.any.pfam
        # T826 (the user's decisions of 2026-11-20): the chromodomain entries are the class `chromatin_reader`'s (a role dna_chromatin); no other class of the map matches a signature T776 left out
        taken_by_t826 = {"chromatin_reader": {"IPR000953", "IPR023780"}}
        for klass in res.classes:
            for matcher in (klass.any, *klass.all, *([klass.none] if klass.none else []), *([klass.fallback] if klass.fallback else [])):
                assert not (set(self.EXCLUDED) - taken_by_t826.get(klass.id, set())) & (matcher.pfam | matcher.interpro), klass.id
                assert not set(self.BROAD_FOLDS) & (matcher.pfam | matcher.interpro), klass.id
        assert (te.role, domesticated.role) == ("te_derived", "te_derived")
        ids = [k.id for k in res.classes]
        assert ids.index("starship_captain") < ids.index("domesticated_transposase") < ids.index("transposable_element") < ids.index("transcription_factor")

    def test_the_label_of_a_domesticated_family_says_so(self):
        label = rc.load_resources().klass("domesticated_transposase").label
        assert "domesticated-transposase family" in label and "transposable-element-derived" in label
        assert "domesticated" not in rc.load_resources().klass("transposable_element").label

    def test_the_class_map_version_moved_and_the_table_is_in_the_reconciliation_version(self):
        res = rc.load_resources()
        assert tuple(int(part) for part in res.versions["class_map"].split(".")) >= (1, 10, 0)
        text = (RESOURCES / "tf" / "te_signatures_added.tsv").read_text()
        changed = self.with_table(text.replace("Helitron helicase-like domain at N-terminus", "Helitron helicase-like domain"))
        assert changed.te_signatures_sha256 != res.te_signatures_sha256 and changed.class_map_sha256 != res.class_map_sha256
        values = rc.thresholds()
        assert rc.reconciliation_version(changed, values) != rc.reconciliation_version(res, values)
        assert self.with_table(text).class_map_sha256 == res.class_map_sha256  # the same table is the same version

    @pytest.mark.parametrize(
        ("edit", "message"),
        [
            (lambda t: t.replace("\tte_specific\t", "\tspecific\t", 1), "kind 'specific'"),
            (lambda t: t.replace("\tconfirmed\t", "\tsigned\t", 1), "curation_status"),
            (lambda t: t + t.splitlines()[1] + "\n", "listed twice"),
            (lambda t: t.replace("PF03184\tPfam", "PF00078\tPfam", 1), "in te_domains.tsv already"),
            (lambda t: t.replace("PF03184\tPfam", "IPR000001\tPfam", 1), "is no 'Pfam' accession"),
            (lambda t: t.replace("accession\tdb", "accession\tdatabase", 1), "the columns are"),
            (lambda t: t.replace(t.splitlines()[13].split("\t")[7], "", 1), "quotes InterPro's words"),
        ],
    )
    def test_the_reader_refuses_a_table_that_breaks_its_rules(self, edit, message):
        text = (RESOURCES / "tf" / "te_signatures_added.tsv").read_text()
        assert text.splitlines()[13].startswith("IPR050863\t")  # the domesticated row
        te = rc._te_table((RESOURCES / "tf" / "te_domains.tsv").read_text())
        with pytest.raises(rc.ReconciliationResourceError, match=re.escape(message)):
            rc._te_signatures(edit(text), te)

    def test_a_class_map_cannot_name_an_unknown_table_a_kind_that_matches_nothing_or_a_stray_key(self):
        text = (RESOURCES / rc.CLASS_MAP_FILE).read_text()
        for old, new, message in (
            ("kind: te_specific}", "kind: excluded}", "signature_table kind 'excluded'"),
            ("kind: te_specific}", "kind: other}", "signature_table kind 'other'"),
            ("file: tf/te_signatures_added.tsv, kind: te_specific", "file: tf/other.tsv, kind: te_specific", "unknown signature_table tf/other.tsv"),
            ("{file: tf/te_signatures_added.tsv, kind: te_specific}", "{file: tf/te_signatures_added.tsv}", "signature_table is"),
        ):
            assert text.count(old) == 1, old
            with pytest.raises(rc.ReconciliationResourceError, match=re.escape(message)):
                resources_with(class_map=text.replace(old, new))

    @pytest.mark.integration
    def test_every_name_type_and_integrated_entry_is_the_installed_interpro_110(self):
        """With InterProScan 6.0.3.0 installed (``funsuite setup --tools interproscan``) the table's words are its InterPro 110.0 / Pfam 38.2 entries."""
        from funsuite_bgc_np.interproscan import interproscan_dir

        entries_file = interproscan_dir() / "data" / "interpro" / "110.0" / "entries.json"
        if not entries_file.is_file():
            pytest.skip(f"InterPro 110.0 is not installed ({entries_file}): funsuite setup --tools interproscan")
        entries = json.loads(entries_file.read_text(encoding="utf-8"))
        for row in self.table():
            entry = entries[row["accession"]]
            assert (row["db"], row["name"], row["description"], row["entry_type"], row["integrated_in"]) == (
                entry["database"], entry["name"], entry["description"], entry["type"], entry["integrated"] or "",
            ), row["accession"]  # fmt: skip

    # ------------------------------------------------------------------------------------------------ the real genes
    @staticmethod
    def case(name: str) -> dict[str, Any]:
        return te_signature_rows()[name]

    def test_the_cut_down_rows_reproduce_what_the_batch_recorded_before_the_card(self):
        before = class_map_before_t776()
        for name, case in te_signature_rows().items():
            gene = run_real(case["rows"], before)
            expected = case["kept"]["role"]
            if expected == "unknown_conserved" and gene.role == "other_enzymatic":
                # T825 (P20, the user's decision of 2026-11-20): the batch recorded this gene before the enzyme rule; a gene with an enzyme sign (here the KofamScan KO's EC) now takes other_enzymatic
                assert "enzyme evidence with no role-giving class (P20)" in gene.summary, name
                expected = "other_enzymatic"
            if expected == "unknown_conserved" and gene.role == "dna_chromatin":
                # T826 (the user's decisions of 2026-11-20): a chromodomain or BRCT entry is a chromatin or DNA-maintenance protein, the role dna_chromatin (the TE classes are the ones this test is about)
                assert gene.protein_class in ("chromatin_reader", "dna_repair_replication_protein"), name
                assert name in ("chromo_only", "brct_only"), name
                continue
            assert (gene.role, gene.protein_class) == (expected, case["kept"]["protein_class"]), name

    @pytest.mark.parametrize(
        ("name", "was", "signature"),
        [
            ("pfam_addition", "unknown_conserved", "PF14214"),
            ("pfam_peg10", "unknown_conserved", "PF30863"),
            ("interpro_ncbifam", "unknown_conserved", "IPR047655"),
            ("integrase_prosite", "unknown_conserved", "IPR001584"),
        ],
    )
    def test_a_te_specific_signature_gives_te_derived_where_the_pfam_table_gave_nothing(self, name, was, signature):
        case = self.case(name)
        assert case["kept"]["role"] == was
        gene = run_real(case["rows"])
        assert (gene.role, gene.protein_class, gene.level) == ("te_derived", "transposable_element", "E3"), name
        assert any(signature in (row.feature_id, row.qualifiers.get("interpro")) for row in case["rows"])  # the added signature is in the gene's rows
        assert gene.summary.startswith("Transposable-element-derived (E3). Class: transposable-element-derived protein (")

    def test_an_interpro_entry_matches_the_row_of_any_member_not_only_pfam(self):
        # IPR047655 is NCBIFAM's: with the Pfam DDE rows of the same gene left out the NCBIFAM row alone gives the class
        rows = self.case("interpro_ncbifam")["rows"]
        ncbifam = [row for row in rows if row.qualifiers.get("interpro") == "IPR047655"]
        assert [row.qualifiers["member"] for row in ncbifam] == ["NCBIFAM"]
        gene = run_real(ncbifam)
        assert (gene.role, gene.protein_class) == ("te_derived", "transposable_element")
        # IPR001584 through a PROSITE profile: no Pfam rve (PF00665) is in the gene
        integrase = self.case("integrase_prosite")["rows"]
        assert not any(row.feature_id == "PF00665" for row in integrase)
        assert [row.qualifiers["member"] for row in integrase if row.qualifiers.get("interpro") == "IPR001584"] == ["PROSITE profiles"]
        assert run_real(integrase).protein_class == "transposable_element"

    def test_the_signed_rows_decide_not_the_class_map_alone(self):
        # the same gene, the same class map, a table that lists the signature as excluded: the gene is unknown_conserved again
        text = (RESOURCES / "tf" / "te_signatures_added.tsv").read_text()
        row = next(line for line in text.splitlines() if line.startswith("PF14214\t"))
        moved = row.replace("\tte_specific\t", "\texcluded\t")
        assert moved != row
        gene = run_real(self.case("pfam_addition")["rows"], self.with_table(text.replace(row, moved)))
        assert (gene.role, gene.protein_class) == ("unknown_conserved", None)

    def test_a_domesticated_family_is_te_derived_and_the_class_label_says_so(self):
        case = self.case("domesticated")
        assert case["kept"]["role"] == "unknown_conserved"
        gene = run_real(case["rows"])
        assert (gene.role, gene.protein_class, gene.level) == ("te_derived", "domesticated_transposase", "E3")
        assert "Class: transposable-element-derived protein of a domesticated-transposase family (CENP-B-like)." in gene.summary
        # PF03184 is TE-specific too: the second class is named, the first class by precedence is the domesticated one
        assert "Other classes in its evidence: transposable-element-derived protein (transposase, integrase or reverse transcriptase)." in gene.summary
        # the InterPro entry alone (its PANTHER family row) gives the same class
        panther = [row for row in case["rows"] if row.qualifiers.get("interpro") == "IPR050863"]
        assert [row.qualifiers["member"] for row in panther] == ["PANTHER"]
        assert run_real(panther).protein_class == "domesticated_transposase"

    def test_a_tf_call_on_a_domesticated_transposase_family_gives_way_to_the_te_class(self):
        # SSB002322.1_g00820: a Psq DNA-binding domain (IPR007889, a te_confusable DBD of the PI's TF list) the TF annotator calls a tf at E3, and the CENP-B family
        case = self.case("domesticated_and_tf")
        assert (case["kept"]["role"], case["kept"]["protein_class"]) == ("regulation", "transcription_factor")
        tf_row = next(row for row in case["rows"] if row.feature_type == "tf_candidate")
        assert (tf_row.feature_id, tf_row.level_hint) == ("tf", "E3")  # the TF annotator's call is unchanged: kept apart from te_domains.tsv
        gene = run_real(case["rows"])
        assert (gene.role, gene.protein_class, gene.level) == ("te_derived", "domesticated_transposase", "E3")
        assert "Other classes in its evidence: transcription factor" in gene.summary  # said, never silent
        # without the TE signatures the TF class is the gene's again
        without = [row for row in case["rows"] if row.qualifiers.get("interpro") != "IPR050863" and row.feature_id not in ("PF03184", "PF05225")]
        assert {row.feature_id for row in without} >= {"tf"} and run_real(without).protein_class != "domesticated_transposase"

    def test_a_zbed_like_gene_takes_the_hat_dimerisation_region_and_not_the_zbed1_rnase_like_domains(self):
        case = self.case("hat_zbed_like")
        assert (case["kept"]["role"], case["kept"]["protein_class"]) == ("regulation", "transcription_factor")
        assert {"PF05699", "PF27039", "PF27041"} <= {row.feature_id for row in case["rows"]}
        gene = run_real(case["rows"])
        assert (gene.role, gene.protein_class) == ("te_derived", "transposable_element")
        # the two excluded ZBED1 RNase-like domains (and the BED finger) alone: no TE class, the gene stays what it was
        rnase_like = [row for row in case["rows"] if row.feature_id not in ("PF05699",) and row.qualifiers.get("interpro") != "IPR008906"]
        assert {"PF27039", "PF27041"} <= {row.feature_id for row in rnase_like}
        alone = run_real(rnase_like)
        assert (alone.role, alone.protein_class) == ("regulation", "transcription_factor")

    def test_a_class_from_a_peptidase_family_gives_way_to_the_retrotransposon_polyprotein_class(self):
        case = self.case("peptidase_a11")
        assert (case["kept"]["role"], case["kept"]["protein_class"]) == ("other_enzymatic", "peptidase")
        merops = next(row for row in case["rows"] if row.feature_type == "peptidase_family")
        assert (merops.feature_id, merops.feature_label) == ("A11", "A11 Copia transposon endopeptidase")  # MEROPS's own words
        gene = run_real(case["rows"])
        assert (gene.role, gene.protein_class) == ("te_derived", "transposable_element")
        assert "Other classes in its evidence: peptidase." in gene.summary

    def test_a_starship_captain_stays_the_captain_whatever_te_family_it_carries(self):
        case = self.case("starship_captain")
        assert {"PF03184", "IPR050863"} <= {row.feature_id for row in case["rows"]} | {row.qualifiers.get("interpro") for row in case["rows"]}
        gene = run_real(case["rows"])
        assert (gene.role, gene.protein_class) == ("starship_machinery", "starship_captain") == (case["kept"]["role"], case["kept"]["protein_class"])
        assert "Other classes in its evidence:" in gene.summary and "domesticated-transposase family" in gene.summary

    @pytest.mark.parametrize("name", ["chromo_only", "brct_only"])
    def test_an_ambiguous_signature_alone_does_not_give_te_derived(self, name):
        case = self.case(name)
        gene = run_real(case["rows"])
        assert (case["kept"]["role"], case["kept"]["protein_class"]) == ("unknown_conserved", None)
        # T826: no TE class; the chromodomain and the BRCT entry are a chromatin reader and a DNA-maintenance protein now (the role dna_chromatin)
        assert (gene.role, gene.protein_class) == ("dna_chromatin", {"chromo_only": "chromatin_reader", "brct_only": "dna_repair_replication_protein"}[name])
        assert gene.role != "te_derived" and any(row.feature_id in self.EXCLUDED or row.qualifiers.get("interpro") in self.EXCLUDED for row in case["rows"])

    # ------------------------------------------------------------------------------------------------ T788: the CCHC knuckle and the RNase H domain
    @pytest.mark.parametrize(
        ("name", "signatures"),
        [("cchc_knuckle", ("PF00098", "IPR001878")), ("rnase_h_domain", ("PF00075", "IPR002156"))],
    )
    def test_t788_the_cchc_knuckle_and_the_rnase_h_domain_give_the_te_class_to_a_gene_with_no_other_class(self, name, signatures):
        """The user (2026-11-12): "include these two CCHC knuckle and RNase H signatures in TE classes", ranked below every functional class. A real gene of the kept batch that carried one of
        them and nothing else that gives a class was ``unknown_conserved``; it is ``transposable_element`` / ``te_derived`` now, at E3 (the table's row is an E3 domain row), and keeps the name
        its InterPro entry gave it."""
        case = self.case(name)
        assert (case["kept"]["role"], case["kept"]["protein_class"]) == ("unknown_conserved", None)
        assert set(signatures) <= {row.feature_id for row in case["rows"]} | {row.qualifiers.get("interpro") for row in case["rows"]}
        gene = run_real(case["rows"])
        assert (gene.role, gene.protein_class, gene.level) == ("te_derived", "transposable_element", "E3")
        assert gene.summary.startswith("Transposable-element-derived (E3). Class: transposable-element-derived protein (")
        assert "outranked" not in gene.summary
        assert gene.predicted_product == case["kept"]["predicted_product"] and gene.predicted_product != "hypothetical protein"  # the naming ladder is unchanged: no name is lost
        # before the card (the class map without the fallback: the four signatures in no class) the same rows give the class nothing
        before = run_real(case["rows"], resources_with(class_map=without_fallback((RESOURCES / rc.CLASS_MAP_FILE).read_text())))
        assert (before.role, before.protein_class) == ("unknown_conserved", None)

    @pytest.mark.parametrize("signature", MOVED)
    def test_t788_each_of_the_four_signatures_alone_gives_the_class(self, signature):
        """Each of the four, as the one signature of a gene (a Pfam family as the domain row of its own, an InterPro entry through the row of ANY member integrated in it)."""
        gene = gene_of(run(self.signature_rows(signature)))
        assert (gene.role, gene.protein_class) == ("te_derived", "transposable_element"), signature

    @staticmethod
    def signature_rows(signature: str) -> list[AnnotationEvidence]:
        if signature.startswith("PF"):
            return [pfam(signature)]
        return [ev("interproscan_ingest", "domain", "PS50158" if signature == "IPR001878" else "PS50879", "G1", qualifiers={"member": "PROSITE profiles", "interpro": signature})]

    def test_t788_the_broad_rnase_h_like_superfamily_alone_is_no_te_call(self):
        """The RNase H-like superfamily (IPR012337, IPR036397, SSF53098) is in no table: an exonuclease keeps what it was. The user moved the RNase H DOMAIN signatures, not the fold."""
        case = self.case("rnase_h_like_superfamily_only")
        ids = {row.feature_id for row in case["rows"]} | {row.qualifiers.get("interpro") for row in case["rows"]}
        assert {"IPR012337", "IPR036397"} <= ids and not ids & set(self.MOVED)
        gene = run_real(case["rows"])
        assert (gene.role, gene.protein_class) == ("unknown_conserved", None) == (case["kept"]["role"], case["kept"]["protein_class"])
        assert gene.predicted_product == "3'-5' exonuclease domain-containing protein"  # the InterPro name of its domain row (the batch's name came from rows the case leaves out)

    def test_t788_the_bare_broad_fold_rows_give_nothing_the_signature_row_adds_the_class(self):
        """A/B on one real gene: with its two RNase H domain signatures taken out of the rows the gene keeps its broad-fold rows and is not a TE protein; with them it is."""
        rows = self.case("rnase_h_domain")["rows"]
        broad_only = [row for row in rows if row.feature_id not in ("PF00075",) and row.qualifiers.get("interpro") != "IPR002156"]
        assert {"IPR012337", "IPR036397"} <= {row.qualifiers.get("interpro") for row in broad_only} | {row.feature_id for row in broad_only}
        assert run_real(broad_only).protein_class != "transposable_element"
        assert run_real(rows).protein_class == "transposable_element"

    # ------------------------------------------------------------------------------------------------ T788: "Rank below functional"
    @staticmethod
    def e1_methyltransferase_reference() -> AnnotationEvidence:
        """A confirmed E1 reference whose EC 2.1.1.- lies in the group that defines the class ``methyltransferase`` (P1, T534): the class of an E1 reference."""
        row = ref("G1", accession="P00001", ec=["2.1.1.-"])
        return row.model_copy(update={"qualifiers": {**row.qualifiers, "accession": "P00001"}})

    @pytest.mark.parametrize("signature", MOVED)
    @pytest.mark.parametrize(
        ("label", "other_rows", "klass", "role"),
        [
            ("a TF call at E3", [("tf",)], "transcription_factor", "regulation"),
            ("a functional domain family (P450, PF00067)", [("pfam", "PF00067")], "cytochrome_p450", "tailoring"),
            ("the class of an E1 reference (EC 2.1.1.-, T534)", [("pfam", "PF99999"), ("e1",)], "methyltransferase", "tailoring"),
        ],
    )
    def test_t788_the_four_signatures_rank_below_a_functional_class(self, signature, label, other_rows, klass, role):
        """The user's answer of 2026-11-12, "Rank below functional": the CCHC zinc knuckle and the RNase H domain give ``transposable_element`` only when the gene has no other class (a functional
        family, a TF call, an E1 reference's class). With another class the gene keeps its class and role, no conflict is raised, and the summary says the signature was outranked."""
        rows = list(self.signature_rows(signature))
        for spec in other_rows:
            if spec[0] == "tf":
                rows.append(ev("transcription_factors", "tf_candidate", "tf", "G1", heuristic=True))
            elif spec[0] == "pfam":
                rows.append(pfam(spec[1]))
            else:
                rows.append(self.e1_methyltransferase_reference())
        gene = gene_of(run(rows))
        assert (gene.protein_class, gene.role) == (klass, role), label
        assert not gene.conflicts, label
        label_te = rc.load_resources().klass("transposable_element").label
        assert f"The signature {signature} of the class {label_te} ranks below a functional class and is outranked by the class " in gene.summary, label
        assert "(§6.1 rule 3)" in gene.summary
        assert "Other classes in its evidence" not in gene.summary  # the outranked signature is not listed as a class of the gene
        assert all(row.evidence_id in gene.evidence_ids for row in self.signature_rows(signature))  # the signature's own row is cited as evidence of the gene

    def test_t788_without_the_other_class_the_same_signature_gives_the_te_class(self):
        """The A/B of the test above: the same signature row, nothing else, gives the class (and the same row with the table as T776 left it gives none)."""
        for signature in self.MOVED:
            assert gene_of(run(self.signature_rows(signature))).protein_class == "transposable_element", signature

    def test_t788_the_other_te_signatures_keep_their_top_rank(self):
        """Every other signature of the class keeps its place in the class map's order: with a TF call at E3 the class is still ``transposable_element`` (the Pfam table's PF00078 and the
        T776 additions PF14214, IPR001584); the CENP-B family (``domesticated_transposase``) too. A gene that carries one of them AND a fallback signature has the class by the top-ranked one,
        and the summary says nothing of an outranked signature."""
        tf = ev("transcription_factors", "tf_candidate", "tf", "G1", heuristic=True)
        for top in ("PF00078", "PF14214", "PF03184"):
            gene = gene_of(run([pfam(top), tf]))
            assert (gene.role, gene.protein_class) == ("te_derived", "transposable_element"), top
            both = gene_of(run([pfam(top), pfam("PF00098")]))
            assert both.protein_class == "transposable_element" and "outranked" not in both.summary, top
        domesticated = gene_of(run([ev("interproscan_ingest", "domain", "PTHR46888", "G1", qualifiers={"member": "PANTHER", "interpro": "IPR050863"}), tf]))
        assert (domesticated.role, domesticated.protein_class) == ("te_derived", "domesticated_transposase")

    # ------------------------------------------------------------------------------------------------ T788: "Also an E1 reference"
    @staticmethod
    def e1_reference(accession: str = "P40009", ec: list[str] | None = None, **fields: Any) -> AnnotationEvidence:
        """A confirmed E1 Swiss-Prot Fungi reference (``ec``: its EC numbers; EC 3.1.26.4 is RNase H1, which no class of the class map is defined by)."""
        row = ref("G1", accession=accession, ec=ec or [], **fields)
        return row.model_copy(update={"qualifiers": {**row.qualifiers, "accession": accession}})

    @pytest.mark.parametrize(
        ("label", "signature", "reference_fields"),
        [
            ("an RNase H domain protein with an RNH1 reference (EC 3.1.26.4)", "PF00075", {"ec": ["3.1.26.4"]}),
            ("the RNase H domain, InterPro entry only", "IPR002156", {"ec": ["3.1.26.4"]}),
            ("a Gis2/CNBP-like CCHC protein with a characterized reference and no EC", "PF00098", {}),
            ("the CCHC knuckle, InterPro entry only", "IPR001878", {}),
            ("a reference with no shown activity (it still gives the level E1)", "PF00098", {"activity": False}),
        ],
    )
    def test_t788_the_four_signatures_yield_to_a_confirmed_e1_reference_whatever_its_function(self, label, signature, reference_fields):
        """The user's answer of 2026-11-12, "Also an E1 reference": the four signatures apply only when the gene has no other class AND no confirmed E1 reference (reconciliation's own ``e1_rows``: the
        reference P1, T534 and T468 count as a characterized reference giving E1, whether or not it maps to a class). The gene gets what it would get without them: the role, class, level, reaction class and every
        other field of the same gene without the signature row, but the summary and the evidence ids (the sentence and the signature's row). No conflict is raised."""
        reference = self.e1_reference(**reference_fields)
        gene = gene_of(run([*self.signature_rows(signature), reference]))
        without = gene_of(run([pfam("PF99999"), reference]))  # the same gene before T788: the reference and a Pfam domain no class names
        role = "other_enzymatic" if reference_fields.get("ec") else "other_cellular"  # T825: an E1 reference that shows an activity with an EC is evidence that the gene is an enzyme (P20, A1 and A2); T826: with no enzyme sign it is a known function that is no enzyme's (step 4d)
        assert (gene.role, gene.protein_class, gene.level) == (without.role, without.protein_class, without.level) == (role, None, "E1"), label
        assert not gene.conflicts, label
        a, b = gene.model_dump(mode="json"), without.model_dump(mode="json")
        assert {key for key in a if a[key] != b[key]} <= {"summary", "evidence_ids", "support_items", "informative_rows"}, label
        label_te = rc.load_resources().klass("transposable_element").label
        assert f"The signature {signature} of the class {label_te} ranks below a characterized (E1) reference and is outranked by the characterized reference Swiss-Prot Fungi:P40009 (reference P40009) (§6.1 rule 3)." in gene.summary
        assert all(row.evidence_id in gene.evidence_ids for row in self.signature_rows(signature)) and reference.evidence_id in gene.evidence_ids

    def test_t788_an_e3_reference_a_kofamscan_ko_or_a_class_less_family_does_not_outrank(self):
        """Weaker evidence still moves ("Weaker evidence (e.g. the KofamScan ribonuclease HI at E3) still moves"): a reference at E3 (an E1 candidate under the thresholds, or a hit at identity 0.5), a
        KofamScan-assigned KO (the K03469 case, a real gene below) and a domain no class names do not keep the signature from giving its class."""
        for weak in (
            ref("G1", accession="P2", e1=False, identity=0.5),
            ref("G1", accession="P3", e1=False, identity=0.95),
            ev("kofamscan", "kegg_ko", "K03469", "G1", level_hint="E3", feature_label="ribonuclease HI [EC:3.1.26.4]"),
            pfam("PF99999"),
        ):
            gene = gene_of(run([pfam("PF00075"), weak]))
            assert (gene.role, gene.protein_class) == ("te_derived", "transposable_element"), weak.feature_id
            assert "outranked" not in gene.summary

    def test_t788_the_other_te_signatures_still_beat_an_e1_reference(self):
        """As before the card: a top-ranked TE signature (the Pfam table's PF00078, the T776 additions PF14214 and IPR001584, the CENP-B family) names the class whatever the reference is; the E1 reference
        gives the level and the reaction class."""
        reference = self.e1_reference(ec=["3.1.26.4"])
        for top in ("PF00078", "PF14214", "PF03184"):
            gene = gene_of(run([pfam(top), reference]))
            assert (gene.role, gene.protein_class, gene.level) == ("te_derived", "transposable_element", "E1"), top
            assert "outranked" not in gene.summary
        both = gene_of(run([pfam("PF00078"), pfam("PF00075"), reference]))  # the fallback signature beside a top-ranked one: the class by the top-ranked one, nothing said of an outranked signature
        assert (both.role, both.protein_class) == ("te_derived", "transposable_element") and "outranked" not in both.summary
        domesticated = gene_of(run([ev("interproscan_ingest", "domain", "PTHR46888", "G1", qualifiers={"member": "PANTHER", "interpro": "IPR050863"}), reference]))
        assert (domesticated.role, domesticated.protein_class) == ("te_derived", "domesticated_transposase")

    def test_t788_an_e1_candidate_that_p1_does_not_confirm_does_not_outrank(self):
        """The reference must be CONFIRMED (reconciliation's ``e1_rows``): an E1 candidate that P1 does not confirm counts as family evidence, not E1. Here a degraded catalytic domain (P16, T438) blocks the
        candidate ("not E1: integrity degraded"), so the gene has no confirmed reference and the signature gives its class; with the domain competent the reference is E1 and outranks it."""
        blocked = gene_of(run([pfam("PF00075"), self.e1_reference(ec=["3.1.26.4"]), pfam("PF99998"), integrity("PF99998", "degraded")]))
        assert (blocked.role, blocked.protein_class) == ("te_derived", "transposable_element") and blocked.level != "E1"
        assert "not E1: integrity degraded (PF99998" in blocked.summary and "outranked" not in blocked.summary
        confirmed = gene_of(run([pfam("PF00075"), self.e1_reference(ec=["3.1.26.4"]), pfam("PF99998"), integrity("PF99998", "competent")]))
        assert (confirmed.role, confirmed.protein_class, confirmed.level) == ("other_enzymatic", None, "E1") and "outranked by the characterized reference" in confirmed.summary  # T825: its EC makes it an enzyme (P20)

    def test_t788_any_other_class_outranks_at_any_level_and_a_class_that_is_dropped_does_not(self):
        """Any other class outranks, at any level (the user's words: "only when the gene has no other protein class"): a P450 domain row at E4 names the class and the gene has no role, the E3 signature
        does not take it back. A class that reconciliation drops (a TC family on a protein with no transmembrane segment, P7) or never names (a MEROPS family under T340's floor, T477) is no class
        found, so the signature gives its class."""
        weak = ev("interproscan_ingest", "domain", "PF00067", "G1", q_start=10, q_end=200, level_hint="E4", qualifiers={"member": "Pfam"})
        gene = gene_of(run([pfam("PF00098"), weak]))
        assert (gene.protein_class, gene.role) == ("cytochrome_p450", "unknown_conserved") and "ranks below a functional class" in gene.summary
        dropped = gene_of(run([pfam("PF00098"), tc("2.A.1", level="family", tc_class="2", family="2.A.1")]))
        assert (dropped.protein_class, dropped.role) == ("transposable_element", "te_derived") and "outranked" not in dropped.summary
        capped = gene_of(run([pfam("PF00098"), merops_row("S09", identity=0.371, q_coverage=0.073, t_coverage=0.229)]))
        assert (capped.protein_class, capped.role) == ("transposable_element", "te_derived")

    def test_t788_an_abc_transporter_with_an_rnase_h_fragment_keeps_its_class_and_its_name(self):
        """The one gene of the kept batch where the first form of T788 (the TE class first) took a functional class: SSB0005255.1_g00190, an ABC transporter (TCDB 3.A.1, the ABC_tran domain competent)
        whose gene model also carries an RNase H domain. With "Rank below functional" it is what it was before the decision: ``abc_transporter``, the role withheld (no transmembrane source), the name
        "ABC transporter"; the RNase H signature is named as outranked."""
        abc = self.case("abc_transporter_with_rnase_h_fragment")
        assert (abc["kept"]["role"], abc["kept"]["protein_class"], abc["kept"]["predicted_product"]) == ("unknown_conserved", "abc_transporter", "ABC transporter")
        assert {"PF00075", "IPR002156"} & ({row.feature_id for row in abc["rows"]} | {row.qualifiers.get("interpro") for row in abc["rows"]})
        gene = run_real(abc["rows"])
        assert (gene.role, gene.protein_class, gene.subclass, gene.predicted_product) == ("unknown_conserved", "abc_transporter", "3.A.1", "ABC transporter")
        assert "The signatures IPR002156 and PF00075 of the class" in gene.summary and "rank below a functional class and are outranked by the class ABC transporter" in gene.summary
        assert "transport_role_withheld" in {flag.flag for flag in gene.flags}

    def test_t788_an_rnase_hi_with_an_assigned_ko_has_no_class_to_outrank_the_signature(self):
        """What the rank does not change, pinned so a later change is deliberate: SSB000536.1_g01630, the RNase H domain protein KofamScan assigns K03469 (ribonuclease HI) to, has no CLASS in the
        class map (a KO is not a class, and the class map has no RNase H class), so the signature gives it ``transposable_element`` / ``te_derived``. A cellular RNH1 is kept by a class, a TF call
        or an E1 reference's class, not by a KO."""
        ko = self.case("rnase_hi_assigned_ko")
        gene = run_real(ko["rows"])
        assert any(row.feature_type == "kegg_ko" and row.feature_id == "K03469" for row in ko["rows"])
        assert (gene.role, gene.protein_class) == ("te_derived", "transposable_element") and gene.predicted_product not in ("", "hypothetical protein")
        assert (ko["kept"]["role"], ko["kept"]["protein_class"], ko["kept"]["predicted_product"]) == ("unknown_conserved", None, "ribonuclease")

    @pytest.mark.parametrize(
        ("edit", "message"),
        [
            (lambda t: t.replace("kind: te_fallback}", "kind: excluded}", 1), "signature_table kind 'excluded'"),
            (lambda t: t.replace("kind: te_fallback}", "kind: other}", 1), "signature_table kind 'other'"),
            (lambda t: t.replace("      fallback:\n        signature_table: {file: tf/te_signatures_added.tsv, kind: te_fallback}\n", "      fallback: {pfam: []}\n"), "fallback matches nothing"),
            (lambda t: t.replace("      fallback:\n", "      fallbak:\n", 1), "match keys are any, all, none and fallback"),
        ],
    )
    def test_t788_the_class_map_reads_a_fallback_strictly(self, edit, message):
        text = (RESOURCES / rc.CLASS_MAP_FILE).read_text()
        changed = edit(text)
        assert changed != text
        with pytest.raises(rc.ReconciliationResourceError, match=re.escape(message)):
            resources_with(class_map=changed)

    def test_t788_the_class_map_version_moved_and_a_fallback_signature_is_in_the_reconciliation_version(self):
        res = rc.load_resources()
        assert tuple(int(part) for part in res.versions["class_map"].split(".")) >= (1, 13, 0)
        text = (RESOURCES / "tf" / "te_signatures_added.tsv").read_text()
        row = next(line for line in text.splitlines() if line.startswith("PF00098\t"))
        changed = self.with_table(text.replace(row, row.replace("\tte_fallback\t", "\tte_specific\t")))
        values = rc.thresholds()
        assert rc.reconciliation_version(changed, values) != rc.reconciliation_version(res, values)

    def test_class_precedence_puts_the_te_classes_before_the_transcription_factor_class(self):
        # the same TE signature and a tf call at E3 on one gene (what a TF-list change such as T779's adds more of): the TE class is first
        rows = [pfam("PF14214"), ev("transcription_factors", "tf_candidate", "tf", "G1", heuristic=True)]
        gene = gene_of(run(rows))
        assert (gene.role, gene.protein_class) == ("te_derived", "transposable_element")
        assert "Other classes in its evidence: transcription factor." in gene.summary


class TestSwitches:
    def test_t340_a_merops_floor_caps_a_partial_hit(self, monkeypatch):
        """Decision 42 (option B): a MEROPS family from a hit under 0.5 of its unit counts at most E4 (AFUA_6G09520's S09
        row, 22.9 % of the unit, is the measured case), so it gives no role; the row itself keeps its E3 hint."""
        partial = merops_row("S09", identity=0.371, q_coverage=0.073, t_coverage=0.229)
        gene = gene_of(run([partial]))
        # T477 (comparison row B11): the capped row is still a row of the level, and names no class
        assert (gene.level, gene.role, gene.protein_class, gene.subclass) == ("E4", "unknown_conserved", None, None)
        assert partial.level_hint == "E3" and partial.evidence_id in gene.evidence_ids
        assert "MEROPS family S09 counts at most E4: its best hit covers 22.9 % of its MEROPS unit, under the floor of 0.5." in gene.summary
        # at the floor, or with no unit coverage recorded, a MEROPS family is E3; a row of another type is never capped
        for t_coverage in (0.5, 0.97, None):
            whole = merops_row("S10", t_coverage=t_coverage)
            called = gene_of(run([whole]))
            assert (called.level, called.role, called.protein_class) == ("E3", "other_enzymatic", "peptidase") and "T340" not in called.summary
        assert gene_of(run([ev("dbcan", "cazy_family", "GH3", t_coverage=0.1)])).level == "E3"
        # the floor only lowers: a row hinted E4 or E5 keeps its level, and the summary says nothing of the floor
        for hint in ("E4", "E5"):
            weak = gene_of(run([merops_row("S09", level_hint=hint, t_coverage=0.229)]))
            assert weak.level == hint and "T340" not in weak.summary
        # without the floor (the switch at None, T273 as built) the partial hit is an E3 family that gives a role
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_merops_min_unit_coverage", None)
        gene = gene_of(run([partial]))
        assert (gene.level, gene.role) == ("E3", "other_enzymatic") and "T340" not in gene.summary

    def test_t477_a_capped_family_names_no_class_unless_the_switch_is_on(self, monkeypatch):
        """Comparison row B11: the protein class is not chosen from a MEROPS family T340's floor capped at E4, so AFUA_4G03270
        (no domain row, its only class source the S33.971 hit over 29.5 % of the unit) is no longer 'peptidase (S33)'. The
        switch's other value is T340 as built: the capped row names the class. A class another row gives stays."""
        partial = merops_row("S33", identity=0.35, q_coverage=0.2, t_coverage=0.295)
        gene = gene_of(run([partial]))
        assert (gene.level, gene.role, gene.protein_class, gene.subclass) == ("E4", "unknown_conserved", None, None)
        assert "Class:" not in gene.summary and "MEROPS family S33 counts at most E4" in gene.summary
        # a peptidase domain of its own still names the class, and the subclass is read from the rows that give it
        with_domain = gene_of(run([partial, pfam("PF00450")]))
        assert (with_domain.protein_class, with_domain.role, with_domain.subclass) == ("peptidase", "other_enzymatic", None)
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_class_from_capped_rows", True)
        built = gene_of(run([partial]))
        assert (built.level, built.role, built.protein_class, built.subclass) == ("E4", "unknown_conserved", "peptidase", "S33")
        assert gene_of(run([partial, pfam("PF00450")])).subclass == "S33"

    def test_t477_the_switch_enters_the_reconciliation_version_and_the_report(self, monkeypatch):
        assert "reconcile_class_from_capped_rows" in rc.SWITCHES
        assert TOOL_DEFAULTS["bgc_annotate"]["reconcile_class_from_capped_rows"] is False
        res = rc.load_resources()
        decided = rc.reconciliation_version(res, rc.thresholds())
        result = run([merops_row("S10")])
        assert result.summary["switches"]["reconcile_class_from_capped_rows"] == {"value": False}
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_class_from_capped_rows", True)
        assert rc.reconciliation_version(res, rc.thresholds()) != decided

    def test_t340_a_capped_merops_family_never_reaches_e2(self, monkeypatch):
        """P16's E2 (an S09 family with PF00326 competent) needs the family at E3: under the floor the gene stays at its
        Pfam domain's E3."""
        partial = merops_row("S09", identity=0.6, q_coverage=0.3, t_coverage=0.4)
        rows = [partial, pfam("PF00326"), integrity("PF00326", "competent")]
        assert gene_of(run(rows)).level == "E3"
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_merops_min_unit_coverage", None)
        assert gene_of(run(rows)).level == "E2"

    def test_t340_the_floor_enters_the_reconciliation_version(self, monkeypatch):
        assert "reconcile_merops_min_unit_coverage" in rc.SWITCHES
        res = rc.load_resources()
        decided = rc.reconciliation_version(res, rc.thresholds())
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_merops_min_unit_coverage", None)
        assert rc.reconciliation_version(res, rc.thresholds()) != decided

    def test_t342_the_family_level_enters_the_reconciliation_version(self, monkeypatch):
        assert "reconcile_p7_family_level" in rc.SWITCHES
        assert TOOL_DEFAULTS["bgc_annotate"]["reconcile_p7_family_level"] is True
        res = rc.load_resources()
        decided = rc.reconciliation_version(res, rc.thresholds())
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_p7_family_level", False)
        assert rc.reconciliation_version(res, rc.thresholds()) != decided

    def test_t336_and_t338_ignored_sources_are_not_read(self, monkeypatch):
        funbgcs = ref(database="FunBGCs", accession="PROT1", identity=0.9, e1=False, experimental=False)
        gh = ev("dbcan", "cazy_family", "GH3")
        assert gene_of(run([funbgcs])).level == "E3" and gene_of(run([gh])).protein_class == "carbohydrate_active_enzyme"
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_ignored_reference_databases", ["FunBGCs"])
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_ignored_annotators", ["dbcan"])
        assert gene_of(run([funbgcs])).level == "E5" and gene_of(run([gh])).level == "E5"

    def test_t332_an_ignored_member_feeds_no_class(self, monkeypatch):
        pirsf = ev("interproscan_ingest", "domain", "PIRSF000001", qualifiers={"member": "PIRSF", "interpro": "IPR001128"})
        assert gene_of(run([pirsf])).protein_class == "cytochrome_p450"
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_ignored_interproscan_members", ["PIRSF"])
        gene = gene_of(run([pirsf]))
        assert gene.protein_class is None and gene.level == "E3"  # still a family match, no longer a class


# --------------------------------------------------------------------------- the summaries and their properties


class TestTheIntegrityCheckHasTwoKinds:
    """T820 (the user's request of 2026-11-20: "Catalytic integrity for enzymes, Domain integrity for others (regulators, starship machinery,
    etc.)"): a verdict is of the kind of the check that gave it, a Starship component's state is a domain-integrity verdict, a gene with no
    verdict takes label and kind from its class, and a degraded domain does not block the E1 of a reference that lacks the residue itself."""

    def test_the_policies_carry_the_kinds_the_component_states_and_the_no_verdict_rule(self):
        rule = rc.load_resources().policies["integrity"]
        assert rule["kinds"] == {"qualifier": "integrity_kind", "default": "catalytic", "precedence": ["catalytic", "domain"]}
        assert rule["component_states"]["labels"] == {"intact": "competent", "truncated": "truncated_model", "disrupted": "degraded"}
        assert rule["component_states"]["feature_types"] == ["starship_captain", "starship_family_gene"] and rule["component_states"]["kind"] == "domain"
        assert rule["no_verdict"] == {
            "enzyme_class": {"integrity": "not_assessed", "kind": "catalytic"},
            "other_class": {"integrity": "not_assessed", "kind": "domain"},
            "no_class": {"integrity": "not_applicable", "kind": None},
        }
        assert rc.load_resources().policy("P16")["e1_degraded_as_reference"] == {"qualifier": "members_without", "flag": "e1_degraded_as_reference"}

    def test_a_row_gives_its_kind_and_a_row_that_names_none_is_catalytic(self):
        # the residue rule on the Zn2Cys6 domain is a domain-integrity rule: its rows say so
        regulator = gene_of(run([pfam("PF00172"), ev("transcription_factors", "tf_candidate", "tf", level_hint="E3", heuristic=True, qualifiers={"tf_basis": "dbd", "dbd_detected": True}), integrity("PF00172", "competent", integrity_kind="domain")]))
        assert (regulator.integrity, regulator.integrity_kind) == ("competent", "domain")
        assert "Domain integrity competent." in regulator.summary
        # a row written before T820, and a row of antiSMASH's active-site finder, name no kind: catalytic
        old = gene_of(run([pfam("PF00067"), integrity("PF00067", "competent")]))
        assert (old.integrity, old.integrity_kind) == ("competent", "catalytic") and "Catalytic integrity competent." in old.summary
        finder = ev("antismash_harvest", "integrity_status", "PKS_KS:competent", qualifiers={"status": "competent"})
        assert gene_of(run([finder])).integrity_kind == "catalytic"

    def test_the_kind_is_that_of_the_check_that_gave_the_label_and_catalytic_wins_a_tie(self):
        zinc, p450 = ("PF00172", "domain"), ("PF00067", "catalytic")
        cases = {
            ("competent", "degraded"): ("degraded", "catalytic"),  # the P450's row is the most severe
            ("degraded", "competent"): ("degraded", "domain"),  # the zinc cluster's row is
            ("competent", "competent"): ("competent", "catalytic"),  # both give the label: catalytic
            ("truncated_model", "truncated_model"): ("truncated_model", "catalytic"),
        }
        for (zinc_status, p450_status), expected in cases.items():
            gene = gene_of(run([pfam(zinc[0]), pfam(p450[0], start=300, end=700), integrity(zinc[0], zinc_status, integrity_kind=zinc[1]), integrity(p450[0], p450_status, integrity_kind=p450[1])]))
            assert (gene.integrity, gene.integrity_kind) == expected, (zinc_status, p450_status)

    def test_a_gene_no_check_applies_to_says_integrity_without_a_kind(self):
        gene = gene_of(run([pfam("PF99999")]))
        assert gene.integrity == "not_applicable" and gene.integrity_kind is None and "Integrity not_applicable." in gene.summary
        # the gene's export facts name the kind only where there is one
        assert "fs_integrity_kind" not in models.gene_annotation_export_facts(gene)
        assert models.gene_annotation_export_facts(gene_of(run([pfam("PF00067")])))["fs_integrity_kind"] == "catalytic"

    @staticmethod
    def component(state: str | None, feature_type: str = "starship_family_gene", family: str = "nlr") -> AnnotationEvidence:
        qualifiers = {"component_family": family, "component_id": "SC001", "component_source": "starfish"}
        if state is not None:
            qualifiers |= {"component_state": state, "component_reasons": [f"the component is {state}"]}
        return ev("context_ingest", feature_type, f"{family}:starfish", qualifiers=qualifiers)

    def test_the_state_of_a_starship_component_is_the_domain_integrity_of_its_gene(self):
        for state, label in {"intact": "competent", "truncated": "truncated_model", "disrupted": "degraded"}.items():
            gene = gene_of(run([self.component(state)]))
            assert (gene.role, gene.integrity, gene.integrity_kind) == ("starship_machinery", label, "domain"), state
            assert f"Domain integrity {label}." in gene.summary
        # a starfish call on a genome records no state: no verdict, and the class (no enzyme family) gives not_assessed of the kind domain
        genome = gene_of(run([self.component(None)]))
        assert (genome.integrity, genome.integrity_kind) == ("not_assessed", "domain")
        # the component's state is a verdict even when the residue-rule annotator did not run on the gene
        runs = [r for r in ALL_DONE if r.annotator != "catalytic_integrity"]
        alone = gene_of(run([self.component("intact")], tool_runs=runs))
        assert (alone.integrity, alone.integrity_kind) == ("competent", "domain")

    def test_the_most_severe_of_a_residue_verdict_and_a_component_state_is_the_label(self):
        captain = lambda state: self.component(state, "starship_captain", "tyr")  # noqa: E731
        both = gene_of(run([captain("disrupted"), pfam("PF00067"), integrity("PF00067", "competent")]))
        assert (both.integrity, both.integrity_kind) == ("degraded", "domain")
        other = gene_of(run([captain("intact"), pfam("PF00067"), integrity("PF00067", "truncated_model")]))
        assert (other.integrity, other.integrity_kind) == ("truncated_model", "catalytic")

    def test_a_disrupted_component_blocks_e1_and_is_no_residue_check(self):
        # a characterized reference that names no EC is consistent with the component's class (no enzyme family) and with the captain's
        rows = [ref(ec=[])]
        intact = gene_of(run([*rows, self.component("intact")]))
        assert (intact.level, intact.integrity, intact.integrity_kind) == ("E1", "competent", "domain")
        blocked = gene_of(run([*rows, self.component("disrupted")]))
        assert blocked.level != "E1" and blocked.integrity == "degraded"
        assert "not E1: integrity degraded (the Starship component nlr is disrupted: a called lesion lies in the gene) (P16)" in blocked.summary
        # a component's state is no residue check: the class of a family component is no enzyme family, so nothing is said of a residue check
        # (as for any such class), and the captain, a recombinase with no residue rule, still says that no residue rule read it
        assert intact.integrity_checked is None and not [flag for flag in intact.flags if flag.flag.startswith("e1_")]
        captain = gene_of(run([*rows, self.component("intact", "starship_captain", "tyr")]))
        assert (captain.level, captain.integrity, captain.integrity_kind, captain.integrity_checked) == ("E1", "competent", "domain", False)
        assert [flag.flag for flag in captain.flags if flag.flag.startswith("e1_")] == ["e1_without_integrity_check"]

    def test_a_degraded_domain_does_not_block_a_reference_that_lacks_the_residue_itself(self):
        rows = [pfam("PF00891"), ref(accession="I1SAJ7", ec=["2.1.1.-"])]
        degraded = lambda listed: integrity("PF00501", "degraded", members_without=listed, lost_essential_sites=["glutamate"])  # noqa: E731
        # the reference is one of the reviewed proteins the rule lists without the residue: E1 stays, the label stays degraded, the flag says why
        kept = gene_of(run([*rows, degraded(["I1SAJ7", "O53521"])]))
        assert (kept.level, kept.integrity, kept.integrity_kind, kept.integrity_checked) == ("E1", "degraded", "catalytic", True)
        (flag,) = [flag for flag in kept.flags if flag.flag == "e1_degraded_as_reference"]
        assert flag.reason == (
            "a domain lacks an essential residue (PF00501) and so does the characterized reference I1SAJ7, which the rule lists among the "
            "reviewed proteins without it, so E1 stays (P16)"
        )
        assert "Flags: e1_degraded_as_reference." in kept.summary
        # another reference, a rule that lists none, and a second degraded domain whose rule does not list the reference: blocked, as before
        for row in (degraded(["O53521"]), degraded([]), integrity("PF00501", "degraded")):
            blocked = gene_of(run([*rows, row]))
            assert blocked.level != "E1" and not [flag for flag in blocked.flags if flag.flag == "e1_degraded_as_reference"]
            assert "not E1: integrity degraded (PF00501: an essential residue is lost) (P16)" in blocked.summary
        two = gene_of(run([*rows, degraded(["I1SAJ7"]), integrity("PF00067", "degraded", members_without=["P99999"])]))
        assert two.level != "E1" and "integrity degraded (PF00067 and PF00501: an essential residue is lost) (P16)" in two.summary

    def test_a_best_copy_rule_gives_the_verdict_of_its_best_copy_and_the_other_copies_neither_label_nor_block(self):
        """T821 (option A): an ABC transporter with one degenerate nucleotide-binding domain reads competent; the degraded copy is evidence and
        a note, and does not block E1; a rule that reads its most severe copy is unchanged."""
        best = {"copies": "best"}
        rows = [pfam("PF00005"), pfam("PF00005", start=600, end=800), ref(ec=["7.6.2.2"]),
                integrity("PF00005", "degraded", lost_essential_sites=["catalytic_glu"], **best), integrity("PF00005", "competent", **best)]
        gene = gene_of(run(rows))
        assert (gene.integrity, gene.integrity_kind, gene.level) == ("competent", "catalytic", "E1")
        assert "PF00005: the best of its copies is competent, which the rule reads as the protein's (one intact copy suffices for the family); 1 other copy is degraded." in gene.summary
        degraded_id = next(r.evidence_id for r in rows if r.feature_id == "PF00005:degraded")
        assert degraded_id in gene.evidence_ids
        # two degenerate copies: degraded, and E1 is blocked as before
        both = gene_of(run([*rows[:3], integrity("PF00005", "degraded", **best), integrity("PF00005", "degraded", lost_essential_sites=["walker_a_lys"], **best)]))
        assert both.integrity == "degraded" and both.level != "E1"
        # the best order: truncated before degraded, and a copy not aligned is the last resort
        order = gene_of(run([pfam("PF00005"), integrity("PF00005", "degraded", **best), integrity("PF00005", "truncated_model", **best), integrity("PF00005", "not_assessed", **best)]))
        assert order.integrity == "truncated_model"
        # without the qualifier (a rule that reads its most severe copy, or a row written before T821) the most severe copy decides, as before
        severe = gene_of(run([pfam("PF00005"), integrity("PF00005", "degraded"), integrity("PF00005", "competent")]))
        assert severe.integrity == "degraded" and "the best of its copies" not in severe.summary

    def test_the_model_refuses_a_kind_without_a_check_and_e1_beside_degraded_without_the_flag(self):
        gene = gene_of(run([pfam("PF00067"), integrity("PF00067", "competent")]))
        for update, message in (
            ({"integrity": "not_applicable", "integrity_source": None}, "integrity_kind names the check"),
            ({"integrity": None, "integrity_source": None, "tools_run": []}, "integrity_kind names the check"),
            ({"integrity": "not_assessed"}, "integrity_source names where a verdict"),
            ({"integrity": "degraded", "integrity_source": "pirsr"}, "PIRSR is a positive-only source"),
        ):
            with pytest.raises(ValueError, match=message):
                models.GeneAnnotation.model_validate({**gene.model_dump(), **update})
        e1 = gene_of(run([pfam("PF00891"), ref(accession="I1SAJ7", ec=["2.1.1.-"]), integrity("PF00501", "degraded", members_without=["I1SAJ7"])]))
        dumped = e1.model_dump()
        with pytest.raises(ValueError, match="E1 needs no degraded catalytic domain"):
            models.GeneAnnotation.model_validate({**dumped, "flags": [flag for flag in dumped["flags"] if flag["flag"] != "e1_degraded_as_reference"]})
        with pytest.raises(ValueError, match="the flag e1_degraded_as_reference is of an E1 gene whose integrity is degraded"):
            models.GeneAnnotation.model_validate({**gene.model_dump(), "level": "E3", "flags": [{"flag": "e1_degraded_as_reference", "reason": "x", "evidence_ids": []}]})

    @staticmethod
    def pirsr(rule: str = "PIRSR000001-1", gene: str = "G1") -> AnnotationEvidence:
        return ev("catalytic_integrity", "integrity_status", f"{rule}:competent", gene, heuristic=True,
                  qualifiers={"integrity_source": "pirsr", "positive_only": True, "integrity_kind": "catalytic", "status": "competent", "signature": rule, "site_labels": ["ACT_SITE"]})

    def test_interproscan_pirsr_is_a_positive_only_source_used_only_where_nothing_else_reads_the_gene(self):
        """T824 (option A): a PIRSR row gives competent, of the kind catalytic and the source pirsr, to a gene no other integrity row reads, says so in
        the summary and counts as a residue check of an E1 gene; it never overrides a verdict of FunSuite's rules or a Starship component's."""
        alone = gene_of(run([pfam("PF00067"), self.pirsr()]))
        assert (alone.integrity, alone.integrity_kind, alone.integrity_source) == ("competent", "catalytic", "pirsr")
        assert "Catalytic integrity from InterProScan's PIRSR rule PIRSR000001-1: its active-site or metal group holds its residues; this source reports no loss." in alone.summary
        assert models.gene_annotation_export_facts(alone)["fs_integrity_source"] == "pirsr"
        # a verdict of FunSuite's residue rules wins, whatever it is: the PIRSR row neither lifts a degraded gene nor counts beside a competent one
        degraded = gene_of(run([pfam("PF00067"), integrity("PF00067", "degraded"), self.pirsr()]))
        assert (degraded.integrity, degraded.integrity_source) == ("degraded", "residue_rule") and "PIRSR" not in degraded.summary
        competent = gene_of(run([pfam("PF00067"), integrity("PF00067", "competent"), self.pirsr()]))
        assert (competent.integrity, competent.integrity_source) == ("competent", "residue_rule")
        # a disrupted Starship component is a verdict too: degraded, never lifted by PIRSR
        component = gene_of(run([TestTheIntegrityCheckHasTwoKinds.component("disrupted"), self.pirsr()]))
        assert (component.integrity, component.integrity_source) == ("degraded", "starship_component")
        # an E1 gene read only by PIRSR is checked: no e1_without_integrity_check
        e1 = gene_of(run([pfam("PF00891"), ref(ec=["2.1.1.-"]), self.pirsr()]))
        assert e1.level == "E1" and e1.integrity_checked is True and "e1_without_integrity_check" not in [flag.flag for flag in e1.flags]
        # the sources of the other verdicts
        assert gene_of(run([pfam("PF00067"), integrity("PF00067", "truncated_model")])).integrity_source == "residue_rule"
        finder = ev("antismash_harvest", "integrity_status", "PKS_KS:competent", qualifiers={"status": "competent"})
        assert gene_of(run([finder])).integrity_source == "antismash_asf"
        assert gene_of(run([TestTheIntegrityCheckHasTwoKinds.component("intact")])).integrity_source == "starship_component"
        assert gene_of(run([pfam("PF00067")])).integrity_source is None  # not_assessed: no verdict, no source

    def test_a_rule_that_reads_no_residue_does_not_erase_pirsr_and_a_rule_that_shows_a_loss_stands_over_it(self):
        """InterProScan's PIRSR reports no loss, so it stands unless a row reads residues: a competent or degraded row, or a truncated one that lists an essential site. A domain
        no alignment read (not_assessed), or a truncation that shows no loss, leaves its verdict; a loss the rule shows stands, and the gene says the two disagree."""
        # a truncation that shows no loss
        truncated = gene_of(run([pfam("PF00067"), integrity("PF00067", "truncated_model"), self.pirsr()]))
        assert (truncated.integrity, truncated.integrity_source) == ("competent", "pirsr") and "does not replace InterProScan's PIRSR" in truncated.summary
        # a domain that no alignment read
        unread = gene_of(run([pfam("PF00067"), integrity("PF00067", "not_assessed", unread_essential_sites=["heme_cys"]), self.pirsr()]))
        assert (unread.integrity, unread.integrity_source) == ("competent", "pirsr")
        # a truncation that lists the essential site the protein does not reach: the rule's, as before
        reaching = gene_of(run([pfam("PF00067"), integrity("PF00067", "truncated_model", uncovered_essential_sites=["heme_cys"]), self.pirsr()]))
        assert (reaching.integrity, reaching.integrity_source) == ("truncated_model", "residue_rule")
        # a loss the rule shows stands, and the disagreement is said
        lost = gene_of(run([pfam("PF00067"), integrity("PF00067", "degraded", lost_essential_sites=["heme_cys"]), self.pirsr()]))
        assert (lost.integrity, lost.integrity_source) == ("degraded", "residue_rule")
        assert "finds heme_cys lost in PF00067: the rule's reading stands, because PIRSR reports no loss" in lost.summary
        # an E1 gene beside a rule that read nothing of its residues keeps the checked flag of PIRSR
        e1 = gene_of(run([pfam("PF00891"), ref(ec=["2.1.1.-"]), integrity("PF00891", "not_assessed", unread_essential_sites=["ser"]), self.pirsr()]))
        assert e1.level == "E1" and e1.integrity_checked is True and "e1_without_integrity_check" not in e1.flag_names

    def test_the_relabelling_changes_no_level_flag_or_role(self):
        """What P16 read from the label not_applicable it now reads from the class: a transporter at E1 carries no P16 flag, an enzyme at E1 carries
        e1_without_integrity_check, and so does a gene with no class that shows an enzyme sign (the next test says which gene has nothing to check)."""
        flags = lambda gene: [flag.flag for flag in gene.flags if flag.flag.startswith("e1_")]  # noqa: E731
        transporter = gene_of(run([pfam("PF07690"), ref(ec=[])]))
        assert transporter.level == "E1" and transporter.integrity_checked is None and flags(transporter) == []
        enzyme = gene_of(run([pfam("PF00891"), ref(ec=["2.1.1.-"])]))
        assert enzyme.level == "E1" and enzyme.integrity_checked is False and flags(enzyme) == ["e1_without_integrity_check"]
        unclassed = gene_of(run([pfam("PF99999"), ref(database="MIBiG", accession="BGC1:T", category=["Tailoring"])]))
        assert (unclassed.level, unclassed.role, unclassed.integrity, unclassed.integrity_checked) == ("E1", "tailoring", "not_applicable", False)
        assert flags(unclassed) == ["e1_without_integrity_check"]

    def test_an_e1_gene_that_is_no_enzyme_has_nothing_to_check_and_carries_no_flag(self):
        """P16's enzyme_signs: an E1 gene no residue check read is flagged only when it is an enzyme (an enzyme class, an accepted EC number, a reaction class or an
        enzymatic role). A characterized protein with no class that shows none of them has no catalytic residue to check: no flag, integrity_checked null, and
        its role, level, class, EC number and summary are those it had."""
        flags = lambda gene: [flag.flag for flag in gene.flags if flag.flag.startswith("e1_")]  # noqa: E731
        plain = gene_of(run([pfam("PF99999"), ref(ec=[])]))
        assert (plain.level, plain.protein_class, plain.integrity, plain.integrity_checked, plain.ec, plain.reaction_class) == ("E1", None, "not_applicable", None, [], None)
        assert plain.role == "other_cellular" and flags(plain) == [] and "e1_without_integrity_check" not in plain.summary
        # an enzyme sign puts the flag back: a reaction class from the reference (the gene then takes the class of the EC group and is an enzyme by it) ...
        enzymatic = gene_of(run([pfam("PF99999"), ref(ec=["2.1.1.-"])]))
        assert (enzymatic.reaction_class, enzymatic.integrity_checked) == ("EC 2.1.1.-", False) and flags(enzymatic) == ["e1_without_integrity_check"]
        # ... a role of an enzyme with no class and no EC (a MIBiG tailoring reference: the gene's integrity stays not_applicable) ...
        tailoring = gene_of(run([pfam("PF99999"), ref(database="MIBiG", accession="BGC1:T", category=["Tailoring"])]))
        assert (tailoring.protein_class, tailoring.ec, tailoring.role, tailoring.integrity_checked) == (None, [], "tailoring", False) and flags(tailoring) == ["e1_without_integrity_check"]
        # ... and a gene that a residue check read stays checked, as before
        checked = gene_of(run([pfam("PF99999"), ref(ec=[]), self.pirsr()]))
        assert (checked.integrity, checked.integrity_checked) == ("competent", True)
        # without the integrity annotator no gene was checked, so the flag says that whatever the gene is
        runs = [done(name) for name in ("reference_homology", "interproscan_ingest", "context_ingest")]
        not_run = gene_of(run([pfam("PF99999"), ref(ec=[])], tool_runs=runs))
        assert not_run.integrity is None and not_run.integrity_checked is False and "catalytic_integrity did not run" in not_run.flags[0].reason

    def test_a_report_written_before_the_enzyme_signs_still_loads_as_it_was_written(self):
        """A gene that older code flagged although it had nothing to check (integrity_checked false, the flag, not_applicable) validates unchanged: the model has no
        rule about what the flag is for, only that it goes with integrity_checked false."""
        old = gene_of(run([pfam("PF99999"), ref(ec=["2.1.1.-"])])).model_dump()
        old["role"], old["reaction_class"] = "other_cellular", None
        loaded = models.GeneAnnotation.model_validate(old)
        assert loaded.integrity_checked is False and loaded.flag_names == {"e1_without_integrity_check"}


class TestTheSummaries:
    def test_integrity_is_the_most_severe_label_not_applicable_for_a_non_enzyme_and_none_without_its_annotator(self):
        rows = [pfam("PF00067"), integrity("PF00067", "competent"), pfam("PF00106", start=300, end=500), integrity("PF00106", "truncated_model")]
        assert gene_of(run(rows)).integrity == "truncated_model"
        # T820: with no verdict the class decides. A class that is no enzyme family (a transporter) is not_assessed of the kind domain, an
        # enzyme class (a P450 with no row) not_assessed of the kind catalytic, and a gene with no protein class not_applicable with no kind
        transporter = gene_of(run([pfam("PF07690")]))
        assert (transporter.protein_class, transporter.integrity, transporter.integrity_kind) == ("mfs_transporter", "not_assessed", "domain")
        enzyme = gene_of(run([pfam("PF00067")]))
        assert (enzyme.protein_class, enzyme.integrity, enzyme.integrity_kind) == ("cytochrome_p450", "not_assessed", "catalytic")
        unclassed = gene_of(run([pfam("PF99999")]))
        assert (unclassed.protein_class, unclassed.integrity, unclassed.integrity_kind) == (None, "not_applicable", None)
        runs = [r for r in ALL_DONE if r.annotator != "catalytic_integrity"]
        not_run = gene_of(run([pfam("PF07690")], tool_runs=runs))
        assert not_run.integrity is None and not_run.integrity_kind is None

    def test_a_gene_without_a_usable_translation(self):
        result = reconcile(
            [GeneInput("G1", None, (BGC,), None, "the translation holds an internal stop (*) at residue 4")],
            [BgcContext(BGC, ("G1",))],
            {},
            {},
            ALL_DONE,
        )
        gene = gene_of(result)
        assert (gene.role, gene.level, gene.tools_run, gene.evidence_ids) == ("unknown", "E5", [], [])
        assert gene.flags[0].flag == "no_usable_translation" and "internal stop" in gene.flags[0].reason
        assert "no usable translation" in gene.summary

    def test_the_bgc_summary_counts_its_genes(self):
        rows = [
            pfam("PF00109", "G1"),
            core("antiSMASH", "G1"),
            pfam("PF00067", "G2"),
            integrity("PF00067", "competent", "G2"),
            pfam("PF00891", "G3"),
            integrity("PF00891", "degraded", "G3"),
            ev("transcription_factors", "tf_candidate", "tf", "G4", heuristic=True),
            ev("transcription_factors", "tf_dbd_family", "IPR001138", "G4", heuristic=True),
            tc("2.A.1", "G5"),
            pfam("PF07690", "G5"),
            *tm("G5", n=12),  # T522: the transport role needs the TCDB call and a membrane segment
        ]
        result = run(rows, ["G1", "G2", "G3", "G4", "G5", "G6"])
        (bgc,) = result.bgcs
        assert bgc.locus_tags == ["G1", "G2", "G3", "G4", "G5", "G6"]
        assert {k: v for k, v in bgc.role_counts.items() if v} == {"scaffold_biosynthesis": 1, "tailoring": 2, "regulation": 1, "transport": 1, "unknown": 1}
        assert bgc.tailoring_profile == {"cytochrome_p450": 1, "methyltransferase": 1}
        assert bgc.tf_families == ["IPR001138"] and bgc.tc_families == ["2.A.1"]
        assert bgc.integrity_fraction == 0.5 and bgc.unknown_fraction == pytest.approx(1 / 6)
        assert bgc.method == ANNOTATION_RECONCILE_METHOD and "catalytic_integrity" in bgc.tools_run

    def test_every_value_rests_on_evidence_ids_of_the_gene_and_the_summary_is_template_text(self):
        rows = [pfam("PF00067"), integrity("PF00067", "competent"), ref(identity=0.9, ec=["1.14.14.1"])]
        gene = gene_of(run(rows))
        ids = {row.evidence_id for row in rows}
        assert set(gene.evidence_ids) <= ids and {rows[1].evidence_id, rows[2].evidence_id} <= set(gene.evidence_ids)
        assert gene.summary.startswith("Tailoring (E1). Class: cytochrome P450.") and "Reaction class EC 1.14.14.-." in gene.summary
        assert gene.method == "funsuite-heuristic:annotation-reconcile"


#: Every row a synthetic gene may carry (the property tests draw from it).
POOL = [
    lambda g: pfam("PF00109", g),
    lambda g: pfam("PF00668", g),
    lambda g: pfam("PF00067", g),
    lambda g: pfam("PF00891", g),
    lambda g: pfam("PF07690", g),
    lambda g: pfam("PF00078", g),
    lambda g: pfam("PF04082", g),
    lambda g: core("antiSMASH", g),
    lambda g: core("f-BGM", g),
    lambda g: corefinder("other", g),
    lambda g: corefinder("biosynthetic", g),
    lambda g: integrity("PF00067", "competent", g),
    lambda g: integrity("PF00891", "degraded", g),
    lambda g: ref(g, ec=["1.14.14.1"]),
    lambda g: ref(g, database="MIBiG", accession="B1:X", category=["Transport"]),
    lambda g: ev("context_ingest", "starship_captain", "captain:YR1", g),
    lambda g: ev("transcription_factors", "tf_candidate", "tf", g, heuristic=True),
    lambda g: ev("p450", "cyp_clade", "PTHR1", g),
    lambda g: ev("dbcan", "cazy_family", "AA7", g),
    lambda g: tc("2.A.1.3", g, level="subfamily", family="2.A.1"),
    lambda g: ev("eggnog_mapper", "orthology_og", "OG@1|x", g),
    lambda g: ev("antismash_harvest", "antismash_tta", "TTA:1", g, level_hint="E5"),
]


class TestProperties:
    @pytest.mark.parametrize("seed", range(25))
    def test_one_valid_annotation_per_gene_levels_e1_to_e5_and_reruns_byte_identical(self, seed: int):
        rng = random.Random(seed)
        genes = [f"G{n}" for n in range(1, rng.randint(2, 12))]
        rows = [factory(tag) for tag in genes for factory in rng.sample(POOL, rng.randint(0, 6))]
        split = rng.randint(1, len(genes))
        bgcs = {BGC: genes[:split], "BGC_002_NC_TEST.1": genes[max(0, split - 1) :]}  # one gene may sit in both
        first = run(rows, genes, bgcs=bgcs)
        again = run(list(reversed(rows)), genes, bgcs=bgcs)
        assert [gene.locus_tag for gene in first.genes] == sorted(genes)  # exactly one annotation per gene
        assert {gene.level for gene in first.genes} <= {"E1", "E2", "E3", "E4", "E5"}
        dump = lambda r: json.dumps([g.model_dump(mode="json") for g in r.genes] + [b.model_dump(mode="json") for b in r.bgcs], sort_keys=True)  # noqa: E731
        assert dump(first) == dump(again)  # the rows' order changes nothing
        # the report validates: counts, BGC membership, tools_run, the version
        BgcAnnotateReport(
            sample_id="NC_TEST.1",
            created_at="2026-10-21T00:00:00Z",
            status="annotated",
            vocabulary_version=vocabulary().version,
            reconciliation_version=first.version,
            tool_runs=ALL_DONE,
            genes=first.genes,
            bgcs=first.bgcs,
        )
        for gene in first.genes:
            assert gene.summary and gene.method == ANNOTATION_RECONCILE_METHOD
            assert (gene.level == "E5") == (gene.role == "unknown")
            assert gene.role != "starship_machinery" or "captain:YR1" in str([r.feature_id for r in rows if r.locus_tag == gene.locus_tag])


class TestTheReviewStatusOfTheRulesOwnLists:
    """Each list of names or accessions a policy block holds carries its own review status, and so does the class map (`proposed`, `reviewed`
    or, for the whole class map, `confirmed`). A status changes nothing a run computes: it is recorded in every report and is part of the
    reconciliation version, so a reader of a result knows which lists a person had gone through when it was written."""

    def test_every_list_a_policy_block_holds_says_it_was_reviewed(self):
        res = rc.load_resources()
        membership = res.policy("P1")["cluster_membership"]
        assert membership["curation_status"] == "reviewed" and membership["p4_collision"]["curation_status"] == "reviewed"
        assert membership["denial"]["curation_status"] == "reviewed"  # read after the others: the entries it excludes, one by one
        assert res.policy("P5")["expected_class_overrides"]["curation_status"] == "reviewed"
        fallbacks = res.policy("P20")["fallbacks"]
        assert fallbacks["curation_status"] == "reviewed" and fallbacks["ko_rank"]["curation_status"] == "reviewed"
        votes = res.policy("P7")["transport_role"]["votes"]
        assert next(vote for vote in votes if vote["id"] == "pfam_family")["curation_status"] == "reviewed"
        asf = res.policy("P16")["asf"]  # the active-site finder's domains that count toward a gene's integrity: read against the measurements and kept
        assert asf["curation_status"] == "reviewed" and asf["integrity_domains"] == ["PKS_KS", "PKS_AT", "ACP", "Thioesterase"]
        assert res.reference_names.curation_status == "reviewed"  # the name-to-class table of P1, with its one signed row
        assert (res.class_map_status, res.class_product_name_status) == ("confirmed", "reviewed")

    def test_a_status_the_vocabulary_does_not_hold_is_refused_and_an_absent_one_reads_as_proposed(self):
        text = (RESOURCES / rc.CLASS_MAP_FILE).read_text(encoding="utf-8")
        key = "curation_status: confirmed\n"
        assert text.count(key) == 1
        assert resources_with(class_map=text.replace(key, "", 1)).class_map_status == "proposed"
        with pytest.raises(rc.ReconciliationResourceError, match="curation_status is one of proposed, reviewed, confirmed"):
            resources_with(class_map=text.replace(key, "curation_status: signed\n", 1))
        assert enz.POLICY_BLOCK_STATUSES == ("proposed", "reviewed", "decided")
        policies = (RESOURCES / rc.POLICIES_FILE).read_text(encoding="utf-8")
        stated = "    asf:\n      curation_status: reviewed\n      annotator: antismash_harvest\n"
        assert policies.count(stated) == 1
        for broken in ("    asf:\n      annotator: antismash_harvest\n", stated.replace("reviewed", "signed")):
            with pytest.raises(rc.ReconciliationResourceError, match="P16 asf states its curation_status"):
                resources_with(policies=policies.replace(stated, broken, 1))

    def test_the_reconciliation_version_moves_when_a_list_is_reviewed(self):
        text = (RESOURCES / rc.POLICIES_FILE).read_text(encoding="utf-8")
        thresholds = rc.thresholds()
        before = resources_with(policies=text.replace("      ko_rank: {qualifier: rank_by_score, max: 1, curation_status: reviewed}", "      ko_rank: {qualifier: rank_by_score, max: 1, curation_status: proposed}"))
        assert rc.reconciliation_version(before, thresholds) != rc.reconciliation_version(rc.load_resources(), thresholds)
