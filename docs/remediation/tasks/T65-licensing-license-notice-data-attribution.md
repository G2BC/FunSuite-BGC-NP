# T65 · Licensing: AGPL-3.0-or-later for the whole package

Phase 4 · effort M · depends on: T72 · spec: C4.5 · stage 1 (the analysis) is done and committed; the user decided on 2026-09-29 (board decision 13): AGPL-3.0-or-later. Stage 2 (applying it) is done on branch `t65-apply-agpl` (2026-09-29; see the board row); the text below is kept as the record of what it asked.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Decision (user, 2026-09-29)

**AGPL-3.0-or-later for the whole package**: option A of `docs/third_party_licenses.md` (board decision 13, which supersedes decision 9's "MIT if possible"). Options B (MIT after moving the copyleft parts out) and C (a mixed licence) are not taken, so nothing has to move out of `mibig_blast.py`, `cassis.py`, `starfish.def` or the `nrpys` probe. The analysis' open question is closed; the card asks the user only for the copyright holder line (item 3). What follows is the project's reading of the licences, not legal advice.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

Dependencies are minimal by design: Phase 1 cards unblock everything; Phase 2 cards (relabel/delete) need only T01; Phase 3 wrappers need T01–T04 and, where noted, T06/T34.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## State after stage 1 (branch `t65-licensing`, commit `10022c5`)

- `docs/third_party_licenses.md` exists: the inventory (sections 3.1-3.7), the four files that carry copyleft upstream code (B1-B4, which AGPL-3.0-or-later covers, so they no longer block anything), the obligations a `NOTICE` must carry (section 4) and the re-check commands (section 5).
- The package ships no third-party data. `src/funsuite_bgc_np/data/` is gone: the two starfish assets come from the `third_party/starfish` clone through `bootstrap_starfish` (sha256-pinned to `37a0544`), the GPL `smips_domains.json` was deleted, `pfam_biosynthetic.txt` is downloaded by `bootstrap_icsbgc` at Fungal_ICSBGCs `dd5d13e` with a sha256, the MASPR table is downloaded at setup since T72, and `web/node_modules/` is untracked.
- Still missing, and the work of this card: `LICENSE`, `NOTICE`, the SPDX licence in `pyproject.toml` (it says `license = { text = "MIT" }` under a comment that the choice is unsettled), and the final wording of the README licence section and CLAUDE.md's licence sentence (both were rewritten on 2026-09-29 to say "decided, not yet applied").

## Task card

**T65 · Licensing, stage 2: apply AGPL-3.0-or-later** — M · spec C4.5 · depends T72

Files (about ten; if the source-offer item alone pushes the card past its budget, split it into its own card per protocol 2): `LICENSE` (new), `NOTICE` (new), `pyproject.toml`, `README.md` (License section), `CLAUDE.md` (Gotchas, licence sentence), `docs/third_party_licenses.md` (section 1), `src/funsuite_bgc_np/mibig_blast.py`, `src/funsuite_bgc_np/cassis.py` (`classify_smips_anchor`) and `workflow/containers/starfish.def` (upstream notices), and, for the source offer, `src/funsuite_bgc_np/server/app.py`, `src/funsuite_bgc_np/cli.py` (the `view` banner), `web/src/components/layout/Footer.tsx`, `web/src/tests/frontendGuidelines.test.mjs`, `tests/test_server.py`.

Do:

1. **`LICENSE`**: the unmodified GNU AGPL-3.0 text from https://www.gnu.org/licenses/agpl-3.0.txt (fetch it).
2. **`pyproject.toml`**: `license = "AGPL-3.0-or-later"` (an SPDX expression, PEP 639) with `license-files = ["LICENSE", "NOTICE"]`; delete the "Licence not settled" comment; add `/LICENSE` and `/NOTICE` to the sdist `include` list if the backend does not pick them up on its own. Hatchling accepts an SPDX `license` string and `license-files` only from a release newer than the current `hatchling>=1.18.0` pin (PEP 639 support; find the version in hatchling's changelog, do not guess) and the pin is raised to it. Classifiers: add `License :: OSI Approved :: GNU Affero General Public License v3 or later (AGPLv3+)` only if a real build accepts it beside the expression (PEP 639 deprecates the classifier next to an expression and a backend may refuse both); otherwise keep the expression alone and say so.
3. **`NOTICE`**:
   - FunSuite's own line: the copyright holder and AGPL-3.0-or-later. The holder is the one question for the user: `pyproject.toml` says only "FunSuite-BGC-NP contributors", git history has one author and the remote is `github.com/G2BC/FunSuite-BGC-NP`. Use "FunSuite-BGC-NP contributors" unless the maintainer names a person or an organisation, and report which line went in.
   - Every third-party component of `docs/third_party_licenses.md` sections 3-4 with its licence and what applies: the CC BY 4.0 attribution (MIBiG, with its citation and Zenodo DOI; the BGC-MAC/MAP weights); the restrictions a user inherits and FunSuite never redistributes (MEME Suite 4.12.0 non-commercial, PROSITE CC BY-NC-ND 4.0, SMART academic use, SUPERFAMILY's agreement, ClassyFire's commercial clause); the upstream programs the package's own files derive from (antiSMASH's KnownClusterBlast scoring in `mibig_blast.py`, `smips.pl` in `classify_smips_anchor`, starfish's recipe in `starfish.def`).
   - **Components that declare no licence**, listed by name and pinned commit: the MASPR runtime and its Stachelhaus-NN table (`abhinadduri/MASPR` `bf975f7`), `EvoCatalysis/BGC_annotation` (`d611981`), the BGC-Finder code CoreFinder runs (`873bd12`) and Fungal_ICSBGCs' `pfam_biosynthetic.txt` (`dd5d13e`). State that FunSuite ships none of them (`funsuite setup` downloads them from the authors' public repositories), that three are imported in-process (MASPR's `substrate_smiles.py` by Step 2 with the `maspr` engine, the BGC_annotation modules by `bgc_mac_map`, BGC-Finder's `main.py` by `corefinder_driver`) and that one loop of `bgc_mac_map.py` mirrors BGC_annotation's code. Choosing AGPL for FunSuite gives none of them a licence. **Follow-up, written into `NOTICE` as open:** ask each author for a licence or a written permission (an issue on each repository), record the answer and its date in `NOTICE` and the analysis, and rewrite the mirrored loop if the answer is a refusal or never comes.
4. **Upstream notices**: the three files that carry copyleft upstream code keep the upstream notices (AGPL-3.0 §4-§5, GPL-3.0 §4-§5). Give `mibig_blast.py`, `classify_smips_anchor` and `starfish.def` a header naming the upstream work, its copyright holders, its licence and the fact that FunSuite modified it, taking the wording from the upstream files' own headers (fetch them at the pinned versions of the analysis).
5. **Network-use source offer (AGPL-3.0 §13)**: read §13 in the `LICENSE` just added before coding. As the project reads it: a *modified* version that users interact with remotely through a network must prominently offer them its Corresponding Source, and `funsuite view` is such a service whenever it is bound beyond `127.0.0.1` (`--host 0.0.0.0`; the default is loopback, where the only user is the person who runs it). Since anyone may modify and expose it, the app carries the offer: a "Source code" link in `Footer.tsx` (dual theme, accessible name and focus ring per `AGENTS.md`), the same URL and the running version (the `pyproject.toml` version, plus the git commit when available) in `GET /api/health` or another read-only `GET` route that keeps the `_refuse_foreign_request` guard and sends no CORS headers, and one line in the `funsuite view` banner. The URL is a single constant (default: the project repository) with a `funsuite view --source-url` override, so whoever modifies the app points it at their own source. Tests: `tests/test_server.py` (the field or route) and `frontendGuidelines.test.mjs` (the footer link). Record in the README that an unmodified local run needs nothing more, and mark the reading as the project's, not legal advice.
6. **README**: rewrite the "Decided, not yet applied" paragraph of the License section (written on 2026-09-29) as the plain statement (AGPL-3.0-or-later, `LICENSE`, `NOTICE`, the analysis) and add the network-use note; keep the paragraph on the third-party tools' own licences.
7. **`CLAUDE.md`**: rewrite the Gotchas sentence "The package licence is decided: AGPL-3.0-or-later ... until it lands `pyproject.toml` still says MIT" (written on 2026-09-29) as the final rule (AGPL-3.0-or-later, board decision 13; code taken from an upstream program keeps that program's notice; an unlicensed upstream file is listed in `NOTICE` and never vendored).
8. **`docs/third_party_licenses.md`**: section 1 becomes the conclusion "AGPL-3.0-or-later, applied by T65"; B1-B4 stay as the list of files derived from copyleft upstream code, now with their notices in place; the decision note added on 2026-09-29 becomes a statement of fact, "The options put to the user" is cut to a one-line record of A, B and C, and the "Until T65 stage 2 applies option A" paragraph goes. Leave the `cassis2.def` row for T103.
9. **Compatibility check**: confirm from the metadata recorded in the analysis (sections 3.2 and 3.6) that every library FunSuite imports in-process can be combined with AGPL-3.0-or-later (the analysis lists them permissive: MIT, BSD, Apache-2.0, PSF-based and the Biopython licence); report any surprise instead of accepting it silently.

Verify:

```bash
conda activate funsuite-bgc-np
OUT="$(mktemp -d)" && python -m build --sdist --wheel --outdir "$OUT" .
unzip -l "$OUT"/*.whl | grep -i -e LICENSE -e NOTICE            # both are in the wheel's dist-info
tar -tzf "$OUT"/*.tar.gz | grep -i -e LICENSE -e NOTICE         # and in the sdist
unzip -p "$OUT"/*.whl '*/METADATA' | grep -i license            # names AGPL-3.0-or-later
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view --host 127.0.0.1 --port 8080 --no-browser &   # the banner names the source URL
curl -s http://127.0.0.1:8080/api/health                    # carries the source URL and version
git grep -n -i -e "not settled" -e "not yet applied" -e "still undecided" -e "license = { text" -- README.md CLAUDE.md pyproject.toml docs/third_party_licenses.md   # nothing
```

Render the footer in light and dark in a browser (the frontend tests are static source scans; say so if it was not rendered).

Done when: `LICENSE` and `NOTICE` ship in the sdist and wheel, `pyproject.toml` declares AGPL-3.0-or-later, the three derived files carry their upstream notices, `funsuite view` offers its source, no doc says the licence is open, and the unlicensed components are listed in `NOTICE` with the follow-up.

Commit: `chore(license): AGPL-3.0-or-later for the package, NOTICE and a source offer for funsuite view`

## Specification (from the audit report, Section C4.5)

- **C4.5 Licensing.** Add `LICENSE` + `NOTICE`; either drop AGPL-3.0 starfish DBs and the GPL-3.0 SMIPS table from the wheel (fetch at setup) or change the package licence; record source, commit and licence for every file under `data/`.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
