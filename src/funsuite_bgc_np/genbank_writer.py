"""The GenBank writer of FunSuite's own exports (T217, board decision 84, the user's option A).

Biopython 1.81's ``GenBankWriter`` wraps a feature qualifier at column 80. When no blank lies where the line may be broken it cuts the
value in the middle of a token, and every reader joins the pieces of a qualifier with a blank (Biopython's own parser does, and so does
any reader of the flat file: the INSDC Feature Table definition says only that "Qualifier information that cannot be contained on one line
continues on the following continuation lines as necessary" and gives no rule for a break inside a word, nor a maximum line length). A
consolidated ID such as ``BGC_001_NODE_12_length_123456_cov_45.678901`` (43 characters, a SPAdes scaffold) in ``/standard_name`` came back
as ``'BGC_001_NODE_12_length_123456_cov_45.678901 '``, and a 120-character ID in any qualifier came back with a blank inside it.

:class:`FunSuiteGenBankWriter` changes that one decision. Where Biopython would break a token, this writer leaves the token whole on its
line (a line longer than 80 columns, which Biopython's parser reads back as written) and breaks at the next blank instead; a value with
no blank at all stays on one line. Everything else is Biopython's: a value with a blank inside the break window wraps exactly as before
(``tests/test_genbank_writer.py`` compares the two over a corpus, byte for byte), and ``/translation`` is not touched: its reader
removes every blank (``FeatureValueCleaner``), so the mid-token break at column 80 reads back whole, and it is the form translations
are written in everywhere.

:func:`write_genbank` is ``SeqIO.write(records, target, "genbank")`` with that writer; FunSuite's own exports use it (the consolidated
GenBank and its per-BGC slices, the final output's GenBank, Gene Prediction's GenBank, the per-BGC cut the server serves). The GenBank files
written as another tool's input (BiG-SCAPE's slices of the assembly, CHAMOIS's, icsBGC's) keep Biopython's writer.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import IO

from Bio.File import as_handle
from Bio.SeqIO.InsdcIO import GenBankWriter
from Bio.SeqRecord import SeqRecord

#: The qualifiers whose reader removes every blank when it joins the lines of a value, so that a break inside the token is no change of
#: the value. Biopython's ``FeatureValueCleaner(["translation"])``: they keep Biopython's wrapping.
WHITESPACE_FREE_ON_READ = frozenset({"translation"})


class FunSuiteGenBankWriter(GenBankWriter):
    """Biopython's GenBank writer, but a feature qualifier is never broken in the middle of a token (see the module's text)."""

    def _write_feature_qualifier(self, key, value=None, quote=None):  # noqa: ANN001 - the signature of the method it replaces
        if value is None or key in WHITESPACE_FREE_ON_READ:
            super()._write_feature_qualifier(key, value, quote)
            return
        if type(value) is str:
            value = value.replace('"', '""')  # NCBI says escape " as "" in qualifier values (as Biopython does)
        if quote is None:
            quote = not (isinstance(value, int) or key in self.FTQUAL_NO_QUOTE)
        line = f'{self.QUALIFIER_INDENT_STR}/{key}="{value}"' if quote else f"{self.QUALIFIER_INDENT_STR}/{key}={value}"
        if len(line) <= self.MAX_WIDTH:
            self.handle.write(line + "\n")
            return
        while line.lstrip():
            if len(line) <= self.MAX_WIDTH:
                self.handle.write(line + "\n")
                return
            # Biopython's choice of the place to break: the last blank in columns QUALIFIER_INDENT + 2 .. MAX_WIDTH
            index = next(
                (i for i in range(min(len(line) - 1, self.MAX_WIDTH), self.QUALIFIER_INDENT + 1, -1) if line[i] == " "),
                None,
            )
            if index is None:
                # no blank there: Biopython cuts the token at MAX_WIDTH; here the token stays whole and the line breaks at the next blank
                index = line.find(" ", self.MAX_WIDTH + 1)
                if index == -1:
                    self.handle.write(line + "\n")
                    return
            self.handle.write(line[:index] + "\n")
            line = self.QUALIFIER_INDENT_STR + line[index:].lstrip()


def write_genbank(records: SeqRecord | Iterable[SeqRecord], target: str | Path | IO[str]) -> int:
    """Write ``records`` as GenBank with :class:`FunSuiteGenBankWriter` to ``target`` (a path or an open text handle); the count of records
    written, as ``SeqIO.write`` returns it. Everything but the wrapping of a qualifier that holds a long token is ``SeqIO.write``'s."""
    sequences = [records] if isinstance(records, SeqRecord) else list(records)
    with as_handle(str(target) if isinstance(target, Path) else target, "w") as handle:
        return FunSuiteGenBankWriter(handle).write_file(sequences)
