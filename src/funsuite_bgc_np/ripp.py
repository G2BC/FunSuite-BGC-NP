"""Fungal RiPP precursor heuristic (FunSuite) plus RAIChU linear peptide assembly.

Three components:

1. :class:`FungalRippPrecursorHunter` — a **FunSuite heuristic, not a published
   tool**. It scans regional GenBank annotation text for hallmark RiPP tailoring
   enzyme keywords and Pfam accessions, then applies hand-written regular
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
"""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Any

# Force headless non-GUI matplotlib backend (Agg) to prevent macOS thread crash
os.environ["MPLBACKEND"] = "Agg"
try:
    import matplotlib
    matplotlib.use("Agg", force=True)
except Exception:
    pass

from Bio import SeqIO
from Bio.Seq import Seq

logger = logging.getLogger(__name__)

#: Provenance label for every value the precursor hunter emits. The hunter is a
#: FunSuite regular-expression heuristic with no held-out evaluation, hence the
#: explicit ``(unbenchmarked)`` suffix.
RIPP_HUNTER_METHOD = "funsuite-heuristic:ripp-hunter (unbenchmarked)"

# Canonical standard amino acids supported by RAIChU
STANDARD_AMINO_ACIDS = set("ACDEFGHIKLMNPQRSTVWY")


class RaichuUnavailableError(RuntimeError):
    """RAIChU (or PIKAChU) is not importable; raised instead of degrading silently."""


# Keyword / Pfam signatures of fungal RiPP tailoring enzymes. Accessions were
# checked against the InterPro Pfam API (https://www.ebi.ac.uk/interpro/api/entry/pfam/):
#   PF00326 Peptidase_S9   — prolyl oligopeptidase family (POPB macrocyclase)
#   PF11807 UstYa          — mycotoxin biosynthesis protein UstYa, the DUF3328 family
#   PF04738 Lant_dehydr_N  — lantibiotic dehydratase, N terminus (LanB)
#   PF05147 LANC_like      — lanthionine synthetase C-like (LanC)
#   PF13575 DUF4135        — lanthipeptide synthetase domain, found with PF05147 (LanM)
#   PF05402 PqqD           — the PqqD-like fold of the RiPP Recognition Element (RRE)
#   PF04055 Radical_SAM    — radical SAM superfamily
# Matching a signature only says the keyword is present in the annotation text; it
# is not an HMM hit and carries no e-value.
RIPP_ENZYME_PATTERNS = {
    "POPB": re.compile(r"\b(pop[b]?|peptidase[_ ]s9|prolyl[_ ]oligopeptidase|prolyl[_ ]endopeptidase|macrocyclase|pf00326)\b", re.I),
    "DUF3328": re.compile(r"\b(duf3328|ustya|ustyb|ustq|pf11807|dikaritin)\b", re.I),
    "USTH": re.compile(r"\b(usth|peptidase[_ ]t|gamma[_ ]glutamyltranspeptidase|subtilase)\b", re.I),
    "LANTHIPEPTIDE": re.compile(r"\b(lanb|lanc|lanm|lanthionine|pf04738|pf05147|pf13575)\b", re.I),
    "RRE": re.compile(r"\b(rre|rrefam|pqqd|pf05402)\b", re.I),
    "METHYLTRANSFERASE": re.compile(r"\b(opha|borosin|methyltransferase|sam_mt)\b", re.I),
    "RADICAL_SAM": re.compile(r"\b(radical[_ ]sam|spasm|twitch|pf04055)\b", re.I),
}


class FungalRippPrecursorHunter:
    """FunSuite heuristic: keyword machinery scan plus regex precursor cleavage guesses.

    Unbenchmarked. Every family and cleavage value it returns is a hypothesis
    labelled :data:`RIPP_HUNTER_METHOD`; none of them is an upstream tool result.
    """

    @classmethod
    def detect_machinery(cls, gbk_path: Path | str) -> list[str]:
        """Report which tailoring-enzyme keywords occur in a GenBank file's annotation text."""
        detected = set()
        p = Path(gbk_path)
        if not p.is_file():
            return []

        try:
            for record in SeqIO.parse(str(p), "genbank"):
                for feat in record.features:
                    if feat.type not in {"CDS", "gene", "misc_feature"}:
                        continue
                    text_blocks = []
                    for q in ("product", "gene_kind", "note", "function", "gene", "sec_met_domain", "db_xref"):
                        vals = feat.qualifiers.get(q, [])
                        text_blocks.extend(str(v) for v in vals)
                    joined = " ".join(text_blocks)

                    for enzyme_name, pattern in RIPP_ENZYME_PATTERNS.items():
                        if pattern.search(joined):
                            detected.add(enzyme_name)
        except Exception as exc:
            logger.debug("Error inspecting tailoring machinery in %s: %s", p, exc)

        return sorted(detected)

    @classmethod
    def extract_candidate_smorfs(
        cls,
        gbk_path: Path | str,
        min_len: int = 15,
        max_len: int = 140,
    ) -> list[dict[str, Any]]:
        """Extract candidate precursor peptides from existing CDS and small 6-frame ORFs (smORFs)."""
        candidates: list[dict[str, Any]] = []
        seen_seqs: set[str] = set()
        p = Path(gbk_path)
        if not p.is_file():
            return candidates

        try:
            for record in SeqIO.parse(str(p), "genbank"):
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
                                    "strand": int(feat.location.strand or 1),
                                })

                # 2. Six-frame smORF scan across the record DNA sequence
                dna_str = str(record.seq).upper()
                if len(dna_str) >= 60:
                    for strand, strand_seq in ((1, dna_str), (-1, str(record.seq.reverse_complement()).upper())):
                        for frame in range(3):
                            for match in re.finditer(r"(?=(ATG(?:...)*?(?:TAA|TAG|TGA)))", strand_seq[frame:], re.IGNORECASE):
                                orf_dna = match.group(1)
                                try:
                                    pep = str(Seq(orf_dna).translate(to_stop=True)).upper()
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
                                except Exception:
                                    continue
        except Exception as exc:
            logger.debug("Error extracting smORFs from %s: %s", p, exc)

        return candidates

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
        """
        machinery = cls.detect_machinery(gbk_path)
        candidates = cls.extract_candidate_smorfs(gbk_path)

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
                "'funsuite setup', then retry. Pass --skip-raichu to run Step 2 without "
                "structure synthesis."
            ) from exc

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
                svg_p.parent.mkdir(parents=True, exist_ok=True)
                try:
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
                except Exception as svg_err:
                    logger.warning("Rendering SVG failed for %s: %s", gene_name, svg_err)

        except Exception as exc:
            result["error"] = str(exc)
            logger.warning("RAIChU RiPP assembly failed for %s: %s", gene_name, exc)

        return result


def predict_ripp_from_genbank(
    gbk_path: Path | str,
    output_svg_dir: Path | str | None = None,
) -> dict[str, Any]:
    """End-to-end standalone RiPP precursor hypothesis + linear structure assembly."""
    p = Path(gbk_path)
    hunt_res = FungalRippPrecursorHunter.hunt(p)

    top_cand = hunt_res.get("top_candidate")
    if not top_cand or not top_cand.get("core_peptide"):
        return {
            "status": "No candidate RiPP precursor found",
            "machinery": hunt_res.get("machinery", []),
            "smiles": None,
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
        "status": "Success",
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
        "all_candidates": hunt_res.get("candidates", []),
    }
