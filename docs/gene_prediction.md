# Step 0 — Gene Prediction: specification

> **Status.** Committed by card T546 from the gene prediction pack's draft of 2026-10-29
> (`docs/remediation/gene_prediction_pack_2026-10-29/gene_prediction_spec_draft.md`). The decisions are the user's answers
> U1–U31 of that day (board decision 65, proposed by the pack and recorded by the orchestrator).
>
> - **§1–§3 describe what exists** (T546, T549): the registry entry, the `funsuite gene-prediction` command and the input guard.
> - **§4.1 describes what exists** (T548): the installation and pre-flight of geneML and Tiberius.
> - **§4.2 describes what exists** (T549, T550): the shape of a predictor runner, the runners of geneML and Tiberius,
>   `funsuite geneml` and `funsuite tiberius`, and the single-predictor strategies `geneml` and `tiberius`.
> - **§7 describes what exists since T547:** the report model, the step status and the data contract.
> - **The rest of §4–§8 is the design of the cards that follow.** Each opens with the cards that build it. Until a card
>   lands, the section states a decision, not a feature.
>
> What a run does today: `funsuite gene-prediction --strategy geneml` or `--strategy tiberius` (or `funsuite geneml`, `funsuite
> tiberius`) checks the input with the guard, runs the predictor on the one sequence and writes its own files, its normalised
> GFF3 and one **candidate** for every transcript it proposed. It keeps no gene yet: the intact-model gate, the locus tags, the GenBank and `gene_prediction.json` are T551's.
> The default strategy `combined` has no runner (T559): `funsuite gene-prediction` checks the input with the guard and then
> stops, saying so. No command writes the report yet: the models, the status rule and the merge into the dataset are built and
> tested on reports made by hand.

## 1. Scope

1. **One small sequence.** Step 0 predicts protein-coding gene models on **one small genomic sequence per input file**,
   typically one Starship exported by Starbase. It never accepts a whole genome or a file holding more than one sequence
   (user, 2026-10-29).
2. **Opt-in on every path.** CLI, Snakemake and web **[T542 D2]**. A run that does not ask for Step 0 is unchanged: BGC Mining
   reads the sample's annotated input as before. Built so far: the CLI command (T546). BGC Mining's hand-off and the
   Snakemake switch come with T552, the web box and stage with T553.
3. **Output.** Step 0 writes an annotated GenBank (with GFF3 and protein FASTA beside it) that becomes BGC Mining's input.
   The identity rule of decision 34 then applies to Step 0's genes, as to any input: locus tag, coordinates, gene model and
   translation.
4. **Intact genes only.** Only intact protein-coding models are written **[T544]**:
   - a complete ORF, or an ORF cut by the end of the sequence;
   - no internal stop codon, no frameshift, introns that pass the gate.

   Pseudogenes and degraded models are out of scope (carried from the user's request of 2026-10-29; confirmed in T544).
5. **Not in Step 0.**
   - Host-genome flanks: there is no host in a single-sequence input.
   - Repeat masking: Starbase sequences carry no masking, and case is not masking.
   - Functional annotation: Step 2 only.
   - Element boundaries: Starbase.
   - BRAKER4/GeneMark: Linux and Singularity only; GeneMark refuses input under 100,000 bp and trains on whole genomes.
6. **Host-genome models** (user, 2026-10-29). Step 0 fetches them from NCBI at run time, RefSeq before GenBank, or reads
   them from a given file. They curate the predictions: they retrieve missed genes and correct wrong predictions. They
   first pass the same gate, because host annotations are sometimes wrong too **[T561 N1, N2]**.
7. **No annotated host.** Each sequence is searched for orthologous genes of closely related species, and the intact
   projections fill empty loci **[T561 N8, N9]**. A Pfam scan of the six-frame translation supports dropped candidates and
   reports domain-only loci **[T561 N10]**.
8. **starfish's gene families** (user, 2026-10-29). starfish stays in Step 1. When Step 0 runs, it also runs starfish's
   gene finder for its six families (YR captains, DUF3723, FRE, MYB, NLR, PLP), and Step 1 then skips starfish. starfish's
   own models are never written; the family loci get the model with the most complete family domain **[T568]**.
9. **Network at run time.** T564 and T566 fetch from NCBI, an exception to the board rule decided by the user on
   2026-10-29. Every fetch is cached and recorded, and a failure is loud. `--offline` disables fetching.

## 2. Input contract and guard (`gene_prediction/input_guard.py`)

| Check | Rule | Message names |
| --- | --- | --- |
| Format | A GenBank file with exactly one record, or a FASTA file with exactly one record **[T542 D5]** | the file and the format read |
| Sequences per file | exactly 1; 0 or ≥2 is refused | the count |
| Files per sample | exactly one candidate sequence file in the sample folder; never the first-file pick of `_search_folder_for_sources` | the files found |
| Length | `1 ≤ length ≤ max_sequence_bp`; default **1,192,580 bp** = ceil(1.5 × 795,053), the largest Starship (SSB002339.1) in Starbase 0.4.0-pre; set by `--max-sequence-bp` / `gene_prediction.max_sequence_bp`; the web runs the default (decision 21) | the length, the limit and the option |
| Alphabet | IUPAC DNA (ACGT, N and the ambiguity codes), case ignored; uppercased before any predictor | the first offending character and position |
| Existing gene models | a GenBank with `gene`, `mRNA` or `CDS` features, or a GFF3 beside the FASTA, is refused when Step 0 is asked **[T542 D3]** | the feature count |
| Host-genome models | fetched from NCBI at run time. The host is found from `--host-assembly`, the sample sheet's `host_assembly` column, `DBLINK Assembly:` or the Starbase structured comment. A `--host-models FILE` override is never found in the sample folder **[T564]** | the host, the route and the failure |

The value of `max_sequence_bp` actually used is recorded in the report. No hard ceiling exists above it **[T542 D4]**.

### 2.1 As built (T546)

`check_single_sequence_input(path, max_sequence_bp) -> GuardResult` is pure: it reads the input and writes nothing.

- **Input.** `path` is a sample folder or one file (`--assembly FILE`).
  - A folder holds exactly one file with a GenBank (`.gbk`, `.gbff`, `.genbank`) or FASTA (`.fasta`, `.fa`, `.fna`)
    extension, directly inside it. None, or two or more, is refused. The first file is never picked.
  - A file is read as GenBank or FASTA by its extension (case ignored). Any other extension is refused.
- **Reading.** Biopython reads the file lazily and counts the records, so a whole genome costs a count, not its memory.
  Only a file with exactly one record is read further.
- **Refusals are data.** `GuardResult.refusals` lists every reason that applies, each a `GuardRefusal` with a `code`, the
  file, the value measured, the limit, the option that changes it (or "no option changes this rule") and the message. The
  rules after the record count are independent, so a file can be refused for several at once.

  | Code | Refused when | Option |
  | --- | --- | --- |
  | `not_found` | the path does not exist | `--assembly FILE` |
  | `no_sequence_file`, `several_sequence_files` | a folder holds none, or more than one | `--assembly FILE` |
  | `unknown_format`, `unreadable` | the extension is neither format, or Biopython cannot read the file | none |
  | `record_count` | the record count is not 1 (the count and the first ids are named) | none |
  | `no_sequence`, `empty_sequence` | a GenBank record with no ORIGIN, or a record of 0 bp | none |
  | `too_long` | the length is over `max_sequence_bp` | `--max-sequence-bp N` |
  | `alphabet` | a character outside IUPAC DNA (the first and its position are named; a protein FASTA is recognised) | none |
  | `no_nucleotide` | the sequence has no A, C, G or T | none |
  | `existing_gene_models` | a GenBank with `gene`, `mRNA` or `CDS` features, or a GFF3 beside the sequence | none |

- **A GFF3 beside the sequence.** For a folder, any `.gff3`/`.gff` file in it. For `--assembly FILE`, a GFF3 in the same
  folder with the same file name stem (`genome.fasta`, `genome.gff3`).
- **Accepted.** The result holds the uppercased sequence, the sha256 of that sequence and of the input file's bytes, the
  record id, the length, the number of N and ambiguity-code bases, the organism fields as
  `consolidation.genome_io.extract_taxonomic_metadata` reads them (a FASTA gives none: nothing is taken from a header) and
  the `max_sequence_bp` that was applied. Its `method` is `funsuite-heuristic:gene-prediction-input-guard`.
- **Where the number lives.** `TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"]` = 1,192,580 = ceil(1.5 × 795,053), with
  its derivation in `defaults.py`. The section is a `FIXED_SECTIONS` entry until T552 adds the config keys
  (`gene_prediction.max_sequence_bp`, `gene_prediction.strategy`); `--max-sequence-bp` already overrides it.

## 3. Names and place in the pipeline **[T542 D1, D2]**

- Ids: `gene_prediction` (config, module, rule, directory) and `gene-prediction` (CLI, web). Display title "Gene Prediction";
  badge "Step 0"; heading "Step 0/5 — Gene Prediction". The five analysis steps keep their numbers and "N/5".
- `pipeline_steps.STEPS` gains `PipelineStep("gene_prediction", "gene-prediction", 0, "Gene Prediction", ())` as its first
  entry, and `step_position` counts to the highest step number (`LAST_STEP_NUMBER`, 5), not to `len(STEPS)`. BGC Mining's
  `after` stays `()`: the edge Step 0 → Step 1 exists only in a run that asks for Step 0 (T552).
  - `ANALYSIS_STEPS` and `ANALYSIS_STEP_IDS` are the five steps every run makes. Code that means "the five" (the web job's
    stage catalogue, the results directories, the job parameters) reads them; `STEPS` and `STEP_IDS` hold all six.
  - The web job has no Step 0 stage until its launcher box exists (T553, which then iterates `STEPS`); the web's own catalogue
    `web/src/utils/steps.ts` therefore still lists the five, and `steps.test.mjs` compares it to `ANALYSIS_STEPS`.
- Command, as built (T546): `funsuite gene-prediction (<sample_dir> | --assembly FILE) --output-dir DIR [--max-sequence-bp N]
  [--strategy NAME] [--cpus N] [--timeout-min M] [--log-dir DIR] [--check-input]`.
  - It runs the guard. A refused input prints each reason on stderr and exits 1.
  - `--check-input` stops after the guard and exits 0 (accepted) or 1 (refused); `--output-dir` is not needed for it.
  - Otherwise it checks the pre-flight of the strategy's predictors and runs the strategy (T549). A strategy with a runner
    (`geneml` and `tiberius`) writes its candidates (§4.2) and exits 0, saying that no gene is kept yet (T551). A strategy
    with no runner (the default `combined`, T559) fails, exit 1, after the guard, naming the cards that build what is missing; nothing
    is predicted and nothing is written but the run log. A predictor that fails fails the step, exit 1, with the tool's reason.
  - Exit 2 is a usage error: neither or both of the sample folder and `--assembly`, no `--output-dir` without `--check-input`,
    or a strategy name that is not one of the strategies.
- Commands, as built (T549, T550): `funsuite geneml` and `funsuite tiberius (<sample_dir> | --assembly FILE) --output-dir DIR
  [--max-sequence-bp N] [--cpus N] [--timeout-min M] [--log-dir DIR]`: the single-predictor strategy of that name without the step
  around it, with the same guard.
- BGC Mining reads Step 0's GenBank only when asked: `funsuite bgc-mining --from-gene-prediction`, Snakemake
  `gene_prediction.enabled: true`, or the web launcher's box (T552, T553). It refuses a Step 0 output whose recorded input
  sha256 differs from the sample's input.

## 4. Predictors, evidence and the default strategy **[T543, T545 decided; T561]**

> **Built so far:** T548 (the geneML and Tiberius environments, assets and pre-flight, §4.1), T549 (the shape of a predictor runner and
> geneML's runner, §4.2), T550 (Tiberius' runner, §4.3) T555 (Vipsania: environment, model, pre-flight and runner, §4.4), T556 (Helixer + HelixerPost, §4.5) and T557 (ANNEVO: licence notice,
> opt-out, environment, pinned files, pre-flight and runner, §4.6). **Not built yet:**
> T562 (OrthoDB partition), T563 (MetaEuk), T558 (miniprot) and T559 (the combination strategies).

| Component | Version (2026-10-29) | Role in `combined` (the default) | Licence |
| --- | --- | --- | --- |
| geneML | 1.3.2 | predictor | GPL-3.0 |
| Tiberius | v2.0.9, model `fungi` | predictor | MIT (weights: licence not stated upstream) |
| ANNEVO | v2.3.2 | predictor; installed by default with the licence notice; `--skip annevo` opts out | ANNEVO Non-Commercial License v1.0 |
| Vipsania | 1.1.0, model `fh1kg88z` | predictor, run last (peak RSS 13.9 GB at `-B 4` in benchmark v1; 3.6 GB at the `-B 1` FunSuite uses, §4.4) | MIT (weights: licence not stated; `docs/third_party_licenses.md` §7.6) |
| Helixer + HelixerPost | v0.3.7 + v0.3.0, model `fungi_v0.3_a_0100` | predictor (low EVM weight; the quickest: ~30 s for 60 kb, 1.6 GB) | GPL-3.0 (model CC-BY-4.0) |
| MetaEuk | 7-bba0d80 | protein search over all evidence; pre-selection for miniprot; EVM protein track; never a lesion caller or a gene source | GPL-3.0 |
| miniprot | 0.18-r281 | protein alignment (permissive): intact evidence, and lesion loci | MIT |
| OrthoDB Pezizomycotina partition | v13.0 (1,425 organisms, 16,547,483 proteins) | evidence | CC-BY-4.0 |
| Swiss-Prot Fungi; MIBiG 5.0rc1 (Ascomycota) | 2026_03; 5.0rc1 (pre-release) | evidence (light set) | CC-BY-4.0; as T491 |
| TSEBRA | v1.1.2.5 | consensus (default if T561 N7 = A); hints from miniprot | no licence file (accepted for now by the user, 2026-10-29) |
| EVidenceModeler | 2.1.0 | consensus (the strategy `combined_evm`, or the default if N7 = B); weights T561 N6 | BSD-3-Clause |
| Pfam-A | 38.2 | six-frame domain scan: support and domain-only loci (T561 N10) | CC0 |
| minimap2 | latest (2.31 on 2026-10-26) | placement on the host assembly (T564) | MIT |
| starfish | 1.1.0 (toolkit: the latest MetaEuk, HMMER and bedtools in Step 0 and Step 1; MetaEuk 6.a5d39d9 only if the chain fails with them, T568 S6) | family loci for six families; captain calls and YR family labels on Step 0's models with Step 1's own search and parser; Step 1 skips it after Step 0 (T568, T569) | AGPL-3.0 |

- **One sequence per process.** Every predictor runs on the single guarded sequence. geneML's data-dependent score threshold
  therefore never couples samples:
  - inputs of 100 kb or more with at least 100 candidate loci and a valley in [0.2, 0.8] use the dynamic threshold;
  - all other inputs use a fixed 0.50.
- **Tiberius reads gzip input.** Its `clamp_seq_len_to_genome` (`tiberius/main.py`, v2.0.9) returns early for `.gz`/`.bgz`
  paths, so the model's default chunk length (100,080 for `fungi`) is used, as in benchmark v1. A log line "clamping
  seq_len" is a failure (T550, §4.2: shown with a run that a plain 50 kb file is clamped and its gzip copy is not).
- **Strategies** are registered in `StrategyFactory` and selected by `gene_prediction.strategy`.
  - The default is `combined`: the five predictors → MetaEuk + miniprot → consensus (TSEBRA or EVM, N7) → host curation →
    rescue → related-species projection → family-domain choice → gate → locus tags → uncurated starfish-family domains.
  - The single-predictor strategies exist for tests and comparison.
  - The tools run one after the other, and Step 0 needs 16 GB of RAM or more.

### 4.1 Installation and pre-flight of geneML and Tiberius (T548)

`funsuite setup` installs both (opt-in governs running, never installing); nothing downloads at run time.

| | geneML 1.3.2 | Tiberius v2.0.9 |
| --- | --- | --- |
| Helper environment | `funsuite-geneml` (`workflow/envs/geneml.yaml`), variable `FUNSUITE_GENEML_ENV` | `funsuite-tiberius` (`workflow/envs/tiberius.yaml`), variable `FUNSUITE_TIBERIUS_ENV` |
| Python / TensorFlow | 3.13.18 / 2.21.0 (conda-forge `cpu_py313*`), keras 3.15.1 | 3.12.16 / 2.19.1 (conda-forge `cpu_py312*`), keras 3.15.1 |
| Installed by the post-deploy script (hash-checked, `--no-deps`) | the wheel `geneml-1.3.2-py3-none-any.whl` (2,684,228 bytes) | the tag's source archive (86,013,179 bytes), bricks2marble 0.1.3, hidten 1.0.0 |
| Weights | `geneml/models/geneML_default.keras`, a file of the wheel (3,146,286 bytes, sha256 `a9d45118…`; identical in 1.3.1 and 1.3.2) | `third_party/tiberius/fungi/` (`FUNSUITE_TIBERIUS_DIR`): `weights.h5` 32,204,736 bytes, sha256 `b8be8c45…`, from `fungi.tar.gz` (29,803,826 bytes, sha256 `4a309a63…`) |
| Platforms | osx-arm64 (built and run), linux-64 (solved); no Intel macOS (no TensorFlow build) | the same |
| Licence | GPL-3.0-only, run only as its own process | code MIT; **the weight file's licence is not stated** (`docs/third_party_licenses.md` §7.5, not sent) |

- **Why TensorFlow 2.19.1 for Tiberius.** The tag declares `tensorflow >= 2.17, < 2.21`; conda-forge builds no 2.20 and 2.19.1 is its newest in
  range. On a 60 kb fragment of NC_007194.1 (14 genes) PyPI's 2.20.0 and conda-forge's 2.19.1 wrote byte-identical GFF3, GTF, protein and coding
  files (macOS arm64, `fungi` model). The documented `pip install .[from_source]` cannot be used on macOS: it pulls Linux-only `nvidia-*-cu12` wheels.
- **No download at run time.** Read at the tag (`tiberius/main.py`): with `--model_cfg`, `resolve_weight_download` looks for
  `<package>/../model_weights/<name>` and, on a miss, downloads `weights_url`. With `--model <directory>` the configuration stays empty, that call is
  skipped, and the directory's `model_config.json` and `weights.h5` are loaded. A run therefore always takes its arguments from
  `gene_prediction.tiberius.tiberius_model_arguments()`: `--model <root>/fungi --seq_len 100080 --no_softmasking` (the configuration's
  `default_seq_len` and `softmasking`, read from the pinned `model_cfg/fungi.yaml`), and never `--model_cfg`. The run is
  `python -I -m tiberius.main --genome <sample>.fa.gz <those arguments> --out ...` (T550). Tested with the network closed (unit) and denied by the
  operating system (integration: `sandbox-exec` on macOS).
- **Pre-flight** (`check_tool_health("geneml")`, `("tiberius")`; `required_tools_for_step("gene_prediction", strategy=…)` lists the predictors of
  a strategy): the helper environment's interpreter and packages at their pinned versions (Tiberius' own version string, 2.0.9, among them), and the
  model files by **size** at run time. `funsuite setup` and `--check-only` also compare the **sha256** (`setup_tools.DEEP_SHA256_CHECKS`). A deleted
  `weights.h5` fails the pre-flight naming `funsuite setup --tools tiberius`. `funsuite bootstrap-tiberius` downloads the weights alone; geneML has
  nothing to download.

### 4.2 The predictor runners and geneML (T549)

**The shape every runner has** (`gene_prediction/runner.py`, `candidates.py`; geneML's runner set it and Tiberius' follows it):

- A predictor runs **as its own process** in its helper environment (never imported), on the guard's uppercased single-record sequence
  (`input/<record id>.fa`, the exact sequence the report's `input.sequence_sha256` names), under a `TimeLimit` (`reporting.run_process`:
  its own process group, closed standard input, the whole group killed past the limit). The environment is the helper's `bin/` first on `PATH`,
  no `PYTHONPATH` or `PYTHONHOME`, and every library thread pool at `--cpus` (decision 17).
- It leaves `raw/<tool>/` (the tool's own files, unchanged, and `console.txt`, its standard output and error), `candidates/<tool>.gff3` (the normalised copy),
  `candidates/<tool>.tsv` (one row per transcript) and `candidates/<tool>.run.json` (the run record). A rerun first removes the earlier run's
  `raw/<tool>/` and `candidates/<tool>.*`, so it holds only its own files.
- **A run that fails in a way the tool or its output explains does not raise.** `run_<tool>(guard, output_dir, *, cpus, limit, required)` returns a
  `PredictorResult` whose run record (the report's `GenePredictorRun`) is `answered` or `failed` with the reason verbatim (the time limit, a non-zero
  exit with the last lines of the console, a log or a GFF3 FunSuite cannot account for). A strategy can therefore record the failure and go on
  (`degraded`) or stop (`failed`, a required predictor). A missing environment is a failed run naming `funsuite setup --tools <tool>`; the pre-flight
  (`ensure_tool_ready`) has already said so before the run.
- **Every transcript is a candidate** (`GeneCandidate`: tool, `method`, transcript and gene ids, 1-based inclusive coordinates, strand, the CDS parts
  with the GFF3 phase the tool wrote, the tool's score and variant where it gives them, its own translation). Nothing is chosen between transcripts or
  tools here: the gate (§5) does.
- **The normalised copy changes the syntax of the tool's GFF3 and nothing it says.** FunSuite reads it with `genome_io.read_gff3_gene_models`, which (as GFF3
  v1.26 and `seqret` do) takes the `CDS` lines that share an `ID` for one CDS. Both predictors give each part of a CDS its own `ID`
  (`GML000001_mRNA1_CDS1`, `g1_t1.CDS.1`): read as written, every exon of a spliced gene would be a protein of its own. The copy gives the `CDS` lines of one
  transcript the `ID` `<transcript>_CDS` and renames an attribute GFF3 does not allow. Its `method` is
  `funsuite-heuristic:gene-prediction-gff3-normalise`, and the run record's `parameters.normalisation` counts what was changed.
- **Provenance.** The candidates' and the run's `method` is `upstream:<tool>@<version>`; the run record holds the version, the commit the tag points
  at, the model's name and its sha256 (read from the file in the environment at run time and compared with the pin), the argv and the parameters that decide
  the output.
- **Three paths.** `funsuite <tool>` (the standalone command), the Snakemake adapter `workflow/scripts/adapters/<tool>.py` (`ToolAdapterFactory`;
  no rule runs it until T552) and the single-predictor strategy `<tool>` (`StrategyFactory.get_gene_prediction_strategy`, which runs
  `funsuite gene-prediction --strategy <tool>`; for tests and comparison, the default is `combined`).
- **Time limits.** `timeouts.gene_prediction` (1440 min) bounds each predictor run of `funsuite gene-prediction`; `timeouts.geneml` and `timeouts.tiberius`
  the standalone `funsuite geneml` and `funsuite tiberius`. They are hang guards (geneML takes about 15 s on 6 kb and on 60 kb here, Tiberius 10 s on 60 kb).

**geneML 1.3.2** (`gene_prediction/geneml.py`, `run_geneml`):

- The command is `geneml <sequence.fa> -o raw/geneml/geneml.gff3 -p raw/geneml/geneml.faa -g raw/geneml/geneml.fna -c <cpus>` and nothing else (flags read
  from `geneml --help` and `geneml/args.py` at 1.3.2): every threshold, the context length and the transcript limit are geneML's defaults, and `-m` is never
  passed, so the model is the one in the wheel (§4.1).
- **The threshold depends on the input, and the run records which one applied** (`parse_geneml_log` reads geneML's own log, `raw/geneml/geneml.log`;
  `geneml/pipeline.py`, `produce_genes.py`). Exactly one of five messages is in a log, or the run fails: a sequence under 100,000 bp uses the fixed 0.50
  (`fixed 0.5 (<100 kb)`); from 100,000 bp the threshold is the valley of the histogram of the transcript scores when there are at least 100 gene loci and a
  valley in [0.20, 0.80] (`dynamic`, with the value and the number of loci), else the fallback 0.50 (`fallback 0.5 (no bimodal scores)`, with the reason:
  `insufficient_gene_loci`, `no_multimodal_distribution` or `no_valley_in_range`). The run record's `parameters` holds `threshold_mode`,
  `threshold_label`, `threshold_value`, `threshold_gene_loci`, `threshold_fallback_reason`, the log message verbatim (`threshold_log_line`), the input
  length, geneML's context length and transcript limit, and the counts (`transcripts`, `genes`). One sequence per process is the only setting in which
  a Starship's genes depend on that Starship alone.
- The counts geneML reports (`Total predicted transcripts`, `Total predicted genes`) must equal what its GFF3 holds, or the run fails.
- **A sequence with no gene is an answer.** geneML exits 0 and writes no GFF3, protein or gene file at all (checked on a poly-A input); the log says 0
  transcripts in 0 genes. The result is `answered` with no candidate. A missing GFF3 beside a log that reports genes is a failure.
- geneML's `TranscriptVariant` attribute (`PRIMARY`, `COMPLEX`, `ALT_FIRST_EXON`, `ALT_LAST_EXON`, `ALT_3_SPLICE_SITE`, `ALT_5_SPLICE_SITE`,
  `INTRON_RETENTION`, up to five transcripts per gene) is the reserved capitalised name that GFF3 does not allow: the copy has `transcript_variant`. The
  candidate keeps it with the transcript score (column 6 of the `mRNA` line) and geneML's own protein.
- **Thread-count invariance** (decision 17), measured on the 60 kb fragment of Af293 chromosome 1 (36 transcripts in 22 genes): `-c 1`, `-c 4`, a rerun
  and `TF_NUM_INTRAOP_THREADS` / `TF_NUM_INTEROP_THREADS` set to 1 or 4 give byte-identical GFF3, protein and gene files. geneML runs a single contig
  in one process whatever `-c` is, and its user time equals its wall time (14.4 s against 14.7 s), so `--cpus` does not speed it up.
- **Validated on real data:** the CDS of each of the 36 candidates, cut from the guarded sequence by code written in the test, translates to the protein
  geneML wrote for it (plus and minus strand, spliced, all phases). The recorded CDS structures of that run are the regression golden
  (`tests/fixtures/gene_prediction/real/`, `tests/test_gene_prediction_regression.py`; it detects a change, it does not measure accuracy).
- The dynamic and fallback messages are read from the source of 1.3.2, not from a run: the unit tests parse them in the format of the real log. No run of
  100 kb or more has been made here.

### 4.3 Tiberius (T550)

`gene_prediction/tiberius.py`, `run_tiberius`; the shape is §4.2's. What is Tiberius' own:

- **The command** is `python -I -m tiberius.main --genome input/<record id>.fa.gz --model <root>/fungi --seq_len 100080 --no_softmasking --out raw/tiberius/tiberius.gff3
  raw/tiberius/tiberius.gtf --protseq raw/tiberius/tiberius.faa --codingseq raw/tiberius/tiberius.cds.fna` in `FUNSUITE_TIBERIUS_ENV` (flags read from `--help` and
  `tiberius/main.py` at v2.0.9). The model arguments are `tiberius_model_arguments()` and never `--model_cfg` (which downloads when it finds no weights, §4.1); the batch
  size is Tiberius' own (16 without a GPU, computed from the GPU memory with one) and is recorded. The process runs with `-I` (no `PYTHON*` variable, no working directory
  on the path) and `TMPDIR` set to `raw/tiberius/tmp`, where Tiberius extracts the gzip genome; the directory is removed after the run.
- **The sequence is given gzip-compressed, and the run fails if Tiberius clamped anyway.** `clamp_seq_len_to_genome` lowers `seq_len` to the longest contig when every contig is
  shorter than it (console: `Longest contig (N nt) is shorter than seq_len (100080); clamping seq_len to M ... (issue #115)`; log: `maximal chunk length: M`, `chunk length (clamped to longest contig):
  M`), and returns before that for a path ending in `.gz` or `.bgz`. 3,958 of the 4,673 Starships are shorter than 100,080 bp. **Measured (2026-10-29, a 50 kb slice of Af293 chromosome 1):** the plain file
  is clamped to 49,986 (console and log say so) and the gzip copy of the same sequence is not (chunk length 100,080); here the two outputs were byte-identical, so the clamp did not change this
  sequence's genes, which is not what the benchmark found for one Starship (1 of 38 transcripts). The written gzip has no timestamp or name in its header: the same bytes every time (its sha256 is in the run record).
  `chunk_length_problems` fails the run on any of three signs: the clamp message in the console, the `clamped` line in the log, or a `maximal chunk length` / `chunk length` in the log that is not the model's
  `default_seq_len` (read from the pinned `model_cfg/fungi.yaml`). The record keeps `chunk_length`, `maximal_chunk_length`, `default_seq_len`, `clamped`, the chunk lengths of the groups
  (`group_chunk_lengths`: `annotate_genome` pads a short sequence to a length of its own, 5,004 for 3,000 bp, which is not the clamp), `batch_size`, `softmasking` and the totals of the log.
- **Threads.** `--cpus` sets `OMP_NUM_THREADS` and the other pools of `defaults.thread_environment` and `TF_NUM_INTRAOP_THREADS` / `TF_NUM_INTEROP_THREADS` (Tiberius has no thread option; TensorFlow
  uses every core otherwise). Measured on a 50 kb slice: 1 thread 12.7 s (user 12.0 s), 4 threads 8.6 s (user 17.1 s), and the GFF3 and protein files are byte-identical for 1 thread, 4 threads and no
  variable at all; the tests repeat it on the 60 kb fragment (a rerun, 1 and 4 CPUs).
- **Zero genes and skipped sequences.** A sequence Tiberius annotated and found no gene in gives a GFF3 with its header only (`##gff-version 3`), empty protein and coding files and exit 0: an answer
  with no candidate. A sequence under its `--min_genome_seqlen` (1000 bp) is skipped with exit 0, no GFF3 and the log line `annotated sequences: 0`: **the run fails** ("Tiberius annotated 0 sequence(s) ...
  so this input was not predicted on"), because nothing was predicted. The totals of the log (`genes after postprocessing`, `annotated sequences`) must equal the GFF3's, or the run fails.
- **Postprocessing is Tiberius' own:** it removes genes with a coding length under 200 bases and genes with an in-frame stop (`check_min_coding_length`, `check_inframe_stop_codons` in `main.py`), before the
  gate sees anything; `genes predicted by Tiberius` and `genes after postprocessing` are both in the run record.
- **Candidates.** One transcript per gene (`g1_t1`), no score (`null`: Tiberius writes `.`), no variant. The protein file names a transcript as `>g1|g1_t1|contig:start-end(strand)`; the candidate's protein is the
  second field's. As for geneML, the CDS lines get one `ID` per transcript in the normalised copy, and the CDS of each candidate translates to Tiberius' own protein (checked on the 14 transcripts of the 60 kb fragment).
- **Validated** on the 6 kb synthetic fixture (a gene-free answer), a poly-A input (an answer with no gene), a 800 bp input (a failure), the 60 kb fragment (14 genes in 10 s) and a 50 kb slice, with the network denied by the
  operating system (`sandbox-exec`), against the recorded CDS structures (`tests/fixtures/gene_prediction/real/tiberius_af293_chr1_frag60k.cds_structures.txt`).

### 4.4 Vipsania (T555)

`gene_prediction/vipsania.py`, `run_vipsania`; the shape is §4.2's. Vipsania (Krieg and Stanke, bioRxiv 2026, doi:10.64898/2026.08.26.747235; MIT code) is an unsupervised
deep-learning gene finder: a recurrent network trained by masked language modelling on raw sequence, decoded by a gene-structure HMM. It is built on bricks2marble, as Tiberius is, so
its GFF3, protein file and log have Tiberius' formats (`bricks2marble_log.py` reads both logs).

- **Installation** (`funsuite setup --tools vipsania`): the helper environment `funsuite-vipsania` (`workflow/envs/vipsania.yaml`, variable `FUNSUITE_VIPSANIA_ENV`: python 3.12.16, conda-forge's TensorFlow 2.19.1
  `cpu_py312*`, keras 3.15.1, numpy 2.5.4, pydantic 2.14.1, wandb 0.30.0) whose `vipsania.post-deploy.sh` installs the wheels of vipsania 1.1.0, bricks2marble 0.1.3 and hidten 1.0.0 hash-checked with
  `--no-deps` (`bricks2marble[tf]` and `hidten[tensorflow]` would pull Linux-only `tensorflow[and-cuda]`; the PyPI `pip install vipsania` therefore cannot be used on macOS), and the two files of the model
  `fh1kg88z` (the clade Fungi of the authors' `versions.json`) in `third_party/vipsania/fh1kg88z/` (`FUNSUITE_VIPSANIA_DIR`): `latest_checkpoint.weights.h5` (100,848,920 bytes, sha256 `c317ee1b...a51c`) and
  `config.json` (8,199 bytes, sha256 `aea10aa2...8b48e6`), pinned by size and sha256 (the authors publish no checksum). Native on osx-arm64 (built and run), solved for linux-64; no Intel macOS (no TensorFlow build).
  `wandb` is installed because Vipsania declares it (its training code logs to Weights & Biases); an annotation run never imports it (`vipsania/train/` only), and the runner sets `WANDB_MODE=disabled` besides.
- **Licence.** The code is MIT; **the weights' licence is not stated** (no licence file in the model folder, nothing in the README or docs). Setup prints the notice; a question to the authors is drafted in
  `docs/third_party_licenses.md` §7.6 and not sent; flagged for decision 13's review.
- **No download at run time.** Read at the tag (`vipsania/hub.py`, `cli/annotate.py`): without `--model_dir` the command looks in `~/.cache/vipsania/models` and downloads the model on a miss; with
  `--model_dir <directory>` it looks only there (`model_id_for(..., download=False)`). Every run therefore passes `--model_dir <root>` (`vipsania_model_arguments()`), and the pre-flight
  (`check_tool_health("vipsania")`) checks the packages at their pinned versions, Vipsania's declared requirements and the model's sizes (a run) and sha256 (`funsuite setup`, `--check-only`).
- **The command** is `python -I -m vipsania annotate fh1kg88z input/<record id>.fa -o raw/vipsania/vipsania.gff3 --model_dir <root> -T 200000 -B 1 --protein raw/vipsania/vipsania.faa --coding
  raw/vipsania/vipsania.cds.fna` (flags read from `--help` and `cli/annotate.py` at v1.1.0), on the guard's uppercase sequence (Vipsania reads lowercase as repeat masking, so the model sees none, as in
  benchmark v1). `--finetune` (training on the input) is not offered. `TMPDIR` is `raw/vipsania/tmp`, removed after the run.
- **The batch size is 1 (`TOOL_DEFAULTS["gene_prediction"]["vipsania"]["batch_size"]`), not benchmark v1's 4.** `-B` is mandatory on a CPU (the automatic batch size reads the free GPU memory).
  `vipsania/annotate.py` (`_evaluate`) keeps one batch shape "even at the end of a sequence" and fills a short batch with copies of its last chunk, so a sequence of up to 200 kb, which is one chunk, is computed four times
  at `-B 4`. **Measured (2026-10-29, 4 CPUs, the 60 kb fragment of Af293 chromosome 1, 18 genes):** `-B 4` took 474 s with a peak resident set of 10.1 GB; `-B 1` 94 s and 3.6 GB (3.4 GiB at the process); the GFF3, protein and
  coding files are byte-identical. A longer sequence is a series of chunks either way, so `-B 1` costs it no time and a quarter of the memory. The identity is shown on one input; a change of the number is a
  change of the Step 0 policy version.
- **The chunk length depends on the input's length, and the run records it.** `bricks2marble.tools.annotate_genome` (the function Tiberius runs through too) puts every sequence of at least a tenth of the
  context `-T` (20,000 bp of 200,000) into a group predicted at the whole context, so the sequence is padded to 200,000 (which is what costs the time); a shorter one is predicted at a chunk of its own length
  rounded to a multiple of 400 (the HMM's parallel factor: 3,200 for 3,000 bp); a longer one is cut into chunks of 200,000 with a reprediction of the boundaries. The chunk lengths of the groups are in the log
  and the run record (`group_chunk_lengths`), and the run **fails** if the log's maximal chunk length is not the context asked for or a group's chunk is longer than it (`context_problems`). The network reads a
  whole chunk, so a sequence's genes can depend on what else is in the chunk or the group: Step 0 gives it one sequence (the guard), and the integration test compares the fragment alone with the same record
  next to a second one in a two-record file (made by the test, never by the guard).
- **Threads.** `--cpus` sets `OMP_NUM_THREADS` and the other pools of `defaults.thread_environment` and `TF_NUM_INTRAOP_THREADS` / `TF_NUM_INTEROP_THREADS` (Vipsania has no thread option; its `-p` is the HMM's
  parallel factor, not a CPU count). The outputs are byte-identical for 1 and 4 CPUs and for a rerun (integration tests).
- **Zero genes and skipped sequences.** A sequence Vipsania annotated and found no gene in gives a GFF3 with its header only, empty protein and coding files and exit 0: an answer with no candidate. A sequence
  under its minimum size (1,000 bp) is skipped with exit 0, no GFF3 and the log line `annotated sequences: 0`: **the run fails**, because nothing was predicted. The totals of the log (`genes after
  postprocessing`, `annotated sequences`) must equal the GFF3's, or the run fails.
- **Postprocessing is Vipsania's own:** it removes genes with a coding length under 9 bases and genes with an in-frame stop (`check_min_coding_length`, `check_inframe_stop_codons` in `vipsania/annotate.py`),
  before the gate sees anything; `genes predicted` and `genes after postprocessing` are both in the run record.
- **Candidates.** One transcript per gene (`g1_t1`), no score, no variant; the protein file names a transcript `>g1|g1_t1|contig:start-end(strand)`. As for the others, the CDS lines get one `ID` per transcript
  in the normalised copy, and the CDS of each of the 18 candidates of the fragment translates to Vipsania's own protein (checked by code written in the test).
- **Resources.** The slowest predictor (2,777 CPU-s/Mb in benchmark v1): about 90 s for a sequence of 20 to 200 kb at 4 CPUs here, with a peak of 3.6 GB at `-B 1`. `timeouts.vipsania` (1440 min) bounds the
  standalone command and `timeouts.gene_prediction` each predictor run of the step.
- **Validated** on the 6 kb synthetic fixture (denied the network by the operating system, `sandbox-exec`), a poly-A input, an 800 bp input (a failure) and the 60 kb fragment (18 genes), against the recorded CDS
  structures (`tests/fixtures/gene_prediction/real/vipsania_af293_chr1_frag60k.cds_structures.txt`).

### 4.5 Helixer + HelixerPost (T556)

`gene_prediction/helixer.py`, `run_helixer`; the shape is §4.2's. Helixer (Holst et al., *Nature Methods* 2025, doi:10.1038/s41592-025-02939-1) predicts base-wise class
probabilities with a CNN-BiLSTM network; HelixerPost, a Rust program, turns them into gene models with a hidden Markov model. Both are GPL-3.0 and run only as their own processes.

- **Installation** (`funsuite setup --tools helixer`): the helper environment `funsuite-helixer` (`workflow/envs/helixer.yaml`, variable `FUNSUITE_HELIXER_ENV`): conda-forge python 3.10.14,
  TensorFlow 2.15.0 `cpu_py310*`, keras 2.15.0, **HDF5 1.12.1 and h5py 3.6.0**, numpy 1.26.4, rust 1.99.1, coreutils 9.12 and git 2.45.1. `helixer.post-deploy.sh` then installs, hash-checked and
  without dependency resolution, tensorflow-addons 0.23.0 (the wheel), keras-layer-normalization 0.16.0 and SQLAlchemy 1.3.22 (the sdists; the latter without its C extension) and the GitHub archives of
  dustdas v0.2, GeenuFF v0.3.2 and Helixer v0.3.7; and builds HelixerPost v0.3.0 from its checked archive (546,712 bytes) with `cargo build --release --locked`.
  The model `fungi_v0.3_a_0100` (Zenodo 10836346, CC-BY-4.0; 25,089,032 bytes, sha256 `8771f071...2cf`) goes to `third_party/helixer/fungi/` (`FUNSUITE_HELIXER_DIR`). Native on osx-arm64
  (built and run), solved for linux-64; no Intel macOS (no TensorFlow build).
- **Why HDF5 1.12.1.** HelixerPost reads Helixer's HDF5 files through the Rust crate `hdf5` 0.8.1, whose `hdf5-sys` 0.8.1 accepts HDF5 1.8.5-1.8.21, 1.10.0-1.10.8 and 1.12.0-1.12.1 and rejects 1.14.x
  and 2.x. The environment therefore pins HDF5 1.12.1, and h5py 3.6.0 with it (the newest h5py conda-forge builds against 1.12.1; Helixer's `requirements.3.10.txt` has 3.10.0, which needs 1.14), and
  conda-forge's TensorFlow 2.15.0 accepts it (tensorflow-base 2.15 requires `h5py` without a version). The binary links `libhdf5.200.dylib` through an rpath to the environment's `lib/`
  (`RUSTFLAGS`), and `$CONDA_PREFIX/share/funsuite/helixer_post_build.txt` records the rustc, cargo, HDF5 and lock used. **HelixerPost's archive has no `Cargo.lock`**: `workflow/envs/helixer_post.Cargo.lock`
  (sha256 `f4dcd71a...`, 43 crates, written by `cargo generate-lockfile` on 2026-10-30) is pinned beside the script, and cargo checks every crate it downloads at setup against its checksums.
  `HTSeq`, which Helixer declares, is imported only by `helixer/evaluation/rnaseq.py` and has no cp310 wheel for macOS arm64: it is not installed, `pip check` may name it and nothing else
  (`UNUSED_REQUIREMENTS`), and the pre-flight leaves it out of the unmet requirements.
- **No download at run time.** Read at the tag (`Helixer.py`, `helixer/core/data.py`): with `--lineage` Helixer fetches the model list from GitHub and downloads models into
  `~/.local/share/Helixer`; with `--model-filepath` it does neither (and needs `--subsequence-length`). Every run passes `--model-filepath <root>/fungi/fungi_v0.3_a_0100.h5 --subsequence-length 21384`
  (`helixer_model_arguments()`). The pre-flight (`check_tool_health("helixer")`) checks the packages at their pinned versions, Helixer's declared requirements, the HDF5 version, the four programs
  `Helixer.py` needs in the environment's `bin/` (`helixer_post_bin` must print its usage and exit 1) and the model's size (a run) and sha256 (`funsuite setup`, `--check-only`).
- **`md5sum` and `git`.** `Helixer.py` runs `md5sum <model>` (HelixerModel.py) and `git` by name. macOS has no `md5sum`, and without it the run died after the data conversion with
  `FileNotFoundError: 'md5sum'` (found in the first real run); the environment carries coreutils and git, and the runner's `PATH` starts with its `bin/`.
- **The command** is `python -I <env>/bin/Helixer.py --model-filepath ... --subsequence-length 21384 --batch-size 32 --window-size 100 --edge-threshold 0.1 --peak-threshold 0.8 --min-coding-length 60
  --no-multiprocess --species <name> --fasta-path input/<id>.fa --gff-output-path raw/helixer/helixer.gff3 --temporary-dir raw/helixer/tmp`, the numbers being `TOOL_DEFAULTS["gene_prediction"]["helixer"]`
  (Helixer's own defaults, stated). The run compares the configuration `Helixer.py` prints at its start with these (`config_problems`) and fails on a difference. `--no-multiprocess` keeps the numerification
  (a process pool only for a sequence of 1 Mb or more) independent of the host's core count. A sequence is predicted as chunks of 21,384 bp (a multiple of the model's timestep width, 9) with an overlap of
  half a chunk whose core is three quarters of it.
- **`Helixer.py` exits 0 when HelixerPost fails** (it prints "An error occurred during post processing. Exiting." and returns normally). The run is accepted only when the console holds
  `Helixer successfully finished the annotation` and the GFF3 exists; otherwise it fails with the console's last lines and the error line. (Tested against a stand-in that does exactly that.)
- **`--species` is a label.** It names the temporary files, the `##species` header line and prefixes the gene ids (`<species>_<sequence>_000001`). The run passes the input's organism (letters, digits,
  `.`, `_`, `-`; at most 60 characters) or `unknown`. **Measured (2026-10-30, the 60 kb fragment):** with the label `Aspergillus_fumigatus` against `unknown` the ids differ and the gene, mRNA and CDS
  coordinates, strands and phases are identical.
- **Threads.** `--cpus` sets `OMP_NUM_THREADS` and the other pools of `defaults.thread_environment` and `TF_NUM_INTRAOP_THREADS` / `TF_NUM_INTEROP_THREADS` (Helixer has no thread option). The GFF3 and the
  candidates table are byte-identical for 1 and 4 CPUs and for a rerun (integration test). No GPU is used (decision T543 D4).
- **Candidates.** One transcript per gene, no score, no protein file (the gate derives its own translation), and UTR lines the reader ignores. Helixer's CDS lines each have an `ID`; the normalised copy
  gives a transcript's lines one (§4.2). Helixer predicts genes that start or end at the sequence's edge or lack a start or a stop codon (the first gene of the fragment starts at position 1 with a one-base CDS):
  whether a model is intact is the gate's question.
- **Resources.** About 30 s and 1.6 GB (peak resident set) for the 60 kb fragment at 4 CPUs, the quickest predictor of Step 0. `timeouts.helixer` (1440 min) bounds the standalone command.
- **Validated** on the 6 kb synthetic fixture (denied the network by the operating system, `sandbox-exec`), a poly-A input (an answer with no gene), an 800 bp input (an answer with no gene) and the 60 kb fragment
  (27 genes in 27 transcripts), against the recorded CDS structures (`tests/fixtures/gene_prediction/real/helixer_af293_chr1_frag60k.cds_structures.txt`).

### 4.6 ANNEVO (T557): the licence notice, the opt-out and the runner

`gene_prediction/annevo.py`, `run_annevo`; the shape is §4.2's. ANNEVO (Zhang, Xu, Wang et al., *Nature Methods* 23:740-748, 2026, doi:10.1038/s41592-026-03036-7; tag `v2.3.2` = commit
`37bdd9aa62ddf24fa55941fb827061f7ed49ce53`) predicts base-wise class probabilities with a deep network and decodes them with a hidden Markov model; the lineage is `Fungi`.

- **The licence, and what the user decided.** ANNEVO is under the **ANNEVO Non-Commercial License v1.0** (the `LICENSE` of the tag, sha256 `7be49b84...d456`): "Permission is hereby granted, free of
  charge, to academic institutions and non-profit organizations to use, copy, and modify this software ... for non-commercial research purposes"; it "may not be used for any commercial purpose, including
  but not limited to use in a commercial product, service, or for-profit research, without prior written permission", and commercial entities "must obtain a separate commercial license". It is not
  open source (the README says so). Board decision 65 (U8, U18; the user, 2026-10-29): **installed by default, as KOfam is** (board decision 61), with a printed notice and an opt-out.
  - `funsuite setup` (and `funsuite bootstrap-annevo`) **prints the licence's grant and limit, quoted, before it downloads anything** (`print_licence_notice`, the first lines of `bootstrap_annevo`),
    with the sentence `funsuite setup --skip annevo`. FunSuite never redistributes ANNEVO: the files are downloaded from upstream at the pinned commit.
  - **`funsuite setup --skip annevo` opts out.** Nothing is installed (no environment, no download) and the choice is recorded in `third_party/annevo/funsuite_annevo_opted_out.json`
    (`FUNSUITE_ANNEVO_DIR`; `recorded_by`, `opt_back_in`, the time). A plain `funsuite setup` afterwards stays opted out and says so; **`funsuite setup --tools annevo` opts back in** (and installs).
    `--skip` cannot be combined with `--check-only` (an audit records nothing), may not name a tool that has no opt-out, and contradicts `--tools annevo`. A tool with the record is state `opted_out`
    in the setup report and the audit (neither fails), whatever files are on disk.
  - **Effect on the steps.** `strategy_tools("combined")` and `required_tools_for_step("gene_prediction", strategy="combined")` leave ANNEVO out while the record exists, so `combined` runs its other
    predictors and its report says `opted_out` for ANNEVO (a member opted out at setup is not a failure: §7, T547; the combination itself is T559). The single-predictor strategy `annevo` and
    `funsuite annevo` **refuse to run**: the pre-flight fails with "ANNEVO is opted out ... check that your use is within its licence ... `funsuite setup --tools annevo`", and a runner that is called
    anyway returns a failed run with the same text and starts nothing.
- **Installation** (`funsuite setup --tools annevo`). ANNEVO is not a package. Its files are fetched one by one from
  `raw.githubusercontent.com/xjtu-omics/ANNEVO/<commit>/<path>` into `third_party/annevo` (`FUNSUITE_ANNEVO_DIR`): the 11 code files the entry point imports (~105 kB), the `LICENSE` and
  `saved_model/ANNEVO_Fungi.pt` (58,562,884 bytes, sha256 `bb0fa9fe...0262`), each pinned by size and sha256 in `ANNEVO_FILES` (13 files, 58.7 MB; the repository's five other models are not fetched,
  which keeps the download at 59 MB instead of the clone's 333 MB), with `funsuite_annevo_manifest.json`. Every pin was compared on 2026-10-30 with the tag's archive. A download that is not the pinned file
  installs nothing and the error says which pin to review. The helper environment `funsuite-annevo` (`workflow/envs/annevo.yaml`, `FUNSUITE_ANNEVO_ENV`, no post-deploy script): python 3.10.22,
  conda-forge's **CPU** pytorch 2.1.0 (`cpu_generic_py310*`; Step 0 is CPU only, T543 D4), numpy 1.26.4, h5py 3.14.0, pandas 2.3.3, tqdm 4.67.1, numba 0.65.1, biopython 1.88, bcbio-gff 0.7.1,
  torchmetrics 0.8.2, bx-python 0.15.1 and pydeprecate 0.3.2 (78 packages; `pip check` is clean). `ANNEVO.yml` of the tag is a linux-64 CUDA 12.1 spec that cannot be created on macOS; the
  README's manual recipe (python 3.10, pytorch 2.1.0, bcbio-gff 0.7.1, h5py 3.14, torchmetrics 0.8.2, pandas 2.3.3, numpy 1.26.4, tqdm 4.67.1, numba 0.65.1) is what the spec pins, plus biopython and
  bx-python (imported by `src/`), and pydeprecate, which torchmetrics 0.8.2 declares and its conda package does not require.
  **Platforms measured (2026-10-30):** the environment solves and runs on **osx-arm64 natively**, and also as an osx-64 environment under Rosetta 2 (`CONDA_SUBDIR=osx-64`), where it is 4.5 times slower on
  the 60 kb fragment (95.9 s against 21.2 s at 4 CPUs) and **produces a byte-identical GFF3 and candidates table**; `funsuite setup` builds the native one. linux-64 is solved only (not run).
- **The pre-flight** (`check_tool_health("annevo")`): opted out fails with the message above; otherwise the 13 files at their pinned sizes (a run) and sha256 (`funsuite setup`, `--check-only`), the
  environment's packages importable and at their pinned versions, and their declared requirements met. A miss names `funsuite setup --tools annevo`. No model is loaded.
- **The command** is `python -I <root>/annotation.py -g input/<id>.fa -m <root>/saved_model/ANNEVO_Fungi.pt -l Fungi -o raw/annevo/annevo.gff3 -t <cpus> --num_workers <n> --tmp_path raw/annevo/tmp
  --batch_size 32 --min_intron_length 20 --min_prot_length 100 -s 100` (the flags are those of `annotation.py` at the tag; the numbers are `TOOL_DEFAULTS["gene_prediction"]["annevo"]`, ANNEVO's
  defaults, stated so that a run records them; `--overlap_pred` is left off, as ANNEVO's default is). `annotation.py` starts `prediction.py` and `decoding.py` with the same interpreter, so a run
  is the environment's interpreter, three processes deep. `-t` is the number of decoding processes and `--num_workers` the prediction's data-loading workers (`min(cpus, 4)`; **at least one**:
  `--num_workers 0` is a ValueError, because the data loader sets `persistent_workers`).
- **`TMPDIR` is a short path, not the run directory.** With workers PyTorch starts `torch_shm_manager`, whose Unix socket is `$TMPDIR/torch-shm-dir-XXXXXX/manager.sock`; macOS limits a socket path
  to 104 bytes, and the first real run (TMPDIR in a scratch run directory) died with `RuntimeError: no response from torch_shm_manager`. `short_temp_directory()` is the system's temporary directory
  when the socket path fits, else `/tmp`; ANNEVO's intermediate file (`model_prediction.h5`) goes to `raw/annevo/tmp` and the runner removes that directory. An integration test runs the real tool
  from a run directory of more than 100 characters.
- **The GFF3 is not valid as written.** ANNEVO's file starts with `#` comment lines (the version, the citation, one block per gene) and has **no `##gff-version 3` line**; the normalised copy puts
  that directive first and changes nothing else, then gives the CDS lines of a transcript one `ID` (§4.2). ANNEVO's own file stays unchanged in `raw/annevo/`. Its CDS lines each carry an `ID`
  already (`<transcript>.CDS.<n>`); the exons are separate lines, which FunSuite's reader ignores.
- **Two versions are recorded.** The tag is `v2.3.2`; the code writes `ANNEVO (v2.3.1)` in its GFF3 header (`src/gene_decoding.py` was not changed for the release). The run record holds the tag
  (`version` `2.3.2`, `commit`, `parameters.tag`) and, in `parameters.self_reported_version`, what the file says; a header that names yet another version, or none, fails the run, because then
  the code that ran is not the pinned one.
- **Candidates.** One transcript per gene (`<sequence>-g1.t1`); the gene line's score (the mean probability of the CDS bases) is the candidate's score; no protein file (the gate derives its own
  translation). A sequence with no gene is an answer (a GFF3 with its header only); a run whose GFF3 is missing fails.
- **Threads and determinism (decision 17).** `--cpus` sets the decoding processes and the data-loading workers, and `OMP_NUM_THREADS`, `MKL_NUM_THREADS` and `NUMBA_NUM_THREADS`. **Measured
  (2026-10-30, the 60 kb fragment):** the raw GFF3, the normalised copy and the candidates table are byte-identical for 1 and 4 CPUs and for a rerun, and the genes of a record are unchanged next to
  another record (a second record added to the file, which ANNEVO accepts although Step 0's guard does not).
- **No network.** ANNEVO reads local files only; the integration test runs it under `sandbox-exec` with IP traffic denied (Unix sockets stay: `torch_shm_manager` needs one, and `(deny network*)` stops
  the run for that reason).
- **Resources.** About 21 s and 0.9 GB (peak resident set) for the 60 kb fragment at 4 CPUs on osx-arm64 (14 s of it the network's prediction, 3 s the decoding); `timeouts.annevo` (1440 min) bounds the
  standalone command.
- **Validated** on the 6 kb synthetic fixture (denied the network by the operating system), a poly-A input and an 800 bp input (answers with no gene), a deep run directory and the 60 kb fragment (16
  genes in 16 transcripts), against the recorded CDS structures (`tests/fixtures/gene_prediction/real/annevo_af293_chr1_frag60k.cds_structures.txt`) and the header the real tool wrote
  (`annevo_real_60kb_head.txt`).

## 5. Intact-model gate (`gene_prediction/gate.py`, pure) **[T544]**

> **Not built yet.** T551.

Every rule is a `TOOL_DEFAULTS["gene_prediction"]["gate"]` value, and the defaults are the recommended options:

1. Standard genetic code (`transl_table` 1).
2. No internal stop codon, and no miniprot `Frameshift`/`StopCodon` in an evidence-derived model.
3. A complete model starts with ATG, ends with a stop codon, and has a CDS length divisible by 3. A model is partial only
   where its ORF runs off the sequence end: GenBank `<`/`>`, `/codon_start`, GFF3 `partial`, `start_range`/`end_range`.
4. Every CDS intron is at least **20 nt** (the 0.5% quantile of 3,521 truth introns), with an accepted splice class:
   GT–AG, GC–AG or AT–AC.
5. One representative transcript per gene, and no same-strand CDS overlap between genes.
6. IUPAC codons translate to `X`, flagged `ambiguous_residues`.
7. Lesion signals:
   - an intact-looking model under a consensus of lesion-flagged alignments is kept and flagged
     `possible_truncation_at_lesion`;
   - lesion loci without an intact model are listed as `deferred_lesion_loci` in the report, never as features.
8. Every rejected candidate goes to `rejected_models.tsv` with its reason.

## 5a. Host-model curation and rescue (`gene_prediction/curation.py`, `rescue.py`, pure) **[T561 N2, N3]**

> **Not built yet.** T559 (rescue), T564 (host models from NCBI), T565 (curation), T566 (related-species projection), T567 (Pfam on the DNA),
> T569 and T570 (starfish families and uncurated domains).

1. **Host models pass the gate** (§5). A failure is a `host_model_defect`, never adopted. Lift artefacts (`lift_indel`) are
   kept apart from host annotation errors.
2. **Retrieval:** an intact host model where the consensus has none is adopted (`host_recovered`).
3. **Correction:** an intact host model replaces an overlapping, differently structured prediction (`host_corrected`),
   unless more intact miniprot alignments match the prediction's intron chain exactly. The prediction then stays, as
   `host_model_conflict`.
4. **Source order:** RefSeq > GenBank > `user_supplied`.
5. **Rescue** (N3, relaxed): in loci that are still empty, a model from one predictor that overlaps no other prediction
   is kept (`single_source`). Among overlapping candidates, 2 agreeing predictors or intact protein support win, then the
   tie rules. The losers go to `unsupported_candidates.tsv`.
6. **Related-species projection** (N8, N9): an intact projected model in a locus that is still empty is adopted
   (`homology_projected`), from the closest relative first.
7. **Family loci** (T568 S3, S4; T570): at a starfish family hit or a Pfam domain locus, the gate-passing candidate with
   the most complete family domain is kept (within 0.05 of the best, then the shared structure, then predictors first).
   Repaired projections (miniprot of the family references, extended to ATG and stop) are candidates too. No gene is made
   from a domain hit (T568 S4).
8. **Uncurated family domains** (T568 S7 and the user's additions): hits of a starfish family (its Pfam 38.2 entries,
   DUF3723_N included; for YR, DUF3435 and starfish's own YR calls) are merged per strand into loci. A locus that no kept
   model overlaps is registered at its location, tagged `uncurated`, never as a gene. At a YR locus the feature carries
   the captain family from Step 1's starfish search and parser (T569). Pseudogenes are not identified. Other Pfam domain
   loci are only reported.

## 6. Outputs (`results/<sample>/gene_prediction/`)

> **Not built yet.** T551 (GenBank, GFF3, proteins, rejections), T564–T570 (host-model, domain and family tables). The report
> (`gene_prediction.json`) has its model since T547 (§7). Built by T549: `input/`, `raw/geneml/` and `candidates/` (§4.2).

| File | Content |
| --- | --- |
| `<sample>.gbk` | the input record plus one `gene`, one `mRNA` and one `CDS` per kept gene. Qualifiers: `/locus_tag` **[T544 D9]**, `/codon_start`, `/transl_table=1`, `/translation` (derived exactly as `Bio.SeqFeature.translate`, data dictionary §12), `/inference` (dropped by Step 1's identity cut, as designed) |
| `<sample>.gff3` | the same models. The `CDS` lines of one protein share one `ID` (T409); `Name` is never written on `mRNA` or `CDS` lines (T402) |
| `<sample>.faa` | the proteins with FunSuite's sequence key (sha256 of the normalised translation, `bgc_annotate.md` §1.5) |
| `gene_prediction.json` | the report (§7) |
| `rejected_models.tsv` | the gate's rejections |
| `host_model_defects.tsv`, `host_model_conflicts.tsv` | host models that failed the gate, and conflicts kept as predictions (for feedback to Starbase) |
| `unsupported_candidates.tsv` | candidates not annotated (rescue losers) |
| `domain_loci.tsv`, `domain_loci.gff3` | Pfam domain loci, with a mobile-element class |
| `family_loci.tsv` | starfish and Pfam family loci: candidates, coverage, the choice and its reason; the uncurated domains registered |
| `raw/<tool>/` | each predictor's own files, unchanged, and `console.txt` (its standard output and error) (T549) |
| `input/<record id>.fa` | the guard's uppercased sequence that the predictors read (T549) |
| `candidates/<tool>.gff3`, `.tsv`, `.run.json` | the normalised copy of the tool's GFF3, one row per transcript it proposed, and its run record (T549, §4.2) |

## 7. Report, status and provenance

> **As built (T547).** The models, the status rule, the end-of-step line and the merge into the dataset. No command writes the
> report yet: T551 (outputs) is the first producer, and every later card adds its part (T562 `evidence`, T564 `host_models`,
> T565 `curation`). The test reports are built by hand (`tests/gene_prediction_testkit.py`).

- **Report** (`GenePredictionReport`, `consolidation/models.py` → `web/src/types/bgc.ts` → `docs/data_dictionary.md` §14), written
  to `gene_prediction/gene_prediction.json` (`step_reports.GENE_PREDICTION_REPORT`):
  - `input`: the path, sha256 of the file and of the sequence, format, record id, length and the organism fields as read
    (`gene_prediction.input_block(guard)` builds it from an accepted guard result);
  - `max_sequence_bp_used`, `strategy`, `policy_version`;
  - `strategy_members`: each tool of the strategy with whether setup installed it, whether it ran and whether the user opted out
    of it at setup;
  - `predictors`: for each tool asked, a `GenePredictorRun`: its role, state (`answered`, `failed`, `not_requested`) with the
    recorded reasons, `required`, `method`, version, commit, model name and sha256, argv, the parameters that decide its output
    (geneML's threshold mode and value, Tiberius' chunk length), the models it proposed and its raw directory;
  - `genes`: the intact models kept (locus tag, 1-based coordinates, strand, CDS segments, `codon_start`, `partial_5`,
    `partial_3`, the protein's sequence key, the tools that proposed it, its support and its flags);
  - `rejected`, `deferred_lesion_loci`, `unsupported_candidates`, `evidence`, `host_models`, `curation`;
  - `flags` and `step_status`.

  Step 0 writes no functional note: every model has `extra="forbid"`. The model checks what it can without a tool: the input is
  within the limit, locus tags are unique, every gene lies within the input and its segments span it, the members and their run
  records agree, and the flag and the level agree with the genes.
- **Status** (§5.1 of `pipeline_five_steps.md`; `step_status.gene_prediction_status`, the one rule `level_for_tools`; the unit is
  one run of a tool):
  - `failed` when a tool the strategy marks `required` failed (the one predictor of a single-predictor strategy; the consensus
    of a combining one), when every predictor failed, or when no predictor was asked to run (every one opted out: the
    entry `predictors` says so);
  - `degraded` when a strategy member failed and the strategy still ran. A member opted out at setup is `not_requested` with
    the reason "opted out at setup; it is not part of this run", not a failure;
  - `complete` otherwise.

  Only a `predictor` counts as the step having made something; the other roles (protein evidence, consensus, host curation,
  projection, domain scan, family finder) are supporting. Zero kept genes is a result, flagged `no_gene_predicted` and
  said in the sentence (`gene_prediction.finalize_report` closes a report: it sets the level and the flag). The end-of-step
  line is `✓ Step 0/5 complete — Gene Prediction: Every asked tool answered every eligible item (geneML, Tiberius). 4 intact gene
  model(s) kept.`; a degraded step prints `⚠ Step 0/5 degraded — Gene Prediction: Tiberius failed (...)`. Exit codes follow the
  other steps: a degraded step exits 0.
- **In the dataset.** The server's merge (`merge_step_reports`) reads `gene_prediction/gene_prediction.json` when the sample has
  one, validates it whole and puts a summary (`GenePredictionSummary`: strategy, policy version, limit, input record, gene count,
  the tools with their versions, flags, level) in `metadata.gene_prediction` and the level in `metadata.step_status.gene_prediction`.
  A tree with no Step 0 report merges unchanged. The web reads neither until its Step 0 box and stage exist (T553).
- **Directories.** `gene_prediction/` is in `step_reports.REPORT_DIRECTORIES` and in `base.NON_MINING_RESULT_DIRS`: BGC Mining's
  scan for the mining tools' outputs skips it, so the predictors' own files (geneML's GFF3 among them) are never read as a mining
  tool's.
- **Determinism.** Two runs give identical outputs, and so do 1 and N threads (decision 17). Metal GPU runs are allowed only
  after an identity test against CPU runs **[T543 D4]**.

## 8. Evaluation

> **Not built yet.** T554 (regression fixtures; no accuracy benchmark).

This pack has no accuracy benchmark: the user removed benchmark v2 on 2026-10-29. T554's fixtures detect changes in the
output; they do not measure accuracy. Where host models are given, truth set v3 (itself made of host models) can no longer
score the curated output.
