// T668 (board decisions 77 and 78): the launcher says which licensed tools the installation uses. `funsuite setup` asks the user which of SignalP 6, DeepLoc
// 2.1 and Phobius to use and records the answer; `GET /api/health` reports it (`licensed_tools`), and `utils/licensedTools.ts` is the one reader. The rows below are
// the shape the server writes (`licensed_tools.installation_summary`, tests/test_licensed_choice.py checks the Python side); nothing is computed in the browser.
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { LICENSED_TOOLS_SENTENCE, NO_CHOICE_RECORDED, licensedToolsInUse } from '../utils/licensedTools.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webSrc = path.resolve(here, '..');
const read = (rel) => fs.readFileSync(path.join(webSrc, rel), 'utf-8');

const row = (tool, label, used, choice, installed = used) => ({
  tool,
  label,
  licensor: 'a licensor',
  used,
  choice,
  installed,
  decided_at: choice === 'chosen' || choice === 'declined' ? '2026-11-04T12:00:00Z' : null,
});

describe('the licensed tools the installation uses (T668)', () => {
  it('names the tools the user chose and says nothing of the others', () => {
    const view = licensedToolsInUse([
      row('signalp6', 'SignalP 6.0 (fast)', true, 'chosen'),
      row('deeploc2', 'DeepLoc 2.1', false, 'declined'),
      row('phobius', 'Phobius 1.01', true, 'chosen'),
    ]);
    assert.deepStrictEqual(view.labels, ['SignalP 6.0 (fast)', 'Phobius 1.01']);
    assert.strictEqual(view.sentence, `${LICENSED_TOOLS_SENTENCE} SignalP 6.0 (fast), Phobius 1.01.`);
    assert.doesNotMatch(view.sentence, /DeepLoc/);
  });

  it('draws nothing when no tool is used, the server reports none, or a row is not one', () => {
    assert.strictEqual(licensedToolsInUse(null), null);
    assert.strictEqual(licensedToolsInUse(undefined), null);
    assert.strictEqual(licensedToolsInUse([]), null);
    assert.strictEqual(licensedToolsInUse([row('phobius', 'Phobius 1.01', false, 'undecided')]), null);
    assert.strictEqual(licensedToolsInUse([{ tool: 'x', used: true }, null, { tool: 'y', used: 'yes', label: 'Y' }]), null);
  });

  it('says so for an installation made before the choice existed: the installed copy counts as chosen', () => {
    const view = licensedToolsInUse([row('signalp6', 'SignalP 6.0 (fast)', true, 'installed_copy'), row('deeploc2', 'DeepLoc 2.1', true, 'explicit_dir')]);
    assert.deepStrictEqual(view.labels, [`SignalP 6.0 (fast) (${NO_CHOICE_RECORDED})`, `DeepLoc 2.1 (${NO_CHOICE_RECORDED})`]);
  });

  it('is wired as the single reader: api.ts asks GET /api/health, the launcher shows the sentence in a text-caption paragraph with both themes', () => {
    const api = read('services/api.ts');
    const body = api.slice(api.indexOf('export async function fetchServerLicensedTools'));
    assert.match(body.slice(0, body.indexOf('\n}\n')), /\/api\/health[\s\S]*Array\.isArray\(data\.licensed_tools\)[\s\S]*return null/);
    const home = read('pages/HomePage.tsx');
    assert.match(home, /fetchServerLicensedTools\(\)/);
    assert.match(home, /licensedToolsInUse\(licensedTools\)/);
    const paragraph = home.slice(home.indexOf('{licensedInUse && ('), home.indexOf('</section>', home.indexOf('{licensedInUse && (')));
    assert.match(paragraph, /id="licensed-tools-status"/);
    assert.match(paragraph, /text-caption[^"]*text-slate-700 dark:text-slate-300/);
    assert.match(paragraph, /\{licensedInUse\.sentence\}/, 'the words come from the helper, not from the page');
    for (const file of ['pages/HomePage.tsx', 'components/common/ToolStateNote.tsx']) {
      assert.doesNotMatch(read(file), /\.licensed_tools\b/, `${file} must not read the health payload itself`);
    }
  });
});
