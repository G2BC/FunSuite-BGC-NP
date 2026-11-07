"""BGC Annotate: mutants of the curated-match decision's judgement and consolidation (T600).

``test_curated_match.py`` pins every comparison of the label rule itself (``label_of``) with a boundary table and its own mutants. This file does the same for the code around it:
one entry judged (a retired entry, the sub-span of a supercluster, the genes no search could match, the roles that count as missing), the consolidation of a locus (which entry a FunBGCs
entry attaches to, who decides, who gave the label), the supercluster rule, the compound merge, the listing and ``known_cluster``. ``scenarios()`` runs a handful of tiny synthetic loci
(``tests/curated_match_testkit.py``) and returns what a reader would see; each mutant is a one-line textual change of one function that must change that answer.
"""

from __future__ import annotations

import inspect
import textwrap
from typing import Any

import pytest

import curated_match_testkit as kit
from funsuite_bgc_np.bgc_annotate import curated_match as cm
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

RULE = cm.MatchRule.from_defaults()


def _decide(catalog: cm.ReferenceCatalog, rows: list[dict[str, Any]], bgc: Any = None) -> list[Any]:
    return cm.decide_bgc(bgc or kit.bgc(), rows, catalog=catalog, rule=RULE, relations=kit.FixedRelations())


def scenarios() -> dict[str, Any]:
    out: dict[str, Any] = {}
    six = kit.SIX
    # (a) one locus, both databases: the record, the label and who gave it, the compounds merged by InChIKey
    inchikey = "AAAAAAAAAAAAAA-BBBBBBBBBB-N"
    both = kit.catalog(
        mibig=[kit.mibig_entry("BGC9000001", six)],
        funbgcs=[kit.funbgcs_cluster("FBGC90001", six)],
        crosswalk=[kit.crosswalk_row("FBGC90001", "BGC9000001")],
        compounds=[kit.compound("testoxin", inchikey=inchikey, sources=["mibig:BGC9000001", "funbgcs:FBGC90001", "mibig_retired:BGC9000000"])],
    )
    rows = [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6), kit.funbgcs_row("FBGC90001", kit.all_pairs(6, skip=(2,)), 6)]
    (record,) = _decide(both, rows)
    out["both"] = [record.record_id, record.label, record.label_source, record.source_labels, [c.sources for c in record.compounds], record.flags, record.deciding_sources]
    same = [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6), kit.funbgcs_row("FBGC90001", kit.all_pairs(6), 6)]
    out["agree"] = [(r.label, r.label_source, r.name_agreement) for r in _decide(both, same)]
    # (b) a retired entry alone, and beside an active FunBGCs entry
    retired = kit.catalog(mibig=[kit.mibig_entry("BGC9000001", six, status="retired", retirement_reasons=("validation failed",))], funbgcs=[kit.funbgcs_cluster("FBGC90001", six)], crosswalk=[kit.crosswalk_row("FBGC90001", "BGC9000001")])
    (alone,) = _decide(retired, [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6)])
    out["retired_alone"] = [alone.label, alone.label_source, alone.deciding_sources, alone.claim, alone.flags, alone.source_records[0].decides]
    (beside,) = _decide(retired, [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6), kit.funbgcs_row("FBGC90001", kit.all_pairs(6, skip=(2,)), 6)])
    out["retired_beside"] = [beside.label, beside.label_source, beside.deciding_sources]
    # (c) a supercluster is cut along its MIBiG entries, each part its own reference and uncapped (T750); what cannot be cut stays capped and says why
    a, b = [kit.PKS, kit.OMT, kit.P450, kit.OMT], [kit.PKS2, kit.OMT, kit.P450, kit.OMT]
    cluster = kit.catalog(
        mibig=[kit.mibig_entry("BGC9000001", a), kit.mibig_entry("BGC9000002", b)],
        funbgcs=[kit.funbgcs_cluster("FBGC90001", a + b, metabolite="a/b")],
        crosswalk=[kit.crosswalk_row("FBGC90001", "BGC9000001", relation="overlapping_locus", shared=4, funbgcs_genes=8, mibig_genes=4), kit.crosswalk_row("FBGC90001", "BGC9000002", relation="overlapping_locus", shared=3, funbgcs_genes=8, mibig_genes=4, rank=2)],
        compounds=[
            kit.compound("a", inchikey="AAAAAAAAAAAAAA-BBBBBBBBBB-N", sources=["mibig:BGC9000001"]),
            kit.compound("b", inchikey="CCCCCCCCCCCCCC-DDDDDDDDDD-N", sources=["mibig:BGC9000002"]),
            kit.compound("a/b", inchikey=None, sources=["funbgcs:FBGC90001"]),
        ],
    )

    def pieces(rows: list[dict[str, Any]], bgc: Any, catalog: Any = cluster, rule: Any = RULE) -> list[Any]:
        return cm.decide_bgc(bgc, rows, catalog=catalog, rule=rule, relations=kit.FixedRelations())

    def funbgcs_of(record: Any) -> Any:
        return next(r for r in record.source_records if r.source == "funbgcs")

    part = [kit.mibig_row("BGC9000001", kit.all_pairs(4), 4), kit.funbgcs_row("FBGC90001", kit.all_pairs(4), 8, collinearity={"kendall_tau_abs": 0.1})]
    (rec,) = _decide(cluster, part, kit.bgc(4))
    funbgcs = funbgcs_of(rec)
    out["super_part"] = [
        rec.mibig, rec.funbgcs, rec.label, rec.label_source, funbgcs.label, funbgcs.reference_genes, funbgcs.reference_coverage, funbgcs.missing_by_role, rec.flags,
        funbgcs.supercluster["max_label"], funbgcs.supercluster["split"]["state"], funbgcs.collinearity["pairs"], funbgcs.collinearity["kendall_tau_abs"], [c.name for c in rec.compounds],
    ]
    whole = [kit.mibig_row("BGC9000001", kit.all_pairs(4), 4), kit.mibig_row("BGC9000002", [(f"G{i + 4}", i, 0.99) for i in range(1, 5)], 4), kit.funbgcs_row("FBGC90001", kit.all_pairs(8), 8)]
    out["super_whole"] = sorted((r.mibig, r.funbgcs, r.label) for r in _decide(cluster, whole, kit.bgc(8, core=("G1", "G5"))))
    # the genes two MIBiG entries both pair go to the entry that pairs most of the entry's genes; a tie goes to the accession
    redundant = [kit.mibig_row("BGC9000002", kit.all_pairs(4), 4), kit.mibig_row("BGC9000001", kit.all_pairs(4), 4), kit.funbgcs_row("FBGC90001", kit.all_pairs(4), 8)]
    out["super_redundant"] = sorted((r.mibig, r.funbgcs) for r in _decide(cluster, redundant, kit.bgc(4)))
    most = [kit.mibig_row("BGC9000002", kit.all_pairs(4), 4), kit.mibig_row("BGC9000001", kit.all_pairs(2), 4), kit.funbgcs_row("FBGC90001", kit.all_pairs(4), 8)]
    out["super_most_pairs"] = sorted((r.mibig, r.funbgcs) for r in _decide(cluster, most, kit.bgc(4)))
    # what no MIBiG entry pairs is a capped remainder from the reference floor's three genes, and is left out below it
    def remainder(n: int) -> list[Any]:
        rows = [kit.mibig_row("BGC9000001", kit.all_pairs(4), 4), kit.funbgcs_row("FBGC90001", kit.all_pairs(4 + n), 8)]
        found = [(r.mibig, r.funbgcs, r.label, funbgcs_of(r).supercluster["split"]["state"], funbgcs_of(r).supercluster["split"].get("pairs"), funbgcs_of(r).collinearity["pairs"]) for r in _decide(cluster, rows, kit.bgc(4 + n, core=("G1",)))]
        return sorted(found, key=lambda item: tuple(str(x) for x in item))
    out["super_remainder"] = {n: remainder(n) for n in (2, 3, 4)}
    # an entry no MIBiG entry pairs, an entry whose name joins compounds, and the cut turned off
    (alone,) = _decide(cluster, [kit.funbgcs_row("FBGC90001", kit.all_pairs(4), 8)], kit.bgc(4))
    out["super_not_split"] = [alone.label, alone.flags, funbgcs_of(alone).supercluster["split"]]
    off = cm.MatchRule.from_defaults({**TOOL_DEFAULTS["curated_match"], "supercluster_split": False})
    (capped,) = pieces(part, kit.bgc(4), rule=off)
    out["super_off"] = [capped.label, capped.label_source, funbgcs_of(capped).label, capped.flags, funbgcs_of(capped).supercluster["split"], [c.name for c in capped.compounds]]
    # with the cut off the whole entry attaches to the MIBiG entry that shares most genes with it in the crosswalk
    whole_off = pieces(whole, kit.bgc(8, core=("G1", "G5")), rule=off)
    out["super_off_whole"] = sorted((r.mibig, r.funbgcs, r.label) for r in whole_off)
    # the genes the entry's other part matches are not this part's missing genes
    c0 = kit.catalog(
        mibig=[kit.mibig_entry("BGC9000001", a), kit.mibig_entry("BGC9000002", b)],
        funbgcs=[kit.funbgcs_cluster("FBGC90001", [kit.PKS, kit.OMT, kit.P450, kit.OMT, kit.PKS2, kit.OMT, kit.P450, kit.OMT], metabolite="a/b")],
        crosswalk=[kit.crosswalk_row("FBGC90001", "BGC9000001", relation="overlapping_locus", shared=3, funbgcs_genes=8, mibig_genes=4), kit.crosswalk_row("FBGC90001", "BGC9000002", relation="overlapping_locus", shared=5, funbgcs_genes=8, mibig_genes=4, rank=2)],
    )
    interleaved = [
        kit.mibig_row("BGC9000001", [("G1", 1, 0.99), ("G2", 2, 0.99), ("G3", 3, 0.99)], 4),
        kit.mibig_row("BGC9000002", [("G4", 1, 0.99), ("G5", 2, 0.99), ("G6", 3, 0.99), ("G7", 4, 0.99)], 4),
        kit.funbgcs_row("FBGC90001", [("G1", 1, 0.99), ("G2", 3, 0.99), ("G3", 4, 0.99), ("G4", 2, 0.99), ("G5", 5, 0.99), ("G6", 6, 0.99), ("G7", 7, 0.99), ("G8", 8, 0.99)], 8),
    ]
    mine = {r.mibig: funbgcs_of(r) for r in _decide(c0, interleaved, kit.bgc(8, core=("G1", "G5")))}
    out["super_foreign"] = [(acc, mine[acc].label, mine[acc].reference_genes, mine[acc].missing_by_role) for acc in sorted(mine) if acc]
    # (d) a name that joins compounds with no MIBiG entry, and one a MIBiG entry covers
    joined = kit.catalog(funbgcs=[kit.funbgcs_cluster("FBGC90001", six, metabolite="a/b")])
    (joined_record,) = _decide(joined, [kit.funbgcs_row("FBGC90001", kit.all_pairs(6), 6)])
    out["joined"] = [cm.supercluster_of(joined, RULE, "FBGC90001") is not None, joined_record.label, joined_record.source_records[0].supercluster["split"]["state"], joined_record.source_records[0].supercluster["split"]["reason"]]
    covered = kit.catalog(mibig=[kit.mibig_entry("BGC9000001", six)], funbgcs=[kit.funbgcs_cluster("FBGC90001", six, metabolite="a/b")], crosswalk=[kit.crosswalk_row("FBGC90001", "BGC9000001")])
    out["joined_covered"] = cm.supercluster_of(covered, RULE, "FBGC90001") is None
    two = kit.catalog(mibig=[kit.mibig_entry("BGC9000001", six), kit.mibig_entry("BGC9000002", six)], funbgcs=[kit.funbgcs_cluster("FBGC90001", six)], crosswalk=[kit.crosswalk_row("FBGC90001", "BGC9000001", relation="overlapping_locus"), kit.crosswalk_row("FBGC90001", "BGC9000002", relation="partial_overlap", rank=2)])
    out["one_partner_is_no_supercluster"] = cm.supercluster_of(two, RULE, "FBGC90001") is None
    # (e) the genes no search could match, the roles that count as missing, the transport and the regulation that do not
    catalog = kit.catalog(funbgcs=[kit.funbgcs_cluster("FBGC90001", kit.TEN, unsearchable=(2,))])
    (unsearchable,) = _decide(catalog, [kit.funbgcs_row("FBGC90001", kit.all_pairs(10, skip=(2,)), 10)])
    out["unsearchable"] = [unsearchable.label, [(g.reference, g.searchable) for g in unsearchable.source_records[0].missing_genes]]
    plain = kit.catalog(mibig=[kit.mibig_entry("BGC9000001", kit.TEN)])
    out["missing_roles"] = {
        skip: _decide(plain, [kit.mibig_row("BGC9000001", kit.all_pairs(10, skip=(skip,)), 10)])[0].label for skip in (2, 7, 8, 10)
    }
    # (f) the backbone of a reference that records none: the genes the BGC Mining tools call core stand in
    nameless = kit.catalog(mibig=[kit.mibig_entry("BGC9000001", [kit.NONE, kit.OMT, kit.OMT, kit.NONE])])
    out["core_stands_in"] = [_decide(nameless, [kit.mibig_row("BGC9000001", kit.all_pairs(4), 4)], kit.bgc(core=core))[0].label for core in (("G1",), ("G7",))]
    # (g) the funbgcs identity is a percent in the row: 0.99 is S1 at the 0.95 floor, 0.9 is not
    one = kit.catalog(funbgcs=[kit.funbgcs_cluster("FBGC90001", six)])
    out["identity_floor"] = [_decide(one, [kit.funbgcs_row("FBGC90001", kit.all_pairs(6, identity=value), 6)])[0].label for value in (0.99, 0.90)]
    # (g2) what an S2 may claim, and two names of one compound (one InChIKey) are one compound
    genus = kit.catalog(mibig=[kit.mibig_entry("BGC9000001", six, taxid=1001)])
    (s2,) = _decide(genus, [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6)])
    out["s2"] = [s2.label, s2.claim, s2.propagates]
    names = kit.catalog(
        mibig=[kit.mibig_entry("BGC9000001", six)],
        funbgcs=[kit.funbgcs_cluster("FBGC90001", six)],
        crosswalk=[kit.crosswalk_row("FBGC90001", "BGC9000001")],
        compounds=[kit.compound("testoxin", inchikey=inchikey, sources=["mibig:BGC9000001"]), kit.compound("testoxin A", inchikey=inchikey, sources=["funbgcs:FBGC90001"])],
    )
    (merged,) = _decide(names, same)
    out["one_inchikey"] = [[(c.name, c.sources) for c in merged.compounds], merged.name_agreement]
    # (h) a taxon the entry does not record
    out["no_taxid"] = _decide(kit.catalog(mibig=[kit.mibig_entry("BGC9000001", six, taxid=None)]), [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6)])[0].label
    # (i) the listing and known_cluster
    kept, left_out = cm.listed_records([type("R", (), {"label": label}) for label in ["S1", "S3", "S4", "S4", "S4", "S4", "S4"]], RULE)
    out["listing"] = [len(kept), left_out]
    out["known"] = [cm.known_cluster_of(label, searched=True, hits_judged=judged) for label, judged in (("S1", False), ("S2", False), ("S3", False), ("S4", False), (None, False), (None, True))] + [cm.known_cluster_of("S1", searched=False, hits_judged=False)]
    # (j) the lookup in reconciliation
    inputs = {"mibig": True, "funbgcs": False, "knownclusterblast": False}
    out["lookup"] = [
        cm.reconcile_curated_match([], run=run, inputs=ins, entries_judged=0, below_floor=0, hits_judged=False)[0] is not None and cm.reconcile_curated_match([], run=run, inputs=ins, entries_judged=0, below_floor=0, hits_judged=False)[0].state
        for run, ins in ((("done", None), inputs), (("done", None), {"mibig": False, "funbgcs": False}), (("failed", "boom"), inputs), (("not_requested", "r"), inputs), (None, inputs))
    ]
    # (k) a FunBGCs pair carries its identity as a percent; a KnownClusterBlast hit gives the order of a MIBiG entry
    pair_rows = kit.funbgcs_row("FBGC90001", kit.all_pairs(2, identity=0.5), 6)
    out["pairs"] = [(p.query, p.reference, p.identity) for p in cm.entry_candidates([pair_rows])[0].pairs]
    scattered = {"kendall_tau": 0.1, "kendall_tau_abs": 0.1, "pairs_positioned": 6}
    with_kcb = _decide(kit.catalog(mibig=[kit.mibig_entry("BGC9000001", six)]), [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6), kit.kcb_row("BGC9000001", collinearity=scattered)])[0]
    out["kcb_order"] = [with_kcb.label, with_kcb.source_records[0].collinearity_basis, [c["accession"] for c in with_kcb.source_records[0].corroboration]]
    return out


BASELINE = scenarios()

#: (function, old text, new text): one change of one function; the scenarios must answer differently.
MUTANTS: list[tuple[str, str, str]] = [
    ("_record", "deciding = [r for r in sources if r.decides]", "deciding = [r for r in sources]"),
    ("_record", 'label_source = "both" if len(winners) == 2 else winners[0]', "label_source = winners[0]"),
    ("_record", 'claim = {"S1": "curated_compound_set", "S2": rule.s2_claim, "S3": "analog_of", "S4": "none"}[label]', 'claim = {"S1": "curated_compound_set", "S2": "analog_of", "S3": "analog_of", "S4": "none"}[label]'),
    ("_record", 'if any(tag.startswith("mibig_retired:") for compound in compounds for tag in compound.sources):', "if False:"),
    ("_record", "if any(state != SPLIT_PART for state in states):", "if False:"),
    ("_record", "if any(state == SPLIT_PART for state in states):", "if False:"),
    ("_best_decider", "deciding = [r for r in records if r.decides]", "deciding = list(records)"),
    ("consolidate", "best = sorted(options, key=lambda row: (-row.shared_genes, -row.fraction_of_mibig, row.mibig_entry))[0]", "best = sorted(options, key=lambda row: (row.shared_genes, -row.fraction_of_mibig, row.mibig_entry))[0]"),
    ("consolidate", "options = [row for row in catalog.locus_partners_of_funbgcs(fbgc) if row.mibig_entry in mibig]", "options = []"),
    ("supercluster_of", "if len(entries) >= rule.supercluster_min_mibig_partners:", "if len(entries) > rule.supercluster_min_mibig_partners:"),
    ("supercluster_of", "if not entries and cluster is not None and is_joined_name(", "if cluster is not None and is_joined_name("),
    ("ReferenceCatalog.locus_partners_of_funbgcs", "return [row for row in self.partners_of_funbgcs(fbgc_id) if row.relation in LOCUS_RELATIONS and row.mibig_status == STATUS_ACTIVE]", "return list(self.partners_of_funbgcs(fbgc_id))"),
    ("judge_source", "scope = [gene for gene in listed if gene.order is not None and low <= gene.order <= high and gene.reference not in foreign]", "scope = listed"),
    ("judge_source", "scope = [gene for gene in listed if gene.order is not None and low <= gene.order <= high and gene.reference not in foreign]", "scope = [gene for gene in listed if gene.order is not None and low <= gene.order <= high]"),
    ("judge_source", 'supercluster["max_label"] = None', 'supercluster["max_label"] = rule.supercluster_max_label'),
    ("judge_source", 'order_record, order_basis = make_collinearity(candidate.pair_records, query_genes), "funbgcs_pairs"', 'order_record, order_basis = candidate.collinearity, "funbgcs_pairs"'),
    ("judge_source", "if source == \"funbgcs\" and state in (SPLIT_PART, SPLIT_REMAINDER) and candidate.pair_records:", "if False:"),
    ("judge_source", "assessable_missing = [gene for gene in missing if gene.searchable]", "assessable_missing = list(missing)"),
    ("judge_source", 'if gene.role in rule.missing_counts_as_tailoring and gene.role != "backbone")', 'if gene.role == "tailoring")'),
    ("judge_source", "cap = rule.supercluster_max_label if supercluster is not None and state != SPLIT_PART else None", "cap = None"),
    ("judge_source", "cap = rule.supercluster_max_label if supercluster is not None and state != SPLIT_PART else None", "cap = rule.supercluster_max_label if supercluster is not None else None"),
    ("split_supercluster", 'if supercluster.get("reason") != SUPERCLUSTER_CROSSWALK:', "if False:"),
    ("split_supercluster", "if not rule.supercluster_split:", "if False:"),
    ("split_supercluster", "for entry in sorted(reach, key=lambda e: (-len(reach[e]), e)):", "for entry in sorted(reach):"),
    ("split_supercluster", "for entry in sorted(reach, key=lambda e: (-len(reach[e]), e)):", "for entry in sorted(reach, key=lambda e: (len(reach[e]), e)):"),
    ("split_supercluster", "pairs = [pair for pair in reach[entry] if _pair_key(pair) not in taken]", "pairs = list(reach[entry])"),
    ("split_supercluster", "if len(rest) >= rule.min_reference_genes:", "if len(rest) > rule.min_reference_genes:"),
    ("split_supercluster", "if len(rest) >= rule.min_reference_genes:", "if rest:"),
    ("split_supercluster", "foreign = frozenset(pair.reference for _, other in parts for pair in other) - mine", "foreign = frozenset()"),
    ("split_supercluster", "reach[entry] = [pair for pair in candidate.pairs if pair.query in queries]", "reach[entry] = list(candidate.pairs)"),
    ("restricted", "records = tuple(r for r in candidate.pair_records if (str(r.get(\"source_locus\")), str(r.get(\"target_id\") or r.get(\"target_locus\"))) in keep)", "records = candidate.pair_records"),
    ("consolidate", "if state == SPLIT_REMAINDER:\n            continue", "if False:\n            continue"),
    ("consolidate", "if state == SPLIT_PART:", "if False:"),
    ("consolidate", "if row is not None and row.mibig_entry in mibig:\n                attached[index] = (row.mibig_entry, row)\n                continue", "pass"),
    ("merge_compounds", "if part:\n                continue", "if False:\n                continue"),
    ("judge_source", "matched_backbone = [pair for pair in in_scope_pairs if pair.query in core]", "matched_backbone = []"),
    ("judge_source", "coverage = (len(matched_in_scope) / total) if total else None", "coverage = (len(matched_in_scope) / len(listed)) if listed else None"),
    ("judge_source", "tau = _fraction(order_record.get(\"kendall_tau_abs\")) if order_record is not None else None", "tau = None"),
    ("judge_source", 'elif source == "mibig":\n        hit_kcb = next((h for h in kcb if h.bare_accession == accession), None)', 'elif source == "mibig" and False:\n        hit_kcb = next((h for h in kcb if h.bare_accession == accession), None)'),
    ("_entry_status", "if entry.status != STATUS_ACTIVE:", "if False:"),
    ("_entry_taxid", "return entry.taxon.taxid_current or entry.taxon.taxid", "return None"),
    ("merge_compounds", 'identity = compound.inchikey or f"name:{compound.compound_key}"', 'identity = f"name:{compound.compound_key}"'),
    ("entry_candidates", "(_fraction(p.get(\"identity\")) / 100.0) if _fraction(p.get(\"identity\")) is not None else None", "_fraction(p.get(\"identity\"))"),
    ("listed_records", "elif weak < rule.s4_listed_max:", "elif True:"),
    ("known_cluster_of", 'if label in ("S1", "S2"):', 'if label in ("S1",):'),
    ("known_cluster_of", "if not searched:\n        return None", "if False:\n        return None"),
    ("reconcile_curated_match", 'if not (inputs.get("mibig") or inputs.get("funbgcs")):', "if False:"),
    ("reconcile_curated_match", 'if status != "done":', "if False:"),
    ("reconcile_curated_match", "if run is None:\n        return None, None", "if False:\n        return None, None"),
]


def _owner_and_name(path: str) -> tuple[Any, str]:
    """The module (or the class, for ``Class.method``) a mutant patches, and the function's own name."""
    owner, _, name = path.rpartition(".")
    return (getattr(cm, owner) if owner else cm), name


def _mutated(path: str, old: str, new: str) -> Any:
    owner, name = _owner_and_name(path)
    source = textwrap.dedent(inspect.getsource(getattr(owner, name)))
    assert old in source, f"the mutant's text is not in {path} any more: {old!r}"
    namespace = dict(vars(cm))
    exec(compile(source.replace(old, new, 1), "<mutant>", "exec"), namespace)  # noqa: S102 - a test of the tests
    return namespace[name]


class TestTheScenarios:
    def test_the_baseline_says_what_the_card_says(self) -> None:
        assert BASELINE["both"][:3] == ["BGC9000001+FBGC90001", "S1", "mibig"]
        assert BASELINE["retired_alone"][:4] == ["S4", "none", [], "none"]
        assert BASELINE["super_part"][:6] == ["BGC9000001", "FBGC90001", "S1", "both", "S1", 4]  # T750: the part is S1 from FunBGCs too, uncapped
        assert BASELINE["super_part"][9:13] == [None, "part", 4, 1.0] and BASELINE["super_part"][13] == ["a"]
        assert BASELINE["super_whole"] == [("BGC9000001", "FBGC90001", "S1"), ("BGC9000002", "FBGC90001", "S1")]
        assert BASELINE["super_redundant"] == [("BGC9000001", "FBGC90001"), ("BGC9000002", None)] and BASELINE["super_most_pairs"] == [("BGC9000001", None), ("BGC9000002", "FBGC90001")]
        assert BASELINE["super_remainder"][2] == [("BGC9000001", "FBGC90001", "S1", "part", 4, 4)]
        assert BASELINE["super_remainder"][3] == [("BGC9000001", "FBGC90001", "S1", "part", 4, 4), (None, "FBGC90001", "S3", "remainder", 3, 3)]  # a part keeps the order of its own pairs
        assert BASELINE["super_not_split"][0] == "S3" and BASELINE["super_not_split"][2]["state"] == "not_split"
        assert BASELINE["super_off_whole"] == [("BGC9000001", "FBGC90001", "S1"), ("BGC9000002", None, "S1")]
        assert BASELINE["super_off"][:3] == ["S1", "mibig", "S3"] and BASELINE["super_off"][4]["state"] == "not_split" and BASELINE["super_off"][5] == ["a", "a/b"]
        assert BASELINE["super_foreign"][0][:3] == ("BGC9000001", "S1", 3) and BASELINE["super_foreign"][0][3] == {}
        assert BASELINE["joined"][:3] == [True, "S3", "not_split"] and "no MIBiG entry covers a compound" in BASELINE["joined"][3] and BASELINE["joined_covered"] and BASELINE["one_partner_is_no_supercluster"]
        assert BASELINE["missing_roles"] == {2: "S2", 7: "S1", 8: "S1", 10: "S2"}  # a missing transporter or regulator costs nothing, a tailoring or unknown gene costs S1
        assert BASELINE["identity_floor"] == ["S1", "S2"] and BASELINE["core_stands_in"] == ["S1", "S4"] and BASELINE["no_taxid"] == "S3"
        assert BASELINE["listing"] == [5, 2] and BASELINE["known"] == ["curated_match", "curated_match", "weak_similarity", "weak_similarity", "no_reference_match", "weak_similarity", None]
        assert BASELINE["lookup"] == ["searched", "not_searched", "not_searched", "not_searched", False]
        assert BASELINE["pairs"] == [("G1", "PROT9000101", 0.5), ("G2", "PROT9000102", 0.5)]
        assert BASELINE["kcb_order"] == ["S2", "knownclusterblast_pairs", ["BGC9000001.1"]]  # scattered pairs are not S1; S2 has no order condition, the record's flag says so
        assert BASELINE["s2"] == ["S2", "curated_analogue", ["curated_analogue", "name", "class"]]
        assert BASELINE["one_inchikey"] == [[("testoxin", ["funbgcs:FBGC90001", "mibig:BGC9000001"])], "agree"]  # two names, one InChIKey: one compound with both sources


class TestEveryRuleOfTheJudgementAndTheConsolidationIsTested:
    @pytest.mark.parametrize(("name", "old", "new"), MUTANTS, ids=[f"{i:02d}-{name}" for i, (name, _, _) in enumerate(MUTANTS)])
    def test_the_scenarios_catch_the_mutant(self, monkeypatch: pytest.MonkeyPatch, name: str, old: str, new: str) -> None:
        owner, function = _owner_and_name(name)
        monkeypatch.setattr(owner, function, _mutated(name, old, new))
        try:
            changed = scenarios() != BASELINE
        except Exception:  # a mutant that breaks a contract is noticed too
            changed = True
        assert changed, f"no scenario catches the mutant of {name}: {old!r} -> {new!r}"
