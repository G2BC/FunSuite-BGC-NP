# T457 · Three small audit items: eggNOG-mapper labelled a pre-release, a context-dependent DMATS role, README citations

**Status:** todo (written in the board review of 2026-11-04, decision 77; the plan's uncarded T457, optional; item 2 needs the PI)

**Feature:** Audit follow-ups (labels and citations)

Docs + Python · effort S · depends on: the PI for item 2 · audit rows C18, C22, C24 of `docs/remediation/audit_2026-10-23/`

## Why and task

1. **C18.** eggNOG-mapper 3.0.0-beta6 is a pre-release by upstream's own word (`eggnog.py`'s docstring says so), but the version a run records and the
   web shows does not. Record it as MIBiG 5.0rc1 is (`5.0rc1 (pre-release)`: a label beside the version, in the run record and the summary).
2. **C22.** The DMATS role does not depend on context: on Af293 89 % of genes are E3 and none E4 (the audit's count, 2026-10-23). Decision 56 Q9.5
   leaves the rule to the PI (with T443 b, done). Ask the PI in the session of T348; build only what the PI decides.
3. **C24.** The audit found tools cited in `README.md` without their papers (2026-10-23; not re-checked in the board review). Check that each tool of
   `docs/third_party_licenses.md` has its citation in the README, and add the missing ones.

## Verify

`python -m pytest -m "not integration" -q -k eggnog` · `npm --prefix web test`

## Outcome

*Written by the session that runs this card.*
