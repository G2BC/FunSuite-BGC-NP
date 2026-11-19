import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as filters from '../utils/explorerFilters.ts';
import { passesCuratedFacets } from '../utils/curatedChemistry.ts';
import { routeWithQuery, parseViewRoute } from '../utils/viewRoute.ts';

// T799: the filters of the cluster table and its page are the address's (`#/s/<sample>/all/clusters?class=PKS&tier=...&q=...&page=2`). `utils/explorerFilters.ts` decides what an
// address means for a dataset: a value the dataset does not have for a facet is no filter (it reads `All`), and a page is kept inside the pages there are. The records are the six
// real, cut-down clusters of Af293 chromosome 6 of `curatedChemistry.records.json` (a class of NRPS, PKS and Terpene, curated labels S1, S3 and none, the sources MIBiG, FunBGCs, both
// and none); the facts they hold are asked of the same helpers the select lists are made from, so the select and the filter cannot disagree.

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.resolve(here, '..');
const read = (...parts) => fs.readFileSync(path.join(src, ...parts), 'utf-8');
const bgcs = Object.values(JSON.parse(read('tests', 'curatedChemistry.records.json')).records);
const SAMPLE = 'NC_007199.1';
const CLUSTERS = `#/s/${SAMPLE}/all/clusters`;

/** The filters an address holds, for the six clusters. */
const at = (query) => filters.explorerFilters(parseViewRoute(`${CLUSTERS}${query}`).query, bgcs);
const NONE = { searchQuery: '', scaffoldFilter: 'All', classFilter: 'All', tierFilter: 'All', curatedLabelFilter: 'All', curatedSourceFilter: 'All', structureBasisFilter: 'All', minSimilarity: 0 };

function findings(mod) {
  const found = [];
  const check = (what, actual, expected) => {
    if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
  };
  const read = (query) => mod.explorerFilters(parseViewRoute(`${CLUSTERS}${query}`).query, bgcs);
  check('no filter is `All`, no words, no score', read(''), NONE);
  check('the words searched', read('?q=gliotoxin').searchQuery, 'gliotoxin');
  check('words with a space and a slash', read('?q=a%20b%2Fc').searchQuery, 'a b/c');
  check('a class a cluster has', read('?class=NRPS').classFilter, 'NRPS');
  check('a class no cluster has is `All`', read('?class=Nonsense').classFilter, 'All');
  check('a class is exact', read('?class=nrps').classFilter, 'All');
  check('no class asked for is `All`, even when a cluster has an empty class', mod.explorerFilters({}, [{ ...bgcs[0], consensus_class: '' }]).classFilter, 'All');
  check('a scaffold a cluster has', read(`?scaffold=${SAMPLE}`).scaffoldFilter, SAMPLE);
  check('a scaffold no cluster has', read('?scaffold=chr1').scaffoldFilter, 'All');
  check('the tier word the dataset records', read('?tier=Medium').tierFilter, 'Medium');
  check('a tier word of another run', read('?tier=multi_evidence').tierFilter, 'All');
  check('a curated label a cluster has', read('?label=S1').curatedLabelFilter, 'S1');
  check('a curated label the dataset does not record', read('?label=S2').curatedLabelFilter, 'All');
  check('a source', read('?source=both').curatedSourceFilter, 'both');
  check('a source no cluster has', read('?source=mibig_retired').curatedSourceFilter, 'All');
  check('a basis', read('?basis=curated').structureBasisFilter, 'curated');
  check('a basis no cluster has', read('?basis=predicted').structureBasisFilter, 'All');
  check('a score', read('?score=40').minSimilarity, 40);
  check('a score out of range is none', [read('?score=140').minSimilarity, read('?score=abc').minSimilarity, read('?score=-1').minSimilarity], [0, 0, 0]);
  check('every filter at once', read(`?q=x&scaffold=${SAMPLE}&class=PKS&tier=Medium&label=S3&source=funbgcs&basis=none&score=15`), {
    searchQuery: 'x', scaffoldFilter: SAMPLE, classFilter: 'PKS', tierFilter: 'Medium', curatedLabelFilter: 'S3', curatedSourceFilter: 'funbgcs', structureBasisFilter: 'none', minSimilarity: 15,
  });
  check('a dataset with no cluster has no filter but the words and the score', mod.explorerFilters({ class: 'PKS', q: 'x', score: '5' }, []), { ...NONE, searchQuery: 'x', minSimilarity: 5 });
  // what a change of filter writes
  check('a facet chosen', mod.filterPatch('class', 'PKS'), { class: 'PKS', page: null });
  check('All is no filter', mod.filterPatch('class', 'All'), { class: null, page: null });
  check('a score of 0 is no filter', mod.filterPatch('score', 0), { score: null, page: null });
  check('a score', mod.filterPatch('score', 35), { score: 35, page: null });
  check('words', mod.filterPatch('q', 'abc'), { q: 'abc', page: null });
  check('a change of filter drops the page, in the address', parseViewRoute(routeWithQuery(`${CLUSTERS}?page=3&class=PKS`, mod.filterPatch('tier', 'Medium'))).query, { class: 'PKS', tier: 'Medium' });
  check('Reset removes every filter and the page', parseViewRoute(routeWithQuery(`${CLUSTERS}?page=3&class=PKS&q=x&score=20&label=S1&tier=Medium&track=full`, mod.CLEARED_FILTERS)).query, { track: 'full' });
  check('the cleared filters name the eight filters and the page', Object.keys(mod.CLEARED_FILTERS), ['q', 'scaffold', 'class', 'tier', 'label', 'source', 'basis', 'score', 'page']);
  // the page: kept inside the pages there are
  check('the first page of nothing', mod.pageShown(1, 0, 15), { page: 1, totalPages: 1 });
  check('the pages of 81 rows', mod.pageShown(1, 81, 15), { page: 1, totalPages: 6 });
  check('the last page', mod.pageShown(6, 81, 15), { page: 6, totalPages: 6 });
  check('a page past the end is the last', mod.pageShown(99, 81, 15), { page: 6, totalPages: 6 });
  check('a page past the end of a shorter list (a filter shortened it)', mod.pageShown(4, 12, 15), { page: 1, totalPages: 1 });
  check('a page of 0 or less is the first', [mod.pageShown(0, 81, 15).page, mod.pageShown(-3, 81, 15).page], [1, 1]);
  check('a full page has no page after it', mod.pageShown(2, 30, 15), { page: 2, totalPages: 2 });
  check('one row more makes a page', mod.pageShown(1, 31, 15).totalPages, 3);
  return found;
}

describe('The filters and the page of the cluster table are the address\'s (T799)', () => {
  it('reads a filter the dataset has, reads `All` for one it has not, writes a change without the page, and keeps a page inside the list', () => {
    assert.deepStrictEqual(findings(filters), []);
  });

  it('keeps the values the selects offer and the values the filter accepts one list: every option of the three curated facets is a filter, and the clusters pass or fail it by the same helper', () => {
    for (const label of ['S1', 'S3', 'none']) assert.strictEqual(at(`?label=${label}`).curatedLabelFilter, label);
    for (const source of ['mibig', 'funbgcs', 'both', 'none']) assert.strictEqual(at(`?source=${source}`).curatedSourceFilter, source);
    for (const basis of ['curated', 'none']) assert.strictEqual(at(`?basis=${basis}`).structureBasisFilter, basis);
    // the S1 clusters of the six: the helper the context filters with accepts exactly those the label names
    const s1 = bgcs.filter((bgc) => passesCuratedFacets(bgc, 'S1', 'All', 'All')).map((bgc) => bgc.consolidated_id);
    assert.deepStrictEqual(s1, ['BGC_003_NC_007199.1', 'BGC_007a_NC_007199.1', 'BGC_008_NC_007199.1', 'BGC_009_NC_007199.1']);
  });

  it('is read by the context alone, and the context writes through the address (no state of its own for a filter)', () => {
    const context = read('context', 'BgcDataContext.tsx');
    assert.doesNotMatch(context, /useState\((?:''|'All'|0)\)/, 'a filter held in a state of the context');
    assert.match(context, /const filters = useMemo\(\(\) => explorerFilters\(tableQuery, report\.bgcs\), \[tableQuery, report\.bgcs\]\);/);
    assert.match(context, /return place !== null && place\.cluster === null && place\.view === 'clusters' \? place\.query : \{\};/, 'only the place that lists the clusters is filtered by the address');
  });
});

describe('The battery can fail: mutated copies of utils/explorerFilters.ts disagree with it (T799)', () => {
  const source = read('utils', 'explorerFilters.ts');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-explorerfilters-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  // the module imports the real helpers by relative path: the copies sit beside them
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/explorerFilters.ts no longer has this shape)`);
    const file = path.join(src, 'utils', `.mutant-explorerFilters-${process.pid}-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    try {
      return await import(pathToFileURL(file).href);
    } finally {
      fs.rmSync(file, { force: true });
    }
  };
  const MUTANTS = [
    ['a value the dataset does not have is a filter', "return wanted !== '' && values.includes(wanted) ? wanted : NO_FILTER;", "return wanted !== '' ? wanted : NO_FILTER;"],
    ['an empty value is a filter', "return wanted !== '' && values.includes(wanted) ? wanted : NO_FILTER;", 'return values.includes(wanted) ? wanted : NO_FILTER;'],
    ['the class is the scaffold', "classFilter: facet('class', bgcs.map((bgc) => bgc.consensus_class)),", "classFilter: facet('class', bgcs.map((bgc) => bgc.scaffold)),"],
    ['the tier is the class', "tierFilter: facet('tier', tierFacet(bgcs).map((option) => option.value)),", "tierFilter: facet('tier', bgcs.map((bgc) => bgc.consensus_class)),"],
    ['the label is the source', "curatedLabelFilter: facet('label', curated.labels),", "curatedLabelFilter: facet('label', curated.sources),"],
    ['the score is not read', 'minSimilarity: choiceNumber(query, \'score\'),', 'minSimilarity: 0,'],
    ['the words are not read', "searchQuery: choiceOf(query, 'q'),", "searchQuery: '',"],
    ['a filter keeps the page', "({ [name]: value === NO_FILTER || value === 0 ? null : value, page: null })", "({ [name]: value === NO_FILTER || value === 0 ? null : value })"],
    ['All is written', "value === NO_FILTER || value === 0 ? null : value", 'value === 0 ? null : value'],
    ['a score of 0 is written', "value === NO_FILTER || value === 0 ? null : value", 'value === NO_FILTER ? null : value'],
    ['Reset keeps the page', "basis: null, score: null, page: null };", 'basis: null, score: null };'],
    ['Reset keeps the words', "export const CLEARED_FILTERS: ChoicePatch = { q: null,", 'export const CLEARED_FILTERS: ChoicePatch = {'],
    ['a page can pass the end', 'page: Math.min(Math.max(1, requested), totalPages)', 'page: Math.max(1, requested)'],
    ['a page can be before the first', 'page: Math.min(Math.max(1, requested), totalPages)', 'page: Math.min(requested, totalPages)'],
    ['an empty list has no page', 'const totalPages = Math.max(1, Math.ceil(count / pageSize));', 'const totalPages = Math.ceil(count / pageSize);'],
    ['the pages are counted down', 'const totalPages = Math.max(1, Math.ceil(count / pageSize));', 'const totalPages = Math.max(1, Math.floor(count / pageSize));'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const mod = await load(from, to);
      let found;
      try {
        found = findings(mod);
      } catch (error) {
        found = [`the checks stopped: ${error.message}`];
      }
      assert.ok(found.length > 0, `the mutant "${name}" passed every check`);
    });
  }
});
