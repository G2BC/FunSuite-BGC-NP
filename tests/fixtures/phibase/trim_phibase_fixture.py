"""Cut the PHI-base fixtures of ``tests/test_setup_phibase.py`` (T678) from the real files.

    python tests/fixtures/phibase/trim_phibase_fixture.py <phi-base_v4-19_2026-02-27.csv> <phi-base_current.fas> <cache/uniprot dir of a setup> <out dir> \\
        [<cache/ncbi_protein dir of a setup>]

The inputs are what ``funsuite setup --tools phibase`` keeps in ``<FUNSUITE_PHIBASE_DIR>/cache/`` (``downloads/``, ``uniprot/`` and, since T700,
``ncbi_protein/``). The output holds the header and the label row of the CSV (its 81 named columns; the other 940 are empty), the interaction records of
``RECORDS`` unchanged, PHI-base's FASTA records of their proteins, the UniProtKB entries and UniParc records the setup fetched for the proteins the
FASTA lacks and, given the last argument, NCBI Protein's FASTA records of the GenBank and EMBL protein accessions of the records that have no
UniProt protein (``ncbi_protein_records.fasta``, as NCBI answered, the definition lines included). Nothing is edited, so the fixtures keep the file's own
quirks (no-break spaces, a taxid that is a name, a merged taxid).
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

#: Record ids of the CSV and why each is here.
RECORDS = {
    "Record 1": "Pezizomycotina, plant host, protein in the FASTA",
    "Record 95": "Pezizomycotina (Aspergillus fumigatus), mouse host",
    "Record 332": "Fusarium oxysporum protein with a mouse host record ...",
    "Record 333": "... and a tomato host record: host_dual",
    "Record 638": "bacterium, mouse host",
    "Record 23": "oomycete, plant host",
    "Record 236": "Pezizomycotina, ProteinID 'no data found'",
    "Record 21392": "no-break space in the ProteinID and in the taxid (a bacterium)",
    "Record 21543": "no-break space in the taxid (an oomycete)",
    "Record 22": "taxid 914237, which NCBI merged into 2792576",
    "Record 22766": "pathogen species taxid left empty",
    "Record 22753": "pathogen species taxid written as a name ('Valsa pyri')",
    "Record 20173": "ProteinID 'A0A060VRS3n' (a typing error)",
    "Record 4640": "ProteinID 'W8DUB2-W8DW48' (two accessions)",
    "Record 950": "host 'No host tests done'",
    "Record 140": "host is a fungus",
    "Record 9091": "protein the FASTA lacks, active in UniProtKB ...",
    "Record 9093": "... with a second record (increased virulence)",
    "Record 11347": "protein the FASTA lacks, active in UniProtKB (a bacterium, insect host)",
    "Record 295": "protein the FASTA lacks, deleted by UniProt, sequence from UniParc",
    "Record 11858": "protein the FASTA lacks, merged by UniProt into another entry",
    "Record 6027": "Fusarium oxysporum, tomato host (host_dual with the next)",
    "Record 6034": "Fusarium oxysporum, Galleria host",
    "Record 476": "T700: Aspergillus fumigatus, ProteinID 'no data found', GeneLocusID CAI48090 typed EMBL, an insect host",
    "Record 2166": "T700: Magnaporthe oryzae, ProteinID 'no data found', GeneLocusID EDK04728 typed EMBL, rice host ...",
    "Record 2169": "... and a second record of the same accession, barley host: one protein, two interactions",
    "Record 2252": "T700: Magnaporthe oryzae, ProteinID 'no data found', GeneLocusID EAA49142 typed 'GenBank' (capital B: the same database as 'Genbank')",
    "Record 17543": "T700: Fusarium oxysporum, ProteinID 'no data found', GeneLocusID KAF5261274 typed Genbank: seven digits, the newer protein accession shape",
    "Record 4785": "T700: Staphylococcus aureus, GeneLocusID CAQ50581.2 typed Genbank: NCBI holds CAQ50581.1 only, so NCBI Protein has no such record",
}
NAMED_COLUMNS = 81


def main(csv_path: str, fasta_path: str, cache_dir: str, out_dir: str, ncbi_cache_dir: str | None = None) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with Path(csv_path).open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        header = next(reader)[:NAMED_COLUMNS]
        label_row = next(reader)[:NAMED_COLUMNS]
        index = {name: i for i, name in enumerate(header)}
        chosen = [row[:NAMED_COLUMNS] for row in reader if row[index["Record ID"]] in RECORDS]
    missing = set(RECORDS) - {row[index["Record ID"]] for row in chosen}
    if missing:
        raise SystemExit(f"records not in the file: {sorted(missing)}")
    with (out / "phi-base_v4-19_excerpt.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerows([header, label_row, *chosen])
    wanted = {row[index["ProteinID"]].replace("\xa0", " ").strip() for row in chosen}
    kept: list[str] = []
    in_fasta: set[str] = set()
    take = False
    for line in Path(fasta_path).read_text(encoding="utf-8").splitlines():
        if line.startswith(">"):
            accession = line[1:].split("#", 1)[0]
            take = accession in wanted
            if take:
                in_fasta.add(accession)
        if take:
            kept.append(line)
    (out / "phi-base_current_excerpt.fas").write_text("\n".join(kept) + "\n", encoding="utf-8")
    entries: dict[str, dict] = {}
    fasta_records: dict[str, str] = {}
    for path in sorted(Path(cache_dir).glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if record["kind"] == "uniprotkb":
            for entry in json.loads(record["body"])["results"]:
                entries[entry["primaryAccession"]] = entry
        else:
            for block in record["body"].split(">")[1:]:
                fasta_records[block.split()[0]] = ">" + block.rstrip("\n") + "\n"
    needed = sorted(a for a in wanted if a not in in_fasta and a in entries)
    needed += sorted({t for a in needed for t in (entries[a].get("inactiveReason") or {}).get("mergeDemergeTo", []) if t in entries})
    chosen_entries = [entries[a] for a in needed]
    (out / "uniprotkb_entries.json").write_text(json.dumps(chosen_entries, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    upis = sorted(
        {(e.get("extraAttributes") or {}).get("uniParcId") for e in chosen_entries if (e.get("inactiveReason") or {}).get("inactiveReasonType") == "DELETED"} - {None}
    )
    (out / "uniparc_records.fasta").write_text("".join(fasta_records[u] for u in upis), encoding="utf-8")
    ncbi_records = 0
    if ncbi_cache_dir is not None:
        locus_type, locus_id = index["IdentifierTypeOfGeneLocusID"], index["GeneLocusID"]
        asked = {
            " ".join(row[locus_id].split())
            for row in chosen
            if " ".join(row[index["ProteinID"]].split()) == "no data found" and " ".join(row[locus_type].split()).lower() in ("genbank", "embl")
        }
        kept: dict[str, str] = {}
        for path in sorted(Path(ncbi_cache_dir).glob("ncbi_protein-*.json")):
            record = json.loads(path.read_text(encoding="utf-8"))
            if record["http_status"] != 200:
                continue
            for block in record["body"].strip().split("\n>"):
                block = block.lstrip(">")
                accession = block.split(None, 1)[0]
                if any(accession == a or ("." not in a and accession.partition(".")[0] == a) for a in asked):
                    kept[accession] = ">" + block.rstrip("\n") + "\n"
        (out / "ncbi_protein_records.fasta").write_text("".join(kept[a] for a in sorted(kept)), encoding="utf-8")
        ncbi_records = len(kept)
    print(
        f"{len(chosen)} records, {len(in_fasta)} FASTA proteins, {len(chosen_entries)} UniProtKB entries, {len(upis)} UniParc records, "
        f"{ncbi_records} NCBI Protein records"
    )


if __name__ == "__main__":
    main(*sys.argv[1:6])
