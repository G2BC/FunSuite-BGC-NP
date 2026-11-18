# T793 · Resistance track: the dashboard's summary and the release gate

**Status:** done (t793-resistance-summary-follows-the-gate; the user chose option A on 2026-11-18; docs only: rule RS-6 and `docs/bgc_annotate.md` §33.12 name the dashboard's summary among the gated views; the test that the panel is not drawn while the gate is closed is T804's, because the panel does not exist before it)

**Feature:** BGC Annotate · policy for the genome dashboard

Policy text, Python and the web's reader · effort S · depends on: the user's answer to W1 · spec: `docs/redesign/proposal.md` §6.18 ("Self resistance") and decision 16 of §10; `docs/bgc_annotate.md` §33.12; rules RS-2 and RS-6 of `docs/features_and_rules.md`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

The approved genome dashboard has a panel `Self resistance`: four figures and three charts of the candidate genes (clusters with a
candidate by class, candidates by role, candidates by the copies of their marker outside every cluster). Every one of them is a count of
candidates across clusters.

Rule RS-6 hides exactly that while the release gate of the resistance track is closed: the cluster's candidates block, the step page's
value and the overview column are not drawn; a candidate is shown on its own gene only. The gate is closed because the user declined, on
2026-11-05 (board decision 82), to approve a statement of the error rate of measurement 1.

So the panel and the rule disagree, and only the user can say which gives way.

## Decision needed

**W1.** A or B, as described under **What to do**. Recommendation: **A**, because the gate is the user's own rule and nothing about the measurement has changed since
it was closed. Its cost is plain: with A the approved panel does not appear on any result that exists today. If the user wants to see the
panel now, B is the honest way to do it: the rule changes in the open, with its reason, instead of the dashboard reading around it.

## Decided (the user, 2026-11-18)

"Question W1 - A": **the dashboard follows the gate.** The policy does not change. The genome dashboard's `Self resistance` panel is drawn
only while `resistanceGate(metadata).surfaced` is true, like the cluster's own block; on every result that exists today it is absent.
Option B is not built.

## What to do

Build the option the user chooses.

- **A. The dashboard follows the gate.** No change to the policy. The panel of T804 is drawn only when the gate is open
  (`resistanceGate(metadata).surfaced`), like the other cluster-level views. On every result that exists today the panel is absent.
  This card then only adds the sentence to rule RS-6 that the dashboard's summary is one of the gated views, and the test that pins it.
- **B. The summary is shown while the gate is closed.** Policy P6 records one more field of the gate, for example
  `dashboard_summary: shown`, with its reason; reconciliation writes it into `metadata.reconciliation.resistance.release_gate`; the web's
  reader gains `resistanceGate(metadata).summary`, which T804 asks. Rule RS-6 and `docs/bgc_annotate.md` §33.12 say what is shown (counts of
  candidates, by class, role and copies) and what stays hidden (the cluster's own block, any ordering of clusters by it). The policies'
  version moves. Nothing else of the track changes: no role, level or class reads it, and a candidate never becomes a claim about a
  compound.

Whichever is chosen, the wording rules of the track stay: no page says "resistant to", "resistance gene" or "mechanism of action".

## Files

Option A: `docs/features_and_rules.md`, `docs/bgc_annotate.md`, `web/src/tests/frontendGuidelines.test.mjs`. Option B also:
`src/funsuite_bgc_np/resources/annotation_policies.yaml`, `bgc_annotate/resistance_block.py`, `consolidation/models.py`, `web/src/types/bgc.ts`,
`web/src/utils/annotationRecord.ts`, `docs/data_dictionary.md`, `tests/test_resistance_block.py`, `web/src/tests/annotationRecord.test.mjs`.

## Tests

Option B: the loader refuses a policies file whose gate field is not one of its words; the record carries the field; the reader returns it;
the existing proof that no row of the track can give a role still passes unchanged.

## Done when

The user's answer is recorded in this file under **Decided**, and the rule, the policy, the reader and their tests say the same thing.

## Verify

```bash
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web test
npm --prefix web run build
python scripts/local_ci.py --ref <branch>
```

## Outcome

Option A is docs and a test. The docs are done here: rule RS-6 of `docs/features_and_rules.md` and §33.12 of `docs/bgc_annotate.md` list
the dashboard's summary among the views the closed gate hides. The test cannot be written yet, because the panel does not exist: card T804,
which builds it, now says that the panel is drawn only when `resistanceGate(metadata).surfaced` is true and that its render test proves the
panel absent on a result whose gate is closed (every result that exists today). No policy, model, reader or web file changes.
