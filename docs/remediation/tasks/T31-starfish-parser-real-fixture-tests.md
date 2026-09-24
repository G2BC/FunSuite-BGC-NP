# T31 · starfish parser + real fixture (single-genome scope)

Phase 3 · effort M · depends on: T30 · spec: C1.1, amended 2026-09-24 (single-genome scope, board decision 7)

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

## Scope: one genome (board decision 7, 2026-09-24)

FunSuite analyses one genome per sample and has no comparison genomes. T30 runs only `starfish annotate → consolidate → sketch` plus the tutorial's family `hmmsearch`. This parser reads **only** those outputs.

| Goal | Parsed here | Never parsed or produced |
|---|---|---|
| Find | Candidate captains (`tyr`-tagged genes) with coordinates, strand, gene origin and `sketch` neighbourhood | Element calls (`<prefix>.elements.*`) |
| Classify | Captain family = best `YRsuperfams.p1-512.hmm` profile hit (profile name verbatim, or `null`) | Naves, haplotypes, regions |
| Delimit | Nothing: `boundaries: null`, `boundary_method: "not_computed"` | `insert.bed/.stats`, `flank.bed/.singleDR.stats`, DRs, TIRs, target sites, cargo lists |

Why: starfish finds element boundaries by aligning an element's flanks against the same site left empty in **another** genome. `insert` skips the captain's own genome (`main/insert:1455-1458`) and `die`s when no other genome exists (`main/insert:210`). A `sketch` neighbourhood (genes within `-m` bp of each other) is not an element, and a candidate captain may be "unaffiliated", starfish's term for a captain with no element. Never call these records "Starships".

## Task card

**T31 · starfish parser + real fixture (single-genome scope)**: M · spec C1.1 (amended) · depends T30

Files: `src/funsuite_bgc_np/consolidation/parsers/starfish.py`, `src/funsuite_bgc_np/consolidation/parsers/base.py` (new `RawStarfishCaptain`), `tests/fixtures/starfish/*` (new, `git add -f`), `tests/fixtures/README.md`, `tests/test_starfish_parser.py` (new), `tests/test_consolidation.py` (the `.elements.*` recognition test near line 551), `README.md`.

Do:

1. **Real fixture first.** It needs a Linux x86-64 host: T30's live run.
   - Run T30 on `data/genomes/GCF_000002655.1` (*A. fumigatus* Af293).
   - If the outputs are too large to commit (above ~1 MB in total), re-run on the one chromosome that carries the most candidate captains, chosen from the whole-genome result, rather than trimming upstream files.
   - Commit the small outputs byte for byte, with `git add -f` since `.gff` is git-ignored:
     - `{ome}_tyr.filt_intersect.{gff,fas,ids}` (or `.filt.*`) and `{ome}_tyr.filt_intersect.new2overlap.ids` (or `.filt.old2new.ids`);
     - `{ome}.bed` and `{ome}.mat` from `sketch`;
     - `{ome}_tyr_vs_YRsuperfams.out`;
     - `funsuite_starfish_run.json` and `input/{contig,gene}_map.tsv`.
   - Record the host, the command, and the starfish, metaeuk and hmmer versions in `tests/fixtures/starfish/README.md` and in the `tests/fixtures/README.md` index.
   - No expected captain count is asserted before the run.
2. **Pin the layouts against the fixture before writing code** (*unverified* until then):
   - whether `sketch` BED column 2 is 0-based or 1-based: compare each captain's BED row with its GFF row;
   - the attribute keys in BED column 8;
   - the 2-column `.ids` files;
   - the `hmmsearch --tblout` columns (target, query/profile, full-sequence E-value and bit score).
3. **Records.** Emit one `RawStarfishCaptain` per `tyr`-tagged row of the `sketch` BED, with:
   - `gene_id` and `contig`, with the genomeID prefix removed through the T30 maps;
   - `start` and `end`, 1-based inclusive (CLAUDE.md), and `strand` `1`/`-1`;
   - `neighbourhood_id` (BED column 7) and `neighbourhood_start`/`neighbourhood_end` (span of that neighbourhood's rows, documented as "sketch neighbourhood, not element boundaries");
   - `gene_origin`: `"predicted"` for a new metaeuk gene or `"existing"` for a lifted-over gene model, from the `new2overlap`/`old2new` files;
   - `captain_family`, `family_evalue` and `family_bitscore`, all `null` when there is no hit at E ≤ 0.001;
   - `method: "upstream:starfish@<version from the manifest>"`;
   - `boundaries: null`, `boundary_method: "not_computed"` and `scope: "single-genome"`.

   The best family hit is the tutorial's own selection: `perl -p -e 's/ +/\t/g' <tblout> | cut -f1,3,5 | grep -v '#' | sort -k3,3g | awk '!x[$1]++'`, which is the lowest full-sequence E-value per captain. Reproduce its tie-breaking (with `LC_ALL=C`, `sort` falls back to a whole-line byte comparison).
4. **Parser API.**
   - `parse()` returns `[]`, because starfish calls no BGCs.
   - `parse_starships()` always returns `[]`: element records need at least 2 genomes. T77 decides the fate of `RawStarship`.
   - New `parse_candidate_captains()` returns the records above.
   - `can_parse()` is true only for a directory holding a manifest with `scope: "single-genome"`.
   - A directory with `.elements.*`, `.insert.*` or `.flank.*` files and no such manifest raises a clear error: "multi-genome starfish element calls are outside FunSuite's single-genome scope".
   - Files of the engine deleted in T17 (`starfish_elements.tsv`, `starfish_summary.json`) stay unrecognised.
   - The ETL and report schema are not changed here (T77).
5. **Docs.** Update README § Starfish ("Upstream outputs the parser reads") and the parser docstring to name the parsed files and the fields that stay `null`.

Tests (`tests/test_starfish_parser.py`, unit tier, bound to the committed real fixture):

- Every `tyr` gene in the `.ids` file appears exactly once. Its coordinates equal its row in the committed GFF, 1-based inclusive, and its strand is `1`/`-1`.
- `captain_family` equals the output of the tutorial shell pipeline run on the fixture's table (`perl`, `sort` and `awk` are on CI's Ubuntu runner and on macOS). Also test a synthetic tie and a captain with no hit (`null`).
- Every record has `boundaries is None`, `boundary_method == "not_computed"`, `scope == "single-genome"` and `method` starting `upstream:starfish@`.
- **Scope:** `parse_starships()` returns `[]` for the fixture. A `tmp_path` holding `x.elements.bed` and no manifest raises the out-of-scope error. The T17 file names are ignored.
- IDs round-trip: no record carries the `<genomeID>_` prefix.

Verify:

```bash
python -m pytest tests/test_starfish_parser.py tests/test_consolidation.py -q
python -m pytest -m "not integration" -q
git status --short --ignored tests/fixtures/starfish   # every fixture file tracked, none only ignored
python -c "from funsuite_bgc_np.consolidation.parsers.starfish import StarfishParser as P; from pathlib import Path; r=P().parse_candidate_captains(Path('tests/fixtures/starfish'),'GCF_000002655.1'); print(len(r), {x.captain_family for x in r})"
```

Done when: every field of every candidate captain traces to a byte in a committed real upstream file, and nothing in the parser can produce an element boundary.

Commit: `feat(starfish): parse single-genome starfish outputs; add real fixture`

## Original specification (audit C1.1, superseded where it conflicts with the scope above)

**C1.1 starfish — effort L.** Install via the upstream Apptainer recipe (`third_party/starfish/apptainer/starfish.def:22-24`: `conda install -c egluckthaler starfish`) or a linux-only env; do **not** add `starfish` to `workflow/envs/starfish.yaml` (linux-64 only, python 3.8 vs `requires-python>=3.10`; bioconda `starfish` is an unrelated spacetx tool). `cnef` ships in the package (`meta.yaml:12-13`), no source build. Wrapper: `StarfishTool`/`StarfishAdapter` become thin shells running `starfish annotate → consolidate → sketch → insert → flank → summarize` with `check=True`, building the assembly/GFF manifests each command expects; single-genome runs raise an explicit FunSuite-side precondition error (upstream `insert` exits 0 with zero boundaries). Parse `<prefix>.elements.fna/.feat/.bed` (`main/summarize:221,225,236`), `<prefix>.insert.bed/.stats` (`main/insert:300-301`), `<prefix>.flank.bed/.flank.singleDR.stats` (`main/flank:191,196`), annotate's `.hmmout`, `.hmmout.ids`, `.filt.fas/.gff`, `.filt_intersect.*`. Delete `predict_starships` (:910), `detect_flanking_repeats` (:789), `classify_biosynthetic_cargo` (:857), `BIOSYNTHETIC_KEYWORDS` (:67-93), `export_starship_clusters` (:1039), the `Starship*` dataclasses (:153-247) and the tests pinning them (`test_starfish.py:110,135,286-289,409-418,448-501`); rewrite `parsers/starfish.py:19-25,73-74` to real filenames. Cite Gluck-Thaler & Vogan 2024, NAR 52(10):5496-5513, DOI 10.1093/nar/gkae327 (Crossref-verified), AGPL-3.0. **Unverified:** exact `.elements.feat` column layout (pin against a real run before writing the parser); flag parity between clone 37a05449 and the published 1.1.0 artefact; whether the Apptainer image builds today.

**Amendments (2026-09-24).**

- `.elements.*`, `.insert.*` and `.flank.*` are never produced under the single-genome scope, so they are not parsed. The `.feat` layout question is moot.
- annotate's `.hmmout` is not used for families. The tutorial's separate `hmmsearch` on the renamed `.filt_intersect.fas` is used instead, because its target IDs match the final gene names.
- `starfish_elements.tsv` and `starfish_summary.json` stay deleted, with no derived view.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
