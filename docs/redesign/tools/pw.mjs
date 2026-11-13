// Drives the Playwright MCP server over stdio (newline-delimited JSON-RPC), for sessions in which the server's
// tools are not bound to the agent. It is the same server the project registered (`npx @playwright/mcp@latest`),
// started headless and isolated so no window opens on the desktop and no profile is kept.
//
// Usage:
//   node pw.mjs schema                        print the input schema of the tools used below
//   node pw.mjs run <code file> [json args]   run the file's Playwright code through browser_run_code_unsafe
//
// A code file holds ONE async function expression taking `page` (and reads `ARGS`, the parsed json args):
//   async (page) => { await page.goto(ARGS.url); return await page.title(); }
import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';

const OUTPUT_DIR = process.env.PW_OUTPUT_DIR || `${process.env.HOME}/.cache/funsuite-redesign/playwright`;
const [mode, codeFile, jsonArgs] = process.argv.slice(2);

const child = spawn('npx', ['@playwright/mcp@latest', '--headless', '--isolated', '--output-dir', OUTPUT_DIR], {
  stdio: ['pipe', 'pipe', 'pipe'],
});

let buffer = '';
const pending = new Map();
let nextId = 1;
let stderrText = '';
child.stderr.on('data', (chunk) => { stderrText += chunk.toString(); });
child.stdout.on('data', (chunk) => {
  buffer += chunk.toString();
  let index;
  while ((index = buffer.indexOf('\n')) >= 0) {
    const line = buffer.slice(0, index).trim();
    buffer = buffer.slice(index + 1);
    if (!line) continue;
    let message;
    try { message = JSON.parse(line); } catch { continue; }
    if (message.id !== undefined && pending.has(message.id)) {
      pending.get(message.id)(message);
      pending.delete(message.id);
    }
  }
});

function send(method, params, { notify = false, timeoutMs = 600000 } = {}) {
  const message = { jsonrpc: '2.0', method, params };
  if (notify) {
    child.stdin.write(JSON.stringify(message) + '\n');
    return Promise.resolve(null);
  }
  const id = nextId++;
  message.id = id;
  const reply = new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`timeout waiting for ${method}`)), timeoutMs);
    pending.set(id, (m) => { clearTimeout(timer); resolve(m); });
  });
  child.stdin.write(JSON.stringify(message) + '\n');
  return reply;
}

const textOf = (reply) => {
  if (reply.error) return `JSON-RPC error: ${JSON.stringify(reply.error)}`;
  const content = reply.result?.content ?? [];
  return content.filter((c) => c.type === 'text').map((c) => c.text).join('\n');
};

let exitCode = 0;
try {
  await send('initialize', { protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name: 'redesign-capture', version: '0.0.0' } });
  await send('notifications/initialized', {}, { notify: true });

  if (mode === 'schema') {
    const tools = await send('tools/list', {});
    for (const tool of tools.result?.tools ?? []) {
      if (['browser_run_code_unsafe', 'browser_evaluate', 'browser_take_screenshot', 'browser_resize', 'browser_navigate'].includes(tool.name)) {
        console.log(`--- ${tool.name}: ${tool.description}`);
        console.log(JSON.stringify(tool.inputSchema?.properties ?? {}, null, 1));
      }
    }
  } else if (mode === 'run') {
    const source = readFileSync(codeFile, 'utf8').trim().replace(/;\s*$/, '');
    const args = jsonArgs ? JSON.parse(jsonArgs) : {};
    // The function of the file is wrapped so that it sees ARGS; the tool takes one function expression.
    const code = `async (page) => { const ARGS = ${JSON.stringify(args)}; const fn = (${source}); return await fn(page); }`;
    const reply = await send('tools/call', { name: 'browser_run_code_unsafe', arguments: { code } });
    const text = textOf(reply);
    if (reply.result?.isError || reply.error) exitCode = 1;
    // The tool prints "### Result\n<value>" first; everything after "### Ran Playwright code" echoes the code back.
    const cut = text.indexOf('### Ran Playwright code');
    console.log(cut >= 0 ? text.slice(0, cut).trim() : text.trim());
    await send('tools/call', { name: 'browser_close', arguments: {} }).catch(() => {});
  } else {
    console.error('usage: node pw.mjs schema | run <code file> [json args]');
    exitCode = 2;
  }
} catch (error) {
  console.error(String(error));
  if (stderrText) console.error(stderrText.slice(0, 2000));
  exitCode = 1;
} finally {
  child.stdin.end();
  setTimeout(() => { child.kill('SIGTERM'); process.exit(exitCode); }, 800);
}
