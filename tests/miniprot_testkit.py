"""Stand-in for miniprot in the unit tests of Gene Prediction's protein alignment (T558): the one process it replaces is ``miniprot`` itself.

**Every output the fake writes is a real output of miniprot 0.18-r281** (``tests/fixtures/gene_prediction/real/miniprot_af293_locus3k/``: the real program on six 3 kb windows
of *Aspergillus fumigatus* Af293 chromosome 1 against the 16 proteins they hit, the sequence intact and with one frameshift or one in-frame stop, on both strands, and its log),
copied by the fake command, so the unit tier exercises FunSuite's side of the contract (the two commands and their options, the environment, the time limit, the reading of the
log, the cross-checks between miniprot's two descriptions of an alignment, the lesion calls, the tables and the track) without a program. The real miniprot runs in the integration tier.
"""

from __future__ import annotations

import json
import stat
import sys
from pathlib import Path

#: The fake ``miniprot`` command: it reads ``$FAKE_MINIPROT_SCENARIO`` (a JSON file the test wrote), appends each call to the call log, and for an alignment writes the scenario's
#: GFF3 to the standard output and the scenario's log to the standard error.
FAKE_COMMAND = '''#!{python}
import json, os, sys
scenario = json.loads(open(os.environ["FAKE_MINIPROT_SCENARIO"]).read())
argv = sys.argv[1:]
with open(scenario["calls"], "a") as handle:
    handle.write(json.dumps({{"argv": argv, "cwd": os.getcwd(), "env": {{k: v for k, v in os.environ.items() if k.endswith("_NUM_THREADS") or k in ("PATH", "PYTHONPATH", "PYTHONHOME")}}}}) + "\\n")
if argv == ["--version"]:
    print(scenario.get("version", "0.18-r281"))
    sys.exit(0)
import time
if scenario.get("sleep"):
    time.sleep(scenario["sleep"])
rc = scenario.get("exit", 0)
if rc:
    sys.stderr.write(scenario.get("stderr", "miniprot failed\\n"))
    sys.exit(rc)
log = open(scenario["log"]).read() if scenario.get("log") else ""
for old, new in scenario.get("log_replace", []):
    log = log.replace(old, new)
sys.stderr.write(log)
if "-d" in argv:
    open(argv[argv.index("-d") + 1], "w").write("index")
else:
    sys.stdout.write(open(scenario["gff"]).read() if scenario.get("gff") else "##gff-version 3\\n")
'''


def fake_miniprot_environment(root: Path) -> Path:
    """A helper environment holding a fake ``miniprot`` command. Returns the prefix (``FUNSUITE_MINIPROT_ENV``)."""
    bin_dir = root / "env-miniprot" / "bin"
    bin_dir.mkdir(parents=True)
    command = bin_dir / "miniprot"
    command.write_text(FAKE_COMMAND.format(python=sys.executable))
    command.chmod(command.stat().st_mode | stat.S_IXUSR)
    return root / "env-miniprot"


def write_scenario(path: Path, **scenario: object) -> Path:
    path.write_text(json.dumps(scenario), encoding="utf-8")
    return path


def read_calls(path: Path) -> list[dict]:
    """The calls the fake command recorded, in order."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.is_file() else []
