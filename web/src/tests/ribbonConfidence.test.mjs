import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

// Pure helper of the running app, loaded through Node's TypeScript type stripping (types-only imports).
import { ribbonConfidence } from '../utils/ribbonConfidence.ts';

const srcDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const ribbon = fs.readFileSync(path.join(srcDir, 'components', 'structure', 'AssemblyRibbon.tsx'), 'utf-8');

const domain = (extra = {}) => ({
  domain_id: 'nrpspksdomains_AFUA_6G12080_AMP-binding.1',
  locus_tag: 'AFUA_6G12080',
  domain_type: 'A',
  predicted_substrate: '4clBza',
  confidence: 1.0,
  tool: 'antiSMASH_NRPSPredictor',
  ...extra,
});

describe('The assembly ribbon prints a confidence only beside the call it belongs to (T238, decision D19)', () => {
  // Where the headline structure uses the first call RAIChU can draw instead of a top call it cannot (demo BGC_008:
  // Stachelhaus-NN's Ala instead of antiSMASH's 4clBza), `predicted_monomer_sequence` holds Ala for the module while the domain
  // record holds 4clBza at 100 %. The ribbon pairs them by position: printing "Ala (100 %)" would state a confidence nobody gave.
  it('keeps the percentage beside the domain\'s own call', () => {
    assert.strictEqual(ribbonConfidence('4clBza', domain()), 1.0);
    assert.strictEqual(ribbonConfidence('Ala', domain({ predicted_substrate: 'Ala', confidence: 0.6 })), 0.6);
  });

  it('prints none beside a monomer that is another predictor\'s call, and invents nothing in its place', () => {
    assert.strictEqual(ribbonConfidence('Ala', domain()), null);
    assert.strictEqual(ribbonConfidence('', domain()), null);
  });

  it('prints none for a domain that records no confidence (as before), also when the call matches', () => {
    assert.strictEqual(ribbonConfidence('4clBza', domain({ confidence: null })), null);
    assert.strictEqual(ribbonConfidence('4clBza', domain({ confidence: undefined })), null);
    assert.strictEqual(ribbonConfidence('4clBza', domain({ confidence: 0 })), 0); // a recorded 0 is a value, not an absence
  });

  it('is the only way the ribbon reads a domain\'s confidence', () => {
    assert.ok(ribbon.includes("import { ribbonConfidence } from '../../utils/ribbonConfidence';"));
    // T453: a domain with a substrate selection prints the typed score of the call it was drawn with (`ribbonScore`); an older report keeps this one
    assert.ok(ribbon.includes('const confidence = view === null ? ribbonConfidence(monomer, domain) : null;'));
    assert.ok(ribbon.includes('{confidence !== null && ('));
    assert.doesNotMatch(ribbon, /domain\.confidence/, 'the ribbon must not print domain.confidence directly: it may belong to another call');
  });

  it('fails each way the pairing can go wrong again (the scan, run over mutated sources)', () => {
    const readsDomainConfidence = (source) => /domain\.confidence/.test(source);
    assert.strictEqual(readsDomainConfidence(ribbon), false);
    assert.strictEqual(readsDomainConfidence(ribbon.replace('const confidence = view === null ? ribbonConfidence(monomer, domain) : null;', 'const confidence = domain.confidence;')), true);
    assert.strictEqual(readsDomainConfidence(ribbon.replace('{confidence !== null && (', '{domain.confidence != null && (')), true);
  });
});
