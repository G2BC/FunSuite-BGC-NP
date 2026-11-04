# T542 · Step 0 · Gene Prediction: its place in the pipeline, the three paths, and what the input guard refuses (decision card)

**Status:** done (board review of 2026-11-04, decision 77: D1-D6 built by T546, T552 and T553)

**Feature:** Step 0 · Gene Prediction (new) · gene prediction pack 2026-10-29 · blocks T546, T552, T553

This is a decision card. Nothing in it is decided until the user answers. The orchestrator records the answer in a `## Decided`
section of this file (date, the user's words, the option per item), sets the `**Status:**` line to `todo (decided <date>: …)` and
adds the board decision to `docs/remediation/README.md`. A decision card changes no code.

## Decided (the user, 2026-10-29)

The user's word: "approved". Every item takes its option **A**.

- **D1 = A:** badge "Step 0", heading "Step 0/5 — Gene Prediction"; the five analysis steps keep "Step N/5".
- **D2 = A:** opt-in on all three paths (the CHAMOIS pattern, decision 15).
- **D3 = A:** an input that already carries gene models is refused.
  - Host-genome models (T561) are not annotation of the input. They arrive as a separately named evidence file
    (`--host-models FILE`, or the sample sheet's `host_models` column; T564) and are never read from the sample folder.
  - So the refusal stands as written, including "a GFF3 beside the FASTA".
- **D4 = A:** no hard ceiling above the configurable limit (1,192,580 bp).
- **D5 = A:** a GenBank or a FASTA with exactly one record.
- **D6 = A:** IUPAC DNA, case ignored, uppercased before any tool.

## Why this card exists

The user decided on 2026-10-29 that gene prediction enters FunSuite as an opt-in **Step 0 · Gene Prediction**. Step 0
accepts one "small" genomic sequence per file, never a whole genome or a file holding more than one sequence. Its size limit
is easy to configure: for now, 1.5 × the largest Starship. Six choices follow from that decision and from the code at
`c780294c`:

- how Step 0 is numbered (decision 30 fixed five steps);
- which execution paths carry it;
- what the guard refuses beyond the user's two rules.

## Evidence

- **The five-step registry.** `pipeline_steps.STEPS` holds five steps numbered 1–5, and `step_position` prints
  `Step {number}/{len(STEPS)}`. A sixth entry would turn every "Step N/5" into "N/6", in the terminal, the web and the docs.
  Decision 30 removed numeric step names outright.
- **Opt-in precedents.**
  - CHAMOIS is opt-in on all three paths, with an unchecked web box (decision 15).
  - BGC-MAC is opt-in on CLI and Snakemake and retired from the web (decision 55).
  - The web runs documented defaults and records them (decision 21).
- **Input discovery today** (`consolidation/genome_io.resolve_sample_genome_sources`).
  - It takes the **first** `.gbk`/`.fasta`/`.gff` met in a folder (`_search_folder_for_sources`).
  - It falls back to an antiSMASH output directory.
  - A FASTA without a GFF3 gives no records.
- **Size limit.** The largest Starship in Starbase 0.4.0-pre is SSB002339.1, at 795,053 bp, so the user's rule gives
  1,192,579.5 bp, i.e. **1,192,580 bp** rounded up.
  - 32 of the 4,673 Starships exceed 500 kb; the next largest are 697,939 and 697,938 bp.
  - Whole fungal genomes are tens of Mb in many records, so the single-record rule alone refuses them.
- **Starbase input.** Starbase's export card EXP-01 (decided 2026-10-29) writes one GenBank record per Starship:
  - only a `source` feature;
  - LOCUS = VERSION = the versioned accession (`SSB000001.1`);
  - ORIGIN in lowercase by GenBank convention, which Biopython 1.88 reads back as uppercase.

  Five Starships contain IUPAC ambiguity codes.

## Options (as offered on 2026-10-29; the Decided section above records the answer)

**D1 · Number and position text.**

- **A (recommended):** badge "Step 0", heading "Step 0/5 — Gene Prediction". The five analysis steps keep "Step N/5", and
  `step_position` uses the highest step number instead of `len(STEPS)`.
  - Step 0 is a preparation step that most runs skip.
  - Renumbering five steps for it would undo decision 30's names.
- B: six numbered steps, 1–6. Every heading, badge and docs title is renamed.
- C: no number; a "preparation" stage outside the step list.

**D2 · Execution paths.**

- **A (recommended): opt-in on all three paths**, the CHAMOIS pattern (decision 15):
  - the command `funsuite gene-prediction`;
  - `funsuite bgc-mining --from-gene-prediction`, which reads Step 0's GenBank of the sample and refuses a stale one;
  - Snakemake `gene_prediction.enabled: false` by default;
  - an unchecked web launcher box "Step 0 · Gene Prediction".

  Starship users will submit single sequences through the web.
- B: CLI and Snakemake only (the BGC-MAC pattern).
- C: CLI only.

**D3 · An input that already carries gene models, when Step 0 is asked.** That is a GenBank with `gene`/`mRNA`/`CDS`
features, or a FASTA with a GFF3.

- **A (recommended):** refuse it with a message. Input identities and predicted genes are never mixed (decision 34), and
  nothing is silently dropped.
- B: ignore the input's models and predict. The input file is kept unchanged under `raw/` and the report says so.

**D4 · A ceiling above the configurable limit.**

- **A (recommended):** no hard ceiling. The limit is `TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"]` (1,192,580),
  overridable by `--max-sequence-bp` and `gene_prediction.max_sequence_bp`, and the value used is written in the report. The
  single-record rule already refuses multi-record genomes.
- B: also a fixed ceiling that no option can exceed. The value is set by the user, because none follows from the data.

**D5 · Accepted input formats.**

- **A (recommended):** a GenBank with exactly one record, or a FASTA with exactly one record. The sample sheet's `format`
  gains `fasta` (sequence only), accepted only when Step 0 runs; BGC Mining without Step 0 keeps refusing a FASTA without
  GFF3.
  - A sample folder with more than one candidate sequence file is refused, rather than taking the first file.
- B: GenBank only.

**D6 · Alphabet.**

- **A (recommended):** IUPAC DNA (A, C, G, T, N and the ambiguity codes), case ignored, uppercased before any predictor.
  Vipsania reads lowercase as repeats, and Starbase's case is not masking.
  - Any other character, or a record with no A/C/G/T, is refused.
- B: A/C/G/T/N only; ambiguity codes refused.

## Task

1. `## Decided` is written (2026-10-29). Record the board decision; it also amends decision 30 by adding Step 0.
2. T546 implements D1, D4, D5 and D6. T552 implements D2 (CLI and Snakemake) and D3. T553 implements D2 (web).
