import React from 'react';
import type { CompoundMarkSpec } from '../../../utils/compoundMarks';
import { RADAR_HEIGHT, RADAR_RINGS, RADAR_WIDTH, pointsAttribute, radarLabels, radarPolygon, radarRing } from '../../../utils/radarGeometry';

export interface RadarPolygon {
  readonly key: string;
  /** What the compound is called: the polygon's name in the figure's text. */
  readonly name: string;
  readonly values: readonly number[];
  readonly mark: CompoundMarkSpec;
}

/**
 * A radar (section 7: each compound's percentile among DrugBank's approved drugs on seven axes): a polygon for each compound over shared axes of 0 to 100, in the compound's own colour with a
 * dot at each vertex. The figure is ONE image whose name lists every value; the axis labels are HTML in the type scale and sit around the drawing, so nothing scales below 12.33 px. The compound
 * is told apart in the legend beside it by colour AND shape (`CompoundMark`), and by its place in the figure's name.
 */
export const Radar: React.FC<{ name: string; axes: readonly { label: string }[]; polygons: readonly RadarPolygon[] }> = ({ name, axes, polygons }) => {
  if (polygons.length === 0 || axes.length < 3) return null;
  const labels = radarLabels(axes.length);
  const said = polygons.map((polygon) => `${polygon.name}: ${axes.map((axis, i) => `${axis.label} ${polygon.values[i].toFixed(0)}`).join(', ')}`).join('; ');
  return (
    <div role="img" aria-label={`${name}. ${said}`} className="relative mx-auto w-full max-w-[360px]" style={{ aspectRatio: `${RADAR_WIDTH} / ${RADAR_HEIGHT}`, minHeight: 190 }}>
      <svg viewBox={`0 0 ${RADAR_WIDTH} ${RADAR_HEIGHT}`} className="absolute inset-0 h-full w-full" aria-hidden="true">
        {RADAR_RINGS.map((level) => (
          <polygon key={level} points={pointsAttribute(radarRing(level, axes.length))} fill="none" stroke="var(--dv-line)" strokeWidth="1" vectorEffect="non-scaling-stroke" />
        ))}
        {radarRing(100, axes.length).map((p, i) => (
          <line key={i} x1="180" y1="112" x2={p.x.toFixed(1)} y2={p.y.toFixed(1)} stroke="var(--dv-line)" vectorEffect="non-scaling-stroke" />
        ))}
        {polygons.map((polygon) => {
          const points = radarPolygon(polygon.values);
          return (
            <g key={polygon.key}>
              <polygon points={pointsAttribute(points)} fill={polygon.mark.tone} fillOpacity="0.12" stroke={polygon.mark.tone} strokeWidth="2" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
              {points.map((p, i) => (
                <circle key={i} cx={p.x.toFixed(1)} cy={p.y.toFixed(1)} r="3" fill={polygon.mark.tone} />
              ))}
            </g>
          );
        })}
      </svg>
      {axes.map((axis, i) => (
        <span
          key={axis.label}
          aria-hidden="true"
          className="absolute whitespace-nowrap text-caption text-slate-900 dark:text-slate-100"
          style={{ left: `${labels[i].left}%`, top: `${labels[i].top}%`, transform: `translate(${labels[i].anchor === 'middle' ? '-50%' : labels[i].anchor === 'end' ? '-100%' : '0'}, -50%)` }}
        >
          {axis.label}
        </span>
      ))}
    </div>
  );
};
