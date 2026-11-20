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

**A protein kinase is left out** (the user: a role of its own comes later): a gene that carries an InterProScan GO term at or under the
policy's kinase roots (``GO:0004672`` protein kinase activity) is not moved, whatever its other signs, and its summary says so. Where the
ontology is not handed to reconciliation (a run with no GO annotator, a unit test) the GO sign and the kinase check are **not assessed**
and the record says so: the other three signs still count.

**Cluster membership (P1)** reads, for a gene the enzyme rule moves, whether a confirmed E1 reference of Swiss-Prot Fungi states
*experimentally* that the protein is part of a biosynthetic gene cluster (its ``experimental_claims`` hold ``pathway_membership`` and its
``function`` text matches one of the policy's patterns); reconciliation then gives the gene ``tailoring`` when it lies inside a detected
cluster. The rows already say it: no database or rows version moves.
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
_GO_ID = re.compile(r"^GO:\d{7}$")
_CURRENT = "current"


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
class Membership:
    """P1's cluster-membership reading of a Swiss-Prot Fungi reference (``P1.cluster_membership``)."""

    database: str
    claims_qualifier: str
    claim: str
    text_qualifier: str
    patterns: tuple[re.Pattern[str], ...]
    pattern_sources: tuple[str, ...]
    role: str
    #: Whether P4 keeps this role at a BGC edge with a primary-metabolism KEGG ortholog (as it keeps a class's role): the data's ``p4_keeps_role``.
    p4_keeps_role: bool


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
class EnzymeCall:
    """What the enzyme rule found on one gene that would otherwise be ``unknown_conserved``."""

    signs: tuple[Sign, ...] = ()
    #: The GO terms (primary ids) at or under a kinase root the gene's InterProScan rows carry; one of them leaves the gene out of the rule.
    kinase_terms: tuple[str, ...] = ()
    kinase_rows: tuple[Any, ...] = ()
    #: Whether the GO sign (and the kinase check) could be read: the pinned ontology was handed over and InterProScan's rows were a source.
    go_assessed: bool = False
    #: P1's cluster-membership reference (set only for a gene the rule moves).
    membership: MembershipHit | None = None

    @property
    def moves(self) -> bool:
        return bool(self.signs) and not self.kinase_terms

    @property
    def left_out_as_kinase(self) -> bool:
        return bool(self.signs) and bool(self.kinase_terms)

    def sign_ids(self) -> tuple[str, ...]:
        return tuple(sign.id for sign in self.signs)

    def evidence_rows(self) -> tuple[Any, ...]:
        return tuple(row for sign in self.signs for row in sign.rows)

    def words(self) -> str:
        """The source of the role, in words: ``enzyme evidence with no role-giving class (P20): <signs>``."""
        return "enzyme evidence with no role-giving class (P20): " + "; ".join(sign.words for sign in self.signs)


# --------------------------------------------------------------------------- the policy


def parse_rule(
    p20: Any,
    p1_membership: Any,
    *,
    vocab: Any,
    go_hygiene: Mapping[str, Any],
) -> EnzymeRule:
    """The ``P20`` block and ``P1.cluster_membership`` of the policies, checked against the vocabulary (the annotators, the feature types and the
    roles exist) and each other (the GO sign reads the feature type ``go_hygiene`` reads; every GO id is well formed)."""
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

    if not isinstance(p1_membership, Mapping):
        raise EnzymeRoleError("P1 cluster_membership is a table (T825)")
    for key in ("database", "claims_qualifier", "claim", "text_qualifier"):
        if not isinstance(p1_membership.get(key), str) or not p1_membership[key]:
            raise EnzymeRoleError(f"P1 cluster_membership {key} is a non-empty string")
    if p1_membership.get("role") not in roles or p1_membership["role"] != outside["from_role"]:
        raise EnzymeRoleError("P1 cluster_membership gives the role that needs a cluster (P20 outside_cluster from_role)")
    if not isinstance(p1_membership.get("p4_keeps_role"), bool):
        raise EnzymeRoleError("P1 cluster_membership p4_keeps_role is true or false")
    sources = p1_membership.get("patterns")
    if not isinstance(sources, list) or not sources or not all(isinstance(text, str) and text for text in sources):
        raise EnzymeRoleError("P1 cluster_membership patterns is a list of regular expressions")
    try:
        patterns = tuple(re.compile(text, re.IGNORECASE) for text in sources)
    except re.error as exc:
        raise EnzymeRoleError(f"P1 cluster_membership pattern: {exc}") from exc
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
            p4_keeps_role=bool(p1_membership["p4_keeps_role"]),
        ),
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
) -> EnzymeCall:
    """The signs that ``rows`` (one protein's, as reconciliation reads them) is an enzyme, and the kinase check.

    ``ec`` are the accepted EC numbers (P17) and ``reaction_class`` the reaction class of the confirmed E1 reference that shows an activity
    (``None``: none), as reconciliation decided them; ``e1_rows`` the confirmed E1 references; ``ontology`` the pinned Gene Ontology, or
    ``None``; ``go_source_ran`` whether the annotator that carries InterPro2GO finished in this run."""
    signs: list[Sign] = []
    if ec:
        signs.append(Sign("A1", "an accepted EC number " + ", ".join(sorted(ec)) + " (P17)"))
    if reaction_class and e1_rows:
        shown = sorted(e1_rows, key=lambda row: (-(row.identity or 0.0), row.evidence_id))[0]
        signs.append(Sign("A2", f"the characterized reference {reference_name(shown)} with the reaction class {reaction_class}", (shown,)))
    kofam = sorted(
        (
            row
            for row in rows
            if row.annotator == rule.kofamscan_annotator
            and row.feature_type == rule.kofamscan_feature_type
            and _ec_list(row.qualifiers.get(rule.kofamscan_ec_qualifier))
        ),
        key=lambda row: row.evidence_id,
    )
    if kofam:
        signs.append(
            Sign(
                "A3",
                "KofamScan " + "; ".join(f"{row.feature_id} (EC {', '.join(_ec_list(row.qualifiers.get(rule.kofamscan_ec_qualifier)))})" for row in kofam[:3]),
                tuple(kofam),
            )
        )
    assessed = ontology is not None and go_source_ran
    kinase_terms: list[str] = []
    kinase_rows: list[Any] = []
    if assessed:
        clean = _clean_go_rows(rule, rows)
        kinase_roots = set(rule.kinase_roots)
        enzyme_terms: dict[str, Any] = {}
        generic = {rule.go_root, *rule.go_generic}
        for row, primary in clean:
            above = ontology.ancestors(primary)
            if primary in kinase_roots or kinase_roots & above:
                kinase_terms.append(primary)
                kinase_rows.append(row)
            if primary not in generic and rule.go_root in above:
                enzyme_terms.setdefault(primary, row)
        if enzyme_terms:
            names = sorted(enzyme_terms)
            signs.append(
                Sign(
                    "A4",
                    "InterPro2GO " + "; ".join(f"{term} ({_go_name(ontology, term)})" for term in names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else ""),
                    tuple(enzyme_terms[term] for term in names),
                )
            )
    call = EnzymeCall(
        signs=tuple(signs),
        kinase_terms=tuple(sorted(set(kinase_terms))),
        kinase_rows=tuple(kinase_rows),
        go_assessed=assessed,
    )
    if call.moves:
        hit = membership_hit(rule, e1_rows)
        if hit is not None:
            call = EnzymeCall(call.signs, call.kinase_terms, call.kinase_rows, call.go_assessed, hit)
    return call


def _ec_list(value: Any) -> list[str]:
    """The EC numbers a ``kegg_ko`` row's qualifier holds (a list of strings, or one string); empty for anything else."""
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value if isinstance(item, str) and item.strip()]
    return []


def membership_hit(rule: EnzymeRule, e1_rows: Sequence[Any]) -> MembershipHit | None:
    """The first confirmed E1 reference (best identity first) of the policy's database whose experimentally evidenced claims hold the membership
    claim and whose function text matches a pattern of P1's ``cluster_membership``; ``None`` when no reference does."""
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
                return MembershipHit(row, " ".join(found.group(0).split()))
    return None


@dataclass
class Tally:
    """The counts of the rule over a run, for ``metadata.reconciliation.enzyme_role``."""

    moved: int = 0
    by_sign: dict[str, int] = field(default_factory=dict)
    #: The final role of each gene the rule moved (the rule's, ``tailoring`` where P1's cluster membership placed it, ``housekeeping_likely`` where P4 took it at a BGC edge).
    by_final_role: dict[str, int] = field(default_factory=dict)
    left_out_as_kinase: int = 0
    tailoring_outside_cluster: int = 0

    def add(self, call: EnzymeCall, final_role: str) -> None:
        """Count one gene: ``final_role`` is the role it ended with."""
        if call.moves:
            self.moved += 1
            self.by_final_role[final_role] = self.by_final_role.get(final_role, 0) + 1
            for sign in call.sign_ids():
                self.by_sign[sign] = self.by_sign.get(sign, 0) + 1
        elif call.left_out_as_kinase:
            self.left_out_as_kinase += 1
