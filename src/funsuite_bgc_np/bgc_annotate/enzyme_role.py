"""BGC Annotate: the enzyme rule, policy P20, and the cluster-membership reading of P1 (T825; the user's decisions of 2026-11-20; spec
``docs/bgc_annotate.md`` §6.2 P20, rules BA-49 and BA-50 of ``docs/features_and_rules.md``).

Until this card a gene with evidence that it is an enzyme and no role-giving class was ``unknown_conserved``: 52 % of the genes of the
368 kept Starships and 43 % of the cluster genes of a *Fusarium* genome, many of them with an accepted EC number, a characterised
reference that shows an activity, a KofamScan ortholog that names an EC or an InterPro2GO catalytic-activity term. The module is pure:
it reads the rows of ONE protein, the EC numbers and the reaction class reconciliation decided and, for the GO sign, the pinned Gene
Ontology; it runs no tool, opens no file and writes nothing. The policies (``resources/annotation_policies.yaml`` P20 and
``P1.cluster_membership``) say which rows count and which terms are too generic to mean "an enzyme"; no number and no GO id is typed here.

**The enzyme rule (P20)** applies only to a gene that would otherwise end ``unknown_conserved`` (no role vote, no captain row, a level
below E5). It gives ``other_enzymatic`` when at least one sign holds:

* **A1** an accepted EC number (``GeneAnnotation.ec``, the consensus of P17);
* **A2** a confirmed E1 characterised reference with a reaction class (an activity the reference shows);
* **A3** a KofamScan ``kegg_ko`` row (a KO KofamScan assigned) whose definition names an EC;
* **A4** an InterProScan ``go_term`` row (InterPro2GO; never eggNOG-mapper's, which is a bulk orthology transfer) whose term is current in the
  pinned release, carries no over-propagation tag and lies below ``GO:0003824`` catalytic activity, less the terms the policy lists as too
  generic to say that a protein is an enzyme (``GO:0003824`` itself and the generic NTPase terms: a molecular switch or machine is no
  metabolic enzyme).

**A protein kinase is a signaling protein** (T826; until then it was left out): a gene that carries an InterProScan GO term at or under the
policy's kinase roots (``GO:0004672`` protein kinase activity) takes ``signaling``, whatever its other signs. Where the
ontology is not handed to reconciliation (a run with no GO annotator, a unit test) the GO sign and the kinase step are **not assessed**
and the record says so: the other signs still count.

**The fallbacks of T826 (the user's decisions of 2026-11-20; policy P20 ``fallbacks``)** sit in this module too, because they are the same decision: what a gene with no role vote is. The four steps run in this
order and the first that applies gives the role: **4a** a confirmed E1 reference or a KofamScan-assigned KO whose NAME is a transcription factor's gives ``regulation`` (it extends P12: a transcription-factor
call still decides when there is one); **4b** a gene that carries an InterProScan GO term at or under protein kinase activity gives ``signaling`` (this REPLACES T825's kinase exclusion); **4c** the enzyme rule
above (``other_enzymatic``, and P1's cluster membership); **4d** a gene with no enzyme sign that has a confirmed E1 reference, or a KofamScan-assigned KO whose definition is informative, gives
``other_cellular`` (a gene whose transport role P7 withheld is not moved: its summary already says why it has no role). A gene known only by a family or a domain name stays ``unknown_conserved``.

**Cluster membership (P1)** reads, for a gene the enzyme rule moves, whether a confirmed E1 reference of Swiss-Prot Fungi states
*experimentally* that the protein is part of a biosynthetic gene cluster (its ``experimental_claims`` hold ``pathway_membership`` and its
``function`` text matches one of the policy's patterns); reconciliation then gives the gene ``tailoring`` when it lies inside a detected
cluster. The rows already say it: no database or rows version moves. **A reference that denies it does not give it**: an entry that states membership and also says, of its own protein, that
it plays no role in the biosynthesis ("Does not play a role in the biosynthesis of MPA, but is involved in self resistance to MPA"), or that it does not seem to be involved in it
("Does not seem to play a role in oxopyrrolidines A and B biosynthesis"), gives rule B nothing (``P1.cluster_membership.denial``, :func:`read_membership`). The entry's protein is told
by the sentence's subject: none (Swiss-Prot's own-protein sentence) or one of the entry's gene symbols or its protein name; a plural verb ("anuD, anuI and anuJ seem not to be involved")
reads its whole subject, the list. Another protein's name, a subject nobody can tell and a wording that says the protein is not needed rather than not involved (not essential, not
required, dispensable) leave the membership as it was.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

#: The ``method`` of the rule (a FunSuite rule over rows other tools wrote, never an upstream tool's value).
METHOD = "funsuite-heuristic:enzyme-role"
#: The ids of the four signs, in the order a summary lists them.
SIGN_IDS = ("A1", "A2", "A3", "A4")
#: The ids of the four steps, in the order they apply (T826): the first that applies gives the role.
STEP_IDS = ("4a", "4b", "4c", "4d")
_GO_ID = re.compile(r"^GO:\d{7}$")
_CURRENT = "current"
_EC_IN_DEFINITION = re.compile(r"\s*\[EC:[^\]]*\]")
#: The roles a fallback may give: a gene with no role vote never takes a cluster role, transport, resistance, a Starship or a transposon role from a fallback.
FALLBACK_ROLES = frozenset({"regulation", "signaling", "other_enzymatic", "other_cellular"})
#: The review status a policy block of its own may carry: ``proposed`` (the default, unreviewed), ``reviewed`` (the maintainers went through the
#: list) or ``decided`` (a choice made for it). A status changes nothing a run computes, and every block's status is part of the reconciliation
#: version, so a report says which lists were reviewed when it was written.
POLICY_BLOCK_STATUSES = ("proposed", "reviewed", "decided")


class EnzymeRoleError(ValueError):
    """A policy block that breaks the rule's own checks (a resource error: the run stops, naming it)."""


@dataclass(frozen=True)
class GoReaders:
    """The qualifiers and tags ``go_hygiene`` of the policies names: how a stamped GO row says its status, its primary id and its tags."""

    feature_type: str
    status_qualifier: str
    primary_id_qualifier: str
    tags_qualifier: str
    excluded_tags: frozenset[str]


@dataclass(frozen=True)
class Denial:
    """P1's reading of a denial in the entry that states membership (``P1.cluster_membership.denial``): the entry says, of its own protein, that it plays no role in the biosynthesis."""

    patterns: tuple[re.Pattern[str], ...]
    pattern_sources: tuple[str, ...]
    #: Where the entry's own names are: the qualifier that holds the entry's details, the key of its gene names, the key of its entry name (the part before the underscore is a symbol) and the
    #: qualifier of its protein name.
    details_qualifier: str
    symbol_key: str
    entry_name_key: str
    name_qualifier: str
    #: The words that may open the clause of a sentence with no subject ("However, ...", "..., but does not ...").
    connectives: frozenset[str]
    status: str


@dataclass(frozen=True)
class Membership:
    """P1's cluster-membership reading of a Swiss-Prot Fungi reference (``P1.cluster_membership``)."""

    database: str
    claims_qualifier: str
    claim: str
    text_qualifier: str
    patterns: tuple[re.Pattern[str], ...]
    pattern_sources: tuple[str, ...]
    role: str
    #: The role of a gene that rule B would give ``role`` and that P4's own conditions would otherwise make ``housekeeping_likely`` (an edge gene with a corroborated primary-metabolism KEGG ortholog):
    #: ``other_enzymatic`` (T826, the user's decision of 2026-11-20: neither claim is right for a catabolic primary-metabolism enzyme), ``tailoring`` (T825: P4 keeps the cluster-membership role) or
    #: ``housekeeping_likely`` (P4 takes the role). A gene P4 does not move keeps ``role`` whatever this says.
    p4_collision_role: str
    p4_collision_status: str
    #: What an entry's denial of its own protein's role does to the membership it states.
    denial: Denial


@dataclass(frozen=True)
class NameRule:
    """A name test of the fallbacks: a gene's confirmed E1 reference or KofamScan-assigned KO is "named" when one of ``patterns`` matches and none of ``excluded`` does (policy data)."""

    patterns: tuple[re.Pattern[str], ...]
    excluded: tuple[re.Pattern[str], ...]

    def matches(self, name: str) -> bool:
        return any(p.search(name) for p in self.patterns) and not any(p.search(name) for p in self.excluded)


@dataclass(frozen=True)
class EnzymeRule:
    """P20, parsed."""

    rule_version: str
    role: str
    kofamscan_annotator: str
    kofamscan_feature_type: str
    kofamscan_ec_qualifier: str
    go_annotator: str
    go_root: str
    go_generic: tuple[str, ...]
    kinase_roots: tuple[str, ...]
    outside_from_role: str
    outside_to_role: str
    go: GoReaders
    membership: Membership
    #: 4a: the role a transcription-factor NAME gives (P12's role) and the name rule; the KofamScan qualifier that holds a KO's definition.
    tf_role: str
    tf_name: NameRule
    definition_qualifier: str
    #: 4b: the role a protein-kinase GO term gives.
    kinase_role: str
    #: 4d: the role a characterized reference or an informative KO gives, and the patterns of KO definitions that say nothing (beside the naming code's own list of uninformative names).
    cellular_role: str
    uninformative_definitions: tuple[re.Pattern[str], ...]
    #: 4a and 4d read an assigned KO only when it is the protein's best-scoring KofamScan hit: the qualifier that holds the rank of the hit and the highest rank that counts (T826).
    ko_rank_qualifier: str
    ko_rank_max: int

    def ids_to_check(self) -> tuple[str, ...]:
        """Every GO id the policy names: the ontology must hold each of them (:func:`ontology_problems`)."""
        return tuple(dict.fromkeys((self.go_root, *self.go_generic, *self.kinase_roots)))


@dataclass(frozen=True)
class Sign:
    """One sign that the gene is an enzyme: its id (``A1``..``A4``), the words that name it in the summary and the rows it rests on."""

    id: str
    words: str
    rows: tuple[Any, ...] = ()


@dataclass(frozen=True)
class MembershipHit:
    """The reference that states a cluster membership and the words of it that matched a pattern."""

    row: Any
    matched: str


@dataclass(frozen=True)
class MembershipDenied:
    """The reference that states a cluster membership and also says, of its own protein, that it plays no role in the biosynthesis: the words of each (the membership pattern's match, the denial's)."""

    row: Any
    matched: str
    denial: str


@dataclass(frozen=True)
class EnzymeCall:
    """What the fallbacks found on one gene that would otherwise be ``unknown_conserved``: the role they give (``None``: none applies), the step (``4a``..``4d``), the rows and the words."""

    role: str | None = None
    step: str | None = None
    #: The source of the role in words (the summary's "Role from ...").
    source: str = ""
    #: The evidence rows the decision rests on.
    rows: tuple[Any, ...] = ()
    #: Step 4c's signs (an enzyme).
    signs: tuple[Sign, ...] = ()
    #: The GO terms (primary ids) at or under a kinase root the gene's InterProScan rows carry (step 4b).
    kinase_terms: tuple[str, ...] = ()
    #: Whether the GO sign (and the kinase step) could be read: the pinned ontology was handed over and InterProScan's rows were a source.
    go_assessed: bool = False
    #: P1's cluster-membership reference (set only for a gene step 4c moves).
    membership: MembershipHit | None = None
    #: The reference that states a cluster membership and denies, of its own protein, a role in the biosynthesis (set only for a gene step 4c moves, and then ``membership`` is ``None``).
    denied: MembershipDenied | None = None

    @property
    def moves(self) -> bool:
        return self.role is not None

    def sign_ids(self) -> tuple[str, ...]:
        return tuple(sign.id for sign in self.signs)

    def evidence_rows(self) -> tuple[Any, ...]:
        return self.rows

    def words(self) -> str:
        """The source of the role, in words."""
        return self.source


# --------------------------------------------------------------------------- the policy


def _patterns(entry: Any, where: str) -> tuple[re.Pattern[str], ...]:
    if not isinstance(entry, list) or not all(isinstance(text, str) and text for text in entry):
        raise EnzymeRoleError(f"{where} is a list of regular expressions")
    try:
        return tuple(re.compile(text, re.IGNORECASE) for text in entry)
    except re.error as exc:
        raise EnzymeRoleError(f"{where}: {exc}") from exc


def _parse_denial(entry: Any) -> Denial:
    """``P1.cluster_membership.denial``, checked: a malformed block is refused with a message that names it."""
    if not isinstance(entry, Mapping):
        raise EnzymeRoleError("P1 cluster_membership denial is a table (patterns, the names that tell the entry's own protein, connectives, curation_status)")
    for key in ("details_qualifier", "symbol_key", "entry_name_key", "name_qualifier"):
        if not isinstance(entry.get(key), str) or not entry[key]:
            raise EnzymeRoleError(f"P1 cluster_membership denial {key} is a non-empty string")
    if entry.get("curation_status") not in POLICY_BLOCK_STATUSES:
        raise EnzymeRoleError(f"P1 cluster_membership denial states its curation_status ({', '.join(POLICY_BLOCK_STATUSES)})")
    connectives = entry.get("connectives")
    if not isinstance(connectives, list) or not all(isinstance(word, str) and word.strip() and word == word.strip() for word in connectives):
        raise EnzymeRoleError("P1 cluster_membership denial connectives is a list of words")
    sources = entry.get("patterns")
    patterns = _patterns(sources, "P1 cluster_membership denial patterns")
    if not patterns:
        raise EnzymeRoleError("P1 cluster_membership denial patterns lists at least one regular expression")
    if any(pattern.search("") or pattern.search(" ") for pattern in patterns):
        raise EnzymeRoleError("P1 cluster_membership denial patterns: a pattern that matches an empty text denies every entry")
    return Denial(
        patterns=patterns,
        pattern_sources=tuple(str(text) for text in sources),
        details_qualifier=str(entry["details_qualifier"]),
        symbol_key=str(entry["symbol_key"]),
        entry_name_key=str(entry["entry_name_key"]),
        name_qualifier=str(entry["name_qualifier"]),
        connectives=frozenset(word.lower() for word in connectives),
        status=str(entry["curation_status"]),
    )


def parse_rule(
    p20: Any,
    p1_membership: Any,
    *,
    vocab: Any,
    go_hygiene: Mapping[str, Any],
    p12_role: str | None = None,
) -> EnzymeRule:
    """The ``P20`` block and ``P1.cluster_membership`` of the policies, checked against the vocabulary (the annotators, the feature types and the
    roles exist) and each other (the GO sign reads the feature type ``go_hygiene`` reads; every GO id is well formed; step 4a gives P12's role)."""
    if not isinstance(p20, Mapping):
        raise EnzymeRoleError("P20 is a table")
    method = str(p20.get("method") or "")
    if method != METHOD:
        raise EnzymeRoleError(f"P20 method is {METHOD}, not {method!r}")
    version = p20.get("rule_version")
    if not isinstance(version, (int, str)) or isinstance(version, bool) or not str(version):
        raise EnzymeRoleError("P20 states its rule_version")
    roles = set(vocab.roles)
    role = p20.get("role")
    if role not in roles or role in ("unknown", "unknown_conserved", "housekeeping_likely", "starship_machinery"):
        raise EnzymeRoleError(f"P20 role is a biosynthesis-side role of the vocabulary, not {role!r}")
    signs = p20.get("signs")
    if not isinstance(signs, Mapping) or set(signs) != {"accepted_ec", "reference_reaction_class", "kofamscan_ec", "interpro_go"}:
        raise EnzymeRoleError("P20 signs are accepted_ec, reference_reaction_class, kofamscan_ec and interpro_go")
    for key, expected in (("accepted_ec", "A1"), ("reference_reaction_class", "A2"), ("kofamscan_ec", "A3"), ("interpro_go", "A4")):
        if signs[key].get("id") != expected:
            raise EnzymeRoleError(f"P20 sign {key} is {expected}")
    kofam = signs["kofamscan_ec"]
    interpro = signs["interpro_go"]
    for where, entry in (("kofamscan_ec", kofam), ("interpro_go", interpro)):
        if entry.get("annotator") not in vocab.annotators:
            raise EnzymeRoleError(f"P20 {where} annotator {entry.get('annotator')!r} is no annotator of the vocabulary")
        if entry.get("feature_type") not in vocab.feature_types:
            raise EnzymeRoleError(f"P20 {where} feature_type {entry.get('feature_type')!r} is no feature type of the vocabulary")
    if not isinstance(kofam.get("ec_qualifier"), str) or not kofam["ec_qualifier"]:
        raise EnzymeRoleError("P20 kofamscan_ec names the qualifier that holds the ECs of the KO's definition")
    if interpro["feature_type"] != go_hygiene["feature_type"]:
        raise EnzymeRoleError("P20 interpro_go reads the feature type go_hygiene reads")
    ids = [interpro.get("root"), *(interpro.get("generic_terms") or ()), *(p20.get("kinase_roots") or ())]
    if not all(isinstance(value, str) and _GO_ID.match(value) for value in ids):
        raise EnzymeRoleError("P20 root, generic_terms and kinase_roots are GO ids (GO:NNNNNNN)")
    if not interpro["generic_terms"] or not p20.get("kinase_roots"):
        raise EnzymeRoleError("P20 lists the generic terms and the kinase roots (the exclusions of the GO sign)")
    outside = p20.get("outside_cluster")
    if not isinstance(outside, Mapping) or outside.get("from_role") not in roles or outside.get("to_role") != role:
        raise EnzymeRoleError("P20 outside_cluster names the role that needs a cluster and the role it becomes, which is P20's role")

    # T826: the four steps of the fallbacks, as data
    fallbacks = p20.get("fallbacks")
    if not isinstance(fallbacks, Mapping) or list(fallbacks.get("order") or ()) != list(STEP_IDS):
        raise EnzymeRoleError(f"P20 fallbacks.order is {list(STEP_IDS)}: a transcription-factor name, a protein-kinase GO term, the enzyme signs, a cellular function")
    if fallbacks.get("curation_status") not in POLICY_BLOCK_STATUSES:
        raise EnzymeRoleError(f"P20 fallbacks states its curation_status ({', '.join(POLICY_BLOCK_STATUSES)}): the name patterns of steps 4a and 4d are a curated list")
    tf = fallbacks.get("transcription_factor_name")
    kinase = fallbacks.get("protein_kinase_go")
    cellular = fallbacks.get("cellular_function")
    for where, entry, step in (("transcription_factor_name", tf, "4a"), ("protein_kinase_go", kinase, "4b"), ("cellular_function", cellular, "4d")):
        if not isinstance(entry, Mapping) or entry.get("id") != step:
            raise EnzymeRoleError(f"P20 fallbacks.{where} is a table with the id {step}")
        if entry.get("role") not in roles or entry["role"] not in FALLBACK_ROLES:
            raise EnzymeRoleError(f"P20 fallbacks.{where} role is one of {sorted(FALLBACK_ROLES)}, not {entry.get('role')!r}")
    if p12_role is not None and tf["role"] != p12_role:
        raise EnzymeRoleError(f"P20 fallbacks.transcription_factor_name gives P12's role {p12_role}, not {tf['role']!r}: only a transcription factor gives regulation")
    if kinase["role"] != "signaling" or cellular["role"] != "other_cellular":
        raise EnzymeRoleError("P20 fallbacks: the protein-kinase step gives signaling and the cellular-function step other_cellular")
    if not isinstance(tf.get("definition_qualifier"), str) or not tf["definition_qualifier"]:
        raise EnzymeRoleError("P20 fallbacks.transcription_factor_name names the qualifier that holds a KO's definition")
    tf_rule = NameRule(_patterns(tf.get("patterns"), "P20 fallbacks.transcription_factor_name.patterns"), _patterns(tf.get("excluded", []), "P20 fallbacks.transcription_factor_name.excluded"))
    uninformative = _patterns(cellular.get("uninformative_definitions", []), "P20 fallbacks.cellular_function.uninformative_definitions")
    ko_rank = fallbacks.get("ko_rank")
    if (
        not isinstance(ko_rank, Mapping)
        or not isinstance(ko_rank.get("qualifier"), str)
        or not ko_rank["qualifier"]
        or not isinstance(ko_rank.get("max"), int)
        or isinstance(ko_rank.get("max"), bool)
        or ko_rank["max"] < 1
        or ko_rank.get("curation_status") not in POLICY_BLOCK_STATUSES
    ):
        raise EnzymeRoleError(
            "P20 fallbacks.ko_rank is {qualifier, max, curation_status}: the qualifier that holds the rank of a KofamScan hit, the highest rank at which an assigned KO gives a role "
            f"(steps 4a and 4d), {', '.join(POLICY_BLOCK_STATUSES)}"
        )

    if not isinstance(p1_membership, Mapping):
        raise EnzymeRoleError("P1 cluster_membership is a table")
    for key in ("database", "claims_qualifier", "claim", "text_qualifier"):
        if not isinstance(p1_membership.get(key), str) or not p1_membership[key]:
            raise EnzymeRoleError(f"P1 cluster_membership {key} is a non-empty string")
    if p1_membership.get("role") not in roles or p1_membership["role"] != outside["from_role"]:
        raise EnzymeRoleError("P1 cluster_membership gives the role that needs a cluster (P20 outside_cluster from_role)")
    collision = p1_membership.get("p4_collision")
    if not isinstance(collision, Mapping) or collision.get("role") not in (role, p1_membership["role"], "housekeeping_likely"):
        raise EnzymeRoleError(
            f"P1 cluster_membership p4_collision.role is {role} (neither claim is right), {p1_membership['role']} (P4 keeps the cluster-membership role) or housekeeping_likely (P4 takes the role)"
        )
    if collision.get("curation_status") not in POLICY_BLOCK_STATUSES:
        raise EnzymeRoleError(f"P1 cluster_membership p4_collision states its curation_status ({', '.join(POLICY_BLOCK_STATUSES)})")
    if p1_membership.get("curation_status") not in POLICY_BLOCK_STATUSES:
        raise EnzymeRoleError(f"P1 cluster_membership states its curation_status ({', '.join(POLICY_BLOCK_STATUSES)})")
    sources = p1_membership.get("patterns")
    if not isinstance(sources, list) or not sources or not all(isinstance(text, str) and text for text in sources):
        raise EnzymeRoleError("P1 cluster_membership patterns is a list of regular expressions")
    try:
        patterns = tuple(re.compile(text, re.IGNORECASE) for text in sources)
    except re.error as exc:
        raise EnzymeRoleError(f"P1 cluster_membership pattern: {exc}") from exc
    denial = _parse_denial(p1_membership.get("denial"))
    readers = GoReaders(
        feature_type=str(go_hygiene["feature_type"]),
        status_qualifier=str(go_hygiene["status_qualifier"]),
        primary_id_qualifier=str(go_hygiene["primary_id_qualifier"]),
        tags_qualifier=str(go_hygiene["tags_qualifier"]),
        excluded_tags=frozenset(go_hygiene["not_product_evidence_tags"]),
    )
    return EnzymeRule(
        rule_version=str(version),
        role=str(role),
        kofamscan_annotator=str(kofam["annotator"]),
        kofamscan_feature_type=str(kofam["feature_type"]),
        kofamscan_ec_qualifier=str(kofam["ec_qualifier"]),
        go_annotator=str(interpro["annotator"]),
        go_root=str(interpro["root"]),
        go_generic=tuple(str(term) for term in interpro["generic_terms"]),
        kinase_roots=tuple(str(term) for term in p20["kinase_roots"]),
        outside_from_role=str(outside["from_role"]),
        outside_to_role=str(outside["to_role"]),
        go=readers,
        membership=Membership(
            database=str(p1_membership["database"]),
            claims_qualifier=str(p1_membership["claims_qualifier"]),
            claim=str(p1_membership["claim"]),
            text_qualifier=str(p1_membership["text_qualifier"]),
            patterns=patterns,
            pattern_sources=tuple(str(text) for text in sources),
            role=str(p1_membership["role"]),
            p4_collision_role=str(collision["role"]),
            p4_collision_status=str(collision["curation_status"]),
            denial=denial,
        ),
        tf_role=str(tf["role"]),
        tf_name=tf_rule,
        definition_qualifier=str(tf["definition_qualifier"]),
        kinase_role=str(kinase["role"]),
        cellular_role=str(cellular["role"]),
        uninformative_definitions=uninformative,
        ko_rank_qualifier=str(ko_rank["qualifier"]),
        ko_rank_max=int(ko_rank["max"]),
    )


def ontology_problems(rule: EnzymeRule, ontology: Any) -> list[str]:
    """What the pinned ontology lacks of the GO ids the policy names (an id the release dropped or renamed is loud, never a silent miss)."""
    terms = ontology.terms
    return [f"{term} is not a term of the pinned Gene Ontology" for term in rule.ids_to_check() if term not in terms or terms[term].obsolete]


# --------------------------------------------------------------------------- one gene


def _clean_go_rows(rule: EnzymeRule, rows: Sequence[Any]) -> list[tuple[Any, str]]:
    """The InterProScan GO rows of the protein that the pinned release holds as current terms and that no over-propagation tag marks,
    each with its primary id; a row the runner did not stamp has no status and is left out (nothing is assumed)."""
    found: list[tuple[Any, str]] = []
    readers = rule.go
    for row in rows:
        if row.annotator != rule.go_annotator or row.feature_type != readers.feature_type:
            continue
        status = row.qualifiers.get(readers.status_qualifier)
        if not isinstance(status, str) or status != _CURRENT:
            continue
        tags = row.qualifiers.get(readers.tags_qualifier)
        if isinstance(tags, list) and any(tag in readers.excluded_tags for tag in tags):
            continue
        primary = row.qualifiers.get(readers.primary_id_qualifier)
        if isinstance(primary, str) and _GO_ID.match(primary):
            found.append((row, primary))
    return found


def _go_name(ontology: Any, term: str) -> str:
    known = ontology.terms.get(term)
    return known.name if known is not None and known.name else term


def _assigned_kos(rule: EnzymeRule, rows: Sequence[Any], *, ranked: bool = False) -> list[Any]:
    """The KofamScan rows of the protein whose KO KofamScan assigned (its score reaches the KO's own threshold: its ``kegg_ko`` rows; a hit below it is a ``kegg_ko_candidate`` row), by feature id.

    ``ranked`` keeps the rows that are also among the protein's best-scoring KofamScan hits (``rule.ko_rank_qualifier`` at most ``rule.ko_rank_max``; a row that records no rank is not kept: it
    is not known to be the best): what steps 4a and 4d read (T826), never the enzyme signs of step 4c (T825), which read every assigned KO."""

    def at_rank(row: Any) -> bool:
        rank = row.qualifiers.get(rule.ko_rank_qualifier)
        return isinstance(rank, int) and not isinstance(rank, bool) and rank <= rule.ko_rank_max

    return sorted(
        (
            row
            for row in rows
            if row.annotator == rule.kofamscan_annotator
            and row.feature_type == rule.kofamscan_feature_type
            and row.qualifiers.get("assigned") is not False
            and (at_rank(row) or not ranked)
        ),
        key=lambda row: row.feature_id,
    )


def _definition(rule: EnzymeRule, row: Any) -> str:
    """A KO's definition as KofamScan wrote it, its ``[EC:...]`` tail left off."""
    return _EC_IN_DEFINITION.sub("", str(row.qualifiers.get(rule.definition_qualifier) or row.feature_label or "")).strip()


def assess(
    rule: EnzymeRule,
    rows: Sequence[Any],
    *,
    ec: Sequence[str],
    reaction_class: str | None,
    e1_rows: Sequence[Any],
    reference_name: Callable[[Any], str],
    ontology: Any | None,
    go_source_ran: bool,
    informative: Callable[[str], bool] = lambda text: bool(text.strip()),
    transport_withheld: bool = False,
) -> EnzymeCall:
    """What the fallbacks give a gene that would otherwise be ``unknown_conserved`` (``rows`` are one protein's, as reconciliation reads them), in the order of P20's ``fallbacks``.

    ``ec`` are the accepted EC numbers (P17) and ``reaction_class`` the reaction class of the confirmed E1 reference that shows an activity (``None``: none), as reconciliation decided them;
    ``e1_rows`` the confirmed E1 references; ``ontology`` the pinned Gene Ontology, or ``None``; ``go_source_ran`` whether the annotator that carries InterPro2GO finished in this run;
    ``informative`` the naming code's test of an uninformative name; ``transport_withheld`` whether a transport vote of the gene was withheld by P7 (such a gene is not moved by step 4d)."""
    assessed = ontology is not None and go_source_ran
    kinase_terms: list[str] = []
    kinase_rows: list[Any] = []
    enzyme_terms: dict[str, Any] = {}
    if assessed:
        kinase_roots = set(rule.kinase_roots)
        generic = {rule.go_root, *rule.go_generic}
        for row, primary in _clean_go_rows(rule, rows):
            above = ontology.ancestors(primary)
            if primary in kinase_roots or kinase_roots & above:
                kinase_terms.append(primary)
                kinase_rows.append(row)
            if primary not in generic and rule.go_root in above:
                enzyme_terms.setdefault(primary, row)
    kinase = tuple(sorted(set(kinase_terms)))
    assigned = _assigned_kos(rule, rows)
    best_assigned = _assigned_kos(rule, rows, ranked=True)  # steps 4a and 4d: an assigned KO that is the protein's best-scoring KofamScan hit

    # 4a: a confirmed E1 reference or a KofamScan-assigned KO whose NAME is a transcription factor's
    for row in sorted(e1_rows, key=lambda r: (-(r.identity or 0.0), r.evidence_id)):
        name = reference_name(row)
        if rule.tf_name.matches(name):
            return EnzymeCall(rule.tf_role, "4a", f"the characterized reference {name}, which is named as a transcription factor (P12, P20 step 4a)", (row,), go_assessed=assessed)
    for row in best_assigned:
        definition = _definition(rule, row)
        if rule.tf_name.matches(definition):
            return EnzymeCall(rule.tf_role, "4a", f"the KofamScan ortholog {row.feature_id} ({definition}), which is named as a transcription factor (P12, P20 step 4a)", (row,), go_assessed=assessed)

    # 4b: an InterProScan GO term at or under protein kinase activity
    if kinase:
        names = ", ".join(f"{term} ({_go_name(ontology, term)})" for term in kinase[:3]) + (f" and {len(kinase) - 3} more" if len(kinase) > 3 else "")
        return EnzymeCall(rule.kinase_role, "4b", f"the InterPro2GO protein-kinase term {names} (P20 step 4b)", tuple(kinase_rows), kinase_terms=kinase, go_assessed=assessed)

    # 4c: the enzyme signs (T825)
    signs: list[Sign] = []
    if ec:
        signs.append(Sign("A1", "an accepted EC number " + ", ".join(sorted(ec)) + " (P17)"))
    if reaction_class and e1_rows:
        shown = sorted(e1_rows, key=lambda row: (-(row.identity or 0.0), row.evidence_id))[0]
        signs.append(Sign("A2", f"the characterized reference {reference_name(shown)} with the reaction class {reaction_class}", (shown,)))
    with_ec = [row for row in assigned if _ec_list(row.qualifiers.get(rule.kofamscan_ec_qualifier))]
    if with_ec:
        signs.append(
            Sign(
                "A3",
                "KofamScan " + "; ".join(f"{row.feature_id} (EC {', '.join(_ec_list(row.qualifiers.get(rule.kofamscan_ec_qualifier)))})" for row in with_ec[:3]),
                tuple(with_ec),
            )
        )
    if enzyme_terms:
        names = sorted(enzyme_terms)
        signs.append(
            Sign(
                "A4",
                "InterPro2GO " + "; ".join(f"{term} ({_go_name(ontology, term)})" for term in names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else ""),
                tuple(enzyme_terms[term] for term in names),
            )
        )
    if signs:
        hit, denied = read_membership(rule, e1_rows)
        return EnzymeCall(
            rule.role,
            "4c",
            "enzyme evidence with no role-giving class (P20): " + "; ".join(sign.words for sign in signs),
            tuple(row for sign in signs for row in sign.rows),
            signs=tuple(signs),
            go_assessed=assessed,
            membership=hit,
            denied=denied,
        )

    # 4d: a known function that is not an enzyme's
    if not transport_withheld:
        if e1_rows:
            best = sorted(e1_rows, key=lambda row: (-(row.identity or 0.0), row.evidence_id))[0]
            return EnzymeCall(
                rule.cellular_role, "4d", f"the characterized reference {reference_name(best)}, a confirmed E1 reference with no sign that the protein is an enzyme (P20 step 4d)", (best,), go_assessed=assessed
            )
        for row in best_assigned:
            definition = _definition(rule, row)
            if definition and informative(definition) and not any(p.search(definition) for p in rule.uninformative_definitions):
                return EnzymeCall(
                    rule.cellular_role,
                    "4d",
                    f"the KofamScan ortholog {row.feature_id} ({definition}), an assigned KEGG ortholog with an informative definition and no sign that the protein is an enzyme (P20 step 4d)",
                    (row,),
                    go_assessed=assessed,
                )
    return EnzymeCall(go_assessed=assessed)


def _ec_list(value: Any) -> list[str]:
    """The EC numbers a ``kegg_ko`` row's qualifier holds (a list of strings, or one string); empty for anything else."""
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value if isinstance(item, str) and item.strip()]
    return []


#: Swiss-Prot's sentences end with a full stop and the next one starts with a capital ("... (PubMed:21923907). Pks5 is ..."); an abbreviation with no space after its stop ("B.napus") does not end one.
_SENTENCE_END = re.compile(r"(?<=\.)\s+(?=[A-Z])")
#: The words before a denial's verb that can be its subject: what follows the last comma, semicolon or colon of the sentence.
_CLAUSE_BREAK = re.compile(r"[,;:]")
#: The subject of a plural verb is a list ("The remaining enzymes of the cluster, anuD, anuI and anuJ, seem not ..."): it runs from the last semicolon or colon of the sentence.
_LIST_BREAK = re.compile(r"[;:]")
#: The verbs a denial's pattern starts with that are plural: their subject is read whole, list and all.
_PLURAL_VERBS = frozenset({"do", "are", "were", "play", "seem"})
_WORD = re.compile(r"[\w'-]+")


def _own_names(denial: Denial, qualifiers: Mapping[str, Any]) -> tuple[frozenset[str], str]:
    """The symbols of the entry's own protein (its gene names and the part of its entry name before the underscore, lower case) and its protein name (lower case; empty when it has none)."""
    symbols: set[str] = set()
    details = qualifiers.get(denial.details_qualifier)
    if isinstance(details, Mapping):
        names = details.get(denial.symbol_key)
        for name in [names] if isinstance(names, str) else names if isinstance(names, (list, tuple)) else ():
            if isinstance(name, str) and name.strip():
                symbols.add(name.strip().lower())
        entry = details.get(denial.entry_name_key)
        if isinstance(entry, str) and entry.split("_", 1)[0].strip():
            symbols.add(entry.split("_", 1)[0].strip().lower())
    name = qualifiers.get(denial.name_qualifier)
    return frozenset(symbols), " ".join(name.lower().split()) if isinstance(name, str) else ""


def _subject_is_own(subject: str, denial: Denial, symbols: frozenset[str], protein_name: str, *, plural: bool = False) -> bool:
    """Whether the words before a denial's verb say that the sentence is about the entry's own protein: there are none (Swiss-Prot's sentence with no subject), or they hold one of its symbols as a
    word or its whole protein name. A subject that names other proteins only, or that cannot be told ("These monooxygenases"), is not. A sentence with nothing but connectives between its last comma and the
    verb is read as the entry's own; an entry of another protein that wrote "The protein RDO1, however, is not involved ..." would be read wrongly, which is why the entries a release excludes
    are read one by one and an integration test fails when that set changes. The subject of a plural verb (``plural``) is a list whose items commas separate ("FGM1, FGM2, FGM3 and FGM9
    seem not ..."; "anuD, anuI and anuJ, seem not ..."): it is read from the last semicolon or colon, and it is the entry's own when it names the entry's protein; it is never empty."""
    if plural:
        words = [word.lower() for word in _WORD.findall(_LIST_BREAK.split(subject)[-1])]
        return any(word in symbols for word in words) or bool(protein_name and protein_name in " ".join(words))
    clause = _CLAUSE_BREAK.split(subject)[-1]
    words = [word.lower() for word in _WORD.findall(clause)]
    while words and words[0] in denial.connectives:
        words.pop(0)
    if not words:
        return True
    return any(word in symbols for word in words) or bool(protein_name and protein_name in " ".join(words))


def own_denial(rule: EnzymeRule, row: Any) -> str | None:
    """The words of a denial about the entry's OWN protein in a reference's function text: a sentence that says, in one of the policy's patterns, that the protein plays no role in the
    biosynthesis (or does not seem to be involved in it), whose subject is none or the entry's own symbol or protein name. ``None`` when there is none (a denial about another protein of the
    pathway, a subject nobody can tell and a wording that says the protein is not needed -- not essential, not required, dispensable -- are not one)."""
    member = rule.membership
    text = row.qualifiers.get(member.text_qualifier)
    if not isinstance(text, str):
        return None
    symbols, protein_name = _own_names(member.denial, row.qualifiers)
    for sentence in _SENTENCE_END.split(text):
        for pattern in member.denial.patterns:
            for found in pattern.finditer(sentence):
                verb = found.group(0).split(maxsplit=1)[0].lower()
                if _subject_is_own(sentence[: found.start()], member.denial, symbols, protein_name, plural=verb in _PLURAL_VERBS):
                    return " ".join(found.group(0).split())
    return None


def read_membership(rule: EnzymeRule, e1_rows: Sequence[Any]) -> tuple[MembershipHit | None, MembershipDenied | None]:
    """The reference that decides P1's cluster membership: the first confirmed E1 reference (best identity first) of the policy's database whose experimentally evidenced claims hold the
    membership claim and whose function text matches a pattern of P1's ``cluster_membership``. It gives the membership (a :class:`MembershipHit`) unless its own text also denies, of its own
    protein, a role in the biosynthesis (a :class:`MembershipDenied`): then rule B does not apply, and no weaker reference is turned to. ``(None, None)`` when no reference states membership."""
    member = rule.membership
    for row in sorted(e1_rows, key=lambda r: (-(r.identity or 0.0), r.evidence_id)):
        if row.qualifiers.get("database") != member.database:
            continue
        claims = row.qualifiers.get(member.claims_qualifier)
        if not isinstance(claims, list) or member.claim not in claims:
            continue
        text = row.qualifiers.get(member.text_qualifier)
        if not isinstance(text, str):
            continue
        for pattern in member.patterns:
            found = pattern.search(text)
            if found:
                matched = " ".join(found.group(0).split())
                denial = own_denial(rule, row)
                if denial is not None:
                    return None, MembershipDenied(row, matched, denial)
                return MembershipHit(row, matched), None
    return None, None


@dataclass
class Tally:
    """The counts of the rule over a run, for ``metadata.reconciliation.enzyme_role``."""

    moved: int = 0
    by_step: dict[str, int] = field(default_factory=dict)
    by_sign: dict[str, int] = field(default_factory=dict)
    #: The final role of each gene a step moved (the step's, ``tailoring`` where P1's cluster membership placed it, ``housekeeping_likely`` where P4 took it at a BGC edge).
    by_final_role: dict[str, int] = field(default_factory=dict)
    tailoring_outside_cluster: int = 0
    #: Genes rule B placed (``tailoring``) that P4 would have made ``housekeeping_likely`` and that took ``p4_collision.role`` instead (T826).
    p4_collisions: int = 0

    def add(self, call: EnzymeCall, final_role: str) -> None:
        """Count one gene: ``final_role`` is the role it ended with."""
        if not call.moves:
            return
        self.moved += 1
        self.by_step[call.step or ""] = self.by_step.get(call.step or "", 0) + 1
        self.by_final_role[final_role] = self.by_final_role.get(final_role, 0) + 1
        for sign in call.sign_ids():
            self.by_sign[sign] = self.by_sign.get(sign, 0) + 1
