"""The residue rules of BGC Annotate's integrity check and the Pfam models they are written on (T277, T820; spec
``docs/bgc_annotate.md`` §4.4 and §16).

The integrity check has two kinds (T820, :data:`INTEGRITY_KINDS`): **catalytic integrity**, for an enzyme (the residues
its catalysis needs: a catalytic residue, a cofactor or metal ligand of the active site), and **domain integrity**, for a
protein that is no enzyme (the residues a binding domain needs to fold or bind: the zinc ligands of a DNA-binding
domain). Each rule says which kind it checks (``integrity_kind``); the file, the annotator and the setup tool keep the
names they had when every rule was catalytic (``catalytic_rules.yaml``, ``catalytic_integrity``): they are identifiers
that results trees and installations record.

``resources/catalytic_rules.yaml`` (package data, written by ``resources/build_catalytic_rules.py``; edit it there)
holds one rule per family: the Pfam models it applies to, pinned by accession version, HMMER checksum, length
and the sha256 of the model's text, and on each model the essential and supporting sites as **match states** of that
model, each with the residues allowed there. The match states were not typed: the build aligned each cited reference
protein (a UniProtKB entry pinned by entry and sequence version and by sequence key) to the model with HMMER's
``hmmalign`` (pyhmmer) and took the state its cited residue lands on, and a rule's tests show that every reference
passes and a copy with an essential residue mutated fails. Every residue is cited (M-CSA, a UniProtKB feature with its
evidence, or a paper by PubMed id); a rule that could not be sourced is listed in ``left_out``, never guessed.

The models come from the Pfam release of the installed InterProScan (decision 41: the release of the InterProScan run
BGC Annotate reads; Pfam 38.2 under InterProScan 6.0.3.0). ``funsuite setup --tools catalytic_integrity``
(:func:`bootstrap_catalytic_integrity`) copies the models the rules name, byte for byte, from that installation's
``data/pfam/<release>/pfam_a.hmm`` into the asset root ``FUNSUITE_CATALYTIC_INTEGRITY_DIR`` (default
``third_party/catalytic_integrity``) and refuses a model whose sha256 is not the pinned one; nothing is downloaded. A run
only verifies (:func:`check_catalytic_integrity_health`) and reads them (:func:`load_models`).
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

from .reporting import PipelineReporter
from .tool_assets import asset_root_hint, tool_asset_root

#: The ``funsuite setup`` tool, the pre-flight's name and the asset root's key (``FUNSUITE_CATALYTIC_INTEGRITY_DIR``).
TOOL = "catalytic_integrity"
#: The rules (package data).
RULES_FILE = "catalytic_rules.yaml"
#: What ``db_name`` of a row and the database of the tool run are called.
DATABASE_NAME = "catalytic_rules"
#: The installed files, in the asset root.
MODELS_FILE = "pfam_rules.hmm"
MANIFEST_FILE = "manifest.json"
#: A rule's status: only an ``active`` rule makes rows; a ``draft`` one is listed, never applied.
ACTIVE = "active"
DRAFT = "draft"
RULE_STATUSES = (ACTIVE, DRAFT)
#: The kinds of site a rule checks (the words of the rows and the spec, §16).
RULE_KINDS = ("catalytic", "catalytic_motif", "cofactor_ligand", "cofactor_attachment", "cofactor_binding_motif", "metal_ligand", "structural_metal")
#: The two kinds of integrity check (T820, spec §4.4): ``catalytic`` for an enzyme's catalytic residues and the ligands of
#: its active site, ``domain`` for the residues a non-enzyme domain needs (the zinc ligands of a DNA-binding domain). A
#: rule names its kind (``integrity_kind``), each row it makes carries it, and reconciliation gives the gene the kind of
#: the check that decided its label.
CATALYTIC_KIND = "catalytic"
DOMAIN_KIND = "domain"
INTEGRITY_KINDS = (CATALYTIC_KIND, DOMAIN_KIND)
#: How a gene's verdict for a model is read when the protein carries several copies of the model's domain (T821, spec §4.4):
#: ``most_severe`` (a variant copy is a finding about the protein: the modules of a synthetase) or ``best`` (one intact copy
#: suffices for the protein's function: a cited source says so for the family, the full-size ABC transporters whose first
#: nucleotide-binding site is degenerate, the arrays of C2H2 zinc fingers). Every copy is a row either way.
MOST_SEVERE_COPY = "most_severe"
BEST_COPY = "best"
COPY_READINGS = (MOST_SEVERE_COPY, BEST_COPY)
#: Pfam's licence (https://www.ebi.ac.uk/interpro/about/pfam/: the Pfam data are CC0).
PFAM_LICENCE = "CC0 1.0"
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (it needs InterProScan installed: 'funsuite setup --tools interproscan')."


class CatalyticRulesError(ValueError):
    """``catalytic_rules.yaml`` does not have the shape this module reads."""


@dataclass(frozen=True)
class Site:
    """One site of a rule on one model: a match state and the residues allowed there. ``essential``: a residue that is
    not one of ``residues`` makes the domain ``degraded`` (spec §4.4); a supporting site is recorded, never decisive."""

    id: str
    label: str
    essential: bool
    match_state: int
    residues: tuple[str, ...]
    residues_source: str
    #: A marker site selects the members of the model the rule is written for and judges none: a domain that does not hold an allowed residue at every
    #: marker site is outside the rule and is read ``not_assessed``, never ``degraded`` (the structural zinc cysteines that set the zinc-dependent
    #: alcohol dehydrogenases apart from the zinc-free enoyl reductases of the same Pfam model). A marker site is never essential.
    marker: bool = False


@dataclass(frozen=True)
class ModelRule:
    """A Pfam model a rule applies to, pinned, and the rule's sites on it. ``extent`` is the span of match states the
    rule's cited references align to (measured by the build): the part of the model a member of the family covers,
    against which a domain's coverage is measured (spec §16: Pfam's FMO-like model has 532 states and every reference,
    the yeast FMO included, aligns to its first ~220)."""

    accession: str
    version: str
    name: str
    length: int
    cksum: int
    sha256: str
    sites: tuple[Site, ...]
    extent: tuple[int, int] = (0, 0)
    #: T820: the reviewed UniProtKB entries (accessions) with a domain of the model that lacks an essential residue of the rule, as the
    #: curation measured them when the rule was written (``()`` for a rule whose members were not measured). A degraded row carries the
    #: list, and reconciliation keeps the E1 of a gene whose characterized reference is one of them (P16).
    members_without: tuple[str, ...] = ()

    @property
    def extent_length(self) -> int:
        return self.extent[1] - self.extent[0] + 1

    def site(self, site_id: str) -> Site:
        return next(site for site in self.sites if site.id == site_id)


@dataclass(frozen=True)
class Reference:
    """A cited reference protein of a rule, pinned, and its residue at each site of ``model`` (``C352``)."""

    uniprot: str
    entry_name: str
    organism: str
    entry_version: int
    sequence_version: int
    length: int
    seq_key: str
    model: str
    residues: Mapping[str, str]
    sources: tuple[Mapping[str, Any], ...]
    #: T821: the stretch of the reference (1-based inclusive) that is aligned to the model, for a reference that carries several
    #: copies of the domain (a C2H2 zinc-finger array): aligned whole, HMMER would pick one copy and, with a residue mutated,
    #: another. ``None``: the whole protein, as every reference written before.
    region: tuple[int, int] | None = None

    def stretch(self, sequence: str) -> tuple[str, int]:
        """The part of ``sequence`` that is aligned to the model and the position of its first residue (the annotator aligns each
        domain's own stretch the same way)."""
        if self.region is None:
            return sequence, 1
        return sequence[self.region[0] - 1 : self.region[1]], self.region[0]

    def position(self, site_id: str) -> int:
        return int(self.residues[site_id][1:])

    def residue(self, site_id: str) -> str:
        return self.residues[site_id][0]


@dataclass(frozen=True)
class Rule:
    """One rule: a family, its models with their sites, its cited references, its citations and its known
    exceptions."""

    id: str
    family: str
    kind: str
    status: str
    rationale: str
    models: tuple[ModelRule, ...]
    references: tuple[Reference, ...]
    citations: tuple[Mapping[str, Any], ...]
    exceptions: tuple[str, ...] = ()
    #: Which integrity check the rule is (T820): ``catalytic`` (an enzyme's catalysis) or ``domain`` (a non-enzyme domain).
    integrity_kind: str = CATALYTIC_KIND
    #: T821: how several copies of the domain on one protein are read (:data:`COPY_READINGS`).
    copies: str = MOST_SEVERE_COPY

    @property
    def active(self) -> bool:
        return self.status == ACTIVE


#: The ``curation_status`` a rule file may carry: ``reviewed`` (every rule was read, with the references it cites) or
#: ``proposed``. A file that names none reads ``proposed``.
RULES_STATUSES = ("proposed", "reviewed")


@dataclass(frozen=True)
class RuleSet:
    """The whole file: its version, its review status, the Pfam and InterProScan releases the models were pinned on, the
    rules and the rules the build left out (with the reason)."""

    version: str
    pfam_release: str
    interproscan: str
    aligner: str
    rules: tuple[Rule, ...]
    curation_status: str = "proposed"
    left_out: tuple[Mapping[str, Any], ...] = ()
    sha256: str = ""
    by_model: Mapping[str, tuple[Rule, ModelRule]] = field(default_factory=dict)

    def active_rules(self) -> tuple[Rule, ...]:
        return tuple(rule for rule in self.rules if rule.active)

    def active_models(self) -> dict[str, tuple[Rule, ModelRule]]:
        """The models of the active rules, by Pfam accession (``PF00067``)."""
        return {accession: pair for accession, pair in self.by_model.items() if pair[0].active}


def rules_path() -> Path:
    return Path(str(resources.files("funsuite_bgc_np") / "resources" / RULES_FILE))


@cache
def rules_sha256() -> str:
    return hashlib.sha256(rules_path().read_bytes()).hexdigest()


def _need(mapping: Mapping[str, Any], key: str, where: str) -> Any:
    if not isinstance(mapping, Mapping) or key not in mapping or mapping[key] in (None, ""):
        raise CatalyticRulesError(f"{RULES_FILE}: {where} has no {key!r}")
    return mapping[key]


def parse_rules(data: Mapping[str, Any], sha256: str = "") -> RuleSet:
    """The rules of a parsed ``catalytic_rules.yaml``, checked: every model belongs to one rule, every site of a model
    names allowed residues, every reference names a residue for each essential site of its model."""
    rules: list[Rule] = []
    by_model: dict[str, tuple[Rule, ModelRule]] = {}
    for raw in _need(data, "rules", "the file"):
        rule_id = str(_need(raw, "id", "a rule"))
        status = str(_need(raw, "status", rule_id))
        kind = str(_need(raw, "kind", rule_id))
        if status not in RULE_STATUSES:
            raise CatalyticRulesError(f"{RULES_FILE}: rule {rule_id} has the status {status!r} ({', '.join(RULE_STATUSES)})")
        if kind not in RULE_KINDS:
            raise CatalyticRulesError(f"{RULES_FILE}: rule {rule_id} has the kind {kind!r} ({', '.join(RULE_KINDS)})")
        integrity_kind = str(_need(raw, "integrity_kind", rule_id))
        if integrity_kind not in INTEGRITY_KINDS:
            raise CatalyticRulesError(f"{RULES_FILE}: rule {rule_id} has the integrity kind {integrity_kind!r} ({', '.join(INTEGRITY_KINDS)})")
        copies = str(_need(raw, "copies", rule_id))
        if copies not in COPY_READINGS:
            raise CatalyticRulesError(f"{RULES_FILE}: rule {rule_id} reads its copies as {copies!r} ({', '.join(COPY_READINGS)})")
        models = []
        for model in _need(raw, "models", rule_id):
            accession = str(_need(model, "accession", rule_id))
            sites = tuple(
                Site(
                    id=str(_need(site, "id", f"{rule_id}/{accession}")),
                    label=str(_need(site, "label", f"{rule_id}/{accession}")),
                    essential=bool(site.get("essential")),
                    match_state=int(_need(site, "match_state", f"{rule_id}/{accession}/{site.get('id')}")),
                    residues=tuple(str(r) for r in _need(site, "residues", f"{rule_id}/{accession}/{site.get('id')}")),
                    residues_source=str(site.get("residues_source") or ""),
                    marker=bool(site.get("marker")),
                )
                for site in _need(model, "sites", f"{rule_id}/{accession}")
            )
            if not any(site.essential for site in sites):
                raise CatalyticRulesError(f"{RULES_FILE}: {rule_id}/{accession} has no essential site")
            for site in sites:
                if site.marker and site.essential:
                    raise CatalyticRulesError(f"{RULES_FILE}: {rule_id}/{accession}/{site.id} is a marker site and an essential site: a marker selects the members of the model the rule reads, it never judges one")
            length = int(_need(model, "length", f"{rule_id}/{accession}"))
            extent = tuple(int(x) for x in _need(model, "extent", f"{rule_id}/{accession}"))
            if len(extent) != 2 or not 1 <= extent[0] <= extent[1] <= length:
                raise CatalyticRulesError(f"{RULES_FILE}: {rule_id}/{accession} has the extent {list(extent)}, not a span of 1-{length}")
            for site in sites:
                if not extent[0] <= site.match_state <= extent[1]:
                    raise CatalyticRulesError(f"{RULES_FILE}: {rule_id}/{accession}/{site.id} lies outside the model's extent {list(extent)}")
            models.append(
                ModelRule(
                    accession=accession,
                    version=str(_need(model, "version", f"{rule_id}/{accession}")),
                    name=str(_need(model, "name", f"{rule_id}/{accession}")),
                    length=length,
                    cksum=int(_need(model, "cksum", f"{rule_id}/{accession}")),
                    sha256=str(_need(model, "sha256", f"{rule_id}/{accession}")),
                    sites=sites,
                    extent=(extent[0], extent[1]),
                    members_without=tuple(str(accession) for accession in model.get("members_without") or ()),
                )
            )
        references = []
        for ref in raw.get("references") or ():
            accession = str(_need(ref, "uniprot", rule_id))
            model = str(_need(ref, "model", f"{rule_id}/{accession}"))
            references.append(
                Reference(
                    uniprot=accession,
                    entry_name=str(ref.get("entry_name") or ""),
                    organism=str(ref.get("organism") or ""),
                    entry_version=int(_need(ref, "entry_version", f"{rule_id}/{accession}")),
                    sequence_version=int(_need(ref, "sequence_version", f"{rule_id}/{accession}")),
                    length=int(_need(ref, "length", f"{rule_id}/{accession}")),
                    seq_key=str(_need(ref, "seq_key", f"{rule_id}/{accession}")),
                    model=model,
                    residues={str(k): str(v) for k, v in (_need(ref, "residues", f"{rule_id}/{accession}")).items()},
                    sources=tuple(dict(source) for source in ref.get("sources") or ()),
                    region=None if ref.get("region") is None else (int(ref["region"][0]), int(ref["region"][1])),
                )
            )
        rule = Rule(
            id=rule_id,
            family=str(_need(raw, "family", rule_id)),
            kind=kind,
            status=status,
            rationale=str(raw.get("rationale") or ""),
            models=tuple(models),
            references=tuple(references),
            citations=tuple(dict(citation) for citation in raw.get("citations") or ()),
            exceptions=tuple(str(text) for text in raw.get("exceptions") or ()),
            integrity_kind=integrity_kind,
            copies=copies,
        )
        model_ids = {model.accession for model in rule.models}
        for ref in rule.references:
            if ref.model not in model_ids:
                raise CatalyticRulesError(f"{RULES_FILE}: reference {ref.uniprot} of {rule_id} names the model {ref.model}, not one of the rule's")
            essential = {site.id for model in rule.models if model.accession == ref.model for site in model.sites if site.essential}
            missing = sorted(essential - set(ref.residues))
            if missing:
                raise CatalyticRulesError(f"{RULES_FILE}: reference {ref.uniprot} of {rule_id} gives no residue for {', '.join(missing)}")
        if rule.active and {ref.model for ref in rule.references} != model_ids:
            raise CatalyticRulesError(f"{RULES_FILE}: the active rule {rule_id} has a model without a cited reference")
        for model in rule.models:
            if model.accession in by_model:
                raise CatalyticRulesError(f"{RULES_FILE}: the model {model.accession} belongs to two rules")
            by_model[model.accession] = (rule, model)
        rules.append(rule)
    status = str(data.get("curation_status") or "proposed")
    if status not in RULES_STATUSES:
        raise CatalyticRulesError(f"{RULES_FILE}: curation_status is one of {', '.join(RULES_STATUSES)}, not {status!r}")
    return RuleSet(
        version=str(_need(data, "version", "the file")),
        pfam_release=str(_need(data, "pfam_release", "the file")),
        interproscan=str(_need(data, "interproscan", "the file")),
        aligner=str(data.get("aligner") or ""),
        rules=tuple(rules),
        curation_status=status,
        left_out=tuple(dict(entry) for entry in data.get("left_out") or ()),
        sha256=sha256,
        by_model=by_model,
    )


@cache
def load_rules() -> RuleSet:
    """The package's rules (``resources/catalytic_rules.yaml``)."""
    text = rules_path().read_text(encoding="utf-8")
    return parse_rules(yaml.safe_load(text), rules_sha256())


# --------------------------------------------------------------------------------------------------------------------
# HMMER3 model files: split by model, byte for byte


def split_models(lines: Iterator[bytes] | Sequence[bytes]) -> Iterator[tuple[str, bytes]]:
    """The models of an HMMER3 text file as ``(accession without version, model text)``, each model's text exactly the
    bytes from its ``HMMER3`` line to its ``//`` line. A model without an ``ACC`` line is skipped (Pfam's all have one)."""
    block: list[bytes] = []
    for line in lines:
        if line.startswith(b"HMMER3"):
            block = [line]
            continue
        if not block:
            continue
        block.append(line)
        if line.rstrip(b"\r\n") == b"//":
            accession = next((b.split()[1].decode("ascii") for b in block if b.startswith(b"ACC ")), None)
            if accession:
                yield accession.split(".")[0], b"".join(block)
            block = []


def model_header(text: bytes) -> dict[str, str]:
    """The header fields of one model's text (``NAME``, ``ACC``, ``LENG``, ``CKSUM`` ...), up to its ``HMM`` line."""
    fields: dict[str, str] = {}
    for line in text.splitlines():
        if line.startswith(b"HMM "):
            break
        parts = line.decode("ascii", errors="replace").split(None, 1)
        if len(parts) == 2 and parts[0].isupper():
            fields.setdefault(parts[0], parts[1].strip())
    return fields


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def pinned_models(rule_set: RuleSet | None = None) -> dict[str, ModelRule]:
    """Every model the rules name (active and draft), by accession: what setup installs."""
    rule_set = rule_set or load_rules()
    return {accession: model for accession, (_, model) in rule_set.by_model.items()}


def model_problems(text: bytes, pin: ModelRule) -> list[str]:
    """Why one model's text is not the pinned model (empty: it is)."""
    header = model_header(text)
    problems = []
    if header.get("ACC") != pin.version:
        problems.append(f"{pin.accession}: version {header.get('ACC')}, the rules pin {pin.version}")
    if header.get("LENG") != str(pin.length) or header.get("CKSUM") != str(pin.cksum):
        problems.append(f"{pin.accession}: length {header.get('LENG')} and checksum {header.get('CKSUM')}, the rules pin {pin.length} and {pin.cksum}")
    if _sha256(text) != pin.sha256:
        problems.append(f"{pin.accession}: the model's sha256 is not the pinned one")
    return problems


def catalytic_models_root() -> Path:
    """The asset root: ``FUNSUITE_CATALYTIC_INTEGRITY_DIR``, else ``third_party/catalytic_integrity``."""
    return tool_asset_root("catalytic_integrity")


def pfam_source_file(install_dir: str | Path, release: str) -> Path:
    """The Pfam models of an InterProScan 6 installation: ``data/pfam/<release>/pfam_a.hmm`` (the file the pipeline's
    Pfam process reads, ``FIND_DATABASES``; measured on 6.0.3.0)."""
    return Path(install_dir) / "data" / "pfam" / release / "pfam_a.hmm"


def _say(message: str, reporter: PipelineReporter | None) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(message)


def bootstrap_catalytic_integrity(reporter: PipelineReporter | None = None) -> Path:
    """``funsuite setup --tools catalytic_integrity``: copy the models the rules name from the installed InterProScan's
    Pfam release (``data/pfam/<release>/pfam_a.hmm``), refusing any whose text is not the pinned one, into the asset
    root with a manifest. Nothing is downloaded. An installation that is already complete for these rules is kept."""
    from .interproscan import find_interproscan, interproscan_install_record, interproscan_setup_hint

    root = catalytic_models_root()
    health = check_catalytic_integrity_health()
    rule_set = load_rules()
    pins = pinned_models(rule_set)
    if health.get("ready"):
        _say(f"{TOOL}: present in {root} ({len(pins)} Pfam {rule_set.pfam_release} models)", reporter)
        return root
    install = find_interproscan()
    if install is None:
        raise RuntimeError(f"{TOOL} copies its Pfam models from the installed InterProScan, which is not installed. {interproscan_setup_hint()}")
    record = interproscan_install_record(install) or {}
    installed_release = str((record.get("member_data") or {}).get("Pfam") or "")
    if installed_release and installed_release != rule_set.pfam_release:
        raise RuntimeError(
            f"The installed InterProScan ({install}) holds Pfam {installed_release}; the catalytic rules were written on Pfam "
            f"{rule_set.pfam_release} (src/funsuite_bgc_np/resources/{RULES_FILE}): rebuild the rules with "
            "resources/build_catalytic_rules.py before installing them."
        )
    source = pfam_source_file(install, rule_set.pfam_release)
    if not source.is_file():
        raise RuntimeError(f"{source} is missing: the Pfam data of the InterProScan installation is incomplete. {interproscan_setup_hint()}")
    _say(f"{TOOL}: copying {len(pins)} Pfam {rule_set.pfam_release} models from {source} into {root}", reporter)
    found: dict[str, bytes] = {}
    with open(source, "rb") as handle:
        for accession, text in split_models(handle):
            if accession in pins and accession not in found:
                found[accession] = text
                if len(found) == len(pins):
                    break
    missing = sorted(set(pins) - set(found))
    if missing:
        raise RuntimeError(f"{source} holds no model {', '.join(missing)}: it is not Pfam {rule_set.pfam_release}")
    problems = [problem for accession in sorted(found) for problem in model_problems(found[accession], pins[accession])]
    if problems:
        raise RuntimeError(f"{source} does not hold the pinned models ({'; '.join(problems)}); nothing was installed")
    root.mkdir(parents=True, exist_ok=True)
    data = b"".join(found[accession] for accession in sorted(found))
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        staged = Path(tmp)
        (staged / MODELS_FILE).write_bytes(data)
        manifest = {
            "tool": TOOL,
            "rules": f"src/funsuite_bgc_np/resources/{RULES_FILE}",
            "rules_sha256": rules_sha256(),
            "pfam_release": rule_set.pfam_release,
            "source": str(source),
            "interproscan": record.get("interproscan"),
            "models": [
                {"accession": pins[a].accession, "version": pins[a].version, "name": pins[a].name, "sha256": pins[a].sha256}
                for a in sorted(found)
            ],
            "models_file": MODELS_FILE,
            "models_sha256": _sha256(data),
            "licence": PFAM_LICENCE,
        }
        (staged / MANIFEST_FILE).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        for name in (MODELS_FILE, MANIFEST_FILE):
            os.replace(staged / name, root / name)
    _say(f"{TOOL}: {len(found)} Pfam {rule_set.pfam_release} models installed in {root}", reporter)
    return root


def installed_models_problems(root: Path | None = None, rule_set: RuleSet | None = None) -> tuple[list[str], dict[str, Any]]:
    """Why the installed models cannot serve these rules (empty: they can), and the manifest read."""
    root = root or catalytic_models_root()
    rule_set = rule_set or load_rules()
    models_file, manifest_file = root / MODELS_FILE, root / MANIFEST_FILE
    missing = [str(path) for path in (models_file, manifest_file) if not path.is_file()]
    if missing:
        return [f"The Pfam models of the catalytic rules are not installed ({', '.join(missing)} missing)"], {}
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{manifest_file} cannot be read ({exc})"], {}
    problems = []
    if manifest.get("pfam_release") != rule_set.pfam_release:
        problems.append(f"{root} holds Pfam {manifest.get('pfam_release')} models; the rules were written on Pfam {rule_set.pfam_release}")
    data = models_file.read_bytes()
    if manifest.get("models_sha256") != _sha256(data):
        problems.append(f"{models_file} is not the file its manifest records")
    installed = dict(split_models(data.splitlines(keepends=True)))
    for accession, pin in sorted(pinned_models(rule_set).items()):
        if accession not in installed:
            problems.append(f"{models_file} holds no {accession} ({pin.name}), a model of the rules")
            continue
        problems.extend(model_problems(installed[accession], pin))
    return problems, manifest


def check_catalytic_integrity_health() -> dict[str, Any]:
    """The pre-flight of the catalytic-integrity annotator: the rules parse, pyhmmer imports, and the installed models
    are exactly the pinned ones. Nothing runs and nothing is downloaded."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    try:
        import pyhmmer  # noqa: F401

        status["packages"]["pyhmmer"] = True
    except ImportError:
        status["packages"]["pyhmmer"] = False
        status["ready"] = False
        status["errors"].append("pyhmmer is not importable: it comes from environment.yml (conda env 'funsuite-bgc-np').")
    try:
        rule_set = load_rules()
    except (OSError, CatalyticRulesError, yaml.YAMLError) as exc:
        status["ready"] = False
        status["errors"].append(f"The catalytic rules cannot be read: {exc}")
        return status
    root = catalytic_models_root()
    problems, manifest = installed_models_problems(root, rule_set)
    status["assets"]["models"] = not problems
    if problems:
        status["ready"] = False
        status["errors"].append("; ".join(problems) + f". {SETUP_HINT}{asset_root_hint(TOOL)}")
    status["rules"] = {"active": len(rule_set.active_rules()), "draft": len(rule_set.rules) - len(rule_set.active_rules())}
    status["pfam_release"] = manifest.get("pfam_release")
    return status


def load_models(root: Path | None = None, accessions: Sequence[str] | None = None) -> dict[str, Any]:
    """The installed models as pyhmmer HMMs, by accession without version (all, or those named)."""
    from pyhmmer.plan7 import HMMFile

    path = (root or catalytic_models_root()) / MODELS_FILE
    wanted = set(accessions) if accessions is not None else None
    models: dict[str, Any] = {}
    with HMMFile(str(path)) as handle:
        for hmm in handle:
            accession = str(hmm.accession.decode() if isinstance(hmm.accession, bytes) else hmm.accession).split(".")[0]
            if wanted is None or accession in wanted:
                models[accession] = hmm
    return models
