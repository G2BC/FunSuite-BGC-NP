# Test fixtures

Real upstream output that the parser and wrapper tests are bound to. Every directory holds files
a wrapped tool actually wrote, never a hand-written approximation. Its own `README.md` records
the provenance: tool version or clone commit, input, exact command, run date, and which files
were left out and why. Synthetic inputs (mock BGCs, generated GenBank records) are built inside
the tests themselves, not stored here. Two directories hold reference data instead of a tool's
output: `annotation/`, records selected from two databases (MIBiG 4.0, UniProtKB/Swiss-Prot) by
its own script from pinned, checksummed files; its README gives the sources, the rules and the
licences; and `af293/`, the audit's curated ground truth of *A. fumigatus* Af293 with its citations
(a change to it is a pull request that carries its citation). The one exception to "never an approximation" is `gene_prediction/` (T546): small **synthetic** inputs of Step 0's input guard (random bases from a seeded generator, written by `make_synthetic_fixtures.py`), committed because the command's own check reads files.

| directory | upstream output | tests |
| --- | --- | --- |
| [`annotation/`](annotation/README.md) | the BGC Annotate gold set (T264): 151 fungal genes labelled by their MIBiG 4.0 gene-function category mapped to a role, 8 Swiss-Prot negative controls and 8 class exemplars (`gold/gold_expected.tsv`, `curation_status=auto` until the user's review), the leakage list of the benchmark, and `tiny.faa`, 21 proteins (one per class the annotators need) named by sequence key; written by `make_gold_set.py` | `test_annotation_fixtures.py` |
| [`af293/`](af293/README.md) | the Af293 ground truth (T459): the audit's 21 characterised clusters (`af293_ground_truth.csv`: its 19 columns unchanged, then the evidence class `experimentally_bounded` / `literature_gene_set` / `not_stated`, the scoring use, and what T459 checked against RefSeq, Crossref and MIBiG 4.0), the RefSeq extents of their 158 locus tags (`af293_locus_tags.tsv`, written by `build_locus_tags.py` from GCF_000002655.1's GFF3), every coordinate 1-based inclusive; reference data, not a tool's output | `test_af293_ground_truth.py` (unit; one integration test with `FUNSUITE_AF293_GFF3`); `test_af293_regression.py` (integration, T449: reads a real Af293 results tree named by `FUNSUITE_AF293_RESULTS`) and `test_af293_metrics.py` (unit: its metrics) |
| [`gene_prediction/`](gene_prediction/README.md) | synthetic inputs of Step 0's input guard (T546), not a tool's output: a one-record GenBank and FASTA, a two-record FASTA, an annotated GenBank, a protein FASTA and a FASTA with lowercase and IUPAC codes; `make_synthetic_fixtures.py` writes them from a seeded generator | `test_gene_prediction_input_guard.py` |
| [`antismash/`](antismash/README.md) | antiSMASH 8.0.4 JSON slice and `region001.gbk` (*A. fumigatus* Af293, gliotoxin region) | `test_consolidation.py`, `test_consolidator.py`, `test_chemical_structure.py` |
| [`annotation/antismash_harvest/`](annotation/antismash_harvest/README.md) | antiSMASH 8.0.4 13-toggle (`full`) run of *A. fumigatus* Af293 chromosome 6, trimmed by `trim_antismash_json.py` to ten genes of five regions and two genes outside them: all 22 modules the run wrote, each cut to those genes and to two ranked references per region, the domain features without their translations (183 KB) | `test_annotation_antismash_harvest.py` (T267) |
| [`annotation/interproscan_ingest/`](annotation/interproscan_ingest/README.md) | the genome-wide InterProScan 6.0.3.0 run (every free member and SignalP 6) of 37 proteins of *A. fumigatus* Af293 chromosome 6 and the SMIPS run on it, trimmed by `trim_interproscan_run.py` to five proteins, without the PROSITE, SMART and SignalP matches (licences, README): the run's record, JSON, TSV and proteome, SMIPS's anchor table, proteome and record | `test_annotation_interproscan.py` (T268) |
| [`annotation/localization/`](annotation/localization/README.md) | the genome-wide InterProScan 6.0.3.0 run of *A. fumigatus* Af293 chromosome 6, trimmed by `trim_localization_run.py` to seven BGC genes and to DeepTMHMM2's and TMbed's matches (SignalP 6 dropped for its licence; no DeepLoc 2.1 output: README): the run's record, JSON, TSV and proteome | `test_annotation_localization.py` (T275) |
| [`annotation/transcription_factors/`](annotation/transcription_factors/README.md) | the genome-wide InterProScan 6.0.3.0 run of *A. fumigatus* Af293 chromosome 6, trimmed by `trim_tf_run.py` to twelve proteins (GliZ, Zn(2)Cys(6), bZIP, C2H2, a Psq DBD beside a Tc5 transposase domain, conditional-only, no match, three outside the BGCs) and to the matches the TF annotator reads, and DIAMOND 2.2.8's table of the same proteins against the known regulators | `test_annotation_tf.py` |
| [`annotation/catalytic_integrity/`](annotation/catalytic_integrity/README.md) | the 22 Pfam 38.2 models of the catalytic-site rules (`pfam_rules.hmm.gz`, the release's own text, written by `src/funsuite_bgc_np/resources/build_catalytic_rules.py`), the 43 pinned UniProtKB reference sequences of the rules (`references.faa`), and T316's InterProScan 6.0.3.0 run of the BGC proteins of *A. fumigatus* Af293 chromosome 6, trimmed by `trim_catalytic_run.py` to fourteen proteins and to their Pfam matches of the rules' models and their PIRSR, CDD and SFLD site matches | `test_annotation_catalytic.py` (T277) |
| [`annotation/p450/`](annotation/p450/README.md) | T316's InterProScan 6.0.3.0 run of the BGC proteins of *A. fumigatus* Af293 chromosome 6, trimmed by `trim_p450_fixture.py` to eight proteins (the six P450s and two that are not) and to their Pfam, PANTHER and IPR001128-integrated matches; the PANTHER matches of T326's run with upstream's fixed TreeGrafter (four P450s placed in subfamilies); the real rows of `reference_homology`, `eggnog_mapper`, `localization` and `catalytic_integrity` for the eight; and, made by `make_controls_rows.py`, the rows of `funsuite refhits` (full and benchmark databases) and `funsuite eggnog` on the gold set's CYP51/CYP61 controls and GliC, with their sequences | `test_annotation_p450.py` (T278) |
| [`annotation/claims/`](annotation/claims/README.md) | twelve whole UniProtKB/Swiss-Prot 2026_03 fungal entries (`entries.dat.gz`), the validation sample of T445's claim categories (275 `FUNCTION` sentences drawn from the whole file by a seeded hash, with a blind copy for a second annotator and the provisional reading of the one who wrote the patterns) and a held-out check of 60 more; their scripts | `tests/test_refhits_claims.py` |
| [`annotation/ec_evidence/`](annotation/ec_evidence/README.md) | five whole UniProtKB/Swiss-Prot 2026_03 fungal entries (`entries.dat.gz`: ECs with their own evidence codes, one experimental through its `CATALYTIC ACTIVITY` line alone, one untagged) and ADH1_YEAST as release 2019_05 wrote it (`P00330.release_2019_05.dat`, the last kind of record with a `DR   KO` line) | `tests/test_refhits_ec_evidence.py` (T490) |
| [`refhits/`](refhits/README.md) | T491: six real entries of the MIBiG 5.0rc1 archive (verbatim JSON), three real NCBI nuccore records as E-utilities served them (AY838877.1, PV026309.1 and the slice CM000174.1:3010494..3035305) and the content manifest of those entries; `make_mibig5_fixture.py` | `tests/test_refhits_db.py` (with `tests/refhits_mibig_testkit.py`, a small NCBI Taxonomy index) |
| [`annotation/reference_homology/`](annotation/reference_homology/README.md) | a few records of each characterized-reference source in its own layout (MIBiG 4.0, MITE 1.32, Swiss-Prot 2026_03, FunBGCs at `654b43f`; `sources/`), DIAMOND 2.2.8's real tables for nine *A. fumigatus* Af293 BGC proteins against the four databases `funsuite setup --tools refhits` built, those proteins, and the metadata of every reference the tables name (`refs/`); written by `trim_refhits_fixture.py` | `test_annotation_refhits.py` (T270) |
| [`annotation/eggnog_mapper/`](annotation/eggnog_mapper/README.md) | eggNOG-mapper 3.0.0-beta6's real output (annotations, seed orthologs, dropped queries) for ten *A. fumigatus* Af293 BGC proteins against the eggNOG 7 data, the GO terms (`go-basic.obo` 2026-03-25), taxonomic levels (`eggnog.taxa.db`) and NCBI COG 2024 lines they name, written by `trim_eggnog_fixture.py` | `test_annotation_eggnog.py` (T271) |
| [`annotation/kofamscan/`](annotation/kofamscan/README.md) | KofamScan 1.3.0's real detail table for four *A. fumigatus* Af293 proteins against a tiny KOfam-format database of four synthetic profile HMMs (made by the real `hmmbuild`; invented KO names, no KEGG data) and its `ko_list`, written by `make_tiny_kofam.py` | `test_annotation_kofamscan.py` (T492) |
| [`annotation/dbcan/`](annotation/dbcan/README.md) | run_dbcan 5.2.9's real tables (overview, dbCAN HMM, dbCAN-sub, DIAMOND) for thirteen *A. fumigatus* Af293 BGC proteins against the dbCAN databases of release `db_v5-2-9_5-5-2026`, and the proteins, written by `trim_dbcan_fixture.py` | `test_annotation_cazy.py` (T272) |
| [`annotation/cupp/`](annotation/cupp/README.md) | CUPP 4.0.0's real table (its 2023.1 library, the CUPP 2023 release of Zenodo record 23248714) for the thirteen *A. fumigatus* Af293 BGC proteins of `annotation/dbcan/proteins.fasta`: seven significant CUPP groups and three marked not significant | `test_annotation_cupp.py` (T339) |
| [`annotation/hitec/`](annotation/hitec/README.md) | five Swiss-Prot entries of fungi whose EC number is experimentally evidenced (`P00330`, `P00549`, `P13006`, `P07262`, `Q00955`, the last 2,233 residues, which the model scores in four windows), as UniProt served them on 2026-10-28, for the integration test that runs the real HIT-EC 2.0.0 checkpoint (T471; in-sample: a smoke test) |
| [`annotation/merops/`](annotation/merops/README.md) | 37 records of MEROPS 12.5's `meropsscan.lib` and 13 statements of its `family.sql` (GNU Library General Public License), DIAMOND 2.2.8's real table for nine *A. fumigatus* Af293 proteins against the installed MEROPS database, and the proteins, written by `trim_merops_fixture.py` | `test_annotation_merops.py` (T273) |
| [`go/`](go/README.md) | the header and 181 stanzas of the Gene Ontology Consortium's `go-basic.obo`, release 2026-08-05 (CC BY 4.0), copied unchanged: the 13 class-level terms, the compound-specific, symbiont and function terms of the over-propagation rules, an obsolete term with and without a replacement, the do-not-annotate subset, an `alt_id`, and everything they reach | `test_go_hygiene.py`, `test_annotation_runner.py`, `test_annotation_interproscan.py` (T483) |
| [`annotation/tcdb/`](annotation/tcdb/README.md) | 91 records of TCDB's FASTA, 12 lines of its family table, 71 of its substrate table and the 66 class, subclass and family lines of its TC-System page, as tcdb.org served them on 2026-10-21 (the site's text: CC BY-SA 3.0 Unported and the GNU FDL), DIAMOND 2.2.8's real table for twelve *A. fumigatus* Af293 proteins against the installed TCDB database, and the proteins, written by `trim_tcdb_fixture.py` | `test_annotation_tcdb.py` (T274) |
| [`annotation/context_ingest/`](annotation/context_ingest/README.md) | the consolidated report of *A. fumigatus* Af293 chromosome 6 (T268's tree with CoreFinder, the demo's starfish run and `funsuite consolidate --run-corefinder --captain-max-distance-bp 100000`), trimmed by `trim_consolidated_report.py` to three BGCs (CoreFinder labels both ways, BiG-SCAPE families, MIBiG and FunBGCs hits, f-BGM core enzymes, three starfish captains) and the translations of their 66 genes | `test_annotation_context.py` (T269) |
| [`antismash_cassis/`](antismash_cassis/README.md) | antiSMASH 8.0.4 `full`-profile run of *A. fumigatus* Af293 chromosome 6, trimmed: the run JSON (the six areas, the CASSIS module's 11 predictions, KnownClusterBlast top hits) and the six region GenBanks (CDS without translations, region and subregion features) | `test_consolidation.py` (T259) |
| [`bgc_mac/`](bgc_mac/README.md) | an antiSMASH region and the BGC-MAC / BGC-MAP CSVs upstream `experiment/predict_new.py` wrote for it | `test_bgc_mac_map.py`, `test_bigscape.py` |
| [`bigscape/`](bigscape/README.md) | BiG-SCAPE 2.0.3 `bigscape.db` and `output_files/` of four runs sharing one database | `test_bigscape.py` |
| [`chamois/`](chamois/README.md) | CHAMOIS 0.2.2 `chamois predict --cds` on the two fixture antiSMASH regions (gliotoxin, terpene) through the FunSuite wrapper: the AnnData HDF5 output, its JSON export and the `funsuite chamois` payload | `test_chamois.py` |
| [`cassis/`](cassis/README.md) | `cassis.pl` run on Af293 chromosome 6, anchor `AFUA_6G09660` (`_all_predictions.csv`, promoter table, cluster directory) | `test_consolidation.py`, `test_icsbgc.py` |
| [`classyfire/`](classyfire/README.md) | raw HTTP bodies of the ClassyFire entity services for two stereo InChIKeys of the Af293 run, recorded with `curl` on 2026-10-28: the Fiehn mirror's answers (the entity of the flat key, `UHFFFAOYSA`) and the Wishart origin's answer for one (the entity of exactly that key) | `test_classyfire_stereo_free.py` (T462) |
| [`deeppk/`](deeppk/README.md) | raw HTTP bodies of the public Deep-PK web service (submission, running / failed / finished polls, refused input, HTTP 400 and 500 answers), recorded with `curl` on 2026-09-28; the finished jobs hold aspirin alone and caffeine + aspirin | `test_deeppk.py` |
| [`funbgcex/`](funbgcex/README.md) | FunBGCeX 1.0.1 `allBGCs.csv` of *A. fumigatus* Af293 chromosome 6 (10 BGC rows, six with a "Similar BGC" entry of the FunBGCs database) and its `<genome>_analysis.csv` trimmed to the proteins of the ten spans and their neighbours (81 of 1,248; the 14 it calls core, T327) | `test_consolidation.py` |
| [`icsbgc/`](icsbgc/README.md) | `<sample>_ics_summary.json` / `.tsv` of the icsbgc wrapper: one `cassis.pl`-delimited locus on Af293 chromosome 5 and the empty summary of chromosome 6 (no PF05141 anchor gene) | `test_consolidation.py` |
| [`mibig/`](mibig/README.md) | DIAMOND hits and antiSMASH KnownClusterBlast rankings for the gliotoxin region | `test_mibig_blast.py` |
| [`npclassifier/`](npclassifier/README.md) | what the GNPS2 NP-Classifier service answered for 71 SMILES on 2026-10-06 (upstream's four fields), the oracle the local models are compared with | `test_npclassifier_real.py` (integration) |
| [`routing/`](routing/README.md) | trimmed byte-for-byte excerpts of real BGC Mining output (antiSMASH 8.0.4 region GenBank features and `active_site_finder`, FunBGCeX 1.0.1 `<genome>_analysis.csv`, the consolidated `ToolEvidence`) for the demo Af293 chromosome 6, `GCF_000585535.1` and `Rickiella_edulis`: the per-core routing evidence of Chemical Structure, and one real older Chemical Structure record | `test_routing_evidence.py`; with `routing_cases.json` (21 real BGCs: the T227 cores, the MIBiG hit, the FunBGCs hit, the CoreFinder votes, the A-domain calls and the route the approved appendix gives each) and the committed snapshots of antiSMASH 8.0.4's rule names, FunBGCeX 1.0.1's labels and f-BGM's families, `test_structure_routing.py` and `test_routing_mapping.py` (T228); with the `nrps_pks` `region_predictions` of the three antiSMASH JSON excerpts, `test_routing_analog_hint.py` (T229) |
| [`smips/`](smips/README.md) | `smips.pl` tables (`.anchor_genes.csv`, `.anchor_gene_domains.csv`) for nine Af293 proteins on a hand-assembled InterProScan-layout table; [`smips/interproscan6/`](smips/interproscan6/README.md): a real InterProScan 6 run (6.0.2.2 in T80, re-measured on 6.0.3.0 in T255 with identical rows; InterPro 110.0, Docker) on all 1248 proteins of Af293 chromosome 6, and `smips.pl` on its TSV. **Its TSV, tables, `annotation.tsv` and log are not tracked** (PROSITE and SMART terms; the README there says why and how to regenerate them), so the tests that read them are `integration` tests and skip without them | `test_cassis.py`, `test_consolidation.py` |
| [`starfish/`](starfish/README.md) | starfish 1.1.0 single-genome chain on Af293 (`GCF_000002655.1`) via `funsuite starfish` in a linux/amd64 container (metaeuk 6.a5d39d9, HMMER 3.3.2, bedtools 2.30.0): `annotate`'s `.filt_intersect.*` and rename tables, `sketch`'s `.bed`/`.mat`, the family `hmmsearch --tblout`, the run manifest and ID maps; `no_gene_models/` is the same assembly without gene models (`.filt.*`) | `test_starfish_parser.py` |

Wrapped tools with no fixture here yet: f-BGM (`putative_BGC.csv`). Its tests build the upstream layout in `tmp_path`. starfish's element files (`.elements.*`) are
never produced: FunSuite runs starfish on one genome (decision 7).

## Adding a fixture

1. Produce it with the real tool through the FunSuite wrapper, and write a `README.md` with the
   provenance above.
2. Keep it small: drop the files the parser never reads and list them in the README.
3. Track it with `git add -f`. `.gitignore` ignores `*.tsv`, `*.csv`, `*.fasta`, `*.log`,
   `*.gff*` and more everywhere, so a plain `git add` silently leaves those files out. Confirm
   with `git status --ignored tests/fixtures` that nothing under the directory is still ignored.
   An untracked fixture passes locally but fails CI, which runs on a fresh checkout. The one
   exception is a fixture whose files cannot be redistributed (`smips/interproscan6/`, T121): its
   README says which files stay untracked and why, and every test that reads them is marked
   `integration` and takes the `interproscan6_fixture` fixture of `tests/conftest.py`, which skips
   naming the missing files.

## Test tiers

`tests/conftest.py` defines three tiers (marks registered in `pyproject.toml`):

- **`unit`** (the default): runs on a fresh checkout in the root `funsuite-bgc-np` env, with
  git and perl on PATH. It uses no `funsuite setup` assets, `third_party/` clones, per-tool
  envs, network, or files under `results/` or `data/`, and it does not see the variables the
  host exports for the package: before each non-integration test `conftest.py` removes every
  `FUNSUITE_*` variable (tool envs, asset roots, `FUNSUITE_PFAM_PATH`, `FUNSUITE_BIGSCAPE_REFERENCE_DIR` and
  its retired name `FUNSUITE_BIGSCAPE_MIBIG`, `FUNSUITE_MIBIG_DIR`, ...) and the unprefixed ones of `UNPREFIXED_HOST_VARIABLES`
  (`PFAM_PATH`, `MIBIG_DB_DIR`, `AUGUSTUS_CONFIG_PATH`, `FBGM_SCRIPT`, `COREFINDER_SCRIPT`,
  `TORCH_HOME`, `XDG_CACHE_HOME`). A fixture-reading test that needs one sets it itself.
  Since T99 a wrong value is a hard failure in the code, so a variable left in a developer's
  shell would otherwise break the tier on that one machine. Integration tests keep the host's
  values.
- **`heuristic`**: same requirements; pins a FunSuite heuristic (`method:
  funsuite-heuristic:<name>`).
- **`integration`**: needs any of the above; skips while naming what is missing. The Af293
  regression test (`test_af293_regression.py`, T449) needs a real results tree of *A. fumigatus*
  Af293 named by `FUNSUITE_AF293_RESULTS` (read-only; `af293/README.md` says how to make a current
  one with `funsuite consolidate` on a copy of the host's tree); one test of
  `test_af293_ground_truth.py` needs the RefSeq GFF3 in `FUNSUITE_AF293_GFF3`.

A skip outside the integration tier fails the run. CI (`.github/workflows/ci.yml`) runs
`python -m pytest -m "not integration"`, so a test that reads these fixtures belongs to the unit
or heuristic tier, except the tests of the untracked `smips/interproscan6/` files (T121), which
are `integration` and skip on a checkout that lacks them.

The Snakemake dry run reads `.tests/integration/config/samples.tsv`, which is tracked with
`git add -f` for the same reason.
