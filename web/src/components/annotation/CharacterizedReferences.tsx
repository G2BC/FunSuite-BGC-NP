import React from 'react';
import type { CharacterizedReferenceView } from '../../utils/annotationRecord';

/**
 * The sources that record a gene as a characterized gene of the same species (T782; rule BA-42, data dictionary 8.B5), each with its own gene symbol and product:
 * Swiss-Prot Fungi first, then FunBGCs. The view is `geneCharacterizedReferences()` of `utils/annotationRecord.ts`, the one reader of the report's fields. The product
 * is printed as the source records it (the reference genome's locus tag, when it has one, is named beside it); a gene symbol is a gene's name, so it is written in italics.
 * Which entry gave the gene's symbol and which its product is said in the last column. Drawn only for a gene that has a source: a table never stands empty.
 */
export const CharacterizedReferences: React.FC<{ references: CharacterizedReferenceView[]; locusTag: string }> = ({ references, locusTag }) => {
  if (references.length === 0) return null;
  return (
    <div
      role="region"
      aria-label={`Characterized gene sources of ${locusTag}`}
      tabIndex={0}
      className="overflow-x-auto rounded-md border border-slate-200 dark:border-slate-700 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
    >
      <table data-testid="annotation-characterized-references" className="w-full text-left text-xs text-slate-800 dark:text-slate-200">
        <caption className="sr-only">Sources that record {locusTag} as a characterized gene of the same species, each with its own gene symbol and product</caption>
        <thead className="text-caption uppercase tracking-wider text-slate-600 dark:text-slate-400">
          <tr>
            <th scope="col" className="py-1.5 px-2">Source</th>
            <th scope="col" className="py-1.5 px-2">Entry</th>
            <th scope="col" className="py-1.5 px-2">Symbol</th>
            <th scope="col" className="py-1.5 px-2">Product as recorded</th>
            <th scope="col" className="py-1.5 px-2">Identity</th>
            <th scope="col" className="py-1.5 px-2">Coverage</th>
            <th scope="col" className="py-1.5 px-2">Relation</th>
            <th scope="col" className="py-1.5 px-2">Gives</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 align-top">
          {references.map((ref) => (
            <tr key={`${ref.source}:${ref.accession}`}>
              <td className="py-1.5 px-2 font-semibold min-w-[7rem] break-words">
                {ref.sourceWords}
                {ref.release && <span className="block font-normal text-caption text-slate-600 dark:text-slate-400">{ref.release}</span>}
              </td>
              <td className="py-1.5 px-2 font-mono min-w-[7rem] break-words">
                {ref.accession}
                {ref.entry && <span className="block text-caption text-slate-600 dark:text-slate-400">{ref.entry}</span>}
              </td>
              <td className="py-1.5 px-2 min-w-[4.5rem]">{ref.symbol ? <i data-testid="characterized-symbol">{ref.symbol}</i> : null}</td>
              <td className="py-1.5 px-2 min-w-[12rem] break-words">
                {ref.productAsRecorded}
                {ref.referenceLocusTags.length > 0 && (
                  <span className="block text-caption text-slate-600 dark:text-slate-400">Reference genome&apos;s locus tag: {ref.referenceLocusTags.join(', ')}</span>
                )}
              </td>
              <td className="py-1.5 px-2 whitespace-nowrap">{ref.identity}</td>
              <td className="py-1.5 px-2 whitespace-nowrap">{ref.coverage}</td>
              <td className="py-1.5 px-2 whitespace-nowrap">{ref.relation}</td>
              <td className="py-1.5 px-2 min-w-[6rem]">{[ref.givesSymbol ? 'gene symbol' : null, ref.givesProduct ? 'product' : null].filter((value) => value !== null).join(' and ')}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};
