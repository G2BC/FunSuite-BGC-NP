"""Keep the CAZymes of a kept results tree as BGC Annotate's reconciliation now summarises them (T810).

``PYTHONPATH=src python tests/fixtures/annotation/family_names/make_cazy_families_fixture.py <results tree> <out.json>`` replays ``runner._reconcile`` on the kept evidence tables
(``make_family_names_fixture.replay``: read-only, no annotator runs, nothing downloaded) and writes, for every gene that carries a CAZy family or has a CAZy class, its ``GeneAnnotation``
cut to the fields that name its class and families (the evidence rows, votes and flags are left out), which is what ``web/src/tests/cazyFamilies.records.json`` holds: the real ``subclass``, ``cazy_families`` and ``summary`` of the kept *Fusarium avenaceum*
run's CAZymes. Set ``FUNSUITE_ENZYME_DIR`` to a directory made by ``funsuite setup --tools enzyme`` and run with ``PYTHONPATH=src``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_family_names_fixture import replay  # noqa: E402

#: The classes the kept genes of which are CAZymes (the class map's three CAZy classes).
CAZY_CLASSES = ("carbohydrate_active_enzyme", "cazy_auxiliary_activity", "glycosyltransferase")
#: The fields of a ``GeneAnnotation`` the fixture keeps: what the class and the families say, the level and the words of the summary.
KEPT = ("locus_tag", "role", "level", "protein_class", "subclass", "cazy_families", "summary")


def main(tree: Path, out: Path) -> None:
    scope, result = replay(tree)
    genes = [g for g in result.genes if g.protein_class in CAZY_CLASSES or g.cazy_families]
    empty = next(g for g in result.genes if g.cazy_families == [] and g.protein_class is None and g.role == "unknown_conserved")
    out.write_text(
        json.dumps(
            {
                "sample": scope.sample_id,
                "made_by": "tests/fixtures/annotation/family_names/make_cazy_families_fixture.py: runner._reconcile on the kept evidence tables of the sample (no tool, no search)",
                "reconciliation_version": result.version,
                "genes": [{key: value for key, value in g.model_dump(mode="json").items() if key in KEPT} for g in sorted([*genes, empty], key=lambda g: g.locus_tag)],
            },
            indent=1,
            ensure_ascii=False,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"{out}: {len(genes) + 1} genes of {len(result.genes)}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
