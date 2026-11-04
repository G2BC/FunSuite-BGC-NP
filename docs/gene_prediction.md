# Step 0 — Gene Prediction: specification

> **Status.** Committed by card T546 from the gene prediction pack's draft of 2026-10-29
> (`docs/remediation/gene_prediction_pack_2026-10-29/gene_prediction_spec_draft.md`). The decisions are the user's answers
> U1–U31 of that day (board decision 65, proposed by the pack and recorded by the orchestrator).
>
> - **§1–§3 describe what exists** (T546, T549, T551, T552): the registry entry, the `funsuite gene-prediction` command, the input guard and, since
>   T552, the hand-off to BGC Mining (§3.1) with the Snakemake rule and its config keys.
> - **§4.1 describes what exists** (T548): the installation and pre-flight of geneML and Tiberius.
> - **§4.2 describes what exists** (T549, T550): the shape of a predictor runner, the runners of geneML and Tiberius,
>   `funsuite geneml` and `funsuite tiberius`, and the single-predictor strategies `geneml` and `tiberius`.
> - **§4.6, §4.7 and §4.8 describe what exists** (T555, T556, T557): the runners of Vipsania, Helixer + HelixerPost and ANNEVO, `funsuite vipsania`, `funsuite helixer` and
>   `funsuite annevo`, and their single-predictor strategies; ANNEVO's licence notice and `funsuite setup --skip annevo` (§4.8).
> - **§4.10 describes what exists** (T569; always on and the Starship components T628): starfish's six gene families in every Step 0 run (`--starfish` is accepted and does nothing), the captain calls on Step 0's own genes with
>   Step 1's search and parser, the toolkit of both steps at the latest MetaEuk, HMMER and bedtools, and BGC Mining's skip of starfish after Step 0. **Not built (T559, T570):** the
>   combination that calls the family finder by default, and the family-domain choice and the uncurated family domains.
> - **§4.4 describes what exists** (T562): the OrthoDB v13.0 Pezizomycotina partition, the light set and the MetaEuk target database, built by
>   `funsuite setup` and only read by a run.
> - **§4.5 describes what exists** (T563): MetaEuk's search of that evidence, the OrthoDB proteins miniprot aligns, every hit and the EVM protein-alignment track.
> - **§4.9 describes what exists** (T558): miniprot's alignment of the light set and of the OrthoDB proteins MetaEuk selected, the intact and lesion-flagged alignments and the lesion calls the gate reads.
> - **§5 and §6 describe what exists since T551:** the intact-model gate, the locus tags and the files BGC Mining reads.
> - **§5a items 1-4 describe what exists since T564** (the "As built (T564)" part): the host-genome models fetched from NCBI at run time, placed, lifted and judged by the gate. The curation (T565, *As built (T565)*), the rescue (T559) and the related-species projection (T566, *As built (T566)*) of §5a exist since their cards.
> - **§7 describes what exists since T547:** the report model, the step status and the data contract; T551 is its first producer.
> - **The rest of §4–§8 is the design of the cards that follow.** Each opens with the cards that build it. Until a card
>   lands, the section states a decision, not a feature.
>
> What a run does today: `funsuite gene-prediction --strategy geneml|tiberius|vipsania|helixer|annevo` checks the input with the guard, runs the
> predictor on the one sequence, gates the candidates it proposed (§5: one intact representative transcript per gene), gives the kept models their
> locus tags and writes `<sample>.gbk`, `<sample>.gff3`, `<sample>.faa`, `rejected_models.tsv` and `gene_prediction.json` (§6), beside the
> predictor's own files and candidates. `funsuite geneml`, `funsuite tiberius`, `funsuite vipsania`, `funsuite helixer` and `funsuite annevo` are the predictor alone: they stop at the candidates. `funsuite metaeuk`
> searches the one sequence against the protein evidence (§4.5) and writes the OrthoDB proteins miniprot aligns and the EVM track; it keeps no gene. `funsuite miniprot` (T558, §4.9)
> aligns that evidence to the sequence and writes the alignments with their classes, the lesion calls, a second EVM track and the complete intact models as candidates; it keeps no gene either.
> `funsuite host-models` (T564) finds the host assembly of the sequence at NCBI, places the sequence on it, lifts the host models and judges them (§5a); `funsuite gene-prediction --use-host-models` records the result in the report.
> The default strategy `combined` (T559, §4.11) runs the five predictors, MetaEuk and miniprot, TSEBRA and the rescue; `combined_evm` has EVidenceModeler in TSEBRA's place. The
> Snakemake config accepts both (§3.1). BGC Mining reads Step 0's output when asked, and refuses a
> stale one (§3.1, T552). The web launcher's box, the Step 0 stage and the results page are built (§9, T553).

## 1. Scope

1. **One small sequence.** Step 0 predicts protein-coding gene models on **one small genomic sequence per input file**,
   typically one Starship exported by Starbase. It never accepts a whole genome or a file holding more than one sequence
   (user, 2026-10-29).
2. **Opt-in on every path.** CLI, Snakemake and web **[T542 D2]**. A run that does not ask for Step 0 is unchanged: BGC Mining
   reads the sample's annotated input as before. Built so far: the CLI command (T546) and, since T552, the hand-off to BGC Mining and the
   Snakemake switch (§3.1), and, since T553, the web box, stage and results page (§9).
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
   projections fill empty loci **[T561 N8, N9]**. A Pfam scan of the six-frame translation reports domain loci; **no gene is ever made from a
   domain** **[T561 N10 as revised; T568 S4; T567]**.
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
| Host-genome models | fetched from NCBI at run time. The host is found from `--host-assembly`, the sample sheet's `host_assembly` column (T552), `DBLINK Assembly:`, the Starbase structured comment or, last, the organism name. A `--host-models FILE` override is never found in the sample folder **[T564]** | the host, the route and the failure |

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
  its derivation in `defaults.py`. The section is a `FIXED_SECTIONS` entry (a constant of the code) with one setting, `max_sequence_bp`
  (`defaults.SETTABLE_KEYS_OF_FIXED_SECTIONS`): `--max-sequence-bp` and the Snakemake key `gene_prediction.max_sequence_bp` override it (§3.1).

## 3. Names and place in the pipeline **[T542 D1, D2]**

- Ids: `gene_prediction` (config, module, rule, directory) and `gene-prediction` (CLI, web). Display title "Gene Prediction";
  badge "Step 0"; heading "Step 0/5 — Gene Prediction". The five analysis steps keep their numbers and "N/5".
- `pipeline_steps.STEPS` gains `PipelineStep("gene_prediction", "gene-prediction", 0, "Gene Prediction", ())` as its first
  entry, and `step_position` counts to the highest step number (`LAST_STEP_NUMBER`, 5), not to `len(STEPS)`. BGC Mining's
  `after` stays `()`: the edge Step 0 → Step 1 exists only in a run that asks for Step 0 (T552).
  - `ANALYSIS_STEPS` and `ANALYSIS_STEP_IDS` are the five steps every run makes. Code that means "the five" (the web job's
    stage catalogue, the results directories, the job parameters) reads them; `STEPS` and `STEP_IDS` hold all six.
  - The web job's stage catalogue iterates `STEPS` since T553 (Step 0 first, flagged `optIn`); the web's own catalogue
    `web/src/utils/steps.ts` lists all six, and `steps.test.mjs` compares it to `pipeline_steps.STEPS`. The Progress page draws the Step 0
    stage as "Not requested" for a job whose box was not ticked (§9.3).
- Command, as built (T546): `funsuite gene-prediction (<sample_dir> | --assembly FILE) --output-dir DIR [--max-sequence-bp N]
  [--strategy NAME] [--cpus N] [--timeout-min M] [--log-dir DIR] [--starfish] [--check-input]`. `--starfish` is accepted and does nothing since T628 (§4.10): Step 0 always runs starfish's six gene families, names the candidate captains on Step 0's genes and records one Starship component for each family locus.
  - It runs the guard. A refused input prints each reason on stderr and exits 1.
  - `--check-input` stops after the guard and exits 0 (accepted) or 1 (refused); `--output-dir` is not needed for it.
  - Otherwise it checks the pre-flight of the strategy's predictors and runs the strategy (T549). A strategy with a runner
    (`geneml`, `tiberius`, `vipsania`, `helixer` and `annevo`) writes its candidates (§4.2), then gates them, gives the kept models their locus tags and writes the files and
    the report (§5, §6, T551), and ends with `✓ Step 0/5 complete — Gene Prediction: ... 24 intact gene model(s) kept.` (or `⚠ ... degraded`).
    A registered strategy with no runner fails, exit 1, after the guard; nothing is predicted and nothing is written but the run log (none is left since T559). A predictor that fails fails the step, exit 1, with the tool's reason: the report is
    written (`step_status` `failed`, the reason in the predictor's record) and no gene file, and the files of an earlier run are removed first.
  - The sample the report belongs to is the name of the sample folder, or the stem of the `--assembly` file (`SSB000004.1.gbk` is
    `SSB000004.1`); the output files are named after it.
  - Exit 2 is a usage error: neither or both of the sample folder and `--assembly`, no `--output-dir` without `--check-input`,
    or a strategy name that is not one of the strategies.
- Commands, as built (T549, T550, T555, T556, T557): `funsuite geneml`, `funsuite tiberius`, `funsuite vipsania`, `funsuite helixer` and `funsuite annevo (<sample_dir> | --assembly FILE) --output-dir DIR
  [--max-sequence-bp N] [--cpus N] [--timeout-min M] [--log-dir DIR]`: the predictor alone, with the same guard. They stop at the candidates
  (§4.2) and say which command gates them; they write no gene file and no report (T551).
- Command, as built (T564): `funsuite host-models (<sample_dir> | --assembly FILE) --output-dir DIR [--host-assembly ACC] [--host-models FILE] [--offline]
  [--max-sequence-bp N] [--cpus N] [--timeout-min M] [--log-dir DIR]`: the host-genome model step alone (§5a), on the same guarded input. Exit 0: the models were
  used, or the lookup found no usable host on its own (`no_host`, `no_annotation`); exit 1: the input was refused, NCBI could not be reached (or `--offline`
  found the cache without an entry), the sequence did not place on the host, or a host the person named could not be used. `funsuite gene-prediction` takes the
  same three options and `--use-host-models` (any of the four makes the run look the host up and record it in the report).
- `funsuite gene-prediction --sample-id NAME` (T552) names the outputs (`<NAME>.gbk`, `.gff3`, `.faa`) and the report's sample after `NAME` instead of the
  sample folder or the `--assembly` stem: the Snakemake rule passes the sheet's `sample_id`, which need not be the input's name. `NAME` holds letters, digits, `.`,
  `-` and `_` only; any other value is a usage error (exit 2), never silently changed.
- BGC Mining reads Step 0's GenBank only when asked: `funsuite bgc-mining --from-gene-prediction`, Snakemake
  `gene_prediction.enabled: true`, or the web launcher's box (T552, T553). It refuses a Step 0 output whose recorded input
  sha256 differs from the sample's input (§3.1).

### 3.1 The hand-off to BGC Mining and the Snakemake switch, as built (T552)

**The file is named, never found.** `consolidation.genome_io.resolve_sample_genome_sources` takes the first matching file of a folder and may fall back to an antiSMASH
directory; neither can stand in for Step 0's output. With the request, BGC Mining reads `<results>/<sample>/gene_prediction/<sample>.gbk` and nothing else, after
`gene_prediction.hand_off.resolve_hand_off` has checked it. The identity rule of decision 34 then applies to Step 0's genes (locus tag, coordinates, gene model, translation).

| Path | The request | What is read |
| --- | --- | --- |
| CLI, BGC Mining | `funsuite bgc-mining <genome_folder> --from-gene-prediction --output-dir <results>` | `<genome_folder>` is the Step 0 input (the folder with its one GenBank or FASTA file); the sample is its name; Step 0 ran with `--output-dir <results>/<sample>/gene_prediction`. The mining tools are given the folder `<results>/<sample>/gene_prediction/` (they take a genome **folder**: antiSMASH refuses a file), the consolidation `<sample>.gbk` itself. |
| CLI, consolidation alone | `funsuite consolidate <results>/<sample> --from-gene-prediction [--sample-input PATH]` | The assembly is `<sample_dir>/gene_prediction/<sample>.gbk`; not with `--assembly`, `--fasta` or `--gff` (usage error). `--sample-input` names the sample's own input, which is compared with the report's. |
| Snakemake | `gene_prediction.enabled: true` | Every mining rule's input is `results/<sample>/gene_prediction` (the rule `gene_prediction`'s output directory); `bgc_consolidation` takes it and the sample's input as named inputs and runs `funsuite consolidate ... --from-gene-prediction --sample-input <the sample's input>`. |

**What is checked, and refused.** Before the reporter, the pre-flight or any tool runs, and without making anything, `resolve_hand_off` refuses (exit 1 on the command line,
`HandOffRefused` with a `code` in the library; every message names the sample, the cause and the command `funsuite gene-prediction <input> --output-dir <results>/<sample>/gene_prediction`):

| Code | Refused when |
| --- | --- |
| `no_report` | the sample has no `gene_prediction/gene_prediction.json` |
| `unreadable_report` | the report is not a valid `GenePredictionReport` |
| `other_sample` | the report belongs to another sample (`sample_id`) |
| `step_failed` | the report's `step_status` is `failed` (a failed run writes no gene file) |
| `no_genbank` | `<sample>.gbk` does not exist |
| `genbank_changed` | the GenBank's sha256 is not the one the report recorded in `metadata.outputs.genbank` when it wrote it (the file was replaced or edited) |
| `other_sequence_files` | the folder holds another GenBank or FASTA file beside `<sample>.gbk`: a mining tool takes the folder and picks a file by name |
| `input_refused` | the sample's input (`--from-gene-prediction` on `bgc-mining`, `--sample-input` on `consolidate`) is not an input Step 0's guard accepts now (for example a second sequence file in its folder) |
| `input_changed` | the sample's input has another sha256 than the report's `input.file_sha256`: Step 0 read another file than the one BGC Mining is told it came from |

**starfish (T569; Step 0 always runs it since T628).** When the report holds starfish's run, `HandOff.starfish` names its run directory and BGC Mining skips starfish and reads that run (§4.11); a record that does not match is not an error and starfish runs as before.

A Step 0 that kept **no gene** is a result, not a refusal (`no_gene_predicted`, §7): BGC Mining warns that the mining tools have no gene to read, and the tools say the rest
(antiSMASH, for one, has no CDS to work on).

**What BGC Mining records.** `metadata` of the consolidated report (data dictionary §1) gets `input_from_step` (`"gene_prediction"`), `gene_prediction_report_sha256`
(the report as read), `original_input_sha256` (the report's `input.file_sha256`) and `original_input_checked` (whether this run compared that hash with the sample's own file:
`false` for `funsuite consolidate --from-gene-prediction` without `--sample-input`). A run without the request records none of them, and every older report loads unchanged. With Step 0's starfish run (T569, §4.10) it also records `starfish_from_step` (`"gene_prediction"`) and
`starfish_run_sha256` (the sha256 of the run's manifest), and `tool_runs.starfish` says `ran_in_step`.

**A Starship no BGC Mining tool called (T589, the user's rule of 2026-10-30).** "For Starships that run step 0, even if no BGC can be predicted for the starship, the downstream analysis must run normally considering the whole sequence as a BGC." When BGC Mining's input is Step 0's output (`metadata.input_from_step` `gene_prediction`) and the consolidation finds no BGC from any tool, it makes ONE consensus BGC that spans the whole sequence with every gene Step 0 kept (`BGC_001_<sample>`, `method` `funsuite-heuristic:whole-starship-bgc`, `ConsolidatedBGC.whole_sequence`, class `Other`, tier `no_detector` (`Low` until T443 part d), no tool prediction, no detector support, no core), so BGC Annotate and the steps after it run on it; it is a unit of analysis and never a detection, and the web says so. The rule is `TOOL_DEFAULTS["whole_starship_bgc"]["enabled"]` (default on; a constant of the code), recorded in `metadata.whole_starship_bgc`; without Step 0 nothing changes (`docs/bgc_mining.md` §4.2.4, data dictionary §1.M and §2.I). A Step 0 that kept **no gene** makes no whole-sequence BGC (nothing to analyse; the rule's record says so). **An f-BGM call that nothing supports is evidence, not a BGC, on a Step 0 sequence (T641, the user's decision of 2026-11-01, "Rule now, calibrate later"):** f-BGM keeps the peptides at the 0.99 quantile of the scores of its own input, so on a short Starship it calls the best-scoring gene whatever its absolute score (SSB000756.1: one transposase peptide, confidence 0.0006); for an input that came from Step 0 a call that no other BGC Mining detector overlaps and that holds no putative core enzyme is kept in `metadata.fbgm_evidence_only` and is not made a BGC, and when nothing else remains the whole-sequence rule above applies (`docs/bgc_mining.md` §4.2.5, data dictionary §1.P; no confidence floor; a calibrated absolute threshold is card T647).

**Every protein Step 0 kept is annotated, CoreFinder included (T614, the user's request of 2026-10-31: "if execute step 0, all predicted proteins must be annotated in step 2, including corefinder").** The hand-off is also a promise about the steps after BGC Mining. (1) BGC Mining records the genes **no BGC lists** (`ConsolidatedSampleReport.genes_outside_bgcs`, data dictionary §3.B: written for an input that came from Step 0 only, `[]` when every gene is in a BGC), and **BGC Annotate's scope is then every CDS Step 0 kept**, the genes of the BGCs and these (`docs/bgc_annotate.md` §1); a genome input is unchanged. A Step 0 report consolidated before T614 records none, and BGC Annotate then annotates the genes of its BGCs and says so (re-run `funsuite bgc-mining --from-gene-prediction`). (2) **CoreFinder always runs with Step 0**, on every path (the CLI's `--from-gene-prediction` refuses `--skip-corefinder` and verifies CoreFinder before anything runs, the Snakemake `gene_prediction.enabled: true` refuses `consolidation.skip_corefinder`, the web job ticks and fixes the CoreFinder box), over **each whole sequence** (one input per record with every CDS, not the BGCs' cluster files) so that it labels every protein; a sequence with more than 127 CDS is read in non-overlapping windows of at most 127 consecutive CDS, each gene labelled once by its window (T637, the user's decision of 2026-11-01; `docs/bgc_mining.md` §2.3). It needs no antiSMASH region files. Its product class of the sequence is taken by each BGC as a genome input's BGC takes the answer for its cluster (the user's decision of 2026-10-31, "Yes, for detector BGCs"): a BGC a detector called gets a CoreFinder tool prediction that says it is the sequence's (`scope` `whole_sequence`, or `window` for a window of a long sequence; the input's span) and, when its detectors said `Other`, the class, only when CoreFinder labelled one of the BGC's genes `biosynthetic` (T642); the whole-sequence BGC keeps it as evidence only (T611).

**BiG-SCAPE is never run with Step 0 (T616, the user's instruction of 2026-10-31: "when execute step 0, always skip big-scape"; the mirror of CoreFinder).** The consolidation applies the rule itself when `metadata.input_from_step` is `gene_prediction`, so every path gives the same report: `metadata.bigscape` is `skipped` with the reason "BiG-SCAPE is not run on a Gene Prediction (Step 0) input: BGC Mining always skips it when it reads Step 0's output", no BiG-SCAPE process starts and no BiG-SCAPE environment or MIBiG reference set is verified (`required_tools_for_consolidation(from_gene_prediction=True)`, the CLI's two commands, the web job and the Snakemake `onstart` gate), so a host without `funsuite setup --tools bigscape` can run a Step 0 sample. Asking for it is refused naming the rule (`funsuite bgc-mining --from-gene-prediction --tools ...,bigscape`, `discover_bgcs(from_gene_prediction=True, run_bigscape=True)`, a web job's `run_bigscape: true` or `bigscape` in its tools); `--skip-bigscape` is accepted and says the same. With `gene_prediction.enabled: true` the workflow plans no `bigscape_clustering` job whatever `tools.bgc_mining` lists (the shipped list names it, so it is ignored and not refused, as `gene_prediction.starfish` leaves starfish to Step 0). The web job records `metadata.parameters.bgc_mining.bigscape` as `{run: false, skipped_with_step_0: true, reason}`, its BiG-SCAPE card is `bypassed` with the reason, and the launcher says it under the Gene Prediction box; the GCF Network page, the BGC Explorer and the Dashboard word the recorded skip unchanged. A genome input is untouched (`docs/bgc_mining.md` §2.2).

**The sample's name.** `base.extract_sample_name` reads the folder `gene_prediction/` like a mining tool's directory: its sample is the directory above it
(`results/SSB000004.1/gene_prediction` is `SSB000004.1`), so the tools write `results/<sample>/<tool>/` and not `results/<sample>/gene_prediction/<tool>/`.

**Snakemake.** `config/config.yaml` (`gene_prediction:`, with `config/README.md`):

| Key | Default | Meaning |
| --- | --- | --- |
| `enabled` | `false` | Step 0 runs on every sample before BGC Mining. Off: no job, input or target changes; the dry run plans exactly the jobs it planned before |
| `strategy` | `combined` | The Step 0 strategy. `geneml`, `tiberius`, `vipsania`, `helixer` and `annevo` can run now (one predictor each); `combined` (the decided default, T559) and `combined_evm` run the combination (§4.11) |
| `max_sequence_bp` | 1192580 | The guard's limit (`TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"]`); unset it is not forwarded, so the command applies the table's |
| `starfish` | implied by `enabled` | **No key since T628** (board decision 72, D1): with `enabled: true` Step 0 always runs starfish's six gene families and the captain calls on Step 0's genes (the rule passes the no-op `--starfish`), and records the Starship components (§4.10); BGC Mining then skips starfish (`starfish_mining` is not planned) and the consolidation reads Step 0's run. The old `starfish: true` stays accepted and changes nothing; **`starfish: false` beside `enabled: true` stops the workflow when it is parsed, naming the rule**; `starfish: true` without `enabled` is still refused. The rule script stops the sample if the report holds no starfish record; the gate verifies the toolkit and every pinned file of `db/` before any job |
| `threads`, `mem_mb`, `time_min` | every core, 16000, 1440 | the rule's resources; `mem_mb` below 16000 stops the parse (T543: the predictors run one after the other and Vipsania peaked at 13.9 GB). `timeouts.gene_prediction` (1440) bounds each predictor run |

`offline`, `host_assembly_column` and `host_models_column` (host models from NCBI) come with T564, which reads them.

- **The rule** `gene_prediction` (`workflow/rules/gene_prediction.smk`, a declarative rule on `funsuite-bgc-np` like `bgc_annotate`) takes the sheet's `path` as input and has the directory
  `results/{sample}/gene_prediction` as its output. `workflow/scripts/run_gene_prediction.py` (dual-mode, never imports the package) runs the strategy through `StrategyFactory`, which
  runs `funsuite gene-prediction --strategy <name> --sample-id <sample> [--max-sequence-bp N] --cpus T --timeout-min M --log-dir logs/<sample>`; the command starts each predictor as its own
  process in its helper environment (`FUNSUITE_<TOOL>_ENV`). A job that exits 0 without `<sample>.gbk` and `gene_prediction.json` is an error. Snakemake empties the directory before the job and
  removes it when the job fails: the reason is in `logs/<sample>/gene_prediction.log`.
- **The DAG** with Step 0: `gene_prediction` → every mining rule (`get_mining_input`) → `bgc_consolidation` (which also has Step 0's directory and the sample's input as inputs, and `--only`
  names the tool directories alone). Without it: the mining rules read the sheet's `path` as before.
- **The pre-flight**: the `onstart` gate verifies `required_tools_for_step("gene_prediction", strategy=...)` (the predictors, their environments and weights) only when enabled; a missing predictor stops
  the run before any job, naming `funsuite setup --tools <tool>`. The command runs `ensure_tool_ready` per tool as before. `snakemake -n` runs no gate; the parse-time checks do run.
- **The sample sheet**: a row with `format: fasta` (a sequence with no gene models, T542 D5) is accepted only while `gene_prediction.enabled` is true; otherwise the parse stops naming the rows. Every sample of the
  sheet goes through Step 0 when it is enabled, so a sheet that mixes Starships with whole genomes is run with two configs (the guard refuses a whole genome).
- **Network**: none in the single-predictor strategies.

## 4. Predictors, evidence and the default strategy **[T543, T545 decided; T561]**

> **Built so far:** T548 (the geneML and Tiberius environments, assets and pre-flight, §4.1), T549 (the shape of a predictor runner and
> geneML's runner, §4.2), T550 (Tiberius' runner, §4.3), T562 (the protein evidence sets and the MetaEuk environment, §4.4), T563 (MetaEuk's search,
> the pre-selection for miniprot and the EVM track, §4.5), T555 (Vipsania: environment, model, pre-flight and runner, §4.6), T556 (Helixer + HelixerPost, §4.7) and T557
> (ANNEVO: licence notice, opt-out, environment, pinned files, pre-flight and runner, §4.8) and T558 (miniprot's alignment, the lesion calls and a second EVM track, §4.9), T569 (starfish's gene families, §4.10) and T559 (the combining strategies `combined` and `combined_evm`: TSEBRA or EVidenceModeler as the consensus and the relaxed rescue, §4.11). **Not built yet:** T565 to T568 and T570.

| Component | Version (2026-10-29) | Role in `combined` (the default) | Licence |
| --- | --- | --- | --- |
| geneML | 1.3.2 | predictor | GPL-3.0 |
| Tiberius | v2.0.9, model `fungi` | predictor | MIT (weights: licence not stated upstream) |
| ANNEVO | v2.3.2 | predictor; installed by default with the licence notice; `--skip annevo` opts out | ANNEVO Non-Commercial License v1.0 |
| Vipsania | 1.1.0, model `fh1kg88z` | predictor, run last (peak RSS 13.9 GB at `-B 4` in benchmark v1; 3.6 GB at the `-B 1` FunSuite uses, §4.6) | MIT (weights: licence not stated; `docs/third_party_licenses.md` §7.6) |
| Helixer + HelixerPost | v0.3.7 + v0.3.0, model `fungi_v0.3_a_0100` | predictor (low EVM weight; the quickest: ~30 s for 60 kb, 1.6 GB) | GPL-3.0 (model CC-BY-4.0) |
| MetaEuk | 7-bba0d80 | protein search over all evidence; pre-selection for miniprot; EVM protein track; never a lesion caller or a gene source | GPL-3.0 |
| miniprot | 0.18-r281 | protein alignment (permissive): intact evidence, and lesion loci | MIT |
| OrthoDB Pezizomycotina partition | v13.0 (1,425 organisms, 16,547,483 proteins) | evidence | CC-BY-4.0 |
| Swiss-Prot Fungi; MIBiG 5.0rc1 (Ascomycota) | 2026_03; 5.0rc1 (pre-release) | evidence (light set) | CC-BY-4.0; as T491 |
| TSEBRA | v1.1.2.5 | consensus of `combined` (T561 N7 = A, T559); hints from miniprot's intact alignments | Artistic License 2.0 (`bin/LICENSE.txt`; GitHub shows none) |
| EVidenceModeler | 2.1.0 | consensus (the strategy `combined_evm`, or the default if N7 = B); weights T561 N6 | BSD-3-Clause |
| Pfam-A | 38.2 | six-frame domain scan: domain loci, never genes (T567; T561 N10 revised, T568 S4) | CC0 |
| minimap2 | latest (2.31 on 2026-10-26) | placement on the host assembly (T564) | MIT |
| starfish | 1.1.0 (toolkit: MetaEuk 7.bba0d80, HMMER 3.4 and bedtools 2.31.1, the latest in Step 0 and in Step 1; the chain runs with them, §4.10) | member of every run (always on since T628): family loci for six families; captain calls and YR family labels on Step 0's genes with Step 1's own search and parser; BGC Mining skips starfish after Step 0 (T568, T569) | AGPL-3.0 |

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
  no rule runs it: the rule `gene_prediction` runs the strategy, T552, §3.1) and the single-predictor strategy `<tool>` (`StrategyFactory.get_gene_prediction_strategy`, which runs
  `funsuite gene-prediction --strategy <tool>`; for tests and comparison, the default is `combined`).
- **Time limits.** `timeouts.gene_prediction` (1440 min) bounds each predictor run of `funsuite gene-prediction`; `timeouts.geneml`, `timeouts.tiberius`,
  `timeouts.vipsania`, `timeouts.helixer` and `timeouts.annevo` the standalone `funsuite geneml`, `funsuite tiberius`, `funsuite vipsania`, `funsuite helixer` and `funsuite annevo`. They are hang guards (geneML takes about 15 s on 6 kb and on 60 kb here, Tiberius 10 s on 60 kb).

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

### 4.4 The protein evidence sets (T562)

`funsuite setup` builds three assets (opt-in governs running, never installing); a run only reads them (`gene_prediction/evidence_sets.py`,
`gene_prediction/metaeuk.py`). Nothing downloads at run time.

| Setup tool | What it installs | Where | Variable |
| --- | --- | --- | --- |
| `metaeuk` | the helper environment `funsuite-metaeuk` (`workflow/envs/metaeuk.yaml`): bioconda's MetaEuk **7.bba0d80** (release `7-bba0d80` of 2024-05-30, the newest on 2026-10-29; GPL-3.0, run only as its own process); no database | conda env | `FUNSUITE_METAEUK_ENV` |
| `orthodb_pezizomycotina` | the OrthoDB v13.0 Pezizomycotina partition, `v13.0/Pezizomycotina_odb13.fa`, and OrthoDB's four small files | `third_party/orthodb` | `FUNSUITE_ORTHODB_DIR` |
| `gene_evidence` (requires the three above, `refhits` and `taxdump`) | the light set (`light_set.faa`, `light_set.tsv`) and the MetaEuk target database `metaeuk/targetDB` over the light set and the partition | `third_party/gene_evidence` | `FUNSUITE_GENE_EVIDENCE_DIR` |

**The partition.** Evidence of the user's decision of 2026-10-29 (U10, T561 N4 option A): OrthoDB's latest release, v13.0, restricted to
the Pezizomycotina organisms.

- **The organism list is pinned**, not selected from the NCBI taxonomy: `resources/gene_prediction/odb13_pezizomycotina_organisms.txt`, 1,425
  OrthoDB organism ids (sha256 `f0d1faf5...6800f`; its lineage table beside it, for T566). Pezizomycotina (taxid 147538) is not an OrthoDB v13
  level, so the list was made from the species table and the then-current NCBI lineage on 2026-10-25; FunSuite never selects again, so the
  partition does not drift. A list that is not the pinned one is a refusal.
- **The rule** is that of `selectClade.py` (tomasbruna/orthodb-clades, commit `3163c23`): a record is kept when the second
  whitespace-separated field of its header (`>100_0:000000<TAB>100_0`, the organism id) is in the list; header and sequence lines are copied
  verbatim.
- **One pass, nothing stored.** The official `odb13v0_aa_fasta.gz` (39,201,798,719 bytes, md5 `845271a4638ac3ca784c568af19a8e21`) is
  streamed through the md5 of the compressed bytes, the gunzip and the selection together; the archive is never written. This differs from the
  card's "download, select, delete" and was chosen so that a setup needs the partition (8.27 GB), the MetaEuk database and a margin, not 39.2 GB
  more. `funsuite setup --tools orthodb_pezizomycotina --keep-source` stores the archive instead (resumable: a `.part` file continued with a
  `Range` request) and selects from the file. A stream that breaks cannot resume (the md5 and the inflater cannot restart in the middle), so it
  starts again, up to `TOOL_DEFAULTS["gene_prediction"]["orthodb_stream_attempts"]` times; a rerun with `--keep-source` resumes.
- **Verified before anything is installed**: the four small files by size and md5, every id of the list against the release's
  `odb13v0_species.tab.gz`, then the archive's size and md5 and the partition's 164,066,413 records scanned, 16,547,483 records selected,
  1,425 organisms, 7,815,867,604 residues, 8,269,117,541 bytes, md5 `b5c7a3ed8ab185401e76dc6c11089494`, and the census of records with an X
  (40,929), B (238), J (156) and Z (85). Any difference deletes the partition (`.part`) and fails naming it.
- **`--from-file PATH`** registers an existing partition (size, then md5, must be the pinned ones; hard-linked into place on one disk, else
  copied) and downloads nothing; any other file is refused and nothing is installed. `--from-file` and `--keep-source` are exclusive and
  neither combines with `--check-only`.
- **Disk.** Before a download the free space under `FUNSUITE_ORTHODB_DIR` must hold the partition, the MetaEuk database
  (`metaeuk_database_bytes_estimate`) and a margin (`orthodb_free_space_margin_bytes`), plus the 39.2 GB archive with `--keep-source`; during the
  build it must stay above `orthodb_min_free_bytes`, or the build stops and deletes its part.
- Data are CC-BY-4.0: Tegenfeldt et al., *Nucleic Acids Research* 53(D1):D516-D522 (2025), online 2024, doi:10.1093/nar/gkae987.

**The light set** (the user's rule of 2026-10-25): Swiss-Prot Fungi (UniProtKB 2026_03, 38,451 entries) **whole**, and the MIBiG 5.0rc1
(pre-release) proteins whose entry's taxon has **Ascomycota (NCBI taxid 4890)** in its lineage. Both are read from the installed `refhits`
databases through `refhits_db`'s own helpers; the MIBiG build carries each protein's `taxon_id` (the entry's NCBI taxid as MIBiG records it),
and the lineage comes from the pinned NCBI Taxonomy (`taxdump`): a protein without a taxon, or a taxid the pinned taxonomy cannot resolve, stops
the build, because the taxonomy of an entry is read, never inferred. The kept and left-out counts (by phylum) are in the manifest.
`light_set.tsv` gives each protein's source, release, taxon and organism.

**The MetaEuk target database** is `metaeuk createdb light_set.faa Pezizomycotina_odb13.fa targetDB --dbtype 1` (one thread: `createdb` has no
thread option; MMseqs2's seeded shuffle is kept, and two builds of the same FASTA are byte-identical). The lookup file's third column is the
number of the input FASTA (0: the light set; 1: the partition), so a hit's source needs no second table. Built on 2026-10-29 over the 42,385 light-set proteins (file 0 of the lookup) and the 16,547,483 partition proteins (file 1): **9,483,113,338 bytes** (`targetDB` 7,871,448,339 of sequences; the headers 437,110,853 and their index 349,628,027; the index 385,188,941; the lookup 439,737,128), **31.5 s** for `createdb` on one thread and 37.8 s for the whole `gene_evidence` step (the export of the light set and the sha256 of every file included), at a peak of about 1.2 GB resident (measured on a 1 GB subset).

**Residues B, J, Z and X** (checked at the pinned versions on 2026-10-29, in the sources and on real records of the partition). No record
fails or is dropped, so no rule is applied:

- *MetaEuk 7.bba0d80 / MMseqs2*: `createdb` stores the sequence bytes as given (`convert2fasta` returns them unchanged); at search time
  `SubstitutionMatrix::setupLetterMapping` reads a B as D, a J as L, a Z as E and U, O, X and any other letter as the unknown X. A target with
  60 of 300 residues among B, J, Z, X, U and O was still found (bit score 541 against 688 for the clean protein), and the 30 real partition
  records holding B, J, Z or X each found themselves at identity 1.0 and coverage 1.0.
- *miniprot 0.18-r281*: every letter outside `ARNDCQEGHILKMFPSTWYV*` is the ambiguous X (`ns_tab_aa20`), which also breaks the seed k-mers; the
  same 30 records, back-translated onto a contig, each aligned (30 of 30, identity 0.9925 or more).
- The partition's census (records holding each code, the U found in the first gigabyte) is in the manifest and in the report's evidence record.

**A precomputed index (`metaeuk createindex`).** MetaEuk's `predictexons` search uses an index beside the database (it prints `Index version:
16`) and the output is byte-identical; on a 1 GB subset of the partition (1,997,471 proteins) a 100 kb query took 5.5 s with the index against
56.4 s without (4 threads, peak RSS 7.3 and 7.2 GB). But the index is 8.35 GB for that 1 GB subset (8.8 times the database), so about 83 GB for
the whole partition: more than the disk and the memory of the machines this runs on. Setup therefore does **not** build it, and T563 searches
without it, with `--split-memory-limit` set (the default of the search is all memory). One baseline on the real database (T562, 2026-10-29, macOS arm64,
`metaeuk easy-predict` of a 100,000 bp fragment of *A. fumigatus* Af293 (NC_007194.1, 1,000,001-1,100,000) against the 9.5 GB database, `--threads 4
--split-memory-limit 5G`, defaults otherwise): **824 s wall (13.7 min), 1,697 CPU-s, peak 6.5 GB resident, 34 predictions**, all of them OrthoDB
proteins (Af293's own, organism 330879_0, is in the partition). The time is dominated by building the k-mer index of each of the 20-odd target splits (21 temporary result sets were counted
while it ran), not by the query; T563 measures a Starship (§4.5).

**The provenance a report records** (`evidence_records()`, `GenePredictionReport.evidence`): the partition (release, the md5 of each official
file, the organism list's sha256, the counts, the licence and citation), the light set (releases, the filter, what it kept and left out, the
taxonomy and `refhits` identities) and the MetaEuk database (version, argv, build time, bytes, the sha256 of each file).

**Pre-flight.** A run sizes every file and compares each manifest with what is installed (the partition's organism-list sha256, the refhits
databases the light set was exported from, the MetaEuk version); `funsuite setup` and `--check-only` also compare the md5 and sha256 of the
partition and the sha256 of every light-set and database file. Since T563 the strategy `combined` lists `metaeuk` and `gene_evidence` among its required tools
(`gene_prediction.METAEUK_TOOLS`), and so does `funsuite metaeuk`; miniprot (T558) adds `miniprot` and `orthodb_pezizomycotina` (`gene_prediction.MINIPROT_TOOLS`), because it reads the partition itself.

### 4.5 MetaEuk's search of the evidence (T563)

`gene_prediction/metaeuk.py` (`run_metaeuk_search`, `funsuite metaeuk`) and `gene_prediction/evidence.py` (the formats). MetaEuk 7.bba0d80 searches the guarded sequence against
the database of §4.4 (the light set and the OrthoDB partition) as its own process in `funsuite-metaeuk`, at its own defaults (T561 N5 A, decided 2026-10-29). **It is
protein evidence and nothing more: its models are never written as genes, it calls no lesion, and it leaves nothing in `candidates/`** (the run record has the role
`protein_evidence` and no `genes_called`; `metaeuk` is in neither `PREDICTOR_RUNNERS` nor `STRATEGY_TOOLS`'s single-predictor strategies; a test checks it). A MetaEuk model
chains stop-to-stop fragments with a minimal intron, so it cannot chain across a 1-2 nt frameshift or an in-frame stop; lesions are miniprot's to call (T558, §4.9).

**The six modules.** `metaeuk easy-predict` is a shell script of three modules (`data/easypredict.sh` of the release); the runner starts them one by one so that the calls and
their groups can be read, with the `-v 2` of every module but `predictexons`, whose options table (printed at verbosity 3) is read back:

| # | Command | Output |
| --- | --- | --- |
| 1 | `metaeuk createdb input/<id>.fa contigsDB --dbtype 2` | the guard's one sequence as a database |
| 2 | `metaeuk predictexons contigsDB targetDB calls tmp --threads N --split-memory-limit 5G` | the **calls**: one optimal exon set per target, contig and strand (TCS) |
| 3 | `metaeuk reduceredundancy calls preds groups --overlap 1` | the **predictions** (one representative per group of calls that share an exon; `--overlap 1` since T578, policy 1.6.0: every representative is written, see below) and the groups |
| 4 | `metaeuk unitesetstofasta contigsDB targetDB preds raw/metaeuk/predictions` | `predictions.fas`, `.codon.fas`, `.headersMap.tsv`, `.gff` |
| 5 | `metaeuk unitesetstofasta contigsDB targetDB calls raw/metaeuk/calls` | `calls.headersMap.tsv` is kept (the header of every call); its sequences and GFF are not |
| 6 | `metaeuk groupstoacc contigsDB targetDB groups raw/metaeuk/groups.tsv` | each representative and the calls it stands for |

Modules 1-6 give the same predictions as `easy-predict` byte for byte (checked on a 60 kb fragment at `reduceredundancy`'s default, `--overlap 0`; `easy-predict` takes the same `--overlap` option). MetaEuk's working databases and `tmp/` are removed when the run ends.

**Settings.** MetaEuk's defaults, read back from the options table of the run and recorded (`parameters.effective_options`): `--min-intron 15`, `--max-intron 10000`, `--min-exon-aa 11`,
`--metaeuk-eval 0.001`, `--metaeuk-tcov 0.5`, `-e 100`, `-s 4`, `--max-seqs 300`, `--max-exon-sets 1`. FunSuite sets three things only:

- `--threads` (the run's `--cpus`) and `--split-memory-limit` (`TOOL_DEFAULTS["gene_prediction"]["metaeuk_split_memory_limit"]` = 5G; the default of the search is all the memory of
  the host). The split limit decides how many parts the database is cut into (23 for this database), so it is part of the result's identity and is recorded.
- **`reduceredundancy --overlap 1`** (`TOOL_DEFAULTS["gene_prediction"]["metaeuk_allow_same_strand_overlaps"]` = True, T578, the user's decision of 2026-10-30, policy 1.6.0):
  the predictions keep every representative, including one that overlaps a better-E-value representative on the same strand. It is a reporting option of the
  `reduceredundancy` module, not a search parameter: the calls and the groups are identical with and without it (checked on Starship SSB000004.1, below), and it is the one
  departure from MetaEuk's default settings (T561 N5) besides the memory limit. The reason is in "Predictions and groups can differ" below.
- **`--min-intron` can never be below 15.** The homology pilot of 2026-10-26 found that with `--min-intron 1` a lesion became a fake intron of 14 nt or less in 90% of the RIP-type
  stops and in 16-36% of the frameshifts. `run_metaeuk_search(min_intron=...)` raises for any value under `metaeuk_min_intron_floor` (15, MetaEuk's own default), the option is not on
  the command line at all, and the value MetaEuk prints for the run is checked against the floor again. (The gate's own minimum intron, 20 nt, judges the genes Step 0 keeps; MetaEuk's models are never
  genes, so the floor is the one value below which MetaEuk's models stop being usable evidence.)

**Outputs** (`results/<sample>/gene_prediction/`, with the layout of §4.2):

| File | Content |
| --- | --- |
| `raw/metaeuk/` | `console.txt` (every command and its output), `predictions.fas`, `.codon.fas`, `.headersMap.tsv`, `.gff`, `calls.headersMap.tsv`, `groups.tsv`: MetaEuk's own files, unchanged |
| `evidence/metaeuk_hits.tsv` | one row per call: `contig start end strand target_id source set organism bitscore evalue exons group is_prediction group_written` (`source` `light_set` or `orthodb`, told by the database's own `.lookup` file; `set` the light set's own source or `orthodb`; `organism` the light-set protein's organism or the OrthoDB organism id; `group` the representative the call is grouped under) |
| `evidence/metaeuk_preselection.tsv` | `target_id organism_id calls best_bitscore best_evalue is_prediction`: **the OrthoDB proteins miniprot aligns** (T558 extracts them by id from the partition). Every OrthoDB target with at least one call, best bit score first; the light set is aligned in full and is not listed. No count limit and no threshold of FunSuite's: MetaEuk's own (`--metaeuk-eval`, `--metaeuk-tcov`) already applied |
| `evidence/metaeuk_protein_alignments.gff3` | **the EVM track** (below) |
| `evidence/metaeuk.run.json` | the run record (`GenePredictorRun`, data dictionary §14.D): version, commit, argv, the options MetaEuk ran with, the database's identity, the counts, the memory |

**Why all calls, not only the predictions, choose the proteins.** A prediction is one representative per group; the closest relatives of a locus' protein are the other calls of its
group, and they are exactly what the pre-selection is for. The pre-selection and the track do not depend on the thread count (below).

**The EVM track** is EVM's spliced-alignment GFF3 for the evidence class `PROTEIN` (the wiki of EVidenceModeler 2.1.0 and `EvmUtils/misc/miniprot_GFF_2_EVM_alignment_GFF3.py`, read at the tag; the
parser in `evidence_modeler.pl`, `parse_evidence_chains`, reads column 2, the coordinates, the strand and `ID=` / `Target=` / `Parent=`): one `nucleotide_to_protein_match` row for
each exon of each prediction, at the codons it takes (MetaEuk's `CDS` coordinates, 1-based inclusive), column 2 `metaeuk_protAln` (the name T559's weights file uses for the class
`PROTEIN`), column 6 MetaEuk's bit score of the exon, `ID` MetaEuk's key of the call (`T|C|S|low_coord`, so a row traces to `raw/metaeuk/`), `Target` the protein's accession. **MetaEuk
reports no coordinates on the target**, so `Target` carries the accession alone (EVM reads the first word; the GFF3 specification also asks for the target's start and end, which FunSuite
does not invent). The file is the header `##gff-version 3` alone when MetaEuk found nothing.

**Predictions and groups can differ: suppressed representatives (a finding, T563; decided T578).** `reduceredundancy` writes a group for every cluster, but, without `--overlap 1`,
leaves out of the predictions each representative that overlaps one with a better combined E-value on the same strand (`excludeSameStrandOverlaps`; an E-value tie is broken by the
lower start). On the first Starship searched this removed the best-scoring model: with MetaEuk's default SSB000004.1 has 10 groups and 9 predictions, and the 6-exon representative at
11,146-15,573 (2,580 bits, 633 calls from 552 OrthoDB organisms, and all 8 light-set hits) is missing because a 4-exon prediction at 9,836-15,561 (1,890 bits) overlaps it and both
E-values underflow to 0, so the track would have had no chain for the best-supported locus. The user decided on 2026-10-30 to ask for `--overlap 1` (T578, option B). **With it the same
search (974 calls and 10 groups, byte-identical `calls.headersMap.tsv` and `groups.tsv`) has 10 predictions**, the 6-exon model among them and in the track
(`tests/fixtures/gene_prediction/real/metaeuk_ssb000004_overlap1/`); overlapping chains of one protein family are normal EVM input and EVM weighs them. A run with the option on that finds a
representative missing from the predictions is a failed run (MetaEuk contradicts its own option). With the switch off (MetaEuk's default settings, as T563 built it) the runner accepts a missing
representative only when a written prediction on the same strand overlaps it with an E-value no worse than its own (anything else is a failed run), records each one
(`parameters.suppressed`) and says so in the run's note; its calls stay in the hits table (`group_written` `no`) and in the pre-selection. The hits table and the
pre-selection list every call either way, so the 966 OrthoDB proteins miniprot aligns are the same.

**Provenance.** `upstream:metaeuk@7.bba0d80`, commit `bba0d801...`, the six command lines, the options MetaEuk printed, the database's build command and the sha256 of `targetDB` and
`targetDB.lookup`, the light set's sha256 and the partition's release and md5 (all from the installed manifest), the wall time of each module and the peak memory.

**Time limit and memory.** `timeouts.metaeuk` (1440 min, a hang guard) bounds the six modules together. The peak resident size is read from the operating system (`getrusage` of the
children) and recorded; a peak above `metaeuk_peak_rss_limit_bytes` (16 GB, the step's memory, section 4) fails the run and says so, and the evidence is never lowered to fit.

**Measured** (2026-10-30, macOS arm64, 10 cores, 32 GB, `funsuite metaeuk --cpus 4`, the full database of §4.4 on the local disk, while other jobs ran on the host):

| Input | Wall | CPU (user + sys) | Peak resident | Result |
| --- | --- | --- | --- | --- |
| Starship SSB000004.1 (*Penicillium roqueforti*, 19,953 bp), 4 threads, MetaEuk's default `reduceredundancy` (T563) | 564.5 s (`predictexons` 559.0 s, the other five modules 1.4 s together) | 1,446 s + 15.7 s | 7.7 GiB (8,285,962,240 B) | 974 calls (966 OrthoDB proteins, 8 light set) in 10 groups, 9 predictions, 1 suppressed, 966 OrthoDB proteins pre-selected; 23 splits |
| the same, `reduceredundancy --overlap 1` (T578, policy 1.6.0, 2026-10-30) | 417.6 s (`predictexons` 412.4 s, the other five modules 1.3 s together) | 1,533 s + 27.2 s | 7.7 GiB (8,285,749,248 B) | the same 974 calls and 10 groups, **10 predictions, 0 suppressed**, the same 966 proteins pre-selected; 23 splits |
| 100 kb fragment of Af293 chromosome 1 (T562's baseline) | 824 s | 1,697 s | 6.5 GB | 34 predictions |

The time is dominated by building the k-mer index of each of the 23 target splits, not by the query: a 5 times shorter sequence took 69% of the time. **Starship SSB002339.1 (795,053 bp), the
largest, was not run**: a straight line through the two points above gives about 50 minutes (3.2 s per kb over a fixed 8 minutes), which is an estimate from two measurements on two
different loads, not a measurement; the peak memory is bounded by the split limit and was 7.7 GiB for 20 kb, but its growth with the query is not measured. The T554 fixtures do not exist yet
(T554), so their runtimes are not recorded.

**The 966 pre-selected proteins of the Starship come from 644 of the partition's 1,425 organisms** (100 Aspergillus, 80 Penicillium, 35 Fusarium ...; the species *P. roqueforti* itself has one);
the 8 light-set proteins are Swiss-Prot Fungi orthologs from *Aspergillus* and other Ascomycota and all lie in the one large group.

**Thread invariance (decision 17).** The calls, groups, predictions, hits table, pre-selection and track are byte-identical at 1 and 4 threads: on the 60 kb Af293 fragment against the 16 proteins it hits
(integration test) and on Starship SSB000004.1 against the 966 proteins it hits (a database built for the check: 668 calls, 10 groups, every MetaEuk output cmp-identical). The full database was
searched once, at 4 threads, so its 1-thread identity is not measured. The tables and the track are also sorted by FunSuite, so they do not depend on the order in which MetaEuk's threads wrote.

**Three paths.** `funsuite metaeuk (<sample_dir> | --assembly FILE) --output-dir DIR [--max-sequence-bp N] [--cpus N] [--timeout-min M] [--log-dir DIR]` (the same guard as the predictors; exit 1 for a
refused input or a failed search), the Snakemake adapter `workflow/scripts/adapters/metaeuk.py` (`ToolAdapterFactory`; no rule runs it until T552), and the strategy `combined` (T559), which lists `metaeuk` and
`gene_evidence` among its tools.

### 4.6 Vipsania (T555)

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

### 4.7 Helixer + HelixerPost (T556)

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

### 4.8 ANNEVO (T557): the licence notice, the opt-out and the runner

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
### 4.9 miniprot's alignment of the evidence (T558)

`gene_prediction/miniprot.py` (`run_miniprot`, `funsuite miniprot`). miniprot 0.18-r281 (Li, *Bioinformatics* 39:btad014, 2023; tag `v0.18` of 2025-07-11, commit `671db243f964a68bd724af11cd9964d840f29c43`, MIT) aligns proteins to
the guarded sequence **with splicing, frameshifts and in-frame stops**, which no other tool of Step 0 models (MetaEuk cannot chain across a 1-2 nt frameshift or an in-frame stop, §4.5), as its own process in the helper environment
`funsuite-miniprot` (`workflow/envs/miniprot.yaml`: bioconda's `miniprot` 0.18, `FUNSUITE_MINIPROT_ENV`; `funsuite setup --tools miniprot`, probed by `miniprot --version`). **It is evidence and nothing more:** no alignment is a gene;
the intact-model gate (§5) and T559's combination decide. It reads what `funsuite metaeuk` left in the same `--output-dir` (the pre-selection and MetaEuk's run record, which must be of the same contig and length) and verifies
`miniprot`, `orthodb_pezizomycotina` and `gene_evidence` (`gene_prediction.MINIPROT_TOOLS`); nothing is downloaded.

**The evidence it aligns** (T545 D1, T561 N5): the light set in full (`light_set.faa`, 42,385 proteins) and the OrthoDB proteins of the pre-selection (966 for the first Starship), which are **extracted by id from the installed
partition** in one sequential pass (`extract_orthodb_proteins`; header and sequence kept verbatim in `evidence/miniprot_orthodb_proteins.faa`, in the order of the pre-selection, a missing id or a header whose organism is not the one the id names is a failed run).
*Choice by measurement (2026-10-30, 966 proteins, the 8.27 GB partition, the development host):* the sequential pass takes **5.3 s** (8.27 GB read, 19 MB resident); `metaeuk createsubdb` + `convert2fasta` over the MetaEuk database takes 3.6 s
(2.5 s to find the 966 keys in the 440 MB lookup, 0.5 s and 0.6 s for the two modules; byte-identical sequences). The pass was kept: it reads the partition FASTA that setup pinned by md5, needs no database internals and no temporary
database, and both are seconds beside a miniprot run. A FASTA offset index built at setup would add an asset and a manifest for no gain.

**The commands** (the manual and `--help` of 0.18-r281 and the source at the tag were read; every number is `TOOL_DEFAULTS["gene_prediction"]["miniprot"]`, recorded with its reason in `parameters.options`):

| Command | Options and why |
| --- | --- |
| `miniprot -t N -T 1 -d work/genome.mpi input/<id>.fa` | `-T` is the gate's genetic code (one code for the gate and for the stops a lesion call reads) |
| `miniprot -t N --gff --outs 0.3 -p 0.3 -N 100 --outn 100 -G 10000 work/genome.mpi light_set.faa evidence/miniprot_orthodb_proteins.faa` | `--outs 0.3 -p 0.3 -N 100 --outn 100`: the homology pilot of 2026-10-26 kept 80 of 80 simulated-lesion copies with them and 25 to 36 of 80 with miniprot's defaults (`--outs 0.99 -p 0.7 -N 30`), because a lesion lowers a copy's score. `-G 10000`: the longest intron miniprot may chain (default 200 kb, which lets a chain cross far exons and puts false lesions in reference introns: 52% of the false frameshifts and 81% of the false stops of the pilot). 10,000 nt is MetaEuk's `--max-intron`, 2.9 times the longest CDS intron of truth set v3 (3,478 nt), and what `-I` (`min(max(3.6 * sqrt(length), 10000), 300000)`) gives for every sequence Step 0 accepts (at most 1,192,580 bp). Named explicitly so the record shows it. `-j` (the general `GT..AG` splice model, right for fungi), `-J`, `-F`, `-O`, `-E` are miniprot's defaults |

`--min-intron 1` (a MetaEuk option) appears nowhere; `-t` is the run's `--cpus` and the output does not depend on it (byte-identical at 1 and 4 threads on the first Starship and on the test windows). The index is removed after the run.

**An alignment** (`MiniprotAlignment`) is read from the `##PAF` line and the `mRNA`, `CDS` and `stop_codon` lines miniprot writes for it, and the two descriptions must agree (protein, strand, span, and the counts `Frameshift` / `StopCodon` against the `fs` / `st` tags) or the run fails.
In 0.18's GFF3 **the last `CDS` line already includes the stop codon** (`format.c`: "in GFF3, the last CDS includes stop codon. GTF is different"), as the predictors' CDS do. Its class (`funsuite-heuristic:miniprot-alignment-class`):

| Class | Rule | Used for |
| --- | --- | --- |
| `intact` | no frameshift, no in-frame stop, and at least `intact_min_query_coverage` (0.8, T561 N3) of the reference protein aligned | support and the combiners; the EVM track; candidate models |
| `partial` | clean, but under that coverage | the table only |
| `lesion_called` | flagged, and at least one of its sites is in a lesion call (below) | the gate's lesion input |
| `lesion_unconfirmed` | flagged, and none of its sites is in a call | the table only: neither evidence of intactness nor a lesion call |

**A lesion call** (`funsuite-heuristic:miniprot-lesion-call`) **needs two things.** (1) *The organisms (the card T558):* flagged sites of at least two independent references from different organisms within 10 nt of one another on the same strand
(`lesion_min_organisms` 2, `lesion_window_nt` 10). A single flagged alignment is not a call: on intact RefSeq genes 8.7% (identity at least 0.97) to 25.3% (below 0.3) of single alignments carry a false frameshift or stop, and the intact real window of the tests has one.
An organism is an NCBI taxon id (the light set's `taxon_id`; OrthoDB's organism id `<taxid>_<n>` before the underscore), so three *S. pombe* proteins are one organism and two strains of one species are two (a limit of the rule). Sites of both kinds cluster together, and the sites chain
(a span can be longer than 10 nt). A group of sites with enough organisms is a *candidate*, numbered `LC001...` by position and strand. (2) *The support fraction (T580, the user's decision of 2026-10-30, option B; policy 1.9.0):* the alignments that flag the candidate must be at least
`lesion_min_fraction` (**0.5**, `TOOL_DEFAULTS["gene_prediction"]["miniprot"]`, **provisional until the held-out genomes of T441 calibrate it**) of the alignments of the strand whose span holds it. The denominator counts every alignment of that strand, of any class, whose span holds the whole candidate, flagged or not,
and the alignments that flag a site of it (so it is never under the numerator); the test is the quotient `flagging / covering >= 0.5`, and a fraction of 0 gives the rule of the card T558 alone. The reason: with hundreds of references two organisms flag the same misalignment by chance, and the alignments that span the site without flagging it see no
lesion (on the first Starship the two-organism rule confirmed 19 calls, 14 of them flagged by 0% to 16% of the 45 to 506 alignments that cover them). **A candidate that has the organisms and not the fraction is `lesion_unconfirmed`**, not a call: it keeps its `LC` number (so a confirmed call's number does not depend on the fraction, and the numbers of the calls kept can have gaps),
its sites are in `evidence/miniprot_lesions.tsv` with `status` `unconfirmed_low_fraction`, its `candidate`, its span, organisms, `call_flagging`, `call_covering` and `call_fraction`, and the run record lists it under `lesions.calls_under_fraction`; the gate is given the confirmed calls alone.

**Where a lesion is.** miniprot reports counts, not positions. The positions are read from the alignment's own CIGAR (`cg:Z`) and the sequence (`alignment_sites`): a frameshift is an `F` or `G` operation (its nucleotides); an in-frame stop is a codon of an `M`
or `D` operation, or the codon a phase-1 (`U`) or phase-2 (`V`) intron splits, that is a stop codon of the genetic code (for a spliced codon the site spans the codon and its intron). The walk runs in the alignment's direction (the reverse complement for a `-` alignment) and the
coordinates are converted to 1-based inclusive on the sequence. **The number of each kind found must equal miniprot's own `fs` and `st`, and the walk must consume the whole aligned region, or the run fails** (verified on all 672 alignments of the first Starship, 80 of them on the
minus strand, and on the 66 alignments of the six test windows). The sites of the confirmed calls become the gate's `LesionAlignment` objects (`MiniprotResult.lesion_alignments`, with only the confirmed sites of each alignment).

**Outputs** (under the step's output directory; the formats are in the data dictionary §14.D):

| File | Content |
| --- | --- |
| `raw/miniprot/alignments.gff` | miniprot's own GFF3 (with its `##PAF` lines), unchanged; `raw/miniprot/console.txt`: the commands and miniprot's log |
| `evidence/miniprot_orthodb_proteins.faa` | the OrthoDB records aligned, verbatim from the partition |
| `evidence/miniprot_alignments.tsv` | one row per alignment: `alignment_id contig start end strand target_id set organism_taxon rank identity positive query_length query_start query_end query_coverage frameshifts stop_codons start_distance stop_distance exons score class lesion_calls` |
| `evidence/miniprot_lesions.tsv` | one row per flagged site: `call contig strand start end signal alignment_id target_id set organism_taxon call_start call_end call_organisms call_flagging call_covering candidate call_fraction status`. `call` is the number of the confirmed call and is empty for an unconfirmed site; `candidate` is the number of the group (a call, or a candidate under the support fraction) when it has enough organisms, with its span and organisms in `call_start`, `call_end`, `call_organisms`; `call_flagging` the alignments that flag it, `call_covering` the alignments of the strand whose span holds it (and the ones that flag it), `call_fraction` their quotient (T580); `status` is `called`, `unconfirmed_low_fraction` (enough organisms, under `lesion_min_fraction`) or `unconfirmed_few_organisms` (a group of fewer than two organisms: no candidate, the last four columns empty) |
| `evidence/miniprot_protein_alignments.gff3` | **the EVM track**: the intact alignments, as `EvmUtils/misc/miniprot_GFF_2_EVM_alignment_GFF3.py` of EVidenceModeler 2.1.0 makes them (read at the tag): evidence type `miniprot_protAln`, `nucleotide_to_protein_match`, the exon's identity in percent as the score, miniprot's phase, `ID=<protein>:<rank>`, `Target=<protein> <start> <end>` (the exon's protein coordinates); the stop codon rides in the last exon, as miniprot writes it |
| `candidates/miniprot.tsv` | one candidate per distinct exon structure among the intact alignments that start at a methionine codon (`da` 0) and end at a stop codon (miniprot's `stop_codon` line, joined to the last exon as above), the best alignment naming it (`references`, `organisms` count the others that give the same structure): complete open reading frames the gate may keep |
| `evidence/miniprot.run.json` | the run record (`GenePredictorRun`, role `protein_evidence`, `genes_called` null) |

**Provenance.** `upstream:miniprot@0.18-r281` for the alignments; `funsuite-heuristic:miniprot-alignment-class` and `funsuite-heuristic:miniprot-lesion-call` for the classes and the calls; the record names the options and their reasons, the commands, miniprot's log (version, wall and CPU seconds,
peak resident size), the sha256 of the light set and of the extracted OrthoDB records, the counts, the lesion rule and every call.

**Measured** (2026-10-30, macOS arm64, 10 cores, `funsuite miniprot --cpus 4` after `funsuite metaeuk` on Starship SSB000004.1, *Penicillium roqueforti*, 19,953 bp; 42,385 light-set and 966 OrthoDB proteins; other jobs ran on the host):

| | |
| --- | --- |
| Time | 4 threads: 7.3 to 9.4 s for the run (extraction 5.3 to 5.8 s, indexing 0.04 s, alignment 2.7 to 3.4 s; 7.9 to 10.1 s wall with the start-up and the pre-flight); 1 thread: 18.6 s wall |
| Memory | 0.18 to 0.19 GB resident (miniprot's own report; 194 MB by `getrusage` of the whole run, the extraction included) |
| Alignments | 672 of 668 proteins (592 on the plus strand, 80 on the minus): 493 intact, 16 partial, 163 alignments (24%) with a frameshift or stop (133 frameshifts, 81 stops, 214 sites). **Under the two-organism rule alone (T558): 157 lesion-called in 19 calls, 6 lesion-flagged but unconfirmed. With the support fraction 0.5 (T580): 109 lesion-called in 5 calls (LC001, LC004, LC017, LC018, LC019) and 54 unconfirmed (14 candidates under the fraction, 18 sites of one organism)** (the second line is the same run read again with the rule of T580: no new miniprot run) |
| Candidates | 123 alignments reach a stop codon; **11 distinct complete intact structures**, among them the 6-exon, 2,580-bit locus at 11,146-15,576 that MetaEuk reports (T578) |
| Thread invariance | the GFF3, the tables, the track, the extracted proteins and the candidates are byte-identical at 1 and 4 threads |

*What the calls show* (the `call_flagging` and `call_covering` columns, which T558 recorded before the fraction existed): 14 of the 19 candidates are flagged by 0.4% to 15.6% of the alignments that cover them (2 to 17 references of 45 to 506), one (LC004) by 2 of 4, and 4 by 83% to 100% (LC001: 45 of 45 alignments flag an in-frame stop at 7,805-7,807 on the minus strand, 42 organisms; LC017: 56 of 56 flag
a frameshift at 18,213-18,223 on the plus strand, 50 organisms; LC018: 5 of 5; LC019: 5 of 6). The two-organism rule confirmed both kinds; T580 keeps the five that at least half of the covering references see and leaves the 14 others `lesion_unconfirmed`. Whether LC001 and LC017 are real lesions (a read-through stop, an indel) or a feature of the reference proteins cannot be told from this data.

**Test windows** (`tests/fixtures/gene_prediction/real/miniprot_af293_locus3k/`): the first 3,000 bp of the committed 60 kb fragment of *A. fumigatus* Af293 chromosome 1 (a three-exon locus at 213-2379, 11 of the 16 light-set proteins it hits are from 8 organisms), intact, with the base at 1300
deleted (a frameshift), with CAA -> TAA at 1906-1908 (an in-frame stop), and the reverse complement of each. Real miniprot on the intact window flags one false frameshift (*S. pombe* P79051, one reference: unconfirmed). On the deleted-base window the candidates are LC001 at 1,276-1,295 (6 organisms, 8 of the 11 alignments that span it) and LC002 at 1,306-1,307
(3 organisms, 3 of 11): miniprot places a gap where the alignment scores best, within 24 nt of the base; at the fraction 0.5 (T580) LC001 is the call and LC002 (27%) stays unconfirmed. On the stop window the call is the new codon, 1,906-1,908, flagged by 6 alignments of 4 organisms (6 of 11, 55%). The minus-strand windows give the mirrored calls. With a real geneML model of the gene (63-821, 943-2418) the gate keeps it on the intact window and rejects it on every lesion copy (`internal_stop`), listing one
deferred lesion locus that holds every called lesion; a model cut at the new stop codon (a predictor's answer on the stop copy, 63-821 and 943-1908) is kept and, since T581, flagged `possible_truncation_at_lesion` (case `ends_at_called_stop`: its terminal stop codon, 1,906-1,908, is the site of the called stop), with no deferred locus listed. The frameshift copy has no stop in the shifted frame of that gene, so no predictor's model of it exists; the tests use an ORF derived from the window's own sequence (an ATG at 934 and the first stop in its frame, 1,306-1,308, which holds the called deletion at 1,276-1,295) to show the case `frameshift_in_cds`, on both strands.

**Three paths.** `funsuite miniprot (<sample_dir> | --assembly FILE) --output-dir DIR [--max-sequence-bp N] [--cpus N] [--timeout-min M] [--log-dir DIR]` (the same guard as the predictors; the MetaEuk run must be in `DIR`; exit 1 for a refused input or a failed alignment), the Snakemake
adapter `workflow/scripts/adapters/miniprot.py` (`ToolAdapterFactory`; no rule runs it until the strategy `combined` exists, T559), and the strategy `combined`, which lists `miniprot`, `orthodb_pezizomycotina` and `gene_evidence` among its tools. `timeouts.miniprot` (1440 min) is a hang guard.

### 4.10 starfish's gene families, and BGC Mining's skip (T569)

`gene_prediction/starfish_families.py`; the toolkit `workflow/envs/starfish_toolkit.yaml` (`starfish_toolkit_macos.yaml` on macOS) and `starfish.py`; the skip in `gene_prediction/hand_off.py`, `mining.py`, `consolidation/etl.py`, the
Snakemake rules and the web job's runner. The user's decisions of 2026-10-29 (T568 S1-S7, U23-U31): starfish stays in Step 1; Step 0 also runs it **when asked**; BGC Mining then **skips** it and reads Step 0's result.
All six families are searched, no starfish model is ever written as a gene, `starfish consolidate` is never run, and no gene is made from a domain hit.

**Always on, on every path (T628, board decision 72, D1; it was opt-in under T569).** Step 0 runs starfish's six gene families in every run, as CoreFinder always runs with Step 0 (T614): `funsuite gene-prediction`
(`--starfish` is accepted so that older scripts work, prints a note and changes nothing; no option turns starfish off), the Snakemake rule (`gene_prediction.starfish` is implied by `gene_prediction.enabled`; `starfish: false`
beside `enabled: true` is refused when the workflow is parsed) and the web job (the command it runs, and the launcher says so under the Gene Prediction box: no new box). It is a member of the strategy
(`strategy_members` `starfish`, role `family_finder`: a supporting tool, so the step has not "made" anything with it). `required_tools_for_step("gene_prediction", strategy=...)` lists the `starfish` tool for every strategy
that is run (only the standalone single-predictor commands, which run no step, pass `starfish=False`), and the pre-flight of the CLI, the web job and the Snakemake `onstart` gate also verifies every pinned file of starfish's `db/`
(`verify_starfish_dependencies(families=True)`), not only Step 1's YR pair. A report written before T628 holds no starfish run when it was made without `--starfish`: it loads unchanged, and BGC Mining then runs starfish as it
always did.

**Phase 1, the family loci** (`run_starfish_families(guard, output_dir, *, cpus, limit, required)`, before the genes exist). One upstream `starfish annotate` per family on the guarded sequence, **without `-g`**
(there are no gene models yet), with `-i <family>`: MetaEuk against the family's reference proteins, then the family's profile HMM confirms each model (`hmmsearch --max -E 0.001`). A confirmed model is a family locus
(coordinates, strand, the profile with the lowest full-sequence E-value in `annotate`'s own table, chosen by Step 1's `select_family_hits`, its E-value and score, MetaEuk's score, its protein).

| Family (`-i`) | Profile HMM (`-p`) | Reference proteins (`-P`) |
| --- | --- | --- |
| `tyr` (YR, the Starship captains) | `YRsuperfams.p1-512.hmm` (14 profiles) | `YRsuperfamRefs.faa` |
| `duf3723` | `duf3723.hmm` | `duf3723.mycoDB.faa` |
| `fre` (ferric reductase) | `fre.hmm` | `fre.mycoDB.faa` |
| `myb` (Myb DNA-binding) | `myb.hmm` | `myb.SRG.fa` |
| `nlr` (NACHT, HET) | `nlr.hmm` (two profiles) | `nlr.mycoDB.faa` |
| `plp` (patatin-like phospholipase) | `plp.hmm` | `plp.mycoDB.faa` |

The ten files of the five families join the two YR files in `starfish.STARFISH_ALL_ASSET_SHA256` (sha256 of clone `37a0544`); `funsuite setup --tools starfish` (`bootstrap_starfish`) copies and checks all twelve.

**Each family has its own `-o` directory** (`geneFinder/` for `tyr`, so the layout is a Step 1 run's, and `families/<family>/` for the others). `annotate` treats `<outdir>/metaeukData/<genome id>.fas` as "MetaEuk already **The `metaeukData/` of each run directory is working data (T627):** MetaEuk's input, which `annotate` also copies to the identical `<ome>_<family>.fas` / `.gff` beside it; at the end of phase 1 a layout-2 tree moves every one that has such a twin to `z_work/b_step0_gene_prediction/starfish/<geneFinder or families/<family>>/metaeukData` (recorded as `working_data` in the run record's `parameters`; nothing in phase 2 reads it and the next run clears the directories first), and `funsuite results migrate` does the same for a layout-1 `gene_prediction/starfish/`.
ran" (`main/annotate:101`), so a second family run into the same directory silently re-uses the first family's MetaEuk output and then finds nothing: **measured 2026-10-30 on *A. fumigatus* Af293, where the other four families
found 0 genes in a shared directory and 17 FRE, 12 MYB, 28 NLR and 6 PLP in their own** (DUF3723, run first, found 8 either way). A family in which MetaEuk or the profile finds nothing is a valid answer (`annotate` dies at its
`hmmsearch` on the empty FASTA, `bin/starfish` exits 0; the wrapper's no-YR-gene check is reused), recorded as zero loci.

**Phase 2, the captain calls** (`call_starfish_captains`, run by `finish_step(starfish=...)` once the genes are final, tagged and written; `link_loci_to_models` is the overlap rule). Captains are named **as Step 1 names them**
(the user, 2026-10-29: "step 1 run starfish for this task and step 0 should do the same"), with Step 1's pieces:

1. The captains are the YR loci (T634, board decision 74, the user's decision of 2026-11-01: on a Starship sequence, Step 0's output, a starfish YR call is a **captain**; on a whole genome, BGC Mining's own starfish run, it stays a **candidate captain**, because one genome delimits no element. One helper decides, from `metadata.input_from_step` alone: `captain_words.py` for BGC Annotate's class label and the reconciliation's sentences, `captainWords` in `web/src/utils/captainOrientation.ts` for the web). A YR locus that a kept Step 0 model overlaps **on its strand** is that model (the largest overlap, then the lowest start, then the lowest locus tag;
   `TOOL_DEFAULTS["gene_prediction"]["starfish_captain_link"]["min_overlap_bp"]`, 1, bedtools intersect's rule; `funsuite-heuristic:starfish-locus-overlap`): `gene_origin` `existing`, Step 0's coordinates and locus tag.
   A YR locus no kept model overlaps is starfish's own YR protein there: `gene_origin` `predicted`, `gene_id` `tyrN`, starfish's coordinates. **It is never written as a gene** (a YR locus Step 0 did not model is what
   T570's uncurated feature registers; the lack of a model is T559/T565's to repair).
2. `starfish sketch` (`-m` `starfish.STARFISH_DEFAULT_SKETCH_MERGE_BP`, 10,000, Step 1's) groups them into neighbourhoods on a GFF of Step 0's final models, read from Step 0's GenBank by
   `starfish.build_starfish_inputs` (the code that reads Step 1's input), plus the starfish YR models of the empty loci appended verbatim.
3. The family search is `hmmsearch` with `starfish.STARFISH_FAMILY_HMMSEARCH_OPTIONS` (`--noali --notextw -E 0.001 --max`) of the captain proteins (Step 0's translations, or starfish's at an empty locus) against the 14
   profiles of `YRsuperfams.p1-512.hmm`, parsed by `consolidation.parsers.starfish.select_family_hits`: the lowest full-sequence E-value, none above 0.001 (`captain_family` `null`). **One search, one parser, for both steps.**
4. The captains are read back by `StarfishParser.parse_candidate_captains` from a run directory that has Step 1's layout, and written to `report.starfish_captains` as `StarfishCaptain`.

The run directory `<output>/starfish/` is therefore a **single-genome run Step 1's parser reads unchanged** (`funsuite_starfish_run.json` with `scope: "single-genome"`, `input/`, `geneFinder/`, and `families/<family>/`). The two
files FunSuite writes where `annotate -g` would (`<genome>_tyr.filt_intersect.ids` and `.new2overlap.ids`) say so in the manifest (`captain_linking`). Evidence table: `evidence/starfish_family_loci.tsv` (T570's
`family_loci.tsv` adds the choice and the uncurated domains). The report block is `StarfishStepRecord` (data dictionary §14.AA), the run record a `GenePredictorRun` `starfish` (`family_finder`); a phase that fails is a failed
run (`reasons`), the step `degraded`, and no block is written.

**The toolkit: the latest MetaEuk, HMMER and bedtools in both steps (U28, T568 S6).** MetaEuk 7.bba0d80, HMMER 3.4 and bedtools 2.31.1 (starfish 1.1.0's own scripts, clone `37a0544`). The `egluckthaler::starfish` package pins
MetaEuk 6.a5d39d9, HMMER 3.3.2 and bedtools 2.30.0 exactly, so on every platform the helper env installs the package's other run requirements with the latest three and replays the package recipe's `build.sh`
(`starfish_toolkit.post-deploy.sh`, `starfish_toolkit_macos.post-deploy.sh`); `funsuite setup` rebuilds an older env (its spec fingerprint changed). **The chain runs with them (measured 2026-10-30, macOS, osx-64
under Rosetta 2):** *A. fumigatus* Af293 with its gene models and from the FASTA alone gives the 15 candidate captains of `tests/fixtures/starfish` with the same names, coordinates, origins, families and E-values (`annotate`'s
`.filt*` files and `sketch`'s BED identical up to Perl's hash order; one family bit score differs by 0.1: 554.1 against 554.2, HMMER 3.4), and the Starbase Starship SSB000002.1 gives byte-identical `.filt.fas`, `.filt.gff`
and `--tblout` rows with MetaEuk 6 and 7. So **no fallback to MetaEuk 6 was needed**; if the chain ever fails with the latest, both steps go back to 6.a5d39d9 and the failure is recorded (never mixed). **Linux and the Apptainer image (T583, measured 2026-10-30, linux/amd64 container on the macOS host):** the Linux spec and its post-deploy script (the recipe's `build.sh` with the env's g++ 16.2.0) built the toolkit, and `workflow/containers/starfish.def` now builds it inside the image (`%files` copies `starfish_toolkit.yaml` and its post-deploy script, so the image and the host share one spec; Miniforge base pinned by digest; Apptainer 1.5.4, 4 minutes). `funsuite starfish` inside that image on Af293, with its gene models and from the FASTA alone, gave the 15 candidate captains of `tests/fixtures/starfish` (`.bed`, `.mat`, `.old2new.ids`, `.filt_intersect.gff` and the FASTA-only `.filt.*` files byte-identical, the other annotate files identical up to line order, the `--tblout` rows identical, the parsed captains identical including family and E-value), and its manifest records starfish 1.1.0, MetaEuk 7.bba0d80, HMMER 3.4 and bedtools 2.31.1. `setup_tools.check_image_health` runs the four programs in the image and refuses any version other than `starfish.STARFISH_TOOLKIT_VERSIONS` (the host toolkit's pins), so the image never mixes versions with the host.

**BGC Mining skips starfish and reads Step 0's run.** `resolve_hand_off` reads the report's `starfish` block (`starfish_hand_off`): the block must record the report's own input (the file's sha256 and the sequence's) and
`starfish/funsuite_starfish_run.json` must have the sha256 the block recorded; then `HandOff.starfish` names the run directory, and
`funsuite bgc-mining --from-gene-prediction`, `funsuite consolidate --from-gene-prediction` and the Snakemake `bgc_consolidation` rule skip starfish (no `starfish` tool run, no pre-flight of its toolkit, `starfish_mining` not planned)
and `consolidate_sample(starfish_dir=...)` reads the captains from that run with `StarfishParser`, the parser of a run of its own. A record that does not match (another input, an edited manifest, no block) is **not an error**:
`HandOff.starfish` is `None` with the reason (`starfish_not_reused`), BGC Mining logs it and runs starfish as it always did. The report records `metadata.starfish_from_step` `gene_prediction`, `metadata.starfish_run_sha256` and
`metadata.tool_runs.starfish` (`ran_in_step`, `run_dir`, the sentence `skipped in BGC Mining ...`); the step status lists starfish as `answered` and says so; the web job's starfish card is `bypassed` with the same words
(`pipeline_runner.starfish_skipped_words`). The captains are carried even when `--tools` did not list starfish. A `starfish/` directory of an earlier BGC Mining run in the sample is not read then. Step 2 reads the same records
(`context_ingest`): with Step 0's run the captain gene is Step 0's own gene (`coord_source` `Step 0 gene model`), no overlap renaming is involved, and a `predicted` captain is no gene of a BGC (no `starship_captain` row).

**The hook for the combined strategy (T559) and the family-domain choice (T570).** The combination calls `run_starfish_families(guard, output_dir, cpus=, limit=, required=False)` once (it needs only the guard and runs before
the combination) and passes the result to `finish_step(..., starfish=result)`; the captain calls follow on the genes it keeps. `StarfishFamiliesResult.loci` are the family loci (`FamilyLocusRaw`, with starfish's protein) and
`link_loci_to_models(loci, kept)` is the one rule of "a locus no kept model overlaps on its strand is empty". Captain calls are made on the final genes only, so any repair of a YR locus the combination makes (a
projection, a host model) changes `gene_origin` from `predicted` to `existing` by itself.

**Measured on the Starbase Starships (2026-10-30, geneML + `--starfish`, MetaEuk 7.bba0d80 / HMMER 3.4 / bedtools 2.31.1, 4 CPUs, ~40 s each).** SSB000002.1 (Prometheus, *P. flavigenum*, 32,787 bp): 2 family loci, `tyr`
at 1,532-3,783 (+; MetaEuk score 264) confirmed by `prometheusFam` (E 1.6e-33, score 102.1) and `nlr` at 18,386-19,180 (-; NACHT, E 2.2e-8), which lies on the kept gene `SSB000002.1_g00050`. **geneML modelled no gene at the YR locus**, so the captain is starfish's
own protein: `tyr1`, `predicted`, `prometheusFam`; BGC Mining reads the same record. SSB000004.1 (Hephaestus, *P. roqueforti*, 19,953 bp): no locus of any family, so no captain (starfish 1.1.0 finds no YR gene with MetaEuk 6 or 7);
miniprot of the YR references finds a degraded copy there (981-2,352 +, 5 frameshifts, 2 stops), the lesion case of T544 D7.

**The Starship components (T628, board decision 72; data dictionary §14.AJ).** After the genes are final and the captain calls are made, `finish_step` writes one `StarshipComponent` for each locus of starfish's six
families (`gene_prediction/starship_components.py`, `build_components`): T570's family locus (`family_loci.build_family_loci`: starfish's loci and the Pfam 38.2 hits of the family merged per strand, numbered
`FL001` ...), joined, never re-derived, to what Step 0 already computes: the profiles that hit it (starfish's own and Pfam's, each with its score and E-value), **the kept gene that overlaps it on its strand** (`link_loci_to_models`:
the one rule of "empty"; none = no gene model), **the share of the family HMM that gene's protein covers** (T570's `HmmScorer`: `hmmsearch --max` at a fixed Z, the best of the family's HMMs, starfish's profile file and the Pfam
entries), for a YR locus **phase 2's captain call** (`captain_call` `called`, with Step 1's family search: `captain_family`, its score and E-value, `null` with `called` = a captain with no family hit; `not_called`: starfish answered
and called none there, the Pfam DUF3435 hit alone is a captain-family domain, never a captain call) and **miniprot's called lesions**. Every starfish YR call is a captain and none is "the" captain.

**The state** is one ordered rule, `funsuite-heuristic:starship-component-state` (rule version 1; the user's decision of 2026-10-31, D3): 1. `remnant`: family domain hits and no kept gene on the strand (T570's uncurated domain);
2. `disrupted`: a *called* lesion (a frameshift or an in-frame stop that at least two organisms and `lesion_min_fraction` of the covering alignments flag, §4.9) lies **in the gene's CDS, in one of its introns or at its terminal stop
codon** (`gate.lesion_placements`: the sites with their call ids and where they are; a stop the aligned protein's own intron splits is read at its two ends, which are not the model's coding bases, and is not placed);
3. `truncated`: the protein covers less of the family HMM than `TOOL_DEFAULTS["bgc_annotate"]["starship_min_domain_coverage"]` (0.5, provisional until T441: **the one floor** Step 0 and BGC Annotate share, recorded as
`coverage_floor`); 4. `intact`. `state_reasons` say why in words and ids. A run whose miniprot did not answer has no lesion calls: `lesions_assessed` is `false`, no gene is `disrupted` and the reasons say so. If the family HMMs cannot be
read, no component is recorded (`starship_components` `null`, `metadata.starship_components` `{"state": "failed", "reason"}`): a state that was not measured is never written. Outputs: `evidence/starship_components.tsv`, the report's
`starship_components`, `<sample>.starship_components.tsv` and the component attributes of the final GenBank and GFF3 (a remnant is an uncurated `misc_feature` / `protein_hmm_match` with its state, never a gene).

**Measured on the real run `SSB000756.1` (the 62,273-bp *A. fumigatus* Starship, 2026-10-31; the kept Step 0 outputs of the user's run, starfish phase 1 in 23 s at 4 CPUs).** starfish's own profiles find: `tyr` 2 loci (both `prometheusFam`), `myb` 1
locus (59,759-61,069, minus strand, `Myb_DNA-binding`, score 17.8), and none of `duf3723`, `fre`, `nlr`, `plp`. Components: `SC001` `tyr` `SSB000756.1_g00010` **intact** (coverage 1.0 of DUF3435, captain `prometheusFam`);
`SC002` `tyr` `SSB000756.1_g00210` **disrupted** (captain `prometheusFam`; called lesion `LC027`: an in-frame stop at 36,086-36,088, a frameshift at 36,071-36,072 and 36,109 and a stop at 36,173-36,175, all inside the gene's own
intron 36,048-36,197, i.e. the predictor spliced around the stop; domain coverage 0.5611 of starfish's `clade1` profile: 0.5048 against the Pfam entry alone, which is what the earlier run without starfish measured);
`SC003` `myb` `SSB000756.1_g00350` intact (coverage 0.9565). Seven of the 35 genes (g00090, g00110, g00210, g00240, g00250, g00270, g00340) carry `lesion_in_intron`.

### 4.11 The strategy `combined` and its consensus (T559)

`gene_prediction/strategies.py` (`run_combined_strategy`), `combine_tsebra.py`, `combine_evm.py`, `rescue.py`; `funsuite gene-prediction` (the default `--strategy combined`) and the config key `gene_prediction.strategy`. One tool runs at a time; the step needs 16 GB of RAM or more (the peak of the whole run is MetaEuk's 7.7 GiB).

**The order of the stages** (T561): (1) the five ab initio predictors one after the other (geneML, Tiberius, Vipsania, Helixer, ANNEVO unless the user opted out at setup), each a non-required run: one that fails is recorded and the step is `degraded`; (2) MetaEuk, then miniprot (§4.5, §4.9; protein evidence, never genes), then, with `--starfish` (opt-in, T569, §4.10), starfish's six gene families (evidence; `finish_step` makes the captain calls once the genes are final), and, in every run, **the Pfam domain scan of the DNA** (T567, §5a *As built (T567)*: evidence; `finish_step` merges the hits into domain loci once the genes are final); (3) **the intact-model gate on each predictor's candidates on its own** (§5): the consensus and the rescue choose among intact models only, and every rejection is kept in `rejected_models.tsv`; (4) **the consensus**: TSEBRA (`combined`) or EVidenceModeler (`combined_evm`), the one tool the strategy cannot do without (`required`: its failure fails the step and no gene file is written); (5) the host-model step (T564, with `--use-host-models`: the host models are fetched, lifted and judged) and **the curation of the consensus with the intact host models** (T565, §5a: retrieval, confirmation, correction, conflicts; what it decides is protected from the rescue); (6) **the rescue and the choice of one model per locus** (below), which adopts nothing that overlaps a curated model; (7) **the related-species projection** (T566, §5a *As built (T566)*: intact projections of related species' proteins adopted in the loci that are still empty); (7b) **the family-domain choice** at the loci of starfish's families (T570, §5a *As built (T570)*: the gate-passing candidate with the most complete family domain, repaired projections included); (8) the final gate with miniprot's lesion calls (§5), the locus tags and the files (§6).

**TSEBRA v1.1.2.5** (Gabriel et al., *BMC Bioinformatics* 22:566, 2021; tag `v1.1.2.5` = `c87ba3a82df40953d2a9bc19f770b676ad389949`; **Artistic License 2.0**: `bin/LICENSE.txt` of the release, the README's *Licence* section and bioconda's package metadata; GitHub's detector reports no licence, which is why the cards say "no licence file") from bioconda's noarch package in `funsuite-tsebra` (`workflow/envs/tsebra.yaml`, `FUNSUITE_TSEBRA_ENV`, `funsuite setup --tools tsebra`), as its own process (`tsebra.py -g <gene sets> -e <hints> -c <cfg> -o <gtf> -s <scores>`, `PYTHONHASHSEED=0`).
- *Gene sets:* one GTF per predictor of its gate-kept models, with `start_codon` and `stop_codon` lines written explicitly: TSEBRA 1.1.2.5 does not derive them (`Transcript.find_start_stop_codon` of `genome_anno.py` creates the empty lists and then tests for their absence, so its fallback adds nothing).
- *Hints:* `intron`, `start` and `stop` hints of the **intact** miniprot alignments, `src=P` and `mult` the number of alignments that give the same hint (`funsuite-heuristic:miniprot-hints`). The upstream converter `tomasbruna/miniprothint` (commit `07cc5abe7fb83d4cbf98a3342e8423beefa81c99`, Artistic License; GitHub reports no licence either) was **not used**: it reads `miniprot --aln` scored by a second program (`miniprot_boundary_scorer`, built from source) and applies BRAKER's thresholds, where Step 0 already has the alignments it classified in one run.
- *Configuration:* TSEBRA's own `config/default.cfg` (sha256 `3ff8d0da...`) as `TOOL_DEFAULTS["gene_prediction"]["combined"]["tsebra"]`: no value is FunSuite's. With it a multi-exon transcript needs every intron supported (`intron_support` 1.0; `stasto_support` 2 cannot be reached), a transcript without introns is always kept, and between overlapping supported transcripts the better scores win (`e_1`..`e_4`). `--score_tab` gives four values per transcript (the header names six, the rows hold the four of `features.py`).
- *Measured:* the real run reproduces byte for byte (an integration test) on the recorded gene sets and hints of Starship SSB000004.1; 0.2 s.

**EVidenceModeler 2.1.0** (Haas et al., *Genome Biology* 9:R7, 2008; tag `EVidenceModeler-v2.1.0` = `8eb4fec90f1c01c8e8f97ebb0e745bd9832634fa`; BSD-3-Clause) from bioconda in `funsuite-evm` (`FUNSUITE_EVM_ENV`, `funsuite setup --tools evm`), the strategy `combined_evm`. The inputs are the five predictors' gate-kept models as EVM's gene GFF3 (column 2 the predictor), MetaEuk's and miniprot's protein tracks (§4.5, §4.9: types `metaeuk_protAln` and `miniprot_protAln`) and a weights file (T561 N6): `ABINITIO_PREDICTION` weights are the gene-level precisions of benchmark v1 (Tiberius 0.394, ANNEVO 0.391, Vipsania 0.340, geneML 0.312, Helixer 0.191) and both `PROTEIN` tracks 0.394, the highest. The programs of `EvmUtils/` run one by one as the driver of 2.1.0 runs them (partition, write commands, run the list, recombine, convert) and **the list is run by `xargs -P` where the driver runs ParaFly: bioconda's osx-arm64 package ships a Linux ELF as `plugins/ParaFly/bin/ParaFly` (`cannot execute binary file`) beside a native `bin/ParaFly`**; ParaFly only runs the listed commands, and native ParaFly, `xargs -P 4` and a serial `sh` give byte-identical output on EVM's own example (an integration test). EVM's models are new models: they go through the gate like a predictor's. `segmentSize` 100,000 and `overlapSize` 10,000 are EVM's documented example values.

**The rescue and the choice of one model per locus** (`rescue.py`, `funsuite-heuristic:supported-rescue`; T561 N3 relaxed, T584 option B; the numbers are `TOOL_DEFAULTS["gene_prediction"]["combined"]["rescue"]`). Two models *overlap* when they share a coding base on one strand; two predictors *agree* when the coding bases they share **in the same reading frame** are at least 0.5 of each CDS; an intact miniprot alignment *supports* a model when it shares the frame and every intron inside the overlap and at least 0.5 of the shorter CDS. A model's *support* is the number of predictors that agree on it plus one if any intact alignment supports it (hundreds of references are one line); it is *supported* with two agreeing predictors or an intact alignment. One greedy choice runs over the consensus models and the pool models the consensus did not select, in this order of preference: supported, more support, the longer CDS, a consensus model (it wins a tie), the lower start, the predictor's place in the strategy and the candidate id. So (a) **a model from one predictor that no other predictor's model overlaps is kept where the consensus left the locus empty, flagged `single_source`** (the user's rule of 2026-10-29: "if not overlap with other predictions, one predictor is sufficient to keep"); (b) where models overlap the best-supported one wins; (c) **a consensus model is displaced by an overlapping pool model that ranks higher** (the user's answer of 2026-10-30, T584 option B: TSEBRA kept a 255-nt Helixer fragment at 7169-7423 of SSB000004.1 whose full 1,536-nt model three predictors and three intact alignments support, blocking it; the full model is now kept and the fragment is listed). A model that has the very CDS structure of a kept one is another predictor's copy of that gene (`sources` names it) and is not listed as unsupported; the other losers are `unsupported_candidates.tsv` (the model, the kept model it lost to and the reason). The answer does not depend on the order the models arrive in (a test). The first real run of `combined_evm` found that EVM's `write_EVM_commands.pl` refuses a relative `--weights` path ("must be specified by the full path"; the driver absolutises it): FunSuite now passes the full path.

**What a gene records** (§7): `sources` (every predictor with this very structure), `support.predictors_agreeing` (the predictors with this very structure), `support.protein_alignments_intact` (intact alignments that support it), `support.protein_alignments_lesion` (lesion-called alignments that overlap it), the flag `single_source`, and, for a model the rescue adopted, a `curation` record (`single_source` or `supported_rescue`, with the reason and, where it replaced a consensus model, which). A gene a host model decided or agrees with also carries `curation` (`host_recovered`, `host_corrected`, `host_confirmed`, `host_model_conflict`) and `host_source` (§5a), and the same two GFF3 attributes. `metadata.combination` records the stages, the rescue numbers, per-predictor gate counts, what the consensus selected, what was kept by stage and kind and the table `candidates/combination.tsv` (every model judged, with its support and what became of it: `kept_consensus`, `kept_rescue_single_source`, `kept_rescue_supported`, `kept_curation_host_recovered`, `kept_curation_host_corrected`, `same_as_kept`, `lost_consensus`, `lost_rescue`, `lost_curation`, `undecided`) and, from T565, `curation` (the state, the numbers, what the curation decided).

**Measured** (2026-10-30, macOS arm64, 10 cores, 32 GB, `funsuite gene-prediction --strategy combined --cpus 4` on Starship SSB000004.1, *P. roqueforti*, 19,953 bp, one tool at a time, the resident size of the whole process tree sampled every 2 s): 427 s wall, **peak 7.8 GiB (MetaEuk, at 413 s)**. By stage: geneML 16 s (8 transcripts, 7 intact), Tiberius 8 s (6, 6), Vipsania 41 s (5, 4), Helixer 6 s (10, 6), ANNEVO 17 s (5, 5), MetaEuk 325 s (974 calls, 966 OrthoDB proteins), miniprot 8 s (672 alignments, 493 intact, 5 lesion calls), TSEBRA 0.1 s (7 of 28 transcripts selected with 77 hints), the rescue under 0.1 s. **9 genes kept** (4 by TSEBRA, 2 single-source and 3 supported by the rescue; 11 further models are another predictor's copy of a kept gene, 8 intact models were not kept), 6 candidates rejected by the gate. Against one predictor alone: geneML 7 intact genes, Tiberius 6, Vipsania 4, Helixer 6, ANNEVO 5. The locus 7169-8815 is the full 1,536-nt model (Tiberius and ANNEVO; support from 4 predictors and 3 intact alignments), not TSEBRA's 255-nt Helixer fragment. `combined_evm` on the same input (MetaEuk's recorded output, every other stage real): EVM 0.5 s, 6 consensus models, 9 genes kept.

## 5. Intact-model gate (`gene_prediction/gate.py`, pure) **[T544, T551]**

> **As built (T551).** The user's scope: only intact protein-coding models are written; pseudogenes and degraded models with an internal stop or a
> frameshift are for a later module (D10). `apply_gate(candidates, sequence, params, lesions=())` judges every candidate on the one guarded
> (upper-case) sequence and starts no tool, reads no file and writes none. `check_candidate` judges one.

Every value is `TOOL_DEFAULTS["gene_prediction"]["gate"]` (a constant of the code: no option sets it) and the Step 0 policy version that records
them is `policy_version` (T546 made 1.0.0 with the guard alone, T562 1.1.0 with the evidence sets, T551 1.2.0 with this gate, T564 1.3.0 with the host-model step; later cards raised it as their numbers and rules changed, up to 1.9.0 with T580's lesion-call support fraction, 1.10.0 with T581's two cases of the lesion flag and 1.13.0 with T565's host-model curation; the values below have not changed since 1.2.0):

| Value | Decision | Meaning |
| --- | --- | --- |
| `transl_table` 1, `start_codons` `["ATG"]` | D5 | the genetic code, and the start codon a complete model begins with; the stop codons are the code's (TAA, TAG, TGA) |
| `min_intron_nt` 20 | D3 | the 0.5 % quantile of the 3,521 introns of truth set v3 |
| `splice_classes` `["GT-AG", "GC-AG", "AT-AC"]` | D4 | read from the sequence, donor then acceptor in the transcript's orientation |
| `keep_boundary_partial` true | D2 | a model cut by the sequence's end is kept as partial |
| `allow_ambiguity_codes` true | D8 | an IUPAC codon is allowed and flagged |
| `transcripts_per_gene` 1 | D1 | one representative transcript per gene (isoforms are not built; another value is a `ValueError`) |

**The rules, in the order a candidate is judged.** Every rule that fails is recorded; the first is the `rule` of the rejection in
`rejected_models.tsv` and the report, the others are named in its `reason` ("Also broken: ..."). `GATE_RULES` lists the ids.

| Rule | Rejects a candidate when |
| --- | --- |
| `phase_mismatch` | the GFF3 phase a tool wrote for a CDS part is not the phase the lengths of the parts before it imply (a frameshift at an intron). A part whose phase the tool wrote as `.` is not judged. |
| `no_start_codon` | the 5' end is complete (phase 0) and the first codon is not ATG, or the CDS begins inside a codon (phase 1 or 2), and in both cases the sequence is not cut there (see *partial*) |
| `internal_stop` | a stop codon of the code lies before the last codon (the value names the first residue and how many) |
| `no_stop_codon` | the CDS ends without a stop codon in frame and the sequence is not cut there |
| `frame_not_multiple_of_3` | the CDS length after `codon_start` is not a multiple of three (the value gives the extra bases) and the sequence is not cut there |
| `boundary_partial` | only when `keep_boundary_partial` is false: the model is cut by the sequence's end |
| `intron_too_short` | an intron between two CDS parts is under `min_intron_nt` (the value is the shortest one and where). Parts with nothing between them are one stretch of CDS, not an intron. |
| `splice_site_class` | an intron is not one of the accepted classes (the value is the first such class and where) |
| `translation_failed` | the protein cannot be derived the way every later step derives it: `genome_io.derive_cds_translation` on the location the writers use, with `/codon_start` and `/transl_table` (fewer than one codon, a strand unknown, a protein of `X` alone) |

Then, among the intact candidates:

| Rule | Rejects |
| --- | --- |
| `non_representative_transcript` | a transcript of a gene whose representative is another: the **first-ranked intact** transcript of the gene, in the predictor's own order (below). The value is its rank (`rank 2 of 3`). |
| `same_strand_overlap` | the model that shares a coding base on the same strand with a longer CDS (ties: the earlier start, then tool and candidate id). A gene inside an intron of another, or on the other strand, is no overlap. The reason names the model it lost to. |

**A model is partial only where its ORF runs off the end of the sequence (D2).** A model is cut at its 5' end when the sequence has no room for
the bases the model lacks: with phase 0 and no ATG, fewer than three bases lie before the CDS; with phase `p` (1 or 2), fewer than `3 - p` do. It
is cut at its 3' end when the sequence has no room for the rest of the last codon (`3 - r` bases for `r` extra bases) or for a stop codon (three).
Anywhere else the same shape is a rejection (`no_start_codon`, `no_stop_codon`, `frame_not_multiple_of_3`). A partial model has `partial_5` / `partial_3`
in the report, `codon_start` 1, 2 or 3 and the flag `boundary_partial`, and its files mark it (§6). On the minus strand the 5' end is the high coordinate.

**The representative transcript (D1).** geneML 1.3.2 orders the transcripts of a locus by the length of their CDS (longest first), then by score,
and numbers them `<gene>_mRNA1`, `_mRNA2` ... in that order: `_mRNA1` is its `PRIMARY` (`geneml/produce_genes.py`, `assign_transcripts_to_genes`: "Ensure
primary is first by sorting transcripts by CDS length (desc), then by score (desc)"; `geneml/types.py` `Gene.__post_init__`: "First transcript always denotes the
primary splicing type"; read in the wheel of 1.3.2 on 2026-10-29). So the predictor's own first rank is the longest CDS, not the highest score. The
gate takes, for each gene (the candidates that share a tool and a `gene_id`, in the order the tool wrote them), the **first transcript that is intact**.
When that is not the first-ranked one (the primary is defective and another transcript is intact) the gene is kept with the intact one and the report
counts it (`metadata.gate.representative_not_first_rank`, and the model's `rank` in the gate's result); a gene none of whose transcripts is intact is
lost, each transcript with its reasons. Tiberius writes one transcript for each gene.

**Ambiguity codes (D8).** A codon with a base other than A, C, G or T is allowed and the model is flagged `ambiguous_residues`. The residue is what
Biopython's standard table gives, which is what every later step derives: `X`, or the one residue every resolution of the codon gives (`GCN` is alanine), or
`B`, `Z` or `J` for a two-residue ambiguity. (The decision text says "translate to `X`"; the flag is set by the codon's bases, not by the residue.)

**Lesions (D6, D7, T581).** Protein alignments that flag a *called* lesion (T558's miniprot, after the organisms and the support fraction of §4.9) are an input of the gate, `LesionAlignment` objects (span, strand, and
the sites they flagged). The alignments of a strand that overlap one another are one *consensus*. A kept model is kept, with no change to its coordinates, protein or locus tag, and flagged `possible_truncation_at_lesion` in three cases (`gate.LESION_CASES`, `gate.lesion_cases`; no model is dropped and no feature is added; the report's text is unchanged):

| Case | Rule | Decided |
| --- | --- | --- |
| `lesion_beyond_cds` | a consensus on the model's strand spans the model, and a flagged site lies outside the model's CDS span but inside the consensus: the model stops short of it | T544 D6, option A, positional rule (built in T551) |
| `ends_at_called_stop` | the model's terminal stop codon is the site of a called in-frame stop: the site is exactly the last three coding bases of the model (the high end of its last segment on the plus strand, the low end of its first on the minus strand; for a stop codon an intron splits, the codon and the intron between its bases, as miniprot reads the site). A predictor ends the gene at the stop codon a lesion created and the references continue past it, so the consensus need not span the model. A model with no stop codon (`partial_3`) has no terminal stop | T581, option B, 2026-10-30 |
| `frameshift_in_cds` | a called frameshift shares a base with a coding segment of the model (a frameshift in an intron of the model is not inside its CDS): a predictor followed the shifted frame to the first downstream stop | T581, option B, 2026-10-30 |

**`lesion_in_intron` (T628, board decision 72, D3).** A fourth rule has a flag of its own: a kept model that holds a *called* frameshift or in-frame stop **wholly inside one of its own introns** (the predictor spliced around the
lesion; the model's CDS never reads it) is flagged `lesion_in_intron`, whatever the consensus, on every kept gene and not only on a Starship component (`gate.lesion_placements`, `gate.FLAG_LESION_IN_INTRON`; no model is dropped, decision 65's D6 and D7
stand; the policy version is 1.18.0).

A consensus on which no kept model of its strand lies is a *deferred lesion locus*, listed in the report's `deferred_lesion_loci` as "uncalled" and never written as a feature (D7); a locus a kept model lies on is not listed whatever the flag, so a lesion is told once, on the model (T581 option C, which would also list it as a locus, was not chosen). Since T558 `funsuite miniprot` feeds this input (§4.9: the sites of the lesion calls, as `MiniprotResult.lesion_alignments`); the rules are tested on synthetic alignments (`tests/test_gene_prediction_gate.py`, `TestTheLesionAtTheModel`) and on the real calls of miniprot on lesioned copies of an *A. fumigatus* locus (`tests/test_gene_prediction_lesions.py`). Two limits found on that data were decision cards: a lesion call confirmed systematic misalignments when hundreds of references cover the site (T580, decided 2026-10-30: a candidate call also needs `lesion_min_fraction` 0.5 of the covering alignments to flag it, policy 1.9.0, §4.9), and a model that ends at the stop codon a lesion created, or that holds a called frameshift, was not flagged because the lesion lies inside its CDS (T581, decided 2026-10-30: the last two rows, policy 1.10.0).

**Measured on real predictor output** (recorded CDS structures of geneML 1.3.2 and Tiberius v2.0.9, 2026-10-29; `tests/test_gene_prediction_identity_roundtrip.py`):

| Sequence | Predictor | Candidates | Genes | Kept | Rejected |
| --- | --- | --- | --- | --- | --- |
| *A. fumigatus* Af293 chromosome 1, 200,001-260,000 (60 kb) | geneML | 36 | 22 | 22 | 14 `non_representative_transcript` |
| the same | Tiberius | 14 | 14 | 13 | 1 `intron_too_short` (g2_t1, minus strand, an intron of 19 nt at 11328-11346) |
| Af293 chromosome 6, 2,330,001-2,390,000 (60 kb, the gliotoxin cluster) | geneML | 31 | 24 | 24 | 7 `non_representative_transcript` |
| Starship SSB000004.1 (19,953 bp, *P. roqueforti*, Hephaestus) | geneML | 8 | 7 | 7 | 1 `non_representative_transcript` |
| Starship SSB000002.1 (32,787 bp, *P. flavigenum*, Prometheus) | geneML | 7 | 7 | 7 | none |

None of those models was partial, ambiguous or rejected for a stop, a frame, a splice class or an overlap.

## 5a. Host-model curation and rescue (`gene_prediction/curation.py`, `rescue.py`, pure) **[T561 N2, N3]**

> **Built: the host models (T564, below), the curation of the consensus with them (T565, *As built (T565)* below, items 1-4 of the list), the rescue (T559, §4.11, item 5), the related-species projection (T566, *As built (T566)* below, item 6), the Pfam domain scan with its domain loci (T567, *As built (T567)* below) and the family-domain choice, the repaired projections and the uncurated starfish-family domains in the final feature files (T570, *As built (T570)* below, items 7 and 8).**

### As built (T564): the host-genome models from NCBI at run time

**The decided exception.** The user decided on 2026-10-29 (T561 N1, U14) that the host genome's gene models are fetched from NCBI **at run time**: it is the one exception to
"no download at run time" (every program is still installed by `funsuite setup`; `funsuite setup --tools minimap2` installs minimap2 2.31 and GenomeTools 1.6.6 in
`funsuite-minimap2`). The exception is bounded (`gene_prediction/ncbi_fetch.py`):

- **cached**: one file per request under `~/.cache/funsuite/ncbi/` (`FUNSUITE_NCBI_CACHE_DIR`; else `$XDG_CACHE_HOME/funsuite/ncbi`), keyed by the accession.version
  (a search by name: the name), with a `.meta.json` beside it (URL, date, bytes, sha256). A cached file is read again only when its sha256 matches; it never expires;
- **recorded**: `host_models.fetches` lists every request or cache hit (URL, accession.version, kind, date of the original retrieval, bytes, sha256, `cached`);
- **loud on failure**: an unreachable network, an HTTP error, an answer that is not the record asked for and (with `--offline`) a cache that lacks the entry are all
  `host_models: unavailable (<reason>)`; the `host_curation` run record is `failed` (a supporting tool) and the step `degraded`, with the reason in its status;
  an outage stops the lookup (the next source would meet the same outage);
- **polite**: the one `NuccoreClient` of T491 (`ncbi_nuccore.py`): at most one request every 0.4 s (2.5 a second; E-utilities allow 3 a second without a key, the Datasets
  API 5, read from its `x-ratelimit-limit` response header on 2026-10-29), a few attempts with a back-off on a busy server, `tool=FunSuite-BGC-NP`, and `email` /
  `api_key` only when `FUNSUITE_NCBI_EMAIL` / `FUNSUITE_NCBI_API_KEY` (else `NCBI_API_KEY`) are set; the key is never in a recorded URL;
- **`--offline`** (`gene_prediction.offline`, T552) makes no request: the cache is read. A run first made online replays offline, byte for byte.

**The services** (verified 2026-10-29): NCBI Datasets v2 (`/genome/accession/{acc}/dataset_report`, `/sequence_reports`, `/download` of the genome package with
`GENOME_FASTA`, `GENOME_GFF` and `PROT_FASTA`, and `/genome/taxon/{name}/dataset_report` with `filters.assembly_version=current` and `filters.has_annotation=true`) and E-utilities
`efetch` (`rettype=fasta` or `gbwithparts`, with `seq_start` / `seq_stop`).

**1. The host, in the order tried** (`gene_prediction/host_lookup.py`; every step is a `host_models.lookup` entry with its outcome): `--host-assembly`, the sample sheet's
`host_assembly` (T552) - *explicit*: if the person names a host and it cannot be used, none other is looked for -, the GenBank `DBLINK Assembly:` line, the Starbase structured
comment's `Host-Assembly` (a value that is not a `GCA_` / `GCF_` accession, such as the JGI portal name `Penfla1`, is `not_an_accession`) and last the organism (with its strain)
searched at Datasets: the same strain first, RefSeq before GenBank, the better assembled, the newer, at most `name_candidates_max` (3) assemblies, each accepted only if the
sequence places on it at the same identity.

**2. The annotation** (T561 N2 item 4): RefSeq outranks GenBank. A GenBank assembly (`GCA_`) with a current paired RefSeq assembly (`GCF_`) that carries an annotation uses
the RefSeq one; otherwise the GenBank assembly's own annotation; an assembly with none is `no_annotation`. The annotation's name, provider, pipeline, status and release
date are recorded verbatim (`host_models.annotation`).

**3. The placement** - the cheapest reliable route first, minimap2 2.31 `-x asm5 -c --eqx --cs -N 50 --secondary=yes` (truth set v3), accepted at a **full-length identity**
of `TOOL_DEFAULTS["gene_prediction"]["host_models"]["min_identity"]` (0.99): the input bases identical to the host at an aligned position, divided by the input's length
(`gene_prediction/lift.py`). The alignments of one sequence and strand are one chain, taken best first and kept only where they cover input bases no better alignment covered;
a copy of the element on another sequence that also reaches the identity is counted in `placement.alternate_placements`. The host genome is used for the placement only.

| Route | When | What is fetched |
| --- | --- | --- |
| `coordinates` | a Starbase element row names a sequence of the assembly (by its GenBank or RefSeq accession, its name or chromosome name, from the sequence report) and an interval | the window of the sequence around the interval (`region_margin_bp` 10,000 each side) as GenBank with its features: the sequence is the target of minimap2 |
| `contig` | a sequence is named without coordinates (or they did not place the input) | the sequence whole as FASTA (up to `contig_max_bp`), then the GenBank window around the placed span with its features |
| `assembly` | nothing else placed the input | the Datasets genome package of the assembly (genome FASTA, GFF3, proteins) |

A placement below the identity gives `host_models: placement_failed` (and the lookup goes on to the next source, if it is not explicit). **When every assembly tried came from the organism's name** (none named by the option, the sample sheet, the record's DBLINK or the Starbase comment) and none holds the sequence, the host of the element is not sequenced: that is an answer, not a failure (T653, the user's decision of 2026-11-01). The `host_curation` run is `answered` with a note naming the assemblies ("no sequenced host holds this sequence: the 3 assemblies of its organism found by name (...) did not place it at identity >= 0.99, so the genes were predicted without host-genome models"), the step stays `complete` and its status sentence ends with that note (`HostModelsRecord.no_sequenced_host()`). A host named anywhere that does not place is still `failed` (the step `degraded`). In the same way an automatic lookup that identified no host (`no_host`) or found one without annotation (`no_annotation`, e.g. a DBLINK assembly NCBI holds unannotated) is `answered` with the record's reason as its note ("no host-genome models were used (no_annotation: ...), so the genes were predicted without them"), never "not requested": the run did ask for host models.

**4. The lift** (`lift.py`, pure) moves a host CDS **base by base through the alignment** (a move by offset inside every gap-free stretch; reverse-complemented when the input lies on
the host's minus strand) and flags what it finds: `clipped_end` (the placed span ends inside the CDS: the CDS is clipped and its phase recomputed, `(phase - lost) mod 3`),
`lift_indel_affected` (a deletion, a gap in the chain or an insertion inside the CDS) and `lift_seq_mismatch` (a substitution inside the CDS).

**5. Judging** (`host_models.py`, T551's `check_candidate`): every host CDS transcript in the placed span is judged by the gate **on the host sequence and on the input**, and the three kinds
of failure are kept apart: `host_model_defect` (it fails on the host itself, with the gate's rule: the host annotation is incomplete or wrong; 4.4 % of the representative models
of truth set v3), `lift_indel` (intact on the host, rejected on the input because an indel or a substitution inside the CDS makes the input differ from the host; never a host
error), `lift_clipped` (intact on the host, rejected on the input because the input's end cuts the gene), `ncbi_translation_mismatch` (the CDS translated from the host sequence is
not the protein NCBI states: FunSuite does not read that record as NCBI does) and `lift_translation_mismatch` (an unclipped, unflagged lifted CDS that does not translate to its
NCBI protein: a lift error). Pseudogenes (`/pseudo`, U5) and a CDS cut by the edge of the fetched window are left out and counted. Representative transcripts and overlaps among the
host transcripts are T565's (below). The lifted intact models are written as `host_models/host_models.gff3` and checked by `gt gff3validator`.

**6. `--host-models FILE`** skips 1-4: a GFF3 in the input's coordinates (the format `host_models/host_models.gff3` has) is judged by the gate on the input; its source tier is
`user_supplied` unless `FILE.provenance.json` says `refseq` or `genbank` (with the assembly and the annotation's name, provider, pipeline and release date). The file is never found
in the sample folder: a GFF3 beside the sequence is still refused by the guard.

**Measured on the Starbase exports** (2026-10-30, RefSeq before GenBank; the cache of the run is the card's recorded responses):

| Input | Host found by | Annotation | Route | Placement | Lifted / intact |
| --- | --- | --- | --- | --- | --- |
| SSB000003.1 (*Penicilliopsis zonata* CBS 506.65, 39,936 bp) | `DBLINK Assembly:` `GCF_001890105.1` | RefSeq (Annotation Propagation Pipeline, JGI annotation, 2017-10-03) | `contig` (NW_019208946.1, named without coordinates) | NW_019208946.1 11,998-51,933, minus strand, identity 1.0000 (its sha256 equals Starbase's `Sequence-SHA256`) | 20 / 17: `no_start_codon` 1 and `splice_site_class` 1 (host annotation errors), `lift_clipped` 1 |
| SSB000004.1 (*P. roqueforti* CBS 147310, 19,953 bp) | `DBLINK Assembly:` `GCA_023141305.1` (no paired RefSeq) | GenBank (Utrecht University, 2022-04-26) | `assembly` | JAKIKJ010000022.1 3,609-23,568, plus strand, identity 0.9991 (17 substitutions, one 7-bp deletion) | 2 / 1: `lift_indel` 1 (a substitution gives CBS147310_6839 an in-frame TAA on the input) |
| SSB000002.1 (*P. flavigenum* IBT14082, 32,787 bp; no DBLINK; `Host-Assembly: Penfla1` is a JGI name) | the organism name, the same strain (IBT 14082) | GenBank (Chalmers University of Technology, 2017-03-24) | `assembly` | MLQL01000047.1 23,760-56,546, minus strand, identity 1.0000 (Starbase's own JGI coordinates for scaffold 47) | 6 / 6 |

### As built (T565): the curation of the consensus with the host models

`gene_prediction/curation.py` (pure: no tool, no file, no network), called by `run_combined_strategy` after the consensus and the host-model step and before the rescue (§4.11); `method` `funsuite-heuristic:host-curation`. Every
number is `TOOL_DEFAULTS["gene_prediction"]["curation"]` (a constant of the code, policy 1.13.0): `source_order` `["refseq", "genbank", "user_supplied"]`, `chain_match_min_overlap` 0.5 and `prediction_favoured_min_excess` 1.
Nothing is tuned: benchmark v2 was removed.

**What takes part** (`select_host_models`). The *intact* host models only (T564 judged them on the host and on the input). The annotations are taken in the order of `source_order`; a model of a lower source that shares a coding
base with a kept model of a higher one is not used (`source_outranked`), so RefSeq outranks GenBank and GenBank a file the user gave. Within a source the intact-model gate (§5) chooses once more, with its own rules: one representative
transcript per gene (the first intact one in the annotation's own order) and the longer CDS where two genes of one annotation overlap. What it does not keep is counted in `metadata.combination.curation.host_models_not_used`.

**The rules** (`curate`), per intact host model against the consensus models that share a coding base with it on its strand:

1. **Retrieval, `host_recovered`.** No consensus model there: the host model is adopted. The pool models of the predictors that the consensus did not select and that overlap it are not (they are listed as unsupported).
2. **Confirmation, `host_confirmed`.** A consensus model has the very CDS structure of the host model (the same parts on the same strand in the same frame): no change; the prediction stays, tagged with the host annotation that agrees.
3. **Correction, `host_corrected`.** A differently structured prediction (or several) overlaps it. The protein evidence compares the models' **intron chains**: an intact miniprot alignment *matches* a model when it shares the reading frame over at least
   `chain_match_min_overlap` of the shorter CDS and its introns are exactly the model's. Each alignment counts once, for the model whose chain it has; **an alignment that has the chain of both models (they differ only at their ends) matches neither**.
   The evidence *favours the prediction* when `prediction_favoured_min_excess` more alignments match its chain than the host model's (strictly more). If it favours none of the overlapping predictions, the host model replaces **all** of them. Agreement between
   predictors does not count against a host model (they share their training data; 50 of the 55 hosts of truth set v3 are in it).
4. **Conflict, `host_model_conflict`.** If it favours one of them, the host model is not adopted and the prediction stays, **flagged and listed in `host_model_conflicts.tsv` as a possible host annotation error**. A host model whose rule would replace a
   prediction that another host model's conflict keeps is itself recorded as a conflict (a prediction is kept or replaced, never both).
5. **Host annotation errors, `host_model_defect`.** A host model that fails the intact-model gate **on the host sequence itself** (T564: no ATG, no stop, a length not divisible by three, an unaccepted splice class) is never adopted, whatever the predictors say.
   Every one is recorded with the gate's rule and value and its names in the host annotation (`host_locus_tag`, `host_protein_id`, `host_accession`, `host_start`, `host_end`), and the kept model at its locus, if any, so the errors can go back to the annotation's owner
   (Starbase). A lift artefact (`lift_indel`, `lift_clipped`) is **not** a host error and is not recorded here.
6. **What the curation decides is protected.** The rescue that follows (T559, with the T584 displacement) adopts nothing that overlaps a host model the curation adopted or a prediction it kept, and a replaced prediction is listed in `unsupported_candidates.tsv` with the host model it lost to.
   The protected models are assessed like any other, so a host model's `support` counts the predictors that agree with it and the alignments that support it.

**What is written.** A kept model a host model decided or agrees with has `curation` and `host_source` in the report (`PredictedGene`) and as GFF3 attributes on its `gene`, `mRNA` and `CDS` lines; its `/inference` and GFF3 `inference` is
`similar to DNA sequence:INSD:<host accession>` (`RefSeq` for a RefSeq accession such as `NW_019208946.1`; a model that came from a `--host-models` file: `non-experimental evidence, no additional details recorded`), not `ab initio prediction`, and its `sources` name the tool `host_models`. The report's `curation` list holds one
`CurationRecord` for each decision (the host model's names and structure, the prediction's, the intact-alignment counts on both chains, the reason in words; data dictionary §14.Q), `metadata.combination.curation` the state (`applied`, `skipped` with the reason, or `not_requested`),
the numbers and the counts by kind, and `candidates/combination.tsv` the fate of every host model (`kept_curation_host_recovered`, `kept_curation_host_corrected`) and of every replaced prediction (`lost_curation`). `host_model_conflicts.tsv` is written only when there is a conflict;
`host_model_defects.tsv` (T564) is unchanged. A run that did not ask for host models, or whose host could not be used, curates nothing and says so; a run's gene set without host models is what T559 made.

**Measured on the Starbase exports** (2026-10-30, macOS arm64, `funsuite gene-prediction --strategy combined --cpus 4 --use-host-models --offline` on T564's recorded NCBI responses, one tool at a time, peak 8.1 GiB; against the same command without host models):

| Starship (host annotation) | Host models (lifted / intact) | Genes without curation | Genes with curation | `host_recovered` | `host_corrected` | `host_confirmed` | `host_model_conflict` | `host_model_defect` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SSB000003.1 (*P. zonata*; RefSeq `GCF_001890105.1`) | 20 / 17 | 24 | 26 | 6 | 3 | 7 | 1 | 2 |
| SSB000004.1 (*P. roqueforti*; GenBank `GCA_023141305.1`) | 2 / 1 | 9 | 9 | 0 | 0 | 0 | 1 | 0 (the second model is a lift artefact, `lift_indel`) |
| SSB000002.1 (*P. flavigenum*; GenBank `GCA_002072365.1`) | 6 / 6 | 10 | 10 | 1 | 0 | 2 | 3 | 0 |

- **SSB000003.1 (RefSeq).** Every one of the 17 intact host models is in the output (7 confirmed, 3 corrected, 6 retrieved) or explained by a conflict (1). Of the 26 genes, 16 have the structure the run without host models gave. *Retrieved in empty loci:* ASPZODRAFT_155542 (27,386-27,746) and
  ASPZODRAFT_1668562 (34,573-34,856), which no predictor found. *Corrected:* ASPZODRAFT_20828 (8,056-8,410, replaces a 168-nt model of three predictors; one alignment has its introns, none the prediction's), ASPZODRAFT_77819 (12,716-20,270: five exons where the predictors cut the gene in two) and ASPZODRAFT_162380 (24,453-26,211).
  *Retrieved over a model the rescue would have adopted* (the evidence is silent: no alignment has either chain): ASPZODRAFT_162382, ASPZODRAFT_77821 with ASPZODRAFT_1668687 (two host genes where four predictors proposed one seven-exon gene) and ASPZODRAFT_1668563. *Conflict:* ASPZODRAFT_155549
  (`host_model_conflicts.tsv`: two alignments have the introns of the predictors' model 7,186-7,821, none the host model's 6,070-7,821: the prediction stays, a possible host annotation error). *Host annotation errors recorded:* ASPZODRAFT_43882 (`no_start_codon`, 4,108-4,854, where a prediction stays) and ASPZODRAFT_1668495 (`splice_site_class`, 36,962-38,627, where a prediction stays); the third unusable model is a lift artefact (`lift_clipped`).
  Eight models of the run without host models are not kept (four replaced by corrections, one of them a piece of the last exon of ASPZODRAFT_77819; three by retrieved host models; one displaced by a confirmed structure, which the curation protects) and ten genes that a host model decided or confirms take their place.
- **SSB000004.1 (GenBank).** One conflict: the host model CBS147310_6840 (11,146-15,576) differs from geneML's by one exon boundary (a 5' exon of 11,813 against 11,912); 262 intact alignments have geneML's intron chain and one the host model's, so the prediction stays and the pair is listed. The gene set equals the run without host models.
- **SSB000002.1 (GenBank).** Two confirmations; three conflicts (PENFLA_c047G10092 against geneML 2 to 1 alignments, PENFLA_c047G04381 against Helixer 39 to 1, PENFLA_c047G10774 against Tiberius 12 to 1); one retrieval, PENFLA_c047G07749 (26,341-27,361) over a model of five predictors:
  its last exon is 6 nt long and no alignment has either chain (card T587).

The runs took 9-15 min each (547-874 s) with a peak of 8.1 GiB (MetaEuk); the curation itself is under 0.1 s.

### As built (T566): the related-species projection

`gene_prediction/related_species.py` (policy 1.14.0, the taxon lookup 1.15.0; `method` `funsuite-heuristic:related-species-projection`; every number is `TOOL_DEFAULTS["gene_prediction"]["projection"]`: `ncbi_max_assemblies` 3, `ncbi_levels` `["genus", "family"]`, `adoption_order`), run by `run_combined_strategy` after the rescue and before the final gate, in **every** combining run
(also with host models, where it adds the genes the host annotation lacks). A caller that gives no `related_species` options (a unit test) records the slot `not_requested`; a failed consensus records `skipped`. It adds one stage to the run (`Related-species projection ...`) and `taxdump` to the setup tools `combined` and `combined_evm` verify.

**The closeness order** (`resolve_input_taxon`, `rank_of`). The input's taxon is the record's (`db_xref="taxon:..."`, the Starbase comment's `Taxonomy-TaxID`). It is placed in the OrthoDB organism table (T562: species and genus taxids, family name) and, when the table does not hold the species, in the pinned
NCBI Taxonomy (`funsuite setup --tools taxdump`). Each of the 1,425 organisms of the partition is then `same_species`, `same_genus`, `same_family` or `other`: **by the lineage columns, never by a guess from names.** An input that records no taxon id (SSB000002.1: `Taxonomy-TaxID :: not written`, organism *Penicillium flavigenum*) is looked up **by its exact scientific name** (T595, policy 1.15.0, the user's decision of 2026-10-30; `related_species.taxonomy_scientific_name`): `names.dmp`'s `scientific name` class of the pinned NCBI Taxonomy (`FUNSUITE_TAXDUMP_DIR`, `taxonomy.py`), case and white space folded, **no fuzzy or partial match, no synonym, no strain or genus fallback**. A name that is the scientific name of one taxon is that taxon (*P. flavigenum*: 254877, whose own proteome is `same_species` and ranks first); a name that names no taxon, or several (a homonym), keeps the order
`unknown`: every organism is equal and the identity decides; the report says so (`closeness: unknown`, with `taxon_note`). `taxon_source` records how the taxon was found: `record_taxid` (the id the input records; it always wins over a name), `name_lookup` or `none` (and `taxon_name` the name that was looked up). The same taxon feeds everything in the stage that reads the input's taxon (the closeness ranks, the genus test of the NCBI fallback).

**Where the proteins come from** (N8 A). The OrthoDB proteins MetaEuk selected and miniprot already aligned (§4.5, §4.9: the pre-selection keeps every OrthoDB protein with a call, so the closest relatives of a locus are among the alignments; nothing is searched again). **Only when the partition holds no organism of the input's genus**
(`partition_genus_present: false`) the step fetches, through T564's cache and fetch layer (cached under `FUNSUITE_NCBI_CACHE_DIR`, recorded in `related_species.fetches`, loud on failure, no request with `--offline`), the protein sets (`protein_package`: the Datasets package of `PROT_FASTA` alone) of at most 3 annotated NCBI assemblies:
the genus first, then the family; within a level the same species, a RefSeq assembly, a reference or representative genome, the newest annotation release, the accession. A GenBank assembly whose paired RefSeq assembly is listed is left out. Their proteins are written to one FASTA, **MetaEuk** (the same version and options as §4.5, a database of these proteins alone) selects the ones with a call on the sequence and
**miniprot** (§4.9's options) aligns them; an alignment is `intact` by the same rule (no frameshift, no in-frame stop, at least 0.8 of the protein covered). An offline run whose cache lacks an entry records `ncbi_fallback: unavailable` with the reason and projects from the partition alone (not a failure); any other failure of the fallback is loud
(the run record `projection` is `failed`, the step `degraded`) and the partition's projections are still adopted. With an unknown genus no fallback is tried (`not_applicable`). The light set (Swiss-Prot Fungi, MIBiG) is not a proteome and projects nothing.

**What becomes a gene** (N9 A). A candidate is a **complete** intact alignment (it starts at a methionine, reaches the protein's C-terminus and ends at a stop codon: `miniprot.complete_model_segments`), one for each distinct CDS structure, named by its best alignment (the closest organism, then the higher identity).
1. A candidate that shares a coding base on its strand with a model the run keeps is **protein evidence only** (`evidence_only`): a projection never replaces a gene.
2. The others lie in empty loci and go through the intact-model gate **one at a time** (the gate resolves overlaps within one tool by the longer CDS; here the preference is the closeness order). A model the gate rejects (`rejected_by_gate`) is listed in `rejected_models.tsv` with the rule.
3. The survivors are adopted greedily: **the closest rank, then the higher identity, then the longer CDS, then the lower start**, then the candidate id (so the answer does not depend on the order the models arrive in). One that shares a coding base with an adopted model is `lost_to_adopted`.
An adopted gene is `homology_projected`: it names the protein and the organism it was projected from (`PredictedGene.projected_from`: protein, organism, taxon id, source `orthodb` | `ncbi`, assembly, rank, miniprot's identity and coverage, how many aligned proteins give the structure), its `sources` name the tool `homology_projected`
(`upstream:miniprot@<version>`), `support.protein_alignments_intact` is that count and `predictors_agreeing` is 0. GFF3: `curation=homology_projected`, `projected_protein`, `projected_organism`, `projected_rank` on its lines, and `inference=similar to AA sequence:<RefSeq|INSD|OrthoDB>:<protein>` (INSDC's evidence type for a protein alignment; OrthoDB is not an INSDC database, so its
identifiers carry the database's own name). The report's `curation` list has one `CurationRecord` per adoption (`projected_from` and the reason in words), `related_species` (data dictionary §14.AB) the closeness ranks used, the NCBI fallbacks with their accessions, annotation releases and fetches and the counts, and
`candidates/projection.tsv` the fate of every projected candidate (`adopted`, `evidence_only`, `rejected_by_gate`, `lost_to_adopted`, with the protein, organism, rank, identity and the model it overlaps).

**Measured on the Starbase exports** (2026-10-30, macOS arm64, `funsuite gene-prediction --strategy combined --cpus 4 --use-host-models --offline` on T564's recorded NCBI responses, 547-598 s each, peak 8.1 GiB; the gene sets are compared with T565's run of the same command):

| Starship | Input taxon | Closeness | Projected models (complete, intact) | Over a kept gene (evidence only) | In an empty locus | Genes: T565 -> now |
| --- | --- | --- | --- | --- | --- | --- |
| SSB000004.1 (*P. roqueforti*) | 5082 (the table holds the species) | ranked: 1 same species, 93 same genus, 116 same family, 1,215 other | 11 (9 same genus, 1 same family, 1 other) | 11 | 0 | 9 -> 9 |
| SSB000003.1 (*Penicilliopsis zonata*) | 41063 | ranked: 1 same species (the host's own proteome), 0 same genus, 209 same family | 42 (17 same species, 25 same family) | 42 | 0 | 26 -> 26 |
| SSB000002.1 (*P. flavigenum*) | none recorded (`Taxonomy-TaxID :: not written`) | **unknown**: every organism is equal | 11 | 11 | 0 | 10 -> 10 |

With host models every locus the projection could fill is already held (the host annotation retrieved it), so nothing is added: the stage confirms the genes. **Without host models** (the case the projection is for) the stage was run on the tree of T565's run without host models of SSB000003.1: 24 genes, 42 projected
models, 40 over a kept gene and **2 in empty loci, both adopted from the same species** (*P. zonata* CBS 506.65, identity 1.0): 27,386-27,746 and 34,573-34,856, the very two genes T565's host models retrieved (ASPZODRAFT_155542 and ASPZODRAFT_1668562), so the gene set is 26, the host run's. On SSB000004.1 and SSB000002.1 without host models
no locus was empty (0 added). **The NCBI fallback** needs a genus the partition lacks, which none of the three Starships has; it was run live on SSB000004.1 with the taxon of the genus *Hamigera* (39196, absent from the partition): NCBI listed no annotated *Hamigera* assembly and 2,983,889 bytes of annotated *Aspergillaceae* reports, the three nearest
(*A. fumigatus* Af293 `GCF_000002655.1`, *A. lentulus* `GCF_001445615.1`, *P. expansum* `GCF_000769745.1`, all RefSeq reference genomes) gave 30,502 proteins, MetaEuk selected 3 of them and miniprot made 3 alignments (identity 0.33, one a PKS-sized gene), none a complete intact model, in 12.7 s: the stage and its record work, the fallback proteins added no gene here.
The partition's own projections are in the record of every run (`candidates/projection.tsv`).

### As built (T567): the Pfam domain scan of the DNA

`gene_prediction/pfam_scan.py` (policy 1.16.0; every number is `TOOL_DEFAULTS["gene_prediction"]["pfam"]`: `min_segment_aa` 30, `merge_gap_bp` 1,000, `bit_cutoffs` `gathering`), run by `run_combined_strategy` as stage 2c (after MetaEuk, miniprot and, when asked for, starfish; before the consensus) in **every** combining run, and finished by `finish_step` once the genes are final. It adds one stage (`Pfam domain scan (pyhmmer, in process)`) and `pfam` to the setup tools `combined` and `combined_evm` verify. **It finds domains and never makes a gene** (T568 S4, "don't do it"; the Pfam support rule of T561 N10 stays removed, board decision 67): no candidate is adopted, rescued or supported because of a domain hit, and the genes of a run are byte for byte the same with and without the scan (measured, below; a test).

**The database** (`pfam_db.py`, setup step `pfam`, `FUNSUITE_PFAM_DIR`, default `third_party/pfam`). `Pfam-A.hmm` of Pfam **38.2** (30,134 families, dated 2026-01-22, 2,246,909,846 bytes, sha256 `4b0da639...739e`, CC0), pinned by size and sha256. InterProScan 6.0.3.0's `data/pfam/38.2/pfam_a.hmm` is **the same file** (its sha256 equals that of the decompressed official `Pfam-A.hmm.gz`, whose own pin is 418,160,514 bytes, sha256 `2d82087b...4dab`, md5 `7ab3c4e2...f24a` as the release's `md5_checksums` lists it; both checked 2026-10-30): when it is installed with the pinned sha256 setup **links** it (`source: interproscan`; no second copy, no download); otherwise setup downloads the gzip, decompresses it and checks the pin again (`source: download`). antiSMASH's pressed Pfam-A 35.0 is never used for this step. A run verifies the manifest, the file's size and its HMMER3 header (milliseconds) and never downloads; a missing or other release is a pre-flight failure naming `funsuite setup --tools pfam`.

**The scan** (`six_frame_segments`, `search_segments`, `segment_nt_span`). The guarded sequence is translated stop to stop in the six frames with the standard code (`transl_table` of the gate's parameters); each segment of at least 30 residues is searched against every profile with pyhmmer's `hmmsearch` (HMMER 3.4, in process) at each family's **gathering thresholds** (`bit_cutoffs="gathering"`: a sequence and a domain are included when they reach the family's own GA cut-offs), with every CPU. An envelope is mapped back to 1-based inclusive nucleotide coordinates on either strand and in any frame; a test checks the mapping against the genetic code on random sequences and on a domain planted in each of the six frames. The hits are sorted by position, family and strand, and the thresholds are bit scores, so the answer does not depend on the number of CPUs (a test compares 1, 2 and 4). `evidence/pfam_domain_hits.tsv` lists every included domain.

**Domain loci** (`merge_domain_loci`, `link_domain_loci`; `evidence/domain_loci.tsv`, `evidence/domain_loci.gff3`; `report.pfam_scan.loci_list`; data dictionary §14.AC). Per locus, not per hit (board decision 67): the hits of **one family on one strand** that overlap or lie within `merge_gap_bp` of each other are one locus, numbered `DL001`... by position. A locus is **covered** when a kept gene model overlaps it on its strand (the one rule of "empty locus" the starfish family loci use, `starfish_captain_link.min_overlap_bp`; the models are listed, the largest overlap first) and **empty** otherwise: a hit beside a model, in a locus the model does not overlap, is empty, and a hit inside a model is covered. Two committed lists in `resources/gene_prediction/` (read at run time, never matched by keyword) give the classes: `pfam_mobile_element_families.tsv` (`mobile_element_like`: transposase, integrase, reverse-transcriptase and retroelement gag / RNase H families and their accessory domains; **188 families** made by `build_pfam_lists.py` from the names and descriptions of Pfam 38.2's `pfam_a.dat`, minus a reviewed exclusion list, `curation_status: proposed`: the PI reviews it) and `pfam_starfish_families.tsv` (starfish's six gene families by their current Pfam entries: DUF3435 PF11917 `tyr`, DUF3723 PF12520 and DUF3723_N PF29418 `duf3723`, Ferric_reduct PF01794 `fre`, Myb_DNA-binding PF00249 `myb`, NACHT PF05729 and HET PF06985 `nlr`, Patatin PF01734 `plp`; T568 S7 and the user's additions). The two lists are disjoint. **An empty locus of a starfish family is registered `uncurated`** (decision 67: per locus): a domain feature at its location in `domain_loci.gff3` (SO `protein_hmm_match`, with the Pfam accession, name, score, frames and `status=uncurated`), **never a gene, a CDS or a pseudogene**; every other empty locus is `domain_only` and stays in the report. The uncurated features are written into the final `<sample>.gbk` / `.gff3` by T570 (it adds starfish's own YR calls and the captain family; the GenBank key and the qualifiers are in *As built (T570)* below). `method`: the hits are `upstream:pyhmmer@<version>`; the merge, the link and the two classes are `funsuite-heuristic:domain-locus-merge`, `domain-locus-link` and `pfam-list-class`. The record (release, the file's size and sha256, the two lists' sha256, the counts, the loci) is `GenePredictionReport.pfam_scan`, the run record is the tool `pfam` (role `domain_scan`; a failed scan degrades the step and leaves the report's `pfam_scan` empty).

**Measured on the three Starbase Starships** (2026-10-30, macOS arm64, 4 CPUs, the machine busy with other jobs; Pfam 38.2 linked from InterProScan; the real `funsuite gene-prediction --strategy combined --cpus 4` of the golden regression test, so the loci are against the genes the command keeps; the table is the report's `pfam_scan` and `evidence/domain_loci.tsv`):

| Starship | Segments searched | Domains | Loci | Covered | Uncurated | Domain only | Scan time |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SSB000002.1 (32,787 bp) | 589 (30,460 aa) | 16 | 7 | 5 (PigL_N x3, TPR_10, DUF7779) | **1: DUF3435 at 2,520-3,135 (+), `tyr`** | 1 (Dimer_Tnp_hAT at 24,812-24,970 (+), mobile-element-like) | 21 s |
| SSB000003.1 (39,936 bp) | 833 (51,025 aa) | 16 | 12 | 12 (DUF3435 by g00010; DUF3723 and DUF3723_N by g00090 (g00100 for the second DUF3723_N without host models); Ferric_reduct by g00130; ...) | 0 | 0 | 18 s |
| SSB000004.1 (19,953 bp) | 442 (24,037 aa) | 8 | 7 | 7 (the Dicer cluster by g00070, ...) | 0 | 0 | 22 s |

The 713 domain-only loci of the 103-Starship diagnostic cannot be compared with these three small elements. **No gene changes:** the four golden runs of the three Starships (`combined` on each, and `combined_host_models` on SSB000003.1: GFF3, GenBank and proteins, T554) are byte for byte those recorded before the scan existed (`test_the_starship_output_equals_the_recorded_golden`, the real command, 4 passed in 50 minutes; only the policy-version column of `GOLDEN.tsv` moved to 1.16.0).

### As built (T570): the family-domain choice, the repaired projections and the uncurated starfish-family domains

`gene_prediction/family_loci.py` (the choice, the registration and the feature writers), `gene_prediction/repair.py` (the pure in-frame extension) and `step.py` (the final files and the record); policy **1.17.0**; every number is `TOOL_DEFAULTS["gene_prediction"]["family_choice"]` (`coverage_tolerance` 0.05, `min_adopt_coverage` 0.50 (provisional: the card names none), `hmm_evalue` 0.001, `z` 1000 (the fixed Z and domZ), `repair_max_extension_nt` 3,000) and `["pfam"]["merge_gap_bp"]` (1,000). It runs inside `run_combined_strategy`, after the related-species projection and before the final gate, whenever starfish (`--starfish`) or the Pfam scan answered (so in every default `combined` run, from the Pfam hits alone); it is not a stage of its own (the CLI's stage count is unchanged: its notes appear under the selection stage). Data dictionary §14.AD to §14.AI, tests `tests/test_family_choice.py`, `tests/test_orf_extension.py`.

**Family loci** (`build_family_loci`). The union of starfish's family loci (T569) and the Pfam 38.2 hits of starfish's families (`pfam_starfish_families.tsv`), merged **per strand** when they overlap or lie within 1,000 bp. A locus carries its families, the starfish loci and the Pfam accessions in it; it is *covered* when a kept gene overlaps it on its strand (`starfish_captain_link.min_overlap_bp`, the one rule of "empty") and *empty* otherwise (`report.family_domain.loci`).

**Sites and candidates** (`find_sites`). A *site* is a kept gene that overlaps a family locus (its candidates are the gate-passing models that share coding bases with it), or, in an empty locus, a group of mutually overlapping candidates. The candidates are the **gate-passing** models of every source: the five predictors' (the models the consensus dropped included), the host models the curation did not outweigh by protein evidence (T565), the related-species projections (T566) and the **repaired projections**. A candidate that would take bases from a kept gene other than the one it competes with is another gene's and is left out; one CDS structure is one candidate (counted once, with the predictors that share it); two sites never end with overlapping genes.

**Repaired projections** (`repaired_candidates`, `repair.extend_orf`, `funsuite-heuristic:orf-extension`). miniprot (the T558 index and options) aligns the reference proteins of the families present at a locus (starfish's `db/<family>.faa`; only with `--starfish`) once; the intact alignments of those and the intact alignments of the evidence proteins miniprot already aligned at a locus (T558) are extended in frame: **3'** to and including the first in-frame stop codon, **5'** to the most upstream start codon before the first in-frame stop (the stop is never crossed), both capped at `repair_max_extension_nt`; an end that reaches the end of the sequence stays partial (T544 D2); no intron is added and the alignment's codons are never changed. The result goes through the real intact-model gate; a CDS structure a contender already has is not added twice. `report.family_domain.repair` counts the alignments, the extended, the unrepairable, the gate's rejections and the models kept; the `/inference` of such a gene is `similar to AA sequence:starfish:<reference>` (`OrthoDB:` for an evidence protein).

**Domain coverage** (`HmmScorer`). The share of a family's HMM that a candidate's protein covers: the union of the HMM ranges of the included domains over the HMM's length, for the best HMM of the family (**the Pfam entries of the family** and, **only when the run asked for starfish**, **every profile of starfish's file for the family** (`YRsuperfams.p1-512.hmm` holds 14); a default run needs no starfish files and its result does not depend on whether they are installed), by pyhmmer's `hmmsearch` (HMMER 3.4, in process) with `--max` semantics (F1 = F2 = F3 = 1, no bias filter) and a **fixed Z and domZ**, so that the coverage of a protein does not depend on what else is searched (a test searches the same protein alone and among 19 others); a domain is included at an independent E-value of at most 0.001 (starfish's own `-E`).

**The rule** (`pick`, `funsuite-heuristic:family-domain-choice`, T568 S3 as decided): (1) keep the candidates within 0.05 of the best coverage; (2) **a host model wins** among them, and is flagged `host_model_conflict` (`domain_incomplete`; also a row of `host_model_conflicts.tsv`) when its coverage is more than 0.05 below the best; (3) else the structure most predictors share, then predictors before projections (a related species' before a repaired one), then the higher coverage, the longer CDS and the lower start. With no domain on any candidate the combination's model stays. In an empty locus a candidate becomes a gene only at `min_adopt_coverage`; otherwise the locus stays empty (`left_empty`) and its domains are registered below. **A gene is never made from a domain hit.** A model the choice put in place of the combination's is a `curation` record `family_domain_choice`, the displaced model is in `unsupported_candidates.tsv`, and every gene at a family locus carries `PredictedGene.family` and the GFF3 attributes `family`, `family_domain_coverage` and `choice` (`kept`, `replaced`, `adopted`). `evidence/family_loci.tsv` has one row for each site (the candidates with their coverage and the reason).

**Uncurated domains** (`register_uncurated`, board decision 67: per locus, never per hit). After the final models exist: each Pfam hit of a starfish family (DUF3435 PF11917, DUF3723 PF12520, DUF3723_N PF29418, Ferric_reduct PF01794, Myb_DNA-binding PF00249, NACHT PF05729, HET PF06985, Patatin PF01734) in a locus (the hits of one family on one strand within 1,000 bp) that **no kept gene overlaps on its strand** is registered at its envelope with `status=uncurated`; a hit beside a kept gene, in a locus that gene overlaps, is not registered. A **starfish YR call** (its own profiles, T569) that no kept gene overlaps and no registered DUF3435 feature overlaps is registered over its span with the family profile as its domain. The feature at a YR locus carries the **captain family** that Step 1's own search gave starfish's YR protein there (`captain_family`, `family_evalue`, `family_bitscore`; T569's `hmmsearch` against `YRsuperfams.p1-512.hmm` and `select_family_hits`, matched to the YR locus by strand and overlap, because Step 1's parser names the gene without its genome prefix); with no starfish YR call, or no profile hit at E <= 0.001, it is null with `captain_family_state` `no_family_hit` (`starfish_not_run` when the run did not ask for starfish; `not_applicable` for another family). Pseudogenes are not identified (S7).

**The feature, verified 2026-10-30** against the INSDC Feature Table (insdc.org/submitting-standards/feature-table), its `/db_xref` vocabulary and the Sequence Ontology. GenBank: a **`misc_feature`** ("region of biological interest which cannot be described by any other feature key"; the DNA table has no `region` key, `regulatory` needs `/regulatory_class` and `protein_bind` `/bound_moiety`, and neither is true of a domain match) on the hit's strand with `/standard_name` (the family's Pfam name; a YR call: the profile), `/db_xref="PFAM:<accession without version>"` (**`PFAM` is the INSDC spelling**, case-sensitive; none for a YR call), `/inference="protein motif:Pfam:<versioned accession>"` (`protein motif:starfish:<profile>` for a YR call) and a `/note` that says what it is, that it is uncurated and not a gene. **No** `/locus_tag`, `/pseudo`, `/pseudogene`, `gene`, `mRNA` or `CDS`. GFF3: a **`protein_hmm_match`** (SO:0000349, "a match to a protein HMM such as Pfam", the term T567's `domain_loci.gff3` already used) with `ID=UD001`, `Name`, `Dbxref=PFAM:<accession>`, `status=uncurated`, `family`, `kind`, `captain_family`, `family_evalue`, `family_bitscore`, `captain_family_state`, `frame`, `i_evalue` and `Note`. **Step 1 ignores it:** BGC Mining takes genes from `gene`, `mRNA` and `CDS` features (`genome_io.GENE_MODEL_FEATURE_TYPES`, `extract_gene_identity`, `read_gff3_gene_models` and `create_records_from_fasta_gff` read no other type: a test runs the GenBank through `load_or_synthesize_genome_records`), and antiSMASH 8.0.4 (`Record.from_biopython`) keeps any other feature type as a generic one (it writes its own `misc_feature`s for TTA codons and TFBS), so the feature changes no BGC Mining result (run for real on 2026-10-30: antiSMASH 8.0.4 `--genefinding-tool none --minimal` on SSB000002.1's GenBank with the two features read it, kept both features and its ten CDS).

**The files.** The genes are written first (starfish's captain calls read the GenBank), then the Pfam loci and the family record are made and, when there is an uncurated domain, `<sample>.gbk` and `<sample>.gff3` are written again with the features (`write_genbank(domains=)`, `write_gff3(domains=)`); `evidence/family_loci.tsv` and the records in `report.family_domain` follow. A failed domain coverage is `family_domain.state` `failed` with the reason and the combination's models stand; a failed miniprot run of the repair is the `reason` and the choice goes on without the repaired models.

**Measured on the three Starbase Starships** (2026-10-30, macOS arm64, 4 CPUs, other jobs running; the real `funsuite gene-prediction --strategy combined --starfish --cpus 4` for the first block, the golden runs (no `--starfish`) for the second; Pfam 38.2 and starfish 1.1.0 installed):

| Starship | Family loci | Choices | Uncurated domains | Genes |
| --- | --- | --- | --- | --- |
| SSB000002.1 | 2: `tyr` 1,532-3,783 (+, starfish's YR call `tyr1`, empty) and `nlr` 18,386-19,180 (-, covered) | 1 replaced: the NLR gene (geneML 18,002-19,344, no domain of the family matched at E <= 0.001) is replaced by Tiberius `g5_t1` 18,383-19,344 (coverage 0.98 of the `nlr` profiles; 21 intact protein alignments back it) | **2 DUF3435 hits of one locus, 2,520-2,630 and 2,995-3,135 (+), `captain_family` prometheusFam (E 1.6e-33, 102.1 bits)**: no gene lies there, and none of the 24 intact alignments at the loci (10 extended, 9 not repairable) gives an intact, domain-complete model at the YR locus | 10 (10 before) |
| SSB000003.1 | 4, all covered (`tyr` g00010, `duf3723` g00090 and g00100, `fre` g00130) | 1 replaced: Ferric_reduct g00130, vipsania `g10_t1` -> tiberius `g7_t1` (the same coverage 0.298; two predictors share the second's structure, one the first's) | 0 | 26 (26 before) |
| SSB000004.1 | 0 (no family of starfish's) | none | 0 | 9 (9 before) |

Without `--starfish` (the golden runs: the Pfam entries of the families are the only HMMs, `captain_family_state` `starfish_not_run`): SSB000002.1 registers the same two DUF3435 features and keeps its genes; SSB000003.1 replaces g00090 (DUF3723, 12,716-16,704 by the rescue -> 12,716-16,595, coverage 0.9975 of DUF3723 / DUF3723_N) and g00130 (Ferric_reduct, 24,453-26,211 -> 24,453-25,821, coverage 0.314); SSB000004.1 is unchanged. The goldens of `combined` and `combined_host_models` were recorded again (T554's `--record`), the GenBank and the GFF3 of SSB000002.1 gaining the two features and those of SSB000003.1 the replaced genes and the `family` attributes. The choice and the repair take under a second each on these inputs; loading the Pfam entries of the families takes about 7 s.

1. **Host models pass the gate** (§5). A failure is a `host_model_defect`, never adopted. Lift artefacts (`lift_indel`) are
   kept apart from host annotation errors. *(Built: T564, above.)*
2. **Retrieval:** an intact host model where the consensus has none is adopted (`host_recovered`). *(Built: T565, above.)*
3. **Correction:** an intact host model replaces an overlapping, differently structured prediction (`host_corrected`),
   unless more intact miniprot alignments match the prediction's intron chain exactly. The prediction then stays, as
   `host_model_conflict`. *(Built: T565, above.)*
4. **Source order:** RefSeq > GenBank > `user_supplied`. *(Built: T565 for models of different sources that overlap, above; T564 chooses RefSeq before GenBank when it looks the annotation up.)*
5. **Rescue** (N3, relaxed): in loci that are still empty, a model from one predictor that overlaps no other prediction
   is kept (`single_source`). Among overlapping candidates, 2 agreeing predictors or intact protein support win, then the
   tie rules. The losers go to `unsupported_candidates.tsv`.
6. **Related-species projection** (N8, N9): an intact projected model in a locus that is still empty is adopted
   (`homology_projected`), from the closest relative first. *(Built: T566, above.)*
7. **Family loci** (T568 S3, S4; T570, built: *As built (T570)* above): at a starfish family hit or a Pfam domain locus, the gate-passing candidate with
   the most complete family domain is kept (within 0.05 of the best, then the shared structure, then predictors first).
   Repaired projections (miniprot of the family references, extended to ATG and stop) are candidates too. No gene is made
   from a domain hit (T568 S4).
8. **Uncurated family domains** (T568 S7 and the user's additions): hits of a starfish family (its Pfam 38.2 entries,
   DUF3723_N included; for YR, DUF3435 and starfish's own YR calls) are merged per strand into loci. A locus that no kept
   model overlaps is registered at its location, tagged `uncurated`, never as a gene. At a YR locus the feature carries
   the captain family from Step 1's starfish search and parser (T569). Pseudogenes are not identified. Other Pfam domain
   loci are only reported. *(Built: T567 finds the Pfam domains, merges the hits per family and strand and links the loci to the kept models, above; T570 registers the empty loci of starfish's families, and the YR calls with their captain family, in the final `<sample>.gbk` and `<sample>.gff3`, *As built (T570)* above.)*

## 6. Outputs (`results/<sample>/gene_prediction/`)

> **As built (T551):** `<sample>.gbk`, `<sample>.gff3`, `<sample>.faa`, `rejected_models.tsv`, `gene_prediction.json`, the locus tags and the identity
> round trip. Built by T549, T550, T555, T556 and T557: `input/`, `raw/<tool>/` and `candidates/`; by T563: `raw/metaeuk/` and `evidence/` (§4.5). **Not built yet:** T564-T570 (host-model, domain and family tables).

| File | Content |
| --- | --- |
| `<sample>.gbk` | the input record plus one `gene`, one `mRNA` and one `CDS` per kept gene (below) and, since T570, one `misc_feature` per uncurated domain of a starfish family (`/standard_name`, `/db_xref="PFAM:..."`, `/inference`, `/note`; never a gene) |
| `<sample>.gff3` | the same models. The `CDS` lines of one protein share one `ID` (T409); `Name` is never written on `mRNA` or `CDS` lines (T402). A model a host model decided, confirmed or outweighed, or the rescue adopted, has the attributes `curation` and (for a host model) `host_source` on its `gene`, `mRNA` and `CDS` lines (T565); the `inference` of a host model is `similar to DNA sequence:INSD:<host accession>` (`RefSeq` in place of `INSD` for a RefSeq accession such as `NW_019208946.1`), not `ab initio prediction` |
| `<sample>.faa` | the proteins, `>SSB000001.1_g00010 seq_key=<64 hex digits>`: FunSuite's sequence key (sha256 of the normalised translation, `bgc_annotate.md` §1.5), the translation without its stop |
| `gene_prediction.json` | the report (§7) |
| `rejected_models.tsv` | the gate's rejections: `tool`, `candidate_id`, `start`, `end`, `strand`, `rule`, `value`, `reason`. The header is written even when nothing is rejected. |
| `host_model_defects.tsv` | every lifted host model that is not intact: `category`, the gate `rule`, ids, host and input coordinates, `flags`, `value`, `reason` (T564; for feedback to Starbase; the header is written even when there is none). Its `host_model_defect` rows are also `host_model_defect` records of the report's `curation` (T565) |
| `host_models/` | `host_models.gff3` (the intact lifted models, validated by `gt gff3validator`, the format `--host-models` reads), `lifted.tsv` (every host transcript in the placed span with its verdict), `host_models.json` (standalone `funsuite host-models` only), `input/<id>.fa` and `raw/minimap2.<n>.*.paf` (T564) |
| `host_model_conflicts.tsv` | the intact host models the protein evidence outweighed (the prediction stays: a possible host annotation error), written only when there is one: `locus_tag` (the prediction kept), `host_source`, the host model's names (`host_locus_tag`, `host_protein_id`, `host_accession`, `host_start`, `host_end`), `start`, `end`, `strand`, `host_structure`, `prediction_tool`, `prediction_candidate_id`, `prediction_structure`, `host_alignments`, `prediction_alignments`, `reason` (T565, §5a) |
| `unsupported_candidates.tsv` | intact models the combination did not keep: `tool`, `candidate_id`, `start`, `end`, `strand`, `overlaps_locus_tag`, `reason` (T559; written by the combining strategies, the header even when empty) |
| `candidates/combination.tsv`, `raw/tsebra/`, `raw/evm/` | every model the combination judged with its support and fate; TSEBRA's gene sets, hints, configuration, output and scores; EVM's inputs, command list, partition outputs and GFF3 (T559, §4.11) |
| `evidence/family_loci.tsv` | the family-domain choice (T570): one row for each site where candidates competed: `site`, `locus_id`, `families`, the span, `outcome` (`kept`, `replaced`, `adopted`, `left_empty`), the model the combination had (`kept`), the model chosen (`chosen`, `chosen_source`), its `locus_tag`, `best_coverage`, `chosen_coverage`, `host_conflict`, every candidate as `tool:id:source:coverage` (the chosen one marked `*`) and the `reason` |
| `evidence/pfam_domain_hits.tsv`, `evidence/domain_loci.tsv`, `evidence/domain_loci.gff3` | the Pfam domain hits and the domain loci (per family and strand, merged within 1 kb), with the mobile-element class, the starfish family, the status (`covered`, `uncurated`, `domain_only`) and the kept models that overlap each (T567); the uncurated features are in the final `<sample>.gbk` / `.gff3` since T570 |
| `family_loci.tsv` | starfish and Pfam family loci: candidates, coverage, the choice and its reason; the uncurated domains registered (T569, T570) |
| `raw/<tool>/` | each predictor's own files, unchanged, and `console.txt` (its standard output and error) (T549) |
| `input/<record id>.fa` | the guard's uppercased sequence that the predictors read (T549) |
| `candidates/<tool>.gff3`, `.tsv`, `.run.json` | the normalised copy of the tool's GFF3, one row per transcript it proposed, and its run record (T549, §4.2) |
| `raw/metaeuk/`, `evidence/metaeuk_hits.tsv`, `evidence/metaeuk_preselection.tsv`, `evidence/metaeuk_protein_alignments.gff3`, `evidence/metaeuk.run.json` | MetaEuk's own files, every hit, the OrthoDB proteins miniprot aligns, the EVM protein-alignment track and the run record (T563, §4.5): evidence only, no candidate |
| `raw/miniprot/`, `evidence/miniprot_orthodb_proteins.faa`, `evidence/miniprot_alignments.tsv`, `evidence/miniprot_lesions.tsv`, `evidence/miniprot_protein_alignments.gff3`, `evidence/miniprot.run.json`, `candidates/miniprot.tsv` | miniprot's own GFF3, the OrthoDB records it aligned, every alignment with its class, every flagged site and lesion call, the EVM protein-alignment track of the intact alignments, the run record and the complete intact models as candidates (T558, §4.9): evidence only, no gene |

The sample name is the sample folder's, or the stem of the `--assembly` file (§3). A run removes the files of an earlier run (the five above) before it
starts and writes none of them when no predictor answered, so a stale GenBank is never read as this run's.

**Locus tags (T544 D9; `gene_prediction/locus_tags.py`).** `<record id>_g<NNNNN>`: the record's id (the VERSION id, `SSB000001.1`), `_g`, and an
ordinal that grows by 10 in order of the gene's start position, with at least five digits: `SSB000001.1_g00010`, `SSB000001.1_g00020` ... They are
assigned after the whole gate, so they depend on the final set of genes only; the steps of ten leave room for a model a later card finds. The scheme's
numbers are `TOOL_DEFAULTS["gene_prediction"]["locus_tag"]` and the report records the pattern (`metadata.locus_tags`). A tag holds letters, digits, `.`, `_`
and `-` (any other character of the record id becomes `_`); the pairs `-T` and `.t` of a record id lose their separator, because
`create_records_from_fasta_gff` cuts a locus tag at them (it reads a transcript suffix off an NCBI gene id), and both routes must read the same tag. **The `.`
stays in the tag:** the decision keeps the record id whole and falls back to `<record id with "." replaced by "_">` only if a tool of BGC Mining refuses a dot.
`tests/test_gene_prediction_locus_tags_tools.py` (integration tier) runs the tools on a Step 0 GenBank of a record named `SSB000001.1`; see *the dot
question* below for the result. `TOOL_DEFAULTS["gene_prediction"]["locus_tag"]["keep_dots"]` is the switch of the fallback.

**The GenBank (`<sample>.gbk`).** The input record read back with Biopython and written with the genes added: its `LOCUS` name, `VERSION`, `DEFINITION`,
`DBLINK`, `source` feature, structured `COMMENT` (parsed and written again by Biopython, whose line layout differs but whose parsed content is equal: checked on
the Starbase exports SSB000004.1 and SSB000002.1) and sequence are the input's. A FASTA input gives a record made from the FASTA alone (its id and the text
after it; molecule type DNA, linear; no `source` feature: nothing is invented). A record id of more than 16 characters widens the `LOCUS` line, as the 2018 GenBank
standard allows, so that `LOCUS` and `VERSION` agree (`docs/bgc_mining.md` §4.1.1). Each kept gene is:

| Feature | Location | Qualifiers |
| --- | --- | --- |
| `gene` | the CDS span | `/locus_tag` |
| `mRNA` | the CDS parts (no UTR is predicted) | `/locus_tag` |
| `CDS` | the CDS parts, `complement(join(...))` on the minus strand | `/locus_tag`, `/codon_start` (1, 2 or 3), `/transl_table=1`, `/inference="ab initio prediction:geneML:1.3.2"`, `/translation` (the gate's protein: the one `derive_cds_translation` derives from the location) |

A model cut by the sequence's end has `<` on its low coordinate or `>` on its high one, on all three locations. Nothing functional is written (decision 34): no
`/note`, `/product`, `/gene`, `/function`, `/EC_number`, `/db_xref`, `/pseudo`, and no `/protein_id`. `/inference` names the predictor, as INSDC asks for a prediction;
the identity cut of the input readers drops it, as designed.

**The GFF3 (`<sample>.gff3`).** `##gff-version 3` and `##sequence-region <id> 1 <length>`, source `FunSuite-GenePrediction`. A `gene` (`ID=<tag>`), an `mRNA`
(`ID=<tag>_mRNA`, `Parent=<tag>`) and one `CDS` line for each part, all with `ID=<tag>_CDS` and `Parent=<tag>_mRNA` (one `ID` for the lines of a protein, T409), `locus_tag=<tag>`
on every line, the GFF3 `phase` of each part counted from its 5' end in transcript order (the same as `/codon_start` and the parts' lengths imply), and on the `CDS`
`inference=...`. No `Name`. A model cut by the sequence's end has `partial=true` and NCBI's `start_range=.,<start>` or `end_range=<end>,.` on the genomic side that is cut.
Values are percent-encoded (`genome_io.gff3_attribute_value`).

**The identity round trip (`tests/test_gene_prediction_identity_roundtrip.py`).** BGC Mining reads the same genes from both routes: the GenBank
(`load_or_synthesize_genome_records` and `extract_gene_identity`) and the input FASTA with this GFF3 (`read_gff3_gene_models` and `create_records_from_fasta_gff`). "The
same" is the locus tag, the coordinates, the strand, the CDS parts and the translation, and also the gate's own protein and the report's genes. The test checks it on
synthetic genes (both strands, one to three exons, a model cut at each end, an ambiguity code, a record id with the pairs the FASTA + GFF3 reader cuts) and on the real
fragment (35 genes of geneML and Tiberius), and on the two Starbase exports (7 genes each, run by hand: both routes equal). No `translation unavailable` note, no `/pseudo`
and no transcript with more than one `ID` appears, and no exported CDS holds an internal `*`.

**The dot question (T544 D9; integration test).** A Step 0 GenBank of a record named `SSB000001.1` (a 60 kb slice of Af293 chromosome 6 around the gliotoxin cluster, the
24 genes geneML 1.3.2 predicts on it) was read by antiSMASH 8.0.4 (profile `full`, CASSIS included), FunBGCeX, `cassis.pl` and BiG-SCAPE through their `funsuite`
commands. **None refused a dot, so the fallback is not applied:** antiSMASH (1 region, NRPS + NRPS-like) kept all 24 tags in its JSON, region GenBank and CASSIS promoter tables; FunBGCeX kept all 24 in its analysis
table and found 2 BGCs (one is the gliotoxin cluster); `cassis.pl` ran on the anchor `SSB000001.1_g00110`; BiG-SCAPE 2.0.3 loaded the two BGCs and stored their 18 CDS (428 of the 2,632 MIBiG GenBank files it scans in every run
have a dotted locus tag). The antiSMASH, FunBGCeX and CASSIS runs are integration tests (`tests/test_gene_prediction_locus_tags_tools.py`; antiSMASH `full` takes about 13 minutes, `cassis.pl` 4); BiG-SCAPE's test takes over 40.

## 7. Report, status and provenance

> **As built (T547, T551).** The models, the status rule, the end-of-step line and the merge into the dataset (T547); `funsuite gene-prediction` writes the
> report (T551, `gene_prediction/step.py` `finish_step`, which closes it last with `finalize_report`), and every later card adds its part (T562 `evidence`,
> T564 `host_models`, T565 `curation`). The test reports of the web are built by hand (`tests/gene_prediction_testkit.py`).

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
  - `genes`: the intact models kept (locus tag, 1-based coordinates, strand, CDS segments with their GFF3 phase, `codon_start`, `partial_5`,
    `partial_3`, the protein's sequence key, the tools that proposed it, its support and its flags: `boundary_partial`, `ambiguous_residues`,
    `possible_truncation_at_lesion`, §5: a called lesion beyond the CDS, at the terminal stop codon or a frameshift inside the CDS; `lesion_in_intron`, T628, §5: a called frameshift or stop inside one of the model's own introns). `support.predictors_agreeing` is 1 for a model one predictor proposed; the protein-alignment counts stay `null` until T559 combines miniprot's alignments (T558 writes them: `evidence/miniprot_alignments.tsv`);
  - `rejected`, `deferred_lesion_loci`, `unsupported_candidates`, `evidence`, `host_models`, `curation`;
  - `host_models` (T564): `source` (`ncbi` | `file` | `none`), `status` (`used`, `not_requested`, `no_host`, `no_annotation`, `unavailable`, `placement_failed`) with its `reason`, the
    assembly and `annotation` (NCBI's name, provider, pipeline, status and release date), the `lookup` (every source tried and its outcome), the `placement` (route, full-length
    identity, sequence, span, strand, alternates, minimap2's version and options), every `fetch` (URL, accession.version, date, bytes, sha256, `cached`), the counts (in span,
    lifted, intact, clipped, indel-affected, translations checked and mismatched, defects by reason) and the GFF3 `validation`. The run is also a `host_curation` run record and
    strategy member (`host_models`), `failed` (the step is `degraded`) when the fetch failed or the sequence did not place on a named host (`answered` with a note naming the assemblies when only the organism's assemblies found by name were tried and none holds it: no sequenced host, T653; `answered` with the reason when an automatic lookup found no host or a host without annotation);
  - `starfish` and `starfish_captains` (T569, §4.10): the family loci of starfish's six gene families, the run directory BGC Mining reads when it skips starfish, the toolkit's versions and
    the candidate captains on Step 0's genes (`StarfishCaptain`, as BGC Mining's starfish run writes them); `null` / `[]` unless the run asked for starfish. The run is also a `family_finder` run record and strategy member (`starfish`);
  - `flags` and `step_status`.
  - `metadata` (T551): `gate` (the method, the parameters used, the counts of candidates, genes, kept and rejected, `rejected_by_rule`,
    `representative_not_first_rank`, and how many kept models are partial, ambiguous or truncated at a lesion), `locus_tags` (the pattern, prefix,
    separator, digits, step and `keep_dots`), `outputs` (each file written, with its sha256: the report cannot hold its own), `cpus` and `command`.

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
  A tree with no Step 0 report merges unchanged. The web reads both in one place, `utils/genePrediction.ts` (§9.4, T553).
- **Directories.** `gene_prediction/` is in `step_reports.REPORT_DIRECTORIES` and in `base.NON_MINING_RESULT_DIRS`: BGC Mining's
  scan for the mining tools' outputs skips it, so the predictors' own files (geneML's GFF3 among them) are never read as a mining
  tool's.
- **Determinism.** Two runs give identical outputs, and so do 1 and N threads (decision 17). Metal GPU runs are allowed only
  after an identity test against CPU runs **[T543 D4]**.

## 8. Evaluation

> **As built (T554):** regression fixtures and golden outputs; **no accuracy benchmark.**

This pack has no accuracy benchmark: the user removed benchmark v2 on 2026-10-29. T554's fixtures detect changes in the
output; they do not measure accuracy. Where host models are given, truth set v3 (itself made of host models) can no longer
score the curated output.

**The regression (T554; `tests/fixtures/gene_prediction/README.md`, `tests/gene_prediction_golden_kit.py`).** Three Starbase Starships (SSB000004.1, 19,953 bp;
SSB000002.1, 32,787 bp; SSB000003.1, 39,936 bp; CC BY 4.0, committed under `tests/fixtures/gene_prediction/starships/`) are the inputs of real runs of `funsuite gene-prediction --cpus 4`:
the default strategy `combined` and each single predictor on every Starship, and `combined --use-host-models --offline` on SSB000003.1 from the NCBI responses
recorded in `tests/fixtures/ncbi/` (T564), so the tests need no network. A golden is what a run wrote: `golden/<sample>/<label>/` (the GFF3 of the kept models; for `combined` also the GenBank, the proteins and
`rejected_models.tsv`) and a row of `golden/GOLDEN.tsv` (sha256 of each file, the Step 0 policy version, the thread count, the version, commit and model of every tool that answered, the
evidence identity, the platform). `tests/test_gene_prediction_regression.py` (integration tier) runs each again and compares byte for byte; **a difference is reported, not failed silently:
the tool versions that moved come first, then the gene lines that changed, then the command that records the golden again** (`python tests/gene_prediction_golden_kit.py --record`;
a bump of a tool, a platform pin, a thread count, a card that changes the output, such as T565, or a Step 0 policy bump all need it). A Step 0 -> BGC Mining golden (SSB000003.1: Step 0 with geneML, then antiSMASH 8.0.4 and
FunBGCeX 1.0.1) pins that the tools read exactly Step 0's genes (the three Starships hold no BGC). Lesion copies of one Starship gene (`scripts/make_lesion_fixtures.py`: a base deleted, a base
inserted, a C to T change that makes an in-frame stop) run through `combined` must keep no model with an internal stop or a frameshift and must not keep the broken gene whole
(`tests/test_gene_prediction_lesions.py`), and the guard must refuse the whole Af293 genome (`FUNSUITE_AF293_GENOME`). The unit tier (`tests/test_gene_prediction_fixtures.py`) checks the committed files against their sha256 and
`GOLDEN.tsv` and the script's output against the README. SSB000001.1 (115,598 bp, the Starship of at least 100 kb) is not covered: card T588.

### As built (T564): the host-genome models from NCBI at run time

**The decided exception.** The user decided on 2026-10-29 (T561 N1, U14) that the host genome's gene models are fetched from NCBI **at run time**: it is the one exception to
"no download at run time" (every program is still installed by `funsuite setup`; `funsuite setup --tools minimap2` installs minimap2 2.31 and GenomeTools 1.6.6 in
`funsuite-minimap2`). The exception is bounded (`gene_prediction/ncbi_fetch.py`):

- **cached**: one file per request under `~/.cache/funsuite/ncbi/` (`FUNSUITE_NCBI_CACHE_DIR`; else `$XDG_CACHE_HOME/funsuite/ncbi`), keyed by the accession.version
  (a search by name: the name), with a `.meta.json` beside it (URL, date, bytes, sha256). A cached file is read again only when its sha256 matches; it never expires;
- **recorded**: `host_models.fetches` lists every request or cache hit (URL, accession.version, kind, date of the original retrieval, bytes, sha256, `cached`);
- **loud on failure**: an unreachable network, an HTTP error, an answer that is not the record asked for and (with `--offline`) a cache that lacks the entry are all
  `host_models: unavailable (<reason>)`; the `host_curation` run record is `failed` (a supporting tool) and the step `degraded`, with the reason in its status;
  an outage stops the lookup (the next source would meet the same outage);
- **polite**: the one `NuccoreClient` of T491 (`ncbi_nuccore.py`): at most one request every 0.4 s (2.5 a second; E-utilities allow 3 a second without a key, the Datasets
  API 5, read from its `x-ratelimit-limit` response header on 2026-10-29), a few attempts with a back-off on a busy server, `tool=FunSuite-BGC-NP`, and `email` /
  `api_key` only when `FUNSUITE_NCBI_EMAIL` / `FUNSUITE_NCBI_API_KEY` (else `NCBI_API_KEY`) are set; the key is never in a recorded URL;
- **`--offline`** (`gene_prediction.offline`, T552) makes no request: the cache is read. A run first made online replays offline, byte for byte.

**The services** (verified 2026-10-29): NCBI Datasets v2 (`/genome/accession/{acc}/dataset_report`, `/sequence_reports`, `/download` of the genome package with
`GENOME_FASTA`, `GENOME_GFF` and `PROT_FASTA`, and `/genome/taxon/{name}/dataset_report` with `filters.assembly_version=current` and `filters.has_annotation=true`) and E-utilities
`efetch` (`rettype=fasta` or `gbwithparts`, with `seq_start` / `seq_stop`).

**1. The host, in the order tried** (`gene_prediction/host_lookup.py`; every step is a `host_models.lookup` entry with its outcome): `--host-assembly`, the sample sheet's
`host_assembly` (T552) - *explicit*: if the person names a host and it cannot be used, none other is looked for -, the GenBank `DBLINK Assembly:` line, the Starbase structured
comment's `Host-Assembly` (a value that is not a `GCA_` / `GCF_` accession, such as the JGI portal name `Penfla1`, is `not_an_accession`) and last the organism (with its strain)
searched at Datasets: the same strain first, RefSeq before GenBank, the better assembled, the newer, at most `name_candidates_max` (3) assemblies, each accepted only if the
sequence places on it at the same identity.

**2. The annotation** (T561 N2 item 4): RefSeq outranks GenBank. A GenBank assembly (`GCA_`) with a current paired RefSeq assembly (`GCF_`) that carries an annotation uses
the RefSeq one; otherwise the GenBank assembly's own annotation; an assembly with none is `no_annotation`. The annotation's name, provider, pipeline, status and release
date are recorded verbatim (`host_models.annotation`).

**3. The placement** - the cheapest reliable route first, minimap2 2.31 `-x asm5 -c --eqx --cs -N 50 --secondary=yes` (truth set v3), accepted at a **full-length identity**
of `TOOL_DEFAULTS["gene_prediction"]["host_models"]["min_identity"]` (0.99): the input bases identical to the host at an aligned position, divided by the input's length
(`gene_prediction/lift.py`). The alignments of one sequence and strand are one chain, taken best first and kept only where they cover input bases no better alignment covered;
a copy of the element on another sequence that also reaches the identity is counted in `placement.alternate_placements`. The host genome is used for the placement only.

| Route | When | What is fetched |
| --- | --- | --- |
| `coordinates` | a Starbase element row names a sequence of the assembly (by its GenBank or RefSeq accession, its name or chromosome name, from the sequence report) and an interval | the window of the sequence around the interval (`region_margin_bp` 10,000 each side) as GenBank with its features: the sequence is the target of minimap2 |
| `contig` | a sequence is named without coordinates (or they did not place the input) | the sequence whole as FASTA (up to `contig_max_bp`), then the GenBank window around the placed span with its features |
| `assembly` | nothing else placed the input | the Datasets genome package of the assembly (genome FASTA, GFF3, proteins) |

A placement below the identity gives `host_models: placement_failed` (and the lookup goes on to the next source, if it is not explicit). **When every assembly tried came from the organism's name** (none named by the option, the sample sheet, the record's DBLINK or the Starbase comment) and none holds the sequence, the host of the element is not sequenced: that is an answer, not a failure (T653, the user's decision of 2026-11-01). The `host_curation` run is `answered` with a note naming the assemblies ("no sequenced host holds this sequence: the 3 assemblies of its organism found by name (...) did not place it at identity >= 0.99, so the genes were predicted without host-genome models"), the step stays `complete` and its status sentence ends with that note (`HostModelsRecord.no_sequenced_host()`). A host named anywhere that does not place is still `failed` (the step `degraded`). In the same way an automatic lookup that identified no host (`no_host`) or found one without annotation (`no_annotation`, e.g. a DBLINK assembly NCBI holds unannotated) is `answered` with the record's reason as its note ("no host-genome models were used (no_annotation: ...), so the genes were predicted without them"), never "not requested": the run did ask for host models.

**4. The lift** (`lift.py`, pure) moves a host CDS **base by base through the alignment** (a move by offset inside every gap-free stretch; reverse-complemented when the input lies on
the host's minus strand) and flags what it finds: `clipped_end` (the placed span ends inside the CDS: the CDS is clipped and its phase recomputed, `(phase - lost) mod 3`),
`lift_indel_affected` (a deletion, a gap in the chain or an insertion inside the CDS) and `lift_seq_mismatch` (a substitution inside the CDS).

**5. Judging** (`host_models.py`, T551's `check_candidate`): every host CDS transcript in the placed span is judged by the gate **on the host sequence and on the input**, and the three kinds
of failure are kept apart: `host_model_defect` (it fails on the host itself, with the gate's rule: the host annotation is incomplete or wrong; 4.4 % of the representative models
of truth set v3), `lift_indel` (intact on the host, rejected on the input because an indel or a substitution inside the CDS makes the input differ from the host; never a host
error), `lift_clipped` (intact on the host, rejected on the input because the input's end cuts the gene), `ncbi_translation_mismatch` (the CDS translated from the host sequence is
not the protein NCBI states: FunSuite does not read that record as NCBI does) and `lift_translation_mismatch` (an unclipped, unflagged lifted CDS that does not translate to its
NCBI protein: a lift error). Pseudogenes (`/pseudo`, U5) and a CDS cut by the edge of the fetched window are left out and counted. Representative transcripts and overlaps among the
host transcripts are T565's. The lifted intact models are written as `host_models/host_models.gff3` and checked by `gt gff3validator`.

**6. `--host-models FILE`** skips 1-4: a GFF3 in the input's coordinates (the format `host_models/host_models.gff3` has) is judged by the gate on the input; its source tier is
`user_supplied` unless `FILE.provenance.json` says `refseq` or `genbank` (with the assembly and the annotation's name, provider, pipeline and release date). The file is never found
in the sample folder: a GFF3 beside the sequence is still refused by the guard.

**Measured on the Starbase exports** (2026-10-30, RefSeq before GenBank; the cache of the run is the card's recorded responses):

| Input | Host found by | Annotation | Route | Placement | Lifted / intact |
| --- | --- | --- | --- | --- | --- |
| SSB000003.1 (*Penicilliopsis zonata* CBS 506.65, 39,936 bp) | `DBLINK Assembly:` `GCF_001890105.1` | RefSeq (Annotation Propagation Pipeline, JGI annotation, 2017-10-03) | `contig` (NW_019208946.1, named without coordinates) | NW_019208946.1 11,998-51,933, minus strand, identity 1.0000 (its sha256 equals Starbase's `Sequence-SHA256`) | 20 / 17: `no_start_codon` 1 and `splice_site_class` 1 (host annotation errors), `lift_clipped` 1 |
| SSB000004.1 (*P. roqueforti* CBS 147310, 19,953 bp) | `DBLINK Assembly:` `GCA_023141305.1` (no paired RefSeq) | GenBank (Utrecht University, 2022-04-26) | `assembly` | JAKIKJ010000022.1 3,609-23,568, plus strand, identity 0.9991 (17 substitutions, one 7-bp deletion) | 2 / 1: `lift_indel` 1 (a substitution gives CBS147310_6839 an in-frame TAA on the input) |
| SSB000002.1 (*P. flavigenum* IBT14082, 32,787 bp; no DBLINK; `Host-Assembly: Penfla1` is a JGI name) | the organism name, the same strain (IBT 14082) | GenBank (Chalmers University of Technology, 2017-03-24) | `assembly` | MLQL01000047.1 23,760-56,546, minus strand, identity 1.0000 (Starbase's own JGI coordinates for scaffold 47) | 6 / 6 |

1. **Host models pass the gate** (§5). A failure is a `host_model_defect`, never adopted. Lift artefacts (`lift_indel`) are
   kept apart from host annotation errors. *(Built: T564, above.)*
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
7. **Family loci** (T568 S3, S4; T570, built: *As built (T570)* above): at a starfish family hit or a Pfam domain locus, the gate-passing candidate with
   the most complete family domain is kept (within 0.05 of the best, then the shared structure, then predictors first).
   Repaired projections (miniprot of the family references, extended to ATG and stop) are candidates too. No gene is made
   from a domain hit (T568 S4).
8. **Uncurated family domains** (T568 S7 and the user's additions): hits of a starfish family (its Pfam 38.2 entries,
   DUF3723_N included; for YR, DUF3435 and starfish's own YR calls) are merged per strand into loci. A locus that no kept
   model overlaps is registered at its location, tagged `uncurated`, never as a gene. At a YR locus the feature carries
   the captain family from Step 1's starfish search and parser (T569). Pseudogenes are not identified. Other Pfam domain
   loci are only reported. *(Built: T567 finds the Pfam domains, merges the hits per family and strand and links the loci to the kept models, above; T570 registers the empty loci of starfish's families, and the YR calls with their captain family, in the final `<sample>.gbk` and `<sample>.gff3`, *As built (T570)* above.)*

## 6. Outputs (`results/<sample>/gene_prediction/`)

> **As built (T551):** `<sample>.gbk`, `<sample>.gff3`, `<sample>.faa`, `rejected_models.tsv`, `gene_prediction.json`, the locus tags and the identity
> round trip. Built by T549, T550, T555, T556 and T557: `input/`, `raw/<tool>/` and `candidates/`; by T563: `raw/metaeuk/` and `evidence/` (§4.5). **Not built yet:** T564-T570 (host-model, domain and family tables).

| File | Content |
| --- | --- |
| `<sample>.gbk` | the input record plus one `gene`, one `mRNA` and one `CDS` per kept gene (below) and, since T570, one `misc_feature` per uncurated domain of a starfish family (`/standard_name`, `/db_xref="PFAM:..."`, `/inference`, `/note`; never a gene) |
| `<sample>.gff3` | the same models. The `CDS` lines of one protein share one `ID` (T409); `Name` is never written on `mRNA` or `CDS` lines (T402) |
| `<sample>.faa` | the proteins, `>SSB000001.1_g00010 seq_key=<64 hex digits>`: FunSuite's sequence key (sha256 of the normalised translation, `bgc_annotate.md` §1.5), the translation without its stop |
| `gene_prediction.json` | the report (§7) |
| `rejected_models.tsv` | the gate's rejections: `tool`, `candidate_id`, `start`, `end`, `strand`, `rule`, `value`, `reason`. The header is written even when nothing is rejected. |
| `host_model_defects.tsv` | every lifted host model that is not intact: `category`, the gate `rule`, ids, host and input coordinates, `flags`, `value`, `reason` (T564; for feedback to Starbase; the header is written even when there is none) |
| `host_models/` | `host_models.gff3` (the intact lifted models, validated by `gt gff3validator`, the format `--host-models` reads), `lifted.tsv` (every host transcript in the placed span with its verdict), `host_models.json` (standalone `funsuite host-models` only), `input/<id>.fa` and `raw/minimap2.<n>.*.paf` (T564) |
| `host_model_conflicts.tsv` | conflicts between an intact host model and a prediction, kept as predictions (T565) |
| `unsupported_candidates.tsv` | intact models the combination did not keep: `tool`, `candidate_id`, `start`, `end`, `strand`, `overlaps_locus_tag`, `reason` (T559; written by the combining strategies, the header even when empty) |
| `candidates/combination.tsv`, `raw/tsebra/`, `raw/evm/` | every model the combination judged with its support and fate; TSEBRA's gene sets, hints, configuration, output and scores; EVM's inputs, command list, partition outputs and GFF3 (T559, §4.11) |
| `evidence/family_loci.tsv` | the family-domain choice (T570): one row for each site where candidates competed: `site`, `locus_id`, `families`, the span, `outcome` (`kept`, `replaced`, `adopted`, `left_empty`), the model the combination had (`kept`), the model chosen (`chosen`, `chosen_source`), its `locus_tag`, `best_coverage`, `chosen_coverage`, `host_conflict`, every candidate as `tool:id:source:coverage` (the chosen one marked `*`) and the `reason` |
| `evidence/pfam_domain_hits.tsv`, `evidence/domain_loci.tsv`, `evidence/domain_loci.gff3` | the Pfam domain hits and the domain loci (per family and strand, merged within 1 kb), with the mobile-element class, the starfish family, the status (`covered`, `uncurated`, `domain_only`) and the kept models that overlap each (T567); the uncurated features are in the final `<sample>.gbk` / `.gff3` since T570 |
| `family_loci.tsv` | starfish and Pfam family loci: candidates, coverage, the choice and its reason; the uncurated domains registered (T569, T570) |
| `raw/<tool>/` | each predictor's own files, unchanged, and `console.txt` (its standard output and error) (T549) |
| `input/<record id>.fa` | the guard's uppercased sequence that the predictors read (T549) |
| `candidates/<tool>.gff3`, `.tsv`, `.run.json` | the normalised copy of the tool's GFF3, one row per transcript it proposed, and its run record (T549, §4.2) |
| `raw/metaeuk/`, `evidence/metaeuk_hits.tsv`, `evidence/metaeuk_preselection.tsv`, `evidence/metaeuk_protein_alignments.gff3`, `evidence/metaeuk.run.json` | MetaEuk's own files, every hit, the OrthoDB proteins miniprot aligns, the EVM protein-alignment track and the run record (T563, §4.5): evidence only, no candidate |
| `raw/miniprot/`, `evidence/miniprot_orthodb_proteins.faa`, `evidence/miniprot_alignments.tsv`, `evidence/miniprot_lesions.tsv`, `evidence/miniprot_protein_alignments.gff3`, `evidence/miniprot.run.json`, `candidates/miniprot.tsv` | miniprot's own GFF3, the OrthoDB records it aligned, every alignment with its class, every flagged site and lesion call, the EVM protein-alignment track of the intact alignments, the run record and the complete intact models as candidates (T558, §4.9): evidence only, no gene |

The sample name is the sample folder's, or the stem of the `--assembly` file (§3). A run removes the files of an earlier run (the five above) before it
starts and writes none of them when no predictor answered, so a stale GenBank is never read as this run's.

**Locus tags (T544 D9; `gene_prediction/locus_tags.py`).** `<record id>_g<NNNNN>`: the record's id (the VERSION id, `SSB000001.1`), `_g`, and an
ordinal that grows by 10 in order of the gene's start position, with at least five digits: `SSB000001.1_g00010`, `SSB000001.1_g00020` ... They are
assigned after the whole gate, so they depend on the final set of genes only; the steps of ten leave room for a model a later card finds. The scheme's
numbers are `TOOL_DEFAULTS["gene_prediction"]["locus_tag"]` and the report records the pattern (`metadata.locus_tags`). A tag holds letters, digits, `.`, `_`
and `-` (any other character of the record id becomes `_`); the pairs `-T` and `.t` of a record id lose their separator, because
`create_records_from_fasta_gff` cuts a locus tag at them (it reads a transcript suffix off an NCBI gene id), and both routes must read the same tag. **The `.`
stays in the tag:** the decision keeps the record id whole and falls back to `<record id with "." replaced by "_">` only if a tool of BGC Mining refuses a dot.
`tests/test_gene_prediction_locus_tags_tools.py` (integration tier) runs the tools on a Step 0 GenBank of a record named `SSB000001.1`; see *the dot
question* below for the result. `TOOL_DEFAULTS["gene_prediction"]["locus_tag"]["keep_dots"]` is the switch of the fallback.

**The GenBank (`<sample>.gbk`).** The input record read back with Biopython and written with the genes added: its `LOCUS` name, `VERSION`, `DEFINITION`,
`DBLINK`, `source` feature, structured `COMMENT` (parsed and written again by Biopython, whose line layout differs but whose parsed content is equal: checked on
the Starbase exports SSB000004.1 and SSB000002.1) and sequence are the input's. A FASTA input gives a record made from the FASTA alone (its id and the text
after it; molecule type DNA, linear; no `source` feature: nothing is invented). A record id of more than 16 characters widens the `LOCUS` line, as the 2018 GenBank
standard allows, so that `LOCUS` and `VERSION` agree (`docs/bgc_mining.md` §4.1.1). Each kept gene is:

| Feature | Location | Qualifiers |
| --- | --- | --- |
| `gene` | the CDS span | `/locus_tag` |
| `mRNA` | the CDS parts (no UTR is predicted) | `/locus_tag` |
| `CDS` | the CDS parts, `complement(join(...))` on the minus strand | `/locus_tag`, `/codon_start` (1, 2 or 3), `/transl_table=1`, `/inference="ab initio prediction:geneML:1.3.2"`, `/translation` (the gate's protein: the one `derive_cds_translation` derives from the location) |

A model cut by the sequence's end has `<` on its low coordinate or `>` on its high one, on all three locations. Nothing functional is written (decision 34): no
`/note`, `/product`, `/gene`, `/function`, `/EC_number`, `/db_xref`, `/pseudo`, and no `/protein_id`. `/inference` names the predictor, as INSDC asks for a prediction;
the identity cut of the input readers drops it, as designed.

**The GFF3 (`<sample>.gff3`).** `##gff-version 3` and `##sequence-region <id> 1 <length>`, source `FunSuite-GenePrediction`. A `gene` (`ID=<tag>`), an `mRNA`
(`ID=<tag>_mRNA`, `Parent=<tag>`) and one `CDS` line for each part, all with `ID=<tag>_CDS` and `Parent=<tag>_mRNA` (one `ID` for the lines of a protein, T409), `locus_tag=<tag>`
on every line, the GFF3 `phase` of each part counted from its 5' end in transcript order (the same as `/codon_start` and the parts' lengths imply), and on the `CDS`
`inference=...`. No `Name`. A model cut by the sequence's end has `partial=true` and NCBI's `start_range=.,<start>` or `end_range=<end>,.` on the genomic side that is cut.
Values are percent-encoded (`genome_io.gff3_attribute_value`).

**The identity round trip (`tests/test_gene_prediction_identity_roundtrip.py`).** BGC Mining reads the same genes from both routes: the GenBank
(`load_or_synthesize_genome_records` and `extract_gene_identity`) and the input FASTA with this GFF3 (`read_gff3_gene_models` and `create_records_from_fasta_gff`). "The
same" is the locus tag, the coordinates, the strand, the CDS parts and the translation, and also the gate's own protein and the report's genes. The test checks it on
synthetic genes (both strands, one to three exons, a model cut at each end, an ambiguity code, a record id with the pairs the FASTA + GFF3 reader cuts) and on the real
fragment (35 genes of geneML and Tiberius), and on the two Starbase exports (7 genes each, run by hand: both routes equal). No `translation unavailable` note, no `/pseudo`
and no transcript with more than one `ID` appears, and no exported CDS holds an internal `*`.

**The dot question (T544 D9; integration test).** A Step 0 GenBank of a record named `SSB000001.1` (a 60 kb slice of Af293 chromosome 6 around the gliotoxin cluster, the
24 genes geneML 1.3.2 predicts on it) was read by antiSMASH 8.0.4 (profile `full`, CASSIS included), FunBGCeX, `cassis.pl` and BiG-SCAPE through their `funsuite`
commands. **None refused a dot, so the fallback is not applied:** antiSMASH (1 region, NRPS + NRPS-like) kept all 24 tags in its JSON, region GenBank and CASSIS promoter tables; FunBGCeX kept all 24 in its analysis
table and found 2 BGCs (one is the gliotoxin cluster); `cassis.pl` ran on the anchor `SSB000001.1_g00110`; BiG-SCAPE 2.0.3 loaded the two BGCs and stored their 18 CDS (428 of the 2,632 MIBiG GenBank files it scans in every run
have a dotted locus tag). The antiSMASH, FunBGCeX and CASSIS runs are integration tests (`tests/test_gene_prediction_locus_tags_tools.py`; antiSMASH `full` takes about 13 minutes, `cassis.pl` 4); BiG-SCAPE's test takes over 40.

## 7. Report, status and provenance

> **As built (T547, T551).** The models, the status rule, the end-of-step line and the merge into the dataset (T547); `funsuite gene-prediction` writes the
> report (T551, `gene_prediction/step.py` `finish_step`, which closes it last with `finalize_report`), and every later card adds its part (T562 `evidence`,
> T564 `host_models`, T565 `curation`). The test reports of the web are built by hand (`tests/gene_prediction_testkit.py`).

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
  - `genes`: the intact models kept (locus tag, 1-based coordinates, strand, CDS segments with their GFF3 phase, `codon_start`, `partial_5`,
    `partial_3`, the protein's sequence key, the tools that proposed it, its support and its flags: `boundary_partial`, `ambiguous_residues`,
    `possible_truncation_at_lesion`, §5: a called lesion beyond the CDS, at the terminal stop codon or a frameshift inside the CDS; `lesion_in_intron`, T628, §5: a called frameshift or stop inside one of the model's own introns). `support.predictors_agreeing` is 1 for a model one predictor proposed; the protein-alignment counts stay `null` until T559 combines miniprot's alignments (T558 writes them: `evidence/miniprot_alignments.tsv`);
  - `rejected`, `deferred_lesion_loci`, `unsupported_candidates`, `evidence`, `host_models`, `curation`;
  - `host_models` (T564): `source` (`ncbi` | `file` | `none`), `status` (`used`, `not_requested`, `no_host`, `no_annotation`, `unavailable`, `placement_failed`) with its `reason`, the
    assembly and `annotation` (NCBI's name, provider, pipeline, status and release date), the `lookup` (every source tried and its outcome), the `placement` (route, full-length
    identity, sequence, span, strand, alternates, minimap2's version and options), every `fetch` (URL, accession.version, date, bytes, sha256, `cached`), the counts (in span,
    lifted, intact, clipped, indel-affected, translations checked and mismatched, defects by reason) and the GFF3 `validation`. The run is also a `host_curation` run record and
    strategy member (`host_models`), `failed` (the step is `degraded`) when the fetch failed or the sequence did not place on a named host (`answered` with a note naming the assemblies when only the organism's assemblies found by name were tried and none holds it: no sequenced host, T653; `answered` with the reason when an automatic lookup found no host or a host without annotation);
  - `starfish` and `starfish_captains` (T569, §4.10): the family loci of starfish's six gene families, the run directory BGC Mining reads when it skips starfish, the toolkit's versions and
    the candidate captains on Step 0's genes (`StarfishCaptain`, as BGC Mining's starfish run writes them); `null` / `[]` unless the run asked for starfish. The run is also a `family_finder` run record and strategy member (`starfish`);
  - `flags` and `step_status`.
  - `metadata` (T551): `gate` (the method, the parameters used, the counts of candidates, genes, kept and rejected, `rejected_by_rule`,
    `representative_not_first_rank`, and how many kept models are partial, ambiguous or truncated at a lesion), `locus_tags` (the pattern, prefix,
    separator, digits, step and `keep_dots`), `outputs` (each file written, with its sha256: the report cannot hold its own), `cpus` and `command`.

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
  A tree with no Step 0 report merges unchanged. The web reads both in one place, `utils/genePrediction.ts` (§9.4, T553).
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

## 9. Step 0 in the web **[T553, board decision 65]**

A web job runs Step 0 only when the launcher's box is ticked. The server runs **the command the CLI runs**, `funsuite gene-prediction`, as a subprocess
of its own interpreter, before BGC Mining, so the guard, the strategy, the intact-model gate, the locus tags and the hand-off (§3.1) are the CLI's own
code (`server/gene_prediction_job.py`, `server/pipeline_runner.py`). No threshold is sent (decision 21): the size limit is
`TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"]` and the launcher shows the number the server reports.

### 9.1 The request and the endpoints

- `POST /api/pipeline/start` takes `gene_prediction` (a JSON boolean; anything else is a 400, never coerced), and, only when it is `true`,
  `gene_prediction_strategy` and `gene_prediction_host_models` (`ncbi` default, `offline`, `file`, `none`). The two fields without the box ticked are a 400.
  A sample name that Step 0 would change when it names its files (`<sample>.gbk`, `.gff3`, `.faa`: letters, digits, `.`, `-`, `_`) is a 400.
- `GET /api/pipeline/gene-prediction` gives the launcher what it offers: the size limit, every strategy with whether it can run now and why not, the
  host-model ways with their sentences, the upload extensions and size, and the network note. Read-only, the same for everyone.
- `POST /api/upload-host-models?sample=<staged sample>` stores one GFF3 for a staged genome (`.gff3` or `.gff`, at most 256 MiB, through
  `server/multipart.py`; the allow-list is the extension). The file is stored by the server at `<upload dir>/.launcher_inputs/<staged sample>/host_models.gff3`,
  never in the genome's folder (Step 0's input guard refuses a GFF3 beside the sequence) and never at a path the request names: a request carries no path.
- `GET /api/results/gene-prediction-files?sample=<s>` lists Step 0's files; adding `&file=<role>` sends one as an attachment. The role is matched against
  an allow-list (`genbank`, `gff3`, `proteins`, `rejected`, `report`), never joined to a path first; the name is the one the step gives that role for the
  sample its report names, and the file is sent only if it is a regular file whose real path, links followed, is inside `gene_prediction/` (400 / 404 / 403,
  the pattern of BGC Annotate's `annotation-exports`).

### 9.2 What `combined` does in a web job

Since T559 the decided default `combined` can run: a request that ticks the box with no strategy runs `combined`, the launcher preselects it, and `combined_evm`
(EVidenceModeler as the consensus) and the single-predictor strategies ("for tests and comparison") are listed beside it. A web job still never runs one predictor
in the place of the strategy it was asked for (T552's rule: no silent fallback): a strategy that cannot run is **refused with the reason** (400). Each strategy
carries the setup `tools` it needs (`strategy_tools`), and `GET /api/tools/availability` reports every tool of every strategy, so the launcher blocks a start the
server's own pre-flight would refuse. The strategies are read from `runnable_strategies()` and `STRATEGY_HELP` (the memory and time of each are the measurements of
§4.11, never typed in the page).

### 9.3 The stage, the cards and the hand-off

- `PIPELINE_STAGES` gains Step 0 first, `optIn: true`, with two cards, `gene_prediction` (the step's runner) and `host_models` (the host genome's models).
  The job record carries `gene_prediction` (the request) and `requested_stages`; a stage whose box was not ticked is `bypassed` on its cards and
  **Not requested** on the Progress page, which counts "N of M pipeline steps run" over the stages that were asked for.
- A ticked job starts the Step 0 stage first. The pre-flights of every step the job will run (no downloads, no tool started) run inside that stage, then
  the guard runs in process: an input it refuses fails the job with the guard's reasons before any predictor is started. The step runs under the job's
  stop switch, so a cancel terminates `funsuite gene-prediction` and the tools it started, its cards turn `stopped` and no later step starts. BGC Mining then reads Step 0's GenBank by name
  (`discover_bgcs(from_gene_prediction=True)`, §3.1), and the dataset records `metadata.input_from_step = "gene_prediction"`,
  `metadata.gene_prediction.read_by_bgc_mining` and the request in `metadata.parameters.gene_prediction` (`{"requested": false}` when the box was not ticked).
  Zero genes predicted is a result, flagged `no_gene_predicted`; the job warns and BGC Mining runs on an annotation with no gene.
- A job whose box is not ticked runs exactly as before: Step 0's cards are `bypassed`, nothing is read from `gene_prediction/` and the dataset has no
  Gene Prediction record.

### 9.4 What the web shows

- **Launcher.** One unticked checkbox, "Predict the genes of the sequence first with Gene Prediction (opt-in)", before the BGC Mining engines (the checkbox pattern of
  T405 and T408). Ticked, it shows the strategy select ("Choose a strategy..." when none can run), the four ways to have the host models as radios (the
  upload is made at once, the file input is labelled), the size limit, a note, when the staged genome is a FASTA with no GFF3, that BGC Mining needs gene models and Step 0 can predict them, and the network note. The launcher
  blocks Start with the reason while the box is ticked and a choice is missing.
- **The network note** (the same words in the launcher, on the Progress card and on the results page; `utils/genePrediction.ts` mirrors
  `gene_prediction_job.NETWORK_NOTE` and a test compares them):

  > Gene Prediction asks NCBI for the host genome's gene models while it runs (the NCBI Datasets and E-utilities services, over HTTPS, from this server). This is the one place FunSuite downloads at run time. Each answer is cached on the server, recorded in the report with its URL, size and checksum, and a failure is reported, never hidden: the step is then degraded. Choose offline to make no request.

- **Results page** `#/gene-prediction`, and a "Step 0" tab in the strip only when the loaded dataset holds a Gene Prediction record. It shows the status
  level and the recorded reasons, the run facts (strategy, policy version, size limit, input record, genes kept), the predictors with their versions, the
  gate's rejections by rule, the host genome (how it was found, what was requested of NCBI and how many answers were cached), the curation, whether BGC
  Mining read the output, and the files as downloads. A section the record has nothing for says why in the producer's words, and a dataset that has
  no record says whether the job did not ask for the step or the record is missing; no component is drawn empty (T429's rule). It needs no BGC: a Starship may have none.
- **One reader.** `web/src/utils/genePrediction.ts` is the only file whose code reads `metadata.gene_prediction` and
  `metadata.parameters.gene_prediction`; `utils/genePredictionLauncher.ts` reads the launcher's options and `utils/genePredictionFiles.ts` the listing
  (`frontendGuidelines.test.mjs` fails a read elsewhere). The data contract is `GenePredictionSummary` (`consolidation/models.py`,
  `docs/data_dictionary.md` §14.R to §14.Z, `web/src/types/bgc.ts`).
