import React from 'react';
import { Pill, Droplets, Compass, Link2, Sparkles, Layers } from 'lucide-react';
import { BioactivityProperties } from '../../types/bgc';
import { structureScope } from '../../utils/structureCompleteness';
import { StructureScopeChip } from '../common/StructureScopeChip';

interface PhysicochemicalMetricsProps {
  bioactivity?: BioactivityProperties | null;
}

export const PhysicochemicalMetrics: React.FC<PhysicochemicalMetricsProps> = ({ bioactivity }) => {
  if (!bioactivity) return null;

  const metrics = [
    {
      label: 'Molecular Weight',
      short: 'MW',
      val: bioactivity.molecular_weight !== null && bioactivity.molecular_weight !== undefined
        ? `${bioactivity.molecular_weight.toFixed(1)} Da`
        : null,
      ideal: '160 – 500 Da',
      icon: Pill,
      color: 'text-blue-700 dark:text-blue-500',
    },
    {
      label: 'Lipophilicity',
      short: 'LogP',
      val: bioactivity.logp !== null && bioactivity.logp !== undefined
        ? bioactivity.logp.toFixed(2)
        : null,
      ideal: '-0.4 – 5.0',
      icon: Droplets,
      color: 'text-cyan-700 dark:text-cyan-500',
    },
    {
      label: 'Polar Surface Area',
      short: 'TPSA',
      val: bioactivity.tpsa !== null && bioactivity.tpsa !== undefined
        ? `${bioactivity.tpsa.toFixed(1)} Å²`
        : null,
      ideal: '< 140 Å²',
      icon: Compass,
      color: 'text-emerald-700 dark:text-emerald-500',
    },
    {
      label: 'H-Bond Donors',
      short: 'HBD',
      val: bioactivity.hbd !== null && bioactivity.hbd !== undefined
        ? String(bioactivity.hbd)
        : null,
      ideal: '≤ 5',
      icon: Link2,
      color: 'text-purple-700 dark:text-purple-400',
    },
    {
      label: 'H-Bond Acceptors',
      short: 'HBA',
      val: bioactivity.hba !== null && bioactivity.hba !== undefined
        ? String(bioactivity.hba)
        : null,
      ideal: '≤ 10',
      icon: Layers,
      color: 'text-amber-700 dark:text-amber-500',
    },
    {
      label: 'Rotatable Bonds',
      short: 'RotB',
      val: bioactivity.rotatable_bonds !== null && bioactivity.rotatable_bonds !== undefined
        ? String(bioactivity.rotatable_bonds)
        : null,
      ideal: '≤ 10',
      icon: Sparkles,
      color: 'text-pink-700 dark:text-pink-500',
    },
  ];

  // T429: a tile exists only for a value the record holds (PIKAChU's molecular weight, ADMET-AI's fields); no "N/A" tile is drawn. When the
  // record holds none the card is not drawn, and the tab lists PIKAChU and ADMET-AI with their state and the recorded reason.
  const present = metrics.filter((m) => m.val !== null);
  if (present.length === 0) return null;

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm">
      <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100 mb-3 flex flex-wrap items-center gap-x-2 gap-y-1">
        <Pill className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
        Physicochemical & ADMET Properties
        {/* T454: the values are of the predicted core scaffold, not of the final metabolite */}
        <StructureScopeChip view={structureScope(bioactivity, 'properties')} />
      </h4>

      <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
        {present.map((m, idx) => {
          const Icon = m.icon;
          return (
            <div
              key={idx}
              className="p-3 rounded-xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200/70 dark:border-slate-800/70 flex flex-col justify-between"
            >
              <div className="flex items-center justify-between">
                <span className="text-caption font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wider">
                  {m.short}
                </span>
                <Icon className={`w-3.5 h-3.5 ${m.color}`} />
              </div>
              <div className="text-base font-bold text-slate-800 dark:text-slate-100 font-mono mt-1">
                {m.val}
              </div>
              <div className="text-caption text-slate-500 dark:text-slate-400 mt-1">
                Ideal: {m.ideal}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

