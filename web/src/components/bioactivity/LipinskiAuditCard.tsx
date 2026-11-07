import React from 'react';
import { CheckCircle2, XCircle, ShieldCheck } from 'lucide-react';
import { BioactivityProperties } from '../../types/bgc';
import { structureScope } from '../../utils/structureCompleteness';
import { StructureScopeChip } from '../common/StructureScopeChip';

interface LipinskiAuditCardProps {
  bioactivity?: BioactivityProperties | null;
}

// One rule-of-five check. A null input has no row (T429), and is never a pass.
const rule = (label: string, value: number | null | undefined, limit: number, format: (v: number) => string) =>
  value === null || value === undefined
    ? null
    : { label, pass: value <= limit, val: format(value) };

export const LipinskiAuditCard: React.FC<LipinskiAuditCardProps> = ({ bioactivity }) => {
  if (!bioactivity) return null;

  const qed = bioactivity.qed;
  const violations = bioactivity.lipinski_violations;
  const title = (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <ShieldCheck className="w-4 h-4 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
      <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
        Drug-Likeness & Lipinski Rule of 5
      </h4>
      {/* T454: the values are of the predicted core scaffold, not of the final metabolite */}
      <StructureScopeChip view={structureScope(bioactivity, 'properties')} />
    </div>
  );

  // QED and the violation count come from ADMET-AI (T40): without either there is no audit to draw (T429: no card then; the tab lists
  // ADMET-AI with its state and the recorded reason, a skipped run, a failure, or a structure it was not asked about).
  if ((qed === null || qed === undefined) && (violations === null || violations === undefined)) return null;

  // QED Rating
  let qedRating = 'Low Drug-likeness';
  let qedColor = 'text-amber-700 dark:text-amber-500';
  let qedRing = '#f59e0b';
  if (qed !== null && qed !== undefined && qed >= 0.67) {
    qedRating = 'Desirable Drug-likeness';
    qedColor = 'text-emerald-700 dark:text-emerald-500';
    qedRing = '#10b981';
  } else if (qed !== null && qed !== undefined && qed >= 0.49) {
    qedRating = 'Acceptable Drug-likeness';
    qedColor = 'text-cyan-700 dark:text-cyan-500';
    qedRing = '#06b6d4';
  }

  // Radial progress
  const radius = 34;
  const circumference = 2 * Math.PI * radius;

  // Lipinski 4 rules
  // A check exists only for an input the record holds (T429): a missing input has no row.
  const rules = [
    rule('MW ≤ 500 Da', bioactivity.molecular_weight, 500, (v) => `${v.toFixed(1)} Da`),
    rule('LogP ≤ 5.0', bioactivity.logp, 5.0, (v) => v.toFixed(2)),
    rule('HBD ≤ 5', bioactivity.hbd, 5, String),
    rule('HBA ≤ 10', bioactivity.hba, 10, String),
  ].filter((r): r is { label: string; pass: boolean; val: string } => r !== null);

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm space-y-4">
      <div className="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800">
        {title}
        {violations !== null && violations !== undefined && (
          <span
            className={`px-2.5 py-0.5 rounded-full text-xs font-bold ${
              violations === 0
                ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800'
                : 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border border-amber-200 dark:border-amber-800'
            }`}
          >
            {violations === 0 ? '0 Violations (Pass)' : `${violations} Violation(s)`}
          </span>
        )}
      </div>

      {/* Row: QED Dial + Rule Checklist */}
      <div className="grid grid-cols-1 sm:grid-cols-12 gap-4 items-center">
        {/* QED Dial */}
        {qed !== null && qed !== undefined && (
        <div className={`${rules.length > 0 ? 'sm:col-span-5' : 'sm:col-span-12'} flex flex-col items-center justify-center p-3 rounded-xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200/60 dark:border-slate-800/60 text-center`}>
            <>
              <div className="relative flex items-center justify-center mb-1">
                <svg className="w-20 h-20 transform -rotate-90" viewBox="0 0 84 84">
                  <circle
                    cx="42"
                    cy="42"
                    r={radius}
                    stroke="currentColor"
                    strokeWidth="6"
                    fill="transparent"
                    className="text-slate-200 dark:text-slate-800"
                  />
                  <circle
                    cx="42"
                    cy="42"
                    r={radius}
                    stroke={qedRing}
                    strokeWidth="6"
                    fill="transparent"
                    strokeDasharray={circumference}
                    strokeDashoffset={circumference - Math.round(qed * 100) / 100 * circumference}
                    strokeLinecap="round"
                    className="transition-all duration-1000 ease-out"
                  />
                </svg>
                <div className="absolute flex flex-col items-center justify-center">
                  <span className="text-base font-bold font-mono text-slate-800 dark:text-slate-100">
                    {qed.toFixed(2)}
                  </span>
                  <span className="text-caption text-slate-500 dark:text-slate-400 font-semibold uppercase">QED</span>
                </div>
              </div>
              <span className={`text-xs font-bold ${qedColor}`}>{qedRating}</span>
            </>
        </div>
        )}

        {/* 4 Rules Checklist */}
        {rules.length > 0 && (
        <div className={`${qed !== null && qed !== undefined ? 'sm:col-span-7' : 'sm:col-span-12'} space-y-1.5`}>
          {rules.map((r, idx) => (
            <div
              key={idx}
              className="flex items-center justify-between p-2 rounded-lg bg-slate-50 dark:bg-dark-950/60 border border-slate-200/60 dark:border-slate-800/60 text-xs"
            >
              <div className="flex items-center gap-1.5 font-medium text-slate-700 dark:text-slate-300">
                {r.pass ? (
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-500 shrink-0" />
                ) : (
                  <XCircle className="w-3.5 h-3.5 text-rose-500 shrink-0" />
                )}
                <span>{r.label}</span>
              </div>
              <span className="font-mono text-xs font-bold text-slate-600 dark:text-slate-400">
                {r.val}
              </span>
            </div>
          ))}
        </div>
        )}
      </div>
    </div>
  );
};
