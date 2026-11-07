"""Is a predicted SMILES a whole molecule? The wildcard-fragment policy of T113 (decision 19).

Chemical Structure keeps RAIChU's ``**Unknown**`` / ``WILDCARD`` sentinel for a module no predictor called,
and RAIChU draws a wildcard (dummy) atom, ``[*]``, in its place: the SMILES of such a BGC, for
example ``OC(=O)C[*]``, is a fragment. A molecular weight, a QED, a toxicity endpoint, a ChemOnt
class or a BGC-MAP match probability of a fragment with a dummy atom is not a property of any
compound, and giving it to NP-Classifier, ClassyFire or Deep-PK (the last two over the network) hands a
classifier or a third party a string that is not a structure. The policy, in one place:

* **Flag**: the SMILES stays in the report, with a :class:`StructureCompleteness` next to
  it (``status``, the number of wildcard atoms, the unassigned modules, the parser that counted
  them and ``method: funsuite-heuristic:wildcard-atom``). The flag is FunSuite's; RAIChU's output
  is untouched and no structure is invented.
* **Withhold** (every consumer): BGC-MAP, NPClassifier, ClassyFire, PIKAChU's mass, ADMET-AI and
  Deep-PK are not run on a partial structure. Each consumer's value is ``null`` and the record's
  ``metadata.withheld[<consumer>]`` holds :func:`incomplete_reason`; the run's report counts them.
* **Count atoms, never characters**: a wildcard is an atom of atomic number 0 (RDKit) or of type
  ``*`` (PIKAChU), found by parsing the SMILES, not by searching the string for ``*``.
* **Older reports**: a record without the flag is not trusted to be whole. Every consumer checks
  the SMILES it is about to use (:func:`completeness_from_record`), so a wildcard SMILES written
  before T113 is withheld too, and the record the consumer writes carries the flag. A ``complete``
  flag is checked again; a ``partial`` one is honoured as written. Nothing already stored in an
  older file is changed by reading it.

The NP-Classifier driver, the clients of the two services and ``bgc_mac_map`` re-check in their own
entry points (:func:`refuse_wildcard`, :func:`split_wildcard`), so a SMILES that reaches them by any
other path (``funsuite npclassifier --smiles ...``, a SMILES file) is not classified or sent either.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from importlib import metadata as importlib_metadata
from typing import Any

from pydantic import ValidationError

from .consolidation.models import (
    StructureCompleteness,
    heuristic_method,
)

#: Provenance of the flag: FunSuite's own check, not an upstream tool's output.
WILDCARD_METHOD = heuristic_method("wildcard-atom")

STATUS_COMPLETE = "complete"
STATUS_PARTIAL = "partial"

#: The parsers that can count wildcard atoms. RDKit is what every consumer of Chemical Classification and Bioactivity & Properties and
#: the BGC-MAP driver runs with; Chemical Structure runs in ``funsuite-raichu``, which carries PIKAChU (the
#: toolkit that wrote the SMILES) and no RDKit, so it counts with PIKAChU.
TOOLKIT_RDKIT = "rdkit"
TOOLKIT_PIKACHU = "pikachu"

#: ``metadata`` key holding ``{consumer: reason}`` for every value a consumer withheld.
WITHHELD_KEY = "withheld"

#: The consumers that withhold a partial structure (the keys of ``metadata.withheld``).
CONSUMER_BGC_MAP = "bgc_map"
CONSUMER_NPCLASSIFIER = "npclassifier"
CONSUMER_CLASSYFIRE = "classyfire"
CONSUMER_MOLECULAR_WEIGHT = "molecular_weight"
CONSUMER_ADMET_AI = "admet_ai"
CONSUMER_DEEPPK = "deeppk"


class WildcardSmilesError(ValueError):
    """A SMILES with a wildcard atom reached a scorer or a service entry point (nothing was run)."""

    def __init__(self, smiles: str, atoms: int) -> None:
        self.smiles = smiles
        self.atoms = atoms
        super().__init__(incomplete_reason(atoms))


def incomplete_reason(atoms: int, unassigned_modules: Iterable[int] = ()) -> str:
    """The reason every consumer records for a structure with ``atoms`` wildcard atoms."""
    text = (
        f"incomplete structure: the SMILES has {atoms} wildcard atom(s) (`*`), so it is a fragment "
        "and not a whole compound"
    )
    modules = sorted(set(unassigned_modules))
    if modules:
        text += (
            "; the assembly line has unassigned module(s) (module_index "
            + ", ".join(str(m) for m in modules)
            + "): no predictor called their substrate, and RAIChU draws an unassigned module as a wildcard atom"
        )
    return text


def _toolkit_label(toolkit: str) -> str:
    dist = {TOOLKIT_RDKIT: "rdkit", TOOLKIT_PIKACHU: "pikachu-chem"}[toolkit]
    try:
        return f"{dist}@{importlib_metadata.version(dist)}"
    except importlib_metadata.PackageNotFoundError:
        return f"{dist}@unknown"


def count_wildcard_atoms(smiles: str, toolkit: str = TOOLKIT_RDKIT) -> int | None:
    """Wildcard (dummy) atoms of ``smiles``, counted on the parsed structure; ``None`` if unparsable.

    ``toolkit`` ``rdkit`` counts atoms of atomic number 0, ``pikachu`` atoms of type ``*``. A
    SMILES the toolkit rejects gives ``None``: its completeness is unknown, and the consumers keep
    their own handling of a SMILES they cannot parse. A missing toolkit raises ``RuntimeError``
    naming where it comes from (nothing is installed at run time).
    """
    text = smiles.strip()
    if not text:
        return None
    if toolkit == TOOLKIT_RDKIT:
        try:
            from rdkit import Chem, rdBase
        except ImportError as exc:  # pragma: no cover - guarded by the pre-flight
            raise RuntimeError(
                "The wildcard check of predicted SMILES (T113) needs RDKit; it comes with "
                "environment.yml (conda-forge rdkit), workflow/envs/bgc_mac_map.yaml and "
                "workflow/envs/admet_ai.yaml. Nothing is pip-installed at run time."
            ) from exc
        with rdBase.BlockLogs():
            mol = Chem.MolFromSmiles(text)
        if mol is None:
            return None
        return sum(1 for atom in mol.GetAtoms() if atom.GetAtomicNum() == 0)
    if toolkit == TOOLKIT_PIKACHU:
        try:
            from pikachu.general import read_smiles
        except ImportError as exc:  # pragma: no cover - guarded by the pre-flight
            raise RuntimeError(
                "The wildcard check of Chemical Structure needs PIKAChU (`pikachu-chem`); it comes with the "
                "`structure` extra in workflow/envs/raichu.yaml. Nothing is pip-installed at run time."
            ) from exc
        try:
            structure = read_smiles(text)
        except Exception:  # noqa: BLE001 - PIKAChU raises assorted types (KeyError, its own errors)
            return None
        if structure is None or not structure.atoms:
            return None
        return sum(1 for atom in structure.atoms.values() if atom.type == "*")
    raise ValueError(f"unknown toolkit {toolkit!r}: expected {TOOLKIT_RDKIT!r} or {TOOLKIT_PIKACHU!r}")


def assess_structure(
    smiles: str | None,
    *,
    toolkit: str = TOOLKIT_RDKIT,
    unassigned_modules: Iterable[int] = (),
) -> StructureCompleteness | None:
    """FunSuite's flag for ``smiles``; ``None`` when there is no SMILES or the toolkit cannot parse it."""
    if not smiles or not smiles.strip():
        return None
    atoms = count_wildcard_atoms(smiles, toolkit)
    if atoms is None:
        return None
    modules = sorted(set(unassigned_modules)) if atoms else []
    return StructureCompleteness(
        status=STATUS_PARTIAL if atoms else STATUS_COMPLETE,
        wildcard_atoms=atoms,
        reason=incomplete_reason(atoms, modules) if atoms else None,
        unassigned_modules=modules,
        toolkit=_toolkit_label(toolkit),
        method=WILDCARD_METHOD,
    )


def is_partial(flag: StructureCompleteness | Mapping[str, Any] | None) -> bool:
    """True when ``flag`` (a model or its dict form) says the structure is partial."""
    if flag is None:
        return False
    status = flag.get("status") if isinstance(flag, Mapping) else flag.status
    return status == STATUS_PARTIAL


def flag_as_written(flag: Any) -> StructureCompleteness | None:
    """The flag a record carries, validated (a model or its dict form); ``None`` if absent or malformed."""
    if isinstance(flag, StructureCompleteness):
        return flag
    if isinstance(flag, Mapping):
        try:
            return StructureCompleteness.model_validate(flag)
        except ValidationError:
            return None
    return None


def completeness_from_record(flag: Any, smiles: str | None) -> StructureCompleteness | None:
    """The flag a consumer acts on for a record's ``smiles`` (Chemical Classification and Bioactivity & Properties reading a report).

    A ``partial`` flag the record already carries is honoured as written (it keeps Chemical Structure's
    unassigned modules). Anything else, a ``complete`` flag or none at all (a report older than
    T113), is checked against the SMILES itself with RDKit, so a wildcard SMILES is never scored
    because its record predates the flag. When the SMILES cannot be parsed the record's own flag
    (or ``None``) is returned: completeness is then unknown and the consumer's usual handling of
    an unparsable SMILES applies.
    """
    if not smiles or not smiles.strip():
        return None
    incoming = flag_as_written(flag)  # a malformed flag is not trusted: the SMILES is checked below
    if incoming is not None and incoming.status == STATUS_PARTIAL:
        return incoming
    fresh = assess_structure(smiles)
    if fresh is None:
        return incoming
    if fresh.status == STATUS_PARTIAL:
        return fresh
    return incoming or fresh


def refuse_wildcard(smiles: str) -> None:
    """Raise :class:`WildcardSmilesError` when ``smiles`` has a wildcard atom; else do nothing."""
    atoms = count_wildcard_atoms(smiles)
    if atoms:
        raise WildcardSmilesError(smiles, atoms)


def split_wildcard(smiles_list: Iterable[str]) -> tuple[list[str], dict[str, str]]:
    """``(whole, withheld)``: the SMILES a consumer may use, in order, and ``{smiles: reason}``.

    A SMILES the toolkit cannot parse stays in ``whole``: the consumer reports it in its own words.
    """
    whole: list[str] = []
    withheld: dict[str, str] = {}
    for smiles in smiles_list:
        atoms = count_wildcard_atoms(smiles)
        if atoms:
            withheld[smiles] = incomplete_reason(atoms)
        else:
            whole.append(smiles)
    return whole, withheld


def withheld_of(metadata: Mapping[str, Any] | None) -> dict[str, str]:
    """``metadata.withheld`` of a record as ``{consumer: reason}`` (empty when there is none)."""
    value = (metadata or {}).get(WITHHELD_KEY)
    return dict(value) if isinstance(value, Mapping) else {}
