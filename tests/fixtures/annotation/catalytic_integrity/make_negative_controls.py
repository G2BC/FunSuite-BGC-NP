"""Make ``negative_controls.faa``: the proteins the residue rules of four families must read as outside their reach or without the residue.

Each entry is a stretch (1-based, inclusive) of a reviewed UniProtKB protein (UniProtKB is CC BY 4.0), read from the UniProt REST API with a generic client, or the one
local protein below. A stretch holds the protein's domain with about fifteen residues each side, which is what the annotator aligns. Run: ``python make_negative_controls.py``
(the network is needed once; the output is committed and the unit tests read it).

* P36222 (chitinase-3-like protein 1, YKL-40): a chitinase-like lectin of family 18 with a leucine where the catalytic glutamate lies.
* Q13308 (inactive tyrosine-protein kinase 7, PTK7) and Q7RTN6 (STE20-related kinase adapter protein alpha, STRAD alpha): pseudokinases whose DFG aspartate (PTK7) or catalytic-loop
  and DFG aspartates (STRAD alpha) are not there.
* P21860 (receptor tyrosine-protein kinase erbB-3, HER3): a pseudokinase that keeps the lysine and the DFG aspartate and has an asparagine in the catalytic loop.
* Q9H4A3 (serine/threonine-protein kinase WNK1): an active kinase that carries its lysine of subdomain I elsewhere (it lacks the lysine of subdomain II).
* Q3S2U1 (enoyl reductase mokE) and G3JUI7 (trans-enoyl reductase milB): zinc-free medium-chain reductases of fungal clusters, in PF08240.
* A0A1B1FHP3 (dehydroprecondylocarpine acetate synthase): a plant reductase derived from the zinc alcohol dehydrogenases that lost the catalytic zinc's histidine.
* SSB0005263.1_g00160: a glycoside hydrolase family 3 protein of a Starship (Starbase SSB0005263.1; its gene prediction), 427 residues, that lacks 102 residues
  (287 to 388) of its characterized reference Q5BCC6 (UniProtKB, beta-glucosidase C of Aspergillus nidulans), the nucleophile Asp330 of the reference among them.
"""

from __future__ import annotations

import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
UNIPROT = [
    ("P36222", 8, 372),
    ("Q13308", 781, 1070),
    ("P21860", 694, 980),
    ("Q7RTN6", 54, 394),
    ("Q9H4A3", 206, 494),
    ("Q3S2U1", 19, 137),
    ("G3JUI7", 17, 138),
    ("A0A1B1FHP3", 23, 171),
]
LOCAL = {"SSB0005263.1_g00160": "MVRKMFITHFNLSGDLVNATETAKFLNKVQERALQTRFGIPVTIFSDPRHNFTKNLGTGFRAGAFSEWSESLGLAVIRDPNLVRKFAEIAREKYLAVGIRAALHPQVDLATEPRWARLGNIWGENATFISEFLVEYIKGFQGEEIGPRNVITVTKYFPGGGPMENGEDLHFTYGKNQIYPGNNFNYHFILFKAAIVTGASEKRIDVSVRRFIREKFLFGLFDNLFVDAETAAKLVGTEKYLRVGKNAQRRVYTLLTNKKKIFPFKNANAATKFYIEGFNATFFETRKFTVVKTPQEADLAFFRLQALYEPRPGGFKAIYHAGSLEFNATEKARQAAIYSAVPTVVDVILDRPAAIPEIFKGAAAVLGNFGNGSEAFFDVIFGQASPEGRLPFNLPRSQKAVEASREDVPYDIKNPVFRFGDGLRYTQ"}


def fasta(accession: str) -> tuple[str, str]:
    request = urllib.request.Request(f"https://rest.uniprot.org/uniprotkb/{accession}.fasta", headers={"User-Agent": "python-urllib generic-client"})
    with urllib.request.urlopen(request, timeout=120) as response:
        lines = response.read().decode().splitlines()
    return lines[0], "".join(lines[1:])


def main() -> None:
    out = []
    for accession, start, end in UNIPROT:
        header, sequence = fasta(accession)
        out.append(f">{accession} {start}-{end} {header.split(' ', 1)[1].split(' OS=')[0]}\n{sequence[start - 1 : end]}\n")
    for name, sequence in LOCAL.items():
        out.append(f">{name} 1-{len(sequence)} a protein of Starbase Starship SSB0005263.1\n{sequence}\n")
    (HERE / "negative_controls.faa").write_text("".join(out), encoding="utf-8")


if __name__ == "__main__":
    main()
