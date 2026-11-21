"""Bring the Starship dashboard's records to the code of T823: a BGC exists only when a BGC Mining detector called it.

``python3 tests/fixtures/web/starship_dashboard/drop_stand_in_bgc.py <records.json> [<records.json> ...]`` rewrites the records ``make_records.py`` (T801) and ``make_cluster_records.py`` (T802) made from
the kept EBC batch (v0.2.0), in place, by deleting what the code of T823 does not write and nothing else. Those results were made when BGC Mining made one BGC of a whole Gene Prediction sequence no detector
had called (the whole-sequence BGC of T589). For each record:

- the key ``whole_sequence`` of every BGC and ``metadata.whole_starship_bgc`` (the rule's record) are removed;
- a BGC that carries a non-null ``whole_sequence`` is the stand-in: it is removed, its genes become genes outside every BGC (each with its ``scaffold``, as ``genes_outside_bgcs`` holds them), and on each of them the
  ``bgc_ids`` of its summary is ``[]`` and the two review flags that exist only at the edge of a BGC (``membership_support_weak`` of P13 and ``housekeeping_candidate`` of P4) are removed: the gene is in no BGC, and
  a gene in no BGC has no edge.

A record whose BGC a detector called (``example``, SSB002279.1) loses only the two keys. No value of any other field is read or changed: the roles, levels, classes and names are those of the kept run. The real
answer of the code of T823 for the same Starships is what ``funsuite consolidate --from-gene-prediction`` writes on a copy of each tree (``bgcs`` empty, every gene in ``genes_outside_bgcs``); the numbers of the
approved pages are the kept run's, so the records are not made again from a replay (a replay also applies the rules of T825 and T826, which move other fields).
"""

import json
import sys

STAND_IN_FLAGS = {"membership_support_weak", "housekeeping_candidate"}


def is_stand_in(bgc: dict) -> bool:
    return bgc.get("whole_sequence") is not None


def outside_gene(gene: dict, scaffold: str) -> dict:
    out = dict(gene)
    out["scaffold"] = scaffold
    annotation = out.get("annotation")
    if isinstance(annotation, dict):
        annotation = dict(annotation)
        annotation["bgc_ids"] = []
        if "flags" in annotation:
            annotation["flags"] = [flag for flag in annotation["flags"] if (flag.get("flag") if isinstance(flag, dict) else flag) not in STAND_IN_FLAGS]
        out["annotation"] = annotation
    return out


def bring_up(record: dict) -> dict:
    record = dict(record)
    stand_ins = [bgc for bgc in record.get("bgcs", []) if is_stand_in(bgc)]
    kept = []
    for bgc in record.get("bgcs", []):
        if is_stand_in(bgc):
            continue
        bgc = {key: value for key, value in bgc.items() if key != "whole_sequence"}
        kept.append(bgc)
    outside = list(record.get("genes_outside_bgcs") or [])
    for bgc in stand_ins:
        outside += [outside_gene(gene, bgc["scaffold"]) for gene in bgc["genes"]]
    outside.sort(key=lambda gene: (gene["start"], gene["end"], gene["locus_tag"]))
    record["bgcs"] = kept
    record["genes_outside_bgcs"] = outside
    record["metadata"] = {key: value for key, value in record["metadata"].items() if key != "whole_starship_bgc"}
    return record


def main(paths: list[str]) -> None:
    for path in paths:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        records = {tag: bring_up(record) for tag, record in data["records"].items()}
        made_by = data["made_by"] + "; T823: tests/fixtures/web/starship_dashboard/drop_stand_in_bgc.py removed the whole-sequence BGC and the keys the code of T823 does not write"
        body = ",\n".join(f"  {json.dumps(tag)}: {json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(',', ':'))}" for tag, record in records.items())
        with open(path, "w", encoding="utf-8") as handle:
            handle.write('{\n "made_by": ' + json.dumps(made_by) + ',\n "records": {\n' + body + "\n }\n}\n")
        print(f"{path}: " + ", ".join(f"{tag}: {len(record['bgcs'])} bgcs, {len(record['genes_outside_bgcs'])} outside" for tag, record in records.items()))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
