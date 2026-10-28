"""Swiss-Prot evidence read per claim, not per entry (T445; plan section 7 "Q3"; board decision 56; audit C05).

Until T445 a Swiss-Prot Fungi reference was ``experimental`` when any ``ECO:0000269`` stood on the entry's FUNCTION comment,
on an ``EC=`` of its description or on a CATALYTIC ACTIVITY. 27 of the 44 Swiss-Prot E1s the audit read rested on "part of
the gene cluster that mediates the biosynthesis of X" sentences: the experiment behind them shows that the protein belongs to
a cluster, not what it does. This module reads each claim of an entry on its own, with its own evidence, and gives it one
category:

* ``activity``: the protein is the agent of a chemical transformation or of binding (a reviewed verb list), or of the
  movement of a substrate across a membrane; a regulator needs a direct-control or DNA-binding statement;
* ``activity_hedged``: an activity with a hedge in its own clause ("probably catalyzes");
* ``pathway_membership``: the protein is part of a cluster, pathway or process (a membership pattern wins unless the protein
  is the subject of "catalyzes");
* ``phenotype``: what a perturbation does to the organism (a knockout is no assay of an activity);
* ``localisation``: where the protein is;
* ``other``.

Only an experimentally evidenced (``ECO:0000269``) ``activity`` claim, or a CATALYTIC ACTIVITY line with ``ECO:0000269``,
makes a reference ``experimental``, the E1 path of ``reference_homology``; an EC number alone does not. Every other
experimentally evidenced category stays on the reference as a qualifier (``experimental_claims``), E3 at most.

**What the flat file holds.** UniProt writes the evidence of a FUNCTION comment once, as a trailing group
``{ECO:0000269|PubMed:149131, ECO:0000305|PubMed:123642}`` (verified on the pinned 2026_03 division file: 30,995 of its 33,253
FUNCTION comments carry exactly one group, the others none, never a group in the middle of the text), and attributes each
sentence inline: ``(PubMed:149131)``, ``(By similarity)``, ``(Probable)``. So the evidence of a sentence is read back:

1. a sentence that cites PubMed ids (or ``Ref.N``) has the codes the group gives those ids; a cited id the group does not
   list gives nothing (it is never taken to be experimental);
2. ``(By similarity)`` is ``ECO:0000250`` and ``(Probable)`` is ``ECO:0000305``;
3. a sentence that cites nothing, in a comment where another sentence cites, has the evidence no sentence cites (the group
   minus the ids cited inline, and the bare codes), none when every id is cited elsewhere;
4. a comment that cites nowhere has one evidence for all its sentences: the whole group.

**Per EC number (T490).** The same parse gives each EC number of an entry its own evidence codes (:func:`ec_evidence`): the tag that
follows ``EC=<ec>`` in the description and the ``Evidence=`` of the CATALYTIC ACTIVITY lines that name it. An EC with
``ECO:0000269`` is experimental for that EC; it is still no claim of an activity, so the entry's ``experimental`` is as above.

The patterns are data, ``resources/refhits/function_sentence_patterns.yaml`` (versioned, ``curation_status: proposed``: the
PI approves the verb and pattern lists, decision 56). This module contains no list of words.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

PATTERNS_FILE = "function_sentence_patterns.yaml"
#: The categories of a claim; only ``activity`` gives E1.
ACTIVITY = "activity"
ACTIVITY_HEDGED = "activity_hedged"
PATHWAY_MEMBERSHIP = "pathway_membership"
PHENOTYPE = "phenotype"
LOCALISATION = "localisation"
OTHER = "other"
CATEGORIES: tuple[str, ...] = (ACTIVITY, ACTIVITY_HEDGED, PATHWAY_MEMBERSHIP, PHENOTYPE, LOCALISATION, OTHER)
#: The comment sections read as claims. FUNCTION is read sentence by sentence and CATALYTIC ACTIVITY line by line; the other
#: three carry one category for the whole comment.
FUNCTION = "FUNCTION"
CATALYTIC_ACTIVITY = "CATALYTIC ACTIVITY"
SECTION_CATEGORIES: Mapping[str, str] = {
    "PATHWAY": PATHWAY_MEMBERSHIP,
    "DISRUPTION PHENOTYPE": PHENOTYPE,
    "SUBCELLULAR LOCATION": LOCALISATION,
}
#: How a claim's evidence was found (rules 1 to 4 of the module's text).
BASIS_INLINE = "inline"
BASIS_BY_SIMILARITY = "by_similarity"
BASIS_PROBABLE = "probable"
BASIS_RESIDUAL = "residual"
BASIS_BLOCK = "block"
BASIS_UNATTRIBUTED = "unattributed"
BASIS_EVIDENCE_LINE = "evidence_line"
BASIS_NO_EVIDENCE = "no_evidence"
#: The longest sentence kept in a reference's ``activity_claims`` (the table keeps the claim's start, not the whole text).
MAX_CLAIM_TEXT = 400
#: The most experimentally evidenced activity claims a reference lists.
MAX_ACTIVITY_CLAIMS = 5

_ECO_GROUP = re.compile(r"\s*\{(ECO:[^}]*)\}")
_WORD = r"[A-Za-z][A-Za-z\-']*"


class PatternsError(ValueError):
    """The patterns file is not a valid one (the build refuses it: a pattern list that is wrong gives wrong E1s)."""


# --------------------------------------------------------------------------------------------------------------------
# The patterns


@dataclass(frozen=True)
class Pattern:
    id: str
    regex: re.Pattern[str]
    why: str


@dataclass(frozen=True, eq=False)
class Patterns:
    """The compiled patterns file (hashed by identity: :func:`load_patterns` hands out one object)."""

    version: str
    curation_status: str
    sha256: str
    experimental_code: str
    abbreviations: tuple[str, ...]
    attribution: re.Pattern[str]
    attribution_token: re.Pattern[str]
    hedges: re.Pattern[str]
    negations: re.Pattern[str]
    boundaries: re.Pattern[str]
    connectives: re.Pattern[str]
    leading_phrase: re.Pattern[str]
    adverbs: str  # a regex source: zero or more adverbs
    modals: str  # a regex source: one modal or auxiliary phrase
    forms: Mapping[str, tuple[str, str]]  # a verb form -> (verb lemma, kind)
    verb3: str
    verb_base: str
    verb_participle: str
    verb_ing: str
    nouns: str
    specific_nouns: str
    blockers: str
    exception_verbs: frozenset[str]
    direct_terms: tuple[re.Pattern[str], ...]
    own_name_min_length: int
    localisation: tuple[Pattern, ...]
    phenotype: tuple[Pattern, ...]
    membership: tuple[Pattern, ...]
    membership_first: frozenset[str]
    subject_forms: tuple[str, ...]


_KNOWN_KEYS = {
    "version",
    "curation_status",
    "curated_by",
    "categories",
    "experimental_code",
    "abbreviations",
    "attribution_tokens",
    "hedges",
    "negations",
    "clause_boundaries",
    "connectives",
    "leading_phrase",
    "adverbs",
    "modals",
    "nouns",
    "generic_nouns",
    "agent_blockers",
    "verbs",
    "membership_exception_verbs",
    "regulation_direct_terms",
    "subject_forms",
    "own_name_min_length",
    "localisation",
    "phenotype",
    "membership",
    "membership_before_phenotype",
}
_SUBJECT_FORMS = ("implicit", "implicit_nominal", "class_that", "it_enzyme", "own_name", "passive_own", "own_nominal", "has_activity")
_VERB_KINDS = ("catalysis", "binding", "transport", "regulation")


def _alternation(words: Iterable[str]) -> str:
    unique = sorted({w for w in words}, key=lambda w: (-len(w), w))
    return "|".join(re.escape(w) for w in unique)


def _modal_alternation(modals: Iterable[str], adverbs: str) -> str:
    """The modal and auxiliary phrases as a regex source; an adverb may follow the first word of a phrase ("is also able to")."""
    parts = []
    for phrase in sorted(set(modals), key=lambda m: (-len(m), m)):
        words = [re.escape(w) for w in phrase.split()]
        parts.append(words[0] if len(words) == 1 else rf"{words[0]}(?:\s+(?:{adverbs}))*\s+" + r"\s+".join(words[1:]))
    return "|".join(parts)


def _patterns(entries: Any, where: str) -> tuple[Pattern, ...]:
    if not isinstance(entries, list) or not entries:
        raise PatternsError(f"{PATTERNS_FILE}: '{where}' is a non-empty list")
    out: list[Pattern] = []
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"id", "regex", "why"}:
            raise PatternsError(f"{PATTERNS_FILE}: every entry of '{where}' has an id, a regex and a why")
        try:
            out.append(Pattern(str(entry["id"]), re.compile(str(entry["regex"]), re.IGNORECASE), str(entry["why"])))
        except re.error as exc:
            raise PatternsError(f"{PATTERNS_FILE}: the regex of '{where}.{entry['id']}' does not compile ({exc})") from exc
    ids = [p.id for p in out]
    if len(set(ids)) != len(ids):
        raise PatternsError(f"{PATTERNS_FILE}: '{where}' repeats an id")
    return tuple(out)


def _words(value: Any, where: str) -> list[str]:
    if not isinstance(value, list) or not value or not all(isinstance(w, str) and w.strip() for w in value):
        raise PatternsError(f"{PATTERNS_FILE}: '{where}' is a non-empty list of words")
    return [w.strip() for w in value]


def compile_patterns(text: str) -> Patterns:
    """Compile (and validate) the text of a patterns file."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise PatternsError(f"{PATTERNS_FILE} is not YAML ({exc})") from exc
    if not isinstance(data, dict):
        raise PatternsError(f"{PATTERNS_FILE} is a mapping")
    unknown = set(data) - _KNOWN_KEYS
    if unknown:
        raise PatternsError(f"{PATTERNS_FILE}: unknown key(s) {sorted(unknown)}")
    missing = _KNOWN_KEYS - {"curated_by"} - set(data)
    if missing:
        raise PatternsError(f"{PATTERNS_FILE}: missing key(s) {sorted(missing)}")
    if tuple(data["categories"]) != CATEGORIES:
        raise PatternsError(f"{PATTERNS_FILE}: 'categories' is {list(CATEGORIES)} (the code's)")
    if tuple(data["subject_forms"]) != _SUBJECT_FORMS:
        raise PatternsError(f"{PATTERNS_FILE}: 'subject_forms' is {list(_SUBJECT_FORMS)} (the code's, in this order)")
    forms: dict[str, tuple[str, str]] = {}
    columns: list[list[str]] = [[], [], [], []]
    verbs = data["verbs"]
    if not isinstance(verbs, dict) or set(verbs) != set(_VERB_KINDS):
        raise PatternsError(f"{PATTERNS_FILE}: 'verbs' has exactly the kinds {list(_VERB_KINDS)}")
    for kind in _VERB_KINDS:
        if not isinstance(verbs[kind], dict) or not verbs[kind]:
            raise PatternsError(f"{PATTERNS_FILE}: verbs.{kind} is a non-empty mapping")
        for lemma, listed in verbs[kind].items():
            if not isinstance(listed, list) or len(listed) != 4 or not all(isinstance(f, str) and re.fullmatch(r"[a-z]+", f) for f in listed):
                raise PatternsError(f"{PATTERNS_FILE}: verbs.{kind}.{lemma} lists four lower-case forms (3rd person, base, participle, -ing)")
            for column, form in zip(columns, listed, strict=True):
                column.append(form)
            for form in listed:
                forms.setdefault(form, (str(lemma), kind))
    exception = frozenset(_words(data["membership_exception_verbs"], "membership_exception_verbs"))
    for form in exception:
        if form not in forms:
            raise PatternsError(f"{PATTERNS_FILE}: membership_exception_verbs names '{form}', which is no listed verb form")
    tokens = _words(data["attribution_tokens"], "attribution_tokens")
    token_source = "|".join(tokens)
    try:
        attribution = re.compile(rf"\((?:(?:{token_source})(?:,\s*)?)+\)")
        attribution_token = re.compile(token_source)
        direct = tuple(re.compile(source, re.IGNORECASE) for source in _words(data["regulation_direct_terms"], "regulation_direct_terms"))
    except re.error as exc:
        raise PatternsError(f"{PATTERNS_FILE}: a regex does not compile ({exc})") from exc
    boundaries = data["clause_boundaries"]  # the spaces of " - " and ", but " are part of the boundary
    if not isinstance(boundaries, list) or not boundaries or not all(isinstance(b, str) and b.strip() for b in boundaries):
        raise PatternsError(f"{PATTERNS_FILE}: 'clause_boundaries' is a non-empty list of strings")
    membership = _patterns(data["membership"], "membership")
    first = _words(data["membership_before_phenotype"], "membership_before_phenotype")
    unknown_first = set(first) - {p.id for p in membership}
    if unknown_first:
        raise PatternsError(f"{PATTERNS_FILE}: membership_before_phenotype names {sorted(unknown_first)}, which no membership pattern has")
    status = str(data["curation_status"])
    if status not in ("proposed", "approved"):
        raise PatternsError(f"{PATTERNS_FILE}: curation_status is 'proposed' or 'approved'")
    return Patterns(
        version=str(data["version"]),
        curation_status=status,
        sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        experimental_code=str(data["experimental_code"]),
        abbreviations=tuple(a.lower() for a in _words(data["abbreviations"], "abbreviations")),
        attribution=attribution,
        attribution_token=attribution_token,
        hedges=re.compile(rf"\b(?:{_alternation(_words(data['hedges'], 'hedges'))})\b", re.IGNORECASE),
        negations=re.compile(rf"\b(?:{_alternation(_words(data['negations'], 'negations'))})\b", re.IGNORECASE),
        boundaries=re.compile("|".join(re.escape(b) for b in sorted(boundaries, key=lambda b: -len(b)))),
        connectives=re.compile(rf"^(?:(?:{_alternation(_words(data['connectives'], 'connectives'))})\b\s*,?\s*)+", re.IGNORECASE),
        leading_phrase=re.compile(str(data["leading_phrase"]), re.IGNORECASE),
        adverbs=_alternation(_words(data["adverbs"], "adverbs")),
        modals=_modal_alternation(_words(data["modals"], "modals"), _alternation(_words(data["adverbs"], "adverbs"))),
        forms=forms,
        verb3=_alternation(columns[0]),
        verb_base=_alternation(columns[1]),
        verb_participle=_alternation(columns[2]),
        verb_ing=_alternation(columns[3]),
        nouns=_alternation(_words(data["nouns"], "nouns")),
        blockers=_alternation([*columns[0], *columns[2], *columns[3], *_words(data["agent_blockers"], "agent_blockers")]),
        specific_nouns=_alternation([n for n in _words(data["nouns"], "nouns") if n not in set(_words(data["generic_nouns"], "generic_nouns"))]),
        exception_verbs=exception,
        direct_terms=direct,
        own_name_min_length=int(data["own_name_min_length"]),
        localisation=_patterns(data["localisation"], "localisation"),
        phenotype=_patterns(data["phenotype"], "phenotype"),
        membership=membership,
        membership_first=frozenset(first),
        subject_forms=tuple(data["subject_forms"]),
    )


def patterns_path() -> Path:
    return Path(str(resources.files("funsuite_bgc_np").joinpath("resources").joinpath("refhits").joinpath(PATTERNS_FILE)))


@cache
def load_patterns() -> Patterns:
    """The package's patterns file, compiled once."""
    return compile_patterns(patterns_path().read_text(encoding="utf-8"))


# --------------------------------------------------------------------------------------------------------------------
# Sentences and their evidence


@dataclass(frozen=True)
class Evidence:
    """The evidence tags of one comment: ``by_id`` maps a cited source (``PubMed:149131``, ``Ref.3``) to its codes, ``bare`` the
    codes the group gives with no cited source (``ECO:0000305``), ``ungrouped`` every other tag."""

    by_id: Mapping[str, frozenset[str]]
    bare: frozenset[str]
    other: frozenset[str]

    @property
    def codes(self) -> frozenset[str]:
        out = set(self.bare) | set(self.other)
        for codes in self.by_id.values():
            out |= codes
        return frozenset(out)


def parse_evidence(text: str) -> tuple[str, Evidence]:
    """The comment's text without its evidence groups, and the evidence of the groups. A tag is ``ECO:<code>`` or
    ``ECO:<code>|<source>:<id>``; a ``PubMed:`` or ``Ref.`` source is a cited id, another source (``HAMAP-Rule:``,
    ``UniProtKB:``, ``PROSITE-ProRule:``) is kept as an ungrouped code."""
    by_id: dict[str, set[str]] = {}
    bare: set[str] = set()
    other: set[str] = set()
    for group in _ECO_GROUP.findall(text):
        for part in group.split(","):
            code, _, source = part.strip().partition("|")
            if not code.startswith("ECO:"):
                continue
            source = source.strip()
            if source.startswith(("PubMed:", "Ref.")):
                by_id.setdefault(source, set()).add(code)
            elif source:
                other.add(code)
            else:
                bare.add(code)
    body = _ECO_GROUP.sub("", text).strip()
    return body, Evidence({k: frozenset(v) for k, v in by_id.items()}, frozenset(bare), frozenset(other))


def split_sentences(body: str, patterns: Patterns) -> list[str]:
    """The sentences of a comment text (whitespace normalized). A stop ends a sentence when a space and a capital letter, a
    digit or a bracket follow it and the word it ends is not one of the file's abbreviations."""
    text = " ".join(body.split())
    if not text:
        return []
    out: list[str] = []
    start = 0
    for match in re.finditer(r"(?<=[.!?])\s+(?=[A-Z0-9(])", text):
        previous = text[start : match.start()].split(" ")[-1].lower()
        if previous in patterns.abbreviations:
            continue
        out.append(text[start : match.start()].strip())
        start = match.end()
    out.append(text[start:].strip())
    return [s for s in out if s]


@dataclass(frozen=True)
class Attribution:
    """What a sentence cites inline: ids, "By similarity", "Probable"."""

    ids: tuple[str, ...] = ()
    by_similarity: bool = False
    probable: bool = False

    @property
    def cites(self) -> bool:
        return bool(self.ids) or self.by_similarity or self.probable


def read_attribution(sentence: str, patterns: Patterns) -> tuple[str, Attribution]:
    """The sentence without its attribution parentheses, and what they cite."""
    ids: list[str] = []
    similarity = probable = False
    for group in patterns.attribution.findall(sentence):
        for token in patterns.attribution_token.findall(group):
            if token.startswith(("PubMed:", "Ref.")):
                ids.append(token)
            elif token == "By similarity":
                similarity = True
            elif token == "Probable":
                probable = True
    text = " ".join(patterns.attribution.sub("", sentence).split())
    text = re.sub(r"\s+([.,;:])", r"\1", text)
    return text, Attribution(tuple(dict.fromkeys(ids)), similarity, probable)


def sentence_evidence(
    attribution: Attribution, evidence: Evidence, cited_elsewhere: frozenset[str], any_inline: bool
) -> tuple[frozenset[str], str, tuple[str, ...]]:
    """The evidence codes of one sentence, how they were found (rules 1 to 4 of the module's text) and the cited sources
    (``PubMed:149131``) whose evidence it is."""
    if attribution.ids:
        codes: set[str] = set()
        for cited in attribution.ids:
            codes |= evidence.by_id.get(cited, frozenset())
        if attribution.by_similarity:
            codes.add("ECO:0000250")
        if attribution.probable:
            codes.add("ECO:0000305")
        return frozenset(codes), BASIS_INLINE, tuple(i for i in attribution.ids if i in evidence.by_id)
    if attribution.by_similarity or attribution.probable:
        similar = attribution.by_similarity
        return frozenset({"ECO:0000250" if similar else "ECO:0000305"}), (BASIS_BY_SIMILARITY if similar else BASIS_PROBABLE), ()
    if not any_inline:
        return evidence.codes, BASIS_BLOCK, tuple(evidence.by_id)
    residual: set[str] = set(evidence.bare) | set(evidence.other)
    sources = tuple(i for i in evidence.by_id if i not in cited_elsewhere)
    for cited in sources:
        residual |= evidence.by_id[cited]
    return (frozenset(residual), BASIS_RESIDUAL, sources) if residual else (frozenset(), BASIS_UNATTRIBUTED, ())


# --------------------------------------------------------------------------------------------------------------------
# One sentence as a claim


_GENE_LIKE = re.compile(r"[0-9]|[a-z][A-Z]|_[A-Za-z0-9]")


def own_names(entry: Mapping[str, Sequence[str]], minimum: int) -> tuple[str, ...]:
    """The names a sentence of the entry may call the protein by, longest first: the names of its genes (``GN``: gene name,
    synonyms, ORF and locus names) and, of its recommended and alternative names (``DE``), a last word that reads as a gene
    name ("Cytochrome P450 monooxygenase gliC" gives gliC). A descriptive name ("FAD-dependent monooxygenase") is no name of
    one protein: any enzyme of its class would match it."""
    names: set[str] = set()
    gn = _ECO_GROUP.sub("", " ".join(entry.get("GN", [])))
    for match in re.finditer(r"(?:Name|Synonyms|ORFNames|OrderedLocusNames)=([^;]+)", gn):
        for name in match.group(1).split(","):
            names.add(name.strip())
    de = _ECO_GROUP.sub("", " ".join(entry.get("DE", [])))
    for match in re.finditer(r"(?:Full|Short)=([^;]+)", de):
        words = match.group(1).split()
        if words and _GENE_LIKE.search(words[-1]):
            names.add(words[-1].strip())
    return tuple(sorted((n for n in names if len(n) >= minimum), key=lambda n: (-len(n), n)))


@dataclass(frozen=True)
class Activity:
    """An activity pattern that matched: the subject form, the verb, its kind and where it stands in the sentence."""

    form: str
    verb: str
    kind: str
    start: int
    end: int


_NAME_FORMS = ("own_name", "passive_own", "own_nominal")


@cache
def _subject_regexes(patterns: Patterns, names: tuple[str, ...], form: str) -> tuple[re.Pattern[str], ...]:
    """The regexes of one subject form (compiled on first use: the forms that hold the entry's own names are compiled only for
    a sentence that names the protein)."""
    adv = rf"(?:(?:{patterns.adverbs})\s+)*"
    finite = rf"(?:(?P<v3>{patterns.verb3})|(?:{patterns.modals})\s+{adv}(?P<vb>{patterns.verb_base}))"
    flags = re.IGNORECASE
    noun = rf"(?:[A-Za-z0-9]{{1,3}}-)?(?P<noun>{patterns.nouns})"
    if form == "implicit":
        return (re.compile(rf"^{adv}{finite}\b", flags),)
    if form == "implicit_nominal":
        specific = rf"(?:[A-Za-z0-9]{{1,3}}-)?(?P<noun>{patterns.specific_nouns})"
        return (re.compile(rf"^{adv}(?:mediates|performs|carries out|accomplishes|achieves|executes)\s+(?:the\s+)?(?:[\w\-,]+\s+){{0,3}}?{specific}\b", flags),)
    if form == "class_that":
        return (re.compile(rf"^(?P<np>[A-Za-z][^.;:,]{{2,90}}?)\s+(?:that|which)\s+{adv}{finite}\b", flags),)
    if form == "it_enzyme":
        return (re.compile(rf"^(?:It|This (?:enzyme|protein)|The (?:enzyme|protein))\s+{adv}{finite}\b", flags),)
    if form == "has_activity":
        return (
            re.compile(
                rf"^{adv}(?:has|exhibits|displays|shows|possesses|retains|(?:{patterns.modals})\s+{adv}(?:have|exhibit|display|show|possess|retain))\b(?:[^.;:]{{0,80}}?\b(?:\w+ase|catalytic|enzymatic|[\w-]+-binding)\b[^.;:]{{0,30}}?\bactivit(?:y|ies)\b|(?:(?!\b(?:anti\w*|cytotox\w*|hemolyt\w*|haemolyt\w*|insectic\w*|mitogen\w*|toxic\w*|pathogen\w*|cytolytic)\b)[^.;:]){{0,40}}?\bactivit(?:y|ies)\s+(?:toward|towards|on|with)\b)",
                flags,
            ),
        )
    alternation = _alternation(names)
    if form == "own_name":
        # the subject may start a later clause ("MSH6 binds ATP, whereas MSH2 catalyzes it") and may be plural ("tdiC and tdiE
        # enzymes convert": a bare base form follows a name)
        start = r"(?:^|(?<=; )|(?<=: )|(?<=, but )|(?<=, whereas )|(?<=, while )|(?<= whereas ))"
        return (
            re.compile(
                rf"{start}(?:(?:The|This)\s+)?(?:[\w\-/]+\s+){{0,6}}?(?:{alternation})(?:\s+(?:enzymes?|proteins?|gene products?|homologs?|orthologs?))?\s+{adv}(?:{finite}|(?P<vb2>{patterns.verb_base}))\b",
                flags,
            ),
        )
    if form == "passive_own":
        return (
            re.compile(
                rf"\b(?P<vp>{patterns.verb_participle})\s+(?:[\w\-/()]+\s+){{0,4}}?{adv}by\s+(?:(?:the|this)\s+)?(?:[\w\-/()]+\s+){{0,6}}?(?:{alternation})\b",
                flags,
            ),
        )
    if form == "own_nominal":
        # "helB3-mediated oxidation of C-21", "oxidation of C17 by the cytochrome P450 monooxygenase psoD", "adaD performs the O-methylation":
        # a transformation noun whose agent, within one comma-free stretch, is one of the protein's own names
        return (
            re.compile(rf"\b(?:{alternation})-(?:mediated|catalyzed|catalysed|dependent|driven)\s+(?:[\w\-]+\s+){{0,2}}?{noun}\b", flags),
            re.compile(
                rf"\b{noun}\b(?:(?!\b(?:{patterns.blockers})\b)[^.;:,]){{0,100}}?\b(?:by|via|through)\s+(?:(?:the|this)\s+)?(?:[\w\-/()]+\s+){{0,6}}?(?:{alternation})\b",
                flags,
            ),
            re.compile(
                rf"^(?:(?:The|This)\s+)?(?:[\w\-/]+\s+){{0,6}}?(?:{alternation})\s+{adv}(?:performs|carries out|accomplishes|achieves|executes|mediates)\s+(?:the\s+)?(?:[\w\-,]+\s+){{0,4}}?{noun}\b",
                flags,
            ),
        )
    raise PatternsError(f"unknown subject form {form!r}")


#: A noun phrase that names a complex or a part of one is not the protein's class ("Component of the ... complex that ...").
_NOT_A_CLASS = re.compile(
    r"^(?:the|these|those|component|components|subunit|subunits|part|member|members|core|accessory|catalytic subunit|catalytic component|regulatory subunit)\b|"
    r"\b(?:of|in|for|to|from|by|within|during|at|on|via|between|among)\b",
    re.IGNORECASE,
)


def find_activity(sentence: str, names: tuple[str, ...], patterns: Patterns) -> Activity | None:
    """The first activity pattern of the sentence (a subject form of the file's, in its order) or ``None``."""
    lowered = sentence.lower()
    names_in_sentence = any(name.lower() in lowered for name in names)
    for form in patterns.subject_forms:
        if form in _NAME_FORMS and not names_in_sentence:
            continue
        for regex in _subject_regexes(patterns, names, form):
            match = regex.search(sentence)
            if match is None:
                continue
            if form == "class_that" and (_NOT_A_CLASS.search(match.group("np")) or len(match.group("np").split()) > 12):
                continue
            if form == "has_activity":
                return Activity(form, "has_activity", "catalysis", match.start(), match.end())
            if form in ("own_nominal", "implicit_nominal"):
                return Activity(form, match.group("noun").lower(), "catalysis", match.start("noun"), match.end("noun"))
            groups = match.groupdict()
            group = "vp" if form == "passive_own" else ("v3" if groups.get("v3") else ("vb" if groups.get("vb") else "vb2"))
            word = (match.group(group) or "").lower()
            _verb, kind = patterns.forms[word]
            return Activity(form, word, kind, match.start(group), match.end(group))
    return None


def _clause(sentence: str, start: int, end: int, patterns: Patterns) -> str:
    """The clause of the sentence that holds [start, end): up to the nearest boundary before and after."""
    left, right = 0, len(sentence)
    for match in patterns.boundaries.finditer(sentence):
        if match.end() <= start:
            left = match.end()
        elif match.start() >= end:
            right = match.start()
            break
    comma = sentence.find(",", end, right)
    if comma != -1:
        right = comma  # what follows the verb's own object is another statement
    return sentence[left:right]


def classify_sentence(sentence: str, names: tuple[str, ...], patterns: Patterns | None = None) -> tuple[str, str]:
    """``(category, pattern id)`` of a sentence without its attribution (rules 2 to 5 of the patterns file)."""
    patterns = patterns or load_patterns()
    if not sentence.strip():
        return OTHER, "empty"
    core = patterns.connectives.sub("", sentence, count=1) or sentence
    core = patterns.leading_phrase.sub("", core, count=1) or core
    core = patterns.connectives.sub("", core, count=1) or core
    activity = find_activity(core, names, patterns)
    # where the protein is and what a perturbation does decide the sentence; with an activity pattern in it only what stands in the
    # activity's own clause does ("Catalyzes X, which activates Y to affect virulence" is an activity)
    scope = sentence if activity is None else _clause(core, activity.start, activity.end, patterns)
    for pattern in patterns.localisation:
        if pattern.regex.search(scope):
            return LOCALISATION, pattern.id

    def membership(first: bool) -> tuple[str, str] | None:
        for pattern in patterns.membership:
            if (pattern.id in patterns.membership_first) is first and pattern.regex.search(sentence):
                if activity is not None and activity.verb in patterns.exception_verbs:
                    return None
                return PATHWAY_MEMBERSHIP, pattern.id
        return None

    # the opener of a cluster enzyme ("part of the gene cluster that mediates ...") is membership even where the cluster's
    # product is said to matter for virulence
    found = membership(True)
    if found:
        return found
    for pattern in patterns.phenotype:
        if pattern.regex.search(scope):
            return PHENOTYPE, pattern.id
    found = membership(False)
    if found:
        return found
    if activity is None:
        return OTHER, "no_activity_pattern"
    clause = _clause(core, activity.start, activity.end, patterns)
    pattern_id = f"{activity.form}:{activity.kind}"
    if patterns.negations.search(clause):
        return OTHER, f"negated:{pattern_id}"
    if activity.kind == "regulation" and not any(term.search(sentence) for term in patterns.direct_terms):
        return OTHER, f"regulation_without_direct_assay:{pattern_id}"
    return (ACTIVITY_HEDGED if patterns.hedges.search(clause) else ACTIVITY), pattern_id


# --------------------------------------------------------------------------------------------------------------------
# The claims of an entry


@dataclass(frozen=True)
class Claim:
    """One claim of a Swiss-Prot entry with its own evidence."""

    section: str
    text: str
    category: str
    pattern: str
    eco: tuple[str, ...]
    pubmed: tuple[str, ...]
    basis: str
    experimental: bool
    ec: tuple[str, ...] = ()
    rhea: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "section": self.section,
            "category": self.category,
            "pattern": self.pattern,
            "text": self.text if len(self.text) <= MAX_CLAIM_TEXT else self.text[: MAX_CLAIM_TEXT - 1].rstrip() + "…",
            "eco": list(self.eco),
            "pubmed": list(self.pubmed),
            "basis": self.basis,
        }
        if self.ec:
            out["ec"] = list(self.ec)
        if self.rhea:
            out["rhea"] = list(self.rhea)
        return out


def _pubmed_of(sources: Iterable[str], evidence: Evidence, code: str) -> tuple[str, ...]:
    """The PubMed ids (``Ref.N`` as written) among ``sources`` that the evidence gives ``code``."""
    return tuple(
        dict.fromkeys(i.partition(":")[2] if i.startswith("PubMed:") else i for i in sources if code in evidence.by_id.get(i, frozenset()))
    )


def function_claims(text: str, names: tuple[str, ...], patterns: Patterns) -> list[Claim]:
    """The claims of one FUNCTION comment: one per sentence."""
    body, evidence = parse_evidence(text)
    read = [read_attribution(sentence, patterns) for sentence in split_sentences(body, patterns)]
    any_inline = any(attribution.cites for _sentence, attribution in read)
    cited_elsewhere = frozenset(i for _s, a in read for i in a.ids)
    claims: list[Claim] = []
    for sentence, attribution in read:
        codes, basis, sources = sentence_evidence(attribution, evidence, cited_elsewhere, any_inline)
        category, pattern = classify_sentence(sentence, names, patterns)
        experimental = patterns.experimental_code in codes
        pubmed = _pubmed_of(sources, evidence, patterns.experimental_code) if experimental else ()
        claims.append(Claim(FUNCTION, sentence, category, pattern, tuple(sorted(codes)), pubmed, basis, experimental))
    return claims


_REACTION_SEGMENT = re.compile(r"(Reaction|PhysiologicalDirection)=")
_RHEA = re.compile(r"Rhea:(RHEA:\d+)")
_EVIDENCE_FIELD = re.compile(r"Evidence=\{([^}]*)\}")
_EC_FIELD = re.compile(r"EC=([0-9n.\-]+)")


def catalytic_claims(text: str, patterns: Patterns) -> list[Claim]:
    """The claim of one CATALYTIC ACTIVITY comment: its reaction, experimental when the reaction's own ``Evidence=`` has
    ``ECO:0000269``. A Rhea id counts only from a segment (the reaction or one of its physiological directions) that has
    that evidence itself."""
    starts = [m for m in _REACTION_SEGMENT.finditer(text)]
    if not starts or starts[0].group(1) != "Reaction":
        return []
    segments = [text[m.start() : (starts[i + 1].start() if i + 1 < len(starts) else len(text))] for i, m in enumerate(starts)]
    reaction = segments[0]
    name = re.split(r";\s*(?:Xref=|EC=|Evidence=)", reaction[len("Reaction=") :], maxsplit=1)[0].strip().rstrip(";").strip()
    ec = tuple(dict.fromkeys(_EC_FIELD.findall(reaction)))
    codes: set[str] = set()
    experimental_rhea: list[str] = []
    reaction_experimental = False
    experimental_ids: list[str] = []
    for index, segment in enumerate(segments):
        evidence = _EVIDENCE_FIELD.search(segment)
        _body, parsed = parse_evidence("{" + evidence.group(1) + "}" if evidence else "")
        segment_codes = parsed.codes
        if index == 0:
            codes = set(segment_codes)
            reaction_experimental = patterns.experimental_code in segment_codes
        if patterns.experimental_code in segment_codes:
            experimental_rhea += _RHEA.findall(segment)
            experimental_ids += [i.partition(":")[2] for i, c in parsed.by_id.items() if patterns.experimental_code in c and i.startswith("PubMed:")]
    basis = BASIS_EVIDENCE_LINE if codes else BASIS_NO_EVIDENCE
    return [
        Claim(
            CATALYTIC_ACTIVITY,
            name,
            ACTIVITY,
            "catalytic_activity_line",
            tuple(sorted(codes)),
            tuple(dict.fromkeys(experimental_ids)),
            basis,
            reaction_experimental,
            ec,
            tuple(dict.fromkeys(experimental_rhea)),
        )
    ]


def section_claim(section: str, text: str, patterns: Patterns) -> Claim:
    """A whole comment of a section that carries one category (PATHWAY, DISRUPTION PHENOTYPE, SUBCELLULAR LOCATION)."""
    body, evidence = parse_evidence(text)
    codes = evidence.codes
    pubmed = tuple(i.partition(":")[2] for i, c in evidence.by_id.items() if patterns.experimental_code in c and i.startswith("PubMed:"))
    return Claim(
        section,
        " ".join(body.split()),
        SECTION_CATEGORIES[section],
        f"section:{section.lower().replace(' ', '_')}",
        tuple(sorted(codes)),
        pubmed,
        BASIS_BLOCK if codes else BASIS_NO_EVIDENCE,
        patterns.experimental_code in codes,
    )


def comment_blocks(cc_lines: Sequence[str]) -> list[tuple[str, str]]:
    """``(topic, text)`` of every ``-!-`` comment of an entry (the copyright block left out)."""
    blocks: list[tuple[str, str]] = []
    for line in cc_lines:
        if line.startswith("-!- "):
            topic, _, text = line[4:].partition(":")
            blocks.append((topic.strip(), text.strip()))
        elif line.startswith("---") or line.startswith("Copyrighted") or line.startswith("Distributed"):
            continue
        elif blocks:
            topic, text = blocks[-1]
            blocks[-1] = (topic, f"{text} {line.strip()}".strip())
    return blocks


def claims_of_entry(entry: Mapping[str, Sequence[str]], patterns: Patterns | None = None) -> list[Claim]:
    """Every claim of a Swiss-Prot entry (``{line code: [line bodies]}``): its FUNCTION sentences, its CATALYTIC ACTIVITY
    reactions and its PATHWAY, DISRUPTION PHENOTYPE and SUBCELLULAR LOCATION comments."""
    patterns = patterns or load_patterns()
    names = own_names(entry, patterns.own_name_min_length)
    claims: list[Claim] = []
    for topic, text in comment_blocks(entry.get("CC", [])):
        if topic == FUNCTION:
            claims += function_claims(text, names, patterns)
        elif topic == CATALYTIC_ACTIVITY:
            claims += catalytic_claims(text, patterns)
        elif topic in SECTION_CATEGORIES:
            claims.append(section_claim(topic, text, patterns))
    return claims


_DESCRIPTION_EC = re.compile(r"EC=([0-9n.\-]+)(\s*\{[^}]*\})?")


@dataclass(frozen=True)
class EcEvidence:
    """The evidence of each EC number of an entry, read per EC (T490, comparison row A11). ``evidence`` maps every EC number
    the entry names (the description first, in the order it gives them, then those of its CATALYTIC ACTIVITY lines) to the
    ``ECO`` codes written on it, sorted, empty where the EC carries none. ``experimental`` lists the ECs whose codes hold the
    experimental one, in that order; ``description_experimental`` those among them whose description tag holds it."""

    evidence: Mapping[str, tuple[str, ...]]
    experimental: tuple[str, ...]
    description_experimental: tuple[str, ...]


def ec_evidence(entry: Mapping[str, Sequence[str]], claims: Sequence[Claim], patterns: Patterns | None = None) -> EcEvidence:
    """The EC numbers of a Swiss-Prot entry (``{line code: [line bodies]}``) with the evidence of each. The two places an EC
    number is written are read as UniProt writes them: ``EC=<ec> {ECO:...}`` in the description (``DE``), where the tag
    belongs to that EC alone, and the CATALYTIC ACTIVITY claims of ``claims`` (:func:`catalytic_claims`), whose EC number takes
    the codes of the reaction's own ``Evidence=``. An EC named in both has the union of the codes. This is not the entry's
    ``experimental`` flag (T445: an experimentally evidenced *activity*): an EC with ``ECO:0000269`` here is experimental for
    that EC alone, and the description's tag counts."""
    patterns = patterns or load_patterns()
    experimental_code = patterns.experimental_code
    codes: dict[str, set[str]] = {}
    from_description: set[str] = set()
    for match in _DESCRIPTION_EC.finditer(" ".join(entry.get("DE", []))):
        found = codes.setdefault(match.group(1), set())
        if match.group(2):
            tagged = parse_evidence(match.group(2))[1].codes
            found |= tagged
            if experimental_code in tagged:
                from_description.add(match.group(1))
    for claim in claims:
        if claim.section == CATALYTIC_ACTIVITY:
            for ec in claim.ec:
                codes.setdefault(ec, set()).update(claim.eco)
    evidence = {ec: tuple(sorted(found)) for ec, found in codes.items()}
    return EcEvidence(
        evidence,
        tuple(ec for ec, found in evidence.items() if experimental_code in found),
        tuple(ec for ec in evidence if ec in from_description),
    )


@dataclass(frozen=True)
class ClaimSummary:
    """What a reference keeps of its claims."""

    experimental: bool
    #: The categories that have an experimentally evidenced claim, in the order of :data:`CATEGORIES`.
    experimental_categories: tuple[str, ...]
    #: The experimentally evidenced activity claims (at most :data:`MAX_ACTIVITY_CLAIMS`), the ones that give E1.
    activity_claims: tuple[dict[str, Any], ...]
    activity_pubmed: tuple[str, ...]
    rhea_experimental: tuple[str, ...]
    counts: Mapping[str, Any] = field(default_factory=dict)


def summarize(claims: Sequence[Claim], patterns: Patterns | None = None) -> ClaimSummary:
    """The reference's flag and qualifiers from its claims: ``experimental`` is an experimentally evidenced ``activity``."""
    patterns = patterns or load_patterns()
    evidencing = [c for c in claims if c.category == ACTIVITY and c.experimental]
    categories = tuple(c for c in CATEGORIES if any(claim.category == c and claim.experimental for claim in claims))
    by_category: dict[str, int] = {}
    experimental_by_category: dict[str, int] = {}
    for claim in claims:
        by_category[claim.category] = by_category.get(claim.category, 0) + 1
        if claim.experimental:
            experimental_by_category[claim.category] = experimental_by_category.get(claim.category, 0) + 1
    pubmed = sorted({p for claim in evidencing for p in claim.pubmed if p.isdigit()}, key=int)
    pubmed += sorted({p for claim in evidencing for p in claim.pubmed if not p.isdigit()})
    rhea = tuple(dict.fromkeys(r for claim in claims if claim.section == CATALYTIC_ACTIVITY and claim.experimental for r in claim.rhea))
    return ClaimSummary(
        experimental=bool(evidencing),
        experimental_categories=categories,
        activity_claims=tuple(claim.as_dict() for claim in evidencing[:MAX_ACTIVITY_CLAIMS]),
        activity_pubmed=tuple(pubmed),
        rhea_experimental=rhea,
        counts={
            "patterns_version": patterns.version,
            "claims": len(claims),
            "by_category": dict(sorted(by_category.items())),
            "experimental_by_category": dict(sorted(experimental_by_category.items())),
        },
    )
