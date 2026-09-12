import React, { useState } from 'react';
import { Download, Check, Sparkles } from 'lucide-react';
import { exportSvg, exportPng } from '../../utils/exportUtils';

interface ExportButtonProps {
  targetRef: React.RefObject<SVGSVGElement | null>;
  filename?: string;
  className?: string;
  size?: 'sm' | 'md';
}

export const ExportButton: React.FC<ExportButtonProps> = ({
  targetRef,
  filename = 'fungibgc-figure',
  className = '',
  size = 'md',
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [exporting, setExporting] = useState<string | null>(null);

  const handleExportSvg = () => {
    if (!targetRef.current) return;
    setExporting('svg');
    exportSvg(targetRef.current, `${filename}.svg`);
    setTimeout(() => {
      setExporting(null);
      setIsOpen(false);
    }, 800);
  };

  const handleExportPng = async () => {
    if (!targetRef.current) return;
    setExporting('png');
    try {
      await exportPng(targetRef.current, `${filename}_300dpi.png`, 4);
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
        className={`inline-flex items-center gap-1.5 rounded-lg border border-slate-700/80 bg-dark-800/90 text-slate-300 hover:text-cyan-400 hover:border-cyan-500/50 hover:bg-dark-750 transition-all shadow-sm font-medium ${
          isSmall ? 'px-2.5 py-1 text-xs' : 'px-3 py-1.5 text-sm'
        }`}
        title="Export publication-quality figure"
      >
        <Download className={isSmall ? 'w-3.5 h-3.5' : 'w-4 h-4'} />
        <span>Export</span>
      </button>

      {isOpen && (
        <>
          <div className="fixed inset-0 z-40" onClick={() => setIsOpen(false)} />
          <div className="absolute right-0 mt-1.5 w-60 rounded-xl border border-slate-700 bg-dark-900 shadow-2xl p-1.5 z-50 animate-in fade-in zoom-in-95 duration-100">
            <div className="px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400 border-b border-slate-800 mb-1">
              Publication Figures
            </div>
            <button
              onClick={handleExportSvg}
              disabled={exporting !== null}
              className="w-full flex items-center justify-between px-2.5 py-2 text-xs text-left rounded-lg text-slate-200 hover:bg-dark-800 hover:text-cyan-300 transition-colors"
            >
              <div>
                <div className="font-medium flex items-center gap-1.5">
                  <span>SVG Vector Graphics</span>
                  <span className="text-[10px] bg-cyan-500/20 text-cyan-400 px-1 rounded">Lossless</span>
                </div>
                <div className="text-[10px] text-slate-400">Infinitely scalable vector format</div>
              </div>
              {exporting === 'svg' && <Check className="w-4 h-4 text-emerald-400 animate-pulse" />}
            </button>

            <button
              onClick={handleExportPng}
              disabled={exporting !== null}
              className="w-full flex items-center justify-between px-2.5 py-2 text-xs text-left rounded-lg text-slate-200 hover:bg-dark-800 hover:text-purple-300 transition-colors"
            >
              <div>
                <div className="font-medium flex items-center gap-1.5">
                  <span>PNG (300+ DPI)</span>
                  <span className="text-[10px] bg-purple-500/20 text-purple-300 px-1 rounded flex items-center gap-0.5">
                    <Sparkles className="w-2.5 h-2.5" /> High-Res
                  </span>
                </div>
                <div className="text-[10px] text-slate-400">Publication poster & manuscript ready</div>
              </div>
              {exporting === 'png' && <Check className="w-4 h-4 text-emerald-400 animate-pulse" />}
            </button>
          </div>
        </>
      )}
    </div>
  );
};
