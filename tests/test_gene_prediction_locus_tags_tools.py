"""Gene Prediction: do the tools of BGC Mining accept a ``.`` inside a locus tag? (T551, T544 D9; integration tier.)

T544 D9 decided the locus tag ``<record id>_g<NNNNN>`` with the record id kept as it is, dot and version included (``SSB000001.1_g00010``), and a
fallback to the id with its dots replaced by ``_`` if any tool of BGC Mining refuses a dot in a tag. This test settles it: it makes a real Gene Prediction
GenBank on a record named ``SSB000001.1`` and runs antiSMASH 8.0.4 (profile ``full``, which includes its CASSIS stage), FunBGCeX, ``cassis.pl`` and
BiG-SCAPE on it through the ``funsuite`` commands, then reads each tool's own output for the dotted tags. The sequence is a 60 kb slice of the
*A. fumigatus* Af293 chromosome 6 around the gliotoxin cluster (NC_007199.1, 2,330,001-2,390,000, public RefSeq), and the genes are the 24 that geneML
1.3.2 predicted on it, recorded in ``fixtures/gene_prediction/real/geneml_af293_chr6_gliotoxin60k.cds_structures.txt``, so no predictor runs here.

Each test skips, naming the variable, when the tool's helper environment is not stored (``funsuite setup``, then a fresh activation). They take minutes
(antiSMASH ``full`` about 13 minutes on 2 CPUs, ``cassis.pl`` about 4, BiG-SCAPE with its scan of the 2,632 MIBiG references more than an hour).
"""

from __future__ import annotations

import csv
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from Bio import SeqIO

from funsuite_bgc_np.consolidation.models import GenePredictionMember, GenePredictorRun
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.gene_prediction.step import finish_step

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_gene_prediction_identity_roundtrip import candidates_from_table  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL = REPO_ROOT / "tests" / "fixtures" / "gene_prediction" / "real"
RECORD_ID = "SSB000001.1"
GLIOTOXIN_SLICE = REAL / "af293_chr6_gliotoxin60k.fasta"
GLIOTOXIN_GENES = REAL / "geneml_af293_chr6_gliotoxin60k.cds_structures.txt"
DOTTED = f"{RECORD_ID}_g"


def _require(variable: str) -> str:
    value = os.environ.get(variable)
    if not value or not Path(value).exists():
        pytest.skip(f"{variable} is not set to an existing directory: run `funsuite setup` and activate the environment afresh")
    return value


@pytest.fixture(scope="module")
def step0(tmp_path_factory: pytest.TempPathFactory) -> SimpleNamespace:
    """A Gene Prediction output on the gliotoxin slice named ``SSB000001.1`` (``tags``: its locus tags; ``sample``: the folder holding its GenBank, which the tools read)."""
    root = tmp_path_factory.mktemp("dots")
    sequence = str(next(SeqIO.parse(str(GLIOTOXIN_SLICE), "fasta")).seq).upper()
    source = root / "in" / f"{RECORD_ID}.fasta"
    source.parent.mkdir()
    source.write_text(f">{RECORD_ID}\n{sequence}\n", encoding="utf-8")
    guard = check_single_sequence_input(source, 1_192_580)
    assert guard.accepted, guard.messages()
    candidates = candidates_from_table(GLIOTOXIN_GENES, "geneml", "1.3.2", RECORD_ID)
    outcome = finish_step(
        guard, root / "step0", sample_id=RECORD_ID, strategy="geneml",
        members=[GenePredictionMember(tool="geneml", label="geneML", role="predictor", installed=True, run=True)],
        runs=[GenePredictorRun(tool="geneml", label="geneML", role="predictor", state="answered", required=True, genes_called=24)],
        candidates=candidates, labels={"geneml": "geneML"},
    )
    assert len(outcome.tagged) == 24 and all(tag.startswith(DOTTED) and "." in tag for tag, _ in outcome.tagged)
    sample = root / "sample"
    sample.mkdir()
    (sample / f"{RECORD_ID}.gbk").write_bytes(outcome.files["genbank"].read_bytes())
    return SimpleNamespace(outcome=outcome, sample=sample, tags={tag for tag, _ in outcome.tagged})


def _funsuite(*argv: str, cwd: Path, timeout: int) -> subprocess.CompletedProcess[str]:
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    return subprocess.run(
        [sys.executable, "-m", "funsuite_bgc_np.cli", *argv, "--log-dir", str(cwd / "logs")],
        cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout, check=False,
    )


@pytest.mark.integration
def test_antismash_8_with_cassis_reads_and_names_the_dotted_tags(step0: SimpleNamespace, tmp_path: Path) -> None:
    _require("FUNSUITE_ANTISMASH_ENV")
    result = _funsuite("antismash", str(step0.sample), "--output-dir", str(tmp_path / "out"), "--cpus", "2", cwd=tmp_path, timeout=3600)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    json_file = next((tmp_path / "out").rglob(f"{RECORD_ID}.json"))  # where under the output directory depends on the sample's name: find it
    out = json_file.parent
    document = json.loads(json_file.read_text(encoding="utf-8"))
    cds_tags = {
        feature["qualifiers"]["locus_tag"][0]
        for record in document["records"]
        for feature in record["features"]
        if feature["type"] == "CDS" and "locus_tag" in feature["qualifiers"]
    }
    assert cds_tags == step0.tags  # every dotted tag is a CDS of antiSMASH's record, unchanged
    regions = [feature for record in document["records"] for feature in record["features"] if feature["type"] == "region"]
    assert regions, "antiSMASH found no region on the gliotoxin slice"
    promoters = (out / f"{RECORD_ID}_promoter_positions.csv").read_text(encoding="utf-8")  # CASSIS' stage names its promoters by the tags
    assert DOTTED in promoters
    region_files = sorted(out.glob("*region*.gbk"))
    assert region_files and all(DOTTED in path.read_text(encoding="utf-8") for path in region_files)


@pytest.mark.integration
def test_funbgcex_reads_the_dotted_tags_and_names_them_in_its_tables(step0: SimpleNamespace, tmp_path: Path) -> None:
    _require("FUNSUITE_FUNBGCEX_ENV")
    result = _funsuite("funbgcex", str(step0.sample), "--output-dir", str(tmp_path / "out"), cwd=tmp_path, timeout=1800)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    analysis = next((tmp_path / "out").rglob(f"{RECORD_ID}_analysis.csv"))
    with open(analysis, encoding="utf-8", newline="") as handle:
        tags = {row["locus_tag"] for row in csv.DictReader(handle)}
    assert tags == step0.tags  # none renamed to FunBGCeX's own PROTEIN<digits> (it does that for a CDS with no tag)
    with open(next((tmp_path / "out").rglob("allBGCs.csv")), encoding="utf-8", newline="") as handle:
        bgcs = list(csv.DictReader(handle))
    assert bgcs and all(row["Locus tag start"].startswith(DOTTED) and row["Locus tag end"].startswith(DOTTED) for row in bgcs)


@pytest.mark.integration
def test_cassis_runs_on_an_anchor_with_a_dotted_tag(step0: SimpleNamespace, tmp_path: Path) -> None:
    _require("FUNSUITE_CASSIS_ENV")
    _require("FUNSUITE_MEME_DIR")
    anchor = f"{RECORD_ID}_g00110"  # the NRPS (A-T-C) gene of the gliotoxin cluster in this prediction
    result = _funsuite("cassis", str(step0.sample), "--output-dir", str(tmp_path / "out"), "--anchor", anchor, "--cpus", "2", cwd=tmp_path, timeout=3600)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    runs = list((tmp_path / "out").rglob("*_cassis_runs.json"))
    assert runs, "no CASSIS run record"
    record = json.loads(runs[0].read_text(encoding="utf-8"))
    assert anchor in json.dumps(record)  # the anchor, dot and all, is what cassis.pl was run on and reported
    assert any(anchor in path.name for path in (tmp_path / "out").rglob("*") if path.is_file())


@pytest.mark.integration
def test_bigscape_clusters_the_dotted_tags(step0: SimpleNamespace, tmp_path: Path) -> None:
    _require("FUNSUITE_BIGSCAPE_ENV")
    _require("FUNSUITE_FUNBGCEX_ENV")
    mined = _funsuite("funbgcex", str(step0.sample), "--output-dir", str(tmp_path / "mined"), cwd=tmp_path, timeout=1800)
    assert mined.returncode == 0, mined.stdout[-2000:] + mined.stderr[-2000:]
    result = _funsuite("bigscape", str(tmp_path / "mined"), "--output-dir", str(tmp_path / "bigscape"), "--cpus", "2", cwd=tmp_path, timeout=14400)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    log = next((tmp_path / "bigscape").glob("funsuite_*[0-9].log")).read_text(encoding="utf-8", errors="replace")
    assert "Loading 2 query GBKs" in log  # the two BGCs FunBGCeX found, each a GenBank whose locus tags hold a dot
    assert " ERROR " not in log
    # its database holds the CDS of the two query BGCs (the genes FunBGCeX counts), whose GenBank names carry the dotted tags
    with open(next((tmp_path / "mined").rglob("allBGCs.csv")), encoding="utf-8", newline="") as handle:
        genes = sum(int(row["Number of genes"]) for row in csv.DictReader(handle))
    with sqlite3.connect(str(next((tmp_path / "bigscape").glob("*.db")))) as database:
        stored = database.execute("select count(*) from cds where gbk_id in (select id from gbk where path like ?)", (f"%{DOTTED}%",)).fetchone()[0]
    assert stored == genes > 0
