/**
 * The colour of each step: the ONE place a step's hue is chosen, so a step has the same colour wherever the app draws one (the About page's
 * step panels, the home page's step tiles). Gene Prediction is teal, BGC Mining cyan, BGC Annotate indigo, Chemical Structure emerald,
 * Chemical Classification purple and Bioactivity & Properties amber: no two steps share a hue.
 *
 * Pure, like `steps.ts` (nothing is imported at run time), so `frontendGuidelines.test.mjs` can load it and compute the contrast of every
 * pair from Tailwind's palette. Tailwind finds a class only when its whole name is written in a source file, so each string is spelled in
 * full here and never built from a hue name.
 *
 * Every text and icon colour is a `-700` on the light surfaces and a `-300` or `-400` on the dark ones (text 4.5:1, icon and outline 3:1 on
 * white, slate-50 and slate-100, and on dark-950, dark-900 and dark-800); the panel's own outline (`border`) is decoration, like the outline
 * of every panel of the app, and the step is named in words.
 */

import type { StepId } from './steps';

export interface StepTone {
  /** The outline of a step's panel (decoration). */
  readonly border: string;
  /** The step badge: its text and its outline. */
  readonly badge: string;
  /** The step's icon. */
  readonly icon: string;
  /** A tool name highlighted in a description. */
  readonly strong: string;
  /** The line that names what the step produces. */
  readonly outputs: string;
  /** The home page's step tile: its outline and its icon. */
  readonly tile: string;
}

export const STEP_TONES: Readonly<Record<StepId, StepTone>> = {
  'gene-prediction': {
    border: 'border-slate-200 dark:border-teal-500/40',
    badge: 'text-teal-700 dark:text-teal-400 border-teal-700 dark:border-teal-400',
    icon: 'text-teal-700 dark:text-teal-400',
    strong: 'text-teal-700 dark:text-teal-300',
    outputs: 'text-teal-700 dark:text-teal-400',
    tile: 'border-teal-500/40 text-teal-700 dark:text-teal-400',
  },
  'bgc-mining': {
    border: 'border-slate-200 dark:border-cyan-500/40',
    badge: 'text-cyan-700 dark:text-cyan-400 border-cyan-700 dark:border-cyan-400',
    icon: 'text-cyan-700 dark:text-cyan-400',
    strong: 'text-cyan-700 dark:text-cyan-300',
    outputs: 'text-cyan-700 dark:text-cyan-400',
    tile: 'border-cyan-500/40 text-cyan-700 dark:text-cyan-400',
  },
  'bgc-annotate': {
    border: 'border-slate-200 dark:border-indigo-500/40',
    badge: 'text-indigo-700 dark:text-indigo-400 border-indigo-700 dark:border-indigo-400',
    icon: 'text-indigo-700 dark:text-indigo-400',
    strong: 'text-indigo-700 dark:text-indigo-300',
    outputs: 'text-indigo-700 dark:text-indigo-400',
    tile: 'border-indigo-500/40 text-indigo-700 dark:text-indigo-400',
  },
  'chemical-structure': {
    border: 'border-slate-200 dark:border-emerald-500/40',
    badge: 'text-emerald-700 dark:text-emerald-400 border-emerald-700 dark:border-emerald-400',
    icon: 'text-emerald-700 dark:text-emerald-400',
    strong: 'text-emerald-700 dark:text-emerald-300',
    outputs: 'text-emerald-700 dark:text-emerald-400',
    tile: 'border-emerald-500/40 text-emerald-700 dark:text-emerald-400',
  },
  'chemical-classification': {
    border: 'border-slate-200 dark:border-purple-500/40',
    badge: 'text-purple-700 dark:text-purple-400 border-purple-700 dark:border-purple-400',
    icon: 'text-purple-700 dark:text-purple-400',
    strong: 'text-purple-700 dark:text-purple-300',
    outputs: 'text-purple-700 dark:text-purple-400',
    tile: 'border-purple-500/40 text-purple-700 dark:text-purple-400',
  },
  'bioactivity-properties': {
    border: 'border-slate-200 dark:border-amber-500/40',
    badge: 'text-amber-700 dark:text-amber-400 border-amber-700 dark:border-amber-400',
    icon: 'text-amber-700 dark:text-amber-400',
    strong: 'text-amber-700 dark:text-amber-300',
    outputs: 'text-amber-700 dark:text-amber-400',
    tile: 'border-amber-500/40 text-amber-700 dark:text-amber-400',
  },
};
