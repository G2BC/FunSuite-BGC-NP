"""Build the residue rules of BGC Annotate's integrity check (T277, T334, T365, T388, T486, T820) from their cited sources. A maintainer script: nothing imports
it and no run reads anything it reads; ``funsuite`` never runs it.

Usage (from the repository root, with the funsuite package importable and the network reachable)::

    python src/funsuite_bgc_np/resources/build_catalytic_rules.py \
        [--interproscan <InterProScan 6 install>] [--cache <dir>] [--fixture tests/fixtures/annotation/catalytic_integrity]

It reads, and never changes:

* the curation below (:data:`CURATION`): per rule, the family, the Pfam models, the sites, and the cited reference
  proteins with the residue each cites at each site and the source of that residue (an M-CSA entry, a UniProtKB
  feature with its evidence code, a paper by PubMed id), read on 2026-10-20 (T277), 2026-10-21 (T334, T365, T388), 2026-10-28 (T486)
  and 2026-11-20 (T820);
* the Pfam models of the installed InterProScan (``data/pfam/<release>/pfam_a.hmm``; default:
  ``interproscan.interproscan_dir()``), the release of the InterProScan run BGC Annotate reads;
* UniProtKB: each reference's entry from UniSave at the pinned entry version (its flat-file text: entry name, organism,
  sequence version and sequence), and the entry's JSON (UniProtKB REST) to check that a cited UniProtKB feature is at the cited position;
* PubMed (E-utilities ``esummary``, no e-mail or tool parameter) for the title, journal and year of every PubMed id the
  curation names (a source, a citation, an exception or a ``left_out`` entry).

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
    NOT_ASSESSED,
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
RULES_VERSION = "7"
#: The ``curation_status`` of the rule file: every rule was read with the references it cites, so ``reviewed``
#: (:data:`funsuite_bgc_np.catalytic_rules.RULES_STATUSES`).
RULES_STATUS = "reviewed"
#: When a source was read: T277's on 2026-10-20, T334's (the items T277 left out, and three new families) on 2026-10-21,
#: T365's (the Walker B aspartate, Tgs1, the thioester reductase domain of decision 43, CPY) on 2026-10-21 too, and T388's
#: (carboxypeptidase Y as a reference of the serine carboxypeptidase rule, the user's decision 44) the same day, and T486's
#: (the PF00135 carboxylesterase / cholinesterase triad) on 2026-10-28.
READ_ON = "2026-10-20"
READ_T334 = "2026-10-21"
READ_T365 = "2026-10-21"
READ_T388 = "2026-10-21"
READ_T486 = "2026-10-28"
READ_T820 = "2026-11-20"
READ_2026_12 = "2026-12-02"
UNISAVE_TEXT = "https://rest.uniprot.org/unisave/{accession}?format=txt&versions={version}"
UNIPROT_JSON = "https://rest.uniprot.org/uniprotkb/{accession}.json"
ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&retmode=json&id={ids}"
MCSA_ENTRY = "https://www.ebi.ac.uk/thornton-srv/m-csa/entry/{number}/"


def _mcsa(number: int, says: str, read: str = READ_ON) -> dict[str, Any]:
    return {"db": "M-CSA", "id": f"M{number:04d}", "url": MCSA_ENTRY.format(number=number), "says": says, "read": read}


def _uniprot(feature: str, position: int, says: str, evidence: str, read: str = READ_ON) -> dict[str, Any]:
    return {"db": "UniProtKB", "feature": feature, "position": position, "says": says, "evidence": evidence, "read": read}


def _paper(pubmed: str, says: str, read: str = READ_ON, **extra: str) -> dict[str, Any]:
    return {"db": "PubMed", "id": pubmed, "says": says, **extra, "read": read}


#: The curation: every residue a rule checks, with its source (read on 2026-10-20 and 2026-10-21). ``sites``: per
#: model, ``(id, label, essential)``; ``extra_residues``: per ``(model, site)``, residues allowed besides those of the references, each with
#: its source. A reference's ``residues`` are the cited residues (``C352``), checked against its sequence.
#: ``members_without`` (T820): per model, the reviewed UniProtKB entries with a domain that lacks an essential residue of the rule, measured when the
#: rule was written (the ``exceptions`` name them in words). Reconciliation keeps the E1 of a gene whose characterized reference is one of them (P16).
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
            {
                # T334: the cysteine nucleophile T277 left out (class III PHA synthase PhaC, an alpha/beta-hydrolase-fold
                # enzyme of PF00561). Its acid is not cited: the paper makes Asp302 a general base of the second step,
                # not the acid of a triad, and the acid site is supporting.
                "uniprot": "P45370",
                "entry_version": 103,
                "model": "PF00561",
                "residues": {"nucleophile": "C149", "histidine": "H331"},
                "sources": [
                    _uniprot("Active site", 149, "the cysteine of the active site", "ECO:0000269 PubMed:9888824", read=READ_T334),
                    _uniprot("Mutagenesis", 149, "C->A: No PHA synthase activity", "ECO:0000269 PubMed:9888824", read=READ_T334),
                    _paper(
                        "19711985",
                        "PhaEC of Allochromatium vinosum: \"the polymerization reaction catalyzed by PhaEC involves covalent "
                        "catalysis using a catalytic dyad: histidine (H331) and cysteine (C149). H331 activates C149 for "
                        "nucleophilic attack on HBCoA to form an acylated thiol ester intermediate\" (full text, PMC2777943, a "
                        "PMC author manuscript).",
                        read=READ_T334,
                    ),
                ],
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
            "A cysteine nucleophile is allowed on PF00561 only, where a reference has one (PhaC of Allochromatium vinosum, "
            "Cys149); no reference of PF07859 or PF12697 has one, so a cysteine there reads degraded.",
            "The polyketide transferase GrgF of Penicillium sp. (UniProtKB A0A6F8RQ06; Cys115, Asp240, His269, ECO:0000269 "
            "PubMed:32275405) is no reference: Pfam matches it to PF00561 over residues 33-144 only, and its alignment to "
            "PF00561 spans match states 1-106, 43 % of the model (measured), so it reads truncated_model.",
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
        "rationale": "The three FAD-binding motifs of a class A flavoprotein monooxygenase: the three glycines of the GxGxxG "
        "pyrophosphate-binding motif, the conserved Asp-Gly pair, and the Gly-Asp of the GD motif (FxxGD), whose aspartate "
        "holds the ribityl of the FAD.",
        "models": {
            "PF01494": [
                ("gxgxxg_gly1", "first glycine of the GxGxxG FAD-pyrophosphate motif", True),
                ("gxgxxg_gly2", "second glycine of the GxGxxG FAD-pyrophosphate motif", True),
                ("gxgxxg_gly3", "third glycine of the GxGxxG FAD-pyrophosphate motif", True),
                ("dg_asp", "aspartate of the conserved DG pair", True),
                ("dg_gly", "glycine of the conserved DG pair", True),
                ("gd_gly", "glycine of the GD motif (FxxGD), the third FAD-binding motif", True),
                ("gd_asp", "aspartate of the GD motif, hydrogen-bonded to O3' of the FAD's ribityl", True),
            ]
        },
        "references": [
            {
                "uniprot": "P20586",
                "entry_version": 161,
                "model": "PF01494",
                "residues": {
                    "gxgxxg_gly1": "G9",
                    "gxgxxg_gly2": "G11",
                    "gxgxxg_gly3": "G14",
                    "dg_asp": "D159",
                    "dg_gly": "G160",
                    "gd_gly": "G285",
                    "gd_asp": "D286",
                },
                "sources": [
                    _paper(
                        "23443084",
                        "Residues numbered as in PHBH of Pseudomonas aeruginosa: \"The pyrophosphate group motif, GxGxxG(x)16-19D(E) "
                        "(PHBH 9-27)\"; \"An aspartate-glycine pair at positions 159 and 160 ... has proved to be both conserved and "
                        "involved in FAD and NAD(P)H pyrophosphate binding\" (full text, PMC3546652, CC BY 3.0).",
                    ),
                    _uniprot("Binding site", 13, "FAD (the S of GAGPSG)", "ECO:0000269 PubMed:11805318, 15924424, 31639299, 7939628"),
                    _paper(
                        "23443084",
                        "The GD motif, numbered as in PHBH of Pseudomonas aeruginosa: \"A third conserved motif characteristic of the "
                        "FAD binding domain is the FxxGD sequence from 282 to 286 ... where the conserved aspartate residue hydrogen "
                        "bonds to O3' of the uncyclized ribityl and appears to retain this interaction during catalytic "
                        "conformational changes\"; \"three FAD binding motifs: N-terminal tail GxGxxG, DG, and GD\" (full text, "
                        "PMC3546652, CC BY 3.0).",
                        read=READ_T334,
                    ),
                    _uniprot("Binding site", 286, "FAD", "ECO:0000269 PubMed:15924424, 31639299, 7939628, 8312276, 8555229", read=READ_T334),
                ],
            },
            {
                "uniprot": "P00438",
                "entry_version": 140,
                "model": "PF01494",
                "residues": {
                    "gxgxxg_gly1": "G9",
                    "gxgxxg_gly2": "G11",
                    "gxgxxg_gly3": "G14",
                    "dg_asp": "D159",
                    "dg_gly": "G160",
                    "gd_gly": "G285",
                    "gd_asp": "D286",
                },
                "sources": [
                    _paper(
                        "9385648",
                        "PHBH of Pseudomonas fluorescens: \"The conserved amino acids Asp 159, Gly 160, and Arg 166 are necessary for "
                        "maintaining the structure\" (abstract).",
                    ),
                    _uniprot("Binding site", 13, "FAD (the S of GAGPSG)", "ECO:0000269 PubMed:10025942, 10493859, 2553983, 2819062"),
                    _paper(
                        "23443084",
                        "The GD motif \"FxxGD sequence from 282 to 286\" of PHBH (full text, PMC3546652, CC BY 3.0): PHBH of "
                        "Pseudomonas fluorescens reads FLAGD at 282-286 as that of P. aeruginosa does (the two sequences, measured).",
                        read=READ_T334,
                    ),
                    _uniprot("Binding site", 286, "FAD", "ECO:0000269 PubMed:10025942, 10493859, 2553983, 2819062", read=READ_T334),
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
        # T365: the Walker B aspartate T277 and T334 left out. Its references are the two ABC proteins whose Walker A
        # lysine, Walker B aspartate and catalytic glutamate all carry an experimental mutant (UniProtKB, ECO:0000269);
        # T277's BmrA and HisP have no read source for their aspartate, so they are references no more (exceptions).
        "id": "abc_nbd_atpase",
        "family": "ABC transporter nucleotide-binding domain",
        "kind": "catalytic",
        # T821: a full-size ABC transporter has two nucleotide-binding domains and, in the ABCC and ABCG/PDR families, one
        # degenerate site; catalysis at the other one suffices (Ernst et al. 2008, cited below), so the gene reads its best copy
        "copies": cr.BEST_COPY,
        "rationale": "The lysine of the Walker A motif, the aspartate that ends the Walker B motif and the catalytic glutamate "
        "next to it, in each nucleotide-binding domain; replacing any of them left no activity in FhuC and MacB. A domain "
        "without them is a degenerate site (degraded), which a transporter can carry: in a full-size transporter of the ABCC "
        "and ABCG/PDR families one of the two sites is degenerate and catalysis at the other suffices (Ernst et al. 2008, "
        "cited), so the gene reads its best copy (T821).",
        "models": {
            "PF00005": [
                ("walker_a_lys", "lysine of the Walker A motif", True),
                ("walker_b_asp", "aspartate of the Walker B motif", True),
                ("catalytic_glu", "catalytic glutamate next to the Walker B motif", True),
            ]
        },
        "references": [
            {
                "uniprot": "P07821",
                "entry_version": 194,
                "model": "PF00005",
                "residues": {"walker_a_lys": "K50", "walker_b_asp": "D172", "catalytic_glu": "E173"},
                "sources": [
                    _uniprot("Mutagenesis", 50, "K->Q: Lack of activity", "ECO:0000269 PubMed:1551849", read=READ_T365),
                    _uniprot("Mutagenesis", 172, "D->E: Lack of activity", "ECO:0000269 PubMed:1551849", read=READ_T365),
                    _uniprot("Mutagenesis", 173, "E->A: Lack of activity", "ECO:0000269 PubMed:34887516", read=READ_T365),
                    _paper(
                        "34887516",
                        "FhuC, the ATPase of the ferrichrome importer FhuCDB of Escherichia coli: \"the ATPase null-mutant (E173A, in "
                        "the Walker-B domain of FhuC) was used as a negative control as it had no detectable activity\" (full text, "
                        "PMC8660799, CC BY 4.0).",
                        read=READ_T365,
                    ),
                ],
            },
            {
                "uniprot": "P75831",
                "entry_version": 192,
                "model": "PF00005",
                "residues": {"walker_a_lys": "K47", "walker_b_asp": "D169", "catalytic_glu": "E170"},
                "sources": [
                    _uniprot("Mutagenesis", 47, "K->L: Lack of activity. Abolishes resistance against erythromycin", "ECO:0000269 PubMed:17214741, 29109272", read=READ_T365),
                    _uniprot("Mutagenesis", 169, "D->N: Lack of activity", "ECO:0000269 PubMed:17214741", read=READ_T365),
                    _uniprot("Mutagenesis", 170, "E->Q: Abolishes secretion of enterotoxin STII. Abolishes resistance against erythromycin", "ECO:0000269 PubMed:29109272", read=READ_T365),
                ],
            },
        ],
        "citations": [
            _paper("12968023", "The conserved glutamate residue adjacent to the Walker-B motif is the catalytic base for ATP hydrolysis in the ATP-binding cassette transporter BmrA (title; Glu504 mutated to Asp, Ala, Gln, Ser and Cys: all fully devoid of ATPase activity, abstract)."),
            _paper("6329717", "Walker et al. 1982: the nucleotide-binding fold of ATP-requiring enzymes (abstract read; the motif's letters are not quoted from it)."),
            _paper(
                "18356296",
                "In the yeast multidrug transporter Pdr5 'a striking degeneration of conserved amino acid residues exists in the "
                "nucleotide binding domains' and 'catalysis at only one of the two NBD composite sites is crucial for protein "
                "function'; a mutation of the catalytic glutamate E1036 'abolished ATPase activity and substrate transport' "
                "(abstract; full text PMC2278221). The reason the rule reads a protein's best copy (T821).",
                read=READ_T820,
            ),
        ],
        "exceptions": [
            "BmrA of Bacillus subtilis (UniProtKB O06967; Lys380 and Glu504, K->A and E->A, C, D, Q, S 'Complete loss of ATPase "
            "activity', ECO:0000269 PubMed:15182191, 12968023) and HisP of Salmonella typhimurium (P02915; Lys45, an ATP binding "
            "site, ECO:0000269 PubMed:9872322), T277's references, are references no more (T365): no read source names their "
            "Walker B aspartate (Asp503 and Asp178; BmrA's paper is CC BY but its publisher's site refused the download here, "
            "HisP's is not open access). Measured, their lysine, aspartate and glutamate lie on the three sites' match states: "
            "both read competent.",
            "PotA (UniProtKB P69874, Asp172) and MalK (P68187, Asp158) of Escherichia coli carry a D->N mutant with experimental "
            "evidence (ECO:0000269 PubMed:11976340, 2007546) on the aspartate's match state, but no experimental source for their "
            "Walker A lysine and catalytic glutamate: no reference.",
        ],
    },
    {
        "id": "zn2cys6_zinc_cluster",
        "family": "Zn(II)2Cys6 binuclear cluster DNA-binding domain",
        "kind": "structural_metal",
        "integrity_kind": cr.DOMAIN_KIND,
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
        "id": "c2h2_zinc_finger",
        "family": "C2H2 zinc finger (classical, DNA-binding)",
        "kind": "structural_metal",
        "integrity_kind": cr.DOMAIN_KIND,
        # T821: a protein carries C2H2 fingers in arrays and HMMER aligns some fingers short, so the gene reads its best finger
        "copies": cr.BEST_COPY,
        "rationale": "The two cysteines and two histidines that hold the zinc of a classical C2H2 finger. Not an enzyme: competent "
        "means the finger's ligands are all there. A protein carries the fingers in arrays and HMMER aligns some of them short "
        "(306 of the 10,745 fingers of the reviewed UniProtKB entries of PF00096, measured 2026-11-20), so the gene's verdict is "
        "its best finger's: whether the protein has an intact finger, not whether every finger is intact; each finger stays a "
        "row (T821).",
        "models": {"PF00096": [("cys1", "first zinc-ligand cysteine of the C2H2 finger", True), ("cys2", "second zinc-ligand cysteine of the C2H2 finger", True), ("his1", "first zinc-ligand histidine of the C2H2 finger", True), ("his2", "second zinc-ligand histidine of the C2H2 finger", True)]},
        "references": [
            {
                "uniprot": "P25490",
                "entry_version": 256,
                "model": "PF00096",
                "region": [321, 351],
                "residues": {"cys1": "C327", "cys2": "C330", "his1": "H343", "his2": "H347"},
                "sources": [
                    _uniprot("Binding site", position, "Zn(2+) (transcription factor YY1, its second C2H2 finger, residues 325-347, aligned on 321-351)", "ECO:0000269 PubMed:8942976; PDB:1UBD", read=READ_T820)
                    for position in (327, 330, 343, 347)
                ],
            },
            {
                "uniprot": "Q13422",
                "entry_version": 226,
                "model": "PF00096",
                "region": [140, 172],
                "residues": {"cys1": "C147", "cys2": "C150", "his1": "H163", "his2": "H167"},
                "sources": [
                    _uniprot("Binding site", position, "Zn(2+) (Ikaros, its second C2H2 finger, residues 145-167, aligned on 140-172)", "ECO:0000269 PubMed:41565821; PDB:9OUK", read=READ_T820)
                    for position in (147, 150, 163, 167)
                ],
            },
        ],
        "citations": [],
        "exceptions": [
            "Measured on the 1,652 reviewed UniProtKB entries of PF00096 (10,745 fingers; searched 2026-11-20): every one of the "
            "10,439 fingers that cover the four states carries the two cysteines and the two histidines; the 306 others are aligned "
            "short. A reference is aligned on one finger and a few residues on each side (its `region`; the finger alone, 23 to 25 residues, lets a mutated ligand pull the alignment short): aligned whole, HMMER picks one finger of the array and, "
            "with a ligand mutated, another one (measured on YY1 and Ikaros). YY1's first finger, C-x4-C, is no reference: with its second cysteine mutated the alignment of the finger starts at match state 8 (measured); its second finger has the canonical C-x2-C. In a finger a mutated ligand can move its partner of the same pair off its state as well (the second cysteine takes the first along, the first histidine the second; measured on both references): the finger reads degraded either way.",
        ],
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
            },
            {
                # T334: proteinase K, the fungal subtilase T277 left out (its UniProtKB active sites are rule-based only).
                "uniprot": "P06873",
                "entry_version": 181,
                "model": "PF00082",
                "residues": {"aspartate": "D144", "histidine": "H174", "serine": "S329"},
                "sources": [
                    _paper(
                        "28361898",
                        "Proteinase K, residues numbered from the mature chain: \"It is a subtilisin-like serine protease possessing a "
                        "catalytic triad (Ser-His-Asp)\"; \"Ser224, which is a member of the catalytic triad\"; \"the distance between "
                        "Nδ1 of His69 and Oδ1 of Asp39 was 2.70 Å\", under Figure 2, \"Electron density maps around catalytic "
                        "triad\" (full text, PMC5374539, CC BY 4.0). Asp39, His69 and Ser224 of the mature chain are residues 144, "
                        "174 and 329 of the precursor, whose mature chain is residues 106-384.",
                        read=READ_T334,
                    ),
                    _uniprot(
                        "Propeptide",
                        16,
                        "propeptide 16-105, removed in the mature form: the mature chain starts at residue 106",
                        "ECO:0000269 Reference:Ref.2, Ref.3",
                        read=READ_T334,
                    ),
                ],
            },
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
    # ---- T334: families the BGC proteins of Af293 chromosome 6 carry without a rule, with a sourced mechanism ----
    {
        "id": "serine_carboxypeptidase_triad",
        "family": "serine carboxypeptidase (peptidase S10)",
        "kind": "catalytic",
        "rationale": "The serine nucleophile and the histidine of the Ser-Asp-His catalytic triad of the serine "
        "carboxypeptidases; the aspartate is recorded, not decisive (the user's decision 44, 2026-10-21, as the acid of "
        "alpha_beta_hydrolase_triad): of carboxypeptidase Y, the fungal reference, \"Mutation of either Ser257 or His508 to "
        "alanine drastically reduces the activity of Prc1 ..., whereas mutating Asp449 has only a minor effect\" (Parzych et "
        "al. 2018, PubMed:29514932, full text, reporting Stennicke et al. 1996, PubMed:8679540, which is not open access and "
        "was not read), and \"the proton-relay system composed of Ser146 and His397 is the sole catalytic center of CPY\" "
        "(PubMed:9685740, abstract). A domain is degraded only without its serine or its histidine.",
        "models": {
            "PF00450": [
                ("serine", "serine nucleophile of the catalytic triad", True),
                ("aspartate", "aspartate of the catalytic triad", False),
                ("histidine", "histidine of the catalytic triad", True),
            ]
        },
        "references": [
            {
                "uniprot": "P08819",
                "entry_version": 148,
                "model": "PF00450",
                "residues": {"serine": "S158", "aspartate": "D361", "histidine": "H413"},
                "sources": [
                    _uniprot("Active site", 158, "catalytic triad residue", "ECO:0000269 PubMed:8636973; PDB:1BCR", read=READ_T334),
                    _uniprot("Active site", 361, "catalytic triad residue", "ECO:0000269 PubMed:8636973; PDB:1BCR", read=READ_T334),
                    _uniprot("Active site", 413, "catalytic triad residue", "ECO:0000269 PubMed:8636973; PDB:1BCR", read=READ_T334),
                    _mcsa(5, "Ser158 (nucleophile), Asp361, His413, Gly62, Tyr159 (serine carboxypeptidase II of wheat; M-CSA's "
                          "name: carboxypeptidase D)", read=READ_T334),
                ],
            },
            {
                # T388 (decision 44): carboxypeptidase Y (CPY, Prc1) of Saccharomyces cerevisiae, the fungal reference.
                # UniProtKB numbers the precursor (signal peptide 1-20, propeptide 21-111, chain 112-532); its structure and
                # Makino et al. 2019 number the 421-residue mature chain, so their Ser146, Asp338 and His397 are Ser257,
                # Asp449 and His508 here (+111), the numbers Parzych et al. 2018 use.
                "uniprot": "P00729",
                "entry_version": 238,
                "model": "PF00450",
                "residues": {"serine": "S257", "aspartate": "D449", "histidine": "H508"},
                "sources": [
                    _uniprot("Active site", 257, "active site", "ECO:0000269 PubMed:7727362; ECO:0000269 Ref.5", read=READ_T388),
                    _uniprot("Active site", 449, "active site", "ECO:0000305 PubMed:7727362 (curator inference)", read=READ_T388),
                    _uniprot("Active site", 508, "active site", "ECO:0000269 PubMed:2639680; ECO:0000305 PubMed:7727362", read=READ_T388),
                    _uniprot("Mutagenesis", 508, "H->A,R: Inactivates enzyme", "ECO:0000269 PubMed:7904479", read=READ_T388),
                    _uniprot(
                        "Chain",
                        112,
                        "Carboxypeptidase Y, residues 112-532 (after the signal peptide, 1-20, and the propeptide, 21-111): the "
                        "mature numbering of the papers is this entry's minus 111",
                        "none given in the entry",
                        read=READ_T388,
                    ),
                    _paper(
                        "29514932",
                        "Prc1, carboxypeptidase Y: \"In Prc1, these residues are at positions Ser257, Asp449, and His508 "
                        "(Stennicke et al., 1996). Mutation of either Ser257 or His508 to alanine drastically reduces the "
                        "activity of Prc1 (Bech and Breddam, 1989; Stennicke et al., 1996), whereas mutating Asp449 has only a "
                        "minor effect (Stennicke et al., 1996).\" (full text, PMC5921575, CC BY-NC-SA 3.0; Stennicke et al. "
                        "1996 is PubMed:8679540, not open access, not read)",
                        read=READ_T388,
                    ),
                    _paper(
                        "31173671",
                        "mature CPY (mCPY, PDB 1YSC): \"The residues that form the catalytic triad, S146, H397, and D338, are "
                        "all located within the core domain.\" (full text, PMC6609556, CC BY 4.0; mature numbering)",
                        read=READ_T388,
                    ),
                    _paper(
                        "2639680",
                        "His-397 (mature numbering) \"was exchanged with Ala and Arg by site-directed mutagenesis of the cloned "
                        "PRC1 gene. The catalytic efficiency of the mutant enzymes were reduced by a factor of 2 X 10(4) and 7 X "
                        "10(2), respectively, confirming the key role of His-397 in catalysis.\" (abstract)",
                        read=READ_T388,
                    ),
                    _paper(
                        "9685740",
                        "H397A: \"We conclude that the proton-relay system composed of Ser146 and His397 is the sole catalytic "
                        "center of CPY, and that its destruction leads to complete inactivation.\" (abstract; mature numbering)",
                        read=READ_T388,
                    ),
                    _paper(
                        "7727362",
                        "the 2.8 A structure of the mature enzyme (\"all 421 amino acids\"): \"strained main-chain conformational "
                        "angles for three active site residues (Ser 146, Gly 52, and Gly 53)\" (abstract)",
                        read=READ_T388,
                    ),
                ],
            },
        ],
        "citations": [],
        "exceptions": [],
    },
    {
        "id": "beta_lactamase_fold_ser_lys_tyr",
        "family": "serine beta-lactamase-fold hydrolase and acyltransferase (PBP/beta-lactamase fold)",
        "kind": "catalytic",
        "rationale": "The serine nucleophile and the lysine of the SxxK motif and the tyrosine general base of the "
        "beta-lactamase-fold serine enzymes: every reference cites the three, and replacing any of them abolished the "
        "activity where it was tested (EstB Ser75, D-aminopeptidase Ser62 and Lys65, LovD Ser76, Lys79 and Tyr188).",
        "models": {
            "PF00144": [
                ("serine", "serine nucleophile of the SxxK motif", True),
                ("lysine", "lysine of the SxxK motif", True),
                ("tyrosine", "tyrosine general base", True),
            ]
        },
        "references": [
            {
                "uniprot": "P05364",
                "entry_version": 133,
                "model": "PF00144",
                "residues": {"serine": "S84", "lysine": "K87", "tyrosine": "Y170"},
                "sources": [_mcsa(257, "Ser84 (nucleophile), Lys87, Tyr170 (proton acceptor/donor), Lys335, Ser338, Glu292 "
                                  "(class C beta-lactamase of Enterobacter cloacae)", read=READ_T334)],
            },
            {
                "uniprot": "Q9KX40",
                "entry_version": 88,
                "model": "PF00144",
                "residues": {"serine": "S75", "lysine": "K78", "tyrosine": "Y181"},
                "sources": [
                    _mcsa(466, "Ser75 (covalent catalysis), Lys78, Tyr181 (general acid/base) (esterase EstB of Burkholderia "
                          "gladioli; M-CSA's name: fusarinine-C ornithinesterase)", read=READ_T334),
                    _uniprot("Mutagenesis", 75, "S->A: Complete loss of esterase activity", "ECO:0000269 PubMed:11472796", read=READ_T334),
                ],
            },
            {
                "uniprot": "Q9ZBA9",
                "entry_version": 89,
                "model": "PF00144",
                "residues": {"serine": "S62", "lysine": "K65", "tyrosine": "Y153"},
                "sources": [
                    _mcsa(782, "Ser62 (covalently attached), Lys65, Tyr153 (general acid/base) (D-aminopeptidase of Brucella "
                          "anthropi)", read=READ_T334),
                    _uniprot("Mutagenesis", 62, "S->G: Abolishes enzymatic activity", "ECO:0000269 PubMed:1540587", read=READ_T334),
                    _uniprot("Mutagenesis", 65, "K->N: Abolishes enzymatic activity", "ECO:0000269 PubMed:1540587", read=READ_T334),
                ],
            },
            {
                "uniprot": "Q9Y7D1",
                "entry_version": 88,
                "model": "PF00144",
                "residues": {"serine": "S76", "lysine": "K79", "tyrosine": "Y188"},
                "sources": [
                    _uniprot("Active site", 76, "Acyl-ester intermediate", "ECO:0000269 PubMed:17113998, 19875080", read=READ_T334),
                    _uniprot("Mutagenesis", 76, "S->A,N: Abolishes enzyme activity", "ECO:0000269 PubMed:17113998", read=READ_T334),
                    _paper(
                        "19875080",
                        "LovD of Aspergillus terreus (the lovastatin acyltransferase): \"the spatial arrangement of the LovD catalytic "
                        "triad Ser76-Lys79-Tyr188 was captured\"; \"Site-directed mutation of either Tyr188 or Lys79 to alanine "
                        "resulted in complete loss of activity\" (full text, PMC2798062, a PMC author manuscript).",
                        read=READ_T334,
                    ),
                ],
            },
        ],
        "citations": [],
        "exceptions": [],
    },
    {
        "id": "methyltransf_2_catalytic_histidine",
        "family": "O-methyltransferase of the Methyltransf_2 family (class II OMT)",
        "kind": "catalytic",
        "rationale": "The histidine that takes the proton from the hydroxyl the enzyme methylates (the general base); "
        "replacing it in MpaG' of Penicillium brevicompactum abolished the methylation.",
        "models": {"PF00891": [("histidine", "catalytic histidine (general base)", True)]},
        "references": [
            {
                "uniprot": "P28002",
                "entry_version": 110,
                "model": "PF00891",
                "residues": {"histidine": "H269"},
                "sources": [_mcsa(621, "His269 (proton acceptor, proton donor), Asp270, Glu297, Glu329 (caffeate "
                                  "O-methyltransferase of Medicago sativa)", read=READ_T334)],
            },
            {
                "uniprot": "P93324",
                "entry_version": 113,
                "model": "PF00891",
                "residues": {"histidine": "H278"},
                "sources": [_uniprot("Active site", 278, "Proton acceptor", "ECO:0000269 PubMed:11224575", read=READ_T334)],
            },
            {
                "uniprot": "A0A0B5L781",
                "entry_version": 41,
                "model": "PF00891",
                "residues": {"histidine": "H306"},
                "sources": [
                    _uniprot("Active site", 306, "Proton acceptor", "ECO:0000269 PubMed:39150221", read=READ_T334),
                    _uniprot("Mutagenesis", 306, "H->A: Completely abolishes the methyltransferase activity", "ECO:0000269 PubMed:39150221", read=READ_T334),
                ],
            },
        ],
        "citations": [],
        "exceptions": [
            "Carminomycin 4-O-methyltransferase DnrK (UniProtKB Q06528) and aclacinomycin 10-hydroxylase RdmB (Q54527) of "
            "Streptomyces, both of this family, carry a leucine on the histidine's match state (Leu256 and Leu259, measured): "
            "such a protein reads degraded.",
            "GedA of Aspergillus terreus (UniProtKB Q0CCY5; His373 an active site, ECO:0000269 PubMed:35475366) is no "
            "reference: it aligns to match states 65-209, 69 % of the model's extent (measured), so it reads truncated_model, "
            "its His373 on the histidine's state.",
        ],
    },
    # ---- T365: Tgs1, the RNA cap guanine-N2 methyltransferase T334 left out (its mutants' papers now read) ----
    {
        "id": "tgs1_cap_methyltransferase",
        "family": "RNA cap guanine-N2 methyltransferase (Tgs1, Methyltransf_15)",
        "kind": "catalytic",
        "rationale": "The aspartate that contacts the AdoMet amino group, the acidic residue that holds the AdoMet ribose "
        "hydroxyls and the tryptophan that stacks on the m7G cap (the SPPW motif): their alanine mutants lost the "
        "methyltransferase activity in human Tgs1 (<1 % of the wild type, purified enzyme) and the cap trimethylation in "
        "yeast Tgs1.",
        "models": {
            "PF09445": [
                ("adomet_asp", "aspartate contacting the AdoMet amino group (water-mediated)", True),
                ("ribose_acid", "acidic residue coordinating the AdoMet ribose hydroxyls", True),
                ("cap_trp", "tryptophan stacking on the m7G cap (SPPW motif)", True),
            ]
        },
        "extra_residues": {
            ("PF09445", "ribose_acid"): {
                "E": "PubMed:18775984 (Giardia Tgs2's Glu-91 is the residue equivalent to human Tgs1's Asp-719: \"the "
                "equivalent conserved amino acids in Giardia Tgs2 (Phe-18, Asp-68, Glu-91, and Trp-143, respectively)\")"
            },
        },
        "references": [
            {
                "uniprot": "Q96RS0",
                "entry_version": 188,
                "model": "PF09445",
                "residues": {"adomet_asp": "D696", "ribose_acid": "D719", "cap_trp": "W766"},
                "sources": [
                    _uniprot("Mutagenesis", 696, "D->A: Loss of catalytic activity", "ECO:0000269 PubMed:18775984", read=READ_T365),
                    _uniprot("Mutagenesis", 719, "D->A: Loss of catalytic activity", "ECO:0000269 PubMed:18775984", read=READ_T365),
                    _uniprot("Mutagenesis", 766, "W->A: Loss of catalytic activity", "ECO:0000269 PubMed:18775984, 19386620", read=READ_T365),
                    _paper(
                        "18775984",
                        "Human Tgs1, its catalytic domain (residues 631-853) purified and assayed with m7GDP: \"Four of the mutants, "
                        "F655A, D696A, D719A, and W766A, had <1% of wild-type specific activity\"; \"(i) essential hTgs1 residue "
                        "Asp-719 coordinates the ribose hydroxyls of AdoMet; (ii) essential residue Asp-696 makes water-mediated "
                        "contacts to the AdoMet α-amino group; (iii) essential residue Trp-766 forms a π stack on the guanine base "
                        "of the methyl acceptor\" (full text, PMC2581544, a free PMC full text).",
                        read=READ_T365,
                    ),
                    _paper(
                        "19386620",
                        "The structure of human TGS1 with m7GTP and AdoHcy: \"substitution of the stacking tryptophan by alanine "
                        "(Trp766Ala) results in a complete loss of methyltransferase activity (<1% of wild-type activity)\"; "
                        "\"Asp719, which makes contacts to both ribose hydroxyls and therefore significantly contributes to a "
                        "binding of AdoHcy, reduces the catalytic activity to <1% when mutated to alanine\"; of Asp696: \"The mutant "
                        "Asp696Ala, as well as a more conservative mutation to an asparagine (Asp696Asn) resulted in insoluble and "
                        "precipitating hTGS1, demonstrating the importance of this residue to maintain a structurally stable enzyme "
                        "and an intact catalytic pocket\" (full text, PMC2709555, CC BY-NC 2.0 UK).",
                        read=READ_T365,
                    ),
                ],
            },
            {
                "uniprot": "Q12052",
                "entry_version": 156,
                "model": "PF09445",
                "residues": {"adomet_asp": "D103", "ribose_acid": "D126", "cap_trp": "W178"},
                "sources": [
                    _uniprot("Mutagenesis", 103, "D->A: Loss of catalytic activity, but not required for pre-rRNA processing", "ECO:0000269 PubMed:11983179, 15340060", read=READ_T365),
                    _uniprot("Mutagenesis", 126, "D->A: Loss of function", "ECO:0000269 PubMed:11983179", read=READ_T365),
                    _uniprot("Mutagenesis", 178, "W->A: Loss of catalytic activity, but not required for pre-rRNA processing", "ECO:0000269 PubMed:12907733, 15340060, 18840651", read=READ_T365),
                    _paper(
                        "15340060",
                        "Yeast Tgs1 in vivo: \"in the D103A and W178A mutants, the methyl transfer activity of Tgs1p is inactivated "
                        "in a nonconditional fashion\" (full text, PMC515057, a free PMC full text).",
                        read=READ_T365,
                    ),
                    _paper(
                        "18775984",
                        "Yeast Tgs1: \"conserved aspartates of the AdoMet-binding site (Asp-103 and Asp-126 in S. cerevisiae Tgs1) "
                        "were replaced with alanine\"; \"Here we found that the D103A and D126A alleles failed to complement the "
                        "mud2Δ tgs1Δ strain\" (full text, PMC2581544, a free PMC full text).",
                        read=READ_T365,
                    ),
                    _paper(
                        "12907733",
                        "Yeast Tgs1 in vivo: \"I83R, S175R, S175E and W178A substitutions turned out to be deleterious for "
                        "catalysis\"; \"The results obtained for the mutant W178A confirm that this aromatic residue from motif IV is "
                        "indeed involved in cap binding\" (full text, PMC169889, a free PMC full text).",
                        read=READ_T365,
                    ),
                ],
            },
        ],
        "citations": [
            _paper(
                "19386620",
                "Yeast and human Tgs1 numbered alike at the cap tryptophan: \"Trp178 and Trp75 (which correspond to Trp766 and "
                "Trp669 in hTGS1)\" (full text, PMC2709555, CC BY-NC 2.0 UK).",
                read=READ_T365,
            ),
        ],
        "exceptions": [
            "Human Tgs1's Phe655 (F->A, <1 % activity, ECO:0000269 PubMed:18775984) lies on no match state of PF09445 (measured) "
            "and is structural by PubMed:19386620 (\"part of the hydrophobic core\"); its Asn704 and Asn731 (5 % and 4 % of the "
            "wild type) have no yeast source: none of the three is a site.",
        ],
    },
    # ---- T365: the thioester reductase (R) domain, an NRPS/PKS domain the user's decision 43 (2026-10-21) checks ----
    {
        "id": "thioester_reductase_tyr_lys",
        "family": "thioester reductase (R) domain of NRPS-like and NRPS/PKS proteins (NAD_binding_4, SDR-like)",
        "kind": "catalytic",
        "rationale": "The tyrosine and lysine of the YxxxK motif of the reductase (R) domain, its SDR-like active site: "
        "replacing either left no (or almost no) carboxylic acid reductase activity in both references, two fungal "
        "NRPS-like A-T-R proteins. The only rule on an NRPS or PKS domain, by the user's decision 43 (2026-10-21, card "
        "T365); antiSMASH 8.0.4's --asf checks no reductase domain.",
        "models": {
            "PF07993": [
                ("tyrosine", "catalytic tyrosine of the YxxxK motif", True),
                ("lysine", "lysine of the YxxxK motif", True),
            ]
        },
        "references": [
            {
                "uniprot": "Q0CRQ4",
                "entry_version": 94,
                "model": "PF07993",
                "residues": {"tyrosine": "Y863", "lysine": "K867"},
                "sources": [
                    _uniprot("Mutagenesis", 863, "Y->F: Almost completely abolishes the catalytic activity", "ECO:0000269 PubMed:24412543", read=READ_T365),
                    _uniprot("Mutagenesis", 867, "K->A: Completely abolishes the catalytic activity", "ECO:0000269 PubMed:24412543", read=READ_T365),
                    _paper(
                        "24412543",
                        "ATEG_03630 of Aspergillus terreus, the NRPS-like A-T-R reductase of 5-methylorsellinic acid: \"Multiple "
                        "sequence alignment of the R domain with short-chain dehydrogenase/reductase family proteins indicates that "
                        "it contains a conserved TGXXGXXG cofactor binding motif, and a YXXXK active site motif\"; \"we generated "
                        "three single mutants (T690A, Y863F and K867A) of ATEG_03630\"; \"The substitution of the catalytic residue "
                        "lysine with alanine completely abolishes its activity, while mutant Y863F still retains 0.060±0.008% "
                        "activity\"; \"the Tyr residue acts as a catalytic acid/base while the Lys residue can enhance its activity "
                        "by decreasing the tyrosine hydroxyl pKa\" (full text, PMC3943900, a PMC author manuscript).",
                        read=READ_T365,
                    ),
                ],
            },
            {
                "uniprot": "Q7RW48",
                "entry_version": 126,
                "model": "PF07993",
                "residues": {"tyrosine": "Y844", "lysine": "K848"},
                "sources": [
                    _uniprot("Mutagenesis", 844, "Y->A: Abolishes CAR activity", "ECO:0000269 PubMed:29515539", read=READ_T365),
                    _uniprot("Mutagenesis", 848, "K->A: Abolishes CAR activity", "ECO:0000269 PubMed:29515539", read=READ_T365),
                    _paper(
                        "29515539",
                        "The carboxylic acid reductase of Neurospora crassa (NcCAR): \"In the R-domain, Tyr 844, and Lys 848 of the "
                        "GYxxxKxxxE(S) motif (Table 2, entry 10) are essential for catalysis, as their substitution with alanine led "
                        "to complete inactivation of NcCAR\" (full text, PMC5826065, CC BY).",
                        read=READ_T365,
                    ),
                ],
            },
        ],
        "citations": [],
        "exceptions": [
            "The glycine betaine reductase ATRR (ATR12) of Aspergillus nidulans (UniProtKB A0A1U8QWA2), a reference decision 43 "
            "named, is no reference: its paper (PubMed:31061132, read in the published article's eScholarship copy) names the "
            "tyrosine of its R1 domain and no lysine: \"we inactivated each reductase domain by substituting the conserved "
            "catalytic tyrosine residue with phenylalanine (Y811F in R1 and Y1178F in R2)\", R1's mutation having \"essentially "
            "abolished overall carboxylic acid reductase activity\". UniProtKB records it at Tyr812 (Y->F, ECO:0000269), the "
            "sequence's tyrosine (residue 811 is a glycine). Measured, its Tyr812 and Lys816 lie on the two sites' match "
            "states: it reads competent.",
            "The carboxylic acid reductase of Nocardia iowensis (UniProtKB Q6RKB1), the other reference decision 43 named, is no "
            "reference: its paper (PubMed:17102130; the abstract, the full text could not be downloaded here) mutates Ser689, "
            "the phosphopantetheine serine of the carrier domain, outside PF07993, and its Tyr956 and Lys960 are NADP(+) binding "
            "sites by a HAMAP rule only (ECO:0000255). Measured, they lie on the two sites' match states: it reads competent.",
        ],
    },
    # ---- T486: the carboxylesterase / cholinesterase family (Pfam COesterase), an alpha/beta-hydrolase-fold family whose
    # triad is Ser-Glu-His; read on 2026-10-28 ----
    {
        "id": "carboxylesterase_triad",
        "family": "type B carboxylesterase / cholinesterase (alpha/beta-hydrolase fold)",
        "kind": "catalytic",
        "rationale": "The serine, the acid and the histidine of the Ser-Glu-His catalytic triad of the type B carboxylesterases, "
        "cholinesterases and the lipases of this family (Pfam COesterase, in the alpha/beta-hydrolase clan CL0028). All three "
        "are essential here, unlike the acid of the alpha_beta_hydrolase_triad rule: replacing the glutamate with alanine "
        "leaves no detectable activity in human carboxylesterase 1 (E354A) and in human acetylcholinesterase (Glu-334 of the "
        "mature chain, E365 of UniProtKB's precursor), as the serine and the histidine do, and the acid of the family is a "
        "Glu or, in bile salt-activated lipase, an Asp.",
        "models": {
            "PF00135": [
                ("nucleophile", "nucleophilic serine of the Ser-Glu-His catalytic triad", True),
                ("histidine", "histidine of the catalytic triad", True),
                ("acid", "acid of the catalytic triad (Glu; Asp in bile salt-activated lipase)", True),
            ]
        },
        "references": [
            {
                "uniprot": "P23141",
                "entry_version": 231,
                "model": "PF00135",
                "residues": {"nucleophile": "S221", "histidine": "H468", "acid": "E354"},
                "sources": [
                    _uniprot("Active site", 221, "Acyl-ester intermediate", "ECO:0000269 PubMed:12022871", read=READ_T486),
                    _uniprot("Active site", 354, "Charge relay system", "ECO:0000269 PubMed:12022871", read=READ_T486),
                    _uniprot("Active site", 468, "Charge relay system", "ECO:0000269 PubMed:12022871", read=READ_T486),
                    _uniprot("Mutagenesis", 221, "S->A: Loss of activity", "ECO:0000269 PubMed:12022871", read=READ_T486),
                    _uniprot("Mutagenesis", 354, "E->A: Loss of activity", "ECO:0000269 PubMed:12022871", read=READ_T486),
                    _uniprot("Mutagenesis", 468, "H->A: Loss of activity", "ECO:0000269 PubMed:12022871", read=READ_T486),
                    _paper(
                        "12022871",
                        "Human triacylglycerol hydrolase (carboxylesterase 1): \"A putative catalytic triad consisting of a "
                        "nucleophilic serine (S221), glutamic acid (E354), and histidine (H468) was identified. Site-directed "
                        "mutagenesis of the residues (S221A, E354A, and H468A) yielded a catalytically inactive enzyme\" "
                        "(abstract).",
                        read=READ_T486,
                    ),
                ],
            },
            {
                # UniProtKB numbers the precursor: the paper's (mature chain) Ser-203, His-447 and Glu-334 are 234, 478 and 365.
                "uniprot": "P22303",
                "entry_version": 244,
                "model": "PF00135",
                "residues": {"nucleophile": "S234", "histidine": "H478", "acid": "E365"},
                "sources": [
                    _uniprot("Active site", 234, "Acyl-ester intermediate", "none given in the entry", read=READ_T486),
                    _uniprot("Active site", 365, "Charge relay system", "none given in the entry", read=READ_T486),
                    _uniprot("Active site", 478, "Charge relay system", "none given in the entry", read=READ_T486),
                    _uniprot("Mutagenesis", 234, "S->A: Loss of activity", "ECO:0000269 PubMed:1517212", read=READ_T486),
                    _uniprot("Mutagenesis", 365, "E->A: Loss of activity", "ECO:0000269 PubMed:1517212", read=READ_T486),
                    _uniprot("Mutagenesis", 478, "H->A: Loss of activity", "ECO:0000269 PubMed:1517212", read=READ_T486),
                    _paper(
                        "1517212",
                        "Human acetylcholinesterase, the mature chain's numbering (31 less than UniProtKB's): \"Evidence for the "
                        "involvement of Ser-203, His-447, and Glu-334 in the catalytic triad of human acetylcholinesterase was "
                        "provided by substitution of these amino acids by alanine residues. Of 20 amino acid positions mutated so "
                        "far in human acetylcholinesterase (AChE), these three were unique in abolishing detectable enzymatic "
                        "activity\"; \"Attempts to convert the AChE triad into a Cys-His-Glu or Ser-His-Asp configuration by "
                        "site-directed mutagenesis did not yield effective AChE activity\" (abstract).",
                        read=READ_T486,
                    ),
                ],
            },
            {
                "uniprot": "P21836",
                "entry_version": 209,
                "model": "PF00135",
                "residues": {"nucleophile": "S234", "histidine": "H478", "acid": "E365"},
                "sources": [
                    _mcsa(922, "Ser203, Glu334, His447 in the numbering of PDB 1MAH, residues 234, 365 and 478 of the sequence (mouse acetylcholinesterase)", read=READ_T486),
                    _uniprot("Active site", 234, "Acyl-ester intermediate", "none given in the entry", read=READ_T486),
                ],
            },
            {
                "uniprot": "P30122",
                "entry_version": 145,
                "model": "PF00135",
                "residues": {"nucleophile": "S212", "histidine": "H453", "acid": "D338"},
                "sources": [
                    _mcsa(401, "Ser194, Asp320, His435 in the numbering of PDB 1AQL, residues 212, 338 and 453 of the sequence (bile salt-activated lipase of Bos taurus)", read=READ_T486),
                    _uniprot("Active site", 212, "Acyl-ester intermediate", "none given in the entry", read=READ_T486),
                ],
            },
            {
                "uniprot": "P22394",
                "entry_version": 120,
                "model": "PF00135",
                "residues": {"nucleophile": "S236", "histidine": "H482", "acid": "E373"},
                "sources": [
                    _mcsa(520, "Ser217, Glu354, His463 in the numbering of PDB 1THG, residues 236, 373 and 482 of the sequence (triacylglycerol lipase, type B carboxylesterase, of the fungus Geotrichum candidum)", read=READ_T486),
                    _uniprot("Active site", 236, "Acyl-ester intermediate", "none given in the entry", read=READ_T486),
                ],
            },
            {
                "uniprot": "P79066",
                "entry_version": 100,
                "model": "PF00135",
                "residues": {"nucleophile": "S236", "histidine": "H482", "acid": "E373"},
                "sources": [
                    _uniprot("Active site", 236, "Acyl-ester intermediate", "ECO:0000269 PubMed:8464065", read=READ_T486),
                    _uniprot("Active site", 373, "Charge relay system", "ECO:0000269 PubMed:8464065", read=READ_T486),
                    _uniprot("Active site", 482, "Charge relay system", "ECO:0000269 PubMed:8464065", read=READ_T486),
                ],
            },
            {
                "uniprot": "P37967",
                "entry_version": 146,
                "model": "PF00135",
                "residues": {"nucleophile": "S189", "histidine": "H399", "acid": "E310"},
                "sources": [
                    _mcsa(900, "Ser189, Glu310, His399 (para-nitrobenzyl esterase of Bacillus subtilis, PDB 1QE3)", read=READ_T486),
                    _uniprot("Active site", 189, "Acyl-ester intermediate", "ECO:0000255 PROSITE-ProRule:PRU10039", read=READ_T486),
                ],
            },
        ],
        "citations": [
            _paper(
                "1409539",
                "Only the histidine in the nucleophile-histidine-acid catalytic triad is completely conserved, with the "
                "nucleophile and acid loops accommodating more than one type of amino acid (abstract): in this family the "
                "acid loop holds a Glu (six of the seven references) or an Asp (bile salt-activated lipase, M-CSA M0401).",
                read=READ_T486,
            ),
        ],
        "exceptions": [
            "Not every protein of PF00135 has the triad. Measured on the 165 reviewed UniProtKB entries of the family "
            "(searched 2026-10-28): 121 carry Ser, Glu or Asp, and His on the three match states (102 SEH, 19 SDH). The "
            "rest read degraded or, as fragments, truncated_model: among them the neuroligins (human NLGN1, Q8N2Q7: Gly on "
            "the serine's state) and the thyroglobulins (human TG, P01266: Arg, Asp and Leu on the three states) lack the "
            "serine.",
            "Fungal members of secondary-metabolite and detoxification clusters that UniProtKB places in the family read "
            "degraded (measured): VdtD of Paecilomyces variotii (A0A443HK52, named 'Inactive carboxylesterase-like protein "
            "VdtD', Asp on the serine's state), aacG of Aspergillus aculeatus (A0A1L9X9H4, Ser on the histidine's state, its "
            "function 'has still to be characterized') and FDB34 of Fusarium verticillioides (W7MSI0, Asn on the acid's "
            "state, named a carboxylic ester hydrolase). The rule says which triad residues a protein has, not what it does: "
            "no source read here shows an ester hydrolysis by aacG or FDB34.",
        ],
    },
    # T820 (2026-11-20): nine families that had no rule, each surveyed on the reviewed UniProtKB entries of its model before it was written
    {
        "id": "aldo_keto_reductase_tyr_lys",
        # the reviewed UniProtKB entries with a domain of the model that lacks an essential residue (measured 2026-11-20; the exceptions below name them)
        "members_without": {"PF00248": ["P02532", "P0DKI7", "P17264", "P25612"]},
        "family": "aldo-keto reductase (AKR)",
        "kind": "catalytic",
        "rationale": "The tyrosine that gives the proton to the substrate's carbonyl and the lysine that lowers its pKa; the "
        "aspartate and the histidine of the tetrad are recorded, not decisive: the histidine's place holds a glutamate in the "
        "steroid 5-beta-reductases and another residue in other active members (measured, see the exceptions).",
        "models": {
            "PF00248": [
                ("tyrosine", "catalytic tyrosine of the aldo-keto reductase tetrad (proton donor)", True),
                ("lysine", "lysine of the tetrad, which lowers the pKa of the tyrosine", True),
                ("aspartate", "aspartate of the tetrad", False),
                ("histidine", "histidine of the tetrad", False),
            ]
        },
        "extra_residues": {
            ("PF00248", "histidine"): {
                "E": "steroid 5-beta-reductase AKR1D1 has a glutamate there (UniProtKB P51857 Glu120, E->A 'Loss of activity', ECO:0000269 PubMed:18407998)",
            },
        },
        "references": [
            {
                "uniprot": "P15121",
                "entry_version": 256,
                "model": "PF00248",
                "residues": {"tyrosine": "Y49", "lysine": "K78", "aspartate": "D44", "histidine": "H111"},
                "sources": [
                    _mcsa(725, "Tyr49: proton acceptor, proton donor; Lys78: electrostatic stabiliser, modifies pKa; Asp44 and His111: electrostatic stabiliser (human aldose reductase)", read=READ_T820),
                    _uniprot("Active site", 49, "Proton donor", "ECO:0000269 PubMed:15272156, 9405046; PDB:2ACU", read=READ_T820),
                    _uniprot("Mutagenesis", 49, "Y->F: Complete loss of glyceraldehyde oxidoreductase activity", "ECO:0000269 PubMed:8245005", read=READ_T820),
                    _uniprot("Site", 78, "Lowers pKa of active site Tyr", "none given in the entry", read=READ_T820),
                    _uniprot("Mutagenesis", 78, "K->M: Reduced glyceraldehyde oxidoreductase activity", "ECO:0000269 PubMed:8245005", read=READ_T820),
                ],
            },
            {
                "uniprot": "Q04828",
                "entry_version": 232,
                "model": "PF00248",
                "residues": {"tyrosine": "Y55", "lysine": "K84", "aspartate": "D50", "histidine": "H117"},
                "sources": [
                    _mcsa(858, "Tyr55 and His117: proton shuttle (general acid/base); Lys84: modifies pKa; Asp50: electrostatic stabiliser (human indanol dehydrogenase, AKR1C1)", read=READ_T820),
                ],
            },
            {
                "uniprot": "P14550",
                "entry_version": 233,
                "model": "PF00248",
                "residues": {"tyrosine": "Y50", "lysine": "K80"},
                "sources": [
                    _uniprot("Active site", 50, "Proton donor", "ECO:0000269 PubMed:7669785", read=READ_T820),
                    _uniprot("Mutagenesis", 50, "Y->F: Complete loss of enzymatic activity", "ECO:0000269 PubMed:7669785", read=READ_T820),
                    _uniprot("Site", 80, "Lowers pKa of active site Tyr", "ECO:0000269 PubMed:7669785", read=READ_T820),
                    _uniprot("Mutagenesis", 80, "K->M: Complete loss of enzymatic activity", "ECO:0000269 PubMed:7669785", read=READ_T820),
                ],
            },
            {
                "uniprot": "Q76L36",
                "entry_version": 84,
                "model": "PF00248",
                "residues": {"tyrosine": "Y63", "lysine": "K88", "aspartate": "D58", "histidine": "H125"},
                "sources": [
                    _uniprot("Mutagenesis", 63, "Y->A: Decreased catalytic activity to 0.17% of wild-type (conjugated polyketone reductase C2 of the yeast Lodderomyces parapsilosis)", "ECO:0000269 PubMed:23828603", read=READ_T820),
                    _uniprot("Mutagenesis", 88, "K->A: Loss of catalytic activity", "ECO:0000269 PubMed:23828603", read=READ_T820),
                    _uniprot("Mutagenesis", 58, "D->A: Decreased catalytic activity to 4.8% of wild-type", "ECO:0000269 PubMed:23828603", read=READ_T820),
                    _uniprot("Mutagenesis", 125, "H->A: Decreased catalytic activity to 1.5% of wild-type", "ECO:0000269 PubMed:23828603", read=READ_T820),
                ],
            },
        ],
        "citations": [],
        "exceptions": [
            "Measured on the 300 reviewed UniProtKB entries of PF00248 (searched 2026-11-20): of the 289 whose domain covers the "
            "two states, 285 carry the tyrosine and the lysine. The four others read degraded: the rho crystallins of two frogs "
            "(P17264, P02532: Thr on the tyrosine's state), the putative aryl-alcohol dehydrogenase AAD3 of yeast (P25612: Cys) "
            "and STORR of the opium poppy (P0DKI7: Met on the lysine's state).",
            "On the histidine's state 264 of the 296 entries that cover it have His; the potassium-channel beta subunits (Asn), "
            "the steroid 5-beta-reductases (Glu, allowed) and eight entries with Ala (the yeast pyridoxal reductases among them) do not, which is why the "
            "histidine does not decide the label.",
        ],
    },
    {
        "id": "gmc_oxidoreductase_histidine",
        # the reviewed UniProtKB entries with a domain of the model that lacks an essential residue (measured 2026-11-20; the exceptions below name them)
        "members_without": {"PF05199": ["A0A1L9WN49", "A0A248QE08", "A4UHS8", "A8JHB7", "C8VDT4", "M2Y151", "P0DO29", "Q12062"]},
        "family": "glucose-methanol-choline (GMC) oxidoreductase",
        "kind": "catalytic",
        "rationale": "The active-site histidine of the C-terminal domain, the base that takes the proton of the substrate's "
        "hydroxyl. The second active-site residue, a histidine or an asparagine, is recorded, not decisive: it varies among "
        "active members (measured, see the exceptions).",
        "models": {
            "PF05199": [
                ("histidine", "active-site histidine of the GMC oxidoreductases (proton acceptor)", True),
                ("his_asn", "second active-site residue of the GMC oxidoreductases, a histidine or an asparagine", False),
            ]
        },
        "references": [
            {
                "uniprot": "P13006",
                "entry_version": 149,
                "model": "PF05199",
                "residues": {"histidine": "H538"},
                "sources": [
                    _mcsa(567, "His538: proton acceptor (glucose oxidase of Aspergillus niger)", read=READ_T820),
                    _uniprot("Active site", 538, "Proton acceptor", "ECO:0000269 PubMed:8421298; PDB:1GAL", read=READ_T820),
                ],
            },
            {
                "uniprot": "Q01738",
                "entry_version": 153,
                "model": "PF05199",
                "residues": {"histidine": "H707", "his_asn": "N750"},
                "sources": [
                    _mcsa(673, "His707: electrostatic stabiliser, proton acceptor, proton donor; Asn750: activator, electrostatic stabiliser (cellobiose dehydrogenase of the fungus Phanerodontia chrysosporium)", read=READ_T820),
                ],
            },
            {
                "uniprot": "Q945K2",
                "entry_version": 96,
                "model": "PF05199",
                "residues": {"histidine": "H486", "his_asn": "H524"},
                "sources": [
                    _mcsa(941, "His486: electrostatic stabiliser; His524: proton acceptor, proton donor ((R)-mandelonitrile lyase of almond)", read=READ_T820),
                    _uniprot("Mutagenesis", 486, "H->N: Loss of 95% of the catalytic activity", "ECO:0000269 PubMed:19256550", read=READ_T820),
                    _uniprot("Mutagenesis", 524, "H->N: Loss of 95% of the catalytic activity", "ECO:0000269 PubMed:19256550", read=READ_T820),
                ],
            },
        ],
        "citations": [],
        "exceptions": [
            "Measured on the 230 reviewed UniProtKB entries of PF05199 (searched 2026-11-20): 222 carry the histidine. The "
            "eight others read degraded, and UniProtKB names none of them an oxidase or a dehydrogenase of the usual kind but "
            "two: the versicolorin B synthases, cyclases of the aflatoxin, sterigmatocystin and dothistromin pathways (Q12062, "
            "C8VDT4, A4UHS8, M2Y151: Ala), the fatty acid photodecarboxylases of two algae (A0A248QE08, A8JHB7: Ala), EriK of "
            "Hericium erinaceus (P0DO29: Arg) and AcuG of Aspergillus aculeatus (A0A1L9WN49: Gln).",
            "The second residue is an asparagine in 179 of the 230, a histidine in 36 and another residue "
            "in 15 (citrinin's CitC among them: Ala), which is why it does not decide the label.",

            "The cholesterol oxidase of Brevibacterium sterolicum (UniProtKB P22637, M-CSA M0354) is no reference: its His492 and "
            "Asn530 lie on the same two match states, but its alignment to PF05199 spans 40 % of the model (measured), so a member "
            "that divergent reads truncated_model.",
        ],
    },
    {
        "id": "fe2og_oxygenase_facial_triad",
        # the reviewed UniProtKB entries with a domain of the model that lacks an essential residue (measured 2026-11-20; the exceptions below name them)
        "members_without": {"PF03171": ["O71188", "O71189", "P20951", "P54891", "Q64962", "Q65652", "Q91QZ3"], "PF02668": ["Q4W9F7", "Q4WED9"]},
        "family": "2-oxoglutarate- and Fe(II)-dependent oxygenase",
        "kind": "metal_ligand",
        "rationale": "The two histidines and the carboxylate (an aspartate, or a glutamate in the TauD-like fold) that hold the "
        "catalytic iron: the 2-His-1-carboxylate facial triad.",
        "models": {
            "PF03171": [
                ("his1", "first histidine of the iron-binding facial triad (HxD/E...H)", True),
                ("acid", "carboxylate of the iron-binding facial triad", True),
                ("his2", "second histidine of the iron-binding facial triad", True),
            ],
            "PF02668": [
                ("his1", "first histidine of the iron-binding facial triad (HxD/E...H)", True),
                ("acid", "carboxylate of the iron-binding facial triad", True),
                ("his2", "second histidine of the iron-binding facial triad", True),
            ],
        },
        "extra_residues": {
            ("PF02668", "acid"): {
                "E": "clavaminate synthase 1 holds its iron with a glutamate there (UniProtKB Q05581, binding sites His144, Glu146 and His279 'Fe cation'; measured on the model: Glu146 lies on the carboxylate's state)",
            },
        },
        "references": [
            {
                "uniprot": "P05326",
                "entry_version": 178,
                "model": "PF03171",
                "residues": {"his1": "H214", "acid": "D216", "his2": "H270"},
                "sources": [
                    _mcsa(145, "His214, Asp216, His270: metal ligand (isopenicillin N synthase of Aspergillus nidulans)", read=READ_T820),
                    _uniprot("Binding site", 214, "Fe(2+)", "ECO:0000255 PROSITE-ProRule:PRU00805; PDB:1BK0", read=READ_T820),
                    _uniprot("Binding site", 216, "Fe(2+)", "ECO:0000255 PROSITE-ProRule:PRU00805; PDB:1BK0", read=READ_T820),
                    _uniprot("Binding site", 270, "Fe(2+)", "ECO:0000255 PROSITE-ProRule:PRU00805; PDB:1BK0", read=READ_T820),
                ],
            },
            {
                "uniprot": "Q96323",
                "entry_version": 179,
                "model": "PF03171",
                "residues": {"his1": "H232", "acid": "D234", "his2": "H288"},
                "sources": [
                    _mcsa(685, "His232, Asp234, His288: metal ligand (anthocyanidin synthase of Arabidopsis thaliana)", read=READ_T820),
                    _uniprot("Binding site", 232, "Fe cation; catalytic", "ECO:0000269 PubMed:11796114, 16106293", read=READ_T820),
                    _uniprot("Binding site", 234, "Fe cation; catalytic", "ECO:0000269 PubMed:11796114, 16106293", read=READ_T820),
                    _uniprot("Binding site", 288, "Fe cation; catalytic", "ECO:0000269 PubMed:11796114, 16106293", read=READ_T820),
                ],
            },
            {
                "uniprot": "P37610",
                "entry_version": 186,
                "model": "PF02668",
                "residues": {"his1": "H99", "acid": "D101", "his2": "H255"},
                "sources": [
                    _mcsa(129, "His99, Asp101, His255: metal ligand (taurine dioxygenase of Escherichia coli)", read=READ_T820),
                    _uniprot("Binding site", 99, "Fe cation; catalytic", "ECO:0000269 PubMed:11955067, 12741810", read=READ_T820),
                    _uniprot("Binding site", 101, "Fe cation; catalytic", "ECO:0000269 PubMed:11955067, 12741810", read=READ_T820),
                    _uniprot("Binding site", 255, "Fe cation; catalytic", "ECO:0000269 PubMed:11955067, 12741810", read=READ_T820),
                ],
            },
            {
                "uniprot": "C8VSZ2",
                "entry_version": 67,
                "model": "PF02668",
                "residues": {"his1": "H149", "acid": "D151", "his2": "H340"},
                "sources": [
                    _uniprot("Mutagenesis", 149, "H->A: Impairs catalytic activity (xanthine dioxygenase XanA of Aspergillus nidulans)", "ECO:0000269 PubMed:18036331", read=READ_T820),
                    _uniprot("Mutagenesis", 151, "D->A: Impairs catalytic activity", "ECO:0000269 PubMed:18036331", read=READ_T820),
                    _uniprot("Mutagenesis", 340, "H->A: Exhibits only 0.17% of the wild-type enzyme activity", "ECO:0000269 PubMed:18036331", read=READ_T820),
                ],
            },
            {
                "uniprot": "P10088",
                "entry_version": 149,
                "model": "PF02668",
                "residues": {"his1": "H114", "acid": "D116", "his2": "H263"},
                "sources": [
                    _uniprot("Mutagenesis", 114, "H->A: Loss of activity (2,4-dichlorophenoxyacetate dioxygenase TfdA)", "ECO:0000269 PubMed:10777523", read=READ_T820),
                    _uniprot("Mutagenesis", 116, "D->A: Loss of activity", "ECO:0000269 PubMed:10777523", read=READ_T820),
                    _uniprot("Mutagenesis", 263, "H->A: Loss of activity", "ECO:0000269 PubMed:10777523", read=READ_T820),
                ],
            },
        ],
        "citations": [],
        "exceptions": [
            "Measured on the 279 reviewed UniProtKB entries of PF03171 (searched 2026-11-20): of the 277 whose domain covers the "
            "three states, 270 carry His, Asp and His. The seven others read degraded and are all replication proteins of plant "
            "viruses (O71188, O71189, P20951, P54891, Q64962, Q65652, Q91QZ3).",
            "Measured on the 73 reviewed UniProtKB entries of PF02668: of the 71 domains that cover the three states, 69 carry "
            "His, Asp or Glu, and His. The two others read degraded: the isocyanide synthases XanB (Q4WED9: Thr on the first "
            "histidine's state) and IcsA (Q4W9F7: Gln) of Aspergillus fumigatus, fusion proteins whose isocyanide-synthase "
            "domain is another one (PF05141). The rule says which ligands the domain has, not what the protein does.",
        ],
    },
    {
        "id": "polyprenyl_synthase_farm",
        # the reviewed UniProtKB entries with a domain of the model that lacks an essential residue (measured 2026-11-20; the exceptions below name them)
        "members_without": {"PF00348": ["A0A7J6FUX2", "Q15FB7", "Q33DR3", "Q5U2R1", "Q86YH6"]},
        "family": "trans-isoprenyl diphosphate synthase (polyprenyl synthetase)",
        "kind": "metal_ligand",
        "rationale": "The first and the last aspartate of the first aspartate-rich motif (FARM, DDxxD), ligands of the Mg(2+) "
        "ions that bind the allylic diphosphate. The two aspartates of the second motif (SARM) are recorded, not decisive: "
        "the first is an asparagine in active members (measured, see the exceptions).",
        "models": {
            "PF00348": [
                ("farm_asp1", "first aspartate of the first aspartate-rich motif (FARM, DDxxD), a Mg(2+) ligand", True),
                ("farm_asp2", "last aspartate of the first aspartate-rich motif (FARM, DDxxD), a Mg(2+) ligand", True),
                ("sarm_asp1", "first aspartate of the second aspartate-rich motif (SARM)", False),
                ("sarm_asp2", "second aspartate of the second aspartate-rich motif (SARM)", False),
            ]
        },
        "extra_residues": {
            ("PF00348", "sarm_asp1"): {
                "N": "chrysanthemyl diphosphate synthase has an asparagine there (UniProtKB P0C565 Asn283, site 'Required for catalytic activities', ECO:0000269 PubMed:25378387)",
            },
        },
        "references": [
            {
                "uniprot": "P08836",
                "entry_version": 132,
                "model": "PF00348",
                "residues": {"farm_asp1": "D117", "farm_asp2": "D121", "sarm_asp1": "D257", "sarm_asp2": "D258"},
                "sources": [
                    _mcsa(253, "Asp117, Asp121 and Asp257: metal ligand; Asp258: activator (geranyltranstransferase: avian farnesyl diphosphate synthase)", read=READ_T820),
                    _uniprot("Binding site", 117, "Mg(2+)", "none given in the entry", read=READ_T820),
                    _uniprot("Binding site", 121, "Mg(2+)", "none given in the entry", read=READ_T820),
                ],
            },
            {
                "uniprot": "P14324",
                "entry_version": 251,
                "model": "PF00348",
                "residues": {"farm_asp1": "D169", "farm_asp2": "D173"},
                "sources": [
                    _uniprot("Binding site", 169, "Mg(2+)", "ECO:0000269 PubMed:16684881; PDB:1ZW5", read=READ_T820),
                    _uniprot("Binding site", 173, "Mg(2+)", "ECO:0000269 PubMed:16684881; PDB:1ZW5", read=READ_T820),
                ],
            },
            {
                "uniprot": "Q12051",
                "entry_version": 186,
                "model": "PF00348",
                "residues": {"farm_asp1": "D75", "farm_asp2": "D79"},
                "sources": [
                    _uniprot("Binding site", 75, "Mg(2+) (geranylgeranyl diphosphate synthase BTS1 of Saccharomyces cerevisiae)", "ECO:0000269 PubMed:16554305, 17535895", read=READ_T820),
                    _uniprot("Binding site", 79, "Mg(2+)", "ECO:0000269 PubMed:16554305, 17535895", read=READ_T820),
                ],
            },
        ],
        "citations": [],
        "exceptions": [
            "Measured on the 228 reviewed UniProtKB entries of PF00348 (searched 2026-11-20): 223 of the 228 domains that cover "
            "the two states carry both aspartates. The five others read degraded: subunit 2 of the decaprenyl-diphosphate "
            "synthase of three mammals (Q86YH6, Q5U2R1, Q33DR3: Arg and Asn), the small subunit of a heterodimeric "
            "geranylgeranyl diphosphate synthase of hemp (A0A7J6FUX2: Glu) and LtmE of Epichloe festucae (Q15FB7: Asn on the "
            "second state).",
            "On the first SARM state 197 of the 225 domains that cover it have Asp and 22 Asn (chrysanthemyl diphosphate "
            "synthase and its relatives, allowed), which is why the SARM does not decide the label.",
        ],
    },
    {
        "id": "aspartic_peptidase_a1_dyad",
        # the reviewed UniProtKB entries with a domain of the model that lacks an essential residue (measured 2026-11-20; the exceptions below name them)
        "members_without": {"PF00026": ["O59774", "Q28755", "Q8IM15", "Q9Y006", "S0ELJ9"]},
        "family": "pepsin-like aspartic peptidase (peptidase A1)",
        "kind": "catalytic",
        "rationale": "The two aspartates that activate the water of the peptide-bond hydrolysis, one in each lobe (the D-T/S-G "
        "motifs).",
        "models": {
            "PF00026": [
                ("asp1", "catalytic aspartate of the N-terminal lobe", True),
                ("asp2", "catalytic aspartate of the C-terminal lobe", True),
            ]
        },
        "references": [
            {
                "uniprot": "P00791",
                "entry_version": 187,
                "model": "PF00026",
                "residues": {"asp1": "D91", "asp2": "D274"},
                "sources": [
                    _uniprot("Active site", 91, "active site (pig pepsin A)", "ECO:0000269 PubMed:1097438, 4897201", read=READ_T820),
                    _uniprot("Mutagenesis", 91, "D->A: Loss of activity", "ECO:0000269 PubMed:2494172", read=READ_T820),
                    _uniprot("Active site", 274, "active site", "ECO:0000269 PubMed:1097438, 4897201", read=READ_T820),
                ],
            },
            {
                "uniprot": "Q59VH7",
                "entry_version": 120,
                "model": "PF00026",
                "residues": {"asp1": "D244", "asp2": "D464"},
                "sources": [
                    _uniprot("Mutagenesis", 244, "D->A: Abolishes catalytic activity (secreted aspartic protease 7 of Candida albicans)", "ECO:0000269 PubMed:22384266", read=READ_T820),
                    _uniprot("Mutagenesis", 464, "D->A: Abolishes catalytic activity", "ECO:0000269 PubMed:22384266", read=READ_T820),
                ],
            },
            {
                "uniprot": "P00798",
                "entry_version": 122,
                "model": "PF00026",
                "residues": {"asp1": "D33", "asp2": "D213"},
                "sources": [
                    _uniprot("Active site", 33, "active site (penicillopepsin 1 of Penicillium janthinellum)", "ECO:0000269 PubMed:5475460", read=READ_T820),
                    _uniprot("Active site", 213, "active site", "ECO:0000269 PubMed:5475460", read=READ_T820),
                ],
            },
            {
                "uniprot": "P56272",
                "entry_version": 104,
                "model": "PF00026",
                "residues": {"asp1": "D32", "asp2": "D214"},
                "sources": [
                    _mcsa(396, "Asp32 and Asp214: proton acceptor, proton donor (aspartic peptidase: pepsin 2B of Atlantic cod)", read=READ_T820),
                ],
            },
        ],
        "citations": [],
        "exceptions": [
            "Measured on the 246 reviewed UniProtKB entries of PF00026 (searched 2026-11-20): of the 226 domains that cover the "
            "two states, 221 carry both aspartates. The five others read degraded: the histo-aspartic protease of Plasmodium "
            "falciparum (Q8IM15, Q9Y006: His on the first state; an active peptidase, the family's known exception), the "
            "pregnancy-associated glycoprotein 1 of sheep (Q28755: Gly, named inactive), yapsin 1 of Schizosaccharomyces pombe "
            "(O59774: Gln) and FUS4 of the fusarin cluster of Fusarium fujikuroi (S0ELJ9: Arg on the second state).",
        ],
    },
    {
        "id": "dmats_diphosphate_arginine",
        # the reviewed UniProtKB entries with a domain of the model that lacks an essential residue (measured 2026-11-20; the exceptions below name them)
        "members_without": {"PF11991": ["A8M6W6"]},
        "family": "aromatic prenyltransferase of the DMATS family",
        "kind": "catalytic",
        "rationale": "The arginine that binds the diphosphate of the prenyl donor. The glutamate that binds the indole N-H of "
        "the acceptor is recorded, not decisive: characterized members that prenylate other acceptors hold a glutamine or an "
        "asparagine there (measured, see the exceptions).",
        "models": {
            "PF11991": [
                ("arginine", "arginine that binds the diphosphate of the prenyl donor", True),
                ("glutamate", "glutamate that binds the indole N-H of the prenyl acceptor", False),
            ]
        },
        "references": [
            {
                "uniprot": "Q50EL0",
                "entry_version": 110,
                "model": "PF11991",
                "residues": {"arginine": "R100", "glutamate": "E89"},
                "sources": [
                    _uniprot("Binding site", 100, "dimethylallyl diphosphate (tryptophan dimethylallyltransferase FgaPT2 of Aspergillus fumigatus)", "ECO:0000269 PubMed:19706516", read=READ_T820),
                    _uniprot("Mutagenesis", 100, "R->D,Q: Nearly abolishes tryptophan dimethylallyltransferase activity", "ECO:0000269 PubMed:19706516", read=READ_T820),
                    _uniprot("Mutagenesis", 89, "E->A: Abolishes tryptophan dimethylallyltransferase activity", "ECO:0000269 PubMed:19706516", read=READ_T820),
                ],
            },
            {
                "uniprot": "E0Y3X1",
                "entry_version": 41,
                "model": "PF11991",
                "residues": {"arginine": "R122", "glutamate": "E108"},
                "sources": [
                    _uniprot("Mutagenesis", 122, "R->G,H: Leads to less than 2% catalytic activity (deoxybrevianamide E synthase NotF)", "ECO:0000269 PubMed:20722388", read=READ_T820),
                    _uniprot("Mutagenesis", 108, "E->D,G: Leads to less than 8% catalytic activity", "ECO:0000269 PubMed:20722388", read=READ_T820),
                ],
            },
        ],
        "citations": [],
        "exceptions": [
            "Measured on the 96 reviewed UniProtKB entries of PF11991 (95 of them fungal; searched 2026-11-20): 95 carry the "
            "arginine; CymD of the bacterium Salinispora arenicola (A8M6W6: Gln) reads degraded.",
            "On the glutamate's state 71 of the 96 have Glu, 11 Gln (the indole-diterpene prenyltransferases, PaxD Q9C451 among "
            "them) and 7 Asn (NscD of the neosartoricin clusters), which is why the glutamate does not decide the label.",
        ],
    },
    {
        "id": "carrier_protein_ppant_serine",
        # the reviewed UniProtKB entries with a domain of the model that lacks an essential residue (measured 2026-11-20; the exceptions below name them)
        "members_without": {"PF00550": ["A0A318Z3U0", "J4W1I9", "P0DJH0", "P9WED9", "Q2T4N1", "Q4WT66", "Q54LZ8", "Q6W4T3"]},
        "family": "acyl and peptidyl carrier protein domain (phosphopantetheine attachment site)",
        "kind": "cofactor_attachment",
        "rationale": "The serine that carries the 4'-phosphopantetheine arm, without which the domain carries no substrate. "
        "antiSMASH's active-site finder checks it on the ACP of a polyketide synthase; this rule also reads the thiolation "
        "(peptidyl carrier) domains of nonribosomal peptide synthetases, which the finder does not check.",
        "models": {"PF00550": [("serine", "serine that carries the 4'-phosphopantetheine arm", True)]},
        "references": [
            {
                "uniprot": "P0A6A8",
                "entry_version": 168,
                "model": "PF00550",
                "residues": {"serine": "S37"},
                "sources": [
                    _uniprot("Modified residue", 37, "O-(pantetheine 4'-phosphoryl)serine (acyl carrier protein of Escherichia coli)", "ECO:0000269 PubMed:4882207", read=READ_T820),
                    _uniprot("Mutagenesis", 37, "S->A,T: Loss of phosphopantetheinylation, and inhibition of cell growth", "ECO:0000269 PubMed:7673201", read=READ_T820),
                ],
            },
            {
                "uniprot": "P11454",
                "entry_version": 218,
                "model": "PF00550",
                "residues": {"serine": "S1006"},
                "sources": [
                    _uniprot("Modified residue", 1006, "O-(pantetheine 4'-phosphoryl)serine (enterobactin synthase component F, a nonribosomal peptide synthetase)", "ECO:0000269 PubMed:10375542, 26762461, 27597544", read=READ_T820),
                ],
            },
            {
                "uniprot": "P07702",
                "entry_version": 222,
                "model": "PF00550",
                "residues": {"serine": "S880"},
                "sources": [
                    _uniprot("Modified residue", 880, "O-(pantetheine 4'-phosphoryl)serine (L-2-aminoadipate reductase Lys2 of Saccharomyces cerevisiae)", "ECO:0000269 PubMed:10320345", read=READ_T820),
                ],
            },
            {
                "uniprot": "C8V7P4",
                "entry_version": 85,
                "model": "PF00550",
                "residues": {"serine": "S785"},
                "sources": [
                    _uniprot("Mutagenesis", 785, "S->A: Inactivates the T domain by completely abolishing the incorporation of L-tryptophan (nonribosomal peptide synthetase IvoA of Aspergillus nidulans)", "ECO:0000269 PubMed:31573806", read=READ_T820),
                ],
            },
        ],
        "citations": [],
        "exceptions": [
            "Measured on the 1,386 reviewed UniProtKB entries of PF00550 (2,007 domains; searched 2026-11-20): 1,999 domains "
            "carry the serine. The eight others read degraded: a domain of the fungal synthetases MlfA (A0A318Z3U0: Phe), "
            "BBA_06727 of Beauveria bassiana (J4W1I9: Leu) and NRPS1 of Aspergillus fumigatus (Q4WT66: Val), the acyl "
            "carrier-like protein KpbD (P9WED9: Asp), ThaG of Burkholderia thailandensis (Q2T4N1: Ala), the anguibactin system "
            "regulator AngR of two Vibrio strains (P0DJH0, Q6W4T3: Ala) and an uncharacterized protein of Dictyostelium "
            "(Q54LZ8: a deletion). A synthetase with several carrier domains reads degraded when one of them lacks the serine.",
        ],
    },
    {
        "id": "condensation_domain_hhxxxdg",
        # the reviewed UniProtKB entries with a domain of the model that lacks an essential residue (measured 2026-11-20; the exceptions below name them)
        "members_without": {"PF00668": ["A0A0S6XHH0"]},
        "family": "condensation domain of nonribosomal peptide synthetases (HHxxxDG motif)",
        "kind": "catalytic_motif",
        "rationale": "The aspartate of the HHxxxDG motif, which every domain of the model carries. The second histidine of the "
        "motif, the proposed catalytic base, is recorded, not decisive: one domain in twenty holds another residue, in "
        "characterized synthetases too (measured, see the exceptions).",
        "models": {
            "PF00668": [
                ("aspartate", "aspartate of the HHxxxDG motif of the condensation domain", True),
                ("histidine", "second histidine of the HHxxxDG motif of the condensation domain", False),
            ]
        },
        "references": [
            {
                "uniprot": "P9WIK7",
                "entry_version": 55,
                "model": "PF00668",
                "residues": {"aspartate": "D170", "histidine": "H166"},
                "sources": [
                    _uniprot("Mutagenesis", 170, "D->A: Loss of sulfolipid-1 (SL-1) production (acyltransferase PapA2 of Mycobacterium tuberculosis, a protein of the condensation-domain family)", "ECO:0000269 PubMed:17259623", read=READ_T820),
                    _uniprot("Mutagenesis", 166, "H->A: Loss of sulfolipid-1 (SL-1) production", "ECO:0000269 PubMed:17259623", read=READ_T820),
                ],
            },
            {
                "uniprot": "P9WIK9",
                "entry_version": 51,
                "model": "PF00668",
                "residues": {"aspartate": "D175", "histidine": "H171"},
                "sources": [
                    _uniprot("Mutagenesis", 175, "D->A: Loss of sulfolipid-1 (SL-1) production (acyltransferase PapA1 of Mycobacterium tuberculosis)", "ECO:0000269 PubMed:17259623", read=READ_T820),
                    _uniprot("Mutagenesis", 171, "H->A: Loss of sulfolipid-1 (SL-1) production", "ECO:0000269 PubMed:17259623", read=READ_T820),
                ],
            },
        ],
        "citations": [
            _paper(
                "31573806",
                "In the nonribosomal peptide synthetase IvoA of Aspergillus nidulans, replacing the motif's histidine of either "
                "condensation-type domain by alanine (H963A, H1428A) 'compromises the catalytic activity, but does not affect "
                "substrate binding at the A domain' (UniProtKB C8V7P4, mutagenesis features, ECO:0000269); both histidines lie "
                "on the histidine's match state (measured).",
                read=READ_T820,
            ),
        ],
        "exceptions": [
            "Measured on the 298 reviewed UniProtKB entries of PF00668 (830 domains; searched 2026-11-20): 811 of the 812 "
            "domains that cover the aspartate's state carry it; a domain of the FR901469 synthetase (A0A0S6XHH0: Glu) reads "
            "degraded.",
            "On the histidine's state 769 of the 812 domains have His. The 43 others are recorded as substituted and do not "
            "change the label: the heterocyclization domains of the siderophore synthetases (PchE, PchF, MbtB, HMWP2), and "
            "domains of characterized fungal synthetases, 22 of them (Arg in EasA, LpsA1 and NitA, Leu in the beauvericin "
            "synthetase BEA1, Tyr in RoqA and OkaA).",
        ],
    },
    {
        "id": "adenylate_forming_a5_glutamate",
        # the reviewed UniProtKB entries with a domain of the model that lacks an essential residue (measured 2026-11-20; the exceptions below name them)
        "members_without": {"PF00501": ["I1SAJ7", "O53521", "Q12572", "Q14689", "Q3UH60", "Q52US9", "Q6NVJ5", "Q8BWT5", "Q9P265", "Q9W0S9", "Q9Y2E4"]},
        "family": "adenylate-forming enzyme (AMP-binding: acyl-CoA synthetase, adenylation domain, luciferase)",
        "kind": "metal_ligand",
        "rationale": "The glutamate of the YGxTE motif (core motif A5 of an adenylation domain), a ligand of the Mg(2+) of ATP. "
        "The threonine or serine of the phosphate-binding loop (core motif A3) is recorded, not decisive.",
        "models": {
            "PF00501": [
                ("glutamate", "glutamate of the YGxTE motif (core motif A5), a ligand of the Mg(2+) of ATP", True),
                ("threonine", "threonine or serine of the phosphate-binding loop (core motif A3)", False),
            ]
        },
        "extra_residues": {
            ("PF00501", "glutamate"): {
                "D": "the acetoacetyl-CoA synthetases (UniProtKB Q86V21 and eight more, EC 6.2.1.16), the malonamoyl-CoA synthetase VrtB of the viridicatumtoxin pathway (D7PHZ3) and FAT1 of Cochliobolus heterostrophus (O42633) have an aspartate there (measured on the reviewed UniProtKB entries of the model)",
            },
            ("PF00501", "threonine"): {
                "S": "4-coumarate-CoA ligase 2 of tobacco has a serine there (UniProtKB O24146 Ser189, binding site 'ATP', ECO:0000269 PubMed:26412334; PDB:5BSM)",
            },
        },
        "references": [
            {
                "uniprot": "Q5SKN9",
                "entry_version": 98,
                "model": "PF00501",
                "residues": {"glutamate": "E328", "threonine": "T184"},
                "sources": [
                    _mcsa(198, "Thr184 and Glu328: metal ligand (long-chain-fatty-acid-CoA ligase of Thermus thermophilus)", read=READ_T820),
                    _uniprot("Binding site", 328, "Mg(2+)", "ECO:0000269 PubMed:15145952; PDB:1V25", read=READ_T820),
                    _uniprot("Binding site", 184, "Mg(2+)", "ECO:0000269 PubMed:15145952; PDB:1V25", read=READ_T820),
                ],
            },
            {
                "uniprot": "P69451",
                "entry_version": 146,
                "model": "PF00501",
                "residues": {"glutamate": "E361", "threonine": "T214"},
                "sources": [
                    _uniprot("Mutagenesis", 361, "E->A: Loss of activity (long-chain-fatty-acid-CoA ligase FadD of Escherichia coli)", "ECO:0000269 PubMed:12034706", read=READ_T820),
                    _uniprot("Mutagenesis", 214, "T->A: 10% of wild-type activity", "ECO:0000269 PubMed:12034706", read=READ_T820),
                ],
            },
            {
                "uniprot": "A5JTM6",
                "entry_version": 50,
                "model": "PF00501",
                "residues": {"glutamate": "E306"},
                "sources": [
                    _uniprot("Mutagenesis", 306, "E->Q: Significantly inhibits the adenylation part of the reaction (4-chlorobenzoate-CoA ligase)", "ECO:0000269 PubMed:9398293", read=READ_T820),
                ],
            },
        ],
        "citations": [],
        "exceptions": [
            "Measured on the 1,191 reviewed UniProtKB entries of PF00501 (1,586 domains; searched 2026-11-20): of the 1,560 "
            "domains that cover the glutamate's state, 1,538 carry Glu and 11 Asp (allowed). The eleven others read degraded: the "
            "disco-interacting protein 2 homologues of animals (Q14689, Q3UH60, Q6NVJ5, Q8BWT5, Q9P265, Q9W0S9, Q9Y2E4: Val), a domain of the synthetases NRPS5 of "
            "Fusarium graminearum (I1SAJ7: Ala) and Fso1 of Omphalotus olearius (Q52US9: Gly), FadD15 of Mycobacterium "
            "tuberculosis (O53521: Gly) and Lys2 of Candida albicans (Q12572: Gln). A synthetase with several adenylation "
            "domains reads degraded when one of them lacks the glutamate.",
        ],
    },
    {
        "id": "gh18_catalytic_glutamate",
        # the reviewed UniProtKB entries with a domain of the model that lacks the essential residue (measured 2026-12-02; the exceptions below say what they are)
        "members_without": {"PF00704": ["A0A1S4F0I0", "A0A385MIS5", "A0JPQ9", "O35744", "P30922", "P36222", "P36718", "P49347", "P96156", "Q12889", "Q15782", "Q18143", "Q23997", "Q28042", "Q28542", "Q28990", "Q29411", "Q2PQM6", "Q2PQM7", "Q2PQN0", "Q2VST0", "Q4JK71", "Q53NL5", "Q54G42", "Q5EAB4", "Q5RBP6", "Q5RFF6", "Q60557", "Q61362", "Q62010", "Q66IL0", "Q68EX9", "Q6TMG6", "Q7GCM7", "Q7SYK0", "Q7YS85", "Q86R84", "Q8MLZ7", "Q8MM24", "Q8MX31", "Q8MX32", "Q8MX40", "Q8MX41", "Q8SPQ0", "Q8T0R7", "Q91Z98", "Q922Q9", "Q9BWS9", "Q9GV28", "Q9V3D4", "Q9W303", "Q9W5U2", "Q9WTV1"]},
        "family": "glycoside hydrolase family 18 (chitinases)",
        "kind": "catalytic",
        "rationale": "The glutamate of the DxxDxDxE motif, the catalytic acid (proton donor) of the retaining family 18 glycoside "
        "hydrolases (Synstad et al. 2004, cited): replacing it left no activity in the chitinases of Niallia circulans, "
        "Coccidioides posadasii, Aspergillus fumigatus and Arabidopsis thaliana. The family also holds proteins that lost it and "
        "work as lectins and growth factors (the chitinase-like proteins, listed as the model's members_without): a domain without "
        "the glutamate reads degraded, which says it is no active chitinase and nothing more.",
        "models": {"PF00704": [("proton_donor_glu", "catalytic glutamate of the DxxDxDxE motif of family 18 glycoside hydrolases (proton donor)", True)]},
        "references": [
            {
                "uniprot": "P20533",
                "entry_version": 146,
                "model": "PF00704",
                "residues": {"proton_donor_glu": "E204"},
                "sources": [
                    _mcsa(817, "Glu204: activator, increase nucleophilicity, promote heterolysis, proton acceptor, proton donor (chitinase A1 of Niallia circulans, family 18)", read=READ_2026_12),
                    _uniprot("Active site", 204, "Proton donor", "ECO:0000255", read=READ_2026_12),
                    _uniprot("Mutagenesis", 204, "Loss of activity.", "ECO:0000269 PubMed:8103047", read=READ_2026_12),
                ],
            },
            {
                "uniprot": "P07254",
                "entry_version": 160,
                "model": "PF00704",
                "residues": {"proton_donor_glu": "E315"},
                "sources": [
                    _mcsa(478, "Glu315: proton shuttle (general acid/base) (chitinase A of Serratia marcescens, family 18)", read=READ_2026_12),
                    _uniprot("Active site", 315, "Proton donor", "ECO:0000255", read=READ_2026_12),
                ],
            },
            {
                "uniprot": "Q873X9",
                "entry_version": 129,
                "model": "PF00704",
                "residues": {"proton_donor_glu": "E177"},
                "sources": [
                    _uniprot("Active site", 177, "Proton donor", "ECO:0000255", read=READ_2026_12),
                    _uniprot("Mutagenesis", 177, "Impairs catalytic activity and decreases argifin/argadin-binding but not substrate-binding.", "ECO:0000269 PubMed:15664516, 16183021", read=READ_2026_12),
                ],
            },
            {
                "uniprot": "P0CB51",
                "entry_version": 69,
                "model": "PF00704",
                "residues": {"proton_donor_glu": "E171"},
                "sources": [
                    _uniprot("Active site", 171, "Proton donor", "ECO:0000255", read=READ_2026_12),
                    _uniprot("Mutagenesis", 171, "Loss of function.", "ECO:0000269 PubMed:10752616", read=READ_2026_12),
                ],
            },
            {
                "uniprot": "O81862",
                "entry_version": 183,
                "model": "PF00704",
                "residues": {"proton_donor_glu": "E140"},
                "sources": [
                    _uniprot("Active site", 140, "Proton donor", "ECO:0000255, ECO:0000305 PubMed:21390509", read=READ_2026_12),
                    _uniprot("Mutagenesis", 140, "Loss of activity and increased association constant for (GlcNAc)5.", "ECO:0000269 PubMed:22936594", read=READ_2026_12),
                ],
            },
        ],
        "citations": [
            _paper(
                "14717693",
                "Family 18 chitinases are retaining glycoside hydrolases whose catalytic acid is a glutamate that is part of the conserved DXDXE sequence motif (abstract: "
                "'a catalytic acid (Glu) which is part of a conserved DXDXE sequence motif'; Glu144 of chitinase B of Serratia marcescens).",
                read=READ_2026_12,
            ),
        ],
        "exceptions": [
            "Measured on the 163 reviewed UniProtKB entries of PF00704 (169 domains; searched 2026-12-02): 115 domains carry the glutamate, 54 do not (53 entries, "
            "the model's members_without; two of them hold an intact domain beside the one without it). The glutamate is replaced by Gln in 19 domains, Leu in 16, Ser in 7, "
            "Asn in 5, Ile or Asp in 2 each and Thr, Lys or Arg in 1 each. They are the chitinase-like proteins that bind chitin and carbohydrates without hydrolysing "
            "them: the chitinase-3-like proteins (YKL-40 and its relatives, 12), the oviduct-specific glycoproteins (7), the imaginal disc growth factors of insects (14), the "
            "chitinase domain-containing proteins CHID1 (9), the xylanase inhibitors of rice (2), concanavalin B, the mite allergens Der f 18 and Der p 18, the "
            "chitinase-like effector of Moniliophthora perniciosa and others. Five carry an EC number in UniProtKB (O35744, P96156, Q18143, Q2VST0, Q9W5U2) and "
            "have no glutamate there.",
            "111 of the 163 entries carry an Active site feature 'Proton donor' on the match state of the glutamate (UniProtKB, ECO:0000255 or ECO:0000305).",
            "The endo-beta-N-acetylglucosaminidase F1 of Elizabethkingia meningoseptica (UniProtKB P36911, M-CSA M0926: Glu182, proton shuttle) is no reference: its glutamate "
            "lies on the same match state, but its alignment to PF00704 spans 48 % of the model's extent (measured), so a member that divergent reads truncated_model.",
        ],
    },
    {
        "id": "gh3_catalytic_nucleophile",
        "members_without": {"PF00933": []},
        "family": "glycoside hydrolase family 3 (beta-glucosidases, beta-N-acetylhexosaminidases, xylosidases)",
        "kind": "catalytic",
        "rationale": "The aspartate that is the catalytic nucleophile of the retaining family 3 glycoside hydrolases (it forms the glycosyl-enzyme "
        "intermediate): its replacement abolished the activity in the beta-N-acetylglucosaminidases NagZ of Salmonella typhimurium and Bacillus subtilis and in "
        "the xylosidase of Xylanibacter ruminicola. Every one of the reviewed members of the model carries an aspartate there.",
        "models": {"PF00933": [("nucleophile_asp", "catalytic nucleophile aspartate of family 3 glycoside hydrolases", True)]},
        "references": [
            {
                "uniprot": "Q8ZQ06",
                "entry_version": 133,
                "model": "PF00933",
                "residues": {"nucleophile_asp": "D248"},
                "sources": [
                    _uniprot("Active site", 248, "Nucleophile", "ECO:0000255, ECO:0000269 PubMed:23177201", read=READ_2026_12),
                    _uniprot("Mutagenesis", 248, "Abolishes enzyme activity.", "ECO:0000269 PubMed:23177201", read=READ_2026_12),
                ],
            },
            {
                "uniprot": "P40406",
                "entry_version": 157,
                "model": "PF00933",
                "residues": {"nucleophile_asp": "D318"},
                "sources": [
                    _uniprot("Active site", 318, "Nucleophile", "ECO:0000305 PubMed:20826810, 23177201", read=READ_2026_12),
                    _uniprot("Mutagenesis", 318, "Abolishes enzyme activity.", "ECO:0000269 PubMed:23177201", read=READ_2026_12),
                ],
            },
            {
                "uniprot": "D5EY15",
                "entry_version": 77,
                "model": "PF00933",
                "residues": {"nucleophile_asp": "D269"},
                "sources": [
                    _uniprot("Active site", 269, "Nucleophile", "ECO:0000250", read=READ_2026_12),
                    _uniprot("Mutagenesis", 269, "Abolishes xylosidase activity.", "ECO:0000269 PubMed:19304844", read=READ_2026_12),
                ],
            },
            {
                "uniprot": "Q5BCC6",
                "entry_version": 100,
                "model": "PF00933",
                "residues": {"nucleophile_asp": "D330"},
                "sources": [
                    _uniprot("Active site", 330, "(no description in the entry)", "ECO:0000250", read=READ_2026_12),
                ],
            },
        ],
        "citations": [],
        "exceptions": [
            "Measured on the 249 reviewed UniProtKB entries of PF00933 (249 domains; searched 2026-12-02): all 249 carry the aspartate (no member without it); 243 of them "
            "have an Active site feature on its match state (121 'Nucleophile'), the experimental support being the bacterial entries above. Q5BCC6, the beta-glucosidase C of "
            "Aspergillus nidulans, is a reference only by its Active site feature inferred by similarity (ECO:0000250); it is the characterized reference of fungal genes "
            "of the batches measured. Its alignment spans match states 1-314 of the 316, so a gene that lacks the stretch that holds the aspartate reads truncated_model or degraded, "
            "never competent.",
        ],
    },
    {
        "id": "zinc_alcohol_dehydrogenase_catalytic_zinc",
        "members_without": {"PF08240": ["A0A0U3S9Q3", "A0A0U4BHM2", "A0A1B1FHP3", "A0A5B8X8Z0", "A0A5B8XAH0", "D1YUK8"]},
        "family": "zinc-dependent medium-chain alcohol dehydrogenase",
        "kind": "metal_ligand",
        "rationale": "The cysteine and the histidine that hold the catalytic zinc of the zinc-dependent medium-chain alcohol dehydrogenases (horse liver "
        "alcohol dehydrogenase Cys47 and His68). The rule is written for the members of PF08240 that carry the three cysteines of the structural zinc "
        "(Cys98, Cys101 and Cys104 of the horse enzyme, marker sites): the model also holds zinc-free medium-chain reductases (the enoyl reductases of fungal "
        "clusters, the quinone oxidoreductases) that have neither zinc site, and a domain without the marker cysteines is outside the rule and reads "
        "not_assessed, never degraded.",
        "models": {
            "PF08240": [
                ("catalytic_zinc_cys", "cysteine ligand of the catalytic zinc", True),
                ("catalytic_zinc_his", "histidine ligand of the catalytic zinc", True),
                ("structural_zinc_cys_1", "first cysteine of the structural zinc (marker of the zinc-dependent members)", False),
                ("structural_zinc_cys_2", "second cysteine of the structural zinc (marker of the zinc-dependent members)", False),
                ("structural_zinc_cys_3", "third cysteine of the structural zinc (marker of the zinc-dependent members)", False),
            ]
        },
        "markers": {"PF08240": ["structural_zinc_cys_1", "structural_zinc_cys_2", "structural_zinc_cys_3"]},
        "references": [
            {
                "uniprot": "P00327",
                "entry_version": 184,
                "model": "PF08240",
                "residues": {"catalytic_zinc_cys": "C47", "catalytic_zinc_his": "H68", "structural_zinc_cys_1": "C98", "structural_zinc_cys_2": "C101", "structural_zinc_cys_3": "C104"},
                "sources": [
                    _mcsa(256, "Cys47 and His68: metal ligand (alcohol dehydrogenase class I of the horse)", read=READ_2026_12),
                    _uniprot("Binding site", 47, "Zn(2+) 1; catalytic", "ECO:0000269 PubMed:15299346, 178875", read=READ_2026_12),
                    _uniprot("Binding site", 68, "Zn(2+) 1; catalytic", "ECO:0000269 PubMed:15299346, 178875", read=READ_2026_12),
                    _uniprot("Binding site", 98, "Zn(2+) 2 (the structural zinc)", "ECO:0000269 PubMed:15299346, 178875", read=READ_2026_12),
                    _uniprot("Binding site", 101, "Zn(2+) 2 (the structural zinc)", "ECO:0000269 PubMed:15299346, 178875", read=READ_2026_12),
                    _uniprot("Binding site", 104, "Zn(2+) 2 (the structural zinc)", "ECO:0000269 PubMed:15299346, 178875", read=READ_2026_12),
                ],
            },
            {
                "uniprot": "P11766",
                "entry_version": 244,
                "model": "PF08240",
                "residues": {"catalytic_zinc_cys": "C45", "catalytic_zinc_his": "H67", "structural_zinc_cys_1": "C97", "structural_zinc_cys_2": "C100", "structural_zinc_cys_3": "C103"},
                "sources": [
                    _mcsa(464, "Cys45 and His67: metal ligand; Cys97, Cys100 and Cys103: metal ligand (alcohol dehydrogenase class III of human, S-(hydroxymethyl)glutathione dehydrogenase)", read=READ_2026_12),
                    _uniprot("Binding site", 45, "Zn(2+) 1; catalytic", "ECO:0000269 PubMed:3365377", read=READ_2026_12),
                    _uniprot("Binding site", 67, "Zn(2+) 1; catalytic", "ECO:0000269 PubMed:3365377", read=READ_2026_12),
                    _uniprot("Binding site", 97, "Zn(2+) 2 (the structural zinc)", "ECO:0000269 PubMed:3365377", read=READ_2026_12),
                    _uniprot("Binding site", 100, "Zn(2+) 2 (the structural zinc)", "ECO:0000269 PubMed:3365377", read=READ_2026_12),
                    _uniprot("Binding site", 103, "Zn(2+) 2 (the structural zinc)", "ECO:0000269 PubMed:3365377", read=READ_2026_12),
                ],
            },
            {
                "uniprot": "P32771",
                "entry_version": 202,
                "model": "PF08240",
                "residues": {"catalytic_zinc_cys": "C49", "catalytic_zinc_his": "H71", "structural_zinc_cys_1": "C101", "structural_zinc_cys_2": "C104", "structural_zinc_cys_3": "C107"},
                "sources": [
                    _uniprot("Binding site", 49, "Zn(2+) 1; catalytic (inferred by similarity: the S-(hydroxymethyl)glutathione dehydrogenase of Saccharomyces cerevisiae)", "ECO:0000250", read=READ_2026_12),
                    _uniprot("Binding site", 71, "Zn(2+) 1; catalytic", "ECO:0000250", read=READ_2026_12),
                    _uniprot("Binding site", 101, "Zn(2+) 2 (the structural zinc)", "ECO:0000250", read=READ_2026_12),
                    _uniprot("Binding site", 104, "Zn(2+) 2 (the structural zinc)", "ECO:0000250", read=READ_2026_12),
                    _uniprot("Binding site", 107, "Zn(2+) 2 (the structural zinc)", "ECO:0000250", read=READ_2026_12),
                ],
            },
        ],
        "citations": [],
        "exceptions": [
            "Measured on the 891 reviewed UniProtKB entries of PF08240 (892 domains; searched 2026-12-02): 512 domains hold the three structural cysteines, and 505 of them "
            "carry the catalytic cysteine and histidine (competent). Six read degraded (the model's members_without): the dihydroprecondylocarpine acetate synthases of "
            "Tabernaemontana iboga and Catharanthus roseus (A0A5B8XAH0, A0A5B8X8Z0, A0A1B1FHP3: Leu or Met for the histidine) and the dihydrovomilenine reductases of Rauvolfia "
            "(A0A0U4BHM2, A0A0U3S9Q3: Phe) are plant reductases derived from zinc alcohol dehydrogenases that lost the catalytic zinc, and the glucose "
            "dehydrogenase of Methanocella paludicola (D1YUK8: Asp for the cysteine); one more has the marker and does not reach the catalytic states. "
            "The other 380 domains are outside the rule and read not_assessed: 330 hold neither the marker nor the catalytic residues (the zinc-free medium-chain reductases, among "
            "them mokE of Monascus pilosus Q3S2U1 and milB of Cordyceps militaris G3JUI7, whose domains hold Asn and Leu or Thr where the zinc ligands lie) and 50 hold the "
            "catalytic cysteine and histidine without the three structural cysteines: zinc-dependent members this rule does not check.",
            "The third catalytic ligand of the horse enzyme, Cys174 (M-CSA M0256), lies between PF08240 and PF00107 on no match state of either model: it is not checked. "
            "The glutamate next to the histidine (state 39) is a Glu in 716 and an Asp in 167 of the 892 domains and is not a site of the rule.",
        ],
    },
    {
        "id": "protein_kinase_catalytic_triad",
        "members_without": {"PF00069": ["A0A0H3MBJ2", "A0A509AH51", "A0A509AIU5", "A2ASS6", "A2YMV6", "A6QLH6", "A8DYP0", "A8WWX1", "A8XQC7", "B1Q257", "C0LGR9", "C0LGS3", "C0LGU0", "C7P6C9", "D3ZMK9", "F4I313", "F4IVI0", "G5ECN5", "G5EED4", "G9LZD7", "M9PGC5", "O01761", "O14002", "O14936", "O22808", "O43187", "O43683", "O64798", "O70589", "O74539", "O80795", "O82318", "O86560", "P06243", "P0CD65", "P0DPS7", "P15442", "P33800", "P36005", "P39962", "P41676", "P53009", "P54936", "P73515", "P83098", "P83741", "P87050", "Q01577", "Q07250", "Q09503", "Q0D541", "Q0D598", "Q0D847", "Q0P5I2", "Q0VCE3", "Q0WR59", "Q0WSK8", "Q10447", "Q11090", "Q17QV9", "Q24210", "Q28283", "Q28FH2", "Q2QXC6", "Q2QYL8", "Q2RA93", "Q2RBE3", "Q2V338", "Q32PI1", "Q32PP3", "Q38HL5", "Q3UH66", "Q3UHL1", "Q3UUJ4", "Q3V129", "Q4QQS0", "Q4R6X5", "Q4R793", "Q54C77", "Q54Q69", "Q54US6", "Q54V35", "Q54V83", "Q554L2", "Q555U5", "Q558U1", "Q55BM1", "Q55BQ3", "Q55CW1", "Q55G97", "Q55GS2", "Q561M0", "Q571I4", "Q5AHA0", "Q5E9J9", "Q5F361", "Q5GLH2", "Q5M9F8", "Q5R4M2", "Q5R667", "Q5R669", "Q5R810", "Q5RA67", "Q5RBJ6", "Q5ZK47", "Q62915", "Q63092", "Q65X23", "Q69Z38", "Q6CBZ0", "Q6EU49", "Q6GLS4", "Q6ICW6", "Q6P3W7", "Q6R2K1", "Q6R2V0", "Q6UDG0", "Q7KRY6", "Q7RTN6", "Q7SY49", "Q7T0B0", "Q7T0B1", "Q7TNL3", "Q7TNL4", "Q7TNZ6", "Q7TPK6", "Q7ZUS1", "Q80UE6", "Q80X41", "Q80XP9", "Q80YS9", "Q822R1", "Q84JQ4", "Q84MA9", "Q84V18", "Q86A12", "Q86ME2", "Q86Y07", "Q8BLK9", "Q8BM85", "Q8BN21", "Q8BX57", "Q8CFA1", "Q8CFE4", "Q8GY82", "Q8I4N4", "Q8IV63", "Q8K3G5", "Q8K4K2", "Q8K4K3", "Q8K4K4", "Q8K4T3", "Q8LFN2", "Q8LGB6", "Q8LST2", "Q8N2I9", "Q8NCB2", "Q8NE28", "Q8R2S1", "Q8RWZ1", "Q8RXE5", "Q8S8Y8", "Q8S8Y9", "Q8S9D1", "Q8T126", "Q8TEA7", "Q8WZ42", "Q91V36", "Q92519", "Q93Y06", "Q944Q0", "Q94C77", "Q96C45", "Q96J92", "Q96KG9", "Q96QS6", "Q96RU7", "Q96RU8", "Q96S38", "Q99986", "Q99J45", "Q99MW1", "Q9BXU1", "Q9BYP7", "Q9C0K7", "Q9C9H8", "Q9CAV6", "Q9EQC5", "Q9FY48", "Q9H4A3", "Q9H792", "Q9HGN1", "Q9J523", "Q9JIH7", "Q9LFL6", "Q9LHI7", "Q9LRT1", "Q9LS26", "Q9LV04", "Q9LVL5", "Q9LYU7", "Q9NLA1", "Q9NSY0", "Q9P7X5", "Q9PKP3", "Q9SCU5", "Q9SF12", "Q9SH71", "Q9SL76", "Q9SND6", "Q9STK6", "Q9SVY6", "Q9SZ67", "Q9UQY9", "Q9USS2", "Q9UST1", "Q9V3Z1", "Q9WTQ6", "Q9Y3S1", "Q9Y616", "Q9Y6S9", "Q9YGM4", "Q9ZU46", "X5M5N0"], "PF07714": ["A0A078BQP2", "A0A0U1RPR8", "A0A509AIU5", "A8WPG9", "B3MH43", "B3NS99", "B4GBH0", "B4HNW4", "B4KPU0", "B4MR28", "B4P5Q9", "B4QC63", "B9FDE0", "C0LGE4", "C0LGH8", "C0LGI5", "C0LGJ9", "C0LGK4", "C0LGP9", "C0LGQ4", "C0LGQ9", "C0LGS2", "C0LGU7", "C0LGV1", "E7EAU8", "F1M5M3", "F1MJR8", "F4HU55", "F4I3M3", "F4I7Y4", "F4IS56", "F4J3H7", "G5EBL2", "G5ED65", "G5EDA5", "G5EEE9", "G5EFQ0", "H2L002", "N1NVB7", "O02740", "O04567", "O08644", "O13733", "O15197", "O16262", "O16544", "O16715", "O19179", "O22938", "O42565", "O48788", "O55222", "O57259", "O62026", "O62179", "O64825", "O70146", "P0C0K6", "P0C0K7", "P11528", "P16065", "P16066", "P16067", "P18293", "P18910", "P20594", "P21098", "P21860", "P23897", "P24362", "P25092", "P33543", "P46197", "P51839", "P51840", "P51841", "P51842", "P52785", "P55202", "P55203", "P55204", "P55205", "P57044", "P70106", "P83097", "P91550", "P93756", "Q02846", "Q06BH3", "Q07553", "Q09435", "Q0DR28", "Q0GXS4", "Q10028", "Q13308", "Q13418", "Q15569", "Q18163", "Q18331", "Q19187", "Q19768", "Q23310", "Q23681", "Q23682", "Q290N5", "Q297L2", "Q2YDN8", "Q32L23", "Q336V9", "Q3E8J4", "Q3E991", "Q3SWY2", "Q3TUA9", "Q3UVC0", "Q3UWA6", "Q40902", "Q4R8X0", "Q4V8A9", "Q54G28", "Q54TC3", "Q54VU5", "Q54XI9", "Q54XS3", "Q54XY6", "Q55DV2", "Q5F349", "Q5HZP7", "Q5JZY3", "Q5R5V4", "Q5RB22", "Q5RBH9", "Q5SDA5", "Q5U3W1", "Q61097", "Q61G93", "Q63572", "Q6AWJ9", "Q6J9G0", "Q6J9G1", "Q6R2J8", "Q6R2K2", "Q6R2K3", "Q6TL19", "Q6VAB6", "Q6VVW5", "Q6XHA6", "Q7JQ32", "Q7M6U3", "Q7XJT7", "Q86GV3", "Q8BKG3", "Q8BYG9", "Q8I7I5", "Q8IIT5", "Q8IVT5", "Q8IWB6", "Q8IZE3", "Q8K4B2", "Q8L617", "Q8MVR1", "Q8NB16", "Q8RWX4", "Q8S8N4", "Q8W4L3", "Q91048", "Q944A7", "Q94A51", "Q95JJ0", "Q99J82", "Q9ASS4", "Q9C823", "Q9C8M9", "Q9C9N5", "Q9C9Y8", "Q9D2Y4", "Q9DF58", "Q9FG24", "Q9FGD7", "Q9FHD7", "Q9FIL1", "Q9FK10", "Q9FK63", "Q9FL51", "Q9FL63", "Q9FMD7", "Q9GYQ4", "Q9H5K3", "Q9LFL7", "Q9LJM4", "Q9LJY0", "Q9LP77", "Q9LPT1", "Q9LSI9", "Q9LUL4", "Q9LVI6", "Q9LVM0", "Q9LVN2", "Q9LY03", "Q9LYN6", "Q9LZV7", "Q9M1L7", "Q9M324", "Q9M8T0", "Q9M9S4", "Q9SCT4", "Q9SGI7", "Q9SIZ4", "Q9SJQ1", "Q9SUQ3", "Q9SVZ0", "Q9TZC4", "Q9UHY1", "Q9XTY1", "Q9XU42", "Q9Y0Y6", "Q9ZW09", "Q9ZW11", "X5M8U1"]},
        "family": "eukaryotic protein kinase",
        "kind": "catalytic",
        # a kinase with two kinase domains (the JAK family, one active and one pseudokinase domain) works with one intact domain: the gene reads its best copy
        "copies": cr.BEST_COPY,
        "rationale": "The lysine of subdomain II (VAIK, binds the alpha and beta phosphates of ATP), the aspartate of the catalytic loop (HRD, the catalytic base) "
        "and the aspartate of the DFG motif (binds the magnesium) of the eukaryotic protein kinases. A domain without them is a pseudokinase or a kinase that "
        "does without one (degraded, which is no call that the protein is inactive: the WNK kinases carry their lysine elsewhere, Xu et al. 2000, cited). A kinase with "
        "two kinase domains works with one intact domain (the JAK kinases carry a pseudokinase domain beside the active one), so the gene reads its best copy. In "
        "PF07714 the catalytic-loop aspartate is recorded and does not decide (an asparagine stands there in 95 of the 1,187 reviewed domains).",
        "models": {
            "PF00069": [
                ("catalytic_lys", "catalytic lysine of subdomain II (VAIK motif)", True),
                ("hrd_asp", "catalytic aspartate of the HRD motif (catalytic loop)", True),
                ("dfg_asp", "aspartate of the DFG motif (magnesium ligand)", True),
            ],
            "PF07714": [
                ("catalytic_lys", "catalytic lysine of subdomain II (VAIK motif)", True),
                ("hrd_asp", "aspartate of the HRD motif (catalytic loop; recorded, not decisive in this model)", False),
                ("dfg_asp", "aspartate of the DFG motif (magnesium ligand)", True),
            ],
        },
        "references": [
            {
                "uniprot": "P00517",
                "entry_version": 231,
                "model": "PF00069",
                "residues": {"catalytic_lys": "K73", "hrd_asp": "D167", "dfg_asp": "D185"},
                "sources": [
                    _mcsa(757, "Asp167: activator, proton acceptor, proton donor; Asp185: metal ligand (cAMP-dependent protein kinase, catalytic subunit alpha of cattle)", read=READ_2026_12),
                    _uniprot("Active site", 167, "Proton acceptor", "ECO:0000255, ECO:0000269 PubMed:6286662", read=READ_2026_12),
                    _uniprot("Binding site", 73, "ATP", "none given in the entry", read=READ_2026_12),
                ],
            },
            {
                "uniprot": "P32485",
                "entry_version": 235,
                "model": "PF00069",
                "residues": {"catalytic_lys": "K52", "hrd_asp": "D144", "dfg_asp": "D162"},
                "sources": [
                    _uniprot("Mutagenesis", 52, "Impairs catalytic activity, nuclear translocation, expression of CTT1 and increases sensitivity to osmotic shock.", "ECO:0000269 PubMed:16896207, 17363249, 38270553, 7523111, 8943326", read=READ_2026_12),
                    _uniprot("Mutagenesis", 144, "Impairs catalytic activity and nuclear translocation.", "ECO:0000269 PubMed:16896207, 38270553", read=READ_2026_12),
                    _uniprot("Active site", 144, "Proton acceptor", "ECO:0000255", read=READ_2026_12),
                ],
            },
            {
                "uniprot": "P06782",
                "entry_version": 249,
                "model": "PF00069",
                "residues": {"catalytic_lys": "K84", "hrd_asp": "D177", "dfg_asp": "D195"},
                "sources": [
                    _uniprot("Mutagenesis", 84, "Inactivates the kinase activity without affecting protein levels.", "ECO:0000269 PubMed:11486005, 2557546", read=READ_2026_12),
                    _uniprot("Active site", 177, "Proton acceptor", "ECO:0000255", read=READ_2026_12),
                ],
            },
            {
                "uniprot": "P06213",
                "entry_version": 297,
                "model": "PF07714",
                "residues": {"catalytic_lys": "K1057", "hrd_asp": "D1159", "dfg_asp": "D1177"},
                "sources": [
                    _mcsa(246, "Asp1159: increase nucleophilicity, proton acceptor, proton donor, steric role; Asp1177: metal ligand (receptor protein-tyrosine kinase, insulin receptor)", read=READ_2026_12),
                    _uniprot("Mutagenesis", 1057, "Abolishes the kinase activity.", "ECO:0000269 PubMed:10803466, 3101064, 7537849", read=READ_2026_12),
                    _uniprot("Active site", 1159, "Proton donor/acceptor", "ECO:0000269 PubMed:9312016", read=READ_2026_12),
                    _uniprot("Mutagenesis", 1159, "Loss of kinase activity.", "ECO:0000269 PubMed:11598120", read=READ_2026_12),
                    _uniprot("Binding site", 1177, "ATP", "ECO:0000255, ECO:0000269 PubMed:18278056", read=READ_2026_12),
                ],
            },
            {
                "uniprot": "P00533",
                "entry_version": 302,
                "model": "PF07714",
                "residues": {"catalytic_lys": "K745", "hrd_asp": "D837", "dfg_asp": "D855"},
                "sources": [
                    _uniprot("Mutagenesis", 745, "Abolishes kinase activity.", "ECO:0000269 PubMed:19560417", read=READ_2026_12),
                    _uniprot("Active site", 837, "Proton acceptor", "ECO:0000255", read=READ_2026_12),
                    _uniprot("Binding site", 855, "ATP", "ECO:0000269 PubMed:17349580, 19563760", read=READ_2026_12),
                ],
            },
            {
                "uniprot": "P12931",
                "entry_version": 279,
                "model": "PF07714",
                "residues": {"catalytic_lys": "K298", "hrd_asp": "D389", "dfg_asp": "D407"},
                "sources": [
                    _uniprot("Mutagenesis", 298, "Kinase inactive. Abolishes ubiquitination promoted by CBLC.", "ECO:0000269 PubMed:14661060", read=READ_2026_12),
                    _uniprot("Active site", 389, "Proton acceptor", "ECO:0000255", read=READ_2026_12),
                ],
            },
        ],
        "citations": [
            _paper(
                "10828064",
                "The WNK kinases carry no lysine in subdomain II (their ATP-binding lysine is in subdomain I) and are active serine/threonine kinases: 'WNK1, and its homologs in other "
                "organisms lack the invariant catalytic lysine in subdomain II' (abstract). The reason the model's members_without list them.",
                read=READ_2026_12,
            ),
            _paper(
                "22820988",
                "JAK2 carries a pseudokinase domain (JH2) beside its tyrosine kinase domain (JH1): 'JAK2 possesses a pseudokinase domain (JH2) and a tyrosine kinase domain "
                "(JH1)' (abstract). The reason the rule reads a protein's best copy.",
                read=READ_2026_12,
            ),
            _paper(
                "12471243",
                "The protein kinase complement of the human genome (title): the pseudokinases among the human kinases (not quoted from it).",
                read=READ_2026_12,
            ),
        ],
        "exceptions": [
            "Measured on the 3,191 reviewed UniProtKB entries of PF00069 (3,246 domains; searched 2026-12-02): 2,923 domains carry the lysine and both aspartates, 231 read "
            "degraded and 92 do not reach one of the three match states (truncated_model); 224 entries have no intact domain (the model's members_without: the 34 WNK kinases lack the lysine; "
            "the pseudokinases STRAD alpha (Q7RTN6 and its 10 orthologues), the 13 tribbles proteins, the 7 serine/threonine-protein kinases 40 and the 4 CASK, and kinases of "
            "other kinds with a non-canonical motif). The lysine is replaced in 89 domains, the catalytic-loop aspartate in 79 (Asn in 63) and the DFG aspartate in 67 (Gly in 32).",
            "Measured on the 1,168 reviewed UniProtKB entries of PF07714 (1,193 domains; searched 2026-12-02): 947 domains carry the lysine and the DFG aspartate, 238 read "
            "degraded and 8 are truncated; 218 entries have no intact domain (the model's members_without: the 13 PTK7 proteins and the 6 Eph receptors that lost a residue, the 8 ILK proteins, the 55 "
            "receptor guanylate cyclases whose kinase homology domain is a pseudokinase and the 51 plant receptor-like kinases the entries name inactive). The catalytic-loop aspartate "
            "is an Asp in 1,005 of 1,187 domains (84.7 %) and an Asn in 95: it is not nearly universal there, so the site is recorded and does not decide. HER3 (ERBB3, "
            "P21860) reads competent through this model although it is a pseudokinase: it has the lysine and the DFG aspartate and an Asn in the catalytic loop.",
        ],
    },
]

#: T822 item 1 (the user's "follow all recommendations" of 2026-11-20): for each model of a rule written before T820, the reviewed UniProtKB
#: entries with a domain (hmmsearch of the model at its gathering cutoff) that covers every essential state and lacks an allowed residue at one,
#: measured on 2026-11-20 with the rules' own allowed residues. For a rule that reads its best copy (abc_nbd_atpase) only the entries none of whose
#: domains holds every residue. The build writes each list as the model's ``members_without`` and a sentence of the counts into the rule's exceptions.
MEASURED_T822: dict[str, dict[str, Any]] = {
    'PF00005': {"entries": 4108, "domains": 4959, "covered": 4872, "members": ["A0A3G9H9H1", "A0R271", "I1S2J9", "O07550", "O31707", "O88039", "P0A4W5", "P0CE68", "P21958", "P36370", "P45289", "P47260", "P54718", "P57551", "P58428", "P75095", "P77265", "P9WER4", "P9WQJ0", "P9WQJ1", "Q03518", "Q28433", "Q44538", "Q56927", "Q89A97", "Q89TQ9", "Q8J2Q1", "Q8K985", "Q99P81", "Q9DBM0", "Q9H221"], "best_copy": True, "with_a_degenerate_domain": 514},
    'PF00067': {"entries": 1918, "domains": 1958, "covered": 1877, "members": []},
    'PF00082': {"entries": 399, "domains": 400, "covered": 364, "members": []},
    'PF00106': {"entries": 766, "domains": 785, "covered": 664, "members": ["A0A084R1I4", "A0A097ZPD4", "A0A0U1LQE2", "A0A1J0HSP5", "A0A1U8QP15", "A0A2G0QDN4", "A0A4P8DJY5", "A5PJF6", "A5WWC6", "O61510", "P54398", "Q03085", "Q3SXM5", "Q4V8B7", "Q54GP3", "Q5R7K0", "Q8BTX9", "Q9L9F7"]},
    'PF00135': {"entries": 165, "domains": 168, "covered": 145, "members": ["A0A1L9X9H4", "A0A443HK52", "A4KX74", "B0F2B4", "F1RRV3", "O08710", "P01266", "P01267", "P06882", "P33438", "Q05487", "Q0E588", "Q20826", "Q62765", "Q62888", "Q62889", "Q69ZK9", "Q8BYM5", "Q8N0W4", "Q8N2Q7", "Q8NFZ3", "Q8NFZ4", "Q99K10", "Q9NZ94", "Q9XTG1", "W7MSI0"]},
    'PF00144': {"entries": 106, "domains": 109, "covered": 103, "members": ["A0A345BJP5", "A0A3G1DJI3", "P86789"]},
    'PF00155': {"entries": 1332, "domains": 1333, "covered": 1328, "members": ["A0A1U9YHZ6", "D4A2H2", "O15269", "O35704", "O54695", "O59682", "P25045", "P55648", "P91079", "Q10P01", "Q3MHG1", "Q55FL5", "Q5R9T5", "Q60HD1", "Q6K8E7", "Q7G4P2", "Q8W519", "Q94IB8", "Q9LTB2", "Q9MBC2", "Q9SWR3"]},
    'PF00172': {"entries": 456, "domains": 456, "covered": 452, "members": []},
    'PF00202': {"entries": 1091, "domains": 1097, "covered": 1090, "members": []},
    'PF00266': {"entries": 831, "domains": 845, "covered": 831, "members": ["O29689", "O30052", "P0C9C9", "P0C9D0", "P0C9D1", "P57795", "P9WQ66", "P9WQ67", "Q65192", "Q65236"]},
    'PF00282': {"entries": 180, "domains": 181, "covered": 170, "members": []},
    'PF00291': {"entries": 919, "domains": 922, "covered": 916, "members": ["G5EFH8", "Q9N4K2"]},
    'PF00326': {"entries": 184, "domains": 184, "covered": 167, "members": ["E8RUP5", "P42658", "P42659", "P46101", "Q5IS50", "Q6NXK7", "Q6Q629", "Q8N608", "Q9Z218"]},
    'PF00450': {"entries": 221, "domains": 224, "covered": 216, "members": []},
    'PF00561': {"entries": 802, "domains": 802, "covered": 630, "members": ["A4VQH7", "A6T799", "A6TAC7", "A7MFY0", "A7ZKB4", "A7ZYW4", "A9W3H8", "B0SW62", "B1IV88", "B1LIZ6", "B1M5I5", "B1X9D0", "B1ZB18", "B5XXN3", "B5YU51", "B6I985", "B7KWT4", "B7LFB9", "B7M8Z4", "B7UNZ2", "C4ZQD7", "C5B0U6", "C5CN82", "C6EHJ8", "C6UFC0", "C6UPN1", "C7CM33", "C8TNB9", "C8U5H1", "C8UMM5", "C9QZ67", "C9Y0S4", "D2AC40", "D2NGI6", "D3H122", "D3QPK2", "D3RKL3", "P07099", "P08658", "P15493", "P26876", "P26877", "P75895", "Q0T625", "Q0TJ58", "Q3Z3A4", "Q5EE05", "Q5RBI4", "Q6FFZ9", "Q6QA69", "Q83LK8", "Q8FJ43", "Q8WTS1", "Q8XAU7", "Q9DBL9"]},
    'PF00743': {"entries": 127, "domains": 158, "covered": 126, "members": ["Q4WAZ0"]},
    'PF00891': {"entries": 269, "domains": 269, "covered": 267, "members": ["A0A0E3VJW8", "A0A142C7A1", "A0A179H2P2", "A0A1U8QH20", "A0A2Z5XAK6", "A0A3Q9U4A9", "A0A6G9KJC3", "A0AA51VIL5", "A0AA51VIL7", "A5ABG3", "B0CN31", "B8NJH3", "D5AP78", "D7PI17", "I1M2U5", "K4RFM2", "P0DYB5", "P54906", "Q06528", "Q3S8P6", "Q54527", "Q54B60", "Q55216", "Q57551", "Q6K9X3", "Q7XXD4", "Q8KGE0", "Q96565", "Q9HWH2", "Q9SCP7", "S4W780"]},
    'PF01041': {"entries": 124, "domains": 124, "covered": 120, "members": ["D3QY10", "G4WJD4", "P26398", "Q9ALN8"]},
    'PF01212': {"entries": 90, "domains": 90, "covered": 87, "members": []},
    'PF01494': {"entries": 416, "domains": 468, "covered": 266, "members": ["A0A097ZPF7", "A0A098DME4", "A0A0E3D8L5", "A0A0E3D8L6", "A0A0H4TXY1", "A0A0M3STX4", "A0A0N0RTK4", "A0A0U3C228", "A0A0U5CJU6", "A0A1B4XBH7", "A0A1L9WLG2", "A0A1R3RGJ2", "A0A1U8QHS4", "A0A1V6YVX2", "A0A2T4A5D4", "A0A2U8U2L4", "A0A2Z6E8J6", "A0A3G9GX61", "A0A455LLW7", "A0A455M7R7", "A0A455R7M0", "A0A8D5M3V0", "A0AAN4T7P3", "A1KVW0", "A2QGH7", "A4DA41", "B5M9L6", "C8VB32", "C8VBV0", "D4GSC3", "D7P5V0", "D7PI14", "E9F5F0", "F2JXJ2", "G0RVB5", "H1VM35", "J7FK10", "K2QVI4", "M1VE36", "M1W850", "P25534", "P42534", "P9WED0", "P9WEQ4", "P9WEX4", "P9WEY1", "P9WM50", "P9WM51", "Q01911", "Q05355", "Q06DK7", "Q0C9L4", "Q2PWU9", "Q2UPC7", "Q4KCZ0", "Q4WLD1", "Q56RZ2", "Q56RZ6", "Q5AR50", "Q672V4", "Q93L51", "Q9C447", "V4HJ70"]},
    'PF06330': {"entries": 28, "domains": 28, "covered": 28, "members": ["A0A0B4G504"]},
    'PF07859': {"entries": 153, "domains": 175, "covered": 109, "members": ["P18773", "Q5NUF3", "Q5NUF4", "Q6L545", "Q940G6", "Q9LYC1", "Q9MAA7"]},
    'PF07993': {"entries": 179, "domains": 181, "covered": 179, "members": ["A0A0G0AID6", "A0A2V5GX43", "A0A481WNP4", "A0A7T8F1L4", "A0JJU1", "A5ABG0", "B6F209", "B8NJG3", "B8NTZ9", "B8NWW5", "G0REX6", "J4KMC1", "P0DUL8", "P9WEZ4", "Q5ATG8"]},
    'PF09445': {"entries": 6, "domains": 6, "covered": 6, "members": ["Q5UQR2"]},
    'PF11807': {"entries": 18, "domains": 18, "covered": 17, "members": ["A0A0U1LQF6"]},
    'PF12697': {"entries": 174, "domains": 174, "covered": 150, "members": ["A0A0H2ZD27", "F4I0K9", "F4IE65", "Q3V1F8", "Q48MQ7", "Q4ZXS0"]},
    'PF13561': {"entries": 465, "domains": 479, "covered": 465, "members": ["O07400", "O24990", "O34308", "O34717", "O67505", "P0A5Y7", "P0AEK4", "P0AEK5", "P0AEK6", "P16543", "P16657", "P32573", "P39644", "P42829", "P44432", "P54616", "P57353", "P58380", "P58381", "P71079", "P73016", "P80030", "P95727", "P9WEW9", "P9WGQ0", "P9WGQ1", "P9WGR0", "P9WGR1", "Q05069", "Q16698", "Q1RH28", "Q22230", "Q23116", "Q2FZQ3", "Q4ULZ7", "Q4WB99", "Q53217", "Q5RBV3", "Q5RCH8", "Q64591", "Q68X10", "Q6GI75", "Q6H5J0", "Q6NV34", "Q6Z0I4", "Q81GI3", "Q820V5", "Q89AM1", "Q8K9Q6", "Q92IC6", "Q93761", "Q99MZ7", "Q9BY49", "Q9CQ62", "Q9JIF5", "Q9K151", "Q9KJF2", "Q9LTV6", "Q9NUI1", "Q9SLA8", "Q9WV68", "Q9WVK3", "Q9Z2M4", "Q9ZDG4", "Q9ZFE4", "Q9ZMN7", "Q9ZW12"]},
    'PF19086': {"entries": 189, "domains": 190, "covered": 172, "members": ["A0A0A2JP58", "A0A0P0ZEM1", "A0A1B4XBG5", "A0A1L7U8F2", "A0A1L7VZE7", "A0A5Q0QRK8", "D5SL78", "D9XDR8", "I2N045", "P9WEV7", "P9WEY5", "Q6WP50", "S0DX56", "S0ECT9", "S0ENM8"]},
}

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

#: What the cards (T277, T334, T365, T820) asked for and the build did not write as a rule, and why (the YAML's ``left_out``).
#: T334 resolved two of T277's five (proteinase K is a reference of subtilase_triad; the GD motif is checked by
#: fad_class_a_monooxygenase) and half of a third (a cysteine nucleophile is allowed on PF00561); T365 resolved the Walker B
#: aspartate (abc_nbd_atpase), Tgs1 (tgs1_cap_methyltransferase) and, by the user's decision 43, the thioester reductase
#: domain (thioester_reductase_tyr_lys).
LEFT_OUT: list[dict[str, str]] = [
    {
        "what": "a cysteine nucleophile in PF07859 and PF12697 (alpha/beta-hydrolase models)",
        "why": "no reference of the two models has one: of the reviewed UniProtKB entries of PF07859 (141) and PF12697 (101), "
        "none has a cysteine active site with experimental evidence (the ten of PF07859 are ketosynthase cysteines of "
        "polyketide synthases, rule-based; searched 2026-10-21). PF00561 allows one (PhaC Cys149)",
    },
    {
        "what": "the catalytic arginine of Baeyer-Villiger monooxygenases (PAMO Arg337)",
        "why": "sourced (UniProtKB Q47PU3, site 337 'Transition state stabilizer', ECO:0000269 PubMed:15328411, 21697090), but "
        "it lies on no match state of PF00743: PAMO aligns to match states 4-216 of the 532 and Arg337 comes after them "
        "(measured); and it is BVMO-specific, while PF00743 also models the FMOs. The shared FxGxxxH histidine is checked",
    },
    {
        "what": "PF01565 FAD_binding_4 (vanillyl-alcohol oxidase family)",
        "why": "no residue of the model is shared by the family's M-CSA entries (measured on the model): vanillyl-alcohol "
        "oxidase's Asp170 (M-CSA M0103) and cytokinin dehydrogenase's Asp169 (M0115) lie on match state 94, where MurB "
        "(P08373, M0353) and cholesterol oxidase (Q7SID9, M0822) have an alanine, berberine bridge enzyme (P30986) a "
        "tryptophan and both Af293 proteins of the model (AFUA_6G12070, AFUA_6G14050) an arginine; the covalent FAD "
        "histidine of cytokinin dehydrogenase and cholesterol oxidase (state 34) is not vanillyl-alcohol oxidase's, whose "
        "own His422 lies outside the model. One model takes one rule, so a subfamily residue cannot be checked on it",
    },
    {
        "what": "PF01593 Amino_oxidase (flavin amine oxidase family)",
        "why": "the lysine of match state 286 is sourced (L-amino-acid oxidase Lys344, M-CSA M0555; maize polyamine oxidase "
        "Lys328, K->M 'Abolishes enzymatic activity', UniProtKB O64411, ECO:0000269 PubMed:16331971), but phytoene "
        "desaturase CrtI (P21685, M-CSA M0969), an active enzyme of the same model, has a valine there, as AFUA_6G08440 "
        "has (measured): not a residue of the whole model",
    },
    {
        "what": "PF08240 ADH_N (medium-chain dehydrogenase/reductase): the members that are not zinc alcohol dehydrogenases, and the third ligand of the catalytic zinc",
        "why": "the rule zinc_alcohol_dehydrogenase_catalytic_zinc reads the 512 of the 892 domains of the reviewed UniProtKB entries of PF08240 that hold the three "
        "cysteines of the structural zinc (its marker); the other 380 read not_assessed (measured, searched 2026-12-02): 330 hold neither the marker nor the catalytic "
        "residues (the zinc-free members: the quinone oxidoreductases, the mitochondrial trans-2-enoyl-CoA reductases and the enoyl reductases of fungal clusters; M-CSA "
        "M0620, the enoyl-[acyl-carrier-protein] reductase Etr1 of Candida tropicalis, cites no metal ligand) and 50 hold the catalytic cysteine and histidine without the "
        "marker. One model takes one rule, so no residue of the zinc-free members can be checked on it. The third ligand of the catalytic zinc, Cys174 of the horse "
        "enzyme (M-CSA M0256), lies on no match state of PF08240 or of PF00107 (ADH_zinc_N, the coenzyme-binding half)",
    },
    {
        "what": "PF08241 Methyltransf_11, PF08242 Methyltransf_12 and PF13489 Methyltransf_23",
        "why": "no M-CSA entry is modelled by any of the three (234, 249 and 321 reviewed UniProtKB entries, searched "
        "2026-11-20): they are generic models of the S-adenosyl-L-methionine-binding fold of methyltransferases of unrelated "
        "substrates, and no residue of the whole model was sought further",
    },
    {
        "what": "PF00320 GATA (the four cysteines of the GATA zinc finger; a domain-integrity rule)",
        "why": "none of the 175 reviewed UniProtKB entries of the model has a Zn(2+) binding site with experimental or "
        "structure evidence (searched 2026-11-20)",
    },
    {
        "what": "PF11917 DUF3435 (the domain of the Starship captain, a tyrosine recombinase)",
        "why": "no reviewed UniProtKB entry is modelled by it (searched 2026-11-20), so no residue of a captain can be cited. "
        "The state Gene Prediction records for a Starship component (intact, truncated, disrupted) is read as the domain "
        "integrity of its gene instead (annotation_policies.yaml, integrity.component_states)",
    },
    {
        "what": "PF10017 Methyltransf_33",
        "why": "no M-CSA entry is modelled by it, and no reviewed UniProtKB entry of the model has an active site or a "
        "mutagenesis feature with experimental evidence (searched 2026-10-21)",
    },
]


# --------------------------------------------------------------------------------------------------------------------


def _get(url: str, cache: Path, name: str) -> bytes:
    path = cache / name
    if path.is_file():
        return path.read_bytes()
    request = urllib.request.Request(url, headers={"User-Agent": "python-urllib generic-client"})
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


def _strings(value: Any) -> list[str]:
    """Every string inside ``value`` (dict values, list and tuple items), depth first."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for item in value.values() for text in _strings(item)]
    if isinstance(value, (list, tuple)):
        return [text for item in value for text in _strings(item)]
    return []


def measured_sentences(rule: dict[str, Any]) -> list[str]:
    """T822: the sentence of the counts measured for each model of a rule written before T820 (:data:`MEASURED_T822`)."""
    sentences = []
    for accession in rule["models"]:
        measured = MEASURED_T822.get(accession)
        if measured is None or rule.get("members_without", {}).get(accession):
            continue
        members = measured["members"]
        if measured.get("best_copy"):
            text = (
                f"Measured on the {measured['entries']:,} reviewed UniProtKB entries of {accession} ({measured['domains']:,} domains; searched 2026-11-20, T822): "
                f"{measured['with_a_degenerate_domain']} have a domain that lacks an essential residue, and {len(members)} have no domain that holds all "
                "three (the model's members_without: the half transporters TAP1 and ABCG8 among them, which work with a partner); the protein reads its best copy."
            )
        else:
            text = (
                f"Measured on the {measured['entries']:,} reviewed UniProtKB entries of {accession} ({measured['domains']:,} domains, {measured['covered']:,} that cover every "
                f"essential state; searched 2026-11-20, T822): "
                + (f"{len(members)} {'entry has' if len(members) == 1 else 'entries have'} a domain that lacks an essential residue (the model's members_without)." if members else "every one of them carries the essential residues.")
            )
        sentences.append(text)
    return sentences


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
    # every "PubMed:<id>[, <id>...]" the curation or left_out names (an evidence, a quote, an exception, a reason)
    for text in _strings([CURATION, LEFT_OUT]):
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
            region = ref.get("region")  # T821: the one copy of a multi-copy domain the reference is aligned on
            alignment = align_to_model(hmms[ref["model"]], *((sequence[region[0] - 1 : region[1]], region[0]) if region else (sequence, 1)), ref["uniprot"], flanks=False)  # the extent and the states are those of the first alignment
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
                    **({"region": list(ref["region"])} if ref.get("region") else {}),
                    "sources": ref["sources"],
                }
            )
        models_out = []
        for accession, sites in rule["models"].items():
            header = cr.model_header(texts[accession])
            site_out = []
            markers = set(rule.get("markers", {}).get(accession, ()))
            for site_id, label, essential in sites:
                key = (accession, site_id)
                if key not in states:
                    raise SystemExit(f"{rule['id']}: no reference cites {site_id} on {accession}")
                extra = rule.get("extra_residues", {}).get(key, {})
                residues = sorted(observed[key] | set(extra))
                cited_by = ", ".join(f"{r['uniprot']} {r['residues'][site_id]}" for r in references if r["model"] == accession and site_id in r["residues"])
                source = f"the cited residue of every reference ({cited_by})" + "".join(f"; {letter}: {why}" for letter, why in sorted(extra.items()))
                site_out.append(
                    {
                        "id": site_id,
                        "label": label,
                        "essential": essential,
                        # a marker site selects the members of the model the rule is written for and judges none (the key is written for a marker only)
                        **({"marker": True} if site_id in markers else {}),
                        "match_state": states[key],
                        "residues": residues,
                        "residues_source": source,
                    }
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
                    # T820: the reviewed UniProtKB entries with a domain of the model that lacks an essential residue of the rule, as the curation measured
                    # them (hmmsearch of the model at its gathering threshold over the reviewed entries that cite it); empty for a rule written before
                    "members_without": sorted(rule.get("members_without", {}).get(accession) or MEASURED_T822.get(accession, {}).get("members", [])),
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
                # T820: which integrity check the rule is; a rule that does not say is a catalytic one (an enzyme's residues)
                "integrity_kind": rule.get("integrity_kind", cr.CATALYTIC_KIND),
                # T821: how several copies of the domain on one protein are read; a rule that does not say reads its most severe copy
                "copies": rule.get("copies", cr.MOST_SEVERE_COPY),
                "status": cr.ACTIVE,
                "rationale": rule["rationale"],
                "models": models_out,
                "references": references,
                "citations": citations,
                "exceptions": [*rule["exceptions"], *measured_sentences(rule)],
            }
        )
    document = {
        "version": RULES_VERSION,
        "curation_status": RULES_STATUS,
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
            result = assess(model, align_to_model(hmms[ref.model], *ref.stretch(sequence), ref.uniprot), min_model_coverage())
            if result.status != COMPETENT:
                raise SystemExit(f"{rule.id}: the reference {ref.uniprot} reads {result.status}: {result.reason}")
            for site in model.sites:
                if not (site.essential or site.marker) or site.id not in ref.residues:
                    continue
                broken = mutated(sequence, ref.position(site.id), "A" if ref.residue(site.id) != "A" else "G")
                result = assess(model, align_to_model(hmms[ref.model], *ref.stretch(broken), ref.uniprot), min_model_coverage())
                expected = NOT_ASSESSED if site.marker else DEGRADED  # a domain without a marker residue is outside the rule
                # a residue mutated where the first alignment ends (the last ligand of a zinc finger) stops it there: the site is then not read, which is no loss shown
                at_the_edge = result.status == NOT_ASSESSED and site.id in result.unread
                if result.status != expected and not at_the_edge:
                    raise SystemExit(f"{rule.id}: {ref.uniprot} with {site.id} mutated reads {result.status}, not {expected}: {result.reason}")
    header = (
        "# The residue rules of BGC Annotate's integrity check (docs/bgc_annotate.md §4.4 and §16). Written by\n"
        "# src/funsuite_bgc_np/resources/build_catalytic_rules.py from its cited curation: edit the script, not this file.\n"
        "# A site's match_state was not typed: the build aligned each reference (UniProtKB, pinned by entry and sequence\n"
        "# version and sequence key) to the pinned Pfam model with hmmalign and took the state the cited residue lands on;\n"
        "# every reference reads competent and, with any essential residue mutated, degraded. A rule's integrity_kind says\n"
        "# which check it is: catalytic (an enzyme's residues) or domain (a non-enzyme domain's). Pfam data: CC0 1.0.\n"
        "# curation_status: reviewed. Every rule was read with the references it cites, the two DNA-binding rules\n"
        "# (Zn(II)2Cys6 and C2H2, whose last ligand often lies past the end of the alignment) among them. A site that no\n"
        "# alignment reads is not_assessed, never a loss: the check never states a loss it cannot show.\n"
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
