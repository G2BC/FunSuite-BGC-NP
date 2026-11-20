import React from 'react';
import { classTone } from '../../../utils/genomeBgcPrediction';
import { viewLinkProps } from '../../../utils/openBgc';
import { CHART_LINK } from '../charts/chartLink';

/** A class with its colour, as a link to the clusters of that class (the Clusters view's `class` filter). */
export const ClassLink: React.FC<{ classWord: string }> = ({ classWord }) => (
  <a {...viewLinkProps('clusters', { class: classWord })} className={CHART_LINK}>
    <span className="inline-flex items-baseline gap-1.5">
      <i className="dv-key" style={{ '--c': classTone(classWord) } as React.CSSProperties} aria-hidden="true" />
      {classWord}
    </span>
  </a>
);
