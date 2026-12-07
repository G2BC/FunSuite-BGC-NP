#!/usr/bin/env python
"""Which genes named "hypothetical protein" carry a protein signature that could name them? (docs/bgc_annotate.md section 29.) A maintainer script.

    python tests/benchmark/product_name_audit.py <results tree or a directory of them>... [--tsv OUT] [--limit N]

Reads a results tree (or every tree below a directory: a batch) and **nothing else is touched**: no tool runs, no cache is read and no tree is written. For each
sample it takes the genes of ``bgc_annotate/bgc_annotate.json`` (the product and where it came from), the InterProScan rows the run kept
(``bgc_annotate/evidence/interproscan_ingest.tsv``) and the protein lengths (``bgc_annotate/interproscan/proteins.fasta``), and asks **the package's own naming
functions** (``funsuite_bgc_np.bgc_annotate.product_names.signature_outcome`` over the package's own tables, ``load_rules()`` and the policy P18 of
``annotation_policies.yaml``: nothing of the rules is written again here) what the signature rungs N6, N6a, N6b and N6c give each gene. Run it with ``PYTHONPATH`` at the
checkout whose code you want to measure; the same trees under the base commit and under a branch are the before and after.

It prints three numbers for the genes the kept tree names "hypothetical protein":

* **kept**: the genes the tree itself names so (what the run that wrote it produced);
* **as built**: the genes still unnamed under this checkout's rules and tables (a table row gives a name only once it is signed);
* **if every proposed row were signed**: the same with every ``proposed`` row of the two signed tables read as signed (a measurement of what signing them would
  give; no run does it). The two numbers are equal when every row of the tables is signed.

Then the genes the rungs leave unnamed although they carry a signature, by the rule that refused each; the signatures the two tables give no name for (the proposed rows, the signed ``none``
rows and the signatures the tables do not list, by gene count); the genes a signed ``none`` leaves unnamed (the decision of the table's review); and the genes whose kept name came from
rung N6 and changes under these rules (old and new name). With ``--tsv`` it writes one line per kept ``hypothetical protein`` gene.
The database a gene's other signatures come from (PIRSR, PROSITE profiles, numeric CATH-Gene3D, SUPERFAMILY ...: no name, decided with the tables) is counted too.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping
from pathlib import Path

from funsuite_bgc_np import results_layout, step_reports
from funsuite_bgc_np.bgc_annotate import product_names as pn
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

csv.field_size_limit(10**9)
NO_NAME = "hypothetical protein"
INTERPROSCAN = "interproscan_ingest"
#: Signature databases whose rows are never names (low-complexity and structural regions) and therefore not counted as "other signatures".
NOT_SIGNATURES = frozenset({"COILS", "MobiDB-lite", "MobiDB_lite"})


def sample_trees(roots: list[Path]) -> Iterator[Path]:
    """Every results tree at or below ``roots`` (a directory with a BGC Annotate report in either layout)."""
    for root in roots:
        found = [root] if _report(root).is_file() else sorted(p for p in root.iterdir() if p.is_dir() and _report(p).is_file())
        if not found:
            raise SystemExit(f"{root}: no results tree (no BGC Annotate report) at or below it")
        yield from found


def _report(tree: Path) -> Path:
    return results_layout.locate(tree, step_reports.BGC_ANNOTATE_REPORT)


def _lengths(tree: Path) -> dict[str, int]:
    fasta = results_layout.locate(tree, step_reports.BGC_ANNOTATE_DIR / "interproscan" / "proteins.fasta")
    out: dict[str, int] = {}
    tag = None
    if not fasta.is_file():
        return out
    for line in fasta.read_text().splitlines():
        if line.startswith(">"):
            tag = line[1:].split()[0]
            out[tag] = 0
        elif tag is not None:
            out[tag] += len(line.strip())
    return out


def _rows(tree: Path) -> dict[str, list[rc.Row]]:
    """The ``domain`` rows of the InterProScan table by locus tag, as reconciliation reads them (``reconcile.Row``)."""
    table = results_layout.locate(tree, step_reports.bgc_annotate_evidence_table(INTERPROSCAN))
    by_gene: dict[str, list[rc.Row]] = defaultdict(list)
    if not table.is_file():
        return by_gene
    with table.open(newline="") as handle:
        for cells in csv.DictReader(handle, delimiter="\t"):
            if cells["feature_type"] != "domain":
                continue
            by_gene[cells["locus_tag"]].append(
                rc.Row(
                    evidence_id=cells["evidence_id"],
                    annotator=cells["annotator"],
                    tool=cells["tool"],
                    feature_type=cells["feature_type"],
                    feature_id=cells["feature_id"],
                    feature_label=cells["feature_label"] or None,
                    evidence_class=cells["evidence_class"],
                    level_hint=cells["level_hint"],
                    qualifiers=json.loads(cells["qualifiers"] or "{}"),
                    q_start=int(cells["q_start"]) if cells["q_start"] else None,
                    q_end=int(cells["q_end"]) if cells["q_end"] else None,
                    db_name=cells["db_name"] or None,
                    tool_version=cells["tool_version"] or None,
                    db_version=cells["db_version"] or None,
                )
            )
    return by_gene


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("roots", nargs="+", type=Path, help="a results tree, or a directory of results trees (a batch)")
    parser.add_argument("--tsv", type=Path, help="write one line per kept 'hypothetical protein' gene")
    parser.add_argument("--limit", type=int, default=15, help="how many entries of each list to print (default 15)")
    args = parser.parse_args(argv)

    import funsuite_bgc_np

    print(f"naming code: {Path(funsuite_bgc_np.__file__).parent}")
    resources = rc.load_resources()
    built, policy, values = resources.product_names, resources.product_policy, TOOL_DEFAULTS["bgc_annotate"]
    signed = dataclasses.replace(built, superfamilies=built.superfamilies.all_proposals_signed(), members=built.members.all_proposals_signed())
    print(f"P18 rule version {policy.rule_version}; tables: " + "; ".join(f"{name} {version} ({status})" for name, version, _digest, status in built.tables()[-2:]))

    totals: Counter[str] = Counter()
    kept_rung: Counter[str] = Counter()
    by_rung = {"built": Counter(), "signed": Counter()}
    refusals: Counter[str] = Counter()
    refusal_examples: dict[str, list[str]] = defaultdict(list)
    waiting: dict[tuple[str, str, str], set[tuple[str, str]]] = defaultdict(set)
    decided_none: set[tuple[str, str]] = set()
    other_databases: Counter[str] = Counter()
    changed: list[tuple[str, str, str, str, str]] = []
    lines: list[list[str]] = []

    for tree in sample_trees(args.roots):
        sample = tree.name
        report = json.loads(_report(tree).read_text())
        lengths, rows = _lengths(tree), _rows(tree)
        for gene in report["genes"]:
            tag, source = gene["locus_tag"], gene.get("product_source")
            totals["genes"] += 1
            kept_rung[source or "not recorded"] += 1
            gene_rows = rows.get(tag, [])
            length = lengths.get(tag)
            outcome = pn.signature_outcome(gene_rows, length, built, policy, values)
            if source == "funsuite:N6_interpro_name":
                if outcome.product is None or outcome.rung != pn.N6 or outcome.product.name != gene["product"]:
                    changed.append((sample, tag, gene["product"], outcome.product.name if outcome.product else "(none)", outcome.rung or "-"))
            if source != "none" and gene.get("product") != NO_NAME:
                continue
            totals["kept_hypothetical"] += 1
            if outcome.product is not None:
                by_rung["built"][outcome.rung or "-"] += 1
            else:
                by_rung["built"]["unnamed"] += 1
            all_signed = pn.signature_outcome(gene_rows, length, signed, policy, values)
            by_rung["signed"][all_signed.rung or "unnamed"] += 1
            cause = ""
            if all_signed.product is None:
                if all_signed.carries:
                    first = all_signed.refusals[0] if all_signed.refusals else None
                    cause = f"{first.code}: {first.signature}" if first else "carries a signature"
                    refusals[first.code if first else "?"] += 1
                    if len(refusal_examples[first.code if first else "?"]) < 3 and first:
                        refusal_examples[first.code].append(f"{sample} {tag} {first.signature} {first.detail}".strip())
                else:
                    states = sorted({a.state for a in all_signed.awaiting})
                    cause = "no signature that names it" + (f" ({', '.join(states)})" if states else "")
                    others = {r.db_name for r in gene_rows if (r.db_name or "") not in NOT_SIGNATURES | set(pn.MEMBER_DATABASES) and not r.qualifiers.get("interpro")}
                    for database in others:
                        other_databases[database or "?"] += 1
                    if "signed_none" in states:
                        decided_none.add((sample, tag))
            if outcome.rung != pn.N6:  # the tables decide the genes rung N6 does not name
                for a in outcome.awaiting:
                    waiting[(a.table, a.key, a.state)].add((sample, tag))
            lines.append([sample, tag, str(length or ""), gene.get("product", ""), outcome.rung or "", outcome.product.name if outcome.product else "", all_signed.rung or "", all_signed.product.name if all_signed.product else "", cause])

    kept = totals["kept_hypothetical"]
    print(f"\ngenes: {totals['genes']}; named by rung in the kept trees: " + ", ".join(f"{k.removeprefix('funsuite:')} {v}" for k, v in kept_rung.most_common()))
    print(f"\nkept 'hypothetical protein': {kept}")
    for label, key in (("as built (a row that is not signed gives no name)", "built"), ("if every proposed row were signed", "signed")):
        counts = by_rung[key]
        unnamed = counts.get("unnamed", 0)
        print(f"  {label}: still unnamed {unnamed} ({100 * unnamed / kept:.1f} % of them); named {kept - unnamed}: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items()) if k != "unnamed"))
    print(f"\nunnamed although the gene carries a signature that could name it (every proposed row signed): {sum(refusals.values())}")
    for code, count in refusals.most_common():
        print(f"  {count:6d}  {code}")
        for example in refusal_examples[code]:
            print(f"          e.g. {example}")
    print(f"\nunnamed because a signed 'none' decides the signature gives no name (every proposed 'none' read as signed): {len(decided_none)}")
    print("other signature databases on the remaining genes (no name by design: PIRSR, PROSITE profiles, numeric CATH-Gene3D, SUPERFAMILY ... ; genes per database):")
    print("  " + ", ".join(f"{db} {n}" for db, n in other_databases.most_common()))
    print("\nsignatures the two tables give no name for: not listed, a proposed row, or a signed 'none' (state, table, key; genes the signature is on among the kept 'hypothetical protein' genes):")
    ranked = sorted(waiting.items(), key=lambda item: (-len(item[1]), item[0]))
    for (table, key, state), genes in ranked[: args.limit]:
        print(f"  {len(genes):5d}  {state:14s} {table.split('/')[-1]:24s} {key}")
    print(f"  ({len(ranked)} signatures in all; unlisted {sum(1 for k, _ in ranked if k[2] == 'unlisted')}, proposed {sum(1 for k, _ in ranked if k[2].startswith('proposed'))}, signed none {sum(1 for k, _ in ranked if k[2] == 'signed_none')})")
    print(f"\ngenes whose kept name came from rung N6 and changes under these rules: {len(changed)} of {kept_rung.get('funsuite:N6_interpro_name', 0)}")
    pairs = Counter((old, new, rung) for _s, _t, old, new, rung in changed)
    for (old, new, rung), count in pairs.most_common(args.limit):
        print(f"  {count:4d}  {old}  ->  {new}   [{rung}]")
    if args.tsv:
        with args.tsv.open("w", newline="") as handle:
            writer = csv.writer(handle, delimiter="\t")
            writer.writerow(["sample", "locus_tag", "protein_length", "kept_product", "built_rung", "built_name", "signed_rung", "signed_name", "cause"])
            writer.writerows(lines)
        print(f"\nwrote {len(lines)} lines to {args.tsv}")
    return 0


def _unused(_: Mapping[str, str]) -> None:  # keeps the typing imports honest for tools that read this file
    return None


if __name__ == "__main__":
    sys.exit(main())
