import React, { useEffect, useRef } from 'react';
import { ArrowRight, Dna, Layers, Zap } from 'lucide-react';
import { ADomainFeature } from '../../types/bgc';
import { revealFocused } from '../../utils/focusScroll';
import { FirstDrawableNotes, noteFor, noteName } from '../../utils/firstDrawableCall';
import { ribbonConfidence } from '../../utils/ribbonConfidence';
import { domainSelection, ribbonScore, selectionNoteFor } from '../../utils/substrateSelection';

// Both selection props are required (T175): the page owns the one selected domain and shares it with the domain table, so a
// caller that forgets them fails the type check instead of drawing modules that look clickable and do nothing.
interface AssemblyRibbonProps {
  monomers: string[];
  domains: ADomainFeature[];
  /** The selected domain's id (the page's one selection, shared with `CatalyticDomainTable`), or null. */
  selectedDomainId: string | null;
  onSelectDomain: (domain: ADomainFeature) => void;
  /**
   * How the chain was released, as RAIChU recorded it (`raichu_details.cyclisation_type`, `cyclizationCell`), or null when the record holds
   * none (T430): the end of the chain says nothing of thioesterase release or cyclisation that the record does not.
   */
  release?: string | null;
  /**
   * The A domains whose module took the first call RAIChU can draw and not the tool's top call (`firstDrawableCalls`, T239; an empty
   * map for a record that has none). Required, like `noEngine`: a caller that forgets it fails the type check instead of leaving
   * the module's monomer and the domain table's top call unexplained.
   */
  firstDrawable: FirstDrawableNotes;
}

export const AssemblyRibbon: React.FC<AssemblyRibbonProps> = ({
  monomers,
  domains,
  onSelectDomain,
  selectedDomainId,
  release = null,
  firstDrawable,
}) => {
  // The chain scrolls sideways on a narrow screen. When the selection changes (a table row picked it, or a module), bring the
  // selected module into the scroller's view, sideways only: the page is not scrolled, because a row of the table far below
  // was just clicked and must stay under the pointer. Not at mount: coming back to this tab keeps the chain where it is.
  const scrollerRef = useRef<HTMLDivElement>(null);
  const moduleRefs = useRef(new Map<string, HTMLElement>());
  const shownSelection = useRef(selectedDomainId);
  useEffect(() => {
    if (shownSelection.current === selectedDomainId) return;
    shownSelection.current = selectedDomainId;
    const scroller = scrollerRef.current;
    const node = selectedDomainId ? moduleRefs.current.get(selectedDomainId) : undefined;
    if (!scroller || !node) return;
    // `index.css` positions every scroller, so a module's offsetLeft is measured from the scroller's padding edge.
    const margin = 8;
    const left = node.offsetLeft - margin;
    const right = node.offsetLeft + node.offsetWidth + margin;
    if (left < scroller.scrollLeft) scroller.scrollTo({ left });
    else if (right > scroller.scrollLeft + scroller.clientWidth) scroller.scrollTo({ left: right - scroller.clientWidth });
  }, [selectedDomainId]);

  // No monomer, no ribbon (T430, decision 52): a frame with a sentence in it is not drawn. Why the chain is empty (a route that assembles
  // nothing, a RAIChU that did not run or failed) is a row of the tab's list of tools that gave the cluster nothing.
  if (!monomers || monomers.length === 0) return null;

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <Layers className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
          <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
            Collinear Assembly-Line Ribbon
          </h4>
          <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-cyan-50 dark:bg-cyan-950/60 text-cyan-700 dark:text-cyan-300 border border-cyan-200 dark:border-cyan-800">
            {monomers.length} {monomers.length === 1 ? 'Monomer' : 'Monomers'}
          </span>
        </div>
        {/* What a click does is true: it selects the module and its row of the specificity table below, which holds the
            substrate, confidence, signature code and alternatives, and brings that row into view. The hint is shown only
            while a module can be clicked: with no domain record at all (a RiPP core peptide has monomers and no A/AT
            domain) no module is a control and nothing here promises one. */}
        {domains.length > 0 && (
          <span className="text-xs text-slate-600 dark:text-slate-400">
            Click any module to inspect catalytic specificity
          </span>
        )}
      </div>

      {/* Assembly Flow Chain */}
      <div ref={scrollerRef} className="overflow-x-auto pb-3 pt-1">
        <div className="flex items-center gap-2 min-w-max">
          {/* Start of the chain: a marker, not a result (T430: it claims no loading module the record does not hold) */}
          <div className="flex flex-col items-center px-3 py-2 rounded-xl bg-slate-100 dark:bg-dark-800 border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300">
            <span className="text-caption uppercase tracking-wider text-slate-600 dark:text-slate-400">Start</span>
            <span>Assembly line</span>
          </div>

          <ArrowRight className="w-4 h-4 text-slate-500 dark:text-slate-400 shrink-0" aria-hidden="true" />

          {/* Monomer & Domain Nodes */}
          {monomers.map((monomer, idx) => {
            const domain = domains[idx];
            const moduleNumber = (
              <span className="text-caption font-bold text-slate-500 dark:text-slate-400">#{idx + 1}</span>
            );
            const substrate = (
              <div className="font-mono font-bold text-xs sm:text-sm text-slate-800 dark:text-slate-100 group-hover:text-cyan-700 dark:group-hover:text-cyan-300">
                {monomer}
              </div>
            );
            const arrow = idx < monomers.length - 1 && <ArrowRight className="w-4 h-4 text-cyan-600 shrink-0" />;

            // A module with no domain record (the ribbon has more monomers than `a_domains`: a RiPP core peptide has residues and
            // no A/AT domain at all) has nothing to select, so it is a plain box: no role, no tab stop, no pointer, no hover
            // (card T175). It does not borrow an "A Domain" badge or a `mod_N` locus either: neither was recorded.
            if (!domain) {
              return (
                <React.Fragment key={idx}>
                  <div className="relative flex flex-col items-center p-3 rounded-xl border bg-white dark:bg-dark-950/70 border-slate-200 dark:border-slate-800">
                    <div className="flex items-center gap-1.5 mb-1.5">
                      {moduleNumber}
                      <span className="px-1.5 py-0.5 rounded text-caption font-semibold bg-slate-100 dark:bg-dark-800 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-600">
                        No domain record
                      </span>
                    </div>
                    {substrate}
                  </div>
                  {arrow}
                </React.Fragment>
              );
            }

            // T162: the selected module's cue is its border (cyan-700 / dark cyan-500); the ring-cyan-400/40 halo beside it is
            // decoration. The selection is the page's: a click here or on the table row of the same domain sets it (card T175).
            const isSelected = domain.domain_id === selectedDomainId;
            const select = () => onSelectDomain(domain);
            // The percentage is the domain's call's: shown only beside that call (the monomer may be another predictor's, T238).
            // T453: a domain whose record carries the substrate selection prints the score of the call it was drawn with, typed (a vote
            // fraction is not a percentage, a constant is no score); an older report keeps the percentage it always printed.
            const view = domainSelection(domain);
            const confidence = view === null ? ribbonConfidence(monomer, domain) : null;
            const score = ribbonScore(view, monomer);
            // T239: the monomer printed here is what RAIChU drew. When that is the first drawable call and not the tool's top call,
            // the module says so in the record's words (the table row of the same domain shows the top call). Only while the
            // printed monomer is the call the record says was drawn: the ribbon pairs monomers and domains by position.
            const note = view === null ? noteFor(firstDrawable, domain.domain_id, monomer) : selectionNoteFor(view, monomer);

            return (
              <React.Fragment key={idx}>
                <div
                  ref={(node) => {
                    if (node) moduleRefs.current.set(domain.domain_id, node);
                    else moduleRefs.current.delete(domain.domain_id);
                  }}
                  role="button"
                  tabIndex={0}
                  aria-label={`Module ${idx + 1}: ${domain.domain_type} domain, monomer ${monomer}${note ? `. ${noteName(note)}` : ''}`}
                  aria-current={isSelected ? 'true' : undefined}
                  onClick={select}
                  onFocus={revealFocused}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      select();
                    }
                  }}
                  className={`group relative flex flex-col items-center p-3 rounded-xl border transition-all scroll-m-1.5 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 ${
                    isSelected
                      ? 'bg-cyan-50 dark:bg-cyan-950/80 border-cyan-700 dark:border-cyan-500 shadow-md ring-2 ring-cyan-400/40 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900'
                      : 'bg-white dark:bg-dark-950/70 border-slate-200 dark:border-slate-800 hover:border-cyan-400 dark:hover:border-cyan-600 hover:bg-slate-50 dark:hover:bg-dark-900'
                  }`}
                >
                  {/* Module Number & Type Badge */}
                  <div className="flex items-center gap-1.5 mb-1.5">
                    {moduleNumber}
                    <span
                      className={`px-1.5 py-0.5 rounded text-caption font-bold ${
                        domain.domain_type === 'A'
                          ? 'bg-purple-100 dark:bg-purple-950/80 text-purple-700 dark:text-purple-300 border border-purple-200 dark:border-purple-800'
                          : 'bg-blue-100 dark:bg-blue-950/80 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800'
                      }`}
                    >
                      {domain.domain_type} Domain
                    </span>
                  </div>

                  {/* Monomer Substrate */}
                  {substrate}

                  {/* Locus Tag or Confidence */}
                  <div className="text-caption text-slate-600 dark:text-slate-400 mt-1 flex items-center gap-1 font-mono">
                    <Dna className="w-2.5 h-2.5" />
                    <span>{domain.locus_tag}</span>
                    {confidence !== null && (
                      <span className="text-emerald-700 dark:text-emerald-400 font-semibold ml-1">
                        ({(confidence > 1 ? 1 : confidence * 100).toFixed(0)}%)
                      </span>
                    )}
                    {score !== null && (
                      <span className="text-emerald-700 dark:text-emerald-400 font-semibold ml-1" title={score.meaning ?? undefined}>
                        ({score.text})
                      </span>
                    )}
                  </div>

                  {/* The call this module was drawn with is not the tool's top call (T239): the record's rule and the two calls. */}
                  {note && (
                    <div
                      data-testid="first-drawable-note"
                      className="mt-1.5 max-w-[13rem] text-center text-caption leading-snug text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]"
                    >
                      {note.rule && <div className="font-semibold">{note.rule}</div>}
                      <div>{note.summary}</div>
                    </div>
                  )}
                </div>

                {/* Arrow */}
                {arrow}
              </React.Fragment>
            );
          })}

          <ArrowRight className="w-4 h-4 text-slate-500 dark:text-slate-400 shrink-0" aria-hidden="true" />

          {/* End of the chain: the release RAIChU recorded, else just the end (T430: never a constant "TE / Cyclization") */}
          <div className="flex flex-col items-center px-3 py-2 rounded-xl bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800 text-xs font-semibold text-emerald-700 dark:text-emerald-300">
            <span className="text-caption uppercase tracking-wider text-emerald-700 dark:text-emerald-500">End</span>
            <span className="[overflow-wrap:anywhere] text-center">{release ? `Release: ${release}` : 'Assembly line'}</span>
          </div>
        </div>
      </div>
    </div>
  );
};

