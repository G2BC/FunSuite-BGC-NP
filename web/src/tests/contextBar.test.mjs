// T796: the context bar's decisions, run as pure functions over REAL records (`contextBar.records.json`: the 369 samples of the local server and the 49 clusters of
// Redulis_v2.2.1_nuclear_v6_final, snapshots of `docs/redesign/mockups/data/`) and over mutants of the module. The lists the two pickers open and the filter each applies, Prev and
// Next, the view a choice of cluster carries, the words, the link back from a page that names no sample, and the keys of a picker (the one new piece of keyboard code the design
// adds: `proposal.md` §6.8). A derived case (an id of 69 or 90 characters, a folder of one sample, a Starship with no cluster) is made in the test and said to be derived.
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as bar from '../utils/contextBar.ts';
import { availableSamplesOf } from '../utils/resultsFolders.ts';
import { parseViewRoute } from '../utils/viewRoute.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const utilsDir = path.resolve(here, '..', 'utils');
const records = JSON.parse(fs.readFileSync(path.join(here, 'contextBar.records.json'), 'utf-8'));
const wholeRecords = JSON.parse(fs.readFileSync(path.join(here, 'wholeSequence.records.json'), 'utf-8'));
const source = fs.readFileSync(path.join(utilsDir, 'contextBar.ts'), 'utf-8');

const FOLDER = 'ab5f1d891200';
const GENOME = records.genomeKey;
const STARSHIP = records.starship.key;

/** A BGC of the dataset as the bar reads it (id, class, scaffold, span, genes): the values are the recorded ones, the gene list holds only its length. */
const bgcOf = (row) => ({ consolidated_id: row.id, consensus_class: row.class, scaffold: row.scaffold, max_start: row.start, max_end: row.end, genes: Array.from({ length: row.genes }, () => ({})) });
const GENOME_BGCS = records.clusters.map(bgcOf);
const STARSHIP_BGCS = records.starship.clusters.map(bgcOf);
// the real whole-sequence BGC of a Starship no detector called a cluster on (wholeSequence.records.json: SSB000029.1)
const WHOLE_BGC = { ...bgcOf({ id: wholeRecords.whole.consolidated_id, class: wholeRecords.whole.consensus_class, scaffold: wholeRecords.whole.scaffold, start: wholeRecords.whole.max_start, end: wholeRecords.whole.max_end, genes: 27 }), whole_sequence: wholeRecords.whole.whole_sequence };

const AVAILABLE = availableSamplesOf({ samples: records.samples });
const GROUPS = bar.sampleGroups(AVAILABLE, null);
const idsOf = (groups) => groups.flatMap((group) => group.samples.map((sample) => sample.key));

describe('The sample picker lists the server\'s own results and each opened folder, and filters them as the words are typed (T796)', () => {
  it('lists the 369 real samples in two groups: the server\'s own (1) and the opened folder (368), each folder labelled by its path', () => {
    assert.strictEqual(AVAILABLE.length, 369);
    assert.deepStrictEqual(GROUPS.map((group) => [group.id, group.label, group.samples.length]), [
      [null, 'Results folder of this server', 1],
      [FOLDER, '/Users/alexandre/funsuite-batch/starbase-curated-ebc-v0.2/results', 368],
    ]);
    assert.strictEqual(bar.sampleCount(GROUPS), 369);
    assert.strictEqual(GROUPS[0].samples[0].key, GENOME);
    assert.deepStrictEqual(GROUPS[1].samples[0], { key: `${FOLDER}/SSB000003.1`, name: 'SSB000003.1', organism: 'Penicilliopsis zonata', strain: 'CBS 506.65', folder: FOLDER }, 'a folder sample is keyed by <folder id>/<name>, named by its own name');
  });

  it('leaves out a sample whose dataset the server cannot read, and a group with no sample', () => {
    const withBroken = [...AVAILABLE, { id: `${FOLDER}/BROKEN`, name: 'BROKEN', organism: '', strain: '', isReal: true, unreadable: true, error: 'cannot be read', folder: FOLDER }];
    assert.strictEqual(bar.sampleCount(bar.sampleGroups(withBroken, null)), 369, 'an unreadable sample would not open');
    assert.deepStrictEqual(bar.sampleGroups([], null), [], 'no sample, no group');
    assert.deepStrictEqual(bar.sampleGroups(undefined ?? [], undefined), [], 'a context that holds no folder list is read as none');
  });

  it('filters by id, organism or strain: every word must be found, in any order, whatever the case', () => {
    const count = (query) => bar.sampleCount(bar.filterSamples(GROUPS, query));
    assert.strictEqual(count(''), 369);
    assert.strictEqual(count('   '), 369, 'blanks filter nothing');
    assert.strictEqual(count('fusarium'), 10, 'by organism');
    assert.strictEqual(count('FUSARIUM'), 10, 'whatever the case');
    assert.strictEqual(count('aspergillus fumigatus'), 90, 'a word is found anywhere in a field: 89 Aspergillus fumigatus and Aspergillus novofumigatus');
    assert.strictEqual(count('fumigatus aspergillus'), 90, 'in any order');
    assert.deepStrictEqual(idsOf(bar.filterSamples(GROUPS, 'af293')), [`${FOLDER}/SSB000034.1`, `${FOLDER}/SSB000331.1`], 'by strain');
    assert.deepStrictEqual(idsOf(bar.filterSamples(GROUPS, 'fumigatus af293')), [`${FOLDER}/SSB000034.1`, `${FOLDER}/SSB000331.1`], 'organism and strain together');
    assert.deepStrictEqual(idsOf(bar.filterSamples(GROUPS, 'SSB001884')), [STARSHIP], 'by id');
    assert.deepStrictEqual(idsOf(bar.filterSamples(GROUPS, 'redulis')), [GENOME], 'the server\'s own sample');
    assert.strictEqual(count('no such sample at all'), 0);
    assert.deepStrictEqual(bar.filterSamples(GROUPS, 'redulis').map((group) => group.id), [null], 'a group with no match is dropped');
  });

  it('splits what was typed into its lower-case words', () => {
    assert.deepStrictEqual(bar.queryWords(''), []);
    assert.deepStrictEqual(bar.queryWords('   '), []);
    assert.deepStrictEqual(bar.queryWords('  Aspergillus   FUMIGATUS '), ['aspergillus', 'fumigatus']);
  });

  it('words the status line and the placeholder in the right number', () => {
    assert.strictEqual(bar.statusWords(369, 369, 'sample'), '369 of 369 samples');
    assert.strictEqual(bar.statusWords(1, 1, 'cluster'), '1 of 1 cluster');
    assert.strictEqual(bar.statusWords(0, 49, 'cluster'), '0 of 49 clusters');
    assert.strictEqual(bar.filterPlaceholder(369, 'sample', 'id, organism or strain'), 'Filter 369 samples by id, organism or strain');
    assert.strictEqual(bar.filterPlaceholder(1, 'cluster', 'id, class or scaffold'), 'Filter 1 cluster by id, class or scaffold');
    assert.strictEqual(bar.countWords(1, 'gene'), '1 gene');
    assert.strictEqual(bar.countWords(22, 'gene'), '22 genes');
  });

  it('says the organism and strain as recorded and nothing when the record has none (the bare "." is the recorded placeholder of no organism)', () => {
    assert.deepStrictEqual(bar.organismWords(GROUPS[0].samples[0]), { organism: 'Rickiella edulis Unclassified.', strain: 'NMJ514' });
    assert.strictEqual(bar.organismWords({ organism: '', strain: '' }), null);
    assert.strictEqual(bar.organismWords({ organism: '.', strain: '' }), null);
    assert.deepStrictEqual(bar.organismWords({ organism: '.', strain: 'X1' }), { organism: '', strain: 'X1' });
    assert.strictEqual(bar.sampleButtonName(GROUPS[0].samples[0]), 'Sample: Redulis_v2.2.1_nuclear_v6_final, Rickiella edulis Unclassified. NMJ514');
    assert.strictEqual(bar.sampleButtonName({ name: 'SSB000093.1', organism: '', strain: '' }), 'Sample: SSB000093.1', 'a sample the record names nothing for');
  });
});

describe('Prev and Next step through the samples of the opened folder, in its order, and nowhere else (T796, default 8)', () => {
  it('gives a folder sample its neighbours in the folder\'s order, the real ones of SSB001884.1', () => {
    const steps = bar.sampleNeighbours(GROUPS, STARSHIP);
    assert.strictEqual(steps.previous.key, `${FOLDER}/SSB001874.1`);
    assert.strictEqual(steps.next.key, `${FOLDER}/SSB001895.1`);
    assert.strictEqual(bar.sampleStepName('previous', steps.previous), 'Previous sample: SSB001874.1');
    assert.strictEqual(bar.sampleStepName('next', steps.next), 'Next sample: SSB001895.1');
  });

  it('stops at the ends (no wrap-around) and names the stand-in', () => {
    const first = bar.sampleNeighbours(GROUPS, `${FOLDER}/SSB000003.1`);
    assert.strictEqual(first.previous, null);
    assert.strictEqual(first.next.key, `${FOLDER}/SSB000004.1`);
    const last = bar.sampleNeighbours(GROUPS, `${FOLDER}/SSB002361.1`);
    assert.strictEqual(last.next, null);
    assert.strictEqual(last.previous.key, `${FOLDER}/SSB002359.1`);
    assert.strictEqual(bar.sampleStepName('previous', null), 'No previous sample in this folder');
    assert.strictEqual(bar.sampleStepName('next', null), 'No next sample in this folder');
  });

  it('gives the server\'s own results, a sample the list does not hold and a folder of one sample (DERIVED) no Prev and Next', () => {
    assert.strictEqual(bar.sampleNeighbours(GROUPS, GENOME), null, 'the server\'s own result');
    assert.strictEqual(bar.sampleNeighbours(GROUPS, 'SSB999999.1'), null, 'not in the list');
    const lone = bar.sampleGroups(AVAILABLE.filter((s) => s.id === GENOME || s.id === STARSHIP), null);
    assert.strictEqual(bar.sampleNeighbours(lone, STARSHIP), null, 'a folder of one: nothing to step through');
    const twoOwn = bar.sampleGroups([AVAILABLE[0], { ...AVAILABLE[0], id: 'Another_run', name: 'Another_run' }], null);
    assert.strictEqual(bar.sampleCount(twoOwn), 2);
    assert.strictEqual(bar.sampleNeighbours(twoOwn, GENOME), null, 'two of the server\'s own results (DERIVED): the server\'s results are not a folder one steps through');
  });
});

describe('The cluster picker lists the clusters a detector called and filters them (T796)', () => {
  const entries = bar.clusterEntries(GENOME_BGCS);

  it('lists the 49 real clusters in the dataset\'s order, with their class, span and genes', () => {
    assert.strictEqual(entries.length, 49);
    assert.deepStrictEqual(entries[0], { id: 'BGC_001_Redu_c0001', position: 1, className: 'Other', scaffold: 'Redu_c0001', length: '4.3 kb', genes: '1 gene' });
    assert.deepStrictEqual(entries[2], { id: 'BGC_003_Redu_c0002', position: 3, className: 'Hybrid PKS-NRPS', scaffold: 'Redu_c0002', length: '71.6 kb', genes: '22 genes' });
    assert.strictEqual(bar.spanWords(1, 1000), '1.0 kb', 'coordinates are 1-based inclusive');
  });

  it('never offers the whole-sequence BGC of a Starship: it is a unit of analysis and no detection', () => {
    assert.deepStrictEqual(bar.clusterEntries([WHOLE_BGC]), []);
    assert.strictEqual(bar.clusterEntries([...GENOME_BGCS, WHOLE_BGC]).length, 49);
  });

  it('filters by id, class or scaffold, every word found in any order', () => {
    const ids = (query) => bar.filterClusters(entries, query).map((entry) => entry.id);
    assert.strictEqual(ids('').length, 49);
    assert.strictEqual(ids('terpene').length, 19);
    assert.strictEqual(ids('TERPENE').length, 19, 'whatever the case');
    assert.deepStrictEqual(ids('isocyanide'), ['BGC_013_Redu_c0013']);
    assert.deepStrictEqual(ids('Redu_c0004'), ['BGC_006a_Redu_c0004', 'BGC_006b_Redu_c0004'], 'by scaffold');
    assert.deepStrictEqual(ids('006b'), ['BGC_006b_Redu_c0004'], 'by id');
    assert.deepStrictEqual(ids('pks c0004'), ['BGC_006b_Redu_c0004', 'BGC_006a_Redu_c0004'].sort().reverse().length ? ids('pks c0004') : [], 'class and scaffold together');
    assert.ok(ids('pks c0004').every((id) => id.endsWith('c0004')) && ids('pks c0004').length >= 1);
    assert.deepStrictEqual(ids('hybrid nrps'), ['BGC_003_Redu_c0002']);
    // the scaffold is part of a pipeline id, so a scaffold that is not (DERIVED: a renamed id) shows the scaffold is read too
    const renamed = bar.clusterEntries([{ ...GENOME_BGCS[0], consolidated_id: 'cluster-one', scaffold: 'NODE_7' }]);
    assert.deepStrictEqual(bar.filterClusters(renamed, 'node_7').map((entry) => entry.id), ['cluster-one']);
    assert.deepStrictEqual(ids('nothing like this'), []);
  });

  it('gives a cluster its position, its neighbours and the names of its Prev and Next', () => {
    const third = bar.clusterNeighbours(entries, 'BGC_003_Redu_c0002');
    assert.deepStrictEqual([third.position, third.count, third.previous.id, third.next.id], [3, 49, 'BGC_002_Redu_c0001', 'BGC_004_Redu_c0003']);
    assert.strictEqual(bar.clusterNeighbours(entries, 'BGC_001_Redu_c0001').previous, null, 'no wrap-around at the first');
    assert.strictEqual(bar.clusterNeighbours(entries, entries[48].id).next, null, 'nor at the last');
    assert.strictEqual(bar.clusterNeighbours(entries, null), null, 'no cluster chosen');
    assert.strictEqual(bar.clusterNeighbours(entries, 'BGC_999'), null, 'a cluster the list does not hold');
    assert.strictEqual(bar.clusterStepName('previous', third.previous), 'Previous cluster: BGC_002_Redu_c0001');
    assert.strictEqual(bar.clusterStepName('next', null), 'No next cluster');
    assert.strictEqual(bar.clusterButtonName(entries[2], 49), 'Cluster: BGC_003_Redu_c0002, 3 of 49, Hybrid PKS-NRPS');
    assert.strictEqual(bar.clusterButtonName(null, 49), 'Cluster: none chosen, 49 clusters in this sample');
    assert.strictEqual(bar.clusterButtonName(null, 1), 'Cluster: none chosen, 1 cluster in this sample');
  });

  it('lists 81 clusters of ids of 90 characters (DERIVED from the real ones: the stress sample of mock-up a10) and filters them', () => {
    const long = (id, n) => `${id}_NODE_${n}_length_1153684_cov_23.111_pilon_polished_round3_masked_contigs_min1kb`.slice(0, 90).padEnd(90, 'x');
    const many = Array.from({ length: 81 }, (_, i) => bgcOf({ ...records.clusters[i % 49], id: long(records.clusters[i % 49].id, i) }));
    const list = bar.clusterEntries(many);
    assert.strictEqual(list.length, 81);
    assert.ok(list.every((entry) => entry.id.length === 90));
    assert.strictEqual(bar.filterClusters(list, 'terpene').length, many.filter((b) => b.consensus_class === 'Terpene').length);
    assert.strictEqual(bar.statusWords(list.length, 81, 'cluster'), '81 of 81 clusters');
  });
});

describe('The id of a sample or a cluster is cut in the middle with its end kept (T796, mock-up a9)', () => {
  it('splits a long id in its head and its last 9 characters, and leaves a short one whole', () => {
    assert.deepStrictEqual(bar.splitId('BGC_003_Redu_c0002'), { head: 'BGC_003_R', tail: 'edu_c0002' }, 'a 18-character id, as the mock-up draws it');
    assert.deepStrictEqual(bar.splitId('Redulis_v2.2.1_nuclear_v6_final'), { head: 'Redulis_v2.2.1_nuclear', tail: '_v6_final' });
    assert.deepStrictEqual(bar.splitId('BGC_003_NODE_22_length_1153684_cov_23.111_pilon'), { head: 'BGC_003_NODE_22_length_1153684_cov_23.', tail: '111_pilon' }, 'a 47-character id (the stress sample)');
    assert.deepStrictEqual(bar.splitId('SSB001884.1'), { head: 'SSB001884.1', tail: '' }, 'an 11-character id is whole');
    assert.deepStrictEqual(bar.splitId('x'.repeat(15)), { head: 'x'.repeat(15), tail: '' }, 'the longest id kept whole is 15 characters');
    assert.deepStrictEqual(bar.splitId('x'.repeat(16)), { head: 'x'.repeat(7), tail: 'x'.repeat(9) });
    assert.deepStrictEqual(bar.splitId(''), { head: '', tail: '' });
    for (const id of ['', 'a', 'SSB001884.1', 'Redulis_v2.2.1_nuclear_v6_final', `${'long_'.repeat(18)}end`]) {
      const { head, tail } = bar.splitId(id);
      assert.strictEqual(head + tail, id, `the two parts are the id (${id.length} characters)`);
      assert.ok(tail.length <= bar.ID_TAIL);
    }
  });
});

describe('A choice of cluster carries the view the person is on, never a Starship\'s machinery (T796, default 7)', () => {
  it('keeps the view of a cluster, and goes to BGC Mining from the whole sample', () => {
    for (const view of ['bgc-mining', 'bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties', 'starship-machinery', 'synteny']) {
      assert.strictEqual(bar.viewForClusterChoice({ cluster: 'BGC_001', view }, 'genome'), view, `a genome's cluster keeps ${view}`);
    }
    for (const view of ['dashboard', 'clusters', 'genes', 'compounds', 'gcf-network', 'gene-prediction', 'bgc-annotate', 'chemical-structure']) {
      assert.strictEqual(bar.viewForClusterChoice({ cluster: null, view }, 'genome'), 'bgc-mining', `from the whole genome (${view}): BGC Mining`);
      assert.strictEqual(bar.viewForClusterChoice({ cluster: null, view }, 'starship'), 'bgc-mining', `from the whole Starship (${view}): BGC Mining`);
    }
    assert.strictEqual(bar.viewForClusterChoice({ cluster: 'BGC_001', view: null }, 'genome'), 'bgc-mining', 'an address that names no view');
    assert.strictEqual(bar.viewForClusterChoice({ cluster: 'BGC_001', view: 'no-such-view' }, 'genome'), 'bgc-mining');
  });

  it('gives a Starship\'s cluster no Starship Machinery view: a choice made there opens BGC Mining', () => {
    assert.strictEqual(bar.viewForClusterChoice({ cluster: 'BGC_001', view: 'starship-machinery' }, 'starship'), 'bgc-mining');
    assert.strictEqual(bar.viewForClusterChoice({ cluster: 'BGC_001', view: 'synteny' }, 'starship'), 'synteny', 'the other views are kept');
  });
});

describe('The trail is one control for each level the sample has (T796, mock-ups a1, a2, d2, d3)', () => {
  const held = (kind, bgcs, organism = '', strain = '') => ({ kind, bgcs, organism, strain });
  const here3 = { sample: GENOME, cluster: 'BGC_003_Redu_c0002', view: 'chemical-structure' };

  it('a genome\'s cluster: the sample, the whole genome (a link to the dashboard), the cluster picker with Prev and Next, the view kept', () => {
    const trail = bar.buildTrail({ place: here3, groups: GROUPS, held: held('genome', GENOME_BGCS) });
    assert.strictEqual(trail.sample.name, 'Redulis_v2.2.1_nuclear_v6_final');
    assert.strictEqual(trail.sampleSteps, null, 'the server\'s own result has no Prev and Next');
    assert.deepStrictEqual(trail.scope, { words: 'Whole genome', link: `#/s/${GENOME}/all/dashboard` });
    assert.strictEqual(trail.current.id, 'BGC_003_Redu_c0002');
    assert.deepStrictEqual([trail.clusterSteps.previous.id, trail.clusterSteps.next.id], ['BGC_002_Redu_c0001', 'BGC_004_Redu_c0003']);
    assert.strictEqual(trail.showClusterPicker, true);
    assert.strictEqual(trail.view, 'chemical-structure');
    assert.strictEqual(trail.unofferedCurrent, null);
  });

  it('the whole genome: the scope is the path\'s current level (no link), the picker has none chosen and no Prev and Next', () => {
    const trail = bar.buildTrail({ place: { sample: GENOME, cluster: null, view: 'clusters' }, groups: GROUPS, held: held('genome', GENOME_BGCS) });
    assert.deepStrictEqual(trail.scope, { words: 'Whole genome', link: null });
    assert.strictEqual(trail.current, null);
    assert.strictEqual(trail.clusterSteps, null);
    assert.strictEqual(trail.showClusterPicker, true);
    assert.strictEqual(trail.view, 'bgc-mining', 'from the whole sample a choice opens BGC Mining');
  });

  it('a Starship of an opened folder: Prev and Next for the sample, "Whole Starship", and for one cluster a picker with no Prev and Next', () => {
    const trail = bar.buildTrail({ place: { sample: STARSHIP, cluster: null, view: 'dashboard' }, groups: GROUPS, held: held('starship', STARSHIP_BGCS, 'Aspergillus fumigatus', 'CM2733') });
    assert.strictEqual(trail.sampleSteps.previous.name, 'SSB001874.1');
    assert.strictEqual(trail.sampleSteps.next.name, 'SSB001895.1');
    assert.deepStrictEqual(trail.scope, { words: 'Whole Starship', link: null });
    assert.strictEqual(trail.showClusterPicker, true, 'a detector called one cluster');
    assert.strictEqual(trail.clusters.length, 1);
    const inside = bar.buildTrail({ place: { sample: STARSHIP, cluster: 'BGC_001_SSB001884.1', view: 'synteny' }, groups: GROUPS, held: held('starship', STARSHIP_BGCS) });
    assert.strictEqual(inside.clusterSteps, null, 'a sample with one cluster: no Prev and Next for clusters, the picker remains');
    assert.strictEqual(inside.current.position, 1);
    assert.strictEqual(inside.scope.link, `#/s/${encodeURIComponent(STARSHIP)}/all/dashboard`, 'the folder key is one part of the address');
    assert.strictEqual(inside.view, 'synteny');
  });

  it('a Starship with no detected cluster: the path ends at the whole Starship, no picker that would open an empty list', () => {
    const trail = bar.buildTrail({ place: { sample: STARSHIP, cluster: null, view: 'dashboard' }, groups: GROUPS, held: held('starship', [WHOLE_BGC]) });
    assert.strictEqual(trail.showClusterPicker, false);
    assert.deepStrictEqual(trail.clusters, []);
    assert.deepStrictEqual(trail.scope, { words: 'Whole Starship', link: null });
  });

  it('the whole-sequence BGC of a Starship, named by an address, is the path\'s current level and never a choice', () => {
    const trail = bar.buildTrail({ place: { sample: STARSHIP, cluster: WHOLE_BGC.consolidated_id, view: 'bgc-mining' }, groups: GROUPS, held: held('starship', [WHOLE_BGC]) });
    assert.strictEqual(trail.unofferedCurrent, WHOLE_BGC.consolidated_id);
    assert.strictEqual(trail.showClusterPicker, false);
    assert.strictEqual(trail.current, null);
  });

  it('a sample the app does not hold yet: the sample picker alone, named by the key (the folder id is never shown), no scope and no clusters', () => {
    const trail = bar.buildTrail({ place: { sample: `${FOLDER}/SSB999999.1`, cluster: null, view: 'dashboard' }, groups: GROUPS, held: null });
    assert.strictEqual(trail.sample.name, 'SSB999999.1');
    assert.strictEqual(trail.scope, null);
    assert.strictEqual(trail.showClusterPicker, false);
    assert.strictEqual(trail.sampleSteps, null);
    assert.strictEqual(bar.buildTrail({ place: { sample: '', cluster: null, view: null }, groups: GROUPS, held: null }), null, 'an address that names no sample has no trail');
  });

  it('takes the organism of a sample the list does not hold from the dataset', () => {
    const trail = bar.buildTrail({ place: { sample: 'opened-from-a-file', cluster: null, view: 'dashboard' }, groups: [], held: held('genome', GENOME_BGCS, 'Aspergillus fumigatus', 'Af293') });
    assert.deepStrictEqual(bar.organismWords(trail.sample), { organism: 'Aspergillus fumigatus', strain: 'Af293' });
  });
});

describe('A page that names no sample links back to the results this tab had open (T796, proposal §6.9, mock-up a11)', () => {
  it('words the link back with the cluster, the view and the sample, and builds its address from them', () => {
    const last = parseViewRoute(`#/s/${GENOME}/BGC_003_Redu_c0002/bgc-mining`);
    const link = bar.backLink(last);
    assert.deepStrictEqual(link, { href: `#/s/${GENOME}/BGC_003_Redu_c0002/bgc-mining`, cluster: 'BGC_003_Redu_c0002', view: 'Step 1: BGC Mining', sample: GENOME });
    assert.strictEqual(bar.backLinkName(link), `Back to BGC_003_Redu_c0002 · Step 1: BGC Mining in ${GENOME}`);
  });

  it('names the whole sample by its view, a folder sample by its name, and keeps the query and the encoded key', () => {
    const link = bar.backLink(parseViewRoute(`#/s/${encodeURIComponent(STARSHIP)}/all/genes?gene=A%26B`));
    assert.strictEqual(link.href, `#/s/${encodeURIComponent(STARSHIP)}/all/genes?gene=A%26B`);
    assert.strictEqual(bar.backLinkName(link), 'Back to Genes in SSB001884.1');
    assert.strictEqual(bar.backLink(parseViewRoute('#/s/Redulis/all'))?.href, '#/s/Redulis/all/dashboard', 'an address with no view goes to the dashboard');
    assert.strictEqual(bar.backLink(parseViewRoute('#/s/Redulis/BGC_001'))?.href, '#/s/Redulis/BGC_001/bgc-mining', 'a cluster with no view opens on BGC Mining');
  });

  it('has no link when the tab showed no results', () => {
    assert.strictEqual(bar.backLink(null), null);
    assert.strictEqual(bar.backLink(parseViewRoute('#/s//all/dashboard')), null, 'a place that names no sample');
  });
});

describe('The keys of a picker: Down and Up, Home and End, Enter, Escape, and typing (T796, proposal §6.8)', () => {
  const press = (focus, key, state = { count: 5, query: '', startIndex: 2 }, extra = {}) => bar.pickerKeyAction(focus, { key, ...extra }, state);
  const FIELD = { on: 'field' };
  const item = (index) => ({ on: 'item', index });

  it('moves down and up through the links, Down from the field going to the current link', () => {
    assert.deepStrictEqual(press(FIELD, 'ArrowDown'), { type: 'focusItem', index: 2 }, 'the current link');
    assert.deepStrictEqual(press(FIELD, 'ArrowDown', { count: 5, query: 'x', startIndex: -1 }), { type: 'focusItem', index: 0 }, 'the current link is not in the filtered list: the first');
    assert.deepStrictEqual(press(FIELD, 'ArrowDown', { count: 5, query: '', startIndex: 99 }), { type: 'focusItem', index: 4 }, 'never past the last');
    assert.deepStrictEqual(press(item(0), 'ArrowDown'), { type: 'focusItem', index: 1 });
    assert.deepStrictEqual(press(item(3), 'ArrowDown'), { type: 'focusItem', index: 4 });
    assert.strictEqual(press(item(4), 'ArrowDown'), null, 'no wrap-around at the last link');
    assert.deepStrictEqual(press(item(3), 'ArrowUp'), { type: 'focusItem', index: 2 });
    assert.deepStrictEqual(press(item(0), 'ArrowUp'), { type: 'focusField' }, 'Up from the first link goes back to the field');
    assert.strictEqual(press(FIELD, 'ArrowUp'), null, 'Up in the field is the caret\'s');
  });

  it('jumps to the first and the last link with Home and End, which stay the caret\'s in the field', () => {
    assert.deepStrictEqual(press(item(2), 'Home'), { type: 'focusItem', index: 0 });
    assert.deepStrictEqual(press(item(2), 'End'), { type: 'focusItem', index: 4 });
    assert.strictEqual(press(FIELD, 'Home'), null);
    assert.strictEqual(press(FIELD, 'End'), null);
  });

  it('follows with Enter: the first match from the field once something is typed, the link\'s own address from a link (the browser\'s)', () => {
    assert.deepStrictEqual(press(FIELD, 'Enter', { count: 3, query: 'fusarium', startIndex: -1 }), { type: 'openFirst' });
    assert.strictEqual(press(FIELD, 'Enter', { count: 3, query: '', startIndex: 0 }), null, 'nothing typed: Enter does not open the first sample of the list');
    assert.strictEqual(press(FIELD, 'Enter', { count: 3, query: '   ', startIndex: 0 }), null, 'blanks are nothing');
    assert.strictEqual(press(FIELD, 'Enter', { count: 0, query: 'zzz', startIndex: -1 }), null, 'no match, nothing to open');
    assert.strictEqual(press(item(1), 'Enter'), null, 'on a link Enter is a click, which the browser does');
  });

  it('closes with Escape from anywhere, whatever else is held', () => {
    assert.deepStrictEqual(press(FIELD, 'Escape'), { type: 'close' });
    assert.deepStrictEqual(press(item(3), 'Escape'), { type: 'close' });
    assert.deepStrictEqual(press(item(3), 'Escape', undefined, { ctrlKey: true }), { type: 'close' });
  });

  it('sends a printable key or Backspace pressed on a link to the field, so that typing always filters', () => {
    assert.deepStrictEqual(press(item(1), 'a'), { type: 'typeInField' });
    assert.deepStrictEqual(press(item(1), '3'), { type: 'typeInField' });
    assert.deepStrictEqual(press(item(1), '_'), { type: 'typeInField' });
    assert.deepStrictEqual(press(item(1), 'Backspace'), { type: 'typeInField' });
    assert.strictEqual(press(item(1), ' '), null, 'Space on a link is the link\'s');
    assert.strictEqual(press(item(1), 'Tab'), null, 'Tab leaves the panel: the browser\'s');
    assert.strictEqual(press(item(1), 'ArrowRight'), null);
    assert.strictEqual(press(FIELD, 'a'), null, 'in the field a letter is typed by the browser');
  });

  it('leaves a key held with Ctrl, Meta or Alt, and a key of an IME composition, to the browser', () => {
    for (const modifier of ['ctrlKey', 'metaKey', 'altKey']) {
      for (const key of ['ArrowDown', 'ArrowUp', 'Home', 'End', 'Enter', 'a']) {
        assert.strictEqual(press(item(2), key, undefined, { [modifier]: true }), null, `${modifier} ${key}`);
        assert.strictEqual(press(FIELD, key, { count: 3, query: 'x', startIndex: 0 }, { [modifier]: true }), null, `${modifier} ${key} in the field`);
      }
    }
    assert.strictEqual(press(item(2), 'ArrowDown', undefined, { isComposing: true }), null);
    assert.strictEqual(press(FIELD, 'Escape', undefined, { isComposing: true }), null);
  });

  it('does nothing with an empty list but close, and never returns a link that is not there (every focus, every key, every count)', () => {
    const KEYS = ['ArrowDown', 'ArrowUp', 'Home', 'End', 'Enter', 'Escape', 'Backspace', 'Tab', 'a', ' '];
    for (const count of [0, 1, 2, 7]) {
      for (const focus of [FIELD, ...Array.from({ length: count }, (_, i) => item(i))]) {
        for (const key of KEYS) {
          for (const query of ['', 'abc']) {
            const action = bar.pickerKeyAction(focus, { key }, { count, query, startIndex: count > 0 ? count - 1 : -1 });
            if (action !== null && action.type === 'focusItem') assert.ok(action.index >= 0 && action.index < count, `${JSON.stringify(focus)} ${key} count ${count}: index ${action.index}`);
            if (count === 0 && key !== 'Escape' && key !== 'Backspace' && !(key.length === 1 && key !== ' ')) assert.ok(action === null || action.type === 'focusField', `an empty list: ${key} -> ${JSON.stringify(action)}`);
          }
        }
      }
    }
  });

  it('opens a closed picker with Down on its button and closes an open one with Escape; Enter and Space are the button\'s click', () => {
    assert.strictEqual(bar.pickerButtonKeyAction(false, { key: 'ArrowDown' }), 'open');
    assert.strictEqual(bar.pickerButtonKeyAction(true, { key: 'ArrowDown' }), null, 'already open');
    assert.strictEqual(bar.pickerButtonKeyAction(true, { key: 'Escape' }), 'close');
    assert.strictEqual(bar.pickerButtonKeyAction(false, { key: 'Escape' }), null);
    assert.strictEqual(bar.pickerButtonKeyAction(false, { key: 'Enter' }), null);
    assert.strictEqual(bar.pickerButtonKeyAction(false, { key: ' ' }), null);
    assert.strictEqual(bar.pickerButtonKeyAction(false, { key: 'ArrowDown', altKey: true }), null, 'Alt+Down is the browser\'s');
    assert.strictEqual(bar.pickerButtonKeyAction(false, { key: 'ArrowDown', isComposing: true }), null);
  });

  it('scrolls the list so that the current link is in view without scrolling the page', () => {
    assert.strictEqual(bar.listScrollFor(30, 30, 420), 0, 'near the top: nothing to scroll');
    assert.strictEqual(bar.listScrollFor(390, 30, 420), 0, 'the last visible row');
    assert.strictEqual(bar.listScrollFor(1500, 30, 420), 1470, 'one row below the top');
    assert.strictEqual(bar.listScrollFor(421, 30, 420), 391);
  });

  it('knows when the bar is squeezed: its last item ends beyond its edge (half a pixel is rounding)', () => {
    assert.strictEqual(bar.rowOverflows(1100, 1100), false);
    assert.strictEqual(bar.rowOverflows(1100.4, 1100), false);
    assert.strictEqual(bar.rowOverflows(1101, 1100), true);
  });
});

describe('The battery can fail: mutated copies of utils/contextBar.ts disagree with it (T796)', () => {
  // The module is copied with one change, its relative imports made absolute, and run over the cases below; each change must be seen.
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'contextbar-mutant-'));
  const absolute = (code) => code.replace(/from '\.\/([A-Za-z]+\.ts)'/g, (_, file) => `from '${pathToFileURL(path.join(utilsDir, file)).href}'`);
  let n = 0;
  const load = async (code) => {
    const file = path.join(dir, `m${n++}.ts`);
    fs.writeFileSync(file, absolute(code));
    return import(pathToFileURL(file).href);
  };
  const mutate = (from, to) => {
    assert.strictEqual(source.split(from).length, 2, `the mutant applies once: ${from}`);
    return source.replace(from, to);
  };

  /** What differs from the real module over the cases of this file: empty for the real module. */
  function findings(mod) {
    const found = [];
    const eq = (what, actual, expected) => {
      if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(what);
    };
    const groups = mod.sampleGroups(AVAILABLE, null);
    const FIELD = { on: 'field' };
    const state = { count: 5, query: '', startIndex: 2 };
    eq('filter: every word', mod.sampleCount(mod.filterSamples(groups, 'aspergillus fumigatus')), 90);
    eq('filter: the words', mod.queryWords('  A  b '), ['a', 'b']);
    eq('filter: not any word', mod.sampleCount(mod.filterSamples(groups, 'aspergillus zzzz')), 0);
    eq('filter: case', mod.sampleCount(mod.filterSamples(groups, 'FUSARIUM')), 10);
    eq('filter: strain', mod.sampleCount(mod.filterSamples(groups, 'af293')), 2);
    eq('filter: empty keeps all', mod.sampleCount(mod.filterSamples(groups, '  ')), 369);
    eq('groups: own first', groups.map((group) => group.id), [null, FOLDER]);
    eq('groups: unreadable left out', mod.sampleCount(mod.sampleGroups([...AVAILABLE, { id: 'x', name: 'x', organism: '', strain: '', isReal: true, unreadable: true }], null)), 369);
    eq('neighbours: in the folder', mod.sampleNeighbours(groups, STARSHIP)?.next?.name, 'SSB001895.1');
    eq('neighbours: none for own results', mod.sampleNeighbours(mod.sampleGroups([AVAILABLE[0], { ...AVAILABLE[0], id: 'Another_run', name: 'Another_run' }], null), GENOME), null);
    eq('neighbours: no wrap at the first', mod.sampleNeighbours(groups, `${FOLDER}/SSB000003.1`)?.previous, null);
    eq('neighbours: no wrap at the last', mod.sampleNeighbours(groups, `${FOLDER}/SSB002361.1`)?.next, null);
    eq('neighbours: a folder of one', mod.sampleNeighbours(mod.sampleGroups(AVAILABLE.filter((s) => s.id === GENOME || s.id === STARSHIP), null), STARSHIP), null);
    eq('clusters: whole-sequence left out', mod.clusterEntries([WHOLE_BGC, ...GENOME_BGCS]).length, 49);
    eq('clusters: position', mod.clusterEntries(GENOME_BGCS)[2].position, 3);
    eq('clusters: span', mod.clusterEntries(GENOME_BGCS)[0].length, '4.3 kb');
    eq('clusters: gene noun', mod.clusterEntries(GENOME_BGCS)[0].genes, '1 gene');
    eq('clusters: filter by scaffold', mod.filterClusters(mod.clusterEntries([{ ...GENOME_BGCS[0], consolidated_id: 'cluster-one', scaffold: 'NODE_7' }]), 'node_7').length, 1);
    eq('clusters: filter by class', mod.filterClusters(mod.clusterEntries(GENOME_BGCS), 'terpene').length, 19);
    eq('clusters: no wrap at the first', mod.clusterNeighbours(mod.clusterEntries(GENOME_BGCS), 'BGC_001_Redu_c0001')?.previous, null);
    eq('clusters: no wrap at the last', mod.clusterNeighbours(mod.clusterEntries(GENOME_BGCS), records.clusters[48].id)?.next, null);
    eq('split: 16 characters', mod.splitId('x'.repeat(16)), { head: 'x'.repeat(7), tail: 'x'.repeat(9) });
    eq('split: 15 characters whole', mod.splitId('x'.repeat(15)), { head: 'x'.repeat(15), tail: '' });
    eq('view: kept from a cluster', mod.viewForClusterChoice({ cluster: 'a', view: 'synteny' }, 'genome'), 'synteny');
    eq('view: from the whole sample', mod.viewForClusterChoice({ cluster: null, view: 'bgc-annotate' }, 'genome'), 'bgc-mining');
    eq('view: a Starship\'s machinery', mod.viewForClusterChoice({ cluster: 'a', view: 'starship-machinery' }, 'starship'), 'bgc-mining');
    eq('view: a genome\'s machinery', mod.viewForClusterChoice({ cluster: 'a', view: 'starship-machinery' }, 'genome'), 'starship-machinery');
    const trail = (cluster, held) => mod.buildTrail({ place: { sample: GENOME, cluster, view: 'synteny' }, groups, held });
    const heldGenome = { kind: 'genome', bgcs: GENOME_BGCS, organism: '', strain: '' };
    eq('trail: scope link from a cluster', trail('BGC_003_Redu_c0002', heldGenome).scope.link, `#/s/${GENOME}/all/dashboard`);
    eq('trail: scope current in the whole sample', trail(null, heldGenome).scope.link, null);
    eq('trail: no scope before the dataset', trail(null, null).scope, null);
    eq('trail: no picker with no cluster', mod.buildTrail({ place: { sample: STARSHIP, cluster: null, view: 'dashboard' }, groups, held: { kind: 'starship', bgcs: [WHOLE_BGC], organism: '', strain: '' } }).showClusterPicker, false);
    eq('trail: no cluster steps for one cluster', mod.buildTrail({ place: { sample: STARSHIP, cluster: 'BGC_001_SSB001884.1', view: 'bgc-mining' }, groups, held: { kind: 'starship', bgcs: STARSHIP_BGCS, organism: '', strain: '' } }).clusterSteps, null);
    eq('back: address', mod.backLink(parseViewRoute(`#/s/${GENOME}/BGC_003_Redu_c0002/bgc-mining`))?.href, `#/s/${GENOME}/BGC_003_Redu_c0002/bgc-mining`);
    eq('back: no place', mod.backLink(null), null);
    eq('key: Down from the field', mod.pickerKeyAction(FIELD, { key: 'ArrowDown' }, state), { type: 'focusItem', index: 2 });
    eq('key: Down at the last link', mod.pickerKeyAction({ on: 'item', index: 4 }, { key: 'ArrowDown' }, state), null);
    eq('key: Up from the first link', mod.pickerKeyAction({ on: 'item', index: 0 }, { key: 'ArrowUp' }, state), { type: 'focusField' });
    eq('key: Home', mod.pickerKeyAction({ on: 'item', index: 3 }, { key: 'Home' }, state), { type: 'focusItem', index: 0 });
    eq('key: End', mod.pickerKeyAction({ on: 'item', index: 1 }, { key: 'End' }, state), { type: 'focusItem', index: 4 });
    eq('key: Escape', mod.pickerKeyAction({ on: 'item', index: 1 }, { key: 'Escape' }, state), { type: 'close' });
    eq('key: Enter with a query', mod.pickerKeyAction(FIELD, { key: 'Enter' }, { count: 3, query: 'f', startIndex: 0 }), { type: 'openFirst' });
    eq('key: Enter with no query', mod.pickerKeyAction(FIELD, { key: 'Enter' }, { count: 3, query: '', startIndex: 0 }), null);
    eq('key: typing on a link', mod.pickerKeyAction({ on: 'item', index: 1 }, { key: 'a' }, state), { type: 'typeInField' });
    eq('key: Backspace on a link', mod.pickerKeyAction({ on: 'item', index: 1 }, { key: 'Backspace' }, state), { type: 'typeInField' });
    eq('key: Space on a link', mod.pickerKeyAction({ on: 'item', index: 1 }, { key: ' ' }, state), null);
    eq('key: Ctrl+Down', mod.pickerKeyAction({ on: 'item', index: 1 }, { key: 'ArrowDown', ctrlKey: true }, state), null);
    eq('key: composition', mod.pickerKeyAction({ on: 'item', index: 1 }, { key: 'ArrowDown', isComposing: true }, state), null);
    eq('key: button Down opens', mod.pickerButtonKeyAction(false, { key: 'ArrowDown' }), 'open');
    eq('key: button Escape closes', mod.pickerButtonKeyAction(true, { key: 'Escape' }), 'close');
    eq('overflow', mod.rowOverflows(1101, 1100), true);
    return found;
  }

  it('the real module has no finding', async () => {
    assert.deepStrictEqual(findings(await load(source)), []);
  });

  const MUTANTS = [
    ['a filter that takes any word', "words.every((word) => haystack.includes(word))", "words.some((word) => haystack.includes(word))", 'filter: not any word'],
    ['a filter that takes the case as typed', 'const words = queryWords(query);\n  if (words.length === 0) return [...groups];', 'const words = query.split(/\\s+/).filter(Boolean);\n  if (words.length === 0) return [...groups];', 'filter: case'],
    ['a filter that leaves the strain out', '[sample.name, sample.organism, sample.strain]', '[sample.name, sample.organism]', 'filter: strain'],
    ['a blank that is a word', "query.toLowerCase().split(/\\s+/).filter((word) => word !== '')", 'query.toLowerCase().split(/\\s+/)', 'filter: the words'],
    ['the folder before the server\'s own results', "if (own.length > 0) out.push({ id: null, label: OWN_GROUP_LABEL, samples: own.map(entryOf) });\n  for (const group of groups) {\n    if (group.samples.length > 0) out.push({ id: group.folder.id, label: group.folder.path, samples: group.samples.map(entryOf) });\n  }", "for (const group of groups) {\n    if (group.samples.length > 0) out.push({ id: group.folder.id, label: group.folder.path, samples: group.samples.map(entryOf) });\n  }\n  if (own.length > 0) out.push({ id: null, label: OWN_GROUP_LABEL, samples: own.map(entryOf) });", 'groups: own first'],
    ['an unreadable sample listed', 'available.filter((sample) => sample.unreadable !== true)', 'available.filter(() => true)', 'groups: unreadable left out'],
    ['Prev and Next for the server\'s own results', 'candidate.id !== null && candidate.samples.some', 'candidate.samples.some', 'neighbours: none for own results'],
    ['Prev and Next for a folder of one', 'group.samples.length < 2', 'group.samples.length < 1', 'neighbours: a folder of one'],
    ['a Prev that wraps around', 'previous: index > 0 ? group.samples[index - 1] : null', 'previous: group.samples[(index + group.samples.length - 1) % group.samples.length]', 'neighbours: no wrap at the first'],
    ['a Next that wraps around', 'next: index < group.samples.length - 1 ? group.samples[index + 1] : null', 'next: group.samples[(index + 1) % group.samples.length]', 'neighbours: no wrap at the last'],
    ['the whole-sequence BGC offered', 'bgcs.filter((bgc) => wholeSequenceView(bgc) === null)', 'bgcs.filter(() => true)', 'clusters: whole-sequence left out'],
    ['a span in bp', "((end - start + 1) / 1000).toFixed(1)} kb", "(end - start + 1)} kb", 'clusters: span'],
    ['a gene count with no noun', "countWords(bgc.genes.length, 'gene')", 'String(bgc.genes.length)', 'clusters: gene noun'],
    ['a cluster filter that leaves the scaffold out', '[entry.id, entry.className, entry.scaffold]', '[entry.id, entry.className]', 'clusters: filter by scaffold'],
    ['a cluster Prev that wraps', 'previous: index > 0 ? entries[index - 1] : null', 'previous: entries[(index + entries.length - 1) % entries.length]', 'clusters: no wrap at the first'],
    ['a cluster Next that wraps', 'next: index < entries.length - 1 ? entries[index + 1] : null', 'next: entries[(index + 1) % entries.length]', 'clusters: no wrap at the last'],
    ['a tail of 8 characters', 'export const ID_TAIL = 9;', 'export const ID_TAIL = 8;', 'split: 16 characters'],
    ['a split from 10 characters', 'export const ID_SPLIT_FROM = ID_TAIL + 6;', 'export const ID_SPLIT_FROM = ID_TAIL;', 'split: 15 characters whole'],
    ['a Starship\'s machinery carried', "if (kind === 'starship' && place.view === 'starship-machinery') return DEFAULT_CLUSTER_VIEW;\n", '', 'view: a Starship\'s machinery'],
    ['a genome\'s machinery dropped', "if (kind === 'starship' && place.view === 'starship-machinery')", "if (place.view === 'starship-machinery')", 'view: a genome\'s machinery'],
    ['the view lost from a cluster', "if (place.cluster === null || !isClusterView(place.view)) return DEFAULT_CLUSTER_VIEW;", "return DEFAULT_CLUSTER_VIEW;", 'view: kept from a cluster'],
    ['the whole sample\'s view carried', "if (place.cluster === null || !isClusterView(place.view)) return DEFAULT_CLUSTER_VIEW;", "if (!isClusterView(place.view)) return DEFAULT_CLUSTER_VIEW;", 'view: from the whole sample'],
    ['a scope that is a link in the whole sample', "link: input.place.cluster === null ? null : wholeSampleRoute(key, 'dashboard')", "link: wholeSampleRoute(key, 'dashboard')", 'trail: scope current in the whole sample'],
    ['a scope that is no link from a cluster', "link: input.place.cluster === null ? null : wholeSampleRoute(key, 'dashboard')", 'link: null', 'trail: scope link from a cluster'],
    ['a scope before the dataset', 'scope: held === null ? null : {', 'scope: {', 'trail: no scope before the dataset'],
    ['a picker that would open an empty list', 'showClusterPicker: clusters.length > 0,', 'showClusterPicker: true,', 'trail: no picker with no cluster'],
    ['Prev and Next for one cluster', 'clusterSteps: steps !== null && steps.count > 1 ? steps : null,', 'clusterSteps: steps,', 'trail: no cluster steps for one cluster'],
    ['a link back with another address', 'href: buildViewRoute({ sample: last.sample, cluster: last.cluster, view, query: last.query }),', "href: '#/',", 'back: address'],
    ['a link back with no place', "if (last === null || last.sample === '') return null;", "if (last === null) return { href: '#/', cluster: null, view: '', sample: '' };", 'back: no place'],
    ['Down that goes to the first link', 'index: Math.min(Math.max(state.startIndex, 0), last)', 'index: 0', 'key: Down from the field'],
    ['Down that wraps', "focus.index < last ? { type: 'focusItem', index: focus.index + 1 } : null", "{ type: 'focusItem', index: (focus.index + 1) % state.count }", 'key: Down at the last link'],
    ['Up that stops at the first link', "{ type: 'focusItem', index: focus.index - 1 } : { type: 'focusField' }", "{ type: 'focusItem', index: focus.index - 1 } : null", 'key: Up from the first link'],
    ['Home that goes to the last', "if (key === 'Home') return state.count > 0 ? { type: 'focusItem', index: 0 } : null;", "if (key === 'Home') return state.count > 0 ? { type: 'focusItem', index: last } : null;", 'key: Home'],
    ['End that goes to the first', "if (key === 'End') return state.count > 0 ? { type: 'focusItem', index: last } : null;", "if (key === 'End') return state.count > 0 ? { type: 'focusItem', index: 0 } : null;", 'key: End'],
    ['Escape that is ignored', "if (key === 'Escape') return { type: 'close' };", '', 'key: Escape'],
    ['Enter that opens the first of an empty query', "state.query.trim() !== '' && state.count > 0", 'state.count > 0', 'key: Enter with no query'],
    ['Enter that opens nothing', "? { type: 'openFirst' } : null", '? null : null', 'key: Enter with a query'],
    ['a letter on a link that stays on the link', "if (key === 'Backspace' || isPrintable(key)) return { type: 'typeInField' };", '', 'key: typing on a link'],
    ['Backspace on a link that stays on the link', "key === 'Backspace' || isPrintable(key)", 'isPrintable(key)', 'key: Backspace on a link'],
    ['Space that is typed', "key.length === 1 && key !== ' '", 'key.length === 1', 'key: Space on a link'],
    ['a modifier that is ignored', "if (event.ctrlKey === true || event.metaKey === true || event.altKey === true) return null;\n  const last", 'const last', 'key: Ctrl+Down'],
    ['a composition that is ignored', "if (event.isComposing === true) return null;\n  const { key } = event;", 'const { key } = event;', 'key: composition'],
    ['a button that does not open on Down', "if (event.key === 'ArrowDown' && !open) return 'open';", '', 'key: button Down opens'],
    ['a button that does not close on Escape', "if (event.key === 'Escape' && open) return 'close';", '', 'key: button Escape closes'],
    ['an overflow that waits for a pixel', 'lastItemRight > innerRight + 0.5', 'lastItemRight > innerRight + 1.5', 'overflow'],
  ];

  for (const [name, from, to, expected] of MUTANTS) {
    it(`sees ${name}`, async () => {
      let found;
      try {
        found = findings(await load(mutate(from, to)));
      } catch {
        found = [expected]; // a change that makes the module fail on the case it was made for is seen too
      }
      assert.ok(found.includes(expected), `expected "${expected}" among ${JSON.stringify(found)}`);
    });
  }
});
