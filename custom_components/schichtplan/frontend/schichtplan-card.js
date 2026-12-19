/* Schichtplan-Karte: Monatskalender, Tag antippen = Schicht setzen. */
const DOMAIN = "schichtplan";
const EVENT = "schichtplan_updated";
const DEFAULT_COLORS = {
  frueh: "#f59e0b",
  mittel: "#14b8a6",
  spaet: "#8b5cf6",
  we1: "#ec4899",
  we2: "#3b82f6",
  frei: "#94a3b8",
};
const TEXTS = {
  de: { today: "Heute", free: "Frei", allDay: "ganztägig", clear: "Leeren", error: "Schichtplan nicht erreichbar", month: "Monat" },
  en: { today: "Today", free: "Off", allDay: "all day", clear: "Clear", error: "Shift plan not reachable", month: "Month" },
};

const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const pad = (n) => String(n).padStart(2, "0");
const iso = (y, m, d) => `${y}-${pad(m + 1)}-${pad(d)}`;

class SchichtplanCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    const now = new Date();
    this._y = now.getFullYear();
    this._m = now.getMonth();
    this._overlay = null;
    this._onKey = (e) => { if (e.key === "Escape") this._closePopup(); };
    this._days = {};
    this._shifts = null;
    this._error = null;
    this._unsub = null;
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
    const lang = (this._hass && this._hass.language) || "de";
    return lang.startsWith("de") ? TEXTS.de : TEXTS.en;
  }

  get _locale() {
    return (this._hass && this._hass.language) || "de";
  }

  _color(key) {
    return ((this._config && this._config.colors) || {})[key] || DEFAULT_COLORS[key];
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
      this._days = res.days || {};
      this._shifts = res.shifts;
      this._entryId = res.entry_id;
      this._title = res.title;
      this._error = null;
    } catch (err) {
      this._error = (err && err.message) || this._t.error;
    }
    this._render();
  }

  _shiftLabel(key) {
    return key === "frei" ? this._t.free : this._shifts[key].name;
  }

  _short(key) {
    const name = this._shiftLabel(key);
    const words = name.split(/[\s-]+/).filter(Boolean);
    return words.length > 1 ? words.map((w) => w[0].toUpperCase()).join("").slice(0, 3) : name.slice(0, 3);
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

  async _applyShift(date, shift) {
    if (!this._shifts) return;
    if (shift === "clear") delete this._days[date];
    else this._days[date] = shift;
    this._render();
    const data = { date, shift };
    if (this._config && this._config.entry_id) data.entry_id = this._config.entry_id;
    try {
      await this._hass.callService(DOMAIN, "set_shift", data);
    } catch (err) {
      this._load();
    }
  }

  _openPopup(date) {
    if (!this._shifts) return;
    this._closePopup();
    const t = this._t;
    const current = this._days[date];
    const [y, m, d] = date.split("-").map(Number);
    const heading = new Intl.DateTimeFormat(this._locale, { weekday: "long", day: "numeric", month: "long" }).format(
      new Date(y, m - 1, d)
    );
    const rows = ["frueh", "mittel", "spaet", "we1", "we2"]
      .map((k) => {
        const sh = this._shifts[k];
        return this._popupRow(k, sh.name, `${sh.start}–${sh.end}`, this._color(k), current === k);
      })
      .concat(
        this._popupRow("frei", t.free, t.allDay, this._color("frei"), current === "frei"),
        this._popupRow("clear", t.clear, "", null, false)
      )
      .join("");
    const host = document.createElement("div");
    const root = host.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>
        .backdrop { position: fixed; inset: 0; z-index: 9999; background: rgba(0, 0, 0, 0.5);
          display: flex; align-items: center; justify-content: center; padding: 16px; box-sizing: border-box; }
        .dialog { width: 100%; max-width: 380px; max-height: 90vh; overflow-y: auto; box-sizing: border-box;
          background: var(--card-background-color, #fff); color: var(--primary-text-color, #000);
          border-radius: var(--ha-card-border-radius, 12px); padding: 16px; font-family: var(--paper-font-body1_-_font-family, inherit); }
        .top { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
        .top h3 { margin: 0; font-size: 18px; font-weight: 500; }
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
      </style>
      <div class="backdrop" data-act="close">
        <div class="dialog" role="dialog" aria-modal="true" aria-label="${esc(heading)}">
          <div class="top"><h3>${esc(heading)}</h3><button class="x" data-act="close" aria-label="×">×</button></div>
          ${rows}
        </div>
      </div>`;
    root.addEventListener("click", (ev) => {
      const el = ev.target.closest("[data-act]");
      if (!el) return;
      if (el.dataset.act === "close") {
        if (ev.target.classList.contains("backdrop") || ev.target.classList.contains("x")) this._closePopup();
      } else if (el.dataset.act === "pick") {
        this._closePopup();
        this._applyShift(date, el.dataset.key);
      }
    });
    document.body.appendChild(host);
    document.addEventListener("keydown", this._onKey);
    this._overlay = host;
  }

  _popupRow(key, name, time, color, on) {
    const dot = color
      ? `<span class="dot" style="background:${color}"></span>`
      : `<span class="dot" style="border:1px solid var(--divider-color, #ccc)"></span>`;
    return `<button class="opt ${on ? "on" : ""}" data-act="pick" data-key="${key}">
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
      .title { font-size: 16px; font-weight: 500; text-transform: capitalize; }
      .sub { font-size: 12px; color: var(--secondary-text-color); }
      button { font: inherit; color: var(--primary-text-color); cursor: pointer; }
      .nav { display: flex; align-items: center; gap: 4px; }
      .nav button { background: none; border: 0; padding: 4px 8px; border-radius: 8px; }
      .nav button:hover { background: var(--secondary-background-color); }
      .wd, .grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 4px; }
      .wd { font-size: 11px; color: var(--secondary-text-color); text-align: center; margin-bottom: 4px; }
      .day { aspect-ratio: 1 / 1; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--card-background-color);
        display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 1px; padding: 0; font-size: 13px; }
      .day small { font-size: 10px; font-weight: 500; min-height: 12px; }
      .day.today { border: 2px solid var(--primary-color); }
      .blank { visibility: hidden; }
      .sum { font-size: 12px; color: var(--secondary-text-color); margin-top: 10px; }
      .err { color: var(--error-color); font-size: 13px; }
    `;
    if (this._error && !this._shifts) {
      this.shadowRoot.innerHTML = `<style>${styles}</style><ha-card><div class="err">${esc(this._error)}</div></ha-card>`;
      return;
    }
    if (!this._shifts) {
      this.shadowRoot.innerHTML = `<style>${styles}</style><ha-card></ha-card>`;
      return;
    }

    const monthName = new Intl.DateTimeFormat(this._locale, { month: "long", year: "numeric" }).format(
      new Date(this._y, this._m, 1)
    );
    const wd = [0, 1, 2, 3, 4, 5, 6]
      .map((i) => `<span>${esc(new Intl.DateTimeFormat(this._locale, { weekday: "short" }).format(new Date(2024, 0, 1 + i)))}</span>`)
      .join("");

    const keys = ["frueh", "mittel", "spaet", "we1", "we2"];
    const first = (new Date(this._y, this._m, 1).getDay() + 6) % 7;
    const count = new Date(this._y, this._m + 1, 0).getDate();
    const now = new Date();
    const todayIso = iso(now.getFullYear(), now.getMonth(), now.getDate());
    const counts = { frueh: 0, mittel: 0, spaet: 0, we1: 0, we2: 0, frei: 0 };
    let cells = '<span class="blank"></span>'.repeat(first);
    for (let d = 1; d <= count; d++) {
      const date = iso(this._y, this._m, d);
      const key = this._days[date];
      if (key in counts) counts[key] += 1;
      const bg = key ? `style="background: color-mix(in srgb, ${this._color(key)} 30%, transparent)"` : "";
      const label = key ? esc(this._short(key)) : "";
      cells += `<button class="day ${date === todayIso ? "today" : ""}" data-act="day" data-date="${date}" ${bg}>
        <span>${d}</span><small>${label}</small></button>`;
    }
    const summary = keys.filter((k) => counts[k] > 0).map((k) => `${counts[k]} ${esc(this._shifts[k].name)}`).join(", ");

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
  setConfig(config) {
    this._config = { ...config };
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._loadEntries();
    else if (this._form) this._form.hass = hass;
  }

  async _loadEntries() {
    try {
      const res = await this._hass.callWS({ type: `${DOMAIN}/list_entries` });
      this._entries = res.entries || [];
    } catch (err) {
      this._entries = [];
    }
    this._render();
  }

  _resolvedEntry() {
    const v = this._config && this._config.entry_id;
    if (!v) return "";
    const hit = this._entries.find((e) => e.entry_id === v || e.title === v);
    return hit ? hit.entry_id : v;
  }

  _render() {
    if (!this._hass || !this._entries || !this._config) return;
    const de = ((this._hass.language || "de")).startsWith("de");
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.addEventListener("value-changed", (ev) => this._changed(ev));
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.data = { entry_id: this._resolvedEntry(), title: this._config.title || "" };
    this._form.schema = [
      {
        name: "entry_id",
        label: de ? "Schichtplan (Person)" : "Shift plan (person)",
        selector: {
          select: {
            mode: "dropdown",
            options: this._entries.map((e) => ({ value: e.entry_id, label: e.title })),
          },
        },
      },
      { name: "title", label: de ? "Titel (optional)" : "Title (optional)", selector: { text: {} } },
    ];
    this._form.computeLabel = (schema) => schema.label;
  }

  _changed(ev) {
    ev.stopPropagation();
    const value = ev.detail.value || {};
    const config = { ...this._config };
    if (value.entry_id) config.entry_id = value.entry_id;
    else delete config.entry_id;
    if (value.title) config.title = value.title;
    else delete config.title;
    this._config = config;
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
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
  description: "Monatskalender: Tag antippen und Früh-, Mittel- oder Spätschicht setzen.",
});
