"""Product names in BGC Annotate (T475, board decision 58 U3, comparison row A15; ``docs/bgc_annotate.md`` §29).

**The rule** (the user, 2026-10-28): *a product already annotated in the input (anything other than 'hypothetical protein' /
'uncharacterized protein') keeps its original product and gene name; FunSuite names only the rest.* So, for each gene:

- the input product is **informative** when it is not (the whole of it) on ``resources/naming/uninformative_products.yaml``
  (eight names, all decided by the user: two by decision 58 U3, the six equivalents by decision 61, T523),
  once its whitespace is normalised, its case folded and a trailing locus tag, protein id or parenthetical id token removed;
  an informative product is the gene's ``product`` **verbatim** (no cleaning, no case change, no rewording),
  ``product_source`` ``input_annotation``, and the input's ``gene_name`` is kept;
- otherwise the product is the name FunSuite predicted (:func:`predict_product`, policy P18, T476), ``funsuite:<rule>``, or,
  with none, ``hypothetical protein`` (``product_source`` ``none``);
- the predicted name is computed for **every** gene, informative-input genes included, and is shown beside the input product
  (``predicted_product*``); it never replaces an informative input product.

**What this module never does.** Decisions 34 and 38 stand: the input ``gene`` and ``product`` are identity labels. The only test
applied to an input product is the whole-name match above, which decides *preservation*; the product is never parsed for what the
protein does, never read as evidence, and no role, class, level, flag or conflict depends on it (``tests/test_product_names.py``
changes every input product and checks that none of them moves). ``gene_name`` is the input's, or ``None``: FunSuite assigns a gene symbol only to a CHARACTERIZED gene (T782, the user's decision of
2026-11-11): a gene that is the same protein as a characterized gene of the same species takes the symbol Swiss-Prot Fungi or FunBGCs records (``gene_symbol``, beside ``gene_name``, never replacing it;
:mod:`.characterized_gene`), never an ORF name and never one made up.

**What T476 fills.** :func:`predict_product` is the one place the predicted name enters, as a :class:`PredictedProduct` (the name,
``funsuite:<rung>``, the evidence ids behind it, the version of the naming rule and the INSDC ``/inference`` strings that cite the
evidence). It delegates to :mod:`.product_names` (policy P18: a ranked ladder, ENZYME names first). Everything downstream (``product``,
the exports, the summary) reads it as T475 built it.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from typing import Any

from ..consolidation.models import (
    NO_NAME_PRODUCT,
    PRODUCT_SOURCE_FUNSUITE_PREFIX,
    PRODUCT_SOURCE_INPUT,
    PRODUCT_SOURCE_NONE,
    heuristic_method,
)
from .characterized_gene import EMPTY, Characterization, symbol_fields

#: The package resource that lists the products the input annotated with nothing (``resources/naming/``).
UNINFORMATIVE_PRODUCTS_FILE = "naming/uninformative_products.yaml"
#: ``method`` of the preservation rule: FunSuite's whole-name match, which decides preservation and never function.
UNINFORMATIVE_PRODUCT_METHOD = heuristic_method("uninformative-product")

#: The ``curation_status`` values of the list: ``decided`` once the user has decided every name on it (decision 61, T523), ``proposed``
#: while a name is only proposed.
CURATION_STATUSES = ("decided", "proposed")

#: Why an input product is uninformative (:attr:`ProductJudgement.reason`); ``informative`` is the only other value.
REASON_MISSING = "missing"
REASON_BLANK = "blank"
REASON_IS_IDENTIFIER = "identifier_only"
REASON_LISTED = "listed"
REASON_INFORMATIVE = "informative"


class NamingResourceError(ValueError):
    """The naming resource breaks its own rules (a programming error of the card that edited it)."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise NamingResourceError(f"{UNINFORMATIVE_PRODUCTS_FILE}: {message}")


def _squeeze(text: str) -> str:
    """``text`` with every run of whitespace one space and the ends trimmed (``str.split`` knows Unicode whitespace)."""
    return " ".join(text.split())


# A trailing token, alone or in parentheses / square brackets: the last whitespace-separated word.
_BRACKETED = re.compile(r"^[(\[]\s*(?P<inner>[^()\[\]\s]+)\s*[)\]]$")


@dataclass(frozen=True)
class ProductJudgement:
    """What the preservation rule found for one input product: ``informative`` (kept verbatim) or not, and why.

    ``reason`` is ``informative``, ``missing`` (no product), ``blank`` (only whitespace), ``identifier_only`` (nothing is left
    of it once its identifiers are removed: it is the gene's locus tag or protein id) or ``listed`` (the whole of it is a name
    of the list, ``matched``)."""

    informative: bool
    reason: str
    matched: str | None = None


@dataclass(frozen=True)
class UninformativeProducts:
    """``resources/naming/uninformative_products.yaml`` parsed: the names, the identifier tokens and the file's sha256."""

    version: str
    curation_status: str
    decided: tuple[str, ...]
    proposed: tuple[str, ...]
    identifier_tokens: tuple[tuple[str, re.Pattern[str]], ...]
    sha256: str
    #: The names as compared: whitespace normalised and case folded.
    names: frozenset[str] = field(default_factory=frozenset)

    def normalise(self, product: str) -> str:
        """``product`` as it is compared with the names: its whitespace normalised and its case folded."""
        return _squeeze(product).casefold()

    def _is_identifier(self, token: str, own: frozenset[str]) -> bool:
        folded = token.casefold()
        if folded in own:
            return True
        return any(pattern.fullmatch(token) for _, pattern in self.identifier_tokens)

    def strip_identifiers(self, product: str, locus_tag: str | None = None, protein_id: str | None = None) -> str:
        """``product`` (whitespace-normalised, case kept) without its trailing identifiers: the gene's own locus tag or protein
        id (the protein id also without its ``.N`` version), or a token of ``identifier_tokens``, each alone or in parentheses or
        square brackets, repeatedly; never down to nothing (a product that is only identifiers stays whole)."""
        own = {value.casefold() for value in (locus_tag, protein_id) if value}
        if protein_id and "." in protein_id:
            own.add(protein_id.rsplit(".", 1)[0].casefold())
        frozen_own = frozenset(own)
        words = _squeeze(product).split(" ") if product.strip() else []
        while len(words) > 1:
            last = words[-1]
            bracketed = _BRACKETED.match(last)
            token = bracketed.group("inner") if bracketed else last
            if self._is_identifier(token, frozen_own):
                words.pop()
                continue
            break
        return " ".join(words)

    def judge(self, product: str | None, locus_tag: str | None = None, protein_id: str | None = None) -> ProductJudgement:
        """Whether the input ``product`` of a gene is informative (kept verbatim) or not.

        Whole-name and case-insensitive, after whitespace normalisation and the removal of a trailing locus tag, protein id or
        parenthetical id token. A product that is missing, blank, or is (only) the gene's locus tag or protein id is
        uninformative. Every other product is informative: DUF names and ``...domain-containing protein`` names included."""
        if product is None:
            return ProductJudgement(False, REASON_MISSING)
        if not product.strip():
            return ProductJudgement(False, REASON_BLANK)
        stripped = self.strip_identifiers(product, locus_tag, protein_id)
        own = {value.casefold() for value in (locus_tag, protein_id) if value}
        if protein_id and "." in protein_id:
            own.add(protein_id.rsplit(".", 1)[0].casefold())
        if len(stripped.split(" ")) == 1 and stripped.casefold() in own:
            return ProductJudgement(False, REASON_IS_IDENTIFIER)
        folded = self.normalise(stripped)
        if folded in self.names:
            return ProductJudgement(False, REASON_LISTED, matched=folded)
        return ProductJudgement(True, REASON_INFORMATIVE)


def parse_uninformative_products(text: str | bytes) -> UninformativeProducts:
    """The naming resource, checked: the ``decided`` names (at least one) and a ``proposed`` group (a list, empty once every name is
    decided), a ``curation_status`` of ``decided`` or ``proposed`` that agrees with it (``decided`` exactly when no name is
    proposed), every identifier pattern a valid regular expression with an id, and no name that is itself an identifier."""
    import yaml  # PyYAML is a base dependency; imported here so importing the module reads nothing

    raw = text.decode("utf-8") if isinstance(text, bytes) else text
    document = yaml.safe_load(raw)
    _require(isinstance(document, Mapping), "the file is not a mapping")
    _require(bool(document.get("version")), "no version")
    _require(document.get("method") == UNINFORMATIVE_PRODUCT_METHOD, f"method must be {UNINFORMATIVE_PRODUCT_METHOD}")
    names = document.get("names")
    _require(isinstance(names, Mapping) and set(names) == {"decided", "proposed"}, "names must hold 'decided' and 'proposed'")
    groups: dict[str, tuple[str, ...]] = {}
    for group in ("decided", "proposed"):
        values = names[group]
        # `proposed` is empty once the user has decided every name (T523, decision 61); `decided` always holds the user's own two
        _require(isinstance(values, list) and (bool(values) or group == "proposed"), f"names.{group} must be a non-empty list")
        _require(all(isinstance(value, str) and value.strip() for value in values), f"names.{group} holds non-empty strings")
        groups[group] = tuple(_squeeze(value) for value in values)
    status = str(document.get("curation_status") or "unrecorded")
    _require(status in CURATION_STATUSES, f"curation_status must be one of {', '.join(CURATION_STATUSES)}, not {status!r}")
    _require(
        (status == "decided") == (not groups["proposed"]),
        "curation_status is 'decided' exactly when no name is proposed (a name the user has not decided is listed under "
        "'proposed' and the file is 'proposed' until he does)",
    )
    _require(
        groups["decided"][0] == NO_NAME_PRODUCT,
        f"the first decided name is the product FunSuite gives a gene with no name ({NO_NAME_PRODUCT})",
    )
    folded = [value.casefold() for value in (*groups["decided"], *groups["proposed"])]
    _require(len(folded) == len(set(folded)), "a name is listed once")
    tokens: list[tuple[str, re.Pattern[str]]] = []
    seen: set[str] = set()
    for entry in document.get("identifier_tokens") or ():
        _require(isinstance(entry, Mapping) and entry.get("id") and entry.get("pattern"), "an identifier token has an id and a pattern")
        _require(entry["id"] not in seen, f"identifier token {entry['id']} is listed once")
        seen.add(entry["id"])
        try:
            pattern = re.compile(str(entry["pattern"]))
        except re.error as exc:
            raise NamingResourceError(f"{UNINFORMATIVE_PRODUCTS_FILE}: identifier token {entry['id']}: {exc}") from exc
        tokens.append((str(entry["id"]), pattern))
    for name in folded:
        _require(
            not any(pattern.fullmatch(name) for _, pattern in tokens),
            f"the name {name!r} is matched by an identifier token",
        )
    return UninformativeProducts(
        version=str(document["version"]),
        curation_status=status,
        decided=groups["decided"],
        proposed=groups["proposed"],
        identifier_tokens=tuple(tokens),
        sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        names=frozenset(folded),
    )


@cache
def load_uninformative_products() -> UninformativeProducts:
    """The package's naming resource, read and checked once."""
    node = resources.files("funsuite_bgc_np").joinpath("resources")
    for part in UNINFORMATIVE_PRODUCTS_FILE.split("/"):
        node = node.joinpath(part)
    return parse_uninformative_products(node.read_bytes())


# --------------------------------------------------------------------------- the decision


@dataclass(frozen=True)
class PredictedProduct:
    """A name FunSuite predicts for a gene (policy P18, T476): the name, where it comes from (``funsuite:<rung>``), the evidence
    rows behind it, the version of the naming rule and the INSDC ``/inference`` values that cite the evidence."""

    name: str
    source: str
    evidence_ids: tuple[str, ...] = ()
    rule_version: str = ""
    inferences: tuple[str, ...] = ()
    #: The protein signature a name made from an identifier (rung N6c, T778) rests on: ``(database, identifier, release)``. The release of a signature is not stable (the Guidelines'
    #: 3.B), so the run summary records it; ``None`` for every other name.
    signature: tuple[str, str, str | None] | None = None


def predict_product(
    call: Any, gene: Any, res: Any, values: Mapping[str, Any] | None = None, syntenic: Sequence[Any] = ()
) -> PredictedProduct | None:
    """The name FunSuite predicts for ``gene`` (policy P18, T476) from reconciliation's ``call`` (its ``ProteinCall``, ``None`` for a
    gene no annotator searched) and its resources ``res``; ``values`` are the settings in force (``TOOL_DEFAULTS["bgc_annotate"]``
    when not given). ``syntenic`` are the gene's pairs of S1 and S2 curated matches (T605, rung N1b). ``None`` is rung N7: the gene stays ``hypothetical protein`` (``product_source`` ``none``)."""
    from ..defaults import TOOL_DEFAULTS
    from . import product_names  # imported here: product_names imports PredictedProduct from this module

    return product_names.predict(call, gene, res, TOOL_DEFAULTS["bgc_annotate"] if values is None else values, syntenic)


@dataclass(frozen=True)
class ProductDecision:
    """The product fields of one gene's summary (``GeneAnnotation.gene_name`` ... ``predicted_product_inferences``)."""

    gene_name: str | None
    product: str
    product_source: str
    judgement: ProductJudgement
    predicted: PredictedProduct | None = None
    #: What the sources record of the gene when it is the same protein as a characterized gene of the same species (T782): the symbol and every qualifying reference.
    characterization: Characterization = EMPTY

    def fields(self) -> dict[str, Any]:
        """The keyword arguments of ``GeneAnnotation`` for these values."""
        predicted = self.predicted
        return {
            **symbol_fields(self.characterization),
            "gene_name": self.gene_name,
            "product": self.product,
            "product_source": self.product_source,
            "predicted_product": predicted.name if predicted else None,
            "predicted_product_source": predicted.source if predicted else None,
            "predicted_product_evidence_ids": sorted(set(predicted.evidence_ids)) if predicted else [],
            "predicted_product_rule_version": predicted.rule_version if predicted else None,
            "predicted_product_inferences": list(predicted.inferences) if predicted else [],
        }


def decide_product(
    *,
    locus_tag: str,
    protein_id: str | None,
    input_product: str | None,
    input_gene_name: str | None,
    table: UninformativeProducts,
    predicted: PredictedProduct | None = None,
    characterization: Characterization = EMPTY,
) -> ProductDecision:
    """The product of one gene (T475): the input product verbatim when it is informative, else the predicted name, else
    ``hypothetical protein``; the input gene name as it is (``None`` when the input has none). The gene symbol of a characterized gene (T782) is recorded beside it
    (``characterization``), never in its place."""
    gene_name = input_gene_name if input_gene_name is not None and input_gene_name.strip() else None
    judgement = table.judge(input_product, locus_tag, protein_id)
    if judgement.informative:
        assert input_product is not None
        return ProductDecision(gene_name, input_product, PRODUCT_SOURCE_INPUT, judgement, predicted, characterization)
    if predicted is not None:
        return ProductDecision(gene_name, predicted.name, predicted.source, judgement, predicted, characterization)
    return ProductDecision(gene_name, NO_NAME_PRODUCT, PRODUCT_SOURCE_NONE, judgement, None, characterization)


def source_kind(product_source: str | None) -> str:
    """``input_annotation``, ``funsuite`` (any ``funsuite:<rule>``), ``none`` or ``not_recorded``: the groups the run summary counts."""
    if product_source is None:
        return "not_recorded"
    return "funsuite" if product_source.startswith(PRODUCT_SOURCE_FUNSUITE_PREFIX) else product_source
