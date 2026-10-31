import React from 'react';
import {
  CURATED_DRAWING_NOT_EMBEDDED,
  CURATED_DRAWING_NOT_RECORDED,
  curatedDrawingCaption,
  curatedDrawingName,
  type CuratedStructureView,
} from '../../utils/structureOfRecord';
import { drawingBox, structureImageSrc } from '../../utils/structureSvg';

/**
 * PIKAChU's drawing of one curated structure (T618), as the join made it and the server embedded it. It follows the hint drawing (T245, T246): an `<img>` through
 * `structureImageSrc`, never markup injected into the page (an SVG image runs no script and fetches nothing), at its own size with its smallest text at the 12.33 px floor
 * (`drawingBox`) in a labelled scroll region (T154), inverted in the dark theme like the other drawings. A structure with no drawing says why in the join's own words (a
 * wildcard atom is a fragment, T113; a SMILES PIKAChU cannot parse), so no empty frame is drawn (decision 52); its SMILES stays as text in the card either way.
 */
export const CuratedDrawing: React.FC<{ structure: CuratedStructureView }> = ({ structure }) => {
  const { drawing } = structure;
  if (drawing.state === 'drawn') {
    const { markup } = drawing;
    const box = drawingBox(markup);
    return (
      <figure className="m-0 space-y-1" data-testid="curated-drawing">
        <div
          role="region"
          aria-label={`Drawing of ${structure.name}`}
          tabIndex={0}
          className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900 p-2 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
        >
          <img
            src={structureImageSrc(markup)}
            alt={curatedDrawingName(structure.name, structure.smiles)}
            data-testid="curated-drawing-image"
            draggable={false}
            style={box ? { width: box.width, height: box.height } : undefined}
            className="block max-w-none dark:filter dark:invert dark:hue-rotate-180"
          />
        </div>
        <figcaption className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">{curatedDrawingCaption(drawing.method)}</figcaption>
      </figure>
    );
  }
  const words =
    drawing.state === 'not_drawn' ? `No drawing: ${drawing.reason}.` : drawing.state === 'not_embedded' ? CURATED_DRAWING_NOT_EMBEDDED(drawing.file) : CURATED_DRAWING_NOT_RECORDED;
  return (
    <p data-testid="curated-drawing-none" className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
      {words}
    </p>
  );
};
