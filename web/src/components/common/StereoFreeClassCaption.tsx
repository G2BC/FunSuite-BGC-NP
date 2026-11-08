import React from 'react';
import { STEREO_FREE_CLASS_TEXT } from '../../utils/classyfireMatch';

/**
 * The compact form of the stereo-free sentence (T462, board decision 57) for a card that prints ClassyFire's class in a line of its own (the molecule gallery): the one constant,
 * `STEREO_FREE_CLASS_TEXT`, and nothing else. The caller decides whether it applies (`showsStereoFreeClass`). The Chemical Classification tab marks the class in its table with a
 * dagger and says the sentence once under it (`components/classification/CompoundClassesTable.tsx`); how ClassyFire matched an exact answer is not said anywhere (T770, decision 73).
 */
export const StereoFreeClassCaption: React.FC = () => (
  <p role="note" data-testid="gallery-stereo-free-class" className="mb-2 text-caption text-amber-900 dark:text-amber-200 [overflow-wrap:anywhere]">
    {STEREO_FREE_CLASS_TEXT}
  </p>
);
