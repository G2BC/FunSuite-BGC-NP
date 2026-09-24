"""The single-genome starfish parser, bound to real starfish 1.1.0 output (T31).

``tests/fixtures/starfish`` is a ``funsuite starfish`` run on *A. fumigatus* Af293
(``GCF_000002655.1``, GenBank with gene models: the ``filt_intersect`` set) and
``tests/fixtures/starfish/no_gene_models`` the same assembly without gene models (the ``filt``
set). Every expected value below is read from those upstream files, never restated by hand.
"""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

from funsuite_bgc_np.consolidation.parsers.starfish import (
    STARFISH_CAPTAIN_TAG,
    STARFISH_FAMILY_MAX_EVALUE,
    STARFISH_MANIFEST,
    STARFISH_OUT_OF_SCOPE,
    STARFISH_SCOPE,
    StarfishParser,
    StarfishScopeError,
    select_family_hits,
)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "starfish"
NO_GENE_MODELS = FIXTURE / "no_gene_models"
RUNS = [FIXTURE, NO_GENE_MODELS]
SAMPLE = "GCF_000002655.1"
#: The upstream tutorial's family selection, verbatim; ``$1`` is the ``--tblout`` table.
TUTORIAL_FAMILY_PIPELINE = (
    "perl -p -e 's/ +/\\t/g' \"$1\" | cut -f1,3,5 | grep -v '#' | sort -k3,3g | awk '!x[$1]++'"
)


def _manifest(run: Path) -> dict:
    return json.loads((run / STARFISH_MANIFEST).read_text(encoding="utf-8"))


def _rows(path: Path) -> list[list[str]]:
    return [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines() if line]


def _gene_map(run: Path) -> dict[str, str]:
    with open(run / "input" / "gene_map.tsv", encoding="utf-8", newline="") as handle:
        return {row["starfish_gene"]: row["gene_id"] for row in csv.DictReader(handle, delimiter="\t")}


def _contig_map(run: Path) -> dict[str, str]:
    with open(run / "input" / "contig_map.tsv", encoding="utf-8", newline="") as handle:
        return {row["starfish_contig"]: row["contig"] for row in csv.DictReader(handle, delimiter="\t")}


def _original_id(run: Path, starfish_id: str) -> str:
    prefix = f"{_manifest(run)['genome_id']}_"
    return _gene_map(run).get(starfish_id) or starfish_id.removeprefix(prefix)


def _tutorial_families(tblout: Path) -> dict[str, tuple[str, str]]:
    proc = subprocess.run(
        ["sh", "-c", TUTORIAL_FAMILY_PIPELINE, "sh", str(tblout)],
        env={**os.environ, "LC_ALL": "C"},
        capture_output=True,
        text=True,
        check=True,
    )
    rows = (line.split("\t") for line in proc.stdout.splitlines() if line)
    return {target: (profile, evalue) for target, profile, evalue in rows}


@pytest.fixture(scope="module", params=RUNS, ids=["filt_intersect", "no_gene_models"])
def run(request) -> Path:
    return request.param


@pytest.fixture(scope="module")
def captains(run):
    return StarfishParser().parse_candidate_captains(run, SAMPLE)


# --------------------------------------------------------------------------------------------
# The fixture is what the wrapper describes (guards the tests below against a stale copy)
# --------------------------------------------------------------------------------------------


def test_fixtures_are_the_two_annotate_sets():
    assert _manifest(FIXTURE)["outputs"]["annotate_set"] == "filt_intersect"
    assert _manifest(NO_GENE_MODELS)["outputs"]["annotate_set"] == "filt"
    for run in RUNS:
        manifest = _manifest(run)
        assert manifest["scope"] == STARFISH_SCOPE
        assert manifest["sample"] == SAMPLE
        read = [v for k, v in manifest["outputs"].items() if v and k not in ("annotate_set", "consolidated_gff")]
        for name in read + [manifest["files"]["contig_map"], manifest["files"]["gene_map"]]:
            assert (run / name).is_file(), name


def test_parser_constants_match_the_wrapper():
    from funsuite_bgc_np import starfish as wrapper

    assert STARFISH_MANIFEST == wrapper.STARFISH_MANIFEST
    assert STARFISH_SCOPE == wrapper.STARFISH_SCOPE
    assert STARFISH_CAPTAIN_TAG == wrapper.STARFISH_GENE_TAG
    options = wrapper.STARFISH_FAMILY_HMMSEARCH_OPTIONS
    assert float(options[options.index("-E") + 1]) == STARFISH_FAMILY_MAX_EVALUE


# --------------------------------------------------------------------------------------------
# Layouts pinned against the real files
# --------------------------------------------------------------------------------------------


def test_sketch_bed_is_one_based_copy_of_the_annotate_gff(run):
    """BED columns 2-3 are GFF columns 4-5 verbatim (not UCSC 0-based); column 8 is '.'."""
    manifest = _manifest(run)
    gff = {}
    for fields in _rows(run / manifest["outputs"]["gff"]):
        name = re.search(r"Name=([^;]+)", fields[8]).group(1)
        gff[name] = (fields[0], fields[3], fields[4], fields[6])
    bed = _rows(run / manifest["outputs"]["sketch_bed"])
    assert all(len(row) == 8 and row[7] == "." for row in bed)
    tyr_rows = [row for row in bed if row[4] == STARFISH_CAPTAIN_TAG]
    assert tyr_rows
    for contig, begin, end, gene, _tag, strand, _hood, _ann in tyr_rows:
        assert gff[gene] == (contig, begin, end, strand)


def test_mat_rows_carry_an_empty_second_field(run):
    """``sketch`` prints ``<hood>\\t`` then ``\\t<count>``: data rows are one field wider."""
    header, *rows = _rows(run / _manifest(run)["outputs"]["sketch_mat"])
    assert header == ["neighborhoodID", "tyr", "size.bp", "size.genes", "distinctAnnotations", "annotationCoverage"]
    assert rows and all(len(row) == len(header) + 1 and row[1] == "" for row in rows)


# --------------------------------------------------------------------------------------------
# Records
# --------------------------------------------------------------------------------------------


def test_every_tyr_gene_appears_once_with_its_gff_coordinates(run, captains):
    manifest = _manifest(run)
    ids = [gene for gene, tag in _rows(run / manifest["outputs"]["ids"]) if tag == STARFISH_CAPTAIN_TAG]
    assert len(captains) == len(ids) == manifest["candidate_captains"]
    contigs = _contig_map(run)
    gff = {
        re.search(r"Name=([^;]+)", f[8]).group(1): (contigs[f[0]], int(f[3]), int(f[4]), {"+": 1, "-": -1}[f[6]])
        for f in _rows(run / manifest["outputs"]["gff"])
    }
    by_gene = {c.gene_id: c for c in captains}
    assert len(by_gene) == len(captains)
    for starfish_id in ids:
        record = by_gene[_original_id(run, starfish_id)]
        assert (record.contig, record.start, record.end, record.strand) == gff[starfish_id]
        assert 1 <= record.start <= record.end


def test_neighbourhood_is_the_sketch_span_not_an_element(run, captains):
    manifest = _manifest(run)
    prefix = f"{manifest['genome_id']}_"
    bed = _rows(run / manifest["outputs"]["sketch_bed"])
    size_bp = {row[0]: int(row[3]) for row in _rows(run / manifest["outputs"]["sketch_mat"])[1:]}
    for record in captains:
        hood = prefix + record.neighbourhood_id
        rows = [row for row in bed if row[6] == hood]
        assert record.neighbourhood_start == min(int(row[1]) for row in rows)
        assert record.neighbourhood_end == max(int(row[2]) for row in rows)
        assert record.neighbourhood_end - record.neighbourhood_start + 1 == size_bp[hood]
        assert record.neighbourhood_start <= record.start <= record.end <= record.neighbourhood_end


def test_neighbourhood_with_genes_between_captains_keeps_their_span():
    """s00002 of the annotated run holds the captain and two input genes that overlap it."""
    records = {c.neighbourhood_id: c for c in StarfishParser().parse_candidate_captains(FIXTURE, SAMPLE)}
    manifest = _manifest(FIXTURE)
    hood_rows = [row for row in _rows(FIXTURE / manifest["outputs"]["sketch_bed"]) if row[6].endswith("_s00002")]
    assert [row[4] for row in hood_rows].count(STARFISH_CAPTAIN_TAG) == 1 and len(hood_rows) > 1
    record = records["s00002"]
    assert record.neighbourhood_end == max(int(row[2]) for row in hood_rows) > record.end


def test_gene_origin_comes_from_the_rename_files(run, captains):
    manifest = _manifest(run)
    stem = manifest["outputs"]["ids"].removesuffix(f".{manifest['outputs']['annotate_set']}.ids")
    predicted = {new for _, new in _rows(run / f"{stem}.filt.old2new.ids")}
    renamed = {}
    if manifest["outputs"]["annotate_set"] == "filt_intersect":
        renamed = dict(_rows(run / f"{stem}.filt_intersect.new2overlap.ids"))
    expected = {}
    for gene, _tag in _rows(run / manifest["outputs"]["ids"]):
        origin = "existing" if gene in renamed.values() else "predicted"
        assert origin == "existing" or (gene in predicted and gene not in renamed)
        expected[_original_id(run, gene)] = origin
    assert {c.gene_id: c.gene_origin for c in captains} == expected
    if run == NO_GENE_MODELS:
        assert {c.gene_origin for c in captains} == {"predicted"}
    else:
        assert {c.gene_origin for c in captains} == {"predicted", "existing"}


def test_family_is_the_tutorial_pipeline_result(run, captains):
    tblout = run / _manifest(run)["outputs"]["family_tblout"]
    tutorial = _tutorial_families(tblout)
    scores = {}
    for line in tblout.read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            fields = line.split()
            scores[(fields[0], fields[2])] = float(fields[5])
    starfish_ids = {_original_id(run, gene): gene for gene, _ in _rows(run / _manifest(run)["outputs"]["ids"])}
    for record in captains:
        gene = starfish_ids[record.gene_id]
        profile, evalue = tutorial[gene]
        assert record.captain_family == profile
        assert record.family_evalue == float(evalue)
        assert record.family_bitscore == scores[(gene, profile)]


def test_every_record_has_no_boundary(run, captains):
    method = _manifest(run)["method"]
    assert method.startswith("upstream:starfish@")
    for record in captains:
        assert record.boundaries is None
        assert record.boundary_method == "not_computed"
        assert record.scope == "single-genome"
        assert record.method == method
        with pytest.raises(ValidationError):
            record.boundaries = (record.neighbourhood_start, record.neighbourhood_end)
        with pytest.raises(ValidationError):
            record.boundary_method = "starfish-insert"


def test_ids_round_trip_without_the_genome_id_prefix(run, captains):
    genome_id = _manifest(run)["genome_id"]
    originals = set(_gene_map(run).values())
    contigs = set(_contig_map(run).values())
    for record in captains:
        for value in (record.gene_id, record.contig, record.neighbourhood_id):
            assert genome_id not in value
        assert record.contig in contigs
        if record.gene_origin == "existing":
            assert record.gene_id in originals
        else:
            assert re.fullmatch(rf"{STARFISH_CAPTAIN_TAG}\d+", record.gene_id)
        assert re.fullmatch(r"s\d{5}", record.neighbourhood_id)


def test_known_scaffolds_are_honoured():
    records = StarfishParser().parse_candidate_captains(FIXTURE, SAMPLE, known_scaffolds={"NC_007194.1"})
    assert {"NC_007194.1"} <= {r.contig for r in records}


# --------------------------------------------------------------------------------------------
# Family selection: synthetic tables through the same shell pipeline
# --------------------------------------------------------------------------------------------


def _tblout_row(target: str, profile: str, evalue: str, score: str) -> str:
    return (
        f"{target:<25} -          {profile:<20} -          {evalue:>9} {score:>6}   0.0 {evalue:>9} "
        f"{score:>6}   0.0   1.0   1   0   0   1   1   1   1 -"
    )


def test_family_ties_are_broken_as_lc_all_c_sort_does(tmp_path):
    table = tmp_path / "ties.out"
    table.write_text(
        "\n".join(
            [
                "# target name  accession  query name  accession  E-value  score",
                _tblout_row("capA", "zetaFam", "1e-10", "50.0"),
                _tblout_row("capA", "alphaFam", "1e-10", "49.0"),
                _tblout_row("capA", "clade1", "1.0e-10", "48.0"),
                _tblout_row("capB", "clade10", "2e-05", "10.0"),
                _tblout_row("capB", "clade1", "2e-05", "11.0"),
                _tblout_row("capC", "tardisFam", "3e-20", "70.0"),
                _tblout_row("capC", "galacticaFam", "1e-30", "90.0"),
                "#",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    tutorial = _tutorial_families(table)
    with open(table, encoding="utf-8") as handle:
        hits = select_family_hits(handle)
    assert {target: hit.profile for target, hit in hits.items()} == {t: p for t, (p, _) in tutorial.items()}
    assert hits["capA"].profile == "alphaFam" and hits["capA"].bitscore == 49.0
    assert hits["capB"].profile == "clade1" and hits["capB"].bitscore == 11.0
    assert hits["capC"].profile == "galacticaFam" and hits["capC"].evalue == 1e-30


def test_family_above_the_search_threshold_is_not_a_family():
    hits = select_family_hits([_tblout_row("capA", "clade3", "0.002", "5.0")])
    assert hits == {}


def test_captain_without_a_family_hit_keeps_null_fields(tmp_path):
    run = tmp_path / "starfish"
    shutil.copytree(FIXTURE, run, ignore=shutil.ignore_patterns("no_gene_models"))
    manifest = _manifest(run)
    tblout = run / manifest["outputs"]["family_tblout"]
    dropped = f"{manifest['genome_id']}_tyr11"
    lines = tblout.read_text(encoding="utf-8").splitlines(keepends=True)
    tblout.write_text("".join(line for line in lines if not line.startswith(f"{dropped} ")), encoding="utf-8")
    records = {r.gene_id: r for r in StarfishParser().parse_candidate_captains(run, SAMPLE)}
    orphan = records["tyr11"]
    assert (orphan.captain_family, orphan.family_evalue, orphan.family_bitscore) == (None, None, None)
    assert all(r.captain_family for gene, r in records.items() if gene != "tyr11")


# --------------------------------------------------------------------------------------------
# Scope: no element records, loud on element-finder output, blind to the T17 engine
# --------------------------------------------------------------------------------------------


def test_starfish_calls_no_bgc_and_no_element(run):
    parser = StarfishParser()
    assert parser.can_parse(run) is True
    assert parser.parse(run, SAMPLE) == []
    assert parser.parse_starships(run, SAMPLE) == []


@pytest.mark.parametrize(
    "name",
    ["x.elements.bed", "x.elements.feat", "x.insert.bed", "x.flank.singleDR.stats", "elementFinder/x.elements.fna"],
)
def test_element_finder_output_without_manifest_is_out_of_scope(tmp_path, name):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("scaffold_1\t9999\t45000\tship_01\n", encoding="utf-8")
    parser = StarfishParser()
    for call in (parser.can_parse, lambda d: parser.parse(d, SAMPLE), lambda d: parser.parse_starships(d, SAMPLE),
                 lambda d: parser.parse_candidate_captains(d, SAMPLE)):
        with pytest.raises(StarfishScopeError, match=re.escape(STARFISH_OUT_OF_SCOPE)):
            call(tmp_path)


def test_t17_engine_files_stay_unrecognised(tmp_path):
    (tmp_path / "starfish_elements.tsv").write_text("element_id\tcontig\tstart\tend\n", encoding="utf-8")
    (tmp_path / "starfish_summary.json").write_text('{"elements": []}', encoding="utf-8")
    parser = StarfishParser()
    assert parser.can_parse(tmp_path) is False
    assert parser.parse_candidate_captains(tmp_path, SAMPLE) == []


def test_manifest_of_another_scope_is_not_parsed(tmp_path):
    (tmp_path / STARFISH_MANIFEST).write_text(json.dumps({"scope": "multi-genome"}), encoding="utf-8")
    assert StarfishParser().can_parse(tmp_path) is False


# --------------------------------------------------------------------------------------------
# Inconsistent runs fail instead of guessing
# --------------------------------------------------------------------------------------------


def test_bed_missing_a_candidate_captain_raises(tmp_path):
    run = tmp_path / "starfish"
    shutil.copytree(NO_GENE_MODELS, run)
    bed = run / _manifest(run)["outputs"]["sketch_bed"]
    bed.write_text("".join(bed.read_text(encoding="utf-8").splitlines(keepends=True)[1:]), encoding="utf-8")
    with pytest.raises(ValueError, match="one to one"):
        StarfishParser().parse_candidate_captains(run, SAMPLE)


def test_zero_candidate_captains_is_an_empty_result(tmp_path):
    run = tmp_path / "starfish"
    shutil.copytree(NO_GENE_MODELS, run)
    manifest = _manifest(run)
    (run / manifest["outputs"]["ids"]).write_text("", encoding="utf-8")
    manifest["outputs"].update(sketch_bed=None, sketch_mat=None, family_tblout=None)
    manifest["candidate_captains"] = 0
    (run / STARFISH_MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    assert StarfishParser().parse_candidate_captains(run, SAMPLE) == []
