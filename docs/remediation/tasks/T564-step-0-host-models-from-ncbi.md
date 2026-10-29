# T564 · Host-genome models retrieved from NCBI at run time (RefSeq before GenBank): host identification, placement, lift, validation, gate

**Status:** todo (T561 N1 decided 2026-10-29)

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

*Written by the session that runs this card.*
