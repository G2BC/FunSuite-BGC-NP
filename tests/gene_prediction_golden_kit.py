"""The golden outputs of Gene Prediction on the Starbase Starships (T554): what is run, how it is summarised, how it is compared and how it is recorded again.

Used by ``tests/test_gene_prediction_regression.py`` (the comparison, integration tier) and by its ``--record`` command (the one documented way to
regenerate the goldens)::

    python tests/gene_prediction_golden_kit.py --record                       # every run of GOLDEN_RUNS (about 40 minutes on an arm64 Mac)
    python tests/gene_prediction_golden_kit.py --record --sample SSB000004.1  # the runs of one Starship
    python tests/gene_prediction_golden_kit.py --record --label combined      # one kind of run, on every Starship
    python tests/gene_prediction_golden_kit.py --check                        # the pre-flight of the runs, nothing runs

**It detects a change in the output; it does not measure accuracy** (``docs/gene_prediction.md`` section 8). A run is the real ``funsuite gene-prediction`` command
(a subprocess, ``--cpus 4``) on the committed Starship of ``fixtures/gene_prediction/starships/`` (or the directory ``FUNSUITE_STEP0_STARSHIPS`` names), and the
golden is what it wrote: the GFF3 of the kept models for every run, and for the default strategy also the GenBank, the proteins and the rejections, with the
sha256 of every file and the versions of every tool that answered in ``fixtures/gene_prediction/golden/GOLDEN.tsv``. The runs of one Starship are independent;
a run that fails is never recorded.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "gene_prediction"
GOLDEN_DIR = FIXTURES / "golden"
GOLDEN_TSV = GOLDEN_DIR / "GOLDEN.tsv"
NCBI_RESPONSES = REPO_ROOT / "tests" / "fixtures" / "ncbi"
STARSHIP_VARIABLE = "FUNSUITE_STEP0_STARSHIPS"
CPUS = 4  # the thread count of every golden run: a change of it is a change to detect, so it is recorded
PREDICTORS = ("geneml", "tiberius", "vipsania", "helixer", "annevo")
SAMPLES = ("SSB000004.1", "SSB000002.1", "SSB000003.1")
# the files committed for every run, and for the default strategy the whole set (the GBK holds the input sequence: 20 to 40 kb a file)
FULL_SET_LABELS = ("combined",)
FULL_SET_FILES = ("{sample}.gff3", "{sample}.gbk", "{sample}.faa", "rejected_models.tsv")
GFF3_ONLY = ("{sample}.gff3",)
COLUMNS = (
    "sample",
    "label",
    "strategy",
    "extra_args",
    "cpus",
    "policy_version",
    "genes",
    "gff3_sha256",
    "gbk_sha256",
    "faa_sha256",
    "rejected_sha256",
    "tools",
    "evidence",
    "recorded_on",
)


@dataclass(frozen=True)
class GoldenRun:
    """One real run of ``funsuite gene-prediction``: the Starship, the strategy and the options that go with it."""

    sample: str
    label: str
    strategy: str
    extra_args: tuple[str, ...] = ()

    @property
    def key(self) -> str:
        return f"{self.sample}/{self.label}"

    @property
    def files(self) -> tuple[str, ...]:
        return FULL_SET_FILES if self.label in FULL_SET_LABELS else GFF3_ONLY

    @property
    def golden_dir(self) -> Path:
        return GOLDEN_DIR / self.sample / self.label

    @property
    def uses_recorded_ncbi_responses(self) -> bool:
        return "--use-host-models" in self.extra_args


def _golden_runs() -> tuple[GoldenRun, ...]:
    runs: list[GoldenRun] = []
    for sample in SAMPLES:
        runs.append(GoldenRun(sample, "combined", "combined"))
        runs.extend(GoldenRun(sample, tool, tool) for tool in PREDICTORS)
    # the host-genome models of SSB000003.1 (T564) from the recorded NCBI responses, read as the cache (--offline): the one run that
    # takes the curation of T565 into account; the recording of tests/fixtures/ncbi/ is all it needs
    runs.append(GoldenRun("SSB000003.1", "combined_host_models", "combined", ("--use-host-models", "--offline")))
    return tuple(runs)


GOLDEN_RUNS = _golden_runs()


def starship_directory() -> Path:
    """The directory of the Starship GenBank files: ``FUNSUITE_STEP0_STARSHIPS`` when set (strict: a wrong directory is an error), else the committed ones."""
    named = os.environ.get(STARSHIP_VARIABLE)
    return Path(named).expanduser() if named else FIXTURES / "starships"


def starship_file(sample: str) -> Path:
    directory = starship_directory()
    for candidate in (directory / f"{sample}.gbk", directory / sample / f"{sample}.gbk"):
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"{sample}.gbk is not in {directory} (set {STARSHIP_VARIABLE} to a directory that holds it, or restore tests/fixtures/gene_prediction/starships/)")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def missing_for(run: GoldenRun) -> str | None:
    """What is missing to run ``run`` (a sentence for ``pytest.skip``), or ``None``: the tools of the strategy verified as the command verifies them."""
    from funsuite_bgc_np.setup_tools import check_tool_health, required_tools_for_step

    try:
        starship_file(run.sample)
    except FileNotFoundError as exc:
        return str(exc)
    tools = required_tools_for_step("gene_prediction", strategy=run.strategy, host_models=run.uses_recorded_ncbi_responses)
    for tool in tools:
        health = check_tool_health(tool)
        if not health["ready"]:
            return f"{tool} is not ready ({'; '.join(health['errors'])[:300]}): run `funsuite setup --tools {tool}` and activate the environment afresh"
    return None


def run_gene_prediction(run: GoldenRun, out_dir: Path, *, cpus: int = CPUS, timeout_s: int = 3 * 3600, assembly: Path | None = None) -> subprocess.CompletedProcess[str]:
    """The real command, in a subprocess, on the Starship (or on ``assembly``, a copy of it: the lesion tests); the recorded NCBI responses are copied to a scratch cache for the runs that read them."""
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    environment = dict(os.environ)
    environment["PYTHONHASHSEED"] = "0"
    if run.uses_recorded_ncbi_responses:
        cache = out_dir.parent / f"ncbi-cache-{run.label}"
        if not cache.exists():
            shutil.copytree(NCBI_RESPONSES, cache, ignore=shutil.ignore_patterns("README.md", "minimap2"))
        environment["FUNSUITE_NCBI_CACHE_DIR"] = str(cache)
    command = [
        sys.executable,
        "-m",
        "funsuite_bgc_np.cli",
        "gene-prediction",
        "--assembly",
        str(assembly or starship_file(run.sample)),
        "--sample-id",
        run.sample,
        "--output-dir",
        str(out_dir),
        "--strategy",
        run.strategy,
        "--cpus",
        str(cpus),
        "--log-dir",
        str(out_dir.parent / f"logs-{run.label}"),
        *run.extra_args,
    ]
    return subprocess.run(command, capture_output=True, text=True, env=environment, timeout=timeout_s, check=False, cwd=out_dir.parent)


def _sha_or_empty(path: Path) -> str:
    return sha256_file(path) if path.is_file() else ""


def summarise(run: GoldenRun, out_dir: Path, *, cpus: int = CPUS) -> dict[str, str]:
    """The row of GOLDEN.tsv for the run that wrote ``out_dir``: hashes of the files, the versions of the tools that answered, the evidence identity."""
    report = json.loads((out_dir / "gene_prediction.json").read_text(encoding="utf-8"))
    tools = []
    for entry in report["predictors"]:
        if entry.get("state") != "answered":
            continue
        piece = f"{entry['tool']}@{entry.get('version')}"
        if entry.get("commit"):
            piece += f"#{entry['commit'][:8]}"
        if entry.get("model_sha256"):
            piece += f":{entry['model_sha256'][:8]}"
        tools.append(piece)
    evidence = ""
    metaeuk = out_dir / "evidence" / "metaeuk.run.json"
    if metaeuk.is_file():
        database = json.loads(metaeuk.read_text(encoding="utf-8")).get("run", {}).get("parameters", {}).get("database", {})
        evidence = f"light_set:{str(database.get('light_set_sha256', ''))[:12]};policy:{database.get('evidence_policy_version', '')}"
    host = report.get("host_models") or {}
    if host.get("status") == "used":
        evidence += f"{';' if evidence else ''}host:{host.get('assembly_accession')}/{host.get('annotation_source')}/{host.get('annotation_release')}/lifted={host.get('models_lifted')}/intact={host.get('models_intact')}"
    sample = run.sample
    return {
        "sample": sample,
        "label": run.label,
        "strategy": run.strategy,
        "extra_args": " ".join(run.extra_args),
        "cpus": str(cpus),
        "policy_version": str(report["policy_version"]),
        "genes": str(len(report["genes"])),
        "gff3_sha256": _sha_or_empty(out_dir / f"{sample}.gff3"),
        "gbk_sha256": _sha_or_empty(out_dir / f"{sample}.gbk"),
        "faa_sha256": _sha_or_empty(out_dir / f"{sample}.faa"),
        "rejected_sha256": _sha_or_empty(out_dir / "rejected_models.tsv"),
        "tools": ",".join(tools),
        "evidence": evidence,
        "recorded_on": f"{platform.system()}-{platform.machine()}",
    }


def read_golden() -> dict[str, dict[str, str]]:
    """GOLDEN.tsv by ``sample/label``."""
    with GOLDEN_TSV.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    return {f"{row['sample']}/{row['label']}": row for row in rows}


def write_golden(rows: dict[str, dict[str, str]]) -> None:
    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    order = {run.key: index for index, run in enumerate(GOLDEN_RUNS)}
    with GOLDEN_TSV.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for key in sorted(rows, key=lambda k: order.get(k, len(order))):
            writer.writerow(rows[key])


def gene_lines(gff3: str) -> list[str]:
    """One line per kept gene: record, span, strand and the CDS parts: what a reader compares when a model set changed."""
    genes: dict[str, list[str]] = {}
    order: list[str] = []
    for line in gff3.splitlines():
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) < 9:
            continue
        attributes = dict(part.split("=", 1) for part in fields[8].split(";") if "=" in part)
        tag = attributes.get("locus_tag", "")
        if fields[2] == "gene":
            genes[tag] = [f"{fields[0]}:{fields[3]}-{fields[4]}({fields[6]}) CDS"]
            order.append(tag)
        elif fields[2] == "CDS" and tag in genes:
            genes[tag].append(f"{fields[3]}-{fields[4]}:{fields[7]}")
    return [f"{tag}  " + " ".join(genes[tag]) for tag in order]


def tool_versions(row: dict[str, str]) -> dict[str, str]:
    return {piece.split("@", 1)[0]: piece.split("@", 1)[1] for piece in row["tools"].split(",") if "@" in piece}


def difference(run: GoldenRun, golden: dict[str, str], found: dict[str, str], found_gff3: Path) -> str:
    """The report of a difference between a run and its golden: the versions that moved first (a version bump is the likeliest cause), then the genes."""
    lines = [f"{run.key}: the output is not the recorded golden."]
    old_versions, new_versions = tool_versions(golden), tool_versions(found)
    moved = [f"{tool}: {old_versions.get(tool, '-')} -> {new_versions.get(tool, '-')}" for tool in sorted(set(old_versions) | set(new_versions)) if old_versions.get(tool) != new_versions.get(tool)]
    lines.append("tool versions: " + ("; ".join(moved) if moved else "the same as recorded"))
    for column in ("policy_version", "cpus", "evidence", "recorded_on"):
        if golden[column] != found[column]:
            lines.append(f"{column}: {golden[column]!r} -> {found[column]!r}")
    lines.append(f"genes: {golden['genes']} -> {found['genes']}")
    recorded = (run.golden_dir / f"{run.sample}.gff3").read_text(encoding="utf-8")
    delta = [d for d in difflib.unified_diff(gene_lines(recorded), gene_lines(found_gff3.read_text(encoding="utf-8")), "recorded", "found", lineterm="", n=0) if not d.startswith(("---", "+++", "@@"))]
    if delta:
        lines.append(f"{len(delta)} gene line(s) differ (- recorded, + found):")
        lines.extend(delta[:30])
    else:
        lines.append("the gene lines are equal: the difference is in the GFF3's attributes or in another file (compare the sha256 columns of GOLDEN.tsv)")
    lines.append(f"If the new output is the right one, record it again: python tests/gene_prediction_golden_kit.py --record --sample {run.sample} --label {run.label}")
    return "\n".join(lines)


def compare(run: GoldenRun, out_dir: Path, *, golden_rows: dict[str, dict[str, str]] | None = None) -> list[str]:
    """Empty when the run equals its golden (every committed file byte for byte and every recorded sha256), else the report of the difference."""
    rows = golden_rows if golden_rows is not None else read_golden()
    golden = rows[run.key]
    found = summarise(run, out_dir, cpus=int(golden["cpus"]))
    different = [column for column in ("gff3_sha256", "gbk_sha256", "faa_sha256", "rejected_sha256", "genes") if golden[column] != found[column]]
    committed = [name.format(sample=run.sample) for name in run.files if (out_dir / name.format(sample=run.sample)).read_bytes() != (run.golden_dir / name.format(sample=run.sample)).read_bytes()]
    if not different and not committed:
        return []
    return [difference(run, golden, found, out_dir / f"{run.sample}.gff3")]


def record(runs: list[GoldenRun], workdir: Path | None = None) -> None:
    """Run every one of ``runs`` for real and write its golden files and its GOLDEN.tsv row (the other rows stay)."""
    rows = read_golden() if GOLDEN_TSV.is_file() else {}
    with tempfile.TemporaryDirectory(prefix="step0-golden-") as scratch:
        base = workdir or Path(scratch)
        for run in runs:
            reason = missing_for(run)
            if reason:
                raise SystemExit(f"{run.key}: {reason}")
            out = base / run.sample / run.label
            if out.exists():
                shutil.rmtree(out)
            started = time.time()
            done = run_gene_prediction(run, out)
            if done.returncode != 0:
                raise SystemExit(f"{run.key}: funsuite gene-prediction exited {done.returncode}\n{done.stdout[-2000:]}\n{done.stderr[-2000:]}")
            row = summarise(run, out)
            run.golden_dir.mkdir(parents=True, exist_ok=True)
            for name in run.files:
                shutil.copyfile(out / name.format(sample=run.sample), run.golden_dir / name.format(sample=run.sample))
            rows[run.key] = row
            write_golden(rows)  # after each run: a long record that stops half way keeps what it recorded
            print(f"recorded {run.key}: {row['genes']} gene(s), {time.time() - started:.0f} s, policy {row['policy_version']}", flush=True)


# ---------------------------------------------------------------------------------------------------------------------------------------------------------
# Gene Prediction -> BGC Mining: the hand-off of Gene Prediction's genes to the tools (T552), on the real tools
# ---------------------------------------------------------------------------------------------------------------------------------------------------------
MINING_LABEL = "bgc_mining"
MINING_STEP0 = GoldenRun("SSB000003.1", "geneml", "geneml")  # a single predictor: the golden does not move with the combination (T565)
MINING_TOOLS = ("antismash", "funbgcex")
MINING_GOLDEN = GOLDEN_DIR / "SSB000003.1" / MINING_LABEL / "bgc_mining.tsv"


def missing_for_mining() -> str | None:
    """What is missing to run Gene Prediction's predictor and then BGC Mining's tools (verified as the commands verify them)."""
    from funsuite_bgc_np.setup_tools import check_tool_health

    reason = missing_for(MINING_STEP0)
    if reason:
        return reason
    for tool in MINING_TOOLS:
        health = check_tool_health(tool)
        if not health["ready"]:
            return f"{tool} is not ready ({'; '.join(health['errors'])[:300]}): run `funsuite setup --tools {tool}` and activate the environment afresh"
    return None


def run_mining(out_dir: Path, *, cpus: int = CPUS) -> Path:
    """Gene Prediction (the single predictor) and then ``funsuite bgc-mining --from-gene-prediction`` (antiSMASH ``minimal`` profile and FunBGCeX; no MIBiG search and no
    BiG-SCAPE, which need no Gene Prediction gene) in ``out_dir``; returns the sample's results directory. ``SystemExit`` with the output when a command fails."""
    sample = MINING_STEP0.sample
    input_dir = out_dir / "input" / sample
    input_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(starship_file(sample), input_dir / f"{sample}.gbk")
    results = out_dir / "results"
    environment = {**os.environ, "PYTHONHASHSEED": "0"}
    commands = [
        ["gene-prediction", "--assembly", str(input_dir / f"{sample}.gbk"), "--sample-id", sample, "--strategy", MINING_STEP0.strategy, "--output-dir", str(results / sample / "gene_prediction")],
        ["bgc-mining", str(input_dir), "--from-gene-prediction", "--output-dir", str(results), "--tools", ",".join(MINING_TOOLS), "--skip-bigscape", "--skip-mibig-blast", "--antismash-annotation-profile", "minimal"],
    ]
    for arguments in commands:
        done = subprocess.run([sys.executable, "-m", "funsuite_bgc_np.cli", *arguments, "--cpus", str(cpus), "--log-dir", str(out_dir / "logs")], capture_output=True, text=True, env=environment, cwd=out_dir, check=False)
        if done.returncode != 0:
            raise SystemExit(f"funsuite {arguments[0]} exited {done.returncode}\n{done.stdout[-1500:]}\n{done.stderr[-1500:]}")
    return results / sample


def _cds_lines_genbank(genbank: Path) -> list[str]:
    from Bio import SeqIO

    record = SeqIO.read(genbank, "genbank")
    lines = []
    for feature in record.features:
        if feature.type == "CDS":
            parts = sorted((int(part.start) + 1, int(part.end)) for part in feature.location.parts)
            lines.append(f"{feature.qualifiers['locus_tag'][0]}\t{feature.location.strand}\t" + ",".join(f"{a}-{b}" for a, b in parts))
    return sorted(lines)


def _cds_lines_gff3(gff3: Path) -> list[str]:
    parts: dict[str, list[tuple[int, int]]] = {}
    strands: dict[str, str] = {}
    for line in gff3.read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        if len(fields) == 9 and fields[2] == "CDS":
            tag = next(a.split("=", 1)[1] for a in fields[8].split(";") if a.startswith("locus_tag="))
            parts.setdefault(tag, []).append((int(fields[3]), int(fields[4])))
            strands[tag] = "-1" if fields[6] == "-" else "1"
    return sorted(f"{tag}\t{strands[tag]}\t" + ",".join(f"{a}-{b}" for a, b in sorted(spans)) for tag, spans in parts.items())


def mining_summary(sample_dir: Path) -> dict[str, str]:
    """The golden of Gene Prediction -> BGC Mining: the genes the tools read (equal to Gene Prediction's), the versions of the tools and what the consolidation made of them."""
    sample = MINING_STEP0.sample
    step0 = _cds_lines_gff3(sample_dir / "gene_prediction" / f"{sample}.gff3")
    antismash = _cds_lines_genbank(sample_dir / "antismash" / f"{sample}.gbk")
    consolidated = _cds_lines_genbank(sample_dir / "consolidated" / "fungi_bgc_consolidated.gbk")
    report = json.loads((sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
    antismash_json = json.loads((sample_dir / "antismash" / f"{sample}.json").read_text(encoding="utf-8"))
    funbgcex = json.loads((sample_dir / "funbgcex" / "funbgcex_manifest.json").read_text(encoding="utf-8"))
    return {
        "sample": sample,
        "step0_strategy": MINING_STEP0.strategy,
        "genes_from_step0": str(len(step0)),
        "genes_read_by_antismash": str(len(antismash)),
        "genes_in_consolidated_genbank": str(len(consolidated)),
        "genes_equal_step0_antismash_consolidated": str(step0 == antismash == consolidated).lower(),
        "genes_sha256": hashlib.sha256("\n".join(step0).encode()).hexdigest(),
        "tools": f"antismash@{antismash_json['version']},funbgcex@{funbgcex['version']}",
        "tools_detected": ",".join(sorted(report["tools_detected"])),
        "total_consolidated_bgcs": str(report["total_consolidated_bgcs"]),
        "total_raw_predictions": str(report["metadata"]["total_raw_predictions"]),
        "input_from_step": str(report["metadata"]["input_from_step"]),
        "step_status": str(report["step_status"]["level"]),
    }


def write_mining_golden(summary: dict[str, str]) -> None:
    MINING_GOLDEN.parent.mkdir(parents=True, exist_ok=True)
    MINING_GOLDEN.write_text("".join(f"{key}\t{value}\n" for key, value in summary.items()), encoding="utf-8")


def read_mining_golden() -> dict[str, str]:
    return dict(line.split("\t", 1) for line in MINING_GOLDEN.read_text(encoding="utf-8").splitlines())


def record_mining(workdir: Path | None = None) -> None:
    reason = missing_for_mining()
    if reason:
        raise SystemExit(f"{MINING_LABEL}: {reason}")
    with tempfile.TemporaryDirectory(prefix="step0-mining-") as scratch:
        base = (workdir or Path(scratch)) / "bgc_mining"
        if base.exists():
            shutil.rmtree(base)
        summary = mining_summary(run_mining(base))
        write_mining_golden(summary)
        print(f"recorded {MINING_STEP0.sample}/{MINING_LABEL}: {summary['genes_from_step0']} gene(s), {summary['total_consolidated_bgcs']} BGC(s)", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    parser.add_argument("--record", action="store_true", help="run the selected runs for real and record their golden files")
    parser.add_argument("--check", action="store_true", help="only report what is missing for each selected run")
    parser.add_argument("--sample", action="append", help="a Starship (default: all); may be repeated")
    parser.add_argument("--label", action="append", help="a kind of run: combined, geneml, tiberius, vipsania, helixer, annevo, combined_host_models, bgc_mining (default: all)")
    parser.add_argument("--workdir", type=Path, default=None, help="keep the runs' directories here (default: a temporary directory)")
    args = parser.parse_args(argv)
    selected = [r for r in GOLDEN_RUNS if (not args.sample or r.sample in args.sample) and (not args.label or r.label in args.label)]
    with_mining = (not args.label or MINING_LABEL in args.label) and (not args.sample or MINING_STEP0.sample in args.sample)
    if not selected and not with_mining:
        raise SystemExit("no run matches --sample / --label")
    if args.check:
        for run in selected:
            print(f"{run.key}: {missing_for(run) or 'ready'}")
        if with_mining:
            print(f"{MINING_STEP0.sample}/{MINING_LABEL}: {missing_for_mining() or 'ready'}")
        return 0
    if not args.record:
        parser.error("--record or --check")
    record(selected, args.workdir)
    if with_mining:
        record_mining(args.workdir)
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(REPO_ROOT / "src"))
    raise SystemExit(main())
