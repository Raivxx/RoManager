// Dev-Werkzeug: startet webui/index.html in Chromium mit simulierter Brücke (kein Fenster, kein Roblox).
const { chromium } = require('playwright');
const path = require('path');
const ROOT = '/home/claude/robloxaccmanger/webui/index.html';
const SHOT = process.argv[2] || '/tmp/x/e2e/shot.png';

const accounts = [
  { user_id: 1, username: 'Aren_xiloveyou', display_name: 'Aren', group: 'Main', status: 'ok', robux: 0, favorite: false, checked: 0, live: 'offline', activity: '' },
  { user_id: 2, username: 'LukeSch13', display_name: 'Luke', group: 'Alt', status: 'ok', robux: 120, favorite: true, checked: 0, live: 'ingame', activity: 'Obby' },
  { user_id: 3, username: 'ritter536', display_name: 'Ritter', group: '', status: 'expired', robux: 0, favorite: false, checked: 0, live: 'expired', activity: '' },
];
const init = `
window.__calls = [];
const data = ${JSON.stringify(accounts)};
const rec = (name, args) => { window.__calls.push([name, args]); };
window.pywebview = { api: {
  state: async (q, flt, sort, rev) => { rec('state', [q, flt, sort, rev]);
    const list = data.filter(a => !q || a.username.toLowerCase().includes(q.toLowerCase()));
    return { accounts: list, locked: false, groups: [], settings: {default_place_id: '7711635737', default_job_id: '', default_launch_data: '', multi_roblox: false},
      stats: { total: data.length, ok: 2, expired: 1, favorites: 1, ingame: 1, robux: 120 } }; },
  check: async (u) => { rec('check', [u]); return {ok: true, checked: u.length, expired: []}; },
  launch: async (u, p, j, d, ap) => { rec('launch', [u, p, j, d, ap]); return {ok: true, started: ['x']}; },
  copy_cookie: async (u) => { rec('copy_cookie', [u]); return {ok: true, cookie: 'x'}; },
  toggle_favorite: async (u) => { rec('toggle_favorite', [u]); return {ok: true}; },
  remove: async (u) => { rec('remove', [u]); return {ok: true, removed: u.length}; },
  set_group: async (u, g) => { rec('set_group', [u, g]); return {ok: true}; },
  presence_refresh: async () => { rec('presence_refresh', []); return {ok: true, ingame: 1}; },
  open_profile: async (u) => { rec('open_profile', [u]); return {ok: true}; },
  add_cookie: async (r) => { rec('add_cookie', [r]); return {ok: true, username: 'Neu'}; },
  lock: async () => ({ok: true}), unlock: async () => ({ok: true}),
}};
window.dispatchEvent(new Event('pywebviewready'));
`;

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 });
  const errors = [];
  page.on('pageerror', e => errors.push('PAGEERROR ' + e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push('CONSOLE ' + m.text()); });
  await page.addInitScript(init);
  await page.goto('file://' + ROOT);
  await page.waitForTimeout(600);
  // Auswahl: erste Zeile, dann Strg+Klick auf zweite
  await page.click('.account-row[data-uid="1"]');
  await page.keyboard.down('Control'); await page.click('.account-row[data-uid="2"]'); await page.keyboard.up('Control');
  await page.waitForTimeout(200);
  const calls1 = await page.evaluate(() => window.__calls.map(c => c[0]));
  // Suche
  await page.fill('#account-search', 'luke');
  await page.waitForTimeout(400);
  const rowsAfterSearch = await page.$$eval('.account-row', rs => rs.map(r => r.dataset.uid));
  await page.fill('#account-search', '');
  await page.waitForTimeout(400);
  // Prüfen-Knopf
  await page.click('#btn-check');
  await page.waitForTimeout(300);
  // Hinzufügen-Dialog oeffnen
  await page.click('#add-account');
  const dialogOpen = await page.evaluate(() => document.querySelector('#add-modal').open);
  await page.click('#add-cancel');
  await page.screenshot({ path: SHOT });
  const calls = await page.evaluate(() => window.__calls.map(c => c[0]));
  console.log(JSON.stringify({ calls1, rowsAfterSearch, dialogOpen, calls, errors }, null, 1));
  await browser.close();
})().catch(e => { console.error('FAILED', e); process.exit(1); });
