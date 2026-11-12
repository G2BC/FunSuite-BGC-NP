# Third-party licences and FunSuite's own licence (T65)

Analysis of 2026-09-29 on the tree of branch `t65-licensing` (base `d79db8e`), for board
decision 9: "MIT if possible". It found MIT blocked, and the user decided (2026-09-29, board
decision 13) on **AGPL-3.0-or-later for the whole package**; T65 stage 2 applied it (`LICENSE`,
`NOTICE`, `pyproject.toml`, the upstream notices of B1-B3 and the source offer of `funsuite
view`). It is the project's reading of the licences, **not legal advice**.
Every licence below was read from the upstream LICENSE/COPYING file at the pinned version, from
the package metadata of the installed environment (`conda-meta/*.json`, `*.dist-info/METADATA`)
or from the upstream's published terms, on the date above; the source is named in each row.
Stage 2 re-read the ones it relies on (see section 6).

## 1. Conclusion: AGPL-3.0-or-later, applied by T65

The package is licensed **AGPL-3.0-or-later** (SPDX; `pyproject.toml` `license` +
`license-files = ["LICENSE", "NOTICE"]`; `LICENSE` is the unmodified text from
gnu.org/licenses/agpl-3.0.txt, sha256 `0d96a4ff...bcb0`; holder line "Copyright (C) 2026
FunSuite-BGC-NP contributors" in `NOTICE`). The user chose it on 2026-09-29 (board decision 13).
MIT (decision 9) was blocked: decision 9 allows it only when no copyleft file stays shipped and no
copyleft code is imported into FunSuite's own process, and three files FunSuite wrote contain
copyleft upstream code while one pre-flight imports a copyleft module in-process. Running AGPL/GPL
tools as separate programs, installing them at setup and calling web services do **not** block
anything (the usual reading of the FSF's aggregate / separate-program guidance). Under
AGPL-3.0-or-later the four items below stay where they are; they are now the list of files
derived from copyleft upstream code, each with its upstream notice in place (B1-B3) or nothing
to add (B4):

| # | File (tracked, shipped in the sdist; the first two also in the wheel) | What it contains | Upstream licence | Why it blocked MIT |
| --- | --- | --- | --- | --- |
| B1 | `src/funsuite_bgc_np/mibig_blast.py` | antiSMASH 8.0.4's KnownClusterBlast scoring "ported line by line" (its module docstring, which cites the upstream line ranges): `_load_cluster_data`, `parse_subject`, `remove_duplicate_hits`, `parse_all_clusters`, `parse_clusterblast_dict`, `calculate_synteny_score`, `score_clusterblast_output` and `Score.score` of `antismash/modules/clusterblast/core.py` and `data_structures.py`. `calculate_synteny_score` is the upstream function body verbatim. | AGPL-3.0-or-later (`core.py` header "License: GNU Affero General Public License v3 or later"; `LICENSE.txt` at tag `8-0-4`, commit `8ce7163`) | a derivative of AGPL code inside FunSuite's own module, imported in-process by the `mibig_blast` CLI, BGC Mining consolidation and the web runner |
| B2 | `src/funsuite_bgc_np/cassis.py`, `classify_smips_anchor` (and `SMIPS_PKS_DOMAINS` / `SMIPS_NRPS_DOMAINS`, which only it uses) | a Perl-to-Python transliteration of the anchor-type decision chain of `smips.pl` lines 544-712 (clone `cfbd7fc`); only the tests call it (it cross-checks the SMIPS fixtures) | GPL-3.0-or-later (`smips.pl` header "either version 3 of the License, or (at your option) any later version"; `COPYING` in the clone) | a derivative of GPL code shipped in FunSuite's package |
| B3 | `workflow/containers/starfish.def` | "Adapted from the upstream recipe" `apptainer/starfish.def` of the starfish clone: the `%post` of upstream's recipe (the `egluckthaler::starfish` 1.1.0 conda package) is replaced since T583 by the host toolkit's spec (the package's recipe replayed on commit `37a0544` with the latest MetaEuk, HMMER and bedtools); the label, base image and notice are adapted | AGPL-3.0-or-later (`LICENSE` of clone `37a0544`; README: "GNU Affero General Public License version 3.0 or greater") | an adapted copy of an AGPL file shipped in the sdist (a build recipe: whether it is copyrightable at all is doubtful, but its own header says it is adapted) |
| B4 | `src/funsuite_bgc_np/mining.py`, `check_nrpys_import` | `import nrpys` in the running interpreter when FunSuite itself runs inside `funsuite-antismash` (the env installs the funsuite package); from any other interpreter the same probe already runs as a subprocess | nrpys 0.1.1: AGPL-3.0-or-later (conda and PyPI metadata in `funsuite-antismash`) | a copyleft module imported in-process (only to test that it imports) |

**Notices (T65 stage 2).** AGPL-3.0 sections 4-5 and GPL-3.0 sections 4-5 ask a modified copy to
keep the upstream notices and to say that it was modified, with a date. `mibig_blast.py`
(antiSMASH: "License: GNU Affero General Public License v3 or later", copyright the antiSMASH
development team per its `setup.py`, the two upstream files carry no copyright line),
`classify_smips_anchor` with its two domain sets in `cassis.py` (`smips.pl`: "Copyright (C) 2015
Leibniz Institute for Natural Product Research and Infection Biology -- Hans-Knoell-Institute
(HKI)", GPL-3.0-or-later) and `starfish.def` (author Emile Gluck-Thaler, AGPL-3.0-or-later) each
start with a header naming the upstream work, its commit, holder and licence, and stating that
FunSuite modified it in 2026. The smips.pl part stays under GPL-3.0-or-later: the second
paragraph of AGPL-3.0 section 13 lets a covered work be combined with a GPL-3.0 work, and the GPL
work "will remain governed by version 3 of the GNU General Public License".

**The options that were put to the user** (2026-09-29): A, AGPL-3.0-or-later for the whole
package, compatible with B1-B4 as they are (chosen); B, MIT after moving B1-B4 out of FunSuite's
own files (an antiSMASH driver in a separate process, delete B2 and its three tests, rewrite B3,
run the nrpys probe always as a subprocess); C, MIT for the package with B1-B3 kept as AGPL/GPL
files, which is AGPL in practice while B1 is imported.

**Network use, AGPL-3.0 section 13.** "If you modify the Program, your modified version must
prominently offer all users interacting with it remotely through a computer network (if your
version supports such interaction) an opportunity to receive the Corresponding Source of your
version by providing access to the Corresponding Source from a network server at no charge".
`funsuite view` is such a service whenever it is reached over a network (`--host 0.0.0.0`; on the
default `127.0.0.1` the only user is the person running it). The obligation is on whoever
modifies the program, and anyone may, so the app carries the offer: the web footer links "Source
code", `GET /api/health` reports `source_url`, `version`, `commit` and `license`, and the banner
prints the address. It defaults to the project repository (`[project.urls]` in `pyproject.toml`;
a test pins the two together) and `funsuite view --source-url` replaces it, which a modified
version must do (the repository is the source of the unmodified version only).

**Done in T65 stage 1, whatever the licence** (each removal is safe on its own):

- The starfish `db/` files (7 AGPL-3.0 files: `YRsuperfams.p1-512.hmm`, `YRsuperfamRefs.faa` and
  the unused `duf3723`, `fre`, `myb`, `nlr`, `plp` profiles) and their README are no longer shipped.
  `funsuite setup` already cloned starfish; `bootstrap_starfish` now copies the two assets the chain
  reads from that clone into `~/.funsuite/starfish/db` (or `FUNSUITE_STARFISH_DIR`) and refuses any
  copy whose sha256 differs from clone `37a0544` (`STARFISH_ASSET_SHA256`). A failed clone fails the
  step (it used to be only a warning, because the bundle covered it).
- `cassis/smips_domains.json` (the `%iprs` table of `smips.pl`, GPL-3.0-or-later; nothing read it)
  and its README are deleted.
- `pfam_biosynthetic.txt` (gnick18/Fungal_ICSBGCs, **no licence declared**) is no longer shipped.
  `bootstrap_icsbgc` downloads it at the pinned commit `dd5d13e` with sha256
  `68dc4bcb…d702` (a copy with another checksum is replaced; a download with another checksum is
  deleted and fails setup). Before, a missing bundled copy fell back to the unpinned `main` branch.
- `web/node_modules/` (3,335 files, about 140 npm packages, tracked since `643ee80` and incomplete) is
  untracked and ignored; `npm --prefix web ci` installs it from `web/package-lock.json`, as CI
  already did. None of those packages is copyleft (section 3.7).

`src/funsuite_bgc_np/data/` no longer exists, so the package ships no third-party data file.

## 2. How FunSuite uses a component, and what follows

| Use | What reaches FunSuite's licence |
| --- | --- |
| **shipped** in the repository, the sdist or the wheel | the component's licence applies to that file; a copyleft file blocked MIT (decision 9); under AGPL-3.0-or-later it needs its notice (B1-B3) |
| **imported in-process** by FunSuite's code, in whichever interpreter FunSuite runs (the root env or a tool env that installs the funsuite package) | linking: a copyleft library makes the combined program copyleft |
| **run as a separate program** (subprocess, `python -m`, a local HTTP server) | aggregate: no effect on FunSuite's licence; the user runs the tool under its own licence |
| **downloaded or installed at setup** for the user (conda envs, clones, databases, weights) | FunSuite does not redistribute it; restrictions pass to the user and are listed in section 4 |
| **remote web service** | terms of use, not a licence |

## 3. Inventory

### 3.1 Code and data in FunSuite's own tracked files

| Item | Licence | Status |
| --- | --- | --- |
| KnownClusterBlast scoring port in `mibig_blast.py` | AGPL-3.0-or-later (antiSMASH 8.0.4) | **B1**: AGPL-3.0-or-later covers it; notice added (T65 stage 2) |
| `classify_smips_anchor` in `cassis.py` | GPL-3.0-or-later (smips.pl `cfbd7fc`) | **B2**: stays GPL-3.0-or-later inside the AGPL work (section 13); notice added |
| `src/funsuite_bgc_np/resources/annotation_class_map.yaml`, `annotation_policies.yaml` (T279: the reconciliation resources of BGC Annotate) | FunSuite's own data (AGPL-3.0-or-later): Pfam and InterPro accessions and their names (Pfam CC0 1.0, InterPro CC0 1.0, read from InterPro's API), antiSMASH profile names (identifiers of antiSMASH 8.0.4's hmm_detection list, AGPL-3.0), TCDB class numbers | no issue: identifiers and FunSuite's own rules; nothing of KEGG is copied |
| `src/funsuite_bgc_np/resources/gene_prediction/` (T562, Gene Prediction: `odb13_pezizomycotina_organisms.txt`, the 1,425 OrthoDB v13.0 organism ids of the Pezizomycotina partition, and `odb13_pezizomycotina_organisms_lineage.tsv`, the same organisms with their NCBI lineage; both pinned by sha256 in `gene_prediction/evidence_sets.py`, with a README) | identifiers of OrthoDB v13.0 organisms (CC-BY-4.0: Tegenfeldt et al., *Nucleic Acids Research* 53:D516, 2025, doi:10.1093/nar/gkae987; attribution kept in the README) and NCBI Taxonomy names and taxids (NCBI places no restriction on the data). No OrthoDB sequence is shipped. The list was selected by Claude Science on 2026-10-25 and is never re-selected from the taxonomy (T561 N4) |
| `src/funsuite_bgc_np/resources/primary_metabolism_kos.yaml` (T279's third reconciliation resource, P4's KO list; filled by card T346, board decision 42, and written by its `build_primary_metabolism_kos.py`) | the 2,900 KEGG Orthology identifiers of 49 KEGG pathway maps and the maps' ids and titles (KEGG Release 120.0, as KEGG's REST API answered five recorded queries on 2026-10-21), with FunSuite's own selection rules and reasons (AGPL-3.0-or-later). KEGG's terms, read 2026-10-21: "KEGG is an original database product, copyright Kanehisa Laboratories." and "Non-academic use of KEGG requires a commercial license" (https://www.kegg.jp/kegg/legal.html, which says nothing about copying or redistributing KEGG data or identifiers); "KEGG API at rest.kegg.jp is made available only for academic use by academic users" (https://www.kegg.jp/kegg/rest/) | **flagged**: committed by the user's choice (decision 42, against the recommendation to ask Kanehisa Laboratories first), accepting the terms' silence; the script queried KEGG once, run by the maintainer, and nothing queries KEGG at setup or at run time; flagged for the AGPL review (decision 13), with `housekeeping.yaml`'s six identifiers |
| `src/funsuite_bgc_np/resources/kegg/ko_specificity.tsv` (card T493, board decision 58: the KO specificity table of BGC Annotate's reconciliation, written by its `build_ko_specificity.py` from `ko_specificity_patterns.yaml` and eight recorded KEGG REST queries of 2026-10-28) | the 1,770 KEGG Orthology identifiers of KEGG Release 120.0 that carry a flag (R1 and R4: every KEGG map or module of the KO is a secondary-metabolite one; R2: member of BRITE `ko01008`; R3: the definition names a compound), with KEGG's one-line definitions of them; the flags are FunSuite's reading of KEGG's classification (`curation_status: proposed`) (AGPL-3.0-or-later). KEGG's terms as for `primary_metabolism_kos.yaml` | **flagged**: committed on the terms of card T346 (decision 42, accepting the terms' silence); the script queried KEGG once, run by the maintainer, nothing queries KEGG at setup or at run time; flagged for the AGPL review (decision 13) |
| `src/funsuite_bgc_np/resources/naming/` (T476, policy P18: `name_rules.yaml`, `core_architecture_names.yaml` and `family_name_templates.yaml` are FunSuite's own data; `mibig_compound_stems.yaml`, written by `build_compound_stems.py`, lists 1,576 trivial compound names (a first word such as `gliotoxin`): 828 of the fungal entries of MIBiG 5.0rc1 (every status) and of FunBGCs as `funsuite setup --tools curated_bgc` builds them (T512; FunBGCs' data repository is MIT, `ydmatsd/funbgcex-data`), and, since T735 (the user's decision of 2026-11-12), 748 more from the first names of the 2,328 KEGG COMPOUND entries of KEGG Release 120.0 that sit only on KEGG's 52 secondary-metabolite maps, as KEGG's REST API answered five recorded queries on 2026-11-11 (their sha256, size and lines are in the file's `source.kegg`); `uninformative_products.yaml` is T475's list) | FunSuite's own rules (AGPL-3.0-or-later); the compound names are MIBiG data, CC BY 4.0 for 4.0 (the 5.0rc1 archive states no licence of its own: to be confirmed when 5.0 final is published), FunBGCs names (MIT) and **KEGG names (Kanehisa Laboratories)**: "KEGG is an original database product, copyright Kanehisa Laboratories." and "Non-academic use of KEGG requires a commercial license" (https://www.kegg.jp/kegg/legal.html, "Last updated: October 1, 2024", read 2026-11-11, which says nothing about copying or redistributing KEGG data); "KEGG API at rest.kegg.jp is made available only for academic use by academic users" (https://www.kegg.jp/kegg/rest/); the Guidelines the rules follow (github.com/ncbi/International-Protein-Nomenclature-Guidelines, `internatprot_nomenguide.md`) are cited, not copied | attribution (MIBiG) in `NOTICE`; the compound list is names only. **KEGG part flagged**: committed on the terms of `primary_metabolism_kos.yaml` (decision 42, accepting the terms' silence), a fourth KEGG-derived file in the review of decision 13; the maintainer queried KEGG once (one request every 2 s, a generic client name, no personal data) and nothing queries KEGG at setup or at run time. KEGG has no release to pin, so the file pins the KEGG release line, the day and each answer's sha256 (a later run reads other bytes) |
| `src/funsuite_bgc_np/resources/chemical_structure/antismash_substrate_names.tsv` and `.record.json` (T733: the 282 `SubstrateName(long, short, norine)` entries of antiSMASH 8.0.4's `antismash/modules/nrps_pks/name_mappings.py`, copied unchanged by `build_antismash_substrate_names.py`, which reads that file with `ast` and never imports it; read by `substrate_key` so antiSMASH's short substrate codes meet the long names MIBiG writes) | antiSMASH: **AGPL-3.0-or-later** (the header of the file), the licence of this package; 282 substrate names, no sequence and no structure; the pairs are antiSMASH's, the rule that applies them is FunSuite's own (AGPL-3.0-or-later) | listed here; names only |
| `src/funsuite_bgc_np/resources/chemical_structure/fungal_a_domain_substrates.tsv` and `.record.json` (T469 part 2: the substrate names MIBiG 5.0rc1 records for the adenylation domains of its active entries, with the number of entries and A-domain records that name each in fungi and in other taxa and, for the fungal rows, the accessions; written by `build_fungal_a_domain_substrates.py` from the tables of `funsuite setup --tools curated_bgc`; read by the `implausible_for_taxon` marker of Chemical Structure) | MIBiG data, CC BY 4.0 for 4.0 (Zenodo record 14835872; the 5.0rc1 archive states no licence of its own: to be confirmed when 5.0 final is published): 331 substrate names and counts, entry accessions, no structure and no sequence; the rule that selects and counts them is FunSuite's own (AGPL-3.0-or-later) | attribution (MIBiG) in `NOTICE`; names and counts only; **flagged** for decision 13's public-release review with the other 5.0rc1-derived tables |
| `src/funsuite_bgc_np/resources/refhits/reference_name_to_class.tsv` (T534: the PI's table of Swiss-Prot Fungi entries and the protein class of the class map each names, eight seeds) | UniProtKB/Swiss-Prot accessions, entry names, recommended names, EC numbers and the family named by each entry's SIMILARITY line and InterPro / Pfam cross-references (CC BY 4.0, UniProt's statement in `NOTICE`) | attribution in `NOTICE` |
| `src/funsuite_bgc_np/bgc_annotate/antismash_asf_messages.yaml` (T534: the sentences antiSMASH 8.0.4's active-site finder can write, with the domain each is written on) | the format strings of antiSMASH's `antismash/modules/active_site_finder/analysis.py` (AGPL-3.0-or-later, the package's own licence) | none beyond the licence |
| `src/funsuite_bgc_np/resources/p450/housekeeping.yaml` (T278: the CYP51 and CYP61 housekeeping classes of the P450 annotator, written by its `build_housekeeping.py`) | UniProtKB/Swiss-Prot accessions, entry and sequence versions, names and organisms of 27 entries (CC BY 4.0, UniProt's statement in `NOTICE`); six KEGG Orthology identifiers and their one-line definitions as KEGG's REST API answered (Kanehisa Laboratories: KEGG's terms restrict redistributing KEGG data); two PubMed titles | **flagged**: the UniProt attribution is in `NOTICE`; whether the KEGG identifiers may be committed is the question card T279 carried for its KO list (spec P4): T279 found KEGG's terms silent on redistribution (read 2026-10-21), and decision 42 (card T346) committed P4's KO list all the same (the row above); flagged for the AGPL review (decision 13) |
| `workflow/containers/starfish.def` | AGPL-3.0-or-later (starfish `37a0544`) | **B3**: AGPL-3.0-or-later covers it; notice added |
| ~~One loop of `bgc_mac_map.py` (a line-by-line copy of the ESM-2 loop of `generate_embedding`)~~ | EvoCatalysis/BGC_annotation `d611981`: **no licence** (no LICENSE file; GitHub API `license: null`) | **removed in T132 (decision 24)**: `bgc_mac_map.py` now calls upstream's own `data_preparation.esm2_emb_cal.generate_embedding` (imported from the clone in the `funsuite-bgc-mac-map` environment) and only decides which proteins go into which call, so no FunSuite file reproduces an upstream function; the licence request to its authors is drafted in section 7 |
| Formats, file layouts and command lines described in docstrings, README and parsers (with upstream line references) | facts about the upstream programs, not copies of their code | no issue |
| Starfish tutorial command lines quoted in `docs/tool_notes.md` and `starfish.py` | starfish wiki (AGPL repository) | a few command lines; de minimis |
| `src/funsuite_bgc_np/data/starfish/*` (7 files + README) | AGPL-3.0-or-later | **removed in T65** |
| `src/funsuite_bgc_np/data/cassis/smips_domains.json` (+ README) | GPL-3.0-or-later | **removed in T65** |
| `src/funsuite_bgc_np/data/pfam_biosynthetic.txt` (byte-identical to upstream) | no licence (gnick18/Fungal_ICSBGCs; GitHub API `license: null`) | **removed in T65**, downloaded at setup |
| `src/funsuite_bgc_np/data/maspr/adomain_reference_data.tsv` | no licence (MASPR) | removed in T72, downloaded at setup |
| `web/node_modules/` (142 tracked `package.json` roots) | MIT 124, ISC 12, Apache-2.0 4, BSD-3-Clause 1, CC-BY-4.0 1 (`caniuse-lite`, data, dev-only) | **untracked in T65** |

Test fixtures (`tests/fixtures/`, tracked; not in the sdist or wheel). They are outputs of the
tools, not the tools' code; a program's licence does not cover its output unless the output
copies the program. What they carry from third parties:

| Fixture | Third-party content | Licence / terms | Note |
| --- | --- | --- | --- |
| `annotation/` | the BGC Annotate gold set (T264): MIBiG 4.0 accessions, names, products and gene-function categories of 32 entries; 16 UniProtKB/Swiss-Prot accessions, names and organisms; 21 protein sequences in `tiny.faa` (11 MIBiG translations, 10 Swiss-Prot sequences) | MIBiG: CC BY 4.0 (Zenodo 10.5281/zenodo.14835872, MIBiG 4.0.1); UniProt: CC BY 4.0 (`LICENSE` of the UniProt FTP site, which asks for its statement with each copy) | attribution required (section 4); the fixture's README and `NOTICE` reproduce UniProt's statement |
| `gene_prediction/starships/` | three Starbase Starship GenBank files (T554: SSB000002.1, SSB000003.1, SSB000004.1; the sequence and Starbase's structured comment, unchanged) | Starbase: **CC BY 4.0** (database v0.1.0-pre, Zenodo 10.5281/zenodo.17533381, `license: cc-by-4.0`, read 2026-10-30; the preprint, doi:10.64898/2025.12.04.686951, is CC BY; the code, `FungAGE/starbase`, is MIT); each sequence is a stretch of a public INSDC host assembly | attribution in `NOTICE`. **Not verified:** a licence statement for the 0.4.0-pre snapshot the export was made from, and the JGI data policy for `Penfla1` (SSB000002.1). `FUNSUITE_STEP0_STARSHIPS` names a directory in place of the committed files |
| `annotation/interproscan_ingest/` | a real InterProScan 6.0.3.0 run (JSON, TSV, the run's record) and the SMIPS run on it, trimmed to five *A. fumigatus* Af293 proteins (T268; since T316 the tests' stand-in InterProScan and `smips.pl` processes answer from it, `tests/annotation_interproscan_testkit.py`): match locations, scores and accessions of CATH-Gene3D, CATH-FunFam, CDD, COILS, MobiDB-lite, NCBIFAM, PANTHER, Pfam, PIRSF, PIRSR, SFLD, SUPERFAMILY, DeepTMHMM2 and TMbed, with the InterPro entries, GO terms and MetaCyc / Reactome pathway names InterPro cross-references; SMIPS's anchor table; five RefSeq protein sequences | output of Apache-2.0 / GPL tools; InterPro, Pfam, PRINTS, SFLD CC0 1.0; CATH CC BY 4.0; GO CC BY 4.0; the other members' terms as section 3.4.1 records | small analysis results, not the member databases; **the PROSITE (CC BY-NC-ND 4.0) and SMART (academic use only) matches are left out, as for `smips/interproscan6/` (T121, decision 20), and so are the predictions of the user's licensed SignalP 6 copy (decision 40)**; CATH and GO attribution (section 4) |
| `annotation/localization/` | a real InterProScan 6.0.3.0 run of *A. fumigatus* Af293 chromosome 6 (T275, made before card T329 took TMbed out of the set), trimmed to seven BGC genes and to DeepTMHMM2's and TMbed's matches (segment accessions and locations), the run's record, seven RefSeq protein sequences | output of InterProScan (Apache-2.0) and its DeepTMHMM2 (free for academic use, README) and TMbed (Apache-2.0) members | small analysis results; **SignalP 6's predictions are left out (decision 40) and no DeepLoc 2.1 output is committed** (DTU academic licences); the tests' SignalP, Phobius and DeepLoc answers are synthetic |
| `annotation/transcription_factors/` | a real InterProScan 6.0.3.0 run of *A. fumigatus* Af293 chromosome 6 (T276), trimmed to twelve proteins and to the matches the transcription-factor annotator reads (the PI's list's signatures and entries, fungal-specific domains, COILS, transposable-element Pfam families), and DIAMOND 2.2.8's table of those proteins against the known regulators (UniProtKB accessions and alignment coordinates, no sequence of theirs) | InterProScan Apache-2.0; member data as for `annotation/interproscan_ingest/`; DIAMOND GPL-3.0 (its output); UniProt CC BY 4.0 | the fixture's README; no licensed member's prediction |
| `annotation/catalytic_integrity/` | the 28 Pfam 38.2 models the catalytic-site rules name (`pfam_rules.hmm.gz`, the release's own text), the 65 UniProtKB/Swiss-Prot and TrEMBL reference sequences the rules pin (`references.faa`), and a real InterProScan 6.0.3.0 run of the BGC proteins of *A. fumigatus* Af293 chromosome 6 (T316's), trimmed to nineteen proteins and to their Pfam, PIRSR, CDD and SFLD matches (locations, scores, sites), the run's record, nineteen RefSeq protein sequences (T277, T334, T365, T388, T486) | Pfam CC0 1.0; UniProt CC BY 4.0 (its statement in `NOTICE` and the fixture's README); InterProScan Apache-2.0 and the member data as for `annotation/interproscan_ingest/` | small model and sequence sets for the unit tests; no PROSITE, SMART or licensed member's match |
| `annotation/p450/` | T278: a real InterProScan 6.0.3.0 run of the BGC proteins of *A. fumigatus* Af293 chromosome 6 (T316's) trimmed to eight proteins and to their Pfam, PANTHER and IPR001128-integrated matches, the run's record and the eight RefSeq protein sequences; the PANTHER matches of a PANTHER-only InterProScan 6.0.3.0 run of four of them with upstream's fixed `bin/treegrafter.py` (T326's); the rows `reference_homology`, `eggnog_mapper`, `localization` and `catalytic_integrity` wrote for them (reference metadata as T270's databases hold it: MIBiG, MITE, Swiss-Prot and FunBGCs names, functions, organisms, accessions); the rows of `funsuite refhits` and `funsuite eggnog` on the gold set's housekeeping controls (cyp51B E9QY26, cyp51A Q4WNT5, erg5 Q4WK25, from UniSave at their pinned versions, and GliC), with their sequences (`controls.faa`) | InterProScan Apache-2.0, Pfam and PRINTS CC0, PANTHER as decision 32 records; MIBiG CC BY 4.0, MITE CC0, UniProt CC BY 4.0 (its statement in the fixture's README and `NOTICE`), FunBGCs MIT; KEGG ortholog identifiers as eggNOG-mapper writes them (as for `annotation/eggnog_mapper/`) | small analysis results and three UniProtKB sequences for the unit tests |
| `annotation/reference_homology/` | T270: a few records of each characterized-reference source in its own layout (`sources/`: three MIBiG 4.0 entries with their GenBank headers cut after `ORGANISM` and their protein FASTA records; four MITE 1.32 entries, their FASTA files and `summary.csv` rows; three Swiss-Prot 2026_03 entries, whole; five rows of FunBGCs' `proteins.csv` and FunBGCeX's `LICENSE`), DIAMOND 2.2.8's real tables for nine *A. fumigatus* Af293 BGC proteins (and the proteins) and the metadata of every reference those tables name, as `funsuite setup --tools refhits` built it | MIBiG: CC BY 4.0; MITE: CC0 1.0; UniProt: CC BY 4.0; FunBGCs: MIT (`ydmatsd/funbgcex`, Copyright (c) 2025 Yudai Matsuda); Af293 proteins from RefSeq | attribution (MIBiG, UniProt) in the fixture's README and `NOTICE`; the MIT notice is kept as `sources/LICENSE` |
| `refhits/` | T491: six real entries of the MIBiG 5.0rc1 archive (JSON, verbatim; a pre-release), three real NCBI nuccore records (AY838877.1 and PV026309.1 whole, CM000174.1:3010494..3035305: E-utilities' own answers), the content manifest of those entries (accession, version, loci, protein counts and sha256 of sequences) | MIBiG: CC BY 4.0 for 4.0 (the 5.0rc1 archive states no licence of its own: to be confirmed when 5.0 final is published); NCBI records: no restriction stated by NCBI ("NCBI itself places no restrictions on the use or distribution of the data contained therein", NCBI Website and Data Usage Policies), the submitters of the original data may claim rights | attribution (MIBiG) in the fixture's README and `NOTICE` |
| `annotation/eggnog_mapper/` | T271: eggNOG-mapper 3.0.0-beta6's own output rows for ten *A. fumigatus* Af293 BGC proteins (and the proteins, from RefSeq), the Gene Ontology terms they name (`go-basic.obo` cut to `id`, `name`, `namespace`, `alt_id`), the six NCBI Taxonomy levels of their groups (`eggnog.taxa.db` cut) and NCBI COG 2024's `cog-24.fun.tab` and three lines of `cog-24.def.tab` | eggNOG-mapper output of eggNOG 7 data, which state no licence (§3.4): identifiers and names for ten proteins, not the database; RefSeq, NCBI Taxonomy and NCBI COG: NCBI places no restriction on their use; Gene Ontology CC BY 4.0 | attribution (eggNOG 7 paper, Gene Ontology) in the fixture's README and `NOTICE` |
| `annotation/kofamscan/` | T492: KofamScan 1.3.0's own detail table (`expected_detail.tsv`) for four *A. fumigatus* Af293 proteins (from RefSeq, read from `annotation/dbcan/proteins.fasta`) against a tiny KOfam-format database that the fixture's own script builds: four synthetic profile HMMs made by the real `hmmbuild` (HMMER 3.4, BSD) from segments of those proteins and substitution-only copies of them, and a `ko_list` of invented KO names (`K99901`-`K99904`) | no KEGG data: the KO names, definitions and thresholds are invented and the profiles are not KOfam's; KofamScan's output format is the MIT-licensed program's | none needed; the README says so and cites Aramaki et al. 2020 (Bioinformatics 36:2251, doi:10.1093/bioinformatics/btz859) |
| `annotation/dbcan/` | T272: run_dbcan 5.2.9's own tables (`overview.tsv`, `dbCAN_hmm_results.tsv`, `dbCANsub_hmm_results.tsv`, `diamond.out`) for thirteen *A. fumigatus* Af293 BGC proteins (and the proteins, from RefSeq) | run_dbcan output against the dbCAN databases, which state no licence (§3.4): per-protein results (CAZy family and dbCAN-sub model names, positions, E-values, the substrate and EC strings run_dbcan derives, the names of the DIAMOND subjects), not the databases (no model, sequence or table of theirs); RefSeq: NCBI, no restriction | attribution (dbCAN3, CAZy) in the fixture's README and `NOTICE` |
| `annotation/cupp/` | T339: CUPP 4.0.0's own table (`query.faa.tsv`) for the thirteen proteins of `annotation/dbcan/` | CUPP output (the CUPP 2023 release, CC BY 4.0, §3.4): per-protein results (CUPP group, CAZy family, subfamily and EC strings, positions, scores), not the library (no peptide pattern, model or member of it) | attribution (Barrett and Lange 2019) in the fixture's README and `NOTICE` |
| `annotation/hitec/` | T471: five Swiss-Prot entries of fungi whose catalytic activity carries experimental evidence (ECO:0000269), as UniProt serves them on 2026-10-28 (P00330, P00549, P13006, P07262, Q00955: accession, sequence, and the experimental EC number), for the integration test that runs the real checkpoint | UniProtKB/Swiss-Prot: CC BY 4.0 (verified: the `LICENSE` of the UniProt FTP site; §3.4's Swiss-Prot Fungi row) |
| `annotation/effectorp/` | T682: the table the real `python EffectorP.py` wrote for the nine proteins of `Effectors.fasta`, the self-test input of the upstream repository (commit `157a99d54c`), unedited (nine lines of identifiers, class labels and probabilities) | output of EffectorP 3.0 (GPL-3.0-or-later with CSIRO's clause-7 terms, section 3.3); the identifiers are the names the upstream test input gives its proteins | a small analysis result, no program code; attribution in `NOTICE` |
| `annotation/merops/` | T273, T477: 44 records of MEROPS 12.5's `meropsscan.lib` (headers and peptidase or inhibitor unit sequences: the targets DIAMOND names for twelve *A. fumigatus* Af293 proteins and seven chosen for their header's shape) and the 15 statements of `database_files/family.sql` of their families, unchanged but for their line ends, with the licence's text (`COPYING.LIB`, LGPL version 2, whose title the MEROPS page names); DIAMOND 2.2.8's real table for the twelve proteins against the installed database; the proteins (RefSeq) | MEROPS: GNU Library General Public License, no version stated (§3.4); RefSeq: NCBI, no restriction | the licence notice and the citation (Rawlings et al. 2018) in the fixture's README and `NOTICE`; flagged for the AGPL review (decision 13) |
| `annotation/tcdb/` | T274: 91 records of TCDB's FASTA (the targets DIAMOND names for twelve *A. fumigatus* Af293 proteins and ten chosen for their header's shape), the 12 family lines and 71 substrate lines of `families.py` and `getSubstrates.py` for them, and the 66 class, subclass and family lines of the TC-System page (`browse.php`), as tcdb.org served them on 2026-10-21 (every one of those lines is also in the files of 2026-11-04, T665); DIAMOND 2.2.8's real table for the twelve proteins against the installed database; the proteins (RefSeq) | TCDB: the site's text under **CC BY-SA 3.0 Unported** and the GNU FDL (§3.4); the sequences TCDB holds: UniProtKB CC BY 4.0, NCBI and RefSeq no restriction, PDB CC0 | the attribution and the licence's URI (Saier et al. 2021; TCDB, downloaded 2026-10-21) in the fixture's README and `NOTICE`, shared under the same licence; flagged for the AGPL review (decision 13) |
| `phibase/` | T678: 23 interaction records of PHI-base 4.19's `phi-base_v4-19_2026-02-27.csv` with its header and row of column labels (81 named columns, unedited), 13 records of its protein FASTA `phi-base_current.fas`, the UniProtKB entries (release 2026_04) and the UniParc record read at setup for four proteins the FASTA lacks, and the script that cut them | PHI-base: CC BY 4.0 (the repository's `LICENSE`); UniProt: CC BY 4.0 | the attribution in `NOTICE`, in the fixture's README and here |
| `annotation/context_ingest/` | a real consolidated report of *A. fumigatus* Af293 chromosome 6 (T269), trimmed to three BGCs: CoreFinder's gene labels and product classes, BiG-SCAPE 2.0.3 families and edges, antiSMASH's KnownClusterBlast top hits (MIBiG accessions, compound names, gene pairings), FunBGCeX's FunBGCs entries (accessions, metabolite names), f-BGM's core-enzyme labels, SMIPS's records, three starfish captains; 66 RefSeq protein sequences | output of tools with the licences section 3.3 records (CoreFinder's code declares none, its weights MIT; FunBGCeX MIT; f-BGM MIT; BiG-SCAPE and starfish AGPL-3.0; SMIPS GPL); MIBiG CC BY 4.0 | small analysis results, no tool code; MIBiG attribution (section 4) |
| `antismash/` | antiSMASH 8.0.4 region GenBank and trimmed JSON of *A. fumigatus* Af293 (RefSeq `GCF_000002655.1`) | output of AGPL tool; KnownClusterBlast descriptions derived from MIBiG | MIBiG attribution (section 4) |
| `mibig/` | 13 rows of antiSMASH's KnownClusterBlast `clusters.txt` (data version 4.0), antiSMASH's ranking, a DIAMOND tabular output | MIBiG: CC BY 4.0 (Zenodo 10.5281/zenodo.14835872, MIBiG 4.0.1) | attribution required (section 4) |
| `bgc_mac/` | antiSMASH region of *P. destructans* (GenBank `GCA_001641265.1`), BGC-MAC/MAP CSVs | output of unlicensed code; the weights are CC BY 4.0 | numbers only |
| `bigscape/` | BiG-SCAPE 2.0.3 `bigscape.db` and network/clustering files | output of AGPL tool; Pfam hits (Pfam CC0) | no issue |
| `cassis/` | `cassis.pl` outputs and log for Af293 chromosome 6 | output of GPL tool | no issue |
| `smips/` | `smips.pl` tables and an InterProScan-layout table with 31 Pfam, 5 SUPERFAMILY, 4 NCBIfam, 3 PROSITE and 2 SMART match rows | output of GPL tool; match rows name member-database signatures | small analysis results, not the member databases themselves; see the PROSITE/SMART/SUPERFAMILY terms in section 4 |
| `smips/interproscan6/*.tsv`, `*.csv`, `*.log` (five files; the manifest, the anchors list and the README are tracked) | a real InterProScan 6 run on Af293 chromosome 6: the TSV reduced to the 202 rows (25 PROSITE patterns, 15 SMART, 75 Pfam, 74 SUPERFAMILY, 13 NCBIfam) of the 33 proteins with an anchor domain, `smips.pl`'s tables of the full run, `annotation.tsv`, the log | as above | **git-ignored, untracked and not shipped, on purpose** (T121, decision 20): tracking the TSV would put PROSITE (CC BY-NC-ND 4.0) and SMART (academic use only) match rows into the history of an AGPL repository that may be used commercially. The tests that read them are `integration` tests that skip, naming the files, on a checkout without them; the tracked `smips/` fixture above is the unit-tier coverage of `smips.pl`'s tables. The fixture README says how to regenerate the files |
| `starfish/` | starfish 1.1.0 outputs, `hmmsearch` output against the starfish profiles | output of AGPL tool | no issue |
| `chamois/` | CHAMOIS 0.2.2 predictions: probabilities over 539 ChemOnt classes (ids and names) | output of GPL-3.0-or-later tool; ChemOnt is ClassyFire's taxonomy | see ClassyFire in section 3.5 |
| `deeppk/` | recorded answers of the Deep-PK web service | "This website is free for all users" (Deep-PK home page) | no issue found |

### 3.2 In-process imports, per interpreter

FunSuite's code runs in the root env and in every tool env that installs the funsuite package
(`-e ../..`). Only the imports below are in-process; everything else is a subprocess.

| Interpreter | FunSuite code there | Third-party code imported | Licence (source) |
| --- | --- | --- | --- |
| root `funsuite-bgc-np` (`environment.yml`) | CLI, consolidation, web server, setup, Chemical Classification and Bioactivity & Properties clients | biopython 1.81; pyhmmer 0.12.3; pydantic 2.13; numpy; pandas; PyYAML; rdkit 2026.3.6 (ClassyFire, Deep-PK InChIKeys); pikachu-chem 1.1.6 (Bioactivity & Properties: PIKAChU mass); huggingface_hub (CoreFinder setup only); Snakemake 9.27 runs the Snakefile's `onstart` | Biopython License Agreement (`LICENSE.rst` at `biopython-181`); pyhmmer MIT AND BSD-3-Clause AND BSD-2-Clause; pydantic MIT; numpy / pandas / rdkit BSD-3-Clause; PyYAML MIT; pikachu MIT (`LICENSE.txt` since 2022-01, before 1.1.6); huggingface_hub Apache-2.0; Snakemake MIT (all from the env's metadata) |
| `funsuite-raichu` (Chemical Structure, T87) | `chemical_structure`, `ripp`, `structure_drawing` (T245: PIKAChU's `svg_from_smiles` draws antiSMASH's core structure hints) | raichu 1.0.2, pikachu-chem, matplotlib; with `--engine maspr` also MASPR's `substrate_smiles.py` (loaded with `importlib` from `third_party/maspr`) | RAIChU MIT (`LICENSE.txt` since 2022-11, before 1.0.2 of 2024-04); matplotlib PSF-based; **MASPR: no licence** |
| `funsuite-maspr` (Chemical Structure `--engine maspr`, `funsuite maspr`, T190) | `maspr_driver.py` only (a file run by path: standard library, then upstream's module; no funsuite package is installed there) | abhinadduri/MASPR `maspr_server.py` (commit `bf975f7`: its import loads ESM-2 650M and `maspr_model.pt` and its `predict` function is called; `metrics.py`, `optimal_fingerprint.py`, `train_maspr.py` and `substrate_smiles.py` through it, `aden_predict` as a subprocess of upstream's own code); torch 2.2.0; fair-esm 2.0.0; fastapi 0.115.0 and pydantic (imported by upstream's module, no server started); rdkit; scikit-learn; pandas; numpy | **MASPR: no licence**; torch BSD-3-Clause; fair-esm MIT; fastapi MIT; pydantic MIT |
| `funsuite-npclassifier` (Chemical Classification, `funsuite npclassifier`, T191) | `npclassifier_driver.py` only (a file run by path: standard library, then upstream's modules; no funsuite package is installed there) | mwang87/NP-Classifier `app.py`, `Classifier/fingerprint_handler.py`, `Classifier/prediction_voting.py` and `Classifier/dict/index_v1.json` (commit `78e52f1`: `app.py`'s import builds a Dash layout, and `_process_full_classification` is called), with the Keras models of Zenodo 5068687 loaded by TensorFlow; the driver replaces upstream's `requests` and `models` names in that process (section 3.4); in the same environment: TensorFlow 2.10.0 and Keras 2.10.0, RDKit 2021.03.5, numpy 1.23.5, pandas 2.3.1, tqdm, requests, Flask 3.0.3, Werkzeug 3.0.6, Dash 2.18.2 with dash-core-components, dash-html-components, dash-table and dash-bootstrap-components, plotly 6.3.0 | NP-Classifier code **MIT** (`LICENSE` at `78e52f1`: "Copyright (c) 2020 Ming Wang"); TensorFlow, Keras and requests Apache-2.0; RDKit, numpy, pandas, Flask, Werkzeug BSD-3-Clause; Dash, its components and plotly MIT; tqdm MPL-2.0 or MIT (`license` of each package in the environment's `conda-meta/*.json`, 2026-10-06) |
| `funsuite-paras` (`funsuite paras`, T232) | `paras_driver.py` only (a file run by path: standard library, then `joblib` and upstream's `parasect.api`; no funsuite package is installed there) | `paras` 2.0.2 (BTheDragonMaster/parasect: `parasect.api.run_paras` / `run_parasect`, which call `parasect.core.featurisation`, `hmmer`, `domain`, `muscle`, `chem`, `parsing`, `tabular`, `constants`; its data files and HMMs ship inside the wheel), with the published models loaded by `joblib` from `third_party/paras`; in the same environment: scikit-learn 1.8.0, numpy 2.5.4, scipy 1.18.1, joblib 1.6.0, pandas 3.0.6, biopython 1.88, SQLAlchemy 2.1.4, seaborn 0.13.2, matplotlib 3.11.2, imbalanced-learn 0.14.2, iterative-stratification 0.1.9, ncbi-acc-download 0.2.8 (only imported, never run: accessions are not an input here), pikachu-chem 1.1.6 | PARAS / PARASECT code **AGPL-3.0** (see section 3.3); scikit-learn, numpy, scipy, joblib, pandas, seaborn BSD-3-Clause; Biopython License Agreement; SQLAlchemy and imbalanced-learn MIT; matplotlib PSF-2.0; iterative-stratification BSD-3-Clause; ncbi-acc-download Apache Software License; pikachu-chem MIT (`LICENSE.txt` in its wheel: "Copyright (c) 2022 Wageningen University and Research") (`license` of each package in the environment's `conda-meta/*.json`, 2026-10-16) |
| `funsuite-bgc-mac-map` (Chemical Structure and Chemical Classification, T85) | `bgc_mac_map`, `bgc_mac_map_driver` | EvoCatalysis/BGC_annotation modules (`data_preparation`, including `esm2_emb_cal.generate_embedding` since T132, `experiment`, `model`); torch 2.13; fair-esm 2.0.0; hydra-core; omegaconf; rdkit; tensorboard; scikit-learn; gradnorm-pytorch | **BGC_annotation: no licence**; torch BSD-3-Clause (plus bundled permissive licences); fair-esm MIT; hydra-core MIT; omegaconf BSD-3-Clause; tensorboard Apache-2.0; gradnorm-pytorch MIT (PyPI) |
| `funsuite-corefinder` | `corefinder_driver` | HUST-NingKang-Lab/BGC-Finder `main.py` (commit `873bd12`), transformers 4.41.2, tokenizers, torch | **BGC-Finder code: no licence**; transformers / tokenizers / safetensors Apache-2.0 |
| `funsuite-funbgcex` | `funbgcex_launcher` | funbgcex 1.0.1 (and TensorFlow 2.21.0 through it) | FunBGCeX MIT (PyPI, `LICENSE` in the repository); TensorFlow Apache-2.0 |
| `funsuite-antismash` | `mining` wrappers (antiSMASH itself is a subprocess) | **nrpys 0.1.1** in `check_nrpys_import` | **AGPL-3.0-or-later (B4: compatible; nothing to add)** |
| `funsuite-bigscape`, `funsuite-mibig-blast`, `funsuite-cassis`, `funsuite-icsbgc`, `funsuite-smips`, `funsuite-fbgm`, `funsuite-admet-ai`, `classyfire` / `starfish` rule envs | the wrappers | only the root-env stack above (biopython, pyhmmer, pydantic, ...) | permissive |

The environments also hold weak-copyleft or GPL libraries that FunSuite never imports (e.g.
`tqdm` MPL-2.0 AND MIT, `certifi` MPL-2.0, `gmpy2` LGPL-3.0, `readline` GPL-3.0 linked by the
interpreter for its interactive prompt, `amply` EPL via Snakemake's `pulp`). They are installed by
conda for the user and are not linked into FunSuite's code.

### 3.3 Programs run as separate processes (installed at setup in their own envs)

| Tool (pin) | Licence (source) | How FunSuite runs it |
| --- | --- | --- |
| antiSMASH 8.0.4 | AGPL-3.0-or-later (`LICENSE.txt` at tag `8-0-4`; conda `AGPL-3.0-or-later`) | `antismash` / `download-antismash-databases` binaries |
| DIAMOND (`==2.2.8` in `mibig_blast.yaml` since T450; since T487 the pre-flight of the DIAMOND databases requires the runtime to be the version that built them) | GPL-3.0-or-later (conda; `LICENSE` of bbuchfink/diamond) | `diamond` binary (mibig_blast; FunBGCeX runs its own) |
| BiG-SCAPE 2.0.3 | AGPL-3.0 (`LICENSE` at tag `v2.0.3`; conda `AGPL-3.0-or-later`) | subprocess: `python -c` launcher that seeds numpy's global generator, then runs `big_scape`'s own `__main__` from the installed package (no BiG-SCAPE code is copied) |
| MIBiG 4.0, antiSMASH-processed GenBank set (`mibig_antismash_4.0_gbk_as8b1.tar.bz2`, T451) | CC BY 4.0 (MIBiG's licence; the antiSMASH-processed files are derived from MIBiG entries, the archive states none of its own) | downloaded by `funsuite setup --tools bigscape` (pinned size and sha256) into `third_party/bigscape`, never vendored; BiG-SCAPE compares the genome's BGCs with it and the report names the entries (accessions) of a BGC's family; flagged for decision 13's review with the other MIBiG-derived sets |
| MIBiG 5.0rc1 JSON archive (`mibig_json_5.0rc1.tar.bz2`, a pre-release; T491) and the NCBI nuccore records of the entries MIBiG 4.0's protein FASTA does not cover | MIBiG: CC BY 4.0 for 4.0 (Zenodo record 14835872; the 5.0rc1 archive states no licence of its own: **to be confirmed when 5.0 final is published**, flagged for decision 13's review); NCBI: "NCBI itself places no restrictions on the use or distribution of the data contained therein" (NCBI Website and Data Usage Policies, 'Molecular Data Usage'), the submitters of the original data may claim rights NCBI cannot assess; E-utilities usage policy: at most 3 requests a second, a `tool` (and a registered developer `email`) parameter | downloaded and fetched by `funsuite setup --tools refhits` (the archive pinned by size and sha256, the NCBI records pinned by the sha256 of the proteins translated from them in the committed content manifest), turned into the fungal MIBiG DIAMOND database in `third_party/refhits`; never vendored (the committed manifest holds hashes, not sequences) |
| antiSMASH `generate-databases` (`knownclusterblast/generate_knownclusterblast.py`, commit `e1331dd`) and `python-mibig` (commit `df047fe`), T536 | AGPL-3.0-or-later (each repository's `LICENSE.txt`; the package's own licence) | downloaded at `funsuite setup --tools kcb_mibig5` by size and sha256 (the script) and installed by `kcb.post-deploy.sh` from the commit's sha256-pinned archive (the library) into the helper env `funsuite-kcb`; run unmodified as a subprocess, never vendored into `src/` |
| KnownClusterBlast data of MIBiG 5.0rc1 (`<antiSMASH databases>/knownclusterblast/5.0`, T536), MIBiG 4.0's GenBank files (`mibig_gbk_4.0.tar.gz`, Zenodo record 14835872) and the NCBI nuccore records of the entries 4.0 has none for | MIBiG: CC BY 4.0 for 4.0 (the 5.0rc1 archive states none: **to be confirmed when 5.0 final is published**, flagged for decision 13's review with the other MIBiG-derived sets); NCBI: no restriction, submitters may claim rights; E-utilities usage policy as for T491 | built on the user's machine at setup from pinned files, never vendored or redistributed; the committed content manifest `resources/kcb/mibig_5.0rc1_kcb.tsv` holds entry ids, loci, record accessions and sha256 only |
| f-BGM (`bingozhyr/f-BGM` `1d5430b`) + AUGUSTUS 3.5.0 + pygustus 0.8.3 | f-BGM MIT (`LICENSE` in the clone); AUGUSTUS "Artistic License" (conda metadata); pygustus Apache-2.0 (PyPI classifier) | `f-bgm.py` subprocess; setup applies two compatibility edits to the MIT clone |
| FunBGCeX 1.0.1 | MIT | launcher in its env (in-process there, section 3.2) |
| CoreFinder (BGC-Finder `873bd12`) | code **no licence**; weights MIT (section 3.4) | driver in its env (section 3.2) |
| RAIChU 1.0.2 / PIKAChU | MIT | in-process (section 3.2) |
| ADMET-AI 2.0.1 (+ Chemprop 2.3.1) | MIT (PyPI `license_expression`; `LICENSE.txt` of swansonk14/admet_ai); Chemprop MIT (PyPI) | `admet_predict` subprocess |
| CHAMOIS 0.2.2 | GPL-3.0-or-later (PyPI `chamois-tool`; `COPYING` at tag `v0.2.2`) | `chamois predict` subprocess; the AnnData export probe imports only `anndata` in that env |
| `cassis.pl` (lu-p-us/cassis `aacb854`) | GPL-3.0-or-later (script header; `COPYING`) | perl subprocess |
| `smips.pl` (lu-p-us/smips `cfbd7fc`) | GPL-3.0-or-later (script header; `COPYING`) | perl subprocess |
| perl, BioPerl and CPAN modules (List::AllUtils 0.19, Roman 1.24, Sys::CpuAffinity 1.12, Text::Autoformat 1.75) | perl GPL-1.0-or-later OR Artistic-1.0-Perl; BioPerl `perl_5`; List::AllUtils Artistic-2.0; the others `perl_5` (MetaCPAN) | interpreters of the two scripts |
| MEME Suite 4.11.2 (T257; 4.12.0 until then) | **UC custom licence: educational, research and non-profit use only**; commercial use needs a licence from UC San Diego (`info/licenses/COPYING` of bioconda `meme-4.11.2` build 9, "Copyright (c) 1994-2015 The Regents of the University of California", the same terms as 4.12.0's `info/LICENSE.txt`; conda `license: Custom`) | `meme` / `fimo` binaries called by `cassis.pl`, and by antiSMASH's CASSIS (the default profile `full`, T258, `--executable-paths`; one `bin/`, `FUNSUITE_MEME_DIR`) |
| Nextflow 26.04.3, OpenJDK 17 | Apache-2.0; GPL-2.0-or-later WITH Classpath-exception-2.0 (conda) | InterProScan's runtime |
| InterProScan 6.0.3.0 (`f3dd58b`, T255) | Apache-2.0 (`LICENSE` in the clone; `manifest.license` of its `nextflow.config`; InterPro documentation, "License": "The included scanning tools and signature collections may be under different license terms") | Nextflow pipeline; every member tool runs in its own container image, pulled at setup at a pinned digest: the members, their data and their images are in section 3.4.1 |
| InterProScan's `bin/treegrafter.py` of commit `3c7942b` (upstream's fix, pull request #360, in no release; T343, board decision 42) | Apache-2.0 (the repository's `LICENSE`, the same file at that commit; GitHub API `license: Apache-2.0`; the script has no header of its own) | downloaded by `funsuite setup --tools interproscan` (sha256 `660ae901…`, 4,815 bytes) in place of the release's own script in the git-ignored install; the repository ships no copy (section 3.4.1) |
| starfish 1.1.0 toolkit (`egluckthaler::starfish`) | starfish AGPL-3.0-or-later; metaeuk GPL-3.0 (`LICENCE.md`); mmseqs2 GPLv3; mcl GPL3; circos GPLv2; eggnog-mapper AGPL-3.0-only (conda); prodigal GPL v3; bedtools MIT (2.31.1 since T569); HMMER BSD (3.4 since T569; the package pinned 3.3.2); metaeuk 7.bba0d80 since T569 (the package pinned 6.a5d39d9), same licence; mummer4 Artistic-2.0; samtools MIT; minimap2 MIT; mafft BSD-3-Clause; blast public domain; sourmash BSD-3-Clause (conda metadata of `funsuite-starfish-toolkit`) | `starfish`, `metaeuk`, `hmmsearch`, `bedtools` binaries |
| HMMER 3.4 | BSD-3-Clause (`LICENSE` of EddyRivasLab/hmmer; conda `BSD`) | `hmmsearch` / `hmmpress` binaries |
| MASPR runtime (`maspr_server.py`, `aden_predict`, `maspr_model.pt`, `bf975f7`) | **no licence** (no LICENSE at `bf975f7`; GitHub API `license: null`) | since T190 a batch driver process in `funsuite-maspr` that imports upstream's `maspr_server.py` and calls its route function (a file of the package run by path, `maspr_driver.py`: no funsuite code is imported in that env, nothing of the upstream file is copied; before T190 the run mode was a local HTTP server, `uvicorn maspr_server:app`, queried over loopback) |
| NP-Classifier code (mwang87/NP-Classifier `78e52f1`) | **MIT** (`LICENSE` at the pinned commit; the repository README adds: "all data, models, and ontology are licensed as CC0") | since T191 a batch driver process in `funsuite-npclassifier` that imports upstream's `app.py` and calls `_process_full_classification` (a file of the package run by path, `npclassifier_driver.py`: no funsuite code is imported there); nothing of upstream is copied or vendored, and the MIT notice is kept by cloning the repository whole (`third_party/npclassifier/LICENSE`) |
| PARAS / PARASECT code (BTheDragonMaster/parasect, PyPI `paras` 2.0.2, tag `release-2026.10.04` = 2.0.3 on GitHub) | **AGPL-3.0** (`LICENSE.txt` in the wheel and the repository, the GNU AGPL version 3 text; GitHub API `license: agpl-3.0`; the PyPI classifier is "GNU Affero General Public License v3" and the README says "licensed under the GNU Affero General Public License v3.0 (AGPL-3.0)": no "or later" clause is stated, so it is read as version 3). The repository README adds that the PARAS/PARASECT **database** (`src/parasect/data/parasect.db`, `database_files/`, `model_metadata.txt` and the dataset table) is **CC BY 4.0** (`LICENSE-DATABASE.txt`, in the repository; the 2.0.2 wheel ships `LICENSE.txt` only and installs those files under `site-packages/parasect/data/`) | a batch driver process in `funsuite-paras` that imports upstream's `parasect.api` and calls `run_paras` / `run_parasect` (a file of the package run by path, `paras_driver.py`: no funsuite code is imported there); nothing of upstream is copied or vendored, and the package is installed from PyPI by `paras.post-deploy.sh` (hash-checked), never shipped. FunSuite is AGPL-3.0-or-later: a combination of the two under AGPL-3.0 is permitted by both, the driver and the upstream package run in a separate process, and the source offer of `funsuite view` (section 13) covers the driver. Cite Terlouw et al., *JACS Au* 2026, DOI 10.1021/jacsau.5c01636 |
| hmmer2 2.3.2 (`hmmpfam2`) and muscle 3.8.1551 (bioconda, in `funsuite-paras`) | hmmer2 GPL-2.0-or-later and muscle GPL-3.0-only as bioconda records them (`license` in the environment's `conda-meta/*.json`, 2026-10-16; the MUSCLE 3 author states it is public domain, which was not checked here) | `hmmpfam2` and `muscle` subprocesses of upstream PARAS, started by name from the helper environment's `bin/`; HMMER 3.4 (`hmmscan`) is BSD (row above) |
| eggNOG-mapper 3.0.0-beta6 **(pre-release by upstream's own word, labelled so wherever FunSuite shows or records the version, T457)** (eggnogdb/eggnog-mapper, tag `v3.0.0-beta6` = `b3757a6`, the source archive installed hash-checked in `funsuite-eggnog`, T271) + DIAMOND 2.1.24 (bioconda) | eggNOG-mapper **AGPL-3.0** (`LICENSE.txt` of the tag, the GNU AGPL version 3 text; GitHub API `license: agpl-3.0`, read 2026-10-20). The tag's own metadata disagree: `setup.cfg` says `license = GPLv3` and the `LICENSE` string of `eggnogmapper/common.py` says "GPL v2 terms"; the licence file and the API are taken. DIAMOND GPL-3.0-or-later (as above) | `emapper.py` subprocess from the helper env's `bin/` (FunSuite imports nothing of it; it starts `diamond` by name) |
| KofamScan 1.3.0 (takaram/kofam_scan, tag `v1.3.0` = `62cee39`; bioconda's noarch `kofamscan` 1.3.0 in `funsuite-kofamscan`, T492) + HMMER 3.4 + Ruby 3.4.8 + GNU parallel 20260922 (conda-forge / bioconda) | KofamScan **MIT** (`LICENSE.txt` of the tag, "Copyright (c) 2019 Takuya Aramaki"; GitHub API `license: mit`; the README of `master` says "KofamScan source code is released under the MIT License", read 2026-10-28). HMMER BSD-3-Clause (as above). Ruby: Ruby's licence (BSD-2-Clause or its own Ruby licence). GNU parallel **GPL-3.0-or-later** (started as a subprocess by KofamScan, never linked or imported) | `exec_annotation` subprocess from the helper env's `bin/` (FunSuite imports nothing of it; it starts `hmmsearch` and `parallel` by name) |
| run_dbcan 5.2.9 (bcb-unl/run_dbcan, release `v5.2.9` = `614c93f`; bioconda's noarch `dbcan` 5.2.9 in `funsuite-dbcan`, T272) + pyhmmer 0.11.0 + DIAMOND 2.2.6 (bioconda) | run_dbcan **GPL-3.0** (`LICENSE` of the tag, the GNU GPL version 3 text; GitHub API `license: gpl-3.0`; the `pyproject.toml` classifier "GNU General Public License v3", read 2026-10-21; the `about.license` label of its own Docker image says MIT, a label, not the licence). pyhmmer MIT, the HMMER and Easel code inside it BSD (as recorded for the root env's pyhmmer, §3.6); DIAMOND GPL-3.0-or-later (as above) | `run_dbcan` subprocess from the helper env's `bin/` (FunSuite imports nothing of it; it starts `diamond` by name) |
| CUPP 4.0.0 (the CUPP 2023 release of DTU, Zenodo record 23248714, `CUPP_2023.tar.gz`, published 2026-10-08, T339): the authors' prebuilt `cupp` binaries (x86_64 macOS and Linux) and its 2023.1 library | the Zenodo record: **CC BY 4.0** (its metadata, read 2026-10-21; the record of the Python 1.0.14 release, 23248690, says the same). The archive also carries `LICENSE-MIT` ("Copyright (c) 2021 Technical University of Denmark"), `LICENSE-APACHE` (2.0) and `LICENSE-MPL` (2.0), which its readme says "apply to this project through its dependencies" (rust-bio's FASTA reader among them, MIT); all four are compatible with AGPL-3.0, and none is redistributed: CC BY asks for attribution, which `NOTICE` and the readme FunSuite installs give (Barrett and Lange 2019; Barrett et al. 2020) | the `cupp` binary as a subprocess from `third_party/cupp/bin/` (FunSuite imports nothing of it; no conda env) |
| MMseqs2 18-8cc5c (soedinglab/MMseqs2, release of 2025-07-27; bioconda's `mmseqs2` 18.8cc5c in `funsuite-mmseqs2`, T278) | **MIT** (`LICENSE.md` of the tag, "The MIT License (MIT) ... Copyright © 2024 The MMseqs2 Development Team"; GitHub API `license: mit`, read 2026-10-21) | `mmseqs easy-cluster` / `easy-search` subprocesses from the helper env's `bin/` (the `p450` annotator's project groups); FunSuite imports nothing of it |
| ConTP 1.0.0 (Wonka1999/ConTP, formerly Hill-Wenka/ConTP, tag `v1.0.0` = `943033b4b312380402db0a0edf983d48483aa613`; Feng C, He W, ..., Gao X, *Communications Biology*, 2026, doi:10.1038/s42003-026-11044-8; T540) in `funsuite-contp` (conda-forge python 3.12, pytorch 2.5.1, numpy 2.1.3; PyPI fair-esm 2.0.0) | **"ConTP Research and Non-Commercial License"** (the `LICENSE` of the tag, "Copyright (c) 2026 Wenjia He", added to the repository on 2026-08-09; the GitHub API reports `NOASSERTION`): research, teaching and internal evaluation are permitted, "by individuals, universities, ... or commercial entities"; **Commercial Use is NOT permitted** without the copyright holder's written authorisation ("a commercial product", "a paid or revenue-generating service", "paid consulting, analysis, computation, software-as-a-service", "a commercial production system"); distribution of the software or of a modification "only for academic, scientific, educational, or other non-commercial research purposes" and with a copy of the licence; modifications to be marked. It covers the checkpoints and class prototypes (files of the repository). Not compatible with vendoring into this AGPL-3.0-or-later package; each user downloads the files at setup (`funsuite setup --tools contp` prints the notice), FunSuite redistributes nothing and imports nothing of ConTP into its own files (the driver imports upstream's `model/ConTP.py` from the user's copy). **Flagged for decision 13's review of the public release.** The user decided on 2026-10-29 that ConTP is a default annotator with the notice, switched off by `--no-contp` (the KOfam precedent, T492 / T500). ESM-2 650M: MIT (§3.4). torch BSD-3-Clause, fair-esm MIT |
| HIT-EC 2.0.0 (datax-lab/HIT-EC, tag `v2.0.0` = `c4779b6cbd88b90c92f1c4aeaafeee5c16d95645`; Dumontet et al., *Nat. Commun.* 17:1146, 2026, doi:10.1038/s41467-026-68727-3; T471) in `funsuite-hitec` (conda-forge python 3.12, torch 2.14.1, pytorch-lightning 2.6.6, keras-preprocessing 1.1.2) | **MIT** (verified by T471 on 2026-10-28: the `LICENSE` of the tag, "Copyright (c) 2025 DataX Lab@University of Nevada, Las Vegas (UNLV)", the repository README, "This project is licensed under the **MIT License**"; the paper's code-availability statement says MIT; the GitHub API reports no licence field). The weights are the `model.ckpt` asset of the release `v2.0.0` of the same repository: no licence of their own is stated, so they are taken to come under the repository's MIT licence, which the authors' README states for the project; downloaded at setup, never redistributed. torch is BSD-3-Clause, pytorch-lightning Apache-2.0, keras-preprocessing MIT | since T471 `hitec_driver.py` runs in that env by path, puts the kept `model/model.py` on `sys.path` (upstream's code, unchanged: `model.model.Model`) and loads the checkpoint; nothing of upstream is vendored |
| EffectorP 3.0 (JanaSperschneider/EffectorP-3.0, commit `157a99d54c9ee02101c6b7a4ed5fb55d69193f18` of 2026-03-31; Sperschneider & Dodds, *Mol. Plant-Microbe Interact.* 35:146-156, 2022, doi:10.1094/MPMI-08-21-0201-R; T682) and WEKA 3.8.4, in `funsuite-effectorp` (conda-forge python 3.12 and OpenJDK 17) | **GPL-3.0-or-later (EffectorP, with CSIRO's clause-7 terms) and GPL (WEKA)**. Read 2026-11-05: the header of `EffectorP.py` and `functions.py` says "GNU General Public License ... either version 3 of the License, or (at your option) any later version"; `LICENCE.txt` of the repository is the "CSIRO Open Source Software License Agreement (GPLv3)", a licence to EffectorP on the terms of the GNU GPL version 3 with additional warranty and liability terms under clause 7 (it also lists WEKA 3.8.4 as a third-party component "licensed under GNU GPL"); `COPYING.txt` is the GPL v3 text; the GitHub API reports `NOASSERTION` for the repository because there is no top-level licence file recognised as one. WEKA 3.8.4 (`weka-3-8-4.zip` shipped in the repository, 55,903,656 bytes: its 2,186 members are byte-identical to SourceForge's official `weka-3-8-4.zip`) is GNU GPL (`weka-3-8-4/COPYING`). OpenJDK is GPL-2.0 with the Classpath exception | `funsuite effectorp` and the `effector_predict` annotator run `python EffectorP.py` as its own process (`effectorp.py`); nothing of EffectorP or WEKA is vendored, imported or ported, and the program is downloaded by each user at setup under its licence, with `LICENCE.txt` and `COPYING.txt` kept beside it. The package is AGPL-3.0-or-later; running a GPL program as a separate process is not a combination |
| FunVFPred (ekjotkaurm/FunVFPred, commit `1909ded170096a599b9edcbcb90853fbbb0f5e5a` of 2025-06-12; Kaur & Acharya, *iScience* 29(9):117217, 2026, doi:10.1016/j.isci.2026.117217; T683) with the authors' trained forest (ekjotkaurm/FunVFPred-GUI, commit `c3baf5d739553ba7089ce8e769816482dd20cb8c`; kept for comparison), the repository's training material (T715) from which FunSuite retrains the forest a run uses, and the UniRep `babbler-1900` files of TAPE (`tape-proteins` 0.5, songlab-cal/tape), in `funsuite-funvfpred` (conda-forge python 3.12, PyTorch 2.7.0 CPU, scikit-learn 1.6.1; `tape-proteins` from PyPI) | **MIT (FunVFPred's code, and the feature matrix, split and training script of its repository); the forest a run uses is FunSuite's own retraining from them (T715, board decision 81: MIT, the licence of the files it was built from; scikit-learn is BSD-3-Clause; built on each host at setup and never redistributed); no licence stated for the authors' trained forest, which is kept installed for comparison and used by no run by default; BSD-3-Clause for TAPE's code, no licence file for the UniRep weights it hosts.** Read 2026-11-05: `LICENSE` of the code repository is MIT ("Copyright (c) 2024 ekjotkaurm"; the GitHub API reports `MIT`, the paper's own licence (CC BY 4.0) covers the paper only); the `FunVFPred-GUI` repository, where the authors publish `rf_model.joblib` (1,343,417 bytes, the file their Streamlit app loads; it records scikit-learn 1.6.1) has no licence file and the API reports none, and the code repository has no release and no weights; the same authors trained it (the GUI's README: "Model development and core script creation: Ekjot Kaur") with the MIT repository's training script on its MIT-licensed data, which is the only basis for treating it as MIT-licensed, and it is not stated. TAPE: `LICENSE` is BSD-3-Clause (the GitHub API reports `BSD-3-Clause`); its README offers "Data, weights, and code" and the converted UniRep weights (`unirep-base-pytorch_model.bin`, 72,879,855 bytes, and `unirep-base-config.json`) are served from `s3.amazonaws.com/songlabdata` with no licence file; the original UniRep repository (churchlab/UniRep) declares none. **Flagged for decision 13's review.** | `funsuite funvfpred` and the `funvfpred` annotator run FunSuite's own driver (`funvfpred_driver.py`) in `funsuite-funvfpred`, which imports upstream's `predict_virulence.py` as a separate program of that environment; nothing of FunVFPred, its forest or TAPE is vendored or ported, and every file is downloaded by each user at setup (printed notice first), pinned by size and sha256, and not redistributed |
| geneML 1.3.2 (hexagonbio/geneML, tag `v1.3.2` = `3026e27caa26b55139e765bada1a729a5ff83391`, PyPI `geneml` 1.3.2 of 2026-10-27; Vader et al., bioRxiv 2026, doi:10.64898/2026.05.18.725946; T548, Gene Prediction) in `funsuite-geneml` (conda-forge python 3.13.18, TensorFlow 2.21.0 `cpu_py313*`, keras 3.15.1, numpy 2.5.4, numba 0.68.0, biopython 1.88; bioconda helperlibs 0.2.2; enlighten 1.14.1, psutil 7.2.2) | **GPL-3.0-only** (the `LICENSE` in the wheel is the GNU GPL version 3 text; the wheel's `License-Expression: GPL-3.0-only`; GitHub API `license: gpl-3.0`, read 2026-10-29). TensorFlow and Keras Apache-2.0, numba BSD-2-Clause, enlighten MPL-2.0, helperlibs GPL-3.0 (the environments' `conda-meta`, 2026-10-29). The trained model `geneml/models/geneML_default.keras` (3,146,286 bytes, sha256 `a9d45118c7b0...2fa1`) is a file of the GPL-3.0 wheel, byte-identical in 1.3.1 and 1.3.2 (both wheels compared on 2026-10-29) | the geneML runner (T549) starts `geneml <sequence> -o ... -p ...` from the helper env's `bin/` as its own process; FunSuite never imports it, so the GPL-3.0 does not reach the AGPL-3.0-or-later package; `geneml.post-deploy.sh` installs the wheel hash-checked (`--no-deps --require-hashes`); nothing of upstream is vendored |
| Tiberius v2.0.9 (Gaius-Augustus/Tiberius, tag `v2.0.9` = `2562badaba40f1fbaf76cb3046d09e6cab24aef5`; Gabriel et al., *Bioinformatics* 2024, doi:10.1093/bioinformatics/btae685; T548, Gene Prediction) in `funsuite-tiberius` (conda-forge python 3.12.16, TensorFlow 2.19.1 `cpu_py312*`, keras 3.15.1, numpy 2.5.4, pandas 3.1.0, biopython 1.88, requests, rich, pyyaml, pydantic; PyPI bricks2marble 0.1.3 and hidten 1.0.0) | **MIT** (`LICENSE` of the tag, "Copyright (c) 2023 Lars Gabriel"; `pyproject.toml` `license = "MIT"`; GitHub API `license: mit`, read 2026-10-29); bricks2marble and hidten MIT (PyPI `license_expression`). **The weight file has no stated licence** (section 3.4 and 7.5). TensorFlow and Keras Apache-2.0 (conda-meta) | the Tiberius runner (T550) starts `python -m tiberius.main --model <third_party/tiberius/fungi> ...` from the helper env as its own process; `tiberius.post-deploy.sh` installs the tag's source archive (86,013,179 bytes, sha256 `7a53c0f9...dfce1`), bricks2marble and hidten hash-checked (`--no-deps --no-build-isolation --require-hashes`); nothing of upstream is vendored |
| Vipsania 1.1.0 (gaius-augustus/vipsania, tag `v1.1.0` = `62a49aa1e2aa139ed09f2bfecd890720682bd0cd`; Krieg and Stanke, *bioRxiv* 2026, doi:10.64898/2026.08.26.747235; T555, Gene Prediction) in `funsuite-vipsania` (conda-forge python 3.12.16, TensorFlow 2.19.1 `cpu_py312*`, keras 3.15.1, numpy 2.5.4, pydantic 2.14.1, wandb 0.30.0; PyPI vipsania 1.1.0, bricks2marble 0.1.3 and hidten 1.0.0 wheels) | **MIT** (`LICENSE` of the tag and the wheel, "Copyright (c) 2026 Richard Krieg"; `pyproject.toml` `license = "MIT"`; GitHub API `license: mit`, read 2026-10-29); bricks2marble and hidten MIT (PyPI `license_expression`); wandb MIT, TensorFlow and Keras Apache-2.0 (conda-meta). **The model weights have no stated licence** (section 3.4 and 7.6) | the Vipsania runner (T555) starts `python -I -m vipsania annotate fh1kg88z ... --model_dir <third_party/vipsania>` from the helper env as its own process; `vipsania.post-deploy.sh` installs the three wheels (79,107, 63,984 and 66,354 bytes) hash-checked (`--no-deps --require-hashes`); nothing of upstream is vendored |
| Helixer v0.3.7 (weberlab-hhu/Helixer, tag `v0.3.7` = `d17bb496b8842542590644b2437798711c0125d5`) and HelixerPost v0.3.0 (usadellab/HelixerPost, tag `v0.3.0` = `77e77102d0ab8affa7046ffc3947e5a065d59fe0`; Holst et al., *Nature Methods* 2025, doi:10.1038/s41592-025-02939-1; T556, Gene Prediction) with GeenuFF v0.3.2 and dustdas v0.2, in `funsuite-helixer` (conda-forge python 3.10.14, TensorFlow 2.15.0 `cpu_py310*`, keras 2.15.0, HDF5 1.12.1, h5py 3.6.0, numpy 1.26.4, rust 1.99.1, coreutils 9.12, git 2.45.1; PyPI tensorflow-addons 0.23.0, keras-layer-normalization 0.16.0, SQLAlchemy 1.3.22) | **GPL-3.0** for Helixer, HelixerPost, GeenuFF and dustdas (the `LICENSE` of each repository, GitHub API `license: GPL-3.0`, read 2026-10-30; Helixer's `pyproject.toml` "GNU General Public License v3"), run **only as their own processes**: FunSuite imports none of it. HelixerPost's 43 crates (`cargo metadata` on the pinned `helixer_post.Cargo.lock`): MIT, Apache-2.0, BSD-3-Clause or ISC. tensorflow-addons and TensorFlow Apache-2.0, keras-layer-normalization MIT, SQLAlchemy MIT, h5py BSD-3-Clause, HDF5 the HDF Group's licence, coreutils GPL-3.0-or-later, git GPL-2.0-or-later / LGPL-2.1-or-later, rust MIT (conda-meta). The model is CC-BY-4.0 (section 3.4) | the Helixer runner (T556) starts `python -I <env>/bin/Helixer.py --model-filepath <third_party/helixer/fungi/fungi_v0.3_a_0100.h5> ...` from the helper env as its own process, which runs `helixer_post_bin` by name; `helixer.post-deploy.sh` installs the sources from hash-checked GitHub archives (Helixer 7,999,118 bytes, GeenuFF 117,654, dustdas 23,255; `--no-deps --require-hashes`) and compiles HelixerPost from its checked archive (546,712 bytes, sha256 `710aa75b...`) with `cargo build --release --locked`; nothing of upstream is vendored |
| ANNEVO v2.3.2 (xjtu-omics/ANNEVO, tag `v2.3.2` = `37bdd9aa62ddf24fa55941fb827061f7ed49ce53`; Zhang, Xu, Wang et al., *Nature Methods* 23:740-748, 2026, doi:10.1038/s41592-026-03036-7; T557, Gene Prediction) in `funsuite-annevo` (conda-forge python 3.10.22, pytorch 2.1.0 `cpu_generic_py310*`, numpy 1.26.4, h5py 3.14.0, pandas 2.3.3, tqdm 4.67.1, numba 0.65.1, biopython 1.88, torchmetrics 0.8.2, pydeprecate 0.3.2, bx-python 0.15.1; bioconda bcbio-gff 0.7.1) | **ANNEVO Non-Commercial License v1.0** (the `LICENSE` of the tag, sha256 `7be49b84...d456`, Copyright (c) 2025 Pengyu Zhang, Kai Ye and Xi'an Jiaotong University; read 2026-10-30): use "by academic institutions and non-profit organizations ... for non-commercial research purposes"; no commercial use "without prior written permission"; "Commercial entities ... must obtain a separate commercial license" (Pengyu Zhang, pengyuzhang@stu.xjtu.edu.cn, or Kai Ye, kaiye@xjtu.edu.cn); its definition of a commercial use includes contract research and fee-for-service activities. **Not open source** (the README says so) and not compatible with a commercial use of the suite: ANNEVO is installed by default after a notice printed before any download (the KOfam precedent, board decisions 61 and 65), `funsuite setup --skip annevo` opts out, and a build that bundled it would carry these terms. pytorch, numpy, pandas, h5py BSD-3-Clause, numba BSD-2-Clause, torchmetrics Apache-2.0, tqdm MPL-2.0 or MIT, bx-python and pydeprecate MIT, biopython and bcbio-gff the Biopython licence (conda-meta). **Flagged for decision 13's public-release review.** The Fungi model is part of the repository under the same licence (section 3.4) | the ANNEVO runner (T557) starts `python -I <third_party/annevo>/annotation.py -g ... -m <third_party/annevo>/saved_model/ANNEVO_Fungi.pt -l Fungi ...` from the helper env as its own process, which starts `prediction.py` and `decoding.py` with the same interpreter; the 13 files are downloaded by `funsuite setup` from `raw.githubusercontent.com/xjtu-omics/ANNEVO` at the pinned commit (size and sha256 each), never vendored or redistributed; FunSuite imports none of it |
| MetaEuk 7-bba0d80 (soedinglab/metaeuk, release of 2024-05-30, tag `7-bba0d80` = `bba0d801c0959d70de6735f0d6b8fff6dd4cab0a`; bioconda's `metaeuk` 7.bba0d80 build 2 in `funsuite-metaeuk`, T562, Gene Prediction; Levy Karin et al., *Microbiome* 8:48, 2020, doi:10.1186/s40168-020-00808-x) | **GPL-3.0** (`LICENCE.md` of the release; the bioconda recipe's `license: GPL-3`, `license_family: GPL`, read 2026-10-29). The release vendors a copy of MMseqs2 in `lib/mmseqs/` and builds it into the one GPL-3.0 binary | `funsuite setup --tools gene_evidence` runs `metaeuk createdb` over the light set and the partition, and the MetaEuk search (T563, `funsuite metaeuk`) starts the modules of `easy-predict` (`predictexons`, `reduceredundancy`, `unitesetstofasta`, `groupstoacc`) from the helper env's `bin/` as its own process; FunSuite never imports it, so the GPL-3.0 does not reach the AGPL-3.0-or-later package; the starfish toolkit keeps its own MetaEuk (6.a5d39d9) |
| TSEBRA 1.1.2.5 (Gaius-Augustus/TSEBRA, tag `v1.1.2.5` = `c87ba3a82df40953d2a9bc19f770b676ad389949`; bioconda's noarch `tsebra` 1.1.2.5 build pyhca03a8a_0 in `funsuite-tsebra`, T559, Gene Prediction; Gabriel et al., *BMC Bioinformatics* 22:566, 2021, doi:10.1186/s12859-021-04482-0) | **Artistic License 2.0** (`bin/LICENSE.txt` of the release, the README's *Licence* section "All source code, i.e. `bin/*.py` are under the Artistic License", bioconda's `license: Artistic-2.0`, read 2026-10-30). GitHub's licence detector reports none, because there is no top-level LICENSE file | the strategy `combined` starts `tsebra.py` from the helper env's `bin/` as its own process; FunSuite imports none of it. Its `best_by_compleasm.py` is not used |
| EVidenceModeler 2.1.0 (EVidenceModeler/EVidenceModeler, tag `EVidenceModeler-v2.1.0` = `8eb4fec90f1c01c8e8f97ebb0e745bd9832634fa`; bioconda's `evidencemodeler` 2.1.0 build h28ef24b_5 in `funsuite-evm`, T559, Gene Prediction; Haas et al., *Genome Biology* 9:R7, 2008, doi:10.1186/gb-2008-9-1-r7) | **BSD-3-Clause** (`LICENSE.txt` of the release, "Copyright (c) 2008, Brian Haas"; bioconda's `license: BSD-3-Clause`, read 2026-10-30). Perl and its modules from conda-forge (Perl dual licence) | the strategy `combined_evm` starts the programs of `EvmUtils/` from the helper env as their own processes; its command list is run with `xargs -P` (the package's `plugins/ParaFly` is a Linux ELF on osx-arm64; it is not used). FunSuite imports none of it |
| miniprot 0.18-r281 (lh3/miniprot, tag `v0.18` of 2025-07-11 = `671db243f964a68bd724af11cd9964d840f29c43`; bioconda's `miniprot` 0.18 build hba9b596_0 in `funsuite-miniprot`, T558, Gene Prediction; Li, *Bioinformatics* 39(1):btad014, 2023, doi:10.1093/bioinformatics/btad014) | **MIT** (`LICENSE.txt` of the release: "The MIT License, Copyright (c) 2022- Dana-Farber Cancer Institute"; the bioconda recipe's `license: MIT`, read 2026-10-30) | `funsuite miniprot` starts `miniprot -d` and `miniprot --gff` (the alignment of the light set and of the OrthoDB proteins MetaEuk selected to the one sequence) from the helper env's `bin/` as its own process; FunSuite imports none of it. The OrthoDB records it aligns are the CC-BY-4.0 partition's, extracted by id and kept verbatim in `evidence/miniprot_orthodb_proteins.faa` |
| minimap2 2.31 (lh3/minimap2; bioconda's `minimap2` 2.31 build h6bd33b9_0 in `funsuite-minimap2`, T564, Gene Prediction; Li, *Bioinformatics* 34:3094, 2018, doi:10.1093/bioinformatics/bty191) and GenomeTools 1.6.6 (genometools.org; bioconda's `genometools-genometools` 1.6.6 in the same env; Gremme et al., *IEEE/ACM TCBB* 10:645, 2013, doi:10.1109/TCBB.2013.68) | **MIT** (minimap2: `LICENSE.txt` of the conda package, read 2026-10-30); **ISC** (GenomeTools: `LICENSE` of the conda package: "released under the following ISC license ... functionally equivalent to a two-term BSD", except `src/core/msort`, `src/core/yarandom` and `src/external/*`, read 2026-10-30) | `funsuite host-models` and `funsuite gene-prediction --use-host-models` start `minimap2` (the placement of the input on the host assembly) and `gt gff3validator` (the check of the lifted models' GFF3) as their own processes; FunSuite imports neither |

### 3.4 Clones, weights and databases fetched at setup (never shipped)

| Asset | Licence / terms (source) |
| --- | --- |
| starfish clone (`37a0544`), incl. the two `db/` assets | AGPL-3.0-or-later |
| CASSIS and SMIPS clones | GPL-3.0-or-later |
| BGC_annotation clone | **no licence** |
| BGC-MAC / BGC-MAP checkpoints (Zenodo 10.5281/zenodo.20688675) | CC BY 4.0 (Zenodo record metadata) |
| ESM-2 650M weights (Zenodo 10.5281/zenodo.7566741; `dl.fbaipublicfiles.com`) and `facebook/esm2_t33_650M_UR50D` (`08e4846`) | MIT (Zenodo record; Hugging Face model card) |
| BGC-Finder clone (`873bd12`) | **no licence** |
| CoreFinder classifier `KangHuggingface/BGC-Finder` (`3fd913a`) | MIT (model card at that revision) |
| f-BGM clone + figshare 10.6084/m9.figshare.29396423.v1 | MIT (clone `LICENSE`; figshare record) |
| MASPR clone, model and `adomain_context_training_data.tsv` (Stachelhaus-NN table, T72) | **no licence** |
| NP-Classifier clone (`78e52f1`, T191) | MIT (`LICENSE` at that commit) |
| NP-Classifier models: `NP_classifier_{class,pathway,superclass}_V1.hdf5` from Zenodo record 5068687 (`model.zip`, md5 `7f5cf472aa970afd525267c595baf733`, sha256 `6f0b6ae5...5db4`; DOI 10.26434/chemrxiv.12885494.v1; T191) | **CC BY 4.0** in the Zenodo record's own metadata (`license: cc-by-4.0`, creator Hyunwoo Kim, read from the Zenodo API on 2026-10-06); the NP-Classifier README says "all data, models, and ontology are licensed as CC0": the two differ, the stricter (attribution) is observed by citing Kim et al. 2021, and the files are downloaded for the user at setup and never shipped, committed or repackaged |
| PARAS / PARASECT models: `model.paras.gz`, `all_substrates_model.paras.gz`, `model.parasect.gz`, `bacterial_model.parasect.gz` and `model_metadata.txt` from Zenodo record 18682178 (DOI 10.5281/zenodo.18682178, "PARAS and PARASECT models (scikit-learn v1.8.0)", created 2026-02-18; sha256 and sizes in `src/funsuite_bgc_np/paras.py` and `docs/chemical_structure.md` section 4.3b; T232) | **CC BY 4.0** (the record's metadata `license: cc-by-4.0`, read from the Zenodo API on 2026-10-16, and the repository README: "models ... CC BY 4.0"); `funsuite setup --tools paras` downloads them for the user (size, md5 and sha256-checked) and FunSuite never ships, commits or repackages them. Cite Terlouw et al. 2026 wherever the substrates they produce are published |
| `pfam_biosynthetic.txt` (Fungal_ICSBGCs `dd5d13e`) | **no licence** |
| antiSMASH databases (`download-antismash-databases`: Pfam 35.0, KnownClusterBlast 4.0, ClusterBlast, ClusterCompare, CompaRiPPson, MITE, NRPS/PKS models, Resfams, TIGRFAMs) | Pfam CC0 1.0 (InterPro documentation, "License"); KnownClusterBlast / ClusterCompare are built from MIBiG, CC BY 4.0; the others were not checked individually in T65. **Resfams** (the Dantas Lab's 123 bacterial clinical-AMR profiles, Gibson et al. 2014): its licence terms could not be read from a primary source (`docs/remediation/claude_science_pack_2026-11-04/evidence/resistance_review.md` §11; antiSMASH ships it with its own database download, and the header of its `resistance.py` credits http://www.dantaslab.org/resfams as the supplier). Since T690 `antismash_harvest` reads the profile name, accession (`RF0007`), description and GA cut-offs of each profile that fired from the user's own installed copy and writes them into its `bacterial_amr_model_hit` evidence rows (a few lines per fired profile, never the file or its models); nothing is downloaded, vendored or redistributed by FunSuite; flagged for decision 13's review |
| `PF05141.hmm` (from that Pfam, or the InterPro API) | CC0 1.0 |
| `third_party/refhits/` (T270: the characterized references of `reference_homology`, built at setup from MIBiG 4.0, Zenodo 10.5281/zenodo.14835872; MITE 1.32, Zenodo 10.5281/zenodo.23469341; UniProtKB/Swiss-Prot release 2026_03's fungal division; FunBGCs, `funbgcex/data/proteins.csv` of `ydmatsd/funbgcex` at commit `654b43f`; every file size- and sha256-pinned, the downloads deleted once built) | MIBiG CC BY 4.0 (record metadata, site footer); MITE **CC0 1.0** (record metadata, `LICENSE` and README of `mite-standard/mite_data`, read 2026-10-20); Swiss-Prot CC BY 4.0; FunBGCs **MIT** (the `LICENSE` of `ydmatsd/funbgcex` and of `ydmatsd/funbgcex-data`, read 2026-10-20; the FunBGCs site, http://staffweb1.cityu.edu.hk/ymatsuda/funbgcs/, and its Zenodo deposit 10.5281/zenodo.8126803, `other-open`, state no licence of their own; card T336 asks the user to confirm) |
| `third_party/eggnog/` (T271: the eggNOG 7 data of eggNOG-mapper's release `emapper-3.0`, fetched at setup by upstream's `download_eggnog_data.py` from `data.cgmlab.org/eggnog-mapper/emapper-3.0/data/`, every file size- and sha256-pinned: `eggnog.db` and its two caches, `eggnog_proteins.dmnd`, `eggnog.taxa.db` and its traversal cache, `go-basic.obo`) | eggNOG 7 data: **no licence stated** (checked 2026-10-20: eggnogdb.org, its downloads and documentation pages, the data server's listing and the eggNOG 7 paper, Hernández-Plaza et al., Nucleic Acids Res. 2026, 54:D402, PMC12807745, whose data-availability statement says only that "All data are available through web queries and as bulk downloads"; the article itself is CC BY 4.0). The eggNOG 5 data were CC BY-NC 4.0 (the `LICENSE` string of eggNOG-mapper's own `common.py` still says so of "eggNOG v5.0 data"), and eggNOG 7 integrates KEGG (July 2024), UniProt, COG (2024) and BiGG cross-references (the paper's Methods): KEGG's terms restrict redistribution of KEGG data. Never shipped or redistributed; flagged for the AGPL-3.0 public-release review (decision 13). Since T594 setup also derives `eggnog_proteins.fungi.dmnd` from `eggnog_proteins.dmnd`, `eggnog.db` and `eggnog.taxa.db` (`eggnog_fungi.py`: the 7,004,677 proteins eggNOG 7 places under Fungi, on the user's machine, nothing downloaded): a subset of the same data, so the same open question, never shipped or redistributed. `go-basic.obo` is the Gene Ontology's, CC BY 4.0 |
| `third_party/kofamscan/` (T492, decision 58: the KOfam profile HMMs (`profiles/K*.hmm`, 28,000 of them, and the `.hal` lists) and `ko_list` of the dated KOfam release `archives/2026-09-01`, downloaded at setup from `www.genome.jp/ftp/db/kofam/archives/2026-09-01/` (`profiles.tar.gz`, 1.5 GB, and `ko_list.gz`), each archive size- and sha256-pinned and deleted once unpacked, the profile directory pinned by the sha256 of its names and sizes) | **KEGG data, copyrighted by Kanehisa Laboratories** (verified 2026-10-28). The KOfam `README` (https://www.genome.jp/ftp/db/kofam/README, last updated 2026-10-16) says of the files: "KEGG Orthology (KO) definitions ('ko_list.gz') are provided by KEGG and are copyrighted by Kanehisa Laboratories. Academic and non-academic use of KEGG data is subject to the applicable KEGG licensing terms. Commercial users are required to obtain appropriate authorization from KEGG." KEGG's Copyright and Disclaimer page (https://www.kegg.jp/kegg/legal.html, updated 2024-10-01) says "Academic users may freely use the KEGG website" and "Non-academic use of KEGG requires a commercial license"; the KEGG FTP subscription it mentions is for KEGG's own FTP site, not for GenomeNet's public KOfam directory, which asks for no registration and no agreement. KofamScan's own README repeats that the KO list is not covered by its MIT licence. The profiles are built from KEGG GENES sequences. Nothing forbids an academic user from downloading them, which GenomeNet publishes the directory for, and a commercial user needs KEGG's authorization: `funsuite setup --tools kofamscan` prints that sentence before it downloads. Never shipped or redistributed (the test fixture holds no KEGG data); **flagged for the AGPL-3.0 public-release review (decision 13), which stays open. The user decided on 2026-10-29 (board decision 61, card T500, option A) that the download stays a default of `funsuite setup` with this notice printed before it**, not an opt-in from the user's own copy (the pattern of SignalP 6, decision 40): a commercial user who runs setup is told and is responsible for KEGG's authorization |
| `third_party/dbcan/` (T272: the four CAZyme databases of run_dbcan 5.2.9's pinned release `db_v5-2-9_5-5-2026`, fetched at setup by upstream's own `run_dbcan database --aws_s3 --no-cgc` from `dbcan.s3.us-west-2.amazonaws.com`, every file size- and sha256-pinned: `CAZy.dmnd`, `dbCAN.hmm` (HMMdb V14), `dbCAN-sub.hmm`, `fam-substrate-mapping.tsv`) | dbCAN databases: **no licence stated** (checked 2026-10-21: the dbCAN site's pages, whose footer says "Copyright 2012-now © YIN LAB, UNL. All rights reserved."; its download area and README; the S3 release; the run_dbcan repository; the dbCAN3 paper, Zheng et al., Nucleic Acids Res. 2023, 51:W115, PMC10320055, whose data-availability statement says "All the data are free available online at https://bcb.unl.edu/dbCAN2/"; the article itself is CC BY-NC 4.0). They are built from CAZy, which states no licence either (cazy.org: "© Copyright 1998-2026" AFMB, CNRS, Aix-Marseille Université, INRAE, and its "Citing CAZy" page asks to cite Drula et al. 2022; a CC BY-NC-SA 2.5 badge on sciencegateways.org's listing of CAZy belongs to that listing, not to CAZy). Nothing forbids downloading and using them, which run_dbcan's own `database` command exists to do, and nothing grants redistribution: downloaded at setup for the user's own use, never shipped or redistributed; flagged for the AGPL-3.0 public-release review (decision 13); card T338 asks the user to confirm this reading |
| `third_party/cupp/` (T339: the CUPP 2023 release's two x86_64 binaries, its 2023.1 library and meta file, readme and licence texts, from `CUPP_2023.tar.gz` of Zenodo record 23248714, the archive checked against its size, Zenodo's md5 and a pinned sha256, every installed file size- and sha256-pinned) | **CC BY 4.0** (the Zenodo record's metadata, read 2026-10-21; the archive's MIT, Apache-2.0 and MPL-2.0 texts cover the binary's dependencies, its readme says): use and redistribution with attribution. Downloaded at setup, never shipped in the package; the test fixture holds CUPP's output for thirteen proteins only |
| `third_party/contp/` (T540: ten files of the pinned commit of Wonka1999/ConTP, `LICENSE`, `model/ConTP.py`, the two 5.7 MB checkpoints `ckpt/lightning_logs/{substrate,tc}/checkpoints/last.ckpt`, the class prototypes and selected-class tables of `temp/inference_{substrate,tc}/` and the label maps `data/{substrate,tc}_mapping.csv`, each pinned by size and sha256 in `src/funsuite_bgc_np/contp.py`; `funsuite_contp_manifest.json`), and ESM-2 650M in torch's hub cache (the two files MASPR and BGC-MAC/BGC-MAP read) | ConTP: the "ConTP Research and Non-Commercial License" (see §3.3): commercial use is not permitted without the copyright holder's authorisation. Downloaded at setup after a printed notice, never redistributed; `NOTICE` carries the attribution. Flagged for decision 13's review |
| `third_party/hitec/` (T471: `model.ckpt`, the `v2.0.0` release asset of datax-lab/HIT-EC, 445,155,959 bytes, sha256 `f9e84975d7e0...9da8`, and `code/`, four files of the tag's source archive: `model/model.py`, `utils/tokenizer.pickle`, `utils/label_encoder.pkl` and the `LICENSE`, each pinned by size and sha256 in `src/funsuite_bgc_np/hitec.py`; `funsuite_hitec_manifest.json`) | HIT-EC: code MIT (see §3.3); the weights state no licence of their own and are taken to come under the repository's MIT licence (its README). Downloaded at setup, never redistributed; `NOTICE` carries the attribution |
| `third_party/effectorp/` (T682, board decision 79: 97 files of the source archive of commit `157a99d54c` of JanaSperschneider/EffectorP-3.0 (66,917,368 bytes, sha256 `b2219812660b...a5ea5b`): `EffectorP.py`, `functions.py`, the 90 WEKA `.model` files they name, `Effectors.fasta`, `LICENCE.txt`, `COPYING.txt`, and `weka-3-8-4/weka.jar` and `weka-3-8-4/COPYING` out of the WEKA 3.8.4 zip the repository ships (55,903,656 bytes, sha256 `d44a972c03c3...6d6813`), each pinned by size and sha256 in `src/funsuite_bgc_np/resources/effectorp/effectorp_files.tsv`; `funsuite_effectorp_manifest.json`) | EffectorP: GPL-3.0-or-later with CSIRO's clause-7 terms; WEKA: GNU GPL (see §3.3). Downloaded at setup, never redistributed; the licence files are kept beside the program; `NOTICE` carries the attribution |
| `third_party/funvfpred/` (T683, board decision 79; T715, decision 81: twelve pinned files, 90 MB, and the forest FunSuite retrains from `training/` (`model/rf_model_retrained.joblib`, MIT, recorded with its sha256 and provenance in the manifest). The first five files, 74 MB: `code/predict_virulence.py` and `code/LICENSE` (commit `1909ded170` of ekjotkaurm/FunVFPred), `model/rf_model.joblib` (commit `c3baf5d739` of ekjotkaurm/FunVFPred-GUI) and `unirep/unirep-base-config.json` and `unirep/unirep-base-pytorch_model.bin` (`s3.amazonaws.com/songlabdata`, TAPE's files for `babbler-1900`), each pinned by size and sha256 in `src/funsuite_bgc_np/resources/funvfpred/funvfpred_files.tsv`; `funsuite_funvfpred_manifest.json`) | FunVFPred code: MIT; the forest: no licence stated; UniRep weights: hosted by TAPE (BSD-3-Clause), no licence file (see §3.3). Downloaded at setup, never redistributed; `NOTICE` carries the attribution; flagged for decision 13's review |
| `third_party/tiberius/` (T548, Gene Prediction: the members of the `fungi` model's `fungi.tar.gz` (29,803,826 bytes, sha256 `4a309a63...0e20`, served by bioinf.uni-greifswald.de, `Last-Modified` 2026-02-08), installed under `fungi/`: `weights.h5` (32,204,736 bytes, sha256 `b8be8c45...8e88`), `model_config.json` and `model_layers.json`; the tag's `model_cfg/fungi.yaml` and `LICENSE`, fetched from the pinned commit; each pinned by size and sha256 in `src/funsuite_bgc_np/gene_prediction/tiberius.py`; `funsuite_tiberius_manifest.json`) | Tiberius: code MIT (see §3.3). **No licence is stated for the weights**: the archive holds no licence file, and `model_cfg/fungi.yaml` ("Fungi training weights trained by Katharina Hoff"), `model_cfg/README.md` and the repository README name none (all read at the tag, 2026-10-29); the repository's MIT licence is not assumed to cover them. Downloaded at setup after a printed notice, never redistributed; flagged for decision 13's review; a question to the authors is drafted in section 7.5 and not sent. `NOTICE` carries the attribution |
| `third_party/vipsania/` (T555, Gene Prediction: the two files of the `fh1kg88z` model folder (the clade Fungi of the authors' `versions.json`), installed under `fh1kg88z/`: `latest_checkpoint.weights.h5` (100,848,920 bytes, sha256 `c317ee1b...a51c`, served by bioinf.uni-greifswald.de, `Last-Modified` 2026-05-11) and `config.json` (8,199 bytes, sha256 `aea10aa2...8b48e6`, 2026-08-19); each pinned by size and sha256 in `src/funsuite_bgc_np/gene_prediction/vipsania.py`; `funsuite_vipsania_manifest.json`) | Vipsania: code MIT. **No licence is stated for the model**: the model folder holds no licence file, and the README, the docs and the server's model directory (no listing: 403) name none (all read at the tag and on the server, 2026-10-29); the repository's MIT licence is not assumed to cover the weights. Downloaded at setup after a printed notice, never redistributed; flagged for decision 13's review; a question to the authors is drafted in section 7.6 and not sent. `NOTICE` carries the attribution |
| `third_party/helixer/` (T556, Gene Prediction: `fungi/fungi_v0.3_a_0100.h5`, the model of Zenodo record 10836346 ("Helixer - ab initio Prediction of Primary Eukaryotic Gene Models Combining Deep Learning and a Hidden Markov Model. Trained models", v0.3, 2024-03-19), 25,089,032 bytes, sha256 `8771f071...2cf` (md5 `c62d9615...`, as Zenodo states); pinned by size and sha256 in `src/funsuite_bgc_np/gene_prediction/helixer.py`; `funsuite_helixer_manifest.json`) | **CC-BY-4.0** (Zenodo record metadata, read 2026-10-30): the Helixer authors must be credited, which `NOTICE` and the run record (model name and sha256) do. Downloaded at setup, never redistributed |
| `third_party/annevo/` (T557, Gene Prediction: the 13 files of ANNEVO v2.3.2 at commit `37bdd9aa62`: `annotation.py`, `decoding.py`, `prediction.py`, `datamodule/data_load.py`, `model/ANNEVO_plant.py`, `model/ANNEVO_seq.py`, `src/HMM.py`, `src/__init__.py`, `src/gene_decoding.py`, `src/predict_nucleotide.py`, `src/utils.py`, `LICENSE` and `saved_model/ANNEVO_Fungi.pt` (58,562,884 bytes, sha256 `bb0fa9fe...0262`), each pinned by size and sha256 in `src/funsuite_bgc_np/gene_prediction/annevo.py`; `funsuite_annevo_manifest.json`, and `funsuite_annevo_opted_out.json` after `funsuite setup --skip annevo`) | **ANNEVO Non-Commercial License v1.0** (section 3.3; the repository's `LICENSE` covers the model file as well, the README states no other terms for the weights). Downloaded at setup after a printed notice, never redistributed; flagged for decision 13's review |
| `third_party/orthodb/` (T562, Gene Prediction: `v13.0/Pezizomycotina_odb13.fa`, 16,547,483 proteins of 1,425 Pezizomycotina organisms, 8,269,117,541 bytes, md5 `b5c7a3ed8ab185401e76dc6c11089494`, selected at setup from the official `odb13v0_aa_fasta.gz` (39,201,798,719 bytes, md5 `845271a4638ac3ca784c568af19a8e21`, streamed and never stored unless `--keep-source`), with OrthoDB's `odb13v0_species.tab.gz`, `odb13v0_levels.tab.gz`, `odb13v0_level2species.tab.gz` and `README.txt`, each pinned by size and md5 in `src/funsuite_bgc_np/gene_prediction/evidence_sets.py`; `funsuite_orthodb_manifest.json`) | OrthoDB: **CC-BY-4.0** (the OrthoDB site and the release's README; Tegenfeldt et al., *Nucleic Acids Research* 53(D1):D516-D522, 2025, doi:10.1093/nar/gkae987). Attribution required when the partition or a result drawn from it is redistributed; FunSuite downloads it at setup and ships no sequence. The selection rule follows tomasbruna/orthodb-clades `selectClade.py` (commit `3163c23`), which states no licence: only the rule is used, reimplemented (`NOTICE`) |
| `third_party/gene_evidence/` (T562, Gene Prediction: `light_set.faa` and `light_set.tsv`, exported at setup from the `refhits` databases (Swiss-Prot Fungi 2026_03 whole; the MIBiG 5.0rc1 proteins whose entry's taxon is in Ascomycota, taxid 4890, by the pinned NCBI Taxonomy), and `metaeuk/targetDB*`, the MetaEuk database over the light set and the partition; `funsuite_gene_evidence_manifest.json`) | UniProtKB: CC BY 4.0; MIBiG: as the `third_party/refhits/` row records it (CC BY 4.0 for 4.0; the 5.0rc1 archive states none of its own); the partition: CC-BY-4.0 (above). Derived files, built at setup, never shipped |
| `third_party/merops/` (T273: `merops.faa`, `merops.refs.tsv` and `merops.dmnd`, built at setup from MEROPS 12.5's `meropsscan.lib` (the peptidase and inhibitor units of the family type examples and holotypes) and `database_files/family.sql` of `ftp.ebi.ac.uk/pub/databases/merops/current_release/`, both size- and sha256-pinned, the downloads deleted once built) | MEROPS: **GNU Library General Public License**, no version stated (verified 2026-10-21: the MEROPS site's *Availability* page, linked from every page as its "Terms of use": "The MEROPS database is is [sic] provided under the terms of the GNU Library General Public License and the complete content of the database is referred to as the 'Library'", the link going to https://www.gnu.org/copyleft/lgpl.html, which serves LGPL-3.0 today, while the name is the title of version 2 of 1991; the files carry no header of their own). EMBL-EBI's terms of use (https://www.ebi.ac.uk/about/terms-of-use) place "no additional restrictions on the use or redistribution of the data available via its Data Resources and Tools other than those provided by the original data owners" and expect attribution. The licence permits downloading, using and redistributing the data under its terms (a copy of the licence and the notice with what is conveyed): FunSuite downloads it at setup, and the test fixture keeps 37 units with the notice and the licence's text (`tests/fixtures/annotation/merops/COPYING.LIB`). A copyleft licence on data that an AGPL-3.0-or-later package searches (LGPL-2.0 §3 and LGPL-3.0 both lead to the GPL, combinable with AGPL-3.0 under its §13) is flagged for decision 13's review. Cite Rawlings et al. 2018, Nucleic Acids Res. 46:D624, doi:10.1093/nar/gkx1134 |
| `third_party/tcdb/` (T274: `tcdb.faa`, `tcdb.refs.tsv`, `tcdb.dmnd` and the benchmark copy `tcdb_benchmark.faa` / `.dmnd`, built at setup from four downloads of www.tcdb.org as served on 2026-11-04 (T665; the FASTA is byte for byte the one served on 2026-10-21): the FASTA of every protein `/public/tcdb` and the tables `families.py`, `getSubstrates.py` and `browse.php`, pinned by size and sha256 (TCDB has no numbered release), the downloads deleted once built) | TCDB: the one licence tcdb.org states, in the footer of every page (verified 2026-10-21 on the home, download, FAQ, About and help pages, and again 2026-11-04 on the home and download pages): "The text of this website is available for modification and reuse under the terms of the **Creative Commons Attribution-Sharealike 3.0 Unported License** and the **GNU Free Documentation License**". The downloads carry no header of their own; the TCDB 2021 update (Nucleic Acids Res. 49:D461, an open-access article under CC BY 4.0) calls TCDB "a freely accessible reference resource" and names tcdb.org as its data availability. Nothing forbids downloading and using the files (the download page exists for it); read as the site's terms, CC BY-SA 3.0 lets them be reused and shared with attribution under the same licence: FunSuite downloads them at setup, the test fixture keeps 91 records and 149 table and page lines with the attribution, and the maintainers keep the four pinned files, unmodified, with this attribution and licence in the Zenodo record of the pinned data (10.5281/zenodo.23954803, published 2026-11-04; T665 prepared it) so that a new installation can build the pinned snapshot once tcdb.org has changed (T673: setup reads a file from the record only when tcdb.org fails or serves other bytes; the record is published by the maintainers, not by the package). The record's licence field says CC BY 4.0 for the record as a whole; the TCDB files in it keep the licence tcdb.org states (above), which the record's README says file by file. Whether the footer covers the data as well as the text is TCDB's to say: flagged for decision 13's review (a share-alike licence on data an AGPL-3.0-or-later package searches). Cite Saier et al. 2021, Nucleic Acids Res. 49:D461, doi:10.1093/nar/gkaa1004 |
| `third_party/phibase/` (T678, board decision 79: `phibase.faa`, `phibase_plant.faa`, `phibase_animal.faa` and their `.dmnd`, `phibase.refs.tsv`, `phibase.skipped.tsv`, `manifest.json` and `cache/`, built at setup from three files of `github.com/PHI-base/data` at commit `d1170ed3e2ba59237fc797a3dd506c72b85809a8` (tag `PHIbase_release_v4.19`: `releases/phi-base_v4-19_2026-02-27.csv`, `releases/phi-base_current.fas` and `LICENSE`, each size- and sha256-pinned and kept in `cache/downloads/`) and from UniProt (`rest.uniprot.org`, at setup only) for the sequences the FASTA lacks, the raw answers kept in `cache/uniprot/`) | PHI-base: **CC BY 4.0**. The repository's `LICENSE` is the Creative Commons Attribution 4.0 International text (18,650 bytes, sha256 `7e7170e3...`) and GitHub's licence field of the repository reads `CC-BY-4.0` (both read 2026-11-04). Downloaded at setup for the user's own use, with the `LICENSE` kept beside the data, and never shipped in the package; the databases are restructured copies (the interactions regrouped by protein with the NCBI Taxonomy's pathogen group and host kingdom added), with the attribution in `NOTICE` and in the manifest. UniProt: CC BY 4.0 (https://www.uniprot.org/help/license). CC BY 4.0 is compatible with AGPL-3.0-or-later as data a program reads. Cite Urban et al. 2025, *Nucleic Acids Res.* 53(D1):D826-D838, doi:10.1093/nar/gkae1084 (and doi:10.1093/nar/gkz904, doi:10.1093/nar/gkab1037) |
| `third_party/catalytic_integrity/pfam_rules.hmm` (T277, T334, T365: the 27 Pfam 38.2 models of the catalytic-site rules, copied at setup from the InterProScan install's `data/pfam/38.2/pfam_a.hmm`, nothing downloaded) | CC0 1.0 |
| `third_party/taxdump/` (T458: `taxonomy.sqlite`, a lineage and name index built at setup from `nodes.dmp`, `names.dmp`, `merged.dmp` and `delnodes.dmp` of `taxdmp_2026-10-01.zip`, NCBI's monthly archive at `ftp.ncbi.nlm.nih.gov/pub/taxonomy/taxdump_archive/`, size- and sha256-pinned, the archive deleted once built, and `manifest.json`) | NCBI Taxonomy: no licence of its own and no restriction stated: NCBI's *Website and Data Usage Policies*, section *Molecular Data Usage* (https://www.ncbi.nlm.nih.gov/home/about/policies/, read 2026-10-28), says "NCBI itself places no restrictions on the use or distribution of the data contained therein. Nor do we accept data when the submitter has requested restrictions on reuse or redistribution. However, some submitters of the original data (or the country of origin of such data) may claim patent, copyright, or other intellectual property rights in all or a portion of the data (that has been submitted). NCBI is not in a position to assess the validity of such claims"; the same page puts information created by the US government in the public domain with a request for acknowledgment. The dump's files and its `readme.txt` carry no header; the archive listing publishes no md5 or licence. Downloaded at setup for the user's own use and never shipped; the test fixture is synthetic (invented taxa), so nothing of NCBI is committed. Cite Schoch et al. 2020, *Database* 2020:baaa062, doi:10.1093/database/baaa062 |
| `third_party/enzyme/` (T489: `enzyme.dat` and `enzclass.txt`, ExPASy ENZYME's release of 04-Nov-2026, from `ftp.expasy.org/databases/enzyme/`, each size- and sha256-pinned, installed byte for byte, and `manifest.json`) | ExPASy ENZYME, SIB Swiss Institute of Bioinformatics: **CC BY 4.0**. `enzyme.get` and the `README` of the download directory say "Copyrighted by the SIB Swiss Institute of Bioinformatics and distributed under the Creative Commons Attribution (CC BY 4.0) License"; the `CC` header of `enzyme.dat` and of `enzclass.txt` repeats it, and the Expasy resource page (https://www.expasy.org/resources/enzyme) says it is under a Creative Commons Attribution International licence (all read 2026-10-28, and again 2026-11-04 with `enzuser.txt`; `funsuite setup` refuses a download whose `enzyme.dat` header no longer states it). Downloaded at setup for the user's own use and never shipped in the package, with the attribution in `NOTICE`. CC BY 4.0 allows redistribution with attribution, and the maintainers keep the two pinned files, unmodified, with that attribution, in version 2 of the Zenodo record of the pinned data (10.5281/zenodo.24010963), which setup falls back to when ExPASy fails or serves another release (T495 part 1, T673; ExPASy published release 04-Nov-2026 on 2026-11-04 and T751 moved the pin to it on 2026-11-07). The unit-test fixture `tests/enzyme_testkit.py` is a synthetic release (invented records in ENZYME's format that borrow a few of its names), so nothing of ENZYME is committed. Cite Bairoch A. 2000, The ENZYME database in 2000, *Nucleic Acids Res.* 28:304-305 (`enzuser.txt`'s request), doi:10.1093/nar/28.1.304 |
| `third_party/go/` (T483: `go-basic.obo`, the Gene Ontology Consortium's release 2026-08-05 (data-version `releases/2026-07-26`), from `release.geneontology.org/2026-08-05/ontology/`, size- and sha256-pinned, installed byte for byte, and `manifest.json`) | Gene Ontology Consortium: **CC BY 4.0**. GO's citation policy (https://geneontology.org/docs/go-citation-policy/, section *License*, read 2026-10-29) says "Gene Ontology Consortium data and data products are licensed under the Creative Commons Attribution 4.0 Unported License", and the header of `go-basic.obo` carries `property_value: terms:license http://creativecommons.org/licenses/by/4.0/` (`funsuite setup` refuses a download whose header no longer states it). Downloaded at setup for the user's own use and never shipped, with the attribution in `NOTICE`. **The one exception is the unit-test fixture** `tests/fixtures/go/go-basic.excerpt.obo`: 181 stanzas of that file copied unchanged (with its header, which names the licence), so it is GO data redistributed under CC BY 4.0 with the notice of `NOTICE` and `tests/fixtures/go/README.md`. Cite Ashburner M et al. 2000, *Nat. Genet.* 25:25-29, doi:10.1038/75556, and The Gene Ontology Consortium 2023, *Genetics* 224:iyad031, doi:10.1093/genetics/iyad031, naming the release |
| `third_party/busco_lineages/` (T691, the resistance submodule's duplicated-core-gene criterion: the eight BUSCO odb12.2 lineage datasets `fungi_odb12.2`, `ascomycota_odb12.2`, `basidiomycota_odb12.2`, `eurotiomycetes_odb12.2`, `sordariomycetes_odb12.2`, `dothideomycetes_odb12.2`, `leotiomycetes_odb12.2` and `agaricales_odb12.2` (T701, decision 80), the version 2026-05-13 of each, from `busco-data.ezlab.org/v6/data/lineages/<name>.2026-05-13.tar.gz`, 6.06 GB downloaded and 5.5 GB kept (12.1 GB unpacked), pinned by the md5 of the server's `file_versions.tsv` and by size, sha256 and the digests of the kept files in `src/funsuite_bgc_np/resources/busco/lineages.yaml`; the archive is checked whole and only the members the package reads (`hmms/*.hmm`, `scores_cutoff`, `lengths_cutoff`, `dataset.cfg`, `links_to_ODB12.2.txt`) are written under `lineages/<name>/`, each as the archive holds it, with `manifest.json`) | The BUSCO / OrthoDB authors (Zdobnov lab, SIB and University of Geneva): **CC BY-ND 4.0** (Creative Commons Attribution-NoDerivatives 4.0 International). Verified 2026-11-04 from three sources: the data server's own `busco-data.ezlab.org/v6/data/LICENSE` ("This work is licensed under the Creative Commons Attribution-NoDerivatives 4.0 International License"), busco.ezlab.org ("The BUSCO datasets are licensed under the Creative Commons Attribution-NoDerivatives 4.0 International License"; the software is MIT) and the AWS Open Data registry (registry.opendata.aws/busco-data, `arn:aws:s3:::busco-data`: the same licence, and "Any use of these datasets for analyses in a publication or product must include the citation of the corresponding paper"). **The ND term decides how the data are handled:** the licence allows copying and redistributing the material unmodified with attribution but not distributing a modified copy, so FunSuite installs the datasets unchanged (the installer refuses any difference from the pinned digests, never rewrites a member and keeps the archive's own paths, BUSCO's offline layout; **extracting a subset of the members to the user's own disk, as T701's lean install does, edits, recombines and distributes nothing: every member kept is the archive's member byte for byte, and the members left out are simply not written**), never ships them (the package carries the pins only; the tests use synthetic datasets of four markers) and builds nothing from them that it would distribute. Downloaded for the user at setup and never shipped. Not an open licence in the AGPL sense, but it restricts only redistribution, which FunSuite does not do; flagged for decision 13's public-release review all the same. Attribution and the required citation (Tegenfeldt et al., *Nucleic Acids Res.* 53(D1):D516, 2025, doi:10.1093/nar/gkae987) are in `NOTICE` and in the manifest. The profiles are HMMER3 files written by HMMER 3.4 and are read by pyhmmer (BSD-3-Clause) in process: no new environment. OrthoDB v12's own data licence was not found on its help page (2026-11-04); the BUSCO authors' statement above is the one that governs these files. **BUSCO's software (MIT, busco.ezlab.org) is not used or vendored:** T692's `self_resistance` applies the rules of BUSCO 6.1.0's `src/busco/busco_tools/hmmer.py` (commit `2494e27634eb`, read 2026-11-04) to the datasets' own cutoff files, as formulae written in `bgc_annotate/self_resistance.py` and quoted in `docs/bgc_annotate.md` §33.7; no BUSCO code is copied. |
| `third_party/pfam/` (T567: `Pfam-A.hmm`, Pfam release 38.2, 30,134 profile HMMs, a link to InterProScan 6.0.3.0's identical `data/pfam/38.2/pfam_a.hmm` or the decompressed official `Pfam-A.hmm.gz` from `ftp.ebi.ac.uk/pub/databases/Pfam/releases/Pfam38.2/`, size- and sha256-pinned, and `manifest.json`) | The Pfam consortium: **CC0 1.0** ("a 'no copyright' license", `relnotes.txt` of the release, section 12, read 2026-10-30). Not redistributed: `funsuite setup --tools pfam` links or downloads it. |
| `third_party/curated_bgc/` (T596, board decision 68: the tables `mibig_entries.jsonl`, `funbgcs_clusters.jsonl`, `crosswalk.tsv` built at setup from MIBiG 5.0rc1's JSON archive (`mibig_json_5.0rc1.tar.bz2`, the pin of `refhits`), the FunBGCs `proteins.csv` (`ydmatsd/funbgcex` at commit `654b43f`, the pin of `refhits`) and, from `ydmatsd/funbgcex-data` at commit `8f01b4319cb9096a7abbc18bab5a03fe62dc0846`, `LICENSE`, `fungal_BGCs/fungal_BGCs.xlsx` and the 800 GenBank files `fungal_BGCs/FBGC/FBGC<nnnnn>.gb`, each size- and sha256-pinned in `src/funsuite_bgc_np/resources/curated_bgc/funbgcex_data_8f01b431.tsv`; the downloads are kept in `third_party/curated_bgc/cache/` so that a rebuild is offline; since T609 also the GenBank records of the 125 retired fungal MIBiG entries' loci, fetched at setup from NCBI nuccore (E-utilities, at most 3 requests a second) and translated into `mibig_retired.faa`: NCBI places no restriction on the use of the data in its databases, and a record's submitter may claim rights in it) | MIBiG **CC BY 4.0** (record metadata and site footer for 4.0; the 5.0rc1 archive states none of its own: to be confirmed when 5.0 final is published; the tables carry every compound field MIBiG curated, attributed to MIBiG in `NOTICE`); `ydmatsd/funbgcex-data` **MIT** (its `LICENSE`, "Copyright (c) 2023 Yudai Matsuda", read 2026-10-30, kept in the cache beside the files and in `NOTICE`; the data repository's README states nothing more); `ydmatsd/funbgcex` MIT as for `refhits`. Built on the user's machine from files downloaded for the user, never shipped, committed or repackaged; the package carries only the per-file pins (path, size, sha256, git blob id). **Since T597 also PubChem** (PUG-REST, asked at setup only, at most five requests a second; the properties `InChIKey`, `SMILES` and `MolecularFormula` of about 1,700 names and CIDs, every raw answer kept with its date in `third_party/curated_bgc/cache/pubchem/`; no release number): NCBI places no restrictions on the use or distribution of the data contained in its databases (NCBI Website and Data Usage Policies) and the submitters of a record may claim rights in it, which the pack's assessment records as "public data, depositor terms"; cited as Kim et al. 2025, *Nucleic Acids Res.*, doi:10.1093/nar/gkae1059. The few answers the unit tests replay are recorded copies of PubChem's responses in `tests/fixtures/curated_bgc/pubchem/` (17 files, 68 KB). RDKit (BSD-3-Clause) is read from the root environment to describe structures |
| InterPro 110.0 data of every free InterProScan member (T255; SMIPS's five among them) | per member in section 3.4.1 |
| ADMET-AI models | inside the MIT wheel |
| CHAMOIS model and HMMs | inside the GPL-3.0-or-later conda package |
| `~/.cache/funsuite/ncbi/` (T564, Gene Prediction, **fetched at run time, the one decided exception to "no download at run time"** (the user, 2026-10-29), never shipped: the NCBI Datasets v2 assembly and sequence reports and genome packages, and the `efetch` nuccore records and windows of the host genome that carries the annotation Gene Prediction lifts onto the input sequence; cached, recorded in the report with their sha256 and loud on failure; `--offline` makes no request) | NCBI data: NCBI states no restriction on their use, but the submitters of the sequences and annotations may claim copyright, and NCBI asks that the source be cited (NCBI's data policies, https://www.ncbi.nlm.nih.gov/home/about/policies/, read 2026-10-30). The annotation's name, provider, pipeline and release date are recorded verbatim in the report; the lifted models are Gene Prediction's own output, tagged with their provenance |

### 3.4.1 InterProScan 6.0.3.0: every member, its data and its image (T255)

`funsuite setup --tools interproscan` installs every free member of InterProScan 6.0.3.0 but TMbed (decision 39; TMbed left the
set in card T329, decision 41, and is listed below with the members FunSuite does not run): the InterPro 110.0
data archives (md5-pinned, sha256 recorded in `funsuite_install.json`) and the member-tool images (digest-pinned in
`src/funsuite_bgc_np/interproscan.py`). It ships, commits or repackages none of them; they are downloaded for the user, who
runs them under the terms below. The licensed members run only from the user's own copy (section 3.8) and are **flagged for
decision 13's AGPL review**, as is every data or tool licence with a non-commercial clause. "Not checked" means that no
licence statement was found in the archive, the InterPro documentation or the source read on 2026-10-19: those rows are for
the same review, not settled here.

| Member | Data (InterPro 110.0 archive) and its terms (source) | Image and the licence of the tool in it (source) |
| --- | --- | --- |
| InterPro (entries, GO terms, pathways: `--goterms --pathways`) | `interpro-110.0`: **CC0 1.0** (InterPro documentation, "License") | `interpro/groovy:4.0.27-1` (Groovy, Apache-2.0; the image's other contents not checked) |
| AntiFam | `antifam-8.0`: not checked (an Xfam resource; no licence file in the archive) | `interpro/hmmer:3.3` (HMMER, BSD-3-Clause) |
| CATH-Gene3D, CATH-FunFam | `cath-4.3.0` (one archive for both): **CC BY 4.0** (cathdb.info: "licensed under a Creative Commons Attribution 4.0 International License") | `interpro/cath:0.16.10` (cath-tools, **GPL-3.0**, GitHub API) |
| CDD | `cdd-3.21`: not checked (NCBI; CDD imports models from Pfam, SMART, COG and others, whose own terms then apply) | `interpro/cdd:1.0` (rpsblast/rpsbproc; not checked) |
| COILS | none | `interpro/ncoils:2.2.1` (ncoils; not checked) |
| DeepTMHMM2 (deep learning, default) | none (weights inside the image; installed natively from the pinned commit's files, section 3.4.2) | `interpro/deeptmhmm2:0.1.0-ffccb76`: **free for academic use** per the README, no LICENSE file (section 3.8) |
| HAMAP | `hamap-2026_01`: not checked (SIB; Expasy's terms defer to each resource's own) | `interpro/pftools:3.2.12` (pftools, **GPL-2.0**, GitHub API `sib-swiss/pftools3`) |
| MobiDB-lite | none | `interpro/idrpred:1.0.3` (idrpred / MobiDB-lite, **GPL-2.0**, GitHub API) |
| NCBIFAM (incl. TIGRFAMs) | `ncbifam-20.0`: not checked | `interpro/hmmer:3.3` |
| PANTHER | `panther-19.0`: not checked (pantherdb.org's terms page answered 403) | `interpro/panther:1.0` (TreeGrafter, **GPL-3.0**, GitHub API) |
| Pfam | `pfam-38.2`: **CC0 1.0** (InterPro documentation) | `interpro/hmmer:3.3` |
| PIRSF, PIRSR | `pirsf-3.10`, `pirsr-2025_05`: not checked | `interpro/hmmer:3.3` |
| PRINTS | `prints-42.0`: **CC0 1.0** (InterPro documentation) | `interpro/fingerprintscan:3.597.ebiftp` (FingerPRINTScan; not checked) |
| PROSITE-patterns, PROSITE-profiles | `prosite-2026_01`: **CC BY-NC-ND 4.0** (prosite.expasy.org licence page) | `interpro/pftools:3.2.12` (**GPL-2.0**) |
| SFLD | `sfld-4`: **CC0 1.0** (InterPro documentation) | `interpro/sfld:ebiftp` (not checked) |
| SMART | `smart-9.0`: **"free to academics, but not commercial users"** (smart.embl.de, "Usage terms and licensing") | `interpro/smart:1.0` (not checked) |
| SUPERFAMILY | `superfamily-1.75`: **own licence agreement**, free for academic and corporate users after registration (`LICENSE` in the archive) | `interpro/hmmer:3.3` |
| SignalP-Euk (licensed, run when installed) | the user's own SignalP 6 fast copy (section 3.8) | `interpro/signalp:6.0i` (the runtime only: the program comes from the user's copy, mounted at run time) |
| Phobius (licensed, run when installed: card T306) | the user's own Phobius 1.01 copy: **academic users only, Stockholm University** (https://software.sbc.su.se/phobius.html; section 3.8) | `interpro/phobius:1.01` (digest `sha256:968adcf1...`; Debian `bookworm-slim` with bash, perl and procps: the runtime only, the program comes from the user's copy, which the pipeline copies into the task directory; pulled when a copy is installed) |

**One file of the release replaced at setup (card T343, board decision 42).** The release's `pipeline/bin/treegrafter.py`
(sha256 `bf30c68a…`), the script PANTHER's `RUN_TREEGRAFTER` task runs in `interpro/panther:1.0`, places no PANTHER match
(card T326). `funsuite setup --tools interproscan` replaces it with upstream's fix, the file of commit
`3c7942bd927886987d52f1dec06bf46a03521366` of ebi-pf-team/interproscan6 ("Fix panther alignment width", 2026-09-28; pull
request #360, open, held by upstream for the PANTHER 20.0 release), downloaded from
`raw.githubusercontent.com` at that commit and refused unless its sha256 is
`660ae901220d8430deec3830175960af2743276f88344bc2ccf5ab6a06fb2e1a` (4,815 bytes). It is part of the same Apache-2.0
repository (`LICENSE` at that commit; GitHub API `license: Apache-2.0`; the file has no header of its own); FunSuite ships no copy,
modifies nothing in it and records it in `funsuite_install.json` (`treegrafter_script`: commit, URL, pull request, licence,
sha256, the release's sha256 it replaced). The TreeGrafter tool in the image (GPL-3.0, row above) is unchanged.

Not run (recorded in `interproscan.NOT_OFFERED`): SignalP-Prok (the prokaryotic model), DeepTMHMM 1.0 (decision 40),
TMbed (decision 41, card T329: measured against DeepTMHMM2 on Af293 chromosome 6, its output was a near subset of
DeepTMHMM2's for 1.4 to 1.5 times the run time; `docs/bgc_annotate.md` §14.8) and InterPro-N (no catalogue entry, image
not published). TMbed's licence, recorded for that decision: TMbed 1.0.2 is **Apache-2.0** (GitHub API
`BernhoferM/TMbed`, `spdx_id` `Apache-2.0`, read 2026-10-20), its ProtT5 encoder's ProtTrans repository MIT (the Hugging
Face model card states no licence); its image `interpro/tmbed:1.0.2` is no longer pinned or pulled, and one a host pulled
before T329 is left where it is.

### 3.4.2 InterProScan's member tools without containers (T656, Linux x86_64)

`funsuite setup --tools interproscan` on Linux x86_64 (the default there, `--interproscan-engine native`) installs the tools of
the member images in two conda environments instead of pulling the images. Same tools at the versions of upstream's Dockerfiles
(`pipeline/modules/<member>/Dockerfile`, `docker/groovy.Dockerfile` at tag 6.0.3.0, read 2026-11-02), so the licences of the
table above apply unchanged; the rows below say where each tool now comes from and add the ones the images did not state.
FunSuite ships, commits and repackages none of it: conda installs the packages, and `interproscan_native.post-deploy.sh`
downloads the other files for the user, each checked against a pinned size and sha256 (the three EBI and NCBI files that upstream
serves with no version, and the cath-resolve-hits release asset, were compared byte for byte with the files inside the pinned
images on 2026-11-02). Everything below is **flagged for decision 13's AGPL review** like the container route; none is linked into
FunSuite, each runs as its own process.

| Tool (version) | Member | Source in the native route | Licence (source) |
| --- | --- | --- | --- |
| HMMER 3.3 | AntiFam, CATH, NCBIFAM, PANTHER, Pfam, PIRSF, PIRSR, SFLD, SUPERFAMILY | bioconda `hmmer==3.3` | BSD-3-Clause (as in the image) |
| HMMER 2.3.2 (`hmmpfam`) | SMART | bioconda `hmmer2` (installed as `hmmpfam2`; a symlink `hmmpfam` names it as the image does) | GPL-2.0 (HMMER 2's own `COPYING`; the banner says "Freely distributed under the GNU General Public License") |
| EPA-ng 0.3.8 | PANTHER | bioconda `epa-ng` | **AGPL-3.0** (GitHub API `pierrebarbera/epa-ng`) |
| Biopython 1.83 | PANTHER (`treegrafter.py`) | conda-forge | Biopython License Agreement / BSD-3-Clause |
| cath-resolve-hits v0.16.10 | CATH-Gene3D, CATH-FunFam | the release asset `cath-resolve-hits.ubuntu-20.04` of `UCLOrengoGroup/cath-tools` (bioconda has only 0.16.5), size and sha256 pinned | GPL-3.0 (GitHub API) |
| BLAST+ `rpsblast` 2.15.0 | CDD | bioconda `blast=2.15.0` (the image takes NCBI's own build of the same version) | public domain (U.S. Government work; NCBI's disclaimer page: not re-read for this card) |
| RpsbProc (0.5.0, file of 2019-09-27) | CDD | `RpsbProc-x64-linux.tar.gz` of the NCBI FTP, size and sha256 pinned; behind a FunSuite launcher that gives it this environment's `libdw` and `libgomp` | NCBI software; no licence text in its README (not checked) |
| pftools 3.2.12 (`pfsearchV3`, `pfscanV3`) | HAMAP, PROSITE | bioconda `pftools=3.2.12` (the image copies the two programs out of `sibswiss/pftools`; the bioconda package also pulls R) | GPL-2.0 (conda metadata) |
| perl 5.32 | PROSITE-patterns (`ps_scan.pl`), SUPERFAMILY | conda-forge (the version bioconda's pftools requires) | Artistic-1.0 or GPL-1.0-or-later |
| fingerPRINTScan 3.597 | PRINTS | the file of the EBI FTP, size and sha256 pinned | GPL-2.0-or-later (its own banner) |
| sfld_postprocess | SFLD | the file of the EBI FTP, size and sha256 pinned | the executable's strings name HHMI's "Janelia Farm Software License" (HMMER-derived code); the EBI page states none (not checked) |
| ncoils 2.2.1 | COILS | `ebi-pf-team/ncoils` tag 2.2.1, built with its own Makefile by the post-deploy script (conda's gcc 13, the compiler series of the image's Ubuntu 24.04) | GPL-2.0 (the `LICENSE` file; GitHub API says `NOASSERTION`) |
| idrpred 1.0.3 | MobiDB-lite | `matthiasblum/idrpred` tag 1.0.3, `pip install --no-deps`, sha256 pinned | GPL-2.0 (GitHub API); it bundles DisEMBL (GPL-2.0), ESpritz, IUPred (**academic licence: academic users at academic institutions only**, `bin/IUPred/LICENSE`), SEG and TISEAN (GPL), as its image does |
| Apache Groovy 4.0.27 | ADD_XREFS, REPRESENTATIVE_LOCATIONS | `apache-groovy-binary-4.0.27.zip` of archive.apache.org, size and sha256 pinned (its `groovy-4.0.27.jar` equals the image's); a FunSuite launcher `bin/groovy` maps the container classpath `/opt/interproscan6/lib` to the clone's `lib/` | Apache-2.0 |
| OpenJDK 17, zip, unzip, procps-ng, elfutils, libgomp, make, gcc 13 (build only) | every run (JDK) and the downloaded executables | conda-forge | GPL-2.0 with Classpath exception; Info-ZIP; GPL/LGPL; GPL-3.0 with runtime exception |

`funsuite-interproscan-signalp` (created only when the user's SignalP 6 copy is installed) holds the runtime of the SignalP image:
Python 3.8, PyTorch 1.13.1 (BSD-3-Clause), NumPy 1.21.6 (BSD-3-Clause), Matplotlib 3.5.3 (PSF-based) and tqdm 4.67.1 (MPL-2.0 and MIT),
from conda-forge; the program stays the user's own copy (section 3.8). Python 3.8 replaces the image's 3.7 because conda-forge builds
no PyTorch 1.13.1 for 3.7.

`funsuite-interproscan-deeptmhmm2` (T657, created for every native install: DeepTMHMM2 is free for academic use and no licensed tool, section 3.8)
holds the software of the image `interpro/deeptmhmm2:0.1.0-ffccb76` (`pipeline/modules/deeptmhmm2/Dockerfile` at 6.0.3.0), read from the image itself on 2026-11-04:

| Component | Where from | Licence |
| --- | --- | --- |
| PyTorch 2.10.0 (CPU build `cpu_mkl_py312`) | conda-forge `pytorch=2.10.0=cpu*` (the image's wheel is the cu128 build, run with `--device cpu`); its MKL is Intel's | BSD-3-Clause; MKL: Intel Simplified Software License (conda metadata) |
| NumPy 2.5.3, pandas 3.0.0, Biopython 1.86, omegaconf 2.3.0, tqdm 4.67.2, Matplotlib 3.10.8, Lightning 2.6.1, pytorch-lightning 2.6.6, torchmetrics 1.9.0 | conda-forge, the versions pip resolved in the image (the package pins six of them exactly) | BSD-3-Clause (NumPy, pandas, omegaconf); the Biopython License Agreement / BSD-3-Clause; MPL-2.0 and MIT (tqdm); PSF-2.0 (Matplotlib); Apache-2.0 (the three Lightning packages) (conda metadata) |
| fair-esm 2.0.0 | the wheel `fair_esm-2.0.0-py3-none-any.whl` of PyPI (conda-forge's package needs torch-scatter), size and sha256 pinned | MIT (PyPI metadata; GitHub API `facebookresearch/esm` `mit`) |
| `deeptmhmm2_predictor` 0.1.0, commit `ffccb760dbfd25af978cf3ee0b4955b9f590d9b6` | the 20 files of its source tree, fetched one by one from `raw.githubusercontent.com/fteufel/DeepTMHMM2/<commit>/` (the authors' repository; the image clones the fork `matthiasblum/DeepTMHMM2` branch `add-threads-option`, whose commit is the same one and whose files are the same bytes, compared on 2026-11-04), size and sha256 pinned | **no LICENSE file** at that commit or in the repository (GitHub API `license: null`); `pyproject.toml` classifier "License :: OSI Approved :: MIT License"; the README of `fteufel/DeepTMHMM2` (read 2026-11-04): "The downloadable version is free for academic use. Please inquire for commercial licensing."; InterProScan logs "DeepTMHMM2 is free for academic use. Commercial users should contact https://dtu.biolib.com/DeepTMHMM2 for licensing." The classifier and the README disagree; the README's academic-use statement is the one observed, and the user confirmed the academic-use basis on 2026-11-04 (decision 40) |
| the ten checkpoints `topology_0..4.ckpt` and `memtype_0..4.ckpt` (130 MB) | the same repository and commit, size and sha256 pinned (equal by sha256 to the files in the image's `/opt/deeptmhmm2`) | as the package: free for academic use per the README, no licence file |
| ESM-2 650M `esm2_t33_650M_UR50D` (2,604,537,549 bytes and its contact-regression file) | `dl.fbaipublicfiles.com/fair-esm/`, size and sha256 pinned (equal to the image's `/opt/torch` files and to the pins of ConTP, MASPR and BGC-MAC/BGC-MAP); a copy inside the environment, where the launcher points `TORCH_HOME` | fair-esm / `facebookresearch/esm`: MIT (the README names no separate licence for the weights) |

FunSuite ships none of it and imports none of it: the post-deploy script `workflow/envs/interproscan_deeptmhmm2.post-deploy.sh` downloads and installs it at
`funsuite setup`, and a `dtm2` launcher starts the package in a separate process. A commercial user needs DeepTMHMM2's licence (section 3.8) and leaves it out with
`--no-deeptmhmm2`.

### 3.5 Web services

| Service | Terms (source, 2026-09-29) |
| --- | --- |
| ClassyFire (`classyfire.wishartlab.com`; Fiehn lab mirror) | "freely accessible web server. Use and re-distribution of the data, in whole or in part, for commercial purposes requires explicit permission of the authors and explicit acknowledgment of the source material (ClassyFire) and the original publication" (home page) |
| Deep-PK (`biosig.lab.uq.edu.au/deeppk`) | "This website is free for all users"; submitted molecules are kept 7 days (privacy page) |

### 3.6 Python packages declared by `pyproject.toml`

Base: biopython (Biopython License Agreement), numpy, pandas (BSD-3-Clause), PyYAML (MIT),
huggingface-hub (Apache-2.0), tqdm (MPL-2.0 AND MIT), pyhmmer (MIT AND BSD), pygustus
(Apache-2.0), natsort (MIT), pydantic (MIT). `ml`: torch (BSD-3-Clause and bundled permissive
licences), fair-esm (MIT), hydra-core (MIT), omegaconf (BSD-3-Clause), rotary-embedding-torch
(MIT). `bgcmac`: rdkit (BSD-3-Clause), scikit-learn (BSD-3-Clause), tensorboard (Apache-2.0),
pytz (MIT), gradnorm-pytorch (MIT). `corefinder`: transformers, tokenizers, safetensors
(Apache-2.0). `structure`: pikachu-chem (MIT), timeout-decorator (MIT). `web`: bokeh
(BSD-3-Clause), plotly (MIT). `dev`: pytest, ruff, snakefmt (MIT). None is copyleft; tqdm's
MPL-2.0 is file-level and only obliges keeping its own files' notices.

### 3.7 Frontend (`web/package.json`)

Runtime (bundled into `web/dist` by `npm run build`): react, react-dom, scheduler (MIT),
lucide-react (ISC), clsx (MIT), tailwind-merge (MIT). Build tools: vite, @vitejs/plugin-react,
tailwindcss, postcss, autoprefixer (MIT), typescript (Apache-2.0), esbuild / rollup (MIT). Of the
189 packages in `web/package-lock.json`: MIT 172, ISC 11, Apache-2.0 4, BSD-3-Clause 1,
CC-BY-4.0 1 (`caniuse-lite`, browser-support data used by the build only). `web/dist` is
git-ignored and not in the sdist or wheel.

### 3.8 Licensed tools installed from the user's own copies (T293, board decision 40; Phobius: T306, decision 77; TargetP 2.0: T681, decision 79)

The user asked on 2026-10-19: "Please install deeploc2 and signalp6 locally. I'm just running locally. If someone wants to
use my pipeline including these tools, needs to download and install locally with their own license." FunSuite therefore
contains **nothing** of these programs: no code, weight, test fixture, image or download URL of theirs is in the repository,
the sdist or the wheel. Each user downloads them from DTU under their own licence, and `funsuite setup --tools
signalp6,deeploc2 --licensed-package signalp6=<dir> --licensed-package deeploc2=<dir>` copies that user's directory into
`third_party/` (git-ignored) with a manifest (`src/funsuite_bgc_np/licensed_tools.py`). Since card T668 (board decisions 77 and 78) a
licensed tool is used only if the user chooses it: `funsuite setup` asks, before it installs anything, "whether you want to use the licensed
tools" (SignalP 6, DeepLoc 2.1, Phobius, TargetP 2.0), one line each with the licensor and the licence, then requires the licence files of each tool chosen
(`--licensed-package`, `FUNSUITE_<TOOL>_PACKAGE` or the directory asked for), and records the answer beside the tool's assets
(`funsuite_licensed_choice.json`). A tool the user did not choose is "not chosen at setup", nothing runs it, and every default run works.
DeepTMHMM2 is not on that list: it is free for academic use (decision 40) and stays installed by default. All three below are flagged for decision
13's AGPL review before a public release, and so is Phobius (section 3.4.1, card T306): an AGPL program that runs a licensee's copy of a program whose licence forbids
"integrat[ing it] into other software" given to third parties is a question for that review, not settled here.

On 2026-11-04 (board decision 77) the user, who holds the Phobius licence, asked for Phobius to be installed the same way
(`funsuite setup --tools phobius,interproscan --licensed-package phobius=<dir>`; `src/funsuite_bgc_np/phobius.py`), for both InterProScan
routes (containers, and the native Linux route of card T656). Licensed tools are not required on every host: setup asks which ones to use
(card T668, above).

On 2026-11-04 (board decision 79, the virulence and resistance pack, card T681) TargetP 2.0 joined the list: DTU Health Tech's download page for it
(`https://services.healthtech.dtu.dk/cgi-bin/sw_request?software=targetp&version=2.0&packageversion=2.0&platform=Linux`, read that day, the form
asks for an academic e-mail address and the user's acceptance, and the link and the licence are emailed) states the same terms as SignalP 6's page: free for staff and
students of publicly funded academic, education or research institutions (others: health-software@dtu.dk), "personal and internal research use at one Site", non-exclusive and non-transferable, no giving the
program to third parties or sublicensing, no modification of its source code without DTU's written consent, no commercialization, no publication of benchmark
results to third parties without written consent. The service page also says "The source code for training and running TargetP 2.0 is available under the creative commons CC BY-NC-SA license from
Github" (`JJAlmagro/TargetP-2.0`, whose README describes the code that trains and tests the network and holds no program): FunSuite uses none of that repository. The licence text of the download page
is DTU's (the user holds it, emailed); the archive holds no licence file, so the manifest of an installed copy records `licence_files` as the package holds them: since T706 that includes DTU's emailed
`targetp-2.0_license.txt` when the user puts it beside `targetp-2.0/` (copied, with its sha256, never published), else none and the user's statement. **The container route (T706, board decision 80)
keeps DTU's terms: the program stays on the user's machine.** On macOS FunSuite runs the user's own Linux build in a `linux/amd64` container of the public image `ubuntu:22.04` (Ubuntu's own licences, pinned by digest, pulled from
Docker Hub by `funsuite setup`); the user's `targetp-2.0/` is *mounted* read-only into a `--network none` container for each run and is never copied into an image, a layer, a registry or another host, so no copy of the
program is made beyond the user's own installation and the container holds none of it after the run. DTU's Darwin build is not used (it cannot load on a current macOS, and the licence forbids modifying it).
Flagged for decision 13's AGPL review with the others in this section.

| Tool | Licence (source, read 2026-10-19) | How FunSuite uses it |
| --- | --- | --- |
| SignalP 6.0, fast (distilled) model (DTU Health Tech; Teufel et al., *Nat. Biotechnol.* 2022, doi:10.1038/s41587-021-01156-3); the package states `__version__ = "6.0h"` | **DTU Health Tech academic software licence** (`signalp-6.0_license.txt` next to the user's package): free for academic, educational or research institutions, for internal research at one site; no giving the program to third parties or licensing software that includes it, alone or integrated, to third parties; no modification without DTU's written consent; no commercial use; copies only for internal use and back-up, with the notices kept. Commercial users need a licence from health-software@dtu.dk | copied by `funsuite setup` from the user's own extracted package into `third_party/signalp6` (`FUNSUITE_SIGNALP6_DIR`), unmodified; run by InterProScan 6.0.3.0 as its `signalp_euk` member in InterProScan's own container `interpro/signalp:6.0i`: `funsuite setup --tools interproscan` writes the install's `licensed.conf` that points at the copy and pulls that image only when the copy is installed (T255). FunSuite never imports it |
| DeepLoc 2.1 (DTU Health Tech; Odum et al., *Nucleic Acids Res.* 2024, doi:10.1093/nar/gkae237), Fast model | **DTU Health Tech academic software licence** (`deeploc-2.1_license.txt` next to the user's package; the same text as SignalP's, the program name aside) | copied by `funsuite setup` from the user's own package into `third_party/deeploc2` (`FUNSUITE_DEEPLOC2_DIR`), unmodified and never pip-installed; a batch driver (`deeploc2_driver.py`, a file of FunSuite run by path) in the helper env `funsuite-deeploc2` puts that copy on `sys.path` and calls upstream's `DeepLoc2.deeploc2.main` in a separate process (`funsuite deeploc2`; BGC Annotate's `localization` annotator on the BGC genes, T275, which keeps upstream's table in the sample's own results tree, `bgc_annotate/raw/localization/`). Its Accurate model (ProtT5) is refused: it would download at run time. No DeepLoc output is committed: the tests answer with a synthetic table (`tests/fixtures/annotation/localization/README.md`) |
| TargetP 2.0 (DTU Health Tech; Almagro Armenteros JJ et al., *Life Sci. Alliance* 2(5):e201900429, 2019, doi:10.26508/lsa.201900429) | **DTU Health Tech academic software licence** (the download page's text, emailed to the user with the link; the same terms as SignalP 6's; see above) | copied by `funsuite setup` from the user's own extracted `targetp-2.0/` directory (the Linux build) into `third_party/targetp` (`FUNSUITE_TARGETP_DIR`), unmodified, with DTU's emailed licence file when the user puts it beside the directory; BGC Annotate's `localization` runs its `bin/targetp` as its own process on the BGC proteins (natively on Linux x86-64, mounted read-only into a pinned `ubuntu:22.04` container on macOS: the program is never copied into an image) and reads its `*_summary.targetp2` (`src/funsuite_bgc_np/targetp.py`); nothing of it, of its output files or of DTU's precomputed predictions is in the repository |
| Phobius 1.01 (Käll L, Krogh A, Sonnhammer ELL, *J. Mol. Biol.* 338(5):1027-1036, 2004, doi:10.1016/j.jmb.2004.03.016, checked against Crossref; (c) 2004 Lukas Käll, Anders Krogh, Erik Sonnhammer); the user's archive `phobius101_linux.tgz` (608,972 bytes, sha256 `caf6256d04f8977578b8f0914ee4f4a5bf7bd82af1e67af3932c7762a6627f3e`, 8 files: `phobius.pl`, `decodeanhmm` (32-bit), `decodeanhmm.64bit`, `phobius.model`, `phobius.options`, `README` and two example sequences); its README states `Phobius ver 1.01` | **Stockholm University (Stockholm Bioinformatics Centre): academic users only.** The download page (https://software.sbc.su.se/phobius.html, read 2026-11-04) says: "Please note that Phobius download via this page is intended for academic users only."; "Other users are requested to contact Erik Sonnhammer at Erik.Sonnhammer@gmail.com"; and "By pressing "Download Phobius" below I agree to use the obtained software only for private study, education or nonprofit research." It states no redistribution term beyond these. **The archive holds no licence file**, so `licensed_tools.licence_files` finds none: the manifest records `licence_files: []`, a `licence_statement` (the user named the package to `funsuite setup`, which states that they hold the licence; FunSuite verifies nothing of it, `verified: false`) and a `release` entry (the archive's name, size and sha256 above, and whether every installed file is identical to the member of that archive: the hashes are the only thing of the package in the repository, `licensed_tools.PHOBIUS_RELEASE`) | copied by `funsuite setup` from the directory the user extracted (`phobius/` alone; the shared extraction directory is never copied) into `third_party/phobius` (git-ignored), unmodified; InterProScan 6.0.3.0's `phobius` member copies that directory into each task, rewrites the copy's `phobius.pl` to call `decodeanhmm.64bit` (a static x86-64 executable) and runs it. Never committed, vendored, put in an image or redistributed; a unit test fails if a tracked file is named like one of the package's |
| DeepTMHMM2 (`fteufel/DeepTMHMM2`; InterProScan 6.0.3.0 builds `interpro/deeptmhmm2:0.1.0-ffccb76` from the fork `matthiasblum/DeepTMHMM2`, checkpoints inside) | **no LICENSE file** (GitHub API `license: null`); README: "The downloadable version is free for academic use. Please inquire for commercial licensing."; `pyproject.toml` classifier "License :: OSI Approved :: MIT License"; InterProScan logs "DeepTMHMM2 is free for academic use. Commercial users should contact https://dtu.biolib.com/DeepTMHMM2 for licensing." The README and the classifier disagree; the README's academic-use statement is the one observed | run by InterProScan 6.0.3.0 from its own image, pulled at setup at a pinned digest as a member of the default set (T255), or, on a native Linux install, from the same commit's files installed at setup into `funsuite-interproscan-deeptmhmm2` (T657, section 3.4.2); FunSuite never imports it. DeepTMHMM 1.0 (by email to licensing@biolib.com) is not used (decision 40) |
| ESM-1b `esm1b_t33_650M_UR50S` (`.pt` 7,828,576,466 bytes and its contact-regression head, from `dl.fbaipublicfiles.com/fair-esm/`, the files fair-esm 2.0.0 fetches; DeepLoc 2.1's Fast model) | fair-esm / `facebookresearch/esm`: **MIT** (GitHub API `license: mit`; the README states it for the source code and names no separate licence for the pre-trained weights) | downloaded by `funsuite setup --tools deeploc2` into torch's hub cache (size and sha256 pinned in `deeploc2.py`; the files' md5 matched the server's ETags on 2026-10-19), where fair-esm reads them; never shipped |

## 4. Obligations that apply whatever licence is chosen (now carried by `NOTICE`)

- **Attribution, CC BY 4.0:** CATH (Sillitoe et al., "CATH: increased structural coverage of functional space", *Nucleic Acids Res.* 2021, DOI 10.1093/nar/gkaa1079) and the Gene Ontology ("The Gene Ontology knowledgebase in 2023", *Genetics* 2023, DOI 10.1093/genetics/iyad031) for the CATH matches and GO terms of `tests/fixtures/annotation/interproscan_ingest/`; MIBiG ("MIBiG 4.0: advancing biosynthetic gene cluster curation
  through global collaboration", *Nucleic Acids Res.*, DOI 10.1093/nar/gkae1115; data repository
  Zenodo 10.5281/zenodo.14835872) for `tests/fixtures/mibig/clusters.txt` and the KnownClusterBlast
  descriptions in the antiSMASH fixtures, and for the BGC Annotate gold set `tests/fixtures/annotation/`; UniProt
  ("UniProt: the Universal Protein Knowledgebase in 2025", *Nucleic Acids Res.*, DOI 10.1093/nar/gkae1010; its
  statement reproduced with each copy) for the Swiss-Prot entries and sequences of that gold set, and for the known
  regulators of `src/funsuite_bgc_np/resources/tf/known_regulators.tsv` (T276: accessions, versions, names, citations
  and sequence keys; `funsuite setup` downloads the sequences); Shelest 2017 (*Front. Genet.* 8:53, DOI
  10.3389/fgene.2017.00053, CC BY) for the InterPro entries of the PI's transcription-factor list
  (`src/funsuite_bgc_np/resources/tf/`; InterPro's copyright statement is reproduced with the copied entry names, in
  the resources' README and `NOTICE`); BGC-MAC / BGC-MAP
  weights (Zenodo 10.5281/zenodo.20688675) wherever their predictions are published.
- **Non-commercial restrictions the user inherits** (FunSuite downloads or calls these, never
  redistributes them): MEME Suite 4.11.2 (used by CASSIS, ICS-BGC and antiSMASH's CASSIS), PROSITE and SMART data
  (installed with InterProScan, section 3.4.1, whose unchecked rows belong to the same review), SUPERFAMILY's licence agreement, and ClassyFire's
  commercial re-distribution clause for its classifications.
- **Licensed by DTU Health Tech, installed only from each user's own copy** (section 3.8): SignalP 6.0 and DeepLoc 2.1
  (academic licences that forbid redistribution and modification); DeepTMHMM2 is free for academic use per its README.
  FunSuite never ships, downloads or commits them; a user without a licence leaves them uninstalled.
- **No licence declared** (all rights reserved by default): MASPR (runtime and the Stachelhaus-NN
  table), EvoCatalysis/BGC_annotation, the BGC-Finder code, Fungal_ICSBGCs' `pfam_biosynthetic.txt`.
  FunSuite ships none of them; `funsuite setup` downloads them for the user from the authors'
  public repositories, and FunSuite imports three of them in-process (section 3.2). Since T132 it
  no longer mirrors any of their code (the loop of BGC_annotation's `generate_embedding` that
  `bgc_mac_map.py` copied is gone: upstream's function is called). Asking the authors for a licence
  would remove the doubt: the four requests are drafted in section 7 and not yet sent.
- **Keep upstream notices** when redistributing any environment or container image built from
  `workflow/envs/` or `workflow/containers/` (AGPL/GPL tools inside: antiSMASH, BiG-SCAPE,
  starfish, DIAMOND, CASSIS/SMIPS, CHAMOIS, metaeuk, ...). FunSuite does not publish such images.

## 5. Re-checking

```bash
# upstream licences named above (GitHub API; "null" means no licence file)
for r in antismash/antismash medema-group/BiG-SCAPE egluckthaler/starfish lu-p-us/cassis lu-p-us/smips \
         zellerlab/CHAMOIS abhinadduri/MASPR EvoCatalysis/BGC_annotation HUST-NingKang-Lab/BGC-Finder \
         gnick18/Fungal_ICSBGCs; do
  printf '%s: ' "$r"; curl -s "https://api.github.com/repos/$r" | python3 -c 'import sys,json; print((json.load(sys.stdin).get("license") or {}).get("spdx_id"))'
done
# nothing third-party under the package
git ls-files src/funsuite_bgc_np/data web/node_modules | wc -l    # 0
```

## 6. Checks of T65 stage 2 (2026-09-29)

Re-read from upstream before `NOTICE` and the headers quoted them:

- antiSMASH 8.0.4 (tag `8-0-4`, commit `8ce7163dd3c2`): `core.py` and `data_structures.py` headers
  read "License: GNU Affero General Public License v3 or later"; they carry no copyright line;
  `setup.py` names "antiSMASH development team" and `license='GNU Affero General Public License v3
  or later (AGPLv3+)'`; `LICENSE.txt` is the AGPL-3.0 text (the FSF wording with `http://` links).
- starfish `37a0544`: `LICENSE` is the AGPL-3.0 text (it differs from gnu.org's only in one
  re-wrapped line of the appendix), the README says "GNU Affero General Public License version 3.0
  or greater", `apptainer/starfish.def` has `%labels Author Emile Gluck-Thaler`.
- smips `cfbd7fc`: `smips.pl` header "Copyright (C) 2015 Leibniz Institute for Natural Product
  Research and Infection Biology -- Hans-Knoell-Institute (HKI)", GPL "either version 3 of the
  License, or (at your option) any later version"; `COPYING` is GPL-3.0.
- The four unlicensed repositories: the GitHub API still gives `license: null`, and the root tree
  of each pinned commit (`bf975f7`, `d611981`, `873bd12`, `dd5d13e`) holds no LICENSE or COPYING file.
- Zenodo records: 14835872 (MIBiG 4.0.1) and 20688675 (BGC-MAC and BGC-MAP weights, creators Lu
  and Xie) are `cc-by-4.0`; 7566741 (ESM-2) is `mit-license`.
- PROSITE (prosite.expasy.org licence page: "copyrighted by the SIB Swiss Institute of
  Bioinformatics and distributed under ... CC BY-NC-ND 4.0"), SMART (smart.embl.de "Usage terms
  and licensing": data "free to academics, but not commercial users"), SUPERFAMILY (`LICENSE` of
  the InterProScan `data/superfamily/1.75` archive: academic and corporate users get a free licence
  after registration), MEME 4.11.2 (`info/licenses/COPYING` of the bioconda package, as 4.12.0's
  `info/LICENSE.txt` before it: educational, research and non-profit use) and ClassyFire (home page: commercial use and re-distribution need
  the authors' permission) read as quoted in section 3.

Compatibility with AGPL-3.0-or-later of what FunSuite imports in-process (installed metadata of the
envs, sections 3.2 and 3.6): no surprise. Every library is permissive: Biopython 1.81 (Biopython
License Agreement, an ISC/HPND-style permission notice; `LICENSE.rst` also offers BSD-3-Clause for
some files; the FSF list does not name it, so this is the project's reading), pyhmmer 0.12.3 (MIT
AND BSD-3-Clause AND BSD-2-Clause), pydantic 2.13.5 and PyYAML 6.0.3 (MIT), numpy, pandas and rdkit
(BSD-3-Clause), huggingface_hub 2.0.0 (Apache-2.0, one-way compatible with GPL-3.0 and AGPL-3.0),
Snakemake 9.27.0 (MIT), pikachu-chem 1.1.6 and RAIChU 1.0.2 (MIT, `LICENSE.txt` in their
dist-info), matplotlib 3.11.2 (PSF-based), fair-esm, hydra-core, gradnorm-pytorch and funbgcex
(MIT), omegaconf (BSD), torch 2.13.0 (BSD-3-Clause, `LICENSE` and `NOTICE` in its dist-info),
tensorboard, tensorflow, transformers 4.41.2, tokenizers and safetensors (Apache-2.0), tqdm 4.70.1
(MPL-2.0 AND MIT, file-level). The only copyleft imports are nrpys 0.1.1 (AGPL-3.0-or-later, B4)
and, for the antiSMASH wrappers, nothing else. The unlicensed code imported in-process (MASPR,
BGC_annotation, BGC-Finder) is not made usable by the choice of AGPL; `NOTICE` lists it and the
follow-up (card T132, section 7).

Packaging: `python -m build`-equivalent builds (`uv build`) of the sdist and wheel with hatchling
1.27.0 and with the newest release put `License-Expression: AGPL-3.0-or-later` and both
`License-File` lines in the core metadata (2.4) and `LICENSE` and `NOTICE` in the wheel's
`dist-info/licenses/` and in the sdist. hatchling 1.26.0 and 1.26.3 (core metadata 2.3 by default)
record no `License-Expression` or `License-File`, hence the pin `hatchling>=1.27.0`. The sdist
needs no `include` entry for the two files (`license-files` pulls them in); it does list
`docs/third_party_licenses.md`, which `NOTICE` refers to. The `License :: OSI Approved :: GNU
Affero General Public License v3 or later (AGPLv3+)` classifier built beside the expression, but
PEP 639 deprecates it there and lets a build tool refuse it, so only the expression is declared.

## 7. Licence requests to the four unlicensed upstreams (T132, decision 24): drafted 2026-10-01, NOT sent

**Nothing in this section was sent, posted or e-mailed by the run that drafted it, and no
service was contacted on anyone's behalf: the maintainer decides whether to send each text, in
what form, and from which account.** Why they are needed: section 3 found four upstream repositories
whose pinned commits hold no LICENSE or COPYING file and whose GitHub API `license` is `null` (read
again on 2026-10-01: all four still `null`, issues enabled on all four). Under default copyright law
that grants no right to copy, modify or redistribute them; this is the project's reading, not legal
advice. FunSuite ships none of their files: `funsuite setup` clones each repository (or downloads one
file) from its authors' public site at a pinned commit, for the user, and the user's machine runs
it. What changed with T132: the one place where FunSuite itself reproduced an upstream function
(`bgc_mac_map.py`'s mirror of the embedding loop of `generate_embedding`) is gone, so what is left
is running and importing the upstream code unchanged, which a licence or a written permission would
settle.

**Record (fill in as each request is sent and answered; the same table is summarised in `NOTICE`):**

| Repository | Pinned commit | Drafted | Sent (date, by whom, where) | Answer (date, licence or permission, link) | Result |
| --- | --- | --- | --- | --- | --- |
| EvoCatalysis/BGC_annotation | `d611981` | 2026-10-01 | not sent | none | in-process imports stay |
| abhinadduri/MASPR | `bf975f7` | 2026-10-01 (wording updated 2026-10-06, T190: the module is imported by a batch driver, no server) | not sent | none | the import of `maspr_server.py` in the driver process, the in-process import of `substrate_smiles.py` and the data table stay |
| HUST-NingKang-Lab/BGC-Finder | `873bd12` | 2026-10-01 | not sent | none | in-process import stays |
| gnick18/Fungal_ICSBGCs | `dd5d13e` | 2026-10-01 | not sent | none | one downloaded data file stays |

**What is asked, the same for the four.** A licence file in the repository, or a written
permission, covering the use below. Any of these would do: a permissive licence (MIT, BSD-3-Clause,
Apache-2.0) or a copyleft licence compatible with AGPL-3.0-or-later (GPL-3.0-or-later,
AGPL-3.0-or-later); for a data file, CC0 1.0 or CC BY 4.0. If a licence is not possible, an e-mail
or an issue reply that says FunSuite users may clone the code at the pinned commit and run or
import it unchanged (nothing is redistributed by FunSuite) is enough to record in `NOTICE`.
FunSuite's own licence is AGPL-3.0-or-later (board decision 13); it keeps each upstream's copyright
and cites each paper. Nothing is asked about endorsement, and no change to the upstream code.

**What to do with the answers.** Record the date sent and the date and wording of each answer in
the table above and in the same lines of `NOTICE`; a granted licence moves the repository from
`NOTICE` section 4 to its licence section and from "no licence" to the licence in sections 3.2 and
3.4. A refusal, or no answer, changes nothing in the code today (decision 24: the remaining
in-process imports stay until a licence arrives); what to do with a refusal (a subprocess-only
integration, or dropping the tool) is a new decision for the board.

**How to reach each maintainer.** All four repositories have GitHub issues enabled. Open an issue on
the repository (the texts below are written as issues). An e-mail address is not given here
because none of them is recorded in this repository, and none was looked up or invented: if an
e-mail is preferred, it has to come from the place named in each draft's "Contact" line. Replace
`<FunSuite repository URL>` and `<name>` before sending.

### 7.1 EvoCatalysis/BGC_annotation (BGC-MAC and BGC-MAP)

Contact: the issue tracker, https://github.com/EvoCatalysis/BGC_annotation/issues . The repository
has no contact address; one would have to come from the corresponding-author line of the paper
(Lu et al., *J. Chem. Inf. Model.*, DOI 10.1021/acs.jcim.5c02082) or from the creators of the
Zenodo records (10.5281/zenodo.20688675 for the weights).

```text
Title: Licence for BGC_annotation (BGC-MAC / BGC-MAP): may FunSuite users run it?

Hello, and thank you for BGC-MAC and BGC-MAP (Lu et al., J. Chem. Inf. Model., DOI
10.1021/acs.jcim.5c02082).

I maintain FunSuite-BGC-NP (<FunSuite repository URL>), an open-source pipeline (AGPL-3.0-or-later)
that mines fungal biosynthetic gene clusters and predicts their products. BGC-MAC (cluster class)
and BGC-MAP (match of a predicted structure to a cluster) are default steps of it.

This repository has no LICENSE file (commit d611981, the GitHub API reports no licence), so by
default no right to use, copy or redistribute it is granted. What FunSuite does with it:
- FunSuite does not ship or copy any file of this repository. `funsuite setup` clones it at commit
  d611981 into the user's own machine and downloads the checkpoints from Zenodo
  (10.5281/zenodo.20688675, CC BY 4.0), with an md5 check.
- At run time one process in a dedicated conda environment imports your data_preparation
  (BGC, BGCdataset, esm2_emb_cal.generate_embedding), experiment (dataloaders, ensemble_utils,
  train.get_smiles_index) and model modules unchanged, and also runs experiment/predict_new.py
  unchanged as a reference mode. FunSuite's own code only orchestrates this (which regions, how
  many proteins per call to keep memory bounded) and records the upstream commit and weights
  DOI with every result.

Could you add a licence file (for example MIT, BSD-3-Clause or Apache-2.0, or GPL-3.0-or-later /
AGPL-3.0-or-later, which are compatible with FunSuite's AGPL-3.0-or-later)? If that is not possible,
a reply here saying that FunSuite users may clone this repository and run or import it unchanged
would be enough for us to record. We credit the paper and the repository in our NOTICE and docs, and
we ask nothing else of you.

Thank you, <name>
```

### 7.2 abhinadduri/MASPR (A-domain substrate predictor)

Contact: the issue tracker, https://github.com/abhinadduri/MASPR/issues . The repository is owned by
a user account and carries no contact address; one would have to come from the corresponding-author
line of the paper (Adduri et al. 2025, *bioRxiv*, DOI 10.1101/2025.01.13.632878).

```text
Title: Licence for MASPR: may FunSuite users run it and read the data table?

Hello, and thank you for MASPR (Adduri et al., bioRxiv, DOI 10.1101/2025.01.13.632878).

I maintain FunSuite-BGC-NP (<FunSuite repository URL>), an open-source pipeline (AGPL-3.0-or-later)
that mines fungal biosynthetic gene clusters and predicts their products; its structure step can use
MASPR to predict the substrate of NRPS A-domains.

The repository has no LICENSE file (commit bf975f7, the GitHub API reports no licence), so by default
no right to use, copy or redistribute it is granted. What FunSuite does with it:
- FunSuite does not ship or copy any file of the repository. `funsuite setup` clones it at commit
  bf975f7 on the user's machine and downloads adomain_context_training_data.tsv from that commit
  (sha256-checked).
- At run time FunSuite starts a small driver script of its own as a separate process in its own
  conda environment; the script imports maspr_server.py (with the bundled aden_predict binary and
  maspr_model.pt) unchanged and calls its predict function in that process, so no server is started
  and no port is opened. It also loads substrate_smiles.py in-process to read the sub_to_smiles table.
- FunSuite's own nearest-neighbour matcher reads adomain_context_training_data.tsv as a reference
  table (the Stachelhaus code and its substrate); the table is not stored in our repository.

Could you add a licence file (for example MIT, BSD-3-Clause or Apache-2.0, or GPL-3.0-or-later /
AGPL-3.0-or-later, which are compatible with FunSuite's AGPL-3.0-or-later), and say whether the
data table is covered by it (or by CC0 1.0 / CC BY 4.0)? If that is not possible, a reply here saying
that FunSuite users may clone the repository and run, import and read it unchanged would be enough
for us to record. We credit the paper and the repository in our NOTICE and docs.

Thank you, <name>
```

### 7.3 HUST-NingKang-Lab/BGC-Finder (CoreFinder)

Contact: the issue tracker, https://github.com/HUST-NingKang-Lab/BGC-Finder/issues . The repository
has no contact address; one would have to come from the corresponding-author line of the paper
(Kang et al. 2025, *bioRxiv*, DOI 10.1101/2025.04.29.651206). The classifier weights on Hugging
Face (`KangHuggingface/BGC-Finder`) are published under MIT (model card at revision `3fd913a`);
the code repository is the one without a licence.

```text
Title: Licence for BGC-Finder code: may FunSuite users run it (CoreFinder)?

Hello, and thank you for BGC-Finder (Kang et al., bioRxiv, DOI 10.1101/2025.04.29.651206).

I maintain FunSuite-BGC-NP (<FunSuite repository URL>), an open-source pipeline (AGPL-3.0-or-later)
that mines fungal biosynthetic gene clusters; it offers BGC-Finder, under the name CoreFinder, as an
optional step that labels the genes of a cluster.

The Hugging Face model card of KangHuggingface/BGC-Finder declares MIT, but this code repository has
no LICENSE file (commit 873bd12, the GitHub API reports no licence), so by default no right to use,
copy or redistribute it is granted. What FunSuite does with it:
- FunSuite does not ship or copy any file of the repository. `funsuite setup` clones it at commit
  873bd12 on the user's machine and downloads the Hugging Face weights.
- At run time a small driver in its own conda environment puts the clone on sys.path, makes the
  checkpoint loading strict, imports your main.py and calls its main() with the `annotate`
  arguments, once per cluster GenBank file. Your code is run unchanged; FunSuite checks its output
  labels and records the upstream commit.

Could you add a licence file to the repository (for example MIT, to match the model card, or
BSD-3-Clause or Apache-2.0, or GPL-3.0-or-later / AGPL-3.0-or-later, compatible with FunSuite's
AGPL-3.0-or-later)? If that is not possible, a reply here saying that FunSuite users may clone the
repository and run or import it unchanged would be enough for us to record. We credit the paper and
the repository in our NOTICE and docs.

Thank you, <name>
```

### 7.4 gnick18/Fungal_ICSBGCs (isocyanide synthase BGCs)

Contact: the issue tracker, https://github.com/gnick18/Fungal_ICSBGCs/issues , or the addresses in
the repository's own description (the GitHub "About" text of the repository names a contact for data
questions and the corresponding authors of the paper, Nickles, Oestereicher, Keller and Drott,
*Nucleic Acids Res.* 2023, 51(14):7220-7235, DOI 10.1093/nar/gkad573). Take an address from there
if an e-mail is preferred; none is copied into this repository.

```text
Title: Licence for Fungal_ICSBGCs: may FunSuite download pfam_biosynthetic.txt?

Hello, and thank you for Fungal_ICSBGCs (Nickles, Oestereicher, Keller and Drott, Nucleic Acids
Research 2023, DOI 10.1093/nar/gkad573).

I maintain FunSuite-BGC-NP (<FunSuite repository URL>), an open-source pipeline (AGPL-3.0-or-later)
that mines fungal biosynthetic gene clusters. Its isocyanide-synthase tool follows the procedure of
your paper (PF05141 anchor scan, then CASSIS with the parameters of GetAnchor_RunCassis.sh, and the
first-row rule of CassisToClusters.py); FunSuite wrote its own code for it and cites you.

The repository has no LICENSE file (commit dd5d13e, the GitHub API reports no licence), so by default
no right to use, copy or redistribute it is granted. What FunSuite does with it:
- FunSuite does not ship any file of the repository. `funsuite setup` downloads one file,
  BiosyntheticDomains_List/pfam_biosynthetic.txt, from commit dd5d13e (sha256-checked) to the
  user's machine, and the tool reads it as data: a flanking gene is marked biosynthetic when one
  of its Pfam accessions is in that list.

Could you add a licence file (for example MIT, BSD-3-Clause or Apache-2.0 for the code, and CC0 1.0 or
CC BY 4.0 for the data and lists), or say that the list may be downloaded and read by FunSuite
users? We credit the paper and the repository in our NOTICE and docs.

Thank you, <name>
```

### 7.5 Gaius-Augustus/Tiberius: the licence of the model weights (T548): drafted 2026-10-29, NOT sent

Added by T548 (Gene Prediction), in the same practice as 7.1 to 7.4, but for **a file, not a repository**:
the code of Tiberius v2.0.9 is MIT (`LICENSE` of the tag, GitHub API `license: mit`), and so are its two PyPI-only
dependencies. What carries no stated licence is the weight file of the `fungi` model, `weights.h5` inside
`https://bioinf.uni-greifswald.de/bioinf/tiberius/models/fungi.tar.gz`, which `funsuite setup --tools tiberius`
downloads for the user (size and sha256 pinned, never redistributed). Read at the tag on 2026-10-29: the archive
holds `fungi/model_config.json`, `fungi/model_layers.json` and `fungi/weights.h5` and no licence file; the
model's `model_cfg/fungi.yaml` (authorship, benchmark, no licence), `model_cfg/README.md` and the repository
`README.md` say nothing of the weights' licence. This is the project's reading, not legal advice. The same
**record** applies as in section 7: nothing here was sent; the maintainer decides whether to send it, from which
account, and records the date and the answer below and in `NOTICE`.

| Upstream | Pinned | Drafted | Sent (date, by whom, where) | Answer (date, licence or permission, link) | Result |
| --- | --- | --- | --- | --- | --- |
| Gaius-Augustus/Tiberius (the `fungi` model weights) | tag `v2.0.9`, `weights.h5` sha256 `b8be8c45...8e88` | 2026-10-29 | not sent | none | the weights stay downloaded at setup, loaded by Tiberius in its own process |

Contact: the issue tracker, https://github.com/Gaius-Augustus/Tiberius/issues (issues are enabled), or the
addresses in the repository's `pyproject.toml` authors list and the paper's corresponding authors (Gabriel et al.,
*Bioinformatics* 2024, DOI 10.1093/bioinformatics/btae685). No address is copied here. Replace
`<FunSuite repository URL>` and `<name>` before sending.

```text
Title: Licence of the Tiberius model weights (fungi.tar.gz): may FunSuite users download and run them?

Hello, and thank you for Tiberius (Gabriel et al., Bioinformatics 2024, DOI 10.1093/bioinformatics/btae685)
and for the clade models.

I maintain FunSuite-BGC-NP (<FunSuite repository URL>), an open-source pipeline (AGPL-3.0-or-later) that mines
fungal biosynthetic gene clusters. Its optional first step predicts genes on one small sequence (typically a
Starship) with several predictors, Tiberius among them.

The code of Tiberius is MIT-licensed (LICENSE at v2.0.9). We could not find a licence for the model weights:
the archive https://bioinf.uni-greifswald.de/bioinf/tiberius/models/fungi.tar.gz holds weights.h5,
model_config.json and model_layers.json and no licence file, and model_cfg/fungi.yaml, model_cfg/README.md and
the README do not say one. What FunSuite does with them:
- FunSuite does not ship or redistribute the weights. `funsuite setup` downloads fungi.tar.gz from your server
  to the user's own machine, checks its size and sha256 (weights.h5: b8be8c45236226aa46efd537fed9a0ef5b0b53066552b5d7ed11e48fc1d58e88),
  and a run loads them with `--model` in a separate process, never importing Tiberius into FunSuite.
- The report records the Tiberius version and the weights' sha256 with every prediction, and the paper is cited
  in our NOTICE and docs.

Could you state the licence of the model weights (for example the MIT licence of the code, CC BY 4.0, or
another), in the repository or in the model directory next to the archive? If a licence is not possible, a
reply here saying that FunSuite users may download the weights and run them with Tiberius unchanged would be
enough for us to record. We ask nothing else of you.

Thank you, <name>
```


### 7.6 gaius-augustus/vipsania: the licence of the model weights (T555): drafted 2026-10-29, NOT sent

Added by T555 (Gene Prediction), in the same practice as 7.5: **a file, not a repository**. The code of Vipsania 1.1.0 is MIT (`LICENSE` of
the tag and of the wheel, GitHub API `license: mit`), and so are its two PyPI-only dependencies. What carries no stated licence is the model `fh1kg88z`
(`latest_checkpoint.weights.h5` and `config.json` under `https://bioinf.uni-greifswald.de/bioinf/vipsania/models/fh1kg88z/`), which `funsuite setup --tools
vipsania` downloads for the user (size and sha256 pinned, never redistributed). Read on 2026-10-29: the model folder has no licence file (the server lists no
directory: 403), and the repository's `README.md`, `docs/*.md` and `pyproject.toml` say nothing of the weights' licence. This is the project's reading, not
legal advice. The same **record** applies as in section 7: nothing here was sent; the maintainer decides whether to send it, from which account, and records
the date and the answer below and in `NOTICE`.

| Upstream | Pinned | Drafted | Sent (date, by whom, where) | Answer (date, licence or permission, link) | Result |
| --- | --- | --- | --- | --- | --- |
| gaius-augustus/vipsania (the `fh1kg88z` model weights) | tag `v1.1.0`, `latest_checkpoint.weights.h5` sha256 `c317ee1b...a51c` | 2026-10-29 | not sent | none | the weights stay downloaded at setup, loaded by Vipsania in its own process |

Contact: the issue tracker, https://github.com/gaius-augustus/vipsania/issues (issues are enabled), or the authors' addresses in the repository's
`pyproject.toml` (Richard Krieg, Mario Stanke). No address is copied here. Replace `<FunSuite repository URL>` and `<name>` before sending.

```text
Title: Licence of the Vipsania model weights (Fungi, fh1kg88z): may FunSuite users download and run them?

Hello, and thank you for Vipsania (Krieg and Stanke, bioRxiv 2026, DOI 10.64898/2026.08.26.747235).

I maintain FunSuite-BGC-NP (<FunSuite repository URL>), an open-source pipeline (AGPL-3.0-or-later) that mines fungal biosynthetic gene clusters. Its
optional first step predicts genes on one small sequence (typically a Starship) with several predictors, Vipsania among them.

The code of Vipsania is MIT-licensed (LICENSE at v1.1.0). We could not find a licence for the model weights: the folder
https://bioinf.uni-greifswald.de/bioinf/vipsania/models/fh1kg88z/ holds config.json and latest_checkpoint.weights.h5 and no licence file, and the README
and docs do not say one. What FunSuite does with them:
- FunSuite does not ship or redistribute the weights. `funsuite setup` downloads the two files from your server to the user's own machine, checks their
  size and sha256 (latest_checkpoint.weights.h5: c317ee1b55a5ac632e10449a48d5b82cb4f7e6329e5734761d6c686ae78ba51c), and a run loads them with
  `vipsania annotate fh1kg88z ... --model_dir` in a separate process, never importing Vipsania into FunSuite.
- The report records the Vipsania version and the weights' sha256 with every prediction, and the paper is cited in our NOTICE and docs.

Could you state the licence of the model weights (for example the MIT licence of the code, CC BY 4.0, or another), in the repository or in the model
folder? If a licence is not possible, a reply here saying that FunSuite users may download the weights and run them with Vipsania unchanged would be
enough for us to record. We ask nothing else of you.

Thank you, <name>
```

### 7.7 ekjotkaurm/FunVFPred-GUI: the licence of `rf_model.joblib` (T715, board decision 81): drafted 2026-11-05, NOT sent

Added by T715, in the same practice as 7.5 and 7.6: **a file, not a repository**. The code of FunVFPred (`ekjotkaurm/FunVFPred`, commit `1909ded170`) is MIT, and so are the
feature matrix, the authors' split and the training script it ships. What carries no stated licence is the trained forest `rf_model.joblib` (1,343,417 bytes, sha256
`f3d642cb...1201`), published only in the separate `ekjotkaurm/FunVFPred-GUI` repository (commit `c3baf5d739`), which has no licence file (the GitHub API reports none). **Since
T715 no run depends on the answer:** a run uses a forest FunSuite retrains at setup from the MIT-licensed files, and the authors' file is only downloaded for the user, compared
with the retrained forest and never redistributed (`funsuite funvfpred --model authors` uses it on request). The query is put to the authors as well, per decision 81, and changes
nothing meanwhile. Nothing here was sent; the maintainer decides whether to send it, from which account, and records the date and the answer below and in `NOTICE`.

| Upstream | Pinned | Drafted | Sent (date, by whom, where) | Answer (date, licence or permission, link) | Result |
| --- | --- | --- | --- | --- | --- |
| ekjotkaurm/FunVFPred-GUI (`rf_model.joblib`) | commit `c3baf5d739`, sha256 `f3d642cb99ad...1201` | 2026-11-05 | not sent | none | downloaded at setup for comparison only; the forest a run uses is FunSuite's retraining from the MIT-licensed files of `ekjotkaurm/FunVFPred` |

Contact: the issue tracker, https://github.com/ekjotkaurm/FunVFPred-GUI/issues (or the code repository's), or the corresponding author of the paper (Kaur and Acharya, *iScience*
29(9):117217, 2026). No address is copied here. Replace `<FunSuite repository URL>` and `<name>` before sending.

```text
Title: Licence of rf_model.joblib (FunVFPred-GUI): may it be downloaded and used with FunVFPred?

Hello, and thank you for FunVFPred (Kaur and Acharya, iScience 2026, DOI 10.1016/j.isci.2026.117217).

I maintain FunSuite-BGC-NP (<FunSuite repository URL>), an open-source pipeline (AGPL-3.0-or-later) that annotates fungal biosynthetic gene clusters. One of its optional
annotators runs FunVFPred on the proteins of a genome, in a separate process, with your own feature functions (predict_virulence.py of ekjotkaurm/FunVFPred, MIT).

The code repository is MIT-licensed and ships the feature matrix, the train/test/validation split and the training script, but not the trained forest. The forest
(rf_model.joblib, 1,343,417 bytes, sha256 f3d642cb99ad4f8f31a4abe6c0bfd622d0fe99d2b40b269367978a873b5f1201) is only in ekjotkaurm/FunVFPred-GUI, which has no licence file.
What FunSuite does with it:
- FunSuite does not ship or redistribute it. `funsuite setup` can download it to the user's own machine (size and sha256 pinned) for comparison only.
- FunSuite's runs use a forest it retrains from the MIT-licensed matrix with the hyper-parameters of Classifier/RF_AAC_DDE_UNIREP.py (100 trees, seed 42) on your
  training split. On the 370 held-out proteins it agrees with your file on 369 (macOS arm64) or all 370 (Linux x86_64), and on your validation set it reaches accuracy 0.7742
  and MCC 0.5510, your Table 2 figures. Every prediction records which forest answered and its sha256, and your paper is cited in our NOTICE and docs.

Could you state the licence of rf_model.joblib (for example the MIT licence of the code), in the repository? If a licence is not possible, a reply saying that FunSuite users
may download the file and run it with FunVFPred unchanged would be enough for us to record. We ask nothing else of you.

Thank you, <name>
```
