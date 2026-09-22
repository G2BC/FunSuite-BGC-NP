"""Pfam-window BGC classifier (``funsuite-pfamwin``): a FunSuite heuristic, not an upstream tool.

What this module does
---------------------
* Scans every CDS translation against the Pfam-A profiles of the model vocabulary with
  pyhmmer (``hmmsearch``, E-value <= :data:`DEFAULT_EVALUE_THRESHOLD`).
* Slides overlapping windows (default :data:`DEFAULT_WINDOW_LENGTH` aa, 50 % overlap) over
  the ordered CDS list of each contig, counts the Pfam accessions found in each window and
  scores the window with a scikit-learn classifier (random forest, multilayer perceptron or
  logistic regression).
* Propagates a positive call to the next ``successive`` windows, averages the window scores
  per gene ("majority vote") and reports each run of at least ``min_genes`` consecutive
  positive genes as one locus.
* Labels every locus, GFF3 line, GenBank ``/tool`` qualifier and summary row with
  ``method = funsuite-heuristic:pfamwin`` (:data:`PFAMWIN_METHOD`). The consolidation parser
  (:mod:`funsuite_bgc_np.consolidation.parsers.toucan`) carries the same label into
  ``fungi_bgc_consolidated.json``.

Where the classifiers come from
-------------------------------
No model ships with the package. ``funsuite setup`` / ``funsuite bootstrap-toucan``
(:func:`bootstrap_toucan`) download the public fungal BGC benchmark corpus ``pos50neg50``
(:data:`CORPUS_URL`, pinned to commit :data:`CORPUS_COMMIT` and verified against
:data:`CORPUS_SHA256`; :data:`CORPUS_LICENSE`; :data:`CORPUS_CITATION`), extract the Pfam
profiles of its accessions from a full ``Pfam-A.hmm`` into ``pfamwin_pfam.hmm``, train the
three classifiers on the ``train/`` split with fixed seeds (:func:`train_pfamwin_models`) and
evaluate them on the held-out ``validation/`` split. The vocabulary, the corpus and Pfam
provenance and the held-out precision / recall / F1 of each classifier are written to
``pfamwin_model_card.json`` (:data:`MODEL_CARD_NAME`) next to the models. The pre-flight
(:func:`prepare_toucan`) refuses to run when any of these is missing or incomplete; nothing
is downloaded or trained at run time.

What this module is not
-----------------------
The sliding-window / majority-vote design follows the upstream supervised framework TOUCAN,
which is **not** wrapped: this engine uses its own features, training and thresholds, so
nothing it emits is upstream output and it must not be cited as such. Wrapping the upstream
code is tracked in ``docs/remediation/tasks/T49``. The module, CLI subcommand, config key,
managed-assets directory and results directory still use the legacy identifier ``toucan``;
renaming them is ``docs/remediation/tasks/T69``.

Mandatory Rule:
All downloads and configurations must occur during installation and NOT during initialization.
At runtime/initialization, only pre-flight verification is performed; zero downloads occur.
"""

from __future__ import annotations

import csv
import datetime as _dt
import gzip
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import urllib.request
import zipfile
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from .base import BaseTool, registry, resolve_tool_output_dir
from .consolidation.parsers.toucan import PFAMWIN_METHOD, PFAMWIN_TOOL_NAME
from .reporting import PipelineReporter

# --------------------------------------------------------------------------------------
# Run-time defaults (FunSuite choices; nothing here is inherited from an upstream tool)
# --------------------------------------------------------------------------------------
DEFAULT_WINDOW_LENGTH = 7000  # amino acids per sliding window
DEFAULT_WINDOW_OVERLAP = 0.50  # fraction of the window shared with the next one
DEFAULT_THRESHOLD = 0.50  # positive-window probability cutoff
DEFAULT_SUCCESSIVE = 1  # number of following windows a positive call is propagated to
DEFAULT_CLASSIFIER = "randomforest"
DEFAULT_EVALUE_THRESHOLD = 1e-4
DEFAULT_MIN_GENES_PER_CLUSTER = 2
RANDOM_SEED = 42

# --------------------------------------------------------------------------------------
# Training corpus (downloaded and verified at installation only)
# --------------------------------------------------------------------------------------
CORPUS_COMMIT = "314a69e80dd6dd822a33d06d46def80f32f858be"
CORPUS_URL = (
    "https://raw.githubusercontent.com/bioinfoUQAM/fungalbgcdata/"
    f"{CORPUS_COMMIT}/pos50neg50.zip"
)
CORPUS_SHA256 = "f2bc1f57d59fa50c74cadc8d6af84b25ccdf984882522b53af027e60a0e93b38"
CORPUS_ARCHIVE_NAME = "pos50neg50.zip"
CORPUS_LICENSE = "CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)"
CORPUS_CITATION = (
    "Almeida H, Tsang A, Diallo AB (2019). Supporting supervised learning in fungal "
    "Biosynthetic Gene Cluster discovery: new benchmark datasets. MABM 2019 workshop, "
    "IEEE BIBM. arXiv:2001.03260. Data: https://github.com/bioinfoUQAM/fungalbgcdata"
)
#: ``train/`` holds 80 % of the corpus (160 BGCs + 160 non-BGC regions) and is the only
#: split the classifiers and the vocabulary are fitted on.
CORPUS_TRAIN_PREFIX = "pos50neg50/train/"
#: ``validation/`` holds the remaining 20 % (40 + 40) and is never seen during fitting: the
#: metrics recorded in the model card are computed on it.
CORPUS_HELD_OUT_PREFIX = "pos50neg50/validation/"
#: Negative instances are named ``ortho_<start>_<end>.negative.domains``; positives are MIBiG
#: accessions (``BGC0000003.domains``).
NEGATIVE_MARKER = ".negative."
#: Fraction of the corpus accessions that a Pfam source must provide for the bootstrap to
#: accept it (guards against pointing ``FUNSUITE_PFAM_HMM`` at a partial database).
MIN_PFAM_COVERAGE = 0.90

PFAM_A_URL = "https://ftp.ebi.ac.uk/pub/databases/Pfam/current_release/Pfam-A.hmm.gz"

# --------------------------------------------------------------------------------------
# Managed assets
# --------------------------------------------------------------------------------------
MODEL_CARD_NAME = "pfamwin_model_card.json"
MODEL_CARD_SCHEMA_VERSION = 1
PFAM_SUBSET_NAME = "pfamwin_pfam.hmm"
MODEL_FILES: dict[str, str] = {
    "randomforest": "pfamwin_rf.joblib",
    "mlp": "pfamwin_mlp.joblib",
    "logit": "pfamwin_logit.joblib",
}
CLASSIFIER_ALIASES: dict[str, str] = {
    "randomforest": "randomforest",
    "random_forest": "randomforest",
    "rf": "randomforest",
    "mlp": "mlp",
    "logit": "logit",
    "logistic": "logit",
    "logistic_regression": "logit",
    "logisticregression": "logit",
}
SUMMARY_FIELDNAMES: list[str] = [
    "sample",
    "cluster_id",
    "contig",
    "start",
    "end",
    "length_bp",
    "score",
    "classifier",
    "method",
    "tool",
    "gene_count",
    "genes",
    "pfam_domains",
    "gbk_file",
]


@dataclass(frozen=True)
class CDSFeature:
    """Represents a coding sequence (CDS) feature."""

    id: str
    contig: str
    start: int
    end: int
    strand: int  # 1 for +, -1 for -
    protein_id: str
    locus_tag: str
    product: str
    translation: str


@dataclass
class ContigData:
    """Holds contig sequence and its ordered list of CDS features."""

    contig_id: str
    sequence: str
    cds_list: list[CDSFeature] = field(default_factory=list)


@dataclass
class GenomeData:
    """Collection of contigs and annotations for an input sample."""

    sample_name: str
    contigs: dict[str, ContigData] = field(default_factory=dict)


@dataclass
class SlidingWindow:
    """A sliding window of contiguous genes across a contig."""

    window_id: str
    contig: str
    start_bp: int
    end_bp: int
    start_gene_idx: int
    end_gene_idx: int
    cds_features: list[CDSFeature]
    total_aa: int


@dataclass
class WindowPrediction:
    """Prediction result for a single sliding window."""

    window: SlidingWindow
    score: float
    is_positive: bool
    domains: list[str] = field(default_factory=list)


@dataclass
class PfamWindowCluster:
    """A locus called by the Pfam-window classifier (``method = funsuite-heuristic:pfamwin``)."""

    cluster_id: str
    sample: str
    contig: str
    start: int
    end: int
    score: float
    cds_features: list[CDSFeature]
    pfam_domains: list[str]
    classifier: str = DEFAULT_CLASSIFIER

    @property
    def genes(self) -> list[CDSFeature]:
        """Alias for cds_features for compatibility with cluster interfaces."""
        return self.cds_features


@dataclass(frozen=True)
class CorpusInstance:
    """One ``.domains`` file of the benchmark corpus: its Pfam accession counts and label."""

    name: str
    label: int  # 1 = BGC, 0 = non-BGC region
    counts: Counter[str]


# --------------------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------------------
def _say(reporter: PipelineReporter | None, message: str) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def _utc_now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def _non_empty(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def normalize_classifier(name: str) -> str:
    """Map a user-facing classifier name to a :data:`MODEL_FILES` key; unknown names fail."""
    key = CLASSIFIER_ALIASES.get(str(name).strip().lower().replace("-", "_"))
    if key is None:
        raise ValueError(
            f"unknown classifier {name!r}; choose one of {', '.join(MODEL_FILES)}"
        )
    return key


def sha256_of(path: str | Path) -> str:
    """Hex SHA-256 of a file, read in chunks."""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# --------------------------------------------------------------------------------------
# Asset locations
# --------------------------------------------------------------------------------------
def toucan_assets_dir() -> Path:
    """Directory of the managed assets (models, model card, Pfam subset, corpus archive)."""
    override = os.environ.get("FUNSUITE_TOUCAN_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".funsuite" / "toucan"


def get_toucan_model_path(
    classifier: str = DEFAULT_CLASSIFIER, assets_dir: Path | None = None
) -> Path | None:
    """Locate the serialized model (.joblib) of ``classifier`` in the managed assets."""
    path = (assets_dir or toucan_assets_dir()) / MODEL_FILES[normalize_classifier(classifier)]
    return path if _non_empty(path) else None


def get_model_card_path(assets_dir: Path | None = None) -> Path | None:
    """Locate ``pfamwin_model_card.json`` in the managed assets."""
    path = (assets_dir or toucan_assets_dir()) / MODEL_CARD_NAME
    return path if _non_empty(path) else None


def load_model_card(path: str | Path) -> dict[str, Any]:
    """Read a model card and check its structure; raise ``ValueError`` when it is unusable."""
    try:
        with open(path, encoding="utf-8") as fh:
            card = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read model card {path}: {exc}") from exc
    if not isinstance(card, dict) or card.get("schema_version") != MODEL_CARD_SCHEMA_VERSION:
        raise ValueError(
            f"model card {path} does not declare schema_version {MODEL_CARD_SCHEMA_VERSION}"
        )
    vocabulary = card.get("vocabulary")
    if (
        not isinstance(vocabulary, list)
        or not vocabulary
        or not all(isinstance(acc, str) for acc in vocabulary)
    ):
        raise ValueError(f"model card {path} has no Pfam vocabulary")
    classifiers = card.get("classifiers")
    if not isinstance(classifiers, dict) or not classifiers:
        raise ValueError(f"model card {path} lists no classifiers")
    for key, meta in classifiers.items():
        held_out = meta.get("held_out") if isinstance(meta, dict) else None
        if not isinstance(held_out, dict) or not all(
            isinstance(held_out.get(name), (int, float))
            for name in ("precision", "recall", "f1", "accuracy", "n")
        ):
            raise ValueError(
                f"model card {path} has no held-out metrics for classifier {key!r}"
            )
    return card


def write_model_card(card: dict[str, Any], path: str | Path) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(card, fh, indent=2)
        fh.write("\n")


def _pfam_candidates(assets_dir: Path, include_subset: bool) -> Iterator[Path]:
    """Yield the Pfam HMM locations FunSuite knows about, most specific first."""
    env_hmm = os.environ.get("FUNSUITE_PFAM_HMM")
    if env_hmm:
        yield Path(env_hmm).expanduser().resolve()
    if include_subset:
        yield assets_dir / PFAM_SUBSET_NAME
    yield assets_dir / "Pfam-A.hmm"
    yield Path.home() / ".funsuite" / "fbgm" / "external_file" / "Pfam-A.hmm"
    try:
        import antismash

        db_dir = Path(antismash.__file__).parent / "databases"
        if db_dir.is_dir():
            yield from sorted(db_dir.glob("**/Pfam-A.hmm"))
    except (ImportError, OSError, AttributeError, RuntimeError):
        return


def get_pfam_hmm_path(assets_dir: Path | None = None) -> Path | None:
    """Locate the Pfam HMM file to scan with, preferring the extracted vocabulary subset."""
    for candidate in _pfam_candidates(assets_dir or toucan_assets_dir(), include_subset=True):
        if _non_empty(candidate):
            return candidate
    return None


def _locate_full_pfam(assets_dir: Path) -> Path | None:
    """Like :func:`get_pfam_hmm_path` but never returns the vocabulary subset itself."""
    for candidate in _pfam_candidates(assets_dir, include_subset=False):
        if _non_empty(candidate):
            return candidate
    return None


def describe_missing_assets(
    classifier: str = DEFAULT_CLASSIFIER, assets_dir: Path | None = None
) -> list[str]:
    """List what keeps the classifier from running (empty when everything is in place)."""
    key = normalize_classifier(classifier)
    assets = assets_dir or toucan_assets_dir()
    problems: list[str] = []

    model_path = assets / MODEL_FILES[key]
    if not _non_empty(model_path):
        problems.append(f"classifier model {model_path} is missing")

    card_path = assets / MODEL_CARD_NAME
    card: dict[str, Any] | None = None
    if not _non_empty(card_path):
        problems.append(f"model card {card_path} is missing")
    else:
        try:
            card = load_model_card(card_path)
        except ValueError as exc:
            problems.append(str(exc))

    if card is not None:
        if key not in card["classifiers"]:
            problems.append(
                f"model card records no held-out metrics for classifier {key!r}"
            )
        expected = len(card["vocabulary"])
        pfam_meta = card.get("pfam") or {}
        if pfam_meta.get("profiles_found") != expected:
            problems.append(
                f"model card records {pfam_meta.get('profiles_found')} extracted Pfam "
                f"profiles for a vocabulary of {expected}"
            )

    if get_pfam_hmm_path(assets) is None:
        problems.append(
            "no Pfam HMM database found (FUNSUITE_PFAM_HMM, "
            f"{assets / PFAM_SUBSET_NAME}, {assets / 'Pfam-A.hmm'}, f-BGM or antiSMASH)"
        )
    return problems


def check_toucan_assets(
    classifier: str = DEFAULT_CLASSIFIER, assets_dir: Path | None = None
) -> bool:
    """True when the model, the model card with held-out metrics and the Pfam HMMs exist."""
    return not describe_missing_assets(classifier, assets_dir)


def verify_toucan_dependencies(classifier: str = DEFAULT_CLASSIFIER) -> list[str]:
    """Inspect the environment for the required Python modules and managed assets.

    Returns a list of error strings; empty if fully satisfied.
    """
    missing: list[str] = []
    required_modules = {
        "sklearn": "scikit-learn",
        "joblib": "joblib",
        "pyhmmer": "pyhmmer",
        "Bio": "biopython",
        "numpy": "numpy",
    }
    for mod, pkg in required_modules.items():
        if importlib.util.find_spec(mod) is None:
            missing.append(
                f"Missing Python package '{pkg}' (installed when the environment is created "
                "from environment.yml or workflow/envs/toucan.yaml; nothing is installed at run time)"
            )

    problems = describe_missing_assets(classifier)
    if problems:
        missing.append(
            f"{PFAMWIN_TOOL_NAME} assets are not ready in {toucan_assets_dir()}:\n  - "
            + "\n  - ".join(problems)
            + "\nRun 'funsuite setup' or 'funsuite bootstrap-toucan' during installation."
        )
    return missing


def prepare_toucan(
    reporter: PipelineReporter | None = None,
    classifier: str = DEFAULT_CLASSIFIER,
) -> None:
    """Pre-flight verification enforcing the zero-download rule before analysis.

    If any dependency or asset is missing, halts immediately with an actionable error message.
    """
    missing = verify_toucan_dependencies(classifier)
    if missing:
        errors_str = "\n  - ".join(missing)
        raise RuntimeError(
            f"{PFAMWIN_TOOL_NAME} failed pre-flight verification:\n  - {errors_str}\n\n"
            "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
            "Please run 'funsuite setup' or 'funsuite bootstrap-toucan' during installation."
        )

    if reporter:
        key = normalize_classifier(classifier)
        card = load_model_card(toucan_assets_dir() / MODEL_CARD_NAME)
        held_out = card["classifiers"][key]["held_out"]
        reporter.initialization(
            f"{PFAMWIN_TOOL_NAME}: classifier={key}, model={get_toucan_model_path(key)}, "
            f"pfam={get_pfam_hmm_path()}, held-out F1={held_out['f1']:.3f} "
            f"(n={held_out['n']}), method={PFAMWIN_METHOD}"
        )


# --------------------------------------------------------------------------------------
# Installation: corpus, Pfam subset, training, model card
# --------------------------------------------------------------------------------------
def ensure_corpus_archive(
    archive_path: str | Path, reporter: PipelineReporter | None = None
) -> Path:
    """Return the pinned corpus archive, downloading it if absent; refuse any other content."""
    archive = Path(archive_path)
    if _non_empty(archive):
        digest = sha256_of(archive)
        if digest == CORPUS_SHA256:
            return archive
        _say(reporter, f"Discarding {archive}: SHA-256 {digest} != pinned {CORPUS_SHA256}")
        archive.unlink()

    archive.parent.mkdir(parents=True, exist_ok=True)
    _say(reporter, f"Downloading the pos50neg50 benchmark corpus from {CORPUS_URL}...")
    partial = archive.with_name(archive.name + ".part")
    urllib.request.urlretrieve(CORPUS_URL, partial)
    digest = sha256_of(partial)
    if digest != CORPUS_SHA256:
        partial.unlink(missing_ok=True)
        raise RuntimeError(
            f"corpus archive downloaded from {CORPUS_URL} has SHA-256 {digest}, expected "
            f"{CORPUS_SHA256}; refusing to train on an unverified corpus"
        )
    partial.replace(archive)
    return archive


def parse_domains_text(text: str) -> Counter[str]:
    """Count Pfam accessions in one ``.domains`` file.

    Format (verified on the pinned archive): a ``>`` header line followed by one
    ``PF00109.26|ketoacyl-synt`` line per domain hit. The version suffix is stripped.
    """
    counts: Counter[str] = Counter()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(">"):
            continue
        acc = line.split("|", 1)[0].split(".", 1)[0].strip()
        if acc:
            counts[acc] += 1
    return counts


def load_corpus_split(archive_path: str | Path, prefix: str) -> list[CorpusInstance]:
    """Read every ``.domains`` file below ``prefix`` in the corpus archive."""
    instances: list[CorpusInstance] = []
    with zipfile.ZipFile(archive_path) as zf:
        for name in sorted(zf.namelist()):
            if not name.startswith(prefix) or not name.endswith(".domains"):
                continue
            label = 0 if NEGATIVE_MARKER in Path(name).name else 1
            text = zf.read(name).decode("utf-8", errors="replace")
            instances.append(
                CorpusInstance(name=name, label=label, counts=parse_domains_text(text))
            )
    if not instances:
        raise RuntimeError(f"no .domains files under {prefix!r} in {archive_path}")
    if {inst.label for inst in instances} != {0, 1}:
        raise RuntimeError(
            f"split {prefix!r} of {archive_path} does not contain both classes"
        )
    return instances


def corpus_accessions(instances: Iterable[CorpusInstance]) -> set[str]:
    """All Pfam accessions that occur in ``instances``."""
    return {acc for inst in instances for acc in inst.counts}


def vectorize(instances: Sequence[CorpusInstance], vocabulary: Sequence[str]) -> tuple[Any, Any]:
    """Count matrix (instances x vocabulary) and label vector."""
    import numpy as np

    index = {acc: i for i, acc in enumerate(vocabulary)}
    X = np.zeros((len(instances), len(vocabulary)), dtype=np.float32)
    y = np.array([inst.label for inst in instances], dtype=np.int32)
    for row, inst in enumerate(instances):
        for acc, n in inst.counts.items():
            col = index.get(acc)
            if col is not None:
                X[row, col] = n
    return X, y


def _binary_metrics(y_true: Any, y_pred: Any) -> dict[str, float | int]:
    tp = int(((y_true == 1) & (y_pred == 1)).sum())
    fp = int(((y_true == 0) & (y_pred == 1)).sum())
    fn = int(((y_true == 1) & (y_pred == 0)).sum())
    tn = int(((y_true == 0) & (y_pred == 0)).sum())
    n = tp + fp + fn + tn
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    accuracy = (tp + tn) / n if n else 0.0
    return {
        "n": n,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "accuracy": round(accuracy, 4),
    }


def _split_summary(instances: Sequence[CorpusInstance]) -> dict[str, int]:
    positives = sum(1 for inst in instances if inst.label == 1)
    return {
        "instances": len(instances),
        "positives": positives,
        "negatives": len(instances) - positives,
    }


def build_classifier(key: str) -> tuple[Any, dict[str, Any]]:
    """Instantiate the estimator for a :data:`MODEL_FILES` key with its recorded parameters."""
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.neural_network import MLPClassifier

    if key == "randomforest":
        params: dict[str, Any] = {"n_estimators": 100, "random_state": RANDOM_SEED}
        return RandomForestClassifier(**params), params
    if key == "mlp":
        params = {"hidden_layer_sizes": (64, 32), "max_iter": 500, "random_state": RANDOM_SEED}
        return MLPClassifier(**params), params
    if key == "logit":
        params = {"max_iter": 500, "random_state": RANDOM_SEED}
        return LogisticRegression(**params), params
    raise ValueError(f"no estimator registered for classifier {key!r}")


def train_pfamwin_models(
    corpus_archive: str | Path,
    target_dir: str | Path,
    allowed_accessions: Iterable[str] | None = None,
    reporter: PipelineReporter | None = None,
) -> dict[str, Any]:
    """Fit the classifiers on ``train/``, evaluate them on the held-out ``validation/`` split.

    ``allowed_accessions`` restricts the vocabulary to accessions whose Pfam profile is
    available (the bootstrap passes the profiles it extracted); corpus accessions outside it
    are listed under ``corpus.dropped_accessions`` and never used as features. Writes the
    model files and the model card (``pfam`` left ``None``) into ``target_dir`` and returns
    the card.
    """
    import joblib
    import numpy as np
    import sklearn

    archive = Path(corpus_archive)
    target = Path(target_dir)
    target.mkdir(parents=True, exist_ok=True)

    train = load_corpus_split(archive, CORPUS_TRAIN_PREFIX)
    held_out = load_corpus_split(archive, CORPUS_HELD_OUT_PREFIX)
    train_accessions = corpus_accessions(train)
    if allowed_accessions is None:
        vocabulary = sorted(train_accessions)
        dropped: list[str] = []
    else:
        allowed = set(allowed_accessions)
        vocabulary = sorted(train_accessions & allowed)
        dropped = sorted(train_accessions - allowed)
    if not vocabulary:
        raise RuntimeError(
            "no training feature is left after restricting the vocabulary to the available "
            "Pfam profiles"
        )

    X_train, y_train = vectorize(train, vocabulary)
    X_held, y_held = vectorize(held_out, vocabulary)
    _say(
        reporter,
        f"Training {len(MODEL_FILES)} classifiers on {len(train)} instances x "
        f"{len(vocabulary)} Pfam features (seed {RANDOM_SEED}); held-out split: "
        f"{len(held_out)} instances",
    )

    classifiers: dict[str, Any] = {}
    for key, filename in MODEL_FILES.items():
        model, params = build_classifier(key)
        model.fit(X_train, y_train)
        joblib.dump(model, target / filename, compress=3)
        metrics = _binary_metrics(y_held, np.asarray(model.predict(X_held)))
        classifiers[key] = {
            "file": filename,
            "estimator": type(model).__name__,
            "params": params,
            "held_out": metrics,
        }
        _say(
            reporter,
            f"  {key}: held-out precision={metrics['precision']:.3f} "
            f"recall={metrics['recall']:.3f} F1={metrics['f1']:.3f} (n={metrics['n']})",
        )

    card: dict[str, Any] = {
        "schema_version": MODEL_CARD_SCHEMA_VERSION,
        "tool": PFAMWIN_TOOL_NAME,
        "method": PFAMWIN_METHOD,
        "feature_type": "counts of Pfam-A accessions per instance (version suffix stripped)",
        "vocabulary": vocabulary,
        "corpus": {
            "archive": archive.name,
            "sha256": sha256_of(archive),
            "url": CORPUS_URL,
            "commit": CORPUS_COMMIT,
            "license": CORPUS_LICENSE,
            "citation": CORPUS_CITATION,
            "train": {"prefix": CORPUS_TRAIN_PREFIX, **_split_summary(train)},
            "held_out": {"prefix": CORPUS_HELD_OUT_PREFIX, **_split_summary(held_out)},
            "dropped_accessions": dropped,
        },
        "training": {
            "random_seed": RANDOM_SEED,
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
            "trained_at": _utc_now(),
        },
        "classifiers": classifiers,
        "pfam": None,
    }
    write_model_card(card, target / MODEL_CARD_NAME)
    return card


def _hmm_accession(hmm: Any) -> str:
    raw = hmm.accession or hmm.name
    text = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
    return text.split(".", 1)[0].strip()


def extract_pfam_subset(
    source: str | Path,
    accessions: Iterable[str],
    dest: str | Path,
    reporter: PipelineReporter | None = None,
) -> set[str]:
    """Copy the profiles of ``accessions`` from ``source`` into ``dest``; return those found."""
    import pyhmmer

    wanted = set(accessions)
    found: set[str] = set()
    dest_path = Path(dest)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    _say(reporter, f"Extracting {len(wanted)} Pfam profiles from {source} into {dest_path}...")
    partial = dest_path.with_name(dest_path.name + ".part")
    with (
        pyhmmer.plan7.HMMFile(str(source)) as hmm_file,
        open(partial, "wb") as out,
    ):
        for hmm in hmm_file:
            acc = _hmm_accession(hmm)
            if acc in wanted and acc not in found:
                hmm.write(out)
                found.add(acc)
    partial.replace(dest_path)
    return found


def _download_pfam_a(target_dir: Path, reporter: PipelineReporter | None) -> Path:
    """Download and decompress ``Pfam-A.hmm`` into the managed assets (installation step)."""
    gz_path = target_dir / "Pfam-A.hmm.gz"
    dest = target_dir / "Pfam-A.hmm"
    _say(reporter, f"Downloading Pfam-A.hmm from {PFAM_A_URL}...")
    urllib.request.urlretrieve(PFAM_A_URL, gz_path)
    with gzip.open(gz_path, "rb") as gz_in, open(dest, "wb") as f_out:
        shutil.copyfileobj(gz_in, f_out)
    gz_path.unlink(missing_ok=True)
    return dest


def bootstrap_toucan(
    reporter: PipelineReporter | None = None,
    assets_dir: str | Path | None = None,
    force_retrain: bool = False,
) -> Path:
    """Build the managed assets during installation: corpus, Pfam subset, models, model card.

    After this returns, :func:`prepare_toucan` passes without any network access.
    """
    target = Path(assets_dir).expanduser().resolve() if assets_dir else toucan_assets_dir()
    target.mkdir(parents=True, exist_ok=True)
    _say(reporter, f"Bootstrapping {PFAMWIN_TOOL_NAME} assets into {target}")

    if not force_retrain and all(
        not describe_missing_assets(key, target) for key in MODEL_FILES
    ):
        _say(
            reporter,
            f"{PFAMWIN_TOOL_NAME} assets are complete in {target}; nothing to do "
            "(use --force-retrain to rebuild them)",
        )
        return target

    archive = ensure_corpus_archive(target / CORPUS_ARCHIVE_NAME, reporter)
    train_accessions = corpus_accessions(load_corpus_split(archive, CORPUS_TRAIN_PREFIX))

    source = _locate_full_pfam(target)
    if source is None:
        source = _download_pfam_a(target, reporter)
    subset = target / PFAM_SUBSET_NAME
    found = extract_pfam_subset(source, train_accessions, subset, reporter)
    missing = sorted(train_accessions - found)
    if len(found) < MIN_PFAM_COVERAGE * len(train_accessions):
        subset.unlink(missing_ok=True)
        raise RuntimeError(
            f"{source} provides only {len(found)} of the {len(train_accessions)} Pfam "
            "accessions of the training corpus; it is not a complete Pfam-A.hmm. Point "
            "FUNSUITE_PFAM_HMM at a full Pfam-A.hmm and rerun 'funsuite bootstrap-toucan'."
        )
    if missing:
        _say(
            reporter,
            f"{len(missing)} corpus Pfam accession(s) are absent from {source} and are "
            f"dropped from the vocabulary: {', '.join(missing[:10])}"
            f"{', ...' if len(missing) > 10 else ''}",
        )

    card = train_pfamwin_models(archive, target, allowed_accessions=found, reporter=reporter)
    if len(card["vocabulary"]) != len(found):
        raise RuntimeError(
            f"vocabulary ({len(card['vocabulary'])}) and extracted Pfam profiles "
            f"({len(found)}) disagree; the managed assets in {target} are inconsistent"
        )
    card["pfam"] = {
        "source": str(source),
        "subset": str(subset),
        "profiles_expected": len(card["vocabulary"]),
        "profiles_found": len(found),
        "extracted_at": _utc_now(),
    }
    write_model_card(card, target / MODEL_CARD_NAME)
    _say(reporter, f"{PFAMWIN_TOOL_NAME} bootstrap complete in {target}")
    return target


# --------------------------------------------------------------------------------------
# Genome input
# --------------------------------------------------------------------------------------
def parse_genome_inputs(input_path: str | Path) -> GenomeData:
    """Parse genome contigs and CDS features from GenBank, or FASTA + GFF3."""
    path = Path(input_path).expanduser().resolve()
    sample_name = path.name

    if path.is_file():
        genome_folder = path.parent
        files = [path]
    else:
        genome_folder = path
        files = [p for p in genome_folder.iterdir() if p.is_file()]

    # 1. Search for GenBank files
    gbk_files = [p for p in files if p.suffix.lower() in (".gbff", ".gbk", ".genbank")]
    if gbk_files:
        best_gbk = max(gbk_files, key=lambda p: p.stat().st_size)
        return _parse_genbank_file(best_gbk, sample_name=sample_name)

    # 2. Search for FASTA + GFF
    fna_files = [p for p in files if p.suffix.lower() in (".fna", ".fasta", ".fa")]
    gff_files = [p for p in files if p.suffix.lower() in (".gff3", ".gff")]

    if fna_files and gff_files:
        best_fna = max(fna_files, key=lambda p: p.stat().st_size)
        best_gff = max(gff_files, key=lambda p: p.stat().st_size)
        return _parse_fasta_gff(best_fna, best_gff, sample_name=sample_name)

    raise ValueError(
        f"Could not find valid genome files in {genome_folder}. "
        "Provide either a GenBank file (.gbff/.gbk) or a FASTA (.fna) and GFF (.gff3) file."
    )


def _parse_genbank_file(gbk_path: Path, sample_name: str) -> GenomeData:
    """Extract contigs and CDS annotations from a GenBank file."""
    genome = GenomeData(sample_name=sample_name)

    records = list(SeqIO.parse(str(gbk_path), "genbank"))
    for record in records:
        contig_id = str(record.id)
        contig_seq = str(record.seq)
        cds_list: list[CDSFeature] = []

        for feature in record.features:
            if feature.type == "CDS":
                start = int(feature.location.start)
                end = int(feature.location.end)
                strand = int(feature.location.strand) if feature.location.strand else 1
                qualifiers = feature.qualifiers

                protein_id = qualifiers.get("protein_id", [""])[0]
                locus_tag = qualifiers.get("locus_tag", [qualifiers.get("gene", [""])])[
                    0
                ]
                if isinstance(locus_tag, list):
                    locus_tag = locus_tag[0] if locus_tag else ""
                product = qualifiers.get("product", [""])[0]
                translation = qualifiers.get("translation", [""])[0]

                if not translation:
                    # Translate from contig sequence
                    try:
                        extracted = feature.extract(record.seq)
                        translation = str(extracted.translate(to_stop=False)).rstrip(
                            "*"
                        )
                    except (KeyError, ValueError, TypeError):
                        translation = ""

                feat_id = locus_tag or protein_id or f"{contig_id}_{start}_{end}"
                cds = CDSFeature(
                    id=feat_id,
                    contig=contig_id,
                    start=start,
                    end=end,
                    strand=strand,
                    protein_id=protein_id or feat_id,
                    locus_tag=locus_tag or feat_id,
                    product=product,
                    translation=translation,
                )
                cds_list.append(cds)

        # Sort CDS features by genomic start coordinate
        cds_list.sort(key=lambda c: c.start)
        genome.contigs[contig_id] = ContigData(
            contig_id=contig_id,
            sequence=contig_seq,
            cds_list=cds_list,
        )

    return genome


def _parse_fasta_gff(fna_path: Path, gff_path: Path, sample_name: str) -> GenomeData:
    """Extract contigs and CDS annotations from FASTA and GFF3 files."""
    genome = GenomeData(sample_name=sample_name)

    for record in SeqIO.parse(str(fna_path), "fasta"):
        genome.contigs[str(record.id)] = ContigData(
            contig_id=str(record.id),
            sequence=str(record.seq),
            cds_list=[],
        )

    open_fn = gzip.open if gff_path.suffix == ".gz" else open
    with open_fn(gff_path, "rt", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            cols = line.split("\t")
            if len(cols) < 9:
                continue
            seqid, _, ftype, start_s, end_s, _, strand_s, _, attrs_s = cols
            if ftype.lower() != "cds":
                continue

            contig_data = genome.contigs.get(seqid)
            if not contig_data:
                continue

            start = int(start_s) - 1  # 0-indexed
            end = int(end_s)
            strand = -1 if strand_s == "-" else 1

            attrs = {}
            for part in attrs_s.split(";"):
                part = part.strip()
                if "=" in part:
                    k, v = part.split("=", 1)
                    attrs[k.strip()] = v.strip()

            feat_id = attrs.get("ID", attrs.get("Name", f"{seqid}_{start}_{end}"))
            protein_id = attrs.get("protein_id", feat_id)
            locus_tag = attrs.get("locus_tag", attrs.get("gene", feat_id))
            product = attrs.get("product", "")

            # Extract and translate CDS sequence
            subseq = contig_data.sequence[start:end]
            from Bio.Seq import Seq

            bioseq = Seq(subseq)
            if strand == -1:
                bioseq = bioseq.reverse_complement()
            try:
                translation = str(bioseq.translate(to_stop=False)).rstrip("*")
            except (KeyError, ValueError, TypeError):
                translation = ""

            cds = CDSFeature(
                id=feat_id,
                contig=seqid,
                start=start,
                end=end,
                strand=strand,
                protein_id=protein_id,
                locus_tag=locus_tag,
                product=product,
                translation=translation,
            )
            contig_data.cds_list.append(cds)

    for cdata in genome.contigs.values():
        cdata.cds_list.sort(key=lambda c: c.start)

    return genome


# --------------------------------------------------------------------------------------
# Scan, window, score, merge
# --------------------------------------------------------------------------------------
def run_pfam_annotation(
    proteins: list[tuple[str, str]],
    hmm_path: Path,
    evalue_threshold: float = DEFAULT_EVALUE_THRESHOLD,
    vocabulary: Iterable[str] | None = None,
    cpus: int = 4,
) -> dict[str, list[str]]:
    """Scan protein sequences against Pfam HMMs with pyhmmer.

    When ``vocabulary`` is given only those accessions are searched (the model cannot use
    any other feature). Returns, per protein id, the list of accession hits.
    """
    import pyhmmer

    protein_domains: dict[str, list[str]] = {pid: [] for pid, _ in proteins}
    if not proteins or not hmm_path.is_file():
        return protein_domains

    # Build pyhmmer DigitalSequence records
    alphabet = pyhmmer.easel.Alphabet.amino()
    easel_seqs = []
    for pid, seq_str in proteins:
        clean_seq = seq_str.replace("*", "").strip().upper()
        if not clean_seq:
            continue
        try:
            seq_bytes = clean_seq.encode("ascii")
            easel_seq = pyhmmer.easel.TextSequence(
                name=pid.encode("utf-8"),
                sequence=seq_bytes,
            ).digitize(alphabet)
            easel_seqs.append(easel_seq)
        except (ValueError, TypeError, KeyError, UnicodeEncodeError):
            continue

    if not easel_seqs:
        return protein_domains

    vocab_set = set(vocabulary) if vocabulary is not None else None

    def _iter_hmms(hmm_f: Any):
        for hmm in hmm_f:
            if vocab_set is not None and _hmm_accession(hmm) not in vocab_set:
                continue
            yield hmm

    with pyhmmer.plan7.HMMFile(str(hmm_path)) as hmm_file:
        for top_hits in pyhmmer.hmmsearch(_iter_hmms(hmm_file), easel_seqs, cpus=cpus):
            query = getattr(top_hits, "query", None)
            raw_acc = None
            if query is not None:
                raw_acc = getattr(query, "accession", None) or getattr(
                    query, "name", None
                )
            if not raw_acc:
                raw_acc = getattr(top_hits, "query_accession", None) or getattr(
                    top_hits, "query_name", None
                )
            acc_str = (
                raw_acc.decode("utf-8") if isinstance(raw_acc, bytes) else str(raw_acc)
            )
            pfam_acc = acc_str.split(".")[0].strip()

            for hit in top_hits:
                if hit.evalue <= evalue_threshold:
                    hit_id = (
                        hit.name.decode("utf-8")
                        if isinstance(hit.name, bytes)
                        else str(hit.name)
                    )
                    if hit_id in protein_domains:
                        protein_domains[hit_id].append(pfam_acc)

    return protein_domains


def generate_sliding_windows(
    cds_list: list[CDSFeature],
    window_length_aa: int = DEFAULT_WINDOW_LENGTH,
    overlap_fraction: float = DEFAULT_WINDOW_OVERLAP,
) -> list[SlidingWindow]:
    """Generate overlapping sliding windows across an ordered list of CDS features."""
    windows: list[SlidingWindow] = []
    if not cds_list:
        return windows

    total_genes = len(cds_list)
    step_aa = max(1, int(window_length_aa * (1.0 - overlap_fraction)))

    curr_start_idx = 0
    window_num = 1

    while curr_start_idx < total_genes:
        accum_aa = 0
        end_idx = curr_start_idx

        while end_idx < total_genes:
            gene_len = len(cds_list[end_idx].translation)
            accum_aa += max(1, gene_len)
            end_idx += 1
            if accum_aa >= window_length_aa:
                break

        window_cds = cds_list[curr_start_idx:end_idx]
        start_bp = min(c.start for c in window_cds)
        end_bp = max(c.end for c in window_cds)
        contig = window_cds[0].contig

        win = SlidingWindow(
            window_id=f"{contig}_win_{window_num:04d}",
            contig=contig,
            start_bp=start_bp,
            end_bp=end_bp,
            start_gene_idx=curr_start_idx,
            end_gene_idx=end_idx - 1,
            cds_features=window_cds,
            total_aa=accum_aa,
        )
        windows.append(win)
        window_num += 1

        # Calculate next starting index based on step_aa
        stepped_aa = 0
        next_start_idx = curr_start_idx + 1
        for idx in range(curr_start_idx, end_idx):
            stepped_aa += max(1, len(cds_list[idx].translation))
            if stepped_aa >= step_aa:
                next_start_idx = idx + 1
                break

        if next_start_idx <= curr_start_idx:
            curr_start_idx += 1
        else:
            curr_start_idx = next_start_idx

    return windows


def predict_sliding_windows(
    windows: list[SlidingWindow],
    protein_domains: dict[str, list[str]],
    model_path: Path,
    vocabulary: Sequence[str],
    threshold: float = DEFAULT_THRESHOLD,
) -> list[WindowPrediction]:
    """Score each sliding window with the trained classifier (feature order = ``vocabulary``)."""
    import joblib
    import numpy as np

    dom_to_idx = {dom: i for i, dom in enumerate(vocabulary)}
    model = joblib.load(model_path)

    # Build feature matrix
    X = np.zeros((len(windows), len(vocabulary)), dtype=np.float32)
    window_domains_list: list[list[str]] = []

    for i, win in enumerate(windows):
        win_doms: list[str] = []
        for cds in win.cds_features:
            doms = protein_domains.get(cds.id, [])
            win_doms.extend(doms)
            for dom in doms:
                idx = dom_to_idx.get(dom)
                if idx is not None:
                    X[i, idx] += 1.0
        window_domains_list.append(win_doms)

    # Predict probabilities
    if hasattr(model, "predict_proba"):
        probs = model.predict_proba(X)[:, 1]
    elif hasattr(model, "decision_function"):
        raw = model.decision_function(X)
        probs = 1.0 / (1.0 + np.exp(-raw))
    else:
        preds = model.predict(X)
        probs = preds.astype(np.float32)

    predictions: list[WindowPrediction] = []
    for i, win in enumerate(windows):
        score = float(probs[i])
        is_pos = score >= threshold
        predictions.append(
            WindowPrediction(
                window=win,
                score=score,
                is_positive=is_pos,
                domains=window_domains_list[i],
            )
        )

    return predictions


def apply_successive_merge(
    predictions: list[WindowPrediction],
    threshold: float = DEFAULT_THRESHOLD,
    successive: int = DEFAULT_SUCCESSIVE,
) -> list[WindowPrediction]:
    """Propagate a positive call (and its score) to the next ``successive`` windows."""
    if successive <= 0 or not predictions:
        return predictions

    results: list[WindowPrediction] = []
    succ_remaining = 0

    for pred in predictions:
        if pred.score >= threshold:
            results.append(pred)
            succ_remaining = successive
        elif succ_remaining > 0:
            last_score = results[-1].score if results else pred.score
            results.append(
                WindowPrediction(
                    window=pred.window,
                    score=last_score,
                    is_positive=True,
                    domains=pred.domains,
                )
            )
            succ_remaining -= 1
        else:
            results.append(pred)

    return results


def apply_majority_vote(
    predictions: list[WindowPrediction],
    contig_cds: list[CDSFeature],
    threshold: float = DEFAULT_THRESHOLD,
    min_genes: int = DEFAULT_MIN_GENES_PER_CLUSTER,
    sample_name: str = "sample",
    classifier: str = DEFAULT_CLASSIFIER,
) -> list[PfamWindowCluster]:
    """Average the window scores per gene and group consecutive positive genes into loci."""
    clusters: list[PfamWindowCluster] = []
    if not predictions or not contig_cds:
        return clusters

    # Map gene ID to list of scores from windows covering it
    gene_scores: dict[str, list[float]] = {cds.id: [] for cds in contig_cds}
    gene_domains: dict[str, set[str]] = {cds.id: set() for cds in contig_cds}

    for pred in predictions:
        for cds in pred.window.cds_features:
            if cds.id in gene_scores:
                gene_scores[cds.id].append(pred.score)
                gene_domains[cds.id].update(pred.domains)

    # Average score per gene
    gene_avg: dict[str, float] = {}
    for gid, scores in gene_scores.items():
        gene_avg[gid] = sum(scores) / len(scores) if scores else 0.0

    contig_id = contig_cds[0].contig
    curr_cluster_cds: list[CDSFeature] = []
    curr_scores: list[float] = []

    def _flush() -> None:
        if len(curr_cluster_cds) < min_genes:
            return
        all_doms = sorted(
            {d for c in curr_cluster_cds for d in gene_domains.get(c.id, set())}
        )
        clusters.append(
            PfamWindowCluster(
                cluster_id=f"{sample_name}_pfamwin_cluster_{len(clusters) + 1:03d}",
                sample=sample_name,
                contig=contig_id,
                start=min(c.start for c in curr_cluster_cds),
                end=max(c.end for c in curr_cluster_cds),
                score=sum(curr_scores) / len(curr_scores),
                cds_features=list(curr_cluster_cds),
                pfam_domains=all_doms,
                classifier=classifier,
            )
        )

    for cds in contig_cds:
        score = gene_avg.get(cds.id, 0.0)
        if score >= threshold:
            curr_cluster_cds.append(cds)
            curr_scores.append(score)
        else:
            _flush()
            curr_cluster_cds = []
            curr_scores = []
    _flush()

    return clusters


# --------------------------------------------------------------------------------------
# Export
# --------------------------------------------------------------------------------------
def export_toucan_clusters(
    clusters: list[PfamWindowCluster],
    genome_data: GenomeData,
    output_dir: Path,
) -> None:
    """Export cluster GenBank (.gbk), FASTA (.fna), GFF3 (.gff) and the summary TSV/JSON.

    Every artefact names :data:`PFAMWIN_TOOL_NAME` as its producer and carries
    :data:`PFAMWIN_METHOD`; coordinates in the files are 1-based inclusive.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    sample_name = genome_data.sample_name
    today = _dt.datetime.now(_dt.timezone.utc).strftime("%d-%b-%Y").upper()

    summary_rows = []

    for cluster in clusters:
        cid = cluster.cluster_id
        contig_data = genome_data.contigs.get(cluster.contig)
        if not contig_data:
            continue

        c_start = cluster.start
        c_end = cluster.end
        length_bp = c_end - c_start

        # 1. FASTA output
        cluster_seq = contig_data.sequence[c_start:c_end]
        fna_path = output_dir / f"{cid}.fna"
        with open(fna_path, "w", encoding="utf-8") as fh:
            fh.write(
                f">{cid} {cluster.contig}:{c_start + 1}-{c_end} length={length_bp} "
                f"score={cluster.score:.4f} method={PFAMWIN_METHOD}\n"
            )
            fh.writelines(
                cluster_seq[i : i + 80] + "\n" for i in range(0, len(cluster_seq), 80)
            )

        # 2. GenBank output (BiG-SCAPE compatible)
        rec = SeqRecord(
            from_string_to_seq(cluster_seq),
            id=cid,
            name=cid[:16],
            description=(
                f"{PFAMWIN_TOOL_NAME} predicted BGC {cid} on "
                f"{cluster.contig}:{c_start + 1}-{c_end}"
            ),
        )
        rec.annotations["molecule_type"] = "DNA"
        rec.annotations["date"] = today
        rec.annotations["topology"] = "linear"

        # Add region feature
        region_feat = SeqFeature(
            FeatureLocation(0, length_bp, strand=1),
            type="region",
            qualifiers={
                "tool": [PFAMWIN_TOOL_NAME],
                "method": [PFAMWIN_METHOD],
                "classifier": [cluster.classifier],
                "score": [f"{cluster.score:.4f}"],
                "product": ["biosynthetic gene cluster"],
            },
        )
        rec.features.append(region_feat)

        # Add CDS features with BiG-SCAPE tags
        for cds in cluster.cds_features:
            rel_start = max(0, cds.start - c_start)
            rel_end = min(length_bp, cds.end - c_start)
            if rel_end <= rel_start:
                continue

            cds_feat = SeqFeature(
                FeatureLocation(rel_start, rel_end, strand=cds.strand),
                type="CDS",
                qualifiers={
                    "locus_tag": [cds.locus_tag or cds.id],
                    "protein_id": [cds.protein_id or cds.id],
                    "product": [cds.product or "hypothetical protein"],
                    "translation": [cds.translation],
                    "gene_kind": ["biosynthetic"],
                    "gene_functions": [
                        (
                            f"biosynthetic ({PFAMWIN_METHOD}) {PFAMWIN_TOOL_NAME}: "
                            f"score={cluster.score:.4f}"
                        )
                    ],
                },
            )
            rec.features.append(cds_feat)

        gbk_path = output_dir / f"{cid}.gbk"
        with open(gbk_path, "w", encoding="utf-8") as fh:
            SeqIO.write(rec, fh, "genbank")

        # 3. GFF3 output
        gff_path = output_dir / f"{cid}.gff"
        with open(gff_path, "w", encoding="utf-8") as fh:
            fh.write("##gff-version 3\n")
            fh.write(
                f"{cluster.contig}\t{PFAMWIN_TOOL_NAME}\tregion\t{c_start + 1}\t{c_end}\t"
                f"{cluster.score:.4f}\t.\t.\tID={cid};Name={cid};method={PFAMWIN_METHOD};"
                f"classifier={cluster.classifier}\n"
            )
            for cds in cluster.cds_features:
                strand_char = "+" if cds.strand == 1 else "-"
                fh.write(
                    f"{cluster.contig}\t{PFAMWIN_TOOL_NAME}\tCDS\t{cds.start + 1}\t{cds.end}\t.\t"
                    f"{strand_char}\t0\tID={cds.id};Parent={cid};locus_tag={cds.locus_tag}\n"
                )

        gene_ids = ",".join(c.id for c in cluster.cds_features)
        doms_str = ",".join(cluster.pfam_domains)

        summary_rows.append(
            {
                "sample": sample_name,
                "cluster_id": cid,
                "contig": cluster.contig,
                "start": c_start + 1,
                "end": c_end,
                "length_bp": length_bp,
                "score": f"{cluster.score:.4f}",
                "classifier": cluster.classifier,
                "method": PFAMWIN_METHOD,
                "tool": PFAMWIN_TOOL_NAME,
                "gene_count": len(cluster.cds_features),
                "genes": gene_ids,
                "pfam_domains": doms_str,
                "gbk_file": str(gbk_path.name),
            }
        )

    # 4. Summary TSV
    tsv_out = output_dir / f"{sample_name}_pfamwin_summary.tsv"
    with open(tsv_out, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=SUMMARY_FIELDNAMES, delimiter="\t")
        writer.writeheader()
        for row in summary_rows:
            writer.writerow(row)

    # 5. Summary JSON
    json_out = output_dir / f"{sample_name}_pfamwin_summary.json"
    with open(json_out, "w", encoding="utf-8") as fh:
        json.dump(summary_rows, fh, indent=2)


def from_string_to_seq(seq_str: str) -> Any:
    """Helper to instantiate Bio.Seq.Seq."""
    from Bio.Seq import Seq

    return Seq(seq_str)


def is_toucan_complete(result_dir: Path) -> bool:
    """Check whether a run finished and produced the summary outputs."""
    res = Path(result_dir)
    if not res.is_dir():
        return False
    tsv_files = list(res.glob("*_pfamwin_summary.tsv"))
    json_files = list(res.glob("*_pfamwin_summary.json"))
    return len(tsv_files) > 0 and len(json_files) > 0


# --------------------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------------------
def run_toucan(
    input_path: str | Path,
    output_dir: str | Path = "results/toucan",
    classifier: str = DEFAULT_CLASSIFIER,
    threshold: float = DEFAULT_THRESHOLD,
    window_length: int = DEFAULT_WINDOW_LENGTH,
    overlap: float = DEFAULT_WINDOW_OVERLAP,
    successive: int = DEFAULT_SUCCESSIVE,
    min_genes: int = DEFAULT_MIN_GENES_PER_CLUSTER,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    **kwargs: Any,
) -> Path:
    """Run the Pfam-window classifier on a genome directory.

    Pre-flight verification ensures models and databases exist; zero downloads occur.
    """
    input_p = Path(input_path).expanduser().resolve()
    sample_out = resolve_tool_output_dir(
        input_p, output_dir, "toucan", sample_name=kwargs.get("sample_name")
    )
    sample_name = sample_out.parent.name
    display_name = f"{PFAMWIN_TOOL_NAME} ({sample_name})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(1, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    if is_toucan_complete(sample_out):
        if reporter and log_file:
            reporter.progress(
                f"Reused completed {PFAMWIN_TOOL_NAME} output: {sample_out}",
                log_file=log_file,
            )
            if own_tool_lifecycle:
                reporter.complete_tool(
                    1,
                    tool_idx,
                    total_tools,
                    display_name,
                    details=str(sample_out),
                )
        return sample_out

    # Pre-flight check (strictly zero downloads during runtime)
    key = normalize_classifier(classifier)
    prepare_toucan(reporter=None, classifier=key)

    model_path = get_toucan_model_path(key)
    card_path = get_model_card_path()
    pfam_path = get_pfam_hmm_path()
    if not model_path or not card_path or not pfam_path:
        raise RuntimeError(f"{PFAMWIN_TOOL_NAME} assets missing after pre-flight check.")
    vocabulary: list[str] = load_model_card(card_path)["vocabulary"]

    genome_data = parse_genome_inputs(input_p)

    # Collect all protein sequences across contigs
    all_proteins: list[tuple[str, str]] = []
    for cdata in genome_data.contigs.values():
        for cds in cdata.cds_list:
            if cds.translation:
                all_proteins.append((cds.id, cds.translation))

    if reporter and log_file:
        reporter.progress(
            f"Input: {len(genome_data.contigs)} contig(s), {len(all_proteins)} protein(s)",
            log_file=log_file,
        )
        reporter.progress(
            f"Pfam profiling with pyhmmer against {pfam_path.name} "
            f"({len(vocabulary)} vocabulary profiles)...",
            log_file=log_file,
        )

    protein_domains = run_pfam_annotation(
        proteins=all_proteins,
        hmm_path=pfam_path,
        evalue_threshold=kwargs.get("evalue_threshold", DEFAULT_EVALUE_THRESHOLD),
        vocabulary=vocabulary,
        cpus=int(kwargs.get("threads", 4) or 4),
    )

    if reporter and log_file:
        reporter.record(
            log_file,
            f"Pfam annotation completed: {len(protein_domains)} proteins mapped to domain architectures",
        )

    # Process each contig with sliding windows and scoring
    all_clusters: list[PfamWindowCluster] = []

    for cdata in genome_data.contigs.values():
        if not cdata.cds_list:
            continue

        windows = generate_sliding_windows(
            cds_list=cdata.cds_list,
            window_length_aa=window_length,
            overlap_fraction=overlap,
        )
        if not windows:
            continue

        predictions = predict_sliding_windows(
            windows=windows,
            protein_domains=protein_domains,
            model_path=model_path,
            vocabulary=vocabulary,
            threshold=threshold,
        )

        # Apply successive merge post-processing
        if successive > 0:
            predictions = apply_successive_merge(
                predictions=predictions,
                threshold=threshold,
                successive=successive,
            )

        # Apply majority voting across overlapping windows
        contig_clusters = apply_majority_vote(
            predictions=predictions,
            contig_cds=cdata.cds_list,
            threshold=threshold,
            min_genes=min_genes,
            sample_name=sample_name,
            classifier=key,
        )
        all_clusters.extend(contig_clusters)

    # Renumber cluster IDs sequentially across contigs
    for i, cluster in enumerate(all_clusters, start=1):
        cluster.cluster_id = f"{sample_name}_pfamwin_cluster_{i:03d}"

    if reporter and log_file:
        for c in all_clusters:
            reporter.record(
                log_file,
                f"{PFAMWIN_TOOL_NAME} locus: id={c.cluster_id}, contig={c.contig}, "
                f"span={c.start + 1}-{c.end}, genes={len(c.cds_features)}, score={c.score:.3f}",
            )
        reporter.progress(
            f"{PFAMWIN_TOOL_NAME}: {len(all_clusters)} locus/loci called "
            f"(classifier={key}, method={PFAMWIN_METHOD})",
            log_file=log_file,
        )
        reporter.progress(
            f"Exported cluster artifacts to {sample_out}",
            log_file=log_file,
        )
        if own_tool_lifecycle:
            reporter.complete_tool(
                1,
                tool_idx,
                total_tools,
                display_name,
                details=str(sample_out),
            )

    export_toucan_clusters(
        clusters=all_clusters,
        genome_data=genome_data,
        output_dir=sample_out,
    )

    return sample_out


class PfamWindowTool(BaseTool):
    """Step 1 tool wrapper for the Pfam-window classifier (legacy registry key ``toucan``)."""

    name = "toucan"
    step = 1
    step_name = "BGC Identification"
    description = (
        f"Pfam-window BGC classifier ({PFAMWIN_METHOD}): FunSuite heuristic trained at "
        "setup on the pos50neg50 benchmark corpus; not an upstream tool"
    )

    def check_dependencies(self) -> bool:
        missing = verify_toucan_dependencies()
        if missing:
            raise RuntimeError(
                f"{PFAMWIN_TOOL_NAME} dependencies or assets are missing:\n  - "
                + "\n  - ".join(missing)
            )
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> Any:
        return bootstrap_toucan(reporter=reporter)

    def prepare(self, reporter: PipelineReporter | None = None) -> None:
        prepare_toucan(reporter=reporter)

    def run(
        self,
        input_path: str | Path,
        output_dir: str | Path = "results",
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
        tool_idx: int = 1,
        total_tools: int = 1,
        **kwargs: Any,
    ) -> Path:
        tool_kwargs = dict(kwargs)
        classifier = tool_kwargs.pop("classifier", DEFAULT_CLASSIFIER)
        threshold = tool_kwargs.pop("threshold", DEFAULT_THRESHOLD)
        window_length = tool_kwargs.pop("window_length", DEFAULT_WINDOW_LENGTH)
        overlap = tool_kwargs.pop("overlap", DEFAULT_WINDOW_OVERLAP)
        successive = tool_kwargs.pop("successive", DEFAULT_SUCCESSIVE)
        min_genes = tool_kwargs.pop("min_genes", DEFAULT_MIN_GENES_PER_CLUSTER)
        return run_toucan(
            input_path=input_path,
            output_dir=output_dir,
            classifier=classifier,
            threshold=threshold,
            window_length=window_length,
            overlap=overlap,
            successive=successive,
            min_genes=min_genes,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **tool_kwargs,
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        return is_toucan_complete(Path(result_dir))


registry.register(PfamWindowTool())
