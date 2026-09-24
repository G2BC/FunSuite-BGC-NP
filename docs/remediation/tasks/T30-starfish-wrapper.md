# T30 · starfish wrapper (single-genome scope)

Phase 3 · effort L · depends on: T02,T04,T06,T17 · spec: C1.1, amended 2026-09-24 (single-genome scope, board decision 7)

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

FunSuite analyses **one genome per sample and has no comparison genomes**. starfish is comparative: it delimits a *Starship* by finding the same site empty in another genome. The integration therefore runs only the starfish steps that work on a single genome, and it says so in its outputs, tests and docs.

| Goal | What FunSuite reports | starfish step | Status |
|---|---|---|---|
| **Find** | Candidate captains: tyrosine-recombinase (YR) genes that metaeuk predicts and the starfish YR profile HMMs confirm, with coordinates, plus the `sketch` neighbourhood each belongs to | `annotate` → `consolidate` → `sketch` | in scope (T30 runs, T31 parses) |
| **Classify** | Captain family: the best hit among the 14 profiles of `YRsuperfams.p1-512.hmm`, reported by its profile name, or `null` | `hmmsearch` step of the upstream tutorial | in scope (T30 runs, T31 picks the best hit) |
| **Delimit** | Nothing. Boundaries are `null` with `boundary_method: "not_computed"` | `insert` → `flank` → `summarize` need at least one other genome | **out of scope, never approximated** |

Never run, expose or imitate: `insert`, `flank`, `summarize`, `extend`, `dereplicate`, `dereplicate-hood`, `sim`, `group`, `cargo`, the `*-viz` commands, `makeblastdb`, navis clustering (`mmseqs easy-cluster` on captains) or haplotype grouping. No option may add comparison genomes or a BLAST database. A `sketch` neighbourhood is **not** an element boundary. A candidate captain is **not** proof that an element exists: starfish calls a captain with no element "unaffiliated". Words to use: "candidate captain", "captain family", "neighbourhood". Never call these records "Starships" or "Starship elements".

## Task card

**T30 · starfish wrapper (single-genome scope)**: L · spec C1.1 (amended) · depends T02,T04,T06,T17

Files: `src/funsuite_bgc_np/starfish.py`, `workflow/scripts/adapters/starfish.py`, `workflow/envs/starfish.yaml`, `src/funsuite_bgc_np/setup_tools.py`, `src/funsuite_bgc_np/cli.py`, `src/funsuite_bgc_np/server/pipeline_runner.py`, `config/config.yaml`, `tests/test_starfish.py`, `README.md`, `docs/step_01_bgc_mining.md` (`workflow/containers/starfish.def` only if the image build needs a fix).

Do:

1. **Inputs (FunSuite-side formatting only).** Accept exactly one genome, the sample's genome directory as today. If it holds more than one assembly, fail with a precondition error ("FunSuite runs starfish on one genome"). Under `results/{sample}/starfish/input/`, write what the starfish Manual's *Formatting requirements* ask for:
   - `genomeID` is the sample name with every non-alphanumeric character removed (`GCF_000002655.1` → `GCF0000026551`). It must not contain the separator.
   - The separator is `_`. The Manual forbids `:`, `;` and `|`.
   - The assembly FASTA has headers `<genomeID>_<contig>`.
   - The GFF3 is built from the existing gene models (through `consolidation/genome_io.py`), with `mRNA` features named `Name=<genomeID>_<locus_tag>`.
   - Two-column control files `ome2assembly.txt` and `ome2gff.txt`.
   - `contig_map.tsv` and `gene_map.tsv`, so that T31 maps the IDs back.

   Never pass `--noCheck`: upstream's format checks must run. For a genome without gene models, run `annotate` without `-g`, skip `consolidate` and run `sketch` on annotate's `.filt.gff`. It is *unverified* whether `sketch`'s GFF check accepts metaeuk's GFF. Check that in the Linux run, and if it does not, fail with a precondition error asking for an annotated genome.
2. **Command chain.** Each command runs through `subprocess.run([...], check=True)` with the output directory as cwd, and its stdout and stderr are appended to the rule log. The command lines follow the upstream step-by-step tutorial (wiki commit `1bc06f1`), with `{ome}` = genomeID and `{db}` = `get_starfish_db_dir()`:
   ```
   starfish annotate -T {threads} -x {ome}_tyr -a input/ome2assembly.txt -g input/ome2gff.txt -p {db}/YRsuperfams.p1-512.hmm -P {db}/YRsuperfamRefs.faa -i tyr -o geneFinder/
   starfish consolidate -o ./ -g input/{ome}.gff3 -G geneFinder/{ome}_tyr.filt_intersect.gff
   # write input/ome2consolidatedGFF.txt: "{ome}<TAB><absolute path of {ome}_tyr.filt_intersect.consolidated.gff>"
   starfish sketch -m {sketch_merge_bp} -q geneFinder/{ome}_tyr.filt_intersect.ids -g input/ome2consolidatedGFF.txt -i s -x {ome} -o geneFinder/
   hmmsearch --noali --notextw -E 0.001 --max --cpu {threads} --tblout geneFinder/{ome}_tyr_vs_YRsuperfams.out {db}/YRsuperfams.p1-512.hmm geneFinder/{ome}_tyr.filt_intersect.fas
   ```
   - `annotate` writes `.filt_intersect.*` only when a GFF was given and it predicted new genes, and `.filt.*` otherwise (tutorial; `main/annotate:260-262,387-389`). Use whichever set exists, and fail loudly if neither does.
   - `sketch_merge_bp` defaults to `10000`, the tutorial value. Keep upstream's `--metaeukopts` and `--hmmsearchopts` defaults (`main/annotate:515,521`).
   - `hmmsearch` is the one inside the starfish env (the package pins `hmmer=3.3.2`).
   - The best family hit is chosen by the T31 parser, not here.
   - Zero YR genes is a valid result ("0 candidate captains"), not an error. How `sketch` behaves with an empty `-q` is *unverified*: check it on Linux, and skip `sketch` and `hmmsearch` if it fails on empty input.
3. **Run manifest** `results/{sample}/starfish/funsuite_starfish_run.json`, written last and only after every command exits 0. It records:
   - `scope: "single-genome"` and `element_finder: "not run: starfish delimits elements from empty insertion sites in other genomes; FunSuite has one genome"`;
   - the genomeID and the map files;
   - the exact argv of every command;
   - the starfish, metaeuk and hmmer versions. The source for the starfish version is *unverified*: the env's `conda-meta/starfish-*.json` is a candidate, so confirm it on Linux.

   `StarfishTool.is_complete` is true only when this manifest exists.
4. **Scope guard in code.** No function, CLI flag, config key or web option may run or accept the commands in the "Never run" list, extra genomes or a BLAST database. `STARFISH_NOT_WRAPPED_MESSAGE`, the disabled `run_starfish` and the T17 docstrings are replaced by the real wrapper and a module docstring that states the scope, marked **unverified pending a Linux run** until step 7 of Verify is done.
5. **Pre-flight** (`setup_tools.py`):
   - `REQUIRED_BINARIES["starfish"] = ("starfish", "metaeuk", "hmmsearch", "bedtools")`, which is what `annotate` itself checks for (`main/annotate:85`).
   - Drop `cnef`: only `flank` uses it (`main/flank:79`). Drop `blastn` from the optional binaries: only `insert` and `extend` use it.
   - The required assets are `YRsuperfams.p1-512.hmm` and `YRsuperfamRefs.faa`. The accessory HMMs stay bundled and unused.
   - Drop the `pyhmmer`/`pandas`/`numpy` package checks, which belonged to the deleted engine.
   - `bootstrap_starfish` stops building CNEFinder.
6. **Wiring.** CLAUDE.md requires the CLI, Snakemake and the web runner together:
   - `funsuite starfish <genome> --output-dir --threads --sketch-merge-bp`, and the same options on `funsuite mine`.
   - Delete the legacy `--evalue/--window-size/--min-dr/--max-dr` and `--starfish-*` flags.
   - The adapter builds that command line.
   - `pipeline_runner.py` passes the same options. Unlocking the web launcher is T78.
   - `config/config.yaml` `starfish:` gets `sketch_merge_bp: 10000` plus the scheduling keys.
   - `workflow/envs/starfish.yaml` loses `pyhmmer`/`pandas`/`numpy`/`blast`, and never gains `starfish`: it is linux-64 only and python 3.8, and bioconda's `starfish` is an unrelated tool.
7. **Docs.** Update README § Starfish, `docs/step_01_bgc_mining.md` (tool table, pre-flight table, run commands) and the `config/config.yaml` comments to the implemented behaviour. Keep the single-genome scope table.

Tests (`tests/test_starfish.py`, unit tier, `subprocess.run` mocked, no binaries needed):

- The argv of `annotate`, `consolidate`, `sketch` and `hmmsearch` equals the documented lines above, in that order, each with `check=True`.
- **Scope guard:** over a full mocked run, no argv contains any command of the "Never run" list. `funsuite starfish -h` and `funsuite mine -h` expose no flag for extra genomes, a BLAST database or element-finder parameters. A genome directory with two assemblies is refused.
- Input builder: `GCF_000002655.1` gives a separator-free genomeID. Every FASTA header and GFF `Name=` carries the `<genomeID>_` prefix, and the ID maps round-trip.
- `.filt_intersect.*` and `.filt.*` are selected correctly, and when neither exists the run fails loudly.
- Pre-flight: a missing `starfish`, `metaeuk`, `hmmsearch` or `bedtools` sets `ready=False` and names the binary. A missing `cnef` or `blastn` does not change readiness.
- A failing subcommand (`CalledProcessError`) propagates with the log path. No manifest is written, and `is_complete` is false.
- The manifest records `scope: "single-genome"`, the `element_finder` reason and every argv.
- Delete the T17 "disabled" tests that no longer apply. Keep `test_heuristic_engine_removed`.
- One `@pytest.mark.integration` test runs the real chain on a small genome when `starfish` is on `PATH`, and skips naming what is missing.

Verify:

```bash
python -m pytest tests/test_starfish.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests            # compare against the HEAD baseline
funsuite setup --check-only              # macOS: starfish NOT ready, naming starfish/metaeuk/bedtools; cnef no longer listed
uvx snakefmt==2.0.3 --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
# Live, Linux x86-64 only (record as UNVERIFIED until done):
conda create -y -n starfish -c egluckthaler -c conda-forge -c bioconda python=3.8 starfish=1.1.0
PATH="$(conda info --base)/envs/starfish/bin:$PATH" funsuite starfish data/genomes/GCF_000002655.1 --output-dir results --threads 8
jq '.scope, .element_finder' results/GCF_000002655.1/starfish/funsuite_starfish_run.json
```

Done when: every candidate captain, family hit and neighbourhood FunSuite can report traces to a real `annotate`/`consolidate`/`sketch`/`hmmsearch` execution recorded in the manifest, and no code path can run or imitate the Element Finder or Region Finder.

Commit: `feat(starfish): wrap the single-genome starfish Gene Finder chain via subprocess`

## Upstream facts this card relies on

These were verified on 2026-09-24 against clone `37a05449` of https://github.com/egluckthaler/starfish and wiki commit `1bc06f1` of https://github.com/egluckthaler/starfish.wiki.git.

1. **Element boundaries need another genome.** The Manual defines an *empty/insertion site* as "a site that is missing an element in one genome but contains an element in at least 1 other genome". All three boundary types come from comparisons: `flank` and `insert` align an element's flanks against an empty site, and `extend` aligns a known element downstream of an unaffiliated captain. `insert` skips the captain's own genome when it picks where to look for empty sites (`main/insert:1455-1458`, "Search sequence in other genomes", `:201`). With one genome no search runs, and the command stops with `die` at `main/insert:210` ("found 0 … captains with candidate insertion sites"), so it exits non-zero.
2. **Downstream of `insert`.** `flank` takes `insert.bed` and needs `cnef` (`main/flank:79`). `summarize` keeps only candidates with boundary features and drops unaffiliated captains (Manual § summarize). `extend` needs elements from `summarize` and a captain group file. `dereplicate`, `sim`, `group` and `cargo` compare elements or regions across genomes.
3. **Per-genome steps.**
   - `annotate` runs metaeuk, then hmmsearch, then bedtools (`main/annotate:85`) and writes `.filt_intersect.{gff,fas,ids}` or `.filt.{gff,fas,ids}`.
   - `consolidate` writes `<newGff>.consolidated.gff` (`main/consolidate:120`).
   - `sketch` needs no external binary. It merges query genes within `-m` bp into neighbourhoods (Manual: "a group of 1 or more genes located within some arbitrary distance of each other") and writes `<prefix>.bed` and `<prefix>.mat` (`main/sketch:249,201`). Its BED layout is in the Manual § BED file format (8 columns; column 7 is the neighbourhood ID).
4. **Family classification is per captain.** The Manual says: "Membership to a family is determined based on similarity to HMM profiles of YR reference sequences: YRsuperfams.p1-512.hmm". The tutorial runs the `hmmsearch` above and keeps the best hit per sequence (`sort -k3,3g | awk '!x[$1]++'` on columns 1, 3 and 5 of the table).

   The HMM holds 14 profiles: `phoenixFam`, `hephaestusFam`, `tardisFam`, `serenityFam`, `prometheusFam`, `enterpriseFam`, `galacticaFam`, `moyaFam`, `arwingFam`, `voyagerFam`, `family11`, `clade1`, `clade2`, `clade3`. Report the profile name verbatim, and do not map the clades to families.

   Naves come from clustering captains across a dataset (`mmseqs easy-cluster`), and haplotypes from comparing element sequences. Within one genome, clustering would only group paralogs and would not give navis names comparable with anyone else's, so both are out of scope.
5. **Formatting.** Every FASTA header and GFF gene name is `<genomeID><separator><id>`. The genomeID must not contain the separator. `:`, `;` and `|` are forbidden as separators (Manual § Formatting requirements).
6. **Packaging.** `egluckthaler::starfish` 1.1.0 is linux-64 and py3.8, and pins `metaeuk=6.a5d39d9`, `hmmer=3.3.2` and `bedtools=2.30.0` (`meta.yaml`). The Apptainer recipe (`workflow/containers/starfish.def`, from T06) installs the whole package.

## Original specification (audit C1.1, superseded where it conflicts with the scope above)

**C1.1 starfish — effort L.** Install via the upstream Apptainer recipe (`third_party/starfish/apptainer/starfish.def:22-24`: `conda install -c egluckthaler starfish`) or a linux-only env; do **not** add `starfish` to `workflow/envs/starfish.yaml` (linux-64 only, python 3.8 vs `requires-python>=3.10`; bioconda `starfish` is an unrelated spacetx tool). `cnef` ships in the package (`meta.yaml:12-13`), no source build. Wrapper: `StarfishTool`/`StarfishAdapter` become thin shells running `starfish annotate → consolidate → sketch → insert → flank → summarize` with `check=True`, building the assembly/GFF manifests each command expects; single-genome runs raise an explicit FunSuite-side precondition error (upstream `insert` exits 0 with zero boundaries). Parse `<prefix>.elements.fna/.feat/.bed` (`main/summarize:221,225,236`), `<prefix>.insert.bed/.stats` (`main/insert:300-301`), `<prefix>.flank.bed/.flank.singleDR.stats` (`main/flank:191,196`), annotate's `.hmmout`, `.hmmout.ids`, `.filt.fas/.gff`, `.filt_intersect.*`. Delete `predict_starships` (:910), `detect_flanking_repeats` (:789), `classify_biosynthetic_cargo` (:857), `BIOSYNTHETIC_KEYWORDS` (:67-93), `export_starship_clusters` (:1039), the `Starship*` dataclasses (:153-247) and the tests pinning them (`test_starfish.py:110,135,286-289,409-418,448-501`); rewrite `parsers/starfish.py:19-25,73-74` to real filenames. Cite Gluck-Thaler & Vogan 2024, NAR 52(10):5496-5513, DOI 10.1093/nar/gkae327 (Crossref-verified), AGPL-3.0. **Unverified:** exact `.elements.feat` column layout (pin against a real run before writing the parser); flag parity between clone 37a05449 and the published 1.1.0 artefact; whether the Apptainer image builds today.

**Amendments (2026-09-24).**

- The chain stops at `sketch`, plus the family `hmmsearch`. `insert`, `flank` and `summarize`, their outputs and `cnef` are out of scope (decision 7).
- "Single-genome runs raise a precondition error" is reversed: a single genome is the only mode.
- Correction: with one genome, `insert` does not exit 0. It `die`s at `main/insert:210` because no other genome is searched (`:1455-1458`). Exit 0 with no boundaries (`:306`) only happens after real searches against other genomes.
- The parse list shrinks to the Gene Finder outputs and the family table (T31).
- The deletion list was carried out in T17.
- Still unverified: flag parity between clone `37a05449` and the published 1.1.0 package, and whether the Apptainer image builds today.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
