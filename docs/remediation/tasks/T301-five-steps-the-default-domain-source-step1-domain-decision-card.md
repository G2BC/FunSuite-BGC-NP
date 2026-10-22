# T301 · Five steps: the default domain `source` value `Step1_Domain` (decision card)

**Status:** done (t301-bgc-mining-domain-source-name, <this commit>; ruff 0 findings; `pytest -m "not integration"` 5577 passed, 86 deselected, 673 subtests; `npm --prefix web test` 1314 pass, 0 fail, 18 skipped (no web file changed); no workflow file changed, so no snakemake dry run; live: base vs branch on a fixture and on the real NC_007199.1 consolidated report, only the default `source` and the `sequence_note` producer differ; not verified: a full Chemical Structure job, which the default cannot reach on real data)

**Feature:** Five steps

Five steps, phase 1 · effort S · depends on: T252 (its branch) · spec: `docs/pipeline_five_steps.md` §3.1, §3.6

**Order.** After T252, before the renumbering train merges (T250-T254, T265, T266), so a report never changes this
value twice.

## Decided (the user, 2026-10-21, decision 42)

- Option 1, "Rename it by the §3.1 rule": `Step1_Domain` becomes `BgcMining_Domain` (the CamelCase spelling the sheet named,
  not the plainer `bgc_mining_domain`). The Task card applies as written: the default in `chemical_structure.py`,
  `docs/data_dictionary.md` §7.A, the §3.6 row of `docs/pipeline_five_steps.md`, the old value in `OLD_NAMES` of
  `tests/test_report_names.py`, and a test of the default.
- The card's Order (before the renumbering train merges) can no longer be met: the train is on `main`, so the value changes in
  the reports written from now on.

## Why this card exists (state on 2026-10-19, branch `t252-five-steps-persisted-names-by-function`)

T252 renamed every persisted name of `docs/pipeline_five_steps.md` §3.6. The T249 inventory also found one persisted
value that §3.6 does not list: `chemical_structure.py` (`ChemicalStructurePredictor`, the loop that turns the BGC Mining
domain records of a gene into `ADomainFeature`s) writes

```python
dom_source = dom.get("source", "Step1_Domain")
...
metadata={"source": dom_source, "original_domain": dom_name, **seq_meta}
```

so an A or AT domain whose BGC Mining domain record names no `source` is recorded in the Chemical Structure report with
`metadata.source = "Step1_Domain"`, and the same text names the producer in the `sequence_note` of a domain without a
translation (`SEQUENCE_NOTE_NO_TRANSLATION.format(producer=dom_source)`). The orchestrator's instruction for T252 was to
stop on a name §3.6 does not cover and report it, so T252 left it unchanged.

## Decision needed (the user)

1. **Rename it by the §3.1 rule** (recommended): `Step1_Domain` → `BgcMining_Domain` (the CamelCase column of §3.1 for
   `Step1`), or the plainer `bgc_mining_domain`. It is a persisted value, so it changes in `docs/data_dictionary.md`
   (§7.A, `ADomainFeature.metadata`) with it; no web code reads it (`git grep Step1_Domain web/src` finds nothing).
2. Keep `Step1_Domain`: it says where the domain record came from, not which step number reads it. The board would then
   list it in §3.6 as "unchanged" so a later scan does not take it for a leftover.

## Task card

Files: `src/funsuite_bgc_np/chemical_structure.py` (the default), `docs/data_dictionary.md` (§7.A), `docs/pipeline_five_steps.md`
(§3.6 row), `tests/test_report_names.py` (add the old value to `OLD_NAMES` once renamed), a test of the default in
`tests/test_chemical_structure.py`.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
python -m pytest tests/test_report_names.py -q
npm --prefix web test
```

Commit: `refactor(reports): name the default domain source by function`

## Outcome

Applied as written (decision 42, option 1): the default `source` of an A or AT domain whose BGC Mining domain entry names none is
`BgcMining_Domain`, no longer `Step1_Domain`.

- `src/funsuite_bgc_np/chemical_structure.py`: a module constant `DEFAULT_DOMAIN_SOURCE = "BgcMining_Domain"` (beside
  `SEQUENCE_NOTE_NO_TRANSLATION`) replaces the string literal in `dom.get("source", DEFAULT_DOMAIN_SOURCE)`; the `sequence_note`
  producer text is built from it (`SEQUENCE_NOTE_NO_TRANSLATION.format(producer=dom_source)`), so it reads
  `no sequence: BgcMining_Domain wrote no translation ...`. The literal had one occurrence; `git grep Step1_Domain` outside
  `docs/remediation/` found `CLAUDE.md` (the sentence that said the value was left for a decision), `docs/pipeline_five_steps.md`
  (the "Not in the table" paragraph of §3.6) and the source line; the data dictionary never spelled the old value.
- `docs/data_dictionary.md` §7.A: the `metadata` row says what `source` is (`antiSMASH`, `FunBGCeX`, `f-BGM` from the entry,
  `antiSMASH_Harvester` for a harvested domain, `BgcMining_Domain` for an entry that names none), that the default is
  `BgcMining_Domain` **in the reports written from T301 on and was `Step1_Domain` before** (the card's Order can no longer be met:
  the renumbering train is on `main`), and that nothing reads it back; the `sequence_note` sentence lists the new producer name.
- `docs/pipeline_five_steps.md` §3.6: a table row (old default to `BgcMining_Domain`) and the "Not in the table" paragraph now says
  T301 renamed it. `CLAUDE.md`: the sentence that said it was left for a decision now states the new value.
- `tests/test_report_names.py`: `\bStep1_Domain\b` joins `OLD_NAMES` (one `ON_PURPOSE` line, the data dictionary's "was Step1_Domain"),
  the scan-sees-it list gets the old `dom.get(...)` line, and the producer test pins `DEFAULT_DOMAIN_SOURCE`.
  `tests/test_chemical_structure.py`: `test_a_bgc_mining_domain_that_names_no_source_gets_the_default_source_by_function` (A and AT
  with no `source`, one with a named `source`; `source` and `sequence_note` checked; no `Step1` in the serialised records).
  Mutation check: with the constant put back to the old value the new test and two `test_report_names` tests fail.

**Nothing reads the value.** `metadata["source"]` of an `ADomainFeature` is only copied through (`metadata = {k: v for ... in dom.metadata.items()}`
in `chemical_structure.py`); no `.metadata["source"]` / `.get("source")` read of a domain exists in `src/`, `web/src` (the ribbon,
the domain table and `structureRoute.ts` never touch `ADomainFeature.metadata`; `bgc.ts` types it as `JsonObject`), Chemical
Classification, Bioactivity & Properties, BGC Annotate or the exports (the specificity TSV has no source column). The only reader
is a test. A report holding the old value therefore loads and displays unchanged; it is not rewritten, and decisions 30/31 do not
need to refuse it.

**Real data never reaches the default.** On the demo `NC_007199.1` consolidated report (and the three samples in `results/`), every
BGC Mining domain entry names its `source` (`antiSMASH` / `FunBGCeX` / `f-BGM`: 0 of 2,330 entries without one, over four consolidated reports), because the three
parsers write it. The default fires only for a hand-built or externally supplied consolidated report. So a real run changes no
byte of any report, which the live check shows.

**Live check (unit level on a fixture, plus a real report).** `$SCRATCH/T301/live.py`: a gene with three BGC Mining domain entries
(A with no `source`, AT with no `source`, A with `FunBGCeX`) through `StachelhausNnRunner.extract_features`, base (`origin/main`)
vs branch: the diff is exactly the `metadata.source` and the producer inside `metadata.sequence_note` of the two records with no
`source` (`Step1_Domain` to `BgcMining_Domain`); the `FunBGCeX` record and every other field are identical. `$SCRATCH/T301/real.py`
on the real `NC_007199.1` consolidated report (12 A/AT domains): as is, base and branch give the same sha256
(`f652e787773c9525`, sources `antiSMASH` 8, `f-BGM` 3, `FunBGCeX` 1); with every domain's `source` removed, base writes
`Step1_Domain` x12 and the branch `BgcMining_Domain` x12, nothing else changed. Each script asserts the imported package is
the one under test. Not run: a full Chemical Structure job (RAIChU, MASPR), which this change cannot affect; the default is
reached before any predictor runs.

