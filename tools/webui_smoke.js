// Dev-Werkzeug: prüft die Webansicht in Chromium mit einer simulierten Brücke (kein Fenster, kein Roblox).
//   node tools/webui_smoke.js <Ordner für Screenshots>
// Prüft jede Seite, die Start-Rückfrage, Ersteinrichtung und Sperre. Beendet sich mit Fehlercode 1 bei Problemen.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const ROOT = path.join(__dirname, '..', 'webui', 'index.html');
const OUT = process.argv[2] || path.join(process.cwd(), 'shots');
fs.mkdirSync(OUT, { recursive: true });

const DATA = {
  accounts: [
    { user_id: 1, username: 'Aren_xiloveyou', display_name: 'Aren', group: 'Main', status: 'ok', robux: 0, favorite: false, checked: 0, live: 'offline', activity: '', notes: 'Haupt-Account', gfx_preset: null, fps: null },
    { user_id: 2, username: 'LukeSch13', display_name: 'Luke', group: 'Alt', status: 'ok', robux: 120, favorite: true, checked: 0, live: 'ingame', activity: 'Obby', notes: '', gfx_preset: 'Leistung', fps: 144 },
    { user_id: 3, username: 'ritter536', display_name: 'Ritter', group: '', status: 'expired', robux: 0, favorite: false, checked: 0, live: 'expired', activity: '', notes: '', gfx_preset: null, fps: null },
  ],
};

const MODE = process.env.MODE || 'normal'; // normal | setup | locked

const init = `
window.__mode = ${JSON.stringify(MODE)};
window.__calls = [];
window.__data = ${JSON.stringify(DATA)};
const rec = (name, args) => window.__calls.push([name, args]);
const jobs = {};
let seq = 100;
const mkJob = (kind, steps) => { const id = ++seq; jobs[id] = { kind, stage: 0, steps, answer: null }; return id; };
const stats = () => ({ total: 3, ok: 2, expired: 1, favorites: 1, ingame: 1, robux: 120 });
const schema = [
  { title: 'Allgemein', items: [
    { key: 'multi_roblox', kind: 'bool', label: 'Multi Roblox', hint: 'Mehrere Fenster.' },
    { key: 'launch_delay', kind: 'int', label: 'Pause zwischen Starts (Sek.)', hint: '', min: 0, max: 120 },
    { key: 'start_page', kind: 'choice', label: 'Startseite', hint: '', choices: [['Konten','accounts'],['Spiele','games'],['Server','servers']] } ] },
  { title: 'AFK-Modus', items: [
    { key: 'afk_key', kind: 'choice', label: 'Taste', hint: '', choices: [['F15 (harmlos)','F15 (harmlos)'],['Shift','Shift']] } ] },
  { title: 'Sicherheit', items: [
    { key: 'use_password', kind: 'bool', label: 'Passwort-Verschlüsselung', hint: 'AES.' } ] },
];
const settingsVals = { multi_roblox: false, launch_delay: 8, start_page: 'accounts', afk_key: 'F15 (harmlos)', use_password: false };
const api = {
  state: async (q) => { rec('state', [q]);
    if (window.__mode === 'setup') return { setup: true, accounts: [], stats: {}, prefs: {}, profiles: [], groups: [], settings: {} };
    if (window.__mode === 'locked') return { locked: true, load_error: '', accounts: [], stats: {}, prefs: {}, profiles: [], groups: [], settings: {} };
    const list = window.__data.accounts.filter(a => !q || a.username.toLowerCase().includes(q.toLowerCase()));
    return { accounts: list, stats: stats(), groups: ['Alt', 'Main'], updates: false, locked: false, setup: false,
      settings: { default_place_id: '7711635737', default_job_id: '', default_launch_data: '', multi_roblox: false },
      prefs: { lock_minutes: 0, clipboard_clear: 30, confirm_cookie_copy: false, confirm_delete: true, dblclick_action: 'Beitreten', use_password: false, start_page: 'accounts' },
      profiles: [{ name: 'Main-Obby', place: '123', job: '', data: '' }] }; },
  launch: async (u, p, j, d, kill, name) => { rec('launch', [u, p, j, d, kill, name]);
    return { job: mkJob('launch', [{ question: 'Private Server: Einladungen einschränken?' }]) }; },
  check: async (u) => { rec('check', [u]); return { job: mkJob('check', []) }; },
  job_status: async (id) => { const j = jobs[id]; if (!j) return { ok: false, error: 'weg' };
    if (j.kind === 'launch' && j.stage === 0) return { ok: true, id, kind: j.kind, status: 'running', text: 'Starte Aren_xiloveyou (1/2)…', pct: null, question: j.steps[0].question, qid: 1, result: null, error: '' };
    if (j.kind === 'launch') return { ok: true, id, status: 'done', text: '', pct: 100, question: null, qid: 0, result: { started: ['Aren_xiloveyou'], notes: [], error: '' }, error: '' };
    if (j.kind === 'check') return { ok: true, id, status: 'done', text: '', pct: 100, question: null, qid: 0, result: { checked: 2, expired: ['ritter536'] }, error: '' };
    return { ok: true, id, status: 'done', text: '', pct: 100, question: null, qid: 0, result: {}, error: '' }; },
  job_answer: async (id, v) => { rec('job_answer', [id, v]); const j = jobs[id]; if (j) { j.stage = 1; j.answer = v; } return { ok: true }; },
  job_cancel: async (id) => ({ ok: true }),
  games_list: async () => ({ games: [{ place: '7711635737', name: 'Obby Sample', playing: 1200, visits: 5000000, max: 0 }, { place: '123', name: 'Tycoon', playing: 88, visits: 900, max: 0 }] }),
  games_add: async (t) => { rec('games_add', [t]); return { ok: true, name: 'Neues Spiel' }; },
  games_refresh: async () => ({ job: mkJob('games', []) }),
  games_default: async () => ({ ok: true }),
  games_remove: async () => ({ ok: true }),
  servers_load: async (pl, order, more) => { rec('servers_load', [pl, order, more]); return { ok: true, more: !more, info: '2 Server geladen', servers: [
    { id: 'aaaaaaaa-1111', title: 'Server aaaaaaaa', playing: 10, max: 10, ping: 40, fps: 60, full: true },
    { id: 'bbbbbbbb-2222', title: 'Server bbbbbbbb', playing: 2, max: 10, ping: 30, fps: 61, full: false }] }; },
  servers_pick_smallest: async () => ({ ok: true, id: 'bbbbbbbb-2222' }),
  history_list: async () => ({ items: [{ index: 0, name: 'Obby Sample', users: ['Aren_xiloveyou'], time: '28.11.2026 16:00', job: '', place: '7711635737' }] }),
  history_resolve: async (i) => ({ ok: true, uids: [1], place: '7711635737', job: '', name: 'Obby Sample' }),
  afk_state: async () => ({ running: false, windows: 0, count: 3, last: '16:02:11', next_in: null, error: '', supported: false,
    cfg: { key: 'F15 (harmlos)', mode: 'Hintergrund (empfohlen)', min: 5, max: 10 } }),
  afk_set: async (on) => ({ ok: true }),
  afk_press: async () => ({ ok: false, error: 'Kein Roblox-Fenster gefunden' }),
  gfx_state: async () => ({ enabled: true, active: { fps: 144, shadows: true, msaa: 4 }, custom: '{\\n  "DFIntTaskSchedulerTargetFps": 144\\n}',
    catalog: [
      { id: 'fps', group: 'Leistung', label: 'FPS-Limit', desc: 'Ziel-FPS', type: 'int', default: 144, range: [10, 1000] },
      { id: 'shadows', group: 'Grafik', label: 'Schatten aus', desc: 'Schatten auf 0', type: 'bool', default: true },
      { id: 'msaa', group: 'Grafik', label: 'Kantenglättung (MSAA)', desc: 'Samples', type: 'choice', default: 4, choices: [['Aus (1x)', 1], ['2x', 2], ['4x', 4], ['8x', 8]] } ],
    groups: ['Leistung', 'Grafik'], presets: ['Leistung', 'Ausgewogen'], user_presets: ['Mein Preset'],
    options: { apply_settings: false, fullscreen: false, quality: 0, volume: 100, mouse: 0, fps_cap: 0 },
    quality_labels: ['Auto', '1', '2'], versions: 0 }),
  gfx_save: async (p) => { rec('gfx_save', [p]); return { ok: true }; },
  gfx_apply: async (p) => { rec('gfx_apply', [p]); return { ok: true, versions: 0, count: 0, warning: 'Keine Roblox-Installation gefunden' }; },
  gfx_preset_values: async (n) => ({ ok: true, active: { fps: 120 } }),
  gfx_check: async (t) => ({ ok: true, count: 1 }),
  gfx_read_current: async () => ({ ok: false, error: 'Keine Roblox-Installation gefunden' }),
  pick: async (mode) => ({ ok: true, paths: mode === 'folder' || mode === 'multi' ? ['/tmp/cookies'] : [] }),
  read_text: async () => ({ ok: true, text: '{"A": 1}' }),
  import_preview: async (paths) => ({ ok: true, count: 2, files: 1, skipped: 0, unknown: 1, dpapi: '', rows: [
    { username: 'Imp1', user_id: '7', group: 'Main', source: 'accounts.json' }, { username: '–', user_id: '–', group: '', source: 'u9.cookie' }] }),
  import_diag: async () => ({ ok: true, text: 'Datei x: 120 Byte' }),
  import_run: async () => ({ job: mkJob('import', []) }),
  tools_state: async () => ({ stats: stats(), clients: 0, updates: false, version: '2.12.0', windows: false }),
  settings_schema: async () => ({ categories: schema }),
  settings_values: async () => ({ values: settingsVals }),
  settings_save: async (v) => { rec('settings_save', [v]); return { ok: true, warning: '' }; },
  join_same_server: async () => ({ ok: false, error: 'nicht im Spiel' }),
  presence_refresh: async () => ({ ok: true, ingame: 1 }),
  setup: async (m, pw) => { rec('setup', [m, pw]); return { ok: true }; },
  unlock: async () => ({ ok: true }),
  lock: async () => ({ ok: true }),
  set_password: async () => ({ ok: true }),
  profiles_save: async () => ({ ok: true }),
  profiles_delete: async () => ({ ok: true }),
  set_group: async (u, g) => ({ ok: true }),
  set_notes: async () => ({ ok: true }),
  set_gfx_preset: async () => ({ ok: true }),
  set_account_fps: async () => ({ ok: true }),
  toggle_favorite: async () => ({ ok: true }),
  remove: async () => ({ ok: true, removed: 1 }),
  copy_cookie: async () => ({ ok: true, cookie: 'x' }),
  open_profile: async () => ({ ok: true }),
  add_cookie: async (r) => ({ ok: true, username: 'Neu' }),
  add_via_browser: async () => ({ job: mkJob('browser', []) }),
  tools_open: async () => ({ ok: true }),
};
window.pywebview = { api: new Proxy(api, { get: (t, k) => (k in t ? t[k] : async (...a) => { rec(String(k), a); return { ok: true }; }) }) };
window.dispatchEvent(new Event('pywebviewready'));
`;

const problems = [];
const ok = (cond, text) => { if (!cond) problems.push(text); console.log((cond ? 'ok   ' : 'FAIL ') + text); };

async function newPage(browser, mode) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 });
  const errors = [];
  page.on('pageerror', (e) => errors.push('PAGEERROR ' + e.message));
  // Ladefehler für Profilbilder (roblox.com) gibt es ohne Netz; die Oberfläche blendet sie aus. Alles andere zählt.
  page.on('console', (m) => { if (m.type() === 'error' && !m.text().startsWith('Failed to load resource')) errors.push('CONSOLE ' + m.text()); });
  await page.addInitScript(init.replace(`window.__mode = ${JSON.stringify(MODE)};`, `window.__mode = ${JSON.stringify(mode)};`));
  await page.goto('file://' + ROOT);
  await page.waitForTimeout(350);
  return { page, errors };
}

async function shot(page, name) {
  await page.screenshot({ path: path.join(OUT, name + '.png') });
}

(async () => {
  const browser = await chromium.launch();

  // ---------- Hauptlauf: alle Seiten ----------
  {
    const { page, errors } = await newPage(browser, 'normal');
    await page.click('.account-row[data-uid="1"]');
    await page.keyboard.down('Control'); await page.click('.account-row[data-uid="2"]'); await page.keyboard.up('Control');
    ok(await page.$eval('#btn-start', (b) => !b.disabled), 'Start-Knopf ist nach Auswahl aktiv');
    await page.fill('#account-search', 'luke'); await page.waitForTimeout(300);
    ok((await page.$$('.account-row')).length === 1, 'Suche filtert die Liste');
    await page.fill('#account-search', ''); await page.waitForTimeout(300);

    // Start mit Rückfrage (privater Server) über die Aufgabe
    await page.click('#btn-start');
    await page.waitForFunction(() => document.querySelector('#confirm-modal').open, null, { timeout: 4000 }).catch(() => {});
    ok(await page.evaluate(() => document.querySelector('#confirm-modal').open), 'Rückfrage „Privater Server“ erscheint');
    await shot(page, '01-rueckfrage');
    await page.click('#confirm-ok');
    await page.waitForTimeout(900);
    const answered = await page.evaluate(() => window.__calls.filter((c) => c[0] === 'job_answer').map((c) => c[1][1]));
    ok(answered.length === 1 && answered[0] === true, 'Antwort „Ja“ wird an die Aufgabe geschickt');
    ok(await page.evaluate(() => document.querySelector('#toast-text').textContent.includes('gestartet')), 'Meldung nach dem Start');

    // Kontextmenü
    await page.click('.account-row[data-uid="1"]', { button: 'right' });
    ok(await page.evaluate(() => !document.querySelector('#ctx-menu').classList.contains('hidden')), 'Rechtsklick öffnet das Kontextmenü');
    await page.click('.page-heading h1');
    ok(await page.evaluate(() => document.querySelector('#ctx-menu').classList.contains('hidden')), 'Klick daneben schließt das Kontextmenü');

    await page.click('#btn-check'); await page.waitForTimeout(500);
    ok(await page.evaluate(() => window.__calls.some((c) => c[0] === 'check')), 'Prüfen startet eine Aufgabe');
    await shot(page, '02-konten');

    // Spiele
    await page.click('.nav-item[data-view="games"]'); await page.waitForTimeout(300);
    ok((await page.$$('#game-grid .game-card')).length === 2, 'Spiele: Karten werden angezeigt');
    await page.click('#game-grid .game-card[data-key="7711635737"]');
    await shot(page, '03-spiele');
    await page.click('#game-servers'); await page.waitForTimeout(400);
    ok(await page.evaluate(() => document.querySelector('[data-view="servers"]').classList.contains('active')), '„Server ansehen“ öffnet die Server-Seite');
    ok((await page.$$('#server-grid .server-card')).length === 2, 'Server: Karten nach dem Laden');
    await shot(page, '04-server');
    await page.click('#server-smallest'); await page.waitForTimeout(500);
    if (await page.evaluate(() => document.querySelector('#confirm-modal').open)) { await page.click('#confirm-ok'); await page.waitForTimeout(600); }
    const lastLaunch = await page.evaluate(() => window.__calls.filter((c) => c[0] === 'launch').pop());
    ok(lastLaunch && lastLaunch[1][2] === 'bbbbbbbb-2222', 'Kleinster Server übergibt die Job-ID');

    await page.click('.nav-item[data-view="history"]'); await page.waitForTimeout(300);
    ok((await page.$$('#history-list .history-row')).length === 1, 'Verlauf: Einträge');
    await shot(page, '05-verlauf');

    await page.click('.nav-item[data-view="afk"]'); await page.waitForTimeout(400);
    ok((await page.textContent('#afk-state')) === 'Gestoppt', 'AFK: Zustand');
    await shot(page, '06-afk');

    await page.click('.nav-item[data-view="graphics"]'); await page.waitForTimeout(400);
    ok((await page.$$('#gfx-groups .gfx-row')).length === 3, 'Grafik: Flags');
    await page.click('#gfx-apply'); await page.waitForTimeout(300);
    ok(await page.evaluate(() => window.__calls.some((c) => c[0] === 'gfx_apply')), 'Grafik: Anwenden übergibt die Flags');
    await shot(page, '07-grafik');

    await page.click('.nav-item[data-view="tools"]'); await page.waitForTimeout(300);
    ok((await page.$$('#tool-grid .tile')).length === 14, 'Werkzeuge: 14 Kacheln');
    await shot(page, '08-werkzeuge');

    await page.click('.nav-item[data-view="settings"]'); await page.waitForTimeout(400);
    ok((await page.$$('#settings-cats .settings-cat')).length === 3, 'Einstellungen: Kategorien');
    await page.click('#settings-cats [data-cat="AFK-Modus"]');
    await page.click('#settings-save'); await page.waitForTimeout(400);
    ok(await page.evaluate(() => window.__calls.some((c) => c[0] === 'settings_save')), 'Einstellungen: Speichern übergibt die Werte');
    await shot(page, '09-einstellungen');

    await page.click('.nav-item[data-view="accounts"]'); await page.waitForTimeout(300);
    await page.click('#add-account'); await page.waitForTimeout(150);
    ok(await page.evaluate(() => document.querySelector('#add-chooser').open), 'Konto hinzufügen: Auswahl öffnet sich');
    await page.click('#choose-import'); await page.waitForTimeout(150);
    await page.click('#import-folder'); await page.waitForTimeout(400);
    ok(await page.$eval('#import-start', (b) => !b.disabled), 'Import: Vorschau aktiviert den Start');
    await shot(page, '10-import');
    ok(errors.length === 0, 'Keine Fehler in der Konsole (' + errors.length + ')' + (errors.length ? ': ' + errors.slice(0, 3).join(' | ') : ''));
    await page.close();
  }

  // ---------- Ersteinrichtung ----------
  {
    const { page, errors } = await newPage(browser, 'setup');
    ok(await page.evaluate(() => document.querySelector('#setup-modal').open), 'Ersteinrichtung öffnet sich');
    await shot(page, '11-einrichtung');
    await page.click('#setup-ok'); await page.waitForTimeout(200);
    ok(await page.evaluate(() => window.__calls.some((c) => c[0] === 'setup' && c[1][0] === 'password')), 'Standard ist die Passwortsperre');
    ok(errors.length === 0, 'Einrichtung ohne Fehler');
    await page.close();
  }

  // ---------- Gesperrt ----------
  {
    const { page, errors } = await newPage(browser, 'locked');
    ok(await page.evaluate(() => !document.querySelector('#lock-layer').classList.contains('hidden')), 'Sperrbildschirm erscheint');
    await shot(page, '12-gesperrt');
    ok(errors.length === 0, 'Sperrbildschirm ohne Fehler');
    await page.close();
  }

  await browser.close();
  console.log(problems.length ? `\n${problems.length} Problem(e)` : '\nAlles in Ordnung.');
  process.exit(problems.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
