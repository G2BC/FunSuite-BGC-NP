# T306 · InterProScan licensed members: Phobius from the user's copy, then the licensed members required

**Status:** todo (decided 2026-11-04, decision 77: install Phobius from the user's licensed copy, the native Linux route included; required for the next release; item 3 replaced by card T668)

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

## Decided (the user, 2026-11-04, decision 77)

The user holds the Phobius licence. Build the installer from the user's copy (`licensed_tools.py`, like SignalP 6 and DeepLoc 2.1) for both InterProScan routes: the container route and the native Linux route of T656 (`interproscan_native.py` lists Phobius in `NOT_INSTALLED_NATIVELY`). Why it matters: with DeepTMHMM2 off (T655) and no Phobius, a run has no transmembrane source, so `tm_count` is null, transport roles are withheld or flagged `tm_unchecked` and secretion is `topology_not_assessed` for every gene. The running EBC batch of 368 Starships is in that state and the user accepts it for this run ("It's not a problem"); its trees are not re-run. **Target: the next release** ("For the next release it will be solved"), with T657. **Item 3 is replaced by card T668** (the user, 2026-11-04): licensed tools are not required on every host. `funsuite setup` first asks which licensed tools to use (DTU's tools, Phobius, possibly others), the user then gives the licence files of each one chosen, and only a chosen tool is required. This card provides Phobius as one of those licensed packages.

## The user's copy (2026-11-04)

The user's licensed archive is on the Mac at `~/Downloads/phobius101_linux.tgz` (608,972 bytes, sha256
`caf6256d04f8977578b8f0914ee4f4a5bf7bd82af1e67af3932c7762a6627f3e`), so this card no longer waits for it. Read, not run, in the board review:

| File | Bytes | sha256 | What it is |
| --- | --- | --- | --- |
| `phobius/phobius.pl` | 11,397 | `4847c0515134c52a32533ad3d04143288a9fd721dc48571833969d66993c8fbd` | the Perl wrapper (`#!/usr/bin/perl -w`, Perl 5.6 or later); it runs `$FindBin::RealBin/decodeanhmm` |
| `phobius/decodeanhmm` | 135,268 | `84d74966512960213b9fba8d496231cb43c58cbaebac348c1a5c26ae7bbc45ae` | ELF 32-bit i386, dynamically linked (`/lib/ld-linux.so.2`): does not run on a 64-bit host without 32-bit libraries |
| `phobius/decodeanhmm.64bit` | 1,181,448 | `1d314da59ea745b8fba109b9d2188b2a1f769a79573ec169c365ee060c382286` | ELF 64-bit x86-64, statically linked (Linux 2.6.32) |
| `phobius/phobius.model` | 29,333 | `a9d4f264ac72a7cd641dcb4bb244e9d29641a3dbaad2a48712d56381fd5465f7` | the model |
| `phobius/phobius.options` | 1,022 | `a7604adbf048af90ef6bb35143a2552c9e3eb91127a927b74de7c775c74bd36d` | its options |
| `phobius/README` | 929 | `5850027baefc0ae8232d6388b934818f4eb7d9dcc136703bf415ae1112fd0a78` | version 1.01, (c) 2004 Käll, Krogh, Sonnhammer; the citation (J. Mol. Biol. 338:1027-1036) |
| `phobius/OPSD_SHEEP`, `phobius/Q8TCT8` | 384, 605 | `8211c33997d89e492a010a0e934d6392de77d49b3ae7283100bc819e1be44c45`, `2c78218b5510afe14355bbb93072105ab49dd9a65367b3bad8b322d0030f6eb2` | two example sequences |

What follows for the installer (verify each against InterProScan 6.0.3.0's own documentation for Phobius before coding it, never guessed):
- `phobius.pl` calls `decodeanhmm` from its own directory, which is the 32-bit build. On a 64-bit Linux host the 64-bit static decoder must be the
  one it runs; how InterProScan expects that (a copy of `decodeanhmm.64bit` named `decodeanhmm` in the installed directory, never an edit of
  `phobius.pl`) is to be read from upstream's documentation.
- Neither binary runs natively on macOS: on a Mac only the container route can run Phobius (an amd64 image, emulated on Apple silicon).
- The archive holds **no licence file**. `licensed_tools.licence_files` and the manifest (T293) expect one, so record what the user accepted
  (the licence terms of the download, with its date) another way, and say so in `docs/third_party_licenses.md`. Ask the user for the licence text
  or e-mail if they have it.
- The archive should not live only in `~/Downloads`: the DTU originals of SignalP 6 and DeepLoc 2.1 were lost from there (Linux pack, 2026-11-02). Stale in the card: it predates T316 (InterProScan runs in BGC Annotate), T655 and T656.
