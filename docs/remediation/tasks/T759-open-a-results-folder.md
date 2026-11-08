# T759 · Open a results folder on the Home page

**Status:** done (t759-open-a-results-folder, this commit; unit tier 13,262 passed in the full run, its 5 failures were 3 of this card's own (fixed, the three files re-run: 174 passed) and the 2 known Ctrl-C tests of `test_starbase_batch.py` that pass alone; ruff 0; web `npm test` 3,326 tests / 3,308 pass / 0 fail and `npm run build` green; live check in headless Chrome on port 8089 against the real Starbase batch folder, a whole-genome tree and a copied old tree; not verified: a non-loopback bind in a browser (unit-tested over HTTP only), a folder of hundreds of whole-genome samples (scan cost 0.2 s each is measured, the 60 s cap is tested with a stand-in clock), Firefox and Safari)

**Feature:** Web app

Web, Home page · effort M · depends on: T630 (the Home page fits one screen), T252 (the five-step layout check), T612 (results layout 2)

## Decided (the user, 2026-11-07)

The request:

> "A feature in the home page to load a folder of funsuite results (both starship and whole genome). If the results are from an old version and is
> unable to load, just show a message and don't load. Keep the home page well organized as stay now. Update all documentation with this new feature."

The three answers to the questions that followed:

1. **How the folder is chosen: by typing or pasting a path.** The server reads the folder, so every view of its samples works. It is allowed only when the
   server listens on this machine, never with `--host 0.0.0.0`.
2. **One sample or many.** The path may be one sample's results folder, or a results directory or a Starbase batch folder that holds several (Starship and
   whole-genome alike); the samples found are listed with the folder they came from.
3. **Remembered until removed.** The opened folders are kept in a small file of the server's upload directory, with a Remove button.

## What is built

- `src/funsuite_bgc_np/server/results_folders.py`: the registry of opened folders (`ResultsFolders`, `registry_for(upload dir)`), the scan
  (`scan_folder`: breadth first to 3 levels, a sample tree told by its step reports in either layout, never entered, no link followed, caps on
  directories, samples and seconds), the check of each sample with the loader `GET /api/results` runs (`check_sample`: older version, no BGC Mining report,
  a report the contract refuses, bad or duplicate name) and the sample key `<folder id>/<name>` (`parse_sample_key`).
- `server/app.py`: `GET /api/results/folders`, `POST /api/results/folders`, `POST /api/results/folders/remove` (403 unless loopback; the Host/Origin guard
  and `_read_json_object` as for every POST); one reading of `sample` for every endpoint that takes one (`_sample_key`, `_sample_dir`, and the loaders of
  `GET /api/results` and the ZIP); `GET /api/samples` lists the samples of the opened folders; `run_server` reads the remembered file at start.
- `server/annotation_rows.py` `inside_tree`, used by the exports, Gene Prediction files and final output: a step folder that is itself a link out of the
  sample's tree serves nothing.
- Web: `utils/resultsFolders.ts` (the one reader), `services/api.ts` (three requests), `BgcDataContext` (`resultsFolders`, `openResultsFolder`,
  `removeResultsFolder`; the open sample is closed when its folder is removed), `components/common/ResultsFolders.tsx` and `RunRow.tsx`, the Home page's
  Completed runs box, and the five sample lists, the Progress page and the ZIP name, which print a sample's name and not its key.
- Docs: `CLAUDE.md` (Gotchas), `CHANGELOG.md`, `docs/data_dictionary.md` §18, one line of `README.md`, the `funsuite view` help.

## Outcome

**Measured.** The scan of the real Starbase batch folder (`~/funsuite-batch/starbase-curated-mac-partial`, 138 Starship trees in layout 2, 284 directories listed, every sample checked with the loader) takes 1.3 s; a whole-genome tree (Af293, 6 MB report) 0.3 s; `load_merged_dataset` costs 0.01 s for a Starship and 0.2 s for a genome, which is why each sample is checked when the folder is scanned (the listing never scans again; opening the folder again does).

**Live check** (headless Chrome 157, port 8089, the worktree's code, light and dark, 1440 x 900 and 390 px): the path typed into the field and Enter pressed opened the batch folder (138 runs under its heading, the count line "144 datasets" with six synthetic own runs), `~/Downloads/GCF_000002655.1` (a tree that is itself one sample), a mixed folder (a copy of one Starship, the same name as one of the batch's, and a copy of Af293's report under its pre-five-step names) and refused a folder holding only the old tree with "1 sample found in ..., it cannot be loaded. OLD_GENOME: Written by an older FunSuite-BGC-NP: this results tree predates the five-step layout; re-run the pipeline on this sample." The mixed folder lists the old tree as a text row "Not loaded: ..." beside its loadable Starship. A Starship of the batch folder and the same-name one of the mixed folder opened under different keys (`75991d5c61a2/SSB000205.1`, `233ff51c1487/SSB000205.1`), the BGC page's evidence drawer asked `annotation-context`, `annotation-exports` and `annotation-evidence` with the key (200), the sample's ZIP downloaded as `SSB000205.1_results_and_logs.zip` (5.2 MB) and the whole-genome sample opened. After a server restart the remembered folders were listed, the one whose directory had been moved away as `missing` with its sentence; a foreign `Host` and a foreign `Origin` were refused (403). Remove took a folder out of the list. No console error.

**The Home page stays as it was.** Base (`origin/main` 934f9572) against this branch, same server data (six runs), Chrome 157: at 1440 x 900 and 1920 x 1080 the page height and the Completed runs box (330.5 px) are identical in light and dark (the list absorbs the new row; a folder is a group inside the one scroller). The base itself measures 1,055 px high at 1440 x 900 in this Chrome (the T630 figure of 900 does not reproduce here, base or branch) and 1,080 at 1920 x 1080. At 390 and 320 px the field adds 50 to 66 px to a page of 2,645 and 2,880 px; nothing scrolls sideways.

**A hardening found on the way.** The exports, Gene Prediction files and final output endpoints only checked that a file resolved inside its step folder, so a step folder that was itself a link to somewhere else served what was there; they now also require the step folder inside the sample's tree (`annotation_rows.inside_tree`), for the server's own results as for an opened folder.

**Left, not done.** The listing is a snapshot: files added to an opened folder later are seen when the folder is opened again. A folder with thousands of whole-genome samples stops at the 60 s cap and says so; there is no per-sample "check later". The field is not drawn when the server is not loopback-bound (no disabled control, no sentence), because the page cannot tell that from a server without the feature.
