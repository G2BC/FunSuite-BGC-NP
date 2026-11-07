"""Chemical Structure structure routing: the approved mapping of tool labels to core-enzyme classes, and the G3 lists (T228).

This module is **data**: the tables the user approved on 2026-10-08 (card T226, the 29 answers; decision D8) in
``docs/chemical_structure_routing_mapping.md``, which stays the authority for the class names and the route of every
class. It holds one row per row id of that file: the 26 canonical classes (``CC-01`` to ``CC-26``), the 103
antiSMASH 8.0.4 rules (``AS-001`` to ``AS-103``), the 32 FunBGCeX 1.0.1 labels (``FB-01`` to ``FB-32``), the 7 f-BGM
families and ``Other`` (``FG-01`` to ``FG-08``), and the lists of gate G3: the MIBiG accessions of iterative fungal
NRPS (``IT-01`` to ``IT-14``, table G3a) and the FunBGCs ids (``FBGC-01`` to ``FBGC-11``, table G3b). The label
rows are the labels the routing tools write (the ``label`` of a ``CoreSourceLabel``, T227); a label with no row is
never silently a class: :func:`classify_label` returns ``None`` and the router makes the core ``REVIEW`` with
``unclassified_label`` (decision item 7).

``tests/test_routing_mapping.py`` keeps this module and the approved file equal row for row (it parses the file),
and checks every rule of a committed snapshot of antiSMASH 8.0.4's rule files, every FunBGCeX label and every f-BGM
family against it (the D8 test). Nothing here reads a file, runs a tool or opens the network. The module is imported
by :mod:`funsuite_bgc_np.structure_routing`; it imports nothing from the package.

The two digests, :data:`MAPPING_SHA256` and :data:`ITERATIVE_LIST_SHA256`, are over a canonical JSON form of the
tables, and a Chemical Structure report records them (``routing``), so a report says which table classified it.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass

#: The names the three routing tools carry in ``CoreSourceLabel.tool`` (``routing_evidence.TOOL_*``).
TOOL_ANTISMASH = "antiSMASH"
TOOL_FUNBGCEX = "FunBGCeX"
TOOL_FBGM = "f-BGM"
ROUTING_TOOLS = (TOOL_ANTISMASH, TOOL_FUNBGCEX, TOOL_FBGM)

#: Where the approved tables are (the authority), and when and how they were approved.
MAPPING_SOURCE = "docs/chemical_structure_routing_mapping.md"
MAPPING_APPROVAL = "2026-10-08, card T226 (the 29 answers)"

ROUTES = ("A_ASSEMBLE", "A_PARTIAL", "B_HOMOLOGY", "B_CLASS", "REVIEW", "SKIP")

#: How a class's route depends on more than the class (``CanonicalClass.condition``): an NRPS core is
#: ``A_ASSEMBLE`` only when gates G1 to G6 pass, a fungal RiPP core is ``A_PARTIAL`` only with a precursor ORF.
CONDITION_GATES = "gates"
CONDITION_PRECURSOR = "precursor"

#: The antiSMASH rule levels (``strict`` and ``relaxed`` are antiSMASH's ``--hmmdetection-strictness`` files, ``loose``
#: the rules only that level adds, inactive at the default ``relaxed``).
LEVEL_STRICT, LEVEL_RELAXED, LEVEL_LOOSE = "strict", "relaxed", "loose"

#: Status of an entry of the G3 lists. Only ``active`` entries are matched.
STATUS_ACTIVE, STATUS_INACTIVE, STATUS_EXCLUDED, STATUS_NOT_LISTED = "active", "inactive", "excluded", "not_listed"

#: A label that nominates an iterative-risk NRPS by itself (decision item 13): antiSMASH's ``NRP-metallophore``.
G3_LABEL_NOMINATORS = ((TOOL_ANTISMASH, "NRP-metallophore"),)


@dataclass(frozen=True)
class CanonicalClass:
    """One canonical class (``CC-xx``): its name, whether it forms the product's scaffold, the route it gets alone.

    ``route`` is the route of a core of this class before the locus roll-up; ``condition`` says when it needs more
    than the class (:data:`CONDITION_GATES`, :data:`CONDITION_PRECURSOR`). A class that is not ``scaffold`` is left
    out of the roll-up whenever a scaffold-forming core exists (decision D5, item 18).
    """

    row_id: str
    name: str
    scaffold: bool
    route: str
    condition: str | None = None


@dataclass(frozen=True)
class LabelRow:
    """One tool label (``AS-xxx`` / ``FB-xx`` / ``FG-xx``) and the canonical class or classes it stands for.

    ``classes`` has one name, except ``isocyanide-nrp`` (an ICS core plus an NRPS-like core): each class is a
    class of the protein. ``level`` is set for antiSMASH rules only.
    """

    row_id: str
    tool: str
    label: str
    classes: tuple[str, ...]
    level: str | None = None


@dataclass(frozen=True)
class IterativeNrpsEntry:
    """One candidate of table G3a (``IT-xx``): an iterative fungal NRPS known from MIBiG, or not matchable.

    ``accessions`` are bare MIBiG accessions (no ``.N`` version); only an entry whose ``status`` is ``active`` is
    matched (``inactive``: not in the shipped KnownClusterBlast 4.0 database yet; ``excluded``: unverified;
    ``not_listed``: no MIBiG accession). ``references`` are the PMIDs and DOIs the approved file cites.
    """

    row_id: str
    compound: str
    enzyme: str
    organism: str
    accessions: tuple[str, ...]
    in_shipped_database: bool
    references: tuple[str, ...]
    confidence: str
    status: str

    @property
    def active(self) -> bool:
        return self.status == STATUS_ACTIVE


@dataclass(frozen=True)
class FunbgcsEntry:
    """One entry of table G3b (``FBGC-xx``): a FunBGCs id (``FBGC#####``, FunBGCeX's "Similar BGC") of an iterative NRPS."""

    row_id: str
    funbgcs_id: str
    compound: str
    enzyme: str
    organism: str
    status: str

    @property
    def active(self) -> bool:
        return self.status == STATUS_ACTIVE


# ==================================================================================================
# The tables (one row per row id of the approved file)
# ==================================================================================================

CLASSES: tuple[CanonicalClass, ...] = (
    CanonicalClass('CC-01', 'NRPS_MODULAR', True, 'A_ASSEMBLE', 'gates'),
    CanonicalClass('CC-02', 'NRPS_ITERATIVE', True, 'B_HOMOLOGY', None),
    CanonicalClass('CC-03', 'NRPS_LIKE', True, 'A_PARTIAL', None),
    CanonicalClass('CC-04', 'NRPS_BACTERIAL_TYPE', True, 'REVIEW', None),
    CanonicalClass('CC-05', 'PKS_HR', True, 'B_HOMOLOGY', None),
    CanonicalClass('CC-06', 'PKS_PR', True, 'B_HOMOLOGY', None),
    CanonicalClass('CC-07', 'PKS_NR', True, 'B_HOMOLOGY', None),
    CanonicalClass('CC-08', 'PKS_T1_UNRESOLVED', True, 'B_HOMOLOGY', None),
    CanonicalClass('CC-09', 'PKS_NRPS_FUSED', True, 'B_HOMOLOGY', None),
    CanonicalClass('CC-10', 'PKS_NRPS_MODULAR', True, 'REVIEW', None),
    CanonicalClass('CC-11', 'PKS_T3', True, 'B_HOMOLOGY', None),
    CanonicalClass('CC-12', 'PKS_BACTERIAL_TYPE', True, 'REVIEW', None),
    CanonicalClass('CC-13', 'TERPENE_SYNTHASE', True, 'B_CLASS', None),
    CanonicalClass('CC-14', 'TERPENE_PRECURSOR', False, 'SKIP', None),
    CanonicalClass('CC-15', 'INDOLE_DMATS', False, 'B_CLASS', None),
    CanonicalClass('CC-16', 'PT_TAILORING', False, 'REVIEW', None),
    CanonicalClass('CC-17', 'RIPP_FUNGAL', True, 'A_PARTIAL', 'precursor'),
    CanonicalClass('CC-18', 'RIPP_BACTERIAL_TYPE', True, 'REVIEW', None),
    CanonicalClass('CC-19', 'ICS', True, 'B_CLASS', None),
    CanonicalClass('CC-20', 'CDPS', True, 'B_CLASS', None),
    CanonicalClass('CC-21', 'PHOSPHONATE', True, 'B_CLASS', None),
    CanonicalClass('CC-22', 'OTHER_FUNGAL_REPORTED', True, 'B_CLASS', None),
    CanonicalClass('CC-23', 'OTHER_BACTERIAL_TYPE', True, 'REVIEW', None),
    CanonicalClass('CC-24', 'PRIMARY_OR_ACCESSORY', False, 'SKIP', None),
    CanonicalClass('CC-25', 'NO_CORE', False, 'SKIP', None),
    CanonicalClass('CC-26', 'OTHER', False, 'REVIEW', None),
)

ANTISMASH_RULES: tuple[LabelRow, ...] = (
    LabelRow('AS-001', TOOL_ANTISMASH, 'benzoxazole', ('PKS_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-002', TOOL_ANTISMASH, 'T1PKS', ('PKS_T1_UNRESOLVED',), 'strict'),
    LabelRow('AS-003', TOOL_ANTISMASH, 'T2PKS', ('PKS_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-004', TOOL_ANTISMASH, 'T3PKS', ('PKS_T3',), 'strict'),
    LabelRow('AS-005', TOOL_ANTISMASH, 'transAT-PKS', ('PKS_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-006', TOOL_ANTISMASH, 'hglE-KS', ('PKS_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-007', TOOL_ANTISMASH, 'prodigiosin', ('PKS_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-008', TOOL_ANTISMASH, 'PpyS-KS', ('PKS_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-009', TOOL_ANTISMASH, 'arylpolyene', ('PKS_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-010', TOOL_ANTISMASH, 'ladderane', ('PKS_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-011', TOOL_ANTISMASH, 'HR-T2PKS', ('PKS_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-012', TOOL_ANTISMASH, 'PUFA', ('PKS_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-013', TOOL_ANTISMASH, 'PKS-like', ('PKS_BACTERIAL_TYPE',), 'relaxed'),
    LabelRow('AS-014', TOOL_ANTISMASH, 'transAT-PKS-like', ('PKS_BACTERIAL_TYPE',), 'relaxed'),
    LabelRow('AS-015', TOOL_ANTISMASH, 'NRPS', ('NRPS_MODULAR',), 'strict'),
    LabelRow('AS-016', TOOL_ANTISMASH, 'CDPS', ('CDPS',), 'strict'),
    LabelRow('AS-017', TOOL_ANTISMASH, 'fungal_CDPS', ('CDPS',), 'strict'),
    LabelRow('AS-018', TOOL_ANTISMASH, 'RCDPS', ('CDPS',), 'strict'),
    LabelRow('AS-019', TOOL_ANTISMASH, 'thioamide-NRP', ('NRPS_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-020', TOOL_ANTISMASH, 'NAPAA', ('NRPS_ITERATIVE',), 'strict'),
    LabelRow('AS-021', TOOL_ANTISMASH, 'mycosporine', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-022', TOOL_ANTISMASH, 'NRP-metallophore', ('NRPS_MODULAR',), 'strict'),
    LabelRow('AS-023', TOOL_ANTISMASH, 'isocyanide-nrp', ('ICS', 'NRPS_LIKE'), 'strict'),
    LabelRow('AS-024', TOOL_ANTISMASH, 'NRPS-like', ('NRPS_LIKE',), 'relaxed'),
    LabelRow('AS-025', TOOL_ANTISMASH, 'lysine', ('PRIMARY_OR_ACCESSORY',), 'loose'),
    LabelRow('AS-026', TOOL_ANTISMASH, 'terpene', ('TERPENE_SYNTHASE',), 'strict'),
    LabelRow('AS-027', TOOL_ANTISMASH, 'terpene-precursor', ('TERPENE_PRECURSOR',), 'relaxed'),
    LabelRow('AS-028', TOOL_ANTISMASH, 'quinone_isoprenoid_chain', ('PRIMARY_OR_ACCESSORY',), 'loose'),
    LabelRow('AS-029', TOOL_ANTISMASH, 'oligosaccharide', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-030', TOOL_ANTISMASH, 'saccharide', ('PRIMARY_OR_ACCESSORY',), 'loose'),
    LabelRow('AS-031', TOOL_ANTISMASH, 'atropopeptide', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-032', TOOL_ANTISMASH, 'lanthipeptide-class-i', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-033', TOOL_ANTISMASH, 'lanthipeptide-class-ii', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-034', TOOL_ANTISMASH, 'lanthipeptide-class-iii', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-035', TOOL_ANTISMASH, 'lanthipeptide-class-iv', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-036', TOOL_ANTISMASH, 'lanthipeptide-class-v', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-037', TOOL_ANTISMASH, 'lipolanthine', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-038', TOOL_ANTISMASH, 'azole-containing-RiPP', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-039', TOOL_ANTISMASH, 'thioamitides', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-040', TOOL_ANTISMASH, 'linaridin', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-041', TOOL_ANTISMASH, 'cyanobactin', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-042', TOOL_ANTISMASH, 'glycocin', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-043', TOOL_ANTISMASH, 'lassopeptide', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-044', TOOL_ANTISMASH, 'sactipeptide', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-045', TOOL_ANTISMASH, 'bottromycin', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-046', TOOL_ANTISMASH, 'microviridin', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-047', TOOL_ANTISMASH, 'proteusin', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-048', TOOL_ANTISMASH, 'ranthipeptide', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-049', TOOL_ANTISMASH, 'redox-cofactor', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-050', TOOL_ANTISMASH, 'darobactin', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-051', TOOL_ANTISMASH, 'triceptide', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-052', TOOL_ANTISMASH, 'archaeal-RiPP', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-053', TOOL_ANTISMASH, 'epipeptide', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-054', TOOL_ANTISMASH, 'cyclic-lactone-autoinducer', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-055', TOOL_ANTISMASH, 'spliceotide', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-056', TOOL_ANTISMASH, 'RaS-RiPP', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-057', TOOL_ANTISMASH, 'fungal-RiPP', ('RIPP_FUNGAL',), 'strict'),
    LabelRow('AS-058', TOOL_ANTISMASH, 'guanidinotides', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-059', TOOL_ANTISMASH, 'crocagin', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-060', TOOL_ANTISMASH, 'methanobactin', ('RIPP_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-061', TOOL_ANTISMASH, 'RiPP-like', ('RIPP_BACTERIAL_TYPE',), 'relaxed'),
    LabelRow('AS-062', TOOL_ANTISMASH, 'RRE-containing', ('RIPP_BACTERIAL_TYPE',), 'relaxed'),
    LabelRow('AS-063', TOOL_ANTISMASH, 'fungal-RiPP-like', ('RIPP_FUNGAL',), 'loose'),
    LabelRow('AS-064', TOOL_ANTISMASH, 'polyhalogenated-pyrrole', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-065', TOOL_ANTISMASH, 'leupeptin', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-066', TOOL_ANTISMASH, 'resorcinol', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-067', TOOL_ANTISMASH, 'blactam', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-068', TOOL_ANTISMASH, '2dos', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-069', TOOL_ANTISMASH, 'amglyccycl', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-070', TOOL_ANTISMASH, 'aminocoumarin', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-071', TOOL_ANTISMASH, 'azoxy-crosslink', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-072', TOOL_ANTISMASH, 'azoxy-dimer', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-073', TOOL_ANTISMASH, 'cytokinin', ('OTHER_FUNGAL_REPORTED',), 'strict'),
    LabelRow('AS-074', TOOL_ANTISMASH, 'NI-siderophore', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-075', TOOL_ANTISMASH, 'ectoine', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-076', TOOL_ANTISMASH, 'NAGGN', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-077', TOOL_ANTISMASH, 'butyrolactone', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-078', TOOL_ANTISMASH, 'indole', ('INDOLE_DMATS',), 'strict'),
    LabelRow('AS-079', TOOL_ANTISMASH, 'lincosamides', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-080', TOOL_ANTISMASH, 'nucleoside', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-081', TOOL_ANTISMASH, 'phosphoglycolipid', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-082', TOOL_ANTISMASH, 'melanin', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-083', TOOL_ANTISMASH, 'furan', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-084', TOOL_ANTISMASH, 'hserlactone', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-085', TOOL_ANTISMASH, 'phenazine', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-086', TOOL_ANTISMASH, 'phosphonate', ('PHOSPHONATE',), 'strict'),
    LabelRow('AS-087', TOOL_ANTISMASH, 'other', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-088', TOOL_ANTISMASH, 'acyl_amino_acids', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-089', TOOL_ANTISMASH, 'PBDE', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-090', TOOL_ANTISMASH, 'polyyne', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-091', TOOL_ANTISMASH, 'betalactone', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-092', TOOL_ANTISMASH, 'tropodithietic-acid', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-093', TOOL_ANTISMASH, 'pyrrolidine', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-094', TOOL_ANTISMASH, 'nitropropanoic_acid', ('OTHER_FUNGAL_REPORTED',), 'strict'),
    LabelRow('AS-095', TOOL_ANTISMASH, 'opine-like-metallophore', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-096', TOOL_ANTISMASH, 'aminopolycarboxylic-acid', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-097', TOOL_ANTISMASH, 'isocyanide', ('ICS',), 'strict'),
    LabelRow('AS-098', TOOL_ANTISMASH, 'hydrogen-cyanide', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-099', TOOL_ANTISMASH, 'hydroxytropolone', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-100', TOOL_ANTISMASH, 'deazapurine', ('OTHER_BACTERIAL_TYPE',), 'strict'),
    LabelRow('AS-101', TOOL_ANTISMASH, 'phosphonate-like', ('PHOSPHONATE',), 'relaxed'),
    LabelRow('AS-102', TOOL_ANTISMASH, 'fatty_acid', ('PRIMARY_OR_ACCESSORY',), 'loose'),
    LabelRow('AS-103', TOOL_ANTISMASH, 'halogenated', ('PRIMARY_OR_ACCESSORY',), 'loose'),
)

FUNBGCEX_LABELS: tuple[LabelRow, ...] = (
    LabelRow('FB-01', TOOL_FUNBGCEX, 'PKS-NRPS', ('PKS_NRPS_FUSED',)),
    LabelRow('FB-02', TOOL_FUNBGCEX, 'NRPS-PKS', ('PKS_NRPS_FUSED',)),
    LabelRow('FB-03', TOOL_FUNBGCEX, 'NR-PKS', ('PKS_NR',)),
    LabelRow('FB-04', TOOL_FUNBGCEX, 'PR-PKS', ('PKS_PR',)),
    LabelRow('FB-05', TOOL_FUNBGCEX, 'HR-PKS', ('PKS_HR',)),
    LabelRow('FB-06', TOOL_FUNBGCEX, 'T3PKS', ('PKS_T3',)),
    LabelRow('FB-07', TOOL_FUNBGCEX, 'NRPS', ('NRPS_MODULAR',)),
    LabelRow('FB-08', TOOL_FUNBGCEX, 'chimeric TS', ('TERPENE_SYNTHASE',)),
    LabelRow('FB-09', TOOL_FUNBGCEX, 'TC (Class1)', ('TERPENE_SYNTHASE',)),
    LabelRow('FB-10', TOOL_FUNBGCEX, 'TC (SHC/OSC)', ('TERPENE_SYNTHASE',)),
    LabelRow('FB-11', TOOL_FUNBGCEX, 'TC (Tri5)', ('TERPENE_SYNTHASE',)),
    LabelRow('FB-12', TOOL_FUNBGCEX, 'TC (Pyr4)', ('TERPENE_SYNTHASE',)),
    LabelRow('FB-13', TOOL_FUNBGCEX, 'TC (UbiA)', ('TERPENE_SYNTHASE',)),
    LabelRow('FB-14', TOOL_FUNBGCEX, 'TC (PbcA)', ('TERPENE_SYNTHASE',)),
    LabelRow('FB-15', TOOL_FUNBGCEX, 'TC (AstC)', ('TERPENE_SYNTHASE',)),
    LabelRow('FB-16', TOOL_FUNBGCEX, 'TC (ABA3)', ('TERPENE_SYNTHASE',)),
    LabelRow('FB-17', TOOL_FUNBGCEX, 'TC (AsR6)', ('TERPENE_SYNTHASE',)),
    LabelRow('FB-18', TOOL_FUNBGCEX, 'TC (SalTPS)', ('TERPENE_SYNTHASE',)),
    LabelRow('FB-19', TOOL_FUNBGCEX, 'TC (VniA)', ('TERPENE_SYNTHASE',)),
    LabelRow('FB-20', TOOL_FUNBGCEX, 'TC (TriDTC)', ('TERPENE_SYNTHASE',)),
    LabelRow('FB-21', TOOL_FUNBGCEX, 'PT (UbiA)', ('PT_TAILORING',)),
    LabelRow('FB-22', TOOL_FUNBGCEX, 'PT (PaxC)', ('PT_TAILORING',)),
    LabelRow('FB-23', TOOL_FUNBGCEX, 'PT (DMATS)', ('INDOLE_DMATS',)),
    LabelRow('FB-24', TOOL_FUNBGCEX, 'PT (CosA)', ('PT_TAILORING',)),
    LabelRow('FB-25', TOOL_FUNBGCEX, 'PPPS', ('TERPENE_PRECURSOR',)),
    LabelRow('FB-26', TOOL_FUNBGCEX, 'RiPP PP', ('RIPP_FUNGAL',)),
    LabelRow('FB-27', TOOL_FUNBGCEX, 'RCDPS', ('CDPS',)),
    LabelRow('FB-28', TOOL_FUNBGCEX, 'ICS', ('ICS',)),
    LabelRow('FB-29', TOOL_FUNBGCEX, 'PEPM', ('PHOSPHONATE',)),
    LabelRow('FB-30', TOOL_FUNBGCEX, 'NRPS-like', ('NRPS_LIKE',)),
    LabelRow('FB-31', TOOL_FUNBGCEX, 'PKS-like', ('PKS_T1_UNRESOLVED',)),
    LabelRow('FB-32', TOOL_FUNBGCEX, 'ePLS', ('NRPS_ITERATIVE',)),
)

FBGM_LABELS: tuple[LabelRow, ...] = (
    LabelRow('FG-01', TOOL_FBGM, 'PKS', ('PKS_T1_UNRESOLVED',)),
    LabelRow('FG-02', TOOL_FBGM, 'NRPS', ('NRPS_MODULAR',)),
    LabelRow('FG-03', TOOL_FBGM, 'TC', ('TERPENE_SYNTHASE',)),
    LabelRow('FG-04', TOOL_FBGM, 'PT', ('PT_TAILORING',)),
    LabelRow('FG-05', TOOL_FBGM, 'PKS-NRPS', ('PKS_NRPS_FUSED',)),
    LabelRow('FG-06', TOOL_FBGM, 'TS-chimeric', ('TERPENE_SYNTHASE',)),
    LabelRow('FG-07', TOOL_FBGM, 'PPPS', ('TERPENE_PRECURSOR',)),
    LabelRow('FG-08', TOOL_FBGM, 'Other', ('NO_CORE',)),
)

#: Gate G3, table G3a: iterative fungal NRPS by MIBiG accession (decision D9, items 12 to 17).
ITERATIVE_NRPS_MIBIG: tuple[IterativeNrpsEntry, ...] = (
    IterativeNrpsEntry('IT-01', 'enniatin', 'ESYN1 (esyn1, CAA79245.2, 3,131 aa; 2 modules for a 6-residue ring)', 'Fusarium equiseti (MIBiG taxonomy; the cited gene paper, PMID 8483420, is titled Fusarium scirpi)', ('BGC0000342',), True, ('PMID 12209259', 'doi:10.1007/s00203-002-0451-1', 'PMID 8483420', 'doi:10.1111/j.1365-2958.1993.tb01181.x'), 'shown biochemically', 'active'),
    IterativeNrpsEntry('IT-02', 'beauvericin', 'BbBEAS (ACI30655.1, 3,189 aa; 2 modules for a 6-residue ring)', 'Beauveria bassiana', ('BGC0000313',), True, ('PMID 18804027', 'doi:10.1016/j.chembiol.2008.07.011'), 'shown in vivo (knock-out + heterologous expression); recursion inferred from 2 modules vs 6 ring residues', 'active'),
    IterativeNrpsEntry('IT-03', 'bassianolide', 'BbBSLS (ACR78148.1, 3,146 aa; 2 modules for an 8-residue ring)', 'Beauveria bassiana', ('BGC0000312',), True, ('PMID 19285149', 'doi:10.1016/j.fgb.2009.03.001'), 'shown in vivo (knock-out); recursion inferred / predicted', 'active'),
    IterativeNrpsEntry('IT-04', 'epsilon-poly-L-lysine', 'Epls (BBU42014.1, 1,297 aa; one A domain + terminal C-C-C)', 'Epichloe festucae', ('BGC0002174',), True, ('PMID 32106587', 'doi:10.3390/molecules25051032'), 'shown in vivo (product length vs architecture); mechanism not tested in vitro', 'active'),
    IterativeNrpsEntry('IT-05', 'dimethylcoprogen', 'AaNPS6 (AFN69082.1, 1,776 aa)', 'Alternaria alternata', ('BGC0001249',), True, ('PMID 23438010', 'doi:10.1111/mpp.12021', 'PMID 34094397', 'doi:10.1039/d0sc03627g'), 'proposed', 'active'),
    IterativeNrpsEntry('IT-06', 'metachelin A/B/C, dimerumic acid (+ 11-mannoside)', 'MrSidD (MAA_05334, 1,800 aa)', 'Metarhizium robertsii', ('BGC0002710',), True, ('PMID 34899665', 'doi:10.3389/fmicb.2021.783609'), 'proposed', 'active'),
    IterativeNrpsEntry('IT-07', 'epichloenin A (two entries)', 'SidN (AET13875.1 / AET13879.1, 4,690 aa; MIBiG lists 3 modules: Gly, Gln, AMHO)', 'Epichloe festucae', ('BGC0001250', 'BGC0001251'), True, ('PMID 23658520', 'doi:10.1371/journal.ppat.1003332'), 'proposed', 'active'),
    IterativeNrpsEntry('IT-08', 'ferricrocin (SidC)', 'SidC / A. nidulans ferricrocin synthetase', 'Aspergillus nidulans', ('BGC0002884',), False, ('PMID 12828635', 'doi:10.1046/j.1365-2958.2003.03586.x', 'doi:10.1186/1471-2148-8-328', 'PMID 19055762'), 'proposed', 'inactive'),
    IterativeNrpsEntry('IT-09', 'desferriferrichrome', 'ferrichrome synthetase', 'Arthrobotrys oligospora', ('BGC0003130',), False, ('doi:10.1007/s11274-023-03840-9',), 'proposed', 'inactive'),
    IterativeNrpsEntry('IT-10', 'beauvericin (F. fujikuroi)', 'BEA1 (3,135 aa; 61.6% identical to BbBEAS)', 'Fusarium fujikuroi IMI 58289', ('BGC0003047',), False, ('doi:10.1111/1462-2920.13576',), 'shown in vivo (knock-out); same family as IT-02', 'inactive'),
    IterativeNrpsEntry('IT-11', 'ferrichrome (A. oryzae)', 'ORF ctg1_orf000000 (1,825 aa, from patent JP2003125779A)', 'Aspergillus oryzae', ('BGC0000900',), True, (), 'unverified', 'excluded'),
    IterativeNrpsEntry('IT-12', 'ferrichrome (A. niger)', 'ORFs ctg1_orf000000 / ctg1_orf00001 (3,146 and 3,183 aa, from patent sequence DJ389528.1)', 'Aspergillus niger', ('BGC0000901',), True, ('PMID 25062661', 'doi:10.1093/bfgp/elu026'), 'unverified', 'excluded'),
    IterativeNrpsEntry('IT-13', 'PF1022A (cyclooctadepsipeptide)', 'PFSYN, 350 kDa', 'Mycelia sterilia (as named in the paper)', (), False, ('PMID 10751395', 'doi:10.1074/jbc.M001084200'), 'shown biochemically', 'not_listed'),
    IterativeNrpsEntry('IT-14', 'fusarinine C / triacetylfusarinine C', 'SidD (FunBGCs PROT003271, 2,083 aa)', 'Aspergillus fumigatus Af293', (), False, ('PMID 34094397', 'doi:10.1039/d0sc03627g'), 'shown biochemically', 'not_listed'),
)

#: Gate G3, table G3b: iterative NRPS by FunBGCs id (item 14); ``FBGC00372`` (SidA only, no NRPS) is not listed.
ITERATIVE_NRPS_FUNBGCS: tuple[FunbgcsEntry, ...] = (
    FunbgcsEntry('FBGC-01', 'FBGC00379', 'enniatin', 'ESYN', 'Fusarium oxysporum f. sp. cucumerinum', 'active'),
    FunbgcsEntry('FBGC-02', 'FBGC00384', 'beauvericin', 'BEA1', 'Fusarium fujikuroi IMI 58289', 'active'),
    FunbgcsEntry('FBGC-03', 'FBGC00075', 'beauvericin', 'FpBEAS', 'Fusarium proliferatum LF061', 'active'),
    FunbgcsEntry('FBGC-04', 'FBGC00391', 'beauvericin', 'BbBeas', 'Beauveria bassiana ATCC 7159', 'active'),
    FunbgcsEntry('FBGC-05', 'FBGC00390', 'bassianolide', 'BbBSLS', 'Beauveria bassiana ATCC 7159', 'active'),
    FunbgcsEntry('FBGC-06', 'FBGC00374', 'triacetylfusarinine C / hydroxyferricrocin', 'SidD', 'Aspergillus fumigatus Af293', 'active'),
    FunbgcsEntry('FBGC-07', 'FBGC00373', 'triacetylfusarinine C / hydroxyferricrocin', 'SidC', 'Aspergillus fumigatus Af293', 'active'),
    FunbgcsEntry('FBGC-08', 'FBGC00372', 'triacetylfusarinine C / hydroxyferricrocin', 'SidA only (L-ornithine N5-monooxygenase, PROT003265, 501 aa; no NRPS)', 'Aspergillus fumigatus Af293', 'not_listed'),
    FunbgcsEntry('FBGC-09', 'FBGC00604', 'basidioferrin', 'CsNPS2', 'Gelatoporia subvermispora B', 'active'),
    FunbgcsEntry('FBGC-10', 'FBGC00613', 'coprinoferrin', 'Cpf1', 'Coprinopsis cinerea okayama7#130', 'active'),
    FunbgcsEntry('FBGC-11', 'FBGC00614', 'epsilon-poly-L-lysine', 'Epls', 'Epichloe festucae Fl1', 'active'),
)


# ==================================================================================================
# Lookups and digests
# ==================================================================================================

CLASS_BY_NAME: dict[str, CanonicalClass] = {c.name: c for c in CLASSES}
LABELS: dict[str, tuple[LabelRow, ...]] = {
    TOOL_ANTISMASH: ANTISMASH_RULES,
    TOOL_FUNBGCEX: FUNBGCEX_LABELS,
    TOOL_FBGM: FBGM_LABELS,
}


def _fold(label: str) -> str:
    """A label as compared when it is not found exactly: case-folded, runs of white space collapsed."""
    return " ".join(label.split()).casefold()


_BY_LABEL: dict[str, dict[str, LabelRow]] = {tool: {row.label: row for row in rows} for tool, rows in LABELS.items()}
_BY_FOLDED: dict[str, dict[str, LabelRow]] = {
    tool: {_fold(row.label): row for row in rows} for tool, rows in LABELS.items()
}


def classify_label(tool: str, label: str) -> LabelRow | None:
    """The row of ``tool``'s ``label``, or ``None`` when the approved table has none (never a guessed class).

    The label is looked up as the tool wrote it, then folded (case, white space). The router turns ``None`` into a
    ``REVIEW`` core with the reason ``unclassified_label`` and a ``chemical_structure_warnings`` entry (decision item 7).
    """
    exact = _BY_LABEL.get(tool, {}).get(label)
    return exact if exact is not None else _BY_FOLDED.get(tool, {}).get(_fold(label))


def class_of(name: str) -> CanonicalClass:
    """The :class:`CanonicalClass` called ``name`` (``KeyError`` for a name the approved table does not have)."""
    return CLASS_BY_NAME[name]


def _digest(payload: object) -> str:
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


#: sha256 of the canonical JSON of the class table and the three label tables: which mapping classified a report.
MAPPING_SHA256 = _digest(
    {
        "classes": [asdict(row) for row in CLASSES],
        "antismash": [asdict(row) for row in ANTISMASH_RULES],
        "funbgcex": [asdict(row) for row in FUNBGCEX_LABELS],
        "fbgm": [asdict(row) for row in FBGM_LABELS],
    }
)
#: sha256 of the canonical JSON of the two G3 lists (including the inactive and excluded entries).
ITERATIVE_LIST_SHA256 = _digest(
    {
        "mibig": [asdict(row) for row in ITERATIVE_NRPS_MIBIG],
        "funbgcs": [asdict(row) for row in ITERATIVE_NRPS_FUNBGCS],
        "labels": [list(pair) for pair in G3_LABEL_NOMINATORS],
    }
)


def active_mibig_accessions() -> frozenset[str]:
    """The bare MIBiG accessions G3 matches (the ``active`` entries of table G3a)."""
    return frozenset(acc for entry in ITERATIVE_NRPS_MIBIG if entry.active for acc in entry.accessions)


def active_funbgcs_ids() -> frozenset[str]:
    """The FunBGCs ids G3 matches (the ``active`` entries of table G3b)."""
    return frozenset(entry.funbgcs_id for entry in ITERATIVE_NRPS_FUNBGCS if entry.active)
