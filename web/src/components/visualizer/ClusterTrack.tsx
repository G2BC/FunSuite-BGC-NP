import React, { useEffect, useRef } from 'react';
import type { ConsolidatedBGC, GeneFeature } from '../../types/bgc';
import { ClusterGeneStrip } from './ClusterGeneStrip';
import { GenomicTrackCanvas } from './GenomicTrackCanvas';
import { useViewChoices } from '../../utils/useViewChoices';
import { isPlainLeftClick } from '../../utils/openBgc';
import type { ClickLike } from '../../utils/openBgc';

/**
 * The track of a cluster page (T798, `docs/redesign/proposal.md` §6.12, default 12): a ONE-ROW GENE STRIP by default and, when the person asks (`Show the full track`), today's three-track figure,
 * unchanged. The choice is the person's and stays as made while the page stays (another cluster, another view of the cluster: the track's Left and Right keys go to the next cluster with the figure
 * still open); it ends with the page. The full figure keeps every rule it has: its keys act only while the focus is in its card, its canvas is as wide as its card and it exports at its reference
 * frame; it is not mounted while the strip is shown, so its window key listener does not exist then. The toggle button is replaced by the other state's, so the focus is put where the person's click
 * left it: the card of the full track (its keys), or the strip's button.
 */
export const ClusterTrack: React.FC<{
  bgc: ConsolidatedBGC;
  selectedGene: GeneFeature | null;
  onSelectGene: (gene: GeneFeature) => void;
  onPrevBgc?: () => void;
  onNextBgc?: () => void;
}> = ({ bgc, selectedGene, onSelectGene, onPrevBgc, onNextBgc }) => {
  // The track shown is the address's `track` (T799): `?track=full` is the three-track figure, none is the strip. A link with the choice opens on it, a reload keeps it, and Back steps
  // through it. The links of the context bar and the view menu carry it to another cluster or another view (`utils/viewRoute.ts` `carriedQuery`).
  const { choice, hrefWith } = useViewChoices();
  const full = choice('track') === 'full';
  // Set by a click on either link, never by an address: the focus moves only when the person's own click removed the control that held it (Back and Forward leave the focus where it was).
  const toggledByPerson = useRef(false);
  const movedFocus = toggledByPerson.current;
  useEffect(() => {
    toggledByPerson.current = false;
  }, [full]);
  // (a click with Ctrl or Cmd opens the choice in another tab and changes nothing here)
  const asked = (event: ClickLike) => {
    if (isPlainLeftClick(event)) toggledByPerson.current = true;
  };
  if (full) {
    return (
      <GenomicTrackCanvas
        bgc={bgc}
        selectedGene={selectedGene}
        onSelectGene={onSelectGene}
        onPrevBgc={onPrevBgc}
        onNextBgc={onNextBgc}
        showStrip={{ href: hrefWith({ track: null }), onClick: asked }}
        focusOnMount={movedFocus}
      />
    );
  }
  return <ClusterGeneStrip bgc={bgc} selectedGene={selectedGene} showFullHref={hrefWith({ track: 'full' })} onShowFull={asked} focusButtonOnMount={movedFocus} />;
};
