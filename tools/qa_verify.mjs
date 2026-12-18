#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import http from 'node:http';
import { spawn } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT = path.resolve(__dirname, '..');
const SITE = path.join(ROOT, 'site');

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.geojson': 'application/geo+json; charset=utf-8',
  '.woff2': 'font/woff2',
  '.svg': 'image/svg+xml',
  '.png': 'image/png'
};

const EXPECTED_CENSUS = {
  Gera: 38147,
  Schleiz: 27368,
  'Lobenstein-Ebersdorf': 22359
};

const EXPECTED_GEOJSON_EXPORTS = [
  'fluren_1870.geojson',
  'territories_1870.geojson',
  'justizaemter_1870.geojson',
  'parochien_1870.geojson',
  'geology_1870.geojson',
  'forests_1870.geojson',
  'dialect_zones_1870.geojson',
  'rivers_watershed.geojson',
  'transport_1870.geojson',
  'thematic_points.geojson'
];

function parseArgs(argv) {
  const out = { shotsDir: null };
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--shots-dir' && argv[i + 1]) {
      out.shotsDir = path.resolve(argv[++i]);
    }
  }
  return out;
}

function findEdge() {
  const candidates = [
    process.env.EDGE_PATH,
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe'
  ].filter(Boolean);
  for (const p of candidates) {
    if (fs.existsSync(p)) return p;
  }
  throw new Error('Could not find Microsoft Edge or Chrome executable.');
}

function startStaticServer(rootDir) {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const cleanUrl = (req.url || '/').split('?')[0].split('#')[0];
      const rel = cleanUrl === '/' ? 'index.html' : decodeURIComponent(cleanUrl).replace(/^\/+/, '');
      const full = path.resolve(rootDir, rel);
      if (!full.startsWith(rootDir) || !fs.existsSync(full) || fs.statSync(full).isDirectory()) {
        res.writeHead(404);
        res.end('Not found');
        return;
      }
      const ext = path.extname(full).toLowerCase();
      res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
      fs.createReadStream(full).pipe(res);
    });
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      resolve({ server, url: `http://127.0.0.1:${port}` });
    });
  });
}

async function launchCdp(edgePath) {
  const port = 9400 + Math.floor(Math.random() * 400);
  const userDataDir = path.join(process.env.TEMP || ROOT, `reuss-opus-qa-edge-${process.pid}-${Date.now()}`);
  fs.mkdirSync(userDataDir, { recursive: true });
  const proc = spawn(edgePath, [
    '--headless=new',
    '--disable-gpu',
    '--no-first-run',
    '--no-default-browser-check',
    '--allow-file-access-from-files',
    `--remote-debugging-port=${port}`,
    `--user-data-dir=${userDataDir}`,
    'about:blank'
  ], { stdio: 'ignore' });

  let target = null;
  for (let i = 0; i < 60; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${port}/json/list`);
      if (r.ok) {
        const list = await r.json();
        const page = list.find((t) => t.type === 'page' && t.webSocketDebuggerUrl);
        if (page) {
          target = page;
          break;
        }
      }
    } catch {}
    await new Promise((r) => setTimeout(r, 150));
  }
  if (!target) {
    proc.kill();
    throw new Error('Headless Edge did not expose a CDP page target.');
  }

  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', reject, { once: true });
  });

  let seq = 0;
  const pending = new Map();
  const listeners = new Map();

  ws.addEventListener('message', (ev) => {
    const msg = JSON.parse(String(ev.data));
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) reject(new Error(msg.error.message || JSON.stringify(msg.error)));
      else resolve(msg.result);
    } else if (msg.method && listeners.has(msg.method)) {
      for (const fn of listeners.get(msg.method)) fn(msg.params);
    }
  });

  function send(method, params = {}) {
    const id = ++seq;
    return new Promise((resolve, reject) => {
      pending.set(id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });
  }

  function on(method, fn) {
    if (!listeners.has(method)) listeners.set(method, []);
    listeners.get(method).push(fn);
  }

  async function close() {
    try { ws.close(); } catch {}
    try { proc.kill(); } catch {}
    await new Promise((r) => setTimeout(r, 300));
    try { fs.rmSync(userDataDir, { recursive: true, force: true }); } catch {}
  }

  return { send, on, close };
}

async function evalJs(cdp, expression) {
  const res = await cdp.send('Runtime.evaluate', {
    expression,
    returnByValue: true,
    awaitPromise: true
  });
  if (res.exceptionDetails) {
    throw new Error(`Eval error: ${res.exceptionDetails.text || JSON.stringify(res.exceptionDetails)}`);
  }
  return res.result ? res.result.value : undefined;
}

async function waitFor(cdp, expr, timeoutMs = 10000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const ok = await evalJs(cdp, expr);
    if (ok) return true;
    await new Promise((r) => setTimeout(r, 120));
  }
  throw new Error(`Timed out waiting for: ${expr}`);
}

async function saveShot(cdp, shotsDir, filename) {
  if (!shotsDir) return;
  fs.mkdirSync(shotsDir, { recursive: true });
  const shot = await cdp.send('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync(path.join(shotsDir, filename), Buffer.from(shot.data, 'base64'));
}

function runStaticDataChecks(failures, notes) {
  const report = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'validation_report.json'), 'utf8'));
  const bundle = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'atlas_bundle.json'), 'utf8'));
  const bundleJsRaw = fs.readFileSync(path.join(SITE, 'data', 'atlas_bundle.js'), 'utf8').trim();
  const prefixMatch = bundleJsRaw.match(/^window\.REUSS_ATLAS\s*=\s*/);
  if (!prefixMatch) {
    failures.push('site/data/atlas_bundle.js does not start with window.REUSS_ATLAS=');
    return null;
  }
  const bundleJs = JSON.parse(bundleJsRaw.slice(prefixMatch[0].length).trim().replace(/;$/, ''));

  if (report.status !== 'PASS') failures.push(`validation_report.json status is ${report.status}, expected PASS`);
  if (report.checks.invalid_geometries_after_fix !== 0) failures.push(`Invalid geometries: ${report.checks.invalid_geometries_after_fix}`);
  if (report.checks.broken_place_id_refs !== 0) failures.push(`Broken place_id refs: ${report.checks.broken_place_id_refs}`);
  if (report.checks.invalid_edition_urls !== 0) failures.push(`Invalid edition URLs: ${report.checks.invalid_edition_urls}`);
  if (report.checks.out_of_bounds_coords !== 0) failures.push(`Out-of-bounds coords: ${report.checks.out_of_bounds_coords}`);

  const countPairs = [
    ['villages_fluren (report vs bundle)', report.counts.villages_fluren, bundle.meta.counts.villages_fluren],
    ['villages_fluren (bundle vs js)', bundle.meta.counts.villages_fluren, bundleJs.meta.counts.villages_fluren],
    ['fluren features vs meta', bundle.polygons.fluren_1870.features.length, 177],
    ['territories features', bundle.polygons.territories_1870.features.length, 5],
    ['justizaemter features', bundle.polygons.justizaemter_1870.features.length, 8],
    ['parochien features', bundle.polygons.parochien_1870.features.length, 70],
    ['forstreviere features', bundle.polygons.forests_1870.features.length, 26],
    ['geology features', bundle.polygons.geology_1870.features.length, 8],
    ['dialect features', bundle.polygons.dialect_zones_1870.features.length, 3],
    ['thematic_features (report vs bundle)', report.counts.thematic_features, bundle.meta.counts.thematic_features],
    ['thematic_features (bundle vs js)', bundle.meta.counts.thematic_features, bundleJs.meta.counts.thematic_features],
    ['historical_events (report vs bundle)', report.counts.historical_events, bundle.meta.counts.historical_events],
    ['cited_pages (report vs bundle)', report.counts.cited_pages, bundle.meta.counts.cited_pages],
    ['plates count', bundle.plates.length, 8]
  ];
  for (const [label, a, b] of countPairs) {
    if (a !== b) failures.push(`Factual mismatch [${label}]: ${a} !== ${b}`);
  }

  const byLt = (bundle.analytics && bundle.analytics.territorial_matrix && bundle.analytics.territorial_matrix.by_landestheil) || [];
  for (const [name, expectedPop] of Object.entries(EXPECTED_CENSUS)) {
    const row = byLt.find((r) => r.name === name);
    if (!row) {
      failures.push(`Missing Landestheil row in territorial_matrix: ${name}`);
    } else if (Number(row.pop_1867) !== expectedPop) {
      failures.push(`Brückner 1867 census mismatch for ${name}: got ${row.pop_1867}, expected ${expectedPop}`);
    }
  }

  const gjDir = path.join(SITE, 'data', 'geojson');
  for (const fname of EXPECTED_GEOJSON_EXPORTS) {
    const fp = path.join(gjDir, fname);
    if (!fs.existsSync(fp)) {
      failures.push(`Missing GeoJSON export: site/data/geojson/${fname}`);
      continue;
    }
    const gj = JSON.parse(fs.readFileSync(fp, 'utf8'));
    if (gj.type !== 'FeatureCollection' || !Array.isArray(gj.features) || gj.features.length === 0) {
      failures.push(`Invalid or empty GeoJSON export: ${fname}`);
    }
  }

  if (!fs.existsSync(path.join(SITE, '.nojekyll'))) {
    failures.push('Missing site/.nojekyll');
  }

  const siteFiles = [];
  function walk(dir) {
    for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, ent.name);
      if (ent.isDirectory()) walk(full);
      else siteFiles.push(path.relative(SITE, full).replace(/\\/g, '/'));
    }
  }
  walk(SITE);
  const debugFiles = siteFiles.filter((f) => /(?:^|\/)(?:debug|test|tmp|shot|check|scratch|verify)/i.test(f));
  if (debugFiles.length) failures.push(`Throwaway/debug files found in site/: ${debugFiles.join(', ')}`);

  const css = fs.readFileSync(path.join(SITE, 'css', 'atlas.css'), 'utf8');
  const html = fs.readFileSync(path.join(SITE, 'index.html'), 'utf8');
  if (!/:focus-visible/.test(css)) failures.push('atlas.css missing :focus-visible rule');
  if (!/prefers-reduced-motion/.test(css)) failures.push('atlas.css missing prefers-reduced-motion rule');
  if (!/tabular-nums/.test(css)) failures.push('atlas.css missing tabular-nums rule');
  if (!/color-scheme:\s*dark/.test(css)) failures.push('atlas.css missing color-scheme: dark');
  if (/transition:\s*all\b/.test(css)) failures.push('atlas.css contains forbidden transition: all');
  if (/user-scalable\s*=\s*no|maximum-scale\s*=\s*1\b/.test(html)) failures.push('index.html disables pinch zoom');
  if (/\u00b7/.test(html) || /\u00b7/.test(css)) failures.push('index.html or atlas.css contains forbidden middot');

  notes.push(
    `Static consistency PASS: 177 Fluren, 5 territories, 8 Justizämter, 70 Parochien, 26 Forstreviere, 8 geology, 3 dialects, ${bundle.meta.counts.thematic_features} thematic features, ${bundle.meta.counts.cited_pages} cited pages, exact 1867 census (Gera 38,147 / Schleiz 27,368 / Lobenstein-Ebersdorf 22,359), 10 GeoJSON exports, 0 debug files in site/.`
  );
  return { report, bundle };
}

async function runBrowserAudit(cdp, url, modeLabel, failures, notes, shotsDir) {
  const consoleErrors = [];
  const pageErrors = [];

  cdp.on('Runtime.consoleAPICalled', (p) => {
    if (p.type === 'error') {
      const text = (p.args || []).map((a) => a.value || a.description || '').join(' ');
      consoleErrors.push(text);
    }
  });
  cdp.on('Runtime.exceptionThrown', (p) => {
    pageErrors.push(p.exceptionDetails?.text || JSON.stringify(p.exceptionDetails));
  });

  // 1. Desktop 1400x900 Light landing view
  await cdp.send('Emulation.setDeviceMetricsOverride', {
    width: 1400,
    height: 900,
    deviceScaleFactor: 1,
    mobile: false
  });
  await cdp.send('Page.navigate', { url });
  await waitFor(cdp, 'Boolean(window.REUSS_ATLAS && document.querySelectorAll(".plate-btn").length === 8 && document.querySelectorAll("input[name=poly-mode]").length === 12)');
  await new Promise((r) => setTimeout(r, 600));

  const landingAudit = await evalJs(cdp, `(() => {
    const plates = document.querySelectorAll('.plate-btn').length;
    const polyModes = document.querySelectorAll('input[name="poly-mode"]').length;
    const corridors = document.querySelectorAll('#corridor-list input[type="checkbox"]').length;
    const pointLayers = document.querySelectorAll('#point-layers-list input[type="checkbox"]').length;
    const dockHidden = Boolean(document.getElementById('analytics-dock')?.hidden);
    const hasSkipLink = Boolean(document.querySelector('a.skip-link[href="#map"]'));
    const hasMiddot = document.body.innerText.includes('\\u00b7');
    const overflowX = document.documentElement.scrollWidth - window.innerWidth;
    const iconBtnsMissingAria = Array.from(document.querySelectorAll('button')).filter(b => {
      const txt = b.textContent.replace(/[\\s×−+]/g, '');
      return !txt && !b.getAttribute('aria-label') && !b.getAttribute('title');
    }).map(b => b.id || b.className);
    const inputsMissingLabel = Array.from(document.querySelectorAll('input, select')).filter(el => {
      if (el.closest('label')) return false;
      if (el.id && document.querySelector('label[for="' + el.id + '"]')) return false;
      if (el.getAttribute('aria-label') || el.getAttribute('aria-labelledby')) return false;
      return true;
    }).map(el => el.id || el.tagName);
    return { plates, polyModes, corridors, pointLayers, dockHidden, hasSkipLink, hasMiddot, overflowX, iconBtnsMissingAria, inputsMissingLabel };
  })()`);

  if (landingAudit.plates !== 8) failures.push(`[${modeLabel}] Expected 8 plates, got ${landingAudit.plates}`);
  if (landingAudit.polyModes !== 12) failures.push(`[${modeLabel}] Expected 12 polygon modes (11 thematic + none), got ${landingAudit.polyModes}`);
  if (landingAudit.corridors !== 3) failures.push(`[${modeLabel}] Expected 3 corridors, got ${landingAudit.corridors}`);
  if (landingAudit.pointLayers !== 10) failures.push(`[${modeLabel}] Expected 10 point layers, got ${landingAudit.pointLayers}`);
  if (!landingAudit.dockHidden) failures.push(`[${modeLabel}] Default landing view should start with analytics dock collapsed`);
  if (!landingAudit.hasSkipLink) failures.push(`[${modeLabel}] Missing skip link to #map`);
  if (landingAudit.hasMiddot) failures.push(`[${modeLabel}] Rendered UI contains forbidden middot`);
  if (landingAudit.overflowX > 0) failures.push(`[${modeLabel}] Desktop 1400px horizontal overflow: ${landingAudit.overflowX}px`);
  if (landingAudit.iconBtnsMissingAria.length) failures.push(`[${modeLabel}] Icon buttons missing aria-label: ${landingAudit.iconBtnsMissingAria.join(', ')}`);
  if (landingAudit.inputsMissingLabel.length) failures.push(`[${modeLabel}] Inputs missing label/aria-label: ${landingAudit.inputsMissingLabel.join(', ')}`);

  if (modeLabel === 'http') {
    await saveShot(cdp, shotsDir, 'qa_01_landing_1400_light.png');
  }

  // 2. Geotransect dock check
  await evalJs(cdp, 'document.getElementById("btn-dock-toggle").click()');
  await waitFor(cdp, '!document.getElementById("analytics-dock").hidden && Boolean(document.getElementById("transect-svg"))');
  await new Promise((r) => setTimeout(r, 350));

  const transectAudit = await evalJs(cdp, `(() => {
    const svg = document.getElementById('transect-svg');
    const hit = document.getElementById('transect-hit');
    const paths = svg ? svg.querySelectorAll('path').length : 0;
    const rects = svg ? svg.querySelectorAll('rect').length : 0;
    let readoutAfterHover = '';
    if (svg && hit) {
      const r = svg.getBoundingClientRect();
      hit.dispatchEvent(new MouseEvent('mousemove', { bubbles: true, clientX: r.left + r.width * 0.5, clientY: r.top + r.height * 0.4 }));
      readoutAfterHover = document.getElementById('transect-readout')?.textContent?.trim() || '';
    }
    return { paths, rects, readoutAfterHover };
  })()`);

  if (transectAudit.paths < 2 || transectAudit.rects < 20) {
    failures.push(`[${modeLabel}] Geotransect SVG incomplete: paths=${transectAudit.paths}, rects=${transectAudit.rects}`);
  }
  if (!/\bkm\b/.test(transectAudit.readoutAfterHover) || !/\bm\b/.test(transectAudit.readoutAfterHover)) {
    failures.push(`[${modeLabel}] Geotransect hover did not update readout: "${transectAudit.readoutAfterHover}"`);
  }

  if (modeLabel === 'http') {
    await saveShot(cdp, shotsDir, 'qa_02_geology_transect_1400_light.png');
  }

  // 3. Linked Scatter dock check
  await evalJs(cdp, 'document.querySelector(".dock-tab[data-dock=corr]").click()');
  await waitFor(cdp, 'Boolean(document.getElementById("scatter-svg")) && document.querySelectorAll(".scatter-dot").length > 100');
  const scatterAudit = await evalJs(cdp, `(() => {
    const dots = document.querySelectorAll('.scatter-dot').length;
    const opts = document.querySelectorAll('#corr-select option').length;
    const meta = document.querySelector('.scatter-meta')?.innerText || '';
    return { dots, opts, meta };
  })()`);
  if (scatterAudit.dots < 150) failures.push(`[${modeLabel}] Scatter plot has too few points: ${scatterAudit.dots}`);
  if (scatterAudit.opts < 4) failures.push(`[${modeLabel}] Scatter selector has too few correlations: ${scatterAudit.opts}`);

  // 4. Territorial Compare dock check + exact Brückner 1867 census totals in DOM
  await evalJs(cdp, 'document.querySelector(".dock-tab[data-dock=compare]").click()');
  await waitFor(cdp, 'document.querySelectorAll("#dock-body tbody tr").length === 3');
  const compareAudit = await evalJs(cdp, `(() => {
    const rows = Array.from(document.querySelectorAll('#dock-body tbody tr')).map(tr =>
      Array.from(tr.querySelectorAll('td')).map(td => td.textContent.trim())
    );
    return rows;
  })()`);

  for (const [ltName, expectedPop] of Object.entries(EXPECTED_CENSUS)) {
    const row = compareAudit.find((r) => r[0] === ltName);
    if (!row) {
      failures.push(`[${modeLabel}] Compare table missing row for ${ltName}`);
      continue;
    }
    const digits = row.join(' ').replace(/[^\d]/g, ' ');
    const popRegex = new RegExp(String(expectedPop).replace(/(\d)(?=(\d{3})+$)/g, '$1[.,\\s\\u00a0]?'));
    if (!popRegex.test(row.join(' '))) {
      failures.push(`[${modeLabel}] Compare table DOM for ${ltName} missing exact Brückner census ${expectedPop}: ${row.join(' | ')} (digits: ${digits})`);
    }
  }

  await evalJs(cdp, 'document.querySelector("[data-cmp=justizamt]").click()');
  await waitFor(cdp, 'document.querySelectorAll("#dock-body tbody tr").length === 8');

  // 5. Export & Methodik dock check
  await evalJs(cdp, 'document.querySelector(".dock-tab[data-dock=export]").click()');
  await waitFor(cdp, 'document.querySelectorAll("#dock-body .export-btn").length === 11');

  // 6. URL hash deep-linking + Dossier cross-links + single-line Dossier tabs
  const baseNoHash = url.split('#')[0];
  await cdp.send('Page.navigate', {
    url: `${baseNoHash}#plate=demography_settlement&place=schleiz&dock=corr&corr=elev_vs_toponym`
  });
  await waitFor(cdp, '!document.getElementById("inspector").hidden && document.getElementById("inspector-title")?.textContent?.includes("Schleiz") && Boolean(document.getElementById("scatter-svg"))');
  await new Promise((r) => setTimeout(r, 450));

  const dossierAudit = await evalJs(cdp, `(() => {
    const title = document.getElementById('inspector-title')?.textContent?.trim() || '';
    const sparklines = document.querySelectorAll('.sparkline-box svg').length;
    const tabBar = document.querySelector('.dossier-tabs');
    const tabs = Array.from(document.querySelectorAll('.dossier-tab'));
    const tabTops = tabs.map(t => Math.round(t.getBoundingClientRect().top));
    const tabWrapDelta = tabTops.length ? Math.max(...tabTops) - Math.min(...tabTops) : 0;
    const tabOverflow = tabBar ? Math.max(0, tabBar.scrollWidth - tabBar.clientWidth) : 0;
    const links = Array.from(document.querySelectorAll('#inspector-body a.edition-link')).map(a => a.getAttribute('href'));
    const jumpBtns = document.querySelectorAll('#inspector-body .fact-link[data-jump-type]').length;
    return { title, sparklines, tabCount: tabs.length, tabWrapDelta, tabOverflow, links, jumpBtns };
  })()`);

  if (dossierAudit.sparklines < 1) failures.push(`[${modeLabel}] Schleiz dossier missing census sparkline`);
  if (dossierAudit.tabCount !== 6) failures.push(`[${modeLabel}] Expected 6 dossier tabs, got ${dossierAudit.tabCount}`);
  if (dossierAudit.tabWrapDelta > 6) failures.push(`[${modeLabel}] Dossier tabs wrapped onto multiple lines (delta=${dossierAudit.tabWrapDelta}px)`);
  if (dossierAudit.tabOverflow > 2) failures.push(`[${modeLabel}] Dossier tabs overflow horizontally by ${dossierAudit.tabOverflow}px`);
  if (dossierAudit.jumpBtns < 3) failures.push(`[${modeLabel}] Dossier missing polygon cross-link buttons (${dossierAudit.jumpBtns})`);
  if (!dossierAudit.links.every((href) => /^https:\/\/maelkolb\.github\.io\/Thuringia-digital-edition\/seite\/.+\.html$/.test(href))) {
    failures.push(`[${modeLabel}] Invalid edition URL format in dossier: ${dossierAudit.links.join(', ')}`);
  }

  if (modeLabel === 'http') {
    await saveShot(cdp, shotsDir, 'qa_03_choropleth_dossier_scatter_1400_light.png');
  }

  // Test clicking a cross-link from Place dossier -> Justizamt polygon dossier
  await evalJs(cdp, 'document.querySelector("#inspector-body .fact-link[data-jump-type=justizamt]").click()');
  await waitFor(cdp, 'document.getElementById("inspector-breadcrumb")?.textContent?.includes("Justizamt")');
  const crossLinkTitle = await evalJs(cdp, 'document.getElementById("inspector-title")?.textContent?.trim() || ""');
  if (!crossLinkTitle) failures.push(`[${modeLabel}] Dossier cross-link to Justizamt produced empty title`);

  // 7. DE / EN language toggle check
  await evalJs(cdp, 'document.getElementById("btn-lang").click()');
  await waitFor(cdp, 'document.documentElement.getAttribute("lang") === "en"');
  const enCheck = await evalJs(cdp, `(() => ({
    sub: document.querySelector('.brand-sub')?.textContent?.trim() || '',
    dockBtn: document.getElementById('btn-dock-toggle')?.textContent?.trim() || '',
    plate0: document.querySelector('.plate-btn')?.textContent?.trim() || ''
  }))()`);
  if (!/Atlas/i.test(enCheck.sub) || !/Analysis/i.test(enCheck.dockBtn)) {
    failures.push(`[${modeLabel}] EN toggle failed to translate UI: ${JSON.stringify(enCheck)}`);
  }
  await evalJs(cdp, 'document.getElementById("btn-lang").click()');
  await waitFor(cdp, 'document.documentElement.getAttribute("lang") === "de"');

  // 8. Desktop 1400x900 Dark theme check
  await evalJs(cdp, 'document.getElementById("btn-theme").click()');
  await waitFor(cdp, 'document.documentElement.getAttribute("data-theme") === "dark"');
  await cdp.send('Page.navigate', { url: `${baseNoHash}#plate=hydrology_ecology&place=gera&dock=compare` });
  await waitFor(cdp, 'document.documentElement.getAttribute("data-theme") === "dark" && document.getElementById("inspector-title")?.textContent?.includes("Gera")');
  await new Promise((r) => setTimeout(r, 450));

  const darkBg = await evalJs(cdp, 'getComputedStyle(document.body).backgroundColor');
  if (!darkBg || darkBg === 'rgb(244, 239, 228)') {
    failures.push(`[${modeLabel}] Dark theme background did not switch: ${darkBg}`);
  }
  if (modeLabel === 'http') {
    await saveShot(cdp, shotsDir, 'qa_04_1400_dark.png');
  }

  // Switch back to Light theme
  await evalJs(cdp, 'document.getElementById("btn-theme").click()');
  await waitFor(cdp, 'document.documentElement.getAttribute("data-theme") === "light"');

  // 9. TopPlusOpen overlay with tile-load wait (HTTP mode only so offline file:// never needs external network)
  let topPlusTiles = 0;
  if (modeLabel === 'http') {
    await cdp.send('Page.navigate', { url: `${baseNoHash}#plate=territory_administration&base=topplus&opacity=70` });
    await waitFor(cdp, '!document.getElementById("opacity-wrap").hidden && document.querySelector(".seg-btn[data-basemap=topplus].is-active") !== null');
    const tileStart = Date.now();
    while (Date.now() - tileStart < 8000) {
      topPlusTiles = await evalJs(cdp, 'document.querySelectorAll(".leaflet-tile-loaded").length');
      if (topPlusTiles >= 4) break;
      await new Promise((r) => setTimeout(r, 250));
    }
    await new Promise((r) => setTimeout(r, 400));
    if (topPlusTiles < 1) {
      failures.push(`[${modeLabel}] TopPlusOpen overlay loaded 0 tiles within 8s`);
    }
    await saveShot(cdp, shotsDir, 'qa_05_topplus_overlay_1400_light.png');
  }

  // 10. Mobile 390x844 Light + Dark check
  await cdp.send('Emulation.setDeviceMetricsOverride', {
    width: 390,
    height: 844,
    deviceScaleFactor: 2,
    mobile: true
  });
  await cdp.send('Page.navigate', { url: baseNoHash });
  await waitFor(cdp, 'Boolean(window.REUSS_ATLAS && document.querySelectorAll(".plate-btn").length === 8)');
  await new Promise((r) => setTimeout(r, 550));

  const mobileLight = await evalJs(cdp, `(() => {
    const overflowX = document.documentElement.scrollWidth - window.innerWidth;
    const topbarH = document.querySelector('.topbar')?.getBoundingClientRect().height || 0;
    const mapRect = document.getElementById('map')?.getBoundingClientRect();
    const legendCollapsed = document.getElementById('legend-plate')?.classList.contains('is-collapsed') || false;
    return { overflowX, topbarH, mapW: mapRect?.width || 0, mapH: mapRect?.height || 0, legendCollapsed };
  })()`);

  if (mobileLight.overflowX > 0) failures.push(`[${modeLabel}] Mobile 390px light horizontal overflow: ${mobileLight.overflowX}px`);
  if (mobileLight.topbarH > 52) failures.push(`[${modeLabel}] Mobile 390px topbar too tall: ${mobileLight.topbarH}px`);
  if (mobileLight.mapW < 380 || mobileLight.mapH < 700) failures.push(`[${modeLabel}] Mobile 390px map canvas too small: ${mobileLight.mapW}x${mobileLight.mapH}`);
  if (!mobileLight.legendCollapsed) failures.push(`[${modeLabel}] Mobile 390px legend should start collapsed`);

  if (modeLabel === 'http') {
    await saveShot(cdp, shotsDir, 'qa_06_mobile_390_light.png');
  }

  // Mobile 390x844 Dark
  await evalJs(cdp, 'document.getElementById("btn-theme").click()');
  await waitFor(cdp, 'document.documentElement.getAttribute("data-theme") === "dark"');
  await new Promise((r) => setTimeout(r, 400));
  const mobileDarkOverflow = await evalJs(cdp, 'document.documentElement.scrollWidth - window.innerWidth');
  if (mobileDarkOverflow > 0) failures.push(`[${modeLabel}] Mobile 390px dark horizontal overflow: ${mobileDarkOverflow}px`);

  if (modeLabel === 'http') {
    await saveShot(cdp, shotsDir, 'qa_07_mobile_390_dark.png');
  }

  if (consoleErrors.length) failures.push(`[${modeLabel}] Console errors (${consoleErrors.length}): ${consoleErrors.join(' | ')}`);
  if (pageErrors.length) failures.push(`[${modeLabel}] Page exceptions (${pageErrors.length}): ${pageErrors.join(' | ')}`);

  notes.push(
    `[${modeLabel}] PASS: 0 console/page errors, 8 plates, 11 poly modes, 10 point layers, dock collapsed by default, geotransect+scatter+compare+export verified, exact 1867 census in DOM, dossier tabs single-line (delta=${dossierAudit.tabWrapDelta}px) + cross-link ("${crossLinkTitle}"), DE/EN toggle, 1400px light/dark & 390px light/dark overflow=0px${modeLabel === 'http' ? `, TopPlusOpen tiles=${topPlusTiles}` : ''}.`
  );
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const failures = [];
  const notes = [];

  runStaticDataChecks(failures, notes);
  const edgePath = findEdge();
  const { server, url } = await startStaticServer(SITE);

  try {
    const cdpHttp = await launchCdp(edgePath);
    try {
      await cdpHttp.send('Page.enable');
      await cdpHttp.send('Runtime.enable');
      await runBrowserAudit(cdpHttp, `${url}/index.html`, 'http', failures, notes, args.shotsDir);
    } finally {
      await cdpHttp.close();
    }

    const cdpFile = await launchCdp(edgePath);
    try {
      await cdpFile.send('Page.enable');
      await cdpFile.send('Runtime.enable');
      const fileUrl = pathToFileURL(path.join(SITE, 'index.html')).href;
      await runBrowserAudit(cdpFile, fileUrl, 'file', failures, notes, null);
    } finally {
      await cdpFile.close();
    }
  } finally {
    server.close();
  }

  for (const n of notes) console.log(n);
  if (failures.length) {
    console.error('\nQA FAILURES:');
    for (const f of failures) console.error(' - ' + f);
    process.exit(1);
  }
  console.log('\nALL QA CHECKS PASSED.');
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
