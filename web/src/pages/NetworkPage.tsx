import React from 'react';
import { GcfNetworkGraph } from '../components/network/GcfNetworkGraph';

/**
 * The view `GCF Network`, `#/s/<sample>/all/gcf-network`: offered only for a genome whose report holds gene cluster families (`utils/viewMenu.ts`), so there is always a family to draw. A genome with none
 * has no such view (a MIBiG reference family is a line of the dashboard's Reference matches and a column of `Clusters`).
 */
export const NetworkPage: React.FC<{ navigate: (route: string) => void }> = () => {
  return (
    <div className="space-y-6">
      <GcfNetworkGraph />
    </div>
  );
};
