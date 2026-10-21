"""What the three annotators that name CAZy families share (spec ``docs/bgc_annotate.md`` §6.2 P8, §18, §19, §24).

``dbcan`` (T272), ``cupp`` (T339) and ``eggnog_mapper`` (T271, its ``CAZy`` column since T395) each write the CAZy family
of a protein in a row of their own feature type; reconciliation's CAZy consensus (P8, decision 45, card T395) compares
the families at the family level. This module holds the reading of a family name and the P8 label every row of AA1, AA3
or AA7 carries, once, and imports no annotator, so importing it registers none (an annotator registers itself on import
and the registry keeps the order of the imports).
"""

from __future__ import annotations

from typing import Any

#: P8 (spec §6.2): the AA families that overlap SM oxidoreductase classes.
SM_OVERLAP_FAMILIES: frozenset[str] = frozenset({"AA1", "AA3", "AA7"})
SM_OVERLAP_POLICY = "P8: CAZy labels never override SM oxidoreductase classes (AA1, AA3, AA7)"


def family_of(name: str) -> str:
    """The CAZy family a model or CAZy name names: the part before its first ``_`` (run_dbcan's own rule in
    ``process_dbcan_sub.get_substrates``): ``GH5_7`` -> ``GH5``, ``GH5_e12`` -> ``GH5``, ``CBM1`` -> ``CBM1``."""
    return name.split("_")[0]


def sm_overlap_qualifiers(family: str) -> dict[str, Any]:
    """``sm_overlap`` and its policy for a row of AA1, AA3 or AA7 (P8: a CAZy label never overrides an SM oxidoreductase
    class; reconciliation applies the policy, the qualifier says the row is one it concerns); empty for any other family."""
    if family_of(family) in SM_OVERLAP_FAMILIES:
        return {"sm_overlap": True, "sm_overlap_policy": SM_OVERLAP_POLICY}
    return {}
