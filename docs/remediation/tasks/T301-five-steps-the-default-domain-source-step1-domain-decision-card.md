# T301 · Five steps: the default domain `source` value `Step1_Domain` (decision card)

**Status:** todo (decided 2026-10-21, decision 42: option 1, rename `Step1_Domain` to `BgcMining_Domain`)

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

(empty until the card is run)
