import React, { useMemo } from 'react';
import type { ConsolidatedBGC } from '../../types/bgc';
import { clickedControl } from '../../utils/openBgc';
import { STEREO_FREE_CLASS_TEXT } from '../../utils/classyfireMatch';
import { chemistryColumns, chemistryRow, chemistryRows, type ChemistryColumns, type ChemistryCompound, type ChemistryRow, type PropertyColumn } from '../../utils/clusterChemistry';
import { StructureRouteBadge } from '../common/StructureRoute';
import { StructureScopeChip } from '../common/StructureScopeChip';
import { LipinskiChip, QedChip } from '../discovery/CuratedPropertyRows';
import type { ColumnSetProps } from './ClusterTableParts';
import { CELL, CELL_BASE, ClusterClassCell, ClusterIdCell, HEAD_CELL, NUMBER_CELL } from './ClusterTableParts';

/**
 * The Chemistry set of the cluster table (T806, `docs/redesign/proposal.md` §6.5): what the Chemical Structure, Chemical Classification and Bioactivity & Properties pages said of each cluster, in
 * the same table as the others. The cluster and its class stay the first two columns; then the structure (its route as a badge, and the basis of the structure of record under it), the
 * cluster's own classes (MIBiG's, the rule-based class), and, for each compound of its structure of record, its name, its NP-Classifier and ClassyFire classes and its properties. A cluster is
 * a group of rows: one row for each compound (a cluster whose structure of record is curated can have several), the cells of the cluster spanning them; a cluster with no structure is one row
 * whose structure cell says why, in the producer's words. Every value is the readers' (`utils/clusterChemistry.ts`); a column no cluster has a value for is not drawn, so a genome whose properties were never
 * computed has no property column.
 */

const fixed = (value: number, digits: number): string => value.toFixed(digits);

const Dash: React.FC = () => (
  <span className="text-slate-600 dark:text-slate-400">
    <span aria-hidden="true">&mdash;</span>
    <span className="sr-only">not recorded</span>
  </span>
);

/** One level of a hierarchy per line break, as the tool answered it; a dash where the tool gave this compound no label. */
const ClassLine: React.FC<{ tool: string; levels: string[]; stereoFree?: boolean }> = ({ tool, levels, stereoFree = false }) => (
  <p className="[overflow-wrap:anywhere]">
    <span className="text-caption text-slate-600 dark:text-slate-400">{tool} </span>
    {levels.length === 0 ? (
      <Dash />
    ) : (
      <>
        {levels.join(' / ')}
        {stereoFree && (
          <span title={STEREO_FREE_CLASS_TEXT} className="ml-0.5 align-super text-caption font-bold text-amber-800 dark:text-amber-300">
            †<span className="sr-only">: {STEREO_FREE_CLASS_TEXT}</span>
          </span>
        )}
      </>
    )}
  </p>
);

const PROPERTY_HEADINGS: Readonly<Record<PropertyColumn, string>> = { mw: 'MW (Da)', logp: 'LogP', tpsa: 'TPSA (Å²)', qed: 'QED', lipinski: 'Lipinski' };

function propertyCell(id: PropertyColumn, compound: ChemistryCompound): React.ReactNode {
  const value = compound[id];
  if (value === null) return <Dash />;
  switch (id) {
    case 'mw':
      return fixed(value, 1);
    case 'logp':
      return fixed(value, 2);
    case 'tpsa':
      return fixed(value, 1);
    case 'qed':
      return <QedChip qed={value} />;
    case 'lipinski':
      return <LipinskiChip violations={value} />;
  }
}

const CompoundCells: React.FC<{ compound: ChemistryCompound; columns: ChemistryColumns }> = ({ compound, columns }) => (
  <>
    {columns.compound && (
      <td className={`${CELL_BASE} min-w-[7rem] break-words font-semibold text-slate-900 dark:text-slate-100`} data-testid="chemistry-compound">
        {compound.name}
        {compound.scope !== null && (
          <div className="mt-0.5 font-normal">
            <StructureScopeChip view={compound.scope} />
          </div>
        )}
      </td>
    )}
    {columns.classes && (
      <td className={`${CELL} min-w-[12rem]`} data-testid="chemistry-classes">
        <ClassLine tool="NP-Classifier" levels={compound.npclassifier} />
        <ClassLine tool="ClassyFire" levels={compound.classyfire} stereoFree={compound.stereoFree} />
      </td>
    )}
    {compound.missing !== null && columns.properties.length > 0 ? (
      <td colSpan={columns.properties.length} className={CELL} data-testid="chemistry-missing">
        {compound.missing}
      </td>
    ) : (
      columns.properties.map((id) => (
        <td key={id} className={`${NUMBER_CELL} text-xs`} data-property={id}>
          {propertyCell(id, compound)}
        </td>
      ))
    )}
  </>
);

/** A cluster's own classes: each label with the value as recorded; nothing for a cluster that has none. */
const ClusterClasses: React.FC<{ row: ChemistryRow; rowSpan: number }> = ({ row, rowSpan }) => (
  <td rowSpan={rowSpan} className={`${CELL} min-w-[9rem]`} data-testid="chemistry-cluster-classes">
    {row.clusterClasses.map((entry) => (
      <p key={entry.id}>
        <span className="text-caption text-slate-600 dark:text-slate-400">{entry.label} </span>
        {entry.value}
      </p>
    ))}
  </td>
);

export const ClusterChemistryRows: React.FC<ColumnSetProps> = ({ page, all, onInspectBgc, headRef }) => {
  // the columns are decided over every cluster the table lists, on every page: a column does not come and go with the page
  const columns = useMemo(() => chemistryColumns(chemistryRows(all)), [all]);
  const rows = page.map((bgc) => ({ bgc, row: chemistryRow(bgc) }));
  const compoundSpan = (columns.compound ? 1 : 0) + (columns.classes ? 1 : 0) + columns.properties.length;
  const columnCount = 2 + (columns.structure ? 1 : 0) + (columns.clusterClasses ? 1 : 0) + compoundSpan + (columns.topBioactivity ? 1 : 0);
  const anyStereoFree = rows.some(({ row }) => row.compounds.some((compound) => compound.stereoFree));
  return (
    <>
      <thead ref={headRef}>
        <tr>
          <th scope="col" className={`${HEAD_CELL} pl-2`}>Cluster ID</th>
          <th scope="col" className={HEAD_CELL}>Biosynthetic class</th>
          {columns.structure && <th scope="col" className={HEAD_CELL}>Structure</th>}
          {columns.clusterClasses && <th scope="col" className={HEAD_CELL}>Cluster classes</th>}
          {columns.compound && <th scope="col" className={HEAD_CELL}>Compound</th>}
          {columns.classes && <th scope="col" className={HEAD_CELL}>Compound classes</th>}
          {columns.properties.map((id) => (
            <th key={id} scope="col" className={`${HEAD_CELL} text-right`}>
              {PROPERTY_HEADINGS[id]}
            </th>
          ))}
          {columns.topBioactivity && <th scope="col" className={HEAD_CELL}>Top predicted bioactivity</th>}
        </tr>
      </thead>
      <tbody>
        {rows.length === 0 && (
          <tr>
            <td colSpan={columnCount} className={`${CELL} py-10 text-center text-slate-700 dark:text-slate-300`}>
              No biosynthetic gene clusters match the active filters.
            </td>
          </tr>
        )}
        {rows.map(({ bgc, row }) => (
          <ClusterGroup key={bgc.consolidated_id} bgc={bgc} row={row} columns={columns} compoundSpan={compoundSpan} onInspectBgc={onInspectBgc} />
        ))}
      </tbody>
      {anyStereoFree && (
        <tfoot>
          <tr>
            <td colSpan={columnCount} data-testid="classyfire-stereo-free-note" className="py-2 pl-2 text-caption text-amber-900 dark:text-amber-200 [overflow-wrap:anywhere]">
              <span aria-hidden="true">†</span> {STEREO_FREE_CLASS_TEXT}
            </td>
          </tr>
        </tfoot>
      )}
    </>
  );
};

/** One cluster: the rows of its compounds, or the one row that says it has no structure. */
const ClusterGroup: React.FC<{ bgc: ConsolidatedBGC; row: ChemistryRow; columns: ChemistryColumns; compoundSpan: number; onInspectBgc: (bgcId: string) => void }> = ({ bgc, row, columns, compoundSpan, onInspectBgc }) => {
  const span = Math.max(1, row.compounds.length);
  const trClass = 'hover:bg-slate-50 dark:hover:bg-dark-800/60 transition-colors cursor-pointer';
  const clusterCells = (
    <>
      <ClusterIdCell bgc={bgc} rowSpan={span} />
      <ClusterClassCell bgc={bgc} rowSpan={span} />
      {columns.structure && (
        <td rowSpan={span} className={`${CELL_BASE} min-w-[8rem]`} data-testid="chemistry-structure">
          <StructureRouteBadge prediction={bgc.structure_prediction} variant="chip" />
          {row.basis !== null && !(row.compounds.length === 0 && row.why !== null) && <p className="mt-1 text-caption text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">{row.basis}</p>}
          {row.why !== null && (
            <p className="mt-1 text-caption text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]" data-testid="chemistry-no-structure">
              {row.why}
            </p>
          )}
        </td>
      )}
      {columns.clusterClasses && <ClusterClasses row={row} rowSpan={span} />}
    </>
  );
  const topBio = columns.topBioactivity && (
    <td rowSpan={span} className={CELL} data-testid="chemistry-top-bioactivity">
      {row.topBioactivity !== null && (
        <span className="font-semibold text-slate-900 dark:text-slate-100">
          {row.topBioactivity.short} <span className="font-mono text-caption text-cyan-700 dark:text-cyan-400 font-bold">({(row.topBioactivity.val * 100).toFixed(0)}%)</span>
        </span>
      )}
    </td>
  );
  if (row.compounds.length === 0) {
    return (
      <tr
        data-testid="cluster-row"
        onClick={(e) => {
          // a click anywhere on the row opens the cluster; the keyboard and the middle button have the row's one link, the cluster id (T794)
          if (!clickedControl(e)) onInspectBgc(bgc.consolidated_id);
        }}
        className={trClass}
      >
        {clusterCells}
        {compoundSpan > 0 && <td colSpan={compoundSpan} className={CELL_BASE} />}
        {topBio}
      </tr>
    );
  }
  return (
    <>
      {row.compounds.map((compound, index) => (
        <tr
          key={`${bgc.consolidated_id}|${compound.key}`}
          data-testid="cluster-row"
          onClick={(e) => {
            if (!clickedControl(e)) onInspectBgc(bgc.consolidated_id);
          }}
          className={trClass}
        >
          {index === 0 && clusterCells}
          <CompoundCells compound={compound} columns={columns} />
          {index === 0 && topBio}
        </tr>
      ))}
    </>
  );
};
