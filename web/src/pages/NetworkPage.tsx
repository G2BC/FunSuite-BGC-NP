import React from 'react';
import { GcfNetworkGraph } from '../components/network/GcfNetworkGraph';
import { useBgcData } from '../context/BgcDataContext';

export const NetworkPage: React.FC<{ navigate: (route: string) => void }> = ({ navigate }) => {
  const { setSelectedBgcId } = useBgcData();

  const handleInspectBgc = (id: string) => {
    setSelectedBgcId(id);
    navigate(`#/bgcs/${id}`);
  };

  return (
    <div className="space-y-6">
      <GcfNetworkGraph onInspectBgc={handleInspectBgc} navigate={navigate} />
    </div>
  );
};
