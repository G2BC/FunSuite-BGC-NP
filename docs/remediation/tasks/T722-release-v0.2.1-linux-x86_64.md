# T722 · Release v0.2.1 (linux-x86_64): v0.2.0 with the export fix T721

**Status:** done (release-v0.2.1 into the maintenance branch `release-0.2.x`; the tag and the GitHub release follow the merge and a green CI)

**Feature:** the curated Starbase batch on the EBC workstation (v0.2.0, ended 2026-11-06)

## Why a patch release

The batch of v0.2.0 completed 362 of the 368 curated Starships. Four failed in InterProScan (`Buffer underflow` in the CATH step's `splitFasta`, most likely a race between the members that split
the same FASTA in one Nextflow session) and were run again with v0.2.0; this release does not touch them. Two, SSB002279.1 and SSB001884.1, finished every step but `funsuite export` refused their merged dataset
(T721). `main` already holds the fix, but also everything merged after v0.2.0, the virulence and resistance submodule among it (new default annotators and new setup assets): run from
`main`, those two Starships would differ from the other 366, and EBC's setup would need new assets. v0.2.1 is v0.2.0 plus T721's commit only (cherry-picked, `-x`), so the two run with the
pipeline of the rest.

## What the release is

- **Version:** 0.2.1 (`pyproject.toml`, `funsuite_bgc_np.__version__`).
- **Branch:** `release-0.2.x`, a maintenance branch made at the tag `v0.2.0` (b2695045); this card's branch `release-v0.2.1` is merged into it, never into `main`.
- **Tag and release:** the tag `v0.2.1` on that merge commit, published on GitHub as "FunSuite-BGC-NP v0.2.1 (linux-x86_64)".
- **Assets:** `FunSuite-BGC-NP-v0.2.1-linux-x86_64.zip` (`git archive --prefix=FunSuite-BGC-NP-v0.2.1/` of the tag) and its `.sha256`.
- **Machine record:** `scripts/starbase_batch/ENVIRONMENT-linux-x86_64.md`, the record of v0.2.0 (the same machine; nothing was installed or set up again for this release).
- **`main`:** gets the `[0.2.1]` entry of `CHANGELOG.md` and the README line in a separate pull request after the tag; its version stays the next minor release's.

## Commands (after the tag, on the Mac and the host)

Update the host's checkout to the tag, as for v0.2.0 (`~/funsuite-ebc` is the Mac's clone that is copied to the host):

```bash
git -C ~/funsuite-ebc fetch --tags origin
git -C ~/funsuite-ebc checkout v0.2.1
rsync -a --exclude '/web/node_modules' ~/funsuite-ebc/ alexanderlenz@ebc-compute-16.ebc.uu.se:/mnt/sda/vogan_lab/alexander/FunSuite-BGC-NP/
```

Then on the host, run the two Starships again through the batch, which records them as completed and collects their tables:

```bash
W=/mnt/sda/vogan_lab/alexander
cd $W/FunSuite-BGC-NP
export STARBASE_EXPORT=$W/starbase-0.4.0-pre-genbank
nohup scripts/starbase_batch/run_batch.sh --workers 2 --cpus 4 --retry-failed --only SSB002279.1 SSB001884.1 --batch-dir $W/funsuite-batch/starbase-curated > $W/funsuite-batch/batch-retry2.out 2>&1 &
```
