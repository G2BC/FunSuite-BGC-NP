"""The KnownClusterBlast data built from MIBiG 5.0rc1 with antiSMASH's own builder (T536): the entry routes, the NCBI route's GenBank
files, the content manifest, the install, the version label and the pre-flight.

Nothing here runs antiSMASH's builder, the network or ``funsuite setup``. The builder (``generate_knownclusterblast.py`` run by
``funsuite-kcb``) and the DIAMOND of antiSMASH's environment are stood in for by two small scripts that keep the interface (the
arguments, the files written) and nothing of the algorithm; the real builder is run by the maintainer script and ``funsuite setup``.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import sys
import tarfile
import textwrap
from pathlib import Path

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import AfterPosition, BeforePosition, FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import kcb_mibig5 as kcb
from funsuite_bgc_np import mibig_blast, ncbi_nuccore
from funsuite_bgc_np import refhits_db as refdb
from funsuite_bgc_np.consolidation.parsers import antismash as antismash_parser
from refhits_mibig_testkit import FIXTURE, JSON4, JSON5, Ncbi

REPO_ROOT = Path(__file__).resolve().parents[1]


# --------------------------------------------------------------------------------------------------------------------
# Stand-ins and fixtures


FAKE_BUILDER = textwrap.dedent(
    '''
    """The interface of antiSMASH's generate_knownclusterblast.py and none of its algorithm (a test double)."""
    import argparse, json, os
    from Bio import SeqIO

    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", required=True)
    args = parser.parse_args()
    clusters = []
    for name in sorted(os.listdir(args.data_dir)):
        directory = os.path.join(args.data_dir, name)
        entry = json.load(open(os.path.join(directory, "annotations.json")))
        record = SeqIO.read(os.path.join(directory, entry["accession"] + ".gbk"), "genbank")
        clusters.append((name, entry, [f for f in record.features if f.type == "CDS"]))
    with open("clusters.txt", "w") as tabs, open("legacy_proteins.fasta", "w") as legacy, open("proteins.fasta", "w") as new:
        for name, entry, cds in clusters:
            ids = [f.qualifiers.get("protein_id", f.qualifiers.get("locus_tag", f.qualifiers.get("gene", ["?"])))[0] for f in cds]
            tabs.write("\\t".join([name, "/".join(c["name"] for c in entry["compounds"]), "c1", "other", ";".join(ids), ";".join(ids)]) + "\\n")
            for f, ident in zip(cds, ids):
                legacy.write(f">{name}|c1|{int(f.location.start) + 1}-{int(f.location.end)}|{'+' if f.location.strand == 1 else '-'}|{ident}|x|{ident}\\n")
                legacy.write(f.qualifiers["translation"][0] + "\\n")
                new.write(f">{name}|{ident}\\n" + f.qualifiers["translation"][0] + "\\n")
    json.dump([], open("clusters.json", "w"))
    '''
)
FAKE_DIAMOND = textwrap.dedent(
    """\
    #!/bin/sh
    if [ "$1" = "version" ]; then echo "diamond version 2.2.6"; exit 0; fi
    if [ "$1" = "makedb" ]; then
      while [ $# -gt 0 ]; do if [ "$1" = "--db" ]; then shift; out="$1"; fi; shift; done
      echo "diamond database of the stand-in" > "$out"; exit 0
    fi
    exit 2
    """
)


def _gbk(name: str, proteins: list[tuple[str, str, str]]) -> str:
    """A GenBank record ``name`` of 3-base codon-free filler with one CDS per ``(protein id, translation, strand)``."""
    record = SeqRecord(Seq("A" * 3000), id=name, name=name, description="fixture")
    record.annotations["molecule_type"] = "DNA"
    for index, (protein_id, translation, strand) in enumerate(proteins):
        start = 100 + index * 600
        record.features.append(
            SeqFeature(
                FeatureLocation(start, start + 300, 1 if strand == "+" else -1),
                type="CDS",
                qualifiers={"protein_id": [protein_id], "product": [f"product {protein_id}"], "translation": [translation]},
            )
        )
    handle = io.StringIO()
    SeqIO.write(record, handle, "genbank")
    return handle.getvalue()


def _tar(path: Path, members: dict[str, bytes]) -> Path:
    with tarfile.open(path, "w:gz") as archive:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = 0
            archive.addfile(info, io.BytesIO(data))
    return path


def _pin(path: Path, url: str) -> refdb.PinnedFile:
    data = path.read_bytes()
    return refdb.PinnedFile(path.name, url, len(data), hashlib.sha256(data).hexdigest())


@pytest.fixture()
def sources(tmp_path: Path) -> dict[str, Path]:
    """The four pinned files of a small build: the real 5.0rc1 and 4.0 JSON fixtures, a 4.0 GenBank archive holding BGC0000355 and
    BGC0000016 (loci unchanged in 5.0rc1), and the stand-in builder."""
    folder = tmp_path / "sources"
    folder.mkdir()
    slice_text = (FIXTURE / "CM000174.1_3010494_3035305.gb").read_text(encoding="utf-8")
    fmq, found = ncbi_nuccore.locus_genbank(slice_text, "CM000174.1", 3035305 - 3010494 + 1, "BGC0000355")
    assert len(found.proteins) == 5
    other = _gbk("BGC0000016", [("AAA11111.1", "MKLVAA", "+"), ("AAA11112.1", "MSTTQE", "-")])
    gbk4 = _tar(folder / "mibig_gbk_4.0.tar.gz", {"mibig_gbk_4.0/BGC0000355.gbk": fmq.encode(), "mibig_gbk_4.0/BGC0000016.gbk": other.encode()})
    builder = folder / "generate_knownclusterblast.py"
    builder.write_text(FAKE_BUILDER, encoding="utf-8")
    json5, json4 = folder / refdb.MIBIG_JSON_5.name, folder / refdb.MIBIG_JSON_4.name
    json5.write_bytes(JSON5.read_bytes())
    json4.write_bytes(JSON4.read_bytes())
    return {kcb.BUILDER.name: builder, kcb.MIBIG_JSON_5.name: json5, kcb.MIBIG_JSON_4.name: json4, kcb.MIBIG_GBK_4.name: gbk4}


@pytest.fixture()
def stand_ins(tmp_path: Path, sources: dict[str, Path], monkeypatch: pytest.MonkeyPatch):
    """The pins and the committed content manifest of the tests' build, the antiSMASH database root, and the two tool stand-ins."""
    pins = tuple(_pin(path, f"https://example.invalid/{name}") for name, path in sources.items())
    by_name = {pin.name: pin for pin in pins}
    monkeypatch.setattr(kcb, "SOURCE_FILES", pins)
    monkeypatch.setattr(kcb, "BUILDER", by_name[kcb.BUILDER.name])
    monkeypatch.setattr(kcb, "MIBIG_JSON_5", by_name[refdb.MIBIG_JSON_5.name])
    monkeypatch.setattr(kcb, "MIBIG_JSON_4", by_name[refdb.MIBIG_JSON_4.name])
    monkeypatch.setattr(kcb, "MIBIG_GBK_4", by_name[kcb.MIBIG_GBK_4.name])
    content = tmp_path / "content.tsv"
    monkeypatch.setattr(kcb, "content_path", lambda: content)
    root = tmp_path / "databases"
    (root / "knownclusterblast" / "4.0").mkdir(parents=True)
    (root / "knownclusterblast" / "4.0" / "clusters.txt").write_text("BGC0000001.5\tx\tc1\tPKS\tA\tA\n", encoding="utf-8")
    monkeypatch.setenv("FUNSUITE_ANTISMASH_DIR", str(root))
    diamond = tmp_path / "bin" / "diamond"
    diamond.parent.mkdir()
    diamond.write_text(FAKE_DIAMOND, encoding="utf-8")
    diamond.chmod(0o755)
    served = {pin.url: sources[pin.name] for pin in pins}

    def fetch_file(url: str, target: Path) -> tuple[int, str]:
        data = served[url].read_bytes()
        target.write_bytes(data)
        return len(data), hashlib.sha256(data).hexdigest()

    return {"content": content, "root": root, "diamond": diamond, "fetch_file": fetch_file, "sources": sources, "pins": pins}


def _inputs(stand_ins, ncbi: Ncbi, **kwargs) -> kcb.BuildInputs:
    return kcb.BuildInputs(fetch=ncbi, python=Path(sys.executable), diamond=stand_ins["diamond"], threads=1, **kwargs)


# --------------------------------------------------------------------------------------------------------------------
# The entries and their routes


def test_active_entries_take_4_0s_genbank_when_their_loci_are_4_0s_else_ncbis(sources):
    plan = kcb.plan_entries(sources[kcb.MIBIG_JSON_5.name], sources[kcb.MIBIG_JSON_4.name], kcb.gbk4_member_names(sources[kcb.MIBIG_GBK_4.name]))
    routes = {entry.accession: (entry.version, entry.route) for entry in plan.entries}
    # the four active entries of the fixture, whatever their taxon (KnownClusterBlast is all taxa); pending and retired ones are left out
    assert routes == {
        "BGC0000016": ("4", kcb.ROUTE_GBK_4),
        "BGC0000355": ("5", kcb.ROUTE_GBK_4),
        "BGC0003175": ("1", kcb.ROUTE_NCBI),
        "BGC0003307": ("1", kcb.ROUTE_NCBI),
    }
    assert plan.status_counts == {"active": 4, "pending": 1, "retired": 1}
    assert plan.entries[0].cluster_id == "BGC0000016.4"
    assert plan.left_out == {} and plan.without_gbk_4 == []


def test_an_entry_with_4_0s_loci_but_no_4_0_genbank_file_comes_from_ncbi(sources):
    plan = kcb.plan_entries(sources[kcb.MIBIG_JSON_5.name], sources[kcb.MIBIG_JSON_4.name], ["BGC0000355"])
    assert {e.accession: e.route for e in plan.entries}["BGC0000016"] == kcb.ROUTE_NCBI
    assert plan.without_gbk_4 == ["BGC0000016"]


def test_an_ncbi_route_entry_that_lists_genes_mibig_added_is_left_out_and_said_so(tmp_path, sources):
    members = {}
    with tarfile.open(sources[kcb.MIBIG_JSON_5.name], "r:*") as archive:
        for member in archive:
            if member.isfile():
                members[member.name] = json.loads(archive.extractfile(member).read())
    members["mibig-5.0rc1-data/BGC0003307.json"]["genes"] = {"to_add": [{"id": "gliZ", "location": {"exons": [{"from": 1, "to": 90}], "strand": 1}, "translation": ""}]}
    json5 = _tar(tmp_path / "five.tar.gz", {name: json.dumps(data).encode() for name, data in members.items()})
    plan = kcb.plan_entries(json5, sources[kcb.MIBIG_JSON_4.name], kcb.gbk4_member_names(sources[kcb.MIBIG_GBK_4.name]))
    assert "BGC0003307" not in {e.accession for e in plan.entries}
    assert plan.left_out == {"BGC0003307": kcb.LEFT_OUT_TO_ADD}


def test_an_entry_version_that_is_not_a_positive_integer_stops_the_build(tmp_path, sources):
    entry = {"accession": "BGC0000355", "status": "active", "version": "5", "loci": []}
    json5 = _tar(tmp_path / "five.tar.gz", {"x/BGC0000355.json": json.dumps(entry).encode()})
    with pytest.raises(kcb.KcbBuildError, match="not a positive integer"):
        kcb.plan_entries(json5, sources[kcb.MIBIG_JSON_4.name], [])


def test_the_data_directory_holds_each_entrys_json_as_published_and_its_genbank_file(tmp_path, sources):
    plan = kcb.plan_entries(sources[kcb.MIBIG_JSON_5.name], sources[kcb.MIBIG_JSON_4.name], kcb.gbk4_member_names(sources[kcb.MIBIG_GBK_4.name]))
    ncbi = Ncbi()
    records, left_out, requests = kcb.write_data_directory(plan, sources[kcb.MIBIG_GBK_4.name], tmp_path / "data", ncbi)
    assert sorted(path.name for path in (tmp_path / "data").iterdir()) == ["BGC0000016.4", "BGC0000355.5", "BGC0003175.1", "BGC0003307.1"]
    for entry in plan.entries:
        folder = tmp_path / "data" / entry.cluster_id
        assert (folder / "annotations.json").read_bytes() == plan.raw_json[entry.accession]
        assert (folder / f"{entry.accession}.gbk").is_file()
    assert requests == 2 and ncbi.asked == [("PV026309", None, None), ("AY838877.1", 1, 27768)]
    assert records == {"BGC0003175": ("PV026309.1",), "BGC0003307": ("AY838877.1",)}
    assert left_out == {}


def test_an_ncbi_route_entry_that_is_a_genome_not_a_cluster_is_left_out_and_said_so(tmp_path, sources, monkeypatch):
    # BGC0003249 of 5.0rc1 names a whole Streptomyces chromosome (7,536 proteins) with no coordinates; here the gliotoxin entry (12
    # proteins) is over a lowered limit
    monkeypatch.setitem(kcb.TOOL_DEFAULTS["kcb_mibig5"], "max_entry_genes", 11)
    plan = kcb.plan_entries(sources[kcb.MIBIG_JSON_5.name], sources[kcb.MIBIG_JSON_4.name], kcb.gbk4_member_names(sources[kcb.MIBIG_GBK_4.name]))
    records, _left_out, _requests = kcb.write_data_directory(plan, sources[kcb.MIBIG_GBK_4.name], tmp_path / "data", Ncbi())
    assert plan.left_out == {"BGC0003307": kcb.LEFT_OUT_OVERSIZED}
    assert "BGC0003307" not in {entry.accession for entry in plan.entries} and "BGC0003307" not in records
    assert not (tmp_path / "data" / "BGC0003307.1").exists() and (tmp_path / "data" / "BGC0003175.1").is_dir()
    assert kcb.TOOL_DEFAULTS["kcb_mibig5"]["max_entry_genes"] == 11  # the patched value; the code's is 250
    monkeypatch.undo()
    assert kcb.TOOL_DEFAULTS["kcb_mibig5"]["max_entry_genes"] == 250 and "kcb_mibig5" in kcb.TOOL_DEFAULTS


def test_the_content_manifests_record_pins_the_version_ncbi_serves_for_an_accession_named_without_one(tmp_path, sources):
    plan = kcb.plan_entries(sources[kcb.MIBIG_JSON_5.name], sources[kcb.MIBIG_JSON_4.name], kcb.gbk4_member_names(sources[kcb.MIBIG_GBK_4.name]))
    ncbi = Ncbi()
    kcb.write_data_directory(plan, sources[kcb.MIBIG_GBK_4.name], tmp_path / "data", ncbi, {"BGC0003175": ["PV026309.1"]})
    assert ("PV026309.1", None, None) in ncbi.asked and ("PV026309", None, None) not in ncbi.asked


def test_an_ncbi_route_entry_without_a_fetcher_stops_the_build(tmp_path, sources):
    plan = kcb.plan_entries(sources[kcb.MIBIG_JSON_5.name], sources[kcb.MIBIG_JSON_4.name], kcb.gbk4_member_names(sources[kcb.MIBIG_GBK_4.name]))
    with pytest.raises(kcb.KcbBuildError, match="no fetcher was given"):
        kcb.write_data_directory(plan, sources[kcb.MIBIG_GBK_4.name], tmp_path / "data", None)


# --------------------------------------------------------------------------------------------------------------------
# The NCBI route's GenBank file


def _window_record(length: int = 1200) -> str:
    """A fetched window of 1,200 bases: a plain CDS, a CDS partial in the record itself inside the window, a CDS cut by each edge,
    a pseudo CDS, a CDS with no /translation, a CDS that starts with TTG (recorded with an M) and one with no identifier."""
    nt = "ATG" + "GCT" * 20 + "TAA"  # M + 20 A + stop
    protein = "M" + "A" * 20
    seq = (nt + "N" * 40) * 20
    record = SeqRecord(Seq(seq[:length]), id="TEST000001.1", name="TEST000001", description="window")
    record.annotations["molecule_type"] = "DNA"

    def cds(start, end, strand=1, **qualifiers):
        record.features.append(SeqFeature(FeatureLocation(start, end, strand), type="CDS", qualifiers={k: [v] if isinstance(v, str) else v for k, v in qualifiers.items()}))

    cds(0, 66, locus_tag="plain", translation=protein)  # 0..66: the nt at 0 is "ATG..."
    cds(43, 109, locus_tag="fuzzy_interior", translation="MKKK")
    record.features[-1].location = FeatureLocation(BeforePosition(43), 109, 1)
    cds(300, 366, locus_tag="pseudo", pseudo=[""], translation=None)
    cds(430, 496, locus_tag="no_translation")
    cds(560, 626, locus_tag="alt_start", transl_table="11", translation="M" + "A" * 20)
    cds(700, 766, protein_id="NOID.1", product="no gene or tag", translation=protein)
    cds(1100, 1190, locus_tag="cut_at_end", translation="MCUT")
    record.features[-1].location = FeatureLocation(1100, AfterPosition(length), 1)
    cds(0, 20, locus_tag="cut_at_start", translation="MCUT2")
    record.features[0].qualifiers.pop("translation", None)
    handle = io.StringIO()
    SeqIO.write(record, handle, "genbank")
    return handle.getvalue()


def test_the_genbank_file_of_a_window_keeps_what_mibig_4_0s_own_files_keep_and_says_what_it_left_out():
    text = _window_record()
    # the plain CDS and the interior fuzzy one differ in how they are translated; only the identifiers matter here
    out, found = ncbi_nuccore.locus_genbank(text, "TEST000001.1", 1200, "BGC9999999")
    record = SeqIO.read(io.StringIO(out), "genbank")
    assert record.id == "BGC9999999" and found.record_id == "TEST000001.1"
    kept = [f.qualifiers.get("locus_tag", f.qualifiers.get("protein_id"))[0] for f in record.features]
    assert kept == sorted(kept, key=lambda tag: next(f for f in record.features if tag in (f.qualifiers.get("locus_tag") or f.qualifiers["protein_id"])).location.start)
    assert "fuzzy_interior" in kept  # partial in the record itself: kept with the record's own translation
    assert "cut_at_end" not in kept  # a fuzzy end on the window's edge may be the window's cut
    assert any("cut by the locus boundary" in reason for reason in found.left_out)


def test_alternative_isoforms_sharing_a_locus_tag_are_renamed_as_mibigs_files_do_and_antismashs_loader_needs():
    record = SeqRecord(Seq("ATG" + "GCT" * 20 + "TAA") * 4, id="ISO000001.1", name="ISO000001", description="isoforms")
    record.annotations["molecule_type"] = "DNA"
    protein = "M" + "A" * 20
    for protein_id in ("P1.1", "P2.1", "P3.1"):
        record.features.append(
            SeqFeature(FeatureLocation(0, 66, 1), type="CDS", qualifiers={"locus_tag": ["GENE1"], "protein_id": [protein_id], "translation": [protein]})
        )
    handle = io.StringIO()
    SeqIO.write(record, handle, "genbank")
    out, found = ncbi_nuccore.locus_genbank(handle.getvalue(), "ISO000001.1", None, "BGC9999998")
    tags = [f.qualifiers["locus_tag"][0] for f in SeqIO.read(io.StringIO(out), "genbank").features]
    assert tags == ["GENE1", "GENE1_rename1", "GENE1_rename2"] and found.renamed == 2


def test_a_cluster_with_a_repeated_locus_tag_is_refused_before_it_is_installed(tmp_path):
    fasta = tmp_path / "legacy_proteins.fasta"
    fasta.write_text(">BGC1.1|c1|1-9|+|T1|a|P1\nMKV\n>BGC1.1|c1|1-9|+|T2|a|P2\nMKV\n>BGC2.1|c1|1-9|+|T1|a|P3\nMKV\n", encoding="utf-8")
    kcb.check_unique_locus_tags(fasta)  # the same tag in two clusters is fine
    fasta.write_text(fasta.read_text() + ">BGC1.1|c1|1-9|-|T1|a|P4\nMKV\n", encoding="utf-8")
    with pytest.raises(kcb.KcbBuildError, match=r"BGC1.1_T1"):
        kcb.check_unique_locus_tags(fasta)


def test_the_strict_reference_route_of_refhits_still_leaves_out_a_cut_or_pseudo_cds():
    found = ncbi_nuccore.locus_proteins(_window_record(), "TEST000001.1", 1200)
    assert found.left_out.get("CDS cut by the locus boundary", 0) >= 1 and found.left_out.get("pseudo CDS") == 1


def test_a_record_that_is_not_the_one_asked_for_is_refused():
    with pytest.raises(ncbi_nuccore.NuccoreError, match="not OTHER"):
        ncbi_nuccore.locus_genbank(_window_record(), "OTHER000001.1", 1200, "BGC0000001")


# --------------------------------------------------------------------------------------------------------------------
# The build, the content manifest, the install


def _build(tmp_path, stand_ins, ncbi=None, **kwargs):
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    downloads = {name: path for name, path in stand_ins["sources"].items()}
    return kcb.build_database(downloads, work, _inputs(stand_ins, ncbi or Ncbi(), **kwargs))


def test_a_build_runs_the_builder_makes_the_dmnd_and_writes_a_manifest_that_says_5_0rc1_pre_release(tmp_path, stand_ins):
    final, manifest, rows = _build(tmp_path, stand_ins, check_content=False)
    assert sorted(path.name for path in final.iterdir()) == ["clusters.txt", "funsuite_kcb_manifest.json", "proteins.dmnd", "proteins.fasta"]
    # the install is the builder's legacy_proteins.fasta (the seven fields antiSMASH 8.0.4 parses), named proteins.fasta
    assert (final / "proteins.fasta").read_text().splitlines()[0].count("|") == 6
    assert manifest["release_label"] == "5.0rc1 (pre-release)" and manifest["database_version"] == "5.0" and manifest["pre_release"] is True
    assert manifest["clusters"] == 4 and manifest["entries_by_route"] == {kcb.ROUTE_GBK_4: 2, kcb.ROUTE_NCBI: 2}
    assert manifest["diamond_version"] == "2.2.6"
    assert manifest["generate_databases"]["commit"] == kcb.GENERATE_DATABASES_COMMIT
    assert manifest["python_mibig"]["commit"] == kcb.PYTHON_MIBIG_COMMIT
    assert {row["entry"]: row["route"] for row in rows}["BGC0003307"] == kcb.ROUTE_NCBI
    gliotoxin = next(row for row in rows if row["entry"] == "BGC0003307")
    assert gliotoxin["proteins"] == "12" and gliotoxin["record"] == "AY838877.1" and gliotoxin["loci"] == "AY838877.1:1-27768"


def test_a_build_that_differs_from_the_committed_content_manifest_installs_nothing(tmp_path, stand_ins):
    _final, _manifest, rows = _build(tmp_path, stand_ins, check_content=False)
    stand_ins["content"].write_text(kcb.content_manifest_text(rows), encoding="utf-8")
    shutil_rmtree(tmp_path / "work")
    _build(tmp_path, stand_ins)  # equal: accepted
    shutil_rmtree(tmp_path / "work")
    changed = [dict(row, sha256="0" * 64) if row["entry"] == "BGC0000016" else row for row in rows]
    stand_ins["content"].write_text(kcb.content_manifest_text(changed), encoding="utf-8")
    with pytest.raises(kcb.KcbContentMismatch, match=r"BGC0000016: sha256 differs"):
        _build(tmp_path, stand_ins)


def shutil_rmtree(path: Path) -> None:
    import shutil

    shutil.rmtree(path)


def test_content_differences_name_every_kind_of_change():
    base = {"entry": "BGC0000001", "entry_version": "1", "route": "mibig_gbk_4.0", "loci": "A:1-2", "record": "-", "proteins": "3", "sha256": "a" * 64}
    assert kcb.content_differences([base], [base]) == []
    assert kcb.content_differences([base], []) == ["BGC0000001: built, not in the content manifest"]
    assert kcb.content_differences([], [base]) == ["BGC0000001: in the content manifest, not built"]
    assert kcb.content_differences([dict(base, proteins="4", sha256="b" * 64)], [base]) == ["BGC0000001: proteins, sha256 differ"]


def test_entry_rows_hash_what_the_builder_wrote_for_the_entry(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "clusters.txt").write_text("BGC0000001.1\tx\tc1\tPKS\tT1\tP1\n", encoding="utf-8")
    (out / "legacy_proteins.fasta").write_text(">BGC0000001.1|c1|1-9|+|T1|a|P1\nMKV\n", encoding="utf-8")
    entry = kcb.KcbEntry("BGC0000001", "1", (("A.1", 1, 9),), kcb.ROUTE_GBK_4)
    first = kcb.entry_rows([entry], {}, out)[0]
    assert first["proteins"] == "1" and first["loci"] == "A.1:1-9" and first["record"] == "-"
    (out / "legacy_proteins.fasta").write_text(">BGC0000001.1|c1|1-9|+|T1|a|P1\nMKI\n", encoding="utf-8")
    assert kcb.entry_rows([entry], {}, out)[0]["sha256"] != first["sha256"]
    (out / "clusters.txt").write_text("BGC0000002.1\tx\tc1\tPKS\tT1\tP1\n", encoding="utf-8")
    with pytest.raises(kcb.KcbBuildError, match="no active entry|wrote no cluster"):
        kcb.entry_rows([entry], {}, out)


def test_setup_installs_the_build_beside_antismashs_own_4_0_and_the_preflight_accepts_it(tmp_path, stand_ins):
    _final, _manifest, rows = _build(tmp_path, stand_ins, check_content=False)
    stand_ins["content"].write_text(kcb.content_manifest_text(rows), encoding="utf-8")
    shutil_rmtree(tmp_path / "work")
    root = stand_ins["root"]
    assert "5.0" in (kcb.newest_database_problem(root) or "") or "would read version 4.0" in (kcb.newest_database_problem(root) or "")
    health = kcb.check_kcb_mibig5_health()
    assert health["ready"] is False and "funsuite setup --tools kcb_mibig5" in health["errors"][0] and "4.0" in health["errors"][0]
    destination = kcb.bootstrap_kcb_mibig5(fetch_file=stand_ins["fetch_file"], inputs=_inputs(stand_ins, Ncbi()))
    assert destination == root / "knownclusterblast" / "5.0"
    assert (root / "knownclusterblast" / "4.0" / "clusters.txt").is_file()  # antiSMASH's own data stays
    assert not [p for p in root.iterdir() if p.name.startswith(".funsuite-kcb")]  # the scratch directory is gone
    health = kcb.check_kcb_mibig5_health()
    assert health["ready"] is True and health["clusters"] == 4 and health["release"] == "5.0rc1 (pre-release)"
    # a second setup finds it complete and builds nothing
    again = kcb.bootstrap_kcb_mibig5(fetch_file=lambda *_: (_ for _ in ()).throw(AssertionError("downloaded")), inputs=_inputs(stand_ins, Ncbi()))
    assert again == destination


def test_a_changed_file_a_newer_directory_or_a_foreign_5_0_makes_the_preflight_refuse(tmp_path, stand_ins):
    _final, _manifest, rows = _build(tmp_path, stand_ins, check_content=False)
    stand_ins["content"].write_text(kcb.content_manifest_text(rows), encoding="utf-8")
    shutil_rmtree(tmp_path / "work")
    destination = kcb.bootstrap_kcb_mibig5(fetch_file=stand_ins["fetch_file"], inputs=_inputs(stand_ins, Ncbi()))
    assert kcb.check_kcb_mibig5_health()["ready"]
    (destination / "clusters.txt").write_text("tampered\n", encoding="utf-8")
    assert "clusters.txt is not the file its manifest records" in kcb.check_kcb_mibig5_health()["errors"][0]
    shutil_rmtree(destination)
    destination = kcb.bootstrap_kcb_mibig5(fetch_file=stand_ins["fetch_file"], inputs=_inputs(stand_ins, Ncbi()))
    assert kcb.check_kcb_mibig5_health()["ready"]
    newer = stand_ins["root"] / "knownclusterblast" / "6.0"
    newer.mkdir()
    (newer / "clusters.txt").write_text("x\n", encoding="utf-8")
    assert "would read version 6.0, not MIBiG 5.0rc1 (pre-release)'s (5.0)" in kcb.check_kcb_mibig5_health()["errors"][0]
    shutil_rmtree(newer)
    foreign = stand_ins["root"] / "knownclusterblast" / "5.0"
    (foreign / kcb.MANIFEST_FILE).unlink()
    assert "funsuite_kcb_manifest.json is missing" in kcb.check_kcb_mibig5_health()["errors"][0]
    # a 5.0 that is no FunSuite build is not replaced by setup
    with pytest.raises(kcb.KcbBuildError, match="is not a FunSuite build"):
        kcb.bootstrap_kcb_mibig5(fetch_file=stand_ins["fetch_file"], inputs=_inputs(stand_ins, Ncbi()))


def test_setup_without_the_builders_environment_is_a_loud_failure_not_a_fallback(stand_ins, monkeypatch):
    monkeypatch.delenv("FUNSUITE_KCB_ENV", raising=False)
    with pytest.raises(kcb.KcbBuildError, match="FUNSUITE_KCB_ENV"):
        kcb.bootstrap_kcb_mibig5(fetch_file=stand_ins["fetch_file"], inputs=kcb.BuildInputs(diamond=stand_ins["diamond"]))
    monkeypatch.delenv("FUNSUITE_ANTISMASH_ENV", raising=False)
    with pytest.raises(kcb.KcbBuildError, match="FUNSUITE_ANTISMASH_ENV"):
        kcb.bootstrap_kcb_mibig5(fetch_file=stand_ins["fetch_file"], inputs=kcb.BuildInputs(python=Path(sys.executable)))


def test_a_download_that_is_not_the_pinned_file_stops_setup(stand_ins):
    def corrupt(url: str, target: Path) -> tuple[int, str]:
        target.write_bytes(b"not the file")
        return 12, "0" * 64

    with pytest.raises(refdb.PinMismatch):
        kcb.bootstrap_kcb_mibig5(fetch_file=corrupt, inputs=_inputs(stand_ins, Ncbi()))
    assert not (stand_ins["root"] / "knownclusterblast" / "5.0").exists()


# --------------------------------------------------------------------------------------------------------------------
# The version label


def test_the_release_is_read_from_the_manifest_never_from_the_directory_name(tmp_path, stand_ins):
    root = stand_ins["root"]
    assert kcb.data_version_label("4.0", root) == "4.0"  # antiSMASH's own
    assert kcb.data_version_label(None, root) is None
    directory = root / "knownclusterblast" / "5.0"
    directory.mkdir()
    (directory / "clusters.txt").write_text("x\ty\tc1\tz\tt\tp\n", encoding="utf-8")
    assert kcb.data_version_label("5.0", root) == "5.0"  # a 5.0 with no manifest is just a number
    (directory / kcb.MANIFEST_FILE).write_text(json.dumps({"release_label": "5.0rc1 (pre-release)"}), encoding="utf-8")
    assert kcb.data_version_label("5.0", root) == "5.0rc1 (pre-release)"
    assert kcb.release_label(directory) == "5.0rc1 (pre-release)" and kcb.release_label(root / "knownclusterblast" / "4.0") is None
    assert mibig_blast.kcb_data_version(directory / "clusters.txt") == "5.0rc1 (pre-release)"
    assert mibig_blast.kcb_data_version(root / "knownclusterblast" / "4.0" / "clusters.txt") == "4.0"
    assert antismash_parser._kcb_release("5.0") == "5.0rc1 (pre-release)" and antismash_parser._kcb_release("4.0") == "4.0"
    assert antismash_parser._kcb_release(None) is None


def test_the_search_must_resolve_to_the_verified_build_unless_the_user_named_a_directory(tmp_path, stand_ins):
    root = stand_ins["root"]
    problem = kcb.resolved_database_problem(root / "knownclusterblast" / "4.0" / "clusters.txt")
    assert problem is not None and "is MIBiG 4.0, not 5.0rc1 (pre-release)" in problem and "funsuite setup --tools kcb_mibig5" in problem


def test_the_antismash_and_mibig_blast_preflights_refuse_antismashs_own_4_0_as_the_newest_data(stand_ins, monkeypatch, tmp_path):
    from unittest.mock import patch

    from funsuite_bgc_np.setup_tools import check_tool_health

    root = stand_ins["root"]
    found = {"antismash": "/x/antismash", "download-antismash-databases": "/x/download-antismash-databases"}
    with (
        patch("funsuite_bgc_np.setup_tools.find_antismash_binaries", return_value=found),
        patch("funsuite_bgc_np.setup_tools.antismash_binaries_problem", return_value=None),
        patch("funsuite_bgc_np.setup_tools.antismash_python", return_value=Path("/x/python")),
        patch("funsuite_bgc_np.setup_tools.check_antismash_databases", return_value=True),
        patch("funsuite_bgc_np.setup_tools.check_nrpys_import", return_value=None),
    ):
        health = check_tool_health("antismash", annotation_profile="minimal")
        assert health["ready"] is False and health["assets"]["knownclusterblast_mibig5"] is False
        assert any("funsuite setup --tools kcb_mibig5" in error and "would read version 4.0" in error for error in health["errors"])
    # FunSuite's own search: the default resolution must be the build; a directory the user names is theirs and is used alone
    dmnd = root / "knownclusterblast" / "4.0" / "proteins.dmnd"
    dmnd.write_text("x", encoding="utf-8")
    clusters = root / "knownclusterblast" / "4.0" / "clusters.txt"
    with (
        patch("funsuite_bgc_np.mibig_blast.find_mibig_database", return_value=(dmnd, None, clusters)),
        patch("funsuite_bgc_np.mibig_blast.resolve_binary", return_value="/bin/tool"),
        patch("funsuite_bgc_np.mibig_blast.diamond_binary_problem", return_value=None),
    ):
        health = check_tool_health("mibig_blast")
        assert health["ready"] is False and health["assets"]["knownclusterblast_mibig5"] is False
        assert "is MIBiG 4.0, not 5.0rc1 (pre-release)" in health["errors"][0]
        monkeypatch.setenv("FUNSUITE_MIBIG_DIR", str(root / "knownclusterblast" / "4.0"))
        health = check_tool_health("mibig_blast")
        assert health["ready"] is True and "knownclusterblast_mibig5" not in health["assets"]


# --------------------------------------------------------------------------------------------------------------------
# What is committed


def test_the_committed_content_manifest_is_well_formed_and_holds_the_gliotoxin_entry():
    rows = kcb.read_content_manifest(REPO_ROOT / "src" / "funsuite_bgc_np" / "resources" / "kcb" / kcb.CONTENT_FILE)
    entries = [row["entry"] for row in rows]
    assert entries == sorted(entries) and len(set(entries)) == len(entries) > 2500
    routes = {row["route"] for row in rows}
    assert routes == {kcb.ROUTE_GBK_4, kcb.ROUTE_NCBI}
    gliotoxin = next(row for row in rows if row["entry"] == "BGC0003307")
    assert gliotoxin["route"] == kcb.ROUTE_NCBI and gliotoxin["proteins"] == "12" and gliotoxin["loci"] == "AY838877.1:1-27768"
    assert "BGC0000361" not in entries  # gliotoxin's MIBiG 4.0 entry is retired
    # the genome-sized entry and the four whose genes MIBiG added are left out (the installed manifest lists them)
    assert not {"BGC0003249", "BGC0003182", "BGC0003196", "BGC0003324", "BGC0003386"} & set(entries)
    assert max(int(row["proteins"]) for row in rows) <= kcb.TOOL_DEFAULTS["kcb_mibig5"]["max_entry_genes"]
    for row in rows:
        assert len(row["sha256"]) == 64 and int(row["proteins"]) >= 0
        assert (row["route"] == kcb.ROUTE_NCBI) == (row["record"] != "-")
    # every record an NCBI-route entry was fetched as carries a version: setup fetches exactly that one again
    assert all("." in record for row in rows for record in row["record"].split(";") if record != "-")


def test_the_builder_and_python_mibig_are_pinned_where_the_environment_and_the_post_deploy_script_say():
    post_deploy = (REPO_ROOT / "workflow" / "envs" / "kcb.post-deploy.sh").read_text(encoding="utf-8")
    assert kcb.PYTHON_MIBIG_COMMIT in post_deploy and kcb.PYTHON_MIBIG_ARCHIVE_SHA256 in post_deploy
    spec = (REPO_ROOT / "workflow" / "envs" / "kcb.yaml").read_text(encoding="utf-8")
    assert "name: funsuite-kcb" in spec and "helperlibs=0.2.1" in spec and "setuptools=71.0.4" in spec
    assert kcb.GENERATE_DATABASES_COMMIT in kcb.BUILDER.url and kcb.BUILDER.size == 9208 and len(kcb.BUILDER.sha256) == 64
    assert kcb.RELEASE_LABEL == refdb.MIBIG_RELEASE_LABEL == "5.0rc1 (pre-release)"
    assert kcb.MIBIG_JSON_5 is refdb.MIBIG_JSON_5 and kcb.MIBIG_JSON_4 is refdb.MIBIG_JSON_4
    assert kcb.DATABASE_VERSION == "5.0" and all(part.isdigit() for part in kcb.DATABASE_VERSION.split("."))  # antiSMASH reads numbers only


def test_setup_knows_the_tool_its_environment_and_its_variable():
    from funsuite_bgc_np import setup_envs, setup_tools

    step = setup_tools.SETUP_STEP_BY_TOOL["kcb_mibig5"]
    assert step.requires == ("antismash",) and set(step.helpers) == {"kcb", "antismash"}
    assert "kcb_mibig5" in setup_tools.KNOWN_TOOLS
    spec = setup_envs.TOOL_ENVS["kcb"]
    assert spec.variable == "FUNSUITE_KCB_ENV" and spec.name == "funsuite-kcb" and not spec.carries_funsuite
    assert spec.post_deploy is not None and spec.post_deploy.is_file()
    order = [s.tool for s in setup_tools.setup_plan(["kcb_mibig5"])]
    assert order.index("antismash") < order.index("kcb_mibig5")
    # the MIBiG search is verified against the 5.0rc1 build, so a setup that selects both builds it first
    order = [s.tool for s in setup_tools.setup_plan(["mibig_blast", "kcb_mibig5"])]
    assert order.index("kcb_mibig5") < order.index("mibig_blast")
    assert "kcb_mibig5" in setup_tools.SETUP_STEP_BY_TOOL["mibig_blast"].after
    assert os.environ.get("FUNSUITE_KCB_ENV") is None  # a unit test starts without the host's variable
