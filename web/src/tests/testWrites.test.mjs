// No test writes into the source tree.
//
// `node --test src/tests/*.test.mjs` runs the test files in parallel processes, and many of them walk `web/src` with `readdirSync` and read what they list. A test that
// puts a file into `web/src` (a mutated copy of a module, say), even for a few milliseconds, can be listed by a walk in another process and be gone when that walk reads it
// (`ENOENT`), or be audited as if it were a file of the application. So a test that writes makes its own temporary directory, `fs.mkdtempSync(path.join(os.tmpdir(), ...))`,
// and writes only there; a mutated module reaches the real modules it imports by their file URLs (`pathToFileURL(...).href`), not by sitting beside them.
//
// The check is static: it reads the sources of the tests, finds every call that changes the disk and follows the destination back through the `const`/`let` declarations of
// its file to the call of `os.tmpdir()` it must start from. It catches a destination that starts from anything else (`src`, `utils`, `webDir`, a path made in another module) and a
// destination whose origin it cannot follow (it fails closed: write the path in the plain form `const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'name-'))`, then `path.join(dir, ...)`).
// It cannot see a write made by a program a test starts, by a function imported from another file, or through a renamed import (`writeFileSync as put`), so a test that starts a
// program or a Vite build is refused outright below.
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));

/** The calls that change the disk, with the positions of the arguments that name the place they change. */
const DESTINATIONS = {
  writeFileSync: [0],
  appendFileSync: [0],
  mkdirSync: [0],
  mkdtempSync: [0],
  rmSync: [0],
  rmdirSync: [0],
  unlinkSync: [0],
  truncateSync: [0],
  createWriteStream: [0],
  copyFileSync: [1],
  cpSync: [1],
  symlinkSync: [1],
  linkSync: [1],
  renameSync: [0, 1],
  writeFile: [0],
  appendFile: [0],
  copyFile: [1],
};
const CALL = new RegExp(`\\b(${Object.keys(DESTINATIONS).join('|')})\\s*\\(`, 'g');
/** Words that start a path without saying where it is. */
const MODULES = new Set(['path', 'fs', 'process', 'String']);

/** The arguments of the call whose opening parenthesis is at `open`: top-level commas split them; quotes and template literals are kept whole. */
function argumentsOf(source, open) {
  const found = [];
  let depth = 0;
  let start = open + 1;
  for (let i = open; i < source.length; i += 1) {
    const c = source[i];
    if (c === "'" || c === '"' || c === '`') {
      for (i += 1; i < source.length && source[i] !== c; i += 1) if (source[i] === '\\') i += 1;
    } else if ('([{'.includes(c)) {
      depth += 1;
    } else if (')]}'.includes(c)) {
      depth -= 1;
      if (depth === 0) {
        found.push(source.slice(start, i));
        return found;
      }
    } else if (c === ',' && depth === 1) {
      found.push(source.slice(start, i));
      start = i + 1;
    }
  }
  return found;
}

/** The word a path expression starts from: `path.join(dir, 'a')` starts from `dir`, `path.join(os.tmpdir(), 'a')` from the system's temporary directory. */
function rootOf(expression) {
  const code = expression
    .replace(/\bos\.tmpdir\(\)/g, 'TMPDIR')
    .replace(/'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"/g, "''")
    .replace(/`((?:[^`\\]|\\.)*)`/g, (_, body) => [...body.matchAll(/\$\{([^}]*)\}/g)].map((m) => m[1]).join(' '));
  for (const match of code.matchAll(/(?<![.\w$])([A-Za-z_$][\w$]*)/g)) if (!MODULES.has(match[1])) return match[1];
  return null;
}

/** Whether the word, read where the file uses it, comes from a temporary directory: its last `const`/`let` before `at` starts, in turn, from one (or is made by a function of the file that makes one). */
function startsFromTemp(word, source, at, depth = 0) {
  if (word === 'TMPDIR') return true;
  if (word === null || depth > 8) return false;
  const maker = new RegExp(`^function ${word}\\b[^]*?^}`, 'm').exec(source);
  if (maker !== null) return /\bmkdtempSync\(\s*path\.join\(\s*os\.tmpdir\(\)/.test(maker[0]);
  const declaration = new RegExp(`\\b(?:const|let|var)\\s+${word.replace(/\$/g, '\\$')}\\s*=\\s*(.*?);\\s*$`, 'gm');
  let initial = null;
  for (const match of source.matchAll(declaration)) if (match.index < at) initial = match;
  return initial !== null && startsFromTemp(rootOf(initial[1]), source, initial.index, depth + 1);
}

/** The writes of a test source that do not start from a temporary directory, as `line N: call(destination)`. */
function writesOutsideTemp(source) {
  const offenders = [];
  for (const call of source.matchAll(CALL)) {
    const args = argumentsOf(source, call.index + call[0].length - 1);
    for (const position of DESTINATIONS[call[1]]) {
      const destination = args[position] ?? '';
      if (!startsFromTemp(rootOf(destination), source, call.index)) {
        const line = source.slice(0, call.index).split('\n').length;
        offenders.push(`line ${line}: ${call[1]}(${destination.trim().slice(0, 80)})`);
      }
    }
  }
  return offenders;
}

describe('No test writes into the source tree', () => {
  const tests = fs.readdirSync(here).filter((name) => /\.mjs$/.test(name));

  it('writes only inside a directory of its own in the system temporary directory', () => {
    assert.ok(tests.length > 60, `the tests are listed (${tests.length})`);
    const offenders = [];
    for (const name of tests) {
      if (name === 'testWrites.test.mjs') continue; // its sources of the shapes to refuse are text, not writes
      for (const offender of writesOutsideTemp(fs.readFileSync(path.join(here, name), 'utf-8'))) offenders.push(`${name} ${offender}`);
    }
    assert.deepStrictEqual(offenders, [], 'a test that writes makes `fs.mkdtempSync(path.join(os.tmpdir(), ...))` and writes there; a mutated module imports the real ones by file URL');
  });

  it('starts no program and no build, which could write anywhere', () => {
    const offenders = tests.filter((name) => {
      if (name === 'testWrites.test.mjs') return false;
      const code = fs.readFileSync(path.join(here, name), 'utf-8');
      return /from 'node:child_process'|from 'child_process'|require\(['"](?:node:)?child_process/.test(code) || /import\s*\{[^}]*\bbuild\b[^}]*\}\s*from 'vite'/.test(code);
    });
    assert.deepStrictEqual(offenders, []);
  });

  it('can fail: it refuses a write that starts from the source tree and accepts one that starts from a temporary directory', () => {
    const TEMP = "const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'x-'));\n";
    const refused = [
      "const src = path.resolve(here, '..');\nfs.writeFileSync(path.join(src, 'utils', 'm.ts'), code);",
      "const utils = path.join(src, 'utils');\nconst file = path.join(utils, `m${n}.ts`);\nfs.writeFileSync(file, code);",
      `${TEMP}fs.copyFileSync(path.join(dir, 'a.ts'), path.join(src, 'utils', 'a.ts'));`,
      `${TEMP}fs.renameSync(path.join(dir, 'a.ts'), path.join(src, 'a.ts'));`,
      "fs.mkdirSync(path.join(webDir, 'dist'), { recursive: true });",
      "fs.rmSync(path.join(src, 'utils', `m${n++}.ts`), { force: true });",
      "fs.writeFileSync(somewhere(), code);",
      "const dir = makeDirectory();\nfs.writeFileSync(path.join(dir, 'a.ts'), code);",
    ];
    for (const source of refused) assert.strictEqual(writesOutsideTemp(source).length, 1, source);
    const accepted = [
      `${TEMP}fs.writeFileSync(path.join(dir, 'm.ts'), code);`,
      `${TEMP}const file = path.join(dir, \`mutant-\${n++}.ts\`);\nfs.writeFileSync(file, source.replace(a, b));`,
      `${TEMP}fs.copyFileSync(path.join(src, 'utils', name), path.join(dir, name));`,
      `${TEMP}const root = path.join(dir, 'src');\nconst file = path.join(root, name);\nfs.mkdirSync(path.dirname(file), { recursive: true });\nfs.writeFileSync(file, text);`,
      `${TEMP}after(() => fs.rmSync(dir, { recursive: true, force: true }));`,
      "const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'x-'));\nfs.writeFileSync(path.join(tmp, `m${n}.ts`), code);",
    ];
    for (const source of accepted) assert.deepStrictEqual(writesOutsideTemp(source), [], source);
  });
});
