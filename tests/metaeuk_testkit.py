"""Stand-in for MetaEuk in the unit tests of the Gene Prediction protein search (T563): the one process it replaces is ``metaeuk`` itself.

**Every output a fake module writes is a real output of MetaEuk 7.bba0d80** (``tests/fixtures/gene_prediction/real/metaeuk_*``: a run on a 60 kb fragment of
*Aspergillus fumigatus* Af293 chromosome 1, and a run of ``funsuite metaeuk`` on a Starbase Starship against the whole evidence database), copied by
the fake module that writes it, so the unit tier exercises FunSuite's side of the contract (the six commands and their options, the environment, the time limit,
the reading of the options table, the cross-checks between MetaEuk's outputs, the tables and the EVM track) without a database or a search. The real
MetaEuk runs in the integration tier.
"""

from __future__ import annotations

import json
import stat
import sys
from pathlib import Path

#: The fake ``metaeuk`` command: it reads ``$FAKE_METAEUK_SCENARIO`` (a JSON file the test wrote), appends each call to the call log and writes what the
#: scenario says for the module it was asked to run.
FAKE_COMMAND = '''#!{python}
import json, os, shutil, sys, time
scenario = json.loads(open(os.environ["FAKE_METAEUK_SCENARIO"]).read())
argv = sys.argv[1:]
module = argv[0] if argv else ""
with open(scenario["calls"], "a") as handle:
    handle.write(json.dumps({{"argv": argv, "cwd": os.getcwd(), "env": {{k: v for k, v in os.environ.items() if k.endswith("_NUM_THREADS") or k in ("PATH", "PYTHONPATH", "PYTHONHOME")}}}}) + "\\n")
sleep = scenario.get("sleep", {{}}).get(module)
if sleep:
    time.sleep(sleep)
rc = scenario.get("exit", {{}}).get(module, 0)
if rc:
    sys.stderr.write(scenario.get("stderr", {{}}).get(module, "MetaEuk failed\\n"))
    sys.exit(rc)

def put(path, name):
    source = scenario["files"].get(name)
    if source is None:
        open(path, "w").close()
    else:
        shutil.copyfile(source, path)

if module == "version":
    print(scenario.get("version", "7.bba0d80"))
elif module == "createdb":
    for suffix in ("", ".dbtype", ".index", ".lookup", ".source", "_h", "_h.dbtype", "_h.index"):
        open(argv[2] + suffix, "w").close()
elif module == "predictexons":
    contigs, target, calls, tmp = argv[1:5]
    os.makedirs(tmp, exist_ok=True)
    sys.stdout.write("predictexons " + " ".join(argv[1:]) + "\\n\\n")
    table = open(scenario["options_table"]).read() if scenario.get("options_table") else ""
    for old, new in scenario.get("table_replace", []):
        table = table.replace(old, new)
    sys.stdout.write(table)
    sys.stdout.write("\\n" + scenario.get("search_log", ""))
    for suffix in ("", ".dbtype", ".index"):
        open(calls + suffix, "w").close()
elif module == "reduceredundancy":
    for name in (argv[2], argv[3]):
        for suffix in ("", ".dbtype", ".index"):
            open(name + suffix, "w").close()
elif module == "unitesetstofasta":
    database, prefix = os.path.basename(argv[3]), argv[4]
    kind = "predictions" if database == "preds" else "calls"
    put(prefix + ".headersMap.tsv", kind + ".headersMap.tsv")
    put(prefix + ".fas", kind + ".fas")
    put(prefix + ".codon.fas", kind + ".codon.fas")
    put(prefix + ".gff", kind + ".gff")
elif module == "groupstoacc":
    put(argv[4], "groups.tsv")
else:
    sys.stderr.write("unknown module " + module + "\\n")
    sys.exit(3)
sys.stdout.write(scenario.get("console", ""))
'''


def fake_metaeuk_environment(root: Path) -> Path:
    """A helper environment holding a fake ``metaeuk`` command. Returns the prefix (``FUNSUITE_METAEUK_ENV``)."""
    bin_dir = root / "env-metaeuk" / "bin"
    bin_dir.mkdir(parents=True)
    command = bin_dir / "metaeuk"
    command.write_text(FAKE_COMMAND.format(python=sys.executable))
    command.chmod(command.stat().st_mode | stat.S_IXUSR)
    return root / "env-metaeuk"


def write_scenario(path: Path, **scenario: object) -> Path:
    path.write_text(json.dumps(scenario), encoding="utf-8")
    return path


def read_calls(path: Path) -> list[dict]:
    """The calls the fake command recorded, in order."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.is_file() else []
