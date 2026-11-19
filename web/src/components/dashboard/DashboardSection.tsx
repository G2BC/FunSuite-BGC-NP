import React from 'react';
import { DASHBOARD_SECTIONS, SectionId, sectionAnchor, sectionHeadingId, sectionOf, sectionTone, sectionsInOrder } from '../../utils/dashboardSections';
import { formatCount } from '../../utils/chartGeometry';
import { isPlainLeftClick } from '../../utils/openBgc';
import { flowPanels, isBlank } from '../../utils/panelFlow';
import { Panel, PanelItem } from './Panel';

/** The custom properties a section sets for everything inside it: the fill under its number and the tone of its bars in the theme in force. */
const toneStyle = (id: SectionId): React.CSSProperties => {
  const tone = sectionTone(id);
  return { '--dv-sec': tone.fill, '--dv-bar': tone.bar } as React.CSSProperties;
};

export interface SectionFigure {
  /** The number, or the words, a heading line prints. A figure with no value (null, undefined, blank) is not drawn; a 0 is a value. */
  readonly value: number | string | null | undefined;
  /** What it counts: "genes kept". */
  readonly label: string;
  /** Beyond the label, for a tooltip. */
  readonly title?: string;
}

/**
 * One of the seven sections of a dashboard (T800; the function `sect` of `docs/redesign/tools/build_sections.py`): its number and colour, its headline figures on the heading line, and its panels
 * in a grid of twelve columns, placed by `flowPanels`. The section is `aria-labelledby` its heading, which takes the focus when its chip of the section navigation is followed.
 *
 * Nothing empty is drawn: a figure with no value, a panel with no body and a section with no figure, no panel and no `empty` line are left out. A section that has figures and no panel
 * is its heading line alone, and one with an `empty` line says in one sentence why it holds nothing (a Starship no detector called a cluster on).
 */
export const DashboardSection: React.FC<{
  section: SectionId;
  figures?: readonly SectionFigure[];
  panels?: readonly (PanelItem | null | undefined | false)[];
  /** Drawn between the heading line and the panels: a figure that is not a panel (the element map). */
  lead?: React.ReactNode;
  /** The one sentence a section with nothing to draw says. */
  empty?: string;
}> = ({ section, figures = [], panels = [], lead, empty }) => {
  const def = sectionOf(section);
  const shown = figures.filter((figure) => !isBlank(figure.value));
  const placed = flowPanels(panels, (panel) => isBlank(panel.body));
  const hasLead = !isBlank(lead);
  if (shown.length === 0 && placed.length === 0 && !hasLead && (empty === undefined || empty === '')) return null;
  return (
    <section id={sectionAnchor(section)} aria-labelledby={sectionHeadingId(section)} style={toneStyle(section)} className="mt-3.5 scroll-mt-2">
      <header className="dv-sect-head flex flex-wrap items-center gap-x-3.5 gap-y-1 rounded-lg px-3 py-[7px]">
        <span className="dv-badge inline-flex h-[22px] w-[22px] flex-none items-center justify-center rounded-full text-caption font-bold" aria-hidden="true">
          {def.number}
        </span>
        <h2
          id={sectionHeadingId(section)}
          tabIndex={-1}
          className="m-0 scroll-m-2 rounded text-base font-semibold text-slate-900 dark:text-slate-100 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
        >
          {def.title}
        </h2>
        {shown.length > 0 && (
          <ul className="m-0 flex list-none flex-wrap gap-x-[18px] gap-y-0.5 p-0 text-xs text-slate-600 min-[1100px]:ml-auto dark:text-slate-400">
            {shown.map((figure, i) => (
              <li key={i} title={figure.title}>
                <b className="text-sm font-semibold text-slate-900 dark:text-slate-100">{typeof figure.value === 'number' ? formatCount(figure.value) : figure.value}</b> {figure.label}
              </li>
            ))}
          </ul>
        )}
      </header>
      {hasLead && lead}
      {placed.length > 0 && (
        <div className="mt-2.5 grid grid-cols-12 gap-2.5">
          {placed.map(({ item, span }) => (
            <Panel key={item.key ?? item.title} title={item.title} unit={item.unit} rule={item.rule} span={span}>
              {item.body}
            </Panel>
          ))}
        </div>
      )}
      {placed.length === 0 && !hasLead && empty !== undefined && empty !== '' && <p className="mx-0.5 mt-2 text-xs text-slate-600 dark:text-slate-400">{empty}</p>}
    </section>
  );
};

/** Follow a chip of the navigation: scroll to the section's heading and move the focus to it, leaving the address as it is. A modified click is the browser's (a new tab). */
function jumpToSection(event: React.MouseEvent<HTMLAnchorElement>, id: SectionId): void {
  if (!isPlainLeftClick(event)) return;
  const heading = document.getElementById(sectionHeadingId(id));
  if (heading === null) return;
  event.preventDefault();
  heading.scrollIntoView({ block: 'start' });
  heading.focus({ preventScroll: true });
}

/**
 * The row of numbered chips under the page heading, one for each section drawn, that jumps to a section. The app routes by the address fragment, so a chip scrolls and focuses WITHOUT changing the
 * address (as the skip link does, T179); its `href` is the page's own address (`pageHref`) so a middle click opens the dashboard, and the section's anchor where none is given. The
 * sections are listed in the order of the analysis whatever order they are named in; one that is not a dashboard section is left out; none drawn, no navigation.
 */
export const SectionNav: React.FC<{ sections: readonly SectionId[]; pageHref?: string }> = ({ sections, pageHref }) => {
  const known = new Set(DASHBOARD_SECTIONS.map((section) => section.id));
  const listed = sectionsInOrder(sections.filter((id) => known.has(id)));
  if (listed.length === 0) return null;
  return (
    <nav aria-label="Sections of this dashboard">
      <ul className="m-0 flex list-none flex-wrap gap-1.5 p-0">
        {listed.map((def) => (
          <li key={def.id} style={toneStyle(def.id)}>
            <a
              href={pageHref ?? `#${sectionAnchor(def.id)}`}
              onClick={(event) => jumpToSection(event, def.id)}
              className="dv-chip inline-flex min-h-7 items-center gap-1.5 rounded-[14px] py-0.5 pl-[3px] pr-2.5 text-caption font-medium text-slate-900 no-underline dark:text-slate-100 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
            >
              <span className="dv-badge inline-flex h-[22px] w-[22px] flex-none items-center justify-center rounded-full text-caption font-bold" aria-hidden="true">
                {def.number}
              </span>
              {def.title}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
};
