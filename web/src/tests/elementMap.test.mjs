// T801: the element map of the Starship dashboard (`utils/elementMap.ts`, `utils/flagLayout.ts`) against the function the approved pages were made with. `elementMap.oracle.json` is the output of
// `docs/redesign/tools/build_dashboards.py` `element_map` over the snapshots of three Starships (made by `tests/fixtures/web/starship_dashboard/make_map_oracle.py`): SSB002279.1 (one row, three flags and a
// cluster), SSB000683.1 (seven flags) and SSB000637.1, the longest element of the batch (three rows, 365 genes). The ticks, the lane and side of every flag, every gene's outline, every bracket and the
// accessible name of every row of the TypeScript port must equal what the Python function drew. The rest is the rules of the layout itself, checked on synthetic flags: no two labels of a lane meet, no
// stem runs through a label, every label is inside the map; and the search can fail (mutants of the module are caught).
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { buildElementMap, flagName, mapTickStep, MAP_ROW_BP } from '../utils/elementMap.ts';
import { LABEL_GAP_PX, MAP_NOMINAL_PX, SEARCH_BUDGET, STEM_OFFSET_PX, flagWidth, placeFlags } from '../utils/flagLayout.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const ORACLE = JSON.parse(fs.readFileSync(path.join(here, 'elementMap.oracle.json'), 'utf-8')).records;

const near = (a, b, what) => assert.ok(Math.abs(a - b) <= 0.0101, `${what}: ${a} against ${b}`);
const roleWord = (role) => role ?? '';
const build = (record) =>
  buildElementMap({
    length: record.length,
    genes: record.genes.map((g) => ({ ...g, roleWord: roleWord(g.role) })),
    components: record.components.map((c) => ({ ...c, stateWord: c.state })),
    clusters: record.clusters,
    captainWord: 'Captain',
  });

describe('the element map equals the approved pages (T801)', () => {
  for (const [tag, record] of Object.entries(ORACLE)) {
    const map = build(record);
    it(`${tag}: the rows, the ruler and the accessible name of every row`, () => {
      assert.strictEqual(map.rows.length, record.rows.length);
      assert.strictEqual(map.rows.length, Math.max(1, Math.ceil(record.length / MAP_ROW_BP)));
      map.rows.forEach((row, r) => {
        const want = record.rows[r];
        assert.strictEqual(row.words, want.words, `row ${r}`);
        assert.deepStrictEqual(
          row.ticks.map((t) => [t.label, t.side]),
          want.ticks.map((t) => [t.label, t.side]),
          `row ${r} ticks`,
        );
        row.ticks.forEach((t, i) => near(t.left, want.ticks[i].left, `row ${r} tick ${t.label}`));
      });
    });

    it(`${tag}: every gene's outline is the one the approved page drew (${record.genes.length} genes)`, () => {
      const drawn = map.rows.flatMap((row) => row.genes.map((g) => g.points));
      assert.deepStrictEqual(drawn, record.rows.flatMap((row) => row.genes));
    });

    it(`${tag}: every flag is in the lane and on the side the page gave it, at its place`, () => {
      map.rows.forEach((row, r) => {
        const want = record.rows[r].flags;
        assert.strictEqual(row.flags.length, want.length, `row ${r} flags`);
        row.flags.forEach((flag, i) => {
          assert.strictEqual(flag.name, want[i].name);
          assert.strictEqual(flag.lane, want[i].lane, `${flag.name} lane`);
          assert.strictEqual(flag.leftOfStem, want[i].leftOfStem, `${flag.name} side`);
          near(flag.left, want[i].left, `${flag.name} place`);
        });
      });
    });

    it(`${tag}: the brackets of the detected clusters`, () => {
      map.rows.forEach((row, r) => {
        const want = record.rows[r].brackets;
        assert.strictEqual(row.brackets.length, want.length);
        row.brackets.forEach((b, i) => {
          near(b.left, want[i].left, 'bracket left');
          near(b.width, want[i].width, 'bracket width');
          assert.strictEqual(b.right, want[i].right);
          assert.strictEqual(b.label === null ? '' : `${b.label.classWord} ${b.label.shortId}`, want[i].label);
        });
      });
    });
  }

  it('the longest element of the batch takes three rows at one scale, and a component is in the row of its midpoint', () => {
    const map = build(ORACLE.largest);
    assert.strictEqual(map.rows.length, 3);
    const span = map.rows[0].to - map.rows[0].from;
    for (const row of map.rows) near(row.to - row.from, span, 'one scale');
    assert.strictEqual(map.rows.reduce((n, row) => n + row.flags.length, 0), ORACLE.largest.components.length);
  });

  it('a captain is named by its family and every other locus by its family\'s short name', () => {
    assert.deepStrictEqual(flagName({ family: 'tyr', captainCall: 'called', captainFamily: 'prometheusFam' }, 'Captain'), { name: 'Captain prometheusFam', captain: true });
    assert.deepStrictEqual(flagName({ family: 'tyr', captainCall: 'called', captainFamily: null }, 'Captain'), { name: 'Captain no family hit', captain: true });
    assert.deepStrictEqual(flagName({ family: 'tyr', captainCall: 'not_called', captainFamily: null }, 'Captain'), { name: 'YR', captain: false });
    assert.deepStrictEqual(flagName({ family: 'duf3723', captainCall: null, captainFamily: null }, 'Captain'), { name: 'DUF3723', captain: false });
    assert.deepStrictEqual(flagName({ family: 'other', captainCall: null, captainFamily: null }, 'Captain'), { name: 'other', captain: false });
  });

  it('a length that is no positive whole number draws no row, and an element with nothing flagged draws its ruler and genes alone', () => {
    assert.deepStrictEqual(buildElementMap({ length: 0, genes: [], components: [], clusters: [], captainWord: 'Captain' }), { rows: [], length: 0 });
    assert.deepStrictEqual(buildElementMap({ length: 1.5, genes: [], components: [], clusters: [], captainWord: 'Captain' }).rows, []);
    const one = buildElementMap({ length: 10_000, genes: [{ locusTag: 'g1', start: 1, end: 3000, strand: 1, role: null, roleWord: '', productName: null }], components: [], clusters: [], captainWord: 'Captain' });
    assert.strictEqual(one.rows.length, 1);
    assert.strictEqual(one.rows[0].flags.length, 0);
    assert.strictEqual(one.rows[0].genes[0].outline, true, 'no role recorded is an outline');
    assert.match(one.rows[0].genes[0].title, /no product recorded .*no role recorded/);
    assert.strictEqual(mapTickStep(93_334 / 1), 10_000);
  });
});

describe('the layout of the flags (T801)', () => {
  const holds = (flags, placement, mapWidth = MAP_NOMINAL_PX) => {
    const boxes = flags.map((f, i) => {
      const left = placement.spots[i].leftOfStem;
      return { lane: placement.spots[i].lane, a: left ? f.x + STEM_OFFSET_PX - f.width : f.x - STEM_OFFSET_PX, b: left ? f.x + STEM_OFFSET_PX : f.x - STEM_OFFSET_PX + f.width, stem: f.x };
    });
    boxes.forEach((box, i) => {
      assert.ok(box.a >= 0 && box.b <= mapWidth - 2, `label ${i} is inside the map`);
      boxes.forEach((other, j) => {
        if (i === j) return;
        if (box.lane === other.lane) assert.ok(box.b + LABEL_GAP_PX < other.a || box.a - LABEL_GAP_PX > other.b || i > j, `labels ${i} and ${j} of lane ${box.lane} do not meet`);
        if (other.lane < box.lane) assert.ok(!(other.a - 3 <= box.stem && box.stem <= other.b + 3), `the stem of ${i} does not run through label ${j} below it`);
      });
    });
  };

  it('no flag, no lane; one flag is on the lowest lane, hanging right of its stem', () => {
    assert.deepStrictEqual(placeFlags([]), { spots: [], lanes: 0, staircase: false });
    assert.deepStrictEqual(placeFlags([{ x: 100, width: 80 }]), { spots: [{ lane: 0, leftOfStem: false }], lanes: 1, staircase: false });
  });

  it('a flag too near the end of the map hangs left of its stem', () => {
    const placement = placeFlags([{ x: MAP_NOMINAL_PX - 20, width: 120 }]);
    assert.deepStrictEqual(placement.spots[0], { lane: 0, leftOfStem: true });
  });

  it('flags that could meet are solved together: the fewest lanes in which no two labels meet and no stem crosses a label', () => {
    const flags = [100, 140, 180, 220, 600, 640, 1000].map((x) => ({ x, width: flagWidth('Captain prometheusFam') }));
    const placement = placeFlags(flags);
    holds(flags, placement);
    assert.ok(placement.lanes >= 2 && placement.lanes <= flags.length, `lanes ${placement.lanes}`);
    assert.strictEqual(placement.staircase, false);
    // the answer does not depend on the order the flags are listed in
    const reversed = placeFlags([...flags].reverse());
    assert.deepStrictEqual([...reversed.spots].reverse(), placement.spots);
  });

  it('a group too crowded for the search takes the staircase, one lane each, and says so', () => {
    const flags = Array.from({ length: 30 }, (_, i) => ({ x: 30 + i * 12, width: 200 }));
    const placement = placeFlags(flags);
    assert.strictEqual(placement.staircase, true);
    assert.strictEqual(placement.lanes, 30);
    assert.ok(SEARCH_BUDGET > 0);
  });

  it('the label width follows the length of the name', () => {
    assert.ok(flagWidth('Captain prometheusFam') > flagWidth('NLR'));
    assert.strictEqual(flagWidth(''), 40);
  });
});

describe('the battery can fail: mutated copies of the two modules disagree with the oracle and the rules (T801)', () => {
  const utils = path.join(here, '..', 'utils');
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-element-map-'));
  let counter = 0;
  /** A copy of the two modules, each mutated by a function of its text; ES modules are cached by address, so every copy has a directory of its own. */
  const load = async (flagMutation, mapMutation) => {
    const dir = path.join(root, String((counter += 1)));
    fs.mkdirSync(dir);
    const apply = (name, mutate) => {
      fs.writeFileSync(path.join(dir, name), mutate(fs.readFileSync(path.join(utils, name), 'utf-8')));
    };
    apply('flagLayout.ts', flagMutation);
    apply('elementMap.ts', mapMutation);
    return { layout: await import(pathToFileURL(path.join(dir, 'flagLayout.ts')).href), map: await import(pathToFileURL(path.join(dir, 'elementMap.ts')).href) };
  };
  const same = (text) => text;
  const mutant = (from, to) => (text) => {
    assert.ok(text.includes(from), `mutation anchor missing: ${from}`);
    return text.replace(from, to);
  };
  // the crowded group of the layout test: seven flags, some of whose labels would meet
  const flags = [100, 140, 180, 220, 600, 640, 1000].map((x) => ({ x, width: flagWidth('Captain prometheusFam') }));
  const meetings = (placement) => {
    let bad = 0;
    const boxes = flags.map((f, i) => {
      const left = placement.spots[i].leftOfStem;
      return { lane: placement.spots[i].lane, a: left ? f.x + STEM_OFFSET_PX - f.width : f.x - STEM_OFFSET_PX, b: left ? f.x + STEM_OFFSET_PX : f.x - STEM_OFFSET_PX + f.width, stem: f.x };
    });
    boxes.forEach((box, i) =>
      boxes.forEach((other, j) => {
        if (j <= i) return;
        if (box.lane === other.lane && !(box.b + LABEL_GAP_PX < other.a || box.a - LABEL_GAP_PX > other.b)) bad += 1;
        if (other.lane < box.lane && other.a - 3 <= box.stem && box.stem <= other.b + 3) bad += 1;
        if (box.lane < other.lane && box.a - 3 <= other.stem && other.stem <= box.b + 3) bad += 1;
      }),
    );
    return bad;
  };
  const drawn = (mod) => {
    const record = ORACLE.example;
    return mod.buildElementMap({ length: record.length, genes: record.genes.map((g) => ({ ...g, roleWord: roleWord(g.role) })), components: record.components.map((c) => ({ ...c, stateWord: c.state })), clusters: record.clusters, captainWord: 'Captain' });
  };

  it('the unmutated copies obey the rules and equal the oracle', async () => {
    const { layout, map } = await load(same, same);
    assert.strictEqual(meetings(layout.placeFlags(flags)), 0);
    assert.deepStrictEqual(drawn(map).rows[0].genes.map((g) => g.points), ORACLE.example.rows[0].genes);
  });
  it('a layout that lets two labels of a lane meet is caught', async () => {
    const { layout } = await load(mutant('!(b + LABEL_GAP_PX < other.a || a - LABEL_GAP_PX > other.b)', 'false'), same);
    assert.ok(meetings(layout.placeFlags(flags)) > 0);
  });
  it('a layout that lets a stem run through a label below it is caught', async () => {
    const { layout } = await load(mutant('if (other.lane < lane && other.a - STEM_CLEARANCE_PX <= x && x <= other.b + STEM_CLEARANCE_PX) return false;', ''), same);
    assert.ok(meetings(layout.placeFlags(flags)) > 0);
  });
  it('a layout that lets a stem of a label above run through this one is caught, over 600 seeded sets of flags', async () => {
    const reference = (await load(same, same)).layout;
    const { layout } = await load(mutant('if (other.lane > lane && a - STEM_CLEARANCE_PX <= other.stem && other.stem <= b + STEM_CLEARANCE_PX) return false;', ''), same);
    let seed = 7;
    const random = () => {
      seed = (seed * 1664525 + 1013904223) % 4294967296;
      return seed / 4294967296;
    };
    let differs = 0;
    for (let set = 0; set < 600; set += 1) {
      const crowd = Array.from({ length: 2 + Math.floor(random() * 6) }, () => ({ x: 20 + random() * 1110, width: 60 + random() * 160 }));
      if (JSON.stringify(layout.placeFlags(crowd).spots) !== JSON.stringify(reference.placeFlags(crowd).spots)) differs += 1;
    }
    assert.ok(differs > 0, 'the rule matters for some set of flags');
  });
  it('a layout that lets a label pass the end of the map is caught', async () => {
    const { layout } = await load(mutant('if (a < 0 || b > mapWidth - 2 || !fits(lane, a, b, x)) continue;', 'if (!fits(lane, a, b, x)) continue;'), same);
    const placement = layout.placeFlags([{ x: MAP_NOMINAL_PX - 20, width: 120 }]);
    assert.strictEqual(placement.spots[0].leftOfStem, false, 'the right-hand label is placed past the map');
  });
  it('a map that draws every plus-strand gene as a box is caught', async () => {
    const { map } = await load(same, mutant('if (gene.strand === 1 && gene.end <= to)', 'if (false)'));
    assert.notDeepStrictEqual(drawn(map).rows[0].genes.map((g) => g.points), ORACLE.example.rows[0].genes);
  });
  it('a map that puts a component in the next row is caught', async () => {
    const { map } = await load(same, mutant('(mid >= from && mid < to)', '(mid > to && mid < to + 1)'));
    assert.strictEqual(drawn(map).rows[0].flags.length, 0);
  });
  it('a map that numbers its ticks from the wrong base is caught', async () => {
    const { map } = await load(same, mutant("label: position === 0 ? '0' :", "label: position === -1 ? '0' :"));
    assert.notStrictEqual(drawn(map).rows[0].ticks[0].label, '0');
  });
});
