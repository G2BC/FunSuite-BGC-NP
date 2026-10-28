# Evidence per EC number and the KO cross-reference: whole real entries (T490)

Real UniProtKB/Swiss-Prot text (CC BY 4.0), the data behind `refhits_claims.ec_evidence` and `refhits_db._kegg_orthology`
(board decision 58, comparison rows A11, A08 and A09). `tests/test_refhits_ec_evidence.py` reads all of it.

| file | what it is |
| --- | --- |
| `entries.dat.gz` | five whole entries of release 2026_03's fungal division file (`uniprot_sprot_fungi.dat.gz`, sha256 `f48c375043e2fd0aeab3003ec23fe41c42b3f6a7d5fc00d091f62f6cff0c481f`), cut with their text unchanged (no time stamp in the gzip): ADH1_YEAST (P00330: three ECs in the description, each tagged for itself, `1.1.1.54` only with `ECO:0000305`; `CATALYTIC ACTIVITY` lines for `1.1.1.1` with probable, mixed and experimental evidence), 2NPD_NEUCR (Q01284: an EC experimental through its `CATALYTIC ACTIVITY` line alone), 1A1D_CRYD1 (Q5KMX3: an EC with no tag), ACAC_YEAST (Q00955: `ECO:0000269` on one EC and `ECO:0000250`, by similarity, on the other) and AAAD_PSICU (A0A4P1LYB6: an incomplete description EC and three complete ones from its catalytic lines) |
| `P00330.release_2019_05.dat` | ADH1_YEAST as UniProt release 2019_05 wrote it (entry version 203, taken from UniSave, `https://rest.uniprot.org/unisave/P00330?format=txt&versions=203`, 2026-10-28): the last kind of record that carries a `DR   KO; K13953; -.` line. UniProt stopped writing KO cross-references with release 2020_06 (version 212, release 2020_05, has the line, version 213 does not), so the pinned release has none. |

The five entries of the pinned file also stand for "no `DR   KO` line": none of them, nor any of the 38,451 entries of the file, has one.
