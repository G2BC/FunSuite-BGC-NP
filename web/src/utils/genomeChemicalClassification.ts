/**
 * Section 6 of the GENOME dashboard, Chemical Classification (T805; `docs/redesign/proposal.md` section 6.18, the function `chemical_classification` (genome branch) of
 * `docs/redesign/tools/build_sections.py`): the classes of the structures of record of every cluster and the classes of the clusters themselves. A Starship's section draws the classes of its one cluster
 * (`utils/chemicalClassificationDashboard.ts`); a genome has too many clusters for a chart of each, so this module counts them: the two hierarchies of the compounds, the substituents and the alternative
 * parents (the Starship's own builders, over every cluster), the clusters by the rule-based class, the consensus class against the rule-based class, and the CHAMOIS classes of every cluster as one banded table.
 *
 * Heading figures: the structures classified, the NP-Classifier pathways, the clusters with a CHAMOIS answer and the clusters with a rule-based class. A class is the tool's own word, passed on unchanged; a
 * cluster a tool gave no answer for is in none of its counts, and a cluster the step has no record for is in none of them. The web computes no statistic: every figure is a count of records.
 *
 * Pure: no rendering, so `genomeDashboard.test.mjs` runs it over the real records of the approved page.
 */
import { chamoisClassesByProbability, chamoisState, CHAMOIS_MIN_PROBABILITY } from './chamois.ts';
import { chamoisAnswered, compoundClassPanels, pathwaysFigure } from './chemicalClassificationDashboard.ts';
import type { ChamoisTablePanel, ChemicalClassificationPanel, ChemicalClassificationView, ClassAgreementPanel, RuleClassPanel } from './chemicalClassificationDashboard.ts';
import { RULE_NOT_ASSIGNED, ruleBasedClass } from './curatedClassification.ts';
import { tally } from './dashboardTallies.ts';
import { classesInOrder, classTone } from './genomeBgcPrediction.ts';
import type { GenomeCluster } from './genomeBgcPrediction.ts';

const n0 = (n: number): string => n.toLocaleString('en-US');

/** The most classes the CHAMOIS table has a row for, and the number of columns above which a column is a band and no longer an id. */
export const CHAMOIS_ROWS_SHOWN = 14;
export const CHAMOIS_BANDED_ABOVE = 50;

/** The tone of a rule-based class: the one of the consensus class of the same family, else the neutral grey. */
const RULE_TONE_OF: Readonly<Record<string, string>> = { Terpene: 'Terpene', Polyketide: 'PKS', NRP: 'NRPS', 'Polyketide+NRP': 'Hybrid PKS-NRPS', RiPP: 'RiPP' };
const NEUTRAL_TONE = '#cbd5e1';
const ruleTone = (word: string): string => (RULE_TONE_OF[word] === undefined ? NEUTRAL_TONE : classTone(RULE_TONE_OF[word]));

/** The CHAMOIS classes of each cluster with an answer, at the floor, in the order of the classes of the clusters. */
function chamoisTable(clusters: readonly GenomeCluster[]): ChamoisTablePanel | null {
  const answered = classesInOrder(clusters)
    .flatMap(({ members }) => members)
    .flatMap((cluster) => {
      const state = chamoisState(cluster.bgc.chemical_classification);
      return state !== null && state.kind === 'available' ? [{ cluster, classes: new Map(chamoisClassesByProbability(state.prediction).map((c) => [c.name, c.probability] as const)) }] : [];
    });
  const names = tally(answered.flatMap(({ classes }) => [...classes.keys()])).slice(0, CHAMOIS_ROWS_SHOWN);
  if (names.length === 0 || answered.length === 0) return null;
  const banded = answered.length > CHAMOIS_BANDED_ABOVE;
  // the legend of the bands follows the columns, which follow the classes of ALL the clusters like every other chart of the page
  const bands = [...new Set(answered.map(({ cluster }) => cluster.classWord))].map((classWord) => ({ classWord, tone: classTone(classWord) }));
  return {
    kind: 'chamoistable',
    key: 'chamois-table',
    title: 'CHAMOIS classes of each cluster',
    unit: `${n0(answered.length)} clusters with an antiSMASH region (columns); a filled cell is a class at probability ${CHAMOIS_MIN_PROBABILITY} or more, the stronger the shade the nearer to 1`,
    rule: 'CC-10',
    span: 12,
    columns: answered.map(({ cluster }) => ({ key: cluster.id, clusterId: cluster.id, shortId: cluster.shortId, classWord: cluster.classWord, tone: classTone(cluster.classWord) })),
    rows: names.map(([name, count]) => ({ key: name, name, clusters: count, cells: answered.map(({ classes }) => classes.get(name) ?? null) })),
    banded,
    bands,
    floor: CHAMOIS_MIN_PROBABILITY,
  };
}

/** Section 6 of a genome's dashboard; `null` for a genome with no detected cluster or no classification of any. */
export function genomeChemicalClassificationView(clusters: readonly GenomeCluster[]): ChemicalClassificationView | null {
  if (clusters.length === 0) return null;
  const compounds = compoundClassPanels(clusters);
  const ruleOf = new Map(clusters.map((cluster) => [cluster.id, ruleBasedClass(cluster.bgc.chemical_classification)] as const));
  const rule = tally([...ruleOf.values()]);
  const ruled = clusters.filter((cluster) => ruleOf.get(cluster.id) !== null).length;
  const panels: (ChemicalClassificationPanel | null)[] = [
    ...compounds.panels,
    rule.length === 0
      ? null
      : ({
          kind: 'ruleclass',
          key: 'rule-class',
          title: 'Rule-based class',
          unit: 'clusters',
          rule: null,
          span: 4,
          total: ruled,
          rows: rule.map(([word, count]) => ({ key: word, label: word, count, tone: ruleTone(word) })),
        } satisfies RuleClassPanel),
    rule.length === 0
      ? null
      : ({
          kind: 'agreement',
          key: 'class-agreement',
          title: 'Class of the cluster against the rule-based class',
          unit: 'clusters; rows are the consensus class of BGC Mining',
          rule: null,
          span: 8,
          cols: rule.map(([word]) => ({ key: word, label: word })),
          rows: classesInOrder(clusters).map(({ classWord, members }) => ({ key: classWord, classWord, values: rule.map(([word]) => members.filter((cluster) => ruleOf.get(cluster.id) === word).length) })),
        } satisfies ClassAgreementPanel),
    chamoisTable(clusters),
  ];
  const answered = chamoisAnswered(clusters);
  const assigned = rule.filter(([word]) => word !== RULE_NOT_ASSIGNED).reduce((sum, [, n]) => sum + n, 0);
  return {
    figures: [
      { value: compounds.classified || null, label: 'structures classified' },
      pathwaysFigure(compounds.pathways),
      { value: answered || null, label: answered === 1 ? 'cluster with a CHAMOIS answer' : 'clusters with a CHAMOIS answer' },
      { value: ruled === 0 ? null : assigned, label: 'with a rule-based class' },
    ],
    panels: panels.filter((panel): panel is ChemicalClassificationPanel => panel !== null),
  };
}
