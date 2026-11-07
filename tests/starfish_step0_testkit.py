"""A stand-in for the upstream starfish chain that Gene Prediction's family finder runs (T569): it writes what ``starfish annotate``, ``sketch`` and ``hmmsearch`` write.

The unit tier runs no tool. ``FakeStarfish`` replaces ``run_process`` and the version probes of ``funsuite_bgc_np.starfish`` (the wrapper whose
``run_chain_step`` Gene Prediction reuses) and answers each command from a *spec* of what starfish "finds": for each family tag a list of loci (start, end,
strand, the profile that confirms it, its E-value and score, the protein). The files are written in the formats the real run was read from
(``tests/fixtures/starfish/README.md``, ``main/annotate`` and ``main/sketch`` of clone ``37a0544``: the MetaEuk header of nine ``|``-separated
fields, ``annotate``'s abbreviation of it, ``.filt.{gff,fas,ids}``, ``.filt.old2new.ids``, the space-aligned ``--tblout``, the 8-column sketch BED), so the
code that reads them is the code a real run reads them with. Nothing here decides a family or a captain: the spec does.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from unittest.mock import patch

from funsuite_bgc_np.starfish import STARFISH_ALL_ASSETS, STARFISH_ENV_VAR

VERSIONS = {
    ("starfish", "version"): "[Fri Oct 30 08:00:00 2026] starfish version 1.1.0\n",
    ("metaeuk", "version"): "7.bba0d80\n",
    ("hmmsearch", "-h"): "# hmmsearch :: search profile(s) against a sequence database\n# HMMER 3.4 (Aug 2023); http://hmmer.org/\n",
    ("bedtools", "--version"): "bedtools v2.31.1\n",
}


@dataclass(frozen=True)
class Found:
    """One locus the fake starfish finds for a family: 1-based inclusive coordinates, the profile that confirms it, its full-sequence E-value and score."""

    start: int
    end: int
    strand: str = "+"
    profile: str = "prometheusFam"
    evalue: float = 1e-30
    score: float = 100.0
    metaeuk_score: int = 250
    protein: str = "MKVLAAGIVGLLAT"


@dataclass
class FakeStarfish:
    """``run_process`` for the chain. ``found`` maps a family tag (``tyr``, ``duf3723`` ...) to its loci; a tag with none makes MetaEuk predict nothing, as the real
    ``annotate`` does for a family the sequence lacks (empty ``.fas``/``.gff``, its own failure message, no ``done`` line, exit 0 through ``bin/starfish``).
    ``captain_profiles`` maps a captain gene id to the ``(profile, evalue, score)`` the family ``hmmsearch`` gives it (default: the first locus' own); ``fail``
    names a step (``annotate``, ``sketch``, ``hmmsearch``, ``consolidate``) that exits non-zero."""

    found: dict[str, list[Found]] = field(default_factory=dict)
    captain_profiles: dict[str, tuple[str, float, float]] = field(default_factory=dict)
    fail: str | None = None
    calls: list[tuple[list[str], dict[str, Any]]] = field(default_factory=list)

    @property
    def chain(self) -> list[list[str]]:
        """The chain commands, version probes excluded."""
        return [cmd for cmd, kw in self.calls if not kw.get("capture_output")]

    def steps(self, name: str) -> list[list[str]]:
        return [cmd for cmd in self.chain if (cmd[1] if cmd[0] == "starfish" else cmd[0]) == name]

    def __call__(self, cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess:
        cmd = [str(c) for c in cmd]
        self.calls.append((cmd, kwargs))
        if kwargs.get("capture_output"):
            return subprocess.CompletedProcess(cmd, 0, stdout=VERSIONS.get(tuple(cmd[:2]), ""), stderr="")
        cwd, out = Path(kwargs["cwd"]), kwargs["stdout"]
        step = cmd[1] if cmd[0] == "starfish" else cmd[0]
        out.write(f"[Fri Oct 30 08:00:00 2026] executing command: {' '.join(cmd)}\n")
        if step == self.fail:
            out.write(f"[Fri Oct 30 08:00:01 2026] error: simulated {step} failure\n")
            raise subprocess.CalledProcessError(1, cmd)
        if step == "annotate":
            self._annotate(cmd, cwd, out)
        elif step == "sketch":
            self._sketch(cmd, cwd)
            out.write("[Fri Oct 30 08:00:02 2026] done\n")
        elif step == "hmmsearch":
            self._hmmsearch(cmd, cwd)
        elif step == "consolidate":
            raise AssertionError("Gene Prediction never runs starfish consolidate")
        return subprocess.CompletedProcess(cmd, 0)

    # -- annotate

    def _annotate(self, cmd: list[str], cwd: Path, out: Any) -> None:
        assert "-g" not in cmd, "Gene Prediction runs annotate without -g: there are no gene models yet"
        prefix, tag = cmd[cmd.index("-x") + 1], cmd[cmd.index("-i") + 1]
        outdir = cwd / cmd[cmd.index("-o") + 1]
        loci = self.found.get(tag, [])
        if not loci:
            for ext in ("fas", "gff"):
                (outdir / f"{prefix}.{ext}").write_text("")
            out.write("\nError: Sequence file is empty or misformatted\n\n\n[Fri Oct 30 08:00:01 2026] error: could not execute hmmsearch on commandline, exiting..\n")
            return
        contig = self._contig(cwd)
        gff, fas, ids, old2new, hmmout = [], [], [], [], []
        for number, locus in enumerate(loci, 1):
            name = f"{prefix}{number}"
            header = f"ref{number}|{contig}|{locus.strand}|{locus.metaeuk_score}|1e-60|3|{locus.start - 1}|{locus.end - 1}|{locus.start - 1}[{locus.start - 1}]:{locus.end - 1}[{locus.end - 1}]:90[90]"
            abbreviated = "|".join(header.split("|")[i] for i in (0, 1, 2, 6, 7))
            gff.append(f"{contig}\tMetaEuk\tmRNA\t{locus.start}\t{locus.end}\t{locus.metaeuk_score}\t{locus.strand}\t.\tTarget_ID=ref{number};Name={name}")
            fas.append(f">{name}\n{locus.protein}")
            ids.append(f"{name}\t{tag}")
            old2new.append(f"{abbreviated}\t{name}")
            hmmout.append(_tblout_row(header, "serenityFam", 5e-4, 5.0))  # a worse hit first: the profile of a locus is the lowest E-value, not the first row
            hmmout.append(_tblout_row(header, locus.profile, locus.evalue, locus.score))
        (outdir / f"{prefix}.filt.gff").write_text("\n".join(gff) + "\n")
        (outdir / f"{prefix}.filt.fas").write_text("\n".join(fas) + "\n")
        (outdir / f"{prefix}.filt.ids").write_text("\n".join(ids) + "\n")
        (outdir / f"{prefix}.filt.old2new.ids").write_text("\n".join(old2new) + "\n")
        (outdir / f"{prefix}.hmmout").write_text("# tblout\n" + "\n".join(hmmout) + "\n# [ok]\n")
        out.write(f"[Fri Oct 30 08:00:02 2026] found {len(loci)} new {tag} genes and 0 {tag} genes that overlap with 0 existing genes\n[Fri Oct 30 08:00:02 2026] done\n")

    @staticmethod
    def _contig(cwd: Path) -> str:
        contig_map = (cwd / "input" / "contig_map.tsv").read_text().splitlines()
        return contig_map[1].split("\t")[0]

    # -- sketch

    def _sketch(self, cmd: list[str], cwd: Path) -> None:
        assert "-q" in cmd and "-g" in cmd
        captains = [line.split("\t")[0] for line in (cwd / cmd[cmd.index("-q") + 1]).read_text().splitlines() if line.strip()]
        table = (cwd / cmd[cmd.index("-g") + 1]).read_text().strip().split("\t")
        genes: dict[str, tuple[str, int, int, str]] = {}
        for line in Path(table[1]).read_text().splitlines():
            fields = line.split("\t")
            if len(fields) >= 9 and not line.startswith("#"):
                name = re.search(r"Name=([^;]+)", fields[8]).group(1)
                genes[name] = (fields[0], int(fields[3]), int(fields[4]), fields[6])
        ome, outdir = cmd[cmd.index("-x") + 1], cwd / cmd[cmd.index("-o") + 1]
        rows = []
        for number, captain in enumerate(captains, 1):
            contig, start, end, strand = genes[captain]  # a captain the GFF lacks is a KeyError: sketch needs it too
            rows.append(f"{contig}\t{start}\t{end}\t{captain}\ttyr\t{strand}\t{ome}_s{number:05d}\t.")
        (outdir / f"{ome}.bed").write_text("\n".join(rows) + "\n")
        (outdir / f"{ome}.mat").write_text("neighborhoodID\ttyr\n")

    # -- hmmsearch (the family search)

    def _hmmsearch(self, cmd: list[str], cwd: Path) -> None:
        names = [line[1:].split()[0] for line in (cwd / cmd[-1]).read_text().splitlines() if line.startswith(">")]
        rows = []
        for name in names:
            profile, evalue, score = self.captain_profiles.get(name, ("prometheusFam", 1e-30, 100.0))
            rows.append(_tblout_row(name, "serenityFam", 0.5, 2.0))  # a worse hit first: the best is chosen by E-value, not by order
            rows.append(_tblout_row(name, profile, evalue, score))
        (cwd / cmd[cmd.index("--tblout") + 1]).write_text("# tblout\n" + "\n".join(rows) + "\n# [ok]\n")


def _tblout_row(target: str, profile: str, evalue: float, score: float) -> str:
    return f"{target} - {profile} - {evalue:.2g} {score:.1f} 0.0 {evalue:.2g} {score:.1f} 0.0 1.0 1 0 0 1 1 1 1 -"


@contextmanager
def starfish_chain(fake: FakeStarfish, assets_dir: Path, monkeypatch: Any) -> Iterator[FakeStarfish]:
    """Every chain binary "on PATH", every asset of ``db/`` present in ``assets_dir`` and the chain's commands and version probes sent to ``fake``."""
    db = assets_dir / "db"
    db.mkdir(parents=True, exist_ok=True)
    for name in STARFISH_ALL_ASSETS:
        (db / name).write_text(f"stand-in for {name}\n")
    monkeypatch.setenv("FUNSUITE_STARFISH_DIR", str(assets_dir))
    monkeypatch.delenv(STARFISH_ENV_VAR, raising=False)
    with (
        patch("funsuite_bgc_np.starfish.shutil.which", side_effect=lambda b, path=None: f"/opt/sf/bin/{b}"),
        patch("funsuite_bgc_np.starfish.run_process", side_effect=fake),
        patch("funsuite_bgc_np.starfish.subprocess.run", side_effect=fake),
    ):
        yield fake
