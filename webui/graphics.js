/* Grafik-Seite: Flag-Katalog mit Schaltern, Presets, eigene Flags und Roblox-Optionen. */
(() => {
  "use strict";
  const { $, $$, esc, call, toast, askConfirm, askForm, state: S, pages } = window.RAM;

  // G.on = eingeschaltete Flags, G.val = Werte je Flag (bei Auswahl: der echte Wert, nicht der Index)
  const G = { catalog: [], groups: [], on: new Set(), val: {}, presets: [], userPresets: [], options: {}, qualityLabels: [] };

  const byId = (id) => G.catalog.find((e) => e.id === id);

  function fillFromActive(active) {
    G.on = new Set(Object.keys(active || {}));
    G.val = {};
    for (const e of G.catalog) {
      G.val[e.id] = e.id in (active || {}) ? active[e.id] : e.default;
    }
  }

  function countActive() {
    return [...G.on].filter((id) => byId(id)).length;
  }

  function choiceIndex(e) {
    const i = e.choices.findIndex(([, v]) => v === G.val[e.id]);
    return i < 0 ? 0 : i;
  }

  function controlHtml(e) {
    const on = G.on.has(e.id);
    if (e.type === "int") {
      const v = on ? G.val[e.id] : e.default;
      return `<input class="field-input narrow" type="number" data-val="${e.id}" min="${e.range[0]}" max="${e.range[1]}" value="${esc(v)}"${on ? "" : " disabled"}>`;
    }
    if (e.type === "choice") {
      const opts = e.choices.map(([label], i) => `<option value="${i}"${i === choiceIndex(e) ? " selected" : ""}>${esc(label)}</option>`).join("");
      return `<select class="narrow" data-val="${e.id}"${on ? "" : " disabled"}>${opts}</select>`;
    }
    return "";
  }

  function renderGroups() {
    const wrap = $("#gfx-groups");
    wrap.innerHTML = G.groups.map((g) => {
      const rows = G.catalog.filter((e) => e.group === g).map((e) => `
        <div class="gfx-row">
          <input type="checkbox" class="switch" data-on="${e.id}"${G.on.has(e.id) ? " checked" : ""}>
          <div class="gfx-text"><b>${esc(e.label)}</b><small>${esc(e.desc)}</small></div>
          <div class="gfx-control">${controlHtml(e)}</div>
        </div>`).join("");
      return `<section class="panel pad gfx-card"><h2 class="panel-title">${esc(g)}</h2>${rows}</section>`;
    }).join("");
  }

  function renderOptions() {
    const o = G.options;
    const qual = G.qualityLabels.map((l, i) => `<option value="${i}"${i === Number(o.quality) ? " selected" : ""}>${esc(l)}</option>`).join("");
    $("#gfx-options-wrap").innerHTML = `
      <section class="panel pad gfx-card">
        <h2 class="panel-title">Roblox-Optionen</h2>
        <div class="gfx-row"><input type="checkbox" class="switch" id="opt-apply"${o.apply_settings ? " checked" : ""}><div class="gfx-text"><b>Beim Start anwenden</b><small>Schreibt die Optionen unten in Roblox' Einstellungsdatei.</small></div></div>
        <div class="gfx-row"><input type="checkbox" class="switch" id="opt-full"${o.fullscreen ? " checked" : ""}><div class="gfx-text"><b>Vollbild</b></div></div>
        <div class="gfx-row"><div class="gfx-text"><b>Qualitätsstufe</b></div><div class="gfx-control"><select class="narrow" id="opt-quality">${qual}</select></div></div>
        <div class="gfx-row"><div class="gfx-text"><b>Lautstärke</b><small>${o.volume} %</small></div><div class="gfx-control"><input type="range" id="opt-volume" min="0" max="100" value="${o.volume}"></div></div>
        <div class="gfx-row"><div class="gfx-text"><b>Maus-Empfindlichkeit</b><small>0 = unverändert</small></div><div class="gfx-control"><input class="field-input narrow" type="number" step="0.1" min="0" max="10" id="opt-mouse" value="${esc(o.mouse)}"></div></div>
        <div class="gfx-row"><div class="gfx-text"><b>Klassisches FPS-Limit</b><small>0 = unbegrenzt</small></div><div class="gfx-control"><input class="field-input narrow" type="number" min="0" max="1000" id="opt-fps" value="${esc(o.fps_cap)}"></div></div>
        <p class="toolbar-hint">Wirkt nur, wenn die Option in Roblox' Einstellungsdatei vorhanden ist.</p>
      </section>`;
    $("#opt-volume").addEventListener("input", (e) => { $("#opt-volume").previousElementSibling.querySelector("small").textContent = `${e.target.value} %`; });
  }

  function renderPresets() {
    $("#gfx-presets").innerHTML = G.presets.map((p) =>
      `<button class="chip" data-preset="${esc(p)}">${esc(p)}</button>`).join("");
    const sel = $("#gfx-user-select");
    sel.innerHTML = `<option value="">– keins –</option>` + G.userPresets.map((p) => `<option value="${esc(p)}">${esc(p)}</option>`).join("");
  }

  function renderStatus(st) {
    $("#gfx-enabled").checked = !!st.enabled;
    const n = countActive();
    $("#gfx-status").textContent = `${n} Flags aktiv · ${st.versions} Roblox-Version(en) gefunden`;
  }

  /* Liest den Zustand aus der Oberfläche in das Format der Brücke. */
  function collect() {
    const active = {};
    for (const id of G.on) {
      const e = byId(id);
      if (!e) continue;
      if (e.type === "bool") active[id] = true;
      else if (e.type === "int") active[id] = Number(G.val[id]);
      else active[id] = G.val[id];
    }
    const options = {
      apply_settings: $("#opt-apply").checked,
      fullscreen: $("#opt-full").checked,
      quality: Number($("#opt-quality").value),
      volume: Number($("#opt-volume").value),
      mouse: $("#opt-mouse").value,
      fps_cap: $("#opt-fps").value,
    };
    return { enabled: $("#gfx-enabled").checked, active, custom: $("#gfx-custom").value, options };
  }

  async function show() {
    const st = await call("gfx_state");
    G.catalog = st.catalog;
    G.groups = st.groups;
    G.presets = st.presets;
    G.userPresets = st.user_presets;
    G.options = st.options;
    G.qualityLabels = st.quality_labels;
    fillFromActive(st.active);
    $("#gfx-custom").value = st.custom || "";
    renderPresets();
    renderGroups();
    renderOptions();
    renderStatus(st);
  }

  function refreshStatus() {
    $("#gfx-status").textContent = `${countActive()} Flags aktiv`;
  }

  /* ---------- Ereignisse ---------- */
  $("#gfx-groups").addEventListener("change", (e) => {
    const sw = e.target.closest("[data-on]");
    if (sw) {
      const id = sw.dataset.on;
      sw.checked ? G.on.add(id) : G.on.delete(id);
      const row = sw.closest(".gfx-row");
      const ctl = row.querySelector("[data-val]");
      if (ctl) ctl.disabled = !sw.checked;
      refreshStatus();
      return;
    }
    const ctl = e.target.closest("[data-val]");
    if (ctl) {
      const e2 = byId(ctl.dataset.val);
      if (e2.type === "int") G.val[e2.id] = Number(ctl.value);
      if (e2.type === "choice") G.val[e2.id] = e2.choices[Number(ctl.value)][1];
    }
  });

  $("#gfx-presets").addEventListener("click", async (e) => {
    const b = e.target.closest("[data-preset]");
    if (!b) return;
    const res = await call("gfx_preset_values", b.dataset.preset);
    if (!res.ok) return toast(res.error, "error");
    fillFromActive(res.active);
    renderGroups();
    refreshStatus();
    toast("Preset geladen – „Speichern“ oder „Jetzt anwenden“ nicht vergessen", "info", 5000);
  });

  $("#gfx-user-load").addEventListener("click", async () => {
    const name = $("#gfx-user-select").value;
    if (!name) return toast("Bitte zuerst ein Preset wählen", "warn");
    const res = await call("gfx_preset_values", name);
    if (!res.ok) return toast(res.error, "error");
    fillFromActive(res.active);
    renderGroups();
    refreshStatus();
    toast("Preset geladen – „Speichern“ oder „Jetzt anwenden“ nicht vergessen", "info", 5000);
  });

  $("#gfx-user-save").addEventListener("click", async () => {
    const vals = await askForm({ title: "Preset speichern", text: "Die aktuelle Auswahl unter diesem Namen speichern.",
      fields: [{ name: "name", label: "Name des Presets", required: true }] });
    if (!vals) return;
    const res = await call("gfx_preset_save", vals.name, collect().active);
    if (!res.ok) return toast(res.error, "error");
    toast(`Preset „${vals.name.trim()}“ gespeichert`);
    await show();
    $("#gfx-user-select").value = vals.name.trim();
  });

  $("#gfx-user-del").addEventListener("click", async () => {
    const name = $("#gfx-user-select").value;
    if (!name) return toast("Bitte zuerst ein Preset wählen", "warn");
    const ok = await askConfirm("Preset löschen", `Preset „${name}“ löschen?`, "Löschen");
    if (!ok) return;
    await call("gfx_preset_delete", name);
    show();
  });

  $("#gfx-save").addEventListener("click", async () => {
    const res = await call("gfx_save", collect());
    if (!res.ok) return toast(res.error, "error");
    toast("Grafik-Einstellungen gespeichert");
    show();
  });

  $("#gfx-apply").addEventListener("click", async () => {
    const res = await call("gfx_apply", collect());
    if (!res.ok) return toast(res.error, "error");
    if (res.warning) return toast(res.warning, "warn", 6000);
    toast(`${res.count} Flags in ${res.versions} Roblox-Version(en) geschrieben – gilt ab dem nächsten Start`, "ok", 5000);
    show();
  });

  $("#gfx-check").addEventListener("click", async () => {
    const res = await call("gfx_check", $("#gfx-custom").value);
    if (res.ok) toast(`JSON gültig – ${res.count} eigene Flag(s)`);
    else toast(res.error, "error", 6000);
  });

  $("#gfx-load-file").addEventListener("click", async () => {
    const picked = await call("pick", "open", ["JSON (*.json)", "Alle Dateien (*.*)"]);
    if (!picked.ok) return toast(picked.error, "error");
    if (!picked.paths.length) return;
    const res = await call("read_text", picked.paths[0]);
    if (!res.ok) return toast(res.error, "error");
    $("#gfx-custom").value = res.text;
    const check = await call("gfx_check", res.text);
    if (check.ok) toast(`JSON gültig – ${check.count} eigene Flag(s)`);
    else toast(check.error, "error", 6000);
  });

  $("#gfx-read-current").addEventListener("click", async () => {
    const res = await call("gfx_read_current");
    if (!res.ok) return toast(res.error, "warn");
    $("#gfx-custom").value = res.text;
  });

  $("#gfx-reset").addEventListener("click", async () => {
    const ok = await askConfirm("Flags entfernen", "Alle vom Manager gesetzten Flags aus Roblox entfernen und alle Schalter ausschalten?", "Entfernen");
    if (!ok) return;
    await call("gfx_reset");
    $("#gfx-custom").value = "";
    toast("Alle Flags entfernt");
    show();
  });

  pages.graphics = { show };
})();
