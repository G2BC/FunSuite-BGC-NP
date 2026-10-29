"""The known fungal regulators the transcription-factor annotator searches with DIAMOND (T276; spec ``docs/bgc_annotate.md``
§15).

``resources/tf/known_regulators.tsv`` (package data, written by ``resources/tf/build_tf_resources.py``) lists the
UniProtKB entries of the annotation pack's seed regulators (AflR, AflS/AflJ, GliZ, LovE, Tri6, Tri10, Fum21, LaeA, VeA,
VelB, CreA, PacC, AreA) that a recorded rule keeps, and the one entry a board decision adds (LovE's Q9Y7D3, decision 42,
card T331), each pinned by accession, entry version, sequence version and sequence key (spec §1.5); no sequence is
committed. ``funsuite setup --tools tf_known_regulators``
(:func:`bootstrap_tf_known_regulators`) downloads exactly those entries from UniSave, refuses any whose sequence key is
not the pinned one, and builds the DIAMOND database with the DIAMOND of ``funsuite-mibig-blast``
(``FUNSUITE_MIBIG_BLAST_ENV``) in the asset root ``FUNSUITE_TF_KNOWN_REGULATORS_DIR`` (default
``third_party/tf_known_regulators``). A run only verifies (:func:`check_tf_known_regulators_health`) and searches
(:class:`KnownRegulatorSearch`): nothing is downloaded or built at run time.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import tempfile
import urllib.request
from dataclasses import dataclass
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any

from .annotation_contract import NoUsableTranslation, sequence_key
from .mibig_blast import MIBIG_BLAST_ENV_FILE, MIBIG_BLAST_ENV_NAME, MIBIG_BLAST_ENV_VAR, diamond_build_problem, resolve_binary
from .reporting import PipelineReporter, TimeLimit, run_process
from .tool_assets import asset_root_hint, tool_asset_root
from .tool_envs import env_bin_dir, unset_variable_note

#: The ``funsuite setup`` tool, the pre-flight's name and the asset root's key (``FUNSUITE_TF_KNOWN_REGULATORS_DIR``).
TOOL = "tf_known_regulators"
#: The package data file.
REGULATORS_FILE = "known_regulators.tsv"
#: Its columns, in order (``build_tf_resources.py`` writes them).
KNOWN_REGULATOR_COLUMNS: tuple[str, ...] = (
    "seed",
    "regulator_class",
    "uniprot_acc",
    "entry_name",
    "entry_version",
    "sequence_version",
    "length",
    "seq_key",
    "gene_names",
    "protein_name",
    "organism",
    "taxon_id",
    "citation",
    "query",
    "selection",
    "reason",
    "curation_status",
)
INCLUDED = "included"
#: The installed files, in the asset root.
FASTA_FILE = "known_regulators.faa"
DATABASE_PREFIX = "known_regulators"
DATABASE_FILE = f"{DATABASE_PREFIX}.dmnd"
MANIFEST_FILE = "manifest.json"
#: What ``db_name`` of a row and the database of the tool run are called.
DATABASE_NAME = "tf_known_regulators"
#: UniSave answers an entry at one of its versions (``build_tf_resources.py`` pinned it).
UNISAVE_FASTA = "https://rest.uniprot.org/unisave/{accession}?format=fasta&versions={version}"
#: UniProtKB's licence (https://ftp.uniprot.org/pub/databases/uniprot/LICENSE).
UNIPROT_LICENCE = "CC BY 4.0"
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (nothing is downloaded or built at run time)."

#: DIAMOND's own table of a chunk, kept unchanged in ``bgc_annotate/raw/transcription_factors/<chunk>/`` (spec §2.1).
DIAMOND_TABLE = "diamond_known_regulators.tsv"
#: DIAMOND blastp's tabular columns this module reads, in this order (``--outfmt 6`` with keywords, DIAMOND 2.2.8's help).
DIAMOND_COLUMNS: tuple[str, ...] = (
    "qseqid",
    "sseqid",
    "pident",
    "length",
    "qlen",
    "slen",
    "qstart",
    "qend",
    "sstart",
    "send",
    "evalue",
    "bitscore",
)
#: DIAMOND's sensitivity, E-value and number of targets of the search (DIAMOND wiki, "3. Command line options", read
#: 2026-10-20). ``--very-sensitive``: "designed for best sensitivity including the twilight zone range of <40% identity"
#: (the default mode is "designed for finding hits of >60% identity"; the identities sought start at 40 %, and the
#: database holds a few dozen proteins). ``--max-target-seqs 0``: "will report all targets for which alignments were
#: found" (measured with DIAMOND 2.2.8: 69 targets per query against a database holding each regulator three times, 25
#: with the default), so the best entry of each regulator is chosen from all of them. ``--evalue`` is DIAMOND's own
#: default (0.001), written out.
DIAMOND_SENSITIVITY = "--very-sensitive"
DIAMOND_EVALUE = "0.001"
DIAMOND_MAX_TARGETS = "0"


@dataclass(frozen=True)
class KnownRegulator:
    """One included row of ``known_regulators.tsv``."""

    seed: str
    regulator_class: str
    accession: str
    entry_version: str
    sequence_version: str
    length: int
    seq_key: str
    protein_name: str
    organism: str
    taxon_id: str
    citation: str


def regulators_path() -> Path:
    return Path(str(resources.files("funsuite_bgc_np") / "resources" / "tf" / REGULATORS_FILE))


@cache
def list_sha256() -> str:
    """The sha256 of the committed list: the manifest of an installed database names the list it was built from."""
    return hashlib.sha256(regulators_path().read_bytes()).hexdigest()


@cache
def load_known_regulators() -> tuple[KnownRegulator, ...]:
    """The included regulators, in the file's order."""
    with regulators_path().open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != KNOWN_REGULATOR_COLUMNS:
            raise ValueError(f"{REGULATORS_FILE} does not have the columns {', '.join(KNOWN_REGULATOR_COLUMNS)}")
        rows = list(reader)
    return tuple(
        KnownRegulator(
            seed=row["seed"],
            regulator_class=row["regulator_class"],
            accession=row["uniprot_acc"],
            entry_version=row["entry_version"],
            sequence_version=row["sequence_version"],
            length=int(row["length"]),
            seq_key=row["seq_key"],
            protein_name=row["protein_name"],
            organism=row["organism"],
            taxon_id=row["taxon_id"],
            citation=row["citation"],
        )
        for row in rows
        if row["selection"] == INCLUDED
    )


def regulators_by_accession() -> dict[str, KnownRegulator]:
    return {regulator.accession: regulator for regulator in load_known_regulators()}


def known_regulators_root() -> Path:
    """The asset root (``FUNSUITE_TF_KNOWN_REGULATORS_DIR``, else ``third_party/tf_known_regulators``)."""
    return tool_asset_root("tf_known_regulators")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _fasta(path: Path) -> list[tuple[str, str]]:
    records: list[tuple[str, list[str]]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(">"):
            records.append((line[1:].split()[0], []))
        elif records:
            records[-1][1].append(line.strip())
    return [(name, "".join(parts)) for name, parts in records]


# --------------------------------------------------------------------------------------------------------------------
# DIAMOND


def diamond_problem() -> str | None:
    """Why DIAMOND cannot run (``None``: it can). It is ``funsuite-mibig-blast``'s, reached through
    ``FUNSUITE_MIBIG_BLAST_ENV`` from any funsuite environment."""
    if resolve_binary("diamond"):
        return None
    env_bin = env_bin_dir(MIBIG_BLAST_ENV_VAR)
    if env_bin is not None:
        return (
            f"{MIBIG_BLAST_ENV_VAR} names {env_bin}, which lacks 'diamond'. Point it at the prefix (or bin/) of the conda "
            f"env '{MIBIG_BLAST_ENV_NAME}' created from {MIBIG_BLAST_ENV_FILE}. Nothing is installed at run time."
        )
    return (
        f"DIAMOND ('diamond') was not found in this environment and {MIBIG_BLAST_ENV_VAR} is not set. The known-regulator "
        f"search of the transcription_factors annotator needs it: DIAMOND lives in the conda env '{MIBIG_BLAST_ENV_NAME}' "
        f"({MIBIG_BLAST_ENV_FILE}), which 'funsuite setup' creates and stores in "
        f"{MIBIG_BLAST_ENV_VAR}.{unset_variable_note(MIBIG_BLAST_ENV_VAR)} Nothing is installed at run time."
    )


def diamond_version(limit: TimeLimit) -> str:
    """DIAMOND's version, as ``diamond version`` prints it (``diamond version 2.2.8`` -> ``2.2.8``)."""
    binary = resolve_binary("diamond")
    if not binary:
        raise RuntimeError(str(diamond_problem()))
    result = run_process([binary, "version"], limit=limit, capture_output=True, text=True, check=False)
    found = re.search(r"diamond version (\S+)", f"{result.stdout}\n{result.stderr}")
    if result.returncode != 0 or not found:
        raise RuntimeError(f"'diamond version' gave no version (exit {result.returncode}): {(result.stderr or '').strip()[-300:]}")
    return found.group(1)


def blastp_command(binary: str, database: Path, query: Path, out: Path, tmp: Path, threads: int) -> list[str]:
    return [
        binary,
        "blastp",
        "--db",
        str(database),
        "--query",
        str(query),
        "--out",
        str(out),
        "--outfmt",
        "6",
        *DIAMOND_COLUMNS,
        DIAMOND_SENSITIVITY,
        "--evalue",
        DIAMOND_EVALUE,
        "--max-target-seqs",
        DIAMOND_MAX_TARGETS,
        "--threads",
        str(max(1, int(threads))),
        "--tmpdir",
        str(tmp),
        "--compress",
        "0",
        "--quiet",
    ]


def parse_hits(text: str) -> list[dict[str, Any]]:
    """The rows of :data:`DIAMOND_COLUMNS` tabular output, typed, in DIAMOND's order."""
    hits = []
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != len(DIAMOND_COLUMNS):
            raise ValueError(f"DIAMOND wrote {len(parts)} columns, not {len(DIAMOND_COLUMNS)}: {line[:200]!r}")
        hit: dict[str, Any] = dict(zip(DIAMOND_COLUMNS, parts, strict=True))
        for key in ("length", "qlen", "slen", "qstart", "qend", "sstart", "send"):
            hit[key] = int(hit[key])
        for key in ("pident", "evalue", "bitscore"):
            hit[key] = float(hit[key])
        hits.append(hit)
    return hits


class KnownRegulatorSearch:
    """DIAMOND blastp of a chunk's proteins against the installed database of known regulators."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = root or known_regulators_root()

    @property
    def database(self) -> Path:
        return self.root / DATABASE_FILE

    def version(self, limit: TimeLimit) -> str:
        return diamond_version(limit)

    def database_record(self) -> dict[str, Any]:
        """What the run records of the installed database (the tool run's database and the cache key)."""
        manifest = json.loads((self.root / MANIFEST_FILE).read_text(encoding="utf-8"))
        return {
            "name": DATABASE_NAME,
            "list_sha256": manifest["list_sha256"],
            "fasta_sha256": manifest["fasta_sha256"],
            "entries": manifest["entries"],
        }

    def search(self, query: Path, workdir: Path, threads: int, limit: TimeLimit) -> tuple[list[dict[str, Any]], list[str]]:
        """Run DIAMOND on ``query`` (FASTA named by sequence key); its table is kept in ``workdir`` as
        :data:`DIAMOND_TABLE`. Returns the hits and the command line as the tool run records it (the chunk's own files
        named by placeholders, so the record does not depend on where the chunk ran)."""
        binary = resolve_binary("diamond")
        if not binary:
            raise RuntimeError(str(diamond_problem()))
        out = workdir / DIAMOND_TABLE
        with tempfile.TemporaryDirectory(dir=workdir) as tmp:
            command = blastp_command(binary, self.database, query, out, Path(tmp), threads)
            result = run_process(command, limit=limit, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"DIAMOND blastp failed (exit {result.returncode}): {(result.stderr or '').strip()[-500:]}")
        shown = blastp_command(binary, self.database, Path("<query>.faa"), Path(f"<chunk>/{DIAMOND_TABLE}"), Path("<tmpdir>"), threads)
        return parse_hits(out.read_text(encoding="utf-8") if out.is_file() else ""), shown


# --------------------------------------------------------------------------------------------------------------------
# Setup and pre-flight


def _say(message: str, reporter: PipelineReporter | None) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(message)


def _download_entry(regulator: KnownRegulator) -> str:
    url = UNISAVE_FASTA.format(accession=regulator.accession, version=regulator.entry_version)
    request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            text = response.read().decode("utf-8")
    except OSError as exc:
        raise RuntimeError(f"Failed to download {url}: {exc}") from exc
    header, *lines = text.strip().splitlines() or [""]
    if not header.startswith(">") or f"|{regulator.accession}|" not in header:
        raise RuntimeError(f"{url} did not answer with the FASTA of {regulator.accession}: {header[:120]!r}")
    sequence = "".join(line.strip() for line in lines)
    try:
        key = sequence_key(sequence)
    except NoUsableTranslation as exc:
        raise RuntimeError(f"{url}: {exc}") from exc
    if key != regulator.seq_key:
        raise RuntimeError(
            f"{url}: sequence key {key}, the list pins {regulator.seq_key}; the download was not installed. Review "
            f"src/funsuite_bgc_np/resources/tf/{REGULATORS_FILE}."
        )
    return sequence


def bootstrap_tf_known_regulators(reporter: PipelineReporter | None = None) -> Path:
    """``funsuite setup --tools tf_known_regulators``: download the pinned entries (UniSave), check each sequence key,
    write ``known_regulators.faa`` and build ``known_regulators.dmnd`` with DIAMOND, then the manifest. An installation
    that is already complete for this list is kept."""
    root = known_regulators_root()
    health = check_tf_known_regulators_health()
    if health.get("ready"):
        _say(f"{TOOL}: present in {root} ({len(load_known_regulators())} known regulators)", reporter)
        return root
    binary = resolve_binary("diamond")
    if not binary:
        raise RuntimeError(str(diamond_problem()))
    regulators = load_known_regulators()
    root.mkdir(parents=True, exist_ok=True)
    _say(f"{TOOL}: downloading {len(regulators)} pinned UniProtKB entries (UniSave) into {root}", reporter)
    text = "".join(f">{regulator.accession}\n{_download_entry(regulator)}\n" for regulator in regulators)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        staged = Path(tmp)
        fasta = staged / FASTA_FILE
        fasta.write_text(text, encoding="utf-8")
        limit = TimeLimit.fixed("diamond makedb", 600, f"fixed (funsuite setup --tools {TOOL})")
        command = [binary, "makedb", "--in", str(fasta), "--db", str(staged / DATABASE_PREFIX), "--threads", "1", "--quiet"]
        result = run_process(command, limit=limit, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"diamond makedb failed (exit {result.returncode}): {(result.stderr or '').strip()[-500:]}")
        version = diamond_version(TimeLimit.fixed("diamond version", 60, "fixed (probe)"))
        manifest = {
            "tool": TOOL,
            "list": f"src/funsuite_bgc_np/resources/tf/{REGULATORS_FILE}",
            "list_sha256": list_sha256(),
            "entries": len(regulators),
            "fasta": FASTA_FILE,
            "fasta_sha256": _sha256(fasta),
            "database": DATABASE_FILE,
            "database_sha256": _sha256(staged / DATABASE_FILE),
            "diamond_version": version,
            "source": "UniProtKB (UniSave, the entry versions the list pins)",
            "licence": UNIPROT_LICENCE,
        }
        (staged / MANIFEST_FILE).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        for name in (FASTA_FILE, DATABASE_FILE, MANIFEST_FILE):
            os.replace(staged / name, root / name)
    _say(f"{TOOL}: DIAMOND database of {len(regulators)} known regulators built in {root} (DIAMOND {version})", reporter)
    return root


def check_tf_known_regulators_health() -> dict[str, Any]:
    """The pre-flight of the known-regulator search: DIAMOND, and an installation built from this list (its manifest
    names the list's sha256, the FASTA holds exactly the pinned sequences and the database is the one built from it), with
    the DIAMOND that is installed (T487: the manifest's ``diamond_version`` is the runtime's ``diamond version``). Nothing is
    downloaded or built; the one process is that version probe."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problem = diamond_problem()
    status["binaries"]["diamond"] = problem is None
    if problem:
        status["ready"] = False
        status["errors"].append(problem)
    root = known_regulators_root()
    manifest_file, fasta, database = root / MANIFEST_FILE, root / FASTA_FILE, root / DATABASE_FILE
    for name, path in (("manifest", manifest_file), ("fasta", fasta), ("dmnd", database)):
        status["assets"][name] = path.is_file()
    if not all(status["assets"].values()):
        status["ready"] = False
        missing = ", ".join(str(path) for path in (manifest_file, fasta, database) if not path.is_file())
        status["errors"].append(f"The known-regulator database is not installed ({missing} missing). {SETUP_HINT}{asset_root_hint(TOOL)}")
        return status
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        status["ready"] = False
        status["errors"].append(f"{manifest_file} cannot be read ({exc}). {SETUP_HINT}")
        return status
    errors = []
    if manifest.get("list_sha256") != list_sha256():
        errors.append(f"{root} was built from another list of known regulators than the package's {REGULATORS_FILE}")
    if manifest.get("fasta_sha256") != _sha256(fasta):
        errors.append(f"{fasta} is not the file its manifest records")
    if manifest.get("database_sha256") != _sha256(database):
        errors.append(f"{database} is not the database its manifest records")
    pinned = {regulator.accession: regulator.seq_key for regulator in load_known_regulators()}
    try:
        installed = {name: sequence_key(sequence) for name, sequence in _fasta(fasta)}
    except (OSError, NoUsableTranslation) as exc:
        installed = {}
        errors.append(f"{fasta} cannot be read: {exc}")
    if installed and installed != pinned:
        errors.append(f"{fasta} does not hold exactly the {len(pinned)} pinned sequences of {REGULATORS_FILE}")
    if errors:
        status["ready"] = False
        status["errors"].append("; ".join(errors) + f". {SETUP_HINT}{asset_root_hint(TOOL)}")
    # T487 (comparison row A17): the DIAMOND that searches is the DIAMOND that built these databases
    if problem is None:
        try:
            runtime = diamond_version(TimeLimit.probe("'diamond version' of the known-regulator pre-flight"))
        except (RuntimeError, OSError) as exc:
            status["ready"] = False
            status["errors"].append(str(exc))
        else:
            status["diamond_version"] = runtime
            mismatch = diamond_build_problem(TOOL, root, manifest.get("diamond_version"), runtime, SETUP_HINT)
            if mismatch:
                status["ready"] = False
                status["errors"].append(mismatch + asset_root_hint(TOOL))
    status["entries"] = len(pinned)
    status["diamond_version_at_build"] = manifest.get("diamond_version")
    return status
