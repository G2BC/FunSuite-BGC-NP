import React from 'react';
import { GcfNetworkGraph } from '../components/network/GcfNetworkGraph';
import { useBgcData } from '../context/BgcDataContext';
import { OrganismPanel } from '../components/common/OrganismPanel';
import { bgcOpener } from '../utils/openBgc';

export const NetworkPage: React.FC<{ navigate: (route: string) => void }> = ({ navigate }) => {
  const { setSelectedBgcId } = useBgcData();

  const handleInspectBgc = bgcOpener(navigate, setSelectedBgcId);

  return (
    <div className="space-y-6">
      <OrganismPanel />
      <GcfNetworkGraph onInspectBgc={handleInspectBgc} navigate={navigate} />
    </div>
  );
};
