"""Trim a real ``eggnog_mapper`` run and the installed eggNOG 7 data to the fixture of the annotator (T271).

Usage (from the repository root, with the funsuite package importable)::

    python tests/fixtures/annotation/eggnog_mapper/trim_eggnog_fixture.py \
        <results>/<sample> <eggnog data dir> tests/fixtures/annotation/eggnog_mapper

``<results>/<sample>`` holds the BGC Mining report, its GenBank and a ``funsuite bgc-annotate`` run with
``eggnog_mapper`` (``bgc_annotate/raw/eggnog_mapper/<chunk>/emapper.emapper.*``); the data directory is what
``funsuite setup --tools eggnog`` installed (its ``go-basic.obo``, ``eggnog.taxa.db`` and ``ncbi_cog/`` are read).

The fixture keeps (README.md says why each one):

* ``proteins.fasta``: the proteins of :data:`KEEP`, named by locus tag, as the BGC Mining GenBank gives them;
* ``bgcs.json``: the consolidated BGCs of those proteins (their ids and members among :data:`KEEP`);
* ``emapper.emapper.annotations``, ``.seed_orthologs``, ``.dropped``: eggNOG-mapper's own rows for those proteins (queries
  named by sequence key), unchanged; of the comment lines only the annotation-confidence legend and the applied-filters
  block are kept (the others name the run's time, paths and command line);
* ``go-basic.obo``: the header of the release's GO file and the ``[Term]`` stanzas of the GO terms those rows name, each
  cut to its ``id``, ``name``, ``namespace`` and ``alt_id`` lines (all the annotator reads);
* ``eggnog.taxa.db``: eggNOG's taxonomy cut to the levels of the orthologous groups those rows name (the ``species``
  table, its own schema, the rows unchanged, inserted in taxid order);
* ``ncbi_cog/cog-24.fun.tab`` (whole) and ``ncbi_cog/cog-24.def.tab`` (the lines of the COGs those rows name).

The same input gives the same bytes.
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
from pathlib import Path

from funsuite_bgc_np import eggnog as eg
from funsuite_bgc_np.bgc_annotate import load_scope

#: BGC proteins of A. fumigatus Af293 chromosome 6 (README.md says what each one shows).
KEEP: tuple[str, ...] = (
    "AFUA_6G00380",
    "AFUA_6G03570",
    "AFUA_6G09530",
    "AFUA_6G09540",
    "AFUA_6G09610",
    "AFUA_6G09630",
    "AFUA_6G09660",
    "AFUA_6G09690",
    "AFUA_6G09710",
    "AFUA_6G09730",
    "AFUA_6G09770",
    "AFUA_6G09780",
    "AFUA_6G13945",
)
#: The comment lines of the annotations file that are kept: the legend of ``annotation_confidence`` and the
#: applied-filters block.
KEPT_COMMENTS = ("## annotation_confidence", "## confidence ", "## applied filters", "##   ")


def _rows(path: Path, keys: set[str], header_prefix: str, keep_comments: tuple[str, ...] = ()) -> str:
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
        if line.startswith("##"):
            if any(line.startswith(prefix) for prefix in keep_comments):
                lines.append(line)
            continue
        if line.startswith(header_prefix):
            lines.append(line)
            continue
        if line.split("\t", 1)[0] in keys:
            lines.append(line)
    return "".join(lines)


def _obo(path: Path, wanted: set[str]) -> str:
    header: list[str] = []
    stanzas: list[str] = []
    current: list[str] = []
    in_header = True
    ids: set[str] = set()

    def flush() -> None:
        if current and current[0] == "[Term]\n" and ids & wanted:
            stanzas.append("".join(current) + "\n")

    for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
        if line.startswith("["):
            in_header = False
            flush()
            current, ids = [line], set()
            continue
        if in_header:
            if line.strip():
                header.append(line)
            continue
        key = line.split(": ", 1)[0]
        if key in ("id", "name", "namespace", "alt_id"):
            current.append(line)
            if key in ("id", "alt_id"):
                ids.add(line.split(": ", 1)[1].strip())
    flush()
    return "".join(header) + "\n" + "".join(stanzas)


def main(sample: Path, data_dir: Path, out: Path) -> None:
    scope = load_scope(sample / "consolidated" / "fungi_bgc_consolidated.json")
    key_of = {tag: gene.seq_key for tag, gene in scope.genes.items()}
    keys = {key_of[tag] for tag in KEEP}
    chunks = sorted((sample / "bgc_annotate" / "raw" / "eggnog_mapper").iterdir())
    assert len(chunks) == 1, f"one chunk expected, found {len(chunks)}"
    chunk = chunks[0]
    out.mkdir(parents=True, exist_ok=True)
    translations = {key: protein.translation for key, protein in scope.proteins.items()}
    (out / "proteins.fasta").write_text("".join(f">{tag}\n{translations[key_of[tag]]}\n" for tag in KEEP), encoding="utf-8")
    bgcs = {
        bgc.bgc_id: [tag for tag in bgc.locus_tags if tag in KEEP]
        for bgc in scope.bgcs
        if any(tag in KEEP for tag in bgc.locus_tags)
    }
    (out / "bgcs.json").write_text(json.dumps(bgcs, indent=2) + "\n", encoding="utf-8")
    prefix = eg.OUTPUT_PREFIX
    annotations = _rows(chunk / f"{prefix}{eg.ANNOTATIONS_SUFFIX}", keys, "#query", KEPT_COMMENTS)
    (out / f"{prefix}{eg.ANNOTATIONS_SUFFIX}").write_text(annotations, encoding="utf-8")
    (out / f"{prefix}{eg.SEED_ORTHOLOGS_SUFFIX}").write_text(_rows(chunk / f"{prefix}{eg.SEED_ORTHOLOGS_SUFFIX}", keys, "#qseqid"), encoding="utf-8")
    (out / f"{prefix}{eg.DROPPED_SUFFIX}").write_text(_rows(chunk / f"{prefix}{eg.DROPPED_SUFFIX}", keys, "#query"), encoding="utf-8")
    read = eg.read_annotations(out / f"{prefix}{eg.ANNOTATIONS_SUFFIX}")
    wanted = {go for annotation in read.values() for go in annotation.items("GOs")}
    (out / eg.GO_OBO).write_text(_obo(data_dir / eg.GO_OBO, wanted), encoding="utf-8")
    from funsuite_bgc_np.bgc_annotate.eggnog import og_parts

    taxids = sorted({int(og_parts(og)["taxid"]) for a in read.values() for og in a.items("eggNOG_OGs") if og_parts(og)["taxid"]})
    source = sqlite3.connect(f"{(data_dir / eg.TAXA_DB).resolve().as_uri()}?mode=ro&immutable=1", uri=True)
    schema = source.execute("SELECT sql FROM sqlite_master WHERE name = 'species'").fetchone()[0]
    marks = ",".join("?" * len(taxids))
    rows = source.execute(f"SELECT * FROM species WHERE taxid IN ({marks}) ORDER BY taxid", taxids).fetchall()
    source.close()
    target_db = out / eg.TAXA_DB
    target_db.unlink(missing_ok=True)
    target = sqlite3.connect(target_db)
    target.execute(schema)
    target.executemany(f"INSERT INTO species VALUES ({','.join('?' * len(rows[0]))})", rows)
    target.commit()
    target.close()
    cog_dir = out / eg.NCBI_COG_DIR
    cog_dir.mkdir(exist_ok=True)
    (cog_dir / eg.COG_FUNCTIONS).write_bytes((data_dir / eg.NCBI_COG_DIR / eg.COG_FUNCTIONS).read_bytes())
    cogs = {a.values["COG_category"] for a in read.values() if re.fullmatch(r"COG\d{4}", a.values["COG_category"])}
    lines = (data_dir / eg.NCBI_COG_DIR / eg.COG_DEFINITIONS).read_text(encoding="utf-8").splitlines(keepends=True)
    (cog_dir / eg.COG_DEFINITIONS).write_text("".join(line for line in lines if line.split("\t", 1)[0] in cogs), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
