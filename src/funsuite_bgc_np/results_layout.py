"""The results tree of a sample, layout 2 (T612, board decision 70): sortable step folders, and the resolver every reader uses.

``step_reports`` stays the one place of the *logical* names: each constant there is the path a step report has in layout 1
(the layout every tree written before T612 has, and the one the writers still make until T620). **Layout 2** names the same
things by the step that makes them, lettered so a directory listing sorts in pipeline order (D-O1 = A)::

    results/<sample>/
      a_input/  b_step0_gene_prediction/  c_step1_bgc_mining/  d_step2_bgc_annotate/  e_step3_chemical_structure/
      f_step4_chemical_classification/  g_step5_bioactivity_properties/  h_final_output/  i_logs/  z_work/
      results_manifest.json

:class:`ResultsLayout` turns a logical (layout 1) relative path into the file of the tree it is asked about: a tree that
holds the layout-2 folder gets the layout-2 path, any other tree (every older one) the layout-1 path, unchanged. A reader
that opens ``sample_dir / BGC_ANNOTATE_REPORT`` asks ``ResultsLayout(sample_dir).locate(BGC_ANNOTATE_REPORT)`` instead; it
never spells a folder name. :func:`plan_migration` / :func:`migrate_tree` move a finished layout-1 tree into layout 2 (never
deleting: superseded copies go to ``trash_to_review/``), and :func:`build_manifest` writes ``results_manifest.json``.

Layout 2 is the only place the lettered names live; ``tests/test_results_layout.py`` keeps them equal to ``pipeline_steps``.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from . import provenance

LAYOUT_VERSION = 2
#: The layout of a tree that holds nothing yet: every writer asks :class:`ResultsLayout`, so a fresh run is one layout from its first file to its last (T623).
FRESH_TREE_LAYOUT = 2
MANIFEST_NAME = "results_manifest.json"
#: Where a migration puts what layout 2 does not keep (a second copy of a file): the user removes it.
TRASH_DIR = "trash_to_review"

#: The layout-2 folder of each part of the tree, by logical id. The order is the sort order of a directory listing.
FOLDERS: dict[str, str] = {
    "input": "a_input",
    "gene_prediction": "b_step0_gene_prediction",
    "bgc_mining": "c_step1_bgc_mining",
    "bgc_annotate": "d_step2_bgc_annotate",
    "chemical_structure": "e_step3_chemical_structure",
    "chemical_classification": "f_step4_chemical_classification",
    "bioactivity_properties": "g_step5_bioactivity_properties",
    "final": "h_final_output",
    "logs": "i_logs",
    "work": "z_work",
}
#: BGC Annotate's folders that are working data: layout 2 keeps them in ``z_work/d_step2_bgc_annotate/`` (T623).
BGC_ANNOTATE_WORK_NAMES: tuple[str, ...] = ("cache", "raw")
#: f-BGM's staging inside its folder (``fbgm.FBGM_WORKING_NAMES``, kept equal by a test): working data, moved to ``z_work/`` by a run and by a migration.
FBGM_WORKING_NAMES: tuple[str, ...] = ("seq", "tmp_result", "log.pkl")
#: FunBGCeX's second copy of the cluster GenBank files (``results/<stem>_results/BGCs/`` is the one the tree keeps): working data (T624).
FUNBGCEX_WORKING_NAMES: tuple[str, ...] = ("all_clusters",)
#: The working data of the BGC Mining tools whose folder holds some, by tool.
TOOL_WORKING_NAMES: dict[str, tuple[str, ...]] = {"fbgm": FBGM_WORKING_NAMES, "funbgcex": FUNBGCEX_WORKING_NAMES}
#: BGC Mining's name under ``z_work/`` (``fbgm.BGC_MINING_WORK_STEP`` is this value, a test keeps them equal).
BGC_MINING_WORK_STEP = FOLDERS["bgc_mining"]
#: The BiG-SCAPE files that are working data (T624), by what a layout-1 tree names them relative to its ``bigscape/`` folder: the database and the full network.
#: (``bigscape.bigscape_work_names`` finds them in a live tree; a migration moves the same files.)
BIGSCAPE_WORK_GLOBS: tuple[str, ...] = ("*.db", "output_files/*_full.network")
#: The directory that holds a step's tool folders in layout 2.
TOOLS_DIR = "tools"

#: The layout-1 directory of each logical id that has one (a tree's step folders: ``step_reports``).
LEGACY_FOLDERS: dict[str, str] = {
    "gene_prediction": "gene_prediction",
    "bgc_mining": "consolidated",
    "bgc_annotate": "bgc_annotate",
    "chemical_structure": "chemical_structure",
    "chemical_classification": "chemical_classification",
    "bioactivity_properties": "bioactivity_properties",
    "final": "merged",
    "logs": "logs",
}

#: The BGC Mining tools whose folder sits at the root of a layout-1 tree and under ``c_step1_bgc_mining/tools/`` in layout 2.
MINING_TOOL_FOLDERS: tuple[str, ...] = ("antismash", "fbgm", "funbgcex", "cassis", "icsbgc", "starfish", "corefinder", "mibig_blast", "bigscape")

#: Files of BGC Mining that layout 2 renames (``bgc_mining.<ext>``); every other file keeps its name.
_MINING_FILE_STEM_LEGACY = "fungi_bgc_consolidated"
_MINING_FILE_STEM_V2 = "bgc_mining"
_MINING_EXTENSIONS = (".json", ".tsv", ".gff3", ".gbk")

_V2_FOLDER_NAMES = frozenset(FOLDERS.values())


def _legacy_to_v2(relative: PurePosixPath) -> PurePosixPath:
    """The layout-2 path of a layout-1 relative path (the names are the only thing that changes)."""
    parts = relative.parts
    if not parts:
        return relative
    head, rest = parts[0], parts[1:]
    if head == LEGACY_FOLDERS["bgc_mining"]:
        if len(rest) == 1 and rest[0].startswith(_MINING_FILE_STEM_LEGACY) and rest[0].endswith(_MINING_EXTENSIONS) and rest[0].count(".") == 1:
            rest = (_MINING_FILE_STEM_V2 + rest[0][len(_MINING_FILE_STEM_LEGACY) :],)
        return PurePosixPath(FOLDERS["bgc_mining"], *rest)
    if head in MINING_TOOL_FOLDERS:
        return PurePosixPath(FOLDERS["bgc_mining"], TOOLS_DIR, head, *rest)
    for logical, legacy in LEGACY_FOLDERS.items():
        if head == legacy:
            return PurePosixPath(FOLDERS[logical], *rest)
    return relative


def _v2_to_legacy(relative: PurePosixPath) -> PurePosixPath:
    parts = relative.parts
    if not parts:
        return relative
    head, rest = parts[0], parts[1:]
    if head == FOLDERS["bgc_mining"]:
        if rest[:1] == (TOOLS_DIR,) and len(rest) >= 2 and rest[1] in MINING_TOOL_FOLDERS:
            return PurePosixPath(rest[1], *rest[2:])
        if len(rest) == 1 and rest[0].startswith(_MINING_FILE_STEM_V2 + ".") and rest[0].endswith(_MINING_EXTENSIONS) and rest[0].count(".") == 1:
            rest = (_MINING_FILE_STEM_LEGACY + rest[0][len(_MINING_FILE_STEM_V2) :],)
        return PurePosixPath(LEGACY_FOLDERS["bgc_mining"], *rest)
    for logical, folder in FOLDERS.items():
        if head == folder and logical in LEGACY_FOLDERS:
            return PurePosixPath(LEGACY_FOLDERS[logical], *rest)
    return relative


def is_layout2_folder(name: str) -> bool:
    """Whether ``name`` is a folder of layout 2 (``c_step1_bgc_mining`` ...)."""
    return name in _V2_FOLDER_NAMES


def outside_mining_tools(parts: Iterable[str]) -> bool:
    """Whether a path (its directory parts below a sample directory) lies in a layout-2 folder that holds no mining tool's output (T623).

    Everything of layout 2 but ``c_step1_bgc_mining/tools/`` is a result of a step, of the consolidation or working data: a reader that looks
    for the tools' files (BiG-SCAPE's selection) never reads it. A layout-1 path is never reported here (its folders are told by name).
    """
    parts = tuple(parts)
    if not parts or not is_layout2_folder(parts[0]):
        return False
    return not (parts[0] == FOLDERS["bgc_mining"] and parts[1:2] == (TOOLS_DIR,))


def layout2_step_folders() -> frozenset[str]:
    """The layout-2 folders that hold a step's report (the places a sample directory is the parent of)."""
    return frozenset(FOLDERS[step] for step in LEGACY_FOLDERS if step not in ("final", "logs"))


class ResultsLayout:
    """One sample's results tree, read through its layout.

    ``version`` is 2 when the tree holds ``results_manifest.json`` with ``layout_version`` 2 or a layout-2 step folder, else 1.
    :meth:`locate` takes the layout-1 relative path every ``step_reports`` constant is and returns where the file is in this tree.
    """

    def __init__(self, sample_root: Path | str) -> None:
        self.root = Path(sample_root)

    @property
    def version(self) -> int:
        manifest = self.root / MANIFEST_NAME
        if manifest.is_file():
            try:
                value = json.loads(manifest.read_text(encoding="utf-8")).get("layout_version")
            except (OSError, ValueError, AttributeError):
                value = None
            if isinstance(value, int) and value >= 2:
                return value
        if any((self.root / folder).is_dir() for folder in layout2_step_folders()):
            return 2
        if any((self.root / name).is_dir() for name in LEGACY_FOLDERS.values()) or any((self.root / name).is_dir() for name in MINING_TOOL_FOLDERS):
            return 1
        return FRESH_TREE_LAYOUT  # a tree with nothing of either layout in it (T623: a fresh run writes layout 2)

    def locate(self, legacy_relative: Path | str) -> Path:
        """The path of ``legacy_relative`` (a layout-1 path) in this tree.

        A file that exists wins, layout 2 first when the tree is one (a tree re-run after a migration holds both: the migrated copy is
        the one read), then layout 1; none existing, the path of the tree's own layout, so a reader's "missing file" message names where
        the file would be.
        """
        relative = PurePosixPath(Path(legacy_relative).as_posix())
        legacy = self.root / Path(*relative.parts)
        if self.version == 1:
            return legacy
        v2 = self.root / Path(*_legacy_to_v2(relative).parts)
        if v2.exists():
            return v2
        return legacy if legacy.exists() else v2

    def write_path(self, legacy_relative: Path | str) -> Path:
        """Where a step WRITES ``legacy_relative`` (T620): the tree stays in the layout it is in.

        A layout-2 tree (a migrated one, or one whose step folders were made by a writer of layout 2) gets the layout-2 path, any other
        tree the layout-1 path unchanged, so re-running a step on a migrated tree never makes a layout-1 folder beside layout 2. Fresh
        trees are layout 1 until the writers of BGC Mining and the Snakemake rules follow (card T621).
        """
        relative = PurePosixPath(Path(legacy_relative).as_posix())
        if self.version == 1:
            return self.root / Path(*relative.parts)
        return self.root / Path(*_legacy_to_v2(relative).parts)

    def relative(self, legacy_relative: Path | str) -> Path:
        """:meth:`locate` as a path relative to the sample directory (for a message)."""
        return self.locate(legacy_relative).relative_to(self.root)

    def legacy_of(self, relative: Path | str) -> Path:
        """The layout-1 relative path of a relative path of this tree (layout 1 returns it unchanged): the logical name."""
        return Path(*_v2_to_legacy(PurePosixPath(Path(relative).as_posix())).parts)

    def step_folder(self, logical: str) -> Path:
        """The folder of ``logical`` (``bgc_mining``, ``bgc_annotate`` ... ``final``, ``logs``) in this tree."""
        return self.locate(Path(LEGACY_FOLDERS[logical]))

    def folder_v2(self, logical: str) -> Path:
        return self.root / FOLDERS[logical]

    def tool_dir(self, step: str, tool: str) -> Path:
        """A BGC Mining tool's folder (``tool_dir("bgc_mining", "antismash")``); the other steps keep their tools inside the step's folder."""
        if step == "bgc_mining" and tool in MINING_TOOL_FOLDERS:
            return self.locate(Path(tool))
        return self.step_folder(step) / tool


# ----- z_work (T621) ---------------------------------------------------------------------------------------------------------------------


def sample_root_of(tool_dir: Path | str) -> Path:
    """The sample directory a tool folder belongs to: ``<sample>/<tool>`` (layout 1) or ``<sample>/c_step1_bgc_mining/tools/<tool>`` (layout 2)."""
    tool_dir = Path(tool_dir)
    parent = tool_dir.parent
    if parent.name == TOOLS_DIR and parent.parent.name == FOLDERS["bgc_mining"]:
        return parent.parent.parent
    return parent


def work_dir(sample_root: Path | str, step: str, tool: str | None = None) -> Path:
    """``z_work/<step>/<tool>``: a step's working data, kept by default and emptied by ``funsuite results clean-work`` / ``funsuite export --clean-work``.

    Working data is what a tool stages or leaves to do its work (a staged copy of the input, an intermediate table) and nothing a later step or the
    deliverables read. ``z_work/`` is never exported, zipped or looked at by :func:`find_duplicates`, and its presence does not make a tree layout 2.
    """
    base = Path(sample_root) / FOLDERS["work"] / step
    return base / tool if tool else base


def stash_in_work(sample_root: Path | str, step: str, tool: str, source: Path) -> Path | None:
    """Move ``source`` (a file or folder a tool left) to ``z_work/<step>/<tool>/<its name>``; an earlier copy there is replaced. ``None`` when ``source`` is not there."""
    source = Path(source)
    if not source.exists() and not source.is_symlink():
        return None
    target = work_dir(sample_root, step, tool) / source.name
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_dir() and not target.is_symlink():
        shutil.rmtree(target)
    elif target.exists() or target.is_symlink():
        target.unlink()
    shutil.move(str(source), str(target))
    return target


def stash_tool_working_data(tool_dir: Path | str, tool: str, names: Iterable[str]) -> dict[str, str]:
    """Move ``names`` (files or folders of a BGC Mining tool's folder) to ``z_work/c_step1_bgc_mining/<tool>/`` in a layout-2 tree; ``{name: where}`` (relative to the
    sample) for each moved. A layout-1 tree keeps them where they are (T624): nothing is moved and ``{}`` is returned."""
    tool_dir = Path(tool_dir)
    root = sample_root_of(tool_dir)
    if ResultsLayout(root).version < 2:
        return {}
    moved: dict[str, str] = {}
    for name in names:
        kept = stash_in_work(root, BGC_MINING_WORK_STEP, tool, tool_dir / name)
        if kept is not None:
            moved[name] = kept.relative_to(root).as_posix()
    return moved


def tool_copy_paths(tool: str, tool_dir: Path | str) -> list[PurePosixPath]:
    """The files and folders inside a BGC Mining tool's folder that are byte-for-byte copies of another file of the same folder (T626), relative to ``tool_dir``.

    * ``funbgcex``: ``results/<stem>_results/BGCs.csv``, which upstream merges into ``allBGCs.csv`` (the file the parser reads): a copy only for a
      one-genome run, so it is listed only when its bytes equal ``allBGCs.csv``'s;
    * ``starfish``: ``geneFinder/metaeukData/``, MetaEuk's input for ``annotate`` ("MetaEuk already ran"), whose ``<ome>.fas`` / ``<ome>.gff`` are the
      ``<ome>_tyr.fas`` / ``<ome>_tyr.gff`` ``annotate`` writes beside it, with MetaEuk's other scratch files (``*.headersMap.tsv``, ``codon/``): the whole folder is
      listed when at least one of its files has an identical sibling in ``geneFinder/`` (the copy that makes it working data); none does, it stays.

    A tool whose upstream report needs both copies keeps them (antiSMASH's per-gene ``fimo/`` tables, FunBGCeX's ``data/`` against
    ``results/<stem>_results/HTMLs/{js,img,css}``: each viewer reads its own relative path) and is not listed.
    """
    tool_dir = Path(tool_dir)
    found: list[PurePosixPath] = []
    if tool == "funbgcex":
        summary = tool_dir / "allBGCs.csv"
        if summary.is_file():
            digest = _sha256(summary)
            for candidate in sorted((tool_dir / "results").glob("*/BGCs.csv")):
                if candidate.is_file() and _sha256(candidate) == digest:
                    found.append(PurePosixPath(candidate.relative_to(tool_dir).as_posix()))
    elif tool == "starfish":
        finder = tool_dir / "geneFinder"
        staged = finder / "metaeukData"
        if staged.is_dir():
            siblings = {_sha256(p) for p in finder.iterdir() if p.is_file()}
            if any(_sha256(p) in siblings for p in _walk_files(staged)):
                found.append(PurePosixPath("geneFinder", "metaeukData"))
    return found


def stash_tool_copies(tool_dir: Path | str, tool: str) -> dict[str, str]:
    """Move what :func:`tool_copy_paths` lists to ``z_work/c_step1_bgc_mining/<tool>/`` in a layout-2 tree; ``{path in the tool folder: where}`` (a layout-1 tree keeps them, ``{}``)."""
    tool_dir = Path(tool_dir)
    root = sample_root_of(tool_dir)
    if ResultsLayout(root).version < 2:
        return {}
    moved: dict[str, str] = {}
    for relative in tool_copy_paths(tool, tool_dir):
        kept = stash_in_work(root, BGC_MINING_WORK_STEP, tool, tool_dir / Path(*relative.parts))
        if kept is not None:
            moved[relative.as_posix()] = kept.relative_to(root).as_posix()
    return moved


def remove_dangling_latest_links(root: Path | str) -> list[str]:
    """Remove every symbolic link named ``latest`` below ``root`` whose target does not exist; the removed paths, relative to ``root`` (T627).

    MetaEuk (MMseqs2) makes ``<random number>/`` and a relative ``latest`` link to it inside the temporary directory it is given (starfish gives it ``geneFinder/``) and
    deletes the folder with its temporary files at the end, leaving the link to nothing. It is MetaEuk's scratch: nothing is lost, and the link would be listed as a
    broken entry by every ZIP of the tree. Only that case is touched: a ``latest`` that resolves, a link of another name and a file are left alone.
    """
    root = Path(root)
    removed: list[str] = []
    for current, directories, names in os.walk(root):
        for name in [*directories, *names]:
            path = Path(current, name)
            if name == "latest" and path.is_symlink() and not path.exists():
                path.unlink()
                removed.append(path.relative_to(root).as_posix())
    return sorted(removed)


#: Where Gene Prediction's starfish copies go under ``z_work/<its step folder>/`` (T627).
STEP0_STARFISH_WORK_TOOL = "starfish"


def step0_starfish_copy_paths(starfish_dir: Path | str) -> list[PurePosixPath]:
    """The ``metaeukData/`` folders of Gene Prediction's starfish run (``<its step folder>/starfish/``) that hold a second copy (T627), relative to ``starfish_dir``.

    Phase 1 runs one ``starfish annotate`` for each family in its own directory (``geneFinder/`` for YR, ``families/<family>/`` for the others), and each leaves
    ``metaeukData/<ome>.fas`` / ``.gff`` (MetaEuk's input, "MetaEuk already ran") next to the identical ``<ome>_<family>.fas`` / ``.gff`` it copies them to
    (as BGC Mining's ``geneFinder/`` does, :func:`tool_copy_paths`). A folder is listed when at least one of its files has an identical sibling in its run
    directory; a folder none of whose files does is not (a reader may need it).
    """
    starfish_dir = Path(starfish_dir)
    found: list[PurePosixPath] = []
    for run in [starfish_dir / "geneFinder", *sorted((starfish_dir / "families").glob("*"))]:
        staged = run / "metaeukData"
        if not staged.is_dir():
            continue
        siblings = {_sha256(p) for p in run.iterdir() if p.is_file()}
        if any(_sha256(p) in siblings for p in _walk_files(staged)):
            found.append(PurePosixPath(staged.relative_to(starfish_dir).as_posix()))
    return found


def stash_step0_starfish_copies(starfish_dir: Path | str) -> dict[str, str]:
    """Move what :func:`step0_starfish_copy_paths` lists to ``z_work/b_step0_gene_prediction/starfish/<run>/`` in a layout-2 tree; ``{path in the starfish folder: where}``
    (relative to the sample; a layout-1 tree and a folder that is not a step's own keep them, ``{}``)."""
    starfish_dir = Path(starfish_dir)
    step_dir = starfish_dir.parent
    root = step_dir.parent
    if step_dir.name != FOLDERS["gene_prediction"] or ResultsLayout(root).version < 2:
        return {}
    moved: dict[str, str] = {}
    for relative in step0_starfish_copy_paths(starfish_dir):
        run = "/".join(relative.parts[:-1])  # geneFinder, families/<family>
        kept = stash_in_work(root, FOLDERS["gene_prediction"], f"{STEP0_STARFISH_WORK_TOOL}/{run}", starfish_dir / Path(*relative.parts))
        if kept is not None:
            moved[relative.as_posix()] = kept.relative_to(root).as_posix()
    return moved


def clean_work(sample_root: Path | str) -> int:
    """Empty ``z_work/`` (the folder stays out of the tree): the number of files removed. Nothing outside ``z_work/`` is touched."""
    base = Path(sample_root) / FOLDERS["work"]
    if not base.is_dir():
        return 0
    count = sum(1 for _ in _walk_files(base))
    shutil.rmtree(base)
    return count


def write_path(sample_dir: Path | str, legacy_relative: Path | str) -> Path:
    """``ResultsLayout(sample_dir).write_path(legacy_relative)``: the one call a writer makes in place of ``sample_dir / RELATIVE``."""
    return ResultsLayout(sample_dir).write_path(legacy_relative)


def locate(sample_dir: Path | str, legacy_relative: Path | str) -> Path:
    """``ResultsLayout(sample_dir).locate(legacy_relative)``: the one call a reader makes in place of ``sample_dir / RELATIVE``."""
    return ResultsLayout(sample_dir).locate(legacy_relative)


def step_directory_names() -> frozenset[str]:
    """Every directory name a step report sits in, in either layout (``sample_dir_of_report`` takes the sample from its parent)."""
    return frozenset(LEGACY_FOLDERS[step] for step in LEGACY_FOLDERS if step not in ("final", "logs")) | layout2_step_folders()


# ----- migration -----------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Move:
    source: str  # relative to the tree
    target: str  # relative to the tree
    reason: str  # "layout" or "duplicate"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _bigscape_work_moves(root: Path, legacy_dir: PurePosixPath) -> list[Move]:
    """The moves of BiG-SCAPE's working data (its database and full network, T624) out of a layout-1 ``bigscape/`` folder, planned before the folder's own move."""
    base = root / legacy_dir
    found = sorted({path for pattern in BIGSCAPE_WORK_GLOBS for path in base.glob(pattern) if path.is_file()})
    return [Move(path.relative_to(root).as_posix(), PurePosixPath(FOLDERS["work"], BGC_MINING_WORK_STEP, "bigscape", path.name).as_posix(), "work") for path in found]


def antismash_zip_moves(root: Path, legacy_dir: PurePosixPath) -> list[Move]:
    """The moves of antiSMASH's own ``<input stem>.zip`` out of a layout-1 ``antismash/`` folder to ``trash_to_review/antismash/`` (T627).

    antiSMASH 8.0.4 repackaged the folder it had just written as ``<stem>.zip`` (``--zip-output``, the default; new runs pass ``--no-zip-output``, T620). The
    file is a second copy and is listed, never deleted, but only when it is one: a zip file whose every file member is a file of the folder with the same size.
    A zip of anything else (the user's own file) stays where it is.
    """
    base = root / legacy_dir
    moves: list[Move] = []
    for candidate in sorted(base.glob("*.zip")):
        try:
            with zipfile.ZipFile(candidate) as archive:
                members = [info for info in archive.infolist() if not info.is_dir()]
        except (OSError, zipfile.BadZipFile):
            continue
        if members and all((base / info.filename).is_file() and (base / info.filename).stat().st_size == info.file_size for info in members):
            moves.append(Move(candidate.relative_to(root).as_posix(), PurePosixPath(TRASH_DIR, "antismash", candidate.name).as_posix(), "duplicate"))
    return moves


def plan_migration(root: Path | str) -> list[Move]:
    """The moves that take a layout-1 tree to layout 2 (nothing is touched).

    Whole folders move (a step folder, a mining tool folder, ``merged``, ``logs``); BGC Mining's four report files take their layout-2
    names; ``consolidated/<sample>_consolidated.gbk`` when it is byte for byte ``fungi_bgc_consolidated.gbk`` is the second copy and goes
    to ``trash_to_review/``. A tree that is already layout 2 has no move.
    """
    root = Path(root)
    layout = ResultsLayout(root)
    if layout.version >= 2:
        return []
    moves: list[Move] = []
    mining = root / LEGACY_FOLDERS["bgc_mining"]
    first_copy = mining / "fungi_bgc_consolidated.gbk"
    second = mining / f"{root.name}_consolidated.gbk"
    duplicate = first_copy.is_file() and second.is_file() and _sha256(first_copy) == _sha256(second)
    if duplicate:
        moves.append(Move(f"{LEGACY_FOLDERS['bgc_mining']}/{second.name}", f"{TRASH_DIR}/{second.name}", "duplicate"))
    for entry in sorted(os.listdir(root)):
        if not (root / entry).is_dir() or entry in (TRASH_DIR, *_V2_FOLDER_NAMES):
            continue
        if entry == LEGACY_FOLDERS["bgc_mining"]:
            for name in sorted(os.listdir(mining)):
                if duplicate and name == second.name:
                    continue
                relative = PurePosixPath(entry, name)
                if name == "bigscape" and (mining / name).is_dir():
                    moves.extend(_bigscape_work_moves(root, relative))
                moves.append(Move(relative.as_posix(), _legacy_to_v2(relative).as_posix(), "layout"))
        elif entry == LEGACY_FOLDERS["bgc_annotate"]:
            # BGC Annotate's caches and each tool's raw files are working data: layout 2 keeps them in z_work/ (T623)
            for name in sorted(os.listdir(root / entry)):
                relative = PurePosixPath(entry, name)
                if name in BGC_ANNOTATE_WORK_NAMES:
                    moves.append(Move(relative.as_posix(), PurePosixPath(FOLDERS["work"], FOLDERS["bgc_annotate"], name).as_posix(), "work"))
                else:
                    moves.append(Move(relative.as_posix(), _legacy_to_v2(relative).as_posix(), "layout"))
        elif entry in TOOL_WORKING_NAMES:
            # f-bgm.py's staging (a copy of the genome, its intermediates) and FunBGCeX's second cluster folder are working data (T621, T623, T624)
            for name in sorted(os.listdir(root / entry)):
                relative = PurePosixPath(entry, name)
                if name in TOOL_WORKING_NAMES[entry]:
                    moves.append(Move(relative.as_posix(), PurePosixPath(FOLDERS["work"], FOLDERS["bgc_mining"], entry, name).as_posix(), "work"))
                else:
                    moves.append(Move(relative.as_posix(), _legacy_to_v2(relative).as_posix(), "layout"))
            moves.extend(_copy_work_moves(root, entry))
        elif entry in LEGACY_FOLDERS.values() or entry in MINING_TOOL_FOLDERS:
            if entry == LEGACY_FOLDERS["gene_prediction"]:
                # Gene Prediction's starfish copies are planned from the layout-1 folder and move AFTER the folder (their source is where it lands)
                moves.append(Move(entry, _legacy_to_v2(PurePosixPath(entry)).as_posix(), "layout"))
                moves.extend(_step0_starfish_work_moves(root, entry))
                continue
            if entry == "bigscape":
                moves.extend(_bigscape_work_moves(root, PurePosixPath(entry)))
            if entry == "antismash":
                moves.extend(antismash_zip_moves(root, PurePosixPath(entry)))
            moves.append(Move(entry, _legacy_to_v2(PurePosixPath(entry)).as_posix(), "layout"))
            moves.extend(_copy_work_moves(root, entry))
    return moves


def _copy_work_moves(root: Path, entry: str) -> list[Move]:
    """The moves of :func:`tool_copy_paths` for a legacy tool folder, applied AFTER the folder's own move (their source is where the folder lands, T626)."""
    moved_to = _legacy_to_v2(PurePosixPath(entry))
    return [
        Move(
            PurePosixPath(moved_to, relative).as_posix(),
            PurePosixPath(FOLDERS["work"], FOLDERS["bgc_mining"], entry, relative.name).as_posix(),
            "work",
        )
        for relative in tool_copy_paths(entry, root / entry)
    ]


def _step0_starfish_work_moves(root: Path, entry: str) -> list[Move]:
    """The moves of :func:`step0_starfish_copy_paths` for a legacy ``gene_prediction/`` folder, applied AFTER the folder's own move (T627)."""
    moved_to = _legacy_to_v2(PurePosixPath(entry))
    return [
        Move(
            PurePosixPath(moved_to, "starfish", relative).as_posix(),
            PurePosixPath(FOLDERS["work"], FOLDERS["gene_prediction"], STEP0_STARFISH_WORK_TOOL, *relative.parts[:-1], relative.name).as_posix(),
            "work",
        )
        for relative in step0_starfish_copy_paths(root / entry / "starfish")
    ]


def migrate_tree(root: Path | str) -> dict:
    """Apply :func:`plan_migration` and write ``results_manifest.json``; returns the manifest. Nothing is deleted.

    A target that already exists stops the migration before any move (nothing is overwritten).
    """
    root = Path(root)
    # MetaEuk's dangling ``latest`` links (T627) hold no data, so they are removed, not moved: a link to nothing in ``trash_to_review/`` would be a broken entry of the ZIP again
    dangling = remove_dangling_latest_links(root)
    moves = plan_migration(root)
    for move in moves:
        if (root / move.target).exists():
            raise FileExistsError(f"{root / move.target} exists: the tree holds a layout-2 folder already; nothing was moved")
    for move in moves:
        target = root / move.target
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(root / move.source), str(target))
    for emptied in (LEGACY_FOLDERS["bgc_mining"], LEGACY_FOLDERS["bgc_annotate"], *TOOL_WORKING_NAMES):
        if (root / emptied).is_dir() and not any((root / emptied).iterdir()):
            (root / emptied).rmdir()  # emptied by the moves above: nothing in it is lost
    trashed = [m for m in moves if m.reason == "duplicate"]
    if trashed:
        (root / TRASH_DIR / "README.txt").write_text(
            "Second copies a migration to layout 2 (funsuite results migrate) did not keep: a file equal to another of the tree, or antiSMASH's own zip of its folder. Remove them when you wish.\n"
            + "".join(f"{m.source} -> {m.target}\n" for m in trashed),
            encoding="utf-8",
        )
    manifest = build_manifest(root, legacy_map={m.target: m.source for m in moves if m.reason in ("layout", "work")}, run=manifest_run_block(root))
    if dangling:
        manifest["removed_dangling_links"] = dangling  # relative to the tree as it was before the migration
    write_manifest(root, manifest)
    return manifest


# ----- manifest ------------------------------------------------------------------------------------------------------------------------


def _walk_files(root: Path) -> Iterator[Path]:
    for directory, subdirectories, names in os.walk(root):
        subdirectories.sort()
        for name in sorted(names):
            path = Path(directory) / name
            if path.name != MANIFEST_NAME or path.parent != root:
                yield path


def _step_of(relative: PurePosixPath) -> str | None:
    head = relative.parts[0] if relative.parts else ""
    for logical, folder in FOLDERS.items():
        if head == folder:
            return logical
    return None


#: The folders a manifest lists by size only (T624): working data a user may empty and the to-remove list; everything else is hashed.
UNHASHED_FOLDERS: tuple[str, ...] = (FOLDERS["work"], TRASH_DIR)


def build_manifest(
    root: Path | str, *, legacy_map: dict[str, str] | None = None, hash_files: bool = True, files: Iterable[Path] | None = None, run: dict | None = None
) -> dict:
    """The manifest of a tree: its layout version, the FunSuite code that wrote it (``funsuite_commit``, ``funsuite_dirty``, T645), and every file with its step, size and sha256 (``rows`` of a table is not counted yet).

    ``legacy_map`` records, for each path a migration moved, where it was (``layout_version`` 2 only), so a pointer a report stored in
    layout 1 resolves. ``run`` (T448, ``run_record.run_block``) is what the run's reports record of what it asked for, the status of each step and the
    tool versions, copied from them; the key is absent when the caller gives none, and a manifest written before it has none.
    """
    root = Path(root)
    layout = ResultsLayout(root)
    entries = []
    for path in files if files is not None else _walk_files(root):
        relative = PurePosixPath(path.relative_to(root).as_posix())
        try:
            size = path.stat().st_size
        except OSError:
            continue
        entry = {"path": relative.as_posix(), "step": _step_of(relative) if layout.version >= 2 else _step_of(_legacy_to_v2(relative)), "size": size}
        if hash_files and path.is_file() and relative.parts[0] not in UNHASHED_FOLDERS:
            entry["sha256"] = _sha256(path)
        entries.append(entry)
    return {
        "layout_version": layout.version if layout.version >= 2 else 1,
        "sample": root.name,
        "written": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "method": "funsuite-heuristic:results-manifest",
        **provenance.current_provenance().record(),  # T645: the code that wrote the manifest (the end of a run, a migration, `funsuite results manifest`)
        "hashed": bool(hash_files),
        "unhashed_folders": list(UNHASHED_FOLDERS) if hash_files else [],
        "legacy_map": dict(sorted((legacy_map or {}).items())),
        **({"run": run} if run is not None else {}),
        "files": entries,
    }


def _is_header_only_table(path: Path) -> bool:
    if path.suffix.lower() not in (".tsv", ".csv"):
        return False
    with open(path, "rb") as handle:
        return handle.read(1 << 20).count(b"\n") <= 1


def find_duplicates(root: Path | str) -> list[list[str]]:
    """Groups of paths (relative, sorted) under the sample's ``a_``-``i_`` folders whose non-empty files share a sha256 (T620, T612 b4).

    ``z_work/`` and ``trash_to_review/`` are not looked at (working data and the user's to-remove list), a zero-byte file and a header-only
    table are exempt: the two are "nothing to store twice", and so is a symbolic link (f-BGM's ``putative_BGC.csv`` at the sample root points into its run folder: one stored file, T626). Each group is a second copy that one-copy-of-each-file says should not exist.
    """
    root = Path(root)
    by_hash: dict[str, list[str]] = {}
    for folder in sorted(FOLDERS[k] for k in FOLDERS if k != "work"):
        base = root / folder
        if not base.is_dir():
            continue
        for path in _walk_files(base):
            try:
                if path.is_symlink() or path.stat().st_size == 0 or _is_header_only_table(path):
                    continue
            except OSError:
                continue
            by_hash.setdefault(_sha256(path), []).append(path.relative_to(root).as_posix())
    return sorted(sorted(group) for group in by_hash.values() if len(group) > 1)


def verify_manifest(root: Path | str) -> dict[str, list[str]]:
    """Compare a tree with its ``results_manifest.json`` (T624): ``missing`` (listed, gone), ``changed`` (size or sha256 differs; ``z_work/`` and ``trash_to_review/`` are listed and never compared) and ``added`` (a file outside
    ``z_work/`` and ``trash_to_review/`` the manifest does not list). Only an entry with a sha256 is compared by content; a manifest that was written without
    hashes (``hashed`` false) is compared by size. Raises ``FileNotFoundError`` when the tree has no manifest."""
    root = Path(root)
    path = root / MANIFEST_NAME
    if not path.is_file():
        raise FileNotFoundError(f"{path} does not exist: run `funsuite results manifest {root}` first")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    missing: list[str] = []
    changed: list[str] = []
    listed: set[str] = set()
    for entry in manifest.get("files", []):
        relative = entry["path"]
        listed.add(relative)
        if PurePosixPath(relative).parts[0] in UNHASHED_FOLDERS:
            continue  # working data and the to-remove list change on purpose: listed, never compared
        target = root / relative
        if not target.is_file():
            missing.append(relative)
        elif target.stat().st_size != entry.get("size") or (entry.get("sha256") and _sha256(target) != entry["sha256"]):
            changed.append(relative)
    added = sorted(
        relative
        for relative in (PurePosixPath(p.relative_to(root).as_posix()) for p in _walk_files(root))
        if relative.parts[0] not in UNHASHED_FOLDERS and relative.as_posix() not in listed
    )
    return {"missing": sorted(missing), "changed": sorted(changed), "added": [a.as_posix() for a in added]}


def write_manifest(root: Path | str, manifest: dict) -> Path:
    path = Path(root) / MANIFEST_NAME
    path.write_text(json.dumps(manifest, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    return path


# ----- a run's own records in layout 2 (T623) ----------------------------------------------------------------------------------------------


INPUT_RECORD_NAME = "input_record.json"


def write_input_record(sample_root: Path | str, sources: Iterable[Path | str], *, entry: str, input_from_step: dict | None = None) -> Path | None:
    """``a_input/input_record.json``: what the run was given (a layout-2 tree only; ``None`` for layout 1).

    Names, sizes and sha256 of the ``sources`` files (the path is a pointer to where the file was, never read back), the step that wrote the
    first one when it is another step's output (``input_from_step``), and the entry point (``bgc_mining``, ``web``, ``snakemake``). The file is
    written once per content: a run that gives the same record rewrites nothing, one that gives another replaces it. No input file is copied
    (one copy of each file: the input is the user's).
    """
    root = Path(sample_root)
    if ResultsLayout(root).version != 2:
        return None
    files = []
    for source in sources:
        path = Path(source).expanduser()
        if path.is_file():
            files.append({"name": path.name, "path": str(path.resolve()), "size": path.stat().st_size, "sha256": _sha256(path)})
    record = {"sample": root.name, "entry": entry, "input_from_step": input_from_step, "files": files, "method": "funsuite-heuristic:input-record"}
    target = root / FOLDERS["input"] / INPUT_RECORD_NAME
    try:
        if json.loads(target.read_text(encoding="utf-8")) == record:
            return target
    except (OSError, ValueError):
        pass
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return target


def manifest_run_block(root: Path | str, data: dict | None = None) -> dict:
    """The ``run`` block of a tree's manifest (T448): :func:`~funsuite_bgc_np.run_record.run_block` of ``data`` or, without it, of the tree's own merged or BGC Mining report."""
    from . import run_record  # run_record reads this module's resolver: imported here, when this module is complete

    return run_record.run_block(data if data is not None else run_record.dataset_of(root))


def refresh_manifest(sample_root: Path | str, data: dict | None = None) -> Path | None:
    """The manifest of a layout-2 tree at the end of a run (``None`` for layout 1: a manifest must never turn a layout-1 tree into layout 2).

    Every file outside ``z_work/`` and ``trash_to_review/`` carries its sha256 (T624: a run's gigabytes of caches are working data in ``z_work/``, which is
    listed by size only), and ``funsuite results manifest --verify`` checks the tree against it. Its ``run`` block (T448) is read from the dataset ``data``
    (the merged report the export just read) or, without it, from the tree's own merged or BGC Mining report: what the run asked for, the status of each
    step and the tool versions, all copied from what the steps recorded (``run_record.run_block``).
    """
    root = Path(sample_root)
    if ResultsLayout(root).version != 2 or not root.is_dir():
        return None
    return write_manifest(root, build_manifest(root, run=manifest_run_block(root, data)))


# ----- Snakemake (T623) ----------------------------------------------------------------------------------------------------------------------


def snakemake_path(path: str) -> str:
    """A path of the workflow, ``results/<sample>/<layout-1 relative path>``, in the layout a fresh run writes (:data:`FRESH_TREE_LAYOUT`).

    ``results/{sample}/consolidated/fungi_bgc_consolidated.json`` is ``results/{sample}/c_step1_bgc_mining/bgc_mining.json`` in layout 2; a path
    with no part below the sample, and a path outside ``results/``, are returned unchanged. Wildcards are text here, so the one function serves
    a rule's pattern and an evaluated f-string. The rules never write a layout-1 tree after the switch: :func:`layout1_samples` refuses one
    when the workflow is parsed.
    """
    parts = PurePosixPath(path).parts
    if FRESH_TREE_LAYOUT != 2 or len(parts) < 3 or parts[0] != "results":
        return path
    return PurePosixPath(*parts[:2], *_legacy_to_v2(PurePosixPath(*parts[2:])).parts).as_posix()


def layout1_samples(results_dir: Path | str, samples: Iterable[str]) -> list[str]:
    """The samples of ``results_dir`` whose tree is a layout-1 tree (``funsuite results migrate`` converts it): the rules, which write layout 2, refuse them."""
    root = Path(results_dir)
    return [name for name in samples if (root / name).is_dir() and ResultsLayout(root / name).version == 1]
