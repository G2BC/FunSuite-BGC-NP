"""Build the transcription-factor resources of BGC Annotate (T276) from the PI's list. A maintainer script: nothing
imports it and no run reads anything it reads; ``funsuite`` never runs it.

Usage (from the repository root, with the funsuite package importable and the network reachable)::

    python src/funsuite_bgc_np/resources/tf/build_tf_resources.py \
        --pack <the PI's pack>/resources/tf [--interproscan <InterProScan 6 install>] [--cache <dir>] \
        [--shelest-xml <Europe PMC full text of PMC5415576>] [--interpro-tree <ParentChildTreeFile.txt>] \
        [--reuse-known-regulators]

It reads, and never changes:

* the PI's list (``tf_domains.tsv`` of the pack, 189 accessions with the proposed roles, and the workbook
  ``TFs_user_list_20260928.xlsx`` it was made from, kept beside the outputs);
* the InterPro and Pfam releases of the installed InterProScan (``data/interpro/<release>/entries.json``,
  ``data/pfam/<release>/pfam_a.dat``; default: ``interproscan.interproscan_dir()``), the releases the genome-wide run
  of BGC Mining reads, and, for the 18 entries and signatures :data:`SIGNATURE_ADDITIONS` adds (card T779), the CDD and
  PANTHER releases of the same install (``funsuite_install.json``, ``data/cdd/<release>/``, ``data/panther/<release>/``);
* InterPro's own hierarchy of the same release (``ParentChildTreeFile.txt`` of the release directory, pinned by size and
  sha256 in :data:`INTERPRO_TREE_PINS`; ``--interpro-tree`` names a copy, else it is fetched once into ``--cache``), for the
  subfamilies of the valid entries that stand for the workbook's obsolete accessions (card T816): the install's
  ``entries.json`` holds no hierarchy;
* UniProtKB (REST search and UniSave, pinned entry versions) for the known regulators;
* optionally, the full text of Shelest 2017 (Europe PMC, PMC5415576), to compare the list with its Table 1.

It writes, beside itself, ``tf_domains.tsv`` (the list with its validation columns and the confirmed roles),
``te_domains.tsv`` (the transposable-element Pfam families of the recorded query) and ``known_regulators.tsv`` (the
pinned UniProtKB entries of the known regulators), and ``docs/tf_list_validation.md``. The same inputs give the same
bytes; the UniProt answers are cached under ``--cache`` (a re-run reads the cache: delete it to query again). UniProt
moves on (entry versions rise), so a build from a fresh cache rewrites ``known_regulators.tsv`` with newer versions than
the committed ones: ``--reuse-known-regulators`` reads the committed file instead of asking UniProt, leaves it untouched
and builds the document from it, which is what a change of the domain list alone needs.

Six things in the output are the user's decisions, not the sources' (card T331, board decision 42, 2026-10-21; card
T401, board decision 48, 2026-10-22; card T779, the user, 2026-11-11; card T816, the user, 2026-11-20): the source ``PI`` of IPR012340
(:data:`PI_OWN_ADDITIONS`), the one known regulator the selection rule does not keep and the decision adds
(:data:`REGULATOR_ADDITIONS`: LovE, Q9Y7D3), the ``curation_status`` of the three tables (:data:`TE_STATUS`,
:data:`RULE_REGULATOR_STATUS`), the CDD, PANTHER and InterPro entries and signatures that join the list after the workbook
(:data:`SIGNATURE_ADDITIONS`: the four of T778 question 4, the twelve whole-protein TF families and the two DNA-binding
homologous superfamilies the user took from ``mine_tf_candidates.py``'s proposals), the resolution of the six accessions of the
workbook that InterPro no longer holds (:func:`resolve_obsolete`: each row is named by the valid entry, which also matches
through its subfamilies; "IPR007087 is obsolete, IPR013087 is valid with the subfamilies") and the wording of the document that
records them. Everything else the card asked about stays as the build made it.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import urllib.parse
import urllib.request
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from funsuite_bgc_np.annotation_contract import sequence_key
from funsuite_bgc_np.bgc_annotate.tf import (
    CONDITIONAL,
    CURRENT_STATUS,
    DBD,
    ROLES,
    TE_DOMAIN_COLUMNS,
    TF_DOMAIN_COLUMNS,
    read_workbook,
    tf_families,
)
from funsuite_bgc_np.interproscan import INTERPRO_DATA_VERSION, interproscan_dir
from funsuite_bgc_np.tf_known_regulators import KNOWN_REGULATOR_COLUMNS

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[3]
VALIDATION_DOC = REPOSITORY / "docs" / "tf_list_validation.md"
WORKBOOK = "TFs_user_list_20260928.xlsx"
PACK_TSV = "tf_domains.tsv"
PFAM_RELEASE = "38.2"
#: Decision 39 (2026-10-19): the PI's proposed roles are confirmed as proposed.
CONFIRMED = "confirmed"
CONFIRMED_BY = "board decision 39, the user's answer of 2026-10-19"
#: Decision 42 (the user, 2026-10-21): the six recommendations of card T331 are accepted (the sheet's answer A) instead of
#: waiting for the PI; decision 43 (the user, the same night) settled the sixth (the BGC-gene counts are enough).
DECISION_42 = "board decision 42"
DECISION_43 = "board decision 43"
#: Decision 48 (the user, 2026-10-22, card T401) settled the points T331 left open. Decision 42 answered question 4 (the TE
#: families) with "stays as the query built it", which stands for the PI's confirmation of ``te_domains.tsv``; the 59
#: known-regulator rows the selection rule chose were never reviewed by a person, so they stay ``auto`` (LovE's row,
#: added by decision 42, is ``confirmed``). It also drops the ``interproscan_run`` counts table, a change of the
#: annotator (``bgc_annotate/tf.py``) and not of these resources.
DECISION_48 = "board decision 48"
#: The ``curation_status`` of ``te_domains.tsv``: confirmed by decision 48 (decision 42 kept the list as its recorded query built it).
TE_STATUS = CONFIRMED
#: The ``curation_status`` of a ``known_regulators.tsv`` row the selection rule chose or left out: ``reviewed``, read gene by
#: gene (the 13 seeds and the entries kept or left out for each). Only a row a decision adds (:data:`REGULATOR_ADDITIONS`) is
#: ``confirmed``. Six included rows are global regulators that act without a DNA-binding domain (laeA and the velvet-complex
#: proteins veA, velB and VEL2): a hit to one gives the role ``regulation`` at E3, never a DNA-binding claim.
RULE_REGULATOR_STATUS = "reviewed"
#: The ``source`` of an entry that is the PI's own addition to the list: not an entry of the paper or the portal the
#: sheet it stands in names. Question 2 of card T331 (IPR012340, "Nucleic acid-binding, OB-fold") is in the workbook's
#: Shelest sheet and not in Shelest 2017's Table 1, nor named in the paper's text: decision 42 keeps it as the PI's own.
PI_SOURCE = "PI"
PI_OWN_ADDITIONS: dict[str, str] = {
    "IPR012340": "in the workbook's Shelest sheet, not in Shelest 2017's Table 1 and not named in the paper's text",
}

#: Card T779 (the user, 2026-11-11, answering card T778 question 4): four member-database signatures that InterPro 110.0
#: integrates in no entry join the list after the workbook (``source`` ``PI``, ``curation_status`` ``confirmed``, this
#: decision as the rationale). They are not rows of the PI's workbook, so :func:`check_workbook` is unchanged and they
#: are appended after its 189 rows. The F-box signature (CDD cd09917) is deliberately not here: the user removed it.
SIGNATURES_DECISION = "the user's decision of 2026-11-11 (card T779, from card T778 question 4)"
#: The same day the user took 14 of the proposals of ``mine_tf_candidates.py`` ("follow all recommendations"): the twelve
#: whole-protein transcription-factor families (group A) and the two DNA-binding homologous superfamilies (group B).
MINED_DECISION = "the user's decision of 2026-11-11 on the mined candidates (card T779, \"follow all recommendations\")"
#: The same day, on the last proposal no group covered (the Pfam family PF08493 and the InterPro entry IPR013700 it is integrated in, the
#: region of AflR beyond its Zn(II)2Cys6 domain): "follow recommendations".
AFLR_DECISION = "the user's decision of 2026-11-11 on the AflR region (card T779, \"follow recommendations\")"
#: The member releases the install must hold (``funsuite_install.json`` ``member_data``, and the directories under ``data/``).
CDD_RELEASE = "3.21"
PANTHER_RELEASE = "19.0"
MEMBER_RELEASES: dict[str, str] = {"CDD": CDD_RELEASE, "PANTHER": PANTHER_RELEASE}
NON_DBD_FLAG = "tf_specific_non_dbd"
SUPERFAMILY_FLAG = "superfamily_suspected"
#: Where the addition comes from, for the document: the four of T778 question 4, the mined groups A and B.
ORIGIN_DECIDED, ORIGIN_GROUP_A, ORIGIN_GROUP_B, ORIGIN_AFLR = "T778 question 4", "mined, group A", "mined, group B", "mined, AflR region"
#: Card T817 (the user, 2026-11-20: "add them to the list"): the domains the review of what the list lacks suggested (the reviewed fungal
#: transcription factors of UniProtKB/Swiss-Prot 2026_04 the list did not find, and genes of the kept runs). The MADS-box superfamily
#: IPR036879 the review held back is not among them (it alone would make 113 Starship genes regulators).
REVIEW_DECISION = "the user's decision of 2026-11-20 on the review of card T817 (\"add them to the list\")"
ORIGIN_REVIEW_FAMILY, ORIGIN_REVIEW_SUPERFAMILY = "review, domain or family", "review, superfamily"
#: Two whole-protein regulator families added after a check of the literature (the references are in each row's rationale, checked through doi.org
#: on 2026-12-02): the Upc2/Ecm22 sterol regulatory family and the secondary-metabolite biosynthesis regulator family.
FAMILY_REVIEW_DECISION = "a review of two regulator families against the literature (references checked through doi.org on 2026-12-02)"
ORIGIN_FAMILY_REVIEW = "family review"
#: The nine mined candidates that were deferred because they move no gene of the 368-Starship batch (group D) are decided on what they are, not on what they
#: move: each is mapped by InterPro2GO to DNA-binding transcription factor activity, and on every batch gene that carries one the DNA-binding domain the list
#: already holds is there too (the Zn(II)2Cys6, bZIP or copper-fist domain). They take the treatments of groups A and B.
DEFERRED_DECISION = "the decision of 2026-12-08 on the nine deferred candidates (group D): accepted with the treatments of groups A and B"
ORIGIN_GROUP_D = "mined, group D"


@dataclass(frozen=True)
class SignatureAddition:
    """A CDD, PANTHER or InterPro entry or signature that joins the list by a decision: its role and flags, and the words of its
    rationale."""

    accession: str
    db: str
    role: str
    flags: tuple[str, ...]
    #: What it is and which entry of the workbook's list it is treated like (one line, no tab).
    rationale: str
    #: The decision that adds it (:data:`SIGNATURES_DECISION` or :data:`MINED_DECISION`) and where it comes from.
    decision: str = SIGNATURES_DECISION
    origin: str = ORIGIN_DECIDED
    #: The InterPro entry a member signature is integrated in in InterPro 110.0 (checked), empty for one that is in no entry.
    integrated_in: str = ""


SIGNATURE_ADDITIONS: tuple[SignatureAddition, ...] = (
    SignatureAddition(
        "cd14688",
        "CDD",
        DBD,
        (),
        "bZIP DNA-binding and dimerization domain of the YAP (AP-1-like) proteins; counts as TF evidence like IPR004827 / PF00170",
    ),
    SignatureAddition(
        "cd14686",
        "CDD",
        DBD,
        (),
        "bZIP DNA-binding and dimerization domain of the bZIP transcription factors; counts as TF evidence like IPR004827 / PF00170",
    ),
    SignatureAddition(
        "cd12148",
        "CDD",
        DBD,
        (NON_DBD_FLAG,),
        "Fungal-specific TF middle homology region: not DNA-binding but TF-specific; counts as TF evidence like PF04082 / PF11951",
    ),
    SignatureAddition(
        "PTHR47785",
        "PANTHER",
        DBD,
        (NON_DBD_FLAG,),
        "Zn(II)2Cys6 transcription factor family, a whole-protein family assignment that finds no DNA-binding domain: "
        "TF-specific, not DNA-binding; counts as TF evidence like PF04082 / PF11951",
    ),
    # Group A (the user, 2026-11-11, on the mined candidates): whole-protein transcription-factor families, treated like PTHR47785.
    *(
        SignatureAddition(
            accession,
            db,
            DBD,
            (NON_DBD_FLAG,),
            f"{what}, a whole-protein family assignment that finds no DNA-binding domain: TF-specific, not DNA-binding; "
            "counts as TF evidence like PTHR47785",
            MINED_DECISION,
            ORIGIN_GROUP_A,
            integrated_in,
        )
        for accession, db, integrated_in, what in (
            ("IPR051059", "InterPro", "", "Transcription factor verF-like family (Zn(II)2Cys6-type)"),
            ("PTHR40626", "PANTHER", "IPR051059", "Transcription factor verF-like PANTHER family"),
            ("IPR040167", "InterPro", "", "Transcription factor CP2-like family"),
            ("PTHR11037", "PANTHER", "IPR040167", "Transcription factor CP2 PANTHER family"),
            ("IPR039355", "InterPro", "", "GATA transcription factor family"),
            ("PTHR10071", "PANTHER", "IPR039355", "GATA transcription factor PANTHER family"),
            ("IPR050987", "InterPro", "", "ABC-transporter-regulating transcription factor-like family (PDR1-like)"),
            ("PTHR46910", "PANTHER", "IPR050987", "Transcription factor PDR1 PANTHER family"),
            ("PTHR37012", "PANTHER", "", "B-ZIP transcription factor (EUROFUNG)-related PANTHER family"),
            ("PTHR40618", "PANTHER", "", "B-ZIP transcription factor (EUROFUNG)-related PANTHER family"),
            ("PTHR37540", "PANTHER", "", "Transcription factor (ACR-2) PANTHER family"),
            ("PTHR23235", "PANTHER", "", "Kruppel-like transcription factor PANTHER family"),
        )
    ),
    # Group B: DNA-binding homologous superfamilies, treated like the superfamily DNA-binding entries the list holds (decision 61:
    # tf_superfamily_only_counts_as_dbd is true). Their member signatures (SSF57701, G3DSA:4.10.240.10, SSF57959) are integrated in
    # them in InterPro 110.0, so a match carries the entry and they need no row of their own.
    *(
        SignatureAddition(accession, "InterPro", DBD, (SUPERFAMILY_FLAG,), what, MINED_DECISION, ORIGIN_GROUP_B)
        for accession, what in (
            (
                "IPR036864",
                "Zn(2)-C6 fungal-type DNA-binding domain superfamily (SUPERFAMILY SSF57701, Gene3D G3DSA:4.10.240.10): the Zn(II)2Cys6 DNA-binding "
                "fold; counts as TF evidence like the superfamily DNA-binding entries of the list",
            ),
            (
                "IPR046347",
                "Basic-leucine zipper domain superfamily (SUPERFAMILY SSF57959): the bZIP DNA-binding fold; counts as TF evidence like the "
                "superfamily DNA-binding entries of the list",
            ),
        )
    ),
    # The AflR region (the user, 2026-11-11): IPR013700 and the Pfam family PF08493 it integrates, which is not a row of its own (a match
    # carries the entry). InterPro: "This domain is found in the aflatoxin regulatory protein (AflR) and related fungal sequences ... It
    # occurs together with the fungal Zn(2)-Cys(6) binuclear cluster domain": a TF-specific region beyond the DNA-binding domain.
    SignatureAddition(
        "IPR013700",
        "InterPro",
        DBD,
        (NON_DBD_FLAG,),
        "Aflatoxin regulatory protein (AflR) domain (Pfam PF08493), a TF-specific region beyond the Zn(II)2Cys6 DNA-binding domain, not "
        "DNA-binding itself; counts as TF evidence like cd12148 / PF04082",
        AFLR_DECISION,
        ORIGIN_AFLR,
    ),
    # Card T817 (the user, 2026-11-20): a DNA-binding domain entry counts as such (no flag); a whole-protein family entry, or a domain InterPro
    # describes as a regulatory region beyond the DNA-binding one, counts as TF evidence that finds no DNA-binding domain (tf_specific_non_dbd),
    # the treatment of group A; a DNA-binding homologous superfamily is superfamily_suspected, the treatment of group B.
    *(
        SignatureAddition(accession, db, DBD, flags, what, REVIEW_DECISION, ORIGIN_REVIEW_FAMILY)
        for accession, db, flags, what in (
            ("IPR009071", "InterPro", (), "High mobility group box domain (Pfam PF00505, PF09011, PROSITE PS50118, SMART SM00398): the HMG box of the "
             "fungal mating-type and Lsd factors; the list held the two Pfam models alone, which are integrated in it, so they and the entry are one family"),
            ("IPR037525", "InterPro", (), "Velvet domain (Pfam PF11754, PROSITE PS51821) of the fungus-specific velvet regulators (VeA, VelB, VosA): "
             "a DNA-binding domain that coordinates secondary metabolism and development"),
            ("IPR057962", "InterPro", (), "the DNA-binding domain of the yeast SPT23 and MGA2 transcription factors (Pfam PF25603)"),
            ("IPR021740", "InterPro", (NON_DBD_FLAG,), "Velvet factor family (PANTHER PTHR33572), a whole-protein family assignment: TF-specific, counts as TF evidence like PTHR47785"),
            ("IPR018608", "InterPro", (NON_DBD_FLAG,), "Global transcription regulator family, the fungal WOPR factors (Wor1, Gti1, Pac2, Sge1; Pfam PF09729, "
             "PANTHER PTHR28027), a family assignment: counts as TF evidence like PTHR47785"),
            ("IPR014842", "InterPro", (NON_DBD_FLAG,), "Iron-regulated transcriptional activator AFT family (Pfam PF08731), a family assignment: counts as TF evidence like PTHR47785"),
            ("IPR007147", "InterPro", (NON_DBD_FLAG,), "Transcription factor Vhr family (Pfam PF04001), a family assignment: counts as TF evidence like PTHR47785"),
            ("IPR052973", "InterPro", (NON_DBD_FLAG,), "Transcription factor kpeA/SAT20-like family (PANTHER PTHR35392), cluster regulators of secondary "
             "metabolism: counts as TF evidence like PTHR47785"),
            ("IPR060413", "InterPro", (NON_DBD_FLAG,), "the C-terminal domain of the KpeA/SAT20 transcription factors (Pfam PF27566), a TF-specific region "
             "beyond the Zn(II)2Cys6 domain: counts as TF evidence like the AflR region IPR013700"),
            ("IPR053175", "InterPro", (NON_DBD_FLAG,), "Transcription factor DbaG family (PANTHER PTHR38791), cluster co-regulators: counts as TF evidence like PTHR47785"),
            ("IPR053261", "InterPro", (NON_DBD_FLAG,), "Regulatory protein for polyketide-peptide biosynthesis family (PANTHER PTHR41813): counts as TF evidence like PTHR47785"),
            ("PTHR45093", "PANTHER", (NON_DBD_FLAG,), "Transcription activator MSS11 PANTHER family (Flo8, Mss11), which no InterPro entry integrates: counts as TF evidence like PTHR47785"),
        )
    ),
    # Two whole-protein regulator families, treated like group A (a family assignment that finds no DNA-binding domain: TF-specific, not DNA-binding). Each member of the
    # references below is a reviewed fungal transcription factor with experimental evidence; a Starship gene that carries the family and no DNA-binding domain is a call at E3
    # that keeps P12's review flag `tf_without_dbd_check_gene_model`.
    SignatureAddition(
        "IPR053157",
        "InterPro",
        DBD,
        (NON_DBD_FLAG,),
        "Sterol regulatory element-binding protein Upc2/Ecm22 family (PANTHER PTHR47784): the fungus-specific Zn(II)2Cys6 transcription factors Upc2 and Ecm22, which bind the "
        "sterol regulatory element and regulate sterol uptake and ergosterol biosynthesis (Vik and Rine, Molecular and Cellular Biology 2001, doi:10.1128/MCB.21.19.6395-6405.2001); "
        "a whole-protein family assignment that finds no DNA-binding domain: TF-specific, not DNA-binding; counts as TF evidence like PTHR47785",
        FAMILY_REVIEW_DECISION,
        ORIGIN_FAMILY_REVIEW,
    ),
    SignatureAddition(
        "IPR052635",
        "InterPro",
        DBD,
        (NON_DBD_FLAG,),
        "Secondary Metabolite Biosynthesis Regulator family (PANTHER PTHR39607): the cluster-specific transcription factors ZEB2 of zearalenone (Kim et al., Molecular Microbiology 2005, "
        "doi:10.1111/j.1365-2958.2005.04884.x), LcsF of the leucinostatins (Wang et al., PLOS Pathogens 2016, doi:10.1371/journal.ppat.1005685), XanC of xanthocillin and RadR of pestheic acid "
        "are members; a whole-protein family assignment that finds no DNA-binding domain: TF-specific, not DNA-binding; counts as TF evidence like PTHR47785",
        FAMILY_REVIEW_DECISION,
        ORIGIN_FAMILY_REVIEW,
    ),
    *(
        SignatureAddition(accession, "InterPro", DBD, (SUPERFAMILY_FLAG,), what, REVIEW_DECISION, ORIGIN_REVIEW_SUPERFAMILY)
        for accession, what in (
            ("IPR036887", "HTH APSES-type DNA-binding domain superfamily: counts as TF evidence like the superfamily DNA-binding entries of the list"),
            ("IPR013088", "Zinc finger, NHR/GATA-type superfamily: counts as TF evidence like the superfamily DNA-binding entries of the list"),
            ("IPR036910", "High mobility group box domain superfamily: counts as TF evidence like the superfamily DNA-binding entries of the list"),
            ("IPR036638", "Helix-loop-helix DNA-binding domain superfamily: counts as TF evidence like the superfamily DNA-binding entries of the list"),
            ("IPR036236", "Zinc finger C2H2 superfamily: counts as TF evidence like the superfamily DNA-binding entries of the list"),
            ("IPR037141", "NDT80 DNA-binding domain superfamily: counts as TF evidence like the superfamily DNA-binding entries of the list"),
            ("IPR038491", "Velvet domain superfamily: counts as TF evidence like the superfamily DNA-binding entries of the list"),
        )
    ),
    # Group D (2026-12-08): three whole-protein transcription-factor families with their PANTHER member families, the treatment of group A (a PRINTS member,
    # PR00043 of IPR002112, is carried by its entry and has no row: the builder checks CDD and PANTHER members only), and the copper-fist DNA-binding
    # superfamily, the treatment of group B (its members G3DSA:3.90.430.10 and SSF57879 are integrated in it, so a match carries the entry).
    *(
        SignatureAddition(
            accession,
            db,
            DBD,
            (NON_DBD_FLAG,),
            f"{what}, a whole-protein family assignment that finds no DNA-binding domain: TF-specific, not DNA-binding; "
            "counts as TF evidence like PTHR47785",
            DEFERRED_DECISION,
            ORIGIN_GROUP_D,
            integrated_in,
        )
        for accession, db, integrated_in, what in (
            ("IPR050815", "InterPro", "", "Transcription factor, fungi family (Zn(II)2Cys6-type)"),
            ("PTHR47338", "PANTHER", "IPR050815", "Zn(II)2Cys6 transcription factor (EUROFUNG)-related PANTHER family"),
            ("IPR000837", "InterPro", "", "AP-1 transcription factor family (bZIP)"),
            ("PTHR23351", "PANTHER", "IPR000837", "Fos transcription factor-related PANTHER family (bZIP)"),
            ("IPR002112", "InterPro", "", "Transcription factor Jun family (bZIP; PRINTS PR00043)"),
        )
    ),
    SignatureAddition(
        "IPR036395",
        "InterPro",
        DBD,
        (SUPERFAMILY_FLAG,),
        "Copper fist DNA-binding domain superfamily (Gene3D G3DSA:3.90.430.10, SUPERFAMILY SSF57879): the DNA-binding fold of the copper-regulated "
        "transcription factors (Ace1, Amt1, Mac1); counts as TF evidence like the superfamily DNA-binding entries of the list",
        DEFERRED_DECISION,
        ORIGIN_GROUP_D,
    ),
)

# --------------------------------------------------------------------------------------------------------------------
# Deleted InterPro entries: what InterPro itself recorded of each (never from memory)


@dataclass(frozen=True)
class DeletedEntry:
    """An InterPro accession of the list that InterPro 110.0 no longer holds: when it went, its member signatures in its
    last release, and where those were read."""

    accession: str
    removed: str
    former_signatures: tuple[str, ...]
    source: str


INTERPRO_API = "https://www.ebi.ac.uk/interpro/api/entry/interpro/{accession}"
INTERPRO_RELEASES = "https://ftp.ebi.ac.uk/pub/databases/interpro/releases/{release}/{file}"
#: Card T816 (the user, 2026-11-20): "resolve obsolete regulator families and update PI list ... IPR007087 is obsolete,
#: IPR013087 is valid with the subfamilies". A row of the workbook whose accession the release no longer holds is written under
#: the valid accession (``replaces`` keeps the workbook's), which also matches through its subfamilies.
RESOLUTION_DECISION = "the user's decision of 2026-11-20 (card T816)"
#: The user's three answers of the same day (card T816) to what the first build left open.
#: (1) "Should any C2H2 subfamily be taken out?" - "only transcription factors". (2) "Should IPR012294 also match IPR012295 (TBP
#: domain superfamily)?" - "Yes". (3) "Should the same subfamily rule apply to the other 18 list entries that have child entries?" -
#: "yes". So every InterPro entry of the list matches through the entries below it in InterPro's hierarchy, less the ones
#: :data:`SUBFAMILIES_LEFT_OUT` names, and the row of IPR012294 is named by the entry :data:`VALID_ACCESSION_DECISIONS` gives.
SUBFAMILY_DECISION = "the user's answers of 2026-11-20 (card T816): \"yes\" to the subfamilies of every entry, \"only transcription factors\""

#: An obsolete accession whose valid accession a person decided (the rule of :func:`resolve_obsolete` names no InterPro entry for
#: it, or another one): obsolete accession -> (the InterPro entry that names its row, why). The former signatures' homes are
#: still matched through.
VALID_ACCESSION_DECISIONS: dict[str, tuple[str, str]] = {
    "IPR012294": (
        "IPR012295",
        "no InterPro 110.0 entry integrates its one former signature, SUPERFAMILY SSF55945 (TATA-box binding protein-like); IPR012295, "
        "\"TBP domain superfamily\" (CATH-Gene3D G3DSA:3.30.310.10), is the entry of the same fold that a reader of InterPro names, and the "
        "user's answer of 2026-11-20 is \"Yes\" to matching it; SSF55945 is still matched (board decision 42, question 1, kept it alone)",
    ),
}

#: The subfamilies a row does **not** match through, because InterPro's own description of the entry names something that is no
#: transcription factor ("only transcription factors", the user, 2026-11-20). Each reason quotes or paraphrases the entry's
#: description as the InterPro API gave it on 2026-11-20 (`https://www.ebi.ac.uk/interpro/api/entry/interpro/<accession>`). A
#: subfamily below one that is left out is left out with it and listed here too (the build checks it). Only the subfamilies of a
#: `dbd` row were judged: a `coregulator` or `conditional` row never makes a transcription-factor call, so its subfamilies take
#: its role as they are. A subfamily whose description states no function (:data:`SUBFAMILIES_FUNCTION_NOT_STATED`) is kept: it is
#: then what its family is, a zinc finger or a homeodomain of the kind the list counts as DNA-binding.
SUBFAMILIES_LEFT_OUT: dict[str, str] = {
    # below IPR013087, Zinc finger C2H2-type
    "IPR003604": "RNA binding and splicing: \"U1-type zinc finger domains ... present in matrin, U1 small nuclear ribonucleoprotein C and other RNA-binding proteins\"",
    "IPR000690": "RNA binding and splicing: the Matrin/U1-C zinc finger, below IPR003604",
    "IPR013085": "splicing: the zinc finger of the U1 small nuclear ribonucleoprotein C, below IPR000690",
    "IPR022755": "RNA binding: the JAZ \"dsRNA-binding ZF protein\" zinc fingers; its one signature, PF12171, is a row of the list (`conditional`, `rna_binding`) and stays a family of its own",
    "IPR034731": "protein interaction of a cofactor: the fingers of the Friend of GATA (FOG) transcriptional cofactors that \"mediate interactions with GATA N-terminal zinc fingers\", not DNA binding",
    "IPR048414": "an enzyme: the zinc finger of the histone-lysine N-methyltransferase PRDM9",
    "IPR049009": "an enzyme: the zinc finger of protein arginine N-methyltransferase 3",
    "IPR054177": "no eukaryotic protein: \"a group of poorly characterised viral and archaeal proteins\" (protein B-129 of Sulfolobus spindle-shape virus 1)",
    "IPR059042": "a ubiquitin ligase: the zinc finger of the \"E3 ubiquitin-protein ligase ZNF598\", of the ribosome quality control",
    # below IPR011598, Myc-type basic helix-loop-helix (bHLH) domain
    "IPR056193": "a coactivator: the bHLH domain of the nuclear receptor coactivators NCOA1 to NCOA3, which \"bind to nuclear hormone receptors\"",
    "IPR028819": "a coactivator: nuclear receptor coactivator 1 (InterPro2GO: transcription coactivator activity), below IPR056193",
    "IPR028822": "a coactivator: nuclear receptor coactivator 2 (InterPro2GO: transcription coactivator activity), below IPR056193",
    "IPR056194": "a coactivator: nuclear receptor coactivator 3, below IPR056193",
    # below IPR009071, High mobility group box domain (card T817)
    "IPR029215": "no DNA binding: the fifth HMG box of the nucleolar transcription factor UBF, which \"has lost DNA-binding ability\"",
    "IPR047443": "an enzyme: the HMG box of the histone-lysine N-methyltransferase NSD2",
    "IPR048016": "a chromosomal protein: the HMG box of HMGXB4, \"a non-histone chromosomal protein\"",
    "IPR055339": "DNA replication: the HMG box of WDHD1 (AND-1), \"a replication initiation factor\"",
}
#: Subfamilies of a `dbd` row that are kept although InterPro's description states no function of the proteins: nothing says they are
#: not transcription factors, and they are a finger or homeodomain of the family's kind. Listed so that the PI can take one out.
SUBFAMILIES_FUNCTION_NOT_STATED: dict[str, str] = {
    "IPR031514": "\"an aberrant zinc-finger motif of Cx(4)C2H repeated found in a group of largely microsporidia-specific proteins\"",
    "IPR048403": "the zinc fingers of human ZNF512 and related chordate proteins: \"The function of these domains is unknown\"",
    "IPR059009": "\"the first C2H2 zinc finger domain in C2H2 domain-containing proteins found in fungi\"",
    "IPR059095": "\"the second C2H2 zinc finger domain in putative C2H2 domain-containing proteins found in fungi\"; \"also includes putative Rrn9 domain-containing protein\"",
    "IPR056560": "the homeobox-like domain of the plant Nodulin homeobox proteins: \"detectable sequence similarity to known homeobox domains\"",
}
#: InterPro's hierarchy of entries, one file per release (``IPR000008::C2 domain::`` at the root, a child two dashes deeper):
#: the release's size and sha256, read on 2026-11-20. The InterProScan install holds no hierarchy, so the build reads this file.
INTERPRO_TREE_FILE = "ParentChildTreeFile.txt"
INTERPRO_TREE_PINS: dict[str, tuple[int, str]] = {
    "110.0": (671496, "3a40c7856308a0a8cd4b7d1e5f085cfa0e6fb0ad197cf126608e3b29d19e7a3d"),
}

#: Read on 2026-10-20. The InterPro API answers a deleted entry with HTTP 410 and its history (``deletion_date``,
#: ``history.signatures``); for the two it answers with HTTP 204 (no record) the release files were read: the last
#: release whose ``interpro.xml`` lists the entry, its ``member_list``, and the first release that lists it under
#: ``deleted_entries`` or holds it as another entry's secondary accession (``sec_ac``).
DELETED_ENTRIES: tuple[DeletedEntry, ...] = (
    DeletedEntry(
        "IPR000005",
        "deleted 2010-10-28",
        ("PF00165", "PR00032", "PS01124", "PS00041", "SM00342"),
        "InterPro API, HTTP 410 (deletion_date 2010-10-28, history.signatures)",
    ),
    DeletedEntry(
        "IPR001808",
        "deleted 2015-07-01",
        ("PR00034", "PS00042", "PF00325", "SM00419"),
        "InterPro API, HTTP 410 (deletion_date 2015-07-01, history.signatures)",
    ),
    DeletedEntry(
        "IPR004022",
        "merged into IPR018501 in InterPro 57.0",
        ("PF02791",),
        "InterPro API, HTTP 204 (no record); InterPro 56.0 interpro.xml: IPR004022 with member PF02791, and IPR018501 "
        "holding IPR004022 as a secondary accession (sec_ac); entry.list of 56.0 lists IPR004022, that of 57.0 does not",
    ),
    DeletedEntry(
        "IPR007087",
        "deleted 2017-02-23",
        ("SM00355", "PS00028", "PS50157", "PF00096", "PF16622", "PF13465", "PF13912"),
        "InterPro API, HTTP 410 (deletion_date 2017-02-23, history.signatures)",
    ),
    DeletedEntry(
        "IPR008895",
        "deleted 2024-08-20",
        ("PF05764", "PTHR13275"),
        "InterPro API, HTTP 410 (deletion_date 2024-08-20, history.signatures)",
    ),
    DeletedEntry(
        "IPR012294",
        "deleted in InterPro 35.0",
        ("SSF55945",),
        "InterPro API, HTTP 204 (no record); InterPro 34.0 interpro.xml: IPR012294 with its only member SSF55945; "
        "InterPro 35.0 interpro.xml lists it under deleted_entries (del_ref) and no entry integrates SSF55945",
    ),
)



def read_interpro_tree(data: bytes) -> dict[str, list[str]]:
    """The pinned ``ParentChildTreeFile.txt`` of the release as ``parent -> its children`` (in file order). Anything but the
    pinned bytes stops the build."""
    pin = INTERPRO_TREE_PINS.get(INTERPRO_DATA_VERSION)
    if pin is None:
        raise SystemExit(f"no pin of {INTERPRO_TREE_FILE} for InterPro {INTERPRO_DATA_VERSION}: add it to INTERPRO_TREE_PINS")
    if (len(data), hashlib.sha256(data).hexdigest()) != pin:
        raise SystemExit(
            f"{INTERPRO_TREE_FILE} ({len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}) is not the pinned file of InterPro "
            f"{INTERPRO_DATA_VERSION} ({pin[0]} bytes, sha256 {pin[1]})"
        )
    return parse_interpro_tree(data.decode("utf-8"))


def parse_interpro_tree(text: str) -> dict[str, list[str]]:
    """``parent -> its children`` of InterPro's ``ParentChildTreeFile.txt`` (``<dashes><accession>::<name>::``, two dashes a level)."""
    children: dict[str, list[str]] = {}
    path: list[str] = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        body = line.lstrip("-")
        dashes = len(line) - len(body)
        accession = body.split("::", 1)[0]
        if dashes % 2 or dashes // 2 > len(path) or not re.fullmatch(r"IPR\d{6}", accession):
            raise SystemExit(f"{INTERPRO_TREE_FILE}, line {number}: not a line of InterPro's hierarchy ({line[:60]!r})")
        path = path[: dashes // 2]
        if path:
            children.setdefault(path[-1], []).append(accession)
        path.append(accession)
    return children


def descendants(accession: str, tree: Mapping[str, Sequence[str]]) -> list[str]:
    """Every entry below ``accession`` in the hierarchy, sorted."""
    found: set[str] = set()
    todo = list(tree.get(accession, ()))
    while todo:
        child = todo.pop()
        if child not in found:
            found.add(child)
            todo.extend(tree.get(child, ()))
    return sorted(found)


def subfamilies_of(
    homes: Sequence[str], entries: Mapping[str, Mapping], tree: Mapping[str, Sequence[str]], *, judged: bool = True
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """``(kept, left out)``: the entries below the InterPro entries of ``homes`` in the release's hierarchy, sorted, split by
    :data:`SUBFAMILIES_LEFT_OUT`. ``judged`` is false for a row that never makes a transcription-factor call (`coregulator`,
    `conditional`): none of its subfamilies may be in the table. An entry below one that is left out must be left out too."""
    found = sorted({child for home in homes if (entries.get(home) or {}).get("database") == "InterPro" for child in descendants(home, tree)})
    for child in found:
        if (entries.get(child) or {}).get("database") != "InterPro":
            raise SystemExit(f"{child}, below {', '.join(homes)} in {INTERPRO_TREE_FILE}, is no InterPro entry of {INTERPRO_DATA_VERSION}")
    if set(found) & set(homes):
        raise SystemExit(f"{sorted(set(found) & set(homes))}: an entry a row is written under or matches through lies below another of them")
    left = tuple(child for child in found if child in SUBFAMILIES_LEFT_OUT)
    if left and not judged:
        raise SystemExit(f"{', '.join(left)}: SUBFAMILIES_LEFT_OUT names a subfamily of {', '.join(homes)}, whose role makes no transcription-factor call")
    parent_of = {child: parent for parent, children in tree.items() for child in children}
    for child in found:
        if child not in left and parent_of.get(child) in left:
            raise SystemExit(f"{child} lies below {parent_of[child]}, which SUBFAMILIES_LEFT_OUT leaves out: leave it out too, with its reason")
    return tuple(child for child in found if child not in left), left


@dataclass(frozen=True)
class Resolution:
    """What an obsolete accession of the workbook is in the release (card T816): the valid accession its row is written under,
    the other entries and signatures its former signatures are in now, and the subfamilies of those entries."""

    obsolete: str
    valid: str
    #: The other homes of its former signatures: the entries that integrate one, and a signature no entry integrates.
    also: tuple[str, ...]
    #: The entries below the valid entry and the other entries in InterPro's hierarchy (``-> parent``) that the row matches through.
    subfamilies: tuple[str, ...]
    #: False when no entry integrates any former signature and no decision names one: the valid accession is then the signature itself.
    has_entry: bool
    #: The entries below them that :data:`SUBFAMILIES_LEFT_OUT` leaves out.
    left_out: tuple[str, ...] = ()
    #: True when :data:`VALID_ACCESSION_DECISIONS` names the valid accession, not the rule.
    decided: bool = False

    @property
    def match_accessions(self) -> tuple[str, ...]:
        return (self.valid, *self.also, *self.subfamilies)


def resolve_obsolete(
    gone: DeletedEntry, entries: Mapping[str, Mapping], tree: Mapping[str, Sequence[str]], *, judged: bool = True
) -> Resolution:
    """The valid accession of a deleted entry: the InterPro entry of the release that integrates the most of its former
    signatures (a tie stops the build: a person decides), or, when no entry integrates any, the one signature itself; an
    accession :data:`VALID_ACCESSION_DECISIONS` holds is named by the entry the decision gives. The row also matches through
    every other home of a former signature and through the subfamilies of the entries (:func:`subfamilies_of`)."""
    homes: list[str] = []
    for signature in gone.former_signatures:
        record = entries.get(signature)
        if record is None:
            raise SystemExit(f"{signature}, a former signature of {gone.accession}, is not in InterPro {INTERPRO_DATA_VERSION}")
        home = record.get("integrated") or signature
        if home not in entries:
            raise SystemExit(f"{signature} is integrated in {home}, which InterPro {INTERPRO_DATA_VERSION} does not hold")
        homes.append(home)
    in_entries = Counter(home for home in homes if entries[home].get("database") == "InterPro")
    ruled: str | None = None  # what the rule names: the entry with the most former signatures, else the one signature itself
    if in_entries:
        most = max(in_entries.values())
        first = sorted(accession for accession, count in in_entries.items() if count == most)
        ruled = first[0] if len(first) == 1 else None
    elif len(set(homes)) == 1:
        ruled = homes[0]
    decision = VALID_ACCESSION_DECISIONS.get(gone.accession)
    if decision is not None:
        valid = decision[0]
        if (entries.get(valid) or {}).get("database") != "InterPro":
            raise SystemExit(f"{gone.accession}: VALID_ACCESSION_DECISIONS names {valid}, which is no InterPro entry of {INTERPRO_DATA_VERSION}")
        if valid == ruled:
            raise SystemExit(f"{gone.accession}: the rule names {valid} by itself; take it out of VALID_ACCESSION_DECISIONS")
    elif ruled is not None:
        valid = ruled
    elif in_entries:
        raise SystemExit(
            f"{gone.accession}: {', '.join(first)} each integrate {most} of its former signatures; no rule names the valid "
            "accession, a person decides (card T816)"
        )
    else:
        raise SystemExit(f"{gone.accession}: no entry integrates its former signatures {', '.join(sorted(set(homes)))}; a person decides which names the row")
    also = tuple(sorted(set(homes) - {valid}))
    kept, left = subfamilies_of((valid, *also), entries, tree, judged=judged)
    return Resolution(gone.accession, valid, also, kept, bool(in_entries) or decision is not None, left, decision is not None)


# --------------------------------------------------------------------------------------------------------------------
# Transposable-element families: the recorded query

#: A Pfam family whose description or identifier names a transposon, an integrase or a reverse transcriptase ...
TE_INCLUDE = re.compile(r"transpos|integrase|reverse transcriptase", re.IGNORECASE)
#: ... unless it is one of these, which name a transposon without being part of one.
TE_EXCLUDE: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"telomerase", re.IGNORECASE), "telomerase reverse transcriptase: a host enzyme, not a transposable element"),
    (
        re.compile(r"regulator of ty1 transposition", re.IGNORECASE),
        "a host protein that regulates Ty1 transposition (RTT105, RTT107), not a transposable element",
    ),
    (
        re.compile(r"conjugative|conjugal", re.IGNORECASE),
        "an accessory protein of bacterial conjugative transposons (conjugation machinery, no transposase or integrase)",
    ),
    (
        re.compile(r"retro-transposon transporting motif", re.IGNORECASE),
        "a nucleoporin motif named after the retrotransposon it binds, not a transposable-element domain",
    ),
)
TE_QUERY = (
    f"Pfam {PFAM_RELEASE} families (pfam_a.dat) whose description (DE) or identifier (ID) matches "
    f"/{TE_INCLUDE.pattern}/i, less those whose description matches "
    + "; ".join(f"/{pattern.pattern}/i ({why})" for pattern, why in TE_EXCLUDE)
)

# --------------------------------------------------------------------------------------------------------------------
# Known regulators: the pack's seed names and the recorded selection rule

UNIPROT_SEARCH = "https://rest.uniprot.org/uniprotkb/search"
UNISAVE_FASTA = "https://rest.uniprot.org/unisave/{accession}?format=fasta&versions={version}"
UNISAVE_JSON = "https://rest.uniprot.org/unisave/{accession}?format=json&versions={version}"
FUNGI_TAXON = 4751
#: What a FUNCTION comment says of a regulator.
REGULATOR_WORDS = re.compile(r"regulat|transcription|coactivator|activator|repressor", re.IGNORECASE)
EXPERIMENTAL = "ECO:0000269"


@dataclass(frozen=True)
class Seed:
    """A seed name of the pack's card B02 (lines 19-24): the gene names queried and the class the card gives it."""

    name: str
    genes: tuple[str, ...]
    regulator_class: str


#: The pack's seed names, in its order: AflR, AflS/AflJ, GliZ, LovE, Tri6, Tri10, Fum21 (pathway-specific; AflS is a
#: coactivator, the class the pack's column allows and the name UniProt gives it), LaeA, VeA, VelB, CreA, PacC, AreA
#: (global).
SEEDS: tuple[Seed, ...] = (
    Seed("AflR", ("aflR",), "pathway_specific"),
    Seed("AflS/AflJ", ("aflS", "aflJ"), "coactivator"),
    Seed("GliZ", ("gliZ",), "pathway_specific"),
    Seed("LovE", ("lovE",), "pathway_specific"),
    Seed("Tri6", ("TRI6",), "pathway_specific"),
    Seed("Tri10", ("TRI10",), "pathway_specific"),
    Seed("Fum21", ("FUM21",), "pathway_specific"),
    Seed("LaeA", ("laeA",), "global"),
    Seed("VeA", ("veA",), "global"),
    Seed("VelB", ("velB",), "global"),
    Seed("CreA", ("creA",), "global"),
    Seed("PacC", ("pacC",), "global"),
    Seed("AreA", ("areA",), "global"),
)
SELECTION_RULE = (
    "reviewed UniProtKB/Swiss-Prot entries of Fungi (taxon 4751) whose gene names hold the seed's name exactly, kept "
    f"when their FUNCTION comment carries experimental evidence ({EXPERIMENTAL}) and says what a regulator does "
    f"(/{REGULATOR_WORDS.pattern}/i); the citation is the PubMed ids of that experimental evidence"
)


@dataclass(frozen=True)
class RegulatorAddition:
    """A UniProtKB entry the selection rule leaves out and a decision of the board adds, with the citation it chose."""

    seed: str
    accession: str
    citation: str
    reason: str
    #: What each cited paper is, for the validation document (checked against the entry's references and PubMed).
    papers: tuple[str, ...]


#: Question 5 of card T331, decision 42: LovE, the lovastatin-cluster regulator of *Aspergillus terreus*, has no entry the
#: rule keeps (its two Swiss-Prot entries, Q0C8L8 and Q9Y7D3, carry no experimental FUNCTION evidence: UniProt's FUNCTION
#: comment is a curator's inference, ECO:0000305, from PubMed 18414850). The decision adds Q9Y7D3, the entry of the
#: cluster's own sequence, and cites the lovastatin cluster paper the card suggested. Both papers are references of that
#: entry in UniProtKB (Q9Y7D3 entry version 78, read 2026-10-22); the second is the one whose title and abstract name
#: lovE the regulatory gene (PubMed 19781329, a cloning and a bioinformatic analysis: no experiment on its function).
REGULATOR_ADDITIONS: tuple[RegulatorAddition, ...] = (
    RegulatorAddition(
        seed="LovE",
        accession="Q9Y7D3",
        citation="PMID:10334994;PMID:19781329",
        reason=(
            "added by " + DECISION_42 + " (card T331, question 5): its FUNCTION comment is a curator's inference (ECO:0000305), not experimental "
            "evidence, so the rule leaves it out; the citation is the lovastatin cluster paper and the lovE cloning paper"
        ),
        papers=(
            "PMID:10334994: Kennedy J, et al. Modulation of polyketide synthase activity by accessory proteins during "
            "lovastatin biosynthesis. Science 284:1368-1372 (1999), the lovastatin cluster paper the entry's sequence "
            "comes from (UniProt: nucleotide sequence, identification, pathway, probable function)",
            "PMID:19781329: Huang X, Li HM. Cloning and bioinformatic analysis of lovastatin biosynthesis regulatory gene "
            "lovE. Chin Med J 122:1800-1805 (2009), whose abstract concludes that lovE is a regulatory gene and LovE a "
            "GAL4-like transcriptional factor (a cloning and a bioinformatic analysis)",
        ),
    ),
)


def _get(url: str, cache: Path) -> bytes:
    key = hashlib.sha256(url.encode()).hexdigest()[:24]
    path = cache / key
    if not path.is_file():
        cache.mkdir(parents=True, exist_ok=True)
        print(f"fetching {url}", file=sys.stderr)
        request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
        with urllib.request.urlopen(request, timeout=120) as response:
            path.write_bytes(response.read())
    return path.read_bytes()


def _function_evidence(entry: Mapping) -> tuple[str, list[str]]:
    texts, pubmed = [], []
    for comment in entry.get("comments") or []:
        if comment.get("commentType") != "FUNCTION":
            continue
        for text in comment.get("texts") or []:
            texts.append(text.get("value") or "")
            for evidence in text.get("evidences") or []:
                if evidence.get("evidenceCode") == EXPERIMENTAL and evidence.get("source") == "PubMed":
                    pubmed.append(str(evidence.get("id")))
    return " ".join(texts), sorted(set(pubmed), key=int)


def _pin_sequence(row: dict[str, str], cache: Path) -> None:
    """Pin an included row by its sequence key: UniSave at the row's entry version, whose sequence version and length
    must be the ones UniProt's search answered."""
    accession = row["uniprot_acc"]
    meta = json.loads(_get(UNISAVE_JSON.format(accession=accession, version=row["entry_version"]), cache))
    versions = {(str(r.get("accession")), str(r.get("entryVersion")), str(r.get("sequenceVersion"))) for r in meta["results"]}
    if versions != {(accession, row["entry_version"], row["sequence_version"])}:
        raise SystemExit(f"UniSave {accession} v{row['entry_version']}: {sorted(versions)}, not sequence version {row['sequence_version']}")
    fasta = _get(UNISAVE_FASTA.format(accession=accession, version=row["entry_version"]), cache).decode()
    header, *lines = fasta.strip().splitlines()
    if not header.startswith(">") or f"|{accession}|" not in header:
        raise SystemExit(f"UniSave {accession} v{row['entry_version']}: unexpected header {header!r}")
    sequence = "".join(lines)
    if str(len(sequence)) != row["length"]:
        raise SystemExit(f"UniSave {accession} v{row['entry_version']}: {len(sequence)} residues, UniProt {row['length']}")
    row["seq_key"] = sequence_key(sequence)


def known_regulator_rows(cache: Path) -> list[dict[str, str]]:
    """Every entry the seeds' queries return, with the rule's choice and its reason; kept ones pinned by entry and
    sequence version and sequence key (UniSave at that entry version). An entry the rule leaves out and
    :data:`REGULATOR_ADDITIONS` adds is kept with the decision as its reason and its citation."""
    rows: list[dict[str, str]] = []
    additions = {(addition.seed, addition.accession): addition for addition in REGULATOR_ADDITIONS}
    for seed in SEEDS:
        seen: set[str] = set()
        for gene in seed.genes:
            query = f"gene_exact:{gene} AND taxonomy_id:{FUNGI_TAXON} AND reviewed:true"
            url = UNIPROT_SEARCH + "?" + urllib.parse.urlencode({"query": query, "format": "json", "size": "100"})
            for entry in sorted(json.loads(_get(url, cache))["results"], key=lambda e: e["primaryAccession"]):
                accession = entry["primaryAccession"]
                if accession in seen:
                    continue
                seen.add(accession)
                function, pubmed = _function_evidence(entry)
                audit = entry["entryAudit"]
                names = [gene_entry.get("geneName", {}).get("value") for gene_entry in entry.get("genes") or []]
                names += [
                    synonym.get("value") for gene_entry in entry.get("genes") or [] for synonym in gene_entry.get("synonyms") or []
                ]
                description = entry.get("proteinDescription", {}).get("recommendedName", {}).get("fullName", {})
                row = {
                    "seed": seed.name,
                    "regulator_class": seed.regulator_class,
                    "uniprot_acc": accession,
                    "entry_name": entry.get("uniProtkbId", ""),
                    "entry_version": str(audit["entryVersion"]),
                    "sequence_version": str(audit["sequenceVersion"]),
                    "length": str(entry.get("sequence", {}).get("length", "")),
                    "seq_key": "",
                    "gene_names": ";".join(name for name in names if name),
                    "protein_name": description.get("value", ""),
                    "organism": entry["organism"]["scientificName"],
                    "taxon_id": str(entry["organism"]["taxonId"]),
                    "citation": ";".join(f"PMID:{pmid}" for pmid in pubmed),
                    "query": query,
                    "selection": "",
                    "reason": "",
                    "curation_status": RULE_REGULATOR_STATUS,
                }
                if not pubmed:
                    row["selection"], row["reason"] = "excluded", f"its FUNCTION comment carries no experimental evidence ({EXPERIMENTAL})"
                elif not REGULATOR_WORDS.search(function):
                    row["selection"], row["reason"] = "excluded", f"its FUNCTION comment does not describe a regulator: {function[:120]}"
                else:
                    row["selection"], row["reason"] = "included", "the rule (experimental FUNCTION evidence that describes a regulator)"
                addition = additions.get((seed.name, accession))
                if addition is not None:
                    if row["selection"] == "included":
                        print(f"note: the rule now keeps {accession} ({seed.name}) by itself: REGULATOR_ADDITIONS no longer adds it", file=sys.stderr)
                    else:
                        row.update(selection="included", reason=addition.reason, citation=addition.citation, curation_status=CONFIRMED)
                if row["selection"] == "included":
                    _pin_sequence(row, cache)
                rows.append(row)
    if missing := sorted(set(additions) - {(r["seed"], r["uniprot_acc"]) for r in rows}):
        raise SystemExit(f"REGULATOR_ADDITIONS names entries no seed query returned: {missing}")
    return rows


def committed_regulator_rows() -> list[dict[str, str]]:
    """``known_regulators.tsv`` as committed (``--reuse-known-regulators``): what a change of the domain list alone builds the
    document from, without asking UniProt, whose entry versions move on."""
    path = HERE / "known_regulators.tsv"
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != tuple(KNOWN_REGULATOR_COLUMNS):
            raise SystemExit(f"{path} does not have the columns {', '.join(KNOWN_REGULATOR_COLUMNS)}")
        rows = list(reader)
    included = {(r["seed"], r["uniprot_acc"]) for r in rows if r["selection"] == "included"}
    if missing := sorted({(a.seed, a.accession) for a in REGULATOR_ADDITIONS} - included):
        raise SystemExit(f"{path} does not keep the entries REGULATOR_ADDITIONS adds: {missing}")
    return rows


# --------------------------------------------------------------------------------------------------------------------
# The InterPro and Pfam releases


def read_pfam_dat(path: Path) -> dict[str, dict[str, str]]:
    """``pfam_a.dat``: every family by accession without its version (``ID``, ``AC``, ``DE``, ``TP``, ``CL``)."""
    families: dict[str, dict[str, str]] = {}
    current: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("#=GF "):
            current[line[5:7]] = line[10:].strip()
        elif line.startswith("//"):
            if "AC" in current:
                families[current["AC"].split(".")[0]] = current
            current = {}
    return families


def _same_name(user: str, current: str) -> bool:
    return user.strip().rstrip("*").strip().casefold() == current.strip().casefold()


def validate(
    pack_rows: Sequence[Mapping[str, str]],
    entries: Mapping[str, Mapping],
    pfam: Mapping[str, Mapping[str, str]],
    tree: Mapping[str, Sequence[str]],
) -> list[dict[str, str]]:
    """The list with its validation columns (``tf.TF_DOMAIN_COLUMNS``). Nothing is dropped: a row of the workbook whose
    accession the release no longer holds is written under the valid accession (:func:`resolve_obsolete`, card T816), in the
    workbook's place, with the workbook's accession in ``replaces``."""
    deleted = {entry.accession: entry for entry in DELETED_ENTRIES}
    out = []
    for row in pack_rows:
        accession, issues = row["accession"], []
        record = entries.get(accession)
        if record is None and accession not in deleted:
            raise SystemExit(f"{accession} is in neither InterPro {INTERPRO_DATA_VERSION} nor the deleted-entry table")
        if record is not None and accession in deleted:
            raise SystemExit(f"{accession} is in InterPro {INTERPRO_DATA_VERSION}: it is not deleted, review DELETED_ENTRIES")
        database, replaces, subfamilies, rationale, clan = row["db"], "", "", row["rationale"], ""
        judged = row["tf_role_proposed"] == DBD  # only a dbd row makes a transcription-factor call: its subfamilies were judged one by one
        if record is not None:
            current_name, entry_type = record.get("description") or "", record.get("type") or ""
            integrated = record.get("integrated") or ""
            kept, left = subfamilies_of([accession], entries, tree, judged=judged) if row["db"] == "InterPro" else ((), ())
            match = [accession, *kept]
            subfamilies = ";".join(kept)
            if not _same_name(row["name_user"], current_name):
                issues.append("name_differs")
            if left:
                issues.append("subfamilies_left_out")
            if row["db"] == "Pfam":
                family = pfam.get(accession)
                if family is None:
                    raise SystemExit(f"{accession} is not in Pfam {PFAM_RELEASE}")
                clan = family.get("CL", "")
                if family.get("DE", "") != current_name:
                    issues.append("pfam_dat_name_differs")
        else:
            gone = deleted[accession]
            resolution = resolve_obsolete(gone, entries, tree, judged=judged)
            record = entries[resolution.valid]
            # the row is the valid accession's: its database, name and type are the release's; the PI's name, role and flags stay
            accession, replaces = resolution.valid, gone.accession
            database = str(record.get("database"))
            current_name, entry_type = record.get("description") or "", record.get("type") or ""
            integrated = record.get("integrated") or ""
            match = list(resolution.match_accessions)
            subfamilies = ";".join(resolution.subfamilies)
            rationale = f"{rationale}; the valid accession for {gone.accession}, which InterPro no longer holds ({gone.removed}): {RESOLUTION_DECISION}"
            issues.append("obsolete_resolved")
            if resolution.decided:
                issues.append("valid_accession_decided")
            if not resolution.has_entry:
                issues.append("no_successor_entry")
            if resolution.left_out:
                issues.append("subfamilies_left_out")
        if entry_type == "Homologous_superfamily":
            issues.append("homologous_superfamily")
            if row["tf_role_proposed"] != "conditional":
                issues.append(f"superfamily_role_kept_{row['tf_role_proposed']}")
        roles = row["tf_role_proposed"]
        if roles not in ROLES:
            raise SystemExit(f"{accession}: unknown role {roles!r}")
        source = row["source"]
        if accession in PI_OWN_ADDITIONS:
            if source != "Shelest2017":
                raise SystemExit(f"{accession} is no entry of the workbook's Shelest sheet (source {source!r}) any more: review PI_OWN_ADDITIONS")
            source = PI_SOURCE
        out.append(
            {
                "accession": accession,
                "replaces": replaces,
                "db": database,
                "source": source,
                "name_user": row["name_user"],
                "tf_role_proposed": row["tf_role_proposed"],
                "tf_role": row["tf_role_proposed"],
                "flags": row["flags"],
                "rationale": rationale,
                "curation_status": CONFIRMED,
                "interpro_release": INTERPRO_DATA_VERSION,
                "pfam_release": PFAM_RELEASE if database == "Pfam" else "",
                "status": CURRENT_STATUS,
                "current_name": current_name,
                "entry_type": entry_type,
                "integrated_in": integrated,
                "pfam_clan": clan,
                "match_accessions": ";".join(match),
                "subfamilies": subfamilies,
                "issues": ";".join(issues),
            }
        )
    accessions = Counter(row["accession"] for row in out)
    if repeated := sorted(accession for accession, count in accessions.items() if count > 1):
        raise SystemExit(f"the list would name {', '.join(repeated)} twice: a valid accession is already a row of the workbook (card T816)")
    return out


@dataclass(frozen=True)
class SignatureCheck:
    """What one added signature was checked against: the install's member release and the files that name it."""

    accession: str
    db: str
    release: str
    name: str
    entry_type: str
    evidence: str
    origin: str = ORIGIN_DECIDED


def check_member_signature(addition: SignatureAddition, install: Path, entries: Mapping[str, Mapping]) -> SignatureCheck:
    """The signature must be one the install's InterPro catalogue and its own member release both hold, at the pinned release.
    InterPro 110.0's ``entries.json`` names it (database, name, type, no InterPro entry integrates it); CDD 3.21's
    ``cddid.tbl`` lists the accession with the same name; PANTHER 19.0 holds the family's PAINT annotation and tree files and
    ``entries.json`` the subfamilies of its models. Anything else stops the build."""
    accession, db = addition.accession, addition.db
    meta = json.loads((install / "funsuite_install.json").read_text(encoding="utf-8"))
    if db == "InterPro":
        # an InterPro entry: the catalogue is the release
        expected, release = INTERPRO_DATA_VERSION, str(meta.get("interpro"))
    else:
        expected, release = MEMBER_RELEASES[db], (meta.get("member_data") or {}).get(db)
    if release != expected:
        raise SystemExit(f"{install}: {db} is release {release!r}, not {expected} (card T779 checked {accession} against {expected})")
    record = entries.get(accession)
    if record is None or record.get("database") != db:
        raise SystemExit(f"{accession} is not a {db} entry of InterPro {INTERPRO_DATA_VERSION} (entries.json: {record and record.get('database')!r})")
    if (record.get("integrated") or "") != addition.integrated_in:
        raise SystemExit(
            f"{accession} is integrated in {record.get('integrated') or 'no entry'} in InterPro {INTERPRO_DATA_VERSION}, not in "
            f"{addition.integrated_in or 'no entry'}: review SIGNATURE_ADDITIONS (the list matches the signature and its entry)"
        )
    description = record.get("description") or ""
    root = install / "data" / db.lower() / str(release)
    if db == "InterPro":
        members = sorted(key for key, value in entries.items() if value.get("integrated") == accession and ":SF" not in key)
        evidence = (
            f"InterPro {INTERPRO_DATA_VERSION} `entries.json` (database InterPro, {record.get('type')}; member signatures: "
            f"{', '.join(members) or 'none'})"
        )
    elif db == "CDD":
        table = root / "data" / "cddid.tbl"
        lines = [line.split("\t") for line in table.read_text(encoding="utf-8").splitlines() if "\t" in line]
        found = [fields for fields in lines if len(fields) >= 5 and fields[1] == accession]
        if len(found) != 1:
            raise SystemExit(f"{accession} is listed {len(found)} times in {table}")
        _, _, short_name, long_description, length = found[0][:5]
        if short_name != record.get("name") or not long_description.startswith(description):
            raise SystemExit(f"{accession}: {table} says {short_name!r} / {long_description[:60]!r}, entries.json says {record.get('name')!r} / {description[:60]!r}")
        evidence = (
            f"InterPro {INTERPRO_DATA_VERSION} `entries.json` (database CDD, integrated in no entry); CDD {release} `cddid.tbl` "
            f"(short name {short_name}, {length} positions)"
        )
    else:
        files = [root / "PAINT_Annotations" / f"{accession}.json", root / "Tree_MSF" / f"{accession}.tree"]
        if missing := [str(f) for f in files if not f.is_file()]:
            raise SystemExit(f"{accession}: PANTHER {release} lacks {', '.join(missing)}")
        subfamilies = sorted(key for key, value in entries.items() if key.startswith(accession + ":SF") and value.get("database") == db)
        where = f"integrated in {addition.integrated_in}" if addition.integrated_in else "integrated in no entry"
        evidence = (
            f"InterPro {INTERPRO_DATA_VERSION} `entries.json` (database PANTHER, {where}, {len(subfamilies)} subfamily models); "
            f"PANTHER {release} `PAINT_Annotations/{accession}.json` and `Tree_MSF/{accession}.tree`"
        )
    return SignatureCheck(accession, db, str(release), description, record.get("type") or "", evidence, addition.origin)


def signature_rows(
    install: Path,
    entries: Mapping[str, Mapping],
    additions: Sequence[SignatureAddition] | None = None,
    tree: Mapping[str, Sequence[str]] | None = None,
) -> tuple[list[dict[str, str]], list[SignatureCheck]]:
    """The rows :data:`SIGNATURE_ADDITIONS` add to the list (``tf.TF_DOMAIN_COLUMNS``), after the workbook's, and the checks
    that stand behind them. ``name_user`` is the release's own description (the signatures are not in the PI's workbook)."""
    out, checks = [], []
    for addition in SIGNATURE_ADDITIONS if additions is None else additions:
        if addition.role not in ROLES:
            raise SystemExit(f"{addition.accession}: unknown role {addition.role!r}")
        check = check_member_signature(addition, install, entries)
        record = entries[addition.accession]
        where = (
            f"an InterPro {INTERPRO_DATA_VERSION} entry"
            if addition.db == "InterPro"
            else f"{addition.db} {check.release}, a signature InterPro {INTERPRO_DATA_VERSION} integrates "
            + (f"in {addition.integrated_in}" if addition.integrated_in else "in no entry")
        )
        issues = []
        if check.entry_type == "Homologous_superfamily":  # the issues validate() gives the workbook's superfamilies
            issues = ["homologous_superfamily", *([f"superfamily_role_kept_{addition.role}"] if addition.role != CONDITIONAL else [])]
        # T816: an added InterPro entry matches through the entries below it, as a workbook's entry does
        kept, left = subfamilies_of([addition.accession], entries, tree or {}, judged=addition.role == DBD) if addition.db == "InterPro" else ((), ())
        if left:
            issues.append("subfamilies_left_out")
        out.append(
            {
                "accession": addition.accession,
                "replaces": "",
                "db": addition.db,
                "source": PI_SOURCE,
                "name_user": check.name,
                "tf_role_proposed": addition.role,
                "tf_role": addition.role,
                "flags": ";".join(addition.flags),
                "rationale": f"{addition.rationale}; {where}; added by {addition.decision}",
                "curation_status": CONFIRMED,
                "interpro_release": INTERPRO_DATA_VERSION,
                "pfam_release": "",
                "status": "current",
                "current_name": check.name,
                "entry_type": check.entry_type,
                "integrated_in": record.get("integrated") or "",
                "pfam_clan": "",
                "match_accessions": ";".join((addition.accession, *kept)),
                "subfamilies": ";".join(kept),
                "issues": ";".join(issues),
            }
        )
        checks.append(check)
    return out, checks


def te_rows(pfam: Mapping[str, Mapping[str, str]]) -> tuple[list[dict[str, str]], list[tuple[str, str, str]]]:
    kept, excluded = [], []
    for accession, family in sorted(pfam.items()):
        text = f"{family.get('DE', '')} {family.get('ID', '')}"
        if not TE_INCLUDE.search(text):
            continue
        why = next((reason for pattern, reason in TE_EXCLUDE if pattern.search(family.get("DE", ""))), None)
        if why:
            excluded.append((accession, family.get("DE", ""), why))
            continue
        kept.append(
            {
                "accession": accession,
                "pfam_id": family.get("ID", ""),
                "description": family.get("DE", ""),
                "pfam_type": family.get("TP", ""),
                "pfam_clan": family.get("CL", ""),
                "pfam_release": PFAM_RELEASE,
                "curation_status": TE_STATUS,
            }
        )
    return kept, excluded


def write_tsv(path: Path, columns: Sequence[str], rows: Iterable[Mapping[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, columns, delimiter="\t", lineterminator="\n", extrasaction="raise")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


# --------------------------------------------------------------------------------------------------------------------
# The workbook and Shelest 2017's Table 1


def check_workbook(pack_rows: Sequence[Mapping[str, str]], workbook: Path) -> None:
    """The pack's TSV is the workbook: the same accessions and names, in the same order, in its two sheets."""
    sheets = read_workbook(workbook)
    from_workbook = [(entry.accession, entry.name) for entry in sheets]
    from_tsv = [(row["accession"], row["name_user"]) for row in pack_rows]
    if from_workbook != from_tsv:
        raise SystemExit("the pack's tf_domains.tsv is not the workbook's list (accessions, names or order differ)")


def shelest_table_1(xml: Path) -> list[tuple[str, str]]:
    text = xml.read_text(encoding="utf-8")
    table = re.search(r'<table-wrap id="T1".*?</table-wrap>', text, re.S)
    if table is None:
        raise SystemExit(f"{xml} holds no Table 1")
    rows = []
    for row in re.findall(r"<tr>(.*?)</tr>", table.group(0), re.S):
        cells = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", cell)).strip() for cell in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)]
        if cells and re.fullmatch(r"IPR\d{6}", cells[0]):
            rows.append((cells[0], cells[1]))
    return rows


def shelest_text_mentions(xml: Path, accession: str) -> bool:
    return accession in xml.read_text(encoding="utf-8")


# --------------------------------------------------------------------------------------------------------------------
# The validation document


def _md(text: str) -> str:
    return str(text).replace("|", "\\|")


def signature_section(signatures: Sequence[Mapping[str, str]], checks: Sequence[SignatureCheck]) -> list[str]:
    """The document's section on the entries and signatures :data:`SIGNATURE_ADDITIONS` add after the workbook (card T779)."""
    by_accession = {check.accession: check for check in checks}
    releases = ", ".join(f"{db} {release}" for db, release in MEMBER_RELEASES.items())
    by_origin = Counter(check.origin for check in checks)
    lines = [
        "",
        "## The signatures added after the workbook (card T779)",
        "",
        f"The list holds {len(signatures)} entries and signatures that are not in the workbook: `source` `{PI_SOURCE}`, role `dbd`,",
        f"`curation_status` `{CONFIRMED}`, appended after the workbook's rows (the workbook is not changed and `check_workbook` still",
        "compares the PI's two sheets). A protein that carries one gets the TF call and the role `regulation` through P12, as one that",
        "carries a Pfam or InterPro entry of the workbook does. Seven decisions apply:",
        "",
        f"1. **The signatures InterPro has not integrated** (card T778, question 4; {by_origin[ORIGIN_DECIDED]} signatures of CDD and PANTHER):",
        "   the bZIP domains cd14688 and cd14686, the fungal TF middle homology region cd12148 and the Zn(II)2Cys6 transcription factor",
        f"   family PTHR47785. The two flagged `{NON_DBD_FLAG}` find no DNA-binding domain (the middle homology region is TF-specific, and",
        "   the PANTHER family is a whole-protein assignment), so a call that rests on them alone is a TF call at E3, as one on PF04082 or",
        "   PF11951 alone is (board decision 58, U7), and keeps P12's review flag `tf_without_dbd_check_gene_model`.",
        "2. **Group A of the mined candidates** (`mine_tf_candidates.py`, \"follow all recommendations\"; "
        f"{by_origin[ORIGIN_GROUP_A]} rows): whole-protein transcription-factor families,",
        "   four InterPro entries (IPR051059 verF-like, IPR040167 CP2-like, IPR039355 GATA, IPR050987 ABC-transporter-regulating",
        "   transcription factor-like), their PANTHER member families (PTHR40626, PTHR11037, PTHR10071, PTHR46910) and four PANTHER families",
        "   no InterPro entry integrates (PTHR37012 and PTHR40618, B-ZIP; PTHR37540, ACR-2; PTHR23235, Kruppel-like). Each is `dbd` with the",
        f"   flag `{NON_DBD_FLAG}`, the treatment of PTHR47785: TF-specific, not DNA-binding. A member family is listed beside its entry",
        "   (`integrated_in`), as the workbook lists a Pfam family beside its InterPro entry, so the two are one family on a protein.",
        f"3. **Group B** ({by_origin[ORIGIN_GROUP_B]} rows): the DNA-binding homologous superfamilies IPR036864 (Zn(2)-C6 fungal-type DNA-binding domain",
        "   superfamily) and IPR046347 (basic-leucine zipper domain superfamily), `dbd` with the flag `superfamily_suspected` that the list's",
        "   superfamily `dbd` entries carry (IPR008917, IPR008967, IPR010919, IPR016032), and the issues `homologous_superfamily` and",
        "   `superfamily_role_kept_dbd` the workbook's superfamilies carry; with decision 61 (`tf_superfamily_only_counts_as_dbd` is true) a",
        "   DNA-binding superfamily counts by itself. Their member signatures SSF57701, G3DSA:4.10.240.10 and SSF57959 are integrated in them",
        "   in InterPro 110.0, so a match carries the entry and they have no row of their own.",
        f"4. **The AflR region** ({by_origin[ORIGIN_AFLR]} row): the InterPro entry IPR013700, \"Aflatoxin regulatory protein\", with the Pfam family PF08493 it integrates",
        "   (a Pfam 38.2 family of type Family; only the entry has a row, because a match carries the entry). InterPro's words: \"This domain is",
        "   found in the aflatoxin regulatory protein (AflR) and related fungal sequences ... It occurs together with the fungal Zn(2)-Cys(6)",
        f"   binuclear cluster domain\". `dbd` with the flag `{NON_DBD_FLAG}`, the treatment of the middle homology region (cd12148, PF04082): a",
        "   TF-specific region beyond the DNA-binding domain, not DNA-binding itself. It is **not** read as a fungal-specific domain by the",
        "   Zn(2)Cys(6) subtype: InterPro describes the middle homology region (IPR007219) as present \"in the large family of fungal zinc cluster",
        "   transcription factors\", and this one as a domain of AflR \"and related fungal sequences\".",
        f"5. **The review of card T817** (\"add them to the list\", 2026-11-20; {by_origin[ORIGIN_REVIEW_FAMILY] + by_origin[ORIGIN_REVIEW_SUPERFAMILY]} rows): the domains",
        "   behind the reviewed fungal transcription factors of UniProtKB/Swiss-Prot 2026_04 the list did not find (it found 225 of the 243 with",
        "   experimental evidence of DNA-binding transcription factor activity) and behind genes of the kept runs. Three DNA-binding domain",
        "   entries, `dbd` with no flag: the HMG box IPR009071 (the list held its two Pfam models alone, which are integrated in it, so they and",
        "   the entry are one family now), the velvet domain IPR037525 and the SPT23/MGA2 DNA-binding domain IPR057962. Nine family entries or",
        f"   regulatory regions, `dbd` with `{NON_DBD_FLAG}` (the treatment of group A): the velvet factor IPR021740, the WOPR family IPR018608,",
        "   AFT IPR014842, Vhr IPR007147, kpeA/SAT20 IPR052973 and its C-terminal domain IPR060413, DbaG IPR053175, IPR053261 and the PANTHER",
        f"   family PTHR45093 (Mss11, Flo8). Seven DNA-binding homologous superfamilies, `dbd` with `{SUPERFAMILY_FLAG}` (the treatment of group B):",
        "   APSES IPR036887, NHR/GATA-type IPR013088, HMG box IPR036910, helix-loop-helix IPR036638, C2H2 IPR036236, NDT80 IPR037141 and velvet",
        "   IPR038491. The MADS-box superfamily IPR036879 the review held back is **not** added: it alone would make 113 genes of the kept",
        "   Starships regulators, whose only match is that fold model. Each is a row `accepted` (group `T817`) of `tf_candidate_decisions.tsv`.",
        f"6. **Two regulator families checked against the literature** (2026-12-02; {by_origin[ORIGIN_FAMILY_REVIEW]} rows): the Upc2/Ecm22 sterol regulatory family IPR053157 (PANTHER",
        "   PTHR47784; Vik and Rine, Molecular and Cellular Biology 2001, doi:10.1128/MCB.21.19.6395-6405.2001) and the secondary-metabolite",
        "   biosynthesis regulator family IPR052635 (PANTHER PTHR39607; the zearalenone regulator ZEB2, Kim et al., Molecular Microbiology 2005,",
        "   doi:10.1111/j.1365-2958.2005.04884.x, and the leucinostatin regulator LcsF, Wang et al., PLOS Pathogens 2016,",
        "   doi:10.1371/journal.ppat.1005685), each reference checked through doi.org (title, journal, year, first author, and the abstract read for",
        f"   what it says of the family). Each is `dbd` with the flag `{NON_DBD_FLAG}`, the treatment of group A: a whole-protein family assignment",
        "   that finds no DNA-binding domain. The kept Starships' genes that carry them (nine and six) are short, 96 to 401 residues against several",
        "   hundred for the characterised members, and carry no DNA-binding domain: a call on them rests on the family alone and keeps P12's",
        "   review flag `tf_without_dbd_check_gene_model`. They are not rows of `tf_candidate_decisions.tsv` (that table records the mined",
        "   proposals; the mining leaves out what the list already matches).",
        "",
        f"7. **Group D of the mined candidates** (2026-12-08; {by_origin[ORIGIN_GROUP_D]} rows): the nine proposals that had been deferred because they",
        "   move no gene of the 368-Starship batch, decided on what they are: each is mapped by InterPro2GO to DNA-binding transcription factor",
        "   activity, and every batch gene that carries one also carries the DNA-binding domain the list holds. Three whole-protein families with",
        f"   their PANTHER member families, `dbd` with `{NON_DBD_FLAG}` (the treatment of group A): IPR050815 (Transcription factor, fungi) with",
        "   PTHR47338, IPR000837 (AP-1) with PTHR23351 (Fos-related) and IPR002112 (Jun), whose PRINTS member PR00043 is carried by the entry. The",
        f"   copper-fist DNA-binding superfamily IPR036395, `dbd` with `{SUPERFAMILY_FLAG}` (the treatment of group B), whose members",
        "   G3DSA:3.90.430.10 and SSF57879 are carried by the entry. Each is a row `accepted` (group `D`) of `tf_candidate_decisions.tsv`.",
        "",
        "The other proposals are recorded in `src/funsuite_bgc_np/resources/tf/tf_candidate_decisions.tsv` (`rejected`: the PROSITE",
        "conserved sites and the protein-interaction, RNA-binding and keyword-only domains); no proposal is left undecided.",
        "",
        "The F-box signature (CDD cd09917, \"F-box domain superfamily\") is **not** added: the user named it with the others and then",
        "removed it. The F-box is the substrate-recognition motif of SCF E3 ubiquitin ligases and binds no DNA; it is in neither",
        "Shelest 2017's list nor MycoCosm's, and a protein with it alone gets no TF call.",
        "",
        f"Each was checked against the install the InterProScan run reads (InterPro {INTERPRO_DATA_VERSION}, {releases}): InterPro's catalogue must",
        "name it (database, type, the entry it is integrated in, if any) and, for a CDD or PANTHER signature, the release's own files must",
        "hold it. The match is on the signature's accession: InterProScan 6 writes a PANTHER match's accession as the family",
        "(`PTHR47785`) and the subfamily model in `model-ac` (`PTHR47785:SF5`), so the family accession matches whichever subfamily scored.",
        "",
        "| accession | database (release) | the release's name | type | list role | flags | added by | checked against |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in signatures:
        check = by_accession[row["accession"]]
        lines.append(
            f"| {row['accession']} | {row['db']} ({check.release}) | {_md(row['name_user'])} | {row['entry_type']} | {row['tf_role']} | "
            f"{row['flags'] or '-'} | {check.origin} | {_md(check.evidence)} |"
        )
    return lines


def validation_doc(
    rows: Sequence[Mapping[str, str]],
    table_1: Sequence[tuple[str, str]] | None,
    in_text: Mapping[str, bool],
    te_kept: Sequence[Mapping[str, str]],
    te_excluded: Sequence[tuple[str, str, str]],
    regulators: Sequence[Mapping[str, str]],
    signatures: Sequence[Mapping[str, str]] = (),
    signature_checks: Sequence[SignatureCheck] = (),
    entries: Mapping[str, Mapping] | None = None,
    tree: Mapping[str, Sequence[str]] | None = None,
) -> str:
    """The validation document. ``rows`` are the workbook's accessions (every table below but the signatures' is of them);
    ``signatures`` are the rows :data:`SIGNATURE_ADDITIONS` add after the workbook, with the checks behind them; ``entries`` and
    ``tree`` are the release's catalogue and hierarchy, for the names, member signatures and parents of the subfamilies."""
    entries, tree = entries or {}, tree or {}
    by_role = {role: sum(1 for row in rows if row["tf_role"] == role) for role in ROLES}
    by_source = {source: sum(1 for row in rows if row["source"] == source) for source in ("Shelest2017", PI_SOURCE, "MycoCosm")}
    lines = [
        "# The PI's transcription-factor list: validation (T276, T331)",
        "",
        "Written by `src/funsuite_bgc_np/resources/tf/build_tf_resources.py` (card T276; board decision 39 asks for every",
        "validation issue to be written here; card T331 records the user's answers to the six questions it left). It checks",
        "the PI's list (`TFs_user_list_20260928.xlsx`, 189 accessions with the proposed roles of the annotation pack's",
        "`tf_domains.tsv`) against the InterPro and Pfam releases the InterProScan run of BGC Annotate reads",
        f"(InterPro {INTERPRO_DATA_VERSION}, Pfam {PFAM_RELEASE}: InterProScan 6.0.3.0's",
        "`entries.json` and `pfam_a.dat`). **Nothing was dropped**: every accession is in",
        "`src/funsuite_bgc_np/resources/tf/tf_domains.tsv` with the columns this page summarises, the six that InterPro no longer",
        "holds under the valid accession that stands for each (`replaces` names the workbook's; see *Obsolete accessions of the",
        "workbook*). The transcription-factor annotator and `docs/bgc_annotate.md` §15 say how the list is used.",
        *(
            [
                "",
                f"{len(signatures)} entries and signatures of InterPro, CDD and PANTHER that are not in the workbook were added to the list after it (card T779,",
                f"see *The signatures added after the workbook*), so the list holds {len(rows) + len(signatures)} accessions; every other",
                "table and count below is of the workbook's own " + str(len(rows)) + ".",
            ]
            if signatures
            else []
        ),
        "",
        "## The six questions of card T331 and what was decided",
        "",
        f"The user (2026-10-21) accepted the card's recommendations instead of waiting for the PI ({DECISION_42}: the",
        f"sheet's answer A, \"Accept the six recommendations\") and answered the sixth ({DECISION_43}). Where the",
        "decisions and the card write no recommendation, the resource stays as built; that is said here, never guessed.",
        "Card T401 asked afterwards what those answers left open (the status of rows 4 and 5, the table of row 6); the user",
        f"answered it on 2026-10-22 ({DECISION_48}), and the table says so where it applies.",
        "",
        "| # | question | decided | effect on the resources |",
        "|---|---|---|---|",
        "| 1 | IPR012294 (deleted, only member SSF55945 integrated nowhere) | keep matching it through SSF55945, `conditional` | none then; since card T816 the row is named by IPR012295, the TBP domain superfamily entry, by the user's decision of 2026-11-20, and still matches SSF55945 (`replaces` IPR012294; see *Obsolete accessions of the workbook*) |",
        f"| 2 | IPR012340 (in the workbook's Shelest sheet, not in Shelest 2017's Table 1) | the PI's own addition: keep it, source `{PI_SOURCE}` | its `source` is `{PI_SOURCE}` (it was `Shelest2017`) |",
        "| 3 | the 14 homologous superfamilies, seven of them not `conditional` | keep the roles decision 39 confirmed | none |",
        f"| 4 | `te_domains.tsv` | stays as its recorded query built it ({DECISION_42}); that answer stands for the PI's confirmation ({DECISION_48}, card T401) | the {len(te_kept)} rows' `curation_status` is `{TE_STATUS}` (it was `proposed`) |",
        "| 5 | LovE has no known-regulator entry | add Q9Y7D3 (*Aspergillus terreus*) with a citation; the rest of the question (every characterized ortholog or one organism per seed; the optional `funregulation` lists) has no recommendation written and stays as built | "
        f"one entry added to `known_regulators.tsv` ({sum(r['selection'] == 'included' for r in regulators)} kept, {sum(r['selection'] == 'excluded' for r in regulators)} left out); every other row carries `{RULE_REGULATOR_STATUS}`, read gene by gene |",
        f"| 6 | genome-wide family counts once InterProScan runs on BGC proteins only | the BGC-gene counts are enough ({DECISION_43}) | none to the resources: no genome-wide domain source is added. The annotator's `interproscan_run` counts table, byte for byte the `bgc_genes` one since decision 41, is dropped ({DECISION_48}, card T401) |",
        "",
        "## Roles",
        "",
        f"The roles are the PI's proposed ones, **confirmed as proposed** ({CONFIRMED_BY}): `tf_role` equals",
        "`tf_role_proposed` on every row and `curation_status` is `confirmed`.",
        "",
        "| | `dbd` | `coregulator` | `conditional` | all |",
        "|---|---|---|---|---|",
    ]
    for source, total in by_source.items():
        counts = [sum(1 for row in rows if row["source"] == source and row["tf_role"] == role) for role in ROLES]
        lines.append(f"| {source} | {' | '.join(map(str, counts))} | {total} |")
    lines.append(f"| all | {' | '.join(str(by_role[r]) for r in ROLES)} | {len(rows)} |")
    lines += [
        "",
        f"The source of {', '.join(PI_OWN_ADDITIONS)} is `{PI_SOURCE}`: the PI's own addition to the Shelest sheet "
        f"({DECISION_42}, question 2; see *The list and its sources*). It is still one of the workbook's 80 Shelest-sheet rows.",
        "",
        "Every `conditional` entry (it never makes a protein a transcription factor on its own):",
        "",
    ]
    lines += ["| accession | list | name (the list's) | flags |", "|---|---|---|---|"]
    lines += [
        f"| {row['accession']} | {row['source']} | {_md(row['name_user'])} | {row['flags'] or '-'} |"
        for row in rows
        if row["tf_role"] == "conditional"
    ]
    if signatures:
        lines += signature_section(signatures, signature_checks)
    resolved = [row for row in rows if row["replaces"]]
    by_accession = {entry.accession: entry for entry in DELETED_ENTRIES}
    parent_of = {child: parent for parent, children in tree.items() for child in children}
    members_of: dict[str, list[str]] = {}
    for key, record in entries.items():
        if record.get("integrated") and ":SF" not in key:
            members_of.setdefault(str(record["integrated"]), []).append(key)

    def named(accession: str) -> str:
        record = entries.get(accession) or {}
        return f"{accession} ({_md(record.get('description') or '')})" if record.get("description") else accession

    lines += [
        "",
        f"## Obsolete accessions of the workbook, resolved to InterPro {INTERPRO_DATA_VERSION} ({len(resolved)})",
        "",
        f"The PI's workbook names {len(resolved)} InterPro accessions that InterPro {INTERPRO_DATA_VERSION} no longer holds. Each was looked",
        "up in InterPro's own history (never from memory). **The list names none of them** (card T816, the user, 2026-11-20:",
        "\"resolve obsolete regulator families and update PI list ... IPR007087 is obsolete, IPR013087 is valid with the",
        "subfamilies\"): the row keeps the workbook's place, name (`name_user`), role and flags, its `accession` is the valid",
        f"accession of InterPro {INTERPRO_DATA_VERSION} and `replaces` is the workbook's. A family is therefore named by a valid accession in",
        "every evidence row, summary, export and page (until card T816 the family carried the obsolete accession and the web",
        "said \"deleted from InterPro\").",
        "",
        f"**The rule.** The valid accession is the InterPro {INTERPRO_DATA_VERSION} entry that integrates the most of the obsolete entry's",
        "former member signatures (a tie stops the build: a person decides); when no entry integrates any, it is the one signature",
        "itself, unless a person decided the entry (below). The row matches (`match_accessions`) through the valid accession, through",
        "the other entries that integrate a former signature and a former signature no entry integrates (*also matched through*),",
        "and through the subfamilies of those entries (the next section). The role is the list's.",
        "",
        "| workbook accession (`replaces`) | the list's name | what happened | former signatures | valid accession (`accession`) | also matched through | subfamilies matched | source |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in resolved:
        gone = by_accession[row["replaces"]]
        subfamilies = [a for a in row["subfamilies"].split(";") if a]
        also = [a for a in row["match_accessions"].split(";") if a != row["accession"] and a not in subfamilies]
        lines.append(
            f"| {row['replaces']} | {_md(row['name_user'])} | {gone.removed} | {', '.join(gone.former_signatures)} | "
            f"{row['accession']} ({_md(row['current_name'])}; {row['db']}, {row['entry_type']}) | {', '.join(named(a) for a in also) or '-'} | "
            f"{len(subfamilies) or '-'} | {_md(gone.source)} |"
        )
    for row in resolved:
        if "valid_accession_decided" in row["issues"].split(";"):
            lines += [
                "",
                f"**Named by a decision: {row['replaces']}.** {_md(VALID_ACCESSION_DECISIONS[row['replaces']][1][0].upper() + VALID_ACCESSION_DECISIONS[row['replaces']][1][1:])}.",
                f"The row is `{row['tf_role']}`, as the workbook's was.",
            ]
    no_successor = [row for row in resolved if "no_successor_entry" in row["issues"].split(";")]
    if no_successor:
        lines += [
            "",
            f"**No successor entry:** {', '.join(row['replaces'] for row in no_successor)}. No InterPro {INTERPRO_DATA_VERSION} entry integrates its",
            f"former signature, so the row is that signature itself ({', '.join(row['accession'] for row in no_successor)}).",
        ]
    lines += [
        "",
        "**Checked by a test (cards T488 and T816, comparison row B26).** `tests/test_annotation_tf.py` reads the InterPro 110.0 state of",
        "the six obsolete accessions, of every accession their rows match through and of every entry below an entry of the list (the fixture",
        "`tests/fixtures/annotation/transcription_factors/interpro_110_resolution.tsv`, from the `entries.json` of the InterPro 110.0",
        f"data InterProScan installs and the release's `{INTERPRO_TREE_FILE}`; an `integration` twin re-derives the catalogue's part from an",
        "installed release) and fails an obsolete accession that the release still holds, a row named by an accession the release",
        "does not hold or by another obsolete one, a valid accession that is neither the entry with the most former signatures nor a",
        "recorded decision, a subfamily that is not below an entry of its row, an entry below a row that is neither matched nor left",
        "out with a reason, and a target the release does not hold. The *R. edulis* Methods Report v2 lists",
        "the same six accessions (seven rows) and maps IPR012294 to IPR012295, as this list now does; it maps IPR000005 to IPR018060",
        "only, where this list also matches through IPR018062 and IPR020449, the entries that now integrate the entry's other former",
        "signatures (PS00041, PR00032).",
    ]
    # ---- the subfamilies of every InterPro entry of the list (the workbook's rows and the entries added after it)
    with_below = []
    for row in (*rows, *signatures):
        kept = [a for a in row["subfamilies"].split(";") if a]
        below = sorted({child for home in row["match_accessions"].split(";") for child in descendants(home, tree)})
        if below:
            with_below.append((row, kept, [a for a in below if a not in kept]))
    kept_total, left_total = sum(len(kept) for _, kept, _ in with_below), sum(len(left) for _, _, left in with_below)
    lines += [
        "",
        f"## Subfamilies: the entries below an entry of the list ({kept_total} matched, {left_total} left out)",
        "",
        "InterPro arranges its entries in a hierarchy: an entry below another is a more specific kind of it (the Tri6-like C2H2",
        "zinc finger below the C2H2 zinc finger, the INO2 bHLH domain below the bHLH domain). InterProScan names a match by the",
        "entry that integrates its signature and **never by that entry's parent**, so a protein whose only match is a signature of a",
        "subfamily was not found by the list. Since card T816 every InterPro entry of the list, of the workbook or added after it,",
        f"matches through the entries below it in InterPro {INTERPRO_DATA_VERSION}'s own hierarchy (`subfamilies`, a part of `match_accessions`; read",
        f"from the release's `{INTERPRO_TREE_FILE}`, pinned by size and sha256 in the build script, because the InterProScan install holds",
        f"no hierarchy). A subfamily takes its row's role on a protein, as a member signature of the entry itself does. {SUBFAMILY_DECISION[0].upper() + SUBFAMILY_DECISION[1:]}.",
        "",
        "**Only transcription factors.** The subfamilies of a `dbd` row were read one by one in InterPro's own description of the entry",
        "(the InterPro API, 2026-11-20). One is **left out** when that description names something that is no transcription factor: RNA",
        "binding or splicing, an enzyme, a ubiquitin ligase, a coactivator or a cofactor's protein-interaction finger, or proteins of",
        "viruses and archaea alone (the row then carries the issue `subfamilies_left_out`; an entry below one that is left out is left",
        "out with it). One whose description states no function is **kept**: nothing says it is not a transcription factor, and it is",
        "a finger or homeodomain of its family's kind, as the family's own signatures are; those are marked *function not stated* so that",
        "the PI can take one out. The subfamilies of a `coregulator` or `conditional` row were not judged: such a row never makes a",
        "transcription-factor call, so they take its role as they are.",
        "",
        "| entry of the list | the list's role | subfamilies matched | left out |",
        "|---|---|---|---|",
    ]
    for row, kept, left in with_below:
        lines.append(f"| {row['accession']} ({_md(row['current_name'])}) | {row['tf_role']} | {len(kept)} | {', '.join(left) or '-'} |")
    lines += [
        "",
        "| subfamily | its name | type | directly below | member signatures | entry of the list | matched or left out |",
        "|---|---|---|---|---|---|---|",
    ]
    for row, kept, left in with_below:
        for accession in sorted([*kept, *left]):
            record = entries.get(accession) or {}
            if accession in left:
                verdict = f"**left out**: {_md(SUBFAMILIES_LEFT_OUT[accession])}"
            elif accession in SUBFAMILIES_FUNCTION_NOT_STATED:
                verdict = f"matched; *function not stated*: {_md(SUBFAMILIES_FUNCTION_NOT_STATED[accession])}"
            else:
                verdict = "matched"
            lines.append(
                f"| {accession} | {_md(record.get('description') or '')} | {record.get('type') or ''} | {parent_of.get(accession, '')} | "
                f"{', '.join(sorted(members_of.get(accession, []))) or '-'} | {row['accession']} | {verdict} |"
            )
    superfamilies = [row for row in rows if "homologous_superfamily" in row["issues"].split(";")]
    resolved_superfamilies = [row for row in superfamilies if row["replaces"]]
    lines += [
        "",
        "**Checked by a test (cards T488 and T816, comparison row B26).** `tests/test_annotation_tf.py` reads the InterPro 110.0 state of",
        "the six obsolete accessions and of every accession their rows match through (the fixture",
        "`tests/fixtures/annotation/transcription_factors/interpro_110_resolution.tsv`, from the `entries.json` of the InterPro 110.0",
        f"data InterProScan installs and the release's `{INTERPRO_TREE_FILE}`; an `integration` twin re-derives the catalogue's part from an",
        "installed release) and fails an obsolete accession that the release still holds, a row named by an accession the release",
        "does not hold or by another obsolete one, a valid accession that is not the entry with the most former signatures, a",
        "subfamily that is not below an entry of the row, a target the release does not hold, and a `no_successor_entry` issue",
        "that does not match what the release has. The *R. edulis* Methods Report v2 lists",
        "the same six accessions (seven rows); two of its mappings differ from this list's in detail: it maps IPR012294 to",
        "IPR012295 (the choice above) and IPR000005 to IPR018060 only, where this list also matches through IPR018062 and IPR020449,",
        "the entries that now integrate the entry's other former signatures (PS00041, PR00032).",
        "",
        f"## Homologous superfamilies ({len(superfamilies)})",
        "",
        "The card makes a homologous-superfamily entry `conditional` by default; decision 39 confirmed the proposed roles,",
        f"so each keeps its role, and {DECISION_42} (question 3) keeps all fourteen InterPro entries as they are, the seven whose role is",
        "not `conditional` included (marked below)."
        + (
            f" The table also holds {', '.join(row['accession'] for row in resolved_superfamilies)}, the superfamily that stands for the"
            f" obsolete {', '.join(row['replaces'] for row in resolved_superfamilies)} (question 1 above), `conditional`."
            if resolved_superfamilies
            else ""
        ),
        "",
        "| accession | current name | confirmed role | flags |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {row['accession']} | {_md(row['current_name'])} | {row['tf_role']}{' (not conditional, kept)' if row['tf_role'] != 'conditional' else ''} | {row['flags'] or '-'} |"
        for row in superfamilies
    ]
    renamed = [row for row in rows if "name_differs" in row["issues"].split(";")]
    lines += [
        "",
        f"## Names that differ from the current release ({len(renamed)})",
        "",
        "The list's name (`name_user`, kept verbatim) and the release's (`current_name`). A difference of case or of",
        "a trailing `*` is not one. The accession is what is matched; the names are for reading.",
        "",
        "| accession | the list's name | current name |",
        "|---|---|---|",
    ]
    lines += [f"| {row['accession']} | {_md(row['name_user'])} | {_md(row['current_name'])} |" for row in renamed]
    types: dict[tuple[str, str], int] = {}
    for row in rows:
        types[(row["db"], row["entry_type"])] = types.get((row["db"], row["entry_type"]), 0) + 1
    lines += [
        "",
        "## Entry types and Pfam clans",
        "",
        "| database | type | entries |",
        "|---|---|---|",
    ]
    lines += [f"| {db} | {kind} | {count} |" for (db, kind), count in sorted(types.items())]
    pfam_rows = [row for row in rows if row["db"] == "Pfam"]
    with_clan = [row for row in pfam_rows if row["pfam_clan"]]
    integrated_in_list = sorted(
        {row["accession"] for row in pfam_rows if row["integrated_in"] and any(r["accession"] == row["integrated_in"] for r in rows)}
    )
    pfam_renamed = sum(1 for row in pfam_rows if "name_differs" in row["issues"].split(";"))
    lines += [
        "",
        f"All {len(pfam_rows)} Pfam accessions are Pfam {PFAM_RELEASE} families; the description of {len(pfam_rows) - pfam_renamed}",
        f"is the list's name (case aside); {len(with_clan)} belong to a clan (`pfam_clan`, the clan accession of `pfam_a.dat`: the clan names",
        f"are not in the install). {len(integrated_in_list)} are integrated in an InterPro entry of the list (`integrated_in`):",
        "the annotator counts such a pair as one family on a protein and lists both entries.",
    ]
    families = tf_families(rows)
    mixed = [family for family in families if len({member["tf_role"] for member in family}) > 1]
    lines += ["", f"## One family, several roles ({len(mixed)})", ""]
    if mixed:
        lines += [
            "List entries the release ties into one family (a Pfam family integrated in a listed InterPro entry, or in an entry",
            "or subfamily that a row matches through) whose roles differ. On a protein the",
            "family's role is the strongest role among the entries that matched it (`dbd`, then `coregulator`, then `conditional`);",
            "each entry keeps its own count. A protein that matches only a `conditional` Pfam family of such a family still matches",
            "the family's InterPro entry through the entry that integrates it, so the family is `dbd` on it.",
            "",
            "| family | entries (role) |",
            "|---|---|",
        ]
        for family in mixed:
            lines.append(
                f"| {family[0]['accession']} | " + ", ".join(f"{m['accession']} ({m['tf_role']})" for m in family) + " |"
            )
    else:
        lines.append("None.")
    lines += ["", "## The list and its sources", ""]
    if table_1 is not None:
        # the paper's table and the workbook name the accessions of their day: a resolved row is compared under the one it replaces
        listed = {row["replaces"] or row["accession"]: row for row in rows if row["source"] in ("Shelest2017", PI_SOURCE)}
        in_table = dict(table_1)
        missing = [accession for accession in listed if accession not in in_table]
        absent = [accession for accession in in_table if accession not in listed]
        differs = [(a, in_table[a], listed[a]["name_user"]) for a in listed if a in in_table and in_table[a] != listed[a]["name_user"]]
        order = [a for a in listed if a in in_table] == [a for a in in_table if a in listed]
        lines += [
            "Shelest 2017 (Front. Genet. 8:53, doi:10.3389/fgene.2017.00053, PMID 28523015, CC BY), Table 1 \"TF-type",
            f"DNA-binding domains typically found in fungal species\": {len(table_1)} accessions; the list's Shelest",
            f"sheet holds {len(listed)}{', in the table' + chr(39) + 's order' if order else ', in another order'}.",
            "",
            f"- In the list and not in Table 1: {', '.join(missing) or 'none'}"
            + "".join(
                f" ({accession}: the paper's full text {'names it elsewhere' if in_text.get(accession) else 'does not name it'}; "
                "its Table S9, \"List of DNA-binding domains used for the definition of TFs\", could not be fetched here, so the "
                + (
                    f"paper's own list is not checked. Decided ({DECISION_42}, question 2): the PI's own addition, kept, source `{PI_SOURCE}`)"
                    if accession in PI_OWN_ADDITIONS
                    else "source of this entry is not verified)"
                )
                for accession in missing
            ),
            f"- In Table 1 and not in the list: {', '.join(absent) or 'none'}",
            f"- Names the PI expanded or shortened ({len(differs)}): "
            + "; ".join(f"{a} \"{_md(t)}\" -> \"{_md(u)}\"" for a, t, u in differs),
        ]
    lines += [
        "- MycoCosm sheet: 109 Pfam families of MycoCosm's \"Transcription Factors\" view (JGI). The page the PI read was",
        "  not reached here (MycoCosm needs a login); every name is Pfam's own description, and Pfam is CC0.",
        "",
        "## Transposable-element families (`te_domains.tsv`)",
        "",
        "A `te_confusable` DBD does not make a protein a transcription factor when the protein also matches one of these",
        f"families. They are chosen by a recorded query, not by hand: {_md(TE_QUERY)}.",
        f"{len(te_kept)} families are kept. By {DECISION_42} (question 4) the list stays as the recorded query built it, and",
        f"{DECISION_48} (card T401) takes that answer for the PI's confirmation: `curation_status` is `{TE_STATUS}` on every",
        f"row. Left out by the query's exclusions ({len(te_excluded)}):",
        "",
        "| accession | description | why |",
        "|---|---|---|",
    ]
    lines += [f"| {a} | {_md(d)} | {_md(w)} |" for a, d, w in te_excluded]
    included = [row for row in regulators if row["selection"] == "included"]
    excluded = [row for row in regulators if row["selection"] == "excluded"]
    lines += [
        "",
        "## Known regulators (`known_regulators.tsv`)",
        "",
        f"From the pack's seed names (card B02, lines 19-24), by a recorded rule: {_md(SELECTION_RULE)}. Each kept entry is",
        "pinned by accession, entry version, sequence version and sequence key (UniSave at that entry version);",
        "`funsuite setup --tools tf_known_regulators` downloads exactly those sequences and builds the DIAMOND database.",
        "",
        "| seed | class | kept | left out |",
        "|---|---|---|---|",
    ]
    by_rule = [row for row in included if row["reason"].startswith("the rule")]
    for seed in SEEDS:
        kept = [
            row["uniprot_acc"] + ("" if row in by_rule else " (added)") for row in included if row["seed"] == seed.name
        ]
        out = [row["uniprot_acc"] for row in excluded if row["seed"] == seed.name]
        lines.append(f"| {seed.name} | {seed.regulator_class} | {len(kept)} ({', '.join(kept) or '-'}) | {len(out)} |")
    unsourced = [seed.name for seed in SEEDS if not any(row["seed"] == seed.name for row in by_rule)]
    lines += [
        "",
        f"**Not sourced by the rule:** {', '.join(unsourced) or 'none'}. "
        + (
            "No reviewed entry carries experimental evidence in its FUNCTION comment: UniProt describes the protein as "
            "a regulator from other evidence."
            if unsourced
            else ""
        ),
        "",
        f"**Added by the board ({DECISION_42}, question 5; `curation_status` `{CONFIRMED}`, the other rows are `{RULE_REGULATOR_STATUS}`):**",
        "",
    ]
    for addition in REGULATOR_ADDITIONS:
        row = next(r for r in included if r["uniprot_acc"] == addition.accession)
        lines.append(
            f"- {addition.seed}: {addition.accession} ({row['entry_name']}, {_md(row['organism'])}; entry version "
            f"{row['entry_version']}, sequence version {row['sequence_version']}, {row['length']} residues), citation "
            f"{addition.citation.replace(';', ' and ')}. The papers, checked on 2026-10-22 against the entry's own references "
            "in UniProtKB and the abstracts in PubMed:"
        )
        lines += [f"  - {_md(paper)}" for paper in addition.papers]
    lines += [
        "",
        "The rest of question 5 (every characterized ortholog or one organism per seed; the optional `funregulation` lists",
        "the pack mentions) has no recommendation written and stays as built: every characterized ortholog the rule keeps is",
        f"listed, and no other list is read. The rule's rows carry `{RULE_REGULATOR_STATUS}`: the table was read gene by gene,",
        "seed by seed, and the entries the rule keeps or leaves out were kept as built. Only the row a decision added is",
        "`confirmed`.",
        "",
        "Left out, with the reason:",
        "",
        "| seed | accession | organism | reason |",
        "|---|---|---|---|",
    ]
    lines += [f"| {r['seed']} | {r['uniprot_acc']} | {_md(r['organism'])} | {_md(r['reason'])} |" for r in excluded]
    lines += [
        "",
        "## Licences",
        "",
        "Shelest 2017 is CC BY (Europe PMC's licence field of PMC5415576 and the article's licence statement). Pfam is",
        "CC0 (Pfam 38.0 release notes). InterPro's names and types are copied under InterPro's terms (\"This manual and",
        "the accompanying database may be copied and redistributed freely, without advance permission, provided that",
        "this Copyright statement is reproduced with each copy\", InterPro 110.0 release notes; the statement is in the",
        "resources' README). UniProtKB is CC BY 4.0; only accessions, versions, names and sequence keys are committed,",
        "never a sequence. The PI's workbook is project data.",
        "",
    ]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--pack", required=True, type=Path, help="the pack's resources/tf directory")
    parser.add_argument("--interproscan", type=Path, default=None, help="the InterProScan 6 install (default: the managed one)")
    parser.add_argument("--cache", type=Path, default=Path("tf_build_cache"), help="where the UniProt answers are cached")
    parser.add_argument("--shelest-xml", type=Path, default=None, help="Europe PMC full text of PMC5415576 (optional)")
    parser.add_argument(
        "--interpro-tree",
        type=Path,
        default=None,
        help=f"InterPro {INTERPRO_DATA_VERSION}'s {INTERPRO_TREE_FILE} (default: fetched once into --cache); checked against the pinned size and sha256",
    )
    parser.add_argument(
        "--reuse-known-regulators",
        action="store_true",
        help="read the committed known_regulators.tsv instead of asking UniProt (and leave it as it is): a change of the domain list "
        "alone does not need the regulators queried again, and UniProt's entry versions have moved on",
    )
    args = parser.parse_args(argv)

    install = args.interproscan or interproscan_dir()
    entries = json.loads((install / "data" / "interpro" / INTERPRO_DATA_VERSION / "entries.json").read_text(encoding="utf-8"))
    pfam = read_pfam_dat(install / "data" / "pfam" / PFAM_RELEASE / "pfam_a.dat")
    with (args.pack / PACK_TSV).open(encoding="utf-8") as handle:
        pack_rows = list(csv.DictReader(handle, delimiter="\t"))
    workbook = HERE / WORKBOOK
    if hashlib.sha256(workbook.read_bytes()).digest() != hashlib.sha256((args.pack / WORKBOOK).read_bytes()).digest():
        raise SystemExit(f"{workbook} is not the pack's workbook")
    check_workbook(pack_rows, workbook)

    tree_bytes = (
        args.interpro_tree.read_bytes()
        if args.interpro_tree
        else _get(INTERPRO_RELEASES.format(release=INTERPRO_DATA_VERSION, file=INTERPRO_TREE_FILE), args.cache)
    )
    tree = read_interpro_tree(tree_bytes)
    rows = validate(pack_rows, entries, pfam, tree)
    if sum(1 for row in rows if row["tf_role"] == DBD) != 86 or len(rows) != 189:
        raise SystemExit("the workbook's list no longer has its 189 accessions and 86 dbd entries")
    if [row["replaces"] or row["accession"] for row in rows] != [row["accession"] for row in pack_rows]:
        raise SystemExit("the list no longer follows the workbook row for row (accession, or the accession a row replaces)")
    signatures, signature_checks = signature_rows(install, entries, tree=tree)
    listed_below = {a for row in (*rows, *signatures) for a in row["subfamilies"].split(";") if a}
    judged_below = {child for row in (*rows, *signatures) for home in row["match_accessions"].split(";") for child in descendants(home, tree)}
    if stale := sorted(set(SUBFAMILIES_LEFT_OUT) - judged_below):
        raise SystemExit(f"SUBFAMILIES_LEFT_OUT names {', '.join(stale)}, which lie below no entry of the list in InterPro {INTERPRO_DATA_VERSION}")
    if stale := sorted(set(SUBFAMILIES_FUNCTION_NOT_STATED) - listed_below):
        raise SystemExit(f"SUBFAMILIES_FUNCTION_NOT_STATED names {', '.join(stale)}, which no row matches through")
    if both := sorted(listed_below & {row["accession"] for row in (*rows, *signatures)}):
        raise SystemExit(f"{', '.join(both)}: a subfamily of one row is another row of the list; decide which role it takes")
    if twice := sorted({row["accession"] for row in rows} & {row["accession"] for row in signatures}):
        raise SystemExit(f"{', '.join(twice)}: a row of the workbook and an addition after it name the same accession")
    write_tsv(HERE / "tf_domains.tsv", TF_DOMAIN_COLUMNS, [*rows, *signatures])
    te_kept, te_excluded = te_rows(pfam)
    write_tsv(HERE / "te_domains.tsv", TE_DOMAIN_COLUMNS, te_kept)
    if args.reuse_known_regulators:
        regulators = committed_regulator_rows()
    else:
        regulators = known_regulator_rows(args.cache)
        write_tsv(HERE / "known_regulators.tsv", KNOWN_REGULATOR_COLUMNS, regulators)
    table_1 = shelest_table_1(args.shelest_xml) if args.shelest_xml else None
    in_text = (
        {(row["replaces"] or row["accession"]): shelest_text_mentions(args.shelest_xml, row["replaces"] or row["accession"]) for row in rows}
        if args.shelest_xml
        else {}
    )
    VALIDATION_DOC.write_text(
        validation_doc(rows, table_1, in_text, te_kept, te_excluded, regulators, signatures, signature_checks, entries, tree),
        encoding="utf-8",
    )
    print(
        f"tf_domains.tsv {len(rows) + len(signatures)} rows ({len(rows)} of the workbook, {sum(1 for row in rows if row['replaces'])} of them "
        f"under the valid accession of an obsolete one, {len(signatures)} signatures added); "
        f"te_domains.tsv {len(te_kept)}; known_regulators.tsv {len(regulators)} "
        f"({sum(1 for r in regulators if r['selection'] == 'included')} included"
        + (", the committed file reused, not rewritten" if args.reuse_known_regulators else "")
        + ")"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
