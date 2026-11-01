# T634 · BGC-MAC follows CHAMOIS's skip rule; a captain on a Starship sequence is a captain, not a candidate

**Status:** todo

**Feature:** Chemical Classification (BGC-MAC) · BGC Annotate class words · web captain words · board decision 74

## Decided (the user, 2026-11-01; board decision 74)

- **BGC-MAC:** the same rule as CHAMOIS (T631): a BGC antiSMASH did not predict is skipped, not failed, for BGC-MAC (opt-in), and BGC-MAC is not started when no BGC of the sample has an antiSMASH region. T631 reported it fails the same way today (`--bgc-mac` on SSB000756.1 ends `failed`; `test_bgc_mac_reads_the_same_files_and_is_unchanged` pins the old behaviour).
- **"Candidate" captain:** on a **Starship sequence** (Step 0's input) a starfish YR call is a **captain**; on a **whole genome** it stays a **candidate captain** (no element is delimited from one genome).
- **No-family captain name** (T628's provisional wording) is confirmed: `Starship captain (tyrosine recombinase)`.

## Task

1. BGC-MAC uses T631's per-BGC flag (`ChemicalClassifier._without_antismash_region`): the same `skipped (no antiSMASH region: antiSMASH predicted no BGC here)` record, not eligible, no process when none is eligible; step status and the web's state words as for CHAMOIS. Older reports load unchanged.
2. The captain words follow the input: the BGC Annotate class label (`annotation_class_map.yaml` / vocabulary label of `starship_captain`), the reconciliation's role words, the exports' notes and the web (`utils/captainOrientation.ts`, `utils/starshipMachinery.ts`, `utils/annotationRecord.ts`, the Track 2 title, the dashboard and the Explorer columns) say "captain" when the report's input is Step 0's output (`metadata.input_from_step == "gene_prediction"`) and "candidate captain" otherwise; one helper decides, nothing inferred from anything else. A report written before keeps its words.
3. Mark T628's no-family wording as decided (`resources/naming/starship_component_names.yaml`, the docs that call it provisional).
4. Tests on tiny synthetic records; web render tests over the real SSB000756.1 and NC_007199.1 cut-downs; `snakemake -n` unchanged.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build`.
