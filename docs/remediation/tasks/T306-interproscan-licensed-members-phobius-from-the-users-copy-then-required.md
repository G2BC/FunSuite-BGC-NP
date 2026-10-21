# T306 · InterProScan licensed members: Phobius from the user's copy, then the licensed members required

**Status:** todo

**Feature:** Step 1: one run per tool

Step 1: one run per tool · effort M · depends on: T255 (stacked below) · decisions 32, 39, 40 · spec: `docs/bgc_mining.md` ("InterProScan 6.0.3.0: the member set installed at setup")

**Order.** After T255. Independent of T256 (which runs the install genome-wide); if T256 merged first, its run picks the licensed members up through `licensed.conf` without a change.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec section named above and the files listed under **Files**.

## Why this card exists

Decision 39 (2026-10-19) made the licensed InterProScan members optional "until a follow-up card that makes them required once the user has the archives", and asked T255 to write that card. T255 installed every free member of InterProScan 6.0.3.0 and wired the licensed ones so that they run when the user's copy is installed:

- **SignalP 6 (eukaryotic, `fast`)** runs when T293's copy is installed (`signalp6.check_signalp6_health` ready): `funsuite setup --tools interproscan` writes `<install>/licensed.conf` (`params.appsConfig.signalp_euk { dir; mode = 'fast' }`), pulls `interpro/signalp:6.0i` (digest pinned) and records the member; a copy installed later, or removed, is a pre-flight failure until setup runs again (`interproscan.licensed_config_problems`).
- **Phobius 1.01** is listed (`interproscan.LICENSED_MEMBERS`, image `interpro/phobius:1.01` with its digest pinned) but FunSuite has **no installer** for the user's copy: the layout and the version line of the Phobius archive (`phobius101_linux.tgz`, https://software.sbc.su.se/phobius.html) could not be seen on the author's host, which has no copy, so a `LicensedPackage` for it would have been guessed. The pre-flight reports it "not installed (licensed, optional until T306)".
- **DeepTMHMM 1.0** is not used (decision 40: DeepTMHMM2 replaces it, from InterProScan's own image, in the default set). Nothing to do.

## Decided (the user, 2026-10-19)

- **39** The licensed members are wired to run when the user's own archive is installed, never downloaded or committed, and reported as "not installed (licensed, optional until <follow-up card>)"; this card makes them required **once the user has the archives**.
- **40** SignalP 6 fast is installed by T293 from the user's copy; DeepTMHMM2 is a default free member; DeepTMHMM 1.0 is not used; Phobius stays "run when installed".

## Task card

Files: `src/funsuite_bgc_np/licensed_tools.py` (a `PHOBIUS` `LicensedPackage`), `src/funsuite_bgc_np/interproscan.py` (`LICENSED_MEMBERS`, `licensed_member_settings`, `licensed_member_notes`, `LICENSED_FOLLOW_UP_CARD`), `src/funsuite_bgc_np/setup_tools.py` (`SetupStep("phobius", licensed=True)`, `KNOWN_TOOLS`, `check_tool_health`, the `interproscan` step's `after`), `src/funsuite_bgc_np/tool_assets.py` docstring, `tests/test_interproscan.py`, `tests/test_setup.py`, `README.md` and `CLAUDE.md` rows (`FUNSUITE_PHOBIUS_DIR`, `FUNSUITE_PHOBIUS_PACKAGE`), `docs/third_party_licenses.md` §3.8, `NOTICE`.

Do:

0. Check T255 is in the stack below this branch.
1. **Ask the user for the Phobius archive** (and confirm that they now hold every licensed archive they want required). Without it, stop and report: nothing below can be checked.
2. Phobius from the user's copy, as T293 did for SignalP 6: a `LicensedPackage` whose required files are the ones InterProScan 6.0.3.0's `SEARCH_PHOBIUS` uses (`modules/phobius/main.nf` at tag 6.0.3.0: it copies the directory, rewrites `phobius.pl` to call `decodeanhmm.64bit`, and runs `phobius.pl`), the version read from the archive itself (measured, never guessed), installed into `third_party/phobius` (`FUNSUITE_PHOBIUS_DIR`) with a manifest; `interproscan.licensed_member_settings` then yields `phobius { dir = ... }` for `licensed.conf` (`docs/licensed_applications.md`), and setup pulls `interpro/phobius:1.01` at its pinned digest.
3. Make the licensed members **required**: a missing SignalP 6 or Phobius copy becomes a pre-flight failure of `interproscan` naming the package and its download page (SignalP 6: https://services.healthtech.dtu.dk/services/SignalP-6.0/; Phobius: https://software.sbc.su.se/phobius.html), `expected_applications` always includes them, `licensed_member_notes` is gone, and `README.md` says that a default run needs these licences (decision 32 as amended by 39).
4. Verify offline on a small protein set with both members (the T255 verification recipe: containers with `--network none`), and record the licences (decision 13's review flag stays).

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
funsuite setup --tools signalp6,phobius,interproscan --licensed-package phobius=<dir>
funsuite setup --check-only --tools interproscan   # ready, with SignalP-Euk and Phobius in its applications
```

Done when: Phobius installs from the user's copy and runs in InterProScan offline, and a host without either licensed copy fails the `interproscan` pre-flight with the package, its download page and the command that installs it.

Commit: `feat(interproscan): install Phobius from the user's copy and require the licensed members`

## Outcome

(empty until the card is run)
