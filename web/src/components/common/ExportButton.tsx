import React, { useState } from 'react';
import { Download, Check, Sparkles } from 'lucide-react';
import { exportSvg, exportPng, LegendItem, FigureExportOptions } from '../../utils/exportUtils';

interface ExportButtonProps {
  targetRef: React.RefObject<SVGSVGElement | null>;
  filename?: string;
  className?: string;
  size?: 'sm' | 'md';
  title?: string;
  subtitle?: string;
  metadata?: string;
  legend?: LegendItem[];
}

export const ExportButton: React.FC<ExportButtonProps> = ({
  targetRef,
  filename = 'funsuite_bgc_map_figure',
  className = '',
  size = 'md',
  title,
  subtitle,
  metadata,
  legend,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [exporting, setExporting] = useState<string | null>(null);

  const getExportOptions = (): FigureExportOptions => ({
    title,
    subtitle,
    metadata,
    legend,
    filename,
  });

  const handleExportSvg = () => {
    if (!targetRef.current) return;
    setExporting('svg');
    exportSvg(targetRef.current, `${filename}.svg`, getExportOptions());
    setTimeout(() => {
      setExporting(null);
      setIsOpen(false);
    }, 800);
  };

  const handleExportPng = async () => {
    if (!targetRef.current) return;
    setExporting('png');
    try {
      await exportPng(targetRef.current, `${filename}_300dpi.png`, getExportOptions(), 4);
    } catch (e) {
      console.error(e);
    }
    setTimeout(() => {
      setExporting(null);
      setIsOpen(false);
    }, 800);
  };

  const isSmall = size === 'sm';

  return (
    <div className={`relative inline-block text-left ${className}`}>
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className={`inline-flex items-center gap-1.5 rounded-lg border border-slate-300 dark:border-slate-700/80 bg-white dark:bg-dark-800/90 text-slate-700 dark:text-slate-300 hover:text-cyan-600 dark:hover:text-cyan-400 hover:border-cyan-500/50 hover:bg-slate-50 dark:hover:bg-dark-750 transition-all shadow-xs font-medium ${
          isSmall ? 'px-2.5 py-1 text-xs' : 'px-3 py-1.5 text-xs sm:text-sm'
        }`}
        title="Export publication-quality figure (Pure white background with title & legend)"
      >
        <Download className={isSmall ? 'w-3.5 h-3.5' : 'w-4 h-4'} />
        <span>Export</span>
      </button>

      {isOpen && (
        <>
          <div className="fixed inset-0 z-40" onClick={() => setIsOpen(false)} />
          <div className="absolute right-0 mt-1.5 w-64 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-dark-900 shadow-2xl p-1.5 z-50 animate-in fade-in zoom-in-95 duration-100">
            <div className="px-2.5 py-1 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 border-b border-slate-100 dark:border-slate-800 mb-1">
              Publication Figure (White BG)
            </div>
            <button
              onClick={handleExportSvg}
              disabled={exporting !== null}
              className="w-full flex items-center justify-between px-2.5 py-2 text-xs text-left rounded-lg text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-dark-800 hover:text-cyan-600 dark:hover:text-cyan-300 transition-colors cursor-pointer"
            >
              <div>
                <div className="font-semibold flex items-center gap-1.5">
                  <span>SVG Vector Graphics</span>
                  <span className="text-[10px] bg-cyan-500/15 text-cyan-700 dark:text-cyan-400 px-1.5 py-0.5 rounded font-mono">
                    Lossless
                  </span>
                </div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400">
                  White background + title & full legend
                </div>
              </div>
              {exporting === 'svg' && <Check className="w-4 h-4 text-emerald-500 animate-pulse" />}
            </button>

            <button
              onClick={handleExportPng}
              disabled={exporting !== null}
              className="w-full flex items-center justify-between px-2.5 py-2 text-xs text-left rounded-lg text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-dark-800 hover:text-purple-600 dark:hover:text-purple-300 transition-colors cursor-pointer"
            >
              <div>
                <div className="font-semibold flex items-center gap-1.5">
                  <span>PNG (300+ DPI)</span>
                  <span className="text-[10px] bg-purple-500/15 text-purple-700 dark:text-purple-300 px-1.5 py-0.5 rounded font-mono flex items-center gap-0.5">
                    <Sparkles className="w-2.5 h-2.5" /> High-Res
                  </span>
                </div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400">
                  300+ DPI for posters & manuscripts
                </div>
              </div>
              {exporting === 'png' && <Check className="w-4 h-4 text-emerald-500 animate-pulse" />}
            </button>
          </div>
        </>
      )}
    </div>
  );
};
