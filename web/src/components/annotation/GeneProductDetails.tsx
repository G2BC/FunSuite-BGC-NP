import React from 'react';
import { ClipboardList } from 'lucide-react';
import {
  PREDICTED_BESIDE_WORDS,
  PREDICTED_SAME_WORDS,
  type GeneProductView,
} from '../../utils/annotationRecord';

/**
 * Where a gene's product comes from, and the name FunSuite predicts beside it (T509; spec section 29, data dictionary 8.B). The view is
 * `geneProduct()` of `utils/annotationRecord.ts`, the one reader of the product fields: this component words nothing itself, it prints the
 * view's sentences. A gene whose summary records no product (BGC Annotate has none, or its report was written before T475) is
 * `not_recorded`, and nothing is drawn for it: its product is the input file's label, as the views always showed it.
 *
 * - The product is the input file's own when the input annotated the gene (an identity label, unchanged), FunSuite's when a rung of its
 *   naming rule named it, and FunSuite's placeholder when nothing did: the source is said in words, never by colour alone.
 * - A predicted name beside an input-kept product is labelled as a prediction; it never replaces the input's product.
 * - `onShowEvidence` (the gene panel) is the way to the rows the name rests on: the evidence drawer of the BGC Annotate tab lists them.
 */
export const GeneProductDetails: React.FC<{ view: GeneProductView; onShowEvidence?: () => void }> = ({ view, onShowEvidence }) => {
  if (view.state !== 'recorded') return null;
  const predicted = view.predicted;
  const beside = predicted !== null && predicted.relation !== 'is_product';
  const hasRows = predicted !== null && predicted.evidenceIds.length > 0;
  return (
    <div data-testid="gene-product-details" className="space-y-1.5 text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
      <p data-testid="gene-product-source-words">
        <span className="font-semibold text-slate-800 dark:text-slate-200">Product source:</span> {view.sourceWords}
      </p>
      {view.inputWords !== null && <p data-testid="gene-product-input-words">{view.inputWords}</p>}
      {predicted !== null && beside && (
        <p data-testid="gene-product-predicted">
          <span className="font-semibold text-slate-800 dark:text-slate-200">
            {predicted.relation === 'same_as_input' ? PREDICTED_SAME_WORDS : PREDICTED_BESIDE_WORDS}:
          </span>{' '}
          <span className="font-medium text-slate-900 dark:text-slate-100">{predicted.name}</span>
          <span className="block text-caption text-slate-600 dark:text-slate-400">{predicted.words}</span>
        </p>
      )}
      {view.predictedNone !== null && <p data-testid="gene-product-predicted-none">{view.predictedNone}</p>}
      {onShowEvidence && hasRows && (
        <button
          type="button"
          onClick={onShowEvidence}
          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold bg-slate-100 dark:bg-dark-800 hover:bg-slate-200 dark:hover:bg-dark-700 text-slate-800 dark:text-slate-200 border border-slate-300 dark:border-slate-600 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
        >
          <ClipboardList className="w-3.5 h-3.5" aria-hidden="true" />
          <span>Show the rows behind this name on the BGC Annotate tab</span>
        </button>
      )}
    </div>
  );
};
