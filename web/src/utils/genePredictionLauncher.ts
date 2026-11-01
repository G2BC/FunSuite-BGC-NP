/**
 * The launcher's opt-in Gene Prediction box, Gene Prediction (T553, board decision 65, T542 D2): what the server tells it and what that blocks.
 *
 * The box starts UNTICKED for every job (the CHAMOIS pattern, decision 15): a job that does not tick it runs exactly as before. Ticked, the server runs
 * `funsuite gene-prediction` before BGC Mining on the staged genome. Everything the box shows about the step comes from the server
 * (`GET /api/pipeline/gene-prediction`, read here by `readOptions`): the size limit it applies, the strategies and whether each can run now, the
 * ways to have the host genome's gene models and the note on NCBI. The page keeps no number of its own, and it names no strategy it was not told.
 *
 * **What the web runs.** The decided default strategy is `combined` (T559: the five predictors, the protein evidence, TSEBRA and the rescue) and the launcher
 * preselects it when the server lists it as runnable; `combined_evm` and the single-predictor strategies are offered as the server describes them. The server
 * refuses a strategy that cannot run, with the reason, and never runs one predictor in the place of the strategy it was asked for (T552's rule). Nothing here
 * picks a predictor silently.
 *
 * Pure: types and the step catalogue only, so `genePredictionLauncher.test.mjs` runs it without a browser.
 */
import type { HostModelsMode, LauncherToolAvailability } from '../services/api';
import { GENE_PREDICTION, stepTitle } from './steps.ts';

const TITLE = stepTitle(GENE_PREDICTION);

export interface StrategyOption {
  id: string;
  label: string;
  kind: 'default' | 'variant' | 'single_predictor';
  runnable: boolean;
  help: string;
  /** The setup tools the strategy needs, as the server lists them (the launcher checks each against the server's own pre-flight). */
  tools: string[];
  /** Why it cannot run now (the server's words), or null. */
  reason: string | null;
}

export interface HostModeOption {
  id: HostModelsMode;
  label: string;
  help: string;
}

export interface GenePredictionOptions {
  maxSequenceBp: number;
  defaultStrategy: string;
  strategies: StrategyOption[];
  hostModes: HostModeOption[];
  hostDefault: HostModelsMode;
  uploadExtensions: string[];
  maxUploadBytes: number;
  networkNote: string;
}

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);
const text = (value: unknown): string | null => (typeof value === 'string' && value.trim() !== '' ? value : null);
const MODES: readonly HostModelsMode[] = ['ncbi', 'offline', 'file', 'none'];
const isMode = (value: unknown): value is HostModelsMode => MODES.includes(value as HostModelsMode);

/**
 * The server's options, checked: an answer that is not the shape the server writes is an error naming what was wrong, never a default (the page
 * would otherwise show a limit or a strategy nobody sent).
 */
export function readOptions(raw: unknown): GenePredictionOptions {
  if (!isObject(raw)) throw new Error(`The server's ${TITLE} options are not an object.`);
  const limit = raw.max_sequence_bp;
  if (typeof limit !== 'number' || !Number.isInteger(limit) || limit < 1) throw new Error(`The server's ${TITLE} options do not state the size limit.`);
  const defaultStrategy = text(raw.default_strategy);
  if (defaultStrategy === null || !Array.isArray(raw.strategies)) throw new Error(`The server's ${TITLE} options do not list the strategies.`);
  const strategies: StrategyOption[] = raw.strategies.map((entry, index) => {
    const item = isObject(entry) ? entry : {};
    const id = text(item.id);
    const label = text(item.label);
    if (id === null || label === null || typeof item.runnable !== 'boolean' || (item.kind !== 'default' && item.kind !== 'variant' && item.kind !== 'single_predictor')) {
      throw new Error(`Strategy ${index + 1} of the server's ${TITLE} options is not in the expected shape (id, label, kind, runnable).`);
    }
    const tools = Array.isArray(item.tools) ? item.tools.filter((tool): tool is string => typeof tool === 'string') : [id];
    return { id, label, kind: item.kind, runnable: item.runnable, help: text(item.help) ?? '', tools, reason: text(item.reason) };
  });
  const host = isObject(raw.host_models) ? raw.host_models : null;
  if (host === null || !Array.isArray(host.modes) || !isMode(host.default)) throw new Error(`The server's ${TITLE} options do not list the host-genome model modes.`);
  const hostModes: HostModeOption[] = host.modes.map((entry, index) => {
    const item = isObject(entry) ? entry : {};
    const label = text(item.label);
    if (!isMode(item.id) || label === null) throw new Error(`Host-model mode ${index + 1} of the server's ${TITLE} options is not in the expected shape.`);
    return { id: item.id, label, help: text(item.help) ?? '' };
  });
  const extensions = Array.isArray(host.upload_extensions) ? host.upload_extensions.filter((e): e is string => typeof e === 'string') : [];
  const maxUpload = host.max_upload_bytes;
  const note = text(raw.network_note);
  if (note === null || typeof maxUpload !== 'number') throw new Error(`The server's ${TITLE} options do not carry the network note and the upload limit.`);
  return { maxSequenceBp: limit, defaultStrategy, strategies, hostModes, hostDefault: host.default, uploadExtensions: extensions, maxUploadBytes: maxUpload, networkNote: note };
}

/** The strategies that can run now, in the server's order. */
export const runnableStrategies = (options: GenePredictionOptions): StrategyOption[] => options.strategies.filter((strategy) => strategy.runnable);

/**
 * The strategy the box starts with: the decided default when it can run, else NONE (`null`): the person chooses, because the server runs exactly
 * the strategy it is sent and the page picks no predictor for them.
 */
export function initialStrategy(options: GenePredictionOptions): string | null {
  const preferred = options.strategies.find((strategy) => strategy.id === options.defaultStrategy);
  return preferred !== undefined && preferred.runnable ? preferred.id : null;
}

/** The decided default's own entry (to say why it cannot run), or null when the server lists none. */
export const defaultStrategyOption = (options: GenePredictionOptions): StrategyOption | null =>
  options.strategies.find((strategy) => strategy.id === options.defaultStrategy) ?? null;

/** What the person chose in the box. */
export interface LauncherChoice {
  strategy: string | null;
  hostMode: HostModelsMode;
  /** `file` mode: the name of the host-model file the server holds for the staged genome (uploaded and accepted), else null. */
  hostFileName: string | null;
}

export const HOST_FILE_PENDING = 'Choose the host-model file (a GFF3) to upload, or another way to have the host models.';
export const NO_STRATEGY_CHOSEN = `Choose how ${TITLE} predicts the genes: no strategy is chosen.`;

/** The setup tools a run needs (`required_tools_for_step`): the chosen strategy's tools (the server lists them; without the options, the strategy's own id), and minimap2 when host models are asked. */
export function toolsOf(choice: LauncherChoice, strategies: readonly StrategyOption[] = []): string[] {
  const listed = choice.strategy ? strategies.find((strategy) => strategy.id === choice.strategy)?.tools : undefined;
  return [...(choice.strategy ? (listed ?? [choice.strategy]) : []), ...(choice.hostMode !== 'none' ? ['minimap2'] : [])];
}

/**
 * What blocks starting a job with the box ticked, or null: no strategy chosen (the default cannot run and the person has not chosen), a host-model file
 * not yet uploaded, or a tool the server's own pre-flight says is not ready (the job would stop at its pre-flight). A strategy the server did not list
 * as runnable cannot be chosen, so it is never a blocker here; a tool the availability does not report (a server that predates T553) blocks nothing.
 */
export function launcherBlocker(options: GenePredictionOptions | null, availability: LauncherToolAvailability | null, choice: LauncherChoice): string | null {
  if (options === null) return null; // the box is not offered without the options; nothing to block
  if (choice.strategy === null) {
    const preferred = defaultStrategyOption(options);
    const why = preferred !== null && !preferred.runnable && preferred.reason ? ` The decided default ${preferred.label} cannot run: ${preferred.reason}` : '';
    return `${NO_STRATEGY_CHOSEN}${why}`;
  }
  const chosen = options.strategies.find((strategy) => strategy.id === choice.strategy);
  if (chosen === undefined || !chosen.runnable) return `${TITLE}: the strategy ${choice.strategy} cannot run on this server.`;
  if (choice.hostMode === 'file' && choice.hostFileName === null) return HOST_FILE_PENDING;
  const health = availability?.gene_prediction;
  if (health) {
    for (const tool of toolsOf(choice, options.strategies)) {
      const state = health[tool];
      if (state !== undefined && !state.ready) {
        return `${TITLE}: this server cannot run ${tool}: ${state.errors[0] ?? 'its pre-flight failed.'} Untick the ${TITLE} box, choose another way, or run 'funsuite setup --tools ${tool}' on the server.`;
      }
    }
  }
  return null;
}

/** The size limit in the box's words ("1,192,580 bp"), from the server's number. */
export const limitWords = (options: GenePredictionOptions): string => `${options.maxSequenceBp.toLocaleString('en-US')} bp`;

/**
 * Is the staged genome a sequence file alone: a FASTA with no GFF3 and no GenBank beside it? BGC Mining needs gene models and reads a FASTA only with a
 * GFF3, so the box says that ticking Gene Prediction predicts them. The names are the ones the upload staged; the extensions are the launcher's own table.
 */
export function fastaWithoutGff(files: readonly string[]): boolean {
  const lower = files.map((name) => name.toLowerCase());
  const has = (extensions: readonly string[]) => lower.some((name) => extensions.some((ext) => name.endsWith(ext)));
  return has(['.fasta', '.fna', '.fa']) && !has(['.gff', '.gff3']) && !has(['.gbk', '.gbff', '.gb', '.genbank']);
}

/**
 * What the launcher says of the CoreFinder box while the Gene Prediction box is ticked (T614, decided 2026-10-31): CoreFinder always runs with Gene Prediction, so the
 * box is ticked and cannot be unticked. Its input is then the whole sequence (not the BGCs) and it labels every protein BGC Annotate annotates; the 127-CDS cap of
 * the published classifier is `CoreFinder`'s own (`corefinder.MAX_CDS_PER_INPUT`, which `genePredictionLauncher.test.mjs` keeps equal).
 */
export const COREFINDER_WITH_STEP_0_NOTE = `Always on with ${TITLE}: CoreFinder reads every CDS and labels every protein that BGC Annotate then annotates. A sequence of at most 127 CDS is one CoreFinder input; a longer one is read in non-overlapping windows of at most 127 CDS.`;

/**
 * What the launcher says of BiG-SCAPE while the Gene Prediction box is ticked (T616, decided 2026-10-31: BGC Mining always skips BiG-SCAPE for a Gene Prediction input). The launcher has no
 * BiG-SCAPE box (it runs after every discovery), so the one line that says it runs automatically says instead that a Gene Prediction input never runs it: BGC Mining skips
 * it, and the report records `metadata.bigscape` as skipped with the producer's reason, which the GCF Network page and the BGC Explorer word unchanged.
 */
export const BIGSCAPE_WITH_STEP_0_NOTE = `Not run with ${TITLE}: BGC Mining always skips BiG-SCAPE for a Gene Prediction input, and the results say it was skipped.`;

/**
 * What the launcher says under the Gene Prediction box about starfish (T628, board decision 72, D1, decided 2026-10-31): Gene Prediction always runs starfish on its six gene
 * families, as CoreFinder always runs with it, so there is no box and no option; it records the state of each family locus and BGC Mining then skips starfish and reads this
 * run (the hand-off of T569). The BGC Mining starfish box keeps working for a genome input.
 */
export const STARFISH_WITH_STEP_0_NOTE = `Always on with ${TITLE}: it runs starfish on its six gene families (the YR captain family, DUF3723, FRE, MYB, NLR and PLP) and records a state for each family locus (intact, disrupted, truncated or remnant). BGC Mining then skips starfish and reads this run.`;

/** The sentence under the box when the staged genome is a FASTA alone. */
export const FASTA_ALONE_NOTE = `This genome is a FASTA with no GFF3: BGC Mining needs gene models and reads a FASTA only with one. Tick ${TITLE} to predict them (one record, up to the size limit).`;

// ---------------------------------------------------------------------------------------------------------------------
// The sample name
// ---------------------------------------------------------------------------------------------------------------------

/**
 * Why Gene Prediction cannot name its files after `sampleName`, or null: the outputs are `<sample>.gbk`, `.gff3` and `.faa`, so the name holds letters, digits,
 * '.', '-' and '_' only (`gene_prediction_job.sample_name_problem`, `safe_file_name`); a name the step would change is never silently changed.
 */
export function sampleNameProblem(sampleName: string): string | null {
  if (/^[A-Za-z0-9._-]+$/.test(sampleName)) return null;
  return `${TITLE} names its output files after the sample, so the sample name holds only letters, digits, '.', '-' and '_'. Rename the sample before starting.`;
}

// ---------------------------------------------------------------------------------------------------------------------
// The job's request, as the progress page words it
// ---------------------------------------------------------------------------------------------------------------------

/** How the host genome's gene models were had, in a clause (the server's `HOST_MODES` labels, shortened for a sentence). */
export const HOST_MODE_WORDS: Readonly<Record<HostModelsMode, string>> = {
  ncbi: 'fetched from NCBI at run time',
  offline: "offline: only the server's NCBI cache was read",
  file: 'read from a GFF3 file uploaded for this genome',
  none: 'none (predictions only)',
};

/** What the job record keeps of the Gene Prediction request (`GenePredictionRequest.as_record`), as the lines the progress page prints. */
export function requestLines(record: { strategy: string; host_models: HostModelsMode; max_sequence_bp: number; host_models_file?: string | null } | null): string[] {
  if (record === null) return [];
  const file = record.host_models === 'file' && record.host_models_file ? ` (${record.host_models_file})` : '';
  return [
    `Strategy: ${record.strategy}.`,
    `Host-genome gene models: ${HOST_MODE_WORDS[record.host_models] ?? record.host_models}${file}.`,
    `Size limit: ${record.max_sequence_bp.toLocaleString('en-US')} bp (the server's default; the web sets no threshold).`,
  ];
}
