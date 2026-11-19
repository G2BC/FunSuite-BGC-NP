// The drawing of a predicted scaffold (`utils/predictedStructure.ts`): RAIChU's own file begins with an XML declaration and a doctype before the `<svg`
// element, so a reader that wanted `<svg` first drew no predicted scaffold on any real result (found by T805 on the Fusarium avenaceum run, carried into
// the M2 branch). The markup below is the head of a real RAIChU drawing of that run (`e_step3_chemical_structure/raichu/BGC_031_JABCRA010000002.1_raichu_product.svg`), closed after its root element.
import { describe, it } from 'node:test';
import assert from 'node:assert';

import { predictedStructure } from '../utils/predictedStructure.ts';

const RAICHU_HEAD = '<?xml version="1.0" encoding="utf-8" standalone="no"?>\n<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN"\n  "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">\n<svg xmlns:xlink="http://www.w3.org/1999/xlink" width="237.6pt" height="366.992231pt" viewBox="0 0 237.6 366.992231" xmlns="http://www.w3.org/2000/svg"></svg>';

const cluster = (svg) => ({ structure_prediction: { predicted_structure_smiles: 'CC(N)C(=O)O', raichu_product_svg_content: svg } });

describe('A predicted scaffold keeps its drawing whatever comes before the root element (T805)', () => {
  it('draws RAIChU\'s file with its XML declaration and doctype', () => {
    assert.strictEqual(predictedStructure(cluster(RAICHU_HEAD))?.drawing, RAICHU_HEAD);
  });
  it('draws markup that begins with the svg element', () => {
    const bare = '<svg xmlns="http://www.w3.org/2000/svg"></svg>';
    assert.strictEqual(predictedStructure(cluster(bare))?.drawing, bare);
  });
  it('refuses markup whose root is not an svg element', () => {
    assert.strictEqual(predictedStructure(cluster('<?xml version="1.0"?>\n<html><svg></svg></html>'))?.drawing, null);
    assert.strictEqual(predictedStructure(cluster('<script>alert(1)</script><svg></svg>'))?.drawing, null);
  });
});
