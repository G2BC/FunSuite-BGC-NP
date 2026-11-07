"""Gene Prediction's family-domain choice and the uncurated starfish-family domains (T570, board decisions 65 and 67, T568 S3 and S7, ``docs/gene_prediction.md`` §5a).

starfish's six gene families (YR/captain, DUF3723, FRE, MYB, NLR, PLP) should be well predicted, and a domain of one of them found where no gene model exists is registered at
its location, never made a gene (T568 S4: "don't do it"; S7: no pseudogene is called). Three parts, in the order Gene Prediction runs them.

**Family loci** (:func:`build_family_loci`). The union of starfish's family loci (T569: ``StarfishFamiliesResult.loci``) and the Pfam 38.2 hits of starfish's families (T567:
``PfamScanResult.hits`` whose family is in ``pfam_starfish_families.tsv``), merged **per strand** when they overlap or lie within ``pfam.merge_gap_bp`` (1,000 bp, measured in T568)
of each other. Each locus carries its families. A locus is *covered* when a kept model overlaps it on its strand (the one rule of "empty": ``starfish_captain_link.min_overlap_bp``) and
*empty* otherwise.

**The family-domain choice** (:func:`run_family_choice`, ``funsuite-heuristic:family-domain-choice``). A *site* is a kept model that overlaps a family locus, or a group of candidates
in an empty one. Its candidates are the **gate-passing** models that compete there: the five predictors' (the models the consensus dropped included), the host models (T565), the
related-species projections (T566) and the **repaired projections** (:mod:`.repair`: miniprot alignments of starfish's family reference proteins and of the evidence proteins already
aligned at the locus, extended in frame to a start and a stop codon). A candidate that would take bases from a kept model other than the one it competes with is left out (it is
another gene's). The **domain coverage** of a candidate is the share of the family's HMM its protein covers (the union of the included domains' HMM ranges over the model's length),
for the best of the family's HMMs (starfish's own profile file, and the Pfam entries of the family), by ``hmmsearch --max`` semantics (no heuristic filter) at a **fixed Z and domZ**, so
that two proteins' coverages compare (as truth v3's YR scorer did). The rule (T568 S3 as decided):

1. keep the candidates within ``coverage_tolerance`` (0.05) of the best coverage;
2. **a host model wins** among them: it is chosen unless its coverage is more than the tolerance below the best, and it is then flagged ``host_model_conflict`` (``domain_incomplete``);
   a host model the curation already outweighed by protein evidence (T565 ``host_model_conflict``) does not take part;
3. else the structure **most predictors share**, then predictors before projections (a related species' before a repaired projection), then the higher coverage, the longer CDS and the lower start.

No candidate carries any of the family's domains: the site keeps what the combination chose (there is nothing to choose by). In an empty locus a candidate becomes a gene only when
its coverage reaches ``min_adopt_coverage`` (0.50: provisional); **a gene is never made from a domain hit**.

**Uncurated domains** (:func:`register_uncurated`, board decision 67: per locus, never per hit). After the final models exist, each Pfam hit of a starfish family in a locus that no kept
model overlaps on its strand is a domain feature at its coordinates, tagged ``uncurated``; so is a starfish YR call (starfish's own profiles) with no DUF3435 hit over it, written over
its span with the family profile as its domain. A hit beside a kept model, in a locus that model overlaps, is not registered. The feature at a YR locus carries the **captain family**
BGC Mining's own search gave starfish's YR protein there (T569: ``hmmsearch`` against ``YRsuperfams.p1-512.hmm`` and ``select_family_hits``), null with ``no_family_hit`` where starfish has no
YR call there or no profile hit at E <= 0.001.

**The feature** (spec §6; verified 2026-10-30 against the INSDC Feature Table, the INSDC ``/db_xref`` vocabulary and the Sequence Ontology): in the GenBank a ``misc_feature``
("region of biological interest which cannot be described by any other feature key"; the DNA table has no ``region`` key, ``regulatory`` and ``protein_bind`` need their mandatory
qualifiers) on the hit's strand with ``/standard_name`` (the family's name), ``/db_xref="PFAM:<accession>"`` (``PFAM`` is the INSDC spelling), ``/inference="protein motif:Pfam:<versioned
accession>"`` (``protein motif:starfish:<profile>`` for a YR call) and a ``/note`` that says what it is; **no** ``/locus_tag``, ``/pseudo``, ``/pseudogene``, CDS, mRNA or gene. In the
GFF3 a ``protein_hmm_match`` (SO:0000349) with ``status=uncurated``. BGC Mining's readers take genes from ``gene`` / ``mRNA`` / ``CDS`` features and antiSMASH keeps any other feature as a
generic one, so BGC Mining ignores it (tests: ``test_family_choice.py``).
"""

from __future__ import annotations

import csv
import shutil
import time
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from ..consolidation.models import (
    STARFISH_FAMILY_KEYS,
    CaptainFamilyState,
    FamilyCandidateScore,
    FamilyChoice,
    FamilyDomainRecord,
    FamilyLocusRecord,
    GenePredictorRun,
    StarfishCaptain,
    UncuratedDomain,
)
from ..defaults import TOOL_DEFAULTS
from ..reporting import TimeLimit
from .candidates import CandidateSegment, GeneCandidate
from .gate import GateParameters, apply_gate
from .input_guard import GuardResult
from .miniprot import (
    CLASS_INTACT,
    MiniprotAlignment,
    MiniprotError,
    align_command,
    classify,
    index_command,
    miniprot_env_bin,
    miniprot_method,
    parse_alignments,
)
from .miniprot import _run_to_file as run_miniprot_command
from .miniprot import env_problem as miniprot_env_problem
from .miniprot import settings as miniprot_settings
from .pfam_scan import STARFISH_LIST, DomainHit, accession_family, read_list
from .repair import ORF_EXTENSION_METHOD, Extension, extend_orf
from .rescue import Contender, contender_of, overlaps
from .runner import PredictorError, predictor_environment, raw_directory, write_guarded_sequence
from .starfish_families import FAMILY_BY_KEY, FamilyLocusRaw, LocusLink, _overlap

#: The evidence table of the family loci and the choices at them, relative to the step's output directory.
FAMILY_LOCI_FILE = "evidence/family_loci.tsv"
#: The tool id of a repaired projection (a candidate of the choice; ``GeneCandidate.tool``).
REPAIRED_TOOL = "repaired_projection"
#: The tool id of a related-species projection and of a host model (named here so that this module does not import their stages).
PROJECTED_TOOL = "homology_projected"
HOST_TOOL = "host_models"
WORK_NAME = "family_repair"
FAMILY_LOCI_COLUMNS = (
    "site", "locus_id", "families", "start", "end", "strand", "outcome", "kept", "chosen", "chosen_source", "locus_tag", "best_coverage", "chosen_coverage",
    "host_conflict", "candidates", "reason",
)  # fmt: skip

Key = tuple[str, str]


def settings() -> dict[str, Any]:
    return TOOL_DEFAULTS["gene_prediction"]["family_choice"]


# ---------------------------------------------------------------------------------------------
# Family loci
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class FamilyLocus:
    """A family locus (module docstring): 1-based inclusive span, the starfish families it carries (in :data:`STARFISH_FAMILY_KEYS` order), the starfish loci and the Pfam hits in it."""

    locus_id: str
    strand: int
    start: int
    end: int
    families: tuple[str, ...]
    starfish_genes: tuple[str, ...]
    pfam_accessions: tuple[str, ...]
    pfam_hits: int


def pfam_family_map() -> dict[str, str]:
    """``Pfam accession without version -> starfish family key`` from the committed list."""
    return {accession: row["family"] for accession, row in read_list(STARFISH_LIST).rows.items()}


def build_family_loci(
    starfish_loci: Iterable[FamilyLocusRaw], pfam_hits: Iterable[DomainHit], *, family_of_accession: Mapping[str, str] | None = None, gap_bp: int | None = None
) -> list[FamilyLocus]:
    """The union of starfish's family loci and the hits of starfish's Pfam families, merged per strand (module docstring). Loci are numbered ``FL001``... by start, end and strand. Pure."""
    families_of = dict(family_of_accession) if family_of_accession is not None else pfam_family_map()
    gap = int(TOOL_DEFAULTS["gene_prediction"]["pfam"]["merge_gap_bp"]) if gap_bp is None else gap_bp
    spans: list[tuple[int, int, int, str, str, str]] = []  # strand, start, end, family, kind, reference
    for locus in starfish_loci:
        spans.append((locus.strand, locus.start, locus.end, locus.family, "starfish", locus.starfish_gene))
    for hit in pfam_hits:
        family = families_of.get(accession_family(hit.accession))
        if family is not None:
            spans.append((hit.strand, hit.start, hit.end, family, "pfam", hit.accession))
    merged: list[list[Any]] = []
    for strand in (1, -1):
        current: list[Any] | None = None
        for span in sorted((s for s in spans if s[0] == strand), key=lambda s: (s[1], s[2])):
            if current is not None and span[1] - current[2] - 1 <= gap:
                current[2] = max(current[2], span[2])
                current[3].append(span)
            else:
                current = [strand, span[1], span[2], [span]]
                merged.append(current)
    merged.sort(key=lambda item: (item[1], item[2], -item[0]))
    order = {key: index for index, key in enumerate(STARFISH_FAMILY_KEYS)}
    loci = []
    for number, (strand, start, end, members) in enumerate(merged, 1):
        loci.append(
            FamilyLocus(
                locus_id=f"FL{number:03d}",
                strand=strand,
                start=start,
                end=end,
                families=tuple(sorted({member[3] for member in members}, key=order.__getitem__)),
                starfish_genes=tuple(sorted({member[5] for member in members if member[4] == "starfish"})),
                pfam_accessions=tuple(sorted({member[5] for member in members if member[4] == "pfam"})),
                pfam_hits=sum(1 for member in members if member[4] == "pfam"),
            )
        )
    return loci


# ---------------------------------------------------------------------------------------------
# The domain coverage
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Coverage:
    """The share of a family HMM a protein covers, and the HMM that covered most (``profile``)."""

    value: float
    profile: str | None


class DomainScorer(Protocol):
    """What the choice needs of the HMM search: for each protein (by name), its :class:`Coverage` of the HMMs of ``families`` (``None``: no included domain)."""

    def coverage(self, proteins: Mapping[str, str], families: Sequence[str]) -> dict[str, Coverage | None]: ...


class HmmScorer:
    """The real scorer: pyhmmer's ``hmmsearch`` (HMMER 3.4, in process) of the family HMMs against the proteins, ``--max`` semantics, a fixed Z and domZ (module docstring).

    ``profiles`` maps a starfish family key to its HMMs (starfish's profile file and the Pfam entries of the family, loaded by :func:`load_family_profiles`)."""

    def __init__(self, profiles: Mapping[str, Sequence[Any]], *, evalue: float, z: int) -> None:
        self.profiles = {key: list(value) for key, value in profiles.items()}
        self.evalue = evalue
        self.z = z

    def coverage(self, proteins: Mapping[str, str], families: Sequence[str]) -> dict[str, Coverage | None]:
        import pyhmmer

        result: dict[str, Coverage | None] = {name: None for name in proteins}
        queries: dict[str, Any] = {}
        for family in families:
            for hmm in self.profiles.get(family, ()):
                queries.setdefault(_text(hmm.name), hmm)
        if not queries or not proteins:
            return result
        alphabet = pyhmmer.easel.Alphabet.amino()
        block = pyhmmer.easel.DigitalSequenceBlock(
            alphabet, [pyhmmer.easel.TextSequence(name=name.encode(), sequence=sequence).digitize(alphabet) for name, sequence in proteins.items()]
        )
        for top in pyhmmer.hmmsearch(
            list(queries.values()), block, cpus=1, Z=self.z, domZ=self.z, E=self.evalue, domE=self.evalue, incE=self.evalue, incdomE=self.evalue,
            F1=1.0, F2=1.0, F3=1.0, bias_filter=False,
        ):  # fmt: skip
            profile = _text(top.query.name)
            for hit in top:
                if not hit.included:
                    continue
                covered: set[int] = set()
                length = 0
                for domain in hit.domains:
                    if domain.included:
                        covered.update(range(domain.alignment.hmm_from, domain.alignment.hmm_to + 1))
                        length = domain.alignment.hmm_length
                if not covered or not length:
                    continue
                share = min(1.0, len(covered) / length)
                name = _text(hit.name)
                previous = result.get(name)
                if previous is None or (share, profile) > (previous.value, previous.profile or ""):
                    result[name] = Coverage(round(share, 4), profile)
        return result


def _text(value: Any) -> str:
    return value.decode("utf-8") if isinstance(value, bytes) else str(value)


def load_family_profiles(families: Iterable[str], pfam_accessions: Mapping[str, Sequence[str]], *, with_starfish: bool = True) -> tuple[dict[str, list[Any]], dict[str, Any]]:
    """The HMMs of the families the loci carry: every profile of the family's starfish file (``db/<family>.hmm``: ``YRsuperfams.p1-512.hmm`` holds 14) and the Pfam entries of the
    family (``pfam_accessions``: versionless accession -> the family's), read from the pinned Pfam-A by accession. ``with_starfish`` False (the run did not ask for starfish: its files need not be installed, and the
    result must not depend on whether they are) leaves starfish's profiles out. Returns the profiles by family key and what the record keeps of
    them. A missing file is a loud failure (a run that passed the pre-flight has them)."""
    import pyhmmer

    from ..pfam_db import RELEASE, hmm_path
    from ..starfish import get_starfish_db_dir

    wanted = sorted(set(families))
    profiles: dict[str, list[Any]] = {key: [] for key in wanted}
    db_dir = get_starfish_db_dir()
    record: dict[str, Any] = {"starfish_db": str(db_dir) if with_starfish else None, "starfish_profiles": {}, "pfam_release": RELEASE, "pfam_profiles": {}}
    for key in wanted if with_starfish else ():
        path = db_dir / FAMILY_BY_KEY[key].profile_file
        if not path.is_file():
            raise FileNotFoundError(f"starfish's profile file {path} is missing: run `funsuite setup --tools starfish`")
        with pyhmmer.plan7.HMMFile(str(path)) as handle:
            loaded = list(handle)
        profiles[key].extend(loaded)
        record["starfish_profiles"][key] = {"file": path.name, "profiles": [_text(hmm.name) for hmm in loaded]}
    by_accession = {accession: key for key in wanted for accession in pfam_accessions.get(key, ())}
    if by_accession:
        remaining = set(by_accession)
        with pyhmmer.plan7.HMMFile(str(hmm_path())) as handle:
            for hmm in handle:
                accession = accession_family(_text(hmm.accession)) if hmm.accession else ""
                if accession in remaining:
                    key = by_accession[accession]
                    profiles[key].append(hmm)
                    record["pfam_profiles"].setdefault(key, []).append(_text(hmm.accession))
                    remaining.discard(accession)
                    if not remaining:
                        break
    return profiles, record


# ---------------------------------------------------------------------------------------------
# Candidates and the choice
# ---------------------------------------------------------------------------------------------

SOURCE_PREDICTOR, SOURCE_HOST, SOURCE_PROJECTION, SOURCE_REPAIRED = "predictor", "host", "related_species", "repaired_projection"
_SOURCE_RANK = {SOURCE_PREDICTOR: 0, SOURCE_HOST: 0, SOURCE_PROJECTION: 1, SOURCE_REPAIRED: 2}


def source_of(contender: Contender) -> str:
    """Where a contender comes from (:data:`FamilyCandidateSource`), by its tool id."""
    return {HOST_TOOL: SOURCE_HOST, PROJECTED_TOOL: SOURCE_PROJECTION, REPAIRED_TOOL: SOURCE_REPAIRED}.get(contender.tool, SOURCE_PREDICTOR)


@dataclass(frozen=True)
class Scored:
    """A candidate with its domain coverage (0 when no included domain) and the number of predictors that proposed its CDS structure."""

    contender: Contender
    source: str
    coverage: float
    profile: str | None
    sharing: int
    matched: bool

    @property
    def key(self) -> Key:
        return self.contender.key


@dataclass(frozen=True)
class Pick:
    """What :func:`pick` decided: the chosen candidate, the best coverage, whether a host model was outweighed (``host_conflict``, with the host model) and the sentence."""

    chosen: Scored
    best: float
    host_conflict: bool
    host: Scored | None
    reason: str


def _preference(item: Scored) -> tuple[Any, ...]:
    c = item.contender
    return (-item.sharing, _SOURCE_RANK[item.source], -item.coverage, -c.footprint.cds_length, c.start, c.order, c.tool, c.candidate_id)


def pick(scored: Sequence[Scored], *, tolerance: float, incumbent: Key | None = None) -> Pick:
    """The rule of the module docstring over ``scored`` (at least one candidate). ``incumbent`` is the model the combination kept (``None``: an empty locus). Pure."""
    best = max(item.coverage for item in scored)
    if not any(item.matched for item in scored):
        base = next((item for item in scored if item.key == incumbent), None) or sorted(scored, key=_preference)[0]
        return Pick(base, 0.0, False, None, "no candidate carries a domain of the family: nothing to choose by, so the combination's model stays")
    near = [item for item in scored if item.coverage >= best - tolerance - 1e-9]
    hosts = [item for item in scored if item.source == SOURCE_HOST]
    host_near = [item for item in near if item.source == SOURCE_HOST]
    host_conflict = bool(hosts) and not host_near
    host_out = max(hosts, key=lambda item: (item.coverage, item.contender.candidate_id)) if host_conflict else None
    pool = host_near or near
    chosen = sorted(pool, key=_preference)[0]
    if host_near:
        why = f"a host model wins among the candidates within {tolerance:g} of the best coverage ({best:.2f})"
    else:
        why = (
            f"the candidates within {tolerance:g} of the best coverage ({best:.2f}) are compared: the structure most predictors share ({chosen.sharing}), then predictors before "
            "projections"
        )
    if host_conflict and host_out is not None:
        why += f"; the host model {host_out.contender.candidate_id} covers {host_out.coverage:.2f}, more than {tolerance:g} below the best: domain_incomplete"
    return Pick(chosen, best, host_conflict, host_out, why)


@dataclass(frozen=True)
class Site:
    """A place where candidates compete: the kept model there (``None``: an empty locus), the locus it belongs to and the candidates (the kept model first)."""

    locus: FamilyLocus
    kept: Contender | None
    members: tuple[Contender, ...]


def _same_structure(a: Contender, b: Contender) -> bool:
    return a.strand == b.strand and a.footprint.segments == b.footprint.segments


def find_sites(loci: Sequence[FamilyLocus], kept: Sequence[Contender], candidates: Sequence[Contender], *, min_overlap_bp: int | None = None) -> list[Site]:
    """The sites of the loci (module docstring). A kept model overlapping a locus on its strand is one site (once, whatever the number of loci); its members are the candidates that
    share coding bases with it and with no other kept model. An empty locus gives one site for each group of mutually overlapping candidates that lie in it and share coding bases
    with no kept model. Pure; deterministic."""
    floor = max(1, TOOL_DEFAULTS["gene_prediction"]["starfish_captain_link"]["min_overlap_bp"] if min_overlap_bp is None else min_overlap_bp)
    seen: set[Key] = set()
    sites: list[Site] = []

    def free_of_other_kept(item: Contender, owner: Contender | None) -> bool:
        return not any(other.strand == item.strand and (owner is None or other.key != owner.key) and overlaps(item.footprint, other.footprint) for other in kept)

    for locus in loci:
        here = [model for model in kept if model.strand == locus.strand and _overlap(locus.start, locus.end, model.start, model.end) >= floor]
        for model in sorted(here, key=lambda m: (m.start, m.end, m.key)):
            if model.key in seen:
                continue
            seen.add(model.key)
            rivals = [
                item for item in candidates
                if item.strand == model.strand and item.key != model.key and overlaps(item.footprint, model.footprint) and free_of_other_kept(item, model)
            ]  # fmt: skip
            sites.append(Site(locus, model, (model, *_collapse(rivals, model))))
        if here:
            continue
        free = [
            item for item in candidates
            if item.strand == locus.strand and _overlap(locus.start, locus.end, item.start, item.end) >= floor and free_of_other_kept(item, None)
        ]  # fmt: skip
        for group in _groups(free):
            sites.append(Site(locus, None, tuple(_collapse(group, None))))
    return sites


def _unique(items: Iterable[Contender]) -> list[Contender]:
    found: dict[Key, Contender] = {}
    for item in items:
        found.setdefault(item.key, item)
    return sorted(found.values(), key=lambda c: (c.start, c.end, c.order, c.key))


def _collapse(items: Iterable[Contender], owner: Contender | None) -> list[Contender]:
    """One contender for each distinct CDS structure (the lowest tool order, then the key), none with the owner's own structure."""
    best: dict[tuple[int, tuple[tuple[int, int], ...]], Contender] = {}
    for item in sorted(_unique(items), key=lambda c: (c.order, c.key)):
        if owner is not None and _same_structure(item, owner):
            continue
        best.setdefault((item.strand, item.footprint.segments), item)
    return sorted(best.values(), key=lambda c: (c.start, c.end, c.order, c.key))


def _groups(items: Sequence[Contender]) -> list[list[Contender]]:
    """Connected groups of contenders that share coding bases (single linkage), ordered by their first base."""
    remaining = sorted(items, key=lambda c: (c.start, c.end, c.key))
    groups: list[list[Contender]] = []
    while remaining:
        group = [remaining.pop(0)]
        grew = True
        while grew:
            grew = False
            for item in list(remaining):
                if any(item.strand == member.strand and overlaps(item.footprint, member.footprint) for member in group):
                    group.append(item)
                    remaining.remove(item)
                    grew = True
        groups.append(group)
    return groups


# ---------------------------------------------------------------------------------------------
# Repaired projections
# ---------------------------------------------------------------------------------------------


@dataclass
class RepairResult:
    """The repaired projections: the gate-kept contenders, how many alignments were examined, extended and rejected, and the commands miniprot ran."""

    contenders: list[Contender] = field(default_factory=list)
    references: int = 0
    alignments: int = 0
    intact: int = 0
    extended: int = 0
    unrepairable: int = 0
    rejected_by_gate: int = 0
    duplicates: int = 0
    commands: dict[str, list[str]] = field(default_factory=dict)
    wall_time_s: float = 0.0
    note: str | None = None

    def as_record(self) -> dict[str, Any]:
        return {
            "method": ORF_EXTENSION_METHOD,
            "references_aligned": self.references,
            "alignments": self.alignments,
            "intact_alignments": self.intact,
            "extended": self.extended,
            "unrepairable": self.unrepairable,
            "duplicates_of_a_candidate": self.duplicates,
            "rejected_by_gate": self.rejected_by_gate,
            "kept_by_gate": len(self.contenders),
            "wall_time_s": self.wall_time_s,
            **({"note": self.note} if self.note else {}),
        }


def reference_proteins(families: Iterable[str], destination: Path) -> tuple[Path | None, int]:
    """Write the reference proteins of the families (starfish's ``db/<family>.faa`` files, headers prefixed with the family key) to ``destination``; returns the file and the count."""
    from ..starfish import get_starfish_db_dir

    db_dir = get_starfish_db_dir()
    count = 0
    destination.parent.mkdir(parents=True, exist_ok=True)
    with open(destination, "w", encoding="ascii", errors="replace") as out:
        for key in sorted(set(families)):
            path = db_dir / FAMILY_BY_KEY[key].protein_file
            if not path.is_file():
                raise FileNotFoundError(f"starfish's reference proteins {path} are missing: run `funsuite setup --tools starfish`")
            with open(path, encoding="ascii", errors="replace") as handle:
                for line in handle:
                    if line.startswith(">"):
                        count += 1
                        out.write(f">{key}|{line[1:].strip().split()[0]}\n")
                    else:
                        out.write(line.rstrip("\n").replace("*", "") + "\n")
    return (destination if count else None), count


AlignRunner = Callable[[GuardResult, Path, Path, int, TimeLimit], "tuple[list[MiniprotAlignment], dict[str, list[str]]]"]


def align_family_references(guard: GuardResult, output_dir: Path, proteins: Path, cpus: int, limit: TimeLimit) -> tuple[list[MiniprotAlignment], dict[str, list[str]]]:
    """miniprot (the T558 index and options) of ``proteins`` against the guarded sequence; returns the alignments and the commands. :class:`PredictorError` for a failure the tool explains."""
    problem = miniprot_env_problem()
    if problem:
        raise PredictorError(problem)
    raw = raw_directory(output_dir, WORK_NAME)
    shutil.rmtree(raw, ignore_errors=True)
    work = raw / "work"
    work.mkdir(parents=True, exist_ok=True)
    sequence = write_guarded_sequence(guard, output_dir)
    try:
        index = work / "genome.mpi"
        console = raw / "console.txt"
        console.write_text("", encoding="utf-8")
        env = predictor_environment(miniprot_env_bin(), cpus)  # type: ignore[arg-type]
        index_cmd, align_cmd = index_command(sequence, index, cpus), align_command(index, [proteins], cpus)
        run_miniprot_command(index_cmd, limit=limit, env=env, cwd=raw, stdout=None, console=console)
        run_miniprot_command(align_cmd, limit=limit, env=env, cwd=raw, stdout=raw / "alignments.gff", console=console)
        alignments = parse_alignments((raw / "alignments.gff").read_text(encoding="utf-8"), source="alignments.gff")
        return alignments, {"miniprot_index": index_cmd, "miniprot_align": align_cmd}
    except MiniprotError as exc:
        raise PredictorError(str(exc)) from exc
    finally:
        shutil.rmtree(work, ignore_errors=True)


def repaired_candidates(
    alignments: Iterable[tuple[MiniprotAlignment, str, str]], sequence: str, *, method: str, taken: Sequence[Contender] = (), gate_params: GateParameters | None = None
) -> RepairResult:
    """Extend each ``(alignment, protein name, source)`` (an intact alignment) in frame (:func:`~funsuite_bgc_np.gene_prediction.repair.extend_orf`), turn it into a candidate, send it
    through the intact-model gate and keep the models that pass, one for each distinct CDS structure that no contender of ``taken`` already has. Pure but for the gate."""
    gate_params = gate_params or GateParameters.from_defaults()
    cap = int(settings()["repair_max_extension_nt"])
    result = RepairResult()
    seen = {(c.strand, c.footprint.segments) for c in taken}
    by_structure: dict[tuple[int, tuple[tuple[int, int], ...]], tuple[MiniprotAlignment, str, str, Extension]] = {}
    for alignment, protein, source in alignments:
        result.alignments += 1
        extension = extend_orf(
            tuple(CandidateSegment(exon.start, exon.end, exon.phase) for exon in alignment.exons),
            alignment.strand,
            sequence,
            start_codons=gate_params.start_codons,
            stop_codons=gate_params.stop_codons(),
            max_extension_nt=cap,
        )
        if extension is None:
            result.unrepairable += 1
            continue
        result.extended += int(extension.changed)
        key = (alignment.strand, tuple((part.start, part.end) for part in extension.segments))
        best = by_structure.get(key)
        if best is None or (alignment.score, alignment.alignment_id) > (best[0].score, best[0].alignment_id):
            by_structure[key] = (alignment, protein, source, extension)
    for key, (alignment, protein, source, extension) in sorted(by_structure.items(), key=lambda item: (item[1][3].segments[0].start, item[1][3].segments[-1].end, item[0][0])):
        if key in {(strand, tuple((s, e) for s, e in segments)) for strand, segments in seen}:
            result.duplicates += 1
            continue
        identifier = f"rep:{alignment.alignment_id}"
        candidate = GeneCandidate(
            tool=REPAIRED_TOOL,
            method=ORF_EXTENSION_METHOD,
            candidate_id=identifier,
            gene_id=identifier,
            seqid=alignment.contig,
            start=extension.segments[0].start,
            end=extension.segments[-1].end,
            strand=alignment.strand,
            segments=extension.segments,
            score=float(alignment.score),
            attributes={
                "protein": protein,
                "source": source,
                "alignment": alignment.alignment_id,
                "alignment_method": method,
                "five_prime": extension.five_prime,
                "three_prime": extension.three_prime,
                "upstream_nt": str(extension.upstream_nt),
                "downstream_nt": str(extension.downstream_nt),
                "identity": f"{alignment.identity:.4f}",
                "query_coverage": f"{alignment.query_coverage:.4f}",
            },
        )
        gated = apply_gate([candidate], sequence, gate_params)
        if gated.kept:
            result.contenders.append(contender_of(gated.kept[0], 300))
        else:
            result.rejected_by_gate += 1
    return result


# ---------------------------------------------------------------------------------------------
# The orchestration
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SiteResult:
    """What the choice decided at one site (before the locus tags exist): the typed record, the chosen contender and the kept one."""

    choice: FamilyChoice
    chosen: Contender | None
    kept: Contender | None
    host: Contender | None
    coverage: Coverage | None


@dataclass
class FamilyChoiceResult:
    """What :func:`run_family_choice` made: the state, the loci, the sites' results, the models to replace (``replaced``: the kept model's key -> the chosen contender), the models to add
    (``adopted``), the numbers the record keeps and the repair's."""

    state: str = "applied"
    reason: str | None = None
    loci: tuple[FamilyLocus, ...] = ()
    sites: tuple[SiteResult, ...] = ()
    replaced: dict[Key, Contender] = field(default_factory=dict)
    adopted: tuple[Contender, ...] = ()
    hmm: dict[str, Any] = field(default_factory=dict)
    repair: dict[str, Any] = field(default_factory=dict)
    run: GenePredictorRun | None = None
    wall_time_s: float = 0.0

    def final_kept(self, kept: Iterable[Contender]) -> list[Contender]:
        """``kept`` with each replaced model swapped for the model chosen in its place, and the adopted models added."""
        final = [self.replaced.get(model.key, model) for model in kept]
        final.extend(self.adopted)
        return final

    def family_of(self, key: Key) -> SiteResult | None:
        """The site whose final model is ``key`` (the chosen one, or the kept model it kept)."""
        for site in self.sites:
            if site.chosen is not None and site.chosen.key == key:
                return site
        return None


def parameters_record() -> dict[str, Any]:
    s = settings()
    return {key: s[key] for key in ("coverage_tolerance", "min_adopt_coverage", "hmm_evalue", "z", "repair_max_extension_nt", "max_listed_candidates")} | {
        "merge_gap_bp": TOOL_DEFAULTS["gene_prediction"]["pfam"]["merge_gap_bp"],
        "hmmsearch": "--max semantics: F1 = F2 = F3 = 1, no bias filter; fixed Z and domZ",
    }


def _short(contender: Contender) -> str:
    return f"{contender.tool} {contender.candidate_id}"


def run_family_choice(
    guard: GuardResult,
    output_dir: Path,
    *,
    cpus: int,
    limit_for: Callable[[str], TimeLimit],
    starfish_loci: Sequence[FamilyLocusRaw],
    pfam_hits: Sequence[DomainHit],
    kept: Sequence[Contender],
    pool: Sequence[Contender],
    host_models: Sequence[Contender] = (),
    projections: Sequence[Contender] = (),
    alignments: Sequence[MiniprotAlignment] = (),
    classes: Mapping[str, str] | None = None,
    starfish_answered: bool = False,
    scorer: DomainScorer | None = None,
    aligner: AlignRunner | None = None,
    progress: Callable[[str], None] | None = None,
) -> FamilyChoiceResult:
    """The family-domain choice at the family loci (module docstring). ``kept`` are the models the combination chose (the consensus, the curation, the rescue and the projection),
    ``pool`` every predictor's gate-passing model (the consensus's dropped ones included), ``host_models`` the intact host models that take part (not those the curation outweighed),
    ``projections`` the gate-passing related-species projections, ``alignments`` / ``classes`` miniprot's T558 alignments (evidence proteins). ``scorer`` and ``aligner`` stand in for the
    HMM search and for miniprot in a test. Raises nothing the tools explain: a failure of the repair or of the scorer is recorded in the result (``state`` ``failed``, the
    combination's models stay)."""
    say = progress or (lambda message: None)
    started = time.monotonic()
    assert guard.sequence is not None
    s = settings()
    loci = build_family_loci(starfish_loci, pfam_hits)
    result = FamilyChoiceResult(loci=tuple(loci), hmm={}, repair={})
    if not loci:
        result.reason = "no family locus: neither starfish nor the Pfam scan found a domain of starfish's families"
        return result
    families = sorted({family for locus in loci for family in locus.families}, key=STARFISH_FAMILY_KEYS.index)
    repair_started = time.monotonic()
    try:
        # the repaired projections: miniprot of the references of the families present, plus the evidence proteins already aligned at a locus
        repair = RepairResult()
        sources: list[tuple[MiniprotAlignment, str, str]] = []
        for alignment in alignments:
            if (classes or {}).get(alignment.alignment_id) == CLASS_INTACT and _at_locus(alignment, loci):
                sources.append((alignment, alignment.target_id, "evidence"))
        if starfish_answered:
            proteins, count = reference_proteins(
                [family for family in families], output_dir / "evidence" / WORK_NAME / "family_references.faa"
            )
            if proteins is not None:
                found, commands = (aligner or align_family_references)(guard, output_dir, proteins, cpus, limit_for("family-domain repair"))
                minimum = float(miniprot_settings()["intact_min_query_coverage"])
                for alignment in found:
                    if classify(alignment, False, min_coverage=minimum) == CLASS_INTACT and _at_locus(alignment, loci):
                        sources.append((alignment, alignment.target_id, "starfish"))
                repair.references, repair.commands = count, commands
                shutil.rmtree(output_dir / "evidence" / WORK_NAME, ignore_errors=True)
        taken = [*pool, *host_models, *projections, *kept]
        done = repaired_candidates(sources, guard.sequence, method=miniprot_method(), taken=taken)
        done.intact = len(sources)
        done.references, done.commands = repair.references, repair.commands
        say(
            f"repaired projections: {done.alignments} intact alignment(s) at the family loci, {done.extended} extended, {done.unrepairable} not repairable, "
            f"{len(done.contenders)} model(s) pass the gate ({done.references} reference protein(s) aligned)"
        )
    except (PredictorError, OSError, FileNotFoundError) as exc:
        # the choice still runs without the repaired projections; the report says they could not be made
        result.reason = f"the repaired projections could not be made: {exc}"
        say(result.reason)
        done = RepairResult()
        done.note = result.reason
    done.wall_time_s = round(time.monotonic() - repair_started, 3)
    result.repair = done.as_record() | ({"error": result.reason} if done.note else {})

    candidates = _unique([*pool, *host_models, *projections, *done.contenders])
    sites = find_sites(loci, kept, candidates)
    if not sites:
        result.wall_time_s = round(time.monotonic() - started, 3)
        return result
    try:
        if scorer is None:
            from ..pfam_db import RELEASE

            starfish_accessions = _accessions_by_family()
            profiles, hmm = load_family_profiles(families, starfish_accessions, with_starfish=starfish_answered)
            import pyhmmer

            scorer = HmmScorer(profiles, evalue=float(s["hmm_evalue"]), z=int(s["z"]))
            result.hmm = hmm | {"pyhmmer": pyhmmer.__version__, "pfam_release": RELEASE}
        scored_sites = _score_sites(sites, scorer, pool)
    except Exception as exc:  # noqa: BLE001 - the choice records what failed and the combination's models stay
        result.state, result.reason = "failed", f"the domain coverage could not be measured: {exc}"
        result.wall_time_s = round(time.monotonic() - started, 3)
        return result

    tolerance, minimum_adopt = float(s["coverage_tolerance"]), float(s["min_adopt_coverage"])
    site_results: list[SiteResult] = []
    replaced: dict[Key, Contender] = {}
    adopted: list[Contender] = []
    decided_models: list[Contender] = []
    for number, (site, scored) in enumerate(scored_sites, 1):
        site_id = f"FC{number:03d}"
        if site.kept is not None:
            decided = pick(scored, tolerance=tolerance, incumbent=site.kept.key)
            chosen = decided.chosen
            clash = next((other for other in decided_models if other.strand == chosen.contender.strand and overlaps(chosen.contender.footprint, other.footprint)), None)
            if chosen.key == site.kept.key or _same_structure(chosen.contender, site.kept) or clash is not None:
                # a candidate that shares coding bases with the model another site just chose is not taken: the kept model stays (two sites never end with overlapping genes)
                outcome, final = "kept", site.kept
                chosen = next(item for item in scored if item.key == site.kept.key)
            else:
                outcome, final = "replaced", chosen.contender
                replaced[site.kept.key] = final
        else:
            decided = pick(scored, tolerance=tolerance)
            chosen = decided.chosen
            if chosen.matched and chosen.coverage >= minimum_adopt and not any(
                other.strand == chosen.contender.strand and overlaps(chosen.contender.footprint, other.footprint) for other in decided_models
            ):
                outcome, final = "adopted", chosen.contender
                adopted.append(final)
            else:
                outcome, final = "left_empty", None
        if final is not None:
            decided_models.append(final)
        reason = decided.reason
        if outcome == "left_empty":
            reason = f"no candidate reaches the adoption coverage {minimum_adopt:.2f} (best {decided.best:.2f}): the locus stays empty and its domains are registered uncurated"
        elif outcome == "adopted":
            reason = f"the locus had no gene; {_short(chosen.contender)} covers {chosen.coverage:.2f} of the family HMM: {decided.reason}"
        elif outcome == "replaced" and site.kept is not None:
            reason = f"{_short(chosen.contender)} replaces {_short(site.kept)}: {decided.reason}"
        choice = FamilyChoice(
            site=site_id,
            locus_id=site.locus.locus_id,
            families=list(site.locus.families),  # type: ignore[arg-type]
            start=min(item.contender.start for item in scored),
            end=max(item.contender.end for item in scored),
            strand=site.locus.strand,  # type: ignore[arg-type]
            outcome=outcome,  # type: ignore[arg-type]
            kept_tool=site.kept.tool if site.kept else None,
            kept_candidate_id=site.kept.candidate_id if site.kept else None,
            chosen_tool=final.tool if final else None,
            chosen_candidate_id=final.candidate_id if final else None,
            chosen_source=source_of(final) if final else None,  # type: ignore[arg-type]
            best_coverage=round(decided.best, 4) if any(item.matched for item in scored) else None,
            chosen_coverage=round(chosen.coverage, 4) if final is not None and chosen.matched else None,
            host_conflict=decided.host_conflict,
            reason=reason,
            candidates_total=len(scored),
            candidates=[
                FamilyCandidateScore(
                    tool=item.contender.tool,
                    candidate_id=item.contender.candidate_id,
                    source=item.source,  # type: ignore[arg-type]
                    start=item.contender.start,
                    end=item.contender.end,
                    strand=item.contender.strand,  # type: ignore[arg-type]
                    coverage=round(item.coverage, 4) if item.matched else None,
                    profile=item.profile,
                    predictors_sharing=item.sharing,
                    chosen=final is not None and item.key == final.key,
                )
                for item in _listed(scored, final, site.kept, int(s["max_listed_candidates"]))
            ],
        )
        site_results.append(
            SiteResult(choice, final, site.kept, decided.host.contender if decided.host else None, Coverage(chosen.coverage, chosen.profile) if chosen.matched else None)
        )
    result.sites = tuple(site_results)
    result.replaced = replaced
    result.adopted = tuple(adopted)
    result.wall_time_s = round(time.monotonic() - started, 3)
    counts = Counter(item.choice.outcome for item in site_results)
    say(
        f"family-domain choice: {len(loci)} family locus/loci, {len(site_results)} site(s): {counts.get('kept', 0)} kept, {counts.get('replaced', 0)} replaced, "
        f"{counts.get('adopted', 0)} adopted, {counts.get('left_empty', 0)} left empty"
    )
    return result


def _listed(scored: Sequence[Scored], chosen: Contender | None, kept: Contender | None, limit: int) -> list[Scored]:
    """The candidates a choice record lists: the chosen and the kept model, then the best by the rule's own order (the higher coverage first), up to ``limit``; in position order."""
    must = [item for item in scored if (chosen is not None and item.key == chosen.key) or (kept is not None and item.key == kept.key)]
    rest = sorted((item for item in scored if item not in must), key=lambda item: (-item.coverage, *_preference(item)))
    picked = [*must, *rest[: max(0, limit - len(must))]]
    return sorted(picked, key=lambda item: (item.contender.start, item.contender.end, item.contender.order, item.contender.candidate_id))


def _at_locus(alignment: MiniprotAlignment, loci: Sequence[FamilyLocus]) -> bool:
    return any(
        locus.strand == alignment.strand and _overlap(locus.start, locus.end, alignment.start, alignment.end) >= 1 for locus in loci
    )


def _accessions_by_family() -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for accession, row in read_list(STARFISH_LIST).rows.items():
        found.setdefault(row["family"], []).append(accession)
    return found


def _score_sites(sites: Sequence[Site], scorer: DomainScorer, pool: Sequence[Contender]) -> list[tuple[Site, list[Scored]]]:
    """Score every member of every site (one HMM search for all of them) and count, for each, the predictors whose pool model has the same CDS structure."""
    proteins: dict[str, str] = {}
    names: dict[Key, str] = {}
    for site in sites:
        for member in site.members:
            name = f"{member.tool}|{member.candidate_id}"
            proteins[name] = member.model.protein
            names[member.key] = name
    families = sorted({family for site in sites for family in site.locus.families}, key=STARFISH_FAMILY_KEYS.index)
    # one search per family set, so that a site is scored by its own locus' families only
    cache: dict[tuple[str, ...], dict[str, Coverage | None]] = {}
    for site in sites:
        group = site.locus.families
        if group not in cache:
            wanted = {names[member.key]: proteins[names[member.key]] for s in sites if s.locus.families == group for member in s.members}
            cache[group] = scorer.coverage(wanted, group)
    scored: list[tuple[Site, list[Scored]]] = []
    for site in sites:
        entries = []
        for member in site.members:
            found = cache[site.locus.families].get(names[member.key])
            sharing = len({p.tool for p in pool if _same_structure(p, member)})
            entries.append(
                Scored(member, source_of(member), found.value if found else 0.0, found.profile if found else None, sharing, found is not None)
            )
        scored.append((site, entries))
    del families
    return scored


# ---------------------------------------------------------------------------------------------
# Uncurated domains
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class KeptSpan:
    """A kept model as the registration needs it: its tag, span and strand."""

    tag: str
    start: int
    end: int
    strand: int


def _covered(start: int, end: int, strand: int, kept: Sequence[KeptSpan], floor: int) -> bool:
    return any(model.strand == strand and _overlap(start, end, model.start, model.end) >= floor for model in kept)


def register_uncurated(
    pfam_hits: Sequence[DomainHit],
    pfam_loci: Sequence[Any],
    starfish_links: Sequence[LocusLink],
    captains: Sequence[StarfishCaptain],
    kept: Sequence[KeptSpan],
    *,
    family_of_accession: Mapping[str, str] | None = None,
    scan_method: str | None = None,
    starfish_method: str | None = None,
    starfish_ran: bool = False,
    min_overlap_bp: int | None = None,
) -> list[UncuratedDomain]:
    """The uncurated domain features (module docstring), numbered ``UD001``... by start, end and strand. Pure.

    ``pfam_loci`` are the per-family domain loci of the Pfam scan (``DomainLocusRaw``, with their merged span) and ``starfish_links`` starfish's family loci with the kept models that
    overlap them. A Pfam hit of a starfish family is registered when **its locus** (the hits of its family on its strand within the merge gap) is overlapped by no kept model on its
    strand; a starfish YR locus no kept model overlaps and no registered DUF3435 feature overlaps is registered over its span."""
    floor = max(1, TOOL_DEFAULTS["gene_prediction"]["starfish_captain_link"]["min_overlap_bp"] if min_overlap_bp is None else min_overlap_bp)
    families_of = dict(family_of_accession) if family_of_accession is not None else pfam_family_map()
    predicted = [captain for captain in captains if captain.gene_origin == "predicted"]

    def captain_at(locus: FamilyLocusRaw) -> StarfishCaptain | None:
        """starfish's own YR protein at an empty locus: the predicted captain on the locus' strand with the largest overlap (BGC Mining's parser names the gene without the genome prefix, so the span is what ties them)."""
        near = [c for c in predicted if c.strand == locus.strand and _overlap(locus.start, locus.end, c.start, c.end) >= 1]
        return max(near, key=lambda c: (_overlap(locus.start, locus.end, c.start, c.end), -c.start), default=None)

    yr_loci = [link.locus for link in starfish_links if link.locus.family == "tyr"]
    scan = scan_method or "upstream:pyhmmer"
    star = starfish_method or "upstream:starfish"
    drafts: list[tuple[int, int, int, UncuratedDomain]] = []

    def captain_for(start: int, end: int, strand: int) -> tuple[CaptainFamilyState, StarfishCaptain | None, FamilyLocusRaw | None]:
        if not starfish_ran:
            return "starfish_not_run", None, None
        for locus in sorted(yr_loci, key=lambda item: (-_overlap(start, end, item.start, item.end), item.start, item.starfish_gene)):
            if locus.strand == strand and _overlap(start, end, locus.start, locus.end) >= floor:
                captain = captain_at(locus)
                if captain is not None and captain.captain_family:
                    return "starfish_family", captain, locus
                return "no_family_hit", captain, locus
        return "no_family_hit", None, None

    registered_tyr: list[tuple[int, int, int]] = []
    for locus in pfam_loci:
        family = families_of.get(accession_family(locus.accession))
        if family is None or _covered(locus.start, locus.end, locus.strand, kept, floor):
            continue
        for hit in getattr(locus, "members", ()):
            state, captain, star_locus = captain_for(hit.start, hit.end, hit.strand) if family == "tyr" else ("not_applicable", None, None)
            drafts.append(
                (
                    hit.start, hit.end, hit.strand,
                    UncuratedDomain(
                        feature_id="UD000", kind="pfam_domain", family=family, accession=hit.accession, name=hit.name, start=hit.start, end=hit.end,
                        strand=hit.strand, frame=hit.frame, bitscore=hit.bitscore, i_evalue=hit.i_evalue, pfam_locus_id=locus.locus_id,
                        starfish_gene=star_locus.starfish_gene if star_locus else None,
                        captain_family=captain.captain_family if state == "starfish_family" and captain else None,
                        family_evalue=captain.family_evalue if state == "starfish_family" and captain else None,
                        family_bitscore=captain.family_bitscore if state == "starfish_family" and captain else None,
                        captain_family_state=state, method=scan,
                    ),
                )  # fmt: skip
            )
            if family == "tyr":
                registered_tyr.append((hit.strand, hit.start, hit.end))
    for locus in yr_loci:
        if _covered(locus.start, locus.end, locus.strand, kept, floor):
            continue
        if any(strand == locus.strand and _overlap(locus.start, locus.end, start, end) >= floor for strand, start, end in registered_tyr):
            continue
        captain = captain_at(locus)
        has_family = captain is not None and bool(captain.captain_family)
        drafts.append(
            (
                locus.start, locus.end, locus.strand,
                UncuratedDomain(
                    feature_id="UD000", kind="starfish_yr_call", family="tyr", accession=None, name=locus.profile or "YR", start=locus.start, end=locus.end,
                    strand=locus.strand, bitscore=locus.bitscore, i_evalue=locus.evalue, starfish_gene=locus.starfish_gene,
                    captain_family=captain.captain_family if has_family and captain else None,
                    family_evalue=captain.family_evalue if has_family and captain else None,
                    family_bitscore=captain.family_bitscore if has_family and captain else None,
                    captain_family_state="starfish_family" if has_family else "no_family_hit", method=star,
                ),
            )  # fmt: skip
        )
    drafts.sort(key=lambda item: (item[0], item[1], -item[2], item[3].name))
    return [item[3].model_copy(update={"feature_id": f"UD{number:03d}"}) for number, item in enumerate(drafts, 1)]


# ---------------------------------------------------------------------------------------------
# The feature files
# ---------------------------------------------------------------------------------------------


def _note(feature: UncuratedDomain) -> str:
    where = f"{feature.start}-{feature.end}({'+' if feature.strand == 1 else '-'})"
    if feature.kind == "pfam_domain":
        what = f"Pfam domain {feature.accession} {feature.name} (bit score {feature.bitscore:.1f}, i-Evalue {feature.i_evalue:.3g}, frame {feature.frame:+d})"
    else:
        what = f"starfish YR call {feature.starfish_gene} (profile {feature.name})"
    family = f"; captain family {feature.captain_family}" if feature.captain_family else ("; captain family: none (no profile hit at E <= 0.001)" if feature.family == "tyr" and feature.captain_family_state == "no_family_hit" else "")
    return f"uncurated: {what} of the starfish family {feature.family} at {where} in a locus with no gene model{family}; a domain registered at its location, not a gene (funsuite-heuristic:uncurated-domain-registration)"


def genbank_feature(feature: UncuratedDomain) -> Any:
    """The GenBank ``misc_feature`` of an uncurated domain (module docstring): ``/standard_name``, ``/db_xref``, ``/inference`` and ``/note``; no gene, CDS, ``/locus_tag`` or ``/pseudo``."""
    from Bio.SeqFeature import SeqFeature

    from ..consolidation.genome_io import segments_location

    qualifiers: dict[str, list[str]] = {"standard_name": [feature.name]}
    if feature.accession:
        qualifiers["db_xref"] = [f"PFAM:{accession_family(feature.accession)}"]
        qualifiers["inference"] = [f"protein motif:Pfam:{feature.accession}"]
    else:
        qualifiers["inference"] = [f"protein motif:starfish:{feature.name}"]
    qualifiers["note"] = [_note(feature)]
    return SeqFeature(segments_location([(feature.start, feature.end)], feature.strand), type="misc_feature", qualifiers=qualifiers)


def gff3_feature_lines(features: Sequence[UncuratedDomain], record_id: str) -> list[str]:
    """The GFF3 lines of the uncurated domains: a ``protein_hmm_match`` (SO:0000349) each with ``status=uncurated``, never a gene."""
    from ..consolidation.genome_io import gff3_attribute_value

    lines = []
    for feature in features:
        attributes = [
            ("ID", feature.feature_id), ("Name", feature.name),
            ("Dbxref", f"PFAM:{accession_family(feature.accession)}" if feature.accession else None),
            ("status", feature.status), ("family", feature.family), ("kind", feature.kind),
            ("pfam_accession", feature.accession), ("starfish_gene", feature.starfish_gene),
            ("captain_family", feature.captain_family), ("family_evalue", f"{feature.family_evalue:g}" if feature.family_evalue is not None else None),
            ("family_bitscore", f"{feature.family_bitscore:g}" if feature.family_bitscore is not None else None),
            ("captain_family_state", feature.captain_family_state if feature.family == "tyr" else None),
            ("frame", feature.frame), ("i_evalue", f"{feature.i_evalue:.3g}" if feature.i_evalue is not None else None),
            ("Note", _note(feature)),
        ]  # fmt: skip
        score = "." if feature.bitscore is None else f"{feature.bitscore:.1f}"
        lines.append(
            "\t".join(
                [
                    gff3_attribute_value(record_id), "FunSuite-GenePrediction", feature.gff3_type, str(feature.start), str(feature.end), score,
                    "+" if feature.strand == 1 else "-", ".",
                    ";".join(f"{key}={gff3_attribute_value(str(value))}" for key, value in attributes if value not in (None, "")),
                ]
            )
        )
    return lines


def write_family_loci_tsv(path: Path, record: FamilyDomainRecord) -> Path:
    """``evidence/family_loci.tsv``: one row for each choice (:data:`FAMILY_LOCI_COLUMNS`), the candidates as ``tool:id:source:coverage`` and the reason."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(FAMILY_LOCI_COLUMNS)
        for choice in record.choices:
            cell = lambda value: "" if value is None else value  # noqa: E731
            writer.writerow(
                [
                    choice.site, choice.locus_id, ",".join(choice.families), choice.start, choice.end, "+" if choice.strand == 1 else "-", choice.outcome,
                    f"{choice.kept_tool} {choice.kept_candidate_id}" if choice.kept_tool else "", f"{choice.chosen_tool} {choice.chosen_candidate_id}" if choice.chosen_tool else "",
                    cell(choice.chosen_source), cell(choice.locus_tag), cell(choice.best_coverage), cell(choice.chosen_coverage), str(choice.host_conflict).lower(),
                    ";".join(
                        f"{c.tool}:{c.candidate_id}:{c.source}:{'' if c.coverage is None else c.coverage}{'*' if c.chosen else ''}" for c in choice.candidates
                    ),
                    choice.reason,
                ]
            )
    return path


def loci_records(loci: Sequence[FamilyLocus], kept: Sequence[KeptSpan], *, min_overlap_bp: int | None = None) -> list[FamilyLocusRecord]:
    """The report's family loci with their state against the final kept models."""
    floor = max(1, TOOL_DEFAULTS["gene_prediction"]["starfish_captain_link"]["min_overlap_bp"] if min_overlap_bp is None else min_overlap_bp)
    records = []
    for locus in loci:
        models = sorted(
            (m for m in kept if m.strand == locus.strand and _overlap(locus.start, locus.end, m.start, m.end) >= floor),
            key=lambda m: (-_overlap(locus.start, locus.end, m.start, m.end), m.start, m.tag),
        )
        records.append(
            FamilyLocusRecord(
                locus_id=locus.locus_id,
                strand=locus.strand,  # type: ignore[arg-type]
                start=locus.start,
                end=locus.end,
                families=list(locus.families),  # type: ignore[arg-type]
                starfish_genes=list(locus.starfish_genes),
                pfam_accessions=list(locus.pfam_accessions),
                pfam_hits=locus.pfam_hits,
                state="covered" if models else "empty",
                models=[m.tag for m in models],
            )
        )
    return records


__all__ = [
    "FAMILY_LOCI_FILE",
    "REPAIRED_TOOL",
    "Coverage",
    "DomainScorer",
    "FamilyChoiceResult",
    "FamilyLocus",
    "HmmScorer",
    "KeptSpan",
    "Pick",
    "RepairResult",
    "Scored",
    "Site",
    "SiteResult",
    "build_family_loci",
    "find_sites",
    "genbank_feature",
    "gff3_feature_lines",
    "loci_records",
    "pick",
    "register_uncurated",
    "repaired_candidates",
    "run_family_choice",
    "write_family_loci_tsv",
]
