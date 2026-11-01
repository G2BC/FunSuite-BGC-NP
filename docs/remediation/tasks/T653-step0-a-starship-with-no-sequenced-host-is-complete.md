# T653 · Step 0: a Starship whose host is not sequenced is `complete`, with a note naming the assemblies

**Status:** done (branch `t653-step0-no-sequenced-host-is-complete`; unit tests of the run rule and of the status sentence, the host and step-status test files green; live on SSB000909.1's real lookup, offline from the NCBI cache)

**Feature:** Step 0 · Gene Prediction, host-genome models (T564; `gene_prediction/host_step.py`, `step_status.gene_prediction_status`)

Found by the six-Starship pilot of 2026-11-01. SSB000909.1 has no sequenced host: the lookup found three assemblies of its organism by name (GCF_000002655.1, GCA_058970245.1, GCA_040126065.1), none holds the Starship at identity >= 0.99 (a strain-specific insertion), so `host_models` was `placement_failed`, the `host_curation` run `failed` and Step 0 `degraded`, although the predictors and the protein evidence made every gene. Every curated Starship without a sequenced host would read `degraded` in the batch.

## Decided

- 2026-11-01, the user: "this kind of Starship must count as complete, with a note explaining about the assemblies".

## Outcome

- `HostModelsRecord.no_sequenced_host()` (`consolidation/models.py`): `placement_failed`, at least one assembly tried, and every assembly tried came from the organism's name (none named by the option, the sample sheet, the record's DBLINK or the Starbase comment). The record itself is unchanged (`status` `placement_failed`, its `reason` and `lookup`).
- `host_step._run_record`: such a record (and no explicit host) gives an `answered` `host_curation` run with `genes_called` 0 and the note of `no_sequenced_host_note`: "no sequenced host holds this sequence: the 3 assemblies of its organism found by name (GCF_000002655.1, GCA_058970245.1, GCA_040126065.1) did not place it at identity >= 0.99, so the genes were predicted without host-genome models". A host named anywhere that does not place stays `failed` (the step `degraded`), as before.
- `step_status.gene_prediction_status`: the step's sentence (terminal line, `step_status.log`, the report) ends with "Host-genome models: <note>." for such a run; the level follows from the tools (`complete`).
- **The same wording for the two other automatic outcomes** (found on SSB000475.1 of the pilot): a lookup that identified no host (`no_host`) or found a host without annotation (`no_annotation`: its DBLINK assembly GCA_014805645.1 is unannotated on NCBI) was already `complete` but its run was `not_requested`, so the step said "Not requested: Host-genome models (NCBI)" for a run that did ask. Its run is now `answered` with the record's reason (`no_host_models_note`: "no host-genome models were used (no_annotation: dblink GCA_014805645.1: NCBI records no annotation for GCA_014805645.1), so the genes were predicted without them") and the sentence ends with it. Explicit hosts and fetch failures are unchanged. Live: `funsuite host-models uploads/SSB000475.1 --offline` gives that note. Curation is unaffected (it keys on the record's status, `_curation_state`).
- No contract change: `GenePredictorState` keeps its three values, and the web's Gene Prediction page already shows the host record's status and reason with the assemblies tried.
- Tests: `tests/test_host_models_ncbi.py::TestNoSequencedHost` (the answer and its note, the singular, a host named by DBLINK / Starbase comment / option / sample sheet still failed, an explicit option still failed, other statuses never read as no sequenced host), `tests/test_step_status.py` (complete, the sentence ends with the note).
- Live: `funsuite host-models uploads/SSB000909.1 --offline --cpus 4` (the code of this branch, the NCBI answers cached by the pilot): `host_models.json` `run.state` `answered` with the note above.
- Docs: `docs/gene_prediction.md` (the placement paragraph and the run-record line, both copies), `docs/data_dictionary.md` (§14 `HostModelsRecord.status`), `CLAUDE.md` (the `FUNSUITE_NCBI_CACHE_DIR` paragraph). Board decision 76.
