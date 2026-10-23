import React from 'react';
import type { TierAStructurePrediction } from '../../types/bgc';
import { funbgcexRippCalls } from '../../utils/funbgcexRippCall';
import { analogHits, hintSmiles, recordedRoute } from '../../utils/structureRoute';
import { NothingRecordedLine } from '../common/ToolStateNote';
import { AnalogHitBlock } from './AnalogHitBlock';
import { CoreRouteTable } from './CoreRouteTable';
import { HintSmilesBlock } from './HintSmilesBlock';

/**
 * What the Chemical Structure tab says beside the route (T236): the cores and the route and reasons of each, the closest characterised cluster
 * by name, and antiSMASH's own core structure as a hint. Only for a record that carries its route: a report written before the
 * routing renders the tab as T231 left it, with no block of this panel and no empty state standing in for evidence nobody recorded.
 *
 * T430 (decision 52): the analog hit and the hint are drawn only when the record holds one; the evidence a record holds none of is ONE plain
 * line (`NothingRecordedLine`), not a frame with a sentence in it. The producer writes the same empty list whether a search found nothing or could
 * not run, so the line says that, and no more.
 */
export const ChemicalStructureRoutingPanel: React.FC<{ prediction?: TierAStructurePrediction | null }> = ({ prediction }) => {
  if (!prediction || recordedRoute(prediction) === null) return null;
  const hasAnalog = analogHits(prediction)?.state === 'hits';
  const hasHint = hintSmiles(prediction)?.state === 'hints';
  const nothing = [
    ...(hasAnalog ? [] : ['the closest characterised cluster (MIBiG KnownClusterBlast, FunBGCeX Similar BGC)']),
    ...(hasHint ? [] : ["antiSMASH's core structure of the region"]),
    ...(funbgcexRippCalls(prediction).state === 'none' ? ["FunBGCeX's RiPP precursor call"] : []),
  ];
  return (
    <div className="space-y-6" data-testid="chemical-structure-routing-panel">
      <CoreRouteTable prediction={prediction} />
      {(hasAnalog || hasHint) && (
        <div className={`grid grid-cols-1 ${hasAnalog && hasHint ? 'lg:grid-cols-2' : ''} gap-6 items-start`}>
          <AnalogHitBlock prediction={prediction} />
          <HintSmilesBlock prediction={prediction} />
        </div>
      )}
      <NothingRecordedLine what={nothing} />
    </div>
  );
};
