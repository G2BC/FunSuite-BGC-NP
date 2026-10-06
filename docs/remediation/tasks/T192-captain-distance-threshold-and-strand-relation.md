# T192 · Candidate captains: a configurable distance threshold (default 1000 bp) and the strand relation between each captain and its BGC (user request after the demo, 2026-10-06)

Phase 5 · effort M · depends on: — (T77 made `nearest_captain`, T127 trimmed the mobilome context, T176 / T183 fixed what an unrecorded strand is) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` and `CLAUDE.md` ("Data contract & coordinates", "Setup & preflight") apply to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green. The interface display is T193: do not start it here.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by upstream carries `method: funsuite-heuristic:<name>` or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-06, origin/main `5f18d65`)

The user, after the demo: "captain distance from BGC must have a configurable threshold with 1000bp default. Must show on the interface if the captain is oriented in the same strand direction of the BGC (more chance to be a real starship)."

Today `nearest_captain_proximity` (`consolidation/consolidator.py`) returns the nearest starfish candidate captain on the BGC's contig **at any distance** ("no distance cutoff", `docs/data_dictionary.md` §4), so a BGC 300 kb from the nearest YR gene still shows a "nearest candidate captain". It records the distance (`distance_bp`, `0` on overlap, else `max(starts) - min(ends) - 1`) and the BGC's side relative to the captain's strand (`bgc_side`: `3prime` = downstream of the captain, where starfish expects cargo, `5prime`, `overlaps`), but not whether the captain and the BGC point the same way, and `merger.py` builds the mobilome before the BGC's genes are consolidated, so the BGC's own orientation is not at hand.

Biological reading (the user's, to be worded as a heuristic and never as a Starship call): a Starship carries cargo genes downstream of its captain's 3' end, and cargo genes tend to lie on the captain's strand, so a captain close to a BGC and on the BGC's strand is more consistent with the BGC being cargo of an element. FunSuite analyses one genome and delimits no element (T127), so this stays `funsuite-heuristic:captain-proximity`, never a "linked" verdict. Cite only what the starfish README / paper states when the docs justify the rule; do not invent a probability or a statistic.

## Task card

**T192 · Add `captain_max_distance_bp` (default 1000) and the strand relation to `CaptainProximity`** — M · spec —

Files (expected): `src/funsuite_bgc_np/consolidation/consolidator.py`, `merger.py`, `etl.py`, `models.py`, `src/funsuite_bgc_np/defaults.py`, `src/funsuite_bgc_np/cli.py` (`consolidate` and `mine`, wherever consolidation is launched), `src/funsuite_bgc_np/server/pipeline_runner.py` (`job_parameters`), the Snakemake side (`workflow/rules/common.smk` allowed keys of `consolidation:`, the consolidation strategy/adapter, `config/config.yaml`, `config/README.md`), `web/src/types/bgc.ts` and `web/src/tests/dataIngestion.test.mjs` (types and the pin only; no component), `docs/data_dictionary.md`, `docs/step_01_bgc_mining.md`, `README.md`, `CLAUDE.md`, `tests/test_consolidator*.py` (names to be checked).

Decisions of the card (recommendations; the implementer writes down any change and why):
- **A threshold is a filter.** `captain_max_distance_bp`, an integer `>= 0`, default **1000** (one named constant, read everywhere, never retyped). A captain counts only if `distance_bp <= captain_max_distance_bp` (`0` keeps overlapping and touching captains). The nearest captain within the threshold is returned with the same tie rules; if none is within it, `nearest_captain` is `null`. The reason a BGC has no captain is then the threshold, which the report states in `metadata.parameters` (below). There is no "unlimited" keyword: a value larger than the contig does that.
- **The BGC's strand.** A BGC region has no strand of its own. Use its genes' recorded strands, never reading an unrecorded one (`0`, T176 / T183) as forward: the strand shared by the BGC's **core** genes (`GeneFeature.is_core`) with a recorded strand when they all agree (basis `core_genes`); with no core gene recorded, the strand shared by all its genes with a recorded strand (basis `all_genes`); when they disagree, `null` with basis `mixed`; when none is recorded, `null` with basis `not_recorded`.
- **The relation.** `strand_relation` is `"same"` when the captain's strand equals the BGC's, `"opposite"` when it differs, `"undetermined"` when the BGC strand is `null`. It is a FunSuite heuristic: the new fields sit under the existing `method: funsuite-heuristic:captain-proximity`.

Do:
1. **Reproduce and pin the base.** On the base, show a BGC whose nearest captain is more than 1000 bp away still reports it (a read-only copy of a demo report that has `starfish_captains`, e.g. `~/funsuite-demo/results-full/NC_007199.1`, or a unit fixture). Count, for the demo reports, how many BGCs have a captain within 1000 bp and how many are on the same strand under the rule above, so the report can say what the default does to real data.
2. **Pure helpers.** `nearest_captain_proximity(scaffold, start, end, captains, max_distance_bp, bgc_strand)` stays pure and keeps its tie rules; a pure `bgc_strand(genes) -> (strand | None, basis)` implements the rule; `merger.py` computes the strand from the consolidated genes, so reorder the mobilome construction after `_consolidate_genes`. Oracle tests (brute force over BGC intervals, captain positions and strands, thresholds `0`, `1`, `999`, `1000`, `1001`): the boundary is inclusive, a captain at exactly the threshold counts, overlap is distance `0`, an unrecorded gene strand is never forward, mixed strands give `undetermined`, ties unchanged.
3. **Model.** `CaptainProximity` gains `captain_strand` (`1`/`-1`, `None` for a record written before this card), `bgc_strand` (`1`/`-1`/`None`), `bgc_strand_basis` and `strand_relation`; the defaults of a record without them are `None` / `"undetermined"` so an older report loads and is never assumed "same" (`extra="ignore"` as now). Keep the triple sync: `models.py` (source of truth) → `web/src/types/bgc.ts` (types only) → `docs/data_dictionary.md` §4 and §4.A, and extend `dataIngestion.test.mjs` (`pydanticFields`) so the three agree.
4. **Where the threshold is set.** `funsuite consolidate` and `funsuite mine` (and any command that calls consolidation: grep) take `--captain-max-distance-bp BP` (match the style of the neighbouring options; an integer `>= 0`; refused otherwise, at argparse time); Snakemake takes `consolidation.captain_max_distance_bp` in `config/config.yaml` (documented in `config/README.md`, added to the allowed `consolidation:` keys, validated at parse time); the **web job takes no threshold** (decision 21, T126): it runs the default and `job_parameters` records it, built from the constant, with the field documented in `docs/data_dictionary.md` §1.C. If the user later wants a launcher field, that reverses decision 21 and is theirs to decide: do not add one.
5. **Same output apart from the intended change.** With a threshold larger than every contig, the consolidated JSON (and TSV / GFF3 / GBK, whatever carries captains) equals the base's except for the new fields and the new parameter: show it by a canonical diff (`jq -S`) on the demo reports (read-only copies; consolidation writes to a scratch dir). With the default 1000, show the table of which BGCs lost their captain and which kept it, with distance, side and relation, on every demo sample that has captains.
6. **Docs:** `docs/data_dictionary.md` (§1.C parameter, §4 and §4.A fields and the sentences that say "no cutoff"), `docs/step_01_bgc_mining.md` and `README.md` (the starfish paragraph that says "No cutoff, no link"), `config/README.md`, `CLAUDE.md` (a sentence in the data contract paragraph). Wording: a distance and an orientation of a candidate captain, never "Starship-linked".

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest -m "not integration" -q && ruff check src workflow tests && snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test                                   # dataIngestion pins the three-way field sync
funsuite consolidate --help                             # the new option
# real data, read-only copy, scratch output (exact consolidate arguments from --help):
cd "$(mktemp -d)" && RESULTS=$(mktemp -d) && cp -R ~/funsuite-demo/results-full/NC_007199.1 "$RESULTS"/
funsuite consolidate ... --captain-max-distance-bp 1000        # default
funsuite consolidate ... --captain-max-distance-bp 100000000   # equals the base apart from the new fields
```

Done when: no BGC reports a captain farther than the threshold, a captain at exactly the threshold is kept, the strand relation is computed from recorded strands only, the threshold is set from the CLI and Snakemake config, recorded in `metadata.parameters` and absent from the web launcher, an older report loads, the canonical diff against the base is empty apart from the new fields at a huge threshold, the tests (unit, oracle, `dataIngestion`) and linters pass, and the docs say it.

Commit: `feat(mobilome): a captain must lie within a configurable distance (default 1000 bp) of its BGC, and its strand relation to the BGC is recorded`

## Reporting

End with: the `Verify` output (honest, including failures), the before/after tables on real demo data, the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`. T193 shows the new fields in the interface: say what it needs from this card's field names. Do not edit `AGENTS.md`.
