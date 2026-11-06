# T679 · The `phibase` annotator: virulence-phenotype homology transfer, kept apart from function transfer

**Status:** done (branch `t679-phibase-annotator`, its tip commit; the annotator `phibase` and `funsuite phibase`: 1 new test file of 41 unit tests (0.8 s) and 1 integration test with the real DIAMOND, the unit tier and the web tests green, a real search of 15 proteins against the installed asset in 2 s; the floors are T270's and provisional until T688, no row is E1; unverified: a full pipeline run with the annotator inside a Snakemake or web job, the Linux host, and the web rendered in a browser (only the annotator list changed))

**Feature:** BGC Annotate (Step 2) · virulence submodule · annotator `phibase` (default)

The search half of T678. A DIAMOND search of the scope's proteins against the pinned PHI-base partitions,
emitting a new feature type `phi_hit` that transfers a **virulence phenotype**, never a function.

## Why this card exists

PHI-base must not be added as a fifth database of `reference_homology` (T270). T270's `ref_hit` rows transfer
*function* and feed P1, the reaction-class and protein-class machinery; a PHI-base record states that deleting a
gene changed a pathogen's virulence, which is a **phenotype of a mutant**, not a molecular function. Folding the
two together would let "reduced virulence in *Fusarium graminearum*" set a biosynthetic class. A separate
annotator and a separate feature type keep the two axes apart, which is the whole point of D1 in T677.

## Evidence

- Phenotype distribution within Pezizomycotina in the pinned release: `reduced virulence` 4,025 interactions,
  `unaffected pathogenicity` 2,602, `loss of pathogenicity` 790, `effector (plant avirulence determinant)` 611,
  `increased virulence (hypervirulence)` 311, `lethal` 142.
- `unaffected pathogenicity` is **2,602 interactions of tested negatives** — genes assayed and found not to
  matter. These are the most valuable rows in the file and must be transferred as such, not discarded: a hit to
  a tested-negative reference is evidence *against* a virulence association.
- Mammalian-host Pezizomycotina: 372 interactions / 258 distinct proteins / 13 species; 182 carrying `reduced
  virulence` or `loss of pathogenicity`; **0** effector-labelled.
- A pipeline claim for a human-pathogen gene is defensible at E1–E2 only in the form *"homologous to a PHI-base
  protein with phenotype reduced virulence / loss of pathogenicity in <species> on a mammalian host"*
  (`effector_review.md` §5.7).

## Task

1. New feature type **`phi_hit`** (owner: this card), gene scope, evidence class `sequence_similarity`,
   annotator `phibase`, added to `annotation_vocab.yaml` and `docs/bgc_annotate.md` §4.1 in T677's bump.
2. One DIAMOND search per enabled partition over the scope's distinct sequence keys, through the runner's cache
   like every other annotator. Under `host_context` `plant` or `animal` only that partition is searched; under
   `both` or `unknown` both are, and the row records which.
3. `qualifiers` carry, per hit: `phi_base_id`, `pathogen_species`, `pathogen_taxid`, `host_species`,
   `host_kingdom`, `phenotype`, `pubmed`, `same_genus` (the query organism's genus equals the reference's, from
   the pinned NCBI taxdump), `host_dual`, and `tested_negative: true` for an `unaffected pathogenicity`
   reference. `identity`, `q_coverage`, `t_coverage`, `evalue` and `score` use the standard columns.
4. **`level_hint` by the rule below**, which reconciliation (T686) may cap but not raise:
   - `E2` — phenotype `loss of pathogenicity` or `effector`, identity ≥ the policy floor, both coverages ≥ the
     policy floor, **and** `same_genus`. (`E1` is reserved: see item 5.)
   - `E3` — the same phenotypes cross-genus, or `reduced virulence` / `increased virulence` at any distance.
   - `E4` — an alignment below the identity or coverage floor.
   - A `tested_negative` row is **E3 evidence against** and is never a positive vote; it is recorded with
     `polarity: negative` and reconciliation reports it in the gene's summary.
5. **`E1` is not claimed by this annotator at first release.** Rationale: FunSuite's E1 means a characterized
   reference whose *function* is experimentally shown (§5); a knock-out phenotype is experimental evidence of a
   *contribution to virulence*, which is a different claim. Whether a within-genus `loss of pathogenicity`
   transfer earns E1 on the virulence axis is a measurement T688 makes and a policy bump then applies.
6. The identity, coverage and bitscore floors are **named constants** in
   `TOOL_DEFAULTS["bgc_annotate"]["phibase"]`, starting at the T270 values and calibrated by T688 separately
   for the plant and animal tracks and for within- vs cross-genus transfer (T688 measurement 1).
7. One tool-run record per partition searched, with `db_version` = the pinned release tag.

## Files

`src/funsuite_bgc_np/bgc_annotate/phibase.py`, `src/funsuite_bgc_np/bgc_annotate/runner.py`,
`src/funsuite_bgc_np/annotation_vocab.yaml`, `src/funsuite_bgc_np/defaults.py`,
`workflow/scripts/adapters/phibase.py`, `workflow/scripts/factory.py`,
`src/funsuite_bgc_np/server/pipeline_runner.py`, `docs/bgc_annotate.md`,
`tests/test_annotation_phibase.py`.

## Acceptance

On a fixture of 10 proteins with a planted PHI-base homologue, the annotator writes one `phi_hit` row per hit
with the qualifiers above; a `tested_negative` reference gives a `polarity: negative` row; a cross-genus
`loss of pathogenicity` hit is hinted E3 and a within-genus one E2; no row carries E1. Unit tests use a
cut-down database and run well under a second.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T669 is board **T679**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

`same_genus` and the host track need the query organism and the host context: read the organism with the taxon relation of `reference_homology` (`taxon_relation.py`, T437) and the host context from T677.

## Decided

Nothing was asked of the user. The choices below were taken in the build, within the card and the board import; each is a place the orchestrator or the user can overturn.

## Outcome

**Built.** `src/funsuite_bgc_np/bgc_annotate/phibase.py` (the annotator, the standalone `run_phibase`, the search, the rows), registered in `bgc_annotate/__init__.py`, its `built: false` line deleted from `annotation_vocab.yaml` (no vocabulary or policies bump: the types and caps were the foundation's), `TOOL_DEFAULTS["phibase"]` (the DIAMOND options, a `FIXED_SECTIONS` constant, T270's) and `TOOL_DEFAULTS["bgc_annotate"]["phibase"]` (the five floors), `timeouts.phibase`, `funsuite phibase` (`--host-context`, `--organism`, `--tax-id`, `--fasta`/`-o`, `--cpus`, `--timeout-min`), `PhibaseAdapter` and the factory entry, the Snakemake default lists and the shipped configs, the web job's `metadata.parameters.bgc_annotate.phibase` and the web's `ANNOTATORS` list (the only web change). Docs: `docs/bgc_annotate.md` §32.7 (and §4.1, §8, §32.4, §32.6), `docs/data_dictionary.md` §8.J4, `docs/phibase.md` §8, `README.md`, `CLAUDE.md`, `config/README.md`, `CHANGELOG.md`.

**Applied from the orchestrator (T680's hunk, byte for byte).** `reporting.py`: `LOG_NAME_MAX_CHARS = 120` and a cut of `clean_name` in `PipelineReporter.start_tool`: the runner's log name lists every annotator, and with a 17th default annotator it exceeded 255 characters (`OSError: File name too long`); the lanes carry the identical hunk, so they merge cleanly. T680 holds its test.

**Decisions taken in the build**

* *A row is a claim, not a hit and not an interaction.* A PHI-base protein has up to 70 interactions (6,670 of 10,940 have one, 103 have more than ten) and the card's qualifiers are single-valued, so a hit gives one `phi_hit` row for each group of its interactions on the partition's host kingdom that share a phenotype class and a same-genus verdict. The level, the polarity and the genus verdict of a row are then about all its interactions; the representative (closest pathogen, then a Pezizomycotina, then PHI-base's record number) fills the card's scalar qualifiers and `interactions` lists every one. T686 can read "the strongest `phi_hit`" without splitting a row.
* *A phenotype that is no virulence phenotype is a row at E4 with `polarity` `none`* (`lethal` 184 interactions, `chemistry target: ...` 50, `enhanced antagonism` 4, none recorded 2), not dropped (the card lists no rule for them and a dropped row cannot be counted) and not a positive vote. T686 must read `polarity`, not the level alone, or a lethal-phenotype hit would be a "candidate".
* *E3's floors.* E2 uses T270's E1 floors (identity 0.50, both coverages 0.80), E3 its E3 identity floor 0.30 plus a coverage floor 0.50 (DIAMOND's own `--query-cover/--subject-cover`, so it changes nothing unless raised) and a bit score floor `min_bitscore` 0 (T270 has none; the card asked for the constant). Everything under the E3 floors is E4, tested negatives included.
* *`both` and `unknown` search the plant and the animal partition, not the whole-set database.* A host-dual protein is then two rows' sets (one per partition, each reading its own kingdom's interactions). The 79 proteins whose hosts are neither plant nor animal (a fungus, an amoeba) are in `phibase.faa` only and are not searched: a recorded limit.
* *Hits to bacterial and other non-fungal pathogens are rows like the others* (`pathogen_group` recorded, `same_genus` false). In the live check 19 of 67 claims on 15 proteins are to pathogens outside Pezizomycotina (16 bacterial). Whether they should be capped is T688's measurement.
* *One tool run per partition* (`DIAMOND (PHI-base plant-host partition)`, `... animal-host partition)`), the one a declared host leaves out `not_requested` with `host_gate_reason`'s words. The web therefore reads `phibase` as `partial` under `plant` or `animal`; it is not a failure.
* *The host context is not in the cache key, the partitions searched are*: `both` and `unknown` share one cache.

**Checked live** (the installed asset of T678, read-only; the real DIAMOND 2.2.8; at most 3 CPUs): `funsuite phibase --fasta` of 15 proteins (7 planted PHI-base proteins, two of them 70 % and 80 % identical, and 6 real Af293 BGC proteins) with `--organism "Aspergillus fumigatus"`: 67 claims, E2 3, E3 32, E4 32, 2.0 s; plant only 43 claims; the annotator through `run_bgc_annotate` on a 13-protein scope: 2.1 s (plant + animal), a raised E2 floor re-read the kept tables in 0.0 s with no DIAMOND call (E2 3 to 1), `plant` alone 1.1 s. The planted Aspergillus fumigatus loss-of-pathogenicity protein (A3QX02) is E2 at identity 1.00 and, 20 % mutated, E2 at 0.75; the planted *Fusarium* loss-of-pathogenicity protein is E3 (another genus) at 1.00; Af293 GliZ (AFUA_6G09630) hits its own PHI-base record (Q4WMK0, `reduced virulence`, mammal, 4 interactions, R2) at E3; a tested-negative-only protein gives `negative` rows. With `phibase` alone every gene stays E5 (the unit tests reconcile a gene with another annotator's E1 evidence with and without the rows: nothing moves).

**Follow-ups noticed (no card made)**

* E4 rows are 32 of 67 claims in the live check, mostly one promiscuous Af293 gene (AFUA_6G03520, 40 claims at identity 0.24 to 0.35 to enzymes of many pathogens): T688 should decide whether a row under the E3 floors is written at all, or what P19 may do with an E4 `phi_hit` (the card asks for E4 rows; a `candidate` association from E4 rows would be noise).
* The Starbase batch hosts (EBC) and every host that runs BGC Annotate must run `funsuite setup --tools phibase`: `phibase` and `taxdump` are in the pre-flight of every path now.
* The `lethal`-style rows (`polarity` `none`) are for T686 and T687 to ignore; the data dictionary says so.
