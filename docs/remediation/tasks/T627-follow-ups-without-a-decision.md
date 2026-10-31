# T627 · The small follow-ups of T599-T626 that need no decision

**Status:** todo (the user's instruction of 2026-10-31: "resolve the Small follow-ups, written on their cards and needing no decision")

**Feature:** BGC Mining consolidation · Snakemake · results tree · Step 0 · BGC Annotate exports · web

Collected from the Outcomes of T601, T606, T612/T620, T626. Left out on purpose because each needs a decision or data: T604's `contradiction_rules` (which MIBiG bioactivity maps to which predicted endpoint is the user's call), T617's architecture-match rule (to relax after T619 measures it), T598's FunBGCs `--max-target-seqs` (changes search results).

## Task

1. **`whole_sequence.detectors_asked` under Snakemake** (T626): `funsuite consolidate`, as the `bgc_consolidation` rule runs it, has no `asked_tools`, so it writes display names (`antiSMASH_8`) where the CLI and the web job write tool tokens (`antismash`). Give the consolidation the tools the run asked for on the Snakemake path too (from the config, through the adapter/strategy, never inferred from the folders), so the three paths write the same tokens; an older report loads unchanged.
2. **The results manifest under Snakemake** (T626): the CLI and the web job write `results_manifest.json` at the end of BGC Mining; Snakemake only at `final_output`. Write it at the same point on the Snakemake path (the rule that ends BGC Mining), so a tree is self-describing whatever the entry point.
3. **The consolidation's own GFF3 is not valid** (T620): `consolidated` / `bgc_mining.gff3` writes a gene's whole span as one `CDS` line with no phase, and an empty `tools=` attribute; `gt gff3validator` rejects both (the final GFF3 builds its own lines and is valid). Write CDS lines per exon segment with their phase (or no CDS line where the segments are not known, with gene and mRNA lines only), drop empty attributes, and keep every attribute the web and BGC Annotate read; `gt gff3validator` must accept the file (test on a small synthetic report; live on a copy of SSB000082.1).
4. **antiSMASH's own `<sample>.zip` in older trees** (T612, T626): new runs pass `--no-zip-output`; `funsuite results migrate` moves an existing antiSMASH `.zip` (a repackaged copy of the folder) to `trash_to_review/` with the other duplicates, listed, never deleted.
5. **Step 0's per-family starfish `metaeukData`** (T626): check `gene_prediction/starfish/families/<family>/metaeukData/` for files identical to siblings (as T626 found for Step 1's `geneFinder/`); move true copies to `z_work/b_step0_gene_prediction/starfish/` at the end of a run and in a migration, record it in the run record; leave what a reader needs.
6. **The curated compounds TSV is not downloadable** (T601): `bgc_annotate/exports/fungi_bgc_curated_compounds.tsv` is not on `annotation_exports`' allow-list; add it (the allow-list rule: a name matched before any path join, a regular file whose real path is inside the exports folder) and list it where the page lists the other exports.
7. **Curated classes and properties shown twice** (T606): the curated-chemistry panel's compound cards and the Chemical Classification / Bioactivity & Properties tabs' T603/T604 blocks show the same per-compound classes and properties. Keep each value in one place: the panel keeps the compound card's summary (structure, source, flags, bioactivities, evidence) and links to the tab for the classes and the predicted properties, or the tabs drop their per-compound list and point at the panel; choose the one that leaves each tab truthful and complete on its own (T429/T430 rules: no empty component), and say which.

## Acceptance

`snakemake -n` and a small real Snakemake consolidation on a copy of SSB000082.1 write tool tokens and a manifest; `gt gff3validator` accepts the consolidation's GFF3 on that copy; a migrated older tree has its antiSMASH zip in `trash_to_review/`; the curated compounds TSV downloads from the server; no curated class or property value is drawn twice on a BGC page. Older reports and trees load unchanged.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `snakefmt --check`; `snakemake -n` (both configs); `npm --prefix web test`; `npm --prefix web run build`.
