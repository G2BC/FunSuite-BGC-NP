# T32 · CASSIS env + wrapper

Phase 3 · effort L · depends on: T02,T04,T18 · spec: C1.3

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

Dependencies are minimal by design: Phase 1 cards unblock everything; Phase 2 cards (relabel/delete) need only T01; Phase 3 wrappers need T01–T04 and, where noted, T06/T34.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Task card

**T32 · CASSIS env + wrapper** — L · spec C1.3 · depends T02,T04,T18
Files: `src/funsuite_bgc_np/cassis.py`, `workflow/scripts/adapters/cassis.py`, `workflow/envs/cassis.yaml`, `src/funsuite_bgc_np/setup_tools.py`, `config/config.yaml:79-89`, `tests/test_cassis.py`.
Do: env = perl ≥5.30 + modules from `third_party/cassis/build.sh:5` + MEME (verify conda availability first — unverified); wrapper writes the 5-column TAB annotation + genome FASTA per anchor and runs `perl third_party/cassis/cassis.pl --annotation … --genome … --dir … --anchor … --cluster … --prediction --meme … --fimo … --frequency <int> --gap-length <n> --num-cpus <n>`; convert `max_frequency` to integer 0–100; preflight requires perl, cassis.pl, meme, fimo; tests assert the command line.
Verify: `pytest tests/test_cassis.py -q`; live run unverified until MEME+perl env exists.
Done when: borders can only come from `cassis.pl`.
Commit: `feat(cassis): wrap the real cassis.pl driver`

## Specification (from the audit report, Section C1.3)

**C1.3 CASSIS — effort L.** Env: perl ≥5.30 + the cpanm modules in `third_party/cassis/build.sh:5` + MEME suite (or unpack the shipped PAR binary); preflight requires `perl`, `cassis.pl`, `meme`, `fimo`. Wrapper: per anchor, write the upstream 5-column TAB annotation (gene, contig, start, stop, strand; sorted) and genome multi-FASTA, run `perl third_party/cassis/cassis.pl --annotation <a> --genome <g> --dir <w> --anchor <id> --cluster <name> --prediction --meme <e> --fimo <p> --frequency <int 0-100> --gap-length <0-5> --num-cpus <n>` (only `--annotation`/`--genome` required, `cassis.pl:187-203`); CASSIS itself runs MEME `-dna -nostatus -mod anr -nmotifs 1 -minw 6 -maxw 12 -revcomp -evt <e>` and FIMO. Convert `config.yaml:81` `max_frequency 0.01` to upstream integer 0-100 (default 14). Parse `<dir>/<cluster>/CLUSTER/<anchor>_all_predictions.csv` (header `cassis.pl:1722`: `# motif, motif score, first promoter, last promoter, first gene, last gene, length`), `PROMOTERS/all_promoter_positions.csv`, `bs_per_promoter_fimo.csv` (TAB; sniff the FIMO header as `cassis.pl:1528-1543` does). Delete `discover_consensus_kmer_motif` (:1050), `count_motif_hits` (:931), `predict_island_borders` (:1069), the syntenic fallback (:1168-1172), pseudo-score (:1186), synthetic PWM writer (:1010-1019), dead MEME regex (:980), unused `get_third_party_*_dir` (:238-251), and tests `test_cassis.py:71-90,139-195`. Cite Wolf et al. 2016, Bioinformatics 32(8):1138-1143, DOI 10.1093/bioinformatics/btv713. **Unverified:** whether all cpanm modules resolve on conda-forge; MEME versions on bioconda vs the hardcoded FIMO column (:1042); PAR binaries on this platform; runtime (~40 min/anchor upstream).

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
