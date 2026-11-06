"""Synthetic BUSCO datasets and proteins for the unit tests of the ``self_resistance`` annotator (T692).

A dataset here has the layout of a real odb12.2 archive where the annotator reads it (``hmms/``, ``scores_cutoff``, ``lengths_cutoff``, ``links_to_ODB12.2.txt``) with
twenty markers. Each ``hmms/*.hmm`` is a real HMMER3 profile that pyhmmer (HMMER 3.4's code) builds from four aligned 90-residue sequences (a random seed and three
copies with 5 % substitutions); each marker's ``scores_cutoff`` is 60 % of the score its own seed gets against its profile, so a protein built from a seed with a few
substitutions scores above the cutoff and an unrelated random protein scores far below it. No real BUSCO file is in the tests: the datasets are CC BY-ND 4.0 and the
package carries only their pins. The numbers are deterministic (``random.Random`` with fixed seeds), so a test can name the proteins it builds.
"""

from __future__ import annotations

import io
import random
from pathlib import Path

AMINO = "ACDEFGHIKLMNPQRSTVWY"
LENGTH = 90
MARKERS = 20
DATASET = "eurotiomycetes_odb12.2"
PHYLUM = "ascomycota_odb12.2"
FALLBACK = "fungi_odb12.2"  # the kingdom set (decision 80, T701)
CLASS_TAXID = 147545
PHYLUM_TAXID = 4890
KINGDOM_TAXID = 4751
#: The fraction of a seed's score that is a marker's cutoff.
CUTOFF_FRACTION = 0.6


def seed(index: int) -> str:
    """The seed protein of marker ``index`` (90 random residues)."""
    rng = random.Random(1000 + index)
    return "".join(rng.choice(AMINO) for _ in range(LENGTH))


def mutate(sequence: str, fraction: float, salt: int = 0) -> str:
    """``sequence`` with ``round(len * fraction)`` distinct positions substituted (a different residue each), deterministically."""
    rng = random.Random(len(sequence) * 7919 + int(fraction * 1000) + salt)
    positions = rng.sample(range(len(sequence)), round(len(sequence) * fraction))
    residues = list(sequence)
    for position in positions:
        residues[position] = rng.choice([a for a in AMINO if a != residues[position]])
    return "".join(residues)


def unrelated(salt: int = 0, length: int = 120) -> str:
    """A random protein of no marker."""
    rng = random.Random(555000 + salt)
    return "".join(rng.choice(AMINO) for _ in range(length))


def marker_id(index: int, taxid: int = CLASS_TAXID) -> str:
    return f"{1000 + index}at{taxid}"


def _profile(number: str, index: int):
    from pyhmmer.easel import Alphabet, TextMSA, TextSequence
    from pyhmmer.plan7 import Background, Builder

    alphabet = Alphabet.amino()
    base = seed(index)
    sequences = [base, *(mutate(base, 0.05, salt) for salt in (1, 2, 3))]
    msa = TextMSA(name=number.encode(), sequences=[TextSequence(name=f"s{i}".encode(), sequence=s) for i, s in enumerate(sequences)]).digitize(alphabet)
    hmm, _, _ = Builder(alphabet).build_msa(msa, Background(alphabet))
    return hmm, alphabet


def write_dataset(root: Path, name: str = DATASET, taxid: int = CLASS_TAXID, markers: int = MARKERS) -> Path:
    """``<root>/lineages/<name>/`` with ``markers`` markers; returns the asset root (``FUNSUITE_BUSCO_LINEAGES_DIR``)."""
    import pyhmmer
    from pyhmmer.easel import DigitalSequenceBlock, TextSequence

    base = root / "lineages" / name
    (base / "hmms").mkdir(parents=True, exist_ok=True)
    scores, lengths, links = [], [], []
    for index in range(markers):
        marker = marker_id(index, taxid)
        hmm, alphabet = _profile(marker.split("at")[0], index)
        buffer = io.BytesIO()
        hmm.write(buffer)
        (base / "hmms" / f"{marker}.hmm").write_bytes(buffer.getvalue())
        block = DigitalSequenceBlock(alphabet, [TextSequence(name=b"seed", sequence=seed(index)).digitize(alphabet)])
        top = next(iter(pyhmmer.hmmsearch([hmm], block)))
        scores.append(f"{marker}\t{round(CUTOFF_FRACTION * top[0].score, 2)}\n")
        lengths.append(f"{marker}\t{float(LENGTH)}\t3.0\n")
        links.append(f"{marker}\tsynthetic group {index}\thttps://v12-2.orthodb.org/?query={marker}\n")
    (base / "scores_cutoff").write_text("".join(scores), encoding="utf-8")
    (base / "lengths_cutoff").write_text("".join(lengths), encoding="utf-8")
    (base / "links_to_ODB12.2.txt").write_text("".join(links), encoding="utf-8")
    (base / "dataset.cfg").write_text(f"name={name}\ndomain=eukaryota\nnumber_of_BUSCOs={markers}\nncbi_taxid={taxid}\nOrthoDB_version=12.2\n", encoding="utf-8")
    return root


def cds(protein: str) -> str:
    """Nucleotides whose length matches ``protein`` (the GenBank of the test carries the translation as a qualifier; the sequence only places the gene)."""
    return "ATG" + "GCT" * (len(protein) - 1) + "TAA"
