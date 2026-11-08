import { useEffect, useState } from 'react';
import { fetchRulesDocument } from '../services/api';
import { parseDocument, type MarkdownDocument } from './markdownDocument';
import type { RulesDocumentSource } from './rulesDocument';

/**
 * The features and rules document the rules page shows (T772a): one `GET /api/docs/features-and-rules` through `services/api.ts`, read into its tree by
 * `utils/markdownDocument.ts`. Always one view: loading, the server's own sentence when it could not give the document (a 404 says it is not part of this
 * installation), or the document with the code it belongs to. A document that was read stays for the rest of the page's life (it does not change while the
 * server runs), so going from a rule to another page and back asks nothing; a failure is not kept, so the next visit asks again.
 */
export type RulesDocumentView =
  | { status: 'loading' }
  | { status: 'failed'; message: string }
  | { status: 'ready'; document: MarkdownDocument; source: RulesDocumentSource };

const LOADING: RulesDocumentView = { status: 'loading' };

let kept: Extract<RulesDocumentView, { status: 'ready' }> | null = null;

export function useRulesDocument(): RulesDocumentView {
  const [view, setView] = useState<RulesDocumentView>(kept ?? LOADING);
  useEffect(() => {
    if (kept !== null) return undefined;
    const controller = new AbortController();
    fetchRulesDocument(controller.signal).then(
      ({ text, source }) => {
        kept = { status: 'ready', document: parseDocument(text), source };
        setView(kept);
      },
      (error: unknown) => {
        if (controller.signal.aborted) return;
        setView({ status: 'failed', message: error instanceof Error ? error.message : String(error) });
      },
    );
    return () => controller.abort();
  }, []);
  return view;
}
