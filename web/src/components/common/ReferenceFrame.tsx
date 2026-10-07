import React, { useMemo, useRef, useState } from 'react';
import type { CSSProperties, ReactNode, RefObject } from 'react';
import { createPortal, flushSync } from 'react-dom';

/**
 * What `ExportButton` needs of a figure that is exported at a reference frame instead of as the window shows it (T202,
 * `utils/exportFrame`). `enter()` mounts the figure's reference instance and returns its SVG; `release()` unmounts it. The caller
 * pairs them in a try / finally and reads the SVG between them, in the same synchronous task.
 */
export interface ReferenceFrameControl {
  enter: () => SVGSVGElement;
  release: () => void;
}

export interface ReferenceFrame {
  /** True while the reference instance is mounted: the figure draws it into a `<ReferenceHost>` then, and only then. */
  active: boolean;
  /** Goes on the SVG of the reference instance, and on nothing else. */
  svgRef: RefObject<SVGSVGElement>;
  /** Given to the figure's `ExportButton` (`referenceFrame={reference.control}`). */
  control: ReferenceFrameControl;
}

/**
 * The state behind a figure's reference instance. `flushSync` makes the figure render the instance NOW, inside the click that asked for
 * the export, so the exporter reads it before the browser has had a turn to paint (and `release()` removes it in the same task): no frame
 * ever shows it, the live SVG is not touched (React only adds and removes the instance's subtree, beside it), and none of the figure's
 * effects run again, because nothing they depend on changes. A reference instance that did not mount is an error, never a silent export of
 * the live figure at the window's scale.
 */
export function useReferenceFrame(): ReferenceFrame {
  const [active, setActive] = useState(false);
  const svgRef = useRef<SVGSVGElement>(null);
  const control = useMemo<ReferenceFrameControl>(
    () => ({
      enter: () => {
        flushSync(() => setActive(true));
        const svg = svgRef.current;
        if (!svg) {
          flushSync(() => setActive(false));
          throw new Error('The figure could not be drawn at its reference scale, so nothing was exported.');
        }
        return svg;
      },
      release: () => {
        flushSync(() => setActive(false));
      },
    }),
    []
  );
  return { active, svgRef, control };
}

// Out of sight and out of the way for the instant it exists: fixed, far left of the viewport, with no pointer events, no weight in the page's
// layout (a fixed box is out of flow) and no part in the accessibility tree. It must NOT be `visibility: hidden`, `display: none` or
// transparent: the exporter measures what the figure draws (`drawnTextExtent`) and reads the computed styles of its shapes, and a figure
// that is not rendered has neither.
const HOST_STYLE: CSSProperties = {
  position: 'fixed',
  top: 0,
  left: -100000,
  width: 'max-content',
  pointerEvents: 'none',
};

/** Where a figure's reference instance is drawn, while it is active: a `<body>` child that is never visible. */
export const ReferenceHost: React.FC<{ active: boolean; children: ReactNode }> = ({ active, children }) => {
  if (!active) return null;
  return createPortal(
    <div data-export-reference="" aria-hidden="true" ref={(host) => host?.setAttribute('inert', '')} style={HOST_STYLE}>
      {children}
    </div>,
    document.body
  );
};
