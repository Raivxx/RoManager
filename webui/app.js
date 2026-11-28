/* Oberfläche der Webansicht. Spricht nur über window.pywebview.api mit der Python-Brücke (ram/bridge.py). */
(() => {
  "use strict";

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const num = (n) => Number(n || 0).toLocaleString("de-DE");
  const pad = (n) => String(n ?? 0).padStart(2, "0");

  const ready = new Promise((resolve) => {
    if (window.pywebview && window.pywebview.api) return resolve();
    window.addEventListener("pywebviewready", () => resolve(), { once: true });
  });
  const call = async (name, ...args) => {
    await ready;
    return window.pywebview.api[name](...args);
  };

  const S = {
    accounts: [], stats: {}, settings: {}, selected: new Set(), anchor: null,
    query: "", flt: "Alle", live: "all", sort: "Name", rev: false,
    view: "accounts", locked: false, loadedSettings: false,
  };

  /* ---------- Meldungen ---------- */
  let toastTimer = null;
  function toast(text, kind = "ok") {
    const el = $("#toast");
    el.className = `toast toast-${kind} show`;
    $("#toast-text").textContent = text;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), kind === "warn" ? 6000 : 3200);
  }

  function askConfirm(title, text, okLabel = "Bestätigen") {
    return new Promise((resolve) => {
      const dlg = $("#confirm-modal");
      $("#confirm-title").textContent = title;
      $("#confirm-text").textContent = text;
      $("#confirm-ok").textContent = okLabel;
      const done = (v) => { dlg.close(); resolve(v); };
      $("#confirm-ok").onclick = () => done(true);
      $("#confirm-cancel").onclick = () => done(false);
      dlg.oncancel = (e) => { e.preventDefault(); done(false); };
      dlg.showModal();
    });
  }

  /* ---------- Daten laden ---------- */
  async function load() {
    const res = await call("state", S.query, S.flt, S.sort, S.rev);
    if (res.locked) return showLock();
    S.locked = false;
    $("#lock-layer").classList.add("hidden");
    S.accounts = res.accounts;
    S.stats = res.stats;
    if (!S.loadedSettings) {
      S.settings = res.settings;
      $("#launch-place").value = res.settings.default_place_id || "";
      $("#launch-job").value = res.settings.default_job_id || "";
      $("#launch-data").value = res.settings.default_launch_data || "";
      S.loadedSettings = true;
    }
    S.selected = new Set([...S.selected].filter((uid) => S.accounts.some((a) => a.user_id === uid)));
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

  function rowHtml(a) {
    const sel = S.selected.has(a.user_id) ? " selected" : "";
    return `<div class="account-row${sel}" data-uid="${Number(a.user_id)}" role="option" aria-selected="${!!sel}">
      <div class="account-identity">
        ${avatar(a, "account-avatar")}
        <div class="account-name-wrap">
          <span class="account-name">${a.favorite ? '<span class="favorite-star">★</span>' : ""}${esc(a.username)}</span>
          <span class="account-sub">${esc(a.group || a.display_name || "")}</span>
        </div>
      </div>
      <div>${pillHtml(a.live)}</div>
      <div class="robux"><i></i>${num(a.robux)}</div>
      <div class="last-active">${esc(a.activity || "–")}<small>${a.checked ? relTime(a.checked) : ""}</small></div>
      <div class="row-more"><svg class="icon"><use href="#i-more"/></svg></div>
    </div>`;
  }

  function relTime(ts) {
    const m = Math.round((Date.now() / 1000 - ts) / 60);
    if (m < 1) return "gerade eben";
    if (m < 60) return `vor ${m} Min.`;
    if (m < 1440) return `vor ${Math.round(m / 60)} Std.`;
    return `vor ${Math.round(m / 1440)} Tg.`;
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
    const list = visibleAccounts();
    $("#account-list").innerHTML = list.map(rowHtml).join("");
    const empty = $("#list-empty");
    if (!S.accounts.length) {
      empty.innerHTML = "<b>Noch keine Konten</b>Füge ein Cookie hinzu, dann erscheint das Konto hier.";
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
    const detailStart = $("#btn-start-detail");
    if (detailStart) detailStart.disabled = n === 0;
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
      <p class="detail-handle">Die Felder oben im Startbereich gelten für alle gewählten Konten.</p>
      <button class="button button-primary" style="width:100%;margin-top:10px" id="btn-start-detail" data-act="start">Starten</button>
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

  /* ---------- Aktionen ---------- */
  const selUids = () => [...S.selected];

  async function startAccounts(uids, allowPrivate = false) {
    const place = $("#launch-place").value.trim();
    const job = $("#launch-job").value.trim();
    const data = $("#launch-data").value.trim();
    toast(`Starte ${uids.length} Account(s)…`);
    const res = await call("launch", uids, place, job, data, allowPrivate);
    if (res.confirm) {
      const ok = await askConfirm("Privater Server", `${res.confirm}\n\nTrotzdem starten?`, "Starten");
      if (ok) return startAccounts(uids, true);
      return toast("Start abgebrochen", "warn");
    }
    if (!res.ok) return toast(res.error, "error");
    toast(`${res.started.length} Account(s) gestartet`);
    load();
  }

  async function checkAccounts(uids) {
    const res = await call("check", uids);
    if (!res.ok) return toast(res.error, "error");
    if (res.expired.length) toast(`${res.expired.length} abgelaufen: ${res.expired.slice(0, 4).join(", ")}`, "warn", 6000);
    else toast(`${res.checked} Account(s) geprüft, alle gültig`);
    load();
  }

  async function copyCookie(uid) {
    const res = await call("copy_cookie", uid);
    if (!res.ok) return toast(res.error, "error");
    try {
      await navigator.clipboard.writeText(res.cookie);
      toast("Cookie kopiert");
    } catch (_) {
      toast("Kopieren nicht möglich", "error");
    }
  }

  async function removeAccounts(uids) {
    const ok = await askConfirm("Entfernen", `${uids.length} Account(s) aus der Liste entfernen?`, "Entfernen");
    if (!ok) return;
    const res = await call("remove", uids);
    S.selected.clear();
    toast(`${res.removed} Account(s) entfernt`);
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
  }

  /* ---------- Hinzufügen ---------- */
  function openAdd() {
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
    const res = await call("add_cookie", raw);
    btn.disabled = false;
    if (!res.ok) return ($("#add-error").textContent = res.error);
    $("#add-modal").close();
    toast(`${res.username} hinzugefügt`);
    load();
  }

  /* ---------- Sperre ---------- */
  function showLock() {
    S.locked = true;
    $("#lock-layer").classList.remove("hidden");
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

  /* ---------- Navigation ---------- */
  const TITLES = {
    accounts: "Konten", games: "Spiele", servers: "Server", history: "Verlauf",
    afk: "AFK-Modus", graphics: "Grafik", tools: "Werkzeuge", settings: "Einstellungen",
  };
  function setView(name) {
    S.view = name;
    $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
    $$(".view").forEach((v) => v.classList.toggle("active", v.dataset.view === name));
    $("#crumb-current").textContent = TITLES[name] || name;
    if (name === "accounts") load();
  }

  /* ---------- Start ---------- */
  function bind() {
    $$(".nav-item").forEach((b) => b.addEventListener("click", () => setView(b.dataset.view)));
    $("#account-list").addEventListener("click", onRowClick);
    $("#detail-body").addEventListener("click", onDetailClick);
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
    $("#add-account").addEventListener("click", openAdd);
    $("#add-form").addEventListener("submit", submitAdd);
    $("#add-cancel").addEventListener("click", () => $("#add-modal").close());
    $("#add-cancel2").addEventListener("click", () => $("#add-modal").close());
    $("#lock-now").addEventListener("click", async () => {
      const res = await call("lock");
      if (!res.ok) return toast(res.error, "warn");
      load();
    });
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
    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a" && S.view === "accounts" && !e.target.closest("input, textarea")) {
        e.preventDefault();
        S.selected = new Set(visibleAccounts().map((a) => a.user_id));
        render();
      }
      if (e.key === "Escape" && S.selected.size) { S.selected.clear(); render(); }
    });
  }

  bind();
  ready.then(() => { setView("accounts"); });
})();
