import React from 'react';
import type { BgcPredictionView, ClusterView } from '../../../utils/starshipDashboard';
import { classColour } from '../../../utils/starshipDashboard';
import { DashboardSection } from '../DashboardSection';
import type { PanelItem } from '../Panel';
import { Spans } from '../charts/Spans';

/** The colour of each detector's bar; the name is the row's label, so the colour only groups the detector's rows. */
export const DETECTOR_TONES: Readonly<Record<string, string>> = { antiSMASH: '#4338ca', FunBGCeX: '#0e7490', 'f-BGM': '#b45309', ICSBGC: '#be185d', CASSIS: '#047857' };

/** The key and value rows of a cluster: its class, tier, genes, core genes and the captains of its contig. */
const Facts: React.FC<{ cluster: ClusterView }> = ({ cluster }) => {
  const rows: { label: string; value: React.ReactNode }[] = [
    {
      label: 'Class',
      value: (
        <span className="inline-flex items-center gap-1.5 font-semibold">
          <i aria-hidden="true" className="dv-key" style={{ ['--c' as string]: classColour(cluster.classWord) }} />
          {cluster.classWord}
        </span>
      ),
    },
    ...(cluster.tier === null ? [] : [{ label: 'Consensus tier', value: <span className="font-mono">{cluster.tier}</span> }]),
    { label: 'Genes', value: cluster.genes.toLocaleString('en-US') },
    ...(cluster.coreGenes === null ? [] : [{ label: 'Core genes', value: cluster.coreGenes.toLocaleString('en-US') }]),
    ...cluster.captains.map((captain) => ({ label: 'Captain', value: captain })),
  ];
  return (
    <dl className="m-0 text-xs">
      {rows.map((row, i) => (
        <div key={`${row.label}:${i}`} className="grid grid-cols-[132px_minmax(0,1fr)] gap-3 border-b border-slate-200 py-[3px] dark:border-slate-800">
          <dt className="min-w-0 text-slate-600 [overflow-wrap:anywhere] dark:text-slate-400">{row.label}</dt>
          <dd className="m-0 min-w-0 font-medium text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100">{row.value}</dd>
        </div>
      ))}
    </dl>
  );
};

/**
 * Section 3 of the Starship dashboard, BGC Prediction (T801; the function `bgc_prediction` of `docs/redesign/tools/build_sections.py`): for each detected cluster, what each detector called, as spans
 * on the element with the detector's own class at the right, and the cluster's own facts. A Starship no detector called a cluster on says it in one line (the detectors that ran), and only when BGC
 * Mining recorded that no detector called one: a result with no record of it draws no section. The whole-sequence BGC of such a Starship is a unit of analysis, never a detection, and has no panel.
 */
export const BgcPredictionSection: React.FC<{ view: BgcPredictionView }> = ({ view }) => {
  if (view.clusters.length === 0) {
    return view.noneRecorded ? <DashboardSection section="bgc-prediction" figures={[{ value: 0, label: 'clusters detected' }]} empty={view.noneLine ?? undefined} /> : null;
  }
  const panels: PanelItem[] = view.clusters.flatMap((cluster): PanelItem[] => [
    {
      key: `spans:${cluster.id}`,
      title: `What each detector called: ${cluster.shortId}`,
      unit: "spans on the element; the detector's own class at the right",
      span: 8,
      body: (
        <Spans
          name="Predicted spans of the cluster"
          rows={cluster.spans.map((span) => ({
            key: span.key,
            label: span.label,
            start: span.start,
            end: span.end,
            tone: span.tone === 'class' ? classColour(cluster.classWord) : span.tone === 'core' ? 'var(--dv-ink)' : (DETECTOR_TONES[span.detector ?? ''] ?? '#64748b'),
            note: span.note,
          }))}
          low={cluster.low}
          high={cluster.high}
        />
      ),
    },
    { key: `facts:${cluster.id}`, title: 'The cluster', span: 4, body: <Facts cluster={cluster} /> },
  ]);
  const classes = [...new Set(view.clusters.map((cluster) => cluster.classWord))].join(', ');
  return (
    <DashboardSection
      section="bgc-prediction"
      figures={[
        { value: view.clusters.length, label: view.clusters.length === 1 ? 'cluster detected' : 'clusters detected' },
        { value: classes, label: '' },
      ]}
      panels={panels}
    />
  );
};
