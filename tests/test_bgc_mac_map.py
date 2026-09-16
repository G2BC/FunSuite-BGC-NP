"""Tests for BGC-MAC and BGC-MAP integration modules."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import torch

from funsuite_bgc_np.bgc_mac_map import (
    BIOSYNTHETIC_CLASSES,
    BgcMacMapRunner,
    check_bgc_annotation_assets,
    extract_bgc_sequences,
    get_checkpoint_paths,
    tokenize_smiles,
)


def test_tokenize_smiles():
    """Verify SMILES tokenizer maps characters to valid vocabulary tokens."""
    # Simple linear chain
    tokens1 = tokenize_smiles("CCCCCC")
    assert len(tokens1) == 6
    assert all(isinstance(t, int) for t in tokens1)

    # Heteroatoms, double bonds, parentheses
    tokens2 = tokenize_smiles("CC(=O)NC1C(O)C(O)C(CO)OC1O")
    assert len(tokens2) > 0
    assert all(isinstance(t, int) for t in tokens2)

    # Empty string
    assert tokenize_smiles("") == []


def test_biosynthetic_classes():
    """Verify the 6 standard biosynthetic classes modeled by BGC-MAC."""
    assert len(BIOSYNTHETIC_CLASSES) == 6
    assert "NRP" in BIOSYNTHETIC_CLASSES
    assert "Polyketide" in BIOSYNTHETIC_CLASSES
    assert "Terpene" in BIOSYNTHETIC_CLASSES
    assert "RiPP" in BIOSYNTHETIC_CLASSES
    assert "Saccharide" in BIOSYNTHETIC_CLASSES
    assert "Other" in BIOSYNTHETIC_CLASSES


def test_get_checkpoint_paths():
    """Verify resolution of checkpoint and model paths."""
    paths = get_checkpoint_paths()
    assert "mac_ckpt" in paths
    assert "map_ckpt" in paths
    assert "esm2_weights" in paths
    assert paths["mac_ckpt"].name == "MAC_default.ckpt"
    assert paths["map_ckpt"].name == "MAP_default.ckpt"
    assert "esm2_t33_650M_UR50D.pt" in paths["esm2_weights"].name


def test_check_bgc_annotation_assets():
    """Verify asset audit detects configured checkpoints."""
    status = check_bgc_annotation_assets()
    assert status["tool"] == "bgc_mac_map"
    assert isinstance(status["ready"], bool)
    assert "packages" in status
    assert "assets" in status
    assert "mac_default_ckpt" in status["assets"]
    assert "map_default_ckpt" in status["assets"]
    assert "esm2_650M_weights" in status["assets"]


def test_extract_bgc_sequences(tmp_path):
    """Verify sequence extraction from GenBank features."""
    sample_gbk = tmp_path / "test_cluster.gbk"
    sample_gbk.write_text(
        """LOCUS       test_cluster            1000 bp    DNA     linear   BCT 01-JAN-2025
FEATURES             Location/Qualifiers
     source          1..1000
                     /organism="Test organism"
     CDS             100..400
                     /locus_tag="GENE_001"
                     /translation="MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYF"
     CDS             500..800
                     /locus_tag="GENE_002"
                     /translation="MKWVTFISLLLLFSSAYSRGVFRRDTHKSEIAHRFKDLGEEHFK"
ORIGIN
        1 aaaaaaaaaa
//
"""
    )

    seqs = extract_bgc_sequences(sample_gbk)
    assert len(seqs) == 2
    assert seqs[0] == "MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYF"
    assert seqs[1] == "MKWVTFISLLLLFSSAYSRGVFRRDTHKSEIAHRFKDLGEEHFK"


def test_bgc_mac_runner_mocked():
    """Verify BGC-MAC and BGC-MAP runner methods with mocked models."""
    runner = BgcMacMapRunner(device="cpu", lazy_load=True)

    # Mock embedding
    dummy_emb = torch.randn(1, 3, 1280)
    runner.get_bgc_embedding = MagicMock(return_value=dummy_emb)

    # Mock MAC models (9 ensemble models)
    mock_models = []
    for _ in range(9):
        m = MagicMock()
        # forward returns (logits (1, 6), attn)
        dummy_logits = torch.tensor([[2.5, -1.0, 0.5, -3.0, 1.2, -0.5]])
        m.return_value = (dummy_logits, None)
        mock_models.append(m)
    runner.load_mac_ensemble = MagicMock(return_value=mock_models)

    res = runner.predict_class("/fake/path/cluster01.gbk")
    assert res["bgc_id"] == "cluster01"
    assert res["top_class"] == "NRP"
    assert res["confidence"] > 0.5
    assert len(res["probabilities"]) == 6

    # Mock MAP models (9 ensemble models)
    mock_map_models = []
    for _ in range(9):
        m = MagicMock()
        # forward returns (logit (1, 1), attn)
        dummy_map_logit = torch.tensor([[1.5]])
        m.return_value = (dummy_map_logit, None)
        mock_map_models.append(m)
    runner.load_map_ensemble = MagicMock(return_value=mock_map_models)

    map_res = runner.match_product("/fake/path/cluster01.gbk", "CC(=O)O")
    assert map_res["bgc_id"] == "cluster01"
    assert map_res["smiles"] == "CC(=O)O"
    assert 0.0 <= map_res["match_score"] <= 1.0

