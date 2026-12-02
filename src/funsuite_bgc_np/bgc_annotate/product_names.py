"""BGC Annotate: predicted product names, policy P18 (T476; spec ``docs/bgc_annotate.md`` §29 and §6.2 P18; board decision 58
U3, the user's answer "product naming is high priority; enzyme names come from a specialised enzyme database, the other products
from a ranked scientific method"; comparison rows A15, A12 and B19).

Every gene gets a **predicted product name** (:class:`~.naming.PredictedProduct`): the first rung of a ladder that yields a name that
passes the cleaning rules. The name becomes the gene's ``product`` only where the input product is uninformative (T475, ``naming``);
no role, class, level, flag or conflict ever reads a name. The module is pure: it reads the rows of ONE protein, the classes and EC
votes reconciliation decided, and four package tables (``resources/naming/``); it runs no tool, reads no network and writes nothing.

The rungs (``source`` is ``funsuite:<rung id>``):

* ``N0_starship_component`` (T628, board decision 72, D4 to D6): a gene that carries a Starship component row (a starfish YR call, or a gene of one of starfish's other five families) names itself by its
  family, in the pattern the user decided (``starship_component_names.yaml``): ``Starship captain <captain family> (tyrosine recombinase)``, ``Starship FRE (ferric reductase)``. A Pfam-only captain-family
  gene is no captain call and takes no N0 name. The name never carries the gene's state (the gene's summary says it).
* ``N0b_characterized_gene`` (T782, the user's decision of 2026-11-11): a gene that is the SAME PROTEIN as a characterized gene of the SAME SPECIES (a Swiss-Prot Fungi hit at an identity of at least
  ``characterized_min_identity``, both coverages of at least ``characterized_min_coverage`` and a taxon relation of R0 to R2, or a FunBGCs gene an S1 curated match pairs with it) takes the source's
  protein name verbatim, symbol included, only the reference genome's locus tag removed (:mod:`.characterized_gene`). It is the gene's identity, not a function inferred from homology, so it sits directly
  below N0 and above every other rung; it is still below an informative input product (T475). Swiss-Prot Fungi is taken before FunBGCs.
* ``N1_enzyme_name``: one accepted complete consensus EC (P17) gives ENZYME's accepted name as written (``EcVote.enzyme_name``, from
  the pinned release through :mod:`ec_nomenclature`: never typed), two give ``bifunctional <name 1>/<name 2>``, more give no N1 name.
  A name that carries a compound's name (MIBiG's trivial names) is refused, and a gene of a scaffold-forming class takes an N1 name only
  when the characterised-reference family supports the complete EC at four fields (those classes have serial ECs named after one
  product: 2.3.1.161 lovastatin nonaketide synthase).
* ``N1b_syntenic_curated_name`` (T605, board decision 68): the gene is paired, inside an S1 or S2 curated cluster match, with a gene of the curated reference
  entry (a ``syntenic_ortholog`` pair: :mod:`.syntenic_ortholog`) and a curated source names that gene: the protein name MIBiG or FunBGCs records, cleaned like
  any name. It sits below an informative input product (T475: the input wins) and below N1 (ENZYME's name wins where the EC consensus holds), above everything
  else: it is positional orthology in a reliable locus, not a best hit. A gene with no pair is never named by it.
* ``N2_core_architecture_name``: a scaffold class and the antiSMASH domains the harvest already called give a reviewed name.
* ``N3_reference_name``: a confirmed E1 Swiss-Prot Fungi reference that shows an activity (T468: ``experimental_activity``; the level E1
  alone does not name a protein) at the identity its taxon relation allows, its name cleaned. A name
  specific to one pathway transfers only from the gene's own record.
* ``N4_family_name``: the family that gave the gene's class names it (a TCDB family, a transcription factor's DNA-binding domain, a
  CAZy family, a MEROPS family), else the class's ``product_name``. A class that says ``product_name_last`` (the classes of repeats, folds and families the class map
  names without a role, and the ones whose name would be less specific than the InterPro name) is read after the last rung instead, so it names only a gene nothing else names.
* ``N5_ko_definition``: the definition of a KEGG ortholog that KofamScan assigns and eggNOG-mapper gives too.
* ``N6_interpro_name``: an InterPro Family entry that covers the protein, else the Domain and Repeat entries of the longest coverage (T778: a Domain entry keeps
  InterPro's curated name, an inverted name is put in order, a Repeat entry gives "<repeat> repeat-containing protein", one Domain and one Repeat entry give "<a> and
  <b>-containing protein"), else (T780, the user's decision of 2026-11-11, option B) a Family entry that covers LESS than ``product_family_min_coverage`` of the
  protein names it as the part it matches, "<name> domain-containing protein": "family protein" claims the whole protein, so the floor stays for that claim alone.
* ``N6a_signed_member_name`` (T778): a CDD or PANTHER signature InterPro has not integrated, named by the PI's signed table (:mod:`.signature_names`).
* ``N6b_superfamily_name`` (T778): an InterPro homologous-superfamily entry, named by the PI's signed table.
* ``N6c_signature_identifier`` (T778): an InterPro entry the rung N6 refused for its name (a family named after a toxin, a cluster or an organism; a cluster protein's
  domain) takes the identifier forms of the Guidelines (2.D, 2.E): the locus tag the entry names or the identifier of its Pfam (or other HMM) signature, qualified as a
  "family protein" or a "domain-containing protein" (an entry that covers under the floor takes the "domain-containing protein" form and never a locus tag, which only
  the "family" qualifier may carry).
* ``N6d_structure_label_name`` (T287 split (b), the user's decision of 2026-11-12), the bottom rung, below every sequence rung: the label of the gene's structural neighbour (the opt-in ``structure_search``
  annotator's ``structure_hit`` rows) names it, "<name> domain-containing protein" from a family unit (the InterPro entry's name before the Pfam family's) or "<name> superfamily protein" from a superfamily
  unit alone (the InterPro homologous-superfamily entry's name before the Pfam clan's); a CATH or SUPERFAMILY unit names nothing (:func:`_structure_label_name`).
* N7 is no name: the gene's product is ``hypothetical protein`` (``product_source`` ``none``, decided by :mod:`.naming`). A gene whose rows hold a protein signature
  that names it is never N7 (:func:`signature_audit` counts the genes that are, with the rule that refused each).

The cleaning rules (``name_rules.yaml``) apply the International Protein Nomenclature Guidelines (EMBL-EBI, NCBI, PIR, SIB; INSDC
recommends them since 2018): American spelling, no diacritics, lower case except acronyms, no gene symbols, locus tags, organism
names, EC numbers or database identifiers, no location suffix, no hedging word (the confidence is the gene's ``level`` and the name's
``source``), a hard QC (no colon, balanced brackets, not a bare symbol, not "Uncharacterized X"). Every table name is held to the same QC
by ``tests/test_product_names.py``. All four tables are ``curation_status: auto`` until the principal investigator reviews them.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cache
from importlib import resources
from typing import Any

from ..consolidation.models import heuristic_method
from . import signature_names as sig
from .characterized_gene import EMPTY, Characterization, characterize
from .naming import PredictedProduct

NAME_RULES_FILE = "naming/name_rules.yaml"
ARCHITECTURE_FILE = "naming/core_architecture_names.yaml"
TEMPLATES_FILE = "naming/family_name_templates.yaml"
COMPOUND_STEMS_FILE = "naming/mibig_compound_stems.yaml"
STARSHIP_NAMES_FILE = "naming/starship_component_names.yaml"
SUPERFAMILY_FILE = sig.SUPERFAMILY_FILE
MEMBER_FILE = sig.MEMBER_FILE
#: ``method`` of the ladder (the policy P18) and of each table.
PRODUCT_NAME_METHOD = heuristic_method("product-name")
CLEANING_METHOD = heuristic_method("product-name-cleaning")
ARCHITECTURE_METHOD = heuristic_method("core-architecture-name")
TEMPLATE_METHOD = heuristic_method("family-name-template")
#: What a ``DE`` line of ENZYME begins with when the entry is a draft ("TEMPLATE: aldehyde dehydrogenase (FAD-independent)", the release of 04-Nov-2026): not a name.
ENZYME_DRAFT_MARKER = "TEMPLATE:"
COMPOUND_STEMS_METHOD = heuristic_method("compound-stems")
STARSHIP_NAMES_METHOD = heuristic_method("starship-component-name")
#: ``method`` of the signature rungs (T778): the entry rewrite and the analysis of a gene's InterPro, CDD and PANTHER rows.
SIGNATURE_NAME_METHOD = heuristic_method("signature-name")
#: The member databases the signed table of rung N6a covers (InterPro integrates every other signature into an entry or the PI gives it no name).
MEMBER_DATABASES = ("CDD", "PANTHER")

N0, N0B, N1, N1B, N2, N3, N4, N5, N6, N6A, N6B, N6C, N6D = (
    "N0_starship_component",
    "N0b_characterized_gene",
    "N1_enzyme_name",
    "N1b_syntenic_curated_name",
    "N2_core_architecture_name",
    "N3_reference_name",
    "N4_family_name",
    "N5_ko_definition",
    "N6_interpro_name",
    "N6a_signed_member_name",
    "N6b_superfamily_name",
    "N6c_signature_identifier",
    "N6d_structure_label_name",
)
RUNGS = (N0, N0B, N1, N1B, N2, N3, N4, N5, N6, N6A, N6B, N6C, N6D)
_LEVELS = ("E1", "E2", "E3", "E4", "E5")
SWISSPROT_DATABASE = "swissprot_fungi"


class ProductNameError(ValueError):
    """A naming table or the policy P18 breaks its own rules (a programming error of the card that edited it)."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ProductNameError(message)


def _resource_text(path: str) -> str:
    node = resources.files("funsuite_bgc_np").joinpath("resources")
    for part in path.split("/"):
        node = node.joinpath(part)
    return node.read_text(encoding="utf-8")


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _load_yaml(text: str, where: str) -> Mapping[str, Any]:
    import yaml  # PyYAML is a base dependency; imported here so importing the module reads nothing

    document = yaml.safe_load(text)
    _require(isinstance(document, Mapping), f"{where}: the file is not a mapping")
    _require(bool(document.get("version")), f"{where}: no version")
    return document


def _squeeze(text: str) -> str:
    return " ".join(text.split())


def _rank(level: str) -> int:
    return _LEVELS.index(level)


def _word_parts(text: str) -> list[str]:
    """The words of a name and the parts of each hyphenated or underscored word ("biosynthesis-associated" gives both)."""
    out: list[str] = []
    for word in _words(text):
        out.append(word)
        out.extend(part for part in re.split(r"[-_]", word) if part and part != word)
    return out


def _words(text: str) -> list[str]:
    """The lower-case words of a name (letters, digits and underscores; a hyphen inside a word keeps it one word)."""
    return re.findall(r"[a-z0-9_]+(?:-[a-z0-9_]+)*", text.lower())


# --------------------------------------------------------------------------- the cleaning rules (name_rules.yaml)


@dataclass(frozen=True)
class Cleaned:
    """What :meth:`NameRules.clean` found: the cleaned ``name`` or ``None`` with the ``refusal`` (a short code) and the ``changes``
    it made (codes, in order), for the evidence and the tests."""

    name: str | None
    changes: tuple[str, ...] = ()
    refusal: str | None = None


@dataclass(frozen=True)
class EntryRule:
    """One rule of ``name_rules.yaml`` ``interpro_entries.rules``: how the name of an InterPro entry becomes the stem of a name (T778)."""

    id: str
    pattern: re.Pattern[str]
    replace: str
    types: frozenset[str] | None
    examples: tuple[str, ...]


@dataclass(frozen=True)
class NameRules:
    """``name_rules.yaml`` parsed and compiled."""

    version: str
    curation_status: str
    sha256: str
    greek: Mapping[str, str]
    latin_fold: Mapping[str, str]
    location: tuple[re.Pattern[str], ...]
    organism_min_word_length: int
    identifier_patterns: tuple[tuple[str, re.Pattern[str]], ...]
    trailing_symbol_patterns: tuple[tuple[str, re.Pattern[str]], ...]
    symbol_exceptions: frozenset[str]
    symbol_token_patterns: tuple[re.Pattern[str], ...]
    symbol_token_exceptions: tuple[re.Pattern[str], ...]
    forbid_comma_outside_digits: bool
    protein_symbol: re.Pattern[str]
    refuse_patterns: tuple[tuple[str, re.Pattern[str]], ...]
    hedge: re.Pattern[str]
    homolog: re.Pattern[str]
    spelling: Mapping[str, str]
    rewrites: tuple[tuple[str, re.Pattern[str], str], ...]
    lower_min_piece: int
    lower_words: frozenset[str]
    keep_capital: frozenset[str]
    forbidden_characters: tuple[str, ...]
    balanced_pairs: tuple[tuple[str, str], ...]
    max_length: int
    forbidden_first_words: frozenset[str]
    forbidden_names: frozenset[str]
    forbidden_last_words: frozenset[str]
    forbidden_phrases: tuple[str, ...]
    forbidden_words: frozenset[str]
    pathway_phrases: tuple[str, ...]
    family_words: frozenset[str]
    family_substrings: tuple[str, ...]
    entry_rules: tuple[EntryRule, ...] = ()
    entry_complete_suffixes: tuple[str, ...] = ()

    # ---- the steps
    def fold(self, text: str) -> str:
        """Greek letters in full, diacritics removed (the Guidelines 2.A and 2.E)."""
        for letter, word in self.greek.items():
            text = text.replace(letter, word)
        for letter, replacement in self.latin_fold.items():
            text = text.replace(letter, replacement)
        decomposed = unicodedata.normalize("NFKD", text)
        return unicodedata.normalize("NFC", "".join(ch for ch in decomposed if not unicodedata.combining(ch)))

    def clean(
        self,
        text: str | None,
        *,
        symbols: Iterable[str] = (),
        organism: str | None = None,
        enzyme: bool = False,
        partial: bool = False,
    ) -> Cleaned:
        """``text`` as a protein name, or the code that refuses it. ``symbols`` are the gene symbols of the reference (removed where
        they stand as a word), ``organism`` the reference's organism (its genus and species words are removed). ``enzyme`` allows a
        colon (an enzyme name such as ``phospholipid:diacylglycerol acyltransferase``) and skips the identifier removal. ``partial``
        cleans the stem of a name that is not yet complete (an InterPro entry's name before "domain-containing protein" is added): the
        checks that need a whole name are left to the caller's last :meth:`qc`."""
        if text is None or not text.strip():
            return Cleaned(None, refusal="empty")
        changes: list[str] = []
        name = _squeeze(self.fold(text))
        if name != _squeeze(text):
            changes.append("fold")
        if any(ord(ch) > 127 for ch in name):
            return Cleaned(None, tuple(changes), "non_ascii")
        # identifiers the Guidelines list as to be avoided: refused, never half removed
        for token in name.split():
            core = token.strip(",;()[]")
            for refusal, pattern in self.refuse_patterns:
                if core and pattern.fullmatch(core):
                    return Cleaned(None, tuple(changes), refusal)
        # location suffixes
        before = name
        previous = None
        while previous != name:
            previous = name
            for pattern in self.location:
                name = pattern.sub("", name)
        name = _squeeze(name)
        if name != before:
            changes.append("location")
        # the organism and the gene symbols
        removable = {s.casefold() for s in symbols if s and s.strip()}
        organism_words = (
            {w.casefold() for w in re.findall(r"[A-Za-z]+", organism or "") if len(w) >= self.organism_min_word_length}
            if organism
            else set()
        )
        kept: list[str] = []
        for token in name.split():
            core = token.strip(",;()[]")
            folded = core.casefold()
            if not core:
                kept.append(token)
                continue
            if folded in organism_words and not enzyme:
                changes.append("organism")
                continue
            if not enzyme and (folded in removable or any(p.fullmatch(core) for _, p in self.identifier_patterns)):
                changes.append("identifier")
                continue
            kept.append(token)
        name = _squeeze(" ".join(kept))
        if not enzyme:
            words_ = name.split()
            last = words_[-1].strip(",;()[]") if words_ else ""
            parts = last.split("/")  # "DDX19/DBP5": a symbol when every part is one
            if (
                len(words_) >= 2
                and last not in self.symbol_exceptions
                and all(any(pattern.fullmatch(part) for _, pattern in self.trailing_symbol_patterns) for part in parts)
                and not any(part in self.symbol_exceptions for part in parts)
            ):
                changes.append("trailing_symbol")
                name = _squeeze(" ".join(words_[:-1])).rstrip(" ,;")
        # hedge words and homolog words
        stripped = self.hedge.sub(" ", name)
        stripped = self.homolog.sub(" ", stripped)
        if _squeeze(stripped) != name:
            changes.append("hedge_or_homolog")
        name = _squeeze(stripped)
        # American spelling
        for british, american in self.spelling.items():
            replaced = re.sub(rf"\b{re.escape(british)}\b", american, name, flags=re.IGNORECASE)
            if replaced != name:
                changes.append("spelling")
                name = replaced
        # rewrites
        for rewrite_id, pattern, replacement in self.rewrites:
            replaced = pattern.sub(replacement, name)
            if replaced != name:
                changes.append(rewrite_id)
                name = _squeeze(replaced)
        name = name.strip(" ,;.-")
        # dangling punctuation left by a removal: a comma, a bracket pair with nothing in it
        name = _squeeze(re.sub(r"\(\s*\)|\[\s*\]", "", name))
        name = re.sub(r"\s+,", ",", name).strip(" ,;.-")
        name = self._lower_pieces(name)
        refusal = self.qc(name, enzyme=enzyme, partial=partial)
        return Cleaned(None if refusal else name, tuple(dict.fromkeys(changes)), refusal)

    def _lower_pieces(self, name: str) -> str:
        """Lower every piece of the name that is one capital and at least ``lower_min_piece - 1`` lower-case letters (the Guidelines
        2.E: lower case except acronyms and proper nouns); a piece with another capital or a digit, a short piece and a piece of
        ``keep_capital`` stay."""

        def lower(found: re.Match[str]) -> str:
            piece = found.group(0)
            if re.fullmatch(r"[A-Z][a-z]+", piece) and piece not in self.keep_capital and (len(piece) >= self.lower_min_piece or piece in self.lower_words):
                return piece[0].lower() + piece[1:]
            return piece

        return re.sub(r"[A-Za-z0-9']+", lower, name)

    def symbol_reason(self, name: str) -> str | None:
        """The token of ``name`` that stamps it as named after one founding member or organism (Hri1, AsaB), else ``None``."""
        for token in re.split(r"[\s/(),\-]+", name):
            if token and any(pattern.fullmatch(token) for pattern in self.symbol_token_patterns):
                if any(exception.fullmatch(token) for exception in self.symbol_token_exceptions):
                    continue
                return token
        return None

    def qc(self, name: str, *, enzyme: bool = False, partial: bool = False) -> str | None:
        """The code of the first hard block a name meets (``None``: it passes). A name from a table of the package is held to it
        too (``tests/test_product_names.py``)."""
        if not name or not name.strip():
            return "empty"
        if any(ord(ch) > 127 for ch in name):
            return "non_ascii"
        if len(name) > self.max_length:
            return "too_long"
        for ch in self.forbidden_characters:
            if ch in name and not (enzyme and ch in (":", ";")):
                return "forbidden_character"
        if self.forbid_comma_outside_digits and re.search(r"(?<![0-9]),|,(?![0-9])", name):
            return "comma"
        if self.protein_symbol.match(name):
            return "protein_symbol"
        for opening, closing in self.balanced_pairs:
            if name.count(opening) != name.count(closing):
                return "unbalanced_brackets"
        words = _words(name)
        if not words:
            return "empty"
        lowered = name.lower()
        if not partial:
            if len(words) == 1 and len(name) <= 6 and (any(ch.isdigit() for ch in name) or any(ch.isupper() for ch in name)):
                return "bare_symbol"
            if len(words) == 1 and words[0] in self.forbidden_names:
                return "generic_word"
            if words[-1] in self.forbidden_last_words:
                return "dangling_last_word"
        if words[0] in self.forbidden_first_words:
            return "forbidden_first_word"
        if lowered.count("domain-containing") > 1 or lowered.count("family protein") > 1:
            return "duplicate_suffix"
        for phrase in self.forbidden_phrases:
            if re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", lowered):
                return "forbidden_phrase"
        if any(word in self.forbidden_words for word in words):
            return "forbidden_word"
        return None

    # ---- the pathway test (rungs N1, N3, N5, N6)
    def pathway_reason(self, name: str, stems: frozenset[str]) -> str | None:
        """Why a name is specific to one pathway (a biosynthesis protein, a cluster protein, a compound's name), else ``None``."""
        lowered = name.lower()
        for phrase in self.pathway_phrases:
            if phrase in lowered:
                return f"the phrase {phrase!r}"
        for word in _word_parts(name):
            if word in stems:
                return f"the compound name {word!r}"
        return None

    def family_reason(self, name: str, stems: frozenset[str]) -> str | None:
        """Why an InterPro family's name is tied to a toxin, a cluster or an organism (so the domain name is used instead)."""
        reason = self.pathway_reason(name, stems)
        if reason:
            return reason
        symbol = self.symbol_reason(name)
        if symbol:
            return f"the founding-member name {symbol!r}"
        for word in _word_parts(name):
            if word in self.family_words or any(part in word for part in self.family_substrings):
                return f"the word {word!r}"
        return None

    # ---- the name of an InterPro entry (rungs N6, N6a, N6b, N6c)
    def entry_rewrite(self, name: str, kind: str | None = None) -> tuple[str, tuple[str, ...]]:
        """``name`` (an InterPro entry's name) after the rules of ``interpro_entries`` that apply to its type ``kind``, in order, and the ids of the rules that changed it."""
        applied: list[str] = []
        for rule in self.entry_rules:
            if rule.types is not None and kind not in rule.types:
                continue
            changed = rule.pattern.sub(rule.replace, name)
            if changed != name:
                applied.append(rule.id)
                name = _squeeze(changed)
        return name, tuple(applied)

    def entry_stem(self, name: str, kind: str | None = None) -> Cleaned:
        """The stem of a name made from an InterPro entry's name: the entry rules, then the cleaning rules on a name that is not yet complete. ``Cleaned.refusal`` says why there is none."""
        text, applied = self.entry_rewrite(name, kind)
        cleaned = self.clean(text, partial=True)
        return Cleaned(cleaned.name, (*applied, *cleaned.changes), cleaned.refusal)


def _compile(patterns: Iterable[Mapping[str, Any]], where: str) -> tuple[tuple[str, re.Pattern[str]], ...]:
    out: list[tuple[str, re.Pattern[str]]] = []
    seen: set[str] = set()
    for entry in patterns:
        _require(isinstance(entry, Mapping) and entry.get("id") and entry.get("pattern"), f"{where}: an entry has an id and a pattern")
        _require(entry["id"] not in seen, f"{where}: {entry['id']} is listed once")
        seen.add(entry["id"])
        try:
            out.append((str(entry["id"]), re.compile(str(entry["pattern"]))))
        except re.error as exc:
            raise ProductNameError(f"{where}: {entry['id']}: {exc}") from exc
    return tuple(out)


def _word_pattern(words: Iterable[str]) -> re.Pattern[str]:
    ordered = sorted({w for w in words}, key=lambda w: (-len(w), w))
    _require(bool(ordered), "a word list is empty")
    return re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(w) for w in ordered) + r")(?![A-Za-z0-9])", re.IGNORECASE)


def parse_name_rules(text: str) -> NameRules:
    document = _load_yaml(text, NAME_RULES_FILE)
    _require(document.get("method") == CLEANING_METHOD, f"{NAME_RULES_FILE}: method must be {CLEANING_METHOD}")
    qc = document.get("qc")
    _require(isinstance(qc, Mapping), f"{NAME_RULES_FILE}: no qc section")
    for key in (
        "forbidden_characters",
        "balanced_pairs",
        "forbidden_first_words",
        "forbidden_names",
        "forbidden_last_words",
        "forbidden_phrases",
        "forbidden_words",
        "pathway_phrases",
        "family_words",
        "family_substrings",
    ):
        _require(isinstance(qc.get(key), list) and bool(qc[key]), f"{NAME_RULES_FILE}: qc.{key} is a non-empty list")
    _require(isinstance(qc.get("max_length"), int) and qc["max_length"] > 0, f"{NAME_RULES_FILE}: qc.max_length")
    location = [
        re.compile(rf"(?:\s*,\s*|\s*[(\[]\s*){re.escape(str(word))}\s*[)\]]?\s*$", re.IGNORECASE) for word in document["location_suffixes"]
    ]
    rewrites: list[tuple[str, re.Pattern[str], str]] = []
    for entry in document.get("rewrites") or ():
        _require(entry.get("id") and entry.get("pattern") is not None and "replace" in entry, f"{NAME_RULES_FILE}: a rewrite has id, pattern, replace")
        try:
            rewrites.append((str(entry["id"]), re.compile(str(entry["pattern"]), re.IGNORECASE), str(entry["replace"])))
        except re.error as exc:
            raise ProductNameError(f"{NAME_RULES_FILE}: rewrite {entry['id']}: {exc}") from exc
    for key in ("greek", "latin_fold", "american_spelling"):
        _require(isinstance(document.get(key), Mapping) and bool(document[key]), f"{NAME_RULES_FILE}: {key} is a table")
    entries = document.get("interpro_entries")
    _require(isinstance(entries, Mapping), f"{NAME_RULES_FILE}: no interpro_entries section")
    entry_rules: list[EntryRule] = []
    for entry in entries.get("rules") or ():
        _require(isinstance(entry, Mapping) and entry.get("id") and entry.get("pattern") is not None and "replace" in entry, f"{NAME_RULES_FILE}: an interpro_entries rule has id, pattern, replace")
        _require(
            isinstance(entry.get("examples"), list) and bool(entry["examples"]) and all(isinstance(e, str) for e in entry["examples"]),
            f"{NAME_RULES_FILE}: interpro_entries rule {entry['id']} lists the real entries it was written for (examples)",
        )
        types = entry.get("types")
        _require(types is None or (isinstance(types, list) and all(isinstance(x, str) for x in types)), f"{NAME_RULES_FILE}: interpro_entries rule {entry['id']}: types is a list")
        try:
            entry_rules.append(EntryRule(str(entry["id"]), re.compile(str(entry["pattern"]), re.IGNORECASE), str(entry["replace"]), None if types is None else frozenset(types), tuple(entry["examples"])))
        except re.error as exc:
            raise ProductNameError(f"{NAME_RULES_FILE}: interpro_entries rule {entry['id']}: {exc}") from exc
    _require(len({r.id for r in entry_rules}) == len(entry_rules), f"{NAME_RULES_FILE}: an interpro_entries rule id is listed once")
    suffixes = entries.get("complete_suffixes")
    _require(isinstance(suffixes, list) and bool(suffixes) and all(isinstance(s, str) and s for s in suffixes), f"{NAME_RULES_FILE}: interpro_entries.complete_suffixes is a non-empty list")
    return NameRules(
        version=str(document["version"]),
        curation_status=str(document.get("curation_status") or "unrecorded"),
        sha256=_sha256(text),
        greek={str(k): str(v) for k, v in document["greek"].items()},
        latin_fold={str(k): str(v) for k, v in document["latin_fold"].items()},
        location=tuple(location),
        organism_min_word_length=int(document["organism_min_word_length"]),
        identifier_patterns=_compile(document["identifier_patterns"], NAME_RULES_FILE),
        trailing_symbol_patterns=_compile(document["trailing_symbol_patterns"], NAME_RULES_FILE),
        symbol_exceptions=frozenset(str(w) for w in document["symbol_exceptions"]),
        symbol_token_patterns=tuple(re.compile(str(p)) for p in document["symbol_token_patterns"]),
        symbol_token_exceptions=tuple(re.compile(str(p)) for p in document["symbol_token_exceptions"]),
        forbid_comma_outside_digits=bool(qc["forbid_comma_outside_digits"]),
        protein_symbol=re.compile(str(qc["protein_symbol"]), re.IGNORECASE),
        refuse_patterns=_compile(document["refuse_patterns"], NAME_RULES_FILE),
        hedge=_word_pattern(document["hedge_words"]),
        homolog=_word_pattern(document["homolog_words"]),
        spelling={str(k): str(v) for k, v in document["american_spelling"].items()},
        rewrites=tuple(rewrites),
        lower_min_piece=int(document["lower_piece_min_length"]),
        lower_words=frozenset(str(w) for w in document["lower_words"]),
        keep_capital=frozenset(str(w) for w in document["keep_capital"]),
        forbidden_characters=tuple(str(c) for c in qc["forbidden_characters"]),
        balanced_pairs=tuple((str(a), str(b)) for a, b in qc["balanced_pairs"]),
        max_length=int(qc["max_length"]),
        forbidden_first_words=frozenset(str(w).lower() for w in qc["forbidden_first_words"]),
        forbidden_names=frozenset(str(w).lower() for w in qc["forbidden_names"]),
        forbidden_last_words=frozenset(str(w).lower() for w in qc["forbidden_last_words"]),
        forbidden_phrases=tuple(str(p).lower() for p in qc["forbidden_phrases"]),
        forbidden_words=frozenset(str(w).lower() for w in qc["forbidden_words"]),
        pathway_phrases=tuple(str(p).lower() for p in qc["pathway_phrases"]),
        family_words=frozenset(str(w).lower() for w in qc["family_words"]),
        family_substrings=tuple(str(w).lower() for w in qc["family_substrings"]),
        entry_rules=tuple(entry_rules),
        entry_complete_suffixes=tuple(str(s) for s in suffixes),
    )


# --------------------------------------------------------------------------- N2: core architecture names


@dataclass(frozen=True)
class ArchitectureRule:
    id: str
    name: str
    classes_all: tuple[str, ...] = ()
    classes_none: tuple[str, ...] = ()
    domains_all: tuple[str, ...] = ()
    domains_any: tuple[str, ...] = ()
    domains_none: tuple[str, ...] = ()

    def matches(self, classes: frozenset[str], domains: frozenset[str]) -> bool:
        return (
            all(c in classes for c in self.classes_all)
            and not any(c in classes for c in self.classes_none)
            and all(d in domains for d in self.domains_all)
            and (not self.domains_any or any(d in domains for d in self.domains_any))
            and not any(d in domains for d in self.domains_none)
        )


@dataclass(frozen=True)
class ArchitectureTable:
    version: str
    curation_status: str
    sha256: str
    domain_feature_type: str
    rules: tuple[ArchitectureRule, ...]

    def names(self) -> list[str]:
        return [rule.name for rule in self.rules]

    def first_match(self, classes: frozenset[str], domains: frozenset[str]) -> ArchitectureRule | None:
        return next((rule for rule in self.rules if rule.matches(classes, domains)), None)


def parse_architecture(text: str) -> ArchitectureTable:
    document = _load_yaml(text, ARCHITECTURE_FILE)
    _require(document.get("method") == ARCHITECTURE_METHOD, f"{ARCHITECTURE_FILE}: method must be {ARCHITECTURE_METHOD}")
    rules: list[ArchitectureRule] = []
    for entry in document.get("rules") or ():
        _require(isinstance(entry, Mapping) and entry.get("id") and entry.get("name"), f"{ARCHITECTURE_FILE}: a rule has an id and a name")
        listed = {key: tuple(str(v) for v in entry.get(key) or ()) for key in ("classes_all", "classes_none", "domains_all", "domains_any", "domains_none")}
        _require(bool(listed["classes_all"]), f"{ARCHITECTURE_FILE}: rule {entry['id']} names a class (classes_all)")
        rules.append(ArchitectureRule(str(entry["id"]), str(entry["name"]), **listed))
    _require(bool(rules), f"{ARCHITECTURE_FILE}: no rule")
    _require(len({r.id for r in rules}) == len(rules), f"{ARCHITECTURE_FILE}: a rule id is listed once")
    return ArchitectureTable(
        version=str(document["version"]),
        curation_status=str(document.get("curation_status") or "unrecorded"),
        sha256=_sha256(text),
        domain_feature_type=str(document["domain_feature_type"]),
        rules=tuple(rules),
    )


# --------------------------------------------------------------------------- N4: family templates


@dataclass(frozen=True)
class FamilyTemplates:
    version: str
    curation_status: str
    sha256: str
    tcdb: Mapping[str, str]
    tf_dbd: Mapping[str, str]
    cazy_classes: tuple[str, ...]
    cazy_prefixes: Mapping[str, str]
    cazy_binding: Mapping[str, str]
    merops_class: str
    merops_peptidase: str
    merops_inhibitor: str

    def names(self) -> list[str]:
        """Every name the templates can produce (the number slot filled with ``1``), for the QC test."""
        out = [*self.tcdb.values(), *self.tf_dbd.values()]
        out += [t.format(n=1) for t in (*self.cazy_prefixes.values(), *self.cazy_binding.values())]
        out += [self.merops_peptidase.format(family="S8"), self.merops_inhibitor.format(family="I9")]
        return out


def parse_templates(text: str) -> FamilyTemplates:
    document = _load_yaml(text, TEMPLATES_FILE)
    _require(document.get("method") == TEMPLATE_METHOD, f"{TEMPLATES_FILE}: method must be {TEMPLATE_METHOD}")
    tcdb = (document.get("tcdb") or {}).get("families")
    tf = (document.get("tf") or {}).get("dbd")
    cazy = document.get("cazy") or {}
    merops = document.get("merops") or {}
    _require(isinstance(tcdb, Mapping) and bool(tcdb), f"{TEMPLATES_FILE}: tcdb.families is a table")
    _require(isinstance(tf, Mapping) and bool(tf), f"{TEMPLATES_FILE}: tf.dbd is a table")
    _require(all(re.fullmatch(r"[1-9]\.[A-Z]\.\d+", str(k)) for k in tcdb), f"{TEMPLATES_FILE}: a TCDB family is V.W.X (2.A.1)")
    _require(not any(str(k).startswith(("8.", "9.")) for k in tcdb), f"{TEMPLATES_FILE}: a family of TC class 8 or 9 gets no name")
    for table, label in ((cazy.get("prefixes"), "cazy.prefixes"), (cazy.get("binding_module"), "cazy.binding_module")):
        _require(isinstance(table, Mapping) and bool(table) and all("{n}" in str(v) for v in table.values()), f"{TEMPLATES_FILE}: {label} templates hold {{n}}")
    _require(isinstance(cazy.get("classes"), list) and bool(cazy["classes"]), f"{TEMPLATES_FILE}: cazy.classes")
    _require("{family}" in str(merops.get("peptidase")) and "{family}" in str(merops.get("inhibitor")), f"{TEMPLATES_FILE}: merops templates hold {{family}}")
    return FamilyTemplates(
        version=str(document["version"]),
        curation_status=str(document.get("curation_status") or "unrecorded"),
        sha256=_sha256(text),
        tcdb={str(k): str(v) for k, v in tcdb.items()},
        tf_dbd={str(k): str(v) for k, v in tf.items()},
        cazy_classes=tuple(str(c) for c in cazy["classes"]),
        cazy_prefixes={str(k): str(v) for k, v in cazy["prefixes"].items()},
        cazy_binding={str(k): str(v) for k, v in cazy["binding_module"].items()},
        merops_class=str(merops["class"]),
        merops_peptidase=str(merops["peptidase"]),
        merops_inhibitor=str(merops["inhibitor"]),
    )


# --------------------------------------------------------------------------- the compound stems


@dataclass(frozen=True)
class CompoundStems:
    version: str
    curation_status: str
    sha256: str
    database: str
    stems: frozenset[str]


def parse_compound_stems(text: str) -> CompoundStems:
    document = _load_yaml(text, COMPOUND_STEMS_FILE)
    _require(document.get("method") == COMPOUND_STEMS_METHOD, f"{COMPOUND_STEMS_FILE}: method must be {COMPOUND_STEMS_METHOD}")
    stems = document.get("stems")
    _require(isinstance(stems, Mapping) and bool(stems), f"{COMPOUND_STEMS_FILE}: stems is a table")
    _require(all(isinstance(k, str) and k == k.lower() and k.isalpha() for k in stems), f"{COMPOUND_STEMS_FILE}: a stem is lower-case letters")
    return CompoundStems(
        version=str(document["version"]),
        curation_status=str(document.get("curation_status") or "unrecorded"),
        sha256=_sha256(text),
        database=str((document.get("source") or {}).get("database") or "unrecorded"),
        stems=frozenset(stems),
    )


# --------------------------------------------------------------------------- the Starship component names


@dataclass(frozen=True)
class StarshipNames:
    """The names of ``starship_component_names.yaml`` (rung N0): the captain's two patterns and the five other families' label and function."""

    version: str
    curation_status: str
    sha256: str
    captain_template: str
    captain_template_no_family: str
    captain_function: str
    template: str
    families: Mapping[str, tuple[str, str]]  # family key -> (label, function)

    def captain_name(self, family: str | None) -> str:
        """``Starship captain <family> (tyrosine recombinase)``, or the no-family pattern for a captain with no family hit."""
        if family:
            return self.captain_template.format(family=family, function=self.captain_function)
        return self.captain_template_no_family.format(function=self.captain_function)

    def family_name(self, family: str) -> str | None:
        """``Starship <LABEL> (<function>)`` for one of the five other families, ``None`` for a family the table does not list."""
        found = self.families.get(family)
        return None if found is None else self.template.format(label=found[0], function=found[1])

    def names(self) -> list[str]:
        """Every name the table writes (the captain's two patterns with a sample family, and the five families')."""
        return [self.captain_name("family"), self.captain_name(None), *(self.family_name(key) or "" for key in self.families)]


def parse_starship_names(text: str) -> StarshipNames:
    document = _load_yaml(text, STARSHIP_NAMES_FILE)
    _require(document.get("method") == STARSHIP_NAMES_METHOD, f"{STARSHIP_NAMES_FILE}: method must be {STARSHIP_NAMES_METHOD}")
    captain = document.get("captain")
    _require(isinstance(captain, Mapping), f"{STARSHIP_NAMES_FILE}: captain is a table")
    for key in ("template", "template_no_family", "function"):
        _require(isinstance(captain.get(key), str) and bool(captain[key].strip()), f"{STARSHIP_NAMES_FILE}: captain.{key} is a non-empty string")
    _require("{family}" in captain["template"] and "{function}" in captain["template"], f"{STARSHIP_NAMES_FILE}: captain.template holds {{family}} and {{function}}")
    _require("{function}" in captain["template_no_family"] and "{family}" not in captain["template_no_family"], f"{STARSHIP_NAMES_FILE}: captain.template_no_family holds {{function}} alone")
    template = document.get("template")
    _require(isinstance(template, str) and "{label}" in template and "{function}" in template, f"{STARSHIP_NAMES_FILE}: template holds {{label}} and {{function}}")
    families = document.get("families")
    _require(isinstance(families, Mapping) and bool(families), f"{STARSHIP_NAMES_FILE}: families is a table")
    from ..consolidation.models import STARFISH_FAMILY_KEYS

    _require(set(families) == set(STARFISH_FAMILY_KEYS) - {"tyr"}, f"{STARSHIP_NAMES_FILE}: families are exactly starfish's five other families")
    table: dict[str, tuple[str, str]] = {}
    for key, entry in families.items():
        _require(isinstance(entry, Mapping) and isinstance(entry.get("label"), str) and isinstance(entry.get("function"), str), f"{STARSHIP_NAMES_FILE}: {key} has a label and a function")
        table[str(key)] = (entry["label"], entry["function"])
    return StarshipNames(
        version=str(document["version"]),
        curation_status=str(document.get("curation_status") or "unrecorded"),
        sha256=_sha256(text),
        captain_template=captain["template"],
        captain_template_no_family=captain["template_no_family"],
        captain_function=captain["function"],
        template=template,
        families=table,
    )


# --------------------------------------------------------------------------- the naming tables together


@dataclass(frozen=True)
class ProductNameRules:
    """The naming tables of ``resources/naming/`` (four ``curation_status: auto`` until the PI reviews them; the Starship component names are the user's decision of 2026-10-31)."""

    name_rules: NameRules
    architecture: ArchitectureTable
    templates: FamilyTemplates
    compounds: CompoundStems
    starship: StarshipNames
    superfamilies: sig.SignatureTable
    members: sig.SignatureTable

    def tables(self) -> list[tuple[str, str, str, str]]:
        """``(file, version, sha256, curation_status)`` of each table, in a fixed order."""
        return [
            (NAME_RULES_FILE, self.name_rules.version, self.name_rules.sha256, self.name_rules.curation_status),
            (ARCHITECTURE_FILE, self.architecture.version, self.architecture.sha256, self.architecture.curation_status),
            (TEMPLATES_FILE, self.templates.version, self.templates.sha256, self.templates.curation_status),
            (COMPOUND_STEMS_FILE, self.compounds.version, self.compounds.sha256, self.compounds.curation_status),
            (STARSHIP_NAMES_FILE, self.starship.version, self.starship.sha256, self.starship.curation_status),
            (SUPERFAMILY_FILE, self.superfamilies.version, self.superfamilies.sha256, self.superfamilies.curation_status),
            (MEMBER_FILE, self.members.version, self.members.sha256, self.members.curation_status),
        ]

    @property
    def sha256(self) -> str:
        return _sha256("\n".join(f"{name}:{digest}" for name, _version, digest, _status in self.tables()))

    def table_names(self, class_names: Iterable[str]) -> list[str]:
        """Every name the tables hold to the cleaning rules (the architecture names, the family templates and the classes' ``product_name``). The Starship component names are the user's
        decision (a capital letter and a parenthesis: D4 to D6) and are held to the hard QC alone (``StarshipNames.names``)."""
        return [*self.architecture.names(), *self.templates.names(), *class_names]

    def check_signatures(self, policy: ProductPolicy) -> None:
        """The ids P18's ``signatures`` section names exist in the cleaning rules (T778)."""
        known = {pattern_id for pattern_id, _pattern in self.name_rules.identifier_patterns}
        missing = sorted(set(policy.signatures.locus_tag_patterns) - known)
        _require(not missing, f"P18 signatures.locus_tag_patterns names identifier patterns {NAME_RULES_FILE} lacks: {', '.join(missing)}")

    def check_classes(self, class_ids: Iterable[str], scaffold_classes: Iterable[str]) -> None:
        """The class ids the tables and the policy name exist in the class map."""
        known = set(class_ids)
        named = {c for rule in self.architecture.rules for c in (*rule.classes_all, *rule.classes_none)}
        named |= set(self.templates.cazy_classes) | {self.templates.merops_class} | set(scaffold_classes)
        missing = sorted(named - known)
        _require(not missing, f"the naming tables name classes the class map lacks: {', '.join(missing)}")


def parse_rules(files: Mapping[str, str | bytes] | None = None) -> ProductNameRules:
    """The naming tables, the package's own unless ``files`` (by resource path) replaces some of them (tests)."""
    files = files or {}

    def text(path: str) -> str:
        value = files.get(path)
        if value is None:
            return _resource_text(path)
        return value.decode("utf-8") if isinstance(value, bytes) else value

    name_rules = parse_name_rules(text(NAME_RULES_FILE))
    try:
        superfamilies = sig.parse_superfamilies(text(SUPERFAMILY_FILE), name_rules.qc)
        members = sig.parse_members(text(MEMBER_FILE), MEMBER_DATABASES, name_rules.qc)
    except sig.SignatureTableError as exc:
        raise ProductNameError(str(exc)) from exc
    return ProductNameRules(
        name_rules=name_rules,
        architecture=parse_architecture(text(ARCHITECTURE_FILE)),
        templates=parse_templates(text(TEMPLATES_FILE)),
        compounds=parse_compound_stems(text(COMPOUND_STEMS_FILE)),
        starship=parse_starship_names(text(STARSHIP_NAMES_FILE)),
        superfamilies=superfamilies,
        members=members,
    )


@cache
def load_rules() -> ProductNameRules:
    """The package's naming tables, read and checked once."""
    return parse_rules()


# --------------------------------------------------------------------------- the policy P18


@dataclass(frozen=True)
class InferenceRule:
    annotator: str
    feature_type: str
    template: str
    member: str | None = None
    db_name: str | None = None
    feature_id_prefix: str | None = None
    #: A qualifier the row must NOT carry for the template to apply (T778: a CDD or PANTHER row with no ``interpro`` accession is cited by its own).
    without_qualifier: str | None = None

    def matches(self, row: Any) -> bool:
        if row.annotator != self.annotator or row.feature_type != self.feature_type:
            return False
        if self.without_qualifier is not None and row.qualifiers.get(self.without_qualifier):
            return False
        if self.feature_id_prefix is not None and not row.feature_id.startswith(self.feature_id_prefix):
            return False
        if self.member is not None and str(row.qualifiers.get("member") or "") != self.member:
            return False
        return self.db_name is None or row.db_name == self.db_name


_PLACEHOLDER = re.compile(r"\{(feature_id|q\.[a-z_]+)\}")
_SIMILAR_TO_AA = "similar to AA sequence"


@dataclass(frozen=True)
class SignaturePolicy:
    """The ``signatures`` section of P18 (T778): what the identifier rung N6c may use."""

    #: InterPro entry types that rung N6c names by an identifier when rung N6 refused the entry's name.
    identifier_entry_types: tuple[str, ...]
    #: The HMM-based member signatures whose identifier a name may carry (the Guidelines' 2.D), in order of preference.
    identifier_members: tuple[str, ...]
    #: The ids of ``name_rules.yaml`` ``identifier_patterns`` that find the locus tag a Family entry names, in order of preference.
    locus_tag_patterns: tuple[str, ...]


@dataclass(frozen=True)
class ProductPolicy:
    """The policies' ``P18`` block, checked."""

    method: str
    rule_version: str
    class_level: str
    scaffold_classes: tuple[str, ...]
    settings: Mapping[str, str]
    rungs: tuple[tuple[str, str], ...]
    inferences: tuple[InferenceRule, ...]
    ko_flagged: str
    n1_specific_ecs: str
    rule_text: str = ""
    signatures: SignaturePolicy = SignaturePolicy(("Family", "Domain", "Repeat"), ("Pfam",), ("orf_budding_yeast",))

    def setting(self, name: str, values: Mapping[str, Any]) -> Any:
        return values[self.settings[name]]


SETTINGS = (
    "ref_identity_by_relation",
    "ref_coverage",
    "own_record_identity",
    "own_record_coverage",
    "family_coverage",
    "enzyme_max_ecs",
    "max_inferences",
    "syntenic_min_pair_identity",
    "characterized_identity",
    "characterized_coverage",
    "characterized_relations",
)


def parse_policy(raw: Any, vocab: Any, defaults: Mapping[str, Any]) -> ProductPolicy:
    """The ``P18`` block of the policies against the vocabulary (each inference rule names an annotator that emits its feature type)
    and ``TOOL_DEFAULTS["bgc_annotate"]`` (each setting it names exists and is a sane value)."""
    _require(isinstance(raw, Mapping), "P18 is a table")
    _require(raw.get("method") == PRODUCT_NAME_METHOD, f"P18 method is {PRODUCT_NAME_METHOD}, not {raw.get('method')!r}")
    version = raw.get("rule_version")
    _require(isinstance(version, (int, str)) and not isinstance(version, bool) and bool(str(version)), "P18 states its rule_version")
    level = str(raw.get("class_level") or "")
    _require(level in _LEVELS, f"P18 class_level is a level, not {level!r}")
    scaffold = raw.get("scaffold_classes")
    _require(isinstance(scaffold, list) and bool(scaffold) and len(set(scaffold)) == len(scaffold), "P18 scaffold_classes lists classes once")
    settings = raw.get("settings")
    _require(isinstance(settings, Mapping) and set(settings) == set(SETTINGS), f"P18 settings are exactly {', '.join(SETTINGS)}")
    for key, name in settings.items():
        _require(isinstance(name, str) and name in defaults, f"P18 setting {key} names no entry of TOOL_DEFAULTS['bgc_annotate'] ({name!r})")
    table = defaults[settings["ref_identity_by_relation"]]
    _require(
        isinstance(table, Mapping) and bool(table) and all(isinstance(v, (int, float)) and 0 < v <= 1 for v in table.values()),
        "P18: the identity-by-relation table maps a relation to an identity above 0 and at most 1",
    )
    for key in ("ref_coverage", "own_record_identity", "own_record_coverage", "family_coverage"):
        value = defaults[settings[key]]
        _require(isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < value <= 1, f"P18: {key} is above 0 and at most 1")
    for key in ("characterized_identity", "characterized_coverage"):
        value = defaults[settings[key]]
        _require(isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < value <= 1, f"P18: {key} is above 0 and at most 1")
    relations = defaults[settings["characterized_relations"]]
    _require(
        isinstance(relations, (list, tuple)) and bool(relations) and all(r in ("R0", "R1", "R2") for r in relations),
        "P18: characterized_relations lists the relations of the same species, R0, R1 and R2 (a gene of another species is not the same protein of the same species)",
    )
    for key in ("enzyme_max_ecs", "max_inferences"):
        value = defaults[settings[key]]
        _require(isinstance(value, int) and not isinstance(value, bool) and value >= 1, f"P18: {key} is a whole number of at least 1")
    rungs = raw.get("rungs")
    _require(
        isinstance(rungs, list) and tuple(str(r.get("id")) for r in rungs) == RUNGS and all(r.get("label") for r in rungs),
        f"P18 lists the rungs {', '.join(RUNGS)} in this order, each with a label",
    )
    signatures = raw.get("signatures")
    _require(isinstance(signatures, Mapping), "P18 has a signatures section")
    for key in ("identifier_entry_types", "identifier_members", "locus_tag_patterns"):
        _require(isinstance(signatures.get(key), list) and bool(signatures[key]) and all(isinstance(v, str) for v in signatures[key]), f"P18 signatures.{key} is a non-empty list of names")
    _require(set(signatures["identifier_entry_types"]) <= {"Family", "Domain", "Repeat"}, "P18 signatures.identifier_entry_types lists InterPro Family, Domain or Repeat")
    ko_flagged = str(raw.get("ko_flagged") or "")
    _require(ko_flagged in ("refuse", "allow"), "P18 ko_flagged is 'refuse' or 'allow'")
    n1_specific = str(raw.get("n1_specific_ecs") or "")
    _require(n1_specific in ("refuse", "allow"), "P18 n1_specific_ecs is 'refuse' or 'allow'")
    rules: list[InferenceRule] = []
    for entry in raw.get("inferences") or ():
        annotator, feature_type = entry.get("annotator"), entry.get("feature_type")
        _require(annotator in vocab.annotators and feature_type in vocab.feature_types, f"P18 inference {annotator!r}/{feature_type!r} is no annotator and feature type")
        _require(
            any(emitter.annotator == annotator for emitter in vocab.feature_types[feature_type].emitters),
            f"P18 inference: {annotator} does not emit {feature_type}",
        )
        template = str(entry.get("template") or "")
        _require(bool(_PLACEHOLDER.search(template)) and not re.sub(_PLACEHOLDER, "", template).strip() == "", "P18 inference template holds a placeholder")
        rules.append(InferenceRule(str(annotator), str(feature_type), template, entry.get("member"), entry.get("db_name"), entry.get("feature_id_prefix"), entry.get("without_qualifier")))
    _require(bool(rules), "P18 lists its inference templates")
    return ProductPolicy(
        method=str(raw["method"]),
        rule_version=str(version),
        class_level=level,
        scaffold_classes=tuple(str(c) for c in scaffold),
        settings={str(k): str(v) for k, v in settings.items()},
        rungs=tuple((str(r["id"]), str(r["label"])) for r in rungs),
        inferences=tuple(rules),
        ko_flagged=ko_flagged,
        n1_specific_ecs=n1_specific,
        rule_text=str(raw.get("rule") or ""),
        signatures=SignaturePolicy(
            tuple(signatures["identifier_entry_types"]), tuple(signatures["identifier_members"]), tuple(signatures["locus_tag_patterns"])
        ),
    )


# --------------------------------------------------------------------------- the inputs and one gene's context


def render_inference(policy: ProductPolicy, row: Any) -> str | None:
    """The INSDC ``/inference`` value that cites ``row``, or ``None`` (no template matches, or a placeholder is empty)."""
    rule = next((r for r in policy.inferences if r.matches(row)), None)
    if rule is None:
        return None
    missing = False

    def fill(found: re.Match[str]) -> str:
        nonlocal missing
        key = found.group(1)
        value = row.feature_id if key == "feature_id" else row.qualifiers.get(key[2:])
        if value is None or isinstance(value, (list, dict)) or not str(value).strip():
            missing = True
            return ""
        return str(value).strip()

    text = _PLACEHOLDER.sub(fill, rule.template)
    if missing:
        return None
    # INSDC's own qualifier for evidence from the same species (T437: a reference hit flagged non_independent, relations R0-R2 of the taxon
    # relation; a same-strain donor is a same-species donor): "similar to AA sequence (same species):UniProtKB:P12345"
    if row.feature_type == "ref_hit" and row.qualifiers.get("non_independent") is True and text.startswith(_SIMILAR_TO_AA):
        text = _SIMILAR_TO_AA + " (same species)" + text[len(_SIMILAR_TO_AA) :]
    return text


@dataclass
class _Context:
    call: Any
    gene: Any
    res: Any
    values: Mapping[str, Any]
    rules: ProductNameRules
    policy: ProductPolicy
    rows_by_id: Mapping[str, Any] = field(default_factory=dict)
    #: The gene's pairs of S1 and S2 curated matches (T605), best record first; empty for a gene with none.
    syntenic: Sequence[Any] = ()
    _analysis: SignatureOutcome | None = None

    def characterization(self) -> Characterization:
        """The characterized-gene sources of the gene (T782), made from the gene's rows and its S1 pairs."""
        return characterize(self.call, self.res, self.characterized_values(), self.syntenic)

    def characterized_values(self) -> dict[str, Any]:
        """The numbers of the rule, under the names rung N0b and :func:`characterize` read them by."""
        return {
            "characterized_min_identity": self.policy.setting("characterized_identity", self.values),
            "characterized_min_coverage": self.policy.setting("characterized_coverage", self.values),
            "characterized_relations": self.policy.setting("characterized_relations", self.values),
        }

    def analysis(self) -> SignatureOutcome:
        """The signature rungs' analysis of the gene's rows, made once (T778)."""
        if self._analysis is None:
            self._analysis = _analyse(self)
        return self._analysis

    def reached(self) -> dict[str, Any]:
        """The class matches at ``class_level`` or stronger, by class id."""
        limit = _rank(self.policy.class_level)
        return {m.klass.id: m for m in self.call.class_matches if _rank(m.level) <= limit}

    def inferences(self, rows: Iterable[Any]) -> tuple[str, ...]:
        cited = sorted({text for row in rows if (text := render_inference(self.policy, row))})
        return tuple(cited[: int(self.policy.setting("max_inferences", self.values))])

    def product(self, rung: str, name: str, rows: Sequence[Any], cited: Iterable[Any] | None = None) -> PredictedProduct:
        ids = tuple(sorted({row.evidence_id for row in rows}))
        return PredictedProduct(
            name=name,
            source=f"funsuite:{rung}",
            evidence_ids=ids,
            rule_version=self.policy.rule_version,
            inferences=self.inferences(rows if cited is None else cited),
        )


# --------------------------------------------------------------------------- the rungs


def _characterized_gene_name(ctx: _Context) -> PredictedProduct | None:
    """N0b (T782): the name of a characterized gene of the same species, from the first source that records one (Swiss-Prot Fungi, then FunBGCs), verbatim but for the reference genome's locus tag."""
    reference = ctx.characterization().product
    if reference is None or reference.name is None:
        return None
    return PredictedProduct(
        name=reference.name,
        source=f"funsuite:{N0B}",
        evidence_ids=tuple(sorted(set(reference.evidence_ids))),
        rule_version=ctx.policy.rule_version,
        inferences=(reference.inference,) if reference.inference else (),
    )


def characterization_of(call: Any, res: Any, values: Mapping[str, Any], syntenic: Sequence[Any] = ()) -> Characterization:
    """The characterized-gene sources of one gene (T782): what the gene shares with a characterized gene of the same species, for the symbol and the references recorded beside the product.
    ``values`` are ``TOOL_DEFAULTS["bgc_annotate"]``; the numbers are read through policy P18's settings, like every other rung's."""
    if call is None or getattr(res, "product_policy", None) is None:
        return EMPTY
    return _Context(call, None, res, values, res.product_names, res.product_policy, {}, syntenic).characterization()


def _enzyme_name(ctx: _Context) -> PredictedProduct | None:
    """N1: the ENZYME accepted name of the accepted complete EC(s)."""
    votes = [v for v in ctx.call.ec_votes if v.status == "accepted" and v.depth == 4 and v.enzyme_name]
    if not votes or len(votes) > int(ctx.policy.setting("enzyme_max_ecs", ctx.values)):
        return None
    scaffold = set(ctx.reached()) & set(ctx.policy.scaffold_classes)
    stems = ctx.rules.compounds.stems
    for vote in votes:
        reference_supports = "REF" in vote.families  # the characterised-reference family proposed the complete EC at four fields
        if scaffold and not reference_supports:
            return None  # serial ECs named after one product: only a close characterised reference supports them
        if not (scaffold and reference_supports):
            if ctx.rules.name_rules.pathway_reason(vote.enzyme_name, stems):
                return None  # a compound's name is allowed only under the scaffold rule
            if ctx.policy.n1_specific_ecs == "refuse" and vote.ec.removeprefix("EC:") in ctx.res.product_specific_ecs:
                return None  # an EC the definition of a pathway-specific KEGG ortholog lists names a compound's enzyme
        if not str(vote.enzyme_name).isascii():
            return None  # ENZYME's names are ASCII; anything else is not "as written"
        if str(vote.enzyme_name).startswith(ENZYME_DRAFT_MARKER):
            return None  # an entry whose DE line still carries ENZYME's drafting marker (EC 1.2.8.2 in the release of 04-Nov-2026) has no accepted name yet (T751)
    ordered = _in_domain_order(votes, ctx.rows_by_id)
    names = list(dict.fromkeys(v.enzyme_name for v in ordered))
    name = names[0] if len(names) == 1 else "bifunctional " + "/".join(names)
    rows = [ctx.rows_by_id[s.evidence_id] for v in ordered for s in v.sources if s.evidence_id in ctx.rows_by_id]
    ids_only = {s.evidence_id for v in ordered for s in v.sources}
    product = ctx.product(N1, name, rows)
    missing = ids_only - {r.evidence_id for r in rows}
    if missing:  # a vote source whose row is not among the gene's rows (never in practice): keep its id
        product = PredictedProduct(product.name, product.source, tuple(sorted(set(product.evidence_ids) | missing)), product.rule_version, product.inferences)
    return product


def _in_domain_order(votes: Sequence[Any], rows_by_id: Mapping[str, Any]) -> list[Any]:
    """The votes in the order of their first position on the protein (the Guidelines 3.B: list the functions in the order of the
    domains), else in EC order when a vote has no position."""
    from .ec_consensus import ec_sort_key

    def position(vote: Any) -> int | None:
        starts = [rows_by_id[s.evidence_id].q_start for s in vote.sources if s.evidence_id in rows_by_id and rows_by_id[s.evidence_id].q_start]
        return min(starts) if starts else None

    positions = [position(v) for v in votes]
    if all(p is not None for p in positions):
        return [v for _, v in sorted(zip(positions, votes, strict=True), key=lambda pv: (pv[0], ec_sort_key(pv[1].ec)))]
    return sorted(votes, key=lambda v: ec_sort_key(v.ec))


def _architecture_name(ctx: _Context) -> PredictedProduct | None:
    """N2: a scaffold class and the antiSMASH domains the harvest called."""
    table = ctx.rules.architecture
    matches = ctx.reached()
    domain_rows = [r for r in ctx.call.rows if r.feature_type == table.domain_feature_type]
    domains = frozenset(r.feature_id for r in domain_rows)
    rule = table.first_match(frozenset(matches), domains)
    if rule is None:
        return None
    used = {d for d in (*rule.domains_all, *rule.domains_any)}
    rows = [row for cid in rule.classes_all for row in matches[cid].rows]
    rows += [r for r in domain_rows if r.feature_id in used]
    return ctx.product(N2, rule.name, rows)


def _reference_name(ctx: _Context) -> PredictedProduct | None:
    """N3: the cleaned name of a confirmed E1 Swiss-Prot Fungi reference at the identity its taxon relation allows."""
    from .ec_consensus import reference_relation

    call = ctx.call
    if call.level != "E1" or not getattr(call, "e1_rows", None):
        return None
    policy, values = ctx.policy, ctx.values
    floors = policy.setting("ref_identity_by_relation", values)
    coverage = float(policy.setting("ref_coverage", values))
    own_identity = float(policy.setting("own_record_identity", values))
    own_coverage = float(policy.setting("own_record_coverage", values))
    stems = ctx.rules.compounds.stems
    # T468 (board decision 61): a name transfers only from a reference that shows an activity; an E1 reference whose experiments
    # are of a phenotype, a pathway or a localisation gives the level and no name.
    candidates = sorted(
        (r for r in call.e1_rows if r.db_name == SWISSPROT_DATABASE and r.qualifiers.get("experimental_activity") is True),
        key=lambda r: (-(r.identity or 0.0), -(r.score or 0.0), r.evidence_id),
    )
    for ref in candidates:
        floor = floors.get(reference_relation(ref))
        if floor is None or (ref.identity or 0.0) < float(floor):
            continue
        if (ref.q_coverage or 0.0) < coverage or (ref.t_coverage or 0.0) < coverage:
            continue
        details = ref.qualifiers.get("source_details") or {}
        symbols = [*(details.get("gene_names") or ()), str(details.get("entry_name") or "").split("_")[0]]
        cleaned = ctx.rules.name_rules.clean(ref.qualifiers.get("name"), symbols=symbols, organism=ref.qualifiers.get("organism"))
        if cleaned.name is None:
            continue
        own = (ref.identity or 0.0) >= own_identity and (ref.q_coverage or 0.0) >= own_coverage and (ref.t_coverage or 0.0) >= own_coverage
        if ctx.rules.name_rules.pathway_reason(cleaned.name, stems) and not own:
            continue
        return ctx.product(N3, cleaned.name, [ref])
    return None


def _tcdb_name(ctx: _Context, rows: Sequence[Any]) -> tuple[str, list[Any]] | None:
    families: dict[str, list[Any]] = {}
    for row in rows:
        if row.feature_type != "transporter_tc" or row.qualifiers.get("tc_level") not in ("family", "subfamily"):
            continue
        name = ctx.rules.templates.tcdb.get(str(row.qualifiers.get("tc_family") or ""))
        if name:
            families.setdefault(name, []).append(row)
    if len(families) != 1:
        return None
    name, found = next(iter(families.items()))
    return name, found


def _tf_name(ctx: _Context) -> tuple[str, list[Any]] | None:
    names: dict[str, list[Any]] = {}
    for row in ctx.call.rows:
        if row.feature_type != "tf_dbd_family" or _rank(row.level_hint) > _rank(ctx.policy.class_level):
            continue
        name = ctx.rules.templates.tf_dbd.get(row.feature_id)
        if name:
            names.setdefault(name, []).append(row)
    if len(names) != 1:
        return None  # no DNA-binding domain of the list, or two different ones: a person decides
    name, found = next(iter(names.items()))
    return name, found


def _cazy_name(ctx: _Context, match: Any) -> tuple[str, list[Any]] | None:
    templates = ctx.rules.templates
    families: dict[str, list[Any]] = {}
    for row in match.rows:
        if row.feature_type == "cazy_family":
            families.setdefault(row.feature_id.split("_")[0], []).append(row)
    for family, found in ctx.call.cazy_consensus.items():
        families.setdefault(family, []).extend(found.rows)
    own = match.klass.any.cazy_consensus  # the prefixes of the class's own CAZy kind (GH, CE, PL / AA / GT)
    families = {f: r for f, r in families.items() if not own or f.startswith(tuple(own))}

    def prefix(family: str) -> str:
        found = re.match(r"[A-Z]+", family)
        return found.group(0) if found else ""

    catalytic = {f: r for f, r in families.items() if prefix(f) in templates.cazy_prefixes}
    binding = {f: r for f, r in families.items() if prefix(f) in templates.cazy_binding}
    chosen, table = (catalytic, templates.cazy_prefixes) if catalytic else (binding, templates.cazy_binding)
    if len(chosen) != 1:
        return None
    family, found = next(iter(chosen.items()))
    number = family[len(prefix(family)) :]
    return table[prefix(family)].format(n=number), found


def _merops_name(ctx: _Context, rows: Sequence[Any], inhibitor: bool) -> tuple[str, list[Any]] | None:
    templates = ctx.rules.templates
    floor = ctx.values.get("reconcile_merops_min_unit_coverage")
    found = [
        r
        for r in rows
        if r.feature_type == "peptidase_family"
        and bool(r.qualifiers.get("inhibitor")) is inhibitor
        and r.qualifiers.get("non_peptidase_homologue") is not True
        and (floor is None or (r.t_coverage is not None and r.t_coverage >= float(floor)))
    ]
    if not found:
        return None
    best = max(found, key=lambda r: (r.score or 0.0, r.evidence_id))
    letter, digits = re.match(r"([A-Za-z]+)0*(\d+)", best.feature_id).groups() if re.match(r"[A-Za-z]+0*\d+", best.feature_id) else (None, None)
    if letter is None:
        return None
    template = templates.merops_inhibitor if inhibitor else templates.merops_peptidase
    return template.format(family=f"{letter}{digits}"), [best]


def _family_name(ctx: _Context) -> PredictedProduct | None:
    """N4: the family that gave the gene's class."""
    call = ctx.call
    templates = ctx.rules.templates
    matches = ctx.reached()
    klass = call.klass
    match = matches.get(klass.id) if klass is not None else None
    if match is not None:
        found = _tcdb_name(ctx, match.rows)
        if found is None and klass.id == ctx.res.policy("P12")["class"]:
            found = _tf_name(ctx)
        if found is None and klass.id in templates.cazy_classes:
            found = _cazy_name(ctx, match)
        if found is None and klass.id == templates.merops_class:
            found = _merops_name(ctx, match.rows, inhibitor=False)
        if found is not None:
            name, rows = found
            return ctx.product(N4, name, [*match.rows, *rows], cited=rows)
        if klass.product_name and not klass.product_name_last:
            return ctx.product(N4, klass.product_name, match.rows)
        return None
    if klass is None or not matches:
        # a gene with no class at class_level: a MEROPS inhibitor family still names it ("<family> family peptidase inhibitor")
        inhibitor = _merops_name(ctx, call.rows, inhibitor=True)
        if inhibitor is not None:
            return ctx.product(N4, inhibitor[0], inhibitor[1])
    return None


def _class_name_last(ctx: _Context) -> PredictedProduct | None:
    """N4, read last: the ``product_name`` of a class that says ``product_name_last`` names a gene only when no other rung does (the signature rungs and the structural neighbour's included), so a
    class of a family that gives a role or a class never replaces an informative name another rung gives. The source is rung N4's all the same (``funsuite:N4_family_name``)."""
    klass = ctx.call.klass
    if klass is None or not klass.product_name_last or not klass.product_name:
        return None
    match = ctx.reached().get(klass.id)
    return ctx.product(N4, klass.product_name, match.rows) if match is not None else None


def _ko_definition_name(ctx: _Context) -> PredictedProduct | None:
    """N5: the definition of a KEGG ortholog KofamScan assigns and eggNOG-mapper gives too."""
    rule, call = ctx.res.ko_rule, ctx.call
    support = rule.support_annotator
    assigned = [r for r in call.rows if r.annotator == support and r.feature_type == rule.feature_type and r.qualifiers.get("assigned") is True]
    other = [r for r in call.rows if r.annotator != support and r.feature_type == rule.feature_type]
    stems = ctx.rules.compounds.stems
    for fam in sorted(assigned, key=lambda r: (-(r.score or 0.0), r.feature_id)):
        agreeing = [r for r in other if r.feature_id == fam.feature_id and not _withheld(call, r)]
        if not agreeing:
            continue
        if ctx.policy.ko_flagged == "refuse" and fam.qualifiers.get("ko_specificity"):
            continue
        definition = re.sub(r"\s*\[EC:[^\]]*\]", "", str(fam.qualifiers.get("ko_definition") or fam.feature_label or "")).strip()
        cleaned = ctx.rules.name_rules.clean(definition)
        if cleaned.name is None or ctx.rules.name_rules.pathway_reason(cleaned.name, stems):
            continue
        return ctx.product(N5, cleaned.name, [fam, *agreeing])
    return None


def _withheld(call: Any, row: Any) -> bool:
    assessment = call.ko_assessments.get(row.evidence_id)
    return bool(assessment is not None and assessment.withheld)


def _covered(intervals: Iterable[tuple[int, int]]) -> int:
    """The number of residues the intervals (1-based inclusive) cover, overlaps counted once."""
    total, end = 0, 0
    for start, stop in sorted(intervals):
        if stop <= end:
            continue
        total += stop - max(start, end + 1) + 1
        end = stop
    return total


# --------------------------------------------------------------------------- the protein-signature rungs (N6, N6a, N6b, N6c; T778)
#
# A gene whose own sequence matches a protein signature is named after the signature (the Guidelines' 3.B: "use a protein signature search"), never "hypothetical protein".
# Every name is made from the gene's own InterProScan ``domain`` rows. Rung N6 names it by an InterPro Family, Domain or Repeat entry (InterPro's curated name); the two
# signed tables name a CDD or PANTHER signature InterPro has not integrated (N6a) and a homologous superfamily (N6b); the identifier rung N6c names an entry whose own name
# N6 refused by the identifier of its signature (2.D, 2.E). One analysis of the rows serves the four rungs and the audit, so a name and the reason for no name agree.
#
# The coverage floor (``product_family_min_coverage``) protects one claim: "xxx family protein" says the whole protein belongs to the family. A Family entry (and a
# PANTHER family of the signed table) whose signatures cover less names the protein as the PART it matches, "xxx domain-containing protein" (T780: the Guidelines' 3.B
# and 3.A d: "Protein names can be based on a single domain which does not cover the full length protein"). Such an entry is the last resort of rung N6: a Domain or a
# Repeat entry that names the gene is kept, and the tests that refuse a Family name stay (a toxin, a cluster or an organism word, a founding-member symbol).

_KIND_WORDS = re.compile(r"\s+(?:domain|family|protein)$", re.IGNORECASE)
_INTERPRO_KINDS = ("Family", "Domain", "Repeat")
SUPERFAMILY_KIND = "Homologous_superfamily"
#: Why a signature gave no name: the codes of :class:`SignatureRefusal`, and of :class:`SignatureAwait` states.
REFUSAL_FAMILY_BELOW_COVERAGE = "family_below_coverage"
REFUSAL_FAMILY_NAMED_AFTER = "family_named_after_toxin_cluster_organism"
REFUSAL_PATHWAY = "name_specific_to_a_pathway_or_compound"
REFUSAL_NO_IDENTIFIER = "no_hmm_identifier_or_locus_tag"
AWAIT_UNLISTED = "unlisted"
AWAIT_PROPOSED_NAME = "proposed_name"
AWAIT_PROPOSED_NONE = "proposed_none"
AWAIT_SIGNED_NONE = "signed_none"


@dataclass(frozen=True)
class SignatureRefusal:
    """A protein signature the gene carries that gave it no name, and the rule that refused it (``code``; ``detail`` the rule's own words)."""

    signature: str
    code: str
    detail: str = ""


@dataclass(frozen=True)
class SignatureAwait:
    """A superfamily or CDD / PANTHER signature of the gene that no signed row names: ``state`` is ``unlisted``, ``proposed_name``, ``proposed_none`` or ``signed_none`` (the PI's decision)."""

    table: str
    key: str
    label: str
    state: str


@dataclass(frozen=True)
class SignatureOutcome:
    """What the signature rungs found for one gene: the first name (``product`` from ``rung``, ``None``: no signature names the gene), whether the gene ``carries`` a
    signature that could name it (an InterPro Family, Domain or Repeat entry, or a superfamily, CDD or PANTHER signature a signed row names), the ``refusals`` of the
    signatures that gave no name and the signatures that ``awaiting`` the PI's signature."""

    product: PredictedProduct | None
    rung: str | None
    carries: bool
    refusals: tuple[SignatureRefusal, ...] = ()
    awaiting: tuple[SignatureAwait, ...] = ()
    by_rung: Mapping[str, PredictedProduct] = field(default_factory=dict)


@dataclass
class _Signature:
    key: str
    kind: str
    name: str
    database: str | None = None
    rows: list[Any] = field(default_factory=list)
    span: list[tuple[int, int]] = field(default_factory=list)

    @property
    def covered(self) -> int:
        return _covered(self.span)

    @property
    def label(self) -> str:
        return self.key if self.database is None else f"{self.database} {self.key}"


@dataclass(frozen=True)
class _Item:
    """An InterPro entry's name made into the words of a protein name: ``text`` is the whole name when the entry alone names the protein (``complete`` or by its type), ``part`` the entry as one item of a
    "<a> and <b>-containing protein" name (a Domain or a Repeat entry; ``None`` for a Family entry or a name that is complete already)."""

    text: str
    part: str | None = None


def _entry_item(rules: NameRules, entry: _Signature, *, as_part: bool = False) -> tuple[_Item | None, str]:
    """The words of one InterPro entry's name: ``(item, "")``, or ``(None, code)`` when the entry's name gives no name (the code says which rule refused it).

    ``as_part`` (T780): the entry is a Family entry whose signatures cover under the coverage floor, so it names the protein as the part it matches, "<name> domain-containing
    protein", never as a family of the whole protein; it is ignored for a Domain or Repeat entry."""
    stem = rules.entry_stem(entry.name, entry.kind)
    if stem.name is None:
        return None, f"name_not_clean:{stem.refusal}"
    name = stem.name
    if any(name.endswith(suffix) for suffix in rules.entry_complete_suffixes):
        text = name if name.endswith(" protein") else f"{name} protein"
        return (_Item(text), "") if not rules.qc(text) else (None, f"qc:{rules.qc(text)}")
    if "containing" in name:
        return None, "name_already_containing"
    base = _KIND_WORDS.sub("", name).strip()
    if not base:
        return None, "name_not_clean:empty"
    if entry.kind == "Family" and as_part:
        text, part = f"{base} domain-containing protein", None
    elif entry.kind == "Family":
        text = f"{base} protein" if re.search(r"\bsuperfamily\b", base, re.IGNORECASE) else f"{base} family protein"
        part = None
    elif entry.kind == "Repeat":
        part = base if re.search(r"\brepeat$", base, re.IGNORECASE) else f"{base} repeat"
        text = f"{part}-containing protein"
    else:
        part = f"{base} domain"
        text = f"{part}-containing protein"
    refusal = rules.qc(text)
    return (None, f"qc:{refusal}") if refusal else (_Item(text, part), "")


def _locus_tag_of(rules: NameRules, policy: SignaturePolicy, name: str) -> str | None:
    """The locus tag (a systematic ORF name) an InterPro entry's name carries, by the preference of the policy; ``None`` for none (the Guidelines' 2.E: a locus tag is allowed only with the "family" qualifier)."""
    tokens = [re.sub(r"-like$", "", token) for token in re.split(r"[\s/,()]+", name) if token]
    patterns = dict(rules.identifier_patterns)
    for pattern_id in policy.locus_tag_patterns:
        pattern = patterns.get(pattern_id)
        for token in tokens:
            if pattern is not None and pattern.fullmatch(token):
                return token
    return None


_FAMILY_PROTEIN = " family protein"


def _family_name_as_part(name: str | None) -> str | None:
    """T780: the signed name of a PANTHER or CDD family, "<stem> family protein", as the part a signature under the coverage floor matches, "<stem> domain-containing protein";
    ``None`` for a name that is not in the "family protein" form (no such row exists: the signature then names nothing under the floor)."""
    if name is None or not name.endswith(_FAMILY_PROTEIN) or len(name) == len(_FAMILY_PROTEIN):
        return None
    return f"{name[: -len(_FAMILY_PROTEIN)]} domain-containing protein"


def _await_state(row: sig.SignatureRow) -> str:
    if row.signed:
        return AWAIT_SIGNED_NONE
    return AWAIT_PROPOSED_NAME if row.name is not None else AWAIT_PROPOSED_NONE


def _analyse(ctx: _Context) -> SignatureOutcome:
    """The one analysis of a gene's InterProScan rows behind the rungs N6 to N6c (and the audit); see the block comment above."""
    rules, policy, values = ctx.rules, ctx.policy, ctx.values
    nr, stems = rules.name_rules, rules.compounds.stems
    length = getattr(ctx.gene, "protein_length", None)
    ignored = set(values.get("reconcile_ignored_interproscan_members") or ())
    entries: dict[str, _Signature] = {}
    members: dict[tuple[str, str], _Signature] = {}
    for row in ctx.call.rows:
        if row.feature_type != "domain" or row.annotator != "interproscan_ingest":
            continue
        q = row.qualifiers
        database = str(q.get("member") or "")
        if database in ignored or row.q_start is None or row.q_end is None:
            continue
        accession = q.get("interpro")
        if accession:
            entry = entries.setdefault(str(accession), _Signature(str(accession), str(q.get("interpro_type") or ""), str(q.get("interpro_description") or q.get("interpro_name") or "")))
        elif database in MEMBER_DATABASES:
            entry = members.setdefault((database, str(row.feature_id)), _Signature(str(row.feature_id), "", str(row.feature_label or row.feature_id), database))
        else:
            continue
        entry.rows.append(row)
        entry.span.append((int(row.q_start), int(row.q_end)))
    if not entries and not members:
        return SignatureOutcome(None, None, False)

    minimum = float(policy.setting("family_coverage", values))
    ordered = sorted(entries.values(), key=lambda e: (-e.covered, e.key))

    def coverage(signature: _Signature) -> float | None:
        return signature.covered / length if length else None

    refusals: list[SignatureRefusal] = []
    awaiting: list[SignatureAwait] = []
    refused_for_name: list[tuple[_Signature, bool]] = []  # the entries rung N6 refused for what their name says (``True``: an entry under the coverage floor): the candidates of rung N6c
    under_floor: list[_Signature] = []  # the Family entries under the coverage floor: they name the gene only as the part they match (T780)
    by_rung: dict[str, PredictedProduct] = {}

    # ---- N6: a Family entry that covers the protein, else the Domain and Repeat entries
    for entry in ordered:
        if entry.kind != "Family":
            continue
        cover = coverage(entry)
        if cover is None or cover < minimum:
            under_floor.append(entry)
            continue
        why = nr.family_reason(entry.name, stems)
        if why:
            refusals.append(SignatureRefusal(entry.key, REFUSAL_FAMILY_NAMED_AFTER, why))
            refused_for_name.append((entry, False))
            continue
        item, code = _entry_item(nr, entry)
        if item is None:
            refusals.append(SignatureRefusal(entry.key, code))
            refused_for_name.append((entry, False))
            continue
        if N6 not in by_rung:
            by_rung[N6] = ctx.product(N6, item.text, entry.rows)
    if N6 not in by_rung:
        usable: list[tuple[_Signature, _Item]] = []
        for entry in ordered:
            if entry.kind not in ("Domain", "Repeat"):
                continue
            why = nr.pathway_reason(entry.name, stems)
            if why:
                refusals.append(SignatureRefusal(entry.key, REFUSAL_PATHWAY, why))
                refused_for_name.append((entry, False))
                continue
            item, code = _entry_item(nr, entry)
            if item is None:
                refusals.append(SignatureRefusal(entry.key, code))
                refused_for_name.append((entry, False))
                continue
            usable.append((entry, item))
        if usable:
            leader, lead_item = usable[0]
            rows = list(leader.rows)
            text = lead_item.text
            if lead_item.part is not None:
                partner = next(((e, i) for e, i in usable[1:] if e.kind != leader.kind and i.part is not None), None)
                if partner is not None and lead_item.part.lower() not in (partner[1].part or "").lower() and (partner[1].part or "").lower() not in lead_item.part.lower():
                    combined = f"{lead_item.part} and {partner[1].text}"
                    if not nr.qc(combined):
                        text, rows = combined, [*rows, *partner[0].rows]
            by_rung[N6] = ctx.product(N6, text, rows)
    # ---- N6, last resort (T780): a Family entry under the coverage floor names the gene as the part it matches, "<name> domain-containing protein"
    if N6 not in by_rung:
        for entry in under_floor:
            why = nr.family_reason(entry.name, stems)
            if why:
                refusals.append(SignatureRefusal(entry.key, REFUSAL_FAMILY_NAMED_AFTER, why))
                refused_for_name.append((entry, True))
                continue
            item, code = _entry_item(nr, entry, as_part=True)
            if item is None:
                refusals.append(SignatureRefusal(entry.key, code))
                refused_for_name.append((entry, True))
                continue
            by_rung[N6] = ctx.product(N6, item.text, entry.rows)
            break

    # ---- N6a and N6b: the signed tables
    named_members: list[tuple[_Signature, sig.SignatureRow]] = []
    carries_member = False
    for candidate in sorted(members.values(), key=lambda m: (-m.covered, m.database or "", m.key)):
        row = rules.members.get(candidate.database or "", candidate.key)
        if row is None:
            awaiting.append(SignatureAwait(MEMBER_FILE, candidate.label, candidate.name, AWAIT_UNLISTED))
        elif row.gives_name:
            carries_member = True
            cover = coverage(candidate)
            if row.kind == "family" and (cover is None or cover < minimum):
                part = _family_name_as_part(row.name)  # T780: "xxx family protein" claims the whole protein; under the floor the signature names the part
                if part is None or nr.qc(part):
                    refusals.append(SignatureRefusal(candidate.label, REFUSAL_FAMILY_BELOW_COVERAGE))
                else:
                    named_members.append((candidate, replace(row, name=part)))
            else:
                named_members.append((candidate, row))
        else:
            awaiting.append(SignatureAwait(MEMBER_FILE, candidate.label, candidate.name, _await_state(row)))
    if named_members:
        candidate, row = named_members[0]
        assert row.name is not None
        by_rung[N6A] = ctx.product(N6A, row.name, candidate.rows)
    named_superfamilies: list[tuple[_Signature, sig.SignatureRow]] = []
    for entry in ordered:
        if entry.kind != SUPERFAMILY_KIND:
            continue
        row = rules.superfamilies.get(entry.key)
        if row is None:
            awaiting.append(SignatureAwait(SUPERFAMILY_FILE, entry.key, entry.name, AWAIT_UNLISTED))
        elif row.gives_name:
            named_superfamilies.append((entry, row))
        else:
            awaiting.append(SignatureAwait(SUPERFAMILY_FILE, entry.key, entry.name, _await_state(row)))
    if named_superfamilies:
        entry, row = named_superfamilies[0]
        assert row.name is not None
        by_rung[N6B] = ctx.product(N6B, row.name, entry.rows)

    # ---- N6c: the identifier of an entry whose own name rung N6 refused
    for entry, as_part in refused_for_name:
        if entry.kind not in policy.signatures.identifier_entry_types:
            continue
        built = _identifier_product(ctx, entry, as_part=as_part)
        if built is not None:
            by_rung[N6C] = built
            break
        refusals.append(SignatureRefusal(entry.key, REFUSAL_NO_IDENTIFIER))

    carries = any(e.kind in _INTERPRO_KINDS for e in entries.values()) or bool(named_superfamilies) or carries_member
    product = next((by_rung[rung] for rung in (N6, N6A, N6B, N6C) if rung in by_rung), None)
    rung = next((rung for rung in (N6, N6A, N6B, N6C) if rung in by_rung), None)
    return SignatureOutcome(product, rung, carries, tuple(refusals), tuple(awaiting), by_rung)


def _identifier_product(ctx: _Context, entry: _Signature, *, as_part: bool = False) -> PredictedProduct | None:
    """Rung N6c for one entry: "<locus tag> family protein" when the entry of a family names a locus tag (the Guidelines' 2.E exception), else "<HMM identifier> family protein" /
    "<HMM identifier> domain-containing protein" / "<HMM identifier> repeat-containing protein" from the entry's Pfam (or other HMM-based) signature (2.D); the signature and its release are on the product.

    ``as_part`` (T780): a Family entry under the coverage floor is named as the part it matches, so it takes the "domain-containing protein" form of a Domain entry and never a locus tag,
    which only the "family" qualifier may carry (2.E)."""
    nr, policy = ctx.rules.name_rules, ctx.policy.signatures
    suffix = {"Family": "domain-containing protein" if as_part else "family protein", "Domain": "domain-containing protein", "Repeat": "repeat-containing protein"}[entry.kind]
    if entry.kind == "Family" and not as_part:
        tag = _locus_tag_of(nr, policy, entry.name)
        if tag is not None and not nr.qc(f"{tag} {suffix}"):
            return replace(ctx.product(N6C, f"{tag} {suffix}", entry.rows), signature=("InterPro", entry.key, None))
    for member in policy.identifier_members:
        found = sorted(
            (r for r in entry.rows if str(r.qualifiers.get("member") or "") == member and r.feature_id),
            key=lambda r: (-(int(r.q_end) - int(r.q_start)), str(r.feature_id)),
        )
        if not found:
            continue
        row = found[0]
        text = f"{row.feature_id} {suffix}"
        if nr.qc(text):
            continue
        return replace(ctx.product(N6C, text, [row]), signature=(member, str(row.feature_id), row.db_version))
    return None


def _interpro_name(ctx: _Context) -> PredictedProduct | None:
    """N6: an InterPro Family entry covering the protein, else the Domain and Repeat entries of the longest coverage (T778: see :func:`_analyse`)."""
    return ctx.analysis().by_rung.get(N6)


def _member_signature_name(ctx: _Context) -> PredictedProduct | None:
    """N6a (T778): a CDD or PANTHER signature InterPro has not integrated, named by a SIGNED row of ``cdd_panther_names.tsv``."""
    return ctx.analysis().by_rung.get(N6A)


def _superfamily_name(ctx: _Context) -> PredictedProduct | None:
    """N6b (T778): an InterPro homologous-superfamily entry, named by a SIGNED row of ``superfamily_names.tsv``."""
    return ctx.analysis().by_rung.get(N6B)


def _signature_identifier_name(ctx: _Context) -> PredictedProduct | None:
    """N6c (T778): the identifier of the signature of an entry whose own name rung N6 refused."""
    return ctx.analysis().by_rung.get(N6C)


def _syntenic_name(ctx: _Context) -> PredictedProduct | None:
    """N1b (T605): the cleaned curated protein name of the reference gene a pair of an S1 or S2 match pairs the gene with.

    Candidates are the gene's pairs at an identity of at least ``syntenic_min_pair_identity`` whose curated source records a protein name (``product``); a name with function
    evidence (MIBiG) goes before one without, MIBiG before FunBGCs, the higher identity first. A name that fails the cleaning rules is skipped; a pathway-specific name is kept,
    because the pair is the gene's own position in the locus the curated entry describes (the check of rung N3 is about a best hit of another cluster)."""
    from .syntenic_ortholog import row_is_pair

    floor = float(ctx.policy.setting("syntenic_min_pair_identity", ctx.values))
    pairs = [p for p in ctx.syntenic if p.product and p.identity is not None and p.identity >= floor]
    pairs.sort(key=lambda p: (not p.evidence, p.source != "mibig", -(p.identity or 0.0), p.record_id, p.reference))
    for pair in pairs:
        cleaned = ctx.rules.name_rules.clean(pair.product, symbols=[s for s in (pair.symbol,) if s], organism=None)
        if cleaned.name is None:
            continue
        rows = [row for row in ctx.call.rows if row_is_pair(row.qualifiers, row.feature_type, pair)]
        return ctx.product(N1B, cleaned.name, rows)
    return None


def _starship_component_name(ctx: _Context) -> PredictedProduct | None:
    """N0 (T628, board decision 72): the name of a Starship component. A gene with a ``starship_captain`` row whose ``captain_source`` is starfish is a captain: ``Starship captain <captain family>
    (tyrosine recombinase)``. A gene with a ``starship_family_gene`` row is a gene of one of the other five families: ``Starship <FAMILY> (<function>)`` (the first family in starfish's order when
    it has several). A captain-family gene only a Pfam call names is no captain call and gets no N0 name. The component's state is never part of the name."""
    from ..consolidation.models import STARFISH_FAMILY_KEYS

    names = ctx.rules.starship
    rows = list(ctx.call.rows)
    captain = [r for r in rows if r.feature_type == "starship_captain" and r.qualifiers.get("captain_source") == "starfish"]
    if captain:
        best = min(captain, key=lambda r: (r.feature_label is None, r.evidence_id))
        return ctx.product(N0, names.captain_name(best.feature_label or None), captain)
    members = {key: [r for r in rows if r.feature_type == "starship_family_gene" and r.qualifiers.get("component_family") == key] for key in STARFISH_FAMILY_KEYS}
    for key in STARFISH_FAMILY_KEYS:
        name = names.family_name(key) if members[key] else None
        if name is not None:
            return ctx.product(N0, name, members[key])
    return None


def _structure_label_name(ctx: _Context) -> PredictedProduct | None:
    """N6d (T287 split (b), the user's decision of 2026-11-12), the bottom rung: a name from the label of the gene's structural neighbour (its ``structure_hit`` rows).

    A label with a FAMILY unit gives "<name> domain-containing protein" ("<name> repeat-containing protein" for an InterPro Repeat entry, the Guidelines' form, as rung N6 writes it); one with only
    SUPERFAMILY units gives "<name> superfamily protein" ("superfamily" is never doubled). The name is the unit's own in the installed label tables (``unit_names`` of the row): the InterPro entry's
    before the Pfam family's, and for a superfamily the InterPro homologous-superfamily entry's before the Pfam clan's; a CATH or SUPERFAMILY unit names nothing. The candidates are tried in a fixed
    order (:func:`.structure_label.naming_candidates`: the family level before the superfamily level, an InterPro entry before a Pfam unit, then the lowest accession) and the first whose name passes
    gives the name; a name that passes none gives none. The tests are rung N6's: an InterPro Family entry (``unit_kinds``) must pass the toxin, cluster, organism and founding-member tests of a Family
    name, which is "<name> domain-containing protein" here as N6 writes it under its coverage floor; any other unit the pathway and compound test, and every name the stem, cleaning and quality rules.
    Nothing here reads a role, a level or a class, and nothing is requested: the names are in the row."""
    from . import structure_label as sl

    rows = sorted((r for r in ctx.call.rows if r.feature_type == "structure_hit"), key=lambda r: (-(r.score or 0.0), r.evidence_id))
    if not rows:
        return None
    nr, stems = ctx.rules.name_rules, ctx.rules.compounds.stems
    for level in ("family", "superfamily"):
        found: dict[sl.Unit, Any] = {}
        names: dict[str, str] = {}
        kinds: dict[str, str] = {}
        for row in rows:
            for text in row.qualifiers.get(f"{level}_units") or ():
                found.setdefault(sl.parse_unit(str(text)), row)
            names.update({str(k): str(v) for k, v in (row.qualifiers.get("unit_names") or {}).items()})
            kinds.update({str(k): str(v) for k, v in (row.qualifiers.get("unit_kinds") or {}).items()})
        for unit in sl.naming_candidates(level, found):
            name = names.get(sl.unit_text(unit))
            if not name:
                continue
            if unit[0] == "clan":
                name = name.replace("_", " ")  # a Pfam clan's name is an identifier ("AB_hydrolase", "P-loop_NTPase")
            kind = kinds.get(sl.unit_text(unit))
            if (nr.family_reason(name, stems) if kind == "Family" else nr.pathway_reason(name, stems)):
                continue
            if level == "family":
                item, _code = _entry_item(nr, _Signature(unit[1], kind if kind in _INTERPRO_KINDS else "Domain", name), as_part=kind == "Family")
                text = item.text if item is not None else None
            else:
                stem = nr.entry_stem(name, SUPERFAMILY_KIND)
                text = None
                if stem.name is not None:
                    base = re.sub(r"\s+superfamily$", "", stem.name, flags=re.IGNORECASE).strip()
                    candidate = f"{base} superfamily protein" if base else ""
                    text = candidate if candidate and not nr.qc(candidate) else None
            if text:
                return ctx.product(N6D, text, [found[unit]])
    return None


_RUNG_FUNCTIONS = (
    (N0, _starship_component_name),
    (N0B, _characterized_gene_name),
    (N1, _enzyme_name),
    (N1B, _syntenic_name),
    (N2, _architecture_name),
    (N3, _reference_name),
    (N4, _family_name),
    (N5, _ko_definition_name),
    (N6, _interpro_name),
    (N6A, _member_signature_name),
    (N6B, _superfamily_name),
    (N6C, _signature_identifier_name),
    (N6D, _structure_label_name),
    (N4, _class_name_last),  # a class that says product_name_last: after every other rung, before N7
)


def predict(call: Any, gene: Any, res: Any, values: Mapping[str, Any], syntenic: Sequence[Any] = ()) -> PredictedProduct | None:
    """The predicted product name of one gene (``None``: rung N7, the gene stays ``hypothetical protein``). ``call`` is
    reconciliation's :class:`~.reconcile.ProteinCall` (``None`` for a gene no annotator searched), ``res`` its resources."""
    if call is None or getattr(res, "product_policy", None) is None:
        return None
    ctx = _Context(call, gene, res, values, res.product_names, res.product_policy, {r.evidence_id: r for r in call.rows}, syntenic)
    for _rung, function in _RUNG_FUNCTIONS:
        found = function(ctx)
        if found is not None:
            return found
    return None


def signature_audit(call: Any, gene: Any, res: Any, values: Mapping[str, Any]) -> SignatureOutcome | None:
    """The signature rungs' analysis of one gene (T778): whether it carries a protein signature that could name it, the refusals of those that did not, the signatures that await the
    PI's signature. ``None`` for a gene no annotator searched. Reconciliation counts the genes that end as ``hypothetical protein`` with it (``metadata.reconciliation.product_names``)."""
    if call is None or getattr(res, "product_policy", None) is None:
        return None
    return _Context(call, gene, res, values, res.product_names, res.product_policy, {r.evidence_id: r for r in call.rows}).analysis()


def signature_outcome(rows: Sequence[Any], protein_length: int | None, rules: ProductNameRules, policy: ProductPolicy, values: Mapping[str, Any]) -> SignatureOutcome:
    """The same analysis from the rows alone (``rows`` are :class:`~.reconcile.Row` or any object with their attributes): for the maintainer audit
    (``tests/benchmark/product_name_audit.py``) and the tests, which run the package's own naming functions on kept rows and reimplement none of them."""
    from types import SimpleNamespace

    ctx = _Context(SimpleNamespace(rows=list(rows)), SimpleNamespace(protein_length=protein_length), None, values, rules, policy, {})
    return ctx.analysis()


__all__ = [
    "RUNGS",
    "characterization_of",
    "SignatureAwait",
    "SignatureOutcome",
    "SignatureRefusal",
    "Cleaned",
    "NameRules",
    "ProductNameError",
    "ProductNameRules",
    "ProductPolicy",
    "load_rules",
    "parse_policy",
    "parse_rules",
    "predict",
    "render_inference",
    "signature_audit",
    "signature_outcome",
]
