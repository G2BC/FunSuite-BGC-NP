# T241 · Snakemake: should `rule all` ask for `structure_routes.tsv`, so that results from before T235 get it?

**Status:** done (decided 2026-10-16: option 1, rule all unchanged; ask for the table by name: snakemake results/<sample>/structures/structure_routes.tsv, or run Step 2)

**Feature:** Structure routing

Structure routing follow-up of T235 · effort S · depends on: T235 · spec: `docs/step_02_structure_routing.md` §7.6, `config/README.md` "Step 2 outputs and the structure routing"

## Why this card exists

T235 made the `step2_structure_prediction` rule declare a third output, `results/{sample}/structures/structure_routes.tsv`. The card expected that a user with existing results would see the rule re-run once. **Measured on 2026-10-09 (Snakemake 9.27), it does not:** the default target (`rule all`, `workflow/Snakefile`) asks for `results/{sample}/structures/step2_predictions.json` only, Snakemake judges a job by the outputs that were asked for (`job.missing_output(requested)`), and the rule script's change is invisible to the `code` trigger (it does not read a `script:` file). A dry run of the new Snakefile over a tree the previous Snakefile had run says `Nothing to be done`; the same tree with the table asked for by name says `Missing output files: results/<sample>/structures/structure_routes.tsv` and re-runs the rule. So a tree from before T235 has no `structure_routes.tsv` until Step 2 runs again for another reason, or someone asks for the file.

## Options

1. **Leave `rule all` as it is** (T235's choice). A finished sample is never recomputed because a view of its report was added. To get the table for a sample already done: `snakemake results/<sample>/structures/structure_routes.tsv`, which re-runs the whole Step 2 of that sample once (the routing, RAIChU, BGC-MAP: about 3 minutes with BGC-MAP on the demo, seconds without an assembled locus) and, if Steps 3 and 4 are requested too, their jobs after it. Documented in `config/README.md`.
2. **Ask for the table in `rule all`** (`expand("results/{sample}/structures/structure_routes.tsv", ...)` in `TARGETS`). Every finished sample then re-runs Step 2 on the next `snakemake`, and Steps 3 and 4 after it (their input is rewritten), whatever its size: the Step 3 BGC-MAC run peaks at about 38 GB on a 32 GB host (card T230's host note), for a file that holds nothing the report does not.
3. **A cheap export**: a `funsuite structure-routes <report.json>` (or `--export-routes-only`) that writes the table from an existing `step2_predictions.json` without any engine, and a rule for it. A new command wired in the CLI, Snakemake and the web (the `CLAUDE.md` rule for a new option), and its output would depend on a report written by the current code (`cores` and the route fields exist since T227/T228; a report older than that gives only `N/A` rows).

Recommendation: option 1. The table is a view of the JSON; asking for it by name is one command, and no sample is recomputed behind the user's back. Option 3 only if users with large finished trees ask for the table without a rerun.

## Task card (only after the answer)

None until the user chooses. Option 2 is one `TARGETS` line plus its test and a sentence in `config/README.md`; option 3 is a card of its own.

## Outcome

The user answered the card on 2026-10-16: **option 1, leave `rule all` as it is.** No code, no test and no workflow file changed: `workflow/Snakefile` still asks for `results/{sample}/structures/step2_predictions.json` only, so a finished sample is never recomputed because a view of its report was added. The table is a view of the JSON; to get it for a sample that is already done, ask for it by name (put the target before `--configfile`):

```bash
snakemake results/<sample>/structures/structure_routes.tsv --configfile config/config.yaml
```

That re-runs the whole Step 2 of that sample once (the routing, RAIChU, BGC-MAP) and, if Steps 3 and 4 are requested too, their jobs after it; `funsuite structure results/<sample>` by hand writes the file as well (and rewrites the report, so Snakemake would then re-run Steps 3 and 4 of that sample). Options 2 (a `TARGETS` line) and 3 (a `funsuite structure-routes` export command) were not taken; option 3 stays a card of its own if users with large finished trees ask for the table without a rerun.

`config/README.md`, "Step 2 outputs and the structure routing (T235)", already said all of this when T235 wrote it (the measured behaviour, the command to get the table for a finished sample, the hand-run alternative and `snakemake -n`); it was correct, and one sentence now records that it is the decided behaviour.
