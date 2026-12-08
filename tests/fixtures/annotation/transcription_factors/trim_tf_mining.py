"""Cut the real data the candidate-mining script reads down to a fixture (T779).

Usage (from the repository root, with the funsuite package importable)::

    python tests/fixtures/annotation/transcription_factors/trim_tf_mining.py <InterProScan 6 install> <GO asset root> \
        <results folder of the Starbase batch> tests/fixtures/annotation/transcription_factors/mining

It writes, under the output folder, what ``src/funsuite_bgc_np/resources/tf/mine_tf_candidates.py`` reads, each file a verbatim
excerpt of the real one: ``entries.json`` (InterPro 110.0: the records of :data:`KEEP_ENTRIES`, of their member signatures
that are not PANTHER subfamilies, of :data:`KEEP_SIGNATURES` and of every accession the kept genes match), ``goterms.ipr.json``
(InterPro2GO of those entries), ``go-basic.obo`` (the header and the stanzas of the GO terms they name, with every ancestor)
and ``batch/<sample>/d_step2_bgc_annotate/{interproscan/interproscan.json,bgc_annotate.json}`` for the genes of :data:`KEEP_GENES`
(the result of the kept InterProScan run, its GO and pathway cross-references dropped; of ``bgc_annotate.json`` only each gene's
``locus_tag`` and ``role``, the two keys the script reads). The same input gives the same bytes. README.md says what each is for.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from funsuite_bgc_np.go_ontology import GoOntology

#: InterPro entries kept: a listed one (IPR001138), tier 1 (IPR051059 family, IPR039355, IPR000524 GntR: bacterial, IPR046347: a
#: homologous superfamily), tier 2 (IPR013700), a transposable-element DNA-binding domain InterPro2GO does not map (IPR006600:
#: the test gives it a mapping to exercise the rule) and one with no transcription-factor mapping at all (IPR000719).
KEEP_ENTRIES = ("IPR000524", "IPR000719", "IPR001138", "IPR006600", "IPR013700", "IPR039355", "IPR046347", "IPR051059")
#: Unintegrated signatures kept for tier 3: one that states a transcription factor (PTHR37012), one that does not (cd05251 is
#: kept with a keyword in its name; cd18186 is a BTB domain) and a listed one's neighbours; and the three member signatures that
#: group D's decisions accept through the entry each is integrated in (G3DSA:3.90.430.10 and SSF57879 of IPR036395, PR00043 of IPR002112).
KEEP_SIGNATURES = ("PTHR37012", "cd18186", "cd05251", "PTHR10015", "G3DSA:3.90.430.10", "SSF57879", "PR00043")
#: (sample, locus tag): two genes of the list (IPR001138 beside IPR051059) and four whose role is unknown_conserved.
KEEP_GENES = (
    ("SSB000034.1", "SSB000034.1_g00030"),
    ("SSB000145.1", "SSB000145.1_g00830"),
    ("SSB000115.1", "SSB000115.1_g01090"),
    ("SSB000142.1", "SSB000142.1_g00190"),
    ("SSB000251.1", "SSB000251.1_g00430"),
    ("SSB002298.1", "SSB002298.1_g00550"),
)
DROPPED_KEYS = ("goXRefs", "pathwayXRefs")


def _strip(value):
    if isinstance(value, dict):
        return {key: _strip(item) for key, item in value.items() if key not in DROPPED_KEYS}
    if isinstance(value, list):
        return [_strip(item) for item in value]
    return value


def main(install: Path, go_root: Path, batch: Path, out: Path) -> None:
    data = install / "data" / "interpro" / "110.0"
    entries = json.loads((data / "entries.json").read_text(encoding="utf-8"))
    ipr_go = json.loads((data / "goterms.ipr.json").read_text(encoding="utf-8"))

    wanted = set(KEEP_ENTRIES) | set(KEEP_SIGNATURES)
    for sample, tag in KEEP_GENES:
        run = json.loads((batch / sample / "d_step2_bgc_annotate" / "interproscan" / "interproscan.json").read_text(encoding="utf-8"))
        (result,) = [r for r in run["results"] if tag in {x["id"] for x in r["xref"]}]
        for match in result["matches"]:
            signature = match["signature"]
            wanted.add(signature["accession"])
            if signature.get("entry"):
                wanted.add(signature["entry"]["accession"])
    kept_entries = {
        accession: record
        for accession, record in entries.items()
        if accession in wanted or (record.get("integrated") in KEEP_ENTRIES and ":SF" not in accession)
    }
    kept_ipr_go = {ipr: terms for ipr, terms in ipr_go.items() if ipr in kept_entries}

    # the GO stanzas: every term the kept entries name, its ancestors, and the three roots the script looks under
    ontology = GoOntology.from_files(go_root)
    terms = {"GO:0003700", "GO:0003677", "GO:0006355"}
    for names in kept_ipr_go.values():
        for name in names:
            primary = ontology.check(name).primary_id
            if primary:
                terms |= {primary, *ontology.ancestors(primary)}
    text = (go_root / "go-basic.obo").read_text(encoding="utf-8")
    header, *stanzas = re.split(r"\n(?=\[Term\]\n)", text)
    kept_stanzas = [s for s in stanzas if (m := re.search(r"^id: (GO:\d+)$", s, re.M)) and m.group(1) in terms]

    out.mkdir(parents=True, exist_ok=True)
    (out / "entries.json").write_text(json.dumps(kept_entries, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    (out / "goterms.ipr.json").write_text(json.dumps(kept_ipr_go, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    (out / "go-basic.obo").write_text("\n".join([header.rstrip("\n") + "\n", *(s.rstrip("\n") + "\n" for s in kept_stanzas)]), encoding="utf-8")

    for sample, tag in KEEP_GENES:
        source = batch / sample / "d_step2_bgc_annotate"
        target = out / "batch" / sample / "d_step2_bgc_annotate"
        (target / "interproscan").mkdir(parents=True, exist_ok=True)
        run = json.loads((source / "interproscan" / "interproscan.json").read_text(encoding="utf-8"))
        (result,) = [r for r in run["results"] if tag in {x["id"] for x in r["xref"]}]
        kept = {key: value for key, value in run.items() if key != "results"} | {"results": [_strip({**result, "xref": [x for x in result["xref"] if x["id"] == tag]})]}
        (target / "interproscan" / "interproscan.json").write_text(json.dumps(kept, indent=1) + "\n", encoding="utf-8")
        genes = json.loads((source / "bgc_annotate.json").read_text(encoding="utf-8"))["genes"]
        (role,) = [g["role"] for g in genes if g["locus_tag"] == tag]
        (target / "bgc_annotate.json").write_text(json.dumps({"genes": [{"locus_tag": tag, "role": role}]}, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
