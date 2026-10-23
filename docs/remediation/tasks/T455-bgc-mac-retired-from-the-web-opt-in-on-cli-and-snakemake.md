# T455 · BGC-MAC: retired from the web, opt-in on the CLI and in Snakemake with its measured correctness stated

**Status:** todo (decided 2026-10-23, decision 55)

**Feature:** Chemical Classification (Step 4)

Python + web · effort M · audit issue CHEM-05 · Claude Science Phase 0 answer Q9.1 · independent of T443

## Why this card exists

The scientific assessment of 2026-10-23 measured BGC-MAC on the 21 characterised Af293 clusters.

- **Agreement:** its class matched the known compound family 6 times out of 21.
- **Genome-wide bias:** it called Terpene for 27 of 53 BGCs, in a genome whose characterised chemistry is mostly NRPS and PKS.
- **Its probability barely predicts correctness** (Claude Science, M10):

  | Top probability | Correct |
  | --- | --- |
  | below 0.6 | 1 of 5 |
  | 0.6 to 0.8 | 2 of 10 |
  | 0.8 or above | 3 of 6 |

  The median top probability is 0.71.
- **It is trained on MIBiG 4.0** (M3, `third_party/bgc_mac_map/configs/dataset.yaml`: `mibig_json_4.0` + `mibig_gbk_4.0`). Every genome with MIBiG entries is therefore in its training data. No clean evaluation with curated fungal clusters is possible.

Claude Science recommended demoting it to a secondary opinion and setting an abstain threshold only after the core extents of T443 exist, because any threshold named now would be invented.

## Decided (the user, 2026-10-23, decision 55)

> "Retire this tool. Do not delete everything. Keep BGC-MAC command line and snakemake as optional with info about correctness. Remove everything about BGC-MAC from the web frontend."

1. **CLI.** `funsuite chemical-classification` runs BGC-MAC **only when asked**: a new opt-in flag (`--bgc-mac`), default off. The standalone `funsuite bgc-mac` stays.
   - `--skip-bgc-mac` is kept as an accepted no-op that says BGC-MAC is now opt-in, so existing scripts do not break.
   - The `--help` text and the run log state the measured correctness: 6 of 21 on Af293, probability not informative, trained on MIBiG 4.0 so in-distribution for any genome with MIBiG entries.
2. **Snakemake.** A config key (for example `chemical_classification.bgc_mac.enabled: false`), off by default. When it is off, the step's strategy omits BGC-MAC and the `onstart` gate does not require it. `required_tools_for_step("chemical_classification", ...)` follows the flag; T118 asks for one helper per question.
3. **Records.** When BGC-MAC runs, its record carries `bgc_mac_top_probability`, `role: secondary_opinion` and the correctness note. It **never sets or overrides a class**. In Q5.1's class precedence, BGC-MAC is removed. When it is not run, the fields stay `null` and the report records `bgc_mac: not_requested`.
4. **Web: remove everything about BGC-MAC.**
   - The web runner no longer runs BGC-MAC in a job, and there is no launcher option for it.
   - Drop the `bgcmac` Progress card, `BgcMacProbabilityBar`, `BgcMacEnsembleChart`, the "BGC-MAC Prediction" columns of the Discovery tables, its entries in `ClassificationTab`, `toolStates.ts`, `serviceReasons.ts` and `completionSummary.ts`, and the Help and About text (`HomePage`, `HelpPage`, `AboutPipelinePage`, `DiscoveryPage`).
   - **Older reports:** a report that still holds `bgc_mac_*` fields (an older run, or an opt-in CLI run) loads unchanged. The web simply does not show them. Keep the fields in `types/bgc.ts` as data-contract fields, marked "not displayed (decision 55)".
5. **Not in this decision.** **BGC-MAP** (Chemical Structure's structure-to-BGC match score) shares the `funsuite-bgc-mac-map` env and assets but is a different model. It stays as it is until the user decides. Ask on 2026-10-27, because the same MIBiG 4.0 training caveat applies to it. `funsuite setup` keeps installing the shared assets.

## Task

- **Python**, in `chemical_classification.py`, `cli.py`, `setup_tools.required_tools_for_step`, `workflow/` (config, strategy, the `onstart` gate through the helper) and `server/pipeline_runner.py`:
  - opt-in flag and config key;
  - the correctness text, defined once (a constant that the help text, the log and the docs quote);
  - remove BGC-MAC from the web job and its `bgcmac` card.
- **Web:** delete the two components and every reference listed above. Update `frontendGuidelines.test.mjs`, adding a scan that fails any BGC-MAC text, component or field read in `web/src` outside `types/bgc.ts`. Update `resultStates.test.mjs`, `toolStates.test.mjs` and `completionSummary.test.mjs`.
- **Docs:** `docs/chemical_classification.md` gets a "BGC-MAC (opt-in, CLI and Snakemake only)" section with the measurements and the training-data caveat. Update `README.md`, `config/README.md`, `CLAUDE.md` (the Snakemake and web paths) and `docs/data_dictionary.md` (fields filled only when opted in, not displayed).

## Verify

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite chemical-classification results/<sample>              # no BGC-MAC, report says not_requested
funsuite chemical-classification results/<sample> --bgc-mac    # BGC-MAC runs, record carries role and correctness note
```

- Headless Chrome on a tree that holds `bgc_mac_*` values: no BGC-MAC text anywhere in the web at 1280 / 390 / 320 px, light and dark.
- A web job's Progress page has no BGC-MAC card.

## Outcome

(empty until the card is run)
