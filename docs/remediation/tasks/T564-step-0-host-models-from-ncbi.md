# T564 · Host-genome models retrieved from NCBI at run time (RefSeq before GenBank): host identification, placement, lift, validation, gate

**Status:** done (t564-step0-host-models-ncbi, this commit; verified: the full unit tier (8,769 passed after merging main; ruff 0; web 2,078 passed and the build), 67 unit tests of the card on recorded NCBI responses with stand-in minimap2 and gt, the `-m network` test, and a live run of the real minimap2 2.31 and GenomeTools 1.6.6 on three Starbase exports, online, offline from the cache and with the network down; unverified: the sample-sheet column and `gene_prediction.offline` key (T552), the coordinates route on a live element row, Linux and Intel macOS builds of `funsuite-minimap2`)

**Feature:** Step 0 · Gene Prediction · lane Host models

Python + network · effort L · depends on: T561 (N1, N2), T546, T551 (gate)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

The user decided on 2026-10-29 that host-genome gene models, especially RefSeq models, curate Step 0's predictions, and
that Step 0 fetches them from NCBI at run time ("most reliable"; no Starbase export). Step 0 sees one sequence, so it must
find the host, place the sequence on it and lift the models itself.

**Board-rule exception (user, 2026-10-29).** The board rule "no download or configuration at run time" does not apply to
this card's NCBI retrieval, nor to T566's. Every fetch is:

- cached, under `~/.cache/funsuite/ncbi/`, keyed by accession.version;
- recorded: URL, accession.version, date, bytes and sha256;
- loud when it fails: `host_models: unavailable (<reason>)` in the report, step status `degraded`.

`--offline` (and `gene_prediction.offline: true`) disables fetching; a `--host-models FILE` then still works.

## Evidence

- **Hosts.**
  - 1,452 Starbase Starships sit on open-access annotated hosts (675 loci placed by element coordinates).
  - Starbase stores element coordinates on GenBank contigs, but JGI-stated Starships use JGI scaffold names that do not
    match NCBI sequence names, so they need placement by sequence (truth v3, 2026-10-26).
  - In Starbase tier T3, 600 of 862 Starships have no coordinates.
- **The EXP-01 GenBank** carries what this card needs to find the host:
  - `DBLINK Assembly:` when the host is an INSDC GCA_/GCF_ assembly;
  - the structured comment `##Starbase-Data-START##`, with the host assembly accession, the genome source and every
    element-feature row as `contig:begin-end(strand)`.
- **Truth-v3 placement and lift**, reused here:
  - minimap2 2.31 `-x asm5 -c --eqx --cs -N 50 --secondary=yes` on the current assembly version, accepted at a full-length
    identity ≥ 0.99;
  - models moved by offset; clipped ends flagged; genes crossing alignment indels flagged, with the CDS phase recomputed.
- **Host models are sometimes wrong:** in truth v3, 4.4% of the representative host models are incomplete in the host
  annotation itself (RefSeq 3.95%, GenBank 6.3%).
- **NCBI services:** the Datasets v2 API and CLI (18.39.0 on 2026-10-26; re-check) and E-utilities. NCBI's published
  request limits are lower without an API key, so `NCBI_API_KEY` is read from the environment when set. *Verify* the
  current limits; never hard-code them unchecked.

## Task

1. **Host identification** (`gene_prediction/host_lookup.py`), first match wins, recorded with its source:
   - `--host-assembly ACC` or the sample-sheet column `host_assembly`;
   - the GenBank `DBLINK Assembly:` line;
   - the Starbase structured comment.

   With no host, the curation step is `not_available (no host)` and T566 runs.
2. **Annotation choice** (T561 N2 item 4): when the host is a GCA with a current paired GCF that carries annotation, use
   the GCF (RefSeq). Otherwise use the GCA's own annotation. Without any annotation, T566 runs. Record the annotation
   name, provider, pipeline, method and release date verbatim from NCBI.
3. **Placement**, the cheapest reliable route first:
   - **(a) coordinates:** when element coordinates name an NCBI contig (mapped GenBank ↔ RefSeq through the assembly's
     sequence report), fetch that region, with margins, as GenBank with features, and check the identity to the input
     (≥ 0.99 full length, minimap2, latest release pinned in `workflow/envs/`);
   - **(b) sequence:** otherwise, or when (a) fails, fetch the assembly's genomic FASTA and GFF3 through Datasets (cached)
     and place the sequence by minimap2 with the truth-v3 parameters. The host genome is used only for placement; no tool
     predicts on it (U2).

   A placement below the threshold gives `host_models: placement_failed`, and T566 runs.
4. **Lift** (`gene_prediction/lift.py`, pure):
   - move by offset, reverse-complemented when the sequence lies on the minus strand;
   - clip features at the sequence ends, flag `clipped_end`, recompute the phase;
   - flag `lift_indel_affected` / `lift_seq_mismatch` where the alignment has indels or substitutions inside a CDS.
5. **Override:** `--host-models FILE` (GFF3 in the sequence's coordinates, plus an optional provenance sidecar) skips
   steps 1–4. Without a sidecar the source tier is `user_supplied`. The file is never found in the sample folder (T542 D3).
6. **Validation and gate:**
   - GenomeTools `gt gff3validator`;
   - every unclipped, unflagged CDS translates (table 1) to its NCBI `protein_id` sequence; a mismatch is a lift error;
   - each host transcript passes T551's gate. Failures are `host_model_defect` (reason), and `lift_indel` is kept apart
     from host annotation errors.
7. **Report block `host_models`:**
   - source (`ncbi` | `file` | `none`), accessions and versions, annotation provenance;
   - placement (route, identity);
   - every fetch (URL, date, bytes, sha256);
   - counts (lifted, intact, defects by reason).

   Write `host_model_defects.tsv`.
8. **Tests:** offline unit tests with recorded NCBI responses under `tests/fixtures/ncbi/` (no network in the default test
   run); one `-m network` test that fetches a small RefSeq region. Test `--offline` and an unreachable network.

## Files

`src/funsuite_bgc_np/gene_prediction/host_lookup.py` · `src/funsuite_bgc_np/gene_prediction/ncbi_fetch.py` · `src/funsuite_bgc_np/gene_prediction/lift.py` ·
`src/funsuite_bgc_np/gene_prediction/host_models.py` · `src/funsuite_bgc_np/cli.py` · `workflow/rules/common.smk` · `config/samples.example.tsv` ·
`workflow/envs/minimap2.yaml` · `src/funsuite_bgc_np/consolidation/models.py` · `docs/gene_prediction.md` §2 · `tests/test_host_models_ncbi.py`

## Verify

```bash
python -m pytest tests/test_host_models_ncbi.py -q
python -m pytest tests/test_host_models_ncbi.py -m network -q
```

## Acceptance

- On a recorded RefSeq host, the lifted models equal the NCBI models inside the placed interval, and their translations
  equal the NCBI proteins.
- A GCA host with a paired annotated GCF uses the GCF.
- `--offline` and an unreachable network both give `degraded`, with a reason, never a silent empty result.
- A GFF3 beside the FASTA is still refused.

Commit: `feat(gene-prediction): host-genome models from NCBI at run time (T564)`

## Outcome

**What was built** (policy 1.4.0 at merge (T563 took 1.3.0), branch `t564-step0-host-models-ncbi` off `t551-step0-intact-gate-locus-tags-outputs`):

- `gene_prediction/ncbi_fetch.py`: the run-time retrieval, cached under `~/.cache/funsuite/ncbi/` (`FUNSUITE_NCBI_CACHE_DIR`), recorded (`HostFetch`), loud on failure (`NcbiUnavailable`),
  `--offline`; it reuses the `NuccoreClient` of T491 (`ncbi_nuccore.py` gained `request()`, `rettype` and `NuccoreError.status`, nothing else changed).
- `gene_prediction/host_lookup.py`: the lookup (`--host-assembly`, the sample sheet's column, `DBLINK Assembly:`, the Starbase comment, then the organism name), the RefSeq-before-GenBank
  choice (a GCA with a current annotated paired GCF uses the GCF), the Starbase element rows, the sequence report mapping.
- `gene_prediction/lift.py` (pure): PAF reading, the placement chains and the full-length identity, the base-by-base lift with `clipped_end`, `lift_indel_affected` and
  `lift_seq_mismatch`, the phase recomputed.
- `gene_prediction/host_models.py` (pure): NCBI's GenBank and GFF3 as host transcripts, the judging on the host and on the input (`host_model_defect`, `lift_indel`, `lift_clipped`,
  `ncbi_translation_mismatch`, `lift_translation_mismatch`), the files; `host_step.py`: the orchestration (routes `coordinates`, `contig`, `assembly`), the report block, the `host_curation` run.
- `gene_prediction/minimap2.py`, `workflow/envs/minimap2.yaml`, the setup step `minimap2` (minimap2 2.31 and GenomeTools 1.6.6 in `funsuite-minimap2`, `FUNSUITE_MINIMAP2_ENV`).
- `funsuite host-models` and the options `--host-assembly`, `--host-models`, `--offline`, `--use-host-models` of `funsuite gene-prediction`; `finish_step(host=)` joins the block to the report.
- Data contract (models.py, bgc.ts, data dictionary §14.N-§14.V, `dataIngestion.test.mjs`, the golden report): `HostFetch` and `HostPlacement` gain fields, `HostModelsRecord` gains the lookup,
  the annotation, the counts and the validation, new `HostLookupAttempt`, `HostAnnotation`, `HostValidation`, status `no_annotation`; every older record loads (new fields default).

**Decisions of this card that the text did not fix:** (1) a *third* route, `contig`, between the coordinates and the whole assembly: SSB000003.1 names its scaffold without coordinates and
that scaffold is 59 kb, so fetching it is two requests where the genome package is 26 Mb; (2) the organism name is the last lookup source (the orchestrator's instruction; SSB000002.1 has no
DBLINK and its Starbase host is a JGI portal name), accepted only if the sequence places at the same identity; (3) "full-length identity" is *identical input bases / input length*; (4) a model
that passes the gate on the host and fails on the input is `lift_indel` when an indel or a substitution lies in its CDS (a substitution that creates a stop is that case) and `lift_clipped`
when only the input's end cuts it; (5) `models_lifted` counts host transcripts with a counterpart on the input, not genes (isoforms are T565's); (6) the sample-sheet column `host_assembly`,
`config/samples.example.tsv`, `workflow/rules/common.smk` and the config key `gene_prediction.offline` are left to T552, which adds the `gene_prediction` config section from the same base: the
Python entry point takes `HostOptions(sample_sheet_assembly=...)` already.

**Measured** (Starbase exports, RefSeq before GenBank, real minimap2 2.31-r1302, `gt` 1.6.6; the recorded responses are in `tests/fixtures/ncbi/`):

| Starship | host found by | annotation | route | placement | lifted / intact |
| --- | --- | --- | --- | --- | --- |
| SSB000003.1 | `DBLINK` `GCF_001890105.1` | RefSeq | contig | NW_019208946.1 11,998-51,933 (-), 1.0000 | 20 / 17 (`no_start_codon` 1, `splice_site_class` 1, `lift_clipped` 1) |
| SSB000004.1 | `DBLINK` `GCA_023141305.1` (no GCF) | GenBank | assembly | JAKIKJ010000022.1 3,609-23,568 (+), 0.9991 | 2 / 1 (`lift_indel` 1) |
| SSB000002.1 | organism name, strain IBT 14082 | GenBank | assembly | MLQL01000047.1 23,760-56,546 (-), 1.0000 | 6 / 6 |

Offline replay of the three from the cache: 0.1-0.6 s, no request. Network down (a proxy that refuses): `unavailable` after 4.4 s with the URL and the reason in the report; `--offline` with an
empty cache: `unavailable` at once; both make the `host_curation` run `failed` and the step `degraded`.

**Not verified:** the coordinates route against a live element row (no export has coordinates on an NCBI sequence name; it is tested with the recorded GenBank window); a GCA host whose old
version NCBI replaced (`assembly_version_changed` is unit-tested only); `funsuite setup --tools minimap2` itself (a scratch environment was built from the same spec on osx-arm64, the named
environment was not); linux-64 and osx-64 builds of the spec; the lookup for assemblies with more than 1,000 sequences (the pagination is coded and not exercised).
