import React from 'react';
import type { ADomainFeature, ConsolidatedBGC } from '../../types/bgc';
import { cyclizationCell, rippCardShown } from '../../utils/chemicalStructureRecord';
import { firstDrawableCalls } from '../../utils/firstDrawableCall';
import { curatedChemistryView } from '../../utils/curatedChemistry';
import { structureOfRecordView } from '../../utils/structureOfRecord';
import { bgcToolStates } from '../../utils/toolStates';
import { ToolStatesList } from '../common/ToolStateNote';
import { AssemblyRibbon } from './AssemblyRibbon';
import { BgcMapScorecard } from './BgcMapScorecard';
import { CatalyticDomainTable } from './CatalyticDomainTable';
import { CuratedChemistryPanel } from './CuratedChemistryPanel';
import { ChemicalStructureRoutingPanel } from './ChemicalStructureRoutingPanel';
import { ChemicalStructureViewer } from './ChemicalStructureViewer';
import { RippPrecursorViewer } from './RippPrecursorViewer';
import { StructureOfRecordNote } from './StructureOfRecordNote';

/**
 * The Chemical Structure tab of one cluster (T430, decision 52, "do not show empty frontend components"; T629, decision 73: data first). A card is drawn for
 * a result and for nothing else: no gauge with "N/A" in it for a BGC-MAP that did not score, no ribbon or table with a sentence in it for a record that has no
 * module or domain, no RiPP card for a hunter that found no candidate, no block for evidence the record holds none of. A tool that FAILED keeps one short line
 * (`ToolStatesList`: tools that share a failure and a reason are one row); tools that were skipped, not asked for or given no input are not listed, and the opt-in
 * PARAS says nothing when the run did not ask for it. A cluster with no Chemical Structure record says one line.
 *
 * The selected domain is the page's (T175): the ribbon and the table share it through the two props, which are required.
 */
interface ChemicalStructureTabProps {
  bgc: ConsolidatedBGC;
  selectedDomainId: string | null;
  onSelectDomain: (domain: ADomainFeature) => void;
}

export const ChemicalStructureTab: React.FC<ChemicalStructureTabProps> = ({ bgc, selectedDomainId, onSelectDomain }) => {
  const prediction = bgc.structure_prediction;
  const states = bgcToolStates(bgc, 'chemical_structure');
  const list = <ToolStatesList states={states} heading="Tools that gave this cluster no result" groupSame />;
  if (!prediction) {
    return (
      <div className="space-y-6" data-testid="chemical-structure-tab">
        {list}
        {states.every((s) => s.kind !== 'failed') && (
          <p data-testid="chemical-structure-nothing" className="text-xs text-slate-700 dark:text-slate-300">
            No Chemical Structure result for this cluster.
          </p>
        )}
      </div>
    );
  }
  const firstDrawable = firstDrawableCalls(prediction);
  const score = prediction.bgc_map_match_score;
  const showScore = score !== null && score !== undefined;
  const showRipp = rippCardShown(prediction);
  const beside = showScore || showRipp;
  const monomers = prediction.predicted_monomer_sequence ?? [];
  const domains = prediction.a_domains ?? [];
  return (
    <div className="space-y-6" data-testid="chemical-structure-tab">
      {/* T602: what the structure of this cluster is (the join of Chemical Structure and BGC Annotate); nothing for a record with no join */}
      <StructureOfRecordNote view={structureOfRecordView(prediction)} />

      {/* T606: the curated match and compound set first; the predicted chemistry (everything below) sits behind "Predicted (superseded)" when the structure of record is curated */}
      <CuratedChemistryPanel
        key={bgc.consolidated_id}
        view={curatedChemistryView(bgc)}
        predicted={
          <div className="space-y-6">
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
              <div className={beside ? 'lg:col-span-7' : 'lg:col-span-12'}>
                <ChemicalStructureViewer prediction={prediction} bgcId={bgc.consolidated_id} />
              </div>
              {beside && (
                <div className="lg:col-span-5 space-y-6">
                  {showScore && <BgcMapScorecard score={score} />}
                  {showRipp && <RippPrecursorViewer prediction={prediction} />}
                </div>
              )}
            </div>

            {/* T236: the cores and their routes and reasons, the analog hit and antiSMASH's core structure (a route-bearing record only) */}
            <ChemicalStructureRoutingPanel key={bgc.consolidated_id} prediction={prediction} />

            {monomers.length > 0 && (
              <AssemblyRibbon
                monomers={monomers}
                domains={domains}
                selectedDomainId={selectedDomainId}
                onSelectDomain={onSelectDomain}
                release={cyclizationCell(prediction)?.text ?? null}
                firstDrawable={firstDrawable}
              />
            )}

            {domains.length > 0 && (
              <CatalyticDomainTable
                domains={domains}
                selectedDomainId={selectedDomainId}
                onSelectDomain={onSelectDomain}
                firstDrawable={firstDrawable}
              />
            )}
          </div>
        }
      />

      {list}
    </div>
  );
};
