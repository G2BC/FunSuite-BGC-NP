# T18 · CASSIS+SMIPS: delete heuristics; disable until wrapped

Phase 2 · effort M · depends on: T01,T02 · spec: C1.3/C1.4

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

**T18 · CASSIS+SMIPS: delete heuristics; disable until wrapped** — M · spec C1.3/C1.4 · depends T01,T02
Files: `src/funsuite_bgc_np/cassis.py` (delete :238-303,316,436-476,655-736,931-1069,1168-1186,980,1010-1019; keep `classify_smips_anchor` :739-818 with upstream branch order), `src/funsuite_bgc_np/data/cassis/smips_pfam.hmm` (delete), `src/funsuite_bgc_np/data/cassis/smips_domains.json` (keep only `ipr_to_domain`), `tests/test_cassis.py:35-46,53,71-90,139-195,358-370`, `config/config.yaml:23-24,79-91`, `README.md:730-748`, `docs/step_01_bgc_mining.md:60`, `src/funsuite_bgc_np/consolidation/parsers/{cassis,smips}.py`.
Do: `run_cassis`/`run_smips` raise "not yet wrapped; see T32/T35"; remove both from default tools; docs say so.
Verify: `pytest tests/test_cassis.py tests/test_tools.py -q`; `snakemake -n`.
Done when: no CASSIS/SMIPS-labelled output can be produced locally.
Commit: `fix(cassis,smips): remove Python reimplementations and disable pending real wrappers`

## Specification (from the audit report, Section C1.3/C1.4)

**C1.3 CASSIS — effort L.** Env: perl ≥5.30 + the cpanm modules in `third_party/cassis/build.sh:5` + MEME suite (or unpack the shipped PAR binary); preflight requires `perl`, `cassis.pl`, `meme`, `fimo`. Wrapper: per anchor, write the upstream 5-column TAB annotation (gene, contig, start, stop, strand; sorted) and genome multi-FASTA, run `perl third_party/cassis/cassis.pl --annotation <a> --genome <g> --dir <w> --anchor <id> --cluster <name> --prediction --meme <e> --fimo <p> --frequency <int 0-100> --gap-length <0-5> --num-cpus <n>` (only `--annotation`/`--genome` required, `cassis.pl:187-203`); CASSIS itself runs MEME `-dna -nostatus -mod anr -nmotifs 1 -minw 6 -maxw 12 -revcomp -evt <e>` and FIMO. Convert `config.yaml:81` `max_frequency 0.01` to upstream integer 0-100 (default 14). Parse `<dir>/<cluster>/CLUSTER/<anchor>_all_predictions.csv` (header `cassis.pl:1722`: `# motif, motif score, first promoter, last promoter, first gene, last gene, length`), `PROMOTERS/all_promoter_positions.csv`, `bs_per_promoter_fimo.csv` (TAB; sniff the FIMO header as `cassis.pl:1528-1543` does). Delete `discover_consensus_kmer_motif` (:1050), `count_motif_hits` (:931), `predict_island_borders` (:1069), the syntenic fallback (:1168-1172), pseudo-score (:1186), synthetic PWM writer (:1010-1019), dead MEME regex (:980), unused `get_third_party_*_dir` (:238-251), and tests `test_cassis.py:71-90,139-195`. Cite Wolf et al. 2016, Bioinformatics 32(8):1138-1143, DOI 10.1093/bioinformatics/btv713. **Unverified:** whether all cpanm modules resolve on conda-forge; MEME versions on bioconda vs the hardcoded FIMO column (:1042); PAR binaries on this platform; runtime (~40 min/anchor upstream).

**C1.4 SMIPS — effort L (depends on InterProScan, C2.3).** New `adapters/smips.py` + `envs/smips.yaml` (perl, perl-text-csv, perl-list-allutils): write proteins to FASTA, run InterProScan `-appl PrositePatterns,SuperFamily,PfamA,SMART,TIGRFAM -i <faa> -f tsv,html -iprlookup` (`smips.pl:305`), then `perl third_party/smips/smips.pl [-p <interproscan>] <tsv>`. Parse `<input>.anchor_gene_domains.csv` (TAB despite extension; header `# ID/Domain/Start/Stop/IPR/Type/Annotation`, `smips.pl:509-511`) and `<input>.anchor_genes.csv` (no header, `#` legend block, ragged rows, `:790-830,911`); join genomic coordinates from the GFF. Delete the Pfam substitution layer: `run_smips_pfam_scan` (:664-736), `load_smips_domains` (:655-661), `get_smips_hmm_path/get_smips_domains_path` (:254-303), HMM extraction (:436-476), `smips_pfam.hmm`, the invented `domains` block of `smips_domains.json` (:3-74). Keep `classify_smips_anchor` (:739-818, a genuine transliteration of `smips.pl:544-712`) only with upstream branch order restored, or drop it once `smips.pl` output is parsed. Fix `cassis.py:6,742`, `README.md:731`, `docs/step_01_bgc_mining.md:60`. Retract CASSIS clusters seeded at `cassis.py:1592`. **Unverified:** InterProScan DB size/runtime; whether the bundled `SMIPS Linux 64bit.7z` runs anywhere.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
