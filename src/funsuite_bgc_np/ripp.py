"""Fungal RiPP precursor heuristic (FunSuite) plus RAIChU linear peptide assembly.

Three components:

1. :class:`FungalRippPrecursorHunter` — a **FunSuite heuristic, not a published
   tool**. It scans antiSMASH's own annotation of a region's genes for hallmark RiPP
   tailoring enzyme keywords and Pfam accessions (:data:`ANTISMASH_ANNOTATION_QUALIFIERS`;
   never a note the input file carried, decision 34, T309), then applies hand-written regular
   expressions to guess where a precursor peptide is cleaved. Nothing here is
   benchmarked against a curated precursor set, and no upstream predictor is
   consulted, so every family and boundary it emits is a *hypothesis*: the fields
   are named ``ripp_family_hypothesis`` and ``cleavage_hypothesis`` and every
   record carries ``method = funsuite-heuristic:ripp-hunter (unbenchmarked)``
   (:data:`RIPP_HUNTER_METHOD`). It is not a substitute for FunBGCeX ``-m ripps``
   or for a curated MSDIN / dikaritin precursor database.
2. :class:`RaichuRippRunner` — a thin wrapper over RAIChU
   (``raichu.ripp.RiPPCluster``) that assembles the **linear** peptide from a core
   sequence and renders its 2D diagram. No macrocyclisation is applied: RAIChU
   closes rings only from explicit ``MacrocyclizationRepresentation`` atom pairs,
   and nothing in this pipeline determines them, so the product is always reported
   as linear (``is_cyclic`` is always ``False``). A missing RAIChU install is a
   loud :class:`RaichuUnavailableError`, never a silent fallback.
3. :func:`predict_ripp_from_genbank` — standalone facade over the two above.

Failures are never swallowed (T115). A GenBank file that cannot be read raises
:class:`RippInputError` (the caller decides: Chemical Structure records it on the BGC, ``funsuite ripp`` stops);
an ORF with a codon that is not DNA, or a record without sequence, is skipped and named in the
hunter's ``warnings``; a RAIChU failure is returned in ``error`` (the assembly) or ``svg_error``
(the drawing) of the result.
"""

from __future__ import annotations

import contextlib
import logging
import os
import re
from pathlib import Path
from typing import Any

# Force headless non-GUI matplotlib backend (Agg) to prevent macOS thread crash
os.environ["MPLBACKEND"] = "Agg"
# Best effort by design: Agg only keeps a headless run off the GUI backends, and nothing here
# needs matplotlib. `matplotlib.use(..., force=True)` raises ImportError when the backend cannot be
# loaded and ValueError for a name it does not know (probed with matplotlib 3.11); nothing else.
with contextlib.suppress(ImportError, ValueError):
    import matplotlib

    matplotlib.use("Agg", force=True)

from Bio import SeqIO
from Bio.Data.CodonTable import TranslationError
from Bio.Seq import Seq, UndefinedSequenceError
from Bio.SeqRecord import SeqRecord

logger = logging.getLogger(__name__)

#: Provenance label for every value the precursor hunter emits. The hunter is a
#: FunSuite regular-expression heuristic with no held-out evaluation, hence the
#: explicit ``(unbenchmarked)`` suffix.
RIPP_HUNTER_METHOD = "funsuite-heuristic:ripp-hunter (unbenchmarked)"

# Canonical standard amino acids supported by RAIChU
STANDARD_AMINO_ACIDS = set("ACDEFGHIKLMNPQRSTVWY")


class RaichuUnavailableError(RuntimeError):
    """RAIChU (or PIKAChU) is not importable; raised instead of degrading silently."""


class RippInputError(ValueError):
    """The GenBank file handed to the precursor hunter cannot be read (T115).

    The message names the file and the reason. Callers choose what to do: Chemical Structure records it on the
    BGC's prediction and in the report, ``funsuite ripp`` stops with it.
    """


def read_genbank_records(gbk_path: Path | str) -> list[SeqRecord]:
    """Parse a GenBank file, or raise :class:`RippInputError` naming it and the reason.

    ``SeqIO.parse`` raises ``OSError`` (missing file, a directory, no permission) or ``ValueError``
    (a file cut inside its feature table, bytes that are not UTF-8: ``UnicodeDecodeError`` is a
    ``ValueError``); for an empty or non-GenBank file it yields no record and no error
    (Biopython 1.81), which is an input failure here too.
    """
    p = Path(gbk_path)
    try:
        records = list(SeqIO.parse(str(p), "genbank"))
    except (OSError, ValueError) as exc:
        raise RippInputError(f"{p.name}: {type(exc).__name__}: {exc}") from exc
    if not records:
        raise RippInputError(f"{p.name}: no GenBank record found (empty or not a GenBank file)")
    return records


# Keyword / Pfam signatures of fungal RiPP tailoring enzymes. Accessions were
# checked against the InterPro Pfam API (https://www.ebi.ac.uk/interpro/api/entry/pfam/):
#   PF00326 Peptidase_S9   — prolyl oligopeptidase family (POPB macrocyclase)
#   PF11807 UstYa          — mycotoxin biosynthesis protein UstYa, the DUF3328 family
#   PF04738 Lant_dehydr_N  — lantibiotic dehydratase, N terminus (LanB)
#   PF05147 LANC_like      — lanthionine synthetase C-like (LanC)
#   PF13575 DUF4135        — lanthipeptide synthetase domain, found with PF05147 (LanM)
#   PF05402 PqqD           — the PqqD-like fold of the RiPP Recognition Element (RRE)
#   PF04055 Radical_SAM    — radical SAM superfamily
# Matching a signature only says the keyword is present in the annotation text antiSMASH
# wrote (ANTISMASH_ANNOTATION_QUALIFIERS); the hunter itself runs no HMM and records no e-value.
RIPP_ENZYME_PATTERNS = {
    "POPB": re.compile(r"\b(pop[b]?|peptidase[_ ]s9|prolyl[_ ]oligopeptidase|prolyl[_ ]endopeptidase|macrocyclase|pf00326)\b", re.I),
    "DUF3328": re.compile(r"\b(duf3328|ustya|ustyb|ustq|pf11807|dikaritin)\b", re.I),
    "USTH": re.compile(r"\b(usth|peptidase[_ ]t|gamma[_ ]glutamyltranspeptidase|subtilase)\b", re.I),
    "LANTHIPEPTIDE": re.compile(r"\b(lanb|lanc|lanm|lanthionine|pf04738|pf05147|pf13575)\b", re.I),
    "RRE": re.compile(r"\b(rre|rrefam|pqqd|pf05402)\b", re.I),
    "METHYLTRANSFERASE": re.compile(r"\b(opha|borosin|methyltransferase|sam_mt)\b", re.I),
    "RADICAL_SAM": re.compile(r"\b(radical[_ ]sam|spasm|twitch|pf04055)\b", re.I),
}

#: What the machinery scan reads (T309, decisions 34 and 38): antiSMASH's own annotation of the region's genes, by
#: feature type. On a ``CDS``: the rule-based class of the gene (``/gene_kind``), the detection-rule HMM hits
#: (``/sec_met_domain``) and antiSMASH's function calls, rule-based and smCOG (``/gene_functions``). On an
#: ``aSDomain`` (NRPS/PKS domains, TIGRFAM hits, RREFinder's RREs) and a ``PFAM_domain`` (``--clusterhmmer`` /
#: ``--fullhmmer`` Pfam hits, the accession in ``/db_xref``) feature: the domain name, its description and its
#: accession. A domain feature counts only when antiSMASH wrote it (``/tool="antismash"``).
#:
#: Not read: every qualifier antiSMASH copies from the input file into its region files (``/note``, ``/db_xref`` and
#: ``/EC_number`` of a ``CDS`` or ``gene``, INSDC's ``/function``, ``/inference``), because an input file gives
#: identity only (decision 34): the same region used to gain or lose machinery with whoever had annotated the
#: genome. Not read either: the ``/product`` and ``/gene`` labels, identity labels that are never evidence
#: (decision 38), and the ``misc_feature`` features (antiSMASH's ``--tfbs`` binding sites of bacterial regulators,
#: or the input's own).
ANTISMASH_ANNOTATION_QUALIFIERS: dict[str, tuple[str, ...]] = {
    "CDS": ("gene_kind", "sec_met_domain", "gene_functions"),
    "aSDomain": ("aSDomain", "description", "identifier"),
    "PFAM_domain": ("aSDomain", "description", "db_xref"),
}

#: The feature types of :data:`ANTISMASH_ANNOTATION_QUALIFIERS` that antiSMASH creates itself, read only with its
#: ``/tool="antismash"`` (a ``CDS`` is the input's gene model; its three qualifiers above are antiSMASH's own).
_ANTISMASH_DOMAIN_FEATURES = frozenset({"aSDomain", "PFAM_domain"})


def _antismash_annotation_text(feat: Any) -> str:
    """The text of ``feat`` the machinery scan reads (:data:`ANTISMASH_ANNOTATION_QUALIFIERS`), ``""`` for none."""
    qualifiers = ANTISMASH_ANNOTATION_QUALIFIERS.get(feat.type)
    if not qualifiers:
        return ""
    if feat.type in _ANTISMASH_DOMAIN_FEATURES and "antismash" not in {
        str(tool).strip().lower() for tool in feat.qualifiers.get("tool", [])
    }:
        return ""
    return " ".join(str(value) for q in qualifiers for value in feat.qualifiers.get(q, []))


class FungalRippPrecursorHunter:
    """FunSuite heuristic: keyword machinery scan plus regex precursor cleavage guesses.

    Unbenchmarked. Every family and cleavage value it returns is a hypothesis
    labelled :data:`RIPP_HUNTER_METHOD`; none of them is an upstream tool result.
    """

    @classmethod
    def detect_machinery(cls, gbk_path: Path | str) -> list[str]:
        """Report which tailoring-enzyme keywords occur in antiSMASH's annotation of a region file's genes.

        Only :data:`ANTISMASH_ANNOTATION_QUALIFIERS` are read (T309): a note, a cross-reference or a label the
        input file carried never makes a machinery call.

        Raises:
            RippInputError: the file cannot be read (:func:`read_genbank_records`).
        """
        return cls._machinery_of(read_genbank_records(gbk_path))

    @staticmethod
    def _machinery_of(records: list[SeqRecord]) -> list[str]:
        detected = set()
        for record in records:
            for feat in record.features:
                joined = _antismash_annotation_text(feat)
                if not joined:
                    continue
                for enzyme_name, pattern in RIPP_ENZYME_PATTERNS.items():
                    if pattern.search(joined):
                        detected.add(enzyme_name)
        return sorted(detected)

    @classmethod
    def extract_candidate_smorfs(
        cls,
        gbk_path: Path | str,
        min_len: int = 15,
        max_len: int = 140,
    ) -> list[dict[str, Any]]:
        """Extract candidate precursor peptides from existing CDS and small 6-frame ORFs (smORFs).

        Every candidate has a ``strand``: ``1`` / ``-1`` for the strand a smORF was found on, and for
        an annotated CDS the strand of its location, or ``None`` (not recorded) when the CDS has no
        single strand, as a ``join`` of parts on both strands has none (T183). The strand is never
        read as forward, and nothing in Chemical Structure or the ``funsuite ripp`` output depends on it: the
        candidate is its declared translation.

        Raises:
            RippInputError: the file cannot be read (:func:`read_genbank_records`).
        """
        return cls._smorfs_of(read_genbank_records(gbk_path), min_len, max_len, Path(gbk_path).name)[0]

    @staticmethod
    def _smorfs_of(
        records: list[SeqRecord], min_len: int, max_len: int, source: str
    ) -> tuple[list[dict[str, Any]], list[str]]:
        """The candidates of ``records`` and what the scan skipped of ``source``, one sentence each."""
        candidates: list[dict[str, Any]] = []
        seen_seqs: set[str] = set()
        skipped: list[str] = []
        untranslatable = 0

        for record in records:
            # 1. Harvest existing annotated CDS translations
            for feat in record.features:
                if feat.type == "CDS":
                    locus = feat.qualifiers.get("locus_tag", ["unknown"])[0]
                    trans_list = feat.qualifiers.get("translation", [])
                    if trans_list:
                        seq_str = str(trans_list[0]).upper().replace("*", "")
                        if min_len <= len(seq_str) <= max_len and seq_str not in seen_seqs:
                            seen_seqs.add(seq_str)
                            candidates.append({
                                "source": "annotated_cds",
                                "locus_tag": locus,
                                "sequence": seq_str,
                                "start": int(feat.location.start),
                                "end": int(feat.location.end),
                                # None when the CDS has no single strand (a location whose parts lie
                                # on both strands): the declared translation is still the candidate,
                                # but no orientation is invented for it (T183).
                                "strand": feat.location.strand if feat.location.strand in (1, -1) else None,
                            })

            # 2. Six-frame smORF scan across the record DNA sequence
            try:
                dna_str = str(record.seq).upper()
            except UndefinedSequenceError:  # a ValueError: a record whose ORIGIN section is empty
                skipped.append(f"record {record.id} of {source} has no sequence: its six-frame smORF scan was skipped")
                continue
            if len(dna_str) >= 60:
                for strand, strand_seq in ((1, dna_str), (-1, str(record.seq.reverse_complement()).upper())):
                    for frame in range(3):
                        for match in re.finditer(r"(?=(ATG(?:...)*?(?:TAA|TAG|TGA)))", strand_seq[frame:], re.IGNORECASE):
                            orf_dna = match.group(1)
                            try:
                                pep = str(Seq(orf_dna).translate(to_stop=True)).upper()
                            except TranslationError:
                                # Biopython raises TranslationError (an Exception, not a ValueError)
                                # for a codon that is not IUPAC DNA ("ZZZ", "123"); ambiguity codes
                                # such as N translate to X. The ORF is skipped and counted, never hidden.
                                untranslatable += 1
                                continue
                            if min_len <= len(pep) <= max_len and pep not in seen_seqs:
                                # Only consider peptides with valid standard amino acids
                                if all(aa in STANDARD_AMINO_ACIDS for aa in pep):
                                    seen_seqs.add(pep)
                                    candidates.append({
                                        "source": "smorf_scan",
                                        "locus_tag": f"smorf_{len(candidates)+1}",
                                        "sequence": pep,
                                        "strand": strand,
                                    })
        if untranslatable:
            skipped.append(f"{untranslatable} ORF(s) with a codon that is not DNA were skipped by the smORF scan of {source}")
        return candidates, skipped

    @classmethod
    def predict_core_peptide(
        cls,
        precursor_seq: str,
        machinery: list[str] | None = None,
    ) -> tuple[str | None, str | None, str | None]:
        """Guess a leader/core boundary from sequence motifs and detected machinery keywords.

        This is a regex hypothesis, not a cleavage-site prediction from any
        published model. When no motif matches, the method returns no core rather
        than inventing one from an arbitrary C-terminal window.

        Returns:
            ``(core_peptide, cleavage_hypothesis, ripp_family_hypothesis)``, or
            ``(None, None, None)`` when no motif supports a boundary.
        """
        seq = precursor_seq.upper().strip()
        machinery = machinery or []
        m_set = set(machinery)

        # 1. MSDIN Family (Amatoxins / Phallotoxins)
        # Conserved MSDIN leader followed by proline-cleaved core peptide (7-8 aa)
        if seq.startswith("MSDIN") or re.match(r"^MSD[A-Z]{2}", seq) or "POPB" in m_set:
            p_match = re.search(r"([A-Z]{6,7}P)$", seq)
            if p_match:
                return p_match.group(1), "prolyl_cleavage", "Amatoxin/Phallotoxin (MSDIN)"
            msdin_match = re.search(r"MSD[A-Z]{2,15}[A-Z]*?([A-Z]{6,7}P)", seq)
            if msdin_match:
                core = msdin_match.group(1)
                return core, "prolyl_cleavage", "Amatoxin/Phallotoxin (MSDIN)"
            p_fallback = re.search(r"([A-Z]{6,9}P)$", seq)
            if p_fallback:
                return p_fallback.group(1), "prolyl_cleavage", "Amatoxin/Phallotoxin (MSDIN)"

        # 2. Dikaritin Family (Ustiloxins / Phomopsins)
        # Processed by DUF3328 / ustH; core peptides flanked by basic residues ([KR]...[KR])
        if "DUF3328" in m_set or "USTH" in m_set:
            basic_repeats = re.findall(r"(?<=[KR])([^KR]{3,8})(?=[KR])", seq)
            if basic_repeats:
                aromatic_repeats = [r for r in basic_repeats if any(aa in r for aa in ("Y", "W", "F"))]
                core = max(aromatic_repeats or basic_repeats, key=len)
                return core, "basic_cleavage", "Dikaritin (Ustiloxin-like)"

        # 3. Borosin / Omphalotin Family
        # Methyltransferase auto-tailoring: C-terminal repeat peptide
        if "METHYLTRANSFERASE" in m_set:
            c_term_match = re.search(r"([A-Z]{8,14}[VP])$", seq)
            if c_term_match:
                cand = c_term_match.group(1)
                return cand[-12:] if len(cand) > 12 else cand, "prolyl_cleavage", "Borosin (Omphalotin-like)"

        # 4. Lanthipeptides / General RiPPs
        # Leader peptide is acidic (Asp/Glu rich); core peptide contains Cys, Ser, Thr
        cys_ser_thr_match = re.search(r"([A-Z]{6,25})$", seq)
        if cys_ser_thr_match:
            c_cand = cys_ser_thr_match.group(1)
            # Check if candidate has reactive residues
            if any(aa in c_cand for aa in ("C", "S", "T")):
                fam = "Lanthipeptide" if "LANTHIPEPTIDE" in m_set else "Ribosomal Peptide"
                return c_cand, "terminal_cleavage", fam

        # 5. No motif matched. A short smORF is hypothesised to be its own core;
        # anything longer gets no core at all (the former ``seq[-10:]`` window was
        # an invented boundary and has been removed).
        if len(seq) <= 15:
            return seq, "whole_peptide", "Unclassified RiPP"
        return None, None, None

    @classmethod
    def hunt(
        cls,
        gbk_path: Path | str,
    ) -> dict[str, Any]:
        """Run the precursor heuristic over a regional GenBank record.

        ``heuristic_rank_score`` is an arbitrary ordering weight used only to sort
        candidates within this function. It is not a probability, an e-value or a
        calibrated confidence, and it is comparable only against other candidates
        from the same record.

        The file is parsed once. ``warnings`` lists what the scan skipped (a record without sequence,
        ORFs with a codon that is not DNA); an unreadable file raises instead.

        Raises:
            RippInputError: the file cannot be read (:func:`read_genbank_records`).
        """
        records = read_genbank_records(gbk_path)
        machinery = cls._machinery_of(records)
        candidates, warnings = cls._smorfs_of(records, 15, 140, Path(gbk_path).name)

        # Prioritize candidates:
        # 1. Matches MSDIN or basic repeat
        # 2. Contains known fungal RiPP motifs
        # 3. Annotated CDS over raw smORF
        scored_candidates = []
        for cand in candidates:
            seq = cand["sequence"]
            score = 0.0

            if seq.startswith("MSDIN"):
                score += 5.0
            elif re.match(r"^MSD[A-Z]{2}", seq):
                score += 3.5

            if re.search(r"[KR][A-Z]{3,8}[KR]", seq):
                score += 3.0

            if cand["source"] == "annotated_cds":
                score += 1.0

            # Bonus for reactive residues
            cys_count = seq.count("C")
            if cys_count >= 1:
                score += min(cys_count * 0.5, 2.0)

            core, cleav_hypothesis, fam_hypothesis = cls.predict_core_peptide(seq, machinery)

            scored_candidates.append({
                **cand,
                "heuristic_rank_score": score,
                "core_peptide": core,
                "cleavage_hypothesis": cleav_hypothesis,
                "ripp_family_hypothesis": fam_hypothesis,
                "method": RIPP_HUNTER_METHOD,
            })

        scored_candidates.sort(key=lambda x: x["heuristic_rank_score"], reverse=True)

        # Only a candidate with a motif-supported core can be carried forward.
        top_candidate = next(
            (c for c in scored_candidates if c.get("core_peptide")),
            None,
        )

        return {
            "machinery": machinery,
            "candidates_count": len(scored_candidates),
            "top_candidate": top_candidate,
            "candidates": scored_candidates[:10],
            "warnings": warnings,
            "method": RIPP_HUNTER_METHOD,
        }


class RaichuRippRunner:
    """Assembles the linear core peptide with RAIChU and renders its 2D diagram."""

    @staticmethod
    def synthesize_structure(
        core_peptide: str,
        full_peptide: str | None = None,
        gene_name: str = "ripp_precursor",
        output_svg_path: Path | str | None = None,
    ) -> dict[str, Any]:
        """Build the linear peptide SMILES (and optional SVG) for a core peptide via RAIChU.

        The product is linear. RAIChU macrocyclises only from explicit
        ``MacrocyclizationRepresentation`` atom pairs, and no tool in this pipeline
        determines the ring-closure atoms of a fungal RiPP, so ``is_cyclic`` is
        always ``False`` and ``cyclic_smiles`` is always empty.

        Raises:
            RaichuUnavailableError: RAIChU / PIKAChU are not installed.
        """
        result: dict[str, Any] = {
            "smiles": None,
            "linear_smiles": None,
            "cyclic_smiles": [],
            "core_peptide": core_peptide,
            "full_peptide": full_peptide or core_peptide,
            "is_cyclic": False,
            "svg_path": None,
            "svg_error": None,
            "error": None,
        }

        # Clean core peptide to valid canonical amino acids
        sanitized_core = "".join(aa for aa in core_peptide.upper() if aa in STANDARD_AMINO_ACIDS)
        if not sanitized_core:
            result["error"] = "Core peptide contains no standard amino acid residues"
            return result

        result["core_peptide"] = sanitized_core
        full_pep = full_peptide.upper() if full_peptide else sanitized_core

        # A missing RAIChU is an installation failure, not a reason to degrade.
        try:
            from pikachu.general import structure_to_smiles
            from raichu.drawing.drawer import RaichuDrawer
            from raichu.ripp import RiPPCluster
        except ImportError as exc:
            raise RaichuUnavailableError(
                "RAIChU/PIKAChU are not importable, so no RiPP structure can be "
                f"assembled ({exc}). Nothing is installed at run time: create and use the "
                "'funsuite-raichu' environment (workflow/envs/raichu.yaml) or run "
                "'funsuite setup', then retry. Pass --skip-raichu to run Chemical Structure without "
                "structure synthesis."
            ) from exc

        # RAIChU and PIKAChU have no exception contract: they raise ValueError, RuntimeError,
        # PIKAChU's own StructureError / DrawingError and, for input conditions, a bare Exception
        # (raichu 1.0.2, pikachu-chem 1.1.6), so the two catches below stay broad. Neither hides
        # anything: the failure is returned in ``error`` / ``svg_error`` with its type and message.
        try:
            # RAIChU assembles the linear chain; macrocyclisations=None because no
            # upstream tool supplies the ring-closure atoms.
            cluster = RiPPCluster(gene_name, full_pep, sanitized_core, macrocyclisations=None)
            cluster.make_peptide()
            linear_struct = cluster.chain_intermediate

            linear_smiles = structure_to_smiles(linear_struct) if linear_struct else None
            result["linear_smiles"] = linear_smiles
            result["smiles"] = linear_smiles

            # Render publication-ready vector SVG diagram of the linear product
            if output_svg_path and linear_struct:
                svg_p = Path(output_svg_path).expanduser().resolve()
                try:
                    svg_p.parent.mkdir(parents=True, exist_ok=True)
                    drawer = RaichuDrawer(
                        linear_struct,
                        dont_show=True,
                        ripp=True,
                        make_linear=True,
                    )
                    drawer.draw_structure()
                    drawer.write_svg(str(svg_p))
                    if svg_p.is_file() and svg_p.stat().st_size > 0:
                        result["svg_path"] = str(svg_p)
                    else:
                        result["svg_error"] = f"RAIChU wrote no SVG to {svg_p.name}"
                except Exception as svg_err:
                    result["svg_error"] = f"{type(svg_err).__name__}: {svg_err}"
                if result["svg_error"]:
                    logger.warning("Rendering SVG failed for %s: %s", gene_name, result["svg_error"])

        except Exception as exc:
            result["error"] = f"{type(exc).__name__}: {exc}"
            logger.warning("RAIChU RiPP assembly failed for %s: %s", gene_name, result["error"])

        return result


def predict_ripp_from_genbank(
    gbk_path: Path | str,
    output_svg_dir: Path | str | None = None,
) -> dict[str, Any]:
    """End-to-end standalone RiPP precursor hypothesis + linear structure assembly.

    Raises:
        RippInputError: the GenBank file cannot be read.
        RaichuUnavailableError: RAIChU / PIKAChU are not installed.
    """
    p = Path(gbk_path)
    hunt_res = FungalRippPrecursorHunter.hunt(p)

    top_cand = hunt_res.get("top_candidate")
    if not top_cand or not top_cand.get("core_peptide"):
        return {
            "status": "No candidate RiPP precursor found",
            "machinery": hunt_res.get("machinery", []),
            "smiles": None,
            "warnings": hunt_res.get("warnings", []),
            "method": RIPP_HUNTER_METHOD,
        }

    core_pep = top_cand["core_peptide"]
    full_pep = top_cand["sequence"]
    gene_name = top_cand.get("locus_tag", p.stem)

    svg_file = None
    if output_svg_dir:
        svg_file = Path(output_svg_dir) / f"{p.stem}_ripp_product.svg"

    struct_res = RaichuRippRunner.synthesize_structure(
        core_peptide=core_pep,
        full_peptide=full_pep,
        gene_name=gene_name,
        output_svg_path=svg_file,
    )

    return {
        "status": "Success" if not struct_res.get("error") else "Precursor found, RAIChU assembly failed",
        "bgc_id": p.stem,
        "machinery": hunt_res.get("machinery", []),
        "ripp_family_hypothesis": top_cand.get("ripp_family_hypothesis"),
        "cleavage_hypothesis": top_cand.get("cleavage_hypothesis"),
        "method": RIPP_HUNTER_METHOD,
        "full_precursor": full_pep,
        "core_peptide": core_pep,
        "smiles": struct_res.get("smiles"),
        "linear_smiles": struct_res.get("linear_smiles"),
        "cyclic_smiles": struct_res.get("cyclic_smiles", []),
        "is_cyclic": struct_res.get("is_cyclic", False),
        "product_svg": struct_res.get("svg_path"),
        "error": struct_res.get("error"),
        "svg_error": struct_res.get("svg_error"),
        "warnings": hunt_res.get("warnings", []),
        "all_candidates": hunt_res.get("candidates", []),
    }
