import React, { useState } from 'react';
import { Download, Check, Sparkles, Loader } from 'lucide-react';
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
  const [exporting, setExporting] = useState<'svg' | 'png' | null>(null);
  const [lastExported, setLastExported] = useState<'svg' | 'png' | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  const getExportOptions = (): FigureExportOptions => ({
    title,
    subtitle,
    metadata,
    legend,
    filename,
  });

  const handleExportSvg = async () => {
    if (!targetRef.current || exporting) return;
    setExporting('svg');
    setExportError(null);
    try {
      exportSvg(targetRef.current, `${filename}.svg`, getExportOptions());
      setLastExported('svg');
      setTimeout(() => {
        setLastExported(null);
        setIsOpen(false);
      }, 1200);
    } catch (e) {
      console.error(e);
      setExportError('SVG export failed. See console for details.');
    } finally {
      setExporting(null);
    }
  };

  const handleExportPng = async () => {
    if (!targetRef.current || exporting) return;
    setExporting('png');
    setExportError(null);
    try {
      await exportPng(targetRef.current, `${filename}_300dpi.png`, getExportOptions(), 4);
      setLastExported('png');
      setTimeout(() => {
        setLastExported(null);
        setIsOpen(false);
      }, 1200);
    } catch (e) {
      console.error(e);
      setExportError('PNG export failed. See console for details.');
    } finally {
      setExporting(null);
    }
  };

  const isSmall = size === 'sm';

  return (
    <div className={`relative inline-block text-left ${className}`}>
      <button
        type="button"
        onClick={() => {
          setIsOpen(!isOpen);
          setExportError(null);
        }}
        className={`inline-flex items-center gap-1.5 rounded-lg border border-slate-300 dark:border-slate-700/80 bg-white dark:bg-dark-800/90 text-slate-800 dark:text-slate-200 hover:text-cyan-700 dark:hover:text-cyan-400 hover:border-cyan-500/50 hover:bg-slate-50 dark:hover:bg-dark-750 transition-all shadow-xs font-medium focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-hidden ${
          isSmall ? 'px-2.5 py-1 text-xs' : 'px-3 py-1.5 text-xs sm:text-sm'
        }`}
        title="Export publication-quality figure (forced light background, 300+ DPI PNG)"
        aria-haspopup="true"
        aria-expanded={isOpen}
      >
        {exporting ? (
          <Loader className={`${isSmall ? 'w-3.5 h-3.5' : 'w-4 h-4'} animate-spin text-cyan-600 dark:text-cyan-400`} aria-hidden="true" />
        ) : (
          <Download className={isSmall ? 'w-3.5 h-3.5' : 'w-4 h-4'} aria-hidden="true" />
        )}
        <span>Export</span>
      </button>

      {isOpen && (
        <>
          <div className="fixed inset-0 z-40" onClick={() => setIsOpen(false)} />
          <div className="absolute right-0 mt-1.5 w-72 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-dark-900 shadow-2xl p-1.5 z-50">
            <div className="px-3 py-1.5 text-caption font-bold uppercase tracking-widest text-slate-600 dark:text-slate-400 border-b border-slate-100 dark:border-slate-800 mb-1">
              Publication Figure · Forced White BG
            </div>

            {/* SVG option */}
            <button
              type="button"
              onClick={handleExportSvg}
              disabled={exporting !== null}
              className="w-full flex items-center justify-between px-3 py-2.5 text-xs text-left rounded-lg text-slate-800 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-dark-800 hover:text-cyan-700 dark:hover:text-cyan-300 transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-wait focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-hidden"
            >
              <div>
                <div className="font-semibold flex items-center gap-1.5">
                  <span>SVG Vector Graphics</span>
                  <span className="text-caption bg-cyan-500/15 text-cyan-800 dark:text-cyan-400 px-1.5 py-0.5 rounded font-mono font-bold">
                    Lossless
                  </span>
                </div>
                <div className="text-caption text-slate-600 dark:text-slate-400 mt-0.5">
                  Light theme · title · full legend · defs preserved
                </div>
              </div>
              {exporting === 'svg' && <Loader className="w-4 h-4 text-cyan-600 dark:text-cyan-500 animate-spin shrink-0" aria-hidden="true" />}
              {lastExported === 'svg' && exporting !== 'svg' && <Check className="w-4 h-4 text-emerald-600 dark:text-emerald-500 shrink-0" aria-hidden="true" />}
            </button>

            {/* PNG option */}
            <button
              type="button"
              onClick={handleExportPng}
              disabled={exporting !== null}
              className="w-full flex items-center justify-between px-3 py-2.5 text-xs text-left rounded-lg text-slate-800 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-dark-800 hover:text-purple-700 dark:hover:text-purple-300 transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-wait focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-hidden"
            >
              <div>
                <div className="font-semibold flex items-center gap-1.5">
                  <span>PNG (300+ DPI)</span>
                  <span className="text-caption bg-purple-500/15 text-purple-800 dark:text-purple-300 px-1.5 py-0.5 rounded font-mono font-bold flex items-center gap-0.5">
                    <Sparkles className="w-2.5 h-2.5" aria-hidden="true" />
                    High-Res
                  </span>
                </div>
                <div className="text-caption text-slate-600 dark:text-slate-400 mt-0.5">
                  4× rasterization · posters &amp; manuscripts
                </div>
              </div>
              {exporting === 'png' && <Loader className="w-4 h-4 text-purple-500 animate-spin shrink-0" aria-hidden="true" />}
              {lastExported === 'png' && exporting !== 'png' && <Check className="w-4 h-4 text-emerald-600 dark:text-emerald-500 shrink-0" aria-hidden="true" />}
            </button>

            {/* Error banner */}
            {exportError && (
              <div className="mt-1 mx-1 px-3 py-2 rounded-lg bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-800 text-caption text-red-700 dark:text-red-400 font-medium">
                {exportError}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
};
