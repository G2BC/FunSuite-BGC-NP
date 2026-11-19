import React from 'react';
import { PICKER_CURRENT_CLASS, PICKER_ITEM_CLASS, PickerShell } from './Picker';
import type { PickerView } from './Picker';
import { CLASS_COLORS } from '../../utils/colorScales';
import { clusterButtonName, countWords, filterClusters, filterPlaceholder, statusWords } from '../../utils/contextBar';
import { sampleNameOfKey } from '../../utils/resultsFolders';
import type { ClusterEntry } from '../../utils/contextBar';
import { bgcLinkProps } from '../../utils/openBgc';
import { TAB_OF_CLUSTER_VIEW } from '../../utils/viewRoute';
import type { ClusterView } from '../../utils/viewRoute';

/** A class beside its colour: the words are always there, the swatch only repeats them (it is `aria-hidden`), and its outline keeps it visible where the fill alone is pale. */
export const ClassSwatch: React.FC<{ className: string }> = ({ className }) => (
  <>
    <i
      aria-hidden="true"
      className="mr-1 inline-block h-2.5 w-2.5 rounded-sm border border-slate-900/50 align-[-1px] dark:border-white/60"
      style={{ backgroundColor: CLASS_COLORS[className] ?? CLASS_COLORS.Other }}
    />
    {className}
  </>
);

/**
 * The cluster picker of the context bar (T796, `proposal.md` §6.2): the cluster's place among the detected ones and its class over its id, and a filterable list of links. Choosing a
 * cluster keeps the view the person is on (`view`, from `utils/contextBar.ts` `viewForClusterChoice`); from the whole sample it opens the cluster's BGC Mining view. With no cluster
 * chosen the button says how many there are.
 */
export const ClusterPicker: React.FC<{ sample: string; entries: ClusterEntry[]; current: ClusterEntry | null; view: ClusterView; initiallyOpen?: boolean }> = ({ sample, entries, current, view, initiallyOpen }) => {
  const total = entries.length;
  const tab = TAB_OF_CLUSTER_VIEW[view];
  return (
    <PickerShell
      kind="cluster"
      name={clusterButtonName(current, total)}
      caption={
        current === null ? (
          countWords(total, 'cluster')
        ) : (
          <>
            Cluster {current.position} of {total} <span aria-hidden="true">·</span> <span className="font-medium"><ClassSwatch className={current.className} /></span>
          </>
        )
      }
      value={current === null ? 'Choose a cluster' : current.id}
      mono={current !== null}
      idChars={current === null ? 'Choose a cluster'.length : current.id.length}
      title={`Clusters of ${sampleNameOfKey(sample)}`}
      filterName="Filter the clusters"
      placeholder={filterPlaceholder(total, 'cluster', 'id, class or scaffold')}
      noMatch="No cluster matches the words typed."
      initiallyOpen={initiallyOpen}
    >
      {(query): PickerView => {
        const shown = filterClusters(entries, query);
        return {
          count: shown.length,
          status: statusWords(shown.length, total, 'cluster'),
          startIndex: current === null ? -1 : shown.findIndex((entry) => entry.id === current.id),
          list: shown.length === 0 ? null : (
            <ol className="m-0 list-none p-0">
              {shown.map((entry) => {
                const isCurrent = current !== null && entry.id === current.id;
                return (
                  <li key={entry.id}>
                    <a
                      {...bgcLinkProps(entry.id, tab, { sample })}
                      data-picker-item=""
                      tabIndex={-1}
                      aria-current={isCurrent ? 'true' : undefined}
                      className={`${PICKER_ITEM_CLASS} grid-cols-[34px_minmax(0,1fr)_max-content_64px_76px] max-[1099px]:grid-cols-[30px_minmax(0,1fr)_max-content] ${isCurrent ? PICKER_CURRENT_CLASS : ''}`}
                    >
                      <span className="whitespace-nowrap text-right text-caption font-normal text-slate-600 dark:text-slate-400">{entry.position}</span>
                      <span className="min-w-0 font-mono [overflow-wrap:anywhere]">{entry.id}</span>
                      <span className="font-medium"><ClassSwatch className={entry.className} /></span>
                      <span className="whitespace-nowrap text-right text-caption font-normal text-slate-600 max-[1099px]:hidden dark:text-slate-400">{entry.length}</span>
                      <span className="whitespace-nowrap text-right text-caption font-normal text-slate-600 max-[1099px]:hidden dark:text-slate-400">{entry.genes}</span>
                    </a>
                  </li>
                );
              })}
            </ol>
          ),
        };
      }}
    </PickerShell>
  );
};
