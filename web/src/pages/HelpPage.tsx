import React, { useState } from 'react';
import {
  HelpCircle,
  UploadCloud,
  FolderOpen,
  Activity,
  Compass,
  LayoutDashboard,
  Table2,
  Dna,
  Download,
  Keyboard,
  ShieldCheck,
  Tag,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { ROUTE_TONES } from '../components/common/StructureRoute';
import { RULE_LINK_CLASS } from '../components/common/RuleLink';
import { pageLinkProps } from '../utils/openBgc';
import { RULES_ROUTE } from '../utils/rulesRoute';
import { BGC_ANNOTATE_COMMAND } from '../utils/annotationRecord';
import { CURATED_LABEL_WORDS, EVIDENCE_LEVELS, LEVEL_NAMES } from '../utils/annotationRecord';
import { BGC_MAP_TRAINING_CAVEAT } from '../utils/bgcMapCaveat';
import { HOST_CONTEXTS, HOST_CONTEXT_WORDS } from '../utils/hostContext';
import { ROUTE_MEANINGS, ROUTE_WORDS, STRUCTURE_ROUTES } from '../utils/structureRoute';
import { DETECTOR_TYPE_TOOLS, detectorTypeGlossary, tierGlossary } from '../utils/evidenceTier';
import {
  BGC_ANNOTATE,
  BGC_MINING,
  BIOACTIVITY_PROPERTIES,
  CHEMICAL_CLASSIFICATION,
  CHEMICAL_STRUCTURE,
  GENE_PREDICTION,
  stepLabel,
  stepTitle,
} from '../utils/steps';

/** A command, a file name or a route written in a sentence. */
const Code: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <code className="text-cyan-700 dark:text-cyan-400 font-mono font-semibold [overflow-wrap:anywhere]">{children}</code>
);

/** The lead-in of a list item. */
const Lead: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <strong className="text-slate-900 dark:text-slate-200">{children}</strong>
);

const SECTION_TEXT = 'space-y-3 text-xs text-slate-700 dark:text-slate-300 leading-relaxed';
const LIST = 'list-disc pl-5 space-y-1.5 text-slate-600 dark:text-slate-400';

export const HelpPage: React.FC = () => {
  const [openSection, setOpenSection] = useState<string>('run');

  const toggleSection = (id: string) => {
    setOpenSection(openSection === id ? '' : id);
  };

  const SECTIONS = [
    {
      id: 'run',
      title: '1. Start a job from the Home page',
      icon: UploadCloud,
      content: (
        <div className={SECTION_TEXT}>
          <p>
            Drop a genome on the Home page, choose what to run and press Start. The Home page also lists the runs the server already holds.
          </p>
          <ul className={LIST}>
            <li>
              <Lead>Add a genome.</Lead> Drag a file onto the drop zone or browse for it: GenBank (<Code>.gbk</Code>, <Code>.gbff</Code>, <Code>.gb</Code>, <Code>.genbank</Code>), FASTA with its GFF3 (<Code>.fasta</Code>, <Code>.fna</Code>, <Code>.fa</Code> with <Code>.gff</Code> or <Code>.gff3</Code>), or a <Code>.zip</Code>, <Code>.tar.gz</Code> or <Code>.tgz</Code> archive of them. A FASTA without a GFF3 has no gene models: {stepTitle(BGC_MINING)} refuses it unless Gene Prediction is ticked. The file is staged on the server and nothing runs until you press Start.
            </li>
            <li>
              <Lead>Name and CPUs.</Lead> The sample identifier names the results folder. The thread slider starts at every CPU the server may use; lower it to leave cores free.
            </li>
            <li>
              <Lead>{stepTitle(GENE_PREDICTION)} (opt-in).</Lead> For one small sequence with no gene models, typically a Starship (exactly one record, within the size limit the box states). Choose a strategy (the default combines five predictors with protein evidence) and where the host genome&apos;s gene models come from: fetched from NCBI while the step runs, replayed from the server&apos;s cache with no request, a GFF3 you upload, or none. When it is ticked, {stepTitle(BGC_MINING)} reads the predicted genes, starfish and CoreFinder always run and BiG-SCAPE never does.
            </li>
            <li>
              <Lead>{stepTitle(BGC_MINING)} tools.</Lead> antiSMASH is mandatory. FunBGCeX and icsBGC are ticked by default; f-BGM, starfish and CoreFinder are optional; CASSIS needs the anchor gene IDs you give, and the launcher holds Start until you do. The MIBiG search, BiG-SCAPE and the consensus merge run automatically.
            </li>
            <li>
              <Lead>Options for the later steps.</Lead> Each box says what it costs and what leaves the machine. Ticked by default: DeepTMHMM2 (transmembrane topology), HIT-EC (EC numbers), ConTP (a vote for transporters, non-commercial licence) and PARAS (A-domain substrates). Off by default: CUPP (CAZyme groups), the sensitive eggNOG search, CHAMOIS (ChemOnt classes from the genes) and Deep-PK, which sends the predicted structures to an external server. The host context (plant, animal, both, or not declared) is a value you give and is never inferred; tools aimed at one host run only under a host that fits.
            </li>
            <li>
              <Lead>No thresholds.</Lead> A job runs the documented defaults and records them; the About page says where. SignalP 6, DeepLoc 2.1, Phobius and TargetP 2.0 are academic-licence programs you choose when you run <Code>funsuite setup</Code>, not here; the server reports which it uses.
            </li>
            <li>
              <Lead>Start.</Lead> A pre-flight checks every tool the job needs before anything runs. A missing one stops the job at once and names the <Code>funsuite setup</Code> command that installs it; nothing is downloaded while a job runs.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'open',
      title: '2. Open results you already have',
      icon: FolderOpen,
      content: (
        <div className={SECTION_TEXT}>
          <p>
            Click a run in the Completed runs box to open its Dashboard. To open results that live elsewhere on this machine, use <strong>Open a results folder</strong> in the same box:
          </p>
          <ul className={LIST}>
            <li>
              <Lead>Give a path.</Lead> Type or paste the path of a folder on this machine.
            </li>
            <li>
              <Lead>One sample or many.</Lead> The folder can be one sample&apos;s results folder or a folder that holds several (a results directory, a batch folder), Starship and whole-genome results alike. The server finds the samples inside it and lists each with the folder it came from.
            </li>
            <li>
              <Lead>Every view works.</Lead> An opened sample opens like the server&apos;s own: the BGC pages, the evidence rows, the exports and the final output. What is read for a sample is read only inside that sample&apos;s folder.
            </li>
            <li>
              <Lead>Remembered until removed.</Lead> Opened folders stay in the list until you press <strong>Remove</strong> on them. A folder that has since disappeared is listed as missing and is not loaded.
            </li>
            <li>
              <Lead>A sample that cannot be loaded says why.</Lead> Results written by an older version, whose folder predates the five-step layout or whose report the current version cannot read, show a message naming the reason and are not loaded; nothing is shown partly. Run the pipeline on that sample again.
            </li>
            <li>
              <Lead>Only on this machine.</Lead> The field works only while <Code>funsuite view</Code> listens on a loopback address (the default, <Code>127.0.0.1</Code>). A server started with <Code>--host 0.0.0.0</Code> refuses it, because the server has no login and a path typed by any visitor would be read from its disk.
            </li>
          </ul>
          <p>
            You can also start the server on a results root, <Code>funsuite view results</Code>, and every sample under it is listed.
          </p>
        </div>
      ),
    },
    {
      id: 'progress',
      title: '3. Follow a job on the Progress page',
      icon: Activity,
      content: (
        <div className={SECTION_TEXT}>
          <p>
            Start opens the Progress page; while a job runs, the pill in the header brings you back to it from any page.
          </p>
          <ul className={LIST}>
            <li>
              <Lead>Stages.</Lead> One panel for each step the job runs. {stepTitle(BGC_ANNOTATE)} and {stepTitle(CHEMICAL_STRUCTURE)} run at the same time after {stepTitle(BGC_MINING)}, and the job waits for both before the curated join and {stepTitle(CHEMICAL_CLASSIFICATION)}. Each stage ends complete, degraded or failed; a degraded or failed one lists the tools that lack a result with the reason they recorded.
            </li>
            <li>
              <Lead>Tools.</Lead> Each tool shows its state and, when it did not finish, the reason in the tool&apos;s own words.
            </li>
            <li>
              <Lead>Log.</Lead> The terminal below follows the job live. Autoscroll can be switched off and the log copied.
            </li>
            <li>
              <Lead>Cancel Job.</Lead> Stops the job and terminates every tool it started; nothing is merged.
            </li>
            <li>
              <Lead>When it ends.</Lead> A dialog says what each step made and names any tool that failed or any step that was degraded (Escape closes it); a failed or cancelled job says why. <strong>View Results</strong> opens the Dashboard and <strong>Download .zip</strong> gives the results and the logs.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'place',
      title: '4. Where you are: the address, the bar and the view menu',
      icon: Compass,
      content: (
        <div className={SECTION_TEXT}>
          <p>
            Every place in the results has an address, <Code>#/s/&lt;sample&gt;/&lt;cluster or all&gt;/&lt;view&gt;</Code>: the sample, one cluster or <Code>all</Code> for the whole sample, and the view. A reload, Back and Forward return to the same place, and a copied address opens it in another browser (the address of a sample of an opened folder only on a server that opened the same folder). What you choose inside a view (the set of columns, a filter, a page, the full track, the reference of the synteny figure) is part of the address too.
          </p>
          <ul className={LIST}>
            <li>
              <Lead>The bar.</Lead> The first row of the header says where you are: the wordmark (a link to Home), a sample picker, the scope (<Code>Whole genome</Code> or <Code>Whole Starship</Code>) and a cluster picker, then the running job, About, How to Use and the theme. A picker opens a list of links with a filter field: type words in any order and any case, Down, Up, Home and End move, Enter follows and Escape closes it and gives the focus back. A sample you choose opens on its dashboard; a cluster you choose keeps the view you are on, and from the whole sample opens {stepTitle(BGC_MINING)}. Prev and Next step through the clusters, and through the samples of an opened folder.
            </li>
            <li>
              <Lead>The view menu.</Lead> The second row lists the views of the place as links, the one you are on in bold. For the whole sample, a genome has Dashboard and Clusters, then Compounds (only when some cluster holds a structure to draw) and GCF Network (only when the report holds gene cluster families); a Starship has Dashboard and Genes; either kind has {stepTitle(GENE_PREDICTION)} when the result records it. For one cluster the menu lists the five steps, Starship Machinery (a genome&apos;s cluster) and MIBiG &amp; FunBGCs Synteny. What does not fit the row is in a <Code>More</Code> button, and the view you are on is never in it.
            </li>
            <li>
              <Lead>A view the sample does not have.</Lead> It is not in the menu, and an address that names one opens the dashboard with one line that says why. A page shows data: a tool that failed gets one short line with the reason its step recorded, what was not requested or did not run is not described, and a chart, column or tile that nothing fills is not drawn.
            </li>
            <li>
              <Lead>Addresses of earlier versions.</Lead> The old pages (the BGC Explorer, one page for each step, the Discovery page, a cluster&apos;s tabs) are views now. An old address is replaced by the place it means for the kind of sample: <Code>#/bgcs</Code> and <Code>#/bgc-annotate</Code> open a genome&apos;s Clusters, <Code>#/chemical-structure</Code> and <Code>#/discovery</Code> its Compounds, and <Code>#/bgcs/&lt;id&gt;?tab=structure</Code> that cluster&apos;s Chemical Structure view.
            </li>
            <li>
              <Lead>Pages with no sample.</Lead> Home, Progress, About, How to Use and Features and Rules have the bar alone, and one link back to the results this browser tab had open.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'dashboards',
      title: '5. The dashboards: a chart with a summary',
      icon: LayoutDashboard,
      content: (
        <div className={SECTION_TEXT}>
          <p>
            A sample opens on its dashboard: a page of charts in numbered sections, one for each stage of the analysis, with each section&apos;s headline figures on its heading line. A row of numbered chips under the head jumps to a section and leaves the address as it is. A dashboard summarizes and does not list: the clusters, genes and compounds behind a chart are one link away, in the view that lists them (a class opens Clusters with that class chosen, a cluster&apos;s column opens that cluster, a flag on the map of a Starship opens that gene in Genes). A panel is drawn only when the result has records for it, so a result written before a block existed draws without it, and a number that was not recorded is never drawn as a zero.
          </p>
          <ul className={LIST}>
            <li>
              <Lead>The head.</Lead> A genome: its organism and strain, taxon and lineage, and the day of the run. A Starship: the element&apos;s id, the family, navis and haplotype Starbase records where it has them, its host and its taxon. Both have a <Code>Files</Code> menu, the files of the final output as downloads, and one line for each step that ended degraded or failed, with the tools that lack a result.
            </li>
            <li>
              <Lead>A genome&apos;s sections, 2 to 7.</Lead> Gene Annotation (roles, evidence levels, protein classes, localization, transmembrane helices and secretion, product names, review flags, the GO terms over-represented in the clusters of each class, how far each annotator reached), BGC Prediction (clusters by class, which detectors agree, size, evidence tier, the candidate captains, and the gene map of every cluster up to 40 clusters), BGC Annotation (the roles of every cluster, the curated match, the enzyme and regulator families, the virulence axis), Chemical Structures, Chemical Classification, and Bioactivities, Pharmacokinetics and ADMET. Gene Prediction did not run on a genome and has no section.
            </li>
            <li>
              <Lead>A Starship&apos;s sections.</Lead> The map of the element, then {stepTitle(GENE_PREDICTION)} (the models each predictor proposed and the genes kept, how the kept models are supported, the Starship machinery by family and state), Gene Annotation and BGC Prediction (what each detector called, as spans on the element). When a detector called a cluster on it, sections 4 to 7 follow for that cluster; with none, one line says so and the gene families it holds stand in Gene Annotation.
            </li>
            <li>
              <Lead>Reading a chart.</Lead> Each chart carries its numbers as text and a category is never told by colour alone. A compound has one mark, a colour and a shape, in every chart of its page. A strip of measured values (Deep-PK) scales to most of the compounds: a value far from the others stands past a dashed break with its number in its title, and a strip over a thousandfold range says it is logarithmic. The virulence panel charts only the genes the run grades as supported, and the self-resistance summary exists only while its release gate is open.
            </li>
            <li>
              <Lead>What a match means.</Lead> A match to a curated reference (MIBiG 5.0rc1, a pre-release, or FunBGCs) is similarity by the rule that lets a hit name a BGC, never an identification, and the absence of a match is not evidence of novelty.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'pages',
      title: '6. The other views of a sample',
      icon: Table2,
      content: (
        <div className={SECTION_TEXT}>
          <ul className={LIST}>
            <li>
              <Lead>Clusters (a genome).</Lead> Every cluster in one table, fifty rows a page, in three sets of columns chosen by a switch: Overview (coordinates, tier, the curated reference match and the BGC Annotate summary), Annotation (the genes of each cluster per role and evidence level, the integrity-check and unknown-role shares, the regulator and transporter families, the annotators that failed) and Chemistry (the structure, the classes of each compound and its properties, the top predicted bioactivity). The cluster&apos;s id opens it. Search by BGC id, consensus class, scaffold, a gene&apos;s locus tag, name or product, or GCF family ID. A gene is found by what the input file names it and by the product BGC Annotate gives it (the input&apos;s own, or the name FunSuite predicts): FunSuite reads no functional annotation (Pfam, CAZyme, GO ...) from the input file. Filter by scaffold, class, evidence tier, the curated match&apos;s label and source, the basis of the structure, the structure route (each with its number of clusters) and the least MIBiG score. The annotated TSV, GFF3 and GenBank files follow the Annotation set.
            </li>
            <li>
              <Lead>The BGC Annotate column.</Lead> The Overview set of Clusters shows each cluster&apos;s genes by role (the coloured chips, with a count) and the share of genes of unknown role; a table in which no cluster has anything to show has no such column. The dashboards&apos; BGC Annotation section charts the same roles for the whole sample.
            </li>
            <li>
              <Lead>Compounds (a genome).</Lead> A tile for each structure of record: the drawing, the name, formula and mass, the cluster it comes from, the classes each classifier gave, the properties a tool computed and the structure route, with a chemical-space plot and, where a predictor scored the compounds, a radar against the approved drugs. A curated compound and a predicted core scaffold are told apart, and a value no record holds is no line. Filter by class, the basis of the structure, the route and the curated match.
            </li>
            <li>
              <Lead>Genes (a Starship).</Lead> Every gene Gene Prediction kept in one table, a hundred a page, whether a detector put it in a cluster or not: the gene with its coordinates and strand and a mark where Gene Prediction flagged its model as weak, its product, role and evidence level, protein class and integrity, localization and secretion, the cluster and detectors, CoreFinder&apos;s label and the Starship machinery on the gene. Its locus tag opens the evidence behind it. A column nothing fills is not drawn.
            </li>
            <li>
              <Lead>GCF Network.</Lead> A graph of the families BiG-SCAPE found, in orbit or grid layout, with a details drawer for a node. One genome reports no families: its clusters carry their MIBiG reference family in the Clusters view instead, and families of clusters need two or more genomes.
            </li>
            <li>
              <Lead>{stepTitle(GENE_PREDICTION)}.</Lead> Only for a result that records it: the tools of the strategy, the candidate models the gate rejected, the Starship components with their state (intact, truncated, disrupted or remnant), the host-genome models and the curation of the predictions.
            </li>
          </ul>
          <p>
            To annotate a sample from the command line, run <Code>{BGC_ANNOTATE_COMMAND}</Code> and open it again.
          </p>
        </div>
      ),
    },
    {
      id: 'bgc',
      title: '7. One cluster: its heading, the gene strip and seven views',
      icon: Dna,
      content: (
        <div className={SECTION_TEXT}>
          <p>
            Open a cluster from its id in Clusters, from a mark, column or tile on a dashboard or in Compounds, or from the cluster picker of the bar. Its page opens with the cluster&apos;s heading (its id, class, evidence tier, place and gene count) and a one-row strip of its genes; its seven views are in the view menu above it, each with an address, <Code>#/s/&lt;sample&gt;/&lt;cluster id&gt;/&lt;view&gt;</Code>. Prev and Next keep the view you are on.
          </p>
          <ul className={LIST}>
            <li>
              <Lead>The gene strip.</Lead> Every gene of the cluster on one axis, to scale, coloured by role, with a legend that counts the genes of each role; a dashed outline is a gene of unknown role. Hover a gene for its words, or open the {stepTitle(BGC_ANNOTATE)} view for the table of genes. <Code>Show the full track</Code> opens the three-track figure below it, and <Code>Show the one-row strip</Code> brings the strip back. What you choose in a view (the full track, the colour of its genes, the chemistry shown, the reference of the synteny figure, the gene whose evidence is open) is in the address: copy it to open the same thing elsewhere. A switch and a page are entries of the browser&apos;s history, so Back and Forward step through them; what you type, and the filters you pick from a list, replace the entry.
            </li>
            <li>
              <Lead>The full track.</Lead> Zoom with the buttons (<Code>+</Code> / <Code>-</Code>), the mini-map or by dragging. Gene arrows show strand and are coloured by role, taken from {stepTitle(BGC_ANNOTATE)} where it has a summary of the gene and from the BGC Mining tools otherwise; a &ldquo;Colour by&rdquo; switch can show the BGC Mining tools alone. An arrow carries its locus tag only when its body (the arrow without its head) is wide enough to hold it, and a narrower gene has none, selected or not. Hover it or Tab onto it for its popover, select it (click, Enter or Space) to open it in the BGC Annotate view with its evidence, or zoom in until the arrow is wide enough. Track 2 marks the starfish captains on the cluster&apos;s contig (with none within the distance the report records, it says so with the number), and the prediction of each detector is drawn below it.
            </li>
            <li>
              <Lead>{stepLabel(BGC_MINING)}.</Lead> The tool consensus matrix: one row for each tool that predicted the cluster, with its original id, class, coordinates, boundaries, length and its own score captioned as that tool defines it, and how far it agrees with the consensus.
            </li>
            <li>
              <Lead>{stepLabel(BGC_ANNOTATE)}.</Lead> The cluster&apos;s counts and families, the curated-match label (S1 to S4) with the reference it rests on, and a gene table: product and its source, role and level, protein class and integrity, localization and secretion, and a virulence or resistance column when some gene has a statement. The Evidence button of a gene lists the rows its values rest on, with tool, version, database and score. The cluster&apos;s own evidence rows are listed below, 25 at a time.
            </li>
            <li>
              <Lead>{stepLabel(CHEMICAL_STRUCTURE)}.</Lead> The route and, for an Assembled cluster, the structure with its assembly ribbon and domain table (each A domain records the substrate called and the one drawn), the cores with the route of each and the reason recorded, the closest characterised cluster by name and antiSMASH&apos;s own core-structure hint as text, labelled a hint, not a prediction. Where a curated match applies, the curated compounds come first and the prediction sits under &ldquo;Predicted (superseded)&rdquo;. A structure with a wildcard atom (an unassigned module) is shown as a partial fragment and is not scored, classified or sent to any service. {BGC_MAP_TRAINING_CAVEAT}
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">Structure Routes:</strong> Assembled (a collinear NRPS that passes every gate: the only route with a SMILES), Partial (building blocks and core-peptide candidates, no SMILES), Homology analog (iterative and hybrid polyketide synthases and the like: the closest characterised cluster by name), Class only (terpene synthases and the other routes), Needs review (evidence is missing, the tools disagree or a gate failed) and Skipped (a locus with no scaffold-forming core). The glossary below gives each meaning.
            </li>
            <li>
              <Lead>{stepLabel(CHEMICAL_CLASSIFICATION)}.</Lead> The NPClassifier pathway, superclass and class and the ClassyFire ChemOnt classes of each structure, the class of the MIBiG hit (only when the hit may name the BGC) and the FunSuite rule-based class; CHAMOIS classes appear only if you asked for them. Where a curated match applies, each curated compound is classified and a cluster&apos;s class is the set of its compounds&apos; classes. ClassyFire&apos;s answers are not reproducible, and a class matched on the structure without its stereochemistry says so.
            </li>
            <li>
              <Lead>{stepLabel(BIOACTIVITY_PROPERTIES)}.</Lead> The average molecular mass, the ADMET-AI properties (logP, TPSA, donors and acceptors, QED, Lipinski violations) and, if you asked, Deep-PK&apos;s endpoints, a column for each compound. Rotatable bonds and the bioactivity propensity scores are not computed. Curated compounds are profiled the same way and shown beside MIBiG&apos;s curated bioactivities, labelled <em>observed (curated)</em>. The answers of an online service (ClassyFire, Deep-PK) carry the label <em>online service, not reproducible</em>.
            </li>
            <li>
              <Lead>Starship Machinery.</Lead> A genome&apos;s cluster only: the starfish captains of the cluster&apos;s contig in coordinate order, with family, score and span. The nearest captain, within the distance threshold the report records (1,000 bp by default), shows its distance, side and whether it is oriented like the BGC&apos;s first gene, the BGC gene nearest the captain: a filled chip marks the one oriented like it. It is a FunSuite heuristic (distance and orientation), not a Starship call. A Starship&apos;s machinery is on its dashboard and in its Genes view.
            </li>
            <li>
              <Lead>MIBiG &amp; FunBGCs Synteny.</Lead> The gene pairs against one reference at a time: a switch chooses between the MIBiG hit (KnownClusterBlast), the MIBiG entries and the FunBGCs entries BGC Annotate matched. The figure draws the query gene at its real coordinates and strand, the percent identity and the reference gene, at the reference&apos;s own positions when the report records them and as a ladder, not to scale, otherwise. Beside it, the record of the selected reference: its accession and page, the compounds, the organism, the release, the numbers of the match and the collinearity of the gene order; a rule is named by its id (the rules are in the documentation).
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'exports',
      title: '8. Exports and the final output',
      icon: Download,
      content: (
        <div className={SECTION_TEXT}>
          <ul className={LIST}>
            <li>
              <Lead>Figures.</Lead> The <Code>Export</Code> button of a figure saves a vector SVG or a PNG at 300 DPI, on a white sheet in the light palette whatever the theme of the page. The genomic track, the GCF network and the chemical-space plot are drawn for the file at a fixed size, so the file is the same from any window.
            </li>
            <li>
              <Lead>Annotated TSV, GFF3 and GenBank.</Lead> Below the Annotation columns of a genome&apos;s Clusters, and after a Starship&apos;s Genes table, each file BGC Annotate writes with its summaries added is a download: the BGC table, the GFF3, the gene table, one GenBank per cluster, or all of them in one ZIP; a cluster&apos;s {stepTitle(BGC_ANNOTATE)} view offers its own GenBank. They are copies of the consolidation&apos;s files; the files in <Code>consolidated/</Code> stay as BGC Mining wrote them, because Chemical Structure and BGC Annotate read them.
            </li>
            <li>
              <Lead>Final output.</Lead> The dashboard&apos;s <Code>Files</Code> menu lists the files of <Code>h_final_output/</Code>, which <Code>funsuite export results/&lt;sample&gt;</Code> writes at the end of every job: the merged report as JSON, the re-annotated GenBank and a valid GFF3, TSV summaries of the BGCs, the compounds, the genes (every gene of a Gene Prediction sequence, in or out of a cluster), the genome and the Starship, a README and a manifest with the size and sha256 of every file. A cluster&apos;s GenBank is cut on request.
            </li>
            <li>
              <Lead>Whole job.</Lead> <Code>Download .zip</Code> on the Progress page gives the results tree and the logs. Each report records the FunSuite version and commit that wrote it.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'keyboard',
      title: '9. Keyboard and display',
      icon: Keyboard,
      content: (
        <div className={SECTION_TEXT}>
          <ul className={LIST}>
            <li>
              <Lead>Moving about.</Lead> The first Tab stop is a link that skips the header. Tab and Shift+Tab walk the bar and the view menu. A picker opens with Enter or Space, filters as you type, and moves through its links with Down, Up, Home and End. The menu never scrolls sideways: what does not fit is in the <Code>More</Code> button, which Down or Enter opens, Down and Up move through, and Escape closes and gives the focus back. A dialog or drawer closes with Escape and gives the focus back.
            </li>
            <li>
              <Lead>The dashboards.</Lead> A section chip scrolls to its section and moves the focus to the section&apos;s heading; the <Code>Files</Code> menu is a button that Down opens and Escape closes.
            </li>
            <li>
              <Lead>The full track.</Lead> Click it or Tab into it first: while the focus is in the track, <Code>+</Code> / <Code>-</Code> zoom, <Code>0</Code> resets the view, and the left / right arrows open the previous / next BGC (on a gene they move along the cluster instead). With the focus anywhere else these keys do nothing.
            </li>
            <li>
              <Lead>The GCF network.</Lead> Tab to a node, move between nodes with the arrow keys, Home and End, open its details with Enter or Space and close them with Escape.
            </li>
            <li>
              <Lead>Light and dark.</Lead> The sun / moon button in the header switches the theme; every page keeps its text at 4.5:1 contrast in both, and fits a 320 px window.
            </li>
          </ul>
          <p>
            Run the annotation on a sample from the command line with <Code>{BGC_ANNOTATE_COMMAND}</Code>; every step has a <Code>funsuite &lt;step&gt;</Code> command and <Code>--help</Code>.
          </p>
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
      term: 'Evidence Levels',
      badge: 'E1 to E5',
      badgeClass: 'bg-cyan-100 text-cyan-800 border-cyan-300 dark:bg-cyan-950 dark:text-cyan-300 dark:border-cyan-800',
      description: 'The strongest evidence behind a gene\'s annotation after every cap. A class, a reference or a core call gives a role only from E3 or stronger; weaker evidence is support, and a gene with no such vote takes a fallback role from a named fact (a transcription-factor name, a protein-kinase GO term, enzyme evidence, a known function that is no enzyme\'s). Only reconciliation assigns a level, and virulence and resistance rows, localization and EC predictions never change one. The roles virulence and resistance / immunity come from their own track and inform no level: such a gene keeps the level its other evidence reaches and can stand at E5, which then reads \'Level not informed: the role comes from the virulence track\' (or the self-resistance track).',
      levels: true,
    },
    {
      term: 'Curated Match',
      badge: 'S1 to S4',
      badgeClass: 'bg-amber-100 text-amber-800 border-amber-300 dark:bg-amber-950 dark:text-amber-300 dark:border-amber-800',
      description: 'How a BGC matches a curated reference record (MIBiG 5.0rc1, a pre-release, and FunBGCs, joined where they describe one locus). It is a claim about similarity, never an identification and never a novelty claim; a cluster that was not searched has no label.',
      curated: true,
    },
    {
      term: 'Structure of Record',
      badge: 'After the curated join',
      badgeClass: 'bg-purple-100 text-purple-800 border-purple-300 dark:bg-purple-950 dark:text-purple-300 dark:border-purple-800',
      description: 'The structure a cluster is reported with: the curated structures for an S1 match, the curated analogue for an S2 match (not claimed identical), else the prediction, with the reason. A prediction a curated structure supersedes is kept as a benchmark and is not sent to ClassyFire or Deep-PK.',
    },
    {
      term: 'Host Context',
      badge: 'Declared, never inferred',
      badgeClass: 'bg-rose-100 text-rose-800 border-rose-300 dark:bg-rose-950 dark:text-rose-300 dark:border-rose-800',
      description: 'Where the host of the sequence\'s organism lives. Virulence evidence is on two tracks, plant and animal, and a tool aimed at one track runs only under a host that fits. A virulence statement gives a gene the role virulence only when it is supported, and a resistance statement gives resistance / immunity only from a documented target family; neither changes a class, EC number or level.',
      hosts: true,
    },
    {
      term: 'Starship Mobile Element',
      badge: 'Position only',
      badgeClass: 'bg-slate-100 text-slate-700 border-slate-300 dark:bg-slate-950 dark:text-slate-300 dark:border-slate-700',
      description: 'Giant fungal mobile element (typically 20 kb to over 500 kb) led by a captain tyrosine recombinase, which can carry cargo genes such as BGCs. starfish delimits one by finding the same site empty in another genome; FunSuite analyses one genome, so on a genome it reports no element, boundary or cargo. On a Starship sequence from Gene Prediction the sequence is the element, and each gene and BGC reports its place in it: a position, and nothing about how it got there.',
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
    {
      term: 'Not Assessed',
      badge: 'null, with a reason',
      badgeClass: 'bg-slate-100 text-slate-700 border-slate-300 dark:bg-slate-950 dark:text-slate-300 dark:border-slate-700',
      description: 'A value that could not be computed is recorded as not assessed, not recorded or not applicable, with the reason; it is never shown as 0 or as none found. A tool that did not run is told apart from a tool that ran and found nothing.',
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
          How to run a job, open results you already have, follow a job, find your way by the address, the bar and the view menu, read the dashboards and the other views of a sample and the seven views of a cluster, export what you find and move about with the keyboard. What each tool does is on the About FunSuite-BGC-NP page; every rule it follows, by its id, is on the <a {...pageLinkProps(RULES_ROUTE)} className={RULE_LINK_CLASS}>Features and Rules</a> page.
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
          {GLOSSARY_ITEMS.map((item, idx) => {
            const wide = item.routes || item.tiers || item.levels || item.curated || item.hosts;
            const testId = item.routes
              ? 'help-structure-routes'
              : item.tiers
                ? 'help-evidence-tiers'
                : item.levels
                  ? 'help-evidence-levels'
                  : item.curated
                    ? 'help-curated-labels'
                    : item.hosts
                      ? 'help-host-context'
                      : undefined;
            return (
              <div
                key={idx}
                className={`p-5 rounded-2xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 space-y-2.5 shadow-sm flex flex-col justify-between ${
                  wide ? 'md:col-span-2 lg:col-span-3' : ''
                }`}
                data-testid={testId}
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
                  {item.levels && (
                    <dl className="mt-3 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                      {EVIDENCE_LEVELS.map((level) => (
                        <div key={level} className="space-y-1">
                          <dt className="text-xs font-mono font-semibold text-slate-900 dark:text-slate-100">{level}</dt>
                          <dd className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">{LEVEL_NAMES[level]}</dd>
                        </div>
                      ))}
                    </dl>
                  )}
                  {item.curated && (
                    <dl className="mt-3 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
                      {(Object.keys(CURATED_LABEL_WORDS) as Array<keyof typeof CURATED_LABEL_WORDS>).map((label) => (
                        <div key={label} className="space-y-1">
                          <dt className="text-xs font-mono font-semibold text-slate-900 dark:text-slate-100">
                            {label} &middot; {CURATED_LABEL_WORDS[label].word}
                          </dt>
                          <dd className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                            {CURATED_LABEL_WORDS[label].claim.charAt(0).toUpperCase()}
                            {CURATED_LABEL_WORDS[label].claim.slice(1)}.
                          </dd>
                        </div>
                      ))}
                    </dl>
                  )}
                  {item.hosts && (
                    <dl className="mt-3 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
                      {HOST_CONTEXTS.map((value) => (
                        <div key={value} className="space-y-1">
                          <dt className="text-xs font-mono font-semibold text-slate-900 dark:text-slate-100">{value}</dt>
                          <dd className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">{HOST_CONTEXT_WORDS[value]}</dd>
                        </div>
                      ))}
                    </dl>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
