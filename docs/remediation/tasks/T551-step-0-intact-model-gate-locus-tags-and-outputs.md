# T551 · Intact-model gate, locus tags and the Step 0 outputs (annotated GenBank, GFF3, proteins) that BGC Mining reads

**Status:** done (branch `t551-step0-intact-gate-locus-tags-outputs`, stacked on `t550-step0-tiberius-runner`, this commit; verified: 77 gate tests, 28 writer tests, 11 identity round-trip tests, 22 mutants of the gate, writers and locus tags all killed, the full unit tier (8,587 passed), ruff 0, snakefmt, `snakemake -n`, web tests (2,078 passed, 0 failed) and build; real runs: geneML 1.3.2 through `funsuite gene-prediction --strategy geneml` on the Af293 fragment, the gliotoxin slice and the Starbase exports SSB000004.1 and SSB000002.1, both identity routes equal on each; the `.` in a locus tag accepted by antiSMASH 8.0.4 (profile `full`), FunBGCeX, `cassis.pl` and BiG-SCAPE 2.0.3 (the integration tests of the first three passed; BiG-SCAPE's was run by hand); unverified: the BiG-SCAPE integration test as a test (its run takes 43 minutes), Tiberius end to end, a Starship of 100 kb or more, the lesion evidence of T558 on real alignments)

**Feature:** Step 0 · Gene Prediction · lane Core, position 3

Python · effort L · depends on: T544 (decided), T547, T549 · spec `docs/gene_prediction.md` §5–§6

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

The user's scope keeps only intact protein-coding genes; pseudogenes and models with internal stops are for a future module.
The gate makes that explicit and auditable. The outputs are what BGC Mining reads: their identity (locus tag, coordinates,
gene model, translation) must survive FunSuite's own readers unchanged on both input routes.

## Task

1. **Gate** (`gene_prediction/gate.py`, pure). It applies every T544 rule from `TOOL_DEFAULTS["gene_prediction"]["gate"]`
   (policy version 1.0.0):
   - translation with table 1 (Biopython, exactly as `genome_io.derive_cds_translation` derives it);
   - internal stop; ATG start and stop codon; length divisible by 3;
   - boundary-partial ends;
   - minimum CDS intron, and splice classes read from the sequence;
   - one representative transcript, taken from the predictor's own rank (*verify* what geneML's `transcript_variant` order
     means);
   - same-strand overlap resolution;
   - IUPAC `X` flags.

   Each rejection goes to `rejected_models.tsv` (source, coordinates, rule, value).
2. **Locus tags** (T544 D9) by start position. Test the `.`-in-tag question on the fixtures with antiSMASH 8.0.4, FunBGCeX,
   CASSIS and BiG-SCAPE (integration tier), and apply the decided fallback if one fails.
3. **Writers** (`gene_prediction/outputs.py`):
   - **`<sample>.gbk`:** the input record unchanged (its `source` feature and structured comments kept), plus `gene` /
     `mRNA` / `CDS` features with `/locus_tag`, `/codon_start`, `/transl_table=1`, `/translation` and `/inference`.
     Coordinates are converted to Biopython 0-based only inside `genome_io`.
   - **`<sample>.gff3`:** one `ID` per CDS group; no `Name` on `mRNA`/`CDS`; percent-encoded values.
   - **`<sample>.faa`:** headers carry the FunSuite sequence key.
   - **Report:** the `GenePredictionReport` fields of T547.
4. **Identity round trip.** FunSuite's own readers must read the same genes from both routes:
   - `extract_gene_identity` and `load_or_synthesize_genome_records` on the GenBank;
   - `read_gff3_gene_models` and `create_records_from_fasta_gff` on the FASTA + GFF3.

   "The same" means locus tags, coordinates, strands, segments and translations. No `translation unavailable` note may
   appear, no `/pseudo`, and no "more than one ID" note.

## Files

`src/funsuite_bgc_np/gene_prediction/gate.py` · `src/funsuite_bgc_np/gene_prediction/locus_tags.py` · `src/funsuite_bgc_np/gene_prediction/outputs.py` ·
`src/funsuite_bgc_np/defaults.py` · `tests/test_gene_prediction_gate.py` · `tests/test_gene_prediction_outputs.py` ·
`tests/test_gene_prediction_identity_roundtrip.py` · `docs/gene_prediction.md` §5–§6

## Verify

```bash
python -m pytest tests/test_gene_prediction_gate.py tests/test_gene_prediction_outputs.py tests/test_gene_prediction_identity_roundtrip.py -q
```

## Acceptance

- One synthetic test per gate rule:
  - an internal stop;
  - a 19-nt and a 20-nt intron;
  - GC–AG and AT–AC introns;
  - partials at both ends;
  - a non-ATG complete model;
  - a same-strand overlap;
  - an IUPAC codon;
  - a lesion-flagged homologue.
- The identity round trip holds on both routes.
- No exported CDS has an internal `*`.

Commit: `feat(gene-prediction): intact-model gate, locus tags and annotated outputs (T551)`

## Outcome

Stacked on T550 (`t550-step0-tiberius-runner`, e93f27b0, which holds T549); `origin/main` (T562, 8fb20168) merged after the feature commit (conflicts in `defaults.py`, `__init__.py`, the README and the specification: both cards' text kept; the policy version, 1.1.0 in T562, is 1.2.0). Files: `gene_prediction/gate.py`, `locus_tags.py`, `outputs.py`
and `step.py` (new), `defaults.py`, `consolidation/genome_io.py`, `consolidation/models.py`, `cli.py`, `docs/gene_prediction.md` §5-§7, and the tests listed in the card plus a synthetic-gene
kit (`tests/gene_prediction_gate_testkit.py`) and an integration test (`tests/test_gene_prediction_locus_tags_tools.py`).

- **The gate** is `apply_gate` (pure, §5 of the specification): the eleven rules of `GATE_RULES`, the values of `TOOL_DEFAULTS["gene_prediction"]["gate"]` (D1-D10 as decided), one test for each rule
  (an internal stop; ATG start, stop, frame, declared phase; a 19-nt and a 20-nt intron; GC-AG, AT-AC and CT-AC; partial at the start, the end, both ends and away from them, with the exact room
  that makes a cut; a same-strand overlap; an IUPAC codon; a lesion-flagged homologue and a deferred lesion locus; the representative transcript). The protein is derived by `derive_cds_translation` on the
  location the writers use, so the translation every later step derives is the gate's. 22 mutants (an intron boundary, the splice orientation, the room of a partial end, the overlap order, the
  isoform rule, the `CDS` ID, the minus-strand location, stale files ...) are each killed by these tests.
- **geneML's transcript order (the "verify" of the card).** Read in the 1.3.2 wheel: the transcripts of a locus are sorted by CDS length (longest first), then score, then coordinates, numbered `_mRNA1` ...
  in that order, and `_mRNA1` is labelled `PRIMARY` (`produce_genes.py` `assign_transcripts_to_genes`, `types.py` `Gene.__post_init__`). So "the predictor's own first rank" is the longest CDS, not the best score.
  The gate takes the first intact transcript in that order; the rank, and how many genes were kept with a transcript that is not the first, are in the report (`metadata.gate.representative_not_first_rank`).
- **Decisions taken inside the card (reversible).** (1) When a gene's first-ranked transcript is defective and another is intact, the gene is kept with the intact one (the card says "the predictor's own first
  rank"; keeping the gene loses fewer genes and the count says it happened). On the real data this never occurred. (2) A partial end is defined by room: the sequence must have no room for the missing
  bases (3 for a start codon or a stop, `3 - p` for a codon cut at phase `p`). (3) `phase_mismatch` rejects a CDS whose declared GFF3 phase disagrees with its lengths. (4) `boundary_partial` is a gene flag
  (D2 names it; the contract gained it in `models.py`, `bgc.ts`, the dictionary and `dataIngestion.test.mjs`, set exactly when `partial_5` or `partial_3` is). (5) The Step 0 policy version is 1.2.0
  (T544 and this card say "policy version 1.0.0" for the gate; T546 had made 1.0.0 with the guard alone, T562 moved it to 1.1.0 for the evidence sets, and the pack's rule is that a card that adds a rule bumps it; the
  hand-built reports of the web follow the defaults). (6) IUPAC codons are flagged by their bases and translate as Biopython's standard table does (`X`, the one residue every resolution gives, or `B`/`Z`/`J`), not always `X`.
- **Locus tags** (`locus_tags.py`): `<record id>_g<NNNNN>`, steps of ten by start position; the pairs `-T` and `.t` of a record id lose their separator because the FASTA + GFF3 reader cuts a locus tag there (the
  identity test fails without it: on a record id such as `Scaf-T9.t4` the two routes read different tags).
- **The `.` in a tag (D9, integration test).** A 60 kb slice of Af293 chromosome 6 around the gliotoxin cluster, named `SSB000001.1`, with the 24 genes geneML predicts: antiSMASH 8.0.4 profile `full`
  (CASSIS stage included; 1 region, NRPS + NRPS-like) kept all 24 tags in its JSON, region GenBank and promoter tables; FunBGCeX kept all 24 in its analysis table (none became `PROTEIN<n>`) and found 2 BGCs
  (one is the gliotoxin cluster, similarity 98.8 to FBGC00058); `cassis.pl` ran on the anchor `SSB000001.1_g00110` and exited 0 on the contig `SSB000001.1`; BiG-SCAPE 2.0.3 (run by hand, 42.5 minutes with its scan of the 2,632 MIBiG references) loaded the two dotted BGCs of FunBGCeX and stored their 18 CDS beside the 42,558
  of MIBiG. (428 of the 2,632 MIBiG GenBank files that BiG-SCAPE scans in every run have a locus tag with a dot, `AAS90022.1`.) The integration tests of antiSMASH, FunBGCeX and `cassis.pl` passed (antiSMASH and CASSIS together 10 min 42 s, FunBGCeX 10 s). **No tool refused a dot, so the fallback B is not applied** (`keep_dots` stays true).
- **Outputs** (§6): `<sample>.gbk` (the input record read back, parsed content equal on the two Starbase exports, plus `gene`/`mRNA`/`CDS`), `<sample>.gff3`, `<sample>.faa`, `rejected_models.tsv`,
  `gene_prediction.json` (closed last with `finalize_report`; a failed predictor gives a `failed` report and no gene file; the files of an earlier run are removed first).
- **Real runs** (geneML 1.3.2, rebuilt in a scratch environment from `workflow/envs/geneml.yaml`; Tiberius not rebuilt, its recorded structures were used): Af293 chromosome 1 fragment (60 kb): geneML 36 candidates in
  22 genes, 22 kept, 14 `non_representative_transcript`; Tiberius 14 candidates, 13 kept, 1 `intron_too_short` (g2_t1, a 19-nt intron at 11328-11346: a real case of D3). Gliotoxin slice (60 kb): 31 candidates in 24
  genes, 24 kept, 7 `non_representative_transcript`. Starship SSB000004.1 (19,953 bp, *P. roqueforti*): 8 candidates in 7 genes, 7 kept, 1 `non_representative_transcript`. Starship SSB000002.1 (32,787 bp, *P. flavigenum*):
  7 candidates, 7 kept, none rejected. No model was partial or ambiguous on any of them. On the two Starships and the fragments both routes (the GenBank; the FASTA with the GFF3) read the same locus tags, coordinates, strands, parts
  and translations. The Starbase files were read from the user's checkout and not copied: T554 builds the fixtures and checks their licence.
- **Beyond the card:** the standalone `funsuite geneml` and `funsuite tiberius` stay at the candidates and say which command gates them; `funsuite gene-prediction` shows a third tool line (gate, tags, outputs); the sample
  id of a report is the folder's name or the stem of the `--assembly` file; a record id longer than 16 characters widens the GenBank `LOCUS` line (Biopython's warning is silenced there); a 60 kb gliotoxin-slice
  fixture (`tests/fixtures/gene_prediction/real/af293_chr6_gliotoxin60k.fasta` and its recorded structures) was added for the integration test.
- **Not verified:** the BiG-SCAPE integration test as a test (more than 40 minutes; its assertions were checked by hand against the manual run's log and database); Tiberius through the new step on a real run (its environment was not rebuilt; the candidates of its recorded run go through the
  same code and both routes); a Starship of 100 kb or more (geneML's dynamic threshold); the lesion rules on real miniprot alignments (T558); an input with an ambiguity code or a model cut by the sequence's end from a real predictor
  (none occurred; synthetic tests only); the web (nothing reads Step 0 yet, T553).
