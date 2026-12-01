"""The environments and databases the tools of a step ran with, captured at the step's pre-flight (T745).

``provenance.py`` (T645, T651) says which FunSuite code wrote each step's report. This module says what that code ran *with*: for each tool its pre-flight verified,

* the **environments** it runs in: the helper environment each ``FUNSUITE_<TOOL>_ENV`` variable names (``setup_envs.TOOL_ENVS``, ``SetupStep.env`` and ``helpers``),
  its resolved prefix and the spec fingerprint ``funsuite setup`` recorded in it (``<prefix>/share/funsuite/env-spec.sha256``, :func:`setup_envs.fingerprint_file`);
* the **databases** it reads: the asset root, its manifest file, the manifest's own sha256 and the release / version keys the manifest states (:data:`DATABASE_SOURCES`);
* the **versions** its health check probed, when it probed some (``check_tool_health(...)["versions"]``).

**It is captured where the pre-flight already is, never later.** ``setup_tools.ensure_tool_ready`` and ``ensure_tools_ready_with`` call :func:`note_verified` when a tool is
ready; the step then stamps the record of its own tools into the ``metadata`` of its report (:func:`stamp_step_toolchain`, called by ``provenance.stamp_step`` in the
place T651 stamps the code), exactly as it stamps its commit. Nothing is probed again at export, no tool is run, and the only reads are the few small files named above
(the environment variable, the fingerprint file, a manifest). A failure to read any of them is a reason in the record, never a failed pre-flight.

**What a step's record holds.** The tools verified in this process that the step lists (:func:`step_tools`: the tools ``required_tools_for_step`` names under every option), by
tool name, so a web job that verifies all five steps up front (one process) gives each step its own tools; a step run as its own process (the Chemical Structure and BGC
Annotate subprocesses of a web job, every Snakemake rule) records what that process verified. A step whose process verified nothing it lists, or whose tools have neither an
environment nor a database to record, has no ``toolchain`` key: "not recorded", never inferred, and a report written before T745 loads unchanged. A tool with no named
environment and no database manifest (a REST service, a composite check) is left out: the record is about environments and databases.

**A mining tool's own rule records its pre-flight (T748).** Under Snakemake the BGC Mining report is written by ``funsuite consolidate`` (the rule ``bgc_consolidation``), which verifies
the MIBiG search, BiG-SCAPE and CoreFinder; antiSMASH, f-BGM, FunBGCeX, CASSIS, icsBGC and starfish are verified in the processes of their own rules, which write no step report. Each of
those tools therefore writes what its pre-flight verified beside its results, when it has run (:func:`write_tool_record`, called by ``run_antismash``, ``run_fbgm``, ``run_funbgcex``,
``run_cassis``, ``run_icsbgc`` and ``run_starfish``: ``<tool dir>/`` :data:`TOOL_RECORD_FILE`), and the consolidation adds the record of every tool directory it read to its report's
``toolchain`` (:func:`add_recorded_tools`) for a tool its own process did not verify. Nothing is probed at consolidation time. The file is not ``*.json``: antiSMASH's directory is
globbed for ``*.json`` by the antiSMASH readers. A tool directory written before T748 has no such file: "not recorded", never inferred.

This module imports nothing of the package at load (``setup_tools`` imports it): the tables of the package are read inside the functions.
"""

from __future__ import annotations

import functools
import hashlib
import importlib
import json
import threading
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TOOLCHAIN_METHOD = "funsuite-heuristic:preflight-toolchain"
#: Where a step report keeps its record (``metadata.toolchain``).
TOOLCHAIN_KEY = "toolchain"
#: Where the dataset (the server's merge) lists the record of each step's report, by step id (``metadata.step_toolchain``).
STEP_TOOLCHAIN_KEY = "step_toolchain"
#: The file a mining tool writes beside its results with what its pre-flight verified (T748): one JSON object (``method`` and a ``ToolchainTool``). Not ``*.json`` on purpose (see the module text).
TOOL_RECORD_FILE = "funsuite_toolchain.record"

#: The manifest values worth copying beside its sha256 are scalars: a name, a release, a date, a count.
_SCALAR = (str, int, float, bool)


# ----- where each database says what it is -----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class DatabaseSource:
    """One database (or model set) a tool reads, as ``funsuite setup`` records it.

    ``root`` is the name of a function of ``module`` that returns the asset root (called with ``root_args``); ``manifest`` is the name of a constant of ``module`` that holds
    the manifest's file name, or, when ``module`` has no such constant, the file name itself. ``versions`` are the keys of the manifest whose scalar values are copied verbatim
    (the manifest's own words for its release, snapshot or version; a key it does not state is left out).
    """

    name: str
    module: str
    root: str
    manifest: str
    versions: tuple[str, ...] = ()
    root_args: tuple[str, ...] = ()

    def resolve(self) -> tuple[Path, str]:
        """``(root, manifest file name)`` as the package would resolve them now."""
        module = importlib.import_module(self.module, package=__package__)
        root = getattr(module, self.root)(*self.root_args)
        name = getattr(module, self.manifest, self.manifest)
        return Path(root), str(name)


def _source(name: str, module: str, root: str, manifest: str, *versions: str, root_args: tuple[str, ...] = ()) -> DatabaseSource:
    return DatabaseSource(name, f".{module}", root, manifest, versions, root_args)


#: The databases of each tool the pre-flight names, by tool. A tool with none (a REST service, a model set with no manifest) is absent. ``tests/test_toolchain.py`` resolves every
#: entry, so a renamed root function or manifest constant fails there instead of silently dropping a database from the record.
DATABASE_SOURCES: dict[str, tuple[DatabaseSource, ...]] = {
    "mibig_blast": (_source("KnownClusterBlast MIBiG", "kcb_mibig5", "database_dir", "MANIFEST_FILE", "release", "release_label", "database_version"),),
    "kcb_mibig5": (_source("KnownClusterBlast MIBiG", "kcb_mibig5", "database_dir", "MANIFEST_FILE", "release", "release_label", "database_version"),),
    "bigscape": (_source("MIBiG reference set", "bigscape", "mibig_asset_root", "MIBIG_MANIFEST_FILE", "mibig_version"),),
    "refhits": (_source("characterized-reference databases", "refhits_db", "refhits_root", "MANIFEST_FILE", "builder_version", "diamond_version"),),
    "taxdump": (_source("NCBI Taxonomy", "taxonomy", "taxdump_root", "MANIFEST_FILE", "snapshot_date"),),
    "enzyme": (_source("ExPASy ENZYME", "ec_nomenclature", "enzyme_root", "MANIFEST_FILE", "release"),),
    "go": (_source("Gene Ontology", "go_ontology", "go_root", "MANIFEST_FILE", "release", "data_version"),),
    "eggnog": (_source("eggNOG", "eggnog", "eggnog_root", "MANIFEST_FILE", "database_release", "data_release", "eggnog_mapper"),),
    "kofamscan": (_source("KOfam", "kofamscan", "kofamscan_root", "MANIFEST_FILE", "database_release", "kofamscan"),),
    "dbcan": (_source("dbCAN", "dbcan", "dbcan_root", "MANIFEST_FILE", "database_release", "run_dbcan"),),
    "cupp": (_source("CUPP library", "cupp", "cupp_root", "MANIFEST_FILE", "cupp", "library_version"),),
    "merops": (_source("MEROPS", "merops_db", "merops_root", "MANIFEST_FILE", "release"),),
    "tcdb": (_source("TCDB", "tcdb_db", "tcdb_root", "MANIFEST_FILE", "snapshot_date"),),
    "hitec": (_source("HIT-EC", "hitec", "hitec_root", "HITEC_MANIFEST", "version", "tag"),),
    "contp": (_source("ConTP", "contp", "contp_root", "CONTP_MANIFEST", "version", "tag"),),
    "effectorp": (_source("EffectorP", "effectorp", "effectorp_root", "EFFECTORP_MANIFEST", "version", "release_tag"),),
    "localizer": (_source("LOCALIZER", "localizer", "localizer_root", "LOCALIZER_MANIFEST", "version", "release_tag"),),
    "funvfpred": (_source("FunVFPred", "funvfpred", "funvfpred_root", "FUNVFPRED_MANIFEST", "version"),),
    "baktfold": (_source("Baktfold database and ProstT5", "baktfold", "baktfold_root", "BAKTFOLD_MANIFEST", "database_version", "baktfold_version"),),
    "baktfold_labels": (_source("Baktfold label tables (InterPro, Pfam)", "baktfold_labels", "labels_root", "MANIFEST", "interpro_release", "pfam_release"),),
    "phibase": (_source("PHI-base", "phibase_db", "phibase_root", "MANIFEST_FILE", "release", "release_tag"),),
    "pfam": (_source("Pfam", "pfam_db", "pfam_root", "MANIFEST_FILE", "release"),),
    "busco_lineages": (_source("BUSCO lineages", "busco_lineages", "busco_lineages_root", "MANIFEST_FILE", "release"),),
    "catalytic_integrity": (_source("catalytic-site models", "catalytic_rules", "catalytic_models_root", "MANIFEST_FILE", "pfam_release"),),
    "tf_known_regulators": (_source("known regulators", "tf_known_regulators", "known_regulators_root", "MANIFEST_FILE"),),
    "interproscan": (_source("InterProScan", "interproscan", "interproscan_dir", "INTERPROSCAN_INSTALL_RECORD", "interproscan", "interpro", "execution"),),
    "signalp6": (_source("SignalP 6", "licensed_tools", "package_root", "MANIFEST_NAME", "version", root_args=("signalp6",)),),
    "phobius": (_source("Phobius", "licensed_tools", "package_root", "MANIFEST_NAME", "version", root_args=("phobius",)),),
    "deeploc2": (_source("DeepLoc 2.1", "licensed_tools", "package_root", "MANIFEST_NAME", "version", root_args=("deeploc2",)),),
    "targetp": (_source("TargetP 2.0", "licensed_tools", "package_root", "MANIFEST_NAME", "version", root_args=("targetp",)),),
    "annevo": (_source("ANNEVO model", "gene_prediction.annevo", "annevo_root", "ANNEVO_MANIFEST", "version", "tag"),),
    "tiberius": (_source("Tiberius model", "gene_prediction.tiberius", "tiberius_root", "TIBERIUS_MANIFEST", "version", "tag"),),
    "vipsania": (_source("Vipsania model", "gene_prediction.vipsania", "vipsania_root", "VIPSANIA_MANIFEST", "version", "tag"),),
    "helixer": (_source("Helixer model", "gene_prediction.helixer", "helixer_root", "HELIXER_MANIFEST", "version", "tag"),),
    "orthodb_pezizomycotina": (_source("OrthoDB", "gene_prediction.evidence_sets", "orthodb_root", "ORTHODB_MANIFEST", "release"),),
    "gene_evidence": (_source("gene-evidence set", "gene_prediction.evidence_sets", "evidence_root", "EVIDENCE_MANIFEST", "policy_version"),),
    "curated_bgc": (_source("curated BGC tables", "curated_bgc.build", "curated_bgc_root", "MANIFEST_FILE", "builder_version", "schema_version"),),
}


# ----- reading one tool's environments and databases ------------------------------------------------------------------------------------


def _sha256_of(path: Path) -> str | None:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError:
        return None
    return digest.hexdigest()


def _scalars(manifest: Any, keys: Iterable[str]) -> dict[str, Any]:
    """The scalar values of ``keys`` the manifest states, verbatim; a key it lacks or holds as a structure is left out."""
    if not isinstance(manifest, Mapping):
        return {}
    return {key: manifest[key] for key in keys if isinstance(manifest.get(key), _SCALAR)}


def database_record(source: DatabaseSource) -> dict[str, Any] | None:
    """One database's record, or ``None`` when its asset root has no manifest (the tool is not installed there, or the manifest is not a file): nothing is made up."""
    root, manifest_name = source.resolve()
    manifest_path = root / manifest_name
    if not manifest_path.is_file():
        return None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = None
    return {
        "name": source.name,
        "root": str(root),
        "manifest": manifest_name,
        "manifest_sha256": _sha256_of(manifest_path),
        "versions": _scalars(manifest, source.versions),
    }


def environment_records(tool: str) -> list[dict[str, Any]]:
    """The named environments ``tool`` runs in (its ``SetupStep.env`` and ``helpers`` that have a ``FUNSUITE_<TOOL>_ENV`` variable), each with the prefix the variable
    names now and the spec fingerprint ``funsuite setup`` recorded in it. ``prefix`` is ``None`` where the variable is not set (the tool then runs in the running environment
    and the record names the variable it would have read); an optional environment (licensed, native-only) whose variable is not set is left out, because it does not exist
    on this installation. ``spec_sha256`` is ``None`` for an environment created before setup recorded fingerprints."""
    from .setup_envs import TOOL_ENVS, fingerprint_file
    from .setup_tools import SETUP_STEP_BY_TOOL
    from .tool_envs import env_prefix

    step = SETUP_STEP_BY_TOOL.get(tool)
    if step is None:
        return []
    keys = list(dict.fromkeys([*([step.env] if step.env else []), *step.helpers]))
    records: list[dict[str, Any]] = []
    for key in keys:
        spec = TOOL_ENVS.get(key)
        if spec is None or not spec.variable:
            continue
        prefix = env_prefix(spec.variable)
        if prefix is None and (spec.licensed or spec.native_only):
            continue
        fingerprint: str | None = None
        spec_file: str | None = None
        if prefix is not None:
            try:
                recorded = fingerprint_file(prefix).read_text(encoding="utf-8").split()
            except OSError:
                recorded = []
            if recorded:
                fingerprint = recorded[0]
                spec_file = recorded[1] if len(recorded) > 1 else None
        records.append({"variable": spec.variable, "prefix": None if prefix is None else str(prefix), "spec_sha256": fingerprint, "spec_file": spec_file})
    return records


def capture(tool: str, health: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The record of one tool whose pre-flight just passed: ``tool``, ``environments``, ``databases`` and ``versions`` (what its health check probed, ``None`` when it probed none).

    Never raises: a read that fails leaves its list empty and puts the reason in ``problems``."""
    problems: list[str] = []
    try:
        environments = environment_records(tool)
    except Exception as exc:  # a run is never failed by its provenance
        environments = []
        problems.append(f"environments: {exc}")
    databases: list[dict[str, Any]] = []
    for source in DATABASE_SOURCES.get(tool, ()):
        try:
            record = database_record(source)
        except Exception as exc:
            problems.append(f"{source.name}: {exc}")
            continue
        if record is not None:
            databases.append(record)
    probed = health.get("versions") if isinstance(health, Mapping) else None
    versions = {str(key): str(value) for key, value in probed.items() if value} if isinstance(probed, Mapping) else {}
    entry: dict[str, Any] = {"tool": tool, "environments": environments, "databases": databases, "versions": versions or None}
    if problems:
        entry["problems"] = problems
    return entry


# ----- the process's record of what its pre-flight verified -------------------------------------------------------------------------------

_lock = threading.Lock()
_verified: dict[str, dict[str, Any]] = {}


def reset() -> None:
    """Forget what this process verified: a web job starts from nothing, and a unit test does not inherit another's pre-flight."""
    with _lock:
        _verified.clear()


def note_verified(tool: str, health: Mapping[str, Any] | None = None) -> None:
    """Record ``tool`` as verified now (called by the pre-flight when it passes). A later pre-flight of the same tool replaces the entry. Never raises."""
    name = tool.lower().strip()
    try:
        entry = capture(name, health)
    except Exception:  # a run is never failed by its provenance
        return
    with _lock:
        _verified[name] = entry


def verified_tools() -> dict[str, dict[str, Any]]:
    """A copy of what this process verified, by tool name (for tests and diagnosis)."""
    with _lock:
        return {tool: dict(entry) for tool, entry in _verified.items()}


def write_tool_record(tool_dir: str | Path, tool: str) -> Path | None:
    """Write what this process's pre-flight verified for ``tool`` beside its results (T748): ``<tool_dir>/`` :data:`TOOL_RECORD_FILE`, once the tool has run.

    ``None`` (nothing written) when this process verified no such tool, or it has nothing to record (no environment, database or probed version): an unverified tool gets no record,
    and an earlier record stays as it is. Never raises: a run is never failed by its provenance."""
    name = tool.lower().strip()
    try:
        with _lock:
            entry = _verified.get(name)
        if entry is None or not (entry["environments"] or entry["databases"] or entry["versions"]):
            return None
        path = Path(tool_dir) / TOOL_RECORD_FILE
        path.write_text(json.dumps({"method": TOOLCHAIN_METHOD, **entry}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return path
    except Exception:
        return None


def read_tool_record(tool_dir: str | Path) -> dict[str, Any] | None:
    """The record a mining tool wrote beside its results (:func:`write_tool_record`), as the ``ToolchainTool`` entry of a step's ``toolchain``, or ``None`` when the directory has no
    such file (written before T748: "not recorded") or the file is not a valid record. Never raises."""
    from .consolidation.models import ToolchainTool  # imported here: the models import this module's method label

    try:
        data = json.loads((Path(tool_dir) / TOOL_RECORD_FILE).read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("method") != TOOLCHAIN_METHOD:
            return None
        entry = ToolchainTool.model_validate({key: value for key, value in data.items() if key != "method"}).model_dump(mode="json")
    except Exception:
        return None
    if not entry["problems"]:  # the in-process entry (capture) carries the key only when a read failed
        del entry["problems"]
    return entry


def add_recorded_tools(metadata: dict[str, Any], step: str, records: Iterable[Mapping[str, Any] | None]) -> None:
    """Add to a report's ``metadata`` the tools of ``step`` whose own rule recorded their pre-flight (T748; ``records`` from :func:`read_tool_record`) and that this process did not verify.

    A tool this process verified keeps its own entry (what the consolidation's pre-flight saw is the freshest); a record of a tool that is not one of ``step``'s, or that has nothing to
    record, is left out. The ``toolchain`` stays sorted by tool name, as :func:`step_toolchain` writes it, and a report with no such record gains no key."""
    universe = step_tools(step)
    current = metadata.get(TOOLCHAIN_KEY)
    tools = [dict(entry) for entry in current.get("tools", [])] if isinstance(current, Mapping) else []
    have = {entry["tool"] for entry in tools}
    added = False
    for record in records:
        if not record or record["tool"] in have or record["tool"] not in universe:
            continue
        if not (record["environments"] or record["databases"] or record["versions"]):
            continue
        tools.append(dict(record))
        have.add(record["tool"])
        added = True
    if added:
        metadata[TOOLCHAIN_KEY] = {"method": TOOLCHAIN_METHOD, "tools": sorted(tools, key=lambda entry: entry["tool"])}


# ----- which tools belong to which step ---------------------------------------------------------------------------------------------------


@functools.lru_cache(maxsize=1)
def _step_universe() -> dict[str, frozenset[str]]:
    """The tools each step can call under any option (``required_tools_for_step`` with every switch on), so that the record of a step holds the tools it ran and no other step's."""
    from .base import STEP_TOOL_ORDER
    from .bgc_annotate.annotator import ANNOTATORS
    from .pipeline_steps import (
        BGC_ANNOTATE,
        BGC_MINING,
        BIOACTIVITY_PROPERTIES,
        CHEMICAL_CLASSIFICATION,
        CHEMICAL_STRUCTURE,
        GENE_PREDICTION,
    )
    from .setup_tools import required_tools_for_consolidation, required_tools_for_step

    annotate: set[str] = set()
    for annotator in ANNOTATORS.values():
        annotate.update(annotator.required_tools)
        annotate.update(annotator.optional_licensed_tools)
    return {
        GENE_PREDICTION: frozenset(required_tools_for_step(GENE_PREDICTION, strategy="combined", host_models=True)),
        BGC_MINING: frozenset({*STEP_TOOL_ORDER[BGC_MINING], *required_tools_for_consolidation(run_corefinder=True)}),
        BGC_ANNOTATE: frozenset(annotate),
        CHEMICAL_STRUCTURE: frozenset(required_tools_for_step(CHEMICAL_STRUCTURE, paras=True)),
        CHEMICAL_CLASSIFICATION: frozenset(required_tools_for_step(CHEMICAL_CLASSIFICATION, bgc_mac=True, chamois=True)),
        BIOACTIVITY_PROPERTIES: frozenset(required_tools_for_step(BIOACTIVITY_PROPERTIES, deeppk=True)),
    }


def step_tools(step: str) -> frozenset[str]:
    """The tools ``step`` can call under any option (empty for a name that is no step)."""
    return _step_universe().get(step, frozenset())


def step_toolchain(step: str) -> dict[str, Any] | None:
    """The record of ``step``'s tools that this process verified, ``{"method", "tools"}`` with the tools by name, or ``None`` when it verified none that has an environment, a database
    or a probed version to record ("not recorded")."""
    universe = step_tools(step)
    with _lock:
        tools = [entry for name, entry in sorted(_verified.items()) if name in universe and (entry["environments"] or entry["databases"] or entry["versions"])]
    if not tools:
        return None
    return {"method": TOOLCHAIN_METHOD, "tools": [dict(entry) for entry in tools]}


def toolchain_record(step: str) -> dict[str, Any]:
    """``{TOOLCHAIN_KEY: record}`` for a step report's ``metadata``, or ``{}`` when the step has none (a dict literal spreads it: ``**toolchain_record(step)``). Never raises."""
    try:
        record = step_toolchain(step)
    except Exception:  # a run is never failed by its provenance
        return {}
    return {} if record is None else {TOOLCHAIN_KEY: record}


def stamp_step_toolchain(metadata: dict[str, Any], step: str) -> None:
    """Add the record of ``step``'s tools to a report's ``metadata`` (T745), in the place the step stamps its code (``provenance.stamp_step``)."""
    metadata.update(toolchain_record(step))


def step_toolchain_of(metadata: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The record a step report holds in its ``metadata``, or ``None`` for a report written before T745 ("not recorded", never inferred)."""
    record = metadata.get(TOOLCHAIN_KEY) if isinstance(metadata, Mapping) else None
    return dict(record) if isinstance(record, Mapping) else None


# ----- the run block ------------------------------------------------------------------------------------------------------------------------


def run_block_parts(by_step: Mapping[str, Any] | None) -> dict[str, Any]:
    """``environments`` and ``databases`` of the manifest's ``run`` block, from the step records a dataset holds (``by_step``: step id to ``StepToolchain``-shaped mapping).

    Each environment (by variable, prefix and fingerprint) and each database (by root, manifest and manifest sha256) appears once, with the ``tools`` that used it and the
    ``steps`` that recorded it, in pipeline order. Both are ``None`` when no step recorded a toolchain ("not recorded")."""
    if not isinstance(by_step, Mapping) or not by_step:
        return {"environments": None, "databases": None}
    from .pipeline_steps import STEP_IDS

    def rank(step: str) -> int:
        return STEP_IDS.index(step) if step in STEP_IDS else len(STEP_IDS)

    environments: dict[tuple[Any, ...], dict[str, Any]] = {}
    databases: dict[tuple[Any, ...], dict[str, Any]] = {}
    for step in sorted(by_step, key=rank):
        record = by_step[step]
        for tool in (record.get("tools") if isinstance(record, Mapping) else None) or []:
            if not isinstance(tool, Mapping):
                continue
            name = str(tool.get("tool"))
            for env in tool.get("environments") or []:
                key = (env.get("variable"), env.get("prefix"), env.get("spec_sha256"))
                item = environments.setdefault(key, {**{k: env.get(k) for k in ("variable", "prefix", "spec_sha256", "spec_file")}, "tools": [], "steps": []})
                _add(item["tools"], name)
                _add(item["steps"], step)
            for db in tool.get("databases") or []:
                key = (db.get("root"), db.get("manifest"), db.get("manifest_sha256"))
                item = databases.setdefault(
                    key, {**{k: db.get(k) for k in ("name", "root", "manifest", "manifest_sha256")}, "versions": dict(db.get("versions") or {}), "tools": [], "steps": []}
                )
                _add(item["tools"], name)
                _add(item["steps"], step)
    return {
        "environments": [{**item, "tools": sorted(item["tools"])} for item in environments.values()],
        "databases": [{**item, "tools": sorted(item["tools"])} for item in databases.values()],
    }


def _add(values: list[str], value: str) -> None:
    if value not in values:
        values.append(value)

