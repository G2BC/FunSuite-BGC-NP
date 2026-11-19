import React from 'react';
import { HomeFootLink, PICKER_CURRENT_CLASS, PICKER_ITEM_CLASS, PickerShell } from './Picker';
import type { PickerView } from './Picker';
import {
  filterPlaceholder,
  filterSamples,
  organismWords,
  sampleButtonName,
  sampleCount,
  statusWords,
} from '../../utils/contextBar';
import type { SampleEntry, SampleGroup } from '../../utils/contextBar';
import { pageLinkProps } from '../../utils/openBgc';
import { wholeSampleRoute } from '../../utils/viewRoute';

/** Organism and strain as recorded: the organism in italics, the strain after it; nothing when the record has none (no placeholder is made up). */
const OrganismWords: React.FC<{ sample: Pick<SampleEntry, 'organism' | 'strain'> }> = ({ sample }) => {
  const words = organismWords(sample);
  if (words === null) return null;
  return (
    <>
      {words.organism !== '' && <em>{words.organism}</em>}
      {words.organism !== '' && words.strain !== '' ? ' ' : ''}
      {words.strain}
    </>
  );
};

/**
 * The sample picker of the context bar (T796, `proposal.md` §6.2): a button that shows the sample's organism and strain over its id and opens a filterable list of links, grouped by
 * where the samples are (the server's own results, each opened results folder). Every sample opens on its DASHBOARD: the server's list says no kind, so no other view can be promised,
 * and a cluster and a cluster's view are never carried over to another sample.
 */
export const SamplePicker: React.FC<{ current: SampleEntry; groups: SampleGroup[]; initiallyOpen?: boolean }> = ({ current, groups, initiallyOpen }) => {
  const total = sampleCount(groups);
  return (
    <PickerShell
      kind="sample"
      name={sampleButtonName(current)}
      caption={organismWords(current) === null ? 'Sample' : <OrganismWords sample={current} />}
      value={current.name}
      idChars={current.name.length}
      title="Samples"
      filterName="Filter the samples"
      placeholder={filterPlaceholder(total, 'sample', 'id, organism or strain')}
      noMatch="No sample matches the words typed."
      footer={<HomeFootLink />}
      initiallyOpen={initiallyOpen}
    >
      {(query): PickerView => {
        const shown = filterSamples(groups, query);
        const count = sampleCount(shown);
        const flat = shown.flatMap((group) => group.samples);
        return {
          count,
          status: statusWords(count, total, 'sample'),
          startIndex: flat.findIndex((sample) => sample.key === current.key),
          list: shown.map((group) => (
            <React.Fragment key={group.id ?? 'own'}>
              <p className="sticky top-0 m-0 bg-slate-100 px-2 py-1 text-caption font-semibold text-slate-600 [overflow-wrap:anywhere] dark:bg-dark-800 dark:text-slate-400">
                {group.label} ({group.samples.length})
              </p>
              <ul aria-label={group.label} className="m-0 list-none p-0">
                {group.samples.map((sample) => {
                  const isCurrent = sample.key === current.key;
                  return (
                    <li key={sample.key}>
                      <a
                        {...pageLinkProps(wholeSampleRoute(sample.key, 'dashboard'))}
                        data-picker-item=""
                        tabIndex={-1}
                        aria-current={isCurrent ? 'true' : undefined}
                        className={`${PICKER_ITEM_CLASS} grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] ${isCurrent ? PICKER_CURRENT_CLASS : ''}`}
                      >
                        <span className="min-w-0 font-mono [overflow-wrap:anywhere]">{sample.name}</span>
                        <span className="min-w-0 font-normal text-slate-600 [overflow-wrap:anywhere] dark:text-slate-400">
                          <OrganismWords sample={sample} />
                        </span>
                      </a>
                    </li>
                  );
                })}
              </ul>
            </React.Fragment>
          )),
        };
      }}
    </PickerShell>
  );
};
