import React, { useEffect, useState } from 'react';
import { Dna } from 'lucide-react';
import { fetchServerInfo, ServerInfo } from '../../services/api';
import { ANALYSIS_STEPS, GENE_PREDICTION, stepTitle } from '../../utils/steps';

export const Footer: React.FC = () => {
  // The source offer of AGPL-3.0 section 13: the address, version and licence come from the server
  // that serves this page (`GET /api/health`), so `funsuite view --source-url` is what users see.
  const [info, setInfo] = useState<ServerInfo | null>(null);

  useEffect(() => {
    let active = true;
    fetchServerInfo().then((result) => {
      if (active) setInfo(result);
    });
    return () => {
      active = false;
    };
  }, []);

  return (
    <footer className="mt-3 border-t border-slate-200 dark:border-slate-800/80 bg-white/80 dark:bg-dark-950/80 py-3 text-xs text-slate-600 dark:text-slate-400">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-xl bg-cyan-600/10 dark:bg-cyan-600/20 border border-cyan-500/30 flex items-center justify-center shadow-sm">
            <Dna className="w-4 h-4 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
          </div>
          <div>
            <div className="font-semibold text-slate-900 dark:text-slate-200 text-sm">
              FunSuite-BGC-NP
            </div>
            <div className="text-xs text-slate-600 dark:text-slate-400">
              End-to-End Fungal Genome Mining &amp; NP Discovery Platform
            </div>
          </div>
        </div>

        <div className="text-xs text-slate-600 dark:text-slate-400 text-center sm:text-right space-y-1">
          <div className="font-mono">
            {ANALYSIS_STEPS.length} steps &bull; {ANALYSIS_STEPS.map((step) => step.title).join(' · ')} &bull; opt-in: {stepTitle(GENE_PREDICTION)}
          </div>
          {info && (
            <div id="source-offer">
              {info.license ? `Free software, ${info.license}` : 'Free software'} &bull;{' '}
              <a
                href={info.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center min-h-6 px-1 rounded-sm font-semibold underline underline-offset-2 text-cyan-800 hover:text-cyan-950 dark:text-cyan-300 dark:hover:text-cyan-200 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
              >
                Source code
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
              {info.version && (
                <span className="font-mono whitespace-nowrap">
                  {' '}
                  &bull; v{info.version}
                  {info.commit ? ` (${info.commit})` : ''}
                </span>
              )}
            </div>
          )}
        </div>
      </div>
    </footer>
  );
};
