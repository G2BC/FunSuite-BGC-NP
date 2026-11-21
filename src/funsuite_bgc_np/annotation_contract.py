"""BGC Annotate: the vocabulary, the sequence key and the evidence id of the data contract (T263).

The rules here are ``docs/bgc_annotate.md`` §1.5 (the sequence key), §3 (the evidence row and its id) and §4 (the
vocabulary); the models that carry them are in :mod:`funsuite_bgc_np.consolidation.models` (``AnnotationEvidence``,
``GeneAnnotation``, ``BgcAnnotationSummary``, ``BgcAnnotateReport``), which validate every evidence row with
:func:`check_feature_type`. The vocabulary is package data, ``annotation_vocab.yaml``: read once, when a model first
needs it (:func:`vocabulary`), so importing the models reads no file. Nothing here runs a tool or opens the network.

Only a card adds a term (spec §3.3 rule 3): a contract change, made in the YAML file, in the spec's §4, in the models,
in ``web/src/types/bgc.ts`` and in ``docs/data_dictionary.md`` §8 together (``tests/test_annotation_contract.py`` and
``web/src/tests/dataIngestion.test.mjs`` keep them equal). A card retires a feature type by naming itself in the entry's
``retired`` (T370 retired ``antismash_tfbs``): a row of it in a report written before still validates, and no annotator
writes one again (``AnnotationEvidence.create`` refuses it).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from functools import cache
from importlib import resources
from typing import Any

#: The package data file that holds the vocabulary.
VOCABULARY_FILE = "annotation_vocab.yaml"

#: The two scopes of a feature type and of an evidence row: a gene (``evidence/<annotator>.tsv``) or a BGC
#: (``evidence/<annotator>.bgc.tsv``), spec §3.1 and §3.2.
SCOPE_GENE = "gene"
SCOPE_BGC = "bgc"
SCOPES = (SCOPE_GENE, SCOPE_BGC)

#: A sequence key (spec §1.5): the lower-case hexadecimal sha256 of the normalized translation.
SEQUENCE_KEY_PATTERN = re.compile(r"^[0-9a-f]{64}$")
#: An evidence id (spec §3.1): the first 20 hexadecimal digits of a sha256.
EVIDENCE_ID_PATTERN = re.compile(r"^[0-9a-f]{20}$")
EVIDENCE_ID_LENGTH = 20
#: A reconciliation version (spec §6.1): ``<sha256 of policies>-<sha256 of class map>-<vocabulary version>``.
RECONCILIATION_VERSION_PATTERN = re.compile(r"^[0-9a-f]{64}-[0-9a-f]{64}-\S+$")
#: A policy of spec §6.2, as a conflict names it.
POLICY_PATTERN = re.compile(r"^P(?:[1-9]|1[0-7])$")

#: The columns of a gene-evidence table, ``evidence/<annotator>.tsv`` (spec §3.1), in order: ``locus_tag`` first.
GENE_EVIDENCE_COLUMNS: tuple[str, ...] = (
    "locus_tag",
    "protein_id",
    "bgc_ids",
    "evidence_id",
    "seq_key",
    "annotator",
    "tool",
    "tool_version",
    "db_name",
    "db_version",
    "method",
    "feature_type",
    "feature_id",
    "feature_label",
    "q_start",
    "q_end",
    "score",
    "score_kind",
    "evalue",
    "identity",
    "q_coverage",
    "t_coverage",
    "evidence_class",
    "level_hint",
    "qualifiers",
)
#: The columns of a BGC-evidence table, ``evidence/<annotator>.bgc.tsv`` (spec §3.2): the same, ``bgc_id`` first.
BGC_EVIDENCE_COLUMNS: tuple[str, ...] = ("bgc_id", *GENE_EVIDENCE_COLUMNS)


class NoUsableTranslation(ValueError):
    """A translation that gives no sequence key (spec §1.5); the message is the reason the gene's
    ``no_usable_translation`` flag records."""


def normalize_translation(translation: str) -> str:
    """Spec §1.5, in this order: remove all whitespace; upper-case; remove one terminal ``*``."""
    normalized = "".join(translation.split()).upper()
    return normalized[:-1] if normalized.endswith("*") else normalized


def sequence_key(translation: str | None) -> str:
    """The sequence key of a protein: the lower-case hexadecimal sha256 of the UTF-8 bytes of its normalized
    translation (spec §1.5).

    Raises :class:`NoUsableTranslation` with the reason when the gene has no translation, when it is empty after
    normalization, or when it holds an internal ``*`` (a stop codon inside the protein): such a gene gets no key, no
    annotator runs on it, and reconciliation reports it at ``E5`` / ``unknown`` with the flag ``no_usable_translation``.
    """
    if translation is None:
        raise NoUsableTranslation("no translation recorded")
    normalized = normalize_translation(translation)
    if not normalized:
        raise NoUsableTranslation("the translation is empty after normalization")
    if "*" in normalized:
        raise NoUsableTranslation(f"the translation holds an internal stop (*) at residue {normalized.index('*') + 1}")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _id_part(value: object) -> str:
    return "" if value is None else str(value)


def evidence_id_for(
    *,
    annotator: str,
    subject: str,
    feature_type: str,
    feature_id: str,
    q_start: int | None,
    q_end: int | None,
    tool_version: str,
    db_version: str | None,
) -> str:
    """The evidence id of a row (spec §3.1): the first 20 hexadecimal digits of
    ``sha256("annotator|seq_key|feature_type|feature_id|q_start|q_end|tool_version|db_version")``.

    ``subject`` is the row's ``seq_key`` for a gene row and its ``bgc_id`` for a BGC row (§3.2). A value that is not
    recorded (``q_start``, ``q_end`` or ``db_version`` ``None``) is the empty string, as the TSV writes it; integers
    are written in decimal. So the same raw output re-parsed gives the same id, and the rows of one protein at several
    locus tags share it (the locus tag is not hashed).
    """
    parts = (annotator, subject, feature_type, feature_id, q_start, q_end, tool_version, db_version)
    text = "|".join(_id_part(part) for part in parts)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:EVIDENCE_ID_LENGTH]


@dataclass(frozen=True)
class Emitter:
    """A card allowed to emit a feature type (spec §4.1 "Owner"), the annotator it builds and the evidence class of
    the rows that annotator writes. ``annotator`` is ``None`` for an opt-in card that has not named its annotator."""

    card: str
    annotator: str | None
    evidence_class: str


@dataclass(frozen=True)
class FeatureType:
    name: str
    scopes: tuple[str, ...]
    source: str
    emitters: tuple[Emitter, ...]
    #: The card that retired the type (``retired`` in the YAML): its rows are read, never written. ``None``: in use.
    retired: str | None = None


@dataclass(frozen=True)
class AnnotationVocabulary:
    """The parsed ``annotation_vocab.yaml``."""

    version: str
    levels: tuple[str, ...]
    evidence_classes: dict[str, tuple[str, str]]  # name -> (ECO id, ECO label)
    annotators: dict[str, dict[str, Any]]
    feature_types: dict[str, FeatureType]
    roles: dict[str, tuple[str, ...]]  # role -> its MIBiG gene-function categories
    mibig_names: tuple[str, ...]
    integrity: dict[str, bool]  # value -> counted as assessed
    integrity_kinds: dict[str, str]  # kind of integrity check (T820) -> its label ("Catalytic integrity")
    flags: dict[str, str]  # flag -> the rule that sets it

    @property
    def reconciliation_annotators(self) -> frozenset[str]:
        return frozenset(name for name, entry in self.annotators.items() if entry.get("reconciliation"))

    @property
    def unbuilt_annotators(self) -> frozenset[str]:
        """The annotators the vocabulary declares before their card builds them (``built: false``, T677 + T689): their feature types are
        declared, no annotator is registered for them and no row is written. The card that builds one deletes the key."""
        return frozenset(name for name, entry in self.annotators.items() if entry.get("built") is False)


class VocabularyError(ValueError):
    """``annotation_vocab.yaml`` breaks its own rules (a programming error of the card that edited it)."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise VocabularyError(f"{VOCABULARY_FILE}: {message}")


def parse_vocabulary(raw: Any) -> AnnotationVocabulary:
    """Check the YAML document ``raw`` against the rules of spec §4 and return it parsed.

    Every emitter's evidence class is one of ``evidence_classes`` and its annotator one of ``annotators`` (or null);
    every scope is ``gene`` or ``bgc``; the roles map each MIBiG category of the pinned schema exactly once.
    """
    _require(isinstance(raw, dict), "expected a mapping")
    version = raw.get("version")
    _require(isinstance(version, str) and bool(version.strip()), "version must be a non-empty string")
    levels = tuple(raw.get("levels") or ())
    _require(levels == ("E1", "E2", "E3", "E4", "E5"), "levels must be E1 to E5 (decision 38)")
    evidence_classes = {
        name: (entry["eco_id"], entry["eco_label"]) for name, entry in (raw.get("evidence_classes") or {}).items()
    }
    _require(bool(evidence_classes), "no evidence class")
    for name, (eco_id, _label) in evidence_classes.items():
        _require(re.fullmatch(r"ECO:\d{7}", eco_id) is not None, f"evidence class {name}: {eco_id!r} is not an ECO id")
    annotators = dict(raw.get("annotators") or {})
    _require(bool(annotators), "no annotator")
    for name, entry in annotators.items():
        _require("built" not in entry or entry["built"] is False, f"annotator {name}: `built` is `false` for an annotator its card has not built, and absent once it is")
        _require(not (entry.get("built") is False and entry.get("reconciliation")), f"annotator {name}: reconciliation is part of the step, never `built: false`")
    feature_types: dict[str, FeatureType] = {}
    for name, entry in (raw.get("feature_types") or {}).items():
        scopes = tuple(entry.get("scope") or ())
        _require(bool(scopes) and set(scopes) <= set(SCOPES), f"feature type {name}: scope must be a list of gene/bgc")
        emitters = []
        for emitter in entry.get("emitters") or ():
            card, annotator, evidence_class = emitter.get("card"), emitter.get("annotator"), emitter.get("evidence_class")
            _require(isinstance(card, str) and re.fullmatch(r"T\d+", card) is not None, f"feature type {name}: bad card {card!r}")
            _require(annotator is None or annotator in annotators, f"feature type {name}: unknown annotator {annotator!r}")
            _require(
                annotator is None or annotators[annotator].get("card") == card,
                f"feature type {name}: annotator {annotator} is built by {annotators.get(annotator, {}).get('card')}, not {card}",
            )
            _require(not (annotator and annotators[annotator].get("reconciliation")), f"feature type {name}: reconciliation emits no row")
            _require(evidence_class in evidence_classes, f"feature type {name}: unknown evidence class {evidence_class!r}")
            emitters.append(Emitter(card, annotator, evidence_class))
        _require(bool(emitters), f"feature type {name}: no emitter")
        named = [e.annotator for e in emitters if e.annotator is not None]
        _require(len(named) == len(set(named)), f"feature type {name}: an annotator is listed twice")
        retired = entry.get("retired")
        _require(
            retired is None or (isinstance(retired, str) and re.fullmatch(r"T\d+", retired) is not None),
            f"feature type {name}: retired names the card that retired it, not {retired!r}",
        )
        feature_types[name] = FeatureType(name, scopes, str(entry.get("source") or ""), tuple(emitters), retired)
    _require(bool(feature_types), "no feature type")
    schema = raw.get("mibig_gene_function_schema") or {}
    mibig_names = tuple(schema.get("names") or ())
    _require(bool(mibig_names), "the MIBiG gene-function names are missing")
    roles = {name: tuple(entry.get("mibig") or ()) for name, entry in (raw.get("roles") or {}).items()}
    mapped = [category for categories in roles.values() for category in categories]
    _require(sorted(mapped) == sorted(mibig_names), "the roles must map every MIBiG gene-function category exactly once")
    integrity = {name: bool(entry.get("assessed")) for name, entry in (raw.get("integrity") or {}).items()}
    _require(bool(integrity), "no integrity value")
    kinds_raw = raw.get("integrity_kinds") or {}
    integrity_kinds = {name: str(entry.get("label") or "") for name, entry in kinds_raw.items()}
    _require(
        bool(integrity_kinds) and all(integrity_kinds.values()) and all(entry.get("checks") for entry in kinds_raw.values()),
        "the kinds of integrity check are missing, or one has no label or does not say what it checks (T820)",
    )
    flags = {name: str(entry.get("set_by")) for name, entry in (raw.get("flags") or {}).items()}
    _require(bool(flags), "no flag")
    return AnnotationVocabulary(
        version=version,
        levels=levels,
        evidence_classes=evidence_classes,
        annotators=annotators,
        feature_types=feature_types,
        roles=roles,
        mibig_names=mibig_names,
        integrity=integrity,
        integrity_kinds=integrity_kinds,
        flags=flags,
    )


@cache
def vocabulary() -> AnnotationVocabulary:
    """The package's vocabulary, read and checked once."""
    import yaml  # PyYAML is a base dependency; imported here so that importing the models reads no file

    text = resources.files("funsuite_bgc_np").joinpath(VOCABULARY_FILE).read_text(encoding="utf-8")
    return parse_vocabulary(yaml.safe_load(text))


def check_feature_type(*, annotator: str, feature_type: str, evidence_class: str, scope: str) -> None:
    """Spec §3.1 and §3.3: ``feature_type`` exists in the vocabulary, has the row's ``scope``, belongs to
    ``annotator`` (the only annotator allowed to emit it, with its owner card), and its rows from that annotator are
    of ``evidence_class``. Raises ``ValueError`` naming what does not hold. A retired feature type passes: a report
    written before it was retired holds its rows; :func:`check_not_retired` refuses a new one."""
    vocab = vocabulary()
    if annotator not in vocab.annotators:
        raise ValueError(f"unknown annotator {annotator!r}; the vocabulary lists {', '.join(sorted(vocab.annotators))}")
    if annotator in vocab.reconciliation_annotators:
        raise ValueError(f"{annotator} writes the summaries and no evidence row (spec §3.3)")
    entry = vocab.feature_types.get(feature_type)
    if entry is None:
        raise ValueError(f"unknown feature type {feature_type!r}: a new feature type is a contract change (spec §3.3)")
    if scope not in entry.scopes:
        raise ValueError(f"feature type {feature_type} is {'/'.join(entry.scopes)}-scope, not a {scope} row")
    emitter = next((e for e in entry.emitters if e.annotator == annotator), None)
    if emitter is None:
        owners = ", ".join(f"{e.annotator or 'not yet named'} ({e.card})" for e in entry.emitters)
        raise ValueError(f"feature type {feature_type} belongs to {owners}, not to {annotator}")
    if evidence_class != emitter.evidence_class:
        raise ValueError(
            f"feature type {feature_type} from {annotator} is {emitter.evidence_class} evidence, not {evidence_class}"
        )


def check_not_retired(feature_type: str) -> None:
    """A new evidence row is never of a retired feature type (spec §4.1: its ``retired`` card). Raises ``ValueError``
    naming the card; an unknown feature type is :func:`check_feature_type`'s to refuse."""
    entry = vocabulary().feature_types.get(feature_type)
    if entry is not None and entry.retired:
        raise ValueError(
            f"feature type {feature_type} was retired by {entry.retired}: no annotator writes it; a report written before "
            "keeps its rows"
        )
