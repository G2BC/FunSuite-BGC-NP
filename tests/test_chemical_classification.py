"""Unit and integration test suite for Chemical Classification.

Neither upstream NP-Classifier nor the ClassyFire REST service is run or contacted here.
NP-Classifier's driver class is ``ScriptedDriver``: the real ``NPClassifierDriver`` with only the
launch of its process (``_run``) replaced by scripted answers in the shape of upstream's own
(its four fields, or the text of the exception upstream raised), so the wildcard rule,
de-duplication and failure handling under test are the real ones (the driver itself and the
pre-flight are in ``tests/test_npclassifier.py``, the real models in
``tests/test_npclassifier_real.py``). The ClassyFire client is built on a scripted transport
(``FakeCfTransport``) or the module's ``urllib_transport`` is patched for the CLI paths. The
scripted NP-Classifier answers are what the local models returned for aspirin and a cyclic
dipeptide on 2026-10-06, identical to what the GNPS2 service answered; ClassyFire's are the
entity JSON, the mirror's ``200`` "Not Found" body, the origin's ``404``, and the ``500`` the
origin gave every query submission on 2026-09-23.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import re
from pathlib import Path
from unittest.mock import patch

import pytest
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.classyfire import (
    DEFAULT_ENDPOINT as CF_ORIGIN,
)
from funsuite_bgc_np.classyfire import (
    DEFAULT_MIRROR as CF_MIRROR,
)
from funsuite_bgc_np.classyfire import (
    QUERY_SUBMIT_SPACING_S,
    ClassyFireClient,
    ClassyFireConfig,
    ClassyFireError,
    ClassyFireResponseError,
    ClassyFireTransportError,
    parse_entity_response,
    parse_query_response,
    parse_query_submission,
    run_classyfire,
    validate_entity,
)
from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.consolidation import (
    AntiSMASHParser,
    ConsensusMerger,
    RawBGC,
    export_cluster_genbanks,
)
from funsuite_bgc_np.consolidation.models import (
    METHOD_NOT_COMPUTED,
    ChemicalClassification,
    ConsolidatedBGC,
    MobilomeContext,
    ChemicalClassificationReport,
    ToolEvidence,
)
from funsuite_bgc_np.consolidation.parsers.funbgcex import FUNBGCEX_MANIFEST_NAME, FunBGCeXParser
from funsuite_bgc_np.mibig_blast import (
    extract_bgc_cds_proteins,
    parse_blast_tabular,
    parse_mibig_clusters_txt,
    score_knownclusterblast_hits,
)
from funsuite_bgc_np.npclassifier import (
    NPCLASSIFIER_MODEL_RECORD,
    NPCLASSIFIER_PINNED_SHA,
    NPClassifierDriver,
    NPClassifierResult,
    smiles_from_input,
    unique_smiles,
)
from funsuite_bgc_np.bgc_mac_map import BGC_MAC_CORRECTNESS_NOTE
from funsuite_bgc_np.chemical_classification import (
    BGC_MAC_NOT_REQUESTED_ERROR,
    BGC_MAC_NOT_REQUESTED_REASON,
    BGC_MAC_SKIPPED_REASON,
    CLASS_RULE_METHOD,
    ChemicalClassifier,
    mibig_class_of_hit,
    rule_based_class,
)
from funsuite_bgc_np.step_reports import ReportInputError

CLASSYFIRE_FIELDS = (
    "classyfire_kingdom",
    "classyfire_superclass",
    "classyfire_class",
    "classyfire_subclass",
)
NPCLASSIFIER_FIELDS = (
    "npclassifier_pathway",
    "npclassifier_superclass",
    "npclassifier_class",
)
NP_METHOD_RE = re.compile(r"^upstream:npclassifier@[0-9a-f]{12}-zenodo-5068687$")

ASPIRIN = "CC(=O)Oc1ccccc1C(=O)O"
CYCLIC_DIPEPTIDE = "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C"
#: What upstream answers for aspirin (the local models, 2026-10-06; the GNPS2 service gave the same on 2026-09-23).
ASPIRIN_ANSWER = {
    "class_results": ["Simple phenolic acids"],
    "superclass_results": ["Phenolic acids (C6-C1)"],
    "pathway_results": ["Shikimates and Phenylpropanoids"],
    "isglycoside": False,
}
PEPTIDE_ANSWER = {
    "class_results": ["Cyclic peptides", "Dipeptides"],
    "superclass_results": ["Oligopeptides"],
    "pathway_results": ["Amino acids and Peptides"],
    "isglycoside": False,
}
HTML_500 = (
    b'<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 3.2 Final//EN">\n'
    b"<title>500 Internal Server Error</title>\n<h1>Internal Server Error</h1>\n"
    b"<p>The server encountered an internal error and was unable to complete your request. "
    b"Either the server is overloaded or there is an error in the application.</p>"
)
TEXT_HTML = "text/html; charset=utf-8"


#: The text of the exception upstream raises on an unparseable SMILES (RDKit's ``AddHs(None)``).
UPSTREAM_ERROR = (
    "ArgumentError: Python argument types in rdkit.Chem.rdmolops.AddHs(NoneType) did not match C++ signature"
)


class ScriptedDriver(NPClassifierDriver):
    """The real driver class with its process launch replaced by scripted answers per SMILES.

    An entry is upstream's answer (a dict of its four fields) or the text of the exception it raised;
    a SMILES with no entry is a ``KeyError`` (the test did not expect it to be asked).
    """

    def __init__(self, answers: dict[str, object], **kwargs) -> None:
        super().__init__(python="/not/used", **kwargs)
        self.answers = answers
        self.calls: list[list[str]] = []

    def _run(self, smiles_list: list[str]) -> list:
        self.calls.append(list(smiles_list))
        self.runs += 1
        self.tensorflow = "2.10.0"
        return [self.answers[smiles] for smiles in smiles_list]


def scripted_run(answers: dict[str, object]):
    """A replacement for ``NPClassifierDriver._run`` (patched by the CLI tests) that records its calls."""
    calls: list[list[str]] = []

    def _run(self, smiles_list: list[str]) -> list:
        calls.append(list(smiles_list))
        self.runs += 1
        self.tensorflow = "2.10.0"
        return [answers[smiles] for smiles in smiles_list]

    _run.calls = calls  # type: ignore[attr-defined]
    return _run


def _assert_no_classyfire(result: ChemicalClassification) -> None:
    """No ClassyFire answer: its fields, scaffold_family and confidence stay null."""
    for field in CLASSYFIRE_FIELDS:
        assert getattr(result, field) is None, field
    assert result.scaffold_family is None
    assert result.confidence is None
    provenance = result.metadata["provenance"]
    assert provenance["classyfire"] == METHOD_NOT_COMPUTED
    assert provenance["scaffold_family"] == METHOD_NOT_COMPUTED
    assert "classyfire" not in result.metadata


# ------------------------------------------------------------------- ClassyFire fixtures

ASPIRIN_INCHIKEY = "BSYNRYMUTXBXSQ-UHFFFAOYSA-N"
PEPTIDE_INCHIKEY = "AJJOFNHJMBZAKN-JSGCOSHPSA-N"
ETHANOL = "CCO"
ETHANOL_INCHIKEY = "LFQSCWFLJHTTHZ-UHFFFAOYSA-N"
ASPIRIN_ALT = "OC(=O)c1ccccc1OC(C)=O"  # same structure, another SMILES string
FAKE_INCHIKEYS = {
    ASPIRIN: ASPIRIN_INCHIKEY,
    ASPIRIN_ALT: ASPIRIN_INCHIKEY,
    CYCLIC_DIPEPTIDE: PEPTIDE_INCHIKEY,
    ETHANOL: ETHANOL_INCHIKEY,
}
CF_METHOD = "upstream:classyfire@2.1"
CF_JSON = "application/json"


def fake_inchikey(smiles: str) -> str:
    """Stand-in for ``inchikey_from_smiles`` (RDKit) with the keys RDKit 2026.03 computes."""
    try:
        return FAKE_INCHIKEYS[smiles]
    except KeyError:
        raise ClassyFireError(smiles, "RDKit could not parse the SMILES, no InChIKey; nothing was sent to ClassyFire") from None


def chemont(name: str, chemont_id: str) -> dict:
    return {
        "name": name,
        "description": f"{name}.",
        "chemont_id": chemont_id,
        "url": f"http://classyfire.wishartlab.com/tax_nodes/C{chemont_id.split(':')[1]}",
    }


#: Live answer of https://cfb.fiehnlab.ucdavis.edu/entities/<aspirin>.json on 2026-09-23
#: (node descriptions shortened; ancestors / ChEBI / LIPID MAPS lists dropped).
ASPIRIN_ENTITY = {
    "_id": ASPIRIN_INCHIKEY,
    "smiles": "CC(=O)OC1=CC=CC=C1C(O)=O",
    "inchikey": f"InChIKey={ASPIRIN_INCHIKEY}",
    "kingdom": chemont("Organic compounds", "CHEMONTID:0000000"),
    "superclass": chemont("Benzenoids", "CHEMONTID:0002448"),
    "class": chemont("Benzene and substituted derivatives", "CHEMONTID:0002279"),
    "subclass": chemont("Benzoic acids and derivatives", "CHEMONTID:0000176"),
    "intermediate_nodes": [
        chemont("Hydroxybenzoic acid derivatives", "CHEMONTID:0001248"),
        chemont("Salicylic acid and derivatives", "CHEMONTID:0000487"),
        chemont("Acylsalicylic acids and derivatives", "CHEMONTID:0004576"),
    ],
    "direct_parent": chemont("Acylsalicylic acids", "CHEMONTID:0004577"),
    "alternative_parents": [
        chemont("Phenol esters", "CHEMONTID:0002319"),
        chemont("Benzoic acids", "CHEMONTID:0002565"),
    ],
    "molecular_framework": "Aromatic homomonocyclic compounds",
    "substituents": ["Acylsalicylic acid", "Phenol ester", "Benzoic acid"],
    "description": "This compound belongs to the class of organic compounds known as acylsalicylic acids.",
    "external_descriptors": [],
    "ancestors": ["Acylsalicylic acids", "Benzenoids", "Organic compounds"],
    "predicted_chebi_terms": ["benzoate ester (CHEBI:36054)"],
    "predicted_lipidmaps_terms": [],
    "classification_version": "2.1",
}
#: Origin answer for ethanol (same shape; a compound classified down to the class level only).
ETHANOL_ENTITY = {
    "smiles": "CCO",
    "inchikey": f"InChIKey={ETHANOL_INCHIKEY}",
    "kingdom": chemont("Organic compounds", "CHEMONTID:0000000"),
    "superclass": chemont("Organic oxygen compounds", "CHEMONTID:0004603"),
    "class": chemont("Organooxygen compounds", "CHEMONTID:0000323"),
    "subclass": chemont("Alcohols and polyols", "CHEMONTID:0000129"),
    "intermediate_nodes": [],
    "direct_parent": chemont("Primary alcohols", "CHEMONTID:0001292"),
    "alternative_parents": [],
    "molecular_framework": "Aliphatic acyclic compounds",
    "substituents": ["Primary alcohol"],
    "description": "This compound belongs to the class of organic compounds known as primary alcohols.",
    "classification_version": "2.1",
}
ORIGIN_MISS = {"status": 404, "error": "Not Found"}


def mirror_miss(inchikey: str) -> dict:
    return {"_id": inchikey, "error": "Not Found", "status": 404}


def query_doc(query_id: int, state: str, entities: list | None = None, invalid: list | None = None) -> dict:
    return {
        "id": query_id,
        "label": "funsuite-bgc-np",
        "classification_status": state,
        "number_of_elements": len(entities or []),
        "number_of_pages": 1,
        "invalid_entities": invalid or [],
        "entities": entities or [],
    }


class FakeCfTransport:
    """Scripted answers per ``(method, url)``: a list consumed in order (the last entry repeats)."""

    def __init__(self, answers: dict[tuple[str, str], list]) -> None:
        self.answers = {k: list(v) for k, v in answers.items()}
        self.calls: list[tuple[str, str, bytes | None]] = []

    def __call__(self, method: str, url: str, timeout_s: float, body: bytes | None = None):
        self.calls.append((method, url, body))
        key = (method, url)
        if key not in self.answers:
            raise AssertionError(f"unscripted request {method} {url}")
        script = self.answers[key]
        step = script.pop(0) if len(script) > 1 else script[0]
        if isinstance(step, Exception):
            raise step
        status, payload = step
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        return status, {"content-type": CF_JSON}, raw

    def urls(self) -> list[str]:
        return [url for _m, url, _b in self.calls]

    def posts(self) -> list[bytes | None]:
        return [body for m, _u, body in self.calls if m == "POST"]


def cf_url(host: str, inchikey: str) -> str:
    return ClassyFireConfig.entity_url(host, inchikey)


MIRROR_ASPIRIN = cf_url(CF_MIRROR, ASPIRIN_INCHIKEY)
ORIGIN_ASPIRIN = cf_url(CF_ORIGIN, ASPIRIN_INCHIKEY)
MIRROR_PEPTIDE = cf_url(CF_MIRROR, PEPTIDE_INCHIKEY)
ORIGIN_PEPTIDE = cf_url(CF_ORIGIN, PEPTIDE_INCHIKEY)
MIRROR_ETHANOL = cf_url(CF_MIRROR, ETHANOL_INCHIKEY)
ORIGIN_ETHANOL = cf_url(CF_ORIGIN, ETHANOL_INCHIKEY)
QUERIES_URL = ClassyFireConfig().queries_url()


def query_url(query_id: int) -> str:
    return ClassyFireConfig().query_url(query_id)


def make_cf_client(tmp_path: Path, transport: FakeCfTransport, *, sleep=None, clock=None, **overrides) -> ClassyFireClient:
    cfg = {"cache_dir": tmp_path / "cfcache", "requests_per_second": 0.0}
    cfg.update(overrides)
    kwargs: dict = {"transport": transport, "sleep": sleep or (lambda _s: None), "inchikey_fn": fake_inchikey}
    if clock is not None:
        kwargs["clock"] = clock
    return ClassyFireClient(ClassyFireConfig(**cfg), **kwargs)


def _aspirin_cf_result(smiles: str = ASPIRIN, **overrides):
    fields = {"source": CF_MIRROR, "via": "entity", "retrieved_at": "2026-09-23T06:16:20+00:00", "from_cache": False}
    fields.update(overrides)
    return ClassyFireClient._result(smiles, validate_entity(ASPIRIN_ENTITY), **fields)


def _assert_aspirin_chemont(result: ChemicalClassification) -> None:
    assert result.classyfire_kingdom == "Organic compounds"
    assert result.classyfire_superclass == "Benzenoids"
    assert result.classyfire_class == "Benzene and substituted derivatives"
    assert result.classyfire_subclass == "Benzoic acids and derivatives"
    assert result.metadata["provenance"]["classyfire"] == CF_METHOD
    verbatim = result.metadata["classyfire"]
    assert verbatim["inchikey"] == ASPIRIN_INCHIKEY
    assert verbatim["classification_version"] == "2.1"
    assert verbatim["kingdom"] == {"name": "Organic compounds", "chemont_id": "CHEMONTID:0000000"}
    assert verbatim["class"]["chemont_id"] == "CHEMONTID:0002279"
    assert verbatim["subclass"]["chemont_id"] == "CHEMONTID:0000176"
    assert verbatim["direct_parent"] == {"name": "Acylsalicylic acids", "chemont_id": "CHEMONTID:0004577"}
    assert verbatim["method"] == CF_METHOD


def _assert_no_npclassifier(result: ChemicalClassification) -> None:
    for field in NPCLASSIFIER_FIELDS:
        assert getattr(result, field) is None, field
    assert result.metadata["provenance"]["npclassifier"] == METHOD_NOT_COMPUTED
    assert "npclassifier" not in result.metadata


def _assert_aspirin_taxonomy(result: ChemicalClassification) -> None:
    assert result.npclassifier_pathway == "Shikimates and Phenylpropanoids"
    assert result.npclassifier_superclass == "Phenolic acids (C6-C1)"
    assert result.npclassifier_class == "Simple phenolic acids"
    assert NP_METHOD_RE.match(result.metadata["provenance"]["npclassifier"])
    verbatim = result.metadata["npclassifier"]
    assert verbatim["pathway_results"] == ["Shikimates and Phenylpropanoids"]
    assert verbatim["isglycoside"] is False
    assert verbatim["smiles"] == ASPIRIN


class TestSmilesInputs:
    def test_unique_smiles_keeps_first_seen_order(self) -> None:
        assert unique_smiles([" C ", None, "CC", "C", "", 3, "CC"]) == ["C", "CC"]

    def test_smiles_from_chemical_structure_json_and_text(self, tmp_path: Path) -> None:
        chemical_structure = tmp_path / "chemical_structure.json"
        chemical_structure.write_text(
            json.dumps({"predictions": [{"predicted_structure_smiles": ASPIRIN}, {}, {"predicted_structure_smiles": ASPIRIN}]})
        )
        assert smiles_from_input(chemical_structure) == [ASPIRIN]
        cons = tmp_path / "fungi_bgc_consolidated.json"
        cons.write_text(json.dumps({"bgcs": [{"structure_prediction": {"predicted_structure_smiles": CYCLIC_DIPEPTIDE}}, {}]}))
        assert smiles_from_input(cons) == [CYCLIC_DIPEPTIDE]
        txt = tmp_path / "list.smi"
        txt.write_text(f"# header\n{ASPIRIN} aspirin\n\n{CYCLIC_DIPEPTIDE}\n")
        assert smiles_from_input(txt) == [ASPIRIN, CYCLIC_DIPEPTIDE]
        bad = tmp_path / "other.json"
        bad.write_text(json.dumps({"foo": []}))
        with pytest.raises(ValueError):
            smiles_from_input(bad)


# ---------------------------------------------------------------------- Chemical Classification records


class TestRuleBasedClass:
    """The only class label FunSuite derives itself is a string rule over the consensus class."""

    @pytest.mark.parametrize(
        ("consensus_class", "expected"),
        [
            ("NRPS", "NRP"),
            ("nrps-like", "NRP"),
            ("Hybrid PKS-NRPS", "Polyketide+NRP"),
            ("T1PKS-NRPS", "Polyketide+NRP"),
            ("T1PKS", "Polyketide"),
            ("HR-PKS", "Polyketide"),
            ("NR-PKS", "Polyketide"),
            ("Terpene", "Terpene"),
            ("Indole", "Alkaloid"),
            ("Alkaloid", "Alkaloid"),
        ],
    )
    def test_known_classes(self, consensus_class: str, expected: str) -> None:
        assert rule_based_class(consensus_class) == expected

    @pytest.mark.parametrize("consensus_class", ["", "Unknown", "RiPP", "Saccharide", "Other", None])
    def test_unmapped_classes_are_none_not_echoed(self, consensus_class: str | None) -> None:
        assert rule_based_class(consensus_class) is None

    def test_method_label_vocabulary(self) -> None:
        assert CLASS_RULE_METHOD == "funsuite-heuristic:class-rule"


def _aspirin_result(**overrides) -> NPClassifierResult:
    fields = {
        "smiles": ASPIRIN,
        "pathway_results": ("Shikimates and Phenylpropanoids",),
        "superclass_results": ("Phenolic acids (C6-C1)",),
        "class_results": ("Simple phenolic acids",),
        "isglycoside": False,
        "tensorflow": "2.10.0",
    }
    fields.update(overrides)
    return NPClassifierResult(**fields)


class TestChemicalClassifier:
    """Test suite for the Chemical Classification record builder."""

    def test_nrps_record_has_rule_class_and_no_taxonomy(self) -> None:
        classifier = ChemicalClassifier()
        result = classifier.classify_bgc(
            bgc_id="BGC_001",
            consensus_class="NRPS",
            monomers=["D-Phe", "Pro", "Val"],
        )
        assert isinstance(result, ChemicalClassification)
        assert result.bgc_id == "BGC_001"
        assert result.funsuite_rule_based_class == "NRP"
        assert result.method == CLASS_RULE_METHOD
        assert result.metadata["provenance"]["funsuite_rule_based_class"] == CLASS_RULE_METHOD
        assert result.metadata["monomer_count"] == 3
        _assert_no_classyfire(result)
        _assert_no_npclassifier(result)

    def test_hybrid_terpene_indole_rule_classes(self) -> None:
        classifier = ChemicalClassifier()
        cases = {
            "Hybrid PKS-NRPS": "Polyketide+NRP",
            "HR-PKS": "Polyketide",
            "Terpene": "Terpene",
            "Indole": "Alkaloid",
        }
        for consensus_class, expected in cases.items():
            result = classifier.classify_bgc(bgc_id="BGC_X", consensus_class=consensus_class)
            assert result.funsuite_rule_based_class == expected, consensus_class
            assert result.method == CLASS_RULE_METHOD
            _assert_no_classyfire(result)
            _assert_no_npclassifier(result)

    def test_unknown_class_is_not_computed(self) -> None:
        classifier = ChemicalClassifier()
        result = classifier.classify_bgc(bgc_id="BGC_U", consensus_class="Unknown")
        assert result.funsuite_rule_based_class is None
        assert result.method == METHOD_NOT_COMPUTED
        assert result.metadata["provenance"]["funsuite_rule_based_class"] == METHOD_NOT_COMPUTED
        _assert_no_classyfire(result)
        _assert_no_npclassifier(result)

    def test_mibig_class_only_from_hit_never_from_rule(self) -> None:
        classifier = ChemicalClassifier()
        without_hit = classifier.classify_bgc(bgc_id="BGC_A", consensus_class="NRPS")
        assert without_hit.mibig_chemical_class is None
        assert without_hit.metadata["mibig_chemical_class_reason"] == "no MIBiG hit"
        # ``cluster_type`` is what both KnownClusterBlast producers write (T106).
        with_hit = classifier.classify_bgc(
            bgc_id="BGC_B",
            consensus_class="NRPS",
            mibig_hit={"accession": "BGC0000001.5", "cluster_type": "PKS"},
        )
        assert with_hit.mibig_chemical_class == "PKS"
        assert "mibig_chemical_class_reason" not in with_hit.metadata
        # The rule is a separate field: the NRPS consensus still gives NRP beside the hit's PKS.
        assert with_hit.funsuite_rule_based_class == "NRP"

    def test_smiles_without_service_answer_yields_no_taxonomy(self) -> None:
        classifier = ChemicalClassifier()
        result = classifier.classify_bgc(
            bgc_id="BGC_C",
            consensus_class="NRPS",
            monomers=["Val", "Phe"],
            smiles=CYCLIC_DIPEPTIDE,
            cyclic_smiles=[CYCLIC_DIPEPTIDE],
            raichu_details={"source_mode": "synthetic", "cyclic_products_count": 1},
        )
        assert result.predicted_structure_smiles == CYCLIC_DIPEPTIDE
        assert result.metadata["is_cyclic"] is True
        assert result.metadata["cyclic_smiles_count"] == 1
        _assert_no_classyfire(result)
        _assert_no_npclassifier(result)

    def test_npclassifier_answer_fills_fields_and_provenance(self) -> None:
        classifier = ChemicalClassifier()
        result = classifier.classify_bgc(
            bgc_id="BGC_N", consensus_class="Other", smiles=ASPIRIN, npclassifier=_aspirin_result()
        )
        _assert_aspirin_taxonomy(result)
        assert result.metadata["provenance"]["npclassifier"] == f"upstream:npclassifier@{NPCLASSIFIER_PINNED_SHA[:12]}-zenodo-5068687"
        verbatim = result.metadata["npclassifier"]
        assert (verbatim["upstream_commit"], verbatim["model_record"]) == (NPCLASSIFIER_PINNED_SHA, NPCLASSIFIER_MODEL_RECORD)
        assert verbatim["models"] == [
            "NP_classifier_class_V1.hdf5", "NP_classifier_pathway_V1.hdf5", "NP_classifier_superclass_V1.hdf5"
        ]
        assert verbatim["tensorflow"] == "2.10.0"
        assert not {"endpoint", "retrieved_at", "from_cache"} & set(verbatim)  # no service, no date, no cache
        # The record-level method still describes the rule label; per-source provenance is in metadata.
        assert result.method == METHOD_NOT_COMPUTED
        _assert_no_classyfire(result)

    def test_multi_valued_answers_are_joined_and_kept_verbatim(self) -> None:
        answer = _aspirin_result(
            smiles=CYCLIC_DIPEPTIDE,
            pathway_results=("Amino acids and Peptides",),
            superclass_results=("Oligopeptides",),
            class_results=("Cyclic peptides", "Dipeptides"),
        )
        result = ChemicalClassifier().classify_bgc(
            bgc_id="BGC_P", consensus_class="NRPS", smiles=CYCLIC_DIPEPTIDE, npclassifier=answer
        )
        assert result.npclassifier_class == "Cyclic peptides; Dipeptides"
        assert result.metadata["npclassifier"]["class_results"] == ["Cyclic peptides", "Dipeptides"]

    def test_empty_answer_lists_are_null_not_empty_strings(self) -> None:
        answer = _aspirin_result(pathway_results=(), superclass_results=(), class_results=())
        result = ChemicalClassifier().classify_bgc(
            bgc_id="BGC_E", consensus_class="Other", smiles=ASPIRIN, npclassifier=answer
        )
        for field in NPCLASSIFIER_FIELDS:
            assert getattr(result, field) is None, field
        assert NP_METHOD_RE.match(result.metadata["provenance"]["npclassifier"])

    def test_answer_for_another_smiles_is_refused(self) -> None:
        with pytest.raises(ValueError, match="NPClassifier answer is for"):
            ChemicalClassifier().classify_bgc(
                bgc_id="BGC_M", consensus_class="Other", smiles=CYCLIC_DIPEPTIDE, npclassifier=_aspirin_result()
            )

    def test_bgc_mac_prediction_is_passed_through(self) -> None:
        classifier = ChemicalClassifier()
        result = classifier.classify_bgc(
            bgc_id="BGC_M",
            consensus_class="Terpene",
            bgc_mac_prediction="Terpene",
            bgc_mac_probabilities={"Terpene": 0.9, "NRP": 0.1},
        )
        assert result.bgc_mac_prediction == "Terpene"
        assert result.bgc_mac_probabilities == {"Terpene": 0.9, "NRP": 0.1}

    def test_process_sample_end_to_end_without_service(self, tmp_path: Path) -> None:
        classifier = ChemicalClassifier()
        sample_dir = tmp_path / "sample_01"
        structures_dir = sample_dir / "chemical_structure"
        structures_dir.mkdir(parents=True)

        chemical_structure_payload = {
            "sample_id": "sample_01",
            "predictions": [
                {
                    "bgc_id": "BGC_001",
                    "consensus_class": "NRPS",
                    "predicted_monomer_sequence": ["Phe", "Leu"],
                },
                {
                    "bgc_id": "BGC_002",
                    "consensus_class": "Terpene",
                    "predicted_monomer_sequence": [],
                },
            ],
        }
        with open(structures_dir / "chemical_structure.json", "w") as f:
            json.dump(chemical_structure_payload, f)

        driver = ScriptedDriver({})
        cf_transport = FakeCfTransport({})
        report = classifier.process_sample(
            sample_dir,
            npclassifier_driver=driver,
            classyfire_client=make_cf_client(tmp_path, cf_transport),
        )
        assert isinstance(report, ChemicalClassificationReport)
        assert report.total_classified_bgcs == 2
        assert (sample_dir / "chemical_classification" / "chemical_classification.json").is_file()
        assert (sample_dir / "chemical_classification" / "chemical_classification.tsv").is_file()
        for record in report.classifications:
            _assert_no_classyfire(record)
            _assert_no_npclassifier(record)
        assert [c.funsuite_rule_based_class for c in report.classifications] == ["NRP", "Terpene"]
        # No SMILES at all: NP-Classifier is never run and the service never contacted.
        assert driver.calls == []
        assert report.metadata["npclassifier_upstream_commit"] is None
        assert report.metadata["npclassifier_driver_runs"] == 0
        assert report.metadata["npclassifier_unique_smiles"] == 0
        assert report.metadata["npclassifier_classified"] == 0
        assert report.metadata["npclassifier_warnings"] == []
        assert report.metadata["npclassifier_skipped"] is False
        assert cf_transport.calls == []
        assert report.metadata["classyfire_unique_smiles"] == 0
        assert report.metadata["classyfire_classified"] == 0
        assert report.metadata["classyfire_warnings"] == []
        assert report.metadata["classyfire_skipped"] is False

    def test_process_sample_classifies_each_unique_smiles_once_in_one_run(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_np"
        structures_dir = sample_dir / "chemical_structure"
        structures_dir.mkdir(parents=True)
        chemical_structure_payload = {
            "sample_id": "sample_np",
            "predictions": [
                {"bgc_id": "BGC_A", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN},
                {"bgc_id": "BGC_B", "consensus_class": "T1PKS", "predicted_structure_smiles": ASPIRIN},
                {"bgc_id": "BGC_C", "consensus_class": "NRPS", "predicted_structure_smiles": "not-a-smiles"},
                {"bgc_id": "BGC_D", "consensus_class": "Terpene"},
            ],
        }
        (structures_dir / "chemical_structure.json").write_text(json.dumps(chemical_structure_payload))
        driver = ScriptedDriver({ASPIRIN: ASPIRIN_ANSWER, "not-a-smiles": UPSTREAM_ERROR})

        report = ChemicalClassifier().process_sample(
            sample_dir, npclassifier_driver=driver, skip_classyfire=True
        )

        by_id = {c.bgc_id: c for c in report.classifications}
        _assert_aspirin_taxonomy(by_id["BGC_A"])
        _assert_aspirin_taxonomy(by_id["BGC_B"])
        _assert_no_npclassifier(by_id["BGC_C"])
        _assert_no_npclassifier(by_id["BGC_D"])
        assert by_id["BGC_C"].predicted_structure_smiles == "not-a-smiles"
        # One driver process for the whole sample: ASPIRIN once (shared by two BGCs), the bad SMILES
        # once, nothing for BGC_D.
        assert driver.calls == [[ASPIRIN, "not-a-smiles"]]
        meta = report.metadata
        assert (meta["npclassifier_upstream_commit"], meta["npclassifier_model_record"]) == (
            NPCLASSIFIER_PINNED_SHA, NPCLASSIFIER_MODEL_RECORD
        )
        assert meta["npclassifier_unique_smiles"] == 2
        assert meta["npclassifier_classified"] == 2
        assert meta["npclassifier_driver_runs"] == 1
        assert not {"npclassifier_endpoint", "npclassifier_requests_sent", "npclassifier_cache_hits"} & set(meta)
        assert len(meta["npclassifier_warnings"]) == 1
        assert meta["npclassifier_warnings"][0]["smiles"] == "not-a-smiles"
        assert UPSTREAM_ERROR in meta["npclassifier_warnings"][0]["message"]
        assert "http_status" not in meta["npclassifier_warnings"][0]

        # The written JSON and TSV carry the same values.
        written = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text())
        rec_a = next(c for c in written["classifications"] if c["bgc_id"] == "BGC_A")
        assert rec_a["npclassifier_pathway"] == "Shikimates and Phenylpropanoids"
        assert NP_METHOD_RE.match(rec_a["metadata"]["provenance"]["npclassifier"])
        with open(sample_dir / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            rows = {r["bgc_id"]: r for r in csv.DictReader(f, delimiter="\t")}
        assert rows["BGC_A"]["npclassifier_class"] == "Simple phenolic acids"
        assert rows["BGC_C"]["npclassifier_class"] == "N/A"
        assert rows["BGC_D"]["npclassifier_pathway"] == "N/A"

    def test_process_sample_skip_npclassifier_runs_no_driver(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_skip"
        structures_dir = sample_dir / "chemical_structure"
        structures_dir.mkdir(parents=True)
        (structures_dir / "chemical_structure.json").write_text(
            json.dumps({"predictions": [{"bgc_id": "BGC_A", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN}]})
        )
        driver = ScriptedDriver({ASPIRIN: ASPIRIN_ANSWER})
        report = ChemicalClassifier().process_sample(
            sample_dir, skip_npclassifier=True, npclassifier_driver=driver,
            skip_classyfire=True,
        )
        assert driver.calls == []
        _assert_no_npclassifier(report.classifications[0])
        assert report.metadata["npclassifier_skipped"] is True
        assert report.metadata["npclassifier_upstream_commit"] is None
        assert report.metadata["npclassifier_unique_smiles"] == 1

    def test_process_consolidated_report_copies_mibig_hit_class(self, tmp_path: Path) -> None:
        classifier = ChemicalClassifier()
        sample_dir = tmp_path / "sample_02"
        cons_dir = sample_dir / "consolidated"
        cons_dir.mkdir(parents=True)
        payload = {
            "sample_id": "sample_02",
            "bgcs": [
                {
                    "consolidated_id": "BGC_001_scaffold_1",
                    "consensus_class": "T1PKS",
                    "mibig_top_hit": {"accession": "BGC0000002.5", "cluster_type": "PKS"},
                    "structure_prediction": {"predicted_structure_smiles": ASPIRIN},
                },
                {
                    "consolidated_id": "BGC_002_scaffold_1",
                    "consensus_class": "Other",
                },
            ],
        }
        with open(cons_dir / "fungi_bgc_consolidated.json", "w") as f:
            json.dump(payload, f)

        driver = ScriptedDriver({ASPIRIN: ASPIRIN_ANSWER})
        report = classifier.process_sample(
            sample_dir, npclassifier_driver=driver, skip_classyfire=True
        )
        by_id = {c.bgc_id: c for c in report.classifications}
        assert by_id["BGC_001_scaffold_1"].mibig_chemical_class == "PKS"
        assert by_id["BGC_001_scaffold_1"].funsuite_rule_based_class == "Polyketide"
        _assert_aspirin_taxonomy(by_id["BGC_001_scaffold_1"])
        assert by_id["BGC_002_scaffold_1"].mibig_chemical_class is None
        assert by_id["BGC_002_scaffold_1"].metadata["mibig_chemical_class_reason"] == "no MIBiG hit"
        assert by_id["BGC_002_scaffold_1"].funsuite_rule_based_class is None
        assert by_id["BGC_002_scaffold_1"].method == METHOD_NOT_COMPUTED
        _assert_no_npclassifier(by_id["BGC_002_scaffold_1"])
        assert driver.calls == [[ASPIRIN]]


# ------------------------------------------------------------------------------- region lookup

#: A real antiSMASH 8 region GenBank: ``Orig. start :: 9537`` / ``Orig. end :: 110042``, i.e.
#: bases 9538..110042 of NC_007199.1 (antiSMASH writes the Biopython start, 0-based).
REGION_FIXTURE = Path(__file__).parent / "fixtures" / "antismash" / "NC_007199.1.region001.gbk"


def _bgc_record(bgc_id: str, scaffold: str, start: int, end: int, region_id: str | None = None) -> dict:
    evidence = (
        [ToolEvidence(tool_name="antiSMASH_8", original_id=region_id, raw_class="NRPS", start=start, end=end)]
        if region_id
        else []
    )
    return ConsolidatedBGC(
        consolidated_id=bgc_id,
        scaffold=scaffold,
        consensus_class="NRPS",
        consensus_tier="High",
        max_start=start,
        max_end=end,
        tool_predictions=evidence,
        mobilome=MobilomeContext(),
    ).model_dump(mode="json")


def _region_sample(tmp_path: Path, bgcs: list[dict], extra_predictions: tuple[str, ...] = ()) -> Path:
    """A sample whose scaffold NC_007199.1 holds two antiSMASH regions (9538-110042 and
    500001-600000), a Chemical Structure report naming ``bgcs`` (plus ``extra_predictions``) and the BGC Mining
    report holding ``bgcs``."""
    sample_dir = tmp_path / "sample"
    for sub in ("chemical_structure", "consolidated", "antismash"):
        (sample_dir / sub).mkdir(parents=True)
    text = REGION_FIXTURE.read_text(encoding="utf-8")
    (sample_dir / "antismash" / "NC_007199.1.region001.gbk").write_text(text, encoding="utf-8")
    moved = text.replace("Orig. start :: 9537", "Orig. start :: 500000").replace(
        "Orig. end   :: 110042", "Orig. end   :: 600000"
    )
    assert moved != text
    (sample_dir / "antismash" / "NC_007199.1.region002.gbk").write_text(moved, encoding="utf-8")
    ids = [b["consolidated_id"] for b in bgcs] + list(extra_predictions)
    (sample_dir / "chemical_structure" / "chemical_structure.json").write_text(
        json.dumps({"predictions": [{"bgc_id": i, "consensus_class": "NRPS"} for i in ids]}), encoding="utf-8"
    )
    (sample_dir / "consolidated" / "fungi_bgc_consolidated.json").write_text(
        json.dumps({"sample_id": "sample", "created_at": "2026-09-29T00:00:00+00:00", "bgcs": bgcs}),
        encoding="utf-8",
    )
    return sample_dir


def _write_slice(sample_dir: Path, bgc: dict) -> Path:
    """The file consolidation writes for ``bgc`` (a record of ``_bgc_record``): the real writer."""
    scaffold = SeqRecord(Seq("a" * (bgc["max_end"] + 1000)), id=bgc["scaffold"], name=bgc["scaffold"])
    scaffold.annotations["molecule_type"] = "DNA"
    start = bgc["max_start"]
    scaffold.features = [
        SeqFeature(FeatureLocation(start + 9, start + 309, strand=1), type="CDS", qualifiers={"locus_tag": ["g1"], "translation": ["M" * 99]})
    ]
    export = export_cluster_genbanks(
        {bgc["scaffold"]: scaffold}, [ConsolidatedBGC.model_validate(bgc)], sample_dir / "consolidated"
    )
    (written,) = export.usable
    return written


def _lookup(sample_dir: Path, source: str = "chemical_structure/chemical_structure.json") -> dict[str, tuple]:
    source_json = sample_dir / source
    records = ChemicalClassifier._record_inputs(json.loads(source_json.read_text(encoding="utf-8")), source_json)
    regions = ChemicalClassifier()._locate_regions(records, sample_dir)
    return {
        rec["bgc_id"]: (path.name if path else None, reason)
        for rec, (path, reason) in zip(records, regions, strict=True)
    }


class TestRegionLookup:
    """BGC-MAC and CHAMOIS read the region GenBank each BGC's coordinates fall in (T102)."""

    def test_each_bgc_of_a_multi_region_scaffold_gets_its_own_region(self, tmp_path: Path) -> None:
        sample_dir = _region_sample(
            tmp_path,
            [
                _bgc_record("BGC_015_NC_007199.1", "NC_007199.1", 12000, 80000, "region001"),
                _bgc_record("BGC_016_NC_007199.1", "NC_007199.1", 500001, 600000, "region002"),
                # No antiSMASH evidence (e.g. FunBGCeX only): the region it overlaps.
                _bgc_record("BGC_017_NC_007199.1", "NC_007199.1", 550000, 560000),
                # Evidence that contradicts the coordinates is not trusted.
                _bgc_record("BGC_018_NC_007199.1", "NC_007199.1", 520000, 530000, "region001"),
            ],
        )
        found = _lookup(sample_dir)
        assert found == {
            "BGC_015_NC_007199.1": ("NC_007199.1.region001.gbk", None),
            "BGC_016_NC_007199.1": ("NC_007199.1.region002.gbk", None),
            "BGC_017_NC_007199.1": ("NC_007199.1.region002.gbk", None),
            "BGC_018_NC_007199.1": ("NC_007199.1.region002.gbk", None),
        }

    def test_region_spans_are_1_based_from_antismash_orig_start(self, tmp_path: Path) -> None:
        # Region001 is bases 9538..110042: a BGC ending at base 9537 (= Orig. start) does not
        # overlap it, one ending at base 9538 does.
        sample_dir = _region_sample(
            tmp_path,
            [
                _bgc_record("BGC_A_NC_007199.1", "NC_007199.1", 5000, 9537),
                _bgc_record("BGC_B_NC_007199.1", "NC_007199.1", 5000, 9538),
            ],
        )
        found = _lookup(sample_dir)
        assert found["BGC_B_NC_007199.1"] == ("NC_007199.1.region001.gbk", None)
        path, reason = found["BGC_A_NC_007199.1"]
        assert path is None
        assert reason == (
            "no region GenBank file located by its coordinates: no antiSMASH region of scaffold "
            "NC_007199.1 overlaps the BGC's span 5000-9537 (NC_007199.1.region001.gbk 9538-110042; "
            "NC_007199.1.region002.gbk 500001-600000; it has no antiSMASH evidence)"
        )

    def test_every_miss_names_its_reason_and_nothing_falls_back_to_a_first_region(self, tmp_path: Path) -> None:
        sample_dir = _region_sample(
            tmp_path,
            [
                _bgc_record("BGC_020_NC_007199.1", "NC_007199.1", 200000, 300000, "region003"),
                _bgc_record("BGC_021_NC_000001.1", "NC_000001.1", 1, 1000),
                {"consolidated_id": "BGC_022_NC_007199.1", "scaffold": "NC_007199.1"},
            ],
            # A Chemical Structure BGC the BGC Mining report does not hold: its id names no file, so no region,
            # although its scaffold has region files (the old glob took one of them).
            extra_predictions=("BGC_023_NC_007199.1",),
        )
        found = _lookup(sample_dir)
        assert all(path is None for path, _ in found.values())
        assert "overlaps the BGC's span 200000-300000" in found["BGC_020_NC_007199.1"][1]
        assert "its antiSMASH evidence names region003" in found["BGC_020_NC_007199.1"][1]
        assert found["BGC_021_NC_000001.1"][1].startswith(
            "no region GenBank file located by its coordinates: no antiSMASH region file of scaffold NC_000001.1 in "
        )
        assert "it has no antiSMASH evidence" in found["BGC_021_NC_000001.1"][1]
        assert found["BGC_022_NC_007199.1"][1].startswith(
            "no region GenBank file: its record in consolidated/fungi_bgc_consolidated.json is not a valid "
            "ConsolidatedBGC ("
        )
        assert found["BGC_023_NC_007199.1"][1] == (
            "no region GenBank file: no consolidated record for it in consolidated/fungi_bgc_consolidated.json, "
            "so its region cannot be located by its coordinates, and no single file of antismash/ "
            "is named after it"
        )

    def test_without_the_bgc_mining_report_only_a_region_file_named_after_the_bgc_is_used(self, tmp_path: Path) -> None:
        sample_dir = _region_sample(tmp_path, [_bgc_record("BGC_001_NC_007199.1", "NC_007199.1", 12000, 80000)])
        (sample_dir / "consolidated" / "fungi_bgc_consolidated.json").unlink()
        # A slice of consolidated/clusters/ cannot be checked without the BGC's record: not used
        _write_slice(sample_dir, _bgc_record("BGC_001_NC_007199.1", "NC_007199.1", 12000, 80000))
        path, reason = _lookup(sample_dir)["BGC_001_NC_007199.1"]
        assert path is None
        assert "no consolidated record (consolidated/fungi_bgc_consolidated.json not found)" in reason
        assert reason.endswith("; consolidated/clusters/BGC_001_NC_007199.1.gbk cannot be checked without the BGC's consolidated record")
        (sample_dir / "antismash" / "BGC_001_NC_007199.1.gbk").write_text("LOCUS x\n", encoding="utf-8")
        assert _lookup(sample_dir)["BGC_001_NC_007199.1"] == ("BGC_001_NC_007199.1.gbk", None)

    def test_the_slice_consolidation_cut_for_the_bgc_comes_first(self, tmp_path: Path) -> None:
        bgc = _bgc_record("BGC_001_NC_007199.1", "NC_007199.1", 12000, 80000, "region001")
        sample_dir = _region_sample(tmp_path, [bgc])
        slice_file = _write_slice(sample_dir, bgc)
        assert slice_file.parent == sample_dir / "consolidated" / "clusters"
        # not the antiSMASH region the coordinates would give: the BGC's own slice
        assert _lookup(sample_dir)["BGC_001_NC_007199.1"] == ("BGC_001_NC_007199.1.gbk", None)

    def test_a_stale_slice_of_the_same_name_is_refused_and_the_region_is_found_by_coordinates(
        self, tmp_path: Path
    ) -> None:
        """Ids are renumbered on every consolidation: last run's BGC_016 was another locus."""
        older = _bgc_record("BGC_016_NC_007199.1", "NC_007199.1", 12000, 80000, "region001")
        newer = _bgc_record("BGC_016_NC_007199.1", "NC_007199.1", 500001, 600000, "region002")
        sample_dir = _region_sample(tmp_path, [newer])
        _write_slice(sample_dir, older)
        assert _lookup(sample_dir)["BGC_016_NC_007199.1"] == ("NC_007199.1.region002.gbk", None)

        # and when no region overlaps either, the refusal is part of the reason
        elsewhere = _bgc_record("BGC_016_NC_007199.1", "NC_007199.1", 200000, 300000, "region003")
        sample_dir = _region_sample(tmp_path / "other", [elsewhere])
        _write_slice(sample_dir, older)
        path, reason = _lookup(sample_dir)["BGC_016_NC_007199.1"]
        assert path is None
        assert reason.startswith("no region GenBank file located by its coordinates: ")
        assert reason.endswith(
            "; consolidated/clusters/BGC_016_NC_007199.1.gbk is not this BGC's region: its DEFINITION says "
            "BGC_016_NC_007199.1 on NC_007199.1:12000-80000, this BGC is BGC_016_NC_007199.1 on NC_007199.1:200000-300000"
        )

    def test_a_slice_is_never_matched_by_a_file_name_or_taken_from_the_old_sample_clusters_path(
        self, tmp_path: Path
    ) -> None:
        bgc = _bgc_record("BGC_001_NC_007199.1", "NC_007199.1", 12000, 80000, "region001")
        sample_dir = _region_sample(tmp_path, [bgc])
        slice_file = _write_slice(sample_dir, bgc)
        # the file's name holds the id, but it is not <id>.gbk: the old `*<id>*` glob took it
        slice_file.rename(slice_file.with_name("copy_of_BGC_001_NC_007199.1.gbk"))
        # nothing writes <sample>/clusters/ any more: a file there is never read
        (sample_dir / "clusters").mkdir()
        (sample_dir / "clusters" / "BGC_001_NC_007199.1.gbk").write_text("LOCUS x\n", encoding="utf-8")
        assert _lookup(sample_dir)["BGC_001_NC_007199.1"] == ("NC_007199.1.region001.gbk", None)

    def test_a_file_written_by_something_else_is_refused_with_its_reason(self, tmp_path: Path) -> None:
        bgc = _bgc_record("BGC_020_NC_007199.1", "NC_007199.1", 200000, 300000, "region003")
        sample_dir = _region_sample(tmp_path, [bgc])
        stale = sample_dir / "consolidated" / "clusters" / "BGC_020_NC_007199.1.gbk"
        stale.parent.mkdir(parents=True)
        stale.write_text("LOCUS x\n", encoding="utf-8")
        path, reason = _lookup(sample_dir)["BGC_020_NC_007199.1"]
        assert path is None
        assert reason.endswith(
            "; consolidated/clusters/BGC_020_NC_007199.1.gbk is not this BGC's region: it has no DEFINITION "
            "saying which BGC it was cut for"
        )

    def test_a_consolidated_report_input_carries_its_own_records(self, tmp_path: Path) -> None:
        sample_dir = _region_sample(
            tmp_path,
            [
                _bgc_record("BGC_015_NC_007199.1", "NC_007199.1", 12000, 80000, "region001"),
                _bgc_record("BGC_016_NC_007199.1", "NC_007199.1", 500001, 600000, "region002"),
            ],
        )
        (sample_dir / "chemical_structure" / "chemical_structure.json").unlink()
        found = _lookup(sample_dir, "consolidated/fungi_bgc_consolidated.json")
        assert found == {
            "BGC_015_NC_007199.1": ("NC_007199.1.region001.gbk", None),
            "BGC_016_NC_007199.1": ("NC_007199.1.region002.gbk", None),
        }

    def test_process_sample_scores_each_region_once_and_records_it(self, tmp_path: Path) -> None:
        sample_dir = _region_sample(
            tmp_path,
            [
                _bgc_record("BGC_015_NC_007199.1", "NC_007199.1", 12000, 80000, "region001"),
                _bgc_record("BGC_016_NC_007199.1", "NC_007199.1", 500001, 600000, "region002"),
                _bgc_record("BGC_017_NC_007199", "NC_007199", 550000, 560000),  # FunBGCeX-style
            ],
        )
        ready = {"ready": True, "errors": [], "packages": {}, "assets": {}}
        terpene = {"top_class": "Terpene", "confidence": 0.9, "probabilities": {"Terpene": 0.9},
                   "method": "upstream:bgc-mac@zenodo-20688675", "warnings": []}
        answer = {
            "mac": {
                "0": {"result": {"top_class": None, "warnings": ["no CDS translation to embed"],
                                 "method": "not_computed"}},
                "1": {"result": terpene},
            },
            "map": {},
        }
        with (
            patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value=ready),
            patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", return_value=answer) as batch,
        ):
            report = ChemicalClassifier().process_sample(
                sample_dir, bgc_mac=True, skip_npclassifier=True, skip_classyfire=True
            )
        # region002 holds two BGCs: one driver job, its answer given to both.
        assert {k: v.name for k, v in batch.call_args.kwargs["mac_jobs"].items()} == {
            "0": "NC_007199.1.region001.gbk",
            "1": "NC_007199.1.region002.gbk",
        }
        assert [c.metadata["region_genbank_file"] for c in report.classifications] == [
            "antismash/NC_007199.1.region001.gbk",
            "antismash/NC_007199.1.region002.gbk",
            "antismash/NC_007199.1.region002.gbk",
        ]
        assert [c.bgc_mac_prediction for c in report.classifications] == [None, "Terpene", "Terpene"]
        assert report.metadata["bgc_mac_warnings"] == [
            {"stage": "bgc-mac", "bgc_id": "BGC_015_NC_007199.1", "message": "no CDS translation to embed"}
        ]
        # Each record says why it has no prediction, with the report's own warning of its BGC (T429); a record
        # BGC-MAC classified has no reason.
        assert [c.metadata.get("bgc_mac_error") for c in report.classifications] == [
            "no CDS translation to embed", None, None,
        ]
        # A record BGC-MAC answered is a secondary opinion (decision 55, T455): the probability of its class, its role and
        # the measured correctness; one it did not answer holds none of the three.
        terpene_record = report.classifications[1]
        assert terpene_record.bgc_mac_top_probability == 0.9
        assert terpene_record.bgc_mac_role == "secondary_opinion"
        assert terpene_record.bgc_mac_correctness_note == BGC_MAC_CORRECTNESS_NOTE
        unanswered = report.classifications[0]
        assert (unanswered.bgc_mac_top_probability, unanswered.bgc_mac_role, unanswered.bgc_mac_correctness_note) == (None, None, None)
        assert report.metadata["bgc_mac"] == "requested"
        assert report.metadata["bgc_mac_reason"] is None
        assert report.metadata["bgc_mac_role"] == "secondary_opinion"
        assert report.metadata["bgc_mac_correctness_note"] == BGC_MAC_CORRECTNESS_NOTE
        # BGC-MAC sets no class: the labels beside it are the ones a run without it gives, byte for byte (decision 55).
        plain = ChemicalClassifier().process_sample(sample_dir, skip_npclassifier=True, skip_classyfire=True)
        for with_mac, without in zip(report.classifications, plain.classifications, strict=True):
            assert (with_mac.funsuite_rule_based_class, with_mac.mibig_chemical_class, with_mac.structure_route) == (
                without.funsuite_rule_based_class, without.mibig_chemical_class, without.structure_route
            )
        # BGC-MAC is opt-in (decision 55, T455): a run that did not ask for it reads no region (CHAMOIS was not requested
        # either), writes no BGC-MAC value and says `not_requested`, with how to ask; no record carries an error.
        assert all("region_genbank_file" not in c.metadata for c in plain.classifications)
        assert plain.metadata["bgc_mac"] == "not_requested"
        assert plain.metadata["bgc_mac_reason"] == BGC_MAC_NOT_REQUESTED_REASON
        assert "--bgc-mac" in BGC_MAC_NOT_REQUESTED_REASON and "chemical_classification.bgc_mac.enabled" in BGC_MAC_NOT_REQUESTED_REASON
        assert (plain.metadata["bgc_mac_role"], plain.metadata["bgc_mac_correctness_note"]) == (None, None)
        assert plain.metadata["bgc_mac_skipped"] is True and plain.metadata["bgc_mac_classified"] == 0
        # the accepted no-op `--skip-bgc-mac` keeps the form the records had before T455; both start `skipped (`
        flagged = ChemicalClassifier().process_sample(sample_dir, skip_bgc_mac=True, skip_npclassifier=True, skip_classyfire=True)
        assert {c.metadata["bgc_mac_error"] for c in flagged.classifications} == {BGC_MAC_SKIPPED_REASON} == {"skipped (--skip-bgc-mac)"}
        assert flagged.metadata["bgc_mac"] == "not_requested" and all(c.bgc_mac_prediction is None for c in flagged.classifications)
        with pytest.raises(ValueError, match="contradict"):
            ChemicalClassifier().process_sample(sample_dir, bgc_mac=True, skip_bgc_mac=True, skip_npclassifier=True, skip_classyfire=True)
        for record in plain.classifications:
            assert record.metadata["bgc_mac_requested"] is False
            # the producer's own word for a tool the run did not run (T452 and the web's isSkippedReason read the prefix alone)
            assert record.metadata["bgc_mac_error"] == BGC_MAC_NOT_REQUESTED_ERROR
            assert record.metadata["bgc_mac_error"].startswith("skipped (")
            assert (record.bgc_mac_prediction, record.bgc_mac_probabilities, record.bgc_mac_top_probability) == (None, None, None)
            assert (record.bgc_mac_role, record.bgc_mac_correctness_note) == (None, None)
            assert record.metadata["provenance"]["bgc_mac"] == "not_computed"
        assert all(c.metadata["bgc_mac_requested"] is True for c in report.classifications)
        # a requested run never writes the not-requested word
        assert all(not str(c.metadata.get("bgc_mac_error", "")).startswith("skipped (") for c in report.classifications)

    def test_a_run_wide_bgc_mac_failure_is_every_records_reason_and_nothing_is_invented(self, tmp_path: Path) -> None:
        sample_dir = _region_sample(
            tmp_path,
            [
                _bgc_record("BGC_015_NC_007199.1", "NC_007199.1", 12000, 80000, "region001"),
                _bgc_record("BGC_016_NC_007199.1", "NC_007199.1", 500001, 600000, "region002"),
            ],
        )
        not_ready = {"ready": False, "errors": ["BGC-MAC weights missing"], "packages": {}, "assets": {}}
        with patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value=not_ready):
            report = ChemicalClassifier().process_sample(sample_dir, bgc_mac=True, skip_npclassifier=True, skip_classyfire=True)
        assert [c.metadata["bgc_mac_error"] for c in report.classifications] == ["BGC-MAC not run: BGC-MAC weights missing"] * 2
        # A record with no prediction and no warning gets no reason: nothing is invented.
        answer = {"mac": {"0": {"result": {"top_class": None, "warnings": [], "method": "not_computed"}},
                          "1": {"result": {"top_class": "Terpene", "probabilities": {"Terpene": 1.0}, "warnings": []}}}, "map": {}}
        ready = {"ready": True, "errors": [], "packages": {}, "assets": {}}
        with (
            patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value=ready),
            patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", return_value=answer),
        ):
            report = ChemicalClassifier().process_sample(sample_dir, bgc_mac=True, skip_npclassifier=True, skip_classyfire=True)
        assert ["bgc_mac_error" in c.metadata for c in report.classifications] == [False, False]
        assert [c.bgc_mac_prediction for c in report.classifications] == [None, "Terpene"]


class TestBgcMacSetsNoClass:
    """Decision 55 (T455): BGC-MAC is a secondary opinion. No code outside the producer, the model, the scope table and the CLI's count
    reads its prediction, so no class, export or merge can take its value for the cluster's class."""

    #: The files of ``src/funsuite_bgc_np`` that name a BGC-MAC record field, each with what it does with it.
    READERS = {
        "chemical_classification.py": "writes the fields and the TSV columns",
        "consolidation/models.py": "declares the fields",
        "tool_scope.py": "lists the BGC-level tool fields",
        "cli.py": "counts the records BGC-MAC answered for the run's summary line",
        "step_status.py": "reads whether BGC-MAC answered, to state Chemical Classification's level (T452); sets no class",
    }

    def test_no_other_module_reads_a_bgc_mac_field(self) -> None:
        root = Path(__file__).resolve().parents[1] / "src" / "funsuite_bgc_np"
        pattern = re.compile(r"\bbgc_mac_(prediction|probabilities|top_probability|role|correctness_note)\b")
        # a comment or docstring that names a field is no reader: only the code is read
        def code(path: Path) -> str:
            return "\n".join(line for line in path.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#"))

        found = {path.relative_to(root).as_posix() for path in root.rglob("*.py") if pattern.search(code(path))}
        assert found == set(self.READERS), found ^ set(self.READERS)

    def test_a_class_the_rule_gives_is_not_changed_by_a_bgc_mac_answer(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample"
        _write_chemical_structure(sample_dir, CYCLIC_DIPEPTIDE)  # consensus class NRPS: the rule says NRP
        answer = {"mac": {"0": {"result": {"top_class": "Terpene", "confidence": 0.99, "probabilities": {"Terpene": 0.99},
                                           "method": "upstream:bgc-mac@zenodo-20688675", "warnings": []}}}, "map": {}}
        with (
            patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value={"ready": True, "errors": []}),
            patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", return_value=answer),
            patch.object(ChemicalClassifier, "_locate_regions", return_value=[(tmp_path / "r.gbk", None)]),
        ):
            report = ChemicalClassifier().process_sample(sample_dir, bgc_mac=True, skip_npclassifier=True, skip_classyfire=True)
        record = report.classifications[0]
        assert (record.bgc_mac_prediction, record.bgc_mac_role) == ("Terpene", "secondary_opinion")
        assert record.funsuite_rule_based_class == "NRP" and record.method == "funsuite-heuristic:class-rule"
        assert record.mibig_chemical_class is None


# ------------------------------------------------------------------------------- CLI


def _write_chemical_structure(sample_dir: Path, smiles: str) -> None:
    structures_dir = sample_dir / "chemical_structure"
    structures_dir.mkdir(parents=True)
    chemical_structure_payload = {
        "sample_id": sample_dir.name,
        "predictions": [
            {
                "bgc_id": "BGC_TEST",
                "consensus_class": "NRPS",
                "predicted_monomer_sequence": ["Val", "Phe"],
                "predicted_structure_smiles": smiles,
                "predicted_structure_cyclic_smiles": [smiles],
                "raichu_details": {"source_mode": "synthetic", "cyclic_products_count": 1},
            }
        ],
    }
    with open(structures_dir / "chemical_structure.json", "w") as f:
        json.dump(chemical_structure_payload, f)


class TestChemicalClassificationCliIntegration:
    """Test CLI parser and command dispatch for Chemical Classification."""

    def test_cli_parser_classify(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["chemical-classification", "results/sample"])
        assert args.command == "chemical-classification"
        assert args.sample_dir_or_json == "results/sample"
        assert args.skip_npclassifier is False
        assert args.npclassifier_retired_endpoint is None

    def test_cli_parser_npclassifier_options(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["chemical-classification", "results/sample", "--skip-npclassifier", "--timeout-min", "30", "--cpus", "2"])
        assert args.skip_npclassifier is True
        assert (args.timeout_min, args.cpus) == (30.0, 2)
        standalone = parser.parse_args(["npclassifier", "--smiles", ASPIRIN, "--timeout-min", "5", "--cpus", "3"])
        assert standalone.command == "npclassifier"
        assert standalone.smiles == ASPIRIN
        assert (standalone.timeout_min, standalone.cpus) == (5.0, 3)
        # The default limit of the standalone command is the table's (timeouts.npclassifier).
        from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN

        assert parser.parse_args(["npclassifier", "--smiles", ASPIRIN]).timeout_min == TOOL_TIMEOUTS_MIN["npclassifier"]

    @pytest.mark.parametrize(
        ("argv", "flags"),
        [
            (["chemical-classification", "SAMPLE", "--npclassifier-endpoint", "http://np.local:5000"], "--npclassifier-endpoint"),
            (["chemical-classification", "SAMPLE", "--npclassifier-timeout", "5", "--npclassifier-retries", "2"], "--npclassifier-timeout, --npclassifier-retries"),
            (["chemical-classification", "SAMPLE", "--npclassifier-rate", "0"], "--npclassifier-rate"),
            (["chemical-classification", "SAMPLE", "--npclassifier-cache-dir", "/tmp/npc"], "--npclassifier-cache-dir"),
            (["npclassifier", "--smiles", ASPIRIN, "--endpoint", "http://np.local:5000"], "--endpoint"),
            (["npclassifier", "--smiles", ASPIRIN, "--timeout", "5", "--retries", "2"], "--timeout, --retries"),
            (["npclassifier", "--smiles", ASPIRIN, "--rate", "0", "--cache-dir", "/tmp/npc"], "--rate, --cache-dir"),
        ],
    )
    def test_the_rest_options_are_refused_naming_the_local_run(
        self, tmp_path: Path, capsys, argv: list[str], flags: str
    ) -> None:
        """T191: NP-Classifier has no endpoint, timeout, retries, rate or cache any more; the old flags
        fail loudly (never an alias, never ignored), before any pre-flight or work."""
        sample_dir = tmp_path / "np_retired"
        _write_chemical_structure(sample_dir, ASPIRIN)
        argv = [str(sample_dir) if a == "SAMPLE" else a for a in argv]
        with patch("funsuite_bgc_np.cli.ensure_tool_ready", side_effect=AssertionError("no pre-flight")), pytest.raises(
            SystemExit
        ) as raised:
            main([*argv, "--log-dir", str(tmp_path / "logs")])
        assert raised.value.code == 2
        err = capsys.readouterr().err
        assert f"{flags} was removed in T191" in err
        assert "funsuite setup --tools npclassifier" in err and "--timeout-min" in err
        assert not (sample_dir / "chemical_classification").exists()

    def test_the_old_command_names_are_gone(self, capsys) -> None:
        """Decision 30 (T251): `classify` and its aliases `classify-chemical` and `step3` are removed, with no alias and
        no message of their own: argparse refuses each as an invalid choice and nothing runs."""
        parser = build_parser()
        for old in ("classify", "classify-chemical", "step3"):
            with pytest.raises(SystemExit) as stop:
                parser.parse_args([old, "results/sample"])
            assert stop.value.code == 2
            assert f"invalid choice: '{old}'" in capsys.readouterr().err

    def test_cli_execution_end_to_end_skipping_the_service(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "test_sample"
        _write_chemical_structure(sample_dir, CYCLIC_DIPEPTIDE)

        # Pre-flight is host-dependent (BGC-MAC checkpoints); it has its own tests.
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), patch.object(
            NPClassifierDriver, "_run", side_effect=AssertionError("no driver run")
        ):
            rc = main(["chemical-classification", str(sample_dir), "--skip-npclassifier", "--skip-classyfire",
                       "--log-dir", str(tmp_path / "logs")])
        assert rc == 0
        json_out = sample_dir / "chemical_classification" / "chemical_classification.json"
        assert json_out.is_file()
        with open(json_out, "r", encoding="utf-8") as f:
            report_data = json.load(f)
        assert report_data["total_classified_bgcs"] == 1
        assert report_data["metadata"]["raichu_structures_classified"] == 1
        assert report_data["metadata"]["npclassifier_skipped"] is True
        assert report_data["metadata"]["classyfire_skipped"] is True
        c0 = report_data["classifications"][0]
        assert c0["predicted_structure_smiles"] == CYCLIC_DIPEPTIDE
        assert c0["funsuite_rule_based_class"] == "NRP"
        assert c0["method"] == "funsuite-heuristic:class-rule"
        for field in CLASSYFIRE_FIELDS + NPCLASSIFIER_FIELDS:
            assert c0[field] is None, field
        assert c0["scaffold_family"] is None
        assert c0["confidence"] is None
        assert c0["metadata"]["provenance"]["classyfire"] == "not_computed"
        assert c0["metadata"]["provenance"]["npclassifier"] == "not_computed"

        tsv_out = sample_dir / "chemical_classification" / "chemical_classification.tsv"
        assert tsv_out.is_file()
        with open(tsv_out, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        assert len(rows) == 1
        row = rows[0]
        assert row["predicted_structure_smiles"] == CYCLIC_DIPEPTIDE
        assert row["funsuite_rule_based_class"] == "NRP"
        assert row["method"] == "funsuite-heuristic:class-rule"
        for field in CLASSYFIRE_FIELDS + NPCLASSIFIER_FIELDS + ("scaffold_family", "confidence"):
            assert row[field] == "N/A", field

    def test_cli_execution_with_scripted_driver(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "np_sample"
        _write_chemical_structure(sample_dir, ASPIRIN)
        run = scripted_run({ASPIRIN: ASPIRIN_ANSWER})
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), patch.object(NPClassifierDriver, "_run", run):
            rc = main(
                ["chemical-classification", str(sample_dir), "--skip-classyfire", "--cpus", "2",
                 "--log-dir", str(tmp_path / "logs")]
            )
        assert rc == 0
        assert run.calls == [[ASPIRIN]]
        report_data = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text())
        c0 = report_data["classifications"][0]
        assert c0["npclassifier_pathway"] == "Shikimates and Phenylpropanoids"
        assert c0["npclassifier_superclass"] == "Phenolic acids (C6-C1)"
        assert c0["npclassifier_class"] == "Simple phenolic acids"
        assert NP_METHOD_RE.match(c0["metadata"]["provenance"]["npclassifier"])
        assert c0["metadata"]["npclassifier"]["isglycoside"] is False
        assert report_data["metadata"]["npclassifier_classified"] == 1
        with open(sample_dir / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            row = next(csv.DictReader(f, delimiter="\t"))
        assert row["npclassifier_pathway"] == "Shikimates and Phenylpropanoids"

    def test_cli_stops_before_any_work_when_npclassifier_is_not_ready(self, tmp_path: Path) -> None:
        """The pre-flight of NP-Classifier is the shared one (clone, models, helper env): a host without
        it stops `funsuite chemical-classification` before anything is written, naming `funsuite setup`."""
        sample_dir = tmp_path / "unready_sample"
        _write_chemical_structure(sample_dir, ASPIRIN)
        not_ready = {"name": "npclassifier", "ready": False, "binaries": {}, "packages": {}, "assets": {},
                     "errors": ["NP-Classifier helper environment not configured: run 'funsuite setup --tools npclassifier'."]}
        with patch("funsuite_bgc_np.setup_tools.check_npclassifier_health", return_value=not_ready), patch(
            "funsuite_bgc_np.setup_tools.check_tool_health", side_effect=lambda tool, **kw: not_ready if tool == "npclassifier" else {"ready": True, "errors": []}
        ), pytest.raises(RuntimeError, match="funsuite setup --tools npclassifier"):
            main(["chemical-classification", str(sample_dir), "--skip-classyfire", "--log-dir", str(tmp_path / "logs")])
        assert not (sample_dir / "chemical_classification").exists()

    def test_cli_rejects_invalid_classyfire_settings_before_any_work(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "bad_cf_sample"
        _write_chemical_structure(sample_dir, ASPIRIN)
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), pytest.raises(RuntimeError, match="classyfire.endpoint"):
            main(["chemical-classification", str(sample_dir), "--skip-npclassifier", "--classyfire-endpoint", "ftp://nowhere",
                  "--log-dir", str(tmp_path / "logs")])
        assert not (sample_dir / "chemical_classification").exists()

    def test_bgc_mac_is_opt_in_on_the_cli_and_states_its_measured_correctness(self, tmp_path: Path, capsys) -> None:
        """Decision 55 (T455): no flag, no BGC-MAC (and none of its assets is verified); `--bgc-mac` runs it and verifies them;
        `--skip-bgc-mac` is an accepted no-op that says so; both together are refused; the help states the correctness."""
        parser = build_parser()
        assert parser.parse_args(["chemical-classification", "s"]).bgc_mac is False
        assert parser.parse_args(["chemical-classification", "s", "--bgc-mac"]).bgc_mac is True
        # the options of the step's help, the correctness quoted from the one constant
        with pytest.raises(SystemExit):
            parser.parse_args(["chemical-classification", "--help"])
        help_text = re.sub(r"\s+", " ", capsys.readouterr().out)
        assert re.sub(r"\s+", " ", BGC_MAC_CORRECTNESS_NOTE) in help_text
        assert "secondary opinion" in help_text and "6 times" in help_text and "MIBiG 4.0" in help_text

        ready_checks: list[str] = []
        sample = tmp_path / "default_sample"
        _write_chemical_structure(sample, CYCLIC_DIPEPTIDE)
        with patch("funsuite_bgc_np.cli.ensure_tool_ready", side_effect=lambda tool, **kw: ready_checks.append(tool)):
            rc = main(["chemical-classification", str(sample), "--skip-npclassifier", "--skip-classyfire", "--log-dir", str(tmp_path / "logs1")])
        assert rc == 0 and ready_checks == []  # nothing left to verify: BGC-MAC was not asked for
        data = json.loads((sample / "chemical_classification" / "chemical_classification.json").read_text())
        assert data["metadata"]["bgc_mac"] == "not_requested"
        assert data["classifications"][0]["bgc_mac_prediction"] is None
        assert data["classifications"][0]["metadata"]["bgc_mac_requested"] is False
        assert data["classifications"][0]["metadata"]["bgc_mac_error"] == BGC_MAC_NOT_REQUESTED_ERROR

        # the old flag: accepted, no effect, and it says so
        sample = tmp_path / "skip_flag_sample"
        _write_chemical_structure(sample, CYCLIC_DIPEPTIDE)
        ready_checks.clear()
        capsys.readouterr()
        with patch("funsuite_bgc_np.cli.ensure_tool_ready", side_effect=lambda tool, **kw: ready_checks.append(tool)):
            rc = main(["chemical-classification", str(sample), "--skip-bgc-mac", "--skip-npclassifier", "--skip-classyfire",
                       "--log-dir", str(tmp_path / "logs2")])
        assert rc == 0 and ready_checks == []
        out = capsys.readouterr().out
        assert "--skip-bgc-mac has no effect" in out and "opt-in" in out
        flagged = json.loads((sample / "chemical_classification" / "chemical_classification.json").read_text())
        assert flagged["metadata"]["bgc_mac"] == "not_requested"
        assert flagged["classifications"][0]["metadata"]["bgc_mac_error"] == "skipped (--skip-bgc-mac)"

        # both: a contradiction, refused before any work
        sample = tmp_path / "both_sample"
        _write_chemical_structure(sample, CYCLIC_DIPEPTIDE)
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), pytest.raises(SystemExit) as exc:
            main(["chemical-classification", str(sample), "--bgc-mac", "--skip-bgc-mac", "--log-dir", str(tmp_path / "logs3")])
        assert exc.value.code == 2
        assert not (sample / "chemical_classification").exists()

        # the flag: BGC-MAC is verified and run, its correctness is in the run log, and the record is a secondary opinion
        sample = tmp_path / "asked_sample"
        _write_chemical_structure(sample, CYCLIC_DIPEPTIDE)
        ready_checks.clear()
        answer = {"mac": {"0": {"result": {"top_class": "NRP", "confidence": 0.71, "probabilities": {"NRP": 0.71, "Other": 0.29},
                                           "method": "upstream:bgc-mac@zenodo-20688675", "warnings": []}}}, "map": {}}
        with (
            patch("funsuite_bgc_np.cli.ensure_tool_ready", side_effect=lambda tool, **kw: ready_checks.append(tool)),
            patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value={"ready": True, "errors": []}),
            patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", return_value=answer),
            patch.object(ChemicalClassifier, "_locate_regions", return_value=[(tmp_path / "r.gbk", None)]),
        ):
            rc = main(["chemical-classification", str(sample), "--bgc-mac", "--skip-npclassifier", "--skip-classyfire",
                       "--log-dir", str(tmp_path / "logs4")])
        assert rc == 0 and ready_checks == ["bgc_mac_map"]
        data = json.loads((sample / "chemical_classification" / "chemical_classification.json").read_text())
        assert data["metadata"]["bgc_mac"] == "requested"
        record = data["classifications"][0]
        assert (record["bgc_mac_prediction"], record["bgc_mac_top_probability"], record["bgc_mac_role"]) == ("NRP", 0.71, "secondary_opinion")
        assert record["bgc_mac_correctness_note"] == BGC_MAC_CORRECTNESS_NOTE
        logs = "".join(path.read_text(encoding="utf-8") for path in (tmp_path / "logs4").rglob("*.log"))
        assert BGC_MAC_CORRECTNESS_NOTE in logs

    def test_cli_parser_classyfire_options(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["chemical-classification", "results/sample"])
        assert args.skip_classyfire is False
        assert args.classyfire_mirror is None and args.classyfire_endpoint is None
        assert args.classyfire_lookup_only is False
        args = parser.parse_args(
            ["chemical-classification", "results/sample", "--skip-classyfire", "--classyfire-mirror", "", "--classyfire-endpoint",
             "http://cf.local:3000", "--classyfire-lookup-only", "--classyfire-timeout", "5", "--classyfire-retries", "2",
             "--classyfire-rate", "0", "--classyfire-poll-interval", "1", "--classyfire-poll-timeout", "30",
             "--classyfire-cache-dir", "/tmp/cfc"]
        )
        assert args.skip_classyfire is True
        assert (args.classyfire_mirror, args.classyfire_endpoint, args.classyfire_lookup_only) == ("", "http://cf.local:3000", True)
        assert (args.classyfire_timeout, args.classyfire_retries, args.classyfire_rate) == (5.0, 2, 0.0)
        assert (args.classyfire_poll_interval, args.classyfire_poll_timeout, args.classyfire_cache_dir) == (1.0, 30.0, "/tmp/cfc")
        standalone = parser.parse_args(["classyfire", "--smiles", ASPIRIN, "--mirror", "", "--lookup-only", "--rate", "0"])
        assert standalone.command == "classyfire"
        assert standalone.smiles == ASPIRIN
        assert standalone.classyfire_mirror == "" and standalone.classyfire_lookup_only is True

    def test_cli_execution_with_scripted_classyfire(self, tmp_path: Path) -> None:
        pytest.importorskip("rdkit")  # the CLI computes the real InChIKey
        sample_dir = tmp_path / "cf_sample"
        _write_chemical_structure(sample_dir, ASPIRIN)
        transport = FakeCfTransport({("GET", MIRROR_ASPIRIN): [(200, ASPIRIN_ENTITY)]})
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), patch("funsuite_bgc_np.classyfire.urllib_transport", transport):
            rc = main(
                ["chemical-classification", str(sample_dir), "--skip-npclassifier", "--classyfire-rate", "0",
                 "--classyfire-cache-dir", str(tmp_path / "cfcache"), "--log-dir", str(tmp_path / "logs")]
            )
        assert rc == 0
        assert transport.urls() == [MIRROR_ASPIRIN]
        report_data = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text())
        c0 = report_data["classifications"][0]
        assert c0["classyfire_kingdom"] == "Organic compounds"
        assert c0["classyfire_subclass"] == "Benzoic acids and derivatives"
        assert c0["metadata"]["provenance"]["classyfire"] == CF_METHOD
        assert c0["metadata"]["classyfire"]["subclass"]["chemont_id"] == "CHEMONTID:0000176"
        assert c0["metadata"]["classyfire"]["source"] == CF_MIRROR
        meta = report_data["metadata"]
        assert (meta["classyfire_classified"], meta["classyfire_requests_sent"], meta["classyfire_queries_submitted"]) == (1, 1, 0)
        assert meta["classyfire_mirror"] == CF_MIRROR and meta["classyfire_endpoint"] == CF_ORIGIN
        with open(sample_dir / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            row = next(csv.DictReader(f, delimiter="\t"))
        assert row["classyfire_class"] == "Benzene and substituted derivatives"

    def test_standalone_classyfire_command(self, tmp_path: Path) -> None:
        pytest.importorskip("rdkit")
        transport = FakeCfTransport({("GET", MIRROR_ASPIRIN): [(200, ASPIRIN_ENTITY)]})
        out = tmp_path / "cf.json"
        with patch("funsuite_bgc_np.classyfire.urllib_transport", transport):
            rc = main(["classyfire", "--smiles", ASPIRIN, "--rate", "0", "--cache-dir", str(tmp_path / "cfcache"),
                       "--output", str(out), "--log-dir", str(tmp_path / "logs")])
        assert rc == 0
        payload = json.loads(out.read_text())
        assert payload["tool"] == "classyfire"
        assert payload["results"][0]["kingdom"]["chemont_id"] == "CHEMONTID:0000000"
        assert payload["results"][0]["method"] == CF_METHOD
        assert payload["failures"] == []

        smi = tmp_path / "list.smi"
        smi.write_text("not-a-smiles\n")
        with patch("funsuite_bgc_np.classyfire.urllib_transport", transport):
            rc = main(["classyfire", "--input", str(smi), "--rate", "0", "--lookup-only",
                       "--cache-dir", str(tmp_path / "cfcache"), "--output", str(out), "--log-dir", str(tmp_path / "logs2")])
        assert rc == 1  # every SMILES failed (RDKit cannot parse it: no request at all)
        payload = json.loads(out.read_text())
        assert payload["results"] == []
        assert payload["failures"][0]["http_status"] is None and payload["failures"][0]["attempts"] == 0
        assert payload["submit_queries"] is False
        assert len(transport.calls) == 1  # only the aspirin lookup of the first command

    def test_standalone_npclassifier_command(self, tmp_path: Path) -> None:
        run = scripted_run({ASPIRIN: ASPIRIN_ANSWER, "not-a-smiles": UPSTREAM_ERROR})
        out = tmp_path / "np.json"
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), patch.object(NPClassifierDriver, "_run", run):
            rc = main(["npclassifier", "--smiles", ASPIRIN, "--output", str(out), "--log-dir", str(tmp_path / "logs")])
        assert rc == 0
        payload = json.loads(out.read_text())
        assert payload["results"][0]["pathway_results"] == ["Shikimates and Phenylpropanoids"]
        assert payload["failures"] == []
        assert NP_METHOD_RE.match(payload["method"]) and payload["upstream_commit"] == NPCLASSIFIER_PINNED_SHA
        assert payload["driver_runs"] == 1 and not {"endpoint", "requests_sent", "cache_hits"} & set(payload)

        smi = tmp_path / "list.smi"
        smi.write_text("not-a-smiles\n")
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), patch.object(NPClassifierDriver, "_run", run):
            rc = main(["npclassifier", "--input", str(smi), "--output", str(out), "--log-dir", str(tmp_path / "logs2")])
        assert rc == 1  # every SMILES failed
        payload = json.loads(out.read_text())
        assert payload["results"] == []
        assert UPSTREAM_ERROR in payload["failures"][0]["message"] and "http_status" not in payload["failures"][0]


# ------------------------------------------------------------------------ ClassyFire client


# ------------------------------------------------------------------ input reports (T136)


def _write_report(path: Path, payload) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding="utf-8")
    return path


def _classify_offline(sample: Path, tmp_path: Path, *extra: str, logs: str = "logs") -> int:
    """`funsuite chemical-classification` with no service and no BGC-MAC, the pre-flight (host assets) patched out.

    ``logs`` names the run-log directory under ``tmp_path`` (two runs of one second in one process
    need two: the run directory is named after the second and the process).
    """
    with patch("funsuite_bgc_np.cli.ensure_tool_ready"):
        return main(
            ["chemical-classification", str(sample), "--skip-npclassifier", "--skip-classyfire",
             "--log-dir", str(tmp_path / logs), *extra]
        )


def _warnings_in_logs(tmp_path: Path) -> list[str]:
    """The Chemical Classification WARNING records of the tool logs of every run under ``tmp_path``."""
    return [
        line
        for log_file in sorted(tmp_path.rglob("*.log"))
        for line in log_file.read_text(encoding="utf-8").splitlines()
        if "[WARNING] [Chemical Classification]" in line
    ]


class TestChemicalClassificationInputReports:
    """T136: a sample with no report, an unreadable file and JSON of another shape are a clean usage
    error (exit 2, no traceback); a BGC Mining report is read with a warning; a report of no BGC says so."""

    def test_a_sample_with_no_report_is_a_usage_error_naming_the_files_and_the_command(
        self, tmp_path: Path, capsys
    ) -> None:
        sample = tmp_path / "empty"
        sample.mkdir()
        with pytest.raises(SystemExit) as exit_info:
            _classify_offline(sample, tmp_path)
        assert exit_info.value.code == 2
        err = capsys.readouterr().err
        for fragment in (
            str(sample.resolve()),
            "chemical_structure/chemical_structure.json",
            "chemical_structure/fungi_bgc_consolidated_with_structures.json",
            "consolidated/fungi_bgc_consolidated.json",
            f"funsuite chemical-structure {sample.resolve()}",
        ):
            assert fragment in err
        assert "Traceback" not in err
        # Refused before the reporter and the pre-flight: no run directory, nothing written.
        assert not (tmp_path / "logs").exists() and not (sample / "chemical_classification").exists()

    @pytest.mark.parametrize(
        ("content", "message"),
        [
            ('{"predictions": [', "as a JSON report"),
            ("[]", "expected a JSON object"),
            ({"classifications": []}, "its keys are: classifications"),
            ({"predictions": ["BGC_1"]}, "must be a JSON object"),
            ({}, "its keys are: no keys"),
        ],
    )
    def test_an_unreadable_or_foreign_report_is_a_usage_error_for_a_directory_and_a_file(
        self, tmp_path: Path, capsys, content, message: str
    ) -> None:
        report = _write_report(tmp_path / "sample" / "chemical_structure" / "chemical_structure.json", content)
        for target in (tmp_path / "sample", report):
            with pytest.raises(SystemExit) as exit_info:
                _classify_offline(target, tmp_path)
            assert exit_info.value.code == 2
            err = capsys.readouterr().err
            assert str(report.resolve()) in err and message in err
            assert "Traceback" not in err
        assert not (tmp_path / "sample" / "chemical_classification").exists()
        assert not (tmp_path / "logs").exists()

    def test_a_bgc_mining_report_is_read_with_one_warning_naming_what_is_missing(self, tmp_path: Path, capsys) -> None:
        sample = tmp_path / "only_bgc_mining"
        bgc_mining = _write_report(
            sample / "consolidated" / "fungi_bgc_consolidated.json",
            {"bgcs": [{"consolidated_id": "B1", "consensus_class": "NRPS"}, {"consolidated_id": "B2", "consensus_class": "terpene"}]},
        )
        assert _classify_offline(sample, tmp_path) == 0
        (warning,) = _warnings_in_logs(tmp_path)
        assert "a BGC Mining report" in warning and str(bgc_mining.resolve()) in warning
        assert str((sample / "chemical_structure" / "chemical_structure.json").resolve()) in warning
        assert f"funsuite chemical-structure {sample.resolve()}" in warning
        assert "0 of 2 BGC(s) carry a predicted structure" in warning and "NPClassifier and ClassyFire" in warning
        out = capsys.readouterr().out
        assert "Chemical Classification complete: 2 BGC(s) processed" in out
        assert "0 of 2 BGC(s) have a predicted structure" in out
        report = json.loads((sample / "chemical_classification" / "chemical_classification.json").read_text(encoding="utf-8"))
        assert report["total_classified_bgcs"] == 2 and report["metadata"]["source_file"] == str(bgc_mining.resolve())

    def test_the_warning_counts_the_structures_a_bgc_mining_report_carries(self, tmp_path: Path, capsys) -> None:
        sample = tmp_path / "augmented"
        _write_report(
            sample / "consolidated" / "fungi_bgc_consolidated.json",
            {"bgcs": [
                {"consolidated_id": "B1", "consensus_class": "NRPS",
                 "structure_prediction": {"predicted_structure_smiles": CYCLIC_DIPEPTIDE}},
                {"consolidated_id": "B2", "consensus_class": "terpene"},
            ]},
        )
        assert _classify_offline(sample, tmp_path) == 0
        (warning,) = _warnings_in_logs(tmp_path)
        assert "1 of 2 BGC(s) carry a predicted structure" in warning
        assert "0 of 2" not in capsys.readouterr().out

    def test_the_chemical_structure_report_is_read_silently_and_so_is_a_bgc_mining_report_beside_it(self, tmp_path: Path) -> None:
        sample = tmp_path / "full"
        _write_chemical_structure(sample, CYCLIC_DIPEPTIDE)
        bgc_mining = _write_report(sample / "consolidated" / "fungi_bgc_consolidated.json", {"bgcs": [{"consolidated_id": "BGC_TEST"}]})
        assert _classify_offline(sample, tmp_path) == 0
        # The Snakemake rule names the Chemical Structure report; the BGC Mining file named on purpose while the Chemical Structure
        # report exists is the user's choice, not a missing report.
        assert _classify_offline(bgc_mining, tmp_path, logs="logs_bgc_mining") == 0
        assert _warnings_in_logs(tmp_path) == []

    def test_a_report_of_no_bgc_says_so_and_exits_0(self, tmp_path: Path, capsys) -> None:
        sample = tmp_path / "zero"
        chemical_structure = _write_report(sample / "chemical_structure" / "chemical_structure.json", {"predictions": []})
        assert _classify_offline(sample, tmp_path) == 0
        out = capsys.readouterr().out
        assert f"0 BGCs in {chemical_structure.resolve()}: nothing to classify" in out and "exit status 0" in out
        assert "Chemical Classification complete" not in out and "Processed 0 BGCs" not in out
        assert "0 BGCs in chemical_structure.json" in out  # the tool line
        report = json.loads((sample / "chemical_classification" / "chemical_classification.json").read_text(encoding="utf-8"))
        assert report["total_classified_bgcs"] == 0 and report["classifications"] == []
        assert _warnings_in_logs(tmp_path) == []

    def test_a_bgc_mining_report_of_no_bgc_is_a_fallback_and_an_empty_result(self, tmp_path: Path, capsys) -> None:
        sample = tmp_path / "zero_bgc_mining"
        _write_report(sample / "consolidated" / "fungi_bgc_consolidated.json", {"bgcs": []})
        assert _classify_offline(sample, tmp_path) == 0
        (warning,) = _warnings_in_logs(tmp_path)
        assert "0 of 0 BGC(s)" in warning
        assert "nothing to classify" in capsys.readouterr().out

    def test_records_without_a_structure_say_what_had_nothing_to_classify(self, tmp_path: Path, capsys) -> None:
        sample = tmp_path / "no_smiles"
        _write_report(
            sample / "chemical_structure" / "chemical_structure.json",
            {"predictions": [{"bgc_id": "B1", "consensus_class": "terpene"}, {"bgc_id": "B2", "consensus_class": "NRPS"}]},
        )
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), patch.object(
            NPClassifierDriver, "_run", side_effect=AssertionError("no driver run")
        ), patch("funsuite_bgc_np.classyfire.urllib_transport", side_effect=AssertionError("no network")):
            rc = main(
                ["chemical-classification", str(sample), "--skip-bgc-mac",
                 "--classyfire-cache-dir", str(tmp_path / "cf"), "--log-dir", str(tmp_path / "logs")]
            )
        assert rc == 0
        out = capsys.readouterr().out
        assert "Chemical Classification complete: 2 BGC(s) processed" in out
        assert "0 of 2 BGC(s) have a predicted structure: NPClassifier and ClassyFire had nothing to classify" in out

    def test_the_report_is_picked_in_the_documented_order(self, tmp_path: Path) -> None:
        sample = tmp_path / "order"
        bgc_mining = _write_report(sample / "consolidated" / "fungi_bgc_consolidated.json", {"bgcs": []})
        assert ChemicalClassifier.read_input(sample).source_json == bgc_mining.resolve()
        with_structures = _write_report(sample / "chemical_structure" / "fungi_bgc_consolidated_with_structures.json", {"bgcs": []})
        assert ChemicalClassifier.read_input(sample).source_json == with_structures.resolve()
        chemical_structure = _write_report(sample / "chemical_structure" / "chemical_structure.json", {"predictions": []})
        chosen = ChemicalClassifier.read_input(sample)
        assert chosen.source_json == chemical_structure.resolve() and chosen.sample_dir == sample.resolve() and not chosen.from_bgc_mining

    def test_a_missing_report_raises_a_value_error_before_anything_is_written(self, tmp_path: Path) -> None:
        sample = tmp_path / "nothing"
        sample.mkdir()
        with pytest.raises(ReportInputError, match="funsuite chemical-structure") as raised:
            ChemicalClassifier().process_sample(sample)
        assert isinstance(raised.value, ValueError)
        assert list(sample.iterdir()) == []


class TestParseEntityResponse:
    """Misses are documented answers (mirror 200 + error body, origin 404); everything else is checked."""

    def test_200_entity_is_accepted(self) -> None:
        entity = parse_entity_response(ASPIRIN, ASPIRIN_INCHIKEY, 200, CF_JSON, json.dumps(ASPIRIN_ENTITY).encode())
        assert entity["inchikey"] == ASPIRIN_INCHIKEY
        assert entity["classification_version"] == "2.1"
        assert entity["kingdom"] == {"name": "Organic compounds", "chemont_id": "CHEMONTID:0000000"}
        assert entity["direct_parent"]["chemont_id"] == "CHEMONTID:0004577"
        assert entity["intermediate_nodes"][0]["name"] == "Hydroxybenzoic acid derivatives"
        assert entity["substituents"] == ["Acylsalicylic acid", "Phenol ester", "Benzoic acid"]
        assert entity["smiles"] == "CC(=O)OC1=CC=CC=C1C(O)=O"

    def test_mirror_miss_is_200_with_error_body(self) -> None:
        body = json.dumps(mirror_miss(ASPIRIN_INCHIKEY)).encode()
        assert parse_entity_response(ASPIRIN, ASPIRIN_INCHIKEY, 200, CF_JSON, body) is None

    def test_origin_miss_is_404(self) -> None:
        assert parse_entity_response(ASPIRIN, ASPIRIN_INCHIKEY, 404, CF_JSON, json.dumps(ORIGIN_MISS).encode()) is None

    def test_5xx_and_html_200_are_retryable(self) -> None:
        with pytest.raises(ClassyFireResponseError) as info:
            parse_entity_response(ASPIRIN, ASPIRIN_INCHIKEY, 503, "text/html", HTML_500)
        assert info.value.retryable is True and info.value.status == 503
        with pytest.raises(ClassyFireResponseError) as info:
            parse_entity_response(ASPIRIN, ASPIRIN_INCHIKEY, 200, "text/html", b"<html><body>maintenance</body></html>")
        assert info.value.retryable is True

    def test_other_4xx_is_not_retried(self) -> None:
        with pytest.raises(ClassyFireResponseError) as info:
            parse_entity_response(ASPIRIN, ASPIRIN_INCHIKEY, 403, CF_JSON, b"forbidden")
        assert info.value.retryable is False

    def test_rate_limit_relayed_by_the_mirror_is_retryable(self) -> None:
        # Live mirror answer of 2026-09-23: the origin's 429 JSON wrapped in the mirror's error document.
        origin_msg = (
            '{\n  "code": 429,\n  "error": "Limit exceeded",\n  "error_description": "Limit exceeded. You are '
            'allowed 12 POST requests per minute and 10 GET requests per second in order to ensure a fair usage '
            'of this shared resource."\n}\n'
        )
        wrapped = json.dumps({"error": origin_msg, "status": "429"}).encode()
        for http_status in (429, 200):
            with pytest.raises(ClassyFireResponseError) as info:
                parse_entity_response(ASPIRIN, ASPIRIN_INCHIKEY, http_status, CF_JSON, wrapped)
            assert info.value.retryable is True and info.value.status == 429
            assert "10 GET/s, 12 POST/min" in str(info.value)
        # The mirror's error wrapper for a 5xx is retried too; an unknown code is not.
        with pytest.raises(ClassyFireResponseError) as info:
            parse_entity_response(ASPIRIN, ASPIRIN_INCHIKEY, 200, CF_JSON, b'{"error": "boom", "status": "502"}')
        assert info.value.retryable is True
        with pytest.raises(ClassyFireResponseError) as info:
            parse_entity_response(ASPIRIN, ASPIRIN_INCHIKEY, 200, CF_JSON, b'{"error": "nope", "status": "418"}')
        assert info.value.retryable is False

    @pytest.mark.parametrize(
        "mutation",
        [
            {"classification_version": None},
            {"kingdom": {"name": "Organic compounds", "chemont_id": "0000000"}},
            {"class": "Benzenoids"},
            {"inchikey": "InChIKey=XXXXXXXXXXXXXX-UHFFFAOYSA-N"},
        ],
    )
    def test_unexpected_shape_or_other_entity_is_rejected_without_retry(self, mutation: dict) -> None:
        body = json.dumps({**ASPIRIN_ENTITY, **mutation}).encode()
        with pytest.raises(ClassyFireResponseError) as info:
            parse_entity_response(ASPIRIN, ASPIRIN_INCHIKEY, 200, CF_JSON, body)
        assert info.value.retryable is False

    def test_entity_without_kingdom_is_unclassified(self) -> None:
        body = json.dumps({**ASPIRIN_ENTITY, "kingdom": None}).encode()
        with pytest.raises(ClassyFireResponseError, match="has not classified"):
            parse_entity_response(ASPIRIN, ASPIRIN_INCHIKEY, 200, CF_JSON, body)


class TestParseQueryDocuments:
    def test_submission_answer(self) -> None:
        assert parse_query_submission(ASPIRIN, ASPIRIN_INCHIKEY, 201, CF_JSON, b'{"id": 91, "label": "x"}') == 91
        with pytest.raises(ClassyFireResponseError) as info:
            parse_query_submission(ASPIRIN, ASPIRIN_INCHIKEY, 500, CF_JSON, b'{"status":500,"error":"Internal Server Error"}')
        assert info.value.retryable is True and info.value.status == 500
        with pytest.raises(ClassyFireResponseError) as info:
            parse_query_submission(ASPIRIN, ASPIRIN_INCHIKEY, 422, CF_JSON, b'{"error":"invalid"}')
        assert info.value.retryable is False
        with pytest.raises(ClassyFireResponseError) as info:
            parse_query_submission(ASPIRIN, ASPIRIN_INCHIKEY, 200, CF_JSON, b'{"label": "x"}')
        assert info.value.retryable is False

    def test_query_answer(self) -> None:
        pending = json.dumps(query_doc(91, "In Queue")).encode()
        assert parse_query_response(ASPIRIN, ASPIRIN_INCHIKEY, 91, 200, CF_JSON, pending) == ("In Queue", None, [])
        done = json.dumps(query_doc(91, "Done", [{**ASPIRIN_ENTITY, "identifier": "Q91-1"}])).encode()
        state, entity, invalid = parse_query_response(ASPIRIN, ASPIRIN_INCHIKEY, 91, 200, CF_JSON, done)
        assert state == "Done" and entity["inchikey"] == ASPIRIN_INCHIKEY and invalid == []
        other = json.dumps(query_doc(91, "Done", [{**ETHANOL_ENTITY, "identifier": "Q91-1"}], [{"identifier": "Q91-2"}])).encode()
        assert parse_query_response(ASPIRIN, ASPIRIN_INCHIKEY, 91, 200, CF_JSON, other) == ("Done", None, [{"identifier": "Q91-2"}])
        with pytest.raises(ClassyFireResponseError) as info:
            parse_query_response(ASPIRIN, ASPIRIN_INCHIKEY, 91, 404, CF_JSON, json.dumps(ORIGIN_MISS).encode())
        assert info.value.retryable is False


class TestClassyFireConfig:
    def test_defaults_and_validation(self, tmp_path: Path) -> None:
        cfg = ClassyFireConfig()
        assert cfg.hosts() == (CF_MIRROR, CF_ORIGIN)
        assert cfg.submit_queries is True
        assert cfg.entity_url(CF_MIRROR, ASPIRIN_INCHIKEY) == f"{CF_MIRROR}/entities/{ASPIRIN_INCHIKEY}.json"
        assert cfg.queries_url() == f"{CF_ORIGIN}/queries.json"
        assert cfg.query_url(91) == f"{CF_ORIGIN}/queries/91.json"
        assert ClassyFireConfig(mirror="", endpoint="http://cf.local:3000/").hosts() == ("http://cf.local:3000",)
        with pytest.raises(ValueError):
            ClassyFireConfig(mirror="", endpoint="")
        with pytest.raises(ValueError):
            ClassyFireConfig(endpoint="", submit_queries=True)  # queries need the origin
        assert ClassyFireConfig(endpoint="", submit_queries=False).hosts() == (CF_MIRROR,)
        for bad in ({"max_retries": 0}, {"timeout_s": 0}, {"requests_per_second": -1}, {"poll_interval_s": 0}, {"poll_timeout_s": 0}):
            with pytest.raises(ValueError):
                ClassyFireConfig(**bad)

    def test_from_mapping(self, tmp_path: Path) -> None:
        cfg = ClassyFireConfig.from_mapping(
            {"mirror": "", "endpoint": "http://cf.local:3000", "submit_queries": "false", "timeout_s": "5",
             "enabled": True, "cache_dir": str(tmp_path)}
        )
        assert cfg.hosts() == ("http://cf.local:3000",)
        assert cfg.submit_queries is False
        assert cfg.timeout_s == 5.0 and cfg.max_retries == 3 and cfg.cache_dir == tmp_path
        assert ClassyFireConfig.from_mapping(None) == ClassyFireConfig()
        assert ClassyFireConfig.from_mapping({"mirror": None}).mirror == CF_MIRROR


class TestClassyFireClient:
    def test_mirror_hit_then_disk_cache(self, tmp_path: Path) -> None:
        transport = FakeCfTransport({("GET", MIRROR_ASPIRIN): [(200, ASPIRIN_ENTITY)]})
        client = make_cf_client(tmp_path, transport)

        first = client.classify(ASPIRIN)
        assert first.inchikey == ASPIRIN_INCHIKEY
        assert first.method == CF_METHOD
        assert (first.label("kingdom"), first.label("class")) == ("Organic compounds", "Benzene and substituted derivatives")
        assert first.subclass.chemont_id == "CHEMONTID:0000176"
        assert first.direct_parent.name == "Acylsalicylic acids"
        assert (first.source, first.via, first.from_cache) == (CF_MIRROR, "entity", False)
        assert transport.urls() == [MIRROR_ASPIRIN]
        assert list((tmp_path / "cfcache").rglob("*.json"))

        second = client.classify(ASPIRIN)
        assert second.from_cache is True and second.retrieved_at == first.retrieved_at
        assert len(transport.calls) == 1
        assert (client.requests_sent, client.cache_hits, client.queries_submitted) == (1, 1, 0)

        again = make_cf_client(tmp_path, transport).classify(ASPIRIN)
        assert again.from_cache is True and len(transport.calls) == 1

    def test_cache_is_keyed_by_inchikey_not_by_smiles_string(self, tmp_path: Path) -> None:
        transport = FakeCfTransport({("GET", MIRROR_ASPIRIN): [(200, ASPIRIN_ENTITY)]})
        client = make_cf_client(tmp_path, transport)
        client.classify(ASPIRIN)
        alt = client.classify(ASPIRIN_ALT)
        assert alt.from_cache is True and alt.smiles == ASPIRIN_ALT and alt.inchikey == ASPIRIN_INCHIKEY
        assert alt.entity_smiles == "CC(=O)OC1=CC=CC=C1C(O)=O"
        assert len(transport.calls) == 1

    def test_mirror_miss_falls_back_to_origin(self, tmp_path: Path) -> None:
        transport = FakeCfTransport(
            {("GET", MIRROR_ASPIRIN): [(200, mirror_miss(ASPIRIN_INCHIKEY))], ("GET", ORIGIN_ASPIRIN): [(200, ASPIRIN_ENTITY)]}
        )
        result = make_cf_client(tmp_path, transport).classify(ASPIRIN)
        assert (result.source, result.via) == (CF_ORIGIN, "entity")
        assert transport.urls() == [MIRROR_ASPIRIN, ORIGIN_ASPIRIN]

    def test_double_miss_submits_a_query_and_polls_until_done(self, tmp_path: Path) -> None:
        transport = FakeCfTransport(
            {
                ("GET", MIRROR_ASPIRIN): [(200, mirror_miss(ASPIRIN_INCHIKEY))],
                ("GET", ORIGIN_ASPIRIN): [(404, ORIGIN_MISS)],
                ("POST", QUERIES_URL): [(201, {"id": 91, "label": "funsuite-bgc-np"})],
                ("GET", query_url(91)): [
                    (200, query_doc(91, "In Queue")),
                    (200, query_doc(91, "Done", [{**ASPIRIN_ENTITY, "identifier": "Q91-1"}])),
                ],
            }
        )
        sleeps: list[float] = []
        client = make_cf_client(tmp_path, transport, sleep=sleeps.append, poll_interval_s=10)
        result = client.classify(ASPIRIN)
        assert (result.source, result.via, result.from_cache) == (CF_ORIGIN, "query", False)
        assert result.method == CF_METHOD and result.kingdom.chemont_id == "CHEMONTID:0000000"
        assert transport.urls() == [MIRROR_ASPIRIN, ORIGIN_ASPIRIN, QUERIES_URL, query_url(91), query_url(91)]
        assert json.loads(transport.posts()[0]) == {"label": "funsuite-bgc-np", "query_input": ASPIRIN, "query_type": "STRUCTURE"}
        assert sleeps == [10.0]
        assert (client.requests_sent, client.queries_submitted) == (5, 1)
        # Cached now: a second client asks nothing.
        assert make_cf_client(tmp_path, transport).classify(ASPIRIN).from_cache is True
        assert len(transport.calls) == 5

    def test_lookup_only_reports_a_double_miss_without_posting(self, tmp_path: Path) -> None:
        transport = FakeCfTransport(
            {("GET", MIRROR_ASPIRIN): [(200, mirror_miss(ASPIRIN_INCHIKEY))], ("GET", ORIGIN_ASPIRIN): [(404, ORIGIN_MISS)]}
        )
        client = make_cf_client(tmp_path, transport, submit_queries=False)
        with pytest.raises(ClassyFireError) as info:
            client.classify(ASPIRIN)
        assert info.value.status == 404 and "submission disabled" in str(info.value)
        assert transport.posts() == []
        assert not list((tmp_path / "cfcache").rglob("*.json"))

    def test_submission_500_stops_further_submissions_but_not_lookups(self, tmp_path: Path) -> None:
        transport = FakeCfTransport(
            {
                ("GET", MIRROR_ASPIRIN): [(200, mirror_miss(ASPIRIN_INCHIKEY))],
                ("GET", ORIGIN_ASPIRIN): [(404, ORIGIN_MISS)],
                ("POST", QUERIES_URL): [(500, {"status": 500, "error": "Internal Server Error"})],
                ("GET", MIRROR_PEPTIDE): [(200, mirror_miss(PEPTIDE_INCHIKEY))],
                ("GET", ORIGIN_PEPTIDE): [(404, ORIGIN_MISS)],
                ("GET", MIRROR_ETHANOL): [(200, ETHANOL_ENTITY)],
            }
        )
        sleeps: list[float] = []
        client = make_cf_client(tmp_path, transport, sleep=sleeps.append, max_retries=2)
        results, failures = client.classify_many([ASPIRIN, CYCLIC_DIPEPTIDE, ETHANOL])
        assert set(results) == {ETHANOL}
        assert [f["smiles"] for f in failures] == [ASPIRIN, CYCLIC_DIPEPTIDE]
        assert failures[0]["http_status"] == 500 and failures[0]["attempts"] == 2
        assert failures[0]["inchikey"] == ASPIRIN_INCHIKEY
        assert "not submitted" in failures[1]["message"] and failures[1]["attempts"] == 0
        assert len(transport.posts()) == 2  # two attempts for aspirin, none for the peptide
        assert transport.urls()[-3:] == [MIRROR_PEPTIDE, ORIGIN_PEPTIDE, MIRROR_ETHANOL]
        assert sleeps == [1.0]  # back-off between the two POST attempts

    def test_unreachable_mirror_is_skipped_for_the_rest_of_the_run(self, tmp_path: Path) -> None:
        transport = FakeCfTransport(
            {
                ("GET", MIRROR_ASPIRIN): [ClassyFireTransportError("", "URLError: name resolution failed")],
                ("GET", ORIGIN_ASPIRIN): [(200, ASPIRIN_ENTITY)],
                ("GET", ORIGIN_ETHANOL): [(200, ETHANOL_ENTITY)],
            }
        )
        client = make_cf_client(tmp_path, transport, max_retries=2)
        results, failures = client.classify_many([ASPIRIN, ETHANOL])
        assert set(results) == {ASPIRIN, ETHANOL} and failures == []
        assert results[ASPIRIN].source == CF_ORIGIN
        assert transport.urls() == [MIRROR_ASPIRIN, MIRROR_ASPIRIN, ORIGIN_ASPIRIN, ORIGIN_ETHANOL]

    def test_unreachable_origin_keeps_mirror_lookups_going(self, tmp_path: Path) -> None:
        transport = FakeCfTransport(
            {
                ("GET", MIRROR_ASPIRIN): [(200, mirror_miss(ASPIRIN_INCHIKEY))],
                ("GET", ORIGIN_ASPIRIN): [ClassyFireTransportError("", "URLError: connection refused")],
                ("GET", MIRROR_ETHANOL): [(200, ETHANOL_ENTITY)],
            }
        )
        client = make_cf_client(tmp_path, transport, max_retries=2)
        results, failures = client.classify_many([ASPIRIN, ETHANOL])
        assert set(results) == {ETHANOL}
        assert [f["smiles"] for f in failures] == [ASPIRIN]
        assert "origin" in failures[0]["message"] and "unreachable" in failures[0]["message"]
        assert transport.posts() == []
        assert transport.urls() == [MIRROR_ASPIRIN, ORIGIN_ASPIRIN, ORIGIN_ASPIRIN, MIRROR_ETHANOL]

    def test_every_host_down_stops_the_run_but_serves_the_cache(self, tmp_path: Path) -> None:
        warm = FakeCfTransport({("GET", MIRROR_PEPTIDE): [(200, {**ETHANOL_ENTITY, "inchikey": f"InChIKey={PEPTIDE_INCHIKEY}"})]})
        make_cf_client(tmp_path, warm).classify(CYCLIC_DIPEPTIDE)
        down = FakeCfTransport(
            {
                ("GET", MIRROR_ASPIRIN): [ClassyFireTransportError("", "URLError: [Errno 8] nodename nor servname provided")],
                ("GET", ORIGIN_ASPIRIN): [ClassyFireTransportError("", "URLError: [Errno 8] nodename nor servname provided")],
                ("GET", MIRROR_ETHANOL): [(200, ETHANOL_ENTITY)],
            }
        )
        client = make_cf_client(tmp_path, down, max_retries=2)
        results, failures = client.classify_many([ASPIRIN, ETHANOL, CYCLIC_DIPEPTIDE])
        assert set(results) == {CYCLIC_DIPEPTIDE} and results[CYCLIC_DIPEPTIDE].from_cache is True
        assert len(down.calls) == 4  # mirror x2, origin x2; ethanol never attempted
        assert [f["smiles"] for f in failures] == [ASPIRIN, ETHANOL]
        assert failures[0]["attempts"] == 2 and failures[0]["http_status"] is None
        assert failures[1]["attempts"] == 0 and "not attempted" in failures[1]["message"]

    def test_unparseable_smiles_fails_without_any_request(self, tmp_path: Path) -> None:
        transport = FakeCfTransport({})
        results, failures = make_cf_client(tmp_path, transport).classify_many(["not-a-smiles", "", None])
        assert results == {} and len(failures) == 1
        assert failures[0]["smiles"] == "not-a-smiles" and failures[0]["inchikey"] is None
        assert failures[0]["attempts"] == 0 and failures[0]["http_status"] is None
        assert "RDKit could not parse" in failures[0]["message"]
        assert transport.calls == []

    def test_unclassified_entity_and_query_without_entity_are_failures(self, tmp_path: Path) -> None:
        transport = FakeCfTransport(
            {
                ("GET", MIRROR_ASPIRIN): [(200, {**ASPIRIN_ENTITY, "kingdom": None})],
                ("GET", MIRROR_ETHANOL): [(200, mirror_miss(ETHANOL_INCHIKEY))],
                ("GET", ORIGIN_ETHANOL): [(404, ORIGIN_MISS)],
                ("POST", QUERIES_URL): [(200, {"id": 92})],
                ("GET", query_url(92)): [(200, query_doc(92, "Done", [], [{"identifier": "Q92-1", "smiles": ETHANOL}]))],
            }
        )
        client = make_cf_client(tmp_path, transport)
        with pytest.raises(ClassyFireError, match="has not classified"):
            client.classify(ASPIRIN)
        with pytest.raises(ClassyFireError, match="finished without classifying"):
            client.classify(ETHANOL)
        assert not list((tmp_path / "cfcache").rglob("*.json"))

    def test_poll_timeout_gives_up(self, tmp_path: Path) -> None:
        transport = FakeCfTransport(
            {
                ("GET", MIRROR_ASPIRIN): [(200, mirror_miss(ASPIRIN_INCHIKEY))],
                ("GET", ORIGIN_ASPIRIN): [(404, ORIGIN_MISS)],
                ("POST", QUERIES_URL): [(200, {"id": 93})],
                ("GET", query_url(93)): [(200, query_doc(93, "In Queue"))],
            }
        )
        now = [1000.0]
        sleeps: list[float] = []

        def sleep(seconds: float) -> None:
            sleeps.append(seconds)
            now[0] += seconds

        client = make_cf_client(tmp_path, transport, sleep=sleep, clock=lambda: now[0], poll_interval_s=10, poll_timeout_s=25)
        with pytest.raises(ClassyFireError, match="still 'In Queue' after 25s"):
            client.classify(ASPIRIN)
        assert sleeps == [10.0, 10.0, 10.0]
        assert transport.urls().count(query_url(93)) == 4

    def test_submissions_are_spaced_like_the_upstream_client(self, tmp_path: Path) -> None:
        transport = FakeCfTransport(
            {
                ("GET", MIRROR_ASPIRIN): [(200, mirror_miss(ASPIRIN_INCHIKEY))],
                ("GET", ORIGIN_ASPIRIN): [(404, ORIGIN_MISS)],
                ("GET", MIRROR_ETHANOL): [(200, mirror_miss(ETHANOL_INCHIKEY))],
                ("GET", ORIGIN_ETHANOL): [(404, ORIGIN_MISS)],
                ("POST", QUERIES_URL): [(200, {"id": 94}), (200, {"id": 95})],
                ("GET", query_url(94)): [(200, query_doc(94, "Done", [{**ASPIRIN_ENTITY, "identifier": "Q94-1"}]))],
                ("GET", query_url(95)): [(200, query_doc(95, "Done", [{**ETHANOL_ENTITY, "identifier": "Q95-1"}]))],
            }
        )
        now = [50.0]
        sleeps: list[float] = []

        def sleep(seconds: float) -> None:
            sleeps.append(seconds)
            now[0] += seconds

        client = make_cf_client(tmp_path, transport, sleep=sleep, clock=lambda: now[0])
        results, failures = client.classify_many([ASPIRIN, ETHANOL])
        assert failures == [] and {r.via for r in results.values()} == {"query"}
        assert sleeps == [QUERY_SUBMIT_SPACING_S]
        assert client.queries_submitted == 2

    def test_requests_are_spaced_at_the_configured_rate(self, tmp_path: Path) -> None:
        transport = FakeCfTransport({("GET", MIRROR_ASPIRIN): [(200, ASPIRIN_ENTITY)], ("GET", MIRROR_ETHANOL): [(200, ETHANOL_ENTITY)]})
        now = [100.0]
        sleeps: list[float] = []

        def sleep(seconds: float) -> None:
            sleeps.append(seconds)
            now[0] += seconds

        client = make_cf_client(tmp_path, transport, sleep=sleep, clock=lambda: now[0], requests_per_second=2.0)
        client.classify(ASPIRIN)
        client.classify(ETHANOL)
        assert sleeps == [0.5]

    def test_run_classyfire_payload(self, tmp_path: Path) -> None:
        transport = FakeCfTransport({("GET", MIRROR_ASPIRIN): [(200, ASPIRIN_ENTITY)]})
        payload = run_classyfire([ASPIRIN, ASPIRIN, "not-a-smiles"], make_cf_client(tmp_path, transport))
        assert payload["tool"] == "classyfire"
        assert (payload["mirror"], payload["endpoint"], payload["submit_queries"]) == (CF_MIRROR, CF_ORIGIN, True)
        assert payload["results"][0]["class"] == {"name": "Benzene and substituted derivatives", "chemont_id": "CHEMONTID:0002279"}
        assert payload["results"][0]["method"] == CF_METHOD
        assert [f["smiles"] for f in payload["failures"]] == ["not-a-smiles"]
        assert (payload["requests_sent"], payload["cache_hits"], payload["queries_submitted"]) == (1, 0, 0)

    def test_inchikey_from_smiles_uses_rdkit(self) -> None:
        pytest.importorskip("rdkit")
        from funsuite_bgc_np.classyfire import inchikey_from_smiles

        assert inchikey_from_smiles(ASPIRIN) == ASPIRIN_INCHIKEY
        assert inchikey_from_smiles(CYCLIC_DIPEPTIDE) == PEPTIDE_INCHIKEY
        with pytest.raises(ClassyFireError, match="RDKit could not parse"):
            inchikey_from_smiles("not-a-smiles")


class TestChemicalClassificationWithClassyFire:
    def test_classyfire_answer_fills_fields_and_provenance(self) -> None:
        result = ChemicalClassifier().classify_bgc(
            bgc_id="BGC_CF", consensus_class="Other", smiles=ASPIRIN, classyfire=_aspirin_cf_result()
        )
        _assert_aspirin_chemont(result)
        assert result.metadata["classyfire"]["source"] == CF_MIRROR
        assert result.method == METHOD_NOT_COMPUTED  # record-level method is the rule label
        assert result.scaffold_family is None and result.confidence is None
        _assert_no_npclassifier(result)

    def test_classyfire_answer_for_another_smiles_is_refused(self) -> None:
        with pytest.raises(ValueError, match="ClassyFire answer is for"):
            ChemicalClassifier().classify_bgc(
                bgc_id="BGC_M", consensus_class="Other", smiles=CYCLIC_DIPEPTIDE, classyfire=_aspirin_cf_result()
            )

    def test_both_services_fill_their_own_fields(self) -> None:
        result = ChemicalClassifier().classify_bgc(
            bgc_id="BGC_BOTH", consensus_class="NRPS", smiles=ASPIRIN,
            npclassifier=_aspirin_result(), classyfire=_aspirin_cf_result(),
        )
        _assert_aspirin_taxonomy(result)
        _assert_aspirin_chemont(result)
        assert NP_METHOD_RE.match(result.metadata["provenance"]["npclassifier"])

    def test_process_sample_looks_up_each_unique_smiles_once(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_cf"
        structures_dir = sample_dir / "chemical_structure"
        structures_dir.mkdir(parents=True)
        chemical_structure_payload = {
            "sample_id": "sample_cf",
            "predictions": [
                {"bgc_id": "BGC_A", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN},
                {"bgc_id": "BGC_B", "consensus_class": "T1PKS", "predicted_structure_smiles": ASPIRIN},
                {"bgc_id": "BGC_C", "consensus_class": "NRPS", "predicted_structure_smiles": "not-a-smiles"},
                {"bgc_id": "BGC_D", "consensus_class": "Terpene"},
            ],
        }
        (structures_dir / "chemical_structure.json").write_text(json.dumps(chemical_structure_payload))
        transport = FakeCfTransport({("GET", MIRROR_ASPIRIN): [(200, ASPIRIN_ENTITY)]})
        client = make_cf_client(tmp_path, transport)

        report = ChemicalClassifier().process_sample(
            sample_dir, skip_npclassifier=True, classyfire_client=client
        )

        by_id = {c.bgc_id: c for c in report.classifications}
        _assert_aspirin_chemont(by_id["BGC_A"])
        _assert_aspirin_chemont(by_id["BGC_B"])
        _assert_no_classyfire(by_id["BGC_C"])
        _assert_no_classyfire(by_id["BGC_D"])
        assert transport.urls() == [MIRROR_ASPIRIN]  # aspirin once (two BGCs), nothing for the others
        meta = report.metadata
        assert (meta["classyfire_mirror"], meta["classyfire_endpoint"], meta["classyfire_submit_queries"]) == (CF_MIRROR, CF_ORIGIN, True)
        assert meta["classyfire_unique_smiles"] == 2 and meta["classyfire_classified"] == 2
        assert (meta["classyfire_requests_sent"], meta["classyfire_queries_submitted"], meta["classyfire_cache_hits"]) == (1, 0, 0)
        assert len(meta["classyfire_warnings"]) == 1
        assert meta["classyfire_warnings"][0]["smiles"] == "not-a-smiles"
        assert meta["classyfire_warnings"][0]["stage"] == "classyfire"
        assert meta["classyfire_skipped"] is False

        written = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text())
        rec_a = next(c for c in written["classifications"] if c["bgc_id"] == "BGC_A")
        assert rec_a["classyfire_kingdom"] == "Organic compounds"
        assert rec_a["metadata"]["classyfire"]["kingdom"]["chemont_id"] == "CHEMONTID:0000000"
        assert rec_a["metadata"]["provenance"]["classyfire"] == CF_METHOD
        with open(sample_dir / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            rows = {r["bgc_id"]: r for r in csv.DictReader(f, delimiter="\t")}
        assert rows["BGC_A"]["classyfire_subclass"] == "Benzoic acids and derivatives"
        assert rows["BGC_C"]["classyfire_kingdom"] == "N/A"
        assert rows["BGC_D"]["classyfire_class"] == "N/A"

    def test_process_sample_skip_classyfire_makes_no_request(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_cf_skip"
        structures_dir = sample_dir / "chemical_structure"
        structures_dir.mkdir(parents=True)
        (structures_dir / "chemical_structure.json").write_text(
            json.dumps({"predictions": [{"bgc_id": "BGC_A", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN}]})
        )
        transport = FakeCfTransport({("GET", MIRROR_ASPIRIN): [(200, ASPIRIN_ENTITY)]})
        report = ChemicalClassifier().process_sample(
            sample_dir, skip_npclassifier=True, skip_classyfire=True,
            classyfire_client=make_cf_client(tmp_path, transport),
        )
        assert transport.calls == []
        _assert_no_classyfire(report.classifications[0])
        assert report.metadata["classyfire_skipped"] is True
        assert report.metadata["classyfire_mirror"] is None and report.metadata["classyfire_endpoint"] is None
        assert report.metadata["classyfire_unique_smiles"] == 1


# ------------------------------------------------------------------ partial structures (T113)

#: RAIChU's SMILES for a BGC with an unassigned module: a fragment with a wildcard atom.
FRAGMENT_SMILES = "OC(=O)C[*]"


def _chemical_structure_flag(smiles: str = FRAGMENT_SMILES) -> dict:
    """The flag Chemical Structure writes (PIKAChU counts the atoms in funsuite-raichu)."""
    from funsuite_bgc_np.structure_completeness import TOOLKIT_PIKACHU, assess_structure

    flag = assess_structure(smiles, toolkit=TOOLKIT_PIKACHU, unassigned_modules=[1])
    assert flag is not None
    return flag.model_dump()


def _write_partial_sample(sample_dir: Path) -> None:
    """A Chemical Structure report with one whole structure, one fragment flagged by Chemical Structure and one fragment
    from a report older than T113 (no flag at all)."""
    structures_dir = sample_dir / "chemical_structure"
    structures_dir.mkdir(parents=True)
    payload = {
        "sample_id": sample_dir.name,
        "predictions": [
            {"bgc_id": "BGC_WHOLE", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN},
            {
                "bgc_id": "BGC_FLAGGED",
                "consensus_class": "T1PKS",
                "predicted_structure_smiles": FRAGMENT_SMILES,
                "structure_completeness": _chemical_structure_flag(),
            },
            {"bgc_id": "BGC_OLD", "consensus_class": "T1PKS", "predicted_structure_smiles": "[*]C(=O)O[*]"},
        ],
    }
    (structures_dir / "chemical_structure.json").write_text(json.dumps(payload))


class TestPartialStructuresInChemicalClassification:
    """Decision 19: a SMILES with a wildcard atom is kept and flagged; no service is asked about it."""

    def _classify(self, tmp_path: Path, **kwargs):
        sample_dir = tmp_path / "sample_partial"
        _write_partial_sample(sample_dir)
        np_driver = ScriptedDriver({ASPIRIN: ASPIRIN_ANSWER})  # any other SMILES: KeyError
        cf_transport = FakeCfTransport({("GET", MIRROR_ASPIRIN): [(200, ASPIRIN_ENTITY)]})  # any other: AssertionError
        report = ChemicalClassifier().process_sample(
            sample_dir,
            npclassifier_driver=np_driver,
            classyfire_client=make_cf_client(tmp_path, cf_transport),
            **kwargs,
        )
        return sample_dir, report, np_driver, cf_transport

    def test_no_fragment_reaches_either_tool_or_service(self, tmp_path: Path) -> None:
        _, report, np_driver, cf_transport = self._classify(tmp_path)
        assert np_driver.calls == [[ASPIRIN]]
        assert cf_transport.urls() == [MIRROR_ASPIRIN]

        by_id = {c.bgc_id: c for c in report.classifications}
        _assert_aspirin_taxonomy(by_id["BGC_WHOLE"])
        _assert_aspirin_chemont(by_id["BGC_WHOLE"])
        for bgc_id in ("BGC_FLAGGED", "BGC_OLD"):
            record = by_id[bgc_id]
            _assert_no_npclassifier(record)
            _assert_no_classyfire(record)
            assert record.predicted_structure_smiles  # the fragment stays visible
            reason = record.structure_completeness.reason  # type: ignore[union-attr]
            assert reason and reason.startswith("incomplete structure")
            assert record.metadata["withheld"] == {"npclassifier": reason, "classyfire": reason}
        assert "withheld" not in by_id["BGC_WHOLE"].metadata

    def test_the_chemical_structure_flag_is_copied_and_an_older_report_is_checked_by_chemical_classification(self, tmp_path: Path) -> None:
        _, report, _, _ = self._classify(tmp_path)
        by_id = {c.bgc_id: c for c in report.classifications}
        flagged = by_id["BGC_FLAGGED"].structure_completeness
        assert flagged is not None and flagged.status == "partial" and flagged.unassigned_modules == [1]
        assert flagged.toolkit.startswith("pikachu-chem@")  # Chemical Structure's own record, not re-made
        old = by_id["BGC_OLD"].structure_completeness
        assert old is not None and old.status == "partial" and old.wildcard_atoms == 2
        assert old.toolkit.startswith("rdkit@") and old.unassigned_modules == []  # Chemical Classification saw only the SMILES
        assert old.method == "funsuite-heuristic:wildcard-atom"
        whole = by_id["BGC_WHOLE"].structure_completeness
        assert whole is not None and whole.status == "complete"

    def test_the_report_counts_them_and_records_no_failure(self, tmp_path: Path) -> None:
        sample_dir, report, _, _ = self._classify(tmp_path)
        meta = report.metadata
        assert meta["structures_partial"] == 2
        assert meta["npclassifier_withheld"] == 2 and meta["classyfire_withheld"] == 2
        assert meta["npclassifier_unique_smiles"] == 1 and meta["classyfire_unique_smiles"] == 1
        assert meta["npclassifier_warnings"] == [] and meta["classyfire_warnings"] == []
        assert meta["npclassifier_driver_runs"] == 1 and meta["classyfire_requests_sent"] == 1
        assert meta["raichu_structures_classified"] == 1  # the two fragments were not classified

        written = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text())
        flagged = next(c for c in written["classifications"] if c["bgc_id"] == "BGC_FLAGGED")
        assert flagged["structure_completeness"]["status"] == "partial"
        assert flagged["metadata"]["withheld"]["classyfire"].startswith("incomplete structure")
        with open(sample_dir / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            rows = {r["bgc_id"]: r for r in csv.DictReader(f, delimiter="\t")}
        assert rows["BGC_FLAGGED"]["predicted_structure_smiles"] == FRAGMENT_SMILES  # visible
        assert rows["BGC_FLAGGED"]["structure_completeness"] == "partial"
        assert rows["BGC_FLAGGED"]["classyfire_kingdom"] == "N/A" and rows["BGC_FLAGGED"]["npclassifier_class"] == "N/A"
        assert rows["BGC_WHOLE"]["structure_completeness"] == "complete"

    def test_only_the_services_the_run_asked_for_are_named_as_withheld(self, tmp_path: Path) -> None:
        _, report, _, _ = self._classify(tmp_path, skip_classyfire=True)
        record = next(c for c in report.classifications if c.bgc_id == "BGC_FLAGGED")
        assert list(record.metadata["withheld"]) == ["npclassifier"]
        assert report.metadata["classyfire_withheld"] == 0 and report.metadata["npclassifier_withheld"] == 2

    def test_a_sample_of_only_fragments_calls_no_service_and_says_why(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_only_partial"
        structures_dir = sample_dir / "chemical_structure"
        structures_dir.mkdir(parents=True)
        (structures_dir / "chemical_structure.json").write_text(
            json.dumps({"predictions": [{"bgc_id": "BGC_P", "consensus_class": "T1PKS", "predicted_structure_smiles": FRAGMENT_SMILES}]})
        )
        np_driver, cf_transport = ScriptedDriver({}), FakeCfTransport({})
        report = ChemicalClassifier().process_sample(
            sample_dir,
            npclassifier_driver=np_driver,
            classyfire_client=make_cf_client(tmp_path, cf_transport),
        )
        assert np_driver.calls == [] and cf_transport.calls == []
        meta = report.metadata
        assert meta["npclassifier_unique_smiles"] == 0 and meta["classyfire_unique_smiles"] == 0
        assert meta["npclassifier_driver_runs"] == 0 and meta["classyfire_requests_sent"] == 0
        assert meta["npclassifier_warnings"] == [] and meta["classyfire_warnings"] == []
        assert meta["structures_partial"] == 1

    def test_with_both_services_skipped_the_flag_passes_through_without_a_check(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_skipped"
        _write_partial_sample(sample_dir)
        report = ChemicalClassifier().process_sample(
            sample_dir, skip_npclassifier=True, skip_classyfire=True
        )
        by_id = {c.bgc_id: c for c in report.classifications}
        assert by_id["BGC_FLAGGED"].structure_completeness is not None  # Chemical Structure's, copied
        assert by_id["BGC_WHOLE"].structure_completeness is None and by_id["BGC_OLD"].structure_completeness is None
        assert all("withheld" not in c.metadata for c in report.classifications)  # nothing was going to be asked

    def test_a_service_answer_for_a_fragment_is_a_caller_error(self) -> None:
        from funsuite_bgc_np.consolidation.models import StructureCompleteness

        flag = StructureCompleteness.model_validate(_chemical_structure_flag())
        with pytest.raises(ValueError, match="partial structure"):
            ChemicalClassifier().classify_bgc(
                bgc_id="BGC_P", consensus_class="T1PKS", smiles=FRAGMENT_SMILES,
                npclassifier=_aspirin_result(smiles=FRAGMENT_SMILES), structure_completeness=flag,
            )

    def test_the_rest_of_the_record_is_unaffected_by_the_flag(self) -> None:
        """BGC-MAC reads the region GenBank file, not the SMILES: its values stay."""
        from funsuite_bgc_np.consolidation.models import StructureCompleteness

        flag = StructureCompleteness.model_validate(_chemical_structure_flag())
        record = ChemicalClassifier().classify_bgc(
            bgc_id="BGC_P", consensus_class="T1PKS", smiles=FRAGMENT_SMILES,
            bgc_mac_prediction="Polyketide", bgc_mac_probabilities={"Polyketide": 0.9},
            structure_completeness=flag, withheld={"npclassifier": "r", "classyfire": "r"},
        )
        assert record.bgc_mac_prediction == "Polyketide" and record.funsuite_rule_based_class == "Polyketide"
        assert record.predicted_structure_smiles == FRAGMENT_SMILES
        assert record.metadata["withheld"] == {"npclassifier": "r", "classyfire": "r"}
        assert record.metadata["provenance"]["classyfire"] == METHOD_NOT_COMPUTED


# ------------------------------------------------------------------ per-BGC service reasons (T141)


class TestPerBgcServiceReasons:
    """T141: why a record has no ClassyFire / NPClassifier answer is written into that record
    (``metadata.<service>_error``), in the way of ``chamois_error``; a withheld structure keeps its
    reason in ``metadata.withheld`` alone and a record the service answered has neither key."""

    @staticmethod
    def _write_sample(sample_dir: Path) -> None:
        structures_dir = sample_dir / "chemical_structure"
        structures_dir.mkdir(parents=True)
        (structures_dir / "chemical_structure.json").write_text(
            json.dumps(
                {
                    "sample_id": sample_dir.name,
                    "predictions": [
                        {"bgc_id": "BGC_OK", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN},
                        {"bgc_id": "BGC_500", "consensus_class": "NRPS", "predicted_structure_smiles": CYCLIC_DIPEPTIDE},
                        {"bgc_id": "BGC_MISS", "consensus_class": "Terpene", "predicted_structure_smiles": ETHANOL},
                        {"bgc_id": "BGC_NONE", "consensus_class": "T1PKS"},
                        {"bgc_id": "BGC_FRAG", "consensus_class": "T1PKS", "predicted_structure_smiles": FRAGMENT_SMILES},
                    ],
                }
            )
        )

    def _run(self, tmp_path: Path, **kwargs):
        sample_dir = tmp_path / "sample_reasons"
        self._write_sample(sample_dir)
        np_driver = ScriptedDriver({ASPIRIN: ASPIRIN_ANSWER, CYCLIC_DIPEPTIDE: UPSTREAM_ERROR, ETHANOL: UPSTREAM_ERROR})
        cf_transport = FakeCfTransport(
            {
                ("GET", MIRROR_ASPIRIN): [(200, ASPIRIN_ENTITY)],
                ("GET", MIRROR_PEPTIDE): [(200, mirror_miss(PEPTIDE_INCHIKEY))],
                ("GET", ORIGIN_PEPTIDE): [(404, ORIGIN_MISS)],
                ("POST", QUERIES_URL): [(500, {"status": 500, "error": "Internal Server Error"})],
                ("GET", MIRROR_ETHANOL): [(200, mirror_miss(ETHANOL_INCHIKEY))],
                ("GET", ORIGIN_ETHANOL): [(404, ORIGIN_MISS)],
            }
        )
        report = ChemicalClassifier().process_sample(
            sample_dir,
            npclassifier_driver=np_driver,
            classyfire_client=make_cf_client(tmp_path, cf_transport, max_retries=2),
            **kwargs,
        )
        return sample_dir, report

    def test_a_failed_lookup_is_recorded_on_its_bgc_with_the_warnings_own_text(self, tmp_path: Path) -> None:
        _, report = self._run(tmp_path)
        by_id = {c.bgc_id: c.metadata for c in report.classifications}
        cf_warning = {w["smiles"]: w for w in report.metadata["classyfire_warnings"]}
        np_warning = {w["smiles"]: w for w in report.metadata["npclassifier_warnings"]}

        # The submission failed with HTTP 500: the BGC says so, and keeps the status.
        meta = by_id["BGC_500"]
        assert meta["classyfire_error"] == cf_warning[CYCLIC_DIPEPTIDE]["message"]
        assert "HTTP 500" in meta["classyfire_error"] and meta["classyfire_http_status"] == 500
        assert meta["npclassifier_error"] == np_warning[CYCLIC_DIPEPTIDE]["message"]
        assert UPSTREAM_ERROR in meta["npclassifier_error"] and "npclassifier_http_status" not in meta  # no HTTP any more

        # After that failure ClassyFire stopped submitting: no entity, "not submitted", no HTTP status.
        meta = by_id["BGC_MISS"]
        assert meta["classyfire_error"] == cf_warning[ETHANOL]["message"] and "not submitted" in meta["classyfire_error"]
        assert "classyfire_http_status" not in meta  # the lookup had no HTTP failure to report
        assert UPSTREAM_ERROR in meta["npclassifier_error"]

    def test_an_answered_record_has_no_reason_and_the_other_cases_name_theirs(self, tmp_path: Path) -> None:
        _, report = self._run(tmp_path)
        by_id = {c.bgc_id: c.metadata for c in report.classifications}
        answered = by_id["BGC_OK"]
        # BGC-MAC was skipped by this run (`skip_bgc_mac=True`): its reason is the one `_error` key every record carries (T429).
        service_keys = lambda meta: [k for k in meta if (k.endswith("_error") or k.endswith("_http_status")) and k != "bgc_mac_error"]  # noqa: E731
        assert not service_keys(answered)
        assert "classyfire" in answered and "npclassifier" in answered

        none = by_id["BGC_NONE"]  # no SMILES: nothing to ask
        assert none["classyfire_error"] == none["npclassifier_error"] == "no predicted SMILES"
        assert "classyfire_http_status" not in none and "npclassifier_http_status" not in none

        # A fragment is withheld: its reason is metadata.withheld and is not repeated as an error.
        frag = by_id["BGC_FRAG"]
        assert set(frag["withheld"]) == {"classyfire", "npclassifier"}
        assert not service_keys(frag)

    def test_a_skipped_service_says_so_on_every_record(self, tmp_path: Path) -> None:
        _, report = self._run(tmp_path, skip_classyfire=True)
        by_id = {c.bgc_id: c.metadata for c in report.classifications}
        skipped = "skipped (--skip-classyfire, or classyfire.enabled: false in the config)"
        for bgc_id in ("BGC_OK", "BGC_500", "BGC_MISS", "BGC_NONE", "BGC_FRAG"):
            assert by_id[bgc_id]["classyfire_error"] == skipped, bgc_id
            assert "classyfire_http_status" not in by_id[bgc_id]
        assert "classyfire" not in by_id["BGC_OK"]
        # NPClassifier was not skipped: it keeps its own outcome for each record.
        assert "npclassifier_error" not in by_id["BGC_OK"]
        assert UPSTREAM_ERROR in by_id["BGC_500"]["npclassifier_error"]
        assert list(by_id["BGC_FRAG"]["withheld"]) == ["npclassifier"]  # only a service the run asked

    def test_the_reasons_are_in_the_written_json_and_the_tsv_is_unchanged(self, tmp_path: Path) -> None:
        sample_dir, _ = self._run(tmp_path)
        written = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text())
        record = next(c for c in written["classifications"] if c["bgc_id"] == "BGC_500")
        assert "HTTP 500" in record["metadata"]["classyfire_error"]
        assert record["metadata"]["classyfire_http_status"] == 500
        with open(sample_dir / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            columns = next(csv.reader(f, delimiter="\t"))
        assert not [c for c in columns if "error" in c or "http" in c]

    def test_classify_bgc_writes_a_reason_only_for_a_service_with_no_answer(self) -> None:
        classifier = ChemicalClassifier()
        record = classifier.classify_bgc(
            bgc_id="BGC_X", consensus_class="Other", smiles=ASPIRIN,
            npclassifier=_aspirin_result(), npclassifier_error="stale text",
            classyfire_error="ClassyFire gave no usable answer", classyfire_http_status=None,
        )
        assert "npclassifier_error" not in record.metadata and "npclassifier_http_status" not in record.metadata
        assert record.metadata["classyfire_error"] == "ClassyFire gave no usable answer"
        assert "classyfire_http_status" not in record.metadata  # a failure without an HTTP status
        bare = classifier.classify_bgc(bgc_id="BGC_Y", consensus_class="Other", smiles=ASPIRIN)
        assert "classyfire_error" not in bare.metadata and "npclassifier_error" not in bare.metadata

    def test_service_miss_orders_its_cases_and_invents_nothing(self) -> None:
        from funsuite_bgc_np.chemical_classification import service_miss, warnings_by_smiles

        warnings = warnings_by_smiles(
            [{"smiles": f" {ASPIRIN} ", "message": " why ", "http_status": 503}, {"smiles": ETHANOL, "message": "no status", "http_status": None}]
        )

        def miss(smiles, **kw):
            args = {"service": "classyfire", "skipped": False, "withheld": False, "answered": False, "warnings_of": warnings}
            return service_miss(smiles, **{**args, **kw})

        assert miss(ASPIRIN) == ("why", 503) and miss(ETHANOL) == ("no status", None)
        assert miss(ASPIRIN, answered=True) == (None, None)
        assert miss(ASPIRIN, withheld=True) == (None, None)  # metadata.withheld holds it
        assert miss(ASPIRIN, skipped=True, withheld=True)[0].startswith("skipped (--skip-classyfire")
        assert miss(None) == miss("  ") == ("no predicted SMILES", None)
        assert miss(CYCLIC_DIPEPTIDE) == (None, None)  # no warning, no answer: no reason is made up
        assert miss(ASPIRIN, warnings_of={}) == (None, None)


# ------------------------------------------------------------------ MIBiG hit class (T106)

ANTISMASH_FIXTURES = Path(__file__).parent / "fixtures" / "antismash"
MIBIG_FIXTURES = Path(__file__).parent / "fixtures" / "mibig"

#: Layout of FunBGCeX's ``allBGCs.csv`` (``BGCeXtractorMain``; see ``tests/test_funbgcex.py``): its
#: "Similar BGC" columns name an entry of the FunBGCs database, not a MIBiG hit (T134).
FUNBGCEX_HEADER = (
    ",Fungus,BGC no.,Scaffold,Start position,End position,Locus tag start,Locus tag end,"
    "Number of genes,Core enzymes,Duplicated fungal proteins,Duplicated human homologues,"
    "Similar BGC,Similarity score,Metabolite from similar BGC,Pfam domains\n"
)
FUNBGCEX_ROW = (
    "0,Aspergillus fumigatus Af293,1,NC_007194.1,1000,9000,AFUA_1G00100,AFUA_1G00140,5,"
    'PKS,none,none,FBGC00287,80,fumagillin/pseurotin,"[AFUA_1G00100: KAsynt, ketoacyl-synt]"\n'
)

#: Every ``cluster_type`` of the real ``clusters.txt`` excerpt: the strings KnownClusterBlast writes.
REAL_CLUSTER_TYPES = sorted(
    {ref.cluster_type for ref in parse_mibig_clusters_txt(MIBIG_FIXTURES / "clusters.txt").values()}
)


class TestMibigClassOfHit:
    def test_the_real_vocabulary_is_a_biosynthetic_one(self) -> None:
        # Guards the fixture: these are MIBiG biosynthetic classes, not ChemOnt/NPClassifier ones.
        assert REAL_CLUSTER_TYPES == ["NRPS:Type I", "PKS", "other:other", "terpene"]

    @pytest.mark.parametrize("cluster_type", REAL_CLUSTER_TYPES)
    def test_cluster_type_is_copied_unchanged(self, cluster_type: str) -> None:
        hit = {"accession": "BGC0000001.5", "cluster_type": cluster_type}
        assert mibig_class_of_hit(hit) == (cluster_type, None)
        record = ChemicalClassifier().classify_bgc(bgc_id="BGC_X", consensus_class="NRPS", mibig_hit=hit)
        assert record.mibig_chemical_class == cluster_type
        assert "mibig_chemical_class_reason" not in record.metadata

    def test_keys_no_producer_writes_are_not_read(self) -> None:
        # Before T106 the class came from these two keys, which no producer writes.
        hit = {
            "accession": "BGC0000001.5",
            "method": "upstream:antiSMASH@8.0.4",
            "product_class": "Polyketide",
            "class": "NRP",
        }
        cls, reason = mibig_class_of_hit(hit)
        assert cls is None
        assert reason == (
            "the MIBiG hit BGC0000001.5 (upstream:antiSMASH@8.0.4) carries no cluster_type; "
            "no class is inferred from its accession or description"
        )

    @pytest.mark.parametrize("cluster_type", ["", "  ", 3, ["PKS"]])
    def test_a_cluster_type_that_is_not_a_string_is_no_class(self, cluster_type: object) -> None:
        cls, reason = mibig_class_of_hit({"accession": "BGC0000001.5", "cluster_type": cluster_type})
        assert cls is None
        assert f"cluster_type {cluster_type!r}, not a non-empty string" in reason

    def test_no_hit_and_an_unread_hit_say_why(self) -> None:
        assert mibig_class_of_hit(None) == (None, "no MIBiG hit")
        assert mibig_class_of_hit({}) == (None, "no MIBiG hit")
        assert mibig_class_of_hit(None, unread="MIBiG hit not read: x") == (None, "MIBiG hit not read: x")
        # An unreadable hit is never masked by a class the record happens to carry.
        assert mibig_class_of_hit({"cluster_type": "PKS"}, unread="MIBiG hit not read: x") == (
            None,
            "MIBiG hit not read: x",
        )


class TestMibigClassNeedsAHitThatMayNameTheBgc:
    """T503 (board decision 56): a MIBiG hit propagates a class only when the consolidation's rule lets it name the BGC."""

    REFUSED = {
        "accession": "BGC0002162.3",
        "description": "sesterfisherol",
        "cluster_type": "terpene",
        "label_eligible": False,
        "label_reason": "weak_small_reference",
        "label_failed": ["reference_below_min_genes", "query_coverage_below_min"],
    }

    def test_a_hit_that_may_not_name_the_bgc_gives_no_class_and_says_why(self) -> None:
        cls, reason = mibig_class_of_hit(self.REFUSED)
        assert cls is None
        assert reason.startswith("the MIBiG top hit BGC0002162.3 (sesterfisherol) may not name this BGC (weak_small_reference: ")
        assert "(reference_below_min_genes)" in reason and "(query_coverage_below_min)" in reason
        assert reason.endswith("it is kept as evidence and gives no class (board decision 56)")
        assert "terpene" not in reason  # the class of a hit that names nothing is not even quoted

    @pytest.mark.parametrize("label", [True, "borderline"])
    def test_a_hit_that_may_name_the_bgc_gives_its_class(self, label: object) -> None:
        hit = {**self.REFUSED, "label_eligible": label, "label_reason": "eligible", "label_failed": []}
        assert mibig_class_of_hit(hit) == ("terpene", None)

    @pytest.mark.parametrize("label", [None, "absent"])
    def test_a_hit_that_records_no_eligibility_keeps_its_class_nothing_is_inferred(self, label: object) -> None:
        hit = {k: v for k, v in self.REFUSED.items() if not k.startswith("label_")}
        if label is None:
            hit["label_eligible"] = None  # judged, and the rule could not assess it
        assert mibig_class_of_hit(hit) == ("terpene", None)

    def test_the_unread_reason_and_a_missing_hit_still_come_first(self) -> None:
        assert mibig_class_of_hit(self.REFUSED, unread="MIBiG hit not read: x") == (None, "MIBiG hit not read: x")
        assert mibig_class_of_hit(None) == (None, "no MIBiG hit")

    def test_the_record_and_the_tsv_carry_the_reason_and_no_class(self) -> None:
        record = ChemicalClassifier().classify_bgc(bgc_id="BGC_044", consensus_class="NRPS", mibig_hit=self.REFUSED)
        assert record.mibig_chemical_class is None
        assert record.metadata["mibig_chemical_class_reason"].startswith("the MIBiG top hit BGC0002162.3 (sesterfisherol) may not name")

    def test_both_input_paths_give_no_class_for_the_refused_hit_and_the_class_for_the_others(
        self, tmp_path: Path, producer_bgcs: dict[str, RawBGC]
    ) -> None:
        sample_dir, ids = _producer_sample(tmp_path, producer_bgcs)
        path = sample_dir / "consolidated" / "fungi_bgc_consolidated.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        for bgc in report["bgcs"]:
            if bgc["consolidated_id"] == ids["antismash"]:
                bgc["mibig_top_hit"].update({k: v for k, v in self.REFUSED.items() if k.startswith("label_")})
        path.write_text(json.dumps(report), encoding="utf-8")
        expected = {ids["antismash"]: None, ids["diamond"]: "terpene", ids["funbgcex"]: None, ids["funbgcex_searched"]: "terpene"}

        chemical_structure_report = _offline_chemical_classification(sample_dir)  # the hits are joined from BGC Mining's report by id
        assert {c.bgc_id: c.mibig_chemical_class for c in chemical_structure_report.classifications} == expected
        (sample_dir / "chemical_structure" / "chemical_structure.json").unlink()
        bgc_mining_report = _offline_chemical_classification(sample_dir)  # the record's own hit
        assert {c.bgc_id: c.mibig_chemical_class for c in bgc_mining_report.classifications} == expected
        for result in (chemical_structure_report, bgc_mining_report):
            by_id = {c.bgc_id: c for c in result.classifications}
            assert "may not name this BGC" in by_id[ids["antismash"]].metadata["mibig_chemical_class_reason"]
            assert result.metadata["mibig_chemical_class_classified"] == 2
        with open(sample_dir / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            rows = {r["bgc_id"]: r for r in csv.DictReader(f, delimiter="\t")}
        assert rows[ids["antismash"]]["mibig_chemical_class"] == "N/A" and rows[ids["diamond"]]["mibig_chemical_class"] == "terpene"


@pytest.fixture(scope="module")
def producer_bgcs(tmp_path_factory: pytest.TempPathFactory) -> dict[str, RawBGC]:
    """One ``RawBGC`` per real producer of a MIBiG hit, each on its own scaffold.

    * ``antismash``: ``parsers/antismash.py`` on the real antiSMASH 8.0.4 JSON of the gliotoxin
      region; its KnownClusterBlast top hit, ``method: upstream:antiSMASH@8.0.4``.
    * ``diamond``: the entry ``mibig_blast.py`` writes into its summary for the real DIAMOND rows
      of the same region (``kcb_hit_record``, ``method: upstream:antismash-kcb-algorithm@8.0.4``).
    * ``funbgcex``: ``parsers/funbgcex.py`` on an ``allBGCs.csv`` row with a "Similar BGC": a
      FunBGCs-database entry that the parser keeps in ``funbgcs_similar_bgc``, so the BGC has no
      MIBiG hit (T134).
    * ``funbgcex_searched``: the same BGC once the MIBiG search ranked it; the ranking is set the
      way ``annotate_raw_bgcs_with_mibig`` sets it (``mibig_top_hit``), and its FunBGCs entry stays.
    """
    antismash = AntiSMASHParser().parse(ANTISMASH_FIXTURES, "fixture")[0]
    queries = extract_bgc_cds_proteins("gliotoxin", antismash)
    ranked = score_knownclusterblast_hits(
        parse_blast_tabular(MIBIG_FIXTURES / "gliotoxin_region_diamond.m8"),
        parse_mibig_clusters_txt(MIBIG_FIXTURES / "clusters.txt"),
        {qid: len(seq) for qid, seq in queries},
        {"gliotoxin": set(antismash.core_genes)},
        data_version="4.0",
    )["gliotoxin"]
    diamond = antismash.model_copy(
        update={"original_id": "region001_diamond", "scaffold": "scaffold_diamond", "mibig_top_hit": ranked[0]}
    )
    funbgcex_dir = tmp_path_factory.mktemp("funbgcex")
    (funbgcex_dir / "allBGCs.csv").write_text(FUNBGCEX_HEADER + FUNBGCEX_ROW, encoding="utf-8")
    (funbgcex_dir / FUNBGCEX_MANIFEST_NAME).write_text(json.dumps({"version": "1.0.1"}), encoding="utf-8")
    funbgcex = FunBGCeXParser().parse(funbgcex_dir, "genome")[0]
    searched = funbgcex.model_copy(
        update={"original_id": "2", "scaffold": "scaffold_funbgcex_searched", "mibig_top_hit": ranked[0]}
    )
    return {"antismash": antismash, "diamond": diamond, "funbgcex": funbgcex, "funbgcex_searched": searched}


def _producer_sample(tmp_path: Path, producer_bgcs: dict[str, RawBGC]) -> tuple[Path, dict[str, str]]:
    """A sample whose BGC Mining report holds the three producers' BGCs (through the real merger) and
    whose Chemical Structure report names them by id; returns it with ``{producer: consolidated_id}``."""
    merged = ConsensusMerger().merge(list(producer_bgcs.values()))
    scaffold_of = {name: raw.scaffold for name, raw in producer_bgcs.items()}
    ids = {name: next(b.consolidated_id for b in merged if b.scaffold == scaffold) for name, scaffold in scaffold_of.items()}
    sample_dir = tmp_path / "sample"
    for sub in ("chemical_structure", "consolidated"):
        (sample_dir / sub).mkdir(parents=True)
    (sample_dir / "consolidated" / "fungi_bgc_consolidated.json").write_text(
        json.dumps({"sample_id": "sample", "bgcs": [b.model_dump(mode="json") for b in merged]}), encoding="utf-8"
    )
    (sample_dir / "chemical_structure" / "chemical_structure.json").write_text(
        json.dumps({"predictions": [{"bgc_id": b.consolidated_id, "consensus_class": b.consensus_class} for b in merged]}),
        encoding="utf-8",
    )
    return sample_dir, ids


def _offline_chemical_classification(sample_dir: Path) -> ChemicalClassificationReport:
    return ChemicalClassifier().process_sample(
        sample_dir, skip_npclassifier=True, skip_classyfire=True
    )


class TestMibigClassFromRealProducers:
    """The hit each real producer writes reaches ``mibig_chemical_class`` (T106)."""

    def test_the_producers_write_cluster_type_and_no_other_class_key(self, producer_bgcs: dict[str, RawBGC]) -> None:
        expected = json.loads((MIBIG_FIXTURES / "gliotoxin_region_antismash_kcb.json").read_text(encoding="utf-8"))
        top_type = expected["ranking"][0]["cluster_type"]
        assert top_type == "terpene"
        assert producer_bgcs["antismash"].mibig_top_hit["cluster_type"] == top_type
        assert producer_bgcs["diamond"].mibig_top_hit["cluster_type"] == top_type
        assert producer_bgcs["funbgcex_searched"].mibig_top_hit["cluster_type"] == top_type
        # FunBGCeX's own entry is not a MIBiG hit: no `mibig_top_hit`, and no class in the entry.
        assert producer_bgcs["funbgcex"].mibig_top_hit is None
        assert "cluster_type" not in producer_bgcs["funbgcex"].funbgcs_similar_bgc.model_dump()
        for raw in producer_bgcs.values():
            assert not {"product_class", "class"} & set(raw.mibig_top_hit or {})

    def test_both_input_paths_give_the_class_of_the_hits_and_null_without_a_mibig_hit(
        self, tmp_path: Path, producer_bgcs: dict[str, RawBGC]
    ) -> None:
        sample_dir, ids = _producer_sample(tmp_path, producer_bgcs)
        expected = {
            ids["antismash"]: "terpene",
            ids["diamond"]: "terpene",
            ids["funbgcex"]: None,
            ids["funbgcex_searched"]: "terpene",  # ranked by the MIBiG search (T134): it has a class now
        }

        # Chemical Structure input: the hits are joined from the BGC Mining report by id.
        chemical_structure_report = _offline_chemical_classification(sample_dir)
        assert {c.bgc_id: c.mibig_chemical_class for c in chemical_structure_report.classifications} == expected
        # Consolidated input: the same values from the record itself.
        (sample_dir / "chemical_structure" / "chemical_structure.json").unlink()
        bgc_mining_report = _offline_chemical_classification(sample_dir)
        assert {c.bgc_id: c.mibig_chemical_class for c in bgc_mining_report.classifications} == expected

        for report in (chemical_structure_report, bgc_mining_report):
            assert report.metadata["mibig_chemical_class_classified"] == 3
            assert report.metadata["mibig_chemical_class_warnings"] == []
            by_id = {c.bgc_id: c for c in report.classifications}
            assert "mibig_chemical_class_reason" not in by_id[ids["antismash"]].metadata
            assert "mibig_chemical_class_reason" not in by_id[ids["funbgcex_searched"]].metadata
            # Honest null: MIBiG ranked nothing for it (FunBGCeX's FunBGCs entry is not a MIBiG
            # hit), and no class is inferred from that entry.
            assert by_id[ids["funbgcex"]].metadata["mibig_chemical_class_reason"] == "no MIBiG hit"

        written = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text())
        assert {c["bgc_id"]: c["mibig_chemical_class"] for c in written["classifications"]} == expected
        with open(sample_dir / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            rows = {r["bgc_id"]: r for r in csv.DictReader(f, delimiter="\t")}
        assert rows[ids["diamond"]]["mibig_chemical_class"] == "terpene"
        assert rows[ids["funbgcex"]]["mibig_chemical_class"] == "N/A"

    def test_a_chemical_structure_input_without_a_usable_bgc_mining_report_says_why(
        self, tmp_path: Path, producer_bgcs: dict[str, RawBGC]
    ) -> None:
        sample_dir, ids = _producer_sample(tmp_path, producer_bgcs)
        bgc_mining = sample_dir / "consolidated" / "fungi_bgc_consolidated.json"
        report_path = "consolidated/fungi_bgc_consolidated.json"

        def reasons() -> dict[str, str | None]:
            report = _offline_chemical_classification(sample_dir)
            assert all(c.mibig_chemical_class is None for c in report.classifications)
            assert report.metadata["mibig_chemical_class_classified"] == 0
            warnings = report.metadata["mibig_chemical_class_warnings"]
            assert [(w["stage"], w["bgc_id"]) for w in warnings] == [
                ("mibig-class", c.bgc_id) for c in report.classifications
            ]
            # The record says the same as the report, and it is never a bare null.
            assert [w["message"] for w in warnings] == [
                c.metadata["mibig_chemical_class_reason"] for c in report.classifications
            ]
            return {w["bgc_id"]: w["message"] for w in warnings}

        # A report that holds no entry for the BGC.
        bgc_mining.write_text(json.dumps({"sample_id": "sample", "bgcs": []}), encoding="utf-8")
        assert set(reasons().values()) == {f"MIBiG hit not read: no consolidated record for it in {report_path}"}
        # A report that is not JSON.
        bgc_mining.write_text("{not json", encoding="utf-8")
        assert all(
            msg.startswith(f"MIBiG hit not read: no consolidated record ({report_path} is not readable: ")
            for msg in reasons().values()
        )
        # A report that is absent.
        bgc_mining.unlink()
        assert set(reasons().values()) == {
            f"MIBiG hit not read: no consolidated record ({report_path} not found)"
        }
        assert ids  # the three BGCs were classified in each case

    def test_a_report_written_before_t134_names_the_funbgcs_entry_it_holds_in_mibig_top_hit(
        self, tmp_path: Path
    ) -> None:
        """Old BGC Mining reports store FunBGCeX's `FBGC#####` as `mibig_top_hit`: read as written, it
        yields no class, and the reason says what the entry is instead of calling it a MIBiG hit."""
        sample_dir = tmp_path / "sample"
        for sub in ("chemical_structure", "consolidated"):
            (sample_dir / sub).mkdir(parents=True)
        (sample_dir / "chemical_structure" / "chemical_structure.json").write_text(
            json.dumps({"predictions": [{"bgc_id": "BGC_A", "consensus_class": "NRPS"}]}), encoding="utf-8"
        )
        old_hit = {
            "accession": "FBGC00058",
            "description": "gliotoxin",
            "similarity": 80.0,
            "method": "upstream:funbgcex@1.0.1",
        }
        (sample_dir / "consolidated" / "fungi_bgc_consolidated.json").write_text(
            json.dumps({"bgcs": [{"consolidated_id": "BGC_A", "mibig_top_hit": old_hit}]}), encoding="utf-8"
        )
        report = _offline_chemical_classification(sample_dir)
        record = report.classifications[0]
        assert record.mibig_chemical_class is None
        reason = record.metadata["mibig_chemical_class_reason"]
        assert reason == (
            "the entry FBGC00058 (upstream:funbgcex@1.0.1) in mibig_top_hit is a FunBGCs-database entry "
            "(FunBGCeX's Similar BGC, stored there by a report written before T134), not a MIBiG hit; "
            "no class is inferred from it"
        )
        assert "the MIBiG hit" not in reason
        assert mibig_class_of_hit(old_hit) == (None, reason)

    def test_a_bgc_mining_hit_that_is_not_an_object_is_reported_not_crashed_on(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample"
        for sub in ("chemical_structure", "consolidated"):
            (sample_dir / sub).mkdir(parents=True)
        (sample_dir / "chemical_structure" / "chemical_structure.json").write_text(
            json.dumps({"predictions": [{"bgc_id": "BGC_A", "consensus_class": "NRPS"}]}), encoding="utf-8"
        )
        (sample_dir / "consolidated" / "fungi_bgc_consolidated.json").write_text(
            json.dumps({"bgcs": [{"consolidated_id": "BGC_A", "mibig_top_hit": ["BGC0000001.5"]}]}), encoding="utf-8"
        )
        record = _offline_chemical_classification(sample_dir).classifications[0]
        assert record.mibig_chemical_class is None
        assert record.metadata["mibig_chemical_class_reason"] == (
            "MIBiG hit not read: its mibig_top_hit in consolidated/fungi_bgc_consolidated.json is not an object"
        )



class TestChemicalClassificationLogsEachLineOnce:
    """T119 (35): the Chemical Classification logger writes a record once to the terminal and once to the run's log
    file, whatever the root logger holds (PIKAChU installs a handler there) and however many times
    `process_sample` ran in the process (each call used to add another file handler)."""

    @staticmethod
    def _sample(tmp_path: Path) -> Path:
        sample_dir = tmp_path / "sample"
        (sample_dir / "chemical_structure").mkdir(parents=True)
        (sample_dir / "chemical_structure" / "chemical_structure.json").write_text(
            json.dumps({"predictions": [{"bgc_id": "BGC_A", "consensus_class": "NRPS"}]}), encoding="utf-8"
        )
        return sample_dir

    def test_the_file_and_the_terminal_get_each_record_once(self, tmp_path: Path) -> None:
        from funsuite_bgc_np import chemical_classification

        start = "Executing Chemical Classification"
        sample_dir = self._sample(tmp_path)
        first, second = tmp_path / "logs" / "first.log", tmp_path / "logs" / "second.log"
        root_output = io.StringIO()
        root_handler = logging.StreamHandler(root_output)
        logging.getLogger().addHandler(root_handler)
        log = logging.getLogger("funsuite.chemical_classification")
        terminals: list[io.StringIO] = []
        try:
            for log_file in (first, first, second):
                chemical_classification.setup_logger(log_file)
                (terminal,) = [h for h in log.handlers if type(h) is logging.StreamHandler]
                terminal.setStream(buffer := io.StringIO())
                terminals.append(buffer)
                ChemicalClassifier().process_sample(
                    sample_dir, skip_npclassifier=True, skip_classyfire=True, log_file=log_file
                )
        finally:
            logging.getLogger().removeHandler(root_handler)
            chemical_classification.setup_logger(None)
        assert log.propagate is False and root_output.getvalue() == ""
        # One run, one line on the terminal, in Chemical Classification's format.
        for buffer in terminals:
            lines = [line for line in buffer.getvalue().splitlines() if start in line]
            assert len(lines) == 1 and "[INFO] [Chemical Classification]" in lines[0]
        # Two runs into `first` wrote it twice (once per run, not once per call of setup_logger), and
        # `second` holds its own run only.
        assert first.read_text(encoding="utf-8").count(start) == 2
        assert second.read_text(encoding="utf-8").count(start) == 1


# ------------------------------------------------- the Chemical Structure structure route in Chemical Classification (T230)

ROUTES_OF_CHEMICAL_STRUCTURE = ("A_ASSEMBLE", "A_PARTIAL", "B_HOMOLOGY", "B_CLASS", "REVIEW", "SKIP")
#: What Chemical Classification writes for a route that holds no structure (the T113 pattern, the route as the reason).
ROUTE_NOTHING = "route {}: no structure is predicted for this route"
OLD_TSV_COLUMNS = [
    "bgc_id", "predicted_structure_smiles", "classyfire_kingdom", "classyfire_superclass", "classyfire_class",
    "classyfire_subclass", "npclassifier_pathway", "npclassifier_superclass", "npclassifier_class",
    "mibig_chemical_class", "funsuite_rule_based_class", "scaffold_family", "confidence", "bgc_mac_prediction",
    "bgc_mac_probabilities", "chamois_classes", "method", "structure_completeness",
]  # fmt: skip


def _route_reasons(route: str) -> list[dict]:
    """Two reasons, the first a fact about the locus and the second the class line that ends in the route: Chemical Classification carries the second (T240)."""
    return [
        {"code": "tailoring_not_modelled", "gate": None, "core": None, "message": f"tailoring is not modelled ({route})"},
        {"code": "class_route", "gate": None, "core": "g1", "message": f"antiSMASH X -> CLASS: {route}"},
    ]


def _routed(bgc_id: str, route: str | None, smiles: str | None = None, consensus: str = "NRPS", **extra) -> dict:
    """A record of a Chemical Structure report written since T233 (route, source, reasons); ``route=None``: one written before."""
    record: dict = {"bgc_id": bgc_id, "consensus_class": consensus, "predicted_structure_smiles": smiles}
    if route is not None:
        record.update(
            structure_route=route,
            structure_source="assembled" if smiles else "none",
            route_reasons=_route_reasons(route),
            mixed_locus=False,
            tractability_tier="Tier A" if route in ("A_ASSEMBLE", "A_PARTIAL") else "Bypassed",
        )
    record.update(extra)
    return record


def _mixed_locus_record() -> dict:
    """A Chemical Structure record as the author's demo BGC_007 has it: two NRPS cores (A_ASSEMBLE) listed before a terpene synthase, so the
    locus is B_CLASS and the first entries of ``route_reasons`` are the NRPS facts and the NRPS class line (T240)."""
    nrps = [
        {"code": "integrity_not_assessed", "gate": "G2", "core": None, "message": "catalytic integrity of the NRPS domains is not assessed"},
        {"code": "class_route", "gate": None, "core": "N1", "message": "antiSMASH NRPS -> NRPS_MODULAR: A_ASSEMBLE"},
    ]
    terpene = [{"code": "class_route", "gate": None, "core": "T1", "message": "antiSMASH terpene -> TERPENE_SYNTHASE: B_CLASS"}]
    cores = [
        {"locus_tag": "N1", "structure_route": "A_ASSEMBLE", "route_reasons": nrps},
        {"locus_tag": "T1", "structure_route": "B_CLASS", "route_reasons": terpene},
    ]
    return _routed("BGC_MIXED", "B_CLASS", consensus="Terpene", route_reasons=[*nrps, *terpene], cores=cores, mixed_locus=True)


def _write_routed_sample(sample_dir: Path, records: list[dict]) -> Path:
    structures_dir = sample_dir / "chemical_structure"
    structures_dir.mkdir(parents=True, exist_ok=True)
    path = structures_dir / "chemical_structure.json"
    path.write_text(json.dumps({"sample_id": sample_dir.name, "predictions": records}))
    return path


def _six_routes() -> list[dict]:
    return [
        _routed("BGC_A_ASSEMBLE", "A_ASSEMBLE", ASPIRIN),
        *(_routed(f"BGC_{route}", route, consensus="T1PKS") for route in ROUTES_OF_CHEMICAL_STRUCTURE[1:]),
    ]


def _classify_routed(tmp_path: Path, records: list[dict], **kwargs):
    sample_dir = tmp_path / "sample_routed"
    _write_routed_sample(sample_dir, records)
    np_driver = ScriptedDriver({ASPIRIN: ASPIRIN_ANSWER})  # any other SMILES: KeyError
    cf_transport = FakeCfTransport({("GET", MIRROR_ASPIRIN): [(200, ASPIRIN_ENTITY)]})  # any other: AssertionError
    report = ChemicalClassifier().process_sample(
        sample_dir,
        npclassifier_driver=np_driver,
        classyfire_client=make_cf_client(tmp_path, cf_transport),
        **kwargs,
    )
    return sample_dir, report, np_driver, cf_transport


class TestStructureRouteInChemicalClassification:
    """T230, decisions D1 and D14: the record carries the Chemical Structure route and says why a compound-level value is absent."""

    def test_each_record_carries_the_route_its_source_and_the_reason_that_decided_it_in_its_chemical_structure_record(self, tmp_path: Path) -> None:
        _, report, _, _ = _classify_routed(tmp_path, _six_routes())
        by_id = {c.bgc_id: c for c in report.classifications}
        for route in ROUTES_OF_CHEMICAL_STRUCTURE:
            record = by_id[f"BGC_{route}"]
            assert record.structure_route == route
            assert record.structure_source == ("assembled" if route == "A_ASSEMBLE" else "none")
            assert record.structure_route_reason is not None
            assert record.structure_route_reason.model_dump() == _route_reasons(route)[1]  # the class line, unchanged: the first is a fact (T240)
        assert report.metadata["route_counts"] == dict.fromkeys(ROUTES_OF_CHEMICAL_STRUCTURE, 1)

    def test_a_mixed_locus_carries_the_class_line_of_its_route_not_the_first_core_s(self, tmp_path: Path) -> None:
        _, report, _, _ = _classify_routed(tmp_path, [_mixed_locus_record()])
        (record,) = report.classifications
        assert record.structure_route == "B_CLASS"
        assert record.structure_route_reason is not None
        # not integrity_not_assessed, not the NRPS core's line (it ends in A_ASSEMBLE): the terpene synthase's, which ends in B_CLASS
        assert (record.structure_route_reason.code, record.structure_route_reason.core) == ("class_route", "T1")

    def test_a_route_with_no_structure_says_so_for_both_services_and_only_there(self, tmp_path: Path) -> None:
        _, report, np_driver, cf_transport = _classify_routed(tmp_path, _six_routes())
        # the one whole structure is the only thing either service is asked
        assert np_driver.calls == [[ASPIRIN]] and cf_transport.urls() == [MIRROR_ASPIRIN]
        by_id = {c.bgc_id: c for c in report.classifications}
        assembled = by_id["BGC_A_ASSEMBLE"]
        _assert_aspirin_taxonomy(assembled)
        _assert_aspirin_chemont(assembled)
        assert "withheld" not in assembled.metadata
        for route in ROUTES_OF_CHEMICAL_STRUCTURE[1:]:
            record = by_id[f"BGC_{route}"]
            _assert_no_npclassifier(record)
            _assert_no_classyfire(record)
            assert record.predicted_structure_smiles is None
            reason = ROUTE_NOTHING.format(route)
            assert record.metadata["withheld"] == {"npclassifier": reason, "classyfire": reason}
            # the T141 contract: a withheld value keeps its reason in `withheld` alone
            assert not {"npclassifier_error", "classyfire_error"} & set(record.metadata)
        meta = report.metadata
        assert meta["route_withheld"] == {"npclassifier": 5, "classyfire": 5}
        # the older counters keep their meaning (a wildcard atom): the CLI and the web runner print them as such
        assert meta["npclassifier_withheld"] == 0 and meta["classyfire_withheld"] == 0 and meta["structures_partial"] == 0
        assert meta["npclassifier_unique_smiles"] == 1 and meta["npclassifier_warnings"] == [] and meta["classyfire_warnings"] == []

    def test_only_the_services_the_run_asked_for_are_named(self, tmp_path: Path) -> None:
        _, report, _, _ = _classify_routed(tmp_path, _six_routes(), skip_classyfire=True)
        record = next(c for c in report.classifications if c.bgc_id == "BGC_SKIP")
        assert record.metadata["withheld"] == {"npclassifier": ROUTE_NOTHING.format("SKIP")}
        assert record.metadata["classyfire_error"].startswith("skipped (--skip-classyfire")  # as before: skipped comes first
        assert report.metadata["route_withheld"] == {"npclassifier": 5, "classyfire": 0}

    def test_the_tsv_appends_the_route_and_the_source_after_the_columns_of_earlier_versions(self, tmp_path: Path) -> None:
        sample_dir, _, _, _ = _classify_routed(tmp_path, _six_routes())
        with open(sample_dir / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f, delimiter="\t")
            rows = {r["bgc_id"]: r for r in reader}
            # BGC-MAC's secondary-opinion columns (decision 55, T455) come after the route and the source, and ClassyFire's match (T462) is the last
            # column; BGC-MAC's are N/A for a run that did not ask for it.
            assert reader.fieldnames == [
                *OLD_TSV_COLUMNS, "structure_route", "structure_source", "bgc_mac_top_probability", "bgc_mac_role", "classyfire_matched_on",
                "kcb_cluster_type", "curated_class_set", "class_disagreement", "wildcard_status", "structure_scope", "structure_gene_scope",
            ]
        assert {(r["bgc_mac_top_probability"], r["bgc_mac_role"]) for r in rows.values()} == {("N/A", "N/A")}
        assert {bgc: (r["structure_route"], r["structure_source"]) for bgc, r in rows.items()} == {
            "BGC_A_ASSEMBLE": ("A_ASSEMBLE", "assembled"),
            **{f"BGC_{route}": (route, "none") for route in ROUTES_OF_CHEMICAL_STRUCTURE[1:]},
        }
        assert rows["BGC_B_CLASS"]["npclassifier_class"] == "N/A" and rows["BGC_B_CLASS"]["predicted_structure_smiles"] == "N/A"

    def test_an_older_chemical_structure_report_gives_null_and_nothing_withheld_and_loads_as_before(self, tmp_path: Path) -> None:
        records = [_routed("BGC_WHOLE", None, ASPIRIN), _routed("BGC_NONE", None, None, consensus="T1PKS")]
        sample_dir, report, np_driver, _ = _classify_routed(tmp_path, records)
        whole, none = report.classifications
        for record in (whole, none):
            assert record.structure_route is None and record.structure_source is None and record.structure_route_reason is None
        assert "withheld" not in whole.metadata and "withheld" not in none.metadata  # no route, no invented reason
        _assert_aspirin_taxonomy(whole)
        # the reason an older report always had for a record with no SMILES is unchanged
        assert none.metadata["npclassifier_error"] == "no predicted SMILES"
        assert none.metadata["classyfire_error"] == "no predicted SMILES"
        assert report.metadata["route_counts"] == {"not_recorded": 2}
        assert report.metadata["route_withheld"] == {"npclassifier": 0, "classyfire": 0}
        with open(sample_dir / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        assert {(r["structure_route"], r["structure_source"]) for r in rows} == {("N/A", "N/A")}
        # the JSON round-trips through the contract with the three fields null
        saved = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text())
        assert ChemicalClassification.model_validate(saved["classifications"][1]).structure_route is None
        assert np_driver.calls == [[ASPIRIN]]

    def test_the_route_adds_and_removes_nothing_that_is_scored(self, tmp_path: Path) -> None:
        """A SMILES is scored by the SMILES rule alone: a record on a route that should hold none still has it scored,
        and an A_ASSEMBLE locus whose assembly failed gives the per-service reason, not the route's."""
        records = [
            _routed("BGC_ODD", "B_CLASS", ASPIRIN),  # inconsistent report: a SMILES on a route without one
            _routed("BGC_FAILED", "A_ASSEMBLE", None),
            _routed("BGC_FRAGMENT", "A_ASSEMBLE", FRAGMENT_SMILES, structure_completeness=_chemical_structure_flag()),
        ]
        _, report, np_driver, _ = _classify_routed(tmp_path, records)
        odd, failed, fragment = report.classifications
        _assert_aspirin_taxonomy(odd)
        assert "withheld" not in odd.metadata and odd.structure_route == "B_CLASS"
        assert "withheld" not in failed.metadata  # route A_ASSEMBLE does not explain a missing SMILES
        assert failed.metadata["npclassifier_error"] == "no predicted SMILES"
        # a partial structure keeps its own reason (T113), and is counted by the older counters only
        assert fragment.metadata["withheld"]["npclassifier"].startswith("incomplete structure")
        assert report.metadata["npclassifier_withheld"] == 1 and report.metadata["route_withheld"] == {"npclassifier": 0, "classyfire": 0}
        assert np_driver.calls == [[ASPIRIN]]

    def test_hint_smiles_and_alternatives_are_never_offered_to_a_service(self, tmp_path: Path) -> None:
        records = [
            _routed(
                "BGC_ALT", "A_ASSEMBLE", ASPIRIN,
                structure_alternatives=[{"rank": 2, "smiles": CYCLIC_DIPEPTIDE}],
                hint_smiles=[{"smiles": ETHANOL, "region": "region001"}],
            ),
            _routed("BGC_HINT", "B_HOMOLOGY", None, hint_smiles=[{"smiles": ETHANOL, "region": "region002"}]),
        ]  # fmt: skip
        _, report, np_driver, cf_transport = _classify_routed(tmp_path, records)
        assert np_driver.calls == [[ASPIRIN]] and cf_transport.urls() == [MIRROR_ASPIRIN]
        assert report.classifications[1].predicted_structure_smiles is None

    def test_a_bgc_mining_report_with_structures_carries_the_route_of_its_structure_prediction(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_bgc_mining"
        (sample_dir / "consolidated").mkdir(parents=True)
        bgc = {
            "consolidated_id": "BGC_001", "consensus_class": "Terpene",
            "structure_prediction": {
                "predicted_structure_smiles": None, "structure_route": "B_CLASS", "structure_source": "none",
                "route_reasons": _route_reasons("B_CLASS"),
            },
        }  # fmt: skip
        (sample_dir / "consolidated" / "fungi_bgc_consolidated.json").write_text(json.dumps({"sample_id": "s", "bgcs": [bgc]}))
        report = ChemicalClassifier().process_sample(
            sample_dir, skip_npclassifier=True, skip_classyfire=True
        )
        (record,) = report.classifications
        assert (record.structure_route, record.structure_source) == ("B_CLASS", "none")
        assert record.structure_route_reason is not None and record.structure_route_reason.code == "class_route"  # not the fact before it (T240)
        assert "withheld" not in record.metadata  # both services skipped: nothing was going to be asked

    def test_classify_bgc_writes_the_three_fields_as_given(self) -> None:
        from funsuite_bgc_np.consolidation.models import RouteReason

        reason = RouteReason(code="no_core_enzyme", message="no routing tool named a core enzyme")
        record = ChemicalClassifier().classify_bgc(
            bgc_id="BGC_S", consensus_class="Other", structure_route="SKIP", structure_source="none",
            structure_route_reason=reason, withheld={"npclassifier": ROUTE_NOTHING.format("SKIP")},
        )  # fmt: skip
        assert (record.structure_route, record.structure_source, record.structure_route_reason) == ("SKIP", "none", reason)
        assert record.metadata["withheld"] == {"npclassifier": ROUTE_NOTHING.format("SKIP")}



class TestStructureScopeInChemicalClassification:
    """T454, board decision 56 Q9.2: the record carries the Chemical Structure record's `structure_scope` (a core scaffold) and `wildcard_status`, and changes no value for it."""

    def test_a_scoped_step_two_record_gives_the_scope_to_its_classification_and_the_tsv(self, tmp_path: Path) -> None:
        records = [_routed("BGC_A", "A_ASSEMBLE", ASPIRIN, structure_scope="core_scaffold"), _routed("BGC_B", "B_CLASS", consensus="T1PKS")]
        sample_dir, report, np_driver, _ = _classify_routed(tmp_path, records)
        whole, none = report.classifications
        assert whole.structure_scope == "core_scaffold" and none.structure_scope is None
        assert whole.structure_completeness is not None and whole.structure_completeness.wildcard_status == "no_wildcards"
        _assert_aspirin_taxonomy(whole)  # the scope changes no value
        assert np_driver.calls == [[ASPIRIN]]
        with open(sample_dir / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            rows = {r["bgc_id"]: r for r in csv.DictReader(f, delimiter="\t")}
        assert (rows["BGC_A"]["wildcard_status"], rows["BGC_A"]["structure_scope"], rows["BGC_A"]["structure_completeness"]) == ("no_wildcards", "core_scaffold", "complete")
        assert (rows["BGC_B"]["wildcard_status"], rows["BGC_B"]["structure_scope"]) == ("N/A", "N/A")  # no SMILES, no scope

    def test_an_older_step_two_report_gives_no_scope_and_none_is_inferred(self, tmp_path: Path) -> None:
        sample_dir, report, _, _ = _classify_routed(tmp_path, [_routed("BGC_OLD", "A_ASSEMBLE", ASPIRIN)])
        (record,) = report.classifications
        assert record.structure_scope is None  # a SMILES from RAIChU and still no scope: the report did not record one
        with open(sample_dir / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            (row,) = list(csv.DictReader(f, delimiter="\t"))
        assert row["structure_scope"] == "N/A" and row["wildcard_status"] == "no_wildcards"  # the wildcard word is the flag's own, read from the SMILES check
        saved = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text())
        assert ChemicalClassification.model_validate(saved["classifications"][0]).structure_scope is None

    def test_a_fragment_keeps_its_scope_and_says_it_has_wildcards(self, tmp_path: Path) -> None:
        _, report, np_driver, _ = _classify_routed(tmp_path, [_routed("BGC_F", "A_ASSEMBLE", "OC(=O)C[*]", structure_scope="core_scaffold")])
        (record,) = report.classifications
        assert (record.structure_scope, record.structure_completeness.wildcard_status) == ("core_scaffold", "has_wildcards")  # type: ignore[union-attr]
        assert np_driver.calls == []  # a fragment is still sent to no service

GENE_SCOPE_CORE = {"requested": "core", "used": "core", "genes": 4, "core_rule_version": "1:k2g2b1", "core_status": "defined", "reason": None}
GENE_SCOPE_NO_CORE = {
    "requested": "core", "used": "envelope", "genes": 9, "core_rule_version": None, "core_status": None,
    "reason": "this BGC records no core extent (its report was written before T443 part b), so the envelope was read, as before",
}  # fmt: skip


class TestGeneScopeInChemicalClassification:
    """T470, board decision 84, option B: the record carries the Chemical Structure record's `metadata.gene_scope` (the genes the SMILES was made from), chooses none, and changes no value."""

    def test_the_gene_scope_of_a_step_two_record_is_carried_to_the_record_and_the_tsv(self, tmp_path: Path) -> None:
        records = [
            _routed("BGC_A", "A_ASSEMBLE", ASPIRIN, metadata={"gene_scope": GENE_SCOPE_CORE}),
            _routed("BGC_B", "B_CLASS", consensus="T1PKS", metadata={"gene_scope": GENE_SCOPE_NO_CORE}),
        ]
        sample_dir, report, np_driver, _ = _classify_routed(tmp_path, records)
        core, envelope = report.classifications
        assert core.structure_gene_scope is not None and core.structure_gene_scope.model_dump() == GENE_SCOPE_CORE
        assert envelope.structure_gene_scope is not None and envelope.structure_gene_scope.model_dump() == GENE_SCOPE_NO_CORE  # copied, reason included
        _assert_aspirin_taxonomy(core)  # the scope changes no value
        assert np_driver.calls == [[ASPIRIN]]
        with open(sample_dir / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            rows = {r["bgc_id"]: r for r in csv.DictReader(f, delimiter="\t")}
        assert (rows["BGC_A"]["structure_gene_scope"], rows["BGC_B"]["structure_gene_scope"]) == ("core", "envelope")
        saved = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text())
        assert saved["classifications"][0]["structure_gene_scope"] == GENE_SCOPE_CORE
        assert ChemicalClassification.model_validate(saved["classifications"][1]).structure_gene_scope.reason == GENE_SCOPE_NO_CORE["reason"]  # type: ignore[union-attr]

    def test_a_step_two_report_written_before_t443_part_b_gives_none_and_none_is_inferred(self, tmp_path: Path) -> None:
        sample_dir, report, _, _ = _classify_routed(tmp_path, [_routed("BGC_OLD", "A_ASSEMBLE", ASPIRIN)])
        (record,) = report.classifications
        assert record.structure_gene_scope is None
        with open(sample_dir / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            (row,) = list(csv.DictReader(f, delimiter="\t"))
        assert row["structure_gene_scope"] == "N/A"
        saved = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text())
        assert saved["classifications"][0]["structure_gene_scope"] is None
        # a report written before T470 has no such key at all and loads
        saved["classifications"][0].pop("structure_gene_scope")
        assert ChemicalClassification.model_validate(saved["classifications"][0]).structure_gene_scope is None

    def test_a_gene_scope_that_is_not_one_is_not_carried(self, tmp_path: Path) -> None:
        bad = [{"requested": "core"}, {"requested": "somewhere", "used": "core", "genes": 1}, "core", 3]
        for number, value in enumerate(bad):
            _, report, _, _ = _classify_routed(tmp_path / str(number), [_routed("BGC_X", "B_CLASS", consensus="T1PKS", metadata={"gene_scope": value})])
            assert report.classifications[0].structure_gene_scope is None

    def test_the_classifier_has_no_gene_scope_option_and_the_bgc_level_tools_read_the_same_file(self) -> None:
        parser = build_parser()
        with pytest.raises(SystemExit):
            parser.parse_args(["chemical-classification", "x", "--gene-scope", "core"])


class TestBgcLevelToolsRunOnEveryRoute:
    """Decision D14: ``SKIP`` means no structure routing only; BGC-MAC and the class labels still reach a SKIP locus."""

    def _run(self, tmp_path: Path, route: str | None):
        bgcs = [
            _bgc_record("BGC_015_NC_007199.1", "NC_007199.1", 12000, 80000, "region001"),
            _bgc_record("BGC_016_NC_007199.1", "NC_007199.1", 500001, 600000, "region002"),
        ]
        sample_dir = _region_sample(tmp_path / (route or "norouteinfo"), bgcs)
        records = [_routed(b["consolidated_id"], route, consensus="NRPS") for b in bgcs]
        for record in records:  # `_region_sample` keeps the consolidated class: the Chemical Structure record names the same one
            record["consensus_class"] = "NRPS"
        _write_routed_sample(sample_dir, records)
        ready = {"ready": True, "errors": [], "packages": {}, "assets": {}}
        mac = {"top_class": "NRP", "confidence": 0.8, "probabilities": {"NRP": 0.8}, "method": "upstream:bgc-mac@zenodo-20688675", "warnings": []}
        answer = {"mac": {"0": {"result": mac}, "1": {"result": mac}}, "map": {}}
        with (
            patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value=ready),
            patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", return_value=answer) as batch,
        ):
            report = ChemicalClassifier().process_sample(sample_dir, bgc_mac=True, skip_npclassifier=True, skip_classyfire=True)
        return report, batch

    def test_a_skip_locus_reaches_bgc_mac_with_the_inputs_of_any_other_and_keeps_its_class_labels(self, tmp_path: Path) -> None:
        skipped, skipped_batch = self._run(tmp_path, "SKIP")
        unrouted, unrouted_batch = self._run(tmp_path, None)  # a report written before the route existed
        # the same region files go to BGC-MAC whatever the route
        assert {k: v.name for k, v in skipped_batch.call_args.kwargs["mac_jobs"].items()} == {
            k: v.name for k, v in unrouted_batch.call_args.kwargs["mac_jobs"].items()
        } == {"0": "NC_007199.1.region001.gbk", "1": "NC_007199.1.region002.gbk"}
        for with_route, without in zip(skipped.classifications, unrouted.classifications, strict=True):
            assert with_route.structure_route == "SKIP" and without.structure_route is None
            assert with_route.bgc_mac_prediction == without.bgc_mac_prediction == "NRP"
            assert with_route.bgc_mac_probabilities == without.bgc_mac_probabilities == {"NRP": 0.8}
            assert with_route.funsuite_rule_based_class == without.funsuite_rule_based_class == "NRP"
            assert with_route.method == without.method
            assert with_route.mibig_chemical_class == without.mibig_chemical_class
            assert with_route.metadata["region_genbank_file"] == without.metadata["region_genbank_file"]
        assert skipped.metadata["bgc_mac_classified"] == unrouted.metadata["bgc_mac_classified"] == 2
        assert skipped.metadata["bgc_mac_warnings"] == unrouted.metadata["bgc_mac_warnings"] == []
        # only the compound-level services are marked as not asked, and both were skipped here
        assert all("withheld" not in c.metadata for c in skipped.classifications)


class TestStepStatusLevel:
    """T452 (audit C19): the step says whether it is complete, degraded or failed, and a ClassyFire answer carries the hash of its response."""

    _sample = staticmethod(TestPerBgcServiceReasons._write_sample)

    def _run(self, tmp_path: Path, *, np_driver=None, cf_transport=None, **kwargs):
        sample_dir = tmp_path / "sample_status"
        self._sample(sample_dir)
        np_driver = np_driver or ScriptedDriver({ASPIRIN: ASPIRIN_ANSWER, CYCLIC_DIPEPTIDE: UPSTREAM_ERROR, ETHANOL: UPSTREAM_ERROR})
        cf_transport = cf_transport or FakeCfTransport(
            {
                ("GET", MIRROR_ASPIRIN): [(200, ASPIRIN_ENTITY)],
                ("GET", MIRROR_PEPTIDE): [(200, mirror_miss(PEPTIDE_INCHIKEY))],
                ("GET", ORIGIN_PEPTIDE): [(404, ORIGIN_MISS)],
                ("POST", QUERIES_URL): [(500, {"status": 500, "error": "Internal Server Error"})],
                ("GET", MIRROR_ETHANOL): [(200, mirror_miss(ETHANOL_INCHIKEY))],
                ("GET", ORIGIN_ETHANOL): [(404, ORIGIN_MISS)],
            }
        )
        report = ChemicalClassifier().process_sample(
            sample_dir,
            skip_bgc_mac=True,
            npclassifier_driver=np_driver,
            classyfire_client=make_cf_client(tmp_path, cf_transport, max_retries=2),
            **kwargs,
        )
        return sample_dir, report

    def test_a_service_that_misses_some_structures_degrades_the_step_with_counts_and_the_recorded_reasons(self, tmp_path: Path) -> None:
        sample_dir, report = self._run(tmp_path)
        status = report.step_status
        assert status is not None and status.level == "degraded" and status.method == "funsuite-heuristic:step-status"
        by_tool = {t.tool: t for t in status.tools}
        # three structures reach the services (aspirin, the peptide, ethanol); the fragment and the no-SMILES record do not
        assert (by_tool["classyfire"].eligible, by_tool["classyfire"].answered, by_tool["classyfire"].missing) == (3, 1, 2)
        assert (by_tool["npclassifier"].eligible, by_tool["npclassifier"].answered) == (3, 1)
        assert by_tool["bgc_mac"].state == "not_requested" and by_tool["bgc_mac"].reasons[0].reason == "skipped (--skip-bgc-mac)"
        assert by_tool["chamois"].state == "not_requested"
        recorded = {c.metadata["classyfire_error"] for c in report.classifications if c.metadata.get("classyfire_error") not in (None, "no predicted SMILES")}
        assert {r.reason for r in by_tool["classyfire"].reasons} == recorded  # verbatim, nothing added
        assert any(r.http_status == 500 for r in by_tool["classyfire"].reasons)
        assert "ClassyFire answered 1 of 3 BGCs" in status.summary and "NP-Classifier answered 1 of 3 BGCs" in status.summary
        # written in the report on disk, and a report written before the field still loads
        on_disk = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text(encoding="utf-8"))
        assert on_disk["step_status"]["level"] == "degraded" and on_disk["step_status"]["summary"] == status.summary

    def test_a_service_that_answers_nothing_while_another_answers_is_degraded_not_failed(self, tmp_path: Path) -> None:
        """The audit's case: ClassyFire classified none of the structures and the step said it succeeded."""
        down = FakeCfTransport(
            {
                ("GET", MIRROR_ASPIRIN): [(200, mirror_miss(ASPIRIN_INCHIKEY))],
                ("GET", ORIGIN_ASPIRIN): [(404, ORIGIN_MISS)],
                ("GET", MIRROR_PEPTIDE): [(200, mirror_miss(PEPTIDE_INCHIKEY))],
                ("GET", ORIGIN_PEPTIDE): [(404, ORIGIN_MISS)],
                ("GET", MIRROR_ETHANOL): [(200, mirror_miss(ETHANOL_INCHIKEY))],
                ("GET", ORIGIN_ETHANOL): [(404, ORIGIN_MISS)],
                ("POST", QUERIES_URL): [(500, {"status": 500, "error": "Internal Server Error"})],
            }
        )
        np_driver = ScriptedDriver({ASPIRIN: ASPIRIN_ANSWER, CYCLIC_DIPEPTIDE: ASPIRIN_ANSWER, ETHANOL: ASPIRIN_ANSWER})
        _, report = self._run(tmp_path, np_driver=np_driver, cf_transport=down)
        status = report.step_status
        assert status is not None and status.level == "degraded"
        classyfire = next(t for t in status.tools if t.tool == "classyfire")
        assert classyfire.state == "failed" and (classyfire.eligible, classyfire.answered) == (3, 0)
        assert next(t for t in status.tools if t.tool == "npclassifier").state == "answered"

    def test_a_run_whose_every_asked_tool_answered_is_complete(self, tmp_path: Path) -> None:
        np_driver = ScriptedDriver({ASPIRIN: ASPIRIN_ANSWER})
        transport = FakeCfTransport({("GET", MIRROR_ASPIRIN): [(200, ASPIRIN_ENTITY)]})
        sample_dir = tmp_path / "sample_complete"
        sample_dir.mkdir()
        (sample_dir / "chemical_structure").mkdir()
        (sample_dir / "chemical_structure" / "chemical_structure.json").write_text(
            json.dumps({"sample_id": "s", "predictions": [{"bgc_id": "BGC_OK", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN}]})
        )
        report = ChemicalClassifier().process_sample(
            sample_dir, skip_bgc_mac=True, npclassifier_driver=np_driver, classyfire_client=make_cf_client(tmp_path, transport)
        )
        assert report.step_status is not None and report.step_status.level == "complete"
        assert "Every asked tool answered every eligible item (NP-Classifier, ClassyFire)" in report.step_status.summary

    def test_a_run_that_skips_the_services_is_complete_and_names_them_not_requested(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_skipped"
        self._sample(sample_dir)
        report = ChemicalClassifier().process_sample(sample_dir, skip_bgc_mac=True, skip_npclassifier=True, skip_classyfire=True)
        assert report.step_status is not None and report.step_status.level == "complete"
        assert "Not requested: NP-Classifier, ClassyFire, BGC-MAC, CHAMOIS." in report.step_status.summary

    def test_a_classyfire_answer_carries_the_hash_of_the_response_as_received_and_is_labelled_not_reproducible(self, tmp_path: Path) -> None:
        _, report = self._run(tmp_path)
        answered = next(c for c in report.classifications if c.bgc_id == "BGC_OK")
        response = answered.metadata["classyfire"]["response"]
        body = json.dumps(ASPIRIN_ENTITY).encode()  # what FakeCfTransport sends
        assert response["reproducible"] is False and response["service"] == "ClassyFire"
        assert response["response_sha256"] == hashlib.sha256(body).hexdigest() and response["response_bytes"] == len(body)
        assert response["source"] == CF_MIRROR and response["http_status"] == 200
        assert response["service_version"] == ASPIRIN_ENTITY["classification_version"]
        rest = next(t for t in report.step_status.tools if t.tool == "classyfire").rest
        assert rest is not None and rest.reproducible is False and (rest.answers, rest.answers_with_hash) == (1, 1)
        assert rest.service_versions == [ASPIRIN_ENTITY["classification_version"]]
        # the other REST-free tool carries no such label
        assert next(t for t in report.step_status.tools if t.tool == "npclassifier").rest is None

    def test_a_cache_hit_keeps_the_hash_and_an_entry_written_before_the_field_says_it_has_none(self, tmp_path: Path) -> None:
        transport = FakeCfTransport({("GET", MIRROR_ASPIRIN): [(200, ASPIRIN_ENTITY)]})
        client = make_cf_client(tmp_path, transport)
        first = client.classify(ASPIRIN)
        again = make_cf_client(tmp_path, FakeCfTransport({})).classify(ASPIRIN)  # no request: the cache answers
        assert again.from_cache and again.response == {**first.response, "retrieved_at": first.retrieved_at}
        # an entry written before T452 holds the entity and not the response it came in
        path = client._cache_path(first.inchikey)
        entry = json.loads(path.read_text(encoding="utf-8"))
        entry.pop("response")
        path.write_text(json.dumps(entry), encoding="utf-8")
        old = make_cf_client(tmp_path, FakeCfTransport({})).classify(ASPIRIN)
        assert old.response["response_sha256"] is None and old.response["response_bytes"] is None
        assert "before FunSuite recorded the response hash" in old.response["note"]
        assert old.response["service_version"] == ASPIRIN_ENTITY["classification_version"]  # stated by the entity itself

    def test_a_query_answer_is_hashed_from_the_finished_query_response(self, tmp_path: Path) -> None:
        done = query_doc(7, "Done", [ASPIRIN_ENTITY])
        transport = FakeCfTransport(
            {
                ("GET", MIRROR_ASPIRIN): [(200, mirror_miss(ASPIRIN_INCHIKEY))],
                ("GET", ORIGIN_ASPIRIN): [(404, ORIGIN_MISS)],
                ("POST", QUERIES_URL): [(201, {"id": 7})],
                ("GET", query_url(7)): [(200, done)],
            }
        )
        result = make_cf_client(tmp_path, transport).classify(ASPIRIN)
        assert result.via == "query" and result.response["source"] == CF_ORIGIN
        assert result.response["response_sha256"] == hashlib.sha256(json.dumps(done).encode()).hexdigest()

    def _cli(self, tmp_path: Path, *, with_npclassifier: bool) -> tuple[int, str, Path]:
        sample = tmp_path / "cli_sample"
        self._sample(sample)
        transport = FakeCfTransport(
            {
                ("GET", MIRROR_ASPIRIN): [(200, mirror_miss(ASPIRIN_INCHIKEY))],
                ("GET", ORIGIN_ASPIRIN): [(404, ORIGIN_MISS)],
                ("GET", MIRROR_PEPTIDE): [(200, mirror_miss(PEPTIDE_INCHIKEY))],
                ("GET", ORIGIN_PEPTIDE): [(404, ORIGIN_MISS)],
                ("GET", MIRROR_ETHANOL): [(200, mirror_miss(ETHANOL_INCHIKEY))],
                ("GET", ORIGIN_ETHANOL): [(404, ORIGIN_MISS)],
                ("POST", QUERIES_URL): [(500, {"status": 500, "error": "Internal Server Error"})],
            }
        )
        driver = ScriptedDriver({ASPIRIN: ASPIRIN_ANSWER, CYCLIC_DIPEPTIDE: ASPIRIN_ANSWER, ETHANOL: ASPIRIN_ANSWER})
        flags = [] if with_npclassifier else ["--skip-npclassifier"]
        with (
            patch("funsuite_bgc_np.cli.ensure_tool_ready"),
            patch("funsuite_bgc_np.cli._ensure_classyfire_ready"),
            patch("funsuite_bgc_np.chemical_classification.NPClassifierDriver", lambda **kw: driver),
            patch("funsuite_bgc_np.classyfire.urllib_transport", transport),
            patch("funsuite_bgc_np.classyfire.inchikey_from_smiles", fake_inchikey),
            patch("funsuite_bgc_np.classyfire.time.sleep", lambda _s: None),
        ):
            status = main(
                ["chemical-classification", str(sample), "--skip-bgc-mac", *flags, "--classyfire-cache-dir", str(tmp_path / "cfc"),
                 "--classyfire-retries", "1", "--log-dir", str(tmp_path / "logs")]
            )
        return status, "", sample

    def test_the_cli_ends_with_the_level_line_and_the_exit_status_is_unchanged_for_a_degraded_step(
        self, tmp_path: Path, capsys
    ) -> None:
        exit_status, _, sample = self._cli(tmp_path, with_npclassifier=True)
        out = capsys.readouterr().out
        assert exit_status == 0  # a degraded step is not a failure: the exit status is what it was
        line = next(line for line in out.splitlines() if line.startswith("⚠ Step 4/5 degraded — Chemical Classification:"))
        assert "ClassyFire answered 0 of 3 BGCs" in line and "HTTP 500" in line and "NP-Classifier" in line
        assert "✓ Step 4/5 complete" not in out
        step_log = next((tmp_path / "logs").glob("run-*")) / "chemical_classification" / "step_status.log"
        assert "degraded — Chemical Classification" in step_log.read_text(encoding="utf-8")
        on_disk = json.loads((sample / "chemical_classification" / "chemical_classification.json").read_text(encoding="utf-8"))
        assert on_disk["step_status"]["level"] == "degraded"

    def test_the_only_asked_tool_answering_nothing_is_failed_in_the_report_and_on_the_line_but_the_exit_status_is_unchanged(
        self, tmp_path: Path, capsys
    ) -> None:
        exit_status, _, sample = self._cli(tmp_path, with_npclassifier=False)
        out = capsys.readouterr().out
        assert exit_status == 0  # the exit codes are the commands' own (T452): the level says what the output holds
        assert any(line.startswith("✗ Step 4/5 failed — Chemical Classification: ClassyFire answered 0 of 3 BGCs") for line in out.splitlines())
        on_disk = json.loads((sample / "chemical_classification" / "chemical_classification.json").read_text(encoding="utf-8"))
        assert on_disk["step_status"]["level"] == "failed"

    def test_a_command_that_raises_before_its_report_ends_with_the_failed_line(self, tmp_path: Path, capsys) -> None:
        sample = tmp_path / "cli_boom"
        self._sample(sample)
        with (
            patch("funsuite_bgc_np.cli.ensure_tool_ready"),
            patch.object(ChemicalClassifier, "process_sample", side_effect=RuntimeError("the classifier broke")),
            pytest.raises(RuntimeError, match="the classifier broke"),
        ):
            main(["chemical-classification", str(sample), "--skip-bgc-mac", "--skip-npclassifier", "--skip-classyfire", "--log-dir", str(tmp_path / "logs")])
        assert "✗ Step 4/5 failed — Chemical Classification: RuntimeError: the classifier broke" in capsys.readouterr().out


# ------------------------------------------------- the structure of record in Bioactivity & Properties (T602, board decision 68 D-C1)


class _RecordingClassyFire(ClassyFireClient):
    """A ClassyFire client that records the SMILES it is asked about and never reaches a network."""

    def __init__(self, tmp_path: Path) -> None:
        super().__init__(ClassyFireConfig(cache_dir=tmp_path / "cf", requests_per_second=0.0), transport=FakeCfTransport({}), sleep=lambda _s: None, inchikey_fn=fake_inchikey)
        self.asked: list[list[str]] = []

    def classify_many(self, smiles_iterable, **_options):
        self.asked.append(list(smiles_iterable))
        return {}, []


class TestStep4RunsOnTheStructureOfRecord:
    """The predicted scaffold of a BGC whose structure of record is curated is classified locally (NP-Classifier) and never sent to ClassyFire, an external service."""

    def _sample(self, tmp_path: Path, bases: dict[str, str]) -> Path:
        from test_curated_join import write_join_tree

        return write_join_tree(tmp_path / "S1", bases, smiles={"BGC_A": "CCN", "BGC_B": "CCO"})

    def test_a_curated_bgcs_prediction_is_not_sent_to_classyfire(self, tmp_path: Path) -> None:
        sample = self._sample(tmp_path, {"BGC_A": "curated", "BGC_B": "predicted"})
        classyfire = _RecordingClassyFire(tmp_path)
        report = ChemicalClassifier().process_sample(sample, skip_bgc_mac=True, skip_npclassifier=True, classyfire_client=classyfire)
        assert classyfire.asked == [["CCO"]], "only the predicted BGC's structure is asked about"
        curated, predicted = report.classifications
        assert "classyfire" in curated.metadata["withheld"] and "never sent to an external service" in curated.metadata["withheld"]["classyfire"]
        assert "classyfire" not in predicted.metadata.get("withheld", {})
        assert curated.predicted_structure_smiles == "CCN", "the prediction is kept, as a benchmark"
        assert curated.metadata["structure_of_record"] == {"basis": "curated", "record_id": "R1", "superseded_by_curated": True}
        assert predicted.metadata["structure_of_record"]["superseded_by_curated"] is False
        assert report.metadata["curated_join"] == {"made": True, "basis_counts": {}, "predicted_not_sent_to_classyfire": 1}
        assert report.metadata["classyfire_unique_smiles"] == 1

    def test_when_every_prediction_is_superseded_only_the_curated_compounds_are_sent(self, tmp_path: Path) -> None:
        # the predictions ("CCN", "CCO") are never sent; the curated compound (a known, published compound: testoxin, "CCO") is (T603)
        sample = self._sample(tmp_path, {"BGC_A": "curated", "BGC_B": "curated_analogue"})
        classyfire = _RecordingClassyFire(tmp_path)
        ChemicalClassifier().process_sample(sample, skip_bgc_mac=True, skip_npclassifier=True, classyfire_client=classyfire)
        assert classyfire.asked == [["CCO"]]

    def test_a_tree_with_no_join_sends_every_structure_as_before(self, tmp_path: Path) -> None:
        sample = self._sample(tmp_path, {"BGC_A": "curated", "BGC_B": "predicted"})
        (sample / "chemical_structure" / "structure_of_record.json").unlink()
        (sample / "bgc_annotate" / "bgc_annotate.json").unlink()  # BGC Annotate never ran: no curated match was decided
        classyfire = _RecordingClassyFire(tmp_path)
        report = ChemicalClassifier().process_sample(sample, skip_bgc_mac=True, skip_npclassifier=True, classyfire_client=classyfire)
        assert classyfire.asked == [["CCN", "CCO"]] and report.metadata["curated_join"]["made"] is False
        assert all("structure_of_record" not in c.metadata for c in report.classifications)
