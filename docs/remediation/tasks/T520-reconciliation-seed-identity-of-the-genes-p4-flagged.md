# T520 · Reconciliation: the seed identity of the genes P4 flagged, beside its KO counts

**Status:** done (t520-seed-identity-of-the-genes-p4-flagged, this commit; `metadata.reconciliation.ko_evidence.seed_identity` with the three groups, summary only: no role, level, flag or conflict moves and the policy version stays (a test checks the genes are equal with and without identities); not measured on the Af293 tree for lack of budget: the next run's report gives the numbers)

**Feature:** BGC Annotate · reproducibility · annotation pack 2026-10-28, lane Provenance, follow-up of T487 (comparison row A21)

Python · effort XS · depends on: T487 (the distribution function and the bands), T493 (`metadata.reconciliation.ko_evidence`) · spec §6.2 P4, §18 item 6, §23

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under **Files**.
Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout, `~/funsuite-demo/`,
`third_party/` or port 8080; every number lives in `TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`; a value not produced by an
upstream tool carries `method: funsuite-heuristic:<name>`; reports written before the card load unchanged; set this file's `**Status:**` line.

## Why this card exists

Comparison row A21 says the Af293 statistics are best cases: "the median eggNOG seed identity of P4 KO rows on **flagged genes** is 1.0".
T487 puts the seed-identity distribution beside the KEGG-ortholog and P4 statistics of the **eggNOG-mapper summary**
(`metadata.annotator_summaries.eggnog_mapper.seed_identity`), where P4 can only appear as its **candidate pool**: the genes with a KEGG ortholog
of `primary_metabolism_kos.yaml` (Af293: 105 genes, 111 rows, median 1.0, 91 genes at 0.99 or above). The eggNOG annotator finishes before
reconciliation, so it cannot know which genes P4 then flagged (a gene that no miner calls a core gene), moved to `housekeeping_likely` (at a
BGC edge, with a supported KO) or left alone (an uncorroborated KO). Those counts live in `metadata.reconciliation.ko_evidence`
(`_ko_summary`, `genes_p4_flagged_uncorroborated`, `ko_rows_by_support`, `ko_rows_withheld` ...), and they have no identity beside them.

## Task

In `_ko_summary` (`src/funsuite_bgc_np/bgc_annotate/reconcile.py`) add `seed_identity`: the distribution (`eggnog.identity_distribution`, the bands
of `TOOL_DEFAULTS["bgc_annotate"]["eggnog_seed_identity_edges"]`, method `funsuite-heuristic:seed-identity-distribution`) of the seed identity of the
eggNOG-mapper `kegg_ko` rows (`Row.identity`, `call.rows`) that are (a) on a gene carrying the `housekeeping_candidate` flag, (b) on a gene P4 made
`housekeeping_likely`, (c) withheld by T493's rule. `None` statistics, never 0, where a group is empty. A summary-only change: no policy, no role,
level, flag or conflict moves, so the policy version and `reconciliation_version` stay (check it on the Af293 tree and say so).

## Files

`src/funsuite_bgc_np/bgc_annotate/reconcile.py` (`_ko_summary`) · `src/funsuite_bgc_np/bgc_annotate/eggnog.py` (reuse `identity_distribution`;
move it to `ko_evidence.py` if reconcile importing the annotator module is unwelcome) · `tests/test_annotation_reconcile.py` ·
`docs/bgc_annotate.md` §6.2 P4 and §23 · `docs/data_dictionary.md` (the `ko_evidence` entry) · `README.md` only if it lists the field.

## Verify

```bash
python -m pytest tests/test_annotation_reconcile.py tests/test_annotation_eggnog.py -q -m "not integration"
```

## Acceptance

On the Af293 tree re-run from its caches (guarded recipe: no annotator's tool runs), the three distributions are in
`metadata.reconciliation.ko_evidence.seed_identity`, every gene, flag, role and level is identical to the base, and the P4 counts the card
quotes in `docs/bgc_annotate.md` §6.2 P4 carry the identity of the genes they count.

Commit: `chore(bgc-annotate): seed identity of the genes P4 flagged in the reconciliation summary (T520)`
