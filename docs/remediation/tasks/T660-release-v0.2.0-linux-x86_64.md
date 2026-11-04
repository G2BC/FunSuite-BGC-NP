# T660 · Release v0.2.0 (linux-x86_64): the version set up and tested on the EBC workstation

**Status:** done (release-v0.2.0; the tag and the GitHub release follow the merge and a green CI on main)

**Feature:** the Linux pack of 2026-11-02 (T656, T658, T659, T664, T666)

## What the release is

- **Version:** 0.2.0 (`pyproject.toml`, `funsuite_bgc_np.__version__`).
- **Tag and release:** the tag `v0.2.0` on the merge commit of this branch, published on GitHub as "FunSuite-BGC-NP v0.2.0 (linux-x86_64)".
- **Assets:** `FunSuite-BGC-NP-v0.2.0-linux-x86_64.zip` (`git archive --prefix=FunSuite-BGC-NP-v0.2.0/` of the tag) and its `.sha256`. The naming is the one README.md states: the platform is the one machine the release was set up and tested on.
- **Machine record:** `scripts/starbase_batch/ENVIRONMENT-linux-x86_64.md`, written by the user on the EBC workstation with `run_batch.sh --environment` on 2026-11-04 at commit 8a49cc30. That is `main` after T666, and the record shows no uncommitted changes. This release adds only its version, the record and the CHANGELOG entry to that commit.
- **The machine:** Ubuntu 22.04.5 LTS, glibc 2.35, 2 Intel Xeon Gold 6126 (48 logical CPUs, AVX-512), 503 GiB, without root, with InterProScan's member tools run natively (T656).

## What the EBC host needed after #481
- **eggNOG:** the Fungi-only database is pinned by its content (T664, #482).
- **f-BGM:** `setuptools<81` (T666, #483).
- **TCDB:** copied from the Mac's installation (`docs/linux_host.md` §4.1; card T665).

## Commands (after the merge, on the host)

Before the full batch, update the host's checkout to the tag, so every run records v0.2.0 and its commit. On the Mac:

```bash
git -C ~/funsuite-ebc pull
rsync -a --exclude '/web/node_modules' ~/funsuite-ebc/ alexanderlenz@ebc-compute-16.ebc.uu.se:/mnt/sda/vogan_lab/alexander/FunSuite-BGC-NP/
```

Then on the host, `scripts/starbase_batch/README.md`, "On a Linux workstation".
