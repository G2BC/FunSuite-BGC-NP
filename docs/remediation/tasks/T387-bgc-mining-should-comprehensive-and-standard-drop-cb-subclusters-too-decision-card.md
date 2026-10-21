# T387 · BGC Mining: should the older antiSMASH profiles `comprehensive` and `standard` drop `--cb-subclusters` too? (decision card)

**Status:** done (t387-cb-subclusters-leaves-every-profile, <this commit>; decided 2026-10-21, decision 44: option B, no profile passes a bacterial-only toggle. Verified: the command `mining.run_antismash` builds for each of the four profiles with the real antiSMASH binary, MEME bin and database path, base `ee4eb248` against the branch (`comprehensive` 9 to 8 toggles and `standard` 8 to 7, `--cb-subclusters` gone, nothing else moved; `full`, `minimal`, the web job record and setup's `--check-prereqs` options unchanged), unit tests with a mutant, ruff, `snakemake -n`. Not verified: a live antiSMASH run of either older profile, which nothing asked for)

**Feature:** BGC Mining (Step 1), antiSMASH

BGC Mining (Step 1) · effort S · depends on: T379 (stacked below) · spec: decisions 35 and 43, `docs/bgc_mining.md`
("antiSMASH: the `full` profile ...", the table of the 13 toggles)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, decisions 35 and 43 and the section named above.

## Why this card exists

Decision 43 (2026-10-21): "drop --tfbs from full and other options that are only related to bacteria." T379 read each
of antiSMASH 8.0.4's 13 analysis toggles in the installed package and its database tree, and left three out of `full`
because what they run on is bacterial only: `--cb-subclusters`, `--rre` and `--tfbs`. The decision names `full`, so
T379 left the older profiles alone. They stay selectable (decision 35), and two of them still pass one of the three:

| Profile | Toggles today | Bacterial-only toggle it passes |
|---|---|---|
| `full` (default) | 10 | none (T379) |
| `comprehensive` | 9: `--clusterhmmer --asf --cb-knownclusters --cb-subclusters --cb-general --pfam2go --smcog-trees --tigrfam --cc-mibig` | `--cb-subclusters` |
| `standard` | 8: `comprehensive` without `--cb-general` | `--cb-subclusters` |
| `minimal` | 0 | none |

What `--cb-subclusters` runs on (T379, read on 2026-10-21): one reference set shipped in the antiSMASH package,
`antismash/modules/clusterblast/data/sub/clusters.txt`, with 126 "subclusters responsible for synthesising precursors"
from 67 GenBank records. 51 records are MIBiG 4.0 entries of bacteria, matched by their proteins. NCBI names 15 of the
other 16 as bacterial records. The last, GY241466, is a patent sequence of the everninomicin cluster (Micromonospora).
None is fungal. On the 15 regions of Af293 chromosomes 5 and 6, SubClusterBlast ranked nothing.

## Options

- **A. Keep it (today's behaviour).** The older profiles stay what FunSuite ran before T258, which is why they were
  kept (decision 35). Nothing changes.
- **B. Drop `--cb-subclusters` from `comprehensive` and `standard` too.** Every profile then follows decision 43's
  rule. `comprehensive` would run 8 toggles and `standard` 7. A completed antiSMASH output is reused whatever its
  options, so only new samples change.
  Work: the `comprehensive`/`standard` branch of `mining.antismash_profile_flags`, its docstring, the `--annotation-profile`
  help (`cli.py`), `config/config.yaml`'s comment, `tests/test_mining.py`
  (`test_the_older_profiles_keep_their_toggles_and_write_the_strictness_too`), `README.md` and `docs/bgc_mining.md`.
  The `subclusters` switch of `antismash_profile_flags` / `run_antismash` would then change nothing in any profile, and
  could go.

## Recommendation

**A**, lightly. The older profiles exist so a user can rerun what FunSuite ran before. SubClusterBlast costs little
(it runs inside ClusterBlast's 59-69 s per chromosome) and found nothing on Af293. Choose B if every profile should
follow decision 43's rule.

## Decided (the user, 2026-10-21, decision 44)

**Option B, against the recommendation (A).** Drop `--cb-subclusters` from every antiSMASH profile, `comprehensive`
and `standard` too, so that every profile follows decision 43's rule: no option whose models or data are bacterial
only. This amends decision 35 again (its older profiles stay selectable, without the bacterial-only toggle).

## Outcome

Applied on 2026-10-21. **No profile passes a bacterial-only toggle now.** Of the three that T379 found bacterial only
(`--cb-subclusters`, `--rre`, `--tfbs`; `mining.ANTISMASH_BACTERIAL_ONLY_TOGGLES`), the older profiles passed only
`--cb-subclusters`: neither `comprehensive` nor `standard` ever passed `--rre` or `--tfbs` (read in
`mining.antismash_profile_flags` on the base `ee4eb248`, and in the commands below). So the change per profile is:

| Profile | Toggles before (base `ee4eb248`) | Toggles after | Change |
|---|---|---|---|
| `full` (default) | 10 | 10 | none (T379 already left the three out) |
| `comprehensive` | 9: `--clusterhmmer --asf --cb-knownclusters --cb-subclusters --cb-general --pfam2go --smcog-trees --tigrfam --cc-mibig` | 8: the same without `--cb-subclusters` | `--cb-subclusters` dropped |
| `standard` | 8: `comprehensive` without `--cb-general` | 7: the same without `--cb-subclusters` | `--cb-subclusters` dropped |
| `minimal` | 0 | 0 | none |

`comprehensive` is now exactly `full` without `--fullhmmer` and `--cassis` (in its own order); every profile still ends
with `--hmmdetection-strictness relaxed`.

**Wiring: one place.** The older profiles' toggle list in `mining.antismash_profile_flags` lost `--cb-subclusters`.
The CLI (`funsuite antismash --annotation-profile`, `funsuite bgc-mining --antismash-annotation-profile`), the
Snakemake adapter (which passes `antismash.annotation_profile` to the same flag) and the web runner (which runs the
default `full` only, decision 21) all build their command through that function, so none changed code of its own.
`ANTISMASH_ANALYSIS_TOGGLES` keeps all 13 (a fact about antiSMASH, and the run log counts against it: "8 of 13
analysis toggles" for `comprehensive`). The comment of `ANTISMASH_BACTERIAL_ONLY_TOGGLES` now says no profile passes
them.

**The `subclusters` switch is gone.** It was a keyword of `antismash_profile_flags` and `run_antismash` that removed
`--cb-subclusters` from `comprehensive` and `standard` (T379 had already made it a no-op in `full`). After this card it
changed nothing in any profile, and no CLI flag, config key, adapter or web field ever set it (only the CLI's
`--no-clusterblast` and `--no-smcog-trees` switches are exposed), so it was removed rather than kept as a dead
parameter. A Python caller passing `subclusters=` to either function now gets a `TypeError`; through the tool
registry (`AntiSMASHTool.run`) the key is no longer in `run_options`, so `own_options` drops it like any other tool's
option. A test pins the switch list and checks every profile under all 256 switch combinations against the three
bacterial-only toggles.

**Existing outputs are reused whatever their options.** `mining.is_antismash_complete` reuses a completed antiSMASH
directory without looking at the options it ran with, so a `comprehensive` or `standard` output made before T387 keeps
its SubClusterBlast results, and BGC Annotate's harvest still reads them (`subclusterblast:` evidence rows,
`antismash_harvest.py` `_clusterblast`). Only new samples, or a sample whose `antismash/` directory is removed, run
without it. `bgc_annotate/antismash_module_map.yaml` is unchanged for T379's reason (its `option` field names what
writes the module, still true, and its sha256 is in the harvest's cache key).

**Setup is unchanged.** Setup's `antismash --check-prereqs` runs with the default profile's options (`full`), which
this card does not touch, and SubClusterBlast reads data shipped in the antiSMASH package
(`modules/clusterblast/data/sub/`), not the database tree, so `REQUIRED_ANTISMASH_DATABASES` and the download are the
same.

**Real check (no antiSMASH run).** `$SCRATCH/T387/show.py` (T379's `print_full_command.py` pattern) calls the real
`mining.run_antismash` on `NC_007199.1` for each of the four profiles, with the real antiSMASH binary
(`FUNSUITE_ANTISMASH_ENV=funsuite-antismash`), MEME bin (`funsuite-meme`) and database path, replacing only
`run_process`; it asserts the package imported is the worktree's. Base `ee4eb248` against this branch:
- `comprehensive`: `... --databases <db> --clusterhmmer --asf --cb-knownclusters --cb-subclusters --cb-general --pfam2go --smcog-trees --tigrfam --cc-mibig --hmmdetection-strictness relaxed --genefinding-tool none`
  became `... --clusterhmmer --asf --cb-knownclusters --cb-general --pfam2go --smcog-trees --tigrfam --cc-mibig --hmmdetection-strictness relaxed --genefinding-tool none` (9 to 8 of 13);
- `standard`: the same without `--cb-general` on both sides (8 to 7 of 13);
- `full` (`--cb-general --cb-knownclusters --cc-mibig --asf --clusterhmmer --fullhmmer --tigrfam --pfam2go --smcog-trees --cassis --hmmdetection-strictness relaxed --executable-paths meme=...,fimo=...`) and `minimal` (`--hmmdetection-strictness relaxed` only): identical;
- the web job record (`metadata.parameters.bgc_mining.antismash`: `full`, its 10 toggles, `relaxed`): identical;
- setup's `--check-prereqs` options: identical. On this host they are the default run's options without `--cassis`,
  because the `funsuite-meme` env here fails FunSuite's MEME 4.11.2 check (the function's own note says so; not this
  card's change, the same on the base).
`snakemake -n --configfile .tests/integration/config/config.yaml` plans 13 jobs, exit 0. `python -m pytest -m "not integration" -q`: 5193 passed, 83 deselected; `ruff check src workflow tests`: 0. A mutant that puts `--cb-subclusters` back into the older profiles fails 4 tests.

**Docs.** `docs/bgc_mining.md` (the profile table with the counts, a bullet for decision 44, the switch sentence),
`README.md` (the profile list and the example comment), `CLAUDE.md`, `config/README.md`, `config/config.yaml`'s
comment, the `--annotation-profile` help (`cli.py`) and the `clusterblast` row of `docs/bgc_annotate.md`.
`docs/data_dictionary.md` §1.C is unchanged: a web job records only `full`.

**Not done.** A live antiSMASH run of `comprehensive` or `standard`: nothing asked for one, and the commands above
show the only difference. No follow-up card was needed (T398 stays unused).

