# Feature cards from the 2026-10-23 scientific audit (Af293)

Numbers are provisional; the board's last existing card was T436. Curated-retrieval cards T437–T441 were written by the curated-retrieval track (separate artifacts). Order = suggested implementation order.

| Card | Title | Audit issue | Priority |
|---|---|---|---|
| T442 | One shared parser for antiSMASH `Orig. start/end` that understands fuzzy `<`/`>` markers | C01 | essential |
| T447 | Annotators are not detectors: CoreFinder (and BiG-SCAPE, MIBiG search) excluded from `tool_count` and tier | C10 | essential |
| T444 | MIBiG/KnownClusterBlast hits carry taxon relation, data version and size-aware metrics; 'no hit' never means novel | C03, C04 | essential |
| T445 | Swiss-Prot experimental evidence is read per claim (sentence-level ECO), not per entry | C05 | essential |
| T443 | Consensus BGC core and envelope extents, supercluster splitting, and evidence-type tiers | C02, C11 | essential (decision first) |
| T448 | Run manifest and content-addressed reuse: input checksum, FunSuite commit, effective parameters, tool/DB versions, resolved envs | C13, C14 | essential |
| T449 | Python 3.10/3.11 `joinpath` bug, hermetic unit tier and an Af293 scientific regression test | C16, C17 | strongly recommended |
| T450 | Locked environments: Snakemake pin files, strict conda-forge/bioconda channels, versioned env for the core rules, `runtime` resources | C15, C20 | strongly recommended |
| T446 | f-BGM selection threshold: replace the per-genome 1 % quantile with an externally calibrated absolute score (decision card) | C07 | strongly recommended (decision) |
| T451 | BiG-SCAPE configuration: reference-anchored family assignment in single-genome mode, cross-tool comparability, GCFs only for cohorts | C12 | strongly recommended |
| T452 | Step status levels (complete / degraded / failed) for every step, with REST-service results labelled non-reproducible | C19 | strongly recommended |
| T437–T441 | Curated gene-annotation and BGC-product retrieval (taxon tiers, own-record E1, MIBiG metadata, curated products S1–S4, hold-out validation) | C03, C06, C08, C09, C17 | essential (user feature) |
