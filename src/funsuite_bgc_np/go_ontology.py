"""The Gene Ontology as BGC Annotate's GO rows are checked against it: one pinned release, term status and over-propagation
tags (T483; annotation pack 2026-10-28, board decision 58, lane Orthology position 1, comparison rows A03 to A05).

BGC Annotate reads GO terms from three sources that do not share a release: eggNOG-mapper labels its terms from the
``go-basic.obo`` bundled with the eggNOG data (data-version ``releases/2026-03-25``), InterProScan's InterPro2GO mapping and
PANTHER's own terms carry the ids and names of the InterPro release the run used, and nobody looked at ``is_obsolete``,
``replaced_by``, ``alt_id`` or the ``gocheck_do_not_annotate`` subset. On Af293 (judged against GO 2026-08-05) 48 of 9,184 GO
rows were obsolete, 24 were terms GO asks not to be used for direct annotation, 17 BGC genes carried more than 50 eggNOG GO
terms and a compound-specific term such as "helvolic acid biosynthetic process" sat on 16 genes of 7 BGCs. The *R. edulis*
annotation (Methods Report v3 section 14, Supplementary Table S-F4) generalised or removed such terms for GenBank. FunSuite does
not change or delete a row (a row is evidence): it **checks** each ``go_term`` row against one pinned release and **tags** it.

This module is the reader. ``funsuite setup --tools go`` (:mod:`funsuite_bgc_np.go_db`) installs the pinned ``go-basic.obo``;
the runner calls :func:`stamp_rows` each time it assembles an annotator's rows (``Annotator.go_terms``), cached chunks
included, so a new release or new rules cost no tool run (the cache holds what the tool said and is never rewritten; the same
design as the EC check of T489). Standard library and PyYAML only; nothing is downloaded and no tool runs.

What a row gets (qualifiers; the id the tool wrote stays in ``feature_id``, the label it wrote in ``feature_label``):

* ``go_primary_id``: the primary term of the id written (an ``alt_id`` resolved; an obsolete term is its own primary), and
  ``go_name``, that term's name in the pinned release (``feature_label`` stays the name the tool wrote: eggNOG-mapper's from its
  own bundled ontology, InterPro's from its own release).
* ``go_status`` (:data:`STATUS_KINDS`): ``current``; ``obsolete`` or ``obsolete_replaced_by:<id>`` (exactly one live
  ``replaced_by``); ``do_not_annotate`` (``subset: gocheck_do_not_annotate``); ``not_in_release`` (not a term of the pinned
  release: the check cannot judge it).
* ``go_release``: the GO release date, ``go_check_method``: ``funsuite-heuristic:go-hygiene``.
* ``go_tags`` (only when set) with ``go_tag_rules`` (the tag to the rule of Table S-F4 that set it) and ``go_tag_method``
  ``funsuite-heuristic:go-overpropagation``:

  - ``go_compound_specific``: G1, a process term below GO:0019748 (secondary metabolic process, is_a and part_of) that is not
    one of the 13 class-level terms of ``resources/go/overpropagation_rules.yaml`` (it names one compound or class of
    compounds); G1r, a term that regulates such a process; G3, one of the three function terms that name one enzyme
    (GO:0050637, GO:0046572, GO:0140398).
  - ``go_symbiont_interaction``: G2, GO:0044403 (biological process involved in symbiotic interaction) or a term below it;
    G2b, a symbiont- or attacker-side term outside that subtree by name (``symbiont``, ``development of symbiont in host``,
    ``venom-mediated``, ``hematophagy``).
  - ``go_bulk_transfer`` (a source that transfers terms by orthology, ``Annotator.go_bulk_transfer``): the gene has more than
    ``TOOL_DEFAULTS["bgc_annotate"]["go_bulk_transfer_max_terms"]`` non-redundant terms from that source (the terms of
    :data:`CURRENT`, an ancestor of another of them left out: the *R. edulis* count); every row of the gene from that source
    is tagged, with ``go_bulk_transfer_terms``, the count.
* ``go_basis``: ``phylogenetic_inference`` for a term PANTHER's tree gave (``rules.go_basis``, by ``db_name``).

Reconciliation reads the stamps (``never_informs_level`` for an obsolete or do-not-annotate term, P14 on ``go_primary_id``,
no tagged term as product evidence); this module takes no decision about a gene.
"""

from __future__ import annotations

import functools
import hashlib
import json
import re
import threading
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any, NamedTuple

import yaml

from .tool_assets import asset_root_hint, tool_asset_root

#: The ``funsuite setup`` tool, the pre-flight's name and the asset root's key (``FUNSUITE_GO_DIR``).
TOOL = "go"
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (nothing is downloaded at run time)."
MANIFEST_FILE = "manifest.json"
ONTOLOGY_FILE = "go-basic.obo"
RULES_FILE = "overpropagation_rules.yaml"

CURRENT = "current"
OBSOLETE = "obsolete"
OBSOLETE_REPLACED = "obsolete_replaced_by"
DO_NOT_ANNOTATE = "do_not_annotate"
NOT_IN_RELEASE = "not_in_release"
#: The kinds of ``go_status`` (the part before the first ``:``; ``obsolete_replaced_by`` is written ``obsolete_replaced_by:<id>``).
STATUS_KINDS: tuple[str, ...] = (CURRENT, OBSOLETE, OBSOLETE_REPLACED, DO_NOT_ANNOTATE, NOT_IN_RELEASE)

TAG_COMPOUND_SPECIFIC = "go_compound_specific"
TAG_SYMBIONT_INTERACTION = "go_symbiont_interaction"
TAG_BULK_TRANSFER = "go_bulk_transfer"
TAGS: tuple[str, ...] = (TAG_BULK_TRANSFER, TAG_COMPOUND_SPECIFIC, TAG_SYMBIONT_INTERACTION)

#: The qualifiers a stamped row carries (:func:`stamp_rows`); a stamp of an earlier release or rules is replaced.
PRIMARY_QUALIFIER = "go_primary_id"
NAME_QUALIFIER = "go_name"
STATUS_QUALIFIER = "go_status"
RELEASE_QUALIFIER = "go_release"
CHECK_METHOD_QUALIFIER = "go_check_method"
TAGS_QUALIFIER = "go_tags"
TAG_RULES_QUALIFIER = "go_tag_rules"
TAG_METHOD_QUALIFIER = "go_tag_method"
BULK_TERMS_QUALIFIER = "go_bulk_transfer_terms"
BASIS_QUALIFIER = "go_basis"
STAMPED_QUALIFIERS: tuple[str, ...] = (
    PRIMARY_QUALIFIER,
    NAME_QUALIFIER,
    STATUS_QUALIFIER,
    RELEASE_QUALIFIER,
    CHECK_METHOD_QUALIFIER,
    TAGS_QUALIFIER,
    TAG_RULES_QUALIFIER,
    TAG_METHOD_QUALIFIER,
    BULK_TERMS_QUALIFIER,
    BASIS_QUALIFIER,
)
#: The methods of the stamps (FunSuite rules over the pinned release, never the upstream tool's answer).
CHECK_METHOD = "funsuite-heuristic:go-hygiene"
TAG_METHOD = "funsuite-heuristic:go-overpropagation"

_GO_ID = re.compile(r"^GO:\d{7}$")
_GO_IN_LINE = re.compile(r"GO:\d{7}")
_REGULATES = ("regulates", "positively_regulates", "negatively_regulates")


class GoError(RuntimeError):
    """The GO files cannot be used."""


class GoNotInstalled(GoError):
    """The files are missing: the message names ``funsuite setup --tools go``."""


class GoFormatError(GoError):
    """A file does not follow the OBO format this reader needs, or the rules do not fit the release."""


def go_root() -> Path:
    """The asset root (``FUNSUITE_GO_DIR``, else ``third_party/go``)."""
    return tool_asset_root(TOOL)


def status_kind(status: str) -> str:
    """The kind of a ``go_status`` value: the part before the first ``:`` (``obsolete_replaced_by:GO:0000001`` is
    ``obsolete_replaced_by``)."""
    return status.split(":", 1)[0]


# --------------------------------------------------------------------------------------------------------------------
# The ontology

@dataclass(frozen=True)
class GoTerm:
    """One ``[Term]`` stanza of ``go-basic.obo`` (only what the checks read)."""

    id: str
    name: str
    namespace: str
    alt_ids: tuple[str, ...]
    obsolete: bool
    replaced_by: tuple[str, ...]
    subsets: frozenset[str]
    #: ``is_a`` and ``part_of`` parents (the edges GO's own go-basic.obo makes acyclic): the ancestors of the checks.
    parents: tuple[str, ...]
    #: ``(relation, target)`` of ``regulates``, ``positively_regulates`` and ``negatively_regulates``.
    regulates: tuple[tuple[str, str], ...]


def parse_obo(text: str) -> tuple[dict[str, str], dict[str, GoTerm]]:
    """``(header, terms by id)`` of an OBO file's text: the header's ``key: value`` lines (the first of each key), the
    ``[Term]`` stanzas (a ``[Typedef]`` is skipped). Raises :class:`GoFormatError` for a file with no term."""
    header: dict[str, str] = {}
    terms: dict[str, GoTerm] = {}
    current: dict[str, Any] | None = None
    in_term = False

    def keep() -> None:
        if current is not None and current.get("id"):
            identifier = current["id"]
            terms[identifier] = GoTerm(
                id=identifier,
                name=current.get("name", ""),
                namespace=current.get("namespace", ""),
                alt_ids=tuple(current["alt_ids"]),
                obsolete=current["obsolete"],
                replaced_by=tuple(current["replaced_by"]),
                subsets=frozenset(current["subsets"]),
                parents=tuple(current["parents"]),
                regulates=tuple(current["regulates"]),
            )

    for line in text.splitlines():
        if line.startswith("["):
            if in_term:
                keep()
            in_term = line.strip() == "[Term]"
            current = (
                {"alt_ids": [], "replaced_by": [], "subsets": [], "parents": [], "regulates": [], "obsolete": False}
                if in_term
                else None
            )
            continue
        key, separator, value = line.partition(": ")
        if not separator:
            continue
        if not in_term:
            if current is None and not terms:
                header.setdefault(key, value.strip())
            continue
        assert current is not None
        if key == "id":
            current["id"] = value.strip()
        elif key == "name":
            current["name"] = value.strip()
        elif key == "namespace":
            current["namespace"] = value.strip()
        elif key == "alt_id":
            current["alt_ids"].append(value.strip())
        elif key == "is_a":
            found = _GO_IN_LINE.match(value.strip())
            if found:
                current["parents"].append(found.group())
        elif key == "relationship":
            relation, _, rest = value.partition(" ")
            found = _GO_IN_LINE.search(rest)
            if found and relation == "part_of":
                current["parents"].append(found.group())
            elif found and relation in _REGULATES:
                current["regulates"].append((relation, found.group()))
        elif key == "subset":
            current["subsets"].append(value.strip())
        elif key == "is_obsolete":
            current["obsolete"] = value.strip() == "true"
        elif key == "replaced_by":
            found = _GO_IN_LINE.match(value.strip())
            if found:
                current["replaced_by"].append(found.group())
    if in_term:
        keep()
    if not terms:
        raise GoFormatError("the ontology file holds no [Term] stanza")
    return header, terms


class GoCheck(NamedTuple):
    """What the release says of one GO id as a tool wrote it: the term it resolves to (``primary_id``: itself for a primary
    or an obsolete term, ``None`` for an id the release does not hold), ``status`` (:data:`STATUS_KINDS`, with
    ``obsolete_replaced_by:<id>`` for an obsolete term with one live replacement) and the primary term's name and namespace."""

    go_id: str
    primary_id: str | None
    status: str
    name: str | None
    namespace: str | None

    @property
    def kind(self) -> str:
        return status_kind(self.status)


class GoOntology:
    """One release of ``go-basic.obo``: term status, alt_id resolution, ancestors and the non-redundant term set."""

    def __init__(
        self,
        terms: Mapping[str, GoTerm],
        data_version: str,
        release: str | None,
        sha256: str | None = None,
    ) -> None:
        self.terms = dict(terms)
        self.data_version = data_version
        #: The GO release date (``2026-08-05``), the one GO's citation policy asks to be named; ``None`` for text read in a
        #: test that states none. The ontology file itself carries only the ``data-version`` of the ontology edit.
        self.release = release
        self.sha256 = sha256
        self._alt = {alt: term.id for term in self.terms.values() for alt in term.alt_ids}
        self._ancestors: dict[str, frozenset[str]] = {}
        self._lock = threading.Lock()

    @classmethod
    def from_text(cls, text: str, release: str | None = None, sha256: str | None = None) -> GoOntology:
        header, terms = parse_obo(text)
        version = header.get("data-version")
        if not version:
            raise GoFormatError("the ontology file has no 'data-version' header line")
        return cls(terms, version, release, sha256)

    @classmethod
    def from_files(cls, root: Path) -> GoOntology:
        path = root / ONTOLOGY_FILE
        if not path.is_file():
            raise GoNotInstalled(f"The Gene Ontology is not installed ({path} missing). {SETUP_HINT}{asset_root_hint(TOOL)}")
        data = path.read_bytes()
        release = None
        manifest_file = root / MANIFEST_FILE
        if manifest_file.is_file():
            try:
                release = json.loads(manifest_file.read_text(encoding="utf-8")).get("release")
            except (OSError, ValueError):
                release = None
        return cls.from_text(data.decode("utf-8"), release, hashlib.sha256(data).hexdigest())

    def __len__(self) -> int:
        return len(self.terms)

    def counts(self) -> dict[str, int]:
        """The stanzas by standing: ``terms`` (all), ``current``, ``obsolete``, ``do_not_annotate``, ``alt_ids``."""
        obsolete = sum(1 for term in self.terms.values() if term.obsolete)
        return {
            "terms": len(self.terms),
            "current": len(self.terms) - obsolete,
            "obsolete": obsolete,
            "do_not_annotate": sum(1 for term in self.terms.values() if not term.obsolete and "gocheck_do_not_annotate" in term.subsets),
            "alt_ids": len(self._alt),
        }

    def check(self, go_id: object) -> GoCheck:
        """The status of ``go_id`` as a tool wrote it (:class:`GoCheck`). An id the release holds neither as a term nor as an
        ``alt_id`` (or that is no GO id) is ``not_in_release``."""
        text = go_id.strip() if isinstance(go_id, str) else ""
        if not _GO_ID.match(text):
            return GoCheck(text, None, NOT_IN_RELEASE, None, None)
        term = self.terms.get(text)
        if term is None:
            primary = self._alt.get(text)
            term = self.terms.get(primary) if primary else None
        if term is None:
            return GoCheck(text, None, NOT_IN_RELEASE, None, None)
        if term.obsolete:
            live = [target for target in term.replaced_by if target in self.terms and not self.terms[target].obsolete]
            status = f"{OBSOLETE_REPLACED}:{live[0]}" if len(term.replaced_by) == 1 and len(live) == 1 else OBSOLETE
            return GoCheck(text, term.id, status, term.name, term.namespace)
        if "gocheck_do_not_annotate" in term.subsets:
            return GoCheck(text, term.id, DO_NOT_ANNOTATE, term.name, term.namespace)
        return GoCheck(text, term.id, CURRENT, term.name, term.namespace)

    def ancestors(self, term_id: str) -> frozenset[str]:
        """The strict ancestors of a term by ``is_a`` and ``part_of`` (the empty set for a term the release does not hold)."""
        with self._lock:
            known = self._ancestors.get(term_id)
        if known is not None:
            return known
        found: set[str] = set()
        stack = list(self.terms[term_id].parents) if term_id in self.terms else []
        while stack:
            parent = stack.pop()
            if parent in found:
                continue
            found.add(parent)
            if parent in self.terms:
                stack.extend(self.terms[parent].parents)
        result = frozenset(found)
        with self._lock:
            self._ancestors[term_id] = result
        return result

    def subset_terms(self, subset: str) -> frozenset[str]:
        """The ids of the current (not obsolete) terms of the GO subset ``subset`` (the ``subset:`` lines of ``go-basic.obo``, e.g. ``goslim_yeast``); empty for a subset the release does not hold."""
        return frozenset(term.id for term in self.terms.values() if subset in term.subsets and not term.obsolete)

    def non_redundant(self, term_ids: Iterable[str]) -> list[str]:
        """The most specific of ``term_ids`` (primary ids): those that are not an ancestor of another of them, sorted."""
        ids = set(term_ids)
        covered: set[str] = set()
        for identifier in ids:
            covered |= self.ancestors(identifier)
        return sorted(ids - covered)


# --------------------------------------------------------------------------------------------------------------------
# The over-propagation rules

@dataclass(frozen=True)
class GoRules:
    """``resources/go/overpropagation_rules.yaml`` as data."""

    version: str
    compound_root: str
    class_level: Mapping[str, str]
    specific_function: Mapping[str, str]
    regulation_of_compound: bool
    symbiont_root: str
    symbiont_name_patterns: tuple[re.Pattern[str], ...]
    #: ``db_name`` of a row to its ``go_basis`` (``PANTHER``: ``phylogenetic_inference``).
    go_basis: Mapping[str, str]
    sha256: str

    @classmethod
    def from_text(cls, text: str) -> GoRules:
        data = yaml.safe_load(text)
        if not isinstance(data, Mapping):
            raise GoFormatError(f"{RULES_FILE}: not a mapping")
        try:
            compound, symbiont = data["compound_specific"], data["symbiont_interaction"]
            rules = cls(
                version=str(data["version"]),
                compound_root=str(compound["root"]),
                class_level={str(k): str(v) for k, v in compound["class_level_terms"].items()},
                specific_function={str(k): str(v) for k, v in compound["specific_function_terms"].items()},
                regulation_of_compound=bool(compound["regulation_of_compound_processes"]),
                symbiont_root=str(symbiont["root"]),
                symbiont_name_patterns=tuple(re.compile(str(p)) for p in symbiont["name_patterns"]),
                go_basis={str(k): str(v) for k, v in (data.get("go_basis") or {}).items()},
                sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            )
        except (KeyError, TypeError, AttributeError, re.error) as exc:
            raise GoFormatError(f"{RULES_FILE}: {type(exc).__name__}: {exc}") from exc
        for identifier in (rules.compound_root, rules.symbiont_root, *rules.class_level, *rules.specific_function):
            if not _GO_ID.match(identifier):
                raise GoFormatError(f"{RULES_FILE}: {identifier!r} is no GO id")
        return rules


def rules_path() -> Path:
    return Path(str(resources.files("funsuite_bgc_np").joinpath("resources").joinpath("go").joinpath(RULES_FILE)))


@functools.lru_cache(maxsize=1)
def load_rules() -> GoRules:
    """The package's rules, read once per process."""
    return GoRules.from_text(rules_path().read_text(encoding="utf-8"))


def rules_problems(ontology: GoOntology, rules: GoRules) -> list[str]:
    """What makes the rules not fit the release (empty: they fit). Every term the rules name must be a current term of the
    release, and a class-level or function term must still have the name the rules record, so a refreshed pin that renamed or
    obsoleted one fails loudly instead of tagging by a stale list."""
    problems: list[str] = []
    named = {
        **rules.class_level,
        **rules.specific_function,
        rules.compound_root: "",
        rules.symbiont_root: "",
    }
    for identifier, name in named.items():
        term = ontology.terms.get(identifier)
        if term is None:
            problems.append(f"{identifier} is no term of the release ({ontology.data_version})")
        elif term.obsolete:
            problems.append(f"{identifier} ({term.name}) is obsolete in the release ({ontology.data_version})")
        elif name and term.name != name:
            problems.append(f"{identifier} is named {term.name!r} in the release ({ontology.data_version}), the rules record {name!r}")
    return problems


def term_tags(ontology: GoOntology, rules: GoRules, primary_id: str) -> dict[str, str]:
    """``{tag: rule}`` the over-propagation rules give a primary term (:data:`TAG_COMPOUND_SPECIFIC`,
    :data:`TAG_SYMBIONT_INTERACTION`; the bulk-transfer tag belongs to a gene, :func:`stamp_rows`). Empty for an obsolete
    term or one the release does not hold."""
    term = ontology.terms.get(primary_id)
    if term is None or term.obsolete:
        return {}

    def below_root(identifier: str) -> bool:
        """A process strictly below GO:0019748 that is not one of the class-level terms (it names one compound or class)."""
        return identifier not in rules.class_level and rules.compound_root in ontology.ancestors(identifier)

    tags: dict[str, str] = {}
    if primary_id in rules.specific_function:
        tags[TAG_COMPOUND_SPECIFIC] = "G3"
    elif below_root(primary_id):
        tags[TAG_COMPOUND_SPECIFIC] = "G1"
    elif rules.regulation_of_compound and any(below_root(target) for _relation, target in term.regulates):
        tags[TAG_COMPOUND_SPECIFIC] = "G1r"
    if primary_id == rules.symbiont_root or rules.symbiont_root in ontology.ancestors(primary_id):
        tags[TAG_SYMBIONT_INTERACTION] = "G2"
    elif any(pattern.match(term.name) for pattern in rules.symbiont_name_patterns):
        tags[TAG_SYMBIONT_INTERACTION] = "G2b"
    return tags


# --------------------------------------------------------------------------------------------------------------------
# Rows

class StampedRow(NamedTuple):
    """What :func:`stamp_rows` decided for one row: the check of its id and the tags it got (tag to rule)."""

    check: GoCheck
    tags: Mapping[str, str]


def stamp_rows(
    rows: Sequence[Mapping[str, Any]],
    feature_types: Sequence[str],
    ontology: GoOntology,
    rules: GoRules,
    *,
    bulk_max_terms: int | None = None,
) -> tuple[list[dict[str, Any]], list[StampedRow], int | None]:
    """The rows of one protein of one annotator with the GO check in the qualifiers of every row of ``feature_types``
    (``feature_id`` is the GO id), the other rows unchanged, and what was decided: one :class:`StampedRow` per GO row and the
    protein's non-redundant term count when ``bulk_max_terms`` is given (``None`` otherwise). Nothing is removed and the id and
    label the tool wrote stay as they were; a stamp from an earlier release or rules is replaced.

    ``bulk_max_terms`` is set for an annotator that transfers GO terms by orthology: a protein with more non-redundant current
    terms than that has every GO row of the annotator tagged :data:`TAG_BULK_TRANSFER`."""
    wanted = set(feature_types)
    go_rows = [(index, row) for index, row in enumerate(rows) if row.get("feature_type") in wanted]
    checks = {index: ontology.check(row.get("feature_id")) for index, row in go_rows}
    tag_cache: dict[str, dict[str, str]] = {}
    bulk_count: int | None = None
    bulk = False
    if bulk_max_terms is not None:
        current = {check.primary_id for check in checks.values() if check.kind == CURRENT and check.primary_id}
        bulk_count = len(ontology.non_redundant(current))
        bulk = bulk_count > bulk_max_terms
    out = [dict(row) for row in rows]
    stamped: list[StampedRow] = []
    for index, row in go_rows:
        check = checks[index]
        qualifiers = dict(row.get("qualifiers") or {})
        for key in STAMPED_QUALIFIERS:
            qualifiers.pop(key, None)
        qualifiers[PRIMARY_QUALIFIER] = check.primary_id or check.go_id
        if check.name:
            qualifiers[NAME_QUALIFIER] = check.name
        qualifiers[STATUS_QUALIFIER] = check.status
        qualifiers[RELEASE_QUALIFIER] = ontology.release
        qualifiers[CHECK_METHOD_QUALIFIER] = CHECK_METHOD
        tags: dict[str, str] = {}
        if check.primary_id:
            tags.update(tag_cache.setdefault(check.primary_id, term_tags(ontology, rules, check.primary_id)))
        if bulk:
            tags[TAG_BULK_TRANSFER] = "bulk_transfer"
            qualifiers[BULK_TERMS_QUALIFIER] = bulk_count
        if tags:
            ordered = {tag: tags[tag] for tag in TAGS if tag in tags}
            qualifiers[TAGS_QUALIFIER] = list(ordered)
            qualifiers[TAG_RULES_QUALIFIER] = ordered
            qualifiers[TAG_METHOD_QUALIFIER] = TAG_METHOD
        basis = rules.go_basis.get(str(row.get("db_name") or ""))
        if basis:
            qualifiers[BASIS_QUALIFIER] = basis
        out[index]["qualifiers"] = qualifiers
        stamped.append(StampedRow(check, tags))
    return out, stamped, bulk_count


def stamp_summary(
    ontology: GoOntology, rules: GoRules, rows: int, checks: Iterable[StampedRow], bulk_proteins: int, bulk_max_terms: int | None
) -> dict[str, Any]:
    """What a run recorded of its GO checks, for the annotator's summary: the release, the rows, the distinct terms and the
    rows by status and by tag."""
    by_status = Counter({kind: 0 for kind in STATUS_KINDS})
    by_tag = Counter({tag: 0 for tag in TAGS})
    terms: set[str] = set()
    alt_rows = tagged = 0
    for stamped in checks:
        by_status[stamped.check.kind] += 1
        terms.add(stamped.check.primary_id or stamped.check.go_id)
        if stamped.check.primary_id and stamped.check.primary_id != stamped.check.go_id:
            alt_rows += 1
        if stamped.tags:
            tagged += 1
        for tag in stamped.tags:
            by_tag[tag] += 1
    return {
        "source": "Gene Ontology go-basic.obo",
        "release": ontology.release,
        "data_version": ontology.data_version,
        "go_basic_sha256": ontology.sha256,
        "rules_version": rules.version,
        "rules_sha256": rules.sha256,
        "check_method": CHECK_METHOD,
        "tag_method": TAG_METHOD,
        "rows_with_go": rows,
        "distinct_terms": len(terms),
        "rows_by_status": dict(by_status),
        "rows_with_alt_id": alt_rows,
        "rows_tagged": tagged,
        "rows_by_tag": dict(by_tag),
        "bulk_transfer": {"max_terms": bulk_max_terms, "proteins": bulk_proteins},
    }


# --------------------------------------------------------------------------------------------------------------------
# The installed release

_LOCK = threading.Lock()


@functools.lru_cache(maxsize=4)
def _load(root: str, signature: tuple[int, int]) -> GoOntology:
    return GoOntology.from_files(Path(root))


def open_installed() -> GoOntology:
    """The release in ``FUNSUITE_GO_DIR`` (else ``third_party/go``), read once per process and file version. A missing file is
    :class:`GoNotInstalled`, naming ``funsuite setup --tools go``; nothing is downloaded."""
    root = go_root()
    path = root / ONTOLOGY_FILE
    if not path.is_file():
        raise GoNotInstalled(f"The Gene Ontology is not installed ({path} missing). {SETUP_HINT}{asset_root_hint(TOOL)}")
    stat = path.stat()
    with _LOCK:
        return _load(str(root), (stat.st_size, stat.st_mtime_ns))


def installed_manifest() -> dict[str, Any]:
    """The manifest ``funsuite setup --tools go`` wrote (the pin, the release, the data-version, the counts)."""
    path = go_root() / MANIFEST_FILE
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GoNotInstalled(f"The GO manifest {path} cannot be read ({exc}). {SETUP_HINT}{asset_root_hint(TOOL)}") from exc


__all__ = [
    "BASIS_QUALIFIER",
    "BULK_TERMS_QUALIFIER",
    "CHECK_METHOD",
    "CURRENT",
    "DO_NOT_ANNOTATE",
    "MANIFEST_FILE",
    "NAME_QUALIFIER",
    "NOT_IN_RELEASE",
    "OBSOLETE",
    "OBSOLETE_REPLACED",
    "ONTOLOGY_FILE",
    "PRIMARY_QUALIFIER",
    "RULES_FILE",
    "SETUP_HINT",
    "STAMPED_QUALIFIERS",
    "STATUS_KINDS",
    "STATUS_QUALIFIER",
    "TAGS",
    "TAGS_QUALIFIER",
    "TAG_BULK_TRANSFER",
    "TAG_COMPOUND_SPECIFIC",
    "TAG_METHOD",
    "TAG_SYMBIONT_INTERACTION",
    "TOOL",
    "GoCheck",
    "GoError",
    "GoFormatError",
    "GoNotInstalled",
    "GoOntology",
    "GoRules",
    "GoTerm",
    "StampedRow",
    "go_root",
    "installed_manifest",
    "load_rules",
    "open_installed",
    "parse_obo",
    "rules_path",
    "rules_problems",
    "stamp_rows",
    "stamp_summary",
    "status_kind",
    "term_tags",
]
