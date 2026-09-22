"""BiG-SCAPE 2 Integration for Candidate BGC Clustering.

Executes BiG-SCAPE 2 (v2.0.3) across candidate BGCs prior to consensus
consolidation, calculating pairwise distance networks and assigning Gene Cluster
Families (GCFs).

Rule:
All dependencies (bigscape, hmmer) and databases (Pfam-A.hmm, MIBiG references)
must be downloaded and configured during installation. At runtime, checks are
pre-flight only with NO background downloads.
"""

from __future__ import annotations

import csv
import importlib.util
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from .reporting import PipelineReporter


def resolve_binary(binary_name: str) -> str | None:
    """Resolve executable in sys.prefix/bin or PATH."""
    bin_dir = Path(sys.prefix) / "bin"
    candidate = bin_dir / binary_name
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate)
    return shutil.which(binary_name)


def verify_bigscape_dependencies() -> None:
    """Verify that BiG-SCAPE and Pfam database are available on disk.

    Raises:
        RuntimeError: If BiG-SCAPE binary/package or Pfam-A.hmm is missing.
    """
    has_module = importlib.util.find_spec("big_scape") is not None
    has_bin = resolve_binary("bigscape") is not None

    if not has_module and not has_bin:
        raise RuntimeError(
            "BiG-SCAPE is not installed. "
            "Please install BiG-SCAPE during installation: conda install -c bioconda bigscape>=2.0.3"
        )

    # Verify Pfam-A.hmm
    try:
        find_pfam_database()
    except FileNotFoundError as err:
        raise RuntimeError(
            f"BiG-SCAPE Pfam database verification failed: {err}\n"
            "Run 'funsuite setup' or configure antiSMASH databases to provide Pfam-A.hmm."
        ) from err


def find_pfam_database(custom_path: Path | None = None) -> Path:
    """Locate local Pfam-A.hmm profile HMM database.

    Returns:
        Path to Pfam-A.hmm

    Raises:
        FileNotFoundError: If Pfam-A.hmm cannot be found.
    """
    if custom_path:
        p = Path(custom_path)
        if p.is_file():
            return p
        raise FileNotFoundError(f"Pfam-A.hmm database file was not found at specified path: {custom_path}")

    candidates: list[Path] = []

    env_pfam = os.environ.get("FUNSUITE_PFAM_PATH") or os.environ.get("PFAM_PATH")
    if env_pfam:
        candidates.append(Path(env_pfam))

    candidates.append(Path.home() / ".funsuite" / "pfam" / "Pfam-A.hmm")

    # Check antiSMASH databases directory
    as_pfam_dir = Path(sys.prefix) / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages" / "antismash" / "databases" / "pfam"
    if as_pfam_dir.is_dir():
        for ver_dir in sorted(as_pfam_dir.iterdir(), reverse=True):
            candidates.append(ver_dir / "Pfam-A.hmm")

    for p in candidates:
        if p.is_file():
            return p

    raise FileNotFoundError(
        "Pfam-A.hmm database file was not found on local disk. "
        "FunSuite enforces that all databases must be configured during installation."
    )


def find_bigscape_mibig_ref(custom_dir: Path | None = None) -> Path | None:
    """Locate pre-downloaded antiSMASH-processed MIBiG reference GenBank directory."""
    candidates: list[Path] = []
    if custom_dir:
        candidates.append(Path(custom_dir))

    env_ref = os.environ.get("FUNSUITE_BIGSCAPE_MIBIG")
    if env_ref:
        candidates.append(Path(env_ref))

    candidates.append(Path.home() / ".funsuite" / "bigscape" / "mibig")
    candidates.append(Path(sys.prefix) / "share" / "bigscape" / "mibig")

    for d in candidates:
        if d.is_dir() and any(d.glob("*.gbk")):
            return d
    return None


def sanitize_locus_tag(val: str) -> str:
    """Sanitize identifier to comply with GenBank LOCUS <= 16 characters."""
    clean = "".join(c if c.isalnum() or c == "_" else "_" for c in val)
    return clean[:16] if clean else "BGC_CLUSTER"


def _cds_is_pseudo(feat: SeqFeature) -> bool:
    """CDS flagged ``/pseudo`` or ``/pseudogene`` (no functional translation)."""
    return "pseudo" in feat.qualifiers or "pseudogene" in feat.qualifiers


def _cds_has_translation(feat: SeqFeature) -> bool:
    return any(v is not None and str(v).strip() for v in feat.qualifiers.get("translation", []))


def stage_predicted_bgcs(
    raw_bgcs: list[Any],
    assembly_records: dict[str, SeqRecord] | None,
    staging_dir: Path,
) -> list[Path]:
    """Stage candidate BGCs as standardized BiG-SCAPE compliant GenBank files.

    Ensures every staged .gbk record:
    - Has a valid LOCUS line <= 16 characters.
    - Has CDS features with /gene_kind="biosynthetic" (for core/biosynthetic genes) and /translation.
    - Carries no CDS flagged /pseudo or lacking a /translation: BiG-SCAPE needs the protein, so
      such features are left out rather than staged with an empty or invented sequence.
    """
    staging_dir.mkdir(parents=True, exist_ok=True)
    staged_files: list[Path] = []

    for idx, bgc in enumerate(raw_bgcs):
        tool_name = getattr(bgc, "tool_name", "tool").replace(" ", "_")
        orig_id = getattr(bgc, "original_id", f"bgc_{idx+1}").replace(" ", "_")
        file_stem = f"{tool_name}_{orig_id}"
        out_file = staging_dir / f"{file_stem}.gbk"

        # 1. If BGC already has an existing .gbk file, read and standardize
        gbk_path = getattr(bgc, "gbk_path", None)
        if gbk_path and Path(gbk_path).is_file():
            try:
                recs = list(SeqIO.parse(str(gbk_path), "genbank"))
                if recs:
                    rec = recs[0]
                    rec.name = sanitize_locus_tag(file_stem)
                    # Standardize CDS qualifiers; drop CDS without a usable protein
                    kept_features = []
                    for feat in rec.features:
                        if feat.type == "CDS":
                            if _cds_is_pseudo(feat):
                                continue
                            if "gene_kind" not in feat.qualifiers:
                                feat.qualifiers["gene_kind"] = ["biosynthetic"]
                            if "translation" not in feat.qualifiers and feat.location:
                                try:
                                    subseq = feat.extract(rec.seq)
                                    feat.qualifiers["translation"] = [str(subseq.translate(to_stop=True))]
                                except Exception:
                                    pass
                            if not _cds_has_translation(feat):
                                continue
                        kept_features.append(feat)
                    rec.features = kept_features
                    SeqIO.write(rec, str(out_file), "genbank")
                    staged_files.append(out_file)
                    continue
            except Exception:
                pass

        # 2. Slice scaffold from assembly_records
        scaffold = getattr(bgc, "scaffold", "")
        start = int(getattr(bgc, "start", 1))
        end = int(getattr(bgc, "end", start))

        if assembly_records and scaffold in assembly_records:
            parent_rec = assembly_records[scaffold]
            s_idx = max(0, start - 1)
            e_idx = min(len(parent_rec.seq), end)
            sub_seq = parent_rec.seq[s_idx:e_idx]

            rec = SeqRecord(
                sub_seq,
                id=file_stem,
                name=sanitize_locus_tag(file_stem),
                description=f"Predicted BGC by {tool_name} on {scaffold}:{start}-{end}",
            )
            rec.annotations["molecule_type"] = "DNA"
            rec.annotations["date"] = "01-JAN-2026"

            # Region feature
            rec.features.append(
                SeqFeature(
                    FeatureLocation(0, len(sub_seq)),
                    type="region",
                    qualifiers={
                        "tool": [tool_name],
                        "product": [getattr(bgc, "raw_class", "other")],
                    },
                )
            )

            # Slice intersecting CDS
            for feat in parent_rec.features:
                if feat.type == "CDS" and feat.location and not _cds_is_pseudo(feat):
                    f_start = int(feat.location.start)
                    f_end = int(feat.location.end)
                    if f_start < e_idx and f_end > s_idx:
                        new_s = max(0, f_start - s_idx)
                        new_e = min(len(sub_seq), f_end - s_idx)
                        if new_e > new_s:
                            new_feat = SeqFeature(
                                FeatureLocation(new_s, new_e, strand=feat.location.strand),
                                type="CDS",
                                qualifiers=dict(feat.qualifiers),
                            )
                            lt = new_feat.qualifiers.get("locus_tag", [None])[0] or f"{file_stem}_cds_{new_s}"
                            new_feat.qualifiers["locus_tag"] = [lt]
                            if "gene_kind" not in new_feat.qualifiers:
                                new_feat.qualifiers["gene_kind"] = ["biosynthetic"]
                            if "translation" not in new_feat.qualifiers:
                                try:
                                    cds_seq = new_feat.extract(sub_seq)
                                    new_feat.qualifiers["translation"] = [str(cds_seq.translate(to_stop=True))]
                                except Exception:
                                    pass
                            if not _cds_has_translation(new_feat):
                                continue
                            rec.features.append(new_feat)

            SeqIO.write(rec, str(out_file), "genbank")
            staged_files.append(out_file)

    return staged_files


def find_bigscape_db(bs_dir: str | Path) -> Path | None:
    """Locate SQLite database file produced by BiG-SCAPE."""
    p = Path(bs_dir).expanduser().resolve()
    candidates = [
        p / f"{p.name}.db",
        p / "output.db",
        p / "bigscape.db",
    ]
    for c in candidates:
        if c.is_file():
            return c
    dbs = sorted(p.glob("*.db"))
    if dbs:
        return dbs[0]
    return None


def run_bigscape(
    input_dir: str | Path,
    output_dir: str | Path,
    pfam_path: Path | None = None,
    mibig_ref_dir: Path | None = None,
    cores: int | None = 4,
    cutoff: float | None = 0.30,
    mix: bool = False,
    include_singletons: bool = False,
    force_gbk: bool = True,
    no_trees: bool = True,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
) -> Path:
    """Execute BiG-SCAPE 2 clustering over input candidate BGC GenBank files."""
    in_p = Path(input_dir).expanduser().resolve()
    out_p = Path(output_dir).expanduser().resolve()
    out_p.mkdir(parents=True, exist_ok=True)

    # 1. Caching check: if database exists and has family rows, reuse completed output
    db_file = find_bigscape_db(out_p)
    if db_file and db_file.is_file():
        try:
            conn = sqlite3.connect(str(db_file))
            count = conn.cursor().execute("SELECT count(*) FROM family").fetchone()[0]
            conn.close()
            if count > 0:
                msg = f"Reused completed BiG-SCAPE output: {out_p}"
                if reporter:
                    reporter.progress(msg, log_file=log_file)
                else:
                    print(f"  • {msg}")
                return out_p
        except Exception:
            pass

    verify_bigscape_dependencies()
    resolved_pfam = pfam_path or find_pfam_database()

    cmd: list[str] = [
        sys.executable,
        "-m",
        "big_scape",
        "cluster",
        "-i",
        str(in_p),
        "-o",
        str(out_p),
        "-p",
        str(resolved_pfam),
        "--include-gbk",
        "*",
        "--quiet",
    ]

    if cores:
        cmd.extend(["--cores", str(cores)])

    if cutoff is not None:
        cmd.extend(["--gcf-cutoffs", str(cutoff)])

    if no_trees:
        cmd.append("--no-trees")
    if force_gbk:
        cmd.append("--force-gbk")
    if mix:
        cmd.append("--mix")
    if include_singletons:
        cmd.append("--include-singletons")

    resolved_mibig_ref = mibig_ref_dir or find_bigscape_mibig_ref()
    if resolved_mibig_ref and resolved_mibig_ref.is_dir():
        cmd.extend(["--reference-dir", str(resolved_mibig_ref)])

    cutoff_display = cutoff if cutoff is not None else 0.30
    if reporter:
        reporter.progress(
            f"Executing BiG-SCAPE 2 (cutoff={cutoff_display}) on {in_p.name}...",
            log_file=log_file,
        )

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        err_msg = res.stderr.strip() or res.stdout.strip()
        raise RuntimeError(f"BiG-SCAPE execution failed (exit {res.returncode}): {err_msg[:500]}")

    return out_p


def parse_bigscape_results(
    bigscape_dir: str | Path,
    cutoff_str: str = "c0.3",
) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """Parse BiG-SCAPE 2 outputs to retrieve GCF assignments and network edges.

    Returns:
        tuple[dict[bgc_id, family_id], list[edge_dict]]
    """
    bs_dir = Path(bigscape_dir).expanduser().resolve()
    gcf_map: dict[str, str] = {}
    edges: list[dict[str, Any]] = []

    # 1. Search for TSV clustering files in output_files/
    clustering_tsvs = list(bs_dir.glob("output_files/**/*clustering*.tsv")) + list(
        bs_dir.glob("**/*clustering*.tsv")
    )

    for tsv in clustering_tsvs:
        try:
            with open(tsv, encoding="utf-8") as fh:
                reader = csv.DictReader(fh, delimiter="\t")
                for row in reader:
                    rec = row.get("Record") or row.get("GBK") or ""
                    fam = row.get("Family") or row.get("Family_ID") or ""
                    if rec and fam:
                        # Clean suffix if needed (e.g. cluster_1.gbk_region_1 -> cluster_1)
                        clean_rec = rec.split(".gbk")[0]
                        gcf_map[clean_rec] = fam
                        gcf_map[rec] = fam
        except Exception:
            continue

    # 2. If TSV didn't yield results, check SQLite database
    db_file = find_bigscape_db(bs_dir)
    if not gcf_map and db_file and db_file.is_file():
        try:
            conn = sqlite3.connect(str(db_file))
            cur = conn.cursor()
            query = """
                SELECT g.path, f.id
                FROM bgc_record_family brf
                JOIN bgc_record br ON brf.record_id = br.id
                JOIN gbk g ON br.gbk_id = g.id
                JOIN family f ON brf.family_id = f.id
            """
            for gbk_path, fam_id in cur.execute(query).fetchall():
                stem = Path(gbk_path).stem
                fam_str = f"FAM_{fam_id:05d}"
                gcf_map[stem] = fam_str
            conn.close()
        except Exception:
            pass

    # 3. Search for network distance files
    network_files = list(bs_dir.glob("output_files/**/*.network")) + list(bs_dir.glob("**/*.network"))
    for net in network_files:
        try:
            with open(net, encoding="utf-8") as fh:
                reader = csv.DictReader(fh, delimiter="\t")
                for row in reader:
                    r_a = row.get("Record_a") or row.get("GBK_a") or ""
                    r_b = row.get("Record_b") or row.get("GBK_b") or ""
                    dist = row.get("distance")
                    if r_a and r_b and dist is not None:
                        try:
                            dist_val = float(dist)
                            edges.append(
                                {
                                    "source": r_a.split(".gbk")[0],
                                    "target": r_b.split(".gbk")[0],
                                    "distance": dist_val,
                                }
                            )
                        except ValueError:
                            pass
        except Exception:
            continue

    return gcf_map, edges


def annotate_raw_bgcs_with_bigscape(
    raw_bgcs: list[Any],
    gcf_map: dict[str, str],
) -> int:
    """Decorate RawBGC instances with BiG-SCAPE GCF family identifiers."""
    annotated = 0
    for idx, bgc in enumerate(raw_bgcs):
        tool_name = getattr(bgc, "tool_name", "tool").replace(" ", "_")
        orig_id = getattr(bgc, "original_id", f"bgc_{idx+1}").replace(" ", "_")
        keys = [
            f"{tool_name}_{orig_id}",
            orig_id,
            getattr(bgc, "scaffold", ""),
        ]
        assigned_gcf = None
        for k in keys:
            if k in gcf_map:
                assigned_gcf = gcf_map[k]
                break

        if assigned_gcf:
            bgc.metadata["gcf_id"] = assigned_gcf
            bgc.metadata["bigscape_family"] = assigned_gcf
            annotated += 1

    return annotated
