/* Grocery Saver price history card.
 * Pick an item from your shopping or watch list: see each store's price over time and when to buy.
 * Open with an item: /dashboard-groceries/compare#item=Milk%202L
 * type: custom:grocery-saver-prices-card
 */
(() => {
  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const money = (n) => (n == null || isNaN(n) ? "" : "$" + Number(n).toFixed(2));
  const COL = { woolworths: "#178841", coles: "#e01a22", aldi: "#3b6fd1", iga: "#e8590c" };
  const KIND = {
    buy: ["mdi:cart-check", "#2f9e44", "Good time to buy"],
    wait: ["mdi:timer-sand", "#e67700", "Worth waiting if you can"],
    steady: ["mdi:minus-circle-outline", "var(--secondary-text-color)", "Price is steady"],
    learning: ["mdi:school-outline", "var(--secondary-text-color)", "Still learning"],
  };
  const KEY = "grocery_saver_history_item";
  const day = (iso) => new Date(iso + "T12:00:00");
  const fmtDay = (iso) => day(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });

  const CSS = `
  :host { display:block; }
  ha-card { padding:14px; }
  select { width:100%; font:inherit; font-size:15px; padding:10px 12px; border-radius:12px; border:1px solid var(--divider-color);
    background: var(--secondary-background-color); color: var(--primary-text-color); }
  .verdict { display:flex; gap:12px; align-items:center; margin:12px 0 4px; padding:12px 14px; border-radius:16px; background: var(--secondary-background-color); }
  .verdict ha-icon { --mdc-icon-size:30px; }
  .verdict .a { font-weight:700; font-size:16px; }
  .verdict .b { font-size:13px; color: var(--secondary-text-color); margin-top:2px; }
  svg { width:100%; height:auto; display:block; margin-top:8px; }
  .axis { font-size:10px; fill: var(--secondary-text-color); }
  .grid { stroke: var(--divider-color); stroke-width:1; }
  .legend { display:flex; flex-wrap:wrap; gap:6px 14px; font-size:12px; margin:4px 0 8px; }
  .legend span::before { content:""; display:inline-block; width:10px; height:10px; border-radius:3px; margin-right:5px; background: var(--c); vertical-align:-1px; }
  .st { display:grid; grid-template-columns: 1fr auto; gap:2px 10px; padding:10px 0; border-top:1px solid var(--divider-color); }
  .st .n { font-weight:700; }
  .st .p { text-align:right; font-weight:700; font-size:16px; }
  .st .m { font-size:12px; color: var(--secondary-text-color); }
  .st .adv { grid-column: 1 / -1; font-size:13px; }
  .muted { color: var(--secondary-text-color); font-size:13px; padding:10px 0; }
  `;

  class GrocerySaverPricesCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this._items = [];
      this._data = null;
      this._onLoc = () => this._fromHash();
    }
    setConfig(c) { this._config = c || {}; }
    getCardSize() { return 8; }
    getGridOptions() { return { columns: 12, rows: "auto" }; }

    connectedCallback() {
      window.addEventListener("location-changed", this._onLoc);
      window.addEventListener("hashchange", this._onLoc);
      if (this._hass) this._fromHash();
    }
    disconnectedCallback() {
      window.removeEventListener("location-changed", this._onLoc);
      window.removeEventListener("hashchange", this._onLoc);
    }

    set hass(hass) {
      const first = !this._hass;
      this._hass = hass;
      if (first) { this._shell(); this._loadItems(); }
    }

    _shell() {
      this.shadowRoot.innerHTML = `<style>${CSS}</style><ha-card>
        <select aria-label="Item"><option value="">Choose an item…</option></select>
        <div class="body"><div class="muted">Pick something from your shopping or watch list to see its price over time.</div></div></ha-card>`;
      this.shadowRoot.querySelector("select").addEventListener("change", (e) => this._pick(e.target.value));
    }

    async _loadItems() {
      try {
        const r = await this._hass.callWS({ type: "grocery_saver/history/items" });
        this._items = r.items || [];
      } catch (e) { this._items = []; }
      const sel = this.shadowRoot.querySelector("select");
      sel.innerHTML = `<option value="">Choose an item…</option>` +
        this._items.map((i) => `<option value="${esc(i)}">${esc(i)}</option>`).join("");
      if (this._current && ![...sel.options].some((o) => o.value === this._current))
        sel.insertAdjacentHTML("beforeend", `<option value="${esc(this._current)}">${esc(this._current)}</option>`);
      if (this._current) sel.value = this._current;
      if (!this._fromHash() && !this._current) {
        const last = localStorage.getItem(KEY);
        if (last && this._items.includes(last)) this._pick(last);
      }
    }

    _fromHash() {
      const m = location.hash.match(/item=([^&]+)/);
      if (!m) return false;
      const item = decodeURIComponent(m[1]);
      if (item !== this._current) this._pick(item);
      return true;
    }

    async _pick(item) {
      this._current = item;
      const sel = this.shadowRoot.querySelector("select");
      if (sel) {
        if (item && ![...sel.options].some((o) => o.value === item)) sel.insertAdjacentHTML("beforeend", `<option value="${esc(item)}">${esc(item)}</option>`);
        sel.value = item;
      }
      const body = this.shadowRoot.querySelector(".body");
      if (!item) { body.innerHTML = `<div class="muted">Pick something to see its price over time.</div>`; return; }
      try { localStorage.setItem(KEY, item); } catch (e) { /* storage full: fine */ }
      body.innerHTML = `<div class="muted">Loading…</div>`;
      try {
        this._data = await this._hass.callWS({ type: "grocery_saver/history/get", item });
      } catch (e) {
        body.innerHTML = `<div class="muted">${esc(e.message || "Couldn't load the history")}</div>`;
        return;
      }
      if (this._current === item) this._render();
    }

    _render() {
      const d = this._data, body = this.shadowRoot.querySelector(".body");
      if (!d.stores.length) {
        body.innerHTML = `<div class="muted">No prices recorded for ${esc(d.item)} yet. They're saved each time it's priced, so check back after the next price check.</div>`;
        return;
      }
      const b = d.best, k = KIND[b.advice.kind] || KIND.learning;
      body.innerHTML = `
        <div class="verdict"><ha-icon icon="${k[0]}" style="color:${k[1]}"></ha-icon>
          <div><div class="a">${k[2]}</div><div class="b">Cheapest now: ${esc(b.store)} ${money(b.now)}. ${esc(b.advice.text)}</div></div></div>
        ${this._chart(d)}
        <div class="legend">${d.stores.map((s) => `<span style="--c:${COL[s.key]}">${esc(s.store)}</span>`).join("")}</div>
        ${d.stores.map((s) => {
          const ka = KIND[s.advice.kind] || KIND.learning;
          return `<div class="st"><div><div class="n" style="color:${COL[s.key]}">${esc(s.store)}</div><div class="m">${esc(s.name)}</div></div>
            <div class="p">${money(s.now)}${s.was ? `<div class="m">was ${money(s.was)}</div>` : ""}</div>
            <div class="m">Usual ${money(s.usual)} · low ${money(s.low)} · high ${money(s.high)} · ${s.tracked_days} day${s.tracked_days === 1 ? "" : "s"} tracked</div><div></div>
            <div class="adv"><ha-icon icon="${ka[0]}" style="--mdc-icon-size:16px;color:${ka[1]};vertical-align:-3px"></ha-icon> ${esc(s.advice.text)}</div></div>`;
        }).join("")}`;
    }

    _chart(d) {
      const W = 340, H = 170, L = 40, R = 8, T = 10, B = 22;
      const today = day(d.today).getTime();
      let t0 = today, lo = Infinity, hi = -Infinity;
      for (const s of d.stores) for (const p of s.points) { t0 = Math.min(t0, day(p[0]).getTime()); lo = Math.min(lo, p[1]); hi = Math.max(hi, p[1]); }
      if (today - t0 < 7 * 864e5) t0 = today - 7 * 864e5;
      if (hi - lo < 0.5) { lo -= 0.25; hi += 0.25; }
      const pad = (hi - lo) * 0.12; lo = Math.max(0, lo - pad); hi += pad;
      const x = (t) => L + ((t - t0) / (today - t0)) * (W - L - R);
      const y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
      let g = "";
      for (let i = 0; i <= 3; i++) {
        const v = lo + ((hi - lo) * i) / 3;
        g += `<line class="grid" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="axis" x="${L - 4}" y="${y(v) + 3}" text-anchor="end">$${v.toFixed(2)}</text>`;
      }
      const span = (today - t0) / 864e5;
      const ticks = 4;
      for (let i = 0; i <= ticks; i++) {
        const t = t0 + ((today - t0) * i) / ticks;
        const iso = new Date(t).toISOString().slice(0, 10);
        g += `<text class="axis" x="${x(t)}" y="${H - 6}" text-anchor="${i === 0 ? "start" : i === ticks ? "end" : "middle"}">${span < 1 ? "" : fmtDay(iso)}</text>`;
      }
      const lines = d.stores.map((s) => {
        let path = "", dots = "";
        s.points.forEach((p, i) => {
          const px = x(day(p[0]).getTime()), py = y(p[1]);
          path += i === 0 ? `M${px},${py}` : ` H${px} V${py}`;
          dots += `<circle cx="${px}" cy="${py}" r="3" fill="${COL[s.key]}"/>`;
        });
        path += ` H${x(today)}`;
        const usual = `<line x1="${L}" x2="${W - R}" y1="${y(s.usual)}" y2="${y(s.usual)}" stroke="${COL[s.key]}" stroke-width="1" stroke-dasharray="2 4" opacity="0.5"/>`;
        return `${usual}<path d="${path}" fill="none" stroke="${COL[s.key]}" stroke-width="2.5" stroke-linejoin="round"/>${dots}`;
      }).join("");
      return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Price history">${g}${lines}</svg>`;
    }
  }

  if (!customElements.get("grocery-saver-prices-card")) {
    customElements.define("grocery-saver-prices-card", GrocerySaverPricesCard);
    window.customCards = window.customCards || [];
    window.customCards.push({ type: "grocery-saver-prices-card", name: "Grocery Saver price history",
      description: "Each store's price over time for an item, and when to buy." });
  }
})();
