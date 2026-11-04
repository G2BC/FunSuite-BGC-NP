# T646 · Gene-cluster-family networking across samples: one seeded BiG-SCAPE run over the detected BGCs of many Step 0 samples

**Status:** closed (board review of 2026-11-04, decision 77: dropped by the user; no cross-Starship networking in FunSuite, consistent with the drop of T472)

**Feature:** BGC Mining · BiG-SCAPE (`bigscape.py`, `funsuite bigscape`) · keeps T616 unchanged

T616 (the user's instruction of 2026-10-31: "when execute step 0, always skip big-scape") removed BiG-SCAPE from single-Starship runs, where one Starship has too few BGCs to network. The Mycology Nordics 2026 abstract promises "gene-cluster-family networking" across Starships. `funsuite bigscape` clusters the GenBank files of one directory or sample. Nothing stages the detected BGCs of many samples, and `merge-reports` and `export` work per sample. BiG-SCAPE seeding (T111, T135: `PYTHONHASHSEED=0`, numpy seed 0, recorded in the manifest) makes one input reproducible. As `docs/bgc_mining.md` says, families still depend on the set of inputs.

## Task

1. A multi-sample entry, for example `funsuite bigscape-samples --samples <dir>... | --sample-list <file> --out <dir>`, stages from each sample's consolidated cluster GenBanks **only detected BGCs**: at least one detector, `whole_sequence` false, evidence-only predictions excluded. Records are named `<sample>__<bgc_id>` and staged in a sorted, deterministic order.
2. It runs BiG-SCAPE once, using the existing launcher, seeds, cutoff, classify and MIBiG options of `funsuite bigscape`, and writes:
   - `gcf_membership.tsv`: sample, bgc_id, gcf_id, cutoff, BiG-SCAPE class, consensus class;
   - the network edges, with the samples and BGCs at each end;
   - a manifest with each input GenBank's sha256, the input-set hash, the seeds, the BiG-SCAPE version and the command.
3. Per-sample runs are unchanged: T616 still skips BiG-SCAPE when Step 0 runs.
4. Tests: unit tier for staging (three tiny synthetic sample trees; the whole-sequence and evidence-only BGCs are left out; names and order are deterministic). An integration test runs BiG-SCAPE twice on the same three trees and gets identical memberships.

## Files

`src/funsuite_bgc_np/bigscape.py`, `src/funsuite_bgc_np/cli.py`, `tests/test_bigscape*.py`, `docs/bgc_mining.md` (§ BiG-SCAPE).

## Acceptance

Run on copies of three Step 0 sample trees with detected BGCs: one GCF table and network covering exactly their detected BGCs, identical in two runs. Whole-sequence BGCs (for example SSB000034.1's) are absent.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`.

## Outcome

(Written by the implementer: what was built, the tests, the live check on a copy, what was not done.)
