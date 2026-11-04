"""antiSMASH's Resfams ``resistance`` call, recorded as what it is: a match to a bacterial AMR profile (T690; R1 of T689, decision 79).

What antiSMASH 8.0.4 does (``antismash/detection/genefunctions/tools/resistance.py``, read in the ``funsuite-antismash`` env on 2026-11-04):
``classify`` runs ``scan_profiles_for_functions(cds_features, <database_dir>/resfam/Resfams.hmm, hmmscan_opts=["--cut_ga"])`` (``tools/core.py``:
``hmmscan``, the best hit of each CDS) and maps EVERY CDS that has a hit to ``GeneFunction.RESISTANCE``. There is no score tuning, no per-profile
policy and no taxon gate. The module's header names the source: "the Resfam core database as supplied by http://www.dantaslab.org/resfams"
(Gibson, Forsberg and Dantas, ISME J. 2014, doi:10.1038/ismej.2014.106), 123 profiles of bacterial clinical antibiotic resistance.

What the JSON keeps of a hit (``HMMHit.to_json``, ``tools.resist.best_hits[<cds>]`` of ``antismash.detection.genefunctions``): ``query_id``,
``reference_id`` (the best profile's NAME, e.g. ``ABC_efflux``), ``bitscore``, ``evalue``, ``query_start``, ``query_end`` (``subfunctions`` and
``description`` are empty for this tool), and ``function_mapping[<cds>]`` = ``"resistance"``; the CDS carries the line
``resistance (resist) <profile>`` in its ``gene_functions`` qualifier. **The JSON holds neither the profile's accession nor its gathering
threshold, and does not say which threshold mode ran** (``--cut_ga`` is the constant of ``resistance.py``). The accession (``RF0007`` for ``ABC_efflux``), the
description (with its ARO accession) and the GA cut-offs are fields of the profile in ``Resfams.hmm`` (HMMER3 profile file format: ``NAME``,
``ACC``, ``DESC``, ``GA``): this module reads them, through pyhmmer (HMMER's own reader), from the copy antiSMASH installed in its database
directory (``mining.antismash_database_dir()``, ``resfam/Resfams.hmm``; ``funsuite setup`` puts it there with antiSMASH's databases), and
says so in the row. A host without that file (a tree moved to another machine) still gets the row, with the profile's name from the JSON and
``profile_metadata: "file_not_read"``: nothing is guessed. Nothing is downloaded and the file is never copied, vendored or redistributed (its
licence could not be read from a primary source, ``resistance_review.md`` §11).

**What the row claims** (T689 D1, R1): the protein resembles a profile built from characterised bacterial resistance proteins, nothing more.
Measured on fungal proteins (``resistance_review.md`` §6.1): the profiles fire on 0.03-0.33 % of proteins, and what fires is ABC transporters
(``ABC_efflux``, ``msbA``) and metallo-beta-lactamase-fold biosynthetic enzymes (``ClassB``, ``SubclassB1``: AFUA_4G00220 of the endocrocin
cluster, FVEG_12526 of the fusaric acid cluster), never a beta-lactamase, an aminoglycoside-modifying enzyme or a ``van`` / ``erm`` / ``tet`` gene.
So the sentence of a row is ``matches bacterial AMR profile <name>`` and never "resistance gene", the row is E5, it is in the policies'
``never_informs_level`` and it is named by no class of the class map: it changes no role, class, level, flag or EC of its gene.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: The feature type of the row (vocabulary 1.24.0; ``never_informs_level`` and capped at E5 by the policies).
FEATURE_TYPE = "bacterial_amr_model_hit"
#: The model set the profile belongs to, said on every row (card T690).
MODEL_SET = "Resfams (bacterial clinical AMR)"
#: The threshold mode of antiSMASH 8.0.4's call: ``hmmscan_opts=["--cut_ga"]`` in ``tools/resistance.py``. The JSON does not record it.
THRESHOLD_MODE = "hmmscan --cut_ga"
#: The label antiSMASH gives the hit (``str(GeneFunction.RESISTANCE)``): upstream's word, kept as a qualifier and never used in the row's own prose.
ANTISMASH_FUNCTION = "resistance"
#: The genefunctions tool whose best hits these are (the key of ``tools`` in the JSON and the tool of the ``gene_functions`` line).
TOOL_KEY = "resist"
#: The wording of a row (card T690): what the hit IS. A test pins that it never says "resistance gene".
WORDS = "matches bacterial AMR profile"
#: The file in antiSMASH's database directory.
DATABASE_PARTS = ("resfam", "Resfams.hmm")

#: ``profile_metadata`` of a row: the profile's accession, description and GA cut-offs were read from the installed ``Resfams.hmm``; the file was
#: read and holds no profile of that name; the file could not be read at all.
METADATA_READ = "read"
METADATA_PROFILE_MISSING = "profile_not_in_file"
METADATA_FILE_NOT_READ = "file_not_read"


def hit_words(profile: str) -> str:
    """The sentence of a row: ``matches bacterial AMR profile <name>`` (the row's ``feature_label``)."""
    return f"{WORDS} {profile}"


@dataclass(frozen=True)
class ResfamsProfile:
    """One profile of ``Resfams.hmm``: the fields the JSON does not keep."""

    name: str
    accession: str | None
    description: str | None
    #: The profile's GA (gathering) cut-offs ``(sequence, domain)`` that ``hmmscan --cut_ga`` applies, or ``None`` when the profile has none.
    gathering: tuple[float, float] | None


@dataclass(frozen=True)
class ResfamsDatabase:
    """The profiles of an installed ``Resfams.hmm``, by NAME, and the identity of the file (size and sha256: in the harvest's cache key)."""

    profiles: Mapping[str, ResfamsProfile]
    size: int
    sha256: str

    def record(self) -> dict[str, Any]:
        """What the run's summary and cache key say of the file: never its path (a results tree is relocatable)."""
        return {"read": True, "profiles": len(self.profiles), "size": self.size, "sha256": self.sha256}


def resfams_path() -> Path:
    """Where antiSMASH's database directory holds ``Resfams.hmm`` (``mining.antismash_database_dir()``; imported here, not at the module's import)."""
    from ..mining import antismash_database_dir

    return antismash_database_dir().joinpath(DATABASE_PARTS[0]).joinpath(DATABASE_PARTS[1])  # one argument at a time: Python 3.10


def read_database(path: Path | None = None) -> tuple[ResfamsDatabase | None, str | None]:
    """``(database, None)`` for a readable ``Resfams.hmm``, else ``(None, reason)``. Reading the file is optional: the row's profile name is the
    JSON's, so a missing or unreadable file costs the accession, the description and the GA cut-offs, said in the row and in the run's summary;
    it is no failure of the harvest (antiSMASH ran with its own copy)."""
    path = resfams_path() if path is None else path
    try:
        import pyhmmer

        profiles: dict[str, ResfamsProfile] = {}
        with pyhmmer.plan7.HMMFile(path) as handle:
            for hmm in handle:
                name = _text(hmm.name)
                gathering = tuple(float(value) for value in hmm.cutoffs.gathering) if hmm.cutoffs.gathering_available() else None
                profiles[name or ""] = ResfamsProfile(
                    name=name or "", accession=_text(hmm.accession) or None, description=_text(hmm.description) or None, gathering=gathering  # type: ignore[arg-type]
                )
        digest = hashlib.sha256()
        with open(path, "rb") as raw:
            for block in iter(lambda: raw.read(1 << 20), b""):
                digest.update(block)
        return ResfamsDatabase(profiles=profiles, size=path.stat().st_size, sha256=digest.hexdigest()), None
    except FileNotFoundError:
        return None, "Resfams.hmm is not in antiSMASH's database directory (resfam/Resfams.hmm)"
    except (OSError, ValueError, EOFError) as error:
        # never the path (an OSError's message names it): the reason is in the cache key, and a results tree is relocatable
        why = error.strerror if isinstance(error, OSError) else str(error).strip()
        return None, f"Resfams.hmm could not be read by pyhmmer ({type(error).__name__}: {why})"


def _text(value: Any) -> str:
    """A pyhmmer text field (``bytes`` or ``str`` by version, ``None`` when the file has no such line) as one line of text."""
    if value is None:
        return ""
    return " ".join((value.decode() if isinstance(value, bytes) else str(value)).split())


def not_read_record(reason: str | None) -> dict[str, Any]:
    """The summary's and cache key's account of a ``Resfams.hmm`` that was not read."""
    return {"read": False, "reason": reason or "not read"}


def row_qualifiers(profile: str, database: ResfamsDatabase | None) -> dict[str, Any]:
    """The qualifiers of one ``bacterial_amr_model_hit`` row (card T690): the model set and the threshold mode, the profile as the JSON names it
    and, from the installed ``Resfams.hmm`` when it was read, its accession, description and GA cut-offs. ``antismash_function`` is antiSMASH's
    own label of the hit, kept as upstream wrote it."""
    found = database.profiles.get(profile) if database is not None else None
    state = METADATA_FILE_NOT_READ if database is None else METADATA_READ if found is not None else METADATA_PROFILE_MISSING
    return {
        "model_set": MODEL_SET,
        "profile": profile,
        "profile_accession": found.accession if found else None,
        "profile_description": found.description if found else None,
        "threshold_mode": THRESHOLD_MODE,
        "gathering_threshold": list(found.gathering) if found and found.gathering else None,
        "profile_metadata": state,
        "genefunctions_tool": TOOL_KEY,
        "antismash_function": ANTISMASH_FUNCTION,
    }
