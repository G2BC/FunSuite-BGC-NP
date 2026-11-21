"""A stand-in for the BGC-Finder process of CoreFinder, for the tests that consolidate a Gene Prediction input and ask for CoreFinder (T614, narrowed by T823).

CoreFinder runs over the cluster GenBank of a BGC a detector called, when asked for, with or without Gene Prediction; a unit test that asks for it needs the process, which a unit
tier has not (torch, ESM-2 and the classifier). :func:`install_corefinder_stand_in` replaces **only** the BGC-Finder process (``corefinder.run_process``) and
the asset and package checks (``verify_corefinder_dependencies``, ``corefinder_assets_dir``): the real consolidation exports the cluster GenBank,
``annotate_with_corefinder`` runs its own checks, reads the ``<input>_annotations.pkl`` the stand-in leaves, writes the summary with its run record (so a
second consolidation can reuse it) and the consolidation integrates that summary. The stand-in labels the first CDS of an input ``biosynthetic``, the second
``biosynthetic-additional`` and the rest ``other``, and answers ``product`` as the product class of the input
(``products`` answers another class for an input named by its file). Nothing it answers is a result.
"""

from __future__ import annotations

import pickle
from dataclasses import dataclass, field
from pathlib import Path

import pytest


@dataclass
class CorefinderStandIn:
    """What the stand-in was asked: ``commands`` (one per input), the ``inputs`` it read (path and the CDS locus tags), and the ``product`` it answers
    (change it before the consolidation to answer another class)."""

    product: str = "Other"
    commands: list[list[str]] = field(default_factory=list)
    inputs: list[tuple[Path, list[str]]] = field(default_factory=list)
    labels: dict[str, str] = field(default_factory=dict)  # locus tag -> label, to answer instead of the default rule
    products: dict[str, str] = field(default_factory=dict)  # input file name (a window: ``<record id>__w2.gbk``) -> product, to answer instead of ``product`` (T637)


def fake_corefinder_assets(root: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Managed CoreFinder asset layout (source, classifier, ESM-2 snapshot) under ``root``, and the package check passed."""
    from funsuite_bgc_np.corefinder import COREFINDER_RUNTIME_MODULES, ESM_FILES, esm_snapshot_dir

    monkeypatch.setattr("funsuite_bgc_np.corefinder.verify_corefinder_dependencies", lambda: None)
    monkeypatch.setattr("funsuite_bgc_np.corefinder.corefinder_assets_dir", lambda: root)
    # the command's pre-flight (``setup_tools.check_tool_health("corefinder")``) asks the same questions of the host: the stand-in answers them too
    monkeypatch.setattr("funsuite_bgc_np.setup_tools.corefinder_package_status", lambda: dict.fromkeys(COREFINDER_RUNTIME_MODULES, True))
    monkeypatch.setattr("funsuite_bgc_np.setup_tools.transformers_pin_error", lambda: None)
    monkeypatch.setattr("funsuite_bgc_np.setup_tools.corefinder_assets_dir", lambda: root)
    (root / "source").mkdir(parents=True, exist_ok=True)
    (root / "source" / "main.py").touch()
    classifier = root / "model" / "corefinder_model"
    classifier.mkdir(parents=True, exist_ok=True)
    (classifier / "config.json").touch()
    (classifier / "pytorch_model.bin").touch()
    snapshot = esm_snapshot_dir(root)
    snapshot.mkdir(parents=True, exist_ok=True)
    for name in ESM_FILES:
        (snapshot / name).touch()
    return root


def install_corefinder_stand_in(monkeypatch: pytest.MonkeyPatch, root: Path, product: str = "Other") -> CorefinderStandIn:
    """Install the stand-in (assets under ``root / "cf_assets"``) and return what it records."""
    from Bio import SeqIO

    stand_in = CorefinderStandIn(product=product)
    fake_corefinder_assets(root / "cf_assets", monkeypatch)

    def run(command, **_kwargs):
        stand_in.commands.append(list(command))
        source = Path(command[command.index("-i") + 1])
        destination = Path(command[command.index("-o") + 1])
        names = [f.qualifiers["locus_tag"][0] for rec in SeqIO.parse(str(source), "genbank") for f in rec.features if f.type == "CDS"]
        stand_in.inputs.append((source, names))
        default = ["biosynthetic"] + ["biosynthetic-additional"] * min(1, len(names) - 1) + ["other"] * max(0, len(names) - 2)
        labels = [stand_in.labels.get(name, default[index]) for index, name in enumerate(names)]
        with (destination / f"{source.name}_annotations.pkl").open("wb") as handle:
            pickle.dump({"product": stand_in.products.get(source.name, stand_in.product), "gene_function": labels, "gene_name": names}, handle)

    monkeypatch.setattr("funsuite_bgc_np.corefinder.run_process", run)
    return stand_in
