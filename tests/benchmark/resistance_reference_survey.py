"""The reference survey of the self-resistance error rate: which reference can say, for a gene the two-allele criterion flags, that the flag is wrong or right.

A maintainer module, never run by a pipeline; ``resistance_calibration.py survey`` is its command, and ``docs/benchmarks/resistance_calibration.md`` (section 7) is its report. It reads
the kept work directory of the eleven-genome measurement (read-only) and the installed reference databases, searches the candidate genes with DIAMOND against each, and counts, for
each reference, the genes it has an entry for and the verdicts it can return for them. It writes nothing under ``src/funsuite_bgc_np/resources/`` and no record: a count is not a
measurement of the error rate (the survey says which references could give one).

**The claim.** A flagged gene is a conserved single-copy gene with a second copy outside every BGC, and the output says it may protect the producer from the cluster's product.
There are three explanations of why a flagged gene sits in a cluster: protection (a resistant copy of the product's target, or a protective enzyme or pump), the cluster's own pathway
(the gene is a step of the product's biosynthesis: scaffold, tailoring, precursor supply) or neither (a bystander of the span). The claim is wrong when the explanation is the pathway
or neither. Every candidate is a conserved essential gene by construction, so a generic housekeeping function says nothing: a resistant target copy and a bystander have exactly that
function. What decides is what a reference says about the relation between the gene and the compound.

**The three verdicts** a reference can return for one gene (:data:`ERROR`, :data:`CONFIRMATION`, :data:`UNDETERMINED`):

* ERROR: the reference states, for this very gene, that its role in the cluster is not protection: a step of the compound's biosynthesis (:data:`PATHWAY`: MIBiG's curated
  function Scaffold biosynthesis, Tailoring or Precursor biosynthesis; a MITE entry; a Swiss-Prot entry that says the gene is part of a biosynthetic gene cluster and gives it a
  biosynthetic role), or a gene outside the extent of the cluster the reference curates (:data:`BYSTANDER`; only MIBiG could say it, and it needs the curated proteins searched against
  every proteome, which this survey does not do: it is "not measured", never zero).
* CONFIRMATION: the reference states, for this very gene, that it protects the producer from the cluster's compound or is that compound's target (MIBiG's Resistance/immunity; a
  Swiss-Prot entry whose function names self-resistance, immunity, or resistance in the context of a gene cluster; the primary literature of a documented pair that shows it by an
  experiment).
* UNDETERMINED: everything else. A generic function, a regulation or transport function, a cluster membership that gives no role, a reference that contradicts itself, an entry that is only
  a homologue. An undetermined gene is in no denominator.

**The entry of this very gene (a homologue never counts).** A reference sequence is the entry of a candidate when it belongs to the same species as the genome, the alignment has at least
:data:`SAME_GENE_IDENTITY` % identity and :data:`SAME_GENE_COVERAGE` % coverage of both sequences (the thresholds with which measurement 1 says a curated protein is present in an
assembly), and no other protein of the genome's proteome matches the candidate at those thresholds (a candidate with such a paralogue cannot be told from it, so it has no entry:
``ambiguous``). Anything else that aligns (E-value 1e-5, 50 % coverage of both) is a homologue and returns no verdict.

**The error rate a reference can bound** is ``errors / (errors + confirmations)`` over the genes it returns a verdict for, with a Wilson 95 % interval (:func:`rate_among_determined`).
It describes those genes only: a gene has a verdict because someone studied it, and only a documented positive can be confirmed, so the determined genes are not a sample of the flagged
ones.
"""

from __future__ import annotations

import re
import subprocess
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from funsuite_bgc_np.bgc_annotate import resistance_calibration as cal
from funsuite_bgc_np.bgc_annotate.virulence_calibration import wilson_interval

ERROR, CONFIRMATION, UNDETERMINED = "error", "confirmation", "undetermined"
PATHWAY, BYSTANDER = "pathway", "bystander"
VERDICTS: tuple[str, ...] = (ERROR, CONFIRMATION, UNDETERMINED)

#: The entry of this very gene (the thresholds of measurement 1's ``locus_found``), and what still counts as a homologue (the installed searches' own options).
SAME_GENE_IDENTITY = 95.0
SAME_GENE_COVERAGE = 90.0
HOMOLOGUE_EVALUE = 1e-5
HOMOLOGUE_COVERAGE = 50.0

#: The states of one gene in one reference.
ENTRY, AMBIGUOUS, HOMOLOGUE_ONLY, NONE = "entry", "ambiguous", "homologue_only", "none"

COLUMNS = "qseqid sseqid pident length qlen slen qstart qend sstart send evalue bitscore qcovhsp scovhsp".split()
SEARCH_OPTIONS: tuple[str, ...] = ("--sensitive", "--evalue", "1e-5", "--max-target-seqs", "25", "--max-hsps", "1", "--query-cover", "50", "--subject-cover", "50")
PARALOGUE_OPTIONS: tuple[str, ...] = ("--sensitive", "--id", str(SAME_GENE_IDENTITY), "--query-cover", str(SAME_GENE_COVERAGE), "--subject-cover", str(SAME_GENE_COVERAGE), "--max-target-seqs", "5", "--max-hsps", "1")
#: A DIAMOND call of 220 proteins against a database of a few tens of thousands lasts seconds; this is the limit a hang is cut at.
DIAMOND_TIMEOUT_S = 1800


@dataclass(frozen=True)
class Verdict:
    """What one reference says about one gene. ``subkind`` tells the kind of an error; ``experimental`` whether the evidence behind the verdict is experimental (``None``: the reference does not say)."""

    kind: str
    reason: str
    subkind: str | None = None
    experimental: bool | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------------- the entry of this very gene


def is_same_gene_hit(row: Mapping[str, Any]) -> bool:
    return float(row["pident"]) >= SAME_GENE_IDENTITY and float(row["qcovhsp"]) >= SAME_GENE_COVERAGE and float(row["scovhsp"]) >= SAME_GENE_COVERAGE


def is_homologue_hit(row: Mapping[str, Any]) -> bool:
    return float(row["evalue"]) <= HOMOLOGUE_EVALUE and float(row["qcovhsp"]) >= HOMOLOGUE_COVERAGE and float(row["scovhsp"]) >= HOMOLOGUE_COVERAGE


def binomial(name: str | None) -> str | None:
    """``genus species`` (lower case) of an organism name, ``None`` when it has no two words: the species of an entry that carries no taxon id."""
    words = re.findall(r"[A-Za-z][A-Za-z.\-]*", name or "")
    return " ".join(words[:2]).lower() if len(words) >= 2 else None


def same_species(
    entry_taxids: Iterable[Any],
    entry_organism: str | None,
    genome_species_taxid: int | None,
    genome_binomial: str | None,
    species_of: Callable[[int], int | None],
) -> bool:
    """Whether a reference entry belongs to the genome's species: by NCBI species taxid when the entry has a taxon id that resolves, else by the binomial of its organism name."""
    resolved = False
    for taxid in entry_taxids:
        if taxid in (None, ""):
            continue
        species = species_of(int(taxid))
        if species is None:
            continue
        resolved = True
        if genome_species_taxid is not None and species == genome_species_taxid:
            return True
    if resolved:
        return False
    name = binomial(entry_organism)
    return name is not None and genome_binomial is not None and name == genome_binomial


def entries_of(rows: Iterable[Mapping[str, Any]], species_ok: Callable[[str], bool], *, has_paralogue: bool) -> dict[str, Any]:
    """The state of ONE gene in one reference from the hits of its search: ``entry`` (at least one reference sequence that is this very gene), ``ambiguous`` (there would be one, but the
    genome holds a paralogue as close, so the entry cannot be told apart), ``homologue_only`` or ``none``. ``cross_species`` lists the entries that pass the thresholds but belong to
    another species (reported, never counted)."""
    same: list[str] = []
    cross: list[str] = []
    homologues = 0
    for row in sorted(rows, key=lambda r: -float(r["bitscore"])):
        if is_same_gene_hit(row):
            (same if species_ok(row["sseqid"]) else cross).append(row["sseqid"])
        elif is_homologue_hit(row):
            homologues += 1
    if same and has_paralogue:
        state = AMBIGUOUS
    elif same:
        state = ENTRY
    elif homologues or cross:
        state = HOMOLOGUE_ONLY
    else:
        state = NONE
    return {"state": state, "entries": same if state == ENTRY else [], "ambiguous_entries": same if state == AMBIGUOUS else [], "cross_species": cross, "homologues": homologues}


# --------------------------------------------------------------------------- the verdicts of each reference

#: Swiss-Prot's FUNCTION text, read as a statement about the relation between the gene and a compound (the installed table carries the text, the EC numbers, the gene names and the claim categories with
#: experimental evidence; it carries no keywords, no PATHWAY or MISCELLANEOUS comment and no locus tag). Every entry of a cluster repeats the cluster's narrative, so a sentence counts for a gene only when
#: it is about that gene: it names the entry's own gene symbol or names no gene symbol at all ("Does not play a role in the biosynthesis of MPA, but is involved in self resistance to MPA").
RESISTANCE_WORDS = re.compile(r"resistan|immunity|self[- ]protect", re.IGNORECASE)
SELF_PROTECTION = re.compile(r"self[- ]resistan|self[- ]protect|\bimmunity\b", re.IGNORECASE)
CLUSTER_WORDS = re.compile(r"gene cluster|biosynthetic cluster|\bBGC\b", re.IGNORECASE)
BIOSYNTHESIS_WORDS = re.compile(r"biosynthe", re.IGNORECASE)
#: A sentence that denies the gene a biosynthetic role ("unlikely to be involved in the biosynthesis", "does not play a role in the biosynthesis").
NOT_INVOLVED = re.compile(r"(?:\bnot\b|unlikely|neither)[^.;]{0,40}involved in[^.;]{0,40}biosynthe|does not (?:seem to be involved in|play a role in)", re.IGNORECASE)
REGULATOR_WORDS = re.compile(r"transcription(?:al)? (?:factor|regulator|activator|repressor)|pathway-specific (?:regulator|transcription)", re.IGNORECASE)
#: A hedge makes a sentence a hypothesis, not a statement.
HEDGE_WORDS = re.compile(r"possibl|probabl|\bmay\b|\bmight\b|\bcould\b|putative|potential|likely|suggest|hypothes", re.IGNORECASE)
#: A gene symbol as the cluster narratives write it (``inpE``, ``mpaF``, ``gliK``): three or four lower-case letters and a capital.
GENE_SYMBOL = re.compile(r"\b[a-z]{2,5}[A-Z][0-9]?\b")
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+(?=[A-Z(])")
#: The claim categories of the installed table (``experimental_claims``) that stand for an experiment on the statement behind an error.
EXPERIMENTAL_FOR_ERROR = frozenset({"pathway_membership", "activity"})


def own_symbols(entry: Mapping[str, Any]) -> set[str]:
    """The gene symbols of an entry (lower case): its gene names and the last word of its protein name when that is a symbol (``Esterase inpF``)."""
    symbols = {str(n).strip("'").lower() for n in (entry.get("source_details") or {}).get("gene_names") or []}
    last = (entry.get("name") or "").split()[-1:] or [""]
    if GENE_SYMBOL.fullmatch(last[0]):
        symbols.add(last[0].lower())
    return symbols


def statements_about_the_gene(text: str, symbols: set[str], pattern: re.Pattern[str]) -> list[str]:
    """The sentences of ``text`` that match ``pattern``, are not hedged and are about this gene (name its own symbol, or name no gene symbol)."""
    found = []
    for sentence in SENTENCE_BREAK.split(text):
        if not pattern.search(sentence) or HEDGE_WORDS.search(sentence):
            continue
        mentioned = {m.lower() for m in GENE_SYMBOL.findall(sentence)}
        if mentioned & symbols or not mentioned:
            found.append(sentence)
    return found


def merge_verdicts(verdicts: Sequence[Verdict]) -> Verdict:
    """The verdict of a gene that has several entries in one reference: a conflict (an error and a confirmation) is undetermined, and so is an empty list."""
    kinds = {v.kind for v in verdicts}
    if ERROR in kinds and CONFIRMATION in kinds:
        return Verdict(UNDETERMINED, "the entries contradict each other (one says pathway, one says protection)")
    for kind in (CONFIRMATION, ERROR):
        found = [v for v in verdicts if v.kind == kind]
        if found:
            best = next((v for v in found if v.experimental), found[0])
            return best
    return verdicts[0] if verdicts else Verdict(UNDETERMINED, "no entry")


def mibig_verdict(categories: Iterable[str]) -> Verdict:
    """MIBiG's curated gene function of one protein (its categories; an empty list when MIBiG curates none)."""
    found = {c for c in categories if c}
    if found & set(cal.BIOSYNTHETIC_CATEGORIES):
        if cal.RESISTANCE_CATEGORY in found:
            return Verdict(UNDETERMINED, "curated as both a biosynthetic function and Resistance/immunity")
        return Verdict(ERROR, "curated as " + ", ".join(sorted(found & set(cal.BIOSYNTHETIC_CATEGORIES))), PATHWAY, None)
    if cal.RESISTANCE_CATEGORY in found:
        return Verdict(CONFIRMATION, "curated as Resistance/immunity", None, None)
    if found:
        return Verdict(UNDETERMINED, "curated as " + ", ".join(sorted(found)) + " (neither a pathway step nor protection)")
    return Verdict(UNDETERMINED, "listed in a curated cluster, no function curated")


def mite_verdict(entry: Mapping[str, Any]) -> Verdict:
    """A MITE entry is a tailoring enzyme whose reaction was verified: the gene is a step of a biosynthetic pathway."""
    tailoring = sorted({t for reaction in entry.get("mite_reaction") or [] for t in reaction.get("tailoring") or []})
    return Verdict(ERROR, "MITE tailoring reaction" + (f" ({', '.join(tailoring)})" if tailoring else ""), PATHWAY, bool(entry.get("experimental")))


def swissprot_verdict(entry: Mapping[str, Any]) -> Verdict:
    """A Swiss-Prot entry of this very gene, read from its FUNCTION text, its EC numbers and the claim categories that carry experimental evidence (see the module's definitions).

    CONFIRMATION: an unhedged sentence about this gene names self-resistance, self-protection or immunity, or names resistance when the entry says the gene belongs to a gene cluster.
    ERROR (pathway): the entry says the gene is part of a biosynthetic gene cluster, the gene is an enzyme (it has an EC number), and no sentence denies it a biosynthetic role or makes it a
    regulator. Everything else is UNDETERMINED, with the reason."""
    text = entry.get("function") or ""
    experimental_claims = set(entry.get("experimental_claims") or [])
    if not text:
        return Verdict(UNDETERMINED, "no function text")
    symbols = own_symbols(entry)
    cluster = bool(CLUSTER_WORDS.search(text))
    protective = statements_about_the_gene(text, symbols, RESISTANCE_WORDS)
    if protective and (cluster or any(SELF_PROTECTION.search(sentence) for sentence in protective)):
        return Verdict(CONFIRMATION, "a sentence about this gene names resistance or immunity to the cluster's compound or self-protection", None, bool(experimental_claims))
    if cluster and BIOSYNTHESIS_WORDS.search(text):
        if NOT_INVOLVED.search(text):
            return Verdict(UNDETERMINED, "the function denies the gene a biosynthetic role")
        if REGULATOR_WORDS.search(text):
            return Verdict(UNDETERMINED, "the gene regulates the cluster (neither a pathway step nor protection)")
        if not entry.get("ec"):
            return Verdict(UNDETERMINED, "a member of a biosynthetic gene cluster that is no enzyme (a transporter or a protein of unknown role)")
        return Verdict(ERROR, "the function says the gene is an enzyme of a biosynthetic gene cluster", PATHWAY, bool(experimental_claims & EXPERIMENTAL_FOR_ERROR))
    if RESISTANCE_WORDS.search(text):
        return Verdict(UNDETERMINED, "the function names resistance, not about this gene or without a gene cluster (resistance to what is not the cluster's compound)")
    if BIOSYNTHESIS_WORDS.search(text) and not cluster:
        return Verdict(UNDETERMINED, "the function names a biosynthetic pathway but no gene cluster (a pathway of primary metabolism cannot be told from the cluster's own)")
    if cluster:
        return Verdict(UNDETERMINED, "the function names a gene cluster and gives the gene no biosynthetic role")
    return Verdict(UNDETERMINED, "a generic function (a resistant target copy and a bystander have the same one)")


def documented_pair_verdict(evidence_type: str | None) -> Verdict:
    """A documented pair, by how the literature shows it: an experiment is a confirmation, an inference from the cluster's content is a hypothesis."""
    if evidence_type == "experimental_self_resistance":
        return Verdict(CONFIRMATION, "documented: the gene was shown to confer resistance to the cluster's compound", None, True)
    return Verdict(UNDETERMINED, f"documented only as {evidence_type or 'an inference'}: a hypothesis, not evidence", None, False)


def chemistry_phenotypes(entry: Mapping[str, Any]) -> list[str]:
    """The chemistry-target phenotypes PHI-base records for a protein (resistance or sensitivity to a chemical; the installed table does not name the chemical)."""
    return sorted({i["phenotype"] for i in entry.get("interactions") or [] if str(i.get("phenotype") or "").startswith("chemistry target")})


# --------------------------------------------------------------------------- the counts


def rate_among_determined(errors: int, confirmations: int) -> dict[str, Any]:
    n = errors + confirmations
    low, high = wilson_interval(errors, n)
    return {"k": errors, "n": n, "rate": None if n == 0 else round(errors / n, 4), "wilson95": [round(low, 4), round(high, 4)]}


def tally(per_gene: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """The counts of one reference over a set of genes: ``per_gene`` rows are ``{"state": ..., "verdict": Verdict-as-dict | None}``."""
    states: Counter[str] = Counter()
    kinds: Counter[str] = Counter()
    subkinds: Counter[str] = Counter()
    experimental = 0
    genes = 0
    for row in per_gene:
        genes += 1
        states[row["state"]] += 1
        verdict = row.get("verdict")
        if row["state"] == ENTRY and verdict is not None:
            kinds[verdict["kind"]] += 1
            if verdict["kind"] == ERROR:
                subkinds[verdict.get("subkind") or "unspecified"] += 1
            if verdict["kind"] in (ERROR, CONFIRMATION) and verdict.get("experimental"):
                experimental += 1
    return {
        "genes": genes,
        "entries": states[ENTRY],
        "ambiguous": states[AMBIGUOUS],
        "homologue_only": states[HOMOLOGUE_ONLY],
        "no_hit": states[NONE],
        "error": kinds[ERROR],
        "error_pathway": subkinds[PATHWAY],
        "error_bystander": subkinds[BYSTANDER],
        "confirmation": kinds[CONFIRMATION],
        "undetermined": kinds[UNDETERMINED],
        "determined": kinds[ERROR] + kinds[CONFIRMATION],
        "determined_experimental": experimental,
        "error_rate_among_determined": rate_among_determined(kinds[ERROR], kinds[CONFIRMATION]),
    }


#: The verdicts each kind of reference is able to return AT ALL, decided from what the reference states (not from any count).
REFERENCES: Mapping[str, dict[str, Any]] = {
    "mibig": {"title": "MIBiG curated gene functions", "can_return": (ERROR, CONFIRMATION), "rule": "the entry's curated function categories of this very gene"},
    "swissprot_fungi": {"title": "Swiss-Prot Fungi reviewed entries", "can_return": (ERROR, CONFIRMATION), "rule": "the entry's FUNCTION text and its experimental claim categories"},
    "mite": {"title": "MITE verified tailoring reactions", "can_return": (ERROR,), "rule": "an entry of this very gene is a verified tailoring step"},
    "funbgcs": {"title": "FunBGCs fungal BGC proteins", "can_return": (), "rule": "membership of a characterised cluster and a curated name: no statement of role, and no name of its 6,425 proteins mentions resistance or immunity"},
    "phibase": {"title": "PHI-base pathogen-host interactions", "can_return": (), "rule": "a chemistry-target phenotype names no chemical in the installed table, so it cannot be tied to the cluster's compound"},
    "tcdb": {"title": "TCDB transporter families", "can_return": (), "rule": "a transporter family and substrates of the family, not a statement about this gene and a compound"},
    "documented_pairs": {"title": "Primary literature of the documented pairs", "can_return": (CONFIRMATION,), "rule": "a list of genes shown to give resistance: it holds no negative"},
    "external": {"title": "Bacterial resistance databases", "can_return": (), "rule": "no sequence of another kingdom is the entry of a fungal gene"},
    "orthogonal": {"title": "Orthogonal in-silico test (family and paralogue outside the cluster)", "can_return": (), "rule": "agreement of two rules of this pipeline, not truth"},
}


def reference_meta(name: str) -> dict[str, Any]:
    """The title, the verdicts it can return at all and the rule of a reference (``external:<label>`` is a bacterial resistance database given by path)."""
    if name.startswith("external:"):
        return {**REFERENCES["external"], "title": f"Bacterial resistance database {name.split(':', 1)[1]}"}
    return dict(REFERENCES[name])


def survey_table(genes: Mapping[str, Mapping[str, Any]], flagged: Iterable[str], references: Iterable[str]) -> dict[str, Any]:
    """The survey table: for each reference, the counts over every candidate (a gene row says ``"candidate": False`` when it is searched only because it is a flagged gene) and over the flagged genes.
    ``genes[key]["references"][name]`` is ``{"state": ..., "verdict": ... | None}``."""
    flagged_set = set(flagged)
    table: dict[str, Any] = {}
    for name in references:
        meta = reference_meta(name)
        rows = {key: gene["references"][name] for key, gene in genes.items() if name in gene.get("references", {})}
        table[name] = {
            "title": meta["title"],
            "rule": meta["rule"],
            "can_return": list(meta["can_return"]),
            "candidates": tally(row for key, row in rows.items() if genes[key].get("candidate", True)),
            "flagged": tally(row for key, row in rows.items() if key in flagged_set),
        }
    return table


# --------------------------------------------------------------------------- DIAMOND (the only tool the survey runs)


def _run(command: Sequence[str]) -> None:
    result = subprocess.run(list(command), capture_output=True, text=True, check=False, timeout=DIAMOND_TIMEOUT_S)
    if result.returncode != 0:
        raise SystemExit(f"{command[0]} {command[1]} failed: {result.stderr.strip()[-400:]}")


def makedb(binary: str, fasta: Path, db: Path) -> Path:
    _run([binary, "makedb", "--in", str(fasta), "--db", str(db), "--quiet"])
    return db


def search(binary: str, db: Path, query: Path, out: Path, scratch: Path, threads: int, options: Sequence[str]) -> dict[str, list[dict[str, Any]]]:
    """DIAMOND ``blastp`` of ``query`` against ``db`` (an installed ``.dmnd`` or one made in the scratch directory): the hit rows by query."""
    out.parent.mkdir(parents=True, exist_ok=True)
    temp = scratch / "diamond_tmp"
    temp.mkdir(parents=True, exist_ok=True)
    _run([binary, "blastp", "--db", str(db), "--query", str(query), "--out", str(out), "--outfmt", "6", *COLUMNS, *options, "--threads", str(threads), "--tmpdir", str(temp), "--quiet"])
    by_query: dict[str, list[dict[str, Any]]] = {}
    for line in out.read_text(encoding="utf-8").splitlines():
        row: dict[str, Any] = dict(zip(COLUMNS, line.split("\t"), strict=True))
        for key in ("pident", "evalue", "bitscore", "qcovhsp", "scovhsp"):
            row[key] = float(row[key])
        by_query.setdefault(row["qseqid"], []).append(row)
    return by_query


def read_refs_table(path: Path) -> dict[str, dict[str, Any]]:
    """An installed ``<name>.refs.tsv`` (key, tab, JSON)."""
    import json

    if not path.is_file():
        raise SystemExit(f"{path} is missing: run `funsuite setup` (the reference databases are installed there, never fetched by this script)")
    table: dict[str, dict[str, Any]] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            key, payload = line.rstrip("\n").split("\t", 1)
            table[key] = json.loads(payload)
    return table
