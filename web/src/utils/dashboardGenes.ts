/**
 * The genes a dashboard counts, and the counts of its Gene Annotation section (T801; `docs/redesign/proposal.md` section 6.14 and 6.18, the function `gene_annotation` of
 * `docs/redesign/tools/build_sections.py`).
 *
 * A dashboard does not read a gene's record: `readDashboardGenes` takes each gene through the readers the app already has (`utils/annotationRecord.ts`: `geneAnnotation`, `geneProduct`;
 * `stepZeroGenes` for the genes of a Gene Prediction sequence, in and outside every BGC) into one flat, typed row, `DashboardGene`, and every tally below counts those rows, with the
 * helpers of `utils/dashboardTallies.ts`. The web computes no statistic: a count is a count of records, a gene with no recorded value is in no part of a chart (it is "not recorded",
 * never a zero, never another value), and a gene BGC Annotate gave no summary has `summarised` false and contributes to no annotation count. The tests feed the tallies the gene rows of the
 * real Starships (`docs/redesign/mockups/data/viz_starship_*.json`) and compare them with the numbers the approved pages print.
 *
 * Pure: no rendering, so `dashboardGenes.test.mjs` runs it without a browser.
 */
import type { AnnotationRole, ConsolidatedBGC, ConsolidatedSampleReport, GeneFeature, IntegrityKind, IntegrityVerdictSource, OutsideBgcGene } from '../types/bgc';
import { captainWords } from './captainOrientation.ts';
import { CLASS_LABELS, EVIDENCE_LEVELS, ROLE_WORDS, SECRETION_CLASSES, SECRETION_CLASS_WORDS, classWordFor, geneAnnotation, geneHostLocalization, geneProduct, geneSelfResistance, geneVirulence, stepZeroGenes } from './annotationRecord.ts';
import type { CazyFamiliesView, GeneScope } from './annotationRecord.ts';
import { readsStepZeroOutput } from './genePrediction.ts';
import { tally, tallyBy } from './dashboardTallies.ts';
import type { Counted } from './dashboardTallies.ts';

/** One gene as a dashboard counts it. Every field is what a reader of the app gave for the gene; `null` is "not recorded" (BGC Annotate gave the gene no summary, or the field is empty). */
export interface DashboardGene {
  locusTag: string;
  /** 1-based inclusive. */
  start: number;
  end: number;
  strand: number | null;
  /** The clusters (BGCs a detector called) that list the gene; `[]` for a gene in none. */
  clusterIds: string[];
  /** BGC Annotate has a summary of the gene. */
  summarised: boolean;
  role: string | null;
  level: string | null;
  proteinClass: string | null;
  /** The class in the words of the dataset's input (`classWordFor`: a starfish YR call is a `captain` on a Starship and a `candidate captain` on a genome). */
  classWord: string | null;
  subclass: string | null;
  /** The product as the gene table prints it (`geneProduct`), `null` for a gene with no summary. Named `productName`: no view property is called `product` (the T310 scan reads the name). */
  productName: string | null;
  /** `product_source` as recorded: `input_annotation`, `funsuite:<rung>`, `none`; `null` for a gene with no summary. */
  productSource: string | null;
  /** DeepLoc's top label, `null` where none is recorded. */
  localization: string | null;
  /** The review flags the gene carries, by name. */
  flags: string[];
  /** The accepted EC numbers. */
  ec: string[];
  /** The verdict of the integrity check (T277's residue check, antiSMASH's active-site finder for a PKS domain, a Starship component's state), as `competent`, `degraded`, `truncated_model`, `not_assessed` or `not_applicable`; `null` where no check ran on the gene or the gene has no summary. */
  integrity: string | null;
  /** Which integrity check the verdict is of (T820): `catalytic` (an enzyme) or `domain` (a protein that is no enzyme); `null` where no check applies, none ran, the gene has no summary or the report was written before the kinds. */
  integrityKind: IntegrityKind | null;
  /** Which check gave the verdict (T824): `pirsr` is InterProScan's PIRSR rule, positive only; `null` where none is recorded (a report written before the sources, or no verdict). */
  integritySource: IntegrityVerdictSource | null;
  /** The CAZy families the gene carries (T810): `not_recorded` for a result written before them, and for a gene with no summary. */
  cazy: CazyFamiliesView;
  /** The classical-secretion class the summary records (T481), `null` where none is recorded. */
  secretionClass: string | null;
  /** The number of transmembrane helices (T501): `null` is NOT ASSESSED (no transmembrane source assessed the protein, or the gene has no summary), never 0. */
  tmCount: number | null;
  /** The GPI proxy's reading the summary records (`positive`, `negative`, ...), `null` where none is recorded. */
  gpiProxy: string | null;
  /** The gene's virulence statement (T686, policy P19), `null` where the summary carries no block. A statement is a claim only by `claims`. */
  virulenceAxis: { association: string | null; claims: boolean; level: string | null; kinds: string[]; predictedRole: string | null } | null;
  /** The gene's resistance-track block (T694, policy P6): the candidate flag, the copies of its marker outside every cluster and its place against the core extent; `null` where the summary carries none. */
  selfResistance: { candidate: boolean | null; copiesOutside: number | null; inCoreExtent: boolean | null; targetPanelStatus: string | null } | null;
  /**
   * Where LOCALIZER predicts the protein would go once it is inside a PLANT cell (T831): the status and the compartments called (`[]` with `assessed` is a RESULT, not missing data).
   * `null` where the summary carries no block (a result written before the card, or a run the host gate stopped), never "nothing is targeted". NOT the fungal cell's localization.
   */
  hostLocalization: { status: string; compartments: string[] } | null;
}

export type DashboardGenes = { state: 'genes'; genes: DashboardGene[] } | { state: 'not_recorded' };

/** One gene as a row: the summary of BGC Annotate through the app's reader, the clusters that list it by the join of the Gene Prediction sequence. */
function rowOf(gene: GeneFeature | OutsideBgcGene, scope: GeneScope, clusterIds: string[], report: Pick<ConsolidatedSampleReport, 'metadata'>): DashboardGene {
  const view = geneAnnotation(gene, scope, captainWords(report));
  const base = { locusTag: gene.locus_tag, start: gene.start, end: gene.end, strand: typeof gene.strand === 'number' ? gene.strand : null, clusterIds };
  if (view.state !== 'annotated') {
    return {
      ...base,
      summarised: false,
      role: null,
      level: null,
      proteinClass: null,
      classWord: null,
      subclass: null,
      productName: null,
      productSource: null,
      localization: null,
      flags: [],
      ec: [],
      integrity: null,
      integrityKind: null,
      integritySource: null,
      cazy: { state: 'not_recorded', all: [], catalytic: [], modules: [] },
      secretionClass: null,
      tmCount: null,
      gpiProxy: null,
      virulenceAxis: null,
      selfResistance: null,
      hostLocalization: null,
    };
  }
  const summary = view.gene;
  const product = geneProduct(gene);
  const virulence = geneVirulence(summary);
  const resistance = geneSelfResistance(summary);
  const host = geneHostLocalization(summary);
  return {
    ...base,
    summarised: true,
    role: summary.role,
    level: summary.level,
    proteinClass: summary.classId,
    classWord: summary.classId === null ? null : classWordFor(summary.classId, captainWords(report)),
    subclass: summary.subclass,
    productName: product.name,
    productSource: product.state === 'recorded' ? product.source : null,
    localization: summary.localizationRecord.top,
    flags: summary.flags.map((flag) => flag.flag),
    ec: summary.ec,
    integrity: summary.integrity.state === 'value' ? summary.integrity.value.status : null,
    integrityKind: summary.integrity.state === 'value' ? summary.integrity.value.kind : null,
    integritySource: summary.integrity.state === 'value' ? summary.integrity.value.source : null,
    cazy: summary.cazyFamilies,
    secretionClass: summary.localizationRecord.secretionClass,
    tmCount: summary.tmCount.state === 'value' ? summary.tmCount.value : null,
    gpiProxy: summary.localizationRecord.gpiProxy,
    virulenceAxis:
      virulence.state === 'block'
        ? { association: virulence.block.association, claims: virulence.block.claims, level: virulence.block.level, kinds: virulence.block.kinds.map((kind) => kind.key), predictedRole: virulence.block.predictedRole }
        : null,
    selfResistance:
      resistance.state === 'block' && summary.selfResistanceRecord !== null
        ? {
            candidate: summary.selfResistanceRecord.candidate,
            copiesOutside: summary.selfResistanceRecord.copiesOutside,
            inCoreExtent: summary.selfResistanceRecord.inCoreExtent,
            targetPanelStatus: summary.selfResistanceRecord.targetPanelStatus,
          }
        : null,
    // T831: the status and the compartments as the block records them; an assessed gene with no call keeps `[]`, which the panel counts as a result
    hostLocalization: host.state === 'not_recorded' ? null : { status: host.state, compartments: host.state === 'assessed' ? host.calls.map((call) => call.compartment) : [] },
  };
}

/**
 * Every gene of a Gene Prediction sequence, in coordinate order, as a row (the genes of the BGCs and the genes no BGC lists: `stepZeroGenes`). A dataset that is not a Starship, or whose
 * BGC Mining report does not record the genes outside the BGCs, is `not_recorded`: the dashboard draws nothing it would have to complete by inference.
 */
export function readDashboardGenes(report: Pick<ConsolidatedSampleReport, 'bgcs' | 'genes_outside_bgcs' | 'metadata'>): DashboardGenes {
  const fromGenePrediction = readsStepZeroOutput(report);
  if (!fromGenePrediction) return { state: 'not_recorded' };
  const view = stepZeroGenes(report, fromGenePrediction);
  if (view.state !== 'genes') return { state: 'not_recorded' };
  return { state: 'genes', genes: view.genes.map((row) => rowOf(row.gene, view.scope, row.bgcIds, report)) };
}

/**
 * Every gene of a whole-genome result as a row: the genes the detected clusters list, once each (a gene two clusters list is in the first and says both in `clusterIds`), in the order of the
 * clusters. BGC Annotate annotates the genes of the clusters of a genome and no others, so every annotated gene of a genome is a gene of a cluster. A result that records no cluster is
 * `not_recorded`; a Starship (Gene Prediction's output) has its own reader, `readDashboardGenes`, which also holds the genes outside every cluster.
 */
export function readGenomeGenes(report: Pick<ConsolidatedSampleReport, 'bgcs' | 'metadata'>): DashboardGenes {
  const clusters = report.bgcs ?? [];
  if (clusters.length === 0) return { state: 'not_recorded' };
  const seen = new Map<string, { gene: GeneFeature; scope: ConsolidatedBGC; ids: string[] }>();
  for (const bgc of clusters) {
    for (const gene of bgc.genes ?? []) {
      const known = seen.get(gene.locus_tag);
      if (known === undefined) seen.set(gene.locus_tag, { gene, scope: bgc, ids: [bgc.consolidated_id] });
      else if (!known.ids.includes(bgc.consolidated_id)) known.ids.push(bgc.consolidated_id);
    }
  }
  return { state: 'genes', genes: [...seen.values()].map((entry) => rowOf(entry.gene, entry.scope, entry.ids, report)) };
}

// ---------------------------------------------------------------------------------------------------------------------
// The words
// ---------------------------------------------------------------------------------------------------------------------

/** The roles that say a gene has no assigned role. */
const NO_ASSIGNED_ROLE: ReadonlySet<string> = new Set(['unknown', 'unknown_conserved']);

/** The role in the words of reconciliation's template summaries; a role this build does not know is printed as recorded. */
export const roleWords = (role: string): string => (Object.prototype.hasOwnProperty.call(ROLE_WORDS, role) ? ROLE_WORDS[role as AnnotationRole] : role);

/**
 * The source of a product name, in a few words, in the order of the naming rules (policy P18): the input's own label first, then the rungs of the ladder, then no name. The rungs are those of
 * `PRODUCT_RUNG_LABELS`; `dashboardGenes.test.mjs` fails when one is missing here. The placeholder the producer writes for a gene no rung names is never spelled in the app: the words are "No name found".
 */
export const NAMING_WORDS: Readonly<Record<string, string>> = {
  input_annotation: 'Input annotation',
  N0_starship_component: 'Starship component',
  N0b_characterized_gene: 'Characterized gene',
  N1_enzyme_name: 'Enzyme name (EC)',
  N1b_syntenic_curated_name: 'Syntenic curated name',
  N2_core_architecture_name: 'Core architecture',
  N3_reference_name: 'Reference name',
  N4_family_name: 'Family name',
  N5_ko_definition: 'KEGG ortholog',
  N6_interpro_name: 'InterPro entry',
  N6a_signed_member_name: 'Signed CDD or PANTHER name',
  N6b_superfamily_name: 'Signed superfamily name',
  N6c_signature_identifier: 'Signature identifier',
  N6d_structure_label_name: 'Structural-neighbour label',
  none: 'No name found',
};

/** The review flags, in short words (the 18 flags of `annotation_vocab.yaml`); `dashboardGenes.test.mjs` keeps the keys equal to `FLAG_NAMES`. */
export const REVIEW_FLAG_WORDS: Readonly<Record<string, string>> = {
  no_usable_translation: 'No usable translation',
  housekeeping_candidate: 'Housekeeping candidate',
  dirigent_like_candidate: 'Dirigent-like candidate',
  core_ml_only: 'Core call from a learned model only',
  core_disagreement: 'Detectors disagree on the core',
  core_or_tailoring_ambiguous: 'Scaffold enzyme here, possibly a tailoring enzyme',
  membership_support_weak: 'Weak support for cluster membership',
  tm_unchecked: 'Membrane topology unchecked',
  tf_without_dbd_check_gene_model: 'Regulator call without a DNA-binding check',
  possible_split_tf: 'Possibly a split regulator',
  dbd_motif_noncanonical: 'Non-canonical DNA-binding motif',
  possible_fused_gene_model: 'Possibly a fused gene model',
  tm_topology_not_assessed: 'Membrane topology not assessed',
  transport_role_withheld: 'Transport role withheld',
  e1_without_integrity_check: 'E1 enzyme without an integrity check',
  e1_truncated_integrity: 'E1 with a truncated catalytic domain',
  e1_degraded_as_reference: 'E1 with a degraded domain, as in its reference',
  structure_te_like: 'Structural neighbours suggest a transposon',
};

/** The words of a flag; one this build does not know is printed as recorded, the underscores as spaces. */
export const reviewFlagWords = (flag: string): string => REVIEW_FLAG_WORDS[flag] ?? flag.replace(/_/g, ' ');

/** The words of a naming source; `funsuite:<rung>` is its rung, an unknown rung or source is printed as recorded. */
export function namingWords(source: string): string {
  const key = source.startsWith('funsuite:') ? source.slice('funsuite:'.length) : source;
  return NAMING_WORDS[key] ?? key;
}

// ---------------------------------------------------------------------------------------------------------------------
// The counts of Gene Annotation
// ---------------------------------------------------------------------------------------------------------------------

/** The heading figures. A role count is `null` (not drawn) where no gene has the role: "0 transporters" is not said. */
export interface GeneAnnotationFigures {
  genes: number;
  withRole: number;
  atE1OrE2: number;
  named: number;
  withEc: number;
  transporters: number | null;
  regulation: number | null;
}

/** The genes BGC Annotate gave an assigned role (any role but unknown and unknown, conserved). */
export const hasAssignedRole = (gene: DashboardGene): boolean => gene.role !== null && !NO_ASSIGNED_ROLE.has(gene.role);

/** A gene is named when its product source is the input's own label or a rung of the naming ladder (not `none`, not "no summary"). */
export const isNamed = (gene: DashboardGene): boolean => gene.productSource !== null && gene.productSource !== 'none';

export function geneAnnotationFigures(genes: readonly DashboardGene[]): GeneAnnotationFigures {
  const roleCount = (role: string): number | null => {
    const n = genes.filter((gene) => gene.role === role).length;
    return n > 0 ? n : null;
  };
  return {
    genes: genes.length,
    withRole: genes.filter(hasAssignedRole).length,
    atE1OrE2: genes.filter((gene) => gene.level === 'E1' || gene.level === 'E2').length,
    named: genes.filter(isNamed).length,
    withEc: genes.filter((gene) => gene.ec.length > 0).length,
    transporters: roleCount('transport'),
    regulation: roleCount('regulation'),
  };
}

/** The genes by role, the commonest first. A gene with no role is in none of them. */
export const roleTally = (genes: readonly DashboardGene[]): Counted<string> => tallyBy(genes, (gene) => gene.role);

export interface LevelByRoleRow {
  role: string;
  /** E1 to E5: the genes of the role at each level; a level with none is absent. */
  levels: Readonly<Record<string, number>>;
}

/** For each role (the commonest first), its genes by evidence level. */
export function levelByRole(genes: readonly DashboardGene[]): LevelByRoleRow[] {
  return roleTally(genes).map(([role]) => ({
    role,
    levels: Object.fromEntries(tallyBy(genes.filter((gene) => gene.role === role), (gene) => gene.level).sort((a, b) => EVIDENCE_LEVELS.indexOf(a[0] as never) - EVIDENCE_LEVELS.indexOf(b[0] as never))),
  }));
}

export interface ProteinClassRow {
  classId: string;
  /** The class in the words of the dataset's input. */
  word: string;
  genes: number;
  /** The role most of the class's genes carry: the bar takes its colour. */
  role: string | null;
}

/** How many classes the panel lists. */
export const PROTEIN_CLASSES_SHOWN = 12;

/** The protein classes, the commonest first, at most `limit` of them, with how many there were. */
export function proteinClasses(genes: readonly DashboardGene[], limit: number = PROTEIN_CLASSES_SHOWN): { rows: ProteinClassRow[]; of: number } {
  const classes = tallyBy(genes, (gene) => gene.proteinClass);
  const rows = classes.slice(0, limit).map(([classId, n]): ProteinClassRow => {
    const members = genes.filter((gene) => gene.proteinClass === classId);
    return { classId, word: members.find((gene) => gene.classWord !== null)?.classWord ?? CLASS_LABELS[classId] ?? classId, genes: n, role: roleTally(members)[0]?.[0] ?? null };
  });
  return { rows, of: classes.length };
}

/** The genes by DeepLoc's top label, the commonest first. */
export const localizationTally = (genes: readonly DashboardGene[]): Counted<string> => tallyBy(genes, (gene) => gene.localization);

/** The genes by the source of their product name, in the order of the naming rules; a source that is not in the ladder follows it, in the order of its count. */
export function namingTally(genes: readonly DashboardGene[]): { source: string; words: string; genes: number }[] {
  const counted = new Map(tallyBy(genes, (gene) => gene.productSource));
  const keyOf = (source: string): string => (source.startsWith('funsuite:') ? source.slice('funsuite:'.length) : source);
  const known = Object.keys(NAMING_WORDS);
  const ladder = known.flatMap((key) => {
    const entries = [...counted.entries()].filter(([source]) => keyOf(source) === key);
    const n = entries.reduce((sum, [, count]) => sum + count, 0);
    return n > 0 ? [{ source: entries[0][0], words: NAMING_WORDS[key], genes: n }] : [];
  });
  const rest = [...counted.entries()].filter(([source]) => !known.includes(keyOf(source))).sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1));
  return [...ladder, ...rest.map(([source, n]) => ({ source, words: namingWords(source), genes: n }))];
}

/** The genes by review flag (a gene with two flags is in two rows), the commonest first. */
export function flagTally(genes: readonly DashboardGene[]): Counted<string> {
  return tally(genes.flatMap((gene) => gene.flags));
}

export interface TopologyTable {
  /** The secretion classes some gene has, in the order of the classes (the strongest claim first). */
  rows: { key: string; label: string }[];
  /** The numbers of membrane helices some gene has (`0`, `1`, `2–6`, `7–11`, `12+`), then `Not assessed` where a gene's count was not assessed. */
  cols: { key: string; label: string }[];
  /** `values[r][c]`: the genes of row r and column c. */
  values: number[][];
  /** The genes the GPI proxy reads as anchored: the proxy's own call (T481), counted once in a line under the table. */
  anchored: number;
}

/** The bins of the number of membrane helices, as the table's columns: a short head each, because five columns and a total share a third of the page. */
export const HELIX_BINS: readonly { key: string; label: string; low: number; high: number }[] = [
  { key: '0', label: '0', low: 0, high: 0 },
  { key: '1', label: '1', low: 1, high: 1 },
  { key: '2-6', label: '2–6', low: 2, high: 6 },
  { key: '7-11', label: '7–11', low: 7, high: 11 },
  { key: '12+', label: '12+', low: 12, high: Number.POSITIVE_INFINITY },
];

const NOT_ASSESSED_COLUMN = 'not_assessed';

/**
 * The genes by secretion class and by the number of transmembrane helices: one table in place of two lists, because the two readings explain each other (rule BA-25). Only the genes the summary gives
 * a secretion class are counted; a gene with no helix count is in the `Not assessed` column, never in `0`. `null` when the table would have one row and one column: there is nothing to cross.
 */
export function topologyTable(genes: readonly DashboardGene[]): TopologyTable | null {
  const read = genes.filter((gene) => gene.secretionClass !== null);
  if (read.length === 0) return null;
  const binOf = (gene: DashboardGene): string => (gene.tmCount === null ? NOT_ASSESSED_COLUMN : (HELIX_BINS.find((bin) => gene.tmCount !== null && bin.low <= gene.tmCount && gene.tmCount <= bin.high)?.key ?? NOT_ASSESSED_COLUMN));
  const cols = HELIX_BINS.filter((bin) => read.some((gene) => binOf(gene) === bin.key)).map(({ key, label }) => ({ key, label }));
  if (read.some((gene) => binOf(gene) === NOT_ASSESSED_COLUMN)) cols.push({ key: NOT_ASSESSED_COLUMN, label: 'Not assessed' });
  const known: readonly string[] = SECRETION_CLASSES;
  const present = [...new Set(read.map((gene) => gene.secretionClass as string))];
  const order = [...known.filter((key) => present.includes(key)), ...present.filter((key) => !known.includes(key)).sort()];
  const rows = order.map((key) => ({ key, label: Object.prototype.hasOwnProperty.call(SECRETION_CLASS_WORDS, key) ? SECRETION_CLASS_WORDS[key as keyof typeof SECRETION_CLASS_WORDS] : key }));
  if (rows.length < 2 && cols.length < 2) return null;
  return {
    rows,
    cols,
    values: rows.map((row) => cols.map((col) => read.filter((gene) => gene.secretionClass === row.key && binOf(gene) === col.key).length)),
    anchored: read.filter((gene) => gene.gpiProxy === 'positive').length,
  };
}
