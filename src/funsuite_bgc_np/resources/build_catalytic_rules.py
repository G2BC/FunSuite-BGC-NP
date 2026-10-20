"""Build the catalytic-site rules of BGC Annotate (T277) from their cited sources. A maintainer script: nothing imports
it and no run reads anything it reads; ``funsuite`` never runs it.

Usage (from the repository root, with the funsuite package importable and the network reachable)::

    python src/funsuite_bgc_np/resources/build_catalytic_rules.py \
        [--interproscan <InterProScan 6 install>] [--cache <dir>] [--fixture tests/fixtures/annotation/catalytic_integrity]

It reads, and never changes:

* the curation below (:data:`CURATION`): per rule, the family, the Pfam models, the sites, and the cited reference
  proteins with the residue each cites at each site and the source of that residue (an M-CSA entry, a UniProtKB
  feature with its evidence code, a paper by PubMed id), read on 2026-10-20;
* the Pfam models of the installed InterProScan (``data/pfam/<release>/pfam_a.hmm``; default:
  ``interproscan.interproscan_dir()``), the release of the InterProScan run BGC Annotate reads;
* UniProtKB: each reference's entry from UniSave at the pinned entry version (its flat-file text: entry name, organism,
  sequence version and sequence), and the entry's JSON (UniProtKB REST) to check that a cited UniProtKB feature is at the cited position;
* PubMed (E-utilities ``esummary``, no e-mail or tool parameter) for the title, journal and year of every cited PubMed id.

For each model it aligns each reference with HMMER's ``hmmalign`` (pyhmmer, :func:`~funsuite_bgc_np.bgc_annotate.
catalytic.align_to_model`, the annotator's own function), takes the match state each cited residue lands on, and
refuses a rule whose references disagree on a site's state, whose reference does not read ``competent``, or whose
reference with an essential residue mutated to alanine does not read ``degraded``. It writes, beside itself,
``catalytic_rules.yaml``, and into ``--fixture`` the rules' models (``pfam_rules.hmm.gz``, gzip with no time stamp) and the
references' sequences (``references.faa``) the unit tests read. The same inputs give the same bytes; the downloads are
cached under ``--cache`` (a re-run reads the cache: delete it to query again).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import yaml

from funsuite_bgc_np import catalytic_rules as cr
from funsuite_bgc_np.annotation_contract import sequence_key
from funsuite_bgc_np.bgc_annotate.catalytic import (
    COMPETENT,
    DEGRADED,
    align_to_model,
    aligner_version,
    assess,
    min_model_coverage,
    mutated,
)
from funsuite_bgc_np.interproscan import INTERPROSCAN_VERSION, interproscan_dir

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[2]
OUTPUT = HERE / cr.RULES_FILE
FIXTURE = REPOSITORY / "tests" / "fixtures" / "annotation" / "catalytic_integrity"
PFAM_RELEASE = "38.2"
RULES_VERSION = "1"
READ_ON = "2026-10-20"
UNISAVE_TEXT = "https://rest.uniprot.org/unisave/{accession}?format=txt&versions={version}"
UNIPROT_JSON = "https://rest.uniprot.org/uniprotkb/{accession}.json"
ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&retmode=json&id={ids}"
MCSA_ENTRY = "https://www.ebi.ac.uk/thornton-srv/m-csa/entry/{number}/"


def _mcsa(number: int, says: str) -> dict[str, Any]:
    return {"db": "M-CSA", "id": f"M{number:04d}", "url": MCSA_ENTRY.format(number=number), "says": says, "read": READ_ON}


def _uniprot(feature: str, position: int, says: str, evidence: str) -> dict[str, Any]:
    return {"db": "UniProtKB", "feature": feature, "position": position, "says": says, "evidence": evidence, "read": READ_ON}


def _paper(pubmed: str, says: str, **extra: str) -> dict[str, Any]:
    return {"db": "PubMed", "id": pubmed, "says": says, **extra, "read": READ_ON}


#: The curation: every residue a rule checks, with its source (read on 2026-10-20). ``sites``: per model, ``(id, label,
#: essential)``; ``extra_residues``: per ``(model, site)``, residues allowed besides those of the references, each with
#: its source. A reference's ``residues`` are the cited residues (``C352``), checked against its sequence.
CURATION: list[dict[str, Any]] = [
    {
        "id": "p450_heme_thiolate",
        "family": "cytochrome P450",
        "kind": "cofactor_ligand",
        "rationale": "The heme iron of every P450 is held by the thiolate of one cysteine, the axial ligand without which the "
        "heme is not bound as a P450's.",
        "models": {"PF00067": [("heme_cys", "heme-thiolate cysteine, the axial ligand of the heme iron", True)]},
        "references": [
            {
                "uniprot": "P23295",
                "entry_version": 138,
                "model": "PF00067",
                "residues": {"heme_cys": "C352"},
                "sources": [
                    _mcsa(473, "Cys352: activator, metal ligand (nitric oxide reductase P450nor of Fusarium oxysporum)"),
                    _uniprot("Binding site", 352, "heme; axial binding residue", "none given in the entry"),
                ],
            },
            {
                "uniprot": "P14779",
                "entry_version": 196,
                "model": "PF00067",
                "residues": {"heme_cys": "C401"},
                "sources": [
                    _uniprot("Binding site", 401, "heme; axial binding residue", "ECO:0000269 PubMed:10051560, 11695889, 11695892, 14653735"),
                    _mcsa(699, "Cys401 (cytochrome P450 BM-3)"),
                ],
            },
        ],
        "citations": [],
        "exceptions": [
            "P450cam (UniProtKB P00183, M-CSA M0133) is no reference: its Cys358 aligns to the same match state (411), but its "
            "alignment to PF00067 spans 48 % of the model (measured), so a bacterial P450 that divergent reads truncated_model.",
        ],
    },
    {
        "id": "alpha_beta_hydrolase_triad",
        "family": "alpha/beta-hydrolase",
        "kind": "catalytic",
        "rationale": "The nucleophile and the histidine of the nucleophile-histidine-acid triad; the acid is recorded, not "
        "decisive: Ollis et al. 1992 find only the histidine completely conserved, and the acid of haloalkane dehalogenase "
        "LinB (M-CSA M0467, Glu132) is not at the position of the other references' Asp.",
        "models": {
            "PF00561": [("nucleophile", "nucleophile of the catalytic triad", True), ("histidine", "histidine of the catalytic triad", True), ("acid", "acid of the catalytic triad", False)],
            "PF07859": [("nucleophile", "nucleophile of the catalytic triad", True), ("histidine", "histidine of the catalytic triad", True), ("acid", "acid of the catalytic triad", False)],
            "PF12697": [("nucleophile", "nucleophile of the catalytic triad", True), ("histidine", "histidine of the catalytic triad", True), ("acid", "acid of the catalytic triad", False)],
        },
        "references": [
            {
                "uniprot": "P52279",
                "entry_version": 108,
                "model": "PF00561",
                "residues": {"nucleophile": "S110", "histidine": "H294", "acid": "D266"},
                "sources": [
                    _uniprot("Active site", 110, "Nucleophile", "ECO:0000269 PubMed:9427736"),
                    _uniprot("Active site", 266, "(triad acid)", "ECO:0000269 PubMed:9427736"),
                    _uniprot("Active site", 294, "Proton donor", "ECO:0000269 PubMed:9427736"),
                    _mcsa(412, "Ser110, Asp266, His294 (prolyl aminopeptidase)"),
                ],
            },
            {
                "uniprot": "P22643",
                "entry_version": 127,
                "model": "PF00561",
                "residues": {"nucleophile": "D124", "histidine": "H289", "acid": "D260"},
                "sources": [
                    _mcsa(415, "Asp124, Asp260, His289 (haloalkane dehalogenase, subfamily 1)"),
                    _uniprot("Active site", 124, "Nucleophile", "none given in the entry"),
                ],
            },
            {
                "uniprot": "O31243",
                "entry_version": 105,
                "model": "PF00561",
                "residues": {"nucleophile": "D107", "histidine": "H275", "acid": "D246"},
                "sources": [
                    _mcsa(847, "Asp107, Asp246, His275 (epoxide hydrolase)"),
                    _uniprot("Active site", 107, "Nucleophile", "ECO:0007829 PDB:1EHY"),
                ],
            },
            {
                "uniprot": "O68884",
                "entry_version": 87,
                "model": "PF07859",
                "residues": {"nucleophile": "S202", "histidine": "H338", "acid": "D308"},
                "sources": [_mcsa(453, "Ser202, Asp308, His338 (brefeldin A esterase)")],
            },
            {
                "uniprot": "Q75WN8",
                "entry_version": 137,
                "model": "PF12697",
                "residues": {"nucleophile": "S111", "histidine": "H264", "acid": "D236"},
                "sources": [_mcsa(437, "Ser111, Asp236, His264 (2,6-dioxo-6-phenylhexa-3-enoate hydrolase)")],
            },
        ],
        "citations": [
            _paper(
                "1409539",
                "Only the histidine in the nucleophile-histidine-acid catalytic triad is completely conserved, with the "
                "nucleophile and acid loops accommodating more than one type of amino acid (abstract).",
            ),
            _mcsa(467, "Asp108, Glu132, His272 (haloalkane dehalogenase, subfamily 2, LinB): measured, its Glu132 aligns to "
                  "PF00561 match state 101, not to the state of the other references' acid"),
        ],
        "exceptions": [
            "A cysteine nucleophile is not allowed: no reference of the three models has one.",
        ],
    },
    {
        "id": "sdr_tyr_lys",
        "family": "short-chain dehydrogenase/reductase (SDR)",
        "kind": "catalytic",
        "rationale": "The tyrosine and lysine of the YxxxK motif of the SDR active site; the serine of the Ser-Tyr-Lys triad is "
        "recorded, not decisive.",
        "models": {
            "PF00106": [("serine", "serine of the catalytic tetrad", False), ("tyrosine", "catalytic tyrosine (YxxxK)", True), ("lysine", "lysine of the YxxxK motif", True)],
            "PF13561": [("serine", "serine of the catalytic tetrad", False), ("tyrosine", "catalytic tyrosine (YxxxK)", True), ("lysine", "lysine of the YxxxK motif", True)],
        },
        "references": [
            {
                "uniprot": "P00334",
                "entry_version": 232,
                "model": "PF00106",
                "residues": {"serine": "S140", "tyrosine": "Y153", "lysine": "K157"},
                "sources": [
                    _uniprot("Active site", 153, "Proton acceptor", "ECO:0000269 PubMed:15581900"),
                    _uniprot("Binding site", 140, "substrate", "ECO:0000269 PubMed:15581900"),
                    _uniprot("Binding site", 157, "NAD(+)", "ECO:0000269 PubMed:15581900"),
                    _mcsa(255, "Ser140, Tyr153, Lys157, Asn109 (alcohol dehydrogenase, SDR type)"),
                ],
            },
            {
                "uniprot": "P11348",
                "entry_version": 173,
                "model": "PF00106",
                "residues": {"tyrosine": "Y147", "lysine": "K151"},
                "sources": [_mcsa(491, "Tyr147, Lys151 (6,7-dihydropteridine reductase)")],
            },
            {
                "uniprot": "P97852",
                "entry_version": 188,
                "model": "PF00106",
                "residues": {"tyrosine": "Y164", "lysine": "K168"},
                "sources": [
                    _mcsa(470, "Tyr164, Lys168 ((3R)-hydroxyacyl-CoA dehydrogenase)"),
                    _uniprot("Binding site", 164, "NADH", "ECO:0000269 PubMed:12517343"),
                    _uniprot("Binding site", 168, "NADH", "ECO:0000269 PubMed:12517343"),
                ],
            },
            {
                "uniprot": "Q12634",
                "entry_version": 158,
                "model": "PF13561",
                "residues": {"serine": "S164", "tyrosine": "Y178", "lysine": "K182"},
                "sources": [
                    _mcsa(891, "Ser164, Tyr178, Lys182, Tyr223 (tetrahydroxynaphthalene reductase of Pyricularia oryzae)"),
                    _uniprot("Active site", 178, "Proton acceptor", "ECO:0000269 PubMed:11342131, 8939741"),
                ],
            },
            {
                "uniprot": "O76290",
                "entry_version": 137,
                "model": "PF13561",
                "residues": {"tyrosine": "Y174", "lysine": "K178"},
                "sources": [
                    _mcsa(237, "Tyr174, Asp161, Arg14 (pteridine reductase)"),
                    _uniprot("Active site", 174, "Proton donor/acceptor", "ECO:0007829 PDB:2C7V"),
                    _uniprot("Binding site", 178, "NADP(+)", "ECO:0007829 PDB:2VZ0, 2WD7"),
                ],
            },
        ],
        "citations": [
            _paper(
                "11976334",
                "This extends the previously recognized catalytic triad of Ser-Tyr-Lys residues to form a tetrad of "
                "Asn-Ser-Tyr-Lys in the majority of characterized short-chain dehydrogenases/reductase enzymes (abstract).",
            ),
        ],
        "exceptions": [
            "Enoyl-ACP reductases of the FabI type (UniProtKB P0AEK4, M-CSA M0606: Tyr156 and Lys163, Tyr-X6-Lys) carry their "
            "tyrosine elsewhere: measured, FabI's Tyr156 aligns to PF13561 match state 140, not 143, so such a protein reads "
            "degraded.",
        ],
    },
    {
        "id": "fad_class_a_monooxygenase",
        "family": "class A flavoprotein monooxygenase (FAD-dependent)",
        "kind": "cofactor_binding_motif",
        "rationale": "The three glycines of the GxGxxG pyrophosphate-binding motif and the conserved Asp-Gly pair, which bind "
        "and hold the FAD of a class A flavoprotein monooxygenase.",
        "models": {
            "PF01494": [
                ("gxgxxg_gly1", "first glycine of the GxGxxG FAD-pyrophosphate motif", True),
                ("gxgxxg_gly2", "second glycine of the GxGxxG FAD-pyrophosphate motif", True),
                ("gxgxxg_gly3", "third glycine of the GxGxxG FAD-pyrophosphate motif", True),
                ("dg_asp", "aspartate of the conserved DG pair", True),
                ("dg_gly", "glycine of the conserved DG pair", True),
            ]
        },
        "references": [
            {
                "uniprot": "P20586",
                "entry_version": 161,
                "model": "PF01494",
                "residues": {"gxgxxg_gly1": "G9", "gxgxxg_gly2": "G11", "gxgxxg_gly3": "G14", "dg_asp": "D159", "dg_gly": "G160"},
                "sources": [
                    _paper(
                        "23443084",
                        "Residues numbered as in PHBH of Pseudomonas aeruginosa: \"The pyrophosphate group motif, GxGxxG(x)16-19D(E) "
                        "(PHBH 9-27)\"; \"An aspartate-glycine pair at positions 159 and 160 ... has proved to be both conserved and "
                        "involved in FAD and NAD(P)H pyrophosphate binding\" (full text, PMC3546652, CC BY 3.0).",
                    ),
                    _uniprot("Binding site", 13, "FAD (the S of GAGPSG)", "ECO:0000269 PubMed:11805318, 15924424, 31639299, 7939628"),
                ],
            },
            {
                "uniprot": "P00438",
                "entry_version": 140,
                "model": "PF01494",
                "residues": {"gxgxxg_gly1": "G9", "gxgxxg_gly2": "G11", "gxgxxg_gly3": "G14", "dg_asp": "D159", "dg_gly": "G160"},
                "sources": [
                    _paper(
                        "9385648",
                        "PHBH of Pseudomonas fluorescens: \"The conserved amino acids Asp 159, Gly 160, and Arg 166 are necessary for "
                        "maintaining the structure\" (abstract).",
                    ),
                    _uniprot("Binding site", 13, "FAD (the S of GAGPSG)", "ECO:0000269 PubMed:10025942, 10493859, 2553983, 2819062"),
                ],
            },
        ],
        "citations": [],
        "exceptions": [],
    },
    {
        "id": "bvmo_fmo_motif",
        "family": "flavin-containing monooxygenase / Baeyer-Villiger monooxygenase (class B)",
        "kind": "catalytic_motif",
        "rationale": "The histidine of the FxGxxxH fingerprint that BVMOs (FXGXXXHXXXW(P/D)) and FMOs (FXGXXXHXXX(Y/F)) share; "
        "its replacement leaves almost no activity. The motif's phenylalanine and glycine are recorded, not decisive.",
        "models": {
            "PF00743": [
                ("motif_phe", "phenylalanine of the FxGxxxH fingerprint", False),
                ("motif_gly", "glycine of the FxGxxxH fingerprint", False),
                ("motif_his", "histidine of the FxGxxxH fingerprint", True),
            ]
        },
        "references": [
            {
                "uniprot": "Q93TJ5",
                "entry_version": 92,
                "model": "PF00743",
                "residues": {"motif_phe": "F290", "motif_gly": "G292", "motif_his": "H296"},
                "sources": [
                    _uniprot("Mutagenesis", 296, "H->A: Almost no activity", "ECO:0000269 PubMed:11997015"),
                    {"db": "motif", "says": "FKGPMFHSAQWD at 290-301, the FXGXXXHXXXW(P/D) fingerprint of PubMed:11997015", "read": READ_ON},
                ],
            },
            {
                "uniprot": "Q47PU3",
                "entry_version": 134,
                "model": "PF00743",
                "residues": {"motif_phe": "F167", "motif_gly": "G169", "motif_his": "H173"},
                "sources": [{"db": "motif", "says": "FAGNLYHTGNWP at 167-178, the FXGXXXHXXXW(P/D) fingerprint of PubMed:11997015", "read": READ_ON}],
            },
            {
                "uniprot": "P12015",
                "entry_version": 88,
                "model": "PF00743",
                "residues": {"motif_phe": "F158", "motif_gly": "G160", "motif_his": "H164"},
                "sources": [{"db": "motif", "says": "FKGELHHTSRWP at 158-169, the FXGXXXHXXXW(P/D) fingerprint of PubMed:11997015", "read": READ_ON}],
            },
        ],
        "citations": [
            _paper(
                "11997015",
                "we have uncovered a BVMO-identifying sequence motif: FXGXXXHXXXW(P/D). Studies with site-directed mutants of "
                "4-hydroxyacetophenone monooxygenase ... suggest that this fingerprint sequence is critically involved in "
                "catalysis ... FMOs contain an almost identical sequence motif ...: FXGXXXHXXX(Y/F) (abstract).",
            ),
        ],
        "exceptions": [],
    },
    {
        "id": "class_i_terpene_synthase_metal",
        "family": "class I terpene synthase (fungal)",
        "kind": "metal_ligand",
        "rationale": "The first aspartate of the DDxx(D/E) motif and the three metal ligands of the NSE/DTE motif, which hold the "
        "three Mg2+ ions that ionize the prenyl diphosphate; the fifth residue of DDxx(D/E) is recorded, not decisive.",
        "models": {
            "PF19086": [
                ("ddxxd_asp1", "first aspartate of the DDxx(D/E) motif (Mg2+ ligand)", True),
                ("ddxxd_last", "fifth residue of the DDxx(D/E) motif", False),
                ("nse_1", "first metal ligand of the NSE/DTE motif (N or D)", True),
                ("nse_2", "second metal ligand of the NSE/DTE motif (S or T)", True),
                ("nse_3", "third metal ligand of the NSE/DTE motif (E)", True),
            ],
            "PF06330": [
                ("ddxxd_asp1", "first aspartate of the DDxx(D/E) motif (Mg2+ ligand)", True),
                ("ddxxd_last", "fifth residue of the DDxx(D/E) motif", False),
                ("nse_1", "first metal ligand of the NSE/DTE motif (N or D)", True),
                ("nse_2", "second metal ligand of the NSE/DTE motif (S or T)", True),
                ("nse_3", "third metal ligand of the NSE/DTE motif (E)", True),
            ],
        },
        "extra_residues": {
            ("PF19086", "nse_1"): {"D": "PubMed:17996718 (the plant-like DTE form of the motif)"},
            ("PF19086", "nse_2"): {"T": "PubMed:17996718 (the plant-like DTE form of the motif)"},
            ("PF19086", "ddxxd_last"): {"D": "PubMed:17996718 (DDXX(D/E))"},
            ("PF06330", "nse_1"): {"D": "PubMed:17996718 (the plant-like DTE form of the motif)"},
            ("PF06330", "nse_2"): {"T": "PubMed:17996718 (the plant-like DTE form of the motif)"},
            ("PF06330", "ddxxd_last"): {"E": "PubMed:17996718 (DDXX(D/E))"},
        },
        "references": [
            {
                "uniprot": "Q9UR08",
                "entry_version": 87,
                "model": "PF19086",
                "residues": {"ddxxd_asp1": "D90", "ddxxd_last": "E94", "nse_1": "N219", "nse_2": "S223", "nse_3": "E227"},
                "sources": [
                    _uniprot("Binding site", 90, "Mg(2+)", "ECO:0000269 PubMed:17261032, 18385128"),
                    _uniprot("Binding site", 219, "Mg(2+)", "ECO:0000269 PubMed:17261032, 18385128"),
                    _uniprot("Binding site", 223, "Mg(2+)", "ECO:0000269 PubMed:17261032, 18385128"),
                    _uniprot("Binding site", 227, "Mg(2+)", "ECO:0000269 PubMed:17261032, 18385128"),
                    {"db": "motif", "says": "D(90)DLLE: the DDXX(D/E) motif of PubMed:17996718; E94 is its fifth residue", "read": READ_ON},
                ],
            },
            {
                "uniprot": "Q55012",
                "entry_version": 113,
                "model": "PF19086",
                "residues": {"ddxxd_asp1": "D80", "ddxxd_last": "D84", "nse_1": "N219", "nse_2": "S223", "nse_3": "E227"},
                "sources": [_mcsa(89, "Asp80, Asp84, Asn219, Ser223, Glu227 (pentalenene synthase)")],
            },
            {
                "uniprot": "P13513",
                "entry_version": 106,
                "model": "PF06330",
                "residues": {"ddxxd_asp1": "D100", "ddxxd_last": "D104", "nse_1": "N225", "nse_2": "S229", "nse_3": "E233"},
                "sources": [
                    _uniprot("Binding site", 100, "Mg(2+)", "ECO:0000269 PubMed:17996718"),
                    _uniprot("Binding site", 225, "Mg(2+)", "ECO:0000269 PubMed:15835903, 16171386, 17996718"),
                    _uniprot("Binding site", 229, "Mg(2+)", "ECO:0000269 PubMed:15835903, 16171386, 17996718"),
                    _uniprot("Binding site", 233, "Mg(2+)", "ECO:0000269 PubMed:15835903, 16171386, 17996718"),
                    _mcsa(262, "Asp100 (trichodiene synthase)"),
                ],
            },
        ],
        "citations": [
            _paper(
                "17996718",
                "Trichodiene synthase ... contains two metal ion-binding motifs required for the cyclization of farnesyl "
                "diphosphate: the \"aspartate-rich\" motif D(100)DXX(D/E) ... and the \"NSE/DTE\" motif N(225)DXXSXXXE that "
                "chelates Mg2+B ... the fungal NSE motif is progressively converted into a plant-like DDXXTXXXE motif ... Each "
                "catalytically active mutant generates a different distribution of sesquiterpene products (abstract).",
            ),
        ],
        "exceptions": [],
    },
    {
        "id": "duf3328_hxxhc",
        "family": "DUF3328 (UstYa) copper-dependent oxidase",
        "kind": "metal_ligand",
        "rationale": "The histidines and cysteines of the two HxxHC motifs, the binuclear copper site of the DUF3328 enzymes; "
        "alanine at any of them left no activity.",
        "models": {
            "PF11807": [
                ("hxxhc1_his1", "first histidine of HxxHC motif 1", True),
                ("hxxhc1_his2", "second histidine of HxxHC motif 1", True),
                ("hxxhc1_cys", "cysteine of HxxHC motif 1", True),
                ("hxxhc2_his1", "first histidine of HxxHC motif 2", True),
                ("hxxhc2_his2", "second histidine of HxxHC motif 2", True),
                ("hxxhc2_cys", "cysteine of HxxHC motif 2", True),
            ]
        },
        "references": [
            {
                "uniprot": "A0A0U1LR74",
                "entry_version": 30,
                "model": "PF11807",
                "residues": {
                    "hxxhc1_his1": "H146",
                    "hxxhc1_his2": "H149",
                    "hxxhc1_cys": "C150",
                    "hxxhc2_his1": "H176",
                    "hxxhc2_his2": "H179",
                    "hxxhc2_cys": "C180",
                },
                "sources": [
                    _paper(
                        "40847539",
                        "CctR: \"To confirm the functional importance of the HxxHC(x)n HxxHC motif, we generated point mutants by "
                        "substituting the conserved histidine and cysteine residues with alanine. As expected, these mutants "
                        "completely lost enzymatic activity\" (full text, PMC12435403, CC BY 4.0).",
                    ),
                    _uniprot("Motif", 146, "HXXHC 1 (146-150)", "ECO:0000250 UniProtKB:B8NM67"),
                    _uniprot("Motif", 176, "HXXHC 2 (176-180)", "ECO:0000250 UniProtKB:B8NM67"),
                ],
            },
            {
                "uniprot": "B8NM67",
                "entry_version": 62,
                "model": "PF11807",
                "residues": {
                    "hxxhc1_his1": "H165",
                    "hxxhc1_his2": "H168",
                    "hxxhc1_cys": "C169",
                    "hxxhc2_his1": "H192",
                    "hxxhc2_his2": "H195",
                    "hxxhc2_cys": "C196",
                },
                "sources": [
                    _uniprot("Motif", 165, "HXXHC 1 (165-169)", "ECO:0000305 PubMed:26703898"),
                    _uniprot("Motif", 192, "HXXHC 2 (192-196)", "ECO:0000305 PubMed:26703898"),
                ],
            },
        ],
        "citations": [],
        "exceptions": [],
    },
    {
        "id": "abc_nbd_atpase",
        "family": "ABC transporter nucleotide-binding domain",
        "kind": "catalytic",
        "rationale": "The lysine of the Walker A motif and the catalytic glutamate next to the Walker B motif of each "
        "nucleotide-binding domain; replacing either left no ATPase activity in BmrA. A domain without them is a degenerate "
        "site (degraded), which a transporter can carry.",
        "models": {
            "PF00005": [
                ("walker_a_lys", "lysine of the Walker A motif", True),
                ("catalytic_glu", "catalytic glutamate next to the Walker B motif", True),
            ]
        },
        "references": [
            {
                "uniprot": "O06967",
                "entry_version": 169,
                "model": "PF00005",
                "residues": {"walker_a_lys": "K380", "catalytic_glu": "E504"},
                "sources": [
                    _uniprot("Mutagenesis", 380, "K->A: Complete loss of ATPase activity", "ECO:0000269 PubMed:15182191"),
                    _uniprot("Mutagenesis", 504, "E->A, C, D, Q, S: Complete loss of ATPase activity", "ECO:0000269 PubMed:12968023"),
                ],
            },
            {
                "uniprot": "P02915",
                "entry_version": 167,
                "model": "PF00005",
                "residues": {"walker_a_lys": "K45", "catalytic_glu": "E179"},
                "sources": [
                    _uniprot("Binding site", 45, "ATP", "ECO:0000269 PubMed:9872322"),
                    {"db": "motif", "says": "E179 is the glutamate next to HisP's Walker B motif (LLFD178E179), the residue PubMed:12968023 shows to be the catalytic base in BmrA", "read": READ_ON},
                ],
            },
        ],
        "citations": [
            _paper("12968023", "The conserved glutamate residue adjacent to the Walker-B motif is the catalytic base for ATP hydrolysis in the ATP-binding cassette transporter BmrA (title; Glu504 mutated to Asp, Ala, Gln, Ser and Cys: all fully devoid of ATPase activity, abstract)."),
            _paper("6329717", "Walker et al. 1982: the nucleotide-binding fold of ATP-requiring enzymes (abstract read; the motif's letters are not quoted from it)."),
        ],
        "exceptions": [],
    },
    {
        "id": "zn2cys6_zinc_cluster",
        "family": "Zn(II)2Cys6 binuclear cluster DNA-binding domain",
        "kind": "structural_metal",
        "rationale": "The six cysteines that hold the two zinc ions of the binuclear cluster. Not an enzyme: competent means the "
        "cluster's ligands are all there (the TF annotator, T276, checks the cysteine spacing as text).",
        "models": {"PF00172": [(f"cys{i}", f"zinc-ligand cysteine {i} of the Zn2Cys6 cluster", True) for i in range(1, 7)]},
        "references": [
            {
                "uniprot": "P04386",
                "entry_version": 225,
                "model": "PF00172",
                "residues": {"cys1": "C11", "cys2": "C14", "cys3": "C21", "cys4": "C28", "cys5": "C31", "cys6": "C38"},
                "sources": [
                    _uniprot("Binding site", position, "Zn(2+)", "ECO:0000269 PubMed:18611375; PDB:3COQ")
                    for position in (11, 14, 21, 28, 31, 38)
                ],
            }
        ],
        "citations": [],
        "exceptions": [],
    },
    {
        "id": "subtilase_triad",
        "family": "subtilase (peptidase S8)",
        "kind": "catalytic",
        "rationale": "The Asp-His-Ser charge-relay triad of the subtilisin-like serine peptidases.",
        "models": {"PF00082": [("aspartate", "aspartate of the charge-relay triad", True), ("histidine", "histidine of the charge-relay triad", True), ("serine", "serine nucleophile of the charge-relay triad", True)]},
        "references": [
            {
                "uniprot": "P00782",
                "entry_version": 189,
                "model": "PF00082",
                "residues": {"aspartate": "D139", "histidine": "H171", "serine": "S328"},
                "sources": [
                    _uniprot("Active site", 139, "Charge relay system", "ECO:0000269 PubMed:5249818"),
                    _uniprot("Active site", 171, "Charge relay system", "ECO:0000269 PubMed:5249818"),
                    _uniprot("Active site", 328, "Charge relay system", "ECO:0000269 PubMed:5249818"),
                    _mcsa(723, "Asp139, His171, Ser328, Asn262 (subtilisin)"),
                ],
            }
        ],
        "citations": [],
        "exceptions": [
            "Sedolisins (peptidase S53, UniProtKB P42790, M-CSA M0380: Ser-Glu-Asp) align to PF00082 over 65 % of the model "
            "(measured) and their Glu295 and Asp299 on no match state: such a protein reads truncated_model.",
        ],
    },
    {
        "id": "prolyl_oligopeptidase_triad",
        "family": "prolyl oligopeptidase family (peptidase S9)",
        "kind": "catalytic",
        "rationale": "The Ser-Asp-His charge-relay triad of the S9 serine peptidases.",
        "models": {"PF00326": [("serine", "serine nucleophile of the charge-relay triad", True), ("aspartate", "aspartate of the charge-relay triad", True), ("histidine", "histidine of the charge-relay triad", True)]},
        "references": [
            {
                "uniprot": "P23687",
                "entry_version": 170,
                "model": "PF00326",
                "residues": {"serine": "S554", "aspartate": "D641", "histidine": "H680"},
                "sources": [
                    _uniprot("Active site", 554, "Charge relay system", "ECO:0000269 PubMed:1900195"),
                    _uniprot("Active site", 680, "Charge relay system", "ECO:0000269 PubMed:2064618"),
                    _mcsa(901, "Ser554, Asp641, His680, Tyr473 (prolyl oligopeptidase)"),
                ],
            },
            {
                "uniprot": "P27487",
                "entry_version": 251,
                "model": "PF00326",
                "residues": {"serine": "S630", "aspartate": "D708", "histidine": "H740"},
                "sources": [_mcsa(169, "Ser630, Asp708, His740, Tyr547, Tyr631 (dipeptidyl peptidase IV)")],
            },
        ],
        "citations": [],
        "exceptions": [],
    },
    {
        "id": "plp_schiff_base_lysine",
        "family": "pyridoxal 5'-phosphate (PLP)-dependent enzyme",
        "kind": "cofactor_ligand",
        "rationale": "The lysine that forms the internal aldimine (Schiff base) with PLP, the cofactor's covalent anchor in "
        "every fold-type of these models.",
        "models": {
            accession: [("schiff_base_lys", "lysine forming the Schiff base with PLP", True)]
            for accession in ("PF00155", "PF00202", "PF00266", "PF00291", "PF01212", "PF01041", "PF00282")
        },
        "references": [
            {"uniprot": "P00509", "entry_version": 222, "model": "PF00155", "residues": {"schiff_base_lys": "K246"},
             "sources": [_uniprot("Modified residue", 246, "N6-(pyridoxal phosphate)lysine", "ECO:0000269 PubMed:11148029, 1993208, 3298240, 9891001"), _mcsa(777, "Lys246 (aspartate transaminase)")]},
            {"uniprot": "P12998", "entry_version": 190, "model": "PF00155", "residues": {"schiff_base_lys": "K236"},
             "sources": [_uniprot("Modified residue", 236, "N6-(pyridoxal phosphate)lysine", "ECO:0000269 PubMed:10642176, 16557306"), _mcsa(430, "Lys236 (8-amino-7-oxononanoate synthase)")]},
            {"uniprot": "P37821", "entry_version": 131, "model": "PF00155", "residues": {"schiff_base_lys": "K273"},
             "sources": [_uniprot("Modified residue", 273, "N6-(pyridoxal phosphate)lysine", "ECO:0000269 PubMed:10610793, 9398277"), _mcsa(418, "Lys273 (1-aminocyclopropane-1-carboxylate synthase)")]},
            {"uniprot": "P04181", "entry_version": 253, "model": "PF00202", "residues": {"schiff_base_lys": "K292"},
             "sources": [_uniprot("Modified residue", 292, "N6-(pyridoxal phosphate)lysine", "ECO:0000269 PubMed:3754226"), _mcsa(929, "Lys292 (ornithine aminotransferase)")]},
            {"uniprot": "P12995", "entry_version": 200, "model": "PF00202", "residues": {"schiff_base_lys": "K274"},
             "sources": [_uniprot("Modified residue", 274, "N6-(pyridoxal phosphate)lysine", "ECO:0000269 PubMed:12379100, 14756557"), _mcsa(249, "Lys274 (adenosylmethionine--8-amino-7-oxononanoate transaminase)")]},
            {"uniprot": "P23721", "entry_version": 209, "model": "PF00266", "residues": {"schiff_base_lys": "K198"},
             "sources": [_mcsa(424, "Lys198 (phosphoserine transaminase)"), _uniprot("Modified residue", 198, "N6-(pyridoxal phosphate)lysine", "none given in the entry")]},
            {"uniprot": "P77444", "entry_version": 199, "model": "PF00266", "residues": {"schiff_base_lys": "K226"},
             "sources": [_mcsa(855, "Lys226 (cysteine desulfurase)"), _uniprot("Modified residue", 226, "N6-(pyridoxal phosphate)lysine", "none given in the entry")]},
            {"uniprot": "P35520", "entry_version": 256, "model": "PF00291", "residues": {"schiff_base_lys": "K119"},
             "sources": [_uniprot("Modified residue", 119, "N6-(pyridoxal phosphate)lysine", "ECO:0000269 PubMed:11483494, 12173932"), _mcsa(713, "Lys119 (cystathionine beta-synthase)")]},
            {"uniprot": "P04968", "entry_version": 210, "model": "PF00291", "residues": {"schiff_base_lys": "K62"},
             "sources": [_uniprot("Modified residue", 62, "N6-(pyridoxal phosphate)lysine", "ECO:0000269 PubMed:9562556"), _mcsa(886, "Lys62 (threonine ammonia-lyase)")]},
            {"uniprot": "O59791", "entry_version": 162, "model": "PF00291", "residues": {"schiff_base_lys": "K57"},
             "sources": [_uniprot("Modified residue", 57, "N6-(pyridoxal phosphate)lysine; alternate", "ECO:0000269 PubMed:19155267, 19640845"), _mcsa(330, "Lys57 (serine racemase of Schizosaccharomyces pombe)")]},
            {"uniprot": "P09367", "entry_version": 189, "model": "PF00291", "residues": {"schiff_base_lys": "K41"},
             "sources": [_uniprot("Modified residue", 41, "N6-(pyridoxal phosphate)lysine", "ECO:0000269 PubMed:14596599, 2228555, 2660911"), _mcsa(186, "Lys41 (L-serine ammonia-lyase)")]},
            {"uniprot": "P28796", "entry_version": 115, "model": "PF01212", "residues": {"schiff_base_lys": "K266"},
             "sources": [_mcsa(410, "Lys266 (tryptophanase)"), _uniprot("Modified residue", 266, "N6-(pyridoxal phosphate)lysine", "none given in the entry")]},
            {"uniprot": "P31013", "entry_version": 143, "model": "PF01212", "residues": {"schiff_base_lys": "K257"},
             "sources": [_mcsa(933, "Lys257 (tyrosine phenol-lyase)"), _uniprot("Modified residue", 257, "N6-(pyridoxal phosphate)lysine", "none given in the entry")]},
            {"uniprot": "O52552", "entry_version": 117, "model": "PF01041", "residues": {"schiff_base_lys": "K188"},
             "sources": [_mcsa(419, "Lys188 (3-amino-5-hydroxybenzoate synthase)"), _uniprot("Modified residue", 188, "N6-(pyridoxal phosphate)lysine", "none given in the entry")]},
            {"uniprot": "P20711", "entry_version": 227, "model": "PF00282", "residues": {"schiff_base_lys": "K303"},
             "sources": [_uniprot("Modified residue", 303, "N6-(pyridoxal phosphate)lysine", "ECO:0000269 PubMed:22143761")]},
        ],
        "citations": [],
        "exceptions": [
            "GABA aminotransferase (UniProtKB P80147, M-CSA M0854): measured, its Lys357 falls on no match state of PF00202 "
            "(an insertion), so such a protein reads degraded.",
            "Kynureninase (UniProtKB P83788, M-CSA M0742): its PF01041 alignment spans 29 % of the model (measured): "
            "truncated_model.",
        ],
    },
]

#: The databases the rules cite, and how to cite them (read on 2026-10-20). FunSuite copies from them only entry ids, the
#: residue names a rule cites and, for UniProtKB, the pinned references' identity (their sequences are in the tests'
#: fixture, CC BY 4.0, NOTICE).
CITED_DATABASES: dict[str, str] = {
    "M-CSA": "Ribeiro AJM et al. Mechanism and Catalytic Site Atlas (M-CSA): a database of enzyme reaction mechanisms and "
    "active sites. Nucleic Acids Res. 2018;46(D1):D618-D623. doi:10.1093/nar/gkx1012. PMID 29106569 (the citation M-CSA's "
    "About page asks for); entries read through https://www.ebi.ac.uk/thornton-srv/m-csa/api/entries/",
    "UniProtKB": "The UniProt Consortium. UniProt: the Universal Protein Knowledgebase in 2025. Nucleic Acids Res. "
    "2025;53(D1):D609-D617. doi:10.1093/nar/gkae1010 (CC BY 4.0); entries read from https://rest.uniprot.org/ (features) and "
    "UniSave (the pinned entry versions)",
    "Pfam": "Pfam 38.2, the release of InterProScan 6.0.3.0's data (InterPro 110.0); CC0 1.0",
}

#: What the card asked for and the build did not write as a rule, and why (the YAML's ``left_out``).
LEFT_OUT: list[dict[str, str]] = [
    {
        "what": "the Walker B aspartate of ABC nucleotide-binding domains",
        "why": "no source naming the residue was read here (Walker et al. 1982, PubMed:6329717, was read as its abstract, "
        "which does not state it); the catalytic glutamate next to it is checked (abc_nbd_atpase)",
    },
    {
        "what": "a cysteine nucleophile in the alpha/beta-hydrolase models",
        "why": "no reference of PF00561, PF07859 or PF12697 has one",
    },
    {
        "what": "proteinase K (UniProtKB P06873, a fungal subtilase) as a reference of subtilase_triad",
        "why": "its UniProtKB active sites carry rule-based evidence only (ECO:0000255) and it has no M-CSA entry",
    },
    {
        "what": "the catalytic arginine of Baeyer-Villiger monooxygenases (PAMO Arg337)",
        "why": "BVMO-specific: the FMOs PF00743 also models do not share it; the shared FxGxxxH histidine is checked",
    },
    {
        "what": "the third FAD motif (GD) of class A flavoprotein monooxygenases",
        "why": "named by PubMed:23443084 but its residues were not read here at the level of a position",
    },
]


# --------------------------------------------------------------------------------------------------------------------


def _get(url: str, cache: Path, name: str) -> bytes:
    path = cache / name
    if path.is_file():
        return path.read_bytes()
    request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP (build_catalytic_rules.py)"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                data = response.read()
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2)
    cache.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


def reference_entry(accession: str, entry_version: int, cache: Path) -> dict[str, Any]:
    """The pinned entry from UniSave (its flat-file text at that entry version): entry name, organism, entry and
    sequence versions and the sequence."""
    text = _get(UNISAVE_TEXT.format(accession=accession, version=entry_version), cache, f"{accession}.v{entry_version}.txt").decode("utf-8")
    lines = text.splitlines()
    name = next((line.split()[1] for line in lines if line.startswith("ID   ")), "")
    accessions = " ".join(line[5:] for line in lines if line.startswith("AC   "))
    entry = re.search(r"^DT   .*entry version (\d+)\.", text, re.MULTILINE)
    seq_version = re.search(r"^DT   .*sequence version (\d+)\.", text, re.MULTILINE)
    organism = " ".join(line[5:].strip() for line in lines if line.startswith("OS   ")).rstrip(".")
    if not name or accession not in accessions.replace(";", " ").split() or not entry or int(entry.group(1)) != entry_version or not seq_version:
        raise SystemExit(f"UniSave did not answer the entry {accession} version {entry_version}: {text[:160]!r}")
    try:
        start = next(i for i, line in enumerate(lines) if line.startswith("SQ   "))
    except StopIteration as exc:
        raise SystemExit(f"UniSave's {accession} version {entry_version} holds no sequence") from exc
    sequence = "".join("".join(line.split()) for line in lines[start + 1 :] if line.startswith("     "))
    return {"entry_name": name, "organism": organism, "sequence_version": int(seq_version.group(1)), "sequence": sequence}


def check_uniprot_sources(accession: str, entry_version: int, sources: list[dict[str, Any]], cache: Path) -> None:
    """A cited UniProtKB feature must be in the entry at the cited position (when the current entry is the pinned one)."""
    data = json.loads(_get(UNIPROT_JSON.format(accession=accession), cache, f"{accession}.json"))
    if int(data["entryAudit"]["entryVersion"]) != entry_version:
        print(f"note: {accession} is at entry version {data['entryAudit']['entryVersion']} now, pinned {entry_version}: its features were not re-checked", file=sys.stderr)
        return
    features = {(f["type"], f["location"]["start"]["value"]) for f in data.get("features", [])}
    for source in sources:
        if source.get("db") == "UniProtKB" and (source["feature"], source["position"]) not in features:
            raise SystemExit(f"{accession}: no {source['feature']} at {source['position']} in entry version {entry_version}")


def pubmed_titles(ids: set[str], cache: Path) -> dict[str, dict[str, str]]:
    if not ids:
        return {}
    joined = ",".join(sorted(ids, key=int))
    name = "esummary_" + hashlib.sha256(joined.encode()).hexdigest()[:16] + ".json"
    data = json.loads(_get(ESUMMARY.format(ids=urllib.parse.quote(joined)), cache, name))
    result = data.get("result") or {}
    titles = {}
    for pubmed in ids:
        entry = result.get(pubmed) or {}
        if not entry.get("title"):
            raise SystemExit(f"PubMed did not answer for {pubmed}")
        titles[pubmed] = {"title": entry["title"].rstrip("."), "journal": entry.get("source", ""), "year": str(entry.get("pubdate", ""))[:4]}
    return titles


def load_pfam_models(install: Path, accessions: set[str]) -> dict[str, bytes]:
    source = cr.pfam_source_file(install, PFAM_RELEASE)
    found: dict[str, bytes] = {}
    with open(source, "rb") as handle:
        for accession, text in cr.split_models(handle):
            if accession in accessions and accession not in found:
                found[accession] = text
    missing = accessions - set(found)
    if missing:
        raise SystemExit(f"{source} holds no {', '.join(sorted(missing))}")
    return found


def _hmm(text: bytes) -> Any:
    from pyhmmer.plan7 import HMMFile

    with HMMFile(io.BytesIO(text)) as handle:
        return next(iter(handle))


def build(install: Path, cache: Path, fixture: Path) -> None:
    accessions = {model for rule in CURATION for model in rule["models"]}
    texts = load_pfam_models(install, accessions)
    hmms = {accession: _hmm(text) for accession, text in texts.items()}
    cited = {
        str(source["id"])
        for rule in CURATION
        for source in [*rule["citations"], *(s for ref in rule["references"] for s in ref["sources"])]
        if source.get("db") == "PubMed"
    }
    for rule in CURATION:
        for ref in rule["references"]:
            for source in ref["sources"]:
                text = str(source.get("evidence", "")) + " " + str(source.get("says", ""))
                for group in re.findall(r"PubMed:([\d, ]+)", text):
                    cited |= {number.strip() for number in group.split(",") if number.strip()}
    titles = pubmed_titles(cited, cache)
    sequences: dict[str, str] = {}
    rules_out = []
    for rule in CURATION:
        references = []
        spans: dict[str, list[tuple[int, int]]] = {}
        states: dict[tuple[str, str], int] = {}
        observed: dict[tuple[str, str], set[str]] = {}
        for ref in rule["references"]:
            entry = reference_entry(ref["uniprot"], ref["entry_version"], cache)
            check_uniprot_sources(ref["uniprot"], ref["entry_version"], ref["sources"], cache)
            sequence = entry["sequence"]
            sequences[ref["uniprot"]] = sequence
            alignment = align_to_model(hmms[ref["model"]], sequence, 1, ref["uniprot"])
            spans.setdefault(ref["model"], []).append((alignment.first, alignment.last))
            on_state = {value[0]: state for state, value in alignment.states.items() if value}
            for site_id, cited_residue in ref["residues"].items():
                letter, position = cited_residue[0], int(cited_residue[1:])
                if sequence[position - 1] != letter:
                    raise SystemExit(f"{rule['id']}: {ref['uniprot']} has {sequence[position - 1]} at {position}, cited {cited_residue}")
                state = on_state.get(position)
                if state is None:
                    raise SystemExit(f"{rule['id']}: {ref['uniprot']} {cited_residue} lies on no match state of {ref['model']}")
                key = (ref["model"], site_id)
                if states.setdefault(key, state) != state:
                    raise SystemExit(f"{rule['id']}: the references put {site_id} of {ref['model']} on match states {states[key]} and {state}")
                observed.setdefault(key, set()).add(letter)
            references.append(
                {
                    "uniprot": ref["uniprot"],
                    "entry_name": entry["entry_name"],
                    "organism": entry["organism"],
                    "entry_version": ref["entry_version"],
                    "sequence_version": entry["sequence_version"],
                    "length": len(sequence),
                    "seq_key": sequence_key(sequence),
                    "model": ref["model"],
                    "residues": dict(ref["residues"]),
                    "aligned_match_states": [alignment.first, alignment.last],
                    "model_coverage": round(alignment.coverage, 4),
                    "sources": ref["sources"],
                }
            )
        models_out = []
        for accession, sites in rule["models"].items():
            header = cr.model_header(texts[accession])
            site_out = []
            for site_id, label, essential in sites:
                key = (accession, site_id)
                if key not in states:
                    raise SystemExit(f"{rule['id']}: no reference cites {site_id} on {accession}")
                extra = rule.get("extra_residues", {}).get(key, {})
                residues = sorted(observed[key] | set(extra))
                cited_by = ", ".join(f"{r['uniprot']} {r['residues'][site_id]}" for r in references if r["model"] == accession and site_id in r["residues"])
                source = f"the cited residue of every reference ({cited_by})" + "".join(f"; {letter}: {why}" for letter, why in sorted(extra.items()))
                site_out.append(
                    {"id": site_id, "label": label, "essential": essential, "match_state": states[key], "residues": residues, "residues_source": source}
                )
            models_out.append(
                {
                    "accession": accession,
                    "version": header["ACC"],
                    "name": header["NAME"],
                    "length": int(header["LENG"]),
                    "cksum": int(header["CKSUM"]),
                    "sha256": cr._sha256(texts[accession]),
                    "extent": [min(first for first, _ in spans[accession]), max(last for _, last in spans[accession])],
                    "sites": site_out,
                }
            )
        citations = [dict(c, **titles.get(str(c["id"]), {})) if c.get("db") == "PubMed" else dict(c) for c in rule["citations"]]
        for ref in references:
            ref["sources"] = [dict(s, **titles.get(str(s["id"]), {})) if s.get("db") == "PubMed" else dict(s) for s in ref["sources"]]
        rules_out.append(
            {
                "id": rule["id"],
                "family": rule["family"],
                "kind": rule["kind"],
                "status": cr.ACTIVE,
                "rationale": rule["rationale"],
                "models": models_out,
                "references": references,
                "citations": citations,
                "exceptions": rule["exceptions"],
            }
        )
    document = {
        "version": RULES_VERSION,
        "pfam_release": PFAM_RELEASE,
        "interproscan": INTERPROSCAN_VERSION,
        "aligner": f"hmmalign ({aligner_version()})",
        "databases_cited": CITED_DATABASES,
        "pubmed_ids_resolved": {pubmed: titles[pubmed] for pubmed in sorted(titles, key=int)},
        "rules": rules_out,
        "left_out": LEFT_OUT,
    }
    rule_set = cr.parse_rules(document)
    # every reference reads competent, and loses its label with any essential residue mutated
    for rule in rule_set.rules:
        for ref in rule.references:
            model = next(m for m in rule.models if m.accession == ref.model)
            sequence = sequences[ref.uniprot]
            result = assess(model, align_to_model(hmms[ref.model], sequence, 1, ref.uniprot), min_model_coverage())
            if result.status != COMPETENT:
                raise SystemExit(f"{rule.id}: the reference {ref.uniprot} reads {result.status}: {result.reason}")
            for site in model.sites:
                if not site.essential or site.id not in ref.residues:
                    continue
                broken = mutated(sequence, ref.position(site.id), "A" if ref.residue(site.id) != "A" else "G")
                result = assess(model, align_to_model(hmms[ref.model], broken, 1, ref.uniprot), min_model_coverage())
                if result.status != DEGRADED:
                    raise SystemExit(f"{rule.id}: {ref.uniprot} with {site.id} mutated reads {result.status}: {result.reason}")
    header = (
        "# The catalytic-site rules of BGC Annotate (T277; docs/bgc_annotate.md §4.4 and §16). Written by\n"
        "# src/funsuite_bgc_np/resources/build_catalytic_rules.py from its cited curation: edit the script, not this file.\n"
        "# A site's match_state was not typed: the build aligned each reference (UniProtKB, pinned by entry and sequence\n"
        "# version and sequence key) to the pinned Pfam model with hmmalign and took the state the cited residue lands on;\n"
        "# every reference reads competent and, with any essential residue mutated, degraded. Pfam data: CC0 1.0.\n"
    )
    text = header + yaml.safe_dump(document, sort_keys=False, allow_unicode=True, width=110, default_flow_style=False)
    OUTPUT.write_text(text, encoding="utf-8")
    fixture.mkdir(parents=True, exist_ok=True)
    data = b"".join(texts[accession] for accession in sorted(texts))
    with open(fixture / "pfam_rules.hmm.gz", "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as handle:
        handle.write(data)
    (fixture / "references.faa").write_text(
        "".join(f">{accession}\n{sequences[accession]}\n" for accession in sorted(sequences)), encoding="utf-8"
    )
    print(f"{OUTPUT}: {len(rules_out)} rules on {len(texts)} models, {len(sequences)} references")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--interproscan", type=Path, default=None, help="InterProScan 6 install (default: interproscan_dir())")
    parser.add_argument("--cache", type=Path, default=Path("build_catalytic_rules_cache"), help="download cache")
    parser.add_argument("--fixture", type=Path, default=FIXTURE, help="where the unit tests' models and references go")
    args = parser.parse_args(argv)
    build(args.interproscan or interproscan_dir(), args.cache, args.fixture)


if __name__ == "__main__":
    main()
