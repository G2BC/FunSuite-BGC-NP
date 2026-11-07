import React, { useState } from 'react';
import {
  HelpCircle,
  FileJson,
  LayoutDashboard,
  TableProperties,
  ClipboardList,
  Binary,
  Network,
  Download,
  ShieldCheck,
  Tag,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { ROUTE_TONES } from '../components/common/StructureRoute';
import { BGC_ANNOTATE_COMMAND } from '../utils/annotationRecord';
import { BGC_MAP_TRAINING_CAVEAT } from '../utils/bgcMapCaveat';
import { ROUTE_MEANINGS, ROUTE_WORDS, STRUCTURE_ROUTES } from '../utils/structureRoute';
import { DETECTOR_TYPE_TOOLS, detectorTypeGlossary, tierGlossary } from '../utils/evidenceTier';

export const HelpPage: React.FC = () => {
  const [openSection, setOpenSection] = useState<string>('sec1');

  const toggleSection = (id: string) => {
    setOpenSection(openSection === id ? '' : id);
  };

  const SECTIONS = [
    {
      id: 'sec1',
      title: '1. Ingesting Data & Managing Projects',
      icon: FileJson,
      content: (
        <div className="space-y-3 text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
          <p>
            FunSuite-BGC-NP is designed for automated data ingestion and local processing:
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-slate-600 dark:text-slate-400">
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Drag &amp; Drop Dropzone:</strong> Drop any genome sequence file (<code className="text-cyan-700 dark:text-cyan-400 font-mono font-semibold">.gbk</code>, <code className="text-cyan-700 dark:text-cyan-400 font-mono font-semibold">.fasta</code>, <code className="text-cyan-700 dark:text-cyan-400 font-mono font-semibold">.zip</code>) directly onto the Home page dropzone.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Live Telemetry Monitor:</strong> During execution, the pipeline displays live tool completion logs, duration counters, and a progress bar.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Automated Result Loading:</strong> When a pipeline job finishes, the consolidated dataset is automatically loaded into the discovery studio.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'sec2',
      title: '2. Dashboard & Population-Scale Analytics',
      icon: LayoutDashboard,
      content: (
        <div className="space-y-3 text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
          <p>
            The <strong>Dashboard</strong> provides a high-level panoramic summary of the fungal genome&apos;s secondary metabolome:
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-slate-600 dark:text-slate-400">
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Analytical KPI Banner:</strong> Displays total consolidated BGC count, High-Confidence consensus BGCs and GCF family diversity, and the number of candidate captains that starfish found in the genome, with their captain families. The tile is drawn when starfish ran; a run that did not ask for starfish (or a report that cannot say) has no tile. The MIBiG tile counts the BGCs by their known-cluster status (curated match, weak similarity, no reference match, from the rule that lets a MIBiG hit name a BGC): a BGC with no hit is counted "no reference match" only when the report records that the MIBiG search ran (a skipped BiG-SCAPE is one word in the tile). Absence of a match is not evidence of novelty. It counts captains, not BGCs: FunSuite analyses one genome, and starfish delimits Starship elements only by finding the same site empty in another genome.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">What a page says about a tool (T630):</strong> a page shows data, and a line only for a tool that <em>failed</em>: its name, the word <em>Failed</em> and the reason the step recorded (for BGC Mining also a tool a web job asked for and the report holds no output of, <em>No output</em>). A tool that ran, was skipped, was not requested or is not in the report is not listed: the matrix and the tables show what the tools produced, and the Progress page and the run&apos;s logs show what was asked. A chart, tile, column or track of a tool that gave nothing is not drawn: the candidate-captain chart, tile, column and Track 2 need starfish captains, the GCF ID column needs a BiG-SCAPE run, and a funnel stage appears only with a count (or with the failure of its tool). A step that completed says nothing about itself; a degraded or failed one shows its level and the tools that lack a result. A result of a REST service (ClassyFire, Deep-PK) carries one short label, <em>REST service, not reproducible</em>, and its tooltip says why: the answer depends on the server&apos;s data at the time of the request, and the response hash identifies the response FunSuite received. Gene Prediction, when it takes the host genome&apos;s gene models from NCBI, is the one step that uses the network while it runs (the Progress page says so for a job that asked for it); a failure there is reported and the step is then degraded.</li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Class Distribution:</strong> Donut breakdown across secondary metabolite classes (Polyketide, NRP, Terpene, RiPP, Hybrid PKS-NRPS, Indole, Saccharide). Clicking any slice filters the BGC Explorer directly.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Candidate Captains by Family:</strong> Counts the candidate captains that starfish found in the genome (starfish Gene Finder: tyrosine-recombinase genes confirmed by its YR profiles), per captain family, the best <code className="text-cyan-700 dark:text-cyan-400 font-mono font-semibold">YRsuperfams.p1-512.hmm</code> profile hit, or &ldquo;no family hit&rdquo;. Starship elements and the BGCs inside them are not computed, because starfish needs a second genome to delimit an element.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Tool Overlap Consensus Matrix:</strong> Heatmap showing pairwise agreement between antiSMASH, f-BGM, funbgcex, and other discovery engines.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'sec-annotate',
      title: '3. BGC Annotate: What Each Gene Does',
      icon: ClipboardList,
      content: (
        <div className="space-y-3 text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
          <p>
            The <strong>BGC Annotate</strong> page (its tab in the step strip, <code className="text-cyan-700 dark:text-cyan-400 font-mono font-semibold">#/bgc-annotate</code>) lists every cluster with what that step decided for its genes:
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-slate-600 dark:text-slate-400">
            <li>
              <strong className="text-slate-900 dark:text-slate-200">One row per cluster:</strong> its genes per role (the coloured chips, with a count) and per evidence level (E1, a characterized reference, down to E5, nothing informative), how many of the genes assessed for catalytic integrity are competent, how many are of unknown role, the transcription-factor and transporter (TCDB) families, and the annotators that ran on it and those that did not.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Open a cluster:</strong> the cluster&apos;s id opens its page on the BGC Annotate tab, where each gene shows its role, protein class, level, integrity, localization (with the share of the protein DeepLoc read), classical-secretion class and flags, and its Evidence button lists what the role rests on. The address of that tab is <code className="text-cyan-700 dark:text-cyan-400 font-mono font-semibold">#/bgcs/&lt;cluster id&gt;?tab=annotate</code>.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Not computed:</strong> when BGC Annotate has not run on the sample, or ran no annotator, the page says so and lists nothing: an absent annotation is never drawn as a finding. Run it with <code className="text-cyan-700 dark:text-cyan-400 font-mono font-semibold">{BGC_ANNOTATE_COMMAND}</code> and reload the sample.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">An annotator that did not run:</strong> the page, a cluster&apos;s tab and the dashboard card name each annotator that failed or that the run did not list, with the reason BGC Annotate&apos;s report records (a failure keeps the tool&apos;s own error), once for the whole sample; the tools of an annotator that ran without them (a licensed tool that is not installed) are named too. The optional CUPP annotator, which a run has to ask for, is one plain line, never a row. A table cell that has no value for an annotator says that annotator&apos;s state (<em>Failed</em>, <em>Not requested</em>, <em>Not searched</em>), and a column of the gene table that no gene has a value for is left out with a line that says why. A dataset opened from a file written before this record names no cause.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">The BGC Annotate column:</strong> the BGC Explorer, the dashboard&apos;s top hits and the Chemical Classification and Bioactivity &amp; Properties tables show each cluster&apos;s genes, the roles that hold one (the coloured chips, with a count) and the share of genes of unknown role; the GCF network&apos;s details drawer says the same in a row. The dashboard adds the sample up in a BGC Annotate card. A cluster with no summary shows nothing in it (the page of each cluster has the whole sentence), except when reconciliation, which writes the summaries, failed: the column then says so in a few words. A table in which no cluster has anything to show has no BGC Annotate column, and the dashboard&apos;s card is drawn only for a sample with summaries or a failure.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Annotated TSV, GFF3 and GenBank:</strong> below the table, each file BGC Annotate writes with its summaries added is a download: the BGC table, the GFF3, the gene table, one GenBank per cluster, or all of them in one ZIP. A cluster&apos;s tab offers its own GenBank. They are copies of the consolidation&apos;s files: the files in <code className="text-cyan-700 dark:text-cyan-400 font-mono font-semibold">consolidated/</code> stay as BGC Mining wrote them, because Chemical Structure and BGC Annotate read them. The list is the server&apos;s, read from the sample&apos;s <code className="text-cyan-700 dark:text-cyan-400 font-mono font-semibold">bgc_annotate/exports/</code>; a dataset opened from a file has no sample on the server to ask.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">The step strip scrolls:</strong> with the five step tabs and the other pages the strip is wider than any window, so it scrolls sideways. Tab and Shift+Tab move through it and bring each tab into view, and the tab of the page you are on is brought into view when the page opens.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'sec3',
      title: '4. BGC Explorer & Multi-Faceted Filtering',
      icon: TableProperties,
      content: (
        <div className="space-y-3 text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
          <p>
            The <strong>BGC Explorer</strong> offers fine-grained tabular exploration and filtering across all predicted clusters:
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-slate-600 dark:text-slate-400">
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Faceted Filters:</strong> Filter instantaneously by genomic scaffold, consensus class, evidence tier (multi_evidence, single_evidence, anchor_only), or minimum MIBiG homology percentage. There is no Starship filter: linking a BGC to an element needs a second genome, and FunSuite analyses one.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Nearest Candidate Captain:</strong> This column, also in the dashboard&apos;s top hits, gives the distance and side of the closest starfish candidate captain on the BGC&apos;s contig within the report&apos;s distance threshold (1,000 bp by default), and whether that captain is oriented like the BGC&apos;s first gene, the BGC gene nearest the captain: a filled chip marks the one oriented like it, an outlined chip the others. It is a FunSuite heuristic (distance and orientation), not a Starship call. With no captain within the threshold the cell says so, with the number; a dash means no starfish run; hover for the reason.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Global Search:</strong> Search by BGC id, consensus class, scaffold, a gene&apos;s locus tag, name or product, or GCF family ID. A gene is found by what the input file names it and by the product BGC Annotate gives it (the input&apos;s own, or the name FunSuite predicts): FunSuite reads no functional annotation (Pfam, CAZyme, GO ...) from the input file.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Action Buttons:</strong> Click <code className="text-cyan-700 dark:text-cyan-400 font-mono font-semibold">Inspect</code> on any row to open that BGC directly in the multi-track visualizer.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'sec4',
      title: '5. Interactive Genomic Track Visualizer',
      icon: Binary,
      content: (
        <div className="space-y-3 text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
          <p>
            The <strong>Visualizer</strong> is an interactive SVG canvas displaying the complete genomic context of a single BGC:
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-slate-600 dark:text-slate-400">
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Navigation:</strong> Use the zoom buttons (<code className="text-slate-800 dark:text-slate-200 font-mono">+ / -</code>) or the Mini-Map viewport brush to pan smoothly across the cluster. From the keyboard, click the track or Tab into it first: while the focus is in the track, <code className="text-slate-800 dark:text-slate-200 font-mono">+</code> / <code className="text-slate-800 dark:text-slate-200 font-mono">-</code> zoom, <code className="text-slate-800 dark:text-slate-200 font-mono">0</code> resets the view and the left / right arrows open the previous / next BGC (on a gene they move along the cluster instead); with the focus anywhere else they do nothing.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Gene Coding Arrows:</strong> Directional arrows represent CDS features colored strictly by functional assignment:
              <div className="flex flex-wrap gap-2 mt-2">
                <span className="px-2 py-0.5 rounded bg-indigo-100 text-indigo-800 border border-indigo-300 dark:bg-indigo-950 dark:text-indigo-300 dark:border-indigo-700 font-mono text-caption font-semibold">Core Biosynthetic</span>
                <span className="px-2 py-0.5 rounded bg-cyan-100 text-cyan-800 border border-cyan-300 dark:bg-cyan-950 dark:text-cyan-300 dark:border-cyan-700 font-mono text-caption font-semibold">Tailoring Enzyme</span>
                <span className="px-2 py-0.5 rounded bg-amber-100 text-amber-800 border border-amber-300 dark:bg-amber-950 dark:text-amber-300 dark:border-amber-700 font-mono text-caption font-semibold">Transporter</span>
                <span className="px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 border border-emerald-300 dark:bg-emerald-950 dark:text-emerald-300 dark:border-emerald-700 font-mono text-caption font-semibold">Regulator</span>
                <span className="px-2 py-0.5 rounded bg-pink-100 text-pink-800 border border-pink-300 dark:bg-pink-950 dark:text-pink-300 dark:border-pink-700 font-mono text-caption font-semibold">Resistance</span>
              </div>
              <p className="mt-2">
                An arrow carries its locus tag only when its body (the arrow without its head) is wide enough to hold it, and a narrower gene has none, selected or not. Hover it or Tab onto it for its popover, select it (click, Enter or Space) to open it on the BGC Annotate tab with its evidence, or zoom in until the arrow is wide enough.
              </p>
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Captains:</strong> Track 2 marks the starfish captains on the BGC&apos;s contig (candidate captains on a whole genome; captains on a Gene Prediction sequence), and the <em>Starship Machinery</em> tab lists them with family, bit score, E-value, span and, for a Gene Prediction sequence, their state and profile coverage, beside the sequence&apos;s components. It also gives, for each of them, the distance, the side and the orientation against the BGC&apos;s first gene (a FunSuite heuristic, distance and orientation), and Track 2 outlines the nearest one when it is oriented like the first gene.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">MIBiG &amp; FunBGCs Synteny tab:</strong> The gene pairs KnownClusterBlast scored against the top MIBiG reference cluster, one row per pair in scoring order: the query gene at its real coordinates and strand, the DIAMOND percent identity and the reference gene. When the report records the reference gene&apos;s position (a report made by a recent version), the matched reference genes are drawn at those positions, with their strand, on a ruler of their own (bases counted from the first gene of the reference cluster, not coordinates of the MIBiG record); only the matched genes are drawn, and the query and reference scales differ. A report without the positions (or with only some of them) shows the pairs as a ladder, not to scale. A pair whose query gene is not in the BGC is listed as such.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'sec5',
      title: '6. Chemical Structures, Classification & Bioactivity',
      icon: Network,
      content: (
        <div className="space-y-3 text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
          <p>
            Connecting genomic loci directly to synthesized chemical natural product scaffolds:
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-slate-600 dark:text-slate-400">
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Structure Routes:</strong> The Chemical Structure step reads the core enzymes of each cluster and gives the cluster one of six routes: Assembled, Partial, Homology analog, Class only, Needs review or Skipped (the glossary below says what each means). Only a collinear NRPS is Assembled: it goes through antiSMASH specificities, the Stachelhaus-NN code matcher (a FunSuite heuristic), the upstream MASPR predictor (maspr engine), PARAS when asked (the launcher&apos;s optional PARAS box: its call is listed after the others in a domain&apos;s substrate calls, with its own number and its top 5) and RAIChU to produce a 2D SMILES and a publication SVG diagram. NRPS-like enzymes and fungal RiPP precursors are Partial: building blocks and core-peptide candidates only, no SMILES. Polyketide synthases, terpene synthases and the other routes get no structure. The Explorer&apos;s Structure route column, the Discovery funnel&apos;s route row and the Chemical Structure tab of each cluster show the route; a report written before the routing shows the two-way word it stored and says its route is not recorded. On a cluster&apos;s Chemical Structure tab, a table lists its core enzymes with the route of each and the reason that step recorded, the closest characterised cluster is shown by name only (no structure is recorded for it), and antiSMASH&apos;s own core structure is shown as text and, where the Chemical Structure step drew it with PIKAChU, as a drawing under the same title, labelled as a hint that assumes a collinear assembly line and is not a prediction. Where a module of an Assembled structure was drawn with the first call RAIChU can draw because the tool&apos;s top call is a substrate RAIChU cannot draw (a FunSuite heuristic over the tool&apos;s top call), the assembly ribbon and the domain table each say so, in the Chemical Structure step&apos;s own words. A card of that tab is drawn only for a result: every tool that gave the cluster nothing (RAIChU, BGC-MAP, the A-domain predictors, the RiPP precursor hunter, the structure routing itself, PARAS when it was asked for) is listed once, in one box at the bottom, with a state word (Failed, Skipped, Not asked, No input, No answer, Not run) and the reason the Chemical Structure step recorded, and a report that gives no reason says so; the Chemical Structure page says the same once for the whole sample.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">BGC-MAP Matching:</strong> Evaluates the cross-modal attention probability <code className="text-emerald-700 dark:text-emerald-400 font-mono font-semibold">P(SMILES | BGC)</code> between candidate structures and BGC protein sequences. A structure with a wildcard atom (an unassigned module) is shown as a partial fragment and is not scored, classified or sent to any service. {BGC_MAP_TRAINING_CAVEAT}
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Chemical Classes:</strong> the NPClassifier pathway/superclass/class of each predicted SMILES (upstream NP-Classifier, run locally), the ClassyFire ChemOnt kingdom/superclass/class/subclass of the same SMILES (REST service; each label with its chemont_id), the MIBiG-hit class and the FunSuite rule-based class. CHAMOIS ChemOnt classes predicted from the BGC genes appear too, but only if you asked for them (the launcher&apos;s CHAMOIS box, funsuite chemical-classification --chamois); it runs locally.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Properties:</strong> The Bioactivity &amp; Properties step reports the PIKAChU molecular weight of each predicted structure, the ADMET-AI LogP, TPSA, hydrogen-bond donors and acceptors, QED and Lipinski violations, and, only if you asked for it (the launcher&apos;s Deep-PK box, funsuite bioactivity-properties --deeppk), Deep-PK&apos;s pharmacokinetic and toxicity endpoints from an external server. Bioactivity propensity scores are not computed: no predictor is wired.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">When a tool gave a result nothing:</strong> a card, chart, column or table is drawn only for a tool that answered; it is never drawn empty. The Chemical Classification and Bioactivity &amp; Properties pages list each tool once, with a state word and the reason its step recorded, in its own words: <em>Answered</em>, <em>Failed</em> (for example ClassyFire&apos;s server answering HTTP 500, with that message), <em>Skipped</em> (a run told not to run it), <em>Not asked</em> (a cluster with no predicted structure, with the structure route&apos;s reason), <em>No input</em>, <em>No answer</em> (the tool should have answered and the record gives no reason; so does a report written before the reason was recorded), <em>Not run</em> (the step wrote no record) and <em>Not computed</em> (no tool of FunSuite produces it). A table cell whose tool gave nothing prints only the state word and points at that statement. Each cluster&apos;s Chemical Classification and Bioactivity &amp; Properties tab does the same for that cluster. A tool you have to ask for (CHAMOIS, Deep-PK) that the run did not ask for is one plain line, never a card.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'sec6',
      title: '7. Exporting Publication Figures & Reports',
      icon: Download,
      content: (
        <div className="space-y-3 text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
          <p>
            Generate high-resolution, peer-review ready assets with a single click:
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-slate-600 dark:text-slate-400">
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Vector SVG Export:</strong> Click <code className="text-cyan-700 dark:text-cyan-400 font-mono font-semibold">Export SVG</code> in the Visualizer to save an infinitely scalable vector diagram of the cluster and its domain features.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">High-Res PNG Export:</strong> Export 300 DPI raster diagrams suitable for slides and manuscripts.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Tabular Reports:</strong> Download complete cluster metadata as CSV or TSV directly from the BGC Explorer data grid.
            </li>
          </ul>
        </div>
      ),
    },
  ];

  const GLOSSARY_ITEMS = [
    {
      term: 'FunSuite Evidence Tiers',
      badge: 'Four words',
      badgeClass: 'bg-emerald-100 text-emerald-800 border-emerald-300 dark:bg-emerald-950 dark:text-emerald-300 dark:border-emerald-800',
      description: 'How many independent kinds of detector evidence (antiSMASH, FunBGCeX, f-BGM, CASSIS, icsbgc) support the genes of a BGC\'s core, computed by the FunSuite Consensus Merger (an in-house rule, not an external tool). It is not a count of tools, and it says nothing about a curated reference: the curated-match label of BGC Annotate does. The rule and its numbers are provisional until they are calibrated on held-out genomes. A report from before the evidence tiers holds the words High, Medium and Low, a count of tools, and is shown as recorded.',
      tiers: true,
    },
    {
      term: 'Starship Mobile Element',
      badge: 'Not computed here',
      badgeClass: 'bg-slate-100 text-slate-700 border-slate-300 dark:bg-slate-950 dark:text-slate-300 dark:border-slate-700',
      description: 'Giant fungal mobile element (typically 20 kb to over 500 kb) led by a captain tyrosine recombinase, which can carry cargo genes such as BGCs. starfish delimits one by finding the same site empty in another genome; FunSuite analyses one genome, so it reports no elements, boundaries or cargo.',
    },
    {
      term: 'Captain / Candidate Captain',
      badge: 'starfish Gene Finder',
      badgeClass: 'bg-purple-100 text-purple-800 border-purple-300 dark:bg-purple-950 dark:text-purple-300 dark:border-purple-800',
      description: 'A tyrosine-recombinase (YR) gene that starfish annotate finds and confirms with its YR profiles, the kind of gene that leads a Starship. Its captain family is the best YRsuperfams.p1-512.hmm profile hit. On a Starship sequence (the output of Gene Prediction) it is a captain; on a whole genome it stays a candidate captain, because one genome gives no element around it.',
    },
    {
      term: 'BGC-MAP Score',
      badge: 'P(SMILES | BGC) ∈ [0, 1]',
      badgeClass: 'bg-cyan-100 text-cyan-800 border-cyan-300 dark:bg-cyan-950 dark:text-cyan-300 dark:border-cyan-800',
      description: `Cross-modal bidirectional attention score computed by a 9-model ensemble evaluating the likelihood that a candidate chemical structure was produced by a given BGC. ${BGC_MAP_TRAINING_CAVEAT}`,
    },
    {
      term: 'Structure Routes',
      badge: 'Six routes',
      badgeClass: 'bg-emerald-100 text-emerald-800 border-emerald-300 dark:bg-emerald-950 dark:text-emerald-300 dark:border-emerald-800',
      description:
        'What the Chemical Structure step does with a cluster, from the core enzymes it finds in it. Only Assembled holds a structure (a SMILES); the other five say why there is none. The BGC Mining evidence tier (multi_evidence, single_evidence, anchor_only) is a different thing and keeps its name.',
      routes: true,
    },
  ];

  return (
    <div className="space-y-10 pb-16">
      {/* HEADER SECTION */}
      <div className="border-b border-slate-200 dark:border-slate-800 pb-6 space-y-3">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-100 dark:bg-emerald-950/60 border border-emerald-300 dark:border-emerald-800/80 text-emerald-800 dark:text-emerald-300 text-xs font-mono font-semibold">
          <HelpCircle className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
          <span>User Guide &amp; Reference Manual</span>
        </div>
        <h1 className="text-3xl sm:text-4xl font-extrabold text-slate-900 dark:text-white tracking-tight">
          How to Use FunSuite-BGC-NP
        </h1>
        <p className="text-sm text-slate-600 dark:text-slate-400 max-w-3xl leading-relaxed">
          A comprehensive guide for exploring fungal secondary metabolism datasets, navigating multi-track visualizers, understanding chemoinformatics predictions, and exporting publication assets.
        </p>
      </div>

      {/* ACCORDION USER GUIDE SECTIONS */}
      <div className="space-y-4">
        <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
          <span>Platform Operation Walkthrough</span>
        </h2>

        <div className="space-y-3">
          {SECTIONS.map((sec) => {
            const Icon = sec.icon;
            const isOpen = openSection === sec.id;
            return (
              <div
                key={sec.id}
                className="bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 rounded-2xl overflow-hidden shadow-sm transition-colors"
              >
                <button
                  type="button"
                  onClick={() => toggleSection(sec.id)}
                  aria-expanded={isOpen}
                  className="w-full px-6 py-4 flex items-center justify-between text-left hover:bg-slate-50 dark:hover:bg-dark-850/60 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none focus-visible:-outline-offset-2"
                >
                  <div className="flex items-center gap-3">
                    <div className="p-2 rounded-xl bg-slate-100 dark:bg-dark-950 border border-slate-200 dark:border-slate-800 text-cyan-700 dark:text-cyan-400">
                      <Icon className="w-5 h-5" aria-hidden="true" />
                    </div>
                    <span className="font-bold text-sm sm:text-base text-slate-900 dark:text-slate-100">{sec.title}</span>
                  </div>
                  {isOpen ? (
                    <ChevronUp className="w-5 h-5 text-slate-500 dark:text-slate-400" aria-hidden="true" />
                  ) : (
                    <ChevronDown className="w-5 h-5 text-slate-500 dark:text-slate-400" aria-hidden="true" />
                  )}
                </button>

                {isOpen && (
                  <div className="px-6 pb-6 pt-2 border-t border-slate-200 dark:border-slate-800/80">
                    {sec.content}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* TERMINOLOGY & BADGE GLOSSARY */}
      <div className="space-y-4 pt-4">
        <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
          <Tag className="w-5 h-5 text-purple-600 dark:text-purple-400" aria-hidden="true" />
          <span>Terminology &amp; Badge Glossary</span>
        </h2>
        <p className="text-xs text-slate-600 dark:text-slate-400">
          Standardized biological indicators and quantitative metrics used throughout the platform.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {GLOSSARY_ITEMS.map((item, idx) => (
            <div
              key={idx}
              className={`p-5 rounded-2xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 space-y-2.5 shadow-sm flex flex-col justify-between ${
                item.routes || item.tiers ? 'md:col-span-2 lg:col-span-3' : ''
              }`}
              data-testid={item.routes ? 'help-structure-routes' : item.tiers ? 'help-evidence-tiers' : undefined}
            >
              <div>
                <div className="flex items-center justify-between gap-2 mb-2">
                  <h3 className="font-bold text-xs sm:text-sm text-slate-900 dark:text-slate-100">{item.term}</h3>
                  <span className={`text-caption font-mono font-semibold px-2 py-0.5 rounded border ${item.badgeClass}`}>
                    {item.badge}
                  </span>
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">{item.description}</p>
                {item.routes && (
                  <dl className="mt-3 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                    {STRUCTURE_ROUTES.map((route) => (
                      <div key={route} className="space-y-1">
                        <dt>
                          <span className={`inline-block text-caption font-semibold px-2 py-0.5 rounded-full border ${ROUTE_TONES[route]}`}>
                            {ROUTE_WORDS[route]}
                          </span>
                        </dt>
                        <dd className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">{ROUTE_MEANINGS[route]}.</dd>
                      </div>
                    ))}
                  </dl>
                )}
                {item.tiers && (
                  <dl className="mt-3 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                    {tierGlossary().map((row) => (
                      <div key={row.word} className="space-y-1">
                        <dt className="text-xs font-mono font-semibold text-slate-900 dark:text-slate-100">{row.word}</dt>
                        <dd className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">{row.meaning}</dd>
                      </div>
                    ))}
                    {(Object.keys(DETECTOR_TYPE_TOOLS) as Array<keyof typeof DETECTOR_TYPE_TOOLS>).map((type) => (
                      <div key={type} className="space-y-1">
                        <dt className="text-xs font-mono font-semibold text-slate-900 dark:text-slate-100">{type}</dt>
                        <dd className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">{detectorTypeGlossary(type)}</dd>
                      </div>
                    ))}
                  </dl>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
