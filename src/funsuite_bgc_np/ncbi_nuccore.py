"""NCBI nuccore records and the proteins of a locus (T491; the fungal MIBiG 5.0rc1 reference set of
:mod:`funsuite_bgc_np.refhits_db`).

MIBiG 5.0rc1 publishes no protein FASTA and no GenBank archive, only the entries' JSON. The entries whose locus
(accession.version plus coordinates) is the one MIBiG 4.0 recorded take their proteins from the 4.0 FASTA; the others (26
new entries and 3 whose locus changed in the pinned release) take them from the GenBank record of their accession, which
NCBI's E-utilities serve:

* ``efetch.fcgi?db=nuccore&id=<accession.version>&rettype=gbwithparts&retmode=text`` with ``seq_start`` and ``seq_stop``
  (1-based, inclusive: "First sequence base to retrieve ... with 1 representing the first base of the sequence", the
  EFetch chapter of the E-utilities manual, https://www.ncbi.nlm.nih.gov/books/NBK25499/) when the entry names
  coordinates, so only the locus is transferred and its features come back numbered from 1; the whole record when it names
  none (MIBiG writes ``0..0`` for "no coordinates");
* at most three requests a second (NCBI's "Frequency, Timing and Registration of E-utility URL Requests",
  https://www.ncbi.nlm.nih.gov/books/NBK25497/: "no more than three URL requests per second", without an API key), and the
  ``tool`` parameter, with the ``email`` and ``api_key`` parameters when the person running setup gave them.

This module is used by ``funsuite setup --tools refhits`` (and the maintainer script
``resources/refhits/build_mibig5_manifest.py``) only: no run reads the network. The proteins are translated from the
record's nucleotides by the package's one translator (:func:`consolidation.genome_io.derive_cds_translation`: ``codon_start``
and ``transl_table`` honoured), never copied from the record's ``/translation``, which only serves as a check: a CDS whose
translation differs from the record's is left out and counted. Only a CDS wholly inside the locus is translated (a CDS cut
by the locus boundary carries a ``<`` or ``>`` and is left out and counted).
"""

from __future__ import annotations

import io
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from Bio import SeqIO
from Bio.Data import CodonTable
from Bio.SeqFeature import AfterPosition, BeforePosition, SeqFeature
from Bio.SeqRecord import SeqRecord

from .consolidation.genome_io import derive_cds_translation, feature_is_pseudo

EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
#: The ``tool`` parameter: a string with no internal spaces that identifies the software (NCBI's policy).
TOOL_NAME = "FunSuite-BGC-NP"
#: NCBI's ceiling without an API key: three requests a second. Requests start at least this far apart: 0.4 s is 2.5 a second,
#: and an API key (which would allow 10 a second) does not raise it.
MIN_INTERVAL_S = 0.4
#: The optional settings of the person running setup, read by :func:`client_from_environment` and sent as ``email`` and
#: ``api_key``. NCBI asks for the *developer's* registered address, which this package does not hold: none is sent unless given.
EMAIL_VARIABLE = "FUNSUITE_NCBI_EMAIL"
API_KEY_VARIABLE = "FUNSUITE_NCBI_API_KEY"
#: The statuses worth another attempt (NCBI answers 429 above its rate and 5xx when a back end is busy).
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


class NuccoreError(RuntimeError):
    """A nuccore record that cannot be had or is not the one asked for. ``status`` is the HTTP status NCBI answered, when it answered one
    that is not retried (404: not found), and ``body`` the start of the error text it sent with it (``None`` when it sent none that could be
    read: NCBI Protein answers HTTP 400 with the reason in the body, T700)."""

    def __init__(self, message: str, status: int | None = None, body: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.body = body


class NuccoreUnavailable(NuccoreError):
    """NCBI did not answer after every attempt (a busy or unreachable server): transient, so a caller that records permanent
    failures as results (T609) must not record this one."""


ERROR_BODY_LIMIT = 2000


def _error_body(exc: urllib.error.HTTPError) -> str | None:
    """The start of the text NCBI sent with an error status, decoded as UTF-8; ``None`` when it sent none that can be read."""
    try:
        return exc.read(ERROR_BODY_LIMIT).decode("utf-8", errors="replace")
    except Exception:  # an HTTPError made without a body (a test's stand-in, a closed connection) has nothing to read
        return None


class NuccoreClient:
    """EFetch of GenBank records, politely: at most one request every :data:`MIN_INTERVAL_S` seconds, a few attempts on a
    busy server, and the record checked (its VERSION line is the accession.version asked for; with coordinates, its length
    is the locus' length). ``opener``, ``sleep`` and ``monotonic`` are the seams of the unit tests."""

    def __init__(
        self,
        *,
        email: str | None = None,
        api_key: str | None = None,
        opener: Callable[..., Any] = urllib.request.urlopen,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        timeout_s: float = 300.0,
        attempts: int = 4,
    ) -> None:
        self.email = email or None
        self.api_key = api_key or None
        self._opener = opener
        self._sleep = sleep
        self._monotonic = monotonic
        self.timeout_s = timeout_s
        self.attempts = max(1, attempts)
        self._last_start: float | None = None
        self.requests = 0

    def url(
        self, accession: str, start: int | None = None, stop: int | None = None, *, rettype: str = "gbwithparts"
    ) -> str:
        params = {"db": "nuccore", "id": accession, "rettype": rettype, "retmode": "text", "tool": TOOL_NAME}
        if start is not None and stop is not None:
            params.update({"seq_start": str(start), "seq_stop": str(stop)})
        if self.email:
            params["email"] = self.email
        if self.api_key:
            params["api_key"] = self.api_key
        return f"{EFETCH_URL}?{urllib.parse.urlencode(params)}"

    def _wait_for_turn(self) -> None:
        if self._last_start is not None:
            remaining = MIN_INTERVAL_S - (self._monotonic() - self._last_start)
            if remaining > 0:
                self._sleep(remaining)
        self._last_start = self._monotonic()

    def request(self, url: str, *, headers: Mapping[str, str] | None = None, reader: Callable[[Any], Any] | None = None) -> Any:
        """One polite GET of ``url`` (the rate limit, the retries on a busy server and the error messages of :meth:`fetch`).

        ``reader`` receives the open response and returns what the caller wants from it (default: the body decoded as UTF-8); a
        streaming reader writes a large answer to a file instead of holding it (T564). ``headers`` are sent beside ``User-Agent``
        (the Datasets API takes its key as an ``api-key`` header). The ``api_key`` parameter of a URL is never shown in a message."""
        shown = url.split("&api_key=")[0] if self.api_key else url
        read = reader or (lambda response: response.read().decode("utf-8"))
        request_headers = {"User-Agent": TOOL_NAME, **dict(headers or {})}
        last: Exception | None = None
        for attempt in range(1, self.attempts + 1):
            self._wait_for_turn()
            self.requests += 1
            try:
                with self._opener(urllib.request.Request(url, headers=request_headers), timeout=self.timeout_s) as response:
                    return read(response)
            except urllib.error.HTTPError as exc:
                last = exc
                if exc.code not in RETRY_STATUSES:
                    raise NuccoreError(f"NCBI answered {exc.code} to {shown}", exc.code, _error_body(exc)) from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last = exc
            if attempt < self.attempts:
                self._sleep(2.0**attempt)
        raise NuccoreUnavailable(f"NCBI did not answer {shown} after {self.attempts} attempts: {last}")

    def fetch(self, accession: str, start: int | None = None, stop: int | None = None) -> str:
        """The GenBank text of ``accession`` (an ``accession.version``): the bases ``start``..``stop`` when both are given,
        else the whole record."""
        if (start is None) != (stop is None):
            raise ValueError("start and stop are given together or not at all")
        url = self.url(accession, start, stop)
        shown = url.split("&api_key=")[0] if self.api_key else url
        text = self.request(url)
        if not text.startswith("LOCUS"):
            raise NuccoreError(f"NCBI's answer to {shown} is not a GenBank record: {text[:200]!r}")
        return text


def client_from_environment() -> NuccoreClient:
    """The client of ``funsuite setup``: the optional email and API key come from :data:`EMAIL_VARIABLE` and
    :data:`API_KEY_VARIABLE`; nothing about the person running it is sent otherwise."""
    return NuccoreClient(email=os.environ.get(EMAIL_VARIABLE), api_key=os.environ.get(API_KEY_VARIABLE))


@dataclass(frozen=True)
class LocusProtein:
    """One protein of a locus: its ``protein_id`` (``None`` when the CDS carries none), the gene identifier MIBiG's own
    FASTA writes (``/locus_tag``, else ``/gene``, else the protein id), the ``/gene`` and ``/product`` text, the translated
    sequence and the CDS' place in the locus (1-based inclusive, strand ``1`` / ``-1``)."""

    protein_id: str | None
    gene_id: str
    gene_name: str | None
    product: str | None
    sequence: str
    start: int
    end: int
    strand: int


def _first(feature, key: str) -> str | None:
    values = feature.qualifiers.get(key) or []
    return str(values[0]).strip() or None if values else None


def _is_cut(location) -> bool:
    return any(isinstance(part.start, BeforePosition | AfterPosition) or isinstance(part.end, BeforePosition | AfterPosition) for part in location.parts)


@dataclass(frozen=True)
class LocusRecord:
    """What one fetched record gives: the ``accession.version`` of the record (its VERSION line: the latest version when the
    entry names an accession with none), its proteins in the order the record lists them and why any CDS gave none."""

    record_id: str
    proteins: tuple[LocusProtein, ...]
    left_out: dict[str, int]
    #: CDS whose locus tag another CDS of the record already had, given ``<tag>_rename<N>`` (:func:`locus_genbank`).
    renamed: int = 0


def _read_locus(text: str, accession: str, length: int | None) -> Any:
    """The one record of ``text``, checked to be ``accession`` (and ``length`` bases long when ``length`` is given)."""
    record = SeqIO.read(io.StringIO(text), "genbank")
    asked = accession if "." in accession else None
    if (asked is not None and record.id != asked) or record.id.split(".")[0] != accession.split(".")[0]:
        raise NuccoreError(f"NCBI returned {record.id}, not {accession}")
    if length is not None and len(record.seq) != length:
        raise NuccoreError(f"{accession}: the locus holds {len(record.seq)} bases, not the {length} the entry's coordinates span")
    return record


def _alternative_start_only(feature: Any, parent: Any, recorded: str, derived: str) -> bool:
    """The recorded ``/translation`` and the derived one differ only in the first residue, which the record writes ``M`` because
    the CDS starts with one of its genetic code's alternative start codons (``TTG``, ``CTG``, ``ATT`` ... read as ``M`` by the
    convention GenBank and the MIBiG protein FASTA follow), where a plain translation reads ``L``, ``I``, ``V``."""
    if not (recorded and derived and recorded[0] == "M" and recorded[1:] == derived[1:]):
        return False
    try:
        codon_start = int(feature.qualifiers.get("codon_start", ["1"])[0])
        codon = str(feature.extract(parent)[codon_start - 1 : codon_start + 2]).upper()
        table = str(feature.qualifiers.get("transl_table", ["1"])[0])
        genetic_code = CodonTable.unambiguous_dna_by_id[int(table)] if table.isdigit() else CodonTable.unambiguous_dna_by_name[table]
    except (KeyError, ValueError, TypeError):
        return False
    return codon in genetic_code.start_codons


def _cut_by_window(location: Any, length: int) -> bool:
    """A fuzzy end of ``location`` lies on the edge of the fetched window: NCBI marks a feature that ``seq_start`` / ``seq_stop``
    cut that way (``<1`` or ``>length``), and the record's own partial features there cannot be told from it."""
    return any(
        (isinstance(part.start, BeforePosition) and int(part.start) == 0) or (isinstance(part.end, AfterPosition) and int(part.end) == length)
        for part in location.parts
    )


def _locus_cds(record: Any, left_out: dict[str, int], knownclusterblast: bool = False, windowed: bool = False) -> list[tuple[Any, LocusProtein]]:
    """The CDS features of ``record`` that give a protein, each with it, in the record's order; the others are counted in
    ``left_out`` by the reason.

    The reference proteins of ``refhits`` (T491, the default) are strict: a CDS wholly inside the locus, translated from the
    nucleotides and equal to the record's own ``/translation``. ``knownclusterblast`` (T536) follows what MIBiG 4.0's GenBank files
    (antiSMASH-annotated regions of NCBI records, the files antiSMASH's released ``kcb_4.0`` was built from) hold, measured on 60
    entries that have both: a CDS cut by the locus boundary or fuzzy in the record itself (``<`` / ``>``) and a pseudo CDS are
    kept with the record's own ``/translation`` (a partial CDS cannot be translated from the nucleotides in hand), except, in a
    fetched window (``windowed``), a feature with a fuzzy end on the window's edge, which the window may have cut (a gene mostly
    outside the locus); a translation that differs from the derived one only by an ``M`` for an alternative start codon is the
    record's, and a CDS with no ``/translation`` takes the derived one (antiSMASH translates such a CDS itself)."""

    def skip(reason: str) -> None:
        left_out[reason] = left_out.get(reason, 0) + 1

    found: list[tuple[Any, LocusProtein]] = []
    for feature in record.features:
        if feature.type != "CDS":
            continue
        cut = _is_cut(feature.location)
        pseudo = feature_is_pseudo(feature)
        recorded_text = _first(feature, "translation")
        recorded = "".join(recorded_text.split()).upper() if recorded_text else None
        if not knownclusterblast:
            if cut:
                skip("CDS cut by the locus boundary")
                continue
            if pseudo:
                skip("pseudo CDS")
                continue
        if knownclusterblast and cut:
            if windowed and _cut_by_window(feature.location, len(record.seq)):
                skip("CDS cut by the locus boundary")
                continue
            if not recorded:
                skip("partial CDS with no /translation")
                continue
            protein: str | None = recorded
        else:
            protein, why = derive_cds_translation(feature, record.seq)
            if protein is None and not (knownclusterblast and recorded):
                skip(f"no translation ({why})")
                continue
            if recorded is not None and recorded != protein:
                if knownclusterblast and (protein is None or _alternative_start_only(feature, record.seq, recorded, protein)):
                    protein = recorded
                else:
                    skip("translation differs from the record's /translation")
                    continue
        assert protein is not None
        protein_id, locus_tag, gene = _first(feature, "protein_id"), _first(feature, "locus_tag"), _first(feature, "gene")
        gene_id = locus_tag or gene or protein_id
        if gene_id is None:
            skip("CDS with no locus_tag, gene or protein_id")
            continue
        found.append(
            (
                feature,
                LocusProtein(
                    protein_id=protein_id,
                    gene_id=gene_id,
                    gene_name=gene,
                    product=_first(feature, "product"),
                    sequence=protein,
                    start=int(feature.location.start) + 1,
                    end=int(feature.location.end),
                    strand=int(feature.location.strand or 0),
                ),
            )
        )
    return found


def locus_proteins(text: str, accession: str, length: int | None = None) -> LocusRecord:
    """The proteins of the CDS features of one GenBank record.

    ``accession`` is what the entry names: an ``accession.version`` the record must be (its VERSION line), or a bare accession
    (MIBiG 5.0rc1 names some that way), for which NCBI serves the latest version and the record's own version is returned.
    ``length`` is the number of bases a locus fetched with ``seq_start`` / ``seq_stop`` must hold (``None``: the whole record,
    whatever its length). A record that is not that one, or has no sequence, is a :class:`NuccoreError`: nothing is guessed."""
    record = _read_locus(text, accession, length)
    left_out: dict[str, int] = {}
    found = _locus_cds(record, left_out)
    return LocusRecord(record.id, tuple(protein for _, protein in found), left_out)


def locus_genbank(text: str, accession: str, length: int | None, name: str) -> tuple[str, LocusRecord]:
    """The GenBank text of a locus as the KnownClusterBlast builder reads it (T536), and what :func:`locus_proteins` gives.

    Data preparation, not an algorithm of the builder: the record is renamed ``name`` (the MIBiG entry, as the builder's
    ``<entry>.gbk`` is) and keeps, in the order of their position, only the CDS features :func:`locus_proteins` keeps (wholly
    inside the locus, translated and checked against the record's own ``/translation``), each with the qualifiers the builder
    reads (``gene``, ``locus_tag``, ``protein_id``, ``product``, ``translation``) and its location as NCBI gave it."""
    record = _read_locus(text, accession, length)
    left_out: dict[str, int] = {}
    found = sorted(_locus_cds(record, left_out, knownclusterblast=True, windowed=length is not None), key=lambda pair: (pair[1].start, pair[1].end))
    cut = SeqRecord(record.seq, id=name, name=name, description=f"{name}: {record.id} {record.description}".strip())
    cut.annotations["molecule_type"] = "DNA"
    seen: dict[str, int] = {}
    renamed = 0
    for feature, protein in found:
        qualifiers = {key: [str(feature.qualifiers[key][0])] for key in ("gene", "locus_tag", "protein_id", "product") if feature.qualifiers.get(key)}
        qualifiers["translation"] = [protein.sequence]
        # antiSMASH's own loader of the reference proteins (clusterblast/core.py load_reference_proteins) needs one locus tag per
        # protein of a cluster, and MIBiG's files give the later CDS of a repeated tag ``<tag>_rename<N>`` (alternative isoforms of
        # one gene: records of Fusarium, Arabidopsis, Talaromyces ...), the first keeping the tag
        tag = qualifiers.get("locus_tag", qualifiers.get("protein_id", qualifiers.get("gene", [""])))[0]
        if tag in seen:
            seen[tag] += 1
            qualifiers["locus_tag"] = [f"{qualifiers.get('locus_tag', [tag])[0]}_rename{seen[tag] - 1}"]
            renamed += 1
        else:
            seen[tag] = 1
        cut.features.append(SeqFeature(feature.location, type="CDS", qualifiers=qualifiers))
    handle = io.StringIO()
    SeqIO.write(cut, handle, "genbank")
    return handle.getvalue(), LocusRecord(record.id, tuple(protein for _, protein in found), left_out, renamed)
