"""Cut the served datasets of two Starships down to what sections 4 to 7 of the Starship dashboard read (T802): ``web/src/tests/starshipDashboardClusters.records.json``.

``python3 tests/fixtures/web/starship_dashboard/make_cluster_records.py <server base URL> <out.json> <tag>=<sample key> [<tag>=<sample key> ...]`` does what ``make_records.py`` (T801) does and keeps,
for each cluster, the blocks that file leaves out: the structure of record and the curated structures with their drawings, the structure route, the cores, the analog hits and antiSMASH's core structures, the
classes of the structures, the profiles of the compounds (physicochemical properties, ADMET-AI, Deep-PK), the curated match and the resistance candidates of the BGC summary. The raw bodies of the two
REST services (ClassyFire's and Deep-PK's ``response``) are left out: no reader of the web reads them. Nothing is computed or edited: a record is kept whole or left out.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_records as base  # noqa: E402

base.BGC_KEEP |= {"structure_prediction", "chemical_classification", "bioactivity_properties", "reference_family", "mibig_top_hit", "funbgcs_similar_bgc"}
base.BGC_ANNOTATION_DROP -= {"curated_match", "mibig_analogue", "curated_match_lookup", "funbgcs_entry", "mibig_entry"}
RECONCILIATION_KEEP = ("go_terms", "family_names", "virulence", "resistance")
RAW_BODIES = {"response"}


def without_raw_bodies(value):
    """The raw answer of a REST service is no reader's: ``response`` of a ClassyFire or Deep-PK record."""
    if isinstance(value, dict):
        return {k: without_raw_bodies(v) for k, v in value.items() if k not in RAW_BODIES}
    if isinstance(value, list):
        return [without_raw_bodies(item) for item in value]
    return value


BASE_TRIM = base.trim


def trim(data):
    out = BASE_TRIM(data)
    reconciliation = data["metadata"].get("reconciliation") or {}
    out["metadata"]["reconciliation"] = {k: reconciliation[k] for k in RECONCILIATION_KEEP if k in reconciliation}
    for bgc in out["bgcs"]:
        for key in ("structure_prediction", "chemical_classification", "bioactivity_properties"):
            if key in bgc:
                bgc[key] = without_raw_bodies(bgc[key])
    return out


base.trim = trim
base.RECORDS_NOTE = "tests/fixtures/web/starship_dashboard/make_cluster_records.py: the served merged dataset of each Starship, cut down to what the dashboard's sections 1 to 7 read"

if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    base.main(sys.argv[1], sys.argv[2], sys.argv[3:])
