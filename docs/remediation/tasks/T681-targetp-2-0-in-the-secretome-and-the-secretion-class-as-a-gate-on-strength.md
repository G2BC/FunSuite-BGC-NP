# T681 · TargetP 2.0 added to the secretome, and the secretion class used as a gate on strength, never on existence

**Status:** todo (imported 2026-11-04 from the Claude Science pack as pack id T671, decision 79)

**Feature:** BGC Annotate (Step 2) · virulence submodule · annotator `localization` (T275, T481) extended

Extends the existing secretion class (T481) rather than building a second secretome, and fixes the one rule
that most often costs a pipeline real effectors.

## Why this card exists

FunSuite already computes a calibrated `secretion_class` with `secretion_reasons` from SignalP 6, DeepTMHMM2,
Phobius, the GPI proxy and the `[HKR]DEL` rule (T481, `docs/bgc_annotate.md` §14.10). The virulence submodule
needs exactly that, with one tool added and one rule stated. Two things are missing: TargetP, and an explicit
statement that the secretome is a **gate on the strength** of downstream evidence, not a filter on its
existence.

## Evidence

Verified 2026-11-04 (`effector_review.md` §3.2, §11.5 item 3):

- **TargetP 2.0** (Almagro Armenteros et al. 2019, *Life Science Alliance*, doi:10.26508/lsa.201900429) had the
  **highest confirmed-effector recall (92 %)** of any secretion caller in the Predector benchmark, and makes a
  mitochondrial/other discrimination SignalP does not. `TargetP-3.0` returns 404 at DTU: 2.0 is current.
- **SignalP 6.0** (Teufel et al. 2022, doi:10.1038/s41587-021-01156-3) remains current — `SignalP-7.0` returns
  404 at DTU, so there is no SignalP 7. Distribution is DTU-licence-gated and absent from Bioconda, exactly the
  case FunSuite already solves with `--licensed-package` (T293). TargetP 2.0 is distributed on the same terms.
- **DeepTMHMM2** exists as a 2026 preprint (doi:10.64898/2026.08.24.746435) but the DTU `DeepTMHMM-2.0` service
  page returns 404, so there is nothing new to pin; FunSuite's current DeepTMHMM2 install stands.
- **NetGPI 1.1** (doi:10.1016/j.crbiot.2021.01.001) is current; **PredGPI** is superseded and its host was
  unreachable.
- **A known 8–16 % of confirmed effectors fail signal-peptide prediction**, including named cases (FolSix12,
  BghBEC3, Vdlsc1, BgtAVRk1). A hard secretome filter therefore discards real effectors silently.
- **GPI anchoring is track-dependent.** In animal-pathogenic fungi, GPI-anchored cell-wall proteins are a major
  adhesin and immune-evasion class, so a positive GPI call is **positive** evidence on the animal track while
  it is a **negative** for apoplastic-effector candidacy on the plant track. The current rule treats it only as
  a reason against secretion (`gpi_anchor_proxy` → `sp_retained`).

## Task

1. Install TargetP 2.0 as a licensed tool on the T293 pattern (`funsuite setup --tools targetp
   --licensed-package targetp=<dir>`), run it in `localization`, and emit its call as a
   `signal_peptide`-scoped row with `tool: targetp`, `method: upstream:targetp@2.0`. When it is not installed
   the pre-flight says "not installed (licensed, optional)" and the run records `not_requested`.
2. The secretion class gains **one** new value and **one** new reason, and no existing value changes meaning:
   `targetp_only` (no SignalP signal peptide, TargetP calls a secretory signal peptide) and the reason
   `targetp_disagrees_with_signalp`, recorded whenever the two differ. The disagreement count goes in
   `metadata.reconciliation.secretion`, so the recall penalty is visible per run.
3. **The gate rule, written into `annotation_policies.yaml` as part of the virulence section:** the secretion
   class may **raise or lower the level** of a virulence evidence row (T680 item 3, T682) and may **never
   decide whether that row exists**. A non-secreted protein with an `effector_specific` domain still gets its
   row, at the lower level, with the reason recorded.
4. **The GPI call becomes track-dependent.** Under `host_context` `animal` or `both` a positive GPI proxy also
   writes a `virulence_family`-adjacent row `gpi_anchored_cell_wall` (class `virulence_associated`, E3, owned
   by T680's resource) while keeping its existing effect on `secretion_class` unchanged. Under `plant` it keeps
   today's behaviour only. The existing proxy-usability gate (PPV floor, T481) applies unchanged.
5. `docs/bgc_annotate.md` §14.10 is updated; the web wording of the new class and reason is T687's.

## Files

`src/funsuite_bgc_np/bgc_annotate/localization.py`, `src/funsuite_bgc_np/targetp.py`,
`src/funsuite_bgc_np/licensed_tools.py`, `src/funsuite_bgc_np/setup_tools.py`,
`src/funsuite_bgc_np/bgc_annotate/reconcile.py`,
`src/funsuite_bgc_np/resources/annotation_policies.yaml`, `src/funsuite_bgc_np/consolidation/models.py`,
`docs/bgc_annotate.md`, `tests/test_annotation_localization.py`.

## Acceptance

With TargetP installed, a protein SignalP calls negative and TargetP calls SP gets `secretion_class`
`targetp_only` and the disagreement is counted in the metadata; without it, every existing secretion class is
byte-identical to today's on a copy of an existing results tree (a regression test on the Af293 fixture). A
non-secreted protein carrying PF11584 still receives its T680 row, at the lower level.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T671 is board **T681**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

**TargetP 2.0 is a licensed tool under T668's rule**, not decision 39's: it is added to `licensed_tools.PACKAGES`, `funsuite setup` asks about it with the others (`--licensed targetp,...`), a chosen copy is required and verified on every path, and one not chosen is `not_requested` "not chosen at setup" (the pack's "not installed (licensed, optional)" is retired). Verify from DTU's own page that TargetP 2.0 is distributed on the same terms as SignalP 6 before it is coded.

The live check needs the user's own TargetP 2.0 copy (DTU's academic download). Without it the card is built and tested with stand-ins and the live check waits for the copy; no licensed file enters the repository, a test or a fixture.

## Decided

(empty until the user decides)

## Outcome

(empty until the card is run)
