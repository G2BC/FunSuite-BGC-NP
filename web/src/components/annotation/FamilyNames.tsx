import React from 'react';
import { familyName, type FamilyNameView } from '../../utils/familyNames';
import type { FamilyNameKind } from '../../types/bgc';

/**
 * A family named, never by its id alone where the run records its name (T827, the user's decision of 2026-11-21; the names are `metadata.reconciliation.family_names`, read by `utils/familyNames.ts` alone):
 * the id in monospace, then the name, then the note an entry carries ("deleted from InterPro"). A subfamily has no name of its own: it is shown as part of the family it belongs to. An id the record has
 * no entry for, and a dataset with no record, give the id alone (nothing is made up).
 */
export const FamilyLabel: React.FC<{ view: FamilyNameView }> = ({ view }) => {
  const part = view.name === null && view.parent !== null && view.parent.name !== null ? `in ${view.parent.id} ${view.parent.name}` : null;
  const name = view.name ?? part;
  return (
    <>
      <span className="font-mono">{view.id}</span>
      {name !== null && <span data-testid="family-name"> {name}</span>}
      {view.note !== null && <span data-testid="family-note"> ({view.note})</span>}
    </>
  );
};

/**
 * A family in a compact cell (T828, the gene tables' class cell): the NAME where the record gives one, with the id in the tooltip and in text for a screen reader; a family with no name of its own (a
 * subfamily) is its id in monospace and the family it is part of, "in <name>", where the record names that; an id the record has no entry for is the id alone, as the chips write it. The note an entry
 * carries ("deleted from InterPro") stays visible: it is a fact about the id.
 */
export const FamilyCompact: React.FC<{ view: FamilyNameView }> = ({ view }) => {
  const parentName = view.parent !== null ? view.parent.name : null;
  const note = view.note !== null && <span data-testid="family-note"> ({view.note})</span>;
  if (view.name !== null) {
    return (
      <span title={view.id}>
        <span data-testid="family-name">{view.name}</span>
        <span className="sr-only"> ({view.id})</span>
        {note}
      </span>
    );
  }
  if (parentName !== null && view.parent !== null) {
    return (
      <span title={`${view.id} in ${view.parent.id} ${parentName}`}>
        <span className="font-mono">{view.id}</span>
        <span data-testid="family-name"> in {parentName}</span>
        {note}
      </span>
    );
  }
  return (
    <>
      <span className="font-mono">{view.id}</span>
      {note}
    </>
  );
};

/** The subclass of a gene in the class cell of a gene table (T828): a line under the class words, the family named through `utils/familyNames.ts`, the id in its tooltip. */
export const GeneSubclass: React.FC<{ id: string; metadata: unknown }> = ({ id, metadata }) => (
  <div data-testid="gene-subclass" className="text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">
    <FamilyCompact view={familyName(metadata, id)} />
  </div>
);

/** The families a summary lists as chips, each with its name: `kind` is the namespace of the ids (a regulator's accession, a TCDB family). */
export const FamilyChips: React.FC<{ values: readonly string[]; metadata: unknown; kind: FamilyNameKind }> = ({ values, metadata, kind }) => (
  <ul className="flex flex-wrap gap-1.5 list-none">
    {values.map((value) => (
      <li
        key={value}
        className="px-2 py-0.5 rounded-md border border-slate-300 dark:border-slate-600 bg-slate-50 dark:bg-dark-950 text-caption text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]"
      >
        <FamilyLabel view={familyName(metadata, value, kind)} />
      </li>
    ))}
  </ul>
);
