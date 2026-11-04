# T306 · InterProScan licensed members: Phobius from the user's copy, then the licensed members required

**Status:** done (t306-phobius-from-the-users-licensed-copy, the branch's single commit; items 1, 2 and 4 built and checked live on the container route (the user's real `phobius101_linux.tgz`, `interpro/phobius:1.01` at its pinned digest, InterProScan 6.0.3.0, five proteins in 30 s, `localization` reads 24 Phobius rows); item 3 was replaced by card T668 and is NOT built; the native Linux route is built and its host probes checked by shell equivalents in a linux/amd64 `ubuntu:22.04`, but NOT run end to end: the EBC host runs it; `funsuite setup` itself was not run, only its installer function and mocked phases)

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

Branch `t306-phobius-from-the-users-licensed-copy` (base `origin/main` `4869a196`), one commit. Lane 1, first card: T668 (setup asks which licensed tools to use) and T657 are stacked on it.

### What was built

- **`licensed_tools.py`: Phobius is a licensed package** (`PHOBIUS`, tool id `phobius`; `PACKAGES` and so `LICENSED_TOOLS`, `--licensed-package phobius=<dir>`, `FUNSUITE_PHOBIUS_PACKAGE`, `FUNSUITE_PHOBIUS_DIR`, `third_party/phobius`). The archive extracts into one directory `phobius/`; the package is `only_inner` (a new field: the extraction directory is shared with whatever else is in `~/Downloads`, so only `phobius/` is copied, never the directory that holds it), the required files are the ones InterProScan's `SEARCH_PHOBIUS` runs (`phobius.pl`, `decodeanhmm.64bit`, `phobius.model`, `phobius.options`), the version is read from the README (`Phobius ver 1.01`, measured), `phobius.pl` and the 64-bit decoder must be executable, and `phobius.pl` must still hold the line `/decodeanhmm";` that InterProScan's `sed` rewrites (an edited script is refused: FunSuite never edits the user's copy). The licensor, terms and URL are per package now (they were hard-coded DTU text in the manifest and the notes; the SignalP 6 and DeepLoc 2.1 texts are byte for byte what they were).
- **The record for a package with no licence file**: the manifest holds `licence_files: []`, `licence_statement` (stated by the user by naming the package to setup; `verified: false`; the terms and the URL of the download page) and `release`: `PHOBIUS_RELEASE` pins the name, size and sha256 of the user's archive `phobius101_linux.tgz` (`caf6256d...`, 608,972 bytes) and the sha256 of its 8 members (hashes only), and the manifest says whether every installed file is identical (informational, never a refusal). The licence terms are quoted from https://software.sbc.su.se/phobius.html (read 2026-11-04) in `docs/third_party_licenses.md` section 3.8, `NOTICE` and the module docstring.
- **`phobius.py` (new, the `signalp6.py` of Phobius)**: `phobius_dir()`, `phobius_program_dir()` (the `phobius/` that `licensed.conf` names), `interproscan_app_config()`, `check_phobius_health()`, `native_runtime_problems()` (the host side of the native Linux route: `/usr/bin/perl` loads `IPC::Open2`, `Fcntl`, `POSIX` and `FindBin`, and `decodeanhmm.64bit` starts and prints `decodeanhmm 1.2211d`) and `skipped_proteins()`.
- **InterProScan wiring (`interproscan.py`)**: the Phobius member has `licensed_tool="phobius"`, `licensed_member_settings()` returns every licensed member whose copy is ready (so `licensed.conf` gets `phobius { dir = '<root>/phobius' }`, the install pulls `interpro/phobius:1.01` at its pinned digest and records the member, the run asks for it, the `interproscan_ingest` cache key changes with the member list); `LICENSED_FOLLOW_UP_CARD` is gone and the state is the plain "not installed (licensed, optional)" of decisions 39 and 40 (the notes name `--tools <tool>,interproscan`); a run that includes Phobius records `results.phobius` (the proteins InterProScan's FASTA writer does not give it: a `B`, `J`, `O` or `Z`, or a character outside its alphabet; they have no match, which is not "no helix"). `interproscan_native.py`: Phobius left `NOT_INSTALLED_NATIVELY`, `native_problems` runs the host probes when Phobius is among the applications, `native_record` records the interpreter and decoder.
- **`setup_tools.py`**: `SetupStep("phobius", licensed=True)` (no env, no rule env), `interproscan` is installed after it, `KNOWN_TOOLS`, `check_tool_health`, `bootstrap_tool`; `cli.py` help; `scripts/linux_host/check_host.sh` prints an `info` line when `/usr/bin/perl` cannot load the modules.
- **Docs**: `README.md` (tool row, layout, setup table, asset roots, the licensed-tools section with the commands, readiness table, InterProScan rows), `CLAUDE.md` (asset root, package variable), `docs/third_party_licenses.md` (3.4.1 row, 3.8 row with the quoted terms and the DOI checked against Crossref), `NOTICE`, `docs/bgc_mining.md`, `docs/bgc_annotate.md`, `docs/data_dictionary.md` (`results.phobius`), `docs/linux_host.md` (new 4.5: Phobius on the EBC host).

### Item 3 (make the licensed members required) is NOT built

The user's decision of 2026-11-04 (decision 77) replaced it by card T668: licensed tools are not required on every host; `funsuite setup` first asks which licensed tools to use, the user gives the licence files of each one chosen, and only a chosen tool is required. Here the licensed members stay exactly as decisions 39 and 40 made them: optional, "not installed (licensed, optional)", `expected_applications` includes a member only when its copy is installed, and a default run needs none of them. What changed is that "optional until T306" is gone from every message (the state no longer waits for a card). T668 builds on `licensed_tools.PACKAGES`, which now holds the three tools.

### Facts read from the sources (not guessed)

- InterProScan 6.0.3.0 (the installed clone, `modules/phobius/main.nf`, `subworkflows/scan/main.nf`, `conf/applications.config`, `docs/licensed_applications.md`, `lib/.../FastaFile.groovy`): `appsConfig.phobius.dir` names the extracted directory; `SEARCH_PHOBIUS` has `stageInMode 'copy'`, so the `sed -i 's|/decodeanhmm";|/decodeanhmm.64bit";|'` edits a per-task copy; `phobius` is licensed software without a mode (`dir` only), not a deep-learning member (`--run-ml` does not apply); `WRITE_FASTA` drops sequences with `B`, `J`, `O`, `Z` or a character outside the protein alphabet; the library is labelled `Phobius 1.01` whatever the copy states. `phobius.pl` line 25 is `my $DECODEANHMM = "$PHOBIUS_DIR/decodeanhmm";`.
- Phobius page (https://software.sbc.su.se/phobius.html, 2026-11-04): "intended for academic users only", "Other users are requested to contact Erik Sonnhammer at Erik.Sonnhammer@gmail.com", "I agree to use the obtained software only for private study, education or nonprofit research". The paper's DOI (10.1016/j.jmb.2004.03.016) was checked against Crossref.
- The archive (`tar -tzvf`): 8 files in `phobius/`, no licence file; the sha256 of every member equals the card's table.

### Verification

| What | Result |
| --- | --- |
| `ruff check src workflow tests` | 0 findings |
| `python -m pytest -m "not integration" -q` (clean worktree, 9 min 55 s, while the other lane ran live checks) | 11,222 passed, 804 subtests, 219 deselected, **2 failed**: `tests/test_starbase_batch.py::test_ctrl_c_with_two_starships_running_cancels_both_and_they_run_again_on_the_next_start` and `::test_ctrl_c_still_works_when_a_library_replaced_pythons_handler_below_python` (stand-in job API and signals, timing under load; they touch nothing of this change and the whole file passes alone: 43 passed in 2.4 s) |
| New `tests/test_phobius_assets.py` | 43 tests: the copy of the inner directory from a shared parent, the manifest (no licence file, statement, release identical and differing), the three ways to name the package, the guards (missing file, version, edited `phobius.pl`, not executable, archive), pre-flight absent / installed / strict variable / size and sha256, the member settings and `licensed.conf`, the proteins not given, the host probes with stand-in `perl` and decoder (missing perl, a module missing, a decoder that does not start, wrong banner), setup (plan, step, without a copy, with a copy, the variable, a broken package), the CLI, and that no tracked file is named like one of the package's. All packages are synthetic; nothing of Phobius is in the repository |
| Tests changed because the state and the sets changed | `test_interproscan.py` (the "until T306" wording, `LICENSED_MEMBERS`, the bootstrap now covers a second licensed copy, the plan order), `test_interproscan_native.py`, `test_setup.py`, `test_signalp6_assets.py` (7 expected failures, all from the change) |
| The user's real archive through `licensed_tools.install_package` into a scratch root | installed from a directory that also held an unrelated file and directory (neither copied), 8 files, `release.identical: true`, `installed_problems(deep=True)` empty, modes kept (`0750` for the script and decoders) |
| Container, `interpro/phobius:1.01` (pulled; digest `sha256:968adcf1...` equals the pin), `linux/amd64`, `--network none`: the InterProScan process by hand on the archive's two example sequences | after the `sed` the script runs: `OPSD_SHEEP` 7 helices and `Q8TCT8` (PSL2_HUMAN) a signal peptide with its N-, H- and C-regions plus 9 helices; the 32-bit `decodeanhmm` fails (`Could not open '/lib/ld-linux.so.2'`), so the `sed` is what makes it run; perl's `-w` prints two `Use of uninitialized value $predstr` warnings on stderr, stdout is clean |
| **InterProScan 6.0.3.0 itself, container route, through `interproscan.run_interproscan_on_proteins` and `funsuite interproscan`**, with Phobius from the real installed copy, on four real proteins of Af293 chromosome 6 and one with a `B` | pre-flight clean; 30 s (`funsuite interproscan`: 37 s); 24 matches on 2 of 5 proteins; `results.phobius` names the protein with the `B`; `localization.read_run` makes 24 Phobius rows (`upstream:phobius@1.01`, E3): `AFUA_6G13780` (a twelve-helix transporter) 17 rows with 8 `TRANSMEMBRANE`, `AFUA_6G14060` 7 rows (signal peptide 1-18 with N-, H- and C-regions, one helix 247-268), the two soluble proteins none. Phobius 1.01 undercounts the multi-helix protein (8; DeepTMHMM2: 12): it is the weaker `tm_count` source, adequate for the transmembrane/soluble call P7 needs |
| Host probes in a linux/amd64 `ubuntu:22.04` (shell equivalents of `native_runtime_problems`) | the 64-bit decoder prints `decodeanhmm 1.2211d` and, after the `sed`, `phobius.pl` runs; **the minimal image's `/usr/bin/perl` (`perl-base`) has no `FindBin`** (`Can't locate FindBin.pm`), which `phobius.pl` loads: that is what the pre-flight and `check_host.sh` name. On macOS the same probe reports the decoder as not starting (`Exec format error`), as it must |
| `funsuite setup --check-only --tools phobius` (real function, scratch `FUNSUITE_PHOBIUS_DIR`) | installed: `phobius 1.01: ready`; absent: the "not installed (licensed, optional)" line with the install command |

### Not verified

- The native Linux route end to end (the EBC host runs it; commands below). The Python probe function was run on the Mac only (container and host probes were checked by shell equivalents in `ubuntu:22.04`).
- `funsuite setup` itself with a Phobius copy (the protocol forbids it here): its phases are mocked in the tests and the installer function ran on the real archive; `bootstrap_interproscan` with Phobius is covered with fake hosts (image pull, `licensed.conf`, record), not against Docker. Docker was used only for the image pull and runs above (the image `interpro/phobius:1.01` is now in this Mac's Docker, 40 MB).
- A web job and a full `funsuite bgc-annotate` with Phobius (no consolidated BGC report was run); Apptainer, Podman and Singularity.
- A protein with `B`, `J`, `O` or `Z` is only recorded (`results.phobius`), not turned into a `tm_topology_check` row: a CDS translation holds none of those letters, so it was left (the DeepTMHMM2 treatment of `docs/bgc_annotate.md` section 12.9 is the model if one ever does).

### Commands for the user (nothing was installed for you)

```bash
# This Mac (container route). Keep the archive somewhere that is not ~/Downloads; setup copies the directory you name into third_party/phobius.
mkdir -p ~/licensed && cp ~/Downloads/phobius101_linux.tgz ~/licensed/ && tar -zxf ~/licensed/phobius101_linux.tgz -C ~/licensed
cd /Users/alexandre/Documents/work/dev/FunSuite-BGC-NP && conda activate funsuite-bgc-np
funsuite setup --tools phobius,interproscan --licensed-package phobius=$HOME/licensed --skip-snakemake-envs
funsuite setup --check-only --tools phobius,interproscan
# a tiny run with Phobius (4 proteins): 
funsuite interproscan <a folder with a small GenBank file> --applications Phobius --output-dir /tmp/ips --cpus 2

# EBC host (native route). On the Mac: rsync -a --exclude .DS_Store third_party/phobius/ "$EBC:$W/licensed/phobius/"
# On the host, no batch job running, in a shell that sourced the profile and activated funsuite-bgc-np, after sending the checkout again:
bash scripts/linux_host/check_host.sh $W | grep -i perl          # ok: /usr/bin/perl loads ... ; info: install the package perl
funsuite setup --tools phobius,interproscan --licensed-package phobius=$W/licensed/phobius --skip-snakemake-envs --log-dir $W/logs
funsuite setup --check-only --tools phobius,interproscan --log-dir $W/logs
```

### Noticed

- DeepTMHMM2 is not a licensed tool (free for academic use): T668's list is SignalP 6, DeepLoc 2.1 and Phobius, as the card says.
- `funsuite interproscan` prints "Step 1/5 complete - BGC Mining" at its end (existing behaviour, unchanged).
- Installing a Phobius copy changes the application list, so `interproscan_ingest` runs InterProScan again on trees it annotated before when they are run again (by design: the list is in the cache key); the running EBC batch's trees are not touched.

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
