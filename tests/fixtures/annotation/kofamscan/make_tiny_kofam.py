"""Build the tiny KOfam-format database of the KofamScan tests (T492): three synthetic profile HMMs and a `ko_list`.

The profiles are built by the real `hmmbuild` (HMMER 3.4, the one in `workflow/envs/kofamscan.yaml`) from small alignments of
real Af293 proteins (`tests/fixtures/annotation/dbcan/proteins.fasta`) and substitution-only copies of them (a fixed seed), so
the file holds no KEGG data: the KO names K99901-K99904 are not KEGG's. The thresholds of `ko_list` are chosen from the scores
the real `hmmsearch` gives the query proteins, so that the tests meet each case: a hit above its KO's threshold (assigned), a hit
below it (not assigned), a KO that has no threshold, and a protein that two KOs hit.

Usage (any python with Biopython-free stdlib; HMMER from the kofamscan env on PATH):
    PATH=<kofamscan env>/bin:$PATH python tests/fixtures/annotation/kofamscan/make_tiny_kofam.py
It rewrites `profiles/*.hmm`, `ko_list` and `proteins.faa` here; `expected_detail.tsv` is KofamScan's own answer
(`exec_annotation -f detail-tsv`), written by the integration test with `--update` semantics left to the maintainer: run
`exec_annotation` by hand as the test does and copy its `-o` file.
"""

from __future__ import annotations

import random
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROTEINS = HERE.parent / "dbcan" / "proteins.fasta"
AMINO = "ACDEFGHIKLMNPQRSTVWY"
#: The part of each source protein the profile is built on (1-based residues 30-189: a 160-residue "domain", so the profiles stay
#: small); the queries are the whole proteins.
DOMAIN = (29, 189)
#: KO -> (source protein, substitution fraction of the copies, copies)
KOS = {
    "K99901": ("AFUA_6G00500", 0.10, 3),
    "K99902": ("AFUA_6G03570", 0.10, 3),
    "K99903": ("AFUA_6G09790", 0.10, 3),
    "K99904": ("AFUA_6G00500", 0.35, 3),
}
QUERIES = ("AFUA_6G00500", "AFUA_6G03570", "AFUA_6G09790", "AFUA_6G00380")


def read_fasta(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    name = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(">"):
            name = line[1:].split()[0]
            out[name] = ""
        elif name:
            out[name] += line.strip()
    return out


def mutate(sequence: str, fraction: float, rng: random.Random) -> str:
    chars = list(sequence)
    for index in rng.sample(range(len(chars)), int(len(chars) * fraction)):
        chars[index] = rng.choice([a for a in AMINO if a != chars[index]])
    return "".join(chars)


def main() -> int:
    proteins = read_fasta(PROTEINS)
    rng = random.Random(20261028)
    (HERE / "profiles").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for ko, (source, fraction, copies) in KOS.items():
            domain = proteins[source][DOMAIN[0] : DOMAIN[1]]
            seqs = [domain] + [mutate(domain, fraction, rng) for _ in range(copies)]
            afa = Path(tmp) / f"{ko}.afa"
            afa.write_text("".join(f">{ko}_{n}\n{s}\n" for n, s in enumerate(seqs)), encoding="utf-8")
            subprocess.run(
                ["hmmbuild", "--amino", "--informat", "afa", "-n", ko, str(HERE / "profiles" / f"{ko}.hmm"), str(afa)],
                check=True, stdout=subprocess.DEVNULL,
            )
    (HERE / "proteins.faa").write_text("".join(f">{name}\n{proteins[name]}\n" for name in QUERIES), encoding="utf-8")
    print("built profiles/ and proteins.faa; now set the thresholds of ko_list from `hmmsearch -T 0` scores")
    return 0


if __name__ == "__main__":
    sys.exit(main())
