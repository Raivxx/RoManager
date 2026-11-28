/* Kern der Webansicht: Zustand, Dialoge, Hintergrundaufgaben und die Konten-Seite.
   Spricht nur über window.pywebview.api mit der Python-Brücke (ram/bridge*.py). Die übrigen Seiten
   liegen in pages.js, graphics.js und tools.js und nutzen den gemeinsamen Teil window.RAM. */
(() => {
  "use strict";

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const num = (n) => Number(n || 0).toLocaleString("de-DE");
  const pad = (n) => String(n ?? 0).padStart(2, "0");
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  const ready = new Promise((resolve) => {
    if (window.pywebview && window.pywebview.api) return resolve();
    window.addEventListener("pywebviewready", () => resolve(), { once: true });
  });
  const call = async (name, ...args) => {
    await ready;
    return window.pywebview.api[name](...args);
  };

  /* ---------- gemeinsamer Zustand ---------- */
  const S = {
    accounts: [], stats: {}, settings: {}, prefs: {}, profiles: [], groups: [],
    selected: new Set(), anchor: null, query: "", flt: "Alle", live: "all", sort: "Name", rev: false,
    view: "accounts", locked: false, updates: false, lastActivity: Date.now(), afk: null,
  };

  /* ---------- Meldungen ---------- */
  let toastTimer = null;
  function toast(text, kind = "ok", ms) {
    const el = $("#toast");
    el.className = `toast toast-${kind} show`;
    $("#toast-text").textContent = text;
    clearTimeout(toastTimer);
    const wait = ms || (kind === "warn" || kind === "error" ? 6000 : 3200);
    toastTimer = setTimeout(() => el.classList.remove("show"), wait);
  }

  /* ---------- Ja/Nein-Dialog ---------- */
  function askConfirm(title, text, okLabel = "Bestätigen", cancelLabel = "Abbrechen") {
    return new Promise((resolve) => {
      const dlg = $("#confirm-modal");
      $("#confirm-title").textContent = title;
      $("#confirm-text").textContent = text;
      $("#confirm-ok").textContent = okLabel;
      $("#confirm-cancel").textContent = cancelLabel;
      const done = (v) => { dlg.close(); resolve(v); };
      $("#confirm-ok").onclick = () => done(true);
      $("#confirm-cancel").onclick = () => done(false);
      dlg.oncancel = (e) => { e.preventDefault(); done(false); };
      dlg.showModal();
    });
  }

  /* ---------- Formular-Dialog (Text, Passwort, Auswahl, Notiz) ---------- */
  function askForm({ title, text = "", fields = [], ok = "OK", cancel = "Abbrechen" }) {
    return new Promise((resolve) => {
      const dlg = $("#form-modal");
      const box = $("#form-fields");
      $("#form-title").textContent = title;
      $("#form-text").textContent = text;
      $("#form-text").hidden = !text;
      $("#form-error").textContent = "";
      $("#form-ok").textContent = ok;
      $("#form-cancel").textContent = cancel;
      box.innerHTML = "";
      for (const f of fields) {
        const wrap = document.createElement("label");
        wrap.className = "field-label";
        wrap.innerHTML = `<span>${esc(f.label)}</span>`;
        let el;
        if (f.type === "select") {
          el = document.createElement("select");
          for (const [label, value] of f.options) {
            const o = document.createElement("option");
            o.value = value;
            o.textContent = label;
            if (String(value) === String(f.value ?? "")) o.selected = true;
            el.appendChild(o);
          }
        } else if (f.type === "textarea") {
          el = document.createElement("textarea");
          el.rows = f.rows || 4;
          el.value = f.value ?? "";
        } else {
          el = document.createElement("input");
          el.type = f.type || "text";
          el.value = f.value ?? "";
          el.autocomplete = "off";
          if (f.placeholder) el.placeholder = f.placeholder;
        }
        el.className = "field-input";
        el.name = f.name;
        wrap.appendChild(el);
        box.appendChild(wrap);
      }
      const done = (v) => { dlg.close(); resolve(v); };
      $("#form-card").onsubmit = (e) => {
        e.preventDefault();
        const values = {};
        for (const f of fields) {
          const el = box.querySelector(`[name="${f.name}"]`);
          if (f.required && !String(el.value).trim()) {
            $("#form-error").textContent = `${f.label} fehlt`;
            el.focus();
            return;
          }
          values[f.name] = el.value;
        }
        done(values);
      };
      $("#form-cancel").onclick = () => done(null);
      dlg.oncancel = (e) => { e.preventDefault(); done(null); };
      dlg.showModal();
      const first = box.querySelector("input, select, textarea");
      if (first) first.focus();
    });
  }

  /* ---------- Hintergrundaufgaben mit Fortschrittsanzeige ---------- */
  function progressOpen(title, onCancel) {
    const card = $("#progress");
    $("#progress-title").textContent = title;
    $("#progress-text").textContent = "";
    $("#progress-bar").style.width = "0%";
    $("#progress-cancel").hidden = !onCancel;
    $("#progress-cancel").onclick = () => onCancel && onCancel();
    card.classList.remove("hidden");
    return {
      update(text, pct) {
        $("#progress-text").textContent = text || "";
        $("#progress-bar").style.width = pct == null ? "35%" : `${Math.min(100, pct)}%`;
        $("#progress-bar").classList.toggle("indeterminate", pct == null);
      },
      close() { card.classList.add("hidden"); },
    };
  }

  /* Wartet, bis eine Aufgabe fertig ist. Rückfragen werden als Ja/Nein-Dialog gestellt.
     Gibt den letzten Stand zurück: {status, result, error}. */
  async function runJob(jobId, opts = {}) {
    const card = progressOpen(opts.title || "Bitte warten", () => call("job_cancel", jobId));
    let lastQ = 0;
    try {
      for (;;) {
        const st = await call("job_status", jobId);
        if (!st.ok) return { status: "error", error: st.error };
        card.update(st.text, st.pct);
        if (st.question && st.qid !== lastQ) {
          lastQ = st.qid;
          card.update(st.text, st.pct);
          const yes = await askConfirm(opts.questionTitle || "Rückfrage", st.question, "Ja", "Nein");
          await call("job_answer", jobId, yes);
          continue;
        }
        if (st.status !== "running") return st;
        await sleep(250);
      }
    } finally {
      card.close();
    }
  }

  /* ---------- Zwischenablage ---------- */
  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (_) {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      let ok = false;
      try { ok = document.execCommand("copy"); } catch (_e) { ok = false; }
      ta.remove();
      return ok;
    }
  }

  /* ---------- Daten laden ---------- */
  async function load() {
    const res = await call("state", S.query, S.flt, S.sort, S.rev);
    if (res.setup) return showSetup();
    if (res.locked) return showLock(res.load_error);
    S.locked = false;
    $("#lock-layer").classList.add("hidden");
    S.accounts = res.accounts;
    S.stats = res.stats;
    S.prefs = res.prefs;
    S.profiles = res.profiles;
    S.groups = res.groups;
    S.updates = res.updates;
    if (!S.loaded) {
      S.loaded = true;
      $("#launch-place").value = res.settings.default_place_id || "";
      $("#launch-job").value = res.settings.default_job_id || "";
      $("#launch-data").value = res.settings.default_launch_data || "";
    }
    S.selected = new Set([...S.selected].filter((uid) => S.accounts.some((a) => a.user_id === uid)));
    renderProfiles();
    render();
  }

  function visibleAccounts() {
    return S.accounts.filter((a) => {
      if (S.live === "all") return true;
      if (S.live === "ingame") return a.live === "ingame";
      if (S.live === "online") return a.live === "online" || a.live === "ingame";
      if (S.live === "offline") return a.live === "offline";
      return true;
    });
  }

  /* ---------- Anzeige ---------- */
  const PILL = {
    ingame: ["playing", "Im Spiel"], online: ["", "Online"],
    offline: ["offline", "Offline"], expired: ["expired", "Abgelaufen"],
  };
  const hue = (s) => [...String(s)].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 0);

  function avatar(a, size) {
    const h = hue(a.username);
    const bg = `linear-gradient(135deg, hsl(${h} 55% 45%), hsl(${(h + 40) % 360} 50% 35%))`;
    const initial = esc((a.username || "?").slice(0, 1).toUpperCase());
    return `<span class="${size}" style="background:${bg}">
      <img src="https://www.roblox.com/headshot-thumbnail/image?userId=${Number(a.user_id)}&width=150&height=150&format=png"
           alt="" onerror="this.remove()"><span class="av-initial">${initial}</span></span>`;
  }

  function pillHtml(live) {
    const [cls, label] = PILL[live] || PILL.offline;
    return `<span class="status-pill ${cls}"><i class="tiny-dot"></i>${label}</span>`;
  }

  function relTime(ts) {
    if (!ts) return "";
    const m = Math.round((Date.now() / 1000 - ts) / 60);
    if (m < 1) return "gerade eben";
    if (m < 60) return `vor ${m} Min.`;
    if (m < 1440) return `vor ${Math.round(m / 60)} Std.`;
    return `vor ${Math.round(m / 1440)} Tg.`;
  }

  function rowHtml(a) {
    const sel = S.selected.has(a.user_id) ? " selected" : "";
    return `<div class="account-row${sel}" data-uid="${Number(a.user_id)}" role="option" aria-selected="${!!sel}">
      <div class="account-identity">
        ${avatar(a, "account-avatar")}
        <div class="account-name-wrap">
          <span class="account-name">${a.favorite ? '<span class="favorite-star">★</span>' : ""}${esc(a.username)}</span>
          <span class="account-sub">${esc(a.group || a.display_name || "")}${a.notes ? " · " + esc(a.notes) : ""}</span>
        </div>
      </div>
      <div>${pillHtml(a.live)}</div>
      <div class="robux"><i></i>${num(a.robux)}</div>
      <div class="last-active">${esc(a.activity || "–")}<small>${a.checked ? relTime(a.checked) : ""}</small></div>
      <div class="row-more"><svg class="icon"><use href="#i-more"/></svg></div>
    </div>`;
  }

  function render() {
    const st = S.stats || {};
    $("#stat-total").textContent = pad(st.total);
    $("#stat-ok").textContent = pad(st.ok);
    $("#stat-ingame").textContent = pad(st.ingame);
    $("#stat-fav").textContent = pad(st.favorites);
    $("#heading-count").textContent = pad(st.total);
    $("#nav-count").textContent = st.total ?? 0;
    $("#pill-count").textContent = `${st.total ?? 0} Profile`;
    $("#side-stat").textContent = `${st.total ?? 0} Konten, ${st.ok ?? 0} gültig, ${st.expired ?? 0} abgelaufen`;
    $("#side-live").textContent = `${st.ingame ?? 0} im Spiel`;
    $("#sort-arrow").textContent = S.rev ? "↓" : "↑";
    const list = visibleAccounts();
    $("#account-list").innerHTML = list.map(rowHtml).join("");
    const empty = $("#list-empty");
    if (!S.accounts.length) {
      empty.innerHTML = "<b>Noch keine Konten</b>Füge ein Konto hinzu, dann erscheint es hier.";
      empty.classList.remove("hidden");
    } else if (!list.length) {
      empty.innerHTML = "<b>Keine Treffer</b>Passe Suche oder Filter an.";
      empty.classList.remove("hidden");
    } else {
      empty.classList.add("hidden");
    }
    renderDetail();
    renderSelectionButtons();
  }

  function renderSelectionButtons() {
    const n = S.selected.size;
    ["#btn-start", "#btn-check", "#btn-fav", "#btn-remove"].forEach((id) => {
      const b = $(id);
      if (b) b.disabled = n === 0;
    });
  }

  function renderProfiles() {
    const sel = $("#profile-select");
    const current = sel.value;
    sel.innerHTML = `<option value="">Profil wählen …</option>` +
      S.profiles.map((p) => `<option value="${esc(p.name)}">${esc(p.name)}</option>`).join("");
    sel.value = S.profiles.some((p) => p.name === current) ? current : "";
  }

  function renderDetail() {
    const panel = $("#detail-body");
    const sel = S.accounts.filter((a) => S.selected.has(a.user_id));
    if (!sel.length) {
      panel.innerHTML = `<div class="detail-empty">
        <span class="empty-orbit"><svg class="icon"><use href="#i-grid"/></svg></span>
        <b>Wähle ein Konto</b>
        <p>Klicke auf einen Account. Mit Strg oder Umschalt wählst du mehrere aus.</p></div>`;
      return;
    }
    if (sel.length > 1) {
      const robux = sel.reduce((s, a) => s + (a.robux || 0), 0);
      panel.innerHTML = `<div class="detail-head">
          <h2>${sel.length} Konten gewählt</h2>
          <p class="detail-handle">Robux gesamt: ${num(robux)}</p>
        </div>
        <div class="detail-section"><div class="detail-actions">
          <button class="button button-quiet" data-act="group">Gruppe…</button>
          <button class="button button-quiet" data-act="note">Notiz…</button>
          <button class="button button-quiet" data-act="preset">Preset…</button>
          <button class="button button-quiet" data-act="fps">FPS…</button>
        </div></div>
        ${launchSection()}`;
      return;
    }
    const a = sel[0];
    panel.innerHTML = `
      <div class="detail-cover"><div class="detail-top"><span class="detail-label">KONTO</span></div></div>
      <div class="detail-head">
        ${avatar(a, "detail-avatar")}
        <div class="detail-name-line"><h2>${esc(a.username)}</h2>${a.favorite ? '<span class="favorite-star">★</span>' : ""}</div>
        <div class="detail-handle">${esc(a.display_name || "")} · ID ${Number(a.user_id)}</div>
        <div style="margin-top:9px">${pillHtml(a.live)}</div>
        <div class="detail-actions">
          <button class="button button-quiet" data-act="fav">${a.favorite ? "Favorit entfernen" : "Favorit"}</button>
          <button class="button button-quiet" data-act="check">Prüfen</button>
          <button class="button button-quiet" data-act="profile">Profil</button>
        </div>
      </div>
      <div class="detail-section">
        <div class="detail-stats">
          <div class="detail-stat"><small>Robux</small><b class="gold">${num(a.robux)}</b></div>
          <div class="detail-stat"><small>Status</small><b>${a.status === "expired" ? "Abgelaufen" : "Gültig"}</b></div>
          <div class="detail-stat"><small>Gruppe</small><b>${esc(a.group || "–")}</b></div>
          <div class="detail-stat"><small>Geprüft</small><b>${a.checked ? relTime(a.checked) : "–"}</b></div>
        </div>
      </div>
      <div class="detail-section">
        <div class="detail-section-head"><span>NOTIZ UND EINSTELLUNGEN</span></div>
        <div class="detail-actions">
          <button class="button button-quiet" data-act="note">${a.notes ? "Notiz ändern" : "Notiz"}</button>
          <button class="button button-quiet" data-act="preset">Preset: ${esc(a.gfx_preset || "global")}</button>
          <button class="button button-quiet" data-act="fps">FPS: ${a.fps == null ? "global" : a.fps}</button>
        </div>
        ${a.notes ? `<p class="detail-note">${esc(a.notes)}</p>` : ""}
      </div>
      <div class="detail-section">
        <div class="detail-section-head"><span>GRUPPE</span></div>
        <input class="field-input" id="group-input" value="${esc(a.group || "")}" placeholder="z. B. Main, Alt oder Trading">
      </div>
      <div class="detail-section">
        <div class="detail-section-head"><span>AKTIONEN</span></div>
        <div class="detail-actions">
          <button class="button button-quiet" data-act="copy">Cookie kopieren</button>
          <button class="button button-danger" data-act="remove">Entfernen</button>
        </div>
      </div>
      ${launchSection()}`;
    const gi = $("#group-input");
    if (gi) gi.addEventListener("change", async () => {
      await call("set_group", [a.user_id], gi.value);
      toast("Gruppe gespeichert");
      load();
    });
  }

  function launchSection() {
    return `<div class="detail-section">
      <div class="detail-section-head"><span>SPIEL STARTEN</span></div>
      <p class="detail-handle">Die Felder unten im Startbereich gelten für alle gewählten Konten.</p>
      <button class="button button-primary" style="width:100%;margin-top:10px" data-act="start">Starten</button>
    </div>`;
  }

  /* ---------- Auswahl ---------- */
  function onRowClick(e) {
    const row = e.target.closest(".account-row");
    if (!row) return;
    const uid = Number(row.dataset.uid);
    const list = visibleAccounts().map((a) => a.user_id);
    if (e.shiftKey && S.anchor !== null) {
      const from = list.indexOf(S.anchor), to = list.indexOf(uid);
      const [lo, hi] = from < to ? [from, to] : [to, from];
      S.selected = new Set(list.slice(lo, hi + 1));
    } else if (e.ctrlKey || e.metaKey) {
      S.selected.has(uid) ? S.selected.delete(uid) : S.selected.add(uid);
      S.anchor = uid;
    } else {
      S.selected = new Set([uid]);
      S.anchor = uid;
    }
    render();
  }

  function onRowDouble(e) {
    const row = e.target.closest(".account-row");
    if (!row) return;
    const action = S.prefs.dblclick_action || "Beitreten";
    if (action === "Beitreten") startAccounts(selUids());
    if (action === "Profil öffnen") call("open_profile", Number(row.dataset.uid));
  }

  function onRowContext(e) {
    const row = e.target.closest(".account-row");
    if (!row) return;
    e.preventDefault();
    const uid = Number(row.dataset.uid);
    if (!S.selected.has(uid)) {
      S.selected = new Set([uid]);
      S.anchor = uid;
      render();
    }
    const one = selUids()[0];
    showCtx(e.clientX, e.clientY, [
      { label: "Starten", fn: () => startAccounts(selUids()) },
      { label: "Favorit umschalten", fn: () => call("toggle_favorite", selUids()).then(load) },
      { label: "Prüfen", fn: () => checkAccounts(selUids()) },
      { label: "Profil öffnen", fn: () => call("open_profile", one) },
      { label: "Zum gleichen Server", fn: () => joinSameServer(one) },
      { sep: true },
      { label: "Cookie kopieren", fn: () => copyCookie(one) },
      { label: "Gruppe…", fn: () => editGroup() },
      { label: "Notiz bearbeiten…", fn: () => editNote() },
      { label: "Grafik-Preset…", fn: () => editPreset() },
      { label: "FPS-Limit…", fn: () => editFps() },
      { sep: true },
      { label: "Entfernen", fn: () => removeAccounts(selUids()), danger: true },
    ]);
  }

  function showCtx(x, y, items) {
    const menu = $("#ctx-menu");
    menu.innerHTML = items.map((it, i) => it.sep
      ? `<div class="ctx-sep"></div>`
      : `<button class="ctx-item${it.danger ? " danger" : ""}" data-i="${i}" role="menuitem">${esc(it.label)}</button>`).join("");
    menu.classList.remove("hidden");
    const w = menu.offsetWidth, h = menu.offsetHeight;
    menu.style.left = `${Math.min(x, window.innerWidth - w - 8)}px`;
    menu.style.top = `${Math.min(y, window.innerHeight - h - 8)}px`;
    menu.onclick = (e) => {
      const btn = e.target.closest(".ctx-item");
      if (!btn) return;
      hideCtx();
      items[Number(btn.dataset.i)].fn();
    };
  }
  function hideCtx() { $("#ctx-menu").classList.add("hidden"); }

  const selUids = () => [...S.selected];

  /* ---------- Starten ---------- */
  function launchFields() {
    return { place: $("#launch-place").value.trim(), job: $("#launch-job").value.trim(), data: $("#launch-data").value.trim() };
  }

  /* Startet Accounts mit einer Vorgabe {place, job, data, name}. Ohne Vorgabe: die Felder im Startbereich. */
  async function startAccounts(uids, spec) {
    if (!uids.length) return toast("Bitte zuerst einen Account auswählen", "warn");
    const f = spec || launchFields();
    const args = [f.place || "", f.job || "", f.data || "", false, f.name || ""];
    let res = await call("launch", uids, ...args);
    if (res.needs_kill) {
      const ok = await askConfirm("Multi Roblox", `${res.error}\n\nRoblox jetzt schließen und Multi Roblox aktivieren?`, "Schließen und starten");
      if (!ok) return;
      res = await call("launch", uids, f.place || "", f.job || "", f.data || "", true, f.name || "");
    }
    if (!res.job) return toast(res.error || "Start nicht möglich", "error", 6000);
    const st = await runJob(res.job, { title: "Accounts starten", questionTitle: "Privater Server" });
    finishLaunch(st);
    load();
    return st;
  }

  function finishLaunch(st) {
    if (st.status === "error") return toast(st.error || "Fehler beim Starten", "error", 7000);
    if (st.status === "cancelled") return toast("Start abgebrochen", "warn");
    const r = st.result || {};
    const n = (r.started || []).length;
    if (r.error) return toast(`${n} gestartet – dann Fehler: ${r.error}`, "error", 7000);
    toast(n ? `${n} Account(s) gestartet` + (r.notes && r.notes.length ? ` – ${r.notes[0]}` : "") : "Nichts gestartet",
          r.notes && r.notes.length ? "warn" : "ok", r.notes && r.notes.length ? 6000 : undefined);
  }

  async function joinSameServer(uid) {
    const others = selUids().filter((u) => u !== uid);
    if (!others.length) return toast("Markiere mehrere Accounts – der Rechtsklick-Account gibt den Server vor", "warn", 5000);
    const res = await call("join_same_server", uid);
    if (!res.ok) return toast(res.error, "warn", 5000);
    startAccounts(others, { place: res.place, job: res.job, data: "", name: res.where || "" });
  }

  async function checkAccounts(uids) {
    if (!uids.length) return;
    const res = await call("check", uids);
    if (!res.job) return toast(res.error || "Prüfung nicht möglich", "error");
    const st = await runJob(res.job, { title: "Accounts prüfen" });
    if (st.status !== "done") return toast(st.error || "Prüfung abgebrochen", "warn");
    const r = st.result;
    if (r.expired.length) toast(`${r.expired.length} abgelaufen: ${r.expired.slice(0, 4).join(", ")}`, "warn", 6000);
    else toast(`${r.checked} Account(s) geprüft, alle gültig`);
    load();
  }

  async function copyCookie(uid) {
    if (!uid) return;
    if (S.prefs.confirm_cookie_copy) {
      const ok = await askConfirm("Cookie kopieren", "Das Cookie in die Zwischenablage legen?\n\nWer es hat, kann sich als dieser Account anmelden.", "Kopieren");
      if (!ok) return;
    }
    const res = await call("copy_cookie", uid);
    if (!res.ok) return toast(res.error, "error");
    if (!(await copyText(res.cookie))) return toast("Kopieren nicht möglich", "error");
    const secs = Number(S.prefs.clipboard_clear || 0);
    if (secs > 0) setTimeout(() => copyText(" ").catch(() => {}), secs * 1000);
    toast(`Cookie kopiert – niemals weitergeben!${secs ? ` Zwischenablage wird in ${secs} Sek. geleert.` : ""}`, "warn", 5000);
  }

  async function removeAccounts(uids) {
    if (!uids.length) return;
    if (S.prefs.confirm_delete) {
      const ok = await askConfirm("Entfernen", `${uids.length} Account(s) aus der Liste entfernen?`, "Entfernen");
      if (!ok) return;
    }
    const res = await call("remove", uids);
    S.selected.clear();
    toast(`${res.removed} Account(s) entfernt`);
    load();
  }

  async function editGroup() {
    const first = S.accounts.find((a) => S.selected.has(a.user_id));
    const vals = await askForm({ title: "Gruppe", text: "Gruppenname für die gewählten Accounts (leer = keine Gruppe).",
      fields: [{ name: "group", label: "Gruppe", value: first?.group || "", placeholder: "z. B. Main" }] });
    if (!vals) return;
    await call("set_group", selUids(), vals.group);
    toast("Gruppe gespeichert");
    load();
  }

  async function editNote() {
    const first = S.accounts.find((a) => S.selected.has(a.user_id));
    const vals = await askForm({ title: "Notiz", fields: [{ name: "notes", label: "Notiz", type: "textarea", rows: 3, value: first?.notes || "" }] });
    if (!vals) return;
    await call("set_notes", selUids(), vals.notes);
    toast("Notiz gespeichert");
    load();
  }

  async function editPreset() {
    const gfx = await call("gfx_state");
    const options = [["(global – Einstellungen der Grafik-Seite)", ""]]
      .concat(gfx.presets.map((p) => [p, p]), gfx.user_presets.map((p) => [p, p]));
    const first = S.accounts.find((a) => S.selected.has(a.user_id));
    const vals = await askForm({ title: "Grafik-Preset", text: "Preset für die gewählten Accounts.",
      fields: [{ name: "preset", label: "Preset", type: "select", options, value: first?.gfx_preset || "" }] });
    if (!vals) return;
    const res = await call("set_gfx_preset", selUids(), vals.preset);
    if (!res.ok) return toast(res.error, "error");
    toast("Preset gespeichert");
    load();
  }

  async function editFps() {
    const first = S.accounts.find((a) => S.selected.has(a.user_id));
    const vals = await askForm({ title: "FPS-Limit", text: "Für diese Accounts. 0 = unbegrenzt, leer = globale Einstellung.",
      fields: [{ name: "fps", label: "FPS-Limit", type: "number", value: first?.fps ?? "", placeholder: "z. B. 144" }] });
    if (!vals) return;
    const res = await call("set_account_fps", selUids(), vals.fps);
    if (!res.ok) return toast(res.error, "error");
    toast("FPS-Limit gespeichert");
    load();
  }

  function onDetailClick(e) {
    const btn = e.target.closest("[data-act]");
    if (!btn || btn.disabled) return;
    const uids = selUids();
    if (!uids.length) return;
    const act = btn.dataset.act;
    if (act === "start") startAccounts(uids);
    if (act === "check") checkAccounts(uids);
    if (act === "fav") call("toggle_favorite", uids).then(load);
    if (act === "profile") call("open_profile", uids[0]);
    if (act === "copy") copyCookie(uids[0]);
    if (act === "remove") removeAccounts(uids);
    if (act === "group") editGroup();
    if (act === "note") editNote();
    if (act === "preset") editPreset();
    if (act === "fps") editFps();
  }

  /* ---------- Hinzufügen ---------- */
  function openAddChooser() { $("#add-chooser").showModal(); }

  function openAddCookie() {
    $("#add-error").textContent = "";
    $("#add-cookie").value = "";
    $("#add-modal").showModal();
    $("#add-cookie").focus();
  }

  async function submitAdd(e) {
    e.preventDefault();
    const raw = $("#add-cookie").value.trim();
    if (!raw) return ($("#add-error").textContent = "Bitte ein Cookie einfügen.");
    const btn = $("#add-submit");
    btn.disabled = true;
    toast("Prüfe Cookie…", "info", 2000);
    const res = await call("add_cookie", raw);
    btn.disabled = false;
    if (!res.ok) return ($("#add-error").textContent = res.error);
    $("#add-modal").close();
    toast(`${res.username} hinzugefügt`);
    load();
  }

  async function addViaBrowser() {
    $("#add-chooser").close();
    const res = await call("add_via_browser");
    if (!res.job) return toast(res.error || "Browser-Login nicht möglich", "error");
    const st = await runJob(res.job, { title: "Browser-Login" });
    if (st.status === "cancelled") return toast("Browser-Login abgebrochen", "warn");
    if (st.status !== "done") {
      if (st.error && st.error !== "Abgebrochen") toast(st.error, "error", 8000);
      return;
    }
    toast(`${st.result.username} hinzugefügt`);
    load();
  }

  /* ---------- Ersteinrichtung und Sperre ---------- */
  function showSetup() {
    const dlg = $("#setup-modal");
    const sync = () => {
      const pw = $("input[name=setup-mode]:checked").value === "password";
      $("#setup-pw").hidden = !pw;
    };
    $$("input[name=setup-mode]").forEach((r) => { r.onchange = sync; });
    sync();
    $("#setup-form").onsubmit = async (e) => {
      e.preventDefault();
      const mode = $("input[name=setup-mode]:checked").value;
      const a = $("#setup-pw1").value, b = $("#setup-pw2").value;
      if (mode === "password" && a !== b) return ($("#setup-error").textContent = "Die beiden Passwörter stimmen nicht überein.");
      const res = await call("setup", mode, mode === "password" ? a : "");
      if (!res.ok) return ($("#setup-error").textContent = res.error);
      dlg.close();
      load();
    };
    dlg.oncancel = (e) => e.preventDefault();
    if (!dlg.open) dlg.showModal();
  }

  function showLock(loadError) {
    S.locked = true;
    $("#lock-layer").classList.remove("hidden");
    $("#lock-error").textContent = loadError || "";
    $("#lock-pw").focus();
  }

  async function unlock(e) {
    e.preventDefault();
    const res = await call("unlock", $("#lock-pw").value);
    if (!res.ok) return ($("#lock-error").textContent = res.error);
    $("#lock-pw").value = "";
    $("#lock-error").textContent = "";
    load();
  }

  async function lockNow() {
    const res = await call("lock");
    if (!res.ok) return toast(res.error, "warn");
    load();
  }

  function checkIdle() {
    const mins = Number(S.prefs.lock_minutes || 0);
    if (!mins || !S.prefs.use_password || S.locked) return;
    if (Date.now() - S.lastActivity >= mins * 60000) lockNow();
  }

  /* ---------- Navigation ---------- */
  const TITLES = {
    accounts: "Konten", games: "Spiele", servers: "Server", history: "Verlauf",
    afk: "AFK-Modus", graphics: "Grafik", tools: "Werkzeuge", settings: "Einstellungen",
  };
  const VIEWS = ["accounts", "games", "servers", "history", "afk", "graphics", "tools", "settings"];

  function setView(name) {
    if (!VIEWS.includes(name)) name = "accounts";
    S.view = name;
    $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
    $$(".view").forEach((v) => v.classList.toggle("active", v.dataset.view === name));
    $("#crumb-current").textContent = TITLES[name] || name;
    hideCtx();
    if (name === "accounts") load();
    const page = RAM.pages[name];
    if (page && page.show) page.show();
  }

  /* ---------- AFK-Anzeige in der Kopfzeile (alle 2 Sekunden) ---------- */
  async function pollAfk() {
    if (S.locked) return;
    try {
      const st = await call("afk_state");
      S.afk = st;
      $("#afk-badge").classList.toggle("hidden", !st.running);
      if (st.running) {
        const left = st.next_in != null ? ` · nächster Druck in ${Math.floor(st.next_in / 60)}:${pad(st.next_in % 60)}` : "";
        $("#afk-badge-text").textContent = `AFK aktiv, ${st.windows} Fenster${left}`;
      }
      if (S.view === "afk" && RAM.pages.afk) RAM.pages.afk.render(st);
    } catch (_) { /* Brücke noch nicht bereit */ }
  }

  /* ---------- Gemeinsamer Teil für die anderen Dateien ---------- */
  const RAM = window.RAM = {
    $, $$, esc, num, pad, sleep, call, toast, askConfirm, askForm, runJob, progressOpen, copyText,
    state: S, pages: {}, load, render, setView, selUids, startAccounts, finishLaunch, launchFields,
    relTime, openAddChooser, showCtx, hideCtx, lockNow,
  };

  /* ---------- Verdrahtung ---------- */
  function bind() {
    $$(".nav-item").forEach((b) => b.addEventListener("click", () => setView(b.dataset.view)));
    $$("[data-goto]").forEach((b) => b.addEventListener("click", () => setView(b.dataset.goto)));
    $$("[data-close]").forEach((b) => b.addEventListener("click", () => $("#" + b.dataset.close).close()));
    $("#account-list").addEventListener("click", onRowClick);
    $("#account-list").addEventListener("dblclick", onRowDouble);
    $("#account-list").addEventListener("contextmenu", onRowContext);
    $("#detail-body").addEventListener("click", onDetailClick);
    document.addEventListener("click", (e) => { if (!e.target.closest(".ctx-menu")) hideCtx(); });
    $("#global-search").addEventListener("input", (e) => { $("#account-search").value = e.target.value; S.query = e.target.value; load(); });
    let t = null;
    $("#account-search").addEventListener("input", (e) => {
      S.query = e.target.value;
      clearTimeout(t);
      t = setTimeout(load, 150);
    });
    $("#status-filter").addEventListener("change", (e) => {
      const v = e.target.value;
      S.flt = v === "Favoriten" || v === "Abgelaufen" ? v : "Alle";
      S.live = ["ingame", "online", "offline"].includes(v) ? v : "all";
      load();
    });
    $("#sort-select").addEventListener("change", (e) => { S.sort = e.target.value; load(); });
    $("#sort-button").addEventListener("click", () => { S.rev = !S.rev; load(); });
    $("#add-account").addEventListener("click", openAddChooser);
    $("#choose-browser").addEventListener("click", addViaBrowser);
    $("#choose-cookie").addEventListener("click", () => { $("#add-chooser").close(); openAddCookie(); });
    $("#choose-import").addEventListener("click", () => { $("#add-chooser").close(); RAM.openImport(); });
    $("#add-form").addEventListener("submit", submitAdd);
    $("#lock-now").addEventListener("click", lockNow);
    $("#lock-form").addEventListener("submit", unlock);
    $("#btn-start").addEventListener("click", () => selUids().length && startAccounts(selUids()));
    $("#btn-start-all").addEventListener("click", () => {
      const uids = S.accounts.filter((a) => a.live !== "expired").map((a) => a.user_id);
      if (!uids.length) return toast("Keine gültigen Accounts", "warn");
      startAccounts(uids);
    });
    $("#btn-check").addEventListener("click", () => selUids().length && checkAccounts(selUids()));
    $("#btn-fav").addEventListener("click", () => selUids().length && call("toggle_favorite", selUids()).then(load));
    $("#btn-remove").addEventListener("click", () => selUids().length && removeAccounts(selUids()));
    $("#refresh-status").addEventListener("click", async () => {
      const res = await call("presence_refresh");
      if (!res.ok) return toast(res.error, "error");
      toast(`${res.ingame} Account(s) im Spiel`);
      load();
    });
    $("#profile-select").addEventListener("change", (e) => {
      const p = S.profiles.find((x) => x.name === e.target.value);
      if (!p) return;
      $("#launch-place").value = p.place;
      $("#launch-job").value = p.job;
      $("#launch-data").value = p.data;
    });
    $("#profile-save").addEventListener("click", async () => {
      const f = launchFields();
      const vals = await askForm({ title: "Profil speichern", text: "Place-ID, Job-ID und Data werden unter diesem Namen gespeichert.",
        fields: [{ name: "name", label: "Name des Profils", required: true, value: $("#profile-select").value }] });
      if (!vals) return;
      const res = await call("profiles_save", vals.name, f.place, f.job, f.data);
      if (!res.ok) return toast(res.error, "error");
      toast(`Profil „${vals.name.trim()}“ gespeichert`);
      load();
    });
    $("#profile-delete").addEventListener("click", async () => {
      const name = $("#profile-select").value;
      if (!name) return toast("Bitte zuerst ein Profil wählen", "warn");
      const ok = await askConfirm("Profil löschen", `Profil „${name}“ löschen?`, "Löschen");
      if (!ok) return;
      await call("profiles_delete", name);
      load();
    });

    document.addEventListener("keydown", (e) => {
      const typing = e.target.closest && e.target.closest("input, textarea, select");
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a" && S.view === "accounts" && !typing) {
        e.preventDefault();
        S.selected = new Set(visibleAccounts().map((a) => a.user_id));
        render();
      }
      if (/^[1-7]$/.test(e.key) && (e.ctrlKey || e.metaKey)) { e.preventDefault(); setView(VIEWS[Number(e.key) - 1]); }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f") { e.preventDefault(); setView("accounts"); $("#account-search").focus(); }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "n") { e.preventDefault(); openAddChooser(); }
      if (e.key === "Escape") {
        hideCtx();
        if (S.selected.size && S.view === "accounts" && !typing) { S.selected.clear(); render(); }
      }
      const onPage = e.target === document.body || (e.target.closest && e.target.closest("#account-list"));
      if (S.view === "accounts" && onPage) {
        if (e.key === "Enter" && S.selected.size) startAccounts(selUids());
        if (e.key === "Delete" && S.selected.size) removeAccounts(selUids());
        if (e.key === "F5") { e.preventDefault(); selUids().length && checkAccounts(selUids()); }
      }
    });
    ["mousemove", "keydown", "mousedown", "wheel"].forEach((ev) =>
      document.addEventListener(ev, () => { S.lastActivity = Date.now(); }, { passive: true }));
    setInterval(checkIdle, 15000);
    setInterval(pollAfk, 2000);
  }

  bind();
  ready.then(async () => {
    await load();
    if (S.locked || $("#setup-modal").open) return;
    setView(S.prefs.start_page || "accounts");
    pollAfk();
  });
})();
