# Real CUPP output for the opt-in CUPP annotator (T339)

Genuine data, not a hand-written approximation. It exists so that `cupp` (`src/funsuite_bgc_np/bgc_annotate/cupp_groups.py`)
and its tool module (`src/funsuite_bgc_np/cupp.py`, spec `docs/bgc_annotate.md` §24) are tested against what CUPP 4.0.0
with its 2023.1 library answers for real BGC proteins.

## Provenance

| item | value |
| --- | --- |
| tool | CUPP 4.0.0 (`cupp --version`; its readme calls the release 2.0.0), the `x86_64-apple-darwin` binary of the CUPP 2023 release (Zenodo record 23248714, `CUPP_2023.tar.gz`, md5 `91ab072e9eebac0db6b69dbc67b98d64`, CC BY 4.0), run under Rosetta 2 on an Apple M5 (2026-10-21) |
| library | `lib/2023_CUPP_lib_CUPPlibrary.lib` and `.meta` of that archive (library and meta version `2023.1`, sha256 pinned in `cupp.py`), installed by `bootstrap_cupp` (`funsuite setup --tools cupp`) into a scratch asset root |
| proteins | the thirteen *A. fumigatus* Af293 BGC proteins of `../dbcan/proteins.fasta` (NC_007199.1; the dbCAN fixture's README says what each one is), by locus tag |
| run | `FUNSUITE_CUPP_DIR=<root> funsuite cupp --fasta tests/fixtures/annotation/dbcan/proteins.fasta --output <dir> --cpus 4`, that is `cupp --query query.faa --library <root>/lib/2023_CUPP_lib_CUPPlibrary.lib --cwd <dir>/raw --eratio 0.01 --posthreshold 0.2 --domainmin 16 --overlap 0.4 --cratio 0.5 --cuppconfidence 5 --subfamilyconfidence 3 --output TABS --nproc 4`; 24 s, 10.9 GB of maximum resident memory |

## What is kept

- `query.faa.tsv`: CUPP's own table, byte for byte (`<dir>/raw/query.faa.tsv`): its four `#` lines (program, library and
  meta versions, the column header) and ten annotation lines on eight proteins, seven significant and three marked `!`
  (not significant: a score under `--cuppconfidence` 5):
  - one significant CUPP group on `AFUA_6G00500` (GH75:1.1, EC 3.2.1.132), `AFUA_6G00520` (GT31:36.1, no EC),
    `AFUA_6G03570` (GH3:3.1, EC 3.2.1.21), `AFUA_6G08510` (GH16:21.3, subfamily GH16_18), `AFUA_6G09540` (AA9:17.2) and
    `AFUA_6G12070` (AA7:17.1, the FAD-dependent monooxygenase FmqD);
  - `AFUA_6G09780` (the GH18 chitinase): one significant group (GH18:45.1, EC 3.2.1.14, 221..442) and two marked `!`
    (GH18:35.1 with `!GH18:3.2.1.14`, GH18:58.1 with `!GH18:3.2.1.0`);
  - `AFUA_6G14050` (an AA7 FAD-binding oxidoreductase): only `!AA7:17.1` (score 0.411), so no row, where dbCAN names AA7
    with two methods;
  - no line for `AFUA_6G09660` (GliP), `AFUA_6G09790` (CBM50 for dbCAN), `AFUA_6G12030`, `AFUA_6G12080` (FmqA) and
    `AFUA_6G00380`.
  The order of the lines is the one `--nproc 4` wrote; CUPP writes its lines in the order its threads finish (the same
  lines, sorted, at 1 and 8 CPUs on the 177 BGC proteins of NC_007199.1), so the rows read them by protein.
- The run's log is not kept: it names the scratch path of the query.

The tests read the table as it is (the parser), and a stand-in binary writes it, with each locus tag replaced by the
protein's sequence key as the annotator names its proteins, where the real `cupp` would. The integration test at the end
of `tests/test_annotation_cupp.py` runs the installed binary on the same proteins and compares its lines with this table.
