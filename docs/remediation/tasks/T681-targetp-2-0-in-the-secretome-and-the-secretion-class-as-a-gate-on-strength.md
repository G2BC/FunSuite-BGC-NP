# T681 · TargetP 2.0 added to the secretome, and the secretion class used as a gate on strength, never on existence

**Status:** done (t681-targetp-secretome, the branch's single commit, on vr-pack-wave4; built and tested with a synthetic package and a stand-in program: ruff 0, unit tier 11,685 passed with 3 timing-sensitive failures that pass alone (two Ctrl-C tests of the Starbase batch, one BUSCO download test), web 2,699 passed and the build; the live check waits for the user's own TargetP 2.0 copy: no copy was available, so the program's real output, labels and behaviour on macOS arm64 and Linux x86_64 are unverified; see Outcome)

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

No user decision was needed. Where the card left a choice it was decided from the code and the evidence, and each is open to the PI:

1. **Licence and distribution (verified from DTU's own pages, 2026-11-04).** TargetP 2.0 is distributed on DTU Health Tech's academic terms, the same as SignalP 6's: free for staff and students of publicly funded academic, education or research institutions (others: health-software@dtu.dk), "personal and internal research use at one Site", no giving the program to third parties or sublicensing, no modification of its source without written consent, no commercialization, no benchmark publication to third parties without written consent; the download link and the licence are emailed to an academic address; the page offers Linux and Darwin builds. The GitHub repository the service page links (CC BY-NC-SA) holds the code for training and testing the network, not the distributed program, and FunSuite uses none of it. So the card's premise holds and TargetP follows T668's rule, not decision 39's.
2. **`targetp_only` and the reason.** SignalP finds no signal peptide and TargetP calls `SP`: class `targetp_only`, reason `targetp_disagrees_with_signalp`, evidence the TargetP row; no transmembrane, ER-retention or GPI check is made of a signal peptide SignalP did not find, so it is never `classical`. It outranks `deeploc_extracellular_only` (a signal-peptide call is a stronger statement than a whole-protein localisation; DeepLoc's rows stay evidence). With SignalP not run there is no class at all, TargetP or not: TargetP is read beside SignalP, never in its place (a protein with only TargetP is a case the card did not ask for).
3. **"Recorded whenever the two differ."** The reason is also added, last, to a gene with a SignalP signal peptide that TargetP does not call `SP` (`mTP` or `noTP`), whatever its class, `classical` included; `GeneAnnotation` allows that one reason on a `classical` gene and nowhere else. A protein both call `SP`, or neither, is no disagreement. `mTP` makes no row (a mitochondrial presequence is not a signal peptide); it is counted from the summaries the chunks keep.
4. **`targetp_only` does not raise a virulence row's level.** The gate data (`virulence.secretion_gate.raises`) lists `classical` alone, which is what T680's `family_level` does; a signal peptide only one of two tools finds is not the classical class. Open to the PI.
5. **Item 4 (GPI, animal track).** T680's table fits it with one new source kind, `gpi_proxy` (a reading of `localization`'s rows, the same proxy the secretion class reads, shared as `gpi_proxy.read_proxy`), so the entry `gpi_anchored_cell_wall` (animal track, `virulence_associated`, E3, two references resolved against Crossref) is in T680's resource and written by T680's annotator under `host_context` `animal` or `both`, only while the proxy is usable.
6. **TargetP's rows are `signal_peptide` rows at level E4** (an ML predictor alone, as DeepLoc 2.1's; the InterProScan members' rows are E3).
7. **Policies 1.35.0, vocabulary unchanged (1.24.0).** The secretion `classes` list and the new `targetp` section are read policies, so the version moves once; the `virulence` section is data nothing reads yet. The vocabulary declares no new feature type (`signal_peptide` and `virulence_family` exist); only the `signal_peptide` `source` sentence names TargetP.

## Outcome

**What changed.**

- `licensed_tools.py`: `TARGETP` in `PACKAGES` (inner directory `targetp-2.0/`, required and executable `bin/targetp`, `only_inner`, version from the directory's name because no file of the package was read: `LicensedPackage.version_file` may be `None`). `targetp.py` (new): `check_targetp_health`, `run_targetp` (the documented command, `reporting.run_process` under the step's limit), `parse_summary` (header-driven, both label spellings, refuses anything else), `probe_version`. `setup_tools.py`/`cli.py`: a licensed `SetupStep`, health, bootstrap and help text; the prompt, `--licensed targetp`, `--licensed-package targetp=<dir>`, `FUNSUITE_TARGETP_PACKAGE` / `FUNSUITE_TARGETP_DIR` come from T668's generic code.
- `bgc_annotate/localization.py`: TargetP is the fifth tool of `localization` (tool run `TargetP`, `not_requested` "not chosen at setup" when not chosen), run per chunk, `signal_peptide` rows `TargetP:SP` (E4), its summary kept beside the chunk, a `targetp` block in the summary; a `targetp` key in the cache parameters only when chosen, so a tree annotated without it keeps its key.
- `reconcile.py`, `consolidation/models.py`, `annotation_policies.yaml` (1.35.0): `targetp_only`, `targetp_disagrees_with_signalp`, `metadata.reconciliation.secretion.targetp`, the `virulence` section (`secretion_gate`, `gpi_track_dependence`). `web/src/types/bgc.ts`, `utils/annotationRecord.ts`, `docs/bgc_annotate.md` (§14.10, new §14.12 and §32.8), `docs/data_dictionary.md`: the value sets in step (the web wording is T687's; the new class prints as plain text).
- Item 4: `gpi_proxy.read_proxy`, `virulence_family_table` (`gpi_proxy` source, `GpiContext`), `virulence_families` (reads `localization`, the calibration and the PPV floor in the cache key), `resources/virulence/virulence_families.yaml` (24 entries).
- Docs: README, CLAUDE.md, NOTICE, CHANGELOG, `docs/third_party_licenses.md`, `docs/linux_host.md` (§4.7).
- Tests: `tests/test_targetp.py` (new, 122), `tests/secretion_scenarios.py` and `tests/fixtures/annotation/secretion/golden_without_targetp.json` (what the base said of 16 scenarios and of the default `localization` run), and the existing licensed-tool, setup, localization, secretion and virulence tests updated for the fourth tool and the 24th entry.

**Acceptance.** Without TargetP every existing secretion class, reason, GPI reading, summary count and `localization` evidence table and cache key is what the base produced (16 scenarios compared with values written by running the base code; the default `localization` run's table sha256 and cache key equal the base's; the 93 real Af293 genes the web tests serve validate unchanged). With TargetP a protein SignalP calls negative and TargetP calls SP is `targetp_only` and the disagreement is counted. A non-secreted PF11584 protein still gets its row, at E3, with the E2 it would have if classical.

**What stayed unverified.** No TargetP copy was available. The command line and the summary layout come from other pipelines' code (Predector, Fungi_BFD, a Galaxy wrapper) and DTU's precomputed predictions (the reader parses all 6,049 lines of the *S. cerevisiae* file; not committed); the labels the installed program writes (`noTP`/`mTP` or `OTHER`/`MT`), that it answers every sequence, the residues it accepts, whether the Darwin build runs natively on Apple silicon, the name of the Darwin archive's top directory and the content of `targetp-2.0.readme` are to be read from the user's copy. The user's commands are in the report.
