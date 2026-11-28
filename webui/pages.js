/* Seiten Spiele, Server, Verlauf und AFK-Modus. Nutzt den gemeinsamen Teil window.RAM aus app.js. */
(() => {
  "use strict";
  const { $, $$, esc, num, pad, call, toast, askConfirm, runJob, state: S, pages, setView, selUids, startAccounts, load } = window.RAM;

  const stockBadge = (text, cls) => `<span class="status-pill ${cls}"><i class="tiny-dot"></i>${esc(text)}</span>`;

  /* Auswahl in einer Karten-Liste: ein Klick wählt, Doppelklick führt die Standardaktion aus. */
  function bindCards(container, onSelect, onOpen) {
    container.addEventListener("click", (e) => {
      const card = e.target.closest("[data-key]");
      if (!card) return;
      container.querySelectorAll("[data-key]").forEach((c) => c.classList.toggle("selected", c === card));
      container.dataset.sel = card.dataset.key;
      onSelect && onSelect(card.dataset.key);
    });
    container.addEventListener("dblclick", (e) => {
      const card = e.target.closest("[data-key]");
      if (card && onOpen) onOpen(card.dataset.key);
    });
  }
  const selected = (container) => container.dataset.sel || "";

  /* ==================== Spiele ==================== */
  const games = { list: [] };

  async function gamesShow() {
    const res = await call("games_list");
    games.list = res.games;
    const grid = $("#game-grid");
    grid.innerHTML = games.list.map((g) => `
      <div class="game-card" data-key="${esc(g.place)}" role="option">
        <b class="card-title">${esc(g.name)}</b>
        <span class="card-sub">Place ${esc(g.place)}</span>
        <div class="card-metrics"><span><b>${num(g.playing)}</b> aktiv</span><span><b>${num(g.visits)}</b> Besuche</span></div>
      </div>`).join("");
    const keep = grid.dataset.sel;
    grid.querySelectorAll("[data-key]").forEach((c) => c.classList.toggle("selected", c.dataset.key === keep));
    $("#game-empty").innerHTML = "<b>Noch keine Spiele</b>Gib oben eine Place-ID oder einen Spiel-Link ein.";
    $("#game-empty").classList.toggle("hidden", games.list.length > 0);
    updateGameHint();
  }

  function updateGameHint() {
    const n = S.selected.size;
    $("#game-hint").textContent = n
      ? `${n} Account(s) gewählt – sie starten das Spiel`
      : "Wähle erst Accounts auf der Konten-Seite aus.";
  }

  function gamePlace() {
    return selected($("#game-grid"));
  }

  async function joinGame() {
    const place = gamePlace();
    if (!place) return toast("Bitte zuerst ein Spiel wählen", "warn");
    const name = (games.list.find((g) => g.place === place) || {}).name || "";
    startAccounts(selUids(), { place, job: "", data: "", name });
  }

  bindCards($("#game-grid"), () => updateGameHint(), () => joinGame());

  $("#game-add").addEventListener("click", async () => {
    const input = $("#game-add-input");
    const res = await call("games_add", input.value);
    if (!res.ok) return toast(res.error, "error");
    input.value = "";
    toast(`${res.name} hinzugefügt`);
    gamesShow();
  });
  $("#game-add-input").addEventListener("keydown", (e) => { if (e.key === "Enter") $("#game-add").click(); });
  $("#game-join").addEventListener("click", joinGame);
  $("#game-servers").addEventListener("click", () => {
    const place = gamePlace();
    if (!place) return toast("Bitte zuerst ein Spiel wählen", "warn");
    $("#server-place").value = place;
    setView("servers");
    serversLoad();
  });
  $("#game-default").addEventListener("click", async () => {
    const place = gamePlace();
    if (!place) return toast("Bitte zuerst ein Spiel wählen", "warn");
    await call("games_default", place);
    $("#launch-place").value = place;
    toast("Als Standard-Place gesetzt");
  });
  $("#game-refresh").addEventListener("click", async () => {
    const res = await call("games_refresh");
    const st = await runJob(res.job, { title: "Spiele aktualisieren" });
    toast(st.status === "done" ? "Spiele aktualisiert" : (st.error || "Abgebrochen"), st.status === "done" ? "ok" : "warn");
    gamesShow();
  });
  $("#game-remove").addEventListener("click", async () => {
    const place = gamePlace();
    if (!place) return toast("Bitte zuerst ein Spiel wählen", "warn");
    const ok = await askConfirm("Spiel entfernen", "Das Spiel aus der Liste nehmen?", "Entfernen");
    if (!ok) return;
    await call("games_remove", place);
    $("#game-grid").dataset.sel = "";
    gamesShow();
  });

  /* ==================== Server ==================== */
  const servers = { rows: [] };

  function renderServers() {
    const grid = $("#server-grid");
    grid.innerHTML = servers.rows.map((s) => `
      <div class="server-card${s.full ? " full" : ""}" data-key="${esc(s.id)}" role="option">
        <b class="card-title">${esc(s.title)}</b>
        <span class="card-sub">Ping ${s.ping ?? "–"} ms · FPS ${s.fps ?? "–"}</span>
        <div class="card-metrics"><span><b>${s.playing}/${s.max}</b> Spieler</span>${stockBadge(s.full ? "voll" : "frei", s.full ? "expired" : "")}</div>
      </div>`).join("");
    $("#server-empty").innerHTML = "<b>Noch keine Server geladen</b>Place-ID eingeben und „Laden“ drücken.";
    $("#server-empty").classList.toggle("hidden", servers.rows.length > 0);
    $("#server-more").disabled = !servers.more;
  }

  async function serversLoad(more = false) {
    const place = $("#server-place").value.trim();
    if (!place) return toast("Bitte eine Place-ID eingeben", "warn");
    const res = await call("servers_load", place, $("#server-order").value, more);
    if (!res.ok) return toast(res.error, "error");
    servers.rows = res.servers;
    servers.more = res.more;
    $("#server-info").textContent = res.info;
    renderServers();
  }

  $("#server-load").addEventListener("click", () => serversLoad(false));
  $("#server-more").addEventListener("click", () => serversLoad(true));
  $("#server-place").addEventListener("keydown", (e) => { if (e.key === "Enter") serversLoad(false); });
  $("#server-smallest").addEventListener("click", async () => {
    const res = await call("servers_pick_smallest");
    if (!res.ok) return toast(res.error, "warn");
    startAccounts(selUids(), { place: $("#server-place").value.trim(), job: res.id, data: "", name: "" });
  });

  function joinServer() {
    const job = selected($("#server-grid"));
    if (!job) return toast("Bitte zuerst einen Server wählen", "warn");
    startAccounts(selUids(), { place: $("#server-place").value.trim(), job, data: "", name: "" });
  }
  $("#server-join").addEventListener("click", joinServer);
  bindCards($("#server-grid"), null, () => joinServer());

  pages.servers = {
    show() {
      if (!$("#server-place").value) $("#server-place").value = $("#launch-place").value;
      if (!servers.rows.length) $("#server-empty").classList.remove("hidden");
    },
  };

  /* ==================== Verlauf ==================== */
  const history = { items: [] };

  async function historyShow() {
    const res = await call("history_list");
    history.items = res.items;
    const list = $("#history-list");
    list.innerHTML = history.items.map((h) => `
      <div class="history-row" data-key="${h.index}" role="option">
        <div class="history-main"><b>${esc(h.name)}</b><span>${esc(h.users.join(", ") || "–")}</span></div>
        <div class="history-meta"><span>${esc(h.time)}</span><span>${esc(h.job || "–")}</span></div>
      </div>`).join("");
    $("#history-empty").innerHTML = "<b>Noch keine Starts im Verlauf</b>Gestartete Spiele erscheinen hier.";
    $("#history-empty").classList.toggle("hidden", history.items.length > 0);
  }

  async function historyAgain() {
    const index = selected($("#history-list"));
    if (index === "") return toast("Bitte zuerst einen Eintrag wählen", "warn");
    const res = await call("history_resolve", index);
    if (!res.ok) return toast(res.error, "warn");
    startAccounts(res.uids, { place: res.place, job: res.job, data: "", name: res.name });
  }

  bindCards($("#history-list"), null, () => historyAgain());
  $("#history-again").addEventListener("click", historyAgain);
  $("#history-clear").addEventListener("click", async () => {
    const ok = await askConfirm("Verlauf", "Verlauf wirklich leeren?", "Leeren");
    if (!ok) return;
    await call("history_clear");
    toast("Verlauf geleert");
    historyShow();
  });

  pages.games = { show: gamesShow };
  pages.history = { show: historyShow };

  /* ==================== AFK-Modus ==================== */
  function renderAfk(st) {
    if (!st) return;
    const on = st.running;
    $("#afk-dot").classList.toggle("on", on);
    $("#afk-state").textContent = on ? "Läuft" : "Gestoppt";
    $("#afk-toggle").textContent = on ? "AFK stoppen" : "AFK starten";
    $("#afk-toggle").classList.toggle("button-danger", on);
    $("#afk-toggle").classList.toggle("button-primary", !on);
    const c = st.cfg || {};
    $("#afk-cfg").textContent = `Taste ${c.key}, Modus ${c.mode}, zufällig alle ${c.min} bis ${c.max} Min.`;
    $("#afk-windows").textContent = String(st.windows ?? 0);
    $("#afk-count").textContent = String(st.count ?? 0);
    $("#afk-last").textContent = st.last || "–";
    $("#afk-next").textContent = on && st.next_in != null ? `${Math.floor(st.next_in / 60)}:${pad(st.next_in % 60)}` : "–";
  }

  async function afkShow() {
    renderAfk(await call("afk_state"));
  }

  $("#afk-toggle").addEventListener("click", async () => {
    const st = await call("afk_state");
    const res = await call("afk_set", !st.running);
    if (!res.ok) toast(res.error, "warn");
    else toast(st.running ? "AFK-Modus aus" : "AFK-Modus aktiv", st.running ? "info" : "ok");
    afkShow();
  });
  $("#afk-press").addEventListener("click", async () => {
    const res = await call("afk_press");
    if (res.ok) toast(`Taste an ${res.windows} Roblox-Fenster gesendet`);
    else toast(res.error, "warn");
    afkShow();
  });
  $("#afk-start-all").addEventListener("click", startAll(false));
  $("#afk-start-all-afk").addEventListener("click", startAll(true));

  function startAll(withAfk) {
    return async () => {
      const uids = S.accounts.filter((a) => a.live !== "expired").map((a) => a.user_id);
      if (!uids.length) return toast("Keine gültigen Accounts – erst prüfen oder importieren", "warn");
      await startAccounts(uids);
      if (withAfk) {
        const res = await call("afk_set", true);
        if (!res.ok) toast(res.error, "warn");
        afkShow();
      }
    };
  }

  pages.afk = { show: afkShow, render: renderAfk };
})();
