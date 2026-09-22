# T35 · SMIPS wrapper + parser

Phase 3 · effort L · depends on: T34,T18 · spec: C1.4

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

Dependencies are minimal by design: Phase 1 cards unblock everything; Phase 2 cards (relabel/delete) need only T01; Phase 3 wrappers need T01–T04 and, where noted, T06/T34.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Task card

**T35 · SMIPS wrapper + parser** — L · spec C1.4 · depends T34,T18
Files: `workflow/scripts/adapters/smips.py` (new), `workflow/scripts/factory.py`, `workflow/envs/smips.yaml` (new), `workflow/rules/step_01_bgc_mining.smk`, `src/funsuite_bgc_np/cassis.py` (SMIPS section), `src/funsuite_bgc_np/consolidation/parsers/smips.py`, `tests/test_cassis.py`, `tests/fixtures/smips/*`.
Do: proteins → FASTA → InterProScan `-appl PrositePatterns,SuperFamily,PfamA,SMART,TIGRFAM -f tsv,html -iprlookup` → `perl third_party/smips/smips.pl [-p <exe>] <tsv>`; parse `.anchor_gene_domains.csv` (TAB, header `smips.pl:511`) and `.anchor_genes.csv` (no header, `#` legend, ragged rows); join coordinates from GFF; `method: upstream:smips`.
Verify: `pytest tests/test_cassis.py tests/test_consolidation.py -q`; live run unverified (Linux only).
Done when: SMIPS anchors come only from `smips.pl`.
Commit: `feat(smips): wrap smips.pl over InterProScan output`

## Specification (from the audit report, Section C1.4)

**C1.4 SMIPS — effort L (depends on InterProScan, C2.3).** New `adapters/smips.py` + `envs/smips.yaml` (perl, perl-text-csv, perl-list-allutils): write proteins to FASTA, run InterProScan `-appl PrositePatterns,SuperFamily,PfamA,SMART,TIGRFAM -i <faa> -f tsv,html -iprlookup` (`smips.pl:305`), then `perl third_party/smips/smips.pl [-p <interproscan>] <tsv>`. Parse `<input>.anchor_gene_domains.csv` (TAB despite extension; header `# ID/Domain/Start/Stop/IPR/Type/Annotation`, `smips.pl:509-511`) and `<input>.anchor_genes.csv` (no header, `#` legend block, ragged rows, `:790-830,911`); join genomic coordinates from the GFF. Delete the Pfam substitution layer: `run_smips_pfam_scan` (:664-736), `load_smips_domains` (:655-661), `get_smips_hmm_path/get_smips_domains_path` (:254-303), HMM extraction (:436-476), `smips_pfam.hmm`, the invented `domains` block of `smips_domains.json` (:3-74). Keep `classify_smips_anchor` (:739-818, a genuine transliteration of `smips.pl:544-712`) only with upstream branch order restored, or drop it once `smips.pl` output is parsed. Fix `cassis.py:6,742`, `README.md:731`, `docs/step_01_bgc_mining.md:60`. Retract CASSIS clusters seeded at `cassis.py:1592`. **Unverified:** InterProScan DB size/runtime; whether the bundled `SMIPS Linux 64bit.7z` runs anywhere.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
