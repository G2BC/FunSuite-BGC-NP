"""The cell formats of the Starship component tables (T628, board decision 72; ``docs/data_dictionary.md`` §14.AJ), shared by Gene Prediction's ``evidence/starship_components.tsv`` and the final
output's ``<sample>.starship_components.tsv`` so that the two files agree byte for byte. Pure: records come as dicts (``model_dump(mode="json")`` of a ``StarshipComponent``)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

#: The columns of Gene Prediction's ``evidence/starship_components.tsv`` (one row per component).
COMPONENT_COLUMNS = (
    "component_id", "family", "locus_id", "contig", "start", "end", "strand", "locus_tag", "gene_start", "gene_end", "state", "domain_coverage", "coverage_profile", "coverage_floor",
    "captain_call", "captain_family", "captain_bitscore", "captain_evalue", "profiles", "lesions", "lesions_assessed", "state_reasons",
)  # fmt: skip


def profiles_cell(profiles: Sequence[Mapping[str, Any]]) -> str:
    """``source:accession-or-name:bitscore:evalue`` for each profile, joined with ``|`` (``starfish:prometheusFam:566.2:5.9e-174|pfam:PF11917.14:186.5:5.68e-56``)."""
    return "|".join(
        f"{p['source']}:{p.get('accession') or p['name']}:{'' if p.get('bitscore') is None else format(p['bitscore'], 'g')}:{'' if p.get('evalue') is None else format(p['evalue'], '.3g')}"
        for p in profiles
    )


def lesions_cell(lesions: Sequence[Mapping[str, Any]]) -> str:
    """``call:signal:start-end:where`` for each called lesion, joined with ``|``; an intron adds its span (``LC027:internal_stop:36086-36088:intron 36048-36197``)."""
    return "|".join(
        f"{item.get('call') or 'none'}:{item['signal']}:{item['start']}-{item['end']}:{item['where']}"
        + (f" {item['intron_start']}-{item['intron_end']}" if item["where"] == "intron" else "")
        for item in lesions
    )


def cell(value: object) -> str:
    """One TSV cell: ``true`` / ``false`` for a boolean, empty for ``None``."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def row_of(item: Mapping[str, Any]) -> dict[str, Any]:
    """The cells of one component (a ``model_dump(mode="json")``): the strand as ``+`` / ``-``, the profiles, lesions and reasons in one cell each (reasons joined with `` | ``)."""
    return {
        **item,
        "strand": "+" if item.get("strand") == 1 else "-",
        "profiles": profiles_cell(item.get("profiles") or []),
        "lesions": lesions_cell(item.get("lesions") or []),
        "state_reasons": " | ".join(item.get("state_reasons") or []),
    }
