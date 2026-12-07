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
const NONE = { searchQuery: '', scaffoldFilter: 'All', classFilter: 'All', tierFilter: 'All', curatedLabelFilter: 'All', curatedSourceFilter: 'All', structureBasisFilter: 'All', routeFilter: 'All', minSimilarity: 0 };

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
  // the structure route (T812): the code the `Compounds` view's `route` is, a value some cluster has; the six clusters are Assembled 2, Partial 1 and Class only 3
  check('a route a cluster has', [read('?route=A_ASSEMBLE').routeFilter, read('?route=A_PARTIAL').routeFilter, read('?route=B_CLASS').routeFilter], ['A_ASSEMBLE', 'A_PARTIAL', 'B_CLASS']);
  check('a route no cluster has is `All`', [read('?route=SKIP').routeFilter, read('?route=REVIEW').routeFilter, read('?route=B_HOMOLOGY').routeFilter], ['All', 'All', 'All']);
  check('a route is the code, not its words nor another case', [read('?route=Assembled').routeFilter, read('?route=a_assemble').routeFilter, read('?route=Class%20only').routeFilter], ['All', 'All', 'All']);
  check('a group that is no route and no group', read('?route=NOT_A_ROUTE').routeFilter, 'All');
  check('a cluster with no Chemical Structure record is a route where another cluster has one', mod.explorerFilters(parseViewRoute(`${CLUSTERS}?route=NO_CHEMICAL_STRUCTURE_RECORD`).query, [...bgcs, { ...bgcs[0], structure_prediction: null }]).routeFilter, 'NO_CHEMICAL_STRUCTURE_RECORD');
  check('and none where no cluster has a record: the address filters nothing', mod.explorerFilters(parseViewRoute(`${CLUSTERS}?route=NO_CHEMICAL_STRUCTURE_RECORD`).query, [{ ...bgcs[0], structure_prediction: null }]).routeFilter, 'All');
  check('a dataset with no cluster has no route', mod.explorerFilters(parseViewRoute(`${CLUSTERS}?route=A_ASSEMBLE`).query, []).routeFilter, 'All');
  check('a score', read('?score=40').minSimilarity, 40);
  check('a score out of range is none', [read('?score=140').minSimilarity, read('?score=abc').minSimilarity, read('?score=-1').minSimilarity], [0, 0, 0]);
  check('every filter at once', read(`?q=x&scaffold=${SAMPLE}&class=PKS&tier=Medium&label=S3&source=funbgcs&basis=none&route=B_CLASS&score=15`), {
    searchQuery: 'x', scaffoldFilter: SAMPLE, classFilter: 'PKS', tierFilter: 'Medium', curatedLabelFilter: 'S3', curatedSourceFilter: 'funbgcs', structureBasisFilter: 'none', routeFilter: 'B_CLASS', minSimilarity: 15,
  });
  check('a dataset with no cluster has no filter but the words and the score', mod.explorerFilters({ class: 'PKS', q: 'x', score: '5' }, []), { ...NONE, searchQuery: 'x', minSimilarity: 5 });
  // what a change of filter writes
  check('a facet chosen', mod.filterPatch('class', 'PKS'), { class: 'PKS', page: null });
  check('All is no filter', mod.filterPatch('class', 'All'), { class: null, page: null });
  check('a score of 0 is no filter', mod.filterPatch('score', 0), { score: null, page: null });
  check('a score', mod.filterPatch('score', 35), { score: 35, page: null });
  check('words', mod.filterPatch('q', 'abc'), { q: 'abc', page: null });
  check('a route chosen drops the page', mod.filterPatch('route', 'B_CLASS'), { route: 'B_CLASS', page: null });
  check('All routes is no filter', mod.filterPatch('route', 'All'), { route: null, page: null });
  check('a route chosen in the address keeps the others and drops the page', parseViewRoute(routeWithQuery(`${CLUSTERS}?page=3&class=PKS&columns=chemistry`, mod.filterPatch('route', 'A_ASSEMBLE'))).query, { columns: 'chemistry', class: 'PKS', route: 'A_ASSEMBLE' });
  check('a change of filter drops the page, in the address', parseViewRoute(routeWithQuery(`${CLUSTERS}?page=3&class=PKS`, mod.filterPatch('tier', 'Medium'))).query, { class: 'PKS', tier: 'Medium' });
  check('Reset removes every filter and the page', parseViewRoute(routeWithQuery(`${CLUSTERS}?page=3&class=PKS&q=x&score=20&label=S1&tier=Medium&route=B_CLASS&track=full`, mod.CLEARED_FILTERS)).query, { track: 'full' });
  check('Reset keeps the set of columns', parseViewRoute(routeWithQuery(`${CLUSTERS}?columns=chemistry&route=B_CLASS`, mod.CLEARED_FILTERS)).query, { columns: 'chemistry' });
  check('the cleared filters name the nine filters and the page', Object.keys(mod.CLEARED_FILTERS), ['q', 'scaffold', 'class', 'tier', 'label', 'source', 'basis', 'route', 'score', 'page']);
  // the list of routes: the words and the counts of the `Compounds` view's list, for the clusters
  const options = (list) => mod.routeFacet(list).map((o) => [o.value, o.words, o.count]);
  check('the routes of the six clusters, in the strip\'s order, with their clusters', options(bgcs), [['A_ASSEMBLE', 'Assembled', 2], ['A_PARTIAL', 'Partial', 1], ['B_CLASS', 'Class only', 3]]);
  check('a route no cluster has is no option', options(bgcs).some(([value]) => ['B_HOMOLOGY', 'REVIEW', 'SKIP'].includes(value)), false);
  check('the counts add up to the clusters', mod.routeFacet(bgcs).reduce((sum, o) => sum + o.count, 0), bgcs.length);
  check('a cluster with no Chemical Structure record has its own option, last, only where some cluster has none', options([...bgcs, { ...bgcs[0], structure_prediction: null }]).slice(-1), [['NO_CHEMICAL_STRUCTURE_RECORD', 'No Chemical Structure record', 1]]);
  check('and no option where every cluster has one', options(bgcs).filter(([value]) => value === 'NO_CHEMICAL_STRUCTURE_RECORD'), []);
  check('a report written before the routing has its own option, not an inferred route', options([{ structure_prediction: { tractability_tier: 'Tier A' } }, { structure_prediction: { tractability_tier: 'Bypassed' } }]), [['LEGACY_TIER_A', 'Tier A (route not recorded)', 1], ['LEGACY_BYPASSED', 'Bypassed (route not recorded)', 1]]);
  check('no cluster, no option', options([]), []);
  check('no cluster with a record, no option: a list of one word that no choice can change is not offered', options([{ structure_prediction: null }, { structure_prediction: undefined }]), []);
  // the predicate: the route strip's own, over the cluster's record
  const passing = (value) => bgcs.filter((b) => mod.passesRouteFilter(b, value)).map((b) => b.consolidated_id);
  check('no route filter lets every cluster through', passing('All').length, 6);
  check('Assembled lets the two A_ASSEMBLE clusters through', passing('A_ASSEMBLE'), ['BGC_007a_NC_007199.1', 'BGC_008_NC_007199.1']);
  check('Partial', passing('A_PARTIAL'), ['BGC_003_NC_007199.1']);
  check('Class only', passing('B_CLASS'), ['BGC_001_NC_007199.1', 'BGC_007b_NC_007199.1', 'BGC_009_NC_007199.1']);
  check('a route no cluster has lets none through', passing('SKIP'), []);
  check('a code that is no group lets none through', passing('nonsense'), []);
  check('a cluster with no record passes only its own group and `All`', [mod.passesRouteFilter({ structure_prediction: null }, 'NO_CHEMICAL_STRUCTURE_RECORD'), mod.passesRouteFilter({ structure_prediction: null }, 'A_ASSEMBLE'), mod.passesRouteFilter({ structure_prediction: null }, 'All')], [true, false, true]);
  check('every option of the list lists clusters, and together they list every cluster once', mod.routeFacet(bgcs).map((o) => passing(o.value).length), mod.routeFacet(bgcs).map((o) => o.count));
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

  it('keeps the route list and the route filter one list: every option is a filter the address accepts, and the clusters it lists are the ones it counts', () => {
    for (const option of filters.routeFacet(bgcs)) {
      assert.strictEqual(at(`?route=${option.value}`).routeFilter, option.value);
      assert.strictEqual(bgcs.filter((bgc) => filters.passesRouteFilter(bgc, option.value)).length, option.count, option.value);
    }
  });

  it('is read by the context alone, and the context writes through the address (no state of its own for a filter)', () => {
    const context = read('context', 'BgcDataContext.tsx');
    assert.doesNotMatch(context, /useState\((?:''|'All'|0)\)/, 'a filter held in a state of the context');
    assert.match(context, /const filters = useMemo\(\(\) => explorerFilters\(tableQuery, report\.bgcs\), \[tableQuery, report\.bgcs\]\);/);
    assert.match(context, /if \(!passesRouteFilter\(b, routeFilter\)\) \{\s+return false;/, 'the route is filtered by the one predicate');
    assert.match(context, /return place !== null && place\.cluster === null && place\.view === 'clusters' \? place\.query : \{\};/, 'only the place that lists the clusters is filtered by the address');
  });
});

describe('The battery can fail: mutated copies of utils/explorerFilters.ts disagree with it (T799)', () => {
  const source = read('utils', 'explorerFilters.ts');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-explorerfilters-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  // the copies sit in this directory, never in the source tree (the tests that walk it run in parallel with this one), and reach the real helpers by file URL
  const real = (relative) => pathToFileURL(path.resolve(src, 'utils', relative)).href;
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/explorerFilters.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to).replace(/from '(\.{1,2}\/[^']+)'/g, (_, relative) => `from '${real(relative)}'`));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['a value the dataset does not have is a filter', "return wanted !== '' && values.includes(wanted) ? wanted : NO_FILTER;", "return wanted !== '' ? wanted : NO_FILTER;"],
    ['an empty value is a filter', "return wanted !== '' && values.includes(wanted) ? wanted : NO_FILTER;", 'return values.includes(wanted) ? wanted : NO_FILTER;'],
    ['the class is the scaffold', "classFilter: facet('class', bgcs.map((bgc) => bgc.consensus_class)),", "classFilter: facet('class', bgcs.map((bgc) => bgc.scaffold)),"],
    ['the tier is the class', "tierFilter: facet('tier', tierFacet(bgcs).map((option) => option.value)),", "tierFilter: facet('tier', bgcs.map((bgc) => bgc.consensus_class)),"],
    ['the label is the source', "curatedLabelFilter: facet('label', curated.labels),", "curatedLabelFilter: facet('label', curated.sources),"],
    ['the score is not read', 'minSimilarity: choiceNumber(query, \'score\'),', 'minSimilarity: 0,'],
    ['the words are not read', "searchQuery: choiceOf(query, 'q'),", "searchQuery: '',"],
    ['the route is the class', "routeFilter: facet('route', routeFacet(bgcs).map((option) => option.value)),", "routeFilter: facet('route', bgcs.map((bgc) => bgc.consensus_class)),"],
    ['the route is not read', "routeFilter: facet('route', routeFacet(bgcs).map((option) => option.value)),", "routeFilter: NO_FILTER,"],
    ['every route is accepted', "routeFilter: facet('route', routeFacet(bgcs).map((option) => option.value)),", "routeFilter: choiceOf(query, 'route') || NO_FILTER,"],
    ['a dataset with no record offers its one group', "return options.some((option) => option.value !== NO_RECORD_GROUP) ? options : [];", "return options;"],
    ['the group of a cluster with no record is never an option', "return options.some((option) => option.value !== NO_RECORD_GROUP) ? options : [];", "return options.filter((option) => option.value !== NO_RECORD_GROUP);"],
    ['a route with no cluster is an option', ".groups.filter((group) => group.count > 0)", ".groups"],
    ['the route list counts the words', "count: group.count }));", "count: 1 }));"],
    ['the route words are the codes', "words: group.word,", "words: group.id,"],
    ['every cluster passes the route filter', "routeFilter === NO_FILTER || matchesRouteFilter(bgc, routeFilterId(routeFilter as RouteGroupId));", "true;"],
    ['no cluster passes a route filter that is on', "routeFilter === NO_FILTER || matchesRouteFilter(bgc, routeFilterId(routeFilter as RouteGroupId));", "routeFilter === NO_FILTER;"],
    ['the route filter lets through the clusters that are not of the route', "routeFilter === NO_FILTER || matchesRouteFilter(bgc, routeFilterId(routeFilter as RouteGroupId));", "routeFilter === NO_FILTER || !matchesRouteFilter(bgc, routeFilterId(routeFilter as RouteGroupId));"],
    ['Reset keeps the route', "basis: null, route: null, score: null, page: null };", "basis: null, score: null, page: null };"],
    ['a filter keeps the page', "({ [name]: value === NO_FILTER || value === 0 ? null : value, page: null })", "({ [name]: value === NO_FILTER || value === 0 ? null : value })"],
    ['All is written', "value === NO_FILTER || value === 0 ? null : value", 'value === 0 ? null : value'],
    ['a score of 0 is written', "value === NO_FILTER || value === 0 ? null : value", 'value === NO_FILTER ? null : value'],
    ['Reset keeps the page', "route: null, score: null, page: null };", 'route: null, score: null };'],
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
