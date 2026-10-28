# ClassyFire entity answers for two stereo InChIKeys (recorded 2026-10-28)

Raw HTTP bodies the public ClassyFire services returned, byte for byte, recorded with `curl` on 2026-10-28
(T462, audit C19, board decision 57), the `User-Agent` `funsuite-bgc-np/T462-check`. The structures are two of the four predicted
by Chemical Structure for the *A. fumigatus* Af293 run of the audit (`results/GCF_000002655.1`): the cyclic dipeptides cyclo(Ala-Trp)
of `BGC_015_NC_007196.1` (`O=C(N[C@H]2Cc(c[nH]3)c1c3cccc1)[C@@H](NC2=O)C`, InChIKey `VDMMFAOUINDEGC-UFBFGSQYSA-N`) and
cyclo(Pro-Tyr) of `BGC_018_NC_007196.1` (`O=C(N[C@H]3Cc2ccc(O)cc2)[C@@H]1CCCN1C3=O`, `LSGOTAXPWMCUCK-RYUDHWBXSA-N`). Response headers are
not kept in the files; the three answers were `HTTP 200`, `application/json`.

| file | request | answer |
| --- | --- | --- |
| `mirror_VDMMFAOUINDEGC-UFBFGSQYSA-N.json` | `GET https://cfb.fiehnlab.ucdavis.edu/entities/VDMMFAOUINDEGC-UFBFGSQYSA-N.json` | `HTTP 200` (`server: waitress`, `via: 1.1 Caddy`, `x-cache: HIT`): the entity of `VDMMFAOUINDEGC-UHFFFAOYSA-N` (`_id` the flat key, SMILES `CC1NC(=O)C(CC2=CNC3=CC=CC=C23)NC1=O`, no stereo layer), `classification_version` 2.1 |
| `mirror_LSGOTAXPWMCUCK-RYUDHWBXSA-N.json` | `GET .../entities/LSGOTAXPWMCUCK-RYUDHWBXSA-N.json` | `HTTP 200`: the entity of `LSGOTAXPWMCUCK-UHFFFAOYSA-N` (`OC1=CC=C(CC2NC(=O)C3CCCN3C2=O)C=C1`), `classification_version` 2.1 |
| `origin_VDMMFAOUINDEGC-UFBFGSQYSA-N.json` | `GET http://classyfire.wishartlab.com/entities/VDMMFAOUINDEGC-UFBFGSQYSA-N.json` | `HTTP 200` (`Server: nginx`, `Date: Mon, 08 May 2023 18:14:37 GMT`): the entity of exactly that key (SMILES `C[C@@H]1NC(=O)[C@H](CC2=CNC3=CC=CC=C23)NC1=O`) |

The two answers for `VDMMFAOUINDEGC` give the same kingdom, superclass, class, subclass and direct parent (Organic compounds, Organic acids and
derivatives, Carboxylic acids and derivatives, Amino acids, peptides, and analogues, Alpha amino acids and derivatives); they differ in the
alternative parents, the substituents and the `_id` / `inchikey` / `smiles` fields. `tests/test_classyfire_stereo_free.py` replays them through
a fake transport.
