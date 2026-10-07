// T187: the size of an SVG text in a figure that is scaled to its container, as pure functions (the scale in, drawing units out),
// so the 12.33 px floor of AGENTS.md is checked on what the screen shows and not on an attribute.
import { describe, it } from 'node:test';
import assert from 'node:assert';

import {
  MONO_ADVANCE_EM,
  SVG_HALO_PX,
  SVG_LINE_EM,
  SVG_TEXT_PX,
  monoTextBox,
  renderedTextPx,
  svgTextMetrics,
} from '../utils/svgText.ts';

const close = (a, b, message, tolerance = 1e-9) => assert.ok(Math.abs(a - b) < tolerance, `${message}: ${a} vs ${b}`);

// The scales the GCF network was measured at (headless Chrome 154, 1100-unit viewBox in `width="100%"`): 1280, 1024, 768, 390 and
// 320 px windows, the zoom range of the figure (0.5 to 3 times the first) and a figure drawn at its own size.
const SCALES = [0.2455, 0.2709, 0.5, 0.684, 0.8905, 1, 1.5, 2.7, 3];

describe('a text keeps its size in CSS px whatever the scale of the figure (T187)', () => {
  it('draws the font at 12.33 CSS px at every scale: the fontSize in units times the scale is the floor', () => {
    assert.strictEqual(SVG_TEXT_PX, 12.33, 'AGENTS.md: the floor of SVG text (--fs-caption)');
    for (const scale of SCALES) {
      const metrics = svgTextMetrics(scale);
      close(renderedTextPx(metrics.fontSize, scale), 12.33, `scale ${scale}`);
      close(metrics.unitsPerPx * scale, 1, `unitsPerPx at ${scale}`);
    }
  });

  it('is what the attribute written in drawing units was not: 12.33 units read 3.34 px at 390 px and 10.99 px at 1280 px', () => {
    // the numbers of card T187, measured on the base build
    close(renderedTextPx(12.33, 0.2709), 3.34, 'the old attribute at 390 px', 0.01);
    close(renderedTextPx(12.33, 0.8905), 10.98, 'the old attribute at 1280 px', 0.01);
    for (const scale of [0.2709, 0.8905]) assert.ok(renderedTextPx(12.33, scale) < SVG_TEXT_PX, `a bare 12.33 is under the floor at ${scale}`);
    // and a font written in units at the scale of the figure is never under it
    for (const scale of SCALES) assert.ok(renderedTextPx(svgTextMetrics(scale).fontSize, scale) >= SVG_TEXT_PX - 1e-9);
  });

  it('writes every other size of a label (the advance, the line, the halo) in CSS px too', () => {
    assert.strictEqual(MONO_ADVANCE_EM, 0.6, 'JetBrains Mono, Menlo and Courier New advance 0.6 em (measured: 9 characters read 66.59 px at 12.33 px)');
    assert.strictEqual(SVG_LINE_EM, 1.2);
    assert.strictEqual(SVG_HALO_PX, 3);
    for (const scale of SCALES) {
      const m = svgTextMetrics(scale);
      close(m.charWidth * scale, 12.33 * 0.6, `advance at ${scale}`);
      close(m.lineHeight * scale, 12.33 * 1.2, `line at ${scale}`);
      close(m.halo * scale, 3, `halo at ${scale}`);
    }
  });

  it('never draws below the floor, and a larger text (a title) keeps its own size', () => {
    close(svgTextMetrics(0.5, 8).fontSize * 0.5, 12.33, 'asked for 8 px');
    close(svgTextMetrics(0.5, 0).fontSize * 0.5, 12.33, 'asked for 0 px');
    close(svgTextMetrics(0.5, 15.33).fontSize * 0.5, 15.33, 'a 15.33 px text');
    close(svgTextMetrics(2, 14.33).charWidth * 2, 14.33 * 0.6, 'its advance follows');
  });

  it('reads a scale that is not a positive number (a figure not measured yet) as 1, never as NaN or infinity', () => {
    for (const scale of [0, -1, NaN, Infinity, -Infinity]) {
      const m = svgTextMetrics(scale);
      close(m.fontSize, 12.33, `scale ${scale}`);
      assert.ok([m.fontSize, m.charWidth, m.lineHeight, m.halo, m.unitsPerPx].every(Number.isFinite), `finite at ${scale}`);
    }
  });

  it('boxes a one-line monospace text from its characters (code points), its line and its halo', () => {
    const m = svgTextMetrics(0.2709);
    const box = monoTextBox('FAM_00008', m);
    close(box.width * 0.2709, 9 * 12.33 * 0.6 + 3, 'width in px: nine advances and the halo');
    close(box.height * 0.2709, 12.33 * 1.2 + 3, 'height in px: the line and the halo');
    // a code point outside the BMP is one character, not two
    close(monoTextBox('a\u{1F9EC}', m).width, 2 * m.charWidth + m.halo, 'two code points');
    close(monoTextBox('', m).width, m.halo, 'an empty text is its halo');
  });

  it('grows the box with the zoom the way the figure does: a label that fits in px at one scale fits at every scale', () => {
    // the box in CSS px does not depend on the scale: that is the point of writing it in px
    const px = (scale) => { const b = monoTextBox('BGC_003_NC_007199.1', svgTextMetrics(scale)); return [b.width * scale, b.height * scale]; };
    const ref = px(1);
    for (const scale of SCALES) {
      const [w, h] = px(scale);
      close(w, ref[0], `width in px at ${scale}`);
      close(h, ref[1], `height in px at ${scale}`);
    }
  });
});
