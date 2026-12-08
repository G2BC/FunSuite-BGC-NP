#!/usr/bin/env python
"""Measure which TCDB calls count as transport and the identity waiver of the coverage floors (T539). A maintainer script.

T538 calibrated the three TC family floors on held-out fungal proteins (``tests/benchmark/tcdb_floor_calibration.py``) and could not remove
two kinds of error no floor separates: TCDB families and entries that hold enzymes or machinery (540 of 5,290 gold negatives get a TC family of
a transport class), and a real transporter lost to a coverage floor at a very high identity (Af293's AFUA_5G10140). The user decided on
2026-10-29 (T539): **A** a TCDB call counts as transport only for the solute-transport subclasses 1.A, 1.B, 2.A and 3.A, minus a named list of
families and entries; **B** a hit at an identity of at least X waives the coverage floors of a TC family call. This script measures both on
the gold set, the hit hold-out and the floors of T538 (it imports that script, and reads the floors of its record), and writes

* ``src/funsuite_bgc_np/resources/tcdb/transport_calls.yaml``, the data reconciliation reads (``bgc_annotate/tcdb_transport.py``): the
  subclasses, the list and each entry's reason and measurement;
* ``src/funsuite_bgc_np/resources/tcdb/transport_call_calibration.json``, the record: the gold set's numbers before and after (with cluster
  bootstrap intervals), the unit table the list rule looked at, the rule's cross-validation and its sensitivity to its threshold, the
  waiver's grid and the Af293 effect.

**The list** (``tcdb_transport.choose_exclusions``): a unit (a TCDB entry, the protein the best hit names, or a family) of a solute subclass is
listed when at least 5 of the held-out gold proteins its best hits call are gold negatives and at least 3 in 4 of the proteins it calls are
(a family only when its false calls come from two or more of its systems: the family holds the enzymes; else the entries alone). Families
whose TCDB name says they move, insert or sort proteins or RNA are listed by that name (T538's machinery stratum).
**The waiver** (``tcdb_transport.choose_waiver``): among the identities whose end-to-end precision (a TC call AND a transmembrane helix,
over the gold set) is within 0.005 of the precision without the waiver, the one that calls the most transporters, then the highest.
**The cross-validation**: the list is derived on four fifths of the protein clusters and applied to the fifth.

    PYTHONPATH=<worktree>/src FUNSUITE_MIBIG_BLAST_ENV=~/miniforge3/envs/funsuite-mibig-blast \\
        FUNSUITE_TCDB_DIR=<main checkout>/third_party/tcdb \\
        python tests/benchmark/tcdb_transport_calls.py --swissprot uniprot_sprot_fungi.dat.gz --go-obo go-basic.obo \\
            --work <dir> [--af293-tree <tree>] [--write-record]
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
CV_FOLDS = 5
CV_SEED = 539
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 539
#: The list's threshold (min false calls, min false share) points the record reports the cross-validation of, beside the rule's own.
THRESHOLD_GRID = ((3, 0.75), (5, 0.5), (5, 0.75), (5, 0.9), (8, 0.75))
#: The subclasses the decision puts out, with TCDB's own words (the data's ``non_solute_subclasses`` documentation).
SUBCLASS_REASONS = {
    "1.C": "pore-forming toxins",
    "1.I": "membrane-bounded organelle pores (the nuclear pore complex)",
    "3.D": "oxidoreduction-driven transporters (the respiratory complexes)",
    "4": "group translocators",
    "5": "transmembrane electron carriers",
}


def load_floor_script() -> Any:
    spec = importlib.util.spec_from_file_location("tcdb_floor_calibration_for_t539", HERE / "tcdb_floor_calibration.py")
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    sys.modules[spec.name] = module  # type: ignore[union-attr]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


# --------------------------------------------------------------------------- calls


def subclass_of(tc: str) -> str:
    return ".".join(tc.split(".")[:2])


def make_rules(base: Any, exclusions: Sequence[tuple[str, str]] = (), putative: Sequence[str] | None = None) -> Any:
    """A :class:`TransportRules` of the data's subclasses with exactly the given ``(scope, id)`` exclusions."""
    from funsuite_bgc_np.bgc_annotate import tcdb_transport as tt

    return tt.TransportRules(
        version="measure",
        curation_status="measure",
        transport_classes=base.transport_classes,
        solute_subclasses=base.solute_subclasses,
        putative_classes=tuple(base.putative_classes if putative is None else putative),
        exclusions=tuple(tt.Exclusion(scope, id_, None, tt.BASIS_FALSE_CALLS, "measured", {}) for scope, id_ in exclusions),
        sha256="",
    )


def best_with_ref(floor: Any, hits: Sequence[Mapping[str, Any]]) -> dict[str, Any] | None:
    """The annotator's best hit (T538's reduction) with the TCDB protein it names (``ref_id``: ``<TC number>|<accession>``)."""
    best = floor.best_hit(hits)
    if best is None:
        return None
    top = sorted(hits, key=lambda h: (-float(h["bitscore"]), float(h["evalue"]), str(h["sseqid"])))[0]
    return {**best, "ref_id": str(top["sseqid"])}


def vote_of(rules: Any, hit: Mapping[str, Any] | None) -> bool:
    """Whether the best hit's TC number counts as a transport vote under ``rules`` (no floors)."""
    return hit is not None and rules.verdict_of(hit["tc_class"], subclass_of(hit["tc"]), hit["family"], hit["ref_id"]).vote


def reaches(hit: Mapping[str, Any], floors: tuple[float, float, float], waiver: float | None = None, waived: tuple[str, ...] = ("q", "t")) -> bool:
    """Whether a best hit reaches the family floors, or, at an identity of at least ``waiver``, the floors the waiver does not waive
    (``waived``: the coverage floors it waives; the identity floor is never waived)."""
    eps = 1e-9
    identity_ok = hit["identity"] >= floors[0] - eps
    q_ok = hit["q_coverage"] >= floors[1] - eps
    t_ok = hit["t_coverage"] >= floors[2] - eps
    if identity_ok and q_ok and t_ok:
        return True
    if waiver is not None and identity_ok and hit["identity"] >= waiver - eps:
        return (q_ok or "q" in waived) and (t_ok or "t" in waived)
    return False


# --------------------------------------------------------------------------- the unit table and the list


def unit_table(
    proteins: Sequence[Any], best: Mapping[str, Any], floors: tuple[float, float, float], rules: Any, names: Mapping[str, str], entry_names: Mapping[str, str] | None = None
) -> list[dict[str, Any]]:
    """The units (TCDB entries and families of the solute subclasses) the gold proteins' best hits call at the floors, with what they call:
    ``false`` (gold negatives, ``false_tm`` those with a transmembrane helix), ``real`` (gold positives and curated target-clade transporters,
    ``real_tm`` with a helix) and ``machinery`` (the machinery stratum), and, for a family, the systems its false calls come from. Only the
    units with a false call are kept: the rest cannot be listed."""
    entry_names = entry_names or {}
    cells: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    family_of: dict[str, str] = {}  # an entry's family
    false_systems: dict[str, set[str]] = defaultdict(set)  # a family's systems (TC numbers) with a false call
    for protein in proteins:
        hit = best.get(protein.accession)
        if hit is None or not reaches(hit, floors) or hit["tc_class"] not in rules.transport_classes or subclass_of(hit["tc"]) not in rules.solute_subclasses:
            continue
        key = "false" if protein.role == "negative" else "real" if protein.role in ("tcdb_listed", "go_experimental", "curated_similarity") else "machinery"
        for scope, id_ in (("entry", hit["ref_id"]), ("family", hit["family"])):
            cells[(scope, id_)][key] += 1
            if protein.transmem >= 1:
                cells[(scope, id_)][key + "_tm"] += 1
        family_of[hit["ref_id"]] = hit["family"]
        if key == "false":
            false_systems[hit["family"]].add(hit["tc"])
    units = []
    for (scope, id_), count in sorted(cells.items()):
        if not count["false"]:
            continue
        units.append(
            {
                "scope": scope,
                "id": id_,
                "family": id_ if scope == "family" else family_of[id_],
                "name": names.get(id_) if scope == "family" else entry_names.get(id_),
                "false": count["false"],
                "false_tm": count["false_tm"],
                "real": count["real"],
                "real_tm": count["real_tm"],
                "machinery": count["machinery"],
                "systems_with_false_calls": len(false_systems[id_]) if scope == "family" else 1,
            }
        )
    return units


def read_entry_names(refs: Path) -> dict[str, str]:
    """TCDB's name and organism of each protein (``ref_id`` -> ``name - organism``), from the installed ``tcdb.refs.tsv``."""
    out: dict[str, str] = {}
    with refs.open(encoding="utf-8") as handle:
        for line in handle:
            ref_id, _tab, payload = line.partition("\t")
            record = json.loads(payload)
            out[ref_id] = f"{record.get('name') or 'unnamed'}" + (f", {record['organism']}" if record.get("organism") else "")
    return out


def enzyme_named_table(refs: Path, solute: Sequence[str]) -> list[dict[str, Any]]:
    """For each family of the solute subclasses that could be a family of enzymes (at most 20 % of its entries named for transport or at least 30 % named
    as enzymes), how many TCDB entries it has, how many are named for transport and how many as enzymes (``tcdb_transport.entry_name_kind``), with
    three enzyme-named entries as examples; read from the installed ``tcdb.refs.tsv``, never from the gold set."""
    from funsuite_bgc_np.bgc_annotate import tcdb_transport as tt

    kinds: dict[str, Counter[str]] = defaultdict(Counter)
    examples: dict[str, list[str]] = defaultdict(list)
    names: dict[str, str] = {}
    with refs.open(encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line.partition("\t")[2])
            family = str(record["tc_family"])
            if str(record["tc_subclass"]) not in solute:
                continue
            kind = tt.entry_name_kind(record.get("name") or record.get("description"))
            kinds[family][kind] += 1
            names[family] = str(record.get("tc_family_name") or "")
            if kind == "enzyme" and len(examples[family]) < 3:
                examples[family].append(str(record.get("name") or record.get("description"))[:60])
    table = []
    for family, count in sorted(kinds.items()):
        entries = sum(count.values())
        if count["transport"] / entries <= 0.2 or count["enzyme"] / entries >= 0.3:
            table.append({"family": family, "name": names[family], "entries": entries, "transport_named": count["transport"], "enzyme_named": count["enzyme"], "examples": examples[family]})
    return table


def machinery_families(names: Mapping[str, str], floor: Any, solute: Sequence[str]) -> list[dict[str, str]]:
    """The families of the solute subclasses whose TCDB name says they move, insert or sort proteins or RNA (T538's machinery stratum)."""
    return [{"family": fam, "name": name} for fam, name in sorted(names.items()) if subclass_of(fam) in solute and floor.MACHINERY_FAMILY_NAME.search(name)]


# --------------------------------------------------------------------------- statistics


def stat_matrix(proteins: Sequence[Any], calls: Any) -> Any:
    """Per protein and variant the counts, as an array (proteins x stats x variants): ``tp`` ... ``tn_tm`` (the gate), ``target_tp`` and
    ``target_fn`` (the target clade's known transporters with a helix), ``listed_tp`` and ``listed_fn`` (of those, the ones TCDB itself lists)."""
    import numpy as np

    gate = np.array([g.in_gate for g in proteins])[:, None]
    pos = np.array([g.positive for g in proteins])[:, None]
    tm = np.array([g.transmem >= 1 for g in proteins])[:, None]
    target = np.array([g.target for g in proteins])[:, None]
    listed = np.array([g.target and g.role == "tcdb_listed" for g in proteins])[:, None]
    columns = {
        "tp": calls & pos & gate,
        "fn": ~calls & pos & gate,
        "fp": calls & ~pos & gate,
        "tn": ~calls & ~pos & gate,
        "tp_tm": calls & pos & gate & tm,
        "fn_tm": ~calls & pos & gate & tm,
        "fp_tm": calls & ~pos & gate & tm,
        "tn_tm": ~calls & ~pos & gate & tm,
        "target_tp": calls & target,
        "target_fn": ~calls & target,
        "listed_tp": calls & listed,
        "listed_fn": ~calls & listed,
    }
    return np.stack([columns[name].astype(np.int32) for name in STATS], axis=1)


STATS = ("tp", "fn", "fp", "tn", "tp_tm", "fn_tm", "fp_tm", "tn_tm", "target_tp", "target_fn", "listed_tp", "listed_fn")


def counts_of(matrix: Any, variant: int) -> dict[str, int]:
    return {name: int(matrix[:, i, variant].sum()) for i, name in enumerate(STATS)}


def cluster_bootstrap(matrix: Any, clusters: Sequence[int], resamples: int, seed: int) -> Any:
    """The counts of ``resamples`` resamplings of the protein clusters (with replacement): an array (resamples x stats x variants)."""
    import numpy as np

    ids = np.asarray(clusters)
    order = np.argsort(ids, kind="stable")
    _unique, starts = np.unique(ids[order], return_index=True)
    sums = np.add.reduceat(matrix[order], starts, axis=0).astype(np.float64)  # clusters x stats x variants
    n = sums.shape[0]
    rng = np.random.default_rng(seed)
    weights = rng.multinomial(n, [1.0 / n] * n, size=resamples).astype(np.float64)
    return np.einsum("rc,csv->rsv", weights, sums)


def ratio(numerator: Any, denominator: Any) -> Any:
    import numpy as np

    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(denominator > 0, numerator / denominator, np.nan)


def metrics(boot: Any) -> dict[str, Any]:
    """The bootstrap distributions (resamples x variants) of the numbers the record reports."""
    t = {name: boot[:, i, :] for i, name in enumerate(STATS)}
    return {
        "sensitivity_with_tm": ratio(t["tp_tm"], t["tp_tm"] + t["fn_tm"]),
        "ppv_with_tm": ratio(t["tp_tm"], t["tp_tm"] + t["fp_tm"]),
        "specificity": ratio(t["tn"], t["tn"] + t["fp"]),
        "target_recall": ratio(t["target_tp"], t["target_tp"] + t["target_fn"]),
        "listed_target_recall": ratio(t["listed_tp"], t["listed_tp"] + t["listed_fn"]),
    }


def interval(values: Any) -> dict[str, float | None]:
    import numpy as np

    values = np.asarray(values, dtype=float)
    values = values[~np.isnan(values)]
    if values.size == 0:
        return {"low": None, "median": None, "high": None}
    low, median, high = np.percentile(values, [2.5, 50, 97.5])
    return {"low": round(float(low), 4), "median": round(float(median), 4), "high": round(float(high), 4)}


def point_numbers(count: Mapping[str, int]) -> dict[str, float | None]:
    def share(a: int, b: int) -> float | None:
        return None if a + b == 0 else round(a / (a + b), 4)

    return {
        "sensitivity_with_tm": share(count["tp_tm"], count["fn_tm"]),
        "ppv_with_tm": share(count["tp_tm"], count["fp_tm"]),
        "specificity": share(count["tn"], count["fp"]),
        "target_recall": share(count["target_tp"], count["target_fn"]),
        "listed_target_recall": share(count["listed_tp"], count["listed_fn"]),
    }


# --------------------------------------------------------------------------- the run


def parse_names(swissprot: Path, floor: Any) -> dict[str, str]:
    """The protein name of every Swiss-Prot entry (accession -> name), for the reasons."""
    out: dict[str, str] = {}
    with gzip.open(swissprot, "rt", encoding="utf-8") as handle:
        for entry in floor.parse_entries(handle):
            first = re.match(r"\s*(?:Full=)?(.*?)(?:\s+(?:AltName|Short|Flags|Contains|Includes)\b|$)", entry.name)
            out[entry.accession] = re.sub(r"\s+", " ", first.group(1) if first else entry.name).strip(" ;")[:70]
    return out


def example_names(proteins: Sequence[Any], best: Mapping[str, Any], protein_names: Mapping[str, str], scope: str, id_: str, floors: tuple[float, float, float], top: int = 3) -> list[str]:
    """The commonest names of the gold negatives a unit calls."""
    count: Counter[str] = Counter()
    for protein in proteins:
        hit = best.get(protein.accession)
        if protein.role != "negative" or hit is None or not reaches(hit, floors):
            continue
        if (hit["ref_id"] if scope == "entry" else hit["family"]) != id_:
            continue
        count[protein_names.get(protein.accession, "")] += 1
    return [f"{name} ({n})" for name, n in count.most_common(top)]


def build_exclusions(
    units: Sequence[Mapping[str, Any]],
    machinery: Sequence[Mapping[str, str]],
    enzyme_named: Sequence[Mapping[str, Any]],
    chosen: Sequence[tuple[str, str]],
    proteins: Sequence[Any],
    best: Mapping[str, Any],
    protein_names: Mapping[str, str],
    floors: tuple[float, float, float],
    family_names: Mapping[str, str],
    calls_of_family: Mapping[str, Mapping[str, int]],
) -> list[dict[str, Any]]:
    """The entries of the data file, sorted: the units the rule lists and the machinery families, each with its reason and measurement."""
    by_key = {(u["scope"], u["id"]): u for u in units}
    out = []
    for scope, id_ in chosen:
        unit = by_key[(scope, id_)]
        examples = example_names(proteins, best, protein_names, scope, id_, floors)
        label = f"TCDB {'family' if scope == 'family' else 'entry'} {id_}" + (f" ({unit['name']})" if unit["name"] else "")
        out.append(
            {
                "scope": scope,
                "id": id_,
                "name": unit["name"],
                "basis": "false_calls",
                "reason": (
                    f"{unit['false']} of the {unit['false'] + unit['real']} held-out gold proteins whose best hit is this {'family' if scope == 'family' else 'TCDB entry'} "
                    f"are reviewed fungal proteins with an experimentally evidenced non-transport function (for example {'; '.join(examples)}) and "
                    f"{unit['real']} are transporters: {label} is, or holds, an enzyme, not a solute transport system."
                ),
                "measured": {
                    "false_calls": unit["false"],
                    "false_calls_with_helix": unit["false_tm"],
                    "transporter_calls": unit["real"],
                    "systems_with_false_calls": unit["systems_with_false_calls"],
                    "examples": examples,
                },
            }
        )
    for item in machinery:
        fam = item["family"]
        calls = calls_of_family.get(fam, {})
        out.append(
            {
                "scope": "family",
                "id": fam,
                "name": item["name"],
                "basis": "machinery_name",
                "reason": (
                    f"TCDB names the family '{item['name']}': the proteins it lists move, insert or sort proteins or RNA, or build the complexes that do "
                    "(the machinery stratum), not solutes."
                ),
                "measured": {"false_calls": calls.get("false", 0), "transporter_calls": calls.get("real", 0), "machinery_calls": calls.get("machinery", 0)},
            }
        )
    for item in enzyme_named:
        fam = item["family"]
        calls = calls_of_family.get(fam, {})
        out.append(
            {
                "scope": "family",
                "id": fam,
                "name": item["name"],
                "basis": "enzyme_named_entries",
                "reason": (
                    f"{item['enzyme_named']} of the {item['entries']} TCDB entries of the family are named as enzymes (for example {'; '.join(item['examples'])}) and "
                    f"{item['transport_named']} say transport: a family of enzymes that TCDB lists, not a solute transport system."
                ),
                "measured": {
                    "entries": item["entries"],
                    "enzyme_named": item["enzyme_named"],
                    "transport_named": item["transport_named"],
                    "false_calls": calls.get("false", 0),
                    "transporter_calls": calls.get("real", 0),
                },
            }
        )
    return sorted(out, key=lambda e: (e["id"].count("."), tuple(int(p) if p.isdigit() else ord(p[0]) for p in e["id"].split(".")), e["scope"]))


def yaml_document(rules_base: Mapping[str, Any], exclusions: Sequence[Mapping[str, Any]], record_sha: str | None = None) -> str:
    """The data file as text (hand-readable YAML; the sha256 of the record it comes from is in its header)."""
    import yaml

    header = (
        "# Which TCDB calls count as transport: bgc_annotate/tcdb_transport.py reads this file, reconciliation asks it once per protein.\n"
        "# Written by tests/benchmark/tcdb_transport_calls.py from the gold set, its hit hold-out and the chosen floors; the measurement of each entry is in its `measured` block and the\n"
        "# whole record in resources/tcdb/transport_call_calibration.json. curation_status: reviewed: every unit of the list was read against its measurement (a unit is one TCDB family\n"
        "# or one TCDB entry, the protein DIAMOND's best hit names: <TC number>|<accession>, the `ref_id` of the row). The rows of a unit on the list stay evidence; they give no transport class and no transport vote.\n"
        "# transport_classes: the TCDB classes whose rows are judged (1 channels, 2 porters, 3 primary active transporters, 4 group translocators, 5 electron carriers).\n"
        "# solute_subclasses: the only subclasses of them that count. putative_classes: classes that count as putative transport systems ([]: none; class 9, the accessory factors,\n"
        '# was one until its calls measured 2 true to 57 false with a helix, so it is out; ["9"] puts it back).\n'
    )
    body = {
        "format": rules_base["format"],
        "method": rules_base["method"],
        "version": rules_base["version"],
        "curation_status": "reviewed",
        "decision": "only the solute-transport subclasses cast a transport vote, and a unit the measurement listed casts none",
        "transport_classes": list(rules_base["transport_classes"]),
        "solute_subclasses": list(rules_base["solute_subclasses"]),
        "non_solute_subclasses": rules_base["non_solute_subclasses"],
        "putative_classes": list(rules_base["putative_classes"]),
        "excluded": list(exclusions),
    }
    text = yaml.safe_dump(body, sort_keys=False, allow_unicode=True, width=160, default_flow_style=False)
    return header + text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--swissprot", required=True, type=Path)
    parser.add_argument("--go-obo", required=True, type=Path)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--resamples", type=int, default=BOOTSTRAP_RESAMPLES)
    parser.add_argument("--af293-tree", type=Path, help="an Af293 results tree with bgc_annotate/raw/tcdb (read only)")
    parser.add_argument("--watch", action="append", default=["AFUA_5G10140", "AFUA_6G00440", "AFUA_2G01270", "AFUA_5G10060", "AFUA_2G17610"])
    parser.add_argument("--write-record", action="store_true", help="write the package resources (the data and the record)")
    args = parser.parse_args(argv)

    import numpy as np

    from funsuite_bgc_np.bgc_annotate import tcdb_calibration as cal, tcdb_transport as tt

    floor = load_floor_script()
    print(f"funsuite_bgc_np from {Path(sys.modules['funsuite_bgc_np'].__file__).resolve()}", flush=True)  # type: ignore[arg-type]
    args.work.mkdir(parents=True, exist_ok=True)
    pins = floor.check_pins(args.swissprot, args.go_obo)
    family_names = floor.read_family_names(floor.tcdb_references())
    entry_names = read_entry_names(floor.tcdb_references())
    go = floor.GoIndex(args.go_obo.read_text(encoding="utf-8"))
    with gzip.open(args.swissprot, "rt", encoding="utf-8") as handle:
        gold, left_out = floor.build_gold(floor.parse_entries(handle), go, family_names)
    protein_names = parse_names(args.swissprot, floor)
    gate = [g for g in gold if g.in_gate]
    curated = [g for g in gold if g.role == "curated_similarity"]
    scored = [*gate, *curated]
    by_accession = {g.accession: g for g in gold}
    hits, search = floor.search_hits(gold, args.work, args.threads)
    clusters = floor.cluster_gold(gold, args.work, args.threads)
    best_by_holdout = {
        name: {g.accession: best_with_ref(floor, floor.holdout_hits(hits, by_accession, pident).get(g.accession, [])) for g in gold} for name, pident in floor.HOLDOUTS.items()
    }
    best = best_by_holdout[floor.PRIMARY_HOLDOUT]
    floors_record = cal.parse_record((HERE.parent.parent / "src/funsuite_bgc_np/resources/tcdb/floor_calibration.json").read_bytes())
    floors = tuple(floors_record.chosen[k] for k in cal.FLOOR_KEYS)
    list_sha = hashlib.sha256("\n".join(f"{g.accession}\t{g.role}" for g in gold).encode("utf-8")).hexdigest()
    if list_sha != floors_record.record["gold"]["list_sha256"]:
        raise SystemExit("the gold set is not the one T538's record measured (list_sha256 differs)")

    # the decision A as data: the subclasses, no list yet
    base = {
        "format": tt.RULES_FORMAT,
        "method": tt.METHOD,
        "version": "1.0.0",
        "transport_classes": ["1", "2", "3", "4", "5"],
        "solute_subclasses": ["1.A", "1.B", "2.A", "3.A"],
        "non_solute_subclasses": SUBCLASS_REASONS,
        "putative_classes": [],
    }
    base_rules = tt.TransportRules(
        version="measure", curation_status="measure", transport_classes=tuple(base["transport_classes"]), solute_subclasses=tuple(base["solute_subclasses"]),
        putative_classes=(), exclusions=(), sha256="",
    )
    machinery = machinery_families(family_names, floor, base["solute_subclasses"])

    # ---- the unit table and the list
    units = unit_table(scored, best, floors, base_rules, family_names, entry_names)
    machinery_ids = [m["family"] for m in machinery]
    enzyme_table = enzyme_named_table(floor.tcdb_references(), base["solute_subclasses"])
    enzyme_named = [f for f in enzyme_table if tt.enzyme_named_family(f["entries"], f["transport_named"], f["enzyme_named"]) and f["family"] not in machinery_ids]
    named_ids = [*machinery_ids, *(f["family"] for f in enzyme_named)]
    chosen = tt.choose_exclusions(units, named_ids)
    print(f"the rule lists {len(chosen)} units, {len(machinery)} machinery families and {len(enzyme_named)} families of enzyme-named entries", flush=True)
    calls_by_family: dict[str, Counter[str]] = defaultdict(Counter)
    for g in scored:
        hit = best.get(g.accession)
        if hit is not None and reaches(hit, floors):
            calls_by_family[hit["family"]]["false" if g.role == "negative" else "real" if g.role != "tcdb_machinery" else "machinery"] += 1
    for g in gold:
        hit = best.get(g.accession)
        if g.role == "tcdb_machinery" and hit is not None and reaches(hit, floors):
            calls_by_family[hit["family"]]["machinery"] += 1
    exclusions = build_exclusions(units, machinery, enzyme_named, chosen, scored, best, protein_names, floors, family_names, calls_by_family)
    final_exclusions = [(e["scope"], e["id"]) for e in exclusions]
    final_rules = make_rules(base_rules, final_exclusions)

    # ---- the variants: T538's call, A by subclass, A with the list (class 9 in or out), and the waiver's grid on A with the list
    class_ok_old = lambda h: h is not None and h["tc_class"] in floor.MEMBRANE_CLASSES  # T538's call: classes 1-5 and 9
    variants: list[tuple[str, str, Any]] = [  # (name, description, vote function over a best hit)
        ("t538", "T538's call: any TC family of a class the class map counted as transport (1 to 5 and 9)", class_ok_old),
        ("a_subclasses", "A: the solute subclasses 1.A, 1.B, 2.A, 3.A only (class 9 out), no list", lambda h: vote_of(base_rules, h)),
        ("a_subclasses_class9", "A with TCDB class 9 kept as T485's putative class, no list", lambda h: vote_of(make_rules(base_rules, (), putative=("9",)), h)),
        ("a_and_list", "A with the list of families and entries (the data)", lambda h: vote_of(final_rules, h)),
    ]
    waiver_grid: list[float | None] = [None, *tt.WAIVER_IDENTITY_GRID]
    variants_waiver = [(f"waiver_{x}", f"A with the list and the coverage floors waived at an identity of at least {x:g}", x) for x in tt.WAIVER_IDENTITY_GRID]

    def calls_matrix(proteins: Sequence[Any], best_hits: Mapping[str, Any], specs: Sequence[tuple[Any, float | None, tuple[str, ...]]]) -> Any:
        out = np.zeros((len(proteins), len(specs)), dtype=bool)
        for i, g in enumerate(proteins):
            hit = best_hits.get(g.accession)
            if hit is None:
                continue
            for j, (vote, waiver, waived) in enumerate(specs):
                out[i, j] = vote(hit) and reaches(hit, floors, waiver, waived)
        return out

    specs: list[tuple[Any, float | None, tuple[str, ...]]] = [(vote, None, ("q", "t")) for _n, _d, vote in variants]
    names_all = [n for n, _d, _v in variants]
    list_vote = variants[-1][2]
    for x in tt.WAIVER_IDENTITY_GRID:
        specs.append((list_vote, x, ("q", "t")))
        names_all.append(f"waiver_{x:g}")
    for x in tt.WAIVER_IDENTITY_GRID:  # which floor the waiver needs to waive
        specs.append((list_vote, x, ("t",)))
        names_all.append(f"waiver_t_only_{x:g}")
        specs.append((list_vote, x, ("q",)))
        names_all.append(f"waiver_q_only_{x:g}")
    descriptions = {n: d for n, d, _v in variants} | {n: d for n, d, _x in variants_waiver}
    calls = calls_matrix(scored, best, specs)
    matrix = stat_matrix(scored, calls)
    cluster_ids = [clusters[g.accession] for g in scored]
    boot = cluster_bootstrap(matrix, cluster_ids, args.resamples, BOOTSTRAP_SEED)
    dist = metrics(boot)
    column = {name: j for j, name in enumerate(names_all)}

    def variant_record(name: str) -> dict[str, Any]:
        j = column[name]
        counts = counts_of(matrix, j)
        return {
            "description": descriptions.get(name, name),
            "counts": counts,
            **point_numbers(counts),
            "intervals_95": {key: interval(values[:, j]) for key, values in dist.items()},
        }

    def difference(a: str, b: str) -> dict[str, Any]:
        ja, jb = column[a], column[b]
        return {key: interval(values[:, ja] - values[:, jb]) for key, values in dist.items() if key in ("sensitivity_with_tm", "ppv_with_tm", "target_recall", "listed_target_recall")}

    evaluation = {name: variant_record(name) for name in names_all if not name.startswith("waiver")}
    evaluation["differences_95"] = {"a_and_list_minus_t538": difference("a_and_list", "t538"), "a_and_list_minus_a_subclasses": difference("a_and_list", "a_subclasses")}

    # ---- the waiver's grid
    points = []
    for x in waiver_grid:
        name = "a_and_list" if x is None else f"waiver_{x:g}"
        counts = counts_of(matrix, column[name])
        record = {"identity": x, "counts": counts, **point_numbers(counts)}
        if x is not None:
            record["difference_to_no_waiver_95"] = difference(name, "a_and_list")
            record["target_coverage_only"] = counts_of(matrix, column[f"waiver_t_only_{x:g}"])
            record["query_coverage_only"] = counts_of(matrix, column[f"waiver_q_only_{x:g}"])
        points.append(record)
    chosen_x = tt.choose_waiver([tt.WaiverPoint(p["identity"], p["counts"]["tp_tm"], p["counts"]["fp_tm"]) for p in points])
    print(f"the waiver rule chooses identity {chosen_x}", flush=True)
    # the rule in every resample of the cluster bootstrap: how stable the choice is
    tp_i, fp_i = STATS.index("tp_tm"), STATS.index("fp_tm")
    columns_by_identity = [column["a_and_list"], *(column[f"waiver_{x:g}"] for x in tt.WAIVER_IDENTITY_GRID)]
    picks: Counter[str] = Counter()
    for r in range(boot.shape[0]):
        resample = [
            tt.WaiverPoint(None if k == 0 else tt.WAIVER_IDENTITY_GRID[k - 1], int(round(boot[r, tp_i, j])), int(round(boot[r, fp_i, j])))
            for k, j in enumerate(columns_by_identity)
        ]
        chosen_in_resample = tt.choose_waiver(resample)
        picks["none" if chosen_in_resample is None else format(chosen_in_resample, "g")] += 1
    waiver_stability = {key: round(n / boot.shape[0], 4) for key, n in sorted(picks.items(), key=lambda kv: (kv[0] != "none", kv[0]))}
    gainers = []
    if chosen_x is not None:
        for g in scored:
            hit = best.get(g.accession)
            if hit is not None and list_vote(hit) and not reaches(hit, floors) and reaches(hit, floors, chosen_x):
                gainers.append(
                    {"accession": g.accession, "role": g.role, "clade": g.clade, "helix": g.transmem >= 1, "tc": hit["tc"], "identity": hit["identity"], "q_coverage": hit["q_coverage"], "t_coverage": hit["t_coverage"]}
                )

    # ---- robustness: the other hold-outs
    robustness = {}
    for hold, hold_best in best_by_holdout.items():
        m = stat_matrix(scored, calls_matrix(scored, hold_best, [(variants[0][2], None, ("q", "t")), (list_vote, None, ("q", "t")), *[(list_vote, x, ("q", "t")) for x in tt.WAIVER_IDENTITY_GRID]]))
        robustness[hold] = {
            "t538": counts_of(m, 0),
            "a_and_list": counts_of(m, 1),
            "waiver": {f"{x:g}": counts_of(m, 2 + i) for i, x in enumerate(tt.WAIVER_IDENTITY_GRID)},
        }

    # ---- the cross-validation of the list rule
    def cv(min_false: int, min_share: float) -> dict[str, Any]:
        rng = np.random.default_rng(CV_SEED)
        unique = sorted(set(cluster_ids))
        fold_of = dict(zip(unique, rng.permutation(len(unique)) % CV_FOLDS, strict=True))
        no_list = Counter()
        with_list = Counter()
        sizes = []
        for fold in range(CV_FOLDS):
            train = [g for g, c in zip(scored, cluster_ids, strict=True) if fold_of[c] != fold]
            test = [g for g, c in zip(scored, cluster_ids, strict=True) if fold_of[c] == fold]
            fold_units = unit_table(train, best, floors, base_rules, family_names, entry_names)
            fold_list = tt.choose_exclusions(fold_units, named_ids, min_false, min_share)
            sizes.append(len(fold_list))
            fold_rules = make_rules(base_rules, [*fold_list, *(("family", m) for m in named_ids)])
            plain_rules = make_rules(base_rules, [("family", m) for m in named_ids])
            for g in test:
                hit = best.get(g.accession)
                for tally, rules in ((no_list, plain_rules), (with_list, fold_rules)):
                    called = hit is not None and vote_of(rules, hit) and reaches(hit, floors)
                    tm = g.transmem >= 1
                    if g.in_gate and tm:
                        tally["tp_tm" if (g.positive and called) else "fn_tm" if g.positive else "fp_tm" if called else "tn_tm"] += 1
                    if g.target:
                        tally["target_tp" if called else "target_fn"] += 1
                    if g.target and g.role == "tcdb_listed":
                        tally["listed_tp" if called else "listed_fn"] += 1
        return {
            "min_false_calls": min_false,
            "min_false_share": min_share,
            "list_sizes_by_fold": sizes,
            "without_the_list": {**dict(no_list), **point_numbers({**{k: 0 for k in STATS}, **dict(no_list)})},
            "with_the_list": {**dict(with_list), **point_numbers({**{k: 0 for k in STATS}, **dict(with_list)})},
        }

    cross_validation = {"folds": CV_FOLDS, "seed": CV_SEED, "the_rule": cv(tt.LIST_MIN_FALSE_CALLS, tt.LIST_MIN_FALSE_SHARE)}
    threshold_sensitivity = []
    for min_false, min_share in THRESHOLD_GRID:
        full = tt.choose_exclusions(units, named_ids, min_false, min_share)
        full_rules = make_rules(base_rules, [*full, *(("family", m) for m in named_ids)])
        full_calls = calls_matrix(scored, best, [(lambda h, r=full_rules: vote_of(r, h), None, ("q", "t"))])
        full_counts = counts_of(stat_matrix(scored, full_calls), 0)
        threshold_sensitivity.append({"min_false_calls": min_false, "min_false_share": min_share, "listed_units": len(full), "in_sample": {**full_counts, **point_numbers(full_counts)}, "cross_validated": cv(min_false, min_share)})

    # ---- what the decision costs: the known transporters (T538's target set) no longer called, by the best hit's subclass
    lost: Counter[str] = Counter()
    lost_examples: dict[str, list[str]] = defaultdict(list)
    for g in scored:
        hit = best.get(g.accession)
        if g.target and hit is not None and class_ok_old(hit) and reaches(hit, floors) and not vote_of(final_rules, hit):
            key = f"{subclass_of(hit['tc'])} ({'excluded entry or family' if subclass_of(hit['tc']) in base['solute_subclasses'] else 'not a solute subclass'})"
            lost[key] += 1
            if len(lost_examples[key]) < 4:
                lost_examples[key].append(f"{g.accession} {protein_names.get(g.accession, '')[:40]}")

    record: dict[str, Any] = {
        "format": tt.RECORD_FORMAT,
        "method": tt.METHOD,
        "measured_on": date.today().isoformat(),
        "script": "tests/benchmark/tcdb_transport_calls.py",
        "decision": "the user's answer of 2026-10-29 to card T539: options A and B together",
        "floors": {"chosen": dict(zip(cal.FLOOR_KEYS, floors, strict=True)), "record": "resources/tcdb/floor_calibration.json", "record_sha256": floors_record.sha256},
        "rule": {
            "solute_subclasses": base["solute_subclasses"],
            "transport_classes": base["transport_classes"],
            "putative_classes": base["putative_classes"],
            "list": {
                "text": "A unit (a TCDB entry or family of a solute subclass) is listed when at least min_false_calls of the held-out gold proteins its best hits call are gold negatives "
                "and at least min_false_share of the proteins it calls are; a family only when its false calls come from at least family_min_systems of its systems, else the "
                "entries alone; families whose TCDB name says protein or RNA machinery are listed by that name.",
                "min_false_calls": tt.LIST_MIN_FALSE_CALLS,
                "min_false_share": tt.LIST_MIN_FALSE_SHARE,
                "family_min_systems": tt.LIST_FAMILY_MIN_SYSTEMS,
                "enzyme_named": {
                    "text": "A family of a solute subclass is listed when at least min_share of its TCDB entries have a name that ends an enzyme name and says no transport and at most "
                    "max_transport_share say transport, with at least min_entries entries (TCDB's own tables, not the gold set).",
                    "min_share": tt.ENZYME_NAMED_MIN_SHARE,
                    "max_transport_share": tt.ENZYME_NAMED_MAX_TRANSPORT_SHARE,
                    "min_entries": tt.ENZYME_NAMED_MIN_ENTRIES,
                },
            },
            "waiver": {
                "text": "Among the identities whose end-to-end precision (a TC call AND a transmembrane helix, over the gold set) is within precision_tie of the precision without the "
                "waiver, the one that calls the most transporters, then the highest; no waiver when none calls more.",
                "precision_tie": tt.WAIVER_PRECISION_TIE,
                "grid": list(tt.WAIVER_IDENTITY_GRID),
                "applies_to": "a best hit whose TC number casts a transport vote (the calls counted here): reconciliation ignores a waived TC family row of any other hit, so the waiver "
                "mints no evidence for a protein that is no transporter.",
            },
        },
        "tcdb": search,
        "sources": pins,
        "gold": {
            "counts": {
                "positives": sum(g.positive for g in gate),
                "negatives": sum(not g.positive for g in gate),
                "target_clade_transporters_with_a_helix": sum(g.target for g in scored),
                "target_clade_transporters_with_a_helix_tcdb_listed": sum(g.target and g.role == "tcdb_listed" for g in scored),
                "by_role": dict(sorted(Counter(g.role for g in gold).items())),
            },
            "list_sha256": list_sha,
            "same_gold_set_as": "resources/tcdb/floor_calibration.json",
            "holdout": floor.PRIMARY_HOLDOUT,
        },
        "units": units,
        "machinery_families": [{**m, "calls": dict(calls_by_family.get(m["family"], {}))} for m in machinery],
        "enzyme_named_families": enzyme_table,
        "evaluation": evaluation,
        "lost_to_decision_a": {"text": "known transporters of T538's target set that T538's call counted and the decision does not, by the best hit's subclass", "by_subclass": dict(lost), "examples": dict(lost_examples)},
        "waiver": {"grid": points, "chosen_identity": chosen_x, "rule_in_every_resample": waiver_stability, "gainers_at_chosen": gainers},
        "cross_validation": cross_validation,
        "threshold_sensitivity": threshold_sensitivity,
        "robustness_holdouts": robustness,
        "caveats": [
            "The list is derived from, and measured on, the same gold negatives: the cross-validation derives it without a fold and applies it to the fold, and its numbers are the honest ones for a protein from a new genome.",
            "T538's target set counts 46 respiratory-complex subunits (3.D) and 13 proteins of the autophagy and ER-mitochondria tethers (9.A) among the known transporters of the target clade; "
            "the decision puts those classes out, so the target recall falls by their share (lost_to_decision_a); listed_target_recall (TCDB-listed solute transporters of the target clade) is the measure the decision leaves unchanged by construction.",
            "Transmembrane helices are Swiss-Prot's FT TRANSMEM features, a stand-in for the TM check of reconciliation (DeepTMHMM2), as in T538.",
            "The waiver is measured on hits to TCDB entries a hold-out leaves; a gold protein with a near copy in TCDB (>= 95 % identity) loses it, so a very high identity at a low coverage is rare in the gold set and the waiver's gain is a lower bound of what a new genome's proteins find.",
        ],
    }
    if args.af293_tree is not None:
        record["af293"] = af293_effect(args.af293_tree, floors, chosen_x, final_rules, args.watch, floor)
    problems = tt.record_problems(record, tt.parse_rules(yaml_document(base, exclusions)))
    if problems:
        raise SystemExit("the record contradicts its own rule: " + "; ".join(problems))
    summary = {"list": final_exclusions, "waiver": chosen_x, "variants": {n: {k: evaluation[n][k] for k in ("counts", "sensitivity_with_tm", "ppv_with_tm", "target_recall", "listed_target_recall")} for n in ("t538", "a_subclasses", "a_subclasses_class9", "a_and_list")}}
    text = json.dumps(record, indent=1) + "\n"
    (args.work / "transport_call_calibration.json").write_text(text, encoding="utf-8")
    (args.work / "transport_calls.yaml").write_text(yaml_document(base, exclusions), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    if args.write_record:
        target = Path(tt.__file__).resolve().parents[1] / "resources" / "tcdb"
        (target / "transport_call_calibration.json").write_text(text, encoding="utf-8")
        (target / "transport_calls.yaml").write_text(yaml_document(base, exclusions), encoding="utf-8")
        print(f"wrote {target}/transport_calls.yaml and transport_call_calibration.json")
    return 0


# --------------------------------------------------------------------------- Af293


def af293_effect(tree: Path, floors: tuple[float, float, float], waiver: float | None, rules: Any, watch: Sequence[str], floor: Any) -> dict[str, Any]:
    """What the decision does to the TCDB rows of a real BGC Annotate tree (Af293's, whose DIAMOND tables the annotator kept in
    ``bgc_annotate/raw/tcdb/<chunk>/``): per gene with a TC family row, whether the row votes for transport (and why not), and the genes the
    waiver adds. The gene's class, role and transmembrane count are the tree's own, for reading."""
    import csv

    from funsuite_bgc_np.refhits_db import parse_hits
    from funsuite_bgc_np.results_layout import ResultsLayout

    csv.field_size_limit(1 << 30)
    root = ResultsLayout(tree).step_folder("bgc_annotate")  # either layout: a fresh tree keeps the step in d_step2_bgc_annotate
    seq_loci: dict[str, set[str]] = defaultdict(set)
    for path in sorted((root / "evidence").glob("*.tsv")):
        if path.name.endswith(".bgc.tsv"):
            continue
        with path.open(encoding="utf-8") as handle:
            reader = csv.DictReader(handle, delimiter="\t")
            if "seq_key" not in (reader.fieldnames or ()):
                continue
            for row in reader:
                seq_loci[row["seq_key"]].add(row["locus_tag"])
    genes: dict[str, dict[str, str]] = {}
    with (root / "exports" / "fungi_bgc_annotated_genes.tsv").open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            genes[row["locus_tag"]] = row
    by_query: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for table in sorted((root / "raw" / "tcdb").glob("*/diamond_tcdb.tsv")):
        for hit in parse_hits(table.read_text(encoding="utf-8")):
            by_query[str(hit["qseqid"])].append(hit)
    best_by_seq = {key: best_with_ref(floor, group) for key, group in by_query.items()}

    def describe(locus: str, hit: Mapping[str, Any]) -> dict[str, Any]:
        verdict = rules.verdict_of(hit["tc_class"], subclass_of(hit["tc"]), hit["family"], hit["ref_id"])
        gene = genes.get(locus, {})
        return {
            "locus_tag": locus,
            "best_hit": hit["ref_id"],
            "identity": hit["identity"],
            "q_coverage": hit["q_coverage"],
            "t_coverage": hit["t_coverage"],
            "votes_for_transport": verdict.vote,
            "basis": verdict.basis,
            "tm_count": gene.get("tm_count") or None,
            "protein_class": gene.get("protein_class") or None,
            "role": gene.get("role") or None,
        }

    with_row, gained_by_waiver, not_voting = [], [], []
    for key, hit in sorted(best_by_seq.items()):
        if hit is None:
            continue
        for locus in sorted(seq_loci.get(key, ())):
            if reaches(hit, floors):
                with_row.append(describe(locus, hit))
                if not rules.verdict_of(hit["tc_class"], subclass_of(hit["tc"]), hit["family"], hit["ref_id"]).vote:
                    not_voting.append(describe(locus, hit))
            elif waiver is not None and reaches(hit, floors, waiver):
                gained_by_waiver.append(describe(locus, hit))
    watched = {}
    for locus in watch:
        for key, loci in seq_loci.items():
            if locus in loci and best_by_seq.get(key) is not None:
                hit = best_by_seq[key]
                watched[locus] = {**describe(locus, hit), "reaches_the_floors": reaches(hit, floors), "reaches_with_the_waiver": waiver is not None and reaches(hit, floors, waiver)}
    return {
        "tree": "an Af293 (GCF_000002655.1) BGC Annotate tree: the DIAMOND tables the annotator kept and the gene table of its exports (class, role and transmembrane count are the tree's own)",
        "genes_in_tree": len(genes),
        "genes_with_a_family_row_at_the_floors": len(with_row),
        "family_rows_that_do_not_vote": not_voting,
        "genes_the_waiver_adds": gained_by_waiver,
        "watched": watched,
    }


if __name__ == "__main__":
    sys.exit(main())
