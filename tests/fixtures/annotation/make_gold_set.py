"""Build the BGC Annotate gold set and the tiny protein set (``docs/bgc_annotate.md`` §4.3, §5 and §10).

Every value written comes from pinned sources, never from memory:

* **MIBiG 4.0** (the newest release, 2024-11-15; Zenodo record 14835872, version 4.0.1, CC BY 4.0): the JSON entries give
  the compounds, the status and the per-gene ``functions``; the GenBank archive gives each entry's lineage (fungal or
  not); the protein FASTA gives each gene's protein accession and translation. Each file is pinned by sha256 (and by
  the md5 Zenodo lists) and checked before it is read.
* **UniProtKB/Swiss-Prot** (CC BY 4.0): the negative controls and the class exemplars of the tiny protein set, each
  pinned by accession and entry version and fetched from UniSave at that version; the sequence is checked against the
  pinned sequence key. The query that chose each entry is recorded beside it (``--requery`` re-runs them).
* **Swiss-Prot labels** (``uniprot_labels.tsv``): reviewed fungal proteins whose experimentally shown function is one of
  nine roles that MIBiG's gene functions give no label for. Each is pinned by accession and entry version, with the
  sentence of its FUNCTION comment the role rests on; the builder checks that the sentence is in that version of the
  entry, under the evidence code ECO:0000269 (experimental evidence in a publication), and records the code and its
  references.
* **Literature labels** (``literature_labels.tsv``): proteins whose function a paper shows by experiment and that
  Swiss-Prot does not hold. Each is pinned by the GenBank protein accession its authors deposited (with its version)
  and by its sequence key, with the paper (PubMed id, DOI) and the sentence of the paper the role rests on; the
  builder fetches the protein from NCBI and checks the accession, the organism and the sequence key.

Rules (spec §4.3): a gene's expected role is the role ``annotation_vocab.yaml`` maps its MIBiG function category to;
``Other`` maps to ``other_enzymatic`` only when its ``details`` name an enzymatic activity (a word in ``-ase``), else the
gene is left out; a gene whose categories map to two roles is left out as a conflict. A gene named in
``label_corrections.tsv`` takes the role written there in place of the one its category maps to: the category MIBiG
records stays in ``mibig_functions``, the row's ``role_rule`` names the correction, and ``gold/review.tsv`` holds the
reason (kind ``label_corrected``). A correction is written against the categories MIBiG records and stops the build
when they differ or when it matches no labelled gene. A negative control has no
expected role, and any biosynthetic role given to it is a false positive (``biosynthetic_roles``). Every label is
``curation_status=auto`` until it is read against its own source. ``label_reading.tsv`` holds that reading, one row a label, with the
verdict and what was read: a label the reading supports is ``read`` here, a label its source does not support is ``doubtful`` and is left exactly
as it is, and a label the reading does not name stays ``auto``. The benchmark publishes a metric on a ``read`` label only, and the reading says
who made it and who signed it: it was made by an AI assistant from the pinned sources and signed by a maintainer, and the signature covers the
rows it was given on (``signed_rows_sha256``), so a row added or changed later stops the build until the table is signed again.

Run from the repository root, with the package importable (nothing here is a pipeline step; it downloads):

    PYTHONPATH=src python tests/fixtures/annotation/make_gold_set.py --download-dir <a scratch directory>

It reads ``uniprot_labels.tsv``, ``literature_labels.tsv`` and ``label_corrections.tsv`` next to this file and writes ``tiny.faa`` and ``gold/``
there (``--out`` elsewhere);
``gold/leakage.tsv`` is also kept, byte for byte, as ``src/funsuite_bgc_np/resources/refhits/leakage.tsv`` (copy it
after a run). The outputs are sorted and carry no date,
so a second run gives the same bytes. ``tests/test_annotation_fixtures.py`` checks them without the network.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tarfile
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from funsuite_bgc_np.annotation_contract import NoUsableTranslation, normalize_translation, sequence_key, vocabulary
from funsuite_bgc_np.bgc_annotate.annotator import ProteinInput, proteins_fasta

HERE = Path(__file__).resolve().parent
USER_AGENT = "gold-set-builder/1.0"
TIMEOUT_S = 300

# --------------------------------------------------------------------------------------------------------------------
# Sources


@dataclass(frozen=True)
class PinnedFile:
    name: str
    url: str
    size: int
    sha256: str
    md5: str  # the checksum the Zenodo record lists


MIBIG_RELEASE = "4.0"
MIBIG_RELEASE_DATE = "2024-11-15"
MIBIG_ZENODO_RECORD = "14835872"
MIBIG_ZENODO_VERSION = "4.0.1"
MIBIG_DOI = "10.5281/zenodo.14835872"
MIBIG_LICENCE = "CC BY 4.0 (Zenodo record metadata; the MIBiG site footer)"
_ZENODO_FILES = f"https://zenodo.org/records/{MIBIG_ZENODO_RECORD}/files"
MIBIG_FILES: tuple[PinnedFile, ...] = (
    PinnedFile(
        "mibig_json_4.0.tar.gz",
        f"{_ZENODO_FILES}/mibig_json_4.0.tar.gz?download=1",
        10004480,
        "d02a387c7d62f8e54d7bcdc03984301e513ce56c1782ecbc9ce957a76039444f",
        "ce1736f4fac7168d85dae3b37c77d3d2",
    ),
    PinnedFile(
        "mibig_gbk_4.0.tar.gz",
        f"{_ZENODO_FILES}/mibig_gbk_4.0.tar.gz?download=1",
        83652126,
        "43543f9c85316bc44e555dd2c6c37331b1a56150218b204dc14e623ea66e834b",
        "4e905ea01e4d8990e24c36161aea5fbd",
    ),
    PinnedFile(
        "mibig_prot_seqs_4.0.fasta",
        f"{_ZENODO_FILES}/mibig_prot_seqs_4.0.fasta?download=1",
        31833799,
        "4b196343ed82d49f2b8f3babe89d512b92f0e026040fa50b15eeb97950717e8b",
        "1dd73356e63d6ba3507f9199cfd22e1c",
    ),
)

UNISAVE_URL = "https://rest.uniprot.org/unisave/{accession}?format=txt&versions={version}"
UNIPROT_SEARCH_URL = "https://rest.uniprot.org/uniprotkb/search"
UNIPROT_LICENCE = "CC BY 4.0 (https://ftp.uniprot.org/pub/databases/uniprot/LICENSE)"
#: One protein record of GenBank by its accession and version (a record at a version never changes).
NCBI_PROTEIN_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=protein&id={accession}&rettype=fasta&retmode=text"

# --------------------------------------------------------------------------------------------------------------------
# Selections


@dataclass(frozen=True)
class CardCompound:
    """A compound the card names; ``pattern`` is matched (case-insensitive) against each MIBiG compound name."""

    label: str
    pattern: str


#: The card's compounds, in its order. A trichothecene and "aflatoxin or sterigmatocystin" are classes: every member
#: name below is a match, and the rule picks one entry.
CARD_COMPOUNDS: tuple[CardCompound, ...] = (
    CardCompound("gliotoxin", r"gliotoxin"),
    CardCompound("viriditoxin", r"viriditoxin"),
    CardCompound("lovastatin", r"lovastatin|monacolin k"),
    CardCompound("compactin (ML-236B)", r"compactin|ml-236|mevastatin"),
    CardCompound("paxilline", r"paxilline"),
    CardCompound("ustiloxin B", r"ustiloxin b"),
    CardCompound(
        "a trichothecene",
        r"trichothec|deoxynivalenol|nivalenol|t-2 toxin|ht-2 toxin|trichodermin|harzianum a|isotrichodermol"
        r"|diacetoxyscirpenol|calonectrin|trichodiene|acetyldeoxynivalenol",
    ),
    CardCompound("aflatoxin or sterigmatocystin", r"aflatoxin|sterigmatocystin"),
    CardCompound("fumigermin", r"fumigermin"),
    CardCompound("xanthocillin", r"xanthocillin"),
    CardCompound("mycophenolic acid", r"mycophenolic"),
    CardCompound("aspterric acid", r"aspterric"),
    CardCompound("fellutamide B", r"fellutamide b"),
)


@dataclass(frozen=True)
class UniProtPick:
    """One UniProtKB/Swiss-Prot entry, pinned by accession and entry version.

    ``queries`` are tried in order (UniProtKB search syntax); the first that returns entries decides, and ``take``
    keeps its lowest accession (``lowest``) or all of them (``all``). ``evidence`` is what the pinned entry must carry
    for its class: ``pfam:PFxxxxx``, ``ec:<number>``, ``keyword:<text>`` or ``zinc_finger:<note>``, all required.
    """

    name: str
    accession: str
    entry_version: int
    seq_key: str
    queries: tuple[str, ...]
    take: str
    evidence: tuple[str, ...]
    observed: str  # what the queries returned when the pin was made (UniProt release 2026_03)


_REVIEWED_AF293 = "(reviewed:true) AND (organism_id:330879)"
_REVIEWED_S288C = "(reviewed:true) AND (organism_id:559292)"

#: The card's negative controls: housekeeping proteins with a fungal SM paralogue. A. fumigatus Af293 (the demo
#: genome) first, S. cerevisiae S288C when Af293 has no reviewed entry.
NEGATIVE_CONTROLS: tuple[UniProtPick, ...] = (
    UniProtPick(
        "CYP51 (sterol 14-alpha demethylase)",
        "E9QY26",
        89,
        "3b478bb9d082692923d8275aa216b5e3d1ce4c4647184f56777deffea42299e5",
        (f"(ec:1.14.14.154) AND {_REVIEWED_AF293}",),
        "lowest",
        ("pfam:PF00067", "ec:1.14.14.154"),
        "E9QY26 (cyp51B), Q4WNT5 (cyp51A)",
    ),
    UniProtPick(
        "CYP61 (C-22 sterol desaturase, ERG5)",
        "Q4WK25",
        121,
        "4d8df248f381ed5397061612f64782daef13541a66109564ce94d101c92ab4c0",
        (f"(ec:1.14.19.41) AND {_REVIEWED_AF293}",),
        "lowest",
        ("pfam:PF00067", "ec:1.14.19.41"),
        "Q4WK25 (erg5)",
    ),
    UniProtPick(
        "beta-tubulin",
        "Q4WA70",
        118,
        "b9527159ee5e434a4a32a51fbfd497110a28ac96600fffffd093841ce6157e0b",
        (f'(protein_name:"tubulin beta chain") AND {_REVIEWED_AF293}',),
        "lowest",
        ("pfam:PF00091",),
        "Q4WA70",
    ),
    UniProtPick(
        "actin",
        "P60010",
        209,
        "16c7e46d7d232b1fae7203ffd31df01f0ef58fb5880884599ed7cb1f8d0ede19",
        (f"(gene_exact:act1 OR gene_exact:actA) AND {_REVIEWED_AF293}", f"(gene_exact:ACT1) AND {_REVIEWED_S288C}"),
        "lowest",
        ("pfam:PF00022",),
        "Af293: none; S288C: P60010 (ACT1)",
    ),
    UniProtPick(
        "primary HMG-CoA reductase",
        "Q4WHZ1",
        126,
        "fa51a351a810872060ea8a98847d35f6595f6c44a4e85dd1c3c4cd12f311d6f2",
        (f"(ec:1.1.1.34) AND {_REVIEWED_AF293}",),
        "lowest",
        ("ec:1.1.1.34",),
        "Q4WHZ1 (hmg1), Q4WSY2 (hmg2)",
    ),
    UniProtPick(
        "primary IMP dehydrogenase",
        "Q4WHZ9",
        120,
        "e6dff786ca98ccc4d9ead4b520b46f9d6d7b1238020a2cac548efc2fe2494a72",
        (f"(ec:1.1.1.205) AND {_REVIEWED_AF293}",),
        "lowest",
        ("ec:1.1.1.205",),
        "Q4WHZ9",
    ),
    UniProtPick(
        "fatty acid synthase subunit beta (FAS1)",
        "P07149",
        231,
        "14b091cbb7b47647f1622e43f0ec8874fff5776fdd630da5164b6aa2cd0e643a",
        (f"(ec:2.3.1.86) AND {_REVIEWED_AF293}", f"(ec:2.3.1.86) AND {_REVIEWED_S288C}"),
        "all",
        ("ec:2.3.1.86",),
        "Af293: none; S288C: P07149 (FAS1), P19097 (FAS2)",
    ),
    UniProtPick(
        "fatty acid synthase subunit alpha (FAS2)",
        "P19097",
        242,
        "f22a300523e7f2878f209955fa20c9617c2756b050a52aef25659194ac7886ee",
        (f"(ec:2.3.1.86) AND {_REVIEWED_AF293}", f"(ec:2.3.1.86) AND {_REVIEWED_S288C}"),
        "all",
        ("ec:2.3.1.86",),
        "Af293: none; S288C: P07149 (FAS1), P19097 (FAS2)",
    ),
)

#: Class exemplars: tiny-set classes that no MIBiG-labelled gene of the selection names. A protein of one of the card's
#: compounds when Swiss-Prot has one reviewed, else the named query. They carry no expected role (no MIBiG function).
CLASS_EXEMPLARS: tuple[UniProtPick, ...] = (
    UniProtPick(
        "c2h2_tf",
        "Q00856",
        79,
        "0fbf5c502bc7598b7f0a20186e684fcce48ce6b6c7b9dccbd9ef28940b6a7ee4",
        ("(gene_exact:TRI6) AND (ft_zn_fing:C2H2) AND (reviewed:true) AND (organism_id:5514)",),
        "lowest",
        ("zinc_finger:C2H2-type",),
        "Q00856 (TRI6, trichothecene T-2 toxin cluster)",
    ),
    UniProtPick(
        "abc_g_transporter",
        "B6RAL1",
        60,
        "0d049a8c8c44137bf5eba930aa48324c906b3b23a6d107f6a6ddb9ab6737dff8",
        ("(gene_exact:patM) AND (reviewed:true) AND (organism_id:27334)",),
        "lowest",
        ("pfam:PF00005", "pfam:PF01061"),
        "B6RAL1 (patM, P. expansum, the organism of the patulin entry BGC0000120)",
    ),
    UniProtPick(
        "gst",
        "A4GYZ0",
        92,
        "f56266346dc3b95def1c997ca44b0f0f975b711324278b5e64b433ce3b9fee27",
        (f"(gene_exact:gliG) AND {_REVIEWED_AF293}",),
        "lowest",
        ("pfam:PF00043",),
        "A4GYZ0 (gliG, gliotoxin cluster)",
    ),
    UniProtPick(
        "s8_peptidase",
        "P28296",
        165,
        "2e66c51941a0a9d339a477cc0f5f84357553425979c2df161d1a302ad0fd44d6",
        (f"(gene_exact:alp1) AND {_REVIEWED_AF293}",),
        "lowest",
        ("pfam:PF00082",),
        "P28296 (alp1); no reviewed fungal S8 protein with a secondary-metabolite pathway",
    ),
    UniProtPick(
        "s9_peptidase",
        "P9WEN5",
        11,
        "45f2c4e08195adfde4e1c1126fab9b23c225298f6181e09b5f8bbb98fe328ef7",
        ("(gene_exact:ophP) AND (reviewed:true) AND (taxonomy_id:4751)",),
        "lowest",
        ("pfam:PF00326",),
        "P9WEN5 (ophP, omphalotin cluster)",
    ),
    UniProtPick(
        "duf3328",
        "B8NM67",
        62,
        "d69ea494cccb194b291f7f85585e44c007d141e01f841aca3c6468cfdfeb247e",
        ("(gene_exact:ustYa) AND (reviewed:true) AND (taxonomy_id:4751)",),
        "lowest",
        ("pfam:PF11807",),
        "B8NM67 (ustYa, ustiloxin B cluster)",
    ),
    UniProtPick(
        "pyr4_family_cyclase",
        "E3UBL6",
        24,
        "7d9bc4a1dc99de69f4d260e62da21bd5b7866eddd22e7906b656e75c76a062db",
        ("(gene_exact:paxB) AND (reviewed:true) AND (taxonomy_id:4751)",),
        "lowest",
        ("pfam:PF25129",),
        "E3UBL6 (paxB, paxilline cluster)",
    ),
    UniProtPick(
        "plp_enzyme",
        "B8NM72",
        76,
        "04456b3e5e85d9415b2ae45b7fe4acf3949a9edac054e54223fd63b8767eec87",
        ("(gene_exact:ustD) AND (reviewed:true) AND (taxonomy_id:4751)",),
        "lowest",
        ("keyword:Pyridoxal phosphate",),
        "B8NM72 (ustD, ustiloxin B cluster)",
    ),
)


@dataclass(frozen=True)
class TinyPick:
    """One protein of ``tiny.faa``: a class the annotator cards need and the gold-table protein that stands for it.

    ``source`` is ``mibig`` (``mibig_accession`` + ``protein``: a labelled gene whose MIBiG ``product`` matches
    ``evidence``, a regular expression), ``negative`` or ``exemplar`` (``protein`` names a UniProt pick by name).
    """

    tiny_class: str
    source: str
    protein: str
    mibig_accession: str = ""
    evidence: str = ""


TINY: tuple[TinyPick, ...] = (
    TinyPick("p450", "mibig", "EAL92287.1", "BGC0000372", r"P450"),
    TinyPick("zn2cys6_tf", "mibig", "EAL92294.1", "BGC0000372", r"\bC6 transcription factor\b"),
    TinyPick("c2h2_tf", "exemplar", "c2h2_tf"),
    TinyPick("mfs_transporter", "mibig", "ANF07276.1", "BGC0001340", r"\bMFS\b"),
    TinyPick("abc_g_transporter", "exemplar", "abc_g_transporter"),
    TinyPick("gst", "exemplar", "gst"),
    TinyPick("s8_peptidase", "exemplar", "s8_peptidase"),
    TinyPick("s9_peptidase", "exemplar", "s9_peptidase"),
    TinyPick("duf3328", "exemplar", "duf3328"),
    TinyPick("pyr4_family_cyclase", "exemplar", "pyr4_family_cyclase"),
    TinyPick("nr_pks", "mibig", "EED18001.1", "BGC0000154", r"\bNR-PKS\b"),
    TinyPick("hr_pks", "mibig", "ANF07288.1", "BGC0001340", r"\bhrPKS\b"),
    TinyPick("nrps", "mibig", "EAL92291.2", "BGC0000372", r"nonribosomal peptide synth"),
    TinyPick("ab_hydrolase", "mibig", "EAL85114.1", "BGC0001037", r"alpha/beta hydrolase"),
    TinyPick("sdr", "mibig", "XP_028481816.1", "BGC0001866", r"short chain dehydrogenase"),
    TinyPick("o_methyltransferase", "mibig", "EAL92292.1", "BGC0000372", r"O-methyltransferase"),
    TinyPick("fad_monooxygenase", "mibig", "EAL89047.1", "BGC0000355", r"FAD-dependent monooxygenase"),
    TinyPick("multicopper_oxidase", "mibig", "XP_028481812.1", "BGC0001866", r"multi-copper oxidase"),
    TinyPick("plp_enzyme", "exemplar", "plp_enzyme"),
    TinyPick("cyp51", "negative", "CYP51 (sterol 14-alpha demethylase)"),
    TinyPick("actin", "negative", "actin"),
)

# --------------------------------------------------------------------------------------------------------------------
# Output layout

GOLD_COLUMNS: tuple[str, ...] = (
    "mibig_accession",
    "compound",
    "gene",
    "protein_accession",
    "seq_key",
    "expected_role",
    "curation_status",
    "control",
    "selection",
    "mibig_entry_version",
    "mibig_gene_id",
    "mibig_functions",
    "mibig_function_details",
    "mibig_evidence",
    "role_rule",
    "uniprot_accession",
    "uniprot_entry_version",
    "organism",
    "length",
    "product",
    "tiny_class",
    "label_source",
    "evidence_code",
    "evidence_references",
    "evidence_sentence",
)
LEAKAGE_COLUMNS: tuple[str, ...] = (
    "seq_key",
    "protein_accession",
    "uniprot_accession",
    "mibig_accession",
    "control",
    "source",
)
SELECTION_COLUMNS: tuple[str, ...] = (
    "tier",
    "card_compound",
    "mibig_accession",
    "status",
    "fungal",
    "compounds",
    "organism",
    "completeness",
    "gene_annotations",
    "labelled_genes",
    "proteins",
    "chosen",
    "reason",
)
REVIEW_COLUMNS: tuple[str, ...] = (
    "kind", "mibig_accession", "gene", "protein_accession", "seq_key", "detail", "disposition",
)

CONTROLS = ("positive", "negative", "class_exemplar")
#: The evidence bucket of a MIBiG function recorded with an empty evidence list (the schema asks for one at least).
NO_EVIDENCE = "(none recorded)"
CURATION_AUTO = "auto"
TIER_CARD = "card"
TIER_EXTENSION = "extension"
#: The disposition of a review note and of a label whose MIBiG function records no evidence: the label stays as MIBiG
#: records it (it is neither changed nor dropped), and it stays ``auto`` until a reviewer confirms or rejects it.
DISPOSITION_LABEL_KEPT = "label_kept"
#: The disposition of a label that ``label_corrections.tsv`` changes: the expected role is the corrected one, the category
#: MIBiG records stays in ``mibig_functions``, and the label stays ``auto`` like every other.
DISPOSITION_LABEL_CORRECTED = "label_corrected"
#: The ``role_rule`` of a negative control: it has no expected role, and any biosynthetic role given to it is a false positive.
NEGATIVE_CONTROL_RULE = "control:no-biosynthetic-role"
#: Where a label comes from (``label_source``): MIBiG's gene functions, a Swiss-Prot function statement, or a paper.
SOURCE_MIBIG = "mibig"
SOURCE_UNIPROT = "uniprot"
SOURCE_LITERATURE = "literature"
#: ECO:0000269, "experimental evidence used in manual assertion" (a result published in a paper): the evidence a
#: Swiss-Prot statement must carry to give a label.
EXPERIMENTAL_ECO = "ECO:0000269"

LABELS_FILE = HERE / "uniprot_labels.tsv"
LABEL_COLUMNS: tuple[str, ...] = ("role", "uniprot_accession", "entry_version", "seq_key", "basis", "evidence_sentence")
#: The roles the Swiss-Prot labels cover: the ones MIBiG's gene functions give no label for (no fungal gene of MIBiG 4.0
#: records ``Resistance/immunity`` or an enzymatic ``Other``; the seven FunSuite roles of spec section 4.3 map no category).
LABEL_ROLES: tuple[str, ...] = (
    "signaling",
    "nonself_recognition",
    "meiotic_drive",
    "virulence",
    "stress_resistance",
    "dna_chromatin",
    "other_cellular",
    "other_enzymatic",
    "resistance_immunity",
)
#: The labels read from a paper: proteins of the roles above that Swiss-Prot does not hold (``literature_labels.tsv``).
LITERATURE_FILE = HERE / "literature_labels.tsv"
LITERATURE_COLUMNS: tuple[str, ...] = (
    "role", "protein_accession", "seq_key", "basis", "gene", "organism", "nucleotide_accession", "pmid", "doi", "evidence_sentence",
)
#: A GenBank protein accession with its version (three letters and five digits, or three letters and seven digits).
_GENBANK_PROTEIN = re.compile(r"[A-Z]{3}\d{5}(?:\d{2})?\.\d+")
_FUNGI = "(reviewed:true) AND (taxonomy_id:4751)"
_PEZIZOMYCOTINA = "(reviewed:true) AND (taxonomy_id:147538)"
#: The queries the candidates of each role came from (UniProt release 2026_04, 2026-11-04); each protein was then picked by reading
#: its entry, so they list candidates and do not regenerate the pins (``--requery`` prints what they return today).
LABEL_QUERIES: dict[str, tuple[str, ...]] = {
    "signaling": (f"{_PEZIZOMYCOTINA} AND (keyword:KW-0418)",),
    "nonself_recognition": (
        f'{_FUNGI} AND (cc_function:incompatibility OR cc_function:"programmed cell death" OR cc_function:"non-self" '
        f'OR cc_function:"heterokaryon")',
        f'{_PEZIZOMYCOTINA} AND (cc_function:"heterokaryon incompatib" OR cc_function:"vegetative incompatib" '
        f'OR cc_function:"allorecognition" OR cc_function:"non-self")',
    ),
    "meiotic_drive": (
        f'{_FUNGI} AND (cc_function:"meiotic driver" OR cc_function:"meiotic drive" OR cc_function:"spore killer" '
        f'OR cc_function:"spore-killer" OR cc_function:"poison" OR cc_function:"selfish genetic")',
        f"{_PEZIZOMYCOTINA} AND (gene:spok1 OR gene:spok2 OR gene:spok3 OR gene:spok4 OR gene:Sk-1 OR gene:sk-2)",
    ),
    "virulence": (f"{_PEZIZOMYCOTINA} AND (keyword:KW-0843)",),
    "stress_resistance": (
        f'{_FUNGI} AND (cc_function:arsenate OR cc_function:arsenite OR cc_function:arsenic OR cc_function:formaldehyde '
        f'OR cc_function:"S-formylglutathione" OR cc_function:"S-(hydroxymethyl)glutathione" OR ec:1.1.1.284 '
        f"OR ec:3.1.2.12 OR ec:1.20.4.1 OR ec:2.1.1.137)",
        f'{_PEZIZOMYCOTINA} AND (cc_function:detoxification OR cc_function:detoxify OR cc_function:detoxifies '
        f'OR cc_function:"heavy metal" OR cc_function:cadmium OR cc_function:formaldehyde OR cc_function:arsenic '
        f"OR cc_function:mercury)",
    ),
    "dna_chromatin": (
        f'{_PEZIZOMYCOTINA} AND (cc_function:histone OR cc_function:chromatin OR cc_function:"DNA repair" '
        f'OR cc_function:"DNA replication" OR cc_function:"double-strand break" OR cc_function:"heterochromatin" '
        f'OR cc_function:"DNA methylation" OR cc_function:"DNA damage")',
    ),
    "other_cellular": (
        f"{_PEZIZOMYCOTINA} AND (keyword:KW-0206 OR keyword:KW-0717 OR keyword:KW-0689 OR keyword:KW-0134 "
        f"OR keyword:KW-0749 OR keyword:KW-0505)",
        f'{_PEZIZOMYCOTINA} AND (protein_name:peroxin OR protein_name:septin OR protein_name:woronin '
        f'OR protein_name:cyclin OR protein_name:profilin OR protein_name:cofilin OR protein_name:"septum" '
        f'OR protein_name:formin OR protein_name:"spore wall" OR protein_name:"Spitzenkörper")',
    ),
    "other_enzymatic": (
        f"{_PEZIZOMYCOTINA} AND (ec:3.2.1.3 OR ec:3.2.1.1 OR ec:3.2.1.91 OR ec:3.1.3.8 OR ec:3.2.1.8 OR ec:3.2.1.15 "
        f"OR ec:1.1.3.4 OR ec:4.2.2.10 OR ec:3.1.1.3 OR ec:3.2.1.14 OR ec:3.4.23.18 OR ec:3.2.1.21 OR ec:3.1.1.73 "
        f"OR ec:3.2.1.22 OR ec:3.1.1.20)",
    ),
    "resistance_immunity": (
        f'{_PEZIZOMYCOTINA} AND (cc_function:"self-resistance" OR cc_function:"self-protection" '
        f'OR cc_function:"self-defense" OR cc_function:"resistance to the" OR cc_function:"confers resistance" '
        f'OR cc_function:"provides resistance" OR cc_function:"self resistance")',
        f"{_FUNGI} AND (cc_function:resistant OR cc_function:resistance OR cc_function:insensitive "
        f"OR cc_function:immunity) AND (cc_function:cluster)",
        f"{_FUNGI} AND (gene:mpaF OR gene:mlcD OR gene:astD OR gene:gliT OR gene:tri101 OR gene:sirT)",
    ),
}

#: The reading of the labels: one row a label that was read against its own pinned source (``curation_status`` ``read`` or ``doubtful``).
READING_FILE = HERE / "label_reading.tsv"
READING_COLUMNS: tuple[str, ...] = ("source", "accession", "gene", "label", "verdict", "basis", "note")
#: The header of ``label_reading.tsv``: its version, who read the labels and when, who signed the reading and when, and the
#: sha256 of the column line and the rows the signature covers. The three signature keys are empty together or set together.
READING_HEADER_KEYS: tuple[str, ...] = ("version", "read_on", "read_by", "signed_by", "signed_on", "signed_rows_sha256")
#: The verdicts of ``label_reading.tsv``, which are the two ``curation_status`` values a read label takes.
CURATION_READ = "read"
CURATION_DOUBTFUL = "doubtful"
#: The disposition of a label the reading read: the label is untouched either way, and the note says what was read.
DISPOSITION_LABEL_READ = "label_read"
DISPOSITION_LABEL_DOUBTFUL = "label_doubtful"

#: The MIBiG labels whose expected role is not the one their category maps to, each with its reason (read by the builder).
CORRECTIONS_FILE = HERE / "label_corrections.tsv"
CORRECTION_COLUMNS: tuple[str, ...] = (
    "mibig_accession", "mibig_gene_id", "gene", "mibig_functions", "expected_role", "basis", "reason",
)

#: The ``Other`` rule of spec §4.3: its details must name an enzymatic activity (a word ending in -ase).
ENZYME_WORD = re.compile(r"\b[a-z]{3,}ases?\b", re.IGNORECASE)
NOT_ENZYME_WORDS = frozenset({"base", "bases", "case", "cases", "database", "databases", "decrease", "disease",
                              "increase", "phase", "phases", "purchase", "release", "releases", "lease"})

#: Review aids (``funsuite-heuristic:gold-review-note``): a product name and a MIBiG category that point at different
#: roles. They change no label; the user reads them in the review. Each entry is ``(role, product pattern, both ways)``:
#: a product that matches the pattern under another role is noted; with ``both ways`` a gene of that role whose product
#: does not match is noted too (not for scaffold_biosynthesis, whose enzymes have too many names: cyclases, DMATS, ...).
REVIEW_HINTS: tuple[tuple[str, re.Pattern[str], bool], ...] = (
    (
        "scaffold_biosynthesis",
        re.compile(
            r"polyketide synthase|\b(?:nr|hr|pr)?-?pks\b|pks-nrps|nrps-pks|non-?ribosomal peptide|\bnrps\b"
            r"|peptide synth(?:et)?ase|ketide synthase",
            re.IGNORECASE,
        ),
        False,
    ),
    ("transport", re.compile(r"transporter|\bmfs\b|\babc\b|symporter|permease|efflux", re.IGNORECASE), True),
    ("regulation", re.compile(r"transcription|regulator", re.IGNORECASE), True),
)


# --------------------------------------------------------------------------------------------------------------------
# Pure rules (tested by tests/test_annotation_fixtures.py)


def names_enzymatic_activity(details: str) -> bool:
    """True when ``details`` name an enzymatic activity: a word ending in -ase that is not a common non-enzyme word."""
    return any(match.group(0).lower() not in NOT_ENZYME_WORDS for match in ENZYME_WORD.finditer(details or ""))


def category_role_map() -> dict[str, str]:
    """MIBiG gene-function category -> role, from ``annotation_vocab.yaml`` (spec §4.3; the one place it is written)."""
    return {category: role for role, categories in vocabulary().roles.items() for category in categories}


def biosynthetic_roles() -> frozenset[str]:
    """The roles a negative control must not be given (a false positive): every role that maps a MIBiG gene-function
    category other than ``Other`` (read from ``annotation_vocab.yaml``, so a role added later is never one of them)."""
    return frozenset(
        role for role, categories in vocabulary().roles.items() if any(category != "Other" for category in categories)
    )


def role_for_functions(functions: Sequence[tuple[str, str]]) -> tuple[str | None, str, str]:
    """The expected role of a gene from its MIBiG ``(category, details)`` pairs.

    Returns ``(role, rule, why_none)``: ``role`` is None when the gene is left out, with the reason in ``why_none``.
    """
    mapping = category_role_map()
    roles: set[str] = set()
    rules: set[str] = set()
    for category, details in functions:
        if category not in mapping:
            return None, "", f"MIBiG category {category!r} is not in the pinned schema"
        if category == "Other":
            if not names_enzymatic_activity(details):
                return None, "", "MIBiG Other whose details name no enzymatic activity (spec §4.3)"
            rules.add("mibig:Other+enzymatic-details")
        else:
            rules.add(f"mibig:{category}")
        roles.add(mapping[category])
    if not roles:
        return None, "", "no MIBiG function"
    if len(roles) > 1:
        return None, "", "MIBiG categories map to more than one role: " + ", ".join(sorted(roles))
    return roles.pop(), ";".join(sorted(rules)), ""


@dataclass(frozen=True)
class LabelReading:
    """One label that was read against its own pinned source: where the label comes from, the entry or accession, the
    gene, the label it was read on (a label that moves forces a new reading), the verdict, a short ``basis`` and what was
    read, in words."""

    source: str
    accession: str
    gene: str
    label: str
    verdict: str
    basis: str
    note: str


@dataclass(frozen=True)
class LabelCorrection:
    """One MIBiG label whose expected role is not the one its category maps to: the gene, the categories MIBiG records
    for it (the correction holds only while they are exactly these), the role given instead, a short ``basis`` and the
    reason in words."""

    accession: str
    gene_id: str
    gene: str
    functions: tuple[str, ...]
    role: str
    basis: str
    reason: str


def reading_rows_sha256(path: Path = READING_FILE) -> str:
    """The sha256 of the column line and the rows of ``label_reading.tsv`` (every line that is no ``#`` header line, each
    ended by a newline): what a signature of the reading covers."""
    rows = [line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    return hashlib.sha256("".join(f"{line}\n" for line in rows).encode("utf-8")).hexdigest()


def read_reading_header(path: Path = READING_FILE) -> dict[str, str]:
    """The header of ``label_reading.tsv`` (:data:`READING_HEADER_KEYS`), checked. The build stops when a key is missing,
    when the three signature keys are not given together, when ``signed_on`` is no date or is earlier than ``read_on``,
    when ``signed_by`` holds an e-mail address rather than a name, and when the rows are not the rows the signature was
    given on: a row added or changed after the signature is read again and the table signed again."""
    header: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        found = re.fullmatch(r"#\s*([a-z_0-9]+):\s*(.*?)\s*", line)
        if found and found.group(1) in READING_HEADER_KEYS:
            header[found.group(1)] = found.group(2)
    missing = [key for key in READING_HEADER_KEYS if key not in header]
    if missing:
        raise SystemExit(f"{path}: the header states no {', '.join(missing)}")
    signature = [bool(header[key]) for key in ("signed_by", "signed_on", "signed_rows_sha256")]
    if any(signature) and not all(signature):
        raise SystemExit(f"{path}: signed_by, signed_on and signed_rows_sha256 are given together or not at all")
    if header["signed_by"]:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", header["signed_on"]) or header["signed_on"] < header["read_on"]:
            raise SystemExit(f"{path}: signed_on is a date (YYYY-MM-DD) no earlier than read_on ({header['read_on']})")
        if "@" in header["signed_by"]:
            raise SystemExit(f"{path}: signed_by holds a name, never a login or an e-mail address")
        if header["signed_rows_sha256"] != reading_rows_sha256(path):
            raise SystemExit(
                f"{path}: the rows are not the rows the signature was given on; read the added or changed rows and sign the table again"
            )
    return header


def read_label_reading(path: Path = READING_FILE) -> list[LabelReading]:
    """The rows of ``label_reading.tsv``, checked for shape after its header (:func:`read_reading_header`). The build stops
    on a malformed row, an unknown verdict, a role that is no role of the vocabulary and a row that names the same label
    twice."""
    read_reading_header(path)
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    if tuple(lines[0].split("\t")) != READING_COLUMNS:
        raise SystemExit(f"{path} does not have the columns {', '.join(READING_COLUMNS)}")
    readings: list[LabelReading] = []
    seen: set[tuple[str, str, str]] = set()
    for number, line in enumerate(lines[1:], start=2):
        fields = line.split("\t")
        if len(fields) != len(READING_COLUMNS):
            raise SystemExit(f"{path}:{number}: {len(fields)} fields, expected {len(READING_COLUMNS)}")
        source, accession, gene, label, verdict, basis, note = fields
        if source not in (SOURCE_MIBIG, SOURCE_UNIPROT, SOURCE_LITERATURE, "control"):
            raise SystemExit(f"{path}:{number}: {source!r} is no source of a label")
        if verdict not in (CURATION_READ, CURATION_DOUBTFUL):
            raise SystemExit(f"{path}:{number}: {verdict!r} is no verdict ({CURATION_READ}, {CURATION_DOUBTFUL})")
        if not re.fullmatch(r"reading:[a-z0-9-]+", basis) or not note.strip():
            raise SystemExit(f"{path}:{number}: a reading needs a basis (reading:<words-with-hyphens>) and a note")
        if label and label not in vocabulary().roles:
            raise SystemExit(f"{path}:{number}: {label!r} is no role of the vocabulary")
        if (source, accession, gene) in seen:
            raise SystemExit(f"{path}:{number}: {source} {accession} {gene} is read twice")
        seen.add((source, accession, gene))
        readings.append(LabelReading(source, accession, gene, label, verdict, basis, note.strip()))
    return readings


def apply_reading(rows: Sequence[dict], readings: Sequence[LabelReading]) -> list[dict]:
    """Write the verdict of every reading into the row it names (``curation_status``) and give back one review row each.
    The build stops when a reading names no label or more than one, and when the label it was read against has changed:
    a label that moved is read again by a person."""
    review_rows: list[dict] = []
    for reading in readings:
        matches = [
            row
            for row in rows
            if row["gene"] == reading.gene
            and (
                (reading.source == SOURCE_MIBIG and row["label_source"] == SOURCE_MIBIG and row["mibig_accession"] == reading.accession)
                or (reading.source == SOURCE_UNIPROT and row["label_source"] == SOURCE_UNIPROT and row["uniprot_accession"] == reading.accession)
                or (reading.source == SOURCE_LITERATURE and row["label_source"] == SOURCE_LITERATURE and row["protein_accession"] == reading.accession)
                or (reading.source == "control" and row["control"] == "negative" and row["uniprot_accession"] == reading.accession)
            )
        ]
        where = f"label_reading.tsv: {reading.source} {reading.accession} {reading.gene}"
        if len(matches) != 1:
            raise SystemExit(f"{where}: {len(matches)} labels of the table, expected one")
        row = matches[0]
        if row["expected_role"] != reading.label:
            raise SystemExit(f"{where}: the label is {row['expected_role']!r}, the reading was made on {reading.label!r}: read the row again")
        row["curation_status"] = reading.verdict
        review_rows.append({
            "kind": "label_read" if reading.verdict == CURATION_READ else "label_doubtful",
            "mibig_accession": row.get("mibig_accession", ""),
            "gene": row["gene"],
            "protein_accession": row["protein_accession"],
            "seq_key": row["seq_key"],
            "detail": f"{reading.basis}: {reading.note}",
            "disposition": DISPOSITION_LABEL_READ if reading.verdict == CURATION_READ else DISPOSITION_LABEL_DOUBTFUL,
        })
    return review_rows


def read_label_corrections(path: Path = CORRECTIONS_FILE) -> dict[tuple[str, str], LabelCorrection]:
    """The rows of ``label_corrections.tsv`` by ``(MIBiG accession, gene id)``, checked for shape and against the
    vocabulary (the build checks each against the gene MIBiG records)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if tuple(lines[0].split("\t")) != CORRECTION_COLUMNS:
        raise SystemExit(f"{path} does not have the columns {', '.join(CORRECTION_COLUMNS)}")
    mapping = category_role_map()
    corrections: dict[tuple[str, str], LabelCorrection] = {}
    for number, line in enumerate(lines[1:], start=2):
        fields = line.split("\t")
        if len(fields) != len(CORRECTION_COLUMNS):
            raise SystemExit(f"{path}:{number}: {len(fields)} fields, expected {len(CORRECTION_COLUMNS)}")
        accession, gene_id, gene, functions, role, basis, reason = fields
        categories = tuple(sorted(functions.split(";")))
        if not re.fullmatch(r"BGC\d{7}", accession) or not gene_id or not gene:
            raise SystemExit(f"{path}:{number}: a malformed MIBiG accession, gene id or gene")
        if not re.fullmatch(r"correction:[a-z0-9-]+", basis) or not reason.strip():
            raise SystemExit(f"{path}:{number}: a correction needs a basis (correction:<words-with-hyphens>) and a reason")
        unknown = [category for category in categories if category not in mapping]
        if unknown:
            raise SystemExit(f"{path}:{number}: {', '.join(unknown)!r} is no MIBiG category of the pinned schema")
        if role not in vocabulary().roles:
            raise SystemExit(f"{path}:{number}: {role!r} is no role of the vocabulary")
        if {mapping[category] for category in categories} == {role}:
            raise SystemExit(f"{path}:{number}: the categories already give {role}: the correction changes nothing")
        if (accession, gene_id) in corrections:
            raise SystemExit(f"{path}:{number}: {accession} {gene_id} is corrected twice")
        corrections[(accession, gene_id)] = LabelCorrection(accession, gene_id, gene, categories, role, basis, reason.strip())
    return corrections


def corrected_label(correction: LabelCorrection, gene: str, categories: Sequence[str], rule: str) -> tuple[str, str]:
    """The expected role and the ``role_rule`` of a corrected label. It stops when the gene name or the categories MIBiG
    records are not the ones the correction was written against: a record that changed is read again by a person."""
    where = f"label_corrections.tsv: {correction.accession} {correction.gene_id}"
    if gene != correction.gene:
        raise SystemExit(f"{where}: MIBiG names the gene {gene!r}, the correction {correction.gene!r}")
    if tuple(sorted(categories)) != correction.functions:
        raise SystemExit(f"{where}: MIBiG records {'; '.join(sorted(categories))}, the correction was written against "
                         f"{'; '.join(correction.functions)}")
    return correction.role, f"{rule};{correction.basis}"


def review_hint(product: str, role: str) -> str:
    """A review note when the product name points at another role than the MIBiG category (no label changes)."""
    notes = []
    for hinted_role, pattern, both_ways in REVIEW_HINTS:
        named = bool(product) and pattern.search(product) is not None
        if named and role != hinted_role:
            notes.append(f"the product name suggests {hinted_role}; MIBiG's category gives {role}")
        elif both_ways and role == hinted_role and product and not named:
            notes.append(f"MIBiG's category gives {role}; the product name does not say so")
    return "; ".join(notes)


def is_fungal(lineage: str) -> bool:
    return "Fungi" in [part.strip(" .") for part in lineage.split(";")]


def choose_entry(candidates: Sequence[dict]) -> dict | None:
    """The card's rule: among the active fungal entries, the most gene annotations; ties go to the most labelled
    genes, then a complete entry, then the most proteins, then the lowest accession."""
    eligible = [c for c in candidates if c["status"] == "active" and c["fungal"]]
    if not eligible:
        return None
    return min(
        eligible,
        key=lambda c: (
            -c["gene_annotations"],
            -c["labelled_genes"],
            c["completeness"] != "complete",
            -c["proteins"],
            c["accession"],
        ),
    )


# --------------------------------------------------------------------------------------------------------------------
# Downloads


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        return response.read()


def fetch_pinned(pinned: PinnedFile, download_dir: Path) -> Path:
    """The pinned file in ``download_dir``, downloaded when absent; refused when its size or sha256 differs."""
    target = download_dir / pinned.name
    if not target.exists():
        print(f"downloading {pinned.url}", file=sys.stderr)
        partial = target.with_name(target.name + ".part")
        request = urllib.request.Request(pinned.url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response, partial.open("wb") as out:
            for block in iter(lambda: response.read(1 << 20), b""):
                out.write(block)
        partial.replace(target)
    size, digest = target.stat().st_size, _sha256(target)
    if size != pinned.size or digest != pinned.sha256:
        raise SystemExit(
            f"{target}: size {size} sha256 {digest}, pinned {pinned.size} {pinned.sha256}; delete it to download again"
        )
    return target


# --------------------------------------------------------------------------------------------------------------------
# MIBiG


@dataclass(frozen=True)
class MibigProtein:
    accession: str  # BGC0000001
    entry_version: str
    gene_id: str  # FASTA field 5: locus tag or protein id
    product: str
    protein_id: str  # FASTA field 7
    translation: str


def read_mibig_json(path: Path) -> dict[str, dict]:
    entries: dict[str, dict] = {}
    with tarfile.open(path, mode="r:*") as archive:
        for member in archive:
            if member.isfile() and member.name.endswith(".json"):
                handle = archive.extractfile(member)
                assert handle is not None
                entry = json.load(handle)
                entries[entry["accession"]] = entry
    return entries


_ORGANISM_BLOCK = re.compile(r"\n  ORGANISM  [^\n]*\n((?: {12}[^\n]*\n)+)")


def read_mibig_lineages(path: Path) -> dict[str, str]:
    lineages: dict[str, str] = {}
    with tarfile.open(path, mode="r:*") as archive:
        for member in archive:
            if member.isfile() and member.name.endswith(".gbk"):
                handle = archive.extractfile(member)
                assert handle is not None
                text = handle.read().decode("utf-8", "replace")
                match = _ORGANISM_BLOCK.search(text)
                lineage = " ".join(line.strip() for line in match.group(1).splitlines()) if match else ""
                lineages[Path(member.name).stem] = lineage
    return lineages


def read_mibig_proteins(path: Path) -> dict[str, list[MibigProtein]]:
    proteins: dict[str, list[MibigProtein]] = defaultdict(list)

    def flush(header: str | None, chunks: list[str]) -> None:
        if header is None:
            return
        fields = header.split("|")
        accession_version, gene_id, protein_id = fields[0], fields[4], fields[-1]
        product = "|".join(fields[5:-1]).replace("_", " ")
        accession, _, version = accession_version.partition(".")
        proteins[accession].append(MibigProtein(accession, version, gene_id, product, protein_id, "".join(chunks)))

    header: str | None = None
    chunks: list[str] = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.rstrip("\n")
            if line.startswith(">"):
                flush(header, chunks)
                header, chunks = line[1:], []
            elif line:
                chunks.append(line.strip())
    flush(header, chunks)
    return dict(proteins)


def _bare(identifier: str) -> str:
    return identifier.split(".")[0]


def match_protein(gene_id: str, proteins: Sequence[MibigProtein]) -> tuple[MibigProtein | None, str]:
    """The FASTA record of a MIBiG gene annotation ``id`` (a locus tag or a protein id), and why none."""
    for test in (
        lambda p: p.gene_id == gene_id,
        lambda p: p.protein_id == gene_id,
        lambda p: _bare(p.protein_id) == _bare(gene_id) or _bare(p.gene_id) == _bare(gene_id),
    ):
        hits = [p for p in proteins if test(p)]
        if hits:
            translations = {normalize_translation(p.translation) for p in hits}
            if len(translations) > 1:
                return None, f"{len(hits)} FASTA records with different translations match {gene_id}"
            return min(hits, key=lambda p: (p.gene_id, p.protein_id)), ""
    return None, f"no record of the MIBiG protein FASTA matches {gene_id}"


def entry_summary(entry: dict, lineages: dict[str, str], proteins: dict[str, list[MibigProtein]]) -> dict:
    accession = entry["accession"]
    annotations = (entry.get("genes") or {}).get("annotations") or []
    return {
        "accession": accession,
        "version": str(entry.get("version", "")),
        "status": entry.get("status", ""),
        "fungal": is_fungal(lineages.get(accession, "")),
        "lineage_known": accession in lineages,
        "compounds": [compound.get("name", "") for compound in entry.get("compounds") or []],
        "organism": (entry.get("taxonomy") or {}).get("name", ""),
        "completeness": entry.get("completeness", ""),
        "gene_annotations": len(annotations),
        "labelled_genes": sum(1 for annotation in annotations if annotation.get("functions")),
        "proteins": len(proteins.get(accession, [])),
    }


# --------------------------------------------------------------------------------------------------------------------
# UniProt


@dataclass
class UniProtEntry:
    accession: str
    entry_version: int
    reviewed: bool
    name: str
    gene: str
    organism: str
    lineage: str
    pfam: set[str] = field(default_factory=set)
    ec: set[str] = field(default_factory=set)
    keywords: set[str] = field(default_factory=set)
    zinc_fingers: set[str] = field(default_factory=set)
    sequence: str = ""
    file_version: int = 0  # the "entry version" the flat file's DT line states
    function_blocks: list[tuple[str, tuple[str, ...]]] = field(default_factory=list)  # (text, evidence tags)


def parse_uniprot_flatfile(text: str) -> UniProtEntry:
    """The fields of one UniProtKB flat-file entry this builder reads."""
    lines = text.splitlines()
    ident = next(line for line in lines if line.startswith("ID   "))
    accession = next(line for line in lines if line.startswith("AC   "))[5:].split(";")[0].strip()
    entry = UniProtEntry(accession, 0, "Reviewed;" in ident, "", "", "", "")
    organism, lineage, keywords, sequence, in_sequence, last_feature = [], [], [], [], False, ""
    gene_names: dict[str, str] = {}
    comments: list[list[str]] = []  # [topic, text] of each CC comment
    for line in lines:
        code, body = line[:5], line[5:]
        if in_sequence:
            if line.startswith("//"):
                break
            sequence.append(body.replace(" ", "") if code == "     " else "")
            continue
        if code == "DE   " and not entry.name and "RecName: Full=" in body:
            entry.name = body.split("Full=", 1)[1].split(";")[0].split(" {")[0].strip()
        elif code == "DT   " and "entry version" in body:
            entry.file_version = int(body.split("entry version", 1)[1].strip(" ."))
        elif code == "CC   ":
            if body.startswith("-!- "):
                topic, _, text = body[4:].partition(":")
                comments.append([topic.strip(), text.strip()])
            elif comments and body.startswith("    "):  # a continuation line: "CC" and seven spaces
                comments[-1][1] += " " + body.strip()
        elif code == "DE   " and "EC=" in body:
            entry.ec.add(body.split("EC=", 1)[1].split(";")[0].split(" {")[0].strip())
        elif code == "GN   ":
            for part in body.split(";"):
                label, _, value = part.strip().partition("=")
                if label in ("Name", "OrderedLocusNames", "ORFNames") and value:
                    gene_names.setdefault(label, value.split(",")[0].split(" {")[0].strip())
        elif code == "OS   ":
            organism.append(body.strip())
        elif code == "OC   ":
            lineage.append(body.strip())
        elif code == "DR   " and body.startswith("Pfam;"):
            entry.pfam.add(body.split(";")[1].strip())
        elif code == "KW   ":
            keywords.append(body.strip())
        elif code == "FT   ":
            if body[:16].strip():
                last_feature = body.split()[0]
            elif last_feature == "ZN_FING" and "/note=" in body:
                entry.zinc_fingers.add(body.split('/note="', 1)[1].rstrip('"'))
        elif code == "SQ   ":
            in_sequence = True
    entry.gene = next((gene_names[label] for label in ("Name", "OrderedLocusNames", "ORFNames") if label in gene_names), "")
    entry.organism = " ".join(organism).rstrip(".")
    entry.lineage = " ".join(lineage)
    entry.keywords = {word.strip(" .").split(" {")[0] for word in " ".join(keywords).split(";") if word.strip(" .")}
    entry.sequence = "".join(sequence)
    for topic, text in comments:
        if topic == "FUNCTION":
            entry.function_blocks.extend(parse_evidence_blocks(text))
    return entry


_EVIDENCE_GROUP = re.compile(r"\s*(.*?)\s*\{(ECO:[^}]*)\}\.?")


def parse_evidence_blocks(text: str) -> list[tuple[str, tuple[str, ...]]]:
    """The statements of a flat-file comment with the evidence tags that close each one: ``text {ECO:0000269|PubMed:1}.``
    gives ``("text", ("ECO:0000269|PubMed:1",))``. Text with no closing tag carries no evidence and is dropped."""
    return [
        (_clean(match.group(1)), tuple(tag.strip() for tag in match.group(2).split(",")))
        for match in _EVIDENCE_GROUP.finditer(text)
    ]


def _squash(text: str) -> str:
    """The text without any white space: a flat file wraps lines at spaces and, in long words, after a hyphen."""
    return re.sub(r"\s+", "", text)


_REFERENCE = re.compile(r"PubMed:\d+|Ref\.\d+")


def sentence_evidence(entry: UniProtEntry, sentence: str) -> tuple[list[str], list[str]] | None:
    """``(evidence codes, experimental references)`` of the FUNCTION statement that holds ``sentence``, or None when no
    statement of the entry holds it.

    A statement is one or more sentences closed by one group of evidence tags, so the codes are the statement's. When
    ECO:0000269 is the only code, every sentence of the statement rests on it and the references are all of its
    ECO:0000269 references. When the statement also carries another code (ECO:0000250 "by similarity", ECO:0000305 "curator
    inference", ECO:0000255 "sequence analysis"), the sentence rests on the experiment only through the reference it
    cites itself: the references are the ones the sentence cites that are tagged ECO:0000269 (none when it cites none).
    """
    wanted = _squash(sentence)
    for text, tags in entry.function_blocks:
        if wanted and wanted in _squash(text):
            pairs = [tag.partition("|")[::2] for tag in tags]
            codes = sorted({code for code, _ in pairs})
            experimental = list(dict.fromkeys(ref for code, ref in pairs if code == EXPERIMENTAL_ECO and ref))
            if codes == [EXPERIMENTAL_ECO]:
                return codes, experimental
            cited = set(_REFERENCE.findall(sentence))
            return codes, [ref for ref in experimental if ref in cited]
    return None


def check_evidence(entry: UniProtEntry, evidence: Iterable[str]) -> list[str]:
    """The evidence items of ``evidence`` that ``entry`` does not carry."""
    missing = []
    for item in evidence:
        kind, _, value = item.partition(":")
        carried = {
            "pfam": entry.pfam,
            "ec": entry.ec,
            "keyword": entry.keywords,
            "zinc_finger": entry.zinc_fingers,
        }[kind]
        if value not in carried:
            missing.append(item)
    return missing


def load_unisave(accession: str, version: int, download_dir: Path) -> UniProtEntry:
    """The entry at its pinned version, from UniSave (downloaded once into ``download_dir``); refused when the file is
    another entry or another version than the pin."""
    cache = download_dir / "uniprot" / f"{accession}.v{version}.txt"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        url = UNISAVE_URL.format(accession=accession, version=version)
        print(f"downloading {url}", file=sys.stderr)
        cache.write_bytes(_get(url))
    text = cache.read_text(encoding="utf-8")
    if not text.startswith("ID   "):
        raise SystemExit(f"UniProt {accession} v{version}: UniSave sent no flat-file entry ({cache}); delete it to download again")
    entry = parse_uniprot_flatfile(text)
    if entry.file_version != version:
        raise SystemExit(f"UniProt {accession}: {cache} is entry version {entry.file_version}, pinned {version}")
    entry.entry_version = version
    return entry


def fetch_uniprot(pick: UniProtPick, download_dir: Path) -> UniProtEntry:
    entry = load_unisave(pick.accession, pick.entry_version, download_dir)
    problems = []
    if entry.accession != pick.accession:
        problems.append(f"primary accession {entry.accession}")
    if not entry.reviewed:
        problems.append("not a reviewed (Swiss-Prot) entry")
    if not is_fungal(entry.lineage):
        problems.append(f"lineage {entry.lineage!r} is not fungal")
    missing = check_evidence(entry, pick.evidence)
    if missing:
        problems.append("missing evidence " + ", ".join(missing))
    key = sequence_key(entry.sequence)
    if key != pick.seq_key:
        problems.append(f"sequence key {key}, pinned {pick.seq_key}")
    if problems:
        raise SystemExit(f"UniProt {pick.accession} v{pick.entry_version} ({pick.name}): " + "; ".join(problems))
    return entry


@dataclass(frozen=True)
class UniProtLabel:
    """One Swiss-Prot protein whose experimentally shown function gives it a role: pinned by accession and entry
    version, with the sentence of its FUNCTION comment the role rests on and a short ``basis`` naming why that role."""

    role: str
    accession: str
    entry_version: int
    seq_key: str
    basis: str
    sentence: str


def read_uniprot_labels(path: Path = LABELS_FILE) -> list[UniProtLabel]:
    """The pins of ``uniprot_labels.tsv``, checked for shape (the entries are checked against UniSave by the build)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if tuple(lines[0].split("\t")) != LABEL_COLUMNS:
        raise SystemExit(f"{path} does not have the columns {', '.join(LABEL_COLUMNS)}")
    labels = []
    for number, line in enumerate(lines[1:], start=2):
        fields = line.split("\t")
        if len(fields) != len(LABEL_COLUMNS):
            raise SystemExit(f"{path}:{number}: {len(fields)} fields, expected {len(LABEL_COLUMNS)}")
        role, accession, version, seq_key, basis, sentence = fields
        if role not in LABEL_ROLES:
            raise SystemExit(f"{path}:{number}: {role!r} is not one of the roles {', '.join(LABEL_ROLES)}")
        if not re.fullmatch(r"[0-9a-f]{64}", seq_key) or not version.isdigit() or not basis.startswith("uniprot:"):
            raise SystemExit(f"{path}:{number}: a malformed sequence key, entry version or basis")
        labels.append(UniProtLabel(role, accession, int(version), seq_key, basis, sentence))
    if len({label.accession for label in labels}) != len(labels) or len({label.seq_key for label in labels}) != len(labels):
        raise SystemExit(f"{path}: a protein is pinned twice")
    return labels


def fetch_label(label: UniProtLabel, download_dir: Path) -> tuple[UniProtEntry, list[str], list[str]]:
    """The entry of a label at its pinned version, checked: reviewed, fungal, the pinned sequence, and the pinned
    sentence in a FUNCTION statement tagged ECO:0000269. Returns the entry, the statement's evidence codes and its
    experimental references."""
    entry = load_unisave(label.accession, label.entry_version, download_dir)
    problems = []
    if entry.accession != label.accession:
        problems.append(f"primary accession {entry.accession}")
    if not entry.reviewed:
        problems.append("not a reviewed (Swiss-Prot) entry")
    if not is_fungal(entry.lineage):
        problems.append(f"lineage {entry.lineage!r} is not fungal")
    key = sequence_key(entry.sequence)
    if key != label.seq_key:
        problems.append(f"sequence key {key}, pinned {label.seq_key}")
    evidence = sentence_evidence(entry, label.sentence)
    if evidence is None:
        problems.append("the pinned sentence is in no FUNCTION statement")
    elif EXPERIMENTAL_ECO not in evidence[0]:
        problems.append(f"the sentence's evidence is {', '.join(evidence[0])}, without {EXPERIMENTAL_ECO}")
    elif not evidence[1]:
        problems.append(f"the sentence rests on {EXPERIMENTAL_ECO} through no reference of its own (it cites none tagged so)")
    if "by similarity" in label.sentence.lower():
        problems.append("the sentence says it rests on similarity")
    if problems:
        raise SystemExit(f"UniProt {label.accession} v{label.entry_version} ({label.role}): " + "; ".join(problems))
    assert evidence is not None
    return entry, evidence[0], evidence[1]


@dataclass(frozen=True)
class LiteratureLabel:
    """One protein whose function a paper shows by experiment and that Swiss-Prot does not hold: pinned by the GenBank
    protein accession its authors deposited (with its version) and its sequence key, with the paper and the sentence of
    the paper the role rests on. ``basis`` names why that role and what kind of experiment it is (``literature:<basis>``)."""

    role: str
    accession: str
    seq_key: str
    basis: str
    gene: str
    organism: str
    nucleotide: str
    pmid: str
    doi: str
    sentence: str


def read_literature_labels(path: Path = LITERATURE_FILE) -> list[LiteratureLabel]:
    """The pins of ``literature_labels.tsv``, checked for shape (the proteins are checked against NCBI by the build)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if tuple(lines[0].split("\t")) != LITERATURE_COLUMNS:
        raise SystemExit(f"{path} does not have the columns {', '.join(LITERATURE_COLUMNS)}")
    labels = []
    for number, line in enumerate(lines[1:], start=2):
        fields = line.split("\t")
        if len(fields) != len(LITERATURE_COLUMNS):
            raise SystemExit(f"{path}:{number}: {len(fields)} fields, expected {len(LITERATURE_COLUMNS)}")
        label = LiteratureLabel(*fields)
        if label.role not in LABEL_ROLES:
            raise SystemExit(f"{path}:{number}: {label.role!r} is not one of the roles {', '.join(LABEL_ROLES)}")
        if not re.fullmatch(r"[0-9a-f]{64}", label.seq_key) or not _GENBANK_PROTEIN.fullmatch(label.accession) or not label.basis.startswith("literature:"):
            raise SystemExit(f"{path}:{number}: a malformed sequence key, protein accession (it carries its version) or basis")
        if not label.pmid.isdigit() or not label.doi.startswith("10.") or not (label.gene and label.organism and label.nucleotide and label.sentence):
            raise SystemExit(f"{path}:{number}: a label names its gene, organism, nucleotide record, PubMed id, DOI and sentence")
        labels.append(label)
    if len({label.accession for label in labels}) != len(labels) or len({label.seq_key for label in labels}) != len(labels):
        raise SystemExit(f"{path}: a protein is pinned twice")
    return labels


def parse_ncbi_fasta(text: str) -> tuple[str, str, str, str]:
    """``(accession, title, organism, sequence)`` of a one-record protein FASTA as NCBI writes it (``>ACC.V title [Organism]``)."""
    lines = text.strip().splitlines()
    match = re.fullmatch(r">(\S+) (.+) \[([^\[\]]+)\]", lines[0]) if lines else None
    if match is None or sum(1 for line in lines if line.startswith(">")) != 1:
        raise ValueError("not one protein record with a title and an organism")
    return match.group(1), match.group(2), match.group(3), "".join(line.strip() for line in lines[1:])


def fetch_literature_label(label: LiteratureLabel, download_dir: Path) -> tuple[str, str]:
    """The title and the sequence of a literature label's protein, from NCBI (downloaded once into ``download_dir``),
    checked: the pinned accession and version, the pinned organism and the pinned sequence key."""
    cache = download_dir / "ncbi" / f"{label.accession}.fasta"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        url = NCBI_PROTEIN_URL.format(accession=urllib.parse.quote(label.accession))
        print(f"downloading {url}", file=sys.stderr)
        cache.write_bytes(_get(url))
    try:
        accession, title, organism, sequence = parse_ncbi_fasta(cache.read_text(encoding="utf-8"))
    except ValueError as error:
        raise SystemExit(f"GenBank {label.accession}: {cache} is {error}; delete it to download again") from error
    problems = []
    if accession != label.accession:
        problems.append(f"the record is {accession}")
    if organism != label.organism:
        problems.append(f"organism {organism!r}, pinned {label.organism!r}")
    key = sequence_key(sequence)
    if key != label.seq_key:
        problems.append(f"sequence key {key}, pinned {label.seq_key}")
    if problems:
        raise SystemExit(f"GenBank {label.accession} ({label.role}): " + "; ".join(problems))
    return title, sequence


def requery_labels(labels: Sequence[UniProtLabel]) -> None:
    """Re-run the candidate queries of each role today and print how many of the role's pinned proteins each returns."""
    for role, queries in LABEL_QUERIES.items():
        pinned = {label.accession for label in labels if label.role == role}
        for query in queries:
            url = UNIPROT_SEARCH_URL + "?" + urllib.parse.urlencode(
                {"query": query, "fields": "accession", "format": "tsv", "size": "500"}
            )
            found = {row.split("\t")[0] for row in _get(url).decode("utf-8").splitlines()[1:] if row.strip()}
            print(f"{role}: {len(found)} entries; {len(pinned & found)} of the {len(pinned)} pinned proteins: {query}")


def requery(picks: Sequence[UniProtPick]) -> None:
    """Re-run each pick's queries today and print what the rule picks now, next to the pin."""
    for pick in picks:
        for query in pick.queries:
            url = UNIPROT_SEARCH_URL + "?" + urllib.parse.urlencode(
                {"query": query, "fields": "accession,version", "format": "tsv", "size": "50"}
            )
            rows = _get(url).decode("utf-8").splitlines()[1:]
            found = sorted((row.split("\t")[0], int(row.split("\t")[1])) for row in rows if row.strip())
            if found:
                taken = found if pick.take == "all" else found[:1]
                print(f"{pick.name}: {query} -> {found}; the rule takes {taken}; pinned {pick.accession} "
                      f"v{pick.entry_version}")
                break
        else:
            print(f"{pick.name}: no query returns an entry today; pinned {pick.accession} v{pick.entry_version}")


# --------------------------------------------------------------------------------------------------------------------
# Building


def _clean(value: object) -> str:
    return re.sub(r"\s+", " ", str(value if value is not None else "")).strip()


def write_tsv(path: Path, columns: Sequence[str], rows: Iterable[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["\t".join(columns)]
    lines += ["\t".join(_clean(row.get(column, "")) for column in columns) for row in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def select_entries(summaries: dict[str, dict]) -> tuple[dict[str, tuple[str, str]], dict[str, str | None], list[dict]]:
    """The MIBiG entries the gold set reads: ``accession -> (tier, card compound)``, the entry chosen for each card
    compound (None: no active fungal entry), and the rows of ``gold/selection.tsv``."""
    chosen: dict[str, tuple[str, str]] = {}
    card_choice: dict[str, str | None] = {}
    rows: list[dict] = []
    for compound in CARD_COMPOUNDS:
        pattern = re.compile(compound.pattern, re.IGNORECASE)
        candidates = sorted(
            (s for s in summaries.values() if any(pattern.search(name) for name in s["compounds"])),
            key=lambda s: s["accession"],
        )
        pick = choose_entry(candidates)
        card_choice[compound.label] = pick["accession"] if pick else None
        if pick:
            chosen[pick["accession"]] = (TIER_CARD, compound.label)
        else:
            found = f"{len(candidates)} entries match, none active and fungal" if candidates else "no entry matches"
            rows.append({"tier": TIER_CARD, "card_compound": compound.label, "chosen": "no",
                         "reason": f"no pick in MIBiG {MIBIG_RELEASE}: {found} /{compound.pattern}/i"})
        for candidate in candidates:
            picked = pick is not None and candidate["accession"] == pick["accession"]
            if picked:
                reason = "the card's rule: most gene annotations, then labelled genes, complete, proteins, accession"
            elif candidate["status"] != "active":
                reason = f"status {candidate['status']} (only active entries are used)"
            elif not candidate["fungal"]:
                reason = "lineage not fungal" if candidate["lineage_known"] else "no GenBank record to read a lineage"
            else:
                reason = "another candidate ranks first by the card's rule"
            rows.append(_selection_row(TIER_CARD, compound.label, candidate, picked, reason))
    for summary in sorted(summaries.values(), key=lambda s: s["accession"]):
        if summary["accession"] in chosen or summary["status"] != "active" or not summary["fungal"]:
            continue
        if summary["labelled_genes"]:
            chosen[summary["accession"]] = (TIER_EXTENSION, "")
            rows.append(_selection_row(
                TIER_EXTENSION, "", summary, True,
                "active fungal entry whose genes carry MIBiG functions (beyond the card's compounds; for review)"))
    return chosen, card_choice, rows


def label_genes(
    chosen: dict[str, tuple[str, str]],
    entries: dict[str, dict],
    summaries: dict[str, dict],
    proteins: dict[str, list[MibigProtein]],
    corrections: dict[tuple[str, str], LabelCorrection] | None = None,
) -> tuple[list[dict], list[dict]]:
    """The positive rows of the gold table (one per labelled gene of the chosen entries) and their review rows.

    ``corrections`` (``read_label_corrections``) replace the role of the genes they name; one that matches no labelled
    gene stops the build."""
    corrections = corrections or {}
    applied: set[tuple[str, str]] = set()
    gold_rows: list[dict] = []
    review_rows: list[dict] = []
    for accession in sorted(chosen):
        tier, card_label = chosen[accession]
        summary = summaries[accession]
        for annotation in (entries[accession].get("genes") or {}).get("annotations") or []:
            functions = annotation.get("functions") or []
            if not functions:
                continue
            gene_id = annotation["id"]
            gene = annotation.get("name") or gene_id
            pairs = [
                (f["function"]["name"], f["function"].get("details", "")) if isinstance(f["function"], dict)
                else (str(f["function"]), "")
                for f in functions
            ]
            categories = sorted({category for category, _ in pairs})
            evidence = sorted({e.get("method", "") for f in functions for e in f.get("evidence") or [] if e})
            role, rule, why_none = role_for_functions(pairs)
            protein, why_no_protein = match_protein(gene_id, proteins.get(accession, []))
            key, why_no_key = "", ""
            if protein is not None:
                try:
                    key = sequence_key(protein.translation)
                except NoUsableTranslation as error:
                    why_no_key = str(error)
            identity = {"mibig_accession": accession, "gene": gene,
                        "protein_accession": protein.protein_id if protein else "", "seq_key": key}
            reason = why_none or why_no_protein or why_no_key
            if reason:
                review_rows.append({**identity, "kind": "left_out_gene",
                                    "detail": f"{reason} (categories: {', '.join(categories)})"})
                continue
            assert protein is not None and role is not None
            correction = corrections.get((accession, gene_id))
            mibig_role = role
            if correction is not None:
                role, rule = corrected_label(correction, gene, categories, rule)
                applied.add((accession, gene_id))
            product = annotation.get("product") or protein.product
            gold_rows.append({
                **identity,
                "compound": summary["compounds"][0] if summary["compounds"] else "",
                "expected_role": role,
                "curation_status": CURATION_AUTO,
                "control": "positive",
                "selection": f"{TIER_CARD}:{card_label}" if tier == TIER_CARD else TIER_EXTENSION,
                "mibig_entry_version": summary["version"],
                "mibig_gene_id": gene_id,
                "label_source": SOURCE_MIBIG,
                "mibig_functions": ";".join(categories),
                "mibig_function_details": ";".join(sorted({d for _, d in pairs if d})),
                "mibig_evidence": ";".join(evidence),
                "role_rule": rule,
                "organism": summary["organism"],
                "length": len(normalize_translation(protein.translation)),
                "product": product,
                "_sequence": normalize_translation(protein.translation),
            })
            if correction is not None:
                review_rows.append({**identity, "kind": "label_corrected",
                                    "detail": f"MIBiG's category {'; '.join(categories)} gives {mibig_role}; the label is "
                                              f"{role} ({correction.basis}): {correction.reason}",
                                    "disposition": DISPOSITION_LABEL_CORRECTED})
            if not evidence:
                review_rows.append({**identity, "kind": "no_evidence_recorded",
                                    "detail": "MIBiG records the function with an empty evidence list",
                                    "disposition": DISPOSITION_LABEL_CORRECTED if correction else DISPOSITION_LABEL_KEPT})
            hint = review_hint(product, role)
            if hint:
                review_rows.append({**identity, "kind": "review_note",
                                    "detail": f"funsuite-heuristic:gold-review-note: {hint} (product: {product})",
                                    "disposition": DISPOSITION_LABEL_CORRECTED if correction else DISPOSITION_LABEL_KEPT})
    unused = sorted(set(corrections) - applied)
    if unused:
        raise SystemExit("label_corrections.tsv names no labelled gene of the chosen entries: "
                         + ", ".join(f"{accession} {gene_id}" for accession, gene_id in unused))
    return gold_rows, review_rows


def uniprot_rows(download_dir: Path) -> list[dict]:
    """The negative controls and class exemplars, each fetched at its pinned entry version and checked."""
    rows = []
    for control, picks in (("negative", NEGATIVE_CONTROLS), ("class_exemplar", CLASS_EXEMPLARS)):
        for pick in picks:
            entry = fetch_uniprot(pick, download_dir)
            rows.append({
                "gene": entry.gene or pick.accession,
                "protein_accession": entry.accession,
                "seq_key": pick.seq_key,
                "expected_role": "",
                "curation_status": CURATION_AUTO,
                "control": control,
                "selection": f"uniprot_{control}:{pick.name}",
                "role_rule": NEGATIVE_CONTROL_RULE if control == "negative" else "",
                "uniprot_accession": entry.accession,
                "uniprot_entry_version": entry.entry_version,
                "organism": entry.organism,
                "length": len(entry.sequence),
                "product": entry.name,
                "_sequence": entry.sequence,
                "_pick": pick.name,
            })
    return rows


def uniprot_label_rows(download_dir: Path) -> list[dict]:
    """The positive rows of the Swiss-Prot labels, each fetched at its pinned entry version and checked."""
    rows = []
    for label in sorted(read_uniprot_labels(), key=lambda item: (item.role, item.accession)):
        entry, codes, references = fetch_label(label, download_dir)
        rows.append({
            "gene": entry.gene or label.accession,
            "protein_accession": label.accession,
            "seq_key": label.seq_key,
            "expected_role": label.role,
            "curation_status": CURATION_AUTO,
            "control": "positive",
            "selection": f"uniprot_label:{label.role}",
            "role_rule": label.basis,
            "uniprot_accession": label.accession,
            "uniprot_entry_version": label.entry_version,
            "organism": entry.organism,
            "length": len(entry.sequence),
            "product": entry.name,
            "label_source": SOURCE_UNIPROT,
            "evidence_code": ";".join(codes),
            "evidence_references": ";".join(references),
            "evidence_sentence": label.sentence,
            "_sequence": entry.sequence,
        })
    return rows


def literature_label_rows(download_dir: Path) -> list[dict]:
    """The positive rows of the literature labels, each fetched from NCBI by its pinned accession and checked."""
    rows = []
    for label in sorted(read_literature_labels(), key=lambda item: (item.role, item.accession)):
        title, sequence = fetch_literature_label(label, download_dir)
        rows.append({
            "gene": label.gene,
            "protein_accession": label.accession,
            "seq_key": label.seq_key,
            "expected_role": label.role,
            "curation_status": CURATION_AUTO,
            "control": "positive",
            "selection": f"literature_label:{label.role}",
            "role_rule": label.basis,
            "organism": label.organism,
            "length": len(sequence),
            "product": title,
            "label_source": SOURCE_LITERATURE,
            "evidence_references": f"PubMed:{label.pmid};doi:{label.doi};GenBank:{label.nucleotide}",
            "evidence_sentence": label.sentence,
            "_sequence": sequence,
        })
    return rows


def check_label_collisions(labels: Sequence[dict], others: Sequence[dict]) -> None:
    """A Swiss-Prot or literature label must be a protein no other row of the gold table already is (same sequence or
    accession), another label included."""
    seen: dict[str, str] = {}
    for row in others:
        seen[row["seq_key"]] = f"{row['control']} {row['gene']}"
        if row.get("uniprot_accession"):
            seen[row["uniprot_accession"]] = f"{row['control']} {row['gene']}"
    for row in labels:
        accession = row.get("uniprot_accession") or row["protein_accession"]
        for key in (row["seq_key"], accession):
            if key in seen:
                raise SystemExit(f"label {accession} ({row['expected_role']}) is already a row: {seen[key]}")
        seen[row["seq_key"]] = seen[accession] = f"label {row['gene']}"


def conflicts(positives: Sequence[dict], others: Sequence[dict]) -> list[dict]:
    """Review rows for one protein (sequence key) with two expected roles, and for a control that is also labelled."""
    roles_by_key: dict[str, set[str]] = defaultdict(set)
    for row in positives:
        roles_by_key[row["seq_key"]].add(row["expected_role"])
    rows = []
    for row in positives:
        roles = roles_by_key[row["seq_key"]]
        if len(roles) > 1:
            rows.append({"kind": "conflict", "mibig_accession": row["mibig_accession"], "gene": row["gene"],
                         "protein_accession": row["protein_accession"], "seq_key": row["seq_key"],
                         "detail": "one protein, two expected roles: " + ", ".join(sorted(roles))})
    for row in others:
        if row["seq_key"] in roles_by_key:
            rows.append({"kind": "conflict", "gene": row["gene"], "protein_accession": row["protein_accession"],
                         "seq_key": row["seq_key"], "detail": f"a {row['control']} protein is also a labelled gene"})
    return rows


def tiny_set(positives: Sequence[dict], others: Sequence[dict]) -> list[ProteinInput]:
    """The proteins of ``tiny.faa`` (one per class of ``TINY``); marks each one's gold row with its ``tiny_class``."""
    by_pick = {row["_pick"]: row for row in others}
    tiny: list[ProteinInput] = []
    for pick in TINY:
        if pick.source == "mibig":
            matches = [row for row in positives
                       if row["mibig_accession"] == pick.mibig_accession and row["protein_accession"] == pick.protein]
            if len(matches) != 1:
                raise SystemExit(f"tiny {pick.tiny_class}: {pick.mibig_accession} {pick.protein} is not one gold row")
            row = matches[0]
            if not re.search(pick.evidence, row["product"]):
                raise SystemExit(f"tiny {pick.tiny_class}: product {row['product']!r} does not match /{pick.evidence}/")
        else:
            row = by_pick[pick.protein]
        if row.get("tiny_class"):
            raise SystemExit(f"tiny {pick.tiny_class}: the protein already stands for {row['tiny_class']}")
        row["tiny_class"] = pick.tiny_class
        tiny.append(ProteinInput(seq_key=row["seq_key"], translation=row["_sequence"], locus_tags=()))
    if len({protein.seq_key for protein in tiny}) != len(tiny):
        raise SystemExit("tiny.faa: one protein stands for two classes")
    return tiny


def leakage_rows(rows: Sequence[dict]) -> list[dict]:
    """One row per protein of the gold table (spec §5 rule 5)."""
    leakage = {}
    for row in rows:
        leakage[(row["seq_key"], row["protein_accession"])] = {
            "seq_key": row["seq_key"],
            "protein_accession": row["protein_accession"],
            "uniprot_accession": row.get("uniprot_accession", ""),
            "mibig_accession": row.get("mibig_accession", ""),
            "control": row["control"],
            "source": "uniprot" if row.get("uniprot_accession") else "genbank" if row.get("label_source") == SOURCE_LITERATURE else f"mibig-{MIBIG_RELEASE}",
        }
    return [leakage[key] for key in sorted(leakage)]


def build(download_dir: Path, out_dir: Path) -> dict:
    json_path, gbk_path, fasta_path = (fetch_pinned(pinned, download_dir) for pinned in MIBIG_FILES)
    entries = read_mibig_json(json_path)
    lineages = read_mibig_lineages(gbk_path)
    proteins = read_mibig_proteins(fasta_path)
    summaries = {accession: entry_summary(entry, lineages, proteins) for accession, entry in entries.items()}

    chosen, card_choice, selection = select_entries(summaries)
    positives, review = label_genes(chosen, entries, summaries, proteins, read_label_corrections())
    positives.sort(key=lambda row: (row["mibig_accession"], row["mibig_gene_id"]))
    others = uniprot_rows(download_dir)
    labels = [*uniprot_label_rows(download_dir), *literature_label_rows(download_dir)]
    check_label_collisions(labels, [*positives, *others])
    review += conflicts(positives, others)
    review += apply_reading([*positives, *labels, *others], read_label_reading())
    tiny = tiny_set(positives, others)
    rows = [*positives, *labels, *others]

    gold_dir = out_dir / "gold"
    write_tsv(gold_dir / "gold_expected.tsv", GOLD_COLUMNS, rows)
    write_tsv(gold_dir / "leakage.tsv", LEAKAGE_COLUMNS, leakage_rows(rows))
    write_tsv(gold_dir / "selection.tsv", SELECTION_COLUMNS, selection)
    write_tsv(gold_dir / "review.tsv", REVIEW_COLUMNS,
              sorted(review, key=lambda row: (row["kind"], row.get("mibig_accession", ""), row["gene"])))
    (out_dir / "tiny.faa").write_text(proteins_fasta(tiny), encoding="utf-8")
    summary = summarize(rows, card_choice, review, len(tiny))
    (gold_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


def _selection_row(tier: str, card_label: str, summary: dict, picked: bool, reason: str) -> dict:
    return {
        "tier": tier,
        "card_compound": card_label,
        "mibig_accession": summary["accession"],
        "status": summary["status"],
        "fungal": "yes" if summary["fungal"] else ("no" if summary["lineage_known"] else "unknown"),
        "compounds": "; ".join(summary["compounds"]),
        "organism": summary["organism"],
        "completeness": summary["completeness"],
        "gene_annotations": summary["gene_annotations"],
        "labelled_genes": summary["labelled_genes"],
        "proteins": summary["proteins"],
        "chosen": "yes" if picked else "no",
        "reason": reason,
    }


def summarize(rows: Sequence[dict], card_choice: dict, review_rows: Sequence[dict], tiny_count: int) -> dict:
    """The counts of the gold table (``tests/test_annotation_fixtures.py`` recomputes them from the TSV)."""
    positives = [row for row in rows if row["control"] == "positive"]
    from_mibig = [row for row in positives if row["label_source"] == SOURCE_MIBIG]
    evidence = Counter(method for row in from_mibig for method in row["mibig_evidence"].split(";") if method)
    evidence[NO_EVIDENCE] = sum(1 for row in from_mibig if not row["mibig_evidence"])
    return {
        "mibig": {
            "release": MIBIG_RELEASE,
            "release_date": MIBIG_RELEASE_DATE,
            "zenodo_record": MIBIG_ZENODO_RECORD,
            "zenodo_version": MIBIG_ZENODO_VERSION,
            "doi": MIBIG_DOI,
            "files": {pinned.name: pinned.sha256 for pinned in MIBIG_FILES},
        },
        "uniprot_entries": {row["uniprot_accession"]: int(row["uniprot_entry_version"])
                            for row in rows if row.get("uniprot_accession")},
        "literature_proteins": {row["protein_accession"]: row["evidence_references"]
                                for row in rows if row.get("label_source") == SOURCE_LITERATURE},
        "card_compounds": card_choice,
        "rows": len(rows),
        "by_control": dict(sorted(Counter(row["control"] for row in rows).items())),
        "by_curation_status": dict(sorted(Counter(row["curation_status"] for row in rows).items())),
        "positives_by_role": dict(sorted(Counter(row["expected_role"] for row in positives).items())),
        "positives_by_source": dict(sorted(Counter(row["label_source"] for row in positives).items())),
        "positives_by_evidence": dict(sorted(evidence.items())),
        "positives_by_tier": dict(sorted(Counter(row["selection"].split(":")[0] for row in positives).items())),
        "positive_entries": len({row["mibig_accession"] for row in from_mibig}),
        "review": dict(sorted(Counter(row["kind"] for row in review_rows).items())),
        "tiny_proteins": tiny_count,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--download-dir", type=Path, required=True,
                        help="where the pinned files are downloaded (reused when present and checksums match)")
    parser.add_argument("--out", type=Path, default=HERE, help="output directory (default: next to this script)")
    parser.add_argument("--requery", action="store_true",
                        help="re-run the UniProt queries today and print what they pick next to the pins; write nothing")
    args = parser.parse_args(argv)
    if args.requery:
        requery([*NEGATIVE_CONTROLS, *CLASS_EXEMPLARS])
        requery_labels(read_uniprot_labels())
        return 0
    args.download_dir.mkdir(parents=True, exist_ok=True)
    summary = build(args.download_dir, args.out)
    print(json.dumps({k: v for k, v in summary.items() if k not in ("mibig", "uniprot_entries", "literature_proteins")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
