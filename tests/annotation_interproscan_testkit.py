"""A stand-in InterProScan install and SMIPS clone for the tests of BGC Annotate's InterProScan run (decision 41, T316).

Since T316 ``interproscan_ingest`` runs InterProScan 6 and SMIPS on the proteins of the consolidated BGCs itself, in
chunks, and ``localization`` and ``transcription_factors`` read the run it assembles (``bgc_annotate/interproscan/``).
The unit tier runs no tool, so :class:`FakeInterProScan` stands in for the two processes only: FunSuite's own code
(``interproscan.run_interproscan_on_proteins``, ``cassis.run_smips_on_interproscan_run``, the annotator, the runner and
``assemble_run``) runs as in a real run. Nextflow's process answers, for the proteins the chunk sent, with the results
of a **source run** (a trimmed real run of InterProScan 6.0.3.0, ``tests/fixtures/annotation/*/interproscan/``):
InterProScan's own result objects for those sequences, each named by every identifier the chunk gave its sequence (as
InterProScan 6 names one sequence sent under two identifiers), and the source TSV's rows of those sequences under the
chunk's identifiers, keeping, as InterProScan does, only the matches of the members the run asked for: the source runs
were made before card T329 and hold TMbed's matches, a member FunSuite no longer runs (``serve_unasked`` serves every
match, for a test of a run's JSON that holds a member it did not ask for). ``smips.pl``'s process answers with the rows of a source anchor table (``smips.pl``'s own output
on the source run) whose gene the chunk sent: ``smips.pl`` classifies each gene from that gene's rows alone, so this is
what it writes for the chunk. The install is the source run's release, member data and licensed members.

Nothing here downloads, opens the network or needs ``funsuite setup``. (``tests/interproscan_testkit.py`` holds the fake
installs and container engines of the install and pre-flight tests, T255.)
"""

from __future__ import annotations

import contextlib
import copy
import json
from collections.abc import Iterator, Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from Bio import SeqIO

from funsuite_bgc_np.consolidation.parsers.smips import SMIPS_ANCHOR_DOMAINS_HEADER
from funsuite_bgc_np.interproscan import NOT_OFFERED, _application_key, member, sequence_md5

REPO_ROOT = Path(__file__).resolve().parents[1]
INGEST_FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "interproscan_ingest"
#: smips.pl's anchor-gene table of the ingest fixture (one NRPS, AFUA_6G09610) and the record of its run.
SMIPS_TABLE = INGEST_FIXTURE / "smips" / "proteins.fasta.tsv.anchor_genes.csv"
SMIPS_COMMIT = "cfbd7fce69faaf47ae291b3c2fe4d2e37b15f478"
INSTALL = "/fake/interproscan-6.0.3.0"  # find_interproscan answers a str
NEXTFLOW = "/fake/funsuite-smips/bin/nextflow"
#: What Nextflow 26.04.3 prints when a run dies of the ``splitFasta`` cache race (card T726): the lines of the log of SSB000288.1, the
#: curated-batch Starship whose first run failed this way (the error 20 s after the start, in the CATH subworkflow, then CATH's join).
BUFFER_UNDERFLOW_TEXT = (
    "WARN: Killing running tasks (1)\n"
    "ERROR ~ Buffer underflow.\n"
    "\n"
    " -- Check script '/ips/pipeline/subworkflows/cath/main.nf' at line: 18 or see '/chunk/interproscan_nextflow.log' file for more details\n"
    "Join mismatch for the following entries: \n"
    "  key=0 values=\n"
)
#: A different Nextflow failure: nothing to run again.
OTHER_ERROR_TEXT = "ERROR ~ Error executing process > 'INTERPROSCAN:SCAN_SEQUENCES:PFAM:SEARCH_PFAM (1)'\n"


def _value(cmd: Sequence[str], flag: str) -> str:
    return str(cmd[list(cmd).index(flag) + 1])


def _normal(sequence: str) -> str:
    return sequence.strip().upper().rstrip("*")


class FakeInterProScan:
    """The InterProScan install and the SMIPS clone of a test, serving the source run in ``source_dir``.

    ``data`` replaces the source run's JSON (a test edits a result), ``record`` its record (the release and member data
    of the install are read from it), ``smips_table`` the anchor table ``smips.pl`` answers from (``None``: no anchor).
    ``fail`` makes Nextflow exit 1 and write nothing; ``smips_fail`` makes ``smips.pl`` exit 2; ``drop`` names
    identifiers InterProScan returns no result for; ``installed`` ``False`` is no install at all; ``serve_unasked``
    keeps the matches of members the run did not ask for (by default they are dropped, as InterProScan never reports
    a member it did not run). ``topology`` (the default) makes the run leave, in its Nextflow work directory, what
    DeepTMHMM2's task leaves (card T482: ``predictions.json`` renamed ``deeptmhmm2.json``, one record per distinct
    sequence under its MD5, a full-length one-segment topology each, and a ``metadata`` record), which the run keeps
    and checks before it removes the directory; ``topology_drop`` names identifiers DeepTMHMM2 writes no record for and
    ``topology_truncate`` identifiers whose topology stops at half the protein. ``chunks`` lists the identifiers each
    InterProScan run was sent, ``smips_runs`` counts ``smips.pl``'s runs and ``applications`` the members each run
    asked for. ``fail_first`` makes the first N Nextflow runs (every attempt counts) exit 1 and print ``fail_text`` in the run's log
    (default: :data:`BUFFER_UNDERFLOW_TEXT`, which FunSuite runs again once, card T726; :data:`OTHER_ERROR_TEXT` is not retried), leaving
    in them what a failed session leaves: a task directory in ``-work-dir``, Nextflow's ``-log`` file and ``.nextflow/``; ``fail``
    (every run) prints ``fail_text`` too, empty by default as before."""

    def __init__(
        self,
        source_dir: Path = INGEST_FIXTURE / "interproscan",
        *,
        data: Mapping[str, Any] | None = None,
        record: Mapping[str, Any] | None = None,
        smips_table: Path | None = SMIPS_TABLE,
        fail: bool = False,
        smips_fail: bool = False,
        drop: Sequence[str] = (),
        installed: bool = True,
        serve_unasked: bool = False,
        topology: bool = True,
        topology_drop: Sequence[str] = (),
        topology_truncate: Sequence[str] = (),
        fail_first: int = 0,
        fail_text: str | None = None,
    ) -> None:
        self.source_dir = Path(source_dir)
        records = sorted(self.source_dir.glob("*_interproscan_run.json"))
        self.record = copy.deepcopy(dict(record)) if record is not None else json.loads(records[0].read_text("utf-8"))
        self.data = copy.deepcopy(dict(data)) if data is not None else json.loads(
            (self.source_dir / "interproscan.json").read_text("utf-8")
        )
        tsv = self.source_dir / "interproscan.tsv"
        self.tsv_lines = tsv.read_text("utf-8").splitlines(keepends=True) if tsv.is_file() else []
        self.smips_table = smips_table
        self.fail = fail
        self.smips_fail = smips_fail
        self.fail_first = fail_first
        self.fail_text = fail_text if fail_text is not None else ("" if fail else BUFFER_UNDERFLOW_TEXT)
        self.drop = set(drop)
        self.installed = installed
        self.serve_unasked = serve_unasked
        self.topology = topology
        self.topology_drop = set(topology_drop)
        self.topology_truncate = set(topology_truncate)
        self.chunks: list[list[str]] = []
        self.applications: list[list[str]] = []
        self.smips_runs = 0
        self.work_dirs: list[Path] = []
        # the source run's identifiers by sequence (the JSON's xrefs; the TSV's first column)
        self._source_ids: dict[str, str] = {}
        for result in self.data.get("results") or []:
            for xref in result.get("xref") or []:
                self._source_ids[str(xref.get("id"))] = _normal(str(result.get("sequence") or ""))

    # ------------------------------------------------------------------ the install

    @property
    def version(self) -> str:
        return str((self.record.get("tool_version") or {}).get("interproscan") or "6.0.3.0")

    def install_record(self, *_args: Any, **_kwargs: Any) -> dict[str, Any]:
        version = self.record.get("tool_version") or {}
        return {
            "commit": version.get("interproscan_commit"),
            "member_data": copy.deepcopy(version.get("member_data") or {}),
            "container_engine": "docker",
        }

    def licensed(self, *_args: Any, **_kwargs: Any) -> dict[str, Any]:
        return copy.deepcopy((self.record.get("tool_version") or {}).get("licensed") or {})

    # ------------------------------------------------------------------ the two processes

    def _asked(self, library: str, applications: Sequence[str]) -> bool:
        """Whether InterProScan reports a match of ``library`` (the JSON's library name) in a run of ``applications``: a
        member it knows only when asked for, a member FunSuite does not run (``NOT_OFFERED``: TMbed ...) never, any other
        library (``SignalP``, the JSON's name of SignalP-Euk; a later release's member) as the source run has it."""
        if self.serve_unasked:
            return True
        known = member(library)
        if known is not None:
            return known.name in applications
        return _application_key(library) not in {_application_key(name) for name in NOT_OFFERED}

    def _interproscan_process(self, cmd: Sequence[str], **_kwargs: Any) -> SimpleNamespace:
        fasta, out_dir = Path(_value(cmd, "--input")), Path(_value(cmd, "--outdir"))
        prefix = _value(cmd, "--outprefix")
        sent = [(record.id, _normal(str(record.seq))) for record in SeqIO.parse(str(fasta), "fasta")]
        self.chunks.append([identifier for identifier, _ in sent])
        asked = _value(cmd, "--applications").split(",")
        self.applications.append(asked)
        if self.fail or len(self.chunks) <= self.fail_first:
            self._failed_session(cmd, _kwargs)
            return SimpleNamespace(returncode=1)
        names: dict[str, list[str]] = {}
        for identifier, sequence in sent:
            if identifier not in self.drop:
                names.setdefault(sequence, []).append(identifier)
        results = []
        for result in self.data.get("results") or []:
            identifiers = names.get(_normal(str(result.get("sequence") or "")))
            if identifiers:
                result = copy.deepcopy(result)
                result["xref"] = [{"name": identifier, "id": identifier} for identifier in identifiers]
                result["matches"] = [
                    match
                    for match in result.get("matches") or []
                    if self._asked(str(((match.get("signature") or {}).get("signatureLibraryRelease") or {}).get("library")), asked)
                ]
                results.append(result)
        document = {key: value for key, value in self.data.items() if key != "results"}
        document["results"] = results
        (out_dir / f"{prefix}.json").write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
        with open(out_dir / f"{prefix}.tsv", "w", encoding="utf-8") as handle:
            for line in self.tsv_lines:
                cells = line.split("\t")
                if len(cells) > 3 and not self._asked(cells[3], asked):
                    continue
                for identifier in names.get(self._source_ids.get(cells[0], ""), []):
                    handle.write("\t".join([identifier, *cells[1:]]))
        (out_dir / "interproscan_trace.txt").write_text(
            "task_id\tname\tstatus\texit\trealtime\t%cpu\tpeak_rss\n"
            "1\tINTERPROSCAN:SCAN_SEQUENCES:PFAM:SEARCH_PFAM (1)\tCOMPLETED\t0\t1500\t99.0\t1048576\n",
            encoding="utf-8",
        )
        if self.topology and "DeepTMHMM2" in asked:
            self._deeptmhmm2_task(Path(_value(cmd, "-work-dir")), sent)
        return SimpleNamespace(returncode=0)

    def _failed_session(self, cmd: Sequence[str], kwargs: Mapping[str, Any]) -> None:
        """What a Nextflow session that failed leaves: ``fail_text`` in the log, a task directory of the work directory, the ``-log`` file
        and the session's ``.nextflow`` directory (the run's working directory)."""
        stream = kwargs.get("stdout")
        if stream is not None and self.fail_text:
            stream.write(self.fail_text)
            stream.flush()
        work_dir = Path(_value(cmd, "-work-dir"))
        self.work_dirs.append(work_dir)
        (work_dir / "ab" / "cdef12").mkdir(parents=True, exist_ok=True)
        (work_dir / "ab" / "cdef12" / ".command.log").write_text("failed session\n", encoding="utf-8")
        Path(_value(cmd, "-log")).write_text(f"nextflow log of attempt {len(self.chunks)}\n", encoding="utf-8")
        cwd = kwargs.get("cwd")
        if cwd is not None:
            (Path(cwd) / ".nextflow").mkdir(exist_ok=True)
            (Path(cwd) / ".nextflow" / "history").write_text("failed session\n", encoding="utf-8")

    def _deeptmhmm2_task(self, work_dir: Path, sent: Sequence[tuple[str, str]]) -> None:
        """What ``RUN_DEEPTMHMM2_CPU`` leaves in its task directory (``deeptmhmm2.json``: ``predictions.json`` of
        ``dtm2 --simplify-io``, a record per sequence, the last a ``metadata`` record) and what ``PARSE_DEEPTMHMM2`` leaves in
        its own (the same file name, holding an object)."""
        records: list[dict[str, Any]] = []
        seen: set[str] = set()
        for identifier, sequence in sent:
            md5 = sequence_md5(sequence)
            if md5 in seen:
                continue
            seen.add(md5)
            if identifier in self.topology_drop:
                continue
            end = len(sequence) // 2 if identifier in self.topology_truncate else len(sequence)
            segments = [["signal", 1, min(20, end)], ["outside", 21, end]] if end > 20 else [["inside", 1, end]]
            records.append(
                {
                    "id": md5,
                    "type": "Globular",
                    "membrane_types": [],
                    "membrane_types_probabilities": [0.0],
                    "topology_string": "I" * end,
                    "segments": segments,
                }
            )
        records.append({"metadata": {"num_sequences": len(seen), "total_time_seconds": 1.0}})
        run_task, parse_task = work_dir / "ab" / "cdef12", work_dir / "cd" / "ef0123"
        for task in (run_task, parse_task):
            task.mkdir(parents=True, exist_ok=True)
        (run_task / "deeptmhmm2.json").write_text(json.dumps(records, indent=4), encoding="utf-8")
        (parse_task / "deeptmhmm2.json").write_text(json.dumps({}), encoding="utf-8")

    def _smips_process(self, cmd: Sequence[str], log_path: Path, cwd: Path, env: Any = None, *, limit: Any) -> tuple[int, str, str]:
        started = datetime.now(timezone.utc).isoformat()
        self.smips_runs += 1
        log_path.write_text(f"$ {' '.join(str(c) for c in cmd)}\n", encoding="utf-8")
        if self.smips_fail:
            return 2, started, datetime.now(timezone.utc).isoformat()
        tsv = Path(str(cmd[-1]))
        genes = {line.split("\t", 1)[0] for line in tsv.read_text("utf-8").splitlines() if line.strip()}
        lines = self.smips_table.read_text("utf-8").splitlines(keepends=True) if self.smips_table else ["## Gene ID\tAnchor gene type\tDomain arrangement\tDomains\n"]
        kept = [line for line in lines if line.startswith("#") or not line.strip() or line.split("\t", 1)[0] in genes]
        Path(f"{tsv}.anchor_genes.csv").write_text("".join(kept), encoding="utf-8")
        Path(f"{tsv}.anchor_gene_domains.csv").write_text("\t".join(SMIPS_ANCHOR_DOMAINS_HEADER) + "\n", encoding="utf-8")
        return 0, started, datetime.now(timezone.utc).isoformat()

    # ------------------------------------------------------------------ the patches

    @contextlib.contextmanager
    def active(self) -> Iterator[FakeInterProScan]:
        """Patch the install lookups and the two processes for the duration of the block."""
        install = INSTALL if self.installed else None
        targets = {
            "funsuite_bgc_np.interproscan": {
                "find_interproscan": lambda *a, **k: install,
                "interproscan_install_record": self.install_record,
                "interproscan_pipeline_version": lambda *a, **k: self.version,
                "licensed_member_settings": self.licensed,
                "find_nextflow": lambda *a, **k: NEXTFLOW,
                "nextflow_version": lambda *a, **k: "26.04.3",
                "engine_memory_bytes": lambda *a, **k: 16 * 1024**3,  # above T760's floor of a run with DeepTMHMM2 (15,360 MiB)
                "licensed_config_files": lambda *a, **k: [],
                "interproscan_run_environment": lambda *a, **k: {},
                "run_process": self._interproscan_process,
            },
            "funsuite_bgc_np.bgc_annotate.interproscan_ingest": {
                "find_interproscan": lambda *a, **k: install,
                "interproscan_install_record": self.install_record,
                "interproscan_pipeline_version": lambda *a, **k: self.version,
                "licensed_member_settings": self.licensed,
                "prepare_interproscan": lambda reporter=None, applications=None, **k: list(applications or []),
                "_smips_commit": lambda: SMIPS_COMMIT[:7],
            },
            "funsuite_bgc_np.cassis": {
                "smips_perl_problems": lambda *a, **k: [],
                "perl_executable": lambda *a, **k: "/fake/funsuite-smips/bin/perl",
                "upstream_smips_script": lambda *a, **k: Path("/fake/smips/smips.pl"),
                "_smips_tool_versions": lambda perl, script, interproscan: {
                    "smips_script": str(script),
                    "smips_commit": SMIPS_COMMIT,
                    "smips_commit_error": None,
                    "perl": "v5.22.0",
                    "interproscan_install": interproscan,
                    "interproscan": None,
                },
                "perl_run_environment": lambda *a, **k: {},
                "_run_logged": self._smips_process,
            },
        }
        with contextlib.ExitStack() as stack:
            for module, names in targets.items():
                for name, value in names.items():
                    stack.enter_context(mock.patch(f"{module}.{name}", value))
            yield self


def chunk_dirs(sample_dir: Path) -> list[Path]:
    """The raw directories of interproscan_ingest's chunks (one InterProScan and SMIPS run each)."""
    raw = sample_dir / "bgc_annotate" / "raw" / "interproscan_ingest"
    return sorted(p for p in raw.iterdir() if p.is_dir() and not p.name.startswith(".")) if raw.is_dir() else []
