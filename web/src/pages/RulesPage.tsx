import React from 'react';
import { Loader2 } from 'lucide-react';
import { RulesDocumentView } from '../components/rules/RulesDocumentView';
import { sourceWords } from '../utils/rulesDocument';
import { parseRulesRoute, type RulesTarget } from '../utils/rulesRoute';
import { useRulesDocument, type RulesDocumentView as RulesDocumentState } from '../utils/useRulesDocument';

/**
 * The rules page (T772a, `#/rules` and `#/rules?rule=<ID>`): the features and rules document (`docs/features_and_rules.md`) of the version the server runs, so
 * what a page cites by a rule's id (`<RuleLink id="CS-15" />`) is the rule of the code that made the results, with no network but the server's. It needs no
 * dataset and is never blocked by one loading. The page draws the document, or the one sentence of why it cannot (the server's own: a 404 says the document is
 * not part of this installation).
 */
const TITLE = 'Features and Rules';

export const RulesPageBody: React.FC<{ view: RulesDocumentState; target: RulesTarget | null }> = ({ view, target }) => {
  if (view.status === 'ready') {
    return <RulesDocumentView document={view.document} target={target} sourceLine={sourceWords(view.source)} />;
  }
  return (
    <div className="space-y-4">
      <h1 className="text-3xl sm:text-4xl font-extrabold tracking-tight text-slate-900 dark:text-white">{TITLE}</h1>
      {view.status === 'loading' ? (
        <p role="status" className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-400">
          <Loader2 className="w-4 h-4 text-cyan-700 dark:text-cyan-400 animate-spin motion-reduce:animate-none" aria-hidden="true" />
          <span>Loading the document…</span>
        </p>
      ) : (
        <p
          role="alert"
          className="rounded-xl border border-rose-700 dark:border-rose-500 bg-rose-50 dark:bg-rose-950/30 px-3 py-2 text-sm text-rose-900 dark:text-rose-200 [overflow-wrap:anywhere]"
        >
          {view.message}
        </p>
      )}
    </div>
  );
};

export const RulesPage: React.FC<{ route: string }> = ({ route }) => {
  const view = useRulesDocument();
  return (
    <div className="max-w-4xl mx-auto pt-4 pb-16">
      <RulesPageBody view={view} target={parseRulesRoute(route)?.target ?? null} />
    </div>
  );
};
