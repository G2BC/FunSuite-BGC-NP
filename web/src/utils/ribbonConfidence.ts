import type { ADomainFeature } from '../types/bgc';

/**
 * The confidence the assembly ribbon prints beside a module's monomer (T238, decision D19).
 *
 * The ribbon pairs `predicted_monomer_sequence[i]` (what RAIChU drew for module `i`) with `a_domains[i]` (what the
 * predictors called). They are the same substrate for almost every module. Where an A domain's top call is a substrate RAIChU
 * cannot draw, the headline structure uses the first call it can (Chemical Structure guide 4.11): the monomer is then the second
 * predictor's call (`Ala`) while the domain record still holds the top call (`4clBza`, antiSMASH, 100 %), so the domain's
 * confidence belongs to a substrate that is not the one printed. It is shown only beside the call it belongs to; otherwise
 * the module prints no percentage, and no value is invented in its place (the domain table below lists every call).
 */
export function ribbonConfidence(monomer: string, domain: ADomainFeature): number | null {
  const confidence = domain.confidence;
  if (confidence === undefined || confidence === null) return null;
  return domain.predicted_substrate === monomer ? confidence : null;
}
