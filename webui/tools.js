/* Werkzeuge (Backup, Import/Export, Roblox steuern, Wartung), Einstellungen und der Import-Dialog. */
(() => {
  "use strict";
  const { $, $$, esc, num, call, toast, askConfirm, askForm, runJob, copyText, state: S, pages, load } = window.RAM;

  const BACKUP_TYPES = ["RAM-Backup (*.ramb)", "Alle Dateien (*.*)"];
  const JSON_TYPES = ["JSON (*.json)", "Alle Dateien (*.*)"];

  /* Datei-Dialog: liefert den ersten Pfad oder null. Fehler werden angezeigt. */
  async function pickPath(mode, types, filename = "") {
    const res = await call("pick", mode, types, filename);
    if (!res.ok) { toast(res.error, "error"); return null; }
    return res.paths.length ? res.paths[0] : null;
  }

  async function askPassword(title, text) {
    const vals = await askForm({ title, text, fields: [{ name: "pw", label: "Passwort", type: "password", required: true }] });
    return vals ? vals.pw : null;
  }

  /* ==================== Werkzeuge ==================== */
  const TILES = [
    { title: "Backup erstellen", desc: "Accounts, Spiele und Profile verschlüsselt sichern (.ramb).", btn: "Öffnen", kind: "primary", fn: backupExport },
    { title: "Backup wiederherstellen", desc: "Eine .ramb-Datei einspielen. Dafür brauchst du das Passwort.", btn: "Öffnen", kind: "quiet", fn: backupImport },
    { title: "Cookies importieren", desc: "Ordner oder Dateien mit Cookies einlesen.", btn: "Öffnen", kind: "quiet", fn: () => openImport() },
    { title: "Accounts als CSV", desc: "Liste ohne Cookies, zum Ansehen in Excel.", btn: "Öffnen", kind: "quiet", fn: csvExport },
    { title: "Einstellungen exportieren", desc: "Alle Einstellungen als JSON – ohne Accounts und Cookies.", btn: "Öffnen", kind: "quiet", fn: settingsExport },
    { title: "Einstellungen importieren", desc: "Eine zuvor exportierte Einstellungsdatei laden.", btn: "Öffnen", kind: "quiet", fn: settingsImport },
    { title: "Roblox schließen", desc: "Alle laufenden Roblox-Clients beenden.", btn: "Öffnen", kind: "danger", fn: killRoblox },
    { title: "Fenster anordnen", desc: "Alle Roblox-Fenster als Raster auf dem Bildschirm verteilen.", btn: "Öffnen", kind: "quiet", fn: tileWindows, winOnly: true },
    { title: "Roblox-Logs löschen", desc: "Entfernt die Log-Dateien des Roblox-Clients.", btn: "Öffnen", kind: "quiet", fn: clearLogs },
    { title: "Datenordner öffnen", desc: "Dort liegen Accounts, Einstellungen und Backups.", btn: "Öffnen", kind: "quiet", fn: () => openTarget("data") },
    { title: "Backups öffnen", desc: "Die automatischen stündlichen Sicherungen.", btn: "Öffnen", kind: "quiet", fn: () => openTarget("backups") },
    { title: "Verlauf leeren", desc: "Löscht die Liste der letzten Starts.", btn: "Öffnen", kind: "quiet", fn: clearHistory },
    { title: "Protokoll öffnen", desc: "Die Log-Datei des Managers.", btn: "Öffnen", kind: "quiet", fn: () => openTarget("log") },
    { title: "Auf Updates prüfen", desc: "Sucht im GitHub-Repo nach einer neueren Version und installiert sie nach Rückfrage.", btn: "Öffnen", kind: "primary", fn: checkUpdate, updatesOnly: true },
  ];

  async function toolsShow() {
    const st = await call("tools_state");
    const s = st.stats;
    $("#tool-stats").innerHTML = [
      ["ACCOUNTS", s.total], ["GÜLTIG", s.ok], ["ABGELAUFEN", s.expired],
      ["ROBUX GESAMT", `R$ ${num(s.robux)}`], ["LAUFENDE CLIENTS", st.clients],
    ].map(([label, value]) => `<article class="stat-card"><div class="stat-top"><span>${label}</span></div><div class="stat-value small">${esc(value)}</div></article>`).join("");
    $("#tool-grid").innerHTML = TILES.map((t, i) => {
      const disabled = (t.winOnly && !st.windows) || (t.updatesOnly && !st.updates);
      const note = t.updatesOnly && !st.updates ? "In dieser Version noch nicht verfügbar." : "";
      const desc = note || t.desc;
      return `<article class="tile panel"><b>${esc(t.title)}</b><p>${esc(desc)}</p>
        <button class="button button-${t.kind}" data-tile="${i}"${disabled ? " disabled" : ""}>${t.btn}</button></article>`;
    }).join("");
  }

  $("#tool-grid").addEventListener("click", (e) => {
    const b = e.target.closest("[data-tile]");
    if (b) TILES[Number(b.dataset.tile)].fn();
  });

  async function backupExport() {
    const path = await pickPath("save", BACKUP_TYPES, "ram-backup.ramb");
    if (!path) return;
    const pw = await askPassword("Backup", "Passwort für das Backup (gut merken!):");
    if (!pw) return;
    const res = await call("backup_export", path, pw);
    toast(res.ok ? "Backup gespeichert" : res.error, res.ok ? "ok" : "error");
  }

  async function backupImport() {
    const path = await pickPath("open", BACKUP_TYPES);
    if (!path) return;
    const pw = await askPassword("Backup", "Passwort des Backups:");
    if (!pw) return;
    const res = await call("backup_import", path, pw);
    if (!res.ok) return toast(res.error, "error", 6000);
    toast(`Backup eingespielt – ${res.new} neue Accounts`);
    load();
  }

  async function csvExport() {
    const path = await pickPath("save", ["CSV (*.csv)"], "accounts.csv");
    if (!path) return;
    const res = await call("csv_export", path);
    toast(res.ok ? "CSV gespeichert (ohne Cookies)" : res.error, res.ok ? "ok" : "error");
  }

  async function settingsExport() {
    const path = await pickPath("save", JSON_TYPES, "ram-einstellungen.json");
    if (!path) return;
    const res = await call("settings_export", path);
    toast(res.ok ? "Einstellungen exportiert" : res.error, res.ok ? "ok" : "error");
  }

  async function settingsImport() {
    const path = await pickPath("open", JSON_TYPES);
    if (!path) return;
    const res = await call("settings_import", path);
    if (!res.ok) return toast(res.error, "error", 6000);
    toast("Einstellungen übernommen");
    load();
    settingsShow();
  }

  async function killRoblox() {
    const ok = await askConfirm("Roblox", "Alle Roblox-Clients jetzt beenden?", "Beenden", "Abbrechen");
    if (!ok) return;
    await call("tools_kill");
    toast("Roblox beendet");
    toolsShow();
  }

  async function tileWindows() {
    const res = await call("tools_tile");
    toast(res.ok ? `${res.count} Fenster angeordnet` : "Keine Roblox-Fenster gefunden (nur Windows)", res.ok ? "ok" : "warn");
  }

  async function clearLogs() {
    const res = await call("tools_clear_logs");
    toast(`${res.count} Log-Dateien gelöscht`);
  }

  async function openTarget(name) {
    const res = await call("tools_open", name);
    if (!res.ok) toast(res.error, "error");
  }

  async function clearHistory() {
    const ok = await askConfirm("Verlauf", "Verlauf wirklich leeren?", "Leeren");
    if (!ok) return;
    await call("history_clear");
    toast("Verlauf geleert");
  }

  async function checkUpdate() {
    const res = await call("update_check");
    if (!res.ok) return toast(res.error, "warn", 6000);
    if (res.current) return toast(`Du hast die aktuelle Version (${res.version})`);
    const ok = await askConfirm("Update verfügbar", `Version ${res.version} ist verfügbar.\n\n${res.notes}\n\nJetzt laden und installieren? Accounts und Einstellungen bleiben erhalten, das Programm startet danach neu.`, "Installieren");
    if (!ok) return;
    const job = await call("update_install");
    if (!job.job) return toast(job.error, "error", 6000);
    const st = await runJob(job.job, { title: "Update" });
    if (st.status !== "done") toast(st.error || "Update abgebrochen", "error", 7000);
  }

  pages.tools = { show: toolsShow };
  window.RAM.openImport = openImport;

  /* ==================== Import-Dialog ==================== */
  const IMPORT_TYPES = ["Kontodateien (*.cookie;*.txt;*.csv;*.json;*.log;*.dat;*.acc;*.session)", "Alle Dateien (*.*)"];
  const IM = { paths: [], rows: 0 };

  function openImport() {
    IM.paths = [];
    $("#import-info").textContent = "Noch keine Datei gewählt.";
    $("#import-table tbody").innerHTML = "";
    $("#import-start").disabled = true;
    $("#import-diag").disabled = true;
    $("#import-modal").showModal();
  }
  async function previewImport(paths) {
    IM.paths = paths;
    const res = await call("import_preview", paths, $("#import-key").value);
    if (!res.ok) return toast(res.error, "error");
    let text = `${res.count} Cookie(s) in ${res.files} Datei(en) gefunden`;
    if (res.skipped) text += ` • ${res.skipped} übersprungen`;
    if (res.unknown) text += ` • ${res.unknown} Datei(en) nicht erkannt`;
    if (res.dpapi && !res.count) text = `Verschlüsselte .cookie-Datei(en) – ${res.dpapi}`;
    $("#import-info").textContent = text;
    $("#import-table tbody").innerHTML = res.rows.map((r) =>
      `<tr><td>${esc(r.username)}</td><td>${esc(r.user_id)}</td><td>${esc(r.group)}</td><td>${esc(r.source)}</td></tr>`).join("");
    $("#import-start").disabled = !res.count;
    $("#import-diag").disabled = !res.unknown;
  }

  $("#import-folder").addEventListener("click", async () => {
    const res = await call("pick", "folder", []);
    if (!res.ok) return toast(res.error, "error");
    if (res.paths.length) previewImport(res.paths);
  });
  $("#import-files").addEventListener("click", async () => {
    const res = await call("pick", "multi", IMPORT_TYPES);
    if (!res.ok) return toast(res.error, "error");
    if (res.paths.length) previewImport(res.paths);
  });
  $("#import-key").addEventListener("change", () => { if (IM.paths.length) previewImport(IM.paths); });
  $("#import-diag").addEventListener("click", async () => {
    const res = await call("import_diag");
    if (await copyText(res.text)) toast("Diagnose kopiert – enthält keine Cookies");
    else toast("Kopieren nicht möglich", "error");
  });
  $("#import-start").addEventListener("click", async () => {
    const check = $("#import-check").checked;
    $("#import-start").disabled = true;
    const res = await call("import_run", check);
    if (!res.job) {
      $("#import-start").disabled = false;
      return toast(res.error, "error");
    }
    const st = await runJob(res.job, { title: "Accounts importieren" });
    if (st.status !== "done") {
      $("#import-start").disabled = false;
      return toast(st.error || "Import abgebrochen", "error");
    }
    const r = st.result;
    $("#import-info").textContent = `Fertig: ${r.new} neu, ${r.updated} aktualisiert, ${r.bad.length} ungültig/abgelaufen`;
    $("#import-table tbody").innerHTML = r.bad.map(([name, why]) =>
      `<tr><td>${esc(name)}</td><td>–</td><td>–</td><td>${esc(why)}</td></tr>`).join("");
    toast(`Import: ${r.new} neu, ${r.updated} aktualisiert, ${r.bad.length} ungültig`, r.bad.length ? "warn" : "ok", 5000);
    load();
  });

  /* ==================== Einstellungen ==================== */
  const CAT_ICONS = { "Allgemein": "⚙", "AFK-Modus": "◷", "Sicherheit": "▣", "Netzwerk": "⌁", "Backup & Daten": "▤", "Protokoll": "≡" };
  const ST = { cats: [], values: {}, draft: {}, current: "" };

  async function settingsShow() {
    const schema = await call("settings_schema");
    const vals = await call("settings_values");
    ST.cats = schema.categories;
    ST.values = vals.values;
    ST.draft = { ...vals.values };
    if (!ST.current || !ST.cats.some((c) => c.title === ST.current)) ST.current = ST.cats[0].title;
    renderSettingsNav();
    renderSettingsBody();
  }

  function renderSettingsNav() {
    $("#settings-cats").innerHTML = ST.cats.map((c) =>
      `<button class="settings-cat${c.title === ST.current ? " active" : ""}" data-cat="${esc(c.title)}">${CAT_ICONS[c.title] || "•"}&nbsp;&nbsp;${esc(c.title)}</button>`).join("");
  }

  function rowHtml(r) {
    const v = ST.draft[r.key];
    let control = "";
    if (r.kind === "bool") control = `<input type="checkbox" class="switch" data-key="${r.key}"${v ? " checked" : ""}>`;
    else if (r.kind === "int") control = `<input class="field-input narrow" type="number" data-key="${r.key}" min="${r.min}" max="${r.max}" value="${esc(v)}">`;
    else if (r.kind === "choice") {
      const opts = r.choices.map(([label, value], i) => `<option value="${i}"${value === v ? " selected" : ""}>${esc(label)}</option>`).join("");
      control = `<select class="narrow" data-key="${r.key}" data-choice="1">${opts}</select>`;
    } else control = `<input class="field-input" type="text" data-key="${r.key}" value="${esc(v ?? "")}">`;
    return `<div class="settings-row panel"><div class="settings-text"><b>${esc(r.label)}</b>${r.hint ? `<small>${esc(r.hint)}</small>` : ""}</div><div class="settings-control">${control}</div></div>`;
  }

  function extrasHtml(title) {
    const btn = (id, label, kind = "quiet") => `<button class="button button-${kind}" id="${id}">${label}</button>`;
    if (title === "Sicherheit") return `<div class="toolbar-row">${btn("set-pw", "Passwort ändern…")}</div>`;
    if (title === "Backup & Daten") return `<div class="toolbar-row">${btn("set-open-backups", "Backup-Ordner öffnen")}${btn("set-open-data", "Datenordner öffnen")}${btn("set-reset", "Alle Einstellungen zurücksetzen", "danger")}</div>`;
    if (title === "AFK-Modus") return `<div class="toolbar-row">${btn("set-press", "Jetzt einmal drücken")}</div>`;
    if (title === "Protokoll") return `<div class="toolbar-row">${btn("set-open-log", "Protokoll öffnen")}</div>`;
    return "";
  }

  function renderSettingsBody() {
    const cat = ST.cats.find((c) => c.title === ST.current);
    if (!cat) return;
    $("#settings-body").innerHTML = `<h2 class="panel-title big">${esc(cat.title)}</h2>` +
      cat.items.map(rowHtml).join("") + extrasHtml(cat.title);
  }

  $("#settings-cats").addEventListener("click", (e) => {
    const b = e.target.closest("[data-cat]");
    if (!b) return;
    ST.current = b.dataset.cat;
    renderSettingsNav();
    renderSettingsBody();
  });

  $("#settings-body").addEventListener("change", (e) => {
    const el = e.target.closest("[data-key]");
    if (!el) return;
    const key = el.dataset.key;
    const row = ST.cats.flatMap((c) => c.items).find((r) => r.key === key);
    if (el.type === "checkbox") ST.draft[key] = el.checked;
    else if (el.dataset.choice) ST.draft[key] = row.choices[Number(el.value)][1];
    else if (row.kind === "int") ST.draft[key] = Number(el.value);
    else ST.draft[key] = el.value;
  });

  $("#settings-body").addEventListener("click", async (e) => {
    const id = e.target.closest("button") && e.target.closest("button").id;
    if (!id) return;
    if (id === "set-pw") {
      const pw = await askPassword("Passwort", "Neues Passwort für die Verschlüsselung (mind. 8 Zeichen):");
      if (!pw) return;
      const res = await call("set_password", pw);
      if (!res.ok) return toast(res.error, "error", 6000);
      ST.draft.use_password = true;
      toast("Passwort gesetzt – „Speichern“ nicht vergessen", "info", 5000);
    }
    if (id === "set-open-backups") openTarget("backups");
    if (id === "set-open-data") openTarget("data");
    if (id === "set-open-log") openTarget("log");
    if (id === "set-press") {
      const res = await call("afk_press");
      res.ok ? toast(`Taste an ${res.windows} Fenster gesendet`) : toast(res.error, "warn");
    }
    if (id === "set-reset") {
      const ok = await askConfirm("Zurücksetzen", "Alle Einstellungen auf Standard setzen?\nAccounts und Cookies bleiben erhalten.", "Zurücksetzen");
      if (!ok) return;
      await call("settings_reset");
      toast("Einstellungen zurückgesetzt");
      load();
      settingsShow();
    }
  });

  async function settingsSave(killMulti = false) {
    const res = await call("settings_save", ST.draft, killMulti);
    if (res.need_password) {
      const pw = await askPassword("Passwort", "Neues Passwort für die Verschlüsselung (mind. 8 Zeichen):");
      if (!pw) {
        ST.draft.use_password = false;
        return settingsSave(killMulti);
      }
      const set = await call("set_password", pw);
      if (!set.ok) return toast(set.error, "error", 6000);
      return settingsSave(killMulti);
    }
    if (res.needs_kill) {
      const ok = await askConfirm("Multi Roblox", `${res.error}\n\nRoblox jetzt schließen und Multi Roblox aktivieren?`, "Schließen und speichern");
      if (!ok) return;
      return settingsSave(true);
    }
    if (!res.ok) return toast(res.error, "error", 6000);
    toast(res.warning ? `Gespeichert – ${res.warning}` : "Einstellungen gespeichert", res.warning ? "warn" : "ok", res.warning ? 6000 : undefined);
    load();
    settingsShow();
  }

  $("#settings-save").addEventListener("click", () => settingsSave(false));
  $("#settings-discard").addEventListener("click", () => {
    toast("Änderungen verworfen", "info", 2000);
    settingsShow();
  });

  pages.settings = { show: settingsShow };
})();
