// Clicks through every page and the whole demo in real Chrome, at three widths. Prints problems.
// Usage: node scripts/try-site.mjs http://127.0.0.1:3121 <folder for pictures>
import { spawn } from 'node:child_process'; import fs from 'node:fs';
const [,, base, out] = process.argv; const port = 9333;
const chrome = spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${out}/profile`, '--hide-scrollbars', 'about:blank'], { stdio: 'ignore' });
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
for (let i = 0; i < 50; i++) { try { await fetch(`http://127.0.0.1:${port}/json/version`); break; } catch { await wait(200); } }
async function tab() {
  const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: 'PUT' })).json();
  const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise((r) => (ws.onopen = r));
  let n = 0; const waiting = {}, problems = [];
  ws.onmessage = ({ data }) => { const m = JSON.parse(data); if (m.id) waiting[m.id]?.(m.result ?? m.error);
    if (m.method === 'Runtime.exceptionThrown') problems.push(m.params.exceptionDetails.text + ' ' + (m.params.exceptionDetails.exception?.description ?? '').slice(0, 200));
    if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error') problems.push(m.params.entry.text + ' ' + m.params.entry.url);
    if (m.method === 'Network.requestWillBeSent' && !m.params.request.url.startsWith(base) && !m.params.request.url.startsWith('data:')) problems.push('outside request ' + m.params.request.url); };
  const send = (method, params = {}) => new Promise((r) => { waiting[++n] = r; ws.send(JSON.stringify({ id: n, method, params })); });
  for (const d of ['Page', 'Runtime', 'Log', 'Network']) await send(`${d}.enable`);
  const run = async (js) => { const r = await send('Runtime.evaluate', { expression: js, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) problems.push('script: ' + r.exceptionDetails.exception?.description); return r.result?.value; };
  return { send, run, problems };
}
const overflow = `document.documentElement.scrollWidth - innerWidth`;
const log = [];
async function visit(width, scheme) {
  const t = await tab(), phone = width < 700;
  await t.send('Emulation.setDeviceMetricsOverride', { width, height: phone ? 812 : 1000, deviceScaleFactor: 1, mobile: phone });
  await t.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: scheme }] });
  const shot = async (name) => { await wait(1000); const h = Math.min(await t.run('document.documentElement.scrollHeight'), 5000);
    const r = await t.send('Page.captureScreenshot', { captureBeyondViewport: true, clip: { x: 0, y: 0, width, height: h, scale: 1 } });
    fs.writeFileSync(`${out}/${name}-${width}-${scheme}.png`, Buffer.from(r.data, 'base64')); const o = await t.run(overflow); if (o > 0) log.push(`${name} ${width}: ${o}px too wide`); };
  const open = async (p) => { await t.send('Page.navigate', { url: base + p }); await wait(700); };
  const click = async (text) => { const ok = await t.run(`(()=>{const b=[...document.querySelectorAll('main button,main a')].find(b=>!b.disabled&&b.textContent.includes(${JSON.stringify(text)}));b?.click();return !!b})()`); if (!ok) log.push(`${width}: no button "${text}"`); await wait(120); };
  for (const [p, n] of [['/', 'home'], ['/results/', 'results'], ['/how-it-works/', 'how'], ['/case-study/', 'case']]) { await open(p); await shot(n); }
  await open('/demo/'); await shot('demo0');
  for (const seller of ['Cedar', 'Blauw', 'Amber']) {
    const s = seller === 'Cedar';
    await click(seller); if (s) await shot('demo1'); await click('Show all'); await click('Let the agent');
    await click('One step'); await click('Skip to the end'); if (s) await shot('demo2'); await click('Confirm the columns');
    for (let i = 0; i < 9 && await t.run(`[...document.querySelectorAll('main button')].some(b=>!b.disabled&&b.textContent.startsWith('Answer '))`); i++) await click('Answer ');
    if (s) await shot('demo3'); await click('Check the official rules'); await click('What does rule BR-CO-15'); await t.run(`document.querySelectorAll('details')[3].open=true`);
    if (s) await shot('demo4'); await click('Go to approval'); await click('Approve '); if (s) await shot('demo5');
    log.push(`${width} ${seller}: ${await t.run(`document.querySelector('h1').textContent`)} | focus on ${await t.run('document.activeElement.tagName')} | download ${await t.run(`fetch(document.querySelector('a[download]').href).then(r=>r.status)`)}`);
    await click('Try another customer');
  }
  log.push(...t.problems.map((p) => `${width}: ${p}`));
}
await Promise.all([visit(375, 'light'), visit(768, 'dark'), visit(1440, 'light')]);
console.log(log.join('\n')); chrome.kill(); process.exit();
