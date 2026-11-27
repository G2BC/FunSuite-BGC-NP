import React from 'react';
import type { BarsPanel, BgcAnnotationPanel, BgcAnnotationView, CuratedPanel, DomainsPanel, FamiliesPanel, FamilyRowView, HostLocalizationPanel, ResistancePanel, RolesPanel, VirulencePanel } from '../../../utils/bgcAnnotationDashboard';
import { domainTone } from '../../../utils/bgcAnnotationDashboard';
import { ANNOTATION_ROLE_COLORS, ANNOTATION_ROLE_FALLBACK, readableTextColor } from '../../../utils/colorScales';
import { roleWords } from '../../../utils/dashboardGenes';
import { DashboardSection } from '../DashboardSection';
import { panelRule } from './PanelRule';
import type { PanelItem } from '../Panel';
import { Donut } from '../charts/Donut';
import { FamilyRows } from '../charts/FamilyRows';
import type { FamilyRow } from '../charts/FamilyRows';
import { RankedBars } from '../charts/RankedBars';
import { StackedBars } from '../charts/StackedBars';
import { WholeBar } from '../charts/WholeBar';
import { FactRows, FigureLine, SubHeading } from './SectionParts';

const roleTone = (role: string): string => (ANNOTATION_ROLE_COLORS[role] ?? ANNOTATION_ROLE_FALLBACK).bg;

/** The row of a family chart: the name, the note of a deleted accession and the tag of a role, the line under it. */
function familyRow(row: FamilyRowView): FamilyRow {
  return {
    key: row.key,
    id: row.id,
    description: (
      <>
        {row.name}
        {row.note !== null && (
          <span className="ml-1.5 rounded border border-amber-700 px-1 text-caption font-normal text-amber-900 dark:border-amber-500 dark:text-amber-200" title="The package's list of regulator families marks this accession as deleted from InterPro">
            {row.note}
          </span>
        )}
        {row.tag !== null && <span className="ml-1.5 rounded border border-slate-500 px-1 text-caption font-normal text-slate-700 dark:border-slate-400 dark:text-slate-300">{row.tag}</span>}
        {row.sub !== null && <span className="block text-caption font-normal text-slate-600 dark:text-slate-400">{row.sub}</span>}
      </>
    ),
    parts: row.parts,
    note: row.emptyNote,
  };
}

const Roles: React.FC<{ panel: RolesPanel }> = ({ panel }) => {
  const present = [...new Set(panel.rows.flatMap((row) => Object.keys(row.roles)))];
  const tones = Object.fromEntries(present.map((role) => [role, roleTone(role)]));
  const words = Object.fromEntries(present.map((role) => [role, roleWords(role)]));
  return (
    <div>
      <StackedBars name="Roles of the cluster genes and of the other genes" rows={panel.rows.map((row) => ({ key: row.key, label: row.label, parts: row.roles }))} tones={tones} words={words} scale={panel.scale} />
      {panel.unknownFraction !== null && <FactRows label="Genes of unknown role" rows={[{ label: 'Genes of unknown role in the cluster', value: `${Math.round(panel.unknownFraction * 100)}%` }]} />}
    </div>
  );
};

const Bars: React.FC<{ panel: BarsPanel }> = ({ panel }) => {
  if (panel.kind === 'cores') {
    return <RankedBars name="Core enzymes by class" rows={panel.rows.map((row) => ({ key: row.key, label: row.mono ? <span className="font-mono">{row.label}</span> : row.label, count: row.count }))} />;
  }
  return (
    <Donut
      name={panel.kind === 'checks' ? 'Core enzymes by the active-site check' : `Genes by ${panel.title.toLowerCase()}`}
      parts={panel.rows.map((row) => ({ key: row.key, label: row.label, plain: row.plain, count: row.count, tone: row.tone ?? 'var(--dv-bar)' }))}
      centre={panel.total.toLocaleString('en-US')}
      centreLabel={panel.totalLabel}
    />
  );
};

/** The domains of the longest core enzymes, each in a chip of its own colour, left to right as the tools recorded them. */
const DomainStrips: React.FC<{ panel: DomainsPanel }> = ({ panel }) => (
  <div className="grid gap-1.5">
    {panel.rows.map((row) => (
      <div key={row.key} className="grid grid-cols-[4.5rem_minmax(0,8rem)_minmax(0,1fr)] items-center gap-2 text-caption max-[699px]:grid-cols-[4rem_minmax(0,1fr)]">
        <span className="font-mono text-slate-900 dark:text-slate-100" title={row.locusTag}>
          {row.cluster}
        </span>
        <span className="min-w-0 font-mono text-slate-600 [overflow-wrap:anywhere] dark:text-slate-400 max-[699px]:hidden">{row.canonicalClass ?? ''}</span>
        <span role="img" aria-label={`${row.canonicalClass ?? 'Core enzyme'} ${row.locusTag}: ${row.domains.map((domain) => domain.name).join(' - ')}`} className="flex flex-wrap gap-0.5">
          {row.domains.map((domain) => {
            const tone = domainTone(domain.short);
            return (
              <i key={domain.key} title={domain.title} className="dv-edge inline-block min-w-[1.75rem] rounded px-1 text-center font-mono text-caption font-semibold not-italic leading-[18px]" style={{ background: tone, color: readableTextColor(tone) }}>
                {domain.short}
              </i>
            );
          })}
        </span>
      </div>
    ))}
  </div>
);

const Families: React.FC<{ panel: FamiliesPanel }> = ({ panel }) => <FamilyRows name={panel.title} rows={panel.rows.map(familyRow)} tones={panel.tones} words={panel.words} legend={panel.legend} />;

/** The curated label in the tone of its step: S1 and S2 are the curated matches. */
const LABEL_TONES: Readonly<Record<string, string>> = { S1: '#047857', S2: '#34d399', S3: '#f59e0b', S4: '#94a3b8' };

/** One database's account of the match as a ring and four short lines; the ring is its mean identity, printed in its middle. */
const GaugeRing: React.FC<{ identity: number; words: string }> = ({ identity, words }) => {
  const circumference = 2 * Math.PI * 25;
  return (
    <span className="relative inline-block h-16 w-16 flex-none" aria-hidden="true">
      <svg width="64" height="64" viewBox="0 0 64 64">
        <circle cx="32" cy="32" r="25" fill="none" stroke="var(--dv-tone-4)" strokeWidth="7" />
        <circle cx="32" cy="32" r="25" fill="none" stroke="var(--dv-bar)" strokeWidth="7" strokeLinecap="butt" strokeDasharray={`${Math.max(0, Math.min(1, identity)) * circumference} ${circumference}`} transform="rotate(-90 32 32)" />
      </svg>
      <b className="absolute inset-0 flex items-center justify-center text-caption font-semibold text-slate-900 dark:text-slate-100">{words}</b>
    </span>
  );
};

const Curated: React.FC<{ panel: CuratedPanel }> = ({ panel }) => {
  const tone = LABEL_TONES[panel.label] ?? '#94a3b8';
  return (
    <div>
      <p className="m-0 flex flex-wrap items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
        <span className="dv-edge inline-block rounded px-1.5 font-mono text-caption font-semibold leading-[19px]" style={{ background: tone, color: readableTextColor(tone) }}>
          {panel.label}
        </span>
        {panel.labelWord}
      </p>
      {panel.entryLabel !== null && <p className="m-0 mt-0.5 text-xs text-slate-600 [overflow-wrap:anywhere] dark:text-slate-400">{panel.entryLabel}</p>}
      <div className="mt-2.5 flex flex-wrap gap-x-9 gap-y-3">
        {panel.gauges.map((gauge) => (
          <div key={`${gauge.source}:${gauge.accession}`} className="flex min-w-0 items-center gap-3">
            <GaugeRing identity={gauge.identity} words={gauge.identityWords} />
            <p className="m-0 min-w-0 text-xs text-slate-900 dark:text-slate-100">
              <span className="block font-mono font-semibold [overflow-wrap:anywhere]">
                {gauge.databaseWords} {gauge.accession}
              </span>
              {gauge.lines.map((line) => (
                <span key={line} className="block text-slate-600 dark:text-slate-400">
                  {line}
                </span>
              ))}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
};

const VIRULENCE_PARTS_TONES = { classical: '#9f1239', other: '#fda4af' } as const;

const Virulence: React.FC<{ panel: VirulencePanel }> = ({ panel }) => (
  <div>
    <RankedBars name="Genes by the strength of their virulence evidence" rows={panel.funnel.map((row) => ({ key: row.key, label: row.label, count: row.count, tone: row.tone }))} />
    {panel.supported !== null && (
      <>
        <SubHeading>
          The {panel.supported.rows.reduce((sum, row) => sum + Object.values(row.parts).reduce((a, b) => a + b, 0), 0)} supported genes{panel.supported.level !== null ? ` (level ${panel.supported.level})` : ''}, by virulence family
        </SubHeading>
        <StackedBars
          name="Supported virulence genes by family"
          rows={panel.supported.rows.map((row) => ({ key: row.key, label: row.label, parts: row.parts }))}
          tones={VIRULENCE_PARTS_TONES}
          words={{ classical: 'Classically secreted', other: 'Not classically secreted' }}
        />
      </>
    )}
    {panel.notCharted.length > 0 && <p className="mb-0 mt-2 text-xs text-slate-600 dark:text-slate-400">{panel.notCharted.join(' · ')}</p>}
  </div>
);

const Resistance: React.FC<{ panel: ResistancePanel }> = ({ panel }) => (
  <div>
    <FigureLine items={panel.figures} />
    {panel.byClass.length > 0 && (
      <>
        <SubHeading>Clusters with a candidate, by class</SubHeading>
        <FamilyRows
          name="Clusters with a self-resistance candidate, by class"
          rows={panel.byClass.map((row) => ({ key: row.key, description: row.label, parts: row.parts }))}
          tones={{ with: 'var(--dv-bar)', without: 'var(--dv-tone-3)' }}
          words={{ with: 'With a candidate', without: 'Without' }}
        />
      </>
    )}
    {panel.roles.length > 0 && (
      <>
        <SubHeading>The candidate genes, by role</SubHeading>
        <WholeBar name="Candidate genes by role" parts={panel.roles.map((row) => ({ key: row.key, label: row.label, count: row.count, tone: roleTone(row.role) }))} />
      </>
    )}
    {panel.copies.length > 0 && (
      <>
        <SubHeading>By the copies of their marker outside every cluster</SubHeading>
        <WholeBar name="Candidate genes by the copies of their marker outside every cluster" parts={panel.copies.map((row) => ({ key: row.key, label: row.label, count: row.count, tone: row.tone }))} />
      </>
    )}
  </div>
);

/**
 * Where the genes' secreted proteins would go once they are inside a PLANT cell (T831): the genes called per compartment of the plant cell, then the genes LOCALIZER was asked about against the
 * genes it was not. Counts only, and every label names the compartment as the plant's: this is not the fungal cell's localization, which the Gene Annotation section draws from its own fields.
 */
const HostLocalization: React.FC<{ panel: HostLocalizationPanel }> = ({ panel }) => (
  <div>
    <FigureLine items={panel.figures} />
    {panel.compartments.length > 0 && (
      <>
        <SubHeading>Genes by the compartment of the plant cell</SubHeading>
        <RankedBars name="Genes by the compartment of the plant cell LOCALIZER called" rows={panel.compartments.map((row) => ({ key: row.key, label: row.label, count: row.count, tone: row.tone }))} />
      </>
    )}
    {panel.assessed.length > 0 && (
      <>
        <SubHeading>By what LOCALIZER was asked</SubHeading>
        <WholeBar name="Genes by what LOCALIZER was asked about them" parts={panel.assessed.map((row) => ({ key: row.key, label: row.label, count: row.count, tone: row.tone }))} />
      </>
    )}
  </div>
);

/** The body of one panel. */
export const BgcAnnotationBody: React.FC<{ panel: BgcAnnotationPanel }> = ({ panel }) => {
  switch (panel.kind) {
    case 'roles':
      return <Roles panel={panel} />;
    case 'cores':
    case 'checks':
    case 'integrity':
      return <Bars panel={panel} />;
    case 'domains':
      return <DomainStrips panel={panel} />;
    case 'curated':
      return <Curated panel={panel} />;
    case 'virulence':
      return <Virulence panel={panel} />;
    case 'resistance':
      return <Resistance panel={panel} />;
    case 'hostLocalization':
      return <HostLocalization panel={panel} />;
    default:
      return <Families panel={panel} />;
  }
};

/** A panel of the section as the section frame places it: its title, unit, rule and span, and its body. */
export function bgcAnnotationItem(panel: BgcAnnotationPanel): PanelItem {
  return { key: panel.key, title: panel.title, unit: panel.unit === '' ? undefined : panel.unit, rule: panelRule(panel.rule), span: panel.span, body: <BgcAnnotationBody panel={panel} /> };
}

/**
 * Section 4 of the Starship dashboard, BGC Annotation (T802; the function `bgc_annotation` of `docs/redesign/tools/build_sections.py`): what the genes of the detected cluster are, against the rest
 * of the element. Heading figures: the clusters with a curated reference of the label S1 or S2, and the label. Panels, in the order of the page, each drawn only when the result has records for it:
 * roles, core enzymes, catalytic checks of the cores, the integrity check of each kind, domain architecture, precursor and tailoring enzymes, CAZymes, P450, MEROPS, regulator families, transporter families, the
 * curated reference match, the virulence axis and the self-resistance summary (the last only while the release gate of the track is open). `null` for an element with no detected cluster.
 */
export const BgcAnnotationSection: React.FC<{ view: BgcAnnotationView | null }> = ({ view }) => {
  if (view === null || view.panels.length === 0) return null;
  return (
    <DashboardSection
      section="bgc-annotation"
      figures={[
        { value: view.figures.curated > 0 ? view.figures.curated : null, label: 'curated match' },
        { value: view.figures.label, label: 'label' },
      ]}
      panels={view.panels.map(bgcAnnotationItem)}
    />
  );
};
