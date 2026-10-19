import React from 'react';
import type { TierAStructurePrediction } from '../../types/bgc';
import { recordedRoute } from '../../utils/structureRoute';
import { AnalogHitBlock } from './AnalogHitBlock';
import { CoreRouteTable } from './CoreRouteTable';
import { HintSmilesBlock } from './HintSmilesBlock';

/**
 * What the Chemical Structure tab says beside the route (T236): the cores and the route and reasons of each, the closest characterised cluster
 * by name, and antiSMASH's own core structure as a hint. Only for a record that carries its route: a report written before the
 * routing renders the tab as T231 left it, with no block of this panel and no empty state standing in for evidence nobody recorded.
 */
export const ChemicalStructureRoutingPanel: React.FC<{ prediction?: TierAStructurePrediction | null }> = ({ prediction }) => {
  if (!prediction || recordedRoute(prediction) === null) return null;
  return (
    <div className="space-y-6" data-testid="chemical-structure-routing-panel">
      <CoreRouteTable prediction={prediction} />
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
        <AnalogHitBlock prediction={prediction} />
        <HintSmilesBlock prediction={prediction} />
      </div>
    </div>
  );
};
