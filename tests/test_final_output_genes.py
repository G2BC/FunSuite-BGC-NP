"""T636: the final output carries every Gene Prediction gene, with its BGC Annotate summary and CoreFinder's label, in genes.tsv, the GenBank and the GFF3 (a tiny synthetic sample; no tool runs)."""

from __future__ import annotations

import csv
from pathlib import Path

from Bio import SeqIO

from funsuite_bgc_np.final_genes import COREFINDER_QUALIFIER, corefinder_facts
from funsuite_bgc_np.final_output import GENE_COLUMNS, export_final_output
from final_genes_testkit import LABELS, TAGS, report, tree


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def _gbk_cds(path: Path) -> dict[str, dict[str, list[str]]]:
    return {f.qualifiers["locus_tag"][0]: f.qualifiers for r in SeqIO.parse(str(path), "genbank") for f in r.features if f.type == "CDS"}


def _gff3(path: Path) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, str]]]:
    """``(gene lines, first CDS lines)`` by locus tag, each as its attribute dict."""
    genes: dict[str, dict[str, str]] = {}
    cds: dict[str, dict[str, str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        f = line.split("\t")
        if line.startswith("#") or len(f) != 9 or f[2] not in ("gene", "CDS"):
            continue
        attributes = dict(a.split("=", 1) for a in f[8].split(";"))
        if f[2] == "gene":
            genes[attributes["locus_tag"]] = attributes
        else:
            cds.setdefault(attributes["ID"].removesuffix(".cds"), attributes)
    return genes, cds


def test_a_step0_sample_exports_every_gene_with_its_annotation_and_corefinder_label(tmp_path):
    root = tree(tmp_path)
    export_final_output(root)
    out = root / "h_final_output"
    rows = _rows(out / "S.genes.tsv")
    assert tuple(rows[0]) == GENE_COLUMNS
    assert [r["locus_tag"] for r in rows] == list(TAGS)  # the BGC's gene first, then the genes no BGC lists
    assert [(r["bgc_id"], r["in_bgc"]) for r in rows] == [("BGC_001", "yes"), ("", "no"), ("", "no")]
    assert [(r["corefinder_label"], r["corefinder_status"], r["corefinder_scope"]) for r in rows] == [(LABELS[t], "labelled", "sequence") for t in TAGS]
    assert {r["role"] for r in rows} == {"unknown"} and {r["level"] for r in rows} == {"E5"} and {r["product"] for r in rows} == {"hypothetical protein"}
    cds = _gbk_cds(out / "S.gbk")
    assert sorted(cds) == list(TAGS)
    for tag in TAGS:
        q = cds[tag]
        assert q["fs_role"] == ["unknown"] and q["fs_level"] == ["E5"] and q["fs_integrity"] == ["not_applicable"] and q["product"] == ["hypothetical protein"], tag
        assert q[COREFINDER_QUALIFIER] == [LABELS[tag]] and "fs_method" in q and any(n.startswith("BGC Annotate: ") for n in q["note"]), tag
    genes, first_cds = _gff3(out / "S.gff3")
    assert sorted(genes) == list(TAGS) == sorted(first_cds)
    for tag in TAGS:
        a = first_cds[tag]
        assert a["fs_role"] == "unknown" and a["fs_level"] == "E5" and a["product"] == "hypothetical protein" and a[COREFINDER_QUALIFIER] == LABELS[tag] and "fs_note" in a, tag
    assert genes["S_g1"]["bgc"] == "BGC_001" and "bgc" not in genes["S_g2"] and "bgc" not in genes["S_g3"]  # bgc=<ids> only on a gene of a BGC


def test_a_gene_corefinder_did_not_label_says_why(tmp_path):
    data = report(drop_label="S_g3")
    export_final_output(tree(tmp_path, data))
    rows = {r["locus_tag"]: r for r in _rows(tmp_path / "S" / "h_final_output" / "S.genes.tsv")}
    assert (rows["S_g3"]["corefinder_label"], rows["S_g3"]["corefinder_scope"]) == ("", "")
    assert rows["S_g3"]["corefinder_status"] == "not_labelled: CoreFinder named no label for the gene"
    assert COREFINDER_QUALIFIER not in _gbk_cds(tmp_path / "S" / "h_final_output" / "S.gbk")["S_g3"]  # no label, no qualifier
    skipped = {"status": "completed", "scope": "sequence", "sequences": [{"sequence_id": "S", "cds_count": 200, "cap": 127, "status": "skipped", "reason": "200 CDS, above the 127-CDS cap"}]}
    stripped = report(corefinder=skipped)
    for gene in [*stripped["bgcs"][0]["genes"], *stripped["genes_outside_bgcs"]]:
        gene["annotations"] = {}
    facts = corefinder_facts(stripped)
    assert {f["status"] for f in facts.values()} == {"skipped: 200 CDS, above the 127-CDS cap"} and {f["scope"] for f in facts.values()} == {""}
    # a Gene Prediction report with no CoreFinder record at all is not_run (CoreFinder always runs with Gene Prediction); a failed run says its error
    none = report(corefinder={})
    for gene in [*none["bgcs"][0]["genes"], *none["genes_outside_bgcs"]]:
        gene["annotations"] = {}
    assert {f["status"] for f in corefinder_facts(none).values()} == {"not_run: the report records no CoreFinder run"}
    failed = report(corefinder={"status": "failed", "error": "BGC-Finder exited 1"})
    for gene in [*failed["bgcs"][0]["genes"], *failed["genes_outside_bgcs"]]:
        gene["annotations"] = {}
    assert {f["status"] for f in corefinder_facts(failed).values()} == {"failed: BGC-Finder exited 1"}


def test_a_genome_report_keeps_its_rows_and_gets_the_new_columns_empty(tmp_path):
    data = report(outside=False, step0=False, corefinder={})
    for gene in data["bgcs"][0]["genes"]:
        gene["annotations"] = {}
    root = tree(tmp_path, data, step0_genes=None)
    export_final_output(root)
    out = root / "h_final_output"
    rows = _rows(out / "S.genes.tsv")
    assert [r["locus_tag"] for r in rows] == ["S_g1"] and rows[0]["bgc_id"] == "BGC_001"  # the genes of the BGCs alone, as before
    assert (rows[0]["in_bgc"], rows[0]["corefinder_label"], rows[0]["corefinder_status"], rows[0]["corefinder_scope"]) == ("yes", "", "", "")
    cds = _gbk_cds(out / "S.gbk")
    assert "fs_role" in cds["S_g1"] and COREFINDER_QUALIFIER not in cds["S_g1"] and "fs_role" not in cds["S_g2"] and "fs_role" not in cds["S_g3"]  # no summary for a gene no BGC lists
    readme = (out / "README.txt").read_text(encoding="utf-8")
    assert "This report records no genes outside the BGCs (the input is a genome" in readme


def test_a_genome_run_of_corefinder_per_bgc_has_the_bgc_scope():
    data = report(outside=False, step0=False, corefinder={"status": "completed", "output_dir": "x", "bgcs_enriched": 1})
    facts = corefinder_facts(data)
    assert facts["S_g1"] == {"label": "biosynthetic", "status": "labelled", "scope": "bgc"}


def test_an_older_step0_report_exports_the_bgc_genes_and_says_so(tmp_path):
    data = report(outside=False)  # input_from_step gene_prediction, no genes_outside_bgcs: written before T614
    root = tree(tmp_path, data)
    export_final_output(root)
    out = root / "h_final_output"
    assert [r["locus_tag"] for r in _rows(out / "S.genes.tsv")] == ["S_g1"]
    assert "This report records no genes outside the BGCs (a Gene Prediction report written before T614)" in (out / "README.txt").read_text(encoding="utf-8")


def test_a_whole_sequence_bgc_lists_every_gene_once_and_nothing_is_outside(tmp_path):
    """The whole-sequence BGC of a Gene Prediction Starship (T589): every gene is a gene of the BGC, ``genes_outside_bgcs`` is ``[]``: the rows are as before, now with the CoreFinder columns."""
    data = report()
    data["bgcs"][0]["genes"] = [*data["bgcs"][0]["genes"], *({k: v for k, v in gene.items() if k != "scaffold"} for gene in data["genes_outside_bgcs"])]
    data["bgcs"][0]["whole_sequence"] = {"rule_version": "1", "reason": "no detector called a BGC", "input_from_step": "gene_prediction", "start": 1, "end": 160, "gene_count": 3}
    data["genes_outside_bgcs"] = []
    root = tree(tmp_path, data)
    export_final_output(root)
    out = root / "h_final_output"
    rows = _rows(out / "S.genes.tsv")
    assert [(r["locus_tag"], r["bgc_id"], r["in_bgc"], r["corefinder_label"]) for r in rows] == [(t, "BGC_001", "yes", LABELS[t]) for t in TAGS]
    assert "This report records no genes outside the BGCs" not in (out / "README.txt").read_text(encoding="utf-8")  # recorded, and none
    assert sorted(_gbk_cds(out / "S.gbk")) == list(TAGS) and all("fs_role" in q for q in _gbk_cds(out / "S.gbk").values())


def test_the_scope_is_the_recorded_word_as_written():
    """``corefinder_scope`` prints ``metadata.corefinder.scope`` as it is; a run that records none is the per-BGC run."""
    recorded = report(corefinder={"status": "completed", "scope": "sequence", "sequences": []})
    assert {fact["scope"] for fact in corefinder_facts(recorded).values()} == {"sequence"}
    assert {fact["scope"] for fact in corefinder_facts(report(corefinder={"status": "completed"})).values()} == {"bgc"}


def test_a_gene_a_window_labelled_has_the_window_scope():
    """T637: the run's scope stays ``sequence``; a gene a window of a longer sequence labelled records ``annotations.corefinder_window`` and is ``window``."""
    data = report(corefinder={"status": "completed", "scope": "sequence", "sequences": []})
    windowed = data["genes_outside_bgcs"][0]
    windowed.setdefault("annotations", {})["corefinder_window"] = 2
    facts = corefinder_facts(data)
    assert facts[windowed["locus_tag"]]["scope"] == "window"
    assert {fact["scope"] for tag, fact in facts.items() if tag != windowed["locus_tag"]} == {"sequence"}


def test_the_final_genes_and_bgc_tables_carry_the_independent_level_t731():
    """``level_independent`` after ``level`` in genes.tsv, ``annotation_level_counts_independent`` after ``annotation_level_counts`` in bgc_summary.tsv: the report's values, empty = not assessed."""
    from funsuite_bgc_np.final_output import BGC_SUMMARY_COLUMNS, bgc_summary_rows, gene_rows

    assert GENE_COLUMNS[GENE_COLUMNS.index("level") + 1] == "level_independent"
    assert BGC_SUMMARY_COLUMNS[BGC_SUMMARY_COLUMNS.index("annotation_level_counts") + 1] == "annotation_level_counts_independent"

    def gene(tag: str, level: str, independent: str | None) -> dict:
        annotation = {"role": "tailoring", "level": level, "protein_class": None, "ec": [], "flags": []}
        if independent is not None:
            annotation["level_independent"] = independent
        return {"locus_tag": tag, "start": 1, "end": 9, "strand": 1, "annotation": annotation}

    assessed = {"consolidated_id": "BGC_001", "genes": [gene("G1", "E1", "E3"), gene("G2", "E3", "E3")], "annotation": {"level_counts": {"E1": 1, "E2": 0, "E3": 1, "E4": 0, "E5": 0}, "level_counts_independent": {"E1": 0, "E2": 0, "E3": 2, "E4": 0, "E5": 0}}}
    unassessed = {"consolidated_id": "BGC_002", "genes": [gene("G3", "E2", None)], "annotation": {"level_counts": {"E1": 0, "E2": 1, "E3": 0, "E4": 0, "E5": 0}, "level_counts_independent": None}}
    older = {"consolidated_id": "BGC_003", "genes": [gene("G4", "E4", None)], "annotation": {"level_counts": {"E4": 1}}}  # a report from before T437: no key at all
    data = {"sample_id": "S", "bgcs": [assessed, unassessed, older]}
    genes = {row["locus_tag"]: row for row in gene_rows(data)}
    assert [(genes[t]["level"], genes[t]["level_independent"]) for t in ("G1", "G2", "G3", "G4")] == [("E1", "E3"), ("E3", "E3"), ("E2", None), ("E4", None)]
    bgcs = {row["bgc_id"]: row for row in bgc_summary_rows(data, {})}
    assert (bgcs["BGC_001"]["annotation_level_counts"], bgcs["BGC_001"]["annotation_level_counts_independent"]) == ("E1=1;E3=1", "E3=2")
    assert bgcs["BGC_002"]["annotation_level_counts_independent"] is None and bgcs["BGC_003"]["annotation_level_counts_independent"] is None


def test_the_final_output_carries_every_cazy_family_of_a_gene_t811(tmp_path):
    """``cazy_families`` in genes.tsv (after ``protein_class``), ``fs_cazy_families`` in the GenBank and the GFF3: a catalytic family and a module comma separated in the recorded order (S_g1, in a BGC), a gene
    with none (``[]``: S_g2) and a summary written before T810 (``null``: S_g3) write no value; the README says what the column is."""
    from urllib.parse import unquote

    data = report()
    data["bgcs"][0]["genes"][0]["annotation"].update({"protein_class": "carbohydrate_active_enzyme", "subclass": "GH55", "cazy_families": ["GH55", "CBM50"]})
    data["genes_outside_bgcs"][0]["annotation"]["cazy_families"] = []
    assert data["genes_outside_bgcs"][1]["annotation"].get("cazy_families") is None
    root = tree(tmp_path, data)
    export_final_output(root)
    out = root / "h_final_output"
    assert GENE_COLUMNS[GENE_COLUMNS.index("protein_class") + 1] == "cazy_families"
    rows = {r["locus_tag"]: r for r in _rows(out / "S.genes.tsv")}
    assert [rows[t]["cazy_families"] for t in TAGS] == ["GH55,CBM50", "", ""]
    cds = _gbk_cds(out / "S.gbk")
    assert cds["S_g1"]["fs_cazy_families"] == ["GH55,CBM50"] and cds["S_g1"]["fs_subclass"] == ["GH55"]
    assert "fs_cazy_families" not in cds["S_g2"] and "fs_cazy_families" not in cds["S_g3"]
    _, first_cds = _gff3(out / "S.gff3")
    assert unquote(first_cds["S_g1"]["fs_cazy_families"]) == "GH55,CBM50"
    assert "fs_cazy_families" not in first_cds["S_g2"] and "fs_cazy_families" not in first_cds["S_g3"]
    assert "cazy_families (genes.tsv; fs_cazy_families" in (out / "README.txt").read_text(encoding="utf-8")
