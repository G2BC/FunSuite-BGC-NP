import React from 'react';
import { GcfNetworkGraph } from '../components/network/GcfNetworkGraph';
import { OrganismPanel } from '../components/common/OrganismPanel';

export const NetworkPage: React.FC<{ navigate: (route: string) => void }> = () => {
  return (
    <div className="space-y-6">
      <OrganismPanel />
      <GcfNetworkGraph />
    </div>
  );
};
