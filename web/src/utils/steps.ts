/**
 * The steps of the pipeline: the ONE place the web spells a step number and a step's title (T253, decision 30,
 * `docs/pipeline_five_steps.md` §1, §3.7, §3.8). Five analysis steps (1 to 5) every run makes and, since T553, opt-in Gene Prediction (board
 * decision 65): its badge is "Step 0" and the five keep "Step N".
 *
 * A step is named by its function everywhere in the interface; its number is only its place in the order of the stages and
 * appears in a badge ("Step 3"), never in a sentence. Every badge, navigation label, stage, tab and page title reads it from
 * here, and `frontendGuidelines.test.mjs` fails a `Step <digit>` written anywhere else in `web/src`.
 *
 * - `STEPS` mirrors `src/funsuite_bgc_np/pipeline_steps.py` (`STEPS`: id, number, title, the steps it waits for):
 *   `steps.test.mjs` reads that file and compares the two, so they cannot drift. The ids are the kebab-case step ids: the
 *   web's stage ids and routes.
 * - A web job's stages come from the server (`GET /api/pipeline/tools` → `stages`, built from the same Python map), read
 *   through `readStages()`, so the progress page shows the stages the backend sends (T122) and refuses a shape it does not
 *   know.
 * - A job record or a catalogue without `pipeline_layout` (written by a server that predates the five-step renumbering) is
 *   not drawn: it gets the one generic message `PREDATES_FIVE_STEPS` (decision 39), never numbered stages it would misname.
 *
 * Pure: nothing is imported, so `steps.test.mjs` runs it without a browser.
 */

export type StepId =
  | 'gene-prediction'
  | 'bgc-mining'
  | 'bgc-annotate'
  | 'chemical-structure'
  | 'chemical-classification'
  | 'bioactivity-properties';

// `as const`: a step id stays its literal type in an object or array (a `StepId`), never widened to `string`.
export const GENE_PREDICTION = 'gene-prediction' as const;
export const BGC_MINING = 'bgc-mining' as const;
export const BGC_ANNOTATE = 'bgc-annotate' as const;
export const CHEMICAL_STRUCTURE = 'chemical-structure' as const;
export const CHEMICAL_CLASSIFICATION = 'chemical-classification' as const;
export const BIOACTIVITY_PROPERTIES = 'bioactivity-properties' as const;

export interface PipelineStep {
  /** The kebab-case step id: the stage id of a web job and the route of the step's page. */
  readonly id: StepId;
  /** The step's place in the order of the stages: the number of its badge. */
  readonly order: number;
  /** The display title ("Chemical Structure"). */
  readonly title: string;
  /** The steps it starts after (BGC Annotate and Chemical Structure both start after BGC Mining, and run side by side; Chemical Classification waits for both: the join of T602). */
  readonly after: readonly StepId[];
}

/** The steps, in their order (opt-in Gene Prediction first): the same as `STEPS` of `src/funsuite_bgc_np/pipeline_steps.py` (`steps.test.mjs`). */
export const STEPS: readonly PipelineStep[] = [
  { id: GENE_PREDICTION, order: 0, title: 'Gene Prediction', after: [] },
  { id: BGC_MINING, order: 1, title: 'BGC Mining', after: [] },
  { id: BGC_ANNOTATE, order: 2, title: 'BGC Annotate', after: [BGC_MINING] },
  { id: CHEMICAL_STRUCTURE, order: 3, title: 'Chemical Structure', after: [BGC_MINING] },
  { id: CHEMICAL_CLASSIFICATION, order: 4, title: 'Chemical Classification', after: [CHEMICAL_STRUCTURE, BGC_ANNOTATE] },
  { id: BIOACTIVITY_PROPERTIES, order: 5, title: 'Bioactivity & Properties', after: [CHEMICAL_CLASSIFICATION] },
];

/** The five analysis steps (numbers 1 to 5): the steps every run makes. Opt-in Gene Prediction is not one of them (`ANALYSIS_STEPS` of `pipeline_steps.py`). */
export const ANALYSIS_STEPS: readonly PipelineStep[] = STEPS.filter((step) => step.order >= 1);

const BY_ID: ReadonlyMap<string, PipelineStep> = new Map(STEPS.map((step) => [step.id, step]));

/** Is `value` one of the step ids? */
export function isStepId(value: unknown): value is StepId {
  return typeof value === 'string' && BY_ID.has(value);
}

/** The step named `id`; an unknown id is an error naming the steps (a typo must not render as an empty badge). */
export function pipelineStep(id: StepId): PipelineStep {
  const step = BY_ID.get(id);
  if (!step) throw new Error(`unknown pipeline step ${JSON.stringify(id)}; the steps are ${STEPS.map((s) => s.id).join(', ')}`);
  return step;
}

/** "Step 3": the badge of a step, the one place a step number is spelled. */
export function stepBadge(id: StepId): string {
  return `Step ${pipelineStep(id).order}`;
}

/** "Chemical Structure": the step's display title. */
export function stepTitle(id: StepId): string {
  return pipelineStep(id).title;
}

/** "Step 3: Chemical Structure": badge and title, for a navigation label, a tab or a page heading. */
export function stepLabel(id: StepId): string {
  return `${stepBadge(id)}: ${stepTitle(id)}`;
}

/**
 * The OLD address of a step's page (`docs/pipeline_five_steps.md` §3.8), or null for a step with no page: kept to READ the addresses the app wrote before T795 (an old link, a
 * bookmark), which `utils/sampleViews.ts` `legacyRedirect` sends to the new address of the place (`#/s/<sample>/all/<view>`, written by `utils/viewRoute.ts` only). Every step has a
 * page since BGC Annotate's (T351; its tab on the BGC page is T281's); the type stays partial so a step added to the catalogue without a page is a null here, not a wrong route.
 */
export const STEP_ROUTES: Readonly<Partial<Record<StepId, string>>> = {
  [GENE_PREDICTION]: '#/gene-prediction',
  [BGC_MINING]: '#/bgc-mining',
  [BGC_ANNOTATE]: '#/bgc-annotate',
  [CHEMICAL_STRUCTURE]: '#/chemical-structure',
  [CHEMICAL_CLASSIFICATION]: '#/chemical-classification',
  [BIOACTIVITY_PROPERTIES]: '#/bioactivity-properties',
};

/** `#/dashboard`, the BGC Mining overview's older address, is an old address of that page too (§3.8). */
const ROUTE_ALIASES: Readonly<Record<string, StepId>> = { '#/dashboard': BGC_MINING };

/** The old route of a step's page, or null when the step has no page. */
export function stepRoute(id: StepId): string | null {
  return STEP_ROUTES[id] ?? null;
}

/** The step whose page the OLD route `route` showed, or null for any other route. */
export function stepOfRoute(route: string): StepId | null {
  const alias = ROUTE_ALIASES[route];
  if (alias) return alias;
  for (const step of STEPS) if (STEP_ROUTES[step.id] === route) return step.id;
  return null;
}

/** The steps that have a page, in their order (the navigation's step items; the navigation shows opt-in Gene Prediction's tab only for a dataset that records it). */
export function stepsWithPages(): readonly PipelineStep[] {
  return STEPS.filter((step) => stepRoute(step.id) !== null);
}

// ---------------------------------------------------------------------------------------------------------------------
// The server's stages (`GET /api/pipeline/tools`) and the layout of a job record
// ---------------------------------------------------------------------------------------------------------------------

/** The layout a five-step job record and catalogue carry (`job_manager.PIPELINE_LAYOUT`). */
export const PIPELINE_LAYOUT = 5;

/**
 * The one message for a job record (or the server's list of stages) written before the five-step renumbering (decision 39):
 * its stages are numbered the old way, so the page draws none of them.
 */
export const PREDATES_FIVE_STEPS = 'This job predates the five-step layout; re-run the pipeline on this sample.';

/** Was `record` (a job, or the server's catalogue) written before the five-step layout? Keyed on `pipeline_layout` alone. */
export function predatesFiveSteps(record: { pipeline_layout?: unknown } | null | undefined): boolean {
  return !!record && record.pipeline_layout !== PIPELINE_LAYOUT;
}

/** One stage of a web job, as the server sends it (`job_manager.PIPELINE_STAGES`). */
export interface StageInfo {
  /** The step's kebab-case id. */
  id: StepId;
  /** The step's number: the order of the stages. */
  order: number;
  /** "Step 3". */
  badge: string;
  /** "Chemical Structure". */
  title: string;
  /** The stages it starts after. */
  after: StepId[];
  /** What the stage runs without a card of its own. */
  alsoRuns: string[];
  /**
   * An opt-in stage (Gene Prediction, T553): a job runs it only when its box was ticked; the job record's `requested_stages` says whether it was. A
   * server that predates T553 sends none: false.
   */
  optIn: boolean;
}

const isStringArray = (value: unknown): value is string[] => Array.isArray(value) && value.every((v) => typeof v === 'string');

/**
 * The server's stages, checked: a list of step ids, each with its order, badge, title, `after` and `alsoRuns` (and `optIn`, absent from a
 * server that predates opt-in Gene Prediction). The
 * values are the server's (the page shows what the backend sends); anything else is an error that says what was wrong.
 */
export function readStages(value: unknown): StageInfo[] {
  if (!Array.isArray(value)) throw new Error("The server's list of stages is not a list.");
  return value.map((entry, index) => {
    const stage = (entry ?? {}) as Record<string, unknown>;
    if (
      !isStepId(stage.id) ||
      typeof stage.order !== 'number' ||
      typeof stage.badge !== 'string' ||
      typeof stage.title !== 'string' ||
      !isStringArray(stage.after) ||
      !stage.after.every(isStepId) ||
      !isStringArray(stage.alsoRuns) ||
      (stage.optIn !== undefined && typeof stage.optIn !== 'boolean')
    ) {
      throw new Error(`Stage ${index + 1} of the server's list is not in the expected shape (id, order, badge, title, after, alsoRuns, optIn).`);
    }
    return {
      id: stage.id,
      order: stage.order,
      badge: stage.badge,
      title: stage.title,
      after: [...stage.after] as StepId[],
      alsoRuns: [...stage.alsoRuns],
      optIn: stage.optIn === true,
    };
  });
}

/**
 * The stages grouped by when they can start, in order: a stage's column is one more than the latest column of the stages it
 * starts after. Stages in one column start together and run side by side (BGC Annotate and Chemical Structure, both after BGC
 * Mining). Within a column the order of the list is kept.
 */
export function stageColumns<T extends { id: string; after: readonly string[] }>(stages: readonly T[]): T[][] {
  const byId = new Map(stages.map((stage) => [stage.id, stage]));
  const depth = new Map<string, number>();
  const depthOf = (stage: T, seen: Set<string>): number => {
    const known = depth.get(stage.id);
    if (known !== undefined) return known;
    if (seen.has(stage.id)) throw new Error(`the stages wait for each other in a cycle through ${stage.id}`);
    seen.add(stage.id);
    let value = 0;
    for (const prior of stage.after) {
      const before = byId.get(prior);
      if (before) value = Math.max(value, depthOf(before, seen) + 1);
    }
    depth.set(stage.id, value);
    return value;
  };
  const columns: T[][] = [];
  for (const stage of stages) {
    const column = depthOf(stage, new Set());
    while (columns.length <= column) columns.push([]);
    columns[column].push(stage);
  }
  return columns.filter((column) => column.length > 0);
}
