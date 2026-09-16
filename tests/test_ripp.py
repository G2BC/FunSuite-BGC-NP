"""Unit tests for the Fungal RiPP (Ribosomal Peptide) Engine & Step 2 Integration."""

from __future__ import annotations

import tempfile
from pathlib import Path

from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.consolidation.models import ConsolidatedBGC
from funsuite_bgc_np.ripp import (
    FungalRippPrecursorHunter,
    RaichuRippRunner,
    predict_ripp_from_genbank,
)
from funsuite_bgc_np.step2_structure_predictor import Step2StructurePredictor, TractabilityGate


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


def test_predict_core_peptide_msdin():
    """Verify MSDIN leader detection and proline core peptide cleavage."""
    precursor = "MSDINATRLVPGATATRWGIGCNP"
    core, cleav, fam = FungalRippPrecursorHunter.predict_core_peptide(precursor, machinery=["POPB"])
    assert core == "RWGIGCNP"
    assert cleav == "prolyl_cleavage"
    assert "MSDIN" in fam


def test_predict_core_peptide_dikaritin():
    """Verify Dikaritin [KR]...[KR] basic cleavage detection."""
    # UstA precursor repeat: ...K-YAIGR-K...
    precursor = "MDLKSEAKYAIGRKSTAA"
    core, cleav, fam = FungalRippPrecursorHunter.predict_core_peptide(precursor, machinery=["DUF3328", "USTH"])
    assert core == "YAIG"
    assert cleav == "basic_cleavage"
    assert "Dikaritin" in fam


def test_predict_core_peptide_borosin():
    """Verify Borosin C-terminal repeat detection."""
    precursor = "MSAMETWVITVVGGVIGV"
    core, cleav, fam = FungalRippPrecursorHunter.predict_core_peptide(precursor, machinery=["METHYLTRANSFERASE"])
    assert core == "WVITVVGGVIGV"
    assert "Borosin" in fam


def test_raichu_ripp_runner_synthesis_and_svg():
    """Verify linear and cyclic peptide SMILES generation and SVG drawing."""
    with tempfile.TemporaryDirectory() as td:
        svg_file = Path(td) / "test_product.svg"
        res = RaichuRippRunner.synthesize_structure(
            core_peptide="RWGIGCNP",
            full_peptide="MSDINATRLVPGATATRWGIGCNP",
            gene_name="AMA_001",
            is_cyclic=True,
            output_svg_path=svg_file,
        )

        assert res["smiles"] is not None
        assert res["linear_smiles"] is not None
        assert len(res["cyclic_smiles"]) > 0
        assert res["is_cyclic"] is True
        assert res["core_peptide"] == "RWGIGCNP"
        assert svg_file.is_file()
        assert svg_file.stat().st_size > 0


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
        assert res["is_cyclic"] is True
        assert res["product_svg"] is not None


def test_step2_routes_ripp_cluster():
    """Verify Step 2 routes RiPP clusters to Tier A and generates structure prediction."""
    with tempfile.TemporaryDirectory() as td:
        tmp_p = Path(td)
        gbk = create_synthetic_ripp_genbank(tmp_p, include_msdin=True)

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
            mobilome=MobilomeContext(is_starship_linked=False),
        )

        # 1. Test TractabilityGate eligibility
        eligible, status = TractabilityGate.route_bgc(bgc)
        assert eligible is True
        assert status == TractabilityGate.STATUS_RIPP

        # 2. Test Step2StructurePredictor execution
        predictor = Step2StructurePredictor(tools=[])
        # Point to synthetic GBK via antismash_dir
        pred = predictor.predict_bgc(
            bgc,
            antismash_dir=tmp_p,
            skip_bgc_map=True,
        )

        assert pred.tractability_tier == "Tier A"
        assert pred.status == TractabilityGate.STATUS_RIPP
        assert pred.predicted_structure_smiles is not None
        assert pred.raichu_details.get("core_peptide") == "RWGIGCNP"
        assert pred.raichu_details.get("source_mode") == "fungal_ripp_hunter"
