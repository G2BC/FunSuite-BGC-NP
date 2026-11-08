"""Unit tests for the Fungal RiPP (Ribosomal Peptide) Engine & Chemical Structure Integration."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import types
from pathlib import Path

import pytest
from Bio.Seq import Seq
from Bio.SeqFeature import CompoundLocation, FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from routing_testkit import core, with_evidence

from funsuite_bgc_np.consolidation.models import ConsolidatedBGC, ToolEvidence
from funsuite_bgc_np.ripp import (
    RIPP_HUNTER_METHOD,
    FungalRippPrecursorHunter,
    RaichuUnavailableError,
    RaichuRippRunner,
    RippInputError,
    predict_ripp_from_genbank,
    read_genbank_records,
)
from funsuite_bgc_np.chemical_structure import RIPP_HUNTER_NO_ANTISMASH_REGION_REASON, ChemicalStructurePredictor, TractabilityGate

# The precursor hunter is a FunSuite heuristic (funsuite-heuristic:ripp-hunter, T22).
pytestmark = pytest.mark.heuristic

# RAIChU is installed only in the funsuite-raichu env (workflow/envs/raichu.yaml, T05), never in
# the root env of the unit tier: a test that runs it is an integration test (tests/conftest.py).
needs_raichu = pytest.mark.skipif(
    importlib.util.find_spec("raichu") is None,
    reason="RAIChU is installed only in the funsuite-raichu env (workflow/envs/raichu.yaml)",
)


def create_synthetic_ripp_genbank(tmp_dir: Path, include_msdin: bool = True) -> Path:
    """Create a synthetic GenBank file with fungal RiPP machinery and precursor smORF."""
    gbk_path = tmp_dir / "test_ripp_scaffold.region001.gbk"

    # Precursor DNA encodes: MSDINATRLVPGATATRWGIGCNP*
    precursor_dna = "ATGTCAGACATCAACGCCACCCGCCTCGTCCCCGGAGCCACCGCCACCCGCTGGGGCATCGGCTGCAACCCCTGA"
    # Flanking DNA
    flank_5p = "AAAAAAAATTTTTTTTGGGGGGGGCCCCCCCC" * 5
    flank_3p = "TTTTTTTTCCCCCCCCAAAAAAAAAGGGGGGGG" * 5

    full_dna = flank_5p + precursor_dna + flank_3p
    rec = SeqRecord(Seq(full_dna), id="test_ripp_scaffold", name="test_cluster", description="Fungal RiPP synthetic cluster")
    rec.annotations["molecule_type"] = "DNA"

    # Feature 1: Prolyl oligopeptidase (POPB) tailoring enzyme
    popb_feat = SeqFeature(
        FeatureLocation(10, 50),
        type="CDS",
        qualifiers={
            "locus_tag": ["POP_001"],
            "product": ["prolyl oligopeptidase POPB macrocyclase"],
            "sec_met_domain": ["Peptidase_S9 (Rule: pop)"],
        },
    )
    rec.features.append(popb_feat)

    # Feature 2: Precursor peptide CDS if requested
    if include_msdin:
        start_idx = len(flank_5p)
        end_idx = start_idx + len(precursor_dna)
        precursor_feat = SeqFeature(
            FeatureLocation(start_idx, end_idx),
            type="CDS",
            qualifiers={
                "locus_tag": ["AMA_001"],
                "product": ["amatoxin precursor peptide MSDIN family"],
                "translation": ["MSDINATRLVPGATATRWGIGCNP"],
            },
        )
        rec.features.append(precursor_feat)

    from Bio import SeqIO
    SeqIO.write([rec], str(gbk_path), "genbank")
    return gbk_path


def test_detect_machinery():
    """Verify detection of hallmark fungal RiPP tailoring enzymes."""
    with tempfile.TemporaryDirectory() as td:
        tmp_p = Path(td)
        gbk = create_synthetic_ripp_genbank(tmp_p)
        machinery = FungalRippPrecursorHunter.detect_machinery(gbk)
        assert "POPB" in machinery


def _region_with(features: list[SeqFeature], tmp_path: Path) -> Path:
    """A one-record region GenBank holding ``features`` over a neutral 300 bp sequence."""
    from Bio import SeqIO

    rec = SeqRecord(Seq("ACGT" * 75), id="scaf_1", name="scaf_1", description="region")
    rec.annotations["molecule_type"] = "DNA"
    rec.features.extend(features)
    path = tmp_path / "scaf_1.region001.gbk"
    SeqIO.write([rec], str(path), "genbank")
    return path


def test_machinery_ignores_every_qualifier_the_input_file_carried(tmp_path: Path) -> None:
    """T309, decisions 34 and 38: antiSMASH copies the input's CDS qualifiers into its region files; none of them
    makes a machinery call. A Rickiella_edulis region file holds `/db_xref="PFAM:PF04055"` (radical SAM) from the
    input, and funannotate notes such as `EggNog:...methyltransferase`; `/product` and `/gene` are identity labels."""
    input_only = [
        SeqFeature(
            FeatureLocation(0, 90, strand=1),
            type="CDS",
            qualifiers={
                "locus_tag": ["RICKED_000001"],
                "product": ["prolyl oligopeptidase POPB macrocyclase"],
                "gene": ["ustYa"],
                "note": ["EggNog:ENOG41; COG:Q; methyltransferase", "lanthionine synthetase C-like"],
                "db_xref": ["PFAM:PF04055", "InterPro:IPR007197", "PFAM:PF05402"],
                "function": ["radical SAM enzyme"],
                "EC_number": ["2.1.1.1"],
                "inference": ["protein motif:PFAM:PF11807"],
            },
        ),
        SeqFeature(FeatureLocation(0, 90, strand=1), type="gene", qualifiers={"locus_tag": ["RICKED_000001"], "gene": ["popB"]}),
        # antiSMASH's --tfbs sites are misc_features; so are the input's own: neither is enzyme evidence.
        SeqFeature(
            FeatureLocation(100, 120, strand=1),
            type="misc_feature",
            qualifiers={"note": ["TFBS match to MetR, methyltransferase regulator"], "tool": ["antismash"]},
        ),
        # A domain feature antiSMASH did not write (an annotated input of another program) is not antiSMASH's call.
        SeqFeature(
            FeatureLocation(0, 90, strand=1),
            type="PFAM_domain",
            qualifiers={"db_xref": ["PF04055.25"], "description": ["Radical SAM superfamily"]},
        ),
    ]
    assert FungalRippPrecursorHunter.detect_machinery(_region_with(input_only, tmp_path)) == []


def test_machinery_reads_antismash_own_annotation_of_the_genes(tmp_path: Path) -> None:
    """T309: the scan reads antiSMASH's `/gene_kind`, `/sec_met_domain` and `/gene_functions` of a CDS, and the name,
    description and accession of the `aSDomain` / `PFAM_domain` features antiSMASH wrote (`/tool="antismash"`)."""
    own = [
        SeqFeature(
            FeatureLocation(0, 90, strand=1),
            type="CDS",
            qualifiers={
                "locus_tag": ["G1"],
                "gene_kind": ["biosynthetic"],
                "sec_met_domain": ["DUF3328 (E-value: 1.2e-30, bitscore: 95.1, seeds: 12, tool: rule-based-clusters)"],
                "gene_functions": ["biosynthetic-additional (smcogs) SMCOG1089:methyltransferase (Score: 177.9; E-value: 1.1e-53)"],
            },
        ),
        SeqFeature(
            FeatureLocation(0, 90, strand=1),
            type="PFAM_domain",
            qualifiers={"db_xref": ["PF04055.25"], "aSDomain": ["Radical_SAM"], "tool": ["antismash"], "aSTool": ["fullhmmer"]},
        ),
        SeqFeature(
            FeatureLocation(0, 90, strand=1),
            type="aSDomain",
            qualifiers={
                "aSDomain": ["Lanthipeptide_RRE"],
                "description": ["RRE-containing protein in a lanthipeptide cluster"],
                "identifier": ["RREFam005.1"],
                "tool": ["antismash"],
            },
        ),
    ]
    assert FungalRippPrecursorHunter.detect_machinery(_region_with(own, tmp_path)) == [
        "DUF3328",
        "METHYLTRANSFERASE",
        "RADICAL_SAM",
        "RRE",
    ]


def test_input_annotation_no_longer_decides_the_family_call(tmp_path: Path) -> None:
    """T309: an input `/note` naming a methyltransferase made the hunter call a C-terminal repeat a borosin; with
    antiSMASH's own annotation silent, the same precursor is the general RiPP hypothesis."""
    precursor = "MKTLLAVLAASLVAPAGAWLSGVAIAGTV"  # no MSDIN leader, no basic repeat, ends in V
    codons = {"K": "AAA", "T": "ACC", "L": "CTG", "A": "GCC", "V": "GTG", "S": "AGC", "P": "CCG", "G": "GGC", "W": "TGG", "I": "ATC"}
    coding = "ATG" + "".join(codons[aa] for aa in precursor[1:]) + "TAA"
    assert str(Seq(coding).translate(to_stop=True)) == precursor
    feat = SeqFeature(
        FeatureLocation(30, 30 + len(coding), strand=1),
        type="CDS",
        qualifiers={
            "locus_tag": ["P1"],
            "translation": [precursor],
            "note": ["methyltransferase domain-containing protein (input annotation)"],
        },
    )
    from Bio import SeqIO

    rec = SeqRecord(Seq("C" * 30 + coding + "C" * 30), id="scaf_2", name="scaf_2", description="region")
    rec.annotations["molecule_type"] = "DNA"
    rec.features.append(feat)
    path = tmp_path / "scaf_2.region001.gbk"
    SeqIO.write([rec], str(path), "genbank")

    res = FungalRippPrecursorHunter.hunt(path)
    assert res["machinery"] == []
    assert res["top_candidate"]["ripp_family_hypothesis"] == "Ribosomal Peptide"
    # The family the input note used to decide, reproduced from the same precursor with the old machinery.
    assert FungalRippPrecursorHunter.predict_core_peptide(precursor, ["METHYLTRANSFERASE"])[2] == "Borosin (Omphalotin-like)"


def test_extract_candidate_smorfs():
    """Verify smORF extraction from both annotated CDS and six-frame scan."""
    with tempfile.TemporaryDirectory() as td:
        tmp_p = Path(td)
        # Without annotated precursor CDS; hunter must discover it via 6-frame scan
        gbk = create_synthetic_ripp_genbank(tmp_p, include_msdin=False)
        smorfs = FungalRippPrecursorHunter.extract_candidate_smorfs(gbk)
        assert len(smorfs) > 0
        seqs = [s["sequence"] for s in smorfs]
        assert any(s.startswith("MSDIN") for s in seqs)


def _precursor_genbank(tmp_dir: Path, location_of) -> Path:
    """A region with one annotated MSDIN precursor CDS whose location is ``location_of(start, end)``."""
    from Bio import SeqIO

    precursor_dna = "ATGTCAGACATCAACGCCACCCGCCTCGTCCCCGGAGCCACCGCCACCCGCTGGGGCATCGGCTGCAACCCCTGA"
    flank = "AAAAAAAATTTTTTTTGGGGGGGGCCCCCCCC" * 5
    rec = SeqRecord(Seq(flank + precursor_dna + flank), id="strands", name="strands", description="")
    rec.annotations["molecule_type"] = "DNA"
    start = len(flank)
    rec.features.append(
        SeqFeature(
            location_of(start, start + len(precursor_dna)),
            type="CDS",
            qualifiers={"locus_tag": ["AMA_001"], "translation": ["MSDINATRLVPGATATRWGIGCNP"]},
        )
    )
    path = tmp_dir / "strands.region001.gbk"
    SeqIO.write([rec], str(path), "genbank")
    return path


def test_an_annotated_cds_candidate_keeps_its_strand_and_has_none_when_the_cds_has_no_single_strand():
    """T183: `int(feat.location.strand or 1)` gave a `join(complement(..),..)` CDS (strand None) a forward
    strand; the candidate is still its declared translation, with `strand` None ("not recorded")."""
    with tempfile.TemporaryDirectory() as td:
        def candidate(location_of):
            gbk = _precursor_genbank(Path(td), location_of)
            found = [c for c in FungalRippPrecursorHunter.extract_candidate_smorfs(gbk) if c["source"] == "annotated_cds"]
            assert len(found) == 1 and found[0]["sequence"] == "MSDINATRLVPGATATRWGIGCNP"
            return found[0]

        assert candidate(lambda a, b: FeatureLocation(a, b, strand=1))["strand"] == 1
        assert candidate(lambda a, b: FeatureLocation(a, b, strand=-1))["strand"] == -1
        mixed = candidate(
            lambda a, b: CompoundLocation([FeatureLocation(a, a + 30, strand=-1), FeatureLocation(a + 36, b, strand=1)])
        )
        assert mixed["strand"] is None
        assert (mixed["start"], mixed["locus_tag"]) == (160, "AMA_001")  # the rest of the record is as before
        # The hunt still carries it forward: Chemical Structure reads its sequence and core, never its strand.
        gbk = _precursor_genbank(
            Path(td), lambda a, b: CompoundLocation([FeatureLocation(a, a + 30, strand=-1), FeatureLocation(a + 36, b, strand=1)])
        )
        top = FungalRippPrecursorHunter.hunt(gbk)["top_candidate"]
        assert top["sequence"] == "MSDINATRLVPGATATRWGIGCNP" and top["core_peptide"] == "RWGIGCNP" and top["strand"] is None


def test_the_smorf_scan_reports_the_strand_it_found_each_orf_on():
    with tempfile.TemporaryDirectory() as td:
        gbk = create_synthetic_ripp_genbank(Path(td), include_msdin=False)
        smorfs = FungalRippPrecursorHunter.extract_candidate_smorfs(gbk)
        assert {c["strand"] for c in smorfs if c["source"] == "smorf_scan"} <= {1, -1}
        assert any(c["strand"] == 1 and c["sequence"].startswith("MSDIN") for c in smorfs)


def test_predict_core_peptide_msdin():
    """Verify the MSDIN leader / proline boundary hypothesis."""
    precursor = "MSDINATRLVPGATATRWGIGCNP"
    core, cleav, fam = FungalRippPrecursorHunter.predict_core_peptide(precursor, machinery=["POPB"])
    assert core == "RWGIGCNP"
    assert cleav == "prolyl_cleavage"
    assert "MSDIN" in fam


def test_predict_core_peptide_dikaritin():
    """Verify the Dikaritin [KR]...[KR] boundary hypothesis."""
    # UstA precursor repeat: ...K-YAIGR-K...
    precursor = "MDLKSEAKYAIGRKSTAA"
    core, cleav, fam = FungalRippPrecursorHunter.predict_core_peptide(precursor, machinery=["DUF3328", "USTH"])
    assert core == "YAIG"
    assert cleav == "basic_cleavage"
    assert "Dikaritin" in fam


def test_predict_core_peptide_borosin():
    """Verify the Borosin C-terminal repeat hypothesis."""
    precursor = "MSAMETWVITVVGGVIGV"
    core, cleav, fam = FungalRippPrecursorHunter.predict_core_peptide(precursor, machinery=["METHYLTRANSFERASE"])
    assert core == "WVITVVGGVIGV"
    assert "Borosin" in fam


def test_predict_core_peptide_returns_no_core_without_motif():
    """T22: an unmatched long precursor yields no core, not an invented C-terminal window."""
    # No MSDIN leader, no machinery, no C/S/T anywhere in the C-terminal window.
    precursor = "MAAGGLLAAGGLLAAGGLLAAGGLLAAGGLLAAGGLL"
    core, cleav, fam = FungalRippPrecursorHunter.predict_core_peptide(precursor, machinery=[])
    assert core is None
    assert cleav is None
    assert fam is None


def test_hunt_labels_every_candidate_as_a_hypothesis():
    """T22: hunt() emits *_hypothesis fields and the unbenchmarked method label."""
    with tempfile.TemporaryDirectory() as td:
        tmp_p = Path(td)
        gbk = create_synthetic_ripp_genbank(tmp_p, include_msdin=True)
        res = FungalRippPrecursorHunter.hunt(gbk)

        assert res["method"] == RIPP_HUNTER_METHOD
        assert "unbenchmarked" in RIPP_HUNTER_METHOD
        assert res["candidates"], "expected at least one candidate"
        for cand in res["candidates"]:
            assert cand["method"] == RIPP_HUNTER_METHOD
            assert "ripp_family_hypothesis" in cand
            assert "cleavage_hypothesis" in cand
            # The old un-hedged keys must be gone.
            assert "family" not in cand
            assert "cleavage_type" not in cand
            # Ranking weight is explicitly not a score/probability.
            assert "score" not in cand
            assert isinstance(cand["heuristic_rank_score"], float)


@pytest.mark.integration
@needs_raichu
def test_raichu_ripp_runner_synthesis_and_svg():
    """Verify linear peptide SMILES generation and SVG drawing; no cyclisation is invented."""
    with tempfile.TemporaryDirectory() as td:
        svg_file = Path(td) / "test_product.svg"
        res = RaichuRippRunner.synthesize_structure(
            core_peptide="RWGIGCNP",
            full_peptide="MSDINATRLVPGATATRWGIGCNP",
            gene_name="AMA_001",
            output_svg_path=svg_file,
        )

        assert res["smiles"] is not None
        assert res["linear_smiles"] is not None
        assert res["smiles"] == res["linear_smiles"]
        # T22: no macrocyclisation is guessed, so no cyclic product is claimed.
        assert res["cyclic_smiles"] == []
        assert res["is_cyclic"] is False
        assert res["core_peptide"] == "RWGIGCNP"
        assert svg_file.is_file()
        assert svg_file.stat().st_size > 0


def test_synthesize_structure_raises_when_raichu_missing(monkeypatch):
    """T22: a missing RAIChU install is a loud failure, never a silent degradation."""
    import builtins

    real_import = builtins.__import__

    def _blocked(name, *args, **kwargs):
        if name.startswith(("raichu", "pikachu")):
            raise ImportError(f"No module named {name!r}")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _blocked)
    with pytest.raises(RaichuUnavailableError, match="funsuite setup"):
        RaichuRippRunner.synthesize_structure(core_peptide="RWGIGCNP")


@pytest.mark.integration
@needs_raichu
def test_predict_ripp_from_genbank_facade():
    """Verify end-to-end standalone RiPP prediction facade."""
    with tempfile.TemporaryDirectory() as td:
        tmp_p = Path(td)
        gbk = create_synthetic_ripp_genbank(tmp_p, include_msdin=True)
        res = predict_ripp_from_genbank(gbk, output_svg_dir=tmp_p)

        assert res["status"] == "Success"
        assert "POPB" in res["machinery"]
        assert res["core_peptide"] == "RWGIGCNP"
        assert res["smiles"] is not None
        assert res["is_cyclic"] is False
        assert res["cyclic_smiles"] == []
        assert res["product_svg"] is not None
        # T22: hedged field names plus the unbenchmarked provenance label.
        assert res["method"] == RIPP_HUNTER_METHOD
        assert res["ripp_family_hypothesis"] == "Amatoxin/Phallotoxin (MSDIN)"
        assert res["cleavage_hypothesis"] == "prolyl_cleavage"
        assert "ripp_family" not in res
        assert "cleavage_type" not in res


@pytest.mark.integration
@needs_raichu
def test_chemical_structure_routes_ripp_cluster(monkeypatch):
    """T233 (decision D11): a fungal RiPP with a precursor ORF is A_PARTIAL: the hunter reports core-peptide candidates, RAIChU
    does not run and the record has no SMILES."""
    with tempfile.TemporaryDirectory() as td:
        tmp_p = Path(td)
        create_synthetic_ripp_genbank(tmp_p, include_msdin=True)

        from funsuite_bgc_np.consolidation.models import MobilomeContext

        bgc = ConsolidatedBGC(
            consolidated_id="BGC_RIPP_001",
            cluster_id="BGC_RIPP_001",
            scaffold="test_ripp_scaffold",
            start_pos=1,
            end_pos=1000,
            max_start=1,
            max_end=1000,
            consensus_tier="High",
            consensus_class="RiPP",
            tools_present=["antismash"],
            genes=[],
            tool_predictions=[],
            mobilome=MobilomeContext(),
        )
        # FunBGCeX's `RiPP PP` is the precursor ORF (mapping FB-26): the evidence the route needs for A_PARTIAL
        with_evidence(monkeypatch, [core("RIPP_PP_1", "FB:RiPP PP")])
        # RAIChU assembles nothing in this branch: a call to it is a failure of the test
        monkeypatch.setattr(
            RaichuRippRunner,
            "synthesize_structure",
            staticmethod(lambda **kwargs: (_ for _ in ()).throw(AssertionError("RAIChU must not run for a RiPP"))),
        )

        predictor = ChemicalStructurePredictor(tools=[])
        # Point to synthetic GBK via antismash_dir
        pred = predictor.predict_bgc(
            bgc,
            antismash_dir=tmp_p,
            skip_bgc_map=True,
        )

        assert pred.structure_route == "A_PARTIAL"
        assert pred.tractability_tier == "Tier A"  # the derived alias
        assert pred.status == TractabilityGate.STATUS_RIPP
        assert pred.predicted_structure_smiles is None and pred.method is None and pred.structure_source == "none"
        assert pred.predicted_monomer_sequence == [] and pred.raichu_product_svg is None
        assert pred.raichu_details.get("core_peptide") == "RWGIGCNP"
        assert pred.raichu_details.get("source_mode") == "fungal_ripp_hunter"
        # T22: Chemical Structure propagates the hedged field names and the method label.
        assert pred.raichu_details.get("ripp_family_hypothesis") == "Amatoxin/Phallotoxin (MSDIN)"
        assert pred.raichu_details.get("cleavage_hypothesis") == "prolyl_cleavage"
        assert pred.raichu_details.get("ripp_hunter_method") == RIPP_HUNTER_METHOD
        assert "ripp_family" not in pred.raichu_details
        assert "cleavage_type" not in pred.raichu_details
        # T233: RAIChU assembled nothing, so none of its fields is claimed
        for raichu_field in ("is_cyclic", "raichu_version", "substrate_source", "tailoring_reactions_declared"):
            assert raichu_field not in pred.raichu_details
        assert pred.metadata["engine"] == "ripp_hunter" and pred.metadata["ripp_hunter_method"] == RIPP_HUNTER_METHOD
        assert "tools_executed" not in pred.metadata and pred.metadata["raichu_smiles"] is None


def test_a_fungal_ripp_enzyme_without_a_precursor_orf_is_review_and_runs_no_hunter(monkeypatch, tmp_path):
    """Decision item 28: no precursor ORF, no A_PARTIAL: the route is REVIEW and nothing runs (the hunter included)."""
    create_synthetic_ripp_genbank(tmp_path)
    with_evidence(monkeypatch, [core("RIPP_ENZYME_1", "AS:fungal-RiPP-like")])
    monkeypatch.setattr(
        FungalRippPrecursorHunter, "hunt", staticmethod(lambda *a, **k: (_ for _ in ()).throw(AssertionError("no hunter")))
    )
    pred = ChemicalStructurePredictor(tools=[]).predict_bgc(_ripp_bgc(), antismash_dir=tmp_path, skip_bgc_map=True)
    assert (pred.structure_route, pred.tractability_tier, pred.status) == ("REVIEW", "Bypassed", TractabilityGate.STATUS_BYPASSED)
    assert pred.raichu_details == {} and pred.predicted_structure_smiles is None


# ==============================================================================
# T115: no failure is swallowed
# ==============================================================================


def _cut(path: Path, fraction: float) -> Path:
    """Truncate a GenBank file inside its feature table (Biopython then raises ValueError)."""
    text = path.read_text(encoding="utf-8")
    path.write_text(text[: int(len(text) * fraction)], encoding="utf-8")
    return path


def _unreadable_genbanks(tmp_p: Path) -> dict[str, Path]:
    """Every way a region GenBank can be unreadable: empty, not GenBank, cut, not UTF-8, missing."""
    cut_dir = tmp_p / "cut"
    cut_dir.mkdir()
    (tmp_p / "empty.gbk").write_text("", encoding="utf-8")
    (tmp_p / "text.gbk").write_text("this is not a GenBank file\n", encoding="utf-8")
    (tmp_p / "binary.gbk").write_bytes(b"\xff\xfe\x00LOCUS\x80\x81")
    return {
        "empty": tmp_p / "empty.gbk",
        "text": tmp_p / "text.gbk",
        "cut": _cut(create_synthetic_ripp_genbank(cut_dir), 0.45),
        "binary": tmp_p / "binary.gbk",
        "missing": tmp_p / "missing.gbk",
    }


def test_an_unreadable_genbank_raises_naming_the_file_and_the_reason():
    """T115: Biopython yields no record, without an error, for an empty or non-GenBank file, raises
    ValueError for a cut one and UnicodeDecodeError (a ValueError) for bytes that are not UTF-8,
    OSError for a missing path; every one is a RippInputError that names the file."""
    with tempfile.TemporaryDirectory() as td:
        bad = _unreadable_genbanks(Path(td))
        reasons = {}
        for kind, path in bad.items():
            for call in (read_genbank_records, FungalRippPrecursorHunter.hunt, FungalRippPrecursorHunter.detect_machinery,
                         FungalRippPrecursorHunter.extract_candidate_smorfs):
                with pytest.raises(RippInputError) as excinfo:
                    call(path)
                assert path.name in str(excinfo.value)
                reasons[kind] = str(excinfo.value)
        assert "no GenBank record" in reasons["empty"] and "no GenBank record" in reasons["text"]
        assert "ValueError" in reasons["cut"] and "UnicodeDecodeError" in reasons["binary"]
        assert "FileNotFoundError" in reasons["missing"]


def test_a_readable_genbank_is_not_an_input_error():
    with tempfile.TemporaryDirectory() as td:
        gbk = create_synthetic_ripp_genbank(Path(td))
        assert len(read_genbank_records(gbk)) == 1
        assert FungalRippPrecursorHunter.hunt(gbk)["warnings"] == []


def test_the_smorf_scan_names_what_it_skipped():
    """T115: a codon that is not DNA makes Biopython's translate raise TranslationError (not a
    ValueError); the ORF is skipped and counted in the hunter's warnings, never dropped silently."""
    from Bio import SeqIO

    with tempfile.TemporaryDirectory() as td:
        precursor = "ATGTCAGACATCAACGCCACCCGCCTCGTCCCCGGAGCCACCGCCACCCGCTGGGGCATCGGCTGCAACCCCTGA"  # MSDIN...
        bad_orf = "ATGAAACCCZZZGGGTTTAAACCCGGGTAA"  # a codon ("ZZZ") that is not IUPAC DNA
        rec = SeqRecord(Seq("AAAAAAAATTTTTTTTGGGGGGGG" + bad_orf + "CCCCCCCCAAAAAAAA" + precursor + "TTTTTTTTGGGGGGGG"), id="r1", name="r1")
        rec.annotations["molecule_type"] = "DNA"
        gbk = Path(td) / "r1.gbk"
        SeqIO.write([rec], str(gbk), "genbank")
        res = FungalRippPrecursorHunter.hunt(gbk)
        assert any("codon that is not DNA" in w and gbk.name in w for w in res["warnings"])
        # the rest of the scan is unaffected: the real MSDIN precursor is still found
        assert any(c["sequence"].startswith("MSDIN") for c in res["candidates"])


def test_a_record_without_sequence_is_named_and_its_annotated_cds_kept():
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "noseq.gbk"
        path.write_text(
            "LOCUS       noseq                    100 bp    DNA     linear   UNK 01-JAN-1980\n"
            "FEATURES             Location/Qualifiers\n"
            "     CDS             1..60\n"
            '                     /locus_tag="P1"\n'
            '                     /translation="MSDINATRLVPGATATRWGIGCNP"\n'
            "ORIGIN\n//\n",
            encoding="utf-8",
        )
        res = FungalRippPrecursorHunter.hunt(path)
        assert any("has no sequence" in w for w in res["warnings"])
        assert [c["locus_tag"] for c in res["candidates"]] == ["P1"]


def _fake_raichu_modules(monkeypatch, *, ripp_cluster=None, drawer=None, to_smiles=None):
    """Stand-ins for the three RAIChU/PIKAChU modules ``synthesize_structure`` imports."""

    class Cluster:
        def __init__(self, *args, **kwargs):
            if ripp_cluster is not None:
                raise ripp_cluster
            self.chain_intermediate = object()

        def make_peptide(self):
            return None

    class Drawer:
        def __init__(self, *args, **kwargs):
            if isinstance(drawer, BaseException):
                raise drawer

        def draw_structure(self):
            return None

        def write_svg(self, path):
            if drawer == "write-nothing":
                return None
            Path(path).write_text("<svg/>", encoding="utf-8")

    modules = {
        "pikachu": types.ModuleType("pikachu"),
        "pikachu.general": types.ModuleType("pikachu.general"),
        "raichu": types.ModuleType("raichu"),
        "raichu.drawing": types.ModuleType("raichu.drawing"),
        "raichu.drawing.drawer": types.ModuleType("raichu.drawing.drawer"),
        "raichu.ripp": types.ModuleType("raichu.ripp"),
    }
    modules["pikachu.general"].structure_to_smiles = to_smiles or (lambda structure: "NCC(=O)O")
    modules["raichu.drawing.drawer"].RaichuDrawer = Drawer
    modules["raichu.ripp"].RiPPCluster = Cluster
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)


def test_a_failing_raichu_assembly_sets_the_error_field(monkeypatch, tmp_path):
    """T115: RAIChU raises ValueError, RuntimeError and, for input conditions, a bare Exception, so the
    catch stays broad; it records the type and message in ``error`` and the SMILES stays null."""
    _fake_raichu_modules(monkeypatch, ripp_cluster=RuntimeError("Could not release chain"))
    res = RaichuRippRunner.synthesize_structure(core_peptide="RWGIGCNP", output_svg_path=tmp_path / "x.svg")
    assert res["error"] == "RuntimeError: Could not release chain"
    assert res["smiles"] is None and res["svg_path"] is None and res["svg_error"] is None


@pytest.mark.parametrize(
    ("drawer", "reason"),
    [(ValueError("no coordinates"), "ValueError: no coordinates"), ("write-nothing", "RAIChU wrote no SVG")],
)
def test_a_failing_svg_draw_sets_svg_error_and_keeps_the_smiles(monkeypatch, tmp_path, drawer, reason):
    _fake_raichu_modules(monkeypatch, drawer=drawer)
    res = RaichuRippRunner.synthesize_structure(core_peptide="RWGIGCNP", output_svg_path=tmp_path / "x.svg")
    assert res["smiles"] == "NCC(=O)O" and res["error"] is None
    assert res["svg_path"] is None and reason in res["svg_error"]


def test_a_drawn_svg_has_no_svg_error(monkeypatch, tmp_path):
    _fake_raichu_modules(monkeypatch)
    res = RaichuRippRunner.synthesize_structure(core_peptide="RWGIGCNP", output_svg_path=tmp_path / "x.svg")
    assert res["svg_path"] == str(tmp_path / "x.svg") and res["svg_error"] is None and res["error"] is None


def test_the_facade_reports_a_failed_assembly_instead_of_success(monkeypatch):
    with tempfile.TemporaryDirectory() as td:
        gbk = create_synthetic_ripp_genbank(Path(td))
        _fake_raichu_modules(monkeypatch, ripp_cluster=ValueError("bad residue"))
        res = predict_ripp_from_genbank(gbk)
        assert res["status"] != "Success" and res["error"] == "ValueError: bad residue" and res["smiles"] is None
        assert res["core_peptide"] == "RWGIGCNP"  # the hypothesis is still reported


def test_funsuite_ripp_stops_with_the_reason_on_an_unreadable_genbank(tmp_path, capsys):
    from funsuite_bgc_np.cli import main

    empty = tmp_path / "empty.gbk"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(SystemExit) as excinfo:
        main(["ripp", str(empty), "--log-dir", str(tmp_path / "logs")])
    assert excinfo.value.code == 2
    assert "cannot read the GenBank file" in capsys.readouterr().err


def _ripp_bgc() -> ConsolidatedBGC:
    from funsuite_bgc_np.consolidation.models import MobilomeContext

    return ConsolidatedBGC(
        consolidated_id="BGC_RIPP_001",
        scaffold="test_ripp_scaffold",
        max_start=1,
        max_end=1000,
        consensus_tier="High",
        consensus_class="RiPP",
        genes=[],
        tool_predictions=[],
        mobilome=MobilomeContext(),
    )


@pytest.fixture
def ripp_evidence(monkeypatch):
    """The evidence a fungal RiPP with a precursor ORF has (FunBGCeX `RiPP PP`): route A_PARTIAL."""
    with_evidence(monkeypatch, [core("RIPP_PP_1", "FB:RiPP PP")])


class TestChemicalStructureRecordsRippFailures:
    """T115 (T233): a RiPP BGC whose precursor search failed still has a prediction, and it says why. RAIChU is not part of
    this branch any more, so it has no assembly or drawing to fail."""

    def test_an_unreadable_region_genbank_is_recorded_on_the_bgc_and_in_the_predictor(self, tmp_path, ripp_evidence):
        (tmp_path / "test_ripp_scaffold.region001.gbk").write_text("", encoding="utf-8")
        predictor = ChemicalStructurePredictor(tools=[])
        pred = predictor.predict_bgc(_ripp_bgc(), antismash_dir=tmp_path, skip_bgc_map=True)

        assert pred.tractability_tier == "Tier A" and pred.status == TractabilityGate.STATUS_RIPP  # never dropped
        assert pred.predicted_structure_smiles is None and pred.method is None
        assert pred.raichu_details["source_mode"] == "none"
        assert "test_ripp_scaffold.region001.gbk: no GenBank record" in pred.raichu_details["error"]
        (warning,) = pred.metadata["chemical_structure_warnings"]
        assert warning["stage"] == "ripp-hunter" and warning["bgc_id"] == "BGC_RIPP_001"
        assert warning["file"] == "test_ripp_scaffold.region001.gbk" and "could not be read" in warning["message"]
        assert predictor.chemical_structure_warnings == [warning]
        # the hunter did run (and failed): the record says so instead of crediting an engine that did not
        assert pred.metadata["engine"] == "ripp_hunter"

    def test_raichu_is_never_called_by_the_ripp_branch(self, tmp_path, monkeypatch, ripp_evidence):
        create_synthetic_ripp_genbank(tmp_path)

        def boom(**kwargs):
            raise AssertionError("RAIChU must not run in the RiPP branch")

        monkeypatch.setattr(RaichuRippRunner, "synthesize_structure", staticmethod(boom))
        monkeypatch.setattr("funsuite_bgc_np.chemical_structure._require_raichu", lambda: boom())
        pred = ChemicalStructurePredictor(tools=[]).predict_bgc(_ripp_bgc(), antismash_dir=tmp_path, skip_bgc_map=True)
        assert pred.raichu_details["core_peptide"] == "RWGIGCNP"  # the FunSuite hypothesis is reported
        assert pred.predicted_structure_smiles is None and pred.raichu_product_svg is None and pred.method is None
        assert "chemical_structure_warnings" not in pred.metadata

    @pytest.mark.parametrize("flag", [{"skip_raichu": True}, {"engine": "maspr"}, {"engine": "antismash"}])
    def test_skip_raichu_and_the_engine_do_not_change_what_the_hunter_reports(self, tmp_path, ripp_evidence, flag):
        """The hunter reads a GenBank and calls no RAIChU, so `--skip-raichu` and an engine without RAIChU leave it running."""
        create_synthetic_ripp_genbank(tmp_path)
        pred = ChemicalStructurePredictor(tools=[]).predict_bgc(_ripp_bgc(), antismash_dir=tmp_path, skip_bgc_map=True, **flag)
        assert pred.raichu_details["core_peptide"] == "RWGIGCNP" and pred.metadata["engine"] == "ripp_hunter"

    def test_skip_ripp_leaves_the_hunter_out_and_the_record_says_so(self, tmp_path, ripp_evidence):
        create_synthetic_ripp_genbank(tmp_path)
        pred = ChemicalStructurePredictor(tools=[]).predict_bgc(_ripp_bgc(), antismash_dir=tmp_path, skip_bgc_map=True, skip_ripp=True)
        assert pred.raichu_details == {} and pred.metadata["ripp_hunter_method"] == "not_computed"
        assert pred.metadata["engine"] == "ensemble"  # no engine is credited that did not run
        assert pred.status == TractabilityGate.STATUS_RIPP
        assert pred.metadata["ripp_hunter_error"] == "skipped (--skip-ripp)"  # T430: the web names the flag

    @staticmethod
    def _region_of(as_dir: Path, scaffold: str, orig_start: int, orig_end: int) -> Path:
        """An antiSMASH region GenBank of ``scaffold`` whose span (antiSMASH's ``Orig.`` structured comment) is elsewhere."""
        from Bio import SeqIO

        rec = SeqRecord(Seq("ACGT" * 250), id=scaffold, name=scaffold, description="region")
        rec.annotations["molecule_type"] = "DNA"
        rec.annotations["structured_comment"] = {
            "antiSMASH-Data": {"Orig. start": str(orig_start), "Orig. end": str(orig_end)}
        }
        path = as_dir / f"{scaffold}.region001.gbk"
        SeqIO.write([rec], str(path), "genbank")
        return path

    @pytest.mark.parametrize(
        ("scaffold", "reason"),
        [
            # a region of the BGC's scaffold that does not overlap the BGC's span (1-1000)
            (
                "test_ripp_scaffold",
                "no antiSMASH region of scaffold test_ripp_scaffold overlaps the BGC's span 1-1000 "
                "(test_ripp_scaffold.region001.gbk 5001-6000; it has no antiSMASH evidence)",
            ),
            # a region of another scaffold only
            ("other_scaffold", "no antiSMASH region file of scaffold test_ripp_scaffold in "),
        ],
    )
    def test_a_bgc_antismash_did_not_predict_is_skipped_not_failed(self, tmp_path, monkeypatch, ripp_evidence, caplog, scaffold, reason):
        """T765 (the user's answer of 2026-11-08, "Skipped, like CHAMOIS"): the route planned the hunter (A_PARTIAL, a precursor ORF), the
        BGC has no antiSMASH evidence and no antiSMASH region of its scaffold covers its span. The search PROVED antiSMASH predicted nothing
        there, so the hunter is not run for it and the record says it was skipped, with CHAMOIS's words and no warning (T355 made it a failure)."""
        monkeypatch.setattr(
            FungalRippPrecursorHunter, "hunt", staticmethod(lambda *a, **k: (_ for _ in ()).throw(AssertionError("no hunter")))
        )
        self._region_of(tmp_path, scaffold, 5000, 6000)
        predictor = ChemicalStructurePredictor(tools=[])
        with caplog.at_level("INFO", logger="funsuite.chemical_structure"):
            pred = predictor.predict_bgc(_ripp_bgc(), antismash_dir=tmp_path, skip_bgc_map=True)

        assert pred.structure_route == "A_PARTIAL" and pred.status == TractabilityGate.STATUS_RIPP  # still routed, never dropped
        assert pred.metadata["ripp_hunter_method"] == "not_computed" and pred.metadata["engine"] == "ensemble"
        assert pred.raichu_details == {} and pred.predicted_structure_smiles is None
        assert pred.metadata["ripp_hunter_error"] == RIPP_HUNTER_NO_ANTISMASH_REGION_REASON
        assert pred.metadata["ripp_hunter_error"].startswith("skipped (")  # the producer's word for a tool that was not run
        assert "chemical_structure_warnings" not in pred.metadata and predictor.chemical_structure_warnings == []
        # the lookup's own reason is in the run log, so a skip is never silent
        assert any(reason in record.getMessage() for record in caplog.records)

    @pytest.mark.parametrize("case", ["evidence names a region the tree lacks", "unreadable region header"])
    def test_a_bgc_antismash_predicted_whose_region_cannot_be_read_stays_a_failure(self, tmp_path, monkeypatch, ripp_evidence, case):
        """T765: only a PROVED absence is a skip. A BGC whose own antiSMASH evidence names a region the tree has no file of, and a
        region file whose span cannot be read, are defects of the tree: the hunter did not run and the record says it FAILED, with the
        warning (the same cases `antismash_region_search` does not prove absent)."""
        monkeypatch.setattr(
            FungalRippPrecursorHunter, "hunt", staticmethod(lambda *a, **k: (_ for _ in ()).throw(AssertionError("no hunter")))
        )
        bgc = _ripp_bgc()
        if case == "evidence names a region the tree lacks":
            bgc = bgc.model_copy(
                update={
                    "tool_predictions": [
                        ToolEvidence(tool_name="antiSMASH_8", original_id="region001", raw_class="RiPP", start=1, end=1000)
                    ]
                }
            )
            self._region_of(tmp_path, "test_ripp_scaffold", 5000, 6000).rename(tmp_path / "test_ripp_scaffold.region007.gbk")
        else:  # two region files of the scaffold with no readable span: nothing proves the locus empty
            for number in (1, 2):
                (tmp_path / f"test_ripp_scaffold.region00{number}.gbk").write_text(
                    "LOCUS       test_ripp_scaffold      1000 bp    DNA     linear   CON 11-DEC-2025\n//\n", encoding="utf-8"
                )
        predictor = ChemicalStructurePredictor(tools=[])
        pred = predictor.predict_bgc(bgc, antismash_dir=tmp_path, skip_bgc_map=True)

        (warning,) = pred.metadata["chemical_structure_warnings"]
        assert warning["stage"] == "ripp-hunter" and warning["bgc_id"] == "BGC_RIPP_001" and warning["file"] is None
        assert warning["message"].startswith("RiPP precursor search not run, no antiSMASH region GenBank to read: ")
        assert pred.metadata["ripp_hunter_error"] == warning["message"] and not warning["message"].startswith("skipped (")
        assert predictor.chemical_structure_warnings == [warning]  # and in the report, once
        assert pred.metadata["ripp_hunter_method"] == "not_computed" and pred.raichu_details == {}

    def test_the_skip_is_the_text_chamois_and_bgc_mac_use(self):
        """One proof, one text: a reader tells a skip from a failure by the `skipped (` prefix, and the three tools say the same thing."""
        from funsuite_bgc_np.chemical_classification import BGC_MAC_NO_ANTISMASH_REGION_REASON, CHAMOIS_NO_ANTISMASH_REGION_REASON

        assert RIPP_HUNTER_NO_ANTISMASH_REGION_REASON == CHAMOIS_NO_ANTISMASH_REGION_REASON == BGC_MAC_NO_ANTISMASH_REGION_REASON

    def test_no_antismash_directory_is_the_reason_given(self, ripp_evidence):
        pred = ChemicalStructurePredictor(tools=[]).predict_bgc(_ripp_bgc(), skip_bgc_map=True)
        (warning,) = pred.metadata["chemical_structure_warnings"]
        assert warning["message"] == (
            "RiPP precursor search not run, no antiSMASH region GenBank to read: no antiSMASH directory given"
        )
        assert pred.metadata["ripp_hunter_method"] == "not_computed"
        assert pred.metadata["ripp_hunter_error"] == warning["message"]

    def test_skip_ripp_without_a_region_records_no_warning(self, tmp_path, ripp_evidence):
        """`--skip-ripp` is the person's choice, not a missing input: nothing to warn about."""
        self._region_of(tmp_path, "other_scaffold", 5000, 6000)
        predictor = ChemicalStructurePredictor(tools=[])
        pred = predictor.predict_bgc(_ripp_bgc(), antismash_dir=tmp_path, skip_bgc_map=True, skip_ripp=True)
        assert "chemical_structure_warnings" not in pred.metadata and predictor.chemical_structure_warnings == []
        assert pred.metadata["ripp_hunter_method"] == "not_computed"
        assert pred.metadata["ripp_hunter_error"] == "skipped (--skip-ripp)"  # the person's choice is named, not warned about

    def test_a_readable_region_records_nothing(self, tmp_path, ripp_evidence):
        create_synthetic_ripp_genbank(tmp_path)
        predictor = ChemicalStructurePredictor(tools=[])
        pred = predictor.predict_bgc(_ripp_bgc(), antismash_dir=tmp_path, skip_bgc_map=True)
        assert "chemical_structure_warnings" not in pred.metadata and predictor.chemical_structure_warnings == []
        assert pred.raichu_details["source_mode"] == "fungal_ripp_hunter" and "error" not in pred.raichu_details
        assert "ripp_hunter_error" not in pred.metadata  # the hunter ran: nothing to explain


# ------------------------------------------------------------------------------
# T372 (decision 42): with no antiSMASH region for the hunter, the record carries FunBGCeX's own RiPP precursor call
# ------------------------------------------------------------------------------

FUNBGCEX_FIXTURES = Path(__file__).parent / "fixtures" / "funbgcex"


def _funbgcex_call():
    from funsuite_bgc_np.consolidation.models import FunbgcexRippCall

    return FunbgcexRippCall.model_validate(
        {
            "funbgcex_bgc": "BGC2",
            "precursors": [{"locus_tag": "RIPP_PP_1", "length": 213, "repeated_sequence": "DEEPSKR", "repeat_count": 3}],
            "usty_homologues": [{"locus_tag": "USTY_1", "funbgcex_pfam": ["UstYa"], "homologue": {"name": "DUF3328 protein ApgYe", "accession": "FBGC00813", "identity": 30.0}}],
            "source_file": "x_analysis.csv",
            "method": "upstream:funbgcex@1.0.1",
        }
    )


class TestTheRecordCarriesFunbgcexsOwnRippCall:
    """A RiPP routed to the hunter (A_PARTIAL, FunBGCeX's `RiPP PP`) for which antiSMASH has no region: the hunter does not run
    (T355's warning stays), and the record carries FunBGCeX's own call, as the routing evidence read it, under
    `funbgcex_ripp_calls`. Nothing else of the record changes; a record whose hunter read a region carries none."""

    @pytest.fixture
    def ripp_with_call(self, monkeypatch):
        with_evidence(monkeypatch, [core("RIPP_PP_1", "FB:RiPP PP")], ripp_calls=[_funbgcex_call()])

    @staticmethod
    def _no_hunter(monkeypatch):
        monkeypatch.setattr(
            FungalRippPrecursorHunter, "hunt", staticmethod(lambda *a, **k: (_ for _ in ()).throw(AssertionError("no hunter")))
        )

    def test_no_region_carries_the_call_and_records_the_skip(self, tmp_path, monkeypatch, ripp_with_call):
        self._no_hunter(monkeypatch)
        pred = ChemicalStructurePredictor(tools=[]).predict_bgc(_ripp_bgc(), antismash_dir=tmp_path, skip_bgc_map=True)
        assert pred.funbgcex_ripp_calls == [_funbgcex_call()]
        # T765: antiSMASH predicted nothing here (no evidence, no region of the scaffold): the hunter is skipped, not failed, and says so
        assert "chemical_structure_warnings" not in pred.metadata
        assert pred.metadata["ripp_hunter_error"] == RIPP_HUNTER_NO_ANTISMASH_REGION_REASON
        # FunSuite computes nothing from the call: no hunter field, no engine credited, no structure
        assert pred.raichu_details == {} and pred.metadata["ripp_hunter_method"] == "not_computed"
        assert pred.metadata["engine"] == "ensemble" and pred.predicted_structure_smiles is None

    def test_nothing_else_of_the_record_changes(self, tmp_path, monkeypatch):
        """The same BGC with the same evidence but no FunBGCeX call: the two records differ in `funbgcex_ripp_calls` only."""
        self._no_hunter(monkeypatch)
        records = []
        for calls in ([_funbgcex_call()], []):
            with_evidence(monkeypatch, [core("RIPP_PP_1", "FB:RiPP PP")], ripp_calls=calls)
            records.append(ChemicalStructurePredictor(tools=[]).predict_bgc(_ripp_bgc(), antismash_dir=tmp_path, skip_bgc_map=True).model_dump())
        with_call, without = records
        assert with_call.pop("funbgcex_ripp_calls") == [_funbgcex_call().model_dump()]
        assert without.pop("funbgcex_ripp_calls") == []
        assert with_call == without

    def test_skip_ripp_without_a_region_still_carries_the_call(self, tmp_path, ripp_with_call):
        """`--skip-ripp` leaves the hunter out; FunBGCeX's call is a BGC Mining file read, not the hunter, so it is carried."""
        predictor = ChemicalStructurePredictor(tools=[])
        pred = predictor.predict_bgc(_ripp_bgc(), antismash_dir=tmp_path, skip_bgc_map=True, skip_ripp=True)
        assert pred.funbgcex_ripp_calls == [_funbgcex_call()]
        assert "chemical_structure_warnings" not in pred.metadata

    @pytest.mark.parametrize("skip_ripp", [False, True])
    def test_a_region_for_the_hunter_carries_no_call(self, tmp_path, ripp_with_call, skip_ripp):
        create_synthetic_ripp_genbank(tmp_path)
        pred = ChemicalStructurePredictor(tools=[]).predict_bgc(_ripp_bgc(), antismash_dir=tmp_path, skip_bgc_map=True, skip_ripp=skip_ripp)
        assert pred.funbgcex_ripp_calls is None

    def test_a_route_without_the_hunter_carries_no_call(self, tmp_path, monkeypatch):
        """An NRPS-like A_PARTIAL locus plans no hunter: its record never reads FunBGCeX's call (`None`), whatever the evidence holds."""
        from routing_testkit import nrps_like

        with_evidence(monkeypatch, [nrps_like("NRPSLIKE_1")], ripp_calls=[_funbgcex_call()])
        pred = ChemicalStructurePredictor(tools=[]).predict_bgc(_ripp_bgc(), antismash_dir=tmp_path, skip_bgc_map=True)
        assert pred.structure_route == "A_PARTIAL" and pred.funbgcex_ripp_calls is None

    def test_the_real_funbgcex_run_reaches_the_record(self, tmp_path, monkeypatch):
        """End to end on the real FunBGCeX 1.0.1 output of `tests/fixtures/funbgcex` (Af293 chromosome 6, its RiPP cluster BGC2):
        the routing evidence reads the core call and the precursor call from the analysis file, the route is A_PARTIAL, antiSMASH
        has no directory, and the record carries the call FunBGCeX wrote, word for word."""
        import shutil

        from funsuite_bgc_np.consolidation.models import MobilomeContext, ToolEvidence
        from funsuite_bgc_np.routing_evidence import RoutingEvidenceSources

        self._no_hunter(monkeypatch)
        funbgcex = tmp_path / "funbgcex"
        shutil.copytree(FUNBGCEX_FIXTURES, funbgcex, ignore=shutil.ignore_patterns("*.md", "*.py"))
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_002_NC_007199.1",
            scaffold="NC_007199.1",
            max_start=173570,
            max_end=176207,
            consensus_tier="Low",
            consensus_class="RiPP",
            genes=[],
            tool_predictions=[
                ToolEvidence(tool_name="FunBGCeX", original_id="BGC2", raw_class="RiPP PP", start=173570, end=176207, method="upstream:funbgcex@1.0.1")
            ],
            mobilome=MobilomeContext(),
        )
        predictor = ChemicalStructurePredictor(tools=[])
        pred = predictor.predict_bgc(bgc, skip_bgc_map=True, routing_sources=RoutingEvidenceSources(funbgcex_dir=funbgcex))
        assert pred.structure_route == "A_PARTIAL" and pred.status == TractabilityGate.STATUS_RIPP
        (call,) = pred.funbgcex_ripp_calls
        assert call.model_dump() == {
            "funbgcex_bgc": "BGC2",
            "precursors": [
                {
                    "locus_tag": "AFUA_6G00690",
                    "length": 213,
                    "repeated_sequence": "DEEPSPTTTCTETETPTPANYGDYGDYGNYGQYGDYGHYKR",
                    "repeat_count": 3,
                    "not_recorded": {},
                }
            ],
            "usty_homologues": [
                {
                    "locus_tag": "AFUA_6G00680",
                    "funbgcex_pfam": ["UstYa"],
                    "homologue": {"name": "DUF3328 protein ApgYe", "accession": "FBGC00813", "identity": 30.0},
                    "not_recorded": {},
                }
            ],
            "not_recorded": {},
            "source_file": "NC_007199.1_analysis.csv",
            "method": "upstream:funbgcex@1.0.1",
        }
        (warning,) = pred.metadata["chemical_structure_warnings"]
        assert warning["message"] == "RiPP precursor search not run, no antiSMASH region GenBank to read: no antiSMASH directory given"
        # the core the route read is FunBGCeX's precursor, the same protein the call names
        assert [c.locus_tag for c in pred.cores] == ["AFUA_6G00690"]

    def test_a_cluster_on_another_scaffold_gives_no_call(self, tmp_path, monkeypatch):
        """The span is a span of the BGC's scaffold: the same coordinates on another record hold none of FunBGCeX's proteins."""
        import shutil

        from funsuite_bgc_np.consolidation.models import MobilomeContext, ToolEvidence
        from funsuite_bgc_np.routing_evidence import RoutingEvidenceSources, harvest_core_evidence

        funbgcex = tmp_path / "funbgcex"
        shutil.copytree(FUNBGCEX_FIXTURES, funbgcex, ignore=shutil.ignore_patterns("*.md", "*.py"))
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_X",
            scaffold="NC_007198.1",
            max_start=173570,
            max_end=176207,
            consensus_tier="Low",
            consensus_class="RiPP",
            genes=[],
            tool_predictions=[ToolEvidence(tool_name="FunBGCeX", original_id="BGC2", raw_class="RiPP PP", start=173570, end=176207)],
            mobilome=MobilomeContext(),
        )
        assert harvest_core_evidence(bgc, RoutingEvidenceSources(funbgcex_dir=funbgcex)).funbgcex_ripp_calls == []


# ------------------------------------------------------------------------------
# T765: mutants of the skip rule (the hunter is skipped where antiSMASH predicted nothing, and only there)
# ------------------------------------------------------------------------------


def _skip_guard(module: types.ModuleType, directory: Path) -> None:
    """On a copy of the code: a BGC with no antiSMASH evidence and no region of its scaffold is skipped with no warning, and a BGC whose antiSMASH
    evidence names a region the tree lacks is a failure with the warning."""
    evidence = module._Evidence([core("RIPP_PP_1", "FB:RiPP PP")], [], [], [], [])
    module.ChemicalStructurePredictor._routing_evidence = lambda self, bgc, *a, **k: evidence
    skipped = module.ChemicalStructurePredictor(tools=[]).predict_bgc(_ripp_bgc(), antismash_dir=directory, skip_bgc_map=True)
    if skipped.metadata.get("ripp_hunter_error") != RIPP_HUNTER_NO_ANTISMASH_REGION_REASON or "chemical_structure_warnings" in skipped.metadata:
        raise AssertionError(f"a BGC antiSMASH did not predict is not skipped: {skipped.metadata}")
    named = _ripp_bgc().model_copy(
        update={"tool_predictions": [ToolEvidence(tool_name="antiSMASH_8", original_id="region001", raw_class="RiPP", start=1, end=1000)]}
    )
    failed = module.ChemicalStructurePredictor(tools=[]).predict_bgc(named, antismash_dir=directory, skip_bgc_map=True)
    message = failed.metadata.get("ripp_hunter_error") or ""
    if message.startswith("skipped (") or not failed.metadata.get("chemical_structure_warnings"):
        raise AssertionError(f"a BGC whose antiSMASH evidence names a region the tree lacks is skipped, not failed: {message!r}")


def test_the_skip_guard_passes_on_the_real_code(tmp_path):
    from funsuite_bgc_np import chemical_structure

    original = chemical_structure.ChemicalStructurePredictor._routing_evidence
    try:
        _skip_guard(chemical_structure, tmp_path)
    finally:
        chemical_structure.ChemicalStructurePredictor._routing_evidence = original


@pytest.mark.parametrize(
    ("old", "new"),
    [
        # every BGC without a region is skipped: a missing file of a named region too
        ("if search.antismash_predicted_nothing and search.region is None:", "if search.region is None:"),
        # nothing is skipped
        ("if search.antismash_predicted_nothing and search.region is None:", "if False:"),
        # skipped with a warning
        ("ripp_error = RIPP_HUNTER_NO_ANTISMASH_REGION_REASON\n", 'ripp_error = RIPP_HUNTER_NO_ANTISMASH_REGION_REASON\n                    warnings.append(chemical_structure_warning("ripp-hunter", ripp_error, bgc_id=bgc.consolidated_id))\n'),
        # another reason than CHAMOIS's
        ('RIPP_HUNTER_NO_ANTISMASH_REGION_REASON = "skipped (no antiSMASH region: antiSMASH predicted no BGC here)"', 'RIPP_HUNTER_NO_ANTISMASH_REGION_REASON = "no antiSMASH region"'),
    ],
)
def test_each_skip_mutant_fails_the_guard(tmp_path, old, new):
    from test_chemical_structure_paras import load_mutant

    def mutate(source: str) -> str:
        assert source.count(old) == 1, old
        return source.replace(old, new)

    mutant = load_mutant("chemical_structure", mutate)
    with pytest.raises(AssertionError):
        _skip_guard(mutant, tmp_path)
