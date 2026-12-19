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
    this._tool = "frueh";
    this._days = {};
    this._shifts = null;
    this._error = null;
    this._unsub = null;
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
  }

  setConfig(config) {
    this._config = config || {};
    this._render();
  }

  static getStubConfig() {
    return { title: "Schichtplan" };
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
    } else if (act === "tool") {
      this._tool = el.dataset.key;
      this._render();
    } else if (act === "day") {
      this._setDay(el.dataset.date);
    }
  }

  async _setDay(date) {
    if (!this._shifts) return;
    const tool = this._tool;
    const same = this._days[date] === tool;
    const shift = tool === "clear" || same ? "clear" : tool;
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
      .tools { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; margin: 8px 0 12px; }
      .tool { display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 6px 2px;
        border-radius: 10px; border: 1px solid var(--divider-color); background: var(--card-background-color); font-size: 13px; }
      .tool small { font-size: 10px; color: var(--secondary-text-color); }
      .tool.on { border: 2px solid var(--primary-color); padding: 5px 1px; }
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
    const tools = keys
      .map((k) => {
        const s = this._shifts[k];
        return `<button class="tool ${this._tool === k ? "on" : ""}" data-act="tool" data-key="${k}"
          style="background: color-mix(in srgb, ${this._color(k)} 25%, transparent)">
          <span>${esc(s.name)}</span><small>${esc(s.start)}–${esc(s.end)}</small></button>`;
      })
      .concat(
        `<button class="tool ${this._tool === "frei" ? "on" : ""}" data-act="tool" data-key="frei"
          style="background: color-mix(in srgb, ${this._color("frei")} 25%, transparent)">
          <span>${esc(t.free)}</span><small>${esc(t.allDay)}</small></button>`,
        `<button class="tool ${this._tool === "clear" ? "on" : ""}" data-act="tool" data-key="clear">
          <ha-icon icon="mdi:eraser"></ha-icon><small>${esc(t.clear)}</small></button>`
      )
      .join("");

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
        <div class="tools">${tools}</div>
        <div class="wd">${wd}</div>
        <div class="grid">${cells}</div>
        <div class="sum">${summary}</div>
      </ha-card>`;
  }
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
