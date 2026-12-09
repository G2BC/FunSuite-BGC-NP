"""BGC Annotate: catalytic-site and integrity checks on HMM alignments (T277, T334, T365, T486; ``docs/bgc_annotate.md`` §4.4, §5, §7,
§8, §9 and §16).

The annotator ``catalytic_integrity`` aligns the Pfam domains of the InterProScan run of the BGC proteins (made earlier in
the same BGC Annotate run by ``interproscan_ingest``, decision 41) to the pinned Pfam models of its rules with HMMER's
``hmmalign`` (pyhmmer) and reads the residues its cited rules make essential. These tests check:

* the rules (``resources/catalytic_rules.yaml``): every residue cited and pinned, every site's match state the one the
  cited reference's residue lands on, **every active rule passing on each of its references and failing on a copy with any
  essential residue mutated** (the card's "Done when"), the allowed alternatives, truncations and deletions, and no rule
  on an NRPS or PKS domain (antiSMASH ``--asf`` checks those, §7) but the thioester reductase domain the user's decision 43
  gave one (T365);
* the asset: ``funsuite setup --tools catalytic_integrity`` copies the pinned models from an InterProScan install and
  refuses any other, and the pre-flight names the setup command;
* the annotator on a trimmed real InterProScan 6.0.3.0 run of nineteen BGC proteins of Af293 chromosome 6
  (``tests/fixtures/annotation/catalytic_integrity/``, README there), with ``tests/annotation_interproscan_testkit.py``
  standing in for InterProScan's and SMIPS's processes only: its rows, its labels, its summary, the cache and the
  failures; and the wiring.

The models are the rules' 44 Pfam 38.2 models (``pfam_rules.hmm.gz``, Pfam is CC0) and the references their pinned
UniProtKB sequences (``references.faa``); nothing here needs ``funsuite setup`` or the network.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord
from annotation_interproscan_testkit import FakeInterProScan
from pyhmmer.plan7 import HMMFile

from funsuite_bgc_np import catalytic_rules as cr
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import sequence_key, vocabulary
from funsuite_bgc_np.bgc_annotate import (
    ANNOTATORS,
    annotator_tools,
    default_annotator_names,
    load_scope,
    resolve_annotators,
    run_bgc_annotate,
)
from funsuite_bgc_np.bgc_annotate import catalytic
from funsuite_bgc_np.bgc_annotate.catalytic import (
    ANNOTATOR,
    COMPETENT,
    DEGRADED,
    DELETED,
    INTEGRITY_METHOD,
    NOT_ASSESSED,
    NOT_COVERED,
    PRESENT,
    SITE_METHOD,
    SUBSTITUTED,
    TRUNCATED_MODEL,
    Alignment,
    CatalyticIntegrity,
    Location,
    align_to_model,
    assess,
    domains_of,
    mutated,
)
from funsuite_bgc_np.bgc_annotate.annotator import ProteinInput
from funsuite_bgc_np.bgc_annotate.interproscan_ingest import InterProScanIngest
from funsuite_bgc_np.consolidation.models import BgcAnnotateReport
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "catalytic_integrity"
RULES = REPO_ROOT / "src" / "funsuite_bgc_np" / "resources" / cr.RULES_FILE
SAMPLE = "NC_007199.1"
#: The consolidated BGCs of the test tree (the fixture's nineteen proteins; the BGCs of the real tree they come from).
BGCS: dict[str, list[str]] = {
    "BGC_001": ["AFUA_6G00290", "AFUA_6G00310"],
    "BGC_002": ["AFUA_6G00680"],
    "BGC_003": ["AFUA_6G03375", "AFUA_6G03470", "AFUA_6G03490", "AFUA_6G03520"],
    "BGC_006": ["AFUA_6G08560", "AFUA_6G08610"],
    "BGC_007": ["AFUA_6G09520", "AFUA_6G09610", "AFUA_6G09630", "AFUA_6G09670", "AFUA_6G09680", "AFUA_6G09730", "AFUA_6G09770"],
    "BGC_008": ["AFUA_6G12060"],
    "BGC_009": ["AFUA_6G13790", "AFUA_6G13970"],
}
#: The Pfam families of NRPS and PKS domains (antiSMASH's --asf checks their active sites, §7): no rule may be written on
#: them but those of :data:`DECIDED_NRPS_PKS_RULES`.
NRPS_PKS_DOMAINS = {
    "PF00501",  # AMP-binding (A domain)
    "PF13193",  # AMP-binding_C
    "PF00668",  # Condensation
    "PF00550",  # PP-binding (T / ACP)
    "PF00109",  # ketoacyl-synt (KS)
    "PF02801",  # Ketoacyl-synt_C
    "PF16197",  # KAsynt_C_assoc
    "PF00698",  # Acyl_transf_1 (AT)
    "PF08659",  # KR
    "PF14765",  # PS-DH
    "PF21089",  # PKS_DH_N
    "PF00975",  # Thioesterase
    "PF08242",  # Methyltransf_12
    "PF07993",  # NAD_binding_4 (the thioester reductase, R, domain)
}
#: The NRPS/PKS domain families a rule checks by the user's decision, and the rule (decision 43, card T365: the thioester
#: reductase domain, which antiSMASH 8.0.4's --asf does not check).
DECIDED_NRPS_PKS_RULES = {"PF07993": "thioester_reductase_tyr_lys"}
#: T820 (the user's request of 2026-11-20: rules for the families that had none, "NRPS condensation and carrier domains" among the candidates
#: named to the user): the adenylation, condensation and carrier domains of a nonribosomal peptide synthetase, which the finder does not check.
#: PF00550 is also the ACP of a polyketide synthase, which the finder does check: the rule's reading stands beside the finder's there.
REQUESTED_NRPS_RULES = {
    "PF00501": "adenylate_forming_a5_glutamate",
    "PF00668": "condensation_domain_hhxxxdg",
    "PF00550": "carrier_protein_ppant_serine",
}


# --------------------------------------------------------------------------------------------------------------------
# Fixtures


def _models() -> dict[str, Any]:
    with gzip.open(FIXTURE / "pfam_rules.hmm.gz", "rb") as handle:
        data = handle.read()
    with HMMFile(io.BytesIO(data)) as hmms:
        return {str(hmm.accession).split(".")[0]: hmm for hmm in hmms}


MODELS = _models()


def _model_texts() -> dict[str, bytes]:
    with gzip.open(FIXTURE / "pfam_rules.hmm.gz", "rb") as handle:
        return dict(cr.split_models(handle.read().splitlines(keepends=True)))


def _references() -> dict[str, str]:
    return {r.id: str(r.seq) for r in SeqIO.parse(str(FIXTURE / "references.faa"), "fasta")}


REFERENCES = _references()
RULE_SET = cr.load_rules()


def _negative_controls() -> dict[str, str]:
    """The stretches of ``negative_controls.faa`` (its maker's docstring says where each comes from), by the first word of the header."""
    return {r.id: str(r.seq) for r in SeqIO.parse(str(FIXTURE / "negative_controls.faa"), "fasta")}


NEGATIVES = _negative_controls()


#: The (rule, reference, site) whose substitution stops the alignment of the whole stretch before the site: the site is then not read (``not_assessed``), where a
#: substitution inside the aligned span reads ``degraded``. Measured on every essential site of every reference; a new case is a decision, not an accident.
EDGE_SITES = {
    ("alpha_beta_hydrolase_triad", "O68884", "histidine"),
    ("alpha_beta_hydrolase_triad", "P45370", "histidine"),
    ("zn2cys6_zinc_cluster", "P04386", "cys1"),
    ("c2h2_zinc_finger", "P25490", "cys1"),
    ("c2h2_zinc_finger", "P25490", "cys2"),
    ("c2h2_zinc_finger", "P25490", "his1"),
    ("c2h2_zinc_finger", "P25490", "his2"),
    ("c2h2_zinc_finger", "Q13422", "cys1"),
    ("c2h2_zinc_finger", "Q13422", "cys2"),
    ("c2h2_zinc_finger", "Q13422", "his1"),
    ("c2h2_zinc_finger", "Q13422", "his2"),
}


def _cases() -> list[tuple[str, str]]:
    return [(rule.id, ref.uniprot) for rule in RULE_SET.active_rules() for ref in rule.references]


def _rule(rule_id: str) -> cr.Rule:
    return next(rule for rule in RULE_SET.rules if rule.id == rule_id)


def _model_of(rule: cr.Rule, ref: cr.Reference) -> cr.ModelRule:
    return next(model for model in rule.models if model.accession == ref.model)


def _assess(model: cr.ModelRule, sequence: str) -> catalytic.Assessment:
    return assess(model, align_to_model(MODELS[model.accession], sequence), 0.70)


def _proteins() -> dict[str, str]:
    return {r.id: str(r.seq) for r in SeqIO.parse(str(FIXTURE / "interproscan" / "proteins.fasta"), "fasta")}


def _fake_install(root: Path, release: str = "38.2", texts: dict[str, bytes] | None = None) -> Path:
    """An InterProScan install holding a Pfam release with the rules' models (the fixture's, or ``texts``)."""
    install = root / "interproscan-6.0.3.0"
    (install / "pipeline").mkdir(parents=True)
    (install / "pipeline" / "main.nf").write_text("// stand-in\n", encoding="utf-8")
    (install / "funsuite_install.json").write_text(json.dumps({"interproscan": "6.0.3.0", "member_data": {"Pfam": release}}), encoding="utf-8")
    pfam = install / "data" / "pfam" / release
    pfam.mkdir(parents=True)
    texts = texts if texts is not None else _model_texts()
    (pfam / "pfam_a.hmm").write_bytes(b"".join(texts[accession] for accession in sorted(texts)))
    return install


@pytest.fixture
def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The rules' models installed by ``funsuite setup --tools catalytic_integrity`` from a stand-in InterProScan
    install, in a temporary asset root."""
    install = _fake_install(tmp_path / "ips")
    root = tmp_path / "catalytic_integrity"
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    monkeypatch.setenv("FUNSUITE_CATALYTIC_INTEGRITY_DIR", str(root))
    cr.bootstrap_catalytic_integrity()
    return root


def _tree(root: Path, bgcs: dict[str, list[str]] | None = None, proteins: dict[str, str] | None = None) -> Path:
    """A BGC Mining report and GenBank of ``bgcs`` (:data:`BGCS`) and no InterProScan run: ``interproscan_ingest`` makes
    it in the same BGC Annotate run. The genes sit at synthetic coordinates (the annotators find a protein by its key);
    ``proteins`` replaces the fixture's proteins (:func:`_proteins`)."""
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
    bgcs = bgcs or BGCS
    proteins = proteins or _proteins()
    tags = sorted({tag for members in bgcs.values() for tag in members})
    where: dict[str, tuple[int, int]] = {}
    features = []
    for number, tag in enumerate(tags):
        start = 100 * number
        where[tag] = (start + 1, start + 30)
        features.append(
            SeqFeature(FeatureLocation(start, start + 30, strand=1), type="CDS", qualifiers={"locus_tag": [tag], "translation": [proteins[tag]]})
        )
    record = SeqRecord(Seq("N" * (100 * len(tags) + 50)), id=SAMPLE, name=SAMPLE, description="test", features=features)
    record.annotations["molecule_type"] = "DNA"
    SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
    report = {
        "sample_id": SAMPLE,
        "created_at": "2026-10-20T00:00:00Z",
        "bgcs": [
            {
                "consolidated_id": bgc_id,
                "scaffold": SAMPLE,
                "consensus_class": "NRPS",
                "consensus_tier": "Low",
                "max_start": min(where[tag][0] for tag in members),
                "max_end": max(where[tag][1] for tag in members),
                "genes": [{"locus_tag": tag, "start": where[tag][0], "end": where[tag][1], "strand": 1} for tag in members],
                "tool_predictions": [{"tool_name": "FunBGCeX", "original_id": "BGC1", "raw_class": "NRPS", "start": 1, "end": 2}],
                "mobilome": {},
            }
            for bgc_id, members in bgcs.items()
        ],
        "metadata": {"tool_runs": {}},
    }
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")
    return sample


def _fake(data: dict[str, Any] | None = None, **kwargs: Any) -> FakeInterProScan:
    return FakeInterProScan(FIXTURE / "interproscan", data=data, smips_table=None, **kwargs)


def _json() -> dict[str, Any]:
    return json.loads((FIXTURE / "interproscan" / "interproscan.json").read_text(encoding="utf-8"))


def _run(sample: Path, fake: FakeInterProScan | None = None, maker: bool = True, cpus: int = 2) -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    annotators = [*([InterProScanIngest()] if maker else []), CatalyticIntegrity()]
    with (fake or _fake()).active():
        return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, annotators, cpus=cpus)


def _table(sample: Path) -> list[dict[str, Any]]:
    with open(sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR), encoding="utf-8", newline="") as handle:
        return [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]


def _rows(sample: Path, locus_tag: str, feature_type: str | None = None, *, pirsr: bool = False) -> list[dict[str, Any]]:
    """The rows of a gene; an ``integrity_status`` row of InterProScan's PIRSR (T824, positive only) only with ``pirsr``, the residue rules' otherwise."""
    return [
        r
        for r in _table(sample)
        if r["locus_tag"] == locus_tag
        and (feature_type is None or r["feature_type"] == feature_type)
        and (feature_type != "integrity_status" or (r["method"] == catalytic.PIRSR_METHOD) == pirsr)
    ]


def _summary(report: BgcAnnotateReport) -> dict[str, Any]:
    return report.metadata["annotator_summaries"][ANNOTATOR]


@pytest.fixture
def annotated(tmp_path: Path, installed: Path) -> tuple[Path, BgcAnnotateReport]:
    sample = _tree(tmp_path)
    return sample, _run(sample)


# --------------------------------------------------------------------------------------------------------------------
# The rules


class TestTheRules:
    def test_the_rules_are_active_cited_and_pinned(self):
        assert [rule.id for rule in RULE_SET.active_rules()] == [
            "p450_heme_thiolate",
            "alpha_beta_hydrolase_triad",
            "sdr_tyr_lys",
            "fad_class_a_monooxygenase",
            "bvmo_fmo_motif",
            "class_i_terpene_synthase_metal",
            "duf3328_hxxhc",
            "abc_nbd_atpase",
            "zn2cys6_zinc_cluster",
            "c2h2_zinc_finger",  # T821: the domain rule of the C2H2 finger, read by its best copy
            "subtilase_triad",
            "prolyl_oligopeptidase_triad",
            "plp_schiff_base_lysine",
            "serine_carboxypeptidase_triad",
            "beta_lactamase_fold_ser_lys_tyr",
            "methyltransf_2_catalytic_histidine",
            "tgs1_cap_methyltransferase",
            "thioester_reductase_tyr_lys",
            "carboxylesterase_triad",
            # T820: nine families surveyed on the reviewed UniProtKB entries of their models
            "aldo_keto_reductase_tyr_lys",
            "gmc_oxidoreductase_histidine",
            "fe2og_oxygenase_facial_triad",
            "polyprenyl_synthase_farm",
            "aspartic_peptidase_a1_dyad",
            "dmats_diphosphate_arginine",
            "carrier_protein_ppant_serine",
            "condensation_domain_hhxxxdg",
            "adenylate_forming_a5_glutamate",
            # four more families surveyed on the reviewed UniProtKB entries of their models (rules version 7)
            "gh18_catalytic_glutamate",
            "gh3_catalytic_nucleophile",
            "zinc_alcohol_dehydrogenase_catalytic_zinc",
            "protein_kinase_catalytic_triad",
        ]
        assert RULE_SET.pfam_release == "38.2" and RULE_SET.interproscan == "6.0.3.0" and RULE_SET.version == "7"
        assert RULE_SET.curation_status == "reviewed"  # every rule was read with the references it cites
        assert len(RULE_SET.by_model) == 44
        data = yaml.safe_load(RULES.read_text(encoding="utf-8"))
        resolved = data["pubmed_ids_resolved"]
        for rule in RULE_SET.rules:
            assert rule.references and {ref.model for ref in rule.references} == {m.accession for m in rule.models}, rule.id
            for ref in rule.references:
                assert re.fullmatch(r"[0-9a-f]{64}", ref.seq_key) and ref.entry_version > 0 and ref.sequence_version > 0
                assert ref.sources, ref.uniprot
                for source in ref.sources:
                    # read for T277 (2026-10-20), T334, T365 and T388 (2026-10-21), T486 (2026-10-28) or T820 (2026-11-20)
                    assert source["db"] in {"M-CSA", "UniProtKB", "PubMed", "motif"} and source["read"] in {"2026-10-20", "2026-10-21", "2026-10-28", "2026-11-20", "2026-12-02"}
                    if source["db"] == "M-CSA":
                        assert re.fullmatch(r"M\d{4}", source["id"]) and source["url"].endswith(f"/entry/{int(source['id'][1:])}/")
                    if source["db"] == "PubMed":
                        assert source["id"] in resolved and source["title"] == resolved[source["id"]]["title"]
            for model in rule.models:
                assert re.fullmatch(r"PF\d{5}\.\d+", model.version) and model.version.startswith(model.accession)
                for site in model.sites:
                    assert site.residues and all(len(r) == 1 for r in site.residues) and site.residues_source, (rule.id, site.id)
        # every PubMed id an evidence or a source names was resolved (title, journal, year) when the rules were built
        named = set(re.findall(r"PubMed:(\d+)", RULES.read_text(encoding="utf-8")))
        named |= {n for group in re.findall(r"PubMed:([\d, ]+)", RULES.read_text(encoding="utf-8")) for n in re.findall(r"\d+", group)}
        assert named <= set(resolved)
        assert all(entry["title"] and entry["year"].isdigit() for entry in resolved.values())

    def test_the_file_says_it_was_reviewed_and_another_status_is_refused(self):
        document = yaml.safe_load(RULES.read_text(encoding="utf-8"))
        assert document["curation_status"] == "reviewed" and cr.RULES_STATUSES == ("proposed", "reviewed")
        header = "\n".join(line for line in RULES.read_text(encoding="utf-8").splitlines() if line.startswith("#"))
        assert "curation_status: reviewed" in header and "never a loss" in header
        assert cr.parse_rules({**document, "curation_status": None}).curation_status == "proposed"  # a file that names none
        with pytest.raises(cr.CatalyticRulesError, match="curation_status is one of"):
            cr.parse_rules({**document, "curation_status": "signed"})

    def test_the_rules_left_out_are_listed_with_why(self):
        left = {entry["what"]: entry["why"] for entry in RULE_SET.left_out}
        assert not any("Walker B aspartate" in what for what in left)  # T365: checked by abc_nbd_atpase
        assert all(why for why in left.values())
        # T334 surveyed the families the Af293 chromosome 6 BGC proteins carry without a rule: each is a rule or left out
        written = set(RULE_SET.by_model)
        for family in ("PF01565", "PF01593", "PF10017"):
            assert family not in written and any(family in what for what in left), family
        assert {"PF00450", "PF00144", "PF00891", "PF09445", "PF07993"} <= written  # T334's three, T365's two
        assert not any(family in what for what in left for family in ("PF09445", "PF07993"))

    def test_the_items_t277_left_out_that_t334_sourced(self):
        """Proteinase K is a reference of the subtilase triad (Masuda et al. 2017, mature numbering + 105), the GD motif of
        class A FAD monooxygenases is checked (Crozier-Reabe and Moran 2012), and PF00561 allows a cysteine nucleophile
        (PhaC Cys149); none of them is left out any more."""
        whats = " ".join(entry["what"] for entry in RULE_SET.left_out)
        assert "proteinase K" not in whats and "GD" not in whats
        subtilase = _rule("subtilase_triad")
        proteinase_k = next(ref for ref in subtilase.references if ref.uniprot == "P06873")
        assert proteinase_k.residues == {"aspartate": "D144", "histidine": "H174", "serine": "S329"}
        assert any(source["db"] == "PubMed" and source["id"] == "28361898" for source in proteinase_k.sources)
        fad = _rule("fad_class_a_monooxygenase").models[0]
        assert [(s.id, s.match_state, s.residues, s.essential) for s in fad.sites[-2:]] == [
            ("gd_gly", 290, ("G",), True),
            ("gd_asp", 291, ("D",), True),
        ]
        hydrolase = _rule("alpha_beta_hydrolase_triad")
        nucleophiles = {m.accession: m.site("nucleophile").residues for m in hydrolase.models}
        assert nucleophiles == {"PF00561": ("C", "D", "S"), "PF07859": ("S",), "PF12697": ("S",)}
        phac = next(ref for ref in hydrolase.references if ref.uniprot == "P45370")
        assert phac.residues == {"nucleophile": "C149", "histidine": "H331"}  # its Asp302 is no triad acid (the paper)

    def test_what_t365_sourced(self):
        """T365: the Walker B aspartate (FhuC and MacB, whose three ABC residues all carry an experimental mutant, are the
        references; BmrA and HisP, with no source for their aspartate, are references no more), Tgs1 (yeast and human, the
        acid of the AdoMet ribose a D or, as Giardia Tgs2's Glu-91, an E), the thioester reductase domain of decision 43
        (the two fungal CARs whose papers source the Tyr and the Lys; ATR12 and the Nocardia CAR are no references).
        Carboxypeptidase Y, which T365 left out, is a reference since the user's decision 44 (T388, the next test)."""
        abc = _rule("abc_nbd_atpase")
        model = abc.models[0]
        assert [(s.id, s.match_state, s.residues, s.essential) for s in model.sites] == [
            ("walker_a_lys", 24, ("K",), True),
            ("walker_b_asp", 133, ("D",), True),
            ("catalytic_glu", 134, ("E",), True),
        ]
        assert {ref.uniprot: ref.residues for ref in abc.references} == {
            "P07821": {"walker_a_lys": "K50", "walker_b_asp": "D172", "catalytic_glu": "E173"},
            "P75831": {"walker_a_lys": "K47", "walker_b_asp": "D169", "catalytic_glu": "E170"},
        }
        for ref in abc.references:  # every residue an experimental mutant of the pinned entry
            mutants = {s["position"] for s in ref.sources if s["db"] == "UniProtKB" and s["feature"] == "Mutagenesis"}
            assert mutants == {ref.position(site.id) for site in model.sites}
            assert all("ECO:0000269" in s["evidence"] for s in ref.sources if s["db"] == "UniProtKB")
        assert any("O06967" in text and "P02915" in text and "references no more" in text for text in abc.exceptions)
        tgs1 = _rule("tgs1_cap_methyltransferase").models[0]
        assert tgs1.accession == "PF09445"
        assert [(s.id, s.match_state, s.residues, s.essential) for s in tgs1.sites] == [
            ("adomet_asp", 6, ("D",), True),
            ("ribose_acid", 29, ("D", "E"), True),
            ("cap_trp", 81, ("W",), True),
        ]
        assert "Glu-91" in tgs1.site("ribose_acid").residues_source and "PubMed:18775984" in tgs1.site("ribose_acid").residues_source
        assert {ref.uniprot for ref in _rule("tgs1_cap_methyltransferase").references} == {"Q96RS0", "Q12052"}
        reductase = _rule("thioester_reductase_tyr_lys")
        assert [(s.id, s.match_state, s.residues, s.essential) for s in reductase.models[0].sites] == [
            ("tyrosine", 177, ("Y",), True),
            ("lysine", 181, ("K",), True),
        ]
        assert {ref.uniprot: ref.residues for ref in reductase.references} == {
            "Q0CRQ4": {"tyrosine": "Y863", "lysine": "K867"},
            "Q7RW48": {"tyrosine": "Y844", "lysine": "K848"},
        }
        for ref in reductase.references:  # the paper read in full text, and both mutants with experimental evidence
            assert any(s["db"] == "PubMed" and "full text" in s["says"] for s in ref.sources)
            assert {s["position"] for s in ref.sources if s["db"] == "UniProtKB"} == set(map(ref.position, ("tyrosine", "lysine")))
        named = " ".join(reductase.exceptions)
        assert "A0A1U8QWA2" in named and "Q6RKB1" in named and "no reference" in named

    def test_what_t388_decided(self):
        """T388, the user's decision 44 (2026-10-21, option B): the aspartate of the serine carboxypeptidase triad is a
        supporting site (recorded, never decisive: mutating carboxypeptidase Y's Asp449 "has only a minor effect", Parzych
        et al. 2018 reporting Stennicke et al. 1996) and carboxypeptidase Y (P00729) is the second, fungal reference: its
        Ser257 and His508 sourced by experimental UniProtKB features and read texts, its Asp449 by the two read full texts."""
        carboxypeptidase = _rule("serine_carboxypeptidase_triad")
        (model,) = carboxypeptidase.models
        assert model.accession == "PF00450"
        assert [(s.id, s.match_state, s.residues, s.essential) for s in model.sites] == [
            ("serine", 144, ("S",), True),
            ("aspartate", 345, ("D",), False),
            ("histidine", 400, ("H",), True),
        ]
        assert {ref.uniprot: ref.residues for ref in carboxypeptidase.references} == {
            "P08819": {"serine": "S158", "aspartate": "D361", "histidine": "H413"},
            "P00729": {"serine": "S257", "aspartate": "D449", "histidine": "H508"},
        }
        cpy = next(ref for ref in carboxypeptidase.references if ref.uniprot == "P00729")
        uniprot = [s for s in cpy.sources if s["db"] == "UniProtKB"]
        # the serine and the histidine carry experimental evidence; the aspartate's active site is a curator inference
        assert {s["position"] for s in uniprot if s["feature"] in ("Active site", "Mutagenesis") and "ECO:0000269" in s["evidence"]} == {257, 508}
        assert next(s for s in uniprot if s["position"] == 449)["evidence"].startswith("ECO:0000305")
        papers = {s["id"]: s["says"] for s in cpy.sources if s["db"] == "PubMed"}
        assert "only a minor effect" in papers["29514932"] and "Ser257, Asp449, and His508" in papers["29514932"]
        assert "PMC5921575" in papers["29514932"] and "8679540" in papers["29514932"]  # Stennicke et al. 1996, not read
        assert "S146, H397, and D338" in papers["31173671"] and "PMC6609556" in papers["31173671"]
        assert "sole catalytic center" in papers["9685740"] and "His-397" in papers["2639680"]
        # the papers number the 421-residue mature chain, UniProtKB's chain 112-532: S146, D338, H397 are S257, D449, H508
        (chain,) = [s for s in uniprot if s["feature"] == "Chain"]
        assert chain["position"] == 112 and len(REFERENCES["P00729"]) - 111 == 421
        assert [cpy.position(site) - 111 for site in ("serine", "aspartate", "histidine")] == [146, 338, 397]
        assert "decision 44" in carboxypeptidase.rationale and [e for e in carboxypeptidase.exceptions if "T822" not in e] == []  # T822 adds the sentence of its counts
        # a domain loses its label only with its serine or its histidine, whichever reference it is
        for ref in carboxypeptidase.references:
            sequence = REFERENCES[ref.uniprot]
            for replacement in "AN":
                assert _assess(model, mutated(sequence, ref.position("aspartate"), replacement)).status == COMPETENT
            for site in ("serine", "histidine"):
                broken = _assess(model, mutated(sequence, ref.position(site), "A"))
                assert broken.status == DEGRADED and broken.lost == [site], (ref.uniprot, site)

    def test_what_t486_sourced(self):
        """T486: the Ser-Glu-His triad of the carboxylesterase / cholinesterase family (PF00135 COesterase, an alpha/beta
        hydrolase). The serine, the histidine and the acid are essential, unlike the acid of the other alpha/beta-hydrolase
        models: alanine in place of the glutamate left no activity in human carboxylesterase 1 (PubMed 12022871) and human
        acetylcholinesterase (PubMed 1517212, the mature chain's Glu-334 is UniProtKB's Glu365), and the acid is an Asp in
        bile salt-activated lipase (M-CSA M0401)."""
        rule = _rule("carboxylesterase_triad")
        assert rule.kind == "catalytic" and rule.active and "alpha_beta_hydrolase_triad" in rule.rationale
        (model,) = rule.models
        assert (model.accession, model.version, model.name, model.length) == ("PF00135", "PF00135.35", "COesterase", 515)
        assert [(s.id, s.match_state, s.residues, s.essential) for s in model.sites] == [
            ("nucleophile", 191, ("S",), True),
            ("histidine", 432, ("H",), True),
            ("acid", 316, ("D", "E"), True),
        ]
        references = {ref.uniprot: ref.residues for ref in rule.references}
        assert references == {
            "P23141": {"nucleophile": "S221", "histidine": "H468", "acid": "E354"},  # human carboxylesterase 1
            "P22303": {"nucleophile": "S234", "histidine": "H478", "acid": "E365"},  # human acetylcholinesterase
            "P21836": {"nucleophile": "S234", "histidine": "H478", "acid": "E365"},  # mouse acetylcholinesterase, M-CSA M0922
            "P30122": {"nucleophile": "S212", "histidine": "H453", "acid": "D338"},  # bile salt-activated lipase, M0401
            "P22394": {"nucleophile": "S236", "histidine": "H482", "acid": "E373"},  # Geotrichum candidum lipase, M0520
            "P79066": {"nucleophile": "S236", "histidine": "H482", "acid": "E373"},  # Geotrichum fermentans lipase
            "P37967": {"nucleophile": "S189", "histidine": "H399", "acid": "E310"},  # para-nitrobenzyl esterase, M0900
        }
        by_ref = {ref.uniprot: ref for ref in rule.references}
        # every residue sourced by M-CSA or by an experimental UniProtKB feature of the pinned entry
        for ref in rule.references:
            experimental = {s["position"] for s in ref.sources if s["db"] == "UniProtKB" and "ECO:0000269" in s["evidence"]}
            mcsa = [s["id"] for s in ref.sources if s["db"] == "M-CSA"]
            assert mcsa or experimental == set(map(ref.position, ref.residues)), ref.uniprot
            assert all(s["read"] == "2026-10-28" for s in ref.sources), ref.uniprot
        assert {u: [s["id"] for s in by_ref[u].sources if s["db"] == "M-CSA"] for u in ("P21836", "P30122", "P22394", "P37967")} == {
            "P21836": ["M0922"],
            "P30122": ["M0401"],
            "P22394": ["M0520"],
            "P37967": ["M0900"],
        }
        # the two papers that mutate the acid: UniProtKB's experimental mutagenesis features at each of the three residues
        for uniprot, pubmed in (("P23141", "12022871"), ("P22303", "1517212")):
            mutants = {s["position"]: s["evidence"] for s in by_ref[uniprot].sources if s["db"] == "UniProtKB" and s["feature"] == "Mutagenesis"}
            assert set(mutants) == set(map(by_ref[uniprot].position, ("nucleophile", "histidine", "acid")))
            assert all(evidence == f"ECO:0000269 PubMed:{pubmed}" for evidence in mutants.values())
            paper = next(s for s in by_ref[uniprot].sources if s["db"] == "PubMed")
            assert paper["id"] == pubmed and "abstract" in paper["says"]
        # the mature chain's numbering of the acetylcholinesterase paper is UniProtKB's minus 31
        assert [by_ref["P22303"].position(site) - 31 for site in ("nucleophile", "histidine", "acid")] == [203, 447, 334]
        # a fungal reference (the lipase of Geotrichum), and the exceptions measured on the family say what degraded means here
        assert "Geotrichum" in by_ref["P22394"].organism and "Geotrichum" in by_ref["P79066"].organism
        named = " ".join(rule.exceptions)
        for accession in ("Q8N2Q7", "P01266", "A0A443HK52", "A0A1L9X9H4", "W7MSI0"):
            assert accession in named, accession
        assert "121" in named and "165" in named
        # the class map's alpha/beta-hydrolase class names the family, and the rule is not the sibling's
        sibling = _rule("alpha_beta_hydrolase_triad")
        assert "PF00135" not in {m.accession for m in sibling.models} and sibling.models[0].site("acid").essential is False

    def test_a_carboxylesterase_reads_competent_with_its_triad_and_degraded_without_it(self):
        """The fixture alignments of T486: each reference reads competent (the generic test above repeats it for every rule),
        the acid may be the Asp of bile salt-activated lipase on a Glu reference and the reverse, and a copy that loses the
        serine, the histidine or the acid reads degraded; a Ser-Asn-His (FDB34), Asp-Glu-His (VdtD) or Ser-Glu-Ser (aacG)
        protein, the three fungal ones the rule's exceptions name, are built here from the human enzyme by one change."""
        rule = _rule("carboxylesterase_triad")
        (model,) = rule.models
        ces1, bsdl = REFERENCES["P23141"], REFERENCES["P30122"]
        assert _assess(model, ces1).status == COMPETENT and _assess(model, bsdl).status == COMPETENT
        assert _assess(model, mutated(ces1, 354, "D")).status == COMPETENT  # Asp for the Glu, as in bile salt-activated lipase
        assert _assess(model, mutated(bsdl, 338, "E")).status == COMPETENT
        for position, replacement, lost in (
            (221, "D", "nucleophile"),  # VdtD of Paecilomyces variotii: Asp on the serine's state
            (221, "G", "nucleophile"),  # the neuroligins: Gly there
            (354, "N", "acid"),  # FDB34 of Fusarium verticillioides: Asn on the acid's state
            (354, "Q", "acid"),
            (468, "S", "histidine"),  # aacG of Aspergillus aculeatus: Ser on the histidine's state
            (468, "Q", "histidine"),  # the bile salt-activated lipase H->Q mutant (PubMed 8471055)
        ):
            result = _assess(model, mutated(ces1, position, replacement))
            assert result.status == DEGRADED and result.lost == [lost], (position, replacement, result.reason)
            call = next(c for c in result.calls if c.site.id == lost)
            assert call.state == SUBSTITUTED and call.residue == replacement
        # the whole of the model needs most of the protein: its first half alone reads truncated_model
        short = _assess(model, ces1[:300])
        assert short.status == TRUNCATED_MODEL and "under 70%" in short.reason
        # two losses are both listed
        both = _assess(model, mutated(mutated(ces1, 221, "A"), 468, "A"))
        assert both.status == DEGRADED and both.lost == ["nucleophile", "histidine"]

    def test_no_rule_checks_an_nrps_or_pks_domain_but_the_one_the_user_decided(self):
        """antiSMASH --asf checks the active sites of a polyketide synthase (harvested by T267, §7): no rule repeats the KS, AT, KR, DH or TE
        checks. The exceptions are the user's: decision 43 (T365), a rule on the thioester reductase (R) domain, which --asf does not check, and
        T820 (the request of 2026-11-20), the adenylation, condensation and carrier domains of a nonribosomal peptide synthetase, which --asf
        does not check either."""
        decided = set(RULE_SET.by_model) & NRPS_PKS_DOMAINS
        assert decided == set(DECIDED_NRPS_PKS_RULES) | set(REQUESTED_NRPS_RULES)
        for accession, rule_id in DECIDED_NRPS_PKS_RULES.items():
            rule, _ = RULE_SET.by_model[accession]
            assert rule.id == rule_id and "decision 43" in rule.rationale and "--asf checks no reductase domain" in rule.rationale
        for accession, rule_id in REQUESTED_NRPS_RULES.items():
            assert RULE_SET.by_model[accession][0].id == rule_id
        assert "the finder does not check" in RULE_SET.by_model["PF00550"][0].rationale
        for accession, (_, model) in RULE_SET.by_model.items():
            if accession not in REQUESTED_NRPS_RULES:
                assert not re.search(r"AMP-binding|Condensation|PP-binding|ketoacyl|Acyl_transf|PKS|NRPS|^KR$|Thioesterase", model.name), model.name

    def test_a_rule_names_its_kind_of_integrity_check(self):
        """T820: a rule is of one of the two kinds of integrity check, catalytic (an enzyme's residues) or domain (a domain that is no enzyme's):
        the Zn2Cys6 rule is the one domain rule; the file says each rule's kind and the parser refuses a rule that names none or another."""
        assert cr.INTEGRITY_KINDS == ("catalytic", "domain") == tuple(vocabulary().integrity_kinds)
        assert [rule.id for rule in RULE_SET.rules if rule.integrity_kind == cr.DOMAIN_KIND] == ["zn2cys6_zinc_cluster", "c2h2_zinc_finger"]
        assert all(rule.integrity_kind in cr.INTEGRITY_KINDS for rule in RULE_SET.rules)
        assert cr.CATALYTIC_KIND in catalytic.INTEGRITY_KIND_MEANS and set(catalytic.INTEGRITY_KIND_MEANS) == set(cr.INTEGRITY_KINDS)
        data = yaml.safe_load(RULES.read_text(encoding="utf-8"))
        assert all(rule["integrity_kind"] in cr.INTEGRITY_KINDS for rule in data["rules"])
        for value in (None, "structural"):
            broken = yaml.safe_load(RULES.read_text(encoding="utf-8"))
            if value is None:
                del broken["rules"][0]["integrity_kind"]
            else:
                broken["rules"][0]["integrity_kind"] = value
            with pytest.raises(cr.CatalyticRulesError, match="integrity"):
                cr.parse_rules(broken)

    def test_the_new_rules_list_the_reviewed_members_without_the_residue_and_a_degraded_row_carries_the_list(self):
        """T820: for each rule written from a survey of the reviewed UniProtKB entries of its model, the model lists the entries with a
        domain that lacks an essential residue (the proteins the rule's exceptions name). A degraded row carries the list, which P16 reads
        to keep the E1 of a gene whose characterized reference is one of them; a competent row carries none."""
        listed = {accession: model.members_without for accession, (_, model) in RULE_SET.by_model.items() if model.members_without}
        # T820's nine rules and, since T822, the eighteen older ones: every model but those whose reviewed members all carry the residues
        assert {accession for accession, (_, model) in RULE_SET.by_model.items() if not model.members_without} == {"PF00067", "PF00172", "PF00096", "PF00082", "PF00202", "PF01212", "PF00282", "PF00450", "PF00933"}
        # the four rules of rules version 7 (measured on 2026-12-02, with their own lists): glycoside hydrolase family 18, the zinc alcohol dehydrogenases and the two kinase models
        measured = {"PF00704": 53, "PF08240": 6, "PF00069": 224, "PF07714": 218}
        assert {accession: len(listed[accession]) for accession in measured} == measured
        assert sum(len(members) for accession, members in listed.items() if accession not in measured) == 439
        for members in listed.values():
            assert list(members) == sorted(members) and all(re.fullmatch(r"[A-Z0-9]{6,10}", accession) for accession in members)
        # the proteins the kept runs meet: NRPS5 of Fusarium graminearum, the isocyanide synthases and NRPS1 of Aspergillus fumigatus; and, on the
        # carboxylesterase rule, VdtD of the viriditoxin cluster, the case T822 named (aacG and FDB34 too)
        assert "I1SAJ7" in listed["PF00501"] and {"Q4W9F7", "Q4WED9"} == set(listed["PF02668"]) and "Q4WT66" in listed["PF00550"]
        assert {"A0A443HK52", "A0A1L9X9H4", "W7MSI0"} <= set(listed["PF00135"])
        # a rule that reads its best copy lists only the proteins none of whose copies holds every residue (31 of the 514 with a degenerate one)
        assert len(listed["PF00005"]) == 31 and "Q03518" in listed["PF00005"]
        t820 = {"PF00026", "PF00248", "PF00348", "PF00501", "PF00550", "PF00668", "PF02668", "PF03171", "PF05199", "PF11991"}
        for accession, members in listed.items():
            rule, _ = RULE_SET.by_model[accession]
            text = " ".join(rule.exceptions)
            if accession in measured:  # the rules of 2026-12-02 state the counts they measured, the members being the model's members_without
                assert f"reviewed UniProtKB entries of {accession}" in text and "searched 2026-12-02" in text, rule.id
            elif accession in t820:  # T820's rules name each protein in words
                assert all(member in text for member in members), (rule.id, [member for member in members if member not in text])
            else:  # T822's sentence of the counts
                assert f"reviewed UniProtKB entries of {accession}" in text and "T822" in text, rule.id
                assert f"{len(members)} " in text, (rule.id, len(members))
        rule, model = RULE_SET.by_model["PF00501"]
        ref = next(r for r in rule.references if r.uniprot == "P69451")
        sequence = REFERENCES[ref.uniprot]
        domain = catalytic.Domain("PF00501", (Location(1, len(sequence), 1, model.length, 1, len(sequence), 100.0, 1e-30),), (1, len(sequence)))

        def status_row(protein: str) -> dict[str, Any]:
            alignment = align_to_model(MODELS["PF00501"], protein)
            return catalytic.domain_rows(rule, model, domain, alignment, assess(model, alignment), [], RULE_SET.pfam_release, 0.7, protein)[-1]

        competent, degraded = status_row(sequence), status_row(mutated(sequence, ref.position("glutamate")))
        assert competent["feature_id"] == "PF00501:competent" and "members_without" not in competent["qualifiers"]
        assert degraded["feature_id"] == "PF00501:degraded" and degraded["qualifiers"]["members_without"] == list(model.members_without)
        assert competent["qualifiers"]["integrity_kind"] == degraded["qualifiers"]["integrity_kind"] == "catalytic"
        assert competent["qualifiers"]["integrity_kind_means"].startswith("catalytic integrity: ")

    def test_two_rules_read_their_best_copy_each_with_its_reason_and_a_finger_reference_is_aligned_on_its_finger(self):
        """T821 (option A): the full-size ABC transporters (one degenerate nucleotide-binding site; Ernst et al. 2008) and the C2H2 finger arrays
        read the best copy of their domain on a protein; every other rule its most severe copy. A reference of a domain that a protein carries
        in an array is aligned on one copy (``region``): aligned whole, HMMER picks one finger and, with a ligand mutated, another."""
        assert {rule.id for rule in RULE_SET.rules if rule.copies == cr.BEST_COPY} == {"abc_nbd_atpase", "c2h2_zinc_finger", "protein_kinase_catalytic_triad"}
        assert all(rule.copies in cr.COPY_READINGS for rule in RULE_SET.rules)
        abc = _rule("abc_nbd_atpase")
        assert any(citation.get("id") == "18356296" and "only one of the two NBD composite sites" in citation["says"] for citation in abc.citations)
        c2h2 = _rule("c2h2_zinc_finger")
        assert c2h2.integrity_kind == cr.DOMAIN_KIND and "best finger" in c2h2.rationale
        assert {ref.uniprot: ref.region for ref in c2h2.references} == {"P25490": (321, 351), "Q13422": (140, 172)}
        model = c2h2.models[0]
        yy1 = next(ref for ref in c2h2.references if ref.uniprot == "P25490")
        whole = align_to_model(MODELS["PF00096"], REFERENCES["P25490"])
        on_whole = {value[0]: state for state, value in whole.states.items() if value}
        assert on_whole.get(yy1.position("cys1")) != model.site("cys1").match_state  # aligned whole, another finger is picked
        stretch = align_to_model(MODELS["PF00096"], *yy1.stretch(REFERENCES["P25490"]))
        assert assess(model, stretch, 0.70).status == COMPETENT
        broken = align_to_model(MODELS["PF00096"], *yy1.stretch(mutated(REFERENCES["P25490"], yy1.position("cys2"))))
        assert assess(model, broken, 0.70).status in (DEGRADED, NOT_ASSESSED)  # cys2 mutated: the finger's alignment stops before its ligands, which are then not read
        data = yaml.safe_load(RULES.read_text(encoding="utf-8"))
        broken_file = yaml.safe_load(RULES.read_text(encoding="utf-8"))
        broken_file["rules"][0]["copies"] = "first"
        with pytest.raises(cr.CatalyticRulesError, match="reads its copies"):
            cr.parse_rules(broken_file)
        assert all("copies" in rule for rule in data["rules"])

    def test_every_reference_is_the_pinned_sequence_and_holds_its_cited_residues(self):
        for rule in RULE_SET.rules:
            for ref in rule.references:
                sequence = REFERENCES[ref.uniprot]
                assert sequence_key(sequence) == ref.seq_key and len(sequence) == ref.length, ref.uniprot
                for cited in ref.residues.values():
                    assert sequence[int(cited[1:]) - 1] == cited[0], (ref.uniprot, cited)

    def test_the_models_are_the_pinned_pfam_models(self):
        texts = _model_texts()
        for accession, (_, model) in RULE_SET.by_model.items():
            assert not cr.model_problems(texts[accession], model), accession
            assert MODELS[accession].M == model.length and MODELS[accession].checksum == model.cksum

    @pytest.mark.parametrize("rule_id, uniprot", _cases())
    def test_each_site_is_the_match_state_its_cited_residue_aligns_to(self, rule_id, uniprot):
        """The positions were not typed: aligning the reference to the model puts each cited residue on the site's state."""
        rule = _rule(rule_id)
        ref = next(r for r in rule.references if r.uniprot == uniprot)
        model = _model_of(rule, ref)
        alignment = align_to_model(MODELS[model.accession], *ref.stretch(REFERENCES[uniprot]), flanks=False)
        on_state = {value[0]: state for state, value in alignment.states.items() if value}
        for site_id in ref.residues:
            assert on_state[ref.position(site_id)] == model.site(site_id).match_state, (rule_id, uniprot, site_id)
        assert model.extent[0] <= alignment.first and alignment.last <= model.extent[1]

    def test_each_extent_is_the_span_its_references_align_to(self):
        for rule in RULE_SET.rules:
            for model in rule.models:
                spans = [align_to_model(MODELS[model.accession], *r.stretch(REFERENCES[r.uniprot]), flanks=False) for r in rule.references if r.model == model.accession]
                assert model.extent == (min(a.first for a in spans), max(a.last for a in spans)), model.accession
        # Pfam's FMO-like model has 532 states and every reference aligns to its first ~220 (measured; the yeast FMO too)
        assert cr.load_rules().by_model["PF00743"][1].extent == (3, 220)

    @pytest.mark.parametrize("rule_id, uniprot", _cases())
    def test_every_active_rule_passes_on_its_reference_and_fails_on_a_mutated_copy(self, rule_id, uniprot):
        """The card's "Done when": each reference reads competent, and a copy with any essential residue mutated reads
        degraded (a supporting residue mutated leaves it competent)."""
        rule = _rule(rule_id)
        ref = next(r for r in rule.references if r.uniprot == uniprot)
        model = _model_of(rule, ref)
        sequence = REFERENCES[uniprot]
        result = assess(model, align_to_model(MODELS[model.accession], *ref.stretch(sequence)), 0.70)
        assert result.status == COMPETENT, result.reason
        assert all(call.state == PRESENT for call in result.calls if call.site.id in ref.residues)
        essential = [site for site in model.sites if site.essential]
        assert essential
        for site in model.sites:
            if site.id not in ref.residues:
                continue
            replacement = "G" if ref.residue(site.id) == "A" else "A"
            broken = assess(model, align_to_model(MODELS[model.accession], *ref.stretch(mutated(sequence, ref.position(site.id), replacement))), 0.70)
            if site.essential and (rule.id, uniprot, site.id) in EDGE_SITES:
                # the substituted residue stops the first alignment before the site (the last ligand of a zinc finger, the last residue of a model): the site is then
                # not read, which is no loss shown (UNREAD, never lost), and the rule says so
                assert broken.status == NOT_ASSESSED and site.id in broken.unread and not broken.lost, (site.id, broken.reason)
            elif site.essential:
                assert broken.status == DEGRADED, (site.id, broken.reason)
                # T821: in the 23 states of a C2H2 finger a mutated ligand can move its partner of the same pair off its state too (measured on both
                # references: cys2 takes cys1 along, his1 takes his2), never a ligand of the other pair; everywhere else the mutated site is the only one lost
                pairs = {"cys1": ["cys1", "cys2"], "cys2": ["cys1", "cys2"], "his1": ["his1", "his2"], "his2": ["his1", "his2"]}
                expected = [[site.id], pairs[site.id]] if rule.id == "c2h2_zinc_finger" else [[site.id]]
                assert broken.lost in expected, (site.id, broken.lost)
                call = next(c for c in broken.calls if c.site.id == site.id)
                assert call.state in (SUBSTITUTED, DELETED)
            elif site.marker:
                # a marker residue selects the members the rule is written for: without it the domain is outside the rule, never degraded
                assert broken.status == NOT_ASSESSED and broken.outside == [site.id], (site.id, broken.reason)
            else:
                assert broken.status == COMPETENT, (site.id, broken.reason)

    def test_the_cited_alternatives_keep_a_domain_competent(self):
        # the plant-like DTE form of the NSE/DTE motif (PubMed 17996718) in A. terreus aristolochene synthase
        terpene = _rule("class_i_terpene_synthase_metal")
        model = terpene.models[0]
        sequence = mutated(mutated(REFERENCES["Q9UR08"], 219, "D"), 223, "T")
        assert _assess(model, sequence).status == COMPETENT
        assert _assess(model, mutated(REFERENCES["Q9UR08"], 223, "A")).status == DEGRADED
        # an aspartate nucleophile in PF00561 (haloalkane dehalogenase and epoxide hydrolase references, M-CSA)
        hydrolase = _rule("alpha_beta_hydrolase_triad")
        abh1 = next(m for m in hydrolase.models if m.accession == "PF00561")
        assert abh1.site("nucleophile").residues == ("C", "D", "S")
        assert _assess(abh1, mutated(REFERENCES["P52279"], 110, "D")).status == COMPETENT
        # a cysteine nucleophile on PF00561 (PhaC of Allochromatium vinosum, T334), not on PF07859 (no reference has one)
        assert _assess(abh1, mutated(REFERENCES["P52279"], 110, "C")).status == COMPETENT
        assert _assess(abh1, mutated(REFERENCES["P45370"], 149, "S")).status == COMPETENT
        abh3 = next(m for m in hydrolase.models if m.accession == "PF07859")
        assert _assess(abh3, mutated(REFERENCES["O68884"], 202, "C")).status == DEGRADED
        # the acid is recorded, never decisive (Ollis et al. 1992; LinB's acid sits elsewhere, M-CSA M0467)
        assert not abh1.site("acid").essential
        # T365: Tgs1's AdoMet ribose acid is a D (human Asp-719, yeast Asp-126) or an E (Giardia Tgs2's Glu-91, PubMed 18775984)
        tgs1 = _rule("tgs1_cap_methyltransferase").models[0]
        assert _assess(tgs1, mutated(REFERENCES["Q96RS0"], 719, "E")).status == COMPETENT
        assert _assess(tgs1, mutated(REFERENCES["Q96RS0"], 719, "N")).status == DEGRADED

    def test_a_truncation_reads_truncated_model_and_a_deletion_degraded(self):
        p450 = _rule("p450_heme_thiolate").models[0]
        bm3 = REFERENCES["P14779"]  # heme Cys401 on match state 411
        # the C-terminal part of the domain gone: under 70 % of the model's extent
        short = _assess(p450, bm3[:250])
        assert short.status == TRUNCATED_MODEL and "under 70%" in short.reason
        # enough of the model, but the protein ends before the heme cysteine
        ends = _assess(p450, bm3[:395])
        assert ends.status == TRUNCATED_MODEL and ends.not_covered == ["heme_cys"] and "does not reach" in ends.reason
        assert next(c for c in ends.calls if c.site.id == "heme_cys").state == NOT_COVERED
        # the cysteine deleted in a whole protein: lost, not truncated
        deleted = _assess(p450, bm3[:400] + bm3[401:])
        assert deleted.status == DEGRADED and deleted.lost == ["heme_cys"]

    def test_a_site_past_the_aligned_span_is_unread_when_the_protein_could_hold_it(self):
        model = _rule("abc_nbd_atpase").models[0]
        states = {s: (100 + s, "X", "*") for s in range(1, 121)}  # states 1-120 hold residues 101-220
        alignment = Alignment(model="PF00005", length=137, states=states, first=1, last=120, region=(1, 400))
        calls = {c.site.id: c.state for c in catalytic.call_sites(model, alignment)}
        assert calls["catalytic_glu"] == catalytic.UNREAD  # state 134: the protein has 180 residues left to hold it, and no alignment placed a residue on it: no loss is shown
        ending = Alignment(model="PF00005", length=137, states=states, first=1, last=120, region=(1, 225))
        assert {c.site.id: c.state for c in catalytic.call_sites(model, ending)}["catalytic_glu"] == NOT_COVERED

    def test_nothing_aligned_is_not_assessed(self):
        model = _rule("abc_nbd_atpase").models[0]
        empty = Alignment(model="PF00005", length=137, states={s: None for s in range(1, 138)}, first=None, last=None)
        assert assess(model, empty, 0.7).status == NOT_ASSESSED

    def test_split_locations_are_one_domain_and_a_restart_is_another_copy(self):
        split = domains_of(
            "PF01494",
            [Location(265, 307, 284, 327, 259, 326, 26.6, None), Location(69, 174, 100, 213, 26, 211, 29.2, None)],
            405,
        )
        assert len(split) == 1 and split[0].region == (1, 405) and [loc.start for loc in split[0].locations] == [69, 265]
        copies = domains_of(
            "PF00005", [Location(1061, 1212, 1, 137, 1061, 1212, 115.8, None), Location(396, 553, 1, 137, 396, 553, 113.4, None)], 1285
        )
        assert [d.region for d in copies] == [(1, 807), (808, 1285)]

    def test_malformed_rules_are_refused(self):
        data = yaml.safe_load(RULES.read_text(encoding="utf-8"))
        assert cr.parse_rules(data).rules
        bad = json.loads(json.dumps(data))
        bad["rules"][0]["status"] = "maybe"
        with pytest.raises(cr.CatalyticRulesError, match="status"):
            cr.parse_rules(bad)
        bad = json.loads(json.dumps(data))
        bad["rules"][1]["models"].append(bad["rules"][0]["models"][0])
        with pytest.raises(cr.CatalyticRulesError, match="belongs to two rules|has a model without a cited reference"):
            cr.parse_rules(bad)
        bad = json.loads(json.dumps(data))
        bad["rules"][0]["models"][0]["sites"][0]["match_state"] = 1
        with pytest.raises(cr.CatalyticRulesError, match="outside the model's extent"):
            cr.parse_rules(bad)
        bad = json.loads(json.dumps(data))
        bad["rules"][0]["references"][0]["residues"] = {}
        with pytest.raises(cr.CatalyticRulesError, match="gives no residue"):
            cr.parse_rules(bad)
        bad = json.loads(json.dumps(data))
        for site in bad["rules"][0]["models"][0]["sites"]:
            site["essential"] = False
        with pytest.raises(cr.CatalyticRulesError, match="no essential site"):
            cr.parse_rules(bad)

    def test_the_threshold_is_a_fixed_default(self):
        assert TOOL_DEFAULTS["bgc_annotate"]["integrity_min_model_coverage"] == 0.70
        assert "bgc_annotate" in FIXED_SECTIONS
        assert catalytic.min_model_coverage() == 0.70


# --------------------------------------------------------------------------------------------------------------------
# The rules of four more families: glycoside hydrolase families 18 and 3, the zinc alcohol dehydrogenases and the protein kinases


class TestTheRulesOfFourFamilies:
    """Each rule reads its references competent (the generic tests above) and, here, the proteins it must read otherwise: the family's non-catalytic members degraded
    and listed as members_without, a gene that lacks the stretch with the nucleophile truncated, a zinc-free reductase outside the rule (never degraded), and a
    pseudokinase degraded where an active kinase is competent."""

    @staticmethod
    def _model(rule_id: str, accession: str) -> cr.ModelRule:
        return next(model for model in _rule(rule_id).models if model.accession == accession)

    def test_the_chitinase_like_lectin_without_the_catalytic_glutamate_is_degraded_and_listed(self):
        model = self._model("gh18_catalytic_glutamate", "PF00704")
        assert [(site.id, site.residues, site.essential) for site in model.sites] == [("proton_donor_glu", ("E",), True)]
        # chitinase-3-like protein 1 (YKL-40) has a leucine where the glutamate lies: no active chitinase, and one of the model's members_without
        result = _assess(model, NEGATIVES["P36222"])
        assert result.status == DEGRADED and result.lost == ["proton_donor_glu"], result.reason
        assert next(call for call in result.calls if call.site.id == "proton_donor_glu").residue == "L"
        assert "P36222" in model.members_without and len(model.members_without) == 53
        # the active chitinases of the references are not listed
        assert not {ref.uniprot for ref in _rule("gh18_catalytic_glutamate").references} & set(model.members_without)

    def test_a_gh3_protein_that_lacks_the_stretch_with_the_nucleophile_never_reads_competent(self):
        model = self._model("gh3_catalytic_nucleophile", "PF00933")
        assert [(site.id, site.residues, site.match_state) for site in model.sites] == [("nucleophile_asp", ("D",), 251)] and model.members_without == ()
        reference = REFERENCES["Q5BCC6"]
        assert _assess(model, reference).status == COMPETENT  # the characterized reference, Asp330 on the nucleophile's state
        # the gene of a Starship that lacks 102 residues of the reference (287 to 388), the nucleophile among them: truncated or degraded, never competent
        gene = _assess(model, NEGATIVES["SSB0005263.1_g00160"])
        assert gene.status == TRUNCATED_MODEL and "under 70%" in gene.reason, gene.reason  # the aligned homology covers 54 % of the model's extent
        assert gene.unread == ["nucleophile_asp"] and not gene.lost  # the nucleophile is not read: truncated, and no loss is shown
        # the reference with the same stretch cut out reads the same way
        cut = reference[:286] + reference[388:]
        assert len(cut) == len(reference) - 102 and _assess(model, cut).status == TRUNCATED_MODEL
        # a protein that has the stretch and an alanine for the nucleophile is degraded
        assert _assess(model, mutated(reference, 330, "A")).status == DEGRADED

    def test_a_zinc_free_reductase_is_outside_the_zinc_dehydrogenase_rule_and_never_degraded(self):
        model = self._model("zinc_alcohol_dehydrogenase_catalytic_zinc", "PF08240")
        assert [site.id for site in model.sites if site.marker] == ["structural_zinc_cys_1", "structural_zinc_cys_2", "structural_zinc_cys_3"]
        assert [site.id for site in model.sites if site.essential] == ["catalytic_zinc_cys", "catalytic_zinc_his"]
        # mokE (Monascus pilosus) and milB (Cordyceps militaris) have none of the three structural cysteines
        for accession in ("Q3S2U1", "G3JUI7"):
            result = _assess(model, NEGATIVES[accession])
            assert result.status == NOT_ASSESSED and result.outside and "outside the rule" in result.reason, (accession, result.reason)
        # a zinc alcohol dehydrogenase of the references reads competent (the generic tests); one that lost the catalytic cysteine or histidine reads degraded
        horse = REFERENCES["P00327"]
        assert _assess(model, horse).status == COMPETENT
        assert _assess(model, mutated(horse, 47, "A")).status == DEGRADED and _assess(model, mutated(horse, 68, "A")).status == DEGRADED
        # a plant reductase derived from the zinc enzymes (DPAS) keeps the structural zinc and lost the histidine: degraded, and listed
        derived = _assess(model, NEGATIVES["A0A1B1FHP3"])
        assert derived.status == DEGRADED and derived.lost == ["catalytic_zinc_his"], derived.reason
        assert "A0A1B1FHP3" in model.members_without and not {"Q3S2U1", "G3JUI7"} & set(model.members_without)

    def test_an_outside_the_rule_domain_makes_no_row_and_leaves_the_label_of_the_other_domains(self, tmp_path: Path):
        """The annotator writes no integrity_status row for a domain outside a rule (it is no finding about the protein), so it neither labels the gene nor lowers a
        competent domain beside it; a degraded domain of the same model is a row."""
        annotator = CatalyticIntegrity()
        reading = catalytic._RunReading(by_key={}, keys_found=set(), pfam_releases=set(), version="6.0.3.0", interpro_version="", json_sha256="", json_bytes=0, results=0)
        proteins = []
        for accession in ("Q3S2U1", "A0A1B1FHP3"):
            sequence = NEGATIVES[accession]
            key = sequence_key(sequence)
            location = Location(start=1, end=len(sequence), hmm_start=1, hmm_end=104, envelope_start=1, envelope_end=len(sequence), score=60.0, evalue=1e-10)
            reading.by_key[key] = catalytic._ProteinReading(length=len(sequence), locations={"PF08240": [location]})
            proteins.append(ProteinInput(key, sequence, (accession,)))
        annotator._reading, annotator._models, annotator._rule_set = reading, {"PF08240": MODELS["PF08240"]}, RULE_SET
        rows = annotator.annotate(proteins, tmp_path, None)  # type: ignore[arg-type]
        assert rows[proteins[0].seq_key] == []  # mokE: outside the rule, no row of any kind
        statuses = [row["feature_id"] for row in rows[proteins[1].seq_key] if row["feature_type"] == "integrity_status"]
        assert statuses == ["PF08240:degraded"]
        degraded = next(row for row in rows[proteins[1].seq_key] if row["feature_type"] == "integrity_status")
        assert "A0A1B1FHP3" in degraded["qualifiers"]["members_without"] and degraded["qualifiers"]["lost_essential_sites"] == ["catalytic_zinc_his"]
        assert annotator._outside == 1

    def test_the_kinase_rule_reads_a_pseudokinase_degraded_and_an_active_kinase_competent(self):
        rule = _rule("protein_kinase_catalytic_triad")
        assert rule.copies == cr.BEST_COPY and [model.accession for model in rule.models] == ["PF00069", "PF07714"]
        pkinase, tyrosine = (self._model("protein_kinase_catalytic_triad", accession) for accession in ("PF00069", "PF07714"))
        assert [site.id for site in pkinase.sites if site.essential] == ["catalytic_lys", "hrd_asp", "dfg_asp"]
        # the catalytic-loop aspartate is recorded and does not decide in PF07714 (an Asn stands there in 8 % of its reviewed domains)
        assert [site.id for site in tyrosine.sites if site.essential] == ["catalytic_lys", "dfg_asp"]
        # active kinases: PKA's catalytic subunit (cattle, P00517, PF00069) and the insulin receptor (P06213, PF07714)
        assert _assess(pkinase, REFERENCES["P00517"]).status == COMPETENT
        assert _assess(tyrosine, REFERENCES["P06213"]).status == COMPETENT
        # pseudokinases: STRAD alpha (Q7RTN6, PF00069) has no DFG aspartate, PTK7 (Q13308, PF07714) has an alanine for it
        strad = _assess(pkinase, NEGATIVES["Q7RTN6"])
        assert strad.status == DEGRADED and "dfg_asp" in strad.lost, strad.reason
        ptk7 = _assess(tyrosine, NEGATIVES["Q13308"])
        assert ptk7.status == DEGRADED and ptk7.lost == ["dfg_asp"], ptk7.reason
        assert {"Q7RTN6", "Q9H4A3"} <= set(pkinase.members_without) and "Q13308" in tyrosine.members_without
        # WNK1 is an active kinase that carries its lysine elsewhere: degraded, and listed (a WNK reference would keep its E1)
        wnk = _assess(pkinase, NEGATIVES["Q9H4A3"])
        assert wnk.status == DEGRADED and wnk.lost == ["catalytic_lys"], wnk.reason
        # HER3 (ERBB3) is a pseudokinase that keeps the lysine and the DFG aspartate: the rule does not see it (its catalytic-loop Asn is recorded, not decisive)
        assert _assess(tyrosine, NEGATIVES["P21860"]).status == COMPETENT

    def test_a_deletion_the_first_alignment_does_not_bridge_does_not_hide_the_nucleophile(self):
        """The alignment of the whole protein stops where a deletion is too long for it to bridge; the residues after it are aligned once more, alone, and a residue placed
        on a state with HMMER's posterior probability of at least 0.95 counts. The gene lacks 31 residues of the reference (289 to 319) and carries the nucleophile after them."""
        model = self._model("gh3_catalytic_nucleophile", "PF00933")
        hmm = MODELS["PF00933"]
        gene = NEGATIVES["SSB0005202.1_g00190"]
        first = align_to_model(hmm, gene, flanks=False)
        assert first.last < 251 and assess(model, first, 0.70).status == TRUNCATED_MODEL  # the first alignment alone: 60 % of the extent, the nucleophile past its end
        read = align_to_model(hmm, gene)
        assert read.states[251][1] == "D" and 251 in read.flank_states and read.states[251][2] == catalytic.CONFIDENT
        assert all(read.states[state][2] == catalytic.CONFIDENT for state in read.flank_states)  # nothing is kept from a flank alignment with less confidence
        assert [call.state for call in catalytic.call_sites(model, read)] == [PRESENT]
        assert assess(model, read, 0.70).status == COMPETENT
        # the reference with the same 31 residues cut out reads the same way, and with the nucleophile replaced it is degraded
        cut = REFERENCES["Q5BCC6"][:288] + REFERENCES["Q5BCC6"][319:]
        assert _assess(model, cut).status == COMPETENT
        # a residue that only the second alignment reads counts only where HMMER is confident of it: with the nucleophile replaced that confidence goes, and the site is
        # not read (never read as present)
        assert _assess(model, mutated(cut, 330 - 31, "A")).status != COMPETENT

    def test_a_lysine_before_the_start_of_the_alignment_is_not_read_and_never_lost(self):
        """The alignment of a kinase domain may start after the lysine's state; the protein has residues before it (here CVRK) and no alignment places one on the state: the
        site is unread, the label not_assessed, and nothing says the lysine is lost."""
        model = self._model("protein_kinase_catalytic_triad", "PF00069")
        result = _assess(model, NEGATIVES["SSB000035.1_g00230"])
        assert result.status == NOT_ASSESSED and result.unread == ["catalytic_lys"] and not result.lost and not result.not_covered, result.reason
        assert next(call for call in result.calls if call.site.id == "catalytic_lys").state == catalytic.UNREAD
        assert "no loss is shown" in result.reason
        # a protein that ends before the state has no residue to hold it: truncated, as before
        ends = _assess(model, REFERENCES["P00517"][80:])
        assert ends.status == TRUNCATED_MODEL and ends.not_covered == ["catalytic_lys"]

    def test_a_marker_site_is_never_essential(self):
        data = yaml.safe_load(RULES.read_text(encoding="utf-8"))
        rule = next(r for r in data["rules"] if r["id"] == "zinc_alcohol_dehydrogenase_catalytic_zinc")
        marker = next(site for site in rule["models"][0]["sites"] if site.get("marker"))
        marker["essential"] = True
        with pytest.raises(cr.CatalyticRulesError, match="marker site and an essential site"):
            cr.parse_rules(data)


# --------------------------------------------------------------------------------------------------------------------
# The asset


class TestTheModels:
    def test_setup_copies_the_pinned_models_from_the_interproscan_install(self, installed):
        health = cr.check_catalytic_integrity_health()
        assert health["ready"] and health["rules"] == {"active": 32, "draft": 0} and health["pfam_release"] == "38.2"
        manifest = json.loads((installed / cr.MANIFEST_FILE).read_text(encoding="utf-8"))
        assert manifest["pfam_release"] == "38.2" and len(manifest["models"]) == 44 and manifest["licence"] == "CC0 1.0"
        assert sorted(cr.load_models(installed)) == sorted(RULE_SET.by_model)
        before = (installed / cr.MODELS_FILE).stat().st_mtime_ns
        cr.bootstrap_catalytic_integrity()  # complete: kept
        assert (installed / cr.MODELS_FILE).stat().st_mtime_ns == before

    def test_setup_refuses_a_model_that_is_not_the_pinned_one(self, tmp_path, monkeypatch):
        texts = _model_texts()
        texts["PF00067"] = texts["PF00067"].replace(b"NAME  p450", b"NAME  p451")
        install = _fake_install(tmp_path / "ips", texts=texts)
        root = tmp_path / "assets"
        monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
        monkeypatch.setenv("FUNSUITE_CATALYTIC_INTEGRITY_DIR", str(root))
        with pytest.raises(RuntimeError, match="PF00067: the model's sha256 is not the pinned one"):
            cr.bootstrap_catalytic_integrity()
        assert not (root / cr.MODELS_FILE).exists()

    def test_setup_refuses_another_pfam_release(self, tmp_path, monkeypatch):
        install = _fake_install(tmp_path / "ips", release="39.0")
        monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
        monkeypatch.setenv("FUNSUITE_CATALYTIC_INTEGRITY_DIR", str(tmp_path / "assets"))
        with pytest.raises(RuntimeError, match="holds Pfam 39.0; the catalytic rules were written on Pfam 38.2"):
            cr.bootstrap_catalytic_integrity()

    def test_setup_needs_interproscan(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(tmp_path / "nowhere"))
        monkeypatch.setenv("FUNSUITE_CATALYTIC_INTEGRITY_DIR", str(tmp_path / "assets"))
        with pytest.raises(RuntimeError, match="copies its Pfam models from the installed InterProScan"):
            cr.bootstrap_catalytic_integrity()

    def test_the_preflight_names_the_setup_command(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_CATALYTIC_INTEGRITY_DIR", str(tmp_path / "assets"))
        health = cr.check_catalytic_integrity_health()
        assert not health["ready"] and "funsuite setup --tools catalytic_integrity" in health["errors"][0]
        assert "FUNSUITE_CATALYTIC_INTEGRITY_DIR names this directory" in health["errors"][0]

    def test_a_changed_installed_model_is_refused(self, installed):
        path = installed / cr.MODELS_FILE
        path.write_bytes(path.read_bytes().replace(b"NAME  Zn_clus", b"NAME  Zn_club"))
        health = cr.check_catalytic_integrity_health()
        assert not health["ready"] and "is not the file its manifest records" in health["errors"][0]

    def test_the_setup_step_and_the_preflight_are_wired(self):
        from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL, check_tool_health

        assert "catalytic_integrity" in KNOWN_TOOLS
        assert SETUP_STEP_BY_TOOL["catalytic_integrity"].requires == ("interproscan",)
        assert check_tool_health("catalytic_integrity")["name"] == "catalytic_integrity"


# --------------------------------------------------------------------------------------------------------------------
# The annotator on a real run


class TestTheRows:
    def test_the_labels_of_the_real_domains(self, annotated):
        sample, report = annotated
        labels = sorted((r["locus_tag"], r["feature_id"]) for r in _table(sample) if r["feature_type"] == "integrity_status" and r["method"] == INTEGRITY_METHOD)
        assert labels == [
            ("AFUA_6G00290", "PF00155:competent"),
            ("AFUA_6G00310", "PF00450:competent"),
            ("AFUA_6G00680", "PF11807:competent"),
            ("AFUA_6G03375", "PF00144:truncated_model"),
            ("AFUA_6G03470", "PF00005:competent"),
            ("AFUA_6G03470", "PF00005:competent"),
            ("AFUA_6G03490", "PF01494:competent"),
            ("AFUA_6G03520", "PF13561:competent"),
            ("AFUA_6G08560", "PF07993:competent"),
            ("AFUA_6G08610", "PF09445:competent"),
            ("AFUA_6G09520", "PF07859:truncated_model"),
            ("AFUA_6G09630", "PF00172:competent"),
            ("AFUA_6G09670", "PF00067:competent"),
            ("AFUA_6G09680", "PF00891:competent"),
            ("AFUA_6G09730", "PF00067:truncated_model"),
            ("AFUA_6G09770", "PF19086:truncated_model"),
            ("AFUA_6G12060", "PF01494:truncated_model"),
            ("AFUA_6G13790", "PF00743:competent"),
            ("AFUA_6G13970", "PF01494:degraded"),
        ]
        assert not _rows(sample, "AFUA_6G09610")  # the NRPS: no rule domain (its sites are antiSMASH --asf's)

    def test_a_degraded_fad_monooxygenase(self, annotated):
        sample, _ = annotated
        (status,) = _rows(sample, "AFUA_6G13970", "integrity_status")
        q = status["qualifiers"]
        assert q["status"] == DEGRADED and q["lost_essential_sites"] == ["gxgxxg_gly2"]
        assert q["reason"] == "essential residue(s) lost: gxgxxg_gly2 (G expected, S at 9)"
        assert "not a call that the protein is nonfunctional" in q["degraded_means"]
        assert _proteins()["AFUA_6G13970"][6:12] == "GGSIAG"  # its motif reads GxSxxG
        site = next(r for r in _rows(sample, "AFUA_6G13970", "catalytic_site") if r["feature_id"] == "fad_class_a_monooxygenase:gxgxxg_gly2")
        assert (site["q_start"], site["q_end"]) == ("9", "9")
        assert site["qualifiers"]["state"] == SUBSTITUTED and site["qualifiers"]["observed"] == "S" and site["qualifiers"]["expected"] == ["G"]
        assert site["qualifiers"]["essential"] is True and site["qualifiers"]["posterior_probability"]

    def test_the_rows_carry_their_provenance(self, annotated):
        sample, _ = annotated
        rows = _table(sample)
        pirsr = [row for row in rows if row["method"] == catalytic.PIRSR_METHOD]  # T824: InterProScan's PIRSR rows name their own database
        assert pirsr and all(row["db_name"] == "PIRSR" and row["db_version"] == "2025_05" and row["feature_type"] == "integrity_status" for row in pirsr)
        rows = [row for row in rows if row not in pirsr]
        for row in rows:
            assert row["tool"] == "funsuite" and row["annotator"] == ANNOTATOR
            assert row["evidence_class"] == "rule_based_inference" and row["level_hint"] == "E3"
            assert row["db_name"] == cr.DATABASE_NAME and row["db_version"] == cr.rules_sha256()[:16]
            assert row["method"] == (SITE_METHOD if row["feature_type"] == "catalytic_site" else INTEGRITY_METHOD)
            assert row["qualifiers"]["pfam_release"] == "38.2" and row["qualifiers"]["aligner"].startswith("hmmalign (pyhmmer ")
        for row in rows:
            if row["feature_type"] == "catalytic_site":
                assert row["q_start"] == row["q_end"] and re.fullmatch(r"[a-z0-9_]+:[a-z0-9_]+", row["feature_id"])
                position = int(row["q_start"])
                assert _proteins()[row["locus_tag"]][position - 1] == row["qualifiers"]["observed"]
        # the vocabulary gives both feature types to this annotator; antiSMASH's active-site finder (antismash_harvest, T534) is the second emitter of integrity_status
        assert [e.annotator for e in vocabulary().feature_types["catalytic_site"].emitters] == [ANNOTATOR]
        assert [e.annotator for e in vocabulary().feature_types["integrity_status"].emitters] == [ANNOTATOR, "antismash_harvest"]

    def test_a_supporting_site_is_a_row_that_decides_nothing(self, annotated):
        sample, _ = annotated
        sites = {r["feature_id"]: r for r in _rows(sample, "AFUA_6G03520", "catalytic_site")}
        assert set(sites) == {"sdr_tyr_lys:serine", "sdr_tyr_lys:tyrosine", "sdr_tyr_lys:lysine"}
        serine = sites["sdr_tyr_lys:serine"]["qualifiers"]
        assert serine["essential"] is False and serine["state"] == PRESENT
        (status,) = _rows(sample, "AFUA_6G03520", "integrity_status")
        assert [s["site"] for s in status["qualifiers"]["sites"] if not s["essential"]] == ["serine"]

    def test_the_serine_carboxypeptidase_aspartate_is_a_supporting_row(self, annotated):
        """T388 (decision 44): the Asp410 of AFUA_6G00310 (BGC_001) is a site row that decides nothing; its serine and its
        histidine decide the label, competent."""
        sample, _ = annotated
        rows = _rows(sample, "AFUA_6G00310", "catalytic_site")
        assert {r["feature_id"]: (int(r["q_start"]), r["qualifiers"]["essential"]) for r in rows} == {
            "serine_carboxypeptidase_triad:serine": (205, True),
            "serine_carboxypeptidase_triad:aspartate": (410, False),
            "serine_carboxypeptidase_triad:histidine": (489, True),
        }
        (status,) = _rows(sample, "AFUA_6G00310", "integrity_status")
        assert status["qualifiers"]["status"] == COMPETENT and status["feature_id"] == "PF00450:competent"
        assert [s["site"] for s in status["qualifiers"]["sites"] if not s["essential"]] == ["aspartate"]

    def test_a_carboxylesterase_is_labelled_by_the_triad_rule(self, tmp_path, installed):
        """T486, the card's acceptance on a protein of PF00135: the human carboxylesterase 1 (a reference, so competent) and a
        copy with an Asp on the serine's state, as VdtD of Paecilomyces variotii has, whose InterProScan Pfam match is made
        here (the fixture's nineteen proteins hold no PF00135); the labels and the three site rows follow the rule."""
        ces1 = REFERENCES["P23141"]
        proteins = {"TEST_CES1": ces1, "TEST_VDTD": mutated(ces1, 221, "D")}
        data = _json()
        for sequence in proteins.values():
            location = {
                "start": 1,
                "end": len(sequence),
                "representative": False,
                "hmmStart": 2,
                "hmmEnd": 515,
                "hmmLength": 515,
                "hmmBounds": "N_TERMINAL_COMPLETE",
                "evalue": 1.0e-150,
                "score": 500.0,
                "envelopeStart": 1,
                "envelopeEnd": len(sequence),
                "location-fragments": [{"start": 1, "end": len(sequence), "dc-status": "CONTINUOUS"}],
            }
            signature = {
                "accession": "PF00135",
                "name": "COesterase",
                "description": "Carboxylesterase family",
                "type": "Domain",
                "signatureLibraryRelease": {"library": "Pfam", "version": "38.2"},
                "entry": None,
            }
            match = {"signature": signature, "model-ac": "PF00135", "evalue": 1.0e-150, "score": 500.0, "source": "Pfam", "locations": [location]}
            data["results"].append({"sequence": sequence, "md5": sequence_key(sequence)[:32].upper(), "matches": [match], "xref": []})
        sample = _tree(tmp_path, bgcs={"BGC_001": sorted(proteins)}, proteins=proteins)
        _run(sample, fake=_fake(data=data))
        (competent,) = _rows(sample, "TEST_CES1", "integrity_status")
        (degraded,) = _rows(sample, "TEST_VDTD", "integrity_status")
        assert (competent["feature_id"], degraded["feature_id"]) == ("PF00135:competent", "PF00135:degraded")
        q = degraded["qualifiers"]
        assert q["status"] == DEGRADED and q["lost_essential_sites"] == ["nucleophile"] and q["rule"] == "carboxylesterase_triad"
        assert q["reason"] == "essential residue(s) lost: nucleophile (S expected, D at 221)"
        assert competent["qualifiers"]["status"] == COMPETENT and competent["qualifiers"]["coverage"] > 0.99
        sites = {r["feature_id"]: (int(r["q_start"]), r["qualifiers"]["state"], r["qualifiers"]["essential"]) for r in _rows(sample, "TEST_CES1", "catalytic_site")}
        assert sites == {
            "carboxylesterase_triad:nucleophile": (221, PRESENT, True),
            "carboxylesterase_triad:histidine": (468, PRESENT, True),
            "carboxylesterase_triad:acid": (354, PRESENT, True),
        }
        lost = next(r for r in _rows(sample, "TEST_VDTD", "catalytic_site") if r["feature_id"].endswith(":nucleophile"))
        assert lost["qualifiers"]["state"] == SUBSTITUTED and lost["qualifiers"]["observed"] == "D" and lost["qualifiers"]["expected"] == ["S"]

    def test_a_site_two_models_of_one_rule_place_on_one_residue_is_one_row(self, tmp_path, installed):
        """A short-chain dehydrogenase whose N-terminal half matches PF00106 and whose C-terminal half matches PF13561 (both
        models of ``sdr_tyr_lys``; InterProScan keeps the two matches because they do not overlap, as on a real fungal SDR
        split by an insertion) is aligned to each model whole, and both read the triad on the same three residues. Those
        are one feature each (one evidence id): one row per site, the first model's, with the other model's call in
        ``also_read_by``. Before, the two rows of one id failed the chunk and no evidence table was written. The protein
        is the rule's reference P00334 (S140, Y153, K157); the two locations are made here."""
        sequence = REFERENCES["P00334"]
        data = _json()
        matches = []
        for accession, name, (start, end), (hmm_start, hmm_end), length in (
            ("PF00106", "adh_short", (7, 100), (2, 90), 195),
            ("PF13561", "adh_short_C2", (130, 250), (122, 234), 236),
        ):
            location = {
                "start": start,
                "end": end,
                "representative": False,
                "hmmStart": hmm_start,
                "hmmEnd": hmm_end,
                "hmmLength": length,
                "hmmBounds": "INCOMPLETE",
                "evalue": 1.0e-30,
                "score": 100.0,
                "envelopeStart": start,
                "envelopeEnd": end,
                "location-fragments": [{"start": start, "end": end, "dc-status": "CONTINUOUS"}],
            }
            signature = {
                "accession": accession,
                "name": name,
                "description": name,
                "type": "Domain",
                "signatureLibraryRelease": {"library": "Pfam", "version": "38.2"},
                "entry": None,
            }
            matches.append({"signature": signature, "model-ac": accession, "evalue": 1.0e-30, "score": 100.0, "source": "Pfam", "locations": [location]})
        data["results"].append({"sequence": sequence, "md5": sequence_key(sequence)[:32].upper(), "matches": matches, "xref": []})
        proteins = {"TEST_SDR": sequence}
        sample = _tree(tmp_path, bgcs={"BGC_001": ["TEST_SDR"]}, proteins=proteins)
        report = _run(sample, fake=_fake(data=data))
        (run,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run.status != "failed", run.reason
        sites = _rows(sample, "TEST_SDR", "catalytic_site")
        assert sorted((r["feature_id"], int(r["q_start"])) for r in sites) == [
            ("sdr_tyr_lys:lysine", 157),
            ("sdr_tyr_lys:serine", 140),
            ("sdr_tyr_lys:tyrosine", 153),
        ]
        assert len({r["evidence_id"] for r in sites}) == 3
        for row in sites:
            q = row["qualifiers"]
            assert q["model"] == "PF00106" and q["state"] == PRESENT
            (other,) = q[catalytic.ALSO_READ_BY]
            assert other["model"] == "PF13561" and other["model_version"] == "PF13561.13" and other["state"] == PRESENT
            assert other["observed"] == q["observed"] and other["match_state"] != q["match_state"]
        assert sorted(r["feature_id"] for r in _rows(sample, "TEST_SDR", "integrity_status")) == ["PF00106:competent", "PF13561:competent"]

    def test_the_rows_of_one_protein_merge_only_a_site_on_the_same_residue(self):
        """:func:`catalytic.add_domain_rows` on rows made here: the same site on another residue, another site on the same
        residue and every ``integrity_status`` row are kept; only the same site on the same residue is folded."""

        def site(feature_id: str, residue: int, model: str) -> dict[str, Any]:
            return {"feature_type": "catalytic_site", "feature_id": feature_id, "q_start": residue, "q_end": residue, "db_version": "v",
                    "qualifiers": {"model": model, "state": PRESENT, "observed": "Y"}}

        def status(model: str) -> dict[str, Any]:
            return {"feature_type": "integrity_status", "feature_id": f"{model}:competent", "q_start": 1, "q_end": 9, "db_version": "v", "qualifiers": {}}

        rows: list[dict[str, Any]] = []
        catalytic.add_domain_rows(rows, [site("r:tyrosine", 10, "PF1"), status("PF1")])
        catalytic.add_domain_rows(rows, [site("r:tyrosine", 10, "PF2"), site("r:tyrosine", 11, "PF2"), site("r:lysine", 10, "PF2"), status("PF2")])
        assert [(r["feature_id"], r["q_start"], r["qualifiers"]["model"] if r["feature_type"] == "catalytic_site" else None) for r in rows] == [
            ("r:tyrosine", 10, "PF1"),
            ("PF1:competent", 1, None),
            ("r:tyrosine", 11, "PF2"),
            ("r:lysine", 10, "PF2"),
            ("PF2:competent", 1, None),
        ]
        assert [call["model"] for call in rows[0]["qualifiers"][catalytic.ALSO_READ_BY]] == ["PF2"]
        assert all(catalytic.ALSO_READ_BY not in r["qualifiers"] for r in rows[1:])

    def test_two_copies_of_a_domain_are_two_labels(self, annotated):
        sample, _ = annotated
        statuses = _rows(sample, "AFUA_6G03470", "integrity_status")
        assert [(int(r["q_start"]), int(r["q_end"])) for r in statuses] == [(396, 553), (1061, 1212)]
        lysines = [int(r["q_start"]) for r in _rows(sample, "AFUA_6G03470", "catalytic_site") if r["feature_id"].endswith(":walker_a_lys")]
        assert len(lysines) == 2 and all(_proteins()["AFUA_6G03470"][p - 1] == "K" for p in lysines)

    def test_a_split_domain_is_one_label_and_a_short_one_is_truncated(self, annotated):
        sample, _ = annotated
        (split,) = _rows(sample, "AFUA_6G12060", "integrity_status")
        q = split["qualifiers"]
        assert len(q["interproscan_locations"]) == 2 and q["status"] == TRUNCATED_MODEL and q["coverage"] < 0.70
        assert set(q["uncovered_essential_sites"]) == {"gxgxxg_gly1", "gxgxxg_gly2", "gxgxxg_gly3"}
        (p450,) = _rows(sample, "AFUA_6G09730", "integrity_status")
        assert p450["qualifiers"]["status"] == TRUNCATED_MODEL and "under 70%" in p450["qualifiers"]["reason"]
        # its heme cysteine is there all the same, as a site row
        (cys,) = _rows(sample, "AFUA_6G09730", "catalytic_site")
        assert cys["qualifiers"]["state"] == PRESENT and cys["qualifiers"]["observed"] == "C"

    def test_the_heme_cysteine_row_says_whether_its_motif_is_the_canonical_one(self, annotated):
        """T488 (comparison row B22): the ``catalytic_site`` row of the P450 heme-thiolate Cys carries ``motif_canonical``: do the
        ten residues F-x-x-G-x-R-x-C-x-G around it hold? Evidence beside the label, which rests on the Cys alone: R. edulis has
        the Cys in 57 of 59 P450s and the canonical motif in 45."""
        sample, _ = annotated
        proteins = _proteins()
        for tag, canonical in (("AFUA_6G09670", True), ("AFUA_6G09730", False)):
            (cys,) = _rows(sample, tag, "catalytic_site")
            q, position = cys["qualifiers"], int(cys["q_start"])
            window = proteins[tag][position - 8 : position + 2]
            assert (cys["feature_id"], q["observed"], q["state"]) == ("p450_heme_thiolate:heme_cys", "C", PRESENT)
            assert q["motif"] == "FxxGxRxCxG" and q["motif_window"] == window and window[7] == "C"
            by_hand = window[0] == "F" and window[3] == "G" and window[5] == "R" and window[9] == "G"
            assert q["motif_canonical"] is by_hand is canonical, (tag, window)
            assert "evidence only" in q["motif_note"] and q["motif_source"].startswith("the P450 heme-binding signature")
        # the integrity label is the Cys alone: a domain with a non-canonical motif is not degraded for it
        (status,) = _rows(sample, "AFUA_6G09670", "integrity_status")
        assert status["qualifiers"]["status"] == COMPETENT and "motif_canonical" not in status["qualifiers"]
        # no other rule's site carries a motif
        assert not [r for r in _table(sample) if r["feature_type"] == "catalytic_site" and r["feature_id"] != "p450_heme_thiolate:heme_cys" and "motif" in r["qualifiers"]]

    def test_the_motif_of_the_references_and_its_edges(self):
        motif = catalytic.HEME_MOTIF
        bm3, nor = REFERENCES["P14779"], REFERENCES["P23295"]  # heme Cys401 and Cys352
        assert motif.qualifiers(bm3, 401)["motif_window"] == "FGNGQRACIG" and motif.qualifiers(bm3, 401)["motif_canonical"] is True
        assert motif.qualifiers(nor, 352)["motif_window"] == "FGFGDHRCIA" and motif.qualifiers(nor, 352)["motif_canonical"] is False
        # one residue of the signature changed: no longer canonical; a lower-case residue is read as its upper case
        assert motif.qualifiers(mutated(bm3, 394, "A"), 401)["motif_canonical"] is False
        assert motif.qualifiers(bm3[:393] + bm3[393:403].lower() + bm3[403:], 401)["motif_canonical"] is True
        # the window is outside the protein: not assessable, never False
        edge = motif.qualifiers(bm3, 5)
        assert edge["motif_window"] is None and edge["motif_canonical"] is None
        assert motif.qualifiers(bm3[:402], 401)["motif_canonical"] is None
        assert catalytic.SITE_MOTIFS == {"p450_heme_thiolate:heme_cys": motif}

    def test_the_rules_t334_added_on_real_domains(self, annotated):
        """The three families T334 gave a rule, on their real Af293 domains, and the GD motif of the FAD monooxygenases."""
        sample, _ = annotated

        def sites(locus_tag: str) -> dict[str, tuple[int, str, str]]:
            return {
                r["feature_id"]: (int(r["q_start"]), r["qualifiers"]["observed"], r["qualifiers"]["state"])
                for r in _rows(sample, locus_tag, "catalytic_site")
            }

        # a serine carboxypeptidase (BGC_001): its Ser-Asp-His triad on the states wheat CPD-WII's cited residues align to
        assert sites("AFUA_6G00310") == {
            "serine_carboxypeptidase_triad:serine": (205, "S", PRESENT),
            "serine_carboxypeptidase_triad:aspartate": (410, "D", PRESENT),
            "serine_carboxypeptidase_triad:histidine": (489, "H", PRESENT),
        }
        # GliM's catalytic histidine (BGC_007, the gliotoxin O-methyltransferase)
        assert sites("AFUA_6G09680") == {"methyltransf_2_catalytic_histidine:histidine": (338, "H", PRESENT)}
        # a 107-residue fragment of a beta-lactamase-fold domain: 23 % of the model's extent
        (fragment,) = _rows(sample, "AFUA_6G03375", "integrity_status")
        assert fragment["qualifiers"]["status"] == TRUNCATED_MODEL and fragment["qualifiers"]["coverage"] < 0.25
        # the GD motif (FxxGD) of the degraded FAD monooxygenase is there: only its GxGxxG lost a glycine
        assert {k: v for k, v in sites("AFUA_6G13970").items() if ":gd_" in k} == {
            "fad_class_a_monooxygenase:gd_gly": (305, "G", PRESENT),
            "fad_class_a_monooxygenase:gd_asp": (306, "D", PRESENT),
        }
        (status,) = _rows(sample, "AFUA_6G13970", "integrity_status")
        assert status["qualifiers"]["lost_essential_sites"] == ["gxgxxg_gly2"]

    def test_the_rules_t365_added_on_real_domains(self, annotated):
        """T365 on its real Af293 domains (BGC_006 and BGC_003): the reductase (R) domain of the NRPS-like A-T-R protein
        AFUA_6G08560 (decision 43), the Tgs1-family methyltransferase AFUA_6G08610 (an E on the ribose acid's state, as in
        Giardia Tgs2) and the Walker B aspartate of the two ABC domains of AFUA_6G03470."""
        sample, _ = annotated

        def sites(locus_tag: str) -> dict[str, tuple[int, str, str]]:
            return {
                r["feature_id"]: (int(r["q_start"]), r["qualifiers"]["observed"], r["qualifiers"]["state"])
                for r in _rows(sample, locus_tag, "catalytic_site")
            }

        assert sites("AFUA_6G08560") == {
            "thioester_reductase_tyr_lys:tyrosine": (840, "Y", PRESENT),
            "thioester_reductase_tyr_lys:lysine": (844, "K", PRESENT),
        }
        assert _proteins()["AFUA_6G08560"][839:844] == "YAQSK"  # its YxxxK
        (reductase,) = _rows(sample, "AFUA_6G08560", "integrity_status")
        assert reductase["qualifiers"]["status"] == COMPETENT and reductase["feature_id"] == "PF07993:competent"
        assert sites("AFUA_6G08610") == {
            "tgs1_cap_methyltransferase:adomet_asp": (80, "D", PRESENT),
            "tgs1_cap_methyltransferase:ribose_acid": (105, "E", PRESENT),
            "tgs1_cap_methyltransferase:cap_trp": (157, "W", PRESENT),
        }
        assert _proteins()["AFUA_6G08610"][153:157] == "SPPW"
        aspartates = sorted(
            int(r["q_start"]) for r in _rows(sample, "AFUA_6G03470", "catalytic_site") if r["feature_id"] == "abc_nbd_atpase:walker_b_asp"
        )
        assert aspartates == [549, 1208] and all(_proteins()["AFUA_6G03470"][p - 1 : p + 1] == "DE" for p in aspartates)

    def test_the_fmo_like_extent(self, annotated):
        sample, _ = annotated
        (fmo,) = _rows(sample, "AFUA_6G13790", "integrity_status")
        q = fmo["qualifiers"]
        # the first alignment of the whole protein covers a part of the 532 states; the residues after it, aligned once more, reach further states: the extent is what counts
        assert q["status"] == COMPETENT and q["model_extent"] == [3, 220] and q["coverage"] >= 0.5 and q["flank_alignments"] >= 1 and len(q["aligned_blocks"]) >= 2

    def test_upstream_sites_at_the_same_residue_are_cross_referenced(self, annotated):
        sample, report = annotated
        (lys,) = _rows(sample, "AFUA_6G00290", "catalytic_site")
        members = {(s["member"], s["description"]) for s in lys["qualifiers"]["upstream_sites"]}
        assert ("PIRSR", "MOD_RES: N6-(pyridoxal phosphate)lysine") in members
        assert all(s["start"] <= int(lys["q_start"]) <= s["end"] for s in lys["qualifiers"]["upstream_sites"])
        assert _summary(report)["catalytic_sites"]["with_an_upstream_site"] > 0

    def test_interproscan_pirsr_gives_positive_only_rows_with_its_sites(self, annotated):
        """T824 (option A): a PIRSR location InterProScan reported with an active-site or metal site is one ``integrity_status`` row
        ``<PIRSR rule>:competent``, positive only, with the reported sites and the rule that reads them; a group with binding sites only gives none."""
        sample, report = annotated
        rows = [r for r in _table(sample) if r["feature_type"] == "integrity_status" and r["method"] == catalytic.PIRSR_METHOD]
        assert rows, "the fixture's InterProScan run holds PIRSR matches with catalytic sites"
        for row in rows:
            q = row["qualifiers"]
            assert row["feature_id"].startswith("PIRSR") and row["feature_id"].endswith(":competent")
            assert q["integrity_source"] == "pirsr" and q["positive_only"] is True and q["integrity_kind"] == "catalytic" and q["status"] == "competent"
            assert set(q["site_labels"]) & {"ACT_SITE", "METAL"} and q["sites"] and q["status_rule"] == catalytic.PIRSR_RULE
            assert q["interproscan_version"]
        assert _summary(report)["pirsr"]["rows"] == len(rows) and _summary(report)["pirsr"]["genes"] == len({r["locus_tag"] for r in rows})
        # a binding-only group gives no row
        binding = {"signature": "PIRSR000000-1", "release": "2025_05", "start": 1, "end": 90, "evalue": 1e-20, "score": 50.0,
                   "sites": [{"description": "BINDING: NAD", "residue": "T", "start": 12, "end": 12}]}
        assert catalytic.pirsr_rows([binding], "6.0.3.0") == []
        metal = dict(binding, sites=[*binding["sites"], {"description": "METAL: Zn(2+)", "residue": "H", "start": 40, "end": 40}])
        (made,) = catalytic.pirsr_rows([metal, dict(metal, start=100, end=190)], "6.0.3.0")  # two locations of one rule: one row
        assert made["feature_id"] == "PIRSR000000-1:competent" and made["qualifiers"]["site_labels"] == ["BINDING", "METAL"]

    def test_the_summary(self, annotated):
        _, report = annotated
        summary = _summary(report)
        assert summary["domains"]["by_status"] == {DEGRADED: 1, TRUNCATED_MODEL: 5, NOT_ASSESSED: 0, COMPETENT: 13}
        assert summary["domains"]["outside_the_rule"] == 0  # no domain of the fixture's proteins lacks a marker residue of its rule
        assert summary["genes"]["by_most_severe_label"] == {DEGRADED: 1, TRUNCATED_MODEL: 5, NOT_ASSESSED: 0, COMPETENT: 12}
        assert summary["genes"]["in_scope"] == 19 and summary["genes"]["without_a_rule_domain"] == 1
        assert summary["flagged"][DEGRADED] == [
            {
                "locus_tag": "AFUA_6G13970",
                "rule": "fad_class_a_monooxygenase",
                "model": "PF01494",
                "span": ["2", "342"] if isinstance(summary["flagged"][DEGRADED][0]["span"][0], str) else [2, 342],
                "reason": "essential residue(s) lost: gxgxxg_gly2 (G expected, S at 9)",
            }
        ]
        assert summary["rules"]["sha256"] == cr.rules_sha256() and len(summary["rules"]["active"]) == 32
        assert summary["min_model_coverage"] == 0.70 and summary["interproscan"]["pfam_releases"] == ["38.2"]
        (run,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run.status == "done" and run.tool == "funsuite"
        assert {db.name for db in run.databases} == {cr.DATABASE_NAME, "Pfam"}

    def test_the_alignments_are_kept(self, annotated):
        sample, _ = annotated
        (chunk,) = [p for p in (sample / step_reports.BGC_ANNOTATE_RAW_DIR / ANNOTATOR).iterdir() if p.is_dir()]
        text = (chunk / "alignments.sto").read_text(encoding="utf-8")
        assert 19 <= text.count("# STOCKHOLM 1.0") <= 3 * 19 and "#=GF ID PF01494.26" in text and "#=GF DE fad_class_a_monooxygenase" in text


class TestTheRun:
    def test_a_rerun_reads_the_cache_and_writes_the_same_bytes(self, tmp_path, installed):
        sample = _tree(tmp_path)
        first = _run(sample)
        table = (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()
        fake = _fake()
        second = _run(sample, fake=fake)
        assert fake.chunks == []  # no InterProScan task the second time
        assert second.metadata["cache"][ANNOTATOR]["proteins_from_cache"] == 19
        assert _summary(second)["domains"]["aligned_now"] == 0 and _summary(first)["domains"]["aligned_now"] == 19
        assert (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() == table

    def test_it_reads_the_run_interproscan_ingest_makes(self, tmp_path, installed):
        with pytest.raises(ValueError, match="reads the interproscan run that interproscan_ingest makes"):
            resolve_annotators(["catalytic_integrity"])
        sample = _tree(tmp_path)
        report = _run(sample, maker=False)
        (run,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run.status == "failed" and "interproscan_ingest makes earlier in the same BGC Annotate run" in run.reason

    def test_another_pfam_release_in_the_run_stops_it(self, tmp_path, installed):
        data = _json()
        for result in data["results"]:
            for match in result["matches"]:
                release = match["signature"]["signatureLibraryRelease"]
                if release["library"] == "Pfam":
                    release["version"] = "39.0"
        sample = _tree(tmp_path)
        report = _run(sample, fake=_fake(data=data))
        (run,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run.status == "failed" and "matched Pfam 39.0" in run.reason
        assert not (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).exists()

    def test_without_the_models_it_fails_naming_setup(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_CATALYTIC_INTEGRITY_DIR", str(tmp_path / "assets"))
        sample = _tree(tmp_path)
        report = _run(sample)
        (run,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run.status == "failed" and "funsuite setup --tools catalytic_integrity" in run.reason

    def test_a_rules_change_is_a_new_cache_key(self, tmp_path, installed, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        monkeypatch.setattr(catalytic, "CATALYTIC_VERSION", "test")
        again = _run(sample)
        assert _summary(again)["domains"]["aligned_now"] == 19


# --------------------------------------------------------------------------------------------------------------------
# Wiring


def test_the_annotator_is_built_default_and_reads_interproscan_ingests_run():
    assert ANNOTATORS[ANNOTATOR] is CatalyticIntegrity
    assert ANNOTATOR in default_annotator_names()
    assert CatalyticIntegrity.reads_bgc_mining_tools == () and CatalyticIntegrity.reads_runs == ("interproscan",)
    assert "catalytic_integrity" in annotator_tools(None)


def test_the_workflow_lists_the_annotator():
    common = (REPO_ROOT / "workflow" / "rules" / "common.smk").read_text(encoding="utf-8")
    assert '"catalytic_integrity": ("interproscan",),' in common
    for config in ("config/config.yaml", ".tests/integration/config/config.yaml"):
        assert '- "catalytic_integrity"' in (REPO_ROOT / config).read_text(encoding="utf-8"), config


@pytest.mark.integration
def test_the_installed_interproscan_holds_the_pinned_models(tmp_path, monkeypatch):
    """With InterProScan 6.0.3.0 installed (``funsuite setup --tools interproscan``), its Pfam release holds every model
    of the rules exactly as pinned, and setup installs them."""
    from funsuite_bgc_np.interproscan import find_interproscan, interproscan_dir

    if find_interproscan() is None or not cr.pfam_source_file(interproscan_dir(), "38.2").is_file():
        pytest.skip("InterProScan 6.0.3.0 with Pfam 38.2 is not installed (funsuite setup --tools interproscan)")
    monkeypatch.setenv("FUNSUITE_CATALYTIC_INTEGRITY_DIR", str(tmp_path / "assets"))
    cr.bootstrap_catalytic_integrity()
    assert cr.check_catalytic_integrity_health()["ready"]
    installed = dict(cr.split_models((tmp_path / "assets" / cr.MODELS_FILE).read_bytes().splitlines(keepends=True)))
    assert installed == _model_texts()  # the fixture is the release's own text
