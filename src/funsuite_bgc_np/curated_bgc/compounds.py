"""``compounds.tsv`` and ``compound_conflicts.tsv``: the compound structure table of the curated BGC reference tables (T597).

FunBGCs records one "representative metabolite" NAME per entry and no structure; MIBiG records structures for most compounds of its
active entries and for many of its retired ones. This module joins every compound the two sources name into one row per distinct
compound and gives it the best structure the sources hold, with the source stated (board decision 68, D-C3 and D-C4):

======================  ==============================================================================================================
``structure_source``    where the structure comes from
======================  ==============================================================================================================
``mibig``               the SMILES MIBiG curates for the compound in an ACTIVE entry
``mibig_retired``       the SMILES of a RETIRED entry (a dictionary and corroboration; never the only basis of a label)
``pubchem_cid``         the structure behind a PubChem CID that MIBiG records for the compound (``databaseIds``)
``pubchem_name``        the structure of the one skeleton a PubChem search by the compound's NAME finds (at setup, never at run time)
``none``                no structure, with a ``reason``
======================  ==============================================================================================================

**A name is resolved only when it names one skeleton.** PubChem's answer to a name is used only if every compound it lists has the
same skeleton (the first block of the InChIKey); a name that lists several skeletons is ``ambiguous_skeleton``, one it does not know
is ``not_found``, and a name the versioned list ``resources/curated_bgc/compound_name_rules.yaml`` marks as no single compound (a
family or class, a polymer, several compounds joined in one cell, a sequence record's title) is not asked at all
(:class:`NameRules`). The maintainers' ``resources/curated_bgc/synonyms.tsv`` (:class:`SynonymTable`) says which name or CID to ask
PubChem for a name it misses. The name rules are ``reviewed``; a synonym row carries its own status and is applied whatever it is.

**Every disagreement is shown.** Where two sources give a structure for the same compound (MIBiG's SMILES and its own PubChem CID,
MIBiG and PubChem by name, an active and a retired MIBiG entry, two active entries) and they differ, the compound carries
``structure_conflict`` (another skeleton) or ``stereo_discrepancy`` (the same skeleton, another stereochemistry) and a row of
``compound_conflicts.tsv`` gives both structures, their formulae and the Morgan-2 Tanimoto similarity. The structure kept follows the
order above; it is never chosen silently. The molecular formula, monoisotopic mass, InChI and InChIKey are RDKit's, computed from the
SMILES (the version is recorded in the manifest), never typed or copied from a database.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

from ..defaults import TOOL_DEFAULTS
from . import pubchem as pubchem_mod
from .pubchem import PubchemRequest, PubchemResponse
from .records import (
    AGREEMENT_DIFFERENT,
    AGREEMENT_SAME_SKELETON,
    SOURCE_MIBIG,
    SOURCE_MIBIG_RETIRED,
    SOURCE_NONE,
    SOURCE_PUBCHEM_CID,
    SOURCE_PUBCHEM_NAME,
    STATUS_ACTIVE,
    STATUS_RETIRED,
    STRUCTURE_SOURCES,
    COMPOUND_COLUMNS,
    CONFLICT_COLUMNS,
    CompoundConflict,
    RELATION_SAME_LOCUS,
    CrosswalkRow,
    CuratedCompound,
    FunbgcsCluster,
    MibigEntry,
)

RULES_FILE = "compound_name_rules.yaml"
SYNONYMS_FILE = "synonyms.tsv"
SYNONYM_COLUMNS = ("name", "pubchem_name", "pubchem_cid", "note", "curation_status")

#: The reasons a compound has no structure (``reason``), besides the ids of the name rules.
REASON_NOT_FOUND = "not_found"
REASON_AMBIGUOUS = "ambiguous_skeleton"
REASON_REFUSED = "name_refused_by_pubchem"
REASON_UNREADABLE = "structure_not_readable"
REASON_NO_NAME_STRUCTURE = "no_structure_source"

_DASHES = dict.fromkeys(map(ord, "‐‑‒–—−﹘﹣－"), "-")
_PRIMES = {ord("′"): "'", ord("’"): "'", ord("ʼ"): "'"}


class StructureError(ValueError):
    """A SMILES that is not a compound RDKit can describe (it does not parse, holds a wildcard atom, has no InChI)."""


# --------------------------------------------------------------------------------------------------------------------
# Names


def display_name(name: str) -> str:
    """``name`` as the table shows and asks PubChem for it: Unicode-normalised (NFKC), every kind of space one space, the dash look-alikes
    and primes of typography plain, no outer space. Case is kept."""
    text = unicodedata.normalize("NFKC", name).translate(_DASHES).translate(_PRIMES)
    return re.sub(r"\s+", " ", text).strip()


def name_key(name: str) -> str:
    """The identity of a compound name (``compound_key``): :func:`display_name`, case-folded. ``Gliotoxin`` and ``gliotoxin`` are one compound."""
    return display_name(name).casefold()


def resource_path(name: str) -> Path:
    return Path(str(resources.files("funsuite_bgc_np") / "resources" / "curated_bgc" / name))


# --------------------------------------------------------------------------------------------------------------------
# The versioned lists: name rules and the maintainers' synonyms


@dataclass(frozen=True)
class NameRule:
    """A name that is not one compound: ``pattern`` (a regular expression searched, case-insensitively, in the display name) and the
    ``reason`` code the compound gets (``id``)."""

    id: str
    description: str
    pattern: re.Pattern[str]
    examples: tuple[str, ...] = ()
    counter_examples: tuple[str, ...] = ()


@dataclass(frozen=True)
class NameRules:
    """``resources/curated_bgc/compound_name_rules.yaml``: the families, polymers, joined names and non-names that are never resolved by name.
    The first rule that matches decides. ``version`` is in the manifest; the file's sha256 too."""

    version: str
    curation_status: str
    rules: tuple[NameRule, ...]
    sha256: str

    @classmethod
    def load(cls, path: Path | None = None) -> NameRules:
        path = Path(path or resource_path(RULES_FILE))
        raw = path.read_bytes()
        data = yaml.safe_load(raw)
        rules = []
        for item in data["rules"]:
            if bool(item.get("pattern")) == bool(item.get("names")):
                raise ValueError(f"{path.name}: the rule {item.get('id')!r} has either a pattern or a list of names")
            pattern = item.get("pattern") or "^(?:" + "|".join(re.escape(display_name(name)) for name in item["names"]) + ")$"
            rules.append(
                NameRule(
                    id=item["id"],
                    description=" ".join(str(item["description"]).split()),
                    pattern=re.compile(pattern, re.IGNORECASE),
                    examples=tuple(item.get("examples") or ()),
                    counter_examples=tuple(item.get("counter_examples") or ()),
                )
            )
        if len({rule.id for rule in rules}) != len(rules):
            raise ValueError(f"{path.name} lists a rule id twice")
        return cls(str(data["version"]), str(data["curation_status"]), tuple(rules), hashlib.sha256(raw).hexdigest())

    def match(self, name: str) -> NameRule | None:
        text = display_name(name)
        return next((rule for rule in self.rules if rule.pattern.search(text)), None)


@dataclass(frozen=True)
class Synonym:
    """One row of the maintainers' synonym table: for the compound named ``name``, ask PubChem for ``pubchem_name`` (a name it knows) or fetch
    ``pubchem_cid``, instead of searching the name as written, and say why (``note``)."""

    name: str
    pubchem_name: str | None
    pubchem_cid: str | None
    note: str
    curation_status: str


@dataclass(frozen=True)
class SynonymTable:
    """``resources/curated_bgc/synonyms.tsv``: names PubChem does not know under the name the sources use. A row is applied BEFORE the
    name rules (it is the maintainers' explicit answer for that exact name). Columns :data:`SYNONYM_COLUMNS`; a ``#`` line is a comment."""

    rows: Mapping[str, Synonym]
    sha256: str

    @classmethod
    def load(cls, path: Path | None = None) -> SynonymTable:
        path = Path(path or resource_path(SYNONYMS_FILE))
        raw = path.read_bytes()
        lines = [line for line in raw.decode("utf-8").splitlines() if line.strip() and not line.startswith("#")]
        reader = csv.DictReader(io.StringIO("\n".join(lines)), delimiter="\t")
        if tuple(reader.fieldnames or ()) != SYNONYM_COLUMNS:
            raise ValueError(f"{path.name} does not have the columns {', '.join(SYNONYM_COLUMNS)}")
        rows: dict[str, Synonym] = {}
        for row in reader:
            synonym = Synonym(display_name(row["name"]), display_name(row["pubchem_name"]) or None, row["pubchem_cid"].strip() or None, row["note"].strip(), row["curation_status"].strip())
            if not synonym.pubchem_name and not synonym.pubchem_cid:
                raise ValueError(f"{path.name}: the row for {synonym.name!r} names neither a PubChem name nor a CID")
            if synonym.pubchem_cid and not synonym.pubchem_cid.isdigit():
                raise ValueError(f"{path.name}: {synonym.pubchem_cid!r} is not a CID")
            key = name_key(synonym.name)
            if key in rows:
                raise ValueError(f"{path.name} lists {synonym.name!r} twice")
            rows[key] = synonym
        return cls(rows, hashlib.sha256(raw).hexdigest())

    def get(self, name: str) -> Synonym | None:
        return self.rows.get(name_key(name))


# --------------------------------------------------------------------------------------------------------------------
# Structures (RDKit)


@dataclass(frozen=True)
class Structure:
    """A structure as RDKit describes it: canonical isomeric SMILES, the standard InChI and InChIKey, the Hill formula and the monoisotopic mass."""

    smiles: str
    inchi: str
    inchikey: str
    formula: str
    monoisotopic_mass: float

    @property
    def skeleton(self) -> str:
        return self.inchikey.split("-")[0]


def rdkit_versions() -> dict[str, str]:
    """The RDKit and InChI versions that describe the structures (in the manifest: the strings of a table depend on them)."""
    from rdkit import Chem, rdBase

    return {"rdkit": rdBase.rdkitVersion, "inchi": Chem.inchi.GetInchiVersion()}


def describe_structure(smiles: str) -> Structure:
    """RDKit's description of ``smiles``. Raises :class:`StructureError` for a SMILES that does not parse, holds a wildcard atom (a
    fragment, not a compound) or has no InChI."""
    from rdkit import Chem, rdBase
    from rdkit.Chem import Descriptors, rdMolDescriptors

    text = (smiles or "").strip()
    if not text:
        raise StructureError("empty SMILES")
    with rdBase.BlockLogs():
        mol = Chem.MolFromSmiles(text)
        if mol is None:
            raise StructureError("RDKit cannot parse the SMILES")
        if any(atom.GetAtomicNum() == 0 for atom in mol.GetAtoms()):
            raise StructureError("the SMILES holds a wildcard atom: a fragment, not a compound")
        inchi = Chem.MolToInchi(mol)
        if not inchi:
            raise StructureError("RDKit gives no InChI for the structure")
        key = Chem.InchiToInchiKey(inchi)
        return Structure(
            smiles=Chem.MolToSmiles(mol),
            inchi=inchi,
            inchikey=key,
            formula=rdMolDescriptors.CalcMolFormula(mol),
            monoisotopic_mass=round(Descriptors.ExactMolWt(mol), 6),
        )


def morgan2_tanimoto(first: str, second: str) -> float:
    """The Tanimoto similarity of the Morgan fingerprints of two SMILES, to four decimals (radius and length:
    ``TOOL_DEFAULTS["curated_bgc"]["compound_morgan_radius"]`` and ``["compound_morgan_bits"]``, 2 and 2,048)."""
    from rdkit import Chem, DataStructs, rdBase
    from rdkit.Chem import rdFingerprintGenerator

    radius = int(TOOL_DEFAULTS["curated_bgc"]["compound_morgan_radius"])
    bits = int(TOOL_DEFAULTS["curated_bgc"]["compound_morgan_bits"])
    generator = rdFingerprintGenerator.GetMorganGenerator(radius=radius, fpSize=bits)
    with rdBase.BlockLogs():
        fingerprints = [generator.GetFingerprint(Chem.MolFromSmiles(smiles)) for smiles in (first, second)]
    return round(float(DataStructs.TanimotoSimilarity(fingerprints[0], fingerprints[1])), 4)


# --------------------------------------------------------------------------------------------------------------------
# What each name is asked for, and what the answers say


@dataclass
class NameInfo:
    """Everything the two sources say about one compound name (one ``compound_key``)."""

    key: str
    variants: Counter[str] = field(default_factory=Counter)
    mibig: list[tuple[str, str, Any]] = field(default_factory=list)  # (status, accession, MIBiG Compound)
    funbgcs: list[str] = field(default_factory=list)  # FBGC ids

    @property
    def name(self) -> str:
        """The name shown: the spelling used most often (ties: the first in order)."""
        return sorted(self.variants.items(), key=lambda item: (-item[1], item[0]))[0][0]


def compound_key(name: str, accession: str | None = None, rules: NameRules | None = None, synonyms: SynonymTable | None = None) -> str:
    """The ``compound_key`` of a name: :func:`name_key`; **but a name that a name rule stops is no identity**, so a MIBiG compound of such a
    name (``compound 3``, ``sartorypyrones``, ``enniatin``: each entry's own, a different compound each time) is keyed per entry,
    ``<name key> [<accession>]``, and never merged with another entry's (given ``accession`` and the rules). A name the maintainers' synonym table
    covers is an identity (the synonym table says what it is). FunBGCs names are keyed by the name alone (a rule-stopped name has no structure there)."""
    key = name_key(name)
    if accession is not None and rules is not None and (synonyms is None or synonyms.get(name) is None) and rules.match(name) is not None:
        return f"{key} [{accession}]"
    return key


def collect_names(
    entries: Iterable[MibigEntry],
    clusters: Iterable[FunbgcsCluster],
    rules: NameRules | None = None,
    synonyms: SynonymTable | None = None,
) -> dict[str, NameInfo]:
    """The compound names of the fungal ACTIVE and RETIRED MIBiG entries (a pending entry awaits review: its compounds are not used) and
    of the FunBGCs entries (``metabolite`` of ``proteins.csv`` and ``representative_metabolite`` of the curated table), by ``compound_key``
    (:func:`compound_key`: a MIBiG compound with a name a rule stops is keyed per entry when ``rules`` are given)."""
    book: dict[str, NameInfo] = {}

    def info(name: str, accession: str | None = None) -> NameInfo | None:
        shown = display_name(name)
        if not shown:
            return None
        key = compound_key(shown, accession, rules, synonyms)
        return book.setdefault(key, NameInfo(key))

    for entry in entries:
        if not entry.fungal or entry.status not in (STATUS_ACTIVE, STATUS_RETIRED):
            continue
        for compound in entry.compounds:
            item = info(compound.name, entry.accession)
            if item is not None:
                item.variants[display_name(compound.name)] += 1
                item.mibig.append((entry.status, entry.accession, compound))
    for cluster in clusters:
        for name in (cluster.metabolite, cluster.representative_metabolite):
            item = info(name or "")
            if item is not None:
                item.variants[display_name(name or "")] += 1
                if cluster.fbgc_id not in item.funbgcs:
                    item.funbgcs.append(cluster.fbgc_id)
    return book


@dataclass(frozen=True)
class NamePlan:
    """What is asked of PubChem for one compound name: nothing (``rule``: a name rule says the name is no single compound), the name as
    written or a synonym's name (``name``: ``request``), or a CID the synonym table gives (``cid``)."""

    key: str
    via: str  # "rule" | "name" | "synonym_name" | "synonym_cid"
    request: PubchemRequest | None = None
    rule: NameRule | None = None
    synonym: Synonym | None = None


def plan_name(info: NameInfo, rules: NameRules, synonyms: SynonymTable) -> NamePlan:
    """The synonym table is the maintainers' explicit answer for an exact name and is applied first; then the name rules; else the name is searched as written."""
    synonym = synonyms.get(info.name)
    if synonym is not None:
        if synonym.pubchem_cid:
            return NamePlan(info.key, "synonym_cid", PubchemRequest(pubchem_mod.KIND_CID, synonym.pubchem_cid), synonym=synonym)
        assert synonym.pubchem_name is not None
        return NamePlan(info.key, "synonym_name", PubchemRequest(pubchem_mod.KIND_NAME, synonym.pubchem_name), synonym=synonym)
    rule = rules.match(info.name)
    if rule is not None:
        return NamePlan(info.key, "rule", rule=rule)
    return NamePlan(info.key, "name", PubchemRequest(pubchem_mod.KIND_NAME, info.name))


def mibig_cids(compound: Any) -> list[str]:
    """The PubChem CIDs of a MIBiG compound (``pubchem:<cid>`` of its database ids), in order, as text."""
    prefix = "pubchem:"
    return [item[len(prefix) :].strip() for item in compound.database_ids if item.startswith(prefix) and item[len(prefix) :].strip().isdigit()]


def plan_requests(book: Mapping[str, NameInfo], rules: NameRules, synonyms: SynonymTable) -> tuple[dict[str, NamePlan], list[PubchemRequest]]:
    """The plan of every name and the PubChem requests the build needs: one search for each name that is not ruled out, and one fetch for each
    CID MIBiG records for a compound (and each CID of the synonym table)."""
    plans = {key: plan_name(info, rules, synonyms) for key, info in sorted(book.items())}
    requests: set[PubchemRequest] = {plan.request for plan in plans.values() if plan.request is not None}
    for info in book.values():
        for _, _, compound in info.mibig:
            requests.update(PubchemRequest(pubchem_mod.KIND_CID, cid) for cid in mibig_cids(compound))
    return plans, sorted(requests, key=lambda request: (request.kind, request.query))


@dataclass
class Claim:
    """A structure one source gives for a compound: the method (:data:`~funsuite_bgc_np.curated_bgc.records.STRUCTURE_SOURCES`), RDKit's
    description, the accessions behind it (MIBiG entries, or ``pubchem:<cid>``) and, for PubChem, what PubChem itself reported."""

    method: str
    structure: Structure
    accessions: list[str]
    cid: int | None = None
    pubchem_inchikey: str | None = None
    pubchem_formula: str | None = None


@dataclass
class NameResolution:
    """The outcome of asking PubChem for a name: the claim, or the reason there is none, and what to note."""

    claim: Claim | None
    reason: str | None
    notes: list[str] = field(default_factory=list)
    cids: list[int] = field(default_factory=list)


def _claim_from_row(method: str, row: Mapping[str, Any], accession: str) -> Claim:
    structure = describe_structure(row["SMILES"])
    cid = int(row["CID"])
    return Claim(method, structure, [accession], cid, row.get("InChIKey"), row.get("MolecularFormula"))


def resolve_response(method: str, response: PubchemResponse, label: str) -> NameResolution:
    """What a recorded PubChem answer gives. A name is resolved only if every compound the answer lists has ONE skeleton (the first block
    of the InChIKey RDKit computes); the first listed is kept (and the others noted: another stereoisomer). ``label`` words the notes."""
    if not response.found:
        if response.http_status == 404:
            return NameResolution(None, REASON_NOT_FOUND, [f"PubChem knows no compound for {label}"])
        return NameResolution(None, REASON_REFUSED, [f"PubChem refused {label} (HTTP {response.http_status}, {response.fault_code})"])
    claims: list[Claim] = []
    notes: list[str] = []
    cids: list[int] = []
    for row in response.properties():
        cids.append(int(row["CID"]))
        try:
            claims.append(_claim_from_row(method, row, f"pubchem:{row['CID']}"))
        except (StructureError, KeyError) as exc:
            notes.append(f"PubChem CID {row.get('CID')} for {label}: {exc}")
    if not claims:
        return NameResolution(None, REASON_UNREADABLE, notes or [f"PubChem lists no structure for {label}"], cids)
    skeletons = sorted({claim.structure.skeleton for claim in claims})
    if len(skeletons) > 1:
        notes.append(f"PubChem lists {len(cids)} compounds with {len(skeletons)} skeletons for {label}: CIDs {', '.join(map(str, cids))}")
        return NameResolution(None, REASON_AMBIGUOUS, notes, cids)
    first = claims[0]
    if len({claim.structure.inchikey for claim in claims}) > 1:
        notes.append(f"PubChem lists {len(claims)} stereoisomers for {label} (CIDs {', '.join(str(c.cid) for c in claims)}): the first, CID {first.cid}, is kept")
    return NameResolution(first, None, notes, cids)


# --------------------------------------------------------------------------------------------------------------------
# Reading the tables


def _read_table(path: Path, columns: tuple[str, ...]) -> list[dict[str, str]]:
    with Path(path).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t", quoting=csv.QUOTE_NONE)
        if tuple(reader.fieldnames or ()) != columns:
            raise ValueError(f"{Path(path).name} does not have the columns {', '.join(columns)}")
        return list(reader)


def read_compounds(path: Path) -> list[CuratedCompound]:
    """The rows of ``compounds.tsv``."""
    return [CuratedCompound.from_row(row) for row in _read_table(path, COMPOUND_COLUMNS)]


def read_conflicts(path: Path) -> list[CompoundConflict]:
    """The rows of ``compound_conflicts.tsv``."""
    return [CompoundConflict.from_row(row) for row in _read_table(path, CONFLICT_COLUMNS)]


# --------------------------------------------------------------------------------------------------------------------
# The table


Lookup = Callable[[PubchemRequest], PubchemResponse]


def _rank(method: str) -> int:
    return STRUCTURE_SOURCES.index(method)


def _merge_claims(claims: Iterable[Claim]) -> list[Claim]:
    """One claim for each (method, InChIKey): the accessions of claims that agree are joined."""
    merged: dict[tuple[str, str], Claim] = {}
    for claim in claims:
        key = (claim.method, claim.structure.inchikey)
        if key in merged:
            merged[key].accessions = sorted(set(merged[key].accessions) | set(claim.accessions))
        else:
            merged[key] = Claim(claim.method, claim.structure, sorted(claim.accessions), claim.cid, claim.pubchem_inchikey, claim.pubchem_formula)
    return list(merged.values())


def _choose(claims: Sequence[Claim]) -> Claim:
    """The structure kept: the best source (:data:`STRUCTURE_SOURCES`), then the one more entries give, then the first accession, then the key."""
    return sorted(claims, key=lambda c: (_rank(c.method), -len(c.accessions), c.accessions[0], c.structure.inchikey))[0]


def compare(chosen: Claim, other: Claim) -> tuple[str, bool, bool, float]:
    """How two claims with different InChIKeys compare: ``(agreement, formula_agree, skeleton_agree, tanimoto)``."""
    skeleton = chosen.structure.skeleton == other.structure.skeleton
    formula = chosen.structure.formula == other.structure.formula
    return (
        AGREEMENT_SAME_SKELETON if skeleton else AGREEMENT_DIFFERENT,
        formula,
        skeleton,
        morgan2_tanimoto(chosen.structure.smiles, other.structure.smiles),
    )


@dataclass
class CompoundTables:
    """The compound table, its conflicts and the numbers the manifest records."""

    compounds: list[CuratedCompound]
    conflicts: list[CompoundConflict]
    summary: dict[str, Any]
    #: By ``compound_key``: what asking PubChem for the name gave, or the name rule that stopped the name from being asked.
    name_resolutions: dict[str, NameResolution]


def build_compounds(
    entries: Sequence[MibigEntry],
    clusters: Sequence[FunbgcsCluster],
    crosswalk: Sequence[CrosswalkRow],
    lookup: Lookup,
    rules: NameRules,
    synonyms: SynonymTable,
) -> CompoundTables:
    """The compound table. ``lookup`` gives the recorded PubChem answer of a request (every request of :func:`plan_requests` must have one:
    the build never opens the network)."""
    book = collect_names(entries, clusters, rules, synonyms)
    plans, _ = plan_requests(book, rules, synonyms)
    compounds: list[CuratedCompound] = []
    conflicts: list[CompoundConflict] = []
    resolutions: dict[str, NameResolution] = {}
    counts: Counter[str] = Counter()
    for key, info in sorted(book.items()):
        plan = plans[key]
        claims: list[Claim] = []
        notes: list[str] = []
        reason: str | None = None
        # MIBiG's own structures
        for status, accession, compound in info.mibig:
            method = SOURCE_MIBIG if status == STATUS_ACTIVE else SOURCE_MIBIG_RETIRED
            counts[f"mibig_compounds_{status}"] += 1
            if compound.structure:
                counts[f"mibig_compounds_{status}_with_smiles"] += 1
                try:
                    claims.append(Claim(method, describe_structure(compound.structure), [accession]))
                except StructureError as exc:
                    counts["mibig_smiles_not_read"] += 1
                    notes.append(f"{accession}: the SMILES of {compound.name} cannot be used ({exc})")
            for cid in mibig_cids(compound):
                response = lookup(PubchemRequest(pubchem_mod.KIND_CID, cid))
                resolved = resolve_response(SOURCE_PUBCHEM_CID, response, f"CID {cid} (recorded by {accession})")
                notes.extend(note for note in resolved.notes if note not in notes)
                if resolved.claim is not None:
                    claims.append(resolved.claim)
        # the name (or its synonym) asked of PubChem
        resolution: NameResolution | None = None
        if plan.via == "rule":
            assert plan.rule is not None
            reason = plan.rule.id
            resolutions[key] = NameResolution(None, plan.rule.id)
        else:
            assert plan.request is not None
            label = f"the name {plan.request.query!r}" if plan.request.kind == pubchem_mod.KIND_NAME else f"CID {plan.request.query} (synonym table)"
            resolution = resolve_response(SOURCE_PUBCHEM_NAME, lookup(plan.request), label)
            if plan.synonym is not None:
                resolution.notes.append(f"asked as {plan.request.kind} {plan.request.query!r} by the synonym table ({plan.synonym.note})")
                counts["synonym_rows_used"] += 1
            resolutions[key] = resolution
            notes.extend(note for note in resolution.notes if note not in notes)
            if resolution.claim is not None:
                claims.append(resolution.claim)
            else:
                reason = resolution.reason
        for claim in claims:
            if claim.pubchem_inchikey is not None:
                counts["pubchem_structures"] += 1
                counts["pubchem_inchikey_differs_from_rdkit"] += int(claim.pubchem_inchikey != claim.structure.inchikey)
        merged = _merge_claims(claims)
        database_ids = sorted({item for _, _, compound in info.mibig for item in compound.database_ids})
        own_name = name_key(info.name)
        synonym_names = sorted({v for v in info.variants if v.casefold() != own_name} | {display_name(s) for _, _, c in info.mibig for s in c.synonyms if display_name(s).casefold() != own_name})
        sources = sorted({f"{'mibig' if status == STATUS_ACTIVE else 'mibig_retired'}:{accession}" for status, accession, _ in info.mibig} | {f"funbgcs:{fbgc}" for fbgc in info.funbgcs})
        recorded_cids = [cid for _, _, c in info.mibig for cid in mibig_cids(c)]
        if not merged:
            if reason is None:
                reason = REASON_NO_NAME_STRUCTURE
            elif plan.via == "rule" and info.mibig:
                notes.append("MIBiG records a compound of this name but no usable structure")
            compounds.append(
                CuratedCompound(
                    compound_key=key,
                    name=info.name,
                    synonyms=tuple(synonym_names),
                    structure_source=SOURCE_NONE,
                    pubchem_cid=int(recorded_cids[0]) if recorded_cids else None,
                    sources=tuple(sources),
                    database_ids=tuple(database_ids),
                    reason=reason,
                    notes=tuple(notes),
                )
            )
            counts["compounds_without_structure"] += 1
            counts[f"none_reason_{reason}"] += 1
            continue
        chosen = _choose(merged)
        rows: list[CompoundConflict] = []
        for other in merged:
            if other is chosen or other.structure.inchikey == chosen.structure.inchikey:
                continue
            agreement, formula_agree, skeleton_agree, similarity = compare(chosen, other)
            rows.append(
                CompoundConflict(
                    compound_key=key,
                    name=info.name,
                    agreement=agreement,
                    structure_conflict=agreement == AGREEMENT_DIFFERENT,
                    chosen_source=chosen.method,
                    chosen_accessions=tuple(chosen.accessions),
                    chosen_smiles=chosen.structure.smiles,
                    chosen_inchikey=chosen.structure.inchikey,
                    chosen_formula=chosen.structure.formula,
                    other_source=other.method,
                    other_accessions=tuple(other.accessions),
                    other_smiles=other.structure.smiles,
                    other_inchikey=other.structure.inchikey,
                    other_formula=other.structure.formula,
                    formula_agree=formula_agree,
                    skeleton_agree=skeleton_agree,
                    morgan2_tanimoto=similarity,
                )
            )
        rows.sort(key=lambda row: (row.other_source, row.other_inchikey))
        conflicts.extend(rows)
        cid = chosen.cid if chosen.cid is not None else (int(recorded_cids[0]) if recorded_cids else None)
        compounds.append(
            CuratedCompound(
                compound_key=key,
                name=info.name,
                synonyms=tuple(synonym_names),
                structure_source=chosen.method,
                smiles=chosen.structure.smiles,
                inchi=chosen.structure.inchi,
                inchikey=chosen.structure.inchikey,
                formula=chosen.structure.formula,
                monoisotopic_mass=chosen.structure.monoisotopic_mass,
                pubchem_cid=cid,
                sources=tuple(sources),
                database_ids=tuple(database_ids),
                reason=None,
                structure_conflict=any(row.structure_conflict for row in rows),
                stereo_discrepancy=any(not row.structure_conflict for row in rows),
                notes=tuple(notes),
            )
        )
        counts[f"structure_source_{chosen.method}"] += 1
    conflicts.sort(key=lambda row: (row.compound_key, row.other_source, row.other_inchikey))
    summary = compound_summary(compounds, conflicts, counts, plans, book, rules, synonyms)
    summary["name_validation"] = name_validation(crosswalk, clusters, entries, resolutions)
    return CompoundTables(compounds, conflicts, summary, resolutions)


def compound_summary(
    compounds: Sequence[CuratedCompound],
    conflicts: Sequence[CompoundConflict],
    counts: Mapping[str, int],
    plans: Mapping[str, NamePlan],
    book: Mapping[str, NameInfo],
    rules: NameRules,
    synonyms: SynonymTable,
) -> dict[str, Any]:
    """The counts the manifest records."""
    by_source = Counter(compound.structure_source for compound in compounds)
    reasons = Counter(compound.reason for compound in compounds if compound.reason)
    return {
        "compounds": len(compounds),
        "by_structure_source": {source: by_source.get(source, 0) for source in STRUCTURE_SOURCES},
        "none_by_reason": dict(sorted(reasons.items())),
        "with_structure_conflict": sum(1 for compound in compounds if compound.structure_conflict),
        "with_stereo_discrepancy": sum(1 for compound in compounds if compound.stereo_discrepancy),
        "conflict_rows": len(conflicts),
        "conflict_rows_by_agreement": {
            agreement: sum(1 for row in conflicts if row.agreement == agreement) for agreement in (AGREEMENT_DIFFERENT, AGREEMENT_SAME_SKELETON)
        },
        "conflict_rows_by_other_source": dict(sorted(Counter(row.other_source for row in conflicts).items())),
        "names": {
            "mibig": sum(1 for info in book.values() if info.mibig),
            "mibig_active": sum(1 for info in book.values() if any(s == STATUS_ACTIVE for s, _, _ in info.mibig)),
            "mibig_retired": sum(1 for info in book.values() if any(s == STATUS_RETIRED for s, _, _ in info.mibig)),
            "funbgcs": sum(1 for info in book.values() if info.funbgcs),
            "funbgcs_only": sum(1 for info in book.values() if info.funbgcs and not info.mibig),
            "asked_by_name": sum(1 for plan in plans.values() if plan.via in ("name", "synonym_name")),
            "asked_by_cid_of_the_synonym_table": sum(1 for plan in plans.values() if plan.via == "synonym_cid"),
            "ruled_out": sum(1 for plan in plans.values() if plan.via == "rule"),
            "ruled_out_by_rule": dict(sorted(Counter(plan.rule.id for plan in plans.values() if plan.rule).items())),
        },
        "mibig_compounds": {key: value for key, value in sorted(counts.items()) if key.startswith("mibig_")},
        "name_rules": {"version": rules.version, "rules": [rule.id for rule in rules.rules]},
        "synonym_rows": len(synonyms.rows),
        "synonym_rows_used": counts.get("synonym_rows_used", 0),
        "pubchem_structures": counts.get("pubchem_structures", 0),
        "pubchem_inchikey_differs_from_rdkit": counts.get("pubchem_inchikey_differs_from_rdkit", 0),
    }


def name_validation(
    crosswalk: Sequence[CrosswalkRow],
    clusters: Sequence[FunbgcsCluster],
    entries: Sequence[MibigEntry],
    resolutions: Mapping[str, NameResolution],
) -> dict[str, Any]:
    """How PubChem's answer to a FunBGCs metabolite NAME compares with MIBiG's own SMILES of the same-named compound.

    The pairs are the crosswalk's ``same_locus`` pairs (a FunBGCs entry and an active MIBiG entry that share their genes) in which the MIBiG
    entry has a compound with the name ``proteins.csv`` gives the FunBGCs entry (``metabolite``) and a SMILES RDKit reads; a pair is counted
    once for each (FunBGCs entry, MIBiG entry, compound). ``identical``: the same full InChIKey; ``same_skeleton``: the first block only
    (another stereochemistry); ``different``: another skeleton; ``not_resolved``: the name has no single compound (PubChem knows none,
    several skeletons, or a name rule did not let it be asked), counted by reason in ``not_resolved_by_reason``. The pack's assessment
    (2026-10-30) counted 91 / 19 / 17 / 9 of 136 on its own crosswalk."""
    by_cluster = {cluster.fbgc_id: cluster for cluster in clusters}
    by_entry = {entry.accession: entry for entry in entries}
    result: dict[str, Any] = {"relation": RELATION_SAME_LOCUS, "name_field": "metabolite", "pairs": 0, "identical": 0, "same_skeleton": 0, "different": 0, "not_resolved": 0}
    unresolved: Counter[str] = Counter()
    seen: set[tuple[str, str, str]] = set()
    for row in crosswalk:
        cluster, entry = by_cluster.get(row.funbgcs_entry), by_entry.get(row.mibig_entry)
        if row.relation != RELATION_SAME_LOCUS or cluster is None or entry is None or entry.status != STATUS_ACTIVE or not cluster.metabolite:
            continue
        wanted = name_key(cluster.metabolite)
        for compound in entry.compounds:
            key = name_key(compound.name)
            if key != wanted or not compound.structure or (row.funbgcs_entry, row.mibig_entry, key) in seen:
                continue
            try:
                mibig_structure = describe_structure(compound.structure)
            except StructureError:
                continue
            seen.add((row.funbgcs_entry, row.mibig_entry, key))
            result["pairs"] += 1
            resolution = resolutions.get(key)
            if resolution is None or resolution.claim is None:
                result["not_resolved"] += 1
                unresolved[(resolution.reason if resolution else None) or REASON_NO_NAME_STRUCTURE] += 1
            elif resolution.claim.structure.inchikey == mibig_structure.inchikey:
                result["identical"] += 1
            elif resolution.claim.structure.skeleton == mibig_structure.skeleton:
                result["same_skeleton"] += 1
            else:
                result["different"] += 1
    result["not_resolved_by_reason"] = dict(sorted(unresolved.items()))
    return result
