# T458 · A pinned NCBI taxdump installed by `funsuite setup`, with a lineage reader

**Status:** done (t458-pinned-ncbi-taxdump, this commit; pytest `-m "not integration"` 5790 passed, 0 failed, ruff 0; the real archive downloaded, built into an index in a scratch directory through `bootstrap_taxdump` and `funsuite setup --check-only --tools taxdump`, and the index cross-checked against an independent naive reader of the raw dump; `funsuite setup --tools taxdump` itself was not run, so the main checkout's `third_party/taxdump` does not exist yet)

**Feature:** BGC Annotate (shared data asset; prerequisite of T437 and T444)

Python · effort M · development plan 2026-10-27 §7 (Q4 the bullet "Lineages come from a pinned NCBI taxdump ...", measurement M12,
"New cards") · prerequisite of T437 (taxon relation of every reference hit) and T444 (self and conspecific MIBiG matches), neither
built here

## Why this card exists

- Q4 (T437/T444) ranks every reference hit by the taxon relation between the query genome and the reference's organism
  (`R0_own_record` ... `R5_other`: same taxid, same species, same genus, same family or order). A relation needs a lineage, and
  M12 found that the codebase has none: there is no taxonomy asset, so nothing can say that *Penicillium rubens* and
  *Penicillium chrysogenum* share a genus or that an *Aspergillus fumigatus* strain is conspecific with Af293.
- The lineage must be pinned, never fetched at run time (`AGENTS.md`, Mandatory Rule): one dated NCBI archive, checked by size
  and sha256, installed by `funsuite setup`, and verified (never downloaded) by a run.
- MITE and FunBGCs carry no taxid and are resolved by name, so the reader also maps a name to a taxid through `names.dmp`'s name
  classes; a merged taxid (Swiss-Prot and MIBiG records outlive NCBI merges) must resolve and a deleted one must be reported.

## Task

1. **A setup tool `taxdump`** (`SetupStep`, bootstrap, `check_tool_health`, the asset root `FUNSUITE_TAXDUMP_DIR`, default
   `third_party/taxdump` through `tool_assets.default_asset_root`, strict when set, like every asset root). Its variable has a
   row in `README.md` and `CLAUDE.md` (a test enforces both) and the licence inventory
   (`docs/third_party_licenses.md`) cites NCBI's own statement on the terms of use of its data.
2. **One dated archive from NCBI's taxdump archive** (`https://ftp.ncbi.nlm.nih.gov/pub/taxonomy/taxdump_archive/`), the newest
   monthly one, pinned by size and sha256 (NCBI publishes an md5 only for the rolling `taxdump.tar.gz`, none for the archive);
   only the files a reader needs are kept; the manifest is written last; the archive is deleted once built. The refresh procedure
   (how to move the pin) is documented.
3. **A pure reader module** `src/funsuite_bgc_np/taxonomy.py`: taxid to lineage (rank, scientific name); the species, genus,
   family and order of a taxid; name to taxid through the name classes of `names.dmp`; merged taxids resolved and deleted ones
   reported. Fast enough to load once per run: measured on the real dump, with a compact index built at setup time, recorded in
   the manifest and checked by the health check, if parsing the dump per run is not.
4. **Unit tests on a tiny synthetic dmp fixture** (unit tier, no network).
5. **Nothing reads the reader yet and no step requires the tool until T437**: `required_tools_for_step` stays unchanged. Setup
   installs it with the other assets.

## Verify

```bash
funsuite setup --tools taxdump          # downloads one 76 MB archive, builds the index (the only network use)
funsuite setup --check-only --tools taxdump   # the taxdump line must read ready
python -m pytest tests/test_taxonomy.py tests/test_tools.py tests/test_setup.py -q
ruff check src workflow tests
python -c "from funsuite_bgc_np.taxonomy import Taxonomy; t = Taxonomy.open_installed(); l = t.lineage(330879); print(l.taxon.name, l.species.name, l.genus.name, l.family.name, l.order.name)"
```

## Outcome

### What was built

- `src/funsuite_bgc_np/taxdump_db.py` (setup): the pin, `bootstrap_taxdump`, `build_installation`, `check_taxdump_health`. `SetupStep("taxdump")`
  (no env, no helper, no `requires`), `KNOWN_TOOLS`, the `check_tool_health` and `bootstrap_tool` branches in `setup_tools.py`, the asset
  root `FUNSUITE_TAXDUMP_DIR` (`third_party/taxdump`, strict when set: `tool_assets.tool_asset_root("taxdump")`).
- `src/funsuite_bgc_np/taxonomy.py` (reader and index format, standard library only): `Taxonomy.open_installed()`, `lineage(taxid)`
  (`Lineage`: nodes root first, `.species .genus .family .order .at_rank()`, `.status` `current|merged|deleted|unknown`), `resolve`, `node`,
  `find(name, classes=...)` (`NameLookup`: matches best class first, `.status` `unique|ambiguous|not_found`), `provenance()` (the archive's name,
  sha256 and snapshot date recorded in the index), and `build_index`.
- Docs: README (setup bullet with the refresh procedure, asset table row, pre-flight row), CLAUDE.md (asset-root row), `tool_assets.py`
  docstring, `docs/third_party_licenses.md` (NCBI's *Molecular Data Usage* statement, quoted, read 2026-10-28).
- Tests: `tests/test_taxonomy.py` (86 unit tests on a synthetic dump, 1 integration test on the real index), the `ASSET_ROOTS` row of
  `tests/test_tools.py`. 18 mutants of the reader and the setup module were each killed by a test (the build order, the exclusion of
  `authority` / `type material`, nearest-rank, case folding, merged and deleted status, root detection, every build refusal, the sha256
  and size checks of the pre-flight and bootstrap, the manifest written last).
- **No step requires the tool**: `required_tools_for_step` and `required_tools_for_consolidation` are unchanged (a test pins it). A user's
  `funsuite setup --check-only` without `--tools` reports `taxdump` not ready until their next `funsuite setup` (76 MB, about 25 s).
  No CLI command, Snakemake rule or web option was added: nothing reads the taxonomy before T437.

### The archive

`https://ftp.ncbi.nlm.nih.gov/pub/taxonomy/taxdump_archive/` (listing read 2026-10-28) holds two families of monthly zips from the
first of each month: `taxdmp_<YYYY-MM-DD>.zip` (the classic dump: `nodes.dmp names.dmp merged.dmp delnodes.dmp division.dmp gencode.dmp
citations.dmp images.dmp gc.prt readme.txt`, 76 MB) and `new_taxdump_<date>.zip` (the "new" dump with ranked lineages, 155 MB). The
newest of each is `2026-10-01`. The pin is **`taxdmp_2026-10-01.zip`**, 79,650,311 bytes, sha256
`d744af371c0b9fc7269d80b49546b6ac4c9ddc52a2fd97bcbfd02783edb5c9eb` (md5 `4e3ae75fd0bea9743c554a40efe592d8`, recorded for the record only):
`nodes.dmp` already gives every lineage, so the smaller classic dump is enough. **NCBI publishes no checksum for an archive file**
(`taxdmp_2026-10-01.zip.md5` answers 404); the `.md5` files in `/pub/taxonomy/` belong to the rolling `taxdump.tar.gz` / `taxdmp.zip`, which
change daily and cannot pin anything. The pin is therefore size and sha256 measured on 2026-10-28.

Files kept: `nodes.dmp`, `names.dmp`, `merged.dmp`, `delnodes.dmp` (the other six are not read: `division`, `gencode`, `citations`,
`images`, `gc.prt`, `readme`). Not even those are installed: they are streamed out of the zip (nothing is extracted, so no member name
is ever written as a path) into a SQLite index, and the archive is deleted when the build ends. `manifest.json` (written last) records
the pin, the size, sha256 and line count of every member read, the counts, the name classes indexed and left out, and the index's own
size and sha256.

### What the real dump holds (verified)

- `nodes.dmp` 3,016,750 taxa, 48 ranks (`species` 2,489,973; `no rank` 266,029; `genus` 133,470; `strain` 49,242; ...), root taxid 1 its own
  parent, no orphan, no cycle, deepest lineage 42 nodes. `merged.dmp` 101,411 (no chain: no target is itself merged, none is deleted, none
  is a node); `delnodes.dmp` 777,620 (none is a node). `names.dmp` 5,212,592 lines.
- Name classes in the pinned dump (11): `scientific name` 3,016,750 (one per taxon), `authority` 1,149,172, `synonym` 415,792, `type material`
  411,104, `includes` 102,768, `equivalent name` 67,496, `genbank common name` 32,488, `common name` 13,850, `acronym` 2,267, `in-part` 672,
  `blast name` 233. **`anamorph`, `teleomorph`, `genbank synonym` and `genbank anamorph` do not occur** (0 lines): NCBI records the other state of
  a fungus as a plain `synonym` (*Neosartorya fumigata* is a synonym of *Aspergillus fumigatus*, taxid 746128; *Gibberella zeae PH-1* of
  *Fusarium graminearum PH-1*, 229533; *Emericella nidulans FGSC A4* of 227321) or an `equivalent name` (*Botryotinia fuckeliana B05.10* of
  332648; *Aspergillus terreus FGSC A1156* of 341663). Indexed: every class but `authority` (the scientific name with its author, 1.1 million
  lines) and `type material` (culture-collection labels), which name no taxon; 3,652,254 names after 62 duplicate keys. `find` matches by
  default the classes that name the taxon (`scientific name`, `equivalent name`, `synonym`, and `includes`, plus the four fungal / GenBank
  classes should a later pin carry them); the rest only by `classes=`. 2,858 name keys name more than one taxon over all indexed classes (`polypaecilum` is a synonym of the genus *Aspergillus* and of a
  subgenus; `Bacteria` is the scientific name of the domain and a synonym of a genus): `find` lists them all, scientific names first, and picks none.

### Measurements (Apple silicon, this host)

| | |
| --- | --- |
| Reading the dump per run (nodes + scientific names into dicts, nothing else) | about 2 s and 1.4 GB per process; names for lookup would add more |
| Build at setup (download 7 s + parse + sort, `bootstrap_taxdump`) | 24.4 s, peak 185 MB resident, about 700 MB of temporary disk |
| Installed | `taxonomy.sqlite` 308,310,016 bytes (against 560 MB for the four files) and `manifest.json` 3 KB |
| `Taxonomy.open_installed()` | 0.5 ms |
| `lineage()` of a random taxid, cold | about 10 µs; cached 0.15 µs |
| `find()` of an existing name, cold | about 98 µs |
| Pre-flight (`check_taxdump_health`) | milliseconds: sizes and the index's `meta` table; the index's sha256 is compared by `bootstrap_taxdump` only (0.1 s to re-verify an installation) |

Cross-check of the index against the raw dump read by an independent naive script: all 3,016,750 nodes (parent, rank, scientific name) equal,
200,000 random name keys give the same taxa and classes, 20,000 merged and 20,000 deleted taxids resolve as `merged.dmp` / `delnodes.dmp` say.

### Lookups on the real index (for T437, T441, T444)

| taxid | taxon | species | genus | family | order |
| --- | --- | --- | --- | --- | --- |
| 330879 | *Aspergillus fumigatus* Af293 (strain) | *A. fumigatus* 746128 | *Aspergillus* 5052 | Aspergillaceae 1131492 | Eurotiales 5042 |
| 227321 | *A. nidulans* FGSC A4 (strain) | *A. nidulans* 162425 | 5052 | 1131492 | 5042 |
| 341663 | *A. terreus* NIH2624 (strain) | *A. terreus* 33178 | 5052 | 1131492 | 5042 |
| 1108849 | *Penicillium rubens* (**species**) | itself | *Penicillium* 5073 | 1131492 | 5042 |
| 5076 | *Penicillium chrysogenum* (species) | itself | 5073 | 1131492 | 5042 |
| 229533 | *Fusarium graminearum* PH-1 (strain) | *F. graminearum* 5518 | *Fusarium* 5506 | Nectriaceae 110618 | Hypocreales 5125 |
| 332648 | *Botrytis cinerea* B05.10 (strain) | *B. cinerea* 40559 | *Botrytis* 33196 | Sclerotiniaceae 28983 | Helotiales 5178 |

- Relation to Af293 (T437's tiers, by lineage only): *A. nidulans* and *A. terreus* are **same genus** (R3), *P. rubens* and *P. chrysogenum* **same
  family and order** (R4: *Penicillium* is not *Aspergillus*), *F. graminearum* (Sordariomycetes) and *B. cinerea* (Leotiomycetes) **other** (R5;
  Af293 is Eurotiomycetes). The held-out set of Q8 therefore spans R3 to R5 only: no conspecific genome.
- *P. rubens* (1108849) and *P. chrysogenum* (5076) are two **sibling species of one genus** (*Penicillium* 5073): R3 against each other. NCBI's
  `names.dmp` links them by no name class: `find("Penicillium chrysogenum")` gives 5076 only, `find("Penicillium rubens")` 1108849 only (*P. notatum*
  is a synonym of 5076). The revision that moved the Wisconsin 54-1255 strain from *P. chrysogenum* to *P. rubens* therefore has to come
  from T437's reviewed `taxon_synonyms.tsv`, as the plan says; NCBI's taxonomy cannot say it.
- **Plan §7 Q8's table lists 1108849 for the *P. rubens* Wisconsin 54-1255 genome. 1108849 is the species taxon; the strain is 500485**
  (*Penicillium rubens* Wisconsin 54-1255, rank strain, species 1108849). The other four rows of the table are strain-level taxids. A relation
  computed from either taxid gives the same species, genus, family and order, but `R1_same_strain` (same taxid) would differ.
- Merged and deleted: taxid 12 resolves to 74109 (*Photobacterium profundum*, `status` `merged`), 3897929 is `deleted`, 999999999 is `unknown`.

### The refresh procedure (how to move the pin)

In the module docstring of `taxdump_db.py` and in the README setup bullet: pick the newest `taxdmp_<date>.zip` in the archive listing; download
it; take `shasum -a 256` and the size (`md5 -q` for the record); `unzip -l` must list the four members; change `SNAPSHOT_DATE`, `ARCHIVE`
(name, URL, size, sha256) and `ARCHIVE_MD5` in `taxdump_db.py`; run `funsuite setup --tools taxdump` (the pre-flight refuses an installation of
another archive and names the command; the manifest is removed before the index is replaced and written last). A test keeps the date, the file
name and the URL consistent. A reader that cites a lineage records `Taxonomy.provenance()["source_sha256"]`, so a report names the archive that drew it.
A later dump whose `merged.dmp` has a chain stops the build ("merged into a taxid that is not a taxon") instead of being guessed at.

### Not verified / left

- `funsuite setup --tools taxdump` was not run (the main checkout's `third_party/` was not touched); the same code ran through
  `bootstrap_taxdump` with `FUNSUITE_TAXDUMP_DIR` in the scratch directory and through `funsuite setup --check-only --tools taxdump`.
- The installed index is 308 MB (about half the 560 MB of text it replaces); a much smaller one would have to drop the name index of the
  3.0 million scientific names, which T437 needs to resolve the organisms of MITE and FunBGCs.
- `names()` of a taxid (all synonyms of a taxon) is not offered: the name table is keyed by name and T437 resolves names, never lists them.
- NCBI's `unique name` variants (`Polypaecilum <Aspergillus>`) are not matched.
- No new card was needed (T464 stays unused).

Commit: `feat(taxonomy): a pinned NCBI taxdump installed by setup, with a lineage reader (T458)`
