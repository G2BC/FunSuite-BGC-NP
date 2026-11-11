"""Propose the transcription-factor signatures the PI's list lacks (card T779, the user, 2026-11-11). A maintainer script:
nothing imports it, no run reads anything it writes and ``funsuite`` never runs it. It downloads nothing and asks no server.

Usage (from the repository root, with the funsuite package importable)::

    python src/funsuite_bgc_np/resources/tf/mine_tf_candidates.py \
        [--interproscan <InterProScan 6 install>] [--go-dir <the GO asset root>] [--batch <results folder>] \
        [--output src/funsuite_bgc_np/resources/tf/tf_candidates_proposed.tsv]

It reads, and never changes:

* the InterPro release of the installed InterProScan (``data/interpro/<release>/entries.json``: every entry and member
  signature with its name, type and the entry it is integrated in; ``goterms.ipr.json``: the GO terms of each InterPro entry,
  InterPro2GO) and the pinned Gene Ontology (``go-basic.obo``, ``funsuite setup --tools go``; ``--go-dir`` or
  ``FUNSUITE_GO_DIR``);
* the list as it stands (``tf_domains.tsv``) and the transposable-element families (``te_domains.tsv``), to leave out what
  the list already matches, and the user's decisions (``tf_candidate_decisions.tsv``);
* optionally a results folder of the Starbase batch (``<sample>/d_step2_bgc_annotate/interproscan/interproscan.json``, the
  kept InterProScan run, and ``bgc_annotate.json``, the role of each gene), to count the genes a candidate would move.

It writes ``tf_candidates_proposed.tsv``: **proposals the user decides on, nothing the annotator reads** (the loader of
``tf_domains.tsv`` never opens it; a test says so). Every row has ``curation_status`` ``proposed``. The same inputs give the
same bytes. The user's decisions on earlier proposals are in ``tf_candidate_decisions.tsv`` (also read by nothing else): an
``accepted`` candidate is in the list (the build stops if it is not), a ``rejected`` one is not proposed again and a ``deferred`` one
stays in the table with its ``decision`` until the whole-Starbase annotation shows whether it moves genes; a candidate with no
decision is a new proposal. Three tiers, from the best curated evidence to a keyword:

1. an InterPro entry InterPro2GO maps to GO:0003700, "DNA-binding transcription factor activity", or to a descendant of it;
2. an InterPro entry mapped both to DNA binding (GO:0003677 or a descendant) and to regulation of DNA-templated
   transcription (GO:0006355 or a descendant), when it is not tier 1;
   for tiers 1 and 2 the member signatures integrated in the entry (Pfam, SMART, PROSITE, CDD, PANTHER families, SUPERFAMILY,
   Gene3D ...) are rows of their own, with the entry as ``integrated_in``;
3. (with ``--batch`` only, and keyword-based) a member signature of CDD, PANTHER, SUPERFAMILY, Gene3D or SMART that no InterPro
   entry integrates, seen on a gene of the batch, whose name states a DNA-binding transcription-factor domain
   (:data:`TIER3_NAME`).

Left out: what the list already matches (an accession of the list, a ``match_accessions`` or ``integrated_in`` of a listed
entry, a signature integrated in such an entry). The proposed role, the flags and the ``te_check`` are FunSuite's own rules
(:func:`propose`, ``method`` ``funsuite-heuristic:tf-candidate-mining``), written to be read and overruled, not evidence.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from funsuite_bgc_np.bgc_annotate.tf import CONDITIONAL, DBD, TfListEntry, load_te_domains, load_tf_list
from funsuite_bgc_np.go_ontology import GoOntology, open_installed
from funsuite_bgc_np.interproscan import INTERPRO_DATA_VERSION, interproscan_dir

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "tf_candidates_proposed.tsv"
DECISIONS = HERE / "tf_candidate_decisions.tsv"
DECISION_COLUMNS: tuple[str, ...] = ("accession", "name", "decision", "group", "decided_on", "user_words", "reason")
ACCEPTED, REJECTED, DEFERRED = "accepted", "rejected", "deferred"
DECISION_VALUES = (ACCEPTED, REJECTED, DEFERRED)
METHOD = "funsuite-heuristic:tf-candidate-mining"
RULE_VERSION = "1"
NOT_TF = "not_tf"
PROPOSED = "proposed"

TF_ACTIVITY = "GO:0003700"  # DNA-binding transcription factor activity
DNA_BINDING = "GO:0003677"  # DNA binding
TRANSCRIPTION_REGULATION = "GO:0006355"  # regulation of DNA-templated transcription

#: The member databases of tier 3 (the ones whose signatures InterPro often leaves unintegrated).
TIER3_DATABASES = ("CDD", "PANTHER", "SUPERFAMILY", "CATH-Gene3D", "SMART")
#: Tier 3: a signature's name (its short name and description in InterPro's catalogue) states a DNA-binding transcription-factor
#: domain. A keyword, not a curated mapping: the rows say so (tier 3).
TIER3_NAME = re.compile(
    r"transcription(?:al)? (?:factor|regulator|activator|repressor)|\bDNA[- ]binding\b|zinc finger|zinc cluster|helix[- ]turn[- ]helix|"
    r"winged helix|\bbZIP\b|leucine zipper|homeo(?:box|domain)|\bMyb\b|\bGATA\b|forkhead|fork head|\bbHLH\b|helix-loop-helix|\bHMG\b|"
    r"\bZn\(?2\)?[- ]?C(?:ys)?6|\bC2H2\b|nuclear receptor|\bSTE\b|\bMADS\b|\bAP2\b|\bRFX\b|\bCBF\b|\bHSF\b|heat shock factor",
    re.IGNORECASE,
)
#: A DNA-binding domain of a transposable element or a host protein that binds one (they bind DNA and are not TFs; card T776
#: owns them): the list's flag ``te_confusable``.
TE_NAME = re.compile(
    r"transpos|CENP-B|centromere protein B|\bPsq\b|pipsqueak|\bIS\d|insertion sequence|integrase|\bmariner\b|\bpogo\b|piggyBac|"
    r"\bhAT\b|\bTc[1-5]\b|\bTnp|retrotranspos|reverse transcriptase|helitron|\bgypsy\b|\bTy[13]\b|\bTHAP\b|Hermes",
    re.IGNORECASE,
)
#: The list's other flags, as keyword rules on the name (``TF_FLAG_RULES``): their meaning is the README's column table.
BACTERIAL_NAME = re.compile(
    r"\b(?:LysR|TetR|AraC|MarR|GntR|LuxR|LacI|DeoR|IclR|MerR|Crp|Fnr|OmpR|ArsR|AsnC|Lrp|sigma[- ]?(?:54|70)|sigma factor|"
    r"two-component|response regulator|bacterial|prokaryotic|Fur\b|PadR|Rrf2|CopG|ribbon-helix-helix|TrpR|Cro/C1|LexA)",
    re.IGNORECASE,
)
RNA_NAME = re.compile(r"RNA[- ]binding|\bRRM\b|\bKH\b|RNA recognition", re.IGNORECASE)
SPLICING_NAME = re.compile(r"splic|\bSR protein", re.IGNORECASE)
CHROMATIN_NAME = re.compile(r"histone|chromatin|nucleosome|bromodomain|chromo ?domain|SWI/SNF|\bPHD\b|\bSET domain|methyltransferase", re.IGNORECASE)
BASAL_NAME = re.compile(r"TFII|\bTBP\b|TATA[- ]box[- ]binding|RNA polymerase|mediator|general transcription|Pol II|elongation", re.IGNORECASE)
SIGNALLING_NAME = re.compile(r"kinase|phosphatase|receptor|cyclic nucleotide|calcium|GTPase", re.IGNORECASE)
#: Pairs of a flag and the keyword rule that sets it.
TF_FLAG_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("bacterial_type", BACTERIAL_NAME),
    ("rna_binding", RNA_NAME),
    ("splicing", SPLICING_NAME),
    ("chromatin", CHROMATIN_NAME),
    ("basal_machinery", BASAL_NAME),
    ("signalling", SIGNALLING_NAME),
)
SUPERFAMILY_TYPE = "Homologous_superfamily"

CANDIDATE_COLUMNS: tuple[str, ...] = (
    "accession",
    "db",
    "kind",
    "name",
    "entry_type",
    "tier",
    "go_terms",
    "integrated_in",
    "batch_genes",
    "batch_genes_not_regulation",
    "roles_not_regulation",
    "genes_to_regulation_estimate",
    "genes_with_te_family",
    "co_listed_entries",
    "te_check",
    "proposed_role",
    "proposed_flags",
    "rationale",
    "decision",
    "decision_reason",
    "curation_status",
    "method",
    "rule_version",
    "interpro_release",
    "go_release",
    "batch",
)


@dataclass
class Candidate:
    """One proposed accession: where it came from and why, before the batch is counted."""

    accession: str
    db: str
    kind: str  # interpro_entry | member_signature
    name: str
    entry_type: str
    tier: int
    go_terms: tuple[tuple[str, str], ...] = ()
    integrated_in: str = ""
    #: The name of the entry a member signature is integrated in: the flag rules read it beside the signature's own name.
    context: str = ""
    context_type: str = ""
    te_check: str = ""
    role: str = ""
    flags: tuple[str, ...] = ()
    rationale: str = ""
    # the batch: the genes that carry it, and those among them that nothing in the list explains (``unknown_conserved`` and no
    # ``dbd`` entry of the list, the four signatures added by the card included): the genes it would move to ``regulation``
    genes: set[tuple[str, str]] = field(default_factory=set)
    movable: set[tuple[str, str]] = field(default_factory=set)
    #: the genes among ``genes`` that also carry a transposable-element Pfam family of ``te_domains.tsv`` (the list discounts a
    #: ``te_confusable`` DBD beside one)
    te_genes: set[tuple[str, str]] = field(default_factory=set)
    co_listed: Counter = field(default_factory=Counter)


# --------------------------------------------------------------------------------------------------------------------
# The list, the GO terms and the catalogue


def already_matched(tf_list: Sequence[TfListEntry]) -> frozenset[str]:
    """What the list already matches: the accessions of its entries, what they match through and the InterPro entry a listed
    family is integrated in. A signature integrated in one of these is matched too (``read_run`` matches the match's entry)."""
    matched: set[str] = set()
    for entry in tf_list:
        matched.add(entry.accession)
        matched.update(entry.match_accessions)
        if entry.integrated_in:
            matched.add(entry.integrated_in)
    return frozenset(matched)


def go_terms_below(ontology: GoOntology, go_ids: Iterable[str]) -> dict[str, tuple[str, str]]:
    """The current primary GO terms among ``go_ids`` (an alt id resolved; an obsolete or unknown id dropped), with their names."""
    out: dict[str, tuple[str, str]] = {}
    for go_id in go_ids:
        check = ontology.check(go_id)
        if check.primary_id and check.kind in ("current", "do_not_annotate"):
            out[check.primary_id] = (check.primary_id, check.name or "")
    return out


def is_or_below(ontology: GoOntology, term: str, root: str) -> bool:
    return term == root or root in ontology.ancestors(term)


def tier_of(ontology: GoOntology, terms: Iterable[str]) -> tuple[int, tuple[str, ...]]:
    """The tier of an InterPro entry from its GO terms (0: none) and the terms that put it there. Tier 1: a term at or below
    GO:0003700. Tier 2: a term at or below GO:0003677 and one at or below GO:0006355."""
    terms = list(terms)
    tf = tuple(sorted(t for t in terms if is_or_below(ontology, t, TF_ACTIVITY)))
    if tf:
        return 1, tf
    binding = tuple(sorted(t for t in terms if is_or_below(ontology, t, DNA_BINDING)))
    regulation = tuple(sorted(t for t in terms if is_or_below(ontology, t, TRANSCRIPTION_REGULATION)))
    if binding and regulation:
        return 2, tuple(sorted({*binding, *regulation}))
    return 0, ()


def te_check(accession: str, name: str, te_domains: frozenset[str], members: Iterable[str] = ()) -> str:
    """``te_domains`` when the accession (or a Pfam member of the entry) is a transposable-element family of ``te_domains.tsv``,
    ``name`` when its name states a transposase, CENP-B, Psq, IS-element or integrase DNA-binding domain, else empty."""
    if accession in te_domains or any(member in te_domains for member in members):
        return "te_domains"
    return "name" if TE_NAME.search(name) else ""


def propose(candidate: Candidate) -> Candidate:
    """The proposed role, the flags and the rationale of a candidate, by FunSuite's keyword rules (``method``
    ``funsuite-heuristic:tf-candidate-mining``): a proposal to read and overrule, not a finding.

    * a transposable-element DNA-binding domain (``te_check``) is ``not_tf`` unless GO maps it to DNA-binding transcription factor
      activity (tier 1), when it is ``dbd`` with the flag ``te_confusable``, as the list treats the Psq domain;
    * tier 1 is ``dbd``, but ``conditional`` (flag ``superfamily_suspected``) for an InterPro homologous superfamily;
    * tier 2 (DNA binding and regulation of transcription, no transcription-factor activity) is ``conditional``;
    * tier 3 (a keyword) is ``conditional``, ``dbd`` when the name also says a transcription factor;
    * the flags ``bacterial_type``, ``rna_binding``, ``splicing``, ``chromatin``, ``basal_machinery`` and ``signalling`` are the
      list's, set by :data:`TF_FLAG_RULES` on the name; a bacterial-type, RNA-binding, splicing, chromatin or basal-machinery
      name never keeps ``dbd``.
    """
    text = f"{candidate.name} {candidate.context}"
    flags = [flag for flag, rule in TF_FLAG_RULES if rule.search(text)]
    reasons = [f"tier {candidate.tier}"]
    superfamily = SUPERFAMILY_TYPE in (candidate.entry_type, candidate.context_type)
    if superfamily:
        flags.append("superfamily_suspected")
    if candidate.te_check:
        flags.append("te_confusable")
    if candidate.tier == 1:
        role = DBD
        reasons.append("InterPro2GO maps it to DNA-binding transcription factor activity (GO:0003700 or a descendant)")
    elif candidate.tier == 2:
        role = CONDITIONAL
        reasons.append("InterPro2GO maps it to DNA binding and to regulation of transcription, not to transcription factor activity")
    else:
        role = DBD if re.search(r"transcription(?:al)? factor", candidate.name, re.IGNORECASE) else CONDITIONAL
        reasons.append("keyword on the name of an unintegrated signature (no curated mapping)")
    if superfamily and role == DBD:
        role = CONDITIONAL
        reasons.append("a homologous superfamily is conditional by default (the list keeps five as dbd by decision)")
    if candidate.te_check and not (candidate.tier == 1 and role == DBD):
        role = NOT_TF
        reasons.append("binds DNA as a transposable-element or centromere protein domain (card T776)")
    elif candidate.te_check:
        reasons.append("a transposable-element name beside a transcription-factor mapping: discounted beside a TE family, as the list does Psq")
    if role == DBD and {"bacterial_type", "rna_binding", "splicing", "chromatin", "basal_machinery"} & set(flags):
        role = CONDITIONAL
        reasons.append("its name says " + ", ".join(sorted({"bacterial_type", "rna_binding", "splicing", "chromatin", "basal_machinery"} & set(flags))))
    candidate.role = role
    candidate.flags = tuple(dict.fromkeys(flags))
    candidate.rationale = "; ".join(reasons)
    return candidate


def mine_catalogue(
    entries: Mapping[str, Mapping],
    ipr_go: Mapping[str, Sequence[str]],
    ontology: GoOntology,
    tf_list: Sequence[TfListEntry],
    te_domains: frozenset[str],
) -> dict[str, Candidate]:
    """Tiers 1 and 2: the InterPro entries (and their member signatures) the curated GO mapping puts at or near DNA-binding
    transcription factor activity, less what the list already matches."""
    matched = already_matched(tf_list)
    members: dict[str, list[str]] = {}
    for accession, record in entries.items():
        if record.get("integrated"):
            members.setdefault(record["integrated"], []).append(accession)
    out: dict[str, Candidate] = {}
    for ipr in sorted(ipr_go):
        record = entries.get(ipr)
        if record is None or record.get("database") != "InterPro" or ipr in matched:
            continue
        terms = go_terms_below(ontology, ipr_go[ipr])
        tier, why = tier_of(ontology, terms)
        if not tier:
            continue
        name = record.get("description") or record.get("name") or ""
        entry_members = sorted(members.get(ipr, ()))
        go = tuple(terms[t] for t in why if t in terms)
        out[ipr] = propose(
            Candidate(
                ipr,
                "InterPro",
                "interpro_entry",
                name,
                record.get("type") or "",
                tier,
                go,
                te_check=te_check(ipr, name, te_domains, entry_members),
            )
        )
        for accession in entry_members:
            member = entries[accession]
            if accession in matched or ":SF" in accession:  # InterProScan writes a PANTHER match's accession as the family
                continue
            member_name = member.get("description") or member.get("name") or ""
            out[accession] = propose(
                Candidate(
                    accession,
                    member.get("database") or "",
                    "member_signature",
                    member_name,
                    member.get("type") or "",
                    tier,
                    go,
                    integrated_in=ipr,
                    context=name,
                    context_type=record.get("type") or "",
                    te_check=te_check(accession, f"{member_name} {name}", te_domains),
                )
            )
    return out


def tier3_candidate(accession: str, record: Mapping) -> Candidate | None:
    name = f"{record.get('name') or ''} {record.get('description') or ''}".strip()
    if record.get("database") not in TIER3_DATABASES or record.get("integrated") or not TIER3_NAME.search(name):
        return None
    return propose(Candidate(accession, record["database"], "member_signature", name, record.get("type") or "", 3))


# --------------------------------------------------------------------------------------------------------------------
# The user's decisions


def load_decisions(path: Path = DECISIONS) -> dict[str, dict[str, str]]:
    """``tf_candidate_decisions.tsv`` by accession: ``accepted`` (it is in the list), ``rejected`` (not proposed again) or
    ``deferred`` (kept in the table, marked). A missing file is no decision."""
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != DECISION_COLUMNS:
            raise SystemExit(f"{path} does not have the columns {', '.join(DECISION_COLUMNS)}")
        rows = list(reader)
    out: dict[str, dict[str, str]] = {}
    for row in rows:
        if row["decision"] not in DECISION_VALUES:
            raise SystemExit(f"{path}: {row['accession']} has the decision {row['decision']!r}, not one of {DECISION_VALUES}")
        if row["accession"] in out:
            raise SystemExit(f"{path}: {row['accession']} is decided twice")
        out[row["accession"]] = row
    return out


def accepted_but_unlisted(decisions: Mapping[str, Mapping[str, str]], tf_list: Sequence[TfListEntry], entries: Mapping[str, Mapping]) -> list[str]:
    """The accessions decided ``accepted`` that the list does not match: itself, or the InterPro entry it is integrated in. An
    accepted candidate the list lacks means the decision was not applied (``build_tf_resources.py``'s ``SIGNATURE_ADDITIONS``)."""
    matched = already_matched(tf_list)
    return sorted(
        accession
        for accession, row in decisions.items()
        if row["decision"] == ACCEPTED and accession not in matched and (entries.get(accession) or {}).get("integrated") not in matched
    )


# --------------------------------------------------------------------------------------------------------------------
# The batch


@dataclass
class BatchGenes:
    """What the batch holds per gene: the signatures and entries InterProScan matched, and the role BGC Annotate gave."""

    signatures: dict[tuple[str, str], set[str]] = field(default_factory=dict)
    entries: dict[tuple[str, str], set[str]] = field(default_factory=dict)
    roles: dict[tuple[str, str], str] = field(default_factory=dict)
    samples: int = 0

    def genes(self) -> list[tuple[str, str]]:
        return sorted(self.signatures)


def read_batch(root: Path, say=lambda message: None) -> BatchGenes:
    """The kept InterProScan runs and roles of a results folder (layout 2; read only): for each gene (sample, locus tag), the
    signature accessions and InterPro entries of its matches and its role."""
    batch = BatchGenes()
    for sample_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        run = sample_dir / "d_step2_bgc_annotate" / "interproscan" / "interproscan.json"
        report = sample_dir / "d_step2_bgc_annotate" / "bgc_annotate.json"
        if not run.is_file() or not report.is_file():
            continue
        sample = sample_dir.name
        roles = {gene["locus_tag"]: gene.get("role") or "" for gene in json.loads(report.read_text(encoding="utf-8")).get("genes") or []}
        for result in json.loads(run.read_text(encoding="utf-8")).get("results") or []:
            signatures, ipr = set(), set()
            for match in result.get("matches") or []:
                signature = match.get("signature") or {}
                if signature.get("accession"):
                    signatures.add(str(signature["accession"]))
                entry = (signature.get("entry") or {}).get("accession")
                if entry:
                    ipr.add(str(entry))
            for xref in result.get("xref") or []:
                key = (sample, str(xref.get("id")))
                batch.signatures[key] = signatures
                batch.entries[key] = ipr
                batch.roles[key] = roles.get(key[1], "")
        batch.samples += 1
        say(f"{sample}: {len(batch.signatures)} genes so far")
    return batch


def count_batch(
    candidates: Mapping[str, Candidate],
    batch: BatchGenes,
    tf_list: Sequence[TfListEntry],
    te_domains: frozenset[str] = frozenset(),
) -> None:
    """Fill each candidate's genes, the genes it would move, those that carry a transposable-element family and its co-occurrence
    with the list's entries."""
    index: dict[str, list[str]] = {}
    for entry in tf_list:
        for accession in entry.match_accessions:
            index.setdefault(accession, []).append(entry.accession)
    listed_dbd = {entry.accession for entry in tf_list if entry.tf_role == DBD}
    by_signature: dict[str, list[Candidate]] = {}
    by_entry: dict[str, list[Candidate]] = {}
    for candidate in candidates.values():
        (by_entry if candidate.kind == "interpro_entry" else by_signature).setdefault(candidate.accession, []).append(candidate)
    for gene in batch.genes():
        signatures, entries = batch.signatures[gene], batch.entries[gene]
        listed = {listed for accession in (*signatures, *entries) for listed in index.get(accession, ())}
        movable = batch.roles.get(gene) == "unknown_conserved" and not listed & listed_dbd
        hits = [*(c for a in signatures for c in by_signature.get(a, ())), *(c for a in entries for c in by_entry.get(a, ()))]
        for candidate in hits:
            candidate.genes.add(gene)
            candidate.co_listed.update(listed)
            if movable:
                candidate.movable.add(gene)
            if signatures & te_domains:
                candidate.te_genes.add(gene)


def discover_tier3(
    entries: Mapping[str, Mapping], batch: BatchGenes, tf_list: Sequence[TfListEntry], known: Mapping[str, Candidate]
) -> dict[str, Candidate]:
    matched = already_matched(tf_list)
    seen = sorted({accession for signatures in batch.signatures.values() for accession in signatures})
    out: dict[str, Candidate] = {}
    for accession in seen:
        record = entries.get(accession)
        if record is None or accession in matched or accession in known or record.get("integrated") in matched:
            continue
        candidate = tier3_candidate(accession, record)
        if candidate is not None:
            out[accession] = candidate
    return out


# --------------------------------------------------------------------------------------------------------------------
# The table and the summary


def roles_not_regulation(candidate: Candidate, batch: BatchGenes) -> Counter:
    return Counter(batch.roles.get(gene) or "none" for gene in candidate.genes if batch.roles.get(gene) != "regulation")


def table_rows(
    candidates: Mapping[str, Candidate],
    batch: BatchGenes | None,
    interpro_release: str,
    go_release: str,
    batch_name: str,
    min_batch_genes: int = 1,
    decisions: Mapping[str, Mapping[str, str]] | None = None,
) -> list[dict[str, str]]:
    """The table: the candidates (with ``batch``: those a gene carries) less the ``rejected`` ones; a ``deferred`` one keeps its
    ``decision`` and the reason, a candidate with no decision has both empty (a new proposal)."""
    decisions = decisions or {}
    rows = []
    for candidate in candidates.values():
        if batch is not None and len(candidate.genes) < min_batch_genes:
            continue
        decision = decisions.get(candidate.accession) or {}
        if decision.get("decision") == REJECTED:
            continue
        counts = roles_not_regulation(candidate, batch) if batch is not None else Counter()
        rows.append(
            {
                "accession": candidate.accession,
                "db": candidate.db,
                "kind": candidate.kind,
                "name": candidate.name,
                "entry_type": candidate.entry_type,
                "tier": str(candidate.tier),
                "go_terms": "; ".join(f"{go_id} {name}" for go_id, name in candidate.go_terms),
                "integrated_in": candidate.integrated_in,
                "batch_genes": str(len(candidate.genes)) if batch is not None else "",
                "batch_genes_not_regulation": str(sum(counts.values())) if batch is not None else "",
                "roles_not_regulation": "; ".join(f"{role}:{n}" for role, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))),
                "genes_to_regulation_estimate": str(len(candidate.movable)) if batch is not None else "",
                "genes_with_te_family": str(len(candidate.te_genes)) if batch is not None else "",
                "co_listed_entries": "; ".join(f"{a}:{n}" for a, n in sorted(candidate.co_listed.items(), key=lambda kv: (-kv[1], kv[0]))[:3]),
                "te_check": candidate.te_check,
                "proposed_role": candidate.role,
                "proposed_flags": ";".join(candidate.flags),
                "rationale": candidate.rationale,
                "decision": decision.get("decision", ""),
                "decision_reason": f"group {decision['group']}: {decision['reason']}" if decision else "",
                "curation_status": PROPOSED,
                "method": METHOD,
                "rule_version": RULE_VERSION,
                "interpro_release": interpro_release,
                "go_release": go_release,
                "batch": batch_name,
            }
        )
    rows.sort(
        key=lambda r: (
            -int(r["genes_to_regulation_estimate"] or 0),
            -int(r["batch_genes_not_regulation"] or 0),
            -int(r["batch_genes"] or 0),
            int(r["tier"]),
            r["kind"] != "interpro_entry",
            r["accession"],
        )
    )
    return rows


def summary(
    candidates: Mapping[str, Candidate],
    batch: BatchGenes | None,
    rows: Sequence[Mapping[str, str]],
    decisions: Mapping[str, Mapping[str, str]] | None = None,
) -> dict:
    """The counts the card quotes: per tier, with and without batch genes, and the genes that would move to ``regulation`` if every
    ``dbd`` candidate were accepted (with and without the TE-confusable ones)."""
    kept = {row["accession"] for row in rows}
    out: dict = {
        "candidates_all": Counter(f"tier{c.tier}_{c.kind}" for c in candidates.values()),
        "candidates_in_table": Counter(f"tier{c.tier}_{c.kind}" for c in candidates.values() if c.accession in kept),
        "proposed_roles_in_table": Counter(c.role for c in candidates.values() if c.accession in kept),
        "decisions_in_table": Counter(row["decision"] or "undecided" for row in rows),
        "rejected_left_out": sum(1 for c in candidates.values() if (decisions or {}).get(c.accession, {}).get("decision") == REJECTED and (batch is None or c.genes)),
    }
    if batch is not None:
        def moved(accepted: Iterable[Candidate]) -> int:
            return len({g for c in accepted for g in c.movable})

        dbd = [c for c in candidates.values() if c.accession in kept and c.role == DBD]
        out["batch"] = {"samples": batch.samples, "genes": len(batch.signatures)}
        out["genes_to_regulation_if_every_dbd_candidate_is_accepted"] = {
            "all_dbd": moved(dbd),
            "every_candidate_of_the_table_as_dbd": moved([c for c in candidates.values() if c.accession in kept]),
            "without_te_confusable": moved([c for c in dbd if "te_confusable" not in c.flags]),
            "without_genes_that_carry_a_te_family": len({g for c in dbd for g in c.movable - c.te_genes}),
            "without_te_confusable_and_non_dbd_flags": moved(
                [c for c in dbd if not {"te_confusable", "bacterial_type", "rna_binding", "splicing", "chromatin", "basal_machinery", "signalling"} & set(c.flags)]
            ),
            "tier1_dbd": moved([c for c in dbd if c.tier == 1]),
            "tier3_dbd": moved([c for c in dbd if c.tier == 3]),
        }
    return {key: dict(value) if isinstance(value, Counter) else value for key, value in out.items()}


def write_table(path: Path, rows: Iterable[Mapping[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, CANDIDATE_COLUMNS, delimiter="\t", lineterminator="\n", extrasaction="raise")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--interproscan", type=Path, default=None, help="the InterProScan 6 install (default: the managed one)")
    parser.add_argument("--go-dir", type=Path, default=None, help="the GO asset root holding go-basic.obo (default: FUNSUITE_GO_DIR or third_party/go)")
    parser.add_argument("--batch", type=Path, default=None, help="a results folder of the Starbase batch (read only); without it tier 3 is empty and no gene is counted")
    parser.add_argument("--min-batch-genes", type=int, default=1, help="with --batch, keep the candidates carried by at least this many genes")
    parser.add_argument("--decisions", type=Path, default=DECISIONS, help="the user's decisions on earlier proposals (default: tf_candidate_decisions.tsv)")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args(argv)

    install = args.interproscan or interproscan_dir()
    data = install / "data" / "interpro" / INTERPRO_DATA_VERSION
    entries = json.loads((data / "entries.json").read_text(encoding="utf-8"))
    ipr_go = json.loads((data / "goterms.ipr.json").read_text(encoding="utf-8"))
    ontology = GoOntology.from_files(args.go_dir) if args.go_dir else open_installed()
    tf_list = load_tf_list()
    decisions = load_decisions(args.decisions)
    if unlisted := accepted_but_unlisted(decisions, tf_list, entries):
        raise SystemExit(f"{args.decisions} accepts {', '.join(unlisted)}, which tf_domains.tsv does not match: add them to SIGNATURE_ADDITIONS of build_tf_resources.py")
    candidates = mine_catalogue(entries, ipr_go, ontology, tf_list, load_te_domains())
    batch = None
    if args.batch is not None:
        batch = read_batch(args.batch, lambda message: print(message, file=sys.stderr))
        candidates.update(discover_tier3(entries, batch, tf_list, candidates))
        count_batch(candidates, batch, tf_list, load_te_domains())
    rows = table_rows(
        candidates, batch, INTERPRO_DATA_VERSION, ontology.release or ontology.data_version, args.batch.parent.name if args.batch else "", args.min_batch_genes, decisions
    )
    write_table(args.output, rows)
    print(json.dumps(summary(candidates, batch, rows, decisions), indent=1, sort_keys=True))
    print(f"{args.output.name}: {len(rows)} candidates", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
