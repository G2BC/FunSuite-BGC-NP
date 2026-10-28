# T472 · BiG-SCAPE: a cohort run that reports `gcf_id`, and the MIBiG part of the scan shared between samples

**Status:** todo (split off from T451; no decision needed to start the second part, the first needs the user's choice of what a cohort is)

**Feature:** BGC Mining (BiG-SCAPE)

Python + Snakemake + web · effort M · audit issue C12 · follows T451

## Why this card exists

T451 (decision 56, Q9.3) made a single genome report a `reference_family` and no `gcf_id`, and kept `gcf_id` "for multi-genome cohorts". It wrote
the rule (`bigscape.GCF_MIN_GENOMES` = 2, `annotate_raw_bgcs_with_bigscape(report_gcf=True)`, `metadata.bigscape.genomes` / `gcf_reported`) but **no
FunSuite command builds a BiG-SCAPE run over more than one genome**: the consolidation reads one assembly (`genomes` is 1), and `funsuite bigscape
<dir>` / the `bigscape_clustering` rule take one sample's results. So the cohort half of the decision is code without a caller. Two things follow.

1. **A cohort run.** Something has to put the candidate BGCs of several samples into one BiG-SCAPE run and write the families back to each
   sample's report with `genomes >= 2`. What a cohort is (the samples of one `config/samples.tsv`; a directory of results trees; a named list) and
   where its output lives (one `results/cohort/<name>/bigscape/`; the per-sample reports must not be rewritten by another sample's run: decision 39's
   "BGC Mining's report is never rewritten" applies) is the user's to choose, hence `todo` with a decision.
2. **The MIBiG scan is paid once per sample.** On the 123 staged records of Af293 (`GCF_000002655.1`) the run took 934 s at `--cores 4` (about 15 s
   without references), almost all of it `hmmsearch` of the 44,149 CDS of MIBiG's 2,632 entries against Pfam-A. BiG-SCAPE stores that work in the
   run's own database (`<output>/<name>.db`), keyed by the GenBank file's content hash, so a database that already holds the MIBiG entries would
   scan only the new candidates. T451 did not seed a database: the schema and `DB.check_config_hash` of BiG-SCAPE 2.0.3 must be read first, and any copy of
   a database is FunSuite's to verify (never patch BiG-SCAPE). This part needs no decision.

## Task

1. Measure what a seeded database saves (a database made once by `funsuite setup`, copied into `consolidated/bigscape/` before a run) and whether
   BiG-SCAPE accepts it (`DB.load_from_disk`, `check_config_hash`); if it does, make setup build it from the pinned set and the run copy it, recording its
   sha256 in the manifest; if it does not, say why in this card and stop.
2. Once the user has said what a cohort is: one cohort run, `gcf_id` written to the cohort's own report with `genomes` and `gcf_reported: true`, the web's
   GCF network drawing it, the three paths (CLI, Snakemake, web) wired, tests, docs.
3. Carry `reference_family` into the TSV, GFF3 and GenBank exports (where `gcf_id` was a column and a qualifier), and show it on the BGC page.
4. Check whether `--mix`, or `--classify class`, lets a non-antiSMASH candidate (FunBGCeX, f-BGM, ICSBGC: read with `--force-gbk`, bin `Categoryless`) meet MIBiG
   entries of its own class; today only a BGC with an antiSMASH region can get a reference family (T451, `docs/bgc_mining.md`).
