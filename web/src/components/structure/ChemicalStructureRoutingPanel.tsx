import React from 'react';
import type { TierAStructurePrediction } from '../../types/bgc';
import { analogHits, coreEvidence, hintSmiles, recordedRoute } from '../../utils/structureRoute';
import { AnalogHitBlock } from './AnalogHitBlock';
import { CoreRouteTable } from './CoreRouteTable';
import { HintSmilesBlock } from './HintSmilesBlock';

/**
 * What the Chemical Structure tab says beside the route (T236): the cores and the route and reasons of each, the closest characterised cluster
 * by name, and antiSMASH's own core structure as a hint. Only for a record that carries its route: a report written before the
 * routing renders the tab as T231 left it, with no block of this panel and no empty state standing in for evidence nobody recorded.
 *
 * T430 (decision 52) and T629 (decision 73): the analog hit and the hint are drawn only when the record holds one, and a block with nothing to say is not drawn and not
 * announced: no line says what the record does not hold.
 */
export const ChemicalStructureRoutingPanel: React.FC<{ prediction?: TierAStructurePrediction | null }> = ({ prediction }) => {
  if (!prediction || recordedRoute(prediction) === null) return null;
  const hasCores = coreEvidence(prediction)?.state === 'rows';
  const hasAnalog = analogHits(prediction)?.state === 'hits';
  const hasHint = hintSmiles(prediction)?.state === 'hints';
  // T630: a cluster with no core, no analog hit and no hint has nothing to list here (its card says the route and the recorded reason)
  if (!hasCores && !hasAnalog && !hasHint) return null;
  return (
    <div className="space-y-6" data-testid="chemical-structure-routing-panel">
      <CoreRouteTable prediction={prediction} />
      {(hasAnalog || hasHint) && (
        <div className={`grid grid-cols-1 ${hasAnalog && hasHint ? 'lg:grid-cols-2' : ''} gap-6 items-start`}>
          <AnalogHitBlock prediction={prediction} />
          <HintSmilesBlock prediction={prediction} />
        </div>
      )}
    </div>
  );
};
