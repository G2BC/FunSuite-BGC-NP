# T587 · Step 0 host-model curation: does the protein evidence also defend a pool model the consensus did not select? (decision card)

**Status:** done (branch t750-t587-supercluster-split-same-strain-host, the `T587` commit; the user's answer of 2026-11-07, board decision 84: option A stands and Step 0 uses a host assembly only when it is of the same species AND the same strain as the input; verified by the host-model, step-report, setup and server tests (the whole unit tier once at the end) and by a no-network count over the 368 kept Step 0 reports of the EBC batch; no live NCBI run)

**Feature:** Step 0 · Gene Prediction · gene prediction pack 2026-10-29 · touches T565

This is a decision card. Nothing in it is decided until the user answers. A decision card changes no code.

## Finding

T561 N2 compares an intact host model with the **consensus** models (TSEBRA's or EVM's) that overlap it: it replaces them unless more intact miniprot alignments have the
prediction's intron chain than the host model's. T565 built exactly that. A model of a predictor that the consensus did **not** select is not looked at: where no consensus
model overlaps the host model, the host model is `host_recovered`, it is protected, and the rescue (which runs after the curation) adopts nothing that overlaps it. So a pool
model that intact alignments defend against the host model's chain loses without a check; the same model would have been kept, flagged `host_model_conflict`, if TSEBRA had
selected it.

Measured on the three Starbase exports (2026-10-30, intact alignments of the real runs): on SSB000003.1 (RefSeq, 17 intact host models), SSB000004.1 and SSB000002.1 the check would change
nothing: no pool model that a host model replaced or displaced has more exact-chain alignments than that host model (798 intact alignments on SSB000003.1; the only pool-favoured
pairs are the ones against the already-recorded conflict). SSB000003.1 shows what the rule does where the evidence is silent: at 21,847-23,892 four predictors propose one
seven-exon gene (no alignment has its chain), the host annotation has two genes there (ASPZODRAFT_77821 and ASPZODRAFT_1668687, no alignment has either chain); the host models are
adopted and the fused prediction is listed as not kept. The user's rule that agreement between predictors does not count against a host model (T561 N2) is what decides it.

SSB000002.1 (GenBank host) shows the same at 26,341-27,361: five predictors propose one three-exon gene (26,341-27,952; 14 intact alignments overlap it and share its introns inside the overlap), the host model
OQE13490.1 (PENFLA_c047G07749) has a 6-nt last exon (27,356-27,361) and is adopted, because no alignment has either exact chain. Whether a host model of that shape is an annotation error is a question for the reader
of `host_model_defects.tsv` and Starbase: the rule, as decided, cannot see it. Option B would not change this case either (the exact-chain counts are 0 and 0); only a looser evidence rule would.

## Options

- **A (as built):** the evidence check is against consensus models only; a pool model overlapped by an intact host model loses to it.
- **B:** the same evidence check also covers the pool models that overlap a host model where no consensus model does: if more intact alignments have such a model's intron chain than the host
  model's, the host model is not adopted, the pool model is kept and the pair is a `host_model_conflict` (listed in `host_model_conflicts.tsv`). Where several pool models overlap, the one the
  rescue's preference rule ranks first is compared.

## Task (after the answer)

Record `## Decided`; option B changes `curation.curate` (it takes the pool beside the consensus) and its tests, and bumps the Step 0 policy version.

## Board review (2026-11-04)

Still undecided and unchanged in the code (`curation.curate` checks consensus models only). The review's suggestion: keep A (as built) unless the batch shows a case where B would change a gene.

## Decided

*2026-11-07, board decision 84 (the user).* "Must check only when species and strain match, otherwise no assembly found", confirmed as: **Step 0 uses a host assembly's gene models only when the assembly is of the same species AND the same strain as the input; any other assembly counts as "no host assembly found", and the genes come from the predictors alone. The evidence check against the consensus models stays as built (option A).** Option B is not built.

## Outcome

*2026-11-07.* Built as decided (`gene_prediction/host_identity.py`, called by `host_step.run_host_models`; policy version 1.19.0; docs `docs/gene_prediction.md` §5a item 1a, data dictionary §14.T and §14.T1, `CLAUDE.md`).

- **Where it applies.** To the Datasets report of every assembly the lookup reaches, whichever source named it (option, sample sheet, DBLINK, Starbase comment, organism name), before anything is placed or fetched; for the organism-name candidates the listing already holds the report, so a rejected candidate costs no request. An assembly that fails is a `host_models.lookup` entry with the outcome `not_same_strain` and a `HostIdentityCheck` (`HostLookupAttempt.identity`: both sides' taxon ids, species, strings and the verdict `same_species_and_strain` | `different_species` | `species_not_assessed` | `different_strain` | `strain_not_recorded`, with the side(s) that record no strain). The `used` attempt carries the check that let it through. A report written before has no `identity` and loads unchanged.
- **Species** = the NCBI taxon at the species rank of the pinned taxdump (`related_species.taxonomy_lineage`): the input's taxon id, else its organism name looked up exactly as a scientific name when that names ONE taxon (T595); the assembly's is its report's `organism.tax_id`. **Strain** = the input's `/strain` (the Starbase comment's `Taxonomy-Strain` first) against every strain, isolate and culture-collection name the report and its BioSample state, through `host_lookup.normalise_name` (the one function the lookup's ranking already used); a culture-collection synonym matches only where a record states it. A strain recorded on one side only, or on neither, and a species the taxonomy cannot show are "not shown", hence not a host.
- **What a rejection does.** Every candidate rejected: status `no_host`; for an automatic lookup the `host_curation` run is `answered` and the step stays `complete` (T653's case); for a host the option or the sample sheet named it is `failed` (the person asked for a host Step 0 refuses; the lookup stops there as for any explicit host: **a judgement of this card, not in the decision's words**). A DBLINK or comment host that is turned away does not stop the lookup (the organism name is still searched); an assembly turned away was never placed, so it is not a "named host that failed to place" (`no_sequenced_host` ignores it).
- **Pre-flight.** The check needs the pinned taxonomy, so `required_tools_for_step("gene_prediction", host_models=True)` now lists `taxdump` (once: the combining strategies list it already), on the CLI, the web job and the Snakemake gate; nothing is downloaded at run time.
- **Tests.** `tests/test_host_models_ncbi.py` (the real taxonomy code over the synthetic index plus the taxa of the recorded fixtures; a verdict table, the normalisation, the synonym rule, the lookup flow on the recorded Starbase host, the explicit host, the no-request guarantee, the contract refusals) and 11 mutants of the check, the flow and the model killed by those tests; the golden Step 0 reports of the web (`genePrediction.report.json`, `.summary.json`) regenerated from the testkit (`identity` null, one real check, policy 1.19.0); `dataIngestion.test.mjs` extended to `HostIdentityCheck`.
- **Measured over the curated Starbase batch (no network).** The 368 kept Step 0 reports of the EBC batch (`~/funsuite-batch/starbase-curated-ebc-v0.2/results/*/b_step0_gene_prediction/gene_prediction.json`, read only; script `$SCR/T750/batch587.py`). `host_models.status`: used 131, placement_failed 206, unavailable 17, no_annotation 11, no_host 3. **Of the 131 runs that used host models, 49 would keep them and 82 (63 %) would lose them**: 65 because the assembly is another strain of the species (62 of those assemblies were found by organism name, which ranks the same strain first and falls back to "another strain or isolate"), 13 only because a strain is recorded on one side (input 9, assembly 3, neither 1), 4 because the input records neither a taxon nor a usable organism name (SSB000093.1, SSB000274.1: organism `.`; SSB000432.1, SSB000560.1: *Penicillium* sp. with no taxon id). By how the host was named: DBLINK 62 (42 keep, 20 lose), organism name 69 (7 keep, 62 lose). Limits: the report keeps the assembly's organism name and strain but not its taxon id or BioSample aliases, so the assembly's species was resolved by the exact scientific name of `annotation.organism` in the pinned taxdump (all 131 resolved) and its strain is the report's `annotation.strain` only: "keep" is a lower bound (an alias in the BioSample can match), and "lose" is an upper bound (a rejected DBLINK host is followed by the organism-name search in the real run, which can find a same-strain assembly). So the rule removes host models from most of the runs that used them, mainly because the host found is another strain, not because strains are unrecorded.
- **Not done.** No live NCBI or full pipeline run (the card is verified on the recorded Datasets responses and the synthetic taxonomy). The Snakemake config has no host-model keys yet (`config/README.md`: not yet configurable), so nothing changed there but the shared pre-flight list.

## Confirmed after the measurement (the user, 2026-11-07, board decision 84)

Shown the effect on the curated Starbase batch run on EBC (131 runs used host gene models; 82 would lose them: 65 another strain of the species, 13 a
strain recorded on one side only or on neither, 4 no taxon on the input), the user kept the strict rule as built: "Option A, strict, as built. Explaining:
for the first run, many starship metadata were inconsistent, so the EBC running was correct. For the future, strict rule." The batch's results stand as
they were made; every run from this change on applies the rule. A host named explicitly (`--host-assembly`, the sample sheet) that fails the check fails
the run (Step 0 degraded, both strains shown), as built: the user chose "Fail the run".
