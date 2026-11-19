// The scan behind deadExports.test.mjs (T813): which exports of web/src/utils/ does nothing read?
//
// An export is LIVE when
//   - an app file (any .ts / .tsx outside tests/, other than the file that defines it) imports it by name and uses
//     the binding, or reads it through a namespace import, or re-exports it; or
//   - a test that is not a test of that helper (`isOwnTest`) loads its module and names it: a fixture, an oracle
//     or a seam of another helper's battery; or
//   - a live declaration of its own file uses it (a type in the signature of a live function, a constant a live
//     function reads): liveness is followed through the declarations of the file, so a helper that only another
//     dead helper calls is dead too.
// A helper that only its own battery calls pins nothing: it is dead, and the battery goes with it.
//
// The scan reads the sources with the TypeScript compiler (a dependency of the project), never with a
// pattern over the text, so a word in a comment or a string is never a reader, and an import that nothing
// uses is no reader either.

import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const ts = createRequire(import.meta.url)('typescript');

const SOURCE_EXTENSIONS = ['.ts', '.tsx'];

function listFiles(dir, accept) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...listFiles(full, accept));
    else if (accept(full)) out.push(full);
  }
  return out.sort();
}

function parse(file) {
  const text = fs.readFileSync(file, 'utf8');
  const kind = file.endsWith('.tsx')
    ? ts.ScriptKind.TSX
    : file.endsWith('.ts')
      ? ts.ScriptKind.TS
      : ts.ScriptKind.JS;
  return ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true, kind);
}

function hasExportModifier(node) {
  return (ts.getCombinedModifierFlags(node) & ts.ModifierFlags.Export) !== 0;
}

/** The names a module exports: `{ name, kind, node }`, one per exported declaration. */
export function exportsOf(sourceFile) {
  const out = [];
  for (const statement of sourceFile.statements) {
    if (ts.isExportDeclaration(statement)) {
      if (statement.exportClause && ts.isNamedExports(statement.exportClause)) {
        for (const element of statement.exportClause.elements) {
          out.push({ name: element.name.text, kind: 'reexport', node: element });
        }
      }
      continue;
    }
    if (ts.isExportAssignment(statement)) {
      out.push({ name: 'default', kind: 'default', node: statement });
      continue;
    }
    if (!hasExportModifier(statement)) continue;
    if (ts.isVariableStatement(statement)) {
      for (const declaration of statement.declarationList.declarations) {
        if (ts.isIdentifier(declaration.name)) {
          out.push({ name: declaration.name.text, kind: 'variable', node: declaration });
        }
      }
    } else if (
      (ts.isFunctionDeclaration(statement) ||
        ts.isClassDeclaration(statement) ||
        ts.isInterfaceDeclaration(statement) ||
        ts.isTypeAliasDeclaration(statement) ||
        ts.isEnumDeclaration(statement)) &&
      statement.name
    ) {
      const kind = ts.isInterfaceDeclaration(statement) || ts.isTypeAliasDeclaration(statement) ? 'type' : 'value';
      out.push({ name: statement.name.text, kind, node: statement });
    }
  }
  return out;
}

function resolveModule(fromFile, specifier) {
  if (!specifier.startsWith('.')) return null;
  return resolveBase(path.resolve(path.dirname(fromFile), specifier));
}

function resolveBase(base) {
  const candidates = [base, ...SOURCE_EXTENSIONS.map((extension) => base + extension)];
  candidates.push(...SOURCE_EXTENSIONS.map((extension) => path.join(base, 'index' + extension)));
  for (const candidate of candidates) {
    if (SOURCE_EXTENSIONS.includes(path.extname(candidate)) && fs.existsSync(candidate)) return candidate;
  }
  return null;
}

/** A string that names a module of the app: an import specifier, a dynamic import or a Vite `/src/...` path. */
function moduleStrings(sourceFile) {
  const strings = [];
  const visit = (node) => {
    if (ts.isStringLiteralLike(node)) strings.push(node.text);
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  return strings;
}

const identifierCounts = new WeakMap();

/** How many times an identifier is written in a file (declarations, imports and uses alike). One walk of the file serves every name. */
function identifierCount(sourceFile, name) {
  let counts = identifierCounts.get(sourceFile);
  if (counts === undefined) {
    counts = new Map();
    const visit = (node) => {
      if (ts.isIdentifier(node)) counts.set(node.text, (counts.get(node.text) ?? 0) + 1);
      ts.forEachChild(node, visit);
    };
    visit(sourceFile);
    identifierCounts.set(sourceFile, counts);
  }
  return counts.get(name) ?? 0;
}

/** Whether the file uses the local binding of a named import beyond its import specifier. */
function usesImport(sourceFile, name) {
  let local = null;
  const locals = [];
  const visit = (node) => {
    if (ts.isImportSpecifier(node) && (node.propertyName ?? node.name).text === name) locals.push(node.name.text);
    if (ts.isExportSpecifier(node) && (node.propertyName ?? node.name).text === name) local = 'reexport';
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  if (local === 'reexport') return true;
  if (locals.length === 0) return true; // a namespace or dynamic load: the caller checks the name itself
  return locals.some((binding) => identifierCount(sourceFile, binding) > 1);
}

/**
 * What each file takes from each module of web/src: `Map<file, Map<module, Set<name> | '*'>>`, where '*' is a
 * namespace import, a re-export of everything or a module the file loads in a way that names no import.
 */
function importsOf(file, sourceFile, isTest) {
  const taken = new Map();
  const take = (module, name) => {
    const current = taken.get(module);
    if (current === '*') return;
    if (name === '*') taken.set(module, '*');
    else if (current) current.add(name);
    else taken.set(module, new Set([name]));
  };
  const visit = (node) => {
    if (ts.isImportDeclaration(node) && ts.isStringLiteral(node.moduleSpecifier)) {
      const module = resolveModule(file, node.moduleSpecifier.text);
      if (module) {
        const clause = node.importClause;
        if (!clause) take(module, '*');
        else {
          if (clause.name) take(module, 'default');
          const bindings = clause.namedBindings;
          if (bindings && ts.isNamespaceImport(bindings)) take(module, '*');
          else if (bindings) {
            for (const element of bindings.elements) take(module, (element.propertyName ?? element.name).text);
          }
        }
      }
    } else if (ts.isExportDeclaration(node) && node.moduleSpecifier && ts.isStringLiteral(node.moduleSpecifier)) {
      const module = resolveModule(file, node.moduleSpecifier.text);
      if (module) {
        if (node.exportClause && ts.isNamedExports(node.exportClause)) {
          for (const element of node.exportClause.elements) take(module, (element.propertyName ?? element.name).text);
        } else take(module, '*');
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  if (isTest) {
    // A test that loads a module with a dynamic import or through Vite's ssrLoadModule names no import:
    // take every string that resolves to a module of the app as a namespace load.
    for (const text of moduleStrings(sourceFile)) {
      let module = null;
      if (text.startsWith('.')) module = resolveModule(file, text);
      else {
        // `/src/utils/x.ts` (Vite's ssrLoadModule) or `utils/x.ts` (a test's load helper)
        const named = text.match(/^(?:\/?src\/)?((?:utils|components|pages|services|context|types)\/[\w/.-]+\.tsx?)$/);
        if (named) module = resolveBase(path.join(srcRootOf(file), named[1]));
      }
      if (module && !taken.has(module)) take(module, '*');
    }
  }
  return taken;
}

function srcRootOf(file) {
  let dir = path.dirname(file);
  while (path.basename(dir) !== 'src') {
    const parent = path.dirname(dir);
    if (parent === dir) throw new Error(`${file} is not under a src directory`);
    dir = parent;
  }
  return dir;
}

/** The tests of a helper: `<helper>.test.mjs` and every `<helper><More>.test.mjs` (the render and records twins). */
export function isOwnTest(testFile, utilFile, extraOwnTests = {}) {
  const helper = path.basename(utilFile).replace(/\.tsx?$/, '');
  const test = path.basename(testFile).replace(/\.test\.mjs$/, '');
  if (test === helper || (test.startsWith(helper) && /^[A-Z.]/.test(test.slice(helper.length)))) return true;
  return (extraOwnTests[helper] ?? []).includes(path.basename(testFile));
}

/** The top-level declarations of a file by name (an exported const or a function, a type, a class ...). */
function topLevelOf(sourceFile) {
  const declarations = new Map(); // name -> node
  const loose = []; // statements that run on import: roots of liveness
  for (const statement of sourceFile.statements) {
    if (ts.isVariableStatement(statement)) {
      for (const declaration of statement.declarationList.declarations) {
        if (ts.isIdentifier(declaration.name)) declarations.set(declaration.name.text, declaration);
        else loose.push(declaration);
      }
    } else if (
      (ts.isFunctionDeclaration(statement) ||
        ts.isClassDeclaration(statement) ||
        ts.isInterfaceDeclaration(statement) ||
        ts.isTypeAliasDeclaration(statement) ||
        ts.isEnumDeclaration(statement)) &&
      statement.name
    ) {
      declarations.set(statement.name.text, statement);
    } else if (!ts.isImportDeclaration(statement) && !ts.isExportDeclaration(statement) && !ts.isModuleDeclaration(statement)) {
      loose.push(statement);
    }
  }
  return { declarations, loose };
}

function identifiersIn(node) {
  const names = new Set();
  const visit = (child) => {
    if (ts.isIdentifier(child)) names.add(child.text);
    ts.forEachChild(child, visit);
  };
  visit(node);
  return names;
}

/**
 * Every export of every `utils/*.ts` file with who reads it:
 * `{ file, name, kind, line, appReaders, testReaders, node }`, the readers as paths relative to `src`; the second
 * result, `sources`, holds each file's parse for the liveness pass.
 */
export function readersOfExports({ srcDir }) {
  const utilsDir = path.join(srcDir, 'utils');
  const appFiles = listFiles(srcDir, (f) => SOURCE_EXTENSIONS.includes(path.extname(f)) && !f.includes(`${path.sep}tests${path.sep}`));
  const testFiles = listFiles(path.join(srcDir, 'tests'), (f) => f.endsWith('.mjs'));

  const parsed = new Map();
  const sourceOf = (file) => {
    if (!parsed.has(file)) parsed.set(file, parse(file));
    return parsed.get(file);
  };
  const imports = new Map();
  for (const file of appFiles) imports.set(file, importsOf(file, sourceOf(file), false));
  for (const file of testFiles) imports.set(file, importsOf(file, sourceOf(file), true));

  const entries = [];
  const files = new Map();
  for (const utilFile of appFiles.filter((f) => path.dirname(f) === utilsDir)) {
    const utilSource = sourceOf(utilFile);
    files.set(path.relative(srcDir, utilFile), topLevelOf(utilSource));
    for (const entry of exportsOf(utilSource)) {
      const appReaders = [];
      const testReaders = [];
      for (const [reader, modules] of imports) {
        if (reader === utilFile) continue;
        const taken = modules.get(utilFile);
        if (!taken) continue;
        // A namespace load reads the name only when the reader names it somewhere; a named import reads it only
        // when the file then uses the binding (an import nothing calls is no reader).
        const reads = taken === '*' ? identifierCount(sourceOf(reader), entry.name) > 0 : taken.has(entry.name) && usesImport(sourceOf(reader), entry.name);
        if (!reads) continue;
        (reader.endsWith('.mjs') ? testReaders : appReaders).push(path.relative(srcDir, reader));
      }
      const { line } = utilSource.getLineAndCharacterOfPosition(entry.node.getStart(utilSource));
      entries.push({
        file: path.relative(srcDir, utilFile),
        name: entry.name,
        kind: entry.kind,
        line: line + 1,
        appReaders,
        testReaders,
      });
    }
  }
  return { entries, files };
}

/**
 * The exports nothing reads. An export is live when an app file reads it, when a test other than the helper's own
 * (`isOwnTest`) reads it, or when a live declaration of its own file uses it; the last is followed through the
 * declarations of the file, so a helper that only another dead helper calls is dead too.
 */
export function findDeadExports({ srcDir, allow = {}, extraOwnTests = {} }) {
  const { entries, files } = readersOfExports({ srcDir });
  const classified = entries.map((entry) => {
    const utilFile = path.join(srcDir, entry.file);
    const own = entry.testReaders.filter((test) => isOwnTest(path.join(srcDir, test), utilFile, extraOwnTests));
    return { ...entry, ownTests: own, otherTests: entry.testReaders.filter((test) => !own.includes(test)) };
  });
  const dead = [];
  for (const [file, { declarations, loose }] of files) {
    const mine = classified.filter((entry) => entry.file === file);
    const live = new Set();
    const queue = [];
    const mark = (name) => {
      if (declarations.has(name) && !live.has(name)) {
        live.add(name);
        queue.push(name);
      }
    };
    for (const entry of mine) {
      if (entry.appReaders.length > 0 || entry.otherTests.length > 0 || allow[`${file}:${entry.name}`]) mark(entry.name);
    }
    for (const statement of loose) for (const name of identifiersIn(statement)) mark(name);
    while (queue.length > 0) {
      const name = queue.pop();
      for (const used of identifiersIn(declarations.get(name))) if (used !== name) mark(used);
    }
    for (const entry of mine) {
      if (entry.kind === 'reexport' || entry.kind === 'default') {
        if (entry.appReaders.length === 0 && entry.otherTests.length === 0 && !allow[`${file}:${entry.name}`]) dead.push(entry);
      } else if (!live.has(entry.name)) dead.push(entry);
    }
  }
  return dead;
}
