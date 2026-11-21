// T827 (the user's request of 2026-11-21: "ensure the dashboards and all pages are showing all the changes and new data properly"): what the pages say of the new annotation data, RENDERED from real records
// (Vite's own `ssrLoadModule` and `react-dom/server`, as `virulenceRender.test.mjs` does). The real records are
//   - `newData.records.json`: the served datasets of a replay of the current code on the kept *Fusarium avenaceum* genome (three of its clusters, whole, with 12 genes of the role virulence at E1 to E3) and on a
//     Starship no detector called a cluster on (`tests/fixtures/web/new_data/make_records.py`), and
//   - `genomeDashboard.records.json.gz`: the whole served dataset of the same genome written before the new roles (81 clusters, 1,685 annotated genes), for the figures that need many genes.
// A case no real gene has (the role `virulence` or `resistance_immunity` at E5, a Starship's `no clusters` notice from a genome's report) is DERIVED from a real record by editing the field the case is about
// and says so. What it pins, per item of the card: 3 the words of E5 beside the two roles that a track gives; 5 the virulence section of a gene whose supported association gave it the role; 6 the names of
// the families in the card, the Annotation set and the drawer; 7 one swatch for each row of the role donut; 8 no empty "Reaction class and EC numbers" term; 10 the caption of the genes table, the notice
// of a Starship and the integrity cell that does not wrap its percentage.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import * as record from '../utils/annotationRecord.ts';
import { captainWords } from '../utils/captainOrientation.ts';
import { familyName } from '../utils/familyNames.ts';
import { genesTableCaption } from '../utils/starshipGenes.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const clone = (value) => JSON.parse(JSON.stringify(value));
const FUSARIUM = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(here, 'genomeDashboard.records.json.gz'))).toString('utf-8')).records.fusarium;
const NEW = JSON.parse(fs.readFileSync(path.join(here, 'newData.records.json'), 'utf-8')).samples;
const CURRENT = NEW.fusarium;

const allGenes = (report) => report.bgcs.flatMap((bgc) => bgc.genes.filter((gene) => gene.annotation).map((gene) => ({ bgc, gene })));
const bgcWith = (report, predicate) => report.bgcs.find((bgc) => bgc.genes.some((gene) => gene.annotation && predicate(gene.annotation, bgc)));

describe('The pages say the new annotation data in their own words (T827)', () => {
  let vite;
  let load;
  const render = async (file, name, props, context) => {
    const mod = await load(file);
    globalThis.__bgcTestContext = context;
    return renderToStaticMarkup(React.createElement(mod[name], props));
  };
  before(async () => {
    const stub = {
      name: 'bgc-context-stub',
      enforce: 'pre',
      resolveId(source) {
        if (/\/context\/BgcDataContext$/.test(source)) return '\0bgc-context-stub';
        return null;
      },
      load(id) {
        if (id !== '\0bgc-context-stub') return null;
        return `export const useBgcData = () => globalThis.__bgcTestContext;
export const EMPTY_REPORT = {};
export const BgcDataProvider = ({ children }) => children;`;
      },
    };
    vite = await createServer({
      root: webRoot,
      configFile: false,
      plugins: [stub],
      appType: 'custom',
      logLevel: 'silent',
      server: { middlewareMode: true, hmr: false, watch: null },
      optimizeDeps: { noDiscovery: true },
      esbuild: { jsx: 'automatic' },
      css: { postcss: { plugins: [] } },
    });
    load = (file) => vite.ssrLoadModule(`/src/${file}`);
  });
  after(async () => {
    await vite?.close();
  });

  const text = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ').replace(/ ([:.,;)])/g, '$1').replace(/\( /g, '(');
  const drawer = (report, bgc, rawGene, patch) => {
    const copy = clone(rawGene);
    if (patch) patch(copy.annotation);
    const scope = { ...bgc, genes: bgc.genes.map((g) => (g.locus_tag === copy.locus_tag ? copy : g)) };
    const view = record.geneAnnotation(copy, scope);
    assert.strictEqual(view.state, 'annotated');
    return render('components/annotation/AnnotationEvidenceDrawer.tsx', 'AnnotationEvidenceDrawer', {
      gene: view.gene, symbol: null, references: [], place: '1–30 (+, 30 bp)', productView: record.geneProduct(copy), evidence: record.GENE_EVIDENCE_NOT_SERVED_VIEW,
      states: record.bgcAnnotateStates(report.metadata, true), secretion: record.secretionRecord(report.metadata), metadata: report.metadata, onRetryEvidence: () => {}, id: 'drawer',
    }, null);
  };

  // ---------------------------------------------------------------- item 3: E5 beside a role a track gives
  describe('item 3: the level of a gene whose role a track gave', () => {
    const sample = bgcWith(CURRENT, (a) => a.role === 'unknown' && a.level === 'E5');
    const rawOf = (bgc, predicate) => bgc.genes.find((g) => g.annotation && predicate(g.annotation));

    it('says "Level not informed: the role comes from the virulence track" for E5 beside the role virulence, and "... the self-resistance track" beside resistance / immunity (DERIVED: no real gene has either at E5)', async () => {
      assert.ok(sample, 'the fixture has an E5 gene of unknown role');
      const raw = rawOf(sample, (a) => a.role === 'unknown' && a.level === 'E5');
      for (const [role, words] of [['virulence', 'Level not informed: the role comes from the virulence track'], ['resistance_immunity', 'Level not informed: the role comes from the self-resistance track']]) {
        const html = await drawer(CURRENT, sample, raw, (a) => { a.role = role; });
        const t = text(html);
        assert.ok(t.includes(`E5 ${words}`) || t.includes(`E5: ${words}`), `${role}: the drawer's level line is "${words}"`);
        assert.match(html, new RegExp(`title="E5: ${words}"`), `${role}: the chip's tooltip`);
        assert.doesNotMatch(t, /Nothing informative/, `${role}: E5's own name is not said`);
      }
    });

    it('keeps E5\'s own name for every other role, and the level\'s own name for the two roles at any other level', async () => {
      const raw = rawOf(sample, (a) => a.role === 'unknown' && a.level === 'E5');
      assert.match(text(await drawer(CURRENT, sample, raw)), /E5 Nothing informative/);
      for (const role of ['other_cellular', 'signaling', 'unknown_conserved']) {
        assert.match(text(await drawer(CURRENT, sample, raw, (a) => { a.role = role; })), /E5 Nothing informative/, role);
      }
      const virulent = bgcWith(CURRENT, (a) => a.role === 'virulence');
      assert.ok(virulent, 'the fixture holds a real gene of the role virulence');
      const rawVirulent = rawOf(virulent, (a) => a.role === 'virulence');
      assert.ok(['E1', 'E2', 'E3', 'E4'].includes(rawVirulent.annotation.level), 'the real virulence genes are E1 to E4');
      const t = text(await drawer(CURRENT, virulent, rawVirulent));
      assert.doesNotMatch(t, /Level not informed/, 'a virulence gene with a level of its own keeps the level\'s name');
    });

    it('is the helper\'s rule: levelNameFor and the two words, with an unknown level giving none', () => {
      assert.strictEqual(record.levelNameFor('E5', 'virulence'), 'Level not informed: the role comes from the virulence track');
      assert.strictEqual(record.levelNameFor('E5', 'resistance_immunity'), 'Level not informed: the role comes from the self-resistance track');
      assert.strictEqual(record.levelNameFor('E4', 'virulence'), record.LEVEL_NAMES.E4);
      assert.strictEqual(record.levelNameFor('E5', 'unknown'), record.LEVEL_NAMES.E5);
      assert.strictEqual(record.levelNameFor('E5', null), record.LEVEL_NAMES.E5);
      assert.strictEqual(record.levelNameFor('E9', 'virulence'), null);
      assert.deepStrictEqual(Object.keys(record.ROLE_WITHOUT_A_LEVEL_WORDS), ['virulence', 'resistance_immunity']);
      // the producer's list (models.py ROLES_WITHOUT_A_LEVEL) is the same two roles
      const models = fs.readFileSync(path.join(webRoot, '..', 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
      const listed = /ROLES_WITHOUT_A_LEVEL: tuple\[str, \.\.\.\] = \(([^)]*)\)/.exec(models)[1].split(',').map((x) => x.trim().replace(/"/g, '')).filter(Boolean);
      assert.deepStrictEqual(listed, Object.keys(record.ROLE_WITHOUT_A_LEVEL_WORDS));
    });

    it('is said in the About and How to Use pages in one sentence each', () => {
      const about = fs.readFileSync(path.join(webRoot, 'src', 'pages', 'AboutPage.tsx'), 'utf-8');
      const help = fs.readFileSync(path.join(webRoot, 'src', 'pages', 'HelpPage.tsx'), 'utf-8');
      assert.match(about, /Level not informed: the role comes from the virulence track/);
      assert.match(help, /Level not informed: the role comes from the virulence track/);
    });
  });

  // ---------------------------------------------------------------- item 5: virulence and resistance do give a role now
  describe('item 5: what the pages say of the roles the virulence and resistance tracks give', () => {
    const found = (() => {
      for (const bgc of CURRENT.bgcs) {
        const gene = bgc.genes.find((g) => g.annotation?.role === 'virulence' && g.annotation?.virulence?.association === 'supported');
        if (gene) return { bgc, gene };
      }
      return null;
    })();

    it('opens the virulence section of a gene whose supported association gave it the role with the role, and keeps the old words for a gene of another role or another association', async () => {
      assert.ok(found, 'the replay holds a gene of the role virulence with a supported association (12 on the Fusarium genome)');
      const { bgc, gene } = found;
      const asVirulence = text(await drawer(CURRENT, bgc, gene));
      assert.match(asVirulence, /This gene has the role virulence because its association is supported \(P19\)\. It sets no protein class, reaction class, EC number or evidence level\./, 'the real gene');
      assert.doesNotMatch(asVirulence, /Recorded beside the role: it sets no role/);
      // DERIVED: the same gene with another role (P19 never replaces a transport or regulation role) and with a candidate association
      const asTransport = text(await drawer(CURRENT, bgc, gene, (a) => { a.role = 'transport'; }));
      assert.match(asTransport, /Recorded beside the role: it sets no role, protein class, reaction class, EC number or evidence level of this gene\./, 'a supported gene that kept another role');
      const asCandidate = text(await drawer(CURRENT, bgc, gene, (a) => { a.virulence.association = 'candidate'; }));
      assert.match(asCandidate, /Recorded beside the role/, 'a candidate never gave the role: the old words');
    });

    it('is the helper\'s rule, and the policy titles and the About text say what the rules do now', () => {
      assert.strictEqual(record.virulenceRoleWords('supported', 'virulence'), record.VIRULENCE_GIVES_ROLE_WORDS);
      for (const [association, role] of [['supported', 'transport'], ['candidate', 'virulence'], [null, 'virulence'], ['supported', null]]) assert.strictEqual(record.virulenceRoleWords(association, role), record.VIRULENCE_BESIDE_ROLE_WORDS, `${association} ${role}`);
      assert.match(record.POLICY_TITLES.P19, /the role virulence when it is supported/);
      assert.match(record.POLICY_TITLES.P20, /regulation, signaling, other enzymatic or other cellular/);
      const about = fs.readFileSync(path.join(webRoot, 'src', 'pages', 'AboutPage.tsx'), 'utf-8');
      assert.doesNotMatch(about, /They never set a role|never a role: the gene keeps its role|Comes only from a confirmed E1 reference|Recorded beside the role and sets no role|Recorded beside the role: it sets no role|A prediction never sets a role\.\s*',\s*status: 'heuristic'/);
      assert.match(about, /A supported statement gives the gene the role virulence/);
      assert.match(about, /resistance \/ immunity \(P6\)/);
    });
  });

  // ---------------------------------------------------------------- item 6: families by name
  describe('item 6: a family is named where the run records its name', () => {
    const names = (report, kind) => new Map(report.metadata.reconciliation.family_names.families.filter((f) => f.kind === kind).map((f) => [f.id, f]));
    const tfNames = names(CURRENT, 'tf_family');
    const tcNames = names(CURRENT, 'tc_family');
    const bgcOfFamilies = CURRENT.bgcs.find((b) => (b.annotation?.tf_families ?? []).length > 0 && (b.annotation?.tc_families ?? []).length > 0);

    it('names the transcription-factor and TCDB families of the cluster\'s card, each id followed by the name the record holds, an id with no entry by itself', async () => {
      assert.ok(bgcOfFamilies, 'a real cluster lists both kinds');
      const summary = record.bgcAnnotation(bgcOfFamilies);
      assert.strictEqual(summary.state, 'annotated');
      const html = await render('components/annotation/BgcAnnotationCard.tsx', 'BgcAnnotationCard', { summary: summary.summary, resistanceSurfaced: false, metadata: CURRENT.metadata }, null);
      const t = text(html);
      for (const id of bgcOfFamilies.annotation.tf_families) assert.ok(t.includes(`${id} ${tfNames.get(id).name}`), `the card names ${id}`);
      for (const id of bgcOfFamilies.annotation.tc_families) assert.ok(t.includes(`${id} ${tcNames.get(id).name}`), `the card names ${id}`);
      // an id the record has no entry for is shown alone (nothing is made up), with no dash or empty name beside it
      const unnamed = await render('components/annotation/FamilyNames.tsx', 'FamilyChips', { values: ['IPR999999'], metadata: CURRENT.metadata, kind: 'tf_family' }, null);
      assert.strictEqual(text(unnamed), 'IPR999999');
      assert.deepStrictEqual(emptyComponents(html), []);
    });

    it('names the families of the Annotation set\'s cells the same way, and names a family the package\'s list marks deleted with its note', async () => {
      const states = record.bgcAnnotateStates(CURRENT.metadata, true);
      const summary = record.bgcAnnotation(bgcOfFamilies).summary;
      const cell = await render('components/annotation/BgcAnnotationCard.tsx', 'FamilyList', { view: summary.tfFamilies, what: 'a transcription-factor family', states, metadata: CURRENT.metadata, kind: 'tf_family' }, null);
      for (const id of bgcOfFamilies.annotation.tf_families) assert.ok(text(cell).includes(`${id} ${tfNames.get(id).name}`), id);
      // DERIVED: a regulator family whose entry is marked deleted says so (the record the pipeline wrote has none)
      const edited = clone(CURRENT.metadata);
      const entry = edited.reconciliation.family_names.families.find((f) => f.kind === 'tf_family');
      entry.status = 'deleted';
      const noted = await render('components/annotation/FamilyNames.tsx', 'FamilyChips', { values: [entry.id], metadata: edited, kind: 'tf_family' }, null);
      assert.match(text(noted), new RegExp(`^${entry.id} .+ \\(deleted from InterPro\\)$`));
    });

    it('names the subclass of a gene in the drawer (a regulator\'s family, a transporter\'s TCDB family) and no longer prints the raw class id under the class words', async () => {
      const found = [];
      for (const { bgc, gene } of allGenes(CURRENT)) {
        const a = gene.annotation;
        if (a.subclass && ['transcription_factor', 'mfs_transporter'].includes(a.protein_class) && !found.some((f) => f.cls === a.protein_class)) found.push({ bgc, gene, cls: a.protein_class });
      }
      assert.strictEqual(found.length, 2, 'the fixture has a transcription factor and an MFS transporter with a subclass');
      for (const { bgc, gene } of found) {
        const html = await drawer(CURRENT, bgc, gene);
        const subclass = gene.annotation.subclass;
        const view = familyName(CURRENT.metadata, subclass);
        const t = text(html);
        assert.ok(view.name !== null || view.parent?.name, `the record names ${subclass}`);
        assert.ok(t.includes(`Subclass ${subclass} ${view.name ?? `in ${view.parent.id} ${view.parent.name}`}`), `the drawer names the subclass ${subclass}: ${t.slice(t.indexOf('Protein class'), t.indexOf('Protein class') + 160)}`);
        assert.doesNotMatch(t, new RegExp(`${gene.annotation.protein_class}\\b`), 'the raw class id is not printed under the class words');
        assert.doesNotMatch(t, /subclass IPR|· subclass/);
      }
    });

    it('is a gene with no subclass: no "Subclass" line at all', async () => {
      const plain = allGenes(CURRENT).find(({ gene }) => gene.annotation.protein_class && !gene.annotation.subclass);
      assert.ok(plain);
      assert.doesNotMatch(text(await drawer(CURRENT, plain.bgc, plain.gene)), /Subclass/);
    });
  });

  // ---------------------------------------------------------------- item 7: one swatch per row
  describe('item 7: the role donut\'s legend has one swatch for each row', () => {
    it('draws the chart\'s key and no second swatch beside the words, "Unknown" included', async () => {
      const genes = (await load('utils/dashboardGenes.ts')).readGenomeGenes(FUSARIUM).genes;
      assert.ok(genes.some((g) => g.role === 'unknown'), 'the fixture has genes of unknown role');
      const panel = (await load('components/dashboard/starship/GeneAnnotationSection.tsx')).rolePanel(genes);
      assert.ok(panel, 'the role panel');
      const html = renderToStaticMarkup(panel.body);
      const rows = [...html.matchAll(/<li class="[^"]*">([\s\S]*?)<\/li>/g)].map((m) => m[1]);
      assert.ok(rows.length >= 10, `rows of the legend (${rows.length})`);
      for (const row of rows) {
        assert.strictEqual((row.match(/class="dv-key"/g) ?? []).length, 1, 'the chart\'s key');
        assert.doesNotMatch(row, /border-\[1\.5px\]|border-dashed|<i aria-hidden/, 'no second swatch (the role swatch of the maps)');
      }
      const unknown = rows.find((row) => /Unknown<\/span>|Unknown\b(?!,)/.test(text(row)) && !/conserved/.test(text(row)));
      assert.ok(unknown, 'the Unknown row');
    });
  });

  // ---------------------------------------------------------------- item 8: no empty term
  describe('item 8: the Reaction class and EC numbers term is drawn only when it says something', () => {
    it('is absent for a gene with no reaction class, no EC and no vote, and present for one with an EC vote or a reaction class (real genes)', async () => {
      const empty = allGenes(FUSARIUM).find(({ gene }) => {
        const a = gene.annotation;
        return !a.reaction_class && !a.function_withheld && (a.ec ?? []).length === 0 && (a.ec_votes ?? []).length === 0 && a.ec_rule_version;
      });
      const withEc = allGenes(FUSARIUM).find(({ gene }) => (gene.annotation.ec_votes ?? []).length > 0);
      assert.ok(empty && withEc, 'the fixture has both kinds of gene');
      assert.doesNotMatch(text(await drawer(FUSARIUM, empty.bgc, empty.gene)), /Reaction class and EC numbers/);
      assert.match(text(await drawer(FUSARIUM, withEc.bgc, withEc.gene)), /Reaction class and EC numbers/);
      const reaction = allGenes(FUSARIUM).find(({ gene }) => gene.annotation.reaction_class);
      if (reaction) assert.match(text(await drawer(FUSARIUM, reaction.bgc, reaction.gene)), /Reaction class: /);
    });

    it('counts how many genes the old condition drew an empty term for, so the fix is measured (every gene with the consensus recorded drew it)', () => {
      const genes = allGenes(FUSARIUM).map(({ gene }) => gene.annotation);
      const oldDrawn = genes.filter((a) => a.reaction_class || a.function_withheld || a.ec_rule_version || (a.ec ?? []).length > 0).length;
      const nowDrawn = genes.filter((a) => a.reaction_class || a.function_withheld || (a.ec_rule_version ? (a.ec_votes ?? []).length > 0 : (a.ec ?? []).length > 0)).length;
      assert.strictEqual(oldDrawn, genes.length, 'the old condition was true for every gene of a result that records the consensus');
      assert.ok(nowDrawn < oldDrawn && nowDrawn > 0, `${genes.length - nowDrawn} of ${genes.length} genes no longer draw an empty term`);
    });
  });

  // ---------------------------------------------------------------- item 10: small fixes
  describe('item 10: the small text and layout fixes', () => {
    it('lists in the genes table\'s caption only the columns drawn', () => {
      assert.strictEqual(genesTableCaption(['gene', 'product', 'role']), 'Every gene Gene Prediction kept on the sequence, in coordinate order, with its locus tag, product and role and evidence level');
      const all = genesTableCaption(['gene', 'product', 'role', 'class', 'where', 'virulence', 'resistance', 'cluster', 'corefinder', 'starship']);
      for (const word of ['locus tag', 'product', 'role and evidence level', 'protein class and integrity', 'localization and secretion', 'virulence', 'resistance', 'cluster', 'CoreFinder label', 'Starship machinery']) assert.ok(all.includes(word), word);
      assert.doesNotMatch(genesTableCaption(['gene', 'product', 'role']), /virulence|CoreFinder|Starship machinery|localization/);
      assert.strictEqual(genesTableCaption(['gene']), 'Every gene Gene Prediction kept on the sequence, in coordinate order, with its locus tag');
    });

    it('says "sequence" for a Starship no detector called a cluster on (the real SSB000683.1) and "genome" for a genome with no cluster (DERIVED: a genome\'s report with its clusters removed)', async () => {
      const starshipReport = NEW.starship_without_cluster;
      assert.strictEqual(starshipReport.bgcs.length, 0);
      const genomeReport = { ...clone(CURRENT), bgcs: [] };
      const genome = text(await render('components/common/NoBgcNotice.tsx', 'NoBgcNotice', { nothingTo: 'list' }, { report: genomeReport }));
      const starship = text(await render('components/common/NoBgcNotice.tsx', 'NoBgcNotice', { nothingTo: 'list' }, { report: starshipReport }));
      assert.match(genome, /in this genome, so there is nothing to list/);
      assert.match(starship, /in this sequence, so there is nothing to list/);
      assert.doesNotMatch(starship, /genome/);
    });

    it('keeps "3 of 7 (43 %)" on one line in the Annotation set\'s integrity cell', async () => {
      const html = await render('components/annotation/BgcAnnotationCard.tsx', 'IntegrityWords', { integrity: { state: 'fraction', fraction: 3 / 7, parts: { competent: 3, assessed: 7 } }, states: record.bgcAnnotateStates({}, false) }, null);
      assert.match(html, /<span class="whitespace-nowrap">3 of 7 \(43 %\)<\/span>/);
    });

    it('names integrity_source in the exports\' words and the genes of no BGC in the final output\'s', async () => {
      const exports = fs.readFileSync(path.join(webRoot, 'src', 'utils', 'annotationExports.ts'), 'utf-8');
      assert.match(exports, /fs_integrity_source/);
      assert.match(exports, /\(integrity_source\)/);
      const files = await load('utils/finalOutputFiles.ts');
      assert.match(files.FINAL_ROLE_WORDS.genes.meaning, /genes no BGC lists are rows too/);
    });

    it('says the integrity check\'s PIRSR source as positive only in the About encyclopedia', () => {
      const about = fs.readFileSync(path.join(webRoot, 'src', 'pages', 'AboutPage.tsx'), 'utf-8');
      assert.match(about, /InterProScan’s PIRSR rules, which give a positive verdict only/);
      assert.match(about, /Competent \(PIRSR, positive only\)/);
    });

    it('has no "The 13 roles" comment left in the reader', () => {
      const reader = fs.readFileSync(path.join(webRoot, 'src', 'utils', 'annotationRecord.ts'), 'utf-8');
      assert.doesNotMatch(reader, /The 13 roles/);
      assert.match(reader, /The 20 roles of `annotation_vocab\.yaml`/);
    });
  });
});
