import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as heading from '../utils/clusterHeading.ts';
import * as colours from '../utils/colorScales.ts';

// T798 (`docs/redesign/proposal.md` §6.2, mock-up `a1`): the heading of a cluster page is drawn once, from the report. This file runs `utils/clusterHeading.ts` over the real BGCs of
// `evidenceTier.records.json` (Af293 and one Starship: a three-type tier, a two-type tier, a report written before the evidence tier, a whole-sequence BGC) and `wholeSequence.records.json`
// (the real whole-sequence BGC of a Starship), with a few DERIVED variants marked as such (a gene list, a class the palette does not hold, a report that records no tier).

const here = path.dirname(fileURLToPath(import.meta.url));
const TIERS = JSON.parse(fs.readFileSync(path.join(here, 'evidenceTier.records.json'), 'utf-8'));
const WHOLE = JSON.parse(fs.readFileSync(path.join(here, 'wholeSequence.records.json'), 'utf-8')).whole;
const clone = (value) => JSON.parse(JSON.stringify(value));
const withGenes = (bgc, count) => ({ ...clone(bgc), genes: Array.from({ length: count }, (_, i) => ({ locus_tag: `g${i}`, start: bgc.max_start + i, end: bgc.max_start + i + 1, strand: 1 })) });

function battery(m) {
  const found = [];
  const check = (ok, what) => {
    if (!ok) found.push(what);
  };

  // a three-type evidence tier of a PKS cluster of Af293: the code as recorded, how it was counted, the class and its swatch, the place with its length, the genes
  const three = m.clusterHeadingView(withGenes(TIERS.multi_three_types, 22));
  check(three.id === 'BGC_001_NC_007194.1', 'the id is the consolidated id');
  check(three.className === 'PKS' && three.classColour === colours.CLASS_COLORS.PKS, 'the class and its swatch');
  check(three.tier !== null && three.tier.code === 'multi_evidence' && three.tier.counted === '3 types', `the tier is multi_evidence counted in 3 types, got ${JSON.stringify(three.tier)}`);
  check(three.tier !== null && three.tier.title.startsWith('multi_evidence: '), 'the tier carries its explanation as the tooltip');
  check(three.location === 'NC_007194.1:322,044-395,585 (73.5 kb)', `the place is the span of the consensus BGC, 1-based inclusive, with its length: ${three.location}`);
  check(three.genes === '22 genes' && three.wholeSequence === null, 'the genes, and no whole-sequence tag for a detected BGC');

  // a two-type tier, and the singular
  const two = m.clusterHeadingView(withGenes(TIERS.multi_two_types, 1));
  check(two.tier !== null && two.tier.counted === '2 types' && two.genes === '1 gene', `two types and one gene: ${JSON.stringify([two.tier, two.genes])}`);

  // a report written before the evidence tier: the word as recorded, counted in tools as the badge counts them, never converted
  const older = m.clusterHeadingView(withGenes(TIERS.older_report_medium, 3));
  check(older.tier !== null && older.tier.code === 'Medium' && older.tier.counted === '2 tools', `an older report's tier is its word counted in tools, got ${JSON.stringify(older.tier)}`);
  const olderOne = m.clusterHeadingView(withGenes(TIERS.older_report_low, 3));
  check(olderOne.tier !== null && olderOne.tier.counted === '1 tool', `one tool is "1 tool", got ${JSON.stringify(olderOne.tier)}`);

  // the whole-sequence BGC of a Starship has no tier (nothing predicted it): its tag stands in its place
  const whole = m.clusterHeadingView(WHOLE);
  check(whole.tier === null, 'a whole-sequence BGC has no tier');
  check(whole.wholeSequence !== null && whole.wholeSequence.tag === 'Whole sequence, no detector called it' && whole.wholeSequence.title.includes('whole sequence'), `a whole-sequence BGC says it is one, got ${JSON.stringify(whole.wholeSequence)}`);
  check(whole.location.startsWith(`${WHOLE.scaffold}:1-77,903 (`) && whole.location.endsWith('(77.9 kb)'), `the whole-sequence BGC's place: ${whole.location}`);

  // DERIVED: a class the palette does not hold takes the neutral swatch, never another class's; a report that records no tier says none
  const odd = m.clusterHeadingView({ ...clone(TIERS.single), consensus_class: 'Some new class' });
  check(odd.className === 'Some new class' && odd.classColour === colours.CLASS_COLORS.Other, 'derived, a class the palette does not hold: its words as recorded, the neutral swatch');
  const proto = m.clusterHeadingView({ ...clone(TIERS.single), consensus_class: 'toString' });
  check(proto.classColour === colours.CLASS_COLORS.Other, 'derived, a class named like a property of every object is not looked up through the prototype');
  const untiered = clone(TIERS.single);
  delete untiered.consensus_tier;
  delete untiered.tier_basis;
  check(m.clusterHeadingView(untiered).tier === null, 'derived, a report that records no tier says none (nothing is invented)');
  // DERIVED: a megabase cluster is in Mb, a short one in bp
  check(m.clusterHeadingView({ ...clone(TIERS.single), max_start: 1, max_end: 1_200_000 }).location.endsWith('(1.20 Mb)'), 'derived, a 1.2 Mb cluster is said in Mb');
  check(m.clusterHeadingView({ ...clone(TIERS.single), max_start: 100, max_end: 599 }).location.endsWith('(500 bp)'), 'derived, a 500 base cluster is said in bp');
  return found;
}

describe('The heading of a cluster page, as data (T798)', () => {
  it('holds on the real BGCs and the derived variants', () => {
    assert.deepStrictEqual(battery(heading), []);
  });
});

describe('The battery can fail: mutated copies of utils/clusterHeading.ts disagree with it (T798)', () => {
  const utils = path.join(here, '..', 'utils');
  const source = fs.readFileSync(path.join(utils, 'clusterHeading.ts'), 'utf-8');
  const imports = Object.fromEntries(['colorScales', 'coordinateMath', 'boundaryProvenance', 'evidenceTier', 'wholeSequence'].map((name) => [`from './${name}.ts'`, `from '${pathToFileURL(path.join(utils, `${name}.ts`)).href}'`]));
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-cluster-heading-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/clusterHeading.ts no longer has this shape)`);
    let code = source.replace(from, to);
    for (const [relative, absolute] of Object.entries(imports)) code = code.replace(relative, absolute);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, code);
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['the span is 0-based (one base short)', 'const span = Math.max(1, bgc.max_end - bgc.max_start + 1);', 'const span = Math.max(1, bgc.max_end - bgc.max_start);'],
    ['a whole-sequence BGC has a tier', 'tier: whole !== null || view.code === \'\' ? null :', 'tier: view.code === \'\' ? null :'],
    ['a report with no tier invents one', "tier: whole !== null || view.code === '' ? null :", "tier: whole !== null ? null :"],
    ['the tier is counted in tools whatever the report is', "const counted = view.kind === 'evidence' ? view.countWords : toolCount > 0", 'const counted = toolCount > 0'],
    ['an older tier is counted in types', "const counted = view.kind === 'evidence' ? view.countWords : toolCount > 0 ? `${toolCount} tool${toolCount > 1 ? 's' : ''}` : null;", "const counted = view.countWords;"],
    ['one tool is "1 tools"', "`${toolCount} tool${toolCount > 1 ? 's' : ''}`", '`${toolCount} tools`'],
    ['the whole-sequence tag is dropped', 'wholeSequence: whole === null ? null : { tag: whole.tag, title: whole.rest },', 'wholeSequence: null,'],
    ['the class swatch is looked up through the prototype', 'Object.prototype.hasOwnProperty.call(CLASS_COLORS, bgc.consensus_class) ? CLASS_COLORS[bgc.consensus_class] : CLASS_COLORS.Other', '(CLASS_COLORS[bgc.consensus_class] ?? CLASS_COLORS.Other)'],
    ['an unknown class takes another class\'s swatch', 'CLASS_COLORS[bgc.consensus_class] : CLASS_COLORS.Other,', 'CLASS_COLORS[bgc.consensus_class] : CLASS_COLORS.PKS,'],
    ['one gene is "1 genes"', "`${genes} ${genes === 1 ? 'gene' : 'genes'}`", '`${genes} genes`'],
    ['the genes are the tools\'', 'const genes = bgc.genes?.length ?? 0;', 'const genes = bgc.tool_predictions?.length ?? 0;'],
    ['the place has no scaffold', '`${bgc.scaffold}:${bp(bgc.max_start)}-${bp(bgc.max_end)} (${formatBp(span)})`', '`${bp(bgc.max_start)}-${bp(bgc.max_end)} (${formatBp(span)})`'],
    ['the place has no thousands separator', "const bp = (value: number): string => value.toLocaleString('en-US');", 'const bp = (value: number): string => String(value);'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      let noticed;
      try {
        noticed = battery(mutant).length > 0;
      } catch {
        noticed = true; // a mutant that breaks the battery's own reads is noticed too
      }
      assert.ok(noticed, `the battery did not notice: ${name}`);
    });
  }
});
