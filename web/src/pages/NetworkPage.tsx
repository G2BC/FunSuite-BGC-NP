import React from 'react';
import { GcfNetworkGraph } from '../components/network/GcfNetworkGraph';

export const NetworkPage: React.FC<{ navigate: (route: string) => void }> = () => {
  return (
    <div className="space-y-6">
      <GcfNetworkGraph />
    </div>
  );
};
