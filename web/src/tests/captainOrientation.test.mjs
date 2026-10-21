// T193: the words and the tone every view uses for a nearest candidate captain: whether it is oriented like the BGC's first gene,
// the side, the distance and the threshold the report was consolidated with. The helper is pure (a record in, words out), so the
// rules are checked here without a browser. The record has the fields T192 writes; an older report has none of the four
// orientation fields, and one that was loaded and written back by the backend has `captain_strand: null` with
// `strand_relation: 'undetermined'` (the model's defaults), which must NOT read as "undetermined".
import { describe, it } from 'node:test';
import assert from 'node:assert';

import {
  CAPTAIN_SIDE_SENTENCE,
  CAPTAIN_SIDE_SHORT,
  HEURISTIC_BADGE_DISTANCE_ONLY,
  HEURISTIC_BADGE_WITH_ORIENTATION,
  ORIENTATION_CAVEAT,
  ORIENTATION_CHIP_TEXT,
  ORIENTED_MARKER_STROKE_PX,
  captainBadge,
  captainMarkerSuffix,
  captainNoneWithin,
  captainOrientation,
  captainThresholdBp,
  captainThresholdSentence,
  formatBpCount,
  orientationDetail,
} from '../utils/captainOrientation.ts';

const record = (overrides = {}) => ({
  gene_id: 'AFUA_6G09300',
  captain_family: 'prometheusFam',
  contig: 'NC_007199.1',
  distance_bp: 640,
  bgc_side: '3prime',
  captain_strand: 1,
  first_gene_id: 'AFUA_6G09310',
  first_gene_strand: 1,
  strand_relation: 'same',
  method: 'funsuite-heuristic:captain-proximity',
  ...overrides,
});

// What an older report holds: none of the four orientation fields.
const olderRecord = () => {
  const { captain_strand, first_gene_id, first_gene_strand, strand_relation, ...rest } = record();
  return rest;
};

describe('captainOrientation: the four states, from what the record holds and nothing else (T193)', () => {
  it('reads `same`, with both strands and the first gene, and highlights it', () => {
    const o = captainOrientation(record());
    assert.strictEqual(o.state, 'same');
    assert.strictEqual(o.highlighted, true);
    assert.strictEqual(o.chipText, 'Oriented like first gene');
    assert.strictEqual(o.sentence, "Oriented like the BGC's first gene (AFUA_6G09310)");
    assert.strictEqual(o.reason, null);
    assert.deepStrictEqual([o.captainStrand, o.firstGeneStrand, o.firstGeneId], [1, 1, 'AFUA_6G09310']);
    assert.deepStrictEqual(o.glyph, ['right', 'right']);
    assert.strictEqual(
      orientationDetail(record()),
      "Oriented like the BGC's first gene (AFUA_6G09310): captain + strand, first gene + strand"
    );
    // both on the minus strand: the arrows point the other way, still the same way as each other
    const minus = captainOrientation(record({ captain_strand: -1, first_gene_strand: -1 }));
    assert.strictEqual(minus.state, 'same');
    assert.deepStrictEqual(minus.glyph, ['left', 'left']);
    assert.match(orientationDetail(record({ captain_strand: -1, first_gene_strand: -1 })), /captain - strand, first gene - strand$/);
  });

  it('reads `opposite` and does not highlight it', () => {
    const r = record({ first_gene_strand: -1, strand_relation: 'opposite' });
    const o = captainOrientation(r);
    assert.strictEqual(o.state, 'opposite');
    assert.strictEqual(o.highlighted, false);
    assert.strictEqual(o.chipText, 'Oriented against first gene');
    assert.strictEqual(o.sentence, "Oriented against the BGC's first gene (AFUA_6G09310)");
    assert.deepStrictEqual(o.glyph, ['right', 'left']);
    assert.strictEqual(orientationDetail(r), "Oriented against the BGC's first gene (AFUA_6G09310): captain + strand, first gene - strand");
  });

  it('reads `undetermined` for a first gene whose strand is not recorded, and for a BGC with no first gene, saying which', () => {
    const noStrand = captainOrientation(record({ first_gene_strand: null, strand_relation: 'undetermined' }));
    assert.strictEqual(noStrand.state, 'undetermined');
    assert.strictEqual(noStrand.highlighted, false);
    assert.strictEqual(noStrand.sentence, "Orientation vs the BGC's first gene not determinable");
    assert.strictEqual(noStrand.reason, "the first gene's strand is not recorded");
    assert.deepStrictEqual(noStrand.glyph, ['right', 'unknown']);
    assert.strictEqual(
      orientationDetail(record({ first_gene_strand: null, strand_relation: 'undetermined' })),
      "Orientation vs the BGC's first gene not determinable: the first gene's strand is not recorded"
    );

    const noGene = captainOrientation(record({ first_gene_id: null, first_gene_strand: null, strand_relation: 'undetermined' }));
    assert.strictEqual(noGene.state, 'undetermined');
    assert.strictEqual(noGene.reason, 'the BGC has no gene record to take a first gene from');
    assert.strictEqual(noGene.firstGeneId, null);
  });

  it('tells a record from an older report from `undetermined`, by `captain_strand`, however the older record was loaded', () => {
    const states = [
      ['no orientation field at all', olderRecord()],
      ['captain_strand null with the model default relation (an older report written back by the backend)', record({ captain_strand: null, first_gene_id: null, first_gene_strand: null, strand_relation: 'undetermined' })],
      ['captain_strand absent, relation absent', record({ captain_strand: undefined, strand_relation: undefined })],
      ['captain_strand 0 (not a strand)', record({ captain_strand: 0 })],
    ];
    for (const [label, r] of states) {
      const o = captainOrientation(r);
      assert.strictEqual(o.state, 'not_recorded', label);
      assert.strictEqual(o.highlighted, false, label);
      assert.strictEqual(o.chipText, 'Orientation not recorded', label);
      assert.strictEqual(o.sentence, 'Orientation not recorded in this report', label);
      assert.match(o.reason, /consolidated before FunSuite recorded the captain's orientation; re-run consolidation/, label);
      assert.deepStrictEqual(o.glyph, ['unknown'], label);
    }
    assert.strictEqual(captainOrientation(record({ first_gene_id: null, first_gene_strand: null, strand_relation: 'undetermined' })).state, 'undetermined');
    // a captain strand with no relation beside it is not a record this backend writes: nothing is read from it
    assert.strictEqual(captainOrientation(record({ strand_relation: undefined })).state, 'not_recorded');
    assert.strictEqual(captainOrientation(record({ strand_relation: 'maybe' })).state, 'not_recorded');
  });

  it('draws a relation only when the two recorded strands support it, never highlights a contradiction', () => {
    const contradicted = captainOrientation(record({ captain_strand: 1, first_gene_strand: -1, strand_relation: 'same' }));
    assert.strictEqual(contradicted.state, 'undetermined');
    assert.strictEqual(contradicted.highlighted, false);
    assert.strictEqual(contradicted.reason, 'the recorded relation does not agree with the two recorded strands');
    assert.strictEqual(captainOrientation(record({ captain_strand: 1, first_gene_strand: 1, strand_relation: 'opposite' })).state, 'undetermined');
    // `same` with a first gene whose strand is 0 or missing is not highlighted either (an unrecorded strand is never read as forward)
    for (const first of [null, undefined, 0, 2, -2]) {
      const o = captainOrientation(record({ first_gene_strand: first, strand_relation: 'same' }));
      assert.strictEqual(o.state, 'undetermined', String(first));
      assert.strictEqual(o.highlighted, false, String(first));
    }
  });

  it('highlights `same` and nothing else, over every combination of the fields', () => {
    const highlighted = [];
    for (const captain of [1, -1, null, undefined, 0]) {
      for (const first of [1, -1, null, undefined, 0]) {
        for (const relation of ['same', 'opposite', 'undetermined', undefined]) {
          for (const id of ['AFUA_X', null]) {
            const o = captainOrientation(record({ captain_strand: captain, first_gene_strand: first, strand_relation: relation, first_gene_id: id }));
            if (o.highlighted) highlighted.push([captain, first, relation]);
            assert.strictEqual(o.highlighted, o.state === 'same');
            // `same` needs two recorded strands that agree, and the backend's relation to say so
            if (o.state === 'same') {
              assert.ok((captain === 1 || captain === -1) && captain === first && relation === 'same');
            }
            if (o.state === 'opposite') {
              assert.ok((captain === 1 || captain === -1) && (first === 1 || first === -1) && captain !== first && relation === 'opposite');
            }
          }
        }
      }
    }
    assert.deepStrictEqual(highlighted.map(([c]) => c).sort(), [-1, -1, 1, 1].sort(), 'two strands x two ids of a recorded same');
  });

  it('gives every state its own words and its own arrows, so none relies on colour', () => {
    const chips = Object.values(ORIENTATION_CHIP_TEXT);
    assert.strictEqual(new Set(chips).size, 4);
    const shapes = new Set([
      captainOrientation(record()).glyph.join(','),
      captainOrientation(record({ first_gene_strand: -1, strand_relation: 'opposite' })).glyph.join(','),
      captainOrientation(record({ first_gene_strand: null, strand_relation: 'undetermined' })).glyph.join(','),
      captainOrientation(olderRecord()).glyph.join(','),
    ]);
    assert.strictEqual(shapes.size, 4, [...shapes].join(' | '));
    // the arrows follow the strands: a captain on the minus strand points left
    assert.deepStrictEqual(captainOrientation(record({ captain_strand: -1, first_gene_strand: 1, strand_relation: 'opposite' })).glyph, ['left', 'right']);
  });
});

describe('the heuristic stays a heuristic: no Starship call, no probability (T193)', () => {
  it('words the reading as "more consistent with", on one genome, and says it is not a Starship call', () => {
    assert.match(ORIENTATION_CAVEAT, /more consistent with this BGC being the cargo of a Starship, if one existed/);
    assert.match(ORIENTATION_CAVEAT, /FunSuite heuristic on one genome/);
    assert.match(ORIENTATION_CAVEAT, /not a Starship call and not a probability/);
  });

  it('never writes a link verdict or a number as a likelihood, in any text of the helper', () => {
    const texts = [
      ORIENTATION_CAVEAT,
      HEURISTIC_BADGE_WITH_ORIENTATION,
      HEURISTIC_BADGE_DISTANCE_ONLY,
      ...Object.values(ORIENTATION_CHIP_TEXT),
      ...Object.values(CAPTAIN_SIDE_SHORT),
      ...Object.values(CAPTAIN_SIDE_SENTENCE),
      captainThresholdSentence(1000),
      captainThresholdSentence(null),
      captainNoneWithin(1000, 3, 'NC_1').text,
      captainNoneWithin(null, 3, 'NC_1').text,
    ];
    for (const r of [record(), record({ first_gene_strand: -1, strand_relation: 'opposite' }), record({ first_gene_strand: null, strand_relation: 'undetermined' }), olderRecord()]) {
      const o = captainOrientation(r);
      texts.push(o.sentence, o.reason ?? '', orientationDetail(r), captainBadge(r));
    }
    for (const text of texts) {
      assert.doesNotMatch(text, /Starship-linked|linked to a Starship|is a Starship|real Starship|probab(?:le|ility) of|likelihood|\d\s*%/i, text);
    }
  });

  it('says "distance and orientation" where the report records the orientation, "distance only" where it does not', () => {
    assert.strictEqual(HEURISTIC_BADGE_WITH_ORIENTATION, 'FunSuite heuristic: distance and orientation');
    assert.strictEqual(HEURISTIC_BADGE_DISTANCE_ONLY, 'FunSuite heuristic: distance only');
    for (const r of [record(), record({ first_gene_strand: -1, strand_relation: 'opposite' }), record({ first_gene_strand: null, strand_relation: 'undetermined' })]) {
      assert.strictEqual(captainBadge(r), HEURISTIC_BADGE_WITH_ORIENTATION);
    }
    assert.strictEqual(captainBadge(olderRecord()), HEURISTIC_BADGE_DISTANCE_ONLY);
    assert.strictEqual(captainBadge(record({ captain_strand: null, strand_relation: 'undetermined' })), HEURISTIC_BADGE_DISTANCE_ONLY);
  });
});

describe('the side stays its own fact, beside the orientation (T193)', () => {
  it('words the three sides, `3prime` as where starfish expects cargo', () => {
    assert.deepStrictEqual(Object.keys(CAPTAIN_SIDE_SHORT).sort(), ['3prime', '5prime', 'overlaps']);
    assert.deepStrictEqual(Object.keys(CAPTAIN_SIDE_SENTENCE).sort(), ['3prime', '5prime', 'overlaps']);
    assert.strictEqual(CAPTAIN_SIDE_SHORT['3prime'], '3′ of captain');
    assert.strictEqual(CAPTAIN_SIDE_SHORT['5prime'], '5′ of captain');
    assert.strictEqual(CAPTAIN_SIDE_SHORT.overlaps, 'overlaps captain');
    assert.match(CAPTAIN_SIDE_SENTENCE['3prime'], /downstream \(3′\) of the captain, the side where starfish expects cargo/);
    assert.match(CAPTAIN_SIDE_SENTENCE['5prime'], /upstream \(5′\) of the captain/);
    assert.match(CAPTAIN_SIDE_SENTENCE.overlaps, /overlaps the captain/);
  });

  it('does not fold the side into the orientation: a `same` captain on the 5prime side is still `same`', () => {
    for (const side of ['3prime', '5prime', 'overlaps']) {
      assert.strictEqual(captainOrientation(record({ bgc_side: side })).state, 'same', side);
      assert.strictEqual(captainOrientation(record({ bgc_side: side, first_gene_strand: -1, strand_relation: 'opposite' })).state, 'opposite', side);
    }
  });
});

describe('the distance threshold of a report (T193)', () => {
  it('reads the flat key metadata.captain_max_distance_bp: a whole number of bp, 0 included', () => {
    assert.strictEqual(captainThresholdBp({ captain_max_distance_bp: 1000 }), 1000);
    assert.strictEqual(captainThresholdBp({ captain_max_distance_bp: 0 }), 0);
    assert.strictEqual(captainThresholdBp({ captain_max_distance_bp: 100000000 }), 100000000);
  });

  it('is null for a report with none, and for a value that is not a whole number of bp', () => {
    for (const metadata of [undefined, null, {}, { total_raw_predictions: 12 }, { captain_max_distance_bp: null }, { captain_max_distance_bp: -1 }, { captain_max_distance_bp: 1.5 }, { captain_max_distance_bp: '1000' }, { captain_max_distance_bp: NaN }, { captain_max_distance_bp: Infinity }]) {
      assert.strictEqual(captainThresholdBp(metadata), null, JSON.stringify(metadata));
    }
    // the nested record of a web job is not read: the flat key is on every path (T192)
    assert.strictEqual(captainThresholdBp({ parameters: { bgc_mining: { consolidation: { captain_max_distance_bp: 1000 } } } }), null);
  });

  it('formats a distance the way the views write it', () => {
    assert.strictEqual(formatBpCount(1000), `${(1000).toLocaleString()} bp`);
    assert.strictEqual(formatBpCount(0), '0 bp');
    assert.strictEqual(formatBpCount(56506), `${(56506).toLocaleString()} bp`);
  });

  it('says the threshold the report records, or that it records none', () => {
    assert.strictEqual(
      captainThresholdSentence(1000),
      `Distance threshold of this report: ${(1000).toLocaleString()} bp. A captain farther from the BGC than that is not reported as its nearest.`
    );
    assert.match(captainThresholdSentence(0), /Distance threshold of this report: 0 bp\./);
    assert.match(captainThresholdSentence(null), /records no distance threshold: it was consolidated before FunSuite had one, so the nearest captain is shown at any distance/);
  });
});

describe('the empty state: no nearest captain although starfish found captains (T193)', () => {
  it('names the threshold when the report records it, with the captains the contig holds', () => {
    const none = captainNoneWithin(1000, 3, 'NC_007199.1');
    assert.strictEqual(none.short, `None within ${(1000).toLocaleString()} bp`);
    assert.strictEqual(none.text, `No candidate captain within ${(1000).toLocaleString()} bp of this BGC (3 candidate captains on contig NC_007199.1, all farther).`);
    assert.match(captainNoneWithin(1000, 1, 'NC_1').text, /\(1 candidate captain on contig NC_1, all farther\)/);
  });

  it('says what a threshold of 0 means', () => {
    const none = captainNoneWithin(0, 2, 'NC_1');
    assert.strictEqual(none.short, 'None within 0 bp');
    assert.match(none.text, /^No candidate captain within 0 bp of this BGC: at 0 bp only a captain that overlaps or touches the BGC counts \(2 candidate captains on contig NC_1, all farther\)\.$/);
  });

  it('does not invent a number for a report that records none', () => {
    const none = captainNoneWithin(null, 3, 'NC_1');
    assert.strictEqual(none.short, 'None within threshold');
    assert.strictEqual(none.text, "No candidate captain within the run's distance threshold of this BGC (3 candidate captains on contig NC_1).");
    assert.doesNotMatch(none.text, /\d+ bp|farther/);
  });

  it('is the contig sentence when the contig holds no captain, whatever the threshold', () => {
    for (const threshold of [1000, 0, null]) {
      const none = captainNoneWithin(threshold, 0, 'NC_1');
      assert.strictEqual(none.text, 'No candidate captain on contig NC_1.');
      assert.strictEqual(none.short, 'None on this contig');
    }
  });
});

describe('what Track 2 prints after the nearest captain\'s name, and how its marker is drawn apart (T193)', () => {
  it('prints the chip words for a recorded orientation and nothing for an older report', () => {
    assert.strictEqual(captainMarkerSuffix(captainOrientation(record())), 'Oriented like first gene');
    assert.strictEqual(captainMarkerSuffix(captainOrientation(record({ first_gene_strand: -1, strand_relation: 'opposite' }))), 'Oriented against first gene');
    assert.strictEqual(captainMarkerSuffix(captainOrientation(record({ first_gene_strand: null, strand_relation: 'undetermined' }))), 'Orientation undetermined');
    assert.strictEqual(captainMarkerSuffix(captainOrientation(olderRecord())), null);
  });

  it('draws the outline in CSS px, wide enough for a whole pixel row (2 px shows outside the arrow)', () => {
    assert.ok(ORIENTED_MARKER_STROKE_PX >= 4);
  });
});
