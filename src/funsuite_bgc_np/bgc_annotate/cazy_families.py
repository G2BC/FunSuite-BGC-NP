"""What the three annotators that name CAZy families share (spec ``docs/bgc_annotate.md`` §6.2 P8, §18, §19, §24).

``dbcan`` (T272), ``cupp`` (T339) and ``eggnog_mapper`` (T271, its ``CAZy`` column since T395) each write the CAZy family
of a protein in a row of their own feature type; reconciliation's CAZy consensus (P8, decision 45, card T395) compares
the families at the family level. This module holds the reading of a family name and the P8 label every row of AA1, AA3,
AA4 or AA7 carries, once, and imports no annotator, so importing it registers none (an annotator registers itself on import
and the registry keeps the order of the imports).
"""

from __future__ import annotations

from collections.abc import Iterable
from importlib import resources
from typing import Any

#: The policies file (``src/funsuite_bgc_np/resources/``); ``reconcile.POLICIES_FILE`` is the same name.
POLICIES_FILE = "annotation_policies.yaml"


def policy_sm_overlap_families() -> frozenset[str]:
    """The AA families of P8 as ``annotation_policies.yaml`` states them (``policies.P8.cazy_families``). The file is the one
    place the list is written (T488, comparison row B04): reconciliation reads it as policy data and :data:`SM_OVERLAP_FAMILIES`
    below reads it from here, so the ``sm_overlap`` qualifier of a row and the P8 check cannot drift apart."""
    import yaml  # PyYAML is a base dependency

    # Chained: Traversable.joinpath takes several arguments only from Python 3.11 (T449a).
    text = resources.files("funsuite_bgc_np").joinpath("resources").joinpath(POLICIES_FILE).read_text(encoding="utf-8")
    families = yaml.safe_load(text)["policies"]["P8"]["cazy_families"]
    return frozenset(str(family) for family in families)


#: P8 (spec §6.2): the AA families that overlap SM oxidoreductase classes (AA1, AA3, AA4 and AA7; AA4 since T488).
SM_OVERLAP_FAMILIES: frozenset[str] = policy_sm_overlap_families()
SM_OVERLAP_POLICY = f"P8: CAZy labels never override SM oxidoreductase classes ({', '.join(sorted(SM_OVERLAP_FAMILIES))})"


#: The six CAZy classes and their names (T791), as cazy.org lists them on its home page (read 2026-11-18: "Glycoside Hydrolases (GHs)", "GlycosylTransferases (GTs)", "Polysaccharide Lyases (PLs)",
#: "Carbohydrate Esterases (CEs)", "Auxiliary Activities (AAs)", "Carbohydrate-Binding Modules (CBMs)"), in sentence case and without the abbreviation. The one place the six are written:
#: ``family_names.py`` writes them as the entries of kind ``cazy_class`` of ``metadata.reconciliation.family_names``. No class of the class map is CBM (a module, not an enzyme).
CAZY_CLASS_NAMES: dict[str, str] = {
    "GH": "Glycoside hydrolases",
    "GT": "Glycosyltransferases",
    "PL": "Polysaccharide lyases",
    "CE": "Carbohydrate esterases",
    "AA": "Auxiliary activities",
    "CBM": "Carbohydrate-binding modules",
}
#: Where those names are read from: the entries' ``source``.
CAZY_CLASS_NAMES_SOURCE = "cazy.org (CAZy class names)"


def class_of_family(family: str) -> str | None:
    """The CAZy class of a family id: the letters before its number (``GT2`` -> ``GT``, ``CBM13`` -> ``CBM``), when they name one of the six classes of :data:`CAZY_CLASS_NAMES`; else ``None``."""
    letters = family.rstrip("0123456789")
    return letters if letters in CAZY_CLASS_NAMES and letters != family else None


#: The CAZy class of the carbohydrate-binding modules (T810): a module binds a carbohydrate and has no catalytic activity of its own; every other class of :data:`CAZY_CLASS_NAMES` is catalytic.
CAZY_MODULE_CLASS = "CBM"


def _family_key(family: str) -> tuple[str, int, str]:
    """Sort key of a family id that reads its number as a number: ``GH5`` before ``GH16`` (the letters, the number, any rest)."""
    letters = family.rstrip("0123456789")
    digits = family[len(letters) :]
    return (letters, int(digits), "") if digits else (family, 0, "")


def ordered_families(families: Iterable[str]) -> list[str]:
    """The families of one gene as ``GeneAnnotation.cazy_families`` lists them (T810): each once, the catalytic families first (``AA``, ``CE``, ``GH``, ``GT``, ``PL``: by the letters, then the number as a number),
    then the carbohydrate-binding modules (``CBM``, by number)."""
    unique = sorted(set(families), key=_family_key)
    return [*(f for f in unique if class_of_family(f) != CAZY_MODULE_CLASS), *(f for f in unique if class_of_family(f) == CAZY_MODULE_CLASS)]


def family_of(name: str) -> str:
    """The CAZy family a model or CAZy name names: the part before its first ``_`` (run_dbcan's own rule in
    ``process_dbcan_sub.get_substrates``): ``GH5_7`` -> ``GH5``, ``GH5_e12`` -> ``GH5``, ``CBM1`` -> ``CBM1``."""
    return name.split("_")[0]


def sm_overlap_qualifiers(family: str) -> dict[str, Any]:
    """``sm_overlap`` and its policy for a row of AA1, AA3, AA4 or AA7 (P8: a CAZy label never overrides an SM oxidoreductase
    class; reconciliation applies the policy, the qualifier says the row is one it concerns); empty for any other family."""
    if family_of(family) in SM_OVERLAP_FAMILIES:
        return {"sm_overlap": True, "sm_overlap_policy": SM_OVERLAP_POLICY}
    return {}
