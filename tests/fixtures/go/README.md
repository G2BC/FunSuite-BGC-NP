# `go/` — a small Gene Ontology release for the unit tests (T483)

`go-basic.excerpt.obo` is the header and 181 `[Term]` stanzas of the **Gene Ontology Consortium's `go-basic.obo`, release 2026-08-05**
(data-version `releases/2026-07-26`, https://release.geneontology.org/2026-08-05/ontology/go-basic.obo; sha256 of the whole file
`b08d45b268b8c24ccb2513dbbbc7d4df9f6521c099b413f79eb31e06e0fa3bcc`), copied line for line, so the ids, names, parents, `alt_id`,
`replaced_by` and `subset` lines are GO's own. It holds the terms the tests of `tests/test_go_hygiene.py` and the runner use (the 13
class-level terms, the compound-specific, symbiont and function terms of `resources/go/overpropagation_rules.yaml`, an obsolete
term with a replacement and one without, the do-not-annotate subset, an `alt_id`) and everything they reach (ancestors, `regulates`
targets, `replaced_by` targets). `tests/go_testkit.py` installs it for a test.

**Licence and attribution.** Gene Ontology data from the 2026-08-05 release is made available under the terms of the CC BY 4.0 license
(https://creativecommons.org/licenses/by/4.0/); copyright the Gene Ontology Consortium; provided without warranties (see the
license's disclaimer). The file's header says so (`property_value: terms:license http://creativecommons.org/licenses/by/4.0/`). Cite
Ashburner M et al. 2000, *Nature Genetics* 25:25-29, doi:10.1038/75556, and The Gene Ontology Consortium 2023, *Genetics* 224(1):iyad031,
doi:10.1093/genetics/iyad031. See `NOTICE` and `docs/third_party_licenses.md`.

**Verbatim.** `tests/test_go_hygiene.py::TestTheInstalledRelease::test_the_excerpt_is_verbatim` (integration) compares every stanza with the
installed release. To rebuild the file after moving the pin, copy the stanzas of the terms listed above and their closure from the new
file (the header kept) and re-run the tests.
