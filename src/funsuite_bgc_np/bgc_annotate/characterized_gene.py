"""BGC Annotate: a characterized gene takes its gene symbol and product from the source that records it (T782; the user's decision of 2026-11-11, D1 to D5;
``docs/bgc_annotate.md`` §29 item 16, rule BA-42 of ``docs/features_and_rules.md``).

A gene that is the **same protein** as a characterized gene of the **same species** is that gene (or an allele of it): its name and its gene symbol are its identity, not a function
inferred from homology. That is why this rule is separate from rung N3 (which transfers a function from a shown activity at the identity its taxon relation allows) and why it reads only
two things:

* a **Swiss-Prot Fungi** hit of the gene at an identity of at least ``characterized_min_identity`` (0.95), with both coverages of at least ``characterized_min_coverage`` (0.80), whose taxon
  relation is one of ``characterized_relations`` (R0 own record, R1 same strain, R2 same species); a relation that is not assessed, R3 and every other take nothing;
* a **FunBGCs** gene that an **S1** curated cluster match pairs with the gene (a ``syntenic_ortholog`` pair, T605; an S2 pair takes nothing) at the same identity and coverages and a relation of
  the same set.

MIBiG is not read: the curated tables keep no MIBiG gene names (MIBiG 5.0rc1 has no ``genes`` block for most entries), so its pairs name no symbol here. The sources are taken **in order**,
Swiss-Prot Fungi first (reviewed, its evidence recorded per claim, a pinned release), then FunBGCs (the authors' curated protein name), each field from the first source that has one:

* the **symbol** is Swiss-Prot's ``GN Name=`` (``source_details.gene_names``) or FunBGCs' curated label. Never an ORF name, an ordered locus name or the entry name mnemonic, never derived from a
  product name, never invented: a name that is itself matched by the cleaning rules' identifier patterns (a systematic name used as ``Name=``) or that holds a blank is not a symbol;
* the **product** is the source's protein name **verbatim**, symbol included (the Guidelines' symbol rule 2.B does not apply to a gene's own identity). Only a locus tag of the reference genome is
  removed (a token the cleaning rules' identifier patterns match: ``AFUB_079040``), kept apart as ``reference_locus_tags``; the whitespace it leaves is collapsed. A name left with nothing
  informative (blank, one of the names of the uninformative list, the gene's own identifier) gives no name and the ladder goes on.

Every source that qualifies is recorded with its own symbol and product, accession, release, identity, coverages and relation (``GeneAnnotation.characterized_references``), whatever rung named
the gene: a Starship component keeps its N0 name and the reference's values are recorded beside it. No role, class, level, flag or conflict reads any of it.

The module is pure: it reads the rows of ONE protein and the gene's pairs, runs no tool and writes nothing.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..consolidation.models import CharacterizedReference
from .syntenic_ortholog import SyntenicGene, row_is_pair

SWISSPROT_DATABASE = "swissprot_fungi"
FUNBGCS_DATABASE = "funbgcs"
#: The order the sources are taken in (the decision of 2026-11-11, D2).
SOURCE_ORDER = (SWISSPROT_DATABASE, FUNBGCS_DATABASE)
#: The curated match label whose pairs name a characterized gene; an S2 pair is an orthologous cluster's gene, not the same protein of the same cluster.
PAIR_LABEL = "S1"
_RELATION_RANK = {"R0": 0, "R1": 1, "R2": 2}
_SAME_SPECIES = " (same species)"


@dataclass(frozen=True)
class Characterization:
    """What the sources record of one gene: every qualifying ``references`` in the order the sources are taken, and the ones the product and the symbol come from (``None``: no source gives it)."""

    references: tuple[CharacterizedReference, ...] = ()
    product: CharacterizedReference | None = None
    symbol: CharacterizedReference | None = None

    @property
    def empty(self) -> bool:
        return not self.references


EMPTY = Characterization()


def _squeeze(text: str) -> str:
    return " ".join(text.split())


def _identifier_like(token: str, name_rules: Any) -> bool:
    core = token.strip(",;()[]")
    return bool(core) and any(pattern.fullmatch(core) for _, pattern in name_rules.identifier_patterns)


def strip_reference_locus_tags(name: str, name_rules: Any) -> tuple[str, list[str]]:
    """``name`` without the locus tags of the reference genome it carries, and those tags. A locus tag is a token the cleaning rules' identifier patterns match (``AFUB_079040``, ``AN6793``):
    it names a gene of another genome. Nothing else is changed (no case, no symbol, no hedge word); the whitespace and the empty brackets the removal leaves are collapsed."""
    kept: list[str] = []
    removed: list[str] = []
    for token in _squeeze(name).split(" "):
        if _identifier_like(token, name_rules):
            removed.append(token.strip(",;()[]"))
            continue
        kept.append(token)
    text = _squeeze(re.sub(r"\(\s*\)|\[\s*\]", "", " ".join(kept)))
    text = re.sub(r"\s+([,;])", r"\1", text).strip(" ,;")
    return text, removed


def _symbol_of(candidates: Sequence[str], name_rules: Any) -> str | None:
    """The first of ``candidates`` that is a gene symbol: one word, and no systematic (ORF) name."""
    for candidate in candidates:
        text = str(candidate or "").strip()
        if text and len(text.split()) == 1 and not _identifier_like(text, name_rules):
            return text
    return None


def _informative_name(product: str | None, name_rules: Any, table: Any) -> tuple[str | None, list[str]]:
    """The name the sources' ``product`` gives (:func:`strip_reference_locus_tags`) and the removed locus tags; ``None`` when nothing informative is left."""
    if not product or not product.strip():
        return None, []
    text, removed = strip_reference_locus_tags(product, name_rules)
    if not text or not table.judge(text).informative:
        return None, removed
    return text, removed


def _passes(identity: float | None, q_coverage: float | None, t_coverage: float | None, relation: str | None, values: Mapping[str, Any]) -> bool:
    """The numbers of the rule: the identity and both coverages reach their floors, and the relation is one of the same species (``characterized_relations``)."""
    identity_floor = float(values["characterized_min_identity"])
    coverage_floor = float(values["characterized_min_coverage"])
    allowed = tuple(values["characterized_relations"])
    if identity is None or q_coverage is None or t_coverage is None or relation not in allowed:
        return False
    return identity >= identity_floor and q_coverage >= coverage_floor and t_coverage >= coverage_floor


def _rank(relation: str | None) -> int:
    return _RELATION_RANK.get(relation or "", len(_RELATION_RANK))


def _swissprot_reference(rows: Sequence[Any], values: Mapping[str, Any], name_rules: Any, table: Any) -> CharacterizedReference | None:
    """The best qualifying Swiss-Prot Fungi hit of the gene (highest identity, then the closest taxon relation, then the bit score), as a reference."""
    hits = [
        row
        for row in rows
        if row.feature_type == "ref_hit"
        and row.db_name == SWISSPROT_DATABASE
        and _passes(row.identity, row.q_coverage, row.t_coverage, row.qualifiers.get("taxon_relation"), values)
    ]
    if not hits:
        return None
    best = min(hits, key=lambda r: (-(r.identity or 0.0), _rank(r.qualifiers.get("taxon_relation")), -(r.score or 0.0), r.evidence_id))
    q = best.qualifiers
    details = q.get("source_details") or {}
    product = q.get("name")
    name, removed = _informative_name(product, name_rules, table)
    accession = str(q.get("accession") or "")
    if not accession:
        return None
    return CharacterizedReference(
        source=SWISSPROT_DATABASE,
        accession=accession,
        entry=str(details["entry_name"]) if details.get("entry_name") else None,
        release=best.db_version,
        organism=q.get("organism"),
        identity=best.identity,
        q_coverage=best.q_coverage,
        t_coverage=best.t_coverage,
        taxon_relation=q.get("taxon_relation"),
        symbol=_symbol_of(list(details.get("gene_names") or ()), name_rules),
        product=_squeeze(str(product)) if product and str(product).strip() else None,
        name=name,
        reference_locus_tags=removed,
        evidence_ids=[best.evidence_id],
        inference=f"similar to AA sequence{_SAME_SPECIES}:UniProtKB:{accession}",
    )


def _funbgcs_reference(
    rows: Sequence[Any], syntenic: Sequence[SyntenicGene], values: Mapping[str, Any], name_rules: Any, table: Any
) -> CharacterizedReference | None:
    """The best qualifying FunBGCs gene that an S1 match pairs with the gene: the pair's identity, the row it comes from for the coverages and the relation, the curated symbol and protein name."""
    found: list[tuple[SyntenicGene, Any]] = []
    for pair in syntenic:
        if pair.source != FUNBGCS_DATABASE or pair.label != PAIR_LABEL or (pair.source_label is not None and pair.source_label != PAIR_LABEL):
            continue
        for row in rows:
            if row_is_pair(row.qualifiers, row.feature_type, pair) and _passes(pair.identity, row.q_coverage, row.t_coverage, row.qualifiers.get("taxon_relation"), values):
                found.append((pair, row))
                break
    if not found:
        return None
    pair, row = min(found, key=lambda item: (-(item[0].identity or 0.0), _rank(item[1].qualifiers.get("taxon_relation")), item[0].record_id, item[0].reference))
    name, removed = _informative_name(pair.product, name_rules, table)
    return CharacterizedReference(
        source=FUNBGCS_DATABASE,
        accession=pair.reference,
        entry=pair.accession,
        curated_record=pair.record_id,
        release=row.db_version,
        organism=row.qualifiers.get("organism"),
        identity=pair.identity,
        q_coverage=row.q_coverage,
        t_coverage=row.t_coverage,
        taxon_relation=row.qualifiers.get("taxon_relation"),
        symbol=_symbol_of([pair.symbol] if pair.symbol else [], name_rules),
        product=_squeeze(pair.product) if pair.product and pair.product.strip() else None,
        name=name,
        reference_locus_tags=removed,
        evidence_ids=[row.evidence_id],
        inference=f"similar to AA sequence{_SAME_SPECIES}:FunBGCs:{pair.reference}",
    )


def characterize(call: Any, res: Any, values: Mapping[str, Any], syntenic: Sequence[SyntenicGene] = ()) -> Characterization:
    """The characterized-gene sources of one gene: ``call`` is reconciliation's ``ProteinCall`` (its ``rows`` are the protein's evidence; ``None`` for a gene no annotator searched), ``res`` its
    resources (the cleaning rules and the uninformative-product list) and ``syntenic`` the gene's pairs of S1 and S2 curated matches. ``values`` are ``TOOL_DEFAULTS["bgc_annotate"]``."""
    if call is None or getattr(res, "product_policy", None) is None:
        return EMPTY
    name_rules, table = res.product_names.name_rules, res.uninformative
    rows = list(call.rows)
    found = [
        reference
        for reference in (
            _swissprot_reference(rows, values, name_rules, table),
            _funbgcs_reference(rows, syntenic, values, name_rules, table),
        )
        if reference is not None
    ]
    if not found:
        return EMPTY
    return Characterization(
        references=tuple(found),
        product=next((ref for ref in found if ref.name), None),
        symbol=next((ref for ref in found if ref.symbol), None),
    )


def symbol_fields(characterization: Characterization) -> dict[str, Any]:
    """The keyword arguments of ``GeneAnnotation`` for a characterization: the symbol with its source, evidence and inferences, and every reference."""
    ref = characterization.symbol
    return {
        "gene_symbol": ref.symbol if ref else None,
        "gene_symbol_source": f"{ref.source}:{ref.accession}" if ref else None,
        "gene_symbol_evidence_ids": sorted(set(ref.evidence_ids)) if ref else [],
        "gene_symbol_inferences": [ref.inference] if ref and ref.inference else [],
        "characterized_references": [reference.model_copy(deep=True) for reference in characterization.references],
    }


__all__ = ["EMPTY", "Characterization", "characterize", "strip_reference_locus_tags", "symbol_fields"]
