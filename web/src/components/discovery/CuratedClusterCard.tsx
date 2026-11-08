import React from 'react';
import { ArrowUpRight } from 'lucide-react';
import { CURATED_BADGE_WORDS, drawingMissingWords, type GalleryEntry } from '../../utils/structureGallery';
import { curatedDrawingName } from '../../utils/structureOfRecord';
import { naturalSize, structureImageSrc } from '../../utils/structureSvg';

type CuratedEntry = Extract<GalleryEntry, { kind: 'curated' }>;

/**
 * A cluster whose structure of record is curated, in the Chemical Structure page's gallery (T768, the review of 2026-11-08): its curated compounds with a structure,
 * drawn from the join (PIKAChU's drawing the server embedded, shown as an `<img>` like every structure drawing, T246), each under its name and formula. The badge says whose
 * structure it is (S1 the compound set of the same cluster, S2 an analogue) and the join's reason is its tooltip; the cluster id is a real button to its page.
 * Chemical Structure's own prediction of a cluster like this is a benchmark: it is not drawn here (it is on the cluster's page).
 */
export const CuratedClusterCard: React.FC<{ entry: CuratedEntry; onInspectBgc: (id: string) => void }> = ({ entry, onInspectBgc }) => {
  const { bgc, record } = entry;
  const basis = record.basis === 'curated_analogue' ? 'curated_analogue' : 'curated';
  return (
    <article
      data-testid="gallery-curated-card"
      aria-label={`Curated compounds of cluster ${bgc.consolidated_id}`}
      className={`rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 space-y-3 ${record.structures.length > 1 ? 'md:col-span-2 lg:col-span-3' : ''}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <div className="min-w-0">
          <button
            type="button"
            onClick={() => onInspectBgc(bgc.consolidated_id)}
            aria-label={`Inspect cluster ${bgc.consolidated_id}`}
            className="group inline-flex items-center gap-1 rounded font-mono text-xs font-bold text-cyan-700 dark:text-cyan-300 hover:underline cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none [overflow-wrap:anywhere]"
          >
            <span>{bgc.consolidated_id}</span>
            <ArrowUpRight className="w-4 h-4 shrink-0" aria-hidden="true" />
          </button>
          <span className="block text-caption font-medium text-slate-600 dark:text-slate-400">{bgc.scaffold}</span>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <span
            title={record.reason}
            data-testid="gallery-curated-badge"
            className="px-2 py-0.5 rounded-md bg-cyan-50 dark:bg-cyan-950/60 border border-cyan-700 dark:border-cyan-500 text-caption font-bold text-cyan-900 dark:text-cyan-200"
          >
            {CURATED_BADGE_WORDS[basis]}
          </span>
          <span className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-dark-800 border border-slate-200 dark:border-slate-700 text-caption font-bold text-slate-800 dark:text-slate-300">
            {bgc.consensus_class}
          </span>
        </div>
      </div>

      <ul className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 list-none p-0 m-0">
        {record.structures.map((structure) => {
          const { drawing } = structure;
          const markup = drawing.state === 'drawn' ? drawing.markup : null;
          return (
            <li key={structure.key} className="min-w-0">
              <figure className="m-0 h-full flex flex-col gap-1.5" data-testid="gallery-curated-compound">
                <div className="grow rounded-xl bg-slate-50/80 dark:bg-dark-950/60 border border-slate-100 dark:border-slate-800/80 p-3 flex items-center justify-center overflow-hidden min-h-24">
                  {markup !== null ? (
                    <img
                      src={structureImageSrc(markup)}
                      alt={curatedDrawingName(structure.name, structure.smiles)}
                      draggable={false}
                      style={naturalSize(markup) ?? undefined}
                      className="block max-w-full object-contain dark:filter dark:invert dark:hue-rotate-180"
                    />
                  ) : (
                    <p data-testid="gallery-diagram-missing" className="text-caption text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
                      {(drawing.state !== 'drawn' && drawingMissingWords(drawing)) || <span className="font-mono">{structure.smiles}</span>}
                    </p>
                  )}
                </div>
                <figcaption className="text-xs [overflow-wrap:anywhere]">
                  <span className="font-semibold text-slate-900 dark:text-slate-100">{structure.name}</span>
                  {structure.formula && <span className="ml-2 font-mono text-slate-700 dark:text-slate-300">{structure.formula}</span>}
                </figcaption>
              </figure>
            </li>
          );
        })}
      </ul>
    </article>
  );
};
