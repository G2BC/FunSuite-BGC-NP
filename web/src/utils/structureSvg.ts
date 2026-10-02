/**
 * The structure drawings of Step 2 are matplotlib SVG written by RAIChU / PIKAChU, and the backend wraps every atom label in
 * `<a xlink:href="N_7" target="_blank">` (an atom id for an interactive viewer). In this app those links go nowhere (`/N_7`),
 * have no accessible name and each one is a Tab stop with a 2 px outline around a 3-10 px glyph: 148 of them across the pages of
 * the demo sample, tiny rings drawn over the artwork that read below 3:1 where they cross a bond or reach the edge of the
 * `<svg>` (T173). The drawing is a picture, so the anchors become plain groups before it is injected: nothing is drawn
 * differently, nothing is a stop, and the SVG that is downloaded stays the file the backend wrote.
 */
export function withoutAtomLinks(svg: string): string {
  // `<a\b` is the element only: `<animate>`, `<altGlyph>` and the like have no word boundary after the `a`.
  return svg.replace(/<a\b[^>]*>/g, '<g>').replace(/<\/a>/g, '</g>');
}
