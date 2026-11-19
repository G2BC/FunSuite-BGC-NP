/**
 * Where the labels of the element map go (T801; the function `place_flags` of `docs/redesign/tools/build_dashboards.py`, `docs/redesign/proposal.md` section 6.4).
 *
 * The Starship dashboard's map flags the captain and every Starship component above its gene: a stem rises from the gene and a label (the family, a mark for the state) hangs from the
 * stem, in a lane. The labels are laid out ONCE, for the narrowest desktop map (`MAP_NOMINAL_PX`, the map at a 1280 px window), and only gain room on a wider one, so the same element
 * has the same lanes at every width from 1280 px up. Two labels meet when they overlap within `LABEL_GAP_PX` of each other; this module answers, for the stems and labels given, in which
 * lane each label goes (0 is the lowest) and on which side of its stem it hangs, such that:
 *
 *  - no two labels of one lane meet;
 *  - no stem runs through a label below it, and no stem of a label above runs through this one (a stem rises from the map to its own lane);
 *  - every label stays inside the map.
 *
 * Labels that cannot meet each other are separate GROUPS and are solved apart; within a group the fewest lanes that give a layout are used (a search over the lane and the side of each label in
 * the order of the stems, bounded by `SEARCH_BUDGET` steps). A label hangs to the right of its stem unless only the other side fits. When no layout fits (a group too crowded for the budget),
 * the group is laid as a staircase: one lane for each label, so no two labels meet and every stem is shorter than the label above it is low; this is the answer of last resort and is said by the
 * result (`staircase`). Pure: no React and no measurement, so `flagLayout.test.mjs` runs it without a browser and compares it with the Python function on the real Starships.
 */

/** The width of the map the layout is made for, in px: the map of the Starship dashboard in a 1280 px window. A wider window only adds room. */
export const MAP_NOMINAL_PX = 1150;

/** The height of a lane, in px: a label is one line of text and its stem. */
export const LANE_PX = 24;

/** The room kept beside a label and between two stems and a label, in px. */
export const LABEL_GAP_PX = 8;
const STEM_CLEARANCE_PX = 3;
const GROUP_REACH_PX = 16;
/** Half the width of the mark at the foot of a stem: the label starts this far to the side of its stem. */
export const STEM_OFFSET_PX = 8;

/** The estimated advance of one character of a label, and what the label holds besides its name (the state mark, the family mark and their gaps), in px at 12.33 px type. */
export const FLAG_CHAR_PX = 7.4;
export const FLAG_EXTRA_PX = 40;

/** The most steps the search for a layout may take for one group before the staircase is used. */
export const SEARCH_BUDGET = 200_000;

export interface FlagRequest {
  /** Where the stem stands, in px of the map (0 to `mapWidth`). */
  x: number;
  /** The width of the label, in px. */
  width: number;
}

export interface FlagSpot {
  /** 0 is the lowest lane. */
  lane: number;
  /** The label hangs to the LEFT of its stem (it ends at the stem) rather than to the right. */
  leftOfStem: boolean;
}

export interface FlagPlacement {
  spots: FlagSpot[];
  /** The number of lanes the map needs (at least 1 when there is a flag). */
  lanes: number;
  /** True when some group could not be laid out within the budget and took the staircase. */
  staircase: boolean;
}

/** The width of a label by the length of its name: an estimate, a little wide, so two labels of a lane never touch. */
export const flagWidth = (name: string): number => FLAG_CHAR_PX * name.length + FLAG_EXTRA_PX;

interface Placed {
  lane: number;
  a: number;
  b: number;
  stem: number;
}

function layGroup(group: readonly number[], flags: readonly FlagRequest[], mapWidth: number): { choice: FlagSpot[]; exact: boolean } {
  let budget = SEARCH_BUDGET;
  for (let lanes = 1; lanes <= group.length + 1; lanes += 1) {
    const placed: Placed[] = [];
    const choice: FlagSpot[] = [];
    const fits = (lane: number, a: number, b: number, x: number): boolean => {
      for (const other of placed) {
        if (other.lane === lane && !(b + LABEL_GAP_PX < other.a || a - LABEL_GAP_PX > other.b)) return false; // two labels of one lane would meet
        if (other.lane < lane && other.a - STEM_CLEARANCE_PX <= x && x <= other.b + STEM_CLEARANCE_PX) return false; // this stem would run through a label below it
        if (other.lane > lane && a - STEM_CLEARANCE_PX <= other.stem && other.stem <= b + STEM_CLEARANCE_PX) return false; // a stem from above would run through this label
      }
      return true;
    };
    const search = (k: number): boolean => {
      if (k === group.length) return true;
      if (budget <= 0) return false;
      const { x, width } = flags[group[k]];
      for (let lane = 0; lane < lanes; lane += 1) {
        for (const left of [false, true]) {
          budget -= 1;
          const a = left ? x + STEM_OFFSET_PX - width : x - STEM_OFFSET_PX;
          const b = left ? x + STEM_OFFSET_PX : x - STEM_OFFSET_PX + width;
          if (a < 0 || b > mapWidth - 2 || !fits(lane, a, b, x)) continue;
          placed.push({ lane, a, b, stem: x });
          choice.push({ lane, leftOfStem: left });
          if (search(k + 1)) return true;
          placed.pop();
          choice.pop();
        }
      }
      return false;
    };
    if (search(0)) return { choice, exact: true };
    if (budget <= 0) break;
  }
  // no layout fits (or the search ran out): a staircase, one lane for each label; a label that would pass the map's end hangs to the left of its stem
  return { choice: group.map((index, k) => ({ lane: k, leftOfStem: flags[index].x + flags[index].width > mapWidth - 2 })), exact: false };
}

/**
 * The lane and the side of each flag, in the order given. `flags` are in px of the map of width `mapWidth`; the groups are made in the order of the stems, so the answer does not depend on the
 * order the flags are listed in.
 */
export function placeFlags(flags: readonly FlagRequest[], mapWidth: number = MAP_NOMINAL_PX): FlagPlacement {
  const order = flags.map((_, i) => i).sort((i, j) => flags[i].x - flags[j].x || i - j);
  const groups: number[][] = [];
  let reach: number | null = null;
  for (const i of order) {
    const { x, width } = flags[i];
    if (reach === null || x - width - GROUP_REACH_PX > reach) groups.push([]);
    groups[groups.length - 1].push(i);
    reach = Math.max(reach ?? 0, x + width + GROUP_REACH_PX);
  }
  const spots: FlagSpot[] = flags.map(() => ({ lane: 0, leftOfStem: false }));
  let staircase = false;
  for (const group of groups) {
    const { choice, exact } = layGroup(group, flags, mapWidth);
    if (!exact) staircase = true;
    group.forEach((index, k) => {
      spots[index] = choice[k];
    });
  }
  return { spots, lanes: spots.length === 0 ? 0 : Math.max(...spots.map((spot) => spot.lane)) + 1, staircase };
}
