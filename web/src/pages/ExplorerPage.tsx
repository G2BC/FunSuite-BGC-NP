import React from 'react';
import { FacetedFilters } from '../components/explorer/FacetedFilters';
import { BgcDataGrid } from '../components/explorer/BgcDataGrid';
import { useBgcData } from '../context/BgcDataContext';

export const ExplorerPage: React.FC<{ navigate: (route: string) => void }> = ({ navigate }) => {
  const { setSelectedBgcId } = useBgcData();

  const handleInspectBgc = (id: string) => {
    setSelectedBgcId(id);
    navigate(`#/bgcs/${id}`);
  };

  return (
    <div className="space-y-6">
      <FacetedFilters />
      <BgcDataGrid onInspectBgc={handleInspectBgc} />
    </div>
  );
};
