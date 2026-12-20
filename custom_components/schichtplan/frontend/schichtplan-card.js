/* Schichtplan-Karte: Monatskalender, Tag antippen = Schicht im Popup wählen.
   Der visuelle Editor verwaltet die Schichten (Name, Zeiten, Farbe) des gewählten Plans. */
const DOMAIN = "schichtplan";
const EVENT = "schichtplan_updated";
const FREE_COLOR = "#94a3b8";
const CUSTOM_COLOR = "#64748b";
const VACATION_COLOR = "#06b6d4";
const isCustom = (v) => v.startsWith("~");
const isExtra = (v) => isCustom(v) || v.includes("@");
const entryId = (v) => (isCustom(v) ? v : v.split("@")[0]);
const parseCustom = (v) => {
  const m = /^~(\d{2}:\d{2})-(\d{2}:\d{2})~(.+)$/s.exec(v);
  return m ? { start: m[1], end: m[2], title: m[3] } : null;
};
const startKey = (v) => (isCustom(v) ? v.slice(1, 6) : v.split("@")[1] || "");
const PALETTE = ["#f59e0b", "#14b8a6", "#8b5cf6", "#ec4899", "#3b82f6", "#22c55e", "#ef4444", "#06b6d4", "#a855f7", "#eab308", "#f97316", "#64748b"];
const TEXTS = {
  de: {
    today: "Heute", free: "Frei", allDay: "ganztägig", clear: "Leeren", error: "Schichtplan nicht erreichbar",
    shifts: "Schichten", add: "Schicht hinzufügen", name: "Name", start: "Beginn", end: "Ende", del: "Löschen",
    pickPlan: "Bitte oben zuerst einen Schichtplan auswählen.", none: "Noch keine Schichten angelegt.",
    plan: "Schichtplan (Person)", title: "Titel (optional)", newShift: "Schicht",
    confirmDelete: (n) => `Schicht "${n}" löschen? Alle Tage mit dieser Schicht werden geleert.`,
    nightHint: "Endet eine Schicht vor ihrem Beginn, läuft sie über Mitternacht.",
    places: "Orte", addPlace: "Ort hinzufügen", newPlace: "Ort", noPlaces: "Noch keine Orte angelegt.",
    placeEnd: "Ende (Standard)", placeHint: "Orte haben keine feste Zeit. Beim Eintragen gibst du nur den Beginn an, als Ende gilt die hier eingestellte Zeit.",
    errNames: "Namen dürfen nicht leer sein und nur einmal vorkommen.", vacation: "Urlaub", done: "Fertig", removeEntry: "Vom Tag entfernen", customNew: "Eigener Eintrag", customTitle: "Titel", needTitle: "Bitte einen Titel angeben.",
    placeStart: "Beginn", placeAsk: "Beginn wählen", from: "ab", until: "Ende", save: "Speichern", back: "Zurück", needTime: "Bitte einen Beginn angeben.",
    confirmDeletePlace: (n) => `Ort "${n}" löschen? Alle Tage mit diesem Ort werden geleert.`,
  },
  en: {
    today: "Today", free: "Off", allDay: "all day", clear: "Clear", error: "Shift plan not reachable",
    shifts: "Shifts", add: "Add shift", name: "Name", start: "Start", end: "End", del: "Delete",
    pickPlan: "Please choose a shift plan above first.", none: "No shifts yet.",
    plan: "Shift plan (person)", title: "Title (optional)", newShift: "Shift",
    confirmDelete: (n) => `Delete shift "${n}"? All days using it will be cleared.`,
    nightHint: "A shift ending before its start runs past midnight.",
    places: "Places", addPlace: "Add place", newPlace: "Place", noPlaces: "No places yet.",
    placeEnd: "End (default)", placeHint: "Places have no fixed times. When you enter a day you only give the start; the end is the time set here.",
    errNames: "Names must not be empty and must be unique.", vacation: "Vacation", done: "Done", removeEntry: "Remove from day", customNew: "Custom entry", customTitle: "Title", needTitle: "Please enter a title.",
    placeStart: "Start", placeAsk: "Choose start", from: "from", until: "End", save: "Save", back: "Back", needTime: "Please enter a start time.",
    confirmDeletePlace: (n) => `Delete place "${n}"? All days using it will be cleared.`,
  },
};
const textsFor = (hass) => (((hass && hass.language) || "de").startsWith("de") ? TEXTS.de : TEXTS.en);

const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const pad = (n) => String(n).padStart(2, "0");
const iso = (y, m, d) => `${y}-${pad(m + 1)}-${pad(d)}`;
const safeColor = (c) => (/^#[0-9a-fA-F]{6}$/.test(c || "") ? c : FREE_COLOR);

class SchichtplanCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    const now = new Date();
    this._y = now.getFullYear();
    this._m = now.getMonth();
    this._days = {};
    this._shifts = null;
    this._map = {};
    this._places = [];
    this._placeMap = {};
    this._error = null;
    this._unsub = null;
    this._overlay = null;
    this._onKey = (e) => { if (e.key === "Escape") this._closePopup(); };
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
  }

  setConfig(config) {
    this._config = config || {};
    this._render();
    if (this._hass) this._load();
  }

  static getConfigElement() {
    return document.createElement("schichtplan-card-editor");
  }

  static async getStubConfig(hass) {
    try {
      const res = await hass.callWS({ type: `${DOMAIN}/list_entries` });
      if (res.entries.length > 1) return { entry_id: res.entries[0].entry_id };
    } catch (err) {
      /* ignore */
    }
    return {};
  }

  getCardSize() {
    return 8;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) {
      this._subscribe();
      this._load();
    }
  }

  connectedCallback() {
    if (this._hass && !this._unsub) {
      this._subscribe();
      this._load();
    }
  }

  disconnectedCallback() {
    this._closePopup();
    if (this._unsub) {
      const unsub = this._unsub;
      this._unsub = null;
      unsub.then((fn) => fn()).catch(() => {});
    }
  }

  get _t() {
    return textsFor(this._hass);
  }

  get _locale() {
    return (this._hass && this._hass.language) || "de";
  }

  _subscribe() {
    if (this._unsub || !this._hass) return;
    this._unsub = this._hass.connection.subscribeEvents(() => this._load(), EVENT);
  }

  async _load() {
    if (!this._hass) return;
    try {
      const msg = { type: `${DOMAIN}/get_month`, year: this._y, month: this._m + 1 };
      if (this._config && this._config.entry_id) msg.entry_id = this._config.entry_id;
      const res = await this._hass.callWS(msg);
      this._days = Object.fromEntries(
        Object.entries(res.days || {}).map(([k, v]) => [k, Array.isArray(v) ? v : v ? [v] : []])
      );
      this._shifts = res.shifts || [];
      this._map = Object.fromEntries(this._shifts.map((s) => [s.id, s]));
      this._places = res.places || [];
      this._placeMap = Object.fromEntries(this._places.map((p) => [p.id, p]));
      this._title = res.title;
      this._error = null;
      const pending = this._config && this._config.pending;
      if (pending && Array.isArray(pending.shifts)) {
        if (this._inPreview()) this._showDraft(pending);
        else if (this.isConnected && this._isAdmin() && pending.rev > (res.rev || 0) && this._appliedRev !== pending.rev) {
          this._appliedRev = pending.rev;
          await this._applyDraft(pending);
          return this._load();
        }
      }
    } catch (err) {
      this._shifts = null;
      this._error = (err && err.message) || this._t.error;
    }
    this._render();
  }

  _isAdmin() {
    return !!(this._hass && this._hass.user && this._hass.user.is_admin);
  }

  // Läuft die Karte gerade in der Vorschau des Karten-Dialogs?
  _inPreview() {
    let el = this;
    for (let i = 0; el && i < 40; i += 1) {
      if (el.localName === "hui-card-preview" || el.localName === "hui-dialog-edit-card") return true;
      el = el.parentElement || (el.getRootNode && el.getRootNode().host) || null;
    }
    return false;
  }

  // Vorschau: ungespeicherte Schichten und Orte aus dem Entwurf anzeigen
  _showDraft(draft) {
    this._shifts = draft.shifts.map((s, i) => ({ ...s, id: s.id || `tmp${i}` }));
    this._map = Object.fromEntries(this._shifts.map((s) => [s.id, s]));
    this._places = (draft.places || []).map((p, i) => ({ ...p, id: p.id || `tmpp${i}` }));
    this._placeMap = Object.fromEntries(this._places.map((p) => [p.id, p]));
  }

  // Beim Speichern der Karte wird der Entwurf einmalig in den Plan übernommen (nur Administratoren)
  async _applyDraft(draft) {
    try {
      await this._hass.callWS({
        type: `${DOMAIN}/set_shifts`,
        entry_id: draft.entry_id,
        shifts: draft.shifts,
        places: draft.places || [],
        rev: draft.rev,
      });
    } catch (err) {
      // z. B. doppelte Namen: Plan bleibt unverändert
    }
  }

  _info(value) {
    if (!value) return null;
    if (value === "frei") return { id: "frei", name: this._t.free, color: FREE_COLOR };
    if (value === "urlaub") return { id: "urlaub", name: this._t.vacation, color: VACATION_COLOR };
    if (isCustom(value)) {
      const c = parseCustom(value);
      return c ? { id: value, name: c.title, color: CUSTOM_COLOR, start: c.start, end: c.end, place: true, custom: true } : null;
    }
    const [ref, at] = value.split("@");
    if (at) {
      const p = this._placeMap[ref];
      return p ? { id: p.id, name: p.name, color: p.color, start: at, end: p.end, place: true } : null;
    }
    return this._map[value] || null;
  }

  _short(info) {
    const words = info.name.split(/[\s-]+/).filter(Boolean);
    return words.length > 1 ? words.map((w) => w[0].toUpperCase()).join("").slice(0, 3) : info.name.slice(0, 3);
  }

  _onClick(ev) {
    const el = ev.target.closest("[data-act]");
    if (!el) return;
    const act = el.dataset.act;
    if (act === "prev" || act === "next") {
      this._m += act === "next" ? 1 : -1;
      if (this._m < 0) { this._m = 11; this._y -= 1; }
      if (this._m > 11) { this._m = 0; this._y += 1; }
      this._load();
    } else if (act === "today") {
      const now = new Date();
      this._y = now.getFullYear();
      this._m = now.getMonth();
      this._load();
    } else if (act === "day") {
      this._openPopup(el.dataset.date);
    }
  }

  _merge(list, value) {
    let out;
    if (value === "frei" || value === "urlaub") out = [value];
    else if (isExtra(value)) out = list.filter((v) => v !== "frei" && v !== "urlaub" && entryId(v) !== entryId(value)).concat(value);
    else out = [value].concat(list.filter(isExtra));
    const main = out.filter((v) => !isExtra(v));
    const extra = out.filter(isExtra).sort((x, y) => startKey(x).localeCompare(startKey(y)));
    return main.concat(extra);
  }

  _removeLocal(date, key) {
    const left = (this._days[date] || []).filter((v) => entryId(v) !== key);
    if (left.length) this._days[date] = left;
    else delete this._days[date];
  }

  async _callSet(data) {
    if (this._config && this._config.entry_id) data.entry_id = this._config.entry_id;
    try {
      await this._hass.callService(DOMAIN, "set_shift", data);
    } catch (err) {
      this._load();
    }
  }

  // Eigener Eintrag nur für diesen Tag (Titel, Beginn, Ende); old = bisheriger Wert beim Bearbeiten
  async _applyCustom(date, title, start, end, old) {
    const clean = title.split(/\s+/).filter(Boolean).join(" ").slice(0, 30);
    const value = `~${start}-${end}~${clean}`;
    const calls = [];
    if (old) {
      const c = parseCustom(old);
      if (c) calls.push({ date, shift: "custom", title: c.title, start: c.start, end: c.end, remove: true });
      this._removeLocal(date, old);
    }
    this._days[date] = this._merge(this._days[date] || [], value);
    this._render();
    calls.push({ date, shift: "custom", title: clean, start, end });
    for (const data of calls) await this._callSet(data);
  }

  async _removeCustom(date, value) {
    const c = parseCustom(value);
    this._removeLocal(date, value);
    this._render();
    if (c) await this._callSet({ date, shift: "custom", title: c.title, start: c.start, end: c.end, remove: true });
  }

  async _applyShift(date, key, start, remove = false) {
    if (!this._shifts) return;
    const place = this._placeMap[key];
    const list = this._days[date] || [];
    if (key === "clear") delete this._days[date];
    else if (remove) this._removeLocal(date, key);
    else this._days[date] = this._merge(list, place ? `${key}@${start}` : key);
    this._render();
    const name = key === "clear" || key === "frei" || key === "urlaub" ? key : (place || this._map[key] || {}).name;
    if (!name) return;
    const data = { date, shift: name };
    if (place && !remove) data.start = start;
    if (remove) data.remove = true;
    await this._callSet(data);
  }

  _openPopup(date) {
    if (!this._shifts) return;
    this._closePopup();
    const t = this._t;
    const cur = () => {
      const list = this._days[date] || [];
      const places = {};
      list.filter((v) => !isCustom(v) && v.includes("@")).forEach((v) => { const [i, at] = v.split("@"); places[i] = at; });
      return { main: list.find((v) => !isExtra(v)) || "", places, customs: list.filter(isCustom) };
    };
    const [y, m, d] = date.split("-").map(Number);
    const heading = new Intl.DateTimeFormat(this._locale, { weekday: "long", day: "numeric", month: "long" }).format(
      new Date(y, m - 1, d)
    );
    const listView = () => {
      const { main, places, customs } = cur();
      const rows = this._shifts
        .map((s) => this._popupRow("pick", s.id, s.name, `${s.start}–${s.end}`, safeColor(s.color), main === s.id))
        .concat(
          this._places.map((p) =>
            this._popupRow("place", p.id, p.name, places[p.id] ? `${t.from} ${places[p.id]}` : t.placeAsk, safeColor(p.color), !!places[p.id])
          ),
          this._popupRow("pick", "frei", t.free, t.allDay, FREE_COLOR, main === "frei"),
          this._popupRow("pick", "urlaub", t.vacation, t.allDay, VACATION_COLOR, main === "urlaub"),
          customs.map((v) => {
            const c = parseCustom(v);
            return c ? this._popupRow("customedit", v, c.title, `${c.start}–${c.end}`, CUSTOM_COLOR, true) : "";
          }),
          this._popupRow("customnew", "", t.customNew, "", null, false)
        )
        .join("");
      const done = `<button class="save" data-act="close" data-done="1">${esc(t.done)}</button>`;
      return `<div class="top"><h3>${esc(heading)}</h3><button class="x" data-act="close" aria-label="×">×</button></div>${rows}${done}`;
    };
    const customView = (old) => {
      const c = old ? parseCustom(old) : null;
      return `<div class="top"><button class="x" data-act="back" aria-label="${esc(t.back)}">‹</button><h3>${esc(t.customNew)}</h3>
          <button class="x" data-act="close" aria-label="×">×</button></div>
        <div class="hint">${esc(heading)}</div>
        <label class="lbl" for="ct">${esc(t.customTitle)}</label>
        <input id="ct" class="ti tx" type="text" maxlength="30" value="${esc(c ? c.title : "")}">
        <div class="row2"><div><label class="lbl" for="cs">${esc(t.placeStart)}</label>
          <input id="cs" class="ti" type="time" value="${esc(c ? c.start : "08:00")}"></div>
        <div><label class="lbl" for="ce">${esc(t.until)}</label>
          <input id="ce" class="ti" type="time" value="${esc(c ? c.end : "16:00")}"></div></div>
        <div class="err" id="err"></div>
        <button class="save" data-act="csave" data-old="${esc(old || "")}">${esc(t.save)}</button>
        ${old ? `<button class="del" data-act="cdrop" data-old="${esc(old)}">${esc(t.removeEntry)}</button>` : ""}`;
    };
    const lastStart = (id) => {
      try { return window.localStorage.getItem(`schichtplan_start_${id}`) || ""; } catch (err) { return ""; }
    };
    const placeView = (p) => {
      const existing = cur().places[p.id];
      const value = existing || lastStart(p.id) || "08:00";
      return `<div class="top"><button class="x" data-act="back" aria-label="${esc(t.back)}">‹</button><h3>${esc(p.name)}</h3>
          <button class="x" data-act="close" aria-label="×">×</button></div>
        <div class="hint">${esc(heading)}</div>
        <label class="lbl" for="st">${esc(t.placeStart)}</label>
        <input id="st" class="ti" type="time" value="${esc(value)}">
        <div class="hint">${esc(t.until)}: ${esc(p.end)}</div>
        <div class="err" id="err"></div>
        <button class="save" data-act="save" data-key="${esc(p.id)}">${esc(t.save)}</button>
        ${existing ? `<button class="del" data-act="drop" data-key="${esc(p.id)}">${esc(t.removeEntry)}</button>` : ""}`;
    };
    const host = document.createElement("div");
    const root = host.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>
        .backdrop { position: fixed; inset: 0; z-index: 9999; background: rgba(0, 0, 0, 0.5);
          display: flex; align-items: center; justify-content: center; padding: 16px; box-sizing: border-box; }
        .dialog { width: 100%; max-width: 380px; max-height: 90vh; overflow-y: auto; box-sizing: border-box;
          background: var(--card-background-color, #fff); color: var(--primary-text-color, #000);
          border-radius: var(--ha-card-border-radius, 12px); padding: 16px; font-family: var(--paper-font-body1_-_font-family, inherit); }
        .top { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; gap: 8px; }
        .top h3 { margin: 0; font-size: 18px; font-weight: 500; flex: 1; }
        .x { background: none; border: 0; cursor: pointer; font-size: 22px; line-height: 1; color: inherit; padding: 4px 8px; }
        .opt { display: flex; align-items: center; gap: 12px; width: 100%; box-sizing: border-box; padding: 12px;
          margin-bottom: 8px; border-radius: 10px; border: 1px solid var(--divider-color, #ccc);
          background: none; color: inherit; font: inherit; cursor: pointer; text-align: left; }
        .opt:hover { background: var(--secondary-background-color, #eee); }
        .opt.on { border: 2px solid var(--primary-color, #03a9f4); padding: 11px; }
        .dot { width: 14px; height: 14px; border-radius: 50%; flex: none; }
        .name { flex: 1; font-size: 15px; }
        .time { font-size: 13px; color: var(--secondary-text-color, #666); }
        .check { color: var(--primary-color, #03a9f4); width: 16px; text-align: center; }
        .hint { font-size: 13px; color: var(--secondary-text-color, #666); margin: 6px 0 12px; }
        .lbl { display: block; font-size: 13px; color: var(--secondary-text-color, #666); margin-bottom: 4px; }
        .ti { font: inherit; font-size: 22px; width: 100%; box-sizing: border-box; padding: 10px; border-radius: 10px;
          color: var(--primary-text-color, #000); background: var(--secondary-background-color, #eee); border: 1px solid var(--divider-color, #ccc); }
        .tx { font-size: 16px; margin-bottom: 10px; }
        .row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
        .err { color: var(--error-color, #d00); font-size: 13px; min-height: 18px; margin-top: 8px; }
        .del { width: 100%; margin-top: 8px; padding: 12px; border-radius: 10px; cursor: pointer; font: inherit;
          background: none; color: var(--error-color, #d00); border: 1px solid var(--divider-color, #ccc); }
        .save { width: 100%; margin-top: 8px; padding: 12px; border: 0; border-radius: 10px; cursor: pointer; font: inherit;
          background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
      </style>
      <div class="backdrop" data-act="close"><div class="dialog" role="dialog" aria-modal="true" aria-label="${esc(heading)}">${listView()}</div></div>`;
    const dialog = root.querySelector(".dialog");
    root.addEventListener("click", (ev) => {
      const el = ev.target.closest("[data-act]");
      if (!el) return;
      const act = el.dataset.act;
      if (act === "close") {
        if (ev.target.classList.contains("backdrop") || ev.target.classList.contains("x") || el.dataset.done) this._closePopup();
      } else if (act === "pick") {
        // Ein bereits gewählter Eintrag wird mit erneutem Tippen wieder abgewählt
        this._applyShift(date, el.dataset.key, null, el.classList.contains("on"));
        if (["frei", "urlaub"].includes(el.dataset.key)) this._closePopup();
        else dialog.innerHTML = listView();
      } else if (act === "drop") {
        this._applyShift(date, el.dataset.key, null, true);
        dialog.innerHTML = listView();
      } else if (act === "place") {
        const p = this._placeMap[el.dataset.key];
        if (p) {
          dialog.innerHTML = placeView(p);
          const input = root.querySelector("#st");
          if (input) input.focus();
        }
      } else if (act === "customnew" || act === "customedit") {
        dialog.innerHTML = customView(act === "customedit" ? el.dataset.key : "");
        const input = root.querySelector("#ct");
        if (input) input.focus();
      } else if (act === "csave") {
        const title = root.querySelector("#ct").value.trim();
        const st = root.querySelector("#cs").value;
        const en = root.querySelector("#ce").value;
        if (!title) { root.querySelector("#err").textContent = t.needTitle; return; }
        if (!st || !en) { root.querySelector("#err").textContent = t.needTime; return; }
        this._applyCustom(date, title, st.slice(0, 5), en.slice(0, 5), el.dataset.old);
        dialog.innerHTML = listView();
      } else if (act === "cdrop") {
        this._removeCustom(date, el.dataset.old);
        dialog.innerHTML = listView();
      } else if (act === "back") {
        dialog.innerHTML = listView();
      } else if (act === "save") {
        const input = root.querySelector("#st");
        if (!input || !input.value) {
          root.querySelector("#err").textContent = t.needTime;
          return;
        }
        const id = el.dataset.key;
        try { window.localStorage.setItem(`schichtplan_start_${id}`, input.value); } catch (err) { /* ignore */ }
        this._applyShift(date, id, input.value.slice(0, 5));
        dialog.innerHTML = listView();
      }
    });
    document.body.appendChild(host);
    document.addEventListener("keydown", this._onKey);
    this._overlay = host;
  }

  _popupRow(act, key, name, time, color, on) {
    const dot = color
      ? `<span class="dot" style="background:${color}"></span>`
      : `<span class="dot" style="border:1px solid var(--divider-color, #ccc)"></span>`;
    return `<button class="opt ${on ? "on" : ""}" data-act="${act}" data-key="${esc(key)}">
      ${dot}<span class="name">${esc(name)}</span><span class="time">${esc(time)}</span>
      <span class="check">${on ? "✓" : ""}</span></button>`;
  }

  _closePopup() {
    document.removeEventListener("keydown", this._onKey);
    if (this._overlay) {
      this._overlay.remove();
      this._overlay = null;
    }
  }

  _render() {
    if (!this._config) return;
    const t = this._t;
    const title = this._config.title ?? this._title ?? "Schichtplan";
    const styles = `
      :host { display: block; }
      ha-card { padding: 12px; }
      .head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
      .title { font-size: 18px; font-weight: 700; text-transform: capitalize; }
      .sub { font-size: 12px; color: var(--secondary-text-color); }
      button { font: inherit; color: var(--primary-text-color); cursor: pointer; }
      .nav { display: flex; align-items: center; gap: 4px; }
      .nav button { background: none; border: 0; padding: 4px 8px; border-radius: 8px; }
      .nav button:hover { background: var(--secondary-background-color); }
      .wd, .grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 4px; }
      .wd { font-size: 11px; color: var(--secondary-text-color); text-align: center; margin-bottom: 4px; }
      .wd, .grid { gap: 5px; }
      .day { aspect-ratio: 1 / 0.85; border-radius: 10px; border: 0; background: rgba(127, 127, 127, 0.12); color: var(--secondary-text-color);
        display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 1px; padding: 0; font-size: 15px; font-weight: 700; }
      .day { container-type: inline-size; }
      .day.has { color: #fff; }
      .cmp { display: none; }
      @container (max-width: 66px) {
        .full { display: none; }
        .cmp { display: inline; }
        .day small { font-size: 9px; letter-spacing: -0.3px; }
      }
      .day small { font-size: 9.5px; line-height: 11px; font-weight: 600; min-height: 0; white-space: nowrap; letter-spacing: -0.2px; max-width: 100%; overflow: hidden; }
      .day.today { box-shadow: 0 0 0 2px var(--primary-color); }
      .chip { display: inline-block; padding: 4px 12px; margin: 0 6px 6px 0; border-radius: 14px; color: #fff; font-weight: 600; }
      .blank { visibility: hidden; }
      .sum { font-size: 12px; color: var(--secondary-text-color); margin-top: 10px; }
      .err { color: var(--error-color); font-size: 13px; }
    `;
    if (!this._shifts) {
      const body = this._error ? `<div class="err">${esc(this._error)}</div>` : "";
      this.shadowRoot.innerHTML = `<style>${styles}</style><ha-card>${body}</ha-card>`;
      return;
    }

    const monthName = new Intl.DateTimeFormat(this._locale, { month: "long", year: "numeric" }).format(
      new Date(this._y, this._m, 1)
    );
    const wd = [0, 1, 2, 3, 4, 5, 6]
      .map((i) => `<span>${esc(new Intl.DateTimeFormat(this._locale, { weekday: "short" }).format(new Date(2024, 0, 1 + i)))}</span>`)
      .join("");

    const first = (new Date(this._y, this._m, 1).getDay() + 6) % 7;
    const count = new Date(this._y, this._m + 1, 0).getDate();
    const now = new Date();
    const todayIso = iso(now.getFullYear(), now.getMonth(), now.getDate());
    const counts = {};
    const customs = {};
    let cells = '<span class="blank"></span>'.repeat(first);
    for (let d = 1; d <= count; d++) {
      const date = iso(this._y, this._m, d);
      const infos = (this._days[date] || []).map((v) => this._info(v)).filter(Boolean);
      infos.forEach((i) => {
        const k = i.custom ? `c:${i.name}` : i.id;
        counts[k] = (counts[k] || 0) + 1;
        if (i.custom) customs[k] = { id: k, name: i.name, color: CUSTOM_COLOR };
      });
      const mix = (c) => `color-mix(in srgb, ${safeColor(c)} 88%, transparent)`;
      let bg = "";
      if (infos.length === 1) bg = `style="background: ${mix(infos[0].color)}"`;
      else if (infos.length > 1) {
        const cut = (n) => (n === 0 ? 0 : 55 + ((n - 1) * 45) / (infos.length - 1));
        const stops = infos.map((i, n) => `${mix(i.color)} ${cut(n)}% ${n === infos.length - 1 ? 100 : cut(n + 1)}%`);
        bg = `style="background: linear-gradient(180deg, ${stops.join(", ")})"`;
      }
      const cmp = (x) => x.replace(/^0/, "").replace(/:00$/, "");
      const label = infos
        .map((i) =>
          i.start && i.end
            ? `<small><span class="full">${esc(i.start)}–${esc(i.end)}</span><span class="cmp">${esc(cmp(i.start))}–${esc(cmp(i.end))}</span></small>`
            : `<small>${esc(i.id === "frei" || i.id === "urlaub" ? i.name : this._short(i))}</small>`
        )
        .join("") || "<small></small>";
      cells += `<button class="day ${infos.length ? "has" : ""} ${date === todayIso ? "today" : ""}" data-act="day" data-date="${date}" ${bg}>
        <span>${d}</span>${label}</button>`;
    }
    const summary = this._shifts
      .concat(this._places, Object.values(customs), counts.urlaub ? [{ id: "urlaub", name: this._t.vacation, color: VACATION_COLOR }] : [])
      .filter((s) => counts[s.id] > 0)
      .map((s) => `<span class="chip" style="background: color-mix(in srgb, ${safeColor(s.color)} 88%, transparent)">${counts[s.id]} ${esc(s.name)}</span>`)
      .join("");

    this.shadowRoot.innerHTML = `<style>${styles}</style>
      <ha-card>
        <div class="head">
          <div><div class="title">${esc(monthName)}</div><div class="sub">${esc(title)}</div></div>
          <div class="nav">
            <button data-act="prev" aria-label="‹"><ha-icon icon="mdi:chevron-left"></ha-icon></button>
            <button data-act="today">${esc(t.today)}</button>
            <button data-act="next" aria-label="›"><ha-icon icon="mdi:chevron-right"></ha-icon></button>
          </div>
        </div>
        <div class="wd">${wd}</div>
        <div class="grid">${cells}</div>
        <div class="sum">${summary}</div>
      </ha-card>`;
  }
}

class SchichtplanCardEditor extends HTMLElement {
  constructor() {
    super();
    this._entries = null;
    this._shifts = null;
    this._places = [];
    this._shiftsFor = null;
    this._timer = null;
    this._error = "";
  }

  get _t() {
    return textsFor(this._hass);
  }

  setConfig(config) {
    const old = this._config;
    this._config = { ...config };
    // Nur der Änderungsmarker hat sich geändert: nichts neu aufbauen (sonst springt der Fokus)
    if (old && old.entry_id === this._config.entry_id && old.title === this._config.title && this._form) return;
    if (this._entries) this._sync();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._loadEntries();
    else if (this._form) this._form.hass = hass;
  }

  disconnectedCallback() {
    if (this._timer) {
      clearTimeout(this._timer);
      this._timer = null;
    }
  }

  async _loadEntries() {
    try {
      const res = await this._hass.callWS({ type: `${DOMAIN}/list_entries` });
      this._entries = res.entries || [];
    } catch (err) {
      this._entries = [];
    }
    this._sync();
  }

  _resolvedEntry() {
    const v = this._config && this._config.entry_id;
    if (v) {
      const hit = this._entries.find((e) => e.entry_id === v || e.title === v);
      return hit ? hit.entry_id : "";
    }
    return this._entries.length === 1 ? this._entries[0].entry_id : "";
  }

  _sync() {
    if (!this._hass || !this._entries || !this._config) return;
    this._renderForm();
    const id = this._resolvedEntry();
    if (id !== this._shiftsFor) {
      this._shiftsFor = id;
      this._shifts = null;
      this._error = "";
      if (id) this._loadShifts(id);
    }
    this._renderShifts();
  }

  async _loadShifts(id) {
    try {
      const res = await this._hass.callWS({ type: `${DOMAIN}/get_shifts`, entry_id: id });
      if (this._shiftsFor !== id) return;
      this._shifts = res.shifts || [];
      this._places = res.places || [];
      const pending = this._config && this._config.pending;
      if (pending && pending.entry_id === id && pending.rev > (res.rev || 0) && Array.isArray(pending.shifts)) {
        // Entwurf, der noch nicht in den Plan übernommen wurde
        this._shifts = pending.shifts.map((s) => ({ ...s }));
        this._places = (pending.places || []).map((p) => ({ ...p }));
      }
    } catch (err) {
      this._shifts = [];
      this._places = [];
      this._error = (err && err.message) || "";
    }
    this._renderShifts();
  }

  _renderForm() {
    const t = this._t;
    if (!this._root) {
      this._root = document.createElement("div");
      this._form = document.createElement("ha-form");
      this._form.addEventListener("value-changed", (ev) => this._changed(ev));
      this._list = document.createElement("div");
      this._root.append(this._form, this._list);
      this.appendChild(this._root);
    }
    this._form.hass = this._hass;
    this._form.data = { entry_id: this._resolvedEntry(), title: this._config.title || "" };
    this._form.schema = [
      {
        name: "entry_id",
        label: t.plan,
        selector: {
          select: { mode: "dropdown", options: this._entries.map((e) => ({ value: e.entry_id, label: e.title })) },
        },
      },
      { name: "title", label: t.title, selector: { text: {} } },
    ];
    this._form.computeLabel = (schema) => schema.label;
  }

  _changed(ev) {
    ev.stopPropagation();
    const value = ev.detail.value || {};
    const config = { ...this._config };
    if (value.entry_id) config.entry_id = value.entry_id;
    else delete config.entry_id;
    if (config.pending && config.pending.entry_id !== value.entry_id) delete config.pending;
    if (value.title) config.title = value.title;
    else delete config.title;
    this._config = config;
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
    this._sync();
  }

  _renderShifts() {
    if (!this._list) return;
    const t = this._t;
    const list = this._list;
    list.textContent = "";
    const style = document.createElement("style");
    style.textContent = `
      .sp-head { font-weight: 500; font-size: 16px; margin: 20px 0 8px; }
      .sp-hint, .sp-empty { font-size: 12px; color: var(--secondary-text-color); margin: 4px 0 12px; }
      .sp-row { border: 1px solid var(--divider-color); border-radius: 12px; padding: 10px; margin-bottom: 10px; }
      .sp-line { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
      .sp-line + .sp-line { margin-top: 8px; }
      .sp-row input { font: inherit; color: var(--primary-text-color); background: var(--secondary-background-color);
        border: 1px solid var(--divider-color); border-radius: 8px; padding: 8px; box-sizing: border-box; min-width: 0; }
      .sp-row input[type=color] { width: 40px; height: 36px; padding: 2px; flex: none; cursor: pointer; }
      .sp-name { flex: 1; }
      .sp-time { width: 110px; }
      .sp-lbl { font-size: 12px; color: var(--secondary-text-color); }
      .sp-del, .sp-add { font: inherit; cursor: pointer; color: var(--primary-text-color); background: none;
        border: 1px solid var(--divider-color); border-radius: 8px; padding: 6px 10px; }
      .sp-del:hover, .sp-add:hover { background: var(--secondary-background-color); }
      .sp-add { width: 100%; padding: 10px; color: var(--primary-color); border-style: dashed; }
      .sp-err { color: var(--error-color); font-size: 13px; margin: 8px 0; }
    `;
    list.appendChild(style);
    const head = document.createElement("div");
    head.className = "sp-head";
    head.textContent = t.shifts;
    list.appendChild(head);

    if (!this._shiftsFor) {
      const hint = document.createElement("div");
      hint.className = "sp-empty";
      hint.textContent = t.pickPlan;
      list.appendChild(hint);
      return;
    }
    if (this._shifts === null) return;

    this._shifts.forEach((s, i) => list.appendChild(this._row(s, i)));
    if (!this._shifts.length) {
      const e = document.createElement("div");
      e.className = "sp-empty";
      e.textContent = t.none;
      list.appendChild(e);
    }
    if (this._error) {
      const err = document.createElement("div");
      err.className = "sp-err";
      err.textContent = this._error;
      list.appendChild(err);
    }
    const add = document.createElement("button");
    add.className = "sp-add";
    add.textContent = `+ ${t.add}`;
    add.addEventListener("click", () => this._addShift());
    list.appendChild(add);
    const hint = document.createElement("div");
    hint.className = "sp-hint";
    hint.textContent = t.nightHint;
    list.appendChild(hint);

    const pHead = document.createElement("div");
    pHead.className = "sp-head";
    pHead.textContent = t.places;
    list.appendChild(pHead);
    this._places.forEach((p, i) => list.appendChild(this._row(p, i, "place")));
    if (!this._places.length) {
      const e = document.createElement("div");
      e.className = "sp-empty";
      e.textContent = t.noPlaces;
      list.appendChild(e);
    }
    const addP = document.createElement("button");
    addP.className = "sp-add";
    addP.textContent = `+ ${t.addPlace}`;
    addP.addEventListener("click", () => this._addPlace());
    list.appendChild(addP);
    const pHint = document.createElement("div");
    pHint.className = "sp-hint";
    pHint.textContent = t.placeHint;
    list.appendChild(pHint);
  }

  _row(shift, index, kind = "shift") {
    const t = this._t;
    const row = document.createElement("div");
    row.className = "sp-row";
    const input = (type, value, cls, field, label) => {
      const el = document.createElement("input");
      el.type = type;
      el.value = value;
      if (cls) el.className = cls;
      if (label) el.setAttribute("aria-label", label);
      el.addEventListener(type === "text" ? "input" : "change", () => {
        shift[field] = el.value;
        this._schedule();
      });
      return el;
    };
    const line1 = document.createElement("div");
    line1.className = "sp-line";
    const color = input("color", safeColor(shift.color), "", "color", t.name);
    const name = input("text", shift.name, "sp-name", "name", t.name);
    name.maxLength = 30;
    const del = document.createElement("button");
    del.className = "sp-del";
    del.setAttribute("aria-label", t.del);
    del.innerHTML = '<ha-icon icon="mdi:delete-outline"></ha-icon>';
    del.addEventListener("click", () => (kind === "place" ? this._deletePlace(index) : this._deleteShift(index)));
    line1.append(color, name, del);

    const line2 = document.createElement("div");
    line2.className = "sp-line";
    const l1 = document.createElement("span");
    l1.className = "sp-lbl";
    l1.textContent = t.start;
    const l2 = document.createElement("span");
    l2.className = "sp-lbl";
    l2.textContent = t.end;
    if (kind === "place") {
      l2.textContent = t.placeEnd;
      line2.append(l2, input("time", shift.end || "23:00", "sp-time", "end", t.placeEnd));
    } else {
      line2.append(l1, input("time", shift.start, "sp-time", "start", t.start), l2, input("time", shift.end, "sp-time", "end", t.end));
    }
    row.append(line1, line2);
    return row;
  }

  _schedule() {
    if (this._timer) clearTimeout(this._timer);
    this._timer = setTimeout(() => {
      this._timer = null;
      this._save();
    }, 400);
  }

  // Änderungen gelten erst mit "Speichern" im Dialog: der Entwurf wandert in die Karten-Konfiguration
  // und wird beim Speichern der Karte in den Plan übernommen. "Abbrechen" verwirft ihn.
  _save() {
    const id = this._shiftsFor;
    if (!id || !this._shifts) return;
    const names = this._shifts.concat(this._places).map((x) => (x.name || "").trim().toLowerCase());
    if (names.some((n) => !n) || new Set(names).size !== names.length) {
      this._error = this._t.errNames;
      this._renderShifts();
      return;
    }
    if (this._error) {
      this._error = "";
      this._renderShifts();
    }
    const shifts = this._shifts.map((s) => {
      const item = { name: s.name.trim(), start: s.start, end: s.end, color: safeColor(s.color) };
      if (s.id) item.id = s.id;
      return item;
    });
    const places = this._places.map((p) => {
      const item = { name: p.name.trim(), end: p.end || "23:00", color: safeColor(p.color) };
      if (p.id) item.id = p.id;
      return item;
    });
    this._config = { ...this._config, pending: { entry_id: id, rev: Date.now(), shifts, places } };
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this._config }, bubbles: true, composed: true }));
  }

  async _addShift() {
    if (!this._shifts) return;
    const t = this._t;
    let n = this._shifts.length + 1;
    const names = new Set(this._shifts.concat(this._places).map((s) => s.name.toLowerCase()));
    while (names.has(`${t.newShift} ${n}`.toLowerCase())) n += 1;
    this._shifts.push({ name: `${t.newShift} ${n}`, start: "08:00", end: "16:00", color: PALETTE[this._shifts.length % PALETTE.length] });
    if (this._timer) { clearTimeout(this._timer); this._timer = null; }
    this._renderShifts();
    this._save();
  }

  async _deleteShift(index) {
    const s = this._shifts[index];
    if (!s) return;
    if (!window.confirm(this._t.confirmDelete(s.name))) return;
    this._shifts.splice(index, 1);
    if (this._timer) { clearTimeout(this._timer); this._timer = null; }
    this._renderShifts();
    this._save();
  }

  async _addPlace() {
    if (!this._shifts) return;
    const t = this._t;
    let n = this._places.length + 1;
    const taken = new Set(this._shifts.concat(this._places).map((x) => x.name.toLowerCase()));
    while (taken.has(`${t.newPlace} ${n}`.toLowerCase())) n += 1;
    this._places.push({ name: `${t.newPlace} ${n}`, end: "23:00", color: PALETTE[(this._places.length + 5) % PALETTE.length] });
    if (this._timer) { clearTimeout(this._timer); this._timer = null; }
    this._renderShifts();
    this._save();
  }

  async _deletePlace(index) {
    const p = this._places[index];
    if (!p) return;
    if (!window.confirm(this._t.confirmDeletePlace(p.name))) return;
    this._places.splice(index, 1);
    if (this._timer) { clearTimeout(this._timer); this._timer = null; }
    this._renderShifts();
    this._save();
  }
}

if (!customElements.get("schichtplan-card-editor")) {
  customElements.define("schichtplan-card-editor", SchichtplanCardEditor);
}
if (!customElements.get("schichtplan-card")) {
  customElements.define("schichtplan-card", SchichtplanCard);
}
window.customCards = window.customCards || [];
window.customCards.push({
  type: "schichtplan-card",
  name: "Schichtplan",
  description: "Monatskalender: Tag antippen und eine Schicht auswählen. Schichten legst du im Editor an.",
});
