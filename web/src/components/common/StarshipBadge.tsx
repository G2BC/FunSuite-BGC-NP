import React from 'react';
import { Sparkles } from 'lucide-react';
import { MobilomeContext } from '../../types/bgc';

interface StarshipBadgeProps {
  mobilome?: MobilomeContext;
  showDetails?: boolean;
  size?: 'sm' | 'md' | 'lg';
}

export const StarshipBadge: React.FC<StarshipBadgeProps> = ({
  mobilome,
  showDetails = true,
  size = 'md',
}) => {
  if (!mobilome || !mobilome.is_starship_linked) {
    return (
      <span className="text-xs text-slate-600 dark:text-slate-400 italic">None</span>
    );
  }

  const isSmall = size === 'sm';
  const isLarge = size === 'lg';

  return (
    <span
      className={`inline-flex items-center gap-1.5 font-medium rounded-full border transition-all duration-300 ${
        isSmall
          ? 'px-2.5 py-0.5 text-xs'
          : isLarge
          ? 'px-3.5 py-1 text-sm'
          : 'px-2.5 py-0.5 text-xs'
      } bg-gradient-to-r from-amber-500/15 via-purple-500/15 to-amber-500/15 border-amber-500/40 text-amber-800 dark:text-amber-300 shadow-xs`}
      title={`Starship Mobilome Element: ${mobilome.element_id || 'Linked'} | Captain: ${mobilome.captain_gene || 'Recombinase'} | Distance: ${mobilome.distance_to_bgc} bp`}
    >
      <Sparkles className={`${isSmall ? 'w-3 h-3' : isLarge ? 'w-4 h-4' : 'w-3.5 h-3.5'} text-amber-600 dark:text-amber-400 animate-pulse`} aria-hidden="true" />
      <span className="font-semibold tracking-wide">
        {mobilome.element_id || 'Active'}
      </span>
      {showDetails && mobilome.captain_gene && (
        <span className="text-purple-800 dark:text-purple-300 opacity-90 hidden sm:inline">
          | Cap: {mobilome.captain_gene}
        </span>
      )}
    </span>
  );
};
