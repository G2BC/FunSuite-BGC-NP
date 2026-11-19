import React, { useRef, useState } from 'react';
import type { ConsolidatedBGC, GeneFeature } from '../../types/bgc';
import { ClusterGeneStrip } from './ClusterGeneStrip';
import { GenomicTrackCanvas } from './GenomicTrackCanvas';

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
  const [full, setFull] = useState(false);
  // Set by a click on either button, never by the first render: the focus moves only when the person's own action removed the button that held it.
  const toggledByPerson = useRef(false);
  const toggle = (next: boolean) => {
    toggledByPerson.current = true;
    setFull(next);
  };
  if (full) {
    return (
      <GenomicTrackCanvas
        bgc={bgc}
        selectedGene={selectedGene}
        onSelectGene={onSelectGene}
        onPrevBgc={onPrevBgc}
        onNextBgc={onNextBgc}
        onShowStrip={() => toggle(false)}
        focusOnMount={toggledByPerson.current}
      />
    );
  }
  return <ClusterGeneStrip bgc={bgc} selectedGene={selectedGene} onShowFull={() => toggle(true)} focusButtonOnMount={toggledByPerson.current} />;
};
